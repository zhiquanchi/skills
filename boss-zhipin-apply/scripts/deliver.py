# -*- coding: utf-8 -*-
"""批量投递：详情页 JD 学历硬性核验 + 活跃度过滤 → 立即沟通 → 按 JD 生成定制语发送。

2026-10-09 更新（招呼语按 JD 生成）：
- 招呼语从"两套固定模板"升级为 **按 JD 逐岗 LLM 生成**（gen_greeting.py，qwen3.8-flash），
  事实红线校验不过或 API 异常时自动回退固定模板（msg_src 字段标记 llm/template）
- 节奏调保守：间隔 10-18s、每 6 条休止 50-90s（10-08 晚间/10-09 实战验证）

2026-10-08 版本要点：
- 发送通道修复：focus + vm.showEditor=true，且 paste/submit **分两次调用**（同调用会静默失败）
- freshness(): 详情页新结构 .boss-online-tag / .job-boss-info（旧 .boss-info 已失效）
- jd_block(): JD 主文本命中 硕士/博士/统招本科/985/211/全日制本科 → 跳过（收藏文本供生成用）
- skip 原因全量记录；单条异常不中断（连续 3 次才停）

用法:
    python3 deliver.py --queue /tmp/bo_queue_r2.json --target 40 \
        --min-level 2 --out /tmp/bo_results_r2.json
"""
import argparse
import json
import os
import random
import re
import sys
import time

from DrissionPage import Chromium

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from gen_greeting import gen_greeting   # 按 JD 生成招呼语；import 失败则全程固定模板
except Exception:
    gen_greeting = None

RISK_WORDS = ['操作频繁', '安全验证', '请前往App验证', '拖动滑块',
              '请完成验证', '您的访问出现异常', '当前访问存在风险']
DEGREE_BLOCK = ['硕士', '博士', '统招本科', '985', '211', '全日制本科']
JD_SELECTORS = ['css:.job-detail-section .job-sec-text', 'css:.job-sec-text',
                'css:.job-detail-body', 'css:.job-detail-section']


# ---- 兜底模板变体（2026-10-12 多样化 + 年限口径：只写"7年工作经验"，无其他时长） ----
_AGENT_VARIANTS = [
    (f'看到贵司{ "%s" }岗很感兴趣。我正在用公司自研Agent底座交付业务工具，'
     '做过MCP封装与Function-Calling接口定义，长期集成Gemini、DeepSeek、通义千问API，'
     '熟悉RAG基本链路。7年工作经验，多个项目从0到1落地，想跟您细聊匹配度。'),
    (f'您好，贵司{ "%s" }岗的方向和我正在做的事很接近：基于Agent底座做工具与提示词链，'
     '把业务能力封装成Agent可调用的MCP工具，长任务走消息队列协调调度。'
     '7年工作经验、主攻Agent开发，方便的话想进一步沟通。'),
    (f'{ "%s" }这个岗位我挺匹配——日常深度用Cursor/Claude Code等AI编程工具做'
     'Agent工作流开发，LLM API集成（Gemini含视频理解、DeepSeek、通义千问）是常态，'
     '也有电商与医疗业务自动化的工程底子。7年工作经验，期待和您聊聊。'),
]
_PY_VARIANTS = [
    (f'您好，看到贵司{ "%s" }岗。我7年工作经验：FastAPI/SQLAlchemy/Celery异步栈熟练，'
     '小程序后端从0到1独立交付，做过LibASS源码级多线程改造（提速约16倍），'
     '爬虫与平台/ERP开放API对接经验丰富，量化收益清晰（赔付降70%、周省20小时）。想细聊。'),
    (f'贵司{ "%s" }岗和我的积累很契合：7年工作经验，Python后端与业务自动化为主，'
     '对接过多个电商平台与ERP开放API，业务上拿到过赔付降70%、周省20小时的结果，'
     '现在也把LLM/Agent能力做进后端服务。期待进一步沟通。'),
    (f'我是base上海的Python工程师，{ "%s" }岗要求的方向我能对上：'
     'FastAPI服务与Docker部署日常在做，消息队列/Celery调度、爬虫反爬都有实战，'
     '7年工作经验，多个项目从0到1。方便时想和您细聊。'),
]


