#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
opening_audit.py — 前 N 章“黄金开篇”深拆（deep_dive.py opening scan）

定位：不是只统计前 10 章写了什么，而是回答三个问题：
1. 读者为什么会一章接一章点下去？（钩子链 / 情绪债 / 回报节奏）
2. 作者用了哪些可迁移的写作手法？（章末钩子、开场、信息控制、人物处境）
3. 哪些地方可能劝退？仿写时哪些能学、哪些不能照搬？

自动层只做规则线索与指标画像，不冒充文学裁判；人工章节卡（cards.json）
用于补充“读者问题、下一章点击理由、手法、伏笔回收、风险”。
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import book_scan as bs
import style_forge as sf

VERSION = "2.7"
DEFAULT_CHAPTERS = 10
DISCLAIMER = (
    "开篇自动诊断是基于章末关键词、回报词、信息词、对白/句长/段落、对话与心理词表等规则线索的体检，"
    "不是文学价值裁判，也不能证明章节一定好看或不好看；人工章节卡与原文复核才是主结论。"
)

# v2.7 对白专项：引号内文本、对白提示词、问/叹/省略比例、对白段占比。
SPEECH_VERBS = ["说道", "说", "道", "问", "答", "喊", "叫", "笑", "骂", "吼", "嘀咕",
                "开口", "回答", "反问", "追问", "解释", "补充", "沉声", "冷声", "低声",
                "轻声", "喃喃", "哑着嗓子"]

# v2.7 心理专项：词表只做“心理纹理”线索，命中可重叠；不是心理诊断。
PSY_INNER_WORDS = ["心想", "心里", "心中", "暗想", "暗道", "想着", "问自己",
                   "脑海里", "脑中", "心里想", "心底"]
PSY_COGNITION_WORDS = ["觉得", "认为", "明白", "意识到", "知道", "发现", "猜测", "怀疑",
                       "判断", "回忆", "想起", "记得", "忘了"]
PSY_MOTIVE_WORDS = ["想要", "决定", "必须", "不能让", "一定要", "打算", "准备", "发誓",
                    "希望", "要救", "要报", "娶媳妇"]
PSY_BODY_WORDS = ["心跳", "脸红", "脸热", "手抖", "发抖", "咬牙", "攥紧", "后背发凉",
                  "头皮发麻", "喉咙发干", "呼吸", "冷汗", "腿软", "眼眶红", "鼻子一酸",
                  "浑身一颤", "脸色"]
PSY_DIRECT_EMOTION_WORDS = ["愤怒", "震惊", "害怕", "恐惧", "紧张", "兴奋", "激动", "开心",
                            "高兴", "难过", "伤心", "痛苦", "绝望", "委屈", "尴尬", "愧疚",
                            "心虚", "欣慰", "感动", "生气", "恼火", "不安", "焦虑", "失落",
                            "惊讶"]
PSY_EMOTION_TYPES: Dict[str, List[str]] = {
    "喜": ["开心", "高兴", "笑", "欣喜", "兴奋", "激动", "满意", "舒服", "温暖", "甜"],
    "怒": ["怒", "生气", "愤怒", "恼火", "咬牙", "恨", "火大", "骂"],
    "哀": ["伤心", "难过", "悲伤", "哭", "泪", "心酸", "痛苦", "绝望", "委屈"],
    "惧": ["害怕", "怕", "恐惧", "发抖", "紧张", "不安", "担心", "慌"],
    "惊": ["震惊", "惊", "愣", "呆住", "不敢置信", "吃惊", "意外"],
    "羞": ["脸红", "羞", "尴尬", "不好意思", "愧疚", "惭愧", "丢脸"],
    "焦虑": ["焦虑", "着急", "急", "压力", "喘不过气", "来不及", "担心"],
    "期待": ["希望", "期待", "盼", "等着", "想要", "一定要", "决定"],
}

# 章末钩子规则：从上到下优先级；同一结尾命中多个标签时，强度 +1（封顶 5）。
HOOK_RULES: List[Tuple[str, int, List[str]]] = [
    ("悬念/疑问", 5, ["？", "?", "究竟", "到底", "为什么", "谁", "难道", "秘密", "真相",
                     "身后", "脚步声", "门外", "敲门", "电话", "不知"]),
    ("危机/绝境", 5, ["死", "杀", "血", "追", "逃", "坠", "崖", "救", "危险", "打", "砸",
                     "报警", "断了", "掉下", "逼"]),
    ("反转/意外", 4, ["竟然", "居然", "没想到", "原来", "不料", "偏偏"]),
    ("情感/牵挂", 4, ["拉住了", "手", "吻", "脸红", "失眠", "想你", "喜欢", "担心", "怕",
                     "哭", "笑", "声音温柔", "手术费", "家里人", "爸", "妈", "老婆",
                     "孩子", "还没来得及"]),
    ("新目标/行动", 3, ["明天", "今晚", "准备", "决定", "要去", "出发", "上山", "下山",
                        "回村", "找", "带我去", "采药", "车站", "汽车站", "攀爬"]),
    ("对白", 3, ["“", "”", "「", "」"]),
    ("留白/未完成", 3, ["…", "...", "——"]),
    ("推进/动作", 2, []),
]

# 回报线索：不是“文学上的爽点鉴定”，只是帮人快速定位“这章给了什么”。
PAYOFF_RULES: Dict[str, List[str]] = {
    "金手指/资源": ["得传承", "传承", "丹药", "药材", "功法", "秘籍", "宝物", "系统"],
    "能力/治愈": ["痊愈", "治好了", "真好了", "能动了", "抬起来", "抬腿", "一拳能", "一拳打",
                  "一拳裂", "跳起", "跳了", "跳上", "三流", "二流", "突破", "淬体", "神了",
                  "奇迹", "好多了", "不疼了", "妙手回春", "站了起来", "能站能走", "能下地",
                  "气色红润"],
    "金钱/交易": ["入账", "转账", "余额", "进账", "赚钱"],
    "关系/情感": ["拉住了", "吻了上去", "脸红", "眼眶红", "失眠", "想你",
                  "担心你", "哭", "抱住"],
    "地位/认可": ["高人", "拜你为师", "专家", "全村", "传遍全村", "炸开", "老泪纵横"],
    "复仇/对抗": ["报仇", "等着瞧", "后悔", "求饶", "跪下", "不放过"],
}

INFO_WORDS = ["原来", "其实", "得知", "介绍", "记载", "脑海", "记忆", "境界", "分为",
              "叫做", "据说", "说明", "解释", "传承", "功法", "医书", "口诀", "心法"]

CONFLICT_WORDS = ["追", "打", "杀", "砸", "逼", "骂", "滚", "威胁", "报警", "死", "血",
                  "抓", "逃", "摔", "崖", "拳", "酒瓶", "踹", "踢", "拽", "动手", "被打", "打倒"]

EMPATHY_THEMES: Dict[str, List[str]] = {
    "亲情/救命钱": ["大伯", "手术", "手术费", "住院", "救命", "医药费"],
    "穷困/底层": ["司机", "打工", "工资", "没钱", "穷", "村里", "乡下"],
    "羞辱/尊严": ["看不起", "欺负", "羞辱", "穷鬼", "土包子", "窝囊", "废物"],
    "危险/生存": ["坠崖", "追杀", "死", "血", "逃", "救", "危险", "摔"],
    "责任/保护": ["保护", "救", "不能让", "照顾好", "安顿", "安全", "担心"],
}

CARD_TEMPLATE: Dict[str, Any] = {
    "chapter_no": 1,
    "title": "章节标题",
    "one_line": "这一章用一句话留人的点",
    "reader_question": "读完这一章，读者最想知道的问题",
    "next_click_reason": "读者点下一章的直接理由",
    "why_keep_reading": ["理由 1", "理由 2", "理由 3"],
    "beats": [
        {"beat": 1, "event": "发生了什么", "function": "钩子/危机/回报/推进/伏笔"}
    ],
    "techniques": [
        {"name": "手法名", "how": "怎么用的", "evidence": "≤30字原文证据"}
    ],
    "payoff": {"type": "金手指/治愈/金钱/关系/认可/复仇/无", "text": "", "strength": "high|mid|low"},
    "ending_hook": {"type": "悬念/危机/反转/情感/新目标/对白/留白/推进", "text": "≤30字", "why": "为什么有效"},
    "open_loops": [
        {"question": "本章抛出的悬念", "status": "paid|partial|open", "payoff_chapter": 3}
    ],
    "info_control": {"new": "本章新给的信息", "withheld": "本章故意不给的信息"},
    "risk": "可能劝退点（没有填“无”）",
    "scores": {"hook": 1, "payoff": 1, "empathy": 1, "immersion": 1},
    "notes": "",
}


def safe_console(text: str = "") -> None:
    try:
        print(text)
    except UnicodeEncodeError:
        enc = getattr(sys.stdout, "encoding", None) or "utf-8"
        print(text.encode("utf-8", errors="replace").decode(enc, errors="replace"))


def _pct(x: float) -> str:
    return f"{float(x) * 100:.1f}%"


def _num(x: Any, nd: int = 1) -> str:
    try:
        return f"{float(x):.{nd}f}"
    except (TypeError, ValueError):
        return "—"


def _esc(x: Any) -> str:
    return html.escape(str(x if x is not None else ""), quote=True)


