# 项目结构与工具链

适用于：新建 Python 项目或包、整理已有仓库、配依赖管理、配 lint / 类型检查 / 提交钩子 / CI。

## 1. 目录布局

库和要被复用的代码用 **src layout**，测试与 `src/` 平级：

```
my-package/
├── pyproject.toml            # 唯一配置源：元数据 + 依赖 + ruff/mypy/pytest/coverage
├── uv.lock                   # 入库；CI 用 uv sync --locked
├── .python-version           # 与 requires-python 下限一致
├── README.md                 # 被 [project].readme 引用，随元数据发布
├── LICENSE                   # 被 license-files 匹配
├── .pre-commit-config.yaml
├── src/
│   └── my_package/
│       ├── __init__.py       # 公共 API：__all__ + 重导出，不放业务逻辑
│       ├── cli.py            # def main() -> int，被 [project.scripts] 引用
│       ├── __main__.py       # 薄壳，支持 python -m my_package
│       ├── config.py         # 配置读取（pydantic-settings 或 env 解析）
│       └── core.py
├── tests/                    # 不进包，不随 wheel 发布
│   ├── conftest.py
│   └── test_core.py
└── .github/workflows/
    ├── ci.yml
    └── release.yml
```

为什么 src layout：Python 把当前工作目录放在 `sys.path` 首位，flat layout 下 `python -m my_package` 导入的是工作区目录而不是安装产物，于是"wheel 里漏了文件""namespace 冲突"这类打包错误完全测不出来，直到用户装上才炸。

什么时候可以不 src：一次性脚本、内部应用、notebook 分析。判断标准是「这段代码会不会被别的项目 import 或发布」。

命名约定：发行名用连字符，模块名用下划线，二者分离——`my-package` → `src/my_package/`。混用会导致安装后 import 失败。

`__init__.py` 的职责是声明公共 API，不是收口业务逻辑：

```python
from .core import Client, connect

__all__ = ["Client", "connect"]
```

包很大、导入很贵时，用 PEP 562 的模块级 `__getattr__` 做懒加载（pydantic 用 `_dynamic_imports` 就是这么做的）。不要用 `from .everything import *`——命名污染、循环导入、冷启动变慢全来了。

## 2. pyproject.toml

PEP 517/621 是事实标准。`setup.py` 只留给需要程序化构建的场景（C 扩展、复杂元数据），`setup.cfg` 不要再用于元数据。

可直接复制的完整版本在 `assets/pyproject.toml`。要点：

**`requires-python` 必须写。** `classifiers` 只影响 PyPI 页面展示，真正限制安装的是 `requires-python`。

**三类依赖严格分开：**

| 放哪 | 用途 | 会发布到 PyPI |
|---|---|---|
| `[project].dependencies` | 运行时必需 | 是 |
| `[project.optional-dependencies]` | 面向用户的功能 extras（`my-pkg[cli]`） | 是 |
| `[dependency-groups]`（PEP 735） | 开发依赖：pytest、ruff、mypy | 否 |

把 pytest/ruff 放进 extras 会让用户 `pip install my-pkg[dev]` 时拉一堆无关包，也会进依赖解析。用 dependency-groups，并可以用 `{ include-group = "lint" }` 组合。

**构建后端选型：**

| 场景 | 选择 |
|---|---|
| 纯 Python，想要零配置和最快构建 | `uv_build`（uv 默认，需 pin 版本，仅支持纯 Python） |
| 纯 Python，需要构建钩子或更成熟生态 | `hatchling` |
| C 扩展 / 遗留项目 | `setuptools` |
| Rust 扩展 | `maturin` |

真实仓库里没有唯一答案：pydantic、httpx 用 hatchling，fastapi 用 pdm-backend，polars 用 setuptools。选一个能跑通的，别在选型上花时间。

**CLI 入口：**

```toml
[project.scripts]
my-cli = "my_package.cli:main"
```

`main() -> int` 返回退出码，入口里 `raise SystemExit(main())`；`__main__.py` 只做 `from .cli import main; raise SystemExit(main())` 这么一层薄壳。

## 3. 依赖与虚拟环境：uv

现代工作流一条命令一个动作，不需要手动 `python -m venv` + `source activate`：

```bash
uv init --package my-package   # 生成 src layout + pyproject + .python-version
uv add httpx 'pydantic>=2'     # 加运行时依赖并更新 lock
uv add --dev pytest ruff mypy  # 加开发依赖（进 dependency-groups）
uv sync                        # 按 lock 装环境
uv run pytest -q               # 在项目环境里跑，不用 activate
uv lock --upgrade-package httpx  # 只升一个包
uv tool install ruff           # 全局 CLI，替代 pipx
```

