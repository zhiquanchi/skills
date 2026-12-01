# -*- coding: utf-8 -*-
"""抓取 BOSS 直聘岗位池：监听 joblist.json 接口取数（不解析 DOM）。

用法:
    python3 fetch_jobs.py --keywords "AI应用,Agent开发,大模型应用,Python后端" \
        --city 101020100 --out /tmp/boss_jobs.json

依赖: DrissionPage 已连接的 Chrome (127.0.0.1:9222)，zhipin.com 已登录。
"""
import argparse
import json
import random
import time
import urllib.parse

from DrissionPage import Chromium


def fetch(keywords, city, out, degree=None):
    browser = Chromium(addr_or_opts='127.0.0.1:9222')
    tab = browser.latest_tab
    pool = {}
    for kw in keywords:
        tab.listen.start('joblist')
        url = (f'https://www.zhipin.com/web/geek/job'
               f'?query={urllib.parse.quote(kw)}&city={city}')
        if degree:
            url += f'&degree={degree}'   # 202=大专筛选
        tab.get(url)
        pkt = tab.listen.wait(timeout=12)
        tab.listen.stop()
        if pkt and pkt.response.body:
            zp = pkt.response.body.get('zpData', {})
            jl = zp.get('jobList', [])
            pool[kw] = jl
            print(f'{kw}: {len(jl)} 条 / 全站 {zp.get("resCount")}')
        else:
            print(f'{kw}: 未捕获接口（可能风控或超时）')
        time.sleep(random.uniform(4, 8))
    with open(out, 'w', encoding='utf-8') as f:
        json.dump(pool, f, ensure_ascii=False, indent=1)
    total = sum(len(v) for v in pool.values())
    print(f'合计 {total} 条 → {out}')
    return pool


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--keywords', default='AI应用,Agent开发,大模型应用,Python后端')
    ap.add_argument('--city', default='101020100', help='101020100=上海')
    ap.add_argument('--degree', default=None, help='202=大专；不传=不限学历')
    ap.add_argument('--out', default='/tmp/boss_jobs.json')
    a = ap.parse_args()
    fetch([k.strip() for k in a.keywords.split(',') if k.strip()],
          a.city, a.out, a.degree)
