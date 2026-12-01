---
name: monthly-worklog-flow
description: 月度工作登记全流程——Confluence 任务汇总与 Jira 子任务对齐、按 Git 提交起草工作说明并经审计敏感词检查、用 ego-lite 或 REST 登记 Jira 工作日志并校验、填写 Confluence 月度总结、统计代码量。当用户要登记/核对 Jira 工作日志、对齐 Confluence 与 Jira 任务、填写月度成果物汇总或统计月度代码量时使用。
version: 1.0.0
---

# 月度工作登记全流程

把一次月度工作登记从「任务对齐」到「代码量统计」的完整链路固化下来。共 6 步，按顺序执行。

## 关键常量

| 项 | 值 |
|---|---|
| Jira | `http://internal.example.invalid`，登录用户「作者」 |
| Jira 项目 | `[编号已脱敏]`，父任务 `[编号已脱敏]-1790`【解说大模型】短剧AIGC预研 |
| Confluence 任务汇总页 | `pageId=[编号已脱敏]`，标题「21作者--2026年Q4（11月2日-12月）成果物汇总--python」 |
| Confluence 月度总结页 | `pageId=[编号已脱敏]` |
| Confluence 月度总结参考页 | `pageId=[编号已脱敏]` |
| 工作日志口径 | 每个子任务最多 5d；每天 1d；开始时间 10:00 上午 |
| 提交人口径 | `zhiquanchi` / `zhiquanchi` / `zhiquanchi`（`ZCode` 视情况计入） |

详细 ID、仓库清单、API 用法见 `references/` 目录。

## 第 1 步：任务对齐

读 Confluence 任务汇总页（`pageId=[编号已脱敏]`），拿到按周拆解的任务清单（周期、需求要点、验收标准）。

与 Jira 父任务下的子任务逐条对齐。标题通常直接对应：

| Confluence 任务 | 周期 | Jira 子任务 | issue ID |
|---|---|---|---|
| 任务一 剧本翻译服务与第一集生产 | 11-02~11-06 | [编号已脱敏]-1715 | [编号已脱敏] |
| 任务二(W46) 剧本到视频流水线与 H3 网关 | 11-09~11-13 | [编号已脱敏]-1716 | [编号已脱敏] |
| 任务三(W47) 拍摄脚本/H3 批量渲染与单集全自动 | 11-16~11-20 | [编号已脱敏]-1717 | [编号已脱敏] |
| 任务四(W48) 原生旁白、PromptPlan 与 h3-gateway | 11-23~11-26 | [编号已脱敏]-1718 | [编号已脱敏] |

**坑**：1716/1717/1718 的 issue ID 是 [编号已脱敏]/[编号已脱敏]/[编号已脱敏]，彼此只差 1，极易填错。登记后用 REST 核对，发现错登要 DELETE 重登。

取 Jira 数据（浏览器已登录）：
```bash
# 浏览器会话内
GET /rest/api/2/issue/[编号已脱敏]-1715/worklog
GET /rest/api/2/issue/[编号已脱敏]-1715?fields=summary,status
```

## 第 2 步：按 Git 提交起草工作说明

每个工作日一条说明，用「开发 xxx 模块/功能」口吻，内容来自该周对应仓库的 Git 提交。`--all` 覆盖所有分支（任务提交常不在当前分支）。

```bash
git -C <repo> log --all --since="2026-11-02" --until="2026-11-06 23:59" \
  --format="%ad %h %s" --date=short
```

仓库与任务的对应、各周提交检索命令见 `references/repos-and-commits.md`。

## 第 3 步：审计敏感词（必须）

起草后交给 `jira-log-auditor` subagent，依据《Jira工作日志填写规范（2022版）》V1.5 审查。已知命中词及替换：

| 命中词 | 替换为 |
|---|---|
| 部署 | 环境配置 / 环境适配 |
| 测试（用例） | 用例 |
| 安装（接口） | 加载（接口） |
| 调研 | 链路打通与能力适配编码 |

规则详情见 `references/audit-rules.md`。

## 第 4 步：登记 Jira 工作日志

**优先用 REST**（快得多，避免 UI 逐个操作）：
```bash
POST /rest/api/2/issue/[编号已脱敏]-1715/worklog
content-type: application/json
{
  "timeSpent": "1d",
  "started": "2026-11-02T10:00:00.000+0800",
  "comment": "开发 xxx 模块……"
}
```

若用户明确要求用 ego-lite 走 UI：在 issue 页点「更多」→「登录工作」(`a#log-work`)，填 `input[name=timeLogged]`=1d、`input[name=startDate]`=日期+" 10:00 上午"，切「文本」tab 后填可见 textarea，提交。UI 逐条慢，建议单脚本循环或直接 REST。

## 第 5 步：校验（必须）

逐 issue 核对条数、日期、工时、开始时间：
```bash
GET /rest/api/2/issue/[编号已脱敏]-1715/worklog
```
发现错登：
```bash
DELETE /rest/api/2/issue/<错登的issue>/worklog/<worklogId>
```
然后用正确 issue ID 重新 POST。

## 第 6 步：填写 Confluence 月度总结

在 `pageId=[编号已脱敏]` 的「11月 → 1、当月完成处理的任务…」表格里，按参考页 `pageId=[编号已脱敏]` 的格式填：JIRA 列和说明列都做成 Jira 链接，文档列贴成果物汇总页链接。

**只填有对应成果物的任务**，不要照搬模板的空行数量（本例 4 个任务就填 4 行，不要补第 5 行）。

用 Confluence REST 改页面（version 要 +1，带 `X-Atlassian-Token: no-check`）：
```bash
GET /confluence/rest/api/content/[编号已脱敏]?expand=body.storage,version,title
PUT /confluence/rest/api/content/[编号已脱敏]
{
  "id": "[编号已脱敏]", "type": "page", "title": "...",
  "version": {"number": 当前版本+1},
  "body": {"storage": {"value": 新HTML, "representation": "storage"}}
}
```

注意：DNS 有时把 `internal.example.invalid` 解析到不可路由的 `198.18.0.13`；浏览器已登录态可用，curl/WebFetch 不一定可达。新会话的 page 在 `chrome://new-tab-page`，须先 `goto` Confluence 页面才能用 `page.fetch` 相对路径。

## 第 7 步：代码量统计

```bash
bash ~/.codebuddy/skills/monthly-worklog-flow/scripts/count.sh <repo> \
  --since "2026-11-02" --until "2026-11-30 23:59" \
  --author zhiquanchi --author zhiquanchi --author zhiquanchi

bash ~/.codebuddy/skills/monthly-worklog-flow/scripts/batch.sh
```

输出格式：`新增行数：X，删除行数：Y，净增行数：Z`。口径与排除规则见 `scripts/` 与 `references/audit-rules.md`。

## 执行纪律

- 后台/批量任务要显示进度（ego-browser 单脚本循环，最后统一打印结果）。
- 登记、改页面属共享状态操作，先完成全部准备再执行，执行后必须校验。
- 用户偏好已固化到项目 memory：用 ego-lite 代填（最新口径），1d / 上午10点 /「开发」口吻。
