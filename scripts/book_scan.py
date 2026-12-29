#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
book_scan.py — 全书轻量测绘（L0，不调用大模型）

对整本对标小说逐章提取可统计指标，生成：
  - book-map.json          全书测绘数据（章节指标/阶段趋势/异常章节）
  - chapter-metrics.csv    逐章指标表（utf-8-sig，可用 Excel 打开）
  - book-map.md            人读版测绘报告
  - book-map.html          交互式趋势看板（HTML5+CSS3+JS+emoji）

用法：
  python -X utf8 book_scan.py scan "<对标文件或目录>" --out "<输出目录>" [--project "<项目目录>"] [--label "作品-作者"]
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import math
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import style_forge as sf
import writing_dna as wd
import text_structure as ts

OUTPUT_FILES = ("book-map.json", "chapter-metrics.csv", "book-map.md", "book-map.html")

CSV_COLUMNS = [
    "chapter_no", "seq_no", "chapter_no_source", "title", "chars", "paragraphs", "sentences",
    "sentence_len_mean", "sentence_len_median", "sentence_len_cv",
    "short_sentence_ratio", "long_sentence_ratio", "paragraph_len_mean",
    "dialogue_ratio", "dialogue_chars", "question_density", "exclamation_density",
    "ellipsis_density", "comma_per_sentence", "simile_per_1000", "ai_adverb_per_1000",
    "emotion_label_count", "emotion_label_per_1000", "cliche_count", "cliche_per_1000",
    "first_person_count", "first_person_per_1000", "opening_type", "ending_type",
    "roles_present", "role_mentions", "cliche_top", "ending_snippet", "source_file",
]


def safe_console(text: str = "") -> None:
    try:
        print(text)
    except UnicodeEncodeError:
        enc = getattr(sys.stdout, "encoding", None) or "utf-8"
        print(text.encode("utf-8", errors="replace").decode(enc, errors="replace"))


def _pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def collect_files(inputs: Sequence[str]) -> List[Path]:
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
        raise FileNotFoundError("没有找到可扫描的 .txt / .md 文件")
    return sorted(set(f.resolve() for f in files))


CN_DIGITS = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
CN_UNITS = {"十": 10, "百": 100, "千": 1000}


def cn_numeral_to_int(s: str) -> Optional[int]:
    """把“五百二十五”这类中文数字转成 525；失败返回 None。"""
    if not s:
        return None
    if s.isdigit():
        return int(s)
    total = 0
    section = 0
    number = 0
    for ch in s:
        if ch in CN_DIGITS:
            number = CN_DIGITS[ch]
        elif ch in CN_UNITS:
            unit = CN_UNITS[ch]
            if number == 0:
                number = 1
            section += number * unit
            number = 0
        elif ch == "万":
            section = (section + number) * 10000
            total += section
            section = 0
            number = 0
        else:
            return None
    return total + section + number


def load_book(inputs: Sequence[str]) -> Tuple[List[Path], List[Dict[str, Any]]]:
    """把一本/多本作品切成章节；无“第X章”标题时按约 2500 字分块。"""
    files = collect_files(inputs)
    chapters: List[Dict[str, Any]] = []
    for f in files:
        text = sf.read_text(f)
        parts = wd.split_chapters(text)
        if parts:
            for ch in parts:
                chapters.append({"title": ch["title"], "text": ch["text"], "source_file": f.name})
            continue
        # 没有章节标题：按段落聚合成约 2500 字的块，保证全书测绘仍可用
        paras = sf.split_paragraphs(text)
        buf: List[str] = []
        size = 0
        blocks: List[str] = []
        for p in paras:
            if buf and size + len(p) > 2500:
                blocks.append("\n".join(buf))
                buf, size = [], 0
            buf.append(p)
            size += len(p)
        if buf:
            blocks.append("\n".join(buf))
        for i, b in enumerate(blocks, 1):
            chapters.append({"title": f"{f.stem}-{i}", "text": b, "source_file": f.name})
    for i, ch in enumerate(chapters, 1):
        ch["seq_no"] = i
        parsed = ts.parse_chapter_no(ch["title"])
        ch["chapter_no"] = parsed if parsed is not None and parsed > 0 else i
        ch["chapter_no_source"] = "title" if parsed is not None and parsed > 0 else "seq"
    # 同名章号冲突时退回序号并顺延，保证唯一
    seen: set = set()
    for ch in chapters:
        if ch["chapter_no"] in seen:
            candidate = ch["seq_no"]
            while candidate in seen:
                candidate += 1
            ch["chapter_no"] = candidate
            ch["chapter_no_source"] = "seq"
        seen.add(ch["chapter_no"])
    if not chapters:
        raise ValueError("没有识别出任何可扫描的正文内容")
    return files, chapters


