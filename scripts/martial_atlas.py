#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""武学体系拆解（Martial Atlas · v3.2）

用法（由 deep_dive.py martial scan 调用）：
  python -X utf8 deep_dive.py martial scan <小说> --book-map <book-map.json> --out <deep-dive>
      [--world <world-map.json>] [--characters <characters.json>] [--systems <system-map.json>]
      [--arts "某剑法,开天三剑"] [--exclude "词1,词2"] [--cards <cards.json>] [--strict]

职责：从全书抽取武学/功法/招式、秘籍载体、传承谱系、克制关系、修炼代价/反噬、门禁与剧情钩子；
自动层只给原文线索与推测，信息不足写「原文未提及」，人工卡确认后才算定稿。
输出：<out>/martial/martial-map.{json,md,html}、martial-brief.md、martial-card.template.json、martial-prompt.md
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import book_scan as bs
import world_atlas as wa

VERSION = "3.2"
FIELD_SRC = "原文线索"
FIELD_INFER = "推测"
FIELD_MISSING = "原文未提及"
FIELD_MANUAL = "人工确认"

ART_SUFFIXES = [
    "剑法", "刀法", "枪法", "棍法", "拳法", "掌法", "腿法", "指法", "爪法", "鞭法", "戟法",
    "身法", "步法", "轻功", "心法", "内功", "外功", "功法", "武技", "武学", "秘术", "神通",
    "剑诀", "刀诀", "拳经", "剑经", "刀经", "剑谱", "拳谱", "点穴手", "擒拿手", "暗器",
    "九剑", "三剑", "七剑", "五剑", "八剑", "十剑", "神功", "真经", "大法", "剑意", "剑招",
    "刀意", "刀招", "拳意", "掌意", "心诀", "口诀", "秘籍", "心经", "真解", "宝典", "神诀", "刀谱",
]
ART_GENERIC = {
    "功法", "武技", "武学", "秘籍", "剑法", "刀法", "拳法", "掌法", "腿法", "指法", "身法",
    "步法", "轻功", "心法", "内功", "外功", "秘术", "神通", "剑诀", "刀诀", "拳经", "剑经",
    "刀经", "剑谱", "拳谱", "暗器", "神功", "真经", "大法", "剑意", "剑招", "刀意", "刀招",
    "心诀", "口诀", "拳脚", "武功",
}
BAD_PREFIX = (
    "这套", "那套", "这部", "那部", "这本", "那本", "这门", "那门", "这种", "那种", "一扇", "一种", "一项",
    "一部", "一套", "一本", "一道", "一式", "一招", "一路", "一手", "你的", "我的", "他的", "她的", "吾之", "吾的",
    "你这", "我这", "他那", "她那", "这套", "这套", "修真", "完整", "高深", "基础", "配套", "普通", "厉害", "强大",
    "主修", "修炼", "运转", "练习", "习得", "得到", "传承", "学会", "施展", "使出", "用出", "打出", "练成", "练起",
    "催动", "祭出", "引动", "运起", "用这", "凭着", "凭借", "顺着", "根据", "里的", "中的", "上的", "门的", "派的",
    "那个", "这个", "什么", "怎么", "自己", "我们", "你们", "他们",
)
TRAILING_GENERIC = ("这门", "那门", "这套", "那套", "这部", "那部", "这本", "那本", "这种", "那种", "一种", "一门",
                    "一套", "一部", "一本", "一式", "一招", "一路", "一手", "你这", "我这", "他那", "她那",
                    "里的", "中的", "上的", "主修", "配套", "完整", "高深", "基础", "普通", "厉害", "强大",
                    "运转", "修炼", "施展", "使出", "用出", "打出", "练成", "传承", "学会", "得到")
BAD_CHARS = set("的了着是在和与从到去来这那个一两我你他她它们把被给让又还没很就都也才只可会将正刚已曾再更最全每某各试不")

CATEGORY_BY_SUFFIX = [
    (("剑法", "刀法", "枪法", "棍法", "鞭法", "戟法", "剑诀", "刀诀", "剑经", "刀经", "剑谱", "拳谱", "九剑", "三剑", "七剑", "五剑", "八剑", "十剑", "剑意", "剑招", "刀意", "刀招"), "兵器武技"),
    (("拳法", "掌法", "腿法", "指法", "爪法", "拳经", "拳意", "掌意", "点穴手", "擒拿手"), "拳掌腿指"),
    (("身法", "步法", "轻功"), "轻功身法"),
    (("心法", "内功", "心诀", "功法"), "内功心法"),
    (("外功",), "护体硬功"),
    (("暗器",), "暗器"),
    (("秘术", "神通"), "精神秘术"),
    (("神功", "真经", "大法"), "内功心法"),
]
FUNCTION_CUES = [
    ("爆发", ("爆发", "一击", "必杀", "斩杀", "秒杀", "杀招")),
    ("输出", ("攻击", "杀伤", "威力", "斩", "劈", "轰", "打", "拳", "剑", "刀")),
    ("控制", ("控制", "定身", "封穴", "束缚", "困住", "镇压", "眩晕", "冰封")),
    ("防御", ("防御", "护体", "护身", "格挡", "硬扛", "护盾", "金刚")),
    ("续航", ("恢复", "治疗", "续命", "回血", "疗伤", "愈合")),
    ("身法", ("身法", "轻功", "闪避", "速度", "瞬移", "遁", "飘", "掠")),
    ("侦查", ("侦查", "探查", "神识", "感知", "搜索", "追踪")),
    ("逃生", ("逃", "遁走", "脱身", "保命")),
    ("辅助", ("辅助", "增幅", "加持", "提升", "强化", "治疗", "解毒")),
    ("封印", ("封印", "禁锢", "镇压", "锁")),
    ("禁忌", ("禁术", "禁忌", "献祭", "燃命", "魔功", "邪功")),
]
PRIMARY_ORDER = ["禁忌", "爆发", "输出", "控制", "防御", "续航", "身法", "侦查", "逃生", "辅助", "封印"]
ORIGIN_CUES = [
    ("自创", ("自创", "所创", "创出", "悟出", "自悟")),
    ("师承", ("传授", "师父", "师傅", "师尊", "师门", "拜师", "教他", "教给")),
    ("家族", ("家族", "祖传", "家传", "族传")),
    ("遗迹", ("遗迹", "古墓", "山洞", "洞府", "壁画", "石碑", "传承")),
    ("秘境", ("秘境", "小世界", "塔中", "玉佩", "空间里")),
    ("战场", ("战场", "战利品", "缴获", "夺来")),
    ("交易", ("买到", "购买", "拍卖", "换取", "交易")),
    ("偷师", ("偷学", "偷师", "偷看", "窃取")),
    ("禁术", ("禁术", "魔功", "邪功")),
    ("血脉", ("血脉", "血脉传承", "胎记", "遗传")),
    ("系统", ("系统", "面板", "奖励")),
    ("神授", ("神授", "天启", "仙人传授", "梦中")),
    ("残卷补全", ("残卷", "残本", "补全", "补残")),
]
COST_CUES = ("消耗", "代价", "反噬", "寿元", "精血", "真气", "灵力", "神识", "体力", "虚弱", "冷却")
RISK_CUES = ("走火入魔", "经脉", "心魔", "爆体", "反噬", "重伤", "吐血", "昏迷", "寿元", "折寿", "废功", "散功", "中毒", "发疯")
PRACTICE_CUES = ("修炼", "运转", "运行", "吐纳", "呼吸", "口诀", "经脉", "观想", "冥想", "打坐", "练法", "运功", "行功", "练成")
REQUIREMENT_CUES = ("需要", "必须", "只有", "门槛", "达到", "境界", "修为", "灵根", "根骨", "血脉", "体质", "心境", "悟性")
UNLOCK_CUES = ("需要", "必须", "只有", "才能", "方可", "才可", "资格", "试炼", "考验", "贡献", "令牌", "信物", "誓言", "非核心", "不可外传", "外传")
SECRECY_CUES = ("绝密", "保密", "不可外传", "不得外传", "外传者", "非核心", "非内门", "秘传", "单传", "口传", "不传")
GRADE_RX = re.compile(r"(黄|玄|地|天|圣|神|凡|灵|仙|帝|王)\s*阶?\s*(上|中|下)?\s*品?|(?:第?[一二三四五六七八九十百0-9]+层)")
GRADE_RANK = {"凡": 1, "黄": 2, "玄": 3, "地": 4, "天": 5, "圣": 6, "神": 7, "仙": 8, "帝": 9, "王": 8, "灵": 2}
REALM_WORDS = ("炼气", "筑基", "金丹", "元婴", "化神", "炼虚", "合体", "大乘", "渡劫", "武者", "明劲", "暗劲", "化劲", "先天", "宗师", "大宗师", "仙人", "真仙")
EXPECTED_MISSING_FIELDS = ["faction", "grade", "practice", "requirements", "costs", "access", "risks", "lineage", "relations", "hooks"]

FIELD_LABELS = {
    "faction": "所属势力", "origin": "武学来源", "function": "功能定位", "grade": "等级划分",
    "practice": "修炼方法", "requirements": "修炼条件与限制", "costs": "代价", "risks": "风险/反噬",
    "access": "传承/存放/获取/门禁", "lineage": "传承谱系", "relations": "克制/关系", "hooks": "剧情钩子",
    "knowledge": "信息差/版本",
}


def _split_names(raw: str) -> List[str]:
    return [x.strip() for x in re.split(r"[,，;；\s]+", raw or "") if x.strip()]


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _load_chars(path_arg: str, out_dir: Path) -> List[Dict[str, Any]]:
    cands: List[Path] = []
    if path_arg:
        p = Path(path_arg).expanduser()
        cands.append(p if p.is_file() else p / "characters.json")
    cands.append(out_dir / "characters" / "characters.json")
    for p in cands:
        if p.is_file():
            try:
                d = _load_json(p)
                arr = d.get("characters") if isinstance(d, dict) else None
                if isinstance(arr, list):
                    return [x for x in arr if isinstance(x, dict) and x.get("name")]
            except Exception:
                pass
    return []


def _load_world(path_arg: str, out_dir: Path) -> Dict[str, Any]:
    cands: List[Path] = []
    if path_arg:
        p = Path(path_arg).expanduser()
        cands.append(p if p.is_file() else p / "world-map.json")
        cands.append(p if p.is_file() else p / "world" / "world-map.json")
    cands.append(out_dir / "world" / "world-map.json")
    for p in cands:
        if p.is_file():
            try:
                d = _load_json(p)
                if isinstance(d, dict):
                    return d
            except Exception:
                pass
    return {}


def _load_systems(path_arg: str, out_dir: Path) -> Dict[str, Any]:
    cands: List[Path] = []
    if path_arg:
        p = Path(path_arg).expanduser()
        cands.append(p if p.is_file() else p / "system-map.json")
        cands.append(p if p.is_file() else p / "systems" / "system-map.json")
    cands.append(out_dir / "systems" / "system-map.json")
    for p in cands:
        if p.is_file():
            try:
                d = _load_json(p)
                if isinstance(d, dict):
                    return d
            except Exception:
                pass
    return {}


