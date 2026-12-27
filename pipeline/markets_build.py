# -*- coding: utf-8 -*-
"""
Markets（证券）栏目：每 10 分钟抓一次中美主要金融网站 + 监管机构的标题，聚合排序。

    直连源 11 个（CNBC / MarketWatch / WSJ Markets / FT Markets / Nasdaq / Seeking Alpha /
                SEC / Federal Reserve / 华尔街见闻 / 新浪财经 / 界面新闻）
    Google News 定向查询 17 组（中国 12 组 + 美国 5 组）—— 补被封的站和监管动态

铁律：**标题原文照搬，不翻译**。英文标题保持英文，中文标题保持中文。
点击跳回原站，不转载正文。

用法：
    python pipeline/markets_build.py --out ../static/markets.html
    python pipeline/markets_build.py --out ../static/markets.html --limit 60
"""

import argparse
import email.utils
import html as H
import json
import math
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

from render import TEMPLATE  # noqa: E402  复用同一套 Sortwater 页面外壳
from gn_resolve import load_cache as gn_load, resolve_many as gn_resolve_many, save_cache as gn_save  # noqa: E402

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
HEADERS = {"User-Agent": UA, "Accept": "*/*", "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8"}
TIMEOUT = 14
MAX_ITEMS = 40

# id, 显示名, 语言, 地区, 类型(media/regulator), 权重, 源地址
DIRECT = [
    ("cnbc-markets", "CNBC Markets", "en", "us", "media", 1.00,
     "https://www.cnbc.com/id/20910258/device/rss/rss.html"),
    ("cnbc-finance", "CNBC Finance", "en", "us", "media", 0.95,
     "https://www.cnbc.com/id/10000664/device/rss/rss.html"),
    ("marketwatch", "MarketWatch", "en", "us", "media", 1.00,
     "https://feeds.marketwatch.com/marketwatch/topstories/"),
    ("wsj-markets", "WSJ Markets", "en", "us", "media", 1.05,
     "https://feeds.a.dj.com/rss/RSSMarketsMain.xml"),
    ("ft-markets", "FT Markets", "en", "us", "media", 1.05,
     "https://www.ft.com/markets?format=rss"),
    ("ft-commodities", "FT Commodities", "en", "us", "media", 1.00,
     "https://www.ft.com/commodities?format=rss"),
    ("nasdaq", "Nasdaq", "en", "us", "media", 0.95,
     "https://www.nasdaq.com/feed/rssoutbound?category=Markets"),
    ("nasdaq-commodities", "Nasdaq Commodities", "en", "us", "media", 0.95,
     "https://www.nasdaq.com/feed/rssoutbound?category=Commodities"),
    ("nasdaq-options", "Nasdaq Options", "en", "us", "media", 0.95,
     "https://www.nasdaq.com/feed/rssoutbound?category=Options"),
    ("seekingalpha", "Seeking Alpha", "en", "us", "media", 0.85,
     "https://seekingalpha.com/market_currents.xml"),
    ("sec-press", "SEC", "en", "us", "regulator", 1.35,
     "https://www.sec.gov/news/pressreleases.rss"),
    ("fed-press", "Federal Reserve", "en", "us", "regulator", 1.40,
     "https://www.federalreserve.gov/feeds/press_all.xml"),
    ("fed-monetary", "Federal Reserve", "en", "us", "regulator", 1.40,
     "https://www.federalreserve.gov/feeds/press_monetary.xml"),
    ("wallstreetcn", "华尔街见闻", "zh", "cn", "media", 1.00,
     "https://dedicated.wallstreetcn.com/rss.xml"),
    ("sina-finance", "新浪财经", "zh", "cn", "media", 0.95,
     "https://rss.sina.com.cn/news/china/focus15.xml"),
    ("jiemian", "界面新闻", "zh", "cn", "media", 0.95,
     "https://a.jiemian.com/index.php?m=article&a=rss"),
]


