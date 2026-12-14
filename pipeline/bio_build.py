# -*- coding: utf-8 -*-
"""
「科技 × 生物」交集日报 · 可行性实验

要回答一个问题：这个交集每天的选题密度，够不够撑起 5 条？

做法：
  1. 同时抓科技源和生物源；
  2. 每条内容必须同时命中「生物信号」和「技术信号」才算交集（不是两栏并排，是求交集）；
  3. 按事件类型 + 跨源印证 + 时新度 + 源权重打分；
  4. 输出密度报告 + 样品日报（HTML / MD / JSON）。
"""
import html as H
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from judgment import get_judgment

SHOW_JUDGE = os.environ.get("SHOW_JUDGE", "0") == "1"

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
SSL_CTX = ssl._create_unverified_context()
NOW = datetime.now(timezone.utc)
CST = timezone(timedelta(hours=8))
TODAY = NOW.astimezone(CST).strftime("%Y-%m-%d")
DAYS_BACK = 7
for _a in sys.argv[1:]:
    if _a.isdigit():
        DAYS_BACK = int(_a)

# 源权重：越靠前越常出「能上首页」的东西
FEEDS = {
    # 科技
    "TechCrunch": ("https://techcrunch.com/feed/", 0.85),
    "The Verge": ("https://www.theverge.com/rss/index.xml", 0.80),
    "Ars Technica": ("https://feeds.arstechnica.com/arstechnica/index", 0.80),
    "Wired": ("https://www.wired.com/feed/rss", 0.75),
    "MIT Tech Review": ("https://www.technologyreview.com/feed/", 0.85),
    "IEEE Spectrum": ("https://spectrum.ieee.org/feeds/feed.rss", 0.70),
    "CNBC Tech": ("https://www.cnbc.com/id/19854910/device/rss/rss.html", 0.80),
    "TC Biotech": ("https://techcrunch.com/tag/biotech/feed/", 0.75),
    "TC AI": ("https://techcrunch.com/category/artificial-intelligence/feed/", 0.80),
    # 生物 / 医疗
    "Endpoints": ("https://endpts.com/feed/", 0.85),
    "STAT": ("https://www.statnews.com/feed/", 0.85),
    "GEN": ("https://www.genengnews.com/feed/", 0.65),
    "BioPharma Dive": ("https://www.biopharmadive.com/feeds/news/", 0.75),
    "Labiotech": ("https://www.labiotech.eu/feed/", 0.55),
    "Nature Biotech": ("https://www.nature.com/nbt.rss", 0.90),
    "Nature Medicine": ("https://www.nature.com/nm.rss", 0.90),
    # 大厂实验室
    "DeepMind": ("https://deepmind.google/blog/rss.xml", 0.85),
    "NVIDIA": ("https://blogs.nvidia.com/feed/", 0.65),
}

# ---- 交集判定词表 ----
BIO_STRONG = set("""
drug drugs therapeutic therapeutics therapy clinical trial trials patient patients disease diseases
cancer tumor tumor oncology gene genes genome genetic genomic protein proteins antibody antibodies
vaccine vaccines biotech biopharma pharma pharmaceutical fda ema diagnostics diagnostic biomarker
crispr cell cells molecule molecular compound indication pipeline approval efficacy safety
health healthcare medical medicine hospital clinic neuroscience alzheimer obesity diabetes
immunology rna dna sequencing biology biological disease-modifying
""".split())

TECH_STRONG = set("""
ai artificial intelligence machine learning ml llm llms model models algorithm algorithms
compute computing gpu gpus chip chips cloud software data dataset datasets platform
robot robotics automation digital neural transformer transformers agent agents
simulation quantum deep-learning foundation-model
""".split())

# 只在没有强词时作为弱证据
TECH_WEAK = set("startup startups scale scaling infrastructure system systems tool tools".split())
BIO_WEAK = set("life sciences lab labs research scientists bio".split())


def tokens(text):
    return set(re.findall(r"[a-z][a-z\-]{1,}", (text or "").lower()))


def hit(toks, vocab):
    return len(toks & vocab)


def domain_scores(text):
    toks = tokens(text)
    return (hit(toks, BIO_STRONG), hit(toks, TECH_STRONG),
            hit(toks, BIO_WEAK), hit(toks, TECH_WEAK))


# 这些搭配里的 bio 词不是「生物医药」的意思，单独排除
BIO_FALSE = [
    r"drug (policy|prices?|pricing|war|abuse|trafficking|cartel)",
    r"war on drugs", r"sex,? drugs",
    r"health (insurance|policy|care policy|system overhaul)",
    r"life sciences? (policy|fund)",
]
NEG = re.compile("|".join(BIO_FALSE), re.I)


