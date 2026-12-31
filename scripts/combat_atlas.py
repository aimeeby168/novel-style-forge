#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""combat_atlas.py — 打斗场景描写拆解（Combat Atlas，Skill v3.22.0）

设计原则：
  - 拆的是“打斗场景描写”，不是武学设定/功法秘籍（martial_atlas / manual_forge 负责）；
  - 通用词表零专名，单书新词/新套路只写本地 combat/combat-local.json；
  - 跨 ≥3 本书复现的高置信词只生成晋升提议，人工 --confirm 才写入 assets/combat-learned.json；
  - 人工卡放 <deep-dive>/combat/cards/*.json，可覆盖类型/参战人/结果，或强制新增/排除场景；
  - 反馈通过 evolve.py record --module combat 写入 _forge/feedback.jsonl，本模块只读取并统计。

用法：
  python -X utf8 scripts/deep_dive.py combat scan <源txt或目录> --out <deep-dive>
  python -X utf8 scripts/deep_dive.py combat query <deep-dive> --chapter 12 --type ambush --flag no_space --q 剑 --json
  python -X utf8 scripts/deep_dive.py combat promote <deep-dive> --kind local_action --term 撞飞 --confirm
"""
from __future__ import annotations

import argparse
import copy
import html
import json
import math
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import config_loader as cfg

VERSION = "1.0"
MODULE = "combat"
SCHEMA = "novel-style-forge/combat-map@1"

BEAT_LABELS = {
    "standoff": "对峙",
    "probe": "试探",
    "exchange": "交手",
    "escalation": "升级",
    "turning": "转折",
    "climax": "高潮",
    "aftermath": "余波/收束",
}
BEAT_ORDER = ["standoff", "probe", "exchange", "escalation", "turning", "climax", "aftermath"]


# ----------------------------------------------------------------------------
# 基础工具
# ----------------------------------------------------------------------------
def _load_json(path: Path, default: Any = None) -> Any:
    try:
        return cfg.load_json(path, default)
    except Exception:
        return default


def _write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def _trim(text: str, n: int = 44) -> str:
    s = re.sub(r"\s+", " ", (text or "").strip())
    return s if len(s) <= n else s[: n - 1] + "…"


def _round(x: Any, n: int = 2) -> float:
    try:
        v = float(x)
        if math.isnan(v) or math.isinf(v):
            return 0.0
        return round(v, n)
    except Exception:
        return 0.0


def _quantiles(vals: List[float]) -> Dict[str, float]:
    vals = sorted(float(v) for v in vals if isinstance(v, (int, float)))
    if not vals:
        return {"n": 0, "min": 0.0, "p25": 0.0, "p50": 0.0, "p75": 0.0, "max": 0.0, "mean": 0.0}
    def q(p: float) -> float:
        idx = min(len(vals) - 1, max(0, int(round((len(vals) - 1) * p))))
        return _round(vals[idx], 2)
    return {
        "n": len(vals),
        "min": _round(vals[0], 2),
        "p25": q(0.25),
        "p50": q(0.50),
        "p75": q(0.75),
        "max": _round(vals[-1], 2),
        "mean": _round(sum(vals) / len(vals), 2),
    }


def _split_sentences(text: str) -> List[str]:
    """引号感知分句：不在对白引号内部按 ！？。； 断开，避免把收尾引号切成独立句。"""
    text = (text or "").replace("\r", "")
    out: List[str] = []
    buf: List[str] = []
    depth = 0
    opens = "“「『"
    closes = "”」』"
    for ch in text:
        buf.append(ch)
        if ch in opens:
            depth += 1
        elif ch in closes and depth > 0:
            depth -= 1
        elif depth == 0 and ch == "\n":
            s = re.sub(r"\s+", " ", "".join(buf)).strip()
            if s:
                out.append(s)
            buf = []
        elif depth == 0 and ch in "。！？!?；;":
            s = re.sub(r"\s+", " ", "".join(buf)).strip()
            if s:
                out.append(s)
            buf = []
    tail = re.sub(r"\s+", " ", "".join(buf)).strip()
    if tail:
        out.append(tail)
    return out or ([re.sub(r"\s+", " ", text).strip()] if text.strip() else [])


def _split_paragraphs(text: str) -> List[str]:
    out: List[str] = []
    for ln in (text or "").splitlines():
        s = re.sub(r"[ \t\u3000]+", " ", ln).strip()
        if not s:
            continue
        # 极长无换行文本按句子切成 300-500 字段落，避免单段过大
        if len(s) > 700:
            buf = ""
            for sent in _split_sentences(s):
                if buf and len(buf) + len(sent) > 400:
                    out.append(buf)
                    buf = sent
                else:
                    buf += sent
            if buf:
                out.append(buf)
        else:
            out.append(s)
    return out


def _rx(cues: Iterable[str]) -> Optional[re.Pattern]:
    arr = sorted({str(c) for c in cues if str(c)}, key=len, reverse=True)
    if not arr:
        return None
    return re.compile("|".join(re.escape(x) for x in arr))


def _matches(rx: Optional[re.Pattern], text: str) -> List[str]:
    if rx is None or not text:
        return []
    return [m.group(0) for m in rx.finditer(text)]


def _count(rx: Optional[re.Pattern], text: str) -> int:
    if rx is None or not text:
        return 0
    return sum(1 for _ in rx.finditer(text))


def _per100(count: int, chars: int) -> float:
    return _round(count * 100.0 / max(1, chars), 2)


# ----------------------------------------------------------------------------
# 词表加载：L0 通用 + assets/combat-learned.json + 单书 combat-local.json
# ----------------------------------------------------------------------------
def _load_taxonomy(deep_dir: Optional[Path] = None) -> Dict[str, Any]:
    base = _load_json(cfg.ASSETS / "combat-taxonomy.json", {})
    if not isinstance(base, dict) or not base:
        raise FileNotFoundError(f"缺少通用打斗词表：{cfg.ASSETS / 'combat-taxonomy.json'}")
    tax = copy.deepcopy(base)
    tax["_extra_actions"] = []
    tax["_extra_sounds"] = []
    tax["_extra_scene_types"] = []
    tax["_learned_terms"] = []
    tax["_local_terms"] = []
    tax["_local_scene_types"] = []

    learned = _load_json(cfg.ASSETS / "combat-learned.json", {})
    entries = learned.get("entries", []) if isinstance(learned, dict) else []
    for e in entries if isinstance(entries, list) else []:
        if not isinstance(e, dict):
            continue
        kind, term = str(e.get("kind") or ""), str(e.get("term") or "").strip()
        if not term:
            continue
        tax["_learned_terms"].append({"kind": kind, "term": term})
        if kind == "local_action":
            tax["_extra_actions"].append(term)
        elif kind == "onomatopoeia":
            tax["_extra_sounds"].append(term)

    if deep_dir:
        local_path = Path(deep_dir) / "combat" / "combat-local.json"
        local = _load_json(local_path, {})
        if isinstance(local, dict):
            for t in local.get("local_actions", []) or []:
                t = str(t).strip()
                if t:
                    tax["_extra_actions"].append(t)
                    tax["_local_terms"].append({"kind": "local_action", "term": t})
            for t in local.get("onomatopoeia", []) or []:
                t = str(t).strip()
                if t:
                    tax["_extra_sounds"].append(t)
                    tax["_local_terms"].append({"kind": "onomatopoeia", "term": t})
            for st in local.get("scene_types", []) or []:
                if isinstance(st, dict) and st.get("id") and st.get("cues"):
                    tax["_extra_scene_types"].append(st)
                    tax["_local_scene_types"].append(st)

    # 去重
    for k in ("_extra_actions", "_extra_sounds"):
        tax[k] = sorted({x for x in tax[k] if x})
    if tax["_extra_actions"]:
        tax.setdefault("action_cues", {}).setdefault("local", [])
        existing = {c for arr in tax.get("action_cues", {}).values() for c in arr}
        tax["action_cues"]["local"] = [x for x in tax["_extra_actions"] if x not in existing]
    if tax["_extra_sounds"]:
        existing_s = set(tax.get("onomatopoeia", []))
        tax["onomatopoeia"] = list(tax.get("onomatopoeia", [])) + [x for x in tax["_extra_sounds"] if x not in existing_s]
    existing_ids = {str(st.get("id")) for st in tax.get("scene_types", []) if isinstance(st, dict)}
    for st in tax["_extra_scene_types"]:
        if str(st.get("id")) not in existing_ids:
            tax.setdefault("scene_types", []).append(st)
            existing_ids.add(str(st.get("id")))
    return tax


class CueBook:
    """预编译正则，避免扫描时重复编译。"""

    def __init__(self, tax: Dict[str, Any]):
        self.tax = tax
        self.action_by_cat: Dict[str, re.Pattern] = {}
        self.action_cat_cues: Dict[str, set] = {}
        all_action: List[str] = []
        for cat, cues in (tax.get("action_cues") or {}).items():
            arr = [str(c) for c in (cues or []) if str(c)]
            if not arr:
                continue
            self.action_by_cat[cat] = _rx(arr)  # type: ignore[assignment]
            self.action_cat_cues[cat] = set(arr)
            all_action.extend(arr)
        self.action_all = _rx(all_action)
        self.action_all_cues = set(all_action)
        self.nonfight = tax.get("non_fight_compounds") or {}
        self.impact = _rx(tax.get("impact_cues") or [])
        self.weapon = _rx(tax.get("weapon_cues") or [])
        self.space = _rx(tax.get("space_cues") or [])
        self.body = _rx(tax.get("body_cues") or [])
        self.speed = _rx(tax.get("speed_cues") or [])
        self.ono = _rx(tax.get("onomatopoeia") or [])
        self.metaphor = _rx(tax.get("metaphor_cues") or [])
        self.psych = _rx(tax.get("psych_cues") or [])
        self.cost = _rx(tax.get("cost_cues") or [])
        self.noncombat = _rx(tax.get("non_fight_context") or [])
        self.combatctx = _rx(tax.get("combat_context_cues") or [])
        self.nonaction = _rx(tax.get("non_action_cues") or [])
        self.microstrong = _rx(tax.get("micro_strong_cues") or [])
        self.outcome: Dict[str, re.Pattern] = {}
        for k, cues in (tax.get("outcome_cues") or {}).items():
            rx = _rx(cues or [])
            if rx:
                self.outcome[k] = rx
        self.beats: Dict[str, re.Pattern] = {}
        for k, cues in (tax.get("beat_cues") or {}).items():
            rx = _rx(cues or [])
            if rx:
                self.beats[k] = rx
        self.scene_types: List[Dict[str, Any]] = []
        for st in tax.get("scene_types") or []:
            if not isinstance(st, dict) or not st.get("id"):
                continue
            self.scene_types.append({
                "id": str(st.get("id")),
                "name": str(st.get("name") or st.get("id")),
                "cues": [str(c) for c in (st.get("cues") or []) if str(c)],
                "rx": _rx(st.get("cues") or []),
            })
        # 用于跳过"完全不含打斗相关词"的段落
        master_cues = []
        for rx in [self.action_all, self.impact, self.weapon, self.space, self.body, self.speed, self.ono]:
            if rx is not None:
                master_cues.extend(rx.pattern.split("|"))
        self.master = re.compile("|".join(sorted(set(master_cues), key=len, reverse=True))) if master_cues else None

    def is_excluded(self, text: str, start: int, end: int, cue: str) -> bool:
        comps = self.nonfight.get(cue)
        if not comps:
            return False
        for comp in comps:
            comp = str(comp)
            rel = comp.find(cue)
            if rel < 0:
                continue
            s0 = start - rel
            if s0 >= 0 and text.startswith(comp, s0):
                return True
        return False

    def action_hits(self, text: str, by_cat: bool = False) -> List[Tuple[int, str, str]]:
        """返回 (位置, 类别, 命中词)，过滤非打斗复合词。"""
        hits: List[Tuple[int, str, str]] = []
        if not text:
            return hits
        if by_cat:
            for cat, rx in self.action_by_cat.items():
                for m in rx.finditer(text):
                    cue = m.group(0)
                    if not self.is_excluded(text, m.start(), m.end(), cue):
                        hits.append((m.start(), cat, cue))
        else:
            if self.action_all is not None:
                for m in self.action_all.finditer(text):
                    cue = m.group(0)
                    if self.is_excluded(text, m.start(), m.end(), cue):
                        continue
                    cat = next((c for c in self.action_by_cat if cue in self.action_cat_cues.get(c, set())), "action")
                    hits.append((m.start(), cat, cue))
        hits.sort(key=lambda x: x[0])
        return hits


# ----------------------------------------------------------------------------
# 实体名称加载（用于参战人 / 地点 / 招式）
# ----------------------------------------------------------------------------
def _collect_named_objects(obj: Any, keys: Iterable[str], out: Dict[str, set], depth: int = 0) -> None:
    if depth > 5 or obj is None:
        return
    if isinstance(obj, list):
        for x in obj:
            _collect_named_objects(x, keys, out, depth + 1)
        return
    if not isinstance(obj, dict):
        return
    for k, v in obj.items():
        if k in keys and isinstance(v, list):
            for x in v:
                if isinstance(x, dict):
                    nm = str(x.get("name") or x.get("title") or "").strip()
                    if len(nm) >= 2:
                        out.setdefault(nm, set()).update(
                            str(a).strip() for a in (x.get("aliases") or []) if isinstance(a, (str, int)) and len(str(a).strip()) >= 2
                        )
                elif isinstance(x, str) and len(x.strip()) >= 2:
                    out.setdefault(x.strip(), set())
        elif k in ("data", "characters", "places", "arts", "manuals", "moves") and isinstance(v, (dict, list)):
            _collect_named_objects(v, keys, out, depth + 1)
        elif isinstance(v, dict) and k in ("manifest", "data"):
            _collect_named_objects(v, keys, out, depth + 1)


def _load_entities(deep_dir: Path) -> Dict[str, Any]:
    chars: Dict[str, set] = {}
    cjson = _load_json(deep_dir / "characters" / "characters.json", {})
    _collect_named_objects(cjson, ("characters",), chars)
    # 过滤过短/泛称
    stop = {"村民", "众人", "有人", "那人", "此人", "别人", "自己", "对方", "大家", "老者", "男子", "女子"}
    chars = {k: v for k, v in chars.items() if len(k) >= 2 and k not in stop}

    places: Dict[str, set] = {}
    wjson = _load_json(deep_dir / "world" / "world-map.json", {})
    _collect_named_objects(wjson, ("places",), places)
    places = {k: v for k, v in places.items() if len(k) >= 2 and k not in {"这里", "那里", "附近", "远处"}}

    techs: Dict[str, str] = {}
    mjson = _load_json(deep_dir / "martial" / "martial-map.json", {})
    for key, src in (("arts", "martial"), ("manuals", "martial")):
        for x in (mjson.get(key) or []) if isinstance(mjson, dict) else []:
            if isinstance(x, dict):
                nm = str(x.get("name") or x.get("title") or "").strip()
                if len(nm) >= 2:
                    techs.setdefault(nm, src)
    manjson = _load_json(deep_dir / "martial-manual" / "manual-map.json", {})
    data = manjson.get("data", {}) if isinstance(manjson, dict) else {}
    for x in (data.get("manuals") or []) if isinstance(data, dict) else []:
        if isinstance(x, dict):
            nm = str(x.get("title") or x.get("name") or "").strip()
            if len(nm) >= 2:
                techs.setdefault(nm, "manual")
            for mv in x.get("moves") or []:
                if isinstance(mv, dict):
                    mn = str(mv.get("name") or mv.get("title") or "").strip()
                    if len(mn) >= 2:
                        techs.setdefault(mn, "move")
                elif isinstance(mv, str) and len(mv.strip()) >= 2:
                    techs.setdefault(mv.strip(), "move")
    return {"characters": chars, "places": places, "techniques": techs}


def _find_names(text: str, names: Dict[str, set], max_n: int = 8) -> List[Tuple[str, int]]:
    cnt: Dict[str, int] = {}
    for name, aliases in names.items():
        c = text.count(name)
        for a in aliases:
            if a and a != name:
                c += text.count(a)
        if c > 0:
            cnt[name] = c
    rows = sorted(cnt.items(), key=lambda x: (-x[1], -len(x[0]), x[0]))
    return rows[:max_n]


def _first_name(text: str, names: Dict[str, set]) -> str:
    rows = _find_names(text, names, max_n=1)
    return rows[0][0] if rows else ""


# ----------------------------------------------------------------------------
# 段落打分与场景切分
# ----------------------------------------------------------------------------
def _para_signal(text: str, cb: CueBook, min_score: float) -> Dict[str, Any]:
    out = {"candidate": False, "score": 0.0, "action": 0, "impact": 0, "weapon": 0, "space": 0,
           "body": 0, "speed": 0, "ono": 0, "micro_strong": 0}
    if not text or cb.master is None or not cb.master.search(text):
        return out
    acts = cb.action_hits(text, by_cat=False)
    action = len(acts)
    impact = _count(cb.impact, text)
    weapon = _count(cb.weapon, text)
    space = _count(cb.space, text)
    body = _count(cb.body, text)
    speed = _count(cb.speed, text)
    ono = _count(cb.ono, text)
    micro_strong = _count(cb.microstrong, text)
    if action <= 0:
        out.update({"impact": impact, "weapon": weapon, "space": space, "body": body,
                    "speed": speed, "ono": ono, "micro_strong": micro_strong})
        return out
    # 专业/医疗语境与真实冲突的区分：出现治疗/针刺术语且无冲突线索时排除；
    # 否定/悔恨/假设等非实际动作语境（如“恨不得给自己一巴掌”）同样排除。
    combat_ctx = bool(cb.combatctx is not None and cb.combatctx.search(text))
    treatment_ctx = bool(cb.noncombat is not None and cb.noncombat.search(text))
    nonaction_ctx = bool(cb.nonaction is not None and cb.nonaction.search(text))
    if (treatment_ctx or nonaction_ctx) and not combat_ctx:
        out.update({"impact": impact, "weapon": weapon, "space": space, "body": body,
                    "speed": speed, "ono": ono, "micro_strong": micro_strong})
        return out
    score = action * 1.0 + impact * 1.5 + body * 0.8 + weapon * 0.55 + space * 0.35 + speed * 0.5 + ono * 0.6
    # 动作必须带对象/受击/位移/结果；仅堆兵器/功法词的设定段不能单独成场景
    has_target = (impact > 0 or body > 0 or (action >= 2 and speed > 0))
    if has_target:
        score += 1.0 if (impact > 0 or body > 0) else 0.5
    else:
        score -= 1.5
    cand = bool(has_target and score >= min_score)
    out.update({
        "candidate": cand,
        "score": _round(score, 2),
        "action": action, "impact": impact, "weapon": weapon, "space": space,
        "body": body, "speed": speed, "ono": ono, "micro_strong": micro_strong,
    })
    return out


def _is_bridge_para(text: str) -> bool:
    if not text:
        return False
    if any(q in text for q in '“”"「」『』'):
        return True
    return bool(re.search(r"(分开|退开|停下|站定|喝道|冷笑|闷哼|吐血|倒地|跪下|逃走)", text))


def _has_context_cue(text: str, cb: CueBook) -> bool:
    if not text:
        return False
    for rx in [cb.impact, cb.ono, cb.beats.get("standoff"), cb.beats.get("aftermath")]:
        if rx is not None and rx.search(text):
            return True
    for k in ("kill", "win", "lose", "draw"):
        rx = cb.outcome.get(k)
        if rx is not None and rx.search(text):
            return True
    return False


def _build_scene_blocks(paras: List[str], sigs: List[Dict[str, Any]], cb: CueBook, trig: Dict[str, Any]) -> List[Tuple[int, int, Dict[str, Any]]]:
    cands = [i for i, s in enumerate(sigs) if s.get("candidate")]
    if not cands:
        return []
    max_bridge = int(trig.get("max_bridge_paragraph_chars") or 120)
    runs: List[Tuple[int, int]] = []
    start = prev = cands[0]
    for i in cands[1:]:
        gap = i - prev - 1
        bridge_text = paras[prev + 1] if gap == 1 else ""
        bridge = (gap == 1 and len(bridge_text) <= max_bridge
                  and (_is_bridge_para(bridge_text)
                       or bool(cb.action_all is not None and cb.action_all.search(bridge_text))))
        if gap <= 0 or bridge:
            prev = i
        else:
            runs.append((start, prev))
            start = prev = i
    runs.append((start, prev))

    out: List[Tuple[int, int, Dict[str, Any]]] = []
    n = len(paras)
    for s, e in runs:
        # 向前/向后各吸收 1 段短承接（对峙/余波），不吞并下一场
        if s > 0 and not sigs[s - 1].get("candidate"):
            p = paras[s - 1]
            if len(p) <= 180 and _has_context_cue(p, cb) and not _looks_like_new_scene(p, cb):
                s -= 1
        if e + 1 < n and not sigs[e + 1].get("candidate"):
            p = paras[e + 1]
            if len(p) <= 180 and _has_context_cue(p, cb):
                e += 1
        cand_count = sum(1 for i in range(s, e + 1) if sigs[i].get("candidate"))
        total_score = sum(float(sigs[i].get("score") or 0) for i in range(s, e + 1))
        total_actions = sum(int(sigs[i].get("action") or 0) for i in range(s, e + 1))
        chars = sum(len(paras[i]) for i in range(s, e + 1))
        impacts = sum(int(sigs[i].get("impact") or 0) for i in range(s, e + 1))
        bodies = sum(int(sigs[i].get("body") or 0) for i in range(s, e + 1))  # retained for diagnostics
        cand_idx = [i for i in range(s, e + 1) if sigs[i].get("candidate")]
        csig = sigs[cand_idx[0]] if len(cand_idx) == 1 else {}
        valid = (
            (cand_count >= 2 and total_actions >= 2 and chars >= 60 and total_score >= 4.0)
            or (cand_count >= 2 and impacts >= 3 and chars >= 90 and total_score >= 6.0)
            or (cand_count == 1
                and total_score >= float(trig.get("min_single_paragraph_score") or 9.0)
                and chars >= int(trig.get("min_single_paragraph_chars") or 60))
            # 短冲突：单段候选自身动作+受击/结果 (+身体落点或强结果词) 都齐（如巴掌、针具制敌）
            or (cand_count == 1 and int(csig.get("action") or 0) >= 2
                and int(csig.get("impact") or 0) >= 1
                and (int(csig.get("body") or 0) >= 1 or int(csig.get("micro_strong") or 0) >= 1)
                and float(csig.get("score") or 0) >= 4.5 and chars >= 20)
        )
        if valid:
            out.append((s, e, {"candidate_paragraphs": cand_count, "screening_score": _round(total_score, 2)}))
    return out


def _looks_like_new_scene(text: str, cb: CueBook) -> bool:
    # 如果上一段本身已有打斗动作，才不算纯承接；这里只吸收无动作段
    return bool(cb.action_all is not None and cb.action_all.search(text) and len(cb.action_hits(text)) >= 2)


# ----------------------------------------------------------------------------
# 场景深度分析
# ----------------------------------------------------------------------------
def _scene_counts(text: str, cb: CueBook) -> Dict[str, Any]:
    acts = cb.action_hits(text, by_cat=True)
    cat = Counter(c for _, c, _ in acts)
    return {
        "action_total": len(acts),
        "action_types": dict(cat),
        "impact": _count(cb.impact, text),
        "weapon": _count(cb.weapon, text),
        "space": _count(cb.space, text),
        "body": _count(cb.body, text),
        "speed": _count(cb.speed, text),
        "ono": _count(cb.ono, text),
        "metaphor": _count(cb.metaphor, text),
        "psych": _count(cb.psych, text),
        "cost": _count(cb.cost, text),
        "dialogue_sents": 0,
    }


def _extract_actions(sentences: List[str], entities: Dict[str, Any], cb: CueBook) -> List[Dict[str, Any]]:
    actions: List[Dict[str, Any]] = []
    prev_actor = ""
    names = entities.get("characters") or {}
    for si, sent in enumerate(sentences):
        clauses = [c.strip() for c in re.split(r"[，,、；;：:]", sent) if c.strip()]
        for cl in clauses:
            hits = cb.action_hits(cl, by_cat=True)
            if not hits:
                continue
            if (cb.nonaction is not None and cb.nonaction.search(cl)
                    and not (cb.combatctx is not None and cb.combatctx.search(cl))):
                continue
            cats = []
            cues = []
            for _, c, cue in hits:
                if c not in cats:
                    cats.append(c)
                if cue not in cues:
                    cues.append(cue)
            mentioned = [n for n, _ in _find_names(cl, names, max_n=4)]
            actor = mentioned[0] if mentioned else prev_actor
            if actor:
                prev_actor = actor
            others = [n for n in mentioned if n != actor]
            target = others[0] if others else ""
            weapon = (_matches(cb.weapon, cl) or _matches(cb.weapon, sent) or [""])[0]
            impact = (_matches(cb.impact, cl) or _matches(cb.impact, sent) or [""])[0]
            body = (_matches(cb.body, cl) or _matches(cb.body, sent) or [""])[0]
            actions.append({
                "order": len(actions) + 1,
                "sentence_index": si,
                "actor": actor,
                "action_types": cats,
                "action_cues": cues[:4],
                "target": target,
                "weapon": weapon,
                "impact": impact,
                "body_part": body,
                "clause": _trim(cl, 36),
            })
            if len(actions) >= 80:
                return actions
    return actions


def _extract_techniques(text: str, entities: Dict[str, Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for name, src in (entities.get("techniques") or {}).items():
        c = text.count(name)
        if c > 0:
            out.append({"name": name, "count": c, "source": src})
    out.sort(key=lambda x: (-x["count"], -len(x["name"]), x["name"]))
    return out[:10]


def _detect_scene_type(text: str, cb: CueBook) -> Tuple[str, str, List[str]]:
    best_id, best_name, best_score, best_hits = "other", "其他/未分类", 0, []
    for st in cb.scene_types:
        rx = st.get("rx")
        if rx is None:
            continue
        ms = [m.group(0) for m in rx.finditer(text)]
        if ms:
            score = len(ms) * (1.0 + 0.15 * max((len(x) for x in ms), default=1))
            if score > best_score:
                best_id, best_name, best_score, best_hits = st["id"], st["name"], score, ms
    return best_id, best_name, list(dict.fromkeys(best_hits))[:5]


def _detect_outcome(text: str, cb: CueBook) -> Dict[str, Any]:
    counts = {k: _count(rx, text) for k, rx in cb.outcome.items()}
    evidence: List[str] = []
    for k, rx in cb.outcome.items():
        if rx is None:
            continue
        for m in rx.finditer(text):
            if m.group(0) not in evidence:
                evidence.append(m.group(0))
            if len(evidence) >= 6:
                break
        if len(evidence) >= 6:
            break
    key, label = "unknown", "未明"
    if counts.get("kill", 0) > 0:
        key, label = "kill", "击杀/身死"
    elif counts.get("draw", 0) > 0 and counts.get("draw", 0) >= counts.get("win", 0):
        key, label = "draw", "平手/僵持"
    elif counts.get("win", 0) > 0 and counts.get("win", 0) >= counts.get("lose", 0):
        key, label = "win", "击败/击退"
    elif counts.get("lose", 0) > 0:
        key, label = "lose", "受击/受伤（胜方未明）"
    elif counts.get("win", 0) > 0:
        key, label = "win", "击败/击退"
    return {"key": key, "label": label, "counts": counts, "evidence": evidence[:6]}


def _detect_beats(sentences: List[str], cb: CueBook,
                  actions: Optional[List[Dict[str, Any]]] = None,
                  outcome: Optional[Dict[str, Any]] = None) -> Tuple[List[Dict[str, Any]], List[str], List[str]]:
    records: List[Dict[str, Any]] = []
    n = max(1, len(sentences))
    for beat in BEAT_ORDER:
        rx = cb.beats.get(beat)
        if rx is None:
            continue
        idxs = [i for i, s in enumerate(sentences) if rx.search(s)]
        if not idxs:
            continue
        first = idxs[0]
        ev_m = rx.search(sentences[first])
        records.append({
            "beat": beat,
            "label": BEAT_LABELS.get(beat, beat),
            "count": len(idxs),
            "first_ratio": _round(first / n, 3),
            "last_ratio": _round(idxs[-1] / n, 3),
            "evidence": _trim(sentences[first], 40),
            "cue": ev_m.group(0) if ev_m else "",
            "source": "cue",
        })
    detected = {r["beat"] for r in records}

    # 结构补拍：只补“能由动作/受击位置客观定位”的拍点，并标注 source=structure
    if actions and n >= 2:
        first_act_sent = min(int(a.get("sentence_index") or 0) for a in actions)
        last_act_sent = max(int(a.get("sentence_index") or 0) for a in actions)
        if "probe" not in detected and first_act_sent <= max(0, int(n * 0.35)):
            records.append({
                "beat": "probe", "label": BEAT_LABELS["probe"], "count": 1,
                "first_ratio": _round(first_act_sent / n, 3), "last_ratio": _round(first_act_sent / n, 3),
                "evidence": _trim(sentences[first_act_sent], 40), "cue": "",
                "source": "structure",
            })
            detected.add("probe")
        if "exchange" not in detected and len(actions) >= 2:
            records.append({
                "beat": "exchange", "label": BEAT_LABELS["exchange"], "count": 1,
                "first_ratio": _round(first_act_sent / n, 3), "last_ratio": _round(last_act_sent / n, 3),
                "evidence": _trim(sentences[first_act_sent], 40), "cue": "",
                "source": "structure",
            })
            detected.add("exchange")
        # 冲击峰值句作为候选高潮拍
        if "climax" not in detected:
            peak_i, peak_v = 0, -1
            for i, sent in enumerate(sentences):
                v = _count(cb.impact, sent) * 2 + len(cb.action_hits(sent)) + _count(cb.body, sent)
                if v > peak_v:
                    peak_i, peak_v = i, v
            if peak_v >= 2:
                records.append({
                    "beat": "climax", "label": BEAT_LABELS["climax"], "count": 1,
                    "first_ratio": _round(peak_i / n, 3), "last_ratio": _round(peak_i / n, 3),
                    "evidence": _trim(sentences[peak_i], 40), "cue": "",
                    "source": "structure",
                })
                detected.add("climax")
        # 结尾有胜负/受击结果，但未命中余波词时，补收束拍
        if "aftermath" not in detected and outcome and outcome.get("evidence"):
            last_i = n - 1
            last_ratio = _round(last_i / n, 3)
            if last_ratio >= 0.5:
                records.append({
                    "beat": "aftermath", "label": BEAT_LABELS["aftermath"], "count": 1,
                    "first_ratio": last_ratio, "last_ratio": last_ratio,
                    "evidence": _trim(sentences[last_i], 40), "cue": "",
                    "source": "structure",
                })
                detected.add("aftermath")
    elif n >= 2 and len(records) == 0 and outcome and outcome.get("evidence"):
        # 极短场景：有胜负结果至少补一个收束拍
        records.append({
            "beat": "aftermath", "label": BEAT_LABELS["aftermath"], "count": 1,
            "first_ratio": 0.0, "last_ratio": 1.0,
            "evidence": _trim(sentences[-1], 40), "cue": "",
            "source": "structure",
        })
        detected.add("aftermath")

    records.sort(key=lambda r: (r["first_ratio"], BEAT_ORDER.index(r["beat"])))
    # 同一拍只保留最早一条，避免 cue/structure 重复
    dedup: List[Dict[str, Any]] = []
    seen = set()
    for r in records:
        if r["beat"] not in seen:
            seen.add(r["beat"])
            dedup.append(r)
    seq = [r["beat"] for r in dedup]
    missing = [b for b in BEAT_ORDER if b not in seen]
    return dedup, seq, missing


def _detect_flags(ctx: Dict[str, Any], cb: CueBook) -> List[Dict[str, str]]:
    counts = ctx["counts"]
    chars = ctx["chars"]
    dialogue_ratio = ctx["dialogue_ratio"]
    beats = set(ctx["beat_sequence"])
    techs = ctx["techniques"]
    outcome_key = ctx["outcome"]["key"]
    outcome_counts = ctx["outcome"].get("counts") or {}
    has_cost = counts["cost"] > 0
    flags: List[Dict[str, str]] = []

    def add(fid: str, name: str, desc: str, severity: str = "warn") -> None:
        flags.append({"id": fid, "name": name, "desc": desc, "severity": severity})

    weapon_or_move = counts["weapon"] + sum(int(t["count"]) for t in techs)
    if weapon_or_move >= 5 and counts["impact"] <= 1 and counts["space"] <= 1:
        add("move_listing", "打斗报菜名", "兵器/招式名密集，但受击结果与空间锚点少")
    if (counts["action_total"] >= 6 and counts["impact"] == 0 and dialogue_ratio < 0.08
            and not has_cost and "aftermath" not in beats):
        add("action_log", "战斗流水账", "动作连打，但无受击结果/代价/对白/余波")
    if counts["space"] == 0 and chars >= 120:
        add("no_space", "空间缺失", "未出现方位/距离/地形等空间锚点")
    if ((counts["action_types"].get("charge", 0) > 0 or "climax" in beats or len(techs) >= 2)
            and (outcome_key in ("win", "kill") or outcome_counts.get("win", 0) > 0 or outcome_counts.get("kill", 0) > 0)
            and not has_cost):
        add("no_cost", "无代价开挂", "爆发/杀招/多门功法后获胜或击败对手，但无消耗、伤势或后果")
    if "aftermath" not in beats and not ctx["outcome"]["evidence"] and chars >= 120:
        add("no_aftermath", "无余波收束", "场景内没有余波/胜负结果/后续影响")
    if dialogue_ratio >= 0.8 and chars < 160 and counts["action_total"] <= 3:
        add("dialogue_retelling", "对白转述打斗", "以对白/回忆复述打斗，缺少现场动作、空间与结果描写")
    return flags


def _analyze_scene(chapter_no: int, chapter_title: str, paras: List[str], s: int, e: int,
                   screen: Dict[str, Any], cb: CueBook, tax: Dict[str, Any], entities: Dict[str, Any]) -> Dict[str, Any]:
    text = "\n".join(paras[s:e + 1])
    chars = len(re.sub(r"\s+", "", text))
    sentences = _split_sentences(text)
    n_sent = max(1, len(sentences))
    lengths = [len(re.sub(r"\s+", "", x)) for x in sentences]
    short_max = int((tax.get("scene_trigger") or {}).get("short_sentence_max") or 12)
    short_ratio = _round(sum(1 for L in lengths if L <= short_max) / n_sent, 3)
    dialogue_sents = sum(1 for x in sentences if any(q in x for q in '“”"「」『』'))
    dialogue_ratio = _round(dialogue_sents / n_sent, 3)

    counts = _scene_counts(text, cb)
    outcome = _detect_outcome(text, cb)
    actions = _extract_actions(sentences, entities, cb)
    techniques = _extract_techniques(text, entities)
    participants = _find_names(text, entities.get("characters") or {}, max_n=8)
    locations = _find_names(text, entities.get("places") or {}, max_n=3)
    weapon_counts = Counter(_matches(cb.weapon, text))
    weapons = [{"name": k, "count": v} for k, v in weapon_counts.most_common(6)]
    scene_type_id, scene_type_name, type_hits = _detect_scene_type(text, cb)
    if scene_type_id == "other":
        if len(participants) == 2:
            scene_type_id, scene_type_name = "solo", "一对一/单挑"
        elif len(participants) >= 3:
            scene_type_id, scene_type_name = "melee", "多人混战"
        else:
            scene_type_id, scene_type_name = "encounter", "遭遇战"
    beat_records, beat_seq, missing_beats = _detect_beats(sentences, cb, actions, outcome)

    ctx = {
        "counts": counts,
        "chars": chars,
        "dialogue_ratio": dialogue_ratio,
        "beat_sequence": beat_seq,
        "techniques": techniques,
        "outcome": outcome,
    }
    flags = _detect_flags(ctx, cb)
    flags = [f for f in flags if f]
    # 去重（同 id 只留一条）
    seen_f = set()
    flags2 = []
    for f in flags:
        if f["id"] not in seen_f:
            seen_f.add(f["id"])
            flags2.append(f)
    flags = flags2

    # 证据句：开头 / 最高冲击句 / 结尾
    climax_idx = 0
    best_climax = -1
    for i, sent in enumerate(sentences):
        sc = _count(cb.impact, sent) * 2 + len(cb.action_hits(sent)) + (_count(cb.body, sent))
        if sc > best_climax:
            best_climax, climax_idx = sc, i
    key_sentences = []
    seen_s = set()
    for role, idx in (("opening", 0), ("climax", climax_idx), ("closing", len(sentences) - 1)):
        q = _trim(sentences[idx] if sentences else text, 46)
        if q and q not in seen_s:
            seen_s.add(q)
            key_sentences.append({"role": role, "text": q})

    score = float(screen.get("screening_score") or 0)
    confidence = "high" if (score >= 10 and counts["impact"] >= 2) else ("medium" if score >= 5 else "low")
    if counts["impact"] >= 2 and len(actions) >= 3:
        confidence = "high" if confidence == "medium" and score >= 6 else confidence

    scene = {
        "id": "",
        "chapter": chapter_no,
        "chapter_title": chapter_title,
        "paragraph_start": s + 1,
        "paragraph_end": e + 1,
        "paragraph_count": e - s + 1,
        "chars": chars,
        "sentence_count": len(sentences),
        "score": _round(score, 2),
        "confidence": confidence,
        "type": scene_type_id,
        "type_name": scene_type_name,
        "type_hits": type_hits,
        "participants": [n for n, _ in participants],
        "participant_mentions": {n: c for n, c in participants},
        "location": locations[0][0] if locations else "",
        "location_mentions": {n: c for n, c in locations},
        "outcome": outcome,
        "beats": beat_records,
        "beat_sequence": beat_seq,
        "missing_beats": missing_beats,
        "beat_coverage": _round(len(beat_seq) / len(BEAT_ORDER), 2),
        "actions": actions,
        "action_count": len(actions),
        "action_types": counts["action_types"],
        "techniques": techniques,
        "weapons": weapons,
        "metrics": {
            "chars": chars,
            "sentences": len(sentences),
            "paragraphs": e - s + 1,
            "sentence_len_mean": _round(statistics.mean(lengths) if lengths else 0, 1),
            "sentence_len_median": _round(statistics.median(lengths) if lengths else 0, 1),
            "short_sentence_ratio": short_ratio,
            "short_sentence_max": short_max,
            "dialogue_ratio": dialogue_ratio,
            "action_density": _per100(counts["action_total"], chars),
            "impact_density": _per100(counts["impact"], chars),
            "weapon_density": _per100(counts["weapon"], chars),
            "space_density": _per100(counts["space"], chars),
            "body_density": _per100(counts["body"], chars),
            "speed_density": _per100(counts["speed"], chars),
            "onomatopoeia_density": _per100(counts["ono"], chars),
            "metaphor_density": _per100(counts["metaphor"], chars),
            "psych_density": _per100(counts["psych"], chars),
            "cost_density": _per100(counts["cost"], chars),
            "action_density_per_sentence": _round(counts["action_total"] / n_sent, 2),
            "move_name_density_per_sentence": _round((counts["weapon"] + sum(t["count"] for t in techniques)) / n_sent, 2),
        },
        "counts": {
            "action": counts["action_total"],
            "impact": counts["impact"],
            "weapon": counts["weapon"],
            "space": counts["space"],
            "body": counts["body"],
            "speed": counts["speed"],
            "onomatopoeia": counts["ono"],
            "metaphor": counts["metaphor"],
            "psych": counts["psych"],
            "cost": counts["cost"],
            "dialogue_sentences": dialogue_sents,
        },
        "flags": flags,
        "key_sentences": key_sentences,
        "source": "auto",
        "review": None,
    }
    return scene


# ----------------------------------------------------------------------------
# 人工卡
# ----------------------------------------------------------------------------
def _apply_cards(scenes: List[Dict[str, Any]], deep_dir: Path, chapters_map: Dict[int, Tuple[str, List[str]]],
                 cb: CueBook, tax: Dict[str, Any], entities: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], int]:
    card_dir = deep_dir / "combat" / "cards"
    applied = 0
    if not card_dir.exists():
        return scenes, applied
    cards: List[Tuple[str, Dict[str, Any]]] = []
    for p in sorted(card_dir.glob("*.json")):
        if p.name.endswith(".template.json"):
            continue
        d = _load_json(p, None)
        if isinstance(d, dict):
            cards.append((p.name, d))
    if not cards:
        return scenes, applied
    type_name_map = {str(st["id"]): str(st["name"]) for st in tax.get("scene_types", []) if isinstance(st, dict)}

    def overlaps(sc: Dict[str, Any], card: Dict[str, Any], ch: int, ps: int, pe: int) -> bool:
        if card.get("scene_id") and str(card.get("scene_id")) == sc.get("id"):
            return True
        return int(sc.get("chapter") or 0) == ch and not (int(sc.get("paragraph_end") or 0) < ps or int(sc.get("paragraph_start") or 0) > pe)

    for cname, card in cards:
        ch = int(card.get("chapter") or 0)
        if ch <= 0:
            continue
        ps = int(card.get("paragraph_start") or card.get("start") or 0)
        pe = int(card.get("paragraph_end") or card.get("end") or ps)
        if ps <= 0:
            continue
        pe = max(ps, pe)
        if card.get("exclude"):
            before = len(scenes)
            scenes = [sc for sc in scenes if not overlaps(sc, card, ch, ps, pe)]
            applied += 1 if len(scenes) != before else 0
            continue
        matches = [sc for sc in scenes if overlaps(sc, card, ch, ps, pe)]
        if matches:
            for sc in matches:
                if card.get("type"):
                    sc["type"] = str(card["type"])
                    sc["type_name"] = str(card.get("type_name") or type_name_map.get(sc["type"]) or sc["type"])
                    sc["source"] = "manual_card"
                if isinstance(card.get("participants"), list):
                    sc["participants"] = [str(x) for x in card["participants"] if str(x).strip()]
                if card.get("location"):
                    sc["location"] = str(card["location"])
                if card.get("outcome"):
                    oc = card["outcome"]
                    if isinstance(oc, dict):
                        sc["outcome"] = {**sc.get("outcome", {}), **oc}
                    else:
                        sc["outcome"] = {**sc.get("outcome", {}), "key": "manual", "label": str(oc), "manual": True}
                sc["source"] = "manual_card"
                sc["confidence"] = "manual"
                sc["review"] = {"card": cname, "note": str(card.get("note") or ""), "status": "manual"}
                if card.get("note"):
                    sc["manual_note"] = str(card["note"])
            applied += 1
            continue
        if card.get("force") and ch in chapters_map:
            title, paras = chapters_map[ch]
            if ps - 1 < len(paras):
                e = min(len(paras) - 1, pe - 1)
                s = ps - 1
                sc = _analyze_scene(ch, title, paras, s, e, {"screening_score": 10.0, "candidate_paragraphs": 1}, cb, tax, entities)
                sc["_text"] = "\n".join(paras[s:e + 1])
                sc["source"] = "manual_card"
                sc["confidence"] = "manual"
                sc["review"] = {"card": cname, "note": str(card.get("note") or ""), "status": "manual"}
                if card.get("type"):
                    sc["type"] = str(card["type"])
                    sc["type_name"] = str(card.get("type_name") or type_name_map.get(sc["type"]) or sc["type"])
                if isinstance(card.get("participants"), list):
                    sc["participants"] = [str(x) for x in card["participants"] if str(x).strip()]
                if card.get("location"):
                    sc["location"] = str(card["location"])
                if card.get("outcome"):
                    sc["outcome"] = {**sc.get("outcome", {}), "key": "manual", "label": str(card["outcome"]), "manual": True}
                scenes.append(sc)
                applied += 1
    return scenes, applied


# ----------------------------------------------------------------------------
# 自识别本地词 + 跨书 ledger / 提议 / 反馈
# ----------------------------------------------------------------------------
def _discover_local(scenes: List[Dict[str, Any]], cb: CueBook, tax: Dict[str, Any], deep_dir: Path,
                    label: str) -> Dict[str, Any]:
    cfgd = tax.get("local_discovery") or {}
    min_count = int(cfgd.get("min_count") or 3)
    min_chapters = int(cfgd.get("min_chapters") or 2)
    base_actions = {c for arr in (tax.get("action_cues") or {}).values() for c in (arr or [])}
    base_sounds = set(tax.get("onomatopoeia") or [])
    # 读取已有本地词（保留人工/前次）
    local_path = deep_dir / "combat" / "combat-local.json"
    old = _load_json(local_path, {})
    local_actions = set(str(x).strip() for x in (old.get("local_actions") or []) if str(x).strip()) if isinstance(old, dict) else set()
    local_sounds = set(str(x).strip() for x in (old.get("onomatopoeia") or []) if str(x).strip()) if isinstance(old, dict) else set()
    scene_types = old.get("scene_types") if isinstance(old, dict) and isinstance(old.get("scene_types"), list) else []

    act_re = re.compile(r"([\u4e00-\u9fff]{2})(?=过去|过来|而去|而来|落下|袭来|劈下|斩下|刺出|轰出|打出|踢出|扫出|冲出|扑来|扑去|击来|击去|斩去|劈去)")
    ono_re = re.compile(r"([\u4e00-\u9fff]{1,3})(?=一声|作响|响起|传来)")
    act_suffix = set("击打斩劈刺砍踢轰撞扫拍抓咬砸崩")
    suni_sound_chars = str(tax.get("onomatopoeia_chars") or "砰轰嘭咚啪铛锵咔嚓噗嗤当铮嗡咻噼隆唰嗖哐叮吱呀嘎咕噜呼哧")
    broad_sound_re = re.compile(f"([{re.escape(suni_sound_chars)}]{{1,4}})")
    stop_actions = {
        "打出", "击出", "发动", "发出", "冲出", "冲出重围", "一记", "猛然", "突然", "反而", "直接",
        "打击", "打扫", "拍打", "吹打", "敲打", "摔打", "扫描", "讽刺", "刺激", "追打", "抽打", "殴打",
    }
    act_counter: Counter = Counter()
    act_chapters: Dict[str, set] = defaultdict(set)
    ono_counter: Counter = Counter()
    ono_chapters: Dict[str, set] = defaultdict(set)
    # 自动发现只收“修饰/方向 + 动作后缀”的候选动词（如 横扫/直刺/重劈），
    # 避免把“他击/被砸/剑刺/拳轰”这类临时组合当成本地动作词。
    act_modifiers = set("猛重轻狠急快缓直斜横竖连暴狂怒冷反回追突强乱死一")
    broad_act_re = re.compile(r"([" + re.escape("".join(act_modifiers)) + r"][" + re.escape("".join(act_suffix)) + r"])")

    for sc in scenes:
        text = sc.get("_text", "")
        if not text:
            continue
        ch = int(sc.get("chapter") or 0)
        candidates: List[Tuple[str, int]] = []
        for m in act_re.finditer(text):
            candidates.append((m.group(1), m.start()))
        for m in broad_act_re.finditer(text):
            candidates.append((m.group(1), m.start()))
        seen_tok_pos = set()
        for tok, pos in candidates:
            if tok in base_actions or tok in local_actions or tok in stop_actions:
                continue
            if not tok or len(tok) != 2 or tok[-1] not in act_suffix:
                continue
            if tok[0] not in act_modifiers:
                continue
            if (tok, pos) in seen_tok_pos:
                continue
            seen_tok_pos.add((tok, pos))
            if cb.nonfight.get(tok[-1]) and any(comp in text[max(0, pos - 2):pos + 4] for comp in cb.nonfight.get(tok[-1], []) if comp):
                continue
            # 避免把“讽刺/刺激”等非动作词算入
            if tok in ("讽刺", "刺激", "鞭策", "督促", "驱使", "撞击力"):
                continue
            act_counter[tok] += 1
            act_chapters[tok].add(ch)
        for m in ono_re.finditer(text):
            tok = m.group(1)
            if not tok or len(tok) > 3:
                continue
            if tok in base_sounds or tok in local_sounds:
                continue
            if not any(ch0 in tok for ch0 in suni_sound_chars):
                continue
            ono_counter[tok] += 1
            ono_chapters[tok].add(ch)
        for m in broad_sound_re.finditer(text):
            tok = m.group(1)
            if not tok or len(tok) > 4:
                continue
            if tok in base_sounds or tok in local_sounds:
                continue
            # 单字只收明确拟声字；双字以上排除常见普通词
            if len(tok) == 1 and tok not in "砰轰嘭咚啪铛锵噗嗤铮嗡咻噼隆唰嗖哐嘶":
                continue
            ono_counter[tok] += 1
            ono_chapters[tok].add(ch)

    new_actions = sorted(t for t, c in act_counter.items() if c >= min_count and len(act_chapters[t]) >= min_chapters)
    new_sounds = sorted(t for t, c in ono_counter.items() if c >= min_count and len(ono_chapters[t]) >= min_chapters)
    local_actions.update(new_actions)
    local_sounds.update(new_sounds)
    out = {
        "schema": "novel-style-forge/combat-local@1",
        "book": label,
        "updated_at": cfg.now_iso(),
        "note": "单书自识别词与人工补充；通用词不得写死在此文件之外。跨 ≥3 本书复现才提出晋升建议，需人工确认。",
        "local_actions": sorted(local_actions),
        "onomatopoeia": sorted(local_sounds),
        "scene_types": scene_types,
        "auto_discovered": {
            "local_actions": {t: {"count": act_counter[t], "chapters": len(act_chapters[t])} for t in new_actions},
            "onomatopoeia": {t: {"count": ono_counter[t], "chapters": len(ono_chapters[t])} for t in new_sounds},
        },
    }
    _write_json(local_path, out)
    return out


def _update_ledger_and_proposals(deep_dir: Path, label: str, local: Dict[str, Any], tax: Dict[str, Any]) -> Tuple[Dict[str, Any], List[Dict[str, Any]], Dict[str, Any]]:
    ledger_path = cfg.SKILL_ROOT / "state" / "combat-ledger.json"
    ledger = _load_json(ledger_path, {})
    if not isinstance(ledger, dict):
        ledger = {}
    ledger.setdefault("schema", "novel-style-forge/combat-ledger@1")
    ledger.setdefault("version", 1)
    ledger.setdefault("books", {})
    ledger.setdefault("terms", {})
    book_key = label or "未命名"
    ledger["books"][book_key] = {
        "label": label,
        "updated_at": cfg.now_iso(),
        "local_actions": local.get("local_actions") or [],
        "onomatopoeia": local.get("onomatopoeia") or [],
        "scene_types": len(local.get("scene_types") or []),
    }
    # 重建 terms（按当前 books 的本地词统计）
    terms: Dict[str, Any] = {}
    for bk, b in ledger["books"].items():
        if not isinstance(b, dict):
            continue
        for kind, key in (("local_action", "local_actions"), ("onomatopoeia", "onomatopoeia")):
            for term in b.get(key) or []:
                tk = f"{kind}:{term}"
                ent = terms.setdefault(tk, {"kind": kind, "term": term, "books": set(), "count": 0})
                ent["books"].add(bk)
                ent["count"] += 1
    for tk, ent in terms.items():
        ent["books"] = sorted(ent["books"])
        ent["book_count"] = len(ent["books"])
    ledger["terms"] = terms
    ledger["updated_at"] = cfg.now_iso()
    _write_json(ledger_path, ledger)

    learned = _load_json(cfg.ASSETS / "combat-learned.json", {})
    learned_set = {(str(e.get("kind") or ""), str(e.get("term") or "")) for e in (learned.get("entries") or []) if isinstance(e, dict)}
    min_books = int((tax.get("local_discovery") or {}).get("min_books_for_promotion") or 3)

    # 反馈统计（只认 module=combat）
    rows = []
    try:
        rows = cfg.load_feedback(deep_dir) or []
    except Exception:
        rows = []
    fb_rows = [r for r in rows if isinstance(r, dict) and str(r.get("module") or "") == MODULE]
    by_kind = Counter(str(r.get("kind") or "note") for r in fb_rows)
    targets: Dict[str, Dict[str, Any]] = {}
    for r in fb_rows:
        t = str(r.get("target") or "").strip()
        if not t:
            continue
        d = targets.setdefault(t, {"target": t, "confirm": 0, "reject": 0, "notes": 0, "last_kind": "", "last_note": ""})
        k = str(r.get("kind") or "")
        if k in ("accept", "confirm", "rename"):
            d["confirm"] += 1
        elif k in ("reject", "merge", "exclude"):
            d["reject"] += 1
        elif k == "note":
            d["notes"] += 1
        d["last_kind"], d["last_note"] = k, str(r.get("note") or "")[:120]
    for t, d in targets.items():
        n = d["confirm"] + d["reject"]
        rate = (d["confirm"] / n) if n else 0.0
        d["confirm_rate"] = _round(rate, 3)
        if n >= 2 and rate < 0.5:
            d["status"] = "needs_review"
        elif n >= 2 and rate >= 0.85:
            d["status"] = "trusted"
        else:
            d["status"] = "observed"
    fb = {"total": len(fb_rows), "by_kind": dict(by_kind), "targets": targets}

    proposals: List[Dict[str, Any]] = []
    for tk, ent in sorted(terms.items(), key=lambda kv: (-len(kv[1]["books"]), kv[0])):
        kind, term = ent["kind"], ent["term"]
        if len(ent["books"]) < min_books or (kind, term) in learned_set:
            continue
        pr = {
            "id": f"combat-{kind}-{abs(hash(tk)) % 100000:05d}",
            "kind": kind,
            "term": term,
            "books": ent["books"],
            "book_count": len(ent["books"]),
            "reason": f"跨 ≥{min_books} 本书复现，建议晋升通用词表",
            "status": "proposal",
            "needs_review": True,
            "created_at": cfg.now_iso(),
        }
        fbk = targets.get(term) or targets.get(f"{kind}:{term}")
        if fbk:
            pr["feedback"] = {"confirm": fbk["confirm"], "reject": fbk["reject"], "confirm_rate": fbk["confirm_rate"], "status": fbk["status"]}
            if fbk["status"] == "needs_review":
                pr["status"] = "needs_review"
        proposals.append(pr)
    _write_json(deep_dir / "combat" / "proposals.json", {
        "schema": "novel-style-forge/combat-proposals@1",
        "generated_at": cfg.now_iso(),
        "book": label,
        "min_books_for_promotion": min_books,
        "proposals": proposals,
        "feedback": fb,
    })
    return fb, proposals, ledger


# ----------------------------------------------------------------------------
# 汇总与报告
# ----------------------------------------------------------------------------
def _build_patterns(scenes: List[Dict[str, Any]], cb: CueBook) -> List[Dict[str, Any]]:
    type_name = {st["id"]: st["name"] for st in cb.scene_types}
    groups: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for sc in scenes:
        groups[str(sc.get("type") or "other")].append(sc)
    patterns: List[Dict[str, Any]] = []
    for tid, rows in sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        n = len(rows)
        beat_presence = Counter()
        beat_seq_counter: Counter = Counter()
        outs = Counter(str((sc.get("outcome") or {}).get("label") or "未明") for sc in rows)
        flags = Counter()
        actions = Counter()
        for sc in rows:
            for b in sc.get("beat_sequence") or []:
                beat_presence[b] += 1
            seq = tuple(sc.get("beat_sequence") or [])
            if seq:
                beat_seq_counter[seq] += 1
            for f in sc.get("flags") or []:
                flags[str(f.get("id"))] += 1
            for a, c in (sc.get("action_types") or {}).items():
                actions[str(a)] += int(c)
        top_seqs = [
            {"sequence": list(seq), "label": " → ".join(BEAT_LABELS.get(b, b) for b in seq), "count": c}
            for seq, c in beat_seq_counter.most_common(3)
        ]
        patterns.append({
            "type": tid,
            "name": type_name.get(tid, tid),
            "scene_count": n,
            "chapters": len({int(sc.get("chapter") or 0) for sc in rows}),
            "avg_score": _round(statistics.mean(float(sc.get("score") or 0) for sc in rows), 2),
            "avg_chars": _round(statistics.mean(float(sc.get("chars") or 0) for sc in rows), 1),
            "avg_sentence_len": _round(statistics.mean(float(sc["metrics"]["sentence_len_mean"]) for sc in rows), 1),
            "avg_short_sentence_ratio": _round(statistics.mean(float(sc["metrics"]["short_sentence_ratio"]) for sc in rows), 3),
            "avg_dialogue_ratio": _round(statistics.mean(float(sc["metrics"]["dialogue_ratio"]) for sc in rows), 3),
            "avg_action_density": _round(statistics.mean(float(sc["metrics"]["action_density"]) for sc in rows), 2),
            "avg_impact_density": _round(statistics.mean(float(sc["metrics"]["impact_density"]) for sc in rows), 2),
            "beat_presence": {b: _round(beat_presence.get(b, 0) / max(1, n), 3) for b in BEAT_ORDER},
            "common_beat_sequences": top_seqs,
            "top_action_types": dict(actions.most_common(8)),
            "outcomes": dict(outs.most_common(8)),
            "flag_counts": dict(flags.most_common(8)),
            "example_scene_ids": [sc["id"] for sc in sorted(rows, key=lambda x: (-float(x.get("score") or 0), -int(x.get("chars") or 0)))[:3]],
            "summary": (
                f"共 {n} 场；常见节拍：{top_seqs[0]['label'] if top_seqs else '未识别'}；"
                f"动作以 {'/'.join(k for k, _ in actions.most_common(3)) or '未分类'} 为主；"
                f"常见结果：{outs.most_common(1)[0][0] if outs else '未明'}。"
            ),
        })
    return patterns


def _build_metrics(scenes: List[Dict[str, Any]]) -> Dict[str, Any]:
    def col(fn) -> List[float]:
        return [float(fn(sc)) for sc in scenes]
    return {
        "scene_chars": _quantiles(col(lambda sc: sc["chars"])),
        "sentence_len_mean": _quantiles(col(lambda sc: sc["metrics"]["sentence_len_mean"])),
        "short_sentence_ratio": _quantiles(col(lambda sc: sc["metrics"]["short_sentence_ratio"])),
        "dialogue_ratio": _quantiles(col(lambda sc: sc["metrics"]["dialogue_ratio"])),
        "action_density": _quantiles(col(lambda sc: sc["metrics"]["action_density"])),
        "impact_density": _quantiles(col(lambda sc: sc["metrics"]["impact_density"])),
        "space_density": _quantiles(col(lambda sc: sc["metrics"]["space_density"])),
        "psych_density": _quantiles(col(lambda sc: sc["metrics"]["psych_density"])),
        "cost_density": _quantiles(col(lambda sc: sc["metrics"]["cost_density"])),
        "beat_coverage": _quantiles(col(lambda sc: sc.get("beat_coverage") or 0)),
    }


def _book_label(deep_dir: Path) -> str:
    proj = _load_json(deep_dir.parent / "project.json", {})
    if isinstance(proj, dict) and proj.get("name"):
        return str(proj["name"])
    return deep_dir.parent.name


def cmd_scan(args: argparse.Namespace) -> int:
    src = Path(args.source).expanduser()
    if not src.exists():
        print(f"找不到源文件/目录：{src}", file=sys.stderr)
        return 2
    deep_dir = Path(cfg.deep_dir_of(args.out))
    deep_dir.mkdir(parents=True, exist_ok=True)
    out_dir = deep_dir / "combat"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "cards").mkdir(parents=True, exist_ok=True)

    tax = _load_taxonomy(deep_dir)
    cb = CueBook(tax)
    trig = tax.get("scene_trigger") or {}
    min_score = float(trig.get("min_score") or 3.0)
    entities = _load_entities(deep_dir)

    # 载入全书
    import book_scan as bs
    files, raw_chapters = bs.load_book([str(src)])
    chapters: List[Dict[str, Any]] = []
    for idx, ch in enumerate(raw_chapters or [], 1):
        no = int(ch.get("chapter_no") or idx)
        title = str(ch.get("title") or f"第{no}章")
        text = str(ch.get("text") or "")
        chapters.append({"chapter_no": no, "title": title, "text": text})
    chapters.sort(key=lambda c: c["chapter_no"])

    chapters_map: Dict[int, Tuple[str, List[str]]] = {}
    scenes: List[Dict[str, Any]] = []
    total_paras = 0
    candidate_paras = 0
    total_chars = 0
    scene_texts: Dict[str, str] = {}

    for ch in chapters:
        no, title, text = ch["chapter_no"], ch["title"], ch["text"]
        total_chars += len(re.sub(r"\s+", "", text))
        paras = _split_paragraphs(text)
        chapters_map[no] = (title, paras)
        total_paras += len(paras)
        sigs = [_para_signal(p, cb, min_score) for p in paras]
        candidate_paras += sum(1 for s in sigs if s.get("candidate"))
        blocks = _build_scene_blocks(paras, sigs, cb, trig)
        for s, e, screen in blocks:
            sc = _analyze_scene(no, title, paras, s, e, screen, cb, tax, entities)
            scene_texts[sc["id"] if sc["id"] else f"tmp_{len(scenes)}"] = "\n".join(paras[s:e + 1])
            sc["_text"] = "\n".join(paras[s:e + 1])
            sc["_screening"] = screen
            scenes.append(sc)

    # 先赋临时编号，供人工卡按 scene_id 引用
    scenes.sort(key=lambda sc: (int(sc.get("chapter") or 0), int(sc.get("paragraph_start") or 0), int(sc.get("paragraph_end") or 0)))
    for i, sc in enumerate(scenes, 1):
        sc["id"] = f"combat_{i:04d}"

    # 人工卡
    scenes, applied_cards = _apply_cards(scenes, deep_dir, chapters_map, cb, tax, entities)

    # 排序 + 重新编号
    scenes.sort(key=lambda sc: (int(sc.get("chapter") or 0), int(sc.get("paragraph_start") or 0), int(sc.get("paragraph_end") or 0)))
    for i, sc in enumerate(scenes, 1):
        sc["id"] = f"combat_{i:04d}"
        # 清理内部字段（保留文本供自识别后再删除）
        sc.pop("_screening", None)

    # 自识别本地词（需要场景原文）
    label = _book_label(deep_dir)
    local = _discover_local(scenes, cb, tax, deep_dir, label)
    fb, proposals, ledger = _update_ledger_and_proposals(deep_dir, label, local, tax)

    # 应用反馈标记到场景（scene id 或 type）
    fb_targets = fb.get("targets") or {}
    for sc in scenes:
        hit = fb_targets.get(sc["id"]) or fb_targets.get(sc.get("type") or "")
        if hit:
            sc["review"] = {
                "confirm": hit.get("confirm", 0),
                "reject": hit.get("reject", 0),
                "confirm_rate": hit.get("confirm_rate", 0),
                "status": hit.get("status", "observed"),
                "last_note": hit.get("last_note") or "",
            }

    # 移除临时文本
    for sc in scenes:
        sc.pop("_text", None)

    # 汇总
    total_fight_chars = sum(int(sc.get("chars") or 0) for sc in scenes)
    type_counts = Counter(str(sc.get("type") or "other") for sc in scenes)
    type_names = {st["id"]: st["name"] for st in cb.scene_types}
    conf_counts = Counter(str(sc.get("confidence") or "low") for sc in scenes)
    flag_counts = Counter(str(f["id"]) for sc in scenes for f in (sc.get("flags") or []))
    patterns = _build_patterns(scenes, cb)
    metrics = _build_metrics(scenes)
    gaps: List[str] = []
    if not scenes:
        gaps.append("未识别到打斗场景：可能是源文本非战斗向，或需在 combat-taxonomy.json 补充本书题材的动作词/场景类型。")
    if not entities.get("characters"):
        gaps.append("缺少 characters/characters.json：参战人自动识别为空，可先跑角色模块或使用人工卡补充。")
    if not entities.get("techniques"):
        gaps.append("缺少 martial / martial-manual 招式名：功法招式字段为空，属正常缺口，未补造。")
    if not entities.get("places"):
        gaps.append("缺少 world/world-map.json 地点：场景地点为空，可用人工卡补充。")
    if not (deep_dir / "characters" / "characters.json").exists():
        gaps.append("characters 模块未生成，参战人识别可能为空。")

    # 写 scenes.jsonl
    with (out_dir / "scenes.jsonl").open("w", encoding="utf-8") as f:
        for sc in scenes:
            f.write(json.dumps(sc, ensure_ascii=False) + "\n")

    map_obj = {
        "schema": SCHEMA,
        "module": MODULE,
        "version": VERSION,
        "module_version": VERSION,
        "generated_at": cfg.now_iso(),
        "book": label,
        "source": str(src),
        "taxonomy": {"version": tax.get("version"), "schema": tax.get("schema")},
        "manual_cards_applied": applied_cards,
        "summary": {
            "chapters": len(chapters),
            "paragraphs": total_paras,
            "candidate_paragraphs": candidate_paras,
            "total_chars": total_chars,
            "scenes": len(scenes),
            "scene_chars": total_fight_chars,
            "scene_char_ratio": _round(total_fight_chars / max(1, total_chars), 4),
            "scene_paragraphs": sum(int(sc.get("paragraph_count") or 0) for sc in scenes),
            "scene_paragraph_ratio": _round(sum(int(sc.get("paragraph_count") or 0) for sc in scenes) / max(1, total_paras), 4),
            "type_counts": {type_names.get(k, k): v for k, v in type_counts.most_common()},
            "type_counts_raw": dict(type_counts),
            "confidence_counts": dict(conf_counts),
            "flag_counts": dict(flag_counts),
            "local_actions_found": len(local.get("local_actions") or []),
            "onomatopoeia_found": len(local.get("onomatopoeia") or []),
            "proposals": len(proposals),
            "feedback_total": fb.get("total", 0),
        },
        "metrics": metrics,
        "patterns": patterns,
        "scenes": scenes,
        "counterexamples": {
            "counts": dict(flag_counts),
            "definitions": tax.get("counterexample_patterns") or [],
            "examples": {
                fid: [sc["id"] for sc in scenes if any(f["id"] == fid for f in sc.get("flags") or [])][:5]
                for fid in flag_counts
            },
        },
        "self_learning": {
            "local": {
                "local_actions": local.get("local_actions") or [],
                "onomatopoeia": local.get("onomatopoeia") or [],
                "auto_discovered": local.get("auto_discovered") or {},
                "scene_types": local.get("scene_types") or [],
            },
            "learned_terms": tax.get("_learned_terms") or [],
            "proposals": proposals,
            "feedback": fb,
            "ledger_books": len((ledger.get("books") or {})),
        },
        "gaps": gaps,
        "notes": [
            "本模块只拆打斗场景描写；功法设定看 martial / martial-manual，角色表现看 performance。",
            "反例与节奏拍点为规则自动提示，需人工复核；人工确认/驳回可用 evolve.py record --module combat 写入反馈。",
            "跨 ≥3 本书复现的本地词只进入 proposals.json，不自动改全局词表；人工 --confirm 才晋升 assets/combat-learned.json。",
        ],
    }
    _write_json(out_dir / "combat-map.json", map_obj)
    _write_json(out_dir / "cards" / "combat-card.template.json", {
        "schema": "novel-style-forge/combat-card@1",
        "note": "复制为任意文件名放入 combat/cards/ 后生效；字段按需填写。exclude/force 二选一。",
        "chapter": 1,
        "paragraph_start": 1,
        "paragraph_end": 3,
        "type": "duel",
        "type_name": "决斗/单挑",
        "participants": ["主角", "对手"],
        "location": "地点",
        "outcome": "优势/获胜",
        "note": "人工确认说明",
        "exclude": False,
        "force": False,
    })

    from combat_report import write_markdown, write_brief, write_html  # 延迟导入避免循环
    write_markdown(out_dir, map_obj)
    write_brief(out_dir, map_obj)
    write_html(out_dir, map_obj)

    if args.json:
        print(json.dumps({
            "out": str(out_dir),
            "scenes": len(scenes),
            "summary": map_obj["summary"],
            "proposals": len(proposals),
            "gaps": gaps,
        }, ensure_ascii=False, indent=2))
    else:
        print(f"打斗场景拆解完成：{out_dir}")
        print(f"  章节 {len(chapters)} / 段落 {total_paras} / 打斗场景 {len(scenes)} / 场景文本 {total_fight_chars} 字")
        print(f"  类型：{map_obj['summary']['type_counts']}")
        print(f"  反例提示：{dict(flag_counts)}")
        print(f"  本地新词：动作 {len(local.get('local_actions') or [])} / 拟声 {len(local.get('onomatopoeia') or [])} / 晋升提议 {len(proposals)}")
        if gaps:
            print("  缺口：" + "；".join(gaps))
    return 0


def _load_map(deep_or_dir: Path) -> Tuple[Path, Dict[str, Any]]:
    target = Path(deep_or_dir).expanduser()
    deep = Path(cfg.deep_dir_of(target))
    map_path = deep / "combat" / "combat-map.json"
    if not map_path.exists() and (target / "combat-map.json").exists():
        map_path = target / "combat-map.json"
        deep = target.parent.parent if target.parent.name == "combat" else target
    data = _load_json(map_path, None)
    if not isinstance(data, dict):
        raise FileNotFoundError(f"找不到 combat-map.json：{deep / 'combat' / 'combat-map.json'}")
    return deep, data


def cmd_query(args: argparse.Namespace) -> int:
    try:
        deep, data = _load_map(Path(args.dir))
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 2
    rows = list(data.get("scenes") or [])
    if args.chapter:
        rows = [sc for sc in rows if int(sc.get("chapter") or 0) == int(args.chapter)]
    if args.type:
        rows = [sc for sc in rows if str(sc.get("type") or "") == args.type or str(sc.get("type_name") or "") == args.type]
    if args.flag:
        rows = [sc for sc in rows if any(f.get("id") == args.flag for f in (sc.get("flags") or []))]
    if args.q:
        q = str(args.q)
        rows = [sc for sc in rows if q in json.dumps(sc, ensure_ascii=False)]
    if args.limit:
        rows = rows[: int(args.limit)]
    if args.json:
        print(json.dumps({"total": len(rows), "scenes": rows}, ensure_ascii=False, indent=2))
        return 0
    print(f"命中 {len(rows)} 场：")
    for sc in rows:
        flags = ",".join(f["id"] for f in (sc.get("flags") or [])) or "-"
        ppl = "、".join(sc.get("participants") or []) or "未识别"
        print(f"- {sc.get('id')} 第{sc.get('chapter')}章 段{sc.get('paragraph_start')}-{sc.get('paragraph_end')} "
              f"| {sc.get('type_name')} | {sc.get('outcome', {}).get('label', '未明')} | 分{sc.get('score')} | {sc.get('chars')}字 | 人物:{ppl} | 反例:{flags}")
        for b in sc.get("key_sentences") or []:
            print(f"    [{b.get('role')}] {b.get('text')}")
    return 0


def cmd_promote(args: argparse.Namespace) -> int:
    try:
        deep, _ = _load_map(Path(args.dir))
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 2
    kind, term = args.kind, args.term
    if kind not in ("local_action", "onomatopoeia"):
        print("kind 只能是 local_action 或 onomatopoeia", file=sys.stderr)
        return 2
    prop_path = deep / "combat" / "proposals.json"
    prop = _load_json(prop_path, {})
    found = None
    for p in (prop.get("proposals") or [] if isinstance(prop, dict) else []):
        if isinstance(p, dict) and p.get("kind") == kind and p.get("term") == term:
            found = p
            break
    if not found:
        print(f"本书 proposals.json 中未找到 {kind}:{term}；只有跨书复现条目才可晋升。", file=sys.stderr)
        return 2
    if not args.confirm:
        print(f"待晋升：{kind}:{term}（来自 {found.get('book_count')} 本书：{'、'.join(found.get('books') or [])}）")
        print("确认写入请追加 --confirm（会修改 assets/combat-learned.json 并提升 version）。")
        return 0
    asset_path = cfg.ASSETS / "combat-learned.json"
    learned = _load_json(asset_path, {})
    if not isinstance(learned, dict):
        learned = {}
    learned.setdefault("schema", "novel-style-forge/combat-learned@1")
    learned.setdefault("version", 0)
    learned.setdefault("entries", [])
    if any(e.get("kind") == kind and e.get("term") == term for e in learned["entries"] if isinstance(e, dict)):
        print("该词已在 combat-learned.json 中，无需重复晋升。")
        return 0
    learned["version"] = int(learned.get("version") or 0) + 1
    learned["updated_at"] = cfg.now_iso()
    learned["entries"].append({
        "kind": kind, "term": term,
        "promoted_at": cfg.now_iso(),
        "from_book": _book_label(deep),
        "evidence_books": found.get("books") or [],
        "reason": found.get("reason") or "跨书复现，人工确认晋升",
    })
    _write_json(asset_path, learned)
    found["status"] = "promoted"
    found["promoted_at"] = cfg.now_iso()
    _write_json(prop_path, prop)
    print(f"已晋升 {kind}:{term} → {asset_path}（version={learned['version']}）")
    return 0


# ----------------------------------------------------------------------------
# CLI
# ----------------------------------------------------------------------------
def add_combat_subparser(sub: argparse._SubParsersAction) -> None:
    p = sub.add_parser("combat", help="打斗场景描写拆解（Combat Atlas）")
    sp = p.add_subparsers(dest="combat_cmd")

    ps = sp.add_parser("scan", help="扫描整书生成打斗场景拆解")
    ps.add_argument("source", help="小说 txt 或目录")
    ps.add_argument("--out", required=True, help="deep-dive 目录（或项目目录）")
    ps.add_argument("--json", action="store_true")
    ps.set_defaults(func=cmd_scan)

    pq = sp.add_parser("query", help="查询打斗场景")
    pq.add_argument("dir", help="deep-dive 目录或 combat 目录")
    pq.add_argument("--chapter", type=int, default=0)
    pq.add_argument("--type", default="")
    pq.add_argument("--flag", default="")
    pq.add_argument("--q", default="")
    pq.add_argument("--limit", type=int, default=30)
    pq.add_argument("--json", action="store_true")
    pq.set_defaults(func=cmd_query)

    pp = sp.add_parser("promote", help="人工确认把跨书提议晋升到全局 learned 词表")
    pp.add_argument("dir", help="deep-dive 目录")
    pp.add_argument("--kind", required=True, choices=["local_action", "onomatopoeia"])
    pp.add_argument("--term", required=True)
    pp.add_argument("--confirm", action="store_true")
    pp.set_defaults(func=cmd_promote)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="打斗场景描写拆解（Combat Atlas）")
    sub = ap.add_subparsers(dest="cmd")
    add_combat_subparser(sub)
    return ap


def main(argv: Optional[List[str]] = None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    fn = getattr(args, "func", None)
    if fn is None:
        ap.print_help()
        return 0
    return int(fn(args) or 0)


if __name__ == "__main__":
    raise SystemExit(main())