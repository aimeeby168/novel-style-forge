#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Evidence Pack v1.0（novel-style-forge P0）

把候选/能力单元的原始片段整理为“有优先级、有预算、可追溯”的证据包：
- evidence_role: decision / dialogue / inner / narration / cooccurrence
- 预算：每候选/单元最多 max_items 条、max_chars 字符
- forbidden_inferences: 固定禁止推断护栏，写卡/LLM 复核前必须带上的话
只做证据排序与裁剪，不替代原文，不产生任何自动定论。
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Sequence

VERSION = "1.0"
SCHEMA = "novel-style-forge/evidence-pack@1"
TZ = timezone(timedelta(hours=8))


def now_bj() -> str:
    return datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S")


FORBIDDEN_INFERENCES: List[str] = [
    "禁止把泛称/职位/地名/阵法名当实体或人物（如“长老、偷袭、一座宝塔”）。",
    "禁止仅凭一次共现/一次冲突片段推断敌对关系；必须看方向、阶段与支援信号。",
    "禁止把作者旁白或叙述者评价当作角色当时已知的信息；信息集只认角色明说/亲眼见到/被告知。",
    "禁止把“打脸爽点/节奏功能”等同于角色降智；降智必须过信息集→约束→类型功能三问。",
    "禁止把自动分类、置信度或词表命中当作原文定论；结论必须带章节与≤30字原文短证。",
    "禁止无证据补写代价、冷却、反噬、限制、门槛；缺失字段统一写“原文未提及”，推断写“编辑推测”。",
    "禁止用单一静态标签覆盖亦敌亦友/先敌后友/中后期转敌；关系按阶段曲线表达。",
]

_ROLE_PRIORITY = {"decision": 5, "dialogue": 4, "inner": 3, "narration": 2, "cooccurrence": 1}
_ROLE_LABEL = {"decision": "直接动作/决定", "dialogue": "对白", "inner": "内心独白", "narration": "旁白/叙述", "cooccurrence": "共现线索"}

_DECISION_RE = re.compile(
    r"决定|下令|命令|吩咐|传令|部署|埋伏|设局|布局|召集|撤退|逃走|逃离|投靠|背叛|结盟|交易|交换|威胁|逼问|逼宫|"
    r"抢先|率先|主动|拒绝|答应|同意|提出|选择|派.{0,8}(?:去|往|前往|前来)|传唤|召见|追杀令|悬赏|通缉"
)
_DIALOGUE_RE = re.compile(r"[“”\"「」『』]|(?:说道|问道|喝道|笑道|怒吼|沉声|冷声|传音|开口)[：:，,]")
_INNER_RE = re.compile(r"心想|心中|暗道|暗想|思忖|琢磨|意识到|明白过来|才知道|疑惑|震惊|后悔|暗自|心里")


def classify_role(text: str, meta: Dict[str, Any] | None = None) -> str:
    """给单条证据打认知/叙事角色；显式 meta.evidence_role 优先。"""
    meta = meta or {}
    explicit = str(meta.get("evidence_role") or "").strip()
    if explicit in _ROLE_PRIORITY:
        return explicit
    t = str(text or "").strip()
    if not t:
        return "cooccurrence"
    if meta.get("polarity") == "cooccurrence":
        return "cooccurrence"
    if _DECISION_RE.search(t):
        return "decision"
    if _DIALOGUE_RE.search(t):
        return "dialogue"
    if _INNER_RE.search(t):
        return "inner"
    if str(meta.get("polarity") or "") in ("hostile_generic", "title_only"):
        return "narration"
    return "narration"


def _cap(text: Any, limit: int) -> str:
    s = str(text or "").replace("\r", " ").replace("\n", " ").strip()
    return s if len(s) <= limit else s[: max(1, limit - 1)] + "…"


def normalize_item(raw: Dict[str, Any], idx: int = 0) -> Dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    snippet = str(raw.get("snippet") or raw.get("situation") or raw.get("text") or "").strip()
    quote = str(raw.get("quote") or "").strip()
    if not snippet and not quote:
        return None
    if not quote:
        quote = _cap(snippet, 30)
    if len(quote) > 30:
        quote = quote[:30]
    meta = {k: raw.get(k) for k in ("evidence_role", "polarity", "matched", "hostile", "source", "field") if raw.get(k) is not None}
    role = classify_role(snippet or quote, meta)
    ch = raw.get("chapter_no", raw.get("chapter", raw.get("first_chapter")))
    try:
        ch_int = int(ch) if ch not in (None, "", "—") else 0
    except Exception:
        ch_int = 0
    return {
        "idx": idx,
        "chapter": ch_int,
        "title": _cap(raw.get("title") or "", 40),
        "quote": quote,
        "snippet": _cap(snippet or quote, 180),
        "evidence_role": role,
        "role_label": _ROLE_LABEL.get(role, role),
        "priority": _ROLE_PRIORITY.get(role, 1),
        "polarity": raw.get("polarity") or "",
        "matched": _cap(raw.get("matched") or "", 30),
        "field": raw.get("field") or "",
        "source": raw.get("source") or "",
        "raw_kind": raw.get("raw_kind") or "",
    }


