#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""text_structure.py — 自适应章节解析（v1.0）

统一 book_scan / writing_dna / identity_atlas / enemy_discovery 的章节识别：
  - 自动探测：第N章/回/节/卷/篇（阿拉伯或中文数字）、Chapter N；
  - 返回命中规则、命中数、覆盖率和置信度；
  - 支持把探测结果写入 book-profile.json 供后续复用；
  - 无章节标题时返回空列表，由调用方自行按 2500 字分块。
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

CN_DIGITS = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
CN_UNITS = {"十": 10, "百": 100, "千": 1000}

CANDIDATE_PATTERNS: List[Dict[str, str]] = [
    {
        "id": "cn_chapter_all",
        "label": "第X章/回/节/卷/篇（中文或阿拉伯数字）",
        # 章号后必须是分隔符（：:、. - —）、空白或行尾，避免把“第七卷，…”“第一回合，…”当标题
        "pattern": r"^\s*第\s*(?:[0-9]+|[零〇一二两三四五六七八九十百千万]+)\s*[章回节卷篇](?:\s*[：:、.\-—]\s*|\s+|$)[^\n]{0,80}",
    },
    {
        "id": "cn_chapter",
        "label": "第X章（中文或阿拉伯数字）",
        "pattern": r"^\s*第\s*(?:[0-9]+|[零〇一二两三四五六七八九十百千万]+)\s*章(?:\s*[：:、.\-—]\s*|\s+|$)[^\n]{0,80}",
    },
    {
        "id": "cn_hui_jie",
        "label": "第X回/节（中文或阿拉伯数字）",
        "pattern": r"^\s*第\s*(?:[0-9]+|[零〇一二两三四五六七八九十百千万]+)\s*[回节](?:\s*[：:、.\-—]\s*|\s+|$)[^\n]{0,80}",
    },
    {
        "id": "cn_juan",
        "label": "第X卷/篇（中文或阿拉伯数字）",
        "pattern": r"^\s*第\s*(?:[0-9]+|[零〇一二两三四五六七八九十百千万]+)\s*[卷篇](?:\s*[：:、.\-—]\s*|\s+|$)[^\n]{0,80}",
    },
    {
        "id": "english_chapter",
        "label": "Chapter N",
        "pattern": r"^\s*chapter\s+[0-9]+(?:[^\n]*)?$",
        "flags": "I",
    },
]


def cn_numeral_to_int(s: str) -> Optional[int]:
    s = str(s or "").strip()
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


def parse_chapter_no(title: str) -> Optional[int]:
    m = re.search(r"第\s*([0-9]+|[零〇一二两三四五六七八九十百千万]+)\s*[章回节卷篇]", str(title or ""))
    if m:
        return cn_numeral_to_int(m.group(1))
    m2 = re.search(r"chapter\s+([0-9]+)", str(title or ""), re.I)
    if m2:
        return int(m2.group(1))
    return None


def _compile(pattern: str, flags: str = "") -> re.Pattern:
    fl = re.M
    if "I" in flags:
        fl |= re.I
    return re.compile(pattern, fl)


def detect_chapter_pattern(text: str) -> Dict[str, Any]:
    """测试候选规则，返回最佳章节规则与置信度。"""
    raw = str(text or "")
    if not raw.strip():
        return {"id": "", "label": "", "pattern": "", "matches": 0, "confidence": 0.0, "samples": []}
    total_lines = max(1, raw.count("\n") + 1)
    best: Dict[str, Any] = {"id": "", "label": "", "pattern": "", "matches": 0, "confidence": 0.0, "samples": []}
    for cand in CANDIDATE_PATTERNS:
        rx = _compile(cand["pattern"], cand.get("flags", ""))
        ms = list(rx.finditer(raw))
        n = len(ms)
        if n < 2:
            continue
        titles = [m.group(0).strip() for m in ms[:5]]
        # 覆盖率：标题行数 / 总行数（正常书通常 1%~10%）
        cov = min(1.0, n / total_lines * 20.0)
        # 间隔规律性：章节长度间隔越稳定越好
        starts = [m.start() for m in ms]
        gaps = [b - a for a, b in zip(starts, starts[1:]) if b > a]
        reg = 1.0
        if len(gaps) >= 2:
            mean = sum(gaps) / len(gaps)
            if mean > 0:
                var = sum((g - mean) ** 2 for g in gaps) / len(gaps)
                reg = max(0.0, min(1.0, 1.0 - (var ** 0.5) / mean))
        # 唯一章号比例
        nums = [parse_chapter_no(t) for t in [m.group(0).strip() for m in ms]]
        uniq = len({x for x in nums if x is not None})
        uniq_ratio = uniq / n if n else 0.0
        score = n * 2.0 + reg * 40.0 + cov * 20.0 + uniq_ratio * 20.0
        confidence = round(min(1.0, (n / 10.0) * 0.35 + reg * 0.35 + uniq_ratio * 0.30), 3)
        if score > best.get("_score", -1.0):
            best = {
                "id": cand["id"], "label": cand["label"], "pattern": cand["pattern"],
                "flags": cand.get("flags", ""), "matches": n, "confidence": confidence,
                "samples": titles, "_score": score,
            }
    best.pop("_score", None)
    return best


def split_chapters(text: str, pattern: Optional[str] = None, flags: str = "",
                   return_meta: bool = False) -> List[Dict[str, Any]]:
    """按给定/自动探测规则切章。

    return_meta=False 时返回 [{"title","text"}]（兼容 writing_dna）；
    return_meta=True 时额外返回 chapter_no/seq_no/start/end。
    """
    raw = str(text or "")
    pat = pattern
    fl = flags
    if not pat:
        info = detect_chapter_pattern(raw)
        pat = info.get("pattern") or ""
        fl = info.get("flags") or ""
    if not pat:
        return []
    rx = _compile(pat, fl)
    ms = list(rx.finditer(raw))
    if not ms:
        return []
    out: List[Dict[str, Any]] = []
    for i, m in enumerate(ms):
        start = m.start()
        end = ms[i + 1].start() if i + 1 < len(ms) else len(raw)
        title = m.group(0).strip()
        body = raw[m.end():end].strip()
        # 标题与正文同行时（如“第1章 标题 正文…”）保留标题行，正文从下一行开始
        if body:
            first_line = raw[m.start():end].split("\n", 1)[0]
            # 若标题规则匹配整行，m.end() 已在行尾；否则把同一行剩余部分作为正文
            pass
        if not body:
            continue
        item: Dict[str, Any] = {"title": title, "text": body}
        if return_meta:
            no = parse_chapter_no(title)
            item.update({
                "chapter_no": no if no and no > 0 else i + 1,
                "seq_no": i + 1,
                "start": start,
                "end": end,
                "chapter_no_source": "title" if no and no > 0 else "seq",
            })
        out.append(item)
    return out


def split_chapters_tuple(text: str, pattern: Optional[str] = None) -> List[Tuple[int, str, str]]:
    """兼容 identity_atlas 的 (章号, 标题, 正文) 三元组格式。"""
    rows = split_chapters(text, pattern=pattern, return_meta=True)
    return [(int(r["chapter_no"]), str(r["title"]), str(r["text"])) for r in rows]


def detect_and_store(text: str, target: Any) -> Dict[str, Any]:
    """探测并写入 <target>/deep-dive/_forge/book-profile.json（保留已有字段）。"""
    import config_loader as cl
    info = detect_chapter_pattern(text)
    profile = cl.load_book_profile(target)
    profile.setdefault("schema", "novel-style-forge/book-profile@1")
    profile["chapter_pattern"] = {
        "id": info.get("id") or "",
        "label": info.get("label") or "",
        "pattern": info.get("pattern") or "",
        "flags": info.get("flags") or "",
        "matches": info.get("matches") or 0,
        "confidence": info.get("confidence") or 0.0,
        "samples": info.get("samples") or [],
    }
    profile["updated_at"] = cl.now_iso()
    cl.save_book_profile(target, profile)
    return info