`uv.lock` 要入库——uv 官方明确建议，CI 用 `uv sync --locked` 保证可复现。同时可以单独跑一个 job 测"最低允许版本"（`uv sync --resolution lowest-direct`），防止 lock 掩盖下游装到旧版本的兼容问题。

多包仓库用 uv workspaces：单个 `uv.lock`、members 自动 editable 安装。不要用 `sys.path` hack 或复制粘贴共享代码。

## 4. 格式化与静态检查：ruff

一个二进制替掉 black + isort + flake8 + pyupgrade + 一批 flake8 插件。

```toml
[tool.ruff]
line-length = 100
target-version = "py311"      # 必须与 requires-python 对齐
src = ["src", "tests"]        # 让 isort 正确识别 first-party

[tool.ruff.lint]
select = ["E", "W", "F", "I", "UP", "B", "SIM", "C4", "PT", "RUF", "TID", "PERF"]
ignore = ["E501", "RUF001", "RUF002", "RUF003"]   # 后三条见下方说明

[tool.ruff.lint.per-file-ignores]
"__init__.py" = ["F401"]      # 允许纯重导出
"tests/**/*.py" = ["TID252"]  # 测试可用相对导入

[tool.ruff.lint.isort]
known-first-party = ["my_package"]

[tool.ruff.format]
docstring-code-format = true
```

四个容易踩的坑：

- **`target-version` 必须和 `requires-python` 一致。** 否则 `UP` 规则会把你手上 3.11 的代码改写成 3.12 语法，本地跑得通，用户装上 SyntaxError。
- **中文注释要关 `RUF001/002/003`。** `RUF` 组会把全角标点（`，：（）`）报成 "ambiguous unicode character"，一个中文项目轻松刷出几十条告警，而且都是没法"改对"的（改成半角反而难读）。中文代码库直接加进 `ignore`；纯英文库可以留着，它们确实有用。
- **给 ruff 设上限**，不要写无上限的 `ruff>=0.17`：默认规则集逐年扩张，某天 `uv sync` 一升就冒出几百条告警。写 `ruff>=0.17,<0.18`，把大版本升级当成一次有意识的动作。pre-commit 里的 `rev` 本身就要精确 pin。
- **没有项目配置时不要拿默认规则集下结论。** 目录里还没有 `pyproject.toml` 时跑 `uvx ruff check` 用的是 ruff 默认集（比上面的 `select` 更宽、含 `ALL` 之外的一批规则），和模板配置出来的结果不能互相比较，更不要因此改代码。

不要用 `select = ["ALL"]`：会把 pylint、tryceratops 之类的规则全打开，噪音远大于收益。

## 5. 类型检查

mypy 或 pyright 二选一作为门禁，别两个都卡（成本翻倍）：

- **mypy**：参考实现，`strict` 语义和插件生态最成熟。httpx、fastapi、polars 用它。
- **pyright**：更快、类型收窄更强、和 VS Code/Pylance 行为一致。pydantic 用它。

```toml
[tool.mypy]
python_version = "3.11"
strict = true
warn_unreachable = true

[[tool.mypy.overrides]]
module = ["some_untyped_lib.*"]
ignore_missing_imports = true
```

`strict = true` 起步。没有门禁的类型注解会在几个月内退化成噪音——反正没人检查，写 `Any` 更省事。

## 6. 提交钩子

```yaml
repos:
  - repo: https://github.com/astral-sh/ruff-pre-commit
    rev: v0.17.5
    hooks:
      - id: ruff-check
        args: [--fix]
      - id: ruff-format
```

只跑最快的检查（格式 + lint 自动修）。类型检查和测试留给 CI——钩子超过 2 秒，大家就开始 `--no-verify`。用 `pre-commit autoupdate` 定期升 rev。

## 7. CI

矩阵策略：**最低支持版本 + 最新稳定版必测**，中间版本抽测；Linux 跑全矩阵，macOS/Windows 只跑最新版（省 CI 时间，跨平台问题通常与版本无关）。

顺序上让便宜的先失败：lint → 类型检查 → 测试。完整配置见 `assets/ci.yml`（含 lint / test / test-other-os / build / lowest 五个 job）。

