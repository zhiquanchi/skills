# -*- coding: utf-8 -*-
"""按 JD 生成定制招呼语（qwen3.8-flash）+ 事实红线校验 + 模板兜底。

2026-10-09 新增：BOSS 投递招呼语从"两套固定模板"升级为"按 JD 逐岗生成"。
- 素材库：只允许使用既有事实（与 resume-common-db / 简历技能栏一致），禁止新增夸大
- 红线：LangGraph 只能"了解"；RAG 只能"熟悉基本链路"；未用过的工具不点名
- 失败兜底：API 异常/校验不过 → 返回 None，调用方回退 greet_agent/greet_python 固定模板

用法（自测）:
    python3 gen_greeting.py --job "Agent研发工程师" --brand "某公司" --jd-file /tmp/jd.txt --direction agent
"""
import argparse
import json
import os
import re
import urllib.request

QWEN_ENDPOINT = "https://internal.example.invalid/compatible-mode/v1/chat/completions"
QWEN_MODEL = "qwen3.8-flash"

KEY_PATHS = [
    os.environ.get("QWEN_KEY_PATH"),
    os.path.expanduser("~/.qwen_key"),
    os.path.expanduser("~/Documents/求职材料/融资雷达/.qwen_key"),
]

# ---------- 唯一可用素材（全部来自 resume-common-db.json，禁止新增） ----------
MATERIALS = """【总括】
- 7 年工作经验，主攻 AI 应用开发（Agent 方向），base 上海（2026-10-12 口径：年限只写 7 年，不提任何细分时长）
- 电商/医疗健康业务自动化背景打底

【Agent 开发】
- 基于公司自研 Agent 底座交付业务工具与提示词链
- Function-Calling Schema 定义工具接口
- MCP 封装业务能力为 Agent 可调用工具（SEO 爬取 / 打分 / 生成）
- 爬取与生成长任务经消息队列协调调度
- 深度使用 AI 编程工具（Cursor / Claude Code / GitHub Copilot 等）做 Agent 工作流式开发

【LLM 应用】
- LLM API 集成：Gemini（含原生视频理解）、DeepSeek、通义千问
- 提示词链设计
- 输出质量与 Badcase 治理（审校复检 / 校验重试 / 降级回退）
- Dify / Coze 工作流（仅技能级表述，JD 点名这两者时可用）
- 熟悉 RAG 基本链路（分块 / Embedding / 召回 / 重排），实际场景以结构化抽取落地

【视频/AIGC】
- 短剧剧本重构：基于 Gemini 原生视频理解生成剧本；自研 AI 精准分集（音频与画面场景检测+模型二次判断）
- ComfyUI（Flux 文生图 / 图生图 / 局部重绘）
- 腾讯混元 3D 集成
- FFmpeg / LibASS 源码级改造（16 核提速约 16 倍）
- 国产 GPU 适配

【后端/工程】
- Python 异步/多线程；FastAPI；SQLAlchemy；Celery；httpx；Docker；MySQL
- 数字人小程序后端从 0 到 1 独立交付
- 爬虫与反爬、电商平台 / ERP 开放 API 对接经验丰富
- 影刀 RPA（业务自动化）
- 多个项目从 0 到 1 落地

【业务量化】
- 快递赔付降约 70%、周省 20 小时"""

# ---------- 红线 ----------
BANNED = """- 招呼语一律不提及 LangGraph、AutoGen、CrewAI、LlamaIndex 等框架名（2026-10-09 实测"熟悉RAG基本链路及LangGraph"这类并列句会越界，索性全部不写，面试再展开）
- RAG 只能写"熟悉 RAG 基本链路"，不能写落地过/主导/精通
- 没用过的工具一律不点名：UiPath / UiBot 等
- Dify / Coze 只能以"工作流"级别提及，不能写"熟练/精通"
- 不能写：模型训练 / 微调 / 深度学习算法 / 多智能体框架实战（均未做过）
- 不能写：学历、年龄、毕业院校
- 年限口径（2026-10-12 定）：只能写"7 年工作经验"，禁止出现任何其他工作时长（近1.5年、一年半、5年电商、3年、半年等一律不写）；AI/Agent 相关经历用"主攻/在做/日常在用的方向"表述，不带时长
- 不能写：任何公司名（飞书深诺/昱星文化等）、不能署名、不能表情符号、不能用引号包裹"""

