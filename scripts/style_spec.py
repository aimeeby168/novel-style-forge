#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
style_spec.py — 七参数规格卡 + 300 字逐行验货（v3.5 / P1）

七参数：句长节奏、段落留白、对话风格、声效描写配比、视角/叙述者介入、词汇偏好、情绪处理
产物：
  <deep-dive>/spec/style-spec.{json,md,html}、style-spec-brief.md
  <deep-dive>/spec/verify/verify-300.{json,md,html}（spec verify）

边界：
  - 七参数是“可复核的写作参数”，不是文学质量分；自动指标只作试稿初筛。
  - 证据引用原文单条 ≤30 字，带章节号；不复制整段原文。
  - 阈值由 assets/style-thresholds.json 提供，可按题材覆盖；冲突时人工判断优先。
"""
from __future__ import annotations

import argparse
import datetime as _dt
import html as _html
import json
import math
import re
import statistics
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import book_scan as bs
import style_thresholds as st

VERSION = "3.6"
SKILL_ROOT = Path(__file__).resolve().parent.parent
SPEC_DIRNAME = "spec"
DISCLAIMER = (
    "七参数规格卡把文风拆成可断言的句长、段落、对话、声效、视角、词汇、情绪七类参数；"
    "数据来自自动统计，证据为原文短引（≤30 字），只用于试稿初筛，不是文学质量分。"
    "自动统计不能替代逐章精读与人工定稿。"
)

PARAMS: List[Tuple[str, str, str, List[str]]] = [
    ("sentence_rhythm", "句长节奏", "📏", ["avg_sentence_chars", "short_ratio", "long_ratio"]),
    ("paragraph_space", "段落留白", "🧱", ["avg_para_chars", "single_sentence_para_ratio"]),
    ("dialogue_style", "对话风格", "💬", ["dialogue_ratio", "avg_dialogue_chars", "question_ratio", "tag_ratio"]),
    ("sensory_sound", "声效描写配比", "🔊", ["sensory_per_1000", "sound_per_1000"]),
    ("pov_narrator", "视角/叙述者介入", "👁️", ["first_person_ratio", "narrator_marker_per_1000", "explanation_ratio"]),
    ("lexicon", "词汇偏好", "📚", ["ai_word_per_1000", "simile_per_1000", "colloquial_per_1000"]),
    ("emotion_handling", "情绪处理", "💓", ["explicit_per_1000", "externalized_ratio"]),
]

METRIC_LABELS: Dict[str, str] = {
    "avg_sentence_chars": "平均句长（字）", "short_ratio": "短句占比（≤12字）", "long_ratio": "长句占比（≥30字）",
    "avg_para_chars": "平均段长（字）", "single_sentence_para_ratio": "独句段占比",
    "dialogue_ratio": "对白占比", "avg_dialogue_chars": "对白平均长度（字）",
    "question_ratio": "对白问句占比", "tag_ratio": "对白提示语覆盖",
    "sensory_per_1000": "感官词/千字", "sound_per_1000": "声音词/千字",
    "first_person_ratio": "叙述中第一人称占比", "narrator_marker_per_1000": "叙述者介入标记/千字",
    "explanation_ratio": "解释性叙述句占比", "ai_word_per_1000": "AI 副词/比况词/千字",
    "simile_per_1000": "比况词/千字", "colloquial_per_1000": "口语/方言词/千字",
    "explicit_per_1000": "直白情绪词/千字", "externalized_ratio": "情绪外化覆盖（外化句/情绪句）",
}

RATIO_METRICS = {
    "short_ratio", "long_ratio", "single_sentence_para_ratio", "dialogue_ratio", "question_ratio",
    "tag_ratio", "first_person_ratio", "explanation_ratio", "externalized_ratio",
}

SOUND_WORDS = [
    "脚步", "敲门", "风声", "雨声", "雷声", "水声", "铃声", "喘息", "呼吸声", "笑声", "哭声", "喊声",
    "吼声", "掌声", "枪声", "炮声", "爆炸", "轰鸣", "轰隆", "叮", "啪", "砰", "哗", "吱", "嘎", "嗡",
    "响", "喝", "喊", "叫", "骂", "叹", "咳", "笑", "哭",
]
VISUAL_WORDS = [
    "血红", "鲜红", "苍白", "漆黑", "雪白", "金色", "银色", "青色", "红色", "白色", "黑色", "蓝色",
    "紫色", "阳光", "月光", "灯光", "烛光", "火光", "影子", "光芒", "微光", "光影", "余晖", "朝霞", "晚霞",
]
WEATHER_WORDS = ["风", "雨", "雪", "雾", "雷", "霜"]
BODY_ACTION = [
    "攥", "抖", "颤", "咬", "皱眉", "抿", "低头", "抬头", "后退", "僵", "松", "叹", "哽", "咽", "屏住",
    "呼吸", "停住", "沉默", "别过脸", "红了", "发白", "冷汗", "指尖", "指节", "青筋", "胸口", "喉咙",
    "攥紧", "眯眼", "笑", "哭", "愣", "怔", "挪", "缩",
]
NARRATOR_MARKERS = [
    "其实", "显然", "当然", "不得不说", "事实证明", "由此可见", "无疑", "或许", "大概", "似乎", "仿佛",
    "原来", "说到底", "归根结底", "换句话说", "也就是说", "这意味着", "这说明",
]
EXPLAIN_MARKERS = ["原来", "因为", "所以", "也就是说", "换句话说", "这意味着", "这说明", "由此可见", "其实"]
COLLOQUIAL_WORDS = [
    "咱", "俺", "咋", "啥", "甭", "咋整", "啥子", "晓得", "莫", "咯", "喽", "呗", "嘛", "哎", "哟",
    "嘿", "哈", "啦", "哩", "甭", "得嘞", "不成", "咋办", "什么玩意儿",
]

_DIALOGUE_RE = re.compile(r'[“"「]([^”"」\n]{1,400})[”"」]')
_SENT_RE = re.compile(r'[^。！？!?…]+[。！？!?…]+[”"’」』]?|[^。！？!?…]+')


def _now() -> str:
    return _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _esc(v: Any) -> str:
    return _html.escape("" if v is None else str(v))


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _pct(v: float) -> float:
    return round(float(v) * 100, 1)


def _round(v: Any, n: int = 3) -> Any:
    if isinstance(v, float):
        if math.isnan(v) or math.isinf(v):
            return 0.0
        return round(v, n)
    return v


def _nonspace_len(s: str) -> int:
    return len(re.sub(r"\s+", "", s or ""))


def split_paragraphs(text: str) -> List[str]:
    paras = [p.strip() for p in re.split(r"\r?\n+", text or "") if p.strip()]
    return paras


def split_sentences(text: str) -> List[str]:
    cleaned = re.sub(r"[ \t\u3000]+", " ", text or "").strip()
    if not cleaned:
        return []
    return [m.group(0).strip() for m in _SENT_RE.finditer(cleaned) if m.group(0).strip()]


def trim_quote(s: str, limit: int = 30) -> str:
    q = re.sub(r"\s+", " ", (s or "").strip())
    if len(q) <= limit:
        return q
    return q[: max(0, limit - 1)] + "…"


def take_chars(text: str, limit: int = 300) -> str:
    """取前 limit 个非空白字符，保留换行，便于逐行验货。"""
    out: List[str] = []
    n = 0
    for ch in text or "":
        if not ch.isspace():
            n += 1
        if n > limit:
            break
        out.append(ch)
    return "".join(out).strip()


def _load_lexicon() -> Dict[str, Any]:
    try:
        return _load_json(SKILL_ROOT / "assets" / "lexicons.json")
    except Exception:
        return {}


def _flatten_strings(v: Any) -> List[str]:
    out: List[str] = []
    if isinstance(v, str):
        out.append(v)
    elif isinstance(v, list):
        for x in v:
            out.extend(_flatten_strings(x))
    elif isinstance(v, dict):
        for x in v.values():
            out.extend(_flatten_strings(x))
    return out


def _count_any(text: str, words: Sequence[str]) -> int:
    return sum(text.count(w) for w in words if w)


def compute_metrics(text: str) -> Dict[str, Any]:
    """对一段文本（全书或试稿）计算七参数原始指标。"""
    raw = text or ""
    total = _nonspace_len(raw)
    paras = split_paragraphs(raw)
    if len(paras) <= 1 and raw.strip():
        paras = [p.strip() for p in split_sentences(raw)]
    if not paras:
        paras = [raw.strip()] if raw.strip() else []

    sents: List[str] = []
    for p in paras:
        sents.extend(split_sentences(p))
    sent_lens = [_nonspace_len(s) for s in sents if _nonspace_len(s) > 0]

    # 对白
    dlg_matches = list(_DIALOGUE_RE.finditer(raw))
    dlg_segments = [m.group(1).strip() for m in dlg_matches if m.group(1).strip()]
    dlg_chars = sum(_nonspace_len(x) for x in dlg_segments)
    dialogue_ratio = min(1.0, dlg_chars / max(1, total))
    dlg_lens = [_nonspace_len(x) for x in dlg_segments if _nonspace_len(x) > 0]
    question_ratio = (sum(1 for x in dlg_segments if re.search(r"[？?]", x)) / max(1, len(dlg_segments)))
    tag_hits = 0
    for m in dlg_matches:
        left = raw[max(0, m.start() - 24):m.start()]
        right = raw[m.end():m.end() + 24]
        if re.search(r"[说道问答喊叫笑吼骂叹][：:，,]?", left + right):
            tag_hits += 1
    tag_ratio = tag_hits / max(1, len(dlg_matches))

    # 叙述文本（去掉对白）
    narration = _DIALOGUE_RE.sub("", raw)
    narration_chars = _nonspace_len(narration)
    narr_sents = split_sentences(narration) if narration.strip() else []

    # 段落
    para_chars = [_nonspace_len(p) for p in paras]
    para_sent_counts = [len(split_sentences(p)) for p in paras]
    single_para_ratio = (sum(1 for n in para_sent_counts if n <= 1) / max(1, len(paras)))

    # 感官 / 声效
    sound_n = _count_any(raw, SOUND_WORDS)
    visual_n = _count_any(raw, VISUAL_WORDS) + _count_any(raw, WEATHER_WORDS)
    sensory_per_1000 = (sound_n + visual_n) * 1000.0 / max(1, total)
    sound_per_1000 = sound_n * 1000.0 / max(1, total)

    # 视角 / 叙述者
    first_n = len(re.findall(r"我们|我", narration))
    first_person_ratio = min(1.0, first_n / max(1, narration_chars))
    narr_marker_n = _count_any(narration, NARRATOR_MARKERS)
    narrator_per_1000 = narr_marker_n * 1000.0 / max(1, narration_chars)
    explain_sents = sum(1 for s in narr_sents if any(w in s for w in EXPLAIN_MARKERS))
    explanation_ratio = explain_sents / max(1, len(narr_sents))

    # 词汇
    lex = _load_lexicon()
    ai_adverbs = list(lex.get("ai_adverbs", []) or [])
    simile_words = list(lex.get("simile_markers", []) or [])
    cliche_words = _flatten_strings(lex.get("cliche_phrases", {}))
    ai_word_per_1000 = (_count_any(raw, ai_adverbs) + _count_any(raw, cliche_words)) * 1000.0 / max(1, total)
    simile_per_1000 = _count_any(raw, simile_words) * 1000.0 / max(1, total)
    colloquial_per_1000 = _count_any(raw, COLLOQUIAL_WORDS) * 1000.0 / max(1, total)

    # 情绪
    emo_words = list(lex.get("emotion_words", []) or [])
    explicit_n = _count_any(raw, emo_words)
    explicit_per_1000 = explicit_n * 1000.0 / max(1, total)
    emo_sents = [s for s in sents if any(w in s for w in emo_words)]
    external_sents = [s for s in emo_sents if any(w in s for w in BODY_ACTION)]
    externalized_ratio = min(1.0, len(external_sents) / max(1, len(emo_sents))) if emo_sents else 0.0

    return {
        "sentence_rhythm": {
            "avg_sentence_chars": _round(statistics.mean(sent_lens), 2) if sent_lens else 0.0,
            "median_sentence_chars": _round(statistics.median(sent_lens), 1) if sent_lens else 0.0,
            "short_ratio": _round(sum(1 for n in sent_lens if n <= 12) / len(sent_lens), 3) if sent_lens else 0.0,
            "long_ratio": _round(sum(1 for n in sent_lens if n >= 30) / len(sent_lens), 3) if sent_lens else 0.0,
            "std_sentence_chars": _round(statistics.pstdev(sent_lens), 2) if len(sent_lens) > 1 else 0.0,
        },
        "paragraph_space": {
            "avg_para_chars": _round(statistics.mean(para_chars), 1) if para_chars else 0.0,
            "median_para_chars": _round(statistics.median(para_chars), 1) if para_chars else 0.0,
            "single_sentence_para_ratio": _round(single_para_ratio, 3),
        },
        "dialogue_style": {
            "dialogue_ratio": _round(dialogue_ratio, 3),
            "avg_dialogue_chars": _round(statistics.mean(dlg_lens), 1) if dlg_lens else 0.0,
            "question_ratio": _round(question_ratio, 3),
            "tag_ratio": _round(tag_ratio, 3),
            "dialogue_segments": len(dlg_segments),
        },
        "sensory_sound": {
            "sensory_per_1000": _round(sensory_per_1000, 2),
            "sound_per_1000": _round(sound_per_1000, 2),
            "visual_per_1000": _round(visual_n * 1000.0 / max(1, total), 2),
        },
        "pov_narrator": {
            "first_person_ratio": _round(first_person_ratio, 4),
            "narrator_marker_per_1000": _round(narrator_per_1000, 2),
            "explanation_ratio": _round(explanation_ratio, 3),
        },
        "lexicon": {
            "ai_word_per_1000": _round(ai_word_per_1000, 2),
            "simile_per_1000": _round(simile_per_1000, 2),
            "colloquial_per_1000": _round(colloquial_per_1000, 2),
        },
        "emotion_handling": {
            "explicit_per_1000": _round(explicit_per_1000, 2),
            "externalized_ratio": _round(externalized_ratio, 3),
            "emotion_sentences": len(emo_sents),
            "external_sentences": len(external_sents),
        },
        "summary": {
            "chars": total, "paragraphs": len(paras), "sentences": len(sents),
            "dialogue_segments": len(dlg_segments), "narration_chars": narration_chars,
        },
    }


def _in_range(value: float, rng: Dict[str, Any]) -> bool:
    lo = rng.get("min")
    hi = rng.get("max")
    if lo is not None and value < float(lo):
        return False
    if hi is not None and value > float(hi):
        return False
    return True


def _range_text(rng: Dict[str, Any]) -> str:
    lo = rng.get("min")
    hi = rng.get("max")
    if lo is not None and hi is not None:
        return f"{lo}–{hi}"
    if lo is not None:
        return f"≥{lo}"
    if hi is not None:
        return f"≤{hi}"
    return "不限"


def _fmt_metric(key: str, val: Any) -> str:
    if isinstance(val, (int, float)):
        if key.endswith("_ratio"):
            return f"{val * 100:.1f}%"
        return f"{val}"
    return str(val)


def _build_evidence(chapters: Sequence[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    """按参数收集 ≤30 字原文短引，带章节号。"""
    pools: Dict[str, List[Dict[str, Any]]] = {k: [] for k, *_ in PARAMS}
    lex = _load_lexicon()
    emo_words = list(lex.get("emotion_words", []) or [])
    ai_words = list(lex.get("ai_adverbs", []) or []) + list(lex.get("simile_markers", []) or [])
    sensory_words = SOUND_WORDS + VISUAL_WORDS + WEATHER_WORDS

    def add(key: str, ch: Dict[str, Any], quote: str) -> None:
        if len(pools[key]) >= 3:
            return
        q = trim_quote(quote, 30)
        if len(q) < 4:
            return
        if any(e.get("quote") == q for e in pools[key]):
            return
        pools[key].append({"chapter": ch.get("chapter_no"), "title": ch.get("title", ""), "quote": q})

    for ch in chapters:
        text = ch.get("text") or ""
        sents = split_sentences(text)
        paras = split_paragraphs(text)
        for p in paras:
            if len(pools["paragraph_space"]) >= 3:
                break
            ps = split_sentences(p)
            if 1 <= len(ps) <= 2 and 8 <= _nonspace_len(p) <= 48:
                add("paragraph_space", ch, p)
        for s in sents:
            n = _nonspace_len(s)
            if 6 <= n <= 24 and not _DIALOGUE_RE.search(s) and len(pools["sentence_rhythm"]) < 3:
                add("sentence_rhythm", ch, s)
            m = _DIALOGUE_RE.search(s)
            if m and len(pools["dialogue_style"]) < 3:
                add("dialogue_style", ch, s)
            if any(w in s for w in sensory_words) and len(pools["sensory_sound"]) < 3:
                add("sensory_sound", ch, s)
            if (any(w in s for w in NARRATOR_MARKERS) or re.search(r"我们|我", _DIALOGUE_RE.sub("", s))) \
                    and len(pools["pov_narrator"]) < 3 and not _DIALOGUE_RE.search(s):
                add("pov_narrator", ch, s)
            if (any(w in s for w in ai_words) or any(w in s for w in COLLOQUIAL_WORDS)) \
                    and len(pools["lexicon"]) < 3:
                add("lexicon", ch, s)
            if any(w in s for w in emo_words) and any(w in s for w in BODY_ACTION) \
                    and len(pools["emotion_handling"]) < 3:
                add("emotion_handling", ch, s)
        if all(len(v) >= 3 for v in pools.values()):
            # 仍继续检查后续章节没意义；但前面可能只凑到早期章节的引文，截断即可
            pass
    return pools


def _assertion_for(key: str, m: Dict[str, Any], cfg: Dict[str, Any], in_range: bool) -> str:
    """把数据写成一句可复核的断言（不写文学优劣）。"""
    tail = "落在题材基线内" if in_range else "偏离题材基线（以对标书自身为准或调整题材阈值）"
    if key == "sentence_rhythm":
        return (f"句子节奏以{('中短句' if m.get('short_ratio', 0) >= 0.35 else '中长句')}为主：平均句长 "
                f"{m.get('avg_sentence_chars')} 字，短句占 {_pct(m.get('short_ratio', 0))}%，"
                f"长句占 {_pct(m.get('long_ratio', 0))}%；{tail}。")
    if key == "paragraph_space":
        return (f"段落偏{('短、留白多' if m.get('avg_para_chars', 0) <= 80 else '长、信息密')}：平均段长 "
                f"{m.get('avg_para_chars')} 字，独句段占 {_pct(m.get('single_sentence_para_ratio', 0))}%；{tail}。")
    if key == "dialogue_style":
        return (f"对白占 {_pct(m.get('dialogue_ratio', 0))}%，平均单段对白 {m.get('avg_dialogue_chars')} 字，"
                f"问句占 {_pct(m.get('question_ratio', 0))}%，提示语覆盖 {_pct(m.get('tag_ratio', 0))}%；{tail}。")
    if key == "sensory_sound":
        return (f"感官词 {m.get('sensory_per_1000')} 个/千字，其中声音词 {m.get('sound_per_1000')} 个/千字；{tail}。")
    if key == "pov_narrator":
        return (f"叙述中第一人称占 {_pct(m.get('first_person_ratio', 0))}%，叙述者介入标记 "
                f"{m.get('narrator_marker_per_1000')} 个/千字，解释性叙述句占 {_pct(m.get('explanation_ratio', 0))}%；{tail}。")
    if key == "lexicon":
        return (f"词汇层面：AI 副词/套路词 {m.get('ai_word_per_1000')} 个/千字，比况词 {m.get('simile_per_1000')} 个/千字，"
                f"口语/方言词 {m.get('colloquial_per_1000')} 个/千字；{tail}。")
    if key == "emotion_handling":
        return (f"直白情绪词 {m.get('explicit_per_1000')} 个/千字，情绪句中带动作/身体外化的占 "
                f"{_pct(m.get('externalized_ratio', 0))}%；{tail}。")
    return tail


def build_spec(source: str, out_dir: str, book_map_path: str = "", genre: str = "",
               thresholds_path: str = "") -> Dict[str, Any]:
    if not Path(source).expanduser().exists():
        raise FileNotFoundError(f"找不到对标文件或目录：{source}")
    out = Path(out_dir).expanduser()
    files, raw_chapters = bs.load_book([source])
    chapters: List[Dict[str, Any]] = []
    for i, ch in enumerate(raw_chapters, 1):
        ch_no = ch.get("chapter_no")
        try:
            ch_no = int(ch_no)
        except Exception:
            ch_no = i
        chapters.append({
            "chapter_no": ch_no, "title": ch.get("title") or f"第{ch_no}章",
            "text": ch.get("text") or "",
        })
    if not chapters:
        raise ValueError("没有读到任何章节，请检查源文件")
    full_text = "\n".join(c["text"] for c in chapters)
    metrics = compute_metrics(full_text)
    evidence = _build_evidence(chapters)
    cfg = st.resolve(genre or None, thresholds_path or None, out)

    cards: List[Dict[str, Any]] = []
    for key, name, ico, metric_keys in PARAMS:
        pm = metrics.get(key, {}) or {}
        pth = (cfg["thresholds"].get("seven_params", {}) or {}).get(key, {}) or {}
        tol = (cfg["engine"].get("tolerance", {}) or {}).get(key, {}) or {}
        # 兼容 engine 放在 thresholds 里或独立 engine 两种写法
        if not tol:
            tol = (cfg["thresholds"].get("tolerance", {}) or {}).get(key, {}) or {}
        metric_rows: List[Dict[str, Any]] = []
        all_in = True
        for mk in metric_keys:
            val = pm.get(mk, 0.0)
            rng = pth.get(mk, {}) or {}
            if mk == "avg_sentence_chars":
                rng = pth.get("avg_sentence_chars", {"min": 10, "max": 30})
            if not rng:
                rng = {}
            ok = _in_range(val, rng) if rng else True
            if not ok:
                all_in = False
            t = tol.get(mk, 0.0)
            if isinstance(t, dict):
                t = t.get("abs", 0.0)
            tv = float(val) if isinstance(val, (int, float)) else 0.0
            tmin = max(0.0, tv - float(t or 0))
            tmax = tv + float(t or 0)
            if mk in RATIO_METRICS:
                tmax = min(1.0, tmax)
            metric_rows.append({
                "key": mk, "label": METRIC_LABELS.get(mk, mk), "value": val,
                "genre_range": rng, "genre_range_text": _range_text(rng) if rng else "不限",
                "in_genre_range": ok,
                "tolerance": t, "target": {"min": _round(tmin, 3), "max": _round(tmax, 3)},
            })
        cards.append({
            "key": key, "name": name, "icon": ico,
            "assertion": _assertion_for(key, pm, pth, all_in),
            "metrics": pm, "metric_checks": metric_rows,
            "status": "in_range" if all_in else "out_of_range",
            "thresholds": pth, "tolerance": tol,
            "evidence": evidence.get(key, []),
            "evidence_note": "" if evidence.get(key) else "自动命中不足，回原文人工补一条短引（≤30字）",
        })

    rep: Dict[str, Any] = {
        "schema_version": "1.0", "version": VERSION, "generated_at": _now(),
        "source": {"path": str(Path(source).expanduser()), "files": [str(f) for f in files],
                   "chapters": len(chapters), "chars": metrics["summary"]["chars"]},
        "book_map": str(Path(book_map_path).expanduser()) if book_map_path else "",
        "genre": {"id": cfg["genre_id"], "name": cfg["genre_name"], "source": cfg["source"]},
        "thresholds_config": {"path": cfg["config_path"], "note": cfg["note"]},
        "disclaimer": DISCLAIMER,
        "seven_params": cards,
        "raw_metrics": metrics,
        "summary": {
            "chapters": len(chapters), "chars": metrics["summary"]["chars"],
            "params_in_range": sum(1 for c in cards if c["status"] == "in_range"),
            "params_out_of_range": sum(1 for c in cards if c["status"] == "out_of_range"),
            "evidence_total": sum(len(c["evidence"]) for c in cards),
            "note": "七参数是写作参数，不是质量评分；out_of_range 只代表该书与题材通用阈值有偏差。",
        },
    }
    sdir = out / SPEC_DIRNAME
    sdir.mkdir(parents=True, exist_ok=True)
    (sdir / "style-spec.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    (sdir / "style-spec.md").write_text(render_spec_md(rep), encoding="utf-8")
    (sdir / "style-spec-brief.md").write_text(render_spec_brief(rep), encoding="utf-8")
    (sdir / "style-spec.html").write_text(render_spec_html(rep), encoding="utf-8")
    return rep


def load_spec(deep_dir: str) -> Dict[str, Any]:
    p = Path(deep_dir).expanduser() / SPEC_DIRNAME / "style-spec.json"
    if not p.exists():
        raise FileNotFoundError(f"找不到规格卡：{p}；先运行 deep_dive.py spec build")
    return _load_json(p)


# ---------------- 试稿对比 / 300 字逐行验货 ----------------
def compare_metrics(spec: Dict[str, Any], metrics: Dict[str, Any]) -> List[Dict[str, Any]]:
    """把试稿指标与规格卡 target（源书基线±tolerance）逐项对比。"""
    rows: List[Dict[str, Any]] = []
    param_by_key = {c["key"]: c for c in spec.get("seven_params", [])}
    for key, name, ico, metric_keys in PARAMS:
        card = param_by_key.get(key, {})
        chk = {m["key"]: m for m in card.get("metric_checks", [])}
        pm = metrics.get(key, {}) or {}
        for mk in metric_keys:
            val = pm.get(mk, 0.0)
            base = chk.get(mk, {})
            tgt = base.get("target") or {}
            lo, hi = tgt.get("min"), tgt.get("max")
            ok = True
            if isinstance(val, (int, float)):
                if lo is not None and val < lo:
                    ok = False
                if hi is not None and val > hi:
                    ok = False
            rows.append({
                "param": key, "param_name": name, "metric": mk, "label": METRIC_LABELS.get(mk, mk),
                "value": val, "source_baseline": base.get("value"),
                "target": tgt, "genre_range": base.get("genre_range_text", "不限"),
                "status": "pass" if ok else "warn",
                "volatile": mk in ("dialogue_ratio", "avg_dialogue_chars", "question_ratio", "tag_ratio",
                                    "avg_para_chars", "single_sentence_para_ratio", "sensory_per_1000",
                                    "sound_per_1000", "explicit_per_1000", "externalized_ratio",
                                    "ai_word_per_1000", "colloquial_per_1000", "first_person_ratio",
                                    "narrator_marker_per_1000", "explanation_ratio"),
            })
    return rows


def _line_actions(line: str) -> Tuple[List[str], List[str], bool, bool]:
    """对一行做技术动作标注：返回 actions, warnings, has_dialogue, is_narration。"""
    actions: List[str] = []
    warns: List[str] = []
    sents = split_sentences(line)
    lens = [_nonspace_len(s) for s in sents if _nonspace_len(s) > 0]
    avg = sum(lens) / len(lens) if lens else 0
    has_short = any(n <= 12 for n in lens)
    has_long = any(n >= 30 for n in lens)
    if lens:
        if avg <= 14 and has_short:
            actions.append("短句推进")
        elif avg >= 30 or has_long:
            actions.append("长句铺陈")
        if has_short and has_long:
            actions.append("长短交错")
    if len(sents) <= 1 and _nonspace_len(line) <= 36:
        actions.append("独句成段")
    has_dialogue = bool(_DIALOGUE_RE.search(line))
    if has_dialogue:
        actions.append("对白推进")
        if re.search(r"[？?]", line):
            actions.append("问句留钩")
    if "……" in line or "…" in line or "——" in line:
        actions.append("省略/破折留白")
    if any(w in line for w in BODY_ACTION):
        actions.append("动作/身体外化")
    if any(w in line for w in SOUND_WORDS):
        actions.append("声音落点")
    if any(w in line for w in VISUAL_WORDS + WEATHER_WORDS):
        actions.append("视觉/环境落点")
    lex = _load_lexicon()
    ai_words = list(lex.get("ai_adverbs", []) or []) + list(lex.get("simile_markers", []) or [])
    cliches = _flatten_strings(lex.get("cliche_phrases", {}))
    emo_words = list(lex.get("emotion_words", []) or [])
    if any(w in line for w in ai_words):
        warns.append("AI 高频副词/比况词")
    if any(w in line for w in cliches):
        warns.append("套路短语")
    # 仅当情绪词与身体动作不共存时提示“直白”
    if any(w in line for w in emo_words) and not any(w in line for w in BODY_ACTION):
        warns.append("情绪直白（缺动作/细节承载）")
    if not has_dialogue and any(w in line for w in NARRATOR_MARKERS) and any(w in line for w in EXPLAIN_MARKERS):
        warns.append("叙述者解释介入")
    return actions, warns, has_dialogue, not has_dialogue


def verify_draft(spec: Dict[str, Any], draft_text: str, chars: int = 300, title: str = "",
                 imitation: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    sample = take_chars(draft_text, max(100, int(chars)))
    metrics = compute_metrics(sample)
    checks = compare_metrics(spec, metrics)

    # 逐行（段落；若只有一段则按句）
    raw_lines = [p.strip() for p in re.split(r"\r?\n+", sample) if p.strip()]
    if len(raw_lines) <= 1:
        raw_lines = split_sentences(sample)
    lines: List[Dict[str, Any]] = []
    for i, line in enumerate(raw_lines, 1):
        actions, warns, has_dlg, is_narr = _line_actions(line)
        status = "warn" if warns else "pass"
        advice = ""
        if warns:
            bits = []
            if "AI 高频副词/比况词" in warns:
                bits.append("删掉一半“缓缓/微微/仿佛”等词，换成具体动作或物件")
            if "套路短语" in warns:
                bits.append("把套话改成具体可见的细节或人物反应")
            if "情绪直白（缺动作/细节承载）" in warns:
                bits.append("把情绪词改成手/眼/呼吸/停顿等可拍动作")
            if "叙述者解释介入" in warns:
                bits.append("删解释旁白，让读者从动作和对白自己得出")
            advice = "；".join(bits)
        lines.append({
            "line": i, "text": line[:120] + ("…" if len(line) > 120 else ""), "chars": _nonspace_len(line),
            "sentences": len(split_sentences(line)), "dialogue": has_dlg, "kind": "对白/混合" if has_dlg else "叙述",
            "actions": actions, "warnings": warns, "status": status, "advice": advice,
        })

    # 参数汇总
    by_param: Dict[str, Dict[str, Any]] = {}
    for row in checks:
        p = row["param"]
        d = by_param.setdefault(p, {"param": p, "name": row["param_name"], "status": "pass", "warns": []})
        if row["status"] == "warn":
            d["status"] = "warn"
            d["warns"].append(row["label"])
    param_rows = list(by_param.values())

    # 拟合分：非高频波动项扣 6，波动项扣 3，每参数最多扣 12；原文若 300 字很短，只作初筛
    penalty = 0.0
    penalized_params: Dict[str, float] = {}
    for row in checks:
        if row["status"] != "warn":
            continue
        p = row["param"]
        w = 3.0 if row.get("volatile") else 6.0
        left = 12.0 - penalized_params.get(p, 0.0)
        add = min(w, max(0.0, left))
        penalized_params[p] = penalized_params.get(p, 0.0) + add
        penalty += add
    # 行级严重问题额外扣分（AI/套路/解释；每行最多 1.5）
    for ln in lines:
        for w in ln["warnings"]:
            if w in ("AI 高频副词/比况词", "套路短语", "叙述者解释介入"):
                penalty += 1.5
    score = max(0.0, min(100.0, round(100.0 - penalty, 1)))
    if score >= 75:
        verdict = "通过（试稿初筛）"
    elif score >= 55:
        verdict = "需修改"
    else:
        verdict = "打回重写"

    # 针对未达标参数的改写指令
    fixes: List[str] = []
    for row in checks:
        if row["status"] != "warn":
            continue
        tgt = row.get("target") or {}
        direction = ""
        if isinstance(row.get("value"), (int, float)) and tgt.get("min") is not None and row["value"] < tgt["min"]:
            direction = "low"
        elif isinstance(row.get("value"), (int, float)) and tgt.get("max") is not None and row["value"] > tgt["max"]:
            direction = "high"
        lo_s = _fmt_metric(row["metric"], tgt.get("min")) if row["metric"].endswith("_ratio") else tgt.get("min")
        hi_s = _fmt_metric(row["metric"], tgt.get("max")) if row["metric"].endswith("_ratio") else tgt.get("max")
        fixes.append(f"{row['label']}：试稿 {_fmt_metric(row['metric'], row['value'])}，"
                     f"目标 {lo_s}–{hi_s}（源书基线 {_fmt_metric(row['metric'], row.get('source_baseline'))}）"
                     f"→ {_fix_advice(row['metric'], direction)}")
    # v3.28：拆解→仿写桥接检查（可选；有 narrator/coding/style-gap 产物才跑）
    imitation_checks: List[Dict[str, Any]] = []
    if isinstance(imitation, dict) and imitation.get("available"):
        try:
            import imitation_bridge as _ib
            icheck = _ib.check_draft(imitation, sample)
            imitation_checks = icheck.get("checks") or []
            for c in imitation_checks:
                if c.get("status") == "warn":
                    fixes.append(f"[仿写桥接·{c.get('label')}] {c.get('message')} → {c.get('advice')}")
            if any(c.get("status") == "warn" for c in imitation_checks) and verdict == "通过（试稿初筛）":
                verdict = "需修改（仿写桥接预警）"
        except Exception as e:  # 桥接异常不阻断七参数验货
            imitation_checks = [{"area": "bridge", "status": "info", "label": "桥接检查异常",
                                 "message": str(e), "advice": "检查 imitation_bridge.py 与拆解 JSON 是否可读",
                                 "value": None, "target": None, "source": ""}]

    return {
        "schema_version": "1.0", "version": VERSION, "generated_at": _now(), "title": title or "试稿300字验货",
        "chars_requested": chars, "chars_sampled": metrics["summary"]["chars"], "truncated": _nonspace_len(draft_text) > metrics["summary"]["chars"],
        "sample_text": sample, "verdict": verdict, "fit_score": score,
        "param_checks": param_rows, "metric_checks": checks, "lines": lines,
        "imitation_used": bool(imitation_checks), "imitation_checks": imitation_checks,
        "fixes": fixes, "notes": [
            "只截取前 300 个非空白字符做试稿初筛；短样本的占比类指标波动较大，不能替代全章门禁。",
            "逐行标注是启发式技术动作标签，不是文学优劣判断；出现 warn 时按建议回看原句。",
            "正式验收：先过 spec verify 初筛，再用 gate_audit.py + originality.py + coach review。",
        ],
    }


def _fix_advice(metric: str, direction: str = "") -> str:
    low = "偏低" if direction != "high" else "偏高"
    base = {
        "avg_sentence_chars": "句子偏短：合并同一动作的碎句，在压迫/异象处补一句长句" if direction == "low" else "句子偏长：动作处拆成 1–2 个短句，长句留给压迫/异象",
        "short_ratio": "增加短句落点（动作、对白、转折各留一句短句）" if direction == "low" else "减少碎句，把同一动作的短句合并",
        "long_ratio": "把超过 30 字的长句拆成 2–3 个动作/信息句" if direction != "low" else "在压迫/异象/长镜头处补一句长句拉开呼吸",
        "avg_para_chars": "按镜头/动作/新线索断段，避免一段超过 4 行" if direction != "low" else "段落过碎：把同一镜头/同一动作的段落合并",
        "single_sentence_para_ratio": "关键情绪峰值或转折处独句成段，其他段落合并信息" if direction == "low" else "减少连续独句段，按镜头/动作/新线索成段"
        ,
        "dialogue_ratio": "增加对白，让冲突由角色自己说出，不要用旁白转述" if direction == "low" else "减少对白，把解释性台词转成动作或场景事实",
        "avg_dialogue_chars": "对白过短：补足信息、停顿与潜台词，避免只蹦短词" if direction == "low" else "拆短台词，加入停顿/打断/答非所问",
        "question_ratio": "减少连续问句，或改成陈述后留半句" if direction != "low" else "关键时刻用问句留钩，但不要让对白变成审讯",
        "tag_ratio": "补足提示语或动作标签，避免无主对白" if direction == "low" else "删重复“他说/她说”，提示语能用动作替代就用动作",
        "sensory_per_1000": "补 1–2 个具体声/光/触感细节，不要堆形容词" if direction != "high" else "删掉装饰性感官词，只留推动情绪/线索的 1 个细节",
        "sound_per_1000": "在动作或转折处加一个可听见的声响（脚步/门响/呼吸/器物声）" if direction != "high" else "声音词过密：删装饰性拟声，只留关键动作声",
        "first_person_ratio": "限制“我”在叙述中的频率，多让动作和物件承担视角" if direction != "low" else "如果目标书是第一人称，补足“我”的观察与判断，不要滑成纯客观镜头",
        "narrator_marker_per_1000": "删“其实/显然/不得不说”等叙述者插话，让场景事实自己说话" if direction != "low" else "叙述过于冷硬：在必要处补一句克制的叙述者判断，别让读者迷路",
        "explanation_ratio": "把解释句改成场景事实/对白/动作，不同时替读者总结" if direction != "low" else "设定/因果跳得太快：补一句必要解释或让角色问出来",
        "ai_word_per_1000": "删减“缓缓/微微/仿佛/宛如”等高频词，换具体动作或直接写结果" if direction != "low" else "词汇偏干：按人物身份补少量口语/生活化动词，但不堆形容词",
        "simile_per_1000": "少用“仿佛/宛若/如同”等明喻，把比喻换成具体动作或物件" if direction != "low" else "比喻太少导致画面死板：在关键意象处补一个有生活质感的比喻，不用陈词",
        "colloquial_per_1000": "口语/方言偏少：按角色身份补口气词与生活化说法" if direction == "low" else "口语/方言偏多：删口头禅，叙述与对白按身份分层",
        "explicit_per_1000": "减少“愤怒/悲伤/痛苦”等直白词，让动作和细节承载情绪" if direction != "low" else "情绪过冷：关键转折处点明一次情绪或让身体反应更明确",
        "externalized_ratio": "情绪句补手/眼/呼吸/停顿等身体动作，别只报情绪名" if direction == "low" else "情绪句动作过密：删掉重复的小动作，保留最准的那一个",
    }
    return base.get(metric, f"按规格卡目标回改这一参数（当前{low}）")


def render_spec_brief(rep: Dict[str, Any]) -> str:
    s = rep.get("summary", {})
    g = rep.get("genre", {})
    lines = [
        f"# 七参数规格卡（一页版）· {rep.get('source', {}).get('chapters')} 章",
        "",
        f"- 题材阈值：{g.get('name')}（来源：{g.get('source')}）｜参数在基线内：{s.get('params_in_range')}/7",
        f"- 免责声明：{rep.get('disclaimer')}",
        "",
        "| 参数 | 断言（数据） | 原文短引（≤30字） |",
        "|---|---|---|",
    ]
    for c in rep.get("seven_params", []):
        ev = c.get("evidence") or []
        q = "；".join(f"第{e.get('chapter')}章「{e.get('quote')}」" for e in ev[:1]) or c.get("evidence_note", "—")
        lines.append(f"| {c.get('icon')} {c.get('name')} | {c.get('assertion')} | {q} |")
    lines += ["", "> 读取：`spec/style-spec.json`；试稿验货：`deep_dive.py spec verify <deep-dive> --draft <试稿.txt>`"]
    return "\n".join(lines) + "\n"


def render_spec_md(rep: Dict[str, Any]) -> str:
    s = rep.get("summary", {})
    g = rep.get("genre", {})
    lines = [
        "# 七参数规格卡（Style Spec）", "",
        f"> 版本：v{rep.get('version')} ｜ 生成：{rep.get('generated_at')}",
        f"> 源书：{rep.get('source', {}).get('path')} ｜ {s.get('chapters')} 章 / {s.get('chars')} 字",
        f"> 题材：{g.get('name')}（`{g.get('id')}`，来源：{g.get('source')}）｜阈值文件：`{rep.get('thresholds_config', {}).get('path')}`",
        f"> 参数在题材基线内：{s.get('params_in_range')}/7；偏离：{s.get('params_out_of_range')}/7", "",
        f"**边界**：{rep.get('disclaimer')}", "",
    ]
    for c in rep.get("seven_params", []):
        lines += [f"## {c.get('icon')} {c.get('name')}", "", f"**断言**：{c.get('assertion')}", "",
                  "| 指标 | 源书数据 | 题材基线 | 试稿目标（源书±容差） | 状态 |", "|---|---|---|---|---|"]
        for m in c.get("metric_checks", []):
            tgt = m.get("target") or {}
            lines.append(f"| {m.get('label')} | {_fmt_metric(m.get('key'), m.get('value'))} | {m.get('genre_range_text')} | "
                         f"{tgt.get('min')}–{tgt.get('max')} | {'✅ 内' if m.get('in_genre_range') else '⚠️ 偏离'} |")
        lines.append("")
        ev = c.get("evidence") or []
        if ev:
            lines.append("**原文证据（≤30字）**")
            for e in ev:
                lines.append(f"- 第{e.get('chapter')}章：{e.get('quote')}")
        else:
            lines.append(f"**原文证据**：{c.get('evidence_note')}")
        lines.append("")
    lines += ["## 原始指标 JSON", "", "```json", json.dumps(rep.get("raw_metrics", {}), ensure_ascii=False, indent=2), "```", ""]
    return "\n".join(lines) + "\n"


def render_spec_html(rep: Dict[str, Any]) -> str:
    s = rep.get("summary", {})
    g = rep.get("genre", {})
    cards_html: List[str] = []
    for c in rep.get("seven_params", []):
        rows = []
        for m in c.get("metric_checks", []):
            tgt = m.get("target") or {}
            cls = "ok" if m.get("in_genre_range") else "warn"
            rows.append(
                f"<tr><td>{_esc(m.get('label'))}</td><td>{_esc(_fmt_metric(m.get('key'), m.get('value')))}</td>"
                f"<td>{_esc(m.get('genre_range_text'))}</td><td>{_esc(tgt.get('min'))}–{_esc(tgt.get('max'))}</td>"
                f"<td class='{cls}'>{'✅ 内' if m.get('in_genre_range') else '⚠️ 偏离'}</td></tr>"
            )
        ev = c.get("evidence") or []
        ev_html = "".join(
            f"<li>第{_esc(e.get('chapter'))}章：{_esc(e.get('quote'))}</li>" for e in ev
        ) or f"<li class='muted'>{_esc(c.get('evidence_note'))}</li>"
        cards_html.append(
            f"<details class='param' open><summary><span class='ico'>{_esc(c.get('icon'))}</span> "
            f"{_esc(c.get('name'))} <span class='pill {'ok' if c.get('status') == 'in_range' else 'warn'}'>"
            f"{'在基线内' if c.get('status') == 'in_range' else '偏离基线'}</span></summary>"
            f"<p class='assert'>{_esc(c.get('assertion'))}</p>"
            f"<div class='scroll'><table><thead><tr><th>指标</th><th>源书数据</th><th>题材基线</th><th>试稿目标</th><th>状态</th></tr></thead>"
            f"<tbody>{''.join(rows)}</tbody></table></div>"
            f"<p class='ev-title'>原文证据（≤30字）</p><ul class='ev'>{ev_html}</ul></details>"
        )
    body = f"""
