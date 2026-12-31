#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
tag_profile.py — 番茄小说标签画像（频道 / 主分类 / 阅读标签 / 内容标签自动候选）

定位：拆解阶段的“描述性画像”，不是平台审核结论，也不是开书表单的最终决定。
- 多标签候选：每个分类给出多个候选，带分数、置信度、覆盖章节、命中次数、阶段漂移与 ≤30 字证据
- 表单收敛：另出一份按番茄上限收敛的 form_fit（主分类/世界观只能 1 个）
- 人工覆盖：--set "主分类=...;主题=...;角色=...;阅读情节=...;内容情节=...;情感=...;人设=...;世界观=..."

用法：
  python -X utf8 deep_dive.py tags scan "<对标文件或目录>" \
      --book-map "<项目目录>\\book-map\\book-map.json" \
      --out "<项目目录>\\deep-dive" [--channel auto|男频|女频] [--set "..."] [--top 12]
"""
from __future__ import annotations

import argparse
import html
import json
import math
import re
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import style_forge as sf
import book_scan as bs

SKILL_DIR = Path(__file__).resolve().parent.parent
ASSETS = SKILL_DIR / "assets"
CATALOG_PATH = ASSETS / "tomato-tags.json"
LEXICON_PATH = ASSETS / "tomato-tag-lexicon.json"

CATEGORY_ORDER: List[Tuple[str, str]] = [
    ("read", "主分类"), ("read", "主题"), ("read", "角色"), ("read", "情节"),
    ("content", "情节"), ("content", "情感"), ("content", "人设"), ("content", "世界观"),
]
CATEGORY_LABEL = {
    ("read", "主分类"): "阅读标签 · 主分类",
    ("read", "主题"): "阅读标签 · 主题",
    ("read", "角色"): "阅读标签 · 角色",
    ("read", "情节"): "阅读标签 · 情节",
    ("content", "情节"): "内容标签 · 情节",
    ("content", "情感"): "内容标签 · 情感",
    ("content", "人设"): "内容标签 · 人设",
    ("content", "世界观"): "内容标签 · 世界观",
}
SET_KEYS: Dict[str, Tuple[str, str]] = {
    "主分类": ("read", "主分类"),
    "主题": ("read", "主题"),
    "角色": ("read", "角色"),
    "阅读情节": ("read", "情节"),
    "内容情节": ("content", "情节"),
    "情感": ("content", "情感"),
    "人设": ("content", "人设"),
    "世界观": ("content", "世界观"),
}
DISCLAIMER = (
    "自动标签只是基于关键词/同义词/章节证据的候选画像，不是平台编辑定论，也不是对作者或作品的评价。"
    "高分不等于官方分类，低分不等于没有；主分类、频道与低置信度项必须人工回原文确认。"
)
CONFLICT_PAIRS: List[Tuple[str, str, str]] = [
    ("多女主", "1v1", "多女主不能与 1v1 同选"),
    ("多女主", "双洁", "多女主不能与 双洁 同选"),
    ("多女主", "单女主", "多女主不能与 单女主 同选"),
    ("多女主", "无女主", "多女主不能与 无女主 同选"),
    ("无女主", "追妻", "无女主不能与 追妻 同选"),
    ("无女主", "宠妻", "无女主不能与 宠妻 同选"),
    ("无女主", "1v1", "无女主不能与 1v1 同选"),
    ("无女主", "先婚后爱", "无女主不能与 先婚后爱 同选"),
    ("无女主", "单女主", "无女主不能与 单女主 同选"),
    ("单女主", "无女主", "单女主不能与 无女主 同选"),
    ("单女主", "多女主", "单女主不能与 多女主 同选"),
    ("多CP", "1v1", "多CP 不能与 1v1 同选"),
    ("多CP", "双洁", "多CP 不能与 双洁 同选"),
    ("多CP", "无CP", "多CP 不能与 无CP 同选"),
    ("无CP", "1v1", "无CP 不能与 1v1 同选"),
    ("无CP", "宠妻", "无CP 不能与 宠妻 同选"),
    ("无CP", "追妻", "无CP 不能与 追妻 同选"),
    ("无CP", "多女主", "无CP 不能与 多女主 同选"),
    ("无CP", "单女主", "无CP 不能与 单女主 同选"),
]


def safe_console(text: str = "") -> None:
    try:
        print(text)
    except UnicodeEncodeError:
        enc = getattr(sys.stdout, "encoding", None) or "utf-8"
        print(text.encode("utf-8", errors="replace").decode(enc, errors="replace"))


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def load_catalog() -> Dict[str, Any]:
    for p in (CATALOG_PATH, SKILL_DIR.parent / "novel-direction-forge" / "assets" / "tomato-tags.json"):
        if p.exists():
            data = load_json(p)
            if isinstance(data, dict) and "channels" in data:
                return data
    raise FileNotFoundError(f"找不到番茄标签清单：{CATALOG_PATH}")


def load_lexicon() -> Dict[str, Any]:
    if LEXICON_PATH.exists():
        data = load_json(LEXICON_PATH)
        if isinstance(data, dict):
            return data
    return {}


def _is_ascii_word(term: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9]+", term or ""))


def compile_terms(terms: Sequence[str]) -> Optional[re.Pattern]:
    parts: List[str] = []
    for t in sorted({str(x).strip() for x in terms if str(x).strip()}, key=len, reverse=True):
        if _is_ascii_word(t):
            parts.append(r"(?<![A-Za-z0-9])" + re.escape(t) + r"(?![A-Za-z0-9])")
        else:
            parts.append(re.escape(t))
    if not parts:
        return None
    return re.compile("|".join(parts), re.IGNORECASE)


def _count_simple(text: str, term: str) -> int:
    if _is_ascii_word(term):
        return len(re.findall(r"(?<![A-Za-z0-9])" + re.escape(term) + r"(?![A-Za-z0-9])", text, re.IGNORECASE))
    return text.count(term)


def _find_simple(text: str, term: str) -> Tuple[int, int]:
    if _is_ascii_word(term):
        m = re.search(r"(?<![A-Za-z0-9])" + re.escape(term) + r"(?![A-Za-z0-9])", text, re.IGNORECASE)
        return (m.start(), len(m.group(0))) if m else (-1, 0)
    pos = text.find(term)
    return (pos, len(term)) if pos >= 0 else (-1, 0)


def make_snippet(text: str, pos: int, length: int, max_len: int = 30) -> str:
    start = max(0, pos - 9)
    end = min(len(text), pos + length + 18)
    s = re.sub(r"\s+", " ", text[start:end]).strip()
    if start > 0:
        s = "…" + s
    if end < len(text):
        s = s + "…"
    if len(s) > max_len:
        s = s[: max(1, max_len - 1)] + "…"
    return s


def build_phases(book_map: Dict[str, Any], chapters: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    segs = book_map.get("segments") or []
    phases: List[Dict[str, Any]] = []
    if isinstance(segs, list) and segs and all("start_chapter" in s and "end_chapter" in s for s in segs):
        for i, s in enumerate(segs, 1):
            phases.append({
                "index": i,
                "label": s.get("label") or f"第{i}段",
                "start": int(s["start_chapter"]),
                "end": int(s["end_chapter"]),
            })
        return phases
    if not chapters:
        return []
    n = 5
    total = len(chapters)
    for i in range(n):
        a = int(i * total / n)
        b = int((i + 1) * total / n) - 1
        a = min(a, total - 1)
        b = max(a, min(b, total - 1))
        phases.append({
            "index": i + 1,
            "label": f"第{i + 1}段（第{chapters[a].get('chapter_no', a + 1)}–{chapters[b].get('chapter_no', b + 1)}章）",
            "start": int(chapters[a].get("chapter_no") or a + 1),
            "end": int(chapters[b].get("chapter_no") or b + 1),
        })
    return phases


def _phase_idx(chapter_no: int, phases: Sequence[Dict[str, Any]]) -> int:
    for i, p in enumerate(phases):
        if p["start"] <= chapter_no <= p["end"]:
            return i
    return 0 if chapter_no <= (phases[0]["start"] if phases else 0) else max(0, len(phases) - 1)


def _drift_label(phase_cov: Sequence[float]) -> str:
    if not phase_cov:
        return "—"
    hi, lo = max(phase_cov), min(phase_cov)
    early = sum(phase_cov[:2]) / max(1, min(2, len(phase_cov)))
    late = sum(phase_cov[-2:]) / max(1, min(2, len(phase_cov)))
    if hi - lo <= 0.12 and lo >= 0.1:
        return "全书稳定"
    if late - early >= 0.2:
        return "后期上升"
    if early - late >= 0.2:
        return "前期为主"
    peak = phase_cov.index(hi)
    if peak in (1, 2, 3):
        return "中段集中"
    return "阶段波动"


def scan_tag(
    tag: str,
    entry: Dict[str, Any],
    chapters: Sequence[Dict[str, Any]],
    phases: Sequence[Dict[str, Any]],
    total_chars: int,
    curated: bool,
) -> Dict[str, Any]:
    terms = [str(x) for x in (entry.get("terms") or [tag]) if str(x).strip()]
    if not terms:
        terms = [tag]
    weight = float(entry.get("weight", 1.0 if curated else 0.78))
    with_terms = [str(x) for x in (entry.get("with") or []) if str(x).strip()]
    with_pat = compile_terms(with_terms) if with_terms else None
    pat = compile_terms(terms) if (len(terms) > 1 or _is_ascii_word(terms[0])) else None
    single = terms[0] if (len(terms) == 1 and not _is_ascii_word(terms[0])) else ""

    total = len(chapters)
    nph = max(1, len(phases))
    phase_chapters = [0] * nph
    phase_hits = [0] * nph
    for ch in chapters:
        p = _phase_idx(int(ch.get("chapter_no") or 1), phases)
        phase_chapters[p] += 1

    hits = 0
    chapters_hit = 0
    phase_chapter_hit = [0] * nph
    candidates: List[Dict[str, Any]] = []
    matched_counter: Dict[str, int] = {}

    for ch in chapters:
        text = ch.get("text") or ""
        if not text:
            continue
        if with_pat is not None and not with_pat.search(text):
            continue
        pos = -1
        length = 0
        cnt = 0
        if single:
            cnt = text.count(single)
            if cnt:
                pos = text.find(single)
                length = len(single)
                matched_counter[single] = matched_counter.get(single, 0) + cnt
        elif pat is not None:
            ms = list(pat.finditer(text))
            cnt = len(ms)
            if cnt:
                pos = ms[0].start()
                length = len(ms[0].group(0))
                for m in ms:
                    g = m.group(0)
                    matched_counter[g] = matched_counter.get(g, 0) + 1
        if cnt <= 0:
            continue
        cno = int(ch.get("chapter_no") or 1)
        p = _phase_idx(cno, phases)
        chapters_hit += 1
        hits += cnt
        phase_chapter_hit[p] += 1
        phase_hits[p] += cnt
        candidates.append({
            "chapter_no": cno,
            "title": ch.get("title", ""),
            "phase": p,
            "snippet": make_snippet(text, pos, length),
        })

    # 要求组：书级覆盖率门槛；不满足则大幅降权并标记
    gate_failed = False
    gate_notes: List[str] = []
    req_groups = entry.get("requires") or []
    if isinstance(req_groups, list):
        min_cov = float(entry.get("require_min_coverage", 0.015))
        for gi, group in enumerate(req_groups):
            if not isinstance(group, list):
                continue
            gpat = compile_terms(group) or compile_terms([str(group)])
            if gpat is None:
                continue
            gh = 0
            for ch in chapters:
                if gpat.search(ch.get("text") or ""):
                    gh += 1
            cov = gh / total if total else 0.0
            if cov < min_cov:
                gate_failed = True
                gate_notes.append(f"语境条件 {gi + 1} 覆盖率仅 {cov:.1%}")

    coverage = chapters_hit / total if total else 0.0
    density = hits / max(total_chars / 10000.0, 1e-9)
    cov_score = min(1.0, coverage)
    den_score = 1.0 - math.exp(-hits / 350.0)
    phase_spread = sum(1 for x in phase_chapter_hit if x > 0) / max(1, nph)
    # 50% 覆盖 + 28% 命中饱和 + 20% 阶段覆盖：避免高覆盖时大面积顶到 99.9
    raw = 100.0 * (0.52 * cov_score + 0.28 * den_score + 0.20 * phase_spread)
    score = max(0.0, min(99.0, raw * weight))
    if gate_failed:
        score *= 0.3
    score = round(score, 1)

    if score >= 68 and coverage >= 0.22:
        conf = "high"
    elif score >= 40 and coverage >= 0.10:
        conf = "mid"
    elif score >= 25:
        conf = "low"
    else:
        conf = "noise"

    phase_cov = [round((phase_chapter_hit[i] / phase_chapters[i]) if phase_chapters[i] else 0.0, 3) for i in range(nph)]

    # 证据：最多 3 条，优先跨阶段
    evidence: List[Dict[str, Any]] = []
    if candidates:
        chosen_idx: List[int] = []
        for target in (0, nph // 2, nph - 1):
            for i, c in enumerate(candidates):
                if i not in chosen_idx and c["phase"] == target:
                    chosen_idx.append(i)
                    break
        for i, c in enumerate(candidates):
            if len(chosen_idx) >= 3:
                break
            if i not in chosen_idx:
                chosen_idx.append(i)
        chosen_idx = sorted(chosen_idx[:3])
        evidence = [
            {"chapter_no": candidates[i]["chapter_no"], "title": candidates[i]["title"],
             "phase": candidates[i]["phase"] + 1, "snippet": candidates[i]["snippet"]}
            for i in chosen_idx
        ]

    top_terms = sorted(matched_counter.items(), key=lambda kv: (-kv[1], kv[0]))[:6]
    return {
        "name": tag,
        "score": score,
        "confidence": conf,
        "hits": hits,
        "chapters_hit": chapters_hit,
        "coverage": round(coverage, 3),
        "density_per_10k": round(density, 2),
        "phase_coverage": phase_cov,
        "phase_hits": phase_hits,
        "drift": _drift_label(phase_cov),
        "matched_terms": [{"term": k, "hits": v} for k, v in top_terms],
        "evidence": evidence,
        "curated": curated,
        "weight": weight,
        "gate_failed": gate_failed,
        "gate_notes": gate_notes,
    }


def evaluate_category(
    section: str, category: str, tags: Sequence[str], lexicon: Dict[str, Any],
    chapters: Sequence[Dict[str, Any]], phases: Sequence[Dict[str, Any]], total_chars: int, top_n: int = 15,
) -> List[Dict[str, Any]]:
    lex_cat = ((lexicon.get(section) or {}).get(category) or {}) if isinstance(lexicon, dict) else {}
    out: List[Dict[str, Any]] = []
    for tag in tags:
        entry = lex_cat.get(tag) if isinstance(lex_cat, dict) else None
        curated = isinstance(entry, dict)
        if not curated:
            entry = {"terms": [tag], "weight": 0.78}
        r = scan_tag(tag, entry, chapters, phases, total_chars, curated)
        if r["hits"] > 0:
            out.append(r)
    out.sort(key=lambda x: (-x["score"], -x["coverage"], -x["hits"], x["name"]))
    return out[:max(1, top_n)]


def _channel_rule(catalog: Dict[str, Any], channel: str) -> Dict[str, Any]:
    return ((catalog.get("channels") or {}).get(channel) or {}).get("rules") or {}


def _catalog_lists(catalog: Dict[str, Any], channel: str) -> Dict[str, Any]:
    ch = (catalog.get("channels") or {}).get(channel) or {}
    return {"read": ch.get("read") or {}, "content": ch.get("content") or {}}


def evaluate_channel_summary(
    channel: str, catalog: Dict[str, Any], lexicon: Dict[str, Any],
    chapters: Sequence[Dict[str, Any]], phases: Sequence[Dict[str, Any]], total_chars: int,
) -> Dict[str, Any]:
    lists = _catalog_lists(catalog, channel)
    read_main = lists.get("read", {}).get("主分类") or []
    mains = evaluate_category("read", "主分类", read_main, lexicon, chapters, phases, total_chars, top_n=8)
    sig_entry = ((lexicon.get("channel_signals") or {}).get(channel) or {"terms": []})
    sig = scan_tag(f"{channel}频道信号", sig_entry, chapters, phases, total_chars, curated=bool(sig_entry.get("terms")))
    best_main = mains[0]["score"] if mains else 0.0
    score = round(0.55 * best_main + 0.45 * sig["score"], 1)
    return {
        "channel": channel,
        "score": score,
        "best_main": mains[0] if mains else None,
        "main_candidates": mains[:5],
        "signal": sig,
    }


def _norm_tag(name: str) -> str:
    return re.sub(r"\s+", "", str(name or "")).lower()


def conflict_reason(name: str, chosen_flat: Iterable[str]) -> Optional[str]:
    n = _norm_tag(name)
    chosen = {_norm_tag(x) for x in chosen_flat}
    for a, b, reason in CONFLICT_PAIRS:
        na, nb = _norm_tag(a), _norm_tag(b)
        if n == na and nb in chosen:
            return reason
        if n == nb and na in chosen:
            return reason
    return None


def _candidate_map(results: Dict[str, Any]) -> Dict[Tuple[str, str], List[Dict[str, Any]]]:
    out: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    for section, category in CATEGORY_ORDER:
        out[(section, category)] = (((results.get(section) or {}).get(category)) or [])
    return out


def parse_tag_set(spec: str) -> Dict[str, List[str]]:
    out: Dict[str, List[str]] = {}
    for part in re.split(r"[;；]", spec or ""):
        part = part.strip()
        if not part or "=" not in part:
            continue
        k, v = part.split("=", 1)
        k = k.strip()
        if k not in SET_KEYS:
            continue
        out[k] = [x.strip() for x in re.split(r"[,，、]", v) if x.strip()]
    return out


def build_form_fit(
    catalog: Dict[str, Any], channel: str, results: Dict[str, Any], manual_set: str = "",
) -> Dict[str, Any]:
    lists = _catalog_lists(catalog, channel)
    rules = _channel_rule(catalog, channel)
    cmap = _candidate_map(results)
    slots: Dict[str, Dict[str, Any]] = {"read": {}, "content": {}}
    conflicts: List[Dict[str, Any]] = []
    warnings: List[str] = []
    chosen_flat: List[str] = []

    for section, category in CATEGORY_ORDER:
        limit = int((rules.get(section) or {}).get(category, 1) or 1)
        cands = cmap.get((section, category), [])
        picks: List[Dict[str, Any]] = []
        skipped: List[Dict[str, Any]] = []
        min_form = 22 if category == "主分类" else 30
        for c in cands:
            if c["score"] < min_form or c["confidence"] not in ("high", "mid"):
                skipped.append(c)
                continue
            reason = conflict_reason(c["name"], chosen_flat) if category not in ("主分类", "世界观") else None
            if reason:
                conflicts.append({"tag": c["name"], "category": f"{section}.{category}", "reason": reason, "action": "skip_in_form_fit"})
                skipped.append(c)
                continue
            picks.append(c)
            chosen_flat.append(c["name"])
            if len(picks) >= limit:
                break
        alt = [c for c in cands if c["name"] not in {p["name"] for p in picks}][:3]
        low_skipped = [c["name"] for c in skipped if c not in picks]
        note = ""
        if not picks:
            note = ("仅有低置信候选（" + "、".join(low_skipped[:3]) + "），未自动填入" if low_skipped else "证据不足，留空待人工确认")
        elif len(picks) < limit:
            note = "其余为低置信/冲突候选，未强行凑满" if low_skipped else "候选不足，未强行凑满"
        slots[section][category] = {
            "limit": limit,
            "chosen": [{"name": p["name"], "score": p["score"], "confidence": p["confidence"]} for p in picks],
            "alternates": [{"name": a["name"], "score": a["score"], "confidence": a["confidence"]} for a in alt],
            "source": "auto",
            "note": note,
        }
        if len(picks) < limit and category != "主分类":
            warnings.append(f"{section}.{category} 只填了 {len(picks)}/{limit} 个：未强行凑满（{note}）")
        if category == "主分类" and not picks:
            warnings.append("主分类证据不足：必须人工确认（签约后不可改）")
        if category == "主分类" and picks:
            slots[section][category]["alternates"] = [{"name": a["name"], "score": a["score"], "confidence": a["confidence"]} for a in cands if a["name"] != picks[0]["name"]][:4]

    # 人工覆盖
    manual = parse_tag_set(manual_set)
    if manual:
        overridden: set = set()
        # 先校验人工集合内部冲突与清单外标签
        valid_names = {
            (section, category): set(lists.get(section, {}).get(category) or [])
            for section, category in CATEGORY_ORDER
        }
        manual_conflicts: List[Dict[str, Any]] = []
        manual_flat: List[str] = []
        for key, vals in manual.items():
            section, category = SET_KEYS[key]
            limit = int((rules.get(section) or {}).get(category, 1) or 1)
            allowed = valid_names[(section, category)]
            cleaned: List[str] = []
            for v in vals:
                if v not in allowed:
                    warnings.append(f"人工覆盖 {key}：清单外标签「{v}」（频道 {channel} 无此项），已忽略")
                    continue
                if len(cleaned) >= limit:
                    warnings.append(f"人工覆盖 {key}：超过上限 {limit}，已忽略「{v}」")
                    continue
                if category not in ("主分类", "世界观"):
                    reason = conflict_reason(v, manual_flat)
                    if reason:
                        manual_conflicts.append({"tag": v, "category": f"{section}.{category}", "reason": reason, "action": "manual_override_conflict"})
                        warnings.append(f"人工覆盖冲突：{reason}（已忽略「{v}」）")
                        continue
                cleaned.append(v)
                manual_flat.append(v)
            overridden.add((section, category))
            slots[section][category] = {
                "limit": limit,
                "chosen": [{"name": n, "score": None, "confidence": "manual"} for n in cleaned],
                "alternates": slots[section][category].get("alternates", []),
                "source": "manual",
                "note": "人工覆盖 --set",
            }
        conflicts.extend(manual_conflicts)
        if overridden:
            warnings = [
                w for w in warnings
                if not any(w.startswith(f"{s}.{c} 只填了") for s, c in overridden)
            ]

    read_names = {c: [x["name"] for x in slots["read"][c]["chosen"]] for _, c in CATEGORY_ORDER if _ == "read"}
    content_names = {c: [x["name"] for x in slots["content"][c]["chosen"]] for _, c in CATEGORY_ORDER if _ == "content"}
    return {
        "channel": channel,
        "limits": rules,
        "slots": slots,
        "read_names": read_names,
        "content_names": content_names,
        "conflicts": conflicts,
        "warnings": warnings,
        "source": "manual" if manual else "auto",
    }


def build_stage_summary(
    results: Dict[str, Any], phases: Sequence[Dict[str, Any]],
) -> Dict[str, Any]:
    """每阶段各分类 top 标签 + 显著漂移标签。"""
    top_by_phase: List[Dict[str, Any]] = []
    for i, p in enumerate(phases):
        row: Dict[str, Any] = {"phase": p["index"], "label": p["label"], "start": p["start"], "end": p["end"], "top": {}}
        for section, category in CATEGORY_ORDER:
            cands = (((results.get(section) or {}).get(category)) or [])
            picked = []
            for c in cands:
                pc = c.get("phase_coverage") or []
                cov = pc[i] if i < len(pc) else 0
                if cov > 0:
                    picked.append({
                        "name": c["name"], "score": c["score"],
                        "phase_coverage": cov,
                        "phase_hits": (c.get("phase_hits") or [0] * len(phases))[i] if i < len(c.get("phase_hits") or []) else 0,
                    })
            picked.sort(key=lambda x: (-x["phase_coverage"], -x["phase_hits"], -x["score"], x["name"]))
            row["top"][f"{section}.{category}"] = picked[:3]
        top_by_phase.append(row)

    notable: List[Dict[str, Any]] = []
    seen = set()
    all_items = []
    for section, category in CATEGORY_ORDER:
        for c in (((results.get(section) or {}).get(category)) or []):
            if c["score"] >= 30 and c["confidence"] in ("high", "mid"):
                all_items.append((section, category, c))
    all_items.sort(key=lambda x: (-x[2]["score"], x[2]["name"]))
    for section, category, c in all_items:
        key = (section, category, c["name"])
        if key in seen:
            continue
        seen.add(key)
        if c.get("drift") in ("前期为主", "后期上升", "中段集中", "阶段波动"):
            pc = c.get("phase_coverage") or []
            if pc and (max(pc) - min(pc) >= 0.18):
                notable.append({
                    "section": section, "category": category, "name": c["name"],
                    "score": c["score"], "drift": c["drift"], "phase_coverage": pc,
                })
        if len(notable) >= 20:
            break
    return {"phases": list(phases), "top_by_phase": top_by_phase, "notable_shifts": notable}


def build_profile(
    source: str, book_map_path: Path, out_dir: Path, channel_arg: str = "auto",
    manual_set: str = "", top_n: int = 15,
) -> Dict[str, Any]:
    book_map = load_json(book_map_path)
    _files, chapters = bs.load_book([source])
    if not chapters:
        raise ValueError("没有读到可分析章节")
    total_chars = sum(len(ch.get("text") or "") for ch in chapters)
    phases = build_phases(book_map, chapters)
    catalog = load_catalog()
    lexicon = load_lexicon()

    # 频道评估：两个频道都先算主分类 + 频道信号
    summaries: Dict[str, Any] = {}
    for ch in ("男频", "女频"):
        summaries[ch] = evaluate_channel_summary(ch, catalog, lexicon, chapters, phases, total_chars)
    if channel_arg in ("男频", "女频"):
        channel = channel_arg
        channel_reason = "用户指定"
    else:
        a, b = "男频", "女频"
        if summaries[b]["score"] > summaries[a]["score"] + 5:
            channel = b
        else:
            channel = a
        diff = abs(summaries[a]["score"] - summaries[b]["score"])
        channel_reason = "自动判定（仅展示参考，不作强制频道结论）" if diff >= 8 else "自动判定（两频道接近，仅展示参考，不进入人工复核）"

    lists = _catalog_lists(catalog, channel)
    results: Dict[str, Any] = {"read": {}, "content": {}}
    for section, category in CATEGORY_ORDER:
        tags = lists.get(section, {}).get(category) or []
        results[section][category] = evaluate_category(section, category, tags, lexicon, chapters, phases, total_chars, top_n=top_n)

    form_fit = build_form_fit(catalog, channel, results, manual_set)
    stage_drift = build_stage_summary(results, phases)

    main_cands = results["read"].get("主分类", [])
    main_reco = main_cands[0] if main_cands else None
    warnings: List[str] = []
    for ch, s in summaries.items():
        best = s.get("best_main") or {}
        if best.get("gate_failed"):
            warnings.append(f"{ch} 最佳主分类候选「{best.get('name')}」触发语境条件降权：{'；'.join(best.get('gate_notes') or [])}")
    for section, category in CATEGORY_ORDER:
        for c in results[section].get(category, []):
            if c.get("gate_failed"):
                warnings.append(f"{section}.{category}「{c['name']}」语境条件未满足，已降权：{'；'.join(c.get('gate_notes') or [])}")
    # 阶段漂移显著提醒
    top_names = {c["name"] for c in main_cands[:3]}
    for c in main_cands[:5]:
        pc = c.get("phase_coverage") or []
        if pc and max(pc) - min(pc) >= 0.25:
            warnings.append(f"主分类候选「{c['name']}」阶段漂移明显（各阶段覆盖率 {pc}），请结合前后文人工确认")
    warnings.extend(form_fit.get("warnings") or [])
    warnings = list(dict.fromkeys(warnings))

    confidence = "high" if abs(summaries["男频"]["score"] - summaries["女频"]["score"]) >= 15 else "mid" if abs(summaries["男频"]["score"] - summaries["女频"]["score"]) >= 8 else "low"

    return {
        "schema_version": "1.0",
        "generated_at": sf.now_bj(),
        "book": {
            "label": book_map.get("label") or Path(source).stem,
            "source": source,
            "source_files": len(book_map.get("source", {}).get("files") or []) if isinstance(book_map.get("source"), dict) else None,
            "chapters": len(chapters),
            "chars": total_chars,
            "book_map": str(book_map_path),
        },
        "disclaimer": DISCLAIMER,
        "method": {
            "scope": "全量章节关键词/同义词扫描 + 语境条件 + 章节/阶段证据；自动线索，需人工复核",
            "score": "0–100：覆盖率(52%) + 命中饱和(28%) + 阶段覆盖(20%) 加权，再乘标签权重；语境条件不满足 ×0.3",
            "confidence": "high≥68且覆盖≥22%；mid≥40且覆盖≥10%；low≥25；其余为 noise（不展示）；自动表单只填 high/mid",
            "stage_phases": [p["label"] for p in phases],
            "lexicon": str(LEXICON_PATH),
            "note": "未收录自定义词库的标签按标签名字面匹配；词面命中只是线索，不是结论。",
        },
        "channel": {
            "recommended": channel,
            "confidence": confidence,
            "display_only": True,
            "review_required": False,
            "reason": channel_reason,
            "scores": {
                ch: {
                    "score": summaries[ch]["score"],
                    "best_main": summaries[ch].get("best_main"),
                    "main_candidates": summaries[ch].get("main_candidates"),
                    "signal": summaries[ch].get("signal"),
                } for ch in ("男频", "女频")
            },
        },
        "main_category": {
            "recommended": main_reco.get("name") if main_reco else None,
            "score": main_reco.get("score") if main_reco else None,
            "confidence": main_reco.get("confidence") if main_reco else None,
            "alternates": [
                {"name": c["name"], "score": c["score"], "confidence": c["confidence"]}
                for c in main_cands[1:5]
            ],
        },
        "categories": results,
        "stage_drift": stage_drift,
        "form_fit": form_fit,
        "warnings": warnings,
    }


def _md_escape(s: Any) -> str:
    return str(s if s is not None else "").replace("|", "/").replace("\n", " ")


def render_md(profile: Dict[str, Any]) -> str:
    b = profile["book"]
    ch = profile["channel"]
    lines: List[str] = [
        f"# 番茄标签画像（自动候选）· {b['label']}",
        "",
        f"- 生成时间：{profile['generated_at']}；章节：{b['chapters']}；总字符（含标点）：{b['chars']}",
        f"- 频道建议：**{ch['recommended']}**（{ch['confidence']}，{ch['reason']}）",
        f"- 主分类首选：**{profile['main_category'].get('recommended') or '待确认'}**"
        + (f"（{profile['main_category'].get('score')} 分，{profile['main_category'].get('confidence')}）" if profile['main_category'].get('recommended') else ""),
        f"- 口径：{profile['disclaimer']}",
        "",
        "## 一、频道判断",
        "",
        "| 频道 | 综合分 | 最佳主分类 | 主分类分 | 频道信号分 |",
        "|---|---:|---|---:|---:|",
    ]
    for name in ("男频", "女频"):
        s = ch["scores"][name]
        bm = s.get("best_main") or {}
        lines.append(f"| {name} | {s['score']} | {bm.get('name', '—')} | {bm.get('score', '—')} | {s['signal']['score']} |")
    lines += ["", "## 二、主分类候选", "", "| 排名 | 标签 | 分数 | 置信度 | 覆盖章节 | 阶段漂移 | 证据 |", "|---:|---|---:|---|---:|---|---|"]
    for i, c in enumerate(profile["categories"]["read"]["主分类"][:8], 1):
        ev = "；".join(f"第{e['chapter_no']}章「{_md_escape(e['snippet'])}」" for e in c.get("evidence", [])[:2])
        lines.append(f"| {i} | {c['name']} | {c['score']} | {c['confidence']} | {c['coverage']:.0%} | {c['drift']} | {ev or '—'} |")

    lines += ["", "## 三、阅读标签与内容标签候选", ""]
    for section, category in CATEGORY_ORDER:
        cands = profile["categories"].get(section, {}).get(category) or []
        label = CATEGORY_LABEL[(section, category)]
        rule = ((profile["form_fit"].get("limits") or {}).get(section) or {}).get(category, 1)
        lines += [f"### {label}（表单上限 {rule}）", ""]
        if not cands:
            lines += ["未命中任何候选；该分类留空待人工确认。", ""]
            continue
        lines += ["| 排名 | 标签 | 分数 | 置信度 | 命中/覆盖 | 阶段覆盖率 | 证据 |", "|---:|---|---:|---|---:|---|---|"]
        for i, c in enumerate(cands[:8], 1):
            pc = " / ".join(f"{x:.0%}" for x in (c.get("phase_coverage") or []))
            ev = "；".join(f"第{e['chapter_no']}章「{_md_escape(e['snippet'])}」" for e in c.get("evidence", [])[:1])
            lines.append(f"| {i} | {c['name']} | {c['score']} | {c['confidence']} | {c['hits']}/{c['coverage']:.0%} | {pc} | {ev or '—'} |")
        lines.append("")

    lines += ["## 四、阶段漂移（前/中/后变化）", ""]
    sd = profile["stage_drift"]
    if sd.get("notable_shifts"):
        lines += ["| 分类 | 标签 | 分数 | 漂移 | 各阶段覆盖率 |", "|---|---|---:|---|---|"]
        for x in sd["notable_shifts"][:15]:
            pc = " / ".join(f"{v:.0%}" for v in x["phase_coverage"])
            lines.append(f"| {CATEGORY_LABEL.get((x['section'], x['category']), x['category'])} | {x['name']} | {x['score']} | {x['drift']} | {pc} |")
        lines.append("")
    for ph in sd.get("top_by_phase", []):
        lines += [f"### {ph['label']}", ""]
        for key in ("read.主分类", "read.主题", "read.角色", "read.情节", "content.情节", "content.人设", "content.世界观"):
            tops = ph["top"].get(key) or []
            if tops:
                sec, cat = key.split(".", 1)
                names = "、".join(f"{t['name']}（{t['phase_coverage']:.0%}）" for t in tops[:3])
                lines.append(f"- {CATEGORY_LABEL.get((sec, cat), cat)}：{names}")
        lines.append("")

    ff = profile["form_fit"]
    lines += ["## 五、表单收敛（form-fit）", "", f"- 频道：{ff['channel']}；当前标签上限：阅读主分类 1、主题/角色/阅读情节各 ≤2；内容情节 ≤4、情感 ≤2、人设 ≤4、世界观 ≤1。", "", "| 分类 | 上限 | 自动填入 | 备选 |", "|---|---:|---|---|"]
    for section, category in CATEGORY_ORDER:
        slot = ff["slots"][section][category]
        chosen = "、".join(x["name"] for x in slot["chosen"]) or "（空，待人工确认）"
        alt = "、".join(x["name"] for x in slot.get("alternates", [])[:3]) or "—"
        lines.append(f"| {CATEGORY_LABEL[(section, category)]} | {slot['limit']} | {chosen} | {alt} |")
    if ff.get("conflicts"):
        lines += ["", "### 冲突与跳过", ""]
        for x in ff["conflicts"]:
            lines.append(f"- {x['tag']}（{x['category']}）：{x['reason']} → {x['action']}")
    if profile.get("warnings"):
        lines += ["", "### 提醒", ""]
        for w in profile["warnings"]:
            lines.append(f"- ⚠️ {w}")
    lines += [
        "", "## 六、怎么用",
        "",
        "1. 先读频道、主分类与阶段漂移；有冲突或低置信度的项，回原文抽查证据段。",
        "2. `tag-profile` 是多候选画像；真正开书填表用 `form-fit`（见 `tag-form-fit.md`），不要直接把所有候选都填进去。",
        "3. 人工确认后用 `--set` 覆盖，再重新生成表单收敛版；标签是结果校验，不是替代故事设计。",
        "",
    ]
    return "\n".join(lines)


def render_form_fit_md(profile: Dict[str, Any]) -> str:
    ff = profile["form_fit"]
    lines = [
        f"# 番茄开书标签表单收敛版 · {profile['book']['label']}",
        "",
        f"- 频道：**{ff['channel']}**（自动建议，签约后频道/阅读标签不可改，请人工确认）",
        f"- 口径：自动候选按平台上限收敛；主分类、世界观只选 1 个。证据见 `tag-profile.md`。",
        "",
        "| 槽位 | 上限 | 建议填写 | 备选 |",
        "|---|---:|---|---|",
    ]
    for section, category in CATEGORY_ORDER:
        slot = ff["slots"][section][category]
        chosen = "、".join(x["name"] for x in slot["chosen"]) or "（待人工确认）"
        alt = "、".join(x["name"] for x in slot.get("alternates", [])[:3]) or "—"
        lines.append(f"| {CATEGORY_LABEL[(section, category)]} | {slot['limit']} | {chosen} | {alt} |")
    flat = []
    for key, (section, category) in [("主分类", ("read", "主分类")), ("主题", ("read", "主题")), ("角色", ("read", "角色")), ("阅读情节", ("read", "情节")), ("内容情节", ("content", "情节")), ("情感", ("content", "情感")), ("人设", ("content", "人设")), ("世界观", ("content", "世界观"))]:
        names = "、".join(x["name"] for x in ff["slots"][section][category]["chosen"])
        flat.append(f"{key}={names}")
    lines += ["", "## 可回填参数", "", "```text", ";".join(flat), "```", ""]
    if ff.get("conflicts"):
        lines += ["## 已规避的冲突", ""]
        for x in ff["conflicts"]:
            lines.append(f"- {x['tag']}（{x['category']}）：{x['reason']} → {x['action']}")
        lines.append("")
    if profile.get("warnings"):
        lines += ["## 提醒", ""] + [f"- ⚠️ {w}" for w in profile["warnings"]] + [""]
    lines += ["- 自动候选不是平台审核结论；主分类、频道、低置信度项必须回原文确认。"]
    return "\n".join(lines)


def render_html(profile: Dict[str, Any]) -> str:
    def esc(x: Any) -> str:
        return html.escape(str(x if x is not None else ""))

    b = profile["book"]
    ch = profile["channel"]
    sd = profile["stage_drift"]
    ff = profile["form_fit"]

    def conf_badge(c: str) -> str:
        cls = {"high": "high", "mid": "mid", "low": "low"}.get(c, "noise")
        txt = {"high": "高", "mid": "中", "low": "低"}.get(c, c)
        return f'<span class="conf {cls}">{esc(txt)}</span>'

    def mini_bars(pc: Sequence[float]) -> str:
        bars = []
        for i, v in enumerate(pc):
            h = max(4, int(round(min(1.0, max(0.0, v)) * 24)))
            bars.append(f'<span class="bar" title="第{i + 1}段 {v:.0%}" style="height:{h}px"></span>')
        return '<span class="bars">' + "".join(bars) + "</span>"

    # main candidates cards
    main_cards = []
    for i, c in enumerate(profile["categories"]["read"]["主分类"][:6], 1):
        ev = "".join(
            f'<div class="ev">第{e["chapter_no"]}章「{esc(e["snippet"])}」</div>'
            for e in c.get("evidence", [])[:2]
        )
        main_cards.append(
            f'<div class="card"><div class="card-top"><span class="rank">#{i}</span><b>{esc(c["name"])}</b>{conf_badge(c["confidence"])}</div>'
            f'<div class="scoreline"><span class="score">{c["score"]}</span><span class="muted">/ 100</span></div>'
            f'<div class="bar-wide"><i style="width:{min(100, max(0, c["score"]))}%"></i></div>'
            f'<div class="muted small">覆盖 {c["coverage"]:.0%} · 命中 {c["hits"]} 次 · {esc(c["drift"])}</div>'
            f'<div class="phase">{mini_bars(c.get("phase_coverage") or [])}</div>{ev}</div>'
        )
    if not main_cards:
        main_cards.append('<div class="muted">暂无主分类候选</div>')

    # category tables
    cat_sections = []
    for section, category in CATEGORY_ORDER:
        cands = profile["categories"].get(section, {}).get(category) or []
        rule = ((ff.get("limits") or {}).get(section) or {}).get(category, 1)
        rows = []
        for i, c in enumerate(cands[:8], 1):
            ev = "；".join(f"第{e['chapter_no']}章「{esc(e['snippet'])}」" for e in c.get("evidence", [])[:1])
            pc = "".join(f'<span class="pc">{v:.0%}</span>' for v in c.get("phase_coverage") or [])
            rows.append(
                f'<tr data-conf="{esc(c["confidence"])}"><td class="num">{i}</td><td><b>{esc(c["name"])}</b>'
                + (" <span class=\"curated\">词库</span>" if c.get("curated") else "")
                + f'</td><td class="num">{c["score"]}</td><td>{conf_badge(c["confidence"])}</td>'
                f'<td class="num">{c["hits"]}<span class="muted"> / {c["coverage"]:.0%}</span></td>'
                f'<td>{mini_bars(c.get("phase_coverage") or [])}<span class="muted small">{esc(c["drift"])}</span></td>'
                f'<td class="evcell">{ev or "—"}</td></tr>'
            )
        if not rows:
            rows.append('<tr><td colspan="7" class="muted">未命中候选，留空待人工确认</td></tr>')
        cat_sections.append(
            f'<div class="panel cat-panel" id="cat-{section}-{category}"><h2>{esc(CATEGORY_LABEL[(section, category)])} <span class="limit">表单上限 {rule}</span></h2>'
            f'<div class="scroll"><table class="cat-table"><thead><tr><th>#</th><th>候选</th><th>分</th><th>置信</th><th>命中/覆盖</th><th>阶段</th><th>证据（≤30字）</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div></div>'
        )

    # stage drift
    shift_rows = "".join(
        f'<tr><td>{esc(CATEGORY_LABEL.get((x["section"], x["category"]), x["category"]))}</td><td><b>{esc(x["name"])}</b></td><td class="num">{x["score"]}</td>'
        f'<td>{esc(x["drift"])}</td><td>{mini_bars(x["phase_coverage"])}</td><td class="small">{" / ".join(f"{v:.0%}" for v in x["phase_coverage"])}</td></tr>'
        for x in (sd.get("notable_shifts") or [])[:12]
    ) or '<tr><td colspan="6" class="muted">没有显著漂移（或候选不足）</td></tr>'
    phase_cards = []
    for ph in sd.get("top_by_phase", []):
        items = []
        for key in ("read.主分类", "read.主题", "read.角色", "read.情节", "content.情节", "content.人设", "content.世界观"):
            tops = ph["top"].get(key) or []
            if tops:
                sec, cat = key.split(".", 1)
                names = "、".join(f'{esc(t["name"])} <span class="pct">{t["phase_coverage"]:.0%}</span>' for t in tops[:3])
                items.append(f'<div class="kv"><b>{esc(CATEGORY_LABEL.get((sec, cat), cat))}</b><span>{names}</span></div>')
        phase_cards.append(
            f'<div class="card"><div class="card-top"><b>{esc(ph["label"])}</b><span class="muted small">第{ph["start"]}–{ph["end"]}章</span></div>'
            + "".join(items) + "</div>"
        )

    # form fit table
    ff_rows = []
    for section, category in CATEGORY_ORDER:
        slot = ff["slots"][section][category]
        chosen = "、".join(x["name"] for x in slot["chosen"]) or '<span class="muted">待人工确认</span>'
        alt = "、".join(x["name"] for x in slot.get("alternates", [])[:3]) or "—"
        ff_rows.append(
            f'<tr><td>{esc(CATEGORY_LABEL[(section, category)])}</td><td class="num">{slot["limit"]}</td>'
            f'<td><b>{chosen}</b></td><td class="muted">{esc(alt)}</td></tr>'
        )
    warn_html = "".join(f"<li>⚠️ {esc(w)}</li>" for w in (profile.get("warnings") or [])) or "<li>无</li>"
    conflict_html = "".join(
        f"<li>{esc(x['tag'])}（{esc(x['category'])}）：{esc(x['reason'])} → {esc(x['action'])}</li>"
        for x in (ff.get("conflicts") or [])
    )
    conflict_block = f'<div class="panel"><h2>🚧 表单冲突/跳过</h2><ul>{conflict_html}</ul></div>' if conflict_html else ""
    channel_cards = []
    for name in ("男频", "女频"):
        s = ch["scores"][name]
        bm = s.get("best_main") or {}
        active = " active" if name == ch["recommended"] else ""
        badge = '<span class="tag">建议</span>' if active else ""
        channel_cards.append(
            f'<div class="card channel{active}"><div class="card-top"><b>{esc(name)}</b>{badge}</div>'
            f'<div class="scoreline"><span class="score">{s["score"]}</span></div>'
            f'<div class="muted small">最佳主分类：{esc(bm.get("name", "—"))}（{bm.get("score", "—")}） · 频道信号 {s["signal"]["score"]}</div></div>'
        )

    # HTML document; every section visible without scroll-triggered animations
    page = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>番茄标签画像 · {esc(b['label'])}</title>
<style>
:root{{--bg:#0f1117;--card:#181b24;--line:#2a2f3d;--fg:#e8ebf2;--muted:#9aa3b5;--accent:#7aa2ff;--high:#4cd4a0;--mid:#ffb454;--low:#9aa3b5;--warn:#ff8b6b}}
*{{box-sizing:border-box}}body{{margin:0;background:radial-gradient(1000px 500px at 85% -5%,#1d2640 0,transparent 60%),var(--bg);color:var(--fg);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;line-height:1.6}}
.wrap{{max-width:1240px;margin:0 auto;padding:26px 16px 56px}}h1{{font-size:clamp(22px,3vw,32px);margin:0 0 6px}}h2{{font-size:17px;margin:0 0 12px}}h3{{font-size:14px;margin:0 0 8px;color:var(--muted)}}
.sub{{color:var(--muted);font-size:13px;margin-bottom:12px}}
.metrics{{display:flex;flex-wrap:wrap;gap:10px;margin:12px 0}}.metric{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:10px 14px;min-width:130px;flex:1 1 130px}}
.metric b{{display:block;font-size:20px;color:var(--accent)}}.metric span{{color:var(--muted);font-size:12px}}
.note{{color:#cfd5e3;font-size:12.5px;background:rgba(122,162,255,.08);border-left:3px solid var(--accent);padding:10px 12px;border-radius:8px;margin:10px 0}}
.panel{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px;margin:14px 0}}
.two{{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:12px}}
.card{{background:#141821;border:1px solid var(--line);border-radius:12px;padding:12px}}.card.active,.channel.active{{border-color:var(--accent);box-shadow:0 0 0 1px rgba(122,162,255,.3) inset}}
.card-top{{display:flex;align-items:center;gap:8px;justify-content:space-between}}.rank{{color:var(--muted);font-size:12px}}
.scoreline{{margin:6px 0 2px}}.score{{font-size:22px;font-weight:700;color:var(--accent)}}.muted{{color:var(--muted)}}.small{{font-size:12px}}
.bar-wide{{height:6px;background:#232838;border-radius:999px;overflow:hidden;margin:5px 0 7px}}.bar-wide i{{display:block;height:100%;background:linear-gradient(90deg,var(--accent),#b58cff)}}
.bars{{display:inline-flex;align-items:flex-end;gap:2px;height:26px;vertical-align:middle}}.bar{{display:inline-block;width:5px;background:var(--accent);border-radius:2px 2px 0 0;opacity:.9}}
.phase{{margin:6px 0}}.ev{{font-size:12px;color:#b8c0d4;margin-top:4px;border-left:2px solid #2f3850;padding-left:6px}}
.scroll{{overflow-x:auto}}table{{width:100%;border-collapse:collapse;font-size:13px}}th,td{{padding:8px 8px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}}th{{color:var(--muted);font-weight:600;white-space:nowrap}}td.num{{font-variant-numeric:tabular-nums;text-align:right;white-space:nowrap}}
.evcell{{min-width:220px;color:#b8c0d4;font-size:12px}}.pc{{margin-right:5px}}
.conf,.tag,.limit,.curated{{display:inline-block;padding:1px 7px;border-radius:999px;font-size:11px;font-weight:600}}
.conf.high{{background:rgba(76,212,160,.16);color:var(--high)}}.conf.mid{{background:rgba(255,180,84,.16);color:var(--mid)}}.conf.low{{background:rgba(154,163,181,.18);color:var(--low)}}.conf.noise{{background:#202433;color:var(--muted)}}
.tag{{background:rgba(122,162,255,.18);color:#cfe0ff}}.limit{{background:#202433;color:var(--muted);font-weight:400;margin-left:4px}}.curated{{background:rgba(181,140,255,.14);color:#c9b6ff;font-weight:400}}
.kv{{display:flex;gap:8px;font-size:12.5px;margin:4px 0}}.kv b{{color:var(--muted);flex:0 0 110px;font-weight:500}}.kv span{{color:#d8deea}}.pct{{color:var(--accent);font-size:11px;margin-left:2px}}
.filters{{display:flex;gap:8px;flex-wrap:wrap;margin:6px 0 10px}}.filters button{{background:#202433;color:var(--fg);border:1px solid var(--line);border-radius:999px;padding:4px 11px;font-size:12px;cursor:pointer}}.filters button.active{{background:rgba(122,162,255,.2);border-color:var(--accent);color:#cfe0ff}}
ul{{margin:6px 0;padding-left:20px}}li{{margin:3px 0;font-size:13px;color:#cfd5e3}}.foot{{color:var(--muted);font-size:12px;margin-top:22px;text-align:center}}
@media (max-width:760px){{th,td{{padding:7px 6px;font-size:12px}}.evcell{{min-width:170px}}}}
</style></head><body><div class="wrap">
<h1>🏷️ 番茄标签画像 <span class="muted" style="font-size:14px;font-weight:400">自动候选 · 待人工复核</span></h1>
<div class="sub"><a href="../index.html" style="color:#7c4a2d">🏠 项目总览</a> · <a href="../world/world-map.html" style="color:#7c4a2d">🗺️ 世界地图</a> · <a href="../martial/martial-map.html" style="color:#7c4a2d">🥋 武学体系</a></div>
<div class="sub">{esc(b['label'])} · 生成时间 {esc(profile['generated_at'])} · {b['chapters']} 章 / {b['chars']} 字符（含标点）</div>
<div class="note">{esc(profile['disclaimer'])}</div>
<div class="metrics">
<div class="metric"><b>{esc(ch['recommended'])}</b><span>频道建议（{esc(ch['confidence'])}）</span></div>
<div class="metric"><b>{esc(profile['main_category'].get('recommended') or '待确认')}</b><span>主分类首选（{profile['main_category'].get('score', '—')} 分）</span></div>
<div class="metric"><b>{len(profile['categories']['read']['主分类'])}</b><span>主分类候选</span></div>
<div class="metric"><b>{len(ff.get('conflicts') or [])}</b><span>表单冲突/跳过</span></div>
<div class="metric"><b>{len(profile.get('warnings') or [])}</b><span>提醒</span></div>
</div>
<div class="panel"><h2>📡 频道判断</h2><div class="cards">{''.join(channel_cards)}</div><div class="muted small" style="margin-top:8px">{esc(ch['reason'])}；频道信号词只作辅助，最终以文本与平台要求人工确认。</div></div>
<div class="panel"><h2>🎯 主分类候选</h2><div class="cards">{''.join(main_cards)}</div></div>
<div class="panel"><h2>🧭 阶段漂移（前/中/后）</h2>
<h3>显著漂移</h3><div class="scroll"><table><thead><tr><th>分类</th><th>标签</th><th>分</th><th>漂移</th><th>阶段</th><th>各阶段覆盖率</th></tr></thead><tbody>{shift_rows}</tbody></table></div>
<h3 style="margin-top:14px">各阶段 Top 标签</h3><div class="cards">{''.join(phase_cards) or '<div class="muted">暂无阶段数据</div>'}</div></div>
<div class="filters"><button class="active" data-f="all">全部候选</button><button data-f="high">只看高置信</button><button data-f="midhigh">中高置信</button></div>
{''.join(cat_sections)}
<div class="panel"><h2>🧾 表单收敛（按番茄上限）</h2>
<div class="scroll"><table><thead><tr><th>槽位</th><th>上限</th><th>建议填写</th><th>备选</th></tr></thead><tbody>{''.join(ff_rows)}</tbody></table></div>
<div class="muted small" style="margin-top:8px">主分类、世界观只选 1 个；自动结果不是签约依据，表单以番茄作者后台为准。</div></div>
{conflict_block}
<div class="panel"><h2>⚠️ 提醒与边界</h2><ul>{warn_html}</ul></div>
<div class="panel"><h2>🔬 方法说明</h2><div class="kv"><b>评分口径</b><span>{esc(profile['method']['score'])}</span></div><div class="kv"><b>置信度</b><span>{esc(profile['method']['confidence'])}</span></div><div class="kv"><b>阶段划分</b><span>{esc('；'.join(profile['method']['stage_phases']))}</span></div><div class="kv"><b>边界</b><span>{esc(profile['method']['note'])}</span></div></div>
<div class="foot">novel-style-forge · tag_profile · 数据在 tag-profile.json / tag-form-fit.md</div>
</div>
<script>
document.querySelectorAll('.filters button').forEach(btn=>{{btn.addEventListener('click',()=>{{
document.querySelectorAll('.filters button').forEach(b=>b.classList.remove('active'));btn.classList.add('active');
const f=btn.dataset.f;
document.querySelectorAll('.cat-table tbody tr').forEach(tr=>{{const c=tr.dataset.conf||'';tr.style.display=(f==='all'||(f==='high'&&c==='high')||(f==='midhigh'&&(c==='high'||c==='mid')))?'':'none';}});
}});}});
</script></body></html>"""
    return page


