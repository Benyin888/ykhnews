# -*- coding: utf-8 -*-
"""
Sortwater —— 美国新闻聚合核心。

只做三件事：
  1. 并发抓取各站 RSS/Atom，抽出 标题 / 链接 / 时间 / 一句话摘要 / 缩略图；
  2. 归一化、去重，把「同一件事」的多家报道聚成一个 story
     （标题词的 IDF 加权包含度 + 新闻用词归一化，纯本地算法，无外部 API）；
  3. 在内存里缓存快照，后台线程定时刷新，供前端读取。

刻意不做的事：不抓正文、不缓存全文 —— 用户点击永远跳回原站。
"""

import email.utils
import html
import json
import math
import re
import sys
import threading
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from sources import SOURCES

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

HEADERS = {
    "User-Agent": UA,
    "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*",
    "Accept-Language": "en-US,en;q=0.9",
    # 有些站的 WAF 会拒掉带自定义 UA 尾巴的请求，所以身份放在独立头里
    "X-Client": "Sortwater/1.0 (personal RSS reader)",
}

FETCH_TIMEOUT = 18
MAX_ITEMS_PER_FEED = 40
MAX_AGE_HOURS = 36          # 超过这个时间的条目不展示
CLUSTER_WINDOW_HOURS = 30   # 同一 story 内允许的最大时间跨度
REFRESH_SECONDS = 300       # 后台刷新间隔

STOP = set("""
a an the and or but if then than that this these those of in on at to for from by with as
is are was were be been being it its he she they we you i not no nor so such very can could
would should may might must will just about into over after before more most other some any
what which who whom when where why how all both each few many own same too also there here
their his her your our us them him has have had do does did done gets get got says said say
new now amid via out up down off again once per one two three first last year years day days
today still yet even back top told according report reports reported news update updates
who what when where why how s t
""".split())

# 新闻高频概念归一化：只收「同一事件里几乎必然同义」的近义词，避免过度合并
SYNONYMS = {
    # 死亡
    "killed": "die", "kill": "die", "kills": "die", "killing": "die", "dead": "die",
    "death": "die", "deaths": "die", "fatal": "die", "dies": "die", "died": "die",
    "slain": "die", "fatalities": "die",
    # 枪击
    "shooting": "shoot", "shot": "shoot", "shooter": "shoot", "shoots": "shoot",
    "gunman": "shoot", "gunmen": "shoot", "gunfire": "shoot",
    # 受伤
    "injured": "hurt", "injury": "hurt", "injuries": "hurt", "wounded": "hurt",
    "wound": "hurt", "hurt": "hurt",
    # 表态
    "telling": "say", "said": "say", "tells": "say", "told": "say", "announces": "say",
    "announced": "say", "statement": "say",
    # 通过 / 否决
    "passes": "pass", "passed": "pass", "passing": "pass", "approved": "pass",
    "approves": "pass",
    "rejects": "reject", "rejected": "reject", "blocks": "reject", "blocked": "reject",
    # 避免
    "averted": "avoid", "averts": "avoid", "avoids": "avoid", "avoided": "avoid",
    "prevent": "avoid", "prevents": "avoid", "prevented": "avoid",
    # 投票
    "votes": "vote", "voted": "vote", "voting": "vote", "ballot": "vote",
    # 选举
    "elections": "election", "electoral": "election",
    # 辞职
    "resigns": "resign", "resigned": "resign", "resignation": "resign",
    "quit": "resign", "quits": "resign", "steps": "resign",
    # 起诉 / 判决
    "indicted": "charge", "indictment": "charge", "charges": "charge", "charged": "charge",
    "convicted": "convict", "conviction": "convict", "verdict": "convict",
    "ruling": "rule", "ruled": "rule", "rules": "rule",
    # 罢工 / 停摆
    "shutdown": "shutdown", "shutdowns": "shutdown", "closure": "shutdown",
    "closes": "shutdown", "closed": "shutdown",
    # 关税
    "tariffs": "tariff", "tariff": "tariff",
    # 价格
    "prices": "price", "pricing": "price",
    # 事故
    "crash": "crash", "crashed": "crash", "crashes": "crash", "collision": "crash",
    # 火
    "fire": "fire", "fires": "fire", "blaze": "fire",
    # 会面
    "meeting": "meet", "meets": "meet", "met": "meet", "meeting": "meet",
    # 辞职/离开
    "leaves": "leave", "left": "leave", "departs": "leave", "exits": "leave",
    # 请求/呼吁
    "urges": "urge", "urged": "urge", "calls": "urge", "called": "urge",
    # 拒绝
    "denies": "deny", "denied": "deny",
}

