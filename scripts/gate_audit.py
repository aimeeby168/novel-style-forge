#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gate_audit.py — 章节门禁审计 2.0

在旧 audit 基础上增加：
  - 七道去 AI 味门禁 A–G（禁用词/套路句式/情绪告知/节奏/对白/章末升华/旁白侵入）
  - 六项一致性门禁（读取 consistency.json；任意两项 warn/fail 即不交稿）
  - 微动作复读、长段、提示语密度、对白长句、排比链、重复短语、标点检查
  - 项目白名单与 terminology.json 术语/称谓检查
  - 删除比例上限（15% / 25% / 35%）与严重度
  - 备份、可选标点规范化输出、HTML 单页报告
"""
from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import style_forge as sf

MICRO_ACTIONS = [
    "了一下", "了一眼", "了一会", "了一口气", "了三下", "了一圈",
    "顿了顿", "抿了抿", "扯了扯", "挑了挑眉", "点了点头", "摇了摇头",
    "叹了口气", "愣了一下", "停了一下", "怔了一下", "笑了一下",
]
DIALOGUE_TAGS = [
    "说道", "问道", "答道", "笑道", "喊道", "叫道", "低声说", "冷冷地说",
    "淡淡道", "轻声道", "沉声道", "开口道", "回答说", "解释道",
]
UPLIFT_PATTERNS = [
    r"这一刻", r"终于明白", r"原来.{0,8}才是", r"命运的齿轮", r"人生的意义",
    r"成长的代价", r"救赎", r"从此以后", r"或许.{0,12}答案", r"这一切.{0,8}值得",
    r"未来.{0,8}可期", r"希望.{0,8}在前方",
]
NARRATOR_PATTERNS = [
    r"其实[，,]?", r"显然[，,]?", r"毫无疑问", r"不得不说", r"众所周知",
    r"换句话说", r"也就是说", r"这意味着", r"他不知道的是", r"她不知道的是",
    r"与此同时[，,]?", r"值得一提的是",
]
CONSISTENCY_KEYS = [
    ("plot_logic", "剧情逻辑：事件有前因，决定有触发，变化有后果"),
    ("character_goal", "人物目标：主角本章想做什么，中途是否无故漂移"),
    ("emotion_relationship", "情绪与关系：情绪有来路，关系温度与上一场对得上"),
    ("body_information", "身体与信息：伤势、疲劳、秘密、误会、已知信息没有丢"),
    ("scene_transition", "场景与转场：读者不迷路，上一场余力带到下一场"),
    ("chapter_end", "章末承接：收在变化/钩子上，下一章第一拍能接住"),
]


def load_project(project_arg: Optional[str]) -> Tuple[Optional[Path], Dict[str, Any], Optional[Dict[str, Any]], Dict[str, Any]]:
    if not project_arg:
        return None, {}, None, {}
    project_dir = Path(project_arg).expanduser().resolve()
    pj_path = project_dir / "project.json"
    if not pj_path.exists():
        raise FileNotFoundError(f"找不到 project.json: {pj_path}")
    pj = sf.load_json(pj_path)
    if not isinstance(pj, dict):
        pj = {}
    profile_path = project_dir / pj.get("style", {}).get("profile_path", "style/style-profile.json")
    profile = sf.load_json(profile_path) if profile_path.exists() else None
    roles_path = project_dir / "roles" / "roles.json"
    roles_data = sf.load_json(roles_path) if roles_path.exists() else {}
    if not isinstance(roles_data, dict):
        roles_data = {}
    return project_dir, pj, profile, roles_data


def whitelist_terms(project_dir: Optional[Path], pj: Dict[str, Any], cli_whitelist: str) -> List[str]:
    terms: List[str] = []
    for source in (pj.get("rules", {}).get("whitelist", []) if pj else [],):
        terms.extend(str(x) for x in source if x)
    if project_dir:
        wl_file = project_dir / ".deslop-whitelist"
        if wl_file.exists():
            for line in sf.read_text(wl_file).splitlines():
                line = line.strip()
                if line and not line.startswith("#"):
                    terms.append(line)
    if cli_whitelist:
        terms.extend(x.strip() for x in re.split(r"[,，\n]", cli_whitelist) if x.strip())
    return list(dict.fromkeys(terms))


def filter_hits(hits: List[Dict[str, Any]], whitelist: Sequence[str]) -> Tuple[List[Dict[str, Any]], int]:
    if not whitelist:
        return hits, 0
    kept: List[Dict[str, Any]] = []
    removed = 0
    for h in hits:
        snippet = str(h.get("snippet", ""))
        if any(w and w in snippet for w in whitelist):
            removed += 1
            continue
        kept.append(h)
    return kept, removed


def analyze_extra(text: str) -> Dict[str, Any]:
    paragraphs = sf.split_paragraphs(text)
    chars = max(1, sf.count_chars(text))

    micro_total, micro_hits = sf.count_phrase_occurrences(text, MICRO_ACTIONS)
    long_paras = [{"index": i + 1, "chars": sf.count_chars(p), "snippet": p[:70] + ("…" if len(p) > 70 else "")}
                  for i, p in enumerate(paragraphs) if sf.count_chars(p) > 100]

    dialogues = [m.group(0) for m in sf.extract_dialogues(text)]
    dialogue_lens = [sf.count_chars(d) for d in dialogues]
    long_dialogues = [{"chars": n, "text": d[:80]} for d, n in zip(dialogues, dialogue_lens) if n > 35]

    tag_total, _ = sf.count_phrase_occurrences(text, DIALOGUE_TAGS)

    sentences: List[str] = []
    for p in paragraphs:
        sentences.extend(sf.split_sentences(p))
    comma_chains = [{"commas": s.count("，") + s.count(","), "snippet": s[:70]}
                    for s in sentences if (s.count("，") + s.count(",")) >= 4]

    # 连续排比：连续 3 句以相同 2 字开头，或连续 3 个短分句结构相近
    parallel_runs: List[Dict[str, Any]] = []
    run_start = 0
    run_len = 1
    for i in range(1, len(sentences)):
        prev_head = sf.clean_text(sentences[i - 1])[:2]
        cur_head = sf.clean_text(sentences[i])[:2]
        if len(prev_head) == 2 and prev_head == cur_head:
            run_len += 1
        else:
            if run_len >= 3:
                parallel_runs.append({"start": run_start, "length": run_len, "snippet": sentences[run_start][:70]})
            run_start = i
            run_len = 1
    if run_len >= 3:
        parallel_runs.append({"start": run_start, "length": run_len, "snippet": sentences[run_start][:70]})

    # 重复 5 字短语
    joined = re.sub(r"[^\u4e00-\u9fffA-Za-z0-9]", "", text)
    grams = Counter(joined[i:i + 5] for i in range(max(0, len(joined) - 4)))
    func_chars = set("的了是在和就也很都而及与着把被这那有一个不我你他她它")
    repeated = []
    for g, c in grams.most_common(80):
        if c >= 4 and sum(1 for ch in g if ch in func_chars) <= 2:
            repeated.append({"phrase": g, "count": c})
        if len(repeated) >= 8:
            break

    # 章末升华候选
    last_para = paragraphs[-1] if paragraphs else ""
    last_sentences = sf.split_sentences(last_para)
    last_sentence = last_sentences[-1] if last_sentences else last_para[-120:]
    uplift_hits = [pat for pat in UPLIFT_PATTERNS if re.search(pat, last_sentence)]

    narrator_count = sum(len(re.findall(pat, text)) for pat in NARRATOR_PATTERNS)

    # 标点建议
    punct = {
        "ascii_comma_cn": len(re.findall(r"[\u4e00-\u9fff],[\u4e00-\u9fff]", text)),
        "ascii_excl_cn": len(re.findall(r"[\u4e00-\u9fff]![\u4e00-\u9fff]?", text)),
        "ascii_quest_cn": len(re.findall(r"[\u4e00-\u9fff]\?[\u4e00-\u9fff]?", text)),
        "three_dots": len(re.findall(r"\.{3,}", text)),
        "repeat_excl": len(re.findall(r"！{2,}", text)),
        "repeat_quest": len(re.findall(r"？{2,}", text)),
        "space_before_punct": len(re.findall(r"\s+[，。！？；：、]", text)),
    }

    return {
        "micro_action": {
            "count": micro_total,
            "per_1000": sf.rate_per_1000(micro_total, chars),
            "hits": [{"line": h["line"], "phrase": h["phrase"], "snippet": h["snippet"]} for h in micro_hits[:20]],
        },
        "long_paragraphs": long_paras,
        "dialogue": {
            "count": len(dialogues),
            "avg_chars": round(sum(dialogue_lens) / len(dialogue_lens), 1) if dialogue_lens else 0.0,
            "long_count": len(long_dialogues),
            "long_ratio": round(len(long_dialogues) / len(dialogues), 3) if dialogues else 0.0,
            "long_samples": long_dialogues[:10],
            "tag_count": tag_total,
            "tag_per_1000": sf.rate_per_1000(tag_total, chars),
        },
        "comma_chains": comma_chains[:20],
        "parallel_runs": parallel_runs[:10],
        "repeated_phrases": repeated,
        "last_sentence": last_sentence[:160],
        "uplift_hits": uplift_hits,
        "narrator_intrusion_count": narrator_count,
        "narrator_intrusion_per_1000": sf.rate_per_1000(narrator_count, chars),
        "punctuation": punct,
    }


def normalize_punctuation(text: str) -> str:
    """保守规范化：只处理中文语境下明显的半角标点与省略号，不改引号与内容。"""
    out = text.replace("\r\n", "\n")
    out = re.sub(r"\.{3,}", "……", out)
    out = re.sub(r"(?<=[\u4e00-\u9fff]),(?=[\u4e00-\u9fff])", "，", out)
    out = re.sub(r"(?<=[\u4e00-\u9fff])!(?=[\u4e00-\u9fff]?)", "！", out)
    out = re.sub(r"(?<=[\u4e00-\u9fff])\?(?=[\u4e00-\u9fff]?)", "？", out)
    out = re.sub(r"！{2,}", "！", out)
    out = re.sub(r"？{2,}", "？", out)
    out = re.sub(r"[ \t]+([，。！？；：、])", r"\1", out)
    out = re.sub(r"[ \t]{2,}", " ", out)
    return out


def load_terminology(project_dir: Optional[Path]) -> Dict[str, Any]:
    if not project_dir:
        return {}
    p = project_dir / "world" / "terminology.json"
    if not p.exists():
        return {}
    data = sf.load_json(p)
    return data if isinstance(data, dict) else {}


def scan_terminology(text: str, term_data: Dict[str, Any]) -> List[Dict[str, Any]]:
    hits: List[Dict[str, Any]] = []
    for term in term_data.get("terms", []) or []:
        if not isinstance(term, dict):
            continue
        canonical = term.get("canonical", "")
        for variant in term.get("variants", []) or []:
            if not variant or variant == canonical:
                continue
            start = 0
            while True:
                idx = text.find(variant, start)
                if idx < 0:
                    break
                hits.append({
                    "line": sf.line_no(text, idx), "phrase": variant, "canonical": canonical,
                    "snippet": sf.snippet_at(text, idx), "severity": "warn",
                    "note": f"术语变体，建议统一为「{canonical}」",
                })
                start = idx + len(variant)
        for forbidden in term.get("forbidden", []) or []:
            if not forbidden:
                continue
            start = 0
            while True:
                idx = text.find(forbidden, start)
                if idx < 0:
                    break
                hits.append({
                    "line": sf.line_no(text, idx), "phrase": forbidden, "canonical": canonical,
                    "snippet": sf.snippet_at(text, idx), "severity": "error",
                    "note": f"禁用写法；请改为「{canonical}」",
                })
                start = idx + len(forbidden)
    hits.sort(key=lambda x: (x["line"], x["phrase"]))
    return hits


def load_consistency(path_arg: str, chapter_path: Path) -> Tuple[Optional[Path], Optional[Dict[str, Any]]]:
    candidates: List[Path] = []
    if path_arg:
        candidates.append(Path(path_arg).expanduser().resolve())
    candidates.extend([
        chapter_path.parent / "consistency.json",
        chapter_path.parent / "consistency-review.json",
    ])
    for p in candidates:
        if p.exists():
            data = sf.load_json(p)
            return p, data if isinstance(data, dict) else {}
    return None, None


def evaluate_consistency(path: Optional[Path], data: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    rows: List[Dict[str, Any]] = []
    if data is None:
        for key, label in CONSISTENCY_KEYS:
            rows.append({"key": key, "label": label, "status": "pending", "note": "尚未人工/模型复核"})
        return {
            "path": None,
            "status": "PENDING_MANUAL",
            "unstable_count": None,
            "blocked": False,
            "rows": rows,
            "summary": "缺少 consistency.json：六项一致性尚未复核，不视为通过。",
        }
    unstable = 0
    pending_count = 0
    for key, label in CONSISTENCY_KEYS:
        raw = data.get(key, "pending")
        if isinstance(raw, dict):
            status = str(raw.get("status", "pending")).lower()
            note = str(raw.get("note", ""))
        else:
            status = str(raw).lower()
            note = ""
        if status not in ("pass", "warn", "fail", "pending"):
            status = "pending"
        if status == "pending":
            pending_count += 1
        if status in ("warn", "fail"):
            unstable += 1
        rows.append({"key": key, "label": label, "status": status, "note": note})
    if pending_count:
        status = "PENDING_MANUAL"
        summary = f"六项一致性中还有 {pending_count} 项未复核（pending），不视为通过。"
        blocked = False
    elif unstable >= 2:
        status = "FAIL"
        summary = f"六项一致性中有 {unstable} 项不稳（warn/fail），达到阻断条件（≥2 项）。"
        blocked = True
    elif unstable == 1:
        status = "WARN"
        summary = "六项一致性中有 1 项不稳，建议修正后再交稿。"
        blocked = False
    else:
        status = "PASS"
        summary = "六项一致性全部通过。"
        blocked = False
    return {
        "path": str(path) if path else None,
        "status": status,
        "unstable_count": unstable,
        "pending_count": pending_count,
        "blocked": blocked,
        "rows": rows,
        "summary": summary,
    }


def status_from_counts(fail: bool, warn: bool) -> str:
    if fail:
        return "FAIL"
    if warn:
        return "WARN"
    return "PASS"


def build_gates(
    counts: Dict[str, Any],
    drift: Optional[Dict[str, Any]],
    extra: Dict[str, Any],
    metrics: Dict[str, Any],
    max_emotion: float,
) -> List[Dict[str, Any]]:
    gates: List[Dict[str, Any]] = []

    # A 禁用词/术语
    a_fail = counts["banned"] > 0 or counts["terminology_error"] > 0
    a_warn = counts["terminology_variant"] > 0
    gates.append({
        "code": "A", "name": "禁用词与术语替换",
        "status": status_from_counts(a_fail, a_warn),
        "detail": f"自定义禁用 {counts['banned']} 处；术语禁用 {counts['terminology_error']} 处；术语变体 {counts['terminology_variant']} 处；白名单豁免 {counts['whitelist_removed']} 处",
        "action": "P0：全部改为项目允许写法；专名/设定词请加入白名单或 terminology.json。",
    })

    # B 套路句式
    cliche_density = counts["cliche_per_1000"]
    b_fail = cliche_density >= 5.0
    b_warn = cliche_density >= 2.0
    gates.append({
        "code": "B", "name": "套路句式与 AI 辞藻",
        "status": status_from_counts(b_fail, b_warn),
        "detail": f"套路短语 {counts['cliche_total']} 处（{cliche_density}/千字）",
        "action": "P1：删除/改写五味杂陈、嘴角上扬、眼中闪过、不是…而是、命运齿轮等。",
    })

    # C 告知而非呈现
    emo_density = counts["emotion_label_per_1000"]
    c_fail = emo_density > max_emotion * 2.0
    c_warn = emo_density > max_emotion
    gates.append({
        "code": "C", "name": "情绪呈现（Show, don't tell）",
        "status": status_from_counts(c_fail, c_warn),
        "detail": f"情绪标签化 {counts['emotion_label']} 处（{emo_density}/千字，项目阈值 {max_emotion}/千字）",
        "action": "P1：把“他很痛苦/绝望”改成动作、物件、停顿、潜台词；至少改掉 1/3 的直白句。",
    })

    # D 节奏变化
    if drift:
        d_score = drift["score"]
        d_fail = d_score >= 60
        d_warn = d_score >= 40
        d_detail = f"表层漂移分 {d_score}/100（{drift['level']}）"
    else:
        cv = float(metrics.get("sentence_len_cv", 0.0))
        d_fail = cv < 0.15
        d_warn = cv < 0.25
        d_detail = f"无风格基线；句长 CV={cv}（低于 0.15 视为过均匀）"
    long_para_count = len(extra["long_paragraphs"])
    if long_para_count >= 3 and not d_warn:
        d_warn = True
    gates.append({
        "code": "D", "name": "节奏变化与段落呼吸",
        "status": status_from_counts(d_fail, d_warn),
        "detail": f"{d_detail}；长段(>100字) {long_para_count} 段；微动作复读 {extra['micro_action']['count']} 处（{extra['micro_action']['per_1000']}/千字）",
        "action": "P2：长短句交错、允许独句成段；长段按镜头/动作/新线索断开；删掉一半微动作补语。",
    })

    # E 对白自然度
    dlg = extra["dialogue"]
    if dlg["count"] == 0:
        e_status = "PASS"
        e_fail = e_warn = False
    else:
        e_fail = dlg["long_ratio"] > 0.35
        e_warn = dlg["long_ratio"] > 0.20
        e_status = status_from_counts(e_fail, e_warn)
    gates.append({
        "code": "E", "name": "对白自然度",
        "status": e_status,
        "detail": f"对白 {dlg['count']} 句，平均 {dlg['avg_chars']} 字；>35 字长台词 {dlg['long_count']} 句（{sf.pct(dlg['long_ratio'])}）；提示语 {dlg['tag_count']} 次（{dlg['tag_per_1000']}/千字）",
        "action": "P1：拆短长台词，加入停顿/打断/答非所问；提示语能用动作替代就用动作。",
    })

    # F 章末升华
    uplifts = extra["uplift_hits"]
    f_fail = bool(uplifts)
    f_warn = False
    gates.append({
        "code": "F", "name": "删除总结升华与说教",
        "status": status_from_counts(f_fail, f_warn),
        "detail": f"章末句：…{extra['last_sentence']}…" + (f"；命中升华模式：{', '.join(uplifts)}" if uplifts else ""),
        "action": "P1：章末改成动作硬切、未解决问题、反转或带情绪的物件；禁止替读者总结人生道理。",
    })

    # G 旁白侵入
    g_density = extra["narrator_intrusion_per_1000"]
    g_fail = g_density >= 3.0
    g_warn = g_density >= 1.5
    gates.append({
        "code": "G", "name": "删除解释性/全知旁白侵入",
        "status": status_from_counts(g_fail, g_warn),
        "detail": f"“其实/显然/换句话说/他不知道的是/与此同时”等 {extra['narrator_intrusion_count']} 处（{g_density}/千字）",
        "action": "P1：能通过角色视角/动作/对话呈现的，删掉解释性旁白；必须保留的信息改成场景事实。",
    })
    return gates


def overall_status(gates: List[Dict[str, Any]], consistency: Dict[str, Any]) -> str:
    gate_statuses = [g["status"] for g in gates]
    if "FAIL" in gate_statuses or consistency["status"] == "FAIL":
        return "FAIL"
    if consistency["status"] == "PENDING_MANUAL":
        return "PENDING_MANUAL"
    if "WARN" in gate_statuses or consistency["status"] == "WARN":
        return "WARN"
    return "PASS"


def compute_result(
    chapter_path: Path,
    project_dir: Optional[Path],
    pj: Dict[str, Any],
    profile: Optional[Dict[str, Any]],
    roles_data: Dict[str, Any],
    text: str,
    whitelist: Sequence[str],
    consistency_path_arg: str,
) -> Dict[str, Any]:
    lex = sf.load_lexicons()
    rules = pj.get("rules", {}) if pj else {}

    metrics = sf.compute_metrics(text, lex)
    cliche = sf.scan_cliches(text, lex, rules)

    # 过滤白名单
    removed_total = 0
    grouped = cliche["grouped"]
    all_cliche_hits: List[Dict[str, Any]] = []
    for cat in list(grouped.keys()):
        kept, removed = filter_hits(grouped[cat], whitelist)
        grouped[cat] = kept
        removed_total += removed
        all_cliche_hits.extend(kept)
    banned_kept, removed = filter_hits(cliche["banned"], whitelist)
    removed_total += removed
    cliche_total = sum(len(v) for v in grouped.values())

    emotion_hits = sf.count_emotion_label_hits(text, lex)
    adverb_count, adverb_hits = sf.count_phrase_occurrences(text, lex.get("ai_adverbs", []))
    name_rule_hits = sf.find_name_rule_hits(text, roles_data)
    name_rule_hits, removed = filter_hits(name_rule_hits, whitelist)
    removed_total += removed

    term_data = load_terminology(project_dir)
    term_hits_raw = scan_terminology(text, term_data)
    term_hits, removed = filter_hits(term_hits_raw, whitelist)
    removed_total += removed
    term_errors = [h for h in term_hits if h.get("severity") == "error"]
    term_variants = [h for h in term_hits if h.get("severity") != "error"]

    extra = analyze_extra(text)

    drift = None
    if profile:
        score, rows = sf.compare_metrics(metrics, profile.get("metrics", {}))
        drift = {"score": score, "level": sf.drift_level(score), "rows": rows}

    counts = {
        "cliche_total": cliche_total,
        "cliche_per_1000": sf.rate_per_1000(cliche_total, metrics["chars"]),
        "emotion_label": len(emotion_hits),
        "emotion_label_per_1000": sf.rate_per_1000(len(emotion_hits), metrics["chars"]),
        "adverb_total": adverb_count,
        "banned": len(banned_kept),
        "name_rule": len(name_rule_hits),
        "terminology_error": len(term_errors),
        "terminology_variant": len(term_variants),
        "whitelist_removed": removed_total,
    }

    max_emotion = sf.f(rules.get("max_emotion_label_per_1000", 1.0), 1.0) if hasattr(sf, "f") else float(rules.get("max_emotion_label_per_1000", 1.0) or 1.0)
    gates = build_gates(counts, drift, extra, metrics, max_emotion)

    cons_path, cons_data = load_consistency(consistency_path_arg, chapter_path)
    consistency = evaluate_consistency(cons_path, cons_data)
    overall = overall_status(gates, consistency)

    severity = "轻" if counts["cliche_per_1000"] < 2 else ("中" if counts["cliche_per_1000"] < 5 else "重")
    deletion_cap = {"轻": 0.15, "中": 0.25, "重": 0.35}[severity]

    return {
        "schema_version": "2.0",
        "generated_at": sf.now_bj(),
        "chapter_file": str(chapter_path),
        "project": str(project_dir) if project_dir else None,
        "metrics": metrics,
        "drift": drift,
        "counts": counts,
        "extra": extra,
        "gates": gates,
        "consistency": consistency,
        "overall": overall,
        "severity": severity,
        "deletion_cap": deletion_cap,
        "issues": {
            "grouped": grouped,
            "cliche_hits": all_cliche_hits,
            "banned": banned_kept,
            "emotion_hits": [
                {"line": sf.line_no(text, pos), "phrase": word, "snippet": snip}
                for pos, word, snip in emotion_hits
            ],
            "adverb_counts": dict(Counter(h["phrase"] for h in adverb_hits)),
            "name_rule_hits": name_rule_hits,
            "terminology_hits": term_hits,
        },
        "recommendations": build_recommendations(gates, consistency),
        "manual_semantic_checklist": manual_checklist(),
    }


def build_recommendations(gates: List[Dict[str, Any]], consistency: Dict[str, Any]) -> List[str]:
    recs: List[str] = []
    for g in gates:
        if g["status"] in ("FAIL", "WARN"):
            recs.append(f"[{g['status']}] {g['code']} {g['name']}：{g['action']}")
    if consistency["status"] in ("FAIL", "WARN", "PENDING_MANUAL"):
        recs.append(f"[{consistency['status']}] 六项一致性：{consistency['summary']}")
    return recs


def manual_checklist() -> List[str]:
    return [
        "底色对齐：对照 writing-dna.md / perspective-dna.md，本章情绪浓度、克制程度、价值判断是否跑偏？",
        "情绪呈现：哪些句子把情绪说破？挑至少 3 句改成动作、物件、停顿、潜台词。",
        "角色选择：关键决定是否符合角色信念/创伤/防御方式？有没有为了剧情硬推？",
        "角色声音：遮住人名，能否分辨谁在说话？哪句像作者旁白？",
        "留白：有没有把潜台词解释完？删掉哪一句会更有余味？",
        "连续性：对照 continuity.json / terminology.json，新事实、物品、时间线、伏笔是否登记？",
        "仿写纯度：有没有对原作独特句子/比喻/桥段的近复制？运行 originality.py 检查。",
        "过度矫正：改完后是否全篇短句、人人同腔、句子残缺、每段塞怪动作？是则回退。",
    ]


def md_table(rows: Sequence[Sequence[Any]], headers: Sequence[str]) -> List[str]:
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        out.append("| " + " | ".join(str(x).replace("|", "\\|") for x in row) + " |")
    return out


def render_md(res: Dict[str, Any]) -> str:
    m = res["metrics"]
    counts = res["counts"]
    extra = res["extra"]
    lines: List[str] = [
        "# 章节门禁审计报告 v2",
        "",
        f"- 章节文件：`{res['chapter_file']}`",
        f"- 生成时间：{res['generated_at']}",
        f"- 项目：{res['project'] or '（未绑定项目）'}",
        f"- 字数（去空白）：{m['chars']}",
        f"- **总判定：{res['overall']}**",
        f"- 去 AI 味严重度：{res['severity']}；建议最大删除比例：{int(res['deletion_cap'] * 100)}%（不得删整段，保护伏笔/钩子/人物特征/因果锚点）",
        "",
        "## 一、七道门禁",
        "",
    ]
    lines.extend(md_table(
        [[f"{g['code']} {g['name']}", g["status"], g["detail"]] for g in res["gates"]],
        ["门禁", "状态", "依据"],
    ))
    lines.append("")
    for g in res["gates"]:
        if g["status"] in ("FAIL", "WARN"):
            lines.append(f"- **{g['code']} {g['name']}** → {g['action']}")
    lines.append("")

    lines.extend(["## 二、六项一致性门禁", "", f"**状态：{res['consistency']['status']}** — {res['consistency']['summary']}", ""])
    badge = {"pass": "✅ 通过", "warn": "🟠 不稳", "fail": "❌ 失败", "pending": "⬜ 待复核"}
    lines.extend(md_table(
        [[r["label"], badge.get(r["status"], r["status"]), r["note"]] for r in res["consistency"]["rows"]],
        ["检查项", "状态", "说明"],
    ))
    lines.append("")
    lines.append("> 任意两项为 warn/fail 时判定阻断，不交稿；请先回对应模块修，再重新复核。")
    lines.append("")

    lines.extend(["## 三、表层节奏", ""])
    if res["drift"]:
        lines.append(f"- 漂移分：**{res['drift']['score']}/100（{res['drift']['level']}）**")
        lines.append("")
        lines.extend(md_table(
            [[r["label"], r["display"], r["normalized"], r["weight"]] for r in res["drift"]["rows"]],
            ["指标", "基线 → 本章", "归一化偏差", "权重"],
        ))
    else:
        lines.append("无风格基线，未计算漂移分。")
    lines.extend([
        "",
        f"- 句长均值 {m['sentence_len_mean']} / CV {m['sentence_len_cv']} / 短句 {sf.pct(m['short_sentence_ratio'])} / 对白 {sf.pct(m['dialogue_ratio'])}",
        f"- 段落均值 {m['paragraph_len_mean']}；长段(>100字) {len(extra['long_paragraphs'])} 段；微动作复读 {extra['micro_action']['count']} 处（{extra['micro_action']['per_1000']}/千字）",
        f"- 省略号 {m['ellipsis_density']}/千字；比喻 {m['simile_per_1000']}/千字；AI 副词 {m['ai_adverb_per_1000']}/千字；情绪标签 {m['emotion_label_per_1000']}/千字",
        "",
    ])

    lines.extend(["## 四、问题定位", ""])
    any_issue = False
    labels = {
        "emotion_summary": "情绪总结/说破", "face_formula": "表情套路",
        "ai_vocab": "AI 高频辞藻", "ai_syntax": "AI 高频句式", "regex_cliche": "套路句式（正则）",
    }
    for cat in ("emotion_summary", "face_formula", "ai_vocab", "ai_syntax", "regex_cliche"):
        hits = res["issues"]["grouped"].get(cat, [])
        if not hits:
            continue
        any_issue = True
        lines.append(f"### {labels.get(cat, cat)}（{len(hits)} 处）")
        for h in hits[:12]:
            lines.append(f"- L{h['line']} · `{h['phrase']}` · …{h['snippet']}…")
        if len(hits) > 12:
            lines.append(f"- … 另有 {len(hits) - 12} 处，见 JSON")
        lines.append("")

    if res["issues"]["banned"]:
        any_issue = True
        lines.append(f"### 自定义禁用词/句式（{len(res['issues']['banned'])} 处，必须处理）")
        for h in res["issues"]["banned"][:20]:
            lines.append(f"- L{h['line']} · `{h['phrase']}` · …{h['snippet']}…")
        lines.append("")

    if res["issues"]["terminology_hits"]:
        any_issue = True
        lines.append(f"### 术语/称谓复核（{len(res['issues']['terminology_hits'])} 处）")
        for h in res["issues"]["terminology_hits"][:20]:
            lines.append(f"- L{h['line']} · `{h['phrase']}` · {h['note']} · …{h['snippet']}…")
        lines.append("")

    if res["issues"]["emotion_hits"]:
        any_issue = True
        lines.append(f"### 情绪标签化候选（{len(res['issues']['emotion_hits'])} 处，需人工判断）")
        for h in res["issues"]["emotion_hits"][:16]:
            lines.append(f"- L{h['line']} · `{h['phrase']}` · …{h['snippet']}…")
        if len(res["issues"]["emotion_hits"]) > 16:
            lines.append(f"- … 另有 {len(res['issues']['emotion_hits']) - 16} 处，见 JSON")
        lines.append("")

    if res["issues"]["adverb_counts"]:
        any_issue = True
        items = sorted(res["issues"]["adverb_counts"].items(), key=lambda x: (-x[1], x[0]))
        lines.append(f"### AI 高频副词（参考）：合计 {counts['adverb_total']} 次（{m['ai_adverb_per_1000']}/千字）")
        lines.append("")
        lines.append("、".join(f"`{k}`×{v}" for k, v in items[:12]))
        lines.append("")

    if res["issues"]["name_rule_hits"]:
        any_issue = True
        lines.append(f"### 称呼规则复核（{len(res['issues']['name_rule_hits'])} 处）")
        for h in res["issues"]["name_rule_hits"][:16]:
            lines.append(f"- L{h['line']} · `{h['phrase']}` · {h['note']} · …{h['snippet']}…")
        lines.append("")

    if extra["long_paragraphs"]:
        any_issue = True
        lines.append(f"### 长段（>100 字，{len(extra['long_paragraphs'])} 段）")
        for p in extra["long_paragraphs"][:10]:
            lines.append(f"- 第 {p['index']} 段 · {p['chars']} 字 · {p['snippet']}…")
        lines.append("")

    if extra["parallel_runs"] or extra["comma_chains"]:
        any_issue = True
        lines.append(f"### 排比链 / 长逗号链（排比 {len(extra['parallel_runs'])} 处，长逗号链 {len(extra['comma_chains'])} 处）")
        for x in extra["parallel_runs"][:6]:
            lines.append(f"- 连续 {x['length']} 句同头：{x['snippet']}…")
        for x in extra["comma_chains"][:6]:
            lines.append(f"- 一句 {x['commas']} 个逗号：{x['snippet']}…")
        lines.append("")

    if extra["dialogue"]["long_samples"]:
        any_issue = True
        lines.append(f"### 对白长句（>35字，{extra['dialogue']['long_count']} 句）")
        for d in extra["dialogue"]["long_samples"][:8]:
            lines.append(f"- {d['chars']} 字：{d['text']}…")
        lines.append("")

    if extra["repeated_phrases"]:
        any_issue = True
        lines.append("### 重复 5 字短语（参考）")
        lines.append("、".join(f"`{x['phrase']}`×{x['count']}" for x in extra["repeated_phrases"]))
        lines.append("")

    punct = extra["punctuation"]
    if any(punct.values()):
        any_issue = True
        lines.append("### 标点建议（不改内容）")
        lines.append("")
        lines.append("、".join(f"{k}={v}" for k, v in punct.items() if v))
        lines.append("")
        lines.append("可用 `--fix-punct-out <新文件>` 输出保守规范化副本；不要覆盖原稿，确认后再替换。")
        lines.append("")

    if not any_issue:
        lines.append("未命中门禁问题。仍必须完成六项一致性与语义复核；脚本不判“好看”。")
        lines.append("")

    lines.extend(["## 五、修订优先级", ""])
    if res["recommendations"]:
        for r in res["recommendations"]:
            lines.append(f"- {r}")
    else:
        lines.append("- 自动门禁未发现阻断项；进入人工语义复核。")
    lines.extend([
        "",
        "**通用顺序**：P0 禁用词/术语/事实/OOC/抄袭 → P1 情绪说破/套路/结尾升华/对白 → P2 节奏/副词/长段 → P3 漂移微调。",
        "",
        "## 六、人工/模型语义复核清单",
        "",
    ])
    for item in res["manual_semantic_checklist"]:
        lines.append(f"- [ ] {item}")
    lines.extend([
        "",
        "> 本报告是启发式门禁，不替代作者判断。脚本不自动改写正文；所有修改由 Agent/作者完成后再复扫。",
        "",
    ])
    return "\n".join(lines)


def render_html(res: Dict[str, Any]) -> str:
    e = html.escape
    badge_class = {"PASS": "ok", "WARN": "warn", "FAIL": "bad", "PENDING_MANUAL": "pending"}
    gates_html = "\n".join(
        f'<div class="card gate {badge_class.get(g["status"], "pending")}">'
        f'<div class="row"><span class="code">{e(g["code"])}</span><strong>{e(g["name"])}</strong>'
        f'<span class="pill">{e(g["status"])}</span></div>'
        f'<p>{e(g["detail"])}</p><small>{e(g["action"])}</small></div>'
        for g in res["gates"]
    )
    cons_rows = "\n".join(
        f'<tr><td>{e(r["label"])}</td><td><span class="pill {e(r["status"])}">{e(r["status"])}</span></td><td>{e(r["note"])}</td></tr>'
        for r in res["consistency"]["rows"]
    )
    recs = "".join(f"<li>{e(r)}</li>" for r in res["recommendations"]) or "<li>自动门禁未发现阻断项，进入人工语义复核。</li>"
    checks = "".join(f'<label><input type="checkbox"> {e(x)}</label>' for x in res["manual_semantic_checklist"])
    m = res["metrics"]
    counts = res["counts"]
    html_doc = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>章节门禁审计报告 · {e(Path(res['chapter_file']).stem)}</title>
<style>
:root{{--bg:#0f1220;--panel:#171b2e;--ink:#e9ecf8;--muted:#98a0bd;--ok:#35d07f;--warn:#f5b942;--bad:#ff5d73;--pending:#8b93b0;--line:#2a3150;}}
*{{box-sizing:border-box}}body{{margin:0;background:linear-gradient(135deg,#0f1220,#161b31);color:var(--ink);font-family:"Microsoft YaHei",system-ui,sans-serif;line-height:1.65}}
.wrap{{max-width:1080px;margin:0 auto;padding:28px 18px 60px}}header{{display:flex;justify-content:space-between;gap:16px;align-items:flex-end;border-bottom:1px solid var(--line);padding-bottom:18px;margin-bottom:20px}}
h1{{font-size:24px;margin:0}}.muted{{color:var(--muted);font-size:13px}}.big{{font-size:40px;font-weight:800;letter-spacing:2px}}
.ok{{color:var(--ok)}} .warn{{color:var(--warn)}} .bad{{color:var(--bad)}} .pending{{color:var(--pending)}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px;margin:16px 0 22px}}
.card{{background:rgba(23,27,46,.92);border:1px solid var(--line);border-radius:14px;padding:14px 16px;margin:10px 0;box-shadow:0 8px 24px rgba(0,0,0,.18)}}
.metric strong{{font-size:26px;display:block}} .metric small{{color:var(--muted)}}
.gate .row{{display:flex;align-items:center;gap:10px}} .gate .code{{display:inline-flex;width:30px;height:30px;border-radius:9px;align-items:center;justify-content:center;background:#252b46;font-weight:700}}
.gate p{{margin:8px 0 2px}} .gate small{{color:var(--muted)}}
.pill{{margin-left:auto;border:1px solid currentColor;border-radius:999px;padding:2px 9px;font-size:12px;font-weight:700}}
.pass{{color:var(--ok)}} .fail{{color:var(--bad)}}
table{{width:100%;border-collapse:collapse;font-size:14px}}td,th{{border-bottom:1px solid var(--line);padding:9px 8px;text-align:left;vertical-align:top}}
th{{color:var(--muted);font-weight:600}}h2{{margin-top:28px;font-size:18px}}
ul{{padding-left:20px}} li{{margin:6px 0}} label{{display:block;padding:8px 10px;border:1px solid var(--line);border-radius:10px;margin:8px 0;background:#14182a}}
.bar{{height:8px;border-radius:99px;background:#252b46;overflow:hidden;margin-top:8px}} .bar i{{display:block;height:100%;background:linear-gradient(90deg,#35d07f,#f5b942,#ff5d73)}}
footer{{margin-top:30px;color:var(--muted);font-size:12px;border-top:1px solid var(--line);padding-top:14px}}
</style></head><body><div class="wrap">
<header><div><div class="muted">novel-style-forge · 门禁审计 v2</div><h1>📖 {e(Path(res['chapter_file']).name)}</h1><div class="muted">{e(res['generated_at'])} · 去空白 {m['chars']} 字 · 严重度 {e(res['severity'])}（最大删除 {int(res['deletion_cap']*100)}%）</div></div>
<div class="big {badge_class.get(res['overall'],'pending')}">{e(res['overall'])}</div></header>
<div class="grid">
<div class="card metric"><small>表层漂移分</small><strong>{res['drift']['score'] if res.get('drift') else '—'}</strong><span class="muted">{e(res['drift']['level']) if res.get('drift') else '无基线'}</span><div class="bar"><i style="width:{min(100,res['drift']['score']) if res.get('drift') else 0}%"></i></div></div>
<div class="card metric"><small>AI 套路短语</small><strong>{counts['cliche_total']}</strong><span class="muted">{counts['cliche_per_1000']}/千字</span></div>
<div class="card metric"><small>情绪标签化</small><strong>{counts['emotion_label']}</strong><span class="muted">{counts['emotion_label_per_1000']}/千字</span></div>
<div class="card metric"><small>禁用/术语问题</small><strong>{counts['banned'] + counts['terminology_error'] + counts['terminology_variant']}</strong><span class="muted">白名单豁免 {counts['whitelist_removed']}</span></div>
</div>
<h2>🚦 七道门禁</h2>{gates_html}
<h2>🧭 六项一致性</h2><div class="card"><div class="row"><strong>{e(res['consistency']['status'])}</strong><span class="muted">{e(res['consistency']['summary'])}</span></div>
<table><thead><tr><th>检查项</th><th>状态</th><th>说明</th></tr></thead><tbody>{cons_rows}</tbody></table></div>
<h2>🛠 修订优先级</h2><div class="card"><ul>{recs}</ul></div>
<h2>🧠 语义复核清单（人工勾选）</h2><div class="card">{checks}</div>
<h2>📊 节奏指标</h2><div class="card"><table><tbody>
<tr><td>句长均值 / 中位数</td><td>{m['sentence_len_mean']} / {m['sentence_len_median']}</td></tr>
<tr><td>句长 CV / 短句占比 / 对白占比</td><td>{m['sentence_len_cv']} / {sf.pct(m['short_sentence_ratio'])} / {sf.pct(m['dialogue_ratio'])}</td></tr>
<tr><td>段落均值 / 长段数</td><td>{m['paragraph_len_mean']} / {len(res['extra']['long_paragraphs'])}</td></tr>
<tr><td>微动作复读 / 提示语</td><td>{res['extra']['micro_action']['count']} / {res['extra']['dialogue']['tag_count']}</td></tr>
<tr><td>省略号 / 比喻 / AI 副词（每千字）</td><td>{m['ellipsis_density']} / {m['simile_per_1000']} / {m['ai_adverb_per_1000']}</td></tr>
</tbody></table></div>
<footer>脚本是体温计，不是判官。优先处理 P0，再处理 P1；不要为降分破坏角色声线、留白与语义。完整问题定位见同名 Markdown / JSON。</footer>
</div></body></html>"""
    return html_doc


