#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""capability_discovery.py — 能力单元（Capability Unit）v2 发现/归类/路由/查询（Skill v3.12）

对象不是“秘籍”这一种载体，而是小说里所有可命名的能力/力量/传承单元：
  典籍功法、血脉神通、神器器灵传承、道法法则/融合能量、招式集、单一秘术/身法。
阵法/符箓/丹道/御兽/毒蛊/卜算 → 路由 arts；种族/血脉体质 → identity；神器本体 → systems。

核心：先发现（多信号）→ 12维 facet 归类 → 6类模板路由 → 证据/缺口 → query/check。
所有自动判断都是“线索”，不是原文定论；quote ≤30 字且尽量校验原文子串。
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

import book_scan as bs
import discovery_utils as du
import evidence_pack as ep
import style_forge as sf
import config_loader as cfg

VERSION = "2.3"
ROOT = Path(__file__).resolve().parent.parent
TAX_PATH = ROOT / "assets" / "manual-taxonomy.json"
EFFECTS_TAX_PATH = ROOT / "assets" / "effects-taxonomy.json"
TPL_DIR = ROOT / "assets" / "manual-templates"

DEFAULT_TAX = {
    "stopwords": sorted(du.CAPABILITY_GENERIC_STOP),
    "suffixes": du.CAPABILITY_SUFFIXES,
    "confidence_weights": {"naming": 0.25, "carrier": 0.22, "structure": 0.18, "usage": 0.13, "cost_limit": 0.10, "effects_taxonomy": 0.12},
    "thresholds": {"high": 0.75, "mid": 0.5},
}
TAX = du.load_json(TAX_PATH) or DEFAULT_TAX
EFFECTS_TAX = du.load_json(EFFECTS_TAX_PATH) or {"version": "0", "categories": []}


def _effect_terms() -> List[Tuple[str, str, str, str]]:
    """展开 effects-taxonomy 为 (category_id, sub_id, sub_name, keyword)。"""
    out: List[Tuple[str, str, str, str]] = []
    for cat in EFFECTS_TAX.get("categories") or []:
        cid = str(cat.get("id") or "")
        cname = str(cat.get("name") or cid)
        for sub in cat.get("subcategories") or []:
            sid = str(sub.get("id") or "")
            sname = str(sub.get("name") or sid)
            for kw in sub.get("keywords") or []:
                k = str(kw or "").strip()
                if k:
                    out.append((cid, f"{cid}.{sid}", f"{cname}·{sname}", k))
    return sorted(out, key=lambda x: -len(x[3]))


EFFECT_TERMS = _effect_terms()