def tier(title, desc):
    """把交集分成三档：标题双命中 > 标题+描述 > 只有描述。
    只有前两档进日报，第三档丢掉（这是 v1 假阳性的主要来源）。"""
    t_toks, d_toks = tokens(title), tokens(desc)
    tb, tt = hit(t_toks, BIO_STRONG), hit(t_toks, TECH_STRONG)
    db, dt = hit(d_toks, BIO_STRONG), hit(d_toks, TECH_STRONG)
    if NEG.search(title + " " + desc):
        return None
    if tb >= 1 and tt >= 1:
        return "强"
    if (tb >= 1 and dt >= 1) or (tt >= 1 and db >= 1):
        return "中"
    return None


CATS = [
    ("AI 制药", r"\b(drug discovery|target identification|molecule|molecular|lead optimization|"
                r"protein design|admet|virtual screening|binding|compound|chemistry)\b"),
    ("生物基础模型", r"\b(foundation model|protein language|alphafold|esm|genomic model|"
                    r"single-cell|cell model|bio foundation|gene model)\b"),
    ("医疗 AI", r"\b(diagnos|imaging|clinical decision|ehr|electronic health|ambient|"
               r"patient monitoring|wearable|telehealth|digital health)\b"),
    ("合成生物", r"\b(synthetic biology|enzyme|strain|fermentation|biomanufactur|"
               r"bio-based|bioprocess|biofabricat)\b"),
    ("监管与政策", r"\b(fda|ema|guidance|regulat|policy|approval pathway|framework)\b"),
]

EVENTS = [
    ("资本", r"\b(raises|raised|funding|series [a-e]|ipo|acquires|acquisition|merger|"
             r"invests|investment|valued|valuation|deal worth)\b"),
    ("监管", r"\b(fda|ema|approves|approved|clearance|authoriz|reject|complete response|"
             r"designat|breakthrough)\b"),
    ("研究", r"\b(study|paper|research|published|finds|found|shows|demonstrat|model|"
             r"dataset|benchmark|preprint)\b"),
    ("产品", r"\b(launch|launches|unveils|releases|introduces|rolls out|partnership|"
             r"collaborat|teams up)\b"),
]


def categorize(title, desc):
    best, best_n = "其他", 0
    for name, pat in CATS:
        n = len(re.findall(pat, title, re.I)) * 3 + len(re.findall(pat, desc, re.I))
        if n > best_n:
            best, best_n = name, n
    return best


def event_type(title, desc):
    for name, pat in EVENTS:
        if re.search(pat, title, re.I):
            return name
    for name, pat in EVENTS:
        if re.search(pat, desc, re.I):
            return name
    return "其他"


