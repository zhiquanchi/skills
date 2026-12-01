# -*- coding: utf-8 -*-
"""草稿补救：扫描会话列表 [草稿] 标记，逐个用 Vue 内部通道补发或清空。

用法:
    python3 rescue_drafts.py                          # 全部补发
    python3 rescue_drafts.py --banned "蚂蚁,华为"      # 命中品牌的清草稿不发送
    python3 rescue_drafts.py --dry-run                 # 只列出草稿不动作

背景：输入注入进不了 Vue state 时点发送=空发，文字滞留草稿。本脚本读取
输入框里的草稿全文（即当初要发的定制语），经 handlePaste+handleSubmit 真发送。
"""
import argparse
import json
import random
import time

from DrissionPage import Chromium

SEND_JS = """
const vm = document.querySelector('.chat-input').parentElement.__vue__;
const msg = arguments[0];
const clip = {getData: function(t){ return msg; }, types: ['text/plain']};
const ev = {clipboardData: clip, originalEvent: {clipboardData: clip},
            preventDefault(){}, stopPropagation(){},
            target: document.querySelector('.chat-input')};
vm.handlePaste(ev);
if (String(vm.getInputText()).length < 5) return 'state-not-set';
vm.handleSubmit();
return 'ok';
"""

CLEAR_JS = """
const vm = document.querySelector('.chat-input').parentElement.__vue__;
const clip = {getData: function(t){ return ''; }, types: ['text/plain']};
const ev = {clipboardData: clip, originalEvent: {clipboardData: clip},
            preventDefault(){}, stopPropagation(){},
            target: document.querySelector('.chat-input')};
try { vm.handlePaste(ev); } catch(e) {}
try { vm.setDraft(''); } catch(e) {}
document.querySelector('.chat-input').textContent = '';
try { vm.handleSubmit(); } catch(e) {}
return 'cleared';
"""


def _ensure_page_tab(port='9222'):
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


def main(banned, dry_run):
    _ensure_page_tab()
    browser = Chromium(addr_or_opts='127.0.0.1:9222')
    tab = browser.latest_tab
    tab.get('https://www.zhipin.com/web/geek/chat')
    time.sleep(5)

    sent, cleared, errors = [], [], []
    n = 0
    while True:
        items = tab.eles('css:.friend-content-warp', timeout=5)
        drafts = [it for it in items if '[草稿]' in it.text]
        if not drafts:
            print('没有草稿了')
            break
        it = drafts[0]
        text = it.text.replace('\n', ' ')
        n += 1
        if dry_run:
            print(f'[{n}] {text[:70]}')
            continue
        hit = next((b for b in banned if b in text), None)
        inner = it.ele('css:.friend-content', timeout=2) or it
        inner.click()
        tab.wait.ele_displayed('css:.chat-input', timeout=10)
        time.sleep(1.5)
        box = tab.ele('css:.chat-input', timeout=5)
        if hit:
            tab.run_js(CLEAR_JS)
            time.sleep(1)
            cleared.append(hit)
            print(f'[{n}] {hit} → 草稿已清空')
        else:
            draft_text = box.text.strip()
            if len(draft_text) < 30:
                errors.append((text[:20], '草稿为空/过短'))
                continue
            r = tab.run_js(SEND_JS, draft_text)
            time.sleep(2)
            after = box.text.strip()
            if len(after) < 3 and r == 'ok':
                sent.append(text[:30])
                print(f'[{n}] ✅ 已发送（{len(draft_text)}字）: {draft_text[:24]}…')
            else:
                errors.append((text[:20], f'{r} / 残留{len(after)}字'))
                print(f'[{n}] ❌ {r}')
                if len(errors) >= 3:
                    print('连续失败 3 次，停止')
                    break
        time.sleep(random.uniform(5, 9))
        if n % 8 == 0:
            time.sleep(random.uniform(30, 50))

    print(f'完成：补发 {len(sent)}，清空 {len(cleared)}，失败 {len(errors)}')
    json.dump({'sent': sent, 'cleared': cleared, 'errors': errors},
              open('/tmp/bo_rescue_results.json', 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--banned', default='',
                    help='逗号分隔的品牌关键词，命中的清草稿不发送')
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()
    main([b.strip() for b in a.banned.split(',') if b.strip()], a.dry_run)
