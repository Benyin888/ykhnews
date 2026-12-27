# -*- coding: utf-8 -*-
"""
Tools 栏目：站内计算器（纯前端 JS）+ 日常工具精选外链。

    python pipeline/tools_build.py
"""

import argparse
import html as H
import json
import os
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from render import TEMPLATE  # noqa: E402
from links_build import card_html  # noqa: E402

FILTER_JS = """
<script>
(function () {
  var q = document.getElementById('toolq');
  if (!q) return;
  var wrap = document.getElementById('toolcontent');
  if (!wrap) return;
  var cards = Array.prototype.slice.call(wrap.querySelectorAll('.linkcard'));
  function apply() {
    var v = q.value.trim().toLowerCase();
    cards.forEach(function (c) {
      c.style.display = (!v || c.textContent.toLowerCase().indexOf(v) !== -1) ? '' : 'none';
    });
    Array.prototype.forEach.call(wrap.querySelectorAll('.linkgroup'), function (g) {
      var any = Array.prototype.some.call(g.querySelectorAll('.linkcard'), function (c) {
        return c.style.display !== 'none';
      });
      g.style.display = any ? '' : 'none';
    });
    Array.prototype.forEach.call(wrap.querySelectorAll('.dirlink'), function (s) {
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=os.path.join(HERE, "tools_data.json"))
    ap.add_argument("--calc-html", default=os.path.join(HERE, "tools_calc.html"))
    ap.add_argument("--calc-js", default=os.path.join(HERE, "tools_calc.js"))
    ap.add_argument("--out", default=os.path.join(ROOT, "static", "tools.html"))
    args = ap.parse_args()

    with open(args.data, encoding="utf-8") as fh:
        data = json.load(fh)
    with open(args.calc_html, encoding="utf-8") as fh:
        calc_html = fh.read()
    with open(args.calc_js, encoding="utf-8") as fh:
        calc_js = fh.read()

    e = H.escape
    sections = data.get("sections") or []
    toc = ['<a href="#calculators">Calculators</a>']
    blocks = []
    total = 0
    for sec in sections:
        items = [x for x in (sec.get("items") or []) if x.get("url")]
        if not items:
            continue
        total += len(items)
        sid = sec.get("id") or ""
        cn = sec.get("cn") or ""
        toc.append('<a href="#%s">%s%s</a>' % (e(sid), e(sec.get("title") or ""), (" · " + e(cn)) if cn else ""))
        parts = ['<section class="dirlink" id="%s">' % e(sid),
                 '<h2>%s<span class="cn">%s</span></h2>' % (e(sec.get("title") or ""), e(cn))]
        if sec.get("note"):
            parts.append('<p class="note">%s</p>' % e(sec["note"]))
        parts.append('<div class="linkgroup"><div class="linkgrid">%s</div></div>'
                     % "".join(card_html(x, e) for x in items))
        parts.append("</section>")
        blocks.append("".join(parts))

    calc_count = calc_html.count('data-calc="')

    body = (
        '<div class="dirtoc" aria-label="Tools sections">' + "".join(toc) + "</div>"
        + calc_html
        + '<p class="tool-hint">Everyday tools — hand-picked external sites. Filter to find one:</p>'
        + '<input class="dirq" id="toolq" type="search" autocomplete="off" '
        + 'placeholder="Filter tools — e.g. PDF, time zone, dictionary" aria-label="Filter everyday tools" />'
        + '<div id="toolcontent">' + "".join(blocks) + "</div>"
        + FILTER_JS
        + '<script>\n' + calc_js + '\n</script>'
    )

    jsonld = json.dumps({
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": "Sortwater Tools",
        "description": "Free in-browser calculators and hand-picked everyday tools for money, study, travel and more.",
        "inLanguage": "en-US",
    }, ensure_ascii=False).replace("</", "<\\/")

    page = TEMPLATE.format(
        title="Tools",
        desc="Free in-browser calculators — BMI, calories, mortgage, compound interest, unit conversion, date difference, tips and GPA — plus hand-picked everyday tools for money, study, travel and more.",
        canonical="/tools", jsonld=jsonld, body_class="page-tools",
        tech_active="", bio_active="", markets_active="", trending_active="",
        videos_active="", directory_active="", tools_active=' class="is-active"',
        kicker="Everyday utilities · U.S. &amp; global",
        heading="Tools",
        sub="Quick calculators that run in your browser, plus hand-picked everyday tools for money, study, travel and more.",
        note="Calculators run locally in your browser — no data is sent. External tools open on their own sites. "
             "This page is static; no automated jobs.",
        date="%s · %d calculators · %d tools" % (
            datetime.now(timezone.utc).strftime("%Y-%m-%d"), calc_count, total),
        body=body,
    )

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(page)
    print("Tools: %d calculators · %d 个分类 · %d 条外链 → %s"
          % (calc_count, len(blocks), total, args.out))


if __name__ == "__main__":
    main()
