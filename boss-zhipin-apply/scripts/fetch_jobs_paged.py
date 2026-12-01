# -*- coding: utf-8 -*-
"""抓取 BOSS 直聘岗位池（支持翻页）——2026-10-09 风控 header 方案。

背景（2026-10-09 实测，旧翻页方式已失效）：
- 搜索接口是 POST 请求（/wapi/zpgeek/search/joblist.json），参数在 body；
  URL 上 &page=N 前端不再读取，旧"URL get + page 参数"翻页方式已失效（p1/p2 数据完全重叠）。
- 裸 XHR 直调接口会被风控：code 37 "您的环境存在异常"。
- 正确通道：XHR + 三个风控 header（zp_token / token / traceId），从真实页面请求中捕获。

混合抓取：每个词 p1 走真实页面请求（并刷新 header），p2+ 走带 header 的 XHR；
XHR 遇 code 37 自动刷新 header 重试一次。2026-10-09 实测 81 次请求零拦截。

用法:
    python3 fetch_jobs_paged.py --keywords "AI应用,Agent开发" --pages 1,2,3 \
        --out /tmp/boss_jobs.json [--degree 202] [--city 101020100]

注：--degree 202=大专；不传=不限学历。输出 {kw_pN: [jobList]}，续跑时自动跳过已有 key。
"""
import argparse
import json
import os
import random
import time
import urllib.parse

from DrissionPage import Chromium

CITY = '101020100'


def _ensure_page_tab(port):
    """0-tab 拒连防护：实例无 page tab 时先建一个（2026-10-14 两度复发）。"""
    import urllib.request
    base = f'http://127.0.0.1:{port}'
    try:
        with urllib.request.urlopen(base + '/json/list', timeout=5) as r:
            tabs = json.loads(r.read())
        if not any(t.get('type') == 'page' for t in tabs):
            req = urllib.request.Request(base + '/json/new?about:blank', method='PUT')
            urllib.request.urlopen(req, timeout=5)
    except Exception:
        pass  # 浏览器级不通：交给 Chromium 连接报错

XHR_JS = """
const p = arguments[0];
const xhr = new XMLHttpRequest();
xhr.open('POST', 'https://www.zhipin.com/wapi/zpgeek/search/joblist.json?_=' + Date.now(), false);
xhr.setRequestHeader('Content-Type', 'application/x-www-form-urlencoded');
xhr.setRequestHeader('X-Requested-With', 'XMLHttpRequest');
xhr.setRequestHeader('zp_token', arguments[1]);
xhr.setRequestHeader('token', arguments[2]);
xhr.setRequestHeader('traceId', arguments[3]);
xhr.send(p);
if (xhr.status !== 200) return '__HTTP_' + xhr.status;
return xhr.responseText;
"""


def make_params(kw, page, degree=None, city=CITY):
    return (f'page={page}&pageSize=15&city={city}&degree={degree or ""}'
            f'&query={urllib.parse.quote(kw)}&expectInfo=&multiSubway=&multiBusinessDistrict='
            f'&position=&jobType=&salary=&experience=&industry=&scale=&stage=&scene=1&encryptExpectId=')


def page_grab(tab, kw, degree=None, city=CITY):
    """真实页面请求：拿 p1 数据 + 刷新风控 header。返回 (jl, rc, headers)。"""
    tab.listen.start('joblist')
    url = f'https://www.zhipin.com/web/geek/job?query={urllib.parse.quote(kw)}&city={city}'
    if degree:
        url += f'&degree={degree}'
    tab.get(url)
    pkt = tab.listen.wait(timeout=15)
    tab.listen.stop()
    if pkt and pkt.response.body:
        h = pkt.request.headers
        headers = (h.get('zp_token', ''), h.get('token', ''), h.get('traceId', ''))
        zp = pkt.response.body.get('zpData', {})
        return zp.get('jobList', []), zp.get('resCount'), headers
    return None, None, None