<header><h1>📐 七参数规格卡</h1>
<p>源书：{_esc(rep.get('source', {}).get('path'))} ｜ {_esc(s.get('chapters'))} 章 / {_esc(s.get('chars'))} 字</p>
<p>题材：{_esc(g.get('name'))}（{_esc(g.get('id'))}，来源 {_esc(g.get('source'))}） ｜ 阈值：<code>{_esc(rep.get('thresholds_config', {}).get('path'))}</code> ｜ 生成：{_esc(rep.get('generated_at'))}</p></header>
<div class="stats"><div class="stat"><b>{_esc(s.get('params_in_range'))}/7</b><span>在题材基线内</span></div>
<div class="stat"><b>{_esc(s.get('params_out_of_range'))}</b><span>偏离题材基线</span></div>
<div class="stat"><b>{_esc(s.get('evidence_total'))}</b><span>条原文短引</span></div>
<div class="stat"><b>7</b><span>写作参数</span></div></div>
<p class="note">⚠️ {_esc(rep.get('disclaimer'))} 使用 <code>deep_dive.py spec verify &lt;deep-dive&gt; --draft &lt;试稿.txt&gt;</code> 做 300 字逐行验货。</p>
{''.join(cards_html)}
<script>
(function(){{var b=document.getElementById('btn-toggle');if(!b)return;var open=true;b.addEventListener('click',function(){{open=!open;document.querySelectorAll('details.param').forEach(function(d){{d.open=open}});b.textContent=open?'收起全部':'展开全部';}});}})();
</script>
"""
    # 加一个展开/收起按钮（小 JS，无外部依赖）
    body = body.replace('<div class="stats">', '<div class="toolbar"><button id="btn-toggle" type="button">收起全部</button></div><div class="stats">', 1)
    return _page(f"七参数规格卡 · {g.get('name', '')}", body, extra_css=_spec_css())


def _spec_css() -> str:
    return """
