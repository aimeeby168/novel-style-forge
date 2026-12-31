#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
imitation_bridge.py — 拆解 → 仿写桥接层（v3.28）

定位：本 Skill 只做拆解，拆解最终要服务仿写文风。本脚本把 v3.27 的三份拆解产物
（narrator-profile / coding-report / style-gap）压缩成可直接用于写前与写后验货的
「仿写桥接包」：
  1. 写前约束卡：叙述者 14 维 + 煽情度区间 + 组合禁忌
  2. 章节施工模板：章型/钩子配方、场景停留、L4 句段目标区间
  3. 换风格动刀清单：主攻层/项与硬指标（其余层锁定不动）

用法：
  python -X utf8 scripts/imitation_bridge.py build "<项目或deep-dive>" [--json]
  python -X utf8 scripts/imitation_bridge.py check "<项目或deep-dive>" --draft "<试稿.txt>" [--json]
  python -X utf8 scripts/deep_dive.py imitation build "<项目>"   # 等价入口
  python -X utf8 scripts/deep_dive.py imitation check "<项目>" --draft "<试稿.txt>"

边界：全部来自拆解自动候选/人工卡，是仿写约束线索，不代替原文精读与作者终审。
"""
from __future__ import annotations

import argparse
import datetime as _dt
import html as _html
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import style_spec as sp

VERSION = "1.0.0"
SKILL_VERSION = "3.28.0"
SCHEMA = "novel-style-forge/imitation-pack@1"
PACK_DIR = "imitation-pack"


def _now() -> str:
    return _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _esc(v: Any) -> str:
    return _html.escape("" if v is None else str(v), quote=True)


def _load_json(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _round(v: Any, n: int = 3) -> Any:
    try:
        return round(float(v), n)
    except Exception:
        return v


def _resolve_deep(target: str) -> Tuple[Path, str]:
    p = Path(target).expanduser()
    if p.name == "deep-dive" or any((p / d).is_dir() for d in ("narrator-profile", "coding", "style-gap", "spec")):
        deep = p
    elif (p / "deep-dive").is_dir():
        deep = p / "deep-dive"
    else:
        deep = p
    label = deep.parent.name if deep.name == "deep-dive" else deep.name
    meta = _load_json(deep.parent / "project.json", {}) if isinstance(_load_json(deep.parent / "project.json", {}), dict) else {}
    if meta.get("name"):
        label = str(meta["name"])
    return deep, label


def _status_source(deep: Path, rel: str) -> Dict[str, Any]:
    p = deep / rel
    return {"path": str(p), "exists": p.is_file()}


def _format_dim(did: str, d: Dict[str, Any]) -> Dict[str, Any]:
    if did == "B2" or ("main" in d and "value" not in d):
        val = str(d.get("main") or "")
        aux = [str(x) for x in (d.get("aux") or []) if str(x).strip()]
        value = val + (" + " + " / ".join(aux) if aux else "")
    else:
        value = str(d.get("value") or "")
        aux = []
    return {
        "id": did, "name": d.get("name") or did, "group": d.get("group") or did[:1],
        "group_name": d.get("group_name") or "", "icon": d.get("icon") or "",
        "value": value, "main": str(d.get("main") or ""), "aux": aux,
        "score": d.get("score"), "source": d.get("source") or "auto",
        "confidence": d.get("confidence"), "basis": d.get("basis") or "",
        "evidence": str(d.get("evidence") or "")[:40], "note": d.get("note") or "",
    }


def _narrator_block(raw: Any) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    prof = raw.get("target") if isinstance(raw, dict) and isinstance(raw.get("target"), dict) else raw
    if not isinstance(prof, dict):
        return {}, {}
    dims = [_format_dim(k, d) for k, d in (prof.get("dimensions") or {}).items() if isinstance(d, dict)]
    heat = prof.get("heat") if isinstance(prof.get("heat"), dict) else {}
    mean = heat.get("mean")
    band = None
    target_heat = None
    if isinstance(mean, (int, float)):
        lo = max(0, int(math.floor(float(mean) - 1 + 1e-9)))
        hi = min(5, int(math.ceil(float(mean) + 1)))
        band = {"min": lo, "max": hi, "note": "目标均值 ±1 档（外扩到整数档）"}
        target_heat = {"mean": _round(mean, 2), "std": heat.get("std"), "range": heat.get("range"),
                       "scores": heat.get("scores") or [], "source": heat.get("source") or "auto", "band": band}
    taboos = prof.get("taboos") or []
    warnings = list(prof.get("warnings") or [])
    block = {
        "available": True, "label": prof.get("label") or raw.get("label") or "",
        "sample": prof.get("sample") or {}, "dimensions": dims,
        "heat": target_heat, "heat_band": band, "source": "narrator-profile/narrator-profile.json",
        "fixed_assets": prof.get("fixed_assets") or [], "taboos": taboos, "warnings": warnings,
        "notes": prof.get("notes") or "",
        "constraints": [],
        "manual_used": bool((prof.get("manual") or {}).get("used")),
    }
    lines = []
    for d in dims:
        if d["value"]:
            src = "人工" if d["source"] == "manual" else "自动候选"
            lines.append(f"{d['name']}：{d['value']}（{src}）")
    if target_heat:
        lines.append(f"煽情度：均值 {target_heat['mean']} / 5，写作区间 {band['min']}–{band['max']} 档")
    if taboos:
        lines.append("组合禁忌：" + "；".join(str(t.get("title") or t.get("id") or t) if isinstance(t, dict) else str(t) for t in taboos))
    elif warnings:
        lines.append("先处理拆解提醒：" + "；".join(str(w) for w in warnings[:2]))
    block["constraints"] = lines
    return block, prof


def _coding_block(rep: Any) -> Dict[str, Any]:
    if not isinstance(rep, dict):
        return {"available": False}
    summ = rep.get("summary") if isinstance(rep.get("summary"), dict) else {}
    plan = rep.get("sampling_plan") if isinstance(rep.get("sampling_plan"), dict) else {}
    l4 = summ.get("l4") if isinstance(summ.get("l4"), dict) else (rep.get("l4") if isinstance(rep.get("l4"), dict) else {})
    types = [x for x in (summ.get("chapter_types") or []) if isinstance(x, dict)]
    hooks = [x for x in (summ.get("hooks") or []) if isinstance(x, dict)]
    scenes = summ.get("scenes") if isinstance(summ.get("scenes"), dict) else {}
    targets: Dict[str, Dict[str, Any]] = {}

    def add_target(key: str, label: str, v: Any, lo: float, hi: float, note: str = "") -> None:
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            targets[key] = {
                "label": label, "value": _round(v, 3),
                "target": {"min": _round(lo, 3), "max": _round(hi, 3)}, "note": note,
            }

    if isinstance(l4.get("avg_sentence_chars"), (int, float)):
        v = float(l4["avg_sentence_chars"])
        add_target("avg_sentence_chars", "平均句长（字）", v, max(1.0, v * 0.85), v * 1.15, "L4 固定口径：按句号/问号/叹号切句")
    for key, label in (("short_ratio", "短句占比（≤12字）"), ("long_ratio", "长句占比（≥30字）"),
                       ("dialogue_ratio", "对白占比（不含标签）"), ("single_sentence_para_ratio", "单句成段频率")):
        if isinstance(l4.get(key), (int, float)):
            v = float(l4[key])
            tol = 0.15 if key == "single_sentence_para_ratio" else 0.10
            add_target(key, label, v, max(0.0, v - tol), min(1.0, v + tol), "抽样实测附近，短试稿仅作初筛")
    if isinstance(l4.get("para_chars_median"), (int, float)):
        v = float(l4["para_chars_median"])
        add_target("para_chars_median", "单段字数中位数", v, max(1.0, v * 0.75), v * 1.25, "按镜头/动作/线索断段")
    if isinstance(scenes.get("mean_chars"), (int, float)):
        v = float(scenes["mean_chars"])
        add_target("scene_chars", "场景字数（均）", v, max(50.0, v * 0.75), v * 1.25, "场景停留时长参考，不是硬切章")

    hook_order = [h for h in hooks if str(h.get("code")) != "H8"]
    h8 = next((h for h in hooks if str(h.get("code")) == "H8"), None)
    rules: List[str] = []
    if types:
        primary = types[0]
        rules.append(f"章型配方：{primary.get('label') or primary.get('code')} 最多（{float(primary.get('share') or 0):.1%}）；按剧情任务选型，不要每章套同一型")
    if hook_order:
        rules.append("章末钩子常用：" + "、".join(f"{h.get('label') or h.get('code')}（{float(h.get('share') or 0):.1%}）" for h in hook_order[:3]))
    if h8 is not None:
        rules.append(f"H8 无钩子/收束占 {float(h8.get('share') or 0):.1%}；连续无钩子章抽样最多 {summ.get('consecutive_h8_max', '—')} 章")
    if scenes:
        rules.append(f"场景停留：{scenes.get('stay_band') or '—'}（均 {scenes.get('mean_chars')} 字 / 中位 {scenes.get('median_chars')} 字，共 {scenes.get('total', '—')} 场）")
        tr = [t for t in (scenes.get("transitions") or []) if isinstance(t, dict)][:3]
        if tr:
            rules.append("转场优先：" + "、".join(f"{t.get('label') or t.get('code')}（{float(t.get('share') or 0):.1%}）" for t in tr))
        if isinstance(scenes.get("combat_scene_ratio"), (int, float)):
            rules.append(f"打斗/冲突升级场景占比（代理估算）：{float(scenes['combat_scene_ratio']):.1%}")
    if targets:
        rules.append("L4 句段目标：" + "；".join(f"{t['label']} {t['target']['min']}–{t['target']['max']}" for t in targets.values()))
    zero = summ.get("zero_info_ratio")
    return {
        "available": True, "tier": str(plan.get("tier") or ""), "tier_label": plan.get("tier_label") or "",
        "sampled_chapters": len(rep.get("chapters") or []) or plan.get("selected_count") or summ.get("sampled_chapters"),
        "sampled_chars": summ.get("sampled_chars") or l4.get("chars"),
        "chapter_types": [{"code": x.get("code"), "name": x.get("name"), "label": x.get("label"),
                           "count": x.get("count"), "share": x.get("share")} for x in types],
        "hooks": [{"code": x.get("code"), "name": x.get("name"), "label": x.get("label"),
                   "count": x.get("count"), "share": x.get("share")} for x in hooks],
        "primary_type": types[0].get("code") if types else "", "hook_rotation": [h.get("code") for h in hook_order[:3]],
        "h8_share": h8.get("share") if h8 else None,
        "zero_info_ratio": zero, "consecutive_h8_max": summ.get("consecutive_h8_max"),
        "scene": {"mean_chars": scenes.get("mean_chars"), "median_chars": scenes.get("median_chars"),
                  "stay_band": scenes.get("stay_band") or "", "total": scenes.get("total"),
                  "transitions": scenes.get("transitions") or [], "combat_scene_ratio": scenes.get("combat_scene_ratio")},
        "l4": {k: l4.get(k) for k in ("avg_sentence_chars", "short_ratio", "long_ratio", "dialogue_ratio",
                                      "para_chars_median", "single_sentence_para_ratio", "chars", "sentences")},
        "l4_targets": targets, "rules": rules, "source": "coding/coding-report.json",
        "validation": {"fail_count": (rep.get("validation") or {}).get("fail_count"),
                       "todo_count": (rep.get("validation") or {}).get("todo_count")},
        "disclaimer": "coding 为抽样自动编码线索，章型/钩子/L4 是参考配方，不是硬性模板；tier 3 只能抓气味。",
    }


def _style_gap_block(rep: Any) -> Dict[str, Any]:
    if not isinstance(rep, dict) or not rep.get("items"):
        return {"available": False}
    focus = rep.get("focus") if isinstance(rep.get("focus"), dict) else {}
    focus_layers = [x for x in (focus.get("layers") or []) if isinstance(x, dict)]
    focus_items = [x for x in (focus.get("items") or []) if isinstance(x, dict)]
    hard = [x for x in (rep.get("hard_indicators") or []) if isinstance(x, dict)]
    items_by_id = {str(x.get("id")): x for x in rep.get("items") or [] if isinstance(x, dict)}
    labels = rep.get("labels") if isinstance(rep.get("labels"), dict) else {}
    transfer = (rep.get("transferability") or {}).get("items") if isinstance(rep.get("transferability"), dict) else {}
    layers = [x for x in (rep.get("layers") or []) if isinstance(x, dict)]
    locked = [{"id": l.get("id"), "name": l.get("name"), "score": l.get("score")}
              for l in layers if l.get("id") not in set(focus.get("layer_ids") or [])]
    moves: List[Dict[str, Any]] = []
    for it in focus_items:
        full = items_by_id.get(str(it.get("id")), {})
        moves.append({
            "item_id": it.get("id"), "title": it.get("title"), "layer": it.get("layer"),
            "score": it.get("score"), "common_misjudgment": full.get("common_misjudgment") or "",
            "transfer_tags": full.get("transfer_tags") or [], "transfer_note": full.get("transfer_note") or "",
            "metrics": [{"key": m.get("key"), "label": m.get("label"), "old_text": m.get("old_text"),
                         "target_text": m.get("target_text"), "target": m.get("target")}
                        for m in (full.get("metrics") or []) if isinstance(m, dict)][:6],
        })
    rules: List[str] = []
    if focus_layers:
        rules.append("本轮只动：" + "、".join(f"{l.get('name')}（差距分 {l.get('score')}）" for l in focus_layers))
    if locked:
        rules.append("其余层先锁定：" + "、".join(f"{l.get('name')}（{l.get('score')}）" for l in locked) + "，不要同时改超过两层")
    for h in hard:
        rules.append("硬指标：" + str(h.get("text") or ""))
    return {
        "available": True, "labels": labels, "source": "style-gap/style-gap.json",
        "focus_layers": focus_layers, "focus_items": focus_items, "moves": moves,
        "hard_indicators": hard, "locked_layers": locked, "rules": rules,
        "workflow": rep.get("workflow") or [], "warnings": rep.get("warnings") or [],
        "transferability": transfer or {},
        "sample_tier": rep.get("sample_tier") or "",
        "disclaimer": "style-gap 是目标风格与旧作的差距诊断；按三分法决定必保/可换/个人习惯，勿硬抄原句。",
    }


def assemble_pack(target: str) -> Dict[str, Any]:
    deep, label = _resolve_deep(target)
    nar_raw = _load_json(deep / "narrator-profile" / "narrator-profile.json")
    cod_raw = _load_json(deep / "coding" / "coding-report.json")
    gap_raw = _load_json(deep / "style-gap" / "style-gap.json")
    narrator, _prof = _narrator_block(nar_raw) if nar_raw else ({"available": False}, {})
    coding = _coding_block(cod_raw) if cod_raw else {"available": False}
    style_gap = _style_gap_block(gap_raw) if gap_raw else {"available": False}
    sources = {
        "narrator_profile": _status_source(deep, "narrator-profile/narrator-profile.json"),
        "deep_coding": _status_source(deep, "coding/coding-report.json"),
        "style_gap": _status_source(deep, "style-gap/style-gap.json"),
    }
    warnings: List[str] = []
    for x in (narrator.get("warnings") or []) + (style_gap.get("warnings") or []):
        if x not in warnings:
            warnings.append(str(x))
    if coding.get("available") and coding.get("tier"):
        warnings.append(f"四级粒度作业台当前为 tier {coding['tier']}：只能按该档位纪律使用，tier 3 不能下全书结论。")
    if coding.get("validation", {}).get("fail_count"):
        warnings.append(f"四级粒度作业台 validation 仍有 {coding['validation']['fail_count']} 个失败项，先看 coding-report 提醒。")
    if not (narrator.get("available") or coding.get("available") or style_gap.get("available")):
        warnings.append("尚未生成 narrator-profile / coding-report / style-gap；先跑对应拆解命令再 build。")
    pack: Dict[str, Any] = {
        "schema": SCHEMA, "version": VERSION, "tool": "imitation_bridge.py", "skill_version": SKILL_VERSION,
        "generated_at": _now(), "label": label, "project_dir": str(deep.parent if deep.name == "deep-dive" else deep),
        "deep_dive": str(deep), "available": bool(narrator.get("available") or coding.get("available") or style_gap.get("available")),
        "sources": sources, "narrator": narrator, "coding": coding, "style_gap": style_gap,
        "warnings": warnings,
        "disclaimer": "本桥接包只做拆解到仿写的转译：写前按它约束，写后按它验货；里面全是线索/人工卡汇总，不代替原文精读、作者终审与版权红线（不抄原句/原专名/原情节序列）。",
        "output_dir": str(deep / PACK_DIR),
    }
    return pack


def write_pack(target: str, pack: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    pack = pack or assemble_pack(target)
    deep = Path(pack["deep_dive"])
    out_dir = deep / PACK_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "imitation-pack.json").write_text(json.dumps(pack, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "imitation-pack.md").write_text(render_pack_md(pack), encoding="utf-8")
    (out_dir / "imitation-pack.html").write_text(render_pack_html(pack), encoding="utf-8")
    try:
        if out_dir.parent == deep or deep in out_dir.parents:
            import entity_index as ei
            ei.write_entity_index(deep)
    except Exception as e:
        print(f"提醒：刷新项目总入口失败（不影响桥接包）：{e}", file=sys.stderr)
    return pack


def load_pack_if_any(target: str) -> Optional[Dict[str, Any]]:
    deep, _ = _resolve_deep(target)
    p = deep / PACK_DIR / "imitation-pack.json"
    d = _load_json(p)
    return d if isinstance(d, dict) else None


def _extract_metrics(m: Dict[str, Any]) -> Dict[str, Any]:
    sr = m.get("sentence_rhythm") or {}
    ps = m.get("paragraph_space") or {}
    ds = m.get("dialogue_style") or {}
    lx = m.get("lexicon") or {}
    return {
        "avg_sentence_chars": sr.get("avg_sentence_chars"),
        "short_ratio": sr.get("short_ratio"),
        "long_ratio": sr.get("long_ratio"),
        "dialogue_ratio": ds.get("dialogue_ratio"),
        "para_chars_median": ps.get("median_para_chars"),
        "single_sentence_para_ratio": ps.get("single_sentence_para_ratio"),
        "ai_word_per_1000": lx.get("ai_word_per_1000"),
        "simile_per_1000": lx.get("simile_per_1000"),
        "chars": (m.get("summary") or {}).get("chars", 0),
    }


def check_draft(pack: Dict[str, Any], text: str) -> Dict[str, Any]:
    """对试稿跑仿写桥接验货：只产出线索/warn，不改写稿。"""
    checks: List[Dict[str, Any]] = []
    raw = text or ""
    m = sp.compute_metrics(raw)
    vals = _extract_metrics(m)
    chars = int(vals.get("chars") or 0)
    short_sample = chars < 800

    def add(area: str, status: str, label: str, message: str, advice: str = "",
            value: Any = None, target: Any = None, source: str = "") -> None:
        checks.append({"area": area, "status": status, "label": label, "message": message,
                       "advice": advice, "value": value, "target": target, "source": source})

    # 1) 叙述者：煽情度 + 零度叙事禁忌
    nar = pack.get("narrator") if isinstance(pack.get("narrator"), dict) else {}
    if nar.get("available"):
        try:
            import narrator_profile as npf
            sig = npf.analyze_chapter(raw, npf._policy())
            heat = sig.get("heat_estimate")
        except Exception:
            sig, heat = {}, None
        band = nar.get("heat_band") or {}
        if heat is not None and isinstance(band, (dict,)) and band.get("min") is not None:
            lo, hi = band["min"], band["max"]
            if heat < lo or heat > hi:
                d = "偏高" if heat > hi else "偏低"
                add("narrator", "warn", "煽情度代理",
                    f"试稿煽情度代理 {heat}/5（{d}），目标区间 {lo}–{hi}",
                    "删显性情绪词/感叹句，把情绪落到动作与物件" if heat > hi else "补克制的细节与停顿，让场景自己升温",
                    value=heat, target={"min": lo, "max": hi}, source="narrator-profile.heat")
            else:
                add("narrator", "pass", "煽情度代理", f"试稿煽情度代理 {heat}/5，在目标区间 {lo}–{hi}",
                    value=heat, target={"min": lo, "max": hi}, source="narrator-profile.heat")
        else:
            add("narrator", "info", "煽情度代理", "narrator-profile 缺少热度均值，未自动比对", source="narrator-profile.heat")
        b1 = next((d for d in (nar.get("dimensions") or []) if d.get("id") == "B1"), {})
        if heat is not None and "零度" in str(b1.get("value") or "") and heat >= 3:
            add("narrator", "warn", "零度叙事禁忌",
                f"目标 B1 为「{b1.get('value')}」，试稿煽情度 {heat} 偏高，可能触发“零度叙事+高频煽情”",
                "按叙述者约束卡压住煽情，不写排比升华和直接情绪标签", value=heat, source="narrator-profile.taboo")
        if nar.get("taboos"):
            add("narrator", "info", "组合禁忌提醒",
                "目标叙述者配置命中禁忌：" + "；".join(str(t.get("title") or t.get("id") or t) if isinstance(t, dict) else str(t) for t in nar["taboos"]),
                "先修拆解人工卡或明确这是刻意为之，再按约束卡写。", source="narrator-profile.taboos")
        if nar.get("fixed_assets"):
            add("narrator", "info", "固定资产",
                f"有 {len(nar['fixed_assets'])} 项单书固定资产（方言/口音等），换风格时不要磨平",
                source="narrator-profile.fixed_assets")

    # 2) 四级粒度 L4 区间
    cod = pack.get("coding") if isinstance(pack.get("coding"), dict) else {}
    if cod.get("available") and cod.get("l4_targets"):
        local_map = {"avg_sentence_chars": "平均句长", "short_ratio": "短句占比", "long_ratio": "长句占比",
                     "dialogue_ratio": "对白占比", "para_chars_median": "单段字数中位数",
                     "single_sentence_para_ratio": "单句成段频率", "scene_chars": "场景字数"}
        for key, t in (cod.get("l4_targets") or {}).items():
            if key == "scene_chars":
                continue  # 场景切分需整章/多场景，试稿不自动判
            val = vals.get(key)
            if val is None:
                continue
            lo, hi = t["target"]["min"], t["target"]["max"]
            label = t.get("label") or local_map.get(key) or key
            ok = lo <= float(val) <= hi
            if short_sample:
                add("coding_l4", "info", label,
                    f"试稿 {val}（目标 {lo}–{hi}）；样本仅 {chars} 字，L4 仅记录不作判罚",
                    value=val, target=t["target"], source="coding.l4")
            elif ok:
                add("coding_l4", "pass", label, f"试稿 {val}，在目标区间 {lo}–{hi}", value=val, target=t["target"], source="coding.l4")
            else:
                direction = "偏高" if float(val) > hi else "偏低"
                advice = {
                    "avg_sentence_chars": "动作处拆短句、压迫/长镜头处留长句，拉回平均句长",
                    "short_ratio": "增加短句落点" if direction == "偏低" else "合并同一动作碎句",
                    "long_ratio": "把超长句拆成 2–3 个动作/信息句" if direction == "偏高" else "在压迫/异象处补长句拉开呼吸",
                    "dialogue_ratio": "让冲突由角色自己说" if direction == "偏低" else "把解释性台词转成动作/场景事实",
                    "para_chars_median": "按镜头/动作/新线索断段或合并",
                    "single_sentence_para_ratio": "关键峰值独句成段或合并连续独句段",
                }.get(key, "对照四级粒度作业台的 L4 口径调整")
                add("coding_l4", "warn", label, f"试稿 {val}（{direction}），目标区间 {lo}–{hi}",
                    advice, value=val, target=t["target"], source="coding.l4")
        if short_sample:
            add("coding_l4", "info", "L4 样本提醒", f"试稿 {chars} 字 < 800 字：L4 指标只作初筛线索，整章写完再复核",
                source="coding.l4")

    # 3) 章末钩子（仅整章/≥800 字试稿判断）
    if cod.get("available"):
        try:
            import deep_coding as dc
            hk = dc.classify_hook(raw, dc._taxonomy())
            code = hk.get("code")
        except Exception:
            hk, code = {}, None
        rotation = cod.get("hook_rotation") or []
        h8_share = cod.get("h8_share")
        if code:
            if short_sample:
                add("coding_hook", "info", "章末钩子", f"试稿仅 {chars} 字，钩子不自动判（整章写完再验）", value=code, source="coding.hooks")
            elif code == "H8" and rotation:
                add("coding_hook", "warn", "章末钩子",
                    f"章末自动判 H8 无钩子/收束；目标常用 {'、'.join(rotation)}（H8 占 {h8_share:.1%}）" if isinstance(h8_share, (int, float)) else f"章末自动判 H8；目标常用 {'、'.join(rotation)}",
                    "章末留危机悬置/动作中途/新问题/信息揭露之一，别把冲突收干净", value=code, source="coding.hooks")
            else:
                add("coding_hook", "pass", "章末钩子", f"章末自动判 {hk.get('label') or code}（候选）", value=code, source="coding.hooks")

    # 4) 换风格硬指标（只自动判断可测的词汇类指标）
    sg = pack.get("style_gap") if isinstance(pack.get("style_gap"), dict) else {}
    if sg.get("available"):
        for h in sg.get("hard_indicators") or []:
            metric = str(h.get("metric") or "")
            label = h.get("metric_label") or metric
            if metric in ("ai_word_per_1000", "simile_per_1000") and vals.get(metric) is not None:
                val = float(vals[metric]); limit = float(h.get("value")); op = str(h.get("operator") or "≤")
                ok = val <= limit if op == "≤" else (val >= limit if op == "≥" else True)
                if ok:
                    add("style_gap", "pass", label, f"试稿 {val}/千字，硬指标 {op} {limit}（源书目标 {h.get('text_target')}）",
                        value=val, target={"operator": op, "limit": limit}, source="style-gap.hard_indicators")
                else:
                    advice = "删 AI 副词/套路词，换成具体动作与物件" if metric == "ai_word_per_1000" else "少用“仿佛/像/宛如”，改成动作或场景事实"
                    add("style_gap", "warn", label, f"试稿 {val}/千字，超过硬指标 {op} {limit}（源书目标 {h.get('text_target')}）",
                        advice, value=val, target={"operator": op, "limit": limit}, source="style-gap.hard_indicators")
            else:
                add("style_gap", "info", label, f"硬指标「{h.get('text') or label}」需整章/全书统计，试稿不自动判断",
                    source="style-gap.hard_indicators")

    warns = [c for c in checks if c["status"] == "warn"]
    out = {
        "schema": "novel-style-forge/imitation-check@1", "version": VERSION, "tool": "imitation_bridge.py",
        "generated_at": _now(), "label": pack.get("label") or "", "chars": chars,
        "verdict": "需修改（仿写桥接预警）" if warns else "未发现仿写桥接预警",
        "counts": {"pass": sum(1 for c in checks if c["status"] == "pass"), "warn": len(warns),
                   "info": sum(1 for c in checks if c["status"] == "info")},
        "warnings": [f"[{c['area']}] {c['message']} → {c['advice']}" for c in warns],
        "checks": checks,
        "notes": [
            "仿写桥接验货是拆解约束的自动线索：短试稿（<800 字）L4/钩子只记录不判罚。",
            "煽情度是词表代理；硬指标只自动判断词汇类，top10 提及占比等需整章统计。",
            "自动预警不替代作者终审；先改真正影响读感的项，不要为分数把文字改机械。",
        ],
    }
    return out


def _render_pack_md(pack: Dict[str, Any]) -> str:
    L = ["# 🧩 仿写桥接包（拆解 → 仿写）", "",
         f"> 项目：{pack.get('label') or '—'} ｜ 生成：{pack.get('generated_at')} ｜ 版本：v{SKILL_VERSION}", "",
         f"> {pack.get('disclaimer')}", ""]
    srcs = pack.get("sources") or {}
    L += ["## 📡 接入来源", "", "| 拆解产物 | 状态 |", "|---|---|"]
    for k, lab in (("narrator_profile", "叙述者态度 14 维"), ("deep_coding", "四级粒度作业台"), ("style_gap", "换风格诊断卡")):
        L.append(f"| {lab} | {'✅ 已接入' if (srcs.get(k) or {}).get('exists') else '— 未生成（跳过）'} |")
    L += ["", "## 1. 写前约束卡 · 叙述者（narrator-profile）", ""]
    nar = pack.get("narrator") or {}
    if nar.get("available"):
        for line in nar.get("constraints") or []:
            L.append(f"- {line}")
        if nar.get("fixed_assets"):
            L.append("- 固定资产（单书层，不要磨平）：")
            for a in nar["fixed_assets"]:
                if isinstance(a, dict):
                    L.append(f"  - {a.get('dimension') or '—'}：{a.get('item') or ''}（{a.get('note') or '固定保护'}）")
        L.append("- 写法提醒：叙述者约束优先于自动统计；组合禁忌命中时先修人工卡或明确刻意违反。")
    else:
        L.append("- 未找到 narrator-profile（跳过）；先跑 `deep_dive.py narrator-profile build <项目>`。")
    L += ["", "## 2. 章节施工模板 · 四级粒度作业台（coding-report）", ""]
    cod = pack.get("coding") or {}
    if cod.get("available"):
        L.append(f"- 抽样档位：tier {cod.get('tier') or '—'}（{cod.get('sampled_chapters')} 章 / {cod.get('sampled_chars')} 字）")
        for r in cod.get("rules") or []:
            L.append(f"- {r}")
        if cod.get("chapter_types"):
            L += ["", "| 章型 | 数量 | 占比 |", "|---|---|---|"]
            for t in cod["chapter_types"]:
                L.append(f"| {t.get('label') or t.get('code')} | {t.get('count')} | {float(t.get('share') or 0):.1%} |")
        if cod.get("hooks"):
            L += ["", "| 章末钩子 | 数量 | 占比 |", "|---|---|---|"]
            for h in cod["hooks"]:
                L.append(f"| {h.get('label') or h.get('code')} | {h.get('count')} | {float(h.get('share') or 0):.1%} |")
        if cod.get("l4_targets"):
            L += ["", "| L4 指标 | 抽样实测 | 施工目标区间 |", "|---|---|---|"]
            for t in cod["l4_targets"].values():
                L.append(f"| {t['label']} | {t['value']} | {t['target']['min']}–{t['target']['max']} |")
        L.append(f"- 边界：{cod.get('disclaimer') or ''}")
    else:
        L.append("- 未找到 coding-report（跳过）；先跑 `deep_dive.py deep-coding build <项目> --tier 30`。")
    L += ["", "## 3. 换风格动刀清单（style-gap）", ""]
    sg = pack.get("style_gap") or {}
    if sg.get("available"):
        for r in sg.get("rules") or []:
            L.append(f"- {r}")
        for mv in sg.get("moves") or []:
            L.append(f"- **{mv.get('title')}**（{mv.get('layer')}，差距分 {mv.get('score')}）｜常见误判：{mv.get('common_misjudgment') or '—'}")
            for m in mv.get("metrics") or []:
                L.append(f"  - {m.get('label')}：旧作 {m.get('old_text')} → 目标 {m.get('target_text')}")
    else:
        L.append("- 未找到 style-gap（跳过）；先跑 `deep_dive.py style-gap build <目标项目> <旧作项目>`。")
    L += ["", "## 4. 写前 / 写后怎么用", "",
          "```bash",
          "# 写前：coach brief 会自动读取本包并写入 write-brief.md",
          "python -X utf8 scripts/coach.py brief \"<项目>/deep-dive\"",
          "# 写后：300 字验货自动附带仿写桥接检查",
          "python -X utf8 scripts/style_spec.py verify \"<项目>/deep-dive\" --draft \"<试稿.txt>\"",
          "# 单独跑仿写桥接验货",
          "python -X utf8 scripts/imitation_bridge.py check \"<项目>\" --draft \"<试稿.txt>\"",
          "```", ""]
    if pack.get("warnings"):
        L += ["## ⚠️ 提醒", ""] + [f"- {w}" for w in pack["warnings"]]
    return "\n".join(L) + "\n"


def _render_pack_html(pack: Dict[str, Any]) -> str:
    nar = pack.get("narrator") or {}
    cod = pack.get("coding") or {}
    sg = pack.get("style_gap") or {}
    src_rows = "".join(
        f"<tr><td>{lab}</td><td>{'<span class=ok>✅ 已接入</span>' if (pack.get('sources',{}).get(k) or {}).get('exists') else '<span class=muted>— 未生成（跳过）</span>'}</td></tr>"
        for k, lab in (("narrator_profile", "叙述者态度 14 维规格卡"), ("deep_coding", "四级粒度作业台"), ("style_gap", "换风格诊断卡")))
    nar_html = "".join(f"<li>{_esc(x)}</li>" for x in (nar.get("constraints") or [])) if nar.get("available") else "<li class='muted'>未生成 narrator-profile（跳过）</li>"
    fixed_html = ""
    if nar.get("fixed_assets"):
        fixed_html = "<h3>🛡️ 固定资产（单书层，不要磨平）</h3><ul>" + "".join(
            f"<li>{_esc(a.get('dimension'))}：{_esc(a.get('item'))}（{_esc(a.get('note') or '固定保护')}）</li>"
            for a in nar["fixed_assets"] if isinstance(a, dict)) + "</ul>"
    cod_rules = "".join(f"<li>{_esc(x)}</li>" for x in (cod.get("rules") or [])) if cod.get("available") else "<li class='muted'>未生成 coding-report（跳过）</li>"
    type_rows = "".join(
        f"<tr><td>{_esc(t.get('label') or t.get('code'))}</td><td>{_esc(t.get('count'))}</td><td>{float(t.get('share') or 0):.1%}</td></tr>"
        for t in (cod.get("chapter_types") or []))
    hook_rows = "".join(
        f"<tr><td>{_esc(h.get('label') or h.get('code'))}</td><td>{_esc(h.get('count'))}</td><td>{float(h.get('share') or 0):.1%}</td></tr>"
        for h in (cod.get("hooks") or []))
    l4_rows = "".join(
        f"<tr><td>{_esc(t.get('label'))}</td><td>{_esc(t.get('value'))}</td><td>{_esc(t['target']['min'])}–{_esc(t['target']['max'])}</td></tr>"
        for t in (cod.get("l4_targets") or {}).values())
    gap_rules = "".join(f"<li>{_esc(x)}</li>" for x in (sg.get("rules") or [])) if sg.get("available") else "<li class='muted'>未生成 style-gap（跳过）</li>"
    move_html = "".join(
        f"<div class='move'><b>{_esc(m.get('title'))}</b> <span class='pill'>{_esc(m.get('layer'))} · 差距 {_esc(m.get('score'))}</span>"
        f"<p class='muted'>常见误判：{_esc(m.get('common_misjudgment') or '—')}</p>"
        + "".join(f"<div class='metric'>{_esc(x.get('label'))}：旧作 {_esc(x.get('old_text'))} → 目标 {_esc(x.get('target_text'))}</div>" for x in (m.get("metrics") or []))
        + "</div>"
        for m in (sg.get("moves") or []))
    warn_html = "".join(f"<li>⚠️ {_esc(w)}</li>" for w in (pack.get("warnings") or [])) or "<li class='muted'>无</li>"
    copy_text = render_pack_md(pack)
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>仿写桥接包 · {_esc(pack.get('label'))}</title>
<style>
:root{{--bg:#f6f1e7;--card:#fffdf8;--ink:#2e2a25;--muted:#7d7366;--gold:#c0882c;--warn:#b45309;--ok:#15803d;--line:#e6dcc9}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font:15px/1.65 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif}}
header{{background:linear-gradient(135deg,#2e2a25,#5a4632);color:#fff7e8;padding:26px 20px}}header h1{{margin:0 0 6px;font-size:22px}}header p{{margin:2px 0;opacity:.88;font-size:13px}}
.wrap{{max-width:1120px;margin:0 auto;padding:16px}}
nav.tabs{{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0}}nav.tabs button{{border:1px solid var(--line);background:var(--card);border-radius:999px;padding:7px 14px;cursor:pointer;font-weight:600}}
nav.tabs button.active{{background:var(--gold);color:#fff;border-color:var(--gold)}}
section.card{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 18px;margin:12px 0;box-shadow:0 2px 8px rgba(60,40,10,.05)}}
section.card.hidden{{display:none}}h2{{margin:0 0 10px;font-size:18px;border-left:4px solid var(--gold);padding-left:9px}}h3{{font-size:15px;margin:14px 0 6px}}
table{{width:100%;border-collapse:collapse;font-size:13.5px}}th,td{{border-bottom:1px solid var(--line);padding:7px 8px;text-align:left}}th{{background:#f7efe0}}
ul{{margin:6px 0 6px 20px;padding:0}}li{{margin:3px 0}}.muted{{color:var(--muted)}}.ok{{color:var(--ok);font-weight:700}}.warn{{color:var(--warn);font-weight:700}}
.pill{{display:inline-block;background:#f3eadb;border-radius:999px;padding:1px 9px;font-size:12px;color:#6b4d22}}
.move{{border:1px solid var(--line);border-radius:10px;padding:10px 12px;margin:8px 0;background:#fffaf0}}.metric{{font-size:13px;margin:2px 0}}
pre{{white-space:pre-wrap;background:#f7efe0;border-radius:10px;padding:12px;font-size:12.5px;max-height:300px;overflow:auto}}
button.copy{{background:var(--gold);color:#fff;border:0;border-radius:8px;padding:7px 13px;cursor:pointer;font-weight:700}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px}}
@media(max-width:640px){{.wrap{{padding:10px}}section.card{{padding:12px}}}}
</style></head><body>
<header><h1>🧩 仿写桥接包 <span style="font-size:13px;opacity:.8">v{SKILL_VERSION}</span></h1>
<p>项目：{_esc(pack.get('label') or '—')} ｜ 生成：{_esc(pack.get('generated_at'))}</p>
<p>拆解是手段，仿写是目的：写前按它约束，写后按它验货。</p></header>
<div class="wrap">
<nav class="tabs"><button class="active" data-tab="all">全部</button><button data-tab="nar">1 写前约束卡</button><button data-tab="cod">2 章节施工模板</button><button data-tab="gap">3 换风格动刀清单</button></nav>
<section class="card" data-panel="all"><h2>📡 接入来源</h2><table><thead><tr><th>拆解产物</th><th>状态</th></tr></thead><tbody>{src_rows}</tbody></table>
<p class="muted">{_esc(pack.get('disclaimer'))}</p><button class="copy" id="copyMd">📋 复制完整写前约束（Markdown）</button></section>
<section class="card" data-panel="nar"><h2>1️⃣ 写前约束卡 · 叙述者</h2><ul>{nar_html}</ul>{fixed_html}
<p class="muted">约束来自 narrator-profile，自动候选优先于统计；写前拿它定声线，写后拿它查煽情度与禁忌。</p></section>
<section class="card" data-panel="cod"><h2>2️⃣ 章节施工模板 · 四级粒度作业台</h2><ul>{cod_rules}</ul>
<div class="grid"><div><h3>章型配方</h3><table><thead><tr><th>章型</th><th>数量</th><th>占比</th></tr></thead><tbody>{type_rows or '<tr><td colspan=3 class=muted>—</td></tr>'}</tbody></table></div>
<div><h3>章末钩子</h3><table><thead><tr><th>钩子</th><th>数量</th><th>占比</th></tr></thead><tbody>{hook_rows or '<tr><td colspan=3 class=muted>—</td></tr>'}</tbody></table></div></div>
<h3>L4 句段目标区间</h3><table><thead><tr><th>指标</th><th>抽样实测</th><th>施工目标区间</th></tr></thead><tbody>{l4_rows or '<tr><td colspan=3 class=muted>—</td></tr>'}</tbody></table>
<p class="muted">{_esc(cod.get('disclaimer') or '')}</p></section>
<section class="card" data-panel="gap"><h2>3️⃣ 换风格动刀清单</h2><ul>{gap_rules}</ul>{move_html or '<p class=muted>未生成 style-gap（跳过）</p>'}
<p class="muted">{_esc(sg.get('disclaimer') or '')}</p></section>
<section class="card" data-panel="all"><h2>⚠️ 提醒与边界</h2><ul>{warn_html}</ul>
<h3>写前 / 写后怎么用</h3><pre># 写前：coach brief 自动读本包
python -X utf8 scripts/coach.py brief "&lt;项目&gt;/deep-dive"
# 写后：300 字验货自动附带仿写桥接检查
python -X utf8 scripts/style_spec.py verify "&lt;项目&gt;/deep-dive" --draft "&lt;试稿.txt&gt;"
# 单独验货
python -X utf8 scripts/imitation_bridge.py check "&lt;项目&gt;" --draft "&lt;试稿.txt&gt;"</pre>
<pre id="mdRaw" style="display:none">{_esc(copy_text)}</pre></section>
</div>
<script>
document.querySelectorAll('nav.tabs button').forEach(function(btn){{
  btn.addEventListener('click',function(){{
    document.querySelectorAll('nav.tabs button').forEach(function(b){{b.classList.remove('active');}});
    btn.classList.add('active');
    var tab=btn.getAttribute('data-tab');
    document.querySelectorAll('section.card').forEach(function(sec){{
      var p=sec.getAttribute('data-panel');
      sec.classList.toggle('hidden', tab!=='all' && p!=='all' && p!==tab);
    }});
  }});
}});
var copyBtn=document.getElementById('copyMd');
if(copyBtn){{copyBtn.addEventListener('click',function(){{
  var raw=document.getElementById('mdRaw');
  var txt=raw?raw.textContent:'';
  if(navigator.clipboard){{navigator.clipboard.writeText(txt).then(function(){{copyBtn.textContent='✅ 已复制';setTimeout(function(){{copyBtn.textContent='📋 复制完整写前约束（Markdown）';}},1500);}});}}
}});}}
</script></body></html>
"""


