---
name: boss-zhipin-apply
description: "BOSS直聘自动投递管道：DrissionPage 接管 Chrome，搜索岗位（接口监听取数）、按口径筛选、建立沟通并用 Vue 内部通道发送定制招呼语。含草稿补救脚本。触发词：BOSS直聘、boss直聘、自动投递、打招呼、发招呼语、投岗位、草稿没发送。"
---

# BOSS直聘自动投递 · Agent Skill

DrissionPage 自动化在 BOSS 直聘(zhipin.com)搜索岗位、筛选、建立沟通、发送定制招呼语。全部流程 2026-10-01 实战验证。

## 环境准备（每次会话必查）

0. **先数调试实例再动手**（2026-10-12 教训）：`ps ax | grep "MacOS/Google Chrome" | grep -v Helper` 列出所有带 `--remote-debugging-port` 的实例，逐个 `curl /json/version` + DrissionPage 验 zhipin 登录态。**用户可能已用 `chrome_debug` 自启带登录态的实例（端口未必是 9222，如 56345）**——可用就直接用（fetch/deliver 均支持 `--port`），不要盲目重开 9222 或走 cookie 拷贝。cookie 拷贝救不了"服务端 session 过期"（wt2/zp_at 在文件里但 BOSS 判未登录）；多实例并存时"拷贝→kill旧实例→重启"顺序有竞态，必须**先全停 → 再拷贝 → 后启动**。
1. `pip3 install DrissionPage`（当前装的是 4.1.1.4）
2. **Chrome 154+ 禁止默认 profile 开调试端口**，直接 `--remote-debugging-port=9222` 启动会被静默忽略。必须走 cookie 最小集拷贝（见 `reference/browser-setup.md`），产物是独立 profile `~/Library/Application Support/ChromeZPAuto`。
3. 连接：`browser = Chromium(addr_or_opts='127.0.0.1:9222')`；验证登录态：打开 zhipin.com 后找 `css:.nav-figure`（头像元素，title=用户名）。注意 `text:登录` 会误匹配页脚，不能作为未登录判据。

## 核心流程

```
抓岗位（接口监听） → 筛选评分 → 逐个投递（详情页 JD核验 → 立即沟通 → 按JD生成招呼语 → Vue通道发送） → 台账
```

### 1. 抓岗位：监听接口，不解析 DOM

```python
tab.listen.start('joblist')
tab.get('https://www.zhipin.com/web/geek/job?query=<关键词URL编码>&city=101020100')  # 101020100=上海
pkt = tab.listen.wait(timeout=12)
jobs = pkt.response.body['zpData']['jobList']   # 每页15条，字段齐全
tab.listen.stop()
```
字段：`jobName/salaryDesc/skills/jobExperience/jobDegree/brandName/brandIndustry/bossName/bossTitle/goldHunter/encryptJobId`。链接 = `https://www.zhipin.com/job_detail/{encryptJobId}.html`。
关键词轮换示例：AI应用 / Agent开发 / 大模型应用 / Python后端 / LLM / AI工程师 / 智能体。

**⚠️ 翻页（2026-10-09 变更）**：URL 加 `&page=N` 的方式**已失效**（前端不读，p1/p2 数据重叠）。搜索接口是 POST，翻页必须走 **XHR + 风控 header（zp_token/token/traceId）**，裸 XHR 会触发 `code:37 您的环境存在异常`。已封装：`scripts/fetch_jobs_paged.py`（p1 走页面请求刷 token、p2+ 走 XHR，自动重试），详见 `reference/fetch-paging.md`。抓 50 条目标池子命令示例：

```bash
python3 scripts/fetch_jobs_paged.py --keywords "AI应用,Agent开发,大模型应用,Python后端,LLM,AI工程师,智能体,人工智能,AI开发,大模型,Python开发,Agent,算法工程师,AI应用开发,LLM应用,大模型开发,智能体开发,Python,AI产品,RAG,大模型应用开发,Python工程师,机器学习,AI算法,LLM开发,后端开发,AI Agent,提示词工程师,NLP,大模型工程师" --pages 1,2 --out /tmp/boss_jobs.json
```

### 2. 筛选（用户作者的口径，2026-10-01 定）

- 排除：薪资下限 <16K；讲师/销售/客服/测试/运维/前端/实习；硬性硕博；主栈 Java/C++/Go 无 Python
- 排除：大厂（蚂蚁/网易/华为/小红书/拼多多/美团/字节/蔚来/电信运营商…）、外包（TEKsystems/中电金信/亿达/软通/文思海辉/塔塔…）、人力资源行业公司（猎头岗雇主不明）
- 方向判别：jobName+skills 含 agent/大模型/LLM/智能体 → Agent 招呼语；否则 Python 招呼语
- 招呼语模板与事实红线：`求职材料/文案与模板/招呼语-三方向-Agent-Python-RPA-2026-09-30.md`（红线：LangGraph 只写"了解"；RAG 只写"熟悉基本链路"）

