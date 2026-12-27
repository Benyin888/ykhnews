# -*- coding: utf-8 -*-
"""
Directory（网址导航）栏目：精选静态链接页（大学 / 期刊 / 论文查询 / 科研机构 / 医院 / 政府部门）。

不需要定时任务、不需要 API：改 `pipeline/links_data.json` 后重新运行本脚本即可。

    python pipeline/links_build.py
"""

import argparse
import html as H
import json
import os
import sys
import urllib.parse
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from render import TEMPLATE  # noqa: E402

REGION_LABELS = [("US", "United States · 美国"), ("CN", "China · 中国")]

FILTER_JS = """
<script>
(function () {
  var q = document.getElementById('dirq');
  if (!q) return;
  var cards = Array.prototype.slice.call(document.querySelectorAll('.linkcard'));
  function apply() {
    var v = q.value.trim().toLowerCase();
    cards.forEach(function (c) {
      c.style.display = (!v || c.textContent.toLowerCase().indexOf(v) !== -1) ? '' : 'none';
    });
    Array.prototype.forEach.call(document.querySelectorAll('.linkgroup'), function (g) {
      var any = Array.prototype.some.call(g.querySelectorAll('.linkcard'), function (c) {
        return c.style.display !== 'none';
      });
      g.style.display = any ? '' : 'none';
    });
    Array.prototype.forEach.call(document.querySelectorAll('.dirlink'), function (s) {
      var any = Array.prototype.some.call(s.querySelectorAll('.linkgroup'), function (g) {
        return g.style.display !== 'none';
      });
      s.style.display = any ? '' : 'none';
    });
  }
  q.addEventListener('input', apply);
})();
</script>
"""


def host_of(url):
    try:
        h = urllib.parse.urlparse(url).netloc.lower()
        return h[4:] if h.startswith("www.") else h
    except ValueError:
        return ""


def card_html(it, e):
    name = it.get("name") or it.get("en") or ""
    en = it.get("en") or ""
    desc = it.get("desc") or ""
    url = it.get("url") or ""
    parts = ['<a class="linkcard" href="%s" target="_blank" rel="noopener">' % e(url),
             '<span class="lc-name">%s</span>' % e(name)]
    if en and en != name:
        parts.append('<span class="lc-en">%s</span>' % e(en))
    if desc:
        parts.append('<span class="lc-desc">%s</span>' % e(desc))
    parts.append('<span class="lc-host">%s</span>' % e(host_of(url)))
    parts.append("</a>")
    return "".join(parts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=os.path.join(HERE, "links_data.json"))
    ap.add_argument("--out", default=os.path.join(ROOT, "static", "directory.html"))
    args = ap.parse_args()

    with open(args.data, encoding="utf-8") as fh:
        data = json.load(fh)
    sections = data.get("sections") or []
    e = H.escape
    total = 0
    toc = []
    blocks = []
    for sec in sections:
        items = [x for x in (sec.get("items") or []) if x.get("url")]
        if not items:
            continue
        total += len(items)
        sid = sec.get("id") or sec.get("title") or ""
        cn = sec.get("cn") or ""
        toc.append('<a href="#%s">%s%s</a>' % (
            e(sid), e(sec.get("title") or ""), (" · " + e(cn)) if cn else ""))
        parts = ['<section class="dirlink" id="%s">' % e(sid),
                 '<h2>%s<span class="cn">%s</span></h2>' % (e(sec.get("title") or ""), e(cn))]
        if sec.get("note"):
            parts.append('<p class="note">%s</p>' % e(sec["note"]))

        regions_present = [r for r in ("CN", "US")
                           if any((x.get("region") or "") == r for x in items)]
        if regions_present:
            for code, label in REGION_LABELS:
                grp = [x for x in items if (x.get("region") or "") == code]
                if not grp:
                    continue
                parts.append('<div class="linkgroup"><h4>%s</h4><div class="linkgrid">%s</div></div>'
                             % (e(label), "".join(card_html(x, e) for x in grp)))
        else:
            parts.append('<div class="linkgroup"><div class="linkgrid">%s</div></div>'
                         % "".join(card_html(x, e) for x in items))
        parts.append("</section>")
        blocks.append("".join(parts))

    body = (
        '<input class="dirq" id="dirq" type="search" autocomplete="off" '
        'placeholder="Filter links — e.g. MIT, PubMed, 医院, 证监会" aria-label="Filter links" />'
        '<div class="dirtoc">' + "".join(toc) + "</div>"
        '<div id="dircontent">' + "".join(blocks) + "</div>"
        + FILTER_JS
    )

    jsonld = json.dumps({
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": "Sortwater Directory",
        "description": "Curated directory of major universities, journals, paper databases, research institutions, hospitals and government agencies in the United States and China.",
        "inLanguage": "en-US",
    }, ensure_ascii=False).replace("</", "<\\/")

    page = TEMPLATE.format(
        title="Directory",
        desc="Curated directory of major universities, journals, paper search portals, research institutions, hospitals and government agencies in the United States and China.",
        canonical="/directory", jsonld=jsonld, body_class="page-directory",
        tech_active="", bio_active="", markets_active="", trending_active="",
        videos_active="", directory_active=' class="is-active"', tools_active="",
        kicker="Useful links · China &amp; U.S.",
        heading="Directory",
        sub="Hand-picked links: universities, journals, paper search, research institutions, hospitals and government agencies in the United States and China.",
        note="A static, hand-picked directory — no automated fetching. Every link opens the official external website in a new tab.",
        date="%s · %d links" % (datetime.now(timezone.utc).strftime("%Y-%m-%d"), total),
        body=body,
    )

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(page)
    print("Directory: %d 个分类 · %d 条链接 → %s" % (len(blocks), total, args.out))


if __name__ == "__main__":
    main()