LEAN_LABEL = {"left": "左", "lean-left": "偏左", "center": "中间",
              "lean-right": "偏右", "right": "右"}

# 弱信息词：在政治新闻里天天出现，但完全不能证明「同一件事」。
# 只用于聚类的「证据词」，不影响展示与搜索。
GENERIC = set("""
senate house congress court supreme justice judge judicial law bill act federal government
administration president presidential official officials agency department report reports
state states national nation america american americans united washington white city
police police say week live update updates breaking new news video watch opinion analysis
people power first last next day days time times year years today tomorrow yesterday
two three four one million billion percent number best top big high low more most less
make makes made get gets got take takes taken come comes came go goes going find finds
want wants need needs use used using work works help helps keep keeps show shows
former another several many some what who why how when where which
plan plans move moves deal deals talk talks leader leaders chief official
political politics party campaign race poll polls voter voters
world international global foreign local regional
case cases matter matters issue issues problem problems question questions
new year check look looks review report reported announce announced
according told tell tells statement statements comment comments
january february march april may june july august september october november december
monday tuesday wednesday thursday friday saturday sunday morning afternoon evening night
""".split())

TOPIC_RULES = {
    "politics": """election elections vote voter voters senate congress house democrat democrats
        republican republicans gop trump biden harris white house governor campaign ballot
        supreme court ruling law bill legislation immigration border cabinet impeachment
        primary poll polls politics policy shutdown spending federal""",
    "world": """ukraine russia china israel gaza hamas iran iranian nato europe european war
        military strike missile troops ceasefire peace summit venezuela taiwan north korea
        afghanistan syria lebanon hong kong india pakistan embassy kyiv""",
    "business": """stock stocks market markets economy economic inflation fed reserve
        interest rate earnings revenue profit company companies jobs layoffs unemployment
        tariff tariffs trade oil prices gas banks bank mortgage housing crypto bitcoin
        wall street nasdaq dow billion million business""",
    "tech": """ai artificial intelligence openai chatgpt google apple meta microsoft amazon
        nvidia chip chips semiconductor robot robots tesla spacex nasa space launch iphone
        android software cyber hack hacker data breach algorithm internet social media tech""",
    "sports": """nfl nba mlb nhl soccer fifa cup olympics olympic game games coach season
        playoff playoffs touchdown quarterback team teams player players league championship
        tournament match score striker boxing tennis golf jets yankees""",
    "culture": """film movie movies hollywood album song singer actor actress director netflix
        streaming tv show series broadway museum art artist book books novel author fashion
        celebrity grammy oscar emmy""",
    "health": """health disease virus vaccine outbreak cancer hospital doctor doctors patients
        cdc fda drug drugs study research scientists science climate weather hurricane fire
        wildfire earthquake epidemic mental measles flu""",
}

IMG_RE = re.compile(r'<img[^>]+src=["\']([^"\']+)["\']', re.I)
TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")
TOKEN_RE = re.compile(r"[a-z0-9']+")


# --------------------------------------------------------------------------- #
# 文本工具
# --------------------------------------------------------------------------- #
def clean_text(raw, limit=None):
    if not raw:
        return ""
    s = html.unescape(raw)
    s = TAG_RE.sub(" ", s)
    s = html.unescape(s)
    s = WS_RE.sub(" ", s).strip()
    if limit and len(s) > limit:
        cut = s[:limit]
        if " " in cut[-40:]:
            cut = cut[:cut.rfind(" ")]
        s = cut.rstrip(",;:") + "…"
    return s


def stem(word):
    if len(word) <= 4:
        return word
    for suffix, repl in (("'s", ""), ("ies", "y"), ("ied", "y"), ("ing", ""),
                         ("ers", "er"), ("ed", ""), ("es", ""), ("s", "")):
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            stemmed = word[:-len(suffix)] + repl
            if len(stemmed) >= 4:
                return stemmed
    return word