def render_pack_md(pack: Dict[str, Any]) -> str:
    return _render_pack_md(pack)


def render_pack_html(pack: Dict[str, Any]) -> str:
    return _render_pack_html(pack)


# ---------------- CLI ----------------
def cmd_build(args: argparse.Namespace) -> int:
    pack = assemble_pack(args.target)
    if not pack.get("available"):
        if args.json:
            print(json.dumps(pack, ensure_ascii=False, indent=2))
        else:
            print("没有可用的拆解产物（narrator-profile / coding-report / style-gap 均未生成）")
            print("先跑：deep_dive.py narrator-profile build <项目>；deep_dive.py deep-coding build <项目> --tier 30；deep_dive.py style-gap build <目标> <旧作>")
        return 2
    if not args.no_write:
        pack = write_pack(args.target, pack)
    if args.json:
        print(json.dumps({k: pack[k] for k in ("label", "available", "sources", "warnings", "output_dir")}, ensure_ascii=False, indent=2))
    else:
        print(f"仿写桥接包：{pack.get('label')} ｜ 可用模块：" + "、".join(k for k, v in pack.get("sources", {}).items() if v.get("exists")))
        print(f"输出：{Path(pack['output_dir']) / 'imitation-pack.html'}")
        for w in pack.get("warnings") or []:
            print("提醒：" + w)
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    deep, _ = _resolve_deep(args.target)
    pack = load_pack_if_any(str(deep)) or assemble_pack(str(deep))
    if not pack.get("available"):
        print("没有可用的拆解产物，无法验货；先 build 仿写桥接包。")
        return 2
    dp = Path(args.draft).expanduser()
    if not dp.exists():
        print(f"找不到试稿：{dp}")
        return 2
    rep = check_draft(pack, dp.read_text(encoding="utf-8"))
    if args.json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    else:
        print(f"仿写桥接验货：{rep.get('label')} ｜ {rep.get('chars')} 字 ｜ {rep.get('verdict')}（pass {rep['counts']['pass']} / warn {rep['counts']['warn']} / info {rep['counts']['info']}）")
        for c in rep.get("checks") or []:
            if c.get("status") == "warn":
                print(f"⚠️ [{c['area']}] {c['label']}：{c['message']} → {c['advice']}")
        for c in rep.get("checks") or []:
            if c.get("status") == "pass":
                print(f"✅ [{c['area']}] {c['label']}：{c['message']}")
    return 1 if rep["counts"]["warn"] else 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="imitation_bridge.py", description="拆解 → 仿写桥接层：把叙述者规格卡/四级粒度作业台/换风格诊断卡压成写前约束与写后验货")
    ap.add_argument("--version", action="version", version=f"imitation_bridge.py {VERSION}")
    sub = ap.add_subparsers(dest="command", required=True)
    pb = sub.add_parser("build", help="生成 imitation-pack.{json,md,html}")
    pb.add_argument("target", help="项目目录或 deep-dive 目录")
    pb.add_argument("--no-write", action="store_true", help="只计算不落盘")
    pb.add_argument("--json", action="store_true")
    pb.set_defaults(func=cmd_build)
    pc = sub.add_parser("check", help="对试稿跑仿写桥接验货")
    pc.add_argument("target", help="项目目录或 deep-dive 目录")
    pc.add_argument("--draft", required=True, help="试稿 txt/md 文件")
    pc.add_argument("--json", action="store_true")
    pc.set_defaults(func=cmd_check)
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
