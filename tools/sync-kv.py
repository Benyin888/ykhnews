#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
抓取 + 聚类，然后写进 Cloudflare KV —— 免费方案的核心。

Why not让 Worker 自己抓：
    免费版 Worker 每次调用只有 10ms CPU，而解析 35 个源 + 跑聚类要几百毫秒。
    所以把重活放在 GitHub Actions（公共仓库免费），Worker 只负责读 KV 返回 JSON。

    GitHub Actions (每 20 分钟) → 这个脚本 → Cloudflare KV → 免费 Worker 读取

用法：
    python tools/sync-kv.py --dry-run          # 不联网，只生成并检查 payload
    python tools/sync-kv.py                    # 真推，需要三个环境变量

环境变量：
    CF_API_TOKEN        权限：Account → Workers KV Storage → Edit
    CF_ACCOUNT_ID       账号 ID（dash 右侧栏或 wrangler whoami）
    CF_KV_NAMESPACE_ID  wrangler kv namespace create 返回的 id

本地调试也可以直接 export 后跑，不需要在 CI 里。
"""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import aggregator  # noqa: E402

REQUIRED_KEYS = ("ready", "generatedAt", "generatedTs", "stats", "sources", "stories", "latest")
ENV_VARS = ("CF_API_TOKEN", "CF_ACCOUNT_ID", "CF_KV_NAMESPACE_ID")


def kv_url(account_id, namespace_id, key):
    return ("https://api.cloudflare.com/client/v4/accounts/%s/storage/kv/namespaces/%s/values/%s"
            % (account_id, namespace_id, key))


def get_value(account_id, namespace_id, token, key, timeout=60):
    req = urllib.request.Request(
        kv_url(account_id, namespace_id, key),
        method="GET",
        headers={"Authorization": "Bearer " + token},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def push(payload, account_id, namespace_id, token, key, timeout=60):
    req = urllib.request.Request(
        kv_url(account_id, namespace_id, key),
        data=payload,
        method="PUT",
        headers={
            "Authorization": "Bearer " + token,
            "Content-Type": "application/octet-stream",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", "replace")
            return resp.status, body
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")[:500]


def validate(data):
    missing = [k for k in REQUIRED_KEYS if k not in data]
    if missing:
        return "快照缺字段：%s" % ", ".join(missing)
    story = data["stories"][0] if data["stories"] else None
    if story and "items" not in story:
        return "story 结构不对，缺 items"
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="只生成并检查，不写 KV")
    ap.add_argument("--key", default="snapshot", help="KV 键名，默认 snapshot")
    ap.add_argument("--min-sources", type=int, default=5, help="抓通源数低于这个就不覆盖线上数据")
    ap.add_argument("--out", default="kv-payload.json", help="dry-run 时写到这个文件")
    ap.add_argument("--put-file", nargs=2, metavar=("KEY", "FILE"),
                    help="跳过抓取，直接把某个文件原样写入 KV（如 markets_html static/markets.html）")
    ap.add_argument("--fetch-file", nargs=2, metavar=("KEY", "FILE"),
                    help="从 KV 读取某个键写到本地文件（键不存在时静默跳过）")
    args = ap.parse_args()

    if args.fetch_file:
        key, path = args.fetch_file
        if not args.dry_run:
            status, body = get_value(os.environ.get("CF_ACCOUNT_ID", ""),
                                     os.environ.get("CF_KV_NAMESPACE_ID", ""),
                                     os.environ.get("CF_API_TOKEN", ""), key)
            if status == 200:
                os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
                with open(path, "wb") as fh:
                    fh.write(body)
                print("[kv] 已读取键 '%s' → %s（%d KB）" % (key, path, len(body) / 1024.0), flush=True)
            elif status == 404:
                print("[kv] 键 '%s' 还不存在（首次运行），跳过" % key, flush=True)
            else:
                print("[kv] 读取失败（HTTP %s）：%s" % (status, body[:200]), file=sys.stderr)
                return 1
        return 0

    if args.put_file:
        key, path = args.put_file
        if not os.path.exists(path):
            print("[kv] 文件不存在：%s" % path, file=sys.stderr)
            return 1
        with open(path, "rb") as fh:
            payload = fh.read()
        if not args.dry_run:
            status, body = push(payload, os.environ.get("CF_ACCOUNT_ID", ""),
                                os.environ.get("CF_KV_NAMESPACE_ID", ""),
                                os.environ.get("CF_API_TOKEN", ""), key)
            if status == 200 and '"success":true' in body.replace(" ", ""):
                print("[kv] 已写入 KV 键 '%s'（%d KB）" % (key, len(payload) / 1024.0), flush=True)
                return 0
            print("[kv] 写入失败（HTTP %s）：%s" % (status, body), file=sys.stderr)
            return 1
        print("[kv] dry-run：%s → 键 '%s'（%d KB），没有联网" % (path, key, len(payload) / 1024.0), flush=True)
        return 0

    if not args.dry_run:
        missing = [k for k in ENV_VARS if not os.environ.get(k)]
        if missing:
            print("[kv] 缺环境变量：%s" % ", ".join(missing), file=sys.stderr)
            print("[kv] 本地调试可以加 --dry-run 先验证抓取和数据结构", file=sys.stderr)
            return 1

    started = time.time()
    print("[kv] 开始抓取…", flush=True)
    data = aggregator.collect()
    stats = data["stats"]

    print("[kv] %d/%d 源 · %d 条 · %d 事件（多源 %d）· 用时 %.1fs"
          % (stats["sourcesOk"], stats["sourcesTotal"], stats["items"],
             stats["stories"], stats["multiSource"], time.time() - started), flush=True)

    failed = [s for s in data["sources"] if not s["ok"]]
    if failed:
        print("[kv] 失败源：" + ", ".join("%s(%s)" % (s["short"], s["error"]) for s in failed), flush=True)

    if stats["sourcesOk"] < args.min_sources:
        print("[kv] 只有 %d 个源成功，低于阈值 %d，放弃本次推送（保留线上旧数据）"
              % (stats["sourcesOk"], args.min_sources), flush=True)
        return 2

    problem = validate(data)
    if problem:
        print("[kv] %s" % problem, file=sys.stderr)
        return 1

    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    print("[kv] payload %.0f KB" % (len(payload) / 1024.0), flush=True)

    if args.dry_run:
        with open(args.out, "wb") as fh:
            fh.write(payload)
        print("[kv] dry-run：已写到 %s，没有联网" % os.path.abspath(args.out), flush=True)
        return 0

    status, body = push(
        payload,
        os.environ["CF_ACCOUNT_ID"],
        os.environ["CF_KV_NAMESPACE_ID"],
        os.environ["CF_API_TOKEN"],
        args.key,
    )
    if status == 200 and '"success":true' in body.replace(" ", ""):
        print("[kv] 已写入 KV 键 '%s'（HTTP %d）" % (args.key, status), flush=True)
        return 0
    print("[kv] 写入失败（HTTP %s）：%s" % (status, body), file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