def tokenize(title):
    out = []
    for raw in TOKEN_RE.findall(title.lower().replace("\u2019", "'")):
        w = raw.strip("'")
        if len(w) < 3 or w in STOP or w.isdigit():
            continue
        w = SYNONYMS.get(w, w)
        w = SYNONYMS.get(w, stem(w))
        if len(w) >= 3 and w not in STOP:
            out.append(w)
    return out


def classify_topic(title, summary):
    words = set(re.findall(r"[a-z']+", (title + " " + summary).lower()))
    best, best_hits = "general", 0
    for topic, vocab in TOPIC_RULES.items():
        hits = len(words & set(vocab.split()))
        if hits > best_hits:
            best, best_hits = topic, hits
    return best if best_hits >= 1 else "general"


# --------------------------------------------------------------------------- #
# 抓取与解析
# --------------------------------------------------------------------------- #
def _parse_date(value):
    if not value:
        return None
    value = value.strip()
    try:
        dt = email.utils.parsedate_to_datetime(value)
        if dt is not None:
            return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)
    except Exception:
        pass
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)
    except Exception:
        return None


def _local(tag):
    return tag.rsplit("}", 1)[-1].lower()


def _child_text(elem, names):
    for name in names:
        for child in elem:
            if _local(child.tag) == name and (child.text or "").strip():
                return child.text
    return ""


def _entry_link(elem):
    fallback = ""
    for child in elem:
        if _local(child.tag) != "link":
            continue
        href = child.get("href")
        rel = (child.get("rel") or "alternate").lower()
        if href:
            if rel == "alternate":
                return href
            fallback = fallback or href
        elif (child.text or "").strip():
            return child.text.strip()
    return fallback


def _entry_image(elem, body_html):
    for child in elem:
        name = _local(child.tag)
        if name in ("content", "thumbnail", "enclosure"):
            url = child.get("url") or ""
            kind = (child.get("type") or "").lower()
            medium = (child.get("medium") or "").lower()
            if url.startswith("http") and (not kind or kind.startswith("image") or medium == "image"):
                return url
    if body_html:
        m = IMG_RE.search(body_html)
        if m:
            url = html.unescape(m.group(1))
            if url.startswith("http") and "pixel" not in url.lower() and not url.endswith(".svg"):
                return url
    return ""


def parse_feed(raw, source):
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        return []

    out = []
    for node in [n for n in root.iter() if _local(n.tag) in ("item", "entry")]:
        title = clean_text(_child_text(node, ("title",)))
        if not title:
            continue
        link = _entry_link(node) or _child_text(node, ("guid",))
        if not link.startswith("http"):
            continue
        body = _child_text(node, ("encoded", "content", "description", "summary"))
        summary = clean_text(body, 240)
        if summary.lower() == title.lower():
            summary = ""
        dt = _parse_date(_child_text(node, ("pubdate", "published", "updated", "date", "created")))
        out.append({
            "title": title,
            "url": link.strip(),
            "summary": summary,
            "image": _entry_image(node, body),
            "published": dt.astimezone(timezone.utc).isoformat() if dt else "",
            "ts": int(dt.timestamp()) if dt else 0,
            "source": source["id"],
        })
    return out[:MAX_ITEMS_PER_FEED]


def fetch_source(source):
    """抓一个源；网络类错误自动重试一次（很多站是偶发超时）。"""
    result = _fetch_once(source)
    error = result[2]
    transient = bool(error) and (error == "超时" or error.startswith(("URLError", "TimeoutError", "http.client", "ConnectionReset")))
    if transient:
        time.sleep(1.2)
        result = _fetch_once(source)
    return result


def _fetch_once(source):
    started = time.time()
    try:
        req = urllib.request.Request(source["feed"], headers=dict(HEADERS))
        with urllib.request.urlopen(req, timeout=FETCH_TIMEOUT) as resp:
            raw = resp.read()
        items = parse_feed(raw, source)
        return source, items, None, round(time.time() - started, 2)
    except urllib.error.HTTPError as e:
        return source, [], "HTTP %s" % e.code, round(time.time() - started, 2)
    except Exception as e:
        msg = str(e)
        if "timed out" in msg.lower():
            msg = "超时"
        return source, [], "%s: %s" % (type(e).__name__, msg[:60]), round(time.time() - started, 2)


