# CLI 脚本与命令行工具

适用于：写命令行工具、单文件脚本、给已有代码加 CLI 入口、设计参数与输出、打包分发、测 CLI。

通用代码质量（类型注解、异常、日志、测试布局）仍看 `code-style.md` / `testing.md`；本文件只讲 CLI 特有的部分。

**按小节跳读，不要通读**：改现有 CLI / 加个参数 / 修输出错乱 → §5–§11；从零选框架 → §1–§2；只是写个一次性脚本 → §1、§3、§11。

## 1. 先决策：脚本还是包

| 形态 | 什么时候用 | 怎么做 |
|---|---|---|
| **单文件脚本（PEP 723）** | 自己或少数人跑、不需要发版、逻辑 < 800 行 | 文件头内联依赖，`uv run tool.py` |
| **全局命令（tool 安装）** | 团队共享、要从任意目录调用 | `uv tool install` / `pipx install` |
| **正式包（wheel）** | 要发 PyPI/私有源、要被 `import`、要版本管理 | `[project.scripts]` + `uv build` |
| **免 Python 环境** | 目标机不能装 Python | PyInstaller onedir / Nuitka |

升级判据（任一成立就该从脚本升到包）：超过 ~800 行、出现第二个入口命令、需要被 `import` 做测试、需要发版给外部、**需要 `console entry point`（也就是「让同事装成一条命令」）**。

**「想让同事装成命令」是常见但容易选错的需求**，三条路只有一条真能装成命令：

- 单文件脚本 + shebang：只能 `uv run tool.py`，或把文件丢进 `PATH`。**纯脚本没有 `console_scripts`，`uv tool install` 装不了**
- 最小包 + `[project.scripts]`（推荐）：`uv tool install .` 一条命令装成全局命令，代价是多两个空壳文件（`__init__.py`、`__main__.py`）
- 正式发布包：要版本管理、对外发版时再补 `uv build` + CI

所以「要装成命令」这个需求下，包结构不是可选项，而是唯一干净的做法。

## 2. 框架选型

| 框架 | 版本 / 依赖 | 维护状态 | 适用 | 别用的情况 |
|---|---|---|---|---|
| **argparse**（stdlib） | 随解释器，0 依赖 | 稳定演进 | 单文件脚本、容器/嵌入式、冷启动敏感、只给 CI 用 | 需要 shell 补全（得外挂 argcomplete/shtab）、需要富文本 help、参数组合逻辑复杂 |
| **click** | 8.5.1，**0 运行时依赖** | 活跃、API 稳定 | 中大型 CLI、要精确控制 help 排版、要生态扩展 | 追求"注解即 CLI"、参数极多时代码量偏大 |
| **typer** | 0.29.1（**仍 <1.0**），依赖 pydantic + rich + shellingham，click 已 vendored | 极活跃但频繁 breaking | 内部工具、参数多的 CRUD 型 CLI、要最少代码 | 需要长期稳定 API 的公开库/企业发行版 |
| **cyclopts** | 5.5.1，4 依赖，需 ≥3.11 | 活跃但**两年 5 个大版本** | 想要最强类型支持（pydantic/attrs/dataclass/Union）、要懒加载 | 需要"三年不动"的基础设施 |
| ~~cleo~~ | 2.1.0（2023-10），2.2.x 被 yank | 事实停更 | — | 任何新项目（下载量全是 Poetry 传递依赖） |
| ~~python-fire~~ | 0.7.1（2025-08），永远 0.x | 稀疏维护 | 临时把对象暴露成 CLI 玩一下 | 需要参数校验、可测退出码 |
| ~~docopt~~ | 0.6.2（**2014**） | 已死 | — | 一律别选，用 cyclopts 替代 |

**判据**：零依赖/嵌入 → `argparse`；要稳要生态 → `click`；要少写代码且能追版本 → `typer`；要最强类型 + 懒加载且能追 major → `cyclopts`。

三者等价实现（同一功能）代码量差距不大，真正的差别在依赖树和 API 稳定性——**别只看行数选框架**：