# ---- 抓取 ----
def get(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as r:
        return r.read()


def _local(el):
    return el.tag.split("}")[-1]


# ---- Google News：绕开被墙/被封的源，只取标题与链接 ----
# Bloomberg 对爬虫直接 403（带完整浏览器头也一样），Reuters 401，Fierce 403。
# Google News RSS 能把这些源的标题带出来，代价是没有正文、链接走 Google 跳转。
GNEWS_QUERIES = [
    '"AI drug discovery" when:3d',
    '(AI OR "machine learning") (biotech OR pharma OR drug) when:2d',
    '("foundation model" OR "protein design" OR "AI-designed drug") when:3d',
    '("AI" AND ("FDA clearance" OR "clinical trial" OR "phase 2" OR "phase 3")) when:2d',
    'site:bloomberg.com (biotech OR pharma OR "drug discovery") when:3d',
    'site:reuters.com (biotech OR pharma) (AI OR data) when:3d',
    '(Isomorphic OR Recursion OR Xaira OR "Generate Biomedicines" OR Insilico) when:3d',
]

# 查询窗口跟着 DAYS_BACK 走（默认 7 天）
GNEWS_QUERIES = [re.sub(r"when:\d+d", "when:%dd" % DAYS_BACK, q) for q in GNEWS_QUERIES]


# Google News 会把同一篇稿子分发到几十家小站，还混进 SEO 农场。
# 不加这两张表，跨源印证会被灌水，榜单直接失效。
PUB_BLOCK = {
    "kalkine", "wowtale", "urban acres", "theopenpress", "biggo", "cryptoslate",
    "mlq.ai", "simply wall st", "seeking alpha", "yeni safak", "anadolu",
    "the business journ", "hoodline", "journalarta", "the hans india",
    "merced sun-star", "finance.biggo", "marketbeat", "zacks", "insider monkey",
    "investing.com", "benzinga", "stocktitan", "gurufocus", "tipranks",
}
JUNK_TITLE = re.compile(
    r"(drug bust|police|arrest|obituar|most-read|most read|horoscope|"
    r"weekly roundup|sports|lottery|weather|missing|shooting|"
    r"stock (alert|movement|price)|should you buy|better buy|"
    r"here'?s what happened|why .* stock|undervalued|overvalued|price target|"
    r"analyst|hologram|front desk)", re.I)


def fetch_gnews():
    out = []
    def one(q):
        url = ("https://news.google.com/rss/search?q=" + urllib.parse.quote(q)
               + "&hl=en-US&gl=US&ceid=US:en")
        try:
            items = parse_feed("GoogleNews", get(url))
        except Exception as e:
            return q, []
        for it in items:
            t = it["title"]
            pub = ""
            if " - " in t:
                t, pub = t.rsplit(" - ", 1)
            it["title"] = t.strip()
            it["src"] = f"GN/{pub.strip()[:18]}" if pub else "GoogleNews"
            it["desc"] = ""
            out.append(it)
        return q, items

    with ThreadPoolExecutor(max_workers=4) as ex:
        list(ex.map(one, GNEWS_QUERIES))
    return out


# ---- PR Newswire：公司自己发的稿（AI 制药公司的管线/合作多从这里出）----
PRN_FEEDS = {
    "PRN/Health": "https://www.prnewswire.com/rss/health-latest-news/health-latest-news-list.rss",
    "PRN/Biotech": "https://www.prnewswire.com/rss/biotechnology-latest-news/biotechnology-latest-news-list.rss",
}


def fetch_prn():
    out = []
    for name, url in PRN_FEEDS.items():
        try:
            for it in parse_feed(name, get(url)):
                it["src"] = name
                out.append(it)
        except Exception as e:
            print(f"  {name} 失败:", str(e)[:50])
    return out


# ---- SEC EDGAR Form D：非公开发行备案 = 融资事件（结构化）----
def fetch_formd(days=None):
    days = days or DAYS_BACK
    lo = (NOW - timedelta(days=days)).strftime("%Y-%m-%d")
    hi = NOW.strftime("%Y-%m-%d")
    q = urllib.parse.quote('"Biotechnology"')
    url = (f"https://efts.sec.gov/LATEST/search-index?q={q}&forms=D"
           f"&dateRange=custom&startdt={lo}&enddt={hi}")
    try:
        data = json.loads(get(url))
    except Exception as e:
        print("  Form D 失败:", str(e)[:50])
        return []
    out, seen = [], set()
    for h in data.get("hits", {}).get("hits", []):
        s = h.get("_source", {})
        names = s.get("display_names", [])
        name = re.sub(r"\(CIK[^)]*\)", "", names[0] if names else "").strip()
        name = re.sub(r"\s+", " ", name)
        if not name or name in seen:
            continue
        seen.add(name)
        cik = (s.get("ciks") or [""])[0]
        out.append(dict(company=name, filed=s.get("file_date", ""),
                        url=("https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany"
                             f"&CIK={cik}&type=D&dateb=&owner=include&count=10")))
    return out[:8]


# ---- arXiv：生物 × 机器学习交叉预印本（结构化）----
def fetch_arxiv():
    q = urllib.parse.quote("cat:q-bio.QM AND cat:cs.LG")
    url = ("https://export.arxiv.org/api/query?search_query=" + q +
           "&max_results=15&sortBy=submittedDate&sortOrder=descending")
    for _ in range(2):
        try:
            items = parse_feed("arXiv", get(url, timeout=60))
            for it in items:
                it["src"] = "arXiv"
                it["link"] = it["link"].replace("/pdf/", "/abs/").replace(".pdf", "")
            return items
        except Exception as e:
            last = str(e)[:40]
            time.sleep(3)
    print("  arXiv 失败:", last)
    return []


# ---- FDA 510(k)：AI 相关产品码的器械清关（结构化）----
# 产品码取自 FDA 分类库中「定义含 artificial intelligence」的条目。
# 实测过：QAS 放射辅助检出/分诊、QKB 放疗图像处理、SIX 数字病理、POK 医学图像分析。
AI_DEVICE_CODES = ["QAS", "QKB", "SIX", "QIH", "QYV", "POK", "QFM"]


def fetch_fda510k(days=30):
    lo = (NOW - timedelta(days=days)).strftime("%Y%m%d")
    hi = NOW.strftime("%Y%m%d")
    codes = " OR ".join(f"product_code:{c}" for c in AI_DEVICE_CODES)
    q = f"decision_date:[{lo} TO {hi}] AND ({codes})"
    url = ("https://api.fda.gov/device/510k.json?limit=100&search="
           + urllib.parse.quote(q))
    try:
        data = json.loads(get(url, timeout=60))
    except Exception as e:
        print("  FDA 510(k) 失败:", str(e)[:50])
        return []
    out = []
    for r in data.get("results", []):
        out.append(dict(
            date=r.get("decision_date", ""),
            device=r.get("device_name", ""),
            applicant=r.get("applicant", ""),
            code=r.get("product_code", ""),
            k=r.get("k_number", ""),
            url=("https://www.accessdata.fda.gov/scripts/cdrh/cfdocs/cfPMN/pmn.cfm"
                 f"?ID={r.get('k_number','')}")))
    out.sort(key=lambda x: x["date"], reverse=True)
    return out[:8]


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
                            desc=re.sub(r"\s+", " ", desc).strip()[:400]))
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