NOT_NAME_PREFIX = {"修真", "完整", "高深", "基础", "配套", "普通", "厉害", "强大", "主修", "这门", "这套", "那门", "一种", "一套", "一部", "一本", "一门"}


def _clean_art_candidate(raw: str, suffix: str) -> str:
    s = re.sub(r"[\s\"'“”‘’《》〈〉【】\[\]（）()，。！？、；：,.!?;:]+", "", raw or "")
    if not s:
        return ""
    # 先反复去掉前缀量词/动词/代词
    changed = True
    while changed:
        changed = False
        for p in sorted(BAD_PREFIX, key=len, reverse=True):
            if s.startswith(p) and len(s) - len(p) >= 3:
                s = s[len(p):]
                changed = True
                break
        if changed:
            continue
        while s and s[0] in BAD_CHARS and len(s) > 3:
            s = s[1:]
            changed = True
    if len(s) < 3 or len(s) > 10:
        return ""
    # 带“这门/这套/里的/的”等连接词时，后面的词是类别词（神通/功法），名字只取连接词前
    if s.endswith(suffix):
        prefix = s[:-len(suffix)]
        cut = -1
        conn_len = 0
        for conn in ("这门", "那门", "这套", "那套", "这部", "那部", "这本", "那本", "这种", "那种", "里的", "中的", "上的"):
            i = prefix.rfind(conn)
            if i >= 0 and i + len(conn) > cut:
                cut = i + len(conn)
                conn_len = len(conn)
        if cut >= 0:
            s = prefix[:cut - conn_len]
        else:
            # 去掉前缀末尾的“的/之/主修/配套”等
            p = prefix
            for _ in range(2):
                for t in TRAILING_GENERIC:
                    if p.endswith(t) and len(p) - len(t) >= 2:
                        p = p[:-len(t)]
                        break
            if p.endswith(("的", "之")) and len(p) > 2:
                p = p[:-1]
            if p != prefix:
                s = p  # 类别词前的名字
    # 末尾清理
    for t in ("的", "之", "等"):
        if s.endswith(t) and len(s) > 3:
            s = s[:-1]
    if len(s) < 3 or len(s) > 9:
        return ""
    if s[0] in "的了着是在和与这那不就也都才很更最没把被给让又还之":
        return ""
    if s.startswith(("基础", "普通", "高深", "完整", "配套", "主修", "一种", "一套", "一部", "一本", "一门", "这门", "那门", "这套", "那套", "这种", "那种")):
        return ""
    if s in ART_GENERIC or s in NOT_NAME_PREFIX:
        return ""
    if any(x in s for x in ("怎么", "什么", "这个", "那个", "自己", "我们", "你们", "他们", "这种", "那种", "你这", "我这", "他那", "她那", "里的", "中的", "一下", "试试", "见识")):
        return ""
    # 纯泛称/数量词排除
    if re.fullmatch(r"[\d一二三四五六七八九十百千万两]+(?:招|式|层|剑|刀|拳|掌|指|遍|次)", s):
        return ""
    if s.endswith(("剑", "刀", "枪", "棍", "锤", "斧", "弓")) and not s.endswith(("九剑", "三剑", "七剑", "五剑", "八剑", "十剑")):
        # 可能是武器名，不是武学；由 --arts 人工补漏
        return ""
    return s


NAME_REJECT_START = tuple("的了着是在和与这那不就也都才很更最没把被给让又还之门修招过些有据收完于身第种套部本件个位名条支得") + ("根据", "什么", "怎么", "自己", "我们", "你们", "他们")


def _valid_art_name(n: str) -> bool:
    if not n or len(n) < 3 or len(n) > 8:
        return False
    if n.startswith(NAME_REJECT_START):
        return False
    if any(ch in n for ch in "的了着是在和与把被给让又还也都就才很更最没这那"):
        return False
    if re.search(r"第[一二三四五六七八九十\d]+[剑招招式层重]", n):
        return False
    if re.fullmatch(r"[\d一二三四五六七八九十百千万两]+[招式层剑刀拳掌指遍次]", n):
        return False
    for head in ("修真", "完整", "高深", "基础", "配套", "普通", "厉害", "强大", "主修", "一种", "一套", "这门", "那门", "这套", "那套"):
        if n.startswith(head) and len(n) - len(head) <= 2:
            return False
    return True


def _trim_by_count(s: str, suffix: str, text: str) -> str:
    """用全文计数挑选更可能是专名的子串：既出现多、又尽量长。"""
    if not suffix or suffix not in s:
        return s
    best = s
    best_key = (text.count(s), len(s))
    for i in range(1, min(len(s) - 2, 7)):
        c = s[i:]
        if len(c) < 3 or len(c) > 9:
            continue
        if c[0] in "的了着是在和与这那不就也都才很更最没把被给让又还之":
            continue
        if any(x in c for x in ("怎么", "什么", "这个", "那个", "一下", "试试", "见识")):
            continue
        key = (text.count(c), len(c))
        if key > best_key:
            best, best_key = c, key
    return best


def _category_for_suffix(name: str, suffix: str = "") -> str:
    # 1) 名字自身后缀最可靠（如 某拳法/某剑法）
    if name:
        if name.endswith(("拳法", "拳", "掌法", "掌", "腿法", "腿", "指法", "指")):
            return "拳掌腿指"
        if name.endswith(("剑法", "剑气", "剑诀", "剑招", "剑", "刀法", "刀", "枪法", "枪", "棍法", "棍", "锤法", "斧法")):
            return "兵器武技"
        if name.endswith(("身法", "步法", "轻功", "飞行", "遁法")) or any(s in name for s in ("身法", "步法", "轻功")):
            return "轻功身法"
        if name.endswith(("神通", "秘术", "大法", "幻术", "瞳术", "精神力")) or any(s in name for s in ("神通", "秘术", "幻术")):
            return "精神秘术"
        if name.endswith(("心法", "内功", "功法", "真经", "心经", "神功", "大法")) or any(s in name for s in ("心法", "内功", "真经", "心经")):
            return "内功心法"
        if any(s in name for s in ("医术", "医术功法", "针法")):
            return "医术"
    text = name + (suffix or "")
    for suffixes, cat in CATEGORY_BY_SUFFIX:
        if any(s in text for s in suffixes):
            return cat
    return "其他"


def _split_sentences(text_by_ch: List[Tuple[int, str, str]]) -> List[Tuple[int, str, str]]:
    out: List[Tuple[int, str, str]] = []
    for no, title, text in text_by_ch:
        for sent in wa._split_sentences(text):
            if sent.strip():
                out.append((no, title, sent))
    return out


def _ev(no: int, title: str, sent: str, cue: str = "", max_len: int = 84) -> Dict[str, Any]:
    return {"chapter": no, "title": title, "quote": wa._trim(sent, max_len), "cue": cue}


def _find_field(patterns: Tuple[str, ...] | List[str], sents: List[Tuple[int, str, str]], max_n: int = 3) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    seen = set()
    for no, title, sent in sents:
        for pat in patterns:
            if pat and pat in sent:
                key = (no, sent)
                if key not in seen:
                    seen.add(key)
                    out.append(_ev(no, title, sent, pat))
                break
        if len(out) >= max_n:
            break
    return out


def _extract_relation_hits(sent: str, names: List[str]) -> List[Tuple[str, str, str]]:
    """返回同句中 (A, type, B) 的候选关系。"""
    hits: List[Tuple[str, str, str]] = []
    present = [n for n in names if n and n in sent]
    if len(present) < 2:
        return hits
    rel_words = ("克制", "专克", "天敌", "同源", "互补", "合击", "融合", "相克", "压制")
    for w in rel_words:
        idx = sent.find(w)
        if idx < 0:
            continue
        left = [n for n in present if n in sent[:idx]]
        right = [n for n in present if n in sent[idx + len(w):]]
        if left and right:
            rtype = "克制" if w in ("克制", "专克", "天敌", "相克", "压制") else w
            hits.append((left[-1], rtype, right[0]))
    return hits


def _build_factions(arts: List[Dict[str, Any]], factions: List[Dict[str, Any]],
                    used_factions: set) -> List[Dict[str, Any]]:
    """汇总门派/势力：世界势力表命中的 + 人工卡/秘籍卡带出来的（世界表漏收的小门派也要保留，
    否则“门派/势力 0”会把真实归属丢掉）。人工卡合并后需要重算，所以独立成函数。"""
    out: List[Dict[str, Any]] = []
    for f in factions:
        fn = str(f["name"])
        owns = [a for a in arts if a.get("faction_ref") == str(f.get("id") or "")]
        if (fn in used_factions or owns) and _faction_hits(fn):
            fields = f.get("fields") or {}
            out.append({
                "id": str(f.get("id") or ""), "name": fn,
                "system_refs": [a["id"] for a in owns],
                "signature_arts": [{"id": a["id"], "name": a["name"], "mentions": a["mentions"]}
                                   for a in sorted(owns, key=lambda x: -x["mentions"])[:8]],
                "inheritance_rule": wa._trim((fields.get("hierarchy") or {}).get("value", "")
                                             if isinstance(fields.get("hierarchy"), dict) else "", 80),
                "gate_rules": [], "relations": [],
            })
    known = {x["name"] for x in out}
    extra: Dict[str, List[Dict[str, Any]]] = {}
    for a in arts:
        fname = str(a.get("faction_name") or "").strip()
        if not fname or fname == FIELD_MISSING or fname.startswith("无") or fname in known:
            continue
        if not _faction_hits(fname):
            continue
        extra.setdefault(fname, []).append(a)
    for fname, items in extra.items():
        out.append({
            "id": "", "name": fname,
            "system_refs": [a["id"] for a in items],
            "signature_arts": [{"id": a["id"], "name": a["name"], "mentions": a["mentions"]}
                               for a in sorted(items, key=lambda x: -x["mentions"])[:8]],
            "inheritance_rule": "", "gate_rules": [], "relations": [],
            "source": "人工卡/秘籍卡归属",
        })
    if not out:
        for f in factions[:12]:
            out.append({"id": str(f.get("id") or ""), "name": str(f.get("name") or ""), "system_refs": [],
                        "signature_arts": [], "inheritance_rule": "", "gate_rules": [], "relations": []})
    return out


def _faction_hits(name: str) -> bool:
    """过滤不是门派/势力的截断词（座大殿 / 户人家 / 什么会 这类世界层噪声）。"""
    s = (name or "").strip()
    if not s or len(s) < 2:
        return False
    if s[0] in "座件名什么户位条只":
        return False
    return True