```python
# argparse：15 行，零依赖
p = argparse.ArgumentParser(prog="greet")
p.add_argument("name")
p.add_argument("--shout", action=argparse.BooleanOptionalAction)   # 自动生成 --shout/--no-shout

# click：11 行，零依赖
@click.command()
@click.argument("name")
@click.option("--shout/--no-shout", default=False)
def greet(name, shout): ...

# typer：10 行，但拖 pydantic-core + rich + shellingham
@app.command()
def greet(name: str, shout: bool = typer.Option(False, "--shout/--no-shout")): ...
```

## 3. 单文件脚本（PEP 723）

```python
#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["httpx>=0.27"]
# ///
"""一句话说明这个脚本干什么。"""

import sys


def main(argv: list[str] | None = None) -> int:
    ...
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- `# /// script` 块必须在**文件顶部**；`dependencies` 即使为空也要写
- `uv run tool.py` 会自动建隔离环境装依赖，环境缓存后二次运行约几十毫秒
- 有 inline metadata 时**忽略当前项目的依赖**，不需要 `--no-project`
- `uv add --script tool.py 'httpx>=0.27'` 追加依赖；`uv lock --script tool.py` 生成 `tool.py.lock` 用于可复现
- shebang 里带参数必须用 `#!/usr/bin/env -S uv run --script`：POSIX 只给解释器传一个参数字符串，只有 GNU env 的 `-S` 会分割
- **带 shebang 的文件要 `chmod +x`**，否则 `./tool.py` 跑不起来（ruff 的 `EXE001` 就是提醒这个）
- **限制**：不能发布到 PyPI；**相对导入必然失败**（脚本以 `__main__` 顶层模块运行，没有包上下文）
- **类型检查看不到内联依赖**：mypy/pyright 不知道 `# /// script` 里的 `dependencies`，会把 `import httpx` 报成 import-not-found。要么 `uv run --with <pkg> mypy tool.py`，要么接受单文件脚本不做类型检查（通常够用）

完整可运行模板见 `assets/cli_script.py`：内联依赖、`main() -> int`、`--json` 与表格双输出、非 TTY 降级、sysexits 退出码。

## 4. 命令组织

单文件里用一层 group 嵌套就够。拆包的时机：根命令超 ~200 行、出现第二组子命令、子命令需要独立测试/独立依赖、`--help` 已看不出层次。

```
src/mycli/
├── __main__.py       # from .cli import cli; cli()   让 python -m mycli 可用
├── cli.py            # 根组：全局选项 → ctx.obj → 子命令
├── config.py         # Settings：合并 CLI > env > 文件 > 默认
└── commands/
    ├── users.py  db.py  status.py     # 每个文件一个 click.Group
```

共享配置用 `ctx.obj` 注入，不要用模块级全局：

```python
@click.group(cls=LazyGroup, lazy={"users": "mycli.commands.users:users"})
@click.option("--config", type=click.Path(exists=True, path_type=Path))
@click.option("-v", "--verbose", count=True)
@click.version_option(package_name="my-cli")     # 只占 --version，把 -v 留给 verbose
@click.pass_context
def cli(ctx, config, verbose):
    ctx.obj = Settings.load(config, verbose)     # 子命令通过 @click.pass_obj 拿
```

`LazyGroup`（见 `assets/cli_app.py` 的思路）让 `--help` 和冷启动不必 import 所有子模块。typer 没有内建懒加载，只能在 callback 里延迟 import。

## 5. 输出契约

**判据一句话：「这行字会不会进入下一个程序？」会 → stdout，不会 → stderr。**

| 内容 | 流 |
|---|---|
| 查询结果、报告正文、`--json` 的结构化数据 | stdout |
| 进度条、日志、警告、错误信息 | stderr |
| 交互提示、确认、密码提示 | stderr 或 `/dev/tty` |
| 成功后的简短确认（`✓ 已写入 12 条`） | stderr（否则污染 `cmd --json > out.json`） |
| `--help` / `--version` | stdout（用户主动索取，常被 `\| grep`），退出码 0 |

库选型：

