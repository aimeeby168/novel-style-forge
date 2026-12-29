#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
enemy_audit.py — 敌方/对手系统（L1 扩展）+ 行为智商/决策质量审计

由 deep_dive.py enemies 调用：
  scan      全书扫描敌方/对手候选（人物、家族、宗门、势力）与敌意章节，输出 candidates.json/.md
  prepare   为候选生成取证输入、反派卡模板、敌方系统卡模板、IQ 评分规则与提示词
  aggregate 聚合 cards/*.json 与 system/*.json，输出 enemy-system.* 与 iq-report.*
  iq        只从已有卡片重算并输出 iq-report.*

重要边界：
- 候选扫描只是线索，不是判决；候选可能是我方、中立或误报。
- “行为智商”是文本内决策质量评分（1–5 维度折算 0–100），不是现实 IQ 测验，
  不用于评价真实人物；只判断角色行为是否匹配其资源、信息与目标，以及是否存在强行降智。
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import style_forge as sf
import book_scan as bs
import discovery_utils as du
import enemy_discovery as ed
import config_loader as cfg

MODULE_VERSION = "3.1"

# ---------------------------------------------------------------------------
# 词表与规则
# ---------------------------------------------------------------------------

_TAX = cfg.load_asset("enemy-taxonomy.json", {}) or {}
HOSTILE_TERMS: List[str] = list(dict.fromkeys(_TAX.get("hostile_terms") or _TAX.get("conflict_terms") or []))
HOSTILE_RE = re.compile("|".join(re.escape(t) for t in sorted(HOSTILE_TERMS, key=len, reverse=True)))

FACTION_SUFFIX = _TAX.get("faction_suffix_pattern") or r"(?:家族|家|宗|门|派|会|谷|寺|宫|教|帮|阁|殿|盟|族|堂|庄|府)"
FACTION_RE = re.compile(_TAX.get("faction_pattern") or (r"([\u4e00-\u9fa5]{1,4}" + FACTION_SUFFIX + r")"))
PERSON_RE = re.compile(_TAX.get("person_pattern") or r"(?:击杀|打败)([\u4e00-\u9fa5]{2,4})$")
PERSON_PREFIX_RE = re.compile(_TAX.get("person_prefix_pattern") or r"(?:向|被|把)([\u4e00-\u9fa5]{2,4})(?:求饶|报仇)$")

FACTION_STOP = set(_TAX.get("faction_stop_extra") or [])
FACTION_STRIP_PREFIXES = sorted(set(_TAX.get("faction_strip_prefixes") or []), key=len, reverse=True)
PERSON_TITLE_SUFFIX_RE = re.compile(_TAX.get("person_title_suffix_pattern") or r"(?:主|长|王|帝|神|仙|尊|君)$")

SIGNAL_TERMS: List[str] = list(_TAX.get("signal_terms") or [])
IQ_DISCLAIMER = _TAX.get("iq_disclaimer") or "行为智商/决策质量分只衡量虚构角色在文本中的决策表现，不是现实智商测验，不评价真实人物。"

IQ_DIMS: Dict[str, Dict[str, Any]] = {
    "info_use": {"label": "信息利用", "weight": 0.15, "question": "是否使用自己已经知道的情报？有没有无视线索？"},
    "planning": {"label": "计划与后手", "weight": 0.15, "question": "目标是否清楚、有步骤、有备用方案？"},
    "risk_control": {"label": "风险控制", "weight": 0.15, "question": "是否评估代价、留退路、避免无谓冒险？"},
    "learning": {"label": "学习与应变", "weight": 0.10, "question": "失败后能否调整策略，而不是重复犯错？"},
    "reading_opponent": {"label": "识人/读对手", "weight": 0.15, "question": "是否低估或误判主角/对手？是否被同一招反复骗？"},
    "emotional_control": {"label": "情绪控制", "weight": 0.10, "question": "会不会因愤怒、傲慢、面子失控？"},
    "resource_management": {"label": "资源调度", "weight": 0.10, "question": "是否合理使用人手、权力、金钱、武力、信息？"},
    "exit_discipline": {"label": "撤退/止损", "weight": 0.10, "question": "局势不对时会不会及时止损，而不是硬撑？"},
}

SYSTEM_IQ_DIMS: Dict[str, Dict[str, Any]] = {
    "coordination": {"label": "阵营协同", "weight": 0.20, "question": "高层、打手、保护伞、盟友之间是否配合？"},
    "intel_sharing": {"label": "信息共享", "weight": 0.20, "question": "阵营内部是否互通情报，还是一人一个消息孤岛？"},
    "long_term_planning": {"label": "长期计划", "weight": 0.20, "question": "是只看眼前，还是有跨卷/跨阶段的布局？"},
    "risk_control": {"label": "风险控制", "weight": 0.20, "question": "会不会全员梭哈、无后手、无视规则与反噬？"},
    "adaptation": {"label": "组织学习", "weight": 0.20, "question": "被主角打脸后，阵营是否能升级策略？"},
}

DUMB_TYPES: Dict[str, str] = {
    "ignores_known_info": "忽略已知信息/主角情报",
    "no_backup": "计划无后手",
    "sudden_mercy": "关键时突然心软",
    "arrogant_explains": "胜券在握还解释/炫耀",
    "solo_trap": "放弃优势单独赴局",
    "forgets_power": "忘记自身资源/能力",
    "underestimates_repeatedly": "被同一招反复骗/轻敌",
    "holds_idiot_ball": "强行送人头/队友降智",
    "no_retreat": "不撤退/不止损",
    "misreads_loyalty": "误判手下忠诚/内耗",
    "other": "其他",
}

IQ_RUBRIC: Dict[str, Any] = {
    "disclaimer": IQ_DISCLAIMER,
    "scale": {
        "1": "明显降智：白送把柄、无视已知情报、能赢却解释/放走，基本服务于主角爽点。",
        "2": "偏弱：常无后手、轻敌、被同一招反复骗，失败主要靠临时降智。",
        "3": "普通：中规中矩，有失误但有合理动机，不算特别聪明也不蠢。",
        "4": "强：有目标、有手段、有后手，失败来自更强对手或自身价值观代价。",
        "5": "顶级：能设局、用信息差、读对手、及时止损、失败后升级，威胁感稳定。",
    },
    "dimensions": {
        k: {"label": v["label"], "weight": v["weight"], "question": v["question"]}
        for k, v in IQ_DIMS.items()
    },
    "system_dimensions": {
        k: {"label": v["label"], "weight": v["weight"], "question": v["question"]}
        for k, v in SYSTEM_IQ_DIMS.items()
    },
    "dumb_types": DUMB_TYPES,
    "risk_rule": "high：高影响降智点≥2 或总分<50；mid：高影响降智点=1 或总分<65；low：其余；unknown：未评分。",
    "formula": "加权平均(1–5)×20=行为智商分(0–100)；S≥90，A≥80，B≥65，C≥50，D<50。",
}

ENEMY_REQUIRED = (
    "name", "type", "tier", "core_motive", "methods", "escalation_logic", "ending",
    "iq_audit", "evidence_quotes",
)
SYSTEM_REQUIRED = ("title", "tactics_matrix", "system_iq_audit")

ENEMY_CARD_TEMPLATE: Dict[str, Any] = {
    "id": "enemy-001",
    "name": "",
    "aliases": [],
    "type": "person|faction|rule|unknown",
    "tier": "终极反派|卷BOSS|单元反派|灰色对手|规则型压迫|舆论型|其他",
    "faction": "",
    "first_appearance_chapter": 0,
    "world_diagnosis": "他认为世界哪里错了",
    "desired_order": "他想建立什么秩序/得到什么",
    "valid_grievance": "他的诉求中确实成立的部分（没有写“无”）",
    "core_motive": "核心动机",
    "wound": "什么经历/伤口形成这套逻辑",
    "fear": "最怕什么",
    "resources": ["权力", "金钱", "人脉", "武力", "信息", "规则"],
    "methods": ["以势压人", "道德绑架", "信息差", "借刀杀人"],
    "competence": "为什么有能力构成持续威胁",
    "code": ["绝不做什么"],
    "humanity_window": "对谁/什么保留真实情感",
    "protagonist_mirror": "与主角共享什么，又在哪个选择上分叉",
    "irreconcilable_point": "与主角最终不可兼容之处",
    "escalation_logic": "失败后如何学习、升级、支付代价",
    "victory_world": "如果他赢，世界得到什么/失去什么",
    "ending": "被打倒|被规则反噬|众叛亲离|醒悟|洗白|留白|逃脱|工具化|其他",
    "function_in_plot": "他给主角制造什么压力、逼出什么选择",
    "voice": {
        "register": "对主角/对手下一句怎么称呼",
        "sentence_style": "句长与句式",
        "tics": ["口头禅/习惯用语"],
        "threat_style": "威胁时怎么说",
        "plea_style": "求饶/谈判时怎么说",
        "sample_lines": [],
    },
    "iq_audit": {
        "note": "文本内行为智商/决策质量，不是现实智商测验",
        "scores": {k: 3 for k in IQ_DIMS},
        "dumb_moments": [
            {"chapter_no": 0, "type": "other", "evidence": "不超过30字", "impact": "high|mid|low", "why": "为什么算降智"}
        ],
        "counter_evidence": ["他做对了什么，防止只挑黑点"],
    },
    "learnable_techniques": ["可学习手法"],
    "evidence_quotes": [{"chapter_no": 0, "quote": "不超过30字", "why": "证明了什么"}],
    "do_not_copy": ["独特反派设定/桥段位置与原因，不整段抄"],
    "confidence": "high|mid|low",
}

SYSTEM_CARD_TEMPLATE: Dict[str, Any] = {
    "id": "enemy-system-001",
    "title": "本书敌方/对手系统卡",
    "enemy_ladder": [
        {"tier": "单元反派", "enemies": ["名称"], "chapter_range": "1-20", "pressure_style": "怎么施压"}
    ],
    "factions": [
        {"name": "势力名", "goal": "", "resources": [], "led_by": "", "internal_conflict": "", "protagonist_relation": ""}
    ],
    "tactics_matrix": [
        {"enemy_tactic": "以势压人", "example": "章节/事件", "protagonist_counter": "主角怎么破", "author_attitude": "作者态度"}
    ],
    "escalation_timeline": [
        {"chapter_no": 0, "event": "事件", "enemy_move": "敌方动作", "protagonist_response": "主角应对"}
    ],
    "shared_weaknesses": ["阵营共同弱点/结构性矛盾"],
    "system_iq_audit": {
        "note": "阵营协同/信息共享/长期计划/风控/组织学习，不是现实 IQ",
        "scores": {k: 3 for k in SYSTEM_IQ_DIMS},
        "collective_dumb_moments": [
            {"chapter_no": 0, "type": "other", "evidence": "不超过30字", "impact": "high|mid|low", "why": "为什么算阵营降智"}
        ],
        "counter_evidence": ["阵营做对了什么"],
    },
    "learnable_techniques": [],
    "do_not_copy": [],
    "confidence": "mid",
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


def safe_name(name: str) -> str:
    s = re.sub(r'[\\/:*?"<>|\r\n\t]+', "_", str(name)).strip(" ._")
    return s[:40] or "未命名"


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def load_json_file(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def split_names(raw: str) -> List[str]:
    return [x.strip() for x in re.split(r"[,，、;；\s]+", raw or "") if x.strip()]


def snippet_around(text: str, start: int, length: int, radius: int = 60) -> str:
    a = max(0, start - radius)
    b = min(len(text), start + length + radius)
    s = re.sub(r"\s+", " ", text[a:b]).strip()
    if a > 0:
        s = "…" + s
    if b < len(text):
        s = s + "…"
    return s[:220]


def clean_faction_name(raw: str) -> str:
    if not raw or raw in FACTION_STOP:
        return ""
    # 找到后缀位置，去掉前面误吞的动词/副词
    suffix = ""
    for suf in ("家族", "家", "宗", "门", "派", "会", "谷", "寺", "宫", "教", "帮", "阁", "殿", "盟", "族", "堂", "庄", "府"):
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
        for p in FACTION_STRIP_PREFIXES:
            if prefix.startswith(p) and len(prefix) > len(p):
                prefix = prefix[len(p):]
                changed = True
                break
    if not prefix:
        return ""
    name = prefix + suffix
    if name in FACTION_STOP or len(name) < 2 or len(name) > 8:
        return ""
    return name


def load_book_map(path: Path) -> Dict[str, Any]:
    bm = load_json_file(path)
    if not isinstance(bm, dict) or not bm.get("chapters"):
        raise ValueError("book-map.json 缺少 chapters，请先运行 book_scan.py scan")
    return bm


# ---------------------------------------------------------------------------
# 候选扫描
# ---------------------------------------------------------------------------

def _blank_candidate(name: str, type_hint: str, source: str) -> Dict[str, Any]:
    return {
        "name": name, "type_hint": type_hint, "sources": [source],
        "title_hits": [], "occurrences": 0, "hostile_mentions": 0, "score": 0,
        "snippets": [], "trope_signals": {}, "auto_note": "候选线索，不是反派定论；需读上下文确认",
    }


def scan_enemies(rows: Sequence[Dict[str, Any]], chapters: Sequence[Dict[str, Any]],
                 manual_names: Sequence[str] = (), exclude: Sequence[str] = (),
                 max_candidates: int = 12) -> Dict[str, Any]:
    total_chapters = len(chapters)
    hostile_chapters: List[Dict[str, Any]] = []
    hostile_nos: set = set()
    for r in rows:
        title = str(r.get("title") or "")
        terms = [t for t in HOSTILE_TERMS if t in title]
        if terms:
            hostile_chapters.append({
                "chapter_no": int(r["chapter_no"]), "title": title,
                "matched_terms": terms[:6],
            })
            hostile_nos.add(int(r["chapter_no"]))

    candidates: Dict[str, Dict[str, Any]] = {}
    excluded = set(exclude)

    def add(name: str, type_hint: str, source: str) -> None:
        name = name.strip()
        if not name or name in excluded:
            return
        if len(name) < 2 or len(name) > 10:
            return
        if name in FACTION_STOP:
            return
        if name not in candidates:
            candidates[name] = _blank_candidate(name, type_hint, source)
        elif source not in candidates[name]["sources"]:
            candidates[name]["sources"].append(source)

    # 1) 标题里的势力/家族/宗门
    for hc in hostile_chapters:
        title = hc["title"]
        for m in FACTION_RE.finditer(title):
            name = clean_faction_name(m.group(1))
            if name:
                add(name, "faction", "title_faction")
        for m in PERSON_RE.finditer(title):
            if not PERSON_TITLE_SUFFIX_RE.search(m.group(1)):
                add(m.group(1), "person", "title_person")
        for m in PERSON_PREFIX_RE.finditer(title):
            if not PERSON_TITLE_SUFFIX_RE.search(m.group(1)):
                add(m.group(1), "person", "title_person")
        # 标题本身就是敌意事件：把标题放进候选的证据池（后面按候选名称挂接）

    # 2) 手动指定名称（优先保留）
    for name in manual_names:
        n = name.strip()
        if not n:
            continue
        if re.search(FACTION_SUFFIX + r"$", n):
            add(n, "faction", "manual")
        else:
            add(n, "person", "manual")

    # 3) 逐候选在全书中找证据片段
    for name, c in candidates.items():
        name_re = re.compile(re.escape(name))
        hostile_snips: List[Dict[str, Any]] = []
        calm_snips: List[Dict[str, Any]] = []
        # 标题命中
        for hc in hostile_chapters:
            if name in hc["title"]:
                c["title_hits"].append({"chapter_no": hc["chapter_no"], "title": hc["title"], "matched": hc["matched_terms"]})
        for ch in chapters:
            text = ch["text"]
            cnt = text.count(name)
            if not cnt:
                continue
            c["occurrences"] += cnt
            title_is_hostile = int(ch["chapter_no"]) in hostile_nos
            for m in name_re.finditer(text):
                win = text[max(0, m.start() - 75): min(len(text), m.end() + 75)]
                hit = HOSTILE_RE.search(win)
                if title_is_hostile or hit:
                    c["hostile_mentions"] += 1
                    if len(hostile_snips) < 36:
                        hostile_snips.append({
                            "chapter_no": int(ch["chapter_no"]), "title": ch["title"],
                            "snippet": snippet_around(text, m.start(), len(name), 58),
                            "matched": hit.group(0) if hit else "敌意标题", "hostile": True,
                        })
                elif len(calm_snips) < 6:
                    calm_snips.append({
                        "chapter_no": int(ch["chapter_no"]), "title": ch["title"],
                        "snippet": snippet_around(text, m.start(), len(name), 58),
                        "matched": "普通上下文", "hostile": False,
                    })
        # 标题命中本身也是证据片段
        title_snips = [
            {"chapter_no": h["chapter_no"], "title": h["title"], "snippet": h["title"],
             "matched": "；".join(h["matched"][:2]), "hostile": True}
            for h in c["title_hits"]
        ]
        seen = set()
        merged: List[Dict[str, Any]] = []
        for s in title_snips + hostile_snips + calm_snips:
            key = re.sub(r"\W+", "", s["snippet"])[:50]
            if key in seen:
                continue
            seen.add(key)
            merged.append(s)
        c["snippets"] = merged[:30]
        # 自动信号只统计在证据片段里，不代替人工判断
        sig = Counter()
        for s in c["snippets"]:
            for term in SIGNAL_TERMS:
                n = s["snippet"].count(term)
                if n:
                    sig[term] += n
        c["trope_signals"] = dict(sig.most_common(10))
        c["score"] = len(c["title_hits"]) * 8 + c["hostile_mentions"] * 2 + min(c["occurrences"], 500) // 25
        if "manual" in c["sources"]:
            c["score"] += 30

    # 过滤明显噪声：手动指定必留；自动候选要求分数与出现次数达到最低门槛
    pool = [
        c for c in candidates.values()
        if "manual" in c["sources"] or (c["score"] >= 15 and c["occurrences"] >= 3)
    ]
    ranked = sorted(
        pool,
        key=lambda x: (-x["score"], -len(x["title_hits"]), -x["occurrences"], x["name"]),
    )[:max(1, max_candidates)]

    return {
        "schema_version": "2.1",
        "generated_at": sf.now_bj(),
        "chapters": total_chapters,
        "hostile_chapters": hostile_chapters,
        "hostile_chapter_count": len(hostile_chapters),
        "signal_terms": SIGNAL_TERMS,
        "candidates": ranked,
        "notes": [
            "候选扫描基于章节标题与敌意词窗口，只是线索；主角、别名、误称都可能被误判。",
            "读候选证据时必须回原文确认：他是谁、站在哪边、对谁施压、是否只是被主角打脸的一方。",
            "auto_signals 只是待审线索（没想到/竟然/饶命/跪下等），不等于降智。",
        ],
    }


def render_candidates_md(data: Dict[str, Any]) -> str:
    lines = [
        "# 敌方/对手候选扫描（自动线索）",
        "",
        f"- 生成时间：{data['generated_at']}；扫描章节：{data['chapters']}；敌意标题章：{data['hostile_chapter_count']}",
        "- 重要：以下只是候选，不是反派定论。主角、别名、被主角打脸的人都可能混进来，必须读上下文确认。",
        "",
        "## 候选排行",
        "",
        "| # | 候选 | 类型猜测 | 分数 | 标题命中 | 敌意窗口提及 | 全书出现 | 自动信号（待审） |",
        "|---:|---|---|---:|---:|---:|---:|---|",
    ]
    for i, c in enumerate(data["candidates"], 1):
        sig = "、".join(f"{k}×{v}" for k, v in list(c["trope_signals"].items())[:5]) or "—"
        lines.append(
            f"| {i} | {c['name']} | {c['type_hint']} | {c['score']} | {len(c['title_hits'])} | "
            f"{c['hostile_mentions']} | {c['occurrences']} | {sig} |"
        )
    lines += ["", "## 候选证据摘要", ""]
    for c in data["candidates"]:
        lines += [
            f"### {c['name']}（{c['type_hint']}，score={c['score']}）",
            "",
            f"- 来源：{'、'.join(c['sources'])}；标题命中 {len(c['title_hits'])} 章；敌意窗口提及 {c['hostile_mentions']} 次；全书出现 {c['occurrences']} 次",
        ]
        for s in c["snippets"][:6]:
            lines.append(f"- 第{s['chapter_no']}章《{s['title'].replace('|', '/')}》：{s['snippet'].replace('|', '/')}")
        lines.append("")
    lines += [
        "## 敌意标题章（供敌方系统卡取证）",
        "",
        "| 章节 | 标题 | 命中词 |",
        "|---|---|---|",
    ]
    for h in data["hostile_chapters"][:80]:
        lines.append(f"| 第{h['chapter_no']}章 | {h['title'].replace('|', '/')} | {'、'.join(h['matched_terms'])} |")
    lines += [
        "",
        "## 下一步",
        "",
        "```powershell",
        'python -X utf8 "<skill_dir>\\scripts\\deep_dive.py" enemies prepare "<对标文件或目录>" --book-map "<book-map.json>" --out "<deep-dive目录>" --count 8',
        "```",
        "",
        "也可以加 `--names \"名字A,名字B\"` 手动指定候选；加 `--exclude \"主角名\"` 排除误报。",
        "",
    ]
    return "\n".join(lines)


def _enemies_dir(out: Path) -> Path:
    out = Path(out).expanduser().resolve()
    return out / "enemies" if out.name != "enemies" else out


def cmd_scan(args: argparse.Namespace) -> int:
    # v3.12：委托给 enemy_discovery 的多信号候选发现（实体索引 + plot + 原文称谓/冲突 + 旧标题线索）
    return ed.run_scan(args)


# ---------------------------------------------------------------------------
# prepare
# ---------------------------------------------------------------------------

def _candidate_input_text(c: Dict[str, Any]) -> str:
    lines = [
        f"【敌方/对手候选取证】{c['name']}（{c['type_hint']}）",
        f"自动分数：{c['score']} | 标题命中：{len(c['title_hits'])} | 敌意窗口提及：{c['hostile_mentions']} | 全书出现：{c['occurrences']}",
        f"自动信号（仅线索）：{'、'.join(f'{k}×{v}' for k, v in c['trope_signals'].items()) or '无'}",
        "警告：这是候选，不是反派定论；先确认他站在哪边、对谁施压、是否只是被主角打脸的一方。",
        "--- 证据片段 ---",
    ]
    for s in c.get("snippets", []):
        lines.append(f"[第{s['chapter_no']}章《{s['title']}》| 命中：{s.get('matched', '')}]")
        lines.append(s["snippet"])
        lines.append("")
    if not c.get("snippets"):
        lines.append("（候选扫描没有抓到片段；请用 --names 指定名称或手动补证。）")
    return "\n".join(lines)


def _system_input_text(data: Dict[str, Any], selected: Sequence[Dict[str, Any]]) -> str:
    lines = [
        "【敌方/对手系统取证材料】",
        f"生成时间：{data['generated_at']}",
        "说明：本文件汇总敌意标题章与候选清单，供写 system/*.json 与评估阵营行为智商；不是定论。",
        "",
        "## 候选",
    ]
    for c in selected:
        lines.append(f"- {c['name']}（{c['type_hint']}，score={c['score']}；标题命中 {len(c['title_hits'])}；敌意窗口 {c['hostile_mentions']}）")
    lines += ["", "## 敌意标题章（前 100 条）", ""]
    for h in data.get("hostile_chapters", [])[:100]:
        lines.append(f"- 第{h['chapter_no']}章《{h['title']}》｜命中：{'、'.join(h['matched_terms'])}")
    lines += [
        "",
        "## 写系统卡时要追问",
        "",
        "1. 敌方分几层？（单元反派 / 卷BOSS / 终极反派 / 规则或舆论型压迫）",
        "2. 各阵营的目标、资源、保护伞、内部矛盾是什么？",
        "3. 敌方战法是什么？主角用什么反制？作者怎么评价这种战法？",
        "4. 敌方失败是自身逻辑的代价，还是突然降智？",
        "5. 阵营内部有没有信息不共享、各怀鬼胎、抢功甩锅？",
        "",
    ]
    return "\n".join(lines)


def _selected_for_prepare(args: argparse.Namespace, bm: Dict[str, Any], chapters: Sequence[Dict[str, Any]]) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    edir = _enemies_dir(Path(args.out))
    cand_path = edir / "candidates.json"
    manual_names = split_names(args.names)
    exclude = split_names(args.exclude)
    if manual_names or exclude or not cand_path.exists():
        data = scan_enemies(bm["chapters"], chapters, manual_names=manual_names, exclude=exclude, max_candidates=max(args.count, 12))
        (edir / "plan").mkdir(parents=True, exist_ok=True)
        write_json(cand_path, data)
        (edir / "candidates.md").write_text(render_candidates_md(data), encoding="utf-8")
    else:
        data = load_json_file(cand_path)
    candidates = data.get("candidates", [])
    if manual_names:
        wanted = set(manual_names)
        selected = [c for c in candidates if c["name"] in wanted]
        # 若手动名称被 max_candidates 截掉，补扫描结果里匹配的
        if len(selected) < len(wanted):
            names_have = {c["name"] for c in selected}
            for c in candidates:
                if c["name"] in wanted and c["name"] not in names_have:
                    selected.append(c)
    else:
        selected = candidates[: max(1, args.count)]
    return data, selected


def cmd_prepare(args: argparse.Namespace) -> int:
    bm = load_book_map(Path(args.book_map).expanduser().resolve())
    _files, chapters = bs.load_book([args.source])
    edir = _enemies_dir(Path(args.out))
    data, selected = _selected_for_prepare(args, bm, chapters)
    if not selected:
        safe_console("错误：没有可用的敌方候选；请用 --names 指定候选名称。")
        return 1
    for sub in ("plan", "inputs", "cards", "system", "iq"):
        (edir / sub).mkdir(parents=True, exist_ok=True)
    write_json(edir / "candidates.json", data)
    (edir / "candidates.md").write_text(render_candidates_md(data), encoding="utf-8")
    write_json(edir / "plan" / "selected.json", {
        "schema_version": "2.1", "generated_at": sf.now_bj(),
        "count": len(selected),
        "selected": [{"name": c["name"], "type_hint": c["type_hint"], "score": c["score"], "sources": c["sources"]} for c in selected],
    })
    write_json(edir / "plan" / "enemy-card.template.json", ENEMY_CARD_TEMPLATE)
    write_json(edir / "plan" / "enemy-system.template.json", SYSTEM_CARD_TEMPLATE)
    write_json(edir / "plan" / "iq-rubric.json", IQ_RUBRIC)

    for i, c in enumerate(selected, 1):
        fname = f"{i:02d}-{safe_name(c['name'])}.txt"
        (edir / "inputs" / fname).write_text(_candidate_input_text(c), encoding="utf-8")
    (edir / "inputs" / "_system-敌方系统.txt").write_text(_system_input_text(data, selected), encoding="utf-8")

    # 计划文档
    lines = [
        "# 敌方/对手系统拆解计划",
        "",
        f"- 生成时间：{sf.now_bj()}；候选总池：{len(data.get('candidates', []))}；本次取证：{len(selected)} 个",
        "- 每个候选先写 `cards/<名称>.json`；整本书的阵营/战法/阶梯写 `system/<名称>.json`。",
        "- `cards/` 和 `system/` 里的 `iq_audit` / `system_iq_audit` 必须按 `plan/iq-rubric.json` 评分。",
        "",
        "## 本次候选",
        "",
        "| # | 候选 | 类型猜测 | 分数 | 标题命中 | 敌意窗口 | 输入文件 |",
        "|---:|---|---|---:|---:|---:|---|",
    ]
    for i, c in enumerate(selected, 1):
        lines.append(
            f"| {i} | {c['name']} | {c['type_hint']} | {c['score']} | {len(c['title_hits'])} | "
            f"{c['hostile_mentions']} | `inputs/{i:02d}-{safe_name(c['name'])}.txt` |"
        )
    lines += [
        "",
        "## 文件约定",
        "",
        "- 单反派/对手卡：`enemies/cards/<名称>.json`（模板 `plan/enemy-card.template.json`）",
        "- 敌方系统卡：`enemies/system/<名称>.json`（模板 `plan/enemy-system.template.json`）",
        "- 评分规则：`plan/iq-rubric.json`",
        "- 提示词：`plan/prompt-enemy.md`",
        "",
        "## 行为智商/决策质量评分（不是现实 IQ）",
        "",
        IQ_DISCLAIMER,
        "",
        "| 维度 | 权重 | 追问 |",
        "|---|---:|---|",
    ]
    for k, v in IQ_DIMS.items():
        lines.append(f"| {v['label']}（`{k}`） | {v['weight']:.0%} | {v['question']} |")
    lines += [
        "",
        "1 分=明显降智，3 分=普通，5 分=顶级；加权平均×20=0–100。",
        "高影响降智点≥2 或总分<50 → `high`；高影响=1 或总分<65 → `mid`；否则 `low`。",
        "必须同时填 `counter_evidence`（他做对了什么），防止只挑黑点。",
        "",
        "## 必守规则",
        "",
        "1. 先确认候选站哪边；候选可能是主角、别名或误报，不能直接贴反派标签。",
        "2. 可理解不等于可原谅：悲惨过去不能自动抵消主动伤害。",
        "3. 反派要有不依赖主角存在的目标和计划；失败应来自自身逻辑的代价，而不是突然降智。",
        "4. 所有判断带章节与 ≤30 字证据；不确定填 `null` 或“待确认”，不要编。",
        "5. 只分析隐含作者/文本内角色，不评价现实人物智商或人格。",
        "6. 不整段抄原文；`do_not_copy` 只记位置和原因。",
        "",
    ]
    (edir / "plan" / "enemy-plan.md").write_text("\n".join(lines), encoding="utf-8")

    prompt = f"""# 敌方/对手拆解提示词

你要分析小说里的敌方/对手。先读 `inputs/` 里对应候选的取证片段，必要时回原文补读；不要只看标题就下结论。

## 输出 1：单个敌方卡 `cards/<名称>.json`
严格按 `plan/enemy-card.template.json`。至少回答：
- 他/他们站在哪边？类型是 person/faction/rule/unknown，层级是什么？
- 他/他们想改变什么（world_diagnosis）、想建立什么（desired_order）、诉求里哪部分成立（valid_grievance）？
- 核心动机、伤口/恐惧、资源、手段、底线、人味窗口是什么？
- 他和主角共享什么、在哪里分叉、最终哪里不可兼容？
- 失败后怎么学习升级？如果赢了世界会怎样？最后怎么退场？
- 声线：对主角/对下属/求饶时分别怎么说话？

## 输出 2：行为智商/决策质量评分（写在卡里的 `iq_audit`）
按 1–5 分给 8 个维度打分，并列出高影响降智点 `dumb_moments` 和反证 `counter_evidence`：
{json.dumps({k: {"label": v["label"], "question": v["question"]} for k, v in IQ_DIMS.items()}, ensure_ascii=False, indent=2)}

评分不是现实 IQ；只判断角色是否用了自己已知的信息、是否有后手、是否合理调度资源、是否及时止损。
降智类型：{json.dumps(DUMB_TYPES, ensure_ascii=False)}

## 输出 3：敌方系统卡 `system/<名称>.json`
按 `plan/enemy-system.template.json`：敌方阶梯、阵营与利益链、战法-反制矩阵、威胁升级时间线、共同弱点、阵营 IQ（协同/信息共享/长期计划/风控/组织学习）。

## 硬规则
1. 只写原文有证据的判断，引用 ≤30 字，带章节号。
2. 没有证据的字段填 `null` 或空数组，不要脑补。
3. “可理解≠可原谅”；不要用悲惨过去给主动伤害洗白。
4. 不要用“蠢/弱智”给角色贴标签；写清“忽略了什么信息、少了什么后手、代价是什么”。
5. 只分析文本，不评价作者或现实人物的智商。
"""
    (edir / "plan" / "prompt-enemy.md").write_text(prompt, encoding="utf-8")

    safe_console(f"[OK] 敌方取证包已生成：{edir}")
    safe_console(f"候选 {len(selected)} 个；输入 {len(list((edir / 'inputs').glob('*.txt')))} 个（含系统材料）")
    safe_console("写 cards/*.json 与 system/*.json 后运行：deep_dive.py enemies aggregate <deep-dive目录> --strict")
    return 0


def _prompt_v2() -> str:
    return """# 敌方/对抗单元拆解提示词 v2

先读 `plan/enemy-plan.md`、`plan/decision-episode-candidates.json` 与 `inputs/`；候选只是线索，必须回原文核对。

## 输出 1：单卡 `cards/<名称>.json`
按候选类型选择模板：person_boss / person_rival / faction / institution_rule / gray_opponent；旧 `enemy-card.template.json` 仍兼容。
至少回答：站在哪边、独立目标、手段与资源、底线、升级/失败逻辑、与主角共享与分叉、退场方式、12 维 facets。

## 输出 2：决策事件候选 → 决策事件账本
自动候选只填了情境与短证；你要补 `info_available / goal / options（至少2个合理选项） / chosen / outcome / cost / counterfactual`。
信息不足就写 `evidence_insufficient: true`，不要为了凑 IQ 分编选项或编结果。每个评分 ≥4 或 ≤2 必须至少有一条决策事件或明确证据不足。

## 输出 3：行为智商/决策质量（`iq_audit`）
1–5 分锚点：1=明显降智；2=低于其资源信息应然；3=普通合理；4=高于平均；5=顶级。必须同时写 `counter_evidence`。
降智先过三问：①当时知道吗（信息集）②有更优约束/选项吗③是否只是打脸节奏的类型功能（`genre_function`）。

## 输出 4：敌方系统卡 `system/<名称>.json`
敌方阶梯、阶段换代、阵营目标/资源/层级/内部矛盾/情报共享/协同、共同弱点、阵营 IQ 5 维与反证。

## 硬规则
1. 所有判断带章节与 ≤30 字原文短证；quote 必须是原文子串，缺证据写“原文未提及/证据不足”。
2. 可理解≠可原谅；不要用悲惨过去给主动伤害洗白。
3. 不写“蠢/弱智”标签；写清忽略什么信息、少什么后手、代价是什么。
4. 只分析文本内角色与隐含作者，不评价现实人物。
5. 不推荐把整本书所有反派做成深卡；优先每阶段 2–3 个代表 + 势力卡。"""


def cmd_prepare(args: argparse.Namespace) -> int:
    # v3.12：prepare v2（决策事件候选 + 子模板 + 阶梯骨架 + 阶段取证）
    return ed.run_prepare(args, ENEMY_CARD_TEMPLATE, SYSTEM_CARD_TEMPLATE, IQ_RUBRIC, _prompt_v2())


# ---------------------------------------------------------------------------
# 校验与 IQ 计算
# ---------------------------------------------------------------------------

def weighted_score(raw_scores: Any, dims: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    scores = raw_scores if isinstance(raw_scores, dict) else {}
    acc = 0.0
    total_w = 0.0
    normalized: Dict[str, float] = {}
    missing: List[str] = []
    for k, meta in dims.items():
        try:
            v = float(scores.get(k))
            if v < 1 or v > 5:
                raise ValueError
        except (TypeError, ValueError):
            missing.append(k)
            continue
        normalized[k] = v
        acc += v * float(meta["weight"])
        total_w += float(meta["weight"])
    if not total_w:
        return {"score": None, "avg": None, "grade": "—", "normalized": {}, "missing": missing,
                "top_strengths": [], "top_weaknesses": []}
    avg = acc / total_w
    score = round(avg * 20, 1)
    grade = "S" if score >= 90 else "A" if score >= 80 else "B" if score >= 65 else "C" if score >= 50 else "D"
    valid = {k: v for k, v in normalized.items()}
    maxv = max(valid.values()) if valid else None
    minv = min(valid.values()) if valid else None
    strengths = [dims[k]["label"] for k in dims if valid.get(k) == maxv][:3] if valid and maxv != minv else []
    weaknesses = [dims[k]["label"] for k in dims if valid.get(k) == minv][:3] if valid and maxv != minv else []
    return {
        "score": score, "avg": round(avg, 2), "grade": grade, "normalized": normalized,
        "missing": missing,
        "top_strengths": strengths,
        "top_weaknesses": weaknesses,
    }


def compute_iq(iq_audit: Any) -> Dict[str, Any]:
    iq = iq_audit if isinstance(iq_audit, dict) else {}
    base = weighted_score(iq.get("scores"), IQ_DIMS)
    moments = [m for m in (iq.get("dumb_moments") or []) if isinstance(m, dict)]
    counts = Counter(str(m.get("impact") or "mid") for m in moments)
    high, mid = counts.get("high", 0), counts.get("mid", 0)
    score = base["score"]
    if score is None:
        risk = "unknown"
    elif high >= 2 or score < 50:
        risk = "high"
    elif high == 1 or score < 65:
        risk = "mid"
    else:
        risk = "low"
    return {
        **base,
        "risk": risk,
        "dumb_counts": {"high": high, "mid": mid, "low": counts.get("low", 0), "total": len(moments)},
        "counter_evidence_count": len([x for x in (iq.get("counter_evidence") or []) if str(x).strip()]),
    }


def compute_system_iq(iq_audit: Any) -> Dict[str, Any]:
    iq = iq_audit if isinstance(iq_audit, dict) else {}
    base = weighted_score(iq.get("scores"), SYSTEM_IQ_DIMS)
    moments = [m for m in (iq.get("collective_dumb_moments") or []) if isinstance(m, dict)]
    counts = Counter(str(m.get("impact") or "mid") for m in moments)
    high, mid = counts.get("high", 0), counts.get("mid", 0)
    score = base["score"]
    if score is None:
        risk = "unknown"
    elif high >= 2 or score < 50:
        risk = "high"
    elif high == 1 or score < 65:
        risk = "mid"
    else:
        risk = "low"
    return {
        **base,
        "risk": risk,
        "dumb_counts": {"high": high, "mid": mid, "low": counts.get("low", 0), "total": len(moments)},
        "counter_evidence_count": len([x for x in (iq.get("counter_evidence") or []) if str(x).strip()]),
    }


def validate_enemy_card(card: Any) -> List[str]:
    errs: List[str] = []
    if not isinstance(card, dict):
        return ["顶层不是 JSON 对象"]
    for k in ENEMY_REQUIRED:
        if k not in card or card.get(k) in (None, ""):
            errs.append(f"缺少字段 {k}")
    if "iq_audit" in card:
        iq = card.get("iq_audit")
        if not isinstance(iq, dict):
            errs.append("iq_audit 必须是对象")
        else:
            scores = iq.get("scores")
            if not isinstance(scores, dict):
                errs.append("iq_audit.scores 必须是对象")
            else:
                for k in IQ_DIMS:
                    try:
                        v = float(scores.get(k))
                        if not (1 <= v <= 5):
                            errs.append(f"iq_audit.scores.{k} 必须在 1–5")
                    except (TypeError, ValueError):
                        errs.append(f"iq_audit.scores.{k} 缺失或不是数字")
            dm = iq.get("dumb_moments")
            if dm is not None and not isinstance(dm, list):
                errs.append("iq_audit.dumb_moments 必须是数组")
            # v3.12：新卡（带 facets）极端评分必须有决策事件或明确证据不足；旧卡不强制
            if card.get("facets"):
                eps = card.get("decision_episodes")
                try:
                    extreme = any(float(v) >= 4 or float(v) <= 2 for v in scores.values())
                except Exception:
                    extreme = False
                if extreme and not (iq.get("evidence_insufficient") or (isinstance(eps, list) and len(eps) > 0)):
                    errs.append("存在 ≥4 或 ≤2 的评分，但缺少 decision_episodes 或 evidence_insufficient=true")
    return errs


def validate_system_card(card: Any) -> List[str]:
    errs: List[str] = []
    if not isinstance(card, dict):
        return ["顶层不是 JSON 对象"]
    for k in SYSTEM_REQUIRED:
        if k not in card or card.get(k) in (None, ""):
            errs.append(f"缺少字段 {k}")
    if "system_iq_audit" in card:
        iq = card.get("system_iq_audit")
        if not isinstance(iq, dict):
            errs.append("system_iq_audit 必须是对象")
        else:
            scores = iq.get("scores")
            if not isinstance(scores, dict):
                errs.append("system_iq_audit.scores 必须是对象")
            else:
                for k in SYSTEM_IQ_DIMS:
                    try:
                        v = float(scores.get(k))
                        if not (1 <= v <= 5):
                            errs.append(f"system_iq_audit.scores.{k} 必须在 1–5")
                    except (TypeError, ValueError):
                        errs.append(f"system_iq_audit.scores.{k} 缺失或不是数字")
    return errs


# ---------------------------------------------------------------------------
# 聚合
# ---------------------------------------------------------------------------

def _as_list(v: Any) -> List[Any]:
    return v if isinstance(v, list) else ([] if v is None else [v])


def _dedupe(items: Iterable[str]) -> List[str]:
    out: List[str] = []
    seen = set()
    for x in items:
        s = str(x).strip()
        if s and s not in seen:
            seen.add(s)
            out.append(s)
    return out


def collect_enemies(deep_dir: Path) -> Dict[str, Any]:
    edir = _enemies_dir(deep_dir)
    selected_path = edir / "plan" / "selected.json"
    selected_names: List[str] = []
    if selected_path.exists():
        try:
            sel = load_json_file(selected_path)
            selected_names = [str(x["name"]) for x in sel.get("selected", []) if isinstance(x, dict) and x.get("name")]
        except Exception:
            selected_names = []
    candidates_path = edir / "candidates.json"
    candidate_map: Dict[str, Any] = {}
    if candidates_path.exists():
        try:
            cd = load_json_file(candidates_path)
            for c in cd.get("candidates", []):
                if isinstance(c, dict) and c.get("name"):
                    candidate_map[str(c["name"])] = c
            hostile_chapters = cd.get("hostile_chapters", [])
        except Exception:
            hostile_chapters = []
    else:
        hostile_chapters = []

    enemies: List[Dict[str, Any]] = []
    invalid_enemies: List[Dict[str, Any]] = []
    all_moments: List[Dict[str, Any]] = []
    learnable: List[str] = []
    do_not_copy: List[str] = []
    quotes: List[Dict[str, Any]] = []
    seen_cards: set = set()

    cards_dir = edir / "cards"
    if cards_dir.exists():
        for p in sorted(cards_dir.glob("*.json")):
            try:
                card = load_json_file(p)
            except Exception as e:  # noqa: BLE001
                invalid_enemies.append({"file": p.name, "errors": [f"JSON 解析失败：{e}"]})
                continue
            errs = validate_enemy_card(card)
            if errs:
                invalid_enemies.append({"file": p.name, "errors": errs})
                continue
            name = str(card["name"]).strip()
            if name in seen_cards:
                invalid_enemies.append({"file": p.name, "errors": [f"重复角色名：{name}"]})
                continue
            seen_cards.add(name)
            iq = compute_iq(card.get("iq_audit"))
            cand = candidate_map.get(name, {})
            auto = {
                "score": cand.get("score"),
                "hostile_mentions": cand.get("hostile_mentions"),
                "title_hits": len(cand.get("title_hits") or []),
                "trope_signals": cand.get("trope_signals") or {},
                "note": "自动扫描线索，不等于结论",
            }
            moments = []
            iq_audit = card.get("iq_audit") if isinstance(card.get("iq_audit"), dict) else {}
            for m in _as_list(iq_audit.get("dumb_moments")):
                if not isinstance(m, dict):
                    continue
                mm = {
                    "owner": name, "scope": "person", "chapter_no": m.get("chapter_no"),
                    "type": m.get("type", "other"), "type_label": DUMB_TYPES.get(str(m.get("type") or "other"), str(m.get("type") or "other")),
                    "evidence": str(m.get("evidence") or "").strip(), "impact": str(m.get("impact") or "mid").lower(),
                    "why": str(m.get("why") or "").strip(),
                }
                moments.append(mm)
                all_moments.append(mm)
            enemies.append({
                "id": card.get("id") or safe_name(name),
                "name": name, "aliases": card.get("aliases", []), "type": card.get("type", ""),
                "tier": card.get("tier", ""), "faction": card.get("faction", ""),
                "first_appearance_chapter": card.get("first_appearance_chapter"),
                "world_diagnosis": card.get("world_diagnosis", ""),
                "desired_order": card.get("desired_order", ""),
                "valid_grievance": card.get("valid_grievance", ""),
                "core_motive": card.get("core_motive", ""),
                "wound": card.get("wound", ""), "fear": card.get("fear", ""),
                "resources": _as_list(card.get("resources")),
                "methods": _as_list(card.get("methods")),
                "competence": card.get("competence", ""),
                "code": _as_list(card.get("code")),
                "humanity_window": card.get("humanity_window", ""),
                "protagonist_mirror": card.get("protagonist_mirror", ""),
                "irreconcilable_point": card.get("irreconcilable_point", ""),
                "escalation_logic": card.get("escalation_logic", ""),
                "victory_world": card.get("victory_world", ""),
                "ending": card.get("ending", ""),
                "function_in_plot": card.get("function_in_plot", ""),
                "voice": card.get("voice") if isinstance(card.get("voice"), dict) else {},
                "facets": card.get("facets") if isinstance(card.get("facets"), dict) else {},
                "parent_faction": card.get("parent_faction", ""),
                "members": _as_list(card.get("members")),
                "relations": _as_list(card.get("relations")),
                "decision_episodes": _as_list(card.get("decision_episodes")),
                "counterplay": card.get("counterplay") or card.get("shared_weaknesses") or "",
                "system_iq_audit": card.get("system_iq_audit") if isinstance(card.get("system_iq_audit"), dict) else {},
                "iq": iq, "dumb_moments": moments,
                "auto_signals": auto,
                "confidence": card.get("confidence", ""),
            })
            learnable.extend(str(x) for x in _as_list(card.get("learnable_techniques")) if str(x).strip())
            do_not_copy.extend(str(x) for x in _as_list(card.get("do_not_copy")) if str(x).strip())
            for q in _as_list(card.get("evidence_quotes")):
                if isinstance(q, dict) and str(q.get("quote") or "").strip():
                    quotes.append({"owner": name, "chapter_no": q.get("chapter_no"), "quote": str(q["quote"]).strip()[:60], "why": str(q.get("why") or "").strip()})

    systems: List[Dict[str, Any]] = []
    invalid_systems: List[Dict[str, Any]] = []
    tactics_matrix: List[Dict[str, Any]] = []
    escalation_timeline: List[Dict[str, Any]] = []
    enemy_ladder: List[Dict[str, Any]] = []
    factions: List[Dict[str, Any]] = []
    shared_weaknesses: List[str] = []
    systems_dir = edir / "system"
    if systems_dir.exists():
        for p in sorted(systems_dir.glob("*.json")):
            try:
                card = load_json_file(p)
            except Exception as e:  # noqa: BLE001
                invalid_systems.append({"file": p.name, "errors": [f"JSON 解析失败：{e}"]})
                continue
            errs = validate_system_card(card)
            if errs:
                invalid_systems.append({"file": p.name, "errors": errs})
                continue
            title = str(card.get("title") or p.stem).strip()
            iq = compute_system_iq(card.get("system_iq_audit"))
            moments = []
            siq = card.get("system_iq_audit") if isinstance(card.get("system_iq_audit"), dict) else {}
            for m in _as_list(siq.get("collective_dumb_moments")):
                if not isinstance(m, dict):
                    continue
                mm = {
                    "owner": title, "scope": "system", "chapter_no": m.get("chapter_no"),
                    "type": m.get("type", "other"), "type_label": DUMB_TYPES.get(str(m.get("type") or "other"), str(m.get("type") or "other")),
                    "evidence": str(m.get("evidence") or "").strip(), "impact": str(m.get("impact") or "mid").lower(),
                    "why": str(m.get("why") or "").strip(),
                }
                moments.append(mm)
                all_moments.append(mm)
            for x in _as_list(card.get("tactics_matrix")):
                if isinstance(x, dict):
                    tactics_matrix.append({**x, "_system": title})
            for x in _as_list(card.get("escalation_timeline")):
                if isinstance(x, dict):
                    escalation_timeline.append({**x, "_system": title})
            for x in _as_list(card.get("enemy_ladder")):
                if isinstance(x, dict):
                    enemy_ladder.append({**x, "_system": title})
            for x in _as_list(card.get("factions")):
                if isinstance(x, dict):
                    factions.append({**x, "_system": title})
            for x in _as_list(card.get("shared_weaknesses")):
                if str(x).strip():
                    shared_weaknesses.append(str(x).strip())
            systems.append({
                "id": card.get("id") or safe_name(title), "title": title,
                "iq": iq, "dumb_moments": moments,
                "confidence": card.get("confidence", ""),
            })
            learnable.extend(str(x) for x in _as_list(card.get("learnable_techniques")) if str(x).strip())
            do_not_copy.extend(str(x) for x in _as_list(card.get("do_not_copy")) if str(x).strip())
            for q in _as_list(card.get("evidence_quotes")):
                if isinstance(q, dict) and str(q.get("quote") or "").strip():
                    quotes.append({"owner": title, "chapter_no": q.get("chapter_no"), "quote": str(q["quote"]).strip()[:60], "why": str(q.get("why") or "").strip()})

    missing = [n for n in selected_names if n not in seen_cards]
    # 自动信号总览（候选层面）
    auto_signals = []
    for c in candidate_map.values():
        sig = c.get("trope_signals") or {}
        if sig or c.get("hostile_mentions"):
            auto_signals.append({
                "name": c.get("name"), "type_hint": c.get("type_hint"),
                "score": c.get("score"), "title_hits": len(c.get("title_hits") or []),
                "hostile_mentions": c.get("hostile_mentions", 0), "trope_signals": sig,
            })
    auto_signals.sort(key=lambda x: (-(x.get("score") or 0), x.get("name") or ""))

    return {
        "schema_version": "2.1",
        "generated_at": sf.now_bj(),
        "selected_count": len(selected_names),
        "valid_cards": len(enemies),
        "missing": missing,
        "invalid_enemies": invalid_enemies,
        "systems": systems,
        "invalid_systems": invalid_systems,
        "enemies": enemies,
        "all_dumb_moments": sorted(all_moments, key=lambda m: ({"high": 0, "mid": 1, "low": 2}.get(m.get("impact", "mid"), 3), m.get("chapter_no") or 0)),
        "tactics_matrix": tactics_matrix,
        "escalation_timeline": escalation_timeline,
        "enemy_ladder": enemy_ladder,
        "factions": factions,
        "shared_weaknesses": _dedupe(shared_weaknesses),
        "learnable_techniques": _dedupe(learnable),
        "do_not_copy": _dedupe(do_not_copy),
        "quotes": quotes[:60],
        "auto_signals": auto_signals[:20],
        "hostile_chapters": hostile_chapters[:80],
        "summary": {
            "avg_iq": round(sum(e["iq"]["score"] for e in enemies if e["iq"]["score"] is not None) / max(1, len([e for e in enemies if e["iq"]["score"] is not None])), 1) if any(e["iq"]["score"] is not None for e in enemies) else None,
            "risk_counts": dict(Counter(e["iq"]["risk"] for e in enemies)),
            "tiers": dict(Counter(str(e["tier"]) for e in enemies if e.get("tier")).most_common()),
            "types": dict(Counter(str(e["type"]) for e in enemies if e.get("type")).most_common()),
            "endings": dict(Counter(str(e["ending"]) for e in enemies if e.get("ending")).most_common()),
            "methods": dict(Counter(str(m) for e in enemies for m in e.get("methods", [])).most_common()),
            "dumb_types": dict(Counter(m["type_label"] for m in all_moments).most_common()),
            "system_avg_iq": round(sum(s["iq"]["score"] for s in systems if s["iq"]["score"] is not None) / max(1, len([s for s in systems if s["iq"]["score"] is not None])), 1) if any(s["iq"]["score"] is not None for s in systems) else None,
        },
    }


def render_enemy_md(agg: Dict[str, Any]) -> str:
    s = agg["summary"]
    lines = [
        "# 敌方/对手系统报告",
        "",
        f"- 生成时间：{agg['generated_at']}",
        f"- 抽样候选 {agg['selected_count']}；有效单卡 {agg['valid_cards']}；缺失 {len(agg['missing'])}；无效 {len(agg['invalid_enemies'])}；系统卡 {len(agg['systems'])}",
        "- 说明：敌方/对手分析基于文本内证据；“行为智商”是虚构角色决策质量评分，不是现实 IQ。",
        "",
    ]
    if agg["missing"] or agg["invalid_enemies"] or agg["invalid_systems"]:
        lines += ["## 覆盖缺口", ""]
        if agg["missing"]:
            lines.append(f"- 缺失单卡：{', '.join(agg['missing'])}")
        for x in agg["invalid_enemies"]:
            lines.append(f"- 无效单卡 `{x['file']}`：{'；'.join(x['errors'])}")
        for x in agg["invalid_systems"]:
            lines.append(f"- 无效系统卡 `{x['file']}`：{'；'.join(x['errors'])}")
        lines.append("")
    if not agg["enemies"]:
        lines += [
            "尚未读取到有效的敌方单卡。按 `enemies/plan/prompt-enemy.md` 分批读取 `inputs/` 后写入 `enemies/cards/*.json`，再运行 `deep_dive.py enemies aggregate <deep-dive目录> --strict`。",
            "",
        ]
        return "\n".join(lines)

    lines += [
        "## 一、敌方/对手总览",
        "",
        "| 名称 | 类型 | 层级 | 阵营 | 退场方式 | 行为智商 | 等级 | 降智风险 |",
        "|---|---|---|---|---|---:|---|---|",
    ]
    for e in agg["enemies"]:
        lines.append(
            f"| {e['name']} | {e['type']} | {e['tier']} | {e['faction']} | {e['ending']} | "
            f"{e['iq']['score'] if e['iq']['score'] is not None else '—'} | {e['iq']['grade']} | {e['iq']['risk']} |"
        )
    lines += ["", "## 二、单个敌方/对手画像", ""]
    for e in agg["enemies"]:
        lines += [
            f"### {e['name']}（{e['type']} / {e['tier']}）",
            "",
            f"- 行为智商：{e['iq']['score']}（{e['iq']['grade']}），降智风险：{e['iq']['risk']}；强项：{'、'.join(e['iq']['top_strengths']) or '—'}；弱项：{'、'.join(e['iq']['top_weaknesses']) or '—'}",
            f"- 世界诊断：{e['world_diagnosis'] or '—'}",
            f"- 想建立的秩序：{e['desired_order'] or '—'}",
            f"- 成立的不满：{e['valid_grievance'] or '—'}",
            f"- 核心动机：{e['core_motive'] or '—'}；伤口：{e['wound'] or '—'}；恐惧：{e['fear'] or '—'}",
            f"- 资源：{'、'.join(str(x) for x in e['resources']) or '—'}；手段：{'、'.join(str(x) for x in e['methods']) or '—'}；底线：{'、'.join(str(x) for x in e['code']) or '—'}",
            f"- 能力为什么构成威胁：{e['competence'] or '—'}",
            f"- 人味窗口：{e['humanity_window'] or '—'}",
            f"- 与主角镜像：{e['protagonist_mirror'] or '—'}；不可兼容点：{e['irreconcilable_point'] or '—'}",
            f"- 升级逻辑：{e['escalation_logic'] or '—'}；如果赢了：{e['victory_world'] or '—'}；退场：{e['ending'] or '—'}",
            f"- 剧情功能：{e['function_in_plot'] or '—'}",
            f"- 自动信号（线索，不等于结论）：{json.dumps(e['auto_signals'].get('trope_signals', {}), ensure_ascii=False)}",
            "",
        ]
    lines += ["## 三、敌方系统：阵营、阶梯与战法", ""]
    if agg["enemy_ladder"]:
        lines += ["### 敌人阶梯", "", "| 层级 | 敌方 | 章节范围 | 施压方式 | 来源系统卡 |", "|---|---|---|---|---|"]
        for x in agg["enemy_ladder"]:
            lines.append(f"| {x.get('tier', '')} | {'、'.join(str(i) for i in _as_list(x.get('enemies')))} | {x.get('chapter_range', '')} | {x.get('pressure_style', '')} | {x.get('_system', '')} |")
        lines.append("")
    if agg["factions"]:
        lines += ["### 阵营与利益链", "", "| 势力 | 目标 | 资源 | 首领 | 内部矛盾 | 与主角关系 |", "|---|---|---|---|---|---|"]
        for x in agg["factions"]:
            lines.append(f"| {x.get('name', '')} | {x.get('goal', '')} | {'、'.join(str(i) for i in _as_list(x.get('resources')))} | {x.get('led_by', '')} | {x.get('internal_conflict', '')} | {x.get('protagonist_relation', '')} |")
        lines.append("")
    if agg["tactics_matrix"]:
        lines += ["### 战法 → 主角反制", "", "| 敌方战法 | 例子 | 主角反制 | 作者态度 | 来源 |", "|---|---|---|---|---|"]
        for x in agg["tactics_matrix"]:
            lines.append(f"| {x.get('enemy_tactic', '')} | {x.get('example', '')} | {x.get('protagonist_counter', '')} | {x.get('author_attitude', '')} | {x.get('_system', '')} |")
        lines.append("")
    if agg["escalation_timeline"]:
        lines += ["### 威胁升级时间线", "", "| 章节 | 事件 | 敌方动作 | 主角应对 | 来源 |", "|---:|---|---|---|---|"]
        for x in sorted(agg["escalation_timeline"], key=lambda z: z.get("chapter_no") or 0):
            lines.append(f"| {x.get('chapter_no', '')} | {x.get('event', '')} | {x.get('enemy_move', '')} | {x.get('protagonist_response', '')} | {x.get('_system', '')} |")
        lines.append("")
    if agg["shared_weaknesses"]:
        lines += ["### 共同弱点/结构性矛盾", ""] + [f"- {x}" for x in agg["shared_weaknesses"]] + [""]
    if not (agg["enemy_ladder"] or agg["factions"] or agg["tactics_matrix"] or agg["escalation_timeline"] or agg["shared_weaknesses"]):
        lines += ["尚未提供 `enemies/system/*.json` 系统卡；阵营/阶梯/战法矩阵待补。", ""]

    lines += ["## 四、可学习手法", ""]
    lines += [f"- {x}" for x in agg["learnable_techniques"][:25]] or ["- 暂无"]
    lines += ["", "## 五、禁止搬运清单", ""]
    lines += [f"- {x}" for x in agg["do_not_copy"][:25]] or ["- 暂无"]
    lines += ["", "## 六、证据摘录", ""]
    if agg["quotes"]:
        lines += ["| 对象 | 章节 | 摘录 | 证明了什么 |", "|---|---:|---|---|"]
        for q in agg["quotes"][:30]:
            lines.append(f"| {q['owner']} | {q.get('chapter_no', '')} | {q['quote'].replace('|', '/')} | {q['why'].replace('|', '/')} |")
    else:
        lines.append("暂无。")
    lines += [
        "",
        "## 七、人工确认区（写回敌方卡/角色卡前填）",
        "",
        "1. 哪些候选其实是主角方/中立方，需要剔除？",
        "2. 反派的 `valid_grievance` 是否成立？是否被作者简单写成纯恶？",
        "3. 敌方失败是自身逻辑的代价，还是作者强行降智？",
        "4. 哪个反派最像主角的镜像？分岔点在哪？",
        "5. 敌方声线与主角/其他反派能否遮名区分？",
        "",
    ]
    return "\n".join(lines)


def render_iq_md(agg: Dict[str, Any]) -> str:
    lines = [
        "# 敌方/对手行为智商（决策质量）审计报告",
        "",
        f"- 生成时间：{agg['generated_at']}",
        f"- 单卡 {agg['valid_cards']}；系统卡 {len(agg['systems'])}；缺失 {len(agg['missing'])}；无效单卡 {len(agg['invalid_enemies'])}",
        f"- 口径：{IQ_DISCLAIMER}",
        "",
        "## 一、评分规则",
        "",
        "1–5 分：1=明显降智，2=偏弱，3=普通，4=强，5=顶级。加权平均×20=0–100。",
        "风险：high（高影响降智点≥2 或总分<50）；mid（高影响=1 或总分<65）；low（其余）。",
        "",
        "| 维度 | 权重 | 追问 |",
        "|---|---:|---|",
    ]
    for k, v in IQ_DIMS.items():
        lines.append(f"| {v['label']} | {v['weight']:.0%} | {v['question']} |")
    lines += ["", "## 二、单卡行为智商总表", ""]
    if agg["enemies"]:
        lines += ["| 对象 | 分数 | 等级 | 降智风险 | 高影响降智点 | 中影响 | 强项 | 弱项 |", "|---|---:|---|---|---:|---:|---|---|"]
        for e in agg["enemies"]:
            iq = e["iq"]
            lines.append(
                f"| {e['name']} | {iq['score'] if iq['score'] is not None else '—'} | {iq['grade']} | {iq['risk']} | "
                f"{iq['dumb_counts']['high']} | {iq['dumb_counts']['mid']} | {'、'.join(iq['top_strengths']) or '—'} | {'、'.join(iq['top_weaknesses']) or '—'} |"
            )
        lines.append("")
    else:
        lines += ["尚未读取到有效单卡；先完成 `enemies/cards/*.json`。", ""]
    lines += ["## 三、敌方阵营系统行为智商", ""]
    if agg["systems"]:
        lines += ["| 系统 | 分数 | 等级 | 风险 | 降智点 | 强项 | 弱项 |", "|---|---:|---|---|---:|---|---|"]
        for sy in agg["systems"]:
            iq = sy["iq"]
            lines.append(
                f"| {sy['title']} | {iq['score'] if iq['score'] is not None else '—'} | {iq['grade']} | {iq['risk']} | "
                f"{iq['dumb_counts']['total']} | {'、'.join(iq['top_strengths']) or '—'} | {'、'.join(iq['top_weaknesses']) or '—'} |"
            )
        lines.append("")
    else:
        lines += ["尚未提供系统卡；敌方阵营协同/信息共享/长期计划/风控/组织学习待评。", ""]

    lines += ["## 四、降智点清单", ""]
    if agg["all_dumb_moments"]:
        lines += ["| 对象 | 范围 | 章节 | 类型 | 影响 | 证据 | 为什么算降智 |", "|---|---|---:|---|---|---|---|"]
        for m in agg["all_dumb_moments"]:
            lines.append(f"| {m['owner']} | {'阵营' if m['scope'] == 'system' else '个人'} | {m.get('chapter_no', '')} | {m['type_label']} | {m['impact']} | {m['evidence'].replace('|', '/')} | {m['why'].replace('|', '/')} |")
        lines.append("")
    else:
        lines += ["暂无已填降智点。", ""]

    lines += [
        "## 五、自动信号（待审线索，不等于结论）",
        "",
        "自动统计仅来自标题/敌意片段里的套路词，必须人工读上下文；不能凭“没想到/竟然/跪下”直接判降智。",
        "",
    ]
    if agg["auto_signals"]:
        lines += ["| 候选 | 分数 | 标题命中 | 敌意窗口 | 自动信号 |", "|---|---:|---:|---:|---|"]
        for a in agg["auto_signals"]:
            sig = "、".join(f"{k}×{v}" for k, v in (a.get("trope_signals") or {}).items()) or "—"
            lines.append(f"| {a.get('name', '')} | {a.get('score', '')} | {a.get('title_hits', 0)} | {a.get('hostile_mentions', 0)} | {sig} |")
        lines.append("")
    else:
        lines += ["暂无自动信号。", ""]
    lines += [
        "## 六、人工复核 8 问",
        "",
        "1. 他是否知道关键情报却不用？",
        "2. 计划失败时有没有备用方案？",
        "3. 明明能赢时，是否因为解释/炫耀/心软放走主角？",
        "4. 是否忘记自己的资源、人手、权力或规则保护？",
        "5. 是否被同一招骗了两次以上？",
        "6. 失败是自身逻辑的代价，还是作者突然降智？",
        "7. 阵营内部是否信息不共享、抢功甩锅、各有算盘？",
        "8. 去掉“反派”标签后，这个人的行为还成立吗？",
        "",
    ]
    return "\n".join(lines)


def render_enemy_html(agg: Dict[str, Any], include_iq: bool = True) -> str:
    s = agg["summary"]
    def esc(x: Any) -> str:
        return html.escape(str(x if x is not None else ""))

    enemy_rows = "".join(
        f'<tr><td><b>{esc(e["name"])}</b></td><td>{esc(e["type"])}</td><td>{esc(e["tier"])}</td><td>{esc(e["faction"])}</td>'
        f'<td>{esc(e["ending"])}</td><td class="num">{esc(e["iq"]["score"] if e["iq"]["score"] is not None else "—")}</td>'
        f'<td><span class="badge g{esc(e["iq"]["grade"])}">{esc(e["iq"]["grade"])}</span></td>'
        f'<td><span class="risk {esc(e["iq"]["risk"])}">{esc(e["iq"]["risk"])}</span></td></tr>'
        for e in agg["enemies"]
    ) or '<tr><td colspan="8" class="muted">暂无有效单卡</td></tr>'
    profile_cards = "".join(
        f'<div class="profile"><h3>{esc(e["name"])} <span class="tag">{esc(e["type"])}</span> <span class="tag">{esc(e["tier"])}</span></h3>'
        f'<p class="muted">行为智商 {esc(e["iq"]["score"])}（{esc(e["iq"]["grade"])}） · 风险 {esc(e["iq"]["risk"])} · 强项 {esc("、".join(e["iq"]["top_strengths"]) or "—")}</p>'
        f'<div class="kv"><b>世界诊断</b><span>{esc(e["world_diagnosis"] or "—")}</span></div>'
        f'<div class="kv"><b>想建立的秩序</b><span>{esc(e["desired_order"] or "—")}</span></div>'
        f'<div class="kv"><b>成立的不满</b><span>{esc(e["valid_grievance"] or "—")}</span></div>'
        f'<div class="kv"><b>手段</b><span>{esc("、".join(str(x) for x in e["methods"]) or "—")}</span></div>'
        f'<div class="kv"><b>与主角镜像</b><span>{esc(e["protagonist_mirror"] or "—")}</span></div>'
        f'<div class="kv"><b>不可兼容点</b><span>{esc(e["irreconcilable_point"] or "—")}</span></div>'
        f'<div class="kv"><b>升级逻辑</b><span>{esc(e["escalation_logic"] or "—")}</span></div>'
        f'<div class="kv"><b>退场</b><span>{esc(e["ending"] or "—")}</span></div></div>'
        for e in agg["enemies"]
    ) or '<div class="profile"><p class="muted">暂无单卡；先按 prompt-enemy.md 写 cards/*.json。</p></div>'

    def simple_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
        if not rows:
            return '<p class="muted">尚未提供系统卡数据。</p>'
        th = "".join(f"<th>{esc(h)}</th>" for h in headers)
        trs = "".join("<tr>" + "".join(f"<td>{esc(c)}</td>" for c in r) + "</tr>" for r in rows)
        return f"<table><thead><tr>{th}</tr></thead><tbody>{trs}</tbody></table>"

    ladder_rows = [[x.get("tier", ""), "、".join(str(i) for i in _as_list(x.get("enemies"))), x.get("chapter_range", ""), x.get("pressure_style", ""), x.get("_system", "")] for x in agg["enemy_ladder"]]
    faction_rows = [[x.get("name", ""), x.get("goal", ""), "、".join(str(i) for i in _as_list(x.get("resources"))), x.get("led_by", ""), x.get("internal_conflict", ""), x.get("protagonist_relation", "")] for x in agg["factions"]]
    tactic_rows = [[x.get("enemy_tactic", ""), x.get("example", ""), x.get("protagonist_counter", ""), x.get("author_attitude", ""), x.get("_system", "")] for x in agg["tactics_matrix"]]
    timeline_rows = [[x.get("chapter_no", ""), x.get("event", ""), x.get("enemy_move", ""), x.get("protagonist_response", ""), x.get("_system", "")] for x in sorted(agg["escalation_timeline"], key=lambda z: z.get("chapter_no") or 0)]

    iq_rows = "".join(
        f'<tr><td>{esc(e["name"])}</td><td class="num">{esc(e["iq"]["score"] if e["iq"]["score"] is not None else "—")}</td><td>{esc(e["iq"]["grade"])}</td>'
        f'<td><span class="risk {esc(e["iq"]["risk"])}">{esc(e["iq"]["risk"])}</span></td><td class="num">{esc(e["iq"]["dumb_counts"]["high"])}</td><td class="num">{esc(e["iq"]["dumb_counts"]["mid"])}</td>'
        f'<td>{esc("、".join(e["iq"]["top_strengths"]) or "—")}</td><td>{esc("、".join(e["iq"]["top_weaknesses"]) or "—")}</td></tr>'
        for e in agg["enemies"]
    ) or '<tr><td colspan="8" class="muted">暂无有效单卡</td></tr>'
    sys_iq_rows = "".join(
        f'<tr><td>{esc(sy["title"])}</td><td class="num">{esc(sy["iq"]["score"] if sy["iq"]["score"] is not None else "—")}</td><td>{esc(sy["iq"]["grade"])}</td>'
        f'<td><span class="risk {esc(sy["iq"]["risk"])}">{esc(sy["iq"]["risk"])}</span></td><td class="num">{esc(sy["iq"]["dumb_counts"]["total"])}</td>'
        f'<td>{esc("、".join(sy["iq"]["top_strengths"]) or "—")}</td><td>{esc("、".join(sy["iq"]["top_weaknesses"]) or "—")}</td></tr>'
        for sy in agg["systems"]
    ) or '<tr><td colspan="7" class="muted">尚未提供系统卡</td></tr>'
    dumb_rows = "".join(
        f'<tr class="dumb-row" data-impact="{esc(m["impact"])}"><td>{esc(m["owner"])}</td><td>{esc("阵营" if m["scope"] == "system" else "个人")}</td>'
        f'<td>{esc(m.get("chapter_no", ""))}</td><td>{esc(m["type_label"])}</td><td><span class="risk {esc(m["impact"])}">{esc(m["impact"])}</span></td>'
        f'<td>{esc(m["evidence"])}</td><td>{esc(m["why"])}</td></tr>'
        for m in agg["all_dumb_moments"]
    ) or '<tr><td colspan="7" class="muted">暂无降智点</td></tr>'
    auto_rows = "".join(
        f'<tr><td>{esc(a.get("name"))}</td><td class="num">{esc(a.get("score"))}</td><td class="num">{esc(a.get("title_hits"))}</td><td class="num">{esc(a.get("hostile_mentions"))}</td>'
        f'<td>{esc("、".join(f"{k}×{v}" for k, v in (a.get("trope_signals") or {}).items()) or "—")}</td></tr>'
        for a in agg["auto_signals"]
    ) or '<tr><td colspan="5" class="muted">暂无自动信号</td></tr>'
    learnable = "".join(f"<li>{esc(x)}</li>" for x in agg["learnable_techniques"][:25]) or "<li>暂无</li>"
    dont = "".join(f"<li>{esc(x)}</li>" for x in agg["do_not_copy"][:25]) or "<li>暂无</li>"
    weaknesses = "".join(f"<li>{esc(x)}</li>" for x in agg["shared_weaknesses"]) or "<li>暂无</li>"
    quotes = "".join(f"<tr><td>{esc(q['owner'])}</td><td>{esc(q.get('chapter_no', ''))}</td><td>{esc(q['quote'])}</td><td>{esc(q['why'])}</td></tr>" for q in agg["quotes"][:30]) or '<tr><td colspan="4" class="muted">暂无证据摘录</td></tr>'

    tpl = r"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>敌方/对手系统 · 行为智商审计</title>
<style>
:root{--bg:#0b1020;--panel:#151b30;--panel2:#1c2340;--ink:#eef1ff;--muted:#9aa5c8;--line:rgba(255,255,255,.09);--red:#ff6b6b;--amber:#ffb347;--green:#3ddc97;--blue:#7c8cff;}
*{box-sizing:border-box}body{margin:0;font-family:system-ui,"Microsoft YaHei",sans-serif;color:var(--ink);background:radial-gradient(900px 500px at 8% -10%,#2a2458,transparent),radial-gradient(700px 400px at 100% 0,#123b46,transparent),var(--bg);padding:26px}
.wrap{max-width:1240px;margin:0 auto}h1{margin:0 0 6px;font-size:27px}.sub{color:var(--muted);font-size:13px;line-height:1.7;margin-bottom:18px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(165px,1fr));gap:12px;margin-bottom:16px}.card{background:linear-gradient(160deg,var(--panel2),var(--panel));border:1px solid var(--line);border-radius:16px;padding:14px}
.card b{display:block;color:var(--muted);font-size:12px;font-weight:500;margin-bottom:6px}.card span{font-size:22px;font-weight:760}
.panel{background:linear-gradient(160deg,var(--panel2),var(--panel));border:1px solid var(--line);border-radius:18px;padding:16px;margin-bottom:16px;box-shadow:0 12px 34px rgba(0,0,0,.15)}
h2{font-size:18px;margin:0 0 12px}h3{font-size:15px;margin:0 0 6px}.muted{color:var(--muted);font-size:12px;line-height:1.7}
table{width:100%;border-collapse:collapse;font-size:13px}th,td{text-align:left;padding:8px;border-bottom:1px solid var(--line);vertical-align:top}th{color:var(--muted);font-size:12px;font-weight:550;white-space:nowrap}.num{text-align:right;font-variant-numeric:tabular-nums}
.badge{display:inline-block;padding:2px 7px;border-radius:7px;background:#28325c;font-weight:700}.gS{background:#1d5b45;color:#b4ffdf}.gA{background:#244b6b;color:#c2e9ff}.gB{background:#3f3f6a;color:#e2e1ff}.gC{background:#5a4223;color:#ffe0b2}.gD{background:#632d35;color:#ffd0d5}
.risk{display:inline-block;padding:2px 7px;border-radius:999px;font-size:12px;font-weight:650}.risk.high{background:rgba(255,107,107,.18);color:#ffb3b3}.risk.mid{background:rgba(255,179,71,.16);color:#ffd79b}.risk.low{background:rgba(61,220,151,.15);color:#a6f5d1}.risk.unknown{background:#30365a;color:#b9c1e4}
.profile{background:#131a30;border:1px solid var(--line);border-radius:14px;padding:14px;margin-bottom:12px}.tag{font-size:11px;font-weight:500;color:#cfd6ff;background:#252e52;border-radius:999px;padding:2px 8px;margin-left:4px}
.kv{display:grid;grid-template-columns:100px 1fr;gap:8px;font-size:13px;line-height:1.7;padding:3px 0;border-bottom:1px dashed rgba(255,255,255,.06)}.kv b{color:var(--muted);font-weight:500}
.two{display:grid;grid-template-columns:1fr 1fr;gap:14px}@media(max-width:900px){.two{grid-template-columns:1fr}body{padding:16px}}
ul{margin:6px 0 0 18px;padding:0;line-height:1.8;font-size:13px}.filters{display:flex;gap:8px;flex-wrap:wrap;margin:8px 0 10px}.filters button{background:#222b4c;color:#dfe5ff;border:1px solid var(--line);border-radius:999px;padding:6px 12px;cursor:pointer;font-size:12px}.filters button.active{background:#5866e8;border-color:#5866e8;color:#fff}
.notice{border-left:3px solid var(--amber);padding:9px 12px;background:rgba(255,179,71,.08);border-radius:8px;color:#ffe2b0;font-size:12px;line-height:1.7;margin:10px 0}.foot{color:var(--muted);font-size:12px;margin-top:16px}
</style></head><body><div class="wrap">
<h1>🗡️ 敌方/对手系统 · 行为智商审计</h1>
<div class="sub"><a href="../index.html" style="color:#7c4a2d">🏠 项目总览</a> · <a href="../world/world-map.html" style="color:#7c4a2d">🗺️ 世界地图</a> · <a href="../martial/martial-map.html" style="color:#7c4a2d">🥋 武学体系</a></div>
<div class="sub">生成时间 __GEN__ · 抽样候选 __SEL__ · 有效单卡 __VALID__ · 缺失 __MISS__ · 无效 __INVALID__ · 系统卡 __SYS__</div>
<div class="grid">
<div class="card"><b>🗡️ 敌方单卡</b><span>__VALID__ / __SEL__</span></div>
<div class="card"><b>🏯 敌方系统卡</b><span>__SYS__</span></div>
<div class="card"><b>🧠 平均行为智商</b><span>__AVG__</span></div>
<div class="card"><b>⚠️ 高降智风险</b><span>__HIGH__</span></div>
<div class="card"><b>🕳️ 降智点</b><span>__MOMENTS__</span></div>
</div>
<div class="notice">⚠️ “行为智商”是文本内决策质量评分（1–5 维度折算 0–100），不是现实 IQ 测验；低分只说明作者可能把对手写降智了。可理解不等于可原谅。</div>
<div class="panel"><h2>🧾 敌方/对手总览</h2><table><thead><tr><th>名称</th><th>类型</th><th>层级</th><th>阵营</th><th>退场方式</th><th>行为智商</th><th>等级</th><th>降智风险</th></tr></thead><tbody>__ENEMY_ROWS__</tbody></table></div>
<div class="panel"><h2>🃏 单个敌方画像</h2>__PROFILES__</div>
<div class="two">
<div class="panel"><h2>🪜 敌人阶梯</h2>__LADDER__</div>
<div class="panel"><h2>🏯 阵营与利益链</h2>__FACTIONS__</div>
</div>
<div class="panel"><h2>⚔️ 战法 → 主角反制</h2>__TACTICS__</div>
<div class="panel"><h2>📈 威胁升级时间线</h2>__TIMELINE__</div>
<div class="two">
<div class="panel"><h2>🧩 共同弱点/结构性矛盾</h2><ul>__WEAK__</ul></div>
<div class="panel"><h2>📚 可学习手法</h2><ul>__LEARN__</ul></div>
</div>
<div class="panel"><h2>🚫 禁止搬运清单</h2><ul>__DONT__</ul></div>
<div class="panel" id="iq"><h2>🧠 行为智商/决策质量</h2>
<div class="two">
<div><h3>单卡评分</h3><table><thead><tr><th>对象</th><th>分数</th><th>等级</th><th>风险</th><th>高影响</th><th>中影响</th><th>强项</th><th>弱项</th></tr></thead><tbody>__IQ_ROWS__</tbody></table></div>
<div><h3>敌方阵营评分</h3><table><thead><tr><th>系统</th><th>分数</th><th>等级</th><th>风险</th><th>降智点</th><th>强项</th><th>弱项</th></tr></thead><tbody>__SYS_IQ_ROWS__</tbody></table></div>
</div>
<h3 style="margin-top:16px">降智点清单</h3>
<div class="filters"><button class="active" data-f="all">全部</button><button data-f="high">只看高影响</button><button data-f="mid">只看中影响</button><button data-f="low">只看低影响</button></div>
<table id="dumbTable"><thead><tr><th>对象</th><th>范围</th><th>章节</th><th>类型</th><th>影响</th><th>证据</th><th>为什么算降智</th></tr></thead><tbody>__DUMB_ROWS__</tbody></table>
<h3 style="margin-top:16px">自动信号（待审线索，不等于结论）</h3>
<table><thead><tr><th>候选</th><th>分数</th><th>标题命中</th><th>敌意窗口</th><th>自动信号</th></tr></thead><tbody>__AUTO_ROWS__</tbody></table>
</div>
<div class="panel"><h2>🔎 证据摘录</h2><table><thead><tr><th>对象</th><th>章节</th><th>摘录</th><th>证明了什么</th></tr></thead><tbody>__QUOTES__</tbody></table></div>
<div class="foot">novel-style-forge · enemy_audit v2.1 · 数据在 enemy-system.json / iq-report.json</div>
</div>
<script>
document.querySelectorAll('.filters button').forEach(btn=>{btn.addEventListener('click',()=>{document.querySelectorAll('.filters button').forEach(b=>b.classList.remove('active'));btn.classList.add('active');const f=btn.dataset.f;document.querySelectorAll('#dumbTable .dumb-row').forEach(tr=>{tr.style.display=(f==='all'||tr.dataset.impact===f)?'':'none';});});});
</script></body></html>"""
    html_out = (tpl
        .replace("__GEN__", esc(agg["generated_at"]))
        .replace("__SEL__", str(agg["selected_count"]))
        .replace("__VALID__", str(agg["valid_cards"]))
        .replace("__MISS__", str(len(agg["missing"])))
        .replace("__INVALID__", str(len(agg["invalid_enemies"])))
        .replace("__SYS__", str(len(agg["systems"])))
        .replace("__AVG__", str(s.get("avg_iq") if s.get("avg_iq") is not None else "—"))
        .replace("__HIGH__", str(s.get("risk_counts", {}).get("high", 0)))
        .replace("__MOMENTS__", str(len(agg["all_dumb_moments"])))
        .replace("__ENEMY_ROWS__", enemy_rows)
        .replace("__PROFILES__", profile_cards)
        .replace("__LADDER__", simple_table(["层级", "敌方", "章节范围", "施压方式", "来源"], ladder_rows))
        .replace("__FACTIONS__", simple_table(["势力", "目标", "资源", "首领", "内部矛盾", "与主角关系"], faction_rows))
        .replace("__TACTICS__", simple_table(["敌方战法", "例子", "主角反制", "作者态度", "来源"], tactic_rows))
        .replace("__TIMELINE__", simple_table(["章节", "事件", "敌方动作", "主角应对", "来源"], timeline_rows))
        .replace("__WEAK__", weaknesses)
        .replace("__LEARN__", learnable)
        .replace("__DONT__", dont)
        .replace("__IQ_ROWS__", iq_rows)
        .replace("__SYS_IQ_ROWS__", sys_iq_rows)
        .replace("__DUMB_ROWS__", dumb_rows)
        .replace("__AUTO_ROWS__", auto_rows)
        .replace("__QUOTES__", quotes))
    return html_out


def render_iq_html(agg: Dict[str, Any]) -> str:
    def esc(x: Any) -> str:
        return html.escape(str(x if x is not None else ""))

    s = agg.get("summary") or {}
    iq_rows = "".join(
        f'<tr><td>{esc(e["name"])}</td><td class="num">{esc(e["iq"]["score"] if e["iq"]["score"] is not None else "—")}</td>'
        f'<td><span class="grade">{esc(e["iq"]["grade"])}</span></td><td><span class="risk {esc(e["iq"]["risk"])}">{esc(e["iq"]["risk"])}</span></td>'
        f'<td class="num">{e["iq"]["dumb_counts"]["high"]}</td><td class="num">{e["iq"]["dumb_counts"]["mid"]}</td>'
        f'<td>{esc("、".join(e["iq"]["top_strengths"]) or "—")}</td><td>{esc("、".join(e["iq"]["top_weaknesses"]) or "—")}</td></tr>'
        for e in agg["enemies"]
    ) or '<tr><td colspan="8" class="muted">暂无有效单卡</td></tr>'
    sys_rows = "".join(
        f'<tr><td>{esc(sy["title"])}</td><td class="num">{esc(sy["iq"]["score"] if sy["iq"]["score"] is not None else "—")}</td>'
        f'<td><span class="grade">{esc(sy["iq"]["grade"])}</span></td><td><span class="risk {esc(sy["iq"]["risk"])}">{esc(sy["iq"]["risk"])}</span></td>'
        f'<td class="num">{sy["iq"]["dumb_counts"]["total"]}</td><td>{esc("、".join(sy["iq"]["top_strengths"]) or "—")}</td>'
        f'<td>{esc("、".join(sy["iq"]["top_weaknesses"]) or "—")}</td></tr>'
        for sy in agg["systems"]
    ) or '<tr><td colspan="7" class="muted">尚未提供系统卡</td></tr>'
    dumb_rows = "".join(
        f'<tr class="dumb-row" data-impact="{esc(m["impact"])}"><td>{esc(m["owner"])}</td><td>{esc("阵营" if m["scope"] == "system" else "个人")}</td>'
        f'<td class="num">{esc(m.get("chapter_no", ""))}</td><td>{esc(m["type_label"])}</td>'
        f'<td><span class="risk {esc(m["impact"])}">{esc(m["impact"])}</span></td><td>{esc(m["evidence"])}</td><td>{esc(m["why"])}</td></tr>'
        for m in agg["all_dumb_moments"]
    ) or '<tr><td colspan="7" class="muted">暂无已记录的降智点；待审自动信号不等于降智</td></tr>'
    auto_rows = "".join(
        f'<tr><td>{esc(a.get("name", ""))}</td><td class="num">{esc(a.get("score", ""))}</td>'
        f'<td class="num">{esc(a.get("title_hits", 0))}</td><td class="num">{esc(a.get("hostile_mentions", 0))}</td>'
        f'<td>{esc("、".join(f"{k}×{v}" for k, v in (a.get("trope_signals") or {}).items()) or "—")}</td></tr>'
        for a in agg["auto_signals"][:30]
    ) or '<tr><td colspan="5" class="muted">暂无自动信号</td></tr>'
    avg = s.get("avg_iq")
    risk = s.get("risk_counts") or {}
    page = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>敌方/对手行为智商审计</title>
<style>
:root{{--bg:#0f1117;--card:#181b24;--line:#2a2f3d;--fg:#e8ebf2;--muted:#9aa3b5;--accent:#7aa2ff;--high:#ff6b6b;--mid:#ffb454;--low:#4cd4a0;--ok:#7aa2ff}}
*{{box-sizing:border-box}}body{{margin:0;background:radial-gradient(1000px 500px at 85% -5%,#1d2640 0,transparent 60%),var(--bg);color:var(--fg);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;line-height:1.65}}
.wrap{{max-width:1200px;margin:0 auto;padding:28px 18px 56px}}
h1{{font-size:clamp(22px,3vw,32px);margin:0 0 6px}}h2{{font-size:17px;margin:0 0 12px}}h3{{font-size:14px;margin:0 0 8px;color:var(--muted)}}
.sub{{color:var(--muted);font-size:13px;margin-bottom:16px}}
.metrics{{display:flex;flex-wrap:wrap;gap:10px;margin:14px 0}}.metric{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:10px 14px;min-width:130px}}
.metric b{{display:block;font-size:22px;color:var(--accent)}}.metric span{{color:var(--muted);font-size:12px}}
.panel{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px;margin:14px 0}}
.note{{color:var(--muted);font-size:12.5px;background:rgba(122,162,255,.08);border-left:3px solid var(--accent);padding:10px 12px;border-radius:8px;margin:10px 0}}
table{{width:100%;border-collapse:collapse;font-size:13px}}th,td{{padding:8px 9px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}}
th{{color:var(--muted);font-weight:600;white-space:nowrap}}td.num{{font-variant-numeric:tabular-nums;text-align:right;white-space:nowrap}}
.grade{{display:inline-block;min-width:20px;text-align:center;font-weight:700;color:var(--accent)}}
.risk{{display:inline-block;padding:1px 8px;border-radius:999px;font-size:12px;font-weight:600}}
.risk.high{{background:rgba(255,107,107,.16);color:var(--high)}}.risk.mid{{background:rgba(255,180,84,.16);color:var(--mid)}}.risk.low{{background:rgba(76,212,160,.15);color:var(--low)}}.risk.unknown{{background:rgba(154,163,181,.16);color:var(--muted)}}
.filters{{display:flex;flex-wrap:wrap;gap:8px;margin:8px 0 10px}}.filters button{{background:#202433;color:var(--fg);border:1px solid var(--line);border-radius:999px;padding:5px 12px;font-size:12px;cursor:pointer}}
.filters button.active{{background:rgba(122,162,255,.2);border-color:var(--accent);color:#cfe0ff}}
.foot{{color:var(--muted);font-size:12px;margin-top:22px;text-align:center}}
.scroll{{overflow-x:auto}}ol{{margin:0;padding-left:20px;color:#cfd5e3;font-size:13px}}
@media (max-width:760px){{th,td{{padding:7px 6px;font-size:12px}}}}
</style></head><body><div class="wrap">
<h1>🧠 敌方/对手行为智商审计</h1>
<div class="sub"><a href="../index.html" style="color:#7c4a2d">🏠 项目总览</a> · <a href="../world/world-map.html" style="color:#7c4a2d">🗺️ 世界地图</a> · <a href="../martial/martial-map.html" style="color:#7c4a2d">🥋 武学体系</a></div>
<div class="sub">生成时间：{esc(agg["generated_at"])} · 单卡 {agg["valid_cards"]}/{agg["selected_count"]} · 系统卡 {len(agg["systems"])} · 缺失 {len(agg["missing"])} · 无效 {len(agg["invalid_enemies"])}</div>
<div class="note">{esc(IQ_DISCLAIMER)}</div>
<div class="metrics">
<div class="metric"><b>{avg if avg is not None else "—"}</b><span>平均行为智商分（0–100）</span></div>
<div class="metric"><b>{len(agg["enemies"])}</b><span>有效单卡</span></div>
<div class="metric"><b>{risk.get("high", 0)}</b><span>高风险降智对象</span></div>
<div class="metric"><b>{risk.get("mid", 0)}</b><span>中风险降智对象</span></div>
<div class="metric"><b>{len(agg["all_dumb_moments"])}</b><span>已记录降智点</span></div>
</div>
<div class="panel"><h2>📊 单卡评分</h2><div class="scroll"><table><thead><tr><th>对象</th><th>分数</th><th>等级</th><th>风险</th><th>高影响</th><th>中影响</th><th>强项</th><th>弱项</th></tr></thead><tbody>{iq_rows}</tbody></table></div></div>
<div class="panel"><h2>🏛️ 敌方阵营系统评分</h2><div class="scroll"><table><thead><tr><th>系统</th><th>分数</th><th>等级</th><th>风险</th><th>降智点</th><th>强项</th><th>弱项</th></tr></thead><tbody>{sys_rows}</tbody></table></div></div>
<div class="panel"><h2>⚠️ 降智点清单</h2>
<div class="filters"><button class="active" data-f="all">全部</button><button data-f="high">只看高影响</button><button data-f="mid">只看中影响</button><button data-f="low">只看低影响</button></div>
<div class="scroll"><table id="dumbTable"><thead><tr><th>对象</th><th>范围</th><th>章节</th><th>类型</th><th>影响</th><th>证据</th><th>为什么算降智</th></tr></thead><tbody>{dumb_rows}</tbody></table></div></div>
<div class="panel"><h2>📡 自动信号（待审线索，不等于结论）</h2>
<div class="note">“没想到/竟然/跪下”等词只说明剧情里出现了反杀或打脸，不等于反派降智；必须回到原文核对信息、资源和决策链。</div>
<div class="scroll"><table><thead><tr><th>候选</th><th>分数</th><th>标题命中</th><th>敌意窗口</th><th>自动信号</th></tr></thead><tbody>{auto_rows}</tbody></table></div></div>
<div class="panel"><h2>🧪 人工复核 8 问</h2><ol>
<li>他是否知道关键情报却不用？</li><li>计划失败时有没有备用方案？</li><li>明明能赢时，是否因为解释/炫耀/心软放走主角？</li><li>是否忘记自己的资源、人手、权力或规则保护？</li><li>是否被同一招骗了两次以上？</li><li>失败是自身逻辑的代价，还是作者突然降智？</li><li>阵营内部是否信息不共享、抢功甩锅、各有算盘？</li><li>去掉“反派”标签后，这个人的行为还成立吗？</li>
</ol></div>
<div class="foot">novel-style-forge · enemy_audit · 数据在 iq-report.json / enemy-system.json</div>
</div>
<script>
document.querySelectorAll('.filters button').forEach(btn=>{{btn.addEventListener('click',()=>{{
document.querySelectorAll('.filters button').forEach(b=>b.classList.remove('active'));btn.classList.add('active');
const f=btn.dataset.f;document.querySelectorAll('#dumbTable .dumb-row').forEach(tr=>{{tr.style.display=(f==='all'||tr.dataset.impact===f)?'':'none';}});
}});}});
</script></body></html>"""
    return page


def write_outputs(agg: Dict[str, Any], edir: Path, write_system: bool = True, write_iq: bool = True) -> None:
    edir.mkdir(parents=True, exist_ok=True)
    if write_system:
        (edir / "enemy-system.json").write_text(json.dumps(agg, ensure_ascii=False, indent=2), encoding="utf-8")
        (edir / "enemy-system.md").write_text(render_enemy_md(agg), encoding="utf-8")
        (edir / "enemy-system.html").write_text(render_enemy_html(agg), encoding="utf-8")
    if write_iq:
        (edir / "iq-report.json").write_text(json.dumps({
            "generated_at": agg["generated_at"],
            "disclaimer": IQ_DISCLAIMER,
            "rubric": IQ_RUBRIC,
            "enemies": [{"name": e["name"], "iq": e["iq"], "dumb_moments": e["dumb_moments"], "auto_signals": e["auto_signals"]} for e in agg["enemies"]],
            "systems": [{"title": sy["title"], "iq": sy["iq"], "dumb_moments": sy["dumb_moments"]} for sy in agg["systems"]],
            "all_dumb_moments": agg["all_dumb_moments"],
            "auto_signals": agg["auto_signals"],
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        (edir / "iq-report.md").write_text(render_iq_md(agg), encoding="utf-8")
        (edir / "iq-report.html").write_text(render_iq_html(agg), encoding="utf-8")


def _write_v2_side_outputs(agg: Dict[str, Any], deep_dir: Path, edir: Path) -> None:
    """v3.12：写敌方阶梯、关系图、决策事件账本与证据审计。"""
    try:
        ladder_md, relations = ed.build_ladder_and_relations(deep_dir, agg)
        (edir / "ladder.md").write_text(ladder_md, encoding="utf-8")
        rel_obj = {
            "schema_version": "3.0", "generated_at": agg.get("generated_at"),
            "relations": relations.get("relations") or [],
            "allies": relations.get("allies") or [],
        }
        du.write_json(edir / "relations.json", rel_obj)
        # 收集卡片内 decision_episodes，并做 quote<=30 / 原文子串审计
        src_path = du.project_source_path(deep_dir)
        source_text = ""
        if src_path:
            try:
                _f, _chs = bs.load_book([str(src_path)])
                source_text = "\n".join(c.get("text") or "" for c in _chs)
            except Exception:
                source_text = ""
        episodes = []
        audit = {"checked": 0, "valid": 0, "invalid": 0, "too_long": 0, "items": []}
        for p in sorted((edir / "cards").glob("*.json")):
            obj = du.load_json(p)
            for ep in obj.get("decision_episodes") or []:
                if isinstance(ep, dict):
                    episodes.append({"actor": obj.get("name") or p.stem, **ep})
                    for ev in ep.get("evidence") or []:
                        if not isinstance(ev, dict):
                            continue
                        q = str(ev.get("quote") or "")
                        audit["checked"] += 1
                        if len(q) > 30:
                            audit["too_long"] += 1
                            audit["invalid"] += 1
                            audit["items"].append({"file": p.name, "quote": q, "problem": "quote>30字"})
                        elif source_text and not du.quote_in_source(q, source_text):
                            audit["invalid"] += 1
                            audit["items"].append({"file": p.name, "quote": q, "problem": "非原文子串"})
                        else:
                            audit["valid"] += 1
            for ev in obj.get("evidence_quotes") or []:
                if not isinstance(ev, dict):
                    continue
                q = str(ev.get("quote") or "")
                audit["checked"] += 1
                if len(q) > 30:
                    audit["too_long"] += 1
                    audit["invalid"] += 1
                    audit["items"].append({"file": p.name, "quote": q, "problem": "quote>30字"})
                elif source_text and not du.quote_in_source(q, source_text):
                    audit["invalid"] += 1
                    audit["items"].append({"file": p.name, "quote": q, "problem": "非原文子串"})
                else:
                    audit["valid"] += 1
        du.write_json(edir / "decision-episodes.json", {
            "schema_version": "3.0", "generated_at": agg.get("generated_at"),
            "note": "决策事件账本：每条评分 ≥4 或 ≤2 必须至少有一条决策事件或 evidence_insufficient=true。",
            "episodes": episodes,
            "evidence_audit": audit,
        })
    except Exception as e:
        safe_console(f"[warn] 写 v2 侧输出失败：{e}")


def cmd_aggregate(args: argparse.Namespace) -> int:
    deep_dir = Path(args.dir).expanduser().resolve()
    edir = _enemies_dir(deep_dir)
    if not edir.exists():
        safe_console(f"错误：找不到敌方目录: {edir}")
        return 1
    agg = collect_enemies(deep_dir)
    write_outputs(agg, edir)
    _write_v2_side_outputs(agg, deep_dir, edir)
    safe_console(f"[OK] 敌方系统已聚合：{edir / 'enemy-system.html'} / .md / .json")
    safe_console(f"[OK] 敌方阶梯/关系/决策事件账本：{edir / 'ladder.md'} / relations.json / decision-episodes.json")
    safe_console(f"单卡 {agg['valid_cards']}/{agg['selected_count']} | 缺失 {len(agg['missing'])} | 无效 {len(agg['invalid_enemies'])} | 系统卡 {len(agg['systems'])}")
    if agg["summary"].get("avg_iq") is not None:
        safe_console(f"平均行为智商分 {agg['summary']['avg_iq']} | 风险分布 {agg['summary'].get('risk_counts')}")
    if args.strict and (not agg["valid_cards"] or agg["missing"] or agg["invalid_enemies"] or agg["invalid_systems"]):
        return 2
    return 0


def cmd_query(args: argparse.Namespace) -> int:
    return ed.run_query(args)


def cmd_check(args: argparse.Namespace) -> int:
    return ed.run_check(args)


def cmd_iq(args: argparse.Namespace) -> int:
    deep_dir = Path(args.dir).expanduser().resolve()
    edir = _enemies_dir(deep_dir)
    if not edir.exists():
        safe_console(f"错误：找不到敌方目录: {edir}")
        return 1
    agg = collect_enemies(deep_dir)
    write_outputs(agg, edir, write_system=False, write_iq=True)
    safe_console(f"[OK] 行为智商报告已生成：{edir / 'iq-report.html'} / .md / .json")
    safe_console(f"单卡 {agg['valid_cards']} | 系统卡 {len(agg['systems'])} | 降智点 {len(agg['all_dumb_moments'])}")
    if args.strict and (not agg["valid_cards"] or agg["missing"] or agg["invalid_enemies"] or agg["invalid_systems"]):
        return 2
    return 0


# ---------------------------------------------------------------------------
# 子命令注册（由 deep_dive.py 调用）
# ---------------------------------------------------------------------------

def add_enemies_subparser(enemies_parser: argparse.ArgumentParser) -> None:
    es = enemies_parser.add_subparsers(dest="enemy_command", required=True)

    ps = es.add_parser("scan", help="扫描敌方/对抗候选（v2 多信号，输出候选/盟友/拒绝原因）")
    ps.add_argument("source", help="对标文件或目录")
    ps.add_argument("--book-map", required=True, help="book_scan.py 生成的 book-map.json")
    ps.add_argument("--out", required=True, help="deep-dive 输出目录")
    ps.add_argument("--names", default="", help="手动追加/指定候选名（逗号分隔）")
    ps.add_argument("--exclude", default="", help="排除误报名（逗号分隔，如主角名）")
    ps.add_argument("--protagonist", default="", help="手动指定主角/别名（逗号分隔；默认自动取 characters 最高频）")
    ps.add_argument("--max-candidates", type=int, default=30)
    ps.set_defaults(enemy_func=cmd_scan)

    pp = es.add_parser("prepare", help="生成敌方 v2 取证包：阶段证据、决策事件候选、子模板与提示词")
    pp.add_argument("source", help="对标文件或目录")
    pp.add_argument("--book-map", required=True, help="book_scan.py 生成的 book-map.json")
    pp.add_argument("--out", required=True, help="deep-dive 输出目录")
    pp.add_argument("--count", type=int, default=8, help="本次取证候选数（默认 8）")
    pp.add_argument("--names", default="", help="手动指定候选名（逗号分隔；会覆盖自动排序）")
    pp.add_argument("--exclude", default="", help="排除误报名（逗号分隔）")
    pp.add_argument("--protagonist", default="", help="手动指定主角/别名（逗号分隔）")
    pp.set_defaults(enemy_func=cmd_prepare)

    pa = es.add_parser("aggregate", help="聚合敌方单卡/系统卡，输出敌方系统、行为智商、阶梯/关系/决策事件")
    pa.add_argument("dir", help="deep-dive 输出目录")
    pa.add_argument("--strict", action="store_true", help="有缺失/无效/无有效卡时返回 2")
    pa.set_defaults(enemy_func=cmd_aggregate)

    pi = es.add_parser("iq", help="只重算行为智商/决策质量报告")
    pi.add_argument("dir", help="deep-dive 输出目录")
    pi.add_argument("--strict", action="store_true", help="有缺失/无效/无有效卡时返回 2")
    pi.set_defaults(enemy_func=cmd_iq)

    pq = es.add_parser("query", help="按章节/对象查询敌方可用信息（写前）")
    pq.add_argument("dir", help="deep-dive 输出目录")
    pq.add_argument("--chapter", type=int, default=None)
    pq.add_argument("--actor", default="")
    pq.add_argument("--json", action="store_true")
    pq.set_defaults(enemy_func=cmd_query)

    pc = es.add_parser("check", help="检查试稿中的敌方章节区间/信息集线索（写后）")
    pc.add_argument("dir", help="deep-dive 输出目录")
    pc.add_argument("--draft", required=True, help="试稿 txt/md")
    pc.add_argument("--chapter", type=int, default=None, help="试稿所在章节号")
    pc.add_argument("--strict", action="store_true", help="有 warn 返回 2")
    pc.add_argument("--json", action="store_true")
    pc.set_defaults(enemy_func=cmd_check)


def dispatch_enemies(args: argparse.Namespace) -> int:
    fn = getattr(args, "enemy_func", None)
    if fn is None:
        safe_console("错误：请使用 enemies 的子命令 scan / prepare / aggregate / iq")
        return 1
    return int(fn(args) or 0)