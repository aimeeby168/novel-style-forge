#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
timeline_atlas.py — 全局时间线与世界历史历程（v1.0 / Skill v3.15）

功能：
  scan   扫描全书：自动切分主线阶段（关键节点、演进关系、前后变化）、抽取世界历史年表
         （按故事时间从早到晚 + 单列首次揭示章节）、并区分叙事顺序与回忆/插叙。
  query  按章节/阶段/关键词查询时间线节点与世界历史。
  check  写前检查：当前阶段、上一阶段演进关系、近期节点、截至本章已揭示的世界历史。

边界：
  - 自动层只做线索抽取：阶段边界、节点类型、前后变化与世界历史时间排序均为自动推断候选，
    不把候选当定论；证据只摘原文短句（≤30 字），原文没写就标「原文未提及」。
  - 世界历史的“距今年数”只在原文有明确量词时换算；「上古/远古/当年」只给时代带与排序依据，
    不编造精确年份。人工卡可覆盖/补充并标「人工确认」。
  - 单书差异不写进本脚本/通用资产：走 <deep-dive>/_forge/book-lexicon.json 的 `timeline`
    段、feedback.jsonl 的 accept/reject/rename 反馈，以及人工卡。
"""
from __future__ import annotations

import argparse
import html as html_lib
import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import book_scan as bs
import config_loader as cfg
import discovery_utils as du
import report_policy as rp

VERSION = "1.0"
FIELD_MISSING = "原文未提及"
DISCLAIMER = (
    "全局时间线自动层基于章节标题、阶段转折词、节点类型关键词、实体共现与时间线索抽取；"
    "阶段边界是算法按转折信号自动分段，不等于作者原卷；世界历史按原文时间线索排序，"
    "「上古/远古/当年」等模糊词只给时代带与排序依据，不换算精确年份。自动结果必须回原文复核。"
)

RELATION_LABELS = {
    "new_stage": "换地图/新舞台",
    "power_up": "能级跃迁",
    "escalation": "冲突升级",
    "reveal": "信息揭示/因果兑现",
    "consolidation": "整合/收束",
    "advance": "阶段推进",
}

CHANGE_PATTERNS = [
    re.compile(r"从(?P<a>[^，。；！？]{1,14}?)(?:变成|变为|成为|突破到|晋升到|达到|踏入|升到)(?P<b>[^，。；！？]{1,14})"),
    re.compile(r"不再(?:是)?(?P<a>[^，。；！？]{1,12})[，,](?:而是|成了)(?P<b>[^，。；！？]{1,14})"),
    re.compile(r"(?P<a>[^，。；！？]{0,12})变成了(?P<b>[^，。；！？]{1,14})"),
    re.compile(r"(?P<a>[^，。；！？]{0,12})成了(?P<b>[^，。；！？]{1,14})"),
]

DRIVER_RE = re.compile(r"(?:因为|为了|由于|只因)([^，。；！？]{2,22})")
NEXT_SENT_RE = re.compile(r"[^。！？!?]*[。！？!?]?")
SENT_BOUND = "。！？!?\n"
STOP_SENT_RE = re.compile(r"点击|收藏|推荐票|月票|打赏|求收藏|求推荐|本章完|未完待续|作者的话|http|www\.|QQ群|公众号|网址")


def now_bj() -> str:
    return cfg.now_iso()


def clip(s: Any, n: int = 44) -> str:
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    return s if len(s) <= n else s[: max(0, n - 1)] + "…"


def _dedupe(items: Iterable[Any]) -> List[Any]:
    out, seen = [], set()
    for x in items:
        k = str(x)
        if not k or k in seen:
            continue
        seen.add(k)
        out.append(x)
    return out


def _as_list(v: Any) -> List[Any]:
    return v if isinstance(v, list) else []


# ---------------------------------------------------------------------------
# 数字与时间解析
# ---------------------------------------------------------------------------

_CN_DIGITS = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
_CN_UNITS = {"十": 10, "百": 100, "千": 1000, "万": 10000, "亿": 100000000}


def cn_num(s: str) -> Optional[float]:
    """解析阿拉伯数字或中文数字（支持 十/百/千/万/亿 组合），失败返回 None。"""
    s = re.sub(r"\s+", "", str(s or ""))
    if not s:
        return None
    if re.fullmatch(r"\d+(?:\.\d+)?", s):
        try:
            return float(s)
        except Exception:
            return None
    total = 0.0
    section = 0.0
    number = 0.0
    for ch in s:
        if ch in _CN_DIGITS:
            number = _CN_DIGITS[ch]
        elif ch in ("十", "百", "千"):
            unit = _CN_UNITS[ch]
            if number == 0:
                number = 1
            section += number * unit
            number = 0
        elif ch in ("万", "亿"):
            unit = _CN_UNITS[ch]
            section = (section + number) * unit if unit == 100000000 else (section + number) * 10000
            total += section
            section = 0
            number = 0
        else:
            return None
    return total + section + number


def fmt_years(v: Optional[float]) -> str:
    if v is None:
        return "时间未明"
    if v >= 1e8:
        return f"约{v / 1e8:.1f}亿年前".replace(".0", "")
    if v >= 1e4:
        return f"约{v / 1e4:.1f}万年前".replace(".0", "")
    if v >= 100:
        return f"约{int(v)}年前"
    return f"约{int(v)}年前"


def era_band(ago: Optional[float], taxonomy: Dict[str, Any]) -> str:
    if ago is None:
        return "时间未明"
    bands = sorted(taxonomy.get("era_bands") or [], key=lambda x: -float(x.get("min_years") or 0))
    for b in bands:
        if ago >= float(b.get("min_years") or 0):
            return str(b.get("label") or "时间未明")
    return "时间未明"


def era_word_years(word: str) -> Optional[float]:
    """把模糊时代词映射到排序用的近似下界（只用于排序，不写进证据/事件）。"""
    w = str(word or "")
    table = {
        "太古": 2e9, "洪荒": 1e9, "太初": 1e9, "远古": 5e7, "上古": 1e8, "荒古": 5e8,
        "中古": 1e6, "近古": 1e5, "末法": 1e4, "乱古": 5e7,
    }
    for k, v in table.items():
        if k in w:
            return v
    m = re.search(r"([一二两三四五六七八九十百千万亿]+)?(万|千|百)年前", w)
    if m:
        num = cn_num(m.group(1) or "1") or 1.0
        unit = {"万": 10000.0, "千": 1000.0, "百": 100.0}.get(m.group(2), 1.0)
        return num * unit
    return None


def _sentence_around(text: str, start: int, end: int, max_left: int = 130, max_right: int = 130) -> str:
    left = max(0, start - max_left)
    right = min(len(text), end + max_right)
    seg = text[left:right]
    rel_s = start - left
    rel_e = end - left
    ls = max(seg.rfind(ch, 0, rel_s) for ch in SENT_BOUND) + 1
    re_pos = len(seg)
    for ch in SENT_BOUND:
        p = seg.find(ch, rel_e)
        if p != -1:
            re_pos = min(re_pos, p + 1)
    return seg[ls:re_pos].strip()


def _split_sentences(text: str) -> List[str]:
    out = []
    for part in re.split(r"(?<=[。！？!?])", str(text or "")):
        p = part.strip()
        if len(p) >= 6:
            out.append(p)
    return out


# ---------------------------------------------------------------------------
# 规则加载（资产 + 单书覆盖）
# ---------------------------------------------------------------------------

def load_rules(deep: Path) -> Dict[str, Any]:
    tax = cfg.load_asset("timeline-taxonomy.json", {}) or {}
    rules = json.loads(json.dumps(tax, ensure_ascii=False))  # deep copy
    lex = cfg.load_book_lexicon(deep)
    tcfg = lex.get("timeline") if isinstance(lex.get("timeline"), dict) else {}
    # 单书补充节点关键词
    extra = tcfg.get("extra_node_keywords") if isinstance(tcfg.get("extra_node_keywords"), dict) else {}
    for typ, words in extra.items():
        if typ in rules.get("node_types", {}) and isinstance(words, list):
            rules["node_types"][typ]["keywords"] = _dedupe(list(rules["node_types"][typ].get("keywords") or []) + [str(x) for x in words if str(x).strip()])
    # 单书屏蔽词（book-lexicon.blacklist 也生效；只过滤事件节点/历史，不误删通用统计）
    blocked = set(str(x) for x in (lex.get("blacklist") or []) if str(x).strip())
    blocked |= set(str(x) for x in (tcfg.get("blocked_keywords") or []) if str(x).strip())
    # 反馈：accept 加分、reject 屏蔽、rename 改显示
    fb = cfg.load_feedback(deep)
    accept: Dict[str, int] = defaultdict(int)
    reject: List[str] = []
    rename: Dict[str, str] = {}
    for r in fb:
        mod = str(r.get("module") or "")
        if not (mod == "timeline" or mod.startswith("timeline_")):
            continue
        target = str(r.get("target") or "").strip()
        if not target:
            continue
        kind = str(r.get("kind") or "")
        if kind == "accept":
            accept[target] += 1
        elif kind in ("reject", "merge"):
            reject.append(target)
        elif kind == "rename" and str(r.get("value") or "").strip():
            rename[target] = str(r.get("value")).strip()
    # 阶段区间强制覆盖 [[start,end],...]
    phase_ranges = []
    for pair in tcfg.get("phase_ranges") or []:
        if isinstance(pair, (list, tuple)) and len(pair) == 2:
            try:
                a, b = int(pair[0]), int(pair[1])
                if 0 < a < b:
                    phase_ranges.append((a, b))
            except Exception:
                pass
    phase_ranges.sort()
    return {
        "tax": rules,
        "node_types": rules.get("node_types") or {},
        "blocked": blocked,
        "reject": _dedupe(reject),
        "accept": dict(accept),
        "rename": rename,
        "phase_ranges": phase_ranges,
        "rules_source": "assets/timeline-taxonomy.json + _forge/book-lexicon.json + _forge/feedback.jsonl",
    }


def apply_display_feedback(text: str, rules: Dict[str, Any]) -> str:
    s = str(text or "")
    for old, new in (rules.get("rename") or {}).items():
        s = s.replace(old, new)
    return s


def is_blocked(text: str, rules: Dict[str, Any]) -> bool:
    for w in rules.get("blocked") or []:
        if w and w in text:
            return True
    for w in rules.get("reject") or []:
        if w and w in text:
            return True
    return False


# ---------------------------------------------------------------------------
# 读入上下文：章节目录、剧情图、世界与角色实体、单书画像
# ---------------------------------------------------------------------------

def _load_context(deep: Path) -> Dict[str, Any]:
    plot = cfg.load_json(deep / "plot" / "plot-map.json", {}) or {}
    plot_ch = {}
    for row in _as_list(plot.get("chapters")):
        if isinstance(row, dict) and row.get("chapter_no") is not None:
            try:
                plot_ch[int(row["chapter_no"])] = row
            except Exception:
                pass
    chars = cfg.load_json(deep / "characters" / "characters.json", {}) or {}
    char_names = []
    for c in _as_list(chars.get("characters")):
        if isinstance(c, dict) and c.get("name"):
            char_names.append(str(c["name"]))
    world = cfg.load_json(deep / "world" / "world-map.json", {}) or {}
    places, factions = [], []
    for p in _as_list(world.get("places")):
        if isinstance(p, dict) and p.get("name"):
            places.append(str(p["name"]))
    for f in _as_list(world.get("factions")):
        if isinstance(f, dict) and f.get("name"):
            factions.append(str(f["name"]))
    prof = cfg.load_book_profile(deep)
    proto = []
    for x in _as_list(prof.get("protagonist_candidates")):
        if isinstance(x, dict) and x.get("name"):
            proto.append(str(x["name"]))
        elif isinstance(x, str):
            proto.append(x)
    # 无单书画像/未配置主角时，回退到角色图谱按提及量取前 5（只作主线观察入口，不冒充人工设定）
    if not proto and isinstance(chars, dict):
        ranked = sorted(
            [c for c in _as_list(chars.get("characters")) if isinstance(c, dict) and c.get("name")],
            key=lambda c: (-(c.get("mentions") or 0), -(c.get("dialogue_spans") or 0), str(c.get("name"))),
        )
        proto = [str(c["name"]) for c in ranked[:5]]
    bad_prefix = re.compile(r"^(?:发现|所以|而且|但是|控制|看到|看见|知道|来到|回到|进入|离开|前往|看向|望着|对着|告诉|说道|问道|笑道|冷哼一声|然后|于是|只是|不过)")
    def _clean(xs: List[str]) -> List[str]:
        out = []
        for x in _dedupe(xs):
            if len(x) < 2 or len(x) > 12 or bad_prefix.search(x) or du.is_noise_entity(x):
                continue
            out.append(x)
        return out
    return {
        "plot": plot if isinstance(plot, dict) else {},
        "plot_ch": plot_ch,
        "char_names": _clean(char_names)[:400],
        "places": _clean(places)[:300],
        "factions": _clean(factions)[:200],
        "protagonists": _dedupe(proto)[:5],
        "profile": prof if isinstance(prof, dict) else {},
    }


def _chapter_title_clean(plot_row: Optional[Dict[str, Any]], title: str) -> str:
    if plot_row and plot_row.get("title_clean"):
        return str(plot_row["title_clean"])
    t = re.sub(r"^\s*第[0-9零一二两三四五六七八九十百千万]+[章回节卷篇]\s*", "", str(title or "")).strip()
    return t or str(title or "").strip()


# ---------------------------------------------------------------------------
# 时间线索 & 世界历史扫描
# ---------------------------------------------------------------------------

def _compile_time_master(taxonomy: Dict[str, Any]) -> Tuple[Optional[re.Pattern], List[Dict[str, Any]]]:
    pats = [p for p in (taxonomy.get("time_patterns") or []) if isinstance(p, dict) and p.get("regex")]
    if not pats:
        return None, []
    parts = []
    for i, p in enumerate(pats):
        parts.append(f"(?P<p{i}>{p['regex']})")
    try:
        return re.compile("|".join(parts)), pats
    except re.error:
        return None, []


def parse_time_match(match: re.Match, pats: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    for i, p in enumerate(pats):
        g = match.group(f"p{i}") if f"p{i}" in match.re.groupindex else None
        if g:
            raw = g.strip()
            mnum = re.search(r"([0-9零一二两三四五六七八九十百千万亿]+)", raw)
            num = cn_num(mnum.group(1)) if mnum else None
            unit = str(p.get("unit") or "")
            direction = str(p.get("direction") or "")
            ago = None
            if direction == "ago" and num is not None:
                if unit == "years":
                    ago = num
                elif unit == "months":
                    ago = num / 12.0
                elif unit == "days":
                    ago = num / 365.0
            return {
                "pattern_id": p.get("id"), "label": p.get("label") or raw, "raw": raw,
                "num": num, "unit": unit, "direction": direction,
                "ago_years": ago,
            }
    return None


def score_history_sentence(sent: str, ago_years: Optional[float], era_word: str,
                           tax: Dict[str, Any], ctx: Dict[str, Any]) -> Tuple[float, List[str]]:
    cues = tax.get("history_cues") or {}
    world_words = cues.get("world_words") or []
    hits = _dedupe([w for w in world_words if w and w in sent])[:6]
    score = 0.0
    if ago_years is not None:
        if ago_years >= 1000:
            score += 4.0
        elif ago_years >= 100:
            score += 3.0
        elif ago_years >= 30:
            score += 1.0
    if era_word:
        score += 2.0
    score += min(3.0, 0.8 * len(hits))
    if re.search(r"传说|据说|据传|相传|古籍|史载|记载|远古|上古|当年|曾经", sent):
        score += 1.0
    ents = []
    for nm in (ctx["places"] + ctx["factions"] + ctx["char_names"])[:300]:
        if nm and len(nm) >= 2 and nm in sent:
            ents.append(nm)
            if len(ents) >= 4:
                break
    score += min(2.0, 0.5 * len(ents))
    if re.search(r"封印|大战|灭|死|陨落|创立|建立|飞升|破碎|分裂|降临|入侵|灾变|毁灭|传承|遗迹|血脉|王朝|帝国|时代|纪元|天地|大陆", sent):
        score += 0.8
    if len(sent) < 10 or STOP_SENT_RE.search(sent):
        score -= 3.0
    return score, hits + ents


def scan_world_history(chapters: List[Dict[str, Any]], rules: Dict[str, Any], ctx: Dict[str, Any],
                       time_master: Optional[re.Pattern], time_pats: List[Dict[str, Any]],
                       max_history: int = 80) -> Tuple[List[Dict[str, Any]], Dict[int, List[str]], int]:
    tax = rules["tax"]
    cues = tax.get("history_cues") or {}
    era_words = [w for w in (cues.get("era_words") or []) if w]
    world_words = [w for w in (cues.get("world_words") or []) if w]
    hint_words = _dedupe(era_words + world_words + ["传说", "据说", "据传", "古籍", "史载", "记载"])
    hint_re = re.compile("|".join(sorted([re.escape(w) for w in hint_words], key=len, reverse=True))) if hint_words else None
    chapter_time_labels: Dict[int, List[str]] = {}
    cands: List[Dict[str, Any]] = []
    total_time_markers = 0
    for ch in chapters:
        no = int(ch["chapter_no"])
        text = str(ch.get("text") or "")
        labels: List[str] = []
        # 1) 时间线索（同时给节点提供章节级时间标签）
        if time_master is not None and text:
            seen_labels = set()
            for m in time_master.finditer(text):
                total_time_markers += 1
                info = parse_time_match(m, time_pats)
                if not info:
                    continue
                lbl = str(info.get("raw") or "")
                if len(lbl) <= 14 and lbl not in seen_labels:
                    seen_labels.add(lbl)
                    labels.append(lbl)
                if len(labels) >= 14:
                    break
        chapter_time_labels[no] = labels[:8]
        # 2) 历史句扫描
        if hint_re is None:
            continue
        per_ch: List[Dict[str, Any]] = []
        seen_sent = set()
        for m in hint_re.finditer(text):
            st, en = m.start(), m.end()
            sent = _sentence_around(text, st, en)
            if len(sent) < 10 or len(sent) > 180:
                continue
            key = re.sub(r"\s+|[，。；！？、“”\"'：:（）()]", "", sent)[:70]
            if not key or key in seen_sent:
                continue
            seen_sent.add(key)
            if is_blocked(sent, rules):
                continue
            # 时间解析：优先句内距今年数，其次时代词
            ago = None
            time_label = FIELD_MISSING
            if time_master is not None:
                for tm in time_master.finditer(sent):
                    info = parse_time_match(tm, time_pats)
                    if not info:
                        continue
                    if info.get("ago_years") is not None:
                        ago = float(info["ago_years"])
                        time_label = info["raw"]
                        break
                    if info.get("label") == "年龄" and time_label == FIELD_MISSING:
                        time_label = info["raw"]
            era_word = ""
            for ew in sorted(era_words, key=len, reverse=True):
                if ew and ew in sent and ew not in ("传说", "据说", "据传", "史载", "古籍", "相传", "多年前", "当年", "昔日", "曾经"):
                    era_word = ew
                    break
            if ago is None and era_word:
                if time_label == FIELD_MISSING:
                    time_label = era_word
            # 过滤纯个人往事（<50 年且无世界/时代词的）
            if ago is not None and ago < 50 and not era_word and not any(w in sent for w in world_words):
                continue
            # 必须有明确的时间证据：≥100 年 / 时代词+时期标记 / 传说记载+历史事件
            explicit_ago = ago if (ago is not None and ago >= 100) else None
            era_ago = era_word_years(era_word) if era_word else None
            period_cue = bool(re.search(
                r"(?:上古|远古|太古|洪荒|荒古|中古|近古|乱古)(?:时期|时代|年间|之时|初期|末期|大战|纪元|之前|以前)|"
                r"很久以前|很久之前|亘古|开天辟地|天地初开|混沌初开|远古时期|上古时期|上古时代", sent))
            legend_cue = bool(re.search(r"传说|据说|据传|相传|古籍|史载|记载|相传", sent))
            hist_verbs = ["大战","战争","封印","灭门","覆灭","毁灭","破碎","分裂","创立","开派","立宗",
                          "建立","迁徙","飞升","陨落","降临","灾变","入侵","统一","更替","爆发","镇压",
                          "诞生","出世","断绝","失传","留下","守护","约定","传承下来","创立了","曾经"]
            has_hist_action = any(v in sent for v in hist_verbs) or bool(any(w in sent for w in world_words))
            time_evidence = bool(explicit_ago) or (bool(era_word) and period_cue) or (legend_cue and has_hist_action)
            if not time_evidence:
                continue
            eff_ago = explicit_ago if explicit_ago is not None else (era_ago if era_word and period_cue else None)
            score, hits = score_history_sentence(sent, eff_ago, era_word if period_cue else "", tax, ctx)
            if score < 3.0:
                continue
            ago = eff_ago if eff_ago is not None else None
            per_ch.append({
                "sentence": sent, "score": round(score, 2), "chapter_no": no,
                "chapter_title": str(ch.get("title") or ""), "time_label": time_label,
                "ago_years": ago if (ago is not None and (ago >= 50 or era_word)) else None,
                "era_word": era_word, "hits": hits,
            })
        per_ch.sort(key=lambda x: -x["score"])
        cands.extend(per_ch[:5])
    # 去重 + 选 top max_history
    dedup: Dict[str, Dict[str, Any]] = {}
    for c in cands:
        key = re.sub(r"\s+|[，。；！？、“”\"'：:（）()]", "", c["sentence"])[:55]
        if key not in dedup or c["score"] > dedup[key]["score"]:
            if key in dedup:
                c["reveal_chapters"] = _dedupe((dedup[key].get("reveal_chapters") or [dedup[key]["chapter_no"]]) + [c["chapter_no"]])
            dedup[key] = c
        else:
            dedup[key].setdefault("reveal_chapters", [dedup[key]["chapter_no"]])
            dedup[key]["reveal_chapters"] = _dedupe(dedup[key]["reveal_chapters"] + [c["chapter_no"]])
    picked = sorted(dedup.values(), key=lambda x: (-x["score"], x["chapter_no"]))[:max_history]
    for c in picked:
        c["reveal_chapters"] = sorted(set(c.get("reveal_chapters") or [c["chapter_no"]]))
        c["time_order_years"] = c.get("ago_years")
        c["order_basis"] = "explicit_years" if c.get("ago_years") is not None and c.get("era_word") == "" else ("era_word" if c.get("era_word") else "reveal_order")
    # 排序：有明确时间依据的按故事时间从早到晚（距今年数大→小），再按首次揭示章节
    with_time = [c for c in picked if c.get("ago_years") is not None and (c.get("order_basis") in ("explicit_years", "era_word"))]
    without_time = [c for c in picked if c not in with_time]
    with_time.sort(key=lambda x: (-float(x["ago_years"]), x["chapter_no"]))
    without_time.sort(key=lambda x: (x["chapter_no"], -x["score"]))
    ordered = with_time + without_time
    for i, c in enumerate(ordered, 1):
        c["id"] = f"hist-{i:03d}"
        c["chronological_index"] = i
        c["era_band"] = era_band(c.get("ago_years") if c.get("order_basis") in ("explicit_years", "era_word") else None, tax)
        c["time_label"] = apply_display_feedback(c.get("time_label") or FIELD_MISSING, rules)
        c["event"] = apply_display_feedback(clip(c["sentence"], 56), rules)
        c["evidence_quote"] = clip(c["sentence"], 30)
        c["revealed_at_chapter"] = min(c["reveal_chapters"])
        c["source"] = "auto"
        c["confidence"] = round(min(0.9, 0.45 + min(0.35, c["score"] / 12.0)), 2)
    return ordered, chapter_time_labels, total_time_markers


# ---------------------------------------------------------------------------
# 节点候选抽取
# ---------------------------------------------------------------------------

def classify_sentence(text: str, rules: Dict[str, Any]) -> Tuple[str, float, List[str]]:
    best_type, best_score, best_hits = "", 0.0, []
    for typ, meta in (rules.get("node_types") or {}).items():
        if typ == "manual":
            continue
        kws = [str(k) for k in (meta.get("keywords") or []) if str(k).strip()]
        if not kws:
            continue
        if any(re.search(ep, text) for ep in (meta.get("exclude_patterns") or []) if ep):
            continue
        hits = [k for k in kws if k in text]
        if not hits:
            continue
        # 长关键词优先，避免单字“杀/救”刷分；单字只计 0.6
        eff = sum(1.0 if len(k) >= 2 else 0.55 for k in hits)
        score = float(meta.get("weight") or 2.0) + 0.45 * max(0.0, min(2.0, eff - 1.0))
        if score > best_score:
            best_type, best_score, best_hits = typ, score, sorted(hits, key=len, reverse=True)[:3]
    return best_type, best_score, best_hits


def _change_from_sentence(sent: str) -> Tuple[str, str, str]:
    """返回 (before, after, change_hint)；原文没写前后就如实标缺失。"""
    for rx in CHANGE_PATTERNS:
        m = rx.search(sent)
        if m:
            a = (m.groupdict().get("a") or "").strip("，, ")
            b = (m.groupdict().get("b") or "").strip("，, ")
            if a and b and a != b:
                return a, b, f"{a} → {b}"
    return FIELD_MISSING, FIELD_MISSING, ""


def extract_node_candidates(chapters: List[Dict[str, Any]], rules: Dict[str, Any], ctx: Dict[str, Any],
                            chapter_time_labels: Dict[int, List[str]]) -> Tuple[List[Dict[str, Any]], List[float], Dict[int, List[Dict[str, Any]]]]:
    tax = rules["tax"]
    flash_cues = (tax.get("history_cues") or {}).get("flashback_words") or []
    boundary_cues = tax.get("phase_boundary_cues") or []
    plot_ch = ctx["plot_ch"]
    protos = ctx["protagonists"]
    cands: List[Dict[str, Any]] = []
    signals = [0.0] * len(chapters)
    by_ch: Dict[int, List[Dict[str, Any]]] = defaultdict(list)

    for idx, ch in enumerate(chapters):
        no = int(ch["chapter_no"])
        prow = plot_ch.get(no) or {}
        title_clean = _chapter_title_clean(prow, ch.get("title") or "")
        text = str(ch.get("text") or "")
        pieces: List[Tuple[str, float, str]] = []
        if prow:
            if prow.get("title_clean"):
                pieces.append((str(prow.get("title_clean")), 1.0, "title"))
            if prow.get("event_quote"):
                pieces.append((str(prow.get("event_quote")), 1.4, "event_quote"))
            if prow.get("event"):
                pieces.append((str(prow.get("event")), 1.0, "event"))
            if prow.get("turning_reason"):
                pieces.append((str(prow.get("turning_reason")), 1.2, "turning_reason"))
            if prow.get("ending_quote"):
                pieces.append((str(prow.get("ending_quote")), 0.8, "ending_quote"))
        if not pieces:
            sents = _split_sentences(text)
            take = sents[:2] + sents[-2:] if len(sents) > 4 else sents
            for s in take:
                pieces.append((s, 0.9, "text"))
            if title_clean:
                pieces.append((title_clean, 1.0, "title"))

        best = None
        for text_piece, base_w, origin in pieces:
            t = re.sub(r"\s+", " ", text_piece).strip()
            if len(t) < 4 or STOP_SENT_RE.search(t) or is_blocked(t, rules):
                continue
            if origin == "turning_reason" and (len(t) < 8 or re.fullmatch(r"[\u4e00-\u9fff、，,；;\s]+", t) and len(t) <= 10):
                continue
            typ, score, hits = classify_sentence(t, rules)
            if not typ:
                continue
            val = score * base_w
            if any(p and p in t for p in protos):
                val += 0.35
            if val > (best["raw_score"] if best else 0):
                best = {"raw_score": val, "node_type": typ, "matched_keywords": hits, "sentence": t, "origin": origin}

        # 信号：即使本章没有类型节点，转折/边界词也参与阶段切分
        sig = best["raw_score"] if best else 0.0
        if prow.get("turning_point"):
            sig += 1.8
        if any(c and c in str(prow.get("title_clean") or title_clean) for c in boundary_cues):
            sig += 1.0
        signals[idx] = round(sig, 3)

        if not best:
            continue
        sent = best["sentence"]
        # 去掉 event 前缀 “标题：” 避免重复
        if "：" in sent and sent.split("：", 1)[0] == title_clean:
            sent_body = sent.split("：", 1)[1].strip() or sent
        else:
            sent_body = sent
        if len(sent_body) < 4:
            continue
        before, after, change_hint = _change_from_sentence(sent_body)
        labels = chapter_time_labels.get(no) or []
        # 优先匹配句内时间词
        inline_time = FIELD_MISSING
        if labels:
            for lb in labels:
                if lb and lb in sent_body:
                    inline_time = lb
                    break
            if inline_time == FIELD_MISSING:
                inline_time = labels[0]
        is_flash = any(f and f in sent_body for f in flash_cues)
        typ = best["node_type"]
        meta = (rules.get("node_types") or {}).get(typ) or {}
        priority = float(best["raw_score"])
        if prow.get("turning_point"):
            priority += 1.3
        if origin in ("event_quote", "turning_reason"):
            priority += 0.3
        if inline_time != FIELD_MISSING:
            priority += 0.3
        if is_flash:
            priority -= 0.4
        # 反馈 accept 加分
        for acc, cnt in (rules.get("accept") or {}).items():
            if acc and acc in sent_body:
                priority += 0.9 + 0.2 * min(cnt, 3)
        ent = []
        for key in ("characters", "places", "factions"):
            for x in _as_list(prow.get(key))[:6]:
                if x and str(x) not in ent:
                    ent.append(str(x))
        item = {
            "chapter_no": no, "chapter_title": str(ch.get("title") or ""), "title_clean": title_clean,
            "node_type": typ, "type_label": meta.get("label") or typ, "matched_keywords": best.get("matched_keywords") or [],
            "event": apply_display_feedback(clip(sent_body, 52), rules),
            "evidence_quote": clip(sent_body, 30),
            "before": before, "after": after, "change_hint": change_hint or FIELD_MISSING,
            "driver": FIELD_MISSING, "consequence": FIELD_MISSING,
            "story_time_label": apply_display_feedback(inline_time, rules),
            "narrative_mode": "flashback" if is_flash else "chronological",
            "entities": ent,
            "raw_score": round(float(best["raw_score"]), 2), "priority": round(priority, 3),
            "source": "auto", "confidence": round(min(0.9, 0.5 + (0.12 if prow else 0) + (0.1 if prow.get("turning_point") else 0) + (0.05 if len(best.get("matched_keywords") or []) >= 2 else 0)), 2),
            "signals": {"turning": bool(prow.get("turning_point")), "origin": origin, "time": inline_time != FIELD_MISSING},
        }
        cands.append(item)
        by_ch[no].append(item)
    return cands, signals, by_ch


# ---------------------------------------------------------------------------
# 阶段切分（动态规划选转折边界）
# ---------------------------------------------------------------------------

def choose_phase_count(n: int) -> int:
    if n <= 8:
        return 1
    if n <= 24:
        return 2
    if n <= 60:
        return 3
    if n <= 150:
        return 4
    if n <= 360:
        return 5
    if n <= 800:
        return 6
    if n <= 1600:
        return 8
    return 10


def segment_phases(chapter_nos: List[int], signals: List[float], n_phases: int) -> List[Tuple[int, int]]:
    """返回 [(start_idx, end_idx)]（都含）。动态规划选边界，保证最小段长。"""
    n = len(chapter_nos)
    if n <= 0:
        return []
    n_phases = max(1, min(n_phases, n // 4 if n >= 8 else 1))
    if n_phases <= 1:
        return [(0, n - 1)]
    min_len = max(3, n // (n_phases * 2))
    while n_phases > 1 and n < n_phases * min_len:
        n_phases -= 1
        min_len = max(3, n // (n_phases * 2))
    if n_phases <= 1:
        return [(0, n - 1)]
    K = n_phases - 1  # 边界数量
    # dp[k][i]：第 k 个边界放在 i（i 是新阶段首章下标），分数和最大
    NEG = -1e18
    dp = [[NEG] * n for _ in range(K + 1)]
    prv = [[-1] * n for _ in range(K + 1)]
    for i in range(min_len, n - min_len + 1):
        dp[1][i] = float(signals[i])
    for k in range(2, K + 1):
        pref_val, pref_j = NEG, -1
        for i in range(min_len, n - min_len + 1):
            j = i - min_len
            if j >= 1 and dp[k - 1][j] > pref_val:
                pref_val, pref_j = dp[k - 1][j], j
            if pref_val > NEG:
                dp[k][i] = pref_val + float(signals[i])
                prv[k][i] = pref_j
    end_best, end_i = NEG, -1
    for i in range(1, n - 1):
        if dp[K][i] > end_best:
            end_best, end_i = dp[K][i], i
    if end_best <= NEG / 2 or end_i < 0:
        # 退化：均匀切分
        step = n / n_phases
        bounds = [int(round(step * k)) for k in range(1, n_phases)]
        starts = [0] + bounds + [n]
        return [(starts[i], starts[i + 1] - 1) for i in range(len(starts) - 1)]
    bounds = []
    i = end_i
    for k in range(K, 0, -1):
        bounds.append(i)
        i = prv[k][i]
    bounds = sorted(set(x for x in bounds if x > 0))
    starts = [0] + bounds + [n]
    return [(starts[i], starts[i + 1] - 1) for i in range(len(starts) - 1)]


# ---------------------------------------------------------------------------
# 阶段对象 & 节点补充
# ---------------------------------------------------------------------------

def _phase_type_shares(cands: Sequence[Dict[str, Any]]) -> Counter:
    c: Counter = Counter()
    for x in cands:
        c[x["node_type"]] += 1
    return c


def _top_places(chapters: List[Dict[str, Any]], start: int, end: int, ctx: Dict[str, Any]) -> List[str]:
    c: Counter = Counter()
    plot_ch = ctx["plot_ch"]
    for ch in chapters[start:end + 1]:
        prow = plot_ch.get(int(ch["chapter_no"])) or {}
        for p in _as_list(prow.get("places")):
            if p:
                c[str(p)] += 1
    return [x for x, _ in c.most_common(6)]


def _top_chars(chapters: List[Dict[str, Any]], start: int, end: int, ctx: Dict[str, Any]) -> List[Tuple[str, int]]:
    c: Counter = Counter()
    plot_ch = ctx["plot_ch"]
    for ch in chapters[start:end + 1]:
        prow = plot_ch.get(int(ch["chapter_no"])) or {}
        for p in _as_list(prow.get("characters")):
            if p:
                c[str(p)] += 1
    return c.most_common(6)


def build_phases(chapters: List[Dict[str, Any]], ranges: List[Tuple[int, int]], cands: List[Dict[str, Any]],
                 rules: Dict[str, Any], ctx: Dict[str, Any], signals: List[float]) -> List[Dict[str, Any]]:
    phases: List[Dict[str, Any]] = []
    prev_places: set = set()
    prev_shares: Dict[str, float] = {}
    for pi, (s, e) in enumerate(ranges, 1):
        ch_slice = chapters[s:e + 1]
        a, b = int(ch_slice[0]["chapter_no"]), int(ch_slice[-1]["chapter_no"])
        p_cands = [c for c in cands if a <= c["chapter_no"] <= b]
        shares_raw = _phase_type_shares(p_cands)
        total = max(1, sum(shares_raw.values()))
        shares = {k: v / total for k, v in shares_raw.items()}
        top_types = shares_raw.most_common(3)
        type_labels = [((rules["node_types"].get(k) or {}).get("short") or (rules["node_types"].get(k) or {}).get("label") or k) for k, _ in top_types]
        places = _top_places(chapters, s, e, ctx)
        chars = _top_chars(chapters, s, e, ctx)
        new_places = [p for p in places if p not in prev_places]
        # 核心驱动冲突（若 plot 有 core_conflict）
        conflict_counter: Counter = Counter()
        for ch in ch_slice:
            prow = ctx["plot_ch"].get(int(ch["chapter_no"])) or {}
            for cf in _as_list(prow.get("conflicts")):
                if cf:
                    conflict_counter[str(cf)] += 1
        core_conflict = [x for x, _ in conflict_counter.most_common(3)]
        # 演进关系（相对上一阶段）
        relation_id, relation_reason = "advance", "首阶段，作为全书起点基线。" if pi == 1 else "无显著单项跃迁信号，按事件继续推进。"
        if pi > 1:
            def sh(k: str) -> float:
                return float(shares.get(k, 0.0))
            prev = prev_shares
            new_ratio = len(new_places) / max(1, len(places))
            if len(new_places) >= 2 and new_ratio >= 0.6 and sum(shares.values()) > 0:
                relation_id = "new_stage"
                relation_reason = f"本阶段核心地点更新率 {new_ratio:.0%}，新出现：{'、'.join(new_places[:3])}。"
            elif sh("breakthrough") >= 0.12 and sh("breakthrough") > prev.get("breakthrough", 0.0) + 0.03:
                relation_id = "power_up"
                relation_reason = f"突破/升阶节点占比 {sh('breakthrough'):.0%}（上一阶段 {prev.get('breakthrough', 0.0):.0%}），能级上移。"
            elif sh("identity_reveal") + sh("payoff") >= 0.18 and (sh("identity_reveal") + sh("payoff")) > (prev.get("identity_reveal", 0.0) + prev.get("payoff", 0.0)) + 0.03:
                relation_id = "reveal"
                relation_reason = f"身份/真相揭示与兑现节点占比 {sh('identity_reveal') + sh('payoff'):.0%}，信息与因果集中回收。"
            elif (sh("conflict") + sh("death") + sh("betrayal")) > (prev.get("conflict", 0.0) + prev.get("death", 0.0) + prev.get("betrayal", 0.0)) + 0.05:
                relation_id = "escalation"
                relation_reason = f"冲突/死亡/背叛节点占比升至 {sh('conflict') + sh('death') + sh('betrayal'):.0%}（上一阶段 {prev.get('conflict', 0.0) + prev.get('death', 0.0) + prev.get('betrayal', 0.0):.0%}），冲突强度上升。"
            elif (sh("alliance") + sh("reunion") + sh("acquisition")) > (prev.get("alliance", 0.0) + prev.get("reunion", 0.0) + prev.get("acquisition", 0.0)) + 0.06:
                relation_id = "consolidation"
                relation_reason = f"结盟/重逢/获得节点占比升至 {sh('alliance') + sh('reunion') + sh('acquisition'):.0%}，进入整合或阶段性收束。"
        title_types = " · ".join(type_labels[:2]) if type_labels else "阶段推进"
        phase = {
            "id": f"phase-{pi:03d}",
            "order": pi,
            "name": f"阶段{pi}：{title_types}｜{places[0] if places else '舞台未明'}（第{a}–{b}章）",
            "title": title_types,
            "chapter_start": a, "chapter_end": b, "chapters": len(ch_slice),
            "core_driver": " / ".join(type_labels[:2]) or "事件推进",
            "core_conflict": core_conflict,
            "top_places": places,
            "top_characters": [x for x, _ in chars],
            "new_places": new_places,
            "dominant_node_types": [{"type": k, "label": (rules["node_types"].get(k) or {}).get("short") or (rules["node_types"].get(k) or {}).get("label") or k, "count": v, "share": round(v / total, 3)} for k, v in top_types],
            "relation_from_prev": {"id": relation_id, "label": RELATION_LABELS.get(relation_id, relation_id), "reason": relation_reason},
            "key_nodes": [], "key_changes": [],
            "phase_boundary_signal": round(max(signals[s:e + 1] or [0.0]), 2),
            "source": "auto",
            "confidence": round(min(0.85, 0.5 + 0.1 * len(type_labels) + (0.05 if sum(shares_raw.values()) >= 6 else 0)), 2),
        }
        phases.append(phase)
        prev_places = set(places)
        prev_shares = shares
    return phases


def _enrich_nodes(selected: List[Dict[str, Any]], chapters: List[Dict[str, Any]], rules: Dict[str, Any]) -> None:
    tax = rules["tax"]
    flash_cues = (tax.get("history_cues") or {}).get("flashback_words") or []
    ch_text = {int(c["chapter_no"]): str(c.get("text") or "") for c in chapters}
    for n in selected:
        text = ch_text.get(int(n["chapter_no"]), "")
        sent = n["evidence_quote"].rstrip("…")
        # 尽量在原文里找完整句
        pos = text.find(sent[: min(len(sent), 18)]) if sent else -1
        full_sent = n["event"].rstrip("…")
        if pos >= 0:
            left = max(0, pos - 80)
            right = min(len(text), pos + 180)
            seg = text[left:right]
            rs = pos - left
            ls = max(seg.rfind(ch, 0, rs) for ch in SENT_BOUND) + 1
            re_pos = len(seg)
            for ch in SENT_BOUND:
                p = seg.find(ch, rs + 1)
                if p != -1:
                    re_pos = min(re_pos, p + 1)
            full_sent = seg[ls:re_pos].strip() or full_sent
            # 下一句作为“后果线索”（从完整句末开始，不从句中被截断）
            sent_end_abs = left + re_pos
            tail = text[sent_end_abs: sent_end_abs + 180]
            m = NEXT_SENT_RE.search(tail)
            nxt = (m.group(0).strip() if m else "").strip("。！？!? \n")
            if nxt and len(nxt) >= 4 and not STOP_SENT_RE.search(nxt):
                n["consequence"] = apply_display_feedback(clip(nxt, 40), rules)
            dm = DRIVER_RE.search(full_sent)
            if dm:
                n["driver"] = apply_display_feedback(clip(dm.group(1), 26), rules)
            b2, a2, ch2 = _change_from_sentence(full_sent)
            if ch2:
                n["before"], n["after"], n["change_hint"] = b2, a2, ch2
            # 证据仍保持短句（≤30）
            n["evidence_quote"] = clip(full_sent, 30)
            if any(f and f in full_sent for f in flash_cues):
                n["narrative_mode"] = "flashback"
        if n.get("driver") in ("", None):
            n["driver"] = FIELD_MISSING
        if n.get("consequence") in ("", None):
            n["consequence"] = FIELD_MISSING
        if n.get("change_hint") in ("", None):
            n["change_hint"] = FIELD_MISSING


# ---------------------------------------------------------------------------
# 人工卡
# ---------------------------------------------------------------------------

def _load_manual_cards(cards_path: str, deep: Path) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]], List[str], int]:
    phases, nodes, history, errs = [], [], [], []
    if not cards_path:
        return phases, nodes, history, errs, 0
    p = Path(cards_path).expanduser()
    files: List[Path] = []
    if p.is_dir():
        files = [x for x in sorted(p.glob("*.json")) if ".template." not in x.name]
    elif p.is_file():
        files = [p]
    valid = 0
    for f in files:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except Exception as e:
            errs.append(f"{f.name}: JSON 解析失败 {e}")
            continue
        cards = data if isinstance(data, list) else [data]
        for c in cards:
            if not isinstance(c, dict):
                continue
            has = False
            for key, bucket, req in (("phases", phases, ("chapter_start", "chapter_end")), ("nodes", nodes, ("chapter_no", "event")), ("world_history", history, ("event",))):
                for item in _as_list(c.get(key)):
                    if not isinstance(item, dict):
                        continue
                    if all(k in item for k in req):
                        bucket.append(item)
                        has = True
                    else:
                        errs.append(f"{f.name}: {key} 条目缺少字段 {'/'.join(req)}")
            if has:
                valid += 1
            else:
                errs.append(f"{f.name}: 没有可用的 phases/nodes/world_history")
    return phases, nodes, history, errs, valid


# ---------------------------------------------------------------------------
# 主扫描
# ---------------------------------------------------------------------------

def scan(source: str, out_dir: str, cards_path: str = "", max_nodes: int = 0, max_history: int = 80,
         phases_n: int = 0) -> Dict[str, Any]:
    deep = cfg.deep_dir_of(out_dir)
    out = deep / "timeline"
    out.mkdir(parents=True, exist_ok=True)
    cards_path = cards_path or str(out / "cards")
    rules = load_rules(deep)
    tax = rules["tax"]
    ctx = _load_context(deep)
    files, chapters = bs.load_book([source])
    if not chapters:
        raise ValueError("未读到任何章节")
    time_master, time_pats = _compile_time_master(tax)
    # 1) 世界历史 + 章节时间标签
    history, chap_times, total_time_markers = scan_world_history(chapters, rules, ctx, time_master, time_pats, max_history=max_history)
    # 2) 节点候选
    cands, signals, _ = extract_node_candidates(chapters, rules, ctx, chap_times)
    # 3) 阶段切分
    chapter_nos = [int(c["chapter_no"]) for c in chapters]
    if rules.get("phase_ranges"):
        ranges = []
        idx_by_no = {no: i for i, no in enumerate(chapter_nos)}
        for a, b in rules["phase_ranges"]:
            ids = [i for no, i in idx_by_no.items() if a <= no <= b]
            if ids:
                ranges.append((min(ids), max(ids)))
        ranges = sorted(set(ranges))
        phases = build_phases(chapters, ranges, cands, rules, ctx, signals)
        phase_mode = "book-lexicon.phase_ranges"
    else:
        n_phases = phases_n or choose_phase_count(len(chapters))
        ranges = segment_phases(chapter_nos, signals, n_phases)
        phases = build_phases(chapters, ranges, cands, rules, ctx, signals)
        phase_mode = "auto_dp_turning_signal"
    # 4) 节点选样：按阶段分配（每阶段至少 2 个，按长度加权）
    if max_nodes <= 0:
        max_nodes = 60 if len(chapters) <= 60 else min(260, max(120, int(math.sqrt(len(chapters)) * 8)))
    phases_nodes: List[List[Dict[str, Any]]] = []
    for ph in phases:
        phases_nodes.append([c for c in cands if ph["chapter_start"] <= c["chapter_no"] <= ph["chapter_end"]])
    total_cands = sum(len(x) for x in phases_nodes)
    quotas = []
    if total_cands <= max_nodes:
        quotas = [len(x) for x in phases_nodes]
    else:
        base = [min(2, len(x)) for x in phases_nodes]
        remain = max(0, max_nodes - sum(base))
        lengths = [max(1, ph["chapters"]) for ph in phases]
        tot_len = sum(lengths)
        raw = [remain * l / tot_len for l in lengths]
        extra = [int(math.floor(x)) for x in raw]
        leftover = remain - sum(extra)
        order = sorted(range(len(phases)), key=lambda i: -(raw[i] - extra[i]))
        for i in order[:leftover]:
            extra[i] += 1
        quotas = [min(len(phases_nodes[i]), base[i] + extra[i]) for i in range(len(phases))]
        # 若还有余量（某阶段候选不足），补给候选最多的阶段
        diff = max_nodes - sum(quotas)
        if diff > 0:
            for i in sorted(range(len(phases)), key=lambda i: -(len(phases_nodes[i]) - quotas[i])):
                if diff <= 0:
                    break
                add = min(diff, len(phases_nodes[i]) - quotas[i])
                quotas[i] += add
                diff -= add
    selected: List[Dict[str, Any]] = []
    for i, pool in enumerate(phases_nodes):
        q = quotas[i]
        if q <= 0:
            continue
        pool_sorted = sorted(pool, key=lambda x: (-x["priority"], x["chapter_no"]))
        # 类型多样性软上限：单类型最多占本阶段选样的 45%（至少 2 个），剩余按优先级补齐
        cap = max(2, int(math.ceil(q * 0.45)))
        per_type: Counter = Counter()
        picked: List[Dict[str, Any]] = []
        picked_ids = set()
        for n in pool_sorted:
            if len(picked) >= q:
                break
            if per_type[n["node_type"]] >= cap:
                continue
            picked.append(n)
            picked_ids.add(id(n))
            per_type[n["node_type"]] += 1
        for n in pool_sorted:
            if len(picked) >= q:
                break
            if id(n) not in picked_ids:
                picked.append(n)
                picked_ids.add(id(n))
        selected.extend(picked)
    # 去重（同章只留优先级最高）
    by_ch_pick: Dict[int, Dict[str, Any]] = {}
    for n in selected:
        no = int(n["chapter_no"])
        if no not in by_ch_pick or n["priority"] > by_ch_pick[no]["priority"]:
            by_ch_pick[no] = n
    selected = sorted(by_ch_pick.values(), key=lambda x: x["chapter_no"])
    _enrich_nodes(selected, chapters, rules)
    for i, n in enumerate(selected, 1):
        n["id"] = f"node-{i:03d}"
        n["order"] = i
    # 将 key_nodes 回填阶段
    for ph in phases:
        pnodes = [n for n in selected if ph["chapter_start"] <= int(n["chapter_no"]) <= ph["chapter_end"]]
        ph["key_nodes"] = [{"id": n["id"], "chapter_no": n["chapter_no"], "node_type": n["node_type"], "type_label": n["type_label"], "event": n["event"]} for n in pnodes[:10]]
        changes = [n["change_hint"] for n in pnodes if n.get("change_hint") and n["change_hint"] != FIELD_MISSING]
        ph["key_changes"] = _dedupe(changes)[:6]
        if not ph["key_changes"] and pnodes:
            ph["key_changes"] = [f"见节点 {pnodes[0]['id']}：{clip(pnodes[0]['event'], 42)}"]
        if pnodes:
            ph["summary"] = (
                f"本阶段第{ph['chapter_start']}–{ph['chapter_end']}章（{ph['chapters']}章），主导类型："
                f"{'、'.join(x['label'] for x in ph['dominant_node_types'][:2]) or '事件推进'}；"
                f"核心地点：{'、'.join(ph['top_places'][:3]) or FIELD_MISSING}；"
                f"关键变化：{ph['key_changes'][0]}。"
            )
        else:
            ph["summary"] = f"本阶段第{ph['chapter_start']}–{ph['chapter_end']}章（{ph['chapters']}章）；未抽取到明确类型节点，建议人工复核或补充人工卡。"
        # 人工卡阶段没有 order 时补
        ph["order"] = ph.get("order") or ph["id"].replace("phase-", "").lstrip("0") or "1"
    # 5) 人工卡覆盖/补充
    m_phases, m_nodes, m_history, m_errs, m_valid = _load_manual_cards(cards_path, deep)
    if m_phases:
        mp = []
        for i, item in enumerate(m_phases, 1):
            try:
                a, b = int(item.get("chapter_start")), int(item.get("chapter_end"))
            except Exception:
                m_errs.append(f"人工阶段 #{i} 章节范围无效，已跳过")
                continue
            if b < a:
                a, b = b, a
            mp.append({
                "id": str(item.get("id") or f"phase-{i:03d}"), "order": i,
                "name": str(item.get("name") or item.get("title") or f"人工阶段{i}（第{a}–{b}章）"),
                "title": str(item.get("title") or item.get("name") or "人工确认阶段"),
                "chapter_start": a, "chapter_end": b,
                "chapters": sum(1 for no in chapter_nos if a <= no <= b),
                "core_driver": str(item.get("core_driver") or item.get("driver") or "人工确认"),
                "core_conflict": [str(x) for x in _as_list(item.get("core_conflict"))],
                "top_places": [str(x) for x in _as_list(item.get("top_places"))],
                "top_characters": [str(x) for x in _as_list(item.get("top_characters"))],
                "new_places": [str(x) for x in _as_list(item.get("new_places"))],
                "dominant_node_types": _as_list(item.get("dominant_node_types")),
                "relation_from_prev": item.get("relation_from_prev") if isinstance(item.get("relation_from_prev"), dict) else {"id": "manual", "label": "人工确认演进关系", "reason": str(item.get("relation_reason") or "人工卡指定")},
                "key_nodes": _as_list(item.get("key_nodes")),
                "key_changes": [str(x) for x in _as_list(item.get("key_changes") or item.get("changes"))],
                "summary": str(item.get("summary") or f"人工确认阶段（第{a}–{b}章），核心驱动：{item.get('core_driver') or item.get('driver') or '人工确认'}。"),
                "source": "manual", "confidence": 1.0,
            })
        if mp:
            phases = mp
    if m_nodes:
        for i, item in enumerate(m_nodes, 1):
            try:
                no = int(item.get("chapter_no"))
            except Exception:
                m_errs.append(f"人工节点 #{i} chapter_no 无效，已跳过")
                continue
            typ = str(item.get("node_type") or item.get("type") or "manual")
            label = (rules["node_types"].get(typ) or {}).get("label") or "人工确认节点"
            ev = str(item.get("event") or "").strip()
            if not ev:
                continue
            selected.append({
                "id": f"man-{i:03d}", "order": 0, "chapter_no": no,
                "chapter_title": str(item.get("chapter_title") or f"第{no}章"), "title_clean": str(item.get("title") or ""),
                "node_type": typ, "type_label": label, "matched_keywords": [],
                "event": clip(ev, 52), "evidence_quote": clip(str(item.get("evidence") or item.get("quote") or ev), 30),
                "before": str(item.get("before") or FIELD_MISSING), "after": str(item.get("after") or FIELD_MISSING),
                "change_hint": str(item.get("change") or item.get("change_hint") or FIELD_MISSING),
                "driver": str(item.get("driver") or FIELD_MISSING), "consequence": str(item.get("consequence") or FIELD_MISSING),
                "story_time_label": str(item.get("story_time_label") or FIELD_MISSING),
                "narrative_mode": str(item.get("narrative_mode") or "chronological"),
                "entities": [str(x) for x in _as_list(item.get("entities"))],
                "source": "manual", "confidence": 1.0, "priority": 9.0, "raw_score": 9.0,
            })
        selected.sort(key=lambda x: (int(x["chapter_no"]), 0 if x["source"] == "manual" else 1))
        for i, n in enumerate(selected, 1):
            n["order"] = i
            if not str(n.get("id") or "").startswith("man-"):
                n["id"] = f"node-{i:03d}"
    if m_history:
        for i, item in enumerate(m_history, 1):
            ev = str(item.get("event") or "").strip()
            if not ev:
                continue
            try:
                ago = float(item["ago_years"]) if item.get("ago_years") not in (None, "") else None
            except Exception:
                ago = None
            history.append({
                "id": f"mhist-{i:03d}", "chronological_index": 0,
                "time_label": str(item.get("time_label") or FIELD_MISSING),
                "ago_years": ago, "era_word": str(item.get("era_word") or ""),
                "order_basis": str(item.get("order_basis") or ("explicit_years" if ago is not None else "manual")),
                "era_band": str(item.get("era_band") or era_band(ago, tax)),
                "event": clip(ev, 56), "evidence_quote": clip(str(item.get("evidence") or item.get("quote") or ev), 30),
                "revealed_at_chapter": int(item.get("revealed_at_chapter") or item.get("chapter_no") or 1),
                "reveal_chapters": [int(item.get("revealed_at_chapter") or item.get("chapter_no") or 1)],
                "hits": [], "source": "manual", "confidence": 1.0,
            })
        known = [h for h in history if h.get("ago_years") is not None]
        unknown = [h for h in history if h.get("ago_years") is None]
        known.sort(key=lambda x: (-float(x["ago_years"]), int(x.get("revealed_at_chapter") or 0)))
        unknown.sort(key=lambda x: int(x.get("revealed_at_chapter") or 0))
        history = known + unknown
        for i, h in enumerate(history, 1):
            h["chronological_index"] = i
            if h.get("source") == "manual" and not str(h.get("id", "")).startswith("mhist-"):
                h["id"] = f"hist-{i:03d}"
    # 6) 汇总与写作
    type_counter: Counter = Counter(n["node_type"] for n in selected)
    flashbacks = sum(1 for n in selected if n.get("narrative_mode") == "flashback")
    rel_counter = Counter((p.get("relation_from_prev") or {}).get("id") for p in phases)
    summary = {
        "chapters": len(chapters),
        "chapter_first": min(chapter_nos), "chapter_last": max(chapter_nos),
        "phases": len(phases), "nodes": len(selected), "node_candidates": len(cands),
        "world_history": len(history), "time_markers": total_time_markers,
        "flashbacks": flashbacks, "manual_cards": m_valid,
        "phase_mode": phase_mode,
        "node_type_counts": dict(type_counter),
        "relation_counts": dict(rel_counter),
        "protagonists": ctx["protagonists"],
    }
    rep: Dict[str, Any] = {
        "schema": "novel-style-forge/timeline-map@1",
        "version": VERSION,
        "generated_at": now_bj(),
        "source": {"files": [f.name for f in files], "path": str(Path(source))},
        "book_profile": {"genre": (ctx["profile"].get("genre") or {}), "protagonists": ctx["protagonists"]},
        "disclaimer": DISCLAIMER,
        "rules_source": rules["rules_source"],
        "summary": summary,
        "phases": phases,
        "nodes": selected,
        "world_history": history,
        "reveal_order": sorted([{"id": h.get("id"), "revealed_at_chapter": h.get("revealed_at_chapter"), "time_label": h.get("time_label"), "event": h.get("event")} for h in history], key=lambda x: (int(x.get("revealed_at_chapter") or 999999), str(x.get("id")))),
        "manual": {"cards_dir": str(out / "cards"), "invalid": m_errs, "valid_cards": m_valid, "phase_override": bool(m_phases)},
        "feedback_hint": {
            "record_reject": "deep_dive.py learn record <deep-dive> --kind reject --module timeline --target <噪声词>",
            "record_rename": "deep_dive.py learn record <deep-dive> --kind rename --module timeline --target <旧词> --value <新词>",
            "lexicon_file": "<deep-dive>/_forge/book-lexicon.json 的 timeline 段：extra_node_keywords / blocked_keywords / phase_ranges",
        },
        "outputs": {"json": str(out / "timeline-map.json"), "md": str(out / "timeline-map.md"), "html": str(out / "timeline.html"), "brief": str(out / "timeline-brief.md")},
    }
    (out / "timeline-map.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    md_text = rp.inject_md(render_md(rep), "timeline")
    (out / "timeline-map.md").write_text(md_text, encoding="utf-8")
    (out / "timeline-brief.md").write_text(rp.inject_md(render_brief(rep), "timeline"), encoding="utf-8")
    html_text = rp.inject_html(render_html(rep), "timeline")
    (out / "timeline.html").write_text(html_text, encoding="utf-8")
    # 人工卡模板
    cdir = out / "cards"
    cdir.mkdir(exist_ok=True)
    tpl = cdir / "timeline-card.template.json"
    if not tpl.exists():
        tpl.write_text(json.dumps({
            "note": "复制为任意文件名放到本目录或指定 --cards；人工卡会覆盖/补充自动结果并标 source=manual。",
            "phases": [{"id": "phase-001", "name": "阶段1：...", "chapter_start": 1, "chapter_end": 50, "core_driver": "冲突/升级", "key_changes": ["变化1"], "summary": "..."}],
            "nodes": [{"chapter_no": 12, "node_type": "breakthrough", "event": "一句话事件", "evidence": "原文短引≤30字", "before": "原文未提及", "after": "原文未提及", "change": "..."}],
            "world_history": [{"time_label": "万年前", "ago_years": 10000, "event": "世界历史事件", "evidence": "原文短引≤30字", "revealed_at_chapter": 20}],
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return rep


# ---------------------------------------------------------------------------
# 渲染 MD / Brief / HTML
# ---------------------------------------------------------------------------

def _md_escape(s: Any) -> str:
    return str(s if s is not None else "").replace("|", "\\|").replace("\n", " ")


def render_md(rep: Dict[str, Any]) -> str:
    s = rep["summary"]
    L = [
        "# 全局时间线与世界历史历程", "",
        f"> 自动扫描：{rep['generated_at']} ｜ 章节 {s['chapters']} ｜ 阶段 {s['phases']} ｜ 节点 {s['nodes']} ｜ 世界历史 {s['world_history']} ｜ 回忆/插叙节点 {s['flashbacks']}", "",
        f"> **边界**：{rep['disclaimer']}", "",
        "## 一、主线阶段（按叙事顺序）", "",
        "| 阶段 | 章节范围 | 核心驱动 | 来自上一阶段的演进 | 关键变化 |", "|---|---|---|---|---|",
    ]
    for p in rep["phases"]:
        rel = p.get("relation_from_prev") or {}
        L.append(f"| {_md_escape(p.get('name'))} | {p.get('chapter_start')}–{p.get('chapter_end')} | {_md_escape(p.get('core_driver'))} | {_md_escape(rel.get('label'))} | {_md_escape('；'.join(p.get('key_changes') or []) or FIELD_MISSING)} |")
    L += ["", "### 各阶段关键节点与演进依据", ""]
    for p in rep["phases"]:
        rel = p.get("relation_from_prev") or {}
        L += [f"#### {p.get('name')}", "", f"- 核心驱动：{p.get('core_driver')} ｜ 核心冲突：{'、'.join(p.get('core_conflict') or []) or FIELD_MISSING}",
              f"- 核心地点：{'、'.join(p.get('top_places') or []) or FIELD_MISSING} ｜ 核心人物：{'、'.join(p.get('top_characters') or []) or FIELD_MISSING}",
              f"- 演进关系（来自上一阶段）：**{rel.get('label') or FIELD_MISSING}** —— {rel.get('reason') or FIELD_MISSING}",
              f"- 摘要：{p.get('summary') or FIELD_MISSING}", ""]
        if p.get("key_nodes"):
            L.append("| 节点 | 章 | 类型 | 事件 |")
            L.append("|---|---|---|---|")
            for n in p["key_nodes"]:
                L.append(f"| {n.get('id')} | {n.get('chapter_no')} | {_md_escape(n.get('type_label'))} | {_md_escape(n.get('event'))} |")
            L.append("")
    L += ["## 二、世界历史年表（故事时间从早到晚）", "",
          "> 说明：有明确「X年前」或时代词的条目按距今年数从大到小排序；无时间依据的条目放在最后并按首次揭示章节排序。`revealed_at_chapter` 是叙事中首次揭示该历史的章节，不等于故事发生时间。", ""]
    if rep["world_history"]:
        L += ["| 序 | 时间线索 | 时代带 | 事件（自动摘要） | 原文短引 | 首次揭示章 | 排序依据 |", "|---|---|---|---|---|---|---|"]
        for h in rep["world_history"]:
            L.append(f"| {h.get('chronological_index')} | {_md_escape(h.get('time_label'))} | {_md_escape(h.get('era_band'))} | {_md_escape(h.get('event'))} | 「{_md_escape(h.get('evidence_quote'))}」 | {h.get('revealed_at_chapter')} | {_md_escape(h.get('order_basis'))} |")
    else:
        L.append("- 未抽取到有证据的世界历史条目（原文未提及或线索不足）；可补人工卡。")
    L += ["", "## 三、世界历史的揭示顺序（按首次揭示章）", ""]
    if rep.get("reveal_order"):
        for x in rep["reveal_order"][:60]:
            L.append(f"- 第{x.get('revealed_at_chapter')}章｜{x.get('time_label')}｜{x.get('event')}（`{x.get('id')}`）")
    else:
        L.append("- 暂无")
    L += ["", "## 四、关键节点明细（自动候选）", ""]
    if rep["nodes"]:
        L += ["| 节点 | 章 | 类型 | 事件 | 前后变化 | 驱动 | 后续线索 | 证据 | 来源 |", "|---|---|---|---|---|---|---|---|---|"]
        for n in rep["nodes"]:
            L.append(f"| {n['id']} | {n['chapter_no']} | {_md_escape(n['type_label'])} | {_md_escape(n['event'])} | {_md_escape(n.get('change_hint') or FIELD_MISSING)} | {_md_escape(n.get('driver') or FIELD_MISSING)} | {_md_escape(n.get('consequence') or FIELD_MISSING)} | 「{_md_escape(n.get('evidence_quote'))}」 | {n.get('source')} |")
    else:
        L.append("- 暂无节点")
    L += ["", "## 五、自识别与自动进化（不写死单书）", "",
          "- 词表：`assets/timeline-taxonomy.json`（时间线索 / 节点类型 / 阶段关系 / 时代带 / 噪声过滤），只放跨书通用词。",
          "- 单书覆盖：`<deep-dive>/_forge/book-lexicon.json` 的 `timeline` 段：`extra_node_keywords`、`blocked_keywords`、`phase_ranges`。",
          "- 反馈闭环：`deep_dive.py learn record <deep-dive> --kind reject --module timeline --target <噪声词>`；`rename` 可改显示名；`accept` 可加权。",
          "- 人工卡：`<deep-dive>/timeline/cards/`（模板已生成）；人工阶段卡会覆盖自动阶段，人工节点/历史会合并并标 `source=manual`。", ""]
    if rep.get("manual", {}).get("invalid"):
        L += ["**人工卡错误**："] + [f"- {e}" for e in rep["manual"]["invalid"]] + [""]
    return "\n".join(L) + "\n"


def render_brief(rep: Dict[str, Any]) -> str:
    s = rep["summary"]
    L = ["# 全局时间线一页速查（写前约束）", "",
         f"> {s['chapters']} 章 ｜ {s['phases']} 阶段 ｜ {s['nodes']} 节点 ｜ 世界历史 {s['world_history']} 条 ｜ 生成 {rep['generated_at']}", "",
         "## 主线阶段与演进", ""]
    for p in rep["phases"]:
        rel = p.get("relation_from_prev") or {}
        L.append(f"- **{p.get('name')}**｜驱动：{p.get('core_driver')}｜演进：{rel.get('label')}")
        for kc in (p.get("key_changes") or [])[:2]:
            L.append(f"  - 变化：{kc}")
    L += ["", "## 世界历史（故事时间从早到晚，最多 12 条）", ""]
    if rep["world_history"]:
        for h in rep["world_history"][:12]:
            L.append(f"- {h.get('time_label')}（{h.get('era_band')}，首次揭示第{h.get('revealed_at_chapter')}章）：{h.get('event')}")
    else:
        L.append("- 未抽取到世界历史条目（原文未提及或线索不足）")
    L += ["", "## 仿写怎么用（学结构，不搬专名与情节序列）", "",
          "1. 看阶段数与每阶段章数：判断对标书的“阶段换挡”密度，是稳推还是高频换地图。",
          "2. 看 `relation_from_prev`：仿写大纲时给每个阶段明确一个演进动作（升级/换地图/冲突升级/揭示/收束），避免连续平推。",
          "3. 看世界历史 `revealed_at_chapter`：历史不是开局倒完，学“何时丢出哪块背景”的信息释放节奏。",
          "4. 看节点的 `before/change/consequence`：学“事件必须留下状态变化或后续后果”，不照抄具体事件。", ""]
    return "\n".join(L) + "\n"


def _json_for_script(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False).replace("<", "\\u003c").replace("</", "\\u003c/")


def render_html(rep: Dict[str, Any]) -> str:
    s = rep["summary"]
    phases = rep["phases"]
    nodes = rep["nodes"]
    hist = rep["world_history"]
    data = {"summary": s, "phases": phases, "nodes": nodes, "world_history": hist,
            "reveal_order": rep.get("reveal_order") or [], "disclaimer": rep["disclaimer"],
            "generated_at": rep["generated_at"], "rules_source": rep.get("rules_source")}
    types = sorted({(n.get("node_type"), n.get("type_label")) for n in nodes}, key=lambda x: str(x[1]))
    type_opts = "".join(f"<option value='{html_lib.escape(str(t[0]))}'>{html_lib.escape(str(t[1]))}</option>" for t in types)
    # 初始化阶段卡（静态输出，JS 只做搜索/过滤，移动端不会因动画空白）
    phase_cards = []
    for p in phases:
        rel = p.get("relation_from_prev") or {}
        kn = "".join(
            f"<li><span class='tag'>{html_lib.escape(str(x.get('type_label') or ''))}</span> "
            f"<b>第{x.get('chapter_no')}章</b> {html_lib.escape(str(x.get('event') or ''))} "
            f"<code>{html_lib.escape(str(x.get('id') or ''))}</code></li>" for x in (p.get("key_nodes") or []))
        kc = "".join(f"<li>{html_lib.escape(str(x))}</li>" for x in (p.get("key_changes") or []))
        phase_cards.append(f"""<article class="phase-card" data-phase="{html_lib.escape(str(p.get('id')))}">
  <div class="phase-head"><span class="phase-badge">{int(p.get('order') or 0)}</span>
    <div><h3>{html_lib.escape(str(p.get('name') or ''))}</h3>
    <p class="muted">第{p.get('chapter_start')}–{p.get('chapter_end')}章 · {p.get('chapters')}章 · 驱动：{html_lib.escape(str(p.get('core_driver') or ''))}</p></div></div>
  <p class="rel"><b>来自上一阶段：</b><span class="tag rel-tag">{html_lib.escape(str(rel.get('label') or ''))}</span> {html_lib.escape(str(rel.get('reason') or ''))}</p>
  <p>{html_lib.escape(str(p.get('summary') or ''))}</p>
  <details><summary>关键节点（{len(p.get('key_nodes') or [])}）与关键变化</summary>
    <ul class="kn">{kn or '<li class="muted">未抽取到节点</li>'}</ul>
    <ul>{kc or '<li class="muted">原文未提及明确阶段变化</li>'}</ul>
  </details>
  <p class="muted small">核心地点：{html_lib.escape('、'.join(p.get('top_places') or []) or '原文未提及')} ｜ 核心人物：{html_lib.escape('、'.join(p.get('top_characters') or []) or '原文未提及')} ｜ 置信度 {p.get('confidence')}</p>
