"""mycli —— click 包骨架。

复制后把 `mycli` / `my-cli` 换成你的名字即可。演示：
- 全局选项 → `ctx.obj` 注入，子命令不碰全局状态
- 数据走 stdout、诊断走 stderr
- `--dry-run` / `--yes` / `--json` 三个可脚本化开关
- 退出码 0 成功 / 1 业务失败 / 2 用法错误（click 自动）
- 非 TTY 时绝不阻塞在交互上

入口：`[project.scripts] mycli = "mycli.cli:cli"`
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import click

PROG = "mycli"


@dataclass(frozen=True, slots=True)
class Settings:
    """子命令共享的配置，通过 ctx.obj 传递。"""

    config: Path | None
    verbose: int
    quiet: bool

    @classmethod
    def load(cls, config: Path | None, verbose: int, quiet: bool) -> Settings:
        return cls(config=config, verbose=verbose, quiet=quiet)


def _version() -> str:
    try:
        return version("my-cli")  # 传发行名，不是模块名
    except PackageNotFoundError:
        return "0.0.0+unknown"  # 未安装时（脚本模式）也能跑


def confirm(question: str, *, assume_yes: bool = False, default: bool = False) -> bool:
    """非 TTY 时绝不阻塞：走默认值并在 stderr 说明。

    click.confirm 默认把提示写到 stdout（err=False），会污染 --json 输出，
    所以必须显式 err=True。
    """
    if assume_yes:
        return True
    if not sys.stdin.isatty():
        click.echo(f"{question} [non-interactive, assuming {default}]", err=True)
        return default
    return click.confirm(question, default=default, err=True)


@click.group(
    context_settings={
        "help_option_names": ["-h", "--help"],
        "max_content_width": 100,
    }
)
@click.option(
    "--config",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="配置文件路径，默认 $XDG_CONFIG_HOME/mycli/config.toml",
)
@click.option("-v", "--verbose", count=True, help="增加详细度（可重复：-vv）。")
@click.option("-q", "--quiet", is_flag=True, help="只输出错误。")
@click.version_option(version=_version(), prog_name=PROG)  # 只占 --version，把 -v 留给 verbose
@click.pass_context
def cli(ctx: click.Context, config: Path | None, verbose: int, quiet: bool) -> None:
    """示例命令行工具。

    \b
    examples:
      mycli sync ./data --dry-run      # 预览，不改任何东西
      mycli sync ./data --yes          # CI 里非交互执行
      mycli sync ./data --json         # 机器可读输出
    """
    ctx.obj = Settings.load(config, verbose, quiet)


@cli.command()
@click.argument("target", type=click.Path(path_type=Path))
@click.option("-n", "--dry-run", is_flag=True, help="只打印将要做的变更，不执行。")
@click.option("-y", "--yes", is_flag=True, help="跳过确认（CI 必用）。")
@click.option("--json", "as_json", is_flag=True, help="在 stdout 输出机器可读 JSON。")
@click.pass_obj
def sync(cfg: Settings, target: Path, dry_run: bool, yes: bool, as_json: bool) -> None:
    """把 TARGET 目录同步到远端。"""
    if cfg.verbose and not cfg.quiet:
        click.echo(f"target: {target.resolve()}", err=True)

    if not target.exists():
        # ClickException → stderr + 退出码 1
        raise click.ClickException(f"directory not found: {target}")

    plan = sorted(p.name for p in target.iterdir()) if target.is_dir() else [target.name]

    if dry_run:
        click.echo(f"would sync {len(plan)} file(s)", err=True)
        _emit(plan, as_json=as_json)
        return

    if not confirm(f"sync {len(plan)} file(s) to remote?", assume_yes=yes):
        click.echo("aborted", err=True)
        raise SystemExit(1)  # 用户取消：非 0，但不是用法错误

    _emit(plan, as_json=as_json)


def _emit(payload: list[str], *, as_json: bool) -> None:
    """唯一的数据出口：结构化输出只写 stdout。"""
    if as_json:
        click.echo(json.dumps({"synced": payload, "count": len(payload)}))
    else:
        click.echo("\n".join(payload))


if __name__ == "__main__":
    cli()
    # 注意：click 的 standalone 模式把 Ctrl-C 映射成退出码 1，不是 130。
    # 需要 130（128+SIGINT）语义时必须覆写 Command.main，见 references/cli.md。
