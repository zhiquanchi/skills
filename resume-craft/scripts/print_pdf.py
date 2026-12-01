#!/usr/bin/env python3
"""HTML 简历 → PDF（WeasyPrint，纯 Python，不启动浏览器）

用法:
  python3 print_pdf.py                     # 打印 html/ 下全部 .html
  python3 print_pdf.py resume.html         # 打印指定文件（可多个）
  python3 print_pdf.py --dir src --out ./pdf
  python3 print_pdf.py --no-check          # 跳过打印后自检

打印后自动自检：页数、体积、以及"部首区乱码"扫描（U+2E80-2FDF 必须为 0——
这是历史上文字层中毒的判据：视觉正常但机器解析全是错码，招聘系统解析会出问题）。

⚠️ 字体要求（否则 PDF 体积会从 ~0.3MB 膨胀到 ~28MB）:
  必须使用**系统静态中文字体**。字体分片 woff2 与任何可变字体（variable font）
  在 WeasyPrint 下子集化失效。macOS 推荐: font-family: "PingFang SC", "Hiragino Sans GB"
  依赖: pip3 install weasyprint；macOS 还需 brew install pango，
  并在 ~/lib/ 建到 /opt/homebrew/lib 的符号链接（系统 Python 受 SIP 保护会剥离 DYLD_*，
  见 references/local-assets.md）。
"""
import argparse
import glob
import os
import sys
import time

from weasyprint import HTML


def check_pdf(path):
    """返回 (页数, 体积MB, 乱码数)"""
    try:
        from pypdf import PdfReader
    except ImportError:
        return None, os.path.getsize(path) / 1024 / 1024, None
    reader = PdfReader(path)
    text = ''.join(p.extract_text() for p in reader.pages)
    bad = [c for c in text if 0x2E80 <= ord(c) <= 0x2FDF
           or ord(c) == 0xFFFD or 0xE000 <= ord(c) <= 0xF8FF]
    return len(reader.pages), os.path.getsize(path) / 1024 / 1024, len(bad)


def main():
    ap = argparse.ArgumentParser(description='HTML 简历 → PDF（WeasyPrint）')
    ap.add_argument('files', nargs='*', help='HTML 文件（默认取 --dir 下全部 .html）')
    ap.add_argument('--dir', default='html', help='HTML 目录（默认 html/）')
    ap.add_argument('--out', default='.', help='PDF 输出目录（默认当前目录）')
    ap.add_argument('--no-check', action='store_true', help='跳过打印后自检')
    args = ap.parse_args()

    if args.files:
        targets = [f if f.endswith('.html') else f + '.html' for f in args.files]
        paths = [t if os.path.isabs(t) else os.path.join(args.dir, os.path.basename(t))
                 for t in targets]
    else:
        paths = sorted(glob.glob(os.path.join(args.dir, '*.html')))

    if not paths:
        print(f'没有找到 HTML（{args.dir}/*.html）')
        return 1

    os.makedirs(args.out, exist_ok=True)
    for src in paths:
        if not os.path.exists(src):
            print(f'跳过（不存在）: {src}')
            continue
        out = os.path.join(args.out, os.path.basename(src)[:-5] + '.pdf')
        t0 = time.time()
        HTML(filename=src).write_pdf(out)
        elapsed = time.time() - t0
        line = f'{os.path.basename(out)}: {elapsed:.1f}s'
        if not args.no_check:
            pages, mb, bad = check_pdf(out)
            line += f' · {pages}页' if pages else ''
            line += f' · {mb:.2f}MB'
            if bad is not None:
                line += f' · 乱码{bad}' + ('  ⚠️ 需检查字体' if bad else ' ✓')
        print(line)
    print('DONE')
    return 0


if __name__ == '__main__':
    sys.exit(main())