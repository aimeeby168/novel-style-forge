#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
originality.py — 仿写原创性检查（字符 n-gram 重合）

做两件事：
  1. 找出仿写稿与对标原文的连续重合片段（默认 8 字 / 12 字两档）
  2. 计算仿写稿被重合片段覆盖的比例，给出低/中/高风险

局限：只能抓“字面重合/近复制”，抓不到改同义词、换语序的洗稿；后者靠人工阅读与
“独特比喻/情节桥段”检查。报告只供复核，不自动改稿。
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple


def norm_map(text: str) -> Tuple[str, List[int]]:
    chars: List[str] = []
    positions: List[int] = []
    for i, ch in enumerate(text):
        if ch.isalnum() or "\u4e00" <= ch <= "\u9fff":
            chars.append(ch.lower())
            positions.append(i)
    return "".join(chars), positions


def read_any(path: Path) -> str:
    data = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "gb18030", "gbk"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def line_of(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def collect_sources(args: argparse.Namespace, project_dir: Optional[Path]) -> List[Path]:
    paths: List[Path] = []
    for raw in args.sources:
        p = Path(raw).expanduser()
        if p.is_dir():
            for ext in ("*.txt", "*.md"):
                paths.extend(sorted(p.rglob(ext)))
        elif p.exists():
            paths.append(p)
        else:
            raise FileNotFoundError(f"找不到对标文件: {p}")
    if not paths and project_dir:
        profile_path = project_dir / "style" / "style-profile.json"
        if profile_path.exists():
            profile = json.loads(profile_path.read_text(encoding="utf-8"))
            for f in profile.get("source", {}).get("files", []) or []:
                p = Path(f)
                if p.exists():
                    paths.append(p)
    if not paths:
        raise FileNotFoundError("没有对标源文件：请传入 sources，或确保项目 style-profile.json 存在且 source.files 可读")
    return sorted(set(p.resolve() for p in paths))


def find_matches(draft_norm: str, source_norm: str, k: int) -> List[Tuple[int, int]]:
    """返回 (draft_start, source_start)。使用滑动窗口，避免构建全源 n-gram 表。"""
    if len(draft_norm) < k or len(source_norm) < k:
        return []
    draft_grams = {draft_norm[i:i + k]: i for i in range(len(draft_norm) - k + 1)}
    hits: List[Tuple[int, int]] = []
    last_source_end = -1
    for j in range(len(source_norm) - k + 1):
        g = source_norm[j:j + k]
        i = draft_grams.get(g)
        if i is not None:
            if j >= last_source_end:
                hits.append((i, j))
                last_source_end = j + k
    return hits


def merge_hits(hits: List[Tuple[int, int]], draft_norm: str, source_norm: str, k: int) -> List[Tuple[int, int, int]]:
    """把相邻/重叠命中合并成 (draft_start, source_start, length)。"""
    if not hits:
        return []
    merged: List[List[int]] = []
    for di, si in hits:
        if merged and di == merged[-1][0] + merged[-1][2] and si == merged[-1][1] + merged[-1][2]:
            merged[-1][2] += k
        else:
            merged.append([di, si, k])
    # 记录的是不重叠窗口，向右逐字扩展出完整连续重合
    for m in merged:
        di, si, ln = m
        while di + ln < len(draft_norm) and si + ln < len(source_norm) and draft_norm[di + ln] == source_norm[si + ln]:
            ln += 1
        m[2] = ln
    return [(a, b, c) for a, b, c in merged]


def covered_intervals(matches: List[Tuple[int, int, int]]) -> int:
    if not matches:
        return 0
    intervals = sorted((a, a + ln) for a, _, ln in matches)
    total = 0
    cur_s, cur_e = intervals[0]
    for s, e in intervals[1:]:
        if s <= cur_e:
            cur_e = max(cur_e, e)
        else:
            total += cur_e - cur_s
            cur_s, cur_e = s, e
    total += cur_e - cur_s
    return total


def build_result(draft: str, sources: List[Path], min_short: int, min_long: int) -> Dict[str, Any]:
    draft_norm, draft_pos = norm_map(draft)
    all_matches: List[Dict[str, Any]] = []
    covered_short = 0
    covered_long = 0

    for src_path in sources:
        src = read_any(src_path)
        src_norm, src_pos = norm_map(src)
        for k, label in ((min_long, "long"), (min_short, "short")):
            if k <= 0:
                continue
            raw_hits = find_matches(draft_norm, src_norm, k)
            merged = merge_hits(raw_hits, draft_norm, src_norm, k)
            for di, si, ln in merged:
                if ln < k:
                    continue
                # 归一化坐标映射回原文
                d0 = draft_pos[min(di, len(draft_pos) - 1)]
                d1 = draft_pos[min(di + ln - 1, len(draft_pos) - 1)]
                s0 = src_pos[min(si, len(src_pos) - 1)]
                s1 = src_pos[min(si + ln - 1, len(src_pos) - 1)]
                d_text = draft[d0:d1 + 1].replace("\n", " ")
                s_text = src[s0:s1 + 1].replace("\n", " ")
                all_matches.append({
                    "level": label,
                    "length": ln,
                    "draft_pos": di,
                    "source_pos": si,
                    "draft_line": line_of(draft, d0),
                    "draft_snippet": d_text[:140],
                    "source_file": str(src_path),
                    "source_line": line_of(src, s0),
                    "source_snippet": s_text[:140],
                })
            if label == "short":
                covered_short += covered_intervals([(a, b, c) for a, b, c in merged if c >= k])
            else:
                covered_long += covered_intervals([(a, b, c) for a, b, c in merged if c >= k])

    # 去重（同 draft span / source 取最长）
    dedup: Dict[Tuple[int, str], Dict[str, Any]] = {}
    for m in all_matches:
        key = (m["draft_pos"], m["source_file"])
        if key not in dedup or m["length"] > dedup[key]["length"]:
            dedup[key] = m
    matches = sorted(dedup.values(), key=lambda x: (-x["length"], x["draft_line"]))
    longest = matches[0]["length"] if matches else 0
    long_matches = [m for m in matches if m["level"] == "long"]
    short_matches = [m for m in matches if m["level"] == "short"]
    cov_short = covered_short / max(1, len(draft_norm))
    cov_long = covered_long / max(1, len(draft_norm))

    if any(m["length"] >= min_long for m in matches) or cov_short >= 0.05:
        verdict = "HIGH"
    elif cov_short >= 0.02 or any(m["length"] >= min_short for m in matches):
        verdict = "MEDIUM"
    else:
        verdict = "LOW"

    return {
        "schema_version": "1.0",
        "draft": str(draft_path) if "draft_path" in globals() else "",
        "draft_chars_norm": len(draft_norm),
        "sources": [str(p) for p in sources],
        "thresholds": {"min_short": min_short, "min_long": min_long},
        "longest_match": longest,
        "long_match_count": len(long_matches),
        "short_match_count": len(short_matches),
        "short_coverage": round(cov_short, 4),
        "long_coverage": round(cov_long, 4),
        "verdict": verdict,
        "matches": matches[:40],
        "total_matches": len(matches),
    }


def render_md(res: Dict[str, Any]) -> str:
    lines = [
        "# 原创性检查报告",
        "",
        f"- 仿写稿：`{res['draft']}`",
        f"- 有效字符（去标点空白）：{res['draft_chars_norm']}",
        f"- 对标源文件数：{len(res['sources'])}",
        f"- 阈值：短重合 {res['thresholds']['min_short']} 字 / 长重合 {res['thresholds']['min_long']} 字",
        f"- **判定：{res['verdict']}**",
        f"- 最长连续重合：{res['longest_match']} 字；长重合 {res['long_match_count']} 段；短重合 {res['short_match_count']} 段",
        f"- 短重合覆盖率：{res['short_coverage'] * 100:.2f}%；长重合覆盖率：{res['long_coverage'] * 100:.2f}%",
        "",
        "## 重合片段",
        "",
    ]
    if res["matches"]:
        lines.append("| # | 字数 | 仿写稿位置 | 对标位置 | 仿写稿片段 | 对标片段 |")
        lines.append("|---|---:|---|---|---|---|")
        for i, m in enumerate(res["matches"][:25], 1):
            src_name = Path(m["source_file"]).name
            lines.append(
                f"| {i} | {m['length']} | L{m['draft_line']} | {src_name} L{m['source_line']} | {m['draft_snippet']} | {m['source_snippet']} |"
            )
    else:
        lines.append("未发现达到阈值的连续重合片段。")
    lines.extend([
        "",
        "## 判定说明",
        "",
        "- **HIGH**：存在 ≥ 长阈值（默认 12 字）重合，或短重合覆盖率 ≥ 5% → 必须重写相关段落。",
        "- **MEDIUM**：存在 8–11 字重合或覆盖率 2%–5% → 人工逐条复核，能改则改。",
        "- **LOW**：未发现字面重合；仍需人工检查独特比喻、桥段、人物组合是否照搬。",
        "",
        "> 本检查只抓字面重合，抓不到换词/改语序的洗稿；脚本判 LOW 不等于绝对原创。",
        "",
    ])
    return "\n".join(lines)


def cmd_check(args: argparse.Namespace) -> int:
    global draft_path
    draft_path = Path(args.draft).expanduser().resolve()
    if not draft_path.exists():
        print(f"错误：找不到仿写稿: {draft_path}")
        return 1
    draft = read_any(draft_path)
    project_dir = Path(args.project).expanduser().resolve() if args.project else None
    sources = collect_sources(args, project_dir)
    if not sources:
        print("错误：没有找到对标源文件。请把对标原文路径作为位置参数传入，或先运行 writing_dna.py distill 让 style-profile.json 记录 source.files。")
        return 1
    res = build_result(draft, sources, args.min_short, args.min_long)
    res["draft"] = str(draft_path)
    md = render_md(res)
    if args.out:
        out = Path(args.out).expanduser().resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(md, encoding="utf-8")
        print(f"[OK] 报告: {out}")
    else:
        print(md)
    if args.json:
        jp = Path(args.json).expanduser().resolve()
        jp.parent.mkdir(parents=True, exist_ok=True)
        jp.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[OK] JSON: {jp}")
    print(
        f"判定: {res['verdict']} | 最长重合 {res['longest_match']} 字 | "
        f"短覆盖 {res['short_coverage'] * 100:.2f}% | 长重合 {res['long_match_count']} 段"
    )
    if args.strict and res["verdict"] in ("HIGH", "MEDIUM"):
        return 2
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="originality", description="仿写原创性检查：字符 n-gram 连续重合检测")
    p.add_argument("draft", help="仿写稿路径")
    p.add_argument("sources", nargs="*", help="对标原文文件或目录；省略时读取项目 style-profile.json 的 source.files")
    p.add_argument("--project", default="", help="项目目录，用于自动读取对标源")
    p.add_argument("--min-short", type=int, default=8)
    p.add_argument("--min-long", type=int, default=12)
    p.add_argument("--out", default="", help="Markdown 报告")
    p.add_argument("--json", default="", help="JSON 报告")
    p.add_argument("--strict", action="store_true", help="HIGH/MEDIUM 时退出码 2")
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(cmd_check(args) or 0)
    except FileNotFoundError as e:
        print(f"错误：{e}")
        return 1
    except Exception as e:  # noqa: BLE001
        print(f"错误：{type(e).__name__}: {e}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())