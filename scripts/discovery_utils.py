#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""discovery_utils.py — 敌方 / 能力单元的公共发现层（v1.0 / Skill v3.12）

职责：
  - 统一停用词、专名/泛称判断、实体名清洗；
  - 统一章节定位、短证截取（<=30 字）、原文子串校验；
  - 统一读取项目已生成模块（characters / world / identity / systems / martial / arts / plot）；
  - 统一阶段（book-map 分段）与章节区间工具。

注意：本模块只提供“候选线索”，不把自动判断写成原文定论。
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

VERSION = "1.1"

import config_loader as _cfg

# 词表单源：本模块不再内嵌泛称词；统一从 assets 词表读取，单书追加词放
# <项目>/deep-dive/_forge/book-lexicon.json（blacklist/stopwords/noise）。
_ENEMY_TAX = _cfg.load_asset("enemy-taxonomy.json", {}) or {}
_MANUAL_TAX = _cfg.load_asset("manual-taxonomy.json", {}) or {}
_CAP_TAX = (_MANUAL_TAX.get("capability") or {}) if isinstance(_MANUAL_TAX, dict) else {}

ENEMY_GENERIC_STOP = set(_ENEMY_TAX.get("stopwords") or [])
CAPABILITY_GENERIC_STOP = set(_CAP_TAX.get("generic_stop") or [])
GENERIC_CAPABILITY_MODIFIERS = tuple(_CAP_TAX.get("generic_modifiers") or [])
CAPABILITY_SUFFIXES = list(dict.fromkeys(sorted(_CAP_TAX.get("suffixes") or [], key=len, reverse=True)))
CAPABILITY_MODIFIER_ONLY = set(_CAP_TAX.get("modifier_only") or [])
LEADING_NOISE = sorted(_CAP_TAX.get("leading_noise") or [], key=len, reverse=True)


def load_json(path: Path | str) -> Dict[str, Any]:
    p = Path(path)
    if not p.is_file():
        return {}
    try:
        d = json.loads(p.read_text(encoding="utf-8-sig"))
    except Exception:
        return {}
    return d if isinstance(d, dict) else {}


def write_json(path: Path | str, obj: Any) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def is_cjk(s: str) -> bool:
    return bool(s) and all("\u4e00" <= ch <= "\u9fff" for ch in s)


def normalize_text(s: str) -> str:
    return re.sub(r"\s+", "", str(s or ""))


def strip_name_noise(raw: str) -> str:
    s = str(raw or "").strip(" \t\r\n，。！？；：、“”\"'「」『』（）()[]【】")
    changed = True
    while changed and s:
        changed = False
        for p in LEADING_NOISE:
            if s.startswith(p) and len(s) > len(p) + 1:
                s = s[len(p):]
                changed = True
                break
        for tail in ("的", "之", "了", "着", "地", "得", "和", "与", "及", "或", "是", "有", "在"):
            if s.endswith(tail) and len(s) > 2:
                s = s[:-1]
                changed = True
                break
    return s.strip(" \t\r\n，。！？；：、“”\"'「」『』（）()[]【】")


def is_noise_entity(name: str, *, allow_generic_race: bool = False) -> bool:
    s = str(name or "").strip()
    if not s or len(s) < 2 or len(s) > 10:
        return True
    if s in ENEMY_GENERIC_STOP:
        return True
    if not allow_generic_race and s in {"人族", "妖族", "魔族", "神族", "仙族", "鬼族", "兽族"}:
        return True
    if not is_cjk(s):
        return True
    if re.fullmatch(r"[0-9零〇一二两三四五六七八九十百千万亿第几]+", s):
        return True
    if re.search(r"(?:的|了|着|吗|呢|吧|啊|呀|哦|嗯|么|谁|哪|这|那)$", s):
        return True
    return False


def is_generic_capability(name: str) -> bool:
    s = str(name or "").strip()
    if not s or len(s) < 2 or len(s) > 12:
        return True
    if s in CAPABILITY_GENERIC_STOP:
        return True
    # 只由类目/后缀本身构成的词不是专名（如“圣体/阵法/之力”）
    if s in CAPABILITY_SUFFIXES or s in CAPABILITY_MODIFIER_ONLY:
        return True
    if not is_cjk(s):
        return True
    # 只由泛称词/数量词拼装，如“血脉神通”“系神通秘籍”“法神通石碑”。
    base = s
    changed = True
    while changed and base:
        changed = False
        for suf in CAPABILITY_SUFFIXES:
            if base.endswith(suf) and len(base) > len(suf):
                prefix = base[:-len(suf)]
                if not prefix or prefix in CAPABILITY_GENERIC_STOP or prefix in CAPABILITY_MODIFIER_ONLY:
                    return True
                # 前缀本身仍是泛称修饰（如“系神通”“龙吟神通”前缀“系”/“龙吟”）
                if prefix.endswith(("系", "大", "小", "法", "血脉", "觉醒", "释放")) and len(prefix) <= 4:
                    if prefix in CAPABILITY_GENERIC_STOP or prefix in {"系", "大", "小", "法", "血脉", "觉醒", "释放"}:
                        return True
                if prefix in GENERIC_CAPABILITY_MODIFIERS:
                    return True
                base = prefix
                changed = True
                break
    # 以泛称词开头的“修饰 + 泛称”组合（无专名信息）
    if re.fullmatch(r"(?:大|小|法|系|血脉|觉醒|释放)?(?:神通|功法|秘籍|大法|秘术|禁术|法则|大道)", s):
        return True
    return False


