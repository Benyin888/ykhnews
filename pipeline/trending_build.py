# -*- coding: utf-8 -*-
"""
Trending（热搜）栏目：每 10 分钟抓一次中英文热榜，保留最近 3 天见过的题目。

热榜是「此刻」的东西，要保留三天就必须记住历史 —— 所以这个脚本是有状态的：
    读 state.json（KV 里的 trending_state）→ 合并本次抓到的 → 丢掉 3 天前的 → 写回 + 渲染页面

支持的榜单（不需要 API key）：
    微博热搜 / 百度热搜 / 今日头条热榜 / 抖音热榜 / B站热门 / Google Trends US / Google Trends HK / Hacker News

说明：X（Twitter）的实时趋势没有免登录接口（网页要登录，官方 API 要付费），
所以英文侧用 Google Trends US + Hacker News 代表「时效性高」的英文热点。

用法：
    python pipeline/trending_build.py --state pipeline/work/trending/state.json \
                                       --out static/trending.html
"""

import argparse
import html as H
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from render import TEMPLATE  # noqa: E402

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

KEEP_DAYS = 3
KEEP_SECONDS = KEEP_DAYS * 86400
MAX_PER_SOURCE = 120


class FetchError(Exception):
    pass


def http(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {
        "User-Agent": UA, "Accept": "*/*", "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.read()


def _json(url, headers=None):
    return json.loads(http(url, headers).decode("utf-8", "replace"))


# ---------- 各榜单抓取，统一返回 [{title, url, heat, rank}] ----------
def fetch_weibo():
    d = _json("https://weibo.com/ajax/side/hotSearch", {
        "User-Agent": UA, "Accept": "application/json, text/plain, */*",
        "Referer": "https://weibo.com/", "X-Requested-With": "XMLHttpRequest"})
    out = []
    for i, it in enumerate(d.get("data", {}).get("realtime", []), 1):
        word = (it.get("word") or "").strip()
        if not word or it.get("is_ad"):
            continue
        out.append({"title": word, "heat": int(it.get("num") or 0), "rank": i,
                    "url": "https://s.weibo.com/weibo?q=" + urllib.parse.quote(word)})
    return out


def fetch_baidu():
    d = _json("https://top.baidu.com/api/board?platform=wise&tab=realtime", {"User-Agent": UA})
    items = []

    def walk(o):
        if isinstance(o, dict):
            if "word" in o:
                items.append(o)
                return
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(d)
    out = []
    for i, it in enumerate(items, 1):
        word = (it.get("word") or "").strip()
        if not word:
            continue
        out.append({"title": word, "url": it.get("url") or "", "rank": i,
                    "heat": int(it.get("hotScore") or max(0, len(items) - i))})
    return out


def fetch_toutiao():
    d = _json("https://www.toutiao.com/hot-event/hot-board/?origin=toutiao_pc", {"User-Agent": UA})
    out = []
    for i, it in enumerate(d.get("data", []), 1):
        title = (it.get("Title") or "").strip()
        if not title:
            continue
        out.append({"title": title, "url": it.get("Url") or "", "rank": i,
                    "heat": int(it.get("HotValue") or 0)})
    return out


def fetch_douyin():
    d = _json("https://www.douyin.com/aweme/v1/web/hot/search/list/",
              {"User-Agent": UA, "Referer": "https://www.douyin.com/"})
    out = []
    for i, it in enumerate(d.get("data", {}).get("word_list", []), 1):
        title = (it.get("word") or "").strip()
        if not title:
            continue
        sid = it.get("sentence_id") or ""
        out.append({"title": title, "rank": i, "heat": int(it.get("hot_value") or 0),
                    "url": "https://www.douyin.com/hot/%s" % sid if sid else ""})
    return out


def fetch_bilibili():
    d = _json("https://api.bilibili.com/x/web-interface/popular?ps=40", {
        "User-Agent": UA, "Accept": "application/json", "Referer": "https://www.bilibili.com/"})
    out = []
    for i, it in enumerate(d.get("data", {}).get("list", []), 1):
        title = (it.get("title") or "").strip()
        if not title:
            continue
        out.append({"title": title, "rank": i,
                    "heat": int((it.get("stat") or {}).get("view") or it.get("view") or 0),
                    "url": "https://www.bilibili.com/video/" + (it.get("bvid") or "")})
    return out


def fetch_gtrends(geo):
    raw = http("https://trends.google.com/trending/rss?geo=" + geo).decode("utf-8", "replace")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as e:
        raise FetchError(str(e))
    out = []
    for i, node in enumerate([n for n in root.iter() if n.tag.endswith("item")][:30], 1):
        title = (next((c.text for c in node if c.tag.endswith("title")), "") or "").strip()
        if not title:
            continue
        traffic = ""
        heat = 0
        for c in node:
            if c.tag.endswith("approx_traffic"):
                traffic = (c.text or "").strip()
                m = re.search(r"([\d,]+)", traffic)
                heat = int(m.group(1).replace(",", "")) if m else 0
        out.append({"title": title, "rank": i, "heat": heat,
                    "url": "https://www.google.com/search?q=" + urllib.parse.quote(title)})
    return out


def fetch_hn():
    raw = http("https://news.ycombinator.com/rss").decode("utf-8", "replace")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as e:
        raise FetchError(str(e))
    out = []
    for i, node in enumerate([n for n in root.iter() if n.tag.endswith("item")][:40], 1):
        title = (next((c.text for c in node if c.tag.endswith("title")), "") or "").strip()
        link = (next((c.text for c in node if c.tag.endswith("link")), "") or "").strip()
        desc = (next((c.text for c in node if c.tag.endswith("description")), "") or "")
        m = re.search(r"(\d+)\s+points", desc or "")
        if not title or not link:
            continue
        out.append({"title": title, "url": link, "rank": i,
                    "heat": int(m.group(1)) if m else 0})
    return out


# name, 显示名, 地区, 语言, 抓取函数, 权重（中文榜权重更高）
SOURCES = [
    ("weibo", "微博热搜", "cn", "zh", fetch_weibo, 1.20),
    ("baidu", "百度热搜", "cn", "zh", fetch_baidu, 1.15),
    ("toutiao", "今日头条热榜", "cn", "zh", fetch_toutiao, 1.15),
    ("douyin", "抖音热榜", "cn", "zh", fetch_douyin, 1.05),
    ("bilibili", "B站热门", "cn", "zh", fetch_bilibili, 0.95),
    ("gtrends-hk", "Google Trends HK", "cn", "zh", lambda: fetch_gtrends("HK"), 0.90),
    ("gtrends-us", "Google Trends US", "us", "en", lambda: fetch_gtrends("US"), 0.85),
    ("hackernews", "Hacker News", "us", "en", fetch_hn, 0.80),
]


def normalize(title):
    return re.sub(r"[^\w\u4e00-\u9fff]+", "", (title or "").lower())


def load_state(path):
    if not path or not os.path.exists(path):
        return {"items": {}}
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict) and isinstance(data.get("items"), dict):
            return data
    except Exception:  # noqa: BLE001
        pass
    return {"items": {}}


def fmt_heat(n):
    n = int(n or 0)
    if n >= 100000000:
        return "%.1f亿" % (n / 1e8)
    if n >= 10000:
        return "%.1f万" % (n / 1e4)
    return str(n)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", default=os.path.join(ROOT, "pipeline", "work", "trending", "state.json"))
    ap.add_argument("--out", default=os.path.join(ROOT, "static", "trending.html"))
    ap.add_argument("--limit", type=int, default=60)
    args = ap.parse_args()

    now = int(time.time())
    state = load_state(args.state)
    items = state.get("items") or {}

    def retry(fn):
        for attempt in range(3):
            try:
                return fn()
            except Exception:  # noqa: BLE001
                if attempt == 2:
                    raise
                time.sleep(2)

    # 8 个榜并发一起抓会被限流/超时，降到 4 并发 + 失败重试
    with ThreadPoolExecutor(max_workers=4) as pool:
        futs = {name: pool.submit(retry, fn) for name, _disp, _reg, _lang, fn, _w in SOURCES}
        fetched, failed = {}, []
        for name, fut in futs.items():
            try:
                fetched[name] = fut.result()
            except Exception as e:  # noqa: BLE001
                failed.append("%s(%s)" % (name, type(e).__name__))
                fetched[name] = []

    meta = {name: (disp, region, lang, weight) for name, disp, region, lang, fn, weight in SOURCES}

    # 本次抓取里，每个话题出现在哪些榜上（用来给微博条目加「also on 百度/头条」）
    current_norms = {}
    for name, rows in fetched.items():
        disp = meta[name][0]
        for it in rows:
            nrm = normalize(it["title"])
            if nrm:
                current_norms.setdefault(nrm, set()).add(disp)

    def bg_of(s):
        return {s[i:i + 2] for i in range(len(s) - 1)} if len(s) > 1 else {s}

    # 微博条目与其它榜做「同名 + 近似」匹配，用于 also on 标记
    other_items = []
    for name, rows in fetched.items():
        if name == "weibo":
            continue
        disp = meta[name][0]
        for it in rows:
            nrm = normalize(it["title"])
            if nrm:
                other_items.append((bg_of(nrm), disp))

    def also_on(title):
        nrm = normalize(title)
        bg = bg_of(nrm)
        found = set(current_norms.get(nrm, set()))
        for bg2, disp in other_items:
            if disp in found:
                continue
            shared = len(bg & bg2)
            if not shared:
                continue
            jac = shared / float(len(bg | bg2))
            cont = shared / float(min(len(bg), len(bg2)) or 1)
            if jac >= 0.5 or (cont >= 0.6 and shared >= 5):
                found.add(disp)
        found.discard("微博热搜")
        return sorted(found)

    new_count = 0
    for name, rows in fetched.items():
        disp, region, lang, weight = meta[name]
        for it in rows:
            norm = normalize(it["title"])
            if not norm:
                continue
            key = name + "|" + norm
            rec = items.get(key)
            it["norm"] = norm
            if rec is None:
                new_count += 1
                items[key] = {
                    "norm": norm, "source": name, "sourceName": disp, "region": region, "lang": lang,
                    "title": it["title"], "url": it.get("url") or "", "heat": it.get("heat") or 0,
                    "bestRank": it.get("rank") or 999, "lastRank": it.get("rank") or 999,
                    "firstSeen": now, "lastSeen": now, "appearances": 1, "weight": weight,
                }
            else:
                rec["title"] = it["title"]
                if it.get("url"):
                    rec["url"] = it["url"]
                rec["heat"] = max(rec.get("heat") or 0, it.get("heat") or 0)
                rec["lastRank"] = it.get("rank") or rec.get("lastRank") or 999
                rec["bestRank"] = min(rec.get("bestRank") or 999, it.get("rank") or 999)
                rec["lastSeen"] = now
                rec["appearances"] = rec.get("appearances", 0) + 1
                rec["weight"] = weight

    # 丢掉 3 天前的，且每个来源最多保留 120 条（按最近出现排序）
    cutoff = now - KEEP_SECONDS
    by_source = {}
    for key, rec in list(items.items()):
        if rec.get("lastSeen", 0) < cutoff:
            del items[key]
            continue
        by_source.setdefault(rec["source"], []).append((key, rec))
    for name, rows in by_source.items():
        if len(rows) <= MAX_PER_SOURCE:
            continue
        rows.sort(key=lambda kr: -kr[1].get("lastSeen", 0))
        for key, _ in rows[MAX_PER_SOURCE:]:
            items.pop(key, None)

    # ---------- 微博热搜：单独一整块，按微博自己的排名展示 ----------
    # 微博是中文热搜最核心的榜；混在跨榜聚合里会被其他榜的高热度挤掉，所以单独置顶完整显示。
    weibo_now = fetched.get("weibo") or []
    if weibo_now:
        state["weibo"] = {
            "updatedAt": now,
            "items": [
                {"title": r["title"], "url": r.get("url") or "",
                 "heat": r.get("heat") or 0, "rank": r.get("rank") or i}
                for i, r in enumerate(weibo_now, 1)
            ],
        }
    wb = state.get("weibo") or {}
    weibo_rows = wb.get("items") or []
    if wb.get("updatedAt") and (now - wb.get("updatedAt", 0)) > KEEP_SECONDS:
        weibo_rows = []  # 快照超过 3 天就不显示了

    # ---------- 渲染：其它榜单同一话题跨榜合并 ----------
    groups = {}
    for key, rec in items.items():
        if rec["source"] == "weibo":
            continue  # 微博在上面单独显示，不重复
        g = groups.setdefault(rec["norm"], {"norm": rec["norm"], "sources": [], "titles": [],
                                            "bestRank": 999, "heat": 0, "firstSeen": rec["firstSeen"],
                                            "lastSeen": rec["lastSeen"], "appearances": 0,
                                            "url": "", "region": rec["region"], "lang": rec["lang"]})
        if rec["sourceName"] not in g["sources"]:
            g["sources"].append(rec["sourceName"])
        g["titles"].append(rec["title"])
        g["bestRank"] = min(g["bestRank"], rec.get("bestRank") or 999)
        g["heat"] = max(g["heat"], rec.get("heat") or 0)
        g["firstSeen"] = min(g["firstSeen"], rec["firstSeen"])
        g["lastSeen"] = max(g["lastSeen"], rec["lastSeen"])
        g["appearances"] += rec.get("appearances", 1)
        if not g["url"] and rec.get("url"):
            g["url"] = rec["url"]
        if len(rec["title"]) > len(g["titles"][0] if g["titles"] else ""):
            g["title"] = rec["title"]

    def score(g):
        recency = max(0.0, 1.0 - (now - g["lastSeen"]) / float(KEEP_SECONDS))
        fresh = 1.0 if g["lastSeen"] == now else 0.0
        multi = min(1.0, len(g["sources"]) / 3.0)
        heat = 0.0
        h = g["heat"]
        if h > 0:
            heat = min(1.0, (h / 1e7) ** 0.35) if h < 1e6 else 1.0
        rank = max(0.0, 1.0 - (g["bestRank"] - 1) / 50.0)
        base = 0.34 * recency + 0.18 * fresh + 0.20 * multi + 0.16 * heat + 0.12 * rank
        # 提高中文榜权重：中文榜整体乘 1.18，英文榜乘 0.95
        return base * (1.18 if g["region"] == "cn" else 0.95)

    grouped = sorted(groups.values(), key=score, reverse=True)
    half = max(1, args.limit // 2)
    cn_groups = [g for g in grouped if g["region"] == "cn"][:half]
    en_groups = [g for g in grouped if g["region"] != "cn"][:half]

    e = H.escape

    # 微博热搜：完整 50 条，按微博排名顺序；同名话题若也上其它榜，在条目上标出来
    weibo_html = ""
    if weibo_rows:
        wrows = []
        for i, it in enumerate(weibo_rows, 1):
            title = it["title"]
            url = it.get("url") or ("https://s.weibo.com/weibo?q=" + urllib.parse.quote(title))
            also = also_on(title)
            badge = (" · also on " + " / ".join(also)) if also else ""
            wrows.append(
                f'<li><span class="n">{i:02d}</span>'
                f'<a href="{e(url)}" target="_blank" rel="noopener" lang="zh">{e(title)}</a>'
                f'<span class="m">微博热搜 · {fmt_heat(it.get("heat"))}{e(badge)}</span></li>'
            )
        upd = wb.get("updatedAt") or now
        mins = max(0, int((now - upd) // 60))
        age = "just now" if mins < 1 else ("%dm ago" % mins if mins < 60 else "%.1fh ago" % (mins / 60.0))
        weibo_html = ('<h4>Weibo Hot Search · 微博热搜 · updated %s</h4>' % e(age)
                      + '<ol class="techlist two-col">' + "".join(wrows) + "</ol>")

    def group_rows(items_):
        out = []
        for i, g in enumerate(items_, 1):
            title = g.get("title") or (g["titles"][0] if g["titles"] else "")
            url = g.get("url") or ("https://www.google.com/search?q=" + urllib.parse.quote(title))
            age_first = (now - g["firstSeen"]) / 3600.0
            seen_txt = "new" if g["firstSeen"] == now else "first seen %.0fh ago" % age_first
            src_txt = " + ".join(g["sources"][:3]) + (" +%d" % (len(g["sources"]) - 3) if len(g["sources"]) > 3 else "")
            bits = [src_txt, fmt_heat(g["heat"]) if g["heat"] else "", seen_txt,
                    ("U.S." if g["region"] != "cn" else "China")]
            out.append(
                f'<li><span class="n">{i:02d}</span>'
                f'<a href="{e(url)}" target="_blank" rel="noopener" lang="{e(g["lang"])}">{e(title)}</a>'
                f'<span class="m">{" · ".join(filter(None, bits))}</span></li>'
            )
        return "".join(out)

    cn_html = ""
    if cn_groups:
        cn_html = ('<h4>China · 中文热榜</h4>'
                   '<ol class="techlist two-col">' + group_rows(cn_groups) + "</ol>")
    en_html = ""
    if en_groups:
        en_html = ('<h4>U.S. · English hot lists</h4>'
                   '<ol class="techlist">' + group_rows(en_groups) + "</ol>")
    body = weibo_html + cn_html + en_html
    total_items = len(weibo_rows) + len(cn_groups) + len(en_groups)

    ld_items = []
    for it in weibo_rows[:15]:
        ld_items.append({
            "@type": "ListItem", "position": len(ld_items) + 1,
            "name": it["title"],
            "url": it.get("url") or ("https://s.weibo.com/weibo?q=" + urllib.parse.quote(it["title"])),
        })
    for g in (cn_groups + en_groups)[:15]:
        gtitle = g.get("title") or (g["titles"][0] if g["titles"] else "")
        gurl = g.get("url") or ("https://www.google.com/search?q=" + urllib.parse.quote(gtitle))
        ld_items.append({"@type": "ListItem", "position": len(ld_items) + 1, "name": gtitle, "url": gurl})
    jsonld = json.dumps({
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": "Sortwater Trending",
        "description": "Hot lists from Weibo, Baidu, Toutiao, Douyin, Bilibili, Google Trends and Hacker News.",
        "inLanguage": "en-US",
        "mainEntity": {"@type": "ItemList", "numberOfItems": len(ld_items), "itemListElement": ld_items},
    }, ensure_ascii=False).replace("</", "<\\/")
    html = TEMPLATE.format(
        title="Trending", desc="What is being searched right now across Weibo, Baidu, Toutiao, Douyin, Bilibili, Google Trends and Hacker News.",
        canonical="/trending", jsonld=jsonld, body_class="page-trending",
        tech_active="", bio_active="", markets_active="", trending_active=' class="is-active"', videos_active="", directory_active="", tools_active="",
        kicker="Hot lists · China & U.S.", heading="Trending",
        sub="Weibo Hot Search on top (two columns), other Chinese lists merged below, "
            "English lists in one column. Updated every 10 minutes; kept 3 days.",
        note="Titles are shown in their original language (Chinese or English), never translated. "
             "Each item links to the search/topic page. X trends are not included (they require a login or paid API); "
             "the English side uses Google Trends US and Hacker News instead.",
        date="%s · %d items" % (datetime.now(timezone.utc).strftime("%Y-%m-%d"), total_items),
        body=body,
    )

    os.makedirs(os.path.dirname(os.path.abspath(args.state)), exist_ok=True)
    with open(args.state, "w", encoding="utf-8") as fh:
        json.dump({"updatedAt": now, "items": items, "weibo": state.get("weibo")}, fh,
                  ensure_ascii=False, separators=(",", ":"))
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(html)

    print("Trending: 抓取 %d 榜 · 本次新增 %d · 状态里 %d 条 · 渲染 %d 条（微博 %d + 中文 %d + 英文 %d）%s"
          % (len(SOURCES), new_count, len(items), total_items,
             len(weibo_rows), len(cn_groups), len(en_groups),
             (" · 失败 " + ", ".join(failed)) if failed else ""))


if __name__ == "__main__":
    main()