def _gn(query, region, lang):
    hl, gl, ceid = (("zh-CN", "CN", "CN:zh-Hans") if lang == "zh"
                    else ("en-US", "US", "US:en"))
    url = ("https://news.google.com/rss/search?q=" + urllib.parse.quote(query)
           + "&hl=" + hl + "&gl=" + gl + "&ceid=" + ceid)
    return url


# Google News 定向查询（补齐被封的凤凰、证券时报、财新、上交所等 + 监管动态）
QUERIES = [
    ("证监会", "cn"), ("A股", "cn"), ("港股", "cn"), ("中国人民银行 货币政策", "cn"),
    ("上交所", "cn"), ("深交所", "cn"), ("金融监管总局", "cn"),
    ("site:stcn.com", "cn"), ("site:caixin.com 金融", "cn"),
    ("基金 公告", "cn"), ("债券 违约", "cn"), ("IPO 上市", "cn"),
    ("SEC", "us"), ("Federal Reserve", "us"), ("Nasdaq", "us"), ("IPO", "us"),
    ("SEC CFTC FINRA enforcement", "us"),
    # 期货 / 期权（不能只有股票）
    ("期货", "cn"), ("期权", "cn"), ("商品期货", "cn"), ("原油期货", "cn"),
    ("黄金期货", "cn"), ("股指期货", "cn"), ("上期所", "cn"), ("大商所", "cn"),
    ("郑商所", "cn"), ("中金所", "cn"), ("ETF期权", "cn"),
    ("futures trading", "us"), ("options trading", "us"), ("CFTC", "us"), ("Cboe", "us"),
    ("crude oil futures", "us"), ("gold futures", "us"), ("CME Group", "us"),
]

REG_KEYWORDS = {
    "zh": ["证监会", "上交所", "深交所", "北交所", "港交所", "央行", "中国人民银行", "降准", "降息",
           "加息", "利率", "汇率", "A股", "港股", "美股", "纳斯达克", "道指", "标普", "IPO", "上市",
           "退市", "并购", "重组", "财报", "业绩", "分红", "回购", "增发", "配股", "债券", "基金",
           "信托", "期货", "期权", "注册制", "监管", "处罚", "立案", "调查", "罚单", "公告", "券商",
           "投行", "融资", "估值", "涨停", "跌停", "市值", "股东", "减持", "增持", "解禁", "违约",
           "爆雷", "银行", "保险", "证券", "审计", "商誉"],
    "en": ["SEC", "Fed", "Federal Reserve", "rate", "inflation", "treasury", "yield", "IPO",
           "merger", "acquisition", "earnings", "revenue", "profit", "dividend", "buyback",
           "stock", "shares", "bond", "fund", "ETF", "market", "Nasdaq", "NYSE", "S&P",
           "Dow", "regulation", "fine", "lawsuit", "probe", "investigation", "delisting",
           "bankruptcy", "default", "bank", "insurance", "broker", "trading", "tariff",
           "dollar", "yuan", "PBOC", "CSRC", "HKEX", "futures", "options", "audit", "reverse"],
}

CN_REGIONS = {"cn", "hk"}
TAG = {"us": "U.S.", "cn": "China", "hk": "Hong Kong"}

# 期货 / 期权识别：让衍生品单独成块，别被股票条目淹没
OPT_ZH = ("期权", "权证", "备兑", "认沽", "认购", "波动率")
OPT_PHRASES_EN = ("options market", "options trading", "options traders", "options volume", "options activity",
                  "options chain", "options expiry", "options expiration", "options data", "options show",
                  "options imply", "options-implied", "options bets", "options positions", "call options",
                  "put options", "0dte", "vix", "cboe", "strike price", "open interest", "implied volatility")
STRONG_ZH = ("上期所", "大商所", "郑商所", "中金所", "广期所", "交割", "持仓", "基差",
             "套保", "套期保值", "合约", "原油", "金价", "黄金期货", "白银期货", "商品", "焦煤",
             "焦炭", "碳酸锂", "集运", "豆粕", "螺纹钢", "铁矿石", "天然气", "燃油")
