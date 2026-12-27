# -*- coding: utf-8 -*-
"""
Videos（热门视频）栏目：YouTube 英语区热门榜（US / UK / CA / AU / IE / NZ），
按「播放量 + 评论数 + 评论率 + 点赞率 + 时效」综合排序。

- 每 30 分钟抓一次（GitHub Actions），页面写进 KV 的 `videos_html`
- 状态累积保留 3 天：`videos_state`（视频首次/最近上榜时间、出现次数）
- 过滤：排除新闻与政治类（category 25 / 29）、排除 Shorts（≤61 秒）、
  要求播放量 ≥ 10 万且评论数 ≥ 200
- 页面上点击卡片原地嵌入播放（youtube-nocookie.com）

需要环境变量 YOUTUBE_API_KEY（YouTube Data API v3 的 API Key）。
没有 Key 时不报错：有旧状态就照旧渲染，否则出一个空页面占位。

用法：
    YOUTUBE_API_KEY=... python pipeline/videos_build.py
    python pipeline/videos_build.py --fixture tests/videos_fixture.json   # 本地测试
"""

import argparse
import html as H
import json
import math
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from render import TEMPLATE  # noqa: E402

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
API_URL = "https://www.googleapis.com/youtube/v3/videos"

# 英语区
REGIONS = [
    ("US", "U.S."), ("GB", "UK"), ("CA", "Canada"),
    ("AU", "Australia"), ("IE", "Ireland"), ("NZ", "New Zealand"),
]
REGION_LABEL = dict(REGIONS)

# YouTube 分类：25 News & Politics、29 Nonprofits & Activism —— 排除
EXCLUDE_CATEGORIES = {"25", "29"}
KEEP_DAYS = 3
KEEP_SECONDS = KEEP_DAYS * 86400
MAX_STATE = 400
MIN_VIEWS = 100000
MIN_COMMENTS = 200
MAX_SHORTS_SECONDS = 61          # 60 秒及以下算 Shorts


def to_int(v, default=0):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return default


def parse_duration(iso):
    """ISO8601 时长：PT1H2M3S / PT45S → 秒。"""
    m = re.match(r"^PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$", (iso or "").strip())
    if not m:
        return 0
    h, mi, s = (int(x or 0) for x in m.groups())
    return h * 3600 + mi * 60 + s


def fmt_num(n):
    n = to_int(n)
    if n >= 100000000:
        return "%.1fB" % (n / 1e8)
    if n >= 1000000:
        return "%.1fM" % (n / 1e6)
    if n >= 1000:
        return "%.1fK" % (n / 1e3)
    return str(n)


def parse_items(data, region):
    out = []
    for it in (data or {}).get("items", []):
        vid = it.get("id") or ""
        sn = it.get("snippet") or {}
        st = it.get("statistics") or {}
        cd = it.get("contentDetails") or {}
        if not vid or not isinstance(sn, dict):
            continue
        if str(sn.get("categoryId") or "") in EXCLUDE_CATEGORIES:
            continue
        dur = parse_duration(cd.get("duration") or "")
        if dur <= MAX_SHORTS_SECONDS:
            continue
        if sn.get("liveBroadcastContent") in ("live", "upcoming"):
            continue
        views = to_int(st.get("viewCount"))
        comments = to_int(st.get("commentCount"))
        if views < MIN_VIEWS or comments < MIN_COMMENTS:
            continue
        title = (sn.get("title") or "").strip()
        if not title:
            continue
        thumbs = sn.get("thumbnails") or {}
        thumb = ((thumbs.get("high") or thumbs.get("medium") or thumbs.get("default") or {})
                 .get("url") or "https://i.ytimg.com/vi/%s/hqdefault.jpg" % vid)
        pub = sn.get("publishedAt") or ""
        try:
            pub_ts = int(datetime.fromisoformat(pub.replace("Z", "+00:00")).timestamp())
        except ValueError:
            pub_ts = 0
        out.append({
            "id": vid, "title": title,
            "channel": sn.get("channelTitle") or "",
            "channelId": sn.get("channelId") or "",
            "url": "https://www.youtube.com/watch?v=" + vid,
            "thumb": thumb, "views": views, "likes": to_int(st.get("likeCount")),
            "comments": comments, "duration": dur,
            "category": str(sn.get("categoryId") or ""),
            "publishedAt": pub, "publishedTs": pub_ts, "region": region,
        })
    return out


def fetch_region(region, key, timeout=25, fixture=None):
    if fixture is not None:
        return parse_items(fixture.get(region), region)
    params = {
        "part": "snippet,statistics,contentDetails",
        "chart": "mostPopular", "regionCode": region,
        "maxResults": "50", "key": key,
    }
    url = API_URL + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8", "replace"))
    return parse_items(data, region)


