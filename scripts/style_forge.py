#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
novel-style-forge CLI
零依赖（Python 3.9+ 标准库）的小说文风拆解、仿写审计、角色与连续性检查工具。

子命令:
  init         初始化小说项目（复制 templates）
  analyze      分析对标文本，生成 style-profile.json 与拆文报告
  audit        审计章节草稿：表层漂移 + AI 套路 + 情绪标签化 + 自定义禁用规则
  check-state  检查 roles.json / continuity.json 的结构与引用一致性
  new-chapter  创建标准章节文件夹与 brief 模板
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import statistics
import sys
import uuid
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

SKILL_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_DIR = SKILL_ROOT / "assets" / "project-template"
LEXICON_PATH = SKILL_ROOT / "assets" / "lexicons.json"
BEIJING = timezone(timedelta(hours=8))

EMOTION_ENDINGS = ("。", "！", "!", "？", "?", "…")
QUOTE_CHARS = "“”\"'「」『』"


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------

def now_bj() -> str:
    return datetime.now(BEIJING).isoformat(timespec="seconds")


def read_text(path: Path) -> str:
    data = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "gb18030", "gbk"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def load_json(path: Path) -> Any:
    return json.loads(read_text(path))


def safe_console(text: str = "") -> None:
    try:
        print(text)
    except UnicodeEncodeError:
        print(text.encode("utf-8", errors="replace").decode("utf-8", errors="replace"))


def clean_text(text: str) -> str:
    return re.sub(r"\s+", "", text)


def count_chars(text: str) -> int:
    return len(clean_text(text))