</article>""")
    hist_rows = []
    for h in hist:
        hist_rows.append(f"""<div class="hist-item" data-search="{html_lib.escape((str(h.get('time_label'))+' '+str(h.get('era_band'))+' '+str(h.get('event'))+' '+str(h.get('evidence_quote'))).lower())}">
  <div class="hist-dot"></div><div class="hist-body"><div class="hist-meta"><span class="tag">{html_lib.escape(str(h.get('time_label') or '时间未明'))}</span>
  <span class="tag era">{html_lib.escape(str(h.get('era_band') or '时间未明'))}</span>
  <span class="muted small">首次揭示：第{h.get('revealed_at_chapter')}章 ｜ 排序：{html_lib.escape(str(h.get('order_basis') or ''))} ｜ {html_lib.escape(str(h.get('id') or ''))}</span></div>
  <p class="hist-event">{html_lib.escape(str(h.get('event') or ''))}</p>
  <p class="quote">「{html_lib.escape(str(h.get('evidence_quote') or ''))}」</p></div></div>""")
    node_rows = []
    for n in nodes:
        search = f"{n.get('id')} {n.get('chapter_no')} {n.get('type_label')} {n.get('event')} {n.get('evidence_quote')} {' '.join(n.get('entities') or [])}".lower()
        node_rows.append(f"""<tr class="node-row" data-type="{html_lib.escape(str(n.get('node_type') or ''))}" data-search="{html_lib.escape(search)}">
  <td>{html_lib.escape(str(n.get('id') or ''))}</td><td>{n.get('chapter_no')}</td><td><span class="tag">{html_lib.escape(str(n.get('type_label') or ''))}</span></td>
  <td>{html_lib.escape(str(n.get('event') or ''))}<div class="quote">「{html_lib.escape(str(n.get('evidence_quote') or ''))}」</div></td>
  <td>{html_lib.escape(str(n.get('change_hint') or FIELD_MISSING))}</td>
  <td>{html_lib.escape(str(n.get('driver') or FIELD_MISSING))}<br><span class="muted small">后续：{html_lib.escape(str(n.get('consequence') or FIELD_MISSING))}</span></td>
  <td>{html_lib.escape(str(n.get('story_time_label') or FIELD_MISSING))}{'<br><span class="tag">回忆/插叙</span>' if n.get('narrative_mode') == 'flashback' else ''}</td></tr>""")
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>全局时间线与世界历史历程</title>
<style>
:root{{--bg:#faf6ee;--card:#fffdf8;--ink:#2d241d;--muted:#6b6259;--line:#dfd5c4;--gold:#8a5a2b;--accent:#7c4a2d;--ok:#2f6b4f;--warn:#8a5a2b}}
*{{box-sizing:border-box}} body{{margin:0;background:var(--bg);color:var(--ink);font:14px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif}}
.wrap{{max-width:1180px;margin:0 auto;padding:18px 14px 60px}} header{{background:linear-gradient(135deg,#3d2a1b,#7c4a2d);color:#fff8ec;border-radius:16px;padding:20px 20px 16px;margin-bottom:14px}}
h1{{margin:0 0 6px;font-size:24px}} h2{{margin:0 0 10px;font-size:18px}} h3{{margin:0;font-size:15px}} .muted{{color:var(--muted)}} .small{{font-size:12px}}
.stats{{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:8px;margin-top:12px}}
.stat{{background:rgba(255,255,255,.12);border:1px solid rgba(255,255,255,.22);border-radius:11px;padding:9px 10px}}
.stat b{{display:block;font-size:20px}} .stat span{{font-size:12px;opacity:.86}}
section{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px;margin:12px 0}}
.tabs{{display:flex;gap:8px;flex-wrap:wrap;margin:10px 0}}
.tabs button{{border:1px solid var(--line);background:#fff8ee;color:var(--ink);border-radius:999px;padding:7px 12px;cursor:pointer;font-size:13px}}
.tabs button.on{{background:var(--accent);color:#fff;border-color:var(--accent)}}
.tab-panel{{display:none}} .tab-panel.on{{display:block}}
.phase-rail{{border-left:3px solid #d9b98c;margin-left:8px;padding-left:14px}}
.phase-card{{position:relative;background:#fffaf1;border:1px solid var(--line);border-radius:13px;padding:12px 14px;margin:0 0 12px}}
.phase-card:before{{content:'';position:absolute;left:-21px;top:17px;width:11px;height:11px;border-radius:50%;background:var(--gold);border:2px solid #fffaf1}}
.phase-head{{display:flex;gap:10px;align-items:flex-start}} .phase-badge{{display:inline-flex;align-items:center;justify-content:center;width:26px;height:26px;border-radius:50%;background:var(--accent);color:#fff;font-weight:700;flex:0 0 auto}}
.phase-card h3{{font-size:15.5px}} .rel{{background:#f6efe2;border-radius:9px;padding:7px 9px;font-size:13px}} .rel-tag{{background:#8a5a2b;color:#fff}}
details summary{{cursor:pointer;color:var(--accent);font-weight:600;margin:6px 0}} .kn{{padding-left:18px}} .kn li{{margin:4px 0}}
.tag{{display:inline-block;background:#efe4d1;border-radius:999px;padding:1px 8px;font-size:11.5px;color:#4d3522;margin-right:4px}}
.era{{background:#e3efe7;color:#23533d}} .quote{{color:#6d5b49;font-size:12.5px;border-left:2px solid #d8c7ae;padding-left:7px;margin:4px 0}}
.hist-wrap{{position:relative;margin-left:6px;padding-left:18px;border-left:2px solid #d8c7ae}}
.hist-item{{position:relative;padding:0 0 14px}} .hist-dot{{position:absolute;left:-25px;top:5px;width:10px;height:10px;border-radius:50%;background:var(--ok);border:2px solid #fffdf8}}
.hist-body{{background:#fffaf1;border:1px solid var(--line);border-radius:11px;padding:9px 11px}} .hist-event{{margin:5px 0 2px;font-size:13.5px}}
.controls{{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:8px}}
.controls input,.controls select{{border:1px solid var(--line);border-radius:9px;padding:8px 10px;background:#fff;font-size:13px;color:var(--ink)}}
.controls input{{flex:1;min-width:160px}}
.table-wrap{{overflow:auto;max-height:76vh;border:1px solid var(--line);border-radius:10px}} table{{border-collapse:collapse;width:100%;min-width:900px;font-size:12.8px}}
th,td{{border-bottom:1px solid #eadfce;padding:7px 8px;vertical-align:top;text-align:left}} th{{position:sticky;top:0;background:#f2e8d8;z-index:1}}
.note{{background:#f6efe2;border-radius:10px;padding:10px 12px;font-size:13px}} code{{background:#efe4d1;border-radius:5px;padding:1px 5px;font-size:12px}}
@media(max-width:640px){{.wrap{{padding:10px 8px 50px}} h1{{font-size:20px}} section{{padding:11px}} .phase-card{{padding:10px}}}}
</style></head>
<body><div class="wrap">
<header><h1>🕰 全局时间线与世界历史历程</h1>
<p>《{html_lib.escape((rep.get('source') or {}).get('files',[''])[0])}》 ｜ 生成：{html_lib.escape(rep['generated_at'])} ｜ 规则：{html_lib.escape(rep.get('rules_source') or '')}</p>
<div class="stats">
<div class="stat"><b>{s['chapters']}</b><span>扫描章节</span></div>
<div class="stat"><b>{s['phases']}</b><span>主线阶段</span></div>
<div class="stat"><b>{s['nodes']}</b><span>关键节点</span></div>
<div class="stat"><b>{s['world_history']}</b><span>世界历史条目</span></div>
<div class="stat"><b>{s['time_markers']}</b><span>时间线索命中</span></div>
<div class="stat"><b>{s['flashbacks']}</b><span>回忆/插叙节点</span></div>
</div></header>

<div class="tabs">
<button class="on" data-tab="phases">🧭 主线阶段</button>
<button data-tab="history">🌌 世界历史年表</button>
<button data-tab="nodes">📍 关键节点</button>
<button data-tab="method">🧩 方法与边界</button>
</div>

<div class="tab-panel on" id="tab-phases"><section><h2>主线阶段（按叙事顺序）</h2>
<p class="muted">自动分段依据：转折信号、节点类型、阶段边界词与剧情事件；阶段不等于作者原卷。每个阶段都标出“来自上一阶段的演进关系”与关键变化。</p>
<div class="phase-rail">{''.join(phase_cards) or '<p class="muted">未切分阶段</p>'}</div>
</section></div>

<div class="tab-panel" id="tab-history"><section><h2>🌌 世界历史年表（故事时间从早到晚）</h2>
<p class="muted">按原文明确「X年前」或时代词排序；「上古/远古/当年」只给时代带与排序依据，不换算精确年份。每条都标出叙事中首次揭示的章节。</p>
<div class="controls"><input id="histSearch" placeholder="搜索时间/事件/原文短引…"></div>
<div class="hist-wrap" id="histList">{''.join(hist_rows) or '<p class="muted">未抽取到有证据的世界历史条目；可补人工卡。</p>'}</div>
</section></div>

<div class="tab-panel" id="tab-nodes"><section><h2>📍 关键节点（自动候选，最多 {len(nodes)} 条）</h2>
<div class="controls"><input id="nodeSearch" placeholder="搜索章节/事件/证据/实体…"><select id="typeFilter"><option value="">全部类型</option>{type_opts}</select></div>
<div class="table-wrap"><table><thead><tr><th>节点</th><th>章</th><th>类型</th><th>事件与证据（≤30字）</th><th>前后变化</th><th>驱动 / 后续线索</th><th>时间线索</th></tr></thead>
<tbody id="nodeBody">{''.join(node_rows) or '<tr><td colspan="7" class="muted">暂无节点</td></tr>'}</tbody></table></div>
<p class="muted small" id="nodeCount"></p>
</section></div>

<div class="tab-panel" id="tab-method"><section><h2>🧩 方法与边界</h2>
<p class="note">{html_lib.escape(rep['disclaimer'])}</p>
<h3>自识别 + 自动进化（不写死单书）</h3>
<ul>
<li>通用词表：<code>assets/timeline-taxonomy.json</code>（时间线索 / 节点类型 / 阶段关系 / 时代带 / 噪声过滤），只放跨书通用词。</li>
<li>单书覆盖：<code>&lt;deep-dive&gt;/_forge/book-lexicon.json</code> 的 <code>timeline</code> 段：<code>extra_node_keywords</code> / <code>blocked_keywords</code> / <code>phase_ranges</code>。</li>
<li>反馈闭环：<code>deep_dive.py learn record &lt;deep-dive&gt; --kind reject --module timeline --target &lt;噪声词&gt;</code>；<code>rename</code> 改显示名，<code>accept</code> 加权；再跑 <code>timeline scan</code> 即生效。</li>
<li>人工卡：<code>timeline/cards/</code>（已生成模板）。人工阶段卡覆盖自动阶段；人工节点/世界历史合并并标 <code>source=manual</code>。</li>
</ul>
<h3>写前/写后命令</h3>
<pre>deep_dive.py timeline query &lt;deep-dive&gt; --chapter 120
deep_dive.py timeline check &lt;deep-dive&gt; --chapter 120</pre>
<h3>世界历史揭示顺序（按首次揭示章）</h3>
<ul id="revealList"></ul>
</section></div>
<p class="muted small">novel-style-forge · timeline_atlas v{VERSION} · JSON: timeline-map.json ｜ MD: timeline-map.md ｜ 一页速查: timeline-brief.md</p>
</div>
<script>
const DATA = {_json_for_script(data)};
function esc(s){{return String(s==null?'':s).replace(/[&<>"']/g,c=>({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}})[c]);}}
document.querySelectorAll('.tabs button').forEach(b=>b.addEventListener('click',()=>{{
  document.querySelectorAll('.tabs button').forEach(x=>x.classList.remove('on'));
  document.querySelectorAll('.tab-panel').forEach(x=>x.classList.remove('on'));
  b.classList.add('on'); document.getElementById('tab-'+b.dataset.tab).classList.add('on');
}}));
function filterNodes(){{
  const q=document.getElementById('nodeSearch').value.trim().toLowerCase();
  const t=document.getElementById('typeFilter').value;
  let n=0; document.querySelectorAll('#nodeBody .node-row').forEach(tr=>{{
    const okQ=!q||(tr.dataset.search||'').includes(q); const okT=!t||tr.dataset.type===t;
    tr.style.display=(okQ&&okT)?'':'none'; if(okQ&&okT)n++;
  }});
  document.getElementById('nodeCount').textContent='显示 '+n+' / '+document.querySelectorAll('#nodeBody .node-row').length+' 条（自动候选，需回原文复核）';
}}
function filterHist(){{
  const q=document.getElementById('histSearch').value.trim().toLowerCase();
  document.querySelectorAll('#histList .hist-item').forEach(el=>{{el.style.display=(!q||(el.dataset.search||'').includes(q))?'':'none';}});
}}
document.getElementById('nodeSearch').addEventListener('input',filterNodes);
document.getElementById('typeFilter').addEventListener('change',filterNodes);
document.getElementById('histSearch').addEventListener('input',filterHist);
filterNodes();
const rv=document.getElementById('revealList');
(DATA.reveal_order||[]).slice(0,80).forEach(x=>{{
  const li=document.createElement('li'); li.textContent='第'+x.revealed_at_chapter+'章｜'+x.time_label+'｜'+x.event+'（'+x.id+'）'; rv.appendChild(li);
}});
</script></body></html>"""


