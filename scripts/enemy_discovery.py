#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""enemy_discovery.py — 敌方/对抗单元 v2 发现、归类、取证、阶梯与查询（Skill v3.12）

核心变化（相对 v3.10/v3.11 的“敌意标题 + 后缀正则”）：
  1. 多信号候选：实体索引 + plot 角色/势力 + 章节名 + 原文称谓/冲突共现 + 旧标题线索；
  2. 方向判定：区分“对主角敌对 / 对主角支援 / 普通冲突 / 噪声”，盟友单列；
  3. 12 维 facets + 可解释置信度（命名/冲突方向/身份/阶段连续/叙事功能）；
  4. 输出 candidates.json v2、allies.json、rejected.json、ladder-skeleton.md；
  5. prepare v2 按阶段取证、输出决策事件候选与子模板；query/check 供写前写后使用。

边界：所有输出都是“原文线索”，不是反派定论；IQ 只做文本内决策质量审计。
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

import book_scan as bs
import discovery_utils as du
import evidence_pack as ep
import style_forge as sf
import config_loader as cfg

VERSION = "3.1"
ROOT = Path(__file__).resolve().parent.parent
TAX_PATH = ROOT / "assets" / "enemy-taxonomy.json"
TPL_DIR = ROOT / "assets" / "enemy-templates"

DEFAULT_TAX = {
    "stopwords": sorted(du.ENEMY_GENERIC_STOP),
    "faction_suffixes": ["家族", "家", "宗", "门", "派", "会", "谷", "寺", "宫", "教", "帮", "阁", "殿", "盟", "族", "堂", "庄", "府", "军"],
    "conflict_terms": ["杀", "斩", "劈", "打", "追杀", "围攻", "威胁", "背叛", "夺", "逼", "跪", "求饶", "冷笑", "怒", "恨", "滚", "找死", "算计", "利用", "陷害", "灭", "废", "抢", "报仇", "报复", "杀意", "杀机", "动手", "出手", "重创", "击杀", "击败", "打败", "镇压", "通缉", "仇人"],
    "support_terms": ["帮", "救", "护", "并肩", "同盟", "盟友", "联手", "合作", "赠", "送", "支持", "跟随", "臣服", "效忠", "朋友", "好友", "兄弟", "妻子", "道侣", "伙伴", "保护", "护送", "相助", "援手", "投靠", "归顺", "结盟", "一家人", "自己人"],
    "confidence_weights": {"naming": 0.25, "conflict_direction": 0.30, "identity_signal": 0.20, "stage_continuity": 0.15, "narrative_function": 0.10},
    "thresholds": {"high": 0.75, "mid": 0.5},
}

_TAX_ASSET = cfg.load_asset("enemy-taxonomy.json", {}) or {}
NAME_CHAR_BAN = set(_TAX_ASSET.get("name_char_ban") or [])
EXTRA_NON_NAMES = set(_TAX_ASSET.get("extra_non_names") or [])
SINGLE_BAD_PREFIX = set(_TAX_ASSET.get("single_bad_prefix") or [])
PERSON_BAD_PREFIX = tuple(_TAX_ASSET.get("person_bad_prefix") or [])


def _load_tax() -> Dict[str, Any]:
    d = du.load_json(TAX_PATH)
    return d if d else DEFAULT_TAX


TAX = _load_tax()
STOPWORDS = set(TAX.get("stopwords") or []) | du.ENEMY_GENERIC_STOP
CONFLICT_TERMS = sorted(set(TAX.get("conflict_terms") or DEFAULT_TAX["conflict_terms"]), key=len, reverse=True)
SUPPORT_TERMS = sorted(set(TAX.get("support_terms") or DEFAULT_TAX["support_terms"]), key=len, reverse=True)
CONFLICT_RE = re.compile("|".join(re.escape(x) for x in CONFLICT_TERMS))
SUPPORT_RE = re.compile("|".join(re.escape(x) for x in SUPPORT_TERMS))
HOSTILE_TITLE_TERMS = list(_TAX_ASSET.get("hostile_title_terms") or [])
HOSTILE_TITLE_RE = re.compile("|".join(re.escape(x) for x in sorted(HOSTILE_TITLE_TERMS, key=len, reverse=True)))
TITLE_PREFIX_RE = re.compile(r"^第\s*[0-9零〇一二两三四五六七八九十百千万]+\s*[章回节]\s*")
FACTION_SUFFIXES = sorted(set(TAX.get("faction_suffixes") or DEFAULT_TAX["faction_suffixes"]), key=len, reverse=True)
FACTION_RE = re.compile(r"([\u4e00-\u9fa5]{1,4}?(?:" + "|".join(re.escape(x) for x in FACTION_SUFFIXES) + r"))")
RAW_FACTION_SUFFIXES = list(_TAX_ASSET.get("raw_faction_suffixes") or [])
FACTION_ANCHOR_RE = re.compile("|".join(re.escape(x) for x in sorted(RAW_FACTION_SUFFIXES, key=len, reverse=True)))
RAW_FACTION_STOP = set(_TAX_ASSET.get("raw_faction_stop") or [])
FACTION_STRIP = sorted(set(_TAX_ASSET.get("faction_strip") or []), key=len, reverse=True)
_PAT = _TAX_ASSET.get("pattern_strings") or {}
APPOSITIVE_TITLE_RE = re.compile(_PAT.get("appositive_title") or r"(?!)")
KNOW_NAME_RE = re.compile(_PAT.get("know_name") or r"(?!)")
THREAT_NAME_RE = re.compile(_PAT.get("threat_name") or r"(?!)")
WEAPON_ACTION_RE = re.compile(_PAT.get("weapon_action") or r"(?!)")
VERB_NAME_RE = re.compile(_PAT.get("verb_name") or r"(?!)")


def _bad_compound_faction(name: str) -> bool:
    name = str(name or "").strip()
    if not name:
        return True
    for suf in FACTION_SUFFIXES:
        if name.endswith(suf) and len(name) > len(suf):
            prefix = name[:-len(suf)]
            if any(s in prefix for s in FACTION_SUFFIXES):
                return True
            if prefix.endswith(("至高", "普通", "族王")):
                return True
    return False


def _clean_faction(raw: str) -> str:
    raw = str(raw or "").strip()
    if not raw or raw in STOPWORDS:
        return ""
    suffix = ""
    for suf in FACTION_SUFFIXES:
        if raw.endswith(suf):
            suffix = suf
            break
    if not suffix:
        return ""
    prefix = raw[: -len(suffix)]
    if not prefix:
        return ""
    changed = True
    while changed and prefix:
        changed = False
        for p in FACTION_STRIP:
            if prefix.startswith(p) and len(prefix) > len(p):
                prefix = prefix[len(p):]
                changed = True
                break
    if not prefix:
        return ""
    name = prefix + suffix
    # 单字姓 + 家/宗/门等是合法势力名（江家/姜家），但排除“我家/大家/人族”等泛称
    if len(prefix) == 1:
        if prefix in SINGLE_BAD_PREFIX or len(name) < 2:
            return ""
    if du.is_noise_entity(name) or len(prefix) > 5 or len(prefix) < 1:
        return ""
    # 排除“神族魔族”这类两个势力后缀黏在一起的误抽
    if any(suf in prefix for suf in FACTION_SUFFIXES):
        return ""
    if name in EXTRA_NON_NAMES or prefix in EXTRA_NON_NAMES or prefix in FACTION_STRIP:
        return ""
    if prefix in SINGLE_BAD_PREFIX or _bad_compound_faction(name):
        return ""
    return name


ROLE_NOISE_SUFFIXES = tuple(_TAX_ASSET.get("role_noise_suffixes") or [])
NOISE_FRAGMENT_SUFFIXES = tuple(_TAX_ASSET.get("noise_fragment_suffixes") or [])
NOISE_PHRASES = tuple(_TAX_ASSET.get("noise_phrases") or [])
NOISE_ACTION_TAIL_RE = re.compile(r"(?:露出|出现|一闪|而去|而来|出去|进来|回来|过来|过去|起来|下来|上来|"
                                  r"冲去|冲出|飞去|飞出|飞来|飞射|腾空|挥手|摆手|点头|摇头|颔首|拱手|"
                                  r"开口|解释道|传音道|禀告|叮嘱|吩咐|笑道|喝道|沉喝道|冷喝道| nodded|道)$")


def _is_faction_name(name: str) -> bool:
    return any(str(name or "").endswith(suf) for suf in FACTION_SUFFIXES)