def fetch_all():
    def one(item):
        name, (url, w) = item
        for _ in range(2):
            try:
                return name, parse_feed(name, get(url)), ""
            except Exception as e:
                err = str(e)[:50]
                time.sleep(1)
        return name, [], err

    with ThreadPoolExecutor(max_workers=8) as ex:
        return list(ex.map(one, FEEDS.items()))


def fetch_hn():
    try:
        data = json.loads(get("https://hn.algolia.com/api/v1/search?tags=front_page&hitsPerPage=80"))
        return [(h.get("title") or "", h.get("points") or 0, h.get("url") or "")
                for h in data.get("hits", [])]
    except Exception:
        return []


# ---- 打分 ----
EVENT_W = {"研究": 1.0, "监管": 0.95, "资本": 0.9, "产品": 0.7, "其他": 0.4}
CAT_W = {"生物基础模型": 1.0, "AI 制药": 0.95, "医疗 AI": 0.8,
         "合成生物": 0.75, "监管与政策": 0.7, "其他": 0.5}
NUM = re.compile(r"\$\s?\d|\d+\s?(million|billion|m\b|bn\b)|\d+\s?(patient|participant|%|fold)")


def score(item):
    t = item["title"] + " " + item["desc"]
    corr = min(1.0, item["corr"] / 2.5)
    rec = max(0.0, 1 - item["age"] / (DAYS_BACK * 24.0))
    num = 1.0 if NUM.search(t) else 0.0
    return (0.30 * corr + 0.28 * EVENT_W[item["event"]] + 0.18 * CAT_W[item["cat"]]
            + 0.16 * rec + 0.08 * num)


# ---- 模板化的「为什么重要」（留给人工/LLM 替换）----
WHY = {
    ("AI 制药", "资本"): "钱在往「用模型缩短发现周期」这条路上走，重点看它替代的是哪一段实验。",
    ("AI 制药", "研究"): "如果模型预测能替代一部分湿实验，成本结构会变；否则只是更好的筛选器。",
    ("AI 制药", "监管"): "监管口径决定这类工具能不能进决策链，而不只是进论文。",
    ("生物基础模型", "研究"): "基础模型的竞争在数据和评测，不在参数量；看它能不能泛化到没见过的靶点。",
    ("生物基础模型", "资本"): "这一层在赌「生物数据会不会形成类似语言的规模效应」。",
    ("生物基础模型", "产品"): "平台化意味着它开始卖工具而不只是发论文。",
    ("医疗 AI", "监管"): "批的是产品还是算法，决定后续能不能规模化复制。",
    ("医疗 AI", "资本"): "医疗 AI 的瓶颈一直是报销和采购，不是模型精度。",
    ("医疗 AI", "研究"): "离线指标好看不等于临床可用，看前瞻性验证。",
    ("合成生物", "资本"): "合成生物的估值锚是产能和单位成本，不是故事。",
    ("合成生物", "产品"): "从实验室到吨级是这类公司真正的生死线。",
    ("监管与政策", "监管"): "规则先于市场，这条会决定未来 12 个月谁能进场。",
}


def why_for(item):
    """命中「方向 × 事件」规则才给判断。
    没命中就返回 None —— 页面不渲染这一行。
    一句「需要判断：……」挂在标题下面，等于当着读者承认不知道，比空着更糟。"""
    return WHY.get((item["cat"], item["event"]))