# ---------------------------------------------------------------------------
# 查询与写前检查
# ---------------------------------------------------------------------------

def _load_map(target: str) -> Tuple[Dict[str, Any], Path]:
    p = Path(target).expanduser()
    if p.is_dir() and (p / "timeline" / "timeline-map.json").exists():
        p = p / "timeline" / "timeline-map.json"
    elif p.is_dir() and (p / "timeline-map.json").exists():
        p = p / "timeline-map.json"
    if not p.exists():
        raise FileNotFoundError(f"找不到 timeline-map.json：{p}（先运行 deep_dive.py timeline scan）")
    return json.loads(p.read_text(encoding="utf-8")), p


def _phase_for(rep: Dict[str, Any], chapter: int) -> Optional[Dict[str, Any]]:
    for p in rep.get("phases") or []:
        try:
            if int(p.get("chapter_start") or 0) <= chapter <= int(p.get("chapter_end") or 0):
                return p
        except Exception:
            continue
    return None


def cmd_query(args: argparse.Namespace) -> int:
    rep, path = _load_map(args.dir)
    out: Dict[str, Any] = {"file": str(path), "chapter": args.chapter, "phase": None, "nodes": [], "world_history": [], "phases": []}
    if args.phase:
        pid = str(args.phase)
        out["phases"] = [p for p in rep.get("phases") or [] if str(p.get("id")) == pid or str(p.get("order")) == pid]
    if args.chapter:
        ph = _phase_for(rep, int(args.chapter))
        out["phase"] = ph
        out["nodes"] = [n for n in rep.get("nodes") or [] if int(n.get("chapter_no") or 0) == int(args.chapter)]
        out["world_history"] = [h for h in rep.get("world_history") or [] if int(h.get("revealed_at_chapter") or 0) <= int(args.chapter)]
    if args.q:
        q = args.q.strip().lower()
        out["nodes"] = [n for n in rep.get("nodes") or [] if q in (str(n.get("event")) + " " + str(n.get("evidence_quote")) + " " + " ".join(n.get("entities") or [])).lower()]
        out["world_history"] = [h for h in rep.get("world_history") or [] if q in (str(h.get("event")) + " " + str(h.get("evidence_quote")) + " " + str(h.get("time_label"))).lower()]
        out["phases"] = [p for p in rep.get("phases") or [] if q in (str(p.get("name")) + " " + str(p.get("summary")) + " " + " ".join(p.get("top_places") or [])).lower()]
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0
    if out["phase"]:
        p = out["phase"]
        rel = p.get("relation_from_prev") or {}
        print(f"第{args.chapter}章所属阶段：{p.get('name')}｜演进：{rel.get('label')}｜驱动：{p.get('core_driver')}")
    for p in out["phases"]:
        print(f"{p.get('id')} {p.get('name')}")
    for n in out["nodes"][:30]:
        print(f"  [{n.get('id')}] 第{n.get('chapter_no')}章 {n.get('type_label')}｜{n.get('event')}｜「{n.get('evidence_quote')}」")
    if out["world_history"]:
        print(f"截至该章已揭示世界历史（{len(out['world_history'])} 条）：")
        for h in out["world_history"][:30]:
            print(f"  [{h.get('id')}] {h.get('time_label')}（{h.get('era_band')}）｜{h.get('event')}｜首次揭示第{h.get('revealed_at_chapter')}章")
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    rep, path = _load_map(args.dir)
    chapter = int(args.chapter)
    ph = _phase_for(rep, chapter)
    phases = rep.get("phases") or []
    prev_phase = None
    if ph:
        for p in phases:
            if int(p.get("order") or 0) == int(ph.get("order") or 0) - 1:
                prev_phase = p
    nodes_before = [n for n in rep.get("nodes") or [] if int(n.get("chapter_no") or 0) < chapter]
    recent = sorted(nodes_before, key=lambda n: (-int(n.get("chapter_no") or 0), -int(n.get("order") or 0)))[:8]
    active_hist = [h for h in rep.get("world_history") or [] if int(h.get("revealed_at_chapter") or 0) <= chapter]
    active_nodes = [n for n in rep.get("nodes") or [] if int(n.get("chapter_no") or 0) == chapter]
    report = {
        "file": str(path), "chapter": chapter, "phase": ph, "previous_phase": prev_phase,
        "recent_nodes": recent, "chapter_nodes": active_nodes,
        "world_history_known": active_hist[:30],
        "warnings": [],
    }
    if not ph:
        report["warnings"].append(f"第{chapter}章不在任何已切分阶段内（可能超出全书章节或人工阶段未覆盖）")
    if ph and not active_nodes:
        report["warnings"].append(f"第{chapter}章没有自动节点；可参考同阶段关键节点或补人工卡")
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"第{chapter}章写前时间线检查（全书 {rep['summary'].get('chapters')} 章 / {rep['summary'].get('phases')} 阶段）")
        if ph:
            rel = ph.get("relation_from_prev") or {}
            print(f"当前阶段：{ph.get('name')}｜驱动：{ph.get('core_driver')}｜来自上一阶段：{rel.get('label')} — {rel.get('reason')}")
        if prev_phase:
            print(f"上一阶段：{prev_phase.get('name')}（{prev_phase.get('chapter_end')}章结束）")
        print("近期关键节点（写前承接用）：")
        for n in recent[:6]:
            print(f"  - 第{n.get('chapter_no')}章 [{n.get('type_label')}] {n.get('event')}｜变化：{n.get('change_hint') or FIELD_MISSING}")
        print(f"截至本章已揭示世界历史：{len(active_hist)} 条")
        for h in active_hist[:8]:
            print(f"  - {h.get('time_label')}（{h.get('era_band')}，揭示于第{h.get('revealed_at_chapter')}章）：{h.get('event')}")
        for w in report["warnings"]:
            print(f"  ⚠ {w}")
    return 2 if (args.strict and report["warnings"]) else 0


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def cmd_scan(args: argparse.Namespace) -> int:
    rep = scan(args.source, args.out, cards_path=args.cards, max_nodes=args.max_nodes,
               max_history=args.max_history, phases_n=args.phases)
    s = rep["summary"]
    if args.json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    else:
        print(f"全局时间线已生成：{rep['outputs']['json']}")
        print(f"章节 {s['chapters']}｜阶段 {s['phases']}｜节点 {s['nodes']}（候选 {s['node_candidates']}）｜世界历史 {s['world_history']}｜时间线索 {s['time_markers']}｜回忆/插叙节点 {s['flashbacks']}")
        print("阶段一览：")
        for p in rep["phases"]:
            rel = p.get("relation_from_prev") or {}
            print(f"  {p['id']} 第{p['chapter_start']}–{p['chapter_end']}章｜{p['title']}｜驱动：{p['core_driver']}｜演进：{rel.get('label')}")
        if rep.get("manual", {}).get("invalid"):
            print(f"人工卡警告 {len(rep['manual']['invalid'])} 条：")
            for e in rep["manual"]["invalid"][:5]:
                print(f"  - {e}")
    return 0


