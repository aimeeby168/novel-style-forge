#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""retention.py — 追读体检与自我进化（novel-style-forge v3.19）

目标：让读者有兴趣续费、熬夜追读下去。
定位：评分是体温计，不是文学裁判；自动信号只是线索，最终由人工/模型评估 + 真实读者数据校准。

子命令：
  auto       <项目> <章>                         只算自动信号，写 retention.auto.json
  doctor     <项目> <章> [--write-prompt]        写冷读提示词 retention-prompt.md；有评估就出体检卡
  score      <项目> <章> [--strict]              合并评估/草稿 → retention.json + retention.md（更新追踪账本）
  feedback   <项目> <章> --verdict keep|rewrite   记录作者判定；--misreport --item 项 记一次误报
  import     <项目> <csv>                        导入番茄后台/真实读完率·追读率数据
  calibrate  <项目> [--apply] [--rollback 备份]   ≥8 章有评估+真实数据后按相关性调权（可回滚）
  evolve     <项目>... --kb <知识库> [--apply] [--confirm] [--rollback-version N]
                                                  跨书规则候选→≥3本晋升/版本化/回滚

核心文件：
  <项目>/chapters/第N章-*/retention.assessment.json   人工/模型填的八项评估（非脚本生成）
  <项目>/chapters/第N章-*/retention.auto.json         自动信号
  <项目>/chapters/第N章-*/retention.json / retention.md
  <项目>/world/retention-ledger.json                  单书追读账本（每章分数/判定/真实数据）
  <项目>/world/retention-profile.json                 单书权重档（可校准/可回滚）
  <项目>/world/retention-actual.json                  导入的真实读者数据
  <知识库>/retention/rules.json                       跨书规则候选/已晋升/历史
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import shutil
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
import config_loader as cfg  # noqa: E402
import ledger as ledger_mod  # noqa: E402
import style_spec  # noqa: E402

BJ = timezone(timedelta(hours=8))
VERSION = "1.1"
DEFAULTS = cfg.load_asset("retention-defaults.json", {}) or {}
ITEM_IDS = [it["id"] for it in DEFAULTS.get("items", []) if isinstance(it, dict) and it.get("id")]
ITEM_BY_ID = {it["id"]: it for it in DEFAULTS.get("items", []) if isinstance(it, dict) and it.get("id")}
KNOWN_FLAG_CODES = {
    "ZERO_PAYOFF_PASSIVE", "PAYOFF_CLAMPED", "NO_RECOVERY_STREAK", "ZERO_PAYOFF_STREAK", "LOW_PAYOFF_STREAK",
    "OPENING_FLAT", "SAME_HOOK_STREAK", "NO_END_HOOK", "COMPENSATION_MISSED",
    "RULE_CONTRADICTION", "READING_COST_HIGH", "AUTO_LEDGER_MISMATCH",
}


def now_bj() -> str:
    return datetime.now(BJ).strftime("%Y-%m-%d %H:%M:%S")


