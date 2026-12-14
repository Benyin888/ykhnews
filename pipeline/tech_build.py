# -*- coding: utf-8 -*-
"""
科技首页 · 无人工编辑的聚合与排序

目标：不做人工终审，只用「多源印证 + 源权威 + 时新度 + 细节密度 + 讨论热度」
拼出一个接近 Techmeme 形状的科技首页，并且能自我说明为什么这样排。

关键教训（来自前几轮实验）：
  · 输入面决定上限：只抓 15 个 RSS，覆盖不到 Techmeme top20 的 1/4；
    必须用 Google News 把 Bloomberg / WSJ / Reuters 这些被封的源「侧面」接进来。
  · 不筛类型，首页会被优惠券和单品测评占满。
  · 跨源印证要设上限，否则会被分发灌水顶穿。
"""
import html as H
import json
import math
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
SSL_CTX = ssl._create_unverified_context()
NOW = datetime.now(timezone.utc)
CST = timezone(timedelta(hours=8))
TODAY = NOW.astimezone(CST).strftime("%Y-%m-%d")
DAYS_BACK = int(sys.argv[1]) if len(sys.argv) > 1 else 7

# ---------------- 信源 ----------------
# 权重：模仿 Techmeme Leaderboard 的「谁最常产出被引用的新闻」
RSS = {
    "TechCrunch": ("https://techcrunch.com/feed/", 0.86),
    "The Verge": ("https://www.theverge.com/rss/index.xml", 0.82),
    "Ars Technica": ("https://feeds.arstechnica.com/arstechnica/index", 0.82),
    "Wired": ("https://www.wired.com/feed/rss", 0.78),
    "CNBC Tech": ("https://www.cnbc.com/id/19854910/device/rss/rss.html", 0.84),
    "MIT Tech Review": ("https://www.technologyreview.com/feed/", 0.86),
    "The Register": ("https://www.theregister.com/headlines.atom", 0.70),
    "VentureBeat": ("https://venturebeat.com/feed/", 0.60),
    "GeekWire": ("https://www.geekwire.com/feed/", 0.55),
    "9to5Mac": ("https://9to5mac.com/feed/", 0.55),
    "404 Media": ("https://www.404media.co/rss/", 0.62),
    "Stratechery": ("https://stratechery.com/feed/", 0.75),
    "Daring Fireball": ("https://daringfireball.net/feeds/main", 0.65),
    "Simon Willison": ("https://simonwillison.net/atom/everything/", 0.55),
    "OpenAI Blog": ("https://openai.com/news/rss.xml", 0.72),
    "Google AI Blog": ("https://blog.google/technology/ai/rss/", 0.66),
    # 商业与贸易媒体：Techmeme 的头条大量来自这一层
    "Financial Times": ("https://www.ft.com/rss/home", 0.95),
    "The Economist": ("https://www.economist.com/finance-and-economics/rss.xml", 0.90),
    "Axios": ("https://api.axios.com/feed/", 0.82),
    "Fortune": ("https://fortune.com/feed/", 0.76),
    "Business Insider": ("https://www.businessinsider.com/rss", 0.74),
    "Nikkei Asia": ("https://asia.nikkei.com/rss/feed/nar", 0.80),
    "SCMP Tech": ("https://www.scmp.com/rss/91/feed", 0.70),
    "Politico Tech": ("https://rss.politico.com/technology.xml", 0.72),
    # 半导体 / 基础设施 / 加密
    "EE Times": ("https://www.eetimes.com/feed/", 0.62),
    "Light Reading": ("https://www.lightreading.com/rss.xml", 0.56),
    "Tom's Hardware": ("https://www.tomshardware.com/feeds/all", 0.55),
    "The Next Platform": ("https://www.nextplatform.com/feed/", 0.50),
    "The Block": ("https://www.theblock.co/rss.xml", 0.55),
}