STRONG_EN = ("cftc", "cme group", "cme", "cboe", "crude", "wti", "brent", "natural gas", "soybean",
             "soybeans", "copper futures", "gold futures", "silver futures", "corn futures",
             "wheat futures", "cocoa", "sugar", "coffee", "commodit", "iron ore", "rebar", "lithium",
             "open interest", "vix")
FUT_EN_WORDS = ("futures", "crude", "wti", "brent", "natural gas", "soybean", "soybeans",
                "copper", "gold", "silver", "corn", "wheat", "cocoa", "coffee", "commodit", "iron ore",
                "rebar", "lithium")
# 商品/期权类直连源：标题不带关键词也按来源归类（如 "Gold Drifts Lower..."）
SRC_CAT = {"ft-commodities": "futures", "nasdaq-commodities": "futures", "nasdaq-options": "options"}

# 「美股盘前 / 股指期货」这类预览不算真·衍生品（还是要显示，但排到后面）
PREVIEW_RE = re.compile(r"(美股前瞻|盘前|盘后|Stock Market Today|Stock market today|premarket|pre-market|"
                        r"Wall Street Futures|Stock Futures|Nasdaq futures|Dow futures|S&P 500 Futures|"
                        r"股指期货|纳指期货|道指期货|标普.{0,6}期货)", re.I)


def is_options(title):
    t = title.lower()
    if any(k in title for k in OPT_ZH):
        return True
    return any(k in t for k in OPT_PHRASES_EN)


def is_futures(title):
    if "期货" in title:
        return True
    t = title.lower()
    if any(k in title for k in STRONG_ZH) or any(k in t for k in STRONG_EN):
        return True
    if re.search(r"\bfutures\b", t):
        return True
    return any(k in t for k in FUT_EN_WORDS)


def categorize(title):
    """返回 options / futures / ''（其它归到主列表）。"""
    if is_options(title):
        return "options"
    if is_futures(title):
        return "futures"
    return ""


def strong_deriv(title):
    """真·衍生品（商品 / 期权 / 交易所 / 监管），用来把「美股盘前期货」这类压到后面。"""
    t = title.lower()
    if any(k in title for k in STRONG_ZH) or any(k in t for k in STRONG_EN) or is_options(title):
        return True
    if ("期货" in title or re.search(r"\bfutures\b", t)) and not PREVIEW_RE.search(title):
        return True
    return False


# ---------------- 顶部行情条（CNBC 报价接口，每 10 分钟随页面更新一次） ----------------
QUOTE_SYMBOLS = [
    (".DJI", "DJIA"), (".SPX", "S&P 500"), (".IXIC", "NASDAQ"), (".VIX", "VIX"),
    ("US10Y", "US 10-YR"), ("@CL.1", "OIL"), ("@GC.1", "GOLD"), ("@S.1", "SOYBEAN"),
    ("BTC=", "BITCOIN"), (".SSEC", "SHANGHAI"), (".SZSC", "SHENZHEN"), (".HSI", "HANG SENG"),
    ("CNY=", "USD/CNY"),
]


def fetch_quotes():
    """抓一组指数/商品的现价与涨跌幅；失败返回空列表（页面照常出）。"""
    url = ("https://quote.cnbc.com/quote-html-webservice/restQuote/symbolType/symbol?symbols="
           + "|".join(s for s, _ in QUOTE_SYMBOLS))
    try:
        req = urllib.request.Request(url, headers={
            "User-Agent": UA, "Accept": "*/*", "Referer": "https://www.marketwatch.com/"})
        raw = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", "replace")
        data = json.loads(raw)
        rows = data["FormattedQuoteResult"]["FormattedQuote"]
    except Exception:  # noqa: BLE001
        return []
    by_sym = {x.get("symbol"): x for x in rows}
    out = []
    for sym, label in QUOTE_SYMBOLS:
        x = by_sym.get(sym)
        if not x or x.get("last") in (None, ""):
            continue
        out.append({"symbol": sym, "label": label, "last": x.get("last"),
                    "pct": x.get("change_pct") or "", "name": x.get("name") or ""})
    return out


