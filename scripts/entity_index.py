#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
entity_index.py — 统一实体索引与项目总入口（v3.9）

- 读取各模块 JSON，建立 名称/别名/变体 -> 原始 ID 的只读对照；
- 生成 entity-index.json 与 deep-dive/index.html 项目总入口；
- 每个实体保留原模块 ID（p/f/c/w/a/m/ar/mn/by/bc ...）；
- 仅做索引与跳转，不替代各模块正表。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

import config_loader as cfg

VERSION = "3.13.0"

# 占位页标记：页面只写“怎么补”的说明、不含数据；卡片仍可点，但标“占位”
PLACEHOLDER_MARK = "<!-- NSFORGE:PLACEHOLDER -->"


def _load(path: Path) -> Optional[Dict[str, Any]]:
    if not path.is_file():
        return None
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    return d if isinstance(d, dict) else None


def _add(entities: List[Dict[str, Any]], lookup: Dict[str, str], aliases: Dict[str, str],
         eid: str, etype: str, name: str, names: Optional[List[Any]] = None,
         extra: Optional[Dict[str, Any]] = None) -> None:
    eid = str(eid or "").strip()
    name = str(name or "").strip()
    if not eid or not name:
        return
    if any(e.get("id") == eid for e in entities):
        return
    al: List[str] = []
    for n in names or []:
        s = str(n or "").strip()
        if s and s != name and s not in al:
            al.append(s)
    ent: Dict[str, Any] = {"id": eid, "type": etype, "name": name}
    if al:
        ent["aliases"] = al
    for k, v in (extra or {}).items():
        if v not in (None, "", [], {}):
            ent[k] = v
    entities.append(ent)
    lookup.setdefault(name, eid)
    for a in al:
        aliases.setdefault(a, eid)