| 需求 | 选择 | 说明 |
|---|---|---|
| 几行简单对齐输出 | `print` + f-string | 别为一行表格引入 rich |
| 纯文本表格 | `tabulate`（0.10.0，0 依赖） | 比 rich.table 快约 6 倍；CJK 列宽处理需 `widechars` |
| 人要看的富终端输出 | `rich`（15.0.0，2 依赖） | 表格、Panel、语法高亮；1000×3 表格约 54ms |
| 进度条 | `tqdm(..., disable=None)` | `disable=None` 在非 TTY/CI 下**自动零输出** |
| 简单是/否确认 | `input()` + 非 TTY 降级 | 复杂选择再用 `questionary`（未选 InquirerPy：2022 起停更） |
| 全屏 TUI | `textual`，且入口先判 `isatty` | 依赖重（6 个直接/约 22 个传递），CI 里**会卡死** |

**文件输出类工具的约定**：默认写 stdout（便于管道），用 `-o/--output FILE` 才落盘；目标文件已存在时**默认拒绝**并提示 `--force`，不要静默覆盖；落盘用原子写（写同目录临时文件再 `os.replace`），避免中断留下半截文件。文本显式 `encoding="utf-8"`；CSV 还要 `newline=""` 并显式 `lineterminator="\n"`（BOM 兼容用 `utf-8-sig`）。

可访问性清单（管道友好）：

- 非 TTY 时**同时**关颜色、关动画、关交互——不是只关颜色
- 遵守 `NO_COLOR`（**非空**即生效，只关颜色、保留粗体/下划线）与 `TERM=dumb`
- 提供显式开关且优先于环境变量：`--color=always|never|auto`、`--no-color`
- 宽度用 `shutil.get_terminal_size()`（先读 `COLUMNS`，回落 80），不要硬编码
- 非 ASCII 图标（`✓/✗`）提供 ASCII 回退；中文列宽用 `rich.cells.cell_len()` 或库，不要 `ljust`
- Windows 编码问题设 `PYTHONUTF8=1`，或 `sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")`

## 6. 参数与交互约定

| 约定 | 做法 |
|---|---|
| `--dry-run` / `-n` | 只打印将要做的变更，不执行，退出 0 |
| `-f/--force` | 跳过破坏性操作的确认，给脚本用 |
| `-y/--yes` | 非交互模式确认（CI 必用） |
| `-v/--verbose` | `count=True`，可叠加 `-vv`；**不要和版本号抢 `-v`** |
| `-q/--quiet` | 只留错误 |
| `--json` | stdout 只有 JSON，一条杂质都不能有。**只在主输出是人类可读文本时才加**——主输出本来就是 CSV/SQL/XML 时再加 `--json` 会和它抢 stdout |
| 布尔开关 | 默认值可能来自配置文件、需要被调用方反向覆盖时，提供 `--flag/--no-flag`；纯状态开关（`--dry-run`、`--force`）单向就够，`--no-force` 只是噪音 |
| 两者都要 | `--` | 选项解析终止符，之后全当操作数（传 `-foo.txt` 这类路径必用） |
| 配置优先级 | flag > 环境变量 > 项目配置 > 用户配置 > 默认值 |
| 配置文件位置 | 用 XDG 规范 + `platformdirs`，不要把点文件塞 `$HOME` |
| 密钥 | **绝不**走命令行参数或环境变量（argv 进 shell history，`ps aux` 可见）；用 `getpass` 或 `--token-file` |

交互的两个硬约束：
- 只在 `sys.stdin.isatty()` 时交互；否则走默认值 + 一条 stderr 警告，或报错退出
- `getpass` 在没有 TTY 时**不会报错**，会发 `GetPassWarning` 后从 stdin 回显读取——等于把密码写进 CI 日志。所以必须自己先判 `isatty`

**框架的 prompt 默认走 stdout，要显式改。** click 的 `confirm()` / `prompt()` 参数是 `err=False`，提示文本会混进机器可读输出——`mytool --json 2>/dev/null` 之后 stdout 里仍然有 `overwrite? [y/N]:`。必须传 `err=True`。

非 TTY 到底该降级还是报错，判据是**操作可不可逆**：