def add_timeline_subparser(parser: argparse.ArgumentParser) -> None:
    sub = parser.add_subparsers(dest="timeline_command", required=True)

    ps = sub.add_parser("scan", help="全局时间线扫描：主线阶段、关键节点、演进关系、世界历史年表（故事时间+揭示顺序）")
    ps.add_argument("source", help="小说 txt 文件或目录")
    ps.add_argument("--out", required=True, help="deep-dive 输出目录")
    ps.add_argument("--cards", default="", help="人工卡 JSON 或目录；默认读取 <out>/timeline/cards")
    ps.add_argument("--max-nodes", type=int, default=0, help="关键节点上限（默认按章节数自适应，最多 260）")
    ps.add_argument("--max-history", type=int, default=80, help="世界历史条目上限（默认 80）")
    ps.add_argument("--phases", type=int, default=0, help="手动指定阶段数量（默认按章节数自适应 1–10）")
    ps.add_argument("--json", action="store_true", help="输出 JSON")
    ps.set_defaults(func=cmd_scan)

    pq = sub.add_parser("query", help="查询章节/阶段/关键词对应的时间线节点与世界历史")
    pq.add_argument("dir", help="deep-dive 目录或 timeline-map.json")
    pq.add_argument("--chapter", type=int, help="章节号")
    pq.add_argument("--phase", help="阶段 id（如 phase-003）或序号")
    pq.add_argument("--q", help="关键词搜索事件/证据/实体/世界历史")
    pq.add_argument("--json", action="store_true", help="输出 JSON")
    pq.set_defaults(func=cmd_query)

    pc = sub.add_parser("check", help="写前检查：当前阶段、上一阶段演进、近期节点、截至本章已揭示世界历史")
    pc.add_argument("dir", help="deep-dive 目录或 timeline-map.json")
    pc.add_argument("--chapter", type=int, required=True, help="要写的章节号")
    pc.add_argument("--json", action="store_true", help="输出 JSON")
    pc.add_argument("--strict", action="store_true", help="有警告时返回 2")
    pc.set_defaults(func=cmd_check)


def dispatch_timeline(args: argparse.Namespace) -> int:
    return int(args.func(args) or 0)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="timeline_atlas.py", description="全局时间线与世界历史历程（主线阶段、关键节点、演进关系、世界历史年表）")
    add_timeline_subparser(p)
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    p = build_parser()
    args = p.parse_args(argv)
    try:
        return dispatch_timeline(args)
    except FileNotFoundError as e:
        print(f"错误：{e}", file=sys.stderr)
        return 1
    except json.JSONDecodeError as e:
        print(f"错误：JSON 解析失败：{e}", file=sys.stderr)
        return 1
    except ValueError as e:
        print(f"错误：{e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
