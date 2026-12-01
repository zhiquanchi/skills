# -*- coding: utf-8 -*-
"""按口径筛选评分岗位池 → 候选队列 JSON。

口径（作者 2026-10-01 定）：排大厂/外包/猎头、下限≥16K、排硬性硕博与非Python主栈。

用法:
    python3 screen_jobs.py --pool /tmp/boss_jobs.json \
        --done /tmp/已投jid列表.txt --out /tmp/bo_queue.json
"""
import argparse
import json
import re

DACHANG = ['蚂蚁', '网易', '华为', '小红书', '拼多多', '美团', '百度', '腾讯', '阿里', '字节',
           '京东', '滴滴', '蔚来', '米哈游', '携程', '哔哩', '东方财富', '中国电信', '[公司]',
           '中国联通', '微软', '亚马逊', '英伟达', '英特尔', 'IBM', '西门子', '上汽', '比亚迪',
           '宁德', '大疆', '浦发', '交通银行', '招商银行', '平安']
WAIBAO = ['TEKsystems', '中电金信', '亿达信息', '软通', '中软', '文思海辉', '东软', '万宝盛华',
          '博彦', '塔塔', 'TCS', 'Infosys', 'Wipro', '德科', '人瑞', '科锐', '神州数码',
          '法本', '诚迈', '汉得', '石基',
          # 2026-10-21 加严：常见人力外包/外服/IT外包主体
          '人力', '外服', '外派', '驻场', '外包', '劳务', '派遣',
          '艾克斯特', '艾融', '拓保', '亚信', '先进数通', '宇信', '长亮', '高伟达', '京北方',
          '润和', '朗新', '华信', '中科软', '赛意', '宝信', '海辉', '众信', '联迪', '宇信易诚',
          '信雅达', '电讯盈科', 'PCCW', '柯莱特', '亿阳', '天源迪科', '东方国信', '博本',
          '中软国际', '华为慧通', '慧通', '软通动力', '中电', '普华', '埃森哲', 'Accenture',
          '凯捷', 'Capgemini', 'DXC', 'Atos', '源讯', 'Sopra', '瑞艾', 'GlobalLogic']
# 岗位名/技能里出现这些词基本可判外包/驻场（与公司名双保险）
WAIBAO_KW_JOB = ['外包', '驻场', '外派', '派遣', '劳务', '人力资源', '猎头', '招聘专员']

# 公司规模：100 人左右优先（2026-10-21 用户口径）。mp = 规模分档(0 最优)，越大越不优先
SCALE_MP = {'100-499人': 0, '500-999人': 1, '20-99人': 2, '1000-9999人': 3,
            '0-20人': 4, '10000人以上': 5}
ANON_BIG = ['某大型', '某知名', '某互联网公司', '500强', '知名互联网', '上市集团']
EX_TITLE = ['讲师', '培训', '销售', '课程', '运营专员', '产品经理', '售前', '客服',
            '测试', '运维', '实施', '前端', '实习', '数据标注', '标注']
EX_STACK = ['java', 'c++', 'golang', 'php', '.net', 'c#']
AI_KW = ['ai', 'agent', '大模型', 'llm', 'aigc', '智能体', 'dify', 'rag', '提示词', 'prompt']
PY_KW = ['python', 'fastapi', 'django', 'flask']
MIN_LO_K = 16  # 薪资下限


def lo_salary(s):
    m = re.search(r'(\d+)\s*-\s*(\d+)K', s or '')
    return int(m.group(1)) if m else 0


def hi_salary(s):
    m = re.search(r'(\d+)\s*-\s*(\d+)K', s or '')
    return int(m.group(2)) if m else 0


