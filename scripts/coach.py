#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
coach.py — 仿写陪练三阶段：同题仿写 → 异题移植 → 参数自查（v3.5 / P2）

用法：
  deep_dive.py coach init  <deep-dive> [--topic ...] [--genre ...]
  deep_dive.py coach review <deep-dive> --stage 1|2|3 --draft <试稿.txt> [--strict]
  deep_dive.py coach status <deep-dive> [--json]

规则：
  - 以 spec/style-spec.json 的七参数「试稿目标区间」验收，不要求试稿变成原书。
  - 没通过就输出「打回重写」+ 逐项改写指令；重写轮次记入 coach/coach-map.json。
  - 异题移植阶段禁止复用原书专名（从 entity-index.json 提取）；所有阶段都查连续重合。
"""
from __future__ import annotations

import argparse
import datetime as _dt
import html as _html
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import originality as orig
import report_policy as rp
import style_spec as sp
import style_thresholds as st
import config_loader as cl
import imitation_bridge as ib

VERSION = "3.13.0"
COACH_DIRNAME = "coach"

STAGES: List[Dict[str, Any]] = [
    {
        "id": 1, "key": "same_topic", "name": "同题仿写", "icon": "①",
        "goal": "用同一种场景任务/冲突功能写一段新文字：保留七参数与叙事功能，换掉人物、地点、台词、细节。",
        "task": "选一个与对标书同类的冲突场景（如救人、谈判、当众受辱后反击），写 800–1200 字；人物名、地名、势力名、台词、具体桥段全部新写；禁止照抄原句或原情节序列。",
        "deliverable": "试稿 txt/md + 一句自述：这次仿的是哪个场景功能、改掉了哪些原书元素。",
        "pass_rule": "七参数拟合分 ≥ pass_score；连续重合 LOW；无原书人物/专名照搬；有完整场景起承转合。",
    },
    {
        "id": 2, "key": "cross_transfer", "name": "异题移植", "icon": "②",
        "goal": "把同一套文风参数与结构手艺迁到不同题材/不同情境，证明学到的是方法而不是原书桥段。",
        "task": "换一个与对标书不同的题材或场景（例如医院急救、职场谈判、校园冲突），写 800–1200 字；保持七参数与节奏，但不得出现原书人物/地点/势力/武功/专名，不得复用原书情节序列。",
        "deliverable": "异题试稿 txt/md + 说明：新题与对标书在哪 3 个功能位上同构、哪些表达完全不同。",
        "pass_rule": "七参数拟合分 ≥ pass_score；连续重合 LOW；原书专名命中 0；新题本身成立，不靠替换名词硬套。",
    },
    {
        "id": 3, "key": "self_check", "name": "参数自查", "icon": "③",
        "goal": "对试稿做 300 字逐行验货 + 七参数自查表，按偏差打回重写，直到能自己判断参数是否达标。",
        "task": "拿前两阶段中最好的一稿或新写一稿，先跑 spec verify 取 300 字逐行验货，再填 `coach-selfcheck.template.md`；按偏差至少修订一轮，提交终稿 + 自查表。",
        "deliverable": "终稿 txt/md + 填好的 `coach-selfcheck.template.md`（七参数：目标/实测/偏差/改动句）。",
        "pass_rule": "七参数拟合分 ≥ pass_score；连续重合 LOW；自查表覆盖至少 4 个参数；偏差项有对应改动说明。",
    },
]

PARAM_NAMES = ["句长节奏", "段落留白", "对话风格", "声效描写配比", "视角/叙述者介入", "词汇偏好", "情绪处理"]

SELFCHECK_TEMPLATE = """# 七参数自查表（coach stage 3）

> 用法：先跑 `deep_dive.py spec verify <deep-dive> --draft <终稿.txt>`，再逐项填写本表；不要改原始数值，改写“改动句”。

| 参数 | 试稿目标 | 实测 | 偏差 | 改动句/修改说明 |
|---|---|---|---|---|
| 句长节奏 |  |  |  |  |
| 段落留白 |  |  |  |  |
| 对话风格 |  |  |  |  |
| 声效描写配比 |  |  |  |  |
| 视角/叙述者介入 |  |  |  |  |
| 词汇偏好 |  |  |  |  |
| 情绪处理 |  |  |  |  |

## 本轮打回后的修改