def greet_agent(job):
    import hashlib
    idx = int(hashlib.md5(job.encode('utf-8')).hexdigest(), 16) % len(_AGENT_VARIANTS)
    return _AGENT_VARIANTS[idx].replace('"%s"', job)


def greet_python(job):
    import hashlib
    idx = int(hashlib.md5(job.encode('utf-8')).hexdigest(), 16) % len(_PY_VARIANTS)
    return _PY_VARIANTS[idx].replace('"%s"', job)


def _bigrams(s):
    s = re.sub(r'\s+', '', s)
    return set(s[i:i + 2] for i in range(len(s) - 1))


def too_similar(msg, used, thresh=0.62):
    """与任意已发送文案的字符 bigram Jaccard ≥ thresh 即判重复。"""
    b1 = _bigrams(msg)
    if not b1:
        return False
    for u in used:
        b2 = _bigrams(u)
        if b2 and len(b1 & b2) / len(b1 | b2) >= thresh:
            return True
    return False


def jd_block(tab):
    """返回 (命中的硬性学历词, JD主文本)。未命中时学历词为 None。"""
    txt = ''
    for sel in JD_SELECTORS:
        try:
            e = tab.ele(sel, timeout=1.5)
            if e:
                txt += e.text + '\n'
        except Exception:
            pass
    if not txt:
        return None, ''
    for kw in DEGREE_BLOCK:
        if kw in txt:
            return kw, txt.strip()
    return None, txt.strip()


def freshness(tab):
    """Boss 活跃度 → (级别, 文本)。0=在线/今日内 1=N日内(≤3) 2=本周 3=2周内 4=月内 9=更早/未知"""
    txt = ''
    t = tab.ele('css:.boss-online-tag', timeout=2)
    if t:
        txt = t.text.strip()
    if not txt:
        e = tab.ele('css:.job-boss-info .name, .boss-info', timeout=2)
        if e:
            txt = e.text.strip().replace('\n', ' ')
    if not txt:
        m = re.search(r'([^\n]{2,16}?(?:在线|刚刚|活跃|回复))', tab.ele('tag:body').text)
        txt = m.group(1) if m else ''
    if not txt:
        return 9, ''
    if re.search(r'在线|刚刚|今日|\d+小时', txt):
        return 0, txt
    m = re.search(r'(\d+)日内', txt)
    if m and int(m.group(1)) <= 3:
        return 1, txt
    if re.search(r'本周|一周内|7日内|近一周', txt):
        return 2, txt
    if re.search(r'2周内|两周内', txt):
        return 3, txt
    if re.search(r'月内', txt):
        return 4, txt
    return 9, txt


def chat_state(tab):
    """当前会话状态 → (是否已有定制语, 对方是否已回复)。
    定制语判据：我方消息 ≥80 字且不含账号默认招呼语特征句。
    2026-10-13：BOSS 改版后点"立即沟通"自动发默认招呼语，需与之区分。"""
    has_custom, replied = False, False
    try:
        for m in tab.eles('css:.message-item')[-30:]:
            cls = m.attr('class') or ''
            txt = (m.text or '').strip()
            if 'item-myself' in cls:
                if len(txt) >= 80 and '还在招人么' not in txt and '我想自荐一下' not in txt:
                    has_custom = True
            elif txt and len(txt) > 8 and '撤回' not in txt and '送达' not in txt:
                replied = True
    except Exception:
        pass
    return has_custom, replied


def _brand_key(brand):
    """品牌名归一：去括号补充说明，去公司后缀，取核心词。"""
    b = re.sub(r'[（(].*?[)）]', '', brand or '').strip()
    return b


