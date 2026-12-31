#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
world_atlas.py — 世界地图与势力资料（v3.2）

功能：
  scan  全书扫描主要地域、势力、关系/边界、地图场景（地形/气候/氛围/地标/秘境/密室/宝藏/禁地/剧情关联），
        输出 JSON + MD + HTML + 一页版 + 人工卡模板 + 提示词。

边界：
  - 自动层只做名称/后缀/上下文线索，不是设定定论；所有条目都带原文证据。
  - 信息不足的字段明确写「原文未提及」；按名称后缀等推断的类别标注「推测」；人工卡可覆盖/补充并标「人工确认」。
  - 不编造势力驻地、架构、核心人物、敌友关系、边界、地形气候或剧情；没读到就留「原文未提及」。
"""
from __future__ import annotations

import argparse
import datetime as _dt
import html as html_lib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import book_scan as bs
import enemy_audit as ea
import compass_map as cm
import config_loader as cfg

VERSION = "3.3"
DISCLAIMER = (
    "世界地图与势力资料自动层基于名称后缀、上下文关键词与同句共现：地域/势力类别多为名称后缀推测，"
    "驻地、架构、核心人物、敌友关系、边界、地形气候氛围、秘境/密室/宝藏/禁地等字段只摘录原文有证据的句子；"
    "没有命中就明确标「原文未提及」，不补设定。自动结果必须回原文复核并用人工卡确认。"
)

FIELD_MISSING = "原文未提及"
FIELD_INFER = "推测"
FIELD_SRC = "原文线索"
FIELD_MANUAL = "人工确认"

# ------------------------- 词表 -------------------------
_WT = cfg.load_asset("world-taxonomy.json", {}) or {}

PLACE_SUFFIXES = list(_WT.get("place_suffixes") or [])
PLACE_SUFFIX_RE = re.compile("(" + "|".join(re.escape(x) for x in sorted(PLACE_SUFFIXES, key=len, reverse=True)) + ")$")
PLACE_STOP = set(_WT.get("place_stop") or [])
PLACE_CATEGORY = {k: set(v) for k, v in (_WT.get("place_category") or {}).items()}

FACTION_SINGLE_SUFFIXES = list(_WT.get("faction_single_suffixes") or [])
FACTION_LONG_SUFFIXES = list(_WT.get("faction_long_suffixes") or [])
FACTION_SINGLE_RE = re.compile("(" + "|".join(re.escape(x) for x in sorted(FACTION_SINGLE_SUFFIXES, key=len, reverse=True)) + ")$")
FACTION_LONG_RE = re.compile("(" + "|".join(re.escape(x) for x in sorted(FACTION_LONG_SUFFIXES, key=len, reverse=True)) + ")$")
FACTION_STOP = set(_WT.get("faction_stop") or [])
BAD_SUBSTR = set(_WT.get("bad_substr") or [])
BAD_NAME_PARTS = tuple(_WT.get("bad_name_parts") or [])
FACTION_BAD_PARTS = tuple(_WT.get("faction_bad_parts") or [])
FACTION_BAD_SUBSTR = set(_WT.get("faction_bad_substr") or [])
FACTION_EXTRA_STOP = set(_WT.get("faction_extra_stop") or [])
COMMON_SURNAMES = set(_WT.get("common_surnames") or [])
GENERIC_PLACE_PREFIX_STOP = set(_WT.get("generic_place_prefix_stop") or [])
PREFIX_BAD_START = set(_WT.get("prefix_bad_start") or "")
STRIP_LEADING = list(_WT.get("strip_leading") or [])
PLACE_HINTS = set(_WT.get("place_hints") or [])
FACTION_HINTS = set(_WT.get("faction_hints") or [])
PLACE_FIELD_CUES: Dict[str, List[str]] = dict(_WT.get("place_field_cues") or {})
FACTION_FIELD_CUES: Dict[str, List[str]] = dict(_WT.get("faction_field_cues") or {})
ROLE_WORDS = list(_WT.get("role_words") or [])
ROLE_RE = re.compile("|".join(re.escape(w) for w in sorted(ROLE_WORDS, key=len, reverse=True)))
REL_CUES: Dict[str, List[str]] = dict(_WT.get("rel_cues") or {})
PLACE_SUSPECT_SUFFIXES = set(_WT.get("place_suspect_suffixes") or [])
EXTRA_PLACE_2CHAR = set(_WT.get("extra_place_2char") or [])
PLACE_SUSPECT_WHITELIST: set = set(_WT.get("place_suspect_whitelist") or [])
FACTION_EXACT_WHITELIST: set = set(_WT.get("faction_exact_whitelist") or [])
PLACE_BAD_PREFIX_START = set("而但也却并且又还就才都只很太更最被把给让从到对于与和及或但所因如若虽且即则便仍竟曾已将正刚先再越真比座方俩刻返抵夺攻么等主率支数")
FACTION_BAD_PREFIX_START = set("而但也却并且又还就才都只很太更最被把给让从到对于与和及或但所因如若虽且即则便仍竟曾已将正刚先再越真比座过副无俩刻率数支")
MODAL_PREFIX = {
    "难免", "偶尔", "依然", "仍然", "总会", "不会", "就会", "才会", "只是", "可能", "怎么", "什么",
    "哪里", "这里", "那里", "肯定", "必然", "应该", "也许", "大概", "或许", "已经", "曾经", "正在",
    "马上", "立刻", "立即", "突然", "忽然", "果然", "居然", "竟然", "当然", "确实", "其实", "本来",
    "原来", "从来", "向来", "一直", "始终", "总是", "老是", "常常", "经常", "有时", "有时候",
    "不免", "怎能", "岂能", "依旧", "必定", "一定", "应当", "将要", "顿时", "渐渐", "慢慢", "往往",
    "恐怕", "概率", "甚至", "化身", "说不定", "搞不好", "大约", "互相",
}
HONORIFIC_PREFIX = {"本尊", "师尊", "徒儿", "弟子", "诸位", "各位", "大家", "长老", "宗主", "掌门", "老祖", "老祖宗", "修士", "大部队"}


def apply_book_lexicon(target: Path | str) -> Dict[str, Any]:
    """把当前项目的单书词表叠加到本模块（幂等；仅影响当前进程）。"""
    lx = cfg.load_book_lexicon(target)
    extra_places = set(lx.get("extra_places") or []) | set(lx.get("whitelist") or [])
    extra_factions = set(lx.get("extra_factions") or []) | set(lx.get("whitelist") or [])
    PLACE_SUSPECT_WHITELIST.update(extra_places)
    FACTION_EXACT_WHITELIST.update(extra_factions)
    PLACE_STOP.update(lx.get("blacklist") or [])
    FACTION_STOP.update(lx.get("blacklist") or [])
    return lx


REL_RES = {k: re.compile("|".join(re.escape(w) for w in sorted(set(v), key=len, reverse=True))) for k, v in REL_CUES.items()}
ROLE_RE_COMPILED = ROLE_RE
PLACE_FIELD_RES = {k: re.compile("|".join(re.escape(w) for w in sorted(set(v), key=len, reverse=True))) for k, v in PLACE_FIELD_CUES.items()}
FACTION_FIELD_RES = {k: re.compile("|".join(re.escape(w) for w in sorted(set(v), key=len, reverse=True))) for k, v in FACTION_FIELD_CUES.items()}
TERRAIN_SUFFIX_SET = PLACE_CATEGORY.get("自然地形", set())
SPECIAL_SUFFIX_SET = PLACE_CATEGORY.get("特殊空间/秘境", set())
ADMIN_SUFFIX_SET = PLACE_CATEGORY.get("地域/行政区", set()) | PLACE_CATEGORY.get("城池/聚落", set())
BUILDING_SUFFIX_SET = PLACE_CATEGORY.get("建筑/据点", set())


def _now() -> str:
    return _dt.datetime.now().astimezone().isoformat(timespec="seconds")


def _trim(text: str, n: int = 80) -> str:
    s = re.sub(r"\s+", " ", (text or "")).strip()
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def _esc(v: Any) -> str:
    return html_lib.escape("" if v is None else str(v))


def _to_int(v: Any, default: int = 0) -> int:
    try:
        return int(v)
    except Exception:
        return default


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _split_names(raw: str) -> List[str]:
    return [x.strip() for x in re.split(r"[,，;；\s]+", raw or "") if x.strip()]


def _split_sentences(text: str) -> List[str]:
    text = text or ""
    out: List[str] = []
    buf: List[str] = []
    depth = 0
    opens = "“「『\""
    closes = "”」』\""
    for ch in text:
        if ch == "\r":
            continue
        buf.append(ch)
        if ch in opens:
            depth += 1
        elif ch in closes and depth > 0:
            depth -= 1
        if (ch in "。！？!?；;\n" and depth == 0) or ch == "\n":
            s = "".join(buf).strip()
            if s:
                out.append(s)
            buf = []
    s = "".join(buf).strip()
    if s:
        out.append(s)
    return out


def _strip_leading(s: str) -> str:
    changed = True
    while changed and len(s) > 2:
        changed = False
        for p in STRIP_LEADING:
            if s.startswith(p) and len(s) - len(p) >= 2:
                s = s[len(p):]
                changed = True
                break
    return s


def _bad_prefix(prefix: str) -> bool:
    return any(ch in BAD_SUBSTR for ch in prefix)




def clean_place_candidate(raw: str, surname_chars: Optional[set] = None) -> str:
    m = PLACE_SUFFIX_RE.search(raw or "")
    if not m:
        return ""
    suf = m.group(1)
    prefix = raw[: -len(suf)]
    if len(prefix) < 1 or len(prefix) + len(suf) > 8:
        return ""
    if not re.fullmatch(r"[\u4e00-\u9fffA-Za-z0-9]+", prefix):
        return ""
    if prefix[0] in PREFIX_BAD_START or any(ch in BAD_SUBSTR for ch in prefix) or any(ch in "栋座间幢排群片条台部张把支根棵朵颗粒块件套双对副扇" for ch in prefix):
        return ""
    name = prefix + suf
    if name in PLACE_STOP or any(w in name for w in BAD_NAME_PARTS):
        return ""
    # 成语/诗句/短语断片（济沧海/似银河/川归海/然大家/谷少谷/以月影宗）
    if name[0] in "以然起" or re.search(r"(?:沧海|银河|归海|大家|少谷|少宗|少门)$", name):
        return ""
    # 叠字尾（灵犀谷谷/剑阁阁）和前字以数字/量词开头的伪名（三名剑阁）直接丢弃
    if prefix.endswith(suf):
        return ""
    if prefix[0] in "一二两三四五六七八九十百千万几半名位众各某该此那这":
        return ""
    if prefix.startswith("而") or prefix[0] in PLACE_BAD_PREFIX_START:
        return ""
    if len(prefix) == 2 and prefix.endswith("色"):
        return ""
    if prefix.endswith(("宗", "门", "派", "阁", "殿", "宫", "谷", "族", "会", "帮", "教")) and not prefix.endswith(suf):
        return ""
    if len(name) < 2:
        return ""
    # 两字短名容易误报（重楼/木塔/大山），仅保留白名单
    if len(name) == 2 and name not in PLACE_SUSPECT_WHITELIST and name not in EXTRA_PLACE_2CHAR:
        return ""
    # 建筑/据点类前缀至少两个字（一栋别墅/木塔/重楼直接丢弃）
    if suf in ("院", "府", "庄", "宫", "殿", "阁", "楼", "寺", "庙", "观", "山庄", "会所", "别墅", "别院", "机场", "车站", "酒店", "诊所", "药厂",
               "制药厂", "公司", "集团", "医院", "学校", "有限公司", "坊", "街", "路", "桥") and len(prefix) < 2:
        return ""
    if suf in ("院", "府", "庄", "宫", "殿", "阁", "楼", "寺", "庙", "观", "山庄", "会所", "别墅") and len(name) <= 2:
        return ""
    if surname_chars and suf in PLACE_SUSPECT_SUFFIXES and len(name) <= 4 and name not in PLACE_SUSPECT_WHITELIST:
        if name[0] in surname_chars:
            return ""
    return name


def clean_faction_candidate(raw: str, is_long: bool = False) -> str:
    if not raw:
        return ""
    m = (FACTION_LONG_RE if is_long else FACTION_SINGLE_RE).search(raw)
    if not m:
        return ""
    suf = m.group(1)
    if raw in FACTION_EXACT_WHITELIST:
        return raw
    prefix = raw[: -len(suf)]
    if not prefix:
        return ""
    if not re.fullmatch(r"[\u4e00-\u9fffA-Za-z0-9]+", prefix):
        return ""
    if is_long and len(prefix) < 2:
        return ""
    if prefix[0] in PREFIX_BAD_START or any(ch in BAD_SUBSTR for ch in prefix) or any(ch in FACTION_BAD_SUBSTR for ch in prefix):
        return ""
    name = prefix + suf
    if len(name) < 2 or len(name) > 12 or name in FACTION_STOP or name in ea.FACTION_STOP or name in FACTION_EXTRA_STOP:
        return ""
    if name[0] in "以然起" or re.search(r"(?:沧海|银河|归海|大家|少谷|少宗|少门)$", name):
        return ""
    if prefix[0] in FACTION_BAD_PREFIX_START:
        return ""
    # “本尊会/师尊教/诸位宗/难免会/好好教”等称谓或情态/叠词碎片不是势力
    if prefix in HONORIFIC_PREFIX or prefix in MODAL_PREFIX:
        return ""
    if suf in ("会", "帮", "教", "派", "盟", "宗", "族", "门") and re.fullmatch(r"(.)\1", prefix):
        return ""
    if suf == "宗" and prefix in HONORIFIC_PREFIX:
        return ""
    # 叠字尾（刀宗宗/剑阁阁）与过长“会/盟”类伪名（长风破浪会）过滤
    if prefix.endswith(suf):
        return ""
    if prefix[0] in "一二两三四五六七八九十百千万几半名位众各某该此那这":
        return ""
    if suf in ("会", "盟", "帮", "派", "教") and len(prefix) > 2:
        return ""
    if suf == "会" and any(ch in "便就才都也还总却" for ch in prefix):
        return ""
    # “难免会/偶尔会/不会/就会…”这类情态短语不是帮会
    if suf == "会" and prefix in {
        "难免", "偶尔", "总会", "不会", "就会", "才会", "只是", "可能", "怎么", "什么",
        "哪里", "这里", "那里", "肯定", "必然", "应该", "也许", "大概", "或许", "已经",
        "曾经", "正在", "马上", "立刻", "立即", "突然", "忽然", "果然", "居然", "竟然",
        "当然", "确实", "其实", "本来", "原来", "从来", "向来", "一直", "始终", "总是",
        "老是", "常常", "经常", "有时", "有时候", "难免", "不免", "怎能", "岂能",
    }:
        return ""
    if suf in ("族", "家族") and prefix in {"大家", "国家", "民族", "世家", "家族", "诸位", "各位", "所有", "整个", "这个", "那个", "一个"}:
        return ""
    if suf == "门" and prefix.endswith(("塔", "楼", "阁", "殿", "宫", "城", "山", "院", "府", "庄", "寺", "庙", "观", "桥", "街", "路", "司", "局", "部", "所")):
        return ""
    if suf == "军" and prefix.endswith(("族大", "人大", "妖魔大", "鬼大", "神大", "仙大")):
        return ""
    # 结尾“所/帮/会”等需有组织语义，过滤“剑气所/目光所/鼓腮帮”这类动作片段
    if suf == "所" and prefix not in {"研究", "事务", "派出", "卫生", "诊疗", "看守", "拘留", "招待", "办事", "税务", "工商", "邮电", "供电", "供水", "天机"}:
        return ""
    if suf == "帮" and len(prefix) == 2 and prefix[0] in "鼓拍挥摇摆哭笑喊叫吃喝呼吸":
        return ""
    if prefix in {"宗主", "掌门", "长老", "弟子", "城主", "家主", "峰主", "谷主", "阁主", "殿主", "堂主", "护法", "执事"}:
        return ""
    if name in FACTION_EXACT_WHITELIST:
        return name
    if any(w in name for w in FACTION_BAD_PARTS):
        return ""
    if not is_long:
        if suf in ("会", "门", "帮", "教", "宗", "派", "谷", "阁", "殿", "宫", "盟", "堂", "庄", "府", "寺", "家", "族"):
            if len(prefix) < 2 or len(name) < 3:
                return ""
        if suf == "家" and len(prefix) > 2:
            return ""
        if suf == "家" and prefix.startswith("老"):
            return ""
        if suf in ("军", "局", "队", "所") and len(name) < 3:
            return ""
        if suf == "门" and any(x in name for x in ("大门", "小门", "院门", "校门", "店门", "房门", "车门", "城门", "山门", "内门", "外门",
                                                   "门口", "后门", "前门", "侧门", "正门", "铁门", "木门", "客厅", "卧室", "厨房",
                                                   "厕所", "浴室", "阳台", "书房", "办公室", "电梯", "楼梯", "包间", "房间", "仓库")):
            return ""
        if suf == "会":
            if name.endswith(("大会", "小会", "晚会", "年会", "峰会", "舞会", "宴会", "机会", "误会", "约会", "开会", "散会", "例会", "展会",
                              "灯会", "庙会", "聚会", "酒会", "茶会", "发布会", "拍卖会", "交流会", "升仙会", "仙大会")):
                return ""
            if prefix.endswith(("大", "小", "晚", "年", "峰", "舞", "宴", "机", "误", "约", "开", "散", "例", "展", "灯", "庙", "聚", "酒", "茶",
                                "布", "流", "升")):
                return ""
    else:
        if len(name) < 3:
            return ""
        if name in ("有限公司", "股份有限公司", "公司", "集团", "政府", "组织", "联盟", "协会", "商会", "医院", "学校", "大学", "学院", "法院", "派出所", "警探局", "公安局", "警察局", "军团", "考古队", "警探队"):
            return ""
    for bad in ("我们", "你们", "他们", "她们", "这个", "那个", "一个", "这家", "那家", "回去", "出来", "起来", "下来", "上来", "社会", "现代"):
        if bad in name:
            return ""
    return name


def _lookback_extract(text: str, suffix_re: re.Pattern, max_prefix: int, validator) -> List[str]:
    """在文本中找后缀，向左回看 1..max_prefix 字（遇标点/坏字缩短），取最长合法前缀。"""
    out: List[str] = []
    for m in suffix_re.finditer(text):
        suf = m.group(0)
        start = m.start()
        best = ""
        for L in range(min(max_prefix, start), 0, -1):
            prefix = text[start - L:start]
            if any(p in prefix for p in "，。！？；：、\n\r\t “”‘’\"「」『』()（）[]【】"):
                continue
            cand = prefix + suf
            name = validator(cand)
            if name:
                best = name
                break
        if best:
            out.append(best)
    return out


def _category_of_place(name: str) -> Tuple[str, str]:
    m = PLACE_SUFFIX_RE.search(name)
    suf = m.group(1) if m else ""
    for cat, sufs in PLACE_CATEGORY.items():
        if suf in sufs:
            return cat, suf
    return "其他地点", suf


def _category_of_faction(name: str, suf: str) -> str:
    if suf in ("家族", "世家", "家", "族"):
        return "家族/族群"
    if suf in ("宗", "宗门", "门", "派", "教", "谷", "寺", "宫", "阁", "殿", "盟", "堂"):
        return "宗门/教派"
    if suf in ("帮", "会"):
        return "帮派/会社"
    if suf in ("公司", "有限公司", "股份有限公司", "集团", "药业", "制药厂", "制药"):
        return "公司/企业"
    if suf in ("医院", "学校", "大学", "学院", "法院", "派出所", "警探局", "公安局", "警察局", "军团", "考古队", "警探队", "协会", "商会", "联盟", "政府", "组织"):
        return "官方/公共组织"
    if suf == "庄" or suf == "府":
        return "家族/势力据点"
    return "其他势力"


def _load_characters(path_hint: str, out_dir: Path) -> List[Dict[str, Any]]:
    cands = []
    if path_hint:
        cands.append(Path(path_hint).expanduser())
    cands.append(out_dir / "characters" / "characters.json")
    for p in cands:
        if p.is_file():
            try:
                d = _load_json(p)
                chars = d.get("characters") if isinstance(d, dict) else None
                if isinstance(chars, list):
                    return [c for c in chars if isinstance(c, dict) and c.get("name")]
            except Exception:
                pass
    return []


def _load_cards(cards_arg: str, out_dir: Path) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    files: List[Path] = []
    wdir = out_dir / "world"
    if cards_arg:
        p = Path(cards_arg).expanduser()
        if not p.exists():
            raise FileNotFoundError(f"找不到人工卡：{p}")
        if p.is_dir():
            files = sorted(p.glob("*.json"))
        elif p.is_file():
            files = [p]
    else:
        if (wdir / "cards.json").exists():
            files.append(wdir / "cards.json")
        if (wdir / "cards").is_dir():
            files.extend(sorted((wdir / "cards").glob("*.json")))
    raw: List[Any] = []
    for f in files:
        data = _load_json(f)
        if isinstance(data, dict) and isinstance(data.get("cards"), list):
            raw.extend(data["cards"])
        elif isinstance(data, list):
            raw.extend(data)
        else:
            raw.append(data)
    valid, invalid = [], []
    need_any = ("world_layers", "places", "factions", "relations", "map_scenes")
    for i, c in enumerate(raw):
        if not isinstance(c, dict):
            invalid.append({"index": i, "errors": ["不是 JSON 对象"]})
            continue
        errs = []
        if not isinstance(c.get("title"), str) or not c.get("title", "").strip():
            errs.append("缺少 title")
        if not any(k in c and c[k] for k in need_any):
            errs.append("至少需要 world_layers/places/factions/relations/map_scenes 之一")
        if errs:
            invalid.append({"index": i, "title": c.get("title", ""), "errors": errs})
        else:
            valid.append(c)
    return valid, invalid


def _new_field(status: str = FIELD_MISSING, value: Any = None, evidence: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    return {"status": status, "value": value if value is not None else [], "evidence": evidence or []}


def _has_value(v: Any) -> bool:
    return bool(v) if not isinstance(v, str) else bool(v.strip())


def _merge_manual_field(target: Dict[str, Any], k: str, source: Any) -> Dict[str, Any]:
    """人工卡字段：允许字符串/数组/对象；空值不覆盖自动层。"""
    if source is None:
        return target
    if isinstance(source, str):
        val = source.strip()
        if not val:
            return target
        target["value"] = val
        target["status"] = FIELD_MANUAL
        return target
    if isinstance(source, list):
        vals = [x for x in source if x not in (None, "")]
        if vals:
            target["value"] = vals
            target["status"] = FIELD_MANUAL
        return target
    if isinstance(source, dict):
        if "value" in source:
            target["value"] = source.get("value")
            target["status"] = source.get("status") or FIELD_MANUAL
        if isinstance(source.get("evidence"), list):
            target["evidence"] = source["evidence"] + list(target.get("evidence") or [])
            target["evidence"] = target["evidence"][:8]
        return target
    return target


# ------------------------- 主分析 -------------------------
def analyze(source: str, book_map_path: str, out_dir: Path, characters_arg: str = "",
            places_arg: str = "", factions_arg: str = "", cards_arg: str = "",
            exclude_arg: str = "") -> Dict[str, Any]:
    if not Path(source).exists():
        raise FileNotFoundError(f"找不到对标文件或目录：{source}")
    apply_book_lexicon(out_dir)
    bm: Dict[str, Any] = {}
    if book_map_path:
        bmp = Path(book_map_path).expanduser()
        if not bmp.exists():
            raise FileNotFoundError(f"找不到 book-map.json：{bmp}")
        bm = _load_json(bmp)
    files, raw_chapters = bs.load_book([source])
    chapters: List[Dict[str, Any]] = []
    for i, ch in enumerate(raw_chapters, 1):
        no = _to_int(ch.get("chapter_no"), 0) or i
        chapters.append({"chapter_no": no, "seq_no": i, "title": ch.get("title") or f"第{no}章", "text": ch.get("text") or ""})
    chapters.sort(key=lambda x: (x["chapter_no"], x["seq_no"]))
    if not chapters:
        raise ValueError("没有读到任何章节，请检查源文件")
    n_ch = len(chapters)
    total_chars = sum(len(re.sub(r"\s+", "", c["text"])) for c in chapters)

    chars = _load_characters(characters_arg, out_dir)
    char_names = sorted({c["name"] for c in chars if isinstance(c.get("name"), str) and len(c["name"]) >= 2}, key=len, reverse=True)
    char_name_set = set(char_names)
    # 角色名过滤：避免把“沈万林/赵峰/洛少峰”等当地点或势力
    def _is_person_noise(name: str) -> bool:
        if name in char_name_set:
            return True
        for cn in char_names:
            if len(cn) >= 2 and cn in name and cn != name:
                return True
        # “清然会”这类由三字人名尾两字 + 势力后缀拼出的碎片
        if len(name) <= 4:
            for cn in char_names:
                if len(cn) >= 3 and name.startswith(cn[-2:]):
                    return True
        return False

    exclude = set(_split_names(exclude_arg))
    text_by_ch: List[Tuple[int, str, str]] = [(c["chapter_no"], c["title"], c["text"]) for c in chapters]
    all_text = "\n".join(t for _, _, t in text_by_ch)

    surname_chars = {c[0] for c in char_names if len(c) >= 2} | COMMON_SURNAMES

    # ---- 地点候选（非锚定后缀在整个正文中回看） ----
    place_suffix_re = re.compile("|".join(re.escape(s) for s in sorted(PLACE_SUFFIXES, key=len, reverse=True)))
    person_all = set(char_names) | set(exclude)

    def _drop_person(name: str) -> bool:
        if name in person_all or _is_person_noise(name):
            return True
        return any(p != name and p.endswith(name) and len(p) - len(name) <= 2 for p in person_all)

    place_occ: Counter = Counter()
    place_chapters: Dict[str, set] = defaultdict(set)
    place_title: Dict[str, str] = {}
    for no, title, text in text_by_ch:
        hits = _lookback_extract(text, place_suffix_re, 5, lambda x: clean_place_candidate(x, surname_chars))
        for nm in hits:
            if len(nm) > 8:
                continue
            place_occ[nm] += 1
            place_chapters[nm].add(no)
            place_title.setdefault(nm, title)
    for name in _split_names(places_arg):
        if name:
            place_occ[name] = sum(t.count(name) for _, _, t in text_by_ch)
            place_chapters[name] = {no for no, _, t in text_by_ch if name in t}
            place_title.setdefault(name, "")
    seed_places = set(_split_names(places_arg))
    place_occ = Counter({k: v for k, v in place_occ.items() if v > 0 and k not in exclude and (not _drop_person(k) or k in seed_places)})
    place_counts = place_occ
    place_first = {k: min(v) for k, v in place_chapters.items() if v}
    place_last = {k: max(v) for k, v in place_chapters.items() if v}
    place_candidates = [(k, v) for k, v in place_counts.items() if v >= 2 or k in seed_places]
    place_candidates.sort(key=lambda kv: (-kv[1], kv[0]))
    place_candidates = [(k, v) for i, (k, v) in enumerate(place_candidates) if i < 65 or k in seed_places]
    place_names = [k for k, _ in place_candidates]

    # ---- 势力候选（非锚定后缀在整个正文中回看） ----
    single_suffix_re = re.compile("|".join(re.escape(s) for s in sorted(FACTION_SINGLE_SUFFIXES, key=len, reverse=True)))
    long_suffix_re = re.compile("|".join(re.escape(s) for s in sorted(FACTION_LONG_SUFFIXES, key=len, reverse=True)))
    fac_occ: Counter = Counter()
    fac_chapters: Dict[str, set] = defaultdict(set)
    fac_title: Dict[str, str] = {}
    for no, title, text in text_by_ch:
        hits = _lookback_extract(text, single_suffix_re, 5, lambda x: clean_faction_candidate(x, False))
        hits += _lookback_extract(text, long_suffix_re, 6, lambda x: clean_faction_candidate(x, True))
        for nm in hits:
            fac_occ[nm] += 1
            fac_chapters[nm].add(no)
            fac_title.setdefault(nm, title)
    for name in _split_names(factions_arg):
        if name:
            fac_occ[name] = sum(t.count(name) for _, _, t in text_by_ch)
            fac_chapters[name] = {no for no, _, t in text_by_ch if name in t}
            fac_title.setdefault(name, "")
    seed_factions = set(_split_names(factions_arg))

    def _possessive_noise(name: str) -> bool:
        # 某角色名字/小名 + 家，不算势力
        if name.endswith("家") and 2 <= len(name) <= 5:
            pref = name[:-1]
            if len(pref) >= 2:
                for cn in char_names:
                    if cn == pref or cn.endswith(pref) or pref.endswith(cn):
                        return True
        return False

    fac_occ = Counter({k: v for k, v in fac_occ.items() if v > 0 and k not in exclude and (not _drop_person(k) or k in seed_factions) and (not _possessive_noise(k) or k in seed_factions)})
    fac_counts = fac_occ
    # 别名归并：X家/ X家族 同时存在时合并为 X家族（X家计数包含 X家族）
    for nm in list(fac_counts.keys()):
        if nm.endswith("家") and nm != "家" and (nm + "族") in fac_counts:
            fac_counts[nm + "族"] = max(fac_counts[nm + "族"], fac_counts[nm])
            fac_counts.pop(nm, None)
            fac_chapters[nm + "族"] = fac_chapters.get(nm + "族", set()) | fac_chapters.get(nm, set())
            fac_title.setdefault(nm + "族", fac_title.get(nm, ""))
    # 去掉被更长候选包含且计数接近的截断名
    for nm in list(fac_counts.keys()):
        for longer, lc in fac_counts.items():
            if longer != nm and longer.endswith(nm) and lc >= fac_counts[nm] * 0.9:
                fac_counts.pop(nm, None)
                break
    fac_first = {k: (min(v) if v else None) for k, v in fac_chapters.items() if k in fac_counts}
    fac_last = {k: (max(v) if v else None) for k, v in fac_chapters.items() if k in fac_counts}
    fac_suffix: Dict[str, str] = {}
    for nm in fac_counts:
        mm = FACTION_LONG_RE.search(nm) or FACTION_SINGLE_RE.search(nm)
        fac_suffix[nm] = mm.group(1) if mm else ""
    bad_fac = {"现代社会", "拍卖会", "升仙大会", "交流会", "宴会", "舞会", "夜总会", "机会", "误会", "大会", "小会", "峰会", "晚会", "年会",
               "例会", "开会", "散会", "约会", "见面", "会面", "学会", "工会", "协会", "商会", "总会", "家族", "宗门", "门派", "帮派",
               "世家", "宗族", "族人", "族长", "会长", "门主", "宗主", "家主", "堂主", "殿主", "宫主", "教主", "谷主", "寺里", "庙里",
               "宫里", "殿里", "堂里", "府里", "庄里", "阁里", "会里", "派里", "族里", "家里", "医院", "学校", "公司", "集团", "政府",
               "组织", "联盟", "协会", "商会", "军团", "考古队", "警探队", "公安局", "警察局", "法院", "派出所", "董事会",
               "药公司", "大医院", "全院", "总院", "分院", "县医院", "市医院", "省医院"}
    fac_candidates = [(k, v) for k, v in fac_counts.items() if (v >= 3 or k in seed_factions) and (k not in bad_fac or k in seed_factions)]
    fac_candidates.sort(key=lambda kv: (-kv[1], kv[0]))
    fac_candidates = [(k, v) for i, (k, v) in enumerate(fac_candidates) if i < 50 or k in seed_factions]
    fac_names = [k for k, _ in fac_candidates]

    # ---- 实体集合 ----
    all_places_set = set(place_names)
    all_facs_set = set(fac_names)
    entity_names = sorted(all_places_set | all_facs_set, key=len, reverse=True)

    # 预构建证据字段
    place_fields: Dict[str, Dict[str, Dict[str, Any]]] = {
        n: {k: _new_field() for k in PLACE_FIELD_CUES} for n in place_names
    }
    place_general_ev: Dict[str, List[Dict[str, Any]]] = {n: [] for n in place_names}
    fac_fields: Dict[str, Dict[str, Dict[str, Any]]] = {
        n: {k: _new_field() for k in FACTION_FIELD_CUES} for n in fac_names
    }
    fac_general_ev: Dict[str, List[Dict[str, Any]]] = {n: [] for n in fac_names}
    fac_roles: Dict[str, Counter] = {n: Counter() for n in fac_names}
    fac_role_ev: Dict[str, List[Dict[str, Any]]] = {n: [] for n in fac_names}
    fac_people: Dict[str, Dict[str, Dict[str, Any]]] = {n: {} for n in fac_names}
    place_people: Dict[str, Dict[str, Dict[str, Any]]] = {n: {} for n in place_names}

    rel_map: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
    boundary_ev: List[Dict[str, Any]] = []
    scene_ev: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    chapter_entities: Dict[int, set] = defaultdict(set)

    def add_ev(lst: List[Dict[str, Any]], ch_no: int, title: str, sent: str, cue: str = "", max_n: int = 4) -> None:
        if len(lst) >= max_n:
            return
        if any(e.get("chapter") == ch_no and e.get("quote") == _trim(sent, 84) for e in lst):
            return
        lst.append({"chapter": ch_no, "title": title, "quote": _trim(sent, 84), "cue": cue})

    def add_field_ev(field: Dict[str, Any], ch_no: int, title: str, sent: str, cue: str, max_n: int = 4) -> None:
        if field["status"] == FIELD_MISSING:
            field["status"] = FIELD_SRC
            field["value"] = []
        ev = field["evidence"]
        if len(ev) >= max_n:
            return
        q = _trim(sent, 84)
        if any(e.get("chapter") == ch_no and e.get("quote") == q for e in ev):
            return
        ev.append({"chapter": ch_no, "title": title, "quote": q, "cue": cue})
        if cue and cue not in field["value"]:
            field["value"].append(cue)
            field["value"] = field["value"][:10]

    # 需要扫描的章节：实体出现过的章节；全书同一遍按章节扫描
    for ch in chapters:
        no, title, text = ch["chapter_no"], ch["title"], ch["text"]
        present = [n for n in entity_names if n in text]
        if not present:
            continue
        chapter_entities[no] = set(present)
        sents = _split_sentences(text)
        for sent in sents:
            here = [n for n in present if n in sent]
            if not here:
                continue
            # 地点字段
            for n in here:
                if n in place_fields:
                    add_ev(place_general_ev[n], no, title, sent, "", 4)
                    for fk, rx in PLACE_FIELD_RES.items():
                        m = rx.search(sent)
                        if m:
                            add_field_ev(place_fields[n][fk], no, title, sent, m.group(0), 4)
                    for cn in char_names:
                        if cn in sent:
                            p = place_people[n].setdefault(cn, {"name": cn, "mentions": 0, "evidence": []})
                            p["mentions"] += 1
                            if len(p["evidence"]) < 2:
                                p["evidence"].append({"chapter": no, "quote": _trim(sent, 72)})
                if n in fac_fields:
                    add_ev(fac_general_ev[n], no, title, sent, "", 4)
                    for fk, rx in FACTION_FIELD_RES.items():
                        m = rx.search(sent)
                        if m:
                            add_field_ev(fac_fields[n][fk], no, title, sent, m.group(0), 4)
                    for rm in ROLE_RE_COMPILED.finditer(sent):
                        fac_roles[n][rm.group(0)] += 1
                        if len(fac_role_ev[n]) < 6:
                            add_ev(fac_role_ev[n], no, title, sent, rm.group(0), 6)
                    for cn in char_names:
                        if cn in sent:
                            p = fac_people[n].setdefault(cn, {"name": cn, "mentions": 0, "evidence": [], "roles": Counter()})
                            p["mentions"] += 1
                            if len(p["evidence"]) < 2:
                                p["evidence"].append({"chapter": no, "quote": _trim(sent, 72)})
                            # 同句角色线索
                            for rm in ROLE_RE_COMPILED.finditer(sent):
                                p["roles"][rm.group(0)] += 1
            # 关系（两个实体同句 + 关系线索）
            if len(here) >= 2:
                for rtype, rx in REL_RES.items():
                    m = rx.search(sent)
                    if not m:
                        continue
                    cue = m.group(0)
                    pairs = []
                    for i in range(len(here)):
                        for j in range(i + 1, len(here)):
                            pairs.append((here[i], here[j]))
                    for a, b in pairs:
                        # 从属方向：A 属于 B 时按句中先后近似；其余按名称排序去重
                        if rtype == "从属/归属":
                            key = (a, b, rtype)
                        else:
                            x, y = sorted((a, b))
                            key = (x, y, rtype)
                        rec = rel_map.get(key)
                        if not rec:
                            rec = {"source": key[0], "target": key[1], "type": rtype, "count": 0, "evidence": [], "chapters": []}
                            rel_map[key] = rec
                        rec["count"] += 1
                        if no not in rec["chapters"]:
                            rec["chapters"].append(no)
                        if len(rec["evidence"]) < 2:
                            q = _trim(sent, 84)
                            if not any(e.get("chapter") == no and e.get("quote") == q for e in rec["evidence"]):
                                rec["evidence"].append({"chapter": no, "title": title, "quote": q, "cue": cue})
                        if rtype == "邻近/边界" and len(boundary_ev) < 30:
                            boundary_ev.append({"chapter": no, "quote": _trim(sent, 84), "cue": cue, "entities": [a, b]})
            # 特殊场景证据（秘境/密室/宝藏/禁地/剧情）
            for n in here:
                if n in all_places_set:
                    for fk in ("secret_realms", "secret_rooms", "treasures", "forbidden", "plot_link"):
                        m = PLACE_FIELD_RES[fk].search(sent)
                        if m and len(scene_ev[n]) < 8:
                            add_ev(scene_ev[n], no, title, sent, m.group(0), 8)

    # ---- 关系整理 ----
    rels = list(rel_map.values())
    rels.sort(key=lambda r: (-r["count"], r["type"], r["source"], r["target"]))
    # 给每个势力回填盟友/敌人/关系
    for n in fac_names:
        allies, enemies, competitors, others = [], [], [], []
        for r in rels:
            if n not in (r["source"], r["target"]):
                continue
            other = r["target"] if r["source"] == n else r["source"]
            if r["type"] == "合作/盟友":
                allies.append({"name": other, "count": r["count"], "evidence": r["evidence"][:1]})
            elif r["type"] == "敌对":
                enemies.append({"name": other, "count": r["count"], "evidence": r["evidence"][:1]})
            elif r["type"] == "竞争/对峙":
                competitors.append({"name": other, "count": r["count"], "evidence": r["evidence"][:1]})
            elif other != n:
                others.append({"name": other, "type": r["type"], "count": r["count"], "evidence": r["evidence"][:1]})
        fac_fields[n]["_allies"] = _new_field(FIELD_SRC if allies else FIELD_MISSING, sorted(allies, key=lambda x: -x["count"]),
                                              [x["evidence"][0] for x in allies[:2] if x["evidence"]])
        fac_fields[n]["_enemies"] = _new_field(FIELD_SRC if enemies else FIELD_MISSING, sorted(enemies, key=lambda x: -x["count"]),
                                               [x["evidence"][0] for x in enemies[:2] if x["evidence"]])
        fac_fields[n]["_competitors"] = _new_field(FIELD_SRC if competitors else FIELD_MISSING,
                                                   sorted(competitors, key=lambda x: -x["count"]),
                                                   [x["evidence"][0] for x in competitors[:2] if x["evidence"]])
        fac_fields[n]["_relations"] = _new_field(FIELD_SRC if (allies or enemies or competitors or others) else FIELD_MISSING,
                                                 others[:8], [e for x in others[:2] for e in x["evidence"]])

    # ---- 组装地点 ----
    def _field_str(status: str, value: Any) -> str:
        if status == FIELD_MISSING:
            return FIELD_MISSING
        if isinstance(value, list):
            if not value:
                return FIELD_MISSING
            return "；".join(str(v) for v in value[:3])
        return str(value)

    places_out: List[Dict[str, Any]] = []
    for idx, name in enumerate(place_names, 1):
        cat, suf = _category_of_place(name)
        cnt = place_counts.get(name, 0)
        f = place_fields[name]
        # 类别状态：名称后缀推测
        place = {
            "id": f"p{idx:03d}", "name": name, "category": cat, "category_status": FIELD_INFER,
            "suffix": suf, "status": "auto_candidate",
            "first_chapter": place_first.get(name), "last_chapter": place_last.get(name),
            "mentions": cnt, "chapters": len(place_chapters.get(name, set())),
            "main_evidence": place_general_ev[name][:4],
            "fields": f,
            "associated_people": sorted(
                [{"name": k, "mentions": v["mentions"], "evidence": v["evidence"]} for k, v in place_people[name].items()],
                key=lambda x: -x["mentions"]
            )[:6],
            "tags": [],
        }
        # 场景标签
        tags = []
        for fk in ("secret_realms", "secret_rooms", "treasures", "forbidden"):
            if f[fk]["status"] != FIELD_MISSING:
                tags.append({"secret_realms": "秘境", "secret_rooms": "密室", "treasures": "宝藏/宝物", "forbidden": "禁地"}[fk])
        if cat in ("自然地形",):
            tags.append("地形")
        if cat in ("建筑/据点",):
            tags.append("地标/据点")
        place["tags"] = tags
        place["missing_fields"] = [fk for fk in PLACE_FIELD_CUES if f[fk]["status"] == FIELD_MISSING]
        places_out.append(place)

    # ---- 组装势力 ----
    factions_out: List[Dict[str, Any]] = []
    for idx, name in enumerate(fac_names, 1):
        suf = fac_suffix.get(name, "")
        cat = _category_of_faction(name, suf)
        f = fac_fields[name]
        roles = [{"role": k, "mentions": v} for k, v in fac_roles[name].most_common(15)]
        # 组织架构字段：角色词线索
        if roles:
            f["_hierarchy"] = _new_field(FIELD_SRC, roles, fac_role_ev[name][:4])
        else:
            f["_hierarchy"] = _new_field(FIELD_MISSING, [], [])
        # 核心人物
        ppl = []
        for cname, p in fac_people[name].items():
            role_guess = p["roles"].most_common(1)[0][0] if p["roles"] else "原文未提及"
            ppl.append({"name": cname, "mentions": p["mentions"], "role_hint": role_guess, "evidence": p["evidence"]})
        ppl.sort(key=lambda x: -x["mentions"])
        all_people = ppl[:8]
        core = [p for p in all_people if p["role_hint"] != "原文未提及"] or all_people[:5]
        f["_core_people"] = _new_field(FIELD_SRC if core else FIELD_MISSING, core, [e for p in core[:2] for e in p["evidence"]][:4])
        fac = {
            "id": f"f{idx:03d}", "name": name, "category": cat, "category_status": FIELD_INFER,
            "suffix": suf, "status": "auto_candidate",
            "first_chapter": fac_first.get(name), "last_chapter": fac_last.get(name),
            "mentions": fac_counts.get(name, 0), "chapters": len(fac_chapters.get(name, set())),
            "main_evidence": fac_general_ev[name][:4],
            "fields": f,
            "roles": roles,
            "core_people": core,
            "people_candidates": all_people,
            "missing_fields": [],
        }
        # 合并缺失字段检查
        required = ["headquarters", "territory", "_hierarchy", "_core_people", "_allies", "_enemies", "features", "boundaries"]
        fac["missing_fields"] = [k for k in required if not _has_field(f.get(k))]
        factions_out.append(fac)

    # ---- 世界层级（显式名称线索 + 推测） ----
    layer_names = []
    for p in places_out:
        if p["suffix"] in ("界", "域", "国", "洲") or any(x in p["name"] for x in ("小世界", "玉佩空间", "体内世界", "洞天福地")):
            layer_names.append(p["name"])
    world_layers = []
    for i, n in enumerate(layer_names, 1):
        if any(x in n for x in ("神界", "仙界", "魔界", "修真界", "小世界", "玉佩空间", "武道界")):
            kind = "位面/大世界（按名称推测）"
        elif n.endswith("国") or n.endswith("洲"):
            kind = "国家/大域（按名称推测）"
        else:
            kind = "地域/大域（按名称推测）"
        world_layers.append({"id": f"w{i:02d}", "name": n, "kind": kind, "status": FIELD_INFER})

    # ---- 地图场景 ----
    map_scenes = []
    for p in places_out:
        special_tags = [t for t in p["tags"] if t in ("秘境", "密室", "宝藏/宝物", "禁地")]
        if not special_tags and p["category"] not in ("自然地形", "建筑/据点", "特殊空间/秘境"):
            continue
        f = p["fields"]
        map_scenes.append({
            "place": p["name"], "place_id": p["id"], "scene_type": "、".join(special_tags) if special_tags else p["category"],
            "terrain": f["terrain"], "climate": f["climate"], "atmosphere": f["atmosphere"],
            "landmarks": f["landmarks"], "secret_realms": f["secret_realms"], "secret_rooms": f["secret_rooms"],
            "treasures": f["treasures"], "forbidden": f["forbidden"],
            "boundaries": f["boundaries"], "plot_link": f["plot_link"],
            "evidence": scene_ev[p["name"]][:4] or p["main_evidence"][:2],
        })

    # ---- 边界整理 ----
    boundary_pairs = [r for r in rels if r["type"] == "邻近/边界"]
    if not boundary_pairs and boundary_ev:
        # 兜底：只有句子没有双实体关系时不强造 pair
        pass

    # ---- 人工卡合并 ----
    valid_cards, invalid_cards = _load_cards(cards_arg, out_dir)
    manual_notes: List[str] = []
    if valid_cards:
        place_map = {p["name"]: p for p in places_out}
        fac_map = {f["name"]: f for f in factions_out}
        for card in valid_cards:
            title = card.get("title", "未命名")
            manual_notes.append(f"已合并人工卡：{title}")
            for mp in card.get("places", []) if isinstance(card.get("places"), list) else []:
                if not isinstance(mp, dict) or not mp.get("name"):
                    continue
                name = mp["name"]
                if name not in place_map:
                    newp = {
                        "id": f"pm{len(places_out)+1:03d}", "name": name, "category": "人工补充", "category_status": FIELD_MANUAL,
                        "suffix": "", "status": "manual", "first_chapter": None, "last_chapter": None,
                        "mentions": 0, "chapters": 0, "main_evidence": [], "fields": {k: _new_field() for k in PLACE_FIELD_CUES},
                        "associated_people": [], "tags": [], "missing_fields": [],
                    }
                    places_out.append(newp)
                    place_map[name] = newp
                p = place_map[name]
                p["status"] = "manual_merged"
                for k in PLACE_FIELD_CUES:
                    if k in mp:
                        _merge_manual_field(p["fields"][k], k, mp[k])
                if isinstance(mp.get("evidence"), list):
                    p["main_evidence"] = mp["evidence"][:8] + p.get("main_evidence", [])
            for mf in card.get("factions", []) if isinstance(card.get("factions"), list) else []:
                if not isinstance(mf, dict) or not mf.get("name"):
                    continue
                name = mf["name"]
                if name not in fac_map:
                    newf = {
                        "id": f"fm{len(factions_out)+1:03d}", "name": name, "category": mf.get("category", "人工补充"),
                        "category_status": FIELD_MANUAL, "suffix": "", "status": "manual", "first_chapter": None,
                        "last_chapter": None, "mentions": 0, "chapters": 0, "main_evidence": [],
                        "fields": {k: _new_field() for k in FACTION_FIELD_CUES}, "roles": [],
                        "core_people": [], "people_candidates": [], "missing_fields": [],
                    }
                    factions_out.append(newf)
                    fac_map[name] = newf
                f = fac_map[name]
                f["status"] = "manual_merged"
                for k in FACTION_FIELD_CUES:
                    if k in mf:
                        _merge_manual_field(f["fields"][k], k, mf[k])
                if "hierarchy" in mf:
                    _merge_manual_field(f["fields"].setdefault("_hierarchy", _new_field()), "hierarchy", mf["hierarchy"])
                if "core_people" in mf:
                    _merge_manual_field(f["fields"].setdefault("_core_people", _new_field()), "core_people", mf["core_people"])
                if "allies" in mf:
                    _merge_manual_field(f["fields"].setdefault("_allies", _new_field()), "allies", mf["allies"])
                if "enemies" in mf:
                    _merge_manual_field(f["fields"].setdefault("_enemies", _new_field()), "enemies", mf["enemies"])
                if isinstance(mf.get("evidence"), list):
                    f["main_evidence"] = mf["evidence"][:8] + f.get("main_evidence", [])
            for mr in card.get("relations", []) if isinstance(card.get("relations"), list) else []:
                if isinstance(mr, dict) and mr.get("source") and mr.get("target"):
                    rels.append({"source": mr["source"], "target": mr["target"], "type": mr.get("type", "人工补充"),
                                 "count": 1, "evidence": mr.get("evidence", []) if isinstance(mr.get("evidence"), list) else [],
                                 "chapters": [], "manual": True})
        # 人工卡补充世界层级
        for card in valid_cards:
            if isinstance(card.get("world_layers"), list):
                for w in card["world_layers"]:
                    if isinstance(w, dict) and w.get("name"):
                        world_layers.append({"id": f"wm{len(world_layers)+1:02d}", "name": w["name"],
                                             "kind": w.get("kind", "人工补充"), "status": FIELD_MANUAL,
                                             "description": w.get("description", ""), "evidence": w.get("evidence", [])})
                    elif isinstance(w, str) and w.strip():
                        world_layers.append({"id": f"wm{len(world_layers)+1:02d}", "name": w.strip(),
                                             "kind": "人工补充", "status": FIELD_MANUAL, "description": "", "evidence": []})

    # ---- 人工卡里的可选种族/阶层字段（供 Identity 汇聚与本报告展示） ----
    identity_optional: Dict[str, List[Dict[str, Any]]] = {"species": [], "social_ladders": []}
    for card in valid_cards:
        for sp in card.get("species_optional") or []:
            if isinstance(sp, dict) and str(sp.get("name") or "").strip():
                x = dict(sp)
                x.setdefault("canon_status", FIELD_MANUAL)
                x["merged_from"] = "world/cards"
                identity_optional["species"].append(x)
        for ld in card.get("social_ladders_optional") or []:
            if isinstance(ld, dict) and str(ld.get("name") or "").strip():
                x = dict(ld)
                x.setdefault("canon_status", FIELD_MANUAL)
                x["merged_from"] = "world/cards"
                identity_optional["social_ladders"].append(x)

    # ---- 汇总/建议 ----
    missing_places = [p["name"] for p in places_out if p["missing_fields"]]
    missing_factions = [f["name"] for f in factions_out if f["missing_fields"]]
    same_name_places = [p["name"] for p in places_out if p["name"] in set(fac_names)]
    warnings = []
    if not boundary_pairs:
        warnings.append("未检出明确的边界/相邻关系（原文未提及或线索不足）；边界字段已按地点逐项标「原文未提及」。")
    if missing_places:
        warnings.append(f"{len(missing_places)} 个地点至少缺少一项环境字段（地形/气候/氛围/地标/秘境/密室/宝藏/禁地/剧情）；详见 missing_fields。")
    if missing_factions:
        warnings.append(f"{len(missing_factions)} 个势力至少缺少一项资料字段（驻地/地盘/架构/核心人物/敌友/特点/边界）；详见 missing_fields。")
    no_hq = [f["name"] for f in factions_out if f["fields"]["headquarters"]["status"] == FIELD_MISSING]
    if no_hq:
        warnings.append("缺少驻地原文线索的势力：" + "、".join(no_hq[:10]) + ("…" if len(no_hq) > 10 else ""))
    no_rel = [f["name"] for f in factions_out if f["fields"].get("_allies", {}).get("status") == FIELD_MISSING and f["fields"].get("_enemies", {}).get("status") == FIELD_MISSING]
    if no_rel:
        warnings.append("未检出明确敌友关系的势力：" + "、".join(no_rel[:10]) + ("…" if len(no_rel) > 10 else ""))
    if same_name_places:
        warnings.append("同一名称同时作为地点与势力出现（建议人工确认是同一实体还是同名）：" + "、".join(same_name_places[:10]))
    if not valid_cards:
        warnings.append("未合并人工卡：自动层只给线索；建议按 world-prompt.md 补 1 张世界卡，再用 --strict 复跑。")

    suggestions = [
        "先补「世界层级」：确认现代都市 / 修真界 / 仙界 / 魔界 / 神界 / 小世界 / 玉佩空间等位面之间的通行方式、入口、时间流速与代价。",
        "再补「方位与边界」：给每个州/城/村镇标东西南北相对位置、距离（公里/里）与路程时间；自动层未检出时不要用自动值当设定。",
        "补「势力关系矩阵」：对每个势力确认驻地、势力范围、上级/下级、盟友、敌人、竞争关系，并给每条关系配原文证据或原创设定说明。",
        "补「地图场景卡」：对秘境/密室/宝藏/禁地写清楚入口、环境、气候/氛围、守护者、风险、收益、首次出现章节与剧情作用。",
        "做一致性检查：地点别名统一（如“青州城/青州”）、势力改名不丢旧址、距离与脚程/飞行速度匹配、货币与战力尺度不漂移。",
    ]
    if same_name_places:
        suggestions.insert(1, "同一名称兼作地点与势力（如同一名称既是势力又是驻地）：明确是“势力名=驻地建筑名”还是同名异地，并在正文统一写法。")
    suggestions += [x for x in manual_notes if x.startswith("已合并人工卡")]

    # 汇总字段覆盖
    field_cov_places = Counter()
    for p in places_out:
        for fk, fv in p["fields"].items():
            if fv["status"] != FIELD_MISSING:
                field_cov_places[fk] += 1
    field_cov_factions = Counter()
    for f in factions_out:
        for fk in ("headquarters", "territory", "features", "boundaries"):
            if f["fields"][fk]["status"] != FIELD_MISSING:
                field_cov_factions[fk] += 1
        for fk in ("_hierarchy", "_core_people", "_allies", "_enemies"):
            if _has_field(f["fields"].get(fk)):
                field_cov_factions[fk] += 1

    summary = {
        "chapters": n_ch, "total_chars": total_chars,
        "places": len(places_out), "factions": len(factions_out),
        "places_with_evidence_fields": sum(1 for p in places_out if p["fields"] and any(v["status"] != FIELD_MISSING for v in p["fields"].values())),
        "factions_with_evidence_fields": sum(1 for f in factions_out if any(_has_field(v) for v in f["fields"].values())),
        "relations": len(rels), "boundary_relations": len(boundary_pairs),
        "map_scenes": len(map_scenes), "manual_cards_valid": len(valid_cards), "manual_cards_invalid": len(invalid_cards),
        "same_name_entities": same_name_places,
        "identity_optional_species": len(identity_optional["species"]),
        "identity_optional_ladders": len(identity_optional["social_ladders"]),
    }

    return {
        "meta": {
            "tool": "world_atlas.py", "version": VERSION, "generated_at": _now(),
            "label": bm.get("label") or Path(source).stem, "source": source, "book_map": book_map_path,
            "files": [str(x) for x in files], "disclaimer": DISCLAIMER,
        },
        "summary": summary,
        "world_layers": world_layers,
        "places": places_out,
        "factions": factions_out,
        "relations": rels,
        "boundaries": boundary_pairs,
        "map_scenes": map_scenes,
        "identity_optional": identity_optional,
        "suggestions": suggestions,
        "manual": {"cards_valid": valid_cards, "cards_invalid": invalid_cards,
                   "note": "人工卡按 name 合并到自动地点/势力，人工字段状态标「人工确认」；未提供的字段保持「原文未提及」。"},
        "warnings": warnings,
        "coverage": {
            "place_fields": {k: {"places": v, "total": len(places_out)} for k, v in field_cov_places.items()},
            "faction_fields": {k: {"factions": v, "total": len(factions_out)} for k, v in field_cov_factions.items()},
        },
    }


def _has_field(f: Optional[Dict[str, Any]]) -> bool:
    if not isinstance(f, dict):
        return False
    if f.get("status") == FIELD_MISSING:
        return False
    v = f.get("value")
    if isinstance(v, (list, tuple)):
        return bool(v)
    return bool(v) if isinstance(v, str) else bool(v)


# ------------------------- Markdown / HTML helpers -------------------------
def _field_md(f: Dict[str, Any]) -> str:
    st = f.get("status", FIELD_MISSING)
    if st == FIELD_MISSING or not _has_field(f):
        return f"「{FIELD_MISSING}」"
    v = f.get("value")
    if isinstance(v, list):
        parts = []
        for x in v[:4]:
            if isinstance(x, dict):
                parts.append(x.get("role") or x.get("name") or json.dumps(x, ensure_ascii=False))
            else:
                parts.append(str(x))
        val = "；".join(parts) if parts else "—"
    else:
        val = str(v)
    ev = ""
    evs = f.get("evidence") or []
    if evs:
        e = evs[0]
        if isinstance(e, dict):
            ev = f"（第{e.get('chapter', '?')}章：{e.get('quote', '')}）"
    return f"{val} [{st}]{ev}"


def _md_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    out = ["| " + " | ".join(str(h) for h in headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(x).replace("|", "\\|").replace("\n", " ") for x in r) + " |")
    return "\n".join(out)


def _field_brief(f: Dict[str, Any]) -> str:
    if not isinstance(f, dict) or f.get("status") == FIELD_MISSING or not _has_field(f):
        return FIELD_MISSING
    v = f.get("value")
    if isinstance(v, list):
        out = []
        for x in v[:3]:
            out.append(x.get("name") if isinstance(x, dict) else str(x))
        return "；".join(out) if out else FIELD_MISSING
    return str(v)


def render_md(rep: Dict[str, Any]) -> str:
    m, s = rep["meta"], rep["summary"]
    L: List[str] = []
    L.append(f"# 世界地图与势力资料 · {m['label']}")
    L.append("")
    L.append(f"> world_atlas.py v{m['version']} · {m['generated_at']} · 源：`{m['source']}`")
    L.append("")
    L.append(f"> {m['disclaimer']}")
    L.append("")
    L.append("## 0. 总览")
    L.append("")
    L.append(f"- 全书 **{s['chapters']}** 章 / **{s['total_chars']:,}** 字")
    L.append(f"- 地点/地域 **{s['places']}** 个；势力 **{s['factions']}** 个；关系 **{s['relations']}** 条（其中边界/相邻 **{s['boundary_relations']}** 条）；地图场景 **{s['map_scenes']}** 个")
    L.append(f"- 人工卡：有效 {s['manual_cards_valid']} / 无效 {s['manual_cards_invalid']}")
    L.append(f"- 世界层级线索：{('、'.join(w['name'] for w in rep['world_layers']) or '原文未提及')}")
    L.append("")
    if rep["warnings"]:
        L.append("**提醒**")
        for w in rep["warnings"]:
            L.append(f"- {w}")
        L.append("")
    L.append("## 1. 世界层级与结构")
    L.append("")
    if rep["world_layers"]:
        L.append(_md_table(["层级/名称", "类型（推测）", "状态"], [[w["name"], w["kind"], w["status"]] for w in rep["world_layers"]]))
    else:
        L.append(f"世界层级：{FIELD_MISSING}（未检出‘界/域/国’等名称线索）")
    L.append("")
    L.append("## 2. 主要地域与地点")
    L.append("")
    for cat in ["地域/行政区", "城池/聚落", "自然地形", "建筑/据点", "特殊空间/秘境", "其他地点", "人工补充"]:
        ps = [p for p in rep["places"] if p["category"] == cat]
        if not ps:
            continue
        L.append(f"### {cat}（{len(ps)}）")
        L.append("")
        for p in ps:
            f = p["fields"]
            L.append(f"#### {p['name']}（{p['id']} · 首现第{p['first_chapter']}章 · {p['mentions']}次 · 类别：{p['category_status']}）")
            L.append(f"- 地形环境：{_field_md(f['terrain'])}")
            L.append(f"- 气候氛围：气候 {_field_md(f['climate'])}；氛围 {_field_md(f['atmosphere'])}")
            L.append(f"- 标志性建筑：{_field_md(f['landmarks'])}")
            L.append(f"- 秘境：{_field_md(f['secret_realms'])}；密室：{_field_md(f['secret_rooms'])}")
            L.append(f"- 宝藏：{_field_md(f['treasures'])}；禁地：{_field_md(f['forbidden'])}")
            L.append(f"- 边界关系：{_field_md(f['boundaries'])}")
            L.append(f"- 剧情关联：{_field_md(f['plot_link'])}")
            if p.get("associated_people"):
                L.append("- 关联人物：" + "、".join(f"{x['name']}({x['mentions']})" for x in p["associated_people"][:5]) + f" [{FIELD_SRC}]")
            else:
                L.append(f"- 关联人物：{FIELD_MISSING}")
            if p.get("main_evidence"):
                L.append("- 原文证据：")
                for e in p["main_evidence"][:3]:
                    L.append(f"  - 第{e.get('chapter')}章：{e.get('quote')}")
            L.append("")
    L.append("## 3. 势力资料")
    L.append("")
    for fac in rep["factions"]:
        f = fac["fields"]
        L.append(f"### {fac['name']}（{fac['id']} · {fac['category']} · 类别{FIELD_INFER} · 首现第{fac['first_chapter']}章 · {fac['mentions']}次）")
        L.append(f"- 驻地：{_field_md(f['headquarters'])}")
        L.append(f"- 势力范围：{_field_md(f['territory'])}")
        L.append(f"- 边界：{_field_md(f['boundaries'])}")
        hier = f.get("_hierarchy") or _new_field()
        if hier["status"] != FIELD_MISSING and hier["value"]:
            L.append("- 组织架构（角色线索）：" + "、".join(f"{x['role']}×{x['mentions']}" for x in hier["value"][:10]) + f" [{hier['status']}]")
        else:
            L.append(f"- 组织架构：{FIELD_MISSING}")
        cp = f.get("_core_people") or _new_field()
        if cp["status"] != FIELD_MISSING and cp["value"]:
            L.append("- 核心人物（线索）：" + "、".join(f"{x.get('name')}（{x.get('role_hint')}，{x.get('mentions')}句）" for x in cp["value"][:8]) + f" [{cp['status']}]")
        else:
            L.append(f"- 核心人物：{FIELD_MISSING}")
        L.append(f"- 盟友：{_field_brief(f.get('_allies', _new_field()))}")
        L.append(f"- 敌人：{_field_brief(f.get('_enemies', _new_field()))}")
        L.append(f"- 竞争/对峙：{_field_brief(f.get('_competitors', _new_field()))}")
        L.append(f"- 特点：{_field_md(f['features'])}")
        if fac.get("main_evidence"):
            L.append("- 原文证据：")
            for e in fac["main_evidence"][:3]:
                L.append(f"  - 第{e.get('chapter')}章：{e.get('quote')}")
        if fac.get("missing_fields"):
            L.append(f"- 待补字段：{', '.join(fac['missing_fields'])}")
        L.append("")
    L.append("## 4. 势力/地域关系与边界")
    L.append("")
    if rep["relations"]:
        rows = []
        for r in rep["relations"]:
            ev = r["evidence"][0] if r.get("evidence") else None
            rows.append([r["source"], r["type"], r["target"], r["count"],
                         f"第{ev['chapter']}章：{ev['quote']}" if ev else FIELD_MISSING])
        L.append(_md_table(["源", "关系", "目标", "共现次数", "原文证据"], rows))
    else:
        L.append(f"关系：{FIELD_MISSING}（自动层未检出双实体同句 + 关系词线索）")
    L.append("")
    L.append("## 5. 地图相关场景")
    L.append("")
    if rep["map_scenes"]:
        for sc in rep["map_scenes"]:
            L.append(f"### {sc['place']}（{sc['scene_type']}）")
            L.append(f"- 地形环境：{_field_md(sc['terrain'])}")
            L.append(f"- 气候氛围：气候 {_field_md(sc['climate'])}；氛围 {_field_md(sc['atmosphere'])}")
            L.append(f"- 标志性建筑：{_field_md(sc['landmarks'])}")
            L.append(f"- 秘境：{_field_md(sc['secret_realms'])}；密室：{_field_md(sc['secret_rooms'])}")
            L.append(f"- 宝藏：{_field_md(sc['treasures'])}；禁地：{_field_md(sc['forbidden'])}")
            L.append(f"- 剧情关联：{_field_md(sc['plot_link'])}")
            if sc.get("evidence"):
                L.append("- 证据：")
                for e in sc["evidence"][:2]:
                    L.append(f"  - 第{e.get('chapter')}章：{e.get('quote')}")
            L.append("")
    else:
        L.append(f"地图场景：{FIELD_MISSING}")
        L.append("")
    L.append("## 6. 完善世界观与地图一致性的建议")
    L.append("")
    for x in rep["suggestions"]:
        L.append(f"- {x}")
    L.append("")
    L.append("## 7. 人工复核卡")
    L.append("")
    if rep["manual"]["cards_valid"]:
        for c in rep["manual"]["cards_valid"]:
            L.append(f"- 已合并：**{c.get('title', '未命名')}**")
    else:
        L.append("未提供人工卡。自动结果是线索；请按 `world-prompt.md` 复核后写卡，再用 `--strict` 复跑。")
    L.append("")
    opt = rep.get("identity_optional") or {}
    if opt.get("species") or opt.get("social_ladders"):
        L.append("## 8. 可选补充：种族 / 阶层（已同步给 Identity 图谱）")
        L.append("")
        for sp in opt.get("species") or []:
            L.append(f"- 种族：**{sp.get('name')}**（{sp.get('dimension') or '维度未标'}）｜{sp.get('canon_status') or FIELD_MANUAL}")
        for ld in opt.get("social_ladders") or []:
            levels = " → ".join(str(x.get("name", "")) for x in (ld.get("levels") or []) if isinstance(x, dict))
            L.append(f"- 阶层：**{ld.get('name')}**（{ld.get('scope') or '范围未标'}）｜{levels or '层级未填'}｜{ld.get('canon_status') or FIELD_MANUAL}")
        L.append("")
    L.append(f"*{m['disclaimer']}*")
    return "\n".join(L)


def render_brief(rep: Dict[str, Any]) -> str:
    s = rep["summary"]
    L = [
        f"# 世界地图与势力一页版 · {rep['meta']['label']}", "",
        f"> world_atlas.py v{rep['meta']['version']} · {rep['meta']['generated_at']}", "",
        f"- 全书 {s['chapters']} 章 / {s['total_chars']:,} 字",
        f"- 地点 {s['places']} 个；势力 {s['factions']} 个；关系 {s['relations']} 条（边界 {s['boundary_relations']} 条）；地图场景 {s['map_scenes']} 个",
        f"- 世界层级线索：{'、'.join(w['name'] for w in rep['world_layers']) or FIELD_MISSING}",
        f"- 人工卡：有效 {s['manual_cards_valid']} / 无效 {s['manual_cards_invalid']}", "",
        "## 重点地点", "",
    ]
    for p in sorted(rep["places"], key=lambda x: -x["mentions"])[:10]:
        tags = "、".join(p["tags"]) or "—"
        L.append(f"- **{p['name']}**（{p['category']} · 推测；首现第{p['first_chapter']}章；{p['mentions']}次；场景标签：{tags}）")
    L += ["", "## 重点势力", ""]
    for f in sorted(rep["factions"], key=lambda x: -x["mentions"])[:12]:
        hq = _field_brief(f["fields"]["headquarters"])
        terr = _field_brief(f["fields"]["territory"])
        allies = _field_brief(f["fields"].get("_allies", _new_field()))
        enemies = _field_brief(f["fields"].get("_enemies", _new_field()))
        L.append(f"- **{f['name']}**（{f['category']} · 推测；{f['mentions']}次）驻地：{hq}；范围：{terr}；盟友：{allies}；敌人：{enemies}")
    L += ["", "## 先补什么", ""]
    for w in rep["warnings"][:6]:
        L.append(f"- {w}")
    L += ["", "## 怎么用", "",
          "1. 先看完整报告里的原文证据，确认自动候选不是误报。",
          "2. 按 `world-prompt.md` 给关键地域/势力写人工卡（`cards.json`），用 `--strict` 复跑。",
          "3. 任何没读到原文的字段，保留「原文未提及」或人工写「推测」，不要编造设定。",
          "", f"*{rep['meta']['disclaimer']}*"]
    return "\n".join(L)


_HTML_CSS = """
:root{--paper:#f1efe9;--card:#fffdf8;--ink:#1d232b;--ink2:#55606c;--line:#d8d2c4;--seal:#a33a32;--steel:#33566b;--gold:#8a6d3b}
*{box-sizing:border-box}html{scroll-behavior:smooth}
body{margin:0;background:var(--paper);color:var(--ink);font-family:"Noto Serif SC","Source Han Serif SC","Songti SC","SimSun",serif;line-height:1.8;font-size:16px}
.wrap{max-width:1060px;margin:0 auto;padding:0 22px}
a{color:var(--steel)}
header.masthead{background:var(--card);border-bottom:3px solid var(--ink)}
header.masthead .wrap{padding:42px 22px 28px}
.kicker{font-family:ui-monospace,Consolas,monospace;font-size:12px;letter-spacing:.3em;color:var(--seal)}
h1{font-size:clamp(30px,5vw,46px);line-height:1.3;margin:10px 0 6px}
.sub{color:var(--ink2);font-size:14px}
.archive{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:1px;background:var(--line);border:1px solid var(--line);margin-top:22px}
.archive div{background:var(--card);padding:10px 14px}
.archive b{display:block;font-size:21px;color:var(--steel)}
.archive span{font-size:12px;color:var(--ink2);letter-spacing:.08em}
nav{position:sticky;top:0;z-index:9;background:var(--ink);overflow-x:auto;white-space:nowrap}
nav .wrap{display:flex;gap:2px;padding:0 22px}
nav a{color:#cfd7df;text-decoration:none;font-family:ui-monospace,Consolas,monospace;font-size:12.5px;padding:10px 11px}
nav a:hover{background:var(--steel);color:#fff}
section{padding:40px 0 6px}
.sec-head{display:flex;align-items:baseline;gap:12px;border-bottom:2px solid var(--ink);padding-bottom:8px;margin-bottom:18px}
.sec-no{font-family:ui-monospace,Consolas,monospace;font-size:12px;color:var(--seal);letter-spacing:.18em}
h2{font-size:clamp(22px,3.5vw,30px);margin:0}
h3{font-size:19px;color:var(--steel);margin:24px 0 10px}
.card{background:var(--card);border:1px solid var(--line);padding:18px 20px;margin:14px 0}
.note{font-size:13px;color:var(--ink2)}
.warn{background:#fff6f2;border-left:4px solid var(--seal);padding:12px 16px;margin:12px 0}
.warn ul{margin:6px 0 0 1.2em}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px}
.mini{background:var(--card);border:1px solid var(--line);padding:14px 16px}
.mini b{display:block;font-size:16px;color:var(--steel);margin-bottom:4px}
.tag{display:inline-block;font-family:ui-monospace,Consolas,monospace;font-size:11px;background:var(--steel);color:#fff;padding:1px 7px;margin:0 4px 3px 0}
.tag.red{background:var(--seal)}.tag.gold{background:var(--gold)}.tag.gray{background:#7b848d}
.status-src{color:var(--steel)}.status-miss{color:#9a6b63}.status-infer{color:var(--gold)}
table{width:100%;border-collapse:collapse;background:var(--card);font-size:13.5px;margin:12px 0}
th{background:var(--ink);color:#fff;text-align:left;padding:8px 10px;font-weight:600}
td{border:1px solid var(--line);padding:7px 10px;vertical-align:top}
tr:nth-child(even) td{background:#f8f6f1}
.num{font-family:ui-monospace,Consolas,monospace;color:var(--steel);white-space:nowrap}
.entry{background:var(--card);border:1px solid var(--line);margin:14px 0}
.entry-head{display:flex;flex-wrap:wrap;gap:8px;align-items:baseline;padding:10px 14px;border-bottom:1px solid var(--line);background:#f8f6f1}
.entry-head b{font-size:17px;color:var(--ink)}
.entry-body{padding:12px 16px}
.kv{display:grid;grid-template-columns:112px 1fr;gap:4px 10px;font-size:14px;margin:4px 0}
.kv dt{color:var(--steel);font-weight:700}.kv dd{margin:0}
.ev{font-size:12.5px;color:var(--ink2);border-left:2px solid var(--line);padding-left:8px;margin-top:6px}
.layer{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0}
.layer span{background:var(--ink);color:#fff;padding:4px 12px;font-size:13px}
.group-title{font-family:ui-monospace,Consolas,monospace;font-size:12px;letter-spacing:.18em;color:var(--seal);margin:20px 0 6px}
footer{margin-top:40px;border-top:3px solid var(--ink);background:var(--card);padding:20px 0 34px;font-size:12.5px;color:var(--ink2)}
.back{position:fixed;right:18px;bottom:18px;background:var(--ink);color:#fff;border:none;padding:9px 12px;cursor:pointer;font-family:inherit}
@media(max-width:640px){.kv{grid-template-columns:1fr}.kv dt{margin-top:6px}}
"""


def _fhtml(f: Dict[str, Any]) -> str:
    st = f.get("status", FIELD_MISSING)
    if st == FIELD_MISSING or not _has_field(f):
        return f"<span class='status-miss'>「{FIELD_MISSING}」</span>"
    cls = "status-infer" if st == FIELD_INFER else ("status-src" if st == FIELD_SRC else "")
    v = f.get("value")
    if isinstance(v, list):
        parts = []
        for x in v[:5]:
            if isinstance(x, dict):
                parts.append(x.get("role") or x.get("name") or _esc(json.dumps(x, ensure_ascii=False)))
            else:
                parts.append(_esc(x))
        val = "；".join(parts) if parts else "—"
    else:
        val = _esc(v)
    evs = []
    for e in (f.get("evidence") or [])[:2]:
        if isinstance(e, dict) and (e.get("quote") or e.get("evidence")):
            evs.append(f"<div class='ev'>第{e.get('chapter', '?')}章：{_esc(e.get('quote') or e.get('evidence'))}</div>")
    return f"<span class='{cls}'>{val}</span> <span class='tag gray'>{_esc(st)}</span>{''.join(evs)}"


def _fshort(f: Dict[str, Any]) -> str:
    if not isinstance(f, dict) or f.get("status") == FIELD_MISSING or not _has_field(f):
        return f"<span class='status-miss'>「{FIELD_MISSING}」</span>"
    v = f.get("value")
    if isinstance(v, list):
        s = "、".join((x.get("name") if isinstance(x, dict) else str(x)) for x in v[:4])
    else:
        s = str(v)
    return _esc(s or FIELD_MISSING)


def render_html(rep: Dict[str, Any]) -> str:
    m, s = rep["meta"], rep["summary"]
    h: List[str] = []
    h.append("<!DOCTYPE html><html lang='zh-CN'><head><meta charset='UTF-8'>")
    h.append("<meta name='viewport' content='width=device-width, initial-scale=1.0'>")
    h.append(f"<title>世界地图与势力资料 · {_esc(m['label'])}</title>")
    h.append(f"<style>{_HTML_CSS}</style></head><body>")
    h.append("<header class='masthead'><div class='wrap'>")
    h.append("<div class='kicker'>WORLD ATLAS · 世界地图与势力资料</div>")
    h.append(f"<h1>《{_esc(m['label'])}》世界地图与势力资料</h1>")
    h.append(f"<p class='sub'>world_atlas.py v{_esc(m['version'])} · {_esc(m['generated_at'])} · {_esc(Path(m['source']).name)}</p>")
    h.append("<div class='archive'>")
    for label, val in [("章节", s["chapters"]), ("字数", f"{s['total_chars']:,}"), ("地点/地域", s["places"]),
                       ("势力", s["factions"]), ("关系", s["relations"]), ("边界关系", s["boundary_relations"]),
                       ("地图场景", s["map_scenes"]), ("人工卡", f"{s['manual_cards_valid']}/{s['manual_cards_valid']+s['manual_cards_invalid']}")]:
        h.append(f"<div><b>{_esc(val)}</b><span>{_esc(label)}</span></div>")
    h.append("</div></div></header>")
    h.append("<nav><div class='wrap'><a href='#w0'>00 总览</a><a href='#w1'>01 世界层级</a><a href='#w2'>02 地域地点</a>"
             "<a href='#w3'>03 势力资料</a><a href='#w4'>04 关系边界</a><a href='#w5'>05 地图场景</a>"
             "<a href='#w6'>06 补充建议</a><a href='#w7'>07 人工卡</a>"
             "<a href='world-compass.html' style='color:#f0c060;font-weight:700'>🧭 方位交互地图</a>"
             "<a href='../index.html'>🏠 项目总览</a>"
             "<a href='../systems/system-map.html'>⚔️ 装备/货币系统</a>"
             "<a href='../martial/martial-map.html'>🥋 武学体系</a>"
             "<a href='../characters/characters-map.html'>👥 角色图谱</a></div></nav><main class='wrap'>")
    # 0
    h.append("<section id='w0'><div class='sec-head'><span class='sec-no'>00</span><h2>总览与口径</h2></div>")
    h.append(f"<div class='card'><p>{_esc(m['disclaimer'])}</p>"
             "<p class='note'>字段状态：原文线索 = 原文句子命中；推测 = 按名称后缀/名称关键词推测；原文未提及 = 自动层未检出，不代表书中绝对没有；人工确认 = 来自人工卡。</p></div>")
    if rep["warnings"]:
        h.append("<div class='warn'><b>⚠️ 先看提醒</b><ul>")
        for w in rep["warnings"]:
            h.append(f"<li>{_esc(w)}</li>")
        h.append("</ul></div>")
    h.append("</section>")
    # 1
    h.append("<section id='w1'><div class='sec-head'><span class='sec-no'>01</span><h2>世界层级与结构</h2></div>")
    if rep["world_layers"]:
        h.append("<div class='layer'>")
        for w in rep["world_layers"]:
            h.append(f"<span title='{_esc(w['kind'])}'>{_esc(w['name'])}</span>")
        h.append("</div><div class='grid'>")
        for w in rep["world_layers"]:
            h.append(f"<div class='mini'><b>{_esc(w['name'])}</b><p class='note'>{_esc(w['kind'])} · {_esc(w['status'])}</p></div>")
        h.append("</div>")
    else:
        h.append(f"<p class='status-miss'>世界层级：{FIELD_MISSING}</p>")
    h.append("</section>")
    # 2 places
    h.append("<section id='w2'><div class='sec-head'><span class='sec-no'>02</span><h2>主要地域与地点</h2></div>")
    for cat in ["地域/行政区", "城池/聚落", "自然地形", "建筑/据点", "特殊空间/秘境", "其他地点", "人工补充"]:
        ps = [p for p in rep["places"] if p["category"] == cat]
        if not ps:
            continue
        h.append(f"<div class='group-title'>{_esc(cat)} · {len(ps)}</div><div class='grid'>")
        for p in ps:
            f = p["fields"]
            h.append("<div class='entry'><div class='entry-head'>")
            h.append(f"<b>{_esc(p['name'])}</b><span class='tag'>{_esc(p['category'])}</span>"
                     f"<span class='tag gold'>{_esc(p['category_status'])}</span><span class='note'>{_esc(p['id'])} · 首现第{_esc(p['first_chapter'])}章 · {p['mentions']}次</span>")
            h.append("</div><div class='entry-body'><dl class='kv'>")
            h.append(f"<dt>地形环境</dt><dd>{_fhtml(f['terrain'])}</dd>")
            h.append(f"<dt>气候</dt><dd>{_fhtml(f['climate'])}</dd>")
            h.append(f"<dt>氛围</dt><dd>{_fhtml(f['atmosphere'])}</dd>")
            h.append(f"<dt>标志建筑</dt><dd>{_fhtml(f['landmarks'])}</dd>")
            h.append(f"<dt>秘境</dt><dd>{_fhtml(f['secret_realms'])}</dd>")
            h.append(f"<dt>密室</dt><dd>{_fhtml(f['secret_rooms'])}</dd>")
            h.append(f"<dt>宝藏</dt><dd>{_fhtml(f['treasures'])}</dd>")
            h.append(f"<dt>禁地</dt><dd>{_fhtml(f['forbidden'])}</dd>")
            h.append(f"<dt>边界关系</dt><dd>{_fhtml(f['boundaries'])}</dd>")
            h.append(f"<dt>剧情关联</dt><dd>{_fhtml(f['plot_link'])}</dd>")
            if p.get("associated_people"):
                h.append("<dt>关联人物</dt><dd>" + _esc("、".join(f"{x['name']}×{x['mentions']}" for x in p["associated_people"][:5])) + " <span class='tag gray'>原文线索</span></dd>")
            else:
                h.append(f"<dt>关联人物</dt><dd><span class='status-miss'>「{FIELD_MISSING}」</span></dd>")
            h.append("</dl>")
            if p.get("main_evidence"):
                for e in p["main_evidence"][:2]:
                    h.append(f"<div class='ev'>第{e.get('chapter')}章：{_esc(e.get('quote'))}</div>")
            h.append("</div></div>")
        h.append("</div>")
    h.append("</section>")
    # 3 factions
    h.append("<section id='w3'><div class='sec-head'><span class='sec-no'>03</span><h2>势力资料</h2></div>")
    for fac in rep["factions"]:
        f = fac["fields"]
        h.append("<div class='entry'><div class='entry-head'>")
        h.append(f"<b>{_esc(fac['name'])}</b><span class='tag red'>{_esc(fac['category'])}</span>"
                 f"<span class='tag gold'>{_esc(fac['category_status'])}</span><span class='note'>{_esc(fac['id'])} · 首现第{_esc(fac['first_chapter'])}章 · {fac['mentions']}次</span>")
        h.append("</div><div class='entry-body'><dl class='kv'>")
        h.append(f"<dt>驻地</dt><dd>{_fhtml(f['headquarters'])}</dd>")
        h.append(f"<dt>势力范围</dt><dd>{_fhtml(f['territory'])}</dd>")
        h.append(f"<dt>边界</dt><dd>{_fhtml(f['boundaries'])}</dd>")
        hier = f.get("_hierarchy") or _new_field()
        if hier["status"] != FIELD_MISSING and hier["value"]:
            hs = "、".join(f"{x['role']}×{x['mentions']}" for x in hier["value"][:10])
            h.append(f"<dt>组织架构</dt><dd>{_esc(hs)} <span class='tag gray'>{_esc(hier['status'])}</span></dd>")
        else:
            h.append(f"<dt>组织架构</dt><dd><span class='status-miss'>「{FIELD_MISSING}」</span></dd>")
        cp = f.get("_core_people") or _new_field()
        if cp["status"] != FIELD_MISSING and cp["value"]:
            cps = "、".join(f"{x.get('name')}（{x.get('role_hint')}，{x.get('mentions')}句）" for x in cp["value"][:8])
            h.append(f"<dt>核心人物</dt><dd>{_esc(cps)} <span class='tag gray'>{_esc(cp['status'])}</span></dd>")
        else:
            h.append(f"<dt>核心人物</dt><dd><span class='status-miss'>「{FIELD_MISSING}」</span></dd>")
        h.append(f"<dt>盟友</dt><dd>{_fshort(f.get('_allies', _new_field()))}</dd>")
        h.append(f"<dt>敌人</dt><dd>{_fshort(f.get('_enemies', _new_field()))}</dd>")
        h.append(f"<dt>竞争/对峙</dt><dd>{_fshort(f.get('_competitors', _new_field()))}</dd>")
        h.append(f"<dt>特点</dt><dd>{_fhtml(f['features'])}</dd>")
        h.append("</dl>")
        if fac.get("main_evidence"):
            for e in fac["main_evidence"][:2]:
                h.append(f"<div class='ev'>第{e.get('chapter')}章：{_esc(e.get('quote'))}</div>")
        if fac.get("missing_fields"):
            h.append("<div class='note'>待补字段：" + _esc("、".join(fac["missing_fields"])) + "</div>")
        h.append("</div></div>")
    h.append("</section>")
    # 4 relations
    h.append("<section id='w4'><div class='sec-head'><span class='sec-no'>04</span><h2>势力/地域关系与边界</h2></div>")
    if rep["relations"]:
        h.append("<table><thead><tr><th>源</th><th>关系</th><th>目标</th><th>次数</th><th>原文证据</th></tr></thead><tbody>")
        for r in rep["relations"]:
            ev = r["evidence"][0] if r.get("evidence") else None
            h.append(f"<tr><td>{_esc(r['source'])}</td><td><span class='tag'>{_esc(r['type'])}</span></td><td>{_esc(r['target'])}</td>"
                     f"<td class='num'>{r['count']}</td><td>{_esc(f'第{ev[chr(99)+chr(104)+chr(97)+chr(112)+chr(116)+chr(101)+chr(114)]}章：{ev[chr(113)+chr(117)+chr(111)+chr(116)+chr(101)]}' if ev else FIELD_MISSING)}</td></tr>")
        h.append("</tbody></table>")
    else:
        h.append(f"<p class='status-miss'>关系：{FIELD_MISSING}（自动层未检出双实体同句 + 关系词线索）</p>")
    h.append("</section>")
    # 5 map scenes
    h.append("<section id='w5'><div class='sec-head'><span class='sec-no'>05</span><h2>地图相关场景</h2></div>")
    if rep["map_scenes"]:
        h.append("<div class='grid'>")
        for sc in rep["map_scenes"]:
            h.append("<div class='mini'>")
            h.append(f"<b>{_esc(sc['place'])} <span class='tag'>{_esc(sc['scene_type'])}</span></b><dl class='kv'>")
            h.append(f"<dt>地形</dt><dd>{_fhtml(sc['terrain'])}</dd>")
            h.append(f"<dt>气候/氛围</dt><dd>{_fhtml(sc['climate'])} / {_fhtml(sc['atmosphere'])}</dd>")
            h.append(f"<dt>地标</dt><dd>{_fhtml(sc['landmarks'])}</dd>")
            h.append(f"<dt>秘境/密室</dt><dd>{_fhtml(sc['secret_realms'])} / {_fhtml(sc['secret_rooms'])}</dd>")
            h.append(f"<dt>宝藏/禁地</dt><dd>{_fhtml(sc['treasures'])} / {_fhtml(sc['forbidden'])}</dd>")
            h.append(f"<dt>剧情关联</dt><dd>{_fhtml(sc['plot_link'])}</dd>")
            h.append("</dl>")
            for e in (sc.get("evidence") or [])[:2]:
                h.append(f"<div class='ev'>第{e.get('chapter')}章：{_esc(e.get('quote'))}</div>")
            h.append("</div>")
        h.append("</div>")
    else:
        h.append(f"<p class='status-miss'>地图场景：{FIELD_MISSING}</p>")
    h.append("</section>")
    # 6 suggestions
    h.append("<section id='w6'><div class='sec-head'><span class='sec-no'>06</span><h2>完善世界观与地图一致性的建议</h2></div><div class='card'><ol>")
    for x in rep["suggestions"]:
        h.append(f"<li>{_esc(x)}</li>")
    h.append("</ol></div></section>")
    # 7 manual
    h.append("<section id='w7'><div class='sec-head'><span class='sec-no'>07</span><h2>人工复核卡</h2></div>")
    if rep["manual"]["cards_valid"]:
        for c in rep["manual"]["cards_valid"]:
            h.append(f"<div class='card'><b>已合并：{_esc(c.get('title', '未命名'))}</b></div>")
    else:
        h.append("<p class='note'>未提供人工卡。自动结果只是线索；请按 <code>world-prompt.md</code> 复核后写卡，再用 <code>--strict</code> 校验。</p>")
    h.append("</section>")
    opt = rep.get("identity_optional") or {}
    if opt.get("species") or opt.get("social_ladders"):
        h.append("<section id='w8'><div class='sec-head'><span class='sec-no'>08</span><h2>可选补充：种族 / 阶层（已同步给 Identity 图谱）</h2></div><div class='card'>")
        for sp in opt.get("species") or []:
            h.append(f"<p>🧬 <b>{_esc(sp.get('name'))}</b> <span class='tag'>{_esc(sp.get('dimension') or '维度未标')}</span> <span class='note'>{_esc(sp.get('canon_status') or FIELD_MANUAL)}</span></p>")
        for ld in opt.get("social_ladders") or []:
            levels = " → ".join(_esc(x.get("name", "")) for x in (ld.get("levels") or []) if isinstance(x, dict))
            h.append(f"<p>🏯 <b>{_esc(ld.get('name'))}</b> <span class='tag'>{_esc(ld.get('scope') or '范围未标')}</span> {levels or '层级未填'} <span class='note'>{_esc(ld.get('canon_status') or FIELD_MANUAL)}</span></p>")
        h.append("<p class='note'>这些字段会由 <code>identity_atlas.py</code> 自动读入 Identity 图谱；原世界卡仍是正表。</p></div></section>")
    h.append("</main>")
    h.append(f"<footer><div class='wrap'><p>{_esc(m['disclaimer'])}</p></div></footer>")
    h.append("<button class='back' onclick='window.scrollTo({top:0,behavior:\"smooth\"})'>↑ 回到顶部</button>")
    h.append("</body></html>")
    return "\n".join(h)


CARD_TEMPLATE = {
    "title": "世界地图与势力人工复核卡（示例，按原文填写；没读到就写原文未提及，推断请标推测）",
    "world_layers": [{"name": "世界/位面名称", "kind": "位面/大世界/国家/大域", "description": "", "evidence": "≤30字或章节"}],
    "places": [{
        "name": "地点名",
        "category": "地域/行政区|城池/聚落|自然地形|建筑/据点|特殊空间/秘境",
        "terrain": "原文没有就写「原文未提及」",
        "climate": "", "atmosphere": "", "landmarks": [], "secret_realms": [], "secret_rooms": [],
        "treasures": [], "forbidden": [], "boundaries": "", "plot_link": "",
        "evidence": [{"chapter": 1, "quote": "≤30字"}],
    }],
    "factions": [{
        "name": "势力名", "category": "宗门/教派|家族/族群|帮派/会社|公司/企业|官方/公共组织|其他势力",
        "headquarters": "驻地；没有写原文未提及", "territory": "势力范围", "hierarchy": ["宗主", "长老", "弟子"],
        "core_people": [{"name": "人物", "role": "宗主", "chapter": 1}],
        "allies": [], "enemies": [], "boundaries": "", "features": [],
        "evidence": [{"chapter": 1, "quote": "≤30字"}],
    }],
    "relations": [{"source": "势力/地点A", "target": "势力/地点B", "type": "敌对|合作/盟友|从属/归属|竞争/对峙|邻近/边界", "evidence": "≤30字"}],
    "map_scenes": [{"place": "地点名", "scene_type": "秘境|密室|宝藏|禁地|地标", "environment": "", "plot_link": "", "evidence": "≤30字"}],
    "suggestions": ["补充建议"],
    "species_optional": [{"name": "可选：原文出现的族裔/类别", "dimension": "血统族裔|形态类别|修炼阵营|位阶果位|文明种族", "genre_pack": "东方仙侠|西幻|科幻|都市异能|通用", "traits": [], "hierarchy": [], "narrative_use": [], "canon_status": "原文|推断", "evidence": [{"chapter": 0, "quote": "≤30字"}]}],
    "social_ladders_optional": [{"name": "可选：宗门弟子阶梯", "scope": "宗门|家族|皇朝|学院|魔门|妖族|神族|鬼族|兽族|现代企业|其他", "levels": [{"rank": 1, "name": "记名/童子", "desc": ""}], "canon_status": "原文|推断", "evidence": [{"chapter": 0, "quote": "≤30字"}]}],
}
CARD_PROMPT = """# 世界地图与势力人工复核提示词（world）

先读 `world-map.md` / `world-map.html` 与对应原文，再填 `world-card.template.json`，写到：
`<deep-dive>/world/cards/<名称>.json` 或 `<deep-dive>/world/cards.json`（`{"cards":[...]}`）。

必填：
1. `title`。
2. 至少填 `world_layers` / `places` / `factions` / `relations` / `map_scenes` 之一。
3. 每个势力尽量补齐：驻地、组织架构、核心人物、势力范围、敌友关系、特点、边界；每项给原文证据或明确写「原文未提及」。
4. 地图相关地点补齐：地形环境、气候氛围、标志性建筑、秘境、密室、宝藏、禁地、剧情关联、边界关系；信息不足写「原文未提及」，推断写「推测」并说明依据。
5. 引用 ≤30 字；不编造设定；不复制大段原文；不写作者现实信息。

完成后复跑：
`python -X utf8 scripts/deep_dive.py world scan "<源>" --book-map "<book-map.json>" --out "<deep-dive>" --cards "<deep-dive>/world/cards.json" --strict`
"""


def cmd_scan(args: argparse.Namespace) -> int:
    out_dir = Path(args.out).expanduser()
    rep = analyze(
        source=args.source, book_map_path=args.book_map or "", out_dir=out_dir,
        characters_arg=args.characters or "", places_arg=args.places or "",
        factions_arg=args.factions or "", cards_arg=args.cards or "", exclude_arg=args.exclude or "",
    )
    wdir = out_dir / "world"
    wdir.mkdir(parents=True, exist_ok=True)
    (wdir / "world-map.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    (wdir / "world-map.md").write_text(render_md(rep), encoding="utf-8")
    (wdir / "world-brief.md").write_text(render_brief(rep), encoding="utf-8")
    (wdir / "world-map.html").write_text(render_html(rep), encoding="utf-8")
    chars = _load_characters(args.characters or "", out_dir)
    (wdir / "world-compass.html").write_text(cm.render_compass_html(rep, chars), encoding="utf-8")
    (wdir / "world-card.template.json").write_text(json.dumps(CARD_TEMPLATE, ensure_ascii=False, indent=2), encoding="utf-8")
    (wdir / "world-prompt.md").write_text(CARD_PROMPT, encoding="utf-8")
    (wdir / "cards").mkdir(exist_ok=True)
    s = rep["summary"]
    print(f"世界地图扫描完成：{s['chapters']} 章 | 地点 {s['places']} | 势力 {s['factions']} | "
          f"关系 {s['relations']}（边界 {s['boundary_relations']}）| 地图场景 {s['map_scenes']} | 人工卡 {s['manual_cards_valid']}")
    print(f"输出目录：{wdir}")
    print(f"HTML：{wdir / 'world-map.html'}")
    print(f"方位交互地图：{wdir / 'world-compass.html'}")
    if args.strict:
        if s["manual_cards_invalid"] > 0 or s["manual_cards_valid"] == 0:
            print("STRICT：缺少有效人工卡或存在无效卡，返回 2。", file=sys.stderr)
            return 2
    return 0


def add_world_subparser(parser: argparse.ArgumentParser) -> None:
    sub = parser.add_subparsers(dest="world_command", required=True)
    ps = sub.add_parser("scan", help="世界地图与势力扫描：地域/势力/边界关系/地图场景/人工卡")
    ps.add_argument("source", help="对标文件或目录")
    ps.add_argument("--book-map", default="", help="book_scan.py 生成的 book-map.json（可选，仅用于 label）")
    ps.add_argument("--out", required=True, help="deep-dive 输出目录")
    ps.add_argument("--characters", default="", help="characters.json（可选；默认读 <out>/characters/characters.json，用于过滤人名噪声与核心人物线索）")
    ps.add_argument("--places", default="", help="逗号分隔：强制补充的地点名（如 青州,某塔）")
    ps.add_argument("--factions", default="", help="逗号分隔：强制补充的势力名（如 某宗,某会）")
    ps.add_argument("--exclude", default="", help="逗号分隔：排除误报")
    ps.add_argument("--cards", default="", help="人工卡 JSON 或目录")
    ps.add_argument("--strict", action="store_true", help="要求至少 1 张有效人工卡且无无效卡，否则返回 2")


def dispatch_world(args: argparse.Namespace) -> int:
    if getattr(args, "world_command", "scan") == "scan":
        return int(cmd_scan(args) or 0)
    return 0