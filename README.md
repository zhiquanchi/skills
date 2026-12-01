# 自定义 AI Agent 技能集

从日常工作沉淀的 19 个技能，已做脱敏处理。目录结构与 CodeBuddy / Magpie 的 skill 规范一致，
将所需技能目录复制到对应 Agent 的 `skills` 目录即可使用。

## 技能列表

### 工作与效率

- [monthly-worklog-flow](monthly-worklog-flow/) — 月度工作登记全流程——Confluence 任务汇总与 Jira 子任务对齐、按 Git 提交起草工作说明并经审计敏感词检查、用 ego-lite 或 REST 登记 Jira 工作日志并校验、填写 Confluence 月度总结、统计代码量。当用户要登记/核对 Jira 工作日志、对齐 Confluence 与 Jira 任务、填写月度成果物汇总或统计月度代码量时使用。
- [git-line-stats](git-line-stats/) — 统计 Git 仓库在指定时间范围内、指定提交人的新增/删除/净增代码行数，自动排除依赖锁文件、测试数据、快照、文档等非代码文件。当用户要求统计代码量、提交行数、净增行数，或需要填写 Jira/Confluence 的「代码量统计」时使用。
- [sensitive-word-check](sensitive-word-check/) — 检查 Jira 工作日志/工作内容描述中的审计敏感词与违规表述，依据《Jira工作日志填写规范（2022版）》V1.5（2026-11-24 更新）。当用户要写或检查工作日志、Jira 登记内容、工作内容描述、日报文本是否含禁词，或问"这个词能不能写""这句日志合规吗"时使用；也用于检查 Confluence 需求文档里的工作描述是否踩审计红线。触发词：敏感词、禁词、违禁词、审计红线、日志合规、工作日志检查、这个词能写吗。
- [resume-craft](resume-craft/) — 分析简历与目标岗位 JD 的差距（gap）并改写简历——输出分级 gap 清单、匹配度评估和可直接使用的改写措辞，可选产出 PDF。当用户提到简历诊断、简历和岗位匹配吗、gap 分析、这个岗位能不能投、对着 JD 改简历、简历优化/改写、帮我写简历、求职材料准备时使用；用户只给一份简历或只给一个 JD 而想"看看问题/怎么改"时也要主动使用，即使用户没说出"gap"或"JD"这两个词。
- [demo-page-builder](demo-page-builder/) — 生成 demo、画页面、做界面、生成 HTML/原型/落地页/仪表盘等一切前端页面产出任务的入口 skill。触发词：生成demo、画个页面、做个页面、生成html、画界面、写个页面、demo页、原型页、复刻页面、还原原型、照这个做。规定组件库白名单（Ant Design / Ant Design Pro / Ant Design X）、先搜后用的选型流程、长耗时环节定时上报任务进度（防止用户误以为卡死）、每个改动一次 git 提交并推送（git 缺失时经用户同意后安装，push 已获长期授权），以及页面完成后的生效验证（WSL 走生产构建+静态服务、其他环境走 dev server 热更新；环境细则见 references/environment.md，环境判断、起服务与验证见 references/dev-server.md，首页空白自动跳转与左侧导航绑定见 references/routes.md，用户提供了 HTML/截图/原型要复刻时见 references/replicate.md，侧边栏等跨页面布局组件作为公共组件、样式不改且复用项目原有样式见 references/common-components.md，用户确认满意后打 git tag 并生成同名交接文档见 references/handover.md）。

### 求职与招聘

- [boss-zhipin-apply](boss-zhipin-apply/) — BOSS直聘自动投递管道：DrissionPage 接管 Chrome，搜索岗位（接口监听取数）、按口径筛选、建立沟通并用 Vue 内部通道发送定制招呼语。含草稿补救脚本。触发词：BOSS直聘、boss直聘、自动投递、打招呼、发招呼语、投岗位、草稿没发送。

### 诊断与调试