# --------------------------------------------------------------------------- #
# 聚类
# --------------------------------------------------------------------------- #
def prepare(items):
    """给每条标题算：全部词集合 / 有区分度的证据词集合。"""
    docs = [tokenize(it["title"]) for it in items]
    df = {}
    for toks in docs:
        for t in set(toks):
            df[t] = df.get(t, 0) + 1
    total = max(len(docs), 1)
    common_cut = max(9, int(total * 0.06))
    for item, toks in zip(items, docs):
        uniq = set(toks)
        item["_all"] = uniq
        item["_key"] = {t for t in uniq if t not in GENERIC and df.get(t, 0) <= common_cut}
        item["_digest"] = is_digest(item["title"])


def containment(a, b):
    if not a or not b:
        return 0.0
    return len(a & b) / float(min(len(a), len(b)))


def is_digest(title):
    """大杂烩条目（"The Week: …"、"SoundBites" 之类）不参与聚类，否则会像枢纽一样把不相关新闻粘在一起。"""
    if len(title) > 105:
        return True
    seps = sum(title.count(ch) for ch in (",", " |", " /"))
    return seps >= 2 and len(title.split()) > 8


def pair_score(a, b):
    """返回 (分数, 是否构成同一事件)。没有两个以上共享证据词就不合并。"""
    shared = a["_key"] & b["_key"]
    if not shared:
        return 0.0, False
    small = min(len(a["_key"]), len(b["_key"]))
    if len(shared) < 2 and small > 2:
        return 0.0, False
    dice_key = 2.0 * len(shared) / (len(a["_key"]) + len(b["_key"]))
    shared_all = a["_all"] & b["_all"]
    dice_all = 2.0 * len(shared_all) / (len(a["_all"]) + len(b["_all"]))
    return 0.70 * dice_key + 0.30 * dice_all, True


def cluster_items(items, threshold=0.30):
    ordered = sorted(items, key=lambda x: -x["ts"])
    clusters = []
    for item in ordered:
        if item.get("_digest"):
            clusters.append({"items": [item], "digest": True})
            continue
        best, best_score = None, 0.0
        for c in clusters:
            if c.get("digest"):
                continue
            newest = c["items"][0]
            if abs(newest["ts"] - item["ts"]) > CLUSTER_WINDOW_HOURS * 3600:
                continue
            peak = 0.0
            for member in c["items"][:8]:
                if abs(member["ts"] - item["ts"]) > CLUSTER_WINDOW_HOURS * 3600:
                    continue
                score, evidence = pair_score(item, member)
                if evidence and score > peak:
                    peak = score
            if peak > best_score:
                best, best_score = c, peak
        if best is not None and best_score >= threshold:
            best["items"].append(item)
        else:
            clusters.append({"items": [item]})
    return clusters


def collapse(clusters):
    stories = []
    for idx, c in enumerate(clusters):
        items = sorted(c["items"], key=lambda x: -x["ts"])
        srcs, seen = [], set()
        for it in items:
            if it["source"] in seen:
                continue
            seen.add(it["source"])
            srcs.append(it)

        def title_rank(it):
            caps = sum(1 for w in it["title"].split() if w.isupper() and len(w) > 3)
            return (caps, len(it["title"]))

        lead = sorted(srcs, key=title_rank)[0] if srcs else items[0]
        lean_counts, topic_counts = {}, {}
        for it in srcs:
            lean_counts[it["lean"]] = lean_counts.get(it["lean"], 0) + 1
        for it in items:
            topic_counts[it["topic"]] = topic_counts.get(it["topic"], 0) + 1

        stories.append({
            "id": "s%d" % idx,
            "title": lead["title"],
            "lead": lead["url"],
            "ts": items[0]["ts"],
            "count": len(items),
            "sourceCount": len(srcs),
            "topic": max(topic_counts.items(), key=lambda kv: kv[1])[0],
            "image": next((it["image"] for it in srcs if it["image"]), ""),
            "items": srcs,
            "leads": lean_counts,
        })
    return stories


def story_rank(story, now_ts):
    hours = max(0.0, (now_ts - story["ts"]) / 3600.0)
    freshness = max(0.0, 1.0 - hours / MAX_AGE_HOURS)
    spread = math.log2(1 + story["sourceCount"])
    return 2.6 * spread + 3.0 * freshness