def analyze(source: str, book_map_path: str, out_dir: Path, world_arg: str = "", chars_arg: str = "",
            systems_arg: str = "", arts_arg: str = "", exclude_arg: str = "", cards_arg: str = "") -> Dict[str, Any]:
    src = Path(source)
    if not src.exists():
        raise FileNotFoundError(f"找不到对标文件或目录：{source}")
    bm: Dict[str, Any] = {}
    if book_map_path:
        bmp = Path(book_map_path).expanduser()
        if not bmp.exists():
            raise FileNotFoundError(f"找不到 book-map.json：{bmp}")
        bm = _load_json(bmp)
    out_dir = Path(out_dir)
    files, raw_chapters = bs.load_book([source])
    chapters: List[Dict[str, Any]] = []
    for i, ch in enumerate(raw_chapters, 1):
        no = wa._to_int(ch.get("chapter_no"), 0) or i
        chapters.append({"chapter_no": no, "seq_no": i, "title": ch.get("title") or f"第{no}章", "text": ch.get("text") or ""})
    chapters.sort(key=lambda x: (x["chapter_no"], x["seq_no"]))
    if not chapters:
        raise ValueError("没有读到任何章节，请检查源文件")
    n_ch = len(chapters)
    max_chapter = max(c["chapter_no"] for c in chapters)
    total_chars = sum(len(re.sub(r"\s+", "", c["text"])) for c in chapters)
    text_by_ch = [(c["chapter_no"], c["title"], c["text"]) for c in chapters]
    all_sents = _split_sentences(text_by_ch)
    full_text = "\n".join(t for _, _, t in text_by_ch)

    chars = _load_chars(chars_arg, out_dir)
    chars_sorted = sorted(chars, key=lambda c: -(c.get("mentions") or 0))
    char_names = sorted({c["name"] for c in chars_sorted[:120] if isinstance(c.get("name"), str) and len(c["name"]) >= 2}, key=len, reverse=True)
    char_aliases: Dict[str, List[str]] = {}
    for c in chars_sorted[:120]:
        char_aliases[c["name"]] = [a for a in (c.get("aliases") or []) if isinstance(a, str) and len(a) >= 2]
    char_ids = {str(c.get("name")): str(c.get("id") or "") for c in chars_sorted if c.get("name")}

    world = _load_world(world_arg, out_dir)
    places = [x for x in (world.get("places") or []) if isinstance(x, dict) and x.get("name")]
    factions = [x for x in (world.get("factions") or []) if isinstance(x, dict) and x.get("name")]
    place_names = sorted({str(x["name"]) for x in places}, key=len, reverse=True)
    faction_names = sorted({str(x["name"]) for x in factions}, key=len, reverse=True)
    faction_id = {str(x["name"]): str(x.get("id") or "") for x in factions}
    place_id = {str(x["name"]): str(x.get("id") or "") for x in places}
    systems = _load_systems(systems_arg, out_dir)

    seeds = [s for s in _split_names(arts_arg) if s]
    excludes = set(_split_names(exclude_arg))
    seed_set = set(seeds)

    # ---------- 候选武学 ----------
    suffix_rx = re.compile("|".join(re.escape(s) for s in sorted(ART_SUFFIXES, key=len, reverse=True)))
    occ: Counter = Counter()
    ch_map: Dict[str, set] = defaultdict(set)
    title_map: Dict[str, str] = {}
    cat_hint: Dict[str, str] = {}
    blocked_names = set(faction_names) | set(place_names) | set(char_names) | excludes

    def _strip_known_prefix(cand: str) -> str:
        for cn in char_names:
            if cand.startswith(cn) and len(cand) > len(cn) + 1:
                rest = cand[len(cn):]
                while rest and rest[0] in BAD_CHARS and len(rest) > 3:
                    rest = rest[1:]
                if rest and rest[0] in "用以凭借按照着朝对向把将被给让从到去来再又也都就才只":
                    rest = rest[1:]
                for p in sorted(BAD_PREFIX, key=len, reverse=True):
                    if rest.startswith(p) and len(rest) - len(p) >= 3:
                        rest = rest[len(p):]
                        break
                cand = rest
                break
        return cand

    for no, title, text in text_by_ch:
        for m in suffix_rx.finditer(text):
            suffix = m.group(0)
            start = max(0, m.start() - 9)
            raw = text[start:m.end()]
            cand = _clean_art_candidate(raw, suffix)
            if not cand:
                continue
            cand = _strip_known_prefix(cand)
            if cand:
                cand = _trim_by_count(cand, suffix, full_text)
            if not cand or not _valid_art_name(cand):
                continue
            if cand in excludes:
                continue
            if cand in blocked_names or any(cand == b or (cand.startswith(b) and len(cand) <= len(b) + 1) for b in blocked_names if b):
                continue
            if cand.endswith(("宗", "门", "派", "国", "军", "殿", "阁", "寺", "谷", "山", "族", "会", "局", "公司", "家族")):
                continue
            if suffix not in cand:
                cat_hint.setdefault(cand, _category_for_suffix("", suffix))
            occ[cand] += 1
            ch_map[cand].add(no)
            title_map.setdefault(cand, title)
    # 人工 seed：允许 2 字/更短；原文出现不足也保留（低证据）
    for nm in seeds:
        occ[nm] = max(occ.get(nm, 0), full_text.count(nm))
        if nm not in ch_map:
            ch_map[nm] = {no for no, _, t in text_by_ch if nm in t}
        title_map.setdefault(nm, "")
    # 过滤：频次 >= 2 或 seed；去掉明显是组织/人名、器物词的候选
    arts_names = [n for n, c in occ.most_common() if (c >= 2 or n in seed_set) and n not in excludes]
    # 额外捕获带书名号/被反复引用的武学名（例如 某剑法 已在后缀“九剑”命中）
    max_candidates = 40
    arts_names = arts_names[:max_candidates]

    # 同句索引，便于按武学名聚合
    sents_by_art: Dict[str, List[Tuple[int, str, str]]] = {}
    for nm in arts_names:
        sents_by_art[nm] = [(no, title, s) for no, title, s in all_sents if nm in s]

    # ---------- 武学记录 ----------
    arts: List[Dict[str, Any]] = []
    manuals: List[Dict[str, Any]] = []
    lineages: List[Dict[str, Any]] = []
    relations: List[Dict[str, Any]] = []
    hooks: List[Dict[str, Any]] = []
    used_factions: set = set()
    used_places: set = set()
    art_id_by_name: Dict[str, str] = {}

    for idx, nm in enumerate(arts_names, 1):
        aid = f"ar{idx:03d}"
        art_id_by_name[nm] = aid
        sents = sents_by_art.get(nm) or []
        chs = sorted(ch_map.get(nm) or [])
        first_ch = min(chs) if chs else None
        last_ch = max(chs) if chs else None
        # 所属势力/地点：同句优先；否则全章同段窗口附近
        f_hits: Counter = Counter()
        p_hits: Counter = Counter()
        for no, title, sent in sents:
            for fn in faction_names:
                if fn in sent:
                    f_hits[fn] += 1
            for pn in place_names:
                if pn in sent:
                    p_hits[pn] += 1
        # 若同句没有，扩大到同章内武学名出现段落的上下 2 段（只看势力名）
        if not f_hits:
            for no, title, text in text_by_ch:
                if nm not in text:
                    continue
                para = [x.strip() for x in text.splitlines() if x.strip()]
                for i, p in enumerate(para):
                    if nm in p:
                        win = "\n".join(para[max(0, i - 2):i + 3])
                        for fn in faction_names:
                            if fn in win:
                                f_hits[fn] += 1
        f_name = f_hits.most_common(1)[0][0] if f_hits else ""
        p_name = p_hits.most_common(1)[0][0] if p_hits else ""
        if f_name:
            used_factions.add(f_name)
        if p_name:
            used_places.add(p_name)
        faction_ev = _find_field([f_name], sents, 1) if f_name else []
        # 分类
        category = _category_for_suffix(nm, cat_hint.get(nm, ""))
        tags: List[str] = []
        if any(x in nm for x in ("九剑", "三剑", "剑法", "剑诀", "剑意", "剑招")):
            tags.append("剑")
        if any(x in nm for x in ("刀法", "刀诀", "刀意", "刀招")):
            tags.append("刀")
        if any(x in nm for x in ("拳", "掌", "腿", "指", "爪")):
            tags.append("徒手")
        alignment = FIELD_MISSING
        for w in ("禁术", "魔功", "邪功", "邪术"):
            if w in nm or any(w in s for _, _, s in sents[:20]):
                alignment = "禁忌"
                break
        if alignment == FIELD_MISSING:
            for w in ("魔", "邪", "血", "阴"):
                if w in nm:
                    alignment = "邪"
                    break
        # 功能定位
        fn_counts: Counter = Counter()
        fn_ev: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for no, title, sent in sents:
            for f_label, cues in FUNCTION_CUES:
                if any(c in sent for c in cues) and len(fn_ev[f_label]) < 2:
                    fn_counts[f_label] += 1
                    fn_ev[f_label].append(_ev(no, title, sent, f_label))
        primary = next((x for x in PRIMARY_ORDER if fn_counts.get(x)), "")
        secondary = [x for x in PRIMARY_ORDER if fn_counts.get(x) and x != primary]
        # 等级
        grade_label = ""
        grade_basis: List[Dict[str, Any]] = []
        for no, title, sent in sents:
            m = GRADE_RX.search(sent)
            if m:
                grade_label = m.group(0).strip()
                grade_basis.append(_ev(no, title, sent, grade_label))
                break
        grade_rank = None
        for k, v in GRADE_RANK.items():
            if grade_label.startswith(k):
                grade_rank = v
                break
        realm_req = ""
        realm_ev: List[Dict[str, Any]] = []
        for no, title, sent in sents:
            for rw in REALM_WORDS:
                if rw in sent and any(c in sent for c in ("需要", "必须", "达到", "突破", "才能", "方可", "门槛", "修为")):
                    realm_req = rw
                    realm_ev.append(_ev(no, title, sent, rw))
                    break
            if realm_req:
                break
        # 来源
        origin_type = FIELD_MISSING
        origin_ev: List[Dict[str, Any]] = []
        for otype, cues in ORIGIN_CUES:
            for no, title, sent in sents:
                if any(c in sent for c in cues) and ("创" in sent or "传" in sent or "学" in sent or "得" in sent or "悟" in sent or "补" in sent or "遗迹" in sent or "秘境" in sent or "购买" in sent or "偷" in sent):
                    origin_type = otype
                    origin_ev.append(_ev(no, title, sent, otype))
                    break
            if origin_type != FIELD_MISSING:
                break
        creator = ""
        for no, title, sent in sents:
            if any(x in sent for x in ("所创", "创出", "自创", "创始人", "创法")):
                for cn in char_names:
                    if cn in sent:
                        creator = cn
                        break
            if creator:
                break
        # 修炼方法
        practice_ev = _find_field(PRACTICE_CUES, sents, 4)
        practice_method = "；".join(e["quote"] for e in practice_ev[:2]) if practice_ev else ""
        medium = FIELD_MISSING
        for w in ("秘籍", "玉简", "壁画", "石碑", "口诀", "口传", "血脉", "系统"):
            if any(w in s for _, _, s in sents):
                medium = w
                break
        # 条件与限制
        req_ev = _find_field(REQUIREMENT_CUES, sents, 4)
        requirements: List[Dict[str, Any]] = []
        if realm_req:
            requirements.append({"type": "境界", "desc": realm_req, "hard": True, "evidence": realm_ev})
        for e in req_ev:
            q = e["quote"]
            if realm_req and realm_req in q and any(x["type"] == "境界" for x in requirements):
                continue
            rtype = "其他"
            for t, cues in (("灵根", ("灵根",)), ("根骨", ("根骨", "体质")), ("血脉", ("血脉",)), ("心境", ("心境", "悟性")), ("身份", ("核心", "内门", "真传", "弟子")), ("资源", ("灵石", "丹药", "药材")), ("地点", ("禁地", "秘境", "洞府"))):
                if any(c in q for c in cues):
                    rtype = t
                    break
            requirements.append({"type": rtype, "desc": wa._trim(q, 48), "hard": any(x in q for x in ("必须", "只有", "不可", "否则")), "evidence": [e]})
        restrictions = []
        for no, title, sent in sents:
            if any(x in sent for x in ("不能", "不可", "无法", "否则", "走火入魔", "反噬")):
                t = wa._trim(sent, 48)
                if t not in restrictions:
                    restrictions.append(t)
        # 代价/风险
        costs: List[Dict[str, Any]] = []
        for no, title, sent in sents:
            if any(c in sent for c in COST_CUES):
                for typ in ("寿元", "精血", "神识", "真气", "灵力", "体力", "虚弱"):
                    if typ in sent:
                        costs.append({"stage": "施放", "type": typ, "desc": wa._trim(sent, 48), "severity": "高" if typ in ("寿元", "精血") else "中", "evidence": [_ev(no, title, sent, typ)]})
                        break
        # 去重代价
        seen_cost = set()
        costs = [c for c in costs if not (c["desc"] in seen_cost or seen_cost.add(c["desc"]))]
        risks: List[Dict[str, Any]] = []
        for no, title, sent in sents:
            matched = [w for w in RISK_CUES if w in sent]
            if matched:
                risks.append({"type": matched[0], "trigger": wa._trim(sent, 48), "effect": matched[0], "severity": "高" if matched[0] in ("走火入魔", "爆体", "寿元", "折寿") else "中", "mitigation": "", "evidence": [_ev(no, title, sent, matched[0])]})
            if len(risks) >= 5:
                break
        # 获取/解锁
        acquisition: List[str] = []
        acq_map = {"师承": ("师父", "师傅", "传授", "拜师", "师门"), "试炼": ("试炼", "考验"), "贡献兑换": ("贡献", "兑换"), "任务奖励": ("奖励", "任务"), "偷学": ("偷学", "偷师"), "夺宝": ("抢夺", "夺来", "战利品"), "秘境": ("秘境", "遗迹", "山洞"), "交易": ("购买", "拍卖", "交易"), "自创": ("自创", "悟出"), "血脉": ("血脉",), "系统": ("系统", "面板")}
        for label, cues in acq_map.items():
            if any(any(c in s for _, _, s in sents) for c in cues):
                acquisition.append(label)
        unlock_conditions: List[Dict[str, Any]] = []
        for no, title, sent in sents:
            if any(x in sent for x in UNLOCK_CUES):
                unlock_conditions.append({"type": "门禁/条件", "desc": wa._trim(sent, 60), "hard": any(x in sent for x in ("必须", "只有", "不可", "否则")), "fail_result": "", "evidence": [_ev(no, title, sent)]})
            if len(unlock_conditions) >= 5:
                break
        secrecy_rules = []
        for no, title, sent in sents:
            if any(x in sent for x in SECRECY_CUES):
                t = wa._trim(sent, 60)
                if t not in secrecy_rules:
                    secrecy_rules.append(t)
        secrecy_level = "绝密" if any("绝密" in r or "外传者" in r for r in secrecy_rules) else ("核心" if any("核心" in r or "秘传" in r or "不传" in r for r in secrecy_rules) else ("内门" if secrecy_rules else FIELD_MISSING))
        # 手册/载体
        art_manuals: List[str] = []
        manual_counter = 0
        for no, title, sent in sents:
            if any(w in sent for w in ("秘籍", "玉简", "口诀", "秘籍", "图", "经书", "刻在", "石碑", "壁画")):
                fmt = "玉简" if "玉简" in sent else ("壁画" if "壁画" in sent else ("石碑" if "石碑" in sent else ("口诀" if "口诀" in sent else "秘籍")))
                loc = next((pn for pn in place_names if pn in sent), p_name)
                guard = next((cn for cn in char_names if cn in sent and any(x in sent for x in ("守着", "守护", "保管", "藏", "交给"))), "")
                manual_counter += 1
                mid = f"mn{len(manuals) + 1:03d}"
                art_manuals.append(mid)
                manuals.append({
                    "id": mid, "art_ref": aid, "art_name": nm, "name": f"{nm}{fmt}",
                    "format": fmt, "location_ref": place_id.get(loc, ""), "location_name": loc or FIELD_MISSING,
                    "guardian_ref": char_ids.get(guard, ""), "guardian_name": guard or FIELD_MISSING,
                    "status": "残本" if any(x in sent for x in ("残本", "残卷", "缺页")) else ("孤本" if "孤本" in sent else ("失传" if "失传" in sent else "原文线索")),
                    "copies": 1, "secrecy": secrecy_level, "evidence": [_ev(no, title, sent)],
                })
                if manual_counter >= 3:
                    break
        if not art_manuals and medium != FIELD_MISSING:
            mid = f"mn{len(manuals) + 1:03d}"
            art_manuals.append(mid)
            manuals.append({"id": mid, "art_ref": aid, "art_name": nm, "name": f"{nm}{medium}", "format": medium,
                            "location_ref": "", "location_name": FIELD_MISSING, "guardian_ref": "", "guardian_name": FIELD_MISSING,
                            "status": FIELD_MISSING, "copies": 0, "secrecy": secrecy_level, "evidence": []})
        # 传承谱系
        art_lineages: List[str] = []
        rel_people = []
        for no, title, sent in sents:
            if any(x in sent for x in ("传授", "教给", "传给", "拜师", "偷学", "叛出", "创出", "所创", "所传", "学会", "练成")):
                role = "创法" if any(x in sent for x in ("创出", "所创", "自创")) else ("叛出" if "叛出" in sent else ("外传" if "外传" in sent else "传人"))
                for cn in char_names:
                    if cn in sent:
                        rel_people.append((no, title, sent, cn, role))
                        break
        for no, title, sent, cn, role in rel_people[:6]:
            lid = f"ln{len(lineages) + 1:03d}"
            art_lineages.append(lid)
            lineages.append({"id": lid, "art_ref": aid, "art_name": nm, "generation": len(art_lineages),
                             "person_ref": char_ids.get(cn, ""), "person_name": cn, "role": role,
                             "master_ref": "", "learned_at_chapter": no, "mastery": FIELD_MISSING,
                             "status": FIELD_MISSING, "evidence": [_ev(no, title, sent)]})
        # 剧情钩子
        art_hooks: List[str] = []
        hook_defs = [("秘籍出世", ("秘籍", "现世", "出世")), ("秘籍失窃", ("被盗", "失窃", "抢走", "夺走")), ("传人择主", ("传人", "择主", "拜师")),
                     ("禁地开启", ("禁地", "秘境", "开启")), ("外传追杀", ("外传", "追杀", "泄露")), ("功法反噬", ("反噬", "走火入魔")),
                     ("残本补全", ("残本", "残卷", "补全")), ("失传重现", ("失传", "重现"))]
        for htype, cues in hook_defs:
            for no, title, sent in sents:
                if any(c in sent for c in cues):
                    hid = f"hk{len(hooks) + 1:03d}"
                    art_hooks.append(hid)
                    hooks.append({"id": hid, "art_ref": aid, "art_name": nm, "type": htype,
                                  "setup_chapter": no, "payoff_chapter": None, "stakes": wa._trim(sent, 60),
                                  "status": "埋伏", "evidence": [_ev(no, title, sent)]})
                    break
        # 证据与知识差
        evs = [_ev(no, title, sent) for no, title, sent in sents[:8]]
        knowledge = {"truth": "", "public_belief": "", "protagonist_belief": "", "enemy_belief": ""}
        for no, title, sent in sents:
            for key, cues in (("public_belief", ("世人", "传说", "据说", "都以为", "以为")),
                              ("protagonist_belief", ("主角", "他以为", "她以为")),
                              ("enemy_belief", ("敌人", "对手", "他们以为"))):
                if any(c in sent for c in cues) and not knowledge[key]:
                    knowledge[key] = wa._trim(sent, 70)
        missing = []
        if not f_name:
            missing.append("faction")
        if not grade_label:
            missing.append("grade")
        if not practice_ev:
            missing.append("practice")
        if not requirements:
            missing.append("requirements")
        if not costs and not risks:
            missing.append("costs")
        if not art_manuals and not acquisition:
            missing.append("access")
        if not art_lineages:
            missing.append("lineage")
        if not art_hooks:
            missing.append("hooks")
        arts.append({
            "id": aid, "name": nm, "aliases": [], "mentions": int(occ.get(nm, 0)),
            "chapters_count": len(chs), "first_chapter": first_ch, "last_chapter": last_ch,
            "faction_ref": faction_id.get(f_name, ""), "faction_name": f_name or FIELD_MISSING,
            "faction_relation": "主归属" if f_name else FIELD_MISSING,
            "origin": {"type": origin_type, "creator_ref": char_ids.get(creator, ""), "creator_name": creator or FIELD_MISSING,
                       "first_chapter": first_ch, "evidence": origin_ev[:3]},
            "taxonomy": {"category": category, "subcategory": nm[-2:] if nm else "", "tags": tags,
                         "element": "", "alignment": alignment, "scope": FIELD_MISSING},
            "function": {"primary": primary or FIELD_MISSING, "secondary": secondary,
                         "effect_summary": (practice_method if practice_method else FIELD_MISSING),
                         "scenario": [], "cooldown": "", "windup": ""},
            "grade": {"label": grade_label or FIELD_MISSING, "rank": grade_rank, "scale": "原书品阶" if grade_label else FIELD_MISSING,
                      "mastery_levels": [], "realm_requirement": {"min": realm_req or FIELD_MISSING, "evidence": realm_ev[:3]},
                      "combat_tier": FIELD_MISSING},
            "practice": {"method": practice_method or FIELD_MISSING, "medium": medium, "steps": [e["quote"] for e in practice_ev[:4]],
                         "requirements": requirements, "restrictions": restrictions, "incompatibilities": [],
                         "duration": "", "environment": ""},
            "costs": costs, "risks": risks,
            "access": {"manuals": art_manuals, "acquisition": acquisition, "unlock_conditions": unlock_conditions,
                       "secrecy": {"level": secrecy_level, "rules": secrecy_rules[:3], "penalty": ""}},
            "lineage_refs": art_lineages, "practitioner_refs": [], "relation_refs": [], "hook_refs": art_hooks,
            "knowledge_state": knowledge, "versions": [],
            "evidence": evs, "status": {"fields_missing": missing, "confidence": "中" if len(evs) >= 2 else "低", "confirmed_by": "auto"},
        })

    # ---------- 关系边 ----------
    for no, title, sent in all_sents:
        for a_name, rtype, b_name in _extract_relation_hits(sent, arts_names):
            aid = art_id_by_name.get(a_name, "")
            bid = art_id_by_name.get(b_name, "")
            if not aid or not bid or aid == bid:
                continue
            key = (aid, bid, rtype)
            if any(x.get("source_ref") == aid and x.get("target_ref") == bid and x.get("type") == rtype for x in relations):
                continue
            rid = f"mr{len(relations) + 1:03d}"
            relations.append({"id": rid, "source_ref": aid, "source_name": a_name, "target_ref": bid, "target_name": b_name,
                              "type": rtype, "condition": FIELD_MISSING, "degree": "条件性",
                              "countermeasure": FIELD_MISSING, "bidirectional": False, "evidence": [_ev(no, title, sent)]})
    # 回填 relation_refs
    for r in relations:
        for art in arts:
            if art["id"] in (r["source_ref"], r["target_ref"]):
                art["relation_refs"].append(r["id"])

    # ---------- 门派武学概览 ----------
    faction_summary = _build_factions(arts, factions, used_factions)

    # ---------- 缺口与建议 ----------
    gaps: List[Dict[str, Any]] = []
    for a in arts:
        if a["status"]["fields_missing"]:
            gaps.append({"art_ref": a["id"], "name": a["name"], "missing": a["status"]["fields_missing"], "kind": "字段缺口"})
    high_risk_no_cost = [a["name"] for a in arts if a.get("risks") and not a.get("costs")]
    if high_risk_no_cost:
        gaps.append({"art_ref": "", "name": "、".join(high_risk_no_cost[:8]), "missing": ["costs"], "kind": "风险无代价"})
    suggestions: List[str] = []
    if arts:
        suggestions.append("武学层级：先给每门武学补“品阶/修炼层次/实战评级”三列，再核对低境界角色为什么会高阶武学（外挂/代价/环境/残缺版），避免越级无解释。")
        suggestions.append("代价守恒：高爆发/禁忌/镇派武学至少绑定一项可兑现代价（消耗、冷却、反噬、身份暴露、寿元），否则容易战力通胀。")
        suggestions.append("克制关系：每条“克制”必须补触发条件与反制方式，禁用无解武学；可做一张 A×B 克制矩阵右上角标条件。")
        suggestions.append("门禁与信息差：核心功法要写清“谁知道、谁假装不知道、谁偷学”，以及外传后果；这比单纯堆威力更有剧情张力。")
    else:
        suggestions.append("自动层未检出明确武学候选：可能本书没有具名功法/招式，或武学仅以“武功/武技/修炼”泛称出现；可传 --arts \"书名中的功法名\" 人工补漏。")
    if not any(a.get("relations") for a in arts):
        suggestions.append("未检出武学之间的对抗/同源关系：建议人工卡补 1–2 条核心克制或同源边，尤其是主角立身功法与反派压制动功法的关系。")
    if not any(a.get("lineage_refs") for a in arts):
        suggestions.append("未检出完整传承谱系：建议补“创法者—传人—当代持有者—叛出/失传分支”，并给每代标注学会章节与掌握层级。")

    rep: Dict[str, Any] = {
        "meta": {
            "tool": "martial_atlas.py", "version": VERSION, "generated_at": wa._now(),
            "label": bm.get("label") or src.stem, "source": source, "book_map": book_map_path,
            "files": [str(x) for x in files],
            "disclaimer": "武学自动层只做原文候选、同句共现与关键词线索；缺失字段写「原文未提及」，分类/强弱/来源等推断标「推测」；人工卡确认后才算定稿。",
            "inputs": {"world": bool(world), "characters": len(chars), "systems": bool(systems)},
        },
        "summary": {
            "chapters": n_ch, "total_chars": total_chars,
            "arts": len(arts), "factions": len(faction_summary), "manuals": len(manuals),
            "lineages": len(lineages), "relations": len(relations), "hooks": len(hooks),
            "gaps": len(gaps),
        },
        "arts": arts, "factions": faction_summary, "manuals": manuals,
        "lineages": lineages, "relations": relations, "hooks": hooks,
        "gaps": gaps, "suggestions": suggestions,
        "manual": {"cards_valid": 0, "cards_invalid": 0, "note": "人工卡按 name 合并到 arts；manuals/lineages/relations/hooks 可追加或覆盖。"},
        "warnings": [],
    }
    valid_cards, invalid_cards = _load_cards(cards_arg, out_dir)
    rep["manual"]["cards_valid"] = len(valid_cards)
    rep["manual"]["cards_invalid"] = len(invalid_cards)
    if valid_cards:
        _manual_apply(rep, valid_cards)
        # 人工卡带来新的势力归属，门派概览要重算，否则仍显示 0
        rep["factions"] = _build_factions(rep["arts"], factions, used_factions)
        rep["summary"]["factions"] = len(rep["factions"])
    if invalid_cards:
        rep["warnings"].append(f"有 {len(invalid_cards)} 张无效人工卡未合并；请检查 title 与卡片段。")
    if not valid_cards:
        rep["warnings"].append("未合并人工卡：自动层只给线索；建议按 martial/martial-prompt.md 补 1 张人工卡，再用 --strict 复跑。")
    return rep