def chat_brand_ok(tab, brand):
    """当前聊天区展示的是否为目标公司会话。
    2026-10-13：改读 .chat-conversation .top-info-content（聊天区真实会话）——
    旧的 .name-box 实际位于会话列表项内，只能读到列表首项，是错误判据。"""
    try:
        txt = tab.run_js("const e=document.querySelector('.chat-conversation .top-info-content');"
                         " return e? e.textContent : ''") or ''
    except Exception:
        return False
    if not txt.strip():
        return False
    b = _brand_key(brand)
    if not b:
        return False
    if b in txt:
        return True
    core = re.sub(r'(科技|技术|信息技术|信息科技|网络|软件|股份|集团|有限公司)$', '', b)
    return len(core) >= 3 and core in txt


def open_chat_with(tab, brand):
    """在会话列表按公司名定位并打开会话，校验通过返回 True。
    2026-10-13：必须用 DrissionPage 原生 click（CDP 真实鼠标事件）——
    JS 的 el.click() 对 Vue 列表不生效，且 40 个会话下点击后输入框才会渲染。"""
    if chat_brand_ok(tab, brand):
        return True
    b = _brand_key(brand)
    core = re.sub(r'(科技|技术|信息技术|信息科技|网络|软件|股份|集团|有限公司)$', '', b)
    for _ in range(5):
        for it in tab.eles('css:.friend-content-warp'):
            try:
                txt = it.text or ''
            except Exception:
                continue
            if (b and b in txt) or (len(core) >= 3 and core in txt):
                try:
                    it.click()
                except Exception:
                    continue
                time.sleep(2.5)
                if chat_brand_ok(tab, brand):
                    return True
        tab.run_js("const l=document.querySelector('.user-list'); if(l) l.scrollTop += 800;")
        time.sleep(1.5)
    return chat_brand_ok(tab, brand)


def risk_check(tab):
    if 'securityCheck' in tab.url:
        return 'URL跳验证页'
    if any(k in (tab.title or '') for k in ['安全验证', '访问异常']):
        return '标题异常'
    try:
        t = tab.ele('tag:body').text[:2000]
    except Exception:
        return None
    for kw in RISK_WORDS:
        if kw in t:
            return kw
    return None


PASTE_JS = """
const input = document.querySelector('.chat-input');
const vm = input.parentElement.__vue__;
input.focus();
try { vm.showEditor = true; } catch(e) {}
const msg = arguments[0];
const clip = {getData: function(t){ return msg; }, types: ['text/plain']};
const ev = {clipboardData: clip, originalEvent: {clipboardData: clip},
            preventDefault(){}, stopPropagation(){},
            target: input};
vm.handlePaste(ev);
const n = String(vm.getInputText()).length;
if (n < 5) return 'state-not-set';
return 'pasted:' + n;
"""

SUBMIT_JS = """
const input = document.querySelector('.chat-input');
const vm = input.parentElement.__vue__;
input.focus();
try { vm.showEditor = true; } catch(e) {}
vm.handleSubmit();
return 'ok';
"""


def send_message(tab, msg):
    """两步式发送（2026-10-08 修复：paste 与 submit 分两次调用才稳定），
    残留时重试 submit 一次。返回 None=成功。
    2026-10-13：加输入框等待与异常保护——SPA 跳转后 .chat-input 渲染滞后，
    原版直接 run_js 会 TypeError 崩溃（景栗一条实测）。"""
    try:
        tab.wait.ele_displayed('css:.chat-input', timeout=8)
    except Exception:
        pass
    if not tab.ele('css:.chat-input', timeout=2):
        return 'chat-input未加载'
    try:
        r1 = tab.run_js(PASTE_JS, msg)
    except Exception as e:
        return f'paste异常:{type(e).__name__}'
    if str(r1).startswith('state-not-set'):
        return f'{r1}'
    time.sleep(1.2)
    try:
        tab.run_js(SUBMIT_JS)
    except Exception as e:
        return f'submit异常:{type(e).__name__}'
    time.sleep(2)
    try:
        after = (tab.ele('css:.chat-input', timeout=3).text or '').strip()
    except Exception:
        after = ''
    if len(after) < 3:
        return None
    try:
        tab.run_js(SUBMIT_JS)
    except Exception:
        pass
    time.sleep(2)
    try:
        after2 = (tab.ele('css:.chat-input', timeout=3).text or '').strip()
    except Exception:
        after2 = ''
    if len(after2) < 3:
        return None
    return f'重试后仍残留{len(after2)}字'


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


