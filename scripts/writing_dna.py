#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
writing_dna.py — 多文档写作 DNA 蒸馏（零依赖，标准库）

把一本/多篇对标文本抽样后，生成：
  - style/style-profile.json      表层统计基线（供 gate_audit 漂移对比）
  - style/style-auto-analysis.md  原有拆文报告
  - style/writing-dna.auto.md     写作 DNA 自动草稿（含题材画像、候选片段、人工填写清单）

注意：脚本只做统计与候选提取，不能替作者判断“作者怎么看人/怎么取舍”。
人工确认后的内容写进 writing-dna.md / perspective-dna.md 等文件。
"""
from __future__ import annotations

import argparse
import bisect
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import style_forge as sf
import text_structure as ts

SKILL_ROOT = Path(__file__).resolve().parent.parent
GENRE_PATH = SKILL_ROOT / "assets" / "genre-profiles.json"
TEMPLATE_STYLE_DIR = SKILL_ROOT / "assets" / "project-template" / "style"
DNA_FILES = [
    "writing-dna.md",
    "language-dna.md",
    "structure-dna.md",
    "perspective-dna.md",
    "visual-dna.md",
]

COLORS = ["红", "橙", "黄", "绿", "青", "蓝", "紫", "黑", "白", "灰", "金", "银", "褐", "暗红", "苍白"]
WEATHER = ["雨", "雪", "风", "雾", "雷", "霜", "阳光", "月光", "阴天", "闷热", "潮气", "尘土"]
SOUNDS = ["脚步", "敲门", "锅", "碗", "水声", "风声", "雨声", "虫鸣", "鸟叫", "机器", "铃", "喘息", "笑", "哭", "喊"]
BODY = ["手", "手指", "指尖", "肩", "背", "腰", "腿", "脚", "眼", "眼睛", "脸", "嘴角", "喉咙", "胸口", "额头", "太阳穴"]
OBJECTS = ["门", "窗", "桌", "椅", "床", "灯", "火", "灶", "锅", "碗", "杯", "烟", "酒", "伞", "衣", "鞋", "信", "纸", "笔", "刀", "钥匙", "手机", "钱", "药", "绳", "锁"]

ACTION_CHARS = "走坐站抬低转伸握推拉开关拿放丢捡看听闻说问答笑哭喊叫跑跳打踢砸摔写画洗晾收叠穿脱"
SENSORY_CHARS = "冷热湿干疼痛痒香臭腥甜苦酸辣亮暗响静硬软粗滑"


def f(x: Any, default: float = 0.0) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


def load_sources(inputs: Sequence[str]) -> Tuple[List[Path], List[str]]:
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
    files = sorted(set(f.resolve() for f in files))
    texts = [sf.read_text(path) for path in files]
    return files, texts


def sample_text(text: str, max_chars: int = 120000, segments: int = 16) -> Tuple[str, Dict[str, Any]]:
    """从长文本中等距抽取若干段，避免整本 200 万字进入统计。"""
    paragraphs = sf.split_paragraphs(text)
    total_chars = sum(len(p) for p in paragraphs)
    if total_chars <= max_chars:
        return "\n\n".join(paragraphs), {
            "sampled": False,
            "original_chars": total_chars,
            "sampled_chars": total_chars,
            "segments": 1,
        }
    budget_per = max(2000, max_chars // max(1, segments))
    # 用累计字符位置定位等距段落
    cum: List[int] = []
    running = 0
    for p in paragraphs:
        running += len(p)
        cum.append(running)
    chosen: List[int] = []
    for i in range(segments):
        target = total_chars * (i + 0.5) / segments
        idx = bisect.bisect_left(cum, target)
        idx = min(idx, len(paragraphs) - 1)
        used = 0
        while idx < len(paragraphs) and used < budget_per:
            if idx not in chosen:
                chosen.append(idx)
            used += len(paragraphs[idx])
            idx += 1
    chosen = sorted(set(chosen))
    text_out = "\n\n".join(paragraphs[i] for i in chosen)
    if len(text_out) > max_chars * 1.3:
        text_out = text_out[: int(max_chars * 1.3)]
    return text_out, {
        "sampled": True,
        "original_chars": total_chars,
        "sampled_chars": len(re.sub(r"\s+", "", text_out)),
        "segments": segments,
        "selected_paragraphs": len(chosen),
    }


def split_chapters(text: str) -> List[Dict[str, Any]]:
    """统一章节解析：自动识别第X章/回/节/卷/篇（中文或阿拉伯数字）与 Chapter N。"""
    return ts.split_chapters(text)


def load_genres() -> List[Dict[str, Any]]:
    if not GENRE_PATH.exists():
        return []
    data = sf.load_json(GENRE_PATH)
    return data.get("genres", []) if isinstance(data, dict) else []


def match_genre(genre_text: str, genres: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if not genre_text:
        return []
    tokens = [t.strip() for t in re.split(r"[,，/、\s]+", genre_text) if t.strip()]
    matched: List[Dict[str, Any]] = []
    for g in genres:
        hay = [g.get("name", "")] + list(g.get("aliases", []))
        if any(any(tok in h or h in tok for h in hay if h) for tok in tokens):
            matched.append(g)
    return matched


def density(text: str, words: Sequence[str]) -> List[Tuple[str, int, float]]:
    chars = max(1, sf.count_chars(text))
    out: List[Tuple[str, int, float]] = []
    for w in words:
        c = text.count(w)
        if c:
            out.append((w, c, round(c * 1000.0 / chars, 2)))
    out.sort(key=lambda x: (-x[1], x[0]))
    return out


def chapter_observations(chapters: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not chapters:
        return {"chapter_count": 0}
    lengths = [sf.count_chars(c["text"]) for c in chapters]
    firsts: List[str] = []
    lasts: List[str] = []
    for c in chapters[:12]:
        ps = sf.split_paragraphs(c["text"])
        if ps:
            firsts.append(ps[0][:120])
        if ps:
            lasts.append(ps[-1][:160])
    endings = Counter()
    for s in lasts:
        tail = s.rstrip()[-1:] if s.rstrip() else ""
        if tail in ("？", "?"):
            endings["question"] += 1
        elif tail in ("…",):
            endings["ellipsis"] += 1
        elif tail in ("！", "!"):
            endings["exclamation"] += 1
        elif tail in ("。",):
            endings["period_done"] += 1
        else:
            endings["other"] += 1
    return {
        "chapter_count": len(chapters),
        "avg_chapter_chars": round(sum(lengths) / len(lengths), 1),
        "min_chapter_chars": min(lengths),
        "max_chapter_chars": max(lengths),
        "first_paragraphs_sample": firsts[:5],
        "last_paragraphs_sample": lasts[:5],
        "ending_tendency": dict(endings),
    }


def excerpt_score(para: str, lex: Dict[str, Any]) -> float:
    n = sf.count_chars(para)
    if n < 70 or n > 420:
        return -1.0
    score = 0.0
    # 对话、动作、感官细节加分；AI 套路词扣分
    quote_count = len(sf.extract_dialogues(para))
    score += min(3, quote_count) * 1.2
    action = sum(1 for ch in para if ch in ACTION_CHARS)
    sensory = sum(1 for ch in para if ch in SENSORY_CHARS)
    score += min(6, action / max(8, n) * 60)
    score += min(3, sensory / max(8, n) * 50)
    if 90 <= n <= 260:
        score += 1.5
    cliche = sf.scan_cliches(para, lex)
    score -= cliche["total"] * 0.9
    return round(score, 2)


def pick_excerpts(sampled_text: str, lex: Dict[str, Any], limit: int = 8) -> List[Dict[str, Any]]:
    paras = sf.split_paragraphs(sampled_text)
    scored = [(excerpt_score(p, lex), i, p) for i, p in enumerate(paras)]
    scored = [x for x in scored if x[0] > 0]
    scored.sort(key=lambda x: -x[0])
    picked: List[Tuple[int, str, float]] = []
    used_idx: List[int] = []
    # 尽量分散：每选一条，跳过与已选位置太近的
    for score, idx, para in scored:
        if len(picked) >= limit:
            break
        if any(abs(idx - u) < max(3, len(paras) // 30) for u in used_idx):
            continue
        picked.append((idx, para, score))
        used_idx.append(idx)
    picked.sort(key=lambda x: x[0])
    out: List[Dict[str, Any]] = []
    for idx, para, score in picked:
        out.append({"paragraph_index": idx, "score": score, "chars": sf.count_chars(para), "text": para})
    return out


def heuristic_observations(m: Dict[str, Any]) -> List[str]:
    notes: List[str] = []
    mean = f(m.get("sentence_len_mean"))
    cv = f(m.get("sentence_len_cv"))
    short = f(m.get("short_sentence_ratio"))
    dlg = f(m.get("dialogue_ratio"))
    para = f(m.get("paragraph_len_mean"))
    emo = f(m.get("emotion_label_per_1000"))
    sim = f(m.get("simile_per_1000"))
    adv = f(m.get("ai_adverb_per_1000"))
    if cv < 0.18:
        notes.append("句长分布偏均匀（CV<0.18）：原作节奏较整齐，但仿写时注意别被带成机械等长句。")
    elif cv > 0.55:
        notes.append("句长波动大（CV>0.55）：长短句交错明显，仿写时保留这种呼吸感。")
    if mean <= 14:
        notes.append("句长均值偏短：利落、口语、压迫感强；注意不要写成电报体。")
    elif mean >= 24:
        notes.append("句长均值偏长：铺陈、氛围、心理描写空间大；注意别堆修饰。")
    if short >= 0.45:
        notes.append("短句占比高：停顿和顿挫是重要节奏，不要为了“顺”把短句合并。")
    if dlg >= 0.35:
        notes.append("对白占比高：故事可能主要靠对话推进，注意角色声线区分。")
    elif dlg <= 0.08:
        notes.append("对白占比低：叙述/动作/心理为主，不要把仿写写成话痨。")
    if para >= 140:
        notes.append("段落偏长：原作允许大段叙述；若平台偏短段，需人工决定是否调整。")
    if emo >= 2.5:
        notes.append("情绪标签密度偏高：原作可能偏直白；先人工确认是否保留，不要机械删光。")
    elif emo <= 0.3:
        notes.append("情绪标签密度低：原作偏克制、靠动作和留白，仿写时要守住。")
    if sim >= 4:
        notes.append("比喻引导词密度高：原作爱用明喻；仿写时控制公共比喻，保留独创意象。")
    if adv >= 10:
        notes.append("AI 高频副词密度偏高（缓缓/微微/淡淡/似乎等）：需人工看是作者习惯还是文本本身偏模板。")
    return notes


def render_dna_auto_md(
    profile: Dict[str, Any],
    files: List[Path],
    sampling: Dict[str, Any],
    chapters: List[Dict[str, Any]],
    chapter_obs: Dict[str, Any],
    matched_genres: List[Dict[str, Any]],
    excerpts: List[Dict[str, Any]],
    notes: List[str],
) -> str:
    m = profile["metrics"]
    lines: List[str] = [
        "# 写作 DNA · 自动蒸馏报告（草稿）",
        "",
        "> 这份报告只提供**可量化事实与候选片段**，不能替作者判断底色、取舍和留白。",
        "> 请人工把确认后的内容写进 `writing-dna.md`、`perspective-dna.md`、`language-dna.md`、`structure-dna.md`、`visual-dna.md`。",
        "",
        f"- 生成时间：{profile.get('generated_at', '')}",
        f"- 来源文件：{len(files)} 个",
        f"- 原始字数（去空白）：{sampling.get('original_chars', 0)}",
        f"- 实际统计字数：{sampling.get('sampled_chars', 0)}（抽样={sampling.get('sampled', False)}）",
        f"- 章节数（按“第X章/回/节”识别）：{chapter_obs.get('chapter_count', 0)}",
        "",
        "## 一、表层节奏指标",
        "",
        "| 指标 | 数值 | 人工判读 |",
        "|---|---:|---|",
        f"| 句长均值 | {m['sentence_len_mean']} 字 | 短/中/长 |",
        f"| 句长中位数 | {m['sentence_len_median']} 字 |  |",
        f"| 句长变异系数 CV | {m['sentence_len_cv']} | 越高越忽长忽短 |",
        f"| 短句占比（≤10字） | {sf.pct(m['short_sentence_ratio'])} |  |",
        f"| 长句占比（≥30字） | {sf.pct(m['long_sentence_ratio'])} |  |",
        f"| 段落长度均值 | {m['paragraph_len_mean']} 字 |  |",
        f"| 对白占比 | {sf.pct(m['dialogue_ratio'])} |  |",
        f"| 省略号密度 | {m['ellipsis_density']}/千字 |  |",
        f"| 问号密度 | {m['question_density']}/千字 |  |",
        f"| 感叹号密度 | {m['exclamation_density']}/千字 |  |",
        f"| 每句逗号数 | {m['comma_per_sentence']} |  |",
        f"| 比喻引导词密度 | {m['simile_per_1000']}/千字 |  |",
        f"| AI 高频副词密度 | {m['ai_adverb_per_1000']}/千字 |  |",
        f"| 情绪标签化密度 | {m['emotion_label_per_1000']}/千字 |  |",
        "",
    ]
    if notes:
        lines.append("### 机器提示（需人工确认，不是结论）")
        lines.append("")
        for n in notes:
            lines.append(f"- {n}")
        lines.append("")

    lines.extend(["## 二、题材画像匹配", ""])
    if matched_genres:
        lines.append("| 命中画像 | 节奏起手式 | 章末 | 去 AI 味重点 |")
        lines.append("|---|---|---|---|")
        for g in matched_genres[:4]:
            lines.append(
                f"| {g.get('name')} | {g.get('pace')} | {g.get('chapter_end')} | {'、'.join(g.get('deai_focus', []))} |"
            )
        lines.append("")
        lines.append("> 画像只是起手式；若与对标文本冲突，以对标文本和人工底色为准。")
    else:
        lines.append("未匹配到预置题材画像（`project.genre` 为空或不在 12 套内）；请人工从 `references/07-genre-profiles.md` 选择或自定义。")
    lines.append("")

    lines.extend(["## 三、章节结构观察", ""])
    if chapter_obs.get("chapter_count"):
        lines.extend([
            f"- 识别章节数：{chapter_obs['chapter_count']}",
            f"- 平均章长：{chapter_obs['avg_chapter_chars']} 字（最短 {chapter_obs['min_chapter_chars']} / 最长 {chapter_obs['max_chapter_chars']}）",
            f"- 章末标点倾向：{json.dumps(chapter_obs.get('ending_tendency', {}), ensure_ascii=False)}",
            "",
            "**开头段候选（只用于观察开篇方式，不要照抄）：**",
        ])
        for s in chapter_obs.get("first_paragraphs_sample", [])[:3]:
            lines.append(f"- …{s}…")
        lines.append("")
        lines.append("**结尾段候选（观察章末停在哪里）：**")
        for s in chapter_obs.get("last_paragraphs_sample", [])[:3]:
            lines.append(f"- …{s}…")
    else:
        lines.append("未识别到“第X章/回/节”标题；请人工判断开篇、场景单位、章末习惯。")
    lines.append("")

    lines.extend([
        "## 四、视觉/感官词频（参考）",
        "",
        "| 类别 | 高频词（次数/千字） |",
        "|---|---|",
    ])
    sampled_text_placeholder = profile.get("_sampled_text", "")
    for label, words in (("色彩", COLORS), ("天气", WEATHER), ("声音", SOUNDS), ("身体", BODY), ("物件", OBJECTS)):
        vals = density(sampled_text_placeholder, words)[:8] if sampled_text_placeholder else []
        lines.append(f"| {label} | {'、'.join(f'{w}×{c}({d})' for w, c, d in vals) or '—'} |")
    lines.append("")

    lines.extend(["## 五、候选原文片段（供人工筛选正向样本）", ""])
    if excerpts:
        lines.append("> 这些片段只用于观察语气、节奏和潜台词方向；仿写时**不得复用原句**。")
        lines.append("")
        for i, ex in enumerate(excerpts, 1):
            lines.append(f"### 候选 {i}（{ex['chars']} 字，评分 {ex['score']}）")
            lines.append("")
            lines.append(f"> {ex['text']}")
            lines.append("")
            lines.append("- 可学习点（人工填）：")
            lines.append("- 绝不能照搬的独特表达（人工填）：")
            lines.append("")
    else:
        lines.append("未筛出合适片段；请人工从原文选 2–4 段（每段 200–600 字）。")
        lines.append("")

    lines.extend([
        "## 六、必须人工完成的判断（自动报告到此为止）",
        "",
        "1. 打开 `perspective-dna.md`：作者对苦难/善意/背叛/遗憾的态度，角色最痛时怎么写，哪些情绪永远不说破，关键时刻怎么取舍，绝不会写什么。",
        "2. 打开 `writing-dna.md`：写一句话定位、优先级裁决、项目级红线、写前 30 秒校准卡。",
        "3. 打开 `language-dna.md`：把上表数字翻译成句式/用词/标点规则。",
        "4. 打开 `structure-dna.md`：写开篇、场景单位、章节结构、章末习惯。",
        "5. 打开 `visual-dna.md`：写色彩、光线、物件、身体动作、镜头感。",
        "6. 打开 `samples-positive.md` / `samples-negative.md`：放 2–4 段正向样本和 3–4 条反例。",
        "",
        "> 自动统计只是体温计。作者底色、留白分寸、私人经验锚点，只能由人确认。",
        "",
    ])
    return "\n".join(lines)


def ensure_dna_files(project_dir: Path) -> List[str]:
    created: List[str] = []
    style_dir = project_dir / "style"
    style_dir.mkdir(parents=True, exist_ok=True)
    for name in DNA_FILES:
        dst = style_dir / name
        src = TEMPLATE_STYLE_DIR / name
        if not dst.exists() and src.exists():
            dst.write_text(sf.read_text(src), encoding="utf-8")
            created.append(name)
    return created


def cmd_distill(args: argparse.Namespace) -> int:
    files, texts = load_sources(args.sources)
    full_text = "\n\n".join(texts)
    sampled_text, sampling = sample_text(full_text, max_chars=max(20000, args.max_chars))
    lex = sf.load_lexicons()
    metrics = sf.compute_metrics(sampled_text, lex)

    # 额外视觉词频（临时塞进 profile 供报告使用，不写入最终 JSON）
    profile_for_report: Dict[str, Any] = {"_sampled_text": sampled_text}

    sha = sf.hashlib.sha256(full_text.encode("utf-8")).hexdigest()
    profile: Dict[str, Any] = {
        "schema_version": "1.1",
        "generated_at": sf.now_bj(),
        "label": args.label or (" + ".join(p.stem for p in files[:3]) + (" 等" if len(files) > 3 else "")),
        "source": {
            "files": [str(p) for p in files],
            "sha256": sha,
            "chars": sf.count_chars(full_text),
            "sampling": sampling,
        },
        "metrics": metrics,
        "notes": [
            "启发式表层指纹；不能替代人工拆解作者底色。",
            "情绪标签化密度为粗略估算，需结合上下文复核。",
        ],
    }
    profile_for_report.update(profile)

    chapters = split_chapters(full_text)
    chapter_obs = chapter_observations(chapters)
    genres = load_genres()
    project_genre = ""
    project_dir: Optional[Path] = None
    if args.project:
        project_dir = Path(args.project).expanduser().resolve()
        pj_path = project_dir / "project.json"
        if pj_path.exists():
            pj = sf.load_json(pj_path)
            project_genre = pj.get("genre", "") or ""
        else:
            return _error(f"找不到 project.json: {pj_path}（请先运行 init）")
        created = ensure_dna_files(project_dir)
    else:
        if not args.out:
            return _error("未指定 --project 时必须提供 --out <输出目录>")
        project_dir = Path(args.out).expanduser().resolve()
        project_dir.mkdir(parents=True, exist_ok=True)
        created = ensure_dna_files(project_dir)

    matched = match_genre(project_genre or profile["label"], genres)
    excerpts = pick_excerpts(sampled_text, lex, limit=max(1, args.excerpts))
    notes = heuristic_observations(metrics)

    auto_md = render_dna_auto_md(
        profile_for_report, files, sampling, chapters, chapter_obs, matched, excerpts, notes
    )

    style_dir = project_dir / "style"
    style_dir.mkdir(parents=True, exist_ok=True)
    out_profile = style_dir / "style-profile.json"
    out_analysis = style_dir / "style-auto-analysis.md"
    out_dna = style_dir / "writing-dna.auto.md"

    sf.write_json(out_profile, profile)
    out_analysis.write_text(sf.render_analysis_md(profile), encoding="utf-8")
    out_dna.write_text(auto_md, encoding="utf-8")

    if args.project:
        pj_path = project_dir / "project.json"
        pj = sf.load_json(pj_path)
        pj.setdefault("style", {})
        pj["style"]["source_sha256"] = sha
        pj["style"]["source_word_count"] = sf.count_chars(full_text)
        pj["style"]["calibrated_at"] = profile["generated_at"]
        pj["style"]["writing_dna_path"] = "style/writing-dna.md"
        pj["style"]["perspective_dna_path"] = "style/perspective-dna.md"
        pj["style"]["language_dna_path"] = "style/language-dna.md"
        pj["style"]["structure_dna_path"] = "style/structure-dna.md"
        pj["style"]["visual_dna_path"] = "style/visual-dna.md"
        pj["style"]["dna_auto_path"] = "style/writing-dna.auto.md"
        sf.write_json(pj_path, pj)

    sf.safe_console(f"[OK] 风格基线: {out_profile}")
    sf.safe_console(f"[OK] 自动拆文: {out_analysis}")
    sf.safe_console(f"[OK] DNA 自动草稿: {out_dna}")
    if created:
        sf.safe_console("已创建 DNA 模板: " + "、".join(created))
    if matched:
        sf.safe_console("题材画像命中: " + "、".join(g["name"] for g in matched[:4]))
    else:
        sf.safe_console("题材画像: 未命中（可在 project.json 的 genre 填具体题材，或手动参考 genre-profiles）")
    sf.safe_console(
        f"摘要: 原始 {sampling['original_chars']} 字 → 统计 {sampling['sampled_chars']} 字 | "
        f"句均 {metrics['sentence_len_mean']} | 对白 {sf.pct(metrics['dialogue_ratio'])} | "
        f"CV {metrics['sentence_len_cv']} | 章节 {chapter_obs.get('chapter_count', 0)}"
    )
    return 0


def _error(msg: str) -> int:
    sf.safe_console("错误：" + msg)
    return 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="writing_dna", description="写作 DNA 蒸馏：多文档抽样、题材画像、候选片段与自动报告")
    sub = p.add_subparsers(dest="command", required=True)
    d = sub.add_parser("distill", help="蒸馏写作 DNA，生成 style-profile 与 writing-dna.auto.md")
    d.add_argument("sources", nargs="+", help="对标文本文件或目录")
    d.add_argument("--project", default="", help="小说项目目录（写入 style/）")
    d.add_argument("--out", default="", help="不绑定项目时的输出目录")
    d.add_argument("--label", default="", help="风格标签")
    d.add_argument("--max-chars", type=int, default=120000, help="最大统计字数（默认 12 万，超出自动抽样）")
    d.add_argument("--excerpts", type=int, default=8, help="候选片段数量")
    d.set_defaults(func=cmd_distill)
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except FileNotFoundError as e:
        return _error(str(e))
    except json.JSONDecodeError as e:
        return _error(f"JSON 解析失败：{e}")
    except Exception as e:  # noqa: BLE001
        return _error(f"{type(e).__name__}: {e}")


if __name__ == "__main__":
    raise SystemExit(main())