- 打回项：
- 改了哪几处：
- 重跑结果：
"""


def _now() -> str:
    return _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _esc(v: Any) -> str:
    return _html.escape("" if v is None else str(v))


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, obj: Any) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def _coach_cfg(deep: Path, genre: str = "", thresholds_path: str = "") -> Dict[str, Any]:
    spec = sp.load_spec(str(deep))
    g = genre or (spec.get("genre") or {}).get("id") or None
    cfg = st.resolve(g, thresholds_path or None, deep, allow_guess=False)
    coach = (cfg["thresholds"].get("coach", {}) or {})
    policy = cl.policy_defaults().get("coach", {})
    merged = {**policy, **coach}
    return {
        "pass_score": float(merged.get("pass_score", 75)),
        "revise_score": float(merged.get("revise_score", 55)),
        "max_rounds": int(merged.get("max_rounds", 3)),
        "sample_chars": int(merged.get("sample_chars", 300)),
        "min_chars": int(merged.get("min_chars", 300)),
        "genre_id": cfg["genre_id"], "genre_name": cfg["genre_name"],
        "config_path": cfg["config_path"],
    }


def _collect_avoid_entities(deep: Path, limit: int = 0) -> List[Dict[str, Any]]:
    """从 entity-index.json 取高提及实体名，作为异题移植的原书专名避让表。"""
    out: List[Dict[str, Any]] = []
    seen: set = set()
    if limit <= 0:
        limit = int(cl.policy_get("coach.avoid_entity_limit", 150) or 150)
    p = deep / "entity-index.json"
    if p.exists():
        try:
            data = _load_json(p)
            ents = data.get("entities", []) if isinstance(data, dict) else []
            ents = sorted(ents, key=lambda x: -float(x.get("mentions") or 0))
            for e in ents:
                if e.get("type") not in ("character", "place", "faction", "martial_art", "manual"):
                    continue
                name = str(e.get("name") or "").strip()
                if len(name) < 2 or name in seen:
                    continue
                if float(e.get("mentions") or 0) < 2:
                    continue
                seen.add(name)
                out.append({"name": name, "type": e.get("type"), "mentions": e.get("mentions") or 0})
                if len(out) >= limit:
                    break
        except Exception:
            pass
    if not out:
        # 退化：从角色表取 S/A 角色名
        cp = deep / "characters" / "characters.json"
        if cp.exists():
            try:
                data = _load_json(cp)
                for c in sorted(data.get("characters", []), key=lambda x: -float(x.get("mentions") or 0)):
                    name = str(c.get("name") or "").strip()
                    if len(name) >= 2 and name not in seen:
                        seen.add(name)
                        out.append({"name": name, "type": "character", "mentions": c.get("mentions") or 0})
                    if len(out) >= limit:
                        break
            except Exception:
                pass
    return out


# ---------------------------------------------------------------------------
# v3.10：跨模块写前约束包 + 写后跨模块检查
# ---------------------------------------------------------------------------
_ANCIENT_CLOTHING = ["道袍", "法袍", "云履", "云靴", "道髻", "大袖", "广袖", "披帛", "长衫", "长袍", "古装", "宫装", "布鞋", "绣鞋", "发簪", "玉簪"]
_MODERN_CLOTHING = ["T恤", "牛仔裤", "西装", "运动鞋", "衬衫", "连衣裙", "高跟鞋", "卫衣", "外套", "帆布鞋", "皮鞋", "手表", "手机", "电脑", "汽车"]


def _read_json_rel(deep: Path, rel: str) -> Optional[Dict[str, Any]]:
    p = deep / rel
    if not p.is_file():
        return None
    try:
        d = _load_json(p)
        return d if isinstance(d, dict) else None
    except Exception:
        return None


def _short_text(v: Any, limit: int = 90) -> str:
    if isinstance(v, dict):
        for k in ("primary", "effect_summary", "label", "name", "value", "summary"):
            if v.get(k) not in (None, "", [], {}):
                v = v.get(k)
                break
        else:
            v = json.dumps(v, ensure_ascii=False)
    if isinstance(v, list):
        v = "；".join(_short_text(x, 36) for x in v[:3] if x not in (None, "", {}, []))
    s = re.sub(r"\s+", " ", str(v or "")).strip()
    return s if len(s) <= limit else s[: limit - 1] + "…"


def _latest_gate(deep: Path) -> Optional[Dict[str, Any]]:
    project_dir = deep.parent if deep.name == "deep-dive" else deep
    cands: List[Path] = []
    ch = project_dir / "chapters"
    if ch.is_dir():
        cands.extend(ch.glob("**/gate.json"))
    cands.extend(deep.glob("**/gate.json"))
    if not cands:
        return None
    p = max(cands, key=lambda x: x.stat().st_mtime)
    try:
        d = _load_json(p)
    except Exception:
        return None
    if not isinstance(d, dict):
        return None
    verdict = d.get("verdict") or d.get("overall") or d.get("status") or d.get("result") or "已生成"
    summary = d.get("summary") if isinstance(d.get("summary"), dict) else {}
    return {"file": str(p), "verdict": str(verdict), "summary": summary}


def _load_context(deep: Path) -> Dict[str, Any]:
    """读取陪练可联动的全部模块 JSON（缺哪个就标缺，不报错）。"""
    return {
        "book_map": _read_json_rel(deep.parent, "book-map/book-map.json") if deep.name == "deep-dive" else None,
        "characters": _read_json_rel(deep, "characters/characters.json"),
        "performance": _read_json_rel(deep, "characters/performance-map.json"),
        "plot": _read_json_rel(deep, "plot/plot-map.json"),
        "timeline": _read_json_rel(deep, "timeline/timeline-map.json"),
        "human_texture": _read_json_rel(deep, "human-texture/human-texture-map.json"),
        "identity": _read_json_rel(deep, "identity/identity-map.json"),
        "martial": _read_json_rel(deep, "martial/martial-map.json"),
        "arts": _read_json_rel(deep, "arts/arts-map.json"),
        "manual": _read_json_rel(deep, "martial-manual/manual-map.json"),
        "capabilities": _read_json_rel(deep, "martial-manual/manual-units.json"),
        "enemy": _read_json_rel(deep, "enemies/candidates.json"),
        "world": _read_json_rel(deep, "world/world-map.json"),
        "systems": _read_json_rel(deep, "systems/system-map.json"),
        "economy": _read_json_rel(deep, "economy/economy-map.json"),
        "combat": _read_json_rel(deep, "combat/combat-map.json"),
        "gate": _latest_gate(deep),
    }


def _iter_named(items: Any, limit: int = 0) -> List[Dict[str, Any]]:
    out = [x for x in (items or []) if isinstance(x, dict) and str(x.get("name") or x.get("title") or "").strip()]
    return out[:limit] if limit else out


def build_write_brief(deep_dir: str, coach: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    deep = Path(deep_dir).expanduser()
    spec = sp.load_spec(str(deep))
    ctx = _load_context(deep)
    coach = coach or {}
    imitation_pack = ib.assemble_pack(str(deep))

    style_params: List[Dict[str, Any]] = []
    for p7 in spec.get("seven_params") or []:
        if not isinstance(p7, dict):
            continue
        targets = []
        for mc in p7.get("metric_checks") or []:
            if not isinstance(mc, dict):
                continue
            t = mc.get("target") or {}
            rng = f"{t.get('min')}–{t.get('max')}"
            targets.append({"label": mc.get("label") or mc.get("key") or "", "target": rng})
        style_params.append({"name": p7.get("name") or "", "assertion": p7.get("assertion") or "", "targets": targets})

    perf_map = {str(c.get("name")): c for c in (ctx["performance"] or {}).get("characters") or [] if isinstance(c, dict)}
    id_map = {str(c.get("name")): c for c in (ctx["identity"] or {}).get("characters") or [] if isinstance(c, dict)}
    tier_order = {"S": 0, "A": 1, "B": 2, "C": 3}
    chars_raw = _iter_named((ctx["characters"] or {}).get("characters"))
    chars_raw.sort(key=lambda c: (tier_order.get(str(c.get("tier") or "C"), 9), -float(c.get("mentions") or 0)))
    characters: List[Dict[str, Any]] = []
    for c in chars_raw[:10]:
        name = str(c.get("name") or "")
        pm = perf_map.get(name) or {}
        bl = pm.get("baseline") or {}
        voice = c.get("voice") or {}
        voice_lines = list(voice.get("samples") or [])[:2]
        tics = bl.get("tone", {}).get("tics") if isinstance(bl.get("tone"), dict) else ""
        for l in (bl.get("voice_manual") or {}).get("sample_lines", [])[:2] if isinstance(bl.get("voice_manual"), dict) else []:
            if l not in voice_lines:
                voice_lines.append(l)
        idc = id_map.get(name) or {}
        stages = [str(st.get("label") or st.get("stage_id") or "") for st in (idc.get("stages") or []) if isinstance(st, dict)]
        characters.append({
            "name": name, "tier": c.get("tier") or "", "identity": _short_text(c.get("profile", {}).get("identity") or "、".join(c.get("role_labels") or []), 80),
            "voice_lines": voice_lines[:3], "address_terms": (bl.get("tone") or {}).get("address_terms", [])[:6] if isinstance(bl.get("tone"), dict) else [],
            "tics": _short_text(tics, 60) if tics not in (None, "", "原文未提及") else "",
            "forbidden_phrases": list(dict.fromkeys(list(bl.get("forbidden_phrases") or []) + list(pm.get("ooc_boundaries") or []) + list(bl.get("ooc_boundaries") or [])))[:12],
            "costume_stages": stages[:8],
            "signature_item": _short_text(idc.get("signature_item"), 40) if idc.get("signature_item") else "",
        })

    plot_brief: Dict[str, Any] = {"available": bool(ctx["plot"]), "arcs": [], "open_threads": []}
    if ctx["plot"]:
        arcs = _iter_named(ctx["plot"].get("arcs"))
        for a in arcs[-2:]:
            plot_brief["arcs"].append({"name": a.get("name") or a.get("id"), "range": f"{a.get('chapter_start')}–{a.get('chapter_end')}", "summary": _short_text(a.get("summary") or a.get("core_conflict"), 110)})
        threads = [x for x in _iter_named(ctx["plot"].get("threads")) if str(x.get("status") or "") not in ("已回收", "弃线") and not x.get("payoff_chapter")]
        threads.sort(key=lambda x: int(x.get("setup_chapter") or 0))
        for th in threads[:8]:
            plot_brief["open_threads"].append({
                "id": th.get("id") or "", "title": _short_text(th.get("title") or th.get("setup_quote"), 70),
                "setup_chapter": th.get("setup_chapter"), "status": th.get("status") or "未回收",
                "keywords": [str(k) for k in (th.get("keywords") or []) if str(k).strip()][:4],
            })

    world_brief: Dict[str, Any] = {"available": bool(ctx["world"]), "places": [], "factions": []}
    if ctx["world"]:
        for p in sorted(_iter_named(ctx["world"].get("places")), key=lambda x: -float(x.get("mentions") or 0))[:8]:
            world_brief["places"].append(f"{p.get('name')}（{p.get('category') or '—'}）")
        for f in sorted(_iter_named(ctx["world"].get("factions")), key=lambda x: -float(x.get("mentions") or 0))[:8]:
            world_brief["factions"].append(f"{f.get('name')}（{f.get('category') or '—'}）")

    identity_brief: Dict[str, Any] = {"available": bool(ctx["identity"]), "setting_mode": "", "species": [], "ladders": [], "costumes": []}
    if ctx["identity"]:
        identity_brief["setting_mode"] = ctx["identity"].get("setting_mode") or ""
        identity_brief["species"] = [f"{x.get('name')}（{x.get('dimension') or '—'}）" for x in _iter_named(ctx["identity"].get("species"), 8)]
        for ld in _iter_named(ctx["identity"].get("ladders"), 6):
            lv = "→".join(str(l.get("name", "")) for l in (ld.get("levels") or [])[:6] if isinstance(l, dict))
            identity_brief["ladders"].append({"name": ld.get("name"), "levels": lv})
        for c in _iter_named(ctx["identity"].get("characters")):
            stages = [str(st.get("label") or st.get("stage_id") or "") for st in (c.get("stages") or []) if isinstance(st, dict)]
            if stages:
                identity_brief["costumes"].append({"name": c.get("name"), "stages": stages[:6], "signature_item": c.get("signature_item") or ""})

    abilities: Dict[str, Any] = {"available": bool(ctx["martial"] or ctx["arts"] or ctx["manual"] or ctx.get("capabilities")),
                                 "martial": [], "arts": [], "manuals": [], "capabilities": []}
    if ctx["martial"]:
        for a in _iter_named(ctx["martial"].get("arts"), 10):
            costs = [x for x in (a.get("costs") or []) if isinstance(x, dict)]
            risks = [x for x in (a.get("risks") or []) if isinstance(x, dict)]
            abilities["martial"].append({
                "name": a.get("name"), "function": _short_text(a.get("function"), 90),
                "cost": _short_text(costs[0].get("desc") if costs else "", 60) if costs else "",
                "risk": _short_text(risks[0].get("effect") if risks else "", 60) if risks else "",
            })
    if ctx["arts"]:
        for e in _iter_named(ctx["arts"].get("entries"), 8):
            abilities["arts"].append({
                "name": e.get("name"), "function": _short_text(e.get("function"), 80),
                "conditions": _short_text(e.get("conditions"), 60), "costs": _short_text(e.get("costs"), 60),
            })
    if ctx["manual"]:
        abilities["manuals"] = [str(x.get("title") or x.get("name") or "") for x in _iter_named(ctx["manual"].get("manuals") or ctx["manual"].get("items"), 8)]
    if ctx.get("capabilities"):
        for u in _iter_named(ctx["capabilities"].get("units"), 10):
            f = u.get("facets") or {}
            abilities["capabilities"].append({
                "name": u.get("title") or u.get("name"), "type": u.get("type") or "",
                "confidence": u.get("confidence") or "",
                "cost": _short_text(f.get("cost") or f.get("limit") or "", 70),
            })
    enemy_brief: Dict[str, Any] = {"available": bool(ctx.get("enemy")), "candidates": []}
    if ctx.get("enemy"):
        for c in _iter_named(ctx["enemy"].get("candidates"), 8):
            enemy_brief["candidates"].append({
                "name": c.get("name"), "type": c.get("type_hint") or "",
                "confidence": c.get("confidence") or "", "mentions": c.get("mentions") or 0,
            })

    systems_brief: Dict[str, Any] = {"available": bool(ctx["systems"]), "weapons": [], "accessories": [], "currencies": []}
    if ctx["systems"]:
        for key in ("weapons", "accessories", "currencies"):
            systems_brief[key] = [str(x.get("name")) for x in _iter_named(ctx["systems"].get(key), 8)]

    econ_brief: Dict[str, Any] = {"available": bool(ctx.get("economy")), "prices": [], "incomes": [], "purchasing_power": [], "debts": []}
    if ctx.get("economy"):
        ec = ctx["economy"] or {}
        for p in [x for x in (ec.get("prices") or []) if isinstance(x, dict)][:12]:
            econ_brief["prices"].append({
                "name": p.get("name"), "category": p.get("category"), "value": p.get("value"),
                "min": p.get("min"), "max": p.get("max"), "unit": p.get("unit"), "count": p.get("count"),
                "confidence": p.get("confidence"),
            })
        for p in [x for x in (ec.get("incomes") or []) if isinstance(x, dict)][:6]:
            econ_brief["incomes"].append({
                "name": p.get("name"), "value": p.get("value"), "min": p.get("min"), "max": p.get("max"),
                "unit": p.get("unit"), "count": p.get("count"),
            })
        econ_brief["purchasing_power"] = [str(x.get("text") or "") for x in (ec.get("purchasing_power") or []) if isinstance(x, dict) and x.get("text")][:4]
        for d in [x for x in (ec.get("debts") or []) if isinstance(x, dict)][:6]:
            econ_brief["debts"].append({
                "chapter": d.get("chapter"), "direction": d.get("direction"), "value": d.get("value"),
                "unit": d.get("unit"), "sentence": _short_text(d.get("sentence"), 50),
            })

    combat_brief: Dict[str, Any] = {"available": bool(ctx.get("combat")), "patterns": [], "metrics": {},
                                     "examples": [], "anti_patterns": [], "note": ""}
    if ctx.get("combat"):
        cb = ctx["combat"] or {}
        for p in [x for x in (cb.get("patterns") or []) if isinstance(x, dict)][:6]:
            seqs = [str(x.get("label") or "") for x in (p.get("common_beat_sequences") or [])[:2]]
            combat_brief["patterns"].append({
                "type": p.get("type"), "name": p.get("name"), "scene_count": p.get("scene_count"),
                "avg_chars": p.get("avg_chars"), "avg_score": p.get("avg_score"),
                "beats": seqs, "actions": list((p.get("top_action_types") or {}).keys())[:4],
                "outcomes": list((p.get("outcomes") or {}).keys())[:3],
                "flags": dict(list((p.get("flag_counts") or {}).items())[:3]),
            })
        cmet = cb.get("metrics") or {}
        for k in ("scene_chars", "sentence_len_mean", "short_sentence_ratio", "dialogue_ratio",
                  "action_density", "impact_density", "space_density", "cost_density", "beat_coverage"):
            q = cmet.get(k) or {}
            combat_brief["metrics"][k] = {"p50": q.get("p50"), "p25": q.get("p25"), "p75": q.get("p75")}
        for sc in sorted([x for x in (cb.get("scenes") or []) if isinstance(x, dict)],
                         key=lambda x: (-float(x.get("score") or 0), -int(x.get("chars") or 0)))[:4]:
            combat_brief["examples"].append({
                "id": sc.get("id"), "chapter": sc.get("chapter"), "type_name": sc.get("type_name"),
                "outcome": (sc.get("outcome") or {}).get("label") or "",
                "beats": [x.get("label") for x in (sc.get("beats") or [])][:5],
                "flags": [f.get("id") for f in (sc.get("flags") or []) if isinstance(f, dict)],
                "quote": _short_text((sc.get("key_sentences") or [{}])[0].get("text"), 40) if sc.get("key_sentences") else "",
            })
        combat_brief["anti_patterns"] = [{"id": k, "count": v} for k, v in (cb.get("summary", {}).get("flag_counts") or {}).items()]
        combat_brief["note"] = "打斗场景自动拆解为写前参考；自动反例与拍点需人工复核，禁止照搬原书专名与原文句子。"

    timeline_brief: Dict[str, Any] = {"available": bool(ctx["timeline"]), "phases": [], "world_history": []}
    if ctx["timeline"]:
        for p in _iter_named(ctx["timeline"].get("phases"), 10):
            rel = p.get("relation_from_prev") if isinstance(p.get("relation_from_prev"), dict) else {}
            timeline_brief["phases"].append({
                "name": p.get("name") or p.get("id"),
                "range": f"{p.get('chapter_start')}–{p.get('chapter_end')}",
                "driver": _short_text(p.get("core_driver"), 40),
                "relation": rel.get("label") or "",
                "changes": [str(x) for x in (p.get("key_changes") or [])[:2]],
            })
        for h in [x for x in (ctx["timeline"].get("world_history") or []) if isinstance(x, dict)][:8]:
            timeline_brief["world_history"].append({
                "time_label": h.get("time_label") or "时间未明",
                "era_band": h.get("era_band") or "时间未明",
                "revealed_at_chapter": h.get("revealed_at_chapter"),
                "event": _short_text(h.get("event"), 80),
            })

    ht_brief: Dict[str, Any] = {"available": bool(ctx.get("human_texture")), "techniques": [], "scenes": [], "counterexamples": [], "samples": [], "address_terms": [], "time_words": []}
    if ctx.get("human_texture"):
        ht = ctx["human_texture"] or {}
        ht_brief["techniques"] = [
            {"id": t.get("id"), "name": t.get("name"), "hits": t.get("hits"), "weight": t.get("weight")}
            for t in (ht.get("techniques") or []) if isinstance(t, dict) and int(t.get("hits") or 0) > 0
        ][:9]
        ht_brief["scenes"] = [
            {"id": sc.get("id"), "name": sc.get("name"), "hits": sc.get("hits")}
            for sc in (ht.get("scenes") or []) if isinstance(sc, dict) and int(sc.get("hits") or 0) > 0
        ][:6]
        ht_brief["counterexamples"] = [
            {"id": c.get("id"), "name": c.get("name"), "hits": c.get("hits"), "patterns": list(c.get("patterns") or [])[:8]}
            for c in (ht.get("counterexamples") or []) if isinstance(c, dict) and (int(c.get("hits") or 0) > 0 or c.get("auto_added"))
        ][:8]
        ht_brief["samples"] = [
            {"chapter_no": x.get("chapter_no"), "quote": _short_text(x.get("quote"), 30),
             "technique_name": x.get("technique_name"), "scene_name": x.get("scene_name")}
            for x in (ht.get("samples") or []) if isinstance(x, dict)
        ][:6]
        l1 = ht.get("l1_pack") if isinstance(ht.get("l1_pack"), dict) else {}
        ht_brief["address_terms"] = [str(x) for x in (l1.get("address_terms") or [])][:16]
        ht_brief["time_words"] = [str(x) for x in (l1.get("time_words") or [])][:16]

    modules = {k: bool(v) for k, v in ctx.items() if k != "gate"}
    modules["gate"] = bool(ctx.get("gate"))
    modules["imitation"] = bool(imitation_pack.get("available"))
    brief: Dict[str, Any] = {
        "schema_version": "1.0", "version": VERSION, "generated_at": _now(),
        "topic": coach.get("topic") or "", "genre": coach.get("genre") or {},
        "style_params": style_params,
        "imitation": imitation_pack,
        "characters": characters,
        "plot": plot_brief, "timeline": timeline_brief, "human_texture": ht_brief,
        "world": world_brief, "identity": identity_brief,
        "abilities": abilities, "systems": systems_brief, "economy": econ_brief, "combat": combat_brief, "enemy": enemy_brief, "gate": ctx.get("gate"),
        "modules": modules,
        "disclaimer": "本一页版是写前约束包：来自各拆解模块的原文线索与人工卡汇总；模块缺失时自动跳过，不阻塞陪练；所有自动项仍需人工复核。",
    }
    return brief


def render_write_brief_md(brief: Dict[str, Any]) -> str:
    L = [
        "# 仿写写前约束包（coach write-brief）", "",
        f"> 生成：{brief.get('generated_at')} ｜ 主题：{brief.get('topic') or '待定'} ｜ 题材：{(brief.get('genre') or {}).get('name') or '—'}", "",
        f"> {brief.get('disclaimer')}", "",
        "## 1. 七参数目标区间（来自 spec/style-spec.json）", "",
    ]
    for p in brief.get("style_params") or []:
        tg = "；".join(f"{t['label']} {t['target']}" for t in p.get("targets") or [])
        L.append(f"- **{p.get('name')}**：{tg or p.get('assertion')}")
    L += ["", "## 1.5 仿写桥接包（v3.28：叙述者约束 / 章节施工模板 / 换风格动刀清单）", ""]
    imp = brief.get("imitation") or {}
    if imp.get("available"):
        nar = imp.get("narrator") or {}
        cod = imp.get("coding") or {}
        sg = imp.get("style_gap") or {}
        if nar.get("available"):
            L.append("**叙述者写前约束**")
            L += [f"- {x}" for x in (nar.get("constraints") or [])[:18]]
        if cod.get("available"):
            L.append("**章节施工模板**")
            L += [f"- {x}" for x in (cod.get("rules") or [])[:10]]
        if sg.get("available"):
            L.append("**换风格动刀清单（只动主攻 1–2 层）**")
            L += [f"- {x}" for x in (sg.get("rules") or [])[:10]]
        for w in (imp.get("warnings") or [])[:4]:
            L.append(f"- ⚠️ {w}")
    else:
        L.append("- 未生成 imitation-pack（跳过）；先跑 `deep_dive.py imitation build <项目>`。")
    L += ["", "## 2. 出场角色与声线/OOC 禁区（characters + performance）", ""]
    if brief.get("characters"):
        for c in brief["characters"]:
            L.append(f"- **{c['name']}**（{c.get('tier') or '—'}）｜{c.get('identity') or '身份未明'}")
            if c.get("voice_lines"):
                L.append("  - 声线样本：" + " / ".join(f"「{x}」" for x in c["voice_lines"]))
            if c.get("address_terms"):
                L.append("  - 称呼词：" + "、".join(c["address_terms"]))
            if c.get("tics"):
                L.append(f"  - 口癖/语气：{c['tics']}")
            if c.get("forbidden_phrases"):
                L.append("  - 禁用句/OOC 禁区：" + "；".join(c["forbidden_phrases"]))
            if c.get("costume_stages"):
                L.append("  - 服化道阶段：" + " → ".join(c["costume_stages"]) + (f"｜信物：{c['signature_item']}" if c.get("signature_item") else ""))
    else:
        L.append("- 未找到 characters.json（跳过）")
    L += ["", "## 3. 剧情弧与未回收伏笔（plot）", ""]
    if brief["plot"].get("available"):
        for a in brief["plot"].get("arcs") or []:
            L.append(f"- 近期剧情弧：**{a.get('name')}**（{a.get('range')}）：{a.get('summary')}")
        for th in brief["plot"].get("open_threads") or []:
            L.append(f"- 未回收伏笔 [{th.get('id')}] 第{th.get('setup_chapter')}章：{th.get('title')}（{th.get('status')}）｜关键词：{'、'.join(th.get('keywords') or []) or '无'}")
    else:
        L.append("- 未找到 plot/plot-map.json（跳过）")
    L += ["", "## 3.5 全局时间线与世界历史（timeline）", ""]
    if (brief.get("timeline") or {}).get("available"):
        for p in (brief["timeline"].get("phases") or []):
            L.append(f"- 阶段：**{p.get('name')}**（{p.get('range')}章）｜驱动：{p.get('driver') or '—'}｜来自上一阶段：{p.get('relation') or '—'}")
            for ch in (p.get("changes") or [])[:1]:
                L.append(f"  - 关键变化：{ch}")
        for h in (brief["timeline"].get("world_history") or [])[:9]:
            L.append(f"- 世界历史：{h.get('time_label')}（{h.get('era_band')}，首次揭示第{h.get('revealed_at_chapter')}章）｜{h.get('event')}")
        L.append("- 写前口径：世界历史只在对应揭示章之后使用；不能把后期才揭示的背景提前说死。")
    else:
        L.append("- 未找到 timeline/timeline-map.json（跳过）")
    L += ["", "## 3.6 人情味手法与反例（human_texture）", ""]
    if (brief.get("human_texture") or {}).get("available"):
        ht = brief["human_texture"]
        for t in ht.get("techniques") or []:
            L.append(f"- 手法：**{t.get('name')}**（{t.get('id')}，命中 {t.get('hits')}，权重 {t.get('weight')}）")
        for c in ht.get("counterexamples") or []:
            L.append(f"- 反例避坑：**{c.get('name')}**（命中 {c.get('hits')}）｜高频：{'、'.join(c.get('patterns') or []) or '见 L0 反例词表'}")
        if ht.get("address_terms"):
            L.append("- 题材称谓参考：" + "、".join(ht["address_terms"]))
        for x in ht.get("samples") or []:
            L.append(f"- 样例（第{x.get('chapter_no')}章｜{x.get('technique_name')}×{x.get('scene_name')}）：「{x.get('quote')}」")
        L.append("- 写前口径：用动作/物件/停顿演出来，少贴情绪标签、少总结升华；动作与留白必须带情绪触发。")
    else:
        L.append("- 未找到 human-texture/human-texture-map.json（跳过）")
    L += ["", "## 4. 世界与势力（world）", ""]
    if brief["world"].get("available"):
        L.append("- 主要地点：" + "、".join(brief["world"].get("places") or []) or "—")
        L.append("- 主要势力：" + "、".join(brief["world"].get("factions") or []) or "—")
    else:
        L.append("- 未找到 world/world-map.json（跳过）")
    L += ["", "## 5. 设定模式·种族·阶层·服化道（identity）", ""]
    if brief["identity"].get("available"):
        L.append(f"- 设定模式：**{brief['identity'].get('setting_mode') or '—'}**")
        L.append("- 种族/类别：" + "、".join(brief["identity"].get("species") or []) or "—")
        for ld in brief["identity"].get("ladders") or []:
            L.append(f"- 组织阶梯：**{ld['name']}**：{ld['levels'] or '层级未填'}")
        for c in brief["identity"].get("costumes") or []:
            L.append(f"- 服装阶段：{c['name']}：" + " → ".join(c["stages"]) + (f"（信物 {c['signature_item']}）" if c.get("signature_item") else ""))
    else:
        L.append("- 未找到 identity/identity-map.json（跳过）")
    L += ["", "## 6. 能力与代价约束（martial + arts + manual）", ""]
    if brief["abilities"].get("available"):
        for a in brief["abilities"].get("martial") or []:
            bits = [a.get("function") or ""]
            if a.get("cost"):
                bits.append("代价：" + a["cost"])
            if a.get("risk"):
                bits.append("风险：" + a["risk"])
            L.append(f"- 武学 **{a['name']}**：" + "；".join(x for x in bits if x))
        for a in brief["abilities"].get("arts") or []:
            L.append(f"- 百艺 **{a['name']}**：{a.get('function') or ''}" + (f"｜条件：{a['conditions']}" if a.get("conditions") else "") + (f"｜代价：{a['costs']}" if a.get("costs") else ""))
        if brief["abilities"].get("manuals"):
            L.append("- 秘籍：" + "、".join(brief["abilities"]["manuals"]))
        if brief["abilities"].get("capabilities"):
            L.append("- 能力单元 v2（自动线索，需回原文核代价/门槛）：" + "；".join(
                f"{c.get('name')}（{c.get('type') or '—'}，{c.get('confidence') or '—'}）" for c in brief["abilities"]["capabilities"]))
    else:
        L.append("- 未找到武学/百艺/秘籍模块（跳过）")
    L += ["", "## 7. 装备与货币（systems）", ""]
    if brief["systems"].get("available"):
        for key, lab in (("weapons", "武器"), ("accessories", "饰品"), ("currencies", "货币/载体")):
            if brief["systems"].get(key):
                L.append(f"- {lab}：" + "、".join(brief["systems"][key]))
    else:
        L.append("- 未找到 systems/system-map.json（跳过）")
    L += ["", "## 7.5 物价与交易（economy，自动线索）", ""]
    if (brief.get("economy") or {}).get("available"):
        ec = brief["economy"]
        for p in ec.get("prices") or []:
            val = p.get("value")
            lo, hi = p.get("min", val), p.get("max", val)
            rng = f"{val}" if lo == hi else f"{lo}~{hi}（中位 {val}）"
            L.append(f"- 价格：**{p.get('name')}**（{p.get('category') or 'other'}）约 {rng}{p.get('unit') or ''}（x{p.get('count', 0)}，{p.get('confidence') or '—'}）")
        for p in ec.get("incomes") or []:
            L.append(f"- 收入/工价：**{p.get('name')}** 约 {p.get('value')}{p.get('unit') or ''}（x{p.get('count', 0)}）")
        for x in ec.get("purchasing_power") or []:
            L.append(f"- 购买力估算：{x}")
        for d in ec.get("debts") or []:
            L.append(f"- 债务线索（第{d.get('chapter')}章，{d.get('direction')}）：{d.get('value')}{d.get('unit') or ''}｜{d.get('sentence')}")
        L.append("- 写前口径：金额、欠账、工价必须与账本/流水对得上；自动价格是候选，成交前先核对原文与人工卡。")
    else:
        L.append("- 未找到 economy/economy-map.json（跳过）")
    L += ["", "## 7.6 打斗场景（combat，自动线索）", ""]
    if (brief.get("combat") or {}).get("available"):
        cb = brief["combat"]
        for p in cb.get("patterns") or []:
            L.append(
                f"- 类型模板：**{p.get('name')}**（{p.get('scene_count')} 场，均 {p.get('avg_chars')} 字）"
                f"｜常见节拍：{' / '.join(p.get('beats') or []) or '未识别'}"
                f"｜动作：{'、'.join(p.get('actions') or []) or '未分类'}"
                f"｜结局：{'、'.join(p.get('outcomes') or []) or '未明'}"
            )
        m = cb.get("metrics") or {}
        if m:
            L.append(
                "- 节奏基准（P50）："
                f"场景字数 {m.get('scene_chars', {}).get('p50', 0)}｜句均长 {m.get('sentence_len_mean', {}).get('p50', 0)}"
                f"｜短句占比 {m.get('short_sentence_ratio', {}).get('p50', 0)}｜对白占比 {m.get('dialogue_ratio', {}).get('p50', 0)}"
                f"｜动作密度 {m.get('action_density', {}).get('p50', 0)}｜受击密度 {m.get('impact_density', {}).get('p50', 0)}"
                f"｜空间密度 {m.get('space_density', {}).get('p50', 0)}"
            )
        if cb.get("anti_patterns"):
            L.append("- 本书高频反例（写时避开）：" + "；".join(f"{x.get('id')}×{x.get('count')}" for x in cb["anti_patterns"][:6]))
        for ex in cb.get("examples") or []:
            L.append(
                f"- 样例 {ex.get('id')}（第{ex.get('chapter')}章·{ex.get('type_name')}·{ex.get('outcome') or '未明'}）："
                f"节拍 {'→'.join([x for x in (ex.get('beats') or []) if x]) or '未识别'}｜「{ex.get('quote') or ''}」"
            )
        L.append("- 写前口径：打斗要交代空间/距离、动作链有结果、爆发有代价、收束有余波；可学节奏骨架，禁止照搬原书专名和原句。自动反例需人工复核。")
    else:
        L.append("- 未找到 combat/combat-map.json（跳过）")
    L += ["", "## 8. 敌方/对手候选（enemy_audit v2，自动线索）", ""]
    if brief.get("enemy", {}).get("available") and brief["enemy"].get("candidates"):
        L.append("- " + "；".join(f"{c['name']}（{c.get('type') or '—'} / {c.get('confidence') or '—'}）" for c in brief["enemy"]["candidates"]))
    else:
        L.append("- 未生成 enemies/candidates.json（跳过）")
    L += ["", "## 9. 最近门禁（gate）", ""]
    if brief.get("gate"):
        L.append(f"- 最近一次 gate.json：{brief['gate'].get('verdict')}（{brief['gate'].get('file')}）")
    else:
        L.append("- 暂无 gate.json（若写正式章节，提交前仍须跑 gate_audit.py）。")
    avail = [k for k, v in (brief.get("modules") or {}).items() if v]
    miss = [k for k, v in (brief.get("modules") or {}).items() if not v]
    L += ["", "## 10. 模块覆盖", "", f"- 已接入：{'、'.join(avail) or '无'}", f"- 未生成/跳过：{'、'.join(miss) or '无'}", ""]
    return "\n".join(L)


def write_write_brief(deep: Path, coach: Dict[str, Any]) -> Dict[str, Any]:
    brief = build_write_brief(str(deep), coach)
    cdir = deep / COACH_DIRNAME
    cdir.mkdir(parents=True, exist_ok=True)
    _write_json(cdir / "write-brief.json", brief)
    (cdir / "write-brief.md").write_text(render_write_brief_md(brief), encoding="utf-8")
    coach["brief"] = {
        "file": "coach/write-brief.md", "json": "coach/write-brief.json",
        "generated_at": brief["generated_at"],
        "modules": brief.get("modules", {}),
    }
    return brief


def _cross_module_checks(deep: Path, draft: str, stage: int, coach: Dict[str, Any]) -> List[Dict[str, Any]]:
    """写后跨模块检查：角色 OOC / 设定穿帮 / 能力与伏笔线索。

    自动规则只产“线索/提醒”，warn 计入需修改，不直接伪装成确定性结论。
    """
    ctx = _load_context(deep)
    checks: List[Dict[str, Any]] = []

    def add(module: str, severity: str, message: str, advice: str = "") -> None:
        checks.append({"module": module, "severity": severity, "message": message, "advice": advice})

    # 角色：characters + performance
    used_chars: List[Dict[str, Any]] = []
    for c in _iter_named((ctx["characters"] or {}).get("characters")):
        names = [str(c.get("name") or "")] + [str(a) for a in (c.get("aliases") or []) if a]
        if any(len(n) >= 2 and n in draft for n in names):
            used_chars.append(c)
    perf_map = {str(c.get("name")): c for c in (ctx["performance"] or {}).get("characters") or [] if isinstance(c, dict)}
    for c in used_chars[:8]:
        name = str(c.get("name"))
        pm = perf_map.get(name) or {}
        bl = pm.get("baseline") or {}
        forb = list(dict.fromkeys(list(bl.get("forbidden_phrases") or []) + list(pm.get("ooc_boundaries") or []) + list(bl.get("ooc_boundaries") or [])))
        hits = [x for x in forb if len(str(x)) >= 2 and str(x) in draft]
        if hits:
            add("performance", "warn", f"角色「{name}」触发禁用句/OOC 禁区：{'；'.join(hits[:4])}", f"按 performance-map 的基线改写「{name}」的台词/动作，别用原书禁用表达。")
        id_map = {str(x.get("name")): x for x in (ctx["identity"] or {}).get("characters") or [] if isinstance(x, dict)}
        idc = id_map.get(name)
        if idc and idc.get("signature_item") and idc.get("stages"):
            if str(idc["signature_item"]) not in draft:
                add("identity", "info", f"角色「{name}」的服化道信物「{idc['signature_item']}」未在试稿出现", "若不是该阶段刻意不戴，补一个动作/视觉锚点保持信物连续性。")

    # 设定模式穿帮：identity 的 setting_mode + 服装词
    if ctx["identity"]:
        mode = str(ctx["identity"].get("setting_mode") or "")
        anc = sum(draft.count(w) for w in _ANCIENT_CLOTHING)
        mod = sum(draft.count(w) for w in _MODERN_CLOTHING)
        if ("现代" in mode and "混合" not in mode and "仙侠" not in mode) and anc >= 2 and mod == 0:
            add("identity", "warn", f"设定模式为「{mode}」，试稿出现古风/修真服装词 {anc} 次且无现代词，疑似穿帮", "对照 identity-map 的 setting_mode/阶段卡统一服装；穿越混搭只留给有设定的角色。")
        elif ("仙侠" in mode or "古代" in mode) and "现代" not in mode and mod >= 2 and anc == 0:
            add("identity", "warn", f"设定模式为「{mode}」，试稿出现现代服装/器物词 {mod} 次且无古风词，疑似穿帮", "把现代物件换成符合设定模式的对应物，或明确这是穿越/混合设定。")

    # 能力：原书武学/百艺名称与代价提示
    if ctx["martial"]:
        for a in _iter_named(ctx["martial"].get("arts")):
            name = str(a.get("name") or "")
            if len(name) >= 2 and name in draft:
                costs = [x for x in (a.get("costs") or []) if isinstance(x, dict)]
                risks = [x for x in (a.get("risks") or []) if isinstance(x, dict)]
                if costs or risks:
                    add("martial", "info", f"试稿使用原书武学《{name}》：写前约束已列代价/风险，检查是否写成无代价", "按 martial-map 的代价/限制写清施展代价或后果，或换成新创功法。")
    if ctx["arts"]:
        for e in _iter_named(ctx["arts"].get("entries")):
            name = str(e.get("name") or "")
            if len(name) >= 3 and name in draft:
                add("arts", "info", f"试稿出现原书百艺《{name}》：异题阶段建议替换，原题阶段核对条件/代价", "按 arts-map 的 conditions/costs 核对，不写成无限使用。")

    # 人情味反例：命中反例短语时提醒改写
    if ctx.get("human_texture"):
        ht = ctx["human_texture"] or {}
        hh = []
        for c in ht.get("counterexamples") or []:
            if not isinstance(c, dict):
                continue
            for pat in c.get("patterns") or []:
                if str(pat) and str(pat) in draft:
                    hh.append((str(c.get("name") or ""), str(pat)))
        if hh:
            add("human_texture", "warn", f"试稿命中人情味反例：{'；'.join(f'{n}（{p}）' for n, p in hh[:5])}",
                "按 human-texture-brief 改成可拍动作/物件/停顿承载情绪，删掉情绪说明书与总结升华。")

    # 伏笔关键词：命中未回收伏笔时提醒不要提前写死回收
    if ctx.get("timeline"):
        tl_hist = [x for x in _iter_named((ctx["timeline"] or {}).get("world_history")) if isinstance(x, dict)]
        era_hits = re.findall(r"[^，。；！？\n]{0,8}(?:年前|上古|远古|太古|洪荒|远古时代|纪元)[^，。；！？\n]{0,10}", draft or "")
        if era_hits and tl_hist:
            add("timeline", "info", f"试稿出现时代/距今年份线索「{_short_text(era_hits[0], 26)}」；对照 timeline-brief 的世界历史揭示章节，确认未提前说死。", "写前核对时间线：该历史是否已到首次揭示章之后。")
        elif era_hits and not tl_hist:
            add("timeline", "info", f"试稿出现时代/距今年份线索「{_short_text(era_hits[0], 26)}」，但 timeline 未抽到世界历史证据；需人工复核是否设定冲突。", "补人工卡或回原文核对时代设定。")

    if ctx["plot"]:
        open_threads = [x for x in _iter_named(ctx["plot"].get("threads")) if str(x.get("status") or "") not in ("已回收", "弃线") and not x.get("payoff_chapter")]
        for th in open_threads[:200]:
            kws = [str(k) for k in (th.get("keywords") or []) if len(str(k)) >= 2]
            hit = [k for k in kws if k in draft]
            if hit:
                add("plot", "info", f"试稿命中未回收伏笔[{th.get('id')}]关键词：{'、'.join(hit[:3])}（第{th.get('setup_chapter')}章埋设）", "确认没有提前把这条伏笔写成已回收/说死答案。")
                break

    # 原书装备名（systems）：异题阶段给出软提醒
    if ctx["systems"]:
        for key, lab in (("weapons", "武器"), ("accessories", "饰品"), ("currencies", "货币")):
            for x in _iter_named(ctx["systems"].get(key)):
                name = str(x.get("name") or "")
                if len(name) >= 3 and name in draft and float(x.get("mentions") or 0) >= 3:
                    sev = "warn" if stage == 2 else "info"
                    add("systems", sev, f"试稿出现原书{lab}名「{name}」", "异题阶段替换为原创名；原题阶段确认设定/归属一致。")
                    break

    # 最近门禁结果仅作上下文提示
    if ctx.get("gate"):
        verdict = str(ctx["gate"].get("verdict") or "")
        if any(k in verdict.upper() for k in ("FAIL", "PENDING")):
            add("gate", "info", f"最近一次章节门禁为 {verdict}（属于正式章节审计，不是本次试稿结论）", "正式提交前重跑 gate_audit.py 并补齐 consistency.json。")
    # 敌方候选与能力单元（v3.12）：只提示试稿触达，不把自动候选当定论
    for c in (ctx.get("enemy") or {}).get("candidates", [])[:8] if isinstance(ctx.get("enemy"), dict) else []:
        nm = str((c or {}).get("name") or "").strip()
        if nm and nm in draft:
            add("enemies", "info", f"试稿出现敌方候选「{nm}」", "对照 enemies/candidates.json 确认动机/行为智商与是否 OOC，再决定是否沿用。")
    for u in (ctx.get("capabilities") or {}).get("units", [])[:8] if isinstance(ctx.get("capabilities"), dict) else []:
        nm = str((u or {}).get("title") or "").strip()
        if nm and nm in draft:
            add("manual", "info", f"试稿出现能力单元「{nm}」", "对照 manual-units.json 的证据/代价/门槛，缺字段写“原文未提及”。")
    # v3.28：拆解→仿写桥接验货（叙述者煽情度/禁忌、L4 区间、章末钩子、换风格硬指标）
    try:
        pack = ib.load_pack_if_any(str(deep)) or ib.assemble_pack(str(deep))
        if pack.get("available"):
            icheck = ib.check_draft(pack, draft)
            for c in icheck.get("checks") or []:
                stt = c.get("status")
                if stt not in ("warn", "info"):
                    continue
                add("imitation", "warn" if stt == "warn" else "info",
                    f"[{c.get('area')}] {c.get('message')}", c.get("advice") or "")
    except Exception as e:
        add("imitation", "info", f"仿写桥接检查跳过：{e}", "检查 imitation_bridge.py 与拆解 JSON 是否可读；不影响七参数检查。")
    return checks


def _stage_files(deep: Path, topic: str, avoid: List[Dict[str, Any]], rules: Dict[str, Any], spec: Dict[str, Any]) -> Dict[str, str]:
    topic_line = topic or "对标书同类冲突场景（由你自定：如救人/谈判/当众受辱后反击）"
    files: Dict[str, str] = {}
    for stg in STAGES:
        n = stg["id"]
        lines = [
            f"# 陪练阶段 {n} · {stg['name']} {stg['icon']}", "",
            f"> 深拆项目：`{deep}` ｜ 规格卡：`spec/style-spec.json` ｜ 题材：{spec.get('genre', {}).get('name', '')}", "",
            f"## 🎯 目标", "", stg["goal"], "",
            f"## 📝 本轮任务", "", f"**主题**：{topic_line}" if n == 1 else f"**主题**：{topic_line}（异题：换一个不同题材/场景，不得沿用原书专名）",
            "", stg["task"], "",
            f"## 📦 交付物", "", stg["deliverable"], "",
            f"## ✅ 过关标准", "", stg["pass_rule"], "",
            f"**阈值**：拟合分 ≥ {rules['pass_score']}；字数 ≥ {rules['min_chars']}；重合检测 LOW；异题阶段原书专名命中 0。", "",
            f"## 🛠️ 打回重写规则", "",
            "- 出现原书专名/原句/原情节序列：打回重写，不进入下一阶段。",
            "- 拟合分 < 55 或字数不足：打回重写；55–74：按逐项改写指令小修后复查。",
            "- 同一阶段最多重写 " + str(rules["max_rounds"]) + " 轮；每轮记录在 `coach-map.json`。", "",
            f"## 🚫 版权红线", "",
        ] + [f"- {x}" for x in rp.CORE_REDLINE] + [
            "", "## ▶️ 命令", "", f"```powershell",
            f"python -X utf8 \"<skill_dir>\\scripts\\deep_dive.py\" coach review \"{deep}\" --stage {n} --draft \"<试稿.txt>\"",
            "```", "",
        ]
        if n == 2:
            names = "、".join(e["name"] for e in avoid[:40]) or "（实体索引未生成，先运行 deep_dive.py index）"
            lines += ["## 🚷 原书专名避让（前 40）", "", names, ""]
        if n == 3:
            lines += ["## 📋 自查表模板", "", "见 `coach-selfcheck.template.md`；至少覆盖 4 个参数，填清试稿目标/实测/偏差/改动句。", ""]
        files[f"stage-{n}-{stg['key']}.md"] = "\n".join(lines) + "\n\n---\n\n" + rp.section_md("coach") + "\n"
    return files


def init_coach(deep_dir: str, topic: str = "", genre: str = "", thresholds_path: str = "",
               source: str = "", book_map_path: str = "") -> Dict[str, Any]:
    deep = Path(deep_dir).expanduser()
    if source:
        sp.build_spec(source, str(deep), book_map_path=book_map_path or "", genre=genre or "",
                      thresholds_path=thresholds_path or "")
    spec = sp.load_spec(str(deep))
    rules = _coach_cfg(deep, genre, thresholds_path)
    avoid = _collect_avoid_entities(deep)
    cdir = deep / COACH_DIRNAME
    cdir.mkdir(parents=True, exist_ok=True)

    stages_out: List[Dict[str, Any]] = []
    for stg in STAGES:
        s = dict(stg)
        s["prompt_file"] = f"coach/stage-{stg['id']}-{stg['key']}.md"
        stages_out.append(s)
    files = _stage_files(deep, topic, avoid, rules, spec)
    for fname, content in files.items():
        (cdir / fname).write_text(content, encoding="utf-8")
    (cdir / "coach-selfcheck.template.md").write_text(SELFCHECK_TEMPLATE, encoding="utf-8")

    rep: Dict[str, Any] = {
        "schema_version": "1.0", "version": VERSION, "generated_at": _now(),
        "deep_dir": str(deep), "topic": topic, "spec_path": str(deep / "spec" / "style-spec.json"),
        "source": spec.get("source", {}), "genre": {"id": rules["genre_id"], "name": rules["genre_name"]},
        "rules": rules, "avoid_entities": avoid,
        "stages": stages_out,
        "progress": {},
        "disclaimer": "陪练以七参数规格卡为验收线：拟合分只是试稿初筛，不代表文学质量；异题阶段专名命中与重合检测按自动规则，需人工复核。",
    }
    _write_json(cdir / "coach-map.json", rep)
    # v3.10：写前约束包（读取 characters/performance/plot/world/identity/martial/arts/systems）
    write_write_brief(deep, rep)
    # v3.28：若已有 v3.27 拆解产物，同步生成仿写桥接包
    try:
        _pack = ib.assemble_pack(str(deep))
        if _pack.get("available"):
            ib.write_pack(str(deep), _pack)
    except Exception:
        pass
    _write_json(cdir / "coach-map.json", rep)
    (cdir / "coach-brief.md").write_text(rp.inject_md(render_coach_md(rep), "coach"), encoding="utf-8")
    (cdir / "coach-prompt.md").write_text(render_coach_prompt(rep), encoding="utf-8")
    (cdir / "coach-map.html").write_text(render_coach_html(rep), encoding="utf-8")
    _write_json(cdir / "coach-card.template.json", {
        "stage": 1, "round": 1, "draft_file": "试稿.txt", "selfcheck_file": "",
        "fit_score": 0, "verdict": "待提交", "fixes": [], "notes": "",
    })
    return rep


def load_coach(deep: Path) -> Dict[str, Any]:
    p = Path(deep) / COACH_DIRNAME / "coach-map.json"
    if not p.exists():
        raise FileNotFoundError(f"找不到陪练配置：{p}；先运行 deep_dive.py coach init <deep-dive>")
    return _load_json(p)


def _score_checks(checks: List[Dict[str, Any]], line_penalty: float = 0.0) -> float:
    penalty = 0.0
    per: Dict[str, float] = {}
    for row in checks:
        if row.get("status") != "warn":
            continue
        p = row.get("param", "")
        w = 3.0 if row.get("volatile") else 6.0
        left = 12.0 - per.get(p, 0.0)
        add = min(w, max(0.0, left))
        per[p] = per.get(p, 0.0) + add
        penalty += add
    return max(0.0, min(100.0, round(100.0 - penalty - line_penalty, 1)))


def _find_entities(draft: str, avoid: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    hits: List[Dict[str, Any]] = []
    for e in avoid:
        name = str(e.get("name") or "")
        if len(name) >= 2 and name in draft:
            hits.append({"name": name, "type": e.get("type"), "count": draft.count(name)})
    return hits


def _overlap(draft: str, source: str) -> Optional[Dict[str, Any]]:
    if not source:
        return None
    p = Path(source)
    if not p.exists() or not p.is_file():
        return None
    try:
        res = orig.build_result(draft, [p], 10, 14)
        return {k: res.get(k) for k in ("verdict", "longest_match", "long_match_count", "short_match_count",
                                       "short_coverage", "long_coverage", "total_matches")}
    except Exception as e:
        return {"error": str(e)}


def review(deep_dir: str, stage: int, draft_path: str, round_no: int = 0, selfcheck_path: str = "",
           genre: str = "", thresholds_path: str = "") -> Dict[str, Any]:
    deep = Path(deep_dir).expanduser()
    coach = load_coach(deep)
    spec = sp.load_spec(str(deep))
    _cg = coach.get("genre")
    rules = _coach_cfg(deep, genre or (_cg.get("id") if isinstance(_cg, dict) else str(_cg or "")), thresholds_path)
    dp = Path(draft_path).expanduser()
    if not dp.exists():
        raise FileNotFoundError(f"找不到试稿：{dp}")
    draft = dp.read_text(encoding="utf-8")
    chars = sp.compute_metrics(draft)["summary"]["chars"]

    # 全稿参数对照
    checks = sp.compare_metrics(spec, sp.compute_metrics(draft))
    score = _score_checks(checks)
    # 300 字逐行验货（v3.28：自动附带仿写桥接检查）
    try:
        _pack = ib.load_pack_if_any(str(deep)) or ib.assemble_pack(str(deep))
    except Exception:
        _pack = {}
    sample_rep = sp.verify_draft(spec, draft, chars=rules["sample_chars"],
                                 title=f"第{stage}阶段试稿 · 300字验货",
                                 imitation=_pack if _pack.get("available") else None)
    # 原文重合
    _cs = coach.get("source")
    _src_path = _cs.get("path", "") if isinstance(_cs, dict) else str((spec.get("source") or {}).get("path") or "")
    overlap = _overlap(draft, _src_path)
    # 原书专名
    entity_hits = _find_entities(draft, coach.get("avoid_entities") or [])

    hard_fails: List[str] = []
    soft_fails: List[str] = []
    orders: List[str] = []

    # 字数
    if chars < rules["min_chars"]:
        hard_fails.append(f"字数不足：{chars} < {rules['min_chars']}")
        orders.append(f"把试稿补到至少 {rules['min_chars']} 字（建议 800–1200 字），补的是动作/冲突/后果，不是说明。")
    # 参数分
    if score < rules["revise_score"]:
        hard_fails.append(f"七参数拟合分 {score} < {rules['revise_score']}")
    elif score < rules["pass_score"]:
        soft_fails.append(f"七参数拟合分 {score} < {rules['pass_score']}")
    for row in checks:
        if row.get("status") != "warn":
            continue
        tgt = row.get("target") or {}
        lo, hi = tgt.get("min"), tgt.get("max")
        direction = "low" if row.get("value", 0) < (lo if lo is not None else -1e9) else "high"
        val_s = sp._fmt_metric(row["metric"], row.get("value"))
        if row["metric"].endswith("_ratio"):
            lo_s, hi_s = sp._fmt_metric(row["metric"], lo), sp._fmt_metric(row["metric"], hi)
        else:
            lo_s, hi_s = lo, hi
        orders.append(f"[{row['param_name']}] {row['label']}：当前 {val_s}，目标 {lo_s}–{hi_s} → {sp._fix_advice(row['metric'], direction)}")
    # 重合
    if overlap and overlap.get("verdict") == "HIGH":
        hard_fails.append(f"与对标原文重合 HIGH（最长 {overlap.get('longest_match')} 字）")
        orders.append("重合 HIGH：标出的连续重合片段全部重写，换成自己的动作/对白/细节；保留功能，不保留句子。")
    elif overlap and overlap.get("verdict") == "MEDIUM":
        soft_fails.append(f"与对标原文重合 MEDIUM（最长 {overlap.get('longest_match')} 字）")
        orders.append("重合 MEDIUM：回看重合片段，能换表达就换，别只改几个同义词。")
    # 原书专名
    if stage == 2 and entity_hits:
        hard_fails.append(f"异题移植出现原书专名 {len(entity_hits)} 个")
        orders.append("替换原书专名：" + "、".join(h["name"] for h in entity_hits[:12]) + "（连身份关系/地标功能一起换，别只改名）")
    elif entity_hits:
        soft_fails.append(f"出现原书专名 {len(entity_hits)} 个（同题阶段可接受少量，但建议替换）")
    # 第三阶段自查表
    if stage == 3:
        if not selfcheck_path or not Path(selfcheck_path).expanduser().exists():
            soft_fails.append("缺少七参数自查表（--selfcheck）")
            orders.append("补 `coach-selfcheck.template.md`：至少覆盖 4 个参数，写清目标/实测/偏差/改动句。")
        else:
            sctext = Path(selfcheck_path).expanduser().read_text(encoding="utf-8")
            covered = [n for n in PARAM_NAMES if n in sctext]
            if len(covered) < 4:
                soft_fails.append(f"自查表只覆盖 {len(covered)}/7 个参数（至少 4 个）")
                orders.append("自查表补齐七参数中的至少 4 项：目标值、实测值、偏差、对应改动句。")

    # v3.10：跨模块写后检查（角色/设定/能力/伏笔/装备；warn 计入需修改，info 只提示）
    module_checks = _cross_module_checks(deep, draft, stage, coach)
    for mchk in module_checks:
        if mchk.get("severity") == "warn":
            soft_fails.append(f"[跨模块·{mchk.get('module')}] {mchk.get('message')}")
            if mchk.get("advice") and mchk["advice"] not in orders:
                orders.append(mchk["advice"])
    module_warn_count = sum(1 for x in module_checks if x.get("severity") == "warn")

    if hard_fails:
        verdict = "打回重写"
    elif soft_fails:
        verdict = "需修改"
    else:
        verdict = "通过"

    # 轮次
    if round_no <= 0:
        existing = (coach.get("progress") or {}).get(str(stage), {})
        round_no = int(existing.get("rounds") or 0) + 1
    review_rel = f"coach/reviews/stage-{stage}-round-{round_no}.json"
    rep: Dict[str, Any] = {
        "schema_version": "1.0", "version": VERSION, "generated_at": _now(),
        "stage": stage, "stage_name": next((x["name"] for x in STAGES if x["id"] == stage), str(stage)),
        "round": round_no, "draft": str(dp), "draft_chars": chars,
        "verdict": verdict, "fit_score": score, "hard_fails": hard_fails, "soft_fails": soft_fails,
        "rewrite_orders": orders, "entity_hits": entity_hits, "overlap": overlap,
        "metric_checks": checks, "sample_verify": sample_rep,
        "module_checks": module_checks, "module_warn_count": module_warn_count,
        "rules": rules,
        "policy": rp.policy_data("coach"),
        "notes": [
            "拟合分来自七参数与规格卡目标区间的偏差扣分，不是文学质量分。",
            "300 字逐行验货是初筛；正式提交前仍跑 gate_audit.py 与 originality.py。",
            "跨模块检查读取 characters/performance/plot/identity/martial/arts/world/systems 的线索，warn 计入需修改，info 只作提醒；自动项需人工复核。",
            "verdict=打回重写/需修改 时按 rewrite_orders 改完再跑 coach review；--strict 非通过返回 2。",
        ],
    }
    rdir = deep / COACH_DIRNAME / "reviews"
    rdir.mkdir(parents=True, exist_ok=True)
    stem = f"stage-{stage}-round-{round_no}"
    _write_json(rdir / f"{stem}.json", rep)
    (rdir / f"{stem}.md").write_text(rp.inject_md(render_review_md(rep), "coach"), encoding="utf-8")
    (rdir / f"{stem}.html").write_text(render_review_html(rep), encoding="utf-8")

    # 更新进度
    prog = coach.setdefault("progress", {})
    sid = str(stage)
    old = prog.get(sid, {}) if isinstance(prog.get(sid), dict) else {}
    best = max(float(old.get("best_score") or 0), score)
    prog[sid] = {
        "stage_name": rep["stage_name"], "rounds": max(int(old.get("rounds") or 0), round_no),
        "last_round": round_no, "last_verdict": verdict, "last_score": score, "best_score": best,
        "last_review": review_rel, "cross_warning_count": module_warn_count,
        "history": list(old.get("history") or []) + [{"round": round_no, "verdict": verdict, "score": score,
                                                       "review": review_rel, "cross_warnings": module_warn_count}],
    }
    _write_json(deep / COACH_DIRNAME / "coach-map.json", coach)
    write_write_brief(deep, coach)
    _write_json(deep / COACH_DIRNAME / "coach-map.json", coach)
    (deep / COACH_DIRNAME / "coach-brief.md").write_text(rp.inject_md(render_coach_md(coach), "coach"), encoding="utf-8")
    (deep / COACH_DIRNAME / "coach-map.html").write_text(render_coach_html(coach), encoding="utf-8")
    return rep


def render_coach_md(rep: Dict[str, Any]) -> str:
    r = rep.get("rules", {})
    lines = [
        "# 仿写陪练三阶段（Coach）", "",
        f"> 版本：v{rep.get('version')} ｜ 生成：{rep.get('generated_at')} ｜ 题材：{rep.get('genre', {}).get('name')} ｜ 主题：{rep.get('topic') or '待定'}", "",
        f"**规则**：拟合分 ≥ {r.get('pass_score')} 通过；{r.get('revise_score')}–{r.get('pass_score')} 需修改；< {r.get('revise_score')} 打回重写；最低 {r.get('min_chars')} 字；每阶段最多 {r.get('max_rounds')} 轮。", "",
        f"**写前约束包**：`coach/write-brief.md` ｜ 生成：{(rep.get('brief') or {}).get('generated_at') or '未生成（运行 coach brief）'}", "",
        f"**已接入模块**：{'、'.join(k for k, v in ((rep.get('brief') or {}).get('modules') or {}).items() if v) or '仅 style-spec/entity-index'}", "",
    ]
    for stg in rep.get("stages", []):
        prog = (rep.get("progress") or {}).get(str(stg["id"]), {})
        lines += [
            f"## {stg.get('icon')} 阶段 {stg.get('id')} · {stg.get('name')}", "",
            f"- **目标**：{stg.get('goal')}", f"- **任务**：{stg.get('task')}",
            f"- **交付**：{stg.get('deliverable')}", f"- **过关**：{stg.get('pass_rule')}",
            f"- **提示词**：`{stg.get('prompt_file')}`",
            f"- **进度**：{prog.get('last_verdict') or '未提交'}（最高分 {prog.get('best_score', '—')}，已跑 {prog.get('rounds', 0)} 轮，跨模块提醒 {prog.get('cross_warning_count', 0)} 条）", "",
        ]
    lines += ["## 原书专名避让（异题移植用，前 40）", "",
              "、".join(e["name"] for e in (rep.get("avoid_entities") or [])[:40]) or "（未生成实体索引）", "",
              f"> {rep.get('disclaimer')}", ""]
    return "\n".join(lines)


def render_coach_prompt(rep: Dict[str, Any]) -> str:
    r = rep.get("rules", {})
    lines = [
        "# 仿写陪练总提示词（coach）", "",
        "你是写作陪练。按下面三阶段带学生练，不替他洗稿；每次只推进一个阶段，未过关不许进下一阶段。", "",
        f"## 规则", "",
        f"- 验收线：七参数规格卡 `spec/style-spec.json`；拟合分 ≥ {r.get('pass_score')} 通过，< {r.get('revise_score')} 打回重写。",
        f"- 每阶段至少 {r.get('min_chars')} 字，最多重写 {r.get('max_rounds')} 轮。",
        "- 不复制原句/原专名/原情节序列；引用原文 ≤30 字。",
        "- 打回时逐项列出：参数、当前值、目标值、具体改法；不要只说“重写”。", "",
    ]
    for stg in rep.get("stages", []):
        lines += [f"## 阶段 {stg['id']} · {stg['name']}", "", f"- 目标：{stg['goal']}", f"- 任务：{stg['task']}",
                  f"- 过关：{stg['pass_rule']}", f"- 详细任务书：`{stg['prompt_file']}`", ""]
    lines += ["## 每轮复盘固定格式", "", "1. 本轮结论：通过 / 需修改 / 打回重写", "2. 参数对照表：参数｜试稿值｜目标区间｜偏差｜改法",
              "3. 重合与专名检查结果", "4. 下一轮只改哪三件事", ""]
    return "\n".join(lines)


def _coach_css() -> str:
    return """
