#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""compass_map.py — 世界地图的东/南/西/北向交互示意页（HTML5 + SVG + 原生 JS，无外部依赖，v3.1）

输入：
  - world_atlas.py analyze() 产生的 rep（world-map.json 数据）
  - characters.json 角色列表（用于地点点击后的角色简要信息）

输出：
  - world-compass.html：自包含交互页
    * 按东/南/西/北象限 + 同心圈层排布地点
    * 区域着色（现代/武道界、修真界、仙界/神界、海外/南域、界域/特殊空间）
    * 主角足迹路线 + 地点关系/边界线（可开关）
    * 点击地点查看说明 + 该地所有角色 + 角色简要信息

口径：
  - 方位优先取地名方位字（东/南/西/北/组合）与原文方位线索；其余按区域推测排布。
  - 所有排布是“示意”，不是测绘坐标；页面明确标注「示意/推测」。
  - 地点简介与角色信息只来自 world-map.json / characters.json 的已有证据；缺项标「原文未提及」，不补设定。
"""

from __future__ import annotations

import html as html_lib
import json
import math
import re
from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple

REGIONS = ["现代/武道界", "修真界", "仙界/神界", "海外/南域", "界域/特殊空间"]
REGION_COLOR = {
    "现代/武道界": "#2f6b9a",
    "修真界": "#9a5a2f",
    "仙界/神界": "#7a5aa6",
    "海外/南域": "#2f8f6b",
    "界域/特殊空间": "#a87932",
}
REGION_BASE_ANGLE = {
    "现代/武道界": 135.0,   # 左下 / 西南
    "修真界": 225.0,       # 左上 / 西北
    "仙界/神界": 315.0,    # 右上 / 东北
    "海外/南域": 60.0,      # 右下 / 东南
}
REGION_SPAN = {
    "现代/武道界": 74.0,
    "修真界": 74.0,
    "仙界/神界": 68.0,
    "海外/南域": 44.0,
}
DIR_TOKENS = [
    ("东北", 315.0), ("西北", 225.0), ("东南", 45.0), ("西南", 135.0),
    ("东", 0.0), ("南", 90.0), ("西", 180.0), ("北", 270.0),
]
# 特殊空间/核心锚点由当前项目数据与 book-lexicon 注入，不写死单书地名。
SPECIAL_NAMES: set = set()
ANCHOR_NAMES: set = set()
FIELD_META = [
    ("terrain", "地形环境"),
    ("climate", "气候"),
    ("atmosphere", "氛围"),
    ("landmarks", "标志性建筑"),
    ("secret_realms", "秘境"),
    ("secret_rooms", "密室"),
    ("treasures", "宝藏/宝物"),
    ("forbidden", "禁地/禁忌"),
    ("boundaries", "边界关系"),
    ("plot_link", "剧情关联"),
]


def _fv(f: Any) -> Tuple[str, List[str], Optional[Dict[str, Any]]]:
    if not isinstance(f, dict):
        return "原文未提及", [], None
    st = str(f.get("status") or "原文未提及")
    v = f.get("value")
    vals: List[str] = []
    if isinstance(v, list):
        vals = [str(x) for x in v if x is not None and str(x).strip()]
    elif v is not None and str(v).strip():
        vals = [str(v)]
    ev = f.get("evidence") or []
    quote = None
    if isinstance(ev, list) and ev and isinstance(ev[0], dict):
        e = ev[0]
        quote = {"chapter": e.get("chapter"), "quote": e.get("quote")}
    return st, vals, quote


def _direction_from_name(name: str) -> Optional[Tuple[float, str]]:
    # 只认“方位字开头”的地名（东田村/南州/西州/北国/东仙域），避免江北/平南/西昌等专名误判
    for tok, ang in DIR_TOKENS:
        if name.startswith(tok):
            return (ang % 360.0, f"地名以「{tok}」开头（推测）")
    return None


def _direction_from_evidence(p: Dict[str, Any]) -> Optional[Tuple[float, str]]:
    name = p.get("name") or ""
    if not name:
        return None
    evs: List[Dict[str, Any]] = []
    evs.extend(p.get("main_evidence") or [])
    for f in (p.get("fields") or {}).values():
        if isinstance(f, dict):
            evs.extend(f.get("evidence") or [])
    # 只认“地点名 + 是/位于/坐落于/地处/处在 + 方位”这类绝对方位句；不认“朝…方向/到…边境”等相对句
    pat = re.compile(
        re.escape(name) + r".{0,14}?(?:位于|坐落于|地处|处在|处于|是).{0,14}?(东北|西北|东南|西南|东|南|西|北)(?:边|部|方|侧)"
    )
    for e in evs:
        if not isinstance(e, dict):
            continue
        sent = str(e.get("quote") or "")
        if name not in sent:
            continue
        m = pat.search(sent)
        if m:
            tok = m.group(1)
            for t, ang in DIR_TOKENS:
                if t == tok:
                    return (ang % 360.0, f"原文方位句（第{e.get('chapter')}章）")
    return None


def _region_of(p: Dict[str, Any]) -> str:
    name = str(p.get("name") or "")
    cat = str(p.get("category") or "")
    first = int(p.get("first_chapter") or 0)
    if name in SPECIAL_NAMES or cat == "特殊空间/秘境":
        return "界域/特殊空间"
    if name in {"南州", "南州市", "岛国", "西洋国"}:
        return "海外/南域"
    if any(k in name for k in ("仙界", "神界", "仙域", "万仙", "仙王", "神城", "神山", "神宫")):
        return "仙界/神界"
    if first >= 334:
        return "修真界"
    return "现代/武道界"


def _normalize_person(raw: str, char_names: List[str]) -> str:
    raw = str(raw or "").strip()
    if not raw:
        return ""
    if raw in set(char_names):
        return raw
    for nm in sorted(char_names, key=len, reverse=True):
        if len(nm) >= 2 and raw.startswith(nm):
            return nm
    return raw


def _age_text(prof: Dict[str, Any]) -> str:
    age = prof.get("age") or {}
    if not isinstance(age, dict):
        return "原文未提及"
    first, last = age.get("first"), age.get("last")
    if first is not None and last is not None:
        try:
            a, b = float(first), float(last)
            return f"{a:g}岁" if abs(a - b) < 1e-6 else f"{a:g}–{b:g}岁"
        except Exception:
            pass
    if first is not None:
        return f"{first}岁"
    return str(age.get("status") or "原文未提及")


def _char_brief(c: Dict[str, Any]) -> Dict[str, Any]:
    prof = c.get("profile") or {}
    if not isinstance(prof, dict):
        prof = {}
    ident = prof.get("identity") or ""
    labels = prof.get("role_labels") or c.get("role_labels") or []
    if isinstance(labels, str):
        labels = [labels]
    skills = c.get("skills") or {}
    kws = []
    if isinstance(skills, dict):
        for k in (skills.get("keywords") or [])[:5]:
            if isinstance(k, dict) and k.get("name"):
                kws.append(str(k["name"]))
    iq_avg = None
    iq = c.get("iq") or {}
    try:
        sc = ((iq.get("auto") or {}).get("scores") or {}) if isinstance(iq, dict) else {}
        vals = [float(v) for v in sc.values() if isinstance(v, (int, float))]
        if vals:
            iq_avg = round(sum(vals) / len(vals), 1)
    except Exception:
        iq_avg = None
    return {
        "name": c.get("name") or "",
        "tier": c.get("tier") or "",
        "identity": str(ident or ""),
        "role_labels": [str(x) for x in labels if x][:4],
        "age": _age_text(prof),
        "mentions": int(c.get("mentions") or 0),
        "first_chapter": c.get("first_chapter"),
        "last_chapter": c.get("last_chapter"),
        "skills": kws,
        "iq_avg": iq_avg,
    }


def _assign_layout(items: List[Dict[str, Any]]) -> None:
    """给地点写入 x/y/angle/ring/dir_basis（示意布局，确定性）。"""
    # 环：按全书提及量排序；特殊空间固定外环
    ranked = sorted(items, key=lambda p: (-(p.get("mentions") or 0), p.get("name") or ""))
    ring_by_id: Dict[str, int] = {}
    for i, p in enumerate(ranked):
        r = 0 if i < 9 else (1 if i < 28 else 2)
        if p.get("region") == "界域/特殊空间":
            r = 2
        ring_by_id[p["id"]] = r

    # 角度：先按区域分配未明示方位的地点；明示方位优先
    by_region: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for p in items:
        by_region[p["region"]].append(p)

    for region, group in by_region.items():
        explicit: List[Dict[str, Any]] = []
        implicit: List[Dict[str, Any]] = []
        for p in group:
            if p.get("_dir_explicit"):
                explicit.append(p)
            else:
                implicit.append(p)
        # 未明示：按区域基准角 + 均匀扇面
        if region == "界域/特殊空间":
            implicit.sort(key=lambda p: (-(p.get("mentions") or 0), p.get("name") or ""))
            n = len(implicit)
            for i, p in enumerate(implicit):
                ang = (-90.0 + (i * 360.0 / n)) % 360.0 if n else -90.0
                p["_angle"] = ang
                p["dir_basis"] = "特殊空间外环（推测排布）"
        else:
            base = REGION_BASE_ANGLE.get(region, 135.0)
            span = REGION_SPAN.get(region, 60.0)
            implicit.sort(key=lambda p: (-(p.get("mentions") or 0), p.get("name") or ""))
            n = len(implicit)
            for i, p in enumerate(implicit):
                if n <= 1:
                    off = 0.0
                else:
                    off = (i / (n - 1) - 0.5) * span
                p["_angle"] = (base + off) % 360.0
                p["dir_basis"] = f"区域推测（{region}基准{int(base)}°）"
        # 明示：同角度组内小幅散开
        by_ang: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
        for p in explicit:
            by_ang[int(round(p.get("_angle", 0.0))) % 360].append(p)
        for ang_key, g in by_ang.items():
            g.sort(key=lambda p: (-(p.get("mentions") or 0), p.get("name") or ""))
            n = len(g)
            for i, p in enumerate(g):
                off = (i - (n - 1) / 2.0) * 9.0
                p["_angle"] = (float(ang_key) + off) % 360.0

    # 椭圆坐标
    cx, cy = 700.0, 450.0
    rx = [215.0, 360.0, 510.0]
    ry = [140.0, 235.0, 330.0]
    for p in items:
        ring = ring_by_id[p["id"]]
        a = math.radians(p.get("_angle", 0.0))
        p["ring"] = ring
        p["x"] = cx + rx[ring] * math.cos(a)
        p["y"] = cy + ry[ring] * math.sin(a)

    # 简单排斥，避免标记重叠
    for _ in range(70):
        moved = False
        for i in range(len(items)):
            a = items[i]
            for j in range(i + 1, len(items)):
                b = items[j]
                dx = b["x"] - a["x"]
                dy = b["y"] - a["y"]
                d = math.hypot(dx, dy)
                if d < 48.0 and d > 0.01:
                    push = (48.0 - d) / 2.0
                    ux, uy = dx / d, dy / d
                    a["x"] -= ux * push
                    a["y"] -= uy * push
                    b["x"] += ux * push
                    b["y"] += uy * push
                    moved = True
                elif d <= 0.01:
                    a["x"] -= 1.0
                    b["x"] += 1.0
                    moved = True
        for p in items:
            p["x"] = min(1315.0, max(85.0, p["x"]))
            p["y"] = min(815.0, max(85.0, p["y"]))
        if not moved:
            break


def build_compass_payload(rep: Dict[str, Any], chars: List[Dict[str, Any]]) -> Dict[str, Any]:
    chars = [c for c in (chars or []) if isinstance(c, dict) and c.get("name")]
    char_map = {str(c["name"]): c for c in chars}
    char_names = list(char_map.keys())
    briefs = {str(c["name"]): _char_brief(c) for c in chars}
    top_char = max(chars, key=lambda c: int(c.get("mentions") or 0))["name"] if chars else ""

    places_out: List[Dict[str, Any]] = []
    for p in rep.get("places") or []:
        if not isinstance(p, dict) or not p.get("name"):
            continue
        name = str(p["name"])
        first = p.get("first_chapter")
        mentions = int(p.get("mentions") or 0)
        region = _region_of(p)
        dir_name = _direction_from_name(name)
        dir_ev = _direction_from_evidence(p)
        if dir_name:
            angle, basis = dir_name
            explicit = True
        elif dir_ev:
            angle, basis = dir_ev
            explicit = True
        else:
            angle, basis = 0.0, "区域推测"
            explicit = False
        fields_out: Dict[str, Any] = {}
        for key, label in FIELD_META:
            st, vals, quote = _fv((p.get("fields") or {}).get(key))
            fields_out[key] = {"label": label, "status": st, "values": vals, "quote": quote}
        # 人物：合并同角色噪声名（如 主角语气 -> 主角），保留所有关联角色
        pm: Dict[str, Dict[str, Any]] = {}
        for ap in p.get("associated_people") or []:
            if not isinstance(ap, dict):
                continue
            raw = str(ap.get("name") or "")
            canon = _normalize_person(raw, char_names)
            if not canon:
                continue
            cnt = int(ap.get("mentions") or 0)
            evs = []
            for e in (ap.get("evidence") or [])[:3]:
                if isinstance(e, dict):
                    evs.append({"chapter": e.get("chapter"), "quote": e.get("quote")})
            if canon in pm:
                pm[canon]["mentions"] += cnt
                pm[canon]["evidence"].extend(evs)
                pm[canon]["evidence"] = pm[canon]["evidence"][:3]
                if raw and raw != canon and raw not in pm[canon]["raw_names"]:
                    pm[canon]["raw_names"].append(raw)
            else:
                cb = dict(briefs.get(canon) or {"name": canon, "tier": "", "identity": "", "role_labels": [],
                                                  "age": "原文未提及", "mentions": 0, "first_chapter": None,
                                                  "last_chapter": None, "skills": [], "iq_avg": None})
                cb["mentions"] = cnt
                cb["evidence"] = evs[:3]
                cb["in_char_table"] = canon in char_map
                cb["raw_names"] = [raw] if raw and raw != canon else []
                pm[canon] = cb
        people = sorted(pm.values(), key=lambda x: (-(x.get("mentions") or 0), x.get("name") or ""))
        evs = []
        for e in (p.get("main_evidence") or [])[:3]:
            if isinstance(e, dict):
                evs.append({"chapter": e.get("chapter"), "title": e.get("title"), "quote": e.get("quote")})
        places_out.append({
            "id": str(p.get("id") or name),
            "name": name,
            "region": region,
            "category": str(p.get("category") or "地点"),
            "mentions": mentions,
            "first_chapter": first,
            "last_chapter": p.get("last_chapter"),
            "chapters": int(p.get("chapters") or 0),
            "tags": [str(x) for x in (p.get("tags") or []) if x][:6],
            "major": mentions >= 30 or name in ANCHOR_NAMES,
            "angle": float(angle) % 360.0,
            "_angle": float(angle) % 360.0,
            "_dir_explicit": explicit,
            "dir_basis": basis,
            "fields": fields_out,
            "evidence": evs,
            "people": people,
        })

    _assign_layout(places_out)
    for p in places_out:
        p["angle"] = round(float(p.get("_angle", p.get("angle") or 0.0)) % 360.0, 1)
        p.pop("_dir_explicit", None)
        p.pop("_angle", None)
        p["x"] = round(float(p.get("x") or 0.0), 1)
        p["y"] = round(float(p.get("y") or 0.0), 1)

    place_names = {p["name"] for p in places_out}
    links: List[Dict[str, Any]] = []
    seen = set()
    for key in ("relations", "boundaries"):
        for r in rep.get(key) or []:
            if not isinstance(r, dict):
                continue
            s, t = str(r.get("source") or ""), str(r.get("target") or "")
            if s in place_names and t in place_names and s != t:
                k = tuple(sorted([s, t])) + (str(r.get("type") or ""),)
                if k in seen:
                    continue
                seen.add(k)
                links.append({"source": s, "target": t, "type": str(r.get("type") or "关系"),
                              "count": int(r.get("count") or 0)})

    # 主角足迹路线：该角色关联地点中提及量靠前的 14 个，按首现章排序连接
    route_places: List[Dict[str, Any]] = []
    if top_char:
        cand = [p for p in places_out if any(x.get("name") == top_char for x in p.get("people") or [])]
        cand.sort(key=lambda p: (-int(p.get("mentions") or 0), p.get("name") or ""))
        route_places = cand[:14]
        route_places.sort(key=lambda p: (p.get("first_chapter") if isinstance(p.get("first_chapter"), int) else 99999, p.get("name") or ""))
    route_ids = [p["id"] for p in route_places]
    route_set = set(route_ids)
    for p in places_out:
        p["on_route"] = p["id"] in route_set

    regions = []
    for r in REGIONS:
        ps = [p for p in places_out if p["region"] == r]
        if ps:
            regions.append({"name": r, "color": REGION_COLOR[r], "count": len(ps),
                            "base_angle": REGION_BASE_ANGLE.get(r), "people": len({x["name"] for p in ps for x in p["people"]})})

    meta = rep.get("meta") or {}
    return {
        "meta": {
            "label": meta.get("label") or "",
            "version": meta.get("version") or "",
            "generated_at": meta.get("generated_at") or "",
            "source": meta.get("source") or "",
            "disclaimer": "方位排布为示意：地名方位字/原文方位线索优先，其余按区域推测；不是测绘坐标。地点说明、角色信息均来自自动抽取线索，缺项标「原文未提及」，需回原文复核。",
        },
        "stats": {
            "places": len(places_out),
            "regions": len(regions),
            "characters_total": len(chars),
            "characters_on_map": len({x["name"] for p in places_out for x in p["people"]}),
            "route_owner": top_char,
            "route_places": len(route_ids),
            "links": len(links),
        },
        "regions": regions,
        "places": places_out,
        "links": links,
        "route": {"owner": top_char, "place_ids": route_ids,
                  "note": "按主角关联地点的首现章节排序连接，仅作剧情足迹示意，非真实路程。"},
    }


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>方位世界地图 · __TITLE__</title>
<style>
:root{
  --paper:#fbf6ea;--paper2:#f4ecda;--card:#fffdf7;--ink:#1f2933;--muted:#6b7280;--line:#d8ccb7;
  --accent:#7c4a2d;--gold:#a87932;--blue:#2f6b9a;--green:#2f8f6b;--purple:#7a5aa6;--brown:#9a5a2f;
}
*{box-sizing:border-box}
html,body{margin:0;padding:0}
body{background:radial-gradient(circle at top left,#fffaf0 0,#f5eddc 48%,#efe4cd 100%);color:var(--ink);
  font-family:"Noto Sans SC","Microsoft YaHei","PingFang SC",system-ui,-apple-system,"Segoe UI",sans-serif;line-height:1.6}
.wrap{max-width:1440px;margin:0 auto;padding:18px 16px 48px}
header.masthead{background:linear-gradient(135deg,#2b2118,#553824 55%,#75512f);color:#fff7e8;border-radius:18px;padding:22px 24px;box-shadow:0 10px 28px rgba(55,35,18,.2)}
header .kicker{font-size:12px;letter-spacing:2px;color:#f1d7ad;font-weight:700}
header h1{margin:6px 0 4px;font-size:26px;line-height:1.25}
header .sub{margin:0;color:#f0e0c6;font-size:13px}
.stats{display:flex;flex-wrap:wrap;gap:10px;margin:16px 0 12px}
.stat{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:8px 14px;min-width:128px;box-shadow:0 2px 6px rgba(60,40,15,.05)}
.stat b{display:block;font-size:20px;color:var(--accent);line-height:1.2}
.stat span{font-size:12px;color:var(--muted)}
.controls{display:flex;flex-wrap:wrap;gap:10px;align-items:center;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px 14px;margin-bottom:12px}
.controls input[type=search]{flex:1 1 220px;min-width:180px;padding:8px 12px;border:1px solid var(--line);border-radius:10px;background:#fffdf8;font-size:14px;color:var(--ink)}
.chips{display:flex;flex-wrap:wrap;gap:6px}
.chip{border:1px solid var(--line);background:#fffdf8;border-radius:999px;padding:4px 10px;font-size:12px;cursor:pointer;color:#4b3a2a;user-select:none}
.chip.active{background:#3d2c1d;color:#fff7e8;border-color:#3d2c1d}
.chip .dot{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:5px;vertical-align:middle}
.toggle{border:1px solid var(--line);background:#fffdf8;border-radius:10px;padding:6px 10px;font-size:12px;cursor:pointer;color:#4b3a2a;user-select:none}
.toggle.active{background:#f3e5cd;border-color:#c9a56b;color:#5a3518;font-weight:700}
.reset{border:1px solid #caa56f;background:#f8ecd8;border-radius:10px;padding:6px 10px;font-size:12px;cursor:pointer;color:#5a3518}
.layout{display:grid;grid-template-columns:minmax(0,1.72fr) minmax(330px,.78fr);gap:14px;align-items:start}
.map-card,.panel{background:var(--card);border:1px solid var(--line);border-radius:16px;box-shadow:0 4px 14px rgba(65,45,20,.07)}
.map-card{padding:12px 12px 10px;overflow:hidden}
.map-head{display:flex;flex-wrap:wrap;justify-content:space-between;gap:6px;align-items:center;padding:2px 4px 8px}
.map-head h2{margin:0;font-size:17px;color:#4a2f1b}
.map-head .hint{font-size:12px;color:var(--muted)}
.map-box{position:relative;background:
  radial-gradient(ellipse at center,rgba(255,252,242,.95),rgba(244,233,213,.9)),repeating-linear-gradient(0deg,rgba(120,90,50,.035) 0 1px,transparent 1px 26px),repeating-linear-gradient(90deg,rgba(120,90,50,.035) 0 1px,transparent 1px 26px);
  border:1px solid #e0d3bd;border-radius:12px;overflow:hidden}
svg#compass{display:block;width:100%;height:auto;min-height:420px;touch-action:manipulation}
.legend{display:flex;flex-wrap:wrap;gap:8px 14px;align-items:center;padding:8px 4px 2px;font-size:12px;color:#5b4a38}
.legend span.lg{display:inline-flex;align-items:center;gap:5px}
.legend i.dot{display:inline-block;width:10px;height:10px;border-radius:50%}
.legend i.line{display:inline-block;width:22px;height:0;border-top:2px dashed #b8860b}
.legend i.line.rel{border-top:1px dotted #8d7c69}
.panel{position:sticky;top:12px;max-height:calc(100vh - 30px);display:flex;flex-direction:column;overflow:hidden}
.tabs{display:flex;border-bottom:1px solid var(--line);background:#fbf3e4;border-radius:16px 16px 0 0;flex:0 0 auto}
.tabs button{flex:1;border:0;background:transparent;padding:11px 8px;font-size:14px;font-weight:700;color:#7a6047;cursor:pointer}
.tabs button.active{color:#3d2614;background:#fffdf7;box-shadow:inset 0 -3px 0 var(--gold)}
.panel-body{padding:14px 14px 18px;overflow-y:auto;flex:1 1 auto}
.overview h3{margin:0 0 6px;font-size:16px;color:#4a2f1b}
.overview p{margin:6px 0;font-size:13px;color:#4d4032}
.quick{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0 2px}
.quick button{border:1px solid var(--line);background:#fffaf0;border-radius:999px;padding:4px 10px;font-size:12px;cursor:pointer;color:#5a3b22}
.place-title{display:flex;gap:8px;align-items:flex-start;justify-content:space-between}
.place-title h3{margin:0;font-size:20px;line-height:1.25;color:#3d2614}
.badge{display:inline-block;border-radius:999px;padding:2px 8px;font-size:11px;font-weight:700;white-space:nowrap;border:1px solid rgba(0,0,0,.06)}
.badge.region{color:#fff}
.meta{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0 4px}
.meta .tag{display:inline-block;background:#f3eadb;border:1px solid #e2d2b8;border-radius:6px;padding:2px 7px;font-size:11px;color:#674a2d}
.fields{display:grid;grid-template-columns:1fr;gap:6px;margin:10px 0}
.field{border-left:3px solid #dcc7a5;padding:3px 0 3px 8px}
.field .k{font-size:12px;font-weight:700;color:#6e4d2e}
.field .v{font-size:13px;color:#30271f}
.field .quote{font-size:11px;color:#8b7a66;margin-top:2px}
.status-miss{color:#9a8b78;font-style:italic}
.ev-list{margin:6px 0 0;padding-left:0;list-style:none}
.ev-list li{font-size:12px;color:#5e5040;padding:5px 8px;margin:4px 0;background:#fbf5e9;border-radius:8px;border:1px solid #eadcc5}
.ev-list b{color:#7a4a23}
.section-h{font-size:13px;font-weight:800;color:#5a3518;margin:14px 0 6px;display:flex;align-items:center;gap:6px}
.people{display:flex;flex-direction:column;gap:8px}
.person{border:1px solid #e3d4bc;border-radius:10px;padding:8px 10px;background:#fffdf8}
.person .top{display:flex;gap:8px;align-items:center}
.avatar{width:30px;height:30px;border-radius:50%;background:#f0dfc4;color:#6b3f1f;display:flex;align-items:center;justify-content:center;font-weight:800;font-size:13px;flex:0 0 auto}
.person .nm{font-weight:800;color:#3c2a19;font-size:14px}
.person .role{font-size:12px;color:#6f604e}
.person .mini{font-size:11px;color:#85735f;margin-top:2px}
.person .skills{display:flex;flex-wrap:wrap;gap:4px;margin-top:5px}
.person .skills span{font-size:10px;background:#f5ecdd;border-radius:999px;padding:1px 7px;color:#68492e}
.person details{margin-top:4px}
.person summary{font-size:11px;color:#89623b;cursor:pointer}
.person details .quote{font-size:11px;color:#6f604e;background:#fbf4e7;border-radius:6px;padding:5px 7px;margin-top:4px}
.no-data{font-size:12px;color:#9a8b78;font-style:italic}
.list-search{margin-bottom:8px}
.list{display:flex;flex-direction:column;gap:5px}
.list-item{display:flex;justify-content:space-between;gap:8px;align-items:center;padding:7px 9px;border:1px solid #e4d7c1;border-radius:9px;background:#fffdf8;cursor:pointer;font-size:13px}
.list-item:hover{border-color:#c8a26c;background:#fff8eb}
.list-item.active{border-color:#9a6a34;background:#f8ead4}
.list-item .lname{font-weight:700;color:#3d2b1b}
.list-item .lmeta{font-size:11px;color:#85735f;white-space:nowrap}
footer{font-size:12px;color:#7d6c58;margin-top:14px;padding:0 6px}
svg text{font-family:"Noto Sans SC","Microsoft YaHei",sans-serif}
svg .axis{stroke:#b8a58a;stroke-dasharray:6 7;stroke-width:1}
svg .ring{fill:none;stroke:#cdbc9f;stroke-dasharray:3 7;stroke-width:1}
svg .ring-label{font-size:11px;fill:#a18f77}
svg .cardinal{font-size:30px;font-weight:800;fill:#b7a48a;opacity:.7}
svg .zone{font-size:12px;font-weight:700;opacity:.72}
svg .marker{cursor:pointer;transition:opacity .18s}
svg .marker .dot{stroke:#fff8ec;stroke-width:1.6}
svg .marker .halo{fill:none;stroke-width:1.4;opacity:.55}
svg .marker.major .dot{stroke-width:2.2}
svg .marker.selected .dot{stroke:#1f2933;stroke-width:2.2}
svg .marker.selected .halo{opacity:1;stroke:#3d2c1d;stroke-width:2}
svg .marker.dim{opacity:.16;pointer-events:none}
svg .label{font-size:12px;fill:#30261d;paint-order:stroke;stroke:#fffaf0;stroke-width:3.6px;stroke-linejoin:round;pointer-events:none}
svg .label.major{font-weight:700;font-size:12.5px}
svg .label.hide{display:none}
svg .route-line{fill:none;stroke:#b8860b;stroke-width:2.4;stroke-dasharray:8 6;opacity:.75;marker-end:url(#arrowGold)}
svg .relation-line{fill:none;stroke:#8d7c69;stroke-width:1.1;stroke-dasharray:2 4;opacity:.42}
svg .relation-line.hide,svg .route-line.hide{display:none}
.compass-note{font-size:10px;fill:#8d7a62}
@media(max-width:1050px){.layout{grid-template-columns:1fr}.panel{position:static;max-height:none}}
@media(max-width:620px){.wrap{padding:10px 8px 32px}header h1{font-size:20px}.stat{min-width:104px;padding:6px 10px}.stat b{font-size:17px}svg#compass{min-height:320px}.controls{padding:9px}}
</style>
</head>
<body>
<div class="wrap">
  <header class="masthead">
    <div class="kicker">WORLD ATLAS · COMPASS MAP · 东/南/西/北交互示意图</div>
    <h1>🧭 《__TITLE__》方位世界地图</h1>
    <p class="sub">上北下南 · 左西右东 · 区域着色 + 同心圈层 + 剧情足迹路线 · 点击地点查看说明与全部关联角色</p>
    <p class="sub" style="margin-top:8px"><a href="world-map.html" style="color:#f0c060;font-weight:700">🗺️ 返回世界地图</a> · <a href="../index.html" style="color:#f0c060;font-weight:700">🏠 项目总览</a> · <a href="../systems/system-map.html" style="color:#f0c060;font-weight:700">⚔️ 装备/货币系统</a> · <a href="../martial/martial-map.html" style="color:#f0c060;font-weight:700">🥋 武学体系</a></p>
  </header>
  <div class="stats" id="stats"></div>
  <div class="controls">
    <input id="search" type="search" placeholder="🔍 搜索地点名 / 区域 / 角色名 / 地形…">
    <div class="chips" id="regionChips"></div>
    <button class="toggle active" id="toggleRoute" title="显示/隐藏主角足迹路线">🧵 剧情路线</button>
    <button class="toggle" id="toggleRel" title="显示/隐藏地点关系与边界线">🔗 关系线</button>
    <button class="toggle" id="toggleLabels" title="显示/隐藏全部小地名标签">🏷️ 全部地名</button>
    <button class="reset" id="resetBtn">↺ 重置</button>
  </div>
  <div class="layout">
    <section class="map-card">
      <div class="map-head">
        <h2>东 · 南 · 西 · 北 方位分布图</h2>
        <span class="hint">提示：点击圆点/菱形标记或右侧列表；缺项显示「原文未提及」</span>
      </div>
      <div class="map-box">
        <svg id="compass" viewBox="0 0 1400 900" role="img" aria-label="按东南西北方位分布的交互地图"></svg>
      </div>
      <div class="legend" id="legend"></div>
    </section>
    <aside class="panel">
      <div class="tabs">
        <button id="tabDetail" class="active">📍 地点详情</button>
        <button id="tabList">🗂️ 全部地点</button>
      </div>
      <div class="panel-body">
        <div id="detailPane"></div>
        <div id="listPane" hidden>
          <div class="list-search"><input id="listSearch" type="search" placeholder="筛选地点 / 角色…" style="width:100%;padding:8px 10px;border:1px solid #d8ccb7;border-radius:9px;background:#fffdf8"></div>
          <div class="list" id="placeList"></div>
        </div>
      </div>
    </aside>
  </div>
  <footer id="footer"></footer>
</div>
<script id="compass-data" type="application/json">__PAYLOAD__</script>
<script>
(function(){
  const DATA = JSON.parse(document.getElementById('compass-data').textContent);
  const SVG_NS = 'http://www.w3.org/2000/svg';
  const CX = 700, CY = 450;
  const state = { region: '全部', query: '', selectedId: null, showRoute: true, showRel: false, showAllLabels: false, tab: 'detail' };
  const places = DATA.places || [];
  const byId = Object.fromEntries(places.map(p => [p.id, p]));
  const regionColors = Object.fromEntries((DATA.regions || []).map(r => [r.name, r.color]));
  const regionColor = (p) => p.region === '界域/特殊空间' ? '#a87932' : (regionColors[p.region] || '#7c4a2d');

  const el = (id) => document.getElementById(id);
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const svg = el('compass');
  function svgEl(tag, attrs, parent){
    const n = document.createElementNS(SVG_NS, tag);
    if(attrs) for(const [k,v] of Object.entries(attrs)) n.setAttribute(k, v);
    if(parent) parent.appendChild(n);
    return n;
  }
  function matches(p){
    if(state.region !== '全部' && p.region !== state.region) return false;
    const q = state.query.trim().toLowerCase();
    if(!q) return true;
    const hay = [p.name, p.region, p.category, ...(p.tags||[]), ...(p.people||[]).map(x=>x.name),
      ...Object.values(p.fields||{}).flatMap(f=>f.values||[])].join(' ').toLowerCase();
    return hay.includes(q);
  }
  function clippedText(s, n){ s = String(s || ''); return s.length > n ? s.slice(0, n) + '…' : s; }

  // 基础 SVG 背景
  function drawBackground(){
    svg.innerHTML = '';
    const defs = svgEl('defs', null, svg);
    const mk = svgEl('marker', {id:'arrowGold', viewBox:'0 0 10 10', refX:'8.5', refY:'5', markerWidth:'7', markerHeight:'7', orient:'auto-start-reverse'}, defs);
    svgEl('path', {d:'M0,0 L10,5 L0,10 z', fill:'#b8860b'}, mk);
    const R = [[215,140,'内圈 · 核心/高频'],[360,235,'中圈 · 常往'],[510,330,'外圈 · 远域/界域']];
    for(const [rx,ry,label] of R){
      svgEl('ellipse', {cx:CX, cy:CY, rx, ry, class:'ring'}, svg);
    }
    // 轴线
    svgEl('line', {x1:70, y1:CY, x2:1330, y2:CY, class:'axis'}, svg);
    svgEl('line', {x1:CX, y1:55, x2:CX, y2:845, class:'axis'}, svg);
    // 四象限大字
    const card = [['北', CX, 72, 'middle'], ['南', CX, 848, 'middle'], ['西', 86, CY+10, 'start'], ['东', 1314, CY+10, 'end']];
    for(const [t,x,y,anchor] of card){ const n = svgEl('text', {x, y, class:'cardinal', 'text-anchor':anchor}, svg); n.textContent = t; }
    // 圈层标签
    const ringLabels = [['内圈 · 核心/高频', CX+220, CY-118], ['中圈 · 常往', CX+366, CY-205], ['外圈 · 远域/界域', CX+516, CY-300]];
    for(const [t,x,y] of ringLabels){ const n = svgEl('text', {x, y, class:'ring-label'}, svg); n.textContent = t; }
    // 区域提示（基准方向）
    const zones = [
      ['现代/武道界 · 西南', 355, 705, '#2f6b9a'],
      ['修真界 · 西北', 170, 235, '#9a5a2f'],
      ['仙界/神界 · 东北', 1030, 235, '#7a5aa6'],
      ['海外/南域 · 东南', 1040, 705, '#2f8f6b'],
      ['界域/特殊空间 · 外环', 1250, 500, '#a87932']
    ];
    for(const [t,x,y,c] of zones){ const n = svgEl('text', {x, y, class:'zone', fill:c, 'text-anchor': (x>CX?'end':'start')}, svg); n.textContent = t; }
    // 中心罗盘
    const g = svgEl('g', {transform:`translate(${CX},${CY})`}, svg);
    svgEl('circle', {r:44, fill:'#fffaf0', stroke:'#c9b08b', 'stroke-width':1.6}, g);
    svgEl('circle', {r:34, fill:'none', stroke:'#ddc9a9', 'stroke-width':1, 'stroke-dasharray':'2 4'}, g);
    const pts = [[0,-34],[8,-8],[34,0],[8,8],[0,34],[-8,8],[-34,0],[-8,-8]];
    svgEl('polygon', {points: pts.map(p=>p.join(',')).join(' '), fill:'#7c4a2d', opacity:'0.88'}, g);
    const nT = svgEl('text', {x:0, y:-48, 'text-anchor':'middle', 'font-size':12, 'font-weight':800, fill:'#5a3518'}, g); nT.textContent = '北 N';
    const sT = svgEl('text', {x:0, y:57, 'text-anchor':'middle', 'font-size':11, fill:'#7d6a54'}, g); sT.textContent = '南 S';
    const wT = svgEl('text', {x:-58, y:4, 'text-anchor':'end', 'font-size':11, fill:'#7d6a54'}, g); wT.textContent = '西 W';
    const eT = svgEl('text', {x:58, y:4, 'text-anchor':'start', 'font-size':11, fill:'#7d6a54'}, g); eT.textContent = '东 E';
    const note = svgEl('text', {x:0, y:70, 'text-anchor':'middle', class:'compass-note'}, g); note.textContent = '方位示意图 · 非测绘';
  }

  function drawRoutesAndRelations(){
    const gRel = svgEl('g', {id:'layer-rel'}, svg);
    for(const l of (DATA.links || [])){
      const a = places.find(p => p.name === l.source), b = places.find(p => p.name === l.target);
      if(!a || !b) continue;
      const n = svgEl('line', {x1:a.x, y1:a.y, x2:b.x, y2:b.y, class:'relation-line' + (state.showRel ? '' : ' hide')}, gRel);
      const t = svgEl('title', null, n); t.textContent = `${l.source} ↔ ${l.target} · ${l.type}${l.count ? '（'+l.count+'）' : ''}`;
    }
    const gRoute = svgEl('g', {id:'layer-route'}, svg);
    const ids = (DATA.route || {}).place_ids || [];
    for(let i=0;i<ids.length-1;i++){
      const a = byId[ids[i]], b = byId[ids[i+1]];
      if(!a || !b) continue;
      const mx = (a.x + b.x)/2 + (a.y - b.y)*0.08;
      const my = (a.y + b.y)/2 + (b.x - a.x)*0.08;
      const path = svgEl('path', {d:`M${a.x},${a.y} Q${mx},${my} ${b.x},${b.y}`, class:'route-line' + (state.showRoute ? '' : ' hide')}, gRoute);
      const t = svgEl('title', null, path); t.textContent = `剧情足迹（推测）：${a.name} → ${b.name}`;
    }
  }

  function drawMarkers(){
    const g = svgEl('g', {id:'layer-markers'}, svg);
    for(const p of places){
      const active = matches(p);
      const sel = p.id === state.selectedId;
      const mg = svgEl('g', {class:'marker' + (p.major ? ' major': '') + (sel ? ' selected':'') + (active ? '' : ' dim'), 'data-id': p.id, transform:`translate(${p.x},${p.y})`, tabindex:'0', role:'button', 'aria-label': p.name + '，点击查看'}, g);
      const color = regionColor(p);
      const r = 6 + Math.min(5, Math.sqrt(Math.max(1, p.mentions || 1))/6);
      svgEl('circle', {r: r + 5, class:'halo', stroke: color}, mg);
      if(p.region === '界域/特殊空间'){
        svgEl('rect', {x:-r*0.82, y:-r*0.82, width:r*1.64, height:r*1.64, rx:2, transform:'rotate(45)', fill: color, stroke:'#fff8ec', 'stroke-width':1.8, class:'dot'}, mg);
      } else {
        svgEl('circle', {r, fill: color, class:'dot'}, mg);
      }
      const t = svgEl('title', null, mg); t.textContent = `${p.name} · ${p.region} · ${p.category} · ${p.mentions}次（点击查看说明与角色）`;
      const show = active && (p.major || state.showAllLabels || sel);
      if(show){
        const dx = p.x < CX ? -11 : 11;
        const anchor = p.x < CX ? 'end' : 'start';
        const txt = svgEl('text', {x: dx, y: 4, 'text-anchor': anchor, class:'label' + (p.major ? ' major' : '')}, mg);
        txt.textContent = p.name;
      }
    }
    svg.onclick = (e) => {
      const node = e.target.closest ? e.target.closest('.marker') : null;
      if(node && node.dataset.id) selectPlace(node.dataset.id);
    };
    svg.onkeydown = (e) => {
      if(e.key === 'Enter' || e.key === ' '){
        const node = e.target.closest ? e.target.closest('.marker') : null;
        if(node && node.dataset.id){ e.preventDefault(); selectPlace(node.dataset.id); }
      }
    };
  }

  function renderMap(){
    drawBackground();
    drawRoutesAndRelations();
    drawMarkers();
  }

  function updateChrome(){
    const s = DATA.stats || {};
    el('stats').innerHTML = `
      <div class="stat"><b>${esc(s.places)}</b><span>地点/区域</span></div>
      <div class="stat"><b>${esc(s.regions)}</b><span>区域划分</span></div>
      <div class="stat"><b>${esc(s.characters_on_map)}</b><span>地图关联角色</span></div>
      <div class="stat"><b>${esc(s.route_places)}</b><span>主角足迹地点</span></div>
      <div class="stat"><b>${esc(s.links)}</b><span>地点关系/边界</span></div>`;
    const chips = ['全部', ...(DATA.regions || []).map(r => r.name)];
    el('regionChips').innerHTML = chips.map(nm => {
      const cnt = nm === '全部' ? places.length : ((DATA.regions || []).find(r => r.name === nm) || {}).count || 0;
      const col = nm === '全部' ? '#3d2c1d' : (regionColors[nm] || '#7c4a2d');
      return `<span class="chip${state.region===nm?' active':''}" data-region="${esc(nm)}"><span class="dot" style="background:${col}"></span>${esc(nm)} ${cnt}</span>`;
    }).join('');
    el('legend').innerHTML = (DATA.regions || []).map(r => `<span class="lg"><i class="dot" style="background:${r.color}"></i>${esc(r.name)} ${r.count}</span>`).join('')
      + `<span class="lg"><i class="line"></i>剧情足迹（${esc((DATA.route||{}).owner||'主角')}，推测）</span>`
      + `<span class="lg"><i class="line rel"></i>地点关系/边界</span>`
      + `<span class="lg">◆ 特殊空间/秘境</span>`;
    el('footer').textContent = (DATA.meta || {}).disclaimer || '';
    el('footer').insertAdjacentText('beforeend', ' 生成时间：' + ((DATA.meta || {}).generated_at || '') + ' · 位置与角色说明均可在原文复核。');
  }

  function personHTML(x){
    const tierCls = /^S$/i.test(x.tier) ? '#8a2f20' : (/^A$/i.test(x.tier) ? '#7c4a2d' : (/^B$/i.test(x.tier) ? '#5a6b3a' : '#6b7280'));
    const tier = x.tier ? `<span class="badge" style="background:${tierCls};color:#fff">${esc(x.tier)}级</span>` : '';
    const role = [x.identity, ...(x.role_labels||[])].filter(Boolean).slice(0,3).join(' / ') || '身份原文未提及';
    const age = x.age || '原文未提及';
    const chs = (x.first_chapter || x.last_chapter) ? `第${x.first_chapter ?? '?'}–${x.last_chapter ?? '?'}章` : '章节跨度未提及';
    const skills = (x.skills || []).length ? `<div class="skills">${x.skills.map(s => `<span>${esc(s)}</span>`).join('')}</div>` : '';
    const iq = (x.iq_avg != null) ? ` · 行为智商(auto) ${esc(x.iq_avg)}/5` : '';
    const ev = (x.evidence || []).length ? `<details><summary>原文线索（${x.evidence.length}）</summary>${x.evidence.map(e => `<div class="quote">第${esc(e.chapter ?? '?')}章：${esc(clippedText(e.quote, 96))}</div>`).join('')}</details>` : '';
    const alias = (x.raw_names || []).length ? `<div class="mini">原文归并名：${esc((x.raw_names||[]).join('、'))}</div>` : '';
    return `<div class="person"><div class="top"><div class="avatar">${esc((x.name||'?').slice(0,1))}</div><div style="flex:1;min-width:0">
      <div><span class="nm">${esc(x.name)}</span> ${tier} <span class="role">${esc(role)}</span></div>
      <div class="mini">${esc(age)} · ${esc(chs)} · 同句 ${esc(x.mentions)} 次${iq}${x.in_char_table === false ? ' · 角色表未收录' : ''}</div>${alias}</div></div>${skills}${ev}</div>`;
  }

  function fieldHTML(f){
    if(!f || !f.values || !f.values.length) return `<div class="field"><span class="k">${esc(f ? f.label : '')}</span>：<span class="status-miss">「原文未提及」</span></div>`;
    const vals = f.values.map(v => esc(v)).join('；');
    const q = f.quote && f.quote.quote ? `<div class="quote">第${esc(f.quote.chapter ?? '?')}章：${esc(clippedText(f.quote.quote, 78))}</div>` : '';
    return `<div class="field"><span class="k">${esc(f.label)}</span> <span class="badge" style="background:#f3eadb;color:#6e4d2e">${esc(f.status)}</span><div class="v">${vals}</div>${q}</div>`;
  }

  function selectPlace(id){
    state.selectedId = id;
    state.tab = 'detail';
    renderAll();
  }

  function renderDetail(){
    const pane = el('detailPane');
    if(!state.selectedId || !byId[state.selectedId]){
      const top = [...places].sort((a,b)=>b.mentions-a.mentions).slice(0,7);
      pane.innerHTML = `<div class="overview"><h3>🧭 先选一个地点</h3>
        <p>点击地图标记，或从右侧「全部地点」列表选择。详细面板会显示该地说明、<b>所有关联角色</b>与角色简要信息。</p>
        <p>阅读方式：<b>颜色</b>代表区域；<b>离中心越近</b>说明全书提及越多；金色虚线是${esc((DATA.route||{}).owner||'主角')}足迹（推测）；灰色点线是地点关系/边界。</p>
        <p>方位依据：地名以「东/南/西/北」方位字开头优先，其次原文绝对方位句，其余按区域基准方向示意排布；页脚口径已注明。</p>
        <div class="section-h">🔥 高频地点快速入口</div><div class="quick">${top.map(p=>`<button data-id="${esc(p.id)}">${esc(p.name)} · ${p.mentions}</button>`).join('')}</div></div>`;
      pane.querySelectorAll('button[data-id]').forEach(b=>b.onclick=()=>selectPlace(b.dataset.id));
      return;
    }
    const p = byId[state.selectedId];
    const color = regionColor(p);
    const fields = Object.values(p.fields || {}).map(fieldHTML).join('');
    const people = (p.people || []).length ? `<div class="people">${p.people.map(personHTML).join('')}</div>` : `<div class="no-data">「原文未提及」——自动层未检出该地的同句角色共现，需回原文复核。</div>`;
    const evs = (p.evidence || []).length ? `<ul class="ev-list">${p.evidence.map(e=>`<li><b>第${esc(e.chapter ?? '?')}章</b>：${esc(clippedText(e.quote, 96))}</li>`).join('')}</ul>` : `<div class="no-data">原文证据未提及</div>`;
    const rels = (DATA.links || []).filter(l => l.source === p.name || l.target === p.name);
    const relHTML = rels.length ? `<div class="section-h">🔗 相关地点关系 / 边界（${rels.length}）</div><ul class="ev-list">${rels.slice(0,12).map(l=>`<li>${esc(l.source)} ↔ ${esc(l.target)} · ${esc(l.type)}${l.count?'（'+l.count+'章）':''}</li>`).join('')}</ul>` : '';
    pane.innerHTML = `<div class="place-title"><h3>📍 ${esc(p.name)}</h3><span class="badge region" style="background:${color}">${esc(p.region)}</span></div>
      <div class="meta"><span class="tag">${esc(p.category)}</span><span class="tag">首现第${esc(p.first_chapter ?? '?')}章</span><span class="tag">末现第${esc(p.last_chapter ?? '?')}章</span><span class="tag">提及 ${esc(p.mentions)} 次</span><span class="tag">${esc(p.dir_basis || '方位推测')}</span>${(p.tags||[]).map(t=>`<span class="tag">${esc(t)}</span>`).join('')}</div>
      <div class="fields">${fields}</div>
      <div class="section-h">👥 该地角色（${(p.people||[]).length}）<span style="font-weight:400;color:#8b7a66;font-size:11px">按同句提及排序 · 简要信息来自角色表</span></div>
      ${people}${relHTML}
      <div class="section-h">📜 地点原文证据</div>${evs}`;
  }

  function renderList(){
    const q = (el('listSearch').value || state.query || '').trim().toLowerCase();
    const items = places.filter(p => matches(p) && (!q || [p.name,p.region,p.category,...(p.people||[]).map(x=>x.name)].join(' ').toLowerCase().includes(q)))
      .sort((a,b)=>b.mentions-a.mentions);
    el('placeList').innerHTML = items.length ? items.map(p=>`<div class="list-item${p.id===state.selectedId?' active':''}" data-id="${esc(p.id)}">
      <span class="lname"><span class="dot" style="display:inline-block;width:8px;height:8px;border-radius:50%;background:${regionColor(p)};margin-right:6px"></span>${esc(p.name)}</span>
      <span class="lmeta">${esc(p.region)} · ${esc(p.mentions)}次 · 👥${(p.people||[]).length}</span></div>`).join('') : `<div class="no-data">没有匹配的地点</div>`;
    el('placeList').querySelectorAll('.list-item').forEach(n=>n.onclick=()=>selectPlace(n.dataset.id));
  }

  function renderAll(){
    renderChromeState();
    renderMap();
    renderDetail();
    renderList();
  }
  function renderChromeState(){
    document.querySelectorAll('.chip').forEach(c=>c.classList.toggle('active', c.dataset.region === state.region));
    el('toggleRoute').classList.toggle('active', state.showRoute);
    el('toggleRel').classList.toggle('active', state.showRel);
    el('toggleLabels').classList.toggle('active', state.showAllLabels);
    el('tabDetail').classList.toggle('active', state.tab === 'detail');
    el('tabList').classList.toggle('active', state.tab === 'list');
    el('detailPane').hidden = state.tab !== 'detail';
    el('listPane').hidden = state.tab !== 'list';
  }

  el('search').addEventListener('input', (e)=>{
    state.query = e.target.value || '';
    if(state.tab === 'list') el('listSearch').value = state.query;
    renderAll();
  });
  el('listSearch').addEventListener('input', (e)=>{
    state.query = e.target.value || '';
    el('search').value = state.query;
    renderAll();
  });
  el('regionChips').addEventListener('click', (e)=>{
    const c = e.target.closest('.chip'); if(!c) return;
    state.region = c.dataset.region; renderAll();
  });
  el('toggleRoute').onclick = ()=>{ state.showRoute = !state.showRoute; renderAll(); };
  el('toggleRel').onclick = ()=>{ state.showRel = !state.showRel; renderAll(); };
  el('toggleLabels').onclick = ()=>{ state.showAllLabels = !state.showAllLabels; renderAll(); };
  el('resetBtn').onclick = ()=>{ state.region='全部'; state.query=''; state.selectedId=null; state.showRoute=true; state.showRel=false; state.showAllLabels=false; el('search').value=''; el('listSearch').value=''; renderAll(); };
  el('tabDetail').onclick = ()=>{ state.tab='detail'; renderChromeState(); };
  el('tabList').onclick = ()=>{ state.tab='list'; renderChromeState(); };

  updateChrome();
  renderAll();
})();
</script>
</body>
</html>
"""


def render_compass_html(rep: Dict[str, Any], chars: List[Dict[str, Any]]) -> str:
    payload = build_compass_payload(rep, chars)
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    title = html_lib.escape(str((rep.get("meta") or {}).get("label") or "世界地图"))
    return HTML_TEMPLATE.replace("__TITLE__", title).replace("__PAYLOAD__", raw)


if __name__ == "__main__":
    print("compass_map.py：由 world_atlas.py / deep_dive.py world scan 调用，生成 world-compass.html")