---
name: diagnose-liandao-stalled-run
description: 诊断炼刀 AI 员工（python-app 原生 PySide6 窗口）桌面动作链「跑一半停住」的固定流程：把步骤条符号（✓/✗/⚠/…）映射到动作单元状态，再按 execution_graph 的轮次/时间预算与 close_unit 路由，判定是静默中止还是真挂起，并给出轮次/秒数预算修复建议。当用户在真实账号跑 desktop_outreach 等动作链后进度停住、剩余单元没开始、出现 ✗ 单元，或问「为什么卡到这里」「是不是死循环」「启动命令是不是换了」「a3/a4 怎么没跑」「为什么没有提示就结束了」时使用。只做诊断与建议，不自动改代码，不处理真实私信的撤回/重发。
---

# 诊断炼刀跑一半停住

## Overview

炼刀的运行结束有两种：一种有提示，一种**完全没有提示**（abort 路径不写事件）。本 skill 用来先分辨是哪一种，再定位是哪个预算把链掐断的，避免把「设计上的静默中止」当成「挂死」去重启或改架构。

适用代码：仓库根的 `python-app/app.py`（内核 + 两张 LangGraph 状态图）与 `python-app/qt_ui.py`（步骤条与日志渲染）。启动入口是 `scripts/start-mac.sh`（`uv run --directory python-app python app.py`），它不是 web 服务、不开浏览器。

## 前置：确认可复现的观察面

先向用户拿到或截到这三样，缺一样就只能给假设：

1. 步骤条上每个单元（a1/a2/a3…）当前显示的符号与文案；
2. 日志区最后一行的内容（尤其是最后一个 `✓/✗ aX 第N轮 <action> → ...`）；
3. 底部按钮状态：「执行/开始」是否已恢复成可点（= 运行已结束）还是仍置灰/显示进行中（= 图还在跑）。

同时确认执行前配置面板里该单元的「每个动作默认轮次」「秒数」填的是多少，以及单元是否属于桌面动作（桌面有轮次下限，见下）。

## 步骤 1：符号 → 单元状态

以 `qt_ui.py` 的 `UNIT_MARKS` / `UNIT_LABELS` 为唯一权威（若代码与本表不一致，以 grep 到的当前实现为准）：

| 符号 | status | 文案 | 路由后果 |
|---|---|---|---|
| ✓ | `completed` | 完成 | 继续下一个单元 |
| ✗ | `failed` | 失败 | `close_unit` → **abort** |
| ✗ | `timeout` | 超时 | `close_unit` → **abort** |
| ✗ | `max_rounds` | 轮次用尽 | `close_unit` → **abort** |
| ✗ | `rejected` | 已拒绝 | `close_unit` → **abort** |
| ⚠ | `waiting_user` | 等人工 | `close_unit` → **human_gate**，可续跑 |
| … | `running` | 进行中 | 仍在 `next_round` 循环里 |

关键区分：**⚠ 是等你**（`resume_agent` 能接上，不算故障）；**✗ 是整链到此结束**（后续单元永远不会开始）。

## 步骤 2：按符号名 grep 当前实现（不要用记忆里的行号）

行号会随提交漂移，一律用符号名定位：

```
grep -n 'UNIT_MARKS\|UNIT_LABELS' python-app/qt_ui.py
grep -n 'node_next_round\|node_close_unit\|node_abort\|node_human_gate\|node_unit_error' python-app/app.py
grep -n 'max_rounds\|max_seconds' python-app/app.py
```

需要读到的四个事实：

1. **桌面轮次下限**：`node_pick_unit` 里对桌面模式有 `unit["max_rounds"] = max(int(...), 4)` 这类 floor —— 配置面板填 3 也没用，实际上限是 4；
2. **轮次判定**：`node_next_round` 中 `if state["round_no"] >= int(unit["max_rounds"])` → 置 `max_rounds` 并停止取新动作；同一节点还判 `time.monotonic() - started >= max_seconds` → 置 `timeout`；
3. **路由收敛**：`node_close_unit` 里 `status == "waiting_user"` → human_gate；`status != "completed"` → abort；否则 `index+1` → pick_unit；
4. **abort 静默**：`node_abort` 只写 `run["status"]` / `run["stop_reason"]` 并 `route=end`，**不往 `run["events"]` append 任何事件**，`describe_event` 也没有对应分支 —— 这就是日志区看不到「已中止」的原因。

