#!/usr/bin/env bash
# 灿灿成长记：把一个目录里的照片按文件名日期排序，裁出灿灿的头部拼成一张大图。
#
# 用法：
#   scripts/成长拼图.sh <照片目录> [输出jpg] [参考照目录]
#
# 例：
#   scripts/成长拼图.sh ~/Pictures/灿灿每月一张
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
INPUT_DIR="${1:?用法: 成长拼图.sh <照片目录> [输出jpg] [参考照目录]}"
OUTPUT_FILE="${2:-$INPUT_DIR/../灿灿成长记.jpg}"
REFERENCE_DIR="${3:-/Users/zhaobaifeng/Documents/zhaoshican/原文件}"

# 参考照取自三个年龄段（婴儿期 / 幼儿期 / 学龄前）。ArcFace 取的是「与任一参考照的最大
# 相似度」，所以跨年龄段的照片也认得出来；只用一张早期的参考照会漏掉大孩子期的照片。
REFERENCE_FILES=(
  "2022-04-04 193227.livp"
  "2023-10-04 162547.jpg"
  "2025-09-25 143803.jpg"
)

reference_args=()
for name in "${REFERENCE_FILES[@]}"; do
  path="$REFERENCE_DIR/$name"
  if [[ -e "$path" ]]; then
    reference_args+=(--reference "$path")
  else
    echo "[提示] 参考照不存在，跳过: $path" >&2
  fi
done

if [[ ${#reference_args[@]} -eq 0 ]]; then
  echo "[错误] 一张参考照都没有，多人照片会选错人" >&2
  exit 2
fi

cd "$PROJECT_DIR"
exec .venv/bin/face-head sheet \
  --input "$INPUT_DIR" \
  --output "$OUTPUT_FILE" \
  "${reference_args[@]}" \
  --size 300 \
  --columns 4 \
  --threshold 0.25