# Google News：把被封的源侧面接进来
GN_QUERIES = {
    "Bloomberg": 'site:bloomberg.com technology when:1d',
    "WSJ": 'site:wsj.com tech when:1d',
    "Reuters": 'site:reuters.com technology when:1d',
    "The Information": 'site:theinformation.com when:2d',
    "BigTech": '(OpenAI OR Anthropic OR Nvidia OR Apple OR Google OR Meta OR Microsoft) when:1d',
    "AI": '"artificial intelligence" (launch OR model OR deal) when:1d',
    "Startup": '(raises OR "series b" OR "series c" OR acquires) tech when:1d',
    # 以下针对 Techmeme 头条的构成：并购、融资、芯片、监管、人事
    "M&A": '(acquires OR acquisition OR "to buy" OR merger) (tech OR software OR chip OR AI) when:2d',
    "Funding": '("series a" OR "series b" OR "series c" OR raises OR valuation) (AI OR software OR chip) when:2d',
    "Chips": '(chip OR semiconductor OR GPU OR foundry OR HBM) when:2d',
    "Policy": '(antitrust OR "export control" OR lawsuit OR settlement) (tech OR AI OR chip) when:2d',
    "Exec": '(steps down OR resigns OR appoints OR hires) (CEO OR CTO OR chief) tech when:2d',
    "Axios": 'site:axios.com when:2d',
    "Fortune": 'site:fortune.com tech when:2d',
    "BI": 'site:businessinsider.com tech when:2d',
}

# 查询窗口跟着 DAYS_BACK 走（默认 7 天），别让 when:1d 把 7 天窗口里的老稿挡在门外
GN_QUERIES = {k: re.sub(r"when:\d+d", "when:%dd" % DAYS_BACK, v) for k, v in GN_QUERIES.items()}

# Google News 的机房灌水与垃圾站
PUB_BLOCK = {
    "kalkine", "wowtale", "urban acres", "theopenpress", "biggo", "cryptoslate",
    "mlq.ai", "simply wall st", "seeking alpha", "yeni safak", "anadolu",
    "hoodline", "journalarta", "the hans india", "merced sun-star",
    "marketbeat", "zacks", "insider monkey", "investing.com", "benzinga",
    "stocktitan", "gurufocus", "tipranks", "yahoo finance", "motley fool",
}

JUNK = re.compile(
    r"(promo code|discount code|coupon|deal:|deals:|save \d+%|\d+% off|"
    r"best .* of 20\d\d|gift guide|gift ideas|best gifts|prime day|black friday|"
    r"cyber monday|how to watch|we tested|hands-on|review:|"
    r"should you buy|better buy|price target|undervalued|overvalued|"
    r"stock (alert|movement|price)|here'?s what happened|"
    r"most-read|most read|obituar|horoscope|lottery|weather|"
    r"deal of the day|sale:|must-buy|shares (rose|fell|jumped|slid)|time to take profit|"
    r"down \\d+% from|is .* a buy|stock (rose|fell|jumped)|market (fell|rose)|"
    r"top stories:|what.s new in|everything you need to know|"
    r"if you had invested|rally (fades|faded)|markets turn|shares of|"
    r"\$[A-Z]{2,}\b|stock market|earnings preview|analyst says|"
    r"police|officer|sheriff|sentenced|honoring|"
    r"\betf\b|podcast:?|if you file|how to get up to)", re.I)

# 必须命中一个科技实体或科技词，否则是警察新闻/政治新闻漏进来
TECH_REQ = re.compile(
    r"\b(ai|artificial intelligence|llm|model|chatgpt|openai|anthropic|nvidia|apple|google|meta|microsoft|"
    r"amazon|tesla|chip|chipset|semiconductor|gpu|cloud|software|app|platform|startup|robot|cyber|breach|hack|"
    r"crypto|bitcoin|data center|algorithm|iphone|android|windows|linux|quantum|satellite|spacex|starlink|"
    r"iphone|ios|macos|gemini|claude|gpt|deepmind|xai|bytedance|tiktok|alibaba|tencent|huawei|samsung|"
    r"uber|airbnb|stripe|figma|databricks|salesforce|oracle|intel|amd|broadcom|tsmc|asml)\b", re.I)

