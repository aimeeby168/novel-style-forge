#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
style_thresholds.py — 题材可编辑阈值配置（P2）

职责：
  - 读取 assets/style-thresholds.json（默认阈值 + 按题材覆盖）
  - 按 --genre 或 deep-dive/tags/tag-profile.json 的推荐主分类解析题材
  - 为 craft_audit.py / style_spec.py / coach.py 提供同一份阈值

配置冲突优先级：显式 --genre / --thresholds > 标签画像自动推断 > default
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path
from typing import Any, Dict, Optional

SKILL_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PATH = SKILL_ROOT / "assets" / "style-thresholds.json"
GENRE_PROFILES_PATH = SKILL_ROOT / "assets" / "genre-profiles.json"


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _deep_merge(base: Any, override: Any) -> Any:
    if isinstance(base, dict) and isinstance(override, dict):
        out = copy.deepcopy(base)
        for k, v in override.items():
            if k in out:
                out[k] = _deep_merge(out[k], v)
            else:
                out[k] = copy.deepcopy(v)
        return out
    return copy.deepcopy(override)


def load_raw(path: Optional[str] = None) -> Dict[str, Any]:
    p = Path(path).expanduser() if path else DEFAULT_PATH
    if not p.exists():
        raise FileNotFoundError(f"找不到阈值配置：{p}")
    data = _load_json(p)
    if not isinstance(data, dict) or not isinstance(data.get("default"), dict):
        raise ValueError(f"阈值配置格式错误（缺少 default）：{p}")
    return data


def _aliases_for(genre_id: str) -> list[str]:
    """从 genre-profiles.json 取题材别名，用于中文题材名/标签推荐匹配。"""
    try:
        data = _load_json(GENRE_PROFILES_PATH)
    except Exception:
        return []
    for g in data.get("genres", []):
        if g.get("id") == genre_id:
            vals = [g.get("name", "")] + list(g.get("aliases", []) or [])
            return [str(v) for v in vals if v]
    return []


def _match_genre_id(raw: Dict[str, Any], text: Optional[str]) -> Optional[str]:
    if not text:
        return None
    t = str(text).strip()
    if not t:
        return None
    tl = t.lower()
    genres = raw.get("genres", {}) or {}
    for gid, cfg in genres.items():
        if tl == gid.lower():
            return gid
        label = str((cfg or {}).get("label", ""))
        if label and (t == label or label in t or t in label):
            return gid
    # 再按别名命中：命中的别名越长越优先
    best = None
    best_hit = 0
    for gid in genres:
        hits = [a for a in _aliases_for(gid) if a and a in t]
        if hits:
            n = max(len(a) for a in hits)
            if n > best_hit:
                best_hit = n
                best = gid
    return best


def guess_genre_from_tags(deep_dir: Optional[Path], raw: Dict[str, Any]) -> Optional[str]:
    """读取 deep-dive/tags/tag-profile.json 的推荐主分类，尽量映射到阈值题材 id。"""
    if not deep_dir:
        return None
    for rel in ("tags/tag-profile.json", "tags/tag-profile.min.json"):
        p = Path(deep_dir) / rel
        if not p.exists():
            continue
        try:
            tp = _load_json(p)
        except Exception:
            continue
        mc = tp.get("main_category")
        cand = ""
        if isinstance(mc, dict):
            cand = str(mc.get("recommended") or "")
            if not cand:
                cats = mc.get("candidates") or []
                if cats and isinstance(cats[0], dict):
                    cand = str(cats[0].get("name") or "")
        # 标签主分类只能做严格匹配：避免“历史古代”被通用别名“历史”误配成“历史谍战”
        gid = None
        cand_l = cand.strip().lower()
        for gk, gv in (raw.get("genres") or {}).items():
            label = str((gv or {}).get("label") or "")
            if cand_l == gk.lower() or (label and cand.strip() == label):
                gid = gk
                break
        if not gid:
            gid = None
        if gid:
            return gid
    return None


def resolve(genre: Optional[str] = None, path: Optional[str] = None,
            deep_dir: Optional[Any] = None, allow_guess: bool = True) -> Dict[str, Any]:
    """返回 {genre_id, genre_name, source, engine, thresholds, note}。"""
    raw = load_raw(path)
    default = raw["default"]
    gid: Optional[str] = None
    source = "default"
    if genre:
        gid = _match_genre_id(raw, genre)
        if not gid:
            raise ValueError(
                f"未知题材：{genre}；可选：{', '.join(sorted((raw.get('genres') or {}).keys()))} 或中文题材名/别名"
            )
        source = "explicit"
    elif allow_guess and deep_dir and Path(deep_dir).exists():
        gid = guess_genre_from_tags(Path(deep_dir), raw)
        if gid:
            source = "tags-profile"
    if not gid:
        merged = copy.deepcopy(default)
        return {
            "genre_id": "default", "genre_name": "通用（default）", "source": "default",
            "engine": (raw.get("thresholds_engine") or {}), "thresholds": merged,
            "note": raw.get("note", ""), "config_path": str(path or DEFAULT_PATH),
        }
    cfg = (raw.get("genres") or {}).get(gid) or {}
    merged = _deep_merge(default, cfg.get("override", {}) or {})
    return {
        "genre_id": gid, "genre_name": cfg.get("label") or gid, "source": source,
        "engine": _deep_merge(raw.get("thresholds_engine") or {}, cfg.get("engine") or {}),
        "thresholds": merged, "note": raw.get("note", ""),
        "config_path": str(path or DEFAULT_PATH),
    }


def _main(argv: Optional[list] = None) -> int:
    ap = argparse.ArgumentParser(description="查看/校验题材阈值配置")
    sub = ap.add_subparsers(dest="cmd", required=True)
    ps = sub.add_parser("show", help="显示某题材合并后的有效阈值")
    ps.add_argument("--genre", default="", help="题材 id/中文名/别名；省略则用 default")
    ps.add_argument("--thresholds", default="", help="自定义 style-thresholds.json 路径")
    ps.add_argument("--deep-dir", default="", help="可选 deep-dive 目录，用标签画像自动推断题材")
    pv = sub.add_parser("validate", help="校验配置 JSON 结构")
    pv.add_argument("--thresholds", default="")
    args = ap.parse_args(argv)

    if args.cmd == "validate":
        try:
            raw = load_raw(args.thresholds or None)
            assert isinstance(raw.get("genres"), dict)
            for gid, cfg in raw["genres"].items():
                assert isinstance(cfg, dict), f"genres.{gid} 不是对象"
                _ = _deep_merge(raw["default"], cfg.get("override") or {})
            print(f"[OK] 阈值配置有效：{args.thresholds or DEFAULT_PATH}（题材 {len(raw['genres'])} 个）")
            return 0
        except Exception as e:
            print(f"[FAIL] {e}", file=sys.stderr)
            return 1

    try:
        res = resolve(args.genre or None, args.thresholds or None, args.deep_dir or None)
    except Exception as e:
        print(f"[FAIL] {e}", file=sys.stderr)
        return 1
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
