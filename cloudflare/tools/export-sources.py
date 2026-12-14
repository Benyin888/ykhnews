# -*- coding: utf-8 -*-
"""
把 sources.py 的新闻源清单导出成 Worker 用的 JS 模块。

    python cloudflare/tools/export-sources.py

改完 sources.py 跑一次，保证 Cloudflare 版和本地版是同一份源清单，不会各写一份漂移。
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))      # sortwater/
sys.path.insert(0, ROOT)

from sources import SOURCES, UNAVAILABLE  # noqa: E402

OUT = os.path.join(os.path.dirname(HERE), "src", "sources.js")

HEADER = """// 由 cloudflare/tools/export-sources.py 自动生成，不要手改。
// 源清单的权威版本是上一级目录的 sources.py（sortwater/sources.py）。
"""


def main():
    rows = []
    for s in SOURCES:
        rows.append({
            "id": s["id"], "name": s["name"], "short": s["short"],
            "lean": s["lean"], "feed": s["feed"], "home": s["home"],
            "topic": s.get("topic", "general"),
        })

    body = HEADER + "export const SOURCES = " + json.dumps(rows, indent=2, ensure_ascii=False) + ";\n"
    body += "\nexport const UNAVAILABLE = " + json.dumps(
        [{"name": u["name"], "reason": u["reason"]} for u in UNAVAILABLE],
        indent=2, ensure_ascii=False) + ";\n"

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write(body)
    print("已写出 %s（%d 个源）" % (OUT, len(rows)))


if __name__ == "__main__":
    main()
