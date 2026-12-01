---
name: git-line-stats
description: 统计 Git 仓库在指定时间范围内、指定提交人的新增/删除/净增代码行数，自动排除依赖锁文件、测试数据、快照、文档等非代码文件。当用户要求统计代码量、提交行数、净增行数，或需要填写 Jira/Confluence 的「代码量统计」时使用。
version: 1.0.0
---

# Git 代码量统计

统计 Git 仓库在指定时间范围内、指定提交人的新增行数、删除行数、净增行数。输出格式：

```
新增行数：14601，删除行数：1535，净增行数：13066
```

## 核心脚本

`scripts/count.sh` 封装了全部口径，直接调用：

```bash
bash ~/.codebuddy/skills/git-line-stats/scripts/count.sh <repo> [选项]
```

参数：
- `<repo>`：仓库路径（必填）
- `--since <date>`：起始时间，默认 `4 weeks ago`
- `--until <date>`：结束时间，默认 `now`
- `--author <name>`：提交人（可多次，OR 关系）；不传则不过滤
- `--no-exclude`：不排除非代码文件（默认排除）
- `--all`：统计所有分支（默认开启）

示例（单个仓库，按提交人过滤）：

```bash
bash ~/.codebuddy/skills/git-line-stats/scripts/count.sh ~/code/duanjuchuhai \
  --since "2026-11-02" --until "2026-11-30 23:59" \
  --author zhiquanchi --author zhiquanchi --author zhiquanchi
```

## 批量统计多个仓库

`scripts/batch.sh` 按周拆分统计一组仓库，输出每个仓库的周度行数：

```bash
bash ~/.codebuddy/skills/git-line-stats/scripts/batch.sh
```

仓库清单和提交人在脚本顶部的 `REPOS` / `AUTHORS` 变量里维护。

## 口径说明

统计命令等价于：

```bash
git -C <repo> log --all --no-merges \
  --since="2026-11-02" --until="2026-11-30 23:59" \
  --author="zhiquanchi" --author="zhiquanchi" --author="zhiquanchi" \
  --pretty=format: --numstat \
  -- . ':(exclude)**/uv.lock' ':(exclude)**/pnpm-lock.yaml' \
      ':(exclude)**/package-lock.json' ':(exclude)**/yarn.lock' \
      ':(exclude)**/Cargo.lock' ':(exclude)**/fixtures/**' \
      ':(exclude)**/lib/catalog/snapshot/**' \
      ':(exclude)**/*.json' ':(exclude)**/*.md' \
  | awk 'BEGIN {add=0; subs=0; loc=0} {add+=$1; subs+=$2; loc+=$1-$2} END {printf "新增行数：%s，删除行数：%s，净增行数：%s\n", add, subs, loc}'
```

要点：
- `--all` 覆盖所有分支（任务提交常不在当前分支）；`--no-merges` 排除合并提交
- 多个 `--author` 是 OR 关系；注意 `|` 正则要写成 `\|`，直接用多个 `--author` 更稳妥
- 排除规则去掉 lock 文件、fixtures、catalog 快照、json、md，避免 vendor/生成物撑大数字
- `awk` 的 `BEGIN` 初始化必须有，否则空仓库输出为空
- 提交人身份可用 `git log --format="%an <%ae>" | sort | uniq -c` 查看
