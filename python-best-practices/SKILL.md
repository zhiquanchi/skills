---
name: python-best-practices
description: Python 工程规范与代码质量基线（基线 Python 3.11+，含 3.12/3.14 特性标注）。当用户写、改、审查、初始化 Python 代码或项目时使用——新建包或项目、写 pyproject.toml 与依赖管理、配置 ruff/mypy/pre-commit/CI、写类型注解与 API、设计异常与日志、选数据容器、写 pytest 测试、排查慢或 flaky、处理 asyncio/并发/资源泄漏；也包括命令行工具与脚本：选 argparse/click/typer、设计参数与子命令、终端进度与彩色输出、退出码、打包成全局命令或二进制、测 CLI。即使用户没说"最佳实践"，只要涉及 Python 代码质量的实现、重构或 review，也应加载本 skill。
---

# Python 工程规范

这条 skill 是一份**按需取用**的规范集，不是一份要通读的文章。先判断你现在要做的事，只读对应的那个 reference。

## 先定位：读哪个文件

| 你现在要做的事 | 读这个 |
|---|---|
| 新建项目/包、写 pyproject.toml、配依赖、配 lint / 类型检查 / pre-commit / CI、处理配置与 secrets | `references/project-setup.md` |
| 写或改函数、类型注解、异常设计、日志、选数据容器、用现代语法、命名与模块组织 | `references/code-style.md` |
| 写测试、改测试、加覆盖率门槛、解决测试慢 / flaky / 到处 mock | `references/testing.md` |
| 代码慢、内存涨、要上并发、处理 asyncio、超时与重试、容器部署、安全红线 | `references/performance.md` |
| 写命令行工具或脚本、选 CLI 框架、设计参数/子命令/退出码、终端输出与进度条、封装成全局命令或二进制、测 CLI | `references/cli.md` |

一次通常只需要读 **1 个**；跨领域改动（比如新建项目并写第一版测试）读 2 个就够。不要为了"完整"把四个全读进来。

## 硬规则

这十二条是跨领域、出错频率最高的地方。写任何 Python 代码时默认遵守，除非项目现有约定明确不同。

1. **可导入代码放 `src/<pkg>/`，测试放同级 `tests/`。** 因为 `sys.path` 首位是 CWD，flat layout 会让你 import 到工作区副本，打包漏文件这类问题直到发布才暴露。
2. **运行时依赖、开发依赖、用户 extras 分三处。** 开发依赖进 `[dependency-groups]`（PEP 735），不要塞 `optional-dependencies`——后者会发布到 PyPI，让用户装上 pytest 和 ruff。
3. **公共 API 全注解，用 `X | None` / `list[int]`。** `Optional[X]`、`List[X]` 是旧写法；注解是给调用方和类型检查器的契约，缺了就是隐式 `Any`。
4. **任何网络、DB、子进程调用都要显式 timeout。** 无超时的调用在依赖方抖动时变成永久挂起，这是生产事故里最常见的一类。
5. **协程里不调阻塞函数。** 一条同步 `requests.get` 或同步 ORM 查询就能卡死整个事件循环；同步库用 `asyncio.to_thread` 包一层。
6. **不用可变默认参数，值对象用 `@dataclass(frozen=True, slots=True)`。** 默认值只在定义时求值一次，`def f(x, acc=[])` 的列表会被所有调用共享。
7. **异常要保留因果链，不要吞。** `raise NewError(...) from e`；禁止裸 `except: pass`；`assert` 只做内部不变量，不能拿来校验参数（`-O` 会删掉它）。
8. **`logger = logging.getLogger(__name__)`，库内不碰 `basicConfig`。** 库代码配置根 logger 会污染宿主应用的日志；日志用 `logger.info("%s", v)` 惰性格式化，不用 f-string。
9. **mock 打在"被使用的地方"并带 spec。** patch 定义处会打空；裸 `MagicMock` 属性拼错仍能"通过"。时间、随机数、网络必须在测试内可控。
10. **不可信数据不用 `pickle` / `yaml.load`，`subprocess` 不用 `shell=True`。** 这是可远程执行的安全红线，不是风格问题。
11. **数据走 stdout，诊断走 stderr。** 进度条、日志、警告、错误、成功提示全部进 stderr，否则 `mytool list | jq` 立刻崩掉——这是 CLI 最常见的致命设计错误。
12. **非 TTY 时绝不交互，密钥绝不走 argv。** CI 里 `input()` 会把流水线挂住；`getpass` 在无 TTY 时会静默降级为回显读取。密码放进命令行参数还会留在 shell history 里，`ps aux` 就能看到。

