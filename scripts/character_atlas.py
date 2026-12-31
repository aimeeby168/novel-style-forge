#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
character_atlas.py — 全书角色图谱（v2.8）

功能：
  scan  全量发现角色 → 别名归并 → 分层（S/A/B/C）→ 基础档案/年龄/技能/行为智商/
        时间线/关系/声线/出场统计/风险 → 输出 JSON + MD + HTML + 一页版 + 人工卡模板

边界：
  - 自动层是文本规则线索，不是文学定论；所有推断均带 chapter/evidence。
  - 年龄：原文有则记“明示”，只给范围/约数记“推断”，没有写“未明示”，不编造。
  - “行为智商”是文本内决策质量分（复用 enemy_audit 的 8 维），不是现实 IQ。
  - 全量角色都进名录；S/A 深卡、B 简卡、C 名录；人工卡可覆盖/补充自动结果。
"""
from __future__ import annotations

import argparse
import html as html_lib
import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import book_scan as bs
import enemy_audit as ea
import config_loader as cfg

VERSION = "2.9"
DISCLAIMER = (
    "角色图谱自动层基于原文规则线索：姓名/别名来自对话与动作模式，年龄只在原文出现时记录，"
    "行为智商是文本内决策质量分（不是现实 IQ），技能与时间线只列有原文证据的条目。"
    "自动结果必须结合原文与人工卡复核，不能当作文学裁判或人物现实评价。"
)

_CT = cfg.load_asset("character-taxonomy.json", {}) or {}

# 词表统一来自 assets/character-taxonomy.json；单书专名放项目 book-lexicon.json。
SURNAMES = set(_CT.get("surnames") or [])
BAD_CHARS = set(_CT.get("bad_chars") or [])
ORG_TAIL = str(_CT.get("org_tail") or "")
NAME_STOP = set(_CT.get("name_stop") or [])
HONORIFIC_STOP = set(_CT.get("honorific_stop") or [])
EXTRA_NAME_STOP = set(_CT.get("extra_name_stop") or [])
FRAGMENT_TAIL_CHARS = set(_CT.get("fragment_tail_chars") or "")
FRAGMENT_SUFFIXES = tuple(_CT.get("fragment_suffixes") or [])
STRICT_FRAGMENT_TAIL = set("有便虽忽当立忍怒答言道说问笑叹呼喝骂看眨想惊哭喊劝压略犹深恨诧恭拜拱起")
FRAGMENT_CONTAINS = ("有些", "语气", "神色", "目光", "纷纷", "得意", "双目", "条理", "斩钉截铁", "信誓旦旦", "洋洋洒洒", "有句话", "俗话", "成天", "至于", "马蹄", "话未", "并言", "强振", "十分", "忽然", "当即", "立刻", "似乎", "仿佛", "形同", "如同", "犹如")
TITLE_SUFFIXES = ("刺史", "郡王", "将军", "节度使", "观察使", "招讨使", "留后", "牙将", "都头", "队头", "指挥使", "制置使", "安抚使", "枢密使", "太守", "县令", "知县", "王爷", "陛下", "大人", "使君")
GEO_FRAGMENT_PREFIXES = ("山南", "东南", "方城")
OBJECT_SUFFIX_CHARS = set(_CT.get("object_suffix_chars") or "")
NAME_STOP |= HONORIFIC_STOP | EXTRA_NAME_STOP
NUMERIC_NAME_CHARS = set(_CT.get("numeric_name_chars") or [])
SPEECH_VERBS = str(_CT.get("speech_verbs") or "")
ACTION_VERBS = str(_CT.get("action_verbs") or "")
ACTION_RE = re.compile(
    r"(?:^|[，。！？；：\n“”\"」』])\s*([\u4e00-\u9fff]{2,4})(?:地|的)?(?:" + ACTION_VERBS + ")"
)
PRE_QUOTE_RE = re.compile(
    r"(?:^|[，。！？；：\n”\"」』])\s*([\u4e00-\u9fff]{2,4})(?:[^，。！？；\n“”\"：:]{0,8})?[：:]\s*[“\"「『]"
)
POST_QUOTE_RE = re.compile(
    r"[”\"」』]\s*([\u4e00-\u9fff]{2,4})(?:[^，。！？\n]{0,6})?(?:" + SPEECH_VERBS + ")"
)
INTRO_RE = re.compile(r"(?:名叫|叫做|名字叫|名字是|姓名是|大名是?|人称)([\u4e00-\u9fff]{2,4})")
AGE_NEAR_RE = re.compile(
    r"(?:^|[，。！？；：\n])\s*([\u4e00-\u9fff]{2,4})(?:今年|今年才|已经|才)?\s*"
    r"(?:[0-9]{1,4}|[零〇一二两三四五六七八九十百千]{1,5})\s*(?:周)?岁"
)
AGE_RE = re.compile(
    r"([0-9]{1,4}|[零〇一二两三四五六七八九十百千]{1,6})\s*(?:周)?岁(?:出头|左右|上下|多)?|"
    r"(二十|三十|四十|五十|六十|七十|八十|九十)(?:出头|来岁|多岁)|"
    r"(十几|二十几|三十几|四十几|五十几|六十几|七十几|八十几)岁"
)
QUOTE_RE = re.compile(r"[“\"「『]([^”\"」』]{1,500})[”\"」』]")
SENT_SPLIT_RE = re.compile(r'(?<=[。！？!?；;”」』])\s*')
CHANGE_RE = re.compile(
    r"(突破(?:到|至)?|晋升(?:为|到)?|达到|成为|当上|接任|接掌|继承|学会|练成|掌握|觉醒|离开|回到|"
    r"回来|失踪|被抓|被俘|受伤|中毒|重伤|治好|救活|痊愈|死亡|死了|去世|被杀|杀死|嫁人|结婚|离婚|"
    r"分手|加入|叛变|背叛|救下|救出|发现|决定|打算|计划|闭关|出关|飞升|渡劫|转世|重生)"
)
ABILITY_RE = re.compile(
    r"(学会|练成|掌握|悟出|领悟|觉醒|得到|获得|传承|突破(?:到|至)?|晋升(?:为|到)?|达到|修成|炼成|"
    r"修炼|施展|使出|用出)(了)?([^，。；！？\n]{1,18})"
)
COST_CUES = list(_CT.get("cost_cues") or [])
MOTIVE_CUES = list(_CT.get("motive_cues") or [])
KNOW_CUES = list(_CT.get("know_cues") or [])
DESC_RE = re.compile(
    r"(穿着|身穿|一身|披着|长裙|西装|衬衫|外套|连衣裙|白发|黑发|长发|短发|双眼|眼睛|身材|脸庞|面容|"
    r"英俊|漂亮|美丽|绝色|清秀|高挑|丰满|纤细|俊朗|气质)"
)
ROLE_LEXICON = list(_CT.get("role_lexicon") or [])
KINSHIP_ROLES = set(_CT.get("kinship_roles") or [])
SKILL_OBJECT_RE = re.compile(_CT.get("skill_object_pattern") or r"(传承|医术|中医|武术|武功|拳|剑|刀|针|毒|药|丹)")
SKILL_LEXICON = list(_CT.get("skill_lexicon") or [])
IQ_AUTO_CUES: Dict[str, Dict[str, List[str]]] = dict(_CT.get("iq_auto_cues") or {})
DIM_LABELS = {k: v["label"] for k, v in ea.IQ_DIMS.items()}

CARD_TEMPLATE: Dict[str, Any] = {
    "name": "角色名（必须与 characters.json 的 name 一致）",
    "identity": "身份/职业/阵营",
    "gender": "男|女|未知",
    "age": {"status": "明示|推断|未明示", "text": "如：22岁", "note": "年龄变化/时间流速说明"},
    "narrative_function": "主角|女主|导师|反派|对手|盟友|功能配角|其他",
    "appearance": ["外貌/标志性穿着（≤30字）"],
    "personality": {
        "core_beliefs": [], "fears": [], "wounds": [], "defenses": [], "obsessions": [], "flaws": [], "contradictions": []
    },
    "skills": [
        {"name": "技能/能力", "type": "医术|武功|法术|商业|社交|其他", "obtained_chapter": 0,
         "progression": ["第X章 突破/升级"], "cost": "代价", "limitation": "限制", "evidence": "≤30字原文"}
    ],
    "iq_audit": {
        "scores": {k: 3 for k in ea.IQ_DIMS},
        "dumb_moments": [{"chapter_no": 0, "type": "other", "text": "降智/失误点", "impact": "high|mid|low"}],
        "counter_evidence": ["做对了什么（防止只挑黑点）"],
    },
    "timeline": [{"chapter_no": 0, "age": "", "event": "", "change": "身份/能力/关系/状态变化", "evidence": "≤30字原文"}],
    "relationships": [{"other": "另一角色", "type": "亲属|情感|师门|上下级|敌对|盟友|同场", "surface": "", "truth": "", "evidence": ""}],
    "knowledge_ledger": [{"chapter_no": 0, "knows": "知道了什么/误以为什么", "evidence": "≤30字原文"}],
    "arc": {"type": "成长|堕落|救赎|平弧|悲剧|其他", "want": "表面想要", "need": "真正需要", "turning_points": [], "ending_state": ""},
    "voice": {"address_terms": [], "tics": [], "sample_lines": []},
    "costume_profile": {
        "note": "可选；也可单独写入 deep-dive/identity/cards/ 并用 identity scan 出专报",
        "setting_mode": "仙侠|古代|现代|混合",
        "palette": {"primary": "", "secondary": "", "accent": ""},
        "signature_item": "",
        "stages": [
            {"stage_id": "", "label": "", "age_text": "", "occasion": "", "outfit": {
                "outer": "", "middle": "", "inner": "", "lower": "", "under": "", "shoes": "", "socks": "", "hair": "", "accessories": ""
            }, "condition": "", "narrative_function": "", "canon_status": "原文|推断|自建设定", "evidence": []}
        ]
    },
    "tags": [],
    "notes": "",
}


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------
def safe_console(text: str = "") -> None:
    try:
        print(text)
    except UnicodeEncodeError:
        enc = getattr(sys.stdout, "encoding", None) or "utf-8"
        print(text.encode("utf-8", errors="replace").decode(enc, errors="replace"))


def _esc(v: Any) -> str:
    return html_lib.escape(str(v if v is not None else ""))


def _pct(v: Any, nd: int = 1) -> str:
    try:
        return f"{float(v) * 100:.{nd}f}%"
    except (TypeError, ValueError):
        return "—"


def _num(v: Any, nd: int = 1) -> str:
    try:
        x = float(v)
        return f"{x:.{nd}f}".rstrip("0").rstrip(".") if nd else f"{x:.0f}"
    except (TypeError, ValueError):
        return "—"


def _trim(text: str, limit: int = 60) -> str:
    s = re.sub(r"\s+", " ", str(text or "")).strip()
    return s if len(s) <= limit else s[: limit - 1] + "…"


def _snippet(sentence: str, limit: int = 60) -> str:
    return _trim(sentence, limit)


def _write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _split_sentences(text: str) -> List[str]:
    """按句切分，但不把引号内的句号/问号切断，保证对白完整可归属。"""
    text = text or ""
    out: List[str] = []
    buf: List[str] = []
    depth = 0
    opens = "“「『\""
    closes = "”」』\""
    for i, ch in enumerate(text):
        if ch in "\r":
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


def _clean_candidate(raw: str) -> str:
    s = (raw or "").strip()
    if len(s) < 2 or len(s) > 4:
        return ""
    if s in NAME_STOP:
        return ""
    if all(ch in NUMERIC_NAME_CHARS for ch in s):
        return ""
    if any(ch in BAD_CHARS for ch in s):
        return ""
    if s[-1] in ORG_TAIL:
        return ""
    if len(s) >= 3 and s[-1] in OBJECT_SUFFIX_CHARS:
        return ""
    if len(s) >= 3 and s[-1] in STRICT_FRAGMENT_TAIL:
        return ""
    if len(s) >= 3 and any(s.endswith(x) for x in FRAGMENT_SUFFIXES):
        return ""
    if any(x in s for x in FRAGMENT_CONTAINS):
        return ""
    if s.endswith(TITLE_SUFFIXES) or s.startswith(GEO_FRAGMENT_PREFIXES):
        return ""
    return s


# ---------------------------------------------------------------------------
# 角色发现 / 别名归并
# ---------------------------------------------------------------------------
def discover_candidates(chapters: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    cue: Counter = Counter()
    sources: Dict[str, Counter] = defaultdict(Counter)
    patterns = [
        ("pre_quote", PRE_QUOTE_RE),
        ("post_quote", POST_QUOTE_RE),
        ("action", ACTION_RE),
        ("intro", INTRO_RE),
        ("age_near", AGE_NEAR_RE),
    ]
    for ch in chapters:
        t = ch.get("text") or ""
        for src_name, pat in patterns:
            for m in pat.finditer(t):
                cand = _clean_candidate(m.group(1))
                if not cand:
                    continue
                cue[cand] += 1
                sources[cand][src_name] += 1

    full = "\n".join((c.get("text") or "") for c in chapters)
    raw_names = set(cue)
    freq_cache: Dict[str, int] = {}

    def _freq(n: str) -> int:
        if n not in freq_cache:
            freq_cache[n] = full.count(n)
        return freq_cache[n]

    def _is_fragment(name: str) -> bool:
        """去掉“已知实名 + 1 个动作/表情字”的碎片（如 陈怀安看、李清然眨）。"""
        if len(name) < 3:
            return False
        tail = name[-1]
        if tail not in FRAGMENT_TAIL_CHARS:
            return False
        for cut in range(2, len(name)):
            pref = name[:cut]
            if pref in raw_names and _freq(pref) >= max(8, 5 * max(1, _freq(name))):
                return True
        return False

    candidates: List[Dict[str, Any]] = []
    for name, cue_n in cue.items():
        if cue_n < 2:
            continue
        if _is_fragment(name):
            continue
        intro_age = sources[name].get("intro", 0) + sources[name].get("age_near", 0)
        quote_n = sources[name].get("pre_quote", 0) + sources[name].get("post_quote", 0)
        action_n = sources[name].get("action", 0) + sources[name].get("intro", 0)
        # 非姓氏开头必须有引号证据，且不能只靠“X：“…””的单一前置引号来源
        if not (name[0] in SURNAMES or intro_age > 0):
            other_n = sources[name].get("post_quote", 0) + sources[name].get("action", 0) + intro_age
            if quote_n < 2 or (other_n == 0 and cue_n < 5):
                continue
            if action_n > quote_n * 3 and cue_n < 30:
                continue
        freq = _freq(name)
        if freq < 2:
            continue
        candidates.append({
            "name": name,
            "cue": cue_n,
            "freq": freq,
            "sources": dict(sources[name]),
        })
    candidates.sort(key=lambda x: (-x["freq"], -x["cue"], x["name"]))
    return candidates


def resolve_candidates(candidates: Sequence[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """合并同一角色的长短写法（罗莎/罗莎琳德、乐乐/配角），返回 canonical 组与合并记录。"""
    by_name = {c["name"]: c for c in candidates}
    names_desc = sorted(by_name, key=lambda n: (-len(n), -by_name[n]["freq"], n))
    parent: Dict[str, str] = {n: n for n in by_name}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            # 选更长的做根
            if len(ra) >= len(rb):
                parent[rb] = ra
            else:
                parent[ra] = rb

    merge_log: List[Dict[str, Any]] = []
    for short in sorted(by_name, key=lambda n: (len(n), -by_name[n]["freq"])):
        s = by_name[short]
        for long in names_desc:
            if long == short or len(long) <= len(short) or len(long) - len(short) > 2:
                continue
            if not (long.startswith(short) or long.endswith(short)):
                continue
            l = by_name[long]
            # 前缀：长名必须足够常见，避免“山狗/山狗熊二”这类并列误并
            # 后缀（长名以短名结尾，如“乐乐”→“配角”）：正式名只要出现足够多就并
            ok = False
            if long.startswith(short):
                ok = l["freq"] >= max(10, s["freq"] * 0.5)
            else:
                ok = l["freq"] >= max(8, s["freq"] * 0.15)
            if ok:
                union(short, long)
                merge_log.append({"alias": short, "canonical": long, "reason": "前缀/后缀归并"})
                break

    groups: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for n in by_name:
        groups[find(n)].append(by_name[n])

    resolved: List[Dict[str, Any]] = []
    for root, members in groups.items():
        # canonical = 最长（同长取 freq 高）
        canonical = max(members, key=lambda x: (len(x["name"]), x["freq"], x["cue"]))["name"]
        aliases = sorted({m["name"] for m in members if m["name"] != canonical},
                         key=lambda n: (-by_name[n]["freq"], n))
        freq = sum(m["freq"] for m in members)
        cue_n = sum(m["cue"] for m in members)
        src: Counter = Counter()
        for m in members:
            src.update(m["sources"])
        resolved.append({
            "name": canonical,
            "aliases": aliases,
            "members": [m["name"] for m in members],
            "freq": freq,
            "cue": cue_n,
            "sources": dict(src),
        })

    # 3 字姓名把后 2 字（名字）加成别名候选：刘秀娟→秀娟；不覆盖已有独立 canonical
    all_names = {g["name"] for g in resolved}
    full = ""
    if resolved:
        # full 文本由调用方再统计；这里只给标记，真正添加在 analyze 里做
        pass
    resolved.sort(key=lambda x: (-x["freq"], -x["cue"], x["name"]))
    return resolved, merge_log


def count_names_in_text(text: str, names: Sequence[str]) -> Tuple[int, Dict[str, int]]:
    t = text or ""
    counts: Dict[str, int] = {}
    total = 0
    for n in sorted(set(names), key=len, reverse=True):
        c = t.count(n)
        if c:
            counts[n] = c
            total += c
            t = t.replace(n, "\u0000" * len(n))
    return total, counts


_SPEECH_VERBS = ("说道", "说", "道", "问", "喊", "笑", "答", "叹", "骂", "吼", "嘀咕", "低声", "轻声", "沉声", "开口", "淡淡", "冷冷", "补充")


def _explicit_speaker(para: str, qstart: int, qend: int, present: Sequence[str],
                      name_aliases: Dict[str, List[str]]) -> Optional[str]:
    """只在同段有明确说话标记时返回说话人；优先“名字+说/道”，其次冒号前主语。"""
    before = para[max(0, qstart - 60):qstart]
    after = para[qend: qend + 50]
    # 1) 引号后：“...”主角说/道/说完，主角说；排除“对配角说”这类宾语
    for cid in present:
        for n in name_aliases[cid]:
            p = after.find(n)
            if 0 <= p <= 10:
                pre = after[:p].rstrip("，, ")
                if p > 0 and (re.search(r"[对向朝跟给冲]", pre[-5:]) or re.search(r"(?:看着|望着|搂着|抱着|拉着|凑到|转身|回头|冲着|对着|摸了摸|拍了拍|看了看|笑了笑|拍了拍)$", pre)):
                    continue
                tail = after[p + len(n): p + len(n) + 8].lstrip("，, ")
                if any(tail.startswith(v) for v in _SPEECH_VERBS):
                    return cid
    # 2) 引号前：“主角说/道/问/笑/...” 或 “主角对女主说：”
    best_cid, best_d = None, 999
    preps = ("对", "向", "朝着", "朝", "跟", "给", "冲", "看着", "望着", "搂着", "抱着", "拉着", "凑到", "转头", "问",
             "摸", "拍", "拉", "扶", "抱", "看", "望", "推", "打", "踢", "戳", "按", "捏", "揉", "搂", "亲", "背",
             "牵", "抓", "护", "挡", "拦", "递", "塞", "扔", "丢", "交", "点", "指", "笑", "叫", "喊", "请", "劝",
             "催", "提醒", "安慰", "逗", "扶住", "抓住", "转过身")
    for cid in present:
        for n in name_aliases[cid]:
            start = 0
            while True:
                p = before.find(n, start)
                if p < 0:
                    break
                start = p + 1
                gap = before[p + len(n):]
                if len(gap) > 20 or re.search(r"[。！？!?；;\n]", gap):
                    continue
                if any(v in gap for v in _SPEECH_VERBS):
                    speaker = cid
                    # “主角对女主说/主角看着角色乙说”：姓名是宾语时，说话人是前面的主语
                    cut = max(before.rfind(x, 0, p) for x in "。！？!?；;\n")
                    prefix = before[cut + 1:p]
                    for cid2 in present:
                        if cid2 == cid:
                            continue
                        for n2 in name_aliases[cid2]:
                            ip = prefix.rfind(n2)
                            if ip < 0:
                                continue
                            tail = prefix[ip + len(n2):]
                            if 1 <= len(tail) <= 6 and tail.lstrip("，, ").startswith(preps):
                                speaker = cid2
                                break
                        if speaker != cid:
                            break
                    d = len(gap)
                    if d < best_d:
                        best_d, best_cid = d, speaker
    if best_cid:
        return best_cid
    # 3) 冒号前主语：“角色乙把钥匙扔给主角：”取冒号前分句最左侧人名
    if before.rstrip().endswith(("：", ":")):
        clause = re.split(r"[。！？!?；;\n]", before.rstrip()[:-1])[-1]
        best_cid, best_pos = None, 999
        for cid in present:
            for n in name_aliases[cid]:
                p = clause.find(n)
                if 0 <= p < best_pos:
                    best_pos, best_cid = p, cid
        return best_cid
    return None


def parse_age_token(raw_text: str) -> Tuple[Optional[float], bool]:
    """返回 (数值, 是否约数/范围)。无法解析返回 (None, True)。"""
    s = raw_text.replace("岁", "").replace("周岁", "").strip()
    approx = any(x in s for x in ("出头", "来", "多", "几", "左右", "上下", "上下"))
    if s.isdigit():
        return float(s), approx
    if "几" in s or "出头" in s or "来" in s or "多" in s:
        base = re.sub(r"[出多来岁左右上下]", "", s)
        base = re.sub(r"[几]", "", base)
        v = bs.cn_numeral_to_int(base) if base else None
        return (float(v) if v is not None else None), True
    # 二十六七 / 二十七八：取前两位做约数
    if len(s) >= 3 and s[-1] in "一二三四五六七八九" and s[-2] in "一二三四五六七八九":
        base = bs.cn_numeral_to_int(s[:-1])
        return (float(base) + 0.5 if base is not None else None), True
    v = bs.cn_numeral_to_int(s)
    return (float(v) if v is not None else None), (v is None)


# ---------------------------------------------------------------------------
# 主分析
# ---------------------------------------------------------------------------
def analyze_book(
    source: str,
    out_dir: Path,
    book_map_path: str = "",
    cards_arg: str = "",
    scope: str = "all",
) -> Dict[str, Any]:
    files, chapters = bs.load_book([source])
    for i, ch in enumerate(chapters, 1):
        ch["seq_no"] = i
    total_chapters = len(chapters)
    total_chars = sum(len(re.sub(r"\s+", "", c.get("text") or "")) for c in chapters)
    full_text = "\n".join((c.get("text") or "") for c in chapters)

    candidates = discover_candidates(chapters)
    resolved, merge_log = resolve_candidates(candidates)

    # 2 字名字后缀（家名）补别名：仅在原文出现足够多、且该“名”只属于一个角色时
    canon_names = {g["name"] for g in resolved}
    given_owner: Dict[str, List[str]] = defaultdict(list)
    for g in resolved:
        name = g["name"]
        if len(name) >= 3 and name[0] in SURNAMES:
            given_owner[name[1:]].append(name)
    for g in resolved:
        name = g["name"]
        if len(name) >= 3 and name[0] in SURNAMES:
            given = name[1:]
            if (given not in canon_names and given not in NAME_STOP and len(given) >= 2
                    and len(given_owner.get(given, [])) == 1
                    and not any(ch in BAD_CHARS for ch in given) and full_text.count(given) >= 4):
                g["aliases"].append(given)

    # 重新统计每个角色的全书与逐章数据
    characters: List[Dict[str, Any]] = []
    alias_to_cid: Dict[str, str] = {}
    for idx, g in enumerate(resolved, 1):
        cid = f"c{idx:03d}"
        names = list(dict.fromkeys([g["name"]] + g["aliases"]))
        per_chapter: Dict[int, int] = {}
        total_mentions = 0
        for ch in chapters:
            cnt, _ = count_names_in_text(ch.get("text") or "", names)
            if cnt:
                per_chapter[ch["chapter_no"]] = cnt
                total_mentions += cnt
        if not total_mentions:
            continue
        first_ch = min(per_chapter)
        last_ch = max(per_chapter)
        characters.append({
            "id": cid,
            "name": g["name"],
            "aliases": [a for a in names if a != g["name"]],
            "mentions": total_mentions,
            "chapters_count": len(per_chapter),
            "chapter_mentions": per_chapter,
            "first_chapter": first_ch,
            "last_chapter": last_ch,
            "sources": g.get("sources", {}),
            "cue": g.get("cue", 0),
        })
        for n in names:
            # 长名优先占位，避免短名覆盖子串
            if n not in alias_to_cid or len(n) > len(next((k for k, v in alias_to_cid.items() if v == cid), n)):
                alias_to_cid[n] = cid

    characters.sort(key=lambda c: (-c["mentions"], -c["chapters_count"], c["name"]))
    # 重新编号（按热度）
    for i, c in enumerate(characters, 1):
        c["id"] = f"c{i:03d}"

    # 别名冲突：同一个 alias 映射到多个角色，保留最长优先（构建排序 map）
    alias_map: Dict[str, str] = {}
    for c in sorted(characters, key=lambda x: -len(x["name"])):
        for n in [c["name"]] + c["aliases"]:
            alias_map.setdefault(n, c["id"])
    cid_to_char = {c["id"]: c for c in characters}

    # 分层
    n_chars = len(characters)
    n_s = min(12, max(4, int(math.ceil(math.sqrt(max(1, n_chars)) * 0.8)))) if n_chars else 0
    n_a = min(30, max(8, int(round(n_chars * 0.15)))) if n_chars else 0
    s_cut = characters[n_s - 1]["mentions"] if n_s else 0
    for i, c in enumerate(characters):
        if i < n_s:
            c["tier"] = "S"
        elif i < n_s + n_a:
            c["tier"] = "A"
        elif c["mentions"] >= 8 and c["chapters_count"] >= 2:
            c["tier"] = "B"
        else:
            c["tier"] = "C"

    if scope == "major":
        for c in characters:
            if c["tier"] == "C":
                c["tier"] = "B"  # major 模式只是不展开 C；报告仍保留

    # 初始化统计容器
    stats: Dict[str, Dict[str, Any]] = {}
    for c in characters:
        cid = c["id"]
        stats[cid] = {
            "age_mentions": [], "dialogue": [], "dialogue_count": 0, "dialogue_chars": 0,
            "dialogue_q": 0, "dialogue_ex": 0, "explicit_samples": [], "explicit_count": 0,
            "age_values": [],
            "role_labels": Counter(), "skill_keywords": Counter(), "skill_events": [],
            "cost_evidence": [], "cost_cues": 0, "motive": 0, "motive_evidence": [],
            "knowledge": [], "appearances": [], "appearance_evidence": [],
            "agency": 0, "dumb_evidence": [], "dumb_count": 0,
            "change_events": [], "death_chapter": None,
            "iq": {k: {"pos": 0, "neg": 0, "pos_ev": [], "neg_ev": []} for k in IQ_AUTO_CUES},
            "first_sentence": "",
        }

    # 逐章 / 逐句分析
    co_sent: Counter = Counter()
    co_chapters: Counter = Counter()
    rel_type_counts: Dict[Tuple[str, str], Counter] = defaultdict(Counter)
    rel_evidence: Dict[Tuple[str, str], Dict[str, List[str]]] = defaultdict(lambda: defaultdict(list))
    # 只对前 80 名做句子级关系，控制复杂度
    rel_cids = {c["id"] for c in characters[:80]}
    name_aliases = {c["id"]: [c["name"]] + c["aliases"] for c in characters}

    REL_KW = {
        "情感/暧昧": ["喜欢", "爱你", "爱上", "老婆", "老公", "女朋友", "男朋友", "未婚妻", "未婚夫", "结婚", "亲了", "吻", "想你", "情侣", "媳妇"],
        "亲属/亲密": ["父亲", "母亲", "爸爸", "妈妈", "爷爷", "奶奶", "儿子", "女儿", "哥哥", "姐姐", "弟弟", "妹妹", "大伯", "叔叔", "婶子", "外公", "外婆", "家人"],
        "师徒/师门": ["师父", "师傅", "徒弟", "师兄", "师姐", "师弟", "师妹", "宗主", "长老", "弟子", "掌门"],
        "上下级/雇佣": ["老板", "老板娘", "下属", "司机", "经理", "董事长", "命令", "吩咐", "属下", "手下"],
        "敌对": ["杀了", "杀死", "要杀", "敌人", "仇人", "报仇", "恨你", "打死", "废了", "威胁", "敌对", "弄死", "教训"],
        "盟友/合作": ["朋友", "兄弟", "合作", "帮忙", "盟友", "联手", "相助", "救命"],
    }

    def nearest_cid(sentence: str, pos: int, present: Sequence[str]) -> Optional[str]:
        best: Optional[str] = None
        best_d = 999
        for cid in present:
            for n in name_aliases[cid]:
                start = 0
                while True:
                    p = sentence.find(n, start)
                    if p < 0:
                        break
                    if p + len(n) <= pos:
                        d = pos - (p + len(n))
                    elif p >= pos:
                        d = p - pos
                    else:
                        d = 0
                    if d < best_d:
                        best_d, best = d, cid
                    start = p + 1
        return best if best_d <= 24 else None

    ROLE_GAP_WORDS = (
        "大伯", "叔叔", "婶子", "阿姨", "爷爷", "奶奶", "妈妈", "爸爸", "父亲", "母亲", "儿子", "女儿",
        "孙子", "孙女", "老婆", "老公", "媳妇", "丈夫", "妻子", "前夫", "前妻", "师父", "师傅", "徒弟",
        "师兄", "师姐", "师弟", "师妹", "长老", "村长", "老板", "老板娘", "司机", "经理", "董事长",
        "总裁", "医生", "老人", "老者", "孩子", "姑娘", "小伙", "男人", "女人", "朋友", "兄弟",
        "姐妹", "哥哥", "姐姐", "弟弟", "妹妹", "未婚妻", "男朋友", "女朋友", "保姆", "管家", "族长",
        "宗主", "掌门", "护法", "那姑娘", "这姑娘", "此人", "那人", "这人",
        "她爸", "她妈", "他爸", "他妈", "爸", "妈", "爹", "娘", "丈母娘", "岳父", "岳母", "婆婆", "公公",
    )
    ROLE_GAP_WORDS = tuple(sorted(set(ROLE_GAP_WORDS), key=len, reverse=True))

    def age_candidates_for_sentence(sent: str, in_sent: Sequence[str]) -> List[Tuple[str, Dict[str, Any]]]:
        hits: List[Tuple[str, Dict[str, Any]]] = []
        qspans = [(m.start(), m.end(), m.group(0)) for m in QUOTE_RE.finditer(sent)]
        OTHER_PERSON_AFTER = ("的", "左右")
        PERSON_NOUNS = ("男人", "女人", "老者", "老人", "妇人", "人", "中年", "少年", "姑娘", "孩子", "老头", "老太", "家伙", "妇女", "青年", "道士", "医生", "和尚")

        for cid in in_sent:
            for n in name_aliases[cid]:
                start = 0
                while True:
                    p = sent.find(n, start)
                    if p < 0:
                        break
                    start = p + 1
                    end_name = p + len(n)
                    # 1) 名字后 22 字内
                    candidates: List[Tuple[int, re.Match]] = []
                    after = sent[end_name: end_name + 22]
                    for am in AGE_RE.finditer(after):
                        candidates.append((end_name + am.start(), am))
                    # 2) “十岁的配角”式：名字前 10 字内
                    pre = sent[max(0, p - 10):p]
                    for am in AGE_RE.finditer(pre):
                        gap_before = sent[max(0, p - 10) + am.end():p]
                        if gap_before.strip("的 ") == "":
                            candidates.append((max(0, p - 10) + am.start(), am))
                    for abs_start, am in candidates:
                        raw = am.group(0)
                        # “从六岁开始/六岁那年/六岁时”是经历起点，不是当前年龄
                        post_age = sent[abs_start + len(raw):abs_start + len(raw) + 4]
                        if post_age.startswith(("开始", "那年", "的时候", "时", "起")):
                            continue
                        if sent[max(0, abs_start - 3):abs_start].rstrip().endswith("从"):
                            continue
                        if abs_start >= end_name:
                            gap = sent[end_name:abs_start]
                            if len(gap) > 16:
                                continue
                            if any(rw in gap for rw in ROLE_GAP_WORDS):
                                continue
                            # 跨逗号后若换了新描述（未见“今年/才/已经/现在/看起来…”）则跳过
                            if "，" in gap:
                                tail = gap.rsplit("，", 1)[1]
                                if not tail.startswith(("今年", "才", "已经", "现在", "看起来", "表面", "实际", "其实", "年龄", "年纪")):
                                    continue
                            pre6 = sent[max(0, abs_start - 8):abs_start]
                            if any(x in pre6 for x in ("一个", "一位", "这个", "那个", "有个", "几个", "两个", "三个", "一群")) or pre6.rstrip().endswith("个"):
                                continue
                            post8 = sent[abs_start + len(raw):abs_start + len(raw) + 10]
                            if (post8.startswith(tuple("的" + x for x in PERSON_NOUNS) + PERSON_NOUNS + ("外貌", "模样", "样子", "外表", "那个", "这个", "那人", "这人"))):
                                continue
                            if any(x in post8[:8] for x in ("男童", "女童", "孩童", "声音", "眼神", "小孩", "娃娃")):
                                continue
                            if post8.startswith("左右") and "的" in post8[:4]:
                                continue
                        # 差值/比较语境
                        pre6 = sent[max(0, abs_start - 6):abs_start]
                        if any(x in pre6 for x in ("大", "小", "差", "多", "少", "几")):
                            continue
                        if abs_start >= end_name and any(x in sent[end_name:abs_start] for x in ("大", "小", "差")):
                            continue
                        # 中间出现另一个角色名，则年龄属于更近的那个人
                        other_in_gap = False
                        gap_region = sent[end_name:abs_start] if abs_start >= end_name else sent[abs_start:end_name]
                        for cid2 in in_sent:
                            if cid2 == cid:
                                continue
                            if any(n2 in gap_region for n2 in name_aliases[cid2]):
                                other_in_gap = True
                                break
                        if other_in_gap:
                            # 引号内年龄：若引号前主语正是本人，允许（如“角色丙搂着女主：我今年23岁”）
                            qs = next(((a, b, q) for a, b, q in qspans if a < abs_start < b), None)
                            allow_self = False
                            if qs:
                                a0 = qs[0]
                                prefix0 = sent[:a0]
                                first_c, first_p = None, 999
                                for cid2 in in_sent:
                                    for n2 in name_aliases[cid2]:
                                        qp0 = prefix0.find(n2)
                                        if 0 <= qp0 < first_p:
                                            first_p, first_c = qp0, cid2
                                allow_self = (first_c == cid)
                            if not allow_self:
                                continue
                        if "多少岁" in sent[max(0, abs_start - 2):abs_start + len(raw) + 2]:
                            continue
                        # 引号内年龄：归属判断
                        qspan = next(((a, b, q) for a, b, q in qspans if a < abs_start < b), None)
                        if qspan:
                            a, b, q = qspan
                            inside = q
                            # 引号里先出现自己的名字/别名则允许
                            rel_pos = abs_start - a
                            if not any(n in inside[:rel_pos] for n in name_aliases[cid]):
                                # 否则看引号前主语：取整句里最早出现的人名（处理“角色丙搂着女主：我今年23岁”）
                                prefix = sent[:a]
                                best_cid, best_pos = None, 999
                                for cid2 in in_sent:
                                    for n2 in name_aliases[cid2]:
                                        qp = prefix.find(n2)
                                        if qp >= 0 and qp < best_pos:
                                            best_pos, best_cid = qp, cid2
                                if best_cid != cid:
                                    continue
                        val, approx = parse_age_token(raw)
                        hits.append((cid, {
                            "chapter_no": ch_no, "text": raw, "value": val, "approx": approx,
                            "evidence": _snippet(sent, 60),
                        }))
        return hits

    for ch in chapters:
        ch_no = ch["chapter_no"]
        text = ch.get("text") or ""
        title = ch.get("title") or ""
        present: List[str] = []
        for c in characters:
            if ch_no in c["chapter_mentions"]:
                present.append(c["id"])
        if not present:
            continue
        # chapter co-occurrence
        p_rel = [cid for cid in present if cid in rel_cids]
        for i in range(len(p_rel)):
            for j in range(i + 1, len(p_rel)):
                co_chapters[(p_rel[i], p_rel[j])] += 1
        sentences = _split_sentences(text)
        for sent in sentences:
            if not sent:
                continue
            in_sent: List[str] = []
            for cid in present:
                if any(n in sent for n in name_aliases[cid]):
                    in_sent.append(cid)
            if not in_sent:
                continue
            # 关系共句
            rel_in = [cid for cid in in_sent if cid in rel_cids]
            for i in range(len(rel_in)):
                for j in range(i + 1, len(rel_in)):
                    pair = tuple(sorted((rel_in[i], rel_in[j])))
                    co_sent[pair] += 1
                    if len(rel_evidence[pair]) < 6 or sum(len(v) for v in rel_evidence[pair].values()) < 6:
                        for rtype, kws in REL_KW.items():
                            if any(k in sent for k in kws):
                                rel_type_counts[pair][rtype] += 1
                                if len(rel_evidence[pair][rtype]) < 2:
                                    rel_evidence[pair][rtype].append(_snippet(sent, 70))
            # 年龄：只认“名字附近 16 字内、且中间无亲属/他人名”的直接表述
            for owner, item in age_candidates_for_sentence(sent, in_sent):
                st = stats[owner]
                if not any(x["chapter_no"] == ch_no and x["text"] == item["text"] and x["evidence"] == item["evidence"] for x in st["age_mentions"]):
                    st["age_mentions"].append(item)
                val, approx = item["value"], item["approx"]
                if val is not None and not any(x["chapter_no"] == ch_no and x["value"] == val for x in st["age_values"]):
                    st["age_values"].append({"chapter_no": ch_no, "value": val, "approx": approx})

            for cid in in_sent:
                c = cid_to_char[cid]
                st = stats[cid]
                names = name_aliases[cid]
                aliases = names
                # 首次出场句子
                if not st["first_sentence"] and ch_no == c["first_chapter"]:
                    st["first_sentence"] = _snippet(sent, 70)
                # 主语/主动性：句首或标点后出现名字
                for n in aliases:
                    m_sub = re.search(r"(?:^|[，。！？；：\n“”\"」』])\s*" + re.escape(n), sent)
                    if m_sub:
                        st["agency"] += 1
                        break
                # 角色标签：只认“名字附近 + 身份句式”，避免把别人的大伯/爷爷算给主角
                for n in aliases:
                    p = 0
                    while True:
                        np = sent.find(n, p)
                        if np < 0:
                            break
                        p = np + 1
                        after_name = sent[np + len(n): np + len(n) + 14]
                        if after_name.startswith("的"):
                            continue
                        for kw in sorted(set(ROLE_LEXICON), key=len, reverse=True):
                            kp = after_name.find(kw)
                            if kp < 0 or kp > 10:
                                continue
                            if kw == "太太" and kp > 0 and after_name[kp - 1] in "老小大":
                                continue
                            if after_name[kp + len(kw):].startswith("的"):
                                continue
                            gap = after_name[:kp]
                            gs = gap.strip("，, ")
                            role_verbs = ("是", "成了", "当上", "当了", "作为", "身为", "这个", "这位", "一个")
                            if "，" in gap or "," in gap:
                                tail_part = re.split(r"[，,]", gap)[-1].strip()
                                if not tail_part.startswith(role_verbs):
                                    continue
                                gs = tail_part
                            if gs and not gs.startswith(role_verbs):
                                continue
                            if gs.startswith("是") and gs[1:2] in set("想说要因在为把被给让由从对向跟不没有也都还就才又可会能愿敢怕担属"):
                                continue
                            if kw in KINSHIP_ROLES:
                                if not gs.startswith(("是", "成了", "当上", "当了", "作为", "身为", "这个", "这位")):
                                    continue
                            st["role_labels"][kw] += 1
                            break
                # 技能关键词
                for kw in SKILL_LEXICON:
                    if kw in sent:
                        st["skill_keywords"][kw] += sent.count(kw)
                # 技能事件（只看叙述句，避免“拍死了蚊子”这类对白噪声）
                narration = QUOTE_RE.sub("", sent)
                for am in ABILITY_RE.finditer(narration):
                    verb, _, obj = am.group(1), am.group(2), am.group(3)
                    obj = re.sub(r"^[了着过]+", "", obj).strip()
                    obj = re.split(r"(?:别人|自己|之后|以后|时候|的话|一次|一脚|一拳|一下|一天|一年|一会|怎么|怎|这么|那么|竟然|的|地|得|吗|呢|吧|啊|了|就|都|也|却|，|,)", obj)[0].strip()
                    if len(obj) < 1 or obj in ("什么", "一些", "东西", "里"):
                        continue
                    if not (SKILL_OBJECT_RE.search(obj) or (
                            verb in ("突破", "晋升", "达到") and re.search(r"(武者|期|境|层|重|级|段|巅峰|初期|中期|后期|大乘|渡劫|化神|合体|金丹|筑基|炼气)", obj))):
                        continue
                    ev = {"chapter_no": ch_no, "phrase": _trim(verb + obj, 24), "evidence": _snippet(sent, 60)}
                    if len(st["skill_events"]) < 40 and not any(x["phrase"] == ev["phrase"] and x["chapter_no"] == ch_no for x in st["skill_events"]):
                        st["skill_events"].append(ev)
                # 代价/限制
                for cue in COST_CUES:
                    if cue in sent:
                        st["cost_cues"] += 1
                        if len(st["cost_evidence"]) < 5:
                            st["cost_evidence"].append({"chapter_no": ch_no, "cue": cue, "evidence": _snippet(sent, 60)})
                        break
                # 动机
                for cue in MOTIVE_CUES:
                    if cue in sent:
                        st["motive"] += 1
                        if len(st["motive_evidence"]) < 5:
                            st["motive_evidence"].append({"chapter_no": ch_no, "cue": cue, "evidence": _snippet(sent, 60)})
                        break
                # 信息账本线索
                if any(cue in sent for cue in KNOW_CUES) and len(st["knowledge"]) < 12:
                    st["knowledge"].append({"chapter_no": ch_no, "evidence": _snippet(sent, 70)})
                # 外貌
                if DESC_RE.search(sent) and len(st["appearances"]) < 6:
                    st["appearances"].append({"chapter_no": ch_no, "evidence": _snippet(sent, 60)})
                # IQ 线索
                for dim, cfg in IQ_AUTO_CUES.items():
                    for polarity, cue_list in (("pos", cfg["pos"]), ("neg", cfg["neg"])):
                        hit = next((q for q in cue_list if q in sent), None)
                        if hit:
                            # 简单语境纠偏：“不小心/忍住冲动”不算负面
                            if polarity == "neg" and hit in ("小心", "冲动") and any(x in sent for x in ("不小心", "忍住", "强忍", "克制")):
                                continue
                            d = st["iq"][dim]
                            d[polarity] += 1
                            if len(d[polarity + "_ev"]) < 3:
                                d[polarity + "_ev"].append({"chapter_no": ch_no, "cue": hit, "evidence": _snippet(sent, 60)})
                # 变化事件（只看叙述句；弱事件需要强语境，避免“回来/发现”刷屏）
                cm = CHANGE_RE.search(narration)
                if cm:
                    word = cm.group(1)
                    weak = word in ("离开", "回到", "回来", "发现", "决定", "打算", "计划", "达到")
                    if weak and not re.search(r"(终于|正式|第一次|再也|永远|彻底|从此|决定离开|决定回去|决定加入|正式加入|武者|期|境|层|重|级|段|巅峰|初期|中期|后期|大乘|渡劫|化神|合体|金丹|筑基|炼气)", sent):
                        cm = None
                if cm:
                    ev_type = _change_type(cm.group(1))
                    ev = {"chapter_no": ch_no, "title": title, "type": ev_type, "change": cm.group(1), "evidence": _snippet(sent, 60)}
                    if (len(st["change_events"]) < 400
                            and sum(1 for x in st["change_events"] if x["change"] == ev["change"]) < 6
                            and not any(x["chapter_no"] == ch_no and x["type"] == ev_type and x["change"] == ev["change"] for x in st["change_events"])):
                        st["change_events"].append(ev)
                    if ev_type == "死亡/退场" and st["death_chapter"] is None and any(k in sent for k in ("死了", "死亡", "去世", "被杀", "杀死")):
                        st["death_chapter"] = ch_no

    # 对话归属（整本扫描；只在同一自然段内归属，避免跨段误挂）
    for ch in chapters:
        text = ch.get("text") or ""
        present = [c["id"] for c in characters if ch["chapter_no"] in c["chapter_mentions"]]
        if not present:
            continue
        for para in re.split(r"\n+", text):
            if not para.strip():
                continue
            matches = list(QUOTE_RE.finditer(para))
            if not matches:
                continue
            for m in matches:
                quote = (m.group(1) or "").strip()
                if not quote or len(quote) > 500:
                    continue
                before = para[max(0, m.start() - 38):m.start()]
                after = para[m.end(): m.end() + 38]
                best_cid: Optional[str] = None
                best_score = 999
                for cid in present:
                    for n in name_aliases[cid]:
                        p = before.rfind(n)
                        if p >= 0:
                            d = len(before) - (p + len(n))
                            if d < best_score and d <= 24:
                                best_score, best_cid = d, cid
                        p = after.find(n)
                        if p >= 0:
                            pre = after[:p].rstrip("，, ")
                            is_object = p > 0 and (re.search(r"[对向朝跟给冲]", pre[-5:]) or pre.endswith(("看着", "望着", "搂着", "抱着", "拉着", "凑到", "转身", "回头", "摸了摸", "拍了拍", "的")))
                            if not is_object:
                                d = p
                                if d < best_score and d <= 16:
                                    best_score, best_cid = d, cid
                if best_cid:
                    st = stats[best_cid]
                    st["dialogue_count"] += 1
                    st["dialogue_chars"] += len(quote)
                    if "？" in quote or "?" in quote:
                        st["dialogue_q"] += 1
                    if "！" in quote or "!" in quote:
                        st["dialogue_ex"] += 1
                    if len(st["dialogue"]) < 160:
                        st["dialogue"].append({
                            "chapter_no": ch["chapter_no"], "text": _trim(quote, 120), "length": len(quote),
                        })
                # 显式归属（同段“名字+说/道/问/：”或引号后“名字+说”）：用于声线例句
                explicit_cid = _explicit_speaker(para, m.start(), m.end(), present, name_aliases)
                if explicit_cid:
                    est = stats[explicit_cid]
                    est["explicit_count"] += 1
                    if len(est["explicit_samples"]) < 80:
                        est["explicit_samples"].append({
                            "chapter_no": ch["chapter_no"], "text": _trim(quote, 100), "length": len(quote),
                        })

    # 汇总每个角色
    for c in characters:
        cid = c["id"]
        st = stats[cid]
        c["dialogue_spans"] = st["dialogue_count"]
        c["dialogue_chars"] = st["dialogue_chars"]
        c["dialogue_ratio"] = round(c["dialogue_chars"] / max(1, total_chars), 4)
        c["mention_per_10k"] = round(c["mentions"] * 10000 / max(1, total_chars), 1)
        # age
        ages = st["age_values"]
        explicit = [x for x in ages if x["value"] is not None]
        age_mentions = st["age_mentions"]
        age_status = "未明示"
        age_summary: Dict[str, Any] = {"status": "未明示", "first": None, "last": None, "values": [], "mentions": age_mentions[:12]}
        if explicit:
            exact = [x for x in explicit if not x["approx"]]
            age_status = "明示" if exact else "推断"
            use_vals = exact if exact else explicit
            first_v = use_vals[0]["value"]
            last_v = use_vals[-1]["value"]
            age_summary.update({
                "status": age_status,
                "first": first_v, "last": last_v,
                "first_text": age_mentions[0]["text"] if age_mentions else "",
                "values": [{"chapter_no": x["chapter_no"], "value": x["value"], "approx": x["approx"]} for x in explicit[:12]],
            })
        elif age_mentions:
            age_summary = {"status": "推断", "first": None, "last": None, "values": [], "mentions": age_mentions[:12],
                           "note": "只有约数/无法归一化"}
        c["age"] = age_summary
        # profile
        labels = [k for k, _ in st["role_labels"].most_common(8)]
        _age0 = age_summary.get("first")
        if _age0 is not None and _age0 < 14:
            labels = [k for k in labels if k not in ("前夫", "前妻", "丈夫", "妻子", "父亲", "母亲", "爸爸", "妈妈", "老公", "老婆")]
        labels = labels[:6]
        c["role_labels"] = labels
        c["profile"] = {
            "identity": "、".join(labels[:3]) if labels else "未明示",
            "role_labels": labels,
            "age": age_summary,
            "first_chapter": c["first_chapter"],
            "last_chapter": c["last_chapter"],
            "first_sentence": st["first_sentence"],
            "appearance": [x["evidence"] for x in st["appearances"][:4]],
        }
        skill_events = st["skill_events"]
        if c["tier"] == "S":
            skill_events = skill_events[:30]
        elif c["tier"] == "A":
            skill_events = skill_events[:18]
        elif c["tier"] == "B":
            skill_events = skill_events[:8]
        else:
            skill_events = skill_events[:3]
        c["skills"] = {
            "keywords": [{"name": k, "count": v} for k, v in st["skill_keywords"].most_common(10)],
            "events": skill_events,
            "cost_cues": st["cost_cues"],
            "cost_evidence": st["cost_evidence"][:4],
        }
        # IQ auto
        dims_scores: Dict[str, float] = {}
        dims_detail: Dict[str, Any] = {}
        total_ev = 0
        for dim, d in st["iq"].items():
            pos, neg = d["pos"], d["neg"]
            total_ev += pos + neg
            if pos + neg == 0:
                dims_detail[dim] = {"label": DIM_LABELS[dim], "score": None, "pos": 0, "neg": 0,
                                    "pos_evidence": [], "neg_evidence": []}
                continue
            # 正/负线索比例 + 平滑；证据太薄时向 3 分收缩
            ratio = (pos + 1.0) / (pos + neg + 2.0)
            sc = 1.0 + 4.0 * ratio
            if pos + neg < 4:
                sc = sc * 0.5 + 3.0 * 0.5
            sc = round(max(1.0, min(5.0, sc)), 1)
            dims_scores[dim] = sc
            dims_detail[dim] = {"label": DIM_LABELS[dim], "score": sc, "pos": pos, "neg": neg,
                                "pos_evidence": d["pos_ev"], "neg_evidence": d["neg_ev"]}
        auto_iq: Dict[str, Any] = {
            "scores": dims_scores, "dims": dims_detail, "evidence_count": total_ev,
            "confidence": "high" if total_ev >= 30 else "mid" if total_ev >= 8 else "low" if total_ev > 0 else "none",
            "note": "自动规则线索分，不是最终结论；S/A 级请用人工卡 iq_audit 复核。",
        }
        if dims_scores:
            ws = ea.weighted_score(dims_scores, ea.IQ_DIMS)
            auto_iq.update({"score": ws["score"], "grade": ws["grade"], "avg": ws["avg"],
                            "top_strengths": ws["top_strengths"], "top_weaknesses": ws["top_weaknesses"]})
        else:
            auto_iq.update({"score": None, "grade": "—", "avg": None, "top_strengths": [], "top_weaknesses": []})
        c["iq"] = {"auto": auto_iq, "manual": None, "final": auto_iq}
        # timeline：跨全书均匀抽样，避免只覆盖前 100 章
        timeline = st["change_events"]
        cap = 100 if c["tier"] == "S" else 60 if c["tier"] == "A" else 20 if c["tier"] == "B" else 5
        if len(timeline) > cap:
            if cap <= 1:
                timeline = timeline[:cap]
            else:
                idx = [round(i * (len(timeline) - 1) / (cap - 1)) for i in range(cap)]
                timeline = [timeline[i] for i in sorted(set(idx))]
        c["timeline"] = timeline
        c["death_chapter"] = st["death_chapter"]
        # voice
        voice = _voice_stats(st, c["tier"])
        c["voice"] = voice
        # risks（先填角色层，关系/IQ 之后补）
        c["_st"] = {
            "agency": st["agency"], "motive": st["motive"], "motive_evidence": st["motive_evidence"][:4],
            "dumb_evidence": st["dumb_evidence"], "dumb_count": st["dumb_count"],
            "knowledge": st["knowledge"][:10],
        }
        c["risks"] = _build_risks(c, st, total_chapters)
        c["arc"] = {"type": None, "want": None, "need": None, "turning_points": [], "ending_state": None}
        c["knowledge_ledger"] = st["knowledge"][:10] if c["tier"] in ("S", "A") else []
        c["_change_events"] = st["change_events"]

    # 关系图
    pair_list: List[Tuple[Tuple[str, str], int, int]] = []
    for pair, cc in co_chapters.items():
        if pair[0] in cid_to_char and pair[1] in cid_to_char:
            cs = co_sent.get(pair, 0)
            if cc >= 2 or cs >= 2:
                pair_list.append((pair, cc, cs))
    pair_list.sort(key=lambda x: (-(x[1] * 2 + x[2]), -x[1]))
    edges: List[Dict[str, Any]] = []
    for pair, cc, cs in pair_list[:80]:
        a, b = cid_to_char[pair[0]], cid_to_char[pair[1]]
        tc = rel_type_counts.get(pair, Counter())
        rtype = None
        for rt, th in (("情感/暧昧", 2), ("敌对", 2), ("师徒/师门", 3), ("上下级/雇佣", 3),
                       ("盟友/合作", 4), ("亲属/亲密", 3)):
            if tc.get(rt, 0) >= th:
                rtype = rt
                break
        if rtype is None:
            rtype = tc.most_common(1)[0][0] if tc and tc.most_common(1)[0][1] >= 2 else "同场/熟识"
        # 未成年角色不判“情感/暧昧”
        if any((x["age"].get("first") is not None and x["age"].get("first") < 14) for x in (a, b)):
            if rtype == "情感/暧昧":
                rtype = "亲属/亲密" if tc.get("亲属/亲密", 0) >= 2 else "同场/熟识"
        ev = []
        for rt, lst in rel_evidence.get(pair, {}).items():
            ev.extend(lst[:1])
        edges.append({
            "source": a["id"], "source_name": a["name"],
            "target": b["id"], "target_name": b["name"],
            "type": rtype, "shared_chapters": cc, "co_sentences": cs,
            "weight": round(cc * 2 + cs, 1),
            "first_chapter": max(a["first_chapter"], b["first_chapter"]),
            "last_chapter": min(a["last_chapter"], b["last_chapter"]),
            "evidence": ev[:2],
        })
    rel_map: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for e in edges:
        rel_map[e["source"]].append({"other": e["target_name"], "other_id": e["target"], "type": e["type"],
                                     "shared_chapters": e["shared_chapters"], "co_sentences": e["co_sentences"],
                                     "evidence": e["evidence"]})
        rel_map[e["target"]].append({"other": e["source_name"], "other_id": e["source"], "type": e["type"],
                                     "shared_chapters": e["shared_chapters"], "co_sentences": e["co_sentences"],
                                     "evidence": e["evidence"]})
    for c in characters:
        c["relationships"] = rel_map.get(c["id"], [])[:10]

    # 清理内部字段 & 补关系风险
    for c in characters:
        st = c.pop("_st", {})
        c.pop("_change_events", None)
        # 信息账本补到 profile? 保留在 knowledge_ledger
        # 若有人工卡中 IQ，后续覆盖
    return {
        "schema_version": "1.0",
        "generator": f"character_atlas.py v{VERSION}",
        "generated_at": _now(),
        "source": {"files": [str(f) for f in files], "book_map": book_map_path or ""},
        "disclaimer": DISCLAIMER,
        "chapters": total_chapters,
        "total_chars": total_chars,
        "candidates_found": len(candidates),
        "alias_merges": merge_log,
        "tier_cut": {"S": s_cut, "n_S": n_s, "n_A": n_a},
        "summary": _build_summary(characters, total_chapters, total_chars, edges, len(candidates), merge_log),
        "characters": characters,
        "relationships": edges,
    }


def _now() -> str:
    from datetime import datetime
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _change_type(word: str) -> str:
    w = str(word or "")
    if any(k in w for k in ("突破", "晋升", "达到", "练成", "学会", "掌握", "觉醒", "修成", "炼成", "修炼")):
        return "能力/成长"
    if any(k in w for k in ("受伤", "中毒", "重伤", "被抓", "被俘", "失踪", "死", "去世", "被杀", "杀死", "死亡")):
        return "危险/退场"
    if any(k in w for k in ("结婚", "离婚", "嫁", "分手", "成为", "师父", "徒弟", "兄弟", "姐妹")):
        return "身份/关系"
    if any(k in w for k in ("离开", "回到", "回来", "加入", "叛变", "背叛", "接任", "接掌", "继承", "当上")):
        return "位置/立场"
    if any(k in w for k in ("决定", "打算", "计划", "发现", "闭关", "出关", "飞升", "渡劫", "转世", "重生")):
        return "选择/转折"
    return "事件"


def _voice_stats(st: Dict[str, Any], tier: str) -> Dict[str, Any]:
    n = int(st.get("dialogue_count") or 0)
    n = max(n, int(st.get("explicit_count") or 0))
    if not n:
        return {"spans": 0, "avg_len": 0, "question_ratio": 0, "exclamation_ratio": 0,
                "samples": [], "address_terms": [], "explicit_ratio": 0}
    total_len = int(st.get("dialogue_chars") or 0)
    q = int(st.get("dialogue_q") or 0)
    ex = int(st.get("dialogue_ex") or 0)
    pool = st.get("explicit_samples") or st.get("dialogue") or []
    # 地址称谓：从已存对白样本里收“小X/老X/阿X/X老板/X医生/X师父”
    addrs: Counter = Counter()
    addr_stop = {"小心", "小时", "小世", "老子", "小子", "老狗", "老道", "老实", "老是", "老远", "小命",
                 "小嘴", "小脸", "小手", "小脚", "小声", "小看", "老脸", "老命", "小眼", "老娘", "小弟"}
    for d in (st.get("dialogue") or []):
        for m in re.finditer(r"(?:小|老|阿)[\u4e00-\u9fff]", d["text"]):
            if m.group(0) not in addr_stop:
                addrs[m.group(0)] += 1
        for m in re.finditer(r"[\u4e00-\u9fff]{1,2}(?:老板|老板娘|医生|师父|师傅|哥|姐|叔|姨|爷|奶|总|少)", d["text"]):
            if m.group(0) not in addr_stop:
                addrs[m.group(0)] += 1
    # 例句取显式归属的，按章节均匀抽样；不够再用宽归属
    samples: List[str] = []
    if pool:
        good = [d for d in pool if len(d["text"]) >= 8] or pool
        step = max(1, len(good) // 5)
        for d in good[::step][:3]:
            samples.append(_trim(d["text"], 60))
        longest = max(good, key=lambda x: x["length"])
        if longest["text"] not in samples:
            samples.append(_trim(longest["text"], 60))
    return {
        "spans": n,
        "avg_len": round(total_len / n, 1),
        "question_ratio": round(q / n, 3),
        "exclamation_ratio": round(ex / n, 3),
        "samples": samples[:5],
        "address_terms": [x for x, _ in addrs.most_common(6)],
        "explicit_ratio": round(min(1.0, int(st.get("explicit_count") or 0) / max(1, n)), 3),
    }


def _build_risks(c: Dict[str, Any], st: Dict[str, Any], total_chapters: int) -> List[Dict[str, Any]]:
    risks: List[Dict[str, Any]] = []
    mentions = c["mentions"]
    chapters = c["chapter_mentions"]
    # 1) 年龄冲突 / 突降
    vals = st["age_values"]
    if len(vals) >= 2:
        # 只报“同一章多个明显不同年龄”（清晰冲突）；跨章年龄下降可能是回忆/时间流速，不直接判冲突
        by_ch: Dict[int, set] = defaultdict(set)
        for v in vals:
            if not v["approx"]:
                by_ch[v["chapter_no"]].add(v["value"])
        for ch_no, vs in by_ch.items():
            if len(vs) >= 2 and max(vs) - min(vs) >= 3:
                risks.append({"type": "年龄冲突", "severity": "mid",
                              "detail": f"同一章出现多个年龄：{sorted(vs)}", "evidence": f"第{ch_no}章"})
                break
    # 2) 掉线
    if mentions >= 50 and len(chapters) >= 2:
        chs_sorted = sorted(chapters)
        gaps = [(chs_sorted[i + 1] - chs_sorted[i], chs_sorted[i], chs_sorted[i + 1]) for i in range(len(chs_sorted) - 1)]
        if gaps:
            gap, a, b = max(gaps)
            if gap >= max(40, int(total_chapters * 0.08)):
                risks.append({"type": "长期掉线", "severity": "mid",
                              "detail": f"第{a}章后消失 {gap} 章，直到第{b}章才再出现", "evidence": ""})
    # 3) 声线弱
    if mentions >= 80 and c["dialogue_spans"] <= 2:
        risks.append({"type": "声线缺失", "severity": "mid",
                      "detail": f"全书被提及 {mentions} 次，但可归属对白仅 {c['dialogue_spans']} 段", "evidence": ""})
    # 4) 动机弱
    if mentions >= 80 and st["motive"] == 0:
        risks.append({"type": "目标/动机线索少", "severity": "mid",
                      "detail": "未检出“希望/决定/打算/为了/目标”等动机线索，可能偏功能化", "evidence": ""})
    # 5) 能力膨胀
    gain_n = sum(1 for e in st["skill_events"] if any(k in e["phrase"] for k in ("突破", "晋升", "学会", "练成", "掌握", "觉醒", "获得", "得到", "传承", "达到")))
    if gain_n >= 5 and st["cost_cues"] == 0:
        risks.append({"type": "能力膨胀", "severity": "mid",
                      "detail": f"检出 {gain_n} 次获得/突破类事件，但未见代价/限制/反噬线索", "evidence": ""})
    # 6) 疑似降智（仅高证据）
    neg_total = sum(d["neg"] for d in st["iq"].values())
    if neg_total >= 6 and st.get("dumb_evidence"):
        risks.append({"type": "决策线索偏弱", "severity": "low",
                      "detail": f"负面决策线索 {neg_total} 条，需人工复核是否降智", "evidence": st["dumb_evidence"][0].get("evidence", "")})
    # 7) 死亡后仍出场
    if st.get("death_chapter"):
        later = sum(v for k, v in chapters.items() if k > st["death_chapter"] + 1)
        if later >= 3:
            risks.append({"type": "退场后仍出场", "severity": "low",
                          "detail": f"第{st['death_chapter']}章出现死亡/退场线索，但之后仍有 {later} 次提及（可能假死/回忆/误判）", "evidence": ""})
    # 8) 工具人（出场多、主动性低）
    if mentions >= 40 and len(chapters) >= 5 and st["agency"] < mentions * 0.05 and st["motive"] == 0:
        risks.append({"type": "疑似工具人", "severity": "low",
                      "detail": f"出场 {len(chapters)} 章但主语动作少、无目标线索", "evidence": ""})
    return risks


def _build_summary(characters: Sequence[Dict[str, Any]], total_chapters: int, total_chars: int,
                   edges: Sequence[Dict[str, Any]], candidates_found: int, merge_log: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    tiers = Counter(c["tier"] for c in characters)
    risk_counter = Counter(r["type"] for c in characters for r in c.get("risks", []))
    age_stated = sum(1 for c in characters if c["age"]["status"] == "明示")
    return {
        "characters": len(characters),
        "candidates_found": candidates_found,
        "alias_merged": len(merge_log),
        "tiers": {"S": tiers.get("S", 0), "A": tiers.get("A", 0), "B": tiers.get("B", 0), "C": tiers.get("C", 0)},
        "age_stated": age_stated,
        "age_unknown": sum(1 for c in characters if c["age"]["status"] == "未明示"),
        "dialogue_spans": sum(c["dialogue_spans"] for c in characters),
        "edges": len(edges),
        "top": [{"name": c["name"], "tier": c["tier"], "mentions": c["mentions"], "chapters": c["chapters_count"]} for c in characters[:15]],
        "risk_counts": dict(risk_counter.most_common()),
    }


# ---------------------------------------------------------------------------
# 人工卡合并 / 校验
# ---------------------------------------------------------------------------
def _load_cards(cards_arg: str, out_dir: Path) -> List[Dict[str, Any]]:
    cards: List[Dict[str, Any]] = []
    paths: List[Path] = []
    if cards_arg:
        p = Path(cards_arg)
        if p.is_dir():
            paths.extend(sorted(p.glob("*.json")))
        elif p.exists():
            paths.append(p)
    else:
        base = out_dir / "characters"
        for cand in (base / "cards.json",):
            if cand.exists():
                paths.append(cand)
        if (base / "cards").exists():
            paths.extend(sorted((base / "cards").glob("*.json")))
    seen = set()
    for p in paths:
        try:
            data = _load_json(p)
        except Exception:
            continue
        items = data.get("cards", []) if isinstance(data, dict) else data if isinstance(data, list) else []
        if isinstance(data, dict) and "name" in data:
            items = [data]
        for it in items:
            if not isinstance(it, dict):
                continue
            name = str(it.get("name") or "").strip()
            if not name or name in seen:
                continue
            seen.add(name)
            cards.append(it)
    return cards


def validate_card(card: Dict[str, Any]) -> List[str]:
    errs: List[str] = []
    if not isinstance(card, dict):
        return ["卡不是 JSON 对象"]
    if not str(card.get("name") or "").strip():
        errs.append("缺少 name")
    iq = card.get("iq_audit")
    if isinstance(iq, dict):
        scores = iq.get("scores")
        if not isinstance(scores, dict):
            errs.append("iq_audit.scores 必须是对象")
        else:
            for k in ea.IQ_DIMS:
                if k not in scores:
                    errs.append(f"iq_audit.scores.{k} 缺失")
                    continue
                try:
                    v = float(scores.get(k))
                    if v < 1 or v > 5:
                        raise ValueError
                except (TypeError, ValueError):
                    errs.append(f"iq_audit.scores.{k} 必须是 1–5 数字")
    for key in ("skills", "timeline", "relationships", "knowledge_ledger"):
        if key in card and card[key] is not None and not isinstance(card[key], list):
            errs.append(f"{key} 必须是数组")
    return errs


def merge_cards(report: Dict[str, Any], cards: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    by_name = {c["name"]: c for c in report["characters"]}
    by_alias: Dict[str, Dict[str, Any]] = {}
    for c in report["characters"]:
        for a in c.get("aliases", []):
            by_alias.setdefault(a, c)
    valid_count = 0
    invalid: List[Dict[str, Any]] = []
    for card in cards:
        errs = validate_card(card)
        if errs:
            invalid.append({"name": card.get("name"), "errors": errs})
            continue
        name = str(card.get("name")).strip()
        c = by_name.get(name) or by_alias.get(name)
        if not c:
            invalid.append({"name": name, "errors": ["未在全量名录中找到该角色（请检查名字/别名）"]})
            continue
        valid_count += 1
        c["manual"] = card
        c["manual_provided"] = True
        # 人工年龄覆盖
        if isinstance(card.get("age"), dict):
            ma = card["age"]
            c["age"] = {
                "status": ma.get("status") or c["age"].get("status"),
                "first": c["age"].get("first"), "last": c["age"].get("last"),
                "text": ma.get("text") or "",
                "note": ma.get("note") or "",
                "values": c["age"].get("values", []),
                "mentions": c["age"].get("mentions", []),
                "manual": True,
            }
            c["profile"]["age"] = c["age"]
            c["profile"]["identity"] = card.get("identity") or c["profile"].get("identity")
        # IQ 人工
        if isinstance(card.get("iq_audit"), dict):
            res = ea.compute_iq(card["iq_audit"])
            c["iq"]["manual"] = res
            c["iq"]["final"] = res
        # 人工技能
        if isinstance(card.get("skills"), list):
            c["skills"]["manual"] = card["skills"]
        # 人工时间线
        if isinstance(card.get("timeline"), list):
            c["timeline_manual"] = card["timeline"]
        # 人工关系
        if isinstance(card.get("relationships"), list):
            c["relationships_manual"] = card["relationships"]
        # 人工知识账本
        if isinstance(card.get("knowledge_ledger"), list):
            c["knowledge_ledger"] = card["knowledge_ledger"]
        # 人工声线
        if isinstance(card.get("voice"), dict):
            c["voice_manual"] = card["voice"]
        # 人工弧线
        if isinstance(card.get("arc"), dict):
            c["arc"] = card["arc"]
        if card.get("narrative_function"):
            c["narrative_function"] = card["narrative_function"]
        if card.get("personality"):
            c["personality"] = card["personality"]
        if card.get("appearance") and isinstance(card.get("appearance"), list):
            c["profile"]["appearance"] = card["appearance"]
        # 服化道阶段（可选）：不覆盖主表，只把人工卡内容带入报告与 Identity 汇聚
        if isinstance(card.get("costume_profile"), dict):
            c["costume_profile"] = card["costume_profile"]
    report["manual_cards"] = {"provided": len(cards), "valid": valid_count, "invalid": invalid}
    # 更新 summary
    report["summary"]["manual_valid"] = valid_count
    report["summary"]["manual_invalid"] = len(invalid)
    return report


# ---------------------------------------------------------------------------
# 渲染
# ---------------------------------------------------------------------------
def _tier_char(c: Dict[str, Any]) -> str:
    return str(c.get("tier") or "C")


def _char_iq_final(c: Dict[str, Any]) -> Dict[str, Any]:
    iq = c.get("iq") or {}
    return iq.get("final") or iq.get("auto") or {}


def _char_iq_label(c: Dict[str, Any]) -> str:
    f = _char_iq_final(c)
    if f.get("score") is None:
        return "—"
    return f"{f.get('score')}（{f.get('grade', '—')}）"


def render_md(rep: Dict[str, Any]) -> str:
    s = rep["summary"]
    out: List[str] = []
    out.append("# 全书角色图谱（Character Atlas）\n")
    out.append(f"> 生成器：{rep['generator']} · 生成时间：{rep['generated_at']}\n>\n> {rep['disclaimer']}\n")
    out.append("## 一、全书总览\n")
    out.append(f"- 章节：{rep['chapters']} 章；有效字数：{rep['total_chars']:,}")
    out.append(f"- 候选名字：{rep['candidates_found']} 个 → 归并后角色：{s['characters']} 个（别名合并 {s['alias_merged']} 项）")
    out.append(f"- 分层：S {s['tiers']['S']} / A {s['tiers']['A']} / B {s['tiers']['B']} / C {s['tiers']['C']}")
    out.append(f"- 年龄明示：{s['age_stated']} 人；年龄未明示：{s['age_unknown']} 人")
    out.append(f"- 可归属引号对白：{s['dialogue_spans']} 段；检出关系边：{s['edges']} 条\n")
    out.append("### Top 角色\n")
    out.append("| # | 角色 | 层级 | 提及 | 出场章 | 首/末章 | 年龄 | 对白段 | 自动行为智商 | 风险 |")
    out.append("|---|---|---|---|---|---|---|---|---|---|")
    for i, c in enumerate(rep["characters"][:20], 1):
        age = c["age"].get("first")
        age_txt = f"{age:g}岁" if age is not None else c["age"].get("status", "未明示")
        out.append(
            f"| {i} | {c['name']} | {c['tier']} | {c['mentions']} | {c['chapters_count']} | "
            f"{c['first_chapter']}–{c['last_chapter']} | {age_txt} | {c['dialogue_spans']} | "
            f"{_char_iq_label(c)} | {len(c.get('risks', []))} |"
        )
    out.append("\n> 自动行为智商只是规则线索，S/A 级以人工卡 `iq_audit` 为准。\n")

    # S/A 深卡
    out.append("## 二、S / A 级角色深卡\n")
    for c in rep["characters"]:
        if c["tier"] not in ("S", "A"):
            continue
        out.append(_render_char_md(c, depth="deep" if c["tier"] == "S" else "mid"))

    out.append("## 三、B 级角色简卡\n")
    out.append("| 角色 | 别名 | 提及/章 | 首末章 | 年龄 | 身份线索 | 对白 | 自动智商 | 风险 |")
    out.append("|---|---|---|---|---|---|---|---|---|")
    for c in rep["characters"]:
        if c["tier"] != "B":
            continue
        age = c["age"].get("first")
        age_txt = f"{age:g}岁" if age is not None else c["age"].get("status", "未明示")
        out.append(
            f"| {c['name']} | {'、'.join(c.get('aliases', [])[:3]) or '—'} | {c['mentions']}/{c['chapters_count']} | "
            f"{c['first_chapter']}–{c['last_chapter']} | {age_txt} | {'、'.join(c.get('role_labels', [])[:2]) or '—'} | "
            f"{c['dialogue_spans']} | {_char_iq_label(c)} | {len(c.get('risks', []))} |"
        )
    out.append("\n## 四、C 级全量名录\n")
    out.append("| 角色 | 提及 | 出场章 | 首末章 | 身份/关系线索 |")
    out.append("|---|---|---|---|---|")
    for c in rep["characters"]:
        if c["tier"] == "C":
            out.append(f"| {c['name']} | {c['mentions']} | {c['chapters_count']} | {c['first_chapter']}–{c['last_chapter']} | {'、'.join(c.get('role_labels', [])[:2]) or '—'} |")

    # 关系
    out.append("\n## 五、核心关系图（Top 边）\n")
    if rep.get("relationships"):
        out.append("| A | B | 类型 | 共现章 | 共句 | 首次末次 | 证据 |")
        out.append("|---|---|---|---|---|---|---|")
        for e in rep["relationships"][:30]:
            ev = (e.get("evidence") or [""])[0]
            out.append(f"| {e['source_name']} | {e['target_name']} | {e['type']} | {e['shared_chapters']} | {e['co_sentences']} | {e['first_chapter']}–{e['last_chapter']} | {_trim(ev, 40)} |")
    else:
        out.append("未检出稳定关系边。")

    # 时间线
    out.append("\n## 六、全书关键时间线（S/A 级）\n")
    for c in rep["characters"]:
        if c["tier"] not in ("S", "A") or not c.get("timeline"):
            continue
        out.append(f"### {c['name']}（{c['tier']}）")
        for ev in c["timeline"][:30]:
            out.append(f"- 第{ev['chapter_no']}章 · {ev['type']} · {ev['change']}：{ev['evidence']}")
        out.append("")
    # 风险
    out.append("## 七、角色风险清单\n")
    any_risk = False
    out.append("| 角色 | 层级 | 风险 | 严重度 | 说明 |")
    out.append("|---|---|---|---|---|")
    for c in rep["characters"]:
        for r in c.get("risks", []):
            any_risk = True
            out.append(f"| {c['name']} | {c['tier']} | {r['type']} | {r['severity']} | {_trim(r['detail'], 70)} |")
    if not any_risk:
        out.append("| — | — | 未检出明显风险 | — | — |")

    out.append("\n## 八、可迁移的角色设计配方（只学结构，不搬人名/桥段）\n")
    recipes = []
    for c in rep["characters"][:12]:
        if c["tier"] != "S":
            continue
        recipes.append({
            "name": c["name"], "labels": c.get("role_labels", [])[:2],
            "first_age": c["age"].get("first"), "mentions": c["mentions"],
            "risk": [r["type"] for r in c.get("risks", [])][:2],
        })
    out.append("| 角色 | 身份/功能线索 | 年龄线索 | 提及量级 | 可学结构 | 注意 |")
    out.append("|---|---|---|---|---|---|")
    for r in recipes:
        out.append(f"| {r['name']} | {'、'.join(r['labels']) or '—'} | {('%.0f岁' % r['first_age']) if r['first_age'] is not None else '未明示'} | {r['mentions']} | 出场节律/关系位置/成长节点见深卡 | {('、'.join(r['risk']) or '—')} |")
    out.append("\n> 迁移规则：只学“角色在第一幕承担什么功能、每几章获得一次能力/关系回报、关系网如何牵动冲突”，不要照搬角色姓名、关系、桥段与专有名词。\n")
    out.append("## 九、方法边界与使用建议\n")
    out.append("- 角色名/别名由对话、动作、介绍句式自动发现；漏名/错名请写入 `cards.json` 或修改 `aliases.json` 后重跑。")
    out.append("- 年龄只在原文出现时记录；`明示`=有具体数字，`推断`=只有约数/相对描述，`未明示`=原文未写，不补脑。")
    out.append("- 技能、时间线只列有证据句的条目；`能力/成长` 事件不等同于完整战力体系，需结合原文。")
    out.append("- 行为智商是 8 维决策质量自动线索分（不是现实 IQ）；只有 S/A 级人工卡 `iq_audit` 才能作为最终结论。")
    out.append("- 全书角色过多时优先读 S/A 深卡与风险清单；B/C 名录用于查“这个人是谁/在哪章出现”。")
    return "\n".join(out) + "\n"


def _render_char_md(c: Dict[str, Any], depth: str = "deep") -> str:
    out: List[str] = []
    age = c["age"]
    age_txt = age.get("status", "未明示")
    if age.get("first") is not None:
        age_txt += f"（首见 {age['first']:g} 岁"
        if age.get("last") is not None and age["last"] != age["first"]:
            age_txt += f" → 末见 {age['last']:g} 岁"
        age_txt += "）"
    aliases = "、".join(c.get("aliases", [])[:6]) or "无"
    out.append(f"### {c['name']}（{c['tier']}）")
    out.append(f"- **别名**：{aliases}")
    out.append(f"- **基础**：{c['profile'].get('identity', '未明示')}｜年龄：{age_txt}｜首出场第 {c['first_chapter']} 章，末出场第 {c['last_chapter']} 章｜提及 {c['mentions']} 次 / {c['chapters_count']} 章｜对白 {c['dialogue_spans']} 段")
    if c["profile"].get("first_sentence"):
        out.append(f"- **首次出场线索**：{c['profile']['first_sentence']}")
    if c["age"].get("mentions"):
        out.append("- **年龄原文**：" + "；".join(f"第{x['chapter_no']}章「{x['text']}」({_trim(x['evidence'], 36)})" for x in c["age"]["mentions"][:4]))
    if c["profile"].get("appearance"):
        out.append("- **外貌/标志**：" + "；".join(c["profile"]["appearance"][:3]))
    # skills
    sk = c.get("skills") or {}
    if sk.get("keywords") or sk.get("events"):
        out.append("- **技能/能力**：")
        if sk.get("keywords"):
            out.append("  - 高频能力词：" + "、".join(f"{x['name']}×{x['count']}" for x in sk["keywords"][:8]))
        for ev in (sk.get("events") or [])[:8 if depth == "deep" else 4]:
            out.append(f"  - 第{ev['chapter_no']}章 {ev['phrase']}｜{ev['evidence']}")
        if sk.get("cost_evidence"):
            out.append("  - 代价/限制线索：" + "；".join(f"第{x['chapter_no']}章「{x['cue']}」" for x in sk["cost_evidence"][:3]))
    if sk.get("manual"):
        out.append("  - 人工技能卡：" + "；".join(f"{x.get('name', '?')}（{x.get('cost', '') or '代价未填'}）" for x in sk["manual"][:8]))
    # iq
    iqf = _char_iq_final(c)
    out.append(f"- **行为智商/决策质量**：{_char_iq_label(c)}（不是现实 IQ；自动层 {iqf.get('confidence', 'none')} 置信度）")
    if iqf.get("top_strengths"):
        out.append(f"  - 强项：{'、'.join(iqf['top_strengths'])}；弱项：{'、'.join(iqf.get('top_weaknesses', [])) or '—'}")
    dims = (iqf.get("dims") or {})
    if not dims and (c.get("iq", {}).get("auto", {}).get("dims")):
        dims = c["iq"]["auto"]["dims"]
    if dims:
        parts = []
        for k, d in dims.items():
            if d.get("score") is not None:
                parts.append(f"{d.get('label', k)} {d['score']:g}（+{d.get('pos', 0)}/-{d.get('neg', 0)}）")
        if parts:
            out.append("  - 维度：" + "；".join(parts))
    # timeline
    if c.get("timeline") or c.get("timeline_manual"):
        out.append("- **关键时间线**：")
        for ev in (c.get("timeline_manual") or [])[:8]:
            out.append(f"  - 第{ev.get('chapter_no', '?')}章 · {ev.get('event', '')} → {ev.get('change', '')}｜{ev.get('evidence', '')}")
        for ev in (c.get("timeline") or [])[:10 if depth == "deep" else 5]:
            out.append(f"  - 第{ev['chapter_no']}章 · {ev['type']} · {ev['change']}｜{ev['evidence']}")
    # relations
    if c.get("relationships") or c.get("relationships_manual"):
        out.append("- **关系**：" + "；".join(f"{x.get('other', '?')}（{x.get('type', '?')}，共现{x.get('shared_chapters', 0)}章）" for x in c["relationships"][:6]))
        for x in (c.get("relationships_manual") or [])[:6]:
            out.append(f"  - 人工：{x.get('other', '?')}｜{x.get('type', '?')}｜{x.get('surface', '')}｜{x.get('truth', '')}")
    # voice
    v = c.get("voice") or {}
    if v.get("samples"):
        out.append(f"- **声线**：对白 {v.get('spans', 0)} 段，均长 {v.get('avg_len', 0)} 字，问句 {_pct(v.get('question_ratio', 0))}，感叹 {_pct(v.get('exclamation_ratio', 0))}")
        out.append("  - 例句：" + " / ".join(f"「{x}」" for x in v["samples"][:3]))
        if v.get("address_terms"):
            out.append("  - 称呼词：" + "、".join(v["address_terms"][:6]))
    if c.get("voice_manual"):
        out.append("  - 人工声线：" + json.dumps(c["voice_manual"], ensure_ascii=False))
    # knowledge
    if c.get("knowledge_ledger"):
        out.append("- **信息账本/知悉线索**：")
        for x in c["knowledge_ledger"][:5]:
            out.append(f"  - 第{x.get('chapter_no', '?')}章：{x.get('knows', '') or x.get('evidence', '')}")
    # risks
    if c.get("risks"):
        out.append("- **风险**：" + "；".join(f"[{r['severity']}] {r['type']}：{r['detail']}" for r in c["risks"]))
    # manual
    if c.get("manual_provided"):
        out.append("- **人工卡**：已合并（`manual_provided=true`）")
    else:
        out.append("- **人工卡**：未提供（自动层线索，待复核）")
    if c.get("arc", {}).get("type"):
        out.append(f"- **角色弧**：{c['arc'].get('type')}｜want：{c['arc'].get('want') or '—'}｜need：{c['arc'].get('need') or '—'}｜终态：{c['arc'].get('ending_state') or '—'}")
    cp = c.get("costume_profile")
    if isinstance(cp, dict) and cp:
        pal = cp.get("palette") or {}
        out.append(f"- **服化道阶段（可选）**：设定模式 {cp.get('setting_mode') or '—'}｜三色 {pal.get('primary') or '—'}/{pal.get('secondary') or '—'}/{pal.get('accent') or '—'}｜信物 {cp.get('signature_item') or '—'}")
        for st in (cp.get("stages") or [])[:8]:
            if not isinstance(st, dict):
                continue
            o = st.get("outfit") or {}
            out.append(f"  - {st.get('label') or st.get('stage_id') or '未命名阶段'}（{st.get('age_text') or '—'}｜{st.get('occasion') or '—'}）：{o.get('outer') or '—'}；{o.get('hair') or '—'}；{st.get('narrative_function') or ''}")
    out.append("")
    return "\n".join(out)


def render_brief_md(rep: Dict[str, Any]) -> str:
    s = rep["summary"]
    out: List[str] = []
    out.append("# 全书角色图谱・一页版\n")
    out.append(f"> {rep['generator']} · {rep['generated_at']}\n")
    out.append(f"- 全书 {rep['chapters']} 章 / {rep['total_chars']:,} 字；归并角色 **{s['characters']}** 个（候选 {s['candidates_found']}，别名合并 {s['alias_merged']}）")
    out.append(f"- 分层：S {s['tiers']['S']} / A {s['tiers']['A']} / B {s['tiers']['B']} / C {s['tiers']['C']}；年龄明示 {s['age_stated']} 人，未明示 {s['age_unknown']} 人")
    out.append(f"- 可归属引号对白 {s['dialogue_spans']} 段；关系边 {s['edges']} 条；人工卡 {s.get('manual_valid', 0)} 张\n")
    out.append("## 核心角色速览\n")
    out.append("| 角色 | 层级 | 提及/章 | 年龄 | 身份线索 | 自动行为智商 | 主要风险 |")
    out.append("|---|---|---|---|---|---|---|")
    for c in rep["characters"][:15]:
        age = c["age"].get("first")
        age_txt = f"{age:g}岁" if age is not None else c["age"].get("status", "未明示")
        risks = "、".join(dict.fromkeys(r["type"] for r in c.get("risks", [])))[:20] or "—"
        out.append(f"| {c['name']} | {c['tier']} | {c['mentions']}/{c['chapters_count']} | {age_txt} | {'、'.join(c.get('role_labels', [])[:2]) or '—'} | {_char_iq_label(c)} | {risks} |")
    out.append("\n## 最该先看的风险\n")
    risk_rows = []
    for c in rep["characters"]:
        for r in c.get("risks", []):
            if r["severity"] == "high":
                risk_rows.append((c, r))
    for c, r in risk_rows[:10]:
        out.append(f"- **{c['name']}**（{c['tier']}）｜{r['type']}：{r['detail']}")
    if not risk_rows:
        out.append("- 未检出高风险项（不代表无问题，仍需读原文与人工卡复核）。")
    out.append("\n## 怎么用\n")
    out.append("1. 先用 S/A 深卡认人：身份、年龄、技能、时间线、IQ、风险。")
    out.append("2. 再用关系图和出场统计看“谁推动冲突、谁是工具人、谁掉线太久”。")
    out.append("3. 写新书时只迁移结构（功能位/成长节点/关系张力），不搬人名、关系、桥段和专名。")
    out.append("4. S/A 级请补 `cards.json` 的 `iq_audit` 与 `personality`，自动 IQ 只是线索。")
    return "\n".join(out) + "\n"


def render_timeline_md(rep: Dict[str, Any]) -> str:
    out: List[str] = ["# 全书角色时间线\n"]
    out.append(f"> {rep['generator']} · {rep['generated_at']}\n")
    for c in rep["characters"]:
        if c["tier"] not in ("S", "A") or not c.get("timeline"):
            continue
        out.append(f"## {c['name']}（{c['tier']}，第{c['first_chapter']}–{c['last_chapter']}章）\n")
        out.append("| 章 | 类型 | 变化 | 原文线索 |")
        out.append("|---|---|---|---|")
        for ev in c["timeline"][:60]:
            out.append(f"| {ev['chapter_no']} | {ev['type']} | {ev['change']} | {ev['evidence']} |")
        out.append("")
    out.append("## 全书关键事件（S/A 级聚合）\n")
    all_ev = []
    for c in rep["characters"]:
        if c["tier"] in ("S", "A"):
            for ev in c.get("timeline", []):
                all_ev.append((ev["chapter_no"], c["name"], ev["type"], ev["change"], ev["evidence"]))
    all_ev.sort(key=lambda x: (x[0], -len(x[1])))
    out.append("| 章 | 角色 | 类型 | 变化 | 线索 |")
    out.append("|---|---|---|---|---|")
    for ch, name, typ, chg, evtxt in all_ev[:300]:
        out.append(f"| {ch} | {name} | {typ} | {chg} | {evtxt} |")
    return "\n".join(out) + "\n"


def render_html(rep: Dict[str, Any]) -> str:
    s = rep["summary"]
    chars = rep["characters"]
    # data for JS (trim large fields to keep HTML reasonable)
    js_chars = []
    for c in chars:
        js_chars.append({
            "id": c["id"], "name": c["name"], "aliases": c.get("aliases", []), "tier": c["tier"],
            "mentions": c["mentions"], "chapters": c["chapters_count"],
            "first": c["first_chapter"], "last": c["last_chapter"],
            "age": c["age"].get("first"), "age_status": c["age"].get("status", "未明示"),
            "labels": c.get("role_labels", [])[:3], "dialogue": c["dialogue_spans"],
            "iq": _char_iq_final(c).get("score"), "iq_grade": _char_iq_final(c).get("grade", "—"),
            "risks": [r["type"] for r in c.get("risks", [])],
            "first_sentence": c["profile"].get("first_sentence", ""),
        })
    top15 = chars[:15]
    max_m = max([c["mentions"] for c in top15] or [1])

    # top bars
    bars_html = []
    for c in top15:
        w = max(2, int(c["mentions"] / max_m * 100))
        bars_html.append(
            f'<div class="bar-row" data-tier="{_esc(c["tier"])}"><span class="bar-name">{_esc(c["name"])}</span>'
            f'<span class="bar-track"><span class="bar-fill t{_esc(c["tier"])}" style="width:{w}%"></span></span>'
            f'<span class="bar-val">{c["mentions"]} 次 · {c["tier"]}</span></div>'
        )

    # character cards
    cards_html: List[str] = []
    for c in chars:
        if c["tier"] == "C":
            continue
        cards_html.append(_render_card_html(c))
    # C list
    c_rows = []
    for c in chars:
        if c["tier"] == "C":
            c_rows.append(
                f'<tr data-tier="C" data-name="{_esc(c["name"] + " " + " ".join(c.get("aliases", [])))}">'
                f'<td><b>{_esc(c["name"])}</b>{"<br><small>" + _esc("、".join(c.get("aliases", [])[:3])) + "</small>" if c.get("aliases") else ""}</td>'
                f'<td>{c["mentions"]}</td><td>{c["chapters_count"]}</td><td>{c["first_chapter"]}–{c["last_chapter"]}</td>'
                f'<td>{_esc("、".join(c.get("role_labels", [])[:2]) or "—")}</td></tr>'
            )

    # relations table and canvas data
    rel_rows = []
    for e in rep.get("relationships", [])[:40]:
        rel_rows.append(
            f'<tr><td>{_esc(e["source_name"])}</td><td>{_esc(e["target_name"])}</td><td><span class="tag">{_esc(e["type"])}</span></td>'
            f'<td>{e["shared_chapters"]}</td><td>{e["co_sentences"]}</td><td>{_trim(e.get("evidence", [""])[0] if e.get("evidence") else "", 34)}</td></tr>'
        )
    # network nodes = top 24 characters; edges among them
    node_chars = chars[:24]
    node_ids = {c["id"] for c in node_chars}
    node_index = {c["id"]: i for i, c in enumerate(node_chars)}
    net_nodes = [{"id": c["id"], "name": c["name"], "tier": c["tier"], "mentions": c["mentions"]} for c in node_chars]
    net_edges = []
    for e in rep.get("relationships", []):
        if e["source"] in node_ids and e["target"] in node_ids:
            net_edges.append({"s": node_index[e["source"]], "t": node_index[e["target"]], "type": e["type"], "w": e["weight"]})
    # timeline swimlane events for S/A
    lanes = []
    for c in chars:
        if c["tier"] not in ("S", "A") or not c.get("timeline"):
            continue
        evs = []
        for ev in c["timeline"][:24]:
            left = max(0.0, min(100.0, (ev["chapter_no"] - 1) / max(1, rep["chapters"] - 1) * 100))
            evs.append({"ch": ev["chapter_no"], "type": ev["type"], "change": ev["change"], "left": round(left, 2)})
        if evs:
            lanes.append({"name": c["name"], "tier": c["tier"], "events": evs})
    # risk table
    risk_rows = []
    for c in chars:
        for r in c.get("risks", []):
            risk_rows.append(
                f'<tr><td>{_esc(c["name"])}</td><td>{_esc(c["tier"])}</td><td>{_esc(r["type"])}</td>'
                f'<td><span class="sev {_esc(r["severity"])}">{_esc(r["severity"])}</span></td><td>{_esc(_trim(r["detail"], 80))}</td></tr>'
            )
    risk_table = "\n".join(risk_rows) or '<tr><td colspan="5">未检出明显风险</td></tr>'

    # tier counts
    tcounts = s["tiers"]
    tier_buttons = "".join(
        f'<button class="filter-btn" data-tier="{t}">{t} <span>{tcounts[t]}</span></button>' for t in ("S", "A", "B", "C")
    )

    data_json = json.dumps({"chars": js_chars, "nodes": net_nodes, "edges": net_edges, "lanes": lanes, "total": rep["chapters"]},
                           ensure_ascii=False).replace("</", "<\\/")

    html_doc = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>全书角色图谱 · v{VERSION}</title>
<style>
:root{{--bg:#f7f4ee;--card:#fffdf9;--ink:#1f2328;--muted:#6b7280;--line:#e6dfd3;--gold:#b8860b;--red:#d95d39;--green:#3d9970;--blue:#3a7ca5;--purple:#7c5cbf;--shadow:0 8px 24px rgba(64,44,10,.08);}}
*{{box-sizing:border-box;}}
body{{margin:0;background:linear-gradient(180deg,#f7f4ee 0%,#efe9dd 100%);color:var(--ink);font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif;line-height:1.65;}}
.wrap{{max-width:1180px;margin:0 auto;padding:28px 18px 80px;}}
header.hero{{background:linear-gradient(135deg,#2f2a24 0%,#59452b 55%,#7a5a2e 100%);color:#fff8e7;border-radius:22px;padding:30px 30px 24px;box-shadow:var(--shadow);position:relative;overflow:hidden;}}
header.hero:after{{content:"🎭";position:absolute;right:26px;top:12px;font-size:96px;opacity:.13;}}
h1{{margin:0 0 6px;font-size:30px;letter-spacing:1px;}}
.sub{{color:#ead9b7;font-size:14px;margin:0;}}
.badges{{display:flex;flex-wrap:wrap;gap:8px;margin-top:16px;}}
.badge{{background:rgba(255,255,255,.14);border:1px solid rgba(255,255,255,.22);padding:5px 11px;border-radius:999px;font-size:12.5px;}}
.stats-grid{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:18px 0 10px;}}
.stat{{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:14px 16px;box-shadow:var(--shadow);}}
.stat b{{display:block;font-size:24px;}}
.stat span{{color:var(--muted);font-size:12.5px;}}
section{{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:20px 22px;margin:16px 0;box-shadow:var(--shadow);}}
h2{{font-size:20px;margin:0 0 14px;display:flex;align-items:center;gap:8px;}}
h3{{font-size:16px;margin:18px 0 8px;}}
.muted{{color:var(--muted);font-size:13px;}}
.two{{display:grid;grid-template-columns:1.15fr .85fr;gap:18px;}}
.bar-row{{display:grid;grid-template-columns:86px 1fr 124px;align-items:center;gap:8px;margin:6px 0;font-size:13px;}}
.bar-track{{height:12px;background:#efe7d8;border-radius:999px;overflow:hidden;display:block;}}
.bar-fill{{display:block;height:100%;border-radius:999px;background:var(--gold);}}
.bar-fill.tS{{background:linear-gradient(90deg,#c0392b,#e67e22);}} .bar-fill.tA{{background:linear-gradient(90deg,#b8860b,#e6b74a);}} .bar-fill.tB{{background:#81a88d;}} .bar-fill.tC{{background:#a8b0ba;}}
.bar-val{{color:var(--muted);font-size:12px;text-align:right;}}
.toolbar{{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:6px 0 14px;}}
.filter-btn{{border:1px solid var(--line);background:#fffaf0;border-radius:999px;padding:6px 13px;cursor:pointer;font-size:13px;}}
.filter-btn.active{{background:#2f2a24;color:#fff8e7;border-color:#2f2a24;}}
.filter-btn span{{opacity:.7;font-size:11px;}}
#search{{flex:1;min-width:180px;padding:8px 12px;border:1px solid var(--line);border-radius:10px;font-size:14px;background:#fffdf8;}}
.char-card{{border:1px solid var(--line);border-radius:16px;padding:16px 18px;margin:12px 0;background:#fffefb;}}
.char-head{{display:flex;flex-wrap:wrap;align-items:baseline;gap:9px;}}
.char-head h3{{margin:0;font-size:19px;}}
.tier{{display:inline-flex;align-items:center;justify-content:center;min-width:28px;padding:2px 8px;border-radius:8px;color:#fff;font-weight:700;font-size:12px;}}
.tier.S{{background:#c0392b;}} .tier.A{{background:#b8860b;}} .tier.B{{background:#5b8a72;}} .tier.C{{background:#8b95a1;}}
.alias{{color:var(--muted);font-size:12.5px;}}
.kv{{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin:10px 0;}}
.kv div{{background:#f8f3e8;border-radius:10px;padding:7px 10px;font-size:12.5px;}}
.kv b{{display:block;font-size:12.8px;}}
.chips{{display:flex;flex-wrap:wrap;gap:6px;margin:5px 0;}}
.tag{{display:inline-block;background:#f0e8d8;color:#5b4520;border-radius:999px;padding:2px 9px;font-size:12px;}}
.tag.red{{background:#fbe3db;color:#9b2c16;}} .tag.green{{background:#e2f0e8;color:#236345;}} .tag.blue{{background:#e2ecf6;color:#1f5278;}} .tag.purple{{background:#ece4f8;color:#563c8a;}}
ul.tight{{margin:4px 0 4px 18px;padding:0;}} ul.tight li{{margin:3px 0;font-size:13px;}}
.dim-grid{{display:grid;grid-template-columns:repeat(4,1fr);gap:6px;margin:6px 0;}}
.dim{{background:#f8f3e8;border-radius:8px;padding:5px 8px;font-size:12px;}}
.dim .s{{font-weight:700;color:#8a5a00;}}
.risk-item{{background:#fff6ef;border-left:3px solid #d97706;border-radius:6px;padding:5px 9px;margin:5px 0;font-size:12.5px;}}
.risk-item.high{{border-left-color:#c0392b;background:#fdeeea;}}
.risk-item.low{{border-left-color:#7c8a99;background:#f4f6f8;}}
.timeline-list{{max-height:240px;overflow:auto;border:1px solid var(--line);border-radius:10px;padding:8px 10px;background:#fffdf8;}}
.timeline-list p{{margin:4px 0;font-size:12.5px;}}
table{{width:100%;border-collapse:collapse;font-size:13px;}}
th,td{{border-bottom:1px solid var(--line);padding:7px 8px;text-align:left;vertical-align:top;}}
th{{background:#f4ecdd;position:sticky;top:0;}}
.scroll{{max-height:430px;overflow:auto;border:1px solid var(--line);border-radius:12px;}}
.lane{{display:grid;grid-template-columns:98px 1fr;gap:8px;align-items:center;margin:7px 0;}}
.lane-name{{font-size:12.5px;font-weight:700;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}}
.lane-track{{position:relative;height:26px;background:#f2ebdd;border-radius:8px;}}
.lane-dot{{position:absolute;top:5px;width:14px;height:14px;border-radius:50%;background:#c0392b;border:2px solid #fff;transform:translateX(-7px);cursor:help;}}
.lane-dot.A{{background:#b8860b;}} .lane-dot.B{{background:#5b8a72;}}
.lane-tick{{position:absolute;top:0;bottom:0;width:1px;background:#d9cfbf;}}
#net{{width:100%;height:390px;background:#fbf7ee;border:1px solid var(--line);border-radius:14px;}}
.net-wrap{{display:grid;grid-template-columns:1fr 1fr;gap:16px;}}
.sev{{display:inline-block;padding:1px 7px;border-radius:6px;font-size:12px;background:#eee;}}
.sev.high{{background:#f8d7cf;color:#a02816;}} .sev.mid{{background:#fbeaca;color:#8a5a00;}} .sev.low{{background:#e3e8ee;color:#46576b;}}
footer{{color:var(--muted);font-size:12px;margin-top:24px;text-align:center;}}
.hidden{{display:none !important;}}
.legend{{display:flex;flex-wrap:wrap;gap:12px;font-size:12px;color:var(--muted);margin:6px 0;}}
.legend i{{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:4px;}}
@media(max-width:820px){{.stats-grid,.kv,.dim-grid{{grid-template-columns:repeat(2,1fr);}}.two,.net-wrap{{grid-template-columns:1fr;}}.bar-row{{grid-template-columns:74px 1fr 96px;}}}}
</style>
</head>
<body>
<div class="wrap">
<header class="hero">
  <h1>🎭 全书角色图谱</h1>
  <p class="sub"><a href="../index.html" style="color:#ffe9b8">🏠 项目总览</a> · <a href="../world/world-map.html" style="color:#ffe9b8">🗺️ 世界地图</a> · <a href="../systems/system-map.html" style="color:#ffe9b8">⚔️ 装备/货币系统</a> · <a href="../martial/martial-map.html" style="color:#ffe9b8">🥋 武学体系</a> · <a href="performance-map.html" style="color:#ffe9b8">🎭 场景表现矩阵</a></p>
  <p class="sub">{rep['generator']} · 生成时间 {rep['generated_at']}</p>
  <div class="badges">
    <span class="badge">📖 {rep['chapters']} 章</span>
    <span class="badge">✍️ {rep['total_chars']:,} 字</span>
    <span class="badge">👥 {s['characters']} 个角色</span>
    <span class="badge">🔗 {s['edges']} 条关系边</span>
    <span class="badge">🗣 {s['dialogue_spans']} 段对白</span>
    <span class="badge">🧠 自动 IQ 仅作线索</span>
  </div>
</header>

<div class="stats-grid">
  <div class="stat"><b>{s['tiers']['S']}</b><span>S 级 · 核心深卡</span></div>
  <div class="stat"><b>{s['tiers']['A']}</b><span>A 级 · 重要角色</span></div>
  <div class="stat"><b>{s['tiers']['B']}</b><span>B 级 · 阶段角色</span></div>
  <div class="stat"><b>{s['tiers']['C']}</b><span>C 级 · 全量名录</span></div>
</div>

<section>
  <h2>📊 角色热度 Top 15</h2>
  <div>{''.join(bars_html)}</div>
  <p class="muted">热度 = 全书提及次数（含别名归并后的名字）；S/A/B/C 为相对分层，不代表角色价值高低。</p>
</section>

<section>
  <h2>🃏 角色档案（S/A/B）</h2>
  <div class="toolbar">
    <button class="filter-btn active" data-tier="all">全部</button>
    {tier_buttons}
    <input id="search" type="search" placeholder="🔍 搜索角色名/别名/风险…">
  </div>
  <div id="cards">
  {''.join(cards_html)}
  </div>
  <p class="muted">说明：B 级为简卡；C 级只进名录。自动层所有结论均带原文线索，S/A 级请用人工卡复核。</p>
</section>

<section>
  <h2>📇 C 级全量名录（{s['tiers']['C']} 人）</h2>
  <div class="scroll">
  <table id="c-table"><thead><tr><th>角色 / 别名</th><th>提及</th><th>出场章</th><th>首末章</th><th>身份/关系线索</th></tr></thead>
  <tbody>{''.join(c_rows) or '<tr><td colspan="5">无 C 级角色</td></tr>'}</tbody></table>
  </div>
</section>

<section>
  <h2>🕸 核心关系网</h2>
  <div class="net-wrap">
    <div><canvas id="net" width="640" height="390"></canvas>
      <div class="legend"><span><i style="background:#c0392b"></i>S 级</span><span><i style="background:#b8860b"></i>A 级</span><span><i style="background:#5b8a72"></i>B 级</span><span>线条粗细=共现强度</span></div>
      <p class="muted">节点为提及 Top 24；鼠标悬停可看关系类型。下方表格给出证据。</p>
    </div>
    <div class="scroll"><table><thead><tr><th>A</th><th>B</th><th>关系</th><th>共现章</th><th>共句</th><th>线索</th></tr></thead><tbody>{''.join(rel_rows) or '<tr><td colspan="6">未检出关系边</td></tr>'}</tbody></table></div>
  </div>
</section>

<section>
  <h2>🗓 全书角色泳道（S/A 关键变化）</h2>
  <div class="legend"><span><i style="background:#c0392b"></i>S 级</span><span><i style="background:#b8860b"></i>A 级</span><span>横轴=章节（1 → {rep['chapters']}）</span></div>
  <div id="lanes"></div>
</section>

<section>
  <h2>⚠️ 角色风险清单</h2>
  <div class="scroll"><table><thead><tr><th>角色</th><th>层级</th><th>风险</th><th>严重度</th><th>说明</th></tr></thead><tbody>{risk_table}</tbody></table></div>
</section>

<footer>{_esc(rep['disclaimer'])}<br>生成器：{_esc(rep['generator'])} · 零第三方依赖 · HTML5 + CSS3 + Emoji + JS</footer>
</div>
<script>
const DATA = {data_json};
(function(){{
  const cards = Array.from(document.querySelectorAll('.char-card'));
  const cRows = Array.from(document.querySelectorAll('#c-table tbody tr'));
  let activeTier = 'all', q = '';
  function applyFilter(){{
    const kw = q.trim().toLowerCase();
    cards.forEach(el=>{{
      const t = el.dataset.tier;
      const hay = (el.dataset.name || '').toLowerCase();
      const okT = activeTier === 'all' || t === activeTier;
      const okQ = !kw || hay.includes(kw);
      el.classList.toggle('hidden', !(okT && okQ));
    }});
    cRows.forEach(el=>{{
      const okT = activeTier === 'all' || activeTier === 'C';
      const hay = (el.dataset.name || '').toLowerCase();
      el.classList.toggle('hidden', !(okT && (!kw || hay.includes(kw))));
    }});
  }}
  document.querySelectorAll('.filter-btn').forEach(btn=>{{
    btn.addEventListener('click',()=>{{
      document.querySelectorAll('.filter-btn').forEach(b=>b.classList.remove('active'));
      btn.classList.add('active');
      activeTier = btn.dataset.tier || 'all';
      applyFilter();
    }});
  }});
  const search = document.getElementById('search');
  if(search) search.addEventListener('input', ()=>{{ q = search.value; applyFilter(); }});

  // 泳道
  const lanesEl = document.getElementById('lanes');
  if(lanesEl && DATA.lanes){{
    DATA.lanes.forEach(l=>{{
      const row = document.createElement('div'); row.className='lane';
      const nm = document.createElement('div'); nm.className='lane-name'; nm.textContent=l.name+' · '+l.tier;
      const tr = document.createElement('div'); tr.className='lane-track';
      l.events.forEach(ev=>{{
        const d = document.createElement('div');
        d.className='lane-dot '+(l.tier==='A'?'A':'');
        d.style.left = ev.left+'%';
        d.title = '第'+ev.ch+'章 · '+ev.type+' · '+ev.change;
        tr.appendChild(d);
      }});
      row.appendChild(nm); row.appendChild(tr); lanesEl.appendChild(row);
    }});
  }}
  // 关系网 canvas
  const cv = document.getElementById('net');
  if(cv && cv.getContext){{
    const ctx = cv.getContext('2d');
    const W = cv.width, H = cv.height, cx = W/2, cy = H/2, R = Math.min(W,H)*0.36;
    const nodes = DATA.nodes || [];
    const edges = DATA.edges || [];
    const pos = nodes.map((n,i)=>{{
      const a = (i/nodes.length)*Math.PI*2 - Math.PI/2;
      return {{x: cx + R*Math.cos(a), y: cy + R*Math.sin(a)}};
    }});
    ctx.clearRect(0,0,W,H);
    // edges
    edges.forEach(e=>{{
      const a=pos[e.s], b=pos[e.t]; if(!a||!b) return;
      ctx.beginPath(); ctx.moveTo(a.x,a.y); ctx.lineTo(b.x,b.y);
      const alpha = Math.min(0.8, 0.15 + (e.w||1)*0.03);
      ctx.strokeStyle = 'rgba(120,95,60,'+alpha+')';
      ctx.lineWidth = Math.min(5, 0.7 + (e.w||1)*0.12);
      ctx.stroke();
    }});
    // nodes
    nodes.forEach((n,i)=>{{
      const p=pos[i]; const r = n.tier==='S'?15:n.tier==='A'?11:8;
      ctx.beginPath(); ctx.arc(p.x,p.y,r,0,Math.PI*2);
      ctx.fillStyle = n.tier==='S'?'#c0392b':n.tier==='A'?'#b8860b':'#5b8a72';
      ctx.fill(); ctx.lineWidth=2; ctx.strokeStyle='#fff'; ctx.stroke();
      ctx.fillStyle='#2b2b2b'; ctx.font='12px Microsoft YaHei'; ctx.textAlign='center';
      ctx.fillText(n.name.length>4?n.name.slice(0,4)+'…':n.name, p.x, p.y + r + 13);
    }});
  }}
}})();
</script>
</body>
</html>"""
    return html_doc