def build_entity_index(out_dir: Path) -> Dict[str, Any]:
    out_dir = Path(out_dir)
    entities: List[Dict[str, Any]] = []
    lookup: Dict[str, str] = {}
    aliases: Dict[str, str] = {}

    world = _load(out_dir / "world" / "world-map.json")
    if world:
        for x in world.get("places") or []:
            if not isinstance(x, dict):
                continue
            _add(entities, lookup, aliases, str(x.get("id") or ""), "place", str(x.get("name") or ""),
                 list(x.get("aliases") or []), {"category": x.get("category") or "", "mentions": x.get("mentions") or 0})
        for x in world.get("factions") or []:
            if not isinstance(x, dict):
                continue
            _add(entities, lookup, aliases, str(x.get("id") or ""), "faction", str(x.get("name") or ""),
                 list(x.get("aliases") or []), {"category": x.get("category") or "", "mentions": x.get("mentions") or 0})

    chars = _load(out_dir / "characters" / "characters.json")
    if chars:
        for x in chars.get("characters") or []:
            if not isinstance(x, dict):
                continue
            _add(entities, lookup, aliases, str(x.get("id") or ""), "character", str(x.get("name") or ""),
                 list(x.get("aliases") or []), {"tier": x.get("tier") or "", "mentions": x.get("mentions") or 0})

    systems = _load(out_dir / "systems" / "system-map.json")
    if systems:
        for sec, etype in (("weapons", "weapon"), ("accessories", "accessory"), ("currencies", "currency")):
            for x in systems.get(sec) or []:
                if not isinstance(x, dict):
                    continue
                names = [str(x.get("name") or "")]
                names += [str(a) for a in (x.get("aliases") or []) if a]
                names += [str(v) for v in (x.get("variants") or []) if v]
                extra: Dict[str, Any] = {"category": x.get("category") or "", "mentions": x.get("mentions") or 0}
                if x.get("parent_name"):
                    extra["parent_name"] = x.get("parent_name")
                if x.get("variants"):
                    extra["variants"] = x.get("variants")
                _add(entities, lookup, aliases, str(x.get("id") or ""), etype, str(x.get("name") or ""), names, extra)

    # 物价与交易（economy）：价格/工钱条目并入统一索引
    economy = _load(out_dir / "economy" / "economy-map.json")
    if economy:
        for x in economy.get("prices") or []:
            if not isinstance(x, dict):
                continue
            _add(entities, lookup, aliases, str(x.get("id") or ""), "price_item", str(x.get("name") or ""),
                 [str(a) for a in (x.get("aliases") or []) if a],
                 {"category": x.get("category") or "", "mentions": x.get("count") or 0,
                  "value": x.get("value"), "unit": x.get("unit") or "",
                  "confidence": x.get("confidence") or "", "source": x.get("source") or ""})

    # 打斗场景（combat）：每场作为一个 combat_scene 实体
    combat = _load(out_dir / "combat" / "combat-map.json")
    if combat:
        for x in combat.get("scenes") or []:
            if not isinstance(x, dict):
                continue
            sid = str(x.get("id") or "")
            if not sid:
                continue
            tname = str(x.get("type_name") or x.get("type") or "")
            label = f"第{x.get('chapter')}章·{tname}·{sid}"
            _add(entities, lookup, aliases, sid, "combat_scene", label, [sid], {
                "chapter": x.get("chapter"),
                "combat_type": x.get("type") or "",
                "type_name": tname,
                "outcome": (x.get("outcome") or {}).get("label") or "",
                "participants": x.get("participants") or [],
                "score": x.get("score"),
                "confidence": x.get("confidence") or "",
                "flags": [f.get("id") for f in (x.get("flags") or []) if isinstance(f, dict)],
                "paragraphs": f"{x.get('paragraph_start')}-{x.get('paragraph_end')}",
            })

    martial = _load(out_dir / "martial" / "martial-map.json")
    if martial:
        for x in martial.get("arts") or []:
            if not isinstance(x, dict):
                continue
            _add(entities, lookup, aliases, str(x.get("id") or ""), "martial_art", str(x.get("name") or ""),
                 list(x.get("aliases") or []), {"category": (x.get("taxonomy") or {}).get("category") or "",
                                                "mentions": x.get("mentions") or 0})
        for x in martial.get("manuals") or []:
            if not isinstance(x, dict):
                continue
            _add(entities, lookup, aliases, str(x.get("id") or ""), "manual", str(x.get("name") or ""),
                 list(x.get("aliases") or []), {"format": x.get("format") or ""})

    arts = _load(out_dir / "arts" / "arts-map.json")
    if arts:
        for x in arts.get("entries") or []:
            if not isinstance(x, dict):
                continue
            _add(entities, lookup, aliases, str(x.get("id") or ""), "art_skill", str(x.get("name") or ""),
                 list(x.get("aliases") or []), {"category": x.get("class_id") or "", "mentions": x.get("mentions") or 0})
        for x in arts.get("carriers") or []:
            if not isinstance(x, dict):
                continue
            _add(entities, lookup, aliases, str(x.get("id") or ""), "art_carrier", str(x.get("name") or ""),
                 list(x.get("aliases") or []), {"category": x.get("type") or x.get("class_id") or ""})

    identity = _load(out_dir / "identity" / "identity-map.json")
    if identity:
        for x in identity.get("species") or []:
            if not isinstance(x, dict):
                continue
            _add(entities, lookup, aliases, str(x.get("id") or ""), "species", str(x.get("name") or ""),
                 list(x.get("aliases") or []), {"category": x.get("dimension") or "", "mentions": x.get("mentions") or 0})
        for x in identity.get("ladders") or []:
            if not isinstance(x, dict):
                continue
            _add(entities, lookup, aliases, str(x.get("id") or ""), "social_ladder", str(x.get("name") or ""),
                 [], {"category": x.get("scope") or "", "mentions": x.get("mentions") or 0})
        for c in identity.get("characters") or []:
            if not isinstance(c, dict):
                continue
            for st in c.get("stages") or []:
                if not isinstance(st, dict):
                    continue
                sid = str(st.get("stage_id") or "")
                sname = f"{c.get('name') or ''}·{st.get('label') or sid}".strip("·")
                _add(entities, lookup, aliases, sid, "costume_stage", sname, [],
                     {"category": "服化道阶段", "character": c.get("name") or "", "label": st.get("label") or ""})

    # 敌方/对手（v3.12：enemy_actor）与关系（adversarial_relation）
    enemy_c = _load(out_dir / "enemies" / "candidates.json")
    if enemy_c:
        for x in enemy_c.get("candidates") or []:
            if not isinstance(x, dict) or not x.get("name"):
                continue
            nm = str(x.get("name") or "").strip()
            if not nm:
                continue
            _add(entities, lookup, aliases, str(x.get("id") or f"enemy:{nm}"), "enemy_actor", nm,
                 list(x.get("aliases") or []), {
                     "category": x.get("type_hint") or "",
                     "mentions": x.get("mentions") or x.get("occurrences") or 0,
                     "confidence": x.get("confidence") or "",
                 })
    enemy_rel = _load(out_dir / "enemies" / "relations.json")
    if enemy_rel:
        for x in enemy_rel.get("relations") or enemy_rel.get("edges") or []:
            if not isinstance(x, dict):
                continue
            a = str(x.get("source") or x.get("from") or x.get("actor") or "")
            b = str(x.get("target") or x.get("to") or x.get("opponent") or "")
            if not a and not b:
                continue
            rel_name = str(x.get("name") or f"{a}→{b}")
            rid = str(x.get("id") or f"rel:{a}:{rel_name}:{b}")
            _add(entities, lookup, aliases, rid, "adversarial_relation",
                 rel_name, [], {"source": a, "target": b,
                                                        "relation": x.get("relation") or x.get("type") or ""})

    # 能力单元 v2（capability_unit）：新扫描产物存在时并入索引
    munits = _load(out_dir / "martial-manual" / "manual-units.json")
    if munits:
        for x in munits.get("units") or []:
            if not isinstance(x, dict) or not x.get("title"):
                continue
            _add(entities, lookup, aliases, str(x.get("id") or ""), "capability_unit", str(x.get("title")),
                 list(x.get("aliases") or []), {"category": x.get("type") or "",
                                                "mentions": x.get("occurrences") or 0,
                                                "confidence": x.get("confidence") or ""})

    # 同名不同类：保留各自 ID；lookup 只记录第一个正名（用 by_id 查询无歧义）
    type_counts: Dict[str, int] = {}
    for e in entities:
        type_counts[e["type"]] = type_counts.get(e["type"], 0) + 1
    same_name: Dict[str, List[Dict[str, str]]] = {}
    name_groups: Dict[str, List[Dict[str, str]]] = {}
    for e in entities:
        name_groups.setdefault(e["name"], []).append({"id": e["id"], "type": e["type"]})
    for n, g in name_groups.items():
        if len(g) > 1:
            same_name[n] = g

    return {
        "meta": {
            "tool": "entity_index.py",
            "version": VERSION,
            "note": "统一实体索引：保留各模块原始 ID，仅做名称/别名/变体 -> ID 的对照；不替代各模块正表。",
        },
        "summary": {
            "entities": len(entities),
            "types": type_counts,
            "alias_entries": len(aliases),
            "same_name_entities": len(same_name),
        },
        "lookup": dict(sorted(lookup.items(), key=lambda kv: (-len(kv[0]), kv[0]))),
        "aliases": aliases,
        "same_name": same_name,
        "entities": entities,
    }


