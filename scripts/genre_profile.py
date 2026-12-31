#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""genre_profile.py — 题材上下文加载（v1.0.0，Skill v3.29.0）

为 pipeline / health_report / style_gap / narrator_profile / genre_router 提供统一入口：
  - 读 assets/genre-profiles.json（module_policy / style_weights / style_axes）
  - 读项目的 deep-dive/genre/genre-route.json（缺失时回退 project.json 的 genre 字段）
  - 读 assets/genre-packs/<id>.json，并叠加 learned/<id>.json 的已晋升规则
  - 缺包时回退 assets/genre-packs/_generic.json（不抛错）
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

SKILL_ROOT = Path(__file__).resolve().parent.parent
ASSETS = SKILL_ROOT / "assets"
PROFILES_PATH = ASSETS / "genre-profiles.json"
PACK_DIR = ASSETS / "genre-packs"
LEARNED_DIR = PACK_DIR / "learned"

PACK_CATEGORIES = (
    "clue_terms", "relationship_terms", "occupation_terms", "rule_terms",
    "emotion_terms", "payoff_terms", "counterexample_patterns",
)


def _load(path: Path, default: Any = None) -> Any:
    try:
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        pass
    return default


def load_profiles() -> Dict[str, Dict[str, Any]]:
    d = _load(PROFILES_PATH, {}) or {}
    out: Dict[str, Dict[str, Any]] = {}
    for g in d.get("genres") or []:
        if isinstance(g, dict) and g.get("id"):
            out[str(g["id"])] = g
    return out


def get_profile(genre_id: str) -> Optional[Dict[str, Any]]:
    return load_profiles().get(str(genre_id or "").strip())


def profile_summary(genre_id: str) -> str:
    p = get_profile(genre_id)
    return str(p.get("name") or genre_id or "未识别") if p else str(genre_id or "未识别")


def deep_dir_of(target: Path | str) -> Path:
    p = Path(target).expanduser()
    if (p / "deep-dive").is_dir():
        return p / "deep-dive"
    if p.name == "deep-dive":
        return p
    return p / "deep-dive"


def project_dir_of(target: Path | str) -> Path:
    deep = deep_dir_of(target)
    return deep.parent if deep.name == "deep-dive" else Path(target).expanduser()


def read_route(target: Path | str) -> Optional[Dict[str, Any]]:
    """读项目题材路由；优先 deep-dive/genre/genre-route.json，回退 project.json.genre。"""
    deep = deep_dir_of(target)
    proj = project_dir_of(target)
    route = _load(deep / "genre" / "genre-route.json", None)
    if isinstance(route, dict) and route.get("genre"):
        return route
    meta = _load(proj / "project.json", None)
    if not isinstance(meta, dict):
        meta = _load(deep / "_forge" / "book-profile.json", None)
    if isinstance(meta, dict):
        g = str(meta.get("genre") or "").strip()
        if g and get_profile(g):
            return {"genre": g, "source": "project.json", "confidence": 1.0,
                    "secondary": meta.get("secondary_genres") if isinstance(meta.get("secondary_genres"), list) else []}
    return None


def active_genre(target: Path | str) -> Optional[Dict[str, Any]]:
    """返回 {id, name, source, profile, route, pack}；未识别返回 None。"""
    route = read_route(target)
    if not route:
        return None
    gid = str(route.get("genre") or "").strip()
    prof = get_profile(gid)
    if not prof:
        return None
    return {
        "id": gid, "name": prof.get("name") or gid, "source": route.get("source") or "genre-route.json",
        "profile": prof, "route": route, "pack": load_pack(gid),
    }


def module_policy(genre_id: str) -> Dict[str, List[str]]:
    prof = get_profile(genre_id)
    pol = (prof or {}).get("module_policy") if isinstance(prof, dict) else None
    if not isinstance(pol, dict):
        return {"required": [], "optional": [], "not_applicable": []}
    return {
        "required": [str(x) for x in (pol.get("required") or [])],
        "optional": [str(x) for x in (pol.get("optional") or [])],
        "not_applicable": [str(x) for x in (pol.get("not_applicable") or [])],
    }