def _render_card_html(c: Dict[str, Any]) -> str:
    cid = c["id"]
    tier = c["tier"]
    aliases = "、".join(c.get("aliases", [])[:5])
    age = c["age"]
    age_txt = f"{age['first']:g}岁" if age.get("first") is not None else age.get("status", "未明示")
    if age.get("last") is not None and age.get("first") is not None and age["last"] != age["first"]:
        age_txt += f" → {age['last']:g}岁"
    risk_html = ""
    if c.get("risks"):
        risk_html = "".join(
            f'<div class="risk-item {_esc(r["severity"])}"><b>{_esc(r["type"])}</b>：{_esc(r["detail"])}</div>'
            for r in c["risks"]
        )
    else:
        risk_html = '<p class="muted">未检出明显风险（仍需复核）。</p>'
    iqf = _char_iq_final(c)
    dims = iqf.get("dims") or {}
    if not dims:
        dims = (c.get("iq", {}).get("auto", {}).get("dims") or {})
    dim_html = "".join(
        f'<div class="dim">{_esc(d.get("label", k))} <span class="s">{_num(d.get("score"), 1)}</span> <span class="muted">+{d.get("pos", 0)}/-{d.get("neg", 0)}</span></div>'
        for k, d in dims.items() if d.get("score") is not None
    )
    skill_items = []
    sk = c.get("skills") or {}
    for ev in (sk.get("events") or [])[:(6 if tier == "S" else 3)]:
        skill_items.append(f'<li>第{ev["chapter_no"]}章 <b>{_esc(ev["phrase"])}</b> <span class="muted">{_esc(ev["evidence"])}</span></li>')
    for ev in (sk.get("manual") or [])[:6]:
        if isinstance(ev, dict):
            skill_items.append(f'<li>人工：<b>{_esc(ev.get("name", "?"))}</b> 代价 {_esc(ev.get("cost", "") or "未填")} · 限制 {_esc(ev.get("limitation", "") or "未填")}</li>')
    skill_html = "<ul class='tight'>" + "".join(skill_items) + "</ul>" if skill_items else '<p class="muted">未检出明确技能事件。</p>'
    kw_html = "".join(f'<span class="tag blue">{_esc(x["name"])}×{x["count"]}</span>' for x in (sk.get("keywords") or [])[:8])
    tl_items = []
    for ev in (c.get("timeline_manual") or [])[:6]:
        tl_items.append(f'<p>第{_esc(ev.get("chapter_no", "?"))}章 · {_esc(ev.get("event", ""))} → {_esc(ev.get("change", ""))}</p>')
    for ev in (c.get("timeline") or [])[:(8 if tier == "S" else 4)]:
        tl_items.append(f'<p>第{ev["chapter_no"]}章 · <b>{_esc(ev["type"])}</b> · {_esc(ev["change"])} <span class="muted">{_esc(ev["evidence"])}</span></p>')
    tl_html = '<div class="timeline-list">' + ("".join(tl_items) or '<p class="muted">未检出关键变化事件。</p>') + '</div>'
    rel_chips = "".join(
        f'<span class="tag {"purple" if x.get("type") in ("情感/暧昧",) else "red" if x.get("type") == "敌对" else "green" if x.get("type") in ("盟友/合作",) else ""}">{_esc(x.get("other"))} · {_esc(x.get("type"))}</span>'
        for x in (c.get("relationships") or [])[:8]
    )
    if c.get("relationships_manual"):
        rel_chips += "".join(
            f'<span class="tag purple">人工：{_esc(x.get("other"))} · {_esc(x.get("type"))}</span>'
            for x in c["relationships_manual"][:5] if isinstance(x, dict)
        )
    rel_html = f'<div class="chips">{rel_chips}</div>' if rel_chips else '<p class="muted">未检出稳定关系边。</p>'
    voice = c.get("voice") or {}
    voice_html = ""
    if voice.get("samples"):
        voice_html = (
            f'<p class="muted">对白 {voice.get("spans", 0)} 段 · 均长 {voice.get("avg_len", 0)} 字 · '
            f'问句 {_pct(voice.get("question_ratio", 0))} · 感叹 {_pct(voice.get("exclamation_ratio", 0))}</p>'
            + "".join(f'<p>「{_esc(x)}」</p>' for x in voice["samples"][:3])
        )
    else:
        voice_html = '<p class="muted">未归属到引号对白。</p>'
    age_mentions = ""
    if age.get("mentions"):
        age_mentions = "；".join(f"第{x['chapter_no']}章「{x['text']}」" for x in age["mentions"][:3])
    first_sent = c["profile"].get("first_sentence") or ""
    risk_types = [r["type"] for r in c.get("risks", [])]
    search_text = c["name"] + " " + " ".join(c.get("aliases", [])) + " " + " ".join(risk_types) + " " + " ".join(c.get("role_labels", []))
    costume_html = ""
    cp = c.get("costume_profile")
    if isinstance(cp, dict) and cp:
        pal = cp.get("palette") or {}
        stages = []
        for st in (cp.get("stages") or [])[:8]:
            if not isinstance(st, dict):
                continue
            o = st.get("outfit") or {}
            stages.append(
                f"<li><b>{_esc(st.get('label') or st.get('stage_id') or '未命名阶段')}</b>"
                f"（{_esc(st.get('age_text') or '—')}｜{_esc(st.get('occasion') or '—')}）："
                f"{_esc(o.get('outer') or '—')}；{_esc(o.get('hair') or '—')}；{_esc(st.get('narrative_function') or '')}</li>"
            )
        costume_html = (
            f"<h3>👘 服化道阶段 <span class='tag'>可选字段</span></h3>"
            f"<p class='muted'>模式 {_esc(cp.get('setting_mode') or '—')} ｜ 三色 {_esc(pal.get('primary') or '—')}/{_esc(pal.get('secondary') or '—')}/{_esc(pal.get('accent') or '—')} ｜ 信物 {_esc(cp.get('signature_item') or '—')}</p>"
            + ("<ul class='tight'>" + "".join(stages) + "</ul>" if stages else "<p class='muted'>未录入阶段。</p>")
        )
    return f"""
  <article class="char-card" data-tier="{_esc(tier)}" data-name="{_esc(search_text)}" id="{_esc(cid)}">
    <div class="char-head">
      <span class="tier {_esc(tier)}">{_esc(tier)}</span>
      <h3>👤 {_esc(c['name'])}</h3>
      <span class="alias">{_esc(aliases) or '无别名'}</span>
      <span class="tag">提及 {c['mentions']} · {c['chapters_count']} 章</span>
      <span class="tag">第 {c['first_chapter']}–{c['last_chapter']} 章</span>
      <span class="tag blue">对白 {c['dialogue_spans']} 段</span>
      <span class="tag green">年龄 {_esc(age_txt)}</span>
    </div>
    <div class="kv">
      <div><b>身份线索</b>{_esc('、'.join(c.get('role_labels', [])[:4]) or '未明示')}</div>
      <div><b>性别</b>{_esc((c.get('manual') or {}).get('gender', '未明示'))}</div>
      <div><b>功能定位</b>{_esc((c.get('manual') or {}).get('narrative_function') or '自动未定')}</div>
      <div><b>提及密度</b>{_num(c.get('mention_per_10k', 0))} / 万字</div>
    </div>
    {f'<p class="muted">🪪 首出场：{_esc(first_sent)}</p>' if first_sent else ''}
    {f'<p class="muted">🎂 年龄原文：{_esc(age_mentions)}</p>' if age_mentions else ''}
    <div class="two">
      <div>
        <h3>⚔️ 技能 / 能力</h3>
        <div class="chips">{kw_html}</div>
        {skill_html}
        <h3>🕸 关系</h3>
        {rel_html}
        <h3>🗣 声线</h3>
        {voice_html}
      </div>
      <div>
        <h3>🧠 行为智商 / 决策质量 <span class="tag">自动线索 · 非现实 IQ</span></h3>
        <p><b>{_esc(_char_iq_label(c))}</b> <span class="muted">置信度 {(iqf.get('confidence') or 'none')}；{_esc(iqf.get('note', ''))}</span></p>
        <div class="dim-grid">{dim_html or '<span class="muted">证据不足，未评分</span>'}</div>
        <h3>🗓 关键时间线</h3>
        {tl_html}
      </div>
    </div>
    {costume_html}
    <h3>⚠️ 风险</h3>
    {risk_html}
    {('<p class="muted">🧾 人工卡：' + _esc('已合并') + '</p>') if c.get('manual_provided') else '<p class="muted">🧾 人工卡：未提供（可写 cards.json 复核）</p>'}
  </article>"""