def load_json(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default
    except Exception:
        return default


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def clamp(v: float, lo: float = 0.0, hi: float = 5.0) -> float:
    return max(lo, min(hi, v))


def _to_float(v: Any, default: float = 0.0) -> float:
    try:
        if isinstance(v, str):
            s = v.strip().replace(",", "")
            if s.endswith("%"):
                return float(s[:-1]) / 100.0
            return float(s)
        return float(v)
    except Exception:
        return default


# ---------------------------------------------------------------------------
# 路径与档案
# ---------------------------------------------------------------------------

def find_chapter(project: Path, chapter: int) -> Optional[Path]:
    ms = sorted((project / "chapters").glob(f"第{chapter}章-*"))
    return ms[0] if ms else None


def chapter_title(ch_dir: Path) -> str:
    return ch_dir.name.split("-", 1)[1] if "-" in ch_dir.name else ch_dir.name


def profile_path(project: Path) -> Path:
    return project / "world" / "retention-profile.json"


def ledger_path(project: Path) -> Path:
    return project / "world" / "retention-ledger.json"


def actual_path(project: Path) -> Path:
    return project / "world" / "retention-actual.json"


def default_weights() -> Dict[str, float]:
    d = {it["id"]: float(it.get("weight") or 0) for it in DEFAULTS.get("items", []) if isinstance(it, dict) and it.get("id")}
    total = sum(d.values()) or 1.0
    return {k: round(v / total, 4) for k, v in d.items()}


def load_profile(project: Path) -> Dict[str, Any]:
    p = load_json(profile_path(project), {}) or {}
    weights = default_weights()
    if isinstance(p.get("weights"), dict):
        for k in ITEM_IDS:
            if k in p["weights"]:
                try:
                    weights[k] = float(p["weights"][k])
                except Exception:
                    pass
    total = sum(weights.values()) or 1.0
    weights = {k: round(v / total, 4) for k, v in weights.items()}
    th = dict(DEFAULTS.get("thresholds") or {})
    if isinstance(p.get("thresholds"), dict):
        th.update(p["thresholds"])
    return {
        "schema": "novel-style-forge/retention-profile@1",
        "version": int(p.get("version") or 1),
        "source": p.get("source") or "prior",
        "weights": weights,
        "thresholds": th,
        "history": list(p.get("history") or []),
        "calibrated_at": p.get("calibrated_at") or "",
        "updated_at": p.get("updated_at") or "",
    }


def save_profile(project: Path, profile: Dict[str, Any]) -> Path:
    profile["updated_at"] = now_bj()
    p = profile_path(project)
    write_json(p, profile)
    return p


def load_ledger(project: Path) -> Dict[str, Any]:
    d = load_json(ledger_path(project), {}) or {}
    if not isinstance(d.get("chapters"), dict):
        d["chapters"] = {}
    d.setdefault("schema", "novel-style-forge/retention-ledger@1")
    return d


def save_ledger(project: Path, data: Dict[str, Any]) -> Path:
    data["updated_at"] = now_bj()
    p = ledger_path(project)
    write_json(p, data)
    return p


def load_actual(project: Path) -> Dict[str, Any]:
    d = load_json(actual_path(project), {}) or {}
    if not isinstance(d.get("chapters"), dict):
        d["chapters"] = {}
    return d


def level_of(index: float) -> Dict[str, Any]:
    levels = sorted(DEFAULTS.get("levels") or [{"min": 0, "label": "—", "action": ""}], key=lambda x: -float(x.get("min", 0)))
    for lv in levels:
        if index >= float(lv.get("min", 0)):
            return lv
    return levels[-1]


# ---------------------------------------------------------------------------
# 自动信号
# ---------------------------------------------------------------------------

def _body_text(text: str) -> str:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    return "\n".join(lines)


def _sentences(body: str) -> List[str]:
    return [s.strip() for s in re.split(r"(?<=[。！？!?])|\n+", body) if s.strip()]


def compute_auto(project: Path, chapter: int) -> Dict[str, Any]:
    ch_dir = find_chapter(project, chapter)
    if ch_dir is None or not (ch_dir / "正文.md").exists():
        raise FileNotFoundError(f"找不到第 {chapter} 章正文")
    text = (ch_dir / "正文.md").read_text(encoding="utf-8")
    body = _body_text(text)
    cfg_auto = DEFAULTS.get("auto") or {}
    try:
        metrics = style_spec.compute_metrics(text)
    except Exception:
        metrics = {}
    summary = metrics.get("summary") or {}
    chars = int(summary.get("chars") or len(re.sub(r"\s+", "", body)))
    paras = [p.strip() for p in body.split("\n") if p.strip()]
    opening = body.replace("\n", "")[:300]
    ending = body.replace("\n", "")[-200:]
    conflict_re = cfg_auto.get("conflict_re") or ""
    hook_re = cfg_auto.get("hook_re") or ""
    payoff_re = cfg_auto.get("payoff_re") or ""
    pressure_re = cfg_auto.get("pressure_re") or ""
    opening_hits = sorted(set(re.findall(conflict_re, opening))) if conflict_re else []
    ending_hits = sorted(set(re.findall(hook_re, ending))) if hook_re else []
    payoff_hits = sorted(set(re.findall(payoff_re, body))) if payoff_re else []
    pressure_hits = re.findall(pressure_re, body) if pressure_re else []
    # 问答/转述密度：每千字“问/答”字频 + 转述动词命中
    qa_chars = body.count("问") + body.count("答")
    qa_per_1000 = round(qa_chars / max(chars, 1) * 1000, 1)
    summary_verbs = cfg_auto.get("summary_verbs") or []
    summary_hits = sum(body.count(w) for w in summary_verbs)
    summary_per_1000 = round(summary_hits / max(chars, 1) * 1000, 1)
    action_verbs = cfg_auto.get("action_verbs") or []
    action_hits = sum(body.count(w) for w in action_verbs)
    action_per_1000 = round(action_hits / max(chars, 1) * 1000, 1)
    # 重复短语（4 字窗口）
    chunks = re.findall(r"[\u4e00-\u9fff]{4,}", body)
    grams: Counter = Counter()
    for ch in chunks:
        for i in range(len(ch) - 3):
            g = ch[i:i + 4]
            if len(set(g)) == 1:
                continue
            grams[g] += 1
    repeated = [{"phrase": g, "count": c} for g, c in grams.most_common(8) if c >= 3][:5]
    # 对话/问句指标
    dstyle = metrics.get("dialogue_style") or {}
    pspace = metrics.get("paragraph_space") or {}
    dialogue_ratio = float(dstyle.get("dialogue_ratio") or 0)
    question_ratio = float(dstyle.get("question_ratio") or 0)
    avg_para = float(pspace.get("avg_para_chars") or 0)
    # 伏笔/旧疑
    cont = load_json(project / "world" / "continuity.json", {}) or {}
    planted, recovered, advanced = [], [], []
    for f in cont.get("foreshadowing") or []:
        if not isinstance(f, dict):
            continue
        fid = f.get("id") or "?"
        if f.get("planted_chapter") == chapter:
            planted.append(fid)
        if f.get("payoff_chapter") == chapter:
            recovered.append(fid)
        note = str(f.get("notes") or "")
        if re.search(rf"第\s*{chapter}\s*章", note) and fid not in planted and fid not in recovered:
            advanced.append(fid)
    open_items = []
    for f in cont.get("foreshadowing") or []:
        if not isinstance(f, dict) or f.get("status", "open") != "open":
            continue
        pc = f.get("planted_chapter")
        if isinstance(pc, int) and pc <= chapter:
            open_items.append(f)
    max_age = max([chapter - int(f.get("planted_chapter") or chapter) for f in open_items], default=0)
    new_facts = []
    for s in cont.get("chapter_summaries") or []:
        if isinstance(s, dict) and s.get("chapter") == chapter:
            new_facts = list(s.get("new_facts") or [])
            break
    # 账本对账
    ledger_mismatches: List[str] = []
    led_file = project / "world" / "ledger.json"
    if led_file.exists():
        try:
            ld = ledger_mod.normalize(load_json(led_file, {}) or {})
            mm, _, _ = ledger_mod.reconcile_text(ld, text, chapter=chapter)
            ledger_mismatches = list(mm)
        except Exception as e:
            ledger_mismatches = [f"对账脚本异常: {e}"]
    # 末尾钩型猜型
    hook_type = "未识别"
    if "？" in ending or re.search(r"谁|为什么|为何|到底|怎么会|认不|想不", ending):
        hook_type = "悬念"
    elif re.search(r"三日|三天|明日|今日|限|等|到期|回话", ending):
        hook_type = "倒计时/目标"
    elif re.search(r"忽然|竟然|却|啪|竟", ending):
        hook_type = "反转/新物"
    elif re.search(r"半张|粗纸|匣|信|纸|物", ending):
        hook_type = "新物/悬念"
    # 自动草稿分（只作无评估时的草稿，明确标注 draft）
    s_opening = clamp(1 + min(3, len(opening_hits)) + (1 if "？" in opening else 0), 0, 4)
    s_agency = clamp(round(3 + min(2, action_per_1000 / 8.0) - min(2, qa_per_1000 / 10.0)), 0, 4)
    s_payoff = clamp(min(4, len(payoff_hits)), 0, 4)
    s_settle = clamp(max(0, s_payoff - 1) if s_payoff else 0, 0, 4)
    s_pressure = clamp(round(3 - (1 if len(pressure_hits) >= max(12, chars / 120) else 0) + (1 if s_payoff >= 3 else 0)), 0, 4)
    s_recovery = clamp(1 + 2 * len(recovered) + (1 if len(advanced) >= 2 else 0), 0, 4)
    s_hook = clamp(1 + min(2, len(ending_hits)) + (1 if "？" in ending else 0), 0, 4)
    rep_top = repeated[0]["count"] if repeated else 0
    s_cost = clamp(5 - 2 * min(2, len(ledger_mismatches)) - (1 if avg_para > 70 else 0) - (1 if rep_top >= 8 else 0), 0, 4)
    draft_scores = {
        "opening_hook": s_opening,
        "protagonist_agency": s_agency,
        "payoff": s_payoff,
        "payoff_settlement": s_settle,
        "pacing_pressure": s_pressure,
        "old_question_recovery": s_recovery,
        "chapter_end_hook": s_hook,
        "reading_cost": s_cost,
    }
    auto_flags: List[Dict[str, Any]] = []
    if ledger_mismatches:
        auto_flags.append({"code": "AUTO_LEDGER_MISMATCH", "severity": "P0", "source": "auto",
                           "note": f"账本对账不一致 {len(ledger_mismatches)} 处：{ledger_mismatches[0][:80]}"})
    if not opening_hits and "？" not in opening:
        auto_flags.append({"code": "AUTO_OPENING_NO_SIGNAL", "severity": "P2", "source": "auto",
                           "advisory": True, "note": "前300字未见冲突/疑问信号（线索，需人工判断）"})
    if not ending_hits and "？" not in ending:
        auto_flags.append({"code": "AUTO_END_NO_HOOK_SIGNAL", "severity": "P2", "source": "auto",
                           "advisory": True, "note": "末200字未见钩子信号（线索，需人工判断）"})
    if not payoff_hits:
        auto_flags.append({"code": "AUTO_NO_PAYOFF_SIGNAL", "severity": "P2", "source": "auto",
                           "advisory": True, "note": "全文未见兑现词（线索，需人工判断）"})
    signals = {
        "schema": "novel-style-forge/retention-auto@1",
        "chapter": chapter,
        "chapter_dir": str(ch_dir),
        "generated_at": now_bj(),
        "chars": chars,
        "paragraphs": len(paras),
        "opening": {
            "preview": opening[:160],
            "conflict_hits": opening_hits,
            "has_question": "？" in opening,
            "first_sentence": (_sentences(body) or [""])[0][:80],
        },
        "ending": {
            "preview": ending[-160:],
            "hook_hits": ending_hits,
            "has_question": "？" in ending,
            "hook_type_guess": hook_type,
            "last_paragraph": paras[-1][:100] if paras else "",
        },
        "metrics": {
            "dialogue_ratio": round(dialogue_ratio, 4),
            "question_ratio": round(question_ratio, 4),
            "avg_para_chars": round(avg_para, 1),
            "qa_char_per_1000": qa_per_1000,
            "summary_verb_per_1000": summary_per_1000,
            "action_verb_per_1000": action_per_1000,
            "payoff_hits": payoff_hits,
            "pressure_hit_count": len(pressure_hits),
            "repeated_phrases": repeated,
        },
        "continuity": {
            "planted_this_chapter": planted,
            "recovered_this_chapter": recovered,
            "advanced_this_chapter": advanced,
            "open_total": len(open_items),
            "max_open_age": max_age,
            "new_facts_count": len(new_facts),
        },
        "ledger": {"mismatch_count": len(ledger_mismatches), "mismatches": ledger_mismatches[:8]},
        "draft_scores": draft_scores,
        "auto_flags": auto_flags,
    }
    return signals


# ---------------------------------------------------------------------------
# 评估合并 / 体检卡
# ---------------------------------------------------------------------------

def assessment_path(project: Path, chapter: int) -> Optional[Path]:
    d = find_chapter(project, chapter)
    return d / "retention.assessment.json" if d else None


def load_assessment(project: Path, chapter: int) -> Optional[Dict[str, Any]]:
    p = assessment_path(project, chapter)
    if not p or not p.exists():
        return None
    d = load_json(p, None)
    if not isinstance(d, dict) or not isinstance(d.get("items"), dict):
        return None
    scored = sum(1 for k in ITEM_IDS if isinstance(d["items"].get(k), dict) and d["items"][k].get("score") is not None)
    if scored < max(4, len(ITEM_IDS) - 2):
        return None
    return d


def _norm_flags(raw: Any, default_sev: str = "P1") -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    if isinstance(raw, str):
        raw = [{"code": "NOTE", "note": raw}]
    if not isinstance(raw, list):
        return out
    for f in raw:
        if isinstance(f, str):
            out.append({"code": f, "severity": default_sev, "note": "", "source": "assessment"})
        elif isinstance(f, dict):
            sev = str(f.get("severity") or default_sev).upper()
            if sev not in ("P0", "P1", "P2"):
                sev = default_sev
            out.append({
                "code": str(f.get("code") or "NOTE").upper().replace("-", "_"),
                "severity": sev,
                "note": str(f.get("note") or ""),
                "source": f.get("source") or "assessment",
            })
    return out


def _dedupe_flags(flags: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen = set()
    out = []
    sev_rank = {"P0": 0, "P1": 1, "P2": 2}
    for f in sorted(flags, key=lambda x: sev_rank.get(str(x.get("severity", "P2")), 9)):
        code = f.get("code")
        key = (code, f.get("note", "")[:30]) if not code else code
        if key in seen:
            continue
        seen.add(key)
        out.append(f)
    return out


def build_record(project: Path, chapter: int) -> Tuple[Dict[str, Any], str, Dict[str, Any]]:
    ch_dir = find_chapter(project, chapter)
    if ch_dir is None:
        raise FileNotFoundError(f"找不到第 {chapter} 章目录")
    auto = compute_auto(project, chapter)
    write_json(ch_dir / "retention.auto.json", auto)
    profile = load_profile(project)
    ledger = load_ledger(project)
    existing = ledger["chapters"].get(str(chapter)) or {}
    actual_data = load_actual(project)
    assessment = load_assessment(project, chapter)
    flags: List[Dict[str, Any]] = []
    items: Dict[str, Dict[str, Any]] = {}
    if assessment:
        source = "assessment"
        assessor = str(assessment.get("assessor") or "manual")
        for iid in ITEM_IDS:
            raw = assessment["items"].get(iid) if isinstance(assessment["items"].get(iid), dict) else {}
            try:
                score = clamp(float(raw.get("score", 0)))
            except Exception:
                score = 0.0
            items[iid] = {
                "score": score,
                "evidence": str(raw.get("evidence") or ""),
                "note": str(raw.get("note") or ""),
                "weight": profile["weights"].get(iid, 0),
            }
        flags.extend(_norm_flags(assessment.get("flags")))
        summary = str(assessment.get("summary") or "")
        personas = assessment.get("personas") if isinstance(assessment.get("personas"), list) else []
        edits = assessment.get("edits") if isinstance(assessment.get("edits"), list) else []
        hook_type = str(assessment.get("hook_type") or auto["ending"].get("hook_type_guess") or "")
        author_verdict = assessment.get("author_verdict") or existing.get("author_verdict") or ""
        author_note = assessment.get("author_note") or existing.get("author_note") or ""
    else:
        source = "auto_draft"
        assessor = "auto"
        for iid in ITEM_IDS:
            items[iid] = {
                "score": float(auto["draft_scores"].get(iid, 0)),
                "evidence": "",
                "note": "自动草稿分（未冷读，仅线索）",
                "weight": profile["weights"].get(iid, 0),
            }
        summary = "自动草稿（未冷读）：先跑 doctor 生成提示词，填 retention.assessment.json 后再看结论。"
        personas, edits = [], []
        hook_type = auto["ending"].get("hook_type_guess") or ""
        author_verdict = existing.get("author_verdict") or ""
        author_note = existing.get("author_note") or ""

    scores = {k: items[k]["score"] for k in ITEM_IDS}
    th = profile["thresholds"]

    if assessment:
        # 由分数派生的硬信号
        if scores["payoff"] <= float(th.get("zero_payoff_max", 1)) and scores["protagonist_agency"] <= float(th.get("passive_agency_max", 1)):
            flags.append({"code": "ZERO_PAYOFF_PASSIVE", "severity": "P0", "source": "derived",
                          "note": "整章被动且零兑现：主角没有主动手/后手，也没有可出口气的兑现点。"})
        if scores["chapter_end_hook"] <= float(th.get("hard_no_hook_max", 1)):
            flags.append({"code": "NO_END_HOOK", "severity": "P0", "source": "derived",
                          "note": "章末没有钩子：读者没有点下一章的理由。"})
        if scores["opening_hook"] <= float(th.get("opening_flat_max", 1)):
            flags.append({"code": "OPENING_FLAT", "severity": "P1", "source": "derived",
                          "note": "开篇300字内没有冲突/损失/异常。"})
        if scores["payoff"] >= 3 and scores["payoff_settlement"] <= 1:
            flags.append({"code": "PAYOFF_CLAMPED", "severity": "P1", "source": "derived",
                          "note": "有爽点但结算≤1：刚起就被无补偿压回，视为未兑现。"})
        # 跨章连续信号
        prev = ledger["chapters"].get(str(chapter - 1)) if chapter > 1 else None
        prev2 = ledger["chapters"].get(str(chapter - 2)) if chapter > 2 else None
        if isinstance(prev, dict):
            if prev.get("compensation_due") and scores["payoff"] <= float(th.get("compensation_required_next_max", 2)):
                flags.append({"code": "COMPENSATION_MISSED", "severity": "P1", "source": "derived",
                              "note": f"第{chapter - 1}章欠了补偿债，本章兑现仍≤{th.get('compensation_required_next_max', 2)}。"})
            if float(prev.get("scores", {}).get("old_question_recovery", 5)) <= float(th.get("recovery_streak_threshold", 1)) and scores["old_question_recovery"] <= float(th.get("recovery_streak_threshold", 1)):
                flags.append({"code": "NO_RECOVERY_STREAK", "severity": "P1", "source": "derived",
                              "note": "连续两章只埋不收/不推进旧问号。"})
            if float(prev.get("scores", {}).get("payoff", 5)) <= float(th.get("zero_payoff_max", 1)) and scores["payoff"] <= float(th.get("zero_payoff_max", 1)):
                flags.append({"code": "ZERO_PAYOFF_STREAK", "severity": "P1", "source": "derived",
                              "note": "连续两章零兑现。"})
            low_max = float(th.get("low_payoff_max", 2))
            zero_max = float(th.get("zero_payoff_max", 1))
            if (prev_payoff := float(prev.get("scores", {}).get("payoff", 5))) <= low_max and scores["payoff"] <= low_max and not (prev_payoff <= zero_max and scores["payoff"] <= zero_max):
                flags.append({"code": "LOW_PAYOFF_STREAK", "severity": "P1", "source": "derived",
                              "note": f"连续两章兑现≤{low_max:g}：爽点密度不足，缺少可出口气的波峰。"})
            if hook_type and prev.get("hook_type") == hook_type and isinstance(prev2, dict) and prev2.get("hook_type") == hook_type:
                flags.append({"code": "SAME_HOOK_STREAK", "severity": "P1", "source": "derived",
                              "note": f"连续三章同一钩型（{hook_type}）。"})
        if scores["reading_cost"] <= 2 and any(f.get("code") == "RULE_CONTRADICTION" for f in flags):
            flags.append({"code": "READING_COST_HIGH", "severity": "P1", "source": "derived",
                          "note": "读懂成本高：规则/账目需停下来算或已出现口径冲突。"})
    # 自动线索：只保留对人有用的；P0 的账本对账始终保留
    for af in auto.get("auto_flags") or []:
        if af.get("severity") == "P0":
            flags.append(af)
        elif not assessment and af.get("advisory"):
            flags.append({**af, "severity": "P2"})
    # 评估自定义标记里尚未覆盖的 RULE_CONTRADICTION 等保留
    flags = _dedupe_flags(flags)

    weights = profile["weights"]
    total_w = sum(weights.get(k, 0) for k in ITEM_IDS) or 1.0
    index = round(sum(scores[k] * weights.get(k, 0) for k in ITEM_IDS) / total_w / 5.0 * 100.0, 1)
    lv = level_of(index)
    has_p0 = any(f.get("severity") == "P0" for f in flags)
    compensation_due = bool(scores["payoff"] <= float(th.get("compensation_trigger_payoff_max", 1)))

    record: Dict[str, Any] = {
        "schema": "novel-style-forge/retention-record@1",
        "chapter": chapter,
        "title": chapter_title(ch_dir),
        "updated_at": now_bj(),
        "index": index,
        "level": lv.get("label"),
        "level_action": lv.get("action"),
        "source": source,
        "assessor": assessor,
        "profile_version": profile.get("version", 1),
        "summary": summary,
        "items": items,
        "scores": scores,
        "flags": flags,
        "personas": personas,
        "edits": edits,
        "hook_type": hook_type,
        "compensation_due": compensation_due,
        "author_verdict": author_verdict,
        "author_note": author_note,
        "actual": existing.get("actual") or actual_data["chapters"].get(str(chapter)) or {},
        "auto_digest": {
            "chars": auto.get("chars"),
            "opening_conflict_hits": auto["opening"].get("conflict_hits"),
            "ending_hook_hits": auto["ending"].get("hook_hits"),
            "dialogue_ratio": auto["metrics"].get("dialogue_ratio"),
            "qa_char_per_1000": auto["metrics"].get("qa_char_per_1000"),
            "payoff_hits": auto["metrics"].get("payoff_hits"),
            "repeated_phrases": auto["metrics"].get("repeated_phrases"),
            "continuity": auto.get("continuity"),
            "ledger_mismatch_count": auto["ledger"].get("mismatch_count"),
        },
        "has_p0": has_p0,
    }
    md = render_md(project, record, auto, profile)
    return record, md, auto


def _sev_icon(sev: str) -> str:
    return {"P0": "🔴", "P1": "🟠", "P2": "🔵"}.get(sev, "•")


def render_md(project: Path, record: Dict[str, Any], auto: Dict[str, Any], profile: Dict[str, Any]) -> str:
    pj = load_json(project / "project.json", {}) or {}
    src_label = "评估" if record["source"] == "assessment" else "自动草稿（未冷读）"
    if record["source"] == "assessment":
        src_label += f"/{record.get('assessor', 'manual')}"
    L: List[str] = []
    L.append(f"# 追读体检 · 第 {record['chapter']} 章 {record.get('title', '')}")
    L.append("")
    L.append(f"> {record['updated_at']} ｜ 目标：{DEFAULTS.get('goal', '让读者有兴趣续费、熬夜追读')}")
    L.append(f"> 追读指数 **{record['index']} / 100** ｜ 等级 **{record['level']}**（{record.get('level_action', '')}）｜ 来源：{src_label} ｜ 权重 v{record.get('profile_version', 1)}")
    if record.get("summary"):
        L.append("")
        L.append(f"**一句话诊断**：{record['summary']}")
    L.append("")
    L.append("## 八项体检")
    L.append("")
    L.append("| 检查项 | 分/5 | 权重 | 证据与判断 |")
    L.append("|---|---:|---:|---|")
    for iid in ITEM_IDS:
        it = record["items"].get(iid) or {}
        meta = ITEM_BY_ID.get(iid, {})
        name = meta.get("name", iid)
        ev = str(it.get("evidence") or "").replace("|", "/").replace("\n", " ")
        note = str(it.get("note") or "").replace("|", "/").replace("\n", " ")
        desc = "；".join(x for x in (f"证据：「{ev}」" if ev else "", note) if x) or "—"
        L.append(f"| {name} | {it.get('score', 0):g} | {it.get('weight', 0):g} | {desc[:180]} |")
    L.append("")
    L.append("## 红黄灯")
    L.append("")
    flags = record.get("flags") or []
    if flags:
        for f in flags:
            tag = f"{_sev_icon(str(f.get('severity')))} {f.get('severity')} `{f.get('code')}`"
            src = f"（{f.get('source')}）" if f.get("source") else ""
            L.append(f"- {tag}{src}：{f.get('note', '')}")
    else:
        L.append("- 无硬伤/警告。")
    # 自动线索
    L.append("")
    L.append("## 自动信号（只作线索，不直接当结论）")
    L.append("")
    L.append(f"- 字数 {auto.get('chars')}｜段落 {auto.get('paragraphs')}｜对白占比 {auto['metrics'].get('dialogue_ratio')}｜问/答字频 {auto['metrics'].get('qa_char_per_1000')}/千字｜转述动词 {auto['metrics'].get('summary_verb_per_1000')}/千字")
    L.append(f"- 开篇300字冲突词：{'、'.join(auto['opening'].get('conflict_hits') or []) or '无'}｜末尾200字钩子词：{'、'.join(auto['ending'].get('hook_hits') or []) or '无'}（猜型：{auto['ending'].get('hook_type_guess')}）")
    c = auto.get("continuity") or {}
    L.append(f"- 伏笔：本章埋 {len(c.get('planted_this_chapter') or [])}｜回收 {len(c.get('recovered_this_chapter') or [])}｜推进 {len(c.get('advanced_this_chapter') or [])}｜未回收 {c.get('open_total', 0)}（最老 {c.get('max_open_age', 0)} 章）")
    rep = auto["metrics"].get("repeated_phrases") or []
    if rep:
        L.append("- 高频重复短语：" + "、".join(f"{r['phrase']}×{r['count']}" for r in rep))
    L.append(f"- 账本对账不一致：{auto['ledger'].get('mismatch_count', 0)} 处")
    if record["source"] == "auto_draft":
        L.append("")
        L.append("> ⚠️ 当前是自动草稿，不是冷读结论。先跑 `retention.py doctor <项目> <章>` 生成提示词，填 `retention.assessment.json`，再跑 `retention.py score <项目> <章>`。")
    if record.get("personas"):
        L.append("")
        L.append(f"## 读者画像冷读（{len(record['personas'])} 画像）")
        L.append("")
        L.append("| 画像 | 续读分/10 | 弃读点 | 一句话 |")
        L.append("|---|---:|---|---|")
        for pr in record["personas"]:
            if not isinstance(pr, dict):
                continue
            name = pr.get("name") or pr.get("id") or "画像"
            comment = str(pr.get("comment") or "").replace("|", "/")
            L.append(f"| {name} | {pr.get('continue_score', '—')} | {str(pr.get('drop_point') or '—').replace('|', '/')} | {comment} |")
    if record.get("edits"):
        L.append("")
        L.append("## 改哪几处（按优先级）")
        L.append("")
        for i, e in enumerate(record["edits"], 1):
            if isinstance(e, dict):
                at = e.get("at") or ""
                todo = e.get("do") or e.get("note") or json.dumps(e, ensure_ascii=False)
                L.append(f"{i}. {'【' + at + '】' if at else ''}{todo}")
            else:
                L.append(f"{i}. {e}")
    L.append("")
    L.append("## 欠账与下一步")
    L.append("")
    if record.get("compensation_due"):
        L.append("- ⏳ 补偿债：本章兑现≤1，下章必须给一次明确小兑现/波峰（否则累计报警）。")
    else:
        L.append("- 无补偿债。")
    if record.get("author_verdict"):
        L.append(f"- 作者判定：**{record['author_verdict']}**" + (f"（{record['author_note']}）" if record.get("author_note") else ""))
    L.append(f"- 权重来源：{profile.get('source', 'prior')}｜阈值：≥80 稳追 / 65–79 可追 / 50–64 危险 / <50 重写")
    L.append("")
    return "\n".join(L)


ITEM_LABELS = {
    "opening_hook": "开篇留存", "protagonist_agency": "主角主动性", "payoff": "本章小兑现",
    "payoff_settlement": "爽点结算", "pacing_pressure": "压力节奏", "old_question_recovery": "旧疑回收",
    "chapter_end_hook": "章末钩子", "reading_cost": "读懂成本",
}


def write_experience_ledger(project: Path) -> Path:
    """写两处：根部《读者体验台账.md》只放总览；每章《读者体验.md》放该章完整读者体验。"""
    project = Path(project).expanduser().resolve()
    ledger = load_ledger(project)
    chapters = ledger.get("chapters") or {}
    keys = sorted(chapters.keys(), key=lambda x: int(x) if str(x).isdigit() else 0)

    def _persona_map(rec: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
        return {p.get("id"): p for p in (rec.get("personas") or []) if isinstance(p, dict)}

    def _persona_short(prs: Dict[str, Dict[str, Any]], pid: str) -> str:
        p = prs.get(pid) or {}
        s = f"{p.get('continue_score', '—')}"
        dp = p.get("drop_point")
        if dp and dp not in ("不会弃", "无"):
            s += f"（弃：{dp}）"
        return s

    # ---------- 1) 分章读者体验：每章独立文件 ----------
    for k in keys:
        c = chapters[k]
        ch_dir = find_chapter(project, int(k))
        if ch_dir is None:
            continue
        rec = load_json(ch_dir / "retention.json", {}) or {}
        title = c.get("title") or chapter_title(ch_dir)
        M: List[str] = [f"# 第{k}章 {title} · 读者体验", "",
                        f"> 更新：{c.get('updated_at', now_bj())} ｜ 追读指数 **{c.get('index')} / 100**（{c.get('level')} · {rec.get('level_action', '')}）",
                        "> 口径：画像冷读是“能不能让读者续费、熬夜点下一章”的模拟判断，不是番茄后台真实数据。", ""]
        if c.get("summary"):
            M.append(f"- **一句话诊断**：{c.get('summary')}")
        if c.get("flags"):
            fl = "；".join(f"{f.get('severity', '')} {f.get('code', '')}：{f.get('note', '')}" for f in c.get("flags") if isinstance(f, dict))
            M.append(f"- **红黄灯**：{fl}")
        else:
            M.append("- **红黄灯**：无")
        M.append(f"- **补偿债**：{'是——下一章必须补一次明确小兑现' if c.get('compensation_due') else '无'}")
        if c.get("author_verdict"):
            M.append(f"- **作者判定**：{c.get('author_verdict')}" + (f"（{c.get('author_note')}）" if c.get("author_note") else ""))
        M.append("")
        scores = c.get("scores") or {}
        items = rec.get("items") or {}
        M += ["## 一、八项体检（每项 0–5）", "", "| 检查项 | 分 | 原文证据 | 判断 |", "|---|---:|---|---|"]
        for iid, label in ITEM_LABELS.items():
            if iid not in scores:
                continue
            it = items.get(iid) if isinstance(items.get(iid), dict) else {}
            ev = str(it.get("evidence", "")).replace("|", "｜")
            note = str(it.get("note", "")).replace("|", "｜")
            M.append(f"| {label} | {scores.get(iid)} | {ev} | {note} |")
        M.append("")
        prs = rec.get("personas") or []
        if prs:
            M += [f"## 二、读者画像冷读（{len(prs)} 画像）", "", "| 画像 | 续读分/10 | 弃读点 | 一句话 |", "|---|---:|---|---|"]
            for p in prs:
                if isinstance(p, dict):
                    M.append(f"| {p.get('name', p.get('id', ''))} | {p.get('continue_score', '—')} | {p.get('drop_point', '—')} | {p.get('comment', '')} |")
            M.append("")
        M += ["## 三、修改与去向", ""]
        if rec.get("edits"):
            M.append("- **修改动作**：")
            for e in rec.get("edits") or []:
                if isinstance(e, dict):
                    M.append(f"  - {e.get('at', '')}：{e.get('do', '')}")
        else:
            M.append("- **修改动作**：无（保留）")
        M.append(f"- **回总览**：`读者体验台账.md`")
        M.append(f"- **单章体检卡**：`chapters/{ch_dir.name}/retention.md` ｜ **冷读评估**：`chapters/{ch_dir.name}/retention.assessment.json`")
        M.append("")
        (ch_dir / "读者体验.md").write_text("\n".join(M), encoding="utf-8")

    # ---------- 2) 根部总览：只放表，不塞分章详情 ----------
    L: List[str] = ["# 读者体验台账（总览）", "",
                    f"> 更新：{ledger.get('updated_at', now_bj())} ｜ 总览只放走势表；每章完整读者体验见 `chapters/第N章-*/读者体验.md`",
                    "> 口径：三画像冷读是模拟判断，不是番茄后台真实数据；上架后用 `retention.py import/calibrate` 校准。", ""]
    if not keys:
        L.append("（还没有评分记录；写完一章先跑 `forge_assist.py qa <项目> N` 或 `retention.py score`）")
        p = project / "读者体验台账.md"
        p.write_text("\n".join(L) + "\n", encoding="utf-8")
        return p
    pdefs = [p for p in DEFAULTS.get("personas", []) if isinstance(p, dict) and p.get("id")]
    if not pdefs:
        pdefs = [{"id": "old_reader", "name": "老书虫"}, {"id": "tomato_surfer", "name": "番茄爽文党"}, {"id": "stockpiler", "name": "养书党"}]
    pnames = [p.get("name") or p.get("id") for p in pdefs]
    L += ["## 总览", "",
          "| 章 | 标题 | 追读指数 | 等级 | " + " | ".join(pnames) + " | 作者判定 | 补偿债 | 分章体验 |",
          "|---:|---|---:|---|" + "---:|" * len(pnames) + "---|---|---|---|"]
    idxs = []
    for k in keys:
        c = chapters[k]
        ch_dir = find_chapter(project, int(k))
        rec = load_json(ch_dir / "retention.json", {}) if ch_dir else {}
        prs = _persona_map(rec or {})
        if isinstance(c.get("index"), (int, float)):
            idxs.append(float(c["index"]))
        link = f"[第{k}章读者体验](chapters/{ch_dir.name}/读者体验.md)" if ch_dir else "—"
        pcells = " | ".join(_persona_short(prs, pid) for pid in [p["id"] for p in pdefs])
        L.append(f"| {k} | {c.get('title', '')} | {c.get('index', '—')} | {c.get('level', '')} | {pcells} | {c.get('author_verdict', '—')} | {'是' if c.get('compensation_due') else '—'} | {link} |")
    L.append("")
    if idxs:
        L.append(f"- 已评 {len(idxs)} 章，平均追读指数 **{sum(idxs)/len(idxs):.1f}**；最近一章：第{keys[-1]}章 {chapters[keys[-1]].get('index')}（{chapters[keys[-1]].get('level')}）。")
    L += ["- 看表只回答三件事：哪章掉到 65 以下、哪章有画像弃读（≤7）、哪章欠补偿债；点“分章体验”看该章八项证据与画像原话。",
          "- 写完一章：补 `retention.assessment.json` 后跑 `forge_assist.py qa <项目> N`，本总览与该章 `读者体验.md` 自动刷新。", ""]
    p = project / "读者体验台账.md"
    p.write_text("\n".join(L) + "\n", encoding="utf-8")
    return p


def score_chapter(project: Path, chapter: int, write: bool = True) -> Dict[str, Any]:
    record, md, auto = build_record(project, chapter)
    ch_dir = find_chapter(project, chapter)
    assert ch_dir is not None
    if write:
        write_json(ch_dir / "retention.json", record)
        (ch_dir / "retention.md").write_text(md, encoding="utf-8")
        # 自动建默认权重档
        prof_p = profile_path(project)
        profile = load_profile(project)
        if not prof_p.exists():
            save_profile(project, profile)
        ledger = load_ledger(project)
        ledger["chapters"][str(chapter)] = {
            k: record[k] for k in ("chapter", "title", "index", "level", "source", "assessor", "summary",
                                   "scores", "flags", "hook_type", "compensation_due", "author_verdict",
                                   "author_note", "actual", "has_p0", "updated_at", "profile_version")
        }
        save_ledger(project, ledger)
        try:
            write_experience_ledger(project)
        except Exception as e:  # 不让汇总失败阻断评分
            print(f"[warn] 读者体验台账写入失败：{e}")
    return {"record": record, "md": md, "auto": auto, "chapter_dir": ch_dir}


# ---------------------------------------------------------------------------
# 提示词（LLM/人工冷读用）
# ---------------------------------------------------------------------------

def build_prompt(project: Path, chapter: int) -> str:
    ch_dir = find_chapter(project, chapter)
    if ch_dir is None:
        raise FileNotFoundError(f"找不到第 {chapter} 章目录")
    auto = compute_auto(project, chapter)
    write_json(ch_dir / "retention.auto.json", auto)
    text = (ch_dir / "正文.md").read_text(encoding="utf-8")
    ledger = load_ledger(project)
    prev = ledger["chapters"].get(str(chapter - 1)) if chapter > 1 else None
    beats = (load_json(project / "outline" / "chapter-beats.json", {}) or {}).get("beats") or []
    beat = next((b for b in beats if isinstance(b, dict) and b.get("chapter") == chapter), {})
    L: List[str] = []
    L.append(f"# 追读冷读提示词 · 第 {chapter} 章 {chapter_title(ch_dir)}")
    L.append("")
    L.append("你是读者画像冷读员：" + " / ".join(f"**{p.get('name', p.get('id'))}**" for p in DEFAULTS.get("personas", [])) + "。唯一目标：判断这章能不能让读者**有兴趣续费、熬夜点下一章**。")
    L.append("只凭这一章正文 + 必要上下文，不美化、不解释作者意图；每项判断必须给≤30字原文证据。")
    L.append("")
    L.append("## 八项评分（每项 0–5 分）")
    L.append("")
    L.append("| id | 检查项 | 问题 | 评分锚点 |")
    L.append("|---|---|---|---|")
    for it in DEFAULTS.get("items", []):
        L.append(f"| {it['id']} | {it['name']} | {it['question']} | {it.get('score_anchor', '')} |")
    L.append("")
    L.append("## 上下文")
    if beat:
        L.append(f"- 细纲：章型 {beat.get('step', '')}｜事件：{beat.get('event', '')}｜计划钩子：{beat.get('hook', '')}")
    else:
        L.append("- 细纲：本章未登记在 outline/chapter-beats.json")
    if prev:
        L.append(f"- 上章追读：第{prev.get('chapter')}章 {prev.get('index')} 分（{prev.get('level')}），兑现需下章补偿：{'是' if prev.get('compensation_due') else '否'}")
    else:
        L.append("- 上章追读：无（第一章或未评估）")
    c = auto["continuity"]
    L.append(f"- 伏笔自动统计：埋 {len(c.get('planted_this_chapter') or [])}｜回收 {len(c.get('recovered_this_chapter') or [])}｜推进 {len(c.get('advanced_this_chapter') or [])}｜未回收 {c.get('open_total')}")
    L.append(f"- 账本对账不一致：{auto['ledger'].get('mismatch_count')} 处")
    L.append(f"- 自动信号（只作参考）：开篇冲突词={'、'.join(auto['opening'].get('conflict_hits') or []) or '无'}；末尾钩子词={'、'.join(auto['ending'].get('hook_hits') or []) or '无'}；对白占比={auto['metrics'].get('dialogue_ratio')}；问答字频={auto['metrics'].get('qa_char_per_1000')}/千字；重复短语={auto['metrics'].get('repeated_phrases')}")
    L.append("")
    L.append(f"## 读者画像任务（{len(DEFAULTS.get('personas', []))} 画像）")
    for pr in DEFAULTS.get("personas", []):
        L.append(f"- **{pr['name']}**（id={pr['id']}）：{pr.get('prompt', '')}")
    L.append("")
    L.append("## 输出要求")
    L.append(f"把下面 JSON 填好，存到 `{ch_dir / 'retention.assessment.json'}`，再跑 `retention.py score \"{project}\" {chapter}`：")
    L.append("")
    L.append("```json")
    template = {
        "schema": "novel-style-forge/retention-assessment@1",
        "chapter": chapter,
        "assessor": "llm|human|mixed",
        "chapter_type": "推进|高潮|过渡|压抑|转折",
        "summary": "一句话诊断（≤60字）",
        "hook_type": "悬念|反转|危机|新目标|情感|留白|新物",
        "items": {iid: {"score": None, "evidence": "≤30字原文", "note": "一句判断"} for iid in ITEM_IDS},
        "flags": [{"code": "ZERO_PAYOFF_PASSIVE", "severity": "P0", "note": "..."}],
        "personas": [
            {"id": pr.get("id"), "name": pr.get("name"), "continue_score": 0, "drop_point": "不会弃/第几段/不适用", "comment": "一句话（引≤30字原文）"}
            for pr in DEFAULTS.get("personas", [])
        ],
        "edits": [{"at": "段落/引文", "do": "最小改法（改哪句、补什么）"}],
        "author_verdict": "keep|rewrite|pending",
        "author_note": "",
    }
    L.append(json.dumps(template, ensure_ascii=False, indent=2))
    L.append("```")
    L.append("")
    L.append("纪律：AI/脚本不能自提分；没有原文证据的判断不填；`flags` 只写有原文依据的硬伤；`edits` 只给最小改法，不越权重写正文。")
    for dd in DEFAULTS.get("persona_discipline", []):
        L.append(f"- {dd}")
    L.append("")
    L.append("## 本章正文")
    L.append("")
    L.append(text)
    return "\n".join(L)


# ---------------------------------------------------------------------------
# 反馈 / 真实数据导入
# ---------------------------------------------------------------------------

def cmd_feedback(args: argparse.Namespace) -> int:
    project = Path(args.project_dir).expanduser().resolve()
    chapter = args.chapter
    verdict = args.verdict or ("misreport" if args.misreport else "note")
    kind = {
        "keep": "retention_keep",
        "rewrite": "retention_rewrite",
        "misreport": "retention_misreport",
    }.get(verdict, "retention_note")
    ev = {
        "kind": kind,
        "module": "retention",
        "chapter": chapter,
        "target": args.item or "",
        "value": args.verdict or verdict,
        "note": args.note or "",
    }
    p = cfg.append_feedback(project, ev)
    ledger = load_ledger(project)
    rec = ledger["chapters"].setdefault(str(chapter), {"chapter": chapter})
    if args.verdict in ("keep", "rewrite"):
        rec["author_verdict"] = args.verdict
        if args.note:
            rec["author_note"] = args.note
    rec.setdefault("feedback", []).append({k: v for k, v in ev.items() if k != "kind"} | {"kind": kind, "ts": now_bj()})
    save_ledger(project, ledger)
    print(f"[OK] 反馈已记录：{p}（kind={kind}）")
    return 0


def _parse_chapter_num(v: Any) -> Optional[int]:
    if isinstance(v, (int, float)):
        return int(v)
    m = re.search(r"(\d+)", str(v or ""))
    return int(m.group(1)) if m else None


def cmd_import(args: argparse.Namespace) -> int:
    project = Path(args.project_dir).expanduser().resolve()
    csv_path = Path(args.csv).expanduser().resolve()
    if not csv_path.exists():
        print(f"[FAIL] 找不到 CSV：{csv_path}")
        return 1
    raw = csv_path.read_text(encoding="utf-8-sig", errors="ignore")
    reader = csv.DictReader(raw.splitlines())
    aliases = {
        "chapter": ["chapter", "章", "章节", "章节号", "章号", "章节序号", "chapter_num"],
        "read_through": ["read_through", "读完率", "完读率", "读完", "章节读完率"],
        "follow": ["follow", "follow_rate", "追读率", "追更率", "追读", "追读比例"],
        "avg_time": ["avg_time", "平均阅读时长", "阅读时长", "平均时长"],
        "revenue": ["revenue", "收益", "订阅收益", "稿费", "收入"],
        "subscribe": ["subscribe", "订阅", "订阅数", "新增订阅"],
    }
    rows = []
    for r in reader:
        if not r:
            continue
        norm = {str(k or "").strip().lower(): v for k, v in r.items() if k is not None}
        def pick(names: List[str]) -> Any:
            for nm in names:
                if nm.lower() in norm and str(norm[nm.lower()]).strip() != "":
                    return norm[nm.lower()]
            return None
        ch = _parse_chapter_num(pick(aliases["chapter"]))
        if ch is None:
            continue
        rec: Dict[str, Any] = {}
        for key in ("read_through", "follow", "avg_time", "revenue", "subscribe"):
            val = pick(aliases[key])
            if val is not None:
                rec[key] = _to_float(val)
        if rec:
            rows.append((ch, rec))
    if not rows:
        print("[FAIL] CSV 没解析出任何章节数据。表头需含 章节/章号 + 读完率/追读率/平均阅读时长/收益 等。")
        return 2
    data = load_actual(project)
    data.update({"schema": "novel-style-forge/retention-actual@1", "source": str(csv_path),
                 "imported_at": now_bj(), "chapters": {}})
    for ch, rec in rows:
        data["chapters"][str(ch)] = rec
    write_json(actual_path(project), data)
    ledger = load_ledger(project)
    for ch, rec in rows:
        r = ledger["chapters"].setdefault(str(ch), {"chapter": ch})
        r.setdefault("actual", {}).update(rec)
    save_ledger(project, ledger)
    print(f"[OK] 已导入 {len(rows)} 章真实数据 → {actual_path(project)}")
    for ch, rec in rows[:8]:
        print(f"  - 第{ch}章：" + "，".join(f"{k}={v}" for k, v in rec.items()))
    return 0


# ---------------------------------------------------------------------------
# 单书校准
# ---------------------------------------------------------------------------

def _rank(vals: List[float]) -> List[float]:
    order = sorted(range(len(vals)), key=lambda i: vals[i])
    ranks = [0.0] * len(vals)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and vals[order[j + 1]] == vals[order[i]]:
            j += 1
        avg = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    return ranks


def _spearman(x: List[float], y: List[float]) -> float:
    if len(x) < 3 or len(x) != len(y):
        return 0.0
    rx, ry = _rank(x), _rank(y)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    dx = sum((a - mx) ** 2 for a in rx) ** 0.5
    dy = sum((b - my) ** 2 for b in ry) ** 0.5
    if dx == 0 or dy == 0:
        return 0.0
    return num / (dx * dy)


def _primary_metric(rec: Dict[str, Any]) -> Optional[Tuple[str, float]]:
    actual = rec.get("actual") or {}
    for k in ("follow", "read_through", "avg_time", "revenue"):
        if k in actual:
            try:
                return k, float(actual[k])
            except Exception:
                continue
    return None


def cmd_calibrate(args: argparse.Namespace) -> int:
    project = Path(args.project_dir).expanduser().resolve()
    if args.rollback:
        bak = Path(args.rollback).expanduser().resolve()
        if not bak.exists():
            print(f"[FAIL] 找不到备份：{bak}")
            return 1
        shutil.copy2(bak, profile_path(project))
        print(f"[OK] 已回滚权重档：{profile_path(project)} ← {bak}")
        return 0
    ledger = load_ledger(project)
    profile = load_profile(project)
    pairs = []
    metric_name = ""
    for k in sorted(ledger["chapters"], key=lambda x: int(x) if str(x).isdigit() else 0):
        rec = ledger["chapters"][k]
        if rec.get("source") != "assessment":
            continue
        pm = _primary_metric(rec)
        if not pm:
            continue
        if not metric_name:
            metric_name = pm[0]
        if pm[0] != metric_name:
            continue
        pairs.append((int(k), rec.get("scores") or {}, pm[1]))
    if len(pairs) < 8:
        print(f"[样本不足] 可用于校准的章节 {len(pairs)} 章（需≥8 章且同时有评估分与真实读者数据：追读率/读完率/平均阅读时长/收益）。")
        print("  先跑：retention.py score <项目> <章> + retention.py import <项目> <csv>；样本不足时权重保持先验，不硬调。")
        return 0
    ys = [p[2] for p in pairs]
    prior = dict(profile["weights"])
    corrs: Dict[str, float] = {}
    for iid in ITEM_IDS:
        xs = [(_to_float(p[1].get(iid), 0.0)) for p in pairs]
        corrs[iid] = round(_spearman(xs, ys), 3)
    factors = {iid: (0.35 + max(0.0, corrs[iid]) if corrs[iid] < 0.1 else 0.6 + corrs[iid]) for iid in ITEM_IDS}
    new_w = {iid: prior[iid] * factors[iid] for iid in ITEM_IDS}
    total = sum(new_w.values()) or 1.0
    new_w = {iid: round(v / total, 4) for iid, v in new_w.items()}
    # 修正四舍五入误差
    diff = round(1.0 - sum(new_w.values()), 4)
    if new_w:
        top = max(new_w, key=lambda k: new_w[k])
        new_w[top] = round(new_w[top] + diff, 4)
    low = [iid for iid, c in corrs.items() if c < 0.1]
    print(f"[校准] 样本 {len(pairs)} 章，指标 {metric_name}")
    print("  相关性（Spearman）：" + "，".join(f"{ITEM_BY_ID[i]['name']}={corrs[i]}" for i in ITEM_IDS))
    print("  新权重预览：" + "，".join(f"{ITEM_BY_ID[i]['name']}={new_w[i]:g}" for i in ITEM_IDS))
    if low:
        print("  低相关（<0.1，建议降权/退休候选）：" + "、".join(ITEM_BY_ID[i]["name"] for i in low))
    if not args.apply:
        print("  未加 --apply，未写入权重档。")
        return 0
    ts = datetime.now(BJ).strftime("%Y%m%d-%H%M%S")
    bak = profile_path(project).with_name(f"retention-profile.bak-{ts}.json")
    if profile_path(project).exists():
        shutil.copy2(profile_path(project), bak)
    else:
        write_json(bak, {**profile, "updated_at": now_bj()})
    new_version = int(profile.get("version") or 1) + 1
    profile["version"] = new_version
    profile["source"] = f"calibrated:{metric_name}"
    profile["calibrated_at"] = now_bj()
    profile["weights"] = new_w
    profile.setdefault("history", []).append({
        "version": new_version, "calibrated_at": now_bj(), "sample_chapters": len(pairs),
        "metric": metric_name, "correlations": corrs, "weights_before": prior,
        "weights_after": new_w, "backup": str(bak) if bak.exists() else "", "note": args.note or "",
    })
    save_profile(project, profile)
    print(f"[OK] 已校准权重档 v{new_version}（备份：{bak if bak.exists() else '首次无备份'}）")
    return 0


# ---------------------------------------------------------------------------
# 跨书规则进化
# ---------------------------------------------------------------------------

def _default_kb() -> Path:
    return SCRIPTS.parent.parent / "novel-direction-knowledge" / "retention"


def _kb_file(kb: Path) -> Path:
    return kb / "rules.json"


def _load_kb(kb: Path) -> Dict[str, Any]:
    d = load_json(_kb_file(kb), {}) or {}
    d.setdefault("schema", "novel-style-forge/retention-rules@1")
    d.setdefault("version", 0)
    d.setdefault("promoted", [])
    d.setdefault("candidates", [])
    d.setdefault("history", [])
    d.setdefault("updated_at", "")
    return d


def _detect_codes(records: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], Dict[str, List[int]], Dict[str, str]]:
    """返回 (每章命中codes, code→章列表, code→证据说明)"""
    per_ch: List[Dict[str, Any]] = []
    hits: Dict[str, List[int]] = defaultdict(list)
    notes: Dict[str, str] = {}
    recs = sorted([r for r in records if isinstance(r, dict) and isinstance(r.get("chapter"), int)], key=lambda x: x["chapter"])
    for i, r in enumerate(recs):
        ch = r["chapter"]
        sc = r.get("scores") or {}
        codes = {str(f.get("code")) for f in (r.get("flags") or []) if isinstance(f, dict) and f.get("code")}
        found = set()
        if "ZERO_PAYOFF_PASSIVE" in codes or (sc.get("payoff", 5) <= 1 and sc.get("protagonist_agency", 5) <= 1):
            found.add("ZERO_PAYOFF_PASSIVE")
            notes["ZERO_PAYOFF_PASSIVE"] = f"第{ch}章整章被动且零兑现"
        if "PAYOFF_CLAMPED" in codes or (sc.get("payoff", 0) >= 3 and sc.get("payoff_settlement", 5) <= 1):
            found.add("PAYOFF_CLAMPED")
            notes["PAYOFF_CLAMPED"] = f"第{ch}章爽点被无补偿掐灭"
        if "NO_RECOVERY_STREAK" in codes:
            found.add("NO_RECOVERY_STREAK")
            notes["NO_RECOVERY_STREAK"] = f"第{ch}章连续只埋不收"
        if "ZERO_PAYOFF_STREAK" in codes:
            found.add("ZERO_PAYOFF_STREAK")
            notes["ZERO_PAYOFF_STREAK"] = f"第{ch}章连续零兑现"
        if "LOW_PAYOFF_STREAK" in codes:
            found.add("LOW_PAYOFF_STREAK")
            notes["LOW_PAYOFF_STREAK"] = f"第{ch}章连续两章兑现偏低，爽点密度不足"
        if "OPENING_FLAT" in codes or (ch <= int((DEFAULTS.get("thresholds") or {}).get("opening_chapters", 3)) and sc.get("opening_hook", 5) <= float((DEFAULTS.get("thresholds") or {}).get("opening_flat_chapter_max", 2))):
            found.add("OPENING_FLAT")
            notes["OPENING_FLAT"] = f"第{ch}章黄金三章开篇平"
        if "SAME_HOOK_STREAK" in codes:
            found.add("SAME_HOOK_STREAK")
            notes["SAME_HOOK_STREAK"] = f"第{ch}章钩子同型疲劳"
        if "RULE_CONTRADICTION" in codes:
            found.add("RULE_CONTRADICTION")
            notes["RULE_CONTRADICTION"] = f"第{ch}章规则/账目口径冲突"
        if "READING_COST_HIGH" in codes or (sc.get("reading_cost", 5) <= 2 and "AUTO_LEDGER_MISMATCH" in codes):
            found.add("READING_COST_HIGH")
            notes["READING_COST_HIGH"] = f"第{ch}章读懂成本高"
        for code in sorted(found):
            hits[code].append(ch)
        # 自定义/新增检查项候选：非预设代码、非 AOTO 前缀
        custom = sorted(c for c in codes if c not in KNOWN_FLAG_CODES and not c.startswith("AUTO_"))
        for c in custom:
            hits[f"CUSTOM:{c}"].append(ch)
            notes.setdefault(f"CUSTOM:{c}", f"第{ch}章出现自定义标记 {c}")
        per_ch.append({"chapter": ch, "codes": found, "custom": custom})
    return per_ch, dict(hits), notes


def _extract_project(project: Path) -> Tuple[str, Dict[str, List[int]], Dict[str, str]]:
    ledger = load_ledger(project)
    pj = load_json(project / "project.json", {}) or {}
    book = str(pj.get("title") or project.name)
    recs = []
    for k, r in ledger["chapters"].items():
        if isinstance(r, dict):
            r = dict(r)
            if "chapter" not in r:
                r["chapter"] = _parse_chapter_num(k)
            if r.get("chapter"):
                recs.append(r)
    _, hits, notes = _detect_codes(recs)
    return book, hits, notes


def cmd_evolve(args: argparse.Namespace) -> int:
    kb = Path(args.kb).expanduser().resolve() if args.kb else _default_kb()
    kb_file = _kb_file(kb)
    if args.rollback_version is not None:
        if not args.confirm:
            print("拒绝：跨书规则回滚必须显式加 --confirm（防止误操作覆盖全局资产）")
            return 2
        bak = kb / "history" / f"rules-v{args.rollback_version}.json"
        if not bak.exists():
            print(f"[FAIL] 找不到历史版本：{bak}")
            return 1
        shutil.copy2(bak, kb_file)
        print(f"[OK] 已回滚跨书规则到 v{args.rollback_version}：{kb_file}")
        return 0
    projects = [Path(p).expanduser().resolve() for p in args.projects]
    if not projects:
        print("[FAIL] 至少给一个写作项目目录")
        return 2
    cur = _load_kb(kb)
    rules_defs = {r["id"]: r for r in DEFAULTS.get("rules", []) if isinstance(r, dict) and r.get("id")}
    # 收集所有项目的证据
    rule_evidence: Dict[str, Dict[str, Dict[str, Any]]] = defaultdict(dict)  # rule_id -> book -> {chapters}
    custom_notes: Dict[str, str] = {}
    for proj in projects:
        if not ledger_path(proj).exists():
            print(f"[skip] {proj}：尚无 world/retention-ledger.json（先跑 retention.py score）")
            continue
        book, hits, notes = _extract_project(proj)
        for code, chapters in hits.items():
            if code.startswith("CUSTOM:"):
                rid = "CUSTOM-" + code.split(":", 1)[1]
                rule_evidence[rid].setdefault(book, {"book": book, "chapters": []})["chapters"].extend(chapters)
                custom_notes[rid] = notes.get(code, "")
                continue
            for rid, rdef in rules_defs.items():
                if code in (rdef.get("detectors") or []):
                    rule_evidence[rid].setdefault(book, {"book": book, "chapters": []})["chapters"].extend(chapters)
    # 合并进 KB candidates
    cand_by_id = {c.get("id"): c for c in cur.get("candidates", []) if isinstance(c, dict) and c.get("id")}
    promoted_ids = {p.get("id") for p in cur.get("promoted", []) if isinstance(p, dict) and p.get("id")}
    for rid, by_book in rule_evidence.items():
        is_custom = rid.startswith("CUSTOM-")
        rdef = rules_defs.get(rid) or {}
        existing = cand_by_id.get(rid) or {}
        evidence = [{"book": b, "chapters": sorted(set(v["chapters"]))} for b, v in sorted(by_book.items())]
        for ev in existing.get("evidence") or []:
            if isinstance(ev, dict) and ev.get("book") not in by_book:
                evidence.append(ev)
        book_count = len({e.get("book") for e in evidence})
        total_ch = sum(len(e.get("chapters") or []) for e in evidence)
        min_books = int(rdef.get("min_books") or 3)
        ready = book_count >= min_books if not is_custom else total_ch >= 3
        if is_custom:
            name = rid.split("-", 1)[1]
            rule_txt = existing.get("rule") or f"【{name}】新弃读模式（{custom_notes.get(rid, '')}）：累计≥3次出现，建议新增为检查项候选（定义+正则信号+例子需人工补）。"
            action = existing.get("action") or "人工确认后新增检查项并做历史章节回归"
            condition = existing.get("condition") or f"自定义标记 {name} 反复出现"
        else:
            rule_txt = rdef.get("rule") or existing.get("rule") or rid
            action = rdef.get("action") or existing.get("action") or ""
            condition = rdef.get("condition") or existing.get("condition") or ""
        cand = {
            "id": rid,
            "type": "new_check_candidate" if is_custom else "rule",
            "condition": condition,
            "action": action,
            "rule": rule_txt,
            "evidence": evidence,
            "book_count": book_count,
            "count": total_ch,
            "min_books": min_books,
            "status": "ready" if ready else "candidate",
            "updated_at": now_bj(),
        }
        if rid in cand_by_id:
            cand["first_seen_at"] = existing.get("first_seen_at") or now_bj()
        else:
            cand["first_seen_at"] = now_bj()
        cand_by_id[rid] = cand
    cur["candidates"] = sorted(cand_by_id.values(), key=lambda c: (-int(c.get("book_count") or 0), str(c.get("id"))))
    print(f"[evolve] 扫描项目 {len(projects)} 个｜规则候选 {len(cur['candidates'])} 条")
    for c in cur["candidates"]:
        mark = "READY" if c.get("status") == "ready" else "候选"
        print(f"  - [{mark}] {c.get('id')}｜书 {c.get('book_count', 0)} 本 / 章次 {c.get('count', 0)}：{str(c.get('rule', ''))[:70]}")
    ready_list = [c for c in cur["candidates"] if c.get("status") == "ready" and c.get("id") not in promoted_ids]
    if not args.apply:
        print("  未加 --apply：只预览，KB 未写入。")
        return 0
    # 写候选（版本内）
    cur["updated_at"] = now_bj()
    if args.confirm and ready_list:
        old_version = int(cur.get("version") or 0)
        hist_dir = kb / "history"
        hist_dir.mkdir(parents=True, exist_ok=True)
        if kb_file.exists():
            shutil.copy2(kb_file, hist_dir / f"rules-v{old_version}.json")
        else:
            write_json(hist_dir / f"rules-v{old_version}.json", {
                "schema": "novel-style-forge/retention-rules@1", "version": old_version,
                "promoted": [], "candidates": [], "history": [], "updated_at": now_bj(),
            })
        new_version = old_version + 1
        cur["version"] = new_version
        promoted_ids_now = set(promoted_ids)
        keep_cands = []
        for c in cur["candidates"]:
            if c.get("status") == "ready" and c.get("id") not in promoted_ids_now:
                rec = dict(c)
                rec["status"] = "promoted"
                rec["version"] = new_version
                rec["promoted_at"] = now_bj()
                rec["hash"] = hashlib.sha256(json.dumps(rec, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:16]
                cur.setdefault("promoted", []).append(rec)
                cur["history"].append({"action": "promote", "version": new_version, "at": now_bj(),
                                       "rule_id": rec["id"], "book_count": rec.get("book_count"),
                                       "evidence": rec.get("evidence"), "hash": rec["hash"]})
                print(f"  ⬆ 晋升 {rec['id']} → v{new_version}（{rec.get('book_count')} 本，hash {rec['hash']}）")
            else:
                keep_cands.append(c)
        cur["candidates"] = keep_cands
        write_json(kb_file, cur)
        print(f"[OK] 已写入知识库 v{new_version}：{kb_file}（历史备份 history/rules-v{old_version}.json）")
    else:
        write_json(kb_file, cur)
        print(f"[OK] 已写入候选（未晋升，版本 v{cur.get('version', 0)}）：{kb_file}")
        if ready_list and not args.confirm:
            print("  有 READY 规则，但晋升必须显式加 --confirm（人工确认门禁）。")
    return 0


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_report(project: Path) -> Dict[str, Any]:
    """把账本汇总成一页总览（只汇总，不改分数、不重算结论）。"""
    project = Path(project).expanduser().resolve()
    ledger = load_ledger(project)
    chapters = ledger.get("chapters") or {}
    keys = sorted((k for k in chapters if str(k).isdigit()), key=int)
    rows: List[Dict[str, Any]] = []
    for k in keys:
        c = chapters[k]
        rows.append({
            "chapter": int(k), "title": c.get("title") or "", "index": c.get("index"),
            "level": c.get("level") or "", "source": c.get("source") or "",
            "assessor": c.get("assessor") or "", "hook_type": c.get("hook_type") or "",
            "summary": c.get("summary") or "",
            "flags": [{"code": f.get("code"), "severity": f.get("severity"), "note": f.get("note")}
                      for f in (c.get("flags") or []) if isinstance(f, dict)],
            "compensation_due": bool(c.get("compensation_due")),
            "has_p0": bool(c.get("has_p0")),
            "author_verdict": c.get("author_verdict") or "",
            "actual": c.get("actual") or {},
        })
    idxs = [float(r["index"]) for r in rows if r.get("index") is not None]
    levels: Dict[str, int] = {}
    for r in rows:
        levels[r["level"]] = levels.get(r["level"], 0) + 1
    flag_codes: Counter = Counter()
    for r in rows:
        for f in r["flags"]:
            flag_codes[f.get("code") or "NOTE"] += 1
    assessed = sum(1 for r in rows if r.get("source") not in ("auto_draft", "", None))
    summary = {
        "chapters": len(rows),
        "assessed": assessed,
        "drafts": len(rows) - assessed,
        "avg_index": round(sum(idxs) / len(idxs), 1) if idxs else None,
        "min_index": min(idxs) if idxs else None,
        "max_index": max(idxs) if idxs else None,
        "levels": levels,
        "compensation_due": sum(1 for r in rows if r["compensation_due"]),
        "p0": sum(1 for r in rows if r["has_p0"]),
        "flag_codes": dict(flag_codes.most_common()),
        "with_real_data": sum(1 for r in rows if r.get("actual")),
    }
    return {
        "schema": "novel-style-forge/retention-report@1", "version": VERSION,
        "generated_at": now_bj(), "project": project.name,
        "profile_version": (load_profile(project) or {}).get("version"),
        "summary": summary, "chapters": rows,
        "note": "分数口径：自动草稿（source=auto_draft）只作线索、不可当选稿结论；结论以填了 retention.assessment.json 的冷读评估为准。",
    }


def render_report_md(rep: Dict[str, Any]) -> str:
    s = rep["summary"]
    L = [f"# 读者体验 · 追读体检总览 · {rep['project']}", "",
         f"> retention.py v{rep['version']} · {rep['generated_at']} · 权重档 v{rep.get('profile_version')}", "",
         f"- 体检章数 {s['chapters']}：已冷读 {s['assessed']} ｜ 仅自动草稿 {s['drafts']}",
         f"- 追读指数 均 {s['avg_index']}（{s['min_index']}–{s['max_index']}）｜ 等级分布 {s['levels']}",
         f"- 补偿债 {s['compensation_due']} 章 ｜ P0 {s['p0']} 章 ｜ 有真实读者数据 {s['with_real_data']} 章", "",
         "| 章 | 标题 | 指数 | 等级 | 来源 | 红黄灯 | 补偿债 |", "|---|---|---|---|---|---|---|"]
    for r in rep["chapters"]:
        fl = "；".join(f"{f.get('severity')} {f.get('code')}" for f in r["flags"]) or "—"
        src = "自动草稿" if r["source"] == "auto_draft" else "已冷读"
        L.append(f"| {r['chapter']} | {r['title']} | {r['index']} | {r['level']} | {src} | {fl} | {'是' if r['compensation_due'] else '—'} |")
    L += ["", f"> {rep['note']}", ""]
    return "\n".join(L)


def render_report_html(rep: Dict[str, Any]) -> str:
    s = rep["summary"]
    cls = {"稳追": "ok", "可追": "ok", "危险": "warn", "重写": "bad"}
    trend = []
    for r in rep["chapters"]:
        v = float(r.get("index") or 0)
        width = max(2.0, min(100.0, v))
        trend.append(
            f"<div class='bar-row'><span class='bar-l'>第{r['chapter']}章</span>"
            f"<span class='bar-t'><i class='fill {cls.get(r['level'], 'warn')}' style='width:{width}%'></i></span>"
            f"<span class='bar-v'>{r['index']}</span></div>"
        )
    rows = []
    for r in rep["chapters"]:
        fl = "".join(f"<span class='tag {('p0' if f.get('severity') == 'P0' else '')}'>{f.get('severity')} {f.get('code')}</span>"
                     for f in r["flags"]) or "<span class='muted'>—</span>"
        src = "自动草稿" if r["source"] == "auto_draft" else "已冷读"
        rows.append(
            f"<tr><td>{r['chapter']}</td><td>{r['title']}</td>"
            f"<td class='{cls.get(r['level'], 'warn')}'><b>{r['index']}</b></td><td>{r['level']}</td>"
            f"<td>{src}</td><td>{r['hook_type'] or '—'}</td><td>{fl}</td>"
            f"<td>{'是' if r['compensation_due'] else '—'}</td><td class='txt'>{r['summary']}</td></tr>"
        )
    body = f"""
<header><h1>📖 读者体验 · 追读体检总览</h1>
<p>{rep['project']} ｜ 生成 {rep['generated_at']} ｜ 权重档 v{rep.get('profile_version')}</p>
<p>口径：评分是体温计，不是文学裁判；自动草稿只作线索，结论以冷读评估为准。</p></header>
<div class="stats">
<div class="stat"><b>{s['chapters']}</b><span>体检章数</span></div>
<div class="stat"><b>{s['assessed']}/{s['chapters']}</b><span>已冷读</span></div>
<div class="stat"><b>{s['avg_index']}</b><span>平均追读指数</span></div>
<div class="stat"><b>{s['p0']}</b><span>P0 章</span></div>
<div class="stat"><b>{s['compensation_due']}</b><span>补偿债章</span></div>
<div class="stat"><b>{s['with_real_data']}</b><span>有真实数据</span></div>
</div>
<section><h2>📉 追读指数走势</h2>{''.join(trend)}
<p class="muted">绿=稳追/可追（≥65）｜黄=危险（50–64）｜红=重写（&lt;50）。柱长按指数百分比，仅示意相对高低。</p></section>
<section><h2>🧾 逐章体检</h2><div class="scroll"><table><thead><tr><th>章</th><th>标题</th><th>指数</th><th>等级</th><th>来源</th><th>钩子</th><th>红黄灯</th><th>补偿债</th><th>一句话诊断</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></div></section>
<section><h2>🛠️ 怎么把它变成结论</h2><ol>
<li>每章先跑 <code>retention.py doctor &lt;项目&gt; &lt;章&gt;</code> 生成冷读提示词。</li>
<li>按提示词填 <code>chapters/第N章-*/retention.assessment.json</code>（八项 0–5 + ≤30 字原文证据 + 读者画像 + 最小改法）。</li>
<li>跑 <code>retention.py score &lt;项目&gt; &lt;章&gt;</code>，本页重跑 <code>report</code> 即更新；来源从「自动草稿」变「已冷读」。</li>
<li>有番茄后台数据时跑 <code>retention.py import</code>，≥8 章 + 真实数据才允许 <code>calibrate</code> 调权。</li>
</ol>
<p class="muted">{rep['note']}</p></section>
"""
    return f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"/><meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>读者体验 · 追读体检总览 · {rep['project']}</title><style>
:root{{--ink:#1f2933;--muted:#6b7280;--line:#d9d2c3;--paper:#fbf8f1;--card:#fffdf8;--accent:#7c4a2d;--gold:#a87932;--ok:#1f7a4d;--warn:#b45309;--bad:#b91c1c}}
body{{margin:0;background:var(--paper);color:var(--ink);font-family:"Noto Sans SC","Microsoft YaHei",system-ui,sans-serif;line-height:1.7}}
.wrap{{max-width:1140px;margin:0 auto;padding:22px 16px 56px}}
header{{background:linear-gradient(135deg,#241f19,#5b3a26 55%,#8a5a33);color:#fff8ea;border-radius:16px;padding:22px 24px}}
header h1{{margin:0 0 8px;font-size:26px}}header p{{margin:4px 0;color:#f3e6d3;font-size:13px}}
.stats{{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:10px;margin:14px 0}}
.stat{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px;text-align:center}}
.stat b{{display:block;font-size:22px;color:var(--accent)}}.stat span{{font-size:12px;color:var(--muted)}}
section{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 18px;margin:14px 0}}
h2{{font-size:18px;color:#4b2f1c;margin:6px 0 10px;border-left:5px solid var(--gold);padding-left:10px}}
.bar-row{{display:flex;align-items:center;gap:8px;margin:3px 0;font-size:12px}}
.bar-l{{width:56px;color:var(--muted)}}.bar-t{{flex:1;background:#efe6d6;border-radius:999px;height:12px;overflow:hidden}}
.fill{{display:block;height:12px;border-radius:999px}}.fill.ok{{background:#3f9d6b}}.fill.warn{{background:#d08a1e}}.fill.bad{{background:#c0392b}}
.bar-v{{width:34px;text-align:right;color:#4b2f1c;font-weight:700}}
.scroll{{overflow-x:auto}}table{{width:100%;border-collapse:collapse;font-size:12.5px}}
th,td{{border-bottom:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}}
th{{background:#f5eddf;color:#5a4634}}td.ok{{color:var(--ok)}}td.warn{{color:var(--warn)}}td.bad{{color:var(--bad)}}
td.txt{{font-size:12px;color:#4b3a2a}}.tag{{display:inline-block;padding:0 6px;border-radius:999px;background:#f1e6d3;color:#6d4528;font-size:11px;margin:0 2px 2px 0}}
.tag.p0{{background:#fbe3e0;color:var(--bad)}}.muted{{color:var(--muted);font-size:12px}}
ol,ul{{margin:6px 0;padding-left:20px}}code{{background:#f3eadb;padding:1px 5px;border-radius:5px;font-size:12px}}
footer{{font-size:12px;color:var(--muted);margin-top:16px}}
</style></head><body><div class="wrap">{body}
<footer>novel-style-forge · retention v{VERSION} ｜ 自包含 HTML5，无外部依赖 ｜ <a href="../index.html">返回项目总入口</a></footer>
</div></body></html>"""


def cmd_report(args: argparse.Namespace) -> int:
    project = Path(args.project_dir).expanduser().resolve()
    rep = build_report(project)
    out = Path(args.out).expanduser() if getattr(args, "out", "") else (project / "retention")
    out.mkdir(parents=True, exist_ok=True)
    stem = "retention-map"
    write_json(out / f"{stem}.json", rep)
    md_text = render_report_md(rep)
    try:
        import report_policy as _rp
        md_text = _rp.inject_md(md_text, "retention")
    except Exception:
        pass
    (out / f"{stem}.md").write_text(md_text, encoding="utf-8")
    (out / f"{stem}.html").write_text(render_report_html(rep), encoding="utf-8")
    s = rep["summary"]
    print(f"追读体检总览：{s['chapters']} 章 ｜ 已冷读 {s['assessed']} ｜ 平均 {s['avg_index']} ｜ P0 {s['p0']} 章 ｜ 补偿债 {s['compensation_due']} 章")
    print(f"输出：{out / stem}.{{json,md,html}}")
    return 0


def cmd_auto(args: argparse.Namespace) -> int:
    project = Path(args.project_dir).expanduser().resolve()
    sig = compute_auto(project, args.chapter)
    ch_dir = find_chapter(project, args.chapter)
    assert ch_dir is not None
    write_json(ch_dir / "retention.auto.json", sig)
    print(f"[OK] 自动信号 → {ch_dir / 'retention.auto.json'}")
    print(f"  字数 {sig['chars']}｜对白 {sig['metrics']['dialogue_ratio']}｜问答字频 {sig['metrics']['qa_char_per_1000']}/千字｜重复短语 {sig['metrics']['repeated_phrases']}")
    print(f"  开篇冲突词：{sig['opening']['conflict_hits'] or '无'}｜末尾钩子词：{sig['ending']['hook_hits'] or '无'}（{sig['ending']['hook_type_guess']}）")
    print(f"  伏笔：埋{len(sig['continuity']['planted_this_chapter'])} 收{len(sig['continuity']['recovered_this_chapter'])} 推进{len(sig['continuity']['advanced_this_chapter'])}｜账本不一致 {sig['ledger']['mismatch_count']}")
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    project = Path(args.project_dir).expanduser().resolve()
    ch_dir = find_chapter(project, args.chapter)
    if ch_dir is None:
        print(f"[FAIL] 找不到第 {args.chapter} 章目录")
        return 1
    prompt = build_prompt(project, args.chapter)
    p = ch_dir / "retention-prompt.md"
    p.write_text(prompt, encoding="utf-8")
    print(f"[OK] 冷读提示词 → {p}")
    if load_assessment(project, args.chapter):
        res = score_chapter(project, args.chapter, write=True)
        print(res["md"])
        print(f"[OK] 体检卡 → {ch_dir / 'retention.md'}")
    else:
        print(f"  下一步：按 {p.name} 填 {ch_dir / 'retention.assessment.json'}，再跑 `retention.py score \"{project}\" {args.chapter}`")
    return 0


def cmd_score(args: argparse.Namespace) -> int:
    project = Path(args.project_dir).expanduser().resolve()
    try:
        res = score_chapter(project, args.chapter, write=True)
    except FileNotFoundError as e:
        print(f"[FAIL] {e}")
        return 1
    print(res["md"])
    print(f"[OK] 已写 {res['chapter_dir'] / 'retention.md'}")
    rec = res["record"]
    if args.strict and rec.get("has_p0"):
        return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="retention", description="追读体检与自我进化：自动信号/冷读评估/体检卡/真实数据校准/跨书规则")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("auto", help="只算自动信号")
    p.add_argument("project_dir")
    p.add_argument("chapter", type=int)
    p.set_defaults(func=cmd_auto)

    p = sub.add_parser("doctor", help="写冷读提示词；有评估则出体检卡")
    p.add_argument("project_dir")
    p.add_argument("chapter", type=int)
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("score", help="合并评估/草稿，写体检卡与追踪账本")
    p.add_argument("project_dir")
    p.add_argument("chapter", type=int)
    p.add_argument("--strict", action="store_true", help="有 P0 时返回 1")
    p.set_defaults(func=cmd_score)

    p = sub.add_parser("report", help="汇总账本 → retention-map.{json,md,html} 总览页")
    p.add_argument("project_dir")
    p.add_argument("--out", default="", help="输出目录（默认 <项目>/retention；拆解项目可指向 <deep-dive>/retention）")
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("feedback", help="记录作者判定/误报")
    p.add_argument("project_dir")
    p.add_argument("chapter", type=int)
    p.add_argument("--verdict", choices=["keep", "rewrite", "pending"], default="")
    p.add_argument("--item", default="", help="检查项 id 或 flag code（误报时填）")
    p.add_argument("--note", default="")
    p.add_argument("--misreport", action="store_true", help="记一次检查项误报")
    p.set_defaults(func=cmd_feedback)

    p = sub.add_parser("import", help="导入真实读者数据 CSV（章节读完率/追读率/平均时长/收益）")
    p.add_argument("project_dir")
    p.add_argument("csv")
    p.set_defaults(func=cmd_import)

    p = sub.add_parser("calibrate", help="按真实数据相关性调单书权重（需≥8章）")
    p.add_argument("project_dir")
    p.add_argument("--apply", action="store_true")
    p.add_argument("--rollback", default="", help="从备份恢复权重档")
    p.add_argument("--note", default="")
    p.set_defaults(func=cmd_calibrate)

    p = sub.add_parser("evolve", help="跨书规则候选→≥3本晋升/回滚")
    p.add_argument("projects", nargs="*")
    p.add_argument("--kb", default="", help="知识库目录（默认 novel-direction-knowledge/retention）")
    p.add_argument("--apply", action="store_true", help="写入 KB（候选）；晋升仍需 --confirm")
    p.add_argument("--confirm", action="store_true", help="人工确认晋升/回滚")
    p.add_argument("--rollback-version", type=int, default=None)
    p.set_defaults(func=cmd_evolve)
    return ap


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args) or 0)


if __name__ == "__main__":
    raise SystemExit(main())