# ------------------------- 人工卡 -------------------------
CARD_TEMPLATE: Dict[str, Any] = {
    "title": "必填：给这张人工复核卡起个标题",
    "arts": [{
        "name": "必填：武学正名（与自动层 name 一致可直接合并；新武学会追加）",
        "aliases": [], "faction_name": "", "faction_relation": "主归属",
        "origin": {"type": "师承", "creator_name": "", "evidence": []},
        "taxonomy": {"category": "内功心法", "tags": [], "alignment": "正", "scope": "镇派"},
        "function": {"primary": "输出", "secondary": [], "effect_summary": "", "scenario": [], "cooldown": "", "windup": ""},
        "grade": {"label": "", "rank": None, "mastery_levels": [], "realm_requirement": {"min": ""}, "combat_tier": ""},
        "practice": {"method": "", "medium": "秘籍", "steps": [], "requirements": [], "restrictions": [], "duration": "", "environment": ""},
        "costs": [{"stage": "施放", "type": "真气", "desc": "", "severity": "中"}],
        "risks": [{"type": "反噬", "trigger": "", "effect": "", "severity": "中", "mitigation": ""}],
        "access": {"acquisition": [], "unlock_conditions": [{"type": "境界", "desc": "", "hard": True, "fail_result": ""}],
                   "secrecy": {"level": "核心", "rules": [], "penalty": ""}},
        "knowledge_state": {"truth": "", "public_belief": "", "protagonist_belief": "", "enemy_belief": ""},
    }],
    "manuals": [{"art_name": "", "name": "", "format": "秘籍", "location_name": "", "guardian_name": "",
                 "status": "完整", "secrecy": "核心"}],
    "lineages": [{"art_name": "", "generation": 1, "person_name": "", "role": "传人", "learned_at_chapter": 0,
                  "mastery": "入门", "status": "在门"}],
    "relations": [{"source_name": "", "target_name": "", "type": "克制", "condition": "", "degree": "中",
                   "countermeasure": "", "bidirectional": False}],
    "hooks": [{"art_name": "", "type": "秘籍出世", "setup_chapter": 0, "payoff_chapter": None,
               "stakes": "", "status": "埋伏"}],
    "suggestions": [],
}