```python
def destructive_confirm(question: str, *, assume_yes: bool) -> None:
    """删除/覆盖/发布：非 TTY 必须显式 --yes，否则失败退出。"""
    if assume_yes:
        return
    if not sys.stdin.isatty():
        sys.exit(f"{PROG}: refusing to {question} without a TTY; pass --yes")
    if not click.confirm(question, default=False, err=True):
        sys.exit(1)          # 用户取消：非 0，但不是用法错误


def safe_choice(question: str, *, default: bool) -> bool:
    """幂等或可安全默认的选择：非 TTY 走默认值 + stderr 提示。"""
    if not sys.stdin.isatty():
        click.echo(f"{question} [non-interactive, assuming {default}]", err=True)
        return default
    return click.confirm(question, default=default, err=True)
```

## 7. 退出码

| 码 | 含义 | 说明 |
|---|---|---|
| 0 | 成功 | 含 `--help`、`--version`、`--dry-run` |
| 1 | 一般失败 | 运行时错误、业务失败 |
| 2 | 用法错误 | 参数非法/缺失/未知选项。argparse、click、clap 一致 |
| 64/65/66/70/73/74/78 | sysexits 细分 | 只在真需要机器区分失败类别时用 |
| 75 | 临时失败可重试 | 让调度器重试而不是告警 |
| 130 | 被 SIGINT 中断 | `128 + 2`。捕获 `KeyboardInterrupt` 后应 `exit(130)` |
| 141 | SIGPIPE | `tool \| head` 场景，不要打错误日志 |

不要发明非标准码语义（比如 42 表示"认证过期"）——上层脚本无法预期，且 `sys.exit` 文档只说部分系统保证 0–127。

注意点击默认值：click 的 `Abort` 是 **1** 而不是 130，需要时显式改。

## 8. `--help` 与错误消息

合格 help 要能被**扫读**，5 秒内抄走一条可运行命令。顺序：一行摘要 → Usage → **Examples（尽量放在选项之前）** → 最常用选项优先（不是字母序）→ 每项带默认值/可选值 → 配置文件位置 → 需要的退出码说明。

> 框架限制：click 和 argparse 的 `epilog` 都**固定排在选项之后**。argparse 想放前面，得用 `RawDescriptionHelpFormatter` 把示例写进 `description`（它会排在 Usage 之后、选项之前）；typer/cyclopts 直接写在 docstring 里即可。达不到时不要为排版去自定义 `format_help`——有 Examples 区块本身比位置更重要。

```
Usage:
  mytool deploy <build-id> --env <name> [OPTIONS]

Examples:
  # 预览将发生的变更
  mytool deploy 1a2b3c --env production --dry-run

  # CI 里非交互部署
  mytool deploy 1a2b3c --env production --yes

Options:
  -e, --env <name>   Target environment: staging | production  [required]
  -n, --dry-run      Print planned changes and exit 0 without deploying
  -f, --force        Skip the confirm prompt (for scripts)
      --json         Emit machine-readable result on stdout
  -q, --quiet        Suppress progress output
  -v, --verbose      Repeat for more detail (-vv, -vvv)
```

错误消息三要素：**发生了什么 / 为什么 / 怎么修**。格式 `program: message`，小写开头、不加句号（GNU 约定）。

```
❌ error: invalid input

✅ mytool deploy: invalid value "prod" for --env
     expected one of: staging, production
     hint: did you mean --env production?

✅ mytool: config file not found: ./confg.toml
     looked in: ./confg.toml, ~/.config/mytool/config.toml
     hint: create one with `mytool init`
```

**不要把 Python traceback 摔给用户。** 未预期异常只打一行摘要 + 可粘贴的错误 ID，并提示 `--debug` 看完整 traceback：

```
mytool: internal error while resolving region (KeyError: 'region')
  This is a bug. Re-run with --debug for a full traceback.
  Report: https://github.com/acme/mytool/issues  (include ID: 7f3a91)
```

## 9. 入口点与版本

```python
# src/mycli/cli.py
def main(argv: list[str] | None = None) -> int:
    """返回退出码；返回 None 视为 0。"""
    ...

# src/mycli/__main__.py —— 让 python -m mycli 可用
import sys
from mycli.cli import main

if __name__ == "__main__":
    sys.exit(main())
```

