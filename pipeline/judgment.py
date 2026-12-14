# -*- coding: utf-8 -*-
"""
头条判断：生成 + 三道检查

设计前提：
  · 判断只能给「当天第一条」，因为只有它值得读原文；
  · 机器能可靠提取的是事实（金额/阶段/入组/日期），不是观点；
  · 一句判断必须过三道检查，过不了就不显示 —— 空着是诚实的，套话是骗人的。

三种来源，按优先级：
  1. 环境变量配了模型（OpenAI 兼容接口）→ 现场生成
  2. judgments/YYYY-MM-DD.json 里有 → 直接用（人写的，或从任意聊天窗口粘过来的）
  3. 都没有 → 返回 None，页面不显示
"""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE_DIR = os.path.join(HERE, "judgments")

# ---- 套话黑名单：出现即拒 ----
BANNED = [
    "值得关注", "影响深远", "标志着", "竞争在", "趋势", "值得期待", "未来可期",
    "拭目以待", "意义重大", "不可忽视", "引发关注", "备受瞩目", "或将", "有望",
    "需要判断", "值得思考", "的一个重要", "赛道", "风口",
    # English boilerplate
    "worth watching", "significant", "game-changing", "game changer", "landscape",
    "highlights the importance", "underscores", "paves the way", "remains to be seen",
    "only time will tell", "paradigm shift", "raises questions",
]
# 必须带一个「判断动作」，否则只是复述
JUDGE_MARK = ["如果", "除非", "意味着", "说明", "取决于", "关键", "风险", "前提",
              "真正的", "但", "问题", "代价", "赌", "换来的",
              # English
              "if ", "unless", "means", "depends", "the risk", "but ", "only if",
              "whether", "the question", "which caps", "because"]


def find_specific(text, item):
    """替换测试：句子里必须出现本条独有的东西（数字 / 主体 / 阶段）。"""
    hits = []
    if re.search(r"\$\s?[\d.]+|\d+(\.\d+)?\s?(亿|万|million|billion|B|M)", text):
        hits.append("金额")
    # 标题里的大写实体（公司 / 产品）
    ents = set(re.findall(r"\b[A-Z][A-Za-z0-9\-]{2,}\b", item.get("title", "")))
    ents -= {"The", "And", "For", "With", "After", "From", "This", "That"}
    for e in ents:
        if e.lower() in text.lower():
            hits.append(f"实体:{e}")
            break
    if re.search(r"III|II|I 期|phase\s?[123]", text, re.I):
        hits.append("阶段")
    if re.search(r"\d+\s?(亿|million|billion|人|patients|participants)", text):
        hits.append("数量")
    return hits


def lint(text, item):
    """返回 (是否通过, 原因列表)。三道检查 + 长度 + 套话。"""
    reasons = []
    if not text:
        return False, ["空"]
    n = len(text)
    # 中文按 90 字、英文按 180 字符 —— 同一个意思，字符数差一倍
    ascii_ratio = sum(1 for c in text if ord(c) < 128) / max(1, n)
    limit = 180 if ascii_ratio > 0.6 else 90
    if n < 18:
        reasons.append(f"too short({n})")
    if n > limit:
        reasons.append(f"too long({n}>{limit})")
    for b in BANNED:
        if b in text:
            reasons.append(f"套话:{b}")
    if not re.search(r"\d", text) and not find_specific(text, item):
        reasons.append("无数字且无实体")
    sp = find_specific(text, item)
    if not sp:
        reasons.append("无可替换要素")
    if not any(m in text for m in JUDGE_MARK):
        reasons.append("无判断动作")
    return (not reasons), reasons


PROMPT = """You are a senior editor covering technology and biotech. Write ONE sentence of judgment about the story below. Maximum 30 words. Write in English.

Headline: {title}
Summary: {desc}

Rules (all required):
1. Name something specific to this story: a number, a company, a phase, a dollar figure.
2. Contain a judgment move: if / unless / means / depends on / the risk is / only if / but.
3. No boilerplate: avoid "worth watching", "significant", "game-changing", "landscape".
4. Output the sentence only. No quotes, no explanation.

Self-check: paste the sentence under a different story in the same category. If it still reads true, rewrite it.
"""


def call_model(item, timeout=45):
    base = os.environ.get("JUDGE_API_BASE", "").rstrip("/")
    key = os.environ.get("JUDGE_API_KEY", "")
    model = os.environ.get("JUDGE_MODEL", "")
    if not (base and model):
        return None
    import urllib.request
    body = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": PROMPT.format(
            title=item.get("title", ""), desc=item.get("desc", "")[:400])}],
        "temperature": 0.3,
        "max_tokens": 160,
    }).encode()
    req = urllib.request.Request(
        base + "/chat/completions", data=body,
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {key}"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read())
        return data["choices"][0]["message"]["content"].strip().strip('"“”')
    except Exception as e:
        print("  模型调用失败:", str(e)[:70])
        return None


def load_cache(date):
    p = os.path.join(CACHE_DIR, f"{date}.json")
    if not os.path.exists(p):
        return {}
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def get_judgment(item, date):
    """返回 (句子 or None, 来源 or None, 检查记录)。"""
    text = None
    src = None

    cache = load_cache(date)
    if item["link"] in cache:
        text, src = cache[item["link"]].get("text"), cache[item["link"]].get("by", "cache")

    if not text:
        text = call_model(item)
        src = "model" if text else None

    ok, reasons = lint(text or "", item)
    if not ok:
        if text:
            print(f"  判断未通过检查（{src}）：{reasons}")
        return None, None, reasons
    return text, src, []