def score_of(it, now):
    views = max(1, to_int(it.get("views")))
    comments = max(0, to_int(it.get("comments")))
    likes = max(0, to_int(it.get("likes")))
    views_n = min(1.0, math.log10(views) / 8.0)            # 1e8 → 1
    comments_n = min(1.0, math.log10(comments + 1) / 5.5)  # ~3e5 → 1
    comment_rate = comments / float(views)
    cr_n = min(1.0, comment_rate / 0.005)                  # 0.5% → 1
    like_rate = likes / float(views)
    lr_n = min(1.0, like_rate / 0.08)                      # 8% → 1
    age_h = max(0.0, (now - to_int(it.get("publishedTs"))) / 3600.0)
    recency = math.exp(-age_h / 48.0)
    return 0.40 * views_n + 0.30 * comments_n + 0.15 * cr_n + 0.10 * lr_n + 0.05 * recency


def load_state(path):
    if path and os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict) and isinstance(data.get("items"), dict):
                return data
        except Exception:  # noqa: BLE001
            pass
    return {"items": {}}


def card_html(it, now, e):
    regions = list(it.get("regions") or [])
    region_txt = " + ".join(REGION_LABEL.get(r, r) for r in regions[:3])
    if len(regions) > 3:
        region_txt += " +%d" % (len(regions) - 3)
    age_h = max(0.0, (now - to_int(it.get("publishedTs"))) / 3600.0)
    age_txt = ("%dh" % age_h) if age_h < 48 else ("%.1fd" % (age_h / 24.0))
    first = to_int(it.get("firstSeen"), now)
    seen_txt = "new" if first == now else ("on list %.0fh" % ((now - first) / 3600.0))
    bits = [
        it.get("channel") or "",
        fmt_num(it.get("views")) + " views",
        fmt_num(it.get("comments")) + " comments",
        region_txt, age_txt, seen_txt,
    ]
    meta = " · ".join([b for b in bits if b])
    thumb = it.get("thumb") or ("https://i.ytimg.com/vi/%s/hqdefault.jpg" % it["id"])
    return (
        f'<a class="vcard" href="{e(it["url"])}" target="_blank" rel="noopener" '
        f'data-video="{e(it["id"])}" data-title="{e(it["title"])}">'
        f'<span class="vthumb"><img src="{e(thumb)}" alt="" loading="lazy" /></span>'
        f'<span class="vbody"><span class="vtitle">{e(it["title"])}</span>'
        f'<span class="vmeta">{e(meta)}</span></span></a>'
    )


def render_page(items, most, now, e):
    grid = "".join(card_html(it, now, e) for it in items)
    body = '<div class="vgrid">' + grid + "</div>"
    if most:
        body += ('<h4>Most discussed · 评论最多</h4><div class="vgrid">'
                 + "".join(card_html(it, now, e) for it in most) + "</div>")
    body += '<script src="videos.js"></script>'

    ld_items = [
        {"@type": "ListItem", "position": i, "name": it["title"], "url": it["url"]}
        for i, it in enumerate((items + most)[:30], 1)
    ]
    jsonld = json.dumps({
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": "Sortwater Videos",
        "description": "Popular videos from YouTube's U.S., UK, Canada, Australia, Ireland and New Zealand charts.",
        "inLanguage": "en-US",
        "mainEntity": {"@type": "ItemList", "numberOfItems": len(ld_items), "itemListElement": ld_items},
    }, ensure_ascii=False).replace("</", "<\\/")

    return TEMPLATE.format(
        title="Videos",
        desc="Popular videos from YouTube's U.S., UK, Canada, Australia, Ireland and New Zealand charts, ranked by views and comments.",
        canonical="/videos", jsonld=jsonld, body_class="page-videos",
        tech_active="", bio_active="", markets_active="", trending_active="", directory_active="", tools_active="",
        videos_active=' class="is-active"',
        kicker="Popular video · U.S. / UK / Canada / Australia / Ireland / New Zealand",
        heading="Videos",
        sub="YouTube's most popular videos across six English-speaking markets — high views and high comment activity. "
            "Click a card to play it right here.",
        note="Videos, thumbnails and links come from the YouTube Data API. News & politics and Shorts are excluded. "
             "A video must have at least 100,000 views and 200 comments to be listed. "
             "Updates every 30 minutes; videos stay listed for 3 days.",
        date="%s · %d videos" % (datetime.now(timezone.utc).strftime("%Y-%m-%d"), len(items) + len(most)),
        body=body,
    )