def collect():
    t0 = time.time()
    print("[1/3] 抓取 ...")
    feeds = fetch_all()
    status = {}
    pool = []
    for name, items, err in feeds:
        status[name] = len(items)
        pool.extend(items)
        print(f"      {name:<16} {len(items):>3} 条 {err}")

    gn = fetch_gnews()
    status["GoogleNews"] = len(gn)
    pool.extend(gn)
    print(f"      {'GoogleNews':<16} {len(gn):>3} 条（{len(GNEWS_QUERIES)} 个查询）")

    prn = fetch_prn()
    status["PRNewswire"] = len(prn)
    pool.extend(prn)
    print(f"      {'PRNewswire':<16} {len(prn):>3} 条")

    structured = dict(arxiv=fetch_arxiv(), formd=fetch_formd(), fda=fetch_fda510k(30))
    status["arXiv"] = len(structured["arxiv"])
    status["FormD"] = len(structured["formd"])
    print(f"      {'arXiv':<16} {len(structured['arxiv']):>3} 条（结构化）")
    print(f"      {'Form D':<16} {len(structured['formd']):>3} 条（结构化）")
    print(f"      {'FDA 510(k)':<16} {len(structured.get('fda', [])):>3} 条（结构化，近 30 天）")

    print("[2/3] 交集过滤 ...")
    hn = fetch_hn()
    docs = []
    tiers = Counter()
    windowed = 0
    for it in pool:
        dt = parse_pub(it["pub"])
        if not dt:
            continue
        age = (NOW - dt).total_seconds() / 3600
        if age > DAYS_BACK * 24 or age < -2:
            continue
        it["age"] = age
        windowed += 1
        if it["src"].startswith("GN/"):
            pub = it["src"][3:].lower()
            if any(b in pub for b in PUB_BLOCK):
                continue
        if JUNK_TITLE.search(it["title"]):
            continue
        desc = "" if it["src"].startswith("PRN/") else it["desc"]
        t = tier(it["title"], desc)
        if not t:
            continue
        tiers[t] += 1
        it["tier"] = t
        it["cat"] = categorize(it["title"], it["desc"])
        it["event"] = event_type(it["title"], it["desc"])
        it["corr"] = 1
        docs.append(it)

    # 简易聚类：标题词重合 ≥3 视为同一事件，互增印证数
    def key_tokens(s):
        return set(w for w in tokens(s) if len(w) > 3)

    clusters = []
    for d in sorted(docs, key=lambda x: x["age"]):
        kt = key_tokens(d["title"])
        for c in clusters:
            if len(kt & c["kt"]) >= 3:
                c["items"].append(d)
                c["kt"] |= kt
                break
        else:
            clusters.append(dict(kt=kt, items=[d]))

    events = []
    for c in clusters:
        srcs = {i["src"] for i in c["items"]}
        lead = max(c["items"], key=lambda i: FEEDS.get(i["src"], ("", 0.6))[1])
        lead = dict(lead)
        lead["corr"] = min(len(srcs), 3)   # 上限 3：防止分发灌水把分数顶起来
        lead["sources"] = sorted(srcs)
        lead["score"] = score(lead)
        lead["why"] = why_for(lead)
        lead["also"] = [i["link"] for i in c["items"] if i is not lead]
        events.append(lead)

    # HN 热度加成
    for e in events:
        et = key_tokens(e["title"])
        e["hn"] = max((p for t, p, _u in hn if len(key_tokens(t) & et) >= 3), default=0)
        if e["hn"]:
            e["score"] += min(0.15, e["hn"] / 2000)

    events.sort(key=lambda x: -x["score"])
    print(f"      抓到 {len(pool)} 条 / 窗口内 {windowed} 条 → 交集 {len(docs)} 条"
          f"（强 {tiers.get('强', 0)} / 中 {tiers.get('中', 0)}） → {len(events)} 个事件")
    return pool, windowed, docs, events, status, round(time.time() - t0, 1), tiers, structured


# ---- 渲染 ----
def esc(s):
    return H.escape(str(s or ""))