def _match_effects(name: str, snippets: Sequence[Dict[str, Any]], cost_ev: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """按原文片段匹配通用效果词表；每子类保留证据最强的一条，最多 8 条。"""
    if not EFFECT_TERMS:
        return []
    rows: List[Dict[str, Any]] = []
    seen_sub: Set[str] = set()
    pool = list(snippets or []) + list(cost_ev or [])
    for s in pool:
        text = str(s.get("snippet") or "")
        if not text:
            continue
        hits: List[Tuple[str, str, str, str]] = []
        used_terms: List[str] = []
        for item in EFFECT_TERMS:
            kw = item[3]
            if kw in text and kw not in used_terms:
                hits.append(item)
                used_terms.append(kw)
        for cid, sid, label, kw in hits:
            if sid in seen_sub:
                continue
            matched = [k for _, s2, _, k in hits if s2 == sid]
            seen_sub.add(sid)
            rows.append({
                "category": cid, "subcategory": sid, "label": label,
                "matched_terms": matched[:4],
                "quote": du.cap_quote(s.get("quote") or s.get("snippet") or "", 30),
                "chapter": s.get("chapter_no") or s.get("chapter"),
                "evidence_role": ep.classify_role(text, s),
            })
            if len(rows) >= 8:
                return rows
    return rows
_CAP_TAX = (TAX.get("capability") or {}) if isinstance(TAX, dict) else {}
STOPWORDS = set(TAX.get("stopwords") or []) | set(_CAP_TAX.get("generic_stop") or []) | du.CAPABILITY_GENERIC_STOP
SUFFIXES = sorted({x for x in (set(_CAP_TAX.get("suffixes") or []) | set(du.CAPABILITY_SUFFIXES)) if x != "法"}, key=len, reverse=True)
SUFFIX_RE = re.compile(r"([\u4e00-\u9fa5]{2,6}(?:" + "|".join(re.escape(x) for x in SUFFIXES) + r"))")
EXTRA_PATTERNS = [re.compile(x) for x in (_CAP_TAX.get("extra_patterns") or []) if x]
# 招式枚举：如“杀神七式分为天杀、地杀、人杀……”/“第一式，天杀”
# 只在“招/式/功法”上下文后的枚举才视为招式名，避免普通“分为…”句子产生噪声
MOVE_ENUM_LIST_RE = re.compile(r"(?:[一二三四五六七八九十百\d]+式|招式|招法|刀法|剑法|拳法|掌法|功法|心法|身法|步法)[^。！？\n]{0,6}(?:分为|分别是|依次是|共有)([^。！？\n]{2,40})")
MOVE_INDEX_RE = re.compile(r"第[一二三四五六七八九十百\d]+(?:式|招|重)[，、：:\s]*([\u4e00-\u9fa5]{2,4})")
TRIM_PREFIX_EXTRA = tuple(_CAP_TAX.get("trim_prefix_extra") or [])
CAP_BLACKLIST = set(_CAP_TAX.get("blacklist") or [])
CAP_CUT_TOKENS = sorted(set(TRIM_PREFIX_EXTRA + tuple(_CAP_TAX.get("cut_tokens") or [])), key=len, reverse=True)
CAP_FUNCTION_CHARS = set(_CAP_TAX.get("function_chars") or [])
CAP_BAD_SUBSTR = tuple(_CAP_TAX.get("bad_substr") or [])
CAP_COMMON_STOP = set(_CAP_TAX.get("common_stop") or [])
CAP_GENERIC_SHENTONG_BASE = set(_CAP_TAX.get("generic_shentong_base") or [])
CAP_LEADING_STRIP = str(_CAP_TAX.get("leading_strip") or "")
PROTAGONIST_TOP_N = int(_CAP_TAX.get("protoplast_top_n") or _CAP_TAX.get("protagonist_top_n") or 500)


def _strip_noise(raw: str) -> str:
    s = du.strip_name_noise(raw)
    # 先砍掉正则带进来的前导动词/虚词：如“看着青帝鼎/开启狂暴之力/凭借杀神七式”
    changed = True
    while changed and len(s) >= 2:
        changed = False
        for tok in CAP_CUT_TOKENS:
            if s.startswith(tok) and len(s) - len(tok) >= 2:
                s = s[len(tok):]
                changed = True
                break
    # 再砍带入的上下文动词：如“寒施展穿山术” → “穿山术”
    for tok in CAP_CUT_TOKENS:
        idx = s.rfind(tok)
        if idx > 0 and len(s) - idx - len(tok) >= 2:
            tail = s[idx + len(tok):]
            if not du.is_generic_capability(tail):
                s = tail
                break
    # “的”前是修饰语：保留最后一段，如“人自创的杀神七式” → “杀神七式”
    if "的" in s and len(s.rsplit("的", 1)[-1]) >= 2:
        s = s.rsplit("的", 1)[-1]
    changed = True
    while changed and s:
        changed = False
        # 单字前导虚词/代词
        if len(s) >= 2 and s[0] in CAP_LEADING_STRIP:
            s = s[1:]
            changed = True
            continue
        for p in TRIM_PREFIX_EXTRA:
            if s.startswith(p) and len(s) > len(p) + 1:
                s = s[len(p):]
                changed = True
                break
        if s.endswith(("的", "之", "了", "着", "地", "得")) and len(s) > 2:
            s = s[:-1]
            changed = True
    # 专名 + 泛称后缀的规范：移形换影神通/天杀神通 → 移形换影/天杀
    if s.endswith("神通") and len(s) > 2:
        base = s[:-2]
        if len(base) < 2 or base in CAP_GENERIC_SHENTONG_BASE:
            return ""
        if base and not du.is_generic_capability(base):
            s = base
    if len(s) >= 4 and s[-1] == s[-2]:
        s = s[:-1]
    return s.strip(" \t\r\n，。！？；：、“”\"'「」『』（）()[]【】 ")


def _valid_cap_name(name: str) -> bool:
    s = str(name or "").strip()
    if not s or s in CAP_BLACKLIST or s in STOPWORDS or s in CAP_COMMON_STOP:
        return False
    if not du.is_cjk(s) or len(s) < 2 or len(s) > 10:
        return False
    if any(ch in CAP_FUNCTION_CHARS for ch in s):
        return False
    if any(x in s for x in CAP_BAD_SUBSTR) or "境" in s:
        return False
    if s.startswith(("个", "种", "些", "用", "把", "被", "将", "让", "给", "对", "向", "从", "于", "为", "以", "可", "能", "会", "要", "想", "就", "都", "也", "还", "又", "再", "很", "太", "更", "最", "不", "没", "无", "一", "两", "几", "数", "这", "那", "哪", "某", "强", "借", "掌", "调", "接", "记", "精", "进", "积", "获", "持", "拥", "现", "当")):
        return False
    if re.match(r"^(?:[一二三四五六七八九十百千万两几\d]+(?:枚|件|种|系|个|把|道|张|颗|滴|丝|缕|层|重|次|位|名))", s):
        return False
    if len(s) == 2 and s.endswith("系"):
        return False
    if re.search(r"(?:身子|身影|身体|一步|一眼|一拳|一掌|一剑|一刀|一声|一下|一闪|一动|一震|一道|一股|一片|一阵|一边|一起|一直|一定|一般|一些|一样|一种|那个|这个|什么|怎么|为什么)", s):
        return False
    if len(s) == 2 and s[-1] in "法术功经诀印果阵符丹鼎塔碑游闪" and s not in {"星闪"}:
        return False
    if s.endswith("闪") and len(s) >= 3 and s[:-1] in {"眼眸", "身形", "目光", "光芒", "眸光", "黑云", "雷光", "火光", "刀光", "剑光", "身影"}:
        return False
    if du.is_generic_capability(s):
        return False
    if re.search(r"(?:的|了|着|吗|呢|吧|啊|呀|哦|嗯|么|谁|哪|这|那)$", s):
        return False
    return True


def _clean_cap(raw: str) -> str:
    s = _strip_noise(raw)
    return s if _valid_cap_name(s) else ""


def _load_context(deep: Path) -> Dict[str, Any]:
    src = du.collect_project_sources(deep)
    chars = src["characters"] or []
    chars_sorted = sorted([c for c in chars if isinstance(c, dict)], key=lambda c: -float(c.get("mentions") or 0))
    top_chars = [str(c.get("name")) for c in chars_sorted[:8] if c.get("name") and not du.is_noise_entity(str(c.get("name")))]
    char_names = [str(c.get("name")) for c in chars_sorted[:120] if c.get("name") and not du.is_noise_entity(str(c.get("name")))]
    return {"sources": src, "top_chars": top_chars, "character_names": set(char_names)}


def _collect_pool(deep: Path, chapters: Sequence[Dict[str, Any]], ctx: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    pool: Dict[str, Dict[str, Any]] = {}
    protag_names = set(ctx.get("top_chars") or []) | set(ctx.get("character_names") or [])
    sys_names: Dict[str, Dict[str, Any]] = {}
    arts_names: Dict[str, Dict[str, Any]] = {}
    identity_names: Dict[str, Dict[str, Any]] = {}

    def add(name: str, source: str, *, mentions: int = 0, aliases: Sequence[Any] = (),
            hint: str = "", sys_ref: str = "", arts_ref: str = "", identity_ref: str = "") -> None:
        s = _clean_cap(name)
        if not s or s in protag_names or any(p in s and len(s) > len(p) for p in (ctx.get("top_chars") or ())):
            return
        c = pool.setdefault(s, {"name": s, "sources": [], "aliases": [], "mentions": 0,
                                "hints": [], "sys_ref": "", "arts_ref": "", "identity_ref": ""})
        if source not in c["sources"]:
            c["sources"].append(source)
        c["mentions"] = max(int(c["mentions"] or 0), int(mentions or 0))
        if hint and hint not in c["hints"]:
            c["hints"].append(hint)
        c["sys_ref"] = c["sys_ref"] or sys_ref
        c["arts_ref"] = c["arts_ref"] or arts_ref
        c["identity_ref"] = c["identity_ref"] or identity_ref
        for a in aliases or []:
            sa = _clean_cap(str(a or ""))
            if sa and sa != s and sa not in c["aliases"]:
                c["aliases"].append(sa)

    src = ctx["sources"]
    # 既有模块
    for a in src["martial"].get("arts") or []:
        if isinstance(a, dict) and a.get("name"):
            add(a["name"], "martial", mentions=int(a.get("mentions") or 0), hint="martial_art")
    for m in src["martial"].get("manuals") or []:
        if isinstance(m, dict) and m.get("name"):
            add(m["name"], "martial_manuals", mentions=10, hint="manual_candidate")
    for key in ("entries", "carriers"):
        for a in (src["arts"] or {}).get(key) or []:
            if isinstance(a, dict) and a.get("name"):
                add(a["name"], f"arts_{key}", mentions=int(a.get("mentions") or 0), hint=str(a.get("class_id") or ""),
                    arts_ref=str(a.get("id") or ""))
    systems = src["systems"] or {}
    for key in ("weapons", "accessories"):
        for a in systems.get(key) or []:
            if isinstance(a, dict) and a.get("name"):
                nm = str(a["name"])
                sys_names[nm] = a
                add(nm, f"systems_{key}", mentions=int(a.get("mentions") or 0), hint=str(a.get("kind") or ""),
                    sys_ref=str(a.get("id") or nm))
    for s in src["identity_species"] or []:
        if isinstance(s, dict) and s.get("name"):
            nm = str(s["name"])
            identity_names[nm] = s
            add(nm, "identity_species", mentions=int(s.get("mentions") or 0), hint="species", identity_ref=str(s.get("id") or ""))
    old_manual = du.load_json(deep / "martial-manual" / "manual-map.json")
    for m in (old_manual.get("data") or {}).get("manuals") or []:
        if isinstance(m, dict) and m.get("title"):
            add(m["title"], "old_manual", mentions=10, hint="manual_card")
    # 原文多模式
    counts: Counter = Counter()
    enum_counts: Counter = Counter()
    for ch in chapters:
        text = ch.get("text") or ""
        for rx in [SUFFIX_RE] + EXTRA_PATTERNS:
            for m in rx.finditer(text):
                raw = m.group(1) if m.lastindex else m.group(0)
                s = _clean_cap(raw)
                if s:
                    counts[s] += 1
        # 成套招式枚举只抽出明确列出的 2–4 字招式名，避免全篇引号喊话噪声
        for m in MOVE_ENUM_LIST_RE.finditer(text):
            parts = [p.strip() for p in re.split(r"[、，,；;]", m.group(1)) if p.strip()]
            # 只接受“短、齐、全是专名候选”的枚举列表；普通叙述句整段丢弃
            if len(parts) >= 2 and len(parts) <= 12 and all(1 <= len(p) <= 4 for p in parts):
                for p in parts:
                    s = _clean_cap(p)
                    if s:
                        enum_counts[s] += 1
        # 不再用“第N式后接任意四字”正则：实测会把“第一招，多大……”整句误收为招式名
    # 去掉“前缀粘连版”长噪声；按词频决定谁是真名：
    # “以杀神七式”(8) vs “杀神七式”(344) → 留短名；若长名频次>=短名（“真魔大法” vs “魔大法”）→ 留长名。
    for nm in sorted(list(counts.keys()), key=len, reverse=True):
        if nm not in counts:
            continue
        for L in range(2, len(nm)):
            suffix = nm[-L:]
            if suffix in counts and suffix != nm:
                if counts[nm] >= counts[suffix]:
                    counts.pop(suffix, None)
                else:
                    counts.pop(nm, None)
                break
    for nm, cnt in counts.items():
        if cnt >= 2:
            add(nm, "raw_text_pattern", mentions=cnt * 4, hint="raw")
    # 招式枚举名只需入池，实际出现频次交给 _scan_occurrences 统计
    for nm, cnt in enum_counts.items():
        if cnt >= 1:
            add(nm, "raw_move_enum", mentions=cnt * 2, hint="move_enum")
    return {"pool": pool, "sys_names": sys_names, "arts_names": arts_names, "identity_names": identity_names}


def _pick_domain(name: str, context: str, hints: Sequence[str]) -> str:
    combined = name + " " + context
    if name.endswith("阵") or "阵法" in combined:
        return "formation"
    # 神器本体名称（鼎/塔/神印）优先，避免被上下文“炼丹/丹药”抢走领域
    if name.endswith("鼎") or "神器" in combined or "器灵" in combined:
        return "artifact_craft"
    if name.endswith(("符", "符箓")) or "符箓" in combined:
        return "talisman"
    if name.endswith(("丹", "药")) or "炼丹" in combined or "丹药" in combined:
        return "alchemy"
    if name.endswith("果") and ("灵果" in combined or "果实" in combined):
        return "alchemy"
    if any(k in name for k in ("兽", "御兽")) and "御兽" in combined:
        return "beast_control"
    if any(k in name for k in ("血脉", "精血", "狂暴", "血脉神通")):
        return "bloodline_power"
    if any(k in name for k in ("大道", "法则", "混元", "时空", "雷霆", "炎火", "之力")) or "道法" in combined:
        return "law_dao"
    if any(k in name for k in ("移形", "换影", "逍遥", "闪", "遁", "身法", "步法")):
        return "movement"
    if any(k in name for k in ("圣体", "神体", "战体", "金身")):
        return "body_tempering"
    if any(k in name for k in ("圣域", "领域")):
        return "body_tempering"
    if name.endswith(("七式", "八式", "九式", "十式", "招式", "剑法", "刀法", "拳法", "掌法")):
        return "martial_move"
    if name.endswith(("诀", "经", "功", "心法")) and not name.endswith("神通"):
        return "internal_art"
    if any(k in name for k in ("大法", "秘术", "禁术", "天杀", "真魔")):
        return "secret_art"
    if any(k in combined for k in ("灵魂", "神识", "神魂")):
        return "soul_art"
    if any(k in combined for k in ("医术", "炼丹", "药方")):
        return "medicine"
    return "other"


def _pick_carrier(name: str, domain: str, context: str, source: str) -> str:
    # 神器本体/器灵优先按名字锚定，避免上下文里出现“血脉”就把鼎/塔误判成血脉能力
    if "artifact" in source or name.endswith(("鼎", "塔", "神印", "印")) or any(k in context for k in ("器灵", "认主", "前主人", "遗物")):
        return "artifact_spirit"
    if any(k in name for k in ("大道", "法则")) or "law" in domain:
        return "law_insight"
    if name.endswith("血脉") or "bloodline" in name or any(k in context for k in ("精血", "血脉觉醒", "血脉之力")):
        return "bloodline"
    if name.endswith("阵") or name.endswith("符"):
        return "stele_ruin" if "石碑" in context or "遗迹" in context else "classic_text"
    if name.endswith(("果", "丹")):
        return "pill_external"
    if any(k in context for k in ("石碑", "遗迹", "秘境", "洞府", "刻着")) and not any(k in context for k in ("施展", "使用", "催动")):
        return "stele_ruin"
    if any(k in name for k in ("诀", "经", "谱", "篇", "图", "秘籍")) or "manual" in source:
        return "classic_text"
    if "martial" in source or "arts" in source:
        return "oral_transmission"
    return "unknown"


def _pick_structure(name: str, context: str, carrier: str) -> str:
    if any(k in name for k in ("七式", "八式", "九式", "十式", "招式")) or "move_set" in context:
        return "move_set"
    if any(k in name for k in ("大道", "法则")) or "law" in name:
        return "law_system"
    if any(k in name for k in ("混元", "融合")) or ("融合" in context and "能量" in context):
        return "fusion"
    if carrier in ("artifact_spirit", "bloodline") and any(k in name for k in ("传承", "鼎", "塔", "神印")):
        return "inheritance_pack"
    if any(k in name for k in ("诀", "经", "功", "大法")) or "system_grade" in context or "九转" in name or "九层" in name:
        return "system_grade"
    return "single"


def _route(name: str, facets: Dict[str, Any], *, sys_ref: str, arts_ref: str, identity_ref: str, context: str) -> Tuple[str, str, str]:
    """返回 (route, template, reason)。route = capability / arts / identity / systems"""
    dom = facets["domain"]
    carrier = facets["carrier"]
    structure = facets["structure"]
    if identity_ref and not any(k in name for k in ("神通", "之力", "诀", "经", "功", "术", "血脉觉醒")):
        return "identity", "", "种族/体质归 identity，不在能力单元重复建卡"
    if sys_ref and re.search(r"(?:刀|剑|戟|盾|镰|甲|袍|面具|令牌|珠|戒|牌|披风|徽章|弓|枪|棍|斧|锤)$", name):
        return "systems", "", "兵器/装备本体归 systems；能力卡只在具备器灵/传承/主动效果时建"
    if dom in ("formation", "talisman", "alchemy", "beast_control", "poison_gu", "divination") or name.endswith(("阵", "符")):
        return "arts", "", "类目属阵法/符箓/丹道/御兽/毒蛊/卜算，归 arts，不在能力单元重复建卡"
    if name.endswith("血脉") or (carrier == "bloodline" and dom == "bloodline_power" and not any(k in context for k in ("施展", "催动", "运转", "一击", "爆发"))):
        return "identity", "", "种族/血脉体质归 identity；若原文明确写成可运使的神通，则改用 bloodline_power 能力卡"
    if sys_ref and not any(k in name for k in ("传承", "诀", "器灵", "神通", "之力", "大道")) and not any(k in context for k in ("器灵", "传承", "觉醒", "能力")):
        return "systems", "", "神器/装备本体归 systems；能力卡只在具备器灵/传承/主动效果时建，并通过 links.system_ref 引用本体"
    if carrier == "bloodline":
        return "capability", "bloodline_power", "精血/血脉运使的能力，按血脉神通卡保留（不与 identity 的种族体质混同）"
    if carrier == "artifact_spirit" and structure == "inheritance_pack":
        return "capability", "artifact_inheritance", "神器器灵/传承解锁进入能力单元，引用本体 systems_ref"
    if dom == "law_dao":
        return "capability", "law_dao", "大道/法则/融合能量按道法法则卡处理"
    if structure == "move_set" and dom == "martial_move":
        return "capability", "move_set", "成套招式按招式集卡处理"
    if carrier in ("classic_text", "oral_transmission") and dom in ("internal_art", "martial_move", "body_tempering", "movement", "soul_art", "secret_art"):
        return "capability", "classic_manual", "典籍/口传功法按 classic_manual 卡处理"
    return "capability", "technique", "单点能力/秘术/身法，按单一能力技术卡处理"


def _scan_occurrences(pool: Dict[str, Dict[str, Any]], chapters: Sequence[Dict[str, Any]], top_chars: Sequence[str]) -> None:
    if not pool:
        return
    names = sorted(pool.keys(), key=len, reverse=True)
    rx = re.compile("|".join(re.escape(n) for n in names))
    usage_words = ("施展", "使用", "运转", "催动", "祭出", "修炼", "炼化", "觉醒", "参悟", "修成", "练成", "掌握", "使出", "用出", "习得", "获得")
    cost_words = ("代价", "消耗", "只能", "维持", "虚弱", "反噬", "时限", "需要", "耗费", "透支", "损伤", "半个时辰", "一炷香", "无法长时间")
    for c in pool.values():
        c.update({"occurrences": 0, "first": None, "last": None, "snippets": [], "chapter_set": set(),
                  "usage_count": 0, "cost_snippets": [], "char_refs": [], "raw_snippets": []})
    pool_keys = set(pool.keys())

    def hit(c: Dict[str, Any], ch: Dict[str, Any], text: str, no: int, title: str, pos: int, sent: str) -> None:
        c["occurrences"] += 1
        c["chapter_set"].add(no)
        c["first"] = min(c["first"], no) if c["first"] is not None else no
        c["last"] = max(c["last"], no) if c["last"] is not None else no
        near_before = text[max(0, pos - 24):pos]
        near_after = text[pos:min(len(text), pos + 24)]
        if any(w in near_before[-12:] or w in near_after[:10] for w in usage_words):
            c["usage_count"] += 1
        if any(w in sent for w in cost_words):
            if len(c["cost_snippets"]) < 5:
                c["cost_snippets"].append({"chapter_no": no, "quote": du.cap_quote(sent, 30), "snippet": du.cap_quote(sent, 120)})
        if len(c["snippets"]) < 12:
            c["snippets"].append({"chapter_no": no, "title": title, "snippet": du.cap_quote(sent, 120),
                                  "quote": du.cap_quote(sent, 30), "chapter_pos": pos})
        for pc in top_chars:
            if pc in sent and pc not in c["char_refs"]:
                c["char_refs"].append(pc)

    for ch in chapters:
        text = ch.get("text") or ""
        no = int(ch.get("chapter_no") or 0)
        title = str(ch.get("title") or "")
        for m in rx.finditer(text):
            matched = m.group(0)
            hit_names = [matched]
            # 长名吞短名补偿：把长匹配里包含的池内短专名也计入（如“以杀神七式”里补记“杀神七式”）
            if len(matched) >= 3:
                for L in range(2, len(matched)):
                    for i in range(0, len(matched) - L + 1):
                        sub = matched[i:i + L]
                        if sub != matched and sub in pool_keys:
                            hit_names.append(sub)
            sent, s0, s1 = du.sentence_around(text, m.start(), m.end())
            for nm in dict.fromkeys(hit_names):
                c = pool.get(nm)
                if not c:
                    continue
                off = matched.find(nm)
                hit(c, ch, text, no, title, m.start() + max(0, off), sent)


def classify_unit(c: Dict[str, Any], ctx: Dict[str, Any]) -> Dict[str, Any]:
    name = c["name"]
    snips = c.get("snippets") or []
    context = " ".join((s.get("snippet") or "") for s in snips[:8]) + " " + " ".join(
        (s.get("snippet") or "") for s in c.get("cost_snippets") or [])
    source = " ".join(c.get("sources") or [])
    domain = _pick_domain(name, context, c.get("hints") or [])
    carrier = _pick_carrier(name, domain, context, source)
    structure = _pick_structure(name, context, carrier)
    # 获取方式
    acquisition = "unknown"
    for key, kws in (("bloodline_awakening", ("觉醒", "精血", "血脉")),
                     ("inheritance", ("传承", "继承", "遗物", "前主人", "器灵")),
                     ("master_transmission", ("师父", "传授", "灌顶", "口传")),
                     ("trial_task", ("试炼", "任务", "考核")),
                     ("trade_or_loot", ("拍卖", "买", "抢", "夺", "战利品")),
                     ("self_created", ("自创", "悟出", "推演")),
                     ("fortune", ("遗迹", "秘境", "洞府", "石碑", "奇遇")),
                     ("fusion", ("融合", "吞噬", "炼化")),
                     ("system_reward", ("系统", "奖励", "签到"))):
        if any(k in context for k in kws):
            acquisition = key
            break
    # 成长结构
    growth = "fixed"
    if structure == "system_grade" or any(k in context for k in ("第", "层", "重", "转", "阶段")):
        growth = "staged"
    if any(k in context for k in ("进化", "吞噬", "升级")):
        growth = "evolving"
    if structure == "fusion" or any(k in context for k in ("融合", "混元")):
        growth = "fusion_growth"
    # 代价
    cost_ev = c.get("cost_snippets") or []
    cost = "unknown"
    if cost_ev:
        blob = " ".join(x.get("snippet") or "" for x in cost_ev)
        if any(k in blob for k in ("虚弱", "只能", "维持", "时限", "一炷香", "半个时辰", "无法长时间")):
            cost = "duration_weakness"
        elif any(k in blob for k in ("寿命", "寿元")):
            cost = "lifespan"
        elif any(k in blob for k in ("反噬", "损伤", "受伤", "崩")):
            cost = "body_damage"
        elif any(k in blob for k in ("心魔", "神魂")):
            cost = "soul_heart_demon"
        else:
            cost = "resource_cost"
    # 角色定位
    role = "unknown"
    if any(k in name for k in ("狂暴", "天杀", "七式", "大法")) or any(k in context for k in ("爆发", "一击", "杀")):
        role = "burst"
    elif domain == "movement":
        role = "mobility"
    elif any(k in name for k in ("圣体", "金身", "圣域")) or "防御" in context:
        role = "defense"
    elif domain in ("formation", "alchemy", "medicine"):
        role = "control" if domain == "formation" else "support_heal"
    elif domain in ("internal_art", "body_tempering"):
        role = "sustain"
    # 叙事功能
    if c["occurrences"] >= 100 or any(k in context for k in ("底牌", "依仗", "最强", "本命", "金手指")):
        narrative = "golden_finger"
    elif cost_ev or any(k in context for k in ("禁术", "上古", "失传")):
        narrative = "conflict_source"
    elif domain in ("formation", "alchemy", "artifact_craft"):
        narrative = "worldbuilding"
    else:
        narrative = "arc_goal"
    # 获取门槛
    access = "unknown"
    if carrier == "bloodline":
        access = "bloodline_only"
    elif any(k in context for k in ("禁术", "禁地", "禁止")):
        access = "forbidden"
    elif any(k in context for k in ("失传", "上古", "无人")):
        access = "lost"
    elif any(k in context for k in ("残卷", "残篇", "缺页", "不全")):
        access = "incomplete"
    elif "sect" in source or any(k in context for k in ("宗门", "内门", "真传")):
        access = "sect_inner"
    elif c["occurrences"] >= 20 or "martial" in source:
        access = "public"
    # 证据类型
    evidence_kind = "explicit_name" if c["occurrences"] >= 2 else "effect_only"
    genre = "xianxia" if any(k in context + name for k in ("神通", "精血", "大道", "秘境", "法宝", "仙", "修士", "灵气")) else "other"
    effects = _match_effects(name, c.get("snippets") or [], cost_ev)
    effect_ids = [x["subcategory"] for x in effects]
    facets = {
        "carrier": carrier, "domain": domain, "structure": structure, "acquisition": acquisition,
        "growth": growth, "cost": cost, "role": role, "narrative": narrative, "access": access,
        "validity": {"first": c.get("first") or 1, "last": c.get("last") or c.get("first") or 1},
        "evidence": evidence_kind, "genre": genre, "effects": effect_ids,
    }
    # 置信度组成
    naming = 0.9 if (set(c["sources"]) & {"raw_text_pattern", "martial", "martial_manuals", "old_manual"}) else 0.7
    carrier_score = 0.9 if carrier in ("bloodline", "artifact_spirit", "law_insight", "classic_text", "stele_ruin", "pill_external") else (0.65 if carrier == "oral_transmission" else 0.35)
    structure_score = 0.9 if structure != "single" else (0.75 if len(name) >= 3 else 0.55)
    usage_score = min(1.0, 0.35 + 0.25 * c.get("usage_count", 0))
    cost_score = 0.85 if cost_ev else 0.2
    effects_score = min(1.0, 0.30 + 0.12 * len(effect_ids)) if effect_ids else 0.25
    weights = TAX.get("confidence_weights") or DEFAULT_TAX["confidence_weights"]
    score = (weights["naming"] * naming + weights["carrier"] * carrier_score + weights["structure"] * structure_score +
             weights["usage"] * usage_score + weights["cost_limit"] * cost_score +
             float(weights.get("effects_taxonomy", 0.0)) * effects_score)
    th = TAX.get("thresholds") or DEFAULT_TAX["thresholds"]
    route, template, reason = _route(name, facets, sys_ref=c.get("sys_ref", ""), arts_ref=c.get("arts_ref", ""),
                                     identity_ref=c.get("identity_ref", ""), context=context)
    payload = _payload_for(template, name, context, c, domain)
    gaps = []
    if not cost_ev:
        gaps.append("代价/限制未检出，需回原文确认或写“原文未提及”")
    if not effects:
        gaps.append("未命中通用效果词表，需回原文确认实际效果（不直接判噪声）")
    if not c.get("usage_count"):
        gaps.append("未见明确施展/运转动词，可能只是被提及")
    for field in ("source", "effect", "acquisition"):
        if payload.get(field) in (None, "", [], "原文未提及"):
            gaps.append(f"payload.{field} 待补")
    pack = ep.build_pack(list(c.get("snippets") or []) + list(cost_ev), max_items=8, max_chars=1400, subject=name)
    pack.pop("forbidden_inferences", None)  # 每卡不重复存护栏；报告/卡片 md 渲染时统一附上
    return {
        "id": "", "title": name, "aliases": c.get("aliases") or [], "type": template or "routed_out",
        "primary_class": template or "routed_out", "secondary_classes": [],
        "facets": facets, "confidence_score": round(score, 3),
        "confidence": "high" if score >= th["high"] else "mid" if score >= th["mid"] else "low",
        "signal_components": {"naming": round(naming, 3), "carrier": round(carrier_score, 3),
                              "structure": round(structure_score, 3), "usage": round(usage_score, 3),
                              "cost_limit": round(cost_score, 3), "effects_taxonomy": round(effects_score, 3)},
        "canon_status": "原文线索",
        "evidence": [{"chapter": s.get("chapter_no"), "quote": s.get("quote") or du.cap_quote(s.get("snippet") or "", 30),
                      "field": "naming"} for s in (c.get("snippets") or [])[:5]],
        "effects_evidence": effects,
        "effects_taxonomy_version": EFFECTS_TAX.get("version") or "0",
        "cost_evidence": cost_ev[:3],
        "usage_snippets": [s for s in (c.get("snippets") or [])[:8]],
        "evidence_pack": pack,
        "characters": c.get("char_refs") or [],
        "payload": payload, "route": route, "routed_to": route if route != "capability" else "",
        "route_reason": reason, "links": {"system_ref": c.get("sys_ref", ""), "arts_ref": c.get("arts_ref", ""),
                                          "identity_ref": c.get("identity_ref", ""), "martial_ref": ""},
        "gaps": gaps, "occurrences": c.get("occurrences", 0), "first_chapter": c.get("first"),
        "last_chapter": c.get("last"), "sources": c.get("sources") or [],
    }


def _payload_for(template: str, name: str, context: str, c: Dict[str, Any], domain: str) -> Dict[str, Any]:
    cost_txt = (c.get("cost_snippets") or [{}])[0].get("snippet") or "原文未提及"
    effect_txt = (c.get("snippets") or [{}])[0].get("snippet") or "原文未提及"
    common = {"effect": effect_txt, "cost": cost_txt, "source": "原文未提及", "limit": "原文未提及"}
    if template == "bloodline_power":
        return {**common, "source": {"kind": "血脉" if "血脉" in name else ("妖兽精血" if "精血" in context else "原文未提及"),
                                     "target": "原文未提及", "drops_required": "原文未提及"},
                "awakening": "原文未提及", "duration": "原文未提及", "cooldown_or_weakness": cost_txt,
                "evolution": "原文未提及", "cap": "原文未提及", "exclusive_to": "、".join(c.get("char_refs") or []) or "原文未提及"}
    if template == "artifact_inheritance":
        return {**common, "artifact": name, "artifact_ref": c.get("sys_ref", ""),
                "spirit": {"exists": "是" if "器灵" in context else "原文未提及", "identity": "原文未提及", "awake_chapter": "原文未提及"},
                "unlock_stages": [], "limits": [cost_txt] if cost_txt != "原文未提及" else [],
                "lineage": [], "knowledge_state": {"truth": "原文未提及", "public_belief": "原文未提及",
                                                   "protagonist_belief": "原文未提及", "enemy_belief": "原文未提及"}}
    if template == "law_dao":
        return {**common, "law": name, "kind": "大道" if "大道" in name else ("法则" if "法则" in name else "融合能量/法则"),
                "sources": [], "comprehend_condition": "原文未提及", "domain_effect": effect_txt,
                "fusion": {"parents": [], "result": name if "混元" in name or "融合" in name else ""},
                "counter": "原文未提及"}
    if template == "move_set":
        return {**common, "parent": name, "moves": [], "completeness": "原文未提及", "learning_order": "原文未提及"}
    if template == "classic_manual":
        return {**common, "meta": {"completeness": "原文未提及", "media": "典籍/玉简/口传", "rarity": "原文未提及", "canon_status": "原文线索"},
                "realms": [], "moves": [], "risks": [], "relations": [], "access": {}, "lineage": [],
                "knowledge_state": {}, "versions": [], "hooks": []}
    return {**common, "trigger": "原文未提及", "counter": "原文未提及", "upgrade": "原文未提及"}


def scan_units(rows: Sequence[Dict[str, Any]], chapters: Sequence[Dict[str, Any]], deep: Path,
               manual_names: Sequence[str] = (), max_candidates: int = 45, genre: str = "") -> Dict[str, Any]:
    ctx = _load_context(deep)
    # v3.15.1：自识别 + 进化——读取单书画像/单书词表/人工反馈（不写死单书）
    prof = cfg.load_book_profile(deep)
    lex = cfg.load_book_lexicon(deep)
    fb_rows = [r for r in cfg.load_feedback(deep)
               if str(r.get("module") or "") in ("capability_units", "capability", "manual", "manual_capability")]
    if not genre:
        g = prof.get("genre") if isinstance(prof.get("genre"), dict) else {}
        gid, gname = str(g.get("id") or ""), str(g.get("name") or "")
        if gid in ("xianxia", "xuanhuan") or any(k in gname for k in ("玄幻", "修真", "仙侠")):
            genre = "xianxia"
    lex_black = {str(x).strip() for x in (lex.get("blacklist") or []) if str(x).strip()}
    lex_white = {str(x).strip() for x in (lex.get("whitelist") or []) if str(x).strip()}
    fb_reject = {str(r.get("target") or "").strip() for r in fb_rows if r.get("kind") in ("reject", "merge") and str(r.get("target") or "").strip()}
    fb_accept = {str(r.get("target") or "").strip() for r in fb_rows if r.get("kind") == "accept" and str(r.get("target") or "").strip()}
    fb_rename = {str(r.get("target") or "").strip(): str(r.get("value") or "").strip()
                 for r in fb_rows if r.get("kind") == "rename" and str(r.get("target") or "").strip() and str(r.get("value") or "").strip()}
    feedback_stats = {"rejected": 0, "boosted": 0, "renamed": 0, "whitelist_added": 0}
    group = _collect_pool(deep, chapters, ctx)
    pool = group["pool"]
    for name in list(manual_names) + sorted(lex_white):
        s = _clean_cap(name)
        if s and s not in pool:
            pool[s] = {"name": s, "sources": ["book_lexicon"] if name in lex_white and name not in manual_names else ["manual"],
                       "aliases": [], "mentions": 1000, "hints": ["book_lexicon" if name in lex_white else "manual"],
                       "sys_ref": "", "arts_ref": "", "identity_ref": ""}
            if name in lex_white and name not in manual_names:
                feedback_stats["whitelist_added"] += 1
    _scan_occurrences(pool, chapters, ctx["top_chars"])
    units: List[Dict[str, Any]] = []
    routed_out: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []
    blocked_terms = lex_black | fb_reject
    for c in pool.values():
        nm = str(c.get("name") or "")
        if any(t and t in nm for t in blocked_terms):
            rejected.append({"name": nm, "sources": c["sources"], "reason": "单书词表/人工反馈黑名单", "noise_kind": "feedback_reject"})
            feedback_stats["rejected"] += 1
            continue
        if c.get("occurrences", 0) < 2 and "manual" not in c["sources"] and "book_lexicon" not in c["sources"]:
            rejected.append({"name": nm, "sources": c["sources"], "reason": "原文出现不足 2 次，证据不足", "noise_kind": "insufficient_evidence"})
            continue
        if not _valid_cap_name(nm):
            rejected.append({"name": nm, "sources": c["sources"], "reason": "泛称/类目词或无效名称", "noise_kind": "generic"})
            continue
        u = classify_unit(c, ctx)
        if genre:
            u["facets"]["genre"] = genre
        # 反馈加权：accept / whitelist 提高排序优先级
        boost = 0.0
        if any(t and t in str(u.get("title") or "") for t in fb_accept):
            boost += 2.0
        if any(t and t in str(u.get("title") or "") for t in lex_white):
            boost += 1.5
        if boost:
            u["feedback_boost"] = boost
            feedback_stats["boosted"] += 1
        # 反馈改名：只改展示 title；证据与原文不变
        old_title = str(u.get("title") or "")
        if old_title in fb_rename:
            u["original_title"] = old_title
            u["title"] = fb_rename[old_title]
            feedback_stats["renamed"] += 1
        if u["route"] != "capability":
            routed_out.append(u)
            continue
        units.append(u)
    # 旧 manual 噪声：明确列在拒绝记录里（若候选池出现）
    # 按“强命名信号 → 原文频次 → 置信度”排序：先让有明确功法/能力后缀的真名进入前 N，
    # 避免长文本里“两个/几种/普通词组”靠高频占满列表。
    STRONG_TAIL = ("神通秘籍", "血脉神通", "神通", "秘籍", "功法", "大法", "秘术", "禁术", "真经", "宝术", "仙术", "妖术",
                   "魔功", "心法", "身法", "步法", "剑法", "刀法", "拳法", "掌法", "战技", "武技", "招式",
                   "七式", "八式", "九式", "十式", "诀", "经", "功", "术", "大道", "法则", "之力", "神印",
                   "传承", "圣体", "圣域", "神体", "战体", "鼎", "塔")

    def _lex_tier(u: Dict[str, Any]) -> int:
        nm = u.get("title") or ""
        srcs = set(u.get("sources") or [])
        if (len(nm) >= 3 and nm.endswith(STRONG_TAIL)) or srcs & {"raw_move_enum", "martial", "manual", "martial_manuals", "old_manual"}:
            return 3
        return 2 if len(nm) >= 3 else 1

    # 排序：sqrt(频次) + 强命名词加成；兼顾真名后缀与原文出现次数，避免长文本高频普通词占榜
    def _rank_score(u: Dict[str, Any]) -> float:
        tier = _lex_tier(u)
        base = math.sqrt(max(0, int(u.get("occurrences") or 0)))
        bonus = 5.5 if tier == 3 else (1.0 if tier == 2 else 0.0)
        return -(base + bonus + 2.0 * float(u.get("confidence_score") or 0) + 1.8 * float(u.get("feedback_boost") or 0))

    units.sort(key=lambda x: (_rank_score(x), x["title"]))
    selected = units[:max(1, max_candidates)]
    # 低频强命名兜底：截断线外若还有明确功法/传承/大法后缀且出现>=4的候选，替换尾部低质弱候选
    selected_titles = {u["title"] for u in selected}
    reserve = [u for u in units if u["title"] not in selected_titles and u.get("occurrences", 0) >= 4
               and len(u["title"]) <= 5 and not any(ch in u["title"] for ch in "的了着和像座现")
               and re.search(r"(?:大法|神通|功法|秘术|禁术|真经|宝术|仙术|心法|身法|步法|剑法|刀法|拳法|掌法|诀|经|大道|法则|传承|圣体|神体|战体|鼎|塔|神印|果)$", u["title"])]
    if reserve and len(selected) >= 100:
        take = min(len(reserve), max(1, int(len(selected) * 0.08)))
        # 只替换尾部“弱命名且低频”的候选，保护中高频真名
        keep = selected[:-take]
        selected = keep + reserve[:take]
    selected.sort(key=lambda x: (_rank_score(x), x["title"]))
    for i, u in enumerate(selected, 1):
        u["id"] = f"cu{i:03d}"
    routed_out.sort(key=lambda x: (-x["confidence_score"], x["title"]))
    book_map = {"chapters": rows}
    return {
        "schema_version": "3.0", "generated_at": sf.now_bj(), "tool": "capability_discovery", "version": VERSION,
        "chapters": len(chapters), "segments": du.book_segments(book_map),
        "note": "能力单元自动分类结果只是原文线索；carrier/domain/structure/effects 由词面与局部上下文规则推断，必须读 snippets/evidence_pack 并回原文确认。",
        "effects_taxonomy_version": EFFECTS_TAX.get("version") or "0",
        "genre_from_book_profile": bool((prof.get("genre") or {}).get("id") or (prof.get("genre") or {}).get("name")),
        "feedback_applied": feedback_stats,
        "forbidden_inferences": list(ep.FORBIDDEN_INFERENCES),
        "candidates_total": len(units) + len(routed_out),
        "units": selected,
        "routed_out": routed_out[:240],
        "rejected": rejected[:120],
        "summary": {
            "units": len(selected), "routed_out": len(routed_out), "rejected": len(rejected),
            "high": len([u for u in units if u["confidence"] == "high"]),
            "mid": len([u for u in units if u["confidence"] == "mid"]),
            "low": len([u for u in units if u["confidence"] == "low"]),
            "by_type": dict(Counter(u["type"] for u in selected)),
            "routed_to": dict(Counter(u["routed_to"] for u in routed_out)),
        },
    }


def render_md(data: Dict[str, Any]) -> str:
    s = data.get("summary") or {}
    L = ["# 能力单元框架 v2（自动候选 · 原文线索）", "",
         f"- 生成时间：{data.get('generated_at')}；扫描章节：{data.get('chapters')}",
         f"- 主候选能力单元 {s.get('units', 0)} 个（high {s.get('high', 0)} / mid {s.get('mid', 0)} / low {s.get('low', 0)}）；路由出 {s.get('routed_out', 0)} 个；拒绝 {s.get('rejected', 0)} 个",
         "- 说明：秘籍只是 `carrier=classic_text` 的子类；血脉神通/神器器灵/道法法则/招式集/单一秘术分别路由；阵法/符箓/丹道→arts，种族体质→identity，神器本体→systems。",
         "- 警告：自动分类不是定论；每个结论必须回原文读证据，缺字段写“原文未提及”。", "",
         "## 能力单元候选", "",
         "| # | ID | 能力名 | 模板 | 域 | 结构 | 置信 | 分数 | 提及 | 首现–末现 | 角色引用 |",
         "|---:|---|---|---|---|---|---|---:|---:|---|---|---|"]
    for u in data.get("units") or []:
        f = u.get("facets") or {}
        L.append(f"| {u['id'][2:].lstrip('0') if u['id'].startswith('cu') else u['id']} | {u['id']} | {u['title']} | {u.get('type')} | {f.get('domain')} | {f.get('structure')} | {u.get('confidence')} {u.get('confidence_score')} | {u.get('confidence_score')} | {u.get('occurrences')} | {u.get('first_chapter')}–{u.get('last_chapter')} | {'、'.join(u.get('characters') or []) or '—'} |")
    L += ["", "## 候选详情（证据 / 缺口）", ""]
    for u in data.get("units") or []:
        f = u.get("facets") or {}
        L.append(f"### {u['id']} · {u['title']}（{u.get('type')} / {u.get('confidence')}）")
        L.append("")
        L.append(f"- 路由理由：{u.get('route_reason')}")
        L.append(f"- facets：{json.dumps(f, ensure_ascii=False)}")
        L.append(f"- 置信组成：{json.dumps(u.get('signal_components') or {}, ensure_ascii=False)}")
        effs = u.get("effects_evidence") or []
        if effs:
            L.append("- 效果词表命中：" + "；".join(f"{e.get('label')}（{'/'.join(e.get('matched_terms') or [])}）" for e in effs[:4]))
        for ev in (u.get("evidence") or [])[:3]:
            L.append(f"- 第{ev.get('chapter')}章：{ev.get('quote')}")
        if u.get("cost_evidence"):
            L.append(f"- 代价线索：{u['cost_evidence'][0].get('quote')}")
        L.append(f"- 缺口：{'；'.join(u.get('gaps') or []) or '无'}")
        L.append("")
    if data.get("routed_out"):
        L += ["## 路由到其它模块（不在能力单元重复建卡）", "", "| 名称 | 路由 | 原因 | 置信 |", "|---|---|---|---|"]
        for u in data["routed_out"]:
            L.append(f"| {u['title']} | {u.get('routed_to')} | {u.get('route_reason')} | {u.get('confidence')} |")
        L.append("")
    if data.get("rejected"):
        L += ["## 拒绝/泛称噪声", "", "| 名称 | 来源 | 原因 |", "|---|---|---|"]
        for c in data["rejected"][:50]:
            L.append(f"| {c['name']} | {'、'.join(c.get('sources') or [])} | {c.get('reason', '')} |")
        L.append("")
    L += ["## 下一步", "",
          "```powershell",
          'python -X utf8 "<skill_dir>\\scripts\\deep_dive.py" manual scan "<源文件>" --book-map "<book-map.json>" --out "<deep-dive>"',
          "python -X utf8 \"<skill_dir>\\scripts\\deep_dive.py\" manual build --from-scan \"<deep-dive>\\martial-manual\\manual-units.json\" --out \"<deep-dive>\"",
          "```", ""]
    return "\n".join(L)


def render_html(data: Dict[str, Any]) -> str:
    esc = html.escape
    rows = []
    for u in data.get("units") or []:
        f = u.get("facets") or {}
        ev = (u.get("evidence") or [{}])[0]
        rows.append(
            f"<tr><td><b>{esc(u['id'])}</b></td><td><b>{esc(u['title'])}</b><br><span class='muted'>路由：{esc(u.get('route_reason', ''))}</span></td>"
            f"<td>{esc(u.get('type', ''))}<br><span class='muted'>{esc(f.get('domain', ''))} / {esc(f.get('structure', ''))}</span></td>"
            f"<td><span class='pill {esc(u.get('confidence', ''))}'>{esc(u.get('confidence', ''))} {esc(str(u.get('confidence_score', '')))}</span></td>"
            f"<td>第{esc(str(ev.get('chapter', '—')))}章<br><span class='muted'>{esc(ev.get('quote', ''))}</span></td>"
            f"<td>{esc('；'.join(u.get('gaps') or [])) or '—'}</td></tr>"
        )
    routed_rows = "".join(
        f"<tr><td>{esc(u['title'])}</td><td>{esc(u.get('routed_to', ''))}</td><td>{esc(u.get('route_reason', ''))}</td><td>{esc(u.get('confidence', ''))}</td></tr>"
        for u in (data.get("routed_out") or [])[:40]
    ) or '<tr><td colspan="4" class="muted">暂无路由出条目</td></tr>'
    s = data.get("summary") or {}
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>能力单元框架 v2</title>
<style>
:root{{--bg:#f6f0e6;--card:#fffdf8;--line:#e2d4bd;--fg:#2d2418;--muted:#7a6a55;--accent:#8a4b1f;--ok:#2f7d5b;--mid:#b06a11;--low:#8a8175}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--fg);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;line-height:1.65}}
.wrap{{max-width:1200px;margin:0 auto;padding:26px 16px 48px}}
h1{{font-size:clamp(22px,3vw,30px);margin:0 0 6px}}h2{{font-size:17px;margin:18px 0 10px}}
.sub{{color:var(--muted);font-size:13px;margin-bottom:12px}}
.panel{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px;margin:12px 0}}
.note{{background:#fff6e5;border-left:4px solid var(--mid);padding:10px 12px;border-radius:8px;font-size:13px;color:#5d4527;margin:10px 0}}
table{{width:100%;border-collapse:collapse;font-size:13px}}th,td{{padding:8px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}}th{{color:var(--muted);white-space:nowrap}}
.muted{{color:var(--muted);font-size:12px}}.pill{{display:inline-block;padding:2px 8px;border-radius:999px;font-size:12px;font-weight:700}}
.pill.high{{background:#dff3e8;color:var(--ok)}}.pill.mid{{background:#fff0d4;color:var(--mid)}}.pill.low{{background:#ece8e1;color:var(--low)}}
.scroll{{overflow-x:auto}}a{{color:var(--accent)}}@media(max-width:760px){{th,td{{padding:6px;font-size:12px}}}}
</style></head><body><div class="wrap">
<h1>🧬 能力单元框架 v2</h1>
<div class="sub"><a href="../index.html">🏠 项目总览</a> · <a href="../martial/martial-map.html">🥋 武学体系</a> · <a href="../arts/arts-map.html">🧪 百艺体系</a> · <a href="../identity/identity-map.html">🧬 种族身份</a></div>
<div class="sub">生成时间：{esc(str(data.get('generated_at', '')))} · 候选 {s.get('units', 0)} · 路由出 {s.get('routed_out', 0)} · 拒绝 {s.get('rejected', 0)}</div>
<div class="note">秘籍只是 <b>carrier=典籍</b> 的子类。血脉神通、神器器灵、道法法则、招式集、单一秘术分别路由；阵法/符箓/丹道→arts，种族体质→identity，神器本体→systems。自动分类是原文线索，必须回原文确认；缺字段写“原文未提及”。效果词表版本 {esc(str(data.get('effects_taxonomy_version', '')))}：命中加分、缺失只降置信度，不直接判噪声。</div>
<div class="sub"><a href="evidence-pack.md">📎 证据包（Top15 半自动卡）</a> · <a href="manual-gaps.md">缺口清单</a></div>
<div class="panel"><h2>能力单元候选</h2><div class="scroll"><table>
<thead><tr><th>ID</th><th>能力 / 路由</th><th>模板 / 域</th><th>置信</th><th>首条证据</th><th>缺口</th></tr></thead>
<tbody>{''.join(rows) or '<tr><td colspan="6" class="muted">暂无候选</td></tr>'}</tbody></table></div></div>
<div class="panel"><h2>路由到其它模块</h2><div class="scroll"><table>
<thead><tr><th>名称</th><th>路由</th><th>原因</th><th>置信</th></tr></thead><tbody>{routed_rows}</tbody></table></div></div>
<div class="panel"><h2>边界</h2><ul>
<li>无专名修饰的“神通/功法/秘籍/大法/秘术/禁术/血脉/法则/大道/武学/招式”不进候选。</li>
<li>能力卡不是战力排行榜：强度必须靠代价、限制、冷却、克制与阶段版本约束。</li>
<li>`quote` ≤30 字；必须是原文子串；缺失字段写“原文未提及”，不补造。</li>
</ul></div>
<div class="sub">novel-style-forge · capability_discovery v{VERSION} · 数据在 martial-manual/manual-units.json</div>
</div></body></html>"""


def run_scan(args: argparse.Namespace) -> int:
    bm = du.load_json(Path(args.book_map).expanduser().resolve())
    _files, chapters = bs.load_book([args.source])
    out = Path(args.out).expanduser().resolve()
    deep = out.parent if out.name == "martial-manual" else out
    mdir = out if out.name == "martial-manual" else deep / "martial-manual"
    mdir.mkdir(parents=True, exist_ok=True)
    names = [x.strip() for x in re.split(r"[,，、;；\s]+", args.names or "") if x.strip()]
    data = scan_units(bm.get("chapters") or [], chapters, deep, manual_names=names,
                      max_candidates=getattr(args, "max_candidates", 45), genre=getattr(args, "genre", ""))
    du.write_json(mdir / "manual-units.json", data)
    (mdir / "manual-capability-map.md").write_text(render_md(data), encoding="utf-8")
    (mdir / "manual-capability-map.html").write_text(render_html(data), encoding="utf-8")
    # CSV
    with (mdir / "manual-candidates.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "title", "type", "route", "domain", "structure", "confidence", "score", "occurrences", "first", "last", "quote", "gap"])
        for u in data["units"]:
            ev = (u.get("evidence") or [{}])[0]
            w.writerow([u["id"], u["title"], u["type"], u.get("route"), (u.get("facets") or {}).get("domain"),
                        (u.get("facets") or {}).get("structure"), u["confidence"], u["confidence_score"],
                        u.get("occurrences"), u.get("first_chapter"), u.get("last_chapter"), ev.get("quote", ""),
                        "；".join(u.get("gaps") or [])])
    du.write_json(mdir / "manual-routed-out.json", {"schema_version": "3.0", "generated_at": data["generated_at"],
                                                   "routed_out": data.get("routed_out") or []})
    # P1: Top-15 半自动卡和缺口清单
    cards_dir = mdir / "cards"
    cards_dir.mkdir(parents=True, exist_ok=True)
    # 清掉上一轮自动生成的旧卡，避免 Top15 变更后 cards/ 里残留过期 cu 文件
    for old in list(cards_dir.glob("cu*.json")) + list(cards_dir.glob("cu*-evidence.md")):
        try:
            old.unlink()
        except OSError:
            pass
    pack_lines = ["# 能力单元证据包（Top 15 半自动卡）", "",
                  f"- 生成时间：{data.get('generated_at')}；效果词表版本：{data.get('effects_taxonomy_version')}",
                  "- 说明：每条优先保留直接动作/决定 > 对白 > 内心独白 > 旁白 > 共现；只裁剪证据，不定论。", ""]
    for u in data["units"][:15]:
        du.write_json(cards_dir / f"{u['id']}-{_safe_name(u['title'])}.json", u)
        p = u.get("evidence_pack") or ep.build_pack(u.get("usage_snippets") or [], max_items=8, max_chars=1400, subject=u.get("title", ""))
        (cards_dir / f"{u['id']}-{_safe_name(u['title'])}-evidence.md").write_text(
            ep.render_markdown(p, heading=f"{u['id']} {u['title']} 证据包"), encoding="utf-8")
        pack_lines += [f"## {u['id']} · {u['title']}（{u.get('type')} / {u.get('confidence')}）", "",
                       ep.render_compact_markdown(p, max_rows=8), ""]
    pack_lines += ["", ep.forbidden_markdown()]
    (mdir / "evidence-pack.md").write_text("\n".join(pack_lines), encoding="utf-8")
    gap_rows = ["# 能力单元缺口清单", "", f"- 生成时间：{data['generated_at']}", ""]
    for u in data["units"]:
        if u.get("gaps"):
            gap_rows.append(f"## {u['id']} {u['title']}")
            for g in u["gaps"]:
                gap_rows.append(f"- {g}")
            gap_rows.append("")
    (mdir / "manual-gaps.md").write_text("\n".join(gap_rows), encoding="utf-8")
    s = data["summary"]
    print(f"[OK] 能力单元扫描 v2 完成：{mdir / 'manual-capability-map.html'} / {mdir / 'manual-units.json'}")
    print(f"能力候选 {s['units']}（high {s['high']} / mid {s['mid']} / low {s['low']}）；路由出 {s['routed_out']}；拒绝 {s['rejected']}；半自动卡 {min(15, len(data['units']))} 张")
    for u in data["units"][:12]:
        print(f"  - {u['id']} {u['title']}（{u['type']}，{u['confidence']}，{u['confidence_score']}；{u['facets']['domain']}）")
    print("注意：自动分类是原文线索，必须回原文确认；缺字段写“原文未提及”。")
    return 0


def _safe_name(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|\r\n\t]+', "_", str(name)).strip(" ._")[:40] or "未命名"


def run_query(args: argparse.Namespace) -> int:
    deep = Path(args.dir).expanduser().resolve()
    mdir = deep / "martial-manual" if deep.name != "martial-manual" else deep
    data = du.load_json(mdir / "manual-units.json")
    units = data.get("units") or []
    char = (getattr(args, "character", "") or "").strip()
    chapter = getattr(args, "chapter", None)
    hits = []
    for u in units:
        chars = u.get("characters") or []
        if char and char not in chars and char not in (u.get("title") or ""):
            continue
        if chapter is not None and u.get("first_chapter") and int(u["first_chapter"]) > int(chapter):
            continue
        hits.append(u)
    if getattr(args, "json", False):
        print(json.dumps({"character": char, "chapter": chapter, "units": hits}, ensure_ascii=False, indent=2))
        return 0
    if not hits:
        print("未找到匹配的能力单元（先跑 manual scan，或换角色/章节）。")
        return 1
    for u in hits:
        print(f"■ {u['id']} {u['title']}（{u.get('type')} / {u.get('confidence')} / 首现第{u.get('first_chapter')}章）")
        print(f"  - 域/结构/代价：{(u.get('facets') or {}).get('domain')} / {(u.get('facets') or {}).get('structure')} / {(u.get('facets') or {}).get('cost')}")
        ev = (u.get("evidence") or [{}])[0]
        print(f"  - 证据：第{ev.get('chapter')}章「{ev.get('quote')}」")
        print(f"  - 缺口：{'；'.join(u.get('gaps') or []) or '无'}")
    return 0


def run_check(args: argparse.Namespace) -> int:
    deep = Path(args.dir).expanduser().resolve()
    mdir = deep / "martial-manual" if deep.name != "martial-manual" else deep
    draft_path = Path(args.draft).expanduser()
    if not draft_path.is_file():
        print(f"错误：找不到试稿：{draft_path}")
        return 2
    draft = draft_path.read_text(encoding="utf-8-sig")
    data = du.load_json(mdir / "manual-units.json")
    units = data.get("units") or []
    chapter = getattr(args, "chapter", None)
    cost_words = ("代价", "消耗", "只能", "维持", "虚弱", "反噬", "时限", "需要", "耗费", "透支", "损伤", "半个时辰", "一炷香")
    checks = []
    for u in units:
        title = str(u.get("title") or "")
        if not title or title not in draft:
            continue
        if chapter is not None and u.get("first_chapter") and int(chapter) < int(u["first_chapter"]):
            checks.append({"module": "manual", "severity": "warn", "unit": title,
                           "message": f"试稿在第{chapter}章使用「{title}」，但候选首现/获得线索在第{u['first_chapter']}章",
                           "advice": "核对是否提前获得、回忆或传承；若确为提前，补来源证据。"})
        cost = str((u.get("facets") or {}).get("cost") or "unknown")
        if cost not in ("unknown", "none_suspicious") and not any(w in draft for w in cost_words):
            checks.append({"module": "manual", "severity": "info", "unit": title,
                           "message": f"试稿使用「{title}」，原文候选记录有代价/限制（{cost}），试稿未见代价词",
                           "advice": "检查是否需要写消耗、时限、虚弱或反噬；若这是爽点豁免，请在设定中明确边界。"})
    if getattr(args, "json", False):
        print(json.dumps({"draft": str(draft_path), "chapter": chapter, "checks": checks}, ensure_ascii=False, indent=2))
    else:
        if not checks:
            print("[OK] manual check：未发现获得章节/代价层面的明显冲突线索。")
        for c in checks:
            print(f"[{c['severity']}] {c['unit']}：{c['message']}\n  建议：{c['advice']}")
    if getattr(args, "strict", False) and any(c["severity"] == "warn" for c in checks):
        return 2
    return 0