def line_no(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def snippet_at(text: str, pos: int, radius: int = 28) -> str:
    start = max(0, pos - radius)
    end = min(len(text), pos + radius)
    s = text[start:end].replace("\n", " ").strip()
    return re.sub(r"\s+", " ", s)


def pct(n: float, digits: int = 1) -> str:
    return f"{n * 100:.{digits}f}%"


def rate_per_1000(count: int, chars: int) -> float:
    if chars <= 0:
        return 0.0
    return round(count * 1000.0 / chars, 2)


def load_lexicons() -> Dict[str, Any]:
    if LEXICON_PATH.exists():
        return load_json(LEXICON_PATH)
    return {
        "cliche_phrases": {},
        "ai_adverbs": [],
        "simile_markers": [],
        "emotion_words": [],
        "emotion_context_markers": [],
        "regex_cliche_patterns": [],
    }


def split_paragraphs(text: str) -> List[str]:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    parts = re.split(r"\n+", normalized)
    return [p.strip() for p in parts if p.strip()]


def extract_dialogues(text: str) -> List[re.Match[str]]:
    return list(re.finditer(r"“([^”]*)”|「([^」]*)」|『([^』]*)』|\"([^\"\n]*)\"", text))


def split_sentences(paragraph: str) -> List[str]:
    p = paragraph.strip()
    if not p:
        return []
    found = re.findall(r"[^。！？!?…\n]+[。！？!?…]*", p)
    out: List[str] = []
    for item in found:
        s = item.strip()
        if clean_text(s):
            out.append(s)
    return out


def sentence_length(sentence: str) -> int:
    s = "".join(ch for ch in sentence if ch not in QUOTE_CHARS)
    return len(clean_text(s))


# ---------------------------------------------------------------------------
# 文本度量
# ---------------------------------------------------------------------------

def count_emotion_label_hits(text: str, lex: Dict[str, Any]) -> List[Tuple[int, str, str]]:
    words = [w for w in lex.get("emotion_words", []) if w]
    words.extend(
        p for p in lex.get("cliche_phrases", {}).get("emotion_summary", []) if p and p not in words
    )
    if not words:
        return []
    markers = lex.get("emotion_context_markers", [])
    pattern = re.compile("(" + "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True)) + ")")
    hits: List[Tuple[int, str, str]] = []
    for m in pattern.finditer(text):
        window_start = max(0, m.start() - 10)
        window_end = min(len(text), m.end() + 5)
        window = text[window_start:window_end]
        if any(marker in window for marker in markers):
            hits.append((m.start(), m.group(1), snippet_at(text, m.start())))
    return hits


def count_phrase_occurrences(text: str, phrases: Iterable[str]) -> Tuple[int, List[Dict[str, Any]]]:
    hits: List[Dict[str, Any]] = []
    total = 0
    for phrase in phrases:
        if not phrase:
            continue
        start = 0
        while True:
            idx = text.find(phrase, start)
            if idx < 0:
                break
            total += 1
            hits.append({"pos": idx, "phrase": phrase, "line": line_no(text, idx), "snippet": snippet_at(text, idx)})
            start = idx + max(1, len(phrase))
    hits.sort(key=lambda x: x["pos"])
    return total, hits


def compute_metrics(text: str, lex: Dict[str, Any]) -> Dict[str, Any]:
    paragraphs = split_paragraphs(text)
    chars = count_chars(text)
    sentences: List[str] = []
    for p in paragraphs:
        sentences.extend(split_sentences(p))

    sent_lens = [sentence_length(s) for s in sentences]
    sent_lens = [n for n in sent_lens if n > 0]
    para_lens = [count_chars(p) for p in paragraphs if count_chars(p) > 0]

    mean = statistics.mean(sent_lens) if sent_lens else 0.0
    median = statistics.median(sent_lens) if sent_lens else 0.0
    stdev = statistics.pstdev(sent_lens) if len(sent_lens) > 1 else 0.0
    cv = (stdev / mean) if mean > 0 else 0.0

    dialogue_matches = extract_dialogues(text)
    dialogue_chars = sum(count_chars(m.group(0)) for m in dialogue_matches)
    dialogue_ratio = (dialogue_chars / chars) if chars > 0 else 0.0

    question = len(re.findall(r"[？?]", text))
    exclamation = len(re.findall(r"[！!]", text))
    ellipsis = len(re.findall(r"…+|\.{3,}", text))
    comma = len(re.findall(r"[，,；;、]", text))

    markers = lex.get("simile_markers", [])
    simile_count, _ = count_phrase_occurrences(text, markers)
    adverb_count, _ = count_phrase_occurrences(text, lex.get("ai_adverbs", []))
    emotion_hits = count_emotion_label_hits(text, lex)

    endings = Counter()
    for s in sentences:
        tail = s.rstrip()[-1:] if s.rstrip() else ""
        if tail in ("。",):
            endings["period"] += 1
        elif tail in ("！", "!"):
            endings["exclamation"] += 1
        elif tail in ("？", "?"):
            endings["question"] += 1
        elif tail in ("…",):
            endings["ellipsis"] += 1
        else:
            endings["other"] += 1

    def bucket(n: int) -> str:
        if n <= 8:
            return "0-8"
        if n <= 15:
            return "9-15"
        if n <= 25:
            return "16-25"
        if n <= 40:
            return "26-40"
        return "41+"

    sent_buckets = Counter(bucket(n) for n in sent_lens)
    para_buckets = Counter()
    for n in para_lens:
        if n <= 30:
            para_buckets["0-30"] += 1
        elif n <= 80:
            para_buckets["31-80"] += 1
        elif n <= 160:
            para_buckets["81-160"] += 1
        else:
            para_buckets["161+"] += 1

    def ratio(part: int, total: int) -> float:
        return round(part / total, 4) if total else 0.0

    metrics: Dict[str, Any] = {
        "chars": chars,
        "paragraphs": len(paragraphs),
        "sentences": len(sent_lens),
        "dialogue_chars": dialogue_chars,
        "dialogue_ratio": round(dialogue_ratio, 4),
        "sentence_len_mean": round(mean, 2),
        "sentence_len_median": round(median, 2),
        "sentence_len_std": round(stdev, 2),
        "sentence_len_cv": round(cv, 4),
        "short_sentence_ratio": ratio(sum(1 for n in sent_lens if n <= 10), len(sent_lens)),
        "long_sentence_ratio": ratio(sum(1 for n in sent_lens if n >= 30), len(sent_lens)),
        "paragraph_len_mean": round(statistics.mean(para_lens), 2) if para_lens else 0.0,
        "paragraph_len_median": round(statistics.median(para_lens), 2) if para_lens else 0.0,
        "question_density": rate_per_1000(question, chars),
        "exclamation_density": rate_per_1000(exclamation, chars),
        "ellipsis_density": rate_per_1000(ellipsis, chars),
        "comma_per_sentence": round(comma / len(sent_lens), 2) if sent_lens else 0.0,
        "simile_per_1000": rate_per_1000(simile_count, chars),
        "ai_adverb_per_1000": rate_per_1000(adverb_count, chars),
        "emotion_label_count": len(emotion_hits),
        "emotion_label_per_1000": rate_per_1000(len(emotion_hits), chars),
        "de_per_1000": rate_per_1000(text.count("的"), chars),
        "le_per_1000": rate_per_1000(text.count("了"), chars),
        "zhe_per_1000": rate_per_1000(text.count("着"), chars),
        "punctuation_endings": dict(endings),
        "sentence_length_buckets": dict(sent_buckets),
        "paragraph_length_buckets": dict(para_buckets),
    }
    return metrics


# ---------------------------------------------------------------------------
# 风格拆解命令
# ---------------------------------------------------------------------------

def collect_sources(inputs: Sequence[str]) -> Tuple[List[Path], str]:
    files: List[Path] = []
    for raw in inputs:
        p = Path(raw).expanduser()
        if p.is_dir():
            for ext in ("*.txt", "*.md"):
                files.extend(sorted(p.rglob(ext)))
        elif p.exists():
            files.append(p)
        else:
            raise FileNotFoundError(f"找不到输入文件或目录: {p}")
    if not files:
        raise FileNotFoundError("没有找到可分析的 .txt / .md 文件")
    chunks: List[str] = []
    for f in files:
        chunks.append(read_text(f))
    return files, "\n\n".join(chunks)


def render_analysis_md(profile: Dict[str, Any]) -> str:
    m = profile["metrics"]
    src = profile["source"]
    lines = [
        "# 对标文风 · 表层自动拆解报告",
        "",
        f"- 生成时间：{profile.get('generated_at', '')}",
        f"- 来源文件数：{len(src.get('files', []))}",
        f"- 有效字数（去空白）：{m['chars']}",
        f"- 段落数 / 句数：{m['paragraphs']} / {m['sentences']}",
        f"- 文本 SHA-256：`{src.get('sha256', '')}`",
        "",
        "## 一、表层节奏指纹",
        "",
        "| 指标 | 数值 | 读法 |",
        "|---|---:|---|",
        f"| 句长均值 | {m['sentence_len_mean']} 字 | 偏短则利落，偏长则铺陈 |",
        f"| 句长中位数 | {m['sentence_len_median']} 字 | 比均值更抗极端长句干扰 |",
        f"| 句长变异系数 CV | {m['sentence_len_cv']} | 越高越忽长忽短 |",
        f"| 短句占比（≤10字） | {pct(m['short_sentence_ratio'])} | 短句带来的顿挫感 |",
        f"| 长句占比（≥30字） | {pct(m['long_sentence_ratio'])} | 长句铺氛围的程度 |",
        f"| 段落长度均值 | {m['paragraph_len_mean']} 字 | 网文通常 30–120 字/段 |",
        f"| 对白占比 | {pct(m['dialogue_ratio'])} | 引号内字符 / 全文 |",
        f"| 问号密度 | {m['question_density']}/千字 | 反问、追问、犹疑 |",
        f"| 感叹号密度 | {m['exclamation_density']}/千字 | 情绪外放程度 |",
        f"| 省略号密度 | {m['ellipsis_density']}/千字 | 停顿、留白、未尽之意 |",
        f"| 每句逗号数 | {m['comma_per_sentence']} | 句子内部停顿密度 |",
        f"| 比喻引导词密度 | {m['simile_per_1000']}/千字 | 仿佛/好像/似乎/宛如… |",
        f"| AI 高频副词密度 | {m['ai_adverb_per_1000']}/千字 | 缓缓/微微/淡淡/似乎… |",
        f"| 情绪标签化密度 | {m['emotion_label_per_1000']}/千字 | 直接命名情绪的估算值 |",
        f"| 「的」密度 | {m['de_per_1000']}/千字 | 修饰语多少的粗指标 |",
        "",
        "## 二、句长分布",
        "",
        "| 句长区间 | 句数 |",
        "|---|---:|",
    ]
    for k in ("0-8", "9-15", "16-25", "26-40", "41+"):
        lines.append(f"| {k} 字 | {m['sentence_length_buckets'].get(k, 0)} |")
    lines.extend([
        "",
        "## 三、段落长度分布",
        "",
        "| 段长区间 | 段数 |",
        "|---|---:|",
    ])
    for k in ("0-30", "31-80", "81-160", "161+"):
        lines.append(f"| {k} 字 | {m['paragraph_length_buckets'].get(k, 0)} |")

    lines.extend([
        "",
        "## 四、机器读不出来的部分（必须人工补）",
        "",
        "把下面问题的答案写进 `style/style-soul.md`，不要只留在这份自动报告里：",
        "",
        "1. 作者对苦难、善意、背叛、遗憾分别是什么态度？是悲悯、冷眼、戏谑，还是克制不说？",
        "2. 作者习惯怎么处理强烈情绪：直写、轻描淡写、借物、回避，还是留白？",
        "3. 角色嘴上说的和心里信的，通常差在哪里？潜台词的常见方向是什么？",
        "4. 作者绝不会写什么？哪些廉价爽感、直白宣泄、说教升华是禁忌？",
        "5. 作者偏爱哪些具体意象、物件、动作？哪些比喻是这个人独有的？",
        "6. 哪些私人经验、职业细节、地方口音、生活习惯让文字有“只有他写得出来”的质感？",
        "",
        "## 五、使用提醒",
        "",
        "- 这份报告只描述表层统计，不代表已经理解原作风格。",
        "- 仿写时优先对齐人工写的 `style-soul.md`，其次对齐本报告中的表层指标。",
        "- 不要直接把原文句子改写几个字当作新稿；仿写只借鉴手法、节奏、语感，情节与句子必须重写。",
        "- 若文本来源包含大量对话或系统面板，统计会被拉偏；请人工看一遍并标注例外。",
        "",
    ])
    return "\n".join(lines)


def cmd_analyze(args: argparse.Namespace) -> int:
    files, text = collect_sources(args.sources)
    lex = load_lexicons()
    metrics = compute_metrics(text, lex)
    sha = hashlib.sha256(text.encode("utf-8")).hexdigest()

    profile: Dict[str, Any] = {
        "schema_version": "1.0",
        "generated_at": now_bj(),
        "label": args.label or (" + ".join(f.stem for f in files[:3]) + (" 等" if len(files) > 3 else "")),
        "source": {
            "files": [str(f.resolve()) for f in files],
            "sha256": sha,
            "chars": len(clean_text(text)),
        },
        "metrics": metrics,
        "notes": [
            "启发式表层指纹；不能替代人工拆解作者底色。",
            "情绪标签化密度为粗略估算，需结合上下文复核。",
        ],
    }

    if args.project:
        project_dir = Path(args.project).expanduser().resolve()
        out_json = project_dir / "style" / "style-profile.json"
        out_md = project_dir / "style" / "style-auto-analysis.md"
        out_json.parent.mkdir(parents=True, exist_ok=True)
        write_json(out_json, profile)
        out_md.write_text(render_analysis_md(profile), encoding="utf-8")

        project_json = project_dir / "project.json"
        if project_json.exists():
            pj = load_json(project_json)
            pj.setdefault("style", {})
            pj["style"]["source_sha256"] = sha
            pj["style"]["source_word_count"] = len(clean_text(text))
            pj["style"]["calibrated_at"] = profile["generated_at"]
            write_json(project_json, pj)
    else:
        if not args.out:
            safe_console("错误：未指定 --project 时必须提供 --out <style-profile.json>")
            return 1
        out_json = Path(args.out).expanduser().resolve()
        write_json(out_json, profile)
        out_md = Path(args.md).expanduser().resolve() if args.md else out_json.with_name("style-auto-analysis.md")
        out_md.write_text(render_analysis_md(profile), encoding="utf-8")

    safe_console(f"[OK] 风格档案: {out_json}")
    safe_console(f"[OK] 拆文报告: {out_md}")
    m = profile["metrics"]
    safe_console(
        f"摘要: {m['chars']} 字 | 句均 {m['sentence_len_mean']} 字 | 对白 {pct(m['dialogue_ratio'])} | "
        f"短句 {pct(m['short_sentence_ratio'])} | 省略号 {m['ellipsis_density']}/千字"
    )
    return 0


# ---------------------------------------------------------------------------
# 章节审计
# ---------------------------------------------------------------------------

def scan_cliches(text: str, lex: Dict[str, Any], rules: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    rules = rules or {}
    grouped: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    total = 0
    for category, phrases in lex.get("cliche_phrases", {}).items():
        for phrase in phrases:
            start = 0
            while True:
                idx = text.find(phrase, start)
                if idx < 0:
                    break
                grouped[category].append({
                    "phrase": phrase,
                    "line": line_no(text, idx),
                    "snippet": snippet_at(text, idx),
                    "severity": "warn",
                })
                total += 1
                start = idx + max(1, len(phrase))

    regex_hits: List[Dict[str, Any]] = []
    for item in lex.get("regex_cliche_patterns", []):
        try:
            for m in re.finditer(item["pattern"], text):
                regex_hits.append({
                    "phrase": m.group(0),
                    "line": line_no(text, m.start()),
                    "snippet": snippet_at(text, m.start()),
                    "note": item.get("note", ""),
                    "severity": "warn",
                })
                total += 1
        except re.error:
            continue
    if regex_hits:
        grouped["regex_cliche"].extend(regex_hits)

    banned_hits: List[Dict[str, Any]] = []
    for word in rules.get("banned_words", []) or []:
        if not word:
            continue
        start = 0
        while True:
            idx = text.find(word, start)
            if idx < 0:
                break
            banned_hits.append({
                "phrase": word,
                "line": line_no(text, idx),
                "snippet": snippet_at(text, idx),
                "severity": "error",
                "note": "项目自定义禁用词",
            })
            start = idx + max(1, len(word))

    for pat in rules.get("banned_patterns", []) or []:
        try:
            for m in re.finditer(pat, text):
                banned_hits.append({
                    "phrase": m.group(0),
                    "line": line_no(text, m.start()),
                    "snippet": snippet_at(text, m.start()),
                    "severity": "error",
                    "note": "项目自定义禁用句式",
                })
        except re.error:
            continue

    for category in grouped:
        grouped[category].sort(key=lambda x: x["line"])
    banned_hits.sort(key=lambda x: x["line"])
    return {"grouped": dict(grouped), "total": total, "banned": banned_hits}


def compare_metrics(current: Dict[str, Any], baseline: Dict[str, Any]) -> Tuple[float, List[Dict[str, Any]]]:
    checks_spec = [
        ("sentence_len_mean", 25, "rel", 0.35, "句长均值"),
        ("sentence_len_cv", 15, "abs", 0.25, "句长变异系数"),
        ("dialogue_ratio", 20, "abs", 0.20, "对白占比"),
        ("paragraph_len_mean", 20, "rel", 0.40, "段落长度均值"),
        ("short_sentence_ratio", 10, "abs", 0.20, "短句占比"),
        ("comma_per_sentence", 10, "rel", 0.35, "每句逗号数"),
    ]
    rows: List[Dict[str, Any]] = []
    weight_sum = 0.0
    weighted = 0.0
    for key, weight, mode, ceiling, label in checks_spec:
        cur = float(current.get(key, 0.0) or 0.0)
        base = float(baseline.get(key, 0.0) or 0.0)
        if mode == "rel":
            diff = abs(cur - base)
            denom = max(abs(base), 0.5)
            norm = min(1.0, (diff / denom) / ceiling)
            display = f"{base} → {cur}（相对差 {pct(diff / denom if denom else 0)}）"
        else:
            diff = abs(cur - base)
            norm = min(1.0, diff / ceiling)
            display = f"{base} → {cur}（绝对差 {diff:.2f}）"
        rows.append({
            "key": key,
            "label": label,
            "baseline": round(base, 4),
            "current": round(cur, 4),
            "diff": round(diff, 4),
            "normalized": round(norm, 3),
            "display": display,
            "weight": weight,
        })
        weight_sum += weight
        weighted += weight * norm
    score = round((weighted / weight_sum) * 100, 1) if weight_sum else 0.0
    return score, rows


def drift_level(score: float) -> str:
    if score < 20:
        return "低"
    if score < 40:
        return "中"
    if score < 60:
        return "高"
    return "严重"


def load_project_context(project_arg: Optional[str]) -> Tuple[Optional[Path], Dict[str, Any], Optional[Dict[str, Any]], Dict[str, Any]]:
    if not project_arg:
        return None, {}, None, {}
    project_dir = Path(project_arg).expanduser().resolve()
    pj_path = project_dir / "project.json"
    if not pj_path.exists():
        raise FileNotFoundError(f"找不到 project.json: {pj_path}")
    pj = load_json(pj_path)
    style = pj.get("style", {})
    profile_path = project_dir / style.get("profile_path", "style/style-profile.json")
    profile = load_json(profile_path) if profile_path.exists() else None
    roles_path = project_dir / "roles" / "roles.json"
    roles_data = load_json(roles_path) if roles_path.exists() else {}
    if not isinstance(roles_data, dict):
        roles_data = {}
    return project_dir, pj, profile, roles_data


def find_name_rule_hits(text: str, roles_data: Dict[str, Any]) -> List[Dict[str, Any]]:
    hits: List[Dict[str, Any]] = []
    for role in roles_data.get("roles", []) or []:
        address = role.get("address") or {}
        full_name = address.get("full_name")
        common = address.get("common")
        if not full_name or not common or full_name == common:
            continue
        allowed = address.get("full_name_allowed_contexts", []) or []
        start = 0
        while True:
            idx = text.find(full_name, start)
            if idx < 0:
                break
            ln = line_no(text, idx)
            line_start = text.rfind("\n", 0, idx) + 1
            line_end = text.find("\n", idx)
            if line_end < 0:
                line_end = len(text)
            line = text[line_start:line_end]
            if not any(k and k in line for k in allowed):
                hits.append({
                    "phrase": full_name,
                    "line": ln,
                    "snippet": snippet_at(text, idx),
                    "note": f"全名出现在非白名单语境；叙述中通常优先用「{common}」，请确认这里是正式场合/对白/特定视角",
                    "severity": "warn",
                })
            start = idx + len(full_name)
    return hits


def render_audit_md(result: Dict[str, Any]) -> str:
    m = result["metrics"]
    drift = result.get("drift")
    counts = result["counts"]
    lines = [
        "# 章节审计报告",
        "",
        f"- 章节文件：`{result['chapter_file']}`",
        f"- 生成时间：{result['generated_at']}",
        f"- 项目：{result.get('project') or '（未绑定项目，仅做通用扫描）'}",
        f"- 字数（去空白）：{m['chars']}",
        "",
        "## 一、总览",
        "",
        "| 项目 | 结果 | 风险 |",
        "|---|---:|---|",
        f"| 表层风格漂移分 | {drift['score'] if drift else '—'} / 100 | {drift['level'] if drift else '无基线'} |",
        f"| AI 套路短语 | {counts['cliche_total']} 处（{counts['cliche_per_1000']}/千字） | {risk_from_density(counts['cliche_per_1000'], 2.0, 5.0)} |",
        f"| 情绪标签化 | {counts['emotion_label']} 处（{counts['emotion_label_per_1000']}/千字） | {risk_from_density(counts['emotion_label_per_1000'], 1.0, 3.0)} |",
        f"| 自定义禁用词/句式 | {counts['banned']} 处 | {'高' if counts['banned'] else '无'} |",
        f"| 称呼规则复核 | {counts['name_rule']} 处 | {'需复核' if counts['name_rule'] else '无'} |",
        "",
    ]
    if drift:
        lines.extend([
            "## 二、表层节奏对比",
            "",
            "| 指标 | 基线 → 本章 | 归一化偏差 | 权重 |",
            "|---|---|---:|---:|",
        ])
        for row in drift["rows"]:
            lines.append(f"| {row['label']} | {row['display']} | {row['normalized']} | {row['weight']} |")
        lines.extend([
            "",
            "> 漂移分只说明“表面节奏是否接近对标文本”，不说明写得好不好。分高时先看是哪个指标拉高，再决定是否调整。",
            "",
        ])

    lines.extend(["## 三、命中的 AI 套路与禁用项", ""])
    grouped = result["issues"]["grouped"]
    labels = {
        "emotion_summary": "情绪总结/说破",
        "face_formula": "表情套路",
        "ai_vocab": "AI 高频辞藻",
        "ai_syntax": "AI 高频句式",
        "regex_cliche": "套路句式（正则）",
    }
    any_issue = False
    for category in ("emotion_summary", "face_formula", "ai_vocab", "ai_syntax", "regex_cliche"):
        hits = grouped.get(category, [])
        if not hits:
            continue
        any_issue = True
        lines.append(f"### {labels.get(category, category)}（{len(hits)} 处）")
        for h in hits[:15]:
            note = f"｜{h['note']}" if h.get("note") else ""
            lines.append(f"- L{h['line']} · `{h['phrase']}` · …{h['snippet']}…{note}")
        if len(hits) > 15:
            lines.append(f"- … 另有 {len(hits) - 15} 处未列出，见 JSON 报告")
        lines.append("")

    if result["banned"]:
        any_issue = True
        lines.append(f"### 自定义禁用词/句式（{len(result['banned'])} 处，必须处理）")
        for h in result["banned"][:30]:
            lines.append(f"- L{h['line']} · `{h['phrase']}` · …{h['snippet']}…")
        lines.append("")

    if result["emotion_hits"]:
        any_issue = True
        lines.append(f"### 情绪标签化候选（{len(result['emotion_hits'])} 处，需人工判断）")
        for h in result["emotion_hits"][:20]:
            lines.append(f"- L{h['line']} · `{h['phrase']}` · …{h['snippet']}…")
        if len(result["emotion_hits"]) > 20:
            lines.append(f"- … 另有 {len(result['emotion_hits']) - 20} 处未列出")
        lines.append("")

    if result["name_rule_hits"]:
        any_issue = True
        lines.append(f"### 称呼规则复核（{len(result['name_rule_hits'])} 处）")
        for h in result["name_rule_hits"][:20]:
            lines.append(f"- L{h['line']} · `{h['phrase']}` · {h['note']} · …{h['snippet']}…")
        lines.append("")

    if not any_issue:
        lines.append("未命中内置套路词表或自定义禁用项。注意：这不等于没有人味，仍要做语义复核。")
        lines.append("")

    if result.get("adverb_counts"):
        lines.append("### AI 高频副词密度（参考）")
        lines.append("")
        items = sorted(result["adverb_counts"].items(), key=lambda x: (-x[1], x[0]))
        lines.append("、".join(f"`{k}`×{v}" for k, v in items[:12]) + f"；合计 {result['adverb_total']} 次（{m['ai_adverb_per_1000']}/千字）")
        lines.append("")

    lines.extend([
        "## 四、必须人工/模型做的语义复核",
        "",
        "脚本查不到“灵魂”，逐项对照项目文件核查：",
        "",
        "- [ ] **底色对齐**：对照 `style/style-soul.md`，本章的情绪浓度、克制程度、价值判断是否跑偏？",
        "- [ ] **情绪呈现**：有没有把情绪说破？能否把至少 1/3 的直白情绪句改成动作、物件、停顿、潜台词？",
        "- [ ] **角色选择**：角色的关键决定是否符合 `roles/roles.json` 中的信念、创伤、防御方式，而不是只为推动剧情？",
        "- [ ] **角色声音**：遮住名字，能否分辨是谁在说话？",
        "- [ ] **连续性**：对照 `world/continuity.json`，本章新增事实、物品、时间线、伏笔是否已登记？",
        "- [ ] **仿写纯度**：是否出现了对标原文的独特句子、独特比喻或情节桥段的近复制？如有，必须重写。",
        "",
        "> 说明：本报告是启发式体温计，不是判官。优先处理“自定义禁用项”和高频套路短语；不要为了降分把文字改得机械、残缺或全篇短句。",
        "",
    ])
    return "\n".join(lines)


def risk_from_density(value: float, medium: float, high: float) -> str:
    if value >= high:
        return "高"
    if value >= medium:
        return "中"
    return "低"


def cmd_audit(args: argparse.Namespace) -> int:
    chapter_path = Path(args.chapter).expanduser().resolve()
    if not chapter_path.exists():
        safe_console(f"错误：找不到章节文件: {chapter_path}")
        return 1
    text = read_text(chapter_path)
    lex = load_lexicons()
    project_dir, pj, profile, roles_data = load_project_context(args.project)
    rules = pj.get("rules", {}) if pj else {}

    metrics = compute_metrics(text, lex)
    cliche = scan_cliches(text, lex, rules)
    emotion_hits = count_emotion_label_hits(text, lex)
    adverb_count, adverb_hits = count_phrase_occurrences(text, lex.get("ai_adverbs", []))
    adverb_counter = Counter(h["phrase"] for h in adverb_hits)
    name_rule_hits = find_name_rule_hits(text, roles_data)

    drift = None
    if profile:
        score, rows = compare_metrics(metrics, profile.get("metrics", {}))
        drift = {"score": score, "level": drift_level(score), "rows": rows}

    cliche_total = cliche["total"]
    counts = {
        "cliche_total": cliche_total,
        "cliche_per_1000": rate_per_1000(cliche_total, metrics["chars"]),
        "emotion_label": len(emotion_hits),
        "emotion_label_per_1000": rate_per_1000(len(emotion_hits), metrics["chars"]),
        "adverb_total": adverb_count,
        "banned": len(cliche["banned"]),
        "name_rule": len(name_rule_hits),
    }

    result: Dict[str, Any] = {
        "schema_version": "1.0",
        "generated_at": now_bj(),
        "chapter_file": str(chapter_path),
        "project": str(project_dir) if project_dir else None,
        "metrics": metrics,
        "drift": drift,
        "counts": counts,
        "issues": cliche,
        "banned": cliche["banned"],
        "emotion_hits": [
            {"line": line_no(text, pos), "phrase": word, "snippet": snip}
            for pos, word, snip in emotion_hits
        ],
        "adverb_counts": dict(adverb_counter),
        "adverb_total": adverb_count,
        "name_rule_hits": name_rule_hits,
    }

    md = render_audit_md(result)
    if args.out:
        out_path = Path(args.out).expanduser().resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(md, encoding="utf-8")
        safe_console(f"[OK] 审计报告: {out_path}")
    else:
        safe_console(md)

    if args.json:
        json_path = Path(args.json).expanduser().resolve()
        write_json(json_path, result)
        safe_console(f"[OK] JSON: {json_path}")

    safe_console(
        f"摘要: 漂移 {drift['score'] if drift else '—'}（{drift['level'] if drift else '无基线'}） | "
        f"套路 {counts['cliche_total']} 处 | 情绪标签 {counts['emotion_label']} 处 | 禁用 {counts['banned']} 处"
    )

    if args.strict:
        bad = (
            counts["banned"] > 0
            or counts["cliche_per_1000"] >= 5.0
            or counts["emotion_label_per_1000"] >= 3.0
            or (drift is not None and drift["score"] >= 60)
        )
        return 2 if bad else 0
    return 0


# ---------------------------------------------------------------------------
# 项目初始化与章节创建
# ---------------------------------------------------------------------------

def copy_template_tree(target: Path, force: bool) -> List[str]:
    copied: List[str] = []
    TEMPLATE_DIR.mkdir(parents=True, exist_ok=True)
    for src in TEMPLATE_DIR.rglob("*"):
        rel = src.relative_to(TEMPLATE_DIR)
        dst = target / rel
        if src.is_dir():
            dst.mkdir(parents=True, exist_ok=True)
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.exists() and not force:
            continue
        shutil.copy2(src, dst)
        copied.append(str(rel))
    return copied


def cmd_init(args: argparse.Namespace) -> int:
    project_dir = Path(args.project_dir).expanduser().resolve()
    project_dir.mkdir(parents=True, exist_ok=True)
    if not TEMPLATE_DIR.exists():
        safe_console(f"错误：技能模板目录不存在: {TEMPLATE_DIR}")
        return 1
    copied = copy_template_tree(project_dir, force=args.force)
    for sub in ("style", "roles", "world", "outline", "chapters", "adapters/shortdrama"):
        (project_dir / sub).mkdir(parents=True, exist_ok=True)

    pj_path = project_dir / "project.json"
    try:
        pj = load_json(pj_path) if pj_path.exists() else {}
    except Exception:
        pj = {}
    pj.setdefault("schema_version", "2.0")
    pj.setdefault("project_id", uuid.uuid4().hex[:10])
    pj["title"] = args.title or pj.get("title") or "未命名项目"
    pj["genre"] = args.genre or pj.get("genre") or ""
    pj["platform"] = args.platform or pj.get("platform") or ""
    pj.setdefault("language", "zh-CN")
    pj["imitation_purity"] = args.purity or pj.get("imitation_purity") or "神似"
    pj.setdefault("pov", "第三人称限知")
    pj.setdefault("style", {
        "profile_path": "style/style-profile.json",
        "auto_analysis_path": "style/style-auto-analysis.md",
        "writing_dna_auto_path": "style/writing-dna.auto.md",
        "writing_dna_path": "style/writing-dna.md",
        "language_dna_path": "style/language-dna.md",
        "structure_dna_path": "style/structure-dna.md",
        "perspective_dna_path": "style/perspective-dna.md",
        "visual_dna_path": "style/visual-dna.md",
        "guide_path": "style/style-guide.md",
        "soul_path": "style/style-soul.md",
        "samples_positive_path": "style/samples-positive.md",
        "samples_negative_path": "style/samples-negative.md",
        "source_sha256": "",
        "source_word_count": 0,
        "calibrated_at": ""
    })
    pj.setdefault("rules", {
        "banned_words": [],
        "banned_patterns": [],
        "whitelist": [],
        "prefer_terms": {},
        "name_rules": [],
        "sentence_length_target": None,
        "dialogue_ratio_target": None,
        "allow_internal_thought": True,
        "max_simile_per_1000": 2.5,
        "max_emotion_label_per_1000": 1.0
    })
    pj.setdefault("output", {
        "chapters_dir": "chapters",
        "chapter_folder_pattern": "第{number}章-{title}",
        "shortdrama_dir": "adapters/shortdrama"
    })
    write_json(pj_path, pj)

    # 账本模板：立项交接建项目时就建好 world/ledger.json（空账，写前填）
    led_path = project_dir / "world" / "ledger.json"
    if not led_path.exists() or args.force:
        try:
            import ledger as ledger_mod
            ld = ledger_mod.empty_ledger()
            ld["updated_at"] = ledger_mod.now_bj()
            ld["calendar"]["era"] = ""
            write_json(led_path, ld)
            safe_console("  - world/ledger.json（账本模板：时间/数值/倒计时/限额/持有者）")
        except Exception as e:
            safe_console(f"  （账本模板未建：{e}）")

    safe_console(f"[OK] 项目已初始化: {project_dir}")
    if copied:
        safe_console("新建/覆盖文件:")
        for c in copied:
            safe_console(f"  - {c}")
    safe_console("下一步:")
    safe_console("  1. 运行 writing_dna.py distill <对标文件或目录> --project <项目> --label <作品-作者>")
    safe_console("  2. 人工填写五份 DNA、style-soul.md、style-guide.md、samples-*.md")
    safe_console("  3. 填写 roles/roles.json、world/continuity.json、world/terminology.json，以及 world/ledger.json（第1天日历/起始数值/限额），并 check-state")
    safe_console("  4. search_index.py index → 分支推演 → new-chapter → 写正文")
    safe_console("  5. gate_audit.py → consistency.json → originality.py → chapter_commit.py commit")
    return 0


def sanitize_filename(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name).strip().strip(".")
    return cleaned[:60] if cleaned else "未命名"


def render_chapter_brief(number: int, title: str) -> str:
    tpl = TEMPLATE_DIR / "outline" / "chapter-brief.md"
    if tpl.exists():
        content = read_text(tpl)
        content = content.replace("{{NUMBER}}", str(number)).replace("{{TITLE}}", title)
        return content
    return f"# 第{number}章 · {title}\n\n## 本章目标\n\n## 角色想要 / 阻碍 / 取舍\n\n## 情绪与潜台词\n"


def cmd_new_chapter(args: argparse.Namespace) -> int:
    project_dir = Path(args.project_dir).expanduser().resolve()
    if not (project_dir / "project.json").exists():
        safe_console(f"错误：项目尚未初始化: {project_dir}")
        return 1
    title = sanitize_filename(args.title)
    folder = project_dir / "chapters" / f"第{args.number}章-{title}"
    folder.mkdir(parents=True, exist_ok=True)
    brief = folder / "brief.md"
    if not brief.exists():
        brief.write_text(render_chapter_brief(args.number, title), encoding="utf-8")
    # 有账本就把「写前状态条」贴到 brief 标题下（已贴过的不重复贴）
    led_file = project_dir / "world" / "ledger.json"
    if led_file.exists():
        try:
            import ledger as ledger_mod
            _b = brief.read_text(encoding="utf-8")
            if "【写前状态条】" not in _b:
                _ld = ledger_mod.normalize(load_json(led_file) or {})
                _bar = ledger_mod.render_brief(_ld, chapter=args.number - 1 if args.number > 1 else None)
                _lines = _b.splitlines()
                if _lines and _lines[0].startswith("#"):
                    _head, _rest = _lines[0], _lines[1:]
                    _new = _head + "\n\n> " + _bar.replace("\n", "\n> ") + "\n" + "\n".join(_rest)
                else:
                    _new = "> " + _bar.replace("\n", "\n> ") + "\n\n" + _b
                brief.write_text(_new, encoding="utf-8")
                safe_console("  - brief.md 已贴入【写前状态条】（来自 world/ledger.json）")
        except Exception as e:
            safe_console(f"  （写前状态条未贴：{e}）")
    body = folder / "正文.md"
    if not body.exists():
        body.write_text(f"# 第{args.number}章 {title}\n\n", encoding="utf-8")
    cons = folder / "consistency.json"
    cons_tpl = TEMPLATE_DIR / "outline" / "consistency-review.json"
    if not cons.exists() and cons_tpl.exists():
        shutil.copy2(cons_tpl, cons)
    safe_console(f"[OK] 章节目录: {folder}")
    safe_console(f"  - {brief.name}")
    safe_console(f"  - {body.name}")
    if cons.exists():
        safe_console(f"  - {cons.name}（六项一致性复核表）")
    return 0


# ---------------------------------------------------------------------------
# 状态检查
# ---------------------------------------------------------------------------

def cmd_check_state(args: argparse.Namespace) -> int:
    project_dir = Path(args.project_dir).expanduser().resolve()
    errors: List[str] = []
    warnings: List[str] = []

    pj_path = project_dir / "project.json"
    if not pj_path.exists():
        errors.append(f"缺少 project.json: {pj_path}")
        pj = {}
    else:
        try:
            pj = load_json(pj_path)
        except Exception as e:
            errors.append(f"project.json 不是合法 JSON: {e}")
            pj = {}

    roles_path = project_dir / "roles" / "roles.json"
    roles_data: Dict[str, Any] = {}
    if not roles_path.exists():
        errors.append(f"缺少 roles/roles.json: {roles_path}")
    else:
        try:
            roles_data = load_json(roles_path)
            if not isinstance(roles_data, dict):
                errors.append("roles.json 顶层必须是对象（包含 roles 数组）")
                roles_data = {}
        except Exception as e:
            errors.append(f"roles.json 不是合法 JSON: {e}")

    roles = roles_data.get("roles", []) if isinstance(roles_data, dict) else []
    if not isinstance(roles, list):
        errors.append("roles.json 的 roles 必须是数组")
        roles = []
    role_ids: Dict[str, Dict[str, Any]] = {}
    role_names: Dict[str, Dict[str, Any]] = {}
    for i, role in enumerate(roles, 1):
        if not isinstance(role, dict):
            errors.append(f"roles[{i}] 不是对象")
            continue
        rid = role.get("id")
        name = role.get("name")
        if not rid:
            errors.append(f"roles[{i}] 缺少 id")
            continue
        if "占位" in str(rid) or "占位" in str(name or "") or "角色姓名" in str(name or ""):
            warnings.append(f"角色 {rid} 仍是模板占位内容，请替换为真实角色")
        if rid in role_ids:
            errors.append(f"角色 id 重复: {rid}")
        role_ids[rid] = role
        if name:
            if name in role_names:
                warnings.append(f"角色姓名重复: {name}（{role_names[name].get('id')} / {rid}）")
            role_names[name] = role
        for key in ("core_beliefs", "fears", "wounds", "defenses", "obsessions", "private_anchors"):
            if key not in role:
                warnings.append(f"角色 {rid} 缺少字段 {key}（建议补全，避免扁平化）")
            elif not role.get(key):
                warnings.append(f"角色 {rid} 的 {key} 为空")
        voice = role.get("voice")
        if not isinstance(voice, dict) or not voice:
            warnings.append(f"角色 {rid} 缺少 voice 声线设定")
        state = role.get("state")
        if not isinstance(state, dict) or not state:
            warnings.append(f"角色 {rid} 缺少 state 当前状态")
        guard = role.get("ooc_guardrails")
        if not guard:
            warnings.append(f"角色 {rid} 缺少 ooc_guardrails（至少写 2 条“绝不会做/绝不会说”）")
        address = role.get("address") or {}
        if address.get("full_name") and address.get("common") and not address.get("full_name_allowed_contexts"):
            warnings.append(f"角色 {rid} 设置了大名/常用称呼，但未写 full_name_allowed_contexts")

    cont_path = project_dir / "world" / "continuity.json"
    cont: Dict[str, Any] = {}
    if not cont_path.exists():
        errors.append(f"缺少 world/continuity.json: {cont_path}")
    else:
        try:
            cont = load_json(cont_path)
            if not isinstance(cont, dict):
                errors.append("continuity.json 顶层必须是对象")
                cont = {}
        except Exception as e:
            errors.append(f"continuity.json 不是合法 JSON: {e}")

    if cont:
        for key in ("timeline", "foreshadowing", "items", "facts", "chapter_summaries"):
            if key not in cont:
                warnings.append(f"continuity.json 缺少字段 {key}")
            elif not isinstance(cont.get(key), list):
                errors.append(f"continuity.json 的 {key} 必须是数组")

        current_chapter = cont.get("current_chapter", 0)
        if not isinstance(current_chapter, int):
            warnings.append("continuity.json 的 current_chapter 建议使用整数")

        for fact in cont.get("facts", []) or []:
            if not isinstance(fact, dict):
                errors.append("facts 中存在非对象条目")
                continue
            fid = fact.get("id", "?")
            for rid in fact.get("known_by", []) or []:
                if rid not in role_ids:
                    errors.append(f"事实 {fid} 的 known_by 引用了不存在的角色 id: {rid}（known_by 只能填 roles.json 里的角色 id，如 hero；称呼/大名请先换成对应 id，新角色先建卡）")
            if "reader_knows" not in fact:
                warnings.append(f"事实 {fid} 缺少 reader_knows，无法区分作者真相与读者已知")

        for fs in cont.get("foreshadowing", []) or []:
            if not isinstance(fs, dict):
                errors.append("foreshadowing 中存在非对象条目")
                continue
            fid = fs.get("id", "?")
            status = fs.get("status", "open")
            if status not in ("open", "paid_off", "dropped", "open_planned"):
                warnings.append(f"伏笔 {fid} 的 status 非常规值: {status}")
            planted = fs.get("planted_chapter")
            if status == "open" and isinstance(planted, int) and isinstance(current_chapter, int):
                age = current_chapter - planted
                if age >= 20:
                    warnings.append(f"伏笔 {fid} 已埋 {age} 章仍未回收（status=open）")
            if status == "paid_off" and fs.get("payoff_chapter") is None:
                warnings.append(f"伏笔 {fid} 标记为 paid_off 但缺少 payoff_chapter")

        for item in cont.get("items", []) or []:
            if not isinstance(item, dict):
                errors.append("items 中存在非对象条目")
                continue
            holder = item.get("holder")
            if holder and holder not in role_ids and holder not in ("none", "unknown", "lost", "scene"):
                warnings.append(f"物品 {item.get('id', '?')} 的 holder 不是已登记角色 id: {holder}")

    # 账本（world/ledger.json，存在才检查）
    ledger_file = project_dir / "world" / "ledger.json"
    if ledger_file.exists():
        try:
            import ledger as ledger_mod
            _ld = ledger_mod.normalize(load_json(ledger_file) or {})
            _le, _lw, _li = ledger_mod.check_ledger(_ld, set(role_ids.keys()))
            errors.extend(f"[账本] {e}" for e in _le)
            warnings.extend(f"[账本] {w}" for w in _lw)
        except Exception as _e:
            warnings.append(f"[账本] world/ledger.json 检查异常: {_e}")

    level = "通过" if not errors else "失败"
    safe_console(f"状态检查: {level} | 错误 {len(errors)} | 警告 {len(warnings)}")
    if errors:
        safe_console("\n[错误]")
        for e in errors:
            safe_console(f"  - {e}")
    if warnings:
        safe_console("\n[警告/待补全]")
        for w in warnings:
            safe_console(f"  - {w}")
    if not errors and not warnings:
        safe_console("角色与连续性文件结构完整，无警告。")

    payload = {
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "roles": len(role_ids),
        "current_chapter": cont.get("current_chapter") if isinstance(cont, dict) else None,
    }
    if args.json:
        write_json(Path(args.json).expanduser().resolve(), payload)
    return 0 if not errors else 2


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="style_forge",
        description="novel-style-forge：文风拆解、仿写审计、角色与连续性检查",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="初始化小说项目")
    p_init.add_argument("project_dir")
    p_init.add_argument("--title", default="")
    p_init.add_argument("--genre", default="")
    p_init.add_argument("--platform", default="")
    p_init.add_argument("--purity", choices=["神似", "形似", "复刻"], default="神似")
    p_init.add_argument("--force", action="store_true", help="覆盖已有模板文件（慎用）")
    p_init.set_defaults(func=cmd_init)

    p_analyze = sub.add_parser("analyze", help="分析对标文本并生成风格档案")
    p_analyze.add_argument("sources", nargs="+", help="对标文本文件或目录")
    p_analyze.add_argument("--project", default="", help="绑定到项目目录（写入 style/）")
    p_analyze.add_argument("--out", default="", help="未绑定项目时的 profile 输出路径")
    p_analyze.add_argument("--md", default="", help="未绑定项目时的报告输出路径")
    p_analyze.add_argument("--label", default="", help="风格标签，如“原作A-冷峻短句”")
    p_analyze.set_defaults(func=cmd_analyze)

    p_audit = sub.add_parser("audit", help="审计章节草稿")
    p_audit.add_argument("chapter")
    p_audit.add_argument("--project", default="", help="项目目录，用于加载风格基线/角色/规则")
    p_audit.add_argument("--out", default="", help="Markdown 报告输出路径")
    p_audit.add_argument("--json", default="", help="JSON 报告输出路径")
    p_audit.add_argument("--strict", action="store_true", help="命中高风险时退出码 2")
    p_audit.set_defaults(func=cmd_audit)

    p_check = sub.add_parser("check-state", help="检查角色与连续性文件")
    p_check.add_argument("project_dir")
    p_check.add_argument("--json", default="")
    p_check.set_defaults(func=cmd_check_state)

    p_new = sub.add_parser("new-chapter", help="创建章节文件夹与 brief")
    p_new.add_argument("project_dir")
    p_new.add_argument("--number", type=int, required=True)
    p_new.add_argument("--title", required=True)
    p_new.set_defaults(func=cmd_new_chapter)

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except FileNotFoundError as e:
        safe_console(f"错误：{e}")
        return 1
    except json.JSONDecodeError as e:
        safe_console(f"错误：JSON 解析失败：{e}")
        return 1
    except Exception as e:  # noqa: BLE001
        safe_console(f"错误：{type(e).__name__}: {e}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())