def placeholder_page(e):
    body = ('<div class="vempty"><p>No videos yet.</p>'
            '<p>The video feed will appear here after the first successful run.</p></div>')
    return TEMPLATE.format(
        title="Videos",
        desc="Popular videos from YouTube's U.S., UK, Canada, Australia, Ireland and New Zealand charts.",
        canonical="/videos",
        jsonld='{"@context":"https://schema.org","@type":"CollectionPage","name":"Sortwater Videos","inLanguage":"en-US"}',
        body_class="page-videos", tech_active="", bio_active="", markets_active="",
        trending_active="", videos_active=' class="is-active"', directory_active="", tools_active="",
        kicker="Popular video · U.S. / UK / Canada / Australia / Ireland / New Zealand",
        heading="Videos",
        sub="YouTube's most popular videos across six English-speaking markets, ranked by views and comments.",
        note="Videos, thumbnails and links come from the YouTube Data API. News & politics and Shorts are excluded.",
        date=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        body=body,
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", default=os.path.join(ROOT, "pipeline", "work", "videos", "state.json"))
    ap.add_argument("--out", default=os.path.join(ROOT, "static", "videos.html"))
    ap.add_argument("--limit", type=int, default=36)
    ap.add_argument("--fixture", default=None, help="本地测试用的假 API 响应 JSON（按地区键）")
    args = ap.parse_args()

    now = int(time.time())
    state = load_state(args.state)
    items = state.get("items") or {}
    api_key = os.environ.get("YOUTUBE_API_KEY", "").strip()
    fixture = None
    if args.fixture:
        with open(args.fixture, encoding="utf-8") as fh:
            fixture = json.load(fh)

    fetched, failed = {}, []
    if fixture is not None or api_key:
        def work(pair):
            code = pair[0]
            try:
                return code, fetch_region(code, api_key, fixture=fixture), None
            except Exception as exc:  # noqa: BLE001
                return code, [], "%s(%s)" % (code, type(exc).__name__)

        with ThreadPoolExecutor(max_workers=6) as pool:
            for code, rows, err in pool.map(work, REGIONS):
                fetched[code] = rows
                if err:
                    failed.append(err)
        new_count = 0
        for code, rows in fetched.items():
            for it in rows:
                rec = items.get(it["id"])
                if rec is None:
                    new_count += 1
                    items[it["id"]] = {
                        "id": it["id"], "title": it["title"], "channel": it["channel"],
                        "channelId": it["channelId"], "url": it["url"], "thumb": it["thumb"],
                        "views": it["views"], "likes": it["likes"], "comments": it["comments"],
                        "duration": it["duration"], "category": it["category"],
                        "publishedAt": it["publishedAt"], "publishedTs": it["publishedTs"],
                        "regions": [code], "firstSeen": now, "lastSeen": now, "appearances": 1,
                    }
                else:
                    rec.update({
                        "title": it["title"], "channel": it["channel"], "channelId": it["channelId"],
                        "url": it["url"], "thumb": it["thumb"], "views": it["views"],
                        "likes": it["likes"], "comments": it["comments"], "duration": it["duration"],
                        "category": it["category"], "publishedAt": it["publishedAt"],
                        "publishedTs": it["publishedTs"], "lastSeen": now,
                        "appearances": to_int(rec.get("appearances"), 0) + 1,
                    })
                    regs = set(rec.get("regions") or [])
                    regs.add(code)
                    rec["regions"] = sorted(regs)

        cutoff = now - KEEP_SECONDS
        for vid in list(items):
            rec = items[vid]
            if rec.get("lastSeen", 0) < cutoff:
                del items[vid]
            else:
                rec["_score"] = score_of(rec, now)
        if len(items) > MAX_STATE:
            keep = sorted(items, key=lambda k: -items[k].get("_score", 0))[:MAX_STATE]
            items = {k: items[k] for k in keep}
    else:
        new_count = 0
        print("Videos: 没设置 YOUTUBE_API_KEY，跳过抓取" + ("（沿用已有状态）" if items else ""), flush=True)

    all_items = list(items.values())
    for it in all_items:
        it["_score"] = score_of(it, now)
    all_items.sort(key=lambda x: -x["_score"])
    top = all_items[:args.limit]
    top_ids = {it["id"] for it in top}
    most = sorted(
        [it for it in all_items if it["id"] not in top_ids and to_int(it.get("comments")) >= MIN_COMMENTS],
        key=lambda x: -to_int(x.get("comments")),
    )[:12]

    e = H.escape
    html = placeholder_page(e) if not all_items else render_page(top, most, now, e)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(html)
    os.makedirs(os.path.dirname(os.path.abspath(args.state)), exist_ok=True)
    with open(args.state, "w", encoding="utf-8") as fh:
        json.dump({"updatedAt": now, "items": {k: {kk: vv for kk, vv in v.items() if kk != "_score"}
                                              for k, v in items.items()}},
                  fh, ensure_ascii=False, separators=(",", ":"))

    print("Videos: 抓取 %d 区 · 新增 %d · 状态 %d 条 · 渲染 %d + 评论 %d 条%s"
          % (len(REGIONS), new_count, len(items), len(top), len(most),
             (" · 失败 " + ", ".join(failed)) if failed else ""), flush=True)


if __name__ == "__main__":
    main()