STOP = set("""
a an the and or but if then than that this these those of in on at to for from by with as is are
was were be been being it its he she they we you i not no nor so such very can could would should
may might must will just about into over after before more most other some any what which who whom
when where why how all both each few many own same too also there here their his her your our us
them him has have had do does did done gets get got says said say new now amid via out up down off
again once per one two three first last year years day days today still yet even back top told
according report reports reported news update updates s t com www http https amp says
""".split())

SYN = {
    "acquires": "acquire", "acquired": "acquire", "acquisition": "acquire", "buys": "acquire",
    "bought": "acquire", "purchase": "acquire", "merger": "acquire",
    "raises": "invest", "raised": "invest", "funding": "invest", "valuation": "invest",
    "valued": "invest", "invests": "invest", "investment": "invest",
    "launches": "launch", "launched": "launch", "unveils": "launch", "announces": "launch",
    "announced": "launch", "releases": "launch", "introduces": "launch", "debuts": "launch",
    "sues": "sue", "sued": "sue", "lawsuit": "sue", "litigation": "sue",
    "layoffs": "layoff", "layoff": "layoff", "cuts": "layoff", "cutting": "layoff",
    "resigns": "resign", "resigned": "resign", "steps": "resign", "quits": "resign",
    "hires": "hire", "hired": "hire", "appoints": "hire", "named": "hire",
    "ai": "ai", "artificial": "ai", "intelligence": "ai", "llm": "ai", "llms": "ai",
    "chatbot": "ai", "model": "model", "models": "model",
    "outage": "outage", "down": "outage", "breach": "breach", "hacked": "breach",
    "hack": "breach", "leak": "breach", "leaked": "breach", "flaw": "breach",
    "prices": "price", "pricing": "price", "cost": "price", "costs": "price",
    "bans": "ban", "banned": "ban", "blocks": "ban", "blocked": "ban",
}


def tokens(title):
    t = re.sub(r"[’']s\b", "", (title or "").lower())
    t = re.sub(r"[^a-z0-9$%. ]+", " ", t)
    out = []
    for w in t.split():
        w = w.strip(".")
        if not w or w in STOP or len(w) < 2:
            continue
        w = SYN.get(w, w)
        if len(w) > 4 and w.endswith("ing"):
            w = w[:-3]
        elif len(w) > 3 and w.endswith("ed"):
            w = w[:-2]
        elif len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        out.append(w)
    return out