预算归属：`max_rounds`/`max_seconds` 是**每个动作单元独立**的，只约束该单元的 observe→think→act→verify 循环，不被其它单元消耗。

## 步骤 3：判定静默中止 vs 真挂起

按下表落结论：

| 观察 | 结论 | 依据 |
|---|---|---|
| 剩余单元停在「未开始」+ 按钮已可点 + 日志无中止提示 + 末单元 ✗ | **静默 abort**（正常行为） | `close_unit` → `abort` → END，且 abort 不发事件 |
| 末单元 `…` + 按钮仍在进行中 + 事件还在追加 | **图还在跑**，是慢不是卡 | 仍在 `next_round` 循环内 |
| 单元显示 `round/max_rounds` 已到上限附近、最后几条是 `desktop_wait ✓`/重复同一动作 | **预算耗尽型静默 abort** | `node_next_round` 的 `>= max_rounds` |
| 有 `⚠ 需要人工处理` | **human_gate**，等确认续跑 | `status == waiting_user` |
| 事件停在 `action_error`/`action_rejected` 后无后续 | 先看 `unit_error` 把它归成 failed 还是 waiting_user | `node_unit_error` |
| 单元长但日志只有 `outreach_screen` 在滚动、无 `dm_sent` | 触达内层循环自限，不等于整链卡住 | `run_desktop_outreach` 里预算将用尽会 `outreach_stopped` |

日志事件类型（`describe_event` 能渲染的全部）：`unit_started`、`action`、`action_error`、`action_rejected`、`user_action_required`、`user_resumed`、`plan_ready`、`dm_sent`、`dm_skipped`、`outreach_started`、`outreach_screen`、`outreach_stopped`。若某类型不在其中，它就算发生了也不可见 —— 排查时优先怀疑这一类。

另需排除的两类「看起来像卡住」：
- **启动方式没换**：`scripts/start-mac.sh` 仍是 `uv run python app.py` 原生窗口；不要顺着「是不是命令换了」去改脚本。
- **App 不加载 Skill 文档**：全仓没有任何代码读取 `.qoder/skills/**/SKILL.md`，私信逻辑内置在 `app.py` 的 `run_desktop_outreach`。那份 skill 是给窗口外的 Qoder 用的镜像文档，运行期不参与决策 —— 别把「skill 没生效」当故障原因。

## 步骤 4：给修复建议（只说方案，改代码前先问）

按影响排序，通常第 1、2 条就够了：

1. **提高该单元轮次**：搜索+点进视频这类单元，桌面 floor 的 4 轮明显不够（输入关键词、点历史标签、等待就消耗完了）。建议 6–8 轮；或让面板填的值真正生效，别被 floor 架空。
2. **提高时间预算**：沿用 `app.py` 提示词里既有惯例 —— 需要反复滚动加转录的采集类单元 `max_seconds` ≥ 300；要同时滚动、定位、逐人往返的触达单元 ≥ 600（硬上限 900）。
3. **把静默中止显式化**：在 `node_abort` 里 append 一条 abort 事件，并在 `qt_ui.py` 的 `describe_event` 加对应分支，输出形如「已中止：a2 轮次用尽，a3/a4 未执行」。这是消除「像卡住」错觉的根本修法。
4. **让非理想收尾可续跑**：若希望轮次用尽时转人工而不是直接 abort，需在 `node_close_unit` 区分 `max_rounds`/`timeout` 与 `failed`，属行为变更，必须单独取得同意。

## 边界与安全

- 本 skill 只诊断与建议。任何 `app.py`/`qt_ui.py` 改动都要先向用户确认再动手。
- 若诊断中发现已真实发出私信（尤其占位内容误发），**不要在本 skill 内做撤回或重发**，转交 `douyin-comment-outreach` 的发送前确认流程；不可逆动作一律演练模式先行。
- 不要在诊断期间重启 App 或清空配置，那会丢掉当前 `run["events"]` 现场。

## 验证本 skill 的结论

用已知案例自检：a2 在 `desktop_wait ✓` 后日志再无输出、a3/a4 未开始、按钮恢复可点、a2 显示 ✗。正确结论应为「`max_rounds`(=桌面 floor 4) → `close_unit` → `abort` 静默结束」，一步得出，无需通读整个 `app.py`。若给出的是「死循环/需要重启」则本流程应用有误，回去复核步骤 3 的按钮状态与事件是否还在追加。