## 版本底线：先看 `requires-python`

代码要跑在哪个版本，决定了能不能用哪些语法。**3.11 项目里写 PEP 695 会直接 SyntaxError**，这是评审时最容易漏的一类错误。

| 能力 | 最低版本 |
|---|---|
| `X \| None`、`list[int]`、`match`、`zip(strict=True)` | 3.10 |
| `except*` / `ExceptionGroup`、`asyncio.TaskGroup`、`asyncio.timeout`、`Self`、`tomllib` | 3.11 |
| `type X = ...` 别名、`class Box[T]` / `def f[T]()`、`@override`、`itertools.batched` | 3.12 |
| `TypeIs`、`ReadOnly`、`warnings.deprecated` | 3.13 |
| 注解默认惰性求值（PEP 649，可删掉 `from __future__ import annotations`）、`InterpreterPoolExecutor` | 3.14 |

不确定就用 3.11 兼容写法，可移植性最划算。

## 怎么交付

**写代码时**：先判断项目类型——要发布/被复用的库走 src layout 全套；一次性脚本和内部应用可以单文件、flat 布局，别硬上打包配置。

**做 review 时**：按「必须 / 推荐」分级，每条给出 `文件:行` + 具体改法，不要只罗列原则。真正的缺陷（并发、资源泄漏、吞异常、无超时、注入）优先于风格问题。

**改行为要单独声明。** 下面这些改法从"更规范"的角度是对的，但改变了运行时语义，用户必须知道：

| 改动 | 副作用 |
|---|---|
| 静默返回默认值 → 抛异常 | 原本能跑通的调用路径开始报错 |
| 串行 → 并发（`TaskGroup`） | 失败语义变成 `ExceptionGroup`，调用方要 `except*` |
| `print` → logger | 没人配 handler 时输出直接消失 |
| `requests` → `httpx` 之类换库 | 新增依赖，要走审计和镜像更新 |

小改动直接改并列出副作用；影响调用约定或需要动依赖的，先问。

**不要擅自扩工具链**：项目已有 ruff / mypy / pytest 就沿用它的配置和版本；新增工具或改 `select` 规则集会制造大量无关 diff，先问。

## 现成模板

`assets/` 下是可以直接复制进项目的文件，别自己从零拼：

- `assets/pyproject.toml` — src layout + 依赖分组 + ruff / mypy / pytest / coverage 配置
- `assets/pre-commit-config.yaml` — ruff-check + ruff-format，另带几个基础卫生检查（大文件、私钥、yaml/toml 语法、EOF、尾空格）
- `assets/ci.yml` — GitHub Actions：lint / 测试矩阵 / 跨平台 / 打包自检 / 最低依赖版本
- `assets/cli_script.py` — PEP 723 单文件脚本（内联依赖、`main() -> int`、非 TTY 降级）
- `assets/cli_app.py` — click 包骨架（全局选项 → `ctx.obj`、子命令、stdout/stderr 分流、退出码、`--dry-run`/`--yes`/`--json`）

复制后**必须**改的（改漏了会静默出错）：

- `name`（发行名，连字符）与 `my_package`（模块名，下划线）——出现在 `[project]`、`[project.scripts]`、`[tool.hatch.build.targets.wheel].packages`、`[tool.ruff.lint.isort].known-first-party`、`[tool.coverage.run].source` **五处**，不会自动联动
- `requires-python` 与 `[tool.ruff].target-version`（必须一致）
- `license`：模板是 `MIT`，内部/专有包改成 `LicenseRef-Proprietary` 并换 LICENSE 文本
- `--cov` 的包路径、CI 矩阵里的 Python 版本
- 用不到就整节删掉：`[project.scripts]`（没有 `cli.py` 时执行会 `ModuleNotFoundError`）、`[project.optional-dependencies].cli`（没真用 typer 就是给用户白装依赖）