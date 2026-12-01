#!/usr/bin/env bash
# 批量统计多个仓库的月度/周度代码量
set -euo pipefail

REPOS=(
  "~/code/duanjuchuhai"
  "~/code/h3-gateway"
  "~/code/h3复现/RenderedClips_h3"
  "~/code/h3复现/h3_1_16_素材_20261117"
  "~/code/h3复现/H3_ref2va_prompt_manual_20261117_1759"
  "~/code/骆驼祥子 AI 短剧"
)

AUTHORS=(zhiquanchi zhiquanchi zhiquanchi)

SINCE="${SINCE:-2026-11-02}"
UNTIL="${UNTIL:-2026-11-30 23:59}"

COUNT="$(dirname "$0")/count.sh"

for repo in "${REPOS[@]}"; do
  [ -d "$repo/.git" ] || continue
  echo "===== $(basename "$repo") ====="
  ARGS=(--since "$SINCE" --until "$UNTIL")
  for a in "${AUTHORS[@]}"; do
    ARGS+=(--author "$a")
  done
  bash "$COUNT" "$repo" "${ARGS[@]}"
done