def deliver(queue, target, out, min_level=1, port='9222'):
    """包装层：脚本自己开的标签页用完即关（2026-10-13 防标签页堆积）。"""
    _ensure_page_tab(port)
    browser = Chromium(addr_or_opts=f'127.0.0.1:{port}')
    tab = browser.new_tab()  # 新开标签，不劫持用户在用的搜索/聊天页
    try:
        return _deliver_impl(browser, tab, queue, target, out, min_level, port)
    finally:
        try:
            tab.close()
        except Exception:
            pass


def _deliver_impl(browser, tab, queue, target, out, min_level=1, port='9222'):
    results, skipped = [], []
    used_msgs = []   # 本批已发送招呼语（逐岗去重的比对集）
    ok = 0           # 首跑时未定义会导致 UnboundLocalError（续跑分支会覆盖）
    if os.path.exists(out):
        try:  # 2026-10-12 续跑支持：继承已有结果，防覆盖台账、防文案撞车
            prev = json.load(open(out, encoding='utf-8'))
            results = prev.get('sent', [])
            skipped = prev.get('skipped', [])
            used_msgs = [x['msg'] for x in results if x.get('status') == '成功' and x.get('msg')]
            ok = sum(1 for x in results if x.get('status') == '成功')
            print(f'续跑：已成功 {ok} 条，继承文案 {len(used_msgs)} 篇', flush=True)
        except Exception:
            pass
    fail_streak = 0

    def save():
        """增量保存：每轮开始前落盘，防浏览器崩溃/脚本中断丢结果（2026-10-09 教训）"""
        json.dump({'sent': results, 'skipped': skipped},
                  open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    for i, r in enumerate(queue):
        if ok >= target:
            break
        save()
        try:
            tab.get(r['link'])
        except Exception as e:
            # 页面/浏览器断开（PageDisconnectedError 等）：重连一次再试
            print(f'  !! 导航异常[{type(e).__name__}]，尝试重连浏览器')
            try:
                try:
                    tab.close()      # 关掉失效标签，防堆积
                except Exception:
                    pass
                browser = Chromium(addr_or_opts=f'127.0.0.1:{port}')
                tab = browser.new_tab()
                time.sleep(3)
                tab.get(r['link'])
            except Exception as e2:
                print(f'  !! 重连后仍失败[{type(e2).__name__}]，跳过该条')
                skipped.append({**r, 'why': f'导航失败:{type(e2).__name__}'})
                fail_streak += 1
                if fail_streak >= 3:
                    print('!! 连续3次异常，停止')
                    break
                continue
        time.sleep(random.uniform(4.5, 6.5))
        if (rc := risk_check(tab)):
            print(f'!! 真风控[{rc}]，停止')
            break
        db, jd_text = jd_block(tab)
        if db:
            skipped.append({**r, 'why': f'JD学历硬性:{db}'})
            print(f"[{i}] ⛔ {r['brand']} | {r['job']} → JD学历硬性[{db}]")
            continue
        lv, ftxt = freshness(tab)
        if lv > min_level:
            skipped.append({**r, 'why': f'活跃度不足:{ftxt}'})
            print(f"[{i}] ⛔ {r['brand']} | {r['job']} → 活跃度[{ftxt}]")
            continue
        print(f"[{i}] {r['brand']} | {r['job']} | {r['salary']} | 活跃:{ftxt}")
        btn = tab.ele('css:.btn-startchat', timeout=4)
        if not btn:
            skipped.append({**r, 'why': '无沟通按钮'})
            continue
        already = '继续' in btn.text.strip()   # 已沟通：点击进聊天页走补发判断
        btn.click()
        time.sleep(random.uniform(2.5, 4))
        # 2026-10-13：BOSS 改版后点"立即沟通"不再弹确认框、直接建立沟通——
        # 弹窗改为可选（出现则点），未出现不再计失败
        dlg = tab.ele('css:.dialog-wrap .btn-sure', timeout=3)
        if dlg:
            dlg.click()
            time.sleep(random.uniform(3, 5))
        if not tab.url.rstrip('/').endswith('/chat'):
            tab.get('https://www.zhipin.com/web/geek/chat')
            tab.wait.ele_displayed('css:.chat-input', timeout=10)
            time.sleep(1.5)
        # 会话归属校验：必须确认当前会话=目标公司才允许发送（防串会话误发）
        if not open_chat_with(tab, r['brand']):
            skipped.append({**r, 'why': '会话定位失败(未确认目标公司会话)'})
            print(f"[{i}] ⛔ 会话定位失败，跳过（不发）")
            fail_streak += 1
            if fail_streak >= 3:
                print('!! 连续3次异常，停止')
                break
            continue
        has_custom, replied = chat_state(tab)
        if has_custom:
            skipped.append({**r, 'why': '已有定制语'})
            print(f"[{i}] ⛔ 该会话已有定制语，跳过")
            continue
        if already and replied:
            skipped.append({**r, 'why': '已沟通且对方已回复'})
            print(f"[{i}] ⛔ 对方已回复，不插话，跳过")
            continue
        # 2026-10-12：每岗必用不同介绍词——生成后与全批已发文案查重，
        # 太像则带"已用文案"重新生成（最多3次），仍失败再用变体模板兜底
        msg, src = None, 'template'
        for attempt in range(3):
            cand = None
            if gen_greeting and jd_text:
                cand = gen_greeting(r['job'], r['brand'], jd_text, r['dir'], avoid=used_msgs)
            if cand and not too_similar(cand, used_msgs):
                msg, src = cand, 'llm'
                break
            if cand:
                print(f'  ↻ 第{attempt + 1}稿与本批已有文案雷同，重新生成')
            if not gen_greeting or not jd_text:
                break
        if not msg:
            variants = _AGENT_VARIANTS if r['dir'] == 'agent' else _PY_VARIANTS
            pool = [v.replace('"%s"', r['job']) for v in variants
                    if not too_similar(v.replace('"%s"', r['job']), used_msgs)]
            msg = random.choice(pool) if pool else (
                greet_agent(r['job']) if r['dir'] == 'agent' else greet_python(r['job']))
        used_msgs.append(msg)
        print(f'  → 招呼语[{src}] {len(msg)}字')
        err = send_message(tab, msg)
        if err:
            print(f'  → ❌ {err}')
            results.append({**r, 'status': '失败', 'err': err, 'fresh': ftxt})
            fail_streak += 1
            if fail_streak >= 3:
                print('!! 连续3次发送失败，停止')
                break
            continue
        fail_streak = 0
        ok += 1
        print(f'  → ✅ {ok}/{target}（输入框已清空）')
        results.append({**r, 'status': '成功', 'msg': msg, 'msg_src': src,
                        'fresh': ftxt, 'level': lv})
        time.sleep(random.uniform(10, 18))
        if ok % 6 == 0:
            w = random.uniform(50, 90)
            print(f'  ~~ 休止 {w:.0f}s ~~')
            time.sleep(w)
    save()
    real = sum(1 for x in results if x['status'] == '成功')
    print(f'完成：成功 {real}/{target}，跳过 {len(skipped)} → {out}')
    return real


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--queue', required=True)
    ap.add_argument('--target', type=int, default=10)
    ap.add_argument('--min-level', type=int, default=1)
    ap.add_argument('--out', default='/tmp/bo_results.json')
    ap.add_argument('--port', default='9222', help='Chrome 调试端口（2026-10-12 支持多实例）')
    a = ap.parse_args()
    queue = json.load(open(a.queue, encoding='utf-8'))
    deliver(queue, a.target, a.out, a.min_level, a.port)