```toml
[project.scripts]
mycli = "my-cli.cli:main"        # 安装器生成 console 包装器，等价 sys.exit(main())

[project.gui-scripts]
mycli-gui = "mycli.gui:main"     # Windows 下是 GUI 子系统 exe，拿不到 stdout/stderr
```

`main()` 里**不要自己 `sys.exit()`**，返回值交给外层统一处理，这样才好测。版本号用 `importlib.metadata.version("发行名")` 读，不要在 `__init__.py` 手写 `__version__`（两处漂移是经典 bug），并 catch `PackageNotFoundError` 让脚本模式下也能跑。

**但返回值只在你自己调用的 `main()` 里有效。** 框架的回调返回值会被丢弃：

| 写法 | 退出码怎么来 |
|---|---|
| 自己写的 `def main() -> int` + `sys.exit(main())` | 返回值即退出码 |
| click 命令回调 `def sync(...) -> int` | **standalone 模式丢弃返回值**，`return 1` 静默变成 0；必须 `ctx.exit(1)` 或 `raise SystemExit(1)` |
| click `raise click.ClickException(msg)` | 1，且消息自动进 stderr |
| click 用法错误（`UsageError`/参数类型错） | 2，自动 |
| typer 命令回调 | `raise typer.Exit(code)` |
| 任何回调 `sys.exit(code)` | 有效但不好测；能用 `ctx.exit` / `typer.Exit` 就别用 |

Windows/macOS 大小写不敏感，`MyCli` 与 `mycli` 会互相覆盖，同一发行版内入口名必须唯一。

## 10. 分发与安装

| 场景 | 命令 | 限制 |
|---|---|---|
| 自己跑脚本 | `uv run tool.py` | 需要 uv，除非写好 shebang |
| 一次性执行 | `uvx ruff check` | 缓存旧版本，用 `uvx tool@latest` |
| 装成全局命令 | `uv tool install .` / `pipx install .` | 代码改动**不生效**，要 `--reinstall`（调试期用 `-e`） |
| 从 git 装 | `uv tool install git+https://github.com/me/tool` | 模块不可被 import |
| 指定 Python | `uv tool install --python 3.12 ruff` | 绑死该解释器 |
| 内网单文件 | `shiv -c mycli -o mycli .` / `pex` | 目标机仍需 Python |
| 纯 stdlib 极简 | `python -m zipapp src -m "app:main" -p "/usr/bin/env python3" -o app.pyz` | **C 扩展不能从 zip 加载** |
| 目标机没 Python | `pyinstaller --onedir --add-data "data:data" app.py` | 按平台/架构构建；杀软误报 |

判据：**能要求用户装 uv，就别打包二进制。** 打包的充分理由只有「目标机不允许装 Python / 网络受限」，或「需要隐藏源码」——后者 PyInstaller 也挡不住逆向。

PyInstaller 现状：6.22.3，`requires-python <3.16`（新版本 Python 可能直接装不上）；onefile 每次启动解压到 `_MEIxxxxxx`，慢 2–5 秒且更易被杀软拦，**优先 onedir + 代码签名**。pyoxidizer 自 2022 年起停止演进，别选。

## 11. 测 CLI

```python
from click.testing import CliRunner
from mycli.cli import cli


def test_list_ok():
    r = CliRunner().invoke(cli, ["-v", "users", "list", "--limit", "5"])
    assert r.exit_code == 0, r.output
    assert "alice" in r.stdout          # 数据在 stdout


def test_bad_usage_goes_to_stderr():
    r = CliRunner(capture="fd").invoke(cli, ["users", "list", "--limit", "x"])
    assert r.exit_code == 2
    assert "Invalid value" in r.stderr  # 诊断在 stderr


def test_prompt_input():
    r = CliRunner().invoke(cli, ["db", "init"], input="yes\n")
    assert "confirmed" in r.stdout
```