def render_dashboard_html(rep: Dict[str, Any], out_dir: Path) -> str:
    import html as _html

    def esc(v: Any) -> str:
        return _html.escape("" if v is None else str(v))

    s = rep.get("summary", {})
    out_dir = Path(out_dir)
    _reg = cfg.module_registry()
    _mods = sorted(_reg.get("modules") or [], key=lambda x: int(x.get("priority") or 999))
    cards = [
        (m.get("html", ""), m.get("icon", "•"), m.get("name", ""), m.get("desc", ""))
        for m in _mods if m.get("dashboard_card")
    ]
    # 总入口直达的子报告（不另占一张主卡，但保证从总览一跳可达，避免孤儿页）
    sub_links = {k: [tuple(x) for x in v] for k, v in (_reg.get("sub_links") or {}).items()}
    type_labels = dict(_reg.get("type_labels") or {})
    css = """
    :root{--ink:#1f2933;--muted:#6b7280;--line:#d9d2c3;--paper:#fbf8f1;--card:#fffdf8;--accent:#7c4a2d;--gold:#a87932}
    *{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font-family:"Noto Sans SC","Microsoft YaHei",system-ui,sans-serif;line-height:1.65}
    .wrap{max-width:1180px;margin:0 auto;padding:24px 18px 60px}
    header{background:linear-gradient(135deg,#2f241c,#5b3a26 55%,#7c4a2d);color:#fff8ea;border-radius:16px;padding:24px 26px}
    header h1{margin:0 0 8px;font-size:26px}header p{margin:4px 0;color:#f3e6d3;font-size:13px}
    .stats{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:10px;margin:16px 0}
    .stat{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px;text-align:center}
    .stat b{display:block;font-size:22px;color:var(--accent)}.stat span{font-size:12px;color:var(--muted)}
    .grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin:16px 0}
    .card{display:block;text-decoration:none;color:inherit;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px;transition:.15s}
    a.card:hover{border-color:var(--gold);transform:translateY(-2px);box-shadow:0 6px 18px rgba(80,50,20,.12)}
    a.card:hover,.card-main:hover{color:inherit}
    .card-main{display:block;text-decoration:none;color:inherit}
    .sub-link{color:#7c4a2d;text-decoration:none;font-weight:700;border-bottom:1px dashed #a87932}
    .card .ico{font-size:24px}.card h3{margin:6px 0 4px;font-size:16px;color:#4b2f1c}.card p{margin:0;font-size:12.5px;color:var(--muted)}
    .card.missing{opacity:.5;pointer-events:none;border-style:dashed;background:transparent}
    .card.placeholder{border-style:dashed}
    .ph-tag{display:inline-block;margin:6px 0 0;padding:1px 8px;border-radius:999px;background:#fff1dc;color:#b45309;font-size:11.5px;font-weight:700}
    section{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 18px;margin:16px 0}
    h2{margin:0 0 10px;font-size:19px;color:#4b2f1c;border-left:5px solid var(--gold);padding-left:10px}
    input[type=search]{width:100%;padding:9px 12px;border:1px solid var(--line);border-radius:10px;background:#fff;font-size:14px;margin-bottom:10px}
    table{width:100%;border-collapse:collapse;font-size:13px}th,td{border:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}
    th{background:#f3eadb;color:#4b2f1c}tr:nth-child(even) td{background:#fdfaf4}
    .tag{display:inline-block;padding:1px 7px;border-radius:999px;background:#efe3d1;color:#6d4528;font-size:11px}
    .note{font-size:12px;color:var(--muted)}
    @media(max-width:860px){.grid{grid-template-columns:1fr 1fr}.stats{grid-template-columns:repeat(3,1fr)}}
    @media(max-width:560px){.grid{grid-template-columns:1fr}}
    """
    L: List[str] = []
    L.append("<!DOCTYPE html><html lang='zh-CN'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>")
    L.append(f"<title>拆解项目总览 · {esc((rep.get('meta') or {}).get('label', ''))}</title><style>{css}</style></head><body><div class='wrap'>")
    label = (rep.get("meta") or {}).get("label") or "拆解项目"
    L.append(f"<header><h1>📚 《{esc(label)}》拆解项目总览</h1>")
    L.append(f"<p>实体索引 v{esc((rep.get('meta') or {}).get('version', VERSION))} · 所有模块统一入口 · 点击卡片进入对应报告</p>")
    L.append("<p class='note' style='color:#f3e6d3'>口径：各模块保留原始 ID（p/f/c/w/a/m/ar/mn/by/bc），本页只做统一索引与跳转；缺项仍以各模块「原文未提及 / 推测」为准。</p></header>")
    L.append("<div class='stats'>")
    for val, lab in (
        (s.get("entities", 0), "实体总数"), (s.get("alias_entries", 0), "别名条目"),
        (s.get("same_name_entities", 0), "同名组"),
        ((s.get("types") or {}).get("place", 0), "地点"),
        ((s.get("types") or {}).get("faction", 0), "势力"),
        ((s.get("types") or {}).get("art_skill", 0), "百艺条目"),
    ):
        L.append(f"<div class='stat'><b>{esc(val)}</b><span>{esc(lab)}</span></div>")
    L.append("</div>")
    L.append("<section><h2>🧩 模块入口</h2><div class='grid'>")
    for rel, ico, title, desc in cards:
        p = out_dir / rel
        exists = p.exists()
        # 占位页：能点开，但卡片标“占位”，别当成已完成
        is_ph = False
        if exists:
            try:
                is_ph = PLACEHOLDER_MARK in p.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                is_ph = False
        cls = "card" if exists else "card missing"
        if is_ph:
            cls = "card placeholder"
        subs_html = ""
        for srel, stitle in sub_links.get(rel, []):
            sp = out_dir / srel
            if sp.exists():
                tag = ""
                try:
                    if PLACEHOLDER_MARK in sp.read_text(encoding="utf-8", errors="ignore"):
                        tag = "（占位）"
                except Exception:
                    tag = ""
                subs_html += f"<p class='note'><a class='sub-link' href='{esc(srel)}'>{esc(stitle)}{tag} →</a></p>"
        inner = f"<div class='ico'>{ico}</div><h3>{esc(title)}</h3><p>{esc(desc)}</p><p class='note'>{esc(rel)}</p>"
        if is_ph:
            inner += "<p class='ph-tag'>占位页 · 待补</p>"
        if exists and subs_html:
            # 主卡用 div 包裹，避免 <a> 嵌套 <a>（子报告链接单独可点）
            L.append(f"<div class='{cls}'><a class='card-main' href='{esc(rel)}'>{inner}</a>{subs_html}</div>")
        elif exists:
            L.append(f"<a class='{cls}' href='{esc(rel)}'>{inner}</a>")
        else:
            status_note = "尚未生成"
            if rel == "martial-manual/manual-map.html" and (out_dir / "martial-manual" / "manual-capability-map.html").exists():
                status_note = "能力单元已扫描；典籍档案待构建（manual build --input）"
            L.append(f"<div class='{cls}' title='{esc(status_note)}' aria-disabled='true'>{inner}<p class='note'>{esc(status_note)}</p></div>")
    L.append("</div><p class='note'>灰色卡片表示该模块尚未生成对应 HTML；先跑对应 deep_dive 子命令（武功秘籍卡还需用 manual build 输入真实秘籍 JSON）。</p></section>")
    L.append("<section><h2>🗂️ 实体类型分布</h2><table><thead><tr><th>类型</th><th>数量</th></tr></thead><tbody>")
    for k, v in sorted((s.get("types") or {}).items(), key=lambda kv: -kv[1]):
        L.append(f"<tr><td>{esc(type_labels.get(k, k))}</td><td>{esc(v)}</td></tr>")
    L.append("</tbody></table></section>")
    L.append("<section><h2>🔎 实体索引（名称 / 别名 / ID）</h2>")
    L.append("<input id='q' type='search' placeholder='🔍 输入名称、别名或 ID 过滤实体…'>")
    L.append("<table id='t'><thead><tr><th>ID</th><th>类型</th><th>正名</th><th>别名 / 变体</th><th>备注</th></tr></thead><tbody>")
    for e in rep.get("entities") or []:
        note = []
        if e.get("category"):
            note.append(str(e["category"]))
        if e.get("mentions"):
            note.append(f"{e['mentions']}次")
        if e.get("parent_name"):
            note.append(f"变体→{e['parent_name']}")
        L.append(f"<tr><td>{esc(e.get('id'))}</td><td><span class='tag'>{esc(type_labels.get(e.get('type'), e.get('type')))}</span></td>"
                 f"<td>{esc(e.get('name'))}</td><td>{esc('、'.join(e.get('aliases') or []))}</td><td>{esc(' · '.join(note))}</td></tr>")
    L.append("</tbody></table></section>")
    if rep.get("same_name"):
        L.append("<section><h2>⚠️ 同名不同类实体</h2><table><thead><tr><th>名称</th><th>实体</th></tr></thead><tbody>")
        for n, g in rep["same_name"].items():
            L.append(f"<tr><td>{esc(n)}</td><td>{esc('；'.join(str(x.get('id')) + ' ' + type_labels.get(x.get('type'), x.get('type')) for x in g))}</td></tr>")
        L.append("</tbody></table></section>")
    L.append("<script>const q=document.getElementById('q');const rows=[...document.querySelectorAll('#t tbody tr')];q.addEventListener('input',()=>{const v=q.value.trim().toLowerCase();rows.forEach(r=>{r.style.display=!v||r.textContent.toLowerCase().includes(v)?'':'none';});});</script>")
    L.append("</div></body></html>")
    return "\n".join(L)


def write_entity_index(out_dir: Path) -> Path:
    out_dir = Path(out_dir)
    rep = build_entity_index(out_dir)
    label = ""
    meta_path = out_dir.resolve().parent / "project.json"
    if meta_path.is_file():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            label = str(meta.get("name") or "").strip()
        except Exception:
            label = ""
    if not label:
        label = out_dir.resolve().parent.name or "拆解项目"
        label = label[3:] if label.startswith("试点-") else label
    rep["meta"]["label"] = label
    out = Path(out_dir) / "entity-index.json"
    out.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    (Path(out_dir) / "index.html").write_text(render_dashboard_html(rep, Path(out_dir)), encoding="utf-8")
    return out


def main() -> int:
    if len(sys.argv) < 2:
        print("用法：python -X utf8 entity_index.py <deep-dive 目录>")
        return 1
    p = write_entity_index(Path(sys.argv[1]))
    print(f"实体索引已生成：{p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())