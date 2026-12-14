#!/bin/sh
# 容器里的循环：构建一次 → 睡 BUILD_INTERVAL 秒 → 再构建
# 想改成「每天一次」就把 BUILD_INTERVAL 设成 86400
set -u

INTERVAL="${BUILD_INTERVAL:-21600}"

echo "[loop] 启动，间隔 ${INTERVAL}s"

while true; do
    echo "[loop] $(date -u '+%Y-%m-%dT%H:%M:%SZ') 开始构建"
    python /app/build_static.py --out /site || echo "[loop] 构建返回非零（保留上一次产物）"
    sleep "$INTERVAL"
done