def load_role_aliases(project: Optional[Path]) -> List[Tuple[str, List[str]]]:
    if not project:
        return []
    p = project / "roles" / "roles.json"
    if not p.exists():
        return []
    try:
        data = sf.load_json(p)
    except Exception:
        return []
    out: List[Tuple[str, List[str]]] = []
    for r in data.get("roles", []) if isinstance(data, dict) else []:
        if not isinstance(r, dict):
            continue
        addr = r.get("address") if isinstance(r.get("address"), dict) else {}
        aliases: List[str] = []
        for x in (addr.get("common"), addr.get("full_name"), r.get("name")):
            if isinstance(x, str) and x.strip():
                aliases.append(x.strip())
        aliases = list(dict.fromkeys(aliases))
        if aliases:
            out.append((r.get("id") or aliases[0], aliases))
    return out


def opening_type(text: str) -> str:
    paras = sf.split_paragraphs(text)
    first = paras[0] if paras else ""
    if re.search(r"[“”「」『』\"]", first):
        return "对白"
    if any(ch in first[:24] for ch in wd.ACTION_CHARS):
        return "动作"
    if any(w in first[:36] for w in wd.WEATHER):
        return "环境"
    return "叙述"


def ending_type(text: str) -> str:
    paras = sf.split_paragraphs(text)
    last = paras[-1] if paras else ""
    tail = last.rstrip()
    if tail.endswith(("？", "?")):
        return "提问/悬念"
    if tail.endswith(("…", "...")) or "…" in tail[-4:]:
        return "留白/未完成"
    if re.search(r"[“”「」『』\"]", last):
        return "对白"
    if tail.endswith(("！", "!")):
        return "情绪冲击"
    return "叙述/动作"


def scan_chapter(ch: Dict[str, Any], lex: Dict[str, Any], role_aliases: Sequence[Tuple[str, List[str]]]) -> Dict[str, Any]:
    text = ch["text"]
    m = sf.compute_metrics(text, lex)
    chars = max(1, int(m.get("chars") or 0))
    cl = sf.scan_cliches(text, lex, {})
    cliche_count = int(cl.get("total") or 0)
    phrase_counts = Counter()
    for cat_hits in (cl.get("grouped") or {}).values():
        for h in cat_hits:
            phrase_counts[h.get("phrase", "")] += 1
    cliche_top = "；".join(f"{w}×{c}" for w, c in phrase_counts.most_common(3) if w)
    role_counts: Dict[str, int] = {}
    for rid, aliases in role_aliases:
        cnt = sum(text.count(a) for a in aliases)
        if cnt:
            role_counts[rid] = cnt
    first_person_count = text.count("我")
    paras = sf.split_paragraphs(text)
    ending_snippet = re.sub(r"\s+", " ", paras[-1])[:80] if paras else ""
    return {
        "chapter_no": ch["chapter_no"],
        "seq_no": ch.get("seq_no", ch["chapter_no"]),
        "chapter_no_source": ch.get("chapter_no_source", "seq"),
        "title": ch["title"],
        "source_file": ch.get("source_file", ""),
        "chars": chars,
        "paragraphs": int(m.get("paragraphs") or 0),
        "sentences": int(m.get("sentences") or 0),
        "sentence_len_mean": float(m.get("sentence_len_mean") or 0.0),
        "sentence_len_median": float(m.get("sentence_len_median") or 0.0),
        "sentence_len_cv": float(m.get("sentence_len_cv") or 0.0),
        "short_sentence_ratio": float(m.get("short_sentence_ratio") or 0.0),
        "long_sentence_ratio": float(m.get("long_sentence_ratio") or 0.0),
        "paragraph_len_mean": float(m.get("paragraph_len_mean") or 0.0),
        "dialogue_ratio": float(m.get("dialogue_ratio") or 0.0),
        "dialogue_chars": int(m.get("dialogue_chars") or 0),
        "question_density": float(m.get("question_density") or 0.0),
        "exclamation_density": float(m.get("exclamation_density") or 0.0),
        "ellipsis_density": float(m.get("ellipsis_density") or 0.0),
        "comma_per_sentence": float(m.get("comma_per_sentence") or 0.0),
        "simile_per_1000": float(m.get("simile_per_1000") or 0.0),
        "ai_adverb_per_1000": float(m.get("ai_adverb_per_1000") or 0.0),
        "emotion_label_count": int(m.get("emotion_label_count") or 0),
        "emotion_label_per_1000": float(m.get("emotion_label_per_1000") or 0.0),
        "cliche_count": cliche_count,
        "cliche_per_1000": sf.rate_per_1000(cliche_count, chars),
        "first_person_count": first_person_count,
        "first_person_per_1000": sf.rate_per_1000(first_person_count, chars),
        "opening_type": opening_type(text),
        "ending_type": ending_type(text),
        "roles_present": "、".join(role_counts.keys()),
        "role_mentions": role_counts,
        "cliche_top": cliche_top,
        "ending_snippet": ending_snippet,
    }


