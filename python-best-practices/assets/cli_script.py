#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["rich>=15"]
# ///
"""统计目录下 .py 文件的行数（PEP 723 单文件脚本模板）。

用法：
    uv run cli_script.py                 # 表格输出到 stdout
    uv run cli_script.py . --json        # 机器可读 JSON 到 stdout
    uv run cli_script.py . --top 5

依赖声明在文件头的 `# /// script` 块里，uv run 会自动建隔离环境安装。
改依赖：uv add --script cli_script.py 'rich>=15'
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from rich.console import Console
from rich.table import Table

# 两个出口分开：数据走 stdout，诊断走 stderr。
out = Console()
err = Console(stderr=True)

EX_NOINPUT = 66  # sysexits.h：输入文件不存在


def count_lines(path: Path) -> int:
    with path.open("r", encoding="utf-8", errors="replace") as f:
        return sum(1 for _ in f)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="lines",
        description="统计目录下 .py 文件的行数。",
        epilog=(
            "examples:\n"
            "  lines                  # 当前目录，表格输出\n"
            "  lines src --top 5      # 只看最大的 5 个文件\n"
            "  lines . --json | jq    # 机器可读\n"
            "\n退出码：0 成功，2 用法错误，66 路径不存在"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        allow_abbrev=False,  # 别让 --js 被当成 --json
    )
    p.add_argument("root", nargs="?", default=".", type=Path, help="要扫描的目录（默认 .）")
    p.add_argument("--top", type=int, default=10, metavar="N", help="只显示前 N 个文件（默认 10）")
    p.add_argument("--json", action="store_true", help="输出 JSON 到 stdout")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    root: Path = args.root

    if not root.exists():
        # 错误信息三要素：发生了什么 / 在哪 / 怎么修
        err.print(f"[red]lines:[/] path not found: {root}")
        err.print(f"  looked in: {root.resolve()}")
        err.print("  hint: pass a directory or '.' for the current one")
        return EX_NOINPUT

    files = [p for p in root.rglob("*.py") if p.is_file()]
    if not files:
        err.print(f"[yellow]lines:[/] no .py files under {root}")
        return 0

    counts = sorted(((count_lines(f), f) for f in files), key=lambda x: (-x[0], str(x[1])))
    total = sum(n for n, _ in counts)
    top = counts[: args.top]

    if args.json:
        # 结构化数据用 print，不经过 rich：Console 会软折行，产出非法 JSON
        sys.stdout.write(
            json.dumps(
                {
                    "root": str(root),
                    "files": len(counts),
                    "total_lines": total,
                    "top": [{"path": str(f), "lines": n} for n, f in top],
                },
                ensure_ascii=False,
            )
            + "\n"
        )
        return 0

    table = Table(title=f"{root} — {len(counts)} files, {total} lines")
    table.add_column("lines", justify="right", no_wrap=True)
    table.add_column("file", overflow="ellipsis")  # 长路径省略，别自动折行
    for n, f in top:
        table.add_row(str(n), str(f.relative_to(root)))
    out.print(table)
    return 0


if __name__ == "__main__":
    sys.exit(main())