SYSTEM_PROMPT = f"""你是求职招呼语生成引擎。为候选人"作者"（7 年经验、近 1.5 年 AI 应用开发、主攻 Agent 方向、base 上海）生成 BOSS 直聘开场招呼语。

【唯一可用素材】只能从下列事实中挑选，禁止新增、禁止夸大、禁止编造数字：
{MATERIALS}

【红线】违反任意一条即为不合格：
{BANNED}

【写作要求】
1. 第一句自然点出与岗位的匹配（可融岗位名或 JD 核心方向词，但不要照抄 JD 句子）
2. 正文从素材中挑 3-4 条与 JD 最相关的，优先覆盖 JD 明确要求的能力；JD 点名某模型/技术且素材有对应事实的，优先前置
3. 结尾表达进一步交流意愿
4. 长度 100-160 字，一段话，语气专业自然
5. **严格使用素材中列出的技能词**，不追加素材没有的表述（例："MySQL 优化"、"Linux 故障排查"、"精通"级别词都是素材外引申，禁止）
6. 只输出招呼语正文本身，不要任何解释、前缀、标题
7. 开头句式必须多样：不要总用"7年工作经验"这类总括开头，可以直接从与 JD 最相关的一项能力切入（如"我做过 XX 这类事"），或用提问/场景呼应岗位需求切入；工作年限全篇只写一次且只能是"7 年"，严禁出现任何其他时长表述"""


def read_qwen_key():
    for p in KEY_PATHS:
        if p and os.path.exists(p):
            k = open(p, encoding="utf-8").read().strip()
            if k:
                return k
    return None


def _sanitize(text, job_name):
    """返回 (ok, reason)。红线与长度校验。"""
    t = text.strip().strip('"').strip("'").strip()
    if not (60 <= len(t) <= 220):
        return False, f"长度异常({len(t)})"
    for fw in ["LangGraph", "AutoGen", "CrewAI", "LlamaIndex"]:
        if fw in t:
            return False, f"框架名越界:{fw}"
    if re.search(r"(落地过|主导|精通).{0,6}RAG|RAG.{0,6}(落地过|主导|精通)", t):
        return False, "RAG 越界表述"
    for bad in ["UiPath", "UiBot", "微调", "模型训练"]:
        if bad in t:
            return False, f"禁止词:{bad}"
    stripped = re.sub(r"7\s*年(?:的)?(?:工作)?经验?", "", t)   # 仅豁免"7年经验"口径
    if re.search(r"一年半|1\.5|近\s*\d+\s*年|[1-6８-９]\s*年|两\s*年|三\s*年|四\s*年|五\s*年|六\s*年|半年", stripped):
        return False, "出现7年以外的工作时长表述"
    for c in ["飞书深诺", "昱星文化", "神鹿", "丁香园", "米臣"]:
        if c in t:
            return False, f"泄露公司名:{c}"
    if any(x in t for x in ["😊", "🚀", "👍"]):
        return False, "含表情"
    return True, t


def gen_greeting(job_name, brand, jd_text, direction="agent", timeout=60, avoid=None):
    """按 JD 生成招呼语。成功返回文本；失败返回 None（调用方回退固定模板）。

    avoid: 本批次已发送的招呼语列表（2026-10-12 新增）。同批多岗若都用同一
    素材总括开头会高度雷同，故把已用文案注入 prompt 要求换句式换选材。"""
    key = read_qwen_key()
    if not key:
        return None
    user_prompt = (
        f"【岗位名】{job_name}\n【公司】{brand}\n【方向】{'Agent/大模型应用' if direction == 'agent' else 'Python 后端/工程'}\n\n"
        f"【JD 原文】\n{(jd_text or '')[:1800]}"
    )
    if avoid:
        recent = avoid[-8:]
        user_prompt += (
            "\n\n【已用过的招呼语（本批其他岗位）】\n"
            + "\n---\n".join(recent)
            + "\n\n要求：开头句式、选材组合、结尾邀请都必须与上面任何一条明显不同；"
              "禁止使用与任何一条相同的句子（≥8字连续重复即算相同）；"
              "优先挑选上面尚未用到的素材条目。"
        )
    payload = {
        "model": QWEN_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "enable_thinking": False,
        "temperature": 1.0,
    }
    try:
        req = urllib.request.Request(
            QWEN_ENDPOINT,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": "Bearer " + key},
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            d = json.loads(resp.read().decode("utf-8"))
        text = d.get("choices", [{}])[0].get("message", {}).get("content", "")
        ok, res = _sanitize(text, job_name)
        if not ok:
            print(f"  [gen_greeting] 校验不过: {res}", flush=True)
            return None
        return res
    except Exception as e:
        print(f"  [gen_greeting] API 异常: {type(e).__name__} {e}", flush=True)
        return None


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", required=True)
    ap.add_argument("--brand", default="某公司")
    ap.add_argument("--jd-file", required=True)
    ap.add_argument("--direction", default="agent", choices=["agent", "python"])
    a = ap.parse_args()
    jd = open(a.jd_file, encoding="utf-8").read()
    r = gen_greeting(a.job, a.brand, jd, a.direction)
    print("=" * 40)
    print(r if r else "生成失败（将回退固定模板）")
    print("=" * 40)
    print(f"长度: {len(r) if r else 0}")