# -*- coding: utf-8 -*-
"""
把 tech-front / bio-tech 产出的 JSON 渲染成 Sortwater 的 Tech / Bio 页面。

只做渲染，不碰采集和排序：输入是两个管线写出的 out/YYYY-MM-DD.json。

    python pipeline/render.py --tech pipeline/work/tech/out --bio pipeline/work/bio/out --out static
"""

import argparse
import glob
import html as H
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from gn_resolve import load_cache as gn_load, resolve_many as gn_resolve_many, save_cache as gn_save  # noqa: E402

e = H.escape

TEMPLATE = """<!DOCTYPE html>
<html lang="en" data-theme="light">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<!-- Google Tag Manager -->
<script>(function(w,d,s,l,i){{w[l]=w[l]||[];w[l].push({{'gtm.start':
new Date().getTime(),event:'gtm.js'}});var f=d.getElementsByTagName(s)[0],
j=d.createElement(s),dl=l!='dataLayer'?'&l='+l:'';j.async=true;j.src=
'https://www.googletagmanager.com/gtm.js?id='+i+dl;f.parentNode.insertBefore(j,f);
}})(window,document,'script','dataLayer','GTM-N48QZXDL');</script>
<!-- End Google Tag Manager -->
<title>{title} · Sortwater</title>
<meta name="description" content="{desc}" />
<meta name="robots" content="index, follow" />
<meta name="theme-color" content="#15120e" />
<link rel="canonical" href="{canonical}" />
<meta property="og:type" content="website" />
<meta property="og:site_name" content="Sortwater" />
<meta property="og:title" content="{title} · Sortwater" />
<meta property="og:description" content="{desc}" />
<meta property="og:locale" content="en_US" />
<meta property="og:image" content="og-image.png" />
<meta property="og:image:width" content="1200" />
<meta property="og:image:height" content="630" />
<meta property="og:image:alt" content="Sortwater — News, Sorted" />
<meta name="twitter:card" content="summary_large_image" />
<meta name="twitter:title" content="{title} · Sortwater" />
<meta name="twitter:description" content="{desc}" />
<meta name="twitter:image" content="og-image.png" />
<meta name="color-scheme" content="light dark" />
<link rel="icon" type="image/svg+xml" href="favicon.svg?v=2" />
<link rel="apple-touch-icon" href="apple-touch-icon.png" />
<link rel="alternate" type="application/rss+xml" title="Sortwater headlines" href="feed.xml" />
<link rel="stylesheet" href="style.css" />
<script type="application/ld+json">{jsonld}</script>
</head>
<body class="{body_class}">
<!-- Google Tag Manager (noscript) -->
<noscript><iframe src="https://www.googletagmanager.com/ns.html?id=GTM-N48QZXDL"
height="0" width="0" style="display:none;visibility:hidden"></iframe></noscript>
<!-- End Google Tag Manager (noscript) -->

<header class="topbar">
  <div class="topbar__inner">
    <a class="brand" href="/" title="Sortwater">
      <span class="brand__mark" aria-hidden="true"><svg viewBox="0 0 24 24"><rect x="4" y="6" width="16" height="3" rx="1.5"/><rect x="4" y="11" width="11" height="3" rx="1.5"/><rect x="4" y="16" width="6" height="3" rx="1.5"/></svg></span>
      <span class="brand__type">
        <strong>Sortwater</strong>
        <em>NEWS, SORTED</em>
      </span>
    </a>

    <nav class="nav">
  <a href="/">News</a>
  <a href="/videos"{videos_active}>Videos</a>
  <a href="/tech"{tech_active}>Tech</a>
  <a href="/markets"{markets_active}>Markets</a>
  <a href="/trending"{trending_active}>Trending</a>
  <a href="/bio"{bio_active}>Bio</a>
  <a href="/directory"{directory_active}>Directory</a>
  <a href="/tools"{tools_active}>Tools</a>
</nav>

    <div class="tools">
      <button id="theme" class="btn btn--ghost" type="button" title="Toggle light / dark" aria-label="Toggle theme">
        <svg class="icon-sun" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4.2"/><path d="M12 2v2.6M12 19.4V22M2 12h2.6M19.4 12H22M4.9 4.9l1.8 1.8M17.3 17.3l1.8 1.8M19.1 4.9l-1.8 1.8M6.7 17.3l-1.8 1.8"/></svg>
        <svg class="icon-moon" viewBox="0 0 24 24" aria-hidden="true"><path d="M20.5 14.6A8.6 8.6 0 0 1 9.4 3.5a8.6 8.6 0 1 0 11.1 11.1Z"/></svg>
      </button>
    </div>
  </div>
</header>

<main class="section-page">
  <div class="section-head">
    <div class="section-title">
      <p class="section-kicker">{kicker}</p>
      <h1>{heading}</h1>
    </div>
    <div class="section-aside">
      <div class="section-date">{date}</div>
      <p class="section-sub">{sub}</p>
    </div>
  </div>

  {body}

  <p class="section-note">{note}</p>
</main>

<footer class="foot">
  <div class="foot__inner">
    <p class="foot__note">
      Headlines, outlet names, timestamps and links only. No article text is reproduced — every item
      links to the original story. This page is rebuilt once a day by a separate pipeline and is
      independent of the live aggregation on the News page.
    </p>
    <p class="foot__meta">{date} · Sortwater · {heading}</p>
  </div>
</footer>

<script>
(function () {{
  var root = document.documentElement, saved = null;
  try {{ saved = localStorage.getItem('sortwater-theme'); }} catch (e) {{}}
  var dark = saved ? saved === 'dark'
    : !!(window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches);
  root.dataset.theme = dark ? 'dark' : 'light';
  var btn = document.getElementById('theme');
  if (btn) {{
    btn.addEventListener('click', function () {{
      var next = root.dataset.theme === 'dark' ? 'light' : 'dark';
      root.dataset.theme = next;
      try {{ localStorage.setItem('sortwater-theme', next); }} catch (e) {{}}
    }});
  }}
}})();
</script>
</body>
</html>
"""


