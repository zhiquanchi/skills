#!/usr/bin/env python3
"""扫描文本中的 Jira 审计敏感词。

词库分「明示」和「同类」两层：
- 明示：规范字面列出的词
- 同类：规范中「如 A、B 等」的「等」所覆盖的同类词

退出码: 0=无命中, 1=命中敏感词, 2=参数/文件错误
"""
import argparse
import json
import sys
from pathlib import Path

WORDS_FILE = Path(__file__).with_name("sensitive_words.json")


def load_words():
    """返回 word -> (categories, sources)"""
    data = json.loads(WORDS_FILE.read_text(encoding="utf-8"))
    word_info = {}
    for cat, groups in data.items():
        if cat.startswith("_"):
            continue
        for source, words in groups.items():
            for w in words:
                cats, sources = word_info.setdefault(w, ([], []))
                cats.append(cat)
                sources.append(source)
    return word_info


def scan(text, word_info):
    hits = []
    for line_no, line in enumerate(text.splitlines(), 1):
        for word, (cats, sources) in word_info.items():
            start = 0
            while True:
                idx = line.find(word, start)
                if idx == -1:
                    break
                hits.append({
                    "line": line_no, "col": idx + 1, "word": word,
                    "categories": cats, "sources": sources,
                })
                start = idx + len(word)
    return hits


def fmt_text(hits):
    if not hits:
        return "未发现敏感词。"
    lines = [f"发现 {len(hits)} 处敏感词："]
    for h in hits:
        src = "+".join(h["sources"])
        lines.append(
            f"  行{h['line']} 列{h['col']}  [{h['word']}]  "
            f"{', '.join(h['categories'])}  (来源: {src})"
        )
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description="检查 Jira 工作日志敏感词")
    ap.add_argument("file", nargs="?", help="待检查文本文件；省略时从 stdin 读取")
    ap.add_argument("--json", action="store_true", help="以 JSON 输出结果")
    args = ap.parse_args()

    try:
        word_info = load_words()
    except Exception as e:
        print(f"词库加载失败: {e}", file=sys.stderr)
        return 2

    if args.file:
        try:
            text = Path(args.file).read_text(encoding="utf-8")
        except Exception as e:
            print(f"文件读取失败: {e}", file=sys.stderr)
            return 2
    else:
        text = sys.stdin.read()

    hits = scan(text, word_info)

    if args.json:
        print(json.dumps({"count": len(hits), "hits": hits}, ensure_ascii=False, indent=2))
    else:
        print(fmt_text(hits))

    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