# ---------------------------------------------------------------------------
# 输出与 CLI
# ---------------------------------------------------------------------------
def write_outputs(rep: Dict[str, Any], out_dir: Path) -> Dict[str, str]:
    base = out_dir / "characters"
    base.mkdir(parents=True, exist_ok=True)
    (base / "cards").mkdir(exist_ok=True)
    _write_json(base / "characters.json", rep)
    (base / "characters-map.md").write_text(render_md(rep), encoding="utf-8")
    (base / "characters-brief.md").write_text(render_brief_md(rep), encoding="utf-8")
    (base / "characters-map.html").write_text(render_html(rep), encoding="utf-8")
    (base / "timeline.md").write_text(render_timeline_md(rep), encoding="utf-8")
    timeline_json = {
        "generator": rep["generator"], "generated_at": rep["generated_at"],
        "characters": {
            c["name"]: {"tier": c["tier"], "first_chapter": c["first_chapter"], "last_chapter": c["last_chapter"],
                        "age": c["age"], "events": c.get("timeline", [])}
            for c in rep["characters"] if c["tier"] in ("S", "A")
        },
        "global_events": sorted(
            [{"chapter_no": ev["chapter_no"], "character": c["name"], "type": ev["type"], "change": ev["change"], "evidence": ev["evidence"]}
             for c in rep["characters"] if c["tier"] in ("S", "A") for ev in c.get("timeline", [])],
            key=lambda x: x["chapter_no"]
        )[:600],
    }
    _write_json(base / "timeline.json", timeline_json)
    _write_json(base / "relationships.json", {"generator": rep["generator"], "edges": rep["relationships"]})
    template = dict(CARD_TEMPLATE)
    template["name"] = "角色名（与 characters.json 的 name 一致）"
    _write_json(base / "characters-card.template.json", template)
    (base / "characters-prompt.md").write_text(
        "# 全书角色图谱人工复核提示（cards.json）\n\n"
        "自动报告只做线索。请优先为 **S 级与 A 级** 角色补卡，卡写入 `characters/cards.json`（`{\"cards\":[...]}`）或 `characters/cards/角色名.json`，再重跑：\n\n"
        "```powershell\n"
        "python -X utf8 scripts/deep_dive.py characters scan \"<对标文件>\" --book-map \"<book-map.json>\" --out \"<deep-dive>\" --cards \"<deep-dive>/characters/cards.json\"\n"
        "```\n\n"
        "## 每张卡要回答\n"
        "1. **identity / gender / age**：身份、性别、年龄；年龄只写原文证据支持的（明示/推断/未明示），不编造。\n"
        "2. **skills**：技能名、类型、获得章、升级节点、代价、限制、≤30字原文。\n"
        "3. **iq_audit**：按 `plan/iq-rubric.json` 的 8 维（信息利用/计划后手/风险控制/学习应变/识人读对手/情绪控制/资源调度/撤退止损）给 1–5 分；`dumb_moments` 写降智/失误点（带章号/影响 high|mid|low），`counter_evidence` 写做对了什么。**这是行为智商，不是现实 IQ**。\n"
        "4. **timeline**：关键事件 + 年龄/时间 + 变化 + 证据；有跨时间线/时间流速要写 `age.note`。\n"
        "5. **relationships**：surface 表面关系 / truth 真实关系 / 变化；不要只写“朋友”。\n"
        "6. **knowledge_ledger**：谁知道什么、什么时候知道、误以为什么。\n"
        "7. **personality / arc / voice**：信念、恐惧、创伤、防御、执念、缺陷；want/need/弧线类型/终态；称呼、口头禅、句式。\n"
        "8. **narrative_function**：主角/女主/导师/反派/对手/盟友/功能配角。\n\n"
        "## 规则\n\n"
        "- 字段模板见 `characters-card.template.json`；名字必须与 `characters.json` 的 `name` 一致（别名也可匹配，但建议用 canonical name）。\n"
        "- 没读原文不许编；所有 `evidence` ≤30 字且能在原文搜到。\n"
        "- 迁移给仿写时只学结构（功能位/成长节点/关系张力），不搬人物关系、桥段、专名或原句。\n",
        encoding="utf-8",
    )
    alias_suggestions = {
        "note": "自动归并记录；如发现错并/漏并，可编辑此文件后重跑（当前版本仅作参考输出，不自动回读）。",
        "merges": rep.get("alias_merges", []),
        "characters": {c["name"]: c.get("aliases", []) for c in rep["characters"] if c.get("aliases")},
    }
    _write_json(base / "aliases.suggested.json", alias_suggestions)
    return {
        "dir": str(base),
        "json": str(base / "characters.json"),
        "md": str(base / "characters-map.md"),
        "brief": str(base / "characters-brief.md"),
        "html": str(base / "characters-map.html"),
        "timeline_json": str(base / "timeline.json"),
        "timeline_md": str(base / "timeline.md"),
        "relationships": str(base / "relationships.json"),
        "template": str(base / "characters-card.template.json"),
        "prompt": str(base / "characters-prompt.md"),
    }