:root{--ink:#1f2933;--muted:#6b7280;--line:#d9d2c3;--paper:#fbf8f1;--card:#fffdf8;--accent:#7c4a2d;--gold:#a87932;--ok:#1f7a4d;--warn:#b45309}
body{margin:0;background:var(--paper);color:var(--ink);font-family:"Noto Sans SC","Microsoft YaHei",system-ui,sans-serif;line-height:1.7}
.wrap{max-width:1080px;margin:0 auto;padding:22px 16px 56px}
header{background:linear-gradient(135deg,#2f241c,#5b3a26 55%,#7c4a2d);color:#fff8ea;border-radius:16px;padding:22px 24px}
header h1{margin:0 0 8px;font-size:26px}header p{margin:4px 0;color:#f3e6d3;font-size:13px}header code{color:#ffe7bf}
.stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin:14px 0}
.stat{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px;text-align:center}
.stat b{display:block;font-size:22px;color:var(--accent)}.stat span{font-size:12px;color:var(--muted)}
.toolbar{margin:7px 0}.toolbar button{border:1px solid var(--line);background:var(--card);border-radius:8px;padding:5px 12px;cursor:pointer}
.note{font-size:12.5px;color:var(--muted);background:#fff9ec;border-left:4px solid var(--gold);padding:8px 12px;border-radius:6px}
details.param{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px 16px;margin:12px 0}
details.param summary{cursor:pointer;font-weight:700;font-size:17px;color:#4b2f1c;display:flex;align-items:center;gap:6px;flex-wrap:wrap}
details.param summary .ico{font-size:20px}.pill{font-size:11px;border-radius:999px;padding:2px 8px;font-weight:500}
.pill.ok{background:#e8f5ee;color:var(--ok)}.pill.warn{background:#fff1dc;color:var(--warn)}
.assert{margin:8px 0;font-size:14px}.scroll{overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:13px}
th,td{border-bottom:1px solid var(--line);padding:6px 8px;text-align:left}th{background:#f6f3ec;color:#5a4634}
td.ok{color:var(--ok)}td.warn{color:var(--warn)}.ev-title{margin:10px 0 4px;font-size:13px;font-weight:700}.ev{margin:0;padding-left:18px;font-size:13px}.muted{color:var(--muted)}
footer{font-size:12px;color:var(--muted);margin-top:18px}.back{position:fixed;right:18px;bottom:18px;border:1px solid var(--line);background:var(--card);border-radius:999px;padding:8px 14px;cursor:pointer}
@media(max-width:640px){.stats{grid-template-columns:repeat(2,1fr)}}
"""


def _page(title: str, body: str, extra_css: str = "", back_href: str = "../index.html") -> str:
    html = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"/><meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>{_esc(title)}</title><style>{_spec_css()}{extra_css}</style></head>
<body><div class="wrap">{body}
<footer>novel-style-forge · style-spec v{VERSION} ｜ 自包含 HTML5，无外部依赖 ｜ <a href="{_esc(back_href)}">返回项目总入口</a></footer>
<button class="back" onclick="window.scrollTo({{top:0,behavior:'smooth'}})">↑ 回到顶部</button>
</div></body></html>"""
    try:
        import report_policy as _rp
        html = _rp.inject_html(html, "spec")
    except Exception:
        pass
    return html


def render_verify_md(rep: Dict[str, Any]) -> str:
    lines = [
        f"# 300 字逐行验货 · {rep.get('title')}", "",
        f"> 生成：{rep.get('generated_at')} ｜ 取样：{rep.get('chars_sampled')} 字 ｜ 结论：**{rep.get('verdict')}**（拟合分 {rep.get('fit_score')}/100）", "",
        "## 参数对照", "", "| 参数 | 试稿值 | 源书基线 | 目标区间 | 结果 |", "|---|---|---|---|---|",
    ]
    for r in rep.get("metric_checks", []):
        t = r.get("target") or {}
        lines.append(f"| {r.get('label')} | {_fmt_metric(r.get('metric'), r.get('value'))} | {_fmt_metric(r.get('metric'), r.get('source_baseline'))} | "
                     f"{t.get('min')}–{t.get('max')} | {'✅' if r.get('status') == 'pass' else '⚠️'} |")
    lines += ["", "## 逐行标注", "", "| 行 | 文本（截断） | 字数 | 类型 | 技术动作 | 提醒 | 改法 |", "|---|---|---|---|---|---|---|"]
    for ln in rep.get("lines", []):
        lines.append(f"| {ln.get('line')} | {ln.get('text')} | {ln.get('chars')} | {ln.get('kind')} | "
                     f"{'、'.join(ln.get('actions') or []) or '—'} | {'；'.join(ln.get('warnings') or []) or '—'} | {ln.get('advice') or '—'} |")
    if rep.get("fixes"):
        lines += ["", "## 改写指令", ""] + [f"- {x}" for x in rep["fixes"]]
    if rep.get("imitation_checks"):
        lines += ["", "## 🧩 仿写桥接检查（拆解约束自动验货）", "",
                  "| 区域 | 检查项 | 结果 | 说明 | 改法 |", "|---|---|---|---|---|"]
        for c in rep["imitation_checks"]:
            icon = "⚠️" if c.get("status") == "warn" else ("✅" if c.get("status") == "pass" else "ℹ️")
            lines.append(f"| {c.get('area')} | {c.get('label')} | {icon} {c.get('status')} | {c.get('message')} | {c.get('advice') or '—'} |")
    lines += ["", "## 边界", ""] + [f"- {x}" for x in rep.get("notes", [])]
    return "\n".join(lines) + "\n"


def render_verify_html(rep: Dict[str, Any]) -> str:
    metric_rows = "".join(
        f"<tr><td>{_esc(r.get('label'))}</td><td>{_esc(_fmt_metric(r.get('metric'), r.get('value')))}</td>"
        f"<td>{_esc(_fmt_metric(r.get('metric'), r.get('source_baseline')))}</td>"
        f"<td>{_esc((r.get('target') or {}).get('min'))}–{_esc((r.get('target') or {}).get('max'))}</td>"
        f"<td class='{'ok' if r.get('status') == 'pass' else 'warn'}'>{'✅' if r.get('status') == 'pass' else '⚠️'}</td></tr>"
        for r in rep.get("metric_checks", [])
    )
    line_rows = []
    for ln in rep.get("lines", []):
        acts = "".join(f"<span class='tag'>{_esc(a)}</span>" for a in (ln.get("actions") or [])) or "<span class='muted'>—</span>"
        warns = "".join(f"<div class='warn'>⚠️ {_esc(w)}</div>" for w in (ln.get("warnings") or [])) or "<span class='muted'>—</span>"
        line_rows.append(
            f"<tr><td>{_esc(ln.get('line'))}</td><td class='txt'>{_esc(ln.get('text'))}<div class='muted'>{_esc(ln.get('kind'))} · {_esc(ln.get('chars'))} 字 · {_esc(ln.get('sentences'))} 句</div></td>"
            f"<td>{acts}</td><td>{warns}</td><td class='txt'>{_esc(ln.get('advice') or '—')}</td></tr>"
        )
    fixes = "".join(f"<li>{_esc(x)}</li>" for x in rep.get("fixes", [])) or "<li>参数均在目标区间内，保持当前写法。</li>"
    notes = "".join(f"<li>{_esc(x)}</li>" for x in rep.get("notes", []))
    imitation_html = ""
    if rep.get("imitation_checks"):
        rows = []
        for c in rep["imitation_checks"]:
            st = c.get("status")
            icon = "⚠️" if st == "warn" else ("✅" if st == "pass" else "ℹ️")
            cls = "warn" if st == "warn" else ("ok" if st == "pass" else "muted")
            rows.append(
                f"<tr><td>{_esc(c.get('area'))}</td><td>{_esc(c.get('label'))}</td>"
                f"<td class='{cls}'>{icon} {_esc(st)}</td><td class='txt'>{_esc(c.get('message'))}</td>"
                f"<td class='txt'>{_esc(c.get('advice') or '—')}</td></tr>")
        imitation_html = ("<section><h2>🧩 仿写桥接检查（拆解约束自动验货）</h2><div class='scroll'><table>"
                          "<thead><tr><th>区域</th><th>检查项</th><th>结果</th><th>说明</th><th>改法</th></tr></thead>"
                          f"<tbody>{''.join(rows)}</tbody></table></div></section>")
    verdict_cls = "ok" if "通过" in str(rep.get("verdict")) else ("warn" if "需修改" in str(rep.get("verdict")) else "bad")
    body = f"""
<header><h1>🔬 300 字逐行验货</h1><p>{_esc(rep.get('title'))} ｜ 取样 {_esc(rep.get('chars_sampled'))} 字 ｜ {_esc(rep.get('generated_at'))}</p>
<p>结论：<span class="pill {verdict_cls}">{_esc(rep.get('verdict'))}</span> ｜ 拟合分 <b>{_esc(rep.get('fit_score'))}/100</b></p></header>
<section><h2>📊 参数对照</h2><div class="scroll"><table><thead><tr><th>指标</th><th>试稿值</th><th>源书基线</th><th>目标区间</th><th>结果</th></tr></thead>
<tbody>{metric_rows}</tbody></table></div></section>
<section><h2>🧾 逐行标注（300 字样段）</h2><div class="scroll"><table><thead><tr><th>#</th><th>文本</th><th>技术动作</th><th>提醒</th><th>改法</th></tr></thead>
<tbody>{''.join(line_rows)}</tbody></table></div></section>
{imitation_html}
<section><h2>🛠️ 改写指令</h2><ol>{fixes}</ol><h2>📎 边界</h2><ul class="notes">{notes}</ul></section>
"""
    return _page(f"300字验货 · {rep.get('title')}", body, back_href="../../index.html")


# ---------------- 占位页（未提供试稿时） ----------------
PLACEHOLDER_MARK = "<!-- NSFORGE:PLACEHOLDER -->"

_PLACEHOLDER_BODY = """
<div class="ph-box">
  <div class="ph-tag">占位页 · 待补试稿</div>
  <h2>这一页为什么是空的</h2>
  <p>300 字逐行验货必须针对<b>真实试稿</b>才有意义：它要做的是把试稿前 300 个非空白字符拆到段落/句子，逐行标技术动作、提醒、改法，再和七参数规格卡对比算拟合分。没有试稿时，任何“结论 / 拟合分 / 逐行标注”都只能编，所以这里只留说明，不填数据。</p>

  <h2>补上这一步要做什么</h2>
  <ol>
    <li>准备一稿试稿（txt 或 md，≥300 字），同题仿写或异题移植都行。</li>
    <li>在项目目录跑：<code>deep_dive.py spec verify &lt;deep-dive&gt; --draft &lt;试稿.txt&gt;</code>（取样字数可加 <code>--chars 300</code>）。</li>
    <li>产物会覆盖本页：<code>spec/verify/verify-300.{json,md,html}</code>；重跑 <code>deep_dive.py index</code> 刷新总入口。</li>
    <li>看完逐行标注按“改写指令”改一轮，再跑一次，直到结论为“通过”。</li>
  </ol>

  <h2>跑完会得到什么</h2>
  <ul>
    <li>参数对照表：句长节奏、段落留白、对话占比、声效配比、视角介入、词汇偏好、情绪处理，逐项给试稿值 / 源书基线 / 目标区间 / 是否达标。</li>
    <li>逐行标注：每段（单段按句）标技术动作、提醒、改法。</li>
    <li>拟合分与结论：分档阈值来自 <code>assets/style-thresholds.json</code> 的 <code>coach</code> 段（验货字数、通过分、打回分、最大轮次），可按题材覆盖。</li>
  </ul>

  <h2>边界（别把初筛当结论）</h2>
  <ul>
    <li>300 字验货只是“技术动作体检”，不等于全章质量分；正式提交前仍要跑 <code>gate_audit.py</code> 与 <code>originality.py</code>。</li>
    <li>“是否真的换题”脚本证明不了，要作者自己确认。</li>
    <li>不要为了分数把稿子改得机械。</li>
  </ul>

  <h2>上游依赖</h2>
  <p>本页依赖 <a href="../style-spec.html">📐 七参数规格卡</a>：先有 <code>spec/style-spec.json</code>，验货才有基线可比。规格卡没生成时先跑 <code>deep_dive.py spec build &lt;源&gt; --out &lt;deep-dive&gt;</code>。</p>
</div>
"""

_PLACEHOLDER_CSS = """
.ph-box{background:var(--card);border:1px dashed var(--gold);border-radius:14px;padding:16px 18px;margin:14px 0}
.ph-tag{display:inline-block;background:#fff1dc;color:var(--warn);border-radius:999px;padding:2px 10px;font-size:12px;font-weight:700}
.ph-box h2{font-size:17px;color:#4b2f1c;margin:16px 0 6px;border-left:4px solid var(--gold);padding-left:8px}
.ph-box p,.ph-box li{font-size:13.5px}
.ph-box code{background:#f3eadb;border-radius:4px;padding:1px 5px;font-size:12.5px}
"""


def _project_label(deep: Path) -> str:
    """优先读项目根 project.json 的书名，读不到退回目录名。"""
    try:
        meta = json.loads((Path(deep).resolve().parent / "project.json").read_text(encoding="utf-8"))
        name = str(meta.get("name") or "").strip()
        if name:
            return name
    except Exception:
        pass
    return Path(deep).resolve().parent.name if Path(deep).name == "deep-dive" else Path(deep).name


def render_placeholder_html(deep: Path, reason: str = "") -> str:
    body = f"""
<header><h1>🧪 300 字逐行验货 · 占位页</h1>
<p>项目：{_esc(_project_label(deep))} ｜ 状态：待补试稿 ｜ 说明：只做提示，不产出验货结论</p>
<p>原因：{_esc(reason or '未提供试稿，未跑验货')}</p></header>
{PLACEHOLDER_MARK}
{_PLACEHOLDER_BODY}
"""
    return _page("300字验货 · 占位页", body, extra_css=_PLACEHOLDER_CSS, back_href="../../index.html")


def render_placeholder_md(deep: Path, reason: str = "") -> str:
    return "\n".join([
        "# 300 字逐行验货 · 占位页（待补试稿）", "",
        PLACEHOLDER_MARK, "",
        f"> 项目：{_project_label(deep)} ｜ 原因：{reason or '未提供试稿，未跑验货'}", "",
        "## 这一页为什么是空的", "",
        "300 字逐行验货必须针对真实试稿：它把试稿前 300 个非空白字符逐行标技术动作/提醒/改法，再和七参数规格卡对比算拟合分。没有试稿时，结论与分数只能编，所以本页只留说明。", "",
        "## 补上这一步", "",
        "1. 准备 ≥300 字试稿（txt/md）。",
        "2. `deep_dive.py spec verify <deep-dive> --draft <试稿.txt>`。",
        "3. 产物覆盖本页：`spec/verify/verify-300.{json,md,html}`，再跑 `deep_dive.py index`。",
        "4. 按“改写指令”改一轮重跑，直到结论为“通过”。", "",
        "## 边界", "",
        "- 只是技术动作初筛，不等于全章质量分；提交前仍跑 `gate_audit.py`、`originality.py`。",
        "- “是否真的换题”要作者确认；不要为了分数把稿子改机械。", "",
    ])


# ---------------- CLI ----------------
def add_spec_subparser(parser: argparse.ArgumentParser) -> None:
    sub = parser.add_subparsers(dest="spec_command", required=True)
    pb = sub.add_parser("build", help="生成七参数规格卡（断言+证据+数据）")
    pb.add_argument("source", help="对标文件或目录")
    pb.add_argument("--out", required=True, help="deep-dive 输出目录")
    pb.add_argument("--book-map", default="", help="book_scan 生成的 book-map.json（可选）")
    pb.add_argument("--genre", default="", help="题材 id/中文名/别名（省略则尝试读 tags 画像，否则 default）")
    pb.add_argument("--thresholds", default="", help="自定义 style-thresholds.json 路径")

    pv = sub.add_parser("verify", help="对试稿前 N 字（默认 300）逐行标注并与规格卡对比；--placeholder 只出占位说明页")
    pv.add_argument("deep", help="deep-dive 输出目录（需已有 spec/style-spec.json）")
    pv.add_argument("--draft", default="", help="试稿 txt/md 文件；不给则只写占位说明页")
    pv.add_argument("--placeholder", action="store_true", help="只写占位说明页（不跑验货、不留假数据）")
    pv.add_argument("--chars", type=int, default=300, help="取样字数（默认 300）")
    pv.add_argument("--out", default="", help="验货输出目录（默认 <deep-dive>/spec/verify）")
    pv.add_argument("--title", default="", help="验货标题（默认取文件名）")

    pt = sub.add_parser("thresholds", help="查看当前题材生效的阈值配置")
    pt.add_argument("--genre", default="", help="题材 id/中文名/别名")
    pt.add_argument("--thresholds", default="", help="自定义 style-thresholds.json 路径")
    pt.add_argument("--deep", default="", help="deep-dive 目录（可选，自动读标签画像）")


def dispatch_spec(args: argparse.Namespace) -> int:
    cmd = getattr(args, "spec_command", "")
    if cmd == "build":
        rep = build_spec(args.source, args.out, book_map_path=getattr(args, "book_map", "") or "",
                         genre=getattr(args, "genre", "") or "", thresholds_path=getattr(args, "thresholds", "") or "")
        s = rep["summary"]
        print(f"七参数规格卡完成：{s['chapters']} 章 | 参数在基线内 {s['params_in_range']}/7 | "
              f"偏离 {s['params_out_of_range']} | 证据 {s['evidence_total']} 条 | 题材 {rep['genre']['name']}")
        print(f"输出：{Path(args.out).expanduser() / 'spec'}")
        return 0
    if cmd == "verify":
        deep = Path(args.deep).expanduser()
        draft_arg = (getattr(args, "draft", "") or "").strip()
        placeholder = bool(getattr(args, "placeholder", False)) or not draft_arg
        out = Path(args.out).expanduser() if getattr(args, "out", "") else (deep / SPEC_DIRNAME / "verify")
        out.mkdir(parents=True, exist_ok=True)
        stem = "verify-300"
        if placeholder:
            reason = "指定了 --placeholder，只出占位说明页" if getattr(args, "placeholder", False) else "未提供试稿（--draft 为空）"
            (out / f"{stem}.html").write_text(render_placeholder_html(deep, reason), encoding="utf-8")
            (out / f"{stem}.md").write_text(render_placeholder_md(deep, reason), encoding="utf-8")
            print(f"已写占位页（未跑验货）：{reason}")
            print(f"输出：{out / stem}.{{md,html}}")
            print("补真实验货：" + f"deep_dive.py spec verify \"{deep}\" --draft <试稿.txt>")
            return 0
        spec = load_spec(str(deep))
        draft_path = Path(draft_arg).expanduser()
        if not draft_path.exists():
            raise FileNotFoundError(f"找不到试稿：{draft_path}")
        text = draft_path.read_text(encoding="utf-8")
        imitation = None
        try:
            import imitation_bridge as _ib
            pack = _ib.load_pack_if_any(str(deep)) or _ib.assemble_pack(str(deep))
            if pack.get("available"):
                imitation = pack
        except Exception:
            imitation = None
        rep = verify_draft(spec, text, chars=args.chars, title=args.title or draft_path.stem,
                           imitation=imitation)
        (out / f"{stem}.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
        md_text = render_verify_md(rep)
        try:
            import report_policy as _rp
            md_text = _rp.inject_md(md_text, "spec")
        except Exception:
            pass
        (out / f"{stem}.md").write_text(md_text, encoding="utf-8")
        (out / f"{stem}.html").write_text(render_verify_html(rep), encoding="utf-8")
        print(f"300 字逐行验货完成：{rep['chars_sampled']} 字 | 结论：{rep['verdict']} | 拟合分 {rep['fit_score']}/100")
        print(f"输出：{out / stem}.{{json,md,html}}")
        return 0
    if cmd == "thresholds":
        cfg = st.resolve(getattr(args, "genre", "") or None, getattr(args, "thresholds", "") or None,
                         getattr(args, "deep", "") or None)
        print(json.dumps(cfg, ensure_ascii=False, indent=2))
        return 0
    return 0


def _standalone(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="style_spec", description="七参数规格卡与 300 字逐行验货")
    add_spec_subparser(ap)
    args = ap.parse_args(argv)
    return dispatch_spec(args)


if __name__ == "__main__":
    raise SystemExit(_standalone())