:root{--ink:#1f2933;--muted:#6b7280;--line:#d9d2c3;--paper:#fbf8f1;--card:#fffdf8;--accent:#7c4a2d;--gold:#a87932;--ok:#1f7a4d;--warn:#b45309;--bad:#b91c1c}
body{margin:0;background:var(--paper);color:var(--ink);font-family:"Noto Sans SC","Microsoft YaHei",system-ui,sans-serif;line-height:1.7}
.wrap{max-width:1080px;margin:0 auto;padding:22px 16px 56px}
header{background:linear-gradient(135deg,#2f241c,#5b3a26 55%,#7c4a2d);color:#fff8ea;border-radius:16px;padding:22px 24px}
header h1{margin:0 0 8px;font-size:26px}header p{margin:4px 0;color:#f3e6d3;font-size:13px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:12px;margin:14px 0}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 16px}
.card h3{margin:0 0 6px;font-size:17px;color:#4b2f1c}.card p{margin:4px 0;font-size:13px}
.pill{display:inline-block;font-size:11.5px;border-radius:999px;padding:2px 9px;font-weight:700}
.pill.ok{background:#e8f5ee;color:var(--ok)}.pill.warn{background:#fff1dc;color:var(--warn)}.pill.bad{background:#fdeaea;color:var(--bad)}
section{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 18px;margin:14px 0}
h2{font-size:18px;color:#4b2f1c;margin:4px 0 10px}.scroll{overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:13px}
th,td{border-bottom:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}th{background:#f6f3ec;color:#5a4634}
td.ok{color:var(--ok)}td.warn{color:var(--warn)}td.bad{color:var(--bad)}
.big{font-size:28px;font-weight:800;color:var(--accent)}.muted{color:var(--muted);font-size:12.5px}
ol,ul{margin:6px 0;padding-left:20px}.back{position:fixed;right:18px;bottom:18px;border:1px solid var(--line);background:var(--card);border-radius:999px;padding:8px 14px;cursor:pointer}
footer{font-size:12px;color:var(--muted);margin-top:18px}
"""


def _coach_page(title: str, body: str, back_href: str = "../index.html") -> str:
    html = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"/><meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>{_esc(title)}</title><style>{_coach_css()}</style></head><body><div class="wrap">
{body}
<footer>novel-style-forge · coach v{VERSION} ｜ 自包含 HTML5，无外部依赖 ｜ <a href="{_esc(back_href)}">返回项目总入口</a></footer>
<button class="back" onclick="window.scrollTo({{top:0,behavior:'smooth'}})">↑ 回到顶部</button></div></body></html>"""
    try:
        html = rp.inject_html(html, "coach")
    except Exception:
        pass
    return html


def render_coach_html(rep: Dict[str, Any]) -> str:
    r = rep.get("rules", {})
    cards = []
    for stg in rep.get("stages", []):
        prog = (rep.get("progress") or {}).get(str(stg["id"]), {})
        verdict = prog.get("last_verdict") or "未提交"
        cls = "ok" if verdict == "通过" else ("bad" if verdict == "打回重写" else ("warn" if verdict == "需修改" else "warn"))
        hist_rows = []
        hist_links = []
        for h in (prog.get("history") or []):
            rlink = str(h.get("review") or "").replace(".json", ".html")
            if rlink:
                hist_links.append(f"<a href='../{_esc(rlink)}'>第{_esc(h.get('round'))}轮</a>")
        cards.append(
            f"<div class='card'><h3>{_esc(stg.get('icon'))} 阶段 {_esc(stg.get('id'))} · {_esc(stg.get('name'))}</h3>"
            f"<p><b>目标</b>：{_esc(stg.get('goal'))}</p><p><b>任务</b>：{_esc(stg.get('task'))}</p>"
            f"<p><b>交付</b>：{_esc(stg.get('deliverable'))}</p><p><b>过关</b>：{_esc(stg.get('pass_rule'))}</p>"
            f"<p><span class='pill {cls}'>{_esc(verdict)}</span> 最高分 {_esc(prog.get('best_score', '—'))} · 已跑 {_esc(prog.get('rounds', 0))} 轮"
            f" · <a href='../{_esc(stg.get('prompt_file'))}'>任务书</a>"
            + ((" · 复盘：" + " / ".join(hist_links)) if hist_links else "") + "</p></div>"
        )

    # P2：评审历史趋势（内联 SVG，自包含）
    points: List[Dict[str, Any]] = []
    for sid in sorted((rep.get("progress") or {}).keys(), key=lambda x: int(x) if str(x).isdigit() else 99):
        pr = (rep.get("progress") or {}).get(sid) or {}
        for h in (pr.get("history") or []):
            points.append({"stage": sid, "round": h.get("round"), "score": float(h.get("score") or 0),
                           "verdict": h.get("verdict") or "", "review": str(h.get("review") or "").replace(".json", ".html")})
    if points:
        w, hgt, pad = 640, 150, 28
        n = len(points)
        def px(i: int) -> float:
            return pad + (w - 2 * pad) * (i / max(1, n - 1))
        def py(v: float) -> float:
            return hgt - pad - (hgt - 2 * pad) * max(0.0, min(100.0, v)) / 100.0
        line_pts = " ".join(f"{px(i):.1f},{py(p['score']):.1f}" for i, p in enumerate(points))
        circles = "".join(
            f"<circle cx='{px(i):.1f}' cy='{py(p['score']):.1f}' r='4' fill='#7c4a2d'><title>阶段{p['stage']} 第{p['round']}轮 {_esc(p['verdict'])} {p['score']:g}</title></circle>"
            f"<text x='{px(i):.1f}' y='{py(p['score']) - 9:.1f}' text-anchor='middle' font-size='10' fill='#5b3a26'>{p['score']:g}</text>"
            for i, p in enumerate(points)
        )
        grid = "".join(f"<line x1='{pad}' y1='{py(v):.1f}' x2='{w-pad}' y2='{py(v):.1f}' stroke='#e4dccb' stroke-width='1'/>" for v in (0, 50, 75, 100))
        labels = "".join(f"<text x='6' y='{py(v)+3:.1f}' font-size='9' fill='#6b7280'>{v}</text>" for v in (0, 50, 75, 100))
        trend_svg = (f"<div class='scroll'><svg viewBox='0 0 {w} {hgt}' width='100%' height='150' role='img' aria-label='评审分数趋势'>"
                     f"{grid}{labels}<polyline points='{line_pts}' fill='none' stroke='#7c4a2d' stroke-width='2'/>{circles}</svg></div>"
                     + "<p class='muted'>按轮次记录："
                     + " ｜ ".join(f"阶段{p['stage']}·第{p['round']}轮 {p['score']:g}（{p['verdict']}）" for p in points) + "</p>")
    else:
        trend_svg = "<p class='muted'>暂无评审记录。先读 <code>write-brief.md</code> 写一段，再用 <code>coach review</code> 提交第 1 轮。</p>"
    ents = "、".join(_esc(e["name"]) for e in (rep.get("avoid_entities") or [])[:40]) or "（未生成实体索引）"
    mods = (rep.get("brief") or {}).get("modules") or {}
    mod_links = [
        ("../characters/characters-map.html", "👤 人物"), ("../characters/performance-map.html", "🎭 演技/声线"),
        ("../plot/plot-map.html", "🧵 剧情伏笔"), ("../timeline/timeline.html", "🕰 全局时间线"), ("../human-texture/human-texture.html", "💗 人情味"), ("../world/world-map.html", "🗺️ 世界"),
        ("../identity/identity-map.html", "🧬 种族·服化道"), ("../martial/martial-map.html", "⚔️ 武学"),
        ("../arts/arts-map.html", "🏯 百艺"), ("../spec/style-spec.html", "📐 规格卡"),
    ]
    mod_html = " ".join(f"<a href='{u}'>{_esc(t)}</a>" for u, t in mod_links)
    mod_cov = "、".join(f"{k} {'✅' if v else '—'}" for k, v in mods.items()) or "尚未生成写前约束包"
    body = f"""
<header><h1>🎯 仿写陪练三阶段</h1><p>主题：{_esc(rep.get('topic') or '待定')} ｜ 题材：{_esc(rep.get('genre', {}).get('name'))} ｜ 生成：{_esc(rep.get('generated_at'))}</p>
<p>规则：拟合分 ≥ {_esc(r.get('pass_score'))} 通过；{_esc(r.get('revise_score'))}–{_esc(r.get('pass_score'))} 需修改；&lt; {_esc(r.get('revise_score'))} 打回重写 ｜ 最低 {_esc(r.get('min_chars'))} 字 ｜ 每阶段最多 {_esc(r.get('max_rounds'))} 轮</p>
<p>跨模块联动：{mod_html}</p></header>
<div class="cards">{''.join(cards)}</div>
<section><h2>📈 评审历史与评分趋势</h2>{trend_svg}</section>
<section><h2>📦 写前约束包（写前必读）</h2>
<p>已接入模块：{_esc(mod_cov)}</p>
<p><a href="write-brief.md"><b>📄 打开 write-brief.md</b></a> ｜ 生成：{_esc((rep.get('brief') or {}).get('generated_at') or '未生成')} ｜ 结构：七参数目标 + 角色声线/OOC + 剧情伏笔 + 全局时间线/世界历史 + 世界 + 种族服化道 + 武学百艺 + 装备 + 最近门禁</p>
<p class="muted">写前先读它；写后 review 会读取同一批模块做跨模块提示，warn 计入「需修改」，info 只作提醒。</p></section>
<section><h2>🚷 原书专名避让（异题移植用，前 40）</h2><p class="muted">{ents}</p></section>
<section><h2>▶️ 提交与复查</h2><pre style="white-space:pre-wrap;background:#f6f3ec;padding:10px;border-radius:8px;font-size:12.5px">deep_dive.py coach review "&lt;deep-dive&gt;" --stage 1 --draft "试稿.txt"
deep_dive.py spec verify "&lt;deep-dive&gt;" --draft "试稿.txt" --chars 300
deep_dive.py coach status "&lt;deep-dive&gt;"</pre>
<p class="muted">{_esc(rep.get('disclaimer'))}</p></section>
"""
    return _coach_page("仿写陪练三阶段", body)


def render_review_md(rep: Dict[str, Any]) -> str:
    lines = [
        f"# 陪练复盘 · 阶段 {rep.get('stage')} {rep.get('stage_name')} · 第 {rep.get('round')} 轮", "",
        f"> 试稿：{rep.get('draft')}（{rep.get('draft_chars')} 字）｜ 生成：{rep.get('generated_at')}", "",
        f"**结论：{rep.get('verdict')}** ｜ 七参数拟合分 {rep.get('fit_score')}/100", "",
    ]
    if rep.get("hard_fails") or rep.get("soft_fails"):
        lines += ["## 打回 / 修改原因", ""]
        lines += [f"- ❌ {x}" for x in rep.get("hard_fails", [])] + [f"- ⚠️ {x}" for x in rep.get("soft_fails", [])]
        lines.append("")
    if rep.get("rewrite_orders"):
        lines += ["## 逐项改写 / 打磨指令（按顺序看）", ""] + [f"{i}. {x}" for i, x in enumerate(rep["rewrite_orders"], 1)] + [""]
    lines += ["## 七参数对照", "", "| 参数 | 指标 | 试稿 | 源书基线 | 目标区间 | 结果 |", "|---|---|---|---|---|---|"]
    for r in rep.get("metric_checks", []):
        t = r.get("target") or {}
        lines.append(f"| {r.get('param_name')} | {r.get('label')} | {sp._fmt_metric(r.get('metric'), r.get('value'))} | "
                     f"{sp._fmt_metric(r.get('metric'), r.get('source_baseline'))} | {t.get('min')}–{t.get('max')} | "
                     f"{'✅' if r.get('status') == 'pass' else '⚠️'} |")
    ov = rep.get("overlap")
    if ov:
        lines += ["", "## 原文重合检查", "",
                  f"- 结果：{ov.get('verdict')} ｜ 最长连续重合 {ov.get('longest_match')} 字 ｜ 短重合 {ov.get('short_match_count')} 处 ｜ 长重合 {ov.get('long_match_count')} 处"]
    lines += ["", "## 原书专名检查", "", f"- 命中：{len(rep.get('entity_hits') or [])} 个"]
    if rep.get("entity_hits"):
        lines.append("- " + "、".join(f"{h['name']}（{h['type']}）" for h in rep["entity_hits"][:20]))
    mchecks = rep.get("module_checks") or []
    if mchecks:
        lines += ["", "## 跨模块检查（characters / performance / plot / identity / martial / arts / systems）", ""]
        for m in mchecks:
            icon = "⚠️" if m.get("severity") == "warn" else "ℹ️"
            lines.append(f"- {icon} [{m.get('module')}] {m.get('message')}" + (f" → {m.get('advice')}" if m.get("advice") else ""))
    lines += ["", "## 300 字逐行验货", "",
              f"- 结论：{rep['sample_verify'].get('verdict')} ｜ {rep['sample_verify'].get('fit_score')}/100", "",
              "| 行 | 文本 | 技术动作 | 提醒 |", "|---|---|---|---|"]
    for ln in rep["sample_verify"].get("lines", []):
        lines.append(f"| {ln.get('line')} | {ln.get('text')} | {'、'.join(ln.get('actions') or []) or '—'} | {'；'.join(ln.get('warnings') or []) or '—'} |")
    lines += ["", "## 边界", ""] + [f"- {x}" for x in rep.get("notes", [])]
    return "\n".join(lines) + "\n"


def render_review_html(rep: Dict[str, Any]) -> str:
    verdict = str(rep.get("verdict") or "")
    vcls = "ok" if verdict == "通过" else ("bad" if verdict == "打回重写" else "warn")
    reasons = "".join(f"<li>❌ {_esc(x)}</li>" for x in rep.get("hard_fails", [])) + \
              "".join(f"<li>⚠️ {_esc(x)}</li>" for x in rep.get("soft_fails", []))
    orders = "".join(f"<li>{_esc(x)}</li>" for x in rep.get("rewrite_orders", [])) or "<li>无，按当前版本进入下一阶段。</li>"
    rows = []
    for r in rep.get("metric_checks", []):
        t = r.get("target") or {}
        ok = r.get("status") == "pass"
        rows.append(
            f"<tr><td>{_esc(r.get('param_name'))}</td><td>{_esc(r.get('label'))}</td>"
            f"<td>{_esc(sp._fmt_metric(r.get('metric'), r.get('value')))}</td>"
            f"<td>{_esc(sp._fmt_metric(r.get('metric'), r.get('source_baseline')))}</td>"
            f"<td>{_esc(t.get('min'))}–{_esc(t.get('max'))}</td><td class='{'ok' if ok else 'warn'}'>{'✅' if ok else '⚠️'}</td></tr>"
        )
    ov = rep.get("overlap")
    ov_html = ""
    if ov:
        ov_html = (f"<p>结果：<b>{_esc(ov.get('verdict'))}</b> ｜ 最长连续重合 {_esc(ov.get('longest_match'))} 字 ｜ "
                   f"短重合 {_esc(ov.get('short_match_count'))} 处 ｜ 长重合 {_esc(ov.get('long_match_count'))} 处</p>")
    hits = rep.get("entity_hits") or []
    hit_html = "、".join(f"{_esc(h['name'])}（{_esc(h['type'])}）" for h in hits[:20]) if hits else "0 个"
    mchecks = rep.get("module_checks") or []
    m_html = "".join(
        f"<li>{'⚠️' if m.get('severity') == 'warn' else 'ℹ️'} <b>[{_esc(m.get('module'))}]</b> {_esc(m.get('message'))}"
        + (f" <span class='muted'>→ {_esc(m.get('advice'))}</span>" if m.get("advice") else "") + "</li>"
        for m in mchecks
    ) or "<li>跨模块检查无提示。</li>"
    ln_rows = "".join(
        f"<tr><td>{_esc(ln.get('line'))}</td><td>{_esc(ln.get('text'))}</td>"
        f"<td>{_esc('、'.join(ln.get('actions') or []) or '—')}</td>"
        f"<td class='warn'>{_esc('；'.join(ln.get('warnings') or []) or '—')}</td></tr>"
        for ln in rep["sample_verify"].get("lines", [])
    )
    body = f"""
<header><h1>🎯 陪练复盘 · 阶段 {_esc(rep.get('stage'))} {_esc(rep.get('stage_name'))} · 第 {_esc(rep.get('round'))} 轮</h1>
<p>试稿：{_esc(rep.get('draft'))} ｜ {_esc(rep.get('draft_chars'))} 字 ｜ {_esc(rep.get('generated_at'))}</p>
<p><span class="pill {vcls}">{_esc(verdict)}</span> 七参数拟合分 <b>{_esc(rep.get('fit_score'))}/100</b></p></header>
<section><h2>🔎 判定原因</h2><ul>{reasons or '<li>无硬伤/软伤。</li>'}</ul></section>
<section><h2>🛠️ 逐项改写 / 打磨指令（按顺序看）</h2><ol>{orders}</ol></section>
<section><h2>📊 七参数对照</h2><div class="scroll"><table><thead><tr><th>参数</th><th>指标</th><th>试稿</th><th>源书基线</th><th>目标区间</th><th>结果</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></div></section>
<section><h2>©️ 原创性 / 专名</h2>{ov_html}<p>原书专名命中：{hit_html}</p></section>
<section><h2>🧩 跨模块检查（characters / performance / plot / identity / martial / arts / systems）</h2><ul>{m_html}</ul></section>
<section><h2>🔬 300 字逐行验货</h2><p>结论：{_esc(rep['sample_verify'].get('verdict'))} ｜ {_esc(rep['sample_verify'].get('fit_score'))}/100</p>
<div class="scroll"><table><thead><tr><th>#</th><th>文本</th><th>技术动作</th><th>提醒</th></tr></thead><tbody>{ln_rows}</tbody></table></div></section>
<p class="muted">{_esc('；'.join(rep.get('notes', [])))}</p>
"""
    return _coach_page(f"陪练复盘 · 阶段{rep.get('stage')} 第{rep.get('round')}轮", body, back_href="../../index.html")


def print_status(rep: Dict[str, Any], as_json: bool = False) -> int:
    if as_json:
        print(json.dumps({"progress": rep.get("progress", {}), "rules": rep.get("rules", {}),
                          "stages": [{"id": s["id"], "name": s["name"], "key": s["key"]} for s in rep.get("stages", [])]},
                         ensure_ascii=False, indent=2))
        return 0
    print(f"陪练总进度：{rep.get('topic') or '（未定主题）'} ｜ 题材：{rep.get('genre', {}).get('name')}")
    prog = rep.get("progress", {}) or {}
    for s in rep.get("stages", []):
        p = prog.get(str(s["id"]), {})
        print(f"  阶段 {s['id']} {s['name']}：{p.get('last_verdict') or '未提交'}｜最高分 {p.get('best_score', '—')}｜已跑 {p.get('rounds', 0)} 轮"
              f"｜{p.get('last_review') or ''}")
    return 0


def add_coach_subparser(parser: argparse.ArgumentParser) -> None:
    sub = parser.add_subparsers(dest="coach_command", required=True)
    pi = sub.add_parser("init", help="初始化三阶段陪练（读取/生成规格卡，输出任务书与专名避让表）")
    pi.add_argument("deep", help="deep-dive 输出目录")
    pi.add_argument("--topic", default="", help="同题仿写的主题/场景任务")
    pi.add_argument("--genre", default="", help="题材 id/中文名/别名（可选）")
    pi.add_argument("--thresholds", default="", help="自定义 style-thresholds.json 路径")
    pi.add_argument("--source", default="", help="可选：若 spec 还没生成，直接传对标原文自动 build")
    pi.add_argument("--book-map", default="", help="可选：book-map.json")

    pr = sub.add_parser("review", help="按阶段验收试稿：通过 / 需修改 / 打回重写")
    pr.add_argument("deep", help="deep-dive 输出目录")
    pr.add_argument("--stage", type=int, choices=[1, 2, 3], required=True)
    pr.add_argument("--draft", required=True, help="试稿 txt/md")
    pr.add_argument("--round", type=int, default=0, help="轮次（默认自动 +1）")
    pr.add_argument("--selfcheck", default="", help="第三阶段自查表 md")
    pr.add_argument("--genre", default="", help="覆盖题材（可选）")
    pr.add_argument("--thresholds", default="", help="覆盖阈值配置（可选）")
    pr.add_argument("--strict", action="store_true", help="非“通过”返回 2")

    ps = sub.add_parser("status", help="查看三阶段进度")
    ps.add_argument("deep", help="deep-dive 输出目录")
    ps.add_argument("--json", action="store_true")

    pb = sub.add_parser("brief", help="生成/刷新写前约束包（汇总角色、剧情、设定、能力、世界等）")
    pb.add_argument("deep", help="deep-dive 输出目录")


def dispatch_coach(args: argparse.Namespace) -> int:
    cmd = getattr(args, "coach_command", "")
    if cmd == "init":
        rep = init_coach(args.deep, topic=getattr(args, "topic", "") or "", genre=getattr(args, "genre", "") or "",
                         thresholds_path=getattr(args, "thresholds", "") or "", source=getattr(args, "source", "") or "",
                         book_map_path=getattr(args, "book_map", "") or "")
        print(f"陪练初始化完成：{len(rep['stages'])} 阶段 ｜ 题材 {rep['genre']['name']} ｜ 专名避让 {len(rep['avoid_entities'])} 个")
        print(f"输出：{Path(args.deep).expanduser() / COACH_DIRNAME}")
        return 0
    if cmd == "review":
        rep = review(args.deep, args.stage, args.draft, round_no=args.round,
                     selfcheck_path=getattr(args, "selfcheck", "") or "", genre=getattr(args, "genre", "") or "",
                     thresholds_path=getattr(args, "thresholds", "") or "")
        print(f"陪练复盘：阶段 {rep['stage']} 第 {rep['round']} 轮 ｜ {rep['verdict']} ｜ 拟合分 {rep['fit_score']}/100")
        if rep["hard_fails"]:
            print("打回原因：" + "；".join(rep["hard_fails"]))
        elif rep["soft_fails"]:
            print("需修改：" + "；".join(rep["soft_fails"]))
        if rep["rewrite_orders"]:
            label = "重写指令" if rep["verdict"] != "通过" else "可选打磨项（不改也可进入下一阶段）"
            print(f"{label}：")
            for i, x in enumerate(rep["rewrite_orders"][:8], 1):
                print(f"  {i}. {x}")
            if len(rep["rewrite_orders"]) > 8:
                print(f"  … 其余 {len(rep['rewrite_orders']) - 8} 条见复盘 md")
        out = Path(args.deep).expanduser() / COACH_DIRNAME / "reviews" / f"stage-{rep['stage']}-round-{rep['round']}"
        print(f"输出：{out}.{{json,md,html}}")
        if getattr(args, "strict", False) and rep["verdict"] != "通过":
            return 2
        return 0
    if cmd == "status":
        rep = load_coach(Path(args.deep).expanduser())
        return print_status(rep, as_json=bool(getattr(args, "json", False)))
    if cmd == "brief":
        deep = Path(args.deep).expanduser()
        rep = load_coach(deep)
        brief = write_write_brief(deep, rep)
        _write_json(deep / COACH_DIRNAME / "coach-map.json", rep)
        (deep / COACH_DIRNAME / "coach-brief.md").write_text(rp.inject_md(render_coach_md(rep), "coach"), encoding="utf-8")
        (deep / COACH_DIRNAME / "coach-map.html").write_text(render_coach_html(rep), encoding="utf-8")
        avail = [k for k, v in (brief.get("modules") or {}).items() if v]
        print(f"写前约束包已生成：{deep / COACH_DIRNAME / 'write-brief.md'} ｜ 已接入 {len(avail)} 个模块：{', '.join(avail)}")
        return 0
    return 0


def _standalone(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="coach", description="仿写陪练三阶段")
    add_coach_subparser(ap)
    args = ap.parse_args(argv)
    return dispatch_coach(args)


if __name__ == "__main__":
    raise SystemExit(_standalone())
