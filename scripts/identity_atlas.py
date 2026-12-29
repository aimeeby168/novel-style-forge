#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
identity_atlas.py — 种族·阶层·人生阶段·服化道图谱（v1.0）

输入：原文 txt + book-map + 可选 characters.json + identity/cards/*.json
输出：identity/identity-map.{json,md,html}、identity-brief.md
规则：原文没出现的种族/阶层不补造；模板只作校验表；一条证据最多 30 字。
"""
from __future__ import annotations

import argparse
import json
import re
import text_structure as ts
import config_loader as cfg
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

VERSION = "1.2"
SCHEMA = "novel-style-forge/identity-atlas@1"
_IT = cfg.load_asset("identity-taxonomy.json", {}) or {}
ALLOWED_DIMS = tuple(_IT.get("allowed_dims") or ())
ALLOWED_MODES = tuple(_IT.get("allowed_modes") or ())
COSTUME_SLOTS = tuple(_IT.get("costume_slots") or ())
SPECIES_LEXICON: List[Dict[str, Any]] = list(_IT.get("species_lexicon") or [])
LADDER_DEFS: List[Dict[str, Any]] = list(_IT.get("ladder_defs") or [])
DEFAULT_RULES = dict(_IT.get("default_rules") or {})
ANCIENT_TERMS = list(_IT.get("ancient_terms") or [])
MODERN_TERMS = list(_IT.get("modern_terms") or [])
RISK_TERMS = list(_IT.get("risk_terms") or [])


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _read_text(path: Path) -> str:
    for enc in ("utf-8", "utf-8-sig", "gb18030", "gbk"):
        try:
            return path.read_text(encoding=enc)
        except Exception:
            continue
    return path.read_text(encoding="utf-8", errors="ignore")


def _collect_source(source: str) -> Tuple[str, str]:
    p = Path(source).expanduser()
    if p.is_dir():
        files = sorted(list(p.glob("*.txt")))
        if not files:
            raise FileNotFoundError(f"目录内未找到 txt：{p}")
        parts = []
        for f in files:
            parts.append(_read_text(f))
        return "\n".join(parts), p.name
    return _read_text(p), p.name


def _split_chapters(text: str) -> List[Tuple[int, str, str]]:
    """使用统一章节解析（支持中文数字、回/节/卷/篇、Chapter N），失败时全文一章。"""
    rows = ts.split_chapters_tuple(text)
    return rows or [(1, "全文", text)]


def _sentences(chapters: Sequence[Tuple[int, str, str]]) -> List[Tuple[int, str, str]]:
    out = []
    for no, title, body in chapters:
        for s in re.split(r"(?<=[。！？!?；;])", body):
            s = s.strip()
            if len(s) >= 4:
                out.append((no, title, s))
    return out


def _quote(sent: str, needle: str = "", limit: int = 44) -> str:
    s = re.sub(r"\s+", "", sent)
    if needle and needle in s:
        idx = s.find(needle)
        start = max(0, idx - 16)
        return s[start:start + limit]
    return s[:limit]


def _find_ev(sents: Sequence[Tuple[int, str, str]], needles: Sequence[str], max_n: int = 2) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for no, title, s in sents:
        for nd in needles:
            if nd and nd in s:
                out.append({"chapter": no, "quote": _quote(s, nd)})
                break
        if len(out) >= max_n:
            break
    return out


def _book_label(book_map_path: str, fallback: str) -> str:
    if book_map_path:
        p = Path(book_map_path).expanduser()
        if p.is_file():
            try:
                d = _load_json(p)
                if isinstance(d, dict) and d.get("label"):
                    return str(d["label"])
            except Exception:
                pass
    return fallback


def _detect_mode(text: str) -> str:
    modern = sum(text.count(w) for w in ("手机", "公司", "汽车", "医院", "学校", "老板", "项目"))
    ancient = sum(text.count(w) for w in ("掌门", "宗主", "长老", "弟子", "宗门", "修真界", "灵气", "洞府"))
    if modern >= 20 and ancient >= 20:
        return "现代都市+修真（混合）"
    if modern >= 8 and modern > ancient:
        return "现代"
    if ancient >= 8:
        return "仙侠"
    return "混合"


def _clean_card_list(cards_arg: str, out_dir: Path) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    files: List[Path] = []
    if cards_arg:
        p = Path(cards_arg).expanduser()
        if not p.exists():
            raise FileNotFoundError(f"找不到人工卡：{p}")
        files = sorted(p.glob("*.json")) if p.is_dir() else [p]
    else:
        cdir = out_dir / "identity" / "cards"
        if cdir.is_dir():
            files = sorted(cdir.glob("*.json"))
    valid: List[Dict[str, Any]] = []
    bad: List[Dict[str, Any]] = []
    for f in files:
        try:
            d = _load_json(f)
            arr = d if isinstance(d, list) else [d]
            for card in arr:
                if isinstance(card, dict) and (card.get("title") or card.get("name")) and any(
                        k in card for k in ("species", "ladders", "characters", "rules", "setting_mode")):
                    valid.append(card)
                else:
                    bad.append({"file": str(f), "reason": "缺少 title 或有效段落（species/ladders/characters/rules）"})
        except Exception as e:
            bad.append({"file": str(f), "reason": f"JSON 解析失败：{e}"})
    return valid, bad


def _cross_card_paths(out_dir: Path, subdir: str) -> List[Path]:
    base = out_dir / subdir
    paths: List[Path] = []
    for cand in (base / "cards.json",):
        if cand.is_file():
            paths.append(cand)
    cdir = base / "cards"
    if cdir.is_dir():
        paths.extend(sorted(cdir.glob("*.json")))
    return paths


def _iter_card_items(paths: Sequence[Path]):
    for f in paths:
        try:
            data = _load_json(f)
        except Exception:
            continue
        if isinstance(data, dict) and isinstance(data.get("cards"), list):
            items = data["cards"]
        elif isinstance(data, list):
            items = data
        else:
            items = [data]
        for it in items:
            if isinstance(it, dict):
                yield f, it


def _load_cross_module_cards(out_dir: Path) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    """把 characters/cards 的 costume_profile、world/cards 的 species_optional /
    social_ladders_optional 转成 identity 人工卡，避免模板字段“填了不出报告”。

    人物卡/世界卡仍是原模块的正表；这里只做只读汇聚（merged_from 标明来源）。
    """
    cards: List[Dict[str, Any]] = []
    stats = {"characters": 0, "world": 0}
    char_cards: Dict[str, Dict[str, Any]] = {}

    def add_char(item: Dict[str, Any], source: str) -> None:
        name = str(item.get("name") or "").strip()
        if not name:
            return
        cp = item.get("costume_profile")
        if not isinstance(cp, dict):
            return
        stages = cp.get("stages") if isinstance(cp.get("stages"), list) else []
        palette = cp.get("palette") if isinstance(cp.get("palette"), dict) else {}
        if not stages and not palette and not cp.get("signature_item"):
            return
        cleaned: List[Dict[str, Any]] = []
        for st in stages:
            if not isinstance(st, dict):
                continue
            st2 = dict(st)
            st2.setdefault("canon_status", cp.get("canon_status") or item.get("canon_status") or "人工确认")
            st2.setdefault("merged_from", source)
            cleaned.append(st2)
        char_cards[name] = {
            "name": name,
            "role": item.get("identity") or item.get("narrative_function") or "",
            "palette": palette,
            "signature_item": cp.get("signature_item") or "",
            "setting_mode": cp.get("setting_mode") or item.get("setting_mode") or "",
            "canon_status": cp.get("canon_status") or item.get("canon_status") or "人工确认",
            "stages": cleaned,
            "merged_from": source,
        }

    # 1) characters/cards.json + characters/cards/*.json
    for f, item in _iter_card_items(_cross_card_paths(out_dir, "characters")):
        add_char(item, "characters/cards")
    # 2) characters.json 中由 characters scan 合并进角色的 costume_profile（如已有）
    cjson = out_dir / "characters" / "characters.json"
    if cjson.is_file():
        try:
            data = _load_json(cjson)
            for c in data.get("characters") or []:
                if isinstance(c, dict) and isinstance(c.get("costume_profile"), dict):
                    if str(c.get("name") or "").strip() not in char_cards:
                        add_char(c, "characters/characters.json")
        except Exception:
            pass
    if char_cards:
        cards.append({
            "title": "来自人物卡 / 世界卡的服化道字段（自动汇聚）",
            "setting_mode": next((x.get("setting_mode") for x in char_cards.values() if x.get("setting_mode")), ""),
            "characters": list(char_cards.values()),
        })
        stats["characters"] = len(char_cards)

    world_species: List[Dict[str, Any]] = []
    world_ladders: List[Dict[str, Any]] = []
    for _f, item in _iter_card_items(_cross_card_paths(out_dir, "world")):
        for sp in item.get("species_optional") or []:
            if isinstance(sp, dict) and str(sp.get("name") or "").strip():
                x = dict(sp)
                x.setdefault("canon_status", "人工确认")
                x["merged_from"] = "world/cards"
                world_species.append(x)
        for ld in item.get("social_ladders_optional") or []:
            if isinstance(ld, dict) and str(ld.get("name") or "").strip():
                x = dict(ld)
                x.setdefault("canon_status", "人工确认")
                x["merged_from"] = "world/cards"
                world_ladders.append(x)
    if world_species or world_ladders:
        cards.append({
            "title": "来自世界卡的可选种族/阶层字段（自动汇聚）",
            "species": world_species,
            "ladders": world_ladders,
        })
        stats["world"] = len(world_species) + len(world_ladders)

    return cards, stats


def _auto_species(text: str, sents: Sequence[Tuple[int, str, str]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for i, sp in enumerate(SPECIES_LEXICON, 1):
        names = [sp["name"]] + list(sp.get("aliases") or [])
        mentions = sum(text.count(n) for n in names if len(n) >= 2)
        if mentions <= 0:
            continue
        out.append({
            "id": f"sp{i:03d}", "name": sp["name"], "dimension": sp["dimension"], "genre_pack": sp["pack"],
            "aliases": [], "mentions": mentions, "present": True, "source": "自动线索",
            "traits": [], "hierarchy": list(sp.get("hierarchy") or []), "transformation": "",
            "narrative_use": [], "template_note": "；".join(sp.get("use") or []),
            "evidence": _find_ev(sents, names, 2), "canon_status": "原文线索", "gaps": [], "manual": False,
        })
    out.sort(key=lambda x: -x["mentions"])
    return out[:24]


def _auto_ladders(text: str, sents: Sequence[Tuple[int, str, str]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for i, ld in enumerate(LADDER_DEFS, 1):
        found: List[Dict[str, Any]] = []
        all_kw: List[str] = []
        for rank, (lname, kws) in enumerate(ld["levels"], 1):
            hit = [k for k in kws if text.count(k) > 0]
            if hit:
                found.append({"rank": rank, "name": lname, "desc": "原文出现：" + "、".join(hit)})
                all_kw.extend(hit)
        if not found:
            continue
        total = sum(text.count(k) for k in all_kw)
        out.append({
            "id": f"ld{i:03d}", "name": ld["name"], "scope": ld["scope"], "genre_pack": ld["pack"],
            "mentions": total, "present": True, "source": "自动线索",
            "present_levels": [x["name"] for x in found], "levels": found,
            "standard_levels": [x[0] for x in ld["levels"]],
            "evidence": _find_ev(sents, all_kw[:6], 2), "canon_status": "原文线索", "manual": False, "gaps": [],
        })
    return out


def _auto_chars(out_dir: Path) -> Dict[str, Any]:
    p = out_dir / "characters" / "characters.json"
    chars: List[Dict[str, Any]] = []
    if p.is_file():
        try:
            d = _load_json(p)
            for c in (d.get("characters") or [])[:16]:
                if not isinstance(c, dict):
                    continue
                timeline = c.get("timeline") or []
                nodes = []
                for t in timeline[:12]:
                    if not isinstance(t, dict):
                        continue
                    nodes.append({
                        "chapter": t.get("chapter_no") or t.get("chapter") or "",
                        "event": t.get("event") or t.get("change") or "",
                        "change": t.get("change") or "",
                    })
                chars.append({"name": c.get("name") or "", "role": c.get("narrative_function") or "",
                              "palette": {}, "signature_item": "", "stages": [], "auto_nodes": nodes, "manual": False})
        except Exception:
            pass
    return {"characters": chars}


def _stage_gaps(ch: Dict[str, Any], st: Dict[str, Any]) -> List[str]:
    gaps: List[str] = []
    outfit = st.get("outfit") or {}
    for k, lab in (("outer", "外衣"), ("hair", "发型")):
        if not str(outfit.get(k) or "").strip():
            gaps.append(f"{st.get('stage_id') or st.get('label') or '未命名阶段'} 缺{lab}")
    for k, lab in (("occasion", "场合"), ("narrative_function", "叙事功能")):
        if not str(st.get(k) or "").strip():
            gaps.append(f"{st.get('stage_id') or st.get('label') or '未命名阶段'} 缺{lab}")
    cs = str(st.get("canon_status") or "")
    if not cs:
        gaps.append(f"{st.get('stage_id') or '未命名阶段'} 缺 canon_status")
    elif not cs.startswith("自建") and not st.get("evidence"):
        gaps.append(f"{st.get('stage_id') or '未命名阶段'} 缺原文证据（或标自建设定）")
    return gaps


def _merge_cards(rep: Dict[str, Any], cards: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    bad: List[Dict[str, Any]] = []
    sp_map = {x["name"]: x for x in rep["species"]}
    ld_map = {x["name"]: x for x in rep["ladders"]}
    ch_map = {x["name"]: x for x in rep["characters"]}
    for card in cards:
        title = card.get("title") or "未命名人工卡"
        if card.get("setting_mode"):
            rep["setting_mode"] = str(card["setting_mode"])
            rep["meta"]["setting_mode"] = rep["setting_mode"]
        if isinstance(card.get("rules"), dict):
            rep["rules"].update(card["rules"])
        for sp in card.get("species") or []:
            if not isinstance(sp, dict):
                continue
            name = str(sp.get("name") or "").strip()
            dim = str(sp.get("dimension") or "").strip()
            if not name:
                bad.append({"card": title, "reason": "species 缺 name"})
                continue
            if dim not in ALLOWED_DIMS:
                bad.append({"card": title, "reason": f"species《{name}》dimension 必须是：{'/'.join(ALLOWED_DIMS)}"})
                continue
            target = sp_map.get(name)
            if target is None:
                target = {"id": f"sp{len(rep['species']) + 1:03d}", "name": name, "mentions": 0, "evidence": []}
                rep["species"].append(target)
                sp_map[name] = target
            target.update({k: v for k, v in sp.items() if v not in (None, "", [])})
            target["present"] = True
            target["source"] = "人工卡"
            target["manual"] = True
            target["canon_status"] = str(target.get("canon_status") or "人工确认")
            tg: List[str] = []
            if not target.get("traits"):
                tg.append("缺 traits（核心特征）")
            if not target.get("narrative_use"):
                tg.append("缺 narrative_use（叙事用途）")
            if not str(target.get("canon_status") or "").startswith("自建") and not target.get("evidence"):
                tg.append("缺原文证据（或标自建设定）")
            target["gaps"] = tg
        for ld in card.get("ladders") or []:
            if not isinstance(ld, dict):
                continue
            name = str(ld.get("name") or "").strip()
            if not name:
                bad.append({"card": title, "reason": "ladder 缺 name"})
                continue
            target = ld_map.get(name)
            if target is None:
                target = {"id": f"ld{len(rep['ladders']) + 1:03d}", "name": name, "mentions": 0, "evidence": []}
                rep["ladders"].append(target)
                ld_map[name] = target
            target.update({k: v for k, v in ld.items() if v not in (None, "", [])})
            target["present"] = True
            target["source"] = "人工卡"
            target["manual"] = True
            target["canon_status"] = str(target.get("canon_status") or "人工确认")
            tg: List[str] = []
            if not target.get("levels"):
                tg.append("缺 levels（层级表）")
            if not str(target.get("canon_status") or "").startswith("自建") and not target.get("evidence"):
                tg.append("缺原文证据（或标自建设定）")
            target["gaps"] = tg
        for ch in card.get("characters") or []:
            if not isinstance(ch, dict):
                continue
            name = str(ch.get("name") or "").strip()
            if not name:
                bad.append({"card": title, "reason": "character 缺 name"})
                continue
            target = ch_map.get(name)
            if target is None:
                target = {"name": name, "role": "", "palette": {}, "signature_item": "", "stages": [],
                          "auto_nodes": [], "manual": False}
                rep["characters"].append(target)
                ch_map[name] = target
            target.update({k: v for k, v in ch.items() if k != "stages" and v not in (None, "", [])})
            target["manual"] = True
            stages = ch.get("stages")
            if isinstance(stages, list):
                target["stages"] = stages
        for sg in card.get("suggestions") or []:
            if isinstance(sg, str) and sg.strip() and sg.strip() not in rep["suggestions"]:
                rep["suggestions"].append(sg.strip())
    # 人工卡重算角色阶段缺口
    for ch in rep["characters"]:
        if not ch.get("manual"):
            continue
        gs: List[str] = []
        for st in ch.get("stages") or []:
            if isinstance(st, dict):
                gs.extend(_stage_gaps(ch, st))
        ch["gaps"] = gs
        for st in ch.get("stages") or []:
            if isinstance(st, dict):
                st["gaps"] = _stage_gaps(ch, st)
    return bad


def _all_stages(rep: Dict[str, Any]) -> List[Tuple[Dict[str, Any], Dict[str, Any]]]:
    out = []
    for ch in rep["characters"]:
        for st in ch.get("stages") or []:
            if isinstance(st, dict):
                out.append((ch, st))
    return out


def _audit(rep: Dict[str, Any]) -> List[Dict[str, Any]]:
    audit: List[Dict[str, Any]] = []
    mode = str(rep.get("setting_mode") or "混合")
    stages = _all_stages(rep)
    all_text = " ".join(json.dumps(st, ensure_ascii=False) for _, st in stages)
    ancient = sum(all_text.count(w) for w in ANCIENT_TERMS)
    modern = sum(all_text.count(w) for w in MODERN_TERMS)
    if not stages:
        st_mode = "unknown"
        f_mode = "尚未录入人工服装阶段卡，无法判断设定模式是否穿帮。"
    elif "混合" in mode or "仙侠" in mode and "现代" in mode:
        st_mode = "pass"
        f_mode = f"设定模式={mode}；阶段卡中古风词 {ancient} 次、现代词 {modern} 次，混合模式允许并存，但需逐阶段核对。"
    elif ("现代" in mode) and ancient > 0 and modern == 0:
        st_mode = "warn"
        f_mode = f"设定模式={mode}，但阶段卡出现古风服装词 {ancient} 次且无现代词，可能穿帮。"
    elif ("仙侠" in mode or "古代" in mode) and modern > 0 and ancient == 0:
        st_mode = "warn"
        f_mode = f"设定模式={mode}，但阶段卡出现现代服装词 {modern} 次且无古风词，可能穿帮。"
    else:
        st_mode = "pass" if stages else "unknown"
        f_mode = f"设定模式={mode}；古风词 {ancient} 次 / 现代词 {modern} 次。"
    audit.append({"id": "setting_mode_fit", "question": "服装是否符合本书设定模式（仙侠/古代/现代/混合）？", "status": st_mode,
                  "finding": f_mode, "suggestion": "先定 setting_mode；穿越/古今混搭只允许出现在有设定的角色或阶段，普通角色不要跨时代穿帮。"})

    risky: List[str] = []
    for ch, st in stages:
        age = str(st.get("age_text") or "")
        outfit = st.get("outfit") or {}
        under = str(outfit.get("under") or "")
        minor = ("未成年" in age) or ("未满18" in age) or any(int(m) < 18 for m in re.findall(r"(\d{1,2})\s*岁", age))
        if minor and under.strip():
            risky.append(f"{ch.get('name')}·{st.get('label')}：未成年阶段填写了贴身层")
        blob = json.dumps(st, ensure_ascii=False)
        if any(w in blob for w in RISK_TERMS):
            risky.append(f"{ch.get('name')}·{st.get('label')}：出现高风险/露骨词")
    audit.append({"id": "platform_safety", "question": "贴身层/身体描写是否克制、合规，未成年是否被保护？", "status": "warn" if risky else ("pass" if stages else "unknown"),
                  "finding": "；".join(risky[:6]) if risky else ("阶段卡未见未成年贴身层或露骨词。" if stages else "尚未录入阶段卡。"),
                  "suggestion": "贴身层默认折叠、按需填写；未成年角色不写贴身层；番茄向避免露骨身体描写，妖族/魔族不等于暴露。"})

    dims_bad = [x.get("name") for x in rep["species"] if x.get("dimension") not in ALLOWED_DIMS]
    audit.append({"id": "species_dimension", "question": "种族是否按“血统/形态/阵营/位阶”四维分开，避免混用？", "status": "warn" if dims_bad else ("pass" if rep["species"] else "unknown"),
                  "finding": ("维度异常：" + "、".join(dims_bad)) if dims_bad else (f"共 {len(rep['species'])} 个种族/类别候选，维度均合法。" if rep["species"] else "未检出种族候选或人工卡。"),
                  "suggestion": "神族/神境、鬼族/鬼修/僵尸、妖族/兽族、魔族/堕魔要分开；仙/神/圣若指境界不得写成血统族裔。"})

    ld_bad = [x.get("name") for x in rep["ladders"] if not x.get("levels")]
    audit.append({"id": "ladder_coverage", "question": "组织/弟子阶梯是否有层级与原文线索？", "status": "warn" if ld_bad else ("pass" if rep["ladders"] else "unknown"),
                  "finding": ("缺层级：" + "、".join(ld_bad)) if ld_bad else (f"共 {len(rep['ladders'])} 套阶梯/阶层。" if rep["ladders"] else "未检出组织阶梯。"),
                  "suggestion": "自动阶梯只代表原文出现该词，不等于本书正式分级；请用人工卡标注本书实际生效的层级与待遇差异。"})

    manual_chars = [c for c in rep["characters"] if c.get("manual") and c.get("stages")]
    c_gaps = sum(len(c.get("gaps") or []) for c in manual_chars)
    no_palette = [c["name"] for c in manual_chars if not (c.get("palette") or {}).get("primary")]
    sig_missing = []
    for c in manual_chars:
        sig = str(c.get("signature_item") or "").strip()
        if sig:
            acc = " ".join(str(((s.get("outfit") or {}).get("accessories")) or "") for s in c.get("stages") or [])
            if sig and sig not in acc:
                sig_missing.append(c["name"])
    if not manual_chars:
        c_status = "unknown"; c_find = "尚未录入人工服化道阶段卡。"
    elif c_gaps:
        c_status = "warn"; c_find = f"人工阶段卡有 {c_gaps} 条缺口。"
    elif no_palette or sig_missing:
        c_status = "warn"; c_find = f"缺三色主色：{'、'.join(no_palette) or '无'}；信物未在配饰出现：{'、'.join(sig_missing) or '无'}。"
    else:
        c_status = "pass"; c_find = f"{len(manual_chars)} 个角色、{len(stages)} 个阶段的服化道字段与信物衔接完整。"
    audit.append({"id": "costume_continuity", "question": "服装阶段是否完整、三色/信物是否贯穿？", "status": c_status,
                  "finding": c_find, "suggestion": "每个角色先定主/辅/点缀色与一件信物；阶段变化只调材质、轮廓、磨损与场合，不要无故换色系或丢信物。"})

    life_bad = []
    for c in manual_chars:
        stages_c = len(c.get("stages") or [])
        if stages_c < 3:
            life_bad.append(f"{c['name']}仅 {stages_c} 阶段")
        for st in c.get("stages") or []:
            if not str(st.get("label") or "").strip():
                life_bad.append(f"{c['name']}阶段缺 label")
    audit.append({"id": "lifecycle_nodes", "question": "主要角色是否有清楚的人生阶段/转折节点？", "status": "warn" if life_bad else ("pass" if manual_chars else "unknown"),
                  "finding": "；".join(life_bad[:6]) if life_bad else (f"{len(manual_chars)} 个角色已录入阶段卡（建议主要角色 6–12 节点）。" if manual_chars else "尚未录入人生阶段卡。"),
                  "suggestion": "以 12 节点为上限模板：出身/启蒙/成长/历练/大劫/巅峰/归途；按题材裁剪到 6–12 个，不为凑节点硬编剧情。"})

    canon_missing = []
    for sp in rep["species"]:
        if not str(sp.get("canon_status") or "").strip():
            canon_missing.append("种族·" + str(sp.get("name")))
    for ld in rep["ladders"]:
        if not str(ld.get("canon_status") or "").strip():
            canon_missing.append("阶层·" + str(ld.get("name")))
    for ch, st in stages:
        if not str(st.get("canon_status") or "").strip():
            canon_missing.append(f"服装·{ch.get('name')}·{st.get('label')}")
    audit.append({"id": "canon_labeling", "question": "原文设定与仿写自建是否分开标注？", "status": "warn" if canon_missing else ("pass" if (rep["species"] or rep["ladders"] or stages) else "unknown"),
                  "finding": ("缺 canon_status：" + "、".join(canon_missing[:6])) if canon_missing else "所有种族/阶层/阶段均有 canon_status。",
                  "suggestion": "拆解报告只写有原文证据的内容；仿写阶段用模板补设定时统一标“自建设定”，不要冒充原著。"})
    return audit


_COSTUME_GARMENT = ("旗袍", "长袍", "道袍", "僧袍", "官服", "制服", "白大褂", "衬衫", "西装", "T恤", "夹克",
                    "风衣", "连衣裙", "牛仔裤", "马靴", "靴子", "皮鞋", "运动鞋", "斗篷", "披风", "貂裘",
                    "兽皮", "甲胄", "战甲", "长裙", "短裙", "半身裙", "裙", "长袍子", "袍子", "衣衫", "上衣")
_COSTUME_HAIR = ("马尾", "发髻", "长发", "短发", "卷发", "束发", "披发", "寸头", "发簪", "盘发", "短发")
_COSTUME_ACC = ("玉簪", "耳环", "项链", "手镯", "戒指", "玉佩", "腰牌", "面具", "面纱", "披帛", "腰坠")
_COLOR = "白黑红青紫金银灰蓝绿黄褐粉"
_ROLE_WORDS = {"宗主", "师尊", "皇帝", "邪魔", "怪物", "长老", "掌门", "族长", "将军", "公主",
               "圣女", "圣子", "城主", "少爷", "小姐", "先生", "前辈", "师兄", "师姐"}
_ROLE_SUFFIX = ("宗主", "师尊", "长老", "掌门", "族长", "便", "们")


def _auto_costume(characters: List[Dict[str, Any]], sents: Sequence[Tuple[int, str, str]],
                  limit: int = 12) -> int:
    """自动层服装阶段：只从“角色名 + 颜色/衣饰词”同句里抓视觉锚点，按章节位置切早/中/晚三段。
    产出标 canon_status=原文线索、带章节与短引文；缺的字段写“原文未提及”，不补造。"""
    if not characters:
        return 0
    ranked = sorted(characters, key=lambda c: -int(c.get("mentions") or 0))[:limit]
    made = 0
    for ch in ranked:
        name = str(ch.get("name") or "")
        if len(name) < 2 or name in _ROLE_WORDS or name.endswith(_ROLE_SUFFIX):
            continue
        hits: List[Tuple[int, str, str]] = []
        cue_re = re.compile(
            re.escape(name) + r".{0,4}?(穿着|身着|身穿|一身|换上|换了一身|披着|围着|系着|戴着|披了|戴了)"
            r"(.{0,12}?)(" + "|".join(_COSTUME_GARMENT + _COSTUME_HAIR) + ")")
        for no, _title, sent in sents:
            if name not in sent:
                continue
            # 必须“角色名 + 穿衣动词 + 衣饰词”连读；同句里别人的衣服不算到本人头上
            m = cue_re.search(sent)
            if not m:
                continue
            frag = m.group(0)
            if any(bad in frag for bad in ("那种", "级别", "一样", "似的")):
                continue
            hits.append((no, sent.strip(), frag))
        if len(hits) < 3:
            continue
        seen = set()
        uniq = []
        for no, s, frag in hits:
            key = (no, s[:30])
            if key in seen:
                continue
            seen.add(key)
            uniq.append((no, s, frag))
        if len(uniq) < 3:
            continue
        lo, hi = uniq[0][0], uniq[-1][0]
        span = max(1, hi - lo + 1)
        buckets: List[List[Tuple[int, str, str]]] = [[], [], []]
        for no, s, frag in uniq:
            idx = min(2, int((no - lo) / span * 3))
            buckets[idx].append((no, s, frag))
        stages: List[Dict[str, Any]] = []
        labels = ("早段", "中段", "晚段")
        for i, bucket in enumerate(buckets):
            if not bucket:
                continue
            # 选信息量最大的一句：有色 + 有衣饰词
            def score(item: Tuple[int, str, str]) -> int:
                _no, _s, frag = item
                sc = 0
                if re.search(f"[{_COLOR}]", frag):
                    sc += 2
                if any(g in frag for g in _COSTUME_GARMENT):
                    sc += 1
                if any(h in frag for h in _COSTUME_HAIR):
                    sc += 1
                return sc
            no, sent, frag = max(bucket, key=score)
            win = frag
            outer = ""
            m2 = re.search(f"([{_COLOR}])(.{{0,4}}?)({'|'.join(_COSTUME_GARMENT)})", win)
            if m2:
                outer = f"{m2.group(1)}{m2.group(2)}{m2.group(3)}"
            else:
                g = next((g for g in _COSTUME_GARMENT if g in win), "")
                outer = g or "原文未提及"
            hair = next((h for h in _COSTUME_HAIR if h in win), "原文未提及")
            acc = next((a for a in _COSTUME_ACC if a in win), "原文未提及")
            shoes = "马靴" if "马靴" in win else ("靴子" if "靴" in win else "原文未提及")
            occasion = "日常（自动线索）"
            for cue, lab in (("战", "交战/对峙"), ("宴", "宴席"), ("婚", "婚仪"), ("葬", "丧仪"),
                             ("医", "行医/救人"), ("宗门", "宗门场合"), ("拍卖", "拍卖/交易")):
                if cue in sent:
                    occasion = lab + "（自动线索）"
                    break
            stages.append({
                "stage_id": f"{i + 1}-{no}",
                "label": f"阶段{i + 1}（{labels[i]}·约第{no}章）",
                "age_text": "原文未提及", "realm": "原文未提及", "map": "原文未提及",
                "outfit": {"outer": outer, "mid": "原文未提及", "inner": "", "bottom": "原文未提及",
                           "shoes": shoes, "hair": hair, "accessory": acc},
                "palette": {}, "signature_item": acc if acc != "原文未提及" else "",
                "occasion": occasion,
                "narrative_function": "身份/处境/心境的外化（自动线索，待人工确认）",
                "key_events": [], "turning_point": "原文未提及",
                "evidence": [{"chapter": no, "quote": _quote(sent, limit=44)}],
                "canon_status": "原文线索", "source": "自动线索", "gaps": [],
            })
        if stages:
            ch["stages"] = stages
            ch["costume_auto"] = True
            made += len(stages)
    return made


def analyze(source: str, book_map: str, out_dir: Path, cards_arg: str = "") -> Dict[str, Any]:
    text, src_name = _collect_source(source)
    chapters = _split_chapters(text)
    sents = _sentences(chapters)
    label = _book_label(book_map, src_name)
    out_dir = Path(out_dir)
    species = _auto_species(text, sents)
    ladders = _auto_ladders(text, sents)
    chars_doc = _auto_chars(out_dir)
    # 自动层先给服装阶段打底（只抓同句视觉锚点），人工卡再覆盖
    _auto_costume(chars_doc["characters"], sents)
    rep: Dict[str, Any] = {
        "schema": SCHEMA, "generator": f"identity_atlas.py v{VERSION}", "generated_at": _now(),
        "meta": {"label": label, "source_file": src_name, "chapters": len(chapters), "setting_mode": _detect_mode(text),
                 "mode_auto": _detect_mode(text)},
        "setting_mode": "", "rules": dict(DEFAULT_RULES), "species": species, "ladders": ladders,
        "characters": chars_doc["characters"], "summary": {}, "audit": [], "gaps": [], "suggestions": [],
        "manual": {"cards_loaded": 0, "cards_valid": 0, "bad_cards": 0, "warnings": []},
    }
    rep["setting_mode"] = rep["meta"]["setting_mode"]
    cards, bad_load = _clean_card_list(cards_arg, out_dir)
    ext_cards, ext_stats = _load_cross_module_cards(out_dir)
    all_cards = ext_cards + cards
    bad_apply = _merge_cards(rep, all_cards) if all_cards else []
    bad_all = bad_load + bad_apply
    loaded = len(all_cards)
    rep["manual"] = {
        "cards_loaded": loaded,
        "cards_valid": max(0, loaded - len(bad_all)),
        "bad_cards": len(bad_all),
        "external_cards": len(ext_cards),
        "external_sources": ext_stats,
        "warnings": bad_all,
    }
    rep["meta"]["setting_mode"] = rep["setting_mode"]

    if not any(s.startswith("先") for s in rep["suggestions"]):
        if not _all_stages(rep):
            rep["suggestions"].insert(0, "先为 2–3 个核心角色各补 3–6 个阶段的服装卡；不追求一次填满 12 节点，先把主角的出身/成名/大劫/结局四个转折定住。")
    if species and not any(x.get("manual") for x in species):
        rep["suggestions"].append("种族候选都来自原文关键词（自动线索），尚未人工确认维度；请用 identity-card 标明 血统/形态/阵营/位阶，原文未出现的不要补造。")
    if rep["gaps"] == []:
        rep["gaps"] = []
    for c in rep["characters"]:
        rep["gaps"].extend(c.get("gaps") or [])
    for x in species + ladders:
        rep["gaps"].extend(x.get("gaps") or [])
    rep["suggestions"].append("正文不要报菜名：每场只抓 1 个视觉锚点 + 1 个变化（袖口磨白、靴底泥、发簪歪、披风一拢），让服装服务身份、处境、性格与时间线。")
    rep["suggestions"].append("颜色制度每本书自定（宗门色/皇族色/丧服色/魔道色），不要跨书把“白=仙/丧”“红=魔/婚”写死；颜色判断挂章节证据。")
    rep["suggestions"].append("贴身层默认折叠不展示；只在疗伤/搜身/换洗/落水/易容/囚禁等剧情需要时写，未成年角色不写贴身层。")
    rep["suggestions"].append("种族库分题材包（东方仙侠/西幻/科幻/都市异能），只启用与本书相关的包；弟子阶梯只作校验表，不替代原文实际层级。")
    rep["audit"] = _audit(rep)
    rep["gaps"] = []
    for x in species + ladders:
        rep["gaps"].extend(x.get("gaps") or [])
    for c in rep["characters"]:
        rep["gaps"].extend(c.get("gaps") or [])
    rep["summary"] = {
        "setting_mode": rep["setting_mode"], "species": len(species), "species_manual": sum(1 for x in species if x.get("manual")),
        "ladders": len(ladders), "ladders_manual": sum(1 for x in ladders if x.get("manual")),
        "characters": len(rep["characters"]), "costumed_characters": sum(1 for c in rep["characters"] if c.get("stages")),
        "stages": len(_all_stages(rep)), "gaps": len(rep["gaps"]),
        "cards_loaded": loaded, "cards_valid": rep["manual"]["cards_valid"], "bad_cards": len(bad_all),
        "external_cards": len(ext_cards), "external_costume_characters": ext_stats.get("characters", 0),
        "external_world_items": ext_stats.get("world", 0),
    }
    return rep


def _esc(v: Any) -> str:
    return (str(v if v is not None else "").replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _md(v: Any) -> str:
    return str(v if v is not None else "").replace("|", "／").replace("\n", " ")


def _stage_tbl(c: Dict[str, Any]) -> List[str]:
    L = [f"### {c.get('name')}", "", f"- 定位：{c.get('role') or '未填写'}｜三色：{(c.get('palette') or {}).get('primary') or '未填'}/{(c.get('palette') or {}).get('secondary') or '未填'}/{(c.get('palette') or {}).get('accent') or '未填'}｜信物：{c.get('signature_item') or '未填'}", ""]
    L.append("| 阶段 | 年龄/时期 | 场合 | 外衣 | 中层 | 内层 | 下装 | 鞋袜 | 发型 | 配饰 | 叙事功能 | 来源 |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for st in c.get("stages") or []:
        o = st.get("outfit") or {}
        L.append("| " + " | ".join(_md(x) for x in [
            st.get("label") or st.get("stage_id") or "", st.get("age_text") or "", st.get("occasion") or "",
            o.get("outer") or "", o.get("middle") or "", o.get("inner") or "", o.get("lower") or "",
            (o.get("shoes") or "") + " " + (o.get("socks") or ""), o.get("hair") or "", o.get("accessories") or "",
            st.get("narrative_function") or "", st.get("canon_status") or "未标",
        ]) + " |")
    L.append("")
    return L


def render_md(rep: Dict[str, Any]) -> str:
    s = rep["summary"]
    L = [f"# 种族·阶层·人生阶段·服化道图谱 · {rep['meta'].get('label')}", "",
         f"- 设定模式：{rep['setting_mode']}｜{rep['meta'].get('chapters')} 章｜种族/类别 {s['species']}（人工 {s['species_manual']}）｜阶梯 {s['ladders']}（人工 {s['ladders_manual']}）｜角色 {s['characters']}（有服装卡 {s['costumed_characters']}）｜服装阶段 {s['stages']}｜缺口 {s['gaps']}｜人工卡 {s['cards_valid']} 张（坏卡 {s['bad_cards']}）",
         "- 规则：只记录原文出现的设定；模板只作校验表；颜色制度/弟子阶梯/人生阶段不跨书硬套；贴身层可选、默认不展示、未成年不填。", "",
         "## 一、种族与类别（四维）", "", "| ID | 名称 | 维度 | 题材包 | 次数 | 核心特征 | 内部层级 | 来源 |", "|---|---|---|---|---:|---|---|---|"]
    for x in rep["species"]:
        L.append("| " + " | ".join(_md(v) for v in [x.get("id"), x.get("name"), x.get("dimension"), x.get("genre_pack"), x.get("mentions", 0),
                 "；".join(x.get("traits") or []) or "待人工核对", "→".join(x.get("hierarchy") or []) or "—", x.get("canon_status")]) + " |")
    L += ["", "## 二、组织与弟子阶梯", "", "| ID | 名称 | 范围 | 本书出现的层级 | 来源 |", "|---|---|---|---|---|"]
    for x in rep["ladders"]:
        L.append("| " + " | ".join(_md(v) for v in [x.get("id"), x.get("name"), x.get("scope"),
                 "→".join(x.get("present_levels") or [l.get("name", "") for l in x.get("levels") or []]), x.get("canon_status")]) + " |")
    L += ["", "## 三、角色人生阶段", ""]
    for c in rep["characters"]:
        nodes = c.get("stages") or []
        if nodes:
            L.append(f"### {c.get('name')}（{len(nodes)} 阶段）")
            for st in nodes:
                L.append(f"- **{st.get('label')}**｜{st.get('age_text') or '—'}｜{st.get('occasion') or '—'}｜{st.get('narrative_function') or ''}")
            L.append("")
        elif c.get("auto_nodes"):
            L.append(f"- {c.get('name')}：自动时间线 {len(c.get('auto_nodes'))} 节点（用人工卡补 6–12 阶段）")
    L += ["## 四、服化道阶段表", ""]
    for c in rep["characters"]:
        if c.get("stages"):
            L += _stage_tbl(c)
    L += ["## 五、自洽审计", ""]
    for a in rep["audit"]:
        L.append(f"- [{a['status']}] {a['question']}：{a['finding']} → {a['suggestion']}")
    L += ["", "## 六、缺口与建议", ""]
    if rep["gaps"]:
        for g in rep["gaps"]:
            L.append(f"- {g}")
    else:
        L.append("- 暂无全局缺口。")
    L.append("")
    for sg in rep["suggestions"]:
        L.append(f"- {sg}")
    return "\n".join(L) + "\n"


def render_brief(rep: Dict[str, Any]) -> str:
    s = rep["summary"]
    L = [f"# 种族·阶层·阶段一页版 · {rep['meta'].get('label')}", "",
         f"- 模式：{rep['setting_mode']}｜种族 {s['species']}｜阶梯 {s['ladders']}｜角色 {s['characters']}｜服装阶段 {s['stages']}｜缺口 {s['gaps']}",
         "", "## 有原文线索的种族"]
    for x in rep["species"][:10]:
        L.append(f"- {x['name']}（{x['dimension']}）｜{x.get('mentions', 0)} 次")
    L.append("")
    L.append("## 有原文线索的阶梯")
    for x in rep["ladders"][:10]:
        L.append(f"- {x['name']}：{'→'.join(x.get('present_levels') or [])}")
    L.append("")
    L.append("## 提醒")
    for a in rep["audit"]:
        if a["status"] in ("warn", "unknown"):
            L.append(f"- [{a['status']}] {a['question']}：{a['finding']}")
    return "\n".join(L) + "\n"


def render_html(rep: Dict[str, Any]) -> str:
    s = rep["summary"]
    label = rep["meta"].get("label") or ""
    css = """
:root{--bg:#f6f1e7;--card:#fffdf8;--ink:#241c14;--muted:#6f6253;--line:#e2d6c2;--gold:#9a6a2f;--ok:#2e6b4f;--warn:#986417;--bad:#a23b2a}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.7 -apple-system,BlinkMacSystemFont,"Segoe UI","Microsoft YaHei",sans-serif}
.wrap{max-width:1180px;margin:0 auto;padding:18px 16px 40px}header h1{font-size:22px;margin:0 0 6px}header p{margin:4px 0;color:var(--muted)}.nav{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0 14px}.nav a{font-size:12px;background:#fff;border:1px solid var(--line);border-radius:999px;padding:4px 10px;color:var(--ink);text-decoration:none}
.stats{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:8px;margin:12px 0}.stat{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:10px;text-align:center}.stat b{display:block;font-size:20px;color:var(--gold)}.stat span{font-size:12px;color:var(--muted)}
.tabs{display:flex;flex-wrap:wrap;gap:6px;margin:12px 0}.tab{border:1px solid var(--line);background:#fff;border-radius:999px;padding:6px 12px;cursor:pointer;font-size:13px}.tab.active{background:var(--gold);color:#fff;border-color:var(--gold)}
.panel{display:none}.panel.active{display:block}.box{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 16px;margin:10px 0}.box h2{font-size:16px;margin:0 0 8px}.box h3{font-size:14px;margin:12px 0 6px}
table{width:100%;border-collapse:collapse;font-size:12.5px;margin:8px 0;background:#fff}th,td{border:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}th{background:#f4ead9}.small{font-size:12px;color:var(--muted)}.chip{display:inline-block;font-size:11px;padding:2px 8px;border-radius:999px;background:#f1e8d7;margin-right:4px}.chip.pass{background:#e0efe5;color:var(--ok)}.chip.warn{background:#f7e6c8;color:var(--warn)}.chip.unknown{background:#eee;color:#555}
.entry{border:1px solid var(--line);border-radius:12px;background:#fff;padding:11px 13px;margin:8px 0}.gallery{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:10px}.pal{display:flex;gap:6px;flex-wrap:wrap}.swatch{font-size:11px;padding:2px 8px;border:1px solid var(--line);border-radius:999px;background:#fff}
details{margin:6px 0}summary{cursor:pointer;font-weight:600}.search{width:100%;padding:8px 10px;border:1px solid var(--line);border-radius:10px;margin:6px 0;font-size:13px}
@media(max-width:760px){.stats{grid-template-columns:repeat(3,1fr)}.wrap{padding:12px 10px 30px}}
"""
    L = [f"<!DOCTYPE html><html lang='zh-CN'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>",
         f"<title>种族·阶层·阶段·服化道 · {_esc(label)}</title><style>{css}</style></head><body><div class='wrap'>",
         f"<header><h1>🧬 《{_esc(label)}》种族·阶层·人生阶段·服化道图谱</h1>",
         "<p>四维种族（血统/形态/阵营/位阶）+ 组织阶梯 + 人生阶段 + 服化道连续性；只记录原文线索，模板只作校验表。</p>",
         "<div class='nav'><a href='../index.html'>🧭 项目总览</a><a href='../characters/characters-map.html'>👤 人物图谱</a><a href='../world/world-map.html'>🗺️ 世界地图</a><a href='../arts/arts-map.html'>🏯 百艺体系</a><a href='../martial-manual/manual-map.html'>📜 武功秘籍</a><a href='../coach/coach-map.html'>🎯 仿写陪练</a></div></header>",
         "<div class='stats'>"]
    for val, lab in ((s['species'], "种族/类别"), (s['ladders'], "组织阶梯"), (s['characters'], "角色"), (s['stages'], "服装阶段"), (s['gaps'], "缺口"), (s['cards_valid'], "人工卡")):
        L.append(f"<div class='stat'><b>{_esc(val)}</b><span>{_esc(lab)}</span></div>")
    L.append("</div><div class='tabs'>")
    tabs = [("overview", "📌 总览"), ("species", "🧬 种族"), ("ladders", "🏯 阶层"), ("life", "🕰️ 人生阶段"), ("costume", "👘 服化道"), ("gaps", "🧩 缺口与审计")]
    for i, (tid, txt) in enumerate(tabs):
        L.append(f"<button class='tab{' active' if i == 0 else ''}' data-tab='{tid}'>{txt}</button>")
    L.append("</div>")

    # overview
    L.append("<div id='overview' class='panel active'>")
    L.append(f"<section class='box'><h2>⚙️ 设定模式与规则</h2><p><span class='chip warn'>{_esc(rep['setting_mode'])}</span> <span class='small'>自动判断：{_esc(rep['meta'].get('mode_auto'))}</span></p><ul>")
    for k, v in rep["rules"].items():
        L.append(f"<li><b>{_esc(k)}</b>：{_esc(v)}</li>")
    L.append("</ul></section>")
    L.append("<section class='box'><h2>🧭 使用顺序</h2><ol><li>先看种族候选与原文证据，确认维度（血统/形态/阵营/位阶），原文没出现的别补。</li><li>再看组织阶梯，只把本书实际出现的层级标为有效；弟子待遇看资源/功法/师承/继承权。</li><li>给主要角色补 6–12 个阶段（或先补 4 个关键转折），用 <code>stage_id</code> 关联服装与世界观。</li><li>服化道每场只抓 1 个视觉锚点 + 1 个变化；贴身层默认折叠。</li></ol></section>")
    L.append("</div>")

    # species
    L.append("<div id='species' class='panel'><section class='box'><h2>🧬 种族与类别（四维）</h2><input class='search' id='speciesQ' placeholder='搜索种族/维度/特征…'><div id='speciesList'>")
    for x in rep["species"]:
        ev = "；".join(f"第{e.get('chapter')}章 {e.get('quote', '')}" for e in (x.get("evidence") or [])[:2])
        L.append(f"<div class='entry' data-search='{_esc(x.get('name'))} {_esc(x.get('dimension'))} {_esc(' '.join(x.get('traits') or []))}'>")
        L.append(f"<b>{_esc(x.get('name'))}</b> <span class='chip'>{_esc(x.get('dimension'))}</span> <span class='chip'>{_esc(x.get('genre_pack'))}</span> <span class='small'>{_esc(x.get('mentions', 0))} 次｜{_esc(x.get('canon_status'))}</span>")
        L.append(f"<div class='small'>特征：{_esc('；'.join(x.get('traits') or []) or '待人工核对')}｜层级：{_esc('→'.join(x.get('hierarchy') or []) or '—')}</div>")
        L.append(f"<div class='small'>叙事用途：{_esc('；'.join(x.get('narrative_use') or []) or x.get('template_note') or '待人工核对')}</div>")
        if ev:
            L.append(f"<div class='small'>原文：{_esc(ev)}</div>")
        L.append("</div>")
    L.append("</div></section></div>")

    # ladders
    L.append("<div id='ladders' class='panel'><section class='box'><h2>🏯 组织与弟子阶梯</h2><input class='search' id='ladderQ' placeholder='搜索阶梯/层级…'><div id='ladderList'>")
    for x in rep["ladders"]:
        levels = x.get("levels") or []
        L.append(f"<div class='entry' data-search='{_esc(x.get('name'))} {_esc(x.get('scope'))} {_esc(' '.join(str(l.get('name', '')) for l in levels))}'>")
        L.append(f"<b>{_esc(x.get('name'))}</b> <span class='chip'>{_esc(x.get('scope'))}</span> <span class='small'>{_esc(x.get('canon_status'))}｜{_esc(x.get('mentions', 0))} 次</span>")
        L.append("<div class='small'>" + " → ".join(_esc(l.get("name", "")) for l in levels) + "</div>")
        if x.get("standard_levels"):
            L.append(f"<div class='small'>模板参考：{_esc(' → '.join(x.get('standard_levels') or []))}</div>")
        ev = "；".join(f"第{e.get('chapter')}章 {e.get('quote', '')}" for e in (x.get("evidence") or [])[:2])
        if ev:
            L.append(f"<div class='small'>原文：{_esc(ev)}</div>")
        L.append("</div>")
    L.append("</div></section></div>")

    # life
    L.append("<div id='life' class='panel'><section class='box'><h2>🕰️ 人生阶段（12 节点模板，按题材裁剪 6–12）</h2><input class='search' id='lifeQ' placeholder='搜索角色/阶段…'><div id='lifeList'>")
    for c in rep["characters"]:
        stages = c.get("stages") or []
        if not stages and not c.get("auto_nodes"):
            continue
        L.append(f"<div class='entry' data-search='{_esc(c.get('name'))} {_esc(c.get('role'))}'>")
        L.append(f"<b>{_esc(c.get('name'))}</b> <span class='chip'>{_esc(c.get('role') or '角色')}</span> <span class='small'>{'服装阶段 ' + str(len(stages)) if stages else '自动时间线 ' + str(len(c.get('auto_nodes') or []))}</span>")
        if stages:
            L.append("<ol>" + "".join(f"<li><b>{_esc(st.get('label'))}</b>（{_esc(st.get('age_text') or '—')}）— {_esc(st.get('occasion') or '')}｜{_esc(st.get('narrative_function') or '')}</li>" for st in stages) + "</ol>")
        else:
            L.append("<ul>" + "".join(f"<li>第{_esc(n.get('chapter'))}章：{_esc(n.get('event') or n.get('change'))}</li>" for n in (c.get("auto_nodes") or [])[:8]) + "</ul>")
        L.append("</div>")
    L.append("</div></section></div>")

    # costume
    L.append("<div id='costume' class='panel'><section class='box'><h2>👘 服化道阶段表</h2><p class='small'>外衣/中层/内层/下装/鞋袜/发型/配饰分栏；贴身层默认折叠不展示。正文只抓 1 个锚点 + 1 个变化。</p><input class='search' id='costQ' placeholder='搜索角色/阶段/颜色/材质…'><div id='costList'>")
    for c in rep["characters"]:
        if not (c.get("stages") or []):
            continue
        pal = c.get("palette") or {}
        L.append(f"<div class='entry' data-search='{_esc(c.get('name'))} {_esc(c.get('signature_item'))}'>")
        L.append(f"<b>{_esc(c.get('name'))}</b> <span class='chip'>{_esc(c.get('role') or '')}</span> <span class='small'>信物：{_esc(c.get('signature_item') or '未填')}</span>")
        L.append("<div class='pal'>" + "".join(f"<span class='swatch'>{_esc(k)}：{_esc(v)}</span>" for k, v in pal.items() if v) + "</div>")
        for st in c.get("stages") or []:
            o = st.get("outfit") or {}
            L.append(f"<details><summary>{_esc(st.get('label'))}（{_esc(st.get('age_text') or '')}｜{_esc(st.get('occasion') or '')}）</summary><table><tr><th>外衣</th><td>{_esc(o.get('outer'))}</td><th>中层</th><td>{_esc(o.get('middle'))}</td></tr><tr><th>内层</th><td>{_esc(o.get('inner'))}</td><th>下装</th><td>{_esc(o.get('lower'))}</td></tr><tr><th>鞋</th><td>{_esc(o.get('shoes'))}</td><th>袜/绑腿</th><td>{_esc(o.get('socks'))}</td></tr><tr><th>发型</th><td>{_esc(o.get('hair'))}</td><th>配饰</th><td>{_esc(o.get('accessories'))}</td></tr></table><p class='small'>磨损/状态：{_esc(st.get('condition') or '—')}｜叙事功能：{_esc(st.get('narrative_function') or '—')}｜来源：{_esc(st.get('canon_status') or '—')}</p>")
            if o.get("under"):
                L.append(f"<p class='small'>贴身层（仅剧情需要）：{_esc(o.get('under'))}</p>")
            L.append("</details>")
        L.append("</div>")
    L.append("</div></section></div>")

    # gaps/audit
    L.append("<div id='gaps' class='panel'><section class='box'><h2>⚖️ 自洽审计</h2>")
    for a in rep["audit"]:
        cls = "pass" if a["status"] == "pass" else ("warn" if a["status"] == "warn" else "unknown")
        L.append(f"<div class='entry'><span class='chip {cls}'>{_esc(a['status'])}</span><b>{_esc(a['question'])}</b><div class='small'>{_esc(a['finding'])}</div><div class='small'>建议：{_esc(a['suggestion'])}</div></div>")
    L.append("</section><section class='box'><h2>🧩 缺口与建议</h2>")
    if rep["gaps"]:
        L.append("<ul>" + "".join(f"<li>{_esc(g)}</li>" for g in rep["gaps"][:60]) + "</ul>")
    else:
        L.append("<p class='small'>暂无全局缺口。</p>")
    L.append("<h3>建议</h3><ul>" + "".join(f"<li>{_esc(x)}</li>" for x in rep["suggestions"]) + "</ul>")
    if rep["manual"].get("warnings"):
        L.append("<h3>坏卡 / 警告</h3><ul>" + "".join(f"<li>{_esc(w.get('card') or w.get('file'))}：{_esc(w.get('reason'))}</li>" for w in rep["manual"]["warnings"]) + "</ul>")
    L.append("</section></div>")
    js = """
(function(){
  document.querySelectorAll('.tab').forEach(function(b){b.addEventListener('click',function(){
    document.querySelectorAll('.tab').forEach(function(x){x.classList.remove('active')});
    document.querySelectorAll('.panel').forEach(function(x){x.classList.remove('active')});
    b.classList.add('active');var p=document.getElementById(b.dataset.tab);if(p)p.classList.add('active');
  })});
  function filt(qid,listid,itemSel){var q=document.getElementById(qid),l=document.getElementById(listid);if(!q||!l)return;q.addEventListener('input',function(){var v=q.value.trim().toLowerCase();l.querySelectorAll(itemSel).forEach(function(d){d.style.display=(!v||(d.textContent+' '+(d.dataset.search||'')).toLowerCase().indexOf(v)>=0)?'':'none';});});}
  filt('speciesQ','speciesList','.entry');filt('ladderQ','ladderList','.entry');filt('lifeQ','lifeList','.entry');filt('costQ','costList','.entry');
})();
"""
    L.append(f"<script>{js}</script></div></body></html>")
    return "\n".join(L)


def write_outputs(rep: Dict[str, Any], out_dir: Path) -> Dict[str, str]:
    idir = Path(out_dir) / "identity"
    idir.mkdir(parents=True, exist_ok=True)
    paths = {
        "json": idir / "identity-map.json", "md": idir / "identity-map.md",
        "html": idir / "identity-map.html", "brief": idir / "identity-brief.md",
        "prompts": idir / "identity-prompts.md",
    }
    paths["json"].write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    paths["md"].write_text(render_md(rep), encoding="utf-8")
    paths["html"].write_text(render_html(rep), encoding="utf-8")
    paths["brief"].write_text(render_brief(rep), encoding="utf-8")
    paths["prompts"].write_text(render_prompts(rep), encoding="utf-8")
    return {k: str(v) for k, v in paths.items()}


def cmd_scan(args: argparse.Namespace) -> int:
    rep = analyze(args.source, args.book_map, Path(args.out), args.cards or "")
    write_outputs(rep, Path(args.out))
    s = rep["summary"]
    print(f"[OK] 种族·阶层·阶段图谱完成：{Path(args.out) / 'identity'}")
    print(f"模式 {rep['setting_mode']}｜种族 {s['species']}（人工 {s['species_manual']}）｜阶梯 {s['ladders']}（人工 {s['ladders_manual']}）｜角色 {s['characters']}｜服装阶段 {s['stages']}｜缺口 {s['gaps']}｜人工卡 {s['cards_valid']} 张（坏卡 {s['bad_cards']}）")
    print(f"HTML：{Path(args.out) / 'identity' / 'identity-map.html'}")
    if args.strict:
        if s["cards_valid"] < 1:
            print("[strict] 失败：至少需要 1 张有效人工卡", file=sys.stderr)
            return 2
        if s["bad_cards"]:
            print("[strict] 失败：存在坏卡", file=sys.stderr)
            return 2
        if s["gaps"]:
            print(f"[strict] 失败：仍有 {s['gaps']} 条缺口", file=sys.stderr)
            return 2
    return 0


def render_prompts(rep: Dict[str, Any]) -> str:
    L = [f"# 角色服化道视觉提示词（可选导出）· {rep['meta'].get('label')}", "",
         "- 仅取外衣/中层/内层/下装/鞋袜/发型/配饰/磨损/叙事功能；不导出贴身层。",
         "- 适用于 Seedream/Seedance 角色阶段参考图；同一角色保持主/辅/点缀色与信物一致。", ""]
    for c in rep["characters"]:
        stages = c.get("stages") or []
        if not stages:
            continue
        pal = c.get("palette") or {}
        L += [f"## {c.get('name')}", "", f"- 定位：{c.get('role') or '—'}｜三色：{pal.get('primary') or '—'}/{pal.get('secondary') or '—'}/{pal.get('accent') or '—'}｜信物：{c.get('signature_item') or '—'}", ""]
        for st in stages:
            o = st.get("outfit") or {}
            parts = [o.get("outer"), o.get("middle"), o.get("inner"), o.get("lower"), o.get("shoes"), o.get("socks"), o.get("hair"), o.get("accessories")]
            parts = [str(x).strip() for x in parts if str(x or "").strip()]
            L.append(f"### {st.get('label')}（{st.get('age_text') or ''}｜{st.get('occasion') or ''}）")
            L.append(f"- 正向提示词：成年角色，{c.get('name')}，{st.get('status') or ''}，{st.get('occasion') or ''}场景；主色{pal.get('primary') or ''}、辅色{pal.get('secondary') or ''}、点缀{pal.get('accent') or ''}；" + "；".join(parts) + f"；状态：{st.get('condition') or ''}；气质与叙事：{st.get('narrative_function') or ''}；全身设定图/三视图，干净背景，统一光影。")
            L.append("- 负向提示词：未成年，暴露，情趣内衣，过度裸露，现代/古代时代错乱（按 setting_mode 取舍），多余配饰，改变主色，丢失信物，文字水印。")
            L.append("- 来源：{}（{}）".format(st.get("canon_status") or "未标", "自建示例" if str(st.get("canon_status") or "").startswith("自建") else "按原文核对"))
            L.append("")
    return "\n".join(L) + "\n"


def add_identity_subparser(parser: argparse.ArgumentParser) -> None:
    sub = parser.add_subparsers(dest="identity_command", required=True)
    p = sub.add_parser("scan", help="扫描原文并合并人工卡，生成 identity-map 报告")
    p.add_argument("source")
    p.add_argument("--book-map", default="")
    p.add_argument("--out", required=True)
    p.add_argument("--cards", default="")
    p.add_argument("--strict", action="store_true")
    p.set_defaults(func=cmd_scan)


def dispatch_identity(args: argparse.Namespace) -> int:
    return int(args.func(args) or 0)


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="种族·阶层·人生阶段·服化道图谱")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("scan", help="扫描原文并合并人工卡，生成 identity-map 报告")
    p.add_argument("source")
    p.add_argument("--book-map", default="")
    p.add_argument("--out", required=True)
    p.add_argument("--cards", default="")
    p.add_argument("--strict", action="store_true")
    p.set_defaults(func=cmd_scan)
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())