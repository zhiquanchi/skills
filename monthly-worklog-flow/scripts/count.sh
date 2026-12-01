#!/usr/bin/env bash
# 统计单个 Git 仓库的新增/删除/净增行数
set -euo pipefail

if [ $# -lt 1 ]; then
  echo "用法: bash count.sh <repo> [--since DATE] [--until DATE] [--author NAME ...] [--no-exclude]" >&2
  exit 1
fi

REPO="$1"
shift
SINCE="4 weeks ago"
UNTIL="now"
AUTHORS=()
EXCLUDE=1

while [ $# -gt 0 ]; do
  case "$1" in
    --since) SINCE="$2"; shift 2 ;;
    --until) UNTIL="$2"; shift 2 ;;
    --author) AUTHORS+=("$2"); shift 2 ;;
    --no-exclude) EXCLUDE=0; shift ;;
    *) echo "未知参数: $1" >&2; exit 1 ;;
  esac
done

AUTHOR_ARGS=()
for a in "${AUTHORS[@]}"; do
  AUTHOR_ARGS+=(--author="$a")
done

LOG_ARGS=(log --all --no-merges --since="$SINCE" --until="$UNTIL" "${AUTHOR_ARGS[@]}" --pretty=format: --numstat)

if [ "$EXCLUDE" -eq 1 ]; then
  EXCLUDES=(
    -- .
    ':(exclude)**/uv.lock'
    ':(exclude)**/pnpm-lock.yaml'
    ':(exclude)**/package-lock.json'
    ':(exclude)**/yarn.lock'
    ':(exclude)**/Cargo.lock'
    ':(exclude)**/fixtures/**'
    ':(exclude)**/lib/catalog/snapshot/**'
    ':(exclude)**/*.json'
    ':(exclude)**/*.md'
  )
  LOG_ARGS+=("${EXCLUDES[@]}")
fi

git -C "$REPO" "${LOG_ARGS[@]}" 2>/dev/null \
  | awk 'BEGIN {add=0; subs=0; loc=0} {add+=$1; subs+=$2; loc+=$1-$2} END {printf "新增行数：%s，删除行数：%s，净增行数：%s\n", add, subs, loc}'