# --------------------------------------------------------------------------- #
# 快照
# --------------------------------------------------------------------------- #
def collect():
    now = datetime.now(timezone.utc)
    now_ts = int(now.timestamp())
    started = time.time()

    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(fetch_source, SOURCES))

    items, status = [], []
    for source, rows, error, elapsed in results:
        status.append({
            "id": source["id"], "name": source["name"], "short": source["short"],
            "lean": source["lean"], "home": source["home"],
            "ok": error is None and bool(rows), "error": error,
            "count": len(rows), "elapsed": elapsed,
        })
        for row in rows:
            row.update({"lean": source["lean"], "sourceName": source["name"],
                        "short": source["short"], "home": source["home"]})
            if not row.get("topic"):
                row["topic"] = classify_topic(row["title"], row["summary"])
            items.append(row)

    by_url = {}
    for it in items:
        key = it["url"].split("?")[0].rstrip("/")
        prev = by_url.get(key)
        if prev is None or it["ts"] > prev["ts"]:
            by_url[key] = it
    items = [it for it in by_url.values() if it["ts"] and now_ts - it["ts"] <= MAX_AGE_HOURS * 3600]

    prepare(items)
    clusters = cluster_items(items)
    stories = collapse(clusters)
    stories.sort(key=lambda s: -story_rank(s, now_ts))
    for i, s in enumerate(stories):
        s["rank"] = i + 1

    latest = sorted(items, key=lambda x: -x["ts"])[:600]
    for it in items:
        for k in ("_all", "_key", "_digest"):
            it.pop(k, None)

    # 只把前端真正用到的字段发出去，减小响应体
    keep = ("title", "url", "short", "sourceName", "source", "lean", "ts", "topic", "image")
    def trim(it):
        return {k: it.get(k, "") for k in keep}

    for s in stories:
        s["items"] = [trim(it) for it in s["items"]]
    latest = [trim(it) for it in latest]

    return {
        "ready": True,
        "generatedAt": now.isoformat(),
        "generatedTs": now_ts,
        "tookMs": int((time.time() - started) * 1000),
        "windowHours": MAX_AGE_HOURS,
        "stats": {
            "sourcesOk": sum(1 for s in status if s["ok"]),
            "sourcesTotal": len(status),
            "items": len(items),
            "stories": len(stories),
            "multiSource": sum(1 for s in stories if s["sourceCount"] > 1),
        },
        "sources": status,
        "stories": stories,
        "latest": latest,
    }


class Snapshot(object):
    def __init__(self):
        self._lock = threading.Lock()
        self._data = None

    def get(self):
        with self._lock:
            return self._data

    def refresh(self):
        try:
            data = collect()
            with self._lock:
                self._data = data
            print("[sortwater] %d/%d 源 · %d 条 · %d 事件（多源 %d）· %.1fs" % (
                data["stats"]["sourcesOk"], data["stats"]["sourcesTotal"], data["stats"]["items"],
                data["stats"]["stories"], data["stats"]["multiSource"],
                data["tookMs"] / 1000.0), flush=True)
        except Exception as e:
            print("[sortwater] 刷新失败：%s" % e, flush=True)


SNAPSHOT = Snapshot()


def start_background_refresh():
    def loop():
        while True:
            SNAPSHOT.refresh()
            time.sleep(REFRESH_SECONDS)
    threading.Thread(target=loop, name="sortwater-refresh", daemon=True).start()


# --------------------------------------------------------------------------- #
# 调试入口
# --------------------------------------------------------------------------- #
def _debug():
    data = collect()
    print(json.dumps(data["stats"], indent=2, ensure_ascii=False))
    print("\n---- 多源事件 ----")
    for s in [x for x in data["stories"] if x["sourceCount"] > 1][:20]:
        print("[%d 源] %s" % (s["sourceCount"], s["title"][:100]))
        for it in s["items"][:6]:
            print("      - %-14s %s" % (it["short"], it["title"][:88]))
    print("\n---- 单源事件（抽样，检查是否被拆散）----")
    for s in [x for x in data["stories"] if x["sourceCount"] == 1][:25]:
        print("  %-14s %s" % (s["items"][0]["short"], s["title"][:100]))


if __name__ == "__main__":
    _debug()