- 默认 `capture="sys"` 只替换 `sys.stdout`，子进程和 C 扩展的输出抓不到；需要时用 `capture="fd"`（Windows 不支持）
- typer 用 `typer.testing.CliRunner`，`invoke(app, [...])` 同一套 API；cyclopts 和 argparse 没有 CliRunner：`with pytest.raises(SystemExit) as e: main(["..."])` 断言 `e.value.code`，输出用 `capsys.readouterr()` 分别取 `out` / `err`
- 断言**退出码 + stdout + stderr 三件事**，只断言 stdout 会漏掉"错误信息跑错流"这类 bug
- `runner.isolated_filesystem()` 已废弃（依赖 `os.chdir`），改用 `tmp_path` + 绝对路径
- 调外部命令（git/docker）用 `pytest-subprocess` 注册期望，别真跑
- help 文本值得做快照测试（根 help + 每个子命令一条），但要固定宽度，否则本地与 CI 的 diff 不稳定

## 12. 坑清单

| 现象 | 原因 | 解法 |
|---|---|---|
| `--file -foo.txt` 报 no such option | `-foo` 被当成短选项簇 | 用 `--` 分隔：`--file -- -foo.txt` |
| `--fo` 被当成 `--foo` | argparse `allow_abbrev` 默认 True | `ArgumentParser(allow_abbrev=False)` |
| `-v` 打出的是版本号 | `--version` 绑了 `-v` | version 只留 `--version`，`-v` 给 `count=True` |
| 补全怎么都不生效 | 补全靠可执行文件名派生 `_MYCLI_COMPLETE` | 必须有 `[project.scripts]` 入口并安装，`python x.py` 不触发 |
| CliRunner 抓不到日志/子进程输出 | 默认只替换 `sys.stdout` | `CliRunner(capture="fd")` |
| `uv tool install` 改了代码不生效 | 装的是构建副本 | `--reinstall`，调试期 `-e` |
| 同一个命令两个版本打架 | pipx 与 uv tool 都装了同名命令 | `uv tool list` + `pipx list` 排查，只留一个 |
| `uvx` 一直是老版本 | 缓存了上次解析结果 | `uvx tool@latest` 或 `uv cache clean <pkg>` |
| 打包后 `Path(__file__).parent` 找不到资源 | onefile 解压到临时目录 | `--onedir`，或 `--add-data` + `sys._MEIPASS` |
| rich 打印 JSON 后 `json.loads` 失败 | Console 默认软折行会插入换行 | 结构化数据用 `print`/`sys.stdout.write`，永不经过 rich |
| 日志和进度条顺序错乱 | `print` 与 `Console.print` 缓冲/刷新时机不同 | 一个程序只用一个出口：进度期间日志走 `progress.console.log()` |
| `--json 2>/dev/null` 后 stdout 里还有 `overwrite? [y/N]` | click 的 `confirm()`/`prompt()` 默认 `err=False`，提示写 stdout | 所有确认/输入都传 `err=True` |
| 回调里 `return 1` 但退出码是 0 | click standalone 模式丢弃回调返回值 | `ctx.exit(1)` 或 `raise SystemExit(1)` |
| `./tool.py: permission denied` | 加了 shebang 没加执行位 | `chmod +x tool.py` |
| CI 里 TUI 不退出也不报错 | textual 不做 TTY 检测，`run()` 阻塞 | 入口先 `if not sys.stdin.isatty(): sys.exit(...)` |

## 13. 争议点

- **sysexits 该不该用**：支持者认为能让脚本精确分支；OpenBSD 自己的 man page 写着 "Do not use them"。实践里 99% 的工具只用 0/1/2。
- **2 是不是用法错误**：Python/Rust/Click 三方文档都定 2，但 git 的用法错误退 1。跨工具统一仍是愿望。
- **`--json` vs `--format json`**：clig.dev 只认 `--json`；kubectl/docker 走 `-o`。多格式工具倾向 `--format`，单一 JSON 工具倾向 `--json`。
- **`-v` 是 verbose 还是 version**：clig.dev 明确警告歧义并建议 `-V` 表版本；但大量既有工具仍用 `-v` 表版本。
- **默认彩色**：现代共识是默认彩色 + 自动关闭；保守派主张默认无色 + `--color=auto`。
- **是否该提供交互 prompt**：一派主张"能 prompt 就 prompt"，一派主张"可脚本化优先、prompt 必须能被 flag 绕过"。共识底线是：非 TTY 时绝不能卡在 prompt 上。