def get(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as r:
        return r.read()


def _local(el):
    return el.tag.split("}")[-1]


def parse_feed(name, body):
    out = []
    try:
        root = ET.fromstring(body)
    except Exception:
        return out
    for it in root.iter():
        if _local(it) not in ("item", "entry"):
            continue
        title = link = pub = desc = ""
        for ch in it:
            t = _local(ch)
            if t == "title":
                title = (ch.text or "").strip()
            elif t == "link":
                link = (ch.text or "").strip() or ch.get("href", "")
            elif t in ("pubDate", "updated", "published", "date"):
                pub = (ch.text or "").strip()
            elif t in ("description", "summary"):
                desc = re.sub(r"<[^>]+>", " ", ch.text or "")
        if title and link:
            out.append(dict(src=name, title=title, link=link, pub=pub,
                            desc=re.sub(r"\s+", " ", desc).strip()[:200]))
    return out


def parse_pub(s):
    import email.utils
    try:
        dt = email.utils.parsedate_to_datetime(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        try:
            return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)
        except Exception:
            return None


def fetch_rss():
    def one(item):
        name, (url, w) = item
        for _ in range(2):
            try:
                return name, parse_feed(name, get(url)), ""
            except Exception as e:
                err = str(e)[:40]
                time.sleep(1)
        return name, [], err
    with ThreadPoolExecutor(max_workers=8) as ex:
        return list(ex.map(one, RSS.items()))


def fetch_gnews():
    out = []

    def one(item):
        label, q = item
        url = ("https://news.google.com/rss/search?q=" + urllib.parse.quote(q)
               + "&hl=en-US&gl=US&ceid=US:en")
        try:
            items = parse_feed(label, get(url))
        except Exception:
            return
        for it in items:
            t = it["title"]
            pub = ""
            if " - " in t:
                t, pub = t.rsplit(" - ", 1)
            it["title"] = t.strip()
            it["src"] = f"GN:{label}"
            it["pub_src"] = pub.strip()
            out.append(it)

    with ThreadPoolExecutor(max_workers=4) as ex:
        list(ex.map(one, GN_QUERIES.items()))
    return out


def fetch_hn():
    try:
        data = json.loads(get("https://hn.algolia.com/api/v1/search?tags=front_page&hitsPerPage=80"))
        return [(h.get("title") or "", h.get("points") or 0) for h in data.get("hits", [])]
    except Exception:
        return []


SRC_W = {k: v[1] for k, v in RSS.items()}
GN_W = {"Bloomberg": 1.0, "WSJ": 1.0, "Reuters": 0.95, "The Information": 1.0,
        "BigTech": 0.85, "AI": 0.8, "Startup": 0.75}
NUM = re.compile(r"\$\s?\d|\d+\s?(million|billion|m\b|bn\b)|\d+\s?(people|users|jobs|%|fold)")


def weight_of(it):
    if it["src"].startswith("GN:"):
        return GN_W.get(it["src"][3:], 0.7)
    return SRC_W.get(it["src"], 0.5)


def collect():
    t0 = time.time()
    print("[1/4] 抓取 RSS ...")
    feeds = fetch_rss()
    pool = []
    for name, items, err in feeds:
        pool.extend(items)
        print(f"      {name:<16} {len(items):>3} {err}")

    print("[2/4] Google News ...")
    gn = fetch_gnews()
    pool.extend(gn)
    print(f"      {len(gn)} 条（{len(GN_QUERIES)} 个查询）")

    print("[3/4] 清洗 ...")
    hn = fetch_hn()
    docs, dropped = [], Counter()
    for it in pool:
        dt = parse_pub(it["pub"])
        if not dt:
            dropped["无时间"] += 1
            continue
        age = (NOW - dt).total_seconds() / 3600
        if age > DAYS_BACK * 24:
            dropped["超窗口"] += 1
            continue
        if it["src"].startswith("GN:"):
            p = (it.get("pub_src") or "").lower()
            if any(b in p for b in PUB_BLOCK):
                dropped["黑名单源"] += 1
                continue
        if JUNK.search(it["title"]):
            dropped["导购/测评/荐股"] += 1
            continue
        if not TECH_REQ.search(it["title"] + " " + it["desc"]):
            dropped["非科技"] += 1
            continue
        toks = tokens(it["title"])
        if len(toks) < 3:
            dropped["标题过短"] += 1
            continue
        it["age"] = age
        it["toks"] = toks
        it["tset"] = set(toks)
        docs.append(it)
    print(f"      {len(docs)} 条（丢弃 {dict(dropped)}）")

    print("[4/4] 聚类 + 打分 ...")
    N = len(docs)
    df = Counter()
    for d in docs:
        for w in d["tset"]:
            df[w] += 1
    idf = {w: math.log(1 + N / c) for w, c in df.items()}

    docs.sort(key=lambda d: d["age"])
    clusters = []
    for d in docs:
        best, best_s = None, 0.0
        for c in clusters:
            if abs(d["age"] - c["lead"]["age"]) > 20:
                continue
            shared = d["tset"] & c["toks"]
            ev = [w for w in shared if idf.get(w, 0) > 1.2]
            ent_shared = [w for w in shared if idf.get(w, 0) > 2.6]
            if len(ev) < 2 and not ent_shared:
                continue
            inter = sum(idf.get(w, 1) for w in shared)
            union = sum(idf.get(w, 1) for w in (d["tset"] | c["toks"]))
            dice = 2 * inter / union if union else 0
            if dice > best_s:
                best, best_s = c, dice
        if best and best_s >= 0.34:
            best["items"].append(d)
            best["toks"] |= d["tset"]
        else:
            clusters.append(dict(lead=d, toks=set(d["tset"]), items=[d]))

    events = []
    for c in clusters:
        items = c["items"]
        pubs = []
        for i in items:
            p = i.get("pub_src") or i["src"]
            pubs.append(p)
        distinct = len(set(pubs))
        auth = max(weight_of(i) for i in items)
        lead = max(items, key=lambda i: weight_of(i))
        age = min(i["age"] for i in items)
        corr_n = min(1.0, math.log2(1 + distinct) / 2.4)
        rec = math.exp(-age / (DAYS_BACK * 24.0 / 4.0))
        spec = 1.0 if NUM.search(lead["title"]) else 0.0
        hnpts = 0
        for t, p in hn:
            if len(set(tokens(t)) & lead["tset"]) >= 3:
                hnpts = max(hnpts, p)
        soc = min(1.0, math.log2(1 + hnpts) / 7.0)
        score = (0.34 * corr_n + 0.24 * auth + 0.20 * rec
                 + 0.12 * spec + 0.10 * soc)
        events.append(dict(lead=lead, items=items, pubs=pubs, distinct=distinct,
                           auth=auth, age=age, hn=hnpts, score=score,
                           parts=dict(corr=corr_n, auth=auth, rec=rec, spec=spec, soc=soc)))

    events.sort(key=lambda e: -e["score"])

    # 同事件再合并：标题共用两个稀有词，就算同一件事
    merged = []
    for e in events:
        dup = None
        for m in merged:
            shared = [w for w in (set(e["lead"]["toks"]) & set(m["lead"]["toks"]))
                      if idf.get(w, 0) > 2.0]
            if len(shared) >= 2:
                dup = m
                break
        if dup:
            dup["items"].extend(e["items"])
            dup["distinct"] = len({(i.get("pub_src") or i["src"]) for i in dup["items"]})
            continue
        merged.append(e)
    events = merged
    events.sort(key=lambda e: -e["score"])

    # 多样性：同一主导源最多 2 条
    picked, cap = [], Counter()
    for e in events:
        key = e["lead"].get("pub_src") or e["lead"]["src"]
        if cap[key] >= 2:
            continue
        picked.append(e)
        cap[key] += 1
        if len(picked) >= 25:
            break
    print(f"      {len(events)} 个事件，取前 {len(picked)}（{round(time.time()-t0,1)}s）")
    return picked, len(pool), len(docs), dropped


# ---------------- 与 Techmeme 对比 ----------------
def compare(picked):
    try:
        tm = parse_feed("Techmeme", get("https://www.techmeme.com/feed.xml"))
    except Exception as e:
        print("Techmeme 抓取失败:", e)
        return None
    rows, hit = [], 0
    for n, t in enumerate(tm[:20], 1):
        tt = set(tokens(t["title"]))
        best, best_d = None, 0.0
        for rank, e in enumerate(picked, 1):
            for i in e["items"]:
                inter = tt & i["tset"]
                ev = [w for w in inter if len(w) > 3]
                if len(ev) < 3:
                    continue
                d = 2 * len(ev) / max(1, len(tt | i["tset"]))
                if d > best_d:
                    best, best_d = rank, d
        if best:
            hit += 1
        rows.append((n, best, best_d, t["title"]))
    print("\n--- 对照 Techmeme ---")
    for n, rank, d, title in rows:
        mark = f"命中 #{rank}" if rank else "未命中"
        print(f"{n:>2} {mark:<10} sim={d:.2f}  {title[:76]}")
    print(f"覆盖 {hit}/{len(rows)}")
    return dict(rows=rows, hit=hit, total=len(rows))


CSS = """
:root{--ink:#111318;--ink2:#4b5563;--ink3:#8b93a1;--line:#e6e4df;--bg:#fbfaf8;
--accent:#1a5c8a;--soft:#eef3f8}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
font:16px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif}
.wrap{max-width:820px;margin:0 auto;padding:0 22px 90px}
header{padding:52px 0 22px;border-bottom:2px solid var(--ink)}
.kicker{font-size:11.5px;letter-spacing:.2em;text-transform:uppercase;color:var(--accent);font-weight:700}
h1{font-size:30px;margin:8px 0 10px;letter-spacing:-.01em}
.meta{font-size:12.5px;color:var(--ink3);display:flex;gap:16px;flex-wrap:wrap}
ol.news{list-style:none;counter-reset:n;padding:0;margin:26px 0 0}
ol.news li{counter-increment:n;padding:15px 0 14px 34px;position:relative;
border-bottom:1px solid var(--line)}
ol.news li::before{content:counter(n);position:absolute;left:0;top:16px;
font-size:12px;color:var(--ink3);font-variant-numeric:tabular-nums;font-weight:600}
ol.news h2{font-size:17.5px;line-height:1.45;margin:0 0 5px;font-weight:600}
ol.news h2 a{color:var(--ink);text-decoration:none}
ol.news h2 a:hover{color:var(--accent)}
.sub{font-size:12.5px;color:var(--ink3);display:flex;gap:10px;flex-wrap:wrap;align-items:center}
.sub b{color:var(--ink2);font-weight:600}
.sub a{color:var(--ink3)}
.tag{background:var(--soft);color:var(--accent);padding:1px 7px;border-radius:3px;
font-size:11px;font-weight:700}
footer{margin-top:56px;padding-top:18px;border-top:1px solid var(--line);
font-size:12px;color:var(--ink3);line-height:1.8}
"""


def render(picked, pool_n, doc_n, dropped, cmp_):
    lis = ""
    for e in picked:
        lead = e["lead"]
        others = e["distinct"] - 1
        parts = e["parts"]
        lis += f"""<li>
<h2><a href="{H.escape(lead['link'])}" target="_blank" rel="noopener">{H.escape(lead['title'])}</a></h2>
<div class="sub"><b>{H.escape(lead.get('pub_src') or lead['src'])}</b>
<span>{e['age']:.0f}h</span>
{'<span class="tag">' + str(others) + ' 家同题</span>' if others > 0 else ''}
{'<span class="tag">HN ' + str(e['hn']) + '</span>' if e['hn'] else ''}
<span>印证 {parts['corr']:.2f} · 权威 {parts['auth']:.2f} · 时新 {parts['rec']:.2f}</span>
</div></li>"""
    cmp_html = ""
    if cmp_:
        cmp_html = (f'<p><b>与 Techmeme 对照</b>：它当前前 20 条里，本页覆盖 '
                    f'{cmp_["hit"]}/{cmp_["total"]} 条。</p>')
    return f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>科技首页 · {TODAY}</title><style>{CSS}</style></head><body><div class="wrap">
<header><p class="kicker">Tech Front Page · 算法排序，无人工终审</p>
<h1>科技首页</h1>
<div class="meta"><span>{TODAY}</span><span>窗口 {DAYS_BACK} 天</span>
<span>抓取 {pool_n} 条</span><span>入池 {doc_n} 条</span>
<span>丢弃 {sum(dropped.values())} 条</span></div></header>
<ol class="news">{lis}</ol>
<footer>
<p><b>排序</b>：0.34×多源印证 + 0.24×源权威 + 0.20×时新 + 0.12×细节密度 + 0.10×讨论热度；
同一主导源最多 2 条。</p>
<p><b>丢弃</b>：{H.escape(json.dumps(dropped, ensure_ascii=False))}</p>
{cmp_html}
<p>只放标题与链接，不转载正文。</p>
</footer></div></body></html>"""


def main():
    picked, pool_n, doc_n, dropped = collect()
    cmp_ = compare(picked)
    os.makedirs("out", exist_ok=True)
    with open(f"out/{TODAY}.html", "w", encoding="utf-8") as f:
        f.write(render(picked, pool_n, doc_n, dropped, cmp_))
    with open(f"out/{TODAY}.json", "w", encoding="utf-8") as f:
        json.dump([dict(title=e["lead"]["title"], link=e["lead"]["link"],
                        src=e["lead"].get("pub_src") or e["lead"]["src"],
                        age=round(e["age"], 1), distinct=e["distinct"],
                        hn=e["hn"], score=round(e["score"], 3)) for e in picked],
                  f, ensure_ascii=False, indent=1)
    print(f"\n写出 out/{TODAY}.html")
    print("\n--- 本页前 15 ---")
    for n, e in enumerate(picked[:15], 1):
        print(f"{n:>2}. [{e['score']:.3f}] ({e['distinct']}源/{e['age']:.0f}h) "
              f"{e['lead']['title'][:78]}")


if __name__ == "__main__":
    main()