def screen(pool, done_ids):
    rows, seen, drop = [], set(), []
    for jobs in pool.values():
        for j in jobs:
            jid = j.get('encryptJobId')
            if not jid or jid in seen:
                continue
            seen.add(jid)
            name = j.get('jobName', '')
            brand = j.get('brandName', '')
            skills = ' '.join(j.get('skills', [])).lower()
            text = name.lower() + ' ' + skills
            why = None
            if jid in done_ids:
                why = '已投'
            elif any(t in name for t in EX_TITLE):
                why = '岗位类型'
            elif j.get('jobDegree') in ('硕士', '博士'):
                why = '硬性学历'
            elif hi_salary(j.get('salaryDesc')) and hi_salary(j.get('salaryDesc')) < 20 \
                    and lo_salary(j.get('salaryDesc')) < MIN_LO_K:
                why = '薪资过低'
            elif any(k in brand for k in DACHANG):
                why = '大厂'
            elif any(k in brand for k in WAIBAO):
                why = '外包'
            elif any(k in brand for k in ANON_BIG):
                why = '匿名大厂特征'
            elif any(k in brand for k in WAIBAO):
                why = '外包'
            elif any(k in (name + ' ' + ' '.join(j.get('jobLabels') or [])) for k in WAIBAO_KW_JOB):
                why = '外包/驻场(岗位标注)'
            elif '人力资源' in brand or '猎头' in (j.get('bossTitle') or ''):
                why = '猎头/人力'
            elif lo_salary(j.get('salaryDesc')) and lo_salary(j.get('salaryDesc')) < MIN_LO_K:
                why = '下限<16K'
            if why:
                drop.append({'job': name, 'brand': brand, 'why': why})
                continue
            if not any(k in text for k in PY_KW) \
                    and any(s in skills for s in EX_STACK) \
                    and not any(k in text for k in AI_KW):
                drop.append({'job': name, 'brand': brand, 'why': '主栈非Python'})
                continue
            scale = j.get('brandScaleName') or ''
            sc = (2 if any(k in text for k in PY_KW) else 0) \
                + min(sum(1 for k in AI_KW if k in text), 4)
            if 'agent' in text or '智能体' in text:
                sc += 2
            if 'dify' in text or 'rag' in text:
                sc += 1
            if j.get('goldHunter'):
                sc += 1
            if hi_salary(j.get('salaryDesc')) >= 25:
                sc += 1
            # 规模权重（2026-10-21）：100 人左右优先，规模越大/越小越靠后
            mp = SCALE_MP.get(scale, 2)
            sc += (3 - mp)
            direction = 'agent' if any(k in text for k in AI_KW) else 'python'
            rows.append({'jid': jid, 'job': name, 'brand': brand,
                         'salary': j.get('salaryDesc', ''),
                         'scale': scale, 'scale_mp': mp,
                         'boss': f"{j.get('bossName', '')} {j.get('bossTitle', '')}",
                         'score': sc, 'dir': direction,
                         'link': f'https://www.zhipin.com/job_detail/{jid}.html'})
    rows.sort(key=lambda r: (-r['score'], r['scale_mp']))
    return rows, drop


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--pool', required=True)
    ap.add_argument('--done', default='', help='已投 jid 文件（每行一个），可选')
    ap.add_argument('--out', default='/tmp/bo_queue.json')
    ap.add_argument('--scale-only', default='',
                    help='仅保留这些规模（逗号分隔，如 "100-499人,500-999人"）；空=不限')
    ap.add_argument('--sort-scale', action='store_true',
                    help='主排序改为规模优先（100人左右在前），分数次之')
    a = ap.parse_args()
    pool = json.load(open(a.pool, encoding='utf-8'))
    done = set()
    if a.done:
        done = {l.strip() for l in open(a.done, encoding='utf-8') if l.strip()}
    rows, drop = screen(pool, done)
    if a.scale_only:
        keep = {s.strip() for s in a.scale_only.split(',') if s.strip()}
        rows = [r for r in rows if r.get('scale') in keep]
    if a.sort_scale:
        rows.sort(key=lambda r: (r['scale_mp'], -r['score']))
    json.dump(rows, open(a.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f'合格候选 {len(rows)} → {a.out}；淘汰 {len(drop)}')
    for r in rows[:25]:
        print(f"[{r['score']:2d}][{r['dir'][:3]}][{r.get('scale','')}] {r['brand']} | {r['job']} | {r['salary']}")