def summarize(rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    if not rows:
        return {"chapters": 0, "chars": 0}
    n = len(rows)
    chars = sum(int(r["chars"]) for r in rows) or 1
    return {
        "chapters": n,
        "chars": chars,
        "chars_mean": round(chars / n, 1),
        "chars_min": min(int(r["chars"]) for r in rows),
        "chars_max": max(int(r["chars"]) for r in rows),
        "sentence_len_mean": round(sum(float(r["sentence_len_mean"]) for r in rows) / n, 2),
        "sentence_len_cv": round(sum(float(r["sentence_len_cv"]) for r in rows) / n, 4),
        "short_sentence_ratio": round(sum(float(r["short_sentence_ratio"]) for r in rows) / n, 4),
        "long_sentence_ratio": round(sum(float(r["long_sentence_ratio"]) for r in rows) / n, 4),
        "paragraph_len_mean": round(sum(float(r["paragraph_len_mean"]) for r in rows) / n, 2),
        "dialogue_ratio": round(sum(int(r["dialogue_chars"]) for r in rows) / chars, 4),
        "question_density": round(sum(float(r["question_density"]) for r in rows) / n, 2),
        "exclamation_density": round(sum(float(r["exclamation_density"]) for r in rows) / n, 2),
        "ellipsis_density": round(sum(float(r["ellipsis_density"]) for r in rows) / n, 2),
        "simile_per_1000": round(sum(float(r["simile_per_1000"]) for r in rows) / n, 2),
        "ai_adverb_per_1000": round(sum(float(r["ai_adverb_per_1000"]) for r in rows) / n, 2),
        "emotion_label_per_1000": round(sum(int(r["emotion_label_count"]) for r in rows) * 1000.0 / chars, 2),
        "cliche_per_1000": round(sum(int(r["cliche_count"]) for r in rows) * 1000.0 / chars, 2),
        "first_person_per_1000": round(sum(int(r["first_person_count"]) for r in rows) * 1000.0 / chars, 2),
    }


def build_segments(rows: Sequence[Dict[str, Any]], n_segments: int = 5) -> List[Dict[str, Any]]:
    n = len(rows)
    if n == 0:
        return []
    k = max(1, min(n_segments, n))
    segments = []
    for i in range(k):
        start = int(i * n / k)
        end = int((i + 1) * n / k) - 1
        if end < start:
            continue
        chunk = rows[start:end + 1]
        s = summarize(chunk)
        s.update({
            "index": i + 1,
            "label": f"第{i + 1}段（第{chunk[0]['chapter_no']}–{chunk[-1]['chapter_no']}章）",
            "start_chapter": chunk[0]["chapter_no"],
            "end_chapter": chunk[-1]["chapter_no"],
        })
        segments.append(s)
    return segments


def build_outliers(rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    specs = [
        ("最长章", "chars", True, 5, "字"),
        ("最短章", "chars", False, 5, "字"),
        ("对白占比最高", "dialogue_ratio", True, 4, ""),
        ("对白占比最低", "dialogue_ratio", False, 3, ""),
        ("套路密度最高", "cliche_per_1000", True, 5, "/千字"),
        ("情绪标签密度最高", "emotion_label_per_1000", True, 4, "/千字"),
        ("句长均值最长", "sentence_len_mean", True, 3, "字"),
        ("句长均值最短", "sentence_len_mean", False, 3, "字"),
        ("第一人称词最高", "first_person_per_1000", True, 3, "/千字"),
    ]
    out: List[Dict[str, Any]] = []
    for label, key, desc, k, unit in specs:
        ranked = sorted(rows, key=lambda r: float(r.get(key, 0.0)), reverse=desc)[:k]
        items = []
        for r in ranked:
            v = float(r.get(key, 0.0))
            if key in ("dialogue_ratio", "short_sentence_ratio", "long_sentence_ratio"):
                val_text = _pct(v)
            elif key == "chars":
                val_text = f"{int(v)}字"
            else:
                val_text = f"{v:g}{unit}"
            items.append({
                "chapter_no": r["chapter_no"], "title": r["title"], "value": round(v, 4) if isinstance(v, float) else v,
                "value_text": val_text,
            })
        out.append({"metric": key, "label": label, "direction": "high" if desc else "low", "chapters": items})
    return out


def build_book_map(files: Sequence[Path], rows: Sequence[Dict[str, Any]], label: str, n_segments: int = 5) -> Dict[str, Any]:
    summary = summarize(rows)
    segments = build_segments(rows, n_segments)
    outliers = build_outliers(rows)
    return {
        "schema_version": "1.0",
        "generated_at": sf.now_bj(),
        "label": label,
        "source": {"files": [str(f) for f in files], "file_count": len(files)},
        "summary": summary,
        "segments": segments,
        "outliers": outliers,
        "chapters": list(rows),
        "notes": [
            "本测绘只做可统计特征，不判断作者底色、价值判断和留白分寸。",
            "章节切分优先识别“第X章/回/节/卷”；无标题时按约 2500 字分块。",
            "阶段趋势为按章指标的算术均值/加权值，仅用于发现漂移与异常，不是结论。",
        ],
    }


def write_csv(path: Path, rows: Sequence[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=CSV_COLUMNS, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            item = {}
            for k in CSV_COLUMNS:
                v = r.get(k, "")
                if k == "role_mentions" and isinstance(v, dict):
                    v = "；".join(f"{a}:{b}" for a, b in v.items())
                item[k] = v
            w.writerow(item)


def render_md(bm: Dict[str, Any]) -> str:
    s = bm["summary"]
    lines = [
        f"# 全书测绘报告 · {bm.get('label', '')}",
        "",
        f"- 生成时间：{bm['generated_at']}",
        f"- 来源文件：{', '.join(Path(x).name for x in bm['source']['files'])}",
        f"- 章节数：{s.get('chapters', 0)}；有效字数：{s.get('chars', 0)}",
        "",
        "## 一、全书总览",
        "",
        "| 指标 | 数值 |",
        "|---|---:|",
        f"| 章节数 | {s.get('chapters', 0)} |",
        f"| 有效字数（去空白） | {s.get('chars', 0)} |",
        f"| 章均字数 / 最短 / 最长 | {s.get('chars_mean', 0)} / {s.get('chars_min', 0)} / {s.get('chars_max', 0)} |",
        f"| 句长均值 | {s.get('sentence_len_mean', 0)} 字 |",
        f"| 句长变异系数 CV | {s.get('sentence_len_cv', 0)} |",
        f"| 短句占比（≤10字） | {_pct(float(s.get('short_sentence_ratio', 0)))} |",
        f"| 长句占比（≥30字） | {_pct(float(s.get('long_sentence_ratio', 0)))} |",
        f"| 段落长度均值 | {s.get('paragraph_len_mean', 0)} 字 |",
        f"| 对白占比 | {_pct(float(s.get('dialogue_ratio', 0)))} |",
        f"| 问号 / 感叹号 / 省略号密度（每千字） | {s.get('question_density', 0)} / {s.get('exclamation_density', 0)} / {s.get('ellipsis_density', 0)} |",
        f"| 比喻引导词密度（每千字） | {s.get('simile_per_1000', 0)} |",
        f"| AI 高频副词密度（每千字） | {s.get('ai_adverb_per_1000', 0)} |",
        f"| 情绪标签密度（每千字） | {s.get('emotion_label_per_1000', 0)} |",
        f"| 套路短语密度（每千字） | {s.get('cliche_per_1000', 0)} |",
        f"| 第一人称「我」密度（每千字） | {s.get('first_person_per_1000', 0)} |",
        "",
        "## 二、阶段趋势（按章节等分成段，发现前后漂移）",
        "",
        "| 阶段 | 章节范围 | 章均字数 | 句长均值 | 短句占比 | 对白占比 | 套路/千字 | 情绪标签/千字 | 第一人称/千字 |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for seg in bm["segments"]:
        lines.append(
            f"| {seg['label']} | {seg['start_chapter']}–{seg['end_chapter']} | {seg['chars_mean']} | {seg['sentence_len_mean']} | "
            f"{_pct(seg['short_sentence_ratio'])} | {_pct(seg['dialogue_ratio'])} | {seg['cliche_per_1000']} | "
            f"{seg['emotion_label_per_1000']} | {seg['first_person_per_1000']} |"
        )
    lines += ["", "## 三、异常章节（优先深拆候选）", ""]
    for group in bm["outliers"]:
        lines.append(f"### {group['label']}")
        lines.append("")
        lines.append("| 章节 | 标题 | 数值 |")
        lines.append("|---|---|---:|")
        for c in group["chapters"]:
            lines.append(f"| 第{c['chapter_no']}章 | {c['title'].replace('|', '/')} | {c['value_text']} |")
        lines.append("")
    lines += [
        "## 四、下一步：分层抽样深拆",
        "",
        "```powershell",
        '$S = "<skill_dir>\\scripts"',
        'python -X utf8 "$S\\deep_dive.py" prepare "<对标文件或目录>" --book-map "<book-map.json>" --out "<deep-dive目录>" --count 40',
        'python -X utf8 "$S\\deep_dive.py" themes "<对标文件或目录>" --out "<deep-dive目录>" --per-theme 6',
        "# 读 inputs/ 后把每章深拆卡写入 cards/第NNNN章.json，再聚合：",
        'python -X utf8 "$S\\deep_dive.py" aggregate "<deep-dive目录>" --strict',
        "```",
        "",
        "## 五、怎么读这份报告",
        "",
        "- 先看阶段趋势，再看异常章节；不要用全书均值掩盖前后变化。",
        "- 套路/情绪标签/第一人称密度只是线索：原作本来直白、题材需要第一人称时不要机械判坏。",
        "- 异常章节有两种价值：写得好/写得差；都要进抽样深拆，人工判断是“风格选择”还是“失误”。",
        "- 章号：`seq_no` 是文件顺序号；`chapter_no` 优先取标题里的阿拉伯数字/中文数字章号，冲突/无章号时退回 `seq_no` 并顺延保证唯一（看 `chapter_no_source`）。源文件跳章号时两者会不同。",
        "- 本测绘不判断作者现实生平；只能分析文本里的隐含作者。",
        "",
    ]
    return "\n".join(lines)


def render_html(bm: Dict[str, Any]) -> str:
    data = {
        "label": bm.get("label", ""),
        "generated_at": bm["generated_at"],
        "summary": bm["summary"],
        "segments": bm["segments"],
        "outliers": bm["outliers"],
        "chapters": [
            {k: c.get(k) for k in ("chapter_no", "title", "chars", "sentence_len_mean", "dialogue_ratio", "short_sentence_ratio", "cliche_per_1000", "emotion_label_per_1000", "first_person_per_1000", "ending_type", "opening_type")}
            for c in bm["chapters"]
        ],
    }
    data_json = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    s = bm["summary"]
    cards = [
        ("📚", "章节数", str(s.get("chapters", 0))),
        ("✍️", "有效字数", f"{s.get('chars', 0):,}"),
        ("📏", "句长均值", f"{s.get('sentence_len_mean', 0)} 字"),
        ("💬", "对白占比", _pct(float(s.get("dialogue_ratio", 0)))),
        ("🎭", "情绪标签/千字", str(s.get("emotion_label_per_1000", 0))),
        ("🧩", "套路短语/千字", str(s.get("cliche_per_1000", 0))),
        ("👁️", "第一人称/千字", str(s.get("first_person_per_1000", 0))),
    ]
    cards_html = "".join(
        f'<div class="card"><div class="ic">{ic}</div><div class="lbl">{html.escape(lbl)}</div><div class="val">{html.escape(val)}</div></div>'
        for ic, lbl, val in cards
    )
    outlier_html = []
    for i, g in enumerate(bm["outliers"]):
        rows = "".join(
            f'<tr><td>第{c["chapter_no"]}章</td><td>{html.escape(c["title"].replace("|", "/"))}</td><td class="num">{html.escape(c["value_text"])}</td></tr>'
            for c in g["chapters"]
        )
        outlier_html.append(
            f'<div class="panel out-group" data-g="{i}"><h3>{html.escape(g["label"])}</h3>'
            f'<table><thead><tr><th>章节</th><th>标题</th><th>数值</th></tr></thead><tbody>{rows}</tbody></table></div>'
        )
    seg_rows = "".join(
        f'<tr><td>{html.escape(seg["label"])}</td><td>{seg["chars_mean"]}</td><td>{seg["sentence_len_mean"]}</td>'
        f'<td>{_pct(seg["short_sentence_ratio"])}</td><td>{_pct(seg["dialogue_ratio"])}</td>'
        f'<td>{seg["cliche_per_1000"]}</td><td>{seg["emotion_label_per_1000"]}</td><td>{seg["first_person_per_1000"]}</td></tr>'
        for seg in bm["segments"]
    )
    tpl = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>全书测绘报告 · __TITLE__</title>
<style>
:root{--bg:#0c1020;--panel:#161b31;--panel2:#1d2440;--ink:#eef1ff;--muted:#98a2c6;--line:rgba(255,255,255,.08);--accent:#7c8cff;--accent2:#42d6c3;--warn:#ffb347;--bad:#ff647c;}
*{box-sizing:border-box}body{margin:0;font-family:system-ui,"Microsoft YaHei",sans-serif;color:var(--ink);background:radial-gradient(900px 500px at 8% -10%,#2a2458,transparent),radial-gradient(700px 400px at 100% 0,#123b46,transparent),var(--bg);padding:26px;}
.wrap{max-width:1240px;margin:0 auto}h1{margin:0 0 6px;font-size:28px;letter-spacing:.5px}.sub{color:var(--muted);font-size:13px;word-break:break-all}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin:20px 0}
.card{background:linear-gradient(160deg,var(--panel2),var(--panel));border:1px solid var(--line);border-radius:16px;padding:14px 16px;box-shadow:0 10px 30px rgba(0,0,0,.18)}
.card .ic{font-size:20px}.card .lbl{color:var(--muted);font-size:12px;margin:4px 0 6px}.card .val{font-size:21px;font-weight:750;letter-spacing:.3px}
.panel{background:linear-gradient(160deg,var(--panel2),var(--panel));border:1px solid var(--line);border-radius:18px;padding:16px;box-shadow:0 12px 34px rgba(0,0,0,.16);margin-bottom:16px}
h2{font-size:17px;margin:0 0 12px;display:flex;align-items:center;gap:8px}h3{font-size:14px;margin:0 0 10px;color:#cfd6ff}
.tabs{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:10px}.tab{background:#232a48;color:#dbe1ff;border:1px solid var(--line);border-radius:999px;padding:7px 13px;cursor:pointer;font-size:13px;transition:.15s}
.tab:hover{transform:translateY(-1px);border-color:#5866c9}.tab.active{background:linear-gradient(135deg,#5866e8,#7c55e0);border-color:transparent;box-shadow:0 6px 18px rgba(94,98,255,.3)}
.chart-wrap{position:relative;height:320px;background:#101528;border-radius:12px;border:1px solid var(--line);overflow:hidden}
canvas{width:100%;height:100%;display:block}.tip{position:absolute;pointer-events:none;background:#0b0f1f;border:1px solid #3a4470;border-radius:10px;padding:8px 10px;font-size:12px;line-height:1.5;display:none;white-space:nowrap;box-shadow:0 8px 22px rgba(0,0,0,.4)}
table{width:100%;border-collapse:collapse;font-size:13px}th,td{text-align:left;padding:9px 8px;border-bottom:1px solid var(--line);vertical-align:top}th{color:var(--muted);font-weight:550;font-size:12px}td.num{text-align:right;font-variant-numeric:tabular-nums}
.two{display:grid;grid-template-columns:1.4fr 1fr;gap:16px}@media(max-width:900px){.two{grid-template-columns:1fr}body{padding:16px}}
.out-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:12px}.out-group{background:#12182d;border-radius:14px;padding:12px;border:1px solid var(--line)}
.muted{color:var(--muted);font-size:12px;line-height:1.7}.pill{display:inline-block;padding:3px 9px;border-radius:999px;background:#222b4c;color:#bdc8ff;font-size:12px;margin:2px 4px 2px 0}
.foot{color:var(--muted);font-size:12px;margin-top:18px;line-height:1.7}
</style>
</head>
<body><div class="wrap">
<header>
<h1>📖 全书测绘报告 · __TITLE__</h1>
<div class="sub">__SUB__</div>
</header>
<div class="grid">__CARDS__</div>
<div class="panel">
<h2>📈 全书趋势 <span class="muted" style="font-weight:400">切换指标，鼠标移到折线上看单章数值</span></h2>
<div class="tabs" id="metricTabs">
<button class="tab active" data-m="chars">章字数</button>
<button class="tab" data-m="sentence_len_mean">句长均值</button>
<button class="tab" data-m="dialogue_ratio">对白占比</button>
<button class="tab" data-m="short_sentence_ratio">短句占比</button>
<button class="tab" data-m="cliche_per_1000">套路/千字</button>
<button class="tab" data-m="emotion_label_per_1000">情绪标签/千字</button>
<button class="tab" data-m="first_person_per_1000">第一人称/千字</button>
</div>
<div class="chart-wrap"><canvas id="chart"></canvas><div class="tip" id="tip"></div></div>
</div>
<div class="two">
<div class="panel"><h2>🧭 阶段趋势</h2><div style="overflow:auto"><table>
<thead><tr><th>阶段</th><th>章均字数</th><th>句长</th><th>短句</th><th>对白</th><th>套路</th><th>情绪</th><th>第一人称</th></tr></thead>
<tbody>__SEG_ROWS__</tbody></table></div>
<div class="muted" style="margin-top:8px">按章节顺序等分为 5 段；用来发现前后漂移，不是结论。</div></div>
<div class="panel"><h2>🔎 怎么用</h2>
<div class="muted">1. 先看趋势：句长、对白、套路、第一人称是否在某一阶段明显变化。<br>
2. 再看异常：最长/最短/对白最高/套路最高等章节，进入分层抽样深拆。<br>
3. 运行 <span class="pill">deep_dive.py prepare</span> 生成抽样计划与章节输入。<br>
4. 运行 <span class="pill">deep_dive.py themes</span> 做全书专题取证。<br>
5. 本报告只做统计，不判断作者现实生平；只分析文本里的隐含作者。</div>
</div>
</div>
<div class="panel"><h2>⚡ 异常章节</h2><div class="out-grid">__OUTLIER_HTML__</div></div>
<div class="foot">novel-style-forge · book_scan v1 · 生成时间 __GEN__ · 数据在 book-map.json / chapter-metrics.csv</div>
</div>
<script>
const DATA = __DATA__;
const fmt = {chars:v=>Math.round(v)+'字', sentence_len_mean:v=>Number(v).toFixed(1)+'字', dialogue_ratio:v=>(v*100).toFixed(1)+'%', short_sentence_ratio:v=>(v*100).toFixed(1)+'%', cliche_per_1000:v=>Number(v).toFixed(2)+'/千字', emotion_label_per_1000:v=>Number(v).toFixed(2)+'/千字', first_person_per_1000:v=>Number(v).toFixed(2)+'/千字'};
let metric='chars'; let pts=[]; let hoverIdx=-1;
const canvas=document.getElementById('chart'), tip=document.getElementById('tip');
function draw(){
  const wrap=canvas.parentElement, dpr=window.devicePixelRatio||1;
  const W=wrap.clientWidth, H=wrap.clientHeight;
  canvas.width=W*dpr; canvas.height=H*dpr;
  const ctx=canvas.getContext('2d'); ctx.setTransform(dpr,0,0,dpr,0,0);
  ctx.clearRect(0,0,W,H);
  const pad={l:56,r:18,t:18,b:34};
  const data=DATA.chapters.map(c=>Number(c[metric]||0));
  const max=Math.max(...data,0.0001), min=Math.min(...data,0);
  const range=(max-min)||1; const yMax=max+range*0.08, yMin=Math.max(0,min-range*0.08);
  const x=i=>pad.l+(W-pad.l-pad.r)*(data.length<=1?0.5:i/(data.length-1));
  const y=v=>pad.t+(H-pad.t-pad.b)*(1-(v-yMin)/((yMax-yMin)||1));
  ctx.strokeStyle='rgba(150,165,220,.18)'; ctx.lineWidth=1; ctx.font='11px system-ui'; ctx.fillStyle='#8e9ac0';
  for(let g=0;g<=4;g++){const yy=pad.t+(H-pad.t-pad.b)*g/4; ctx.beginPath();ctx.moveTo(pad.l,yy);ctx.lineTo(W-pad.r,yy);ctx.stroke(); const val=yMax-(yMax-yMin)*g/4; ctx.fillText(fmt[metric](val),8,yy+4);}
  const step=Math.max(1,Math.ceil(data.length/8));
  for(let i=0;i<data.length;i+=step){ctx.fillText('第'+DATA.chapters[i].chapter_no+'章',x(i)-14,H-12);}
  // area + line
  const grad=ctx.createLinearGradient(0,pad.t,0,H-pad.b); grad.addColorStop(0,'rgba(124,140,255,.35)'); grad.addColorStop(1,'rgba(124,140,255,0)');
  ctx.beginPath(); data.forEach((v,i)=>{const xx=x(i), yy=y(v); i?ctx.lineTo(xx,yy):ctx.moveTo(xx,yy);});
  ctx.strokeStyle='#8fa0ff'; ctx.lineWidth=2; ctx.lineJoin='round'; ctx.lineCap='round'; ctx.stroke();
  ctx.lineTo(x(data.length-1),H-pad.b); ctx.lineTo(x(0),H-pad.b); ctx.closePath(); ctx.fillStyle=grad; ctx.fill();
  // points sparse + hover
  pts=data.map((v,i)=>({x:x(i),y:y(v),v,i}));
  if(hoverIdx>=0 && pts[hoverIdx]){const p=pts[hoverIdx]; ctx.strokeStyle='rgba(255,255,255,.25)';ctx.beginPath();ctx.moveTo(p.x,pad.t);ctx.lineTo(p.x,H-pad.b);ctx.stroke();ctx.beginPath();ctx.arc(p.x,p.y,5,0,Math.PI*2);ctx.fillStyle='#42d6c3';ctx.fill();ctx.strokeStyle='#fff';ctx.lineWidth=2;ctx.stroke();}
  canvas.onmousemove=e=>{const rect=canvas.getBoundingClientRect(); const mx=e.clientX-rect.left; let idx=-1,best=1e9; pts.forEach((p,i)=>{const d=Math.abs(p.x-mx); if(d<best){best=d;idx=i;}}); if(best<30){hoverIdx=idx; const c=DATA.chapters[idx]; tip.style.display='block'; tip.style.left=Math.min(W-220,Math.max(8,pts[idx].x+12))+'px'; tip.style.top=Math.max(8,pts[idx].y-58)+'px'; tip.innerHTML='<b>第'+c.chapter_no+'章 · '+c.title+'</b><br>'+fmt[metric](pts[idx].v); draw();} else if(tip.style.display!=='none'){tip.style.display='none'; hoverIdx=-1; if(hoverIdx<0) draw();}};
  canvas.onmouseleave=()=>{tip.style.display='none'; hoverIdx=-1; draw();};
}
document.querySelectorAll('#metricTabs .tab').forEach(b=>b.onclick=()=>{document.querySelectorAll('#metricTabs .tab').forEach(x=>x.classList.remove('active')); b.classList.add('active'); metric=b.dataset.m; hoverIdx=-1; tip.style.display='none'; draw();});
window.addEventListener('resize',draw); draw();
</script>
</body></html>"""
    out = (tpl
           .replace("__TITLE__", html.escape(bm.get("label", "全书测绘")))
           .replace("__SUB__", html.escape(f"生成时间 {bm['generated_at']} · 来源 {len(bm['source']['files'])} 个文件 · 章节 {s.get('chapters', 0)} · 有效字数 {s.get('chars', 0):,}"))
           .replace("__CARDS__", cards_html)
           .replace("__SEG_ROWS__", seg_rows)
           .replace("__OUTLIER_HTML__", "".join(outlier_html))
           .replace("__GEN__", html.escape(bm["generated_at"]))
           .replace("__DATA__", data_json))
    return out


def cmd_scan(args: argparse.Namespace) -> int:
    inputs = [args.source]
    files = collect_files(inputs)
    project = Path(args.project).expanduser().resolve() if args.project else None
    role_aliases = load_role_aliases(project)
    lex = sf.load_lexicons()
    _files, chapters = load_book(inputs)
    safe_console(f"[INFO] 识别 {len(chapters)} 章，来自 {len(files)} 个文件；开始逐章测绘…")
    rows: List[Dict[str, Any]] = []
    for ch in chapters:
        rows.append(scan_chapter(ch, lex, role_aliases))
    bm = build_book_map(files, rows, args.label or Path(files[0]).stem, args.segments)
    out_dir = Path(args.out).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "book-map.json").write_text(json.dumps(bm, ensure_ascii=False, indent=2), encoding="utf-8")
    write_csv(out_dir / "chapter-metrics.csv", rows)
    (out_dir / "book-map.md").write_text(render_md(bm), encoding="utf-8")
    (out_dir / "book-map.html").write_text(render_html(bm), encoding="utf-8")
    s = bm["summary"]
    safe_console(f"[OK] 全书测绘完成：{out_dir}")
    safe_console(f"章节 {s['chapters']} | 有效字 {s['chars']} | 句长均值 {s['sentence_len_mean']} | 对白 {_pct(s['dialogue_ratio'])} | 情绪标签 {s['emotion_label_per_1000']}/千字 | 套路 {s['cliche_per_1000']}/千字")
    safe_console(f"输出: book-map.json / chapter-metrics.csv / book-map.md / book-map.html")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="book_scan", description="全书轻量测绘（L0）：逐章统计、阶段趋势、异常章节、交互看板")
    sub = p.add_subparsers(dest="command", required=True)
    ps = sub.add_parser("scan", help="扫描整本/多本对标作品")
    ps.add_argument("source", help="对标文件或目录")
    ps.add_argument("--out", required=True, help="输出目录")
    ps.add_argument("--project", default="", help="小说项目目录（读取 roles/roles.json 统计角色出场）")
    ps.add_argument("--label", default="", help="报告标题/作品名")
    ps.add_argument("--segments", type=int, default=5, help="阶段分段数（默认 5）")
    ps.set_defaults(func=cmd_scan)
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except FileNotFoundError as e:
        safe_console(f"错误：{e}")
        return 1
    except Exception as e:  # noqa: BLE001
        safe_console(f"错误：{type(e).__name__}: {e}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())