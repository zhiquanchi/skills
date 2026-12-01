# 仓库与按周提交检索

任务提交常分散在不同分支，必须加 `--all`。

## 仓库清单

| 仓库 | 对应任务/周 |
|---|---|
| `~/code/duanjuchuhai` | W1~W4 主力，翻译服务在 translator 分支、drama-pipeline / h3-gateway 等分支 |
| `~/code/h3-gateway` | W4，h3-gateway 前后端、生图网关 |
| `~/code/h3复现/RenderedClips_h3` | W3，ref2va 串行队列 |
| `~/code/h3复现/h3_1_16_素材_20261117` | W3，素材与成片 |
| `~/code/h3复现/H3_ref2va_prompt_manual_20261117_1759` | W3，提示词手册 |
| `~/code/骆驼祥子 AI 短剧` | W3，改编剧本 |

## 按周检索命令模板

```bash
WEEKS=(
  "2026-11-02 2026-11-06 任务一"
  "2026-11-09 2026-11-13 任务二"
  "2026-11-16 2026-11-20 任务三"
  "2026-11-23 2026-11-26 任务四"
)
for w in "${WEEKS[@]}"; do
  set -- $w
  echo "=== 周：$3 ==="
  git -C ~/code/duanjuchuhai log --all \
    --since="$1" --until="$2 23:59" \
    --format="%ad %h %s" --date=short | grep -v -E "i18n|Russian|..."
done
```

## 已知大文件来源（代码量统计时排除）

- `tests/fixtures/catalog.json`（16k 行）、`lib/catalog/snapshot/catalog.json`
- `frontend/src/i18n/ru/dashboard.ts`
- `skills/short-drama*/scripts/*.py`
- `uv.lock`、`frontend/pnpm-lock.yaml`
- h3-gateway 的 `frontend/`（vendor 上游 v1.0.0 整体导入）

排除规则见 `scripts/count.sh`。