### 3. 投递：详情页两道闸（JD 学历核验 → Boss 活跃度）

**闸一 · JD 学历硬性核验**（大专红线）：打开详情页后读 JD 主文本（`css:.job-sec-text`，约 300-600 字），命中 `硕士/博士/统招本科/985/211/全日制本科` → 跳过（2026-10-07/08 实测拦截率 ~15%，拦截 9-16 条/批）。

**闸二 · 活跃度代理**（BOSS 网页端无发布时间字段）：2026-10-08 起页面结构为 `.job-boss-info .name` + 内部 `.boss-online-tag`（旧 `.boss-info/.job-sider .name` 已失效）。状态值如 `在线/刚刚活跃/今日活跃/N日内活跃/本周活跃/2周内活跃/月内活跃`，分级：0=在线/今日 1=3日内 2=本周 3=2周内 4=月内 9=更早/未知。**投递量优先时用 `--min-level 9` 全投**（10-07/10-08 实际口径，不活跃只影响回复率不影响上限）。

沟通动作链（**2026-10-13 改版适配版，已落进 deliver.py，勿用旧版手写流程**）：
```python
tab.get(job_url)
btn = tab.ele('css:.btn-startchat')      # 文本含"继续"=已沟通过：点击进聊天页走"补发/已有定制语"判断
already = '继续' in btn.text.strip()
btn.click()                              # 此时 BOSS 自动发账号默认招呼语（"贵司的XX岗位还在招人么…"）
# ⚠️ 2026-10-13 起不再弹确认框：.dialog-wrap .btn-sure 改为可选（出现才点，不出现不算失败）
dlg = tab.ele('css:.dialog-wrap .btn-sure', timeout=3)
if dlg: dlg.click()
# ⚠️ 改版后"立即沟通"跳转 /chat 但【不自动选中会话】（聊天区空状态）——
#    必须用 open_chat_with() 在会话列表按公司名定位，且只能用 DrissionPage 原生 click
#    （JS 的 el.click() 对 Vue 列表无效），点击后 .chat-input 才渲染
# ⚠️ 会话归属校验：读 .chat-conversation .top-info-content（不是 .name-box——它在列表项里）
# ⚠️ 发送前 chat_state() 判断：已有定制语 → skip；对方已回复且已沟通 → 不插话 skip
```

### 4. 招呼语：按 JD 生成（2026-10-09 新增）+ Vue 通道发送（2026-10-08 修复版）

**生成（按 JD 逐岗定制，替换旧的固定模板）**：投递流程在详情页已读到 JD 全文（`jd_block()` 同时返回），调 `scripts/gen_greeting.py`（qwen3.8-flash）生成 100-160 字定制招呼语：

- 素材库 = resume-common-db 既有事实（Agent 底座 / 工具与提示词 / MCP + Function-Calling / 模型集成 / 视频理解 / 后端栈 / 量化收益），prompt 硬约束"只能用素材事实、禁引申技能词"
- **年限口径（2026-10-12 用户定，一切对外文案通用）**：只写"7 年工作经验"，**禁止任何其他工作时长**（近1.5年/5年电商/3年等）。`_sanitize` 已硬校验（豁免"7年经验"后匹配 [1-6]年/一年半/1.5/近N年/半年 即拒绝）；AI/Agent 经历用"主攻/在做/日常在用"表述，不带时长
- **逐岗不同（2026-10-12 用户定）**：同批 50 条介绍词必须篇篇不同。三层机制=①`gen_greeting(avoid=used_msgs[-8:])` 注入已用文案要求换开头/选材/结尾（≥8字连续重复禁止）+ temperature 1.0；②deliver 发送前字符 bigram Jaccard ≥0.62 判重→重新生成（最多3次）；③兜底模板 Agent/Python 各 3 变体按岗位哈希轮换。实测 10-12 全天 50 篇全唯一、0 对高相似、100% llm 来源
- 红线校验（`_sanitize`）：框架名（LangGraph / AutoGen / CrewAI / LlamaIndex）**一律不出现**（2026-10-09 实测"熟悉RAG基本链路及LangGraph"这类并列句会越界，索性全不写）；RAG 禁"落地/主导/精通"；禁未用过的工具（UiPath / UiBot）；禁公司名 / 表情；60-220 字。不过 → 拒绝并回退模板
- 兜底：API 异常 / 校验不过 / gen_greeting import 失败 → 自动回退模板变体（greet_agent / greet_python），结果 JSON `msg_src` 字段区分 llm / template
- API：千问 `https://internal.example.invalid/compatible-mode/v1/chat/completions`，模型 qwen3.8-flash；key 查找顺序：env `QWEN_KEY_PATH` → `~/.qwen_key` → `~/Documents/求职材料/融资雷达/.qwen_key`
- 自测：`python3 scripts/gen_greeting.py --job "岗位名" --brand "公司" --jd-file /tmp/jd.txt --direction agent`
- 实测（2026-10-09）：三个方向 JD 生成质量良好（Agent 底座 JD 自动选中 MCP / Function-Calling / AI Coding 工具；视频 Agent JD 选中 Gemini 视频理解 / ComfyUI / FFmpeg），真实投递 2 条发送后会话列表确认送达