def backup_file(chapter_path: Path, project_dir: Path) -> Path:
    ts = sf.datetime.now(sf.BEIJING).strftime("%Y%m%d-%H%M%S")
    backup_dir = project_dir / ".forge" / "backups" / ts
    backup_dir.mkdir(parents=True, exist_ok=True)
    dst = backup_dir / chapter_path.name
    shutil.copy2(chapter_path, dst)
    manifest = {
        "created_at": sf.now_bj(),
        "original": str(chapter_path),
        "backup": str(dst),
        "backup_id": ts,
    }
    (backup_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    latest = project_dir / ".forge" / "backups" / "LATEST.json"
    latest.parent.mkdir(parents=True, exist_ok=True)
    latest.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return dst


def cmd_audit(args: argparse.Namespace) -> int:
    chapter_path = Path(args.chapter).expanduser().resolve()
    if not chapter_path.exists():
        return sf_error(f"找不到章节文件: {chapter_path}")
    text = sf.read_text(chapter_path)
    project_dir, pj, profile, roles_data = load_project(args.project)
    wl = whitelist_terms(project_dir, pj, args.whitelist)

    backup_path = None
    if args.backup:
        if not project_dir:
            return sf_error("--backup 需要同时提供 --project")
        backup_path = backup_file(chapter_path, project_dir)

    res = compute_result(chapter_path, project_dir, pj, profile, roles_data, text, wl, args.consistency)
    if backup_path:
        res["backup"] = str(backup_path)

    md = render_md(res)
    if args.out:
        out = Path(args.out).expanduser().resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(md, encoding="utf-8")
        sf.safe_console(f"[OK] 门禁报告: {out}")
    else:
        sf.safe_console(md)

    if args.json:
        jp = Path(args.json).expanduser().resolve()
        sf.write_json(jp, res)
        sf.safe_console(f"[OK] JSON: {jp}")
    if args.html:
        hp = Path(args.html).expanduser().resolve()
        hp.parent.mkdir(parents=True, exist_ok=True)
        hp.write_text(render_html(res), encoding="utf-8")
        sf.safe_console(f"[OK] HTML: {hp}")
    if args.fix_punct_out:
        fp = Path(args.fix_punct_out).expanduser().resolve()
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_text(normalize_punctuation(text), encoding="utf-8")
        sf.safe_console(f"[OK] 标点规范化副本: {fp}")

    sf.safe_console(
        f"判定: {res['overall']} | 漂移 {res['drift']['score'] if res['drift'] else '—'} | "
        f"套路 {res['counts']['cliche_total']} | 情绪标签 {res['counts']['emotion_label']} | "
        f"一致性 {res['consistency']['status']}"
    )
    if args.strict and res["overall"] in ("FAIL", "PENDING_MANUAL"):
        return 2
    return 0


def sf_error(msg: str) -> int:
    sf.safe_console("错误：" + msg)
    return 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="gate_audit", description="章节门禁审计 v2：七道门禁 + 六项一致性 + 报告")
    p.add_argument("chapter")
    p.add_argument("--project", default="", help="项目目录")
    p.add_argument("--out", default="", help="Markdown 报告路径")
    p.add_argument("--json", default="", help="JSON 报告路径")
    p.add_argument("--html", default="", help="HTML 单页报告路径")
    p.add_argument("--consistency", default="", help="consistency.json 路径（默认读取章节同目录）")
    p.add_argument("--whitelist", default="", help="额外白名单，逗号分隔")
    p.add_argument("--backup", action="store_true", help="审计前备份章节到 .forge/backups/")
    p.add_argument("--fix-punct-out", default="", help="输出保守标点规范化副本（不覆盖原稿）")
    p.add_argument("--strict", action="store_true", help="FAIL 或 PENDING_MANUAL 时退出码 2")
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(cmd_audit(args) or 0)
    except FileNotFoundError as e:
        return sf_error(str(e))
    except json.JSONDecodeError as e:
        return sf_error(f"JSON 解析失败：{e}")
    except Exception as e:  # noqa: BLE001
        return sf_error(f"{type(e).__name__}: {e}")


if __name__ == "__main__":
    raise SystemExit(main())