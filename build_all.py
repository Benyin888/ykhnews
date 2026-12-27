#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Sortwater 唯一入口：新闻快照 + Markets（证券）+ Tech/Bio，都从这里跑。

    python build_all.py --news         # 40 多个源 → 聚类 → 写 Cloudflare KV（约 30 秒）
    python build_all.py --markets      # 中美金融/监管 → static/markets.html + KV markets_html
    python build_all.py --trending     # 8 个热榜 → static/trending.html + KV trending_html
    python build_all.py --trending     # 8 个热榜 → static/trending.html + KV trending_html
    python build_all.py --sections     # Tech + Bio → static/tech.html、bio.html（保留 7 天）
    python build_all.py --directory    # Directory 网址导航（静态）
    python build_all.py --tools        # Tools 计算器 + 工具外链（静态）
    python build_all.py --all          # 全都跑

工作流里的节奏：
    每 10 分钟   --news --markets
    每小时      --sections（保留 7 天）

为什么 markets 走 KV 而 sections 走部署：
    markets 每 10 分钟变一次（和新闻同频），静态部署做不到这个频率，所以渲染好的 HTML 写进 KV，
    Worker 的 /markets.html 优先从 KV 取。
    Tech/Bio 每 6 小时一次，一天 4 次部署完全没问题。