def _is_name_like(s: str) -> bool:
    s = str(s or "").strip()
    if not du.is_cjk(s) or du.is_noise_entity(s) or s in EXTRA_NON_NAMES:
        return False
    if len(s) == 2 and s[0] == s[1]:
        return False
    if any(p in s for p in NOISE_PHRASES):
        return False
    if NOISE_ACTION_TAIL_RE.search(s):
        return False
    if s.endswith(ROLE_NOISE_SUFFIXES) or s.endswith(NOISE_FRAGMENT_SUFFIXES):
        return False
    if re.search(r"(?:击杀|追杀|轰杀|厮杀|斩杀|灭杀|格杀|打杀|围杀|屠杀)$", s):
        return False
    if s.endswith(("长河", "领域", "大道", "法则", "之力", "神通", "秘境", "神域", "圣域", "传承", "血脉", "神器", "空间",
                   "宝体", "战体", "圣体", "神体", "道体", "灵体", "功法", "秘籍", "大法", "秘术", "禁术",
                   "真经", "宝术", "仙术", "妖术", "魔功", "心法", "身法", "步法", "剑法", "刀法", "拳法", "掌法", "战技", "武技", "招式",
                   # 地点/阵法类不是“敌对人物/势力”候选（谷保留：逍遥谷等宗门）
                   "阵", "渊", "岛", "城", "山", "海", "河", "江", "湖", "峰", "至高神")):
        return False
    if s in {"结盟", "您帮", "先帮", "强者帮", "然要帮", "座大殿", "观堂", "至纯宝体", "厚爱", "款待", "帮忙", "协助", "联手", "同盟", "联盟", "感谢", "救命", "放过", "饶命", "投靠", "臣服", "归顺", "投降", "道歉", "求情", "示好", "讨好", "拉拢", "收买", "送礼", "赠送", "归还", "释放", "救出", "护送", "追随", "效忠", "服从", "答应", "同意", "允许", "承诺", "发誓", "劝说", "劝降", "说服", "恳求", "拜托", "多谢", "感激", "原谅", "宽恕", "理解", "明白", "知道"}:
        return False
    if s.startswith(PERSON_BAD_PREFIX):
        return False
    if any(ch in NAME_CHAR_BAN for ch in s):
        # 真实名字可能含“剑/笑”等字；只在首字是禁字或第二字是高频虚词时保守剔除
        if s[0] in NAME_CHAR_BAN:
            return False
        if any(ch in "的了着是在和与就也都又还很不没我你他她它们这那哪个吗呢吧啊呀哦嗯" for ch in s):
            return False
    return True


def _load_protagonists(deep: Path, explicit: Sequence[str]) -> List[str]:
    names: List[str] = [x.strip() for x in explicit if x.strip()]
    chars = du.load_json(deep / "characters" / "characters.json").get("characters") or []
    cands = [c for c in chars if isinstance(c, dict) and c.get("name") and not du.is_noise_entity(str(c.get("name")))]
    if cands:
        top = sorted(cands, key=lambda c: -float(c.get("mentions") or 0))[0]
        names.append(str(top.get("name")))
        for a in top.get("aliases") or []:
            if len(str(a)) >= 2:
                names.append(str(a))
    return list(dict.fromkeys(names))


def _collect_known_actors(deep: Path) -> Dict[str, Dict[str, Any]]:
    actors: Dict[str, Dict[str, Any]] = {}
    src = du.collect_project_sources(deep)

    def add(name: str, type_hint: str, source: str, mentions: int = 0,
            first: Optional[int] = None, last: Optional[int] = None,
            aliases: Optional[Sequence[Any]] = None, raw: bool = False) -> None:
        name = str(name or "").strip()
        if du.is_noise_entity(name) or not _is_name_like(name) or len(name) > 8 or _bad_compound_faction(name):
            return
        if type_hint in ("faction", "clan", "sect", "alliance", "family") and len(name) > 8:
            return
        c = actors.setdefault(name, {"name": name, "type_hint": type_hint, "sources": [], "aliases": [],
                                     "mentions": 0, "first": None, "last": None,
                                     "entity_raw": raw, "entity_hint": type_hint})
        if source not in c["sources"]:
            c["sources"].append(source)
        c["mentions"] = max(int(c["mentions"] or 0), int(mentions or 0))
        if first is not None:
            c["first"] = min(c["first"], int(first)) if c["first"] is not None else int(first)
        if last is not None:
            c["last"] = max(c["last"], int(last)) if c["last"] is not None else int(last)
        for a in aliases or []:
            sa = str(a or "").strip()
            if len(sa) >= 2 and sa != name and not du.is_noise_entity(sa) and sa not in c["aliases"]:
                c["aliases"].append(sa)

    # 1) characters
    chars = [c for c in src["characters"] if isinstance(c, dict)]
    chars_sorted = sorted(chars, key=lambda c: -float(c.get("mentions") or 0))
    for c in chars_sorted[:380]:
        if float(c.get("mentions") or 0) < 8 and str(c.get("tier") or "") not in ("S", "A"):
            continue
        add(str(c.get("name") or ""), "person", "characters", int(c.get("mentions") or 0),
            c.get("first_chapter"), c.get("last_chapter"), c.get("aliases") or [])

    # 2) world factions
    for f in src["world_factions"]:
        if not isinstance(f, dict):
            continue
        add(str(f.get("name") or ""), "faction", "world", int(f.get("mentions") or 0),
            f.get("first_chapter"), f.get("last_chapter"), f.get("aliases") or [])

    # 3) identity species（只保留专名种族，排除人族/妖族等泛称）
    for s in src["identity_species"]:
        if not isinstance(s, dict):
            continue
        nm = str(s.get("name") or "")
        if nm in {"人族", "妖族", "魔族", "神族", "仙族", "鬼族", "兽族", "修罗", "傀儡", "仙人"}:
            continue
        add(nm, "faction", "identity", int(s.get("mentions") or 0), aliases=s.get("aliases") or [])

    # 4) plot 章节角色/势力共现频次（补充 characters 漏抽的专名）
    pc: Counter = Counter()
    pf: Counter = Counter()
    pfirst: Dict[str, int] = {}
    plast: Dict[str, int] = {}
    for ch in (src["plot"] or {}).get("chapters") or []:
        if not isinstance(ch, dict):
            continue
        no = int(ch.get("chapter_no") or 0)
        for nm in ch.get("characters") or []:
            nm = str(nm or "").strip()
            if not _is_name_like(nm) or len(nm) > 4:
                continue
            pc[nm] += 1
            pfirst[nm] = min(pfirst.get(nm, no), no) if no else pfirst.get(nm, no)
            plast[nm] = max(plast.get(nm, no), no)
        for nm in ch.get("factions") or []:
            nm = str(nm or "").strip()
            if du.is_noise_entity(nm) or len(nm) > 8:
                continue
            pf[nm] += 1
            pfirst[nm] = min(pfirst.get(nm, no), no) if no else pfirst.get(nm, no)
            plast[nm] = max(plast.get(nm, no), no)
    for nm, cnt in pc.items():
        # 只补充高频且已具备实体/强文本证据的 plot 专名，避免“行礼/交代”类动作词混入
        if False and cnt >= 3 and nm not in actors:
            add(nm, "person", "plot_chars", cnt * 30, pfirst.get(nm), plast.get(nm))
    for nm, cnt in pf.items():
        if False and cnt >= 3 and nm not in actors:
            add(nm, "faction", "plot_factions", cnt * 30, pfirst.get(nm), plast.get(nm))

    # 5) 旧候选（兼容）
    old = du.load_json(deep / "enemies" / "candidates.json")
    for c in old.get("candidates") or []:
        if isinstance(c, dict) and c.get("name"):
            add(str(c["name"]), str(c.get("type_hint") or "unknown"), "old_candidates",
                int(c.get("occurrences") or 0) * 10)

    # 6) 原始文本称谓/称号/冲突句/标题提取
    _raw_extract_candidates(src, actors, add)
    return actors


def _raw_extract_candidates(src: Dict[str, Any], actors: Dict[str, Dict[str, Any]], add) -> None:
    """从 plot 的标题/角色频次与章节原文称谓模式补充专名。"""
    # 先用章节标题与 plot 数据得到一批候选
    for ch in (src["plot"] or {}).get("chapters") or []:
        title = TITLE_PREFIX_RE.sub("", str(ch.get("title") or "")).strip()
        if 2 <= len(title) <= 4 and _is_name_like(title):
            add(title, "person", "chapter_title", 5, int(ch.get("chapter_no") or 0) or None, int(ch.get("chapter_no") or 0) or None)

    # 原文模式（由调用方传入 chapters 后填充；见 scan_actors）
    return None