CSS = """
:root{--ink:#14161a;--ink-2:#4a4f57;--ink-3:#7c828c;--line:#e3e0da;--bg:#faf9f6;
--card:#fff;--accent:#6a3d9a;--accent2:#0b5f4a;--soft:#f2eef7}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
font:16px/1.72 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif}
.wrap{max-width:880px;margin:0 auto;padding:0 24px 96px}
header{padding:56px 0 26px;border-bottom:1px solid var(--line)}
.kicker{font-size:12px;letter-spacing:.18em;text-transform:uppercase;color:var(--accent);font-weight:700;margin:0 0 12px}
h1{font-size:34px;margin:0 0 14px;letter-spacing:-.01em}
.meta{font-size:13px;color:var(--ink-3);display:flex;gap:18px;flex-wrap:wrap}
h3{font-size:13px;letter-spacing:.14em;text-transform:uppercase;color:var(--ink-3);
font-weight:700;margin:52px 0 16px;padding-bottom:10px;border-bottom:1px solid var(--line)}
.card{background:var(--card);border:1px solid var(--line);border-radius:5px;
padding:22px 24px;margin:0 0 14px}
.card .top{display:flex;gap:10px;align-items:center;font-size:11.5px;
letter-spacing:.08em;text-transform:uppercase;color:var(--ink-3);margin-bottom:10px;flex-wrap:wrap}
.pill{background:var(--soft);color:var(--accent);padding:1px 8px;border-radius:3px;font-weight:700}
.pill.g{background:#e8f1ed;color:var(--accent2)}
.pill.r{background:#fbeeec;color:#a33a2b}
.card h2{font-size:19px;line-height:1.45;margin:0 0 12px;font-weight:600}
.card h2 a{color:var(--ink);text-decoration:none}
.card h2 a:hover{color:var(--accent)}
.why{font-size:14.5px;color:var(--ink-2);border-left:2px solid var(--soft);
padding-left:14px;margin:0 0 12px}
.judge{font-size:15.5px;color:var(--ink);border-left:3px solid var(--accent);
padding:2px 0 2px 14px;margin:0 0 12px;line-height:1.75;font-weight:500}
.bysrc{font-size:10.5px;color:var(--ink-3);margin-left:8px;letter-spacing:.08em;
font-weight:400;text-transform:uppercase}
.facts{font-size:12.5px;color:var(--ink-2);font-variant-numeric:tabular-nums;
margin:0 0 10px;letter-spacing:.03em}
.facts::before{content:"▪ ";color:var(--accent)}
.srcs{font-size:12px;color:var(--ink-3)}
.srcs a{color:var(--ink-3)}
table{width:100%;border-collapse:collapse;font-size:14px;background:var(--card);
border:1px solid var(--line);border-radius:4px;overflow:hidden}
th{text-align:left;font-size:11.5px;letter-spacing:.08em;text-transform:uppercase;
color:var(--ink-3);padding:10px 12px;background:#f5f3ef;border-bottom:1px solid var(--line)}
td{padding:10px 12px;border-bottom:1px solid #f0eee9}
tr:last-child td{border-bottom:none}
.num{font-variant-numeric:tabular-nums}
.big{display:grid;grid-template-columns:repeat(3,1fr);gap:1px;background:var(--line);
border:1px solid var(--line);border-radius:4px;overflow:hidden;margin:26px 0}
.big div{background:var(--card);padding:16px 18px}
.big .k{font-size:11px;letter-spacing:.1em;text-transform:uppercase;color:var(--ink-3)}
.big .v{font-size:26px;font-weight:700;margin-top:4px}
.big .s{font-size:12px;color:var(--ink-3)}
footer{margin-top:64px;padding-top:20px;border-top:1px solid var(--line);
font-size:12.5px;color:var(--ink-3);line-height:1.8}
ul.list{list-style:none;padding:0;margin:0}
ul.list li{padding:11px 0;border-bottom:1px solid #f0eee9}
ul.list li:last-child{border-bottom:none}
ul.list a{color:var(--ink);text-decoration:none;font-size:14.5px;line-height:1.5}
ul.list a:hover{color:var(--accent)}
.note{font-size:12.5px;color:var(--ink-3);margin:10px 0 0;line-height:1.7}
@media(max-width:640px){.big{grid-template-columns:1fr}.wrap{padding:0 16px 64px}h1{font-size:26px}}
"""


MEASURE = re.compile(
    r"(\$\s?[\d.]+\s?(?:B|M|K|billion|million)|\d+(?:\.\d+)?\s?(?:亿|万)美元?)", re.I)
STAGE = re.compile(r"\b(phase\s?[123]|III|II 期|I 期|三期|二期)\b", re.I)
COUNT = re.compile(r"(\d[\d,]*)\s?(patients|participants|people|人)", re.I)
PCT = re.compile(r"\d+(?:\.\d+)?%")
DATE = re.compile(r"\b(20\d\d-\d\d-\d\d)\b")


def fact_row(item):
    """只从标题和摘要里抽可核验的事实，抽不到就空着 —— 不猜、不补。"""
    text = item.get("title", "") + " " + (item.get("desc") or "")
    hits = []
    m = MEASURE.search(text)
    if m:
        hits.append(m.group(1).strip())
    m = STAGE.search(text)
    if m:
        hits.append(m.group(1))
    m = COUNT.search(text)
    if m:
        hits.append(f"{m.group(1)} 例")
    m = PCT.search(text)
    if m:
        hits.append(m.group(0))
    m = DATE.search(text)
    if m:
        hits.append(m.group(1))
    seen, out = set(), []
    for h in hits:
        if h.lower() in seen:
            continue
        seen.add(h.lower())
        out.append(h)
    return " · ".join(out[:4])