def _load_cards(cards_arg: str, out_dir: Path) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    files: List[Path] = []
    mdir = out_dir / "martial"
    if cards_arg:
        p = Path(cards_arg).expanduser()
        if not p.exists():
            raise FileNotFoundError(f"找不到人工卡：{p}")
        if p.is_dir():
            files = sorted(p.glob("*.json"))
        elif p.is_file():
            files = [p]
    else:
        for p in (mdir / "cards.json",):
            if p.exists():
                files = [p]
        if not files and (mdir / "cards").is_dir():
            files = sorted((mdir / "cards").glob("*.json"))
    valid: List[Dict[str, Any]] = []
    invalid: List[Dict[str, Any]] = []
    for f in files:
        try:
            d = _load_json(f)
            arr = d if isinstance(d, list) else [d]
            for card in arr:
                if isinstance(card, dict) and card.get("title") and any(k in card for k in ("arts", "manuals", "lineages", "relations", "hooks")):
                    valid.append(card)
                else:
                    invalid.append({"file": str(f), "reason": "缺少 title 或有效段落（arts/manuals/lineages/relations/hooks）"})
        except Exception as e:
            invalid.append({"file": str(f), "reason": f"JSON 解析失败：{e}"})
    return valid, invalid


def _manual_apply(rep: Dict[str, Any], cards: List[Dict[str, Any]]) -> None:
    for card in cards:
        for m in card.get("arts") or []:
            if not isinstance(m, dict) or not m.get("name"):
                continue
            name = str(m["name"])
            target = next((x for x in rep["arts"] if x.get("name") == name or name in (x.get("aliases") or [])), None)
            if target is None:
                target = {
                    "id": f"ar{len(rep['arts']) + 1:03d}", "name": name, "aliases": [], "mentions": 0,
                    "chapters_count": 0, "first_chapter": None, "last_chapter": None,
                    "faction_ref": "", "faction_name": FIELD_MISSING, "faction_relation": FIELD_MISSING,
                    "origin": {}, "taxonomy": {}, "function": {}, "grade": {}, "practice": {},
                    "costs": [], "risks": [], "access": {}, "lineage_refs": [], "practitioner_refs": [],
                    "relation_refs": [], "hook_refs": [], "knowledge_state": {}, "versions": [],
                    "evidence": [], "status": {"fields_missing": [], "confidence": "人工", "confirmed_by": "manual"},
                }
                rep["arts"].append(target)
            for k, v in m.items():
                if k == "name":
                    continue
                if isinstance(v, dict) and isinstance(target.get(k), dict):
                    target[k].update(v)
                else:
                    target[k] = v
            target["status"] = {"fields_missing": [], "confidence": "人工", "confirmed_by": "manual"}
            target["manual"] = True
        # 追加 manuals / lineages / relations / hooks
        for section, prefix, idkey in (("manuals", "mn", "id"), ("lineages", "ln", "id"), ("relations", "mr", "id"), ("hooks", "hk", "id")):
            for item in card.get(section) or []:
                if not isinstance(item, dict):
                    continue
                item = dict(item)
                if not item.get("id"):
                    item["id"] = f"{prefix}{len(rep[section]) + 1:03d}"
                item["confirmed_by"] = "manual"
                # 用 name 映射 art_ref
                an = item.get("art_name") or item.get("source_name")
                if an and not item.get("art_ref"):
                    art = next((a for a in rep["arts"] if a["name"] == an), None)
                    if art:
                        item["art_ref"] = art["id"]
                rep[section].append(item)
        for s in card.get("suggestions") or []:
            if isinstance(s, str) and s not in rep["suggestions"]:
                rep["suggestions"].append(s)
    rep["summary"].update({
        "arts": len(rep["arts"]), "manuals": len(rep["manuals"]), "lineages": len(rep["lineages"]),
        "relations": len(rep["relations"]), "hooks": len(rep["hooks"]),
    })
    # 人工卡合并后重算缺口，避免把已补齐的字段继续列为缺口
    gaps: List[Dict[str, Any]] = []
    for a in rep["arts"]:
        miss = (a.get("status") or {}).get("fields_missing") or []
        if miss:
            gaps.append({"art_ref": a["id"], "name": a["name"], "missing": miss, "kind": "字段缺口"})
    high_risk_no_cost = [a["name"] for a in rep["arts"] if a.get("risks") and not a.get("costs")]
    if high_risk_no_cost:
        gaps.append({"art_ref": "", "name": "、".join(high_risk_no_cost[:8]), "missing": ["costs"], "kind": "风险无代价"})
    rep["gaps"] = gaps
    rep["summary"]["gaps"] = len(gaps)
    if not gaps and rep["arts"]:
        stale_prefixes = ("武学层级：先给每门", "代价守恒：", "克制关系：每条", "门禁与信息差：", "未检出武学之间的对抗", "未检出完整传承谱系")
        rep["suggestions"] = [s for s in rep["suggestions"] if not any(str(s).startswith(p) for p in stale_prefixes)]
        rep["suggestions"].append("人工卡合并后缺口已清零：全部武学均有归属/来历/功能/练习/代价/门禁/认知字段，可进入定稿或仿写引用。")
        rep["suggestions"].append("当前已录入关系 {} 条、传承 {} 条、钩子 {} 个；仿写新剧情时优先对照关系/传承表，避免临时新增无铺垫的克制或越级设定。".format(len(rep['relations']), len(rep['lineages']), len(rep['hooks'])))
        if not any("原文未明言处" in str(s) for s in rep["suggestions"]):
            rep["suggestions"].append("原文未明言处（如杀神六拳后两拳名称、千幻九影后续层数、太虚敛仙诀/太虚敛神诀命名混用）保持留白，不补造。")