**发送通道**：BOSS 聊天是 **Vue 1.0 自定义富文本**：`ele.input()`、CDP 键鼠模拟、合成 InputEvent/paste 派发**全部进不了内部 state**，点发送按钮=空发，文字滞留成草稿。唯一可靠通道，**且必须「focus + showEditor=true + paste/submit 分两次调用」**（详见 `reference/send-channel.md`）：

```python
PASTE_JS = """
const input = document.querySelector('.chat-input');
const vm = input.parentElement.__vue__;
input.focus();
try { vm.showEditor = true; } catch(e) {}
const msg = arguments[0];
const clip = {getData: function(t){ return msg; }, types: ['text/plain']};
const ev = {clipboardData: clip, originalEvent: {clipboardData: clip},
            preventDefault(){}, stopPropagation(){}, target: input};
vm.handlePaste(ev);
const n = String(vm.getInputText()).length;
if (n < 5) return 'state-not-set';
return 'pasted:' + n;
"""
SUBMIT_JS = """
const input = document.querySelector('.chat-input');
const vm = input.parentElement.__vue__;
input.focus();
try { vm.showEditor = true; } catch(e) {}
vm.handleSubmit();
return 'ok';
"""
tab.run_js(PASTE_JS, 招呼语); time.sleep(1.2); tab.run_js(SUBMIT_JS)
```

- **同一次 run_js 里连着 paste+submit 会静默失败**（state 已写入、返回 ok、但消息不发）——2026-10-08 实测 3/3 失败 vs 两步式 51/51 成功
- 残留 ≥3 字时补调一次 SUBMIT_JS（发送成功后 state 已清空，重复 submit 不会重发）
- **验证标准（防假阳性）**：发送后 `querySelector('.chat-input')` 文本必须清空（<3字）。**绝不允许**用 `tab.ele('text:招呼语片段')` 验证——草稿文字就在页面里，永远命中
- **发送前必须确认 `.chat-input` 已渲染**（2026-10-13）：改版后它只在"会话被选中"后出现且渲染滞后，直接 run_js 会 `TypeError: Cannot read properties of null` 崩溃。deliver.py 的 send_message 已含 `wait.ele_displayed` + 全链路 try/except
- **会话内已有定制语判据**（2026-10-13）：`chat_state()` 遍历 `.message-item`——我方消息 ≥80 字且不含默认招呼语特征句（"还在招人么/我想自荐一下"）= 已有定制语；有对方非系统消息 = 已回复（已沟通场景下不插话）。同公司多岗位共用会话，第二岗自动 skip

### 5. 红线与风控

- 每次动作间隔 `random.uniform(10, 18)` 秒；每 6 个成功休止 50-90 秒（2026-10-08 晚间/10-09 实测节奏）；单日沟通 ≤50 次为保守值（实测 76 条未触发硬顶）
- 风控检测词必须精确：`操作频繁/安全验证/请前往App验证/拖动滑块/您的访问出现异常`，URL 含 `securityCheck`。**禁止裸"异常"两字**——JD 正文"异常处理/异常可回退"会误杀
- 聊天页右下角"下载App"二维码浮层遮挡发送按钮，坐标点击会落空——这就是必须走 Vue 内部通道的原因之一

### 6. 草稿补救（草稿=文字在输入框未发送）

会话列表 `css:.friend-content-warp` 文本含 `[草稿]` 即滞留。补救脚本 `scripts/rescue_drafts.py`：逐个点开会话 → `box.text` 读草稿全文 → Vue 通道发送 → 验证清空。违规会话传空串清草稿。

## 脚本