def render_html(events, docs, pool, status, elapsed, structured=None):
    shown = events[:7]
    cards = ""
    for i, e in enumerate(shown, 1):
        cls = {"资本": "g", "监管": "r"}.get(e["event"], "")
        hn = f' · HN {e["hn"]}' if e["hn"] else ""
        srcs = "、".join(esc(s) for s in e["sources"])
        facts = fact_row(e)
        facts_html = f'<div class="facts">{esc(facts)}</div>' if facts else ""
        judge_html = ""
        if i == 1 and SHOW_JUDGE:
            text, src, reasons = get_judgment(e, TODAY)
            if text:
                judge_html = (f'<p class="judge">{esc(text)}'
                              f'<span class="bysrc">{esc(src or "")}</span></p>')
        cards += f"""
<div class="card">
  <div class="top"><span>{i:02d}</span><span class="pill">{esc(e['cat'])}</span>
    <span class="pill {cls}">{esc(e['event'])}</span><span>{e['age']:.1f}h{hn}</span></div>
  <h2><a href="{esc(e['link'])}" target="_blank" rel="noopener">{esc(e['title'])}</a></h2>
  {judge_html}
  {facts_html}
  <div class="srcs">{srcs}{' · 另有 ' + str(len(e['also'])) + ' 家同题' if e['also'] else ''}</div>
</div>"""

    cat_counts = Counter(d["cat"] for d in docs)
    rows = "".join(f"<tr><td>{esc(k)}</td><td class='num'>{v}</td>"
                   f"<td class='num'>{v/max(1,len(docs))*100:.0f}%</td></tr>"
                   for k, v in cat_counts.most_common())

    struct_html = ""
    if structured:
        arx = structured.get("arxiv") or []
        fd = structured.get("formd") or []
        if arx:
            items = "".join(
                f'<li><a href="{esc(x["link"])}" target="_blank" rel="noopener">'
                f'{esc(x["title"])}</a></li>' for x in arx[:5])
            struct_html += ('<h3>预印本 · arXiv（q-bio × cs.LG）</h3>'
                            f'<ul class="list">{items}</ul>'
                            '<p class="note">未经同行评议。入选原因是它们同时属于生物与机器学习，'
                            '不代表结论可靠。</p>')
        if fd:
            body = "".join(
                f'<tr><td class="num">{esc(x["filed"])}</td>'
                f'<td><a href="{esc(x["url"])}" target="_blank" rel="noopener">'
                f'{esc(x["company"])}</a></td></tr>' for x in fd)
            struct_html += ('<h3>融资备案 · SEC Form D（行业标注 Biotechnology）</h3>'
                            f'<table><thead><tr><th>备案日</th><th>公司</th></tr></thead>'
                            f'<tbody>{body}</tbody></table>'
                            '<p class="note">Form D 只有「融了钱」这件事，没有金额和用途，'
                            '也没有 AI 标签 —— 它是资本面的线索，不是结论。</p>')
        fda = structured.get("fda") or []
        if fda:
            body = "".join(
                f'<tr><td class="num">{esc(x["date"])}</td>'
                f'<td><a href="{esc(x["url"])}" target="_blank" rel="noopener">'
                f'{esc(x["device"])}</a></td>'
                f'<td>{esc(x["applicant"])}</td>'
                f'<td class="num">{esc(x["code"])} · {esc(x["k"])}</td></tr>' for x in fda)
            struct_html += (
                '<h3>审批事件 · FDA 510(k)（AI 相关产品码，近 30 天）</h3>'
                '<table><thead><tr><th>决定日</th><th>器械</th><th>申请方</th>'
                '<th>产品码 · K 号</th></tr></thead>'
                f'<tbody>{body}</tbody></table>'
                '<p class="note">只覆盖 FDA 分类库中定义含「artificial intelligence」的产品码'
                '（QAS / QKB / SIX / QIH / QYV / POK / QFM），不是官方 AI 器械全表。'
                '宁可漏，不可误报。</p>')

    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>科技 × 生物 · 交集日报 · {TODAY}</title><style>{CSS}</style></head><body>
<div class="wrap">
<header>
  <p class="kicker">Tech × Bio · 交集日报（样品）</p>
  <h1>科技 × 生物</h1>
  <div class="meta"><span><b>{TODAY}</b></span><span>窗口 {DAYS_BACK} 天</span>
  <span>{len(FEEDS)} 个源</span><span>生成耗时 {elapsed}s</span></div>
</header>

<h3>今日选题（按信号排序）</h3>
{cards}

{struct_html}

<h3>交集内部构成</h3>
<table><thead><tr><th>方向</th><th>条数</th><th>占比</th></tr></thead>
<tbody>{rows}</tbody></table>

