# 关键 ID 与地址

## Jira
- 站点：`http://internal.example.invalid`（浏览器 Profile「作者」已登录，用户「作者」）
- 项目：`[编号已脱敏]`
- 父任务：`[编号已脱敏]-1790`【解说大模型】短剧AIGC预研
- 子任务与 issue ID（极易填错，务必核对）：

| 子任务 | issue ID | 标题 | 周期 |
|---|---|---|---|
| [编号已脱敏]-1715 | [编号已脱敏] | aigc 短剧生成 | 11-02~11-06 |
| [编号已脱敏]-1716 | [编号已脱敏] | 剧本到视频流水线与 H3 网关 | 11-09~11-13 |
| [编号已脱敏]-1717 | [编号已脱敏] | 拍摄脚本/H3 批量渲染与单集全自动 | 11-16~11-20 |
| [编号已脱敏]-1718 | [编号已脱敏] | 原生旁白、PromptPlan 与 h3-gateway、本地生图 | 11-23~11-26 |
| [编号已脱敏]-1719 | 861319 | 11.30-12.4 | 跨月 |
| [编号已脱敏]-1791~1794 | — | 12 月各周 | 12 月 |

## Confluence
- 任务汇总页：`http://internal.example.invalid/confluence/pages/viewpage.action?pageId=[编号已脱敏]`
- 月度总结页：`pageId=[编号已脱敏]`
- 月度总结参考页：`pageId=[编号已脱敏]`

## Git 提交人身份
- `zhiquanchi <[邮箱已脱敏]>` — duanjuchuhai 主身份
- `zhiquanchi <[邮箱已脱敏]>` — h3-gateway、骆驼祥子
- `zhiquanchi <[邮箱已脱敏]>` — h3-gateway（被 `zhiquanchi` 覆盖）
- `zhiquanchi <[邮箱已脱敏]>` — duanjuchuhai 少量
- `ZCode <[邮箱已脱敏]>` — RenderedClips_h3 等自动化提交，视口径计入

查身份命令：
```bash
git -C <repo> log --all --no-merges --since=... --until=... --format="%an <%ae>" | sort | uniq -c | sort -nr
```

## 工作日志口径
- 每个子任务最多 5d
- 每个工作日 1d（8h）
- 开始时间固定 10:00 上午
- 工作说明用「开发 xxx 模块/功能」口吻，内容来自 Git 提交