def render_ticker(quotes):
    e = H.escape

    def direction(pct):
        try:
            v = float(str(pct).replace("%", "").replace(",", ""))
        except ValueError:
            return "flat", "·"
        if v > 0:
            return "up", "▲"
        if v < 0:
            return "down", "▼"
        return "flat", "·"

    items = []
    for q in quotes:
        cls, arrow = direction(q["pct"])
        items.append(
            f'<span class="ticker__item {cls}" data-symbol="{e(q["symbol"])}"><b>{e(q["label"])}</b>'
            f'<span class="ticker__last">{e(str(q["last"]))}</span>'
            f'<span class="ticker__pct">{arrow} {e(str(q["pct"]))}</span></span>'
        )
    if not items:
        return ""
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return ('<div class="ticker" aria-label="Market quotes">' + "".join(items) + "</div>"
            + f'<p class="ticker-meta">Quotes via CNBC · {stamp} · refreshed every 10 minutes</p>')

# Google News 结果鱼龙混杂：只保留「主要金融媒体」的条目，SEO 农场和聚合站直接丢掉。
ALLOWED_OUTLETS = (
    # 中国
    "财新", "Caixin", "证券时报", "上海证券报", "中国证券报", "中证网", "第一财经", "一财",
    "界面", "澎湃", "21财经", "经济观察", "每日经济新闻", "新浪财经", "新浪网", "东方财富",
    "华尔街见闻", "36氪", "凤凰", "同花顺", "证券之星", "格隆汇", "智通财经", "北京商报",
    "时代周报", "南方都市报", "华夏时报", "中国经营报", "财经", "和讯", "雪球", "21世纪",
    "中国经济网", "金融界", "大河财立方", "全景网", "读创",
    # 美国 / 国际
    "Reuters", "Bloomberg", "WSJ", "Wall Street Journal", "Financial Times", "FT",
    "CNBC", "MarketWatch", "Nasdaq", "Seeking Alpha", "New York Times", "Barron",
    "Business Insider", "Yahoo Finance", "Forbes", "Economist", "Associated Press",
    "Axios", "S&P Global", "Investing.com", "Morningstar", "TheStreet", "Benzinga",
    "Fortune", "Motley Fool", "TechCrunch", "The Information", "Nikkei", "SCMP",
    "South China Morning Post", "Caixin Global", "The Wall Street Journal",
)


def outlet_ok(outlet):
    if not outlet:
        return False
    low = outlet.lower()
    return any(a.lower() in low for a in ALLOWED_OUTLETS)


def _local(tag):
    return tag.rsplit("}", 1)[-1].lower()


def parse_date(value):
    if not value:
        return 0
    value = value.strip()
    try:
        dt = email.utils.parsedate_to_datetime(value)
        if dt is not None:
            return int((dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).timestamp())
    except Exception:  # noqa: BLE001
        pass
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return int((dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).timestamp())
    except Exception:  # noqa: BLE001
        return 0