**"最新稳定版"要挑 uv 真的能提供的版本。** 刚发布的版本在 python-build-standalone 上常常还只有 beta，矩阵里写进去会让 setup-uv 去拉 beta 构建，CI 首跑就红。升级前先本地 `uv python list | grep 3.1x` 看一眼。

另外建议加一个 `build` job 做打包自检：`uv build` 后断言 wheel 里确实有包目录、且没有 `tests/`。这一条能挡住 src layout 最常见的"漏文件"事故，成本只要几秒。

## 8. 配置与 secrets

用 pydantic-settings 或显式的 env 解析，不要在代码各处散落 `os.getenv`：

```python
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="APP_", env_file=".env")

    db_url: str            # 无默认值 = 缺失时启动即失败
    timeout_s: float = 5.0
```

关键点是**必填项不给默认值**。`os.getenv("DB_URL", "sqlite://")` 会把配置缺失变成生产环境里一个含糊的运行时错误。

secrets 红线：
- `.env` 不进 git（`.gitignore` 里加），仓库只提交 `.env.example`
- secret 不写进默认值、不写进镜像层、不 `print` 到日志
- 生产用挂载文件或 secret manager，环境变量次之（会漏进子进程和崩溃报告）

## 9. 发布：公共 PyPI 与私有源

公共 PyPI 用 Trusted Publishing（OIDC），不要放长期 API token。私有源（公司 Nexus / Artifactory / devpi / GitLab）走 `[[tool.uv.index]]`：

```toml
# 情况一：只把它当发布目标（依赖仍走 PyPI）→ 必须 explicit = true，
# 否则这个源也会参与依赖解析，可能装到同名但内容不同的包。
[[tool.uv.index]]
name = "internal"
url = "https://pypi.example.com/simple"
publish-url = "https://pypi.example.com/legacy/"
explicit = true

# 情况二：公司源代理上游、所有依赖都从它解析 → 用 default = true 替代 explicit
# [[tool.uv.index]]
# name = "internal"
# url = "https://pypi.example.com/simple/"
# default = true
# 凭据不要写在这里，用 uv 的 credential store 或环境变量：
#   uv publish --index internal --token "$UV_PUBLISH_TOKEN"
```

```bash
uv build                  # 产出 dist/ 下的 wheel + sdist
uv publish --index internal   # 读 publish-url 和 token
```

配套的 release workflow 通常三步：`uv build` → 装到干净 venv 里 smoke test（`pip install dist/*.whl` 后跑一个真实入口）→ 发布。**别在 CI 里既 build 又不清洗地直接 publish**，一个打歪的 wheel 会自动进私有源。

私有源依赖解析要注意：如果公司源会代理上游，把它设成 `default = true` 并加 `explicit = false`；如果只想让特定包走内网（比如内部 SDK），就在该依赖上标 `[tool.uv.sources]`，不要全局改源。

## 10. 反模式

1. **flat layout 里测打包** → 只测到工作区副本，发布才炸
2. **开发依赖放 `optional-dependencies`** → 用户依赖树被 pytest/ruff 污染
3. **`setup.py` 与 `pyproject.toml` 双份元数据** → 版本和依赖两处漂移
4. **`__init__.py` 里 `import *` 且无 `__all__`** → 命名污染 + 循环导入
5. **不提交 lock 文件、或本地随手 `uv pip install`** → "在我机器上是好的"
6. **`version` 硬编码在 `__init__.py` 却没写 `dynamic = ["version"]`** → 构建元数据与 `pkg.__version__` 分叉
7. **ruff 不 pin 版本 + 不设 `target-version`** → 升级即告警海，或改写出不兼容语法
8. **secret 写成 `os.getenv("KEY", "dev-token")`** → 缺配置不报错，还可能把 dev token 带上生产

## 11. 仍有争议的点

- **src vs flat**：PyPA、Real Python 一致偏 src（防 CWD 遮蔽）；反方认为 flat 更直观、少一步安装。共识边界是「要发布的库用 src，内部应用和脚本可 flat」。
- **库要不要提交 lock**：官方建议提交；部分作者担心掩盖下游兼容问题。折中是提交 lock 供开发/CI 复现，同时单独跑最低版本 job。
- **最低 Python 版本**：SPEC 0 的三年窗口意味着 2026 年底下限已是 3.13，但主流库仍守 3.11——用户基数优先于规范。纯应用可以更激进。
- **pre-commit vs prek**：prek 配置兼容且快数倍，但生态还新；保守团队继续用 pre-commit。