def write_outputs(profile: Dict[str, Any], out_root: Path) -> Path:
    out = out_root / "tags"
    out.mkdir(parents=True, exist_ok=True)
    (out / "tag-profile.json").write_text(json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "tag-profile.md").write_text(render_md(profile), encoding="utf-8")
    (out / "tag-profile.html").write_text(render_html(profile), encoding="utf-8")
    (out / "tag-form-fit.md").write_text(render_form_fit_md(profile), encoding="utf-8")
    return out


def cmd_scan(args: argparse.Namespace) -> int:
    src_p = Path(args.source).expanduser().resolve()
    bm_p = Path(args.book_map).expanduser().resolve()
    if not src_p.exists():
        safe_console(f"错误：找不到对标源：{src_p}")
        return 1
    if not bm_p.exists():
        safe_console(f"错误：找不到 book-map.json：{bm_p}")
        return 1
    out_root = Path(args.out).expanduser().resolve()
    safe_console(f"[INFO] 番茄标签画像扫描：{src_p}")
    profile = build_profile(str(src_p), bm_p, out_root, args.channel, args.set or "", max(5, args.top))
    out = write_outputs(profile, out_root)
    ch = profile["channel"]
    main = profile["main_category"]
    safe_console(f"[OK] 标签画像完成：{out}")
    safe_console(f"频道建议：{ch['recommended']}（{ch['confidence']}）| 主分类首选：{main.get('recommended') or '待确认'}"
                 + (f"（{main.get('score')} 分）" if main.get("recommended") else ""))
    safe_console("主分类候选：" + "、".join(f"{c['name']}({c['score']})" for c in profile["categories"]["read"]["主分类"][:5]))
    for section, category in CATEGORY_ORDER:
        if (section, category) == ("read", "主分类"):
            continue
        top = profile["categories"][section][category][:3]
        safe_console(f"  {CATEGORY_LABEL[(section, category)]}：" + ("、".join(f"{c['name']}({c['score']})" for c in top) or "—"))
    if profile["warnings"]:
        safe_console(f"提醒 {len(profile['warnings'])} 条；详见 tag-profile.md")
    return 0


def add_tags_subparser(tags_parser: argparse.ArgumentParser) -> None:
    ts = tags_parser.add_subparsers(dest="tag_command", required=True)
    ps = ts.add_parser("scan", help="扫描生成番茄标签画像与表单收敛版")
    ps.add_argument("source", help="对标文件或目录")
    ps.add_argument("--book-map", required=True, help="book_scan.py 生成的 book-map.json")
    ps.add_argument("--out", required=True, help="deep-dive 输出目录")
    ps.add_argument("--channel", default="auto", choices=["auto", "男频", "女频"], help="频道（默认 auto）")
    ps.add_argument("--top", type=int, default=15, help="每分类保留候选数（默认 15）")
    ps.add_argument("--set", default="", help='人工覆盖表单收敛：主分类=...;主题=A,B;角色=...;阅读情节=...;内容情节=...;情感=...;人设=...;世界观=...')
    ps.set_defaults(tag_func=cmd_scan)


def dispatch_tags(args: argparse.Namespace) -> int:
    fn = getattr(args, "tag_func", None)
    if fn is None:
        safe_console("错误：请使用 tags 的子命令 scan")
        return 1
    return int(fn(args) or 0)