def clean(text):
    if not text:
        return ""
    s = re.sub(r"<!\[CDATA\[(.*?)\]\]>", r"\1", text, flags=re.S)
    s = H.unescape(s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def parse_feed(raw, source_id):
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        return []
    out = []
    for node in root.iter():
        if _local(node.tag) not in ("item", "entry"):
            continue
        title = link = pub = src = ""
        for c in node:
            ct = _local(c.tag)
            if ct == "title" and not title:
                title = clean(c.text or "")
            elif ct == "link" and not link:
                href = c.get("href")
                link = href or (c.text or "").strip()
            elif ct in ("pubdate", "published", "updated") and not pub:
                pub = (c.text or "").strip()
            elif ct == "source" and not src:
                src = clean(c.text or "")
        if not title or not link.startswith("http"):
            continue
        # Google News 标题形如「标题 - 媒体名」（中文站可能没空格「-证券之星」），把尾巴去掉
        title = title.strip()
        # 有的站标题自己就带「- 媒体名」，Google News 又拼一遍，所以要循环剥
        if src:
            while title.endswith(src):
                stripped = title[: -len(src)].rstrip(" -–—|·_").strip()
                if not stripped or stripped == title:
                    break
                title = stripped
        # 没有 <source> 时：Google News 链接的标题尾巴用最后一个「 - 」切
        if "news.google.com" in link and " - " in title and not src:
            title = title.rsplit(" - ", 1)[0].strip()
        out.append({"title": title, "url": link, "ts": parse_date(pub), "outlet": src,
                    "source": source_id})
        if len(out) >= MAX_ITEMS:
            break
    return out


def fetch(url, source_id):
    last = None
    for attempt in range(2):
        try:
            req = urllib.request.Request(url, headers=dict(HEADERS))
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                raw = resp.read()
            return parse_feed(raw, source_id), None
        except Exception as e:  # noqa: BLE001
            last = e
            if "429" in str(e) and attempt == 0:
                time.sleep(3)
                continue
            break
    return [], "%s: %s" % (type(last).__name__, str(last)[:70])


# ---------------------------------------------------------------- 评分
def normalize(text):
    return re.sub(r"[^\w\u4e00-\u9fff]+", "", (text or "").lower())


def bigrams(s):
    return {s[i:i + 2] for i in range(len(s) - 1)} if len(s) > 1 else {s}


def jaccard(a, b):
    if not a or not b:
        return 0.0
    return len(a & b) / float(len(a | b))


def keyword_hits(title, lang):
    kw = REG_KEYWORDS["zh" if lang == "zh" or re.search("[\u4e00-\u9fff]", title) else "en"]
    n = 0
    low = title.lower()
    for k in kw:
        if k.lower() in low:
            n += 1
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "static", "markets.html"))
    ap.add_argument("--limit", type=int, default=60)
    ap.add_argument("--gn-cache", default=os.path.join(ROOT, "pipeline", "work", "gn_cache.json"),
                    help="Google News 跳转链接解析缓存")
    args = ap.parse_args()

    tasks = []
    meta = {}
    for sid, name, lang, region, kind, weight, url in DIRECT:
        meta[sid] = dict(name=name, lang=lang, region=region, kind=kind, weight=weight)
        tasks.append((url, sid))
    for i, (q, region) in enumerate(QUERIES):
        sid = "gn-%02d" % i
        lang = "zh" if region == "cn" else "en"
        meta[sid] = dict(name="Google News", lang=lang, region=region, kind="media", weight=0.80)
        tasks.append((_gn(q, region, lang), sid))

    results = []
    direct_tasks = tasks[:len(DIRECT)]
    gn_tasks = tasks[len(DIRECT):]
    with ThreadPoolExecutor(max_workers=10) as pool:
        for items, err in pool.map(lambda t: fetch(*t), direct_tasks):
            results.append((items, err))
    # Google News 单独限并发：17 个查询同时打过去会 429
    with ThreadPoolExecutor(max_workers=3) as pool:
        for items, err in pool.map(lambda t: fetch(*t), gn_tasks):
            results.append((items, err))
    tasks = direct_tasks + gn_tasks

    now = int(datetime.now(timezone.utc).timestamp())
    items = []
    failed = []
    for (rows, err), (_, sid) in zip(results, tasks):
        m = meta[sid]
        if err:
            failed.append((m["name"], err))
        is_gn = sid.startswith("gn-")
        for it in rows:
            # Google News 结果只保留主要金融媒体，过滤 SEO 农场和聚合站
            if is_gn and not outlet_ok(it.get("outlet")):
                continue
            it.update(lang=m["lang"], region=m["region"], kind=m["kind"],
                      weight=m["weight"], source_name=m["name"])
            items.append(it)

    # 时间窗口：统一 72 小时（3 天）
    fresh = []
    for it in items:
        if not it["ts"]:
            continue
        age_h = (now - it["ts"]) / 3600.0
        if age_h < 0 or age_h > 72:
            continue
        it["age"] = age_h
        fresh.append(it)

    # 去重：URL + 归一化标题
    seen_url, seen_title, uniq = set(), set(), []
    for it in sorted(fresh, key=lambda x: -x["ts"]):
        u = it["url"].split("?")[0].rstrip("/") if "news.google.com" not in it["url"] else it["url"]
        t = normalize(it["title"])
        if u in seen_url or t in seen_title or not t:
            continue
        seen_url.add(u)
        seen_title.add(t)
        it["_bg"] = bigrams(t)
        uniq.append(it)

    # 同事件归并：字符二元组 Jaccard ≥ 0.5，或「包含度 ≥ 0.6 且共享 ≥ 5 个」。
    # 中文同事件标题常常一条长一条短（603790 那条就是），包含度比 Jaccard 更合适。
    clusters = []
    for it in uniq:
        best = None
        for c in clusters:
            if abs(c["ts"] - it["ts"]) > 24 * 3600:
                continue
            a, b = it["_bg"], c["_bg"]
            shared = len(a & b)
            jac = shared / float(len(a | b)) if a and b else 0.0
            cont = shared / float(min(len(a), len(b))) if a and b else 0.0
            if jac >= 0.5 or (cont >= 0.6 and shared >= 5):
                best = c
                break
        if best is None:
            clusters.append({"ts": it["ts"], "_bg": it["_bg"], "items": [it]})
        else:
            best["items"].append(it)

    for c in clusters:
        outlets = {i["outlet"] or i["source_name"] for i in c["items"]}
        n = len(outlets)
        for i in c["items"]:
            i["corroboration"] = n

    for it in uniq:
        age = it["age"]
        it["cat"] = categorize(it["title"]) or SRC_CAT.get(it.get("source", ""), "")
        it["strong"] = strong_deriv(it["title"])
        recency = math.exp(-age / 24.0)
        corr = min(1.0, math.log2(1 + it["corroboration"]) / 2.4)
        kw = min(1.0, keyword_hits(it["title"], it["lang"]) / 3.0)
        nums = 0.06 if re.search(r"\d", it["title"]) else 0.0
        it["score"] = 0.42 * recency + 0.24 * corr + 0.16 * kw + 0.12 * it["weight"] + nums

    # 每个事件只保留得分最高的一条（同一件事被多家报时，聚成一条而不是刷屏）
    best_items = [max(c["items"], key=lambda x: x["score"]) for c in clusters]
    best_items.sort(key=lambda x: -x["score"])

    # 期货 / 期权单独成块
    deriv = [x for x in best_items if x.get("cat")]
    main_items = [x for x in best_items if not x.get("cat")]
    # 真·衍生品（商品/期权/交易所）排前面，盘前股指期货这类排后面
    deriv.sort(key=lambda x: (x.get("strong", False), x["score"]), reverse=True)

    # 中美平衡 + 单个媒体上限 3 条，避免某一家刷屏
    def pick_region(items, in_cn, n):
        out, cnt = [], {}
        for it in items:
            if (it["region"] in CN_REGIONS) != in_cn:
                continue
            key = it.get("outlet") or it["source_name"]
            if cnt.get(key, 0) >= 3:
                continue
            cnt[key] = cnt.get(key, 0) + 1
            out.append(it)
            if len(out) >= n:
                break
        return out

    def pick_section(items, n):
        half = max(1, n // 2)
        out = pick_region(items, True, half) + pick_region(items, False, half)
        seen = {id(x) for x in out}
        for it in items:
            if len(out) >= n:
                break
            if id(it) not in seen:
                out.append(it)
                seen.add(id(it))
        out = out[:n]
        out.sort(key=lambda x: -x["score"])
        return out

    # 主列表 40 条（中美各 20），期货/期权 20 条（中美各 10）
    main_picked = pick_section(main_items, max(1, args.limit - args.limit // 3))
    deriv_picked = pick_section(deriv, max(1, args.limit // 3))
    deriv_picked.sort(key=lambda x: (x.get("strong", False), x["score"]), reverse=True)
    picked = main_picked + deriv_picked
    main_picked.sort(key=lambda x: -x["score"])

    # Google News 跳转链接 → 发布方原始网址（避免点开是 Google 中转页 / "We're sorry" 拦截）
    gn_cache = gn_load(args.gn_cache)
    resolved = gn_resolve_many([it["url"] for it in picked], gn_cache)
    for it in picked:
        it["url"] = resolved.get(it["url"], it["url"])
    gn_save(args.gn_cache, gn_cache)

    # ---------------- 渲染
    e = H.escape
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    CAT_TAG = {"options": "Options", "futures": "Futures"}

    def render_rows(items, start=1):
        rows = []
        for i, it in enumerate(items, start):
            region_tag = TAG.get(it["region"], it["region"])
            kind_tag = "Regulator" if it["kind"] == "regulator" else ""
            cat_tag = CAT_TAG.get(it.get("cat") or "", "")
            outlet = e(it["outlet"] or it["source_name"])
            meta_bits = " · ".join(filter(None, [outlet, "%dh" % it["age"], region_tag, kind_tag, cat_tag]))
            rows.append(
                f'<li><span class="n">{i:02d}</span>'
                f'<a href="{e(it["url"])}" target="_blank" rel="noopener" lang="{it["lang"]}">{e(it["title"])}</a>'
                f'<span class="m">{meta_bits}</span></li>'
            )
        return "".join(rows)

    quotes = fetch_quotes()
    ticker = render_ticker(quotes)
    body = ticker + ('<h4>Stocks, rates &amp; regulation · 证券与监管</h4>'
                     '<ol class="techlist">' + render_rows(main_picked) + "</ol>")
    if deriv_picked:
        body += ('<h4>Futures &amp; Options · 期货与期权</h4>'
                 '<ol class="techlist">' + render_rows(deriv_picked) + "</ol>")
    body += '<script src="quotes.js"></script>'

    ld_items = [
        {"@type": "ListItem", "position": i, "name": it["title"], "url": it["url"]}
        for i, it in enumerate(picked[:25], 1)
    ]
    jsonld = json.dumps({
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": "Sortwater Markets",
        "description": "Stocks, rates, futures, options and regulation from U.S. and Chinese financial sites.",
        "inLanguage": "en-US",
        "mainEntity": {"@type": "ItemList", "numberOfItems": len(ld_items), "itemListElement": ld_items},
    }, ensure_ascii=False).replace("</", "<\\/")
    html = TEMPLATE.format(
        title="Markets", desc="Stocks, rates, futures, options and regulation from U.S. and Chinese financial sites.",
        canonical="/markets", jsonld=jsonld, body_class="page-markets",
        tech_active="", bio_active="", markets_active=' class="is-active"', trending_active="", videos_active="", directory_active="", tools_active="",
        kicker="Securities &amp; Regulation", heading="Markets",
        sub="U.S. + China markets — stocks, rates, futures & options, regulation; titles in their original language.",
        note="Titles and links only — click through to the original publisher. "
             "Sources include major financial media, exchanges and regulators on both sides, "
             "plus commodities, futures and options coverage.",
        date="%s · %d items" % (now_str, len(picked)),
        body=body,
    )

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(html)

    print("Markets: 抓取 %d 源 · 窗口内 %d 条 · 去重 %d · 聚类 %d · 输出 %d 条（证券 %d + 期货期权 %d）· 行情 %d 项"
          % (len(tasks), len(fresh), len(uniq), len(clusters), len(picked),
             len(main_picked), len(deriv_picked), len(quotes)))
    if failed:
        print("失败源：" + ", ".join("%s(%s)" % (n, e) for n, e in failed[:6]))


if __name__ == "__main__":
    main()