def build_pack(items: Iterable[Dict[str, Any]], *, max_items: int = 12, max_chars: int = 2500,
               subject: str = "") -> Dict[str, Any]:
    """按 evidence_role 优先级排序并做条数/字符预算裁剪。"""
    norm: List[Dict[str, Any]] = []
    seen = set()
    for i, it in enumerate(items or [], 1):
        n = normalize_item(it, i)
        if not n:
            continue
        key = (n["chapter"], n["quote"], n["snippet"][:60])
        if key in seen:
            continue
        seen.add(key)
        norm.append(n)
    norm.sort(key=lambda x: (-x["priority"], x["chapter"] or 10 ** 9, x["idx"]))
    kept: List[Dict[str, Any]] = []
    used_chars = 0
    used_items = 0
    for n in norm:
        if len(kept) >= max(1, int(max_items)):
            break
        add_chars = len(n["snippet"]) + len(n["quote"]) + 24
        if kept and used_chars + add_chars > max_chars:
            break
        kept.append(n)
        used_chars += add_chars
        used_items += 1
    role_counts: Dict[str, int] = {}
    for n in kept:
        role_counts[n["evidence_role"]] = role_counts.get(n["evidence_role"], 0) + 1
    return {
        "schema": SCHEMA,
        "version": VERSION,
        "generated_at": now_bj(),
        "subject": subject,
        "budget": {"max_items": int(max_items), "max_chars": int(max_chars),
                   "used_items": used_items, "used_chars": used_chars},
        "role_counts": role_counts,
        "evidence": [{k: v for k, v in n.items() if k not in ("idx",)} for n in kept],
        "forbidden_inferences": list(FORBIDDEN_INFERENCES),
    }


def forbidden_markdown(title: str = "禁止推断（硬护栏）") -> str:
    return "\n".join([f"## {title}", ""] + [f"- {x}" for x in FORBIDDEN_INFERENCES])


def render_markdown(pack: Dict[str, Any], heading: str = "证据包（Evidence Pack）") -> str:
    b = pack.get("budget") or {}
    L = [f"# {heading}" + (f" · {pack.get('subject')}" if pack.get("subject") else ""), "",
         f"- 生成时间：{pack.get('generated_at')}；条数 {b.get('used_items', 0)}/{b.get('max_items')}；"
         f"字符预算 {b.get('used_chars', 0)}/{b.get('max_chars')}",
         f"- 角色分布：{pack.get('role_counts') or '—'}",
         "- 说明：按 直接动作/决定 > 对白 > 内心独白 > 旁白 > 共现线索 排序；只做裁剪，不代替原文。", ""]
    if not pack.get("evidence"):
        L += ["- （无可用证据片段）", ""]
        return "\n".join(L + ["", forbidden_markdown()])
    for role in ("decision", "dialogue", "inner", "narration", "cooccurrence"):
        rows = [e for e in pack.get("evidence") or [] if e.get("evidence_role") == role]
        if not rows:
            continue
        L += [f"## {_ROLE_LABEL.get(role, role)}（{len(rows)} 条）", ""]
        for e in rows:
            ch = f"第{e['chapter']}章" if e.get("chapter") else "章节未标"
            title = f"《{e['title']}》" if e.get("title") else ""
            hit = f"；命中：{e['matched']}" if e.get("matched") else ""
            L.append(f"- **{ch}{title}**{hit}")
            L.append(f"  - 短证：{e.get('quote', '')}")
            L.append(f"  - 上下文：{e.get('snippet', '')}")
        L.append("")
    L += ["", forbidden_markdown()]
    return "\n".join(L)


def render_compact_markdown(pack: Dict[str, Any], max_rows: int = 8) -> str:
    """用于报告内的紧凑版证据包。"""
    rows = (pack.get("evidence") or [])[:max_rows]
    L: List[str] = []
    for e in rows:
        ch = f"第{e['chapter']}章" if e.get("chapter") else "章节未标"
        L.append(f"- [{e.get('role_label') or e.get('evidence_role')}｜{ch}] {e.get('quote', '')}")
    if not L:
        L.append("- （无证据片段）")
    return "\n".join(L)


if __name__ == "__main__":
    demo = build_pack([
        {"chapter_no": 12, "snippet": "江寒冷笑道：“你们退下。”", "quote": "你们退下", "title": "试探"},
        {"chapter_no": 13, "snippet": "他决定夜里偷袭宗门。", "quote": "他决定夜里偷袭宗门"},
    ], subject="demo")
    print(render_markdown(demo))