def newest(pattern):
    files = [f for f in glob.glob(pattern) if not f.endswith("index.html")]
    return max(files, key=os.path.getmtime) if files else None


def load(path):
    if not path:
        return None
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception as exc:  # noqa: BLE001
        print("读取失败 %s：%s" % (path, exc), file=sys.stderr)
        return None


def fact_row(item):
    text = (item.get("title") or "") + " " + (item.get("desc") or "")
    out = []
    for pat in (r"\$\s?[\d.]+\s?(?:B|M|K|billion|million)",
                r"\b(?:phase\s?[123]|III|II)\b",
                r"\d[\d,]*\s?(?:patients|participants|people)"):
        m = re.search(pat, text, re.I)
        if m:
            out.append(m.group(0))
    return " · ".join(dict.fromkeys(out))


def tech_col(items, n=25):
    rows = ""
    for i, it in enumerate(items[:n], 1):
        try:
            age = float(it.get("age", 0))
        except (TypeError, ValueError):
            age = 0.0
        meta = " · ".join(filter(None, [e(it.get("src", "")), "%.0fh" % age]))
        rows += (f'<li><span class="n">{i:02d}</span>'
                 f'<a href="{e(it.get("link", ""))}" target="_blank" rel="noopener">{e(it.get("title", ""))}</a>'
                 f'<span class="m">{meta}</span></li>')
    return f'<ol class="techlist">{rows}</ol>'


CAT_EN = {"AI 制药": "AI Drug Discovery", "生物基础模型": "Bio Foundation Models",
          "医疗 AI": "Medical AI", "合成生物": "Synthetic Bio",
          "监管与政策": "Regulation", "其他": ""}
EVT_EN = {"资本": "Funding", "监管": "Regulatory", "研究": "Research",
          "产品": "Product", "其他": ""}