def cmd_scan(args: argparse.Namespace) -> int:
    out_dir = Path(args.out).expanduser()
    rep = analyze_book(
        source=args.source,
        out_dir=out_dir,
        book_map_path=args.book_map or "",
        cards_arg=args.cards or "",
        scope=args.scope or "all",
    )
    cards = _load_cards(args.cards or "", out_dir)
    if cards:
        rep = merge_cards(rep, cards)
    files = write_outputs(rep, out_dir)
    s = rep["summary"]
    safe_console(
        f"角色图谱完成：{rep['chapters']} 章 | 候选 {rep['candidates_found']} | 归并 {s['characters']} 角色 "
        f"(S{s['tiers']['S']}/A{s['tiers']['A']}/B{s['tiers']['B']}/C{s['tiers']['C']}) | "
        f"年龄明示 {s['age_stated']} | 关系边 {s['edges']} | 人工卡 {s.get('manual_valid', 0)}"
    )
    safe_console(f"输出目录：{files['dir']}")
    safe_console(f"HTML：{files['html']}")
    safe_console(f"完整报告：{files['md']} | 一页版：{files['brief']}")
    # 打印 S/A 名单，便于确认
    top = [c for c in rep["characters"] if c["tier"] in ("S", "A")][:18]
    safe_console("重点角色：" + "、".join(f"{c['name']}({c['tier']})" for c in top))
    if args.strict:
        missing = [c["name"] for c in rep["characters"] if c["tier"] in ("S", "A") and not c.get("manual_provided")]
        if missing or rep.get("manual_cards", {}).get("invalid"):
            safe_console(f"strict：S/A 缺人工卡 {len(missing)} 人：" + "、".join(missing[:12]))
            return 2
    return 0


def add_characters_subparser(parser: argparse.ArgumentParser) -> None:
    sub = parser.add_subparsers(dest="characters_command", required=True)
    ps = sub.add_parser("scan", help="全量扫描角色：档案/年龄/技能/行为智商/时间线/关系/风险")
    ps.add_argument("source", help="对标文件或目录")
    ps.add_argument("--book-map", default="", help="book_scan.py 生成的 book-map.json（可选）")
    ps.add_argument("--out", required=True, help="deep-dive 输出目录（产物在其下 characters/）")
    ps.add_argument("--cards", default="", help="人工角色卡 json/目录（可选）")
    ps.add_argument("--scope", choices=["all", "major"], default="all", help="all=全部名录+分层；major=仅重点（C 保留但不展开）")
    ps.add_argument("--strict", action="store_true", help="S/A 缺人工卡或有无效卡时返回 2")
    ps.set_defaults(func=cmd_scan)


def dispatch_characters(args: argparse.Namespace) -> int:
    return int(getattr(args, "func", cmd_scan)(args) or 0)