def not_applicable_modules(target: Path | str) -> Tuple[Set[str], str, str]:
    """返回 (不适用模块集合, 题材id, 题材名)。未识别题材时集合为空（不裁剪，向后兼容）。"""
    act = active_genre(target)
    if not act:
        return set(), "", ""
    return set(module_policy(act["id"])["not_applicable"]), act["id"], act["name"]


def is_not_applicable(target: Path | str, module_id: str) -> Tuple[bool, str]:
    act = active_genre(target)
    if not act:
        return False, ""
    if module_id in module_policy(act["id"])["not_applicable"]:
        return True, f"题材《{act['name']}》不适用该模块（genre-profiles.module_policy.not_applicable）"
    return False, ""


def style_weights(genre_id: Optional[str]) -> Dict[str, float]:
    prof = get_profile(genre_id or "")
    w = ((prof or {}).get("style_weights") or {}) if isinstance(prof, dict) else {}
    out = {"language": 1.0, "narrative": 1.0, "rhythm": 1.0, "character_world": 1.0, "commercial": 1.0}
    for k in out:
        try:
            if k in w:
                out[k] = round(float(w[k]), 2)
        except Exception:
            pass
    return out


def style_context(target: Path | str) -> Dict[str, Any]:
    """给 style_gap 用：{id,name,source,weights}；未识别返回权重全 1。"""
    act = active_genre(target)
    if not act:
        return {"id": "", "name": "", "source": "default", "weights": style_weights(None)}
    return {"id": act["id"], "name": act["name"], "source": act["source"],
            "weights": style_weights(act["id"]), "route": act["route"]}


def load_pack(genre_id: str, pack_dir: Optional[Path] = None, learned_dir: Optional[Path] = None) -> Dict[str, Any]:
    """加载题材词包并叠加已晋升 learned 规则；缺失回退 _generic（不抛错）。"""
    pdir = Path(pack_dir) if pack_dir else PACK_DIR
    ldir = Path(learned_dir) if learned_dir else (pdir / "learned")
    generic = _load(pdir / "_generic.json", {}) or {}
    gid = str(genre_id or "").strip()
    base = _load(pdir / f"{gid}.json", None) if gid else None
    used_fallback = not isinstance(base, dict)
    pack = json.loads(json.dumps(generic, ensure_ascii=False)) if generic else {}
    if isinstance(base, dict):
        pack.update(base)
    pack["fallback_to_generic"] = used_fallback
    # learned 叠加：每条规则 {type:'keyword', category, value, books, promoted_at}
    learned = _load(ldir / f"{gid}.json", None) if gid else None
    learned_applied: List[Dict[str, Any]] = []
    if isinstance(learned, dict):
        for r in learned.get("rules") or []:
            if not isinstance(r, dict):
                continue
            cat = str(r.get("category") or "")
            val = str(r.get("value") or "").strip()
            if r.get("type") == "keyword" and cat in PACK_CATEGORIES and val:
                arr = list(pack.get(cat) or [])
                if val not in arr:
                    arr.append(val)
                pack[cat] = arr
                learned_applied.append(r)
            elif r.get("type") == "style_axis" and val:
                ax = str(r.get("axis") or "")
                if ax:
                    axes = dict(pack.get("style_axes") or {})
                    axes[ax] = val
                    pack["style_axes"] = axes
                    learned_applied.append(r)
    pack["learned_version"] = learned.get("version") if isinstance(learned, dict) else 0
    pack["learned_applied"] = len(learned_applied)
    return pack


def term_list(genre_id: Optional[str], category: str, pack: Optional[Dict[str, Any]] = None) -> List[str]:
    """取某类词：题材词包优先，缺包/缺类回退通用；去重保序，过滤空串。"""
    p = pack if isinstance(pack, dict) else load_pack(genre_id or "")
    raw = p.get(category) if isinstance(p.get(category), list) else []
    out: List[str] = []
    for x in raw or []:
        s = str(x).strip()
        if s and s not in out:
            out.append(s)
    return out


def narrator_axes(target: Path | str) -> Dict[str, Any]:
    act = active_genre(target)
    if not act:
        return {"genre": "", "genre_name": "", "target_axes": {}, "source": "default"}
    return {"genre": act["id"], "genre_name": act["name"],
            "target_axes": dict((act["profile"].get("style_axes") or {})),
            "source": "genre-profiles.style_axes"}