| 脚本 | 用途 |
|---|---|
| `scripts/fetch_jobs_paged.py` | **多关键词×多页抓取（推荐）**：XHR+风控 header 翻页（2026-10-09 版），`--pages 1,2,3 --degree 202`，支持续跑 |
| `scripts/fetch_jobs.py` | 多关键词抓岗位池（仅 p1）→ JSON（`--degree 202`=大专筛选，不传=不限学历） |
| `scripts/screen_jobs.py` | 按口径评分排序 → 候选队列 |
| `scripts/gen_greeting.py` | **按 JD 生成定制招呼语**（qwen3.8-flash + 事实红线校验 + 模板兜底），deliver.py 自动调用；`avoid=` 参数注入已用文案实现逐岗不同（2026-10-12） |
| `scripts/deliver.py` | 批量投递（JD学历核验 + 活跃度过滤 + 按JD生成招呼语 + **逐岗 bigram 查重再生成** + 两步式Vue发送 + 风控红线 + 断连重连/增量保存 + **out 台账断点续跑**）；`--port` 连任意调试实例（2026-10-12）；**2026-10-13 改版适配**：弹窗可选、会话定位+归属校验（原生 click）、chat-input 等待、已有定制语/对方已回判断、用完自关标签页 |
| `scripts/rescue_drafts.py` | 扫描草稿 → 补发/清空 |
| `scripts/fetch_jobs_paged.py` / `deliver.py` | **均已在结束时关闭自己开的标签页**（2026-10-13）——旧版每次 new_tab 不关，一天下来堆积 20+ 标签 |

## 池子深度经验（2026-10-09 更新）

单关键词单页仅 15 条，单轮 7 关键词 ≈ 105 条池子筛后仅出 10-15 条候选，**不够 50 条日目标**。要到 50 条：**关键词 ≥19 组 + 每词翻页 p1-p2/p3**，池子 ≥400 条 unique 才行。

- 2026-10-08：44 组关键词×页 → 441 条 → 投出 51 条（URL page 参数时代）
- **2026-10-09 实测（新通道）**：R2 用 30 词×p1-p3（67 次请求）→ **769 条 unique** → 筛 158 → 复核留 75 → 投 49 条（JD 学历闸拦 18 条）。单日 50 条目标用 `fetch_jobs_paged.py --pages 1,2`（30 词）即可轻松覆盖。
- 大专轮（degree=202）池子天然浅（7 词×p1-p2 → 172 条 unique → 筛 11 → 复核仅剩 2），日常 1-3 条即耗尽，重心放 R2 不限学历轮。

## 产出物约定

- 台账：`求职材料/投递记录/投递记录-YYYY-MM-DD-BOSS批次N.md`（岗位/公司/薪资/链接/活跃度/招呼语/状态）
- 岗位池与结果 JSON：`求职材料/渠道雷达/boss自动化/`

## ⚠️ 脱浏览器尝试的结论（2026-10-21 Reqable 抓包）

Reqable 完整抓包 + 纯 HTTP 实测（详见 `求职材料/boss-capture/接口地图-20261021.md`）：

- **读接口技术上都能脱离浏览器**：搜索 `joblist.json`、详情页 HTML、会话列表
  `zprelation/friend/getGeekFriendList.json`、聊天历史 `zpchat/geek/historyMsg`
  —— 用 cookie 直连全部成功，**不需要** zp_token/token/traceId 三个 header。
- **但高频直连会被风控**：连续 4-5 次纯 HTTP 调用后账号落入验证态
  （`code:37 您的环境存在异常`，页面挂 geetest），冷却 45s+ 无效；
  约 2-3 分钟后自动恢复（无需人工过滑块）。
- **根因推测**：不是缺 header，而是纯 HTTP 缺少浏览器行为信号
  （浏览器每次请求后上报 `apm-fe.zhipin.com/wapi/zpApm/actionLog/fe/common.json`）。

**因此：现有 DrissionPage 页面内 XHR 方案不要改成纯 HTTP 直连。**
页面上下文自带行为信号，这才是它至今零风控的原因。
纯 HTTP 只适合低频精确查询（查单个 JD、读一次会话列表）。

### 发消息通道（脱浏览器唯一硬阻碍）
自定义消息走 **MQTT over WebSocket**（非 HTTP），逆向自页面 `window.ChatWebsocket`：
- 服务器池：`GET /wapi/zpchat/config/ws` → `["ws6","ws","ws2"].zhipin.com`
- 协议：Paho MQTT 3.1.1，路径 `/chatws`，topic `chat`，QoS 1
- 认证：`userName = _PAGE.token + "|0"`，`password = settings.password`，`cleanSession=true`
- 载荷：`payload.toArrayBuffer()` 私有二进制格式

务实做法：不自己实现 MQTT，改用 `tab.run_js()` 复用页面自身通道发消息
（比模拟点击更稳，仍挂着浏览器）。

### 投递接口（比模拟点击更干净的入口）
```
POST /wapi/zpgeek/friend/add.json?securityId=<搜索结果里的 securityId>&jobId=<encryptJobId>
Content-Length: 0
```
响应直接返回服务端默认招呼语 `zpData.greeting`，以及后续发消息用的新 `securityId`、
`encBossId`。**这一步成功即完成投递**（含默认招呼语自动发送）。
注意：`securityId` 每次搜索都会变，必须用同批次返回值。

