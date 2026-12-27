# -*- coding: utf-8 -*-
"""
把 Sortwater 导出成纯静态站点，供 cron / systemd timer / GitHub Actions 定时重建。

    python build_static.py                     # 输出到 ./site
    python build_static.py --out /srv/news     # 指定目录
    python build_static.py --min-sources 10    # 成功源少于 10 个就放弃本次构建
    python build_static.py --force             # 即使全部失败也写盘（调试用）

产物：
    site/index.html
    site/app.js
    site/style.css
    site/data/stories.json    ← 整份快照，页面只读这一个文件
    site/.nojekyll            ← 顺手给 GitHub Pages 用
    site/robots.txt
"""

import argparse
import json
import os
import shutil
import sys
import time

import aggregator

ROOT = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(ROOT, "static")

BOOT_SNIPPET = (
    '<script>window.SORTWATER_DATA="data/stories.json";window.SORTWATER_STATIC=true;</script>\n'
    '<script src="app.js"></script>'
)

ROBOTS = """User-agent: *
Allow: /
"""


def build(out_dir, min_sources=3, force=False, site_url=""):
    started = time.time()
    data = aggregator.collect()
    stats = data["stats"]

    if stats["sourcesOk"] < min_sources and not force:
        print("[build] 只有 %d/%d 个源抓取成功，低于阈值 %d，放弃本次构建（保留上一次的静态文件）"
              % (stats["sourcesOk"], stats["sourcesTotal"], min_sources), flush=True)
        return 2

    site_url = (site_url or "").rstrip("/")

    static_dir = os.path.join(out_dir, "data")
    os.makedirs(static_dir, exist_ok=True)

    # 数据文件用「临时文件 + 原子替换」，避免访客读到写了一半的 JSON
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    tmp = os.path.join(static_dir, "stories.json.tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(payload)
    os.replace(tmp, os.path.join(static_dir, "stories.json"))

    # 静态资源全量复制（含 tech.html / bio.html 栏目页），index.html 后面单独处理
    for name in os.listdir(STATIC):
        src_path = os.path.join(STATIC, name)
        if os.path.isfile(src_path) and name != "index.html":
            shutil.copyfile(src_path, os.path.join(out_dir, name))

    with open(os.path.join(STATIC, "index.html"), encoding="utf-8") as fh:
        html = fh.read()
    html = html.replace('<script src="app.js"></script>', BOOT_SNIPPET)
    with open(os.path.join(out_dir, "index.html"), "w", encoding="utf-8") as fh:
        fh.write(html)

    with open(os.path.join(out_dir, ".nojekyll"), "w", encoding="utf-8") as fh:
        fh.write("")

    robots = "User-agent: *\nAllow: /\nDisallow: /api/\nAllow: /api/stories\n"
    if site_url:
        robots += "\nSitemap: %s/sitemap.xml\n" % site_url
    with open(os.path.join(out_dir, "robots.txt"), "w", encoding="utf-8") as fh:
        fh.write(robots)

    if site_url:
        lastmod = data.get("generatedAt", "")
        pages = [("/", "1.0", "hourly", lastmod), ("/tech", "0.8", "daily", ""),
                 ("/bio", "0.8", "daily", ""), ("/markets", "0.9", "hourly", ""),
                 ("/trending", "0.9", "hourly", ""), ("/videos", "0.9", "hourly", ""),
                 ("/directory", "0.6", "monthly", ""),
                 ("/tools", "0.7", "monthly", "")]
        parts = ['<?xml version="1.0" encoding="UTF-8"?>',
                 '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
        for p, prio, freq, lm in pages:
            lm_line = "    <lastmod>%s</lastmod>\n" % lm if lm else ""
            parts.append('  <url>\n    <loc>%s%s</loc>\n%s    <changefreq>%s</changefreq>\n'
                         '    <priority>%s</priority>\n  </url>' % (site_url, p, lm_line, freq, prio))
        parts.append("</urlset>\n")
        with open(os.path.join(out_dir, "sitemap.xml"), "w", encoding="utf-8") as fh:
            fh.write("\n".join(parts))

    # RSS：从快照里取最新 40 条
    def esc(s):
        return (str(s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                .replace('"', "&quot;").replace("'", "&apos;"))

    feed = ['<?xml version="1.0" encoding="UTF-8"?>', '<rss version="2.0"><channel>',
            '<title>Sortwater · News, Sorted</title>',
            '<link>%s/</link>' % esc(site_url or ""),
            '<description>News, tech, bio, markets and trending from U.S. and Chinese sources, sorted by story.</description>',
            '<language>en-us</language>']
    for it in (data.get("latest") or [])[:40]:
        ts = it.get("ts") or 0
        try:
            pub = time.strftime("%a, %d %b %Y %H:%M:%S GMT", time.gmtime(ts))
        except (ValueError, OSError):
            pub = ""
        feed.append('<item><title>%s</title><link>%s</link><guid isPermaLink="true">%s</guid>'
                    '<pubDate>%s</pubDate><source>%s</source></item>'
                    % (esc(it.get("title")), esc(it.get("url")), esc(it.get("url")),
                       esc(pub), esc(it.get("short") or it.get("sourceName"))))
    feed.append("</channel></rss>")
    with open(os.path.join(out_dir, "feed.xml"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(feed))

    elapsed = time.time() - started
    size_kb = len(payload.encode("utf-8")) / 1024.0
    print("[build] %d/%d 源 · %d 条 · %d 事件（多源 %d）· 数据 %.0f KB · 用时 %.1fs → %s"
          % (stats["sourcesOk"], stats["sourcesTotal"], stats["items"], stats["stories"],
             stats["multiSource"], size_kb, elapsed, out_dir), flush=True)

    failed = [s for s in data["sources"] if not s["ok"]]
    if failed:
        print("[build] 本次失败：" + ", ".join("%s(%s)" % (s["short"], s["error"]) for s in failed), flush=True)

    return 0 if stats["sourcesOk"] >= min_sources else 1


def main():
    ap = argparse.ArgumentParser(description="SORTWATER 静态站点构建")
    ap.add_argument("--out", default=os.path.join(ROOT, "site"), help="输出目录，默认 ./site")
    ap.add_argument("--min-sources", type=int, default=3, help="成功源数量下限，低于则放弃构建")
    ap.add_argument("--force", action="store_true", help="即使低于下限也写盘")
    ap.add_argument("--site-url", default=os.environ.get("SITE_URL", ""),
                    help="站点根地址（如 https://sortwater.example.com），用于 sitemap/robots")
    args = ap.parse_args()

    out_dir = os.path.abspath(args.out)
    os.makedirs(out_dir, exist_ok=True)
    sys.exit(build(out_dir, min_sources=args.min_sources, force=args.force, site_url=args.site_url))


if __name__ == "__main__":
    main()