<footer>
<p><b>口径</b>：一条内容必须同时命中「生物信号」和「技术信号」才入选，
不是把科技新闻和生物新闻并排放。</p>
<p><b>为什么重要</b>：只在命中「方向 × 事件」规则时才写；没命中就不渲染 ——
不用套话占位。当前 {sum(1 for e in shown if e.get('why'))}/{len(shown)} 条有判断，
这个覆盖率就是下一步要换模型的地方。</p>
<p><b>源</b>：{esc('、'.join(f'{k}({v})' for k, v in status.items()))}</p>
</footer>
</div></body></html>"""


def render_md(events, docs, pool, status, structured=None):
    L = [f"# 科技 × 生物 · 交集日报 · {TODAY}", "",
         f"> 抓取 {len(pool)} 条 → 交集 {len(docs)} 条 → 事件 {len(events)} 个", ""]
    for i, e in enumerate(events[:7], 1):
        L.append(f"**{i}. [{e['title']}]({e['link']})**  ")
        L.append(f"`{e['cat']}` · `{e['event']}` · {e['age']:.1f}h · {', '.join(e['sources'])}  ")
        if e.get("why"):
            L.append(f"> {e['why']}")
        L.append("")
    if structured:
        if structured.get("arxiv"):
            L.append("## 预印本 · arXiv（q-bio × cs.LG）")
            L.append("")
            for x in structured["arxiv"][:5]:
                L.append(f"- [{x['title']}]({x['link']})")
            L.append("")
        if structured.get("formd"):
            L.append("## 融资备案 · SEC Form D")
            L.append("| 备案日 | 公司 |")
            L.append("|---|---|")
            for x in structured["formd"]:
                L.append(f"| {x['filed']} | {x['company']} |")
            L.append("")
    cc = Counter(d["cat"] for d in docs)
    L.append("| 方向 | 条数 |")
    L.append("|---|---|")
    for k, v in cc.most_common():
        L.append(f"| {k} | {v} |")
    return "\n".join(L)


def snapshot(events, docs, pool, status, structured):
    return dict(
        date=TODAY, pool=len(pool), docs=len(docs),
        cats=dict(Counter(d["cat"] for d in docs)),
        structured=structured,
        events=[dict(title=e["title"], link=e["link"], cat=e["cat"], event=e["event"],
                     score=e["score"], sources=e["sources"], hn=e["hn"], age=e["age"],
                     also=e.get("also") or [], desc=e.get("desc", ""))
                for e in events[:20]],
    )


def write_outputs(events, docs, pool, status, elapsed, structured):
    html = render_html(events, docs, pool, status, elapsed, structured)
    md = render_md(events, docs, pool, status, structured)
    with open(f"out/{TODAY}.html", "w", encoding="utf-8") as f:
        f.write(html)
    with open(f"out/{TODAY}.md", "w", encoding="utf-8") as f:
        f.write(md)
    return html


def main():
    render_only = "--render-only" in sys.argv
    if render_only:
        path = f"out/{TODAY}.json"
        if not os.path.exists(path):
            print("没有快照可渲染：先跑一次完整构建")
            return
        with open(path, encoding="utf-8") as f:
            snap = json.load(f)
        events = []
        for e in snap["events"]:
            e["also"] = e.get("also") or []
            e["desc"] = e.get("desc") or ""
            e["sources"] = e.get("sources") or []
            e["hn"] = e.get("hn") or 0
            events.append(e)
        docs = [{"cat": k} for k, v in snap["cats"].items() for _ in range(v)]
        pool = [None] * snap["pool"]
        write_outputs(events, docs, pool, {"snapshot": snap["docs"]}, 0,
                      snap.get("structured"))
        print(f"仅重渲染：{path} → out/{TODAY}.html")
        return

    pool, windowed, docs, events, status, elapsed, tiers, structured = collect()
    os.makedirs("out", exist_ok=True)
    write_outputs(events, docs, pool, status, elapsed, structured)
    with open(f"out/{TODAY}.json", "w", encoding="utf-8") as f:
        json.dump(snapshot(events, docs, pool, status, structured),
                  f, ensure_ascii=False, indent=1)

    print("\n--- 交集事件排行 ---")
    for i, e in enumerate(events[:12], 1):
        print(f"{i:>2}. [{e['score']:.3f}] ({e['cat']}/{e['event']}) {e['title'][:88]}")
        print(f"    {e['age']:.1f}h · {', '.join(e['sources'])}" + (f" · HN {e['hn']}" if e["hn"] else ""))
    print(f"\n写出 out/{TODAY}.html / .md / .json")


if __name__ == "__main__":
    main()