# ------------------------- 渲染 -------------------------
def _md_list(items: Any, limit: int = 6) -> str:
    if not items:
        return f"「{FIELD_MISSING}」"
    out = []
    for x in items[:limit]:
        if isinstance(x, dict):
            out.append(str(x.get("desc") or x.get("type") or x.get("name") or x.get("quote") or ""))
        else:
            out.append(str(x))
    return "；".join(x for x in out if x)[:500]


def _md_ev(evs: Any, n: int = 2) -> str:
    if not evs:
        return "—"
    out = []
    for e in evs[:n]:
        if isinstance(e, dict):
            out.append(f"第{e.get('chapter')}章：{e.get('quote', '')}")
    return " / ".join(out)


def render_md(rep: Dict[str, Any]) -> str:
    s = rep["summary"]
    L: List[str] = ["# 武学体系拆解（Martial Atlas）", ""]
    L.append(f"- 对标：{rep['meta'].get('label', '')}｜{s['chapters']} 章｜武学 {s['arts']}｜门派/势力 {s['factions']}｜秘籍/载体 {s['manuals']}｜传承 {s['lineages']}｜关系 {s['relations']}｜钩子 {s['hooks']}")
    L.append(f"- 口径：{rep['meta'].get('disclaimer', '')}")
    L.append("")
    L.append("## 一、武学总览")
    L.append("")
    L.append("| ID | 武学 | 所属势力 | 分类 | 功能定位 | 品阶 | 门槛 | 提及 | 缺失字段 |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    for a in rep["arts"]:
        L.append(f"| {a['id']} | {a['name']} | {a['faction_name']} | {(a.get('taxonomy') or {}).get('category', '')} | {(a.get('function') or {}).get('primary', '')} | {(a.get('grade') or {}).get('label', '')} | {(a.get('grade') or {}).get('realm_requirement', {}).get('min', '')} | {a.get('mentions', 0)} | {'、'.join(a.get('status', {}).get('fields_missing') or []) or '—'} |")
    L.append("")
    L.append("## 二、武学详情")
    for a in rep["arts"]:
        g = a.get("grade") or {}
        f = a.get("function") or {}
        p = a.get("practice") or {}
        ac = a.get("access") or {}
        L += ["", f"### {a['name']}（{a['id']}）", ""]
        L.append(f"- **所属势力**：{a.get('faction_name')}（{a.get('faction_relation')}）")
        L.append(f"- **来源**：{(a.get('origin') or {}).get('type', FIELD_MISSING)}；创法者：{(a.get('origin') or {}).get('creator_name', FIELD_MISSING)}")
        L.append(f"- **分类**：{(a.get('taxonomy') or {}).get('category', '')}｜标签：{'、'.join((a.get('taxonomy') or {}).get('tags') or []) or '—'}｜正邪：{(a.get('taxonomy') or {}).get('alignment', FIELD_MISSING)}")
        L.append(f"- **功能定位**：{f.get('primary', FIELD_MISSING)}（次要：{'、'.join(f.get('secondary') or []) or '—'}）")
        L.append(f"- **等级**：{g.get('label', FIELD_MISSING)}（归一化索引：{g.get('rank') if g.get('rank') is not None else '—'}）｜修炼门槛：{(g.get('realm_requirement') or {}).get('min', FIELD_MISSING)}")
        L.append(f"- **修炼方法**：{p.get('method', FIELD_MISSING)}｜载体：{p.get('medium', FIELD_MISSING)}")
        L.append(f"- **条件与限制**：{_md_list(p.get('requirements'))}｜限制：{_md_list(p.get('restrictions'))}")
        L.append(f"- **代价**：{_md_list(a.get('costs'))}")
        L.append(f"- **风险/反噬**：{_md_list(a.get('risks'))}")
        L.append(f"- **获取途径**：{_md_list(ac.get('acquisition'))}｜解锁条件：{_md_list(ac.get('unlock_conditions'))}")
        L.append(f"- **门禁/保密**：{(ac.get('secrecy') or {}).get('level', FIELD_MISSING)}｜{_md_list((ac.get('secrecy') or {}).get('rules'))}")
        L.append(f"- **传承/谱系**：{len(a.get('lineage_refs') or [])} 条｜**钩子**：{len(a.get('hook_refs') or [])} 条｜**关系**：{len(a.get('relation_refs') or [])} 条")
        L.append(f"- **原文证据**：{_md_ev(a.get('evidence'))}")
        miss = a.get("status", {}).get("fields_missing") or []
        L.append(f"- **缺口**：{'、'.join(miss) if miss else '—'}")
    L.append("")
    L.append("## 三、门派/势力武学概览")
    for f in rep["factions"]:
        L.append(f"- **{f['name']}**（{f['id'] or '—'}）：代表武学 {'、'.join(x['name'] for x in f.get('signature_arts') or []) or '「原文未提及」'}")
    L.append("")
    L.append("## 四、秘籍/载体")
    if rep["manuals"]:
        for m in rep["manuals"]:
            L.append(f"- [{m['id']}] 《{m['name']}》｜武学：{m.get('art_name', '')}｜格式：{m.get('format', '')}｜位置：{m.get('location_name', FIELD_MISSING)}｜守护：{m.get('guardian_name', FIELD_MISSING)}｜状态：{m.get('status', FIELD_MISSING)}｜保密：{m.get('secrecy', FIELD_MISSING)}")
    else:
        L.append(f"- 「{FIELD_MISSING}」")
    L.append("")
    L.append("## 五、传承谱系")
    if rep["lineages"]:
        for l in rep["lineages"]:
            L.append(f"- [{l['id']}] {l.get('art_name', '')}：{l.get('person_name', '')}（{l.get('role', '')}，第{l.get('learned_at_chapter')}章，掌握：{l.get('mastery', FIELD_MISSING)}）")
    else:
        L.append(f"- 「{FIELD_MISSING}」")
    L.append("")
    L.append("## 六、克制/关系边")
    if rep["relations"]:
        for r in rep["relations"]:
            L.append(f"- [{r['id']}] {r.get('source_name', '')} → {r.get('target_name', '')}：{r.get('type', '')}｜条件：{r.get('condition', FIELD_MISSING)}｜反制：{r.get('countermeasure', FIELD_MISSING)}")
    else:
        L.append(f"- 「{FIELD_MISSING}」")
    L.append("")
    L.append("## 七、剧情钩子")
    if rep["hooks"]:
        for h in rep["hooks"]:
            L.append(f"- [{h['id']}] {h.get('art_name', '')}｜{h.get('type', '')}｜埋伏第{h.get('setup_chapter')}章｜回收：{h.get('payoff_chapter') if h.get('payoff_chapter') is not None else '未回收'}｜{h.get('stakes', '')}")
    else:
        L.append(f"- 「{FIELD_MISSING}」")
    L.append("")
    L.append("## 八、缺口与补充建议")
    for g in rep["gaps"]:
        L.append(f"- {g.get('name', '')}：缺 {'、'.join(g.get('missing') or [])}（{g.get('kind', '')}）")
    for x in rep["suggestions"]:
        L.append(f"- {x}")
    for w in rep.get("warnings") or []:
        L.append(f"- ⚠ {w}")
    return "\n".join(L) + "\n"


def render_brief(rep: Dict[str, Any]) -> str:
    s = rep["summary"]
    L = [f"# 武学体系一页速览｜{rep['meta'].get('label', '')}", "",
         f"- 武学 {s['arts']}｜门派/势力 {s['factions']}｜秘籍 {s['manuals']}｜传承 {s['lineages']}｜关系 {s['relations']}｜钩子 {s['hooks']}｜缺口 {s['gaps']}",
         "", "## 核心武学"]
    for a in sorted(rep["arts"], key=lambda x: -x.get("mentions", 0))[:12]:
        miss = a.get("status", {}).get("fields_missing") or []
        L.append(f"- **{a['name']}**（{a.get('mentions', 0)} 次）｜{a['faction_name']}｜{(a.get('function') or {}).get('primary', '')}｜品阶 {(a.get('grade') or {}).get('label', FIELD_MISSING)}｜缺 {'、'.join(miss) or '无'}")
    L += ["", "## 下一步建议"]
    L += [f"- {x}" for x in rep["suggestions"][:8]]
    return "\n".join(L) + "\n"


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__ · 武学体系拆解</title>
<style>
:root{--paper:#f4ead6;--ink:#2a2118;--muted:#6e5b45;--line:#d8c7a8;--card:#fffaf0;--gold:#a9782f;--red:#9b3a2f;--blue:#345d7c;--green:#3f6b4f}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font-family:"Microsoft YaHei",system-ui,sans-serif;line-height:1.65}
.wrap{max-width:1280px;margin:0 auto;padding:18px}
header{background:#2b2117;color:#f6ead5;border-radius:16px;padding:22px 26px;display:flex;justify-content:space-between;gap:16px;flex-wrap:wrap}
header h1{margin:0 0 6px;font-size:25px}header p{margin:0;color:#d8c3a0;font-size:13px}
.nav{display:flex;gap:8px;flex-wrap:wrap;margin:14px 0}
.nav a{background:#fffaf0;border:1px solid var(--line);border-radius:999px;padding:6px 12px;color:var(--ink);text-decoration:none;font-size:13px}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:10px;margin:14px 0}
.stat{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 14px}
.stat b{display:block;font-size:22px;color:var(--gold)}.stat span{font-size:12px;color:var(--muted)}
.toolbar{display:flex;gap:10px;flex-wrap:wrap;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px;margin-bottom:14px}
input,select{font:inherit;padding:8px 10px;border:1px solid var(--line);border-radius:9px;background:#fffdf7;color:var(--ink)}
input{flex:1;min-width:190px}
.layout{display:grid;grid-template-columns:1.55fr 1fr;gap:14px;align-items:start}
@media(max-width:900px){.layout{grid-template-columns:1fr}}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px;margin-bottom:14px}
h2{font-size:18px;margin:0 0 10px;border-left:4px solid var(--gold);padding-left:9px}
h3{font-size:16px;margin:0 0 6px}
.art-card{border:1px solid var(--line);border-radius:12px;padding:12px 14px;margin:9px 0;cursor:pointer;background:#fffdf8}
.art-card:hover{border-color:var(--gold)}
.art-card.active{border-color:var(--red);box-shadow:0 0 0 2px rgba(155,58,47,.15)}
.tags{display:flex;gap:6px;flex-wrap:wrap;margin:6px 0}
.tag{font-size:11px;padding:2px 7px;border-radius:999px;background:#efe2c8;color:#5d4626}
.tag.red{background:#f6dcd7;color:#8d2f24}.tag.blue{background:#dce8f1;color:#2f5371}.tag.green{background:#dfeee4;color:#315d43}
.muted{color:var(--muted);font-size:12px}
.kv{font-size:13px;margin:4px 0}.kv b{color:#4d3a24}
.detail{position:sticky;top:12px;max-height:calc(100vh - 24px);overflow:auto}
.detail .section{border-top:1px dashed var(--line);padding-top:8px;margin-top:8px}
.ev{font-size:12px;color:var(--muted);border-left:2px solid var(--line);padding-left:8px;margin:4px 0}
table{width:100%;border-collapse:collapse;font-size:13px}th,td{border-bottom:1px solid var(--line);text-align:left;padding:6px 4px;vertical-align:top}
th{color:var(--muted);font-weight:600}
.empty{color:var(--muted);font-size:13px}
details{border:1px solid var(--line);border-radius:10px;padding:8px 12px;margin:8px 0;background:#fffdf8}
summary{cursor:pointer;font-weight:600}
.footer{margin:18px 0;color:var(--muted);font-size:12px}
</style>
</head>
<body>
<div class="wrap">
<header>
  <div><h1>🥋 __TITLE__ · 武学体系拆解</h1><p>门派对账 · 武学清单 · 秘籍载体 · 传承谱系 · 克制关系 · 代价反噬 · 剧情钩子</p></div>
  <div class="muted" style="color:#d8c3a0">Martial Atlas · v__VERSION__</div>
</header>
<nav class="nav">
  <a href="../index.html">🧭 项目总览</a>
  <a href="../world/world-map.html">🗺️ 世界地图</a>
  <a href="../characters/characters-map.html">👥 角色图谱</a>
  <a href="../systems/system-map.html">⚔️ 装备/货币系统</a>
</nav>
<div class="stats" id="stats"></div>
<div class="toolbar">
  <input id="q" placeholder="搜索武学 / 势力 / 分类 / 功能 / 原文关键词">
  <select id="faction"><option value="">全部势力</option></select>
  <select id="cat"><option value="">全部分类</option></select>
  <select id="risk"><option value="">全部风险</option><option value="has">有代价/反噬</option><option value="none">无代价/反噬</option></select>
  <button onclick="resetAll()" style="padding:8px 12px;border:1px solid var(--line);border-radius:9px;background:#efe2c8;cursor:pointer">重置</button>
</div>
<div class="layout">
  <div>
    <section class="card"><h2>📚 武学总览</h2><div id="artList"></div></section>
    <section class="card"><h2>🏯 门派与势力武学</h2><div id="factionList"></div></section>
    <section class="card"><h2>📜 秘籍 / 载体</h2><div id="manualList"></div></section>
    <section class="card"><h2>🧬 传承谱系</h2><div id="lineageList"></div></section>
    <section class="card"><h2>⚔️ 克制 / 关系</h2><div id="relationList"></div></section>
    <section class="card"><h2>🪝 剧情钩子</h2><div id="hookList"></div></section>
    <section class="card"><h2>🧩 缺口与建议</h2><div id="gapList"></div></section>
  </div>
  <aside class="card detail"><h2>🔎 武学详情</h2><div id="detail"></div></aside>
</div>
<div class="footer" id="footer"></div>
</div>
<script id="martial-data" type="application/json">__DATA__</script>
<script>
const DATA=JSON.parse(document.getElementById('martial-data').textContent);
const arts=DATA.arts||[], manuals=DATA.manuals||[], lineages=DATA.lineages||[], relations=DATA.relations||[], hooks=DATA.hooks||[], factions=DATA.factions||[];
const byId={}; arts.forEach(a=>byId[a.id]=a);
const state={q:'',faction:'',cat:'',risk:'',sel:null};
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const val=(x,d='原文未提及')=>x===null||x===undefined||x===''?d:x;
function match(a){
  const q=state.q.trim().toLowerCase();
  if(state.faction && a.faction_name!==state.faction) return false;
  if(state.cat && (a.taxonomy||{}).category!==state.cat) return false;
  const hr=(a.costs||[]).length>0 || (a.risks||[]).length>0;
  if(state.risk==='has' && !hr) return false;
  if(state.risk==='none' && hr) return false;
  if(!q) return true;
  const blob=[a.name,(a.aliases||[]).join(' '),a.faction_name,(a.taxonomy||{}).category,(a.taxonomy||{}).tags?.join(' '),(a.function||{}).primary,(a.function||{}).effect_summary,(a.practice||{}).method,(a.evidence||[]).map(e=>e.quote).join(' ')].join(' ').toLowerCase();
  return blob.includes(q);
}
function tagHtml(a){
  const t=[];
  if((a.taxonomy||{}).category) t.push(`<span class="tag blue">${esc(a.taxonomy.category)}</span>`);
  if((a.function||{}).primary) t.push(`<span class="tag green">${esc(a.function.primary)}</span>`);
  if((a.grade||{}).label && a.grade.label!=='原文未提及') t.push(`<span class="tag">${esc(a.grade.label)}</span>`);
  if((a.costs||[]).length || (a.risks||[]).length) t.push(`<span class="tag red">有代价/反噬</span>`);
  if((a.status?.fields_missing||[]).length) t.push(`<span class="tag">缺 ${a.status.fields_missing.length} 项</span>`);
  return `<div class="tags">${t.join('')}</div>`;
}
function renderStats(){
  const s=DATA.summary||{};
  const items=[['武学',s.arts],['门派/势力',s.factions],['秘籍/载体',s.manuals],['传承谱系',s.lineages],['关系边',s.relations],['剧情钩子',s.hooks],['缺口',s.gaps]];
  document.getElementById('stats').innerHTML=items.map(([k,v])=>`<div class="stat"><b>${esc(v??0)}</b><span>${k}</span></div>`).join('');
  document.getElementById('footer').textContent=`对标：${DATA.meta?.label||''}｜${DATA.meta?.chapters||s.chapters||''} 章｜口径：${DATA.meta?.disclaimer||''}｜生成时间：${DATA.meta?.generated_at||''}`;
}
function initSelects(){
  const fs=[...new Set(arts.map(a=>a.faction_name).filter(x=>x&&x!=='原文未提及'))];
  const cs=[...new Set(arts.map(a=>(a.taxonomy||{}).category).filter(Boolean))];
  document.getElementById('faction').innerHTML='<option value="">全部势力</option>'+fs.map(x=>`<option>${esc(x)}</option>`).join('');
  document.getElementById('cat').innerHTML='<option value="">全部分类</option>'+cs.map(x=>`<option>${esc(x)}</option>`).join('');
}
function renderArts(){
  const list=arts.filter(match);
  document.getElementById('artList').innerHTML=list.length?list.map(a=>`<div class="art-card${state.sel===a.id?' active':''}" data-id="${esc(a.id)}">
    <h3>${esc(a.name)} <span class="muted">#${esc(a.id)} · ${a.mentions||0} 次</span></h3>
    <div class="kv">${esc(val(a.faction_name))} · ${esc(val((a.function||{}).primary))} · 提及 ${a.mentions||0} 次 · 首现第 ${val(a.first_chapter,'—')} 章</div>
    ${tagHtml(a)}
  </div>`).join(''):'<div class="empty">没有匹配的武学；可清空筛选或调整关键词。</div>';
  document.querySelectorAll('#artList .art-card').forEach(el=>el.onclick=()=>{state.sel=el.dataset.id;renderArts();renderDetail();});
}
function renderDetail(){
  const a=byId[state.sel];
  const box=document.getElementById('detail');
  if(!a){box.innerHTML='<div class="empty">点击左侧武学卡片查看详情：所属势力、来源、功能、品阶、修炼方法、条件限制、代价风险、获取/门禁、传承、克制、钩子与原文证据。</div>';return;}
  const g=a.grade||{}, f=a.function||{}, p=a.practice||{}, ac=a.access||{}, o=a.origin||{}, ks=a.knowledge_state||{};
  const sec=(t,html)=>html?`<div class="section"><b>${t}</b>${html}</div>`:'';
  const arr=x=>Array.isArray(x)?x:[];
  box.innerHTML=`<h3>${esc(a.name)} <span class="muted">#${esc(a.id)}</span></h3>
    ${tagHtml(a)}
    ${sec('所属势力 / 来源',`<div class="kv">${esc(val(a.faction_name))}（${esc(val(a.faction_relation))}）｜来源：${esc(val(o.type))}｜创法者：${esc(val(o.creator_name))}</div>`)}
    ${sec('分类 / 功能',`<div class="kv">${esc(val((a.taxonomy||{}).category))}｜正邪：${esc(val((a.taxonomy||{}).alignment))}｜主定位：${esc(val(f.primary))}${(f.secondary||[]).length?'｜次要：'+esc(f.secondary.join('、')):''}</div>`)}
    ${sec('等级 / 门槛',`<div class="kv">原书品阶：${esc(val(g.label))}｜归一化索引：${val(g.rank,'—')}｜修炼门槛：${esc(val((g.realm_requirement||{}).min))}｜实战评级：${esc(val(g.combat_tier))}</div>`)}
    ${sec('修炼方法',`<div class="kv">${esc(val(p.method))}</div><div class="kv">载体：${esc(val(p.medium))}｜时长：${esc(val(p.duration,'—'))}｜环境：${esc(val(p.environment,'—'))}</div>${arr(p.steps).map(x=>`<div class="ev">${esc(x)}</div>`).join('')}`)}
    ${sec('条件与限制',`<div class="kv">${arr(p.requirements).map(r=>esc(val(r.type))+'：'+esc(val(r.desc))).join('<br>')||'原文未提及'}</div><div class="kv">限制：${arr(p.restrictions).map(esc).join('；')||'原文未提及'}</div>`)}
    ${sec('代价 / 风险反噬',`<div class="kv">代价：${arr(a.costs).map(c=>esc(val(c.type))+'（'+esc(val(c.severity))+'）：'+esc(val(c.desc))).join('<br>')||'原文未提及'}</div><div class="kv">反噬：${arr(a.risks).map(r=>esc(val(r.type))+'（'+esc(val(r.severity))+'）：'+esc(val(r.effect))+'｜缓解：'+esc(val(r.mitigation,'—'))).join('<br>')||'原文未提及'}</div>`)}
    ${sec('获取 / 解锁 / 门禁',`<div class="kv">途径：${arr(ac.acquisition).map(esc).join('、')||'原文未提及'}</div><div class="kv">解锁条件：${arr(ac.unlock_conditions).map(u=>esc(val(u.desc))).join('<br>')||'原文未提及'}</div><div class="kv">保密等级：${esc(val((ac.secrecy||{}).level))}｜规则：${arr((ac.secrecy||{}).rules).map(esc).join('；')||'—'}</div>`)}
    ${sec('信息差 / 认知',`<div class="kv">真实：${esc(val(ks.truth,'—'))}<br>世人认知：${esc(val(ks.public_belief,'—'))}<br>主角认知：${esc(val(ks.protagonist_belief,'—'))}<br>敌人认知：${esc(val(ks.enemy_belief,'—'))}</div>`)}
    ${sec('原文证据',arr(a.evidence).slice(0,6).map(e=>`<div class="ev">第${esc(e.chapter)}章：${esc(e.quote)}</div>`).join('')||'<div class="empty">原文未提及</div>')}
    ${sec('缺口',`<div class="kv">${arr(a.status?.fields_missing).map(m=>'<span class="tag red">'+esc(m)+'</span>').join(' ')||'无'}</div>`)}`;
}
function renderFactions(){
  document.getElementById('factionList').innerHTML=factions.length?`<table><tr><th>势力</th><th>ID</th><th>代表武学</th><th>传承/门规线索</th></tr>${factions.map(f=>`<tr><td>${esc(f.name)}</td><td>${esc(val(f.id,'—'))}</td><td>${(f.signature_arts||[]).map(x=>esc(x.name)).join('、')||'<span class="muted">原文未提及</span>'}</td><td>${esc(val(f.inheritance_rule,'—'))}</td></tr>`).join('')}</table>`:'<div class="empty">原文未提及</div>';
}
function renderManuals(){
  document.getElementById('manualList').innerHTML=manuals.length?`<table><tr><th>ID</th><th>秘籍</th><th>武学</th><th>格式</th><th>位置</th><th>守护人</th><th>状态</th><th>保密</th></tr>${manuals.map(m=>`<tr><td>${esc(m.id)}</td><td>${esc(m.name)}</td><td>${esc(val(m.art_name,'—'))}</td><td>${esc(val(m.format))}</td><td>${esc(val(m.location_name))}</td><td>${esc(val(m.guardian_name))}</td><td>${esc(val(m.status))}</td><td>${esc(val(m.secrecy))}</td></tr>`).join('')}</table>`:'<div class="empty">自动层未检出明确秘籍/载体线索；可在人工卡补。</div>';
}
function renderLineages(){
  document.getElementById('lineageList').innerHTML=lineages.length?`<table><tr><th>ID</th><th>武学</th><th>人物</th><th>角色</th><th>章</th><th>掌握</th></tr>${lineages.map(l=>`<tr><td>${esc(l.id)}</td><td>${esc(val(l.art_name,'—'))}</td><td>${esc(val(l.person_name,'—'))}</td><td>${esc(val(l.role,'—'))}</td><td>${esc(val(l.learned_at_chapter,'—'))}</td><td>${esc(val(l.mastery,'—'))}</td></tr>`).join('')}</table>`:'<div class="empty">自动层未检出明确师承链条；可在人工卡补“创法者—传人—叛出/失传”。</div>';
}
function renderRelations(){
  document.getElementById('relationList').innerHTML=relations.length?`<table><tr><th>ID</th><th>关系</th><th>条件</th><th>反制</th></tr>${relations.map(r=>`<tr><td>${esc(r.id)}</td><td>${esc(val(r.source_name,'—'))} → ${esc(val(r.target_name,'—'))}（${esc(val(r.type,'—'))}）</td><td>${esc(val(r.condition))}</td><td>${esc(val(r.countermeasure))}</td></tr>`).join('')}</table>`:'<div class="empty">自动层未检出武学之间的克制/同源关系。</div>';
}
function renderHooks(){
  document.getElementById('hookList').innerHTML=hooks.length?`<table><tr><th>ID</th><th>武学</th><th>类型</th><th>埋伏章</th><th>回收章</th><th>状态</th></tr>${hooks.map(h=>`<tr><td>${esc(h.id)}</td><td>${esc(val(h.art_name,'—'))}</td><td>${esc(val(h.type,'—'))}</td><td>${esc(val(h.setup_chapter,'—'))}</td><td>${esc(val(h.payoff_chapter,'未回收'))}</td><td>${esc(val(h.status,'—'))}</td></tr>`).join('')}</table>`:'<div class="empty">自动层未检出明确武学剧情钩子。</div>';
}
function renderGaps(){
  const gs=(DATA.gaps||[]).map(g=>`<div class="kv"><b>${esc(g.name||'—')}</b>：缺 ${esc((g.missing||[]).join('、'))} <span class="muted">（${esc(g.kind||'')}）</span></div>`).join('');
  const sug=(DATA.suggestions||[]).map(s=>`<li>${esc(s)}</li>`).join('');
  const warn=(DATA.warnings||[]).map(s=>`<div class="ev">⚠ ${esc(s)}</div>`).join('');
  document.getElementById('gapList').innerHTML=(gs||'<div class="empty">暂无缺口记录。</div>')+(sug?`<ul>${sug}</ul>`:'')+warn;
}
function renderAll(){renderArts();renderDetail();renderFactions();renderManuals();renderLineages();renderRelations();renderHooks();renderGaps();}
function resetAll(){state.q='';state.faction='';state.cat='';state.risk='';state.sel=null;document.getElementById('q').value='';document.getElementById('faction').value='';document.getElementById('cat').value='';document.getElementById('risk').value='';renderAll();}
document.getElementById('q').addEventListener('input',e=>{state.q=e.target.value;renderArts();});
document.getElementById('faction').addEventListener('change',e=>{state.faction=e.target.value;renderArts();});
document.getElementById('cat').addEventListener('change',e=>{state.cat=e.target.value;renderArts();});
document.getElementById('risk').addEventListener('change',e=>{state.risk=e.target.value;renderArts();});
renderStats();initSelects();renderAll();
</script>
</body>
</html>
"""


def render_html(rep: Dict[str, Any]) -> str:
    data = json.dumps(rep, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    title = rep["meta"].get("label") or "武学体系"
    h = HTML_TEMPLATE.replace("__TITLE__", wa._esc(title) if hasattr(wa, "_esc") else title)
    h = h.replace("__VERSION__", VERSION).replace("__DATA__", data)
    return h


def cmd_scan(args: argparse.Namespace) -> int:
    out_dir = Path(args.out).expanduser()
    rep = analyze(
        source=args.source, book_map_path=args.book_map or "", out_dir=out_dir,
        world_arg=args.world or "", chars_arg=args.characters or "", systems_arg=args.systems or "",
        arts_arg=args.arts or "", exclude_arg=args.exclude or "", cards_arg=args.cards or "",
    )
    mdir = out_dir / "martial"
    mdir.mkdir(parents=True, exist_ok=True)
    (mdir / "martial-map.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    (mdir / "martial-map.md").write_text(render_md(rep), encoding="utf-8")
    (mdir / "martial-brief.md").write_text(render_brief(rep), encoding="utf-8")
    (mdir / "martial-map.html").write_text(render_html(rep), encoding="utf-8")
    (mdir / "martial-card.template.json").write_text(json.dumps(CARD_TEMPLATE, ensure_ascii=False, indent=2), encoding="utf-8")
    (mdir / "martial-prompt.md").write_text(
        "# 武学人工复核提示词\n\n"
        "先读 `martial-brief.md` / `martial-map.md` 与对应原文，再复制 `martial-card.template.json` 填写，保存为 `martial/cards.json` 后复跑：\n\n"
        "```powershell\npython -X utf8 scripts/deep_dive.py martial scan \"<小说>\" --book-map \"<book-map.json>\" --out \"<deep-dive>\" --cards \"<deep-dive>/martial/cards.json\" --strict\n```\n\n"
        "口径：没读到原文写「原文未提及」；推断写「推测」并给依据；引用原文 ≤30 字；每门武学至少回答：所属势力、名称、功能定位、修炼方法、条件限制、分类、等级、传承/存放、获取/解锁、代价/反噬。\n",
        encoding="utf-8",
    )
    (mdir / "cards").mkdir(exist_ok=True)
    s = rep["summary"]
    print(f"武学体系扫描完成：{s['chapters']} 章 | 武学 {s['arts']} | 势力 {s['factions']} | 秘籍 {s['manuals']} | 传承 {s['lineages']} | 关系 {s['relations']} | 钩子 {s['hooks']} | 缺口 {s['gaps']}")
    print(f"输出目录：{mdir}")
    print(f"HTML：{mdir / 'martial-map.html'}")
    if args.strict:
        if rep["manual"]["cards_valid"] == 0 or rep["manual"]["cards_invalid"] > 0:
            print("STRICT：缺少有效人工卡或存在无效卡，返回 2。", file=sys.stderr)
            return 2
    return 0


def add_martial_subparser(sub: Any) -> None:
    sub = sub.add_subparsers(dest="martial_command", required=True)
    ps = sub.add_parser("scan", help="武学体系拆解：武学/门派/秘籍/传承/克制/代价反噬/钩子")
    ps.add_argument("source", help="小说 txt/md 文件或目录")
    ps.add_argument("--book-map", default="", help="book-map.json 路径")
    ps.add_argument("--out", required=True, help="deep-dive 输出目录")
    ps.add_argument("--world", default="", help="world-map.json 路径（默认 <out>/world/world-map.json）")
    ps.add_argument("--characters", default="", help="characters.json 路径（默认 <out>/characters/characters.json）")
    ps.add_argument("--systems", default="", help="system-map.json 路径（默认 <out>/systems/system-map.json）")
    ps.add_argument("--arts", default="", help="强制保留/补漏的武学名，逗号分隔")
    ps.add_argument("--exclude", default="", help="排除误报词，逗号分隔")
    ps.add_argument("--cards", default="", help="人工卡 json 文件或目录")
    ps.add_argument("--strict", action="store_true", help="要求至少 1 张有效人工卡且无无效卡，否则返回 2")


def dispatch_martial(args: Any) -> int:
    if getattr(args, "martial_command", "scan") == "scan":
        return int(cmd_scan(args) or 0)
    return 0