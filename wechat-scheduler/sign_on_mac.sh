#!/bin/bash
# 在 Mac 上运行：签名 out/ 里的所有 .shortcut，输出到 signed/
# 需要：macOS 12+，已登录与 iPhone 相同的 Apple ID。
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p signed
for f in out/*.shortcut; do
  name="$(basename "$f")"
  echo "签名 $name ..."
  shortcuts sign --mode anyone --input "$f" --output "signed/$name"
done
echo
echo "完成。把 signed/ 里的文件 AirDrop 到 iPhone（或放进 iCloud 云盘后在 iPhone 上点开）导入。"
open signed 2>/dev/null || true