def cap_quote(s: str, limit: int = 30) -> str:
    q = re.sub(r"\s+", " ", str(s or "")).strip()
    q = q.strip("，。！？；：、“”\"'「」『』（）()[]【】 ")
    return q[:limit]


def quote_in_source(quote: str, source_text: str) -> bool:
    q = normalize_text(quote)
    if not q:
        return False
    return q in normalize_text(source_text)


def split_sentences(text: str) -> List[str]:
    parts = re.split(r"(?<=[。！？!?；;\n])", str(text or ""))
    return [p.strip() for p in parts if p.strip()]


def sentence_around(text: str, start: int, end: Optional[int] = None) -> Tuple[str, int, int]:
    """返回包含 [start, end) 的句子（以中文句末/换行为界）及其绝对起止位置。"""
    end = start if end is None else end
    left = 0
    for ch in "。！？!?；;\n":
        i = text.rfind(ch, 0, start)
        if i + 1 > left:
            left = i + 1
    right = len(text)
    for ch in "。！？!?；;\n":
        i = text.find(ch, end)
        if i != -1 and i + 1 < right:
            right = i + 1
    return text[left:right].strip(), left, right


def book_segments(book_map: Dict[str, Any]) -> List[Dict[str, Any]]:
    segs = book_map.get("segments") or book_map.get("book_segments") or []
    out: List[Dict[str, Any]] = []
    for i, s in enumerate(segs):
        if not isinstance(s, dict):
            continue
        start = s.get("start_chapter") or s.get("start") or s.get("chapter_start")
        end = s.get("end_chapter") or s.get("end") or s.get("chapter_end")
        if start is None or end is None:
            continue
        out.append({
            "id": f"stage{i + 1}",
            "label": str(s.get("label") or f"第{i + 1}段"),
            "start": int(start), "end": int(end),
        })
    if out:
        return out
    chapters = book_map.get("chapters") or []
    if chapters:
        nums = [int(x.get("chapter_no") or 0) for x in chapters if isinstance(x, dict)]
        if nums:
            lo, hi = min(nums), max(nums)
            n = 5
            step = max(1, (hi - lo + 1) // n)
            return [{"id": f"stage{i + 1}", "label": f"第{i + 1}段（第{lo + i * step}–{min(hi, lo + (i + 1) * step - 1)}章）",
                     "start": lo + i * step, "end": min(hi, lo + (i + 1) * step - 1)} for i in range(n)]
    return []


def stage_of(chapter_no: int, segments: Sequence[Dict[str, Any]]) -> str:
    for s in segments:
        if int(s["start"]) <= chapter_no <= int(s["end"]):
            return str(s["id"])
    return "stage?"


def collect_project_sources(deep_dir: Path) -> Dict[str, Any]:
    """读取项目已生成模块，返回统一候选原料（只读，不报错）。"""
    deep = Path(deep_dir)
    chars = load_json(deep / "characters" / "characters.json").get("characters") or []
    world = load_json(deep / "world" / "world-map.json")
    identity = load_json(deep / "identity" / "identity-map.json")
    systems = load_json(deep / "systems" / "system-map.json")
    martial = load_json(deep / "martial" / "martial-map.json")
    arts = load_json(deep / "arts" / "arts-map.json")
    plot = load_json(deep / "plot" / "plot-map.json")
    return {
        "characters": chars,
        "world_factions": world.get("factions") or [],
        "world_places": world.get("places") or [],
        "identity_species": identity.get("species") or [],
        "systems": systems,
        "martial": martial,
        "arts": arts,
        "plot": plot,
    }


def project_source_path(deep_dir: Path | str) -> Optional[Path]:
    deep = Path(deep_dir).resolve()
    root = deep.parent if deep.name == "deep-dive" else deep
    meta = load_json(root / "project.json")
    src = meta.get("source")
    if not src:
        return None
    p = Path(str(src))
    return p if p.exists() else None