"""

import argparse
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
PIPELINE = os.path.join(ROOT, "pipeline")
WORK = os.path.join(PIPELINE, "work")
STATIC = os.path.join(ROOT, "static")
LOCAL_STATIC = os.path.join(os.path.dirname(ROOT), "news-hub", "static")


def run(cmd, cwd, label):
    print("\n" + "=" * 64, flush=True)
    print("== %s" % label, flush=True)
    print("   %s" % " ".join(os.path.basename(c) if i == 0 else c for i, c in enumerate(cmd)), flush=True)
    started = time.time()
    try:
        subprocess.run(cmd, cwd=cwd, check=True)
    finally:
        print("   %s 用时 %.0fs" % (label.split(" ")[0], time.time() - started), flush=True)


def sync_local(names):
    """本地预览：把生成好的页面复制到隔壁 news-hub/static（CI 里没有这个目录，自动跳过）。"""
    if not os.path.isdir(LOCAL_STATIC):
        return
    for name in names:
        src = os.path.join(STATIC, name)
        if os.path.exists(src):
            shutil.copyfile(src, os.path.join(LOCAL_STATIC, name))
    print("   已同步到本地预览目录：%s" % LOCAL_STATIC)


def do_news():
    """新闻：复用 tools/sync-kv.py（抓取 + 阈值保护 + 写 KV）。"""
    run([sys.executable, os.path.join(ROOT, "tools", "sync-kv.py")], ROOT, "News snapshot → KV")


def do_markets():
    """Markets：抓中美金融/监管 → 渲染 markets.html → 写 KV（有凭据时）。"""
    out = os.path.join(STATIC, "markets.html")
    creds = bool(os.environ.get("CF_API_TOKEN"))
    gn_cache = os.path.join(WORK, "gn_cache.json")

    if creds:
        run([sys.executable, os.path.join(ROOT, "tools", "sync-kv.py"),
             "--fetch-file", "gn_cache", gn_cache], ROOT, "GN cache ← KV")

    run([sys.executable, os.path.join(PIPELINE, "markets_build.py"), "--out", out],
        ROOT, "Markets pipeline")

    # 推送到 KV（免费版 Worker 的 /markets.html 优先读这里；本地没有凭据就跳过）
    if creds:
        run([sys.executable, os.path.join(ROOT, "tools", "sync-kv.py"),
             "--put-file", "gn_cache", gn_cache], ROOT, "GN cache → KV")
        run([sys.executable, os.path.join(ROOT, "tools", "sync-kv.py"),
             "--put-file", "markets_html", out], ROOT, "Markets → KV")
    else:
        print("   未检测到 CF_API_TOKEN，跳过 KV 推送（本地预览不受影响）")

    sync_local(["markets.html"])


def do_trending():
    """Trending（热搜）：从 KV 取上次状态 → 抓 8 个榜单 → 合并 3 天 → 写回 KV + 渲染。"""
    tdir = os.path.join(WORK, "trending")
    os.makedirs(tdir, exist_ok=True)
    state = os.path.join(tdir, "state.json")
    out = os.path.join(STATIC, "trending.html")
    creds = bool(os.environ.get("CF_API_TOKEN"))

    if creds:
        run([sys.executable, os.path.join(ROOT, "tools", "sync-kv.py"),
             "--fetch-file", "trending_state", state], ROOT, "Trending state ← KV")
    run([sys.executable, os.path.join(PIPELINE, "trending_build.py"),
         "--state", state, "--out", out], ROOT, "Trending pipeline")

    if creds:
        run([sys.executable, os.path.join(ROOT, "tools", "sync-kv.py"),
             "--put-file", "trending_state", state], ROOT, "Trending state → KV")
        run([sys.executable, os.path.join(ROOT, "tools", "sync-kv.py"),
             "--put-file", "trending_html", out], ROOT, "Trending → KV")
    else:
        print("   未检测到 CF_API_TOKEN，跳过 KV 读写（本地状态文件继续累积）")

    sync_local(["trending.html"])


def do_videos():
    """Videos（热门视频）：YouTube 英语 6 区热门榜 → 累积 3 天 → 写 KV + 渲染。

    需要环境变量 YOUTUBE_API_KEY；没有 Key 时不报错，页面上会显示占位内容。
    """
    vdir = os.path.join(WORK, "videos")
    os.makedirs(vdir, exist_ok=True)
    state = os.path.join(vdir, "state.json")
    out = os.path.join(STATIC, "videos.html")
    creds = bool(os.environ.get("CF_API_TOKEN"))

    if creds:
        run([sys.executable, os.path.join(ROOT, "tools", "sync-kv.py"),
             "--fetch-file", "videos_state", state], ROOT, "Videos state ← KV")
    run([sys.executable, os.path.join(PIPELINE, "videos_build.py"),
         "--state", state, "--out", out], ROOT, "Videos pipeline")

    if creds:
        run([sys.executable, os.path.join(ROOT, "tools", "sync-kv.py"),
             "--put-file", "videos_state", state], ROOT, "Videos state → KV")
        run([sys.executable, os.path.join(ROOT, "tools", "sync-kv.py"),
             "--put-file", "videos_html", out], ROOT, "Videos → KV")
    else:
        print("   未检测到 CF_API_TOKEN，跳过 KV 推送（本地预览不受影响）")

    sync_local(["videos.html", "videos.js"])


def do_directory():
    """Directory（网址导航）：静态精选链接页，没有定时任务。"""
    run([sys.executable, os.path.join(PIPELINE, "links_build.py")], ROOT, "Directory page")
    sync_local(["directory.html"])


def do_tools():
    """Tools（站内计算器 + 日常工具外链）：纯静态，没有定时任务。"""
    run([sys.executable, os.path.join(PIPELINE, "tools_build.py")], ROOT, "Tools page")
    sync_local(["tools.html"])


def do_sections(days):
    """Tech + Bio：两条管线各在自己的工作目录里跑，再统一渲染成本站页面。"""
    tech_dir = os.path.join(WORK, "tech")
    bio_dir = os.path.join(WORK, "bio")
    os.makedirs(tech_dir, exist_ok=True)
    os.makedirs(bio_dir, exist_ok=True)

    run([sys.executable, os.path.join(PIPELINE, "tech_build.py"), str(days)],
        tech_dir, "Tech pipeline")
    run([sys.executable, os.path.join(PIPELINE, "bio_build.py"), str(days)],
        bio_dir, "Bio pipeline")

    creds = bool(os.environ.get("CF_API_TOKEN"))
    gn_cache = os.path.join(WORK, "gn_cache.json")
    if creds:
        run([sys.executable, os.path.join(ROOT, "tools", "sync-kv.py"),
             "--fetch-file", "gn_cache", gn_cache], ROOT, "GN cache ← KV")

    run([sys.executable, os.path.join(PIPELINE, "render.py"),
         "--tech", os.path.join(tech_dir, "out"),
         "--bio", os.path.join(bio_dir, "out"),
         "--out", STATIC],
        ROOT, "Render Tech / Bio pages")

    if creds:
        run([sys.executable, os.path.join(ROOT, "tools", "sync-kv.py"),
             "--put-file", "gn_cache", gn_cache], ROOT, "GN cache → KV")

    sync_local(["tech.html", "bio.html"])


def main():
    ap = argparse.ArgumentParser(description="Sortwater 一键构建")
    ap.add_argument("--news", action="store_true", help="新闻快照 → Cloudflare KV")
    ap.add_argument("--markets", action="store_true", help="Markets（证券）→ static/markets.html + KV")
    ap.add_argument("--trending", action="store_true", help="Trending（热搜）→ static/trending.html + KV")
    ap.add_argument("--videos", action="store_true", help="Videos（热门视频）→ static/videos.html + KV")
    ap.add_argument("--directory", action="store_true", help="Directory（网址导航）→ static/directory.html（静态）")
    ap.add_argument("--tools", action="store_true", help="Tools（计算器 + 工具导航）→ static/tools.html（静态）")
    ap.add_argument("--sections", action="store_true", help="Tech/Bio 日报 → static/*.html")
    ap.add_argument("--all", action="store_true", help="全都跑")
    ap.add_argument("--days", default="7", help="Tech/Bio 的回溯天数，默认 7")
    args = ap.parse_args()

    if not (args.news or args.markets or args.trending or args.videos
            or args.directory or args.tools or args.sections or args.all):
        ap.print_help()
        return 2

    started = time.time()
    if args.news or args.all:
        do_news()
    if args.markets or args.all:
        do_markets()
    if args.trending or args.all:
        do_trending()
    if args.videos or args.all:
        do_videos()
    if args.directory or args.all:
        do_directory()
    if args.tools or args.all:
        do_tools()
    if args.sections or args.all:
        do_sections(args.days)

    print("\n全部完成，总用时 %.0fs" % (time.time() - started))
    return 0


if __name__ == "__main__":
    sys.exit(main())