def _raw_text_patterns(chapters: Sequence[Dict[str, Any]], actors: Dict[str, Dict[str, Any]], add) -> None:
    counts: Counter = Counter()
    first: Dict[str, int] = {}
    last: Dict[str, int] = {}
    fac_counts: Counter = Counter()
    for ch in chapters:
        text = ch.get("text") or ""
        no = int(ch.get("chapter_no") or 0)
        # 标题本身是 2-4 字专名
        t = TITLE_PREFIX_RE.sub("", str(ch.get("title") or "")).strip()
        if 2 <= len(t) <= 4 and _is_name_like(t) and not re.search(r"[，。！？、：]", t):
            counts[t] += 1
            first.setdefault(t, no)
            last[t] = no

        for m in APPOSITIVE_TITLE_RE.finditer(text):
            nm = m.group(1)
            if _is_name_like(nm):
                counts[nm] += 1
                first.setdefault(nm, no)
                last[nm] = no
        for rx in (KNOW_NAME_RE,):
            for m in rx.finditer(text):
                nm = m.group(1)
                if _is_name_like(nm):
                    counts[nm] += 1
                    first.setdefault(nm, no)
                    last[nm] = no
        for m in THREAT_NAME_RE.finditer(text):
            nm = m.group(1)
            if _is_name_like(nm):
                counts[nm] += 2
                first.setdefault(nm, no)
                last[nm] = no
        for m in WEAPON_ACTION_RE.finditer(text):
            nm = m.group(1)
            if _is_name_like(nm) and not any(ch in NAME_CHAR_BAN for ch in nm):
                counts[nm] += 1
                first.setdefault(nm, no)
                last[nm] = no
        if re.fullmatch(r"[一二三四五六七八九十]楼主", t):
            counts[t] += 1
            first.setdefault(t, no)
            last[t] = no
            for m in re.finditer(r"[一二三四五六七八九十]楼主", text):
                counts[m.group(0)] += 1
                first.setdefault(m.group(0), no)
                last[m.group(0)] = no
        for m in FACTION_ANCHOR_RE.finditer(text):
            suf = m.group(0)
            prev = text[max(0, m.start() - 2):m.start()]
            lens = (1, 2) if suf in ("家", "族") else (2,)
            for ln in lens:
                if len(prev) < ln:
                    continue
                nm = _clean_faction(prev[-ln:] + suf)
                if nm and nm not in RAW_FACTION_STOP:
                    fac_counts[nm] += 1
                    if nm not in first:
                        first[nm] = no
                    last[nm] = no
    for nm, cnt in counts.items():
        if cnt < 2:
            continue
        if nm in actors:
            actors[nm]["mentions"] = max(actors[nm]["mentions"], cnt * 5)
            if "raw_text_pattern" not in actors[nm]["sources"]:
                actors[nm]["sources"].append("raw_text_pattern")
            continue
        # 非势力 raw 名称限流，避免“行礼/开恩”类短语撑爆候选池
        add(nm, "person", "raw_text_pattern", cnt * 5, first.get(nm), last.get(nm), raw=True)
    # 势力后缀扫描：不再截断 top N（旧实现会把“永夜宫/天道宗”等低频真势力挤掉）；
    # 依赖 _clean_faction 的严格清洗与最小频次控噪。
    for nm, cnt in sorted(fac_counts.items(), key=lambda kv: (-kv[1], kv[0])):
        if cnt < 6:
            break
        if nm in actors:
            actors[nm]["mentions"] = max(actors[nm]["mentions"], cnt * 5)
            if "raw_text_pattern" not in actors[nm]["sources"]:
                actors[nm]["sources"].append("raw_text_pattern")
            continue
        add(nm, "faction", "raw_text_pattern", cnt * 5, first.get(nm), last.get(nm), raw=True)


def _identity_signal(c: Dict[str, Any]) -> float:
    srcs = set(c.get("sources") or [])
    if srcs & {"world", "identity", "characters"}:
        base = 0.85
    elif srcs & {"plot_factions", "plot_chars", "old_candidates"}:
        base = 0.80
    elif "raw_text_pattern" in srcs:
        base = 0.58
    else:
        base = 0.35
    name = c["name"]
    if re.search(r"(?:族|宗|门|宫|阁|殿|谷|盟|家|军|府|庄|堂)$", name):
        base = min(1.0, base + 0.05)
    # 高频反复出现的实体，即使是原文规则首次发现，也给“身份可核验”增量
    base = min(1.0, base + 0.18 * min(1.0, float(c.get("occurrences") or 0) / 300.0))
    return base


def _actor_type_for(name: str, type_hint: str) -> str:
    if type_hint in ("faction", "clan", "sect", "alliance", "family", "dynasty"):
        if name.endswith("族"):
            return "clan"
        if name.endswith(("宗", "门", "宫", "阁", "殿", "谷", "寺", "教", "派")):
            return "sect"
        if name.endswith("家"):
            return "family"
        if name.endswith(("盟", "军")):
            return "alliance"
        return "sect"
    if name.endswith(("规矩", "规则", "天道", "天劫", "命运")):
        return "institution"
    return "person"


def _enemy_role_for(c: Dict[str, Any], facets: Dict[str, Any], support: int, hostile: int) -> str:
    name = c["name"]
    if support >= 2 and hostile > 0:
        return "gray_opponent"
    if c["type_hint"] in ("faction", "clan", "sect", "alliance", "family"):
        if c.get("mentions", 0) >= 300 or c.get("score", 0) >= 0.8:
            return "final_boss"
        return "arc_boss"
    if c.get("mentions", 0) >= 800:
        return "final_boss"
    if c.get("mentions", 0) >= 100:
        return "arc_boss"
    if re.search(r"(?:天才|新秀|同辈|对手|竞争|第一人)", " ".join(s.get("snippet", "") for s in c.get("snippets", [])[:8])):
        return "rival"
    return "unit"


def _facets_for(c: Dict[str, Any], segments: Sequence[Dict[str, Any]], support: int, hostile: int) -> Dict[str, Any]:
    name = c["name"]
    atype = _actor_type_for(name, c["type_hint"])
    first = c.get("first") or 1
    last = c.get("last") or max([s.get("chapter_no") or 0 for s in c.get("snippets", [])] or [first])
    span = max(0, last - first)
    stages = c.get("stage_counts") or {}
    tier = "终极BOSS" if (c.get("mentions", 0) >= 800 or span >= 1500 or atype in ("clan", "alliance") and c.get("mentions", 0) >= 500) else \
           "阶段BOSS" if (c.get("mentions", 0) >= 120 or span >= 300) else "单元反派"
    role = _enemy_role_for(c, {}, support, hostile)
    relation = "敌视主角" if hostile > 0 else "待核"
    if support >= 2 and hostile > 0:
        relation = "亦敌亦友/先友后敌待核"
    cause = "族群/立场" if atype in ("clan", "alliance", "sect") else "利益/仇恨/面子（待核）"
    threat = ["武力"]
    if atype in ("clan", "alliance", "sect"):
        threat += ["组织", "资源"]
    if atype == "institution":
        threat = ["规则", "组织"]
    if c.get("mentions", 0) >= 300:
        threat.append("权势")
    narrative = "压迫源" if tier != "单元反派" else "成长标尺/打脸对象"
    return {
        "actor_type": atype,
        "enemy_role": role,
        "cause": cause,
        "threat": list(dict.fromkeys(threat)),
        "tier": tier,
        "arc": {"first": first, "active": [first, last], "exit": last, "payoff": last, "stages": sorted(stages)},
        "relation": relation,
        "knowledge_state": {"enemy_knows": "待核", "enemy_misreads": "待核"},
        "iq": "待审（先取证决策事件）",
        "defeat_mode": "待核",
        "narrative_function": narrative,
        "faction_structure": {"leader": "待核", "core": [], "internal_conflict": "待核", "intel_sharing": "待核"} if atype != "person" else {},
    }