def grab_xhr(tab, kw, page, degree, headers, city=CITY):
    """带 header 的 XHR 翻页。返回 (jl, rc)，异常返回 '__CODE_x' / '__HTTP_x' 等字符串。"""
    r = tab.run_js(XHR_JS, make_params(kw, page, degree, city),
                   headers[0], headers[1], headers[2])
    if not isinstance(r, str):
        return '__NONSTR', None
    if r.startswith('__HTTP'):
        return r, None
    try:
        d = json.loads(r)
    except Exception:
        return '__PARSE', None
    if d.get('code') != 0:
        return f'__CODE_{d.get("code")}', None
    zp = d.get('zpData', {})
    return zp.get('jobList', []), zp.get('resCount')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--keywords', required=True)
    ap.add_argument('--pages', default='1', help='逗号分隔，如 1,2,3')
    ap.add_argument('--degree', default=None, help='202=大专；不传=不限')
    ap.add_argument('--city', default=CITY)
    ap.add_argument('--out', default='/tmp/boss_jobs.json')
    ap.add_argument('--port', default='9222', help='Chrome 调试端口（2026-10-12 支持多实例，用户自启实例常为非 9222）')
    a = ap.parse_args()

    pool = {}
    if os.path.exists(a.out):
        try:
            pool = {k: v for k, v in json.load(open(a.out, encoding='utf-8')).items() if v}
            print(f'续跑：已有 {len(pool)} 组有效数据', flush=True)
        except Exception:
            pool = {}

    kws = [k.strip() for k in a.keywords.split(',') if k.strip()]
    pages = [int(x) for x in a.pages.split(',')]
    tasks = [(kw, pg) for kw in kws for pg in pages]
    tasks = [t for t in tasks
             if f'{t[0]}_p{t[1]}' + ('_dz' if a.degree else '') not in pool]

    _ensure_page_tab(a.port)
    b = Chromium(addr_or_opts=f'127.0.0.1:{a.port}')
    tab = b.new_tab()  # 新开标签，不劫持用户在用的搜索/聊天页
    if 'zhipin.com' not in (tab.url or ''):
        tab.get(f'https://www.zhipin.com/web/geek/job?query=Python&city={a.city}')
        time.sleep(3)

    try:
        print(f'待抓 {len(tasks)} 次请求', flush=True)
        headers, empty = None, 0
        for kw, pg in tasks:
            key = f'{kw}_p{pg}' + ('_dz' if a.degree else '')
            if pg == 1 or headers is None or not headers[0]:
                jl, rc, headers = page_grab(tab, kw, a.degree, a.city)
                label = '页面'
            else:
                jl, rc = grab_xhr(tab, kw, pg, a.degree, headers, a.city)
                label = 'XHR'
                if isinstance(jl, str) and jl.startswith('__'):
                    print(f'  {key}: {jl} → 刷新token重试', flush=True)
                    _, _, headers = page_grab(tab, kw, a.degree, a.city)
                    time.sleep(2)
                    jl, rc = grab_xhr(tab, kw, pg, a.degree, headers, a.city)
            if jl is None or (isinstance(jl, str) and jl.startswith('__')):
                empty += 1
                print(f'  {key}[{label}]: 失败({empty})', flush=True)
                if empty >= 4:
                    print('!! 连续4次失败，停止', flush=True)
                    break
            else:
                empty = 0
                pool[key] = jl
                print(f'  {key}[{label}]: {len(jl)} 条 / 全站 {rc}', flush=True)
            time.sleep(random.uniform(3, 6))
            json.dump(pool, open(a.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

        json.dump(pool, open(a.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        uniq = {j.get('encryptJobId') for v in pool.values() for j in v if j.get('encryptJobId')}
        print(f'抓取 {len(pool)} 组 / 唯一 {len(uniq)} → {a.out}', flush=True)
    finally:
        try:
            tab.close()   # 2026-10-13：用完即关，防标签页堆积
        except Exception:
            pass


if __name__ == '__main__':
    main()