def bio_col(events, structured, limit=20):
    rows = ""
    for it in events[:limit]:
        facts = fact_row(it)
        cat = CAT_EN.get(it.get("cat", ""), "")
        evt = EVT_EN.get(it.get("event", ""), "")
        try:
            age = float(it.get("age", 0))
        except (TypeError, ValueError):
            age = 0.0
        meta = " · ".join(filter(None, ["%.0fh" % age, cat, evt]))
        more = (f'<span class="more">{len(it["also"])} more</span>'
                if it.get("also") and len(it["also"]) >= 2 else "")
        rows += (f'<li><div class="pillrow"><span class="dim">{e(meta)}</span>{more}</div>'
                 f'<a class="bh" href="{e(it.get("link", ""))}" target="_blank" rel="noopener">{e(it.get("title", ""))}</a>'
                 f'{f"<div class=facts>{e(facts)}</div>" if facts else ""}</li>')

    extra = ""
    if structured:
        if structured.get("fda"):
            lis = "".join(
                f'<li><a href="{e(x["url"])}" target="_blank" rel="noopener">{e(x["device"])}</a>'
                f'<span class="m">{e(x["applicant"])} · {e(x["date"])}</span></li>'
                for x in structured["fda"][:5])
            extra += f'<h4>FDA 510(k) clearances</h4><ul class="minilist">{lis}</ul>'
        if structured.get("arxiv"):
            lis = "".join(
                f'<li><a href="{e(x["link"])}" target="_blank" rel="noopener">{e(x["title"][:120])}</a></li>'
                for x in structured["arxiv"][:4])
            extra += f'<h4>arXiv · q-bio × cs.LG</h4><ul class="minilist">{lis}</ul>'
        if structured.get("formd"):
            lis = "".join(
                f'<li><a href="{e(x["url"])}" target="_blank" rel="noopener">{e(x["company"])}</a>'
                f'<span class="m">{e(x["filed"])}</span></li>'
                for x in structured["formd"][:4])
            extra += f'<h4>SEC Form D filings</h4><ul class="minilist">{lis}</ul>'

    return f'<ol class="biolist">{rows}</ol>{extra}'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tech", required=True, help="tech 管线的 out 目录")
    ap.add_argument("--bio", required=True, help="bio 管线的 out 目录")
    ap.add_argument("--out", required=True, help="输出目录（通常是 static/）")
    ap.add_argument("--gn-cache", default=os.path.join(ROOT, "pipeline", "work", "gn_cache.json"),
                    help="Google News 跳转链接解析缓存")
    args = ap.parse_args()

    tech_path = newest(os.path.join(args.tech, "*.json"))
    bio_path = newest(os.path.join(args.bio, "*.json"))
    tech = load(tech_path)
    bio = load(bio_path)

    if not tech:
        sys.exit("没有找到 tech 快照：%s" % args.tech)
    if not bio:
        sys.exit("没有找到 bio 快照：%s" % args.bio)

    date = bio.get("date") or os.path.basename(bio_path).replace(".json", "")
    events = bio.get("events") or []
    tech_n = min(len(tech), 25)
    bio_n = min(len(events), 20)

    # Google News 跳转链接 → 发布方原始网址（只处理要显示在页面上的条目）
    gn_cache = gn_load(args.gn_cache)
    links = [it.get("link") or "" for it in tech[:tech_n]]
    links += [ev.get("link") or "" for ev in events[:bio_n]]
    resolved = gn_resolve_many(links, gn_cache)
    for it in tech:
        it["link"] = resolved.get(it.get("link") or "", it.get("link") or "")
    for ev in events:
        ev["link"] = resolved.get(ev.get("link") or "", ev.get("link") or "")
    gn_save(args.gn_cache, gn_cache)

    def item_list_ld(items, name):
        """把这一页的条目写进 JSON-LD，方便搜索引擎理解这是一个列表页。"""
        elements = []
        for i, it in enumerate(items, 1):
            title = it.get("title") or ""
            link = it.get("link") or ""
            if not title or not link:
                continue
            elements.append({"@type": "ListItem", "position": i, "name": title, "url": link})
        return json.dumps({
            "@context": "https://schema.org",
            "@type": "ItemList",
            "name": name,
            "numberOfItems": len(elements),
            "itemListElement": elements,
        }, ensure_ascii=False).replace("</", "<\\/")

    pages = [
        dict(file="tech.html", body_class="page-tech", tech_active=' class="is-active"', bio_active="", markets_active="", trending_active="", videos_active="", directory_active="", tools_active="",
             title="Tech", kicker="Daily front page", heading="Tech",
             canonical="/tech",
             jsonld=item_list_ld([dict(title=it.get("title"), link=it.get("link")) for it in tech[:tech_n]],
                                 "Sortwater Tech"),
             sub="%d items, ranked by corroboration, authority and recency." % tech_n,
             note="A Techmeme-shaped front page: ranked by multi-source corroboration, source authority, "
                  "recency, detail density and discussion heat.",
             desc="Daily tech front page: %d stories ranked by multi-source corroboration, source authority, recency and discussion heat." % tech_n,
             body=tech_col(tech)),
        dict(file="bio.html", body_class="page-bio", tech_active="", bio_active=' class="is-active"', markets_active="", trending_active="", videos_active="", directory_active="", tools_active="",
             title="Bio", kicker="Tech × Bio", heading="Bio",
             canonical="/bio",
             jsonld=item_list_ld([dict(title=it.get("title"), link=it.get("link")) for it in events[:bio_n]],
                                 "Sortwater Bio"),
             sub="%d events with both a biological and a technical signal." % bio_n,
             note="An item must carry both a biological and a technical signal to qualify.",
             desc="Daily tech × bio front page: %d events at the intersection of biology and technology, ranked by corroboration and recency." % bio_n,
             body=bio_col(events, bio.get("structured"))),
    ]

    os.makedirs(args.out, exist_ok=True)
    for p in pages:
        html = TEMPLATE.format(date=date, **p)
        path = os.path.join(args.out, p["file"])
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(html)
        print("  写出 %s" % path)

    print("  日期 %s · Tech %d 条 · Bio %d 个事件" % (date, tech_n, bio_n))


if __name__ == "__main__":
    main()