def scan_actors(rows: Sequence[Dict[str, Any]], chapters: Sequence[Dict[str, Any]], deep_dir: Path,
                manual_names: Sequence[str] = (), exclude: Sequence[str] = (),
                protagonist_names: Sequence[str] = (), max_candidates: int = 30) -> Dict[str, Any]:
    book_map = {"chapters": rows}
    segments = du.book_segments(book_map)
    if not segments and rows:
        nums = [int(r.get("chapter_no") or 0) for r in rows if int(r.get("chapter_no") or 0) > 0]
        if nums:
            lo, hi = min(nums), max(nums)
            n = 5
            step = max(1, (hi - lo + 1) // n)
            segments = [{"id": f"stage{i + 1}", "label": f"第{i + 1}段（第{lo + i * step}–{min(hi, lo + (i + 1) * step - 1)}章）",
                         "start": lo + i * step, "end": min(hi, lo + (i + 1) * step - 1)} for i in range(n)]
    actors = _collect_known_actors(deep_dir)
    _raw_text_patterns(chapters, actors, lambda n, t, s, m=0, f=None, l=None, **kw: _add_actor(actors, n, t, s, m, f, l, **kw))
    # 手动指定优先
    for name in manual_names:
        n = str(name).strip()
        if n:
            _add_actor(actors, n, "faction" if re.search(r"(?:族|宗|门|宫|阁|殿|谷|盟|家|军)$", n) else "person", "manual", 1000)
    for name in exclude:
        actors.pop(str(name).strip(), None)

    protagonists = _load_protagonists(deep_dir, protagonist_names)
    protag_set = set(protagonists)
    for p in protag_set:
        actors.pop(p, None)
    # 剔除把主角名粘进动作/副词的噪声（如“江寒暗暗/江寒居然/江寒所”）
    if protag_set:
        for nm in list(actors.keys()):
            if any(p in nm for p in protag_set):
                actors.pop(nm, None)

    # 过滤后候选池
    pool = [c for n, c in actors.items() if n not in protag_set and not du.is_noise_entity(n) and not (c["type_hint"] == "person" and not _is_name_like(n))]
    # 扫描名称集合：候选名 + 主角别名（但主角不参与候选统计）
    scan_names = sorted({c["name"] for c in pool} | protag_set, key=len, reverse=True)
    name_rx = re.compile("|".join(re.escape(x) for x in scan_names)) if scan_names else None
    by_name = {c["name"]: c for c in pool}
    # 初始化
    for c in pool:
        c.update({"occurrences": 0, "hostile_mentions": 0, "hostile_with_protag": 0,
                  "hostile_generic": 0, "support_with_protag": 0, "protag_cooccur": 0,
                  "title_hits": [], "snippets": [], "support_snippets": [], "stage_counts": Counter()})
    if name_rx:
        for ch in chapters:
            text = ch.get("text") or ""
            title = str(ch.get("title") or "")
            no = int(ch.get("chapter_no") or 0)
            title_hostile = bool(HOSTILE_TITLE_RE.search(title))
            stage = du.stage_of(no, segments)
            for m in name_rx.finditer(text):
                nm = m.group(0)
                if nm in protag_set:
                    continue
                c = by_name.get(nm)
                if not c:
                    continue
                c["occurrences"] += 1
                c["stage_counts"][stage] += 1
                c["first"] = min(c["first"], no) if c.get("first") is not None else no
                c["last"] = max(c["last"], no) if c.get("last") is not None else no
                sent, _, _ = du.sentence_around(text, m.start(), m.end())
                has_protag = any(p in sent for p in protag_set)
                has_conf = bool(CONFLICT_RE.search(sent))
                has_sup = bool(SUPPORT_RE.search(sent))
                if nm in title and title_hostile:
                    c["title_hits"].append({"chapter_no": no, "title": title,
                                            "matched": [x for x in HOSTILE_TITLE_TERMS if x in title][:3]})
                if has_protag and has_conf:
                    c["protag_cooccur"] += 1
                    c["hostile_mentions"] += 1
                    c["hostile_with_protag"] += 1
                    if len(c["snippets"]) < 28:
                        c["snippets"].append({"chapter_no": no, "title": title,
                                              "snippet": du.cap_quote(sent, 120), "quote": du.cap_quote(sent, 30),
                                              "matched": (CONFLICT_RE.search(sent).group(0) if CONFLICT_RE.search(sent) else ""),
                                              "hostile": True, "polarity": "hostile_to_protagonist"})
                elif has_protag and has_sup:
                    c["protag_cooccur"] += 1
                    c["support_with_protag"] += 1
                    if len(c["support_snippets"]) < 10:
                        c["support_snippets"].append({"chapter_no": no, "title": title,
                                                      "snippet": du.cap_quote(sent, 120), "quote": du.cap_quote(sent, 30),
                                                      "matched": (SUPPORT_RE.search(sent).group(0) if SUPPORT_RE.search(sent) else ""),
                                                      "hostile": False, "polarity": "support_to_protagonist"})
                elif has_conf:
                    c["hostile_mentions"] += 1
                    c["hostile_generic"] += 1
                    if len(c["snippets"]) < 28 and (c["hostile_generic"] <= 3 or c["hostile_generic"] % 5 == 0):
                        c["snippets"].append({"chapter_no": no, "title": title,
                                              "snippet": du.cap_quote(sent, 120), "quote": du.cap_quote(sent, 30),
                                              "matched": (CONFLICT_RE.search(sent).group(0) if CONFLICT_RE.search(sent) else ""),
                                              "hostile": True, "polarity": "hostile_generic"})
                if title_hostile and nm in title and not c["snippets"]:
                    c["snippets"].append({"chapter_no": no, "title": title, "snippet": title, "quote": du.cap_quote(title, 30),
                                          "matched": "敌意标题", "hostile": True, "polarity": "title_only"})

    # 评分
    weights = TAX.get("confidence_weights") or DEFAULT_TAX["confidence_weights"]
    th = TAX.get("thresholds") or DEFAULT_TAX["thresholds"]
    total = max(1, len(chapters))
    judged: List[Dict[str, Any]] = []
    allies: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []
    for c in pool:
        occ = c["occurrences"]
        if occ < 2:
            rejected.append(_reject(c, "出现次数不足 2，或只存在于索引/标题"))
            continue
        h_dir, h_gen, sup = c["hostile_with_protag"], c["hostile_generic"], c["support_with_protag"]
        if sup >= 2 and sup >= max(2, h_dir * 1.5) and h_dir <= max(1, sup // 3):
            c["relation_guess"] = "ally_or_neutral"
            c["reason"] = "与主角支援/并肩/同盟共现显著高于敌对，先归入盟友/中立，不入敌方"
            allies.append(after_score(c, weights, total, segments, h_dir, h_gen, sup, 0.0))
            continue
        if h_dir + h_gen == 0:
            rejected.append(_reject(c, "未检出与冲突词/主角冲突方向共现"))
            continue
        if h_dir == 0 and h_gen < 2:
            rejected.append(_reject(c, "仅 1 次普通冲突且未与主角形成方向，低置信不立候选"))
            continue
        direction = h_dir / max(1, h_dir + sup * 0.8) if (h_dir + sup) else 0.2
        direction *= (0.55 + 0.45 * min(1.0, h_dir / 22.0))
        hostile_total = h_dir * 1.5 + h_gen * 0.5 + len(c["title_hits"]) * 1.2
        ratio = hostile_total / max(8.0, float(occ))
        conflict_component = min(1.0, 0.55 * min(1.0, ratio * 3.0) + 0.45 * min(1.0, math.log1p(hostile_total) / math.log1p(60)))
        conf_part = (0.72 * direction + 0.28 * conflict_component) if h_dir else (0.20 * conflict_component)
        if "manual" in c["sources"]:
            naming = 0.95
        elif set(c["sources"]) & {"characters", "world", "identity"}:
            naming = 0.90
        elif "raw_text_pattern" in c["sources"]:
            naming = 0.88 if (re.search(r"(?:族|宗|门|宫|阁|殿|谷|盟|家|军|府|庄|堂)$", c["name"]) or len(c["name"]) in (2, 3, 4)) else 0.60
        else:
            naming = 0.58
        identity = _identity_signal(c)
        seg_ids = {s["id"] for s in segments}
        stage_cov = len([k for k in c["stage_counts"] if k in seg_ids]) / max(1, len(seg_ids) or 1) if seg_ids else 0.4
        continuity = min(1.0, 0.6 * stage_cov + 0.4 * min(1.0, occ / 300.0))
        narrative = min(1.0, math.log1p(max(int(c.get("mentions") or 0), occ)) / math.log1p(3500.0))
        score = (weights["naming"] * naming + weights["conflict_direction"] * conf_part +
                 weights["identity_signal"] * identity + weights["stage_continuity"] * continuity +
                 weights["narrative_function"] * narrative)
        c["score"] = round(score * 100, 1)
        c["confidence_score"] = round(score, 3)
        c["confidence"] = "high" if score >= th["high"] else "mid" if score >= th["mid"] else "low"
        c["signal_components"] = {"naming": round(naming, 3), "conflict_direction": round(conf_part, 3),
                                  "identity_signal": round(identity, 3), "stage_continuity": round(continuity, 3),
                                  "narrative_function": round(narrative, 3)}
        c["snippets"] = (c["snippets"] + c["support_snippets"])[:36]
        c["snippets"].sort(key=lambda s: (0 if s.get("hostile") else 1, int(s.get("chapter_no") or 0)))
        c["trope_signals"] = _trope_signals(c["snippets"])
        c["type_hint"] = "faction" if (c["type_hint"] in ("faction", "clan", "sect", "alliance", "family", "dynasty") or _is_faction_name(c["name"])) else "person"
        c["facets"] = _facets_for(c, segments, sup, h_dir)
        c["auto_note"] = "候选线索，不是反派定论；已按主角冲突方向与支援信号排序，需读上下文确认"
        c["hostility_curve"] = [{"stage": s["label"], "start": s["start"], "end": s["end"],
                                 "value": int(c["stage_counts"].get(s["id"], 0))} for s in segments]
        # 清理内部字段
        c["sources"] = list(dict.fromkeys(c["sources"]))
        c["stage_counts"] = dict(c["stage_counts"])
        judged.append(c)

    judged.sort(key=lambda x: (-x.get("score", 0), -x.get("hostile_with_protag", 0), -x.get("occurrences", 0), x["name"]))
    ranked = judged[:max(1, max_candidates)]
    allies.sort(key=lambda x: (-x.get("support_with_protag", 0), -x.get("mentions", 0), x["name"]))
    # 只保留最有意义的拒绝记录（泛称噪声优先展示）
    rejected.sort(key=lambda x: (0 if x.get("noise_kind") == "generic" else 1, x.get("name", "")))
    hostile_chapters = []
    for r in rows:
        title = str(r.get("title") or "")
        terms = [t for t in HOSTILE_TITLE_TERMS if t in title]
        if terms:
            hostile_chapters.append({"chapter_no": int(r["chapter_no"]), "title": title, "matched_terms": terms[:6]})
    return {
        "schema_version": "3.0",
        "generated_at": sf.now_bj(),
        "chapters": total,
        "hostile_chapters": hostile_chapters,
        "hostile_chapter_count": len(hostile_chapters),
        "signal_terms": [" hostility_with_protag", "support_with_protag", "hostile_generic", "title_hits"],
        "segments": segments,
        "protagonists": protagonists,
        "candidates": ranked,
        "allies": allies[:40],
        "rejected": rejected[:80],
        "candidate_pool_size": len(pool),
        "notes": [
            "候选发现使用实体索引 + plot 共现 + 原文称谓/冲突模式 + 旧标题线索，不再只依赖敌意标题。",
            "候选分三类：candidates（疑似敌方/对手）、allies（盟友/中立先排除）、rejected（噪声/证据不足，附原因）。",
            "所有分数都是线索分；必须读候选 snippets，并对核心卡人工确认。",
            "主角及别名已从候选剔除；仍可能有转敌/转友，使用 facets.relation 与 active_range 表达。",
        ],
    }


def _add_actor(actors: Dict[str, Dict[str, Any]], name: str, type_hint: str, source: str,
               mentions: int = 0, first: Optional[int] = None, last: Optional[int] = None,
               aliases: Optional[Sequence[Any]] = None, raw: bool = False, **_: Any) -> None:
    name = str(name or "").strip()
    if not name or du.is_noise_entity(name) or not _is_name_like(name) or len(name) > 8 or _bad_compound_faction(name):
        return
    c = actors.setdefault(name, {"name": name, "type_hint": type_hint, "sources": [], "aliases": [],
                                 "mentions": 0, "first": None, "last": None,
                                 "entity_raw": raw, "entity_hint": type_hint})
    if source not in c["sources"]:
        c["sources"].append(source)
    c["mentions"] = max(int(c["mentions"] or 0), int(mentions or 0))
    if first is not None:
        c["first"] = min(c["first"], int(first)) if c["first"] is not None else int(first)
    if last is not None:
        c["last"] = max(c["last"], int(last)) if c["last"] is not None else int(last)
    for a in aliases or []:
        sa = str(a or "").strip()
        if len(sa) >= 2 and sa != name and not du.is_noise_entity(sa) and sa not in c["aliases"]:
            c["aliases"].append(sa)


def _trope_signals(snippets: Sequence[Dict[str, Any]]) -> Dict[str, int]:
    terms = ["没想到", "竟然", "怎么可能", "不可能", "一起上", "给我上", "给我杀", "轻敌", "大意",
             "饶命", "放过我", "跪下", "求饶", "后悔", "脸色一变", "愣住", "呆住", "蠢货", "废物",
             "给我滚", "找死", "你竟敢", "不知道", "忘了", "失算", "中计", "上当"]
    cnt = Counter()
    for s in snippets:
        for t in terms:
            n = str(s.get("snippet") or "").count(t)
            if n:
                cnt[t] += n
    return dict(cnt.most_common(8))


def after_score(c: Dict[str, Any], weights: Dict[str, float], total: int,
                segments: Sequence[Dict[str, Any]], h_dir: int, h_gen: int, sup: int, score: float) -> Dict[str, Any]:
    c = dict(c)
    c["type_hint"] = "faction" if (c["type_hint"] in ("faction", "clan", "sect", "alliance", "family", "dynasty") or _is_faction_name(c["name"])) else "person"
    return c


def _reject(c: Dict[str, Any], reason: str) -> Dict[str, Any]:
    d = dict(c)
    d["reason"] = reason
    d["noise_kind"] = "generic" if du.is_noise_entity(c["name"]) or c["name"] in STOPWORDS else "insufficient_evidence"
    return d


def render_candidates_md(data: Dict[str, Any]) -> str:
    L = [
        "# 敌方/对抗单元候选扫描 v2（自动线索）", "",
        f"- 生成时间：{data['generated_at']}；扫描章节：{data['chapters']}；敌意标题章：{data['hostile_chapter_count']}",
        f"- 主角/别名（已排除）：{'、'.join(data.get('protagonists') or []) or '自动未识别'}",
        f"- 候选池 {data.get('candidate_pool_size', 0)}；疑似敌方 {len(data.get('candidates') or [])}；盟友/中立 {len(data.get('allies') or [])}；拒绝 {len(data.get('rejected') or [])}",
        "- 重要：候选只是线索，不是反派定论；所有结论回原文确认。", "",
        "## 疑似敌方/对手候选", "",
        "| # | 候选 | 类型 | 层级 | 置信 | 分数 | 对主角敌对 | 普通冲突 | 对主角支援 | 首现–末现 | 来源 |",
        "|---:|---|---|---|---|---:|---:|---:|---:|---|---|",
    ]
    for i, c in enumerate(data.get("candidates") or [], 1):
        f = c.get("facets") or {}
        L.append(
            f"| {i} | {c['name']} | {c.get('type_hint')} | {f.get('tier', '—')} | {c.get('confidence', '—')} {c.get('confidence_score', '')} | "
            f"{c.get('score', 0)} | {c.get('hostile_with_protag', 0)} | {c.get('hostile_generic', 0)} | "
            f"{c.get('support_with_protag', 0)} | {c.get('first', '—')}–{c.get('last', '—')} | {'、'.join(c.get('sources') or [])} |"
        )
    L += ["", "## 候选证据（只列前 4 条）", ""]
    for c in data.get("candidates") or []:
        f = c.get("facets") or {}
        L.append(f"### {c['name']}（{c.get('type_hint')} / {f.get('enemy_role', '—')} / {c.get('confidence', '—')}）")
        L.append("")
        L.append(f"- 方向：敌对（对主角）{c.get('hostile_with_protag', 0)}；普通冲突 {c.get('hostile_generic', 0)}；对主角支援 {c.get('support_with_protag', 0)}；全书出现 {c.get('occurrences', 0)}")
        L.append(f"- facets：{json.dumps(f, ensure_ascii=False)}")
        for s in (c.get("snippets") or [])[:4]:
            L.append(f"- 第{s['chapter_no']}章《{str(s.get('title') or '').replace('|', '/')}》：{str(s.get('snippet') or '').replace('|', '/')}")
        L.append("")
    if data.get("allies"):
        L += ["## 盟友/中立（已先从敌方排除）", "", "| 候选 | 类型 | 对主角支援 | 对主角敌对 | 分数 | 原因 |", "|---|---|---:|---:|---:|---|"]
        for c in data["allies"]:
            L.append(f"| {c['name']} | {c.get('type_hint')} | {c.get('support_with_protag', 0)} | {c.get('hostile_with_protag', 0)} | {c.get('score', 0)} | {c.get('reason', '')} |")
        L.append("")
    if data.get("rejected"):
        L += ["## 拒绝/噪声（附原因，避免泛称再进候选）", "", "| 名称 | 来源 | 原因 |", "|---|---|---|"]
        for c in data["rejected"][:40]:
            L.append(f"| {c['name']} | {'、'.join(c.get('sources') or [])} | {c.get('reason', '')} |")
        L.append("")
    L += ["## 下一步", "",
          "```powershell",
          'python -X utf8 "<skill_dir>\\scripts\\deep_dive.py" enemies prepare "<源文件>" --book-map "<book-map.json>" --out "<deep-dive>" --count 8',
          "```", "",
          "可用 `--names` 手动补候选，`--exclude` 排除误报；核心卡仍按 `references/08-enemy-system-and-iq.md` 人工确认。", ""]
    return "\n".join(L)


def run_scan(args: argparse.Namespace) -> int:
    bm = du.load_json(Path(args.book_map).expanduser().resolve())
    _files, chapters = bs.load_book([args.source])
    edir = Path(args.out).expanduser().resolve()
    edir = edir / "enemies" if edir.name != "enemies" else edir
    deep = edir.parent
    data = scan_actors(bm.get("chapters") or [], chapters, deep,
                       manual_names=split_names(args.names), exclude=split_names(args.exclude),
                       protagonist_names=split_names(getattr(args, "protagonist", "")),
                       max_candidates=getattr(args, "max_candidates", 30))
    du.write_json(edir / "candidates.json", data)
    (edir / "candidates.md").write_text(render_candidates_md(data), encoding="utf-8")
    du.write_json(edir / "allies.json", {"schema_version": "3.0", "generated_at": data["generated_at"], "allies": data.get("allies") or []})
    du.write_json(edir / "rejected.json", {"schema_version": "3.0", "generated_at": data["generated_at"], "rejected": data.get("rejected") or []})
    (edir / "ladder-skeleton.md").write_text(render_ladder_skeleton(data), encoding="utf-8")
    print(f"[OK] 敌方候选扫描 v2 完成：{edir / 'candidates.json'} / .md")
    print(f"候选池 {data.get('candidate_pool_size', 0)}；疑似敌方 {len(data['candidates'])}；盟友/中立 {len(data['allies'])}；拒绝 {len(data['rejected'])}")
    for c in data["candidates"][:12]:
        print(f"  - {c['name']}（{c['type_hint']}，{c.get('confidence')}，{c.get('score')}）对主角敌对{c.get('hostile_with_protag')} 支援{c.get('support_with_protag')}")
    print("注意：候选只是线索，必须回原文确认；可用 --names / --exclude 调整。")
    return 0


def split_names(raw: str) -> List[str]:
    return [x.strip() for x in re.split(r"[,，、;；\s]+", raw or "") if x.strip()]


def render_ladder_skeleton(data: Dict[str, Any]) -> str:
    L = ["# 敌方阶梯骨架（由候选自动生成，待人工卡确认）", "",
         f"- 生成时间：{data.get('generated_at')}；候选中疑似敌方 {len(data.get('candidates') or [])}",
         "- 说明：按候选 facets.tier 与 active_range 粗排；人工确认后以 enemies/ladder.md 为准。", ""]
    groups = defaultdict(list)
    for c in data.get("candidates") or []:
        f = c.get("facets") or {}
        groups[f.get("tier", "未分层")].append(c)
    for tier in ("终极BOSS", "阶段BOSS", "单元反派", "未分层"):
        items = groups.get(tier) or []
        if not items:
            continue
        L += [f"## {tier}", "", "| 候选 | 类型 | 活跃区间 | 敌对/支援 | 置信 |", "|---|---|---|---|---|"]
        for c in items[:20]:
            arc = (c.get("facets") or {}).get("arc") or {}
            L.append(f"| {c['name']} | {c.get('type_hint')} | {arc.get('first', c.get('first', '—'))}–{arc.get('exit', c.get('last', '—'))} | "
                     f"{c.get('hostile_with_protag', 0)}/{c.get('support_with_protag', 0)} | {c.get('confidence', '—')} |")
        L.append("")
    return "\n".join(L)


# ---------------------------------------------------------------------------
# prepare v2
# ---------------------------------------------------------------------------

def run_prepare(args: argparse.Namespace, enemy_template: Dict[str, Any], system_template: Dict[str, Any],
                iq_rubric: Dict[str, Any], prompt_md: str) -> int:
    bm = du.load_json(Path(args.book_map).expanduser().resolve())
    _files, chapters = bs.load_book([args.source])
    edir = Path(args.out).expanduser().resolve()
    edir = edir / "enemies" if edir.name != "enemies" else edir
    deep = edir.parent
    cand_path = edir / "candidates.json"
    manual_names = split_names(args.names)
    exclude = split_names(args.exclude)
    if manual_names or exclude or not cand_path.exists():
        data = scan_actors(bm.get("chapters") or [], chapters, deep, manual_names=manual_names,
                           exclude=exclude, protagonist_names=split_names(getattr(args, "protagonist", "")),
                           max_candidates=max(getattr(args, "count", 8), 30))
        du.write_json(cand_path, data)
        (edir / "candidates.md").write_text(render_candidates_md(data), encoding="utf-8")
        du.write_json(edir / "allies.json", {"schema_version": "3.0", "generated_at": data["generated_at"], "allies": data.get("allies") or []})
        du.write_json(edir / "rejected.json", {"schema_version": "3.0", "generated_at": data["generated_at"], "rejected": data.get("rejected") or []})
        (edir / "ladder-skeleton.md").write_text(render_ladder_skeleton(data), encoding="utf-8")
    else:
        data = du.load_json(cand_path)
    candidates = data.get("candidates") or []
    if manual_names:
        wanted = set(manual_names)
        selected = [c for c in candidates if c["name"] in wanted]
    else:
        selected = candidates[: max(1, getattr(args, "count", 8))]
    if not selected:
        print("错误：没有可用的敌方候选；请用 --names 指定候选名称。")
        return 1
    for sub in ("plan", "inputs", "cards", "system", "iq"):
        (edir / sub).mkdir(parents=True, exist_ok=True)
    du.write_json(edir / "candidates.json", data)
    (edir / "candidates.md").write_text(render_candidates_md(data), encoding="utf-8")
    du.write_json(edir / "plan" / "selected.json", {
        "schema_version": "3.0", "generated_at": sf.now_bj(), "count": len(selected),
        "selected": [{"name": c["name"], "type_hint": c.get("type_hint"), "score": c.get("score"),
                      "confidence": c.get("confidence"), "facets": c.get("facets"), "sources": c.get("sources")} for c in selected],
    })
    du.write_json(edir / "plan" / "enemy-card.template.json", enemy_template)
    du.write_json(edir / "plan" / "enemy-system.template.json", system_template)
    du.write_json(edir / "plan" / "iq-rubric.json", iq_rubric)
    # 子模板与决策事件候选
    for tpl in sorted(TPL_DIR.glob("*.json")):
        du.write_json(edir / "plan" / tpl.name, du.load_json(tpl))
    episodes: Dict[str, Any] = {}
    packs: List[Dict[str, Any]] = []
    for i, c in enumerate(selected, 1):
        fname = f"{i:02d}-{_safe_name(c['name'])}.txt"
        eps = _decision_candidates(c, chapters)
        episodes[c["name"]] = eps
        pack = ep.build_pack(c.get("snippets") or [], max_items=12, max_chars=2500, subject=str(c["name"]))
        packs.append(pack)
        txt = _candidate_input_text(c, eps, pack=pack)
        (edir / "inputs" / fname).write_text(txt, encoding="utf-8")
        (edir / "inputs" / f"{fname[:-4]}-evidence.md").write_text(
            ep.render_markdown(pack, heading=f"{c['name']} 证据包"), encoding="utf-8")
    pack_md = ["# 敌方取证证据包（prepare v2）", "",
               f"- 生成时间：{sf.now_bj()}；候选 {len(packs)} 个；预算：每候选≤12 条/≤2500 字符", ""]
    for p in packs:
        pack_md += [f"## {p.get('subject')}（{p.get('role_counts')}）", "",
                    ep.render_compact_markdown(p, max_rows=8), ""]
    pack_md += ["", ep.forbidden_markdown()]
    (edir / "plan" / "evidence-pack.md").write_text("\n".join(pack_md), encoding="utf-8")
    (edir / "inputs" / "_system-敌方系统.txt").write_text(_system_input_text(data, selected), encoding="utf-8")
    du.write_json(edir / "plan" / "decision-episode-candidates.json", {
        "schema_version": "3.0", "generated_at": sf.now_bj(),
        "note": "自动抽取的决策事件候选，只填了情境/短证；info/options/chosen/outcome 等待人工或 LLM 复核，禁止直接当 IQ 结论。",
        "episodes": episodes,
    })
    # plan md
    L = ["# 敌方/对抗单元拆解计划 v2", "",
         f"- 生成时间：{sf.now_bj()}；候选总池：{len(candidates)}；本次取证：{len(selected)} 个",
         "- 流程：scan v2（候选/盟友/拒绝）→ prepare（按阶段取证 + 决策事件候选）→ 写卡（子模板）→ aggregate → iq → query/check",
         "- 每个候选先读 `inputs/`，再决定入敌方 / allies / 候选队列；不要只看标题下结论。", "",
         "## 本次候选", "",
         "| # | 候选 | 类型 | 层级 | 置信 | 对主角敌对/支援 | 输入文件 |", "|---:|---|---|---|---|---|---|"]
    for i, c in enumerate(selected, 1):
        L.append(f"| {i} | {c['name']} | {c.get('type_hint')} | {(c.get('facets') or {}).get('tier', '—')} | {c.get('confidence', '—')} | "
                 f"{c.get('hostile_with_protag', 0)}/{c.get('support_with_protag', 0)} | `inputs/{i:02d}-{_safe_name(c['name'])}.txt` |")
    L += ["", "## 模板路由", "",
          "- 个人 BOSS → `plan/person_boss.json`；天才对手 → `plan/person_rival.json`；势力/族群 → `plan/faction.json`",
          "- 制度/规则/抽象压力 → `plan/institution_rule.json`；灰色/亦敌亦友 → `plan/gray_opponent.json`",
          "- 兼容旧卡：`plan/enemy-card.template.json` 仍可用；新增字段为可选。", "",
          "## 硬规则", "",
          "1. 候选可能是主角、盟友、中立或误报；先读上下文，再决定是否入敌方。",
          "2. 可理解≠可原谅；反派要有独立目标；失败应来自自身逻辑代价。",
          "3. 所有判断带章节与 ≤30 字原文短证；缺证据写“原文未提及/证据不足”，不编造。",
          "4. 降智判定前先过三问：信息集（当时知道吗）→ 约束（有更优解吗）→ 类型功能（是否是打脸节奏）。",
          "5. 行为智商是文本内决策质量，不是现实 IQ。",
          "6. 证据包已按 决策/对白/内心/旁白/共现 裁剪，并附 `plan/evidence-pack.md` 与 `inputs/*-evidence.md`；写作前先读禁止推断护栏，缺失写“原文未提及”，推断标“编辑推测”。", ""]
    (edir / "plan" / "enemy-plan.md").write_text("\n".join(L), encoding="utf-8")
    (edir / "plan" / "prompt-enemy.md").write_text(prompt_md, encoding="utf-8")
    print(f"[OK] 敌方取证包 v2 已生成：{edir}")
    print(f"候选 {len(selected)} 个；决策事件候选 {sum(len(v) for v in episodes.values())} 条（待审）")
    print("写 cards/*.json 与 system/*.json 后运行：deep_dive.py enemies aggregate <deep-dive目录> --strict")
    return 0


def _safe_name(name: str) -> str:
    s = re.sub(r'[\\/:*?"<>|\r\n\t]+', "_", str(name)).strip(" ._")
    return s[:40] or "未命名"


def _decision_candidates(c: Dict[str, Any], chapters: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """从候选敌意短句中抽“决策事件候选”（不伪造选项/结果）。"""
    out: List[Dict[str, Any]] = []
    seen: Set[int] = set()
    for s in c.get("snippets") or []:
        if not s.get("hostile"):
            continue
        no = int(s.get("chapter_no") or 0)
        if no in seen:
            continue
        seen.add(no)
        out.append({
            "id": f"de-cand-{len(out) + 1:02d}", "chapter": no,
            "situation": s.get("snippet") or "", "goal": "", "info_available": [],
            "options": [], "chosen": "", "outcome": "", "cost": "", "counterfactual": "",
            "evidence": [{"chapter": no, "quote": s.get("quote") or du.cap_quote(s.get("snippet") or "", 30)}],
            "confidence": "待审（自动候选）", "status": "needs_review",
        })
        if len(out) >= 5:
            break
    return out


def _candidate_input_text(c: Dict[str, Any], episodes: Sequence[Dict[str, Any]],
                          pack: Dict[str, Any] | None = None) -> str:
    f = c.get("facets") or {}
    pack = pack or ep.build_pack(c.get("snippets") or [], max_items=12, max_chars=2500, subject=str(c.get("name") or ""))
    L = [
        f"【敌方/对抗候选取证 v2】{c['name']}（{c.get('type_hint')}，置信 {c.get('confidence')}，分数 {c.get('score')}）",
        f"对主角敌对 {c.get('hostile_with_protag', 0)} | 普通冲突 {c.get('hostile_generic', 0)} | 对主角支援 {c.get('support_with_protag', 0)} | 全书出现 {c.get('occurrences', 0)}",
        f"12 维启发式 facets（待人工复核）：{json.dumps(f, ensure_ascii=False)}",
        f"活跃区间：第{f.get('arc', {}).get('first', c.get('first', '—'))}–{f.get('arc', {}).get('exit', c.get('last', '—'))}章",
        "警告：这是候选，不是反派定论；先确认站哪边、对谁施压、是否只是被主角打脸/被误伤。",
        f"证据包预算：{pack.get('budget')}；角色分布：{pack.get('role_counts')}",
        "--- 证据包（按 直接动作/决定 > 对白 > 内心独白 > 旁白 > 共现线索 裁剪）---",
    ]
    for e in pack.get("evidence") or []:
        ch = f"第{e['chapter']}章" if e.get("chapter") else "章节未标"
        title = f"《{e.get('title', '')}》" if e.get("title") else ""
        hit = f" | 命中：{e.get('matched')}" if e.get("matched") else ""
        L.append(f"[{e.get('role_label')} | {ch}{title}{hit}]")
        L.append(e.get("snippet") or e.get("quote") or "")
        L.append("")
    if episodes:
        L += ["--- 决策事件候选（待审：请补 info/options/chosen/outcome/cost，不补则标证据不足）---"]
        for e in episodes:
            L.append(f"[{e['id']} 第{e['chapter']}章] 情境：{e['situation']}")
            L.append(f"  短证：{e['evidence'][0]['quote']}；信息集/选项/结果：待人工复核")
        L.append("")
    L += ["--- " + ep.forbidden_markdown().replace("## ", "").replace("\n", "\n"), ""]
    L += ["--- 取证追问 ---",
          "1. 他/他们的独立目标是什么？不依赖主角是否仍成立？",
          "2. 威胁来自武力、权势、资源、信息、组织还是规则？",
          "3. 他当时知道什么、误判什么？失败是自身逻辑、主角成长，还是作者降智？",
          "4. 如果是势力：首领/层级/内部矛盾/情报共享/协同如何？不要拟人化。",
          "5. 哪些证据是原文短证（≤30字），哪些是编辑推测？分开标注。", ""]
    return "\n".join(L)


def _system_input_text(data: Dict[str, Any], selected: Sequence[Dict[str, Any]]) -> str:
    L = ["【敌方/对抗系统取证材料 v2】", f"生成时间：{data.get('generated_at')}",
         "说明：本文件汇总候选、盟友/拒绝记录与阶段分段，供写 system/*.json 与评估阵营行为智商；不是定论。", "",
         "## 本次候选"]
    for c in selected:
        f = c.get("facets") or {}
        L.append(f"- {c['name']}（{c.get('type_hint')} / {f.get('tier', '—')} / 置信 {c.get('confidence')}；敌对{c.get('hostile_with_protag', 0)} 支援{c.get('support_with_protag', 0)}）")
    L += ["", "## 盟友/中立（已先排除，避免误判）"]
    for c in (data.get("allies") or [])[:20]:
        L.append(f"- {c['name']}（支援 {c.get('support_with_protag', 0)} / 敌对 {c.get('hostile_with_protag', 0)}）：{c.get('reason', '')}")
    L += ["", "## 阶段分段", ""]
    for s in data.get("segments") or []:
        L.append(f"- {s['label']}（第{s['start']}–{s['end']}章）")
    L += ["", "## 写系统卡时要追问", "",
          "1. 每阶段谁是主敌/次敌？上一阶段敌人如何退场/换代？有没有断档/掉线？",
          "2. 阵营目标、资源、首领、层级、内部矛盾、情报共享、协同、升级/分裂是什么？",
          "3. 敌方战法是什么？主角用什么反制？作者态度如何？",
          "4. 阵营失败是自身逻辑/内部裂痕，还是突然集体降智？",
          "5. 同一角色是否先友后敌/先敌后友？用 active_range + relation 表达。", ""]
    return "\n".join(L)


# ---------------------------------------------------------------------------
# 阶梯、关系、查询与写稿检查
# ---------------------------------------------------------------------------

def build_ladder_and_relations(deep_dir: Path, agg: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
    edir = Path(deep_dir) / "enemies"
    cand = du.load_json(edir / "candidates.json")
    segments = cand.get("segments") or []
    enemies = agg.get("enemies") or []
    systems = agg.get("systems") or []
    L = ["# 敌方阶梯（按阶段 / 退场 / 换代）", "",
         f"- 生成时间：{sf.now_bj()}；来自 `enemies/candidates.json` 与 `enemies/cards/*.json`",
         "- 说明：候选为自动线索；已写卡的以卡为准。阶梯标出阶段代表、退场与断档提醒。", ""]
    if segments:
        L += ["## 阶段骨架", "", "| 阶段 | 章节区间 | 候选/卡内敌方 | 备注 |", "|---|---|---|---|"]
    for s in segments:
        names: List[str] = []
        for c in cand.get("candidates") or []:
            arc = (c.get("facets") or {}).get("arc") or {}
            act = arc.get("active") or [c.get("first") or 0, c.get("last") or 0]
            if act and int(act[0]) <= int(s["end"]) and int(act[1]) >= int(s["start"]):
                names.append(f"{c['name']}({c.get('confidence', '?')})")
        for e in enemies:
            fa = (e.get("facets") or {}).get("arc") or {}
            act = fa.get("active") or [e.get("first_appearance_chapter") or 0, 10**9]
            if int(act[0] or 0) <= int(s["end"]) and int(act[1] or 10**9) >= int(s["start"]) and e["name"] not in " ".join(names):
                names.append(e["name"] + "(卡)")
        L.append(f"| {s['label']} | {s['start']}–{s['end']} | {'、'.join(names[:12]) or '无可确认敌方（断档/待补证）'} | {'共 ' + str(len(names)) + ' 个' if names else '需人工确认是否真断档'} |")
    L += ["", "## 已确认单卡阶梯", "", "| 名称 | 类型 | 层级 | 活跃区间 | 退场 | 行为智商 | 置信 |", "|---|---|---|---|---|---:|---|"]
    for e in enemies:
        fa = e.get("facets") or {}
        arc = fa.get("arc") or {}
        L.append(f"| {e['name']} | {e.get('type', '—')} | {e.get('tier', '—')} | {arc.get('first', e.get('first_appearance_chapter', '—'))}–{arc.get('exit', '—')} | {e.get('ending', '—')} | {e.get('iq', {}).get('score', '—')} | {e.get('confidence', '—')} |")
    L += ["", "## 阵营系统卡", ""]
    for sy in systems:
        L.append(f"- {sy.get('title')}：IQ {sy.get('iq', {}).get('score', '—')}，风险 {sy.get('iq', {}).get('risk', '—')}")
    if not systems:
        L.append("- 尚未提供 `enemies/system/*.json`。")
    # 断档提醒：连续阶段无候选且无卡
    if segments:
        empty = []
        for s in segments:
            hit = any((c.get("facets") or {}).get("arc", {}).get("active", [c.get("first") or 0, c.get("last") or 0])[0] <= s["end"] and
                      (c.get("facets") or {}).get("arc", {}).get("active", [c.get("first") or 0, c.get("last") or 0])[1] >= s["start"]
                      for c in cand.get("candidates") or [])
            if not hit:
                empty.append(s["label"])
        if empty:
            L += ["", f"> 断档/掉线提醒：阶段 {('、'.join(empty))} 当前无候选覆盖，请人工确认是敌方换代未识别，还是该书没有该阶段敌人。"]

    relations: Dict[str, Any] = {
        "schema_version": "3.0", "generated_at": sf.now_bj(),
        "relations": [],
        "allies": cand.get("allies") or [],
    }
    for c in cand.get("allies") or []:
        relations["relations"].append({"from": c["name"], "to": "protagonist", "type": "ally_or_neutral",
                                       "status": "先排除，待复核", "evidence": (c.get("support_snippets") or [{}])[0].get("quote", "")})
    for e in enemies:
        parent = e.get("parent_faction") or ""
        if parent:
            relations["relations"].append({"from": e["name"], "to": parent, "type": "member_of", "status": "card"})
        for m in e.get("members") or []:
            relations["relations"].append({"from": m, "to": e["name"], "type": "member_of", "status": "card"})
        for rel in e.get("relations") or []:
            if isinstance(rel, dict):
                relations["relations"].append({**rel, "from": rel.get("from") or e["name"], "status": rel.get("status") or "card"})
    return "\n".join(L), relations


def run_query(args: argparse.Namespace) -> int:
    deep = Path(args.dir).expanduser().resolve()
    edir = deep / "enemies" if deep.name != "enemies" else deep
    if edir.name == "enemies":
        deep = edir.parent
    agg = du.load_json(edir / "enemy-system.json")
    cand = du.load_json(edir / "candidates.json")
    chapter = getattr(args, "chapter", None)
    actor = (getattr(args, "actor", "") or "").strip()
    enemies = agg.get("enemies") or []
    rows: List[Dict[str, Any]] = []
    if actor:
        for e in enemies:
            if e.get("name") == actor or actor in (e.get("aliases") or []):
                rows.append(e)
        for c in cand.get("candidates") or []:
            if c.get("name") == actor and not any(r.get("name") == actor for r in rows):
                rows.append(c)
    else:
        for e in enemies:
            fa = e.get("facets") or {}
            arc = fa.get("arc") or {}
            lo, hi = arc.get("active") or [e.get("first_appearance_chapter") or 0, 10**9]
            if chapter is None or int(lo or 0) <= chapter <= int(hi or 10**9):
                rows.append(e)
        if not rows:
            for c in cand.get("candidates") or []:
                f = c.get("facets") or {}
                lo, hi = (f.get("arc") or {}).get("active") or [c.get("first") or 0, c.get("last") or 10**9]
                if chapter is None or int(lo or 0) <= chapter <= int(hi or 10**9):
                    rows.append(c)
    if getattr(args, "json", False):
        print(json.dumps({"chapter": chapter, "actor": actor, "result": rows}, ensure_ascii=False, indent=2))
        return 0
    if not rows:
        print("未找到匹配的敌方/对抗单元（先跑 enemies scan / aggregate，或检查名称/章节）。")
        return 1
    for x in rows:
        f = x.get("facets") or {}
        print(f"■ {x.get('name')}（{x.get('type') or x.get('type_hint')} / {x.get('tier') or f.get('tier', '—')} / 置信 {x.get('confidence', '—')}）")
        print(f"  - 活跃区间：{(f.get('arc') or {}).get('active') or [x.get('first') or x.get('first_appearance_chapter'), x.get('last')]}")
        print(f"  - 独立目标：{x.get('core_motive') or (f.get('cause') or '待核')}")
        print(f"  - 威胁/手段：{'、'.join(str(v) for v in (x.get('threat') or f.get('threat') or x.get('methods') or [])) or '待核'}")
        print(f"  - 已知信息/误判：{json.dumps(f.get('knowledge_state') or '待核', ensure_ascii=False)}")
        print(f"  - 决策事件：{len(x.get('decision_episodes') or [])} 条；IQ：{(x.get('iq') or {}).get('score', '待审')}")
        print(f"  - 可用反制/弱点：{x.get('counterplay') or x.get('shared_weaknesses') or '待卡片补充'}")
    return 0


CHECK_KNOWN_CUES = ("不知道", "没想到", "忘了", "失算", "中计", "上当", "忽略", "无视", "轻敌", "大意")


def run_check(args: argparse.Namespace) -> int:
    deep = Path(args.dir).expanduser().resolve()
    edir = deep / "enemies" if deep.name != "enemies" else deep
    if edir.name == "enemies":
        deep = edir.parent
    draft_path = Path(args.draft).expanduser()
    if not draft_path.is_file():
        print(f"错误：找不到试稿：{draft_path}")
        return 2
    draft = draft_path.read_text(encoding="utf-8-sig")
    chapter = getattr(args, "chapter", None)
    agg = du.load_json(edir / "enemy-system.json")
    cand = du.load_json(edir / "candidates.json")
    enemies = (agg.get("enemies") or []) + (cand.get("candidates") or [])
    checks: List[Dict[str, Any]] = []
    for e in enemies:
        name = str(e.get("name") or "")
        aliases = [name] + [str(a) for a in (e.get("aliases") or []) if len(str(a)) >= 2]
        if not any(n in draft for n in aliases):
            continue
        fa = e.get("facets") or {}
        arc = fa.get("arc") or {}
        lo, hi = arc.get("active") or [e.get("first_appearance_chapter") or e.get("first") or 0, e.get("last") or 10**9]
        if chapter and lo and chapter < int(lo):
            checks.append({"module": "enemies", "severity": "warn", "actor": name,
                           "message": f"试稿在第{chapter}章使用「{name}」，但其首现/活跃区间从第{lo}章开始",
                           "advice": "核对是否提前登场；若是回忆/预告请在文中明确标注。"})
        if chapter and hi and int(hi) < chapter:
            checks.append({"module": "enemies", "severity": "info", "actor": name,
                           "message": f"「{name}」活跃区间止于第{hi}章，试稿设为第{chapter}章",
                           "advice": "若已退场/被替代，确认是否为回忆、残魂或新阶段复活。"})
        # 决策链提醒：试稿让敌方“突然没想到/不知道”但卡里记录了已知信息
        ks = fa.get("knowledge_state") or {}
        if (ks.get("enemy_knows") and ks.get("enemy_knows") != "待核") and any(cue in draft for cue in CHECK_KNOWN_CUES):
            checks.append({"module": "enemies", "severity": "info", "actor": name,
                           "message": f"试稿出现「{name}」并伴随“不知道/没想到/轻敌”类表述；卡内记录其已知信息：{ks.get('enemy_knows')}",
                           "advice": "过降智三问：他当时知道吗？有更优约束吗？是否只是打脸类型功能？"})
    if getattr(args, "json", False):
        print(json.dumps({"draft": str(draft_path), "chapter": chapter, "checks": checks}, ensure_ascii=False, indent=2))
    else:
        if not checks:
            print("[OK] enemies check：未发现章节区间/信息集层面的明显冲突线索。")
        for c in checks:
            print(f"[{c['severity']}] {c['actor']}：{c['message']}\n  建议：{c['advice']}")
    if getattr(args, "strict", False) and any(c["severity"] == "warn" for c in checks):
        return 2
    return 0