- [diagnose-liandao-stalled-run](diagnose-liandao-stalled-run/) — 诊断炼刀 AI 员工（python-app 原生 PySide6 窗口）桌面动作链「跑一半停住」的固定流程：把步骤条符号（✓/✗/⚠/…）映射到动作单元状态，再按 execution_graph 的轮次/时间预算与 close_unit 路由，判定是静默中止还是真挂起，并给出轮次/秒数预算修复建议。当用户在真实账号跑 desktop_outreach 等动作链后进度停住、剩余单元没开始、出现 ✗ 单元，或问「为什么卡到这里」「是不是死循环」「启动命令是不是换了」「a3/a4 怎么没跑」「为什么没有提示就结束了」时使用。只做诊断与建议，不自动改代码，不处理真实私信的撤回/重发。

### 研究与工具

- [agently-mail](agently-mail/) — 通过 agently-cli 命令行工具操作邮件：发送、回复、转发、搜索、读取、下载附件、管理收件箱。当用户需要进行任何邮件相关操作时使用此 skill。
- [android-apk-adb](android-apk-adb/) — Install and exercise a completed Android APK on an Android device connected over adb. Use after an APK build or when the user asks to install, launch, inspect, or smoke-test an app through adb.
- [deepwiki-api](deepwiki-api/) — This skill enables GitHub repository documentation exploration using DeepWiki API directly via curl. Use when researching repository structure, understanding library APIs, or asking questions about open-source projects. MCP server not required. Use when this capability is needed.
- [deploy-build-safety](deploy-build-safety/)
- [find-skills](find-skills/) — Helps users discover and install agent skills when they ask questions like "how do I do X", "find a skill for X", "is there a skill that can...", or express interest in extending capabilities. This skill should be used when the user is looking for functionality that might exist as an installable skill.
- [magpie-quota](magpie-quota/) — Check how much is left of the user's AI subscriptions, coding plans and API key balances through magpie (usemagpie.ai) — each usage window's percent used and when it resets, each key's balance, and which account answered last. Use when the user asks how much quota, usage, credit or allowance is left, before starting a long or expensive task, when a request fails with a rate limit or quota error, or to wait until a subscription has allowance again.
- [magpie-setup](magpie-setup/) — Set magpie (usemagpie.ai) up for what the user wants through its `magpie` command — add a vendor's API key or a subscription, point Claude Code, Codex, OpenCode or another agent at a model, build routing groups with fallbacks and rules (by time of day, length, image, folder or compaction), give other devices gateway keys with budgets, rename, price or turn off models, and give every agent the same MCP servers, instructions and web search. Use when the user asks to configure, set up or change magpie (配置 magpie / 设置 magpie), or describes a setup in their own words ("use DeepSeek in Claude Code", "cheaper model during peak hours", "fall back to my relay when Claude runs out").
- [mcp-core-best-practices](mcp-core-best-practices/) — >
- [multi-account-query](multi-account-query/) — >
- [python-best-practices](python-best-practices/) — Python 工程规范与代码质量基线（基线 Python 3.11+，含 3.12/3.14 特性标注）。当用户写、改、审查、初始化 Python 代码或项目时使用——新建包或项目、写 pyproject.toml 与依赖管理、配置 ruff/mypy/pre-commit/CI、写类型注解与 API、设计异常与日志、选数据容器、写 pytest 测试、排查慢或 flaky、处理 asyncio/并发/资源泄漏；也包括命令行工具与脚本：选 argparse/click/typer、设计参数与子命令、终端进度与彩色输出、退出码、打包成全局命令或二进制、测 CLI。即使用户没说"最佳实践"，只要涉及 Python 代码质量的实现、重构或 review，也应加载本 skill。
- [tyc-it](tyc-it/) — 天眼查商业查询入口（英文名 TYC It / tyc-it）。优先使用本地 `tyc` 命令查询天眼查企业数据，仅接入了远程 MCP 的环境走 MCP 调用契约。适用于企业主体核验、商业尽调、合作方/客户/供应商风险评估、股东实控与受益所有人、关联关系路径、司法诉讼、执行失信、行政处罚、经营真实性、招投标、资质许可、知识产权、董监高与人员背景、历史沿革、行业/园区/榜单发现、上市财务等商业及企业信用场景。
- [zhihu](zhihu/) — >-

## 说明

每个技能目录以 `SKILL.md` 作为入口，可能附带 `references/` 与 `scripts/` 子目录。
所有个人信息、内网地址与项目标识均已替换为占位符。
