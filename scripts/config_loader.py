#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""config_loader.py — 分层配置、单书档案、反馈记录与资产加载（v3.14）

加载优先级（低 → 高）：
  1. assets/policy-defaults.json（全局可调默认）
  2. assets/style-thresholds.json（题材覆盖，由 style_thresholds.resolve 处理）
  3. assets/platform-profiles/<platform>/<YYYY-MM>.json（平台快照）
  4. <项目>/deep-dive/_forge/book-profile.json（自动识别）
  5. <项目>/deep-dive/_forge/book-lexicon.json（本书人工确认词表）

所有资源只读加载；学习/晋升通过显式命令写回并保留版本与来源。
"""
from __future__ import annotations

import datetime as _dt
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

SKILL_ROOT = Path(__file__).resolve().parent.parent
ASSETS = SKILL_ROOT / "assets"
FORGE_DIRNAME = "_forge"
TZ = _dt.timezone(_dt.timedelta(hours=8))

REQUIRED_ASSETS = (
    "module-registry.json",
    "enemy-taxonomy.json",
    "manual-taxonomy.json",
    "effects-taxonomy.json",
    "theme-taxonomy.json",
    "world-taxonomy.json",
    "character-taxonomy.json",
    "craft-taxonomy.json",
    "identity-taxonomy.json",
    "style-thresholds.json",
    "policy-defaults.json",
)


def now_iso() -> str:
    return _dt.datetime.now(TZ).isoformat(timespec="seconds")


def load_json(path: Path | str, default: Any = None) -> Any:
    p = Path(path)
    if not p.is_file():
        return default
    try:
        return json.loads(p.read_text(encoding="utf-8-sig"))
    except Exception:
        return default


def load_asset(relpath: str, default: Any = None) -> Any:
    """读取 assets/<relpath>；缺失时返回 default（不静默抛错，由调用方决定）。"""
    return load_json(ASSETS / relpath, default)


def asset_version(relpath: str) -> str:
    d = load_asset(relpath, {})
    return str((d or {}).get("version") or "")


def deep_merge(base: Any, override: Any) -> Any:
    if isinstance(base, dict) and isinstance(override, dict):
        out = dict(base)
        for k, v in override.items():
            out[k] = deep_merge(out.get(k), v) if k in out else v
        return out
    return override


def deep_dir_of(target: Path | str) -> Path:
    p = Path(target).expanduser().resolve()
    if p.name == "deep-dive" and p.is_dir():
        return p
    if (p / "deep-dive").is_dir():
        return p / "deep-dive"
    return p


def project_dir_of(target: Path | str) -> Path:
    deep = deep_dir_of(target)
    return deep.parent if deep.name == "deep-dive" else deep


def forge_dir(target: Path | str) -> Path:
    return deep_dir_of(target) / FORGE_DIRNAME


def load_book_profile(target: Path | str) -> Dict[str, Any]:
    d = load_json(forge_dir(target) / "book-profile.json", {})
    return d if isinstance(d, dict) else {}


def load_book_lexicon(target: Path | str) -> Dict[str, Any]:
    d = load_json(forge_dir(target) / "book-lexicon.json", {})
    if not isinstance(d, dict):
        return {}
    out = dict(d)
    for key in ("blacklist", "whitelist", "stopwords", "aliases", "noise", "extra_places", "extra_factions"):
        val = out.get(key)
        if isinstance(val, list):
            out[key] = [str(x).strip() for x in val if str(x).strip()]
    return out


def save_book_profile(target: Path | str, data: Dict[str, Any]) -> Path:
    p = forge_dir(target) / "book-profile.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return p


def save_book_lexicon(target: Path | str, data: Dict[str, Any]) -> Path:
    p = forge_dir(target) / "book-lexicon.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return p


def policy_defaults() -> Dict[str, Any]:
    d = load_asset("policy-defaults.json", {})
    return d if isinstance(d, dict) else {}


def policy_get(path: str, default: Any = None) -> Any:
    """按点分路径读取 policy-defaults，如 policy_get('coach.pass_score', 75)。"""
    cur: Any = policy_defaults()
    for key in path.split("."):
        if not isinstance(cur, dict) or key not in cur:
            return default
        cur = cur[key]
    return cur


def module_registry() -> Dict[str, Any]:
    d = load_asset("module-registry.json", {})
    return d if isinstance(d, dict) else {}


def platform_profile(platform: str = "tomato", at: Optional[str] = None) -> Dict[str, Any]:
    """读取平台快照；不指定日期时取最新一份。"""
    root = ASSETS / "platform-profiles" / platform
    if not root.is_dir():
        return {}
    files = sorted(root.glob("*.json"))
    if not files:
        return {}
    if at:
        p = root / f"{at}.json"
        if p.is_file():
            return load_json(p, {})
    return load_json(files[-1], {})


def platform_stale_days(profile: Dict[str, Any]) -> Optional[int]:
    checked = str(profile.get("checked_at") or profile.get("effective_date") or "")
    if not checked:
        return None
    try:
        dt = _dt.date.fromisoformat(checked[:10])
    except Exception:
        return None
    return max(0, (_dt.date.today() - dt).days)


# ---------------------------------------------------------------------------
# 反馈记录（单书，JSONL）
# ---------------------------------------------------------------------------
FEEDBACK_KINDS = (
    "accept", "reject", "rename", "merge", "type_correct", "theme_correct", "note",
    "retention_keep", "retention_rewrite", "retention_misreport", "retention_note",
)


def feedback_path(target: Path | str) -> Path:
    return forge_dir(target) / "feedback.jsonl"


def append_feedback(target: Path | str, event: Dict[str, Any]) -> Path:
    kind = str(event.get("kind") or "note")
    if kind not in FEEDBACK_KINDS:
        raise ValueError(f"未知反馈类型：{kind}（可选：{', '.join(FEEDBACK_KINDS)}）")
    rec = dict(event)
    rec["kind"] = kind
    rec.setdefault("ts", now_iso())
    p = feedback_path(target)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return p


def load_feedback(target: Path | str) -> List[Dict[str, Any]]:
    p = feedback_path(target)
    if not p.is_file():
        return []
    out: List[Dict[str, Any]] = []
    for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            if isinstance(obj, dict):
                out.append(obj)
        except Exception:
            continue
    return out


def slugify(text: str) -> str:
    s = re.sub(r"[^\w\u4e00-\u9fff-]+", "-", str(text or "").strip()).strip("-").lower()
    return s or "book"