def _norm_ws(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


def _clip(text: str, n: int = 120) -> str:
    s = _norm_ws(text)
    return s if len(s) <= n else s[: n - 1] + "…"


def _clean_title(title: str) -> str:
    """去掉章节标题里重复的“第N章”前缀，显示时统一用 `第 N 章　标题`。"""
    raw = str(title or "").strip()
    s = re.sub(r"^第\s*\d+\s*章[\s　:：\-—]*", "", raw).strip()
    return s or raw


def _snippet_at(text: str, pos: int, kw: str, radius: int = 14, cap: int = 30) -> str:
    a = max(0, pos - radius)
    b = min(len(text), pos + len(kw) + radius)
    s = _norm_ws(text[a:b]).replace("\n", " ")
    return s if len(s) <= cap else s[: cap - 1] + "…"


def _first_para(text: str) -> str:
    paras = sf.split_paragraphs(text)
    return paras[0] if paras else ""


def _opening_snippet(text: str, n: int = 140) -> str:
    paras = sf.split_paragraphs(text)
    if not paras:
        return ""
    out = paras[0]
    i = 1
    while len(out) < 70 and i < len(paras):
        out += " " + paras[i]
        i += 1
    return _clip(out, n)


def _ending_snippet(text: str, n: int = 140) -> str:
    paras = sf.split_paragraphs(text)
    if not paras:
        return ""
    out = paras[-1]
    if len(out) < 40 and len(paras) >= 2:
        out = paras[-2] + " " + out
    return _clip(out, n)


def _ending_para(text: str) -> str:
    paras = sf.split_paragraphs(text)
    return paras[-1] if paras else ""


def classify_hook(text: str) -> Dict[str, Any]:
    last = _ending_para(text)
    tail = _clip(last, 160) if last else ""
    tags: List[str] = []
    raw_tags: List[str] = []
    for name, _weight, words in HOOK_RULES:
        if not words:
            continue
        if any(w in tail for w in words):
            tags.append(name)
            raw_tags.append(name)
    # 句末感叹/问号补充：问号已在“悬念/疑问”里；感叹在无其他标签时算情绪冲击。
    if not tags and tail.rstrip().endswith(("！", "!")):
        tags.append("情绪冲击")
    if not tags:
        tags.append("推进/动作")
    primary = tags[0]
    base = 2
    for name, weight, _words in HOOK_RULES:
        if name == primary:
            base = weight
            break
    if primary == "情绪冲击":
        base = 3
    strength = min(5, base + (1 if len(tags) >= 2 else 0))
    return {
        "primary": primary,
        "tags": tags,
        "strength": strength,
        "evidence": _clip(tail, 80),
    }


def _find_keyword_hits(text: str, words: Sequence[str]) -> List[Tuple[str, int]]:
    hits: List[Tuple[str, int]] = []
    for kw in words:
        start = 0
        while True:
            i = text.find(kw, start)
            if i < 0:
                break
            hits.append((kw, i))
            start = i + max(1, len(kw))
    return hits


def payoff_cues(text: str) -> Dict[str, Any]:
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    total_hits = 0
    for cat, words in PAYOFF_RULES.items():
        hits = _find_keyword_hits(text, words)
        if not hits:
            continue
        total_hits += len(hits)
        # 每类保留前 2 个不同证据，避免长章刷屏
        seen_kw: set = set()
        evs: List[Dict[str, Any]] = []
        for kw, pos in hits:
            if kw in seen_kw:
                continue
            seen_kw.add(kw)
            evs.append({"keyword": kw, "evidence": _snippet_at(text, pos, kw)})
            if len(evs) >= 2:
                break
        grouped[cat] = evs
    cat_count = len(grouped)
    strength = 0
    if cat_count:
        strength = min(5, cat_count + min(2, total_hits // 3))
    return {
        "categories": list(grouped.keys()),
        "by_category": grouped,
        "total_hits": total_hits,
        "strength": strength,
    }


def info_cues(text: str) -> Dict[str, Any]:
    hits = _find_keyword_hits(text, INFO_WORDS)
    evidence: List[Dict[str, Any]] = []
    seen: set = set()
    for kw, pos in hits:
        if kw in seen:
            continue
        seen.add(kw)
        evidence.append({"keyword": kw, "evidence": _snippet_at(text, pos, kw)})
        if len(evidence) >= 4:
            break
    chars = max(1, len(text))
    return {
        "count": len(hits),
        "per_1000": round(len(hits) * 1000.0 / chars, 2),
        "evidence": evidence,
    }


def conflict_cues(text: str) -> Dict[str, Any]:
    hits = _find_keyword_hits(text, CONFLICT_WORDS)
    chars = max(1, len(text))
    return {
        "count": len(hits),
        "per_1000": round(len(hits) * 1000.0 / chars, 2),
    }


def empathy_themes(text: str) -> List[str]:
    out: List[str] = []
    for name, words in EMPATHY_THEMES.items():
        if any(w in text for w in words):
            out.append(name)
    return out


def dialogue_stats(text: str, fallback_ratio: float = 0.0) -> Dict[str, Any]:
    """引号对白专项：段数、平均句长、问/叹/省略比例、说话提示词覆盖率与对白分。"""
    spans: List[Tuple[str, int, int]] = []
    for m in re.finditer(r"“([^”\n]{1,600})”|「([^」\n]{1,600})」|『([^』\n]{1,600})』", text):
        span = next((g for g in m.groups() if g is not None), "")
        if span.strip():
            spans.append((span, m.start(), m.end()))
    chars = max(1, len(text))
    paras = sf.split_paragraphs(text)
    quote_paras = sum(1 for p in paras if any(q in p for q in ("“", "”", "「", "」", "『", "』")))
    total_span_chars = sum(len(s) for s, _, _ in spans)
    q_count = sum(1 for s, _, _ in spans if "？" in s or "?" in s)
    e_count = sum(1 for s, _, _ in spans if "！" in s or "!" in s)
    el_count = sum(1 for s, _, _ in spans if "…" in s or "..." in s)
    tagged = 0
    for _s, start, end in spans:
        around = text[max(0, start - 20): min(len(text), end + 20)]
        if any(v in around for v in SPEECH_VERBS):
            tagged += 1
    n = len(spans)
    ratio = round(total_span_chars / chars, 4) if n else round(float(fallback_ratio or 0.0), 4)
    mean_span = round(total_span_chars / n, 1) if n else 0.0
    # 对白健康度：只作线索；高对白不代表好，低对白不一定坏。
    score = 20
    if ratio >= 0.20:
        score = 65
    elif ratio >= 0.10:
        score = 50
    elif ratio > 0:
        score = 35
    if n >= 3:
        score += 10
    if mean_span and 6 <= mean_span <= 30:
        score += 10
    if n and tagged / n >= 0.4:
        score += 10
    if ratio > 0.65:
        score -= 10
    score = max(0, min(100, score))
    return {
        "spans": n,
        "chars": total_span_chars,
        "quote_ratio": round(total_span_chars / chars, 4),
        "ratio": ratio,
        "span_mean_chars": mean_span,
        "span_max_chars": max((len(s) for s, _, _ in spans), default=0),
        "questions": q_count,
        "question_ratio": round(q_count / n, 4) if n else 0.0,
        "exclamations": e_count,
        "exclamation_ratio": round(e_count / n, 4) if n else 0.0,
        "ellipsis": el_count,
        "ellipsis_ratio": round(el_count / n, 4) if n else 0.0,
        "tagged_spans": tagged,
        "cue_ratio": round(tagged / n, 4) if n else 0.0,
        "dialogue_paragraph_ratio": round(quote_paras / max(1, len(paras)), 4) if paras else 0.0,
        "score": score,
    }


def psychology_stats(text: str) -> Dict[str, Any]:
    """心理纹理专项：直接情绪、身体反应、内心/认知、动机与情绪类型。"""
    chars = max(1, len(text))
    def hits(words: Sequence[str]) -> int:
        return len(_find_keyword_hits(text, words))
    inner = hits(PSY_INNER_WORDS)
    cognition = hits(PSY_COGNITION_WORDS)
    motive = hits(PSY_MOTIVE_WORDS)
    body = hits(PSY_BODY_WORDS)
    direct = hits(PSY_DIRECT_EMOTION_WORDS)
    total = inner + cognition + motive + body + direct
    def per1000(v: int) -> float:
        return round(v * 1000.0 / chars, 2)
    type_counts: Dict[str, int] = {}
    for name, words in PSY_EMOTION_TYPES.items():
        c = hits(words)
        if c:
            type_counts[name] = c
    types_sorted = sorted(type_counts.items(), key=lambda kv: (-kv[1], kv[0]))
    ext_den = body + direct
    externalization = round(body / ext_den, 3) if ext_den else None
    # 心理纹理分：类型越丰富、身体/内心/动机/认知越有，分越高；直接情绪堆砌扣分。
    score = 15 if total else 0
    score += min(25, len(type_counts) * 5)
    body_rate, inner_rate = per1000(body), per1000(inner)
    direct_rate, motive_rate, cog_rate = per1000(direct), per1000(motive), per1000(cognition)
    if body_rate >= 1.5:
        score += 20
    elif body_rate >= 0.5:
        score += 12
    elif body_rate > 0:
        score += 6
    if inner_rate >= 1.0:
        score += 15
    elif inner_rate > 0:
        score += 8
    if motive_rate >= 1.0:
        score += 10
    elif motive_rate > 0:
        score += 5
    if cog_rate >= 1.0:
        score += 10
    elif cog_rate > 0:
        score += 5
    if direct_rate > 2.0 and body_rate < 0.5:
        score -= 12
    score = max(0, min(100, score))
    return {
        "counts": {
            "inner": inner, "cognition": cognition, "motive": motive,
            "body": body, "direct_emotion": direct, "total": total,
        },
        "per_1000": {
            "inner": per1000(inner), "cognition": per1000(cognition), "motive": per1000(motive),
            "body": per1000(body), "direct_emotion": per1000(direct), "total": per1000(total),
        },
        "emotion_type_counts": type_counts,
        "emotion_types": [k for k, _ in types_sorted],
        "emotion_types_top": [{"type": k, "count": v} for k, v in types_sorted[:4]],
        "externalization_ratio": externalization,
        "score": score,
    }


def _lookup_metric(row: Optional[Dict[str, Any]], key: str, default: float = 0.0) -> float:
    if not row:
        return default
    try:
        return float(row.get(key, default) or 0.0)
    except (TypeError, ValueError):
        return default


def _rhythm_chapter_score(chars: int, slm: float, ssr: float, dlg: float, plm: float) -> int:
    s = 100
    if chars < 1500:
        s -= 15
    elif chars > 3800:
        s -= 10
    if slm > 25:
        s -= 15
    elif slm > 21:
        s -= 8
    elif 0 < slm < 9:
        s -= 8
    if dlg < 0.08:
        s -= 18
    elif dlg < 0.15:
        s -= 10
    elif dlg > 0.65:
        s -= 8
    if plm > 60:
        s -= 15
    elif plm > 45:
        s -= 7
    if 0 < ssr < 0.25:
        s -= 8
    return max(0, min(100, s))


def chapter_auto_metrics(text: str, row: Optional[Dict[str, Any]], ch: Dict[str, Any]) -> Dict[str, Any]:
    chars = int(_lookup_metric(row, "chars", len(text)) or len(text))
    dlg = _lookup_metric(row, "dialogue_ratio")
    slm = _lookup_metric(row, "sentence_len_mean")
    ssr = _lookup_metric(row, "short_sentence_ratio")
    plm = _lookup_metric(row, "paragraph_len_mean")
    if row is None:
        # book-map 缺章时兜底；尽量不让扫描中断
        m = sf.compute_metrics(text, {})
        chars = int(m.get("chars") or len(text))
        dlg = float(m.get("dialogue_ratio") or 0.0)
        slm = float(m.get("sentence_len_mean") or 0.0)
        ssr = float(m.get("short_sentence_ratio") or 0.0)
        plm = float(m.get("paragraph_len_mean") or 0.0)
    hook = classify_hook(text)
    pay = payoff_cues(text)
    info = info_cues(text)
    conf = conflict_cues(text)
    themes = empathy_themes(text)
    dialogue = dialogue_stats(text, dlg)
    psychology = psychology_stats(text)
    info_density = info["per_1000"]
    info_flag = bool(dlg < 0.14 and chars >= 1500 and info_density >= 3.0)
    risks: List[str] = []
    if dlg < 0.12 and chars >= 1500:
        risks.append("低对白：偏叙述/说明，手机阅读容易累，检查是否说明过多")
    if info_flag:
        risks.append("设定/信息密度偏高：设定说明章，建议拆进动作或对白")
    if hook["strength"] <= 2:
        risks.append("章末钩子偏弱：下一章点击动力不足")
    if plm > 55:
        risks.append("段落偏长：手机端容易形成文字墙")
    if slm > 24:
        risks.append("长句偏多：阅读阻力偏高")
    if _lookup_metric(row, "emotion_label_per_1000") > 1.5:
        risks.append("情绪标签偏多：把“愤怒/震惊”改写成动作或反应")
    if _lookup_metric(row, "cliche_per_1000") > 1.2:
        risks.append("套路短语偏密：注意“脸色一沉/眼中闪过”等套话")
    if pay["strength"] == 0 and hook["strength"] <= 2:
        risks.append("本章缺少明确回报/钩子：可能成为弃书点")
    if dialogue["spans"] == 0 and chars >= 1500:
        risks.append("对话专项：全章没有引号对白，叙述/说明全靠旁白推")
    if dialogue["spans"] >= 3 and dialogue["cue_ratio"] < 0.2:
        risks.append("对话专项：对白提示词少，连续引号句容易分不清谁在说")
    if psychology["counts"]["total"] == 0 and chars >= 1500:
        risks.append("心理专项：几乎没有内心/判断/身体反应线索，人物容易像工具人")
    if (psychology["per_1000"]["direct_emotion"] > 2.0 and
            psychology["per_1000"]["body"] < 0.5):
        risks.append("心理专项：直接情绪词偏多、身体/动作反应偏少，情绪靠“说”不靠“演”")

    rhythm = _rhythm_chapter_score(chars, slm, ssr, dlg, plm)
    momentum = max(20, min(100, round(40 + conf["per_1000"] * 5 + (hook["strength"] - 3) * 6)))
    info_score = 100
    if info_density > 8:
        info_score -= 25
    elif info_density > 5:
        info_score -= 15
    elif info_density > 3:
        info_score -= 8
    if dlg < 0.12 and chars >= 1500:
        info_score -= 12
    if info_flag:
        info_score -= 10
    info_score = max(0, min(100, info_score))

    return {
        "chapter_no": ch["chapter_no"],
        "title": _clean_title(ch["title"]),
        "raw_title": ch["title"],
        "chars": chars,
        "metrics": {
            "paragraphs": int(_lookup_metric(row, "paragraphs")),
            "sentence_len_mean": round(slm, 2),
            "short_sentence_ratio": round(ssr, 4),
            "paragraph_len_mean": round(plm, 2),
            "dialogue_ratio": round(dlg, 4),
            "question_density": round(_lookup_metric(row, "question_density"), 2),
            "exclamation_density": round(_lookup_metric(row, "exclamation_density"), 2),
            "ellipsis_density": round(_lookup_metric(row, "ellipsis_density"), 2),
            "emotion_label_per_1000": round(_lookup_metric(row, "emotion_label_per_1000"), 2),
            "cliche_per_1000": round(_lookup_metric(row, "cliche_per_1000"), 2),
            "opening_type": (row or {}).get("opening_type") or bs.opening_type(text),
            "ending_type": (row or {}).get("ending_type") or bs.ending_type(text),
        },
        "dialogue": dialogue,
        "psychology": psychology,
        "opening_snippet": _opening_snippet(text),
        "ending_snippet": _ending_snippet(text),
        "auto": {
            "hook": hook,
            "payoff": pay,
            "info": info,
            "conflict": conf,
            "empathy_themes": themes,
            "info_flag": info_flag,
            "risks": risks,
            "score": {
                "hook": round(hook["strength"] / 5.0 * 100),
                "payoff": round(pay["strength"] / 5.0 * 100),
                "empathy": len(themes) * 20,
                "info": info_score,
                "rhythm": rhythm,
                "momentum": momentum,
            },
        },
    }


def _load_cards(out_dir: Path, cards_arg: str = "") -> Tuple[Dict[int, Dict[str, Any]], str]:
    base = out_dir / "opening"
    candidates: List[Path] = []
    if cards_arg:
        candidates.append(Path(cards_arg))
    else:
        candidates.extend([base / "cards.json", base / "cards"])
    for p in candidates:
        if not p.exists():
            continue
        cards: Dict[int, Dict[str, Any]] = {}
        if p.is_file():
            try:
                data = json.loads(p.read_text(encoding="utf-8-sig"))
            except Exception as exc:
                raise ValueError(f"人工章节卡 JSON 解析失败：{p}：{exc}")
            items: List[Dict[str, Any]] = []
            if isinstance(data, dict) and isinstance(data.get("cards"), list):
                items = data["cards"]
            elif isinstance(data, list):
                items = data
            elif isinstance(data, dict):
                for k, v in data.items():
                    if isinstance(v, dict):
                        v = dict(v)
                        v.setdefault("chapter_no", k)
                        items.append(v)
            for it in items:
                if not isinstance(it, dict):
                    continue
                try:
                    no = int(it.get("chapter_no"))
                except (TypeError, ValueError):
                    continue
                cards[no] = it
            return cards, str(p)
        if p.is_dir():
            for f in sorted(p.glob("*.json")):
                try:
                    it = json.loads(f.read_text(encoding="utf-8-sig"))
                except Exception:
                    continue
                if not isinstance(it, dict):
                    continue
                no = it.get("chapter_no")
                if no is None:
                    m = re.search(r"(\d+)", f.stem)
                    no = int(m.group(1)) if m else None
                try:
                    cards[int(no)] = it
                except (TypeError, ValueError):
                    continue
            return cards, str(p)
    return {}, ""


def _manual_scores(cards: Dict[int, Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    dims = {"hook": [], "payoff": [], "empathy": [], "immersion": []}
    for no in sorted(cards):
        sc = cards[no].get("scores")
        if not isinstance(sc, dict):
            continue
        for k in dims:
            try:
                dims[k].append(float(sc.get(k)))
            except (TypeError, ValueError):
                pass
    if not all(dims[k] for k in dims):
        return None
    avg = {k: round(sum(v) / len(v), 2) for k, v in dims.items()}
    out = {k: round(v * 20, 1) for k, v in avg.items()}
    out["overall"] = round(out["hook"] * 0.3 + out["payoff"] * 0.3 + out["empathy"] * 0.2 + out["immersion"] * 0.2, 1)
    out["dimension_avg"] = avg
    return out


def _grade(score: float) -> str:
    if score >= 85:
        return "A"
    if score >= 75:
        return "B"
    if score >= 65:
        return "C"
    return "D"


def analyze_out(source: str, book_map_path: str, out_dir: str, n_chapters: int = DEFAULT_CHAPTERS,
                cards_arg: str = "") -> Dict[str, Any]:
    n_chapters = max(1, int(n_chapters or DEFAULT_CHAPTERS))
    out = Path(out_dir)
    bm_path = Path(book_map_path)
    if not bm_path.exists():
        raise FileNotFoundError(f"找不到 book-map.json：{bm_path}")
    bm = json.loads(bm_path.read_text(encoding="utf-8-sig"))
    rows = bm.get("chapters") or []
    if not isinstance(rows, list):
        raise ValueError("book-map.json 缺少 chapters 列表")
    row_by_no: Dict[int, Dict[str, Any]] = {}
    for r in rows:
        try:
            row_by_no[int(r.get("chapter_no"))] = r
        except (TypeError, ValueError):
            continue

    _files, chapters = bs.load_book([source])
    if not chapters:
        raise ValueError(f"没有从原文读到章节：{source}")
    chapters = chapters[:n_chapters]

    cards, cards_path = _load_cards(out, cards_arg)
    out_chapters: List[Dict[str, Any]] = []
    for ch in chapters:
        no = int(ch["chapter_no"])
        text = ch["text"]
        row = row_by_no.get(no)
        item = chapter_auto_metrics(text, row, ch)
        item["manual"] = cards.get(no)
        out_chapters.append(item)

    # 同一章末钩子连续 3 次，提示可能疲劳
    seq = [c["auto"]["hook"]["primary"] for c in out_chapters]
    for i in range(2, len(seq)):
        if seq[i] == seq[i - 1] == seq[i - 2]:
            c = out_chapters[i]
            msg = f"章末钩子连续 3 章同为“{seq[i]}”：换一种钩子（新人物/新威胁/情绪/反转）"
            if msg not in c["auto"]["risks"]:
                c["auto"]["risks"].append(msg)

    n = len(out_chapters) or 1
    avg = lambda xs: sum(xs) / max(1, len(xs))
    auto_hook = round(avg([c["auto"]["score"]["hook"] for c in out_chapters]), 1)
    auto_pay = round(avg([
        100.0 if c["auto"]["payoff"]["strength"] >= 2 else c["auto"]["payoff"]["strength"] / 2.0 * 100.0
        for c in out_chapters
    ]), 1)
    # 前 10 章代入感：看前 3 章命中的共情主题数，不看全篇
    early = out_chapters[:3]
    early_themes: List[str] = []
    for c in early:
        for t in c["auto"]["empathy_themes"]:
            if t not in early_themes:
                early_themes.append(t)
    auto_empathy = min(100, 20 + 14 * len(early_themes))
    auto_info = round(avg([c["auto"]["score"]["info"] for c in out_chapters]), 1)
    auto_rhythm = round(avg([c["auto"]["score"]["rhythm"] for c in out_chapters]), 1)
    auto_momentum = round(avg([c["auto"]["score"]["momentum"] for c in out_chapters]), 1)
    auto_overall = round(
        auto_hook * 0.25 + auto_pay * 0.25 + auto_empathy * 0.20 +
        auto_info * 0.10 + auto_rhythm * 0.10 + auto_momentum * 0.10, 1
    )
    auto_scores = {
        "hook": auto_hook, "payoff": auto_pay, "empathy": auto_empathy,
        "info": auto_info, "rhythm": auto_rhythm, "momentum": auto_momentum,
        "overall": auto_overall,
    }
    # v2.7 专项画像：对白 / 心理纹理（不计入综合，避免改变旧报告的可比性）
    total_chars = sum(c["chars"] for c in out_chapters) or 1
    dlg_ratios = [c["dialogue"]["ratio"] for c in out_chapters]
    dlg_mean_spans = [c["dialogue"]["span_mean_chars"] for c in out_chapters if c["dialogue"]["spans"] > 0]
    dialogue_summary = {
        "avg_ratio": round(avg(dlg_ratios), 4),
        "min_ratio": round(min(dlg_ratios), 4),
        "max_ratio": round(max(dlg_ratios), 4),
        "total_spans": sum(c["dialogue"]["spans"] for c in out_chapters),
        "avg_span_chars": round(avg(dlg_mean_spans), 1) if dlg_mean_spans else 0.0,
        "avg_question_ratio": round(avg([c["dialogue"]["question_ratio"] for c in out_chapters]), 4),
        "avg_exclamation_ratio": round(avg([c["dialogue"]["exclamation_ratio"] for c in out_chapters]), 4),
        "avg_ellipsis_ratio": round(avg([c["dialogue"]["ellipsis_ratio"] for c in out_chapters]), 4),
        "avg_cue_ratio": round(avg([c["dialogue"]["cue_ratio"] for c in out_chapters]), 4),
        "avg_paragraph_ratio": round(avg([c["dialogue"]["dialogue_paragraph_ratio"] for c in out_chapters]), 4),
        "low_chapters": [c["chapter_no"] for c in out_chapters if c["dialogue"]["ratio"] < 0.10],
        "high_chapters": [c["chapter_no"] for c in out_chapters if c["dialogue"]["ratio"] > 0.55],
        "no_dialogue_chapters": [c["chapter_no"] for c in out_chapters if c["dialogue"]["spans"] == 0],
        "low_cue_chapters": [c["chapter_no"] for c in out_chapters
                             if c["dialogue"]["spans"] >= 3 and c["dialogue"]["cue_ratio"] < 0.20],
        "score": round(avg([c["dialogue"]["score"] for c in out_chapters]), 1),
    }
    psy_totals: Counter = Counter()
    emo_totals: Counter = Counter()
    for c in out_chapters:
        for k, v in c["psychology"]["counts"].items():
            psy_totals[k] += int(v)
        for k, v in c["psychology"]["emotion_type_counts"].items():
            emo_totals[k] += int(v)
    ext_den = psy_totals["body"] + psy_totals["direct_emotion"]
    psychology_summary = {
        "total_counts": {k: int(psy_totals[k]) for k in ("inner", "cognition", "motive", "body", "direct_emotion", "total")},
        "per_1000": {k: round(psy_totals[k] * 1000.0 / total_chars, 2)
                     for k in ("inner", "cognition", "motive", "body", "direct_emotion", "total")},
        "emotion_type_totals": dict(emo_totals.most_common()),
        "emotion_types_top": [{"type": k, "count": v} for k, v in emo_totals.most_common(5)],
        "externalization_ratio": round(psy_totals["body"] / ext_den, 3) if ext_den else None,
        "thin_chapters": [c["chapter_no"] for c in out_chapters
                          if c["psychology"]["per_1000"]["total"] < 0.5 and c["chars"] >= 1500],
        "direct_heavy_chapters": [c["chapter_no"] for c in out_chapters
                                  if c["psychology"]["per_1000"]["direct_emotion"] > 2.0
                                  and c["psychology"]["per_1000"]["body"] < 0.5],
        "score": round(avg([c["psychology"]["score"] for c in out_chapters]), 1),
    }
    manual_scores = _manual_scores(cards)
    final_overall = manual_scores["overall"] if manual_scores else auto_overall

    # 钩子类型分布
    hook_dist = Counter(c["auto"]["hook"]["primary"] for c in out_chapters)
    # 伏笔/悬念链：优先人工 open_loops；否则把章末钩子当待确认线索
    loops: List[Dict[str, Any]] = []
    for c in out_chapters:
        no = c["chapter_no"]
        manual = c.get("manual") or {}
        mloops = manual.get("open_loops") if isinstance(manual.get("open_loops"), list) else None
        if mloops:
            for lp in mloops:
                if not isinstance(lp, dict):
                    continue
                loops.append({
                    "chapter_no": no,
                    "question": lp.get("question", ""),
                    "status": lp.get("status", "open"),
                    "payoff_chapter": lp.get("payoff_chapter"),
                    "source": "manual",
                })
        else:
            q = manual.get("reader_question") or f"（待人工确认）{c['auto']['hook']['evidence']}"
            loops.append({
                "chapter_no": no,
                "question": q,
                "status": "open",
                "payoff_chapter": None,
                "source": "auto",
            })

    # 手法清单（人工卡）
    tech_counter: Counter = Counter()
    tech_items: List[Dict[str, Any]] = []
    why_list: List[Dict[str, Any]] = []
    for c in out_chapters:
        manual = c.get("manual") or {}
        for t in manual.get("techniques") or []:
            if not isinstance(t, dict):
                continue
            name = t.get("name") or ""
            if not name:
                continue
            tech_counter[name] += 1
            tech_items.append({
                "chapter_no": c["chapter_no"],
                "name": name,
                "how": t.get("how", ""),
                "evidence": t.get("evidence", ""),
            })
        for w in manual.get("why_keep_reading") or []:
            if w:
                why_list.append({"chapter_no": c["chapter_no"], "reason": w})
    top_techniques = [{"name": k, "count": v} for k, v in tech_counter.most_common(15)]

    # 风险集合
    risk_items: List[Dict[str, Any]] = []
    info_chapters: List[int] = []
    weak_hook_chapters: List[int] = []
    low_dialogue_chapters: List[int] = []
    for c in out_chapters:
        no = c["chapter_no"]
        if c["auto"]["info_flag"]:
            info_chapters.append(no)
        if c["auto"]["hook"]["strength"] <= 2:
            weak_hook_chapters.append(no)
        if c["metrics"]["dialogue_ratio"] < 0.12 and c["chars"] >= 1500:
            low_dialogue_chapters.append(no)
        for r in c["auto"]["risks"]:
            risk_items.append({"chapter_no": no, "type": "auto", "text": r})
        manual = c.get("manual") or {}
        mr = manual.get("risk")
        if mr and str(mr).strip() not in ("", "无", "None"):
            risk_items.append({"chapter_no": no, "type": "manual", "text": str(mr).strip()})

    # 回报类型重复提示
    payoff_types = []
    for c in out_chapters:
        manual = c.get("manual") or {}
        pt = (manual.get("payoff") or {}).get("type") if isinstance(manual.get("payoff"), dict) else ""
        if not pt:
            cats = c["auto"]["payoff"]["categories"]
            pt = cats[0] if cats else "无"
        payoff_types.append(pt)
    payoff_dist = Counter(payoff_types)

    suggestions: List[str] = []
    if info_chapters:
        suggestions.append(
            "低对白/信息密集章（第 " + "、".join(map(str, info_chapters)) +
            " 章）：把设定拆进动作、对白或冲突里，每场只交代一条新规则，避免变成说明书。"
        )
    if weak_hook_chapters:
        suggestions.append(
            "章末钩子偏弱的章（第 " + "、".join(map(str, weak_hook_chapters)) +
            " 章）：优先补新问题、新人物、新威胁、未完成动作或关系推进，不要用总结句收尾。"
        )
    if low_dialogue_chapters:
        suggestions.append(
            "低对白章（第 " + "、".join(map(str, low_dialogue_chapters)) +
            " 章）：保留必要动作，但至少加一段有信息的对白，让读者耳朵也参与。"
        )
    if dialogue_summary["no_dialogue_chapters"]:
        suggestions.append(
            "对白专项：第 " + "、".join(map(str, dialogue_summary["no_dialogue_chapters"])) +
            " 章完全没有引号对白，考虑把关键说明改成冲突对白或自问自答。"
        )
    if dialogue_summary["low_cue_chapters"]:
        suggestions.append(
            "对白专项：第 " + "、".join(map(str, dialogue_summary["low_cue_chapters"])) +
            " 章对白提示词少，连续引号句容易分不清谁在说；补“他说/她问/低声”等动作锚点。"
        )
    if psychology_summary["thin_chapters"]:
        suggestions.append(
            "心理专项：第 " + "、".join(map(str, psychology_summary["thin_chapters"])) +
            " 章内心/判断/身体反应线索偏薄，人物动机容易像工具；至少给一个“他在怕什么/想要什么”的瞬间。"
        )
    if psychology_summary["direct_heavy_chapters"]:
        suggestions.append(
            "心理专项：第 " + "、".join(map(str, psychology_summary["direct_heavy_chapters"])) +
            " 章直接情绪词偏多、身体反应偏少；把“愤怒/震惊”改写成手抖、咬牙、呼吸停顿等可拍动作。"
        )
    if payoff_dist:
        top_pay, top_cnt = payoff_dist.most_common(1)[0]
        if top_cnt >= 4:
            suggestions.append(
                f"回报类型集中在“{top_pay}”（{top_cnt} 章）：中段换冲突类型，穿插打脸、资源争夺、情感选择或复仇推进，避免同一种爽点反复。"
            )
    if early_themes:
        suggestions.append(
            "前 3 章已建立的情绪债：" + "、".join(early_themes) +
            "；后续每 2–3 章要回收一次，不能只抛新钩子不还旧账。"
        )
    if manual_scores:
        suggestions.append(
            "人工复核分与自动分一起看：自动分看结构，人工分看“为什么愿意追”；修改时先补最低维，不要只刷指标。"
        )
    suggestions.extend([
        "开篇三章先写清“主角缺什么/被谁看不起/突然得到什么”，再进日常；金手指规则一次只放一条，用行动验证。",
        "章末钩子轮换使用：动作/危机、情绪/关系、新目标、悬念、反转；连续同型会疲劳。",
        "仿写只迁移结构（钩子位置、回报节奏、情绪债、信息控制），不照搬人物关系、桥段、专有名词和原文句子。",
        "医疗、中医、法律、工程等硬知识只当小说设定用；涉及真实专业结论要查资料或问从业者，不能把桥段当现实。",
        "多女性/暧昧线要提前确认平台标签与读者预期；给女性角色自己的目标、代价和选择，避免只做奖励。",
    ])

    # 可迁移配方（按章列出自动/人工的钩子+回报）
    recipe: List[Dict[str, Any]] = []
    for c in out_chapters:
        manual = c.get("manual") or {}
        hook = manual.get("ending_hook") if isinstance(manual.get("ending_hook"), dict) else {}
        pay = manual.get("payoff") if isinstance(manual.get("payoff"), dict) else {}
        recipe.append({
            "chapter_no": c["chapter_no"],
            "title": c["title"],
            "hook_type": hook.get("type") or c["auto"]["hook"]["primary"],
            "payoff_type": pay.get("type") or (c["auto"]["payoff"]["categories"][0] if c["auto"]["payoff"]["categories"] else "无"),
            "beat": manual.get("one_line") or "",
            "reader_question": manual.get("reader_question") or "",
        })

    # 结论句（数据驱动，避免假大空）
    top_hooks = "、".join(f"{k}×{v}" for k, v in hook_dist.most_common(3)) or "—"
    payoff_cov = sum(1 for c in out_chapters if c["auto"]["payoff"]["strength"] >= 2 or
                     (isinstance((c.get("manual") or {}).get("payoff"), dict) and
                      (c["manual"]["payoff"].get("type") not in (None, "", "无"))))
    payoff_cov_pct = round(payoff_cov * 100.0 / n)
    verdict = (
        f"前 {n} 章里，章末钩子以 {top_hooks} 为主；{payoff_cov_pct}% 的章节能找到可感知的回报线索。"
        f"自动体检 {auto_overall} 分（{_grade(auto_overall)}），"
        + (f"人工复核 {manual_scores['overall']} 分（{_grade(manual_scores['overall'])}）。" if manual_scores else "尚无人工复核。")
        + f" 对白平均 {_pct(dialogue_summary['avg_ratio'])}，心理纹理专项 {psychology_summary['score']}/100（专项分不计综合）。"
        + " 真正的追读力来自“情绪债 + 小步兑现 + 章末新问题”三件事同时转。"
    )

    report: Dict[str, Any] = {
        "generated_at": sf.now_bj(),
        "tool": "opening_audit.py",
        "version": VERSION,
        "disclaimer": DISCLAIMER,
        "book": bm.get("label") or bm.get("book") or Path(source).stem,
        "source": str(Path(source)),
        "book_map": str(bm_path),
        "chapters_requested": n_chapters,
        "chapters_found": n,
        "manual_cards": len(cards),
        "manual_cards_path": cards_path,
        "verdict": verdict,
        "score": {
            "auto": auto_scores,
            "manual": manual_scores,
            "special": {
                "dialogue": dialogue_summary["score"],
                "psychology": psychology_summary["score"],
                "note": "专项分不计入综合，只作对白/心理结构画像；不要用专项分替代人工阅读。",
            },
            "final": final_overall,
            "grade": _grade(final_overall),
        },
        "summary": {
            "hook_distribution": dict(hook_dist),
            "payoff_distribution": dict(payoff_dist),
            "payoff_coverage_pct": payoff_cov_pct,
            "info_chapters": info_chapters,
            "weak_hook_chapters": weak_hook_chapters,
            "low_dialogue_chapters": low_dialogue_chapters,
            "early_empathy_themes": early_themes,
            "top_techniques": top_techniques,
            "risk_count": len(risk_items),
            "dialogue": dialogue_summary,
            "psychology": psychology_summary,
        },
        "chapters": out_chapters,
        "loops": loops,
        "techniques": tech_items,
        "why_keep_reading": why_list,
        "risks": risk_items,
        "suggestions": suggestions,
        "recipe": recipe,
    }
    return report


def _score_text(rep: Dict[str, Any]) -> str:
    sc = rep["score"]
    a, m = sc["auto"], sc.get("manual")
    lines = [
        f"- 综合体检：**{sc['final']} 分（{sc['grade']}）**"
        + (f"（人工复核 {m['overall']}）" if m else "（自动规则分，未人工复核）"),
        f"- 自动六维：钩子 {a['hook']} / 回报 {a['payoff']} / 代入 {a['empathy']} / 信息控制 {a['info']} / 节奏 {a['rhythm']} / 推进 {a['momentum']}",
    ]
    if m:
        lines.append(
            f"- 人工四维：钩子 {m['hook']} / 回报 {m['payoff']} / 共情 {m['empathy']} / 沉浸 {m['immersion']}"
        )
    sp = sc.get("special") or {}
    if sp:
        lines.append(
            f"- 专项画像（不计综合）：对白 {sp.get('dialogue')} / 心理纹理 {sp.get('psychology')}；"
            "专项分只做结构线索，不替代人工阅读。"
        )
    return "\n".join(lines)


def render_md(rep: Dict[str, Any]) -> str:
    lines: List[str] = []
    lines.append(f"# 《{rep['book']}》前 {rep['chapters_found']} 章开篇深拆")
    lines.append("")
    lines.append(f"> 生成时间：{rep['generated_at']} ｜ 工具：opening_audit.py v{rep['version']} ｜ 人工章节卡：{rep['manual_cards']} 张")
    lines.append(f"> {rep['disclaimer']}")
    lines.append("")
    lines.append("## 一句话结论")
    lines.append("")
    lines.append(rep["verdict"])
    lines.append("")
    lines.append("## 体检分")
    lines.append("")
    lines.append(_score_text(rep))
    lines.append("")
    dsum = rep["summary"].get("dialogue") or {}
    psum = rep["summary"].get("psychology") or {}
    lines.append("## 对白与心理专项（v2.7）")
    lines.append("")
    if dsum:
        lines.append(
            f"- **对白专项**：平均对白占比 {_pct(dsum.get('avg_ratio', 0))}"
            f"（区间 {_pct(dsum.get('min_ratio', 0))}–{_pct(dsum.get('max_ratio', 0))}），"
            f"引号对白 {dsum.get('total_spans', 0)} 段，平均每段 {_num(dsum.get('avg_span_chars', 0))} 字；"
            f"问句 {_pct(dsum.get('avg_question_ratio', 0))}、感叹 {_pct(dsum.get('avg_exclamation_ratio', 0))}、"
            f"省略 {_pct(dsum.get('avg_ellipsis_ratio', 0))}，提示词覆盖 {_pct(dsum.get('avg_cue_ratio', 0))}；"
            f"专项分 **{dsum.get('score', '—')}**（不计综合）。"
        )
    if psum:
        per = psum.get("per_1000") or {}
        top_emo = "、".join(f"{x['type']}×{x['count']}" for x in (psum.get("emotion_types_top") or [])[:3]) or "—"
        lines.append(
            f"- **心理专项**：心理线索 {per.get('total', 0)}/千字；直接情绪 {per.get('direct_emotion', 0)}、"
            f"身体反应 {per.get('body', 0)}、内心 {per.get('inner', 0)}、认知 {per.get('cognition', 0)}、"
            f"动机 {per.get('motive', 0)}；主导情绪 {top_emo}；"
            f"外化比 {_num(psum.get('externalization_ratio'))}；专项分 **{psum.get('score', '—')}**（不计综合）。"
        )
    lines.append("")
    lines.append("### 对白逐章统计")
    lines.append("")
    lines.append("| 章 | 对白占比 | 引号段 | 平均段长 | 问句 | 感叹 | 省略 | 提示词覆盖 | 对白段占比 | 对白分 |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for c in rep["chapters"]:
        d = c["dialogue"]
        lines.append(
            f"| {c['chapter_no']} | {_pct(d['ratio'])} | {d['spans']} | {_num(d['span_mean_chars'])} | "
            f"{_pct(d['question_ratio'])} | {_pct(d['exclamation_ratio'])} | {_pct(d['ellipsis_ratio'])} | "
            f"{_pct(d['cue_ratio'])} | {_pct(d['dialogue_paragraph_ratio'])} | {d['score']} |"
        )
    lines.append("")
    lines.append("### 心理逐章统计")
    lines.append("")
    lines.append("| 章 | 心理线索/千字 | 直接情绪 | 身体反应 | 内心 | 认知 | 动机 | 主导情绪 | 外化比 | 心理分 |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---|---:|---:|")
    for c in rep["chapters"]:
        p = c["psychology"]
        per = p["per_1000"]
        top = "、".join(f"{x['type']}×{x['count']}" for x in (p.get("emotion_types_top") or [])[:3]) or "—"
        lines.append(
            f"| {c['chapter_no']} | {_num(per['total'])} | {_num(per['direct_emotion'])} | {_num(per['body'])} | "
            f"{_num(per['inner'])} | {_num(per['cognition'])} | {_num(per['motive'])} | {top} | "
            f"{_num(p['externalization_ratio'])} | {p['score']} |"
        )
    lines.append("")
    lines.append("> 口径：对白/心理词表命中可重叠，只做“纹理线索”；心理分高不等于人物立体，分低也不等于一定难看，需结合原文复核。")
    lines.append("")
    lines.append("## 前 10 章总表")
    lines.append("")
    lines.append("| 章 | 标题 | 字数 | 对白 | 句长 | 章末钩子 | 强度 | 回报线索 | 人工一句话 | 风险 |")
    lines.append("|---|---|---:|---:|---:|---|---:|---|---|---|")
    for c in rep["chapters"]:
        m = c.get("manual") or {}
        a = c["auto"]
        hook = a["hook"]["primary"]
        pay = "、".join(a["payoff"]["categories"]) or "—"
        one = str(m.get("one_line") or "—").replace("|", "／")
        risk = "；".join(a["risks"]) if a["risks"] else "—"
        risk = risk.replace("|", "／")
        lines.append(
            f"| {c['chapter_no']} | {c['title']} | {c['chars']} | {_pct(c['metrics']['dialogue_ratio'])} | "
            f"{_num(c['metrics']['sentence_len_mean'])} | {hook} | {a['hook']['strength']} | {pay} | {one} | {risk} |"
        )
    lines.append("")
    lines.append("## 逐章深拆")
    lines.append("")
    for c in rep["chapters"]:
        a = c["auto"]
        m = c.get("manual") or {}
        lines.append(f"### 第 {c['chapter_no']} 章　{c['title']}")
        lines.append("")
        if m.get("one_line"):
            lines.append(f"- **一句话**：{m['one_line']}")
        if m.get("reader_question"):
            lines.append(f"- **读者问题**：{m['reader_question']}")
        if m.get("next_click_reason"):
            lines.append(f"- **点下一章的理由**：{m['next_click_reason']}")
        lines.append(f"- **开头**：{c['opening_snippet']}")
        lines.append(f"- **章末**：{c['ending_snippet']}")
        lines.append(
            f"- **自动指标**：{c['chars']} 字 ｜ 对白 {_pct(c['metrics']['dialogue_ratio'])} ｜ "
            f"句长 {_num(c['metrics']['sentence_len_mean'])} ｜ 段长 {_num(c['metrics']['paragraph_len_mean'])} ｜ "
            f"章节开头类型 {c['metrics']['opening_type']} ｜ book-map 章末 {c['metrics']['ending_type']}"
        )
        d = c["dialogue"]
        p = c["psychology"]
        pper = p["per_1000"]
        top_emo = "、".join(f"{x['type']}×{x['count']}" for x in (p.get("emotion_types_top") or [])[:3]) or "—"
        lines.append(
            f"- **对白专项**：引号对白 {d['spans']} 段（{_pct(d['ratio'])}），平均每段 {_num(d['span_mean_chars'])} 字；"
            f"问句 {_pct(d['question_ratio'])}、感叹 {_pct(d['exclamation_ratio'])}、省略 {_pct(d['ellipsis_ratio'])}；"
            f"提示词覆盖 {_pct(d['cue_ratio'])}；对白段占比 {_pct(d['dialogue_paragraph_ratio'])}；对白分 {d['score']}"
        )
        lines.append(
            f"- **心理专项**：心理线索 {_num(pper['total'])}/千字（直接情绪 {_num(pper['direct_emotion'])} / "
            f"身体反应 {_num(pper['body'])} / 内心 {_num(pper['inner'])} / 认知 {_num(pper['cognition'])} / "
            f"动机 {_num(pper['motive'])}）；主导情绪 {top_emo}；外化比 {_num(p['externalization_ratio'])}；心理分 {p['score']}"
        )
        lines.append(
            f"- **自动钩子**：{a['hook']['primary']}（强度 {a['hook']['strength']}/5；标签：{'、'.join(a['hook']['tags'])}）"
        )
        if a["payoff"]["categories"]:
            ev = "；".join(
                f"{cat}: " + " / ".join(f"“{e['evidence']}”" for e in evs[:1])
                for cat, evs in a["payoff"]["by_category"].items()
            )
            lines.append(f"- **回报线索**：{ev}")
        else:
            lines.append("- **回报线索**：自动未命中（可能本章主功能是危机/铺垫，需人工确认）")
        if m.get("beats"):
            lines.append("- **人工节拍**：")
            for b in m["beats"]:
                if isinstance(b, dict):
                    lines.append(f"  - {b.get('beat', '·')}. {b.get('event', '')}（{b.get('function', '')}）")
        if m.get("techniques"):
            lines.append("- **手法**：")
            for t in m["techniques"]:
                if isinstance(t, dict):
                    ev = f"｜证据：“{t.get('evidence', '')}”" if t.get("evidence") else ""
                    lines.append(f"  - **{t.get('name', '')}**：{t.get('how', '')}{ev}")
        if m.get("ending_hook"):
            eh = m["ending_hook"]
            lines.append(f"- **人工章末钩子**：{eh.get('type', '')}｜“{eh.get('text', '')}”｜{eh.get('why', '')}")
        if m.get("open_loops"):
            lines.append("- **抛出/回收**：")
            for lp in m["open_loops"]:
                if isinstance(lp, dict):
                    pc = lp.get("payoff_chapter")
                    st = lp.get("status", "open")
                    lines.append(f"  - {lp.get('question', '')}｜{st}" + (f"｜第 {pc} 章回收" if pc else ""))
        if m.get("info_control"):
            ic = m["info_control"]
            lines.append(f"- **信息控制**：新给“{ic.get('new', '')}”；扣住“{ic.get('withheld', '')}”")
        if m.get("risk"):
            lines.append(f"- **人工风险**：{m['risk']}")
        if m.get("notes"):
            lines.append(f"- **备注**：{m['notes']}")
        lines.append("")
    lines.append("## 钩子链 / 伏笔回收表")
    lines.append("")
    lines.append("| 抛出章 | 读者想知道的问题 | 状态 | 回收章 | 来源 |")
    lines.append("|---:|---|---|---:|---|")
    for lp in rep["loops"]:
        pc = f"第 {lp['payoff_chapter']} 章" if lp.get("payoff_chapter") else "—"
        st = {"paid": "已回收", "partial": "部分回收", "open": "未回收"}.get(lp.get("status"), lp.get("status") or "—")
        lines.append(f"| {lp['chapter_no']} | {str(lp.get('question', '')).replace('|', '／')} | {st} | {pc} | {lp.get('source', '')} |")
    lines.append("")
    lines.append("## 手法清单")
    lines.append("")
    if rep["techniques"]:
        for t in rep["techniques"]:
            lines.append(f"- 第 {t['chapter_no']} 章｜**{t['name']}**：{t['how']}（证据：“{t['evidence']}”）")
    else:
        lines.append("- 尚未提供人工章节卡；自动层只能给出钩子/回报/指标线索，无法替代“手法命名”。")
    lines.append("")
    if rep["summary"]["top_techniques"]:
        lines.append("**手法频次**：" + "、".join(f"{x['name']}×{x['count']}" for x in rep["summary"]["top_techniques"]))
        lines.append("")
    lines.append("## 风险与修改建议")
    lines.append("")
    if rep["risks"]:
        for r in rep["risks"]:
            tag = "人工" if r["type"] == "manual" else "自动"
            lines.append(f"- 第 {r['chapter_no']} 章（{tag}）：{r['text']}")
    else:
        lines.append("- 未发现明显结构风险。")
    lines.append("")
    lines.append("### 建议")
    lines.append("")
    for s in rep["suggestions"]:
        lines.append(f"- {s}")
    lines.append("")
    lines.append("## 可迁移的“前 10 章配方”")
    lines.append("")
    lines.append("| 章 | 钩子类型 | 回报类型 | 本章功能（人工） | 留给下一章的问题 |")
    lines.append("|---:|---|---|---|---|")
    for x in rep["recipe"]:
        lines.append(
            f"| {x['chapter_no']} | {x['hook_type']} | {x['payoff_type']} | "
            f"{str(x['beat'] or '—').replace('|', '／')} | {str(x['reader_question'] or '—').replace('|', '／')} |"
        )
    lines.append("")
    lines.append("> 迁移规则：只学“钩子放在哪、回报隔几章、情绪债怎么回收、信息怎么扣”，不要照搬人物关系、桥段、专有名词或原句。")
    lines.append("")
    return "\n".join(lines)


def render_brief_md(rep: Dict[str, Any]) -> str:
    lines: List[str] = []
    lines.append(f"# 《{rep['book']}》前 {rep['chapters_found']} 章：为什么让人追读（一页版）")
    lines.append("")
    lines.append(f"> {rep['generated_at']} ｜ 人工卡片 {rep['manual_cards']} 张 ｜ 综合 {rep['score']['final']} 分（{rep['score']['grade']}）")
    lines.append("")
    lines.append("## 结论")
    lines.append("")
    lines.append(rep["verdict"])
    lines.append("")
    lines.append("## 追读发动机")
    lines.append("")
    if rep["why_keep_reading"]:
        for w in rep["why_keep_reading"][:12]:
            lines.append(f"- 第 {w['chapter_no']} 章：{w['reason']}")
    else:
        lines.append("- 未提供人工卡片，见 opening-map.md 的自动钩子/回报表。")
    lines.append("")
    lines.append("## 每章钩子与回报")
    lines.append("")
    lines.append("| 章 | 章末钩子 | 回报类型 | 本章一句话 |")
    lines.append("|---:|---|---|---|")
    for x in rep["recipe"]:
        lines.append(
            f"| {x['chapter_no']} | {x['hook_type']} | {x['payoff_type']} | "
            f"{str(x['beat'] or '—').replace('|', '／')} |"
        )
    lines.append("")
    lines.append("## 对白与心理专项（v2.7）")
    lines.append("")
    dsum = rep["summary"].get("dialogue") or {}
    psum = rep["summary"].get("psychology") or {}
    if dsum:
        lines.append(
            f"- 对白：平均 {_pct(dsum.get('avg_ratio', 0))}，共 {dsum.get('total_spans', 0)} 段引号对白，"
            f"平均每段 {_num(dsum.get('avg_span_chars', 0))} 字；问句 {_pct(dsum.get('avg_question_ratio', 0))}、"
            f"感叹 {_pct(dsum.get('avg_exclamation_ratio', 0))}、提示词覆盖 {_pct(dsum.get('avg_cue_ratio', 0))}；"
            f"对白专项分 **{dsum.get('score', '—')}**。"
        )
    if psum:
        per = psum.get("per_1000") or {}
        lines.append(
            f"- 心理：心理线索 {per.get('total', 0)}/千字（直接情绪 {per.get('direct_emotion', 0)} / "
            f"身体反应 {per.get('body', 0)} / 内心 {per.get('inner', 0)} / 认知 {per.get('cognition', 0)} / "
            f"动机 {per.get('motive', 0)}）；外化比 {_num(psum.get('externalization_ratio'))}；"
            f"心理专项分 **{psum.get('score', '—')}**。"
        )
    lines.append("")
    lines.append("| 章 | 对白占比 | 引号段 | 提示词覆盖 | 心理线索/千字 | 直接情绪 | 身体反应 | 主导情绪 | 对白分 | 心理分 |")
    lines.append("|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|")
    for c in rep["chapters"]:
        d = c["dialogue"]
        p = c["psychology"]
        pper = p["per_1000"]
        top = "、".join(f"{x['type']}×{x['count']}" for x in (p.get("emotion_types_top") or [])[:2]) or "—"
        lines.append(
            f"| {c['chapter_no']} | {_pct(d['ratio'])} | {d['spans']} | {_pct(d['cue_ratio'])} | "
            f"{_num(pper['total'])} | {_num(pper['direct_emotion'])} | {_num(pper['body'])} | {top} | "
            f"{d['score']} | {p['score']} |"
        )
    lines.append("")
    lines.append("## 手法 TOP")
    lines.append("")
    if rep["summary"]["top_techniques"]:
        for x in rep["summary"]["top_techniques"]:
            lines.append(f"- {x['name']} ×{x['count']}")
    else:
        lines.append("- 待人工卡片补充。")
    lines.append("")
    lines.append("## 风险与优先修改")
    lines.append("")
    for s in rep["suggestions"][:8]:
        lines.append(f"- {s}")
    lines.append("")
    lines.append("## 仿写迁移单")
    lines.append("")
    lines.append("1. 先定主角的“缺钱/缺尊严/缺亲情”三选一，用具体数字（手术费、房租、工资）落到第 1 章。")
    lines.append("2. 第 1 章末给关系或诱惑钩；第 2 章末给危机钩；第 3 章末让金手指/特殊能力落地并留新问题。")
    lines.append("3. 每 1–2 章给一次可感知的小回报（能力验证、钱、认可、关系推进），不要连续 3 章只铺垫。")
    lines.append("4. 每章只放一条新设定；能通过动作/对白展示，就不用整段解释。")
    lines.append("5. 章末钩子轮换：危机、情感、新目标、悬念、反转；连续同型就换。")
    lines.append("6. 仿写别抄人物关系和桥段；把“钩子位置、回报间隔、情绪债回收”迁移到自己的故事。")
    lines.append("")
    return "\n".join(lines)


def render_html(rep: Dict[str, Any]) -> str:
    sc = rep["score"]
    a = sc["auto"]
    m = sc.get("manual")
    dsum = rep["summary"].get("dialogue") or {}
    psum = rep["summary"].get("psychology") or {}
    def bar(label: str, val: float, color: str = "#d4a84f") -> str:
        val = max(0, min(100, float(val or 0)))
        return (
            f'<div class="bar-row"><span class="bar-label">{_esc(label)}</span>'
            f'<div class="bar-track"><div class="bar-fill" style="width:{val:.1f}%;background:{color}"></div></div>'
            f'<span class="bar-val">{val:.0f}</span></div>'
        )

    rows = []
    for c in rep["chapters"]:
        mm = c.get("manual") or {}
        aa = c["auto"]
        one = mm.get("one_line") or "—"
        risk = "；".join(aa["risks"]) if aa["risks"] else "—"
        pay = "、".join(aa["payoff"]["categories"]) or "—"
        rows.append(
            f"<tr><td><b>{c['chapter_no']}</b></td><td>{_esc(c['title'])}</td><td>{c['chars']}</td>"
            f"<td>{_pct(c['metrics']['dialogue_ratio'])}</td><td>{_num(c['metrics']['sentence_len_mean'])}</td>"
            f"<td><span class='tag hook'>{_esc(aa['hook']['primary'])}</span><small> {aa['hook']['strength']}/5</small></td>"
            f"<td>{_esc(pay)}</td><td>{_esc(one)}</td><td class='risk-cell'>{_esc(risk)}</td></tr>"
        )

    cards = []
    for c in rep["chapters"]:
        aa = c["auto"]
        mm = c.get("manual") or {}
        beats = "".join(
            f"<li>{_esc(b.get('beat', '·'))}. {_esc(b.get('event', ''))} <em>（{_esc(b.get('function', ''))}）</em></li>"
            for b in (mm.get("beats") or []) if isinstance(b, dict)
        )
        techs = "".join(
            f"<li><b>{_esc(t.get('name', ''))}</b>：{_esc(t.get('how', ''))}"
            + (f"<blockquote>{_esc(t.get('evidence', ''))}</blockquote>" if t.get("evidence") else "")
            + "</li>"
            for t in (mm.get("techniques") or []) if isinstance(t, dict)
        )
        loops = "".join(
            f"<li>{_esc(lp.get('question', ''))} <span class='tag {'paid' if lp.get('status')=='paid' else 'open'}'>{_esc(lp.get('status', 'open'))}</span>"
            + (f" → 第 {_esc(lp.get('payoff_chapter'))} 章" if lp.get("payoff_chapter") else "")
            + "</li>"
            for lp in (mm.get("open_loops") or []) if isinstance(lp, dict)
        )
        eh = mm.get("ending_hook") if isinstance(mm.get("ending_hook"), dict) else {}
        ic = mm.get("info_control") if isinstance(mm.get("info_control"), dict) else {}
        d = c["dialogue"]
        p = c["psychology"]
        pper = p["per_1000"]
        top_emo = "、".join(f"{x['type']}×{x['count']}" for x in (p.get("emotion_types_top") or [])[:3]) or "—"
        cards.append(f"""
        <article class="chapter-card" id="ch{c['chapter_no']}">
          <div class="chapter-head">
            <span class="chapter-no">第 {c['chapter_no']} 章</span>
            <h3>{_esc(c['title'])}</h3>
            <span class="chapter-stat">{c['chars']} 字 · 对白 {_pct(c['metrics']['dialogue_ratio'])} · 钩子 {aa['hook']['strength']}/5</span>
          </div>
          <div class="grid2">
            <div>
              <p><b>一句话：</b>{_esc(mm.get('one_line') or '—')}</p>
              <p><b>读者问题：</b>{_esc(mm.get('reader_question') or '—')}</p>
              <p><b>点下一章的理由：</b>{_esc(mm.get('next_click_reason') or '—')}</p>
              <p><b>开头：</b><span class="quote">{_esc(c['opening_snippet'])}</span></p>
              <p><b>章末：</b><span class="quote">{_esc(c['ending_snippet'])}</span></p>
              <p><b>自动钩子：</b>{_esc(aa['hook']['primary'])}（{_esc('、'.join(aa['hook']['tags']))}）</p>
              <p><b>人工章末钩子：</b>{_esc(eh.get('type', '—'))}｜“{_esc(eh.get('text', '—'))}”｜{_esc(eh.get('why', ''))}</p>
            </div>
            <div>
              <p><b>回报线索：</b>{_esc('、'.join(aa['payoff']['categories']) or '—')}</p>
              <p><b>信息控制：</b>新给“{_esc(ic.get('new', '—'))}”；扣住“{_esc(ic.get('withheld', '—'))}”</p>
              <p><b>人工风险：</b>{_esc(mm.get('risk') or '—')}</p>
              <p><b>自动风险：</b>{_esc('；'.join(aa['risks']) or '—')}</p>
              <p><b>自动主题：</b>{_esc('、'.join(aa['empathy_themes']) or '—')}</p>
              <p><b>对白专项：</b>引号 {d['spans']} 段（{_pct(d['ratio'])}）｜均长 {_num(d['span_mean_chars'])} 字｜问句 {_pct(d['question_ratio'])}｜感叹 {_pct(d['exclamation_ratio'])}｜省略 {_pct(d['ellipsis_ratio'])}｜提示词 {_pct(d['cue_ratio'])}｜对白分 {d['score']}</p>
              <p><b>心理专项：</b>心理线索 {_num(pper['total'])}/千字（直接情绪 {_num(pper['direct_emotion'])}／身体 {_num(pper['body'])}／内心 {_num(pper['inner'])}／认知 {_num(pper['cognition'])}／动机 {_num(pper['motive'])}）｜主导情绪 {_esc(top_emo)}｜外化比 {_num(p['externalization_ratio'])}｜心理分 {p['score']}</p>
            </div>
          </div>
          <h4>人工节拍</h4><ol class="beats">{beats or '<li>—</li>'}</ol>
          <h4>可迁移手法</h4><ul class="techs">{techs or '<li>—</li>'}</ul>
          <h4>抛出 / 回收</h4><ul class="loops">{loops or '<li>—</li>'}</ul>
        </article>
        """)

    loop_rows = []
    for lp in rep["loops"]:
        st = {"paid": "已回收", "partial": "部分回收", "open": "未回收"}.get(lp.get("status"), lp.get("status") or "—")
        loop_rows.append(
            f"<tr><td>{lp['chapter_no']}</td><td>{_esc(lp.get('question', ''))}</td>"
            f"<td><span class='tag {'paid' if lp.get('status')=='paid' else 'open'}'>{_esc(st)}</span></td>"
            f"<td>{_esc(lp.get('payoff_chapter') or '—')}</td><td>{_esc(lp.get('source', ''))}</td></tr>"
        )

    risk_items = "".join(
        f"<li><b>第 {r['chapter_no']} 章</b>（{'人工' if r['type'] == 'manual' else '自动'}）：{_esc(r['text'])}</li>"
        for r in rep["risks"]
    ) or "<li>未发现明显结构风险。</li>"
    suggestions = "".join(f"<li>{_esc(s)}</li>" for s in rep["suggestions"])

    tech_bars = "".join(
        f"<div class='mini-row'><span>{_esc(x['name'])}</span><b>{x['count']}</b></div>"
        for x in rep["summary"]["top_techniques"]
    ) or "<p class='muted'>待人工卡片补充。</p>"

    recipe_rows = "".join(
        f"<tr><td>{x['chapter_no']}</td><td>{_esc(x['hook_type'])}</td><td>{_esc(x['payoff_type'])}</td>"
        f"<td>{_esc(x['beat'] or '—')}</td><td>{_esc(x['reader_question'] or '—')}</td></tr>"
        for x in rep["recipe"]
    )

    manual_score_html = ""
    if m:
        manual_score_html = f"""
        <div class="score-col">
          <h3>人工复核四维</h3>
          {bar('钩子', m['hook'], '#e0b45a')}
          {bar('回报', m['payoff'], '#e07a5f')}
          {bar('共情', m['empathy'], '#81b29a')}
          {bar('沉浸', m['immersion'], '#6ba6d9')}
        </div>"""

    dlg_rows = []
    psy_rows = []
    for c in rep["chapters"]:
        d = c["dialogue"]
        p = c["psychology"]
        pper = p["per_1000"]
        top = "、".join(f"{x['type']}×{x['count']}" for x in (p.get("emotion_types_top") or [])[:3]) or "—"
        dlg_rows.append(
            f"<tr><td><b>{c['chapter_no']}</b></td><td>{_pct(d['ratio'])}</td><td>{d['spans']}</td>"
            f"<td>{_num(d['span_mean_chars'])}</td><td>{_pct(d['question_ratio'])}</td>"
            f"<td>{_pct(d['exclamation_ratio'])}</td><td>{_pct(d['ellipsis_ratio'])}</td>"
            f"<td>{_pct(d['cue_ratio'])}</td><td>{_pct(d['dialogue_paragraph_ratio'])}</td><td>{d['score']}</td></tr>"
        )
        psy_rows.append(
            f"<tr><td><b>{c['chapter_no']}</b></td><td>{_num(pper['total'])}</td>"
            f"<td>{_num(pper['direct_emotion'])}</td><td>{_num(pper['body'])}</td>"
            f"<td>{_num(pper['inner'])}</td><td>{_num(pper['cognition'])}</td>"
            f"<td>{_num(pper['motive'])}</td><td>{_esc(top)}</td>"
            f"<td>{_num(p['externalization_ratio'])}</td><td>{p['score']}</td></tr>"
        )
    per_psy = psum.get("per_1000") or {}
    dlg_summary_html = (
        f"<p><b>对白专项：</b>平均对白 {_pct(dsum.get('avg_ratio', 0))}（区间 {_pct(dsum.get('min_ratio', 0))}–"
        f"{_pct(dsum.get('max_ratio', 0))}），引号对白 {dsum.get('total_spans', 0)} 段，平均每段 "
        f"{_num(dsum.get('avg_span_chars', 0))} 字；问句 {_pct(dsum.get('avg_question_ratio', 0))}、"
        f"感叹 {_pct(dsum.get('avg_exclamation_ratio', 0))}、省略 {_pct(dsum.get('avg_ellipsis_ratio', 0))}、"
        f"提示词覆盖 {_pct(dsum.get('avg_cue_ratio', 0))}；<b>专项分 {_esc(dsum.get('score', '—'))}</b>（不计综合）。</p>"
    ) if dsum else ""
    ps_top = "、".join(f"{x['type']}×{x['count']}" for x in (psum.get("emotion_types_top") or [])[:4]) or "—"
    psy_summary_html = (
        f"<p><b>心理专项：</b>心理线索 {per_psy.get('total', 0)}/千字（直接情绪 {per_psy.get('direct_emotion', 0)}／"
        f"身体反应 {per_psy.get('body', 0)}／内心 {per_psy.get('inner', 0)}／认知 {per_psy.get('cognition', 0)}／"
        f"动机 {per_psy.get('motive', 0)}）；主导情绪 {_esc(ps_top)}；外化比 {_num(psum.get('externalization_ratio'))}；"
        f"<b>专项分 {_esc(psum.get('score', '—'))}</b>（不计综合）。</p>"
    ) if psum else ""

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>《{_esc(rep['book'])}》前 {rep['chapters_found']} 章开篇深拆</title>
<style>
:root{{--bg:#0f1218;--panel:#171c26;--panel2:#1e2533;--line:#2b3446;--txt:#e8e2d6;--muted:#97a0af;--gold:#e0b45a;--red:#e07a5f;--green:#81b29a;--blue:#6ba6d9;}}
*{{box-sizing:border-box}}
body{{margin:0;background:linear-gradient(180deg,#0d1016 0%,#121722 55%,#0d1016 100%);color:var(--txt);font-family:"Noto Sans SC","Microsoft YaHei",system-ui,-apple-system,sans-serif;line-height:1.75;font-size:15px}}
.wrap{{max-width:1180px;margin:0 auto;padding:34px 20px 80px}}
header{{border-bottom:1px solid var(--line);padding-bottom:22px;margin-bottom:24px}}
.kicker{{color:var(--gold);font-size:13px;letter-spacing:.15em;text-transform:uppercase}}
h1{{font-size:30px;line-height:1.35;margin:8px 0 10px}}
h2{{font-size:22px;margin:38px 0 14px;padding-left:12px;border-left:4px solid var(--gold)}}
h3{{font-size:18px;margin:0 0 8px}}
h4{{font-size:14px;color:var(--gold);margin:16px 0 6px}}
.sub{{color:var(--muted);font-size:13px}}
.badges{{display:flex;flex-wrap:wrap;gap:8px;margin-top:14px}}
.badge{{background:#202838;border:1px solid var(--line);border-radius:999px;padding:4px 12px;font-size:13px;color:#cfd6e2}}
.badge.gold{{border-color:#6b5630;color:var(--gold);background:#211c13}}
.verdict{{background:linear-gradient(135deg,#1d2433,#171c26);border:1px solid #34405a;border-left:5px solid var(--gold);border-radius:12px;padding:18px 20px;margin:18px 0;font-size:16px}}
.score-grid{{display:grid;grid-template-columns:1.1fr 1fr 1fr;gap:16px;margin:18px 0}}
.score-col{{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:16px}}
.big-score{{font-size:44px;font-weight:800;color:var(--gold);line-height:1}}
.big-score small{{font-size:16px;color:var(--muted);font-weight:400}}
.bar-row{{display:flex;align-items:center;gap:8px;margin:6px 0;font-size:13px}}
.bar-label{{width:76px;color:var(--muted);flex:0 0 auto}}
.bar-track{{flex:1;height:8px;background:#2a3242;border-radius:999px;overflow:hidden}}
.bar-fill{{height:100%;border-radius:999px}}
.bar-val{{width:30px;text-align:right;color:#cfd6e2;flex:0 0 auto}}
table{{width:100%;border-collapse:collapse;background:var(--panel);border:1px solid var(--line);border-radius:10px;overflow:hidden;font-size:13px}}
th{{background:#212a3a;color:#d5dce8;text-align:left;padding:10px 8px;white-space:nowrap}}
td{{border-top:1px solid var(--line);padding:9px 8px;vertical-align:top}}
tr:hover td{{background:#1b2230}}
.tag{{display:inline-block;padding:2px 8px;border-radius:999px;font-size:12px;background:#263246;color:#b9c7dd;white-space:nowrap}}
.tag.hook{{background:#2b2417;color:var(--gold);border:1px solid #5a4828}}
.tag.paid{{background:#173027;color:var(--green);border:1px solid #2d5b49}}
.tag.open{{background:#33201c;color:var(--red);border:1px solid #633d34}}
.risk-cell{{color:#e7b3a5;font-size:12px}}
.chapter-card{{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:18px 20px;margin:16px 0}}
.chapter-head{{display:flex;flex-wrap:wrap;align-items:baseline;gap:10px;border-bottom:1px solid var(--line);padding-bottom:10px;margin-bottom:14px}}
.chapter-no{{color:var(--gold);font-weight:700;font-size:13px;letter-spacing:.08em}}
.chapter-head h3{{margin:0;flex:1}}
.chapter-stat{{color:var(--muted);font-size:12px}}
.grid2{{display:grid;grid-template-columns:1fr 1fr;gap:16px}}
.grid2 p{{margin:6px 0}}
.quote{{color:#d8c9a8;background:#1d1a14;border-left:3px solid #6b5630;padding:2px 8px;border-radius:4px;display:inline;font-size:13px}}
.beats,.techs,.loops{{margin:6px 0 0;padding-left:22px}}
.beats li,.techs li,.loops li{{margin:5px 0}}
em{{color:var(--muted);font-style:normal;font-size:12px}}
blockquote{{margin:4px 0;padding:4px 10px;border-left:3px solid #4a5872;background:#141a25;color:#c8d0df;font-size:12px;border-radius:4px}}
.two-col{{display:grid;grid-template-columns:1fr 1fr;gap:16px}}
.panel{{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:16px}}
.panel ul{{margin:6px 0;padding-left:20px}}
.panel li{{margin:6px 0}}
.mini-row{{display:flex;justify-content:space-between;border-bottom:1px dashed var(--line);padding:5px 0;font-size:13px}}
.muted{{color:var(--muted)}}
.copy-rule{{background:#151b26;border:1px dashed #3b4760;border-radius:10px;padding:12px 16px;color:#c3cede;font-size:13px;margin-top:16px}}
footer{{margin-top:50px;color:var(--muted);font-size:12px;border-top:1px solid var(--line);padding-top:16px}}
@media (max-width:820px){{.score-grid,.two-col,.grid2{{grid-template-columns:1fr}}h1{{font-size:24px}}table{{display:block;overflow-x:auto}}}}
</style>
</head>
<body>
<div class="wrap">
<header>
  <div class="kicker">Opening Audit · 前 {rep['chapters_found']} 章开篇深拆</div>
  <h1>《{_esc(rep['book'])}》<br>为什么让人一章接一章点下去</h1>
  <div class="sub"><a href="../index.html" style="color:#ffe9b8">🏠 项目总览</a> · <a href="../martial/martial-map.html" style="color:#ffe9b8">🥋 武学体系</a></div>
  <div class="sub">生成于 {_esc(rep['generated_at'])} ｜ opening_audit.py v{_esc(rep['version'])} ｜ 人工章节卡 {rep['manual_cards']} 张</div>
  <div class="badges">
    <span class="badge gold">综合 {_esc(sc['final'])} 分 · {_esc(sc['grade'])}</span>
    <span class="badge">自动 {_esc(a['overall'])}</span>
    {f'<span class="badge">人工 {_esc(m["overall"])}</span>' if m else '<span class="badge">未人工复核</span>'}
    <span class="badge">钩子覆盖 {rep['chapters_found']}/{rep['chapters_found']}</span>
    <span class="badge">回报覆盖 {rep['summary']['payoff_coverage_pct']}%</span>
    <span class="badge">对白专项 {_esc((sc.get('special') or {}).get('dialogue', '—'))}</span>
    <span class="badge">心理专项 {_esc((sc.get('special') or {}).get('psychology', '—'))}</span>
    <span class="badge">风险项 {rep['summary']['risk_count']}</span>
  </div>
</header>

<div class="verdict">{_esc(rep['verdict'])}</div>

<h2>📊 体检分</h2>
<div class="score-grid">
  <div class="score-col">
    <h3>综合</h3>
    <div class="big-score">{_esc(sc['final'])}<small> / 100 · {_esc(sc['grade'])}</small></div>
    <p class="sub">自动规则分 {_esc(a['overall'])}；人工复核 {_esc(m['overall']) if m else '未提供'}。先看最低维，不要只刷总分。</p>
  </div>
  <div class="score-col">
    <h3>自动六维</h3>
    {bar('钩子', a['hook'])}
    {bar('回报', a['payoff'], '#e07a5f')}
    {bar('代入', a['empathy'], '#81b29a')}
    {bar('信息', a['info'], '#6ba6d9')}
    {bar('节奏', a['rhythm'], '#b58ad6')}
    {bar('推进', a['momentum'], '#d08a5a')}
  </div>
  {manual_score_html or '<div class="score-col"><h3>人工复核</h3><p class="muted">尚未提供 cards.json；自动层只作线索。</p></div>'}
</div>

<h2>💬 对白与心理专项（v2.7）</h2>
<div class="panel">
  {dlg_summary_html}
  {psy_summary_html}
  <p class="muted">口径：对白/心理词表命中可重叠，只做“纹理线索”；专项分不计入综合，也不替代原文复核。</p>
</div>
<h3>对白逐章统计</h3>
<table>
<thead><tr><th>章</th><th>对白占比</th><th>引号段</th><th>平均段长</th><th>问句</th><th>感叹</th><th>省略</th><th>提示词覆盖</th><th>对白段占比</th><th>对白分</th></tr></thead>
<tbody>{''.join(dlg_rows)}</tbody>
</table>
<h3>心理逐章统计</h3>
<table>
<thead><tr><th>章</th><th>心理线索/千字</th><th>直接情绪</th><th>身体反应</th><th>内心</th><th>认知</th><th>动机</th><th>主导情绪</th><th>外化比</th><th>心理分</th></tr></thead>
<tbody>{''.join(psy_rows)}</tbody>
</table>

<h2>🗂 前 {rep['chapters_found']} 章总表</h2>
<table>
<thead><tr><th>章</th><th>标题</th><th>字数</th><th>对白</th><th>句长</th><th>章末钩子</th><th>回报线索</th><th>人工一句话</th><th>风险</th></tr></thead>
<tbody>{''.join(rows)}</tbody>
</table>

<h2>🔍 逐章深拆</h2>
{''.join(cards)}

<h2>🔗 钩子链 / 伏笔回收</h2>
<table>
<thead><tr><th>抛出章</th><th>读者想知道的问题</th><th>状态</th><th>回收章</th><th>来源</th></tr></thead>
<tbody>{''.join(loop_rows)}</tbody>
</table>

<h2>🧰 手法清单</h2>
<div class="two-col">
  <div class="panel"><h3>高频手法</h3>{tech_bars}</div>
  <div class="panel"><h3>追读发动机</h3><ul>{''.join(f"<li>第 {w['chapter_no']} 章：{_esc(w['reason'])}</li>" for w in rep['why_keep_reading']) or '<li class="muted">待人工卡片补充。</li>'}</ul></div>
</div>

<h2>⚠️ 风险与修改建议</h2>
<div class="two-col">
  <div class="panel"><h3>风险点</h3><ul>{risk_items}</ul></div>
  <div class="panel"><h3>优先建议</h3><ul>{suggestions}</ul></div>
</div>

<h2>🧬 可迁移的“前 10 章配方”</h2>
<table>
<thead><tr><th>章</th><th>钩子类型</th><th>回报类型</th><th>本章功能（人工）</th><th>留给下一章的问题</th></tr></thead>
<tbody>{recipe_rows}</tbody>
</table>
<div class="copy-rule">迁移规则：只学“钩子放在哪、回报隔几章、情绪债怎么回收、信息怎么扣”，不要照搬人物关系、桥段、专有名词或原句。</div>

<footer>{_esc(rep['disclaimer'])}<br>生成器：E:\\小说写作\\小说拆解文风\\novel-style-forge\\scripts\\opening_audit.py</footer>
</div>
</body>
</html>
"""


def write_outputs(rep: Dict[str, Any], out_dir: str) -> Dict[str, str]:
    base = Path(out_dir) / "opening"
    base.mkdir(parents=True, exist_ok=True)
    (base / "inputs").mkdir(exist_ok=True)
    # 原文前 N 章摘出，方便人/模型逐章复核
    _files, chapters = bs.load_book([rep["source"]])
    for ch in chapters[:rep["chapters_found"]]:
        clean = _clean_title(ch["title"])
        safe_title = re.sub(r'[\\/:*?"<>|]+', "_", clean).strip() or "未命名"
        p = base / "inputs" / f"第{int(ch['chapter_no']):04d}章-{safe_title}.txt"
        p.write_text(
            f"# 第{ch['chapter_no']}章 {clean}\n\n{ch['text']}\n",
            encoding="utf-8",
        )
    (base / "opening-map.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    md = render_md(rep)
    (base / "opening-map.md").write_text(md, encoding="utf-8")
    (base / "opening-brief.md").write_text(render_brief_md(rep), encoding="utf-8")
    (base / "opening-map.html").write_text(render_html(rep), encoding="utf-8")
    template = dict(CARD_TEMPLATE)
    template["chapter_no"] = 1
    (base / "opening-card.template.json").write_text(
        json.dumps(template, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (base / "opening-prompt.md").write_text(
        "# 前 N 章人工复核提示（opening cards）\n\n"
        "自动扫描完成后，先用 1 张卡回答“这章为什么让人点下一章”，不要只复述剧情：\n\n"
        "1. **one_line**：这章用一句话留人的点（≤30 字）。\n"
        "2. **reader_question**：读完最想知道什么？\n"
        "3. **next_click_reason**：读者点下一章的直接理由（新问题/危机/回报/关系）。\n"
        "4. **beats**：3–5 个节拍，标出功能（钩子/危机/回报/推进/伏笔）。\n"
        "5. **techniques**：手法名 + 怎么用 + ≤30 字原文证据。\n"
        "6. **ending_hook**：章末钩子类型 + 原文 + 为什么有效。\n"
        "7. **open_loops**：抛出什么、何时回收（paid/partial/open）。\n"
        "8. **info_control**：新给什么信息、故意扣住什么。\n"
        "9. **risk**：可能劝退点；没有写“无”。\n"
        "10. **scores**：hook / payoff / empathy / immersion，各 1–5 分。\n\n"
        "全部卡片写入 `opening/cards.json`（`{\"cards\":[...]}`）或 `opening/cards/第NNNN章.json`，"
        "再运行一次 `deep_dive.py opening scan ...`，报告会自动合并自动指标与人工判断。\n",
        encoding="utf-8",
    )
    return {
        "dir": str(base),
        "json": str(base / "opening-map.json"),
        "md": str(base / "opening-map.md"),
        "brief": str(base / "opening-brief.md"),
        "html": str(base / "opening-map.html"),
        "template": str(base / "opening-card.template.json"),
    }


def cmd_scan(args: argparse.Namespace) -> int:
    rep = analyze_out(
        source=args.source,
        book_map_path=args.book_map,
        out_dir=args.out,
        n_chapters=args.chapters,
        cards_arg=args.cards or "",
    )
    files = write_outputs(rep, args.out)
    s = rep["score"]
    safe_console(
        f"开篇深拆完成：{rep['chapters_found']} 章 | 人工卡 {rep['manual_cards']} | "
        f"综合 {s['final']}（{s['grade']}）| 自动 {s['auto']['overall']}"
        + (f" | 人工 {s['manual']['overall']}" if s.get("manual") else "")
    )
    safe_console(f"输出目录：{files['dir']}")
    safe_console(f"报告：{files['md']}")
    safe_console(f"HTML：{files['html']}")
    return 0


def add_opening_subparser(parser: argparse.ArgumentParser) -> None:
    sub = parser.add_subparsers(dest="opening_command", required=True)
    ps = sub.add_parser("scan", help="前 N 章开篇深拆：钩子链/回报节奏/共情/信息控制/风险")
    ps.add_argument("source", help="小说 txt 文件或目录")
    ps.add_argument("--book-map", required=True, help="book-map.json 路径")
    ps.add_argument("--out", required=True, help="项目输出目录（deep-dive 根目录）")
    ps.add_argument("--chapters", type=int, default=DEFAULT_CHAPTERS, help="拆前 N 章，默认 10")
    ps.add_argument("--cards", default="", help="人工章节卡：cards.json 或 cards/ 目录；默认 <out>/opening/cards.json")
    ps.set_defaults(func=cmd_scan)


def dispatch_opening(args: argparse.Namespace) -> int:
    return int(args.func(args))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="opening_audit.py",
        description="前 N 章开篇深拆：为什么会吸引读者、用了什么手法、哪里可能劝退。",
    )
    add_opening_subparser(p)
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    p = build_parser()
    args = p.parse_args(argv)
    return dispatch_opening(args)


if __name__ == "__main__":
    raise SystemExit(main())