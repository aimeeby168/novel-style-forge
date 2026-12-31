#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""narrator_profile.py — 叙述者态度 · 14 维文风规格卡（v1.0.0 / Skill v3.27.0）

把“叙述者态度”从单个词袋标签，升级成 14 个可勾选维度：
  A 位置与声音（A1 叙事距离、A2 叙述者人格、A3 知情与可信度、A4 时间姿态、A5 插话方式）
  B 态度与温度（B1 评价介入度 0–5、B2 语调主调+辅调、B3 情绪温度 0–5、B4 价值站位、B5 幽默机制）
  C 处理手法（C1 惨烈与暴力、C2 抒情与留白、C3 称呼与命名态度、C4 镜头与注意力）

规则：
  - 自动层只给候选档位 + 原文短证（≤30 字）+ 置信度，不冒充定稿；
  - 人工勾选 14 维（narrator-profile-manual.json）后覆盖自动候选并重算冲突禁忌；
  - 支持单项目规格卡，或 `<目标项目> --old <旧作项目>` 生成 14 维对照；
  - 组合禁忌 4 条自动检查；0–5 煽情度抽 3 章打分，波动超 ±1 档告警；
  - 通用规则层零专名；角色方言/口音等只作为项目级 fixed_assets 保护项，不写入通用策略。

用法：
  python -X utf8 scripts/narrator_profile.py template --out <deep-dive>/narrator-profile/narrator-profile-manual.json
  python -X utf8 scripts/narrator_profile.py build <项目> [--old <旧作项目>] [--chapters 1,2,3]
      [--out <deep-dive>/narrator-profile] [--manual <json>] [--label 名称] [--old-label 名称] [--json] [--no-write]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import html as _html
import json
import math
import re
import statistics
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import book_scan as bs

VERSION = "1.0.0"
SCHEMA = "novel-style-forge/narrator-profile@1"
MANUAL_SCHEMA = "novel-style-forge/narrator-profile-manual@1"
SKILL_ROOT = Path(__file__).resolve().parent.parent
POLICY_PATH = SKILL_ROOT / "assets" / "narrator-attitude.json"
TZ = _dt.timezone(_dt.timedelta(hours=8))
DIALOGUE_RE = re.compile(r"“([^”]{1,1000})”|「([^」]{1,1000})」")
SENT_RE = re.compile(r"[^。！？!?…\n]+[。！？!?…]*")


class NarratorError(RuntimeError):
    pass


def _now() -> str:
    return _dt.datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S")


def _esc(v: Any) -> str:
    return _html.escape("" if v is None else str(v))


def _load_json(path: Path, default: Any = None) -> Any:
    if not path.is_file():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return default


def _policy() -> Dict[str, Any]:
    d = _load_json(POLICY_PATH, None)
    if not isinstance(d, dict) or not d.get("groups"):
        raise NarratorError(f"读不到叙述者态度策略文件：{POLICY_PATH}")
    return d


def _dims(policy: Dict[str, Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for g in policy.get("groups") or []:
        for d in g.get("dims") or []:
            x = dict(d)
            x["group"] = g.get("id")
            x["group_name"] = g.get("name")
            out.append(x)
    return out


def _resolve_project(target: str) -> Dict[str, Any]:
    import style_gap as sg
    return sg._resolve_project(target)


def _nonspace(s: str) -> int:
    return len(re.sub(r"\s+", "", s or ""))


def _parse_chapters(spec: str, max_n: int = 60) -> List[int]:
    s = (spec or "").strip()
    nums: List[int] = []
    if not s:
        return []
    m = re.fullmatch(r"(\d+)\s*[-–~]\s*(\d+)", s)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        if b < a:
            a, b = b, a
        nums = list(range(a, b + 1))
    else:
        nums = [int(x) for x in re.split(r"[,，、\s]+", s) if x.isdigit()]
    out: List[int] = []
    for n in nums:
        if n > 0 and n not in out:
            out.append(n)
    return out[:max(1, max_n)]


def _default_chapters(n: int) -> List[int]:
    """默认抽 3 章：开篇 + 中段 + 约 80% 处（高潮位）。"""
    if n <= 0:
        return []
    if n <= 3:
        return list(range(1, n + 1))
    picks = [1, max(1, round(n * 0.5)), max(1, round(n * 0.8))]
    out: List[int] = []
    for x in picks:
        if x not in out:
            out.append(min(n, x))
    return out


def _read_chapters(pd: Dict[str, Any], spec: str = "") -> Tuple[List[Dict[str, Any]], List[int], List[str]]:
    warnings: List[str] = []
    source = pd.get("source") or ""
    if not source or not Path(source).exists():
        return [], [], [f"{pd['label']}：源文不可读，无法抽样原文；叙述者态度只能靠人工卡填写或恢复源文"]
    try:
        _files, rows = bs.load_book([source])
    except Exception as e:
        return [], [], [f"{pd['label']}：读取源文失败（{e}）"]
    by_no: Dict[int, Dict[str, Any]] = {}
    for r in rows:
        no = int(r.get("chapter_no") or 0)
        if no and no not in by_no:
            by_no[no] = r
    all_nos = sorted(by_no)
    if not all_nos:
        return [], [], [f"{pd['label']}：未识别到章节标题"]
    wanted = _parse_chapters(spec, 60)
    if not wanted:
        wanted = _default_chapters(len(all_nos))
    # 若章节号不是从 1 连续，按序号位置映射
    picked = [by_no[n] for n in wanted if n in by_no]
    if not picked:
        picked = [by_no[all_nos[min(i, len(all_nos) - 1)]] for i in range(min(3, len(all_nos)))]
        warnings.append(f"{pd['label']}：指定章节未命中，回落为前 {len(picked)} 章")
    got = [int(r.get("chapter_no") or 0) for r in picked]
    return picked, got, warnings


def _hits(text: str, words: Iterable[str]) -> int:
    return sum((text or "").count(w) for w in dict.fromkeys(w for w in words if w))


def _per1000(n: int, chars: int) -> float:
    return round(n * 1000.0 / max(1, chars), 2)


def _quote(text: str, words: Iterable[str], limit: int = 30) -> str:
    """从文本中找命中词的句子，截短为 ≤30 字证据，不复制长段原文。"""
    ws = [w for w in words if w]
    for m in SENT_RE.finditer(text or ""):
        s = re.sub(r"\s+", "", m.group(0)).strip()
        if not s:
            continue
        if any(w in s for w in ws):
            if len(s) > limit:
                return s[: limit - 1] + "…"
            return s
    return ""


def _sentences(text: str) -> List[str]:
    return [re.sub(r"\s+", "", m.group(0)).strip() for m in SENT_RE.finditer(text or "") if m.group(0).strip()]


def analyze_chapter(text: str, policy: Dict[str, Any]) -> Dict[str, Any]:
    """单章自动信号（全部为代理，需人工复核）。"""
    lex = policy.get("lexicon") or {}
    raw = text or ""
    total = max(1, _nonspace(raw))
    dlg_matches = list(DIALOGUE_RE.finditer(raw))
    dlg_segments = [(m.group(1) or m.group(2) or "").strip() for m in dlg_matches]
    dlg_chars = sum(_nonspace(x) for x in dlg_segments)
    narration = DIALOGUE_RE.sub("", raw)
    nar_chars = max(1, _nonspace(narration))
    sents = _sentences(raw)
    nar_sents = _sentences(narration)
    n_sent = max(1, len(nar_sents))

    def per(ws: Iterable[str], txt: str = narration) -> float:
        return _per1000(_hits(txt, ws), nar_chars)

    metric = {
        "chars": total,
        "dialogue_ratio": round(dlg_chars / total, 3),
        "narration_chars": nar_chars,
        "narration_sentences": n_sent,
        "inner_per1000": per(lex.get("inner_markers") or []),
        "narrator_marker_per1000": per(lex.get("narrator_markers") or []),
        "storyteller_per1000": per(lex.get("storyteller_markers") or []),
        "historian_per1000": per(lex.get("historian_markers") or []),
        "judgment_per1000": per(lex.get("judgment_words") or []),
        "emotion_per1000": per(lex.get("explicit_emotion_words") or [], raw),
        "humor_narr_per1000": per(lex.get("humor_narration_markers") or []),
        "humor_dlg_per1000": _per1000(_hits("\n".join(dlg_segments), lex.get("humor_dialogue_markers") or []), max(1, dlg_chars)),
        "violence_explicit_per1000": per(lex.get("violence_explicit_markers") or [], raw),
        "violence_indirect_per1000": per(lex.get("violence_indirect_markers") or [], raw),
        "lyric_explicit_per1000": per(lex.get("lyric_explicit_markers") or [], raw),
        "lyric_scene_per1000": per(lex.get("lyric_scene_markers") or [], raw),
        "lyric_object_per1000": per(lex.get("lyric_object_markers") or [], raw),
        "action_per1000": per(lex.get("action_markers") or []),
        "body_per1000": per(lex.get("body_qimarkers") or []),
        "environment_per1000": per(lex.get("environment_markers") or []),
        "psych_per1000": per(lex.get("psychology_markers") or []),
        "object_per1000": per(lex.get("object_markers") or []),
        "exclaim_per1000": _per1000(raw.count("！") + raw.count("!"), total),
        "question_per1000": _per1000(raw.count("？") + raw.count("?"), total),
        "first_person_per1000": _per1000(len(re.findall(r"我们|我", narration)), nar_chars),
    }
    tone_scores: Dict[str, float] = {}
    for name, ws in (lex.get("tone_markers") or {}).items():
        tone_scores[name] = per(ws)
    metric["tone_scores"] = tone_scores
    # 0–5 煽情度代理：显性情绪词 + 叹号 + 问句/排比式复现（偏保守）
    heat = 0.0
    if metric["emotion_per1000"] >= 2.5:
        heat += 3.0
    elif metric["emotion_per1000"] >= 1.2:
        heat += 2.0
    elif metric["emotion_per1000"] >= 0.4:
        heat += 1.0
    if metric["exclaim_per1000"] >= 4.0:
        heat += 1.5
    elif metric["exclaim_per1000"] >= 1.5:
        heat += 0.8
    if metric["exclaim_per1000"] >= 1.0 and metric["question_per1000"] >= 1.5:
        heat += 0.5
    metric["heat_estimate"] = int(max(0, min(5, round(heat))))
    metric["quote_judgment"] = _quote(narration, lex.get("judgment_words") or [])
    metric["quote_inner"] = _quote(narration, lex.get("inner_markers") or [])
    metric["quote_narrator"] = _quote(narration, lex.get("narrator_markers") or [])
    metric["quote_storyteller"] = _quote(narration, lex.get("storyteller_markers") or [])
    metric["quote_historian"] = _quote(narration, lex.get("historian_markers") or [])
    metric["quote_emotion"] = _quote(raw, lex.get("explicit_emotion_words") or [])
    metric["quote_violence"] = _quote(raw, lex.get("violence_explicit_markers") or [])
    metric["quote_lyric"] = _quote(narration, (lex.get("lyric_explicit_markers") or []) + (lex.get("lyric_object_markers") or []))
    metric["quote_dialogue"] = (dlg_segments[0][:29] + "…") if dlg_segments and len(dlg_segments[0]) > 30 else (dlg_segments[0] if dlg_segments else "")
    return metric


def aggregate_features(chapters: List[Dict[str, Any]]) -> Dict[str, Any]:
    """按章字数加权聚合特征，并给出证据。"""
    if not chapters:
        return {}
    keys = [k for k in chapters[0]["metrics"] if k.endswith("_per1000")]
    total_chars = sum(c["metrics"]["chars"] for c in chapters) or 1
    agg: Dict[str, Any] = {"chars": total_chars, "chapters": len(chapters)}
    for k in keys:
        agg[k] = round(sum(c["metrics"][k] * c["metrics"]["chars"] for c in chapters) / total_chars, 2)
    agg["dialogue_ratio"] = round(sum(c["metrics"]["dialogue_ratio"] * c["metrics"]["chars"] for c in chapters) / total_chars, 3)
    tone: Dict[str, float] = {}
    for name in chapters[0]["metrics"].get("tone_scores", {}):
        tone[name] = round(sum(c["metrics"]["tone_scores"].get(name, 0) * c["metrics"]["chars"] for c in chapters) / total_chars, 2)
    agg["tone_scores"] = tone
    agg["heat_scores"] = [c["metrics"].get("heat_estimate", 0) for c in chapters]
    agg["heat_mean"] = round(statistics.mean(agg["heat_scores"]), 2) if agg["heat_scores"] else 0.0
    agg["heat_std"] = round(statistics.pstdev(agg["heat_scores"]), 2) if len(agg["heat_scores"]) > 1 else 0.0
    agg["heat_range"] = max(agg["heat_scores"]) - min(agg["heat_scores"]) if agg["heat_scores"] else 0
    evidence: Dict[str, str] = {}
    for ch in chapters:
        no = str(ch.get("chapter_no"))
        for k, v in ch["metrics"].items():
            if k.startswith("quote_") and v and k not in evidence:
                evidence[k] = f"{v}（第{no}章）"
    agg["evidence"] = evidence
    return agg


def _option_values(dim: Dict[str, Any]) -> List[str]:
    return [str(o.get("value")) for o in (dim.get("options") or [])]


def _cand(value: str, confidence: float, basis: str, evidence: str = "") -> Dict[str, Any]:
    return {"value": value, "confidence": round(float(confidence), 2), "basis": basis, "evidence": evidence}


def auto_dimensions(feature: Dict[str, Any], policy: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """按固定阈值给 14 维自动候选；全部标 candidate，不冒充定稿。"""
    f = feature or {}
    def g(k: str) -> float:
        return float(f.get(k) or 0.0)
    ev = f.get("evidence") or {}
    out: Dict[str, Dict[str, Any]] = {}
    inner = g("inner_per1000")
    narr = g("narrator_marker_per1000")
    story = g("storyteller_per1000")
    hist = g("historian_per1000")
    judge = g("judgment_per1000")
    emo = g("emotion_per1000")
    dlg = float(f.get("dialogue_ratio") or 0.0)
    first = g("first_person_per1000")

    if inner >= 8:
        out["A1"] = _cand("贴身内心", 0.55, f"内心独白标记 {inner}/千字", ev.get("quote_inner", ""))
    elif inner >= 3:
        out["A1"] = _cand("半步跟随", 0.55, f"内心独白标记 {inner}/千字", ev.get("quote_inner", ""))
    elif dlg >= 0.35 and inner < 1:
        out["A1"] = _cand("平视同行", 0.45, f"对白占比 {dlg:.0%}、内心独白标记 {inner}/千字", ev.get("quote_dialogue", ""))
    else:
        out["A1"] = _cand("半步跟随", 0.4, f"内心独白标记 {inner}/千字，信号偏弱", ev.get("quote_inner", ""))

    if story >= 1.5:
        out["A2"] = _cand("说书人腔", 0.55, f"说书人标记 {story}/千字", ev.get("quote_storyteller", ""))
    elif hist >= 1.2:
        out["A2"] = _cand("史官腔", 0.5, f"史官/回望标记 {hist}/千字", ev.get("quote_historian", ""))
    elif g("humor_narr_per1000") >= 1.2 and narr >= 1.2:
        out["A2"] = _cand("损友吐槽役", 0.45, f"叙述者介入 {narr}/千字且有吐槽标记", ev.get("quote_narrator", ""))
    elif first >= 4 and narr >= 1.5:
        out["A2"] = _cand("私人手记", 0.4, f"第一人称叙述密度 {first}/千字、介入 {narr}/千字", ev.get("quote_narrator", ""))
    else:
        out["A2"] = _cand("隐形透明", 0.45, f"叙述者介入标记 {narr}/千字，未见明显人格标记", "")
    out["A2"].setdefault("evidence", "")

    # A3 知情与可信度（粗信号，人工优先）
    omni = len(re.findall(r"与此同时|另一边|另一方|不知|却不知道", DIALOGUE_RE.sub("", str(f.get("_narration", ""))))) if f.get("_narration") else 0
    if first >= 3 or inner >= 4:
        out["A3"] = _cand("可靠限知", 0.45, f"第一人称 {first}/千字、内心独白 {inner}/千字", ev.get("quote_inner", ""))
    elif omni >= 2:
        out["A3"] = _cand("可靠全知", 0.4, f"多头视角标记 {omni} 处", "")
    else:
        out["A3"] = _cand("有限视角", 0.35, "默认候选：需人工确认是否全知/不可靠", "")

    # A4 时间姿态
    if hist >= 1.2:
        out["A4"] = _cand("事后回望", 0.5, f"回望标记 {hist}/千字", ev.get("quote_historian", ""))
    elif len(re.findall(r"将会|注定|终将|未来", str(f.get("_narration", "")))) >= 2:
        out["A4"] = _cand("预告式剧透", 0.35, "出现预告式措辞", "")
    elif len(re.findall(r"重生|前世|这一世|宿命|轮回", str(f.get("_narration", "")))) >= 2:
        out["A4"] = _cand("宿命循环感", 0.35, "出现重生/宿命类措辞", "")
    else:
        out["A4"] = _cand("同步跟进", 0.45, "未命中回望/预告强标记", "")

    # A5 插话方式
    wall = _hits(str(f.get("_narration", "")), ["别急", "下章", "下一章", "且听下回", "书里", "作者", "这本"])
    reader = _hits(str(f.get("_narration", "")), ["列位", "各位", "看官", "你道", "诸位", "读者"])
    if wall >= 1:
        out["A5"] = _cand("破第四面墙", 0.5, f"破墙标记 {wall} 处", "")
    elif reader >= 1:
        out["A5"] = _cand("对读者喊话", 0.5, f"对读者称呼 {reader} 处", "")
    elif narr >= 4:
        out["A5"] = _cand("段末评注", 0.45, f"叙述者介入标记 {narr}/千字", ev.get("quote_narrator", ""))
    elif narr >= 1.5:
        out["A5"] = _cand("段末评注", 0.35, f"叙述者介入标记 {narr}/千字", ev.get("quote_narrator", ""))
    else:
        out["A5"] = _cand("零插话", 0.45, f"叙述者介入标记 {narr}/千字", "")

    # B1 评价介入度 0–5
    if judge >= 3:
        out["B1"] = {**_cand("4 价值宣判", 0.5, f"判断词 {judge}/千字", ev.get("quote_judgment", "")), "score": 4}
    elif judge >= 1.2:
        out["B1"] = {**_cand("3 显性点评", 0.5, f"判断词 {judge}/千字", ev.get("quote_judgment", "")), "score": 3}
    elif judge >= 0.4:
        out["B1"] = {**_cand("2 点到即止", 0.45, f"判断词 {judge}/千字", ev.get("quote_judgment", "")), "score": 2}
    elif narr >= 2:
        out["B1"] = {**_cand("1 隐性褒贬", 0.4, f"判断词少但叙述者介入 {narr}/千字", ev.get("quote_narrator", "")), "score": 1}
    else:
        out["B1"] = {**_cand("0 零度叙事", 0.45, f"判断词 {judge}/千字、介入 {narr}/千字", ""), "score": 0}

    # B2 语调光谱（主调 + 辅调）
    tone = f.get("tone_scores") or {}
    ranked = sorted(((k, v) for k, v in tone.items() if v > 0), key=lambda kv: -kv[1])
    if ranked:
        main = ranked[0][0]
        aux: List[str] = []
        if len(ranked) > 1 and ranked[1][1] >= max(0.8, ranked[0][1] * 0.25):
            aux = [ranked[1][0]]
        out["B2"] = {"main": main, "aux": aux, "confidence": 0.45,
                     "basis": f"叙述旁白词表命中：{main} {ranked[0][1]}/千字", "evidence": ""}
    else:
        out["B2"] = {"main": "冷峻克制", "aux": [], "confidence": 0.35, "basis": "未命中强语调词，默认冷峻克制（需人工确认）", "evidence": ""}

    # B3 情绪温度
    heat = float(f.get("heat_mean") or 0.0)
    if heat >= 4:
        out["B3"] = {**_cand("高温/直给", 0.5, f"抽样章煽情度代理均值 {heat}/5", ev.get("quote_emotion", "")), "score": 5}
    elif heat >= 3:
        out["B3"] = {**_cand("升温/蓄势", 0.45, f"抽样章煽情度代理均值 {heat}/5", ev.get("quote_emotion", "")), "score": 4}
    elif heat >= 1.2:
        out["B3"] = {**_cand("常温/平稳", 0.45, f"抽样章煽情度代理均值 {heat}/5", ev.get("quote_emotion", "")), "score": 2}
    else:
        out["B3"] = {**_cand("低温/零度", 0.45, f"抽样章煽情度代理均值 {heat}/5", ""), "score": 0}

    # B4 价值站位（粗信号）
    if first >= 3 or inner >= 4:
        out["B4"] = _cand("站主角", 0.4, "主角视角/内心独白占比高（默认）", ev.get("quote_inner", ""))
    else:
        out["B4"] = _cand("不站队", 0.35, "视角信号不足，需人工确认", "")

    # B5 幽默机制
    hn, hd = g("humor_narr_per1000"), g("humor_dlg_per1000")
    if hn >= 1.2 and hn >= hd:
        out["B5"] = _cand("冷幽默", 0.45, f"叙述旁白幽默标记 {hn}/千字", ev.get("quote_narrator", ""))
    elif hd >= 1.2:
        out["B5"] = _cand("反差吐槽", 0.45, f"角色对白幽默标记 {hd}/千字", ev.get("quote_dialogue", ""))
    elif hn + hd >= 0.5:
        out["B5"] = _cand("插科打诨", 0.35, f"滑稽标记较少（旁白 {hn}/千字、对白 {hd}/千字）", "")
    else:
        out["B5"] = _cand("无幽默", 0.4, "未命中幽默标记", "")

    # C1 惨烈与暴力处理
    ve, vi = g("violence_explicit_per1000"), g("violence_indirect_per1000")
    if ve >= 0.8:
        out["C1"] = _cand("直写细节", 0.45, f"显性暴力词 {ve}/千字", ev.get("quote_violence", ""))
    elif vi >= 0.3:
        out["C1"] = _cand("侧写结果", 0.4, f"侧写词 {vi}/千字", "")
    else:
        out["C1"] = _cand("一笔带过", 0.35, f"暴力词很少（显性 {ve}/千字、侧写 {vi}/千字）", "")

    # C2 抒情与留白
    le, ls, lo = g("lyric_explicit_per1000"), g("lyric_scene_per1000"), g("lyric_object_per1000")
    if le >= 1.2:
        out["C2"] = _cand("直抒胸臆", 0.45, f"显性抒情词 {le}/千字", ev.get("quote_lyric", ""))
    elif lo >= 1.5:
        out["C2"] = _cand("以物代人", 0.4, f"器物/意象词 {lo}/千字", ev.get("quote_lyric", ""))
    elif ls >= 2.0:
        out["C2"] = _cand("借景抒情", 0.35, f"景物词 {ls}/千字", "")
    else:
        out["C2"] = _cand("留白不写", 0.4, "未命中强抒情信号", "")

    # C3 称呼与命名态度（自动仅给弱候选）
    out["C3"] = _cand("直呼其名", 0.3, "叙述者称呼需人工抽读确认（自动层不判定专名/绰号）", "")

    # C4 镜头与注意力
    cand_metrics = {
        "动作优先": g("action_per1000"),
        "气机体感": g("body_per1000"),
        "环境氛围": g("environment_per1000"),
        "心理剖白": g("psych_per1000"),
        "器物细节": g("object_per1000"),
        "对话推进": g("dialogue_ratio") * 10,
    }
    top = max(cand_metrics.items(), key=lambda kv: kv[1])
    if top[1] <= 0.05:
        out["C4"] = _cand("动作优先", 0.3, "信号不足，默认候选", "")
    else:
        out["C4"] = _cand(top[0], 0.45, f"抽样词表最高：{top[0]}（{top[1]:.2f}）", "")
    return out


def normalize_manual(manual: Any) -> Dict[str, Any]:
    if not isinstance(manual, dict):
        return {}
    dims = manual.get("dimensions") if isinstance(manual.get("dimensions"), dict) else {}
    out: Dict[str, Any] = {"dimensions": {}, "heat_scores": [], "fixed_assets": [], "notes": str(manual.get("notes") or "")}
    for k, v in dims.items():
        if not isinstance(v, dict):
            continue
        d: Dict[str, Any] = {}
        for key in ("value", "main", "aux", "score", "evidence", "note"):
            if key in v and v[key] not in (None, "", []):
                d[key] = v[key]
        if d:
            out["dimensions"][str(k)] = d
    hs = manual.get("heat_scores")
    if isinstance(hs, list):
        nums: List[float] = []
        for x in hs:
            try:
                fx = float(x)
            except Exception:
                continue
            if 0 <= fx <= 5:
                nums.append(fx)
        out["heat_scores"] = nums
    fa = manual.get("fixed_assets")
    if isinstance(fa, list):
        out["fixed_assets"] = [x for x in fa if isinstance(x, dict)]
    return out


def template(policy: Dict[str, Any]) -> Dict[str, Any]:
    dims: Dict[str, Any] = {}
    for d in _dims(policy):
        if d.get("multi"):
            dims[d["id"]] = {"main": "", "aux": [], "evidence": "", "note": ""}
        elif d.get("scale") == "0-5":
            dims[d["id"]] = {"value": "", "score": None, "evidence": "", "note": ""}
        else:
            dims[d["id"]] = {"value": "", "evidence": "", "note": ""}
    return {
        "schema": MANUAL_SCHEMA,
        "version": VERSION,
        "project_label": "",
        "note": "只填要人工定稿的维度；value/main/aux 必须从 narrator-attitude.json 的 options 里选。不动刀就留空，自动候选保留。",
        "dimensions": dims,
        "heat_scores": [],
        "fixed_assets": [{"dimension": "B5", "item": "", "note": "角色方言/口音等固定标识，换风格时不磨平（单书层填写）"}],
        "notes": "",
    }


def _apply_manual_to_profile(profile: Dict[str, Any], manual: Dict[str, Any], policy: Dict[str, Any], warnings: List[str], label: str) -> None:
    dm = manual.get("dimensions") or {}
    dim_map = {d["id"]: d for d in _dims(policy)}
    for did, ov in dm.items():
        if did not in dim_map:
            warnings.append(f"{label}：人工卡含未知维度 {did}，已忽略")
            continue
        cur = profile["dimensions"][did]
        dim = dim_map[did]
        if dim.get("multi"):
            main = str(ov.get("main") or "").strip()
            aux = ov.get("aux")
            if isinstance(aux, str):
                aux = [x.strip() for x in re.split(r"[,，、/]+", aux) if x.strip()]
            aux = [str(x).strip() for x in (aux or []) if str(x).strip()]
            opts = set(_option_values(dim))
            if main:
                if main not in opts:
                    warnings.append(f"{label}：{did} 主调「{main}」不在内置档位，保留人工值")
                cur["main"] = main
                cur["auto_main"] = False
            if aux:
                bad = [a for a in aux if a not in opts]
                if bad:
                    warnings.append(f"{label}：{did} 辅调 {bad} 不在内置档位，保留人工值")
                cur["aux"] = aux[:2]
                cur["auto_aux"] = False
            for k in ("evidence", "note"):
                if ov.get(k):
                    cur[k] = str(ov[k])
            if main or aux:
                cur["source"] = "manual"
        else:
            val = str(ov.get("value") or "").strip()
            if val:
                opts = set(_option_values(dim))
                if val not in opts:
                    warnings.append(f"{label}：{did} 档位「{val}」不在内置档位，保留人工值")
                cur["value"] = val
                cur["auto"] = False
                cur["source"] = "manual"
                if "score" in ov and ov.get("score") is not None:
                    try:
                        cur["score"] = max(0, min(5, int(float(ov["score"]))))
                    except Exception:
                        pass
                elif dim.get("scale") == "0-5":
                    for o in dim.get("options") or []:
                        if str(o.get("value")) == val and "score" in o:
                            cur["score"] = int(o["score"])
                            break
            for k in ("evidence", "note"):
                if ov.get(k):
                    cur[k] = str(ov[k])
    hs = manual.get("heat_scores") or []
    if hs:
        profile["heat"]["scores"] = [int(round(x)) for x in hs]
        profile["heat"]["source"] = "manual"
    profile["heat"]["mean"] = round(statistics.mean(profile["heat"]["scores"]), 2) if profile["heat"]["scores"] else 0.0
    profile["heat"]["std"] = round(statistics.pstdev(profile["heat"]["scores"]), 2) if len(profile["heat"]["scores"]) > 1 else 0.0
    profile["heat"]["range"] = (max(profile["heat"]["scores"]) - min(profile["heat"]["scores"])) if profile["heat"]["scores"] else 0
    if profile["heat"]["range"] > 2:
        warnings.append(f"{label}：煽情度抽样波动 {profile['heat']['range']} 档（{profile['heat']['scores']}），超过 ±1 档稳定线，先检查口径/场景差异")
    if manual.get("fixed_assets"):
        profile["fixed_assets"] = manual.get("fixed_assets") or []
    if manual.get("notes"):
        profile["notes"] = manual.get("notes")


def _dim_value(profile: Dict[str, Any], did: str, dim: Dict[str, Any]) -> str:
    d = (profile.get("dimensions") or {}).get(did) or {}
    if dim.get("multi"):
        main = d.get("main") or ""
        aux = d.get("aux") or []
        return main + (" + " + "/".join(aux) if aux else "")
    return str(d.get("value") or "")


def _check_taboos(profile: Dict[str, Any], policy: Dict[str, Any]) -> List[Dict[str, Any]]:
    dim_map = {d["id"]: d for d in _dims(policy)}
    hits: List[Dict[str, Any]] = []
    for t in policy.get("taboos") or []:
        w = t.get("when") or {}
        a = t.get("also") or {}
        dw = dim_map.get(w.get("dim")) or {}
        da = dim_map.get(a.get("dim")) or {}
        v1 = _dim_value(profile, w.get("dim", ""), dw)
        v2 = _dim_value(profile, a.get("dim", ""), da)
        ok1 = (w.get("equals") in v1) if w.get("equals") else any(x in v1 for x in (w.get("contains") or []))
        ok2 = (a.get("equals") in v2) if a.get("equals") else any(x in v2 for x in (a.get("contains") or []))
        if a.get("same_dim"):
            ok2 = any(x in v1 for x in (a.get("contains") or []))
        if ok1 and ok2:
            hits.append({"id": t.get("id"), "title": t.get("title"), "desc": t.get("desc"),
                         "values": {w.get("dim"): v1, a.get("dim"): v2}})
    return hits


def compute_style_axes(feature: Dict[str, Any], auto: Dict[str, Dict[str, Any]], target_axes: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """P1 风格轴标签（语体/叙事复杂度/幽默机制/抒情密度/可靠叙述度）：自动候选 + 题材目标倾向。"""
    f = feature or {}
    def g(k: str) -> float:
        return float(f.get(k) or 0.0)
    tgt = target_axes or {}
    dlg = float(f.get("dialogue_ratio") or 0.0)
    inner = g("inner_per1000")
    narr = g("narrator_marker_per1000")
    story = g("storyteller_per1000")
    hist = g("historian_per1000")
    first = g("first_person_per1000")
    omni = len(re.findall(r"与此同时|另一边|另一方|不知|却不知道", str(f.get("_narration", "")))) if f.get("_narration") else 0
    # 语体
    if hist >= 1.2:
        reg, rbase = "史传书面腔", f"史官/回望标记 {hist}/千字"
    elif story >= 1.5:
        reg, rbase = "说书人腔·口语转述", f"说书人标记 {story}/千字"
    elif dlg >= 0.30:
        reg, rbase = "对白驱动·口语", f"对白占比 {dlg:.0%}"
    elif inner >= 6:
        reg, rbase = "贴身心理·口语叙述", f"内心独白标记 {inner}/千字"
    elif narr >= 2.5:
        reg, rbase = "叙述者在场·书面", f"叙述者介入标记 {narr}/千字"
    else:
        reg, rbase = "中性白描·半书面", f"对白 {dlg:.0%}、叙述者介入 {narr}/千字"
    # 叙事复杂度
    if omni >= 2 or story >= 2.0:
        cplx, cbase = "多线/全知·高", f"多头视角标记 {omni} 处、说书人 {story}/千字"
    elif inner >= 8:
        cplx, cbase = "单线贴身·中", f"内心独白 {inner}/千字"
    elif dlg >= 0.35:
        cplx, cbase = "对话推进·低", f"对白占比 {dlg:.0%}"
    else:
        cplx, cbase = "线性推进·中低", f"内心 {inner}/千字、对白 {dlg:.0%}"
    # 幽默机制
    hn, hd = g("humor_narr_per1000"), g("humor_dlg_per1000")
    hs = hn + hd
    if hs >= 2.0:
        hum, hbase = "高·吐槽/对白抖包袱", f"幽默叙述 {hn} + 幽默对白 {hd}/千字"
    elif hs >= 0.8:
        hum, hbase = "中·生活化调侃", f"幽默叙述 {hn} + 幽默对白 {hd}/千字"
    else:
        hum, hbase = "低·基本不靠笑点", f"幽默标记合计 {hs:.2f}/千字"
    # 抒情密度
    le, ls, lo = g("lyric_explicit_per1000"), g("lyric_scene_per1000"), g("lyric_object_per1000")
    ly = le + 0.6 * ls + 0.5 * lo
    if ly >= 5.0:
        lyr, lbase = "高·直抒/意象密集", f"抒情显性 {le} + 场景 {ls} + 器物 {lo}/千字"
    elif ly >= 2.0:
        lyr, lbase = "中·情景点染", f"抒情显性 {le} + 场景 {ls} + 器物 {lo}/千字"
    else:
        lyr, lbase = "低·动作信息优先", f"抒情合计 {ly:.2f}/千字"
    # 可靠叙述度
    a3 = ((auto or {}).get("A3") or {}).get("value") or ""
    if first >= 3 or inner >= 4:
        rel, rlbase = "可靠限知", f"第一人称 {first}/千字、内心 {inner}/千字"
    elif omni >= 2:
        rel, rlbase = "可靠全知", f"多头视角标记 {omni} 处"
    else:
        rel, rlbase = (a3 or "有限视角"), "默认候选，需人工确认"
    return {
        "register": {"label": reg, "basis": rbase, "target": tgt.get("register", "")},
        "narrative_complexity": {"label": cplx, "basis": cbase, "target": tgt.get("narrative_complexity", "")},
        "humor": {"label": hum, "basis": hbase, "target": tgt.get("humor", "")},
        "lyric_density": {"label": lyr, "basis": lbase, "target": tgt.get("lyric_density", "")},
        "reliability": {"label": rel, "basis": rlbase, "target": tgt.get("reliability", "")},
    }


def build_single(pd_info: Dict[str, Any], chapters_spec: str, manual: Optional[Dict[str, Any]],
                 policy: Dict[str, Any], warnings: List[str], label: Optional[str] = None) -> Dict[str, Any]:
    lbl = (label or pd_info["label"] or "").strip()
    rows, nos, ws = _read_chapters(pd_info, chapters_spec)
    warnings.extend(ws)
    chapter_items: List[Dict[str, Any]] = []
    for r in rows:
        text = str(r.get("text") or "")
        ch_no = int(r.get("chapter_no") or 0)
        m = analyze_chapter(text, policy)
        chapter_items.append({"chapter_no": ch_no, "title": str(r.get("title") or ""), "metrics": m})
    feature = aggregate_features(chapter_items)
    # 保存叙述正文供少量规则使用（不写入输出）
    narration_text = "\n".join(DIALOGUE_RE.sub("", str(r.get("text") or "")) for r in rows)
    feature["_narration"] = narration_text
    auto = auto_dimensions(feature, policy)
    # P1：题材上下文（风格轴目标倾向 + 词包 learned 覆盖）；缺包/未识别题材时用空目标，不阻断
    genre_ctx: Dict[str, Any] = {"genre": "", "genre_name": "", "target_axes": {}, "source": "default"}
    pack_axes: Dict[str, Any] = {}
    try:
        import genre_profile as _gp
        ctx = _gp.narrator_axes(pd_info.get("project_dir") or pd_info.get("deep_dive") or "")
        genre_ctx = dict(ctx)
        if ctx.get("genre"):
            pack = _gp.load_pack(ctx["genre"])
            pack_axes = dict(pack.get("style_axes") or {})
            genre_ctx["target_axes"] = {**dict(ctx.get("target_axes") or {}), **pack_axes}
            genre_ctx["pack_learned_applied"] = int(pack.get("learned_applied") or 0)
    except Exception:
        pass
    style_axes = compute_style_axes(feature, auto, genre_ctx.get("target_axes") or {})
    dims: Dict[str, Any] = {}
    for d in _dims(policy):
        did = d["id"]
        a = auto.get(did) or {}
        if d.get("multi"):
            dims[did] = {
                "name": d["name"], "group": d["group"], "group_name": d["group_name"], "icon": d.get("icon", ""),
                "main": a.get("main", ""), "aux": a.get("aux") or [],
                "auto_main": True, "auto_aux": True, "source": "auto",
                "confidence": a.get("confidence", 0.35), "basis": a.get("basis", ""), "evidence": a.get("evidence", ""),
                "auto_candidate": {"main": a.get("main", ""), "aux": a.get("aux") or []}, "note": "",
            }
        else:
            entry = {
                "name": d["name"], "group": d["group"], "group_name": d["group_name"], "icon": d.get("icon", ""),
                "value": a.get("value", ""), "auto": True, "source": "auto",
                "confidence": a.get("confidence", 0.35), "basis": a.get("basis", ""), "evidence": a.get("evidence", ""),
                "auto_candidate": a.get("value", ""), "note": "",
            }
            if d.get("scale") == "0-5":
                entry["score"] = a.get("score")
            dims[did] = entry
    profile: Dict[str, Any] = {
        "schema": SCHEMA,
        "version": VERSION,
        "tool": "narrator_profile.py",
        "skill_version": "3.27.0",
        "generated_at": _now(),
        "label": lbl,
        "project_dir": pd_info.get("project_dir", ""),
        "deep_dive": pd_info.get("deep_dive", ""),
        "source_name": Path(pd_info["source"]).name if pd_info.get("source") else "",
        "sample": {
            "chapters": nos,
            "chapter_titles": [c["title"] for c in chapter_items],
            "chars": sum(c["metrics"]["chars"] for c in chapter_items),
            "origin_verified": bool(rows),
            "proxy_note": "自动档位仅按通用词表与抽样章节的代理信号给出，必须人工读样章复核；短引 ≤30 字。",
        },
        "dimensions": dims,
        "style_axes": style_axes,
        "genre_profile": genre_ctx,
        "heat": {
            "scale": policy.get("heat_scale"),
            "scores": feature.get("heat_scores") or [],
            "mean": feature.get("heat_mean") or 0.0,
            "std": feature.get("heat_std") or 0.0,
            "range": feature.get("heat_range") or 0,
            "source": "auto",
            "note": "自动代理：显性情绪词 + 叹号/问句；人工可用 heat_scores 覆盖（0–5，建议 3 章高潮段）",
        },
        "chapter_signals": [
            {"chapter_no": c["chapter_no"], "title": c["title"], "chars": c["metrics"]["chars"],
             "dialogue_ratio": c["metrics"]["dialogue_ratio"], "heat_estimate": c["metrics"]["heat_estimate"],
             "inner_per1000": c["metrics"]["inner_per1000"], "narrator_marker_per1000": c["metrics"]["narrator_marker_per1000"],
             "emotion_per1000": c["metrics"]["emotion_per1000"]}
            for c in chapter_items
        ],
        "fixed_assets": [],
        "notes": "",
        "manual": {"used": False, "overrides": {}},
    }
    if manual:
        mn = normalize_manual(manual)
        profile["manual"] = {"used": True, "overrides": mn}
        _apply_manual_to_profile(profile, mn, policy, warnings, lbl)
    profile["taboos"] = _check_taboos(profile, policy)
    if profile["heat"]["range"] > 2 and not any("煽情度抽样波动" in w for w in warnings):
        warnings.append(f"{lbl}：煽情度抽样波动 {profile['heat']['range']} 档（{profile['heat']['scores']}），超过 ±1 档稳定线，先检查口径/场景差异")
    profile["warnings"] = warnings
    return profile


def _compare_profiles(target: Dict[str, Any], old: Dict[str, Any], policy: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for d in _dims(policy):
        did = d["id"]
        tv = _dim_value(target, did, d)
        ov = _dim_value(old, did, d)
        same = tv == ov
        rows.append({"id": did, "name": d["name"], "icon": d.get("icon", ""), "group": d["group"],
                     "group_name": d["group_name"], "target": tv, "old": ov, "same": same})
    return rows


def build_report(target: str, old: str = "", chapters_spec: str = "", old_chapters: str = "",
                 out: Optional[str] = None, manual_path: Optional[str] = None,
                 labels: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    policy = _policy()
    labels = labels or {}
    tinfo = _resolve_project(target)
    out_dir = Path(out).expanduser().resolve() if out else (Path(tinfo["deep_dive"]) / "narrator-profile")
    if not manual_path:
        auto_mp = out_dir / "narrator-profile-manual.json"
        if auto_mp.is_file():
            manual_path = str(auto_mp)
    manual: Optional[Dict[str, Any]] = None
    if manual_path:
        mp = Path(manual_path).expanduser().resolve()
        if not mp.is_file():
            raise NarratorError(f"找不到人工覆盖文件：{mp}")
        manual = _load_json(mp, None)
        if not isinstance(manual, dict):
            raise NarratorError(f"人工覆盖文件不是合法 JSON 对象：{mp}")

    warnings: List[str] = []
    target_profile = build_single(tinfo, chapters_spec, manual, policy, warnings, labels.get("target"))
    old_profile: Optional[Dict[str, Any]] = None
    diffs: List[Dict[str, Any]] = []
    if old:
        oinfo = _resolve_project(old)
        old_profile = build_single(oinfo, old_chapters or chapters_spec, manual, policy, warnings, labels.get("old"))
        diffs = _compare_profiles(target_profile, old_profile, policy)

    rep: Dict[str, Any] = {
        "schema": SCHEMA,
        "version": VERSION,
        "tool": "narrator_profile.py",
        "skill_version": "3.27.0",
        "generated_at": _now(),
        "target": target_profile,
        "old": old_profile,
        "compare": {
            "enabled": bool(old_profile),
            "diff_count": sum(1 for x in diffs if not x["same"]),
            "same_count": sum(1 for x in diffs if x["same"]),
            "rows": diffs,
            "note": "14 维逐项对照；相同项只说明自动/人工档位相同，仍需结合原文取证判断。",
        },
        "warnings": warnings,
        "output_dir": str(out_dir),
        "manual": {"path": str(Path(manual_path).expanduser().resolve()) if manual_path else ""},
    }
    return rep


def _render_md(rep: Dict[str, Any]) -> str:
    L: List[str] = []
    t = rep["target"]
    L.append(f"# 叙述者态度规格卡 · {t['label']}")
    L.append("")
    L.append(f"> narrator_profile.py v{rep['version']}（Skill v{rep['skill_version']}） · {rep['generated_at']}（北京时间）")
    L.append(f"> 抽样章节：{t['sample']['chapters']}（{t['sample']['chars']} 字）｜ 原文可读：{'是' if t['sample']['origin_verified'] else '否'}")
    L.append("")
    L.append("## 结论速览")
    L.append("")
    L.append(f"- 人工覆盖：{'是' if t['manual']['used'] else '否（当前全是自动候选，需人工复核后再定稿）'}")
    heat = t["heat"]
    L.append(f"- 煽情度（0–5）：均值 {heat['mean']}｜抽样 {heat['scores']}｜波动 {heat['range']} 档")
    if t.get("taboos"):
        for x in t["taboos"]:
            L.append(f"- ⚠️ 组合禁忌：**{x['title']}** — {x['desc']}")
    else:
        L.append("- 组合禁忌：暂未命中")
    if rep["compare"]["enabled"]:
        L.append(f"- 与旧作对照：{rep['compare']['diff_count']} 项不同 / {rep['compare']['same_count']} 项相同")
    if rep["warnings"]:
        L.append("- 提醒：" + "；".join(rep["warnings"][:8]))
    L.append("")
    axes = t.get("style_axes") or {}
    if axes:
        gp = t.get("genre_profile") or {}
        L.append("## 五风格轴标签（自动候选 × 题材目标倾向）")
        L.append("")
        if gp.get("genre"):
            L.append(f"> 目标题材：**{gp.get('genre_name')}**（{gp.get('genre')}）｜ 来源：{gp.get('source')} ｜ learned 应用 {gp.get('pack_learned_applied', 0)} 条")
            L.append("")
        L.append("| 风格轴 | 本书候选 | 依据 | 题材目标倾向 |")
        L.append("|---|---|---|---|")
        for k, label in (("register", "语体"), ("narrative_complexity", "叙事复杂度"), ("humor", "幽默机制"), ("lyric_density", "抒情密度"), ("reliability", "可靠叙述度")):
            a = axes.get(k) or {}
            L.append(f"| {label} | {a.get('label', '—')} | {a.get('basis', '—')} | {a.get('target') or '—'} |")
        L.append("")
    if rep["compare"]["enabled"]:
        L.append("## 14 维对照表（目标 vs 旧作）")
        L.append("")
        L.append("| 组 | 维度 | 目标风格 | 旧作 | 差异 |")
        L.append("|---|---|---|---|---|")
        for r in rep["compare"]["rows"]:
            L.append(f"| {r['group']} {r['group_name']} | {r['icon']} {r['name']} | {r['target'] or '—'} | {r['old'] or '—'} | {'—' if r['same'] else '不同'} |")
        L.append("")
    L.append("## 14 维规格卡明细")
    L.append("")
    for g in ("A", "B", "C"):
        rows = [d for d in t["dimensions"].values() if d["group"] == g]
        if not rows:
            continue
        gname = rows[0]["group_name"]
        L.append(f"### {g} 组 · {gname}")
        L.append("")
        L.append("| 维度 | 档位 | 来源 | 置信 | 依据 / 原文短证 |")
        L.append("|---|---|---|---|---|")
        for d in rows:
            if "main" in d:
                val = d["main"] + (" + " + "/".join(d.get("aux") or []) if d.get("aux") else "")
            else:
                val = d.get("value") or "—"
            src = "人工" if d.get("source") == "manual" else "自动候选"
            basis = (d.get("basis") or "").replace("|", "/")
            ev = (d.get("evidence") or "").replace("|", "/")
            L.append(f"| {d['icon']} {d['name']} | {val} | {src} | {d.get('confidence', '—')} | {basis}{('；“' + ev + '”') if ev else ''} |")
        L.append("")
    L.append("## 煽情度标尺（0–5）")
    L.append("")
    for x in (rep["target"].get("heat", {}).get("scale") or {}).get("labels") or []:
        L.append(f"- **{x['score']} {x['name']}**：{x['desc']}")
    L.append("")
    L.append(f"> {((rep['target'].get('heat') or {}).get('scale') or {}).get('stability_note', '')}")
    L.append("")
    if t.get("fixed_assets"):
        L.append("## 固定资产保护（单书层，不进通用规则）")
        L.append("")
        for x in t["fixed_assets"]:
            L.append(f"- {x.get('dimension', '—')}｜{x.get('item', '')}：{x.get('note', '')}")
        L.append("")
    L.append("## 组合禁忌清单（4 条）")
    L.append("")
    for x in t.get("taboos") or []:
        L.append(f"- 🚫 **{x['title']}**：{x['desc']}")
    if not t.get("taboos"):
        L.append("- 当前档位组合未命中禁忌。")
    L.append("")
    return "\n".join(L)


def _render_html(rep: Dict[str, Any]) -> str:
    t = rep["target"]
    comp = rep["compare"]
    def val_of(d: Dict[str, Any]) -> str:
        if "main" in d:
            return d["main"] + (" + " + "/".join(d.get("aux") or []) if d.get("aux") else "")
        return str(d.get("value") or "—")
    dim_cards: List[str] = []
    for did, d in t["dimensions"].items():
        roww = next((r for r in comp["rows"] if r["id"] == did), None)
        old_val = roww["old"] if roww else None
        diff_cls = ""
        if comp["enabled"] and roww:
            diff_cls = " diff" if not roww["same"] else " same"
        src = "人工定稿" if d.get("source") == "manual" else "自动候选"
        ev = _esc(d.get("evidence") or "")
        basis = _esc(d.get("basis") or d.get("note") or "")
        score_pill = ""
        if "score" in d and d.get("score") is not None:
            score_pill = f"<span class='pill score'>0–5：{_esc(d['score'])}</span>"
        compare_html = ""
        if comp["enabled"]:
            compare_html = (
                f"<div class='compare'><div><span class='lbl'>目标风格</span><b>{_esc(val_of(d))}</b></div>"
                f"<div><span class='lbl'>旧作</span><b>{_esc(old_val or '—')}</b></div>"
                f"<div class='mark'>{'🔁 不同' if roww and not roww['same'] else '✅ 相同'}</div></div>"
            )
        dim_cards.append(
            f"<article class='dim{_esc(diff_cls)}' data-group='{_esc(d['group'])}' data-src='{'manual' if d.get('source')=='manual' else 'auto'}' data-diff='{1 if (comp['enabled'] and roww and not roww['same']) else 0}'>"
            f"<div class='dhead'><span class='ico'>{_esc(d.get('icon'))}</span><div><span class='did'>{_esc(did)}</span><h3>{_esc(d['name'])}</h3></div>"
            f"<span class='pill src'>{_esc(src)}</span>{score_pill}</div>"
            f"{compare_html}"
            f"<p class='basis'>{basis}</p>"
            + (f"<details><summary>原文短证（≤30字）</summary><blockquote>“{ev}”</blockquote></details>" if ev else "")
            + "</article>"
        )
    groups_html = []
    for g in ("A", "B", "C"):
        if any(x.startswith(f"data-group='{g}'") for x in dim_cards):
            nm = {"A": "A 组 · 位置与声音", "B": "B 组 · 态度与温度", "C": "C 组 · 处理手法"}[g]
            groups_html.append(f"<h2>{nm}</h2><div class='dimgrid'>" + "".join(c for c in dim_cards if f"data-group='{g}'" in c) + "</div>")
    compare_table = ""
    if comp["enabled"]:
        trs = []
        for r in comp["rows"]:
            trs.append(
                f"<tr class='{'diffrow' if not r['same'] else ''}'><td>{_esc(r['group'])} {_esc(r['group_name'])}</td>"
                f"<td>{_esc(r['icon'])} {_esc(r['name'])}</td><td>{_esc(r['target'] or '—')}</td>"
                f"<td>{_esc(r['old'] or '—')}</td><td>{'🔁 不同' if not r['same'] else '✅ 相同'}</td></tr>"
            )
        compare_table = (
            "<section class='panel'><h2>🔁 14 维对照表（目标 vs 旧作）</h2>"
            "<div class='tablewrap'><table><thead><tr><th>组</th><th>维度</th><th>目标风格</th><th>旧作</th><th>差异</th></tr></thead>"
            f"<tbody>{''.join(trs)}</tbody></table></div></section>"
        )
    heat = t["heat"]
    scale_labels = "".join(
        f"<div class='hcell'><b>{_esc(x['score'])}</b><span>{_esc(x['name'])}</span><small>{_esc(x['desc'])}</small></div>"
        for x in (heat.get("scale") or {}).get("labels") or []
    )
    heat_detail = "".join(
        f"<li>第 {_esc(c['chapter_no'])} 章：{_esc(c['title'])}｜煽情度代理 <b>{_esc(c['heat_estimate'])}</b>/5｜对白 {float(c.get('dialogue_ratio') or 0)*100:.0f}%｜情绪词 {_esc(c.get('emotion_per1000'))}/千字</li>"
        for c in t.get("chapter_signals") or []
    )
    taboo_html = "".join(
        f"<div class='taboo'><b>🚫 {_esc(x['title'])}</b><p>{_esc(x['desc'])}</p></div>" for x in (t.get("taboos") or [])
    ) or "<div class='okbox'>✅ 当前档位组合未命中 4 条组合禁忌。</div>"
    warn_html = ""
    if rep["warnings"]:
        warn_html = "<div class='warnbox'><b>⚠️ 提醒</b><ul>" + "".join(f"<li>{_esc(w)}</li>" for w in rep["warnings"]) + "</ul></div>"
    fixed_html = ""
    if t.get("fixed_assets"):
        fixed_html = "<section class='panel'><h2>🛡️ 固定资产保护（单书层）</h2><ul>" + "".join(
            f"<li><b>{_esc(x.get('dimension', '—'))}</b>｜{_esc(x.get('item', ''))}：{_esc(x.get('note', ''))}</li>" for x in t["fixed_assets"]
        ) + "</ul></section>"
    axes_html = ""
    if t.get("style_axes"):
        gp = t.get("genre_profile") or {}
        ax_rows = "".join(
            f"<tr><td>{label}</td><td><b>{_esc((t['style_axes'].get(k) or {}).get('label', '—'))}</b></td>"
            f"<td>{_esc((t['style_axes'].get(k) or {}).get('basis', '—'))}</td><td>{_esc((t['style_axes'].get(k) or {}).get('target', '') or '—')}</td></tr>"
            for k, label in (("register", "语体"), ("narrative_complexity", "叙事复杂度"), ("humor", "幽默机制"), ("lyric_density", "抒情密度"), ("reliability", "可靠叙述度")))
        axes_html = ("<section class='panel'><h2>🎨 五风格轴标签（自动候选 × 题材目标倾向）</h2>"
                     f"<p style='font-size:12.5px;color:#6b7280'>目标题材：{_esc(gp.get('genre_name') or '未识别')}（{_esc(gp.get('genre') or '—')}）｜ learned 应用 {int(gp.get('pack_learned_applied') or 0)} 条</p>"
                     f"<div class='tablewrap'><table><thead><tr><th>风格轴</th><th>本书候选</th><th>依据</th><th>题材目标倾向</th></tr></thead><tbody>{ax_rows}</tbody></table></div></section>")
    tmpl = template(_policy())
    tmpl_json = json.dumps(tmpl, ensure_ascii=False, indent=2).replace("</", "<\\/")
    stats = []
    stats.append(f"<div class='stat'><b>{len(t['dimensions'])}</b><span>可勾选维度</span></div>")
    stats.append(f"<div class='stat'><b>{'人工' if t['manual']['used'] else '自动候选'}</b><span>当前定稿来源</span></div>")
    stats.append(f"<div class='stat'><b>{heat.get('mean', 0)}</b><span>煽情度均值 / 5</span></div>")
    stats.append(f"<div class='stat'><b>{comp['diff_count'] if comp['enabled'] else '—'}</b><span>与旧作不同项</span></div>")
    colors = {"A": "#2c5f8a", "B": "#a16207", "C": "#7c3aed"}
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>叙述者态度规格卡 · {_esc(t['label'])}</title>
<style>
:root{{--ink:#1f2933;--muted:#6b7280;--line:#d9d2c3;--paper:#f6f2e8;--card:#fffdf8;--accent:#5b3a24;--gold:#a87932;--ok:#1f7a4d;--warn:#b45309;--bad:#b91c1c}}
*{{box-sizing:border-box}}body{{margin:0;background:linear-gradient(180deg,#f8f3e9,#efe7d8);color:var(--ink);font-family:"Noto Sans SC","PingFang SC","Microsoft YaHei",system-ui,sans-serif;line-height:1.7}}
.wrap{{max-width:1180px;margin:0 auto;padding:22px 16px 64px}}header{{background:linear-gradient(135deg,#1f2a30,#3f5560 55%,#7d6a4e);color:#fff8e8;border-radius:20px;padding:26px;box-shadow:0 14px 34px rgba(30,40,45,.22);position:relative;overflow:hidden}}header:after{{content:"🎙️";position:absolute;right:24px;top:12px;font-size:76px;opacity:.13}}header h1{{margin:0 0 8px;font-size:27px}}header p{{margin:3px 0;font-size:13px;color:#e7e0d0}}
.stats{{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin:14px 0}}.stat{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px 14px}}.stat b{{display:block;font-size:21px;color:var(--accent)}}.stat span{{font-size:12px;color:var(--muted)}}
.panel{{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:18px;margin:14px 0;box-shadow:0 4px 14px rgba(90,60,25,.05)}}
h2{{margin:16px 0 10px;font-size:18px;color:#4b2f1c;border-left:5px solid var(--gold);padding-left:10px}}.dimgrid{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}}
.dim{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px 14px;border-left:5px solid #c9bca6}}.dim.diff{{border-left-color:#c2410c;background:#fffaf0}}.dim.same{{opacity:.88}}
.dhead{{display:flex;align-items:center;gap:8px;flex-wrap:wrap}}.dhead .ico{{font-size:20px}}.dhead .did{{font-size:11px;color:var(--muted);font-weight:700}}.dhead h3{{margin:0;font-size:15.5px}}.dhead .pill{{margin-left:auto}}
.pill{{font-size:11px;border-radius:999px;padding:2px 8px;background:#efe7d8;color:#5b4634}}.pill.score{{background:#fff0d6;color:#92400e}}.pill.src{{background:#e8f2f8;color:#1e5481}}
.compare{{display:grid;grid-template-columns:1fr 1fr auto;gap:6px;margin:8px 0;font-size:12.5px}}.compare>div{{background:#f8f4ec;border-radius:8px;padding:5px 8px}}.compare .lbl{{display:block;font-size:10.5px;color:var(--muted)}}.compare .mark{{align-self:center;font-weight:700;color:#9a4a05}}
.basis{{font-size:12.5px;color:#5b4a3d;margin:5px 0}}blockquote{{margin:6px 0;padding:6px 10px;border-left:3px solid #c9a36a;background:#fbf5e9;font-size:12.5px}}details summary{{cursor:pointer;font-size:12px;color:var(--accent)}}
.hbar{{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:6px;margin:10px 0}}.hcell{{background:#fbf7ee;border:1px solid var(--line);border-radius:10px;text-align:center;padding:8px 4px}}.hcell b{{display:block;font-size:20px;color:#9a4a05}}.hcell span{{font-size:12px;font-weight:700}}.hcell small{{display:block;color:var(--muted);font-size:10.5px}}
.taboo{{background:#fff7e8;border:1px solid #f0c78a;border-left:5px solid #d97706;border-radius:10px;padding:9px 12px;margin:8px 0}}.okbox{{background:#eef8f1;border:1px solid #a8d8b9;border-radius:10px;padding:9px 12px;color:#185c3a}}
.warnbox{{background:#fff7e8;border:1px solid #f0c78a;border-left:5px solid #d97706;border-radius:10px;padding:10px 12px;font-size:13px;margin:10px 0}}.warnbox ul{{margin:6px 0 0;padding-left:18px}}
.toolbar{{display:flex;flex-wrap:wrap;gap:7px;align-items:center;margin:10px 0}}.fbtn{{border:1px solid var(--line);background:#fff;border-radius:999px;padding:5px 11px;font-size:12.5px;cursor:pointer}}.fbtn.on{{background:#5b3a24;color:#fff}}
.tablewrap{{overflow-x:auto}}table{{width:100%;border-collapse:collapse;font-size:12.5px}}th,td{{padding:7px 8px;border-bottom:1px solid #eadfce;text-align:left;vertical-align:top}}th{{background:#f3eadb;color:#4b2f1c}}tr.diffrow td{{background:#fff7eb}}
.copybtn{{background:#e7b56b;color:#2b1b0e;border:0;border-radius:9px;padding:7px 12px;font-weight:800;cursor:pointer;font-size:12.5px}}
@media(max-width:780px){{.dimgrid{{grid-template-columns:1fr}}.stats{{grid-template-columns:repeat(2,1fr)}}.hbar{{grid-template-columns:repeat(3,1fr)}}}}
</style></head><body><div class="wrap">
<header><h1>🎙️ 叙述者态度 · 14 维文风规格卡</h1><p>项目：{_esc(t['label'])} ｜ 抽样：{_esc('、'.join(str(x) for x in t['sample']['chapters']))} 章（{t['sample']['chars']} 字）｜ 原文可读：{'✅ 是' if t['sample']['origin_verified'] else '⚠️ 否'}</p><p>narrator_profile.py v{_esc(rep['version'])} · Skill v{_esc(rep['skill_version'])} · {_esc(rep['generated_at'])}（北京时间）</p></header>
<div class="stats">{''.join(stats)}</div>{warn_html}
<section class="panel"><h2>🌡️ 煽情度标尺与抽样</h2><div class="hbar">{scale_labels}</div>
<p>均值 <b>{heat.get('mean')}</b>｜抽样 {heat.get('scores')}｜波动 <b>{heat.get('range')}</b> 档（±1 档稳定线，来源：{'人工' if heat.get('source') == 'manual' else '自动代理'}）</p>
<details><summary>展开逐章煽情度代理</summary><ul>{heat_detail}</ul></details></section>
{compare_table}
{axes_html}<section class="panel"><h2>🧭 14 维规格卡</h2>
<p style="font-size:12.5px;color:#6b7280">自动层只给候选档位 + 原文短证，必须读样章复核；在 <code>narrator-profile-manual.json</code> 里勾选后重跑即可定稿。</p>
<div class="toolbar"><button class="fbtn on" data-f="all">全部</button><button class="fbtn" data-f="diff">只看与旧作不同</button><button class="fbtn" data-f="auto">只看自动候选</button><button class="fbtn" data-f="manual">只看人工定稿</button><button class="copybtn" id="copyTmpl" style="margin-left:auto">📋 复制人工覆盖模板</button></div>
{''.join(groups_html)}</section>
<section class="panel"><h2>🚫 组合禁忌检查</h2>{taboo_html}</section>{fixed_html}
<section class="panel"><h2>📝 人工覆盖模板</h2><p style="font-size:12.5px;color:#6b7280">保存为 <code>narrator-profile-manual.json</code> 放输出目录即可自动生效；只填要定稿的维度，留空保留自动候选。</p><textarea id="tmplBox" style="width:100%;height:150px;font-family:monospace;font-size:12px;border:1px solid #d9d2c3;border-radius:10px;padding:8px">{_esc(tmpl_json)}</textarea></section>
<footer style="text-align:center;color:#8a7d6b;font-size:12px;margin-top:20px">叙述者态度 · 文风规格卡 v1.0 ｜ 单书层固定资产（角色方言/口音）不写进通用策略</footer>
</div><script>
const btns=[...document.querySelectorAll('.fbtn')];const dims=[...document.querySelectorAll('.dim')];const groups=[...document.querySelectorAll('.dimgrid')];
btns.forEach(b=>b.addEventListener('click',()=>{{btns.forEach(x=>x.classList.remove('on'));b.classList.add('on');const f=b.dataset.f;dims.forEach(d=>{{let ok=f==='all'||(f==='diff'&&d.dataset.diff==='1')||(f==='auto'&&d.dataset.src==='auto')||(f==='manual'&&d.dataset.src==='manual');d.style.display=ok?'':'none';}});groups.forEach(g=>{{g.style.display=[...g.children].some(c=>c.style.display!=='none')?'grid':'none';}});}}));
const cb=document.getElementById('copyTmpl');const tb=document.getElementById('tmplBox');if(cb&&tb){{cb.addEventListener('click',async()=>{{try{{await navigator.clipboard.writeText(tb.value);cb.textContent='✅ 已复制';setTimeout(()=>cb.textContent='📋 复制人工覆盖模板',1500);}}catch(e){{tb.select();document.execCommand('copy');cb.textContent='✅ 已复制';}}}});}}
</script></body></html>"""


def _print_summary(rep: Dict[str, Any], as_json: bool = False) -> None:
    t = rep["target"]
    if as_json:
        print(json.dumps({
            "target": t["label"], "sample": t["sample"], "dimensions": t["dimensions"],
            "heat": t["heat"], "taboos": t["taboos"], "compare": {k: v for k, v in rep["compare"].items() if k != "rows"},
            "warnings": rep["warnings"], "output_dir": rep["output_dir"],
        }, ensure_ascii=False, indent=2))
        return
    print(f"叙述者态度规格卡：{t['label']}（抽样 {t['sample']['chapters']}，{t['sample']['chars']} 字）")
    for did, d in t["dimensions"].items():
        val = (d.get("main", "") + (" + " + "/".join(d.get("aux") or []) if d.get("aux") else "")) if "main" in d else d.get("value", "")
        print(f"  {did} {d['name']}：{val}（{'人工' if d.get('source') == 'manual' else '自动候选'}，置信 {d.get('confidence')}）")
    print(f"煽情度：均值 {t['heat']['mean']}，抽样 {t['heat']['scores']}，波动 {t['heat']['range']} 档")
    if rep["compare"]["enabled"]:
        print(f"与旧作对照：{rep['compare']['diff_count']} 项不同 / {rep['compare']['same_count']} 项相同")
    if t.get("taboos"):
        print("组合禁忌：" + "；".join(x["title"] for x in t["taboos"]))
    for w in rep["warnings"][:8]:
        print("提醒：" + w)
    print("输出：" + str(Path(rep["output_dir"]) / "narrator-profile.html"))


def cmd_template(args: argparse.Namespace) -> int:
    text = json.dumps(template(_policy()), ensure_ascii=False, indent=2)
    if args.out:
        out = Path(args.out).expanduser().resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        print(f"人工覆盖模板：{out}")
    else:
        print(text)
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    rep = build_report(
        args.target, old=args.old, chapters_spec=args.chapters, old_chapters=args.old_chapters,
        out=args.out, manual_path=args.manual,
        labels={"target": args.label, "old": args.old_label},
    )
    out_dir = Path(rep["output_dir"])
    if not args.no_write:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "narrator-profile.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
        (out_dir / "narrator-profile.md").write_text(_render_md(rep), encoding="utf-8")
        (out_dir / "narrator-profile.html").write_text(_render_html(rep), encoding="utf-8")
        (out_dir / "narrator-profile-manual.template.json").write_text(json.dumps(template(_policy()), ensure_ascii=False, indent=2), encoding="utf-8")
        try:
            deep = Path(rep["target"]["deep_dive"])
            if out_dir.parent == deep or deep in out_dir.parents:
                import entity_index as ei
                ei.write_entity_index(deep)
        except Exception as e:
            print(f"提醒：刷新项目总入口失败（不影响规格卡）：{e}", file=sys.stderr)
    _print_summary(rep, args.json)
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="narrator_profile.py", description="叙述者态度 · 14 维文风规格卡（自动候选 + 人工勾选 + 组合禁忌）")
    ap.add_argument("--version", action="version", version=f"narrator_profile.py {VERSION}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    pt = sub.add_parser("template", help="输出人工覆盖 JSON 模板")
    pt.add_argument("--out", default="", help="模板输出路径（不给则打印终端）")
    pt.set_defaults(func=cmd_template)
    pb = sub.add_parser("build", help="生成叙述者态度规格卡（可带 --old 生成 14 维对照）")
    pb.add_argument("target", help="项目目录或 deep-dive")
    pb.add_argument("--old", default="", help="旧作项目目录或 deep-dive（可选，用于 14 维对照）")
    pb.add_argument("--chapters", default="", help="目标抽样章节，如 1-3 或 1,2,3；默认开篇+中段+80%处")
    pb.add_argument("--old-chapters", default="", help="旧作抽样章节；默认同目标规则")
    pb.add_argument("--out", default="", help="输出目录（默认 <目标>/deep-dive/narrator-profile）")
    pb.add_argument("--manual", default="", help="人工覆盖 JSON（也可自动用 <out>/narrator-profile-manual.json）")
    pb.add_argument("--label", default="", help="目标显示名")
    pb.add_argument("--old-label", default="", help="旧作显示名")
    pb.add_argument("--json", action="store_true", help="终端输出 JSON 摘要")
    pb.add_argument("--no-write", action="store_true", help="只计算不写文件")
    pb.set_defaults(func=cmd_build)
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
