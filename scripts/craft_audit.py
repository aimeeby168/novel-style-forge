#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
craft_audit.py — 写作工艺拆解（v2.9）

功能：
  scan  全书扫描“爽点六步活塞 / 金手指三层 / 仇恨供应链 / 爽点货币轮转 /
        关键词首现锚点 / 章节施工蓝图”，输出 JSON + MD + HTML + 一页版 + 人工卡模板。

边界：
  - 自动层全部是关键词/位置线索，不是文学定论；所有命中都带 chapter/evidence。
  - 六步、金手指分层、仇恨供应链、货币轮转、蓝图都是“可复核假设”，必须回原文或人工卡确认。
  - 人工卡可选；--strict 要求至少有 1 张有效人工卡且无坏卡。
"""
from __future__ import annotations

import argparse
import datetime as _dt
import html as html_lib
import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import book_scan as bs
import style_thresholds as sth
import config_loader as cfg

VERSION = "3.6"
DISCLAIMER = (
    "写作工艺自动层基于关键词、章节位置与句式线索：六步活塞、金手指分层、仇恨供应链、货币轮转与关键词锚点"
    "都只提示“可能在这里”，不是文学定论，也不代表全书质量。请回原文复核并用人工卡确认；"
    "章节蓝图是迁移模板，不是从本书自动证明的规律。"
)

_CRT = cfg.load_asset("craft-taxonomy.json", {}) or {}

STEP_ORDER = list(_CRT.get("step_order") or [])
STEP_DEF: Dict[str, str] = dict(_CRT.get("step_def") or {})
STEP_CUES: Dict[str, List[str]] = dict(_CRT.get("step_cues") or {})
GOLD_GROUPS: Dict[str, List[str]] = dict(_CRT.get("gold_groups") or {})
GOLDEN_OBJECTS = list(_CRT.get("golden_objects") or [])
HATE_CUES = list(_CRT.get("hate_cues") or [])
HATE_TYPES: Dict[str, List[str]] = dict(_CRT.get("hate_types") or {})
CURRENCIES: Dict[str, List[str]] = dict(_CRT.get("currencies") or {})
BLUEPRINT_STAGES = list(_CRT.get("blueprint_stages") or [])
FIVE_QUESTIONS = list(_CRT.get("five_questions") or [])
CRITIQUE_DEFAULT = dict(_CRT.get("critique_default") or {})
CARD_TEMPLATE = {
    "title": "人工复核卡（示例：按实际书填写）",
    "structure_formula": {"driver": "换地图升级机/单一悬念/群像编年？", "emotional_axis": "全书第一条伤口+终章是否回应",
                          "opening_promise": "黄金三章立恨→给望→兑现", "ending_echo": "首尾呼应的具体动作"},
    "pleasure_loop": {"cycle_name": "六步活塞", "info_gap_notes": "读者知道什么、对手不知道什么",
                      "steps": [{"step": "压", "chapter": 1, "example": "≤30字原文证据", "note": "为什么有效"}]},
    "golden_finger": {"ability_layer": "", "economy_layer": "", "identity_layer": ""},
    "hate_supply": {"tiering": "反派按境界/身份如何分层", "humiliation": "羞辱台词如何顶格", "private_stake": "公仇之外绑了什么私恨"},
    "currencies": [{"phase": "第1段", "dominant": "战力/境界", "evidence": "≤30字"}],
    "chapter_blueprint": {"label": "本书节奏", "stages": BLUEPRINT_STAGES, "five_questions": FIVE_QUESTIONS},
    "critique": CRITIQUE_DEFAULT,
    "evidence": [{"chapter": 1, "quote": "≤30字", "point": "说明"}],
    "do_not_copy": ["不能拿的原句/比喻/人物关系/情节序列"],
}
CARD_PROMPT = """# 写作工艺人工复核卡提示词（craft）

请先读 `craft-map.md` / `craft-map.html` 与对应原文，再填 `craft-card.template.json`，写到：
`<deep-dive>/craft/cards/<名称>.json` 或 `<deep-dive>/craft/cards.json`（`{"cards":[...]}`）。

必填：
1. `title`。
2. `pleasure_loop.steps`：六步各自是否真的出现；每步给 chapter + ≤30字证据 + 一句作用说明；没出现就留空/说明。
3. `golden_finger`：能力层/经济层/身世层分别是什么；没有就写“未检出/弱”。
4. `hate_supply`：反派如何分层、羞辱台词、私仇绑定；至少 1 条原文证据。
5. `critique`：`learn` / `avoid` / `redline` 各 3 条以上；红线必须保留。
6. `chapter_blueprint`：本书实际节奏与通用蓝图的差异。

规则：没读原文不许编；自动命中只是线索；引用 ≤30 字；不复制大段原文；不写作者现实人格/私生活。
完成后复跑：
`python -X utf8 scripts/deep_dive.py craft scan "<源>" --book-map "<book-map.json>" --out "<deep-dive>" --cards "<deep-dive>/craft/cards.json" --strict`
"""


def _now() -> str:
    return _dt.datetime.now().astimezone().isoformat(timespec="seconds")


def _trim(text: str, n: int = 80) -> str:
    s = re.sub(r"\s+", " ", (text or "")).strip()
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def _esc(text: Any) -> str:
    return html_lib.escape("" if text is None else str(text))


def _to_int(v: Any, default: int = 0) -> int:
    try:
        return int(v)
    except Exception:
        return default


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _split_sentences(text: str) -> List[str]:
    """按句切分，但不切断引号内的句号/问号，保证对白完整。"""
    text = text or ""
    out: List[str] = []
    buf: List[str] = []
    depth = 0
    opens = "“「『\""
    closes = "”」』\""
    for ch in text:
        if ch == "\r":
            continue
        buf.append(ch)
        if ch in opens:
            depth += 1
        elif ch in closes and depth > 0:
            depth -= 1
        if (ch in "。！？!?；;\n" and depth == 0) or ch == "\n":
            s = "".join(buf).strip()
            if s:
                out.append(s)
            buf = []
    s = "".join(buf).strip()
    if s:
        out.append(s)
    return out


def _compile_alt(words: Sequence[str]) -> re.Pattern:
    return re.compile("|".join(re.escape(w) for w in sorted(set(words), key=len, reverse=True)))


STEP_RE = {k: _compile_alt(v) for k, v in STEP_CUES.items()}
HATE_RE = _compile_alt(HATE_CUES)
HATE_TYPE_RE = {k: _compile_alt(v) for k, v in HATE_TYPES.items()}
CURRENCY_RE = {k: _compile_alt(v) for k, v in CURRENCIES.items()}
GOLD_RE = {k: _compile_alt(v) for k, v in GOLD_GROUPS.items()}


# ---------------- 人工卡 ----------------
def _load_cards(cards_arg: str, out_dir: Path) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    files: List[Path] = []
    craft_dir = out_dir / "craft"
    if cards_arg:
        p = Path(cards_arg).expanduser()
        if not p.exists():
            raise FileNotFoundError(f"找不到人工卡：{p}")
        if p.is_dir():
            files = sorted(p.glob("*.json"))
        elif p.is_file():
            files = [p]
        else:
            files = []
    else:
        if (craft_dir / "cards.json").exists():
            files.append(craft_dir / "cards.json")
        cdir = craft_dir / "cards"
        if cdir.is_dir():
            files.extend(sorted(cdir.glob("*.json")))
    raw: List[Any] = []
    for f in files:
        data = _load_json(f)
        if isinstance(data, dict) and isinstance(data.get("cards"), list):
            raw.extend(data["cards"])
        elif isinstance(data, list):
            raw.extend(data)
        else:
            raw.append(data)
    valid, invalid = [], []
    need_any = ("pleasure_loop", "golden_finger", "critique", "blueprint", "chapter_blueprint", "structure_formula")
    for i, c in enumerate(raw):
        if not isinstance(c, dict):
            invalid.append({"index": i, "errors": ["不是 JSON 对象"]})
            continue
        errs = []
        if not isinstance(c.get("title"), str) or not c.get("title", "").strip():
            errs.append("缺少 title")
        if not any(k in c and c[k] for k in need_any):
            errs.append("至少需要 pleasure_loop/golden_finger/critique/blueprint 之一")
        if errs:
            invalid.append({"index": i, "title": c.get("title", ""), "errors": errs})
        else:
            valid.append(c)
    return valid, invalid


# ---------------- 主分析 ----------------
def analyze(source: str, book_map_path: str, out_dir: Path, keywords_arg: str = "",
            cards_arg: str = "", genre_arg: str = "", thresholds_path: str = "") -> Dict[str, Any]:
    if not Path(source).exists():
        raise FileNotFoundError(f"找不到对标文件或目录：{source}")
    tcfg = sth.resolve(genre_arg or None, thresholds_path or None, out_dir)
    craft_cfg = (tcfg["thresholds"].get("craft", {}) or {})
    sequence_min_steps = int((craft_cfg.get("pleasure_loop", {}) or {}).get("sequence_min_steps", 4))
    currency_share_warn = float((craft_cfg.get("currency", {}) or {}).get("single_currency_share_warn", 70))
    bm: Dict[str, Any] = {}
    if book_map_path:
        bmp = Path(book_map_path).expanduser()
        if not bmp.exists():
            raise FileNotFoundError(f"找不到 book-map.json：{bmp}")
        bm = _load_json(bmp)

    files, raw_chapters = bs.load_book([source])
    chapters: List[Dict[str, Any]] = []
    for i, ch in enumerate(raw_chapters, 1):
        ch_no = _to_int(ch.get("chapter_no"), 0)
        if ch_no <= 0:
            ch_no = i
        chapters.append({
            "chapter_no": ch_no,
            "seq_no": i,
            "title": ch.get("title") or f"第{ch_no}章",
            "text": ch.get("text") or "",
        })
    chapters.sort(key=lambda x: (x["chapter_no"], x["seq_no"]))
    if not chapters:
        raise ValueError("没有读到任何章节，请检查源文件")

    bm_rows = {_to_int(r.get("chapter_no"), -1): r for r in bm.get("chapters", []) if isinstance(r, dict)}
    total_chars = sum(len(re.sub(r"\s+", "", c["text"])) for c in chapters)
    n_ch = len(chapters)

    # 分段：优先用 book-map 的 5 段，否则均分 5 段
    segments: List[Dict[str, Any]] = []
    if isinstance(bm.get("segments"), list) and bm["segments"]:
        for i, seg in enumerate(bm["segments"], 1):
            segments.append({
                "index": i, "label": seg.get("label") or f"第{i}段",
                "start": _to_int(seg.get("start_chapter"), chapters[0]["chapter_no"]),
                "end": _to_int(seg.get("end_chapter"), chapters[-1]["chapter_no"]),
            })
    else:
        for i in range(5):
            a = int(i * n_ch / 5)
            b = max(a + 1, int((i + 1) * n_ch / 5)) - 1
            b = min(b, n_ch - 1)
            segments.append({
                "index": i + 1, "label": f"第{i + 1}段（第{chapters[a]['chapter_no']}–{chapters[b]['chapter_no']}章）",
                "start": chapters[a]["chapter_no"], "end": chapters[b]["chapter_no"],
            })

    def seg_index(ch_no: int) -> int:
        for si, seg in enumerate(segments):
            if seg["start"] <= ch_no <= seg["end"]:
                return si
        return max(0, min(len(segments) - 1, int((ch_no - 1) * len(segments) / max(1, n_ch))))

    seg_stats: List[Dict[str, Any]] = []
    for seg in segments:
        seg_stats.append({
            "step_hits": Counter(), "step_chapters": {s: set() for s in STEP_ORDER},
            "hate_sentences": 0, "currency": Counter(),
        })

    step_hits = Counter()
    step_chapters = {s: set() for s in STEP_ORDER}
    step_evidence = {s: [] for s in STEP_ORDER}
    sequences: List[Dict[str, Any]] = []
    hate_type_counts = Counter()
    hate_terms = Counter()
    hate_evidence_by_type: Dict[str, List[Dict[str, Any]]] = {k: [] for k in HATE_TYPES}
    hate_segment_counts = [0] * len(segments)
    currency_evidence: Dict[int, Dict[str, List[str]]] = {i: defaultdict(list) for i in range(len(segments))}
    gold_mentions = Counter()
    gold_chapters = {k: set() for k in GOLD_GROUPS}
    gold_first: Dict[str, Optional[int]] = {k: None for k in GOLD_GROUPS}
    gold_last: Dict[str, Optional[int]] = {k: None for k in GOLD_GROUPS}
    gold_keywords: Dict[str, Counter] = {k: Counter() for k in GOLD_GROUPS}
    gold_evidence: Dict[str, List[Dict[str, Any]]] = {k: [] for k in GOLD_GROUPS}
    obj_mentions = Counter()
    obj_first: Dict[str, Optional[int]] = {}
    obj_evidence: Dict[str, str] = {}

    for ch in chapters:
        ch_no = ch["chapter_no"]
        title = ch["title"]
        text = ch["text"]
        si = seg_index(ch_no)
        sents = _split_sentences(text)
        cursor = 0
        hits_by_step: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for j, sent in enumerate(sents):
            pos = text.find(sent, cursor)
            if pos < 0:
                pos = cursor
            cursor = max(cursor, pos + len(sent))
            # 六步
            for step in STEP_ORDER:
                if step == "挂" and len(text) > 0 and pos < len(text) * 0.72:
                    continue
                m = STEP_RE[step].search(sent)
                if m:
                    hit = {"sentence_index": j, "pos": pos, "cue": m.group(0), "snippet": _trim(sent, 72)}
                    hits_by_step[step].append(hit)
                    step_hits[step] += 1
                    seg_stats[si]["step_hits"][step] += 1
                    if len(step_evidence[step]) < 8:
                        known = {e["chapter_no"] for e in step_evidence[step]}
                        if ch_no not in known:
                            step_evidence[step].append({
                                "chapter_no": ch_no, "title": title, "cue": m.group(0), "evidence": _trim(sent, 72),
                            })
            # 仇恨供应链
            mh = HATE_RE.search(sent)
            if mh:
                seg_stats[si]["hate_sentences"] += 1
                hate_segment_counts[si] += 1
                for hm in HATE_RE.finditer(sent):
                    hate_terms[hm.group(0)] += 1
                for t, rex in HATE_TYPE_RE.items():
                    if rex.search(sent):
                        hate_type_counts[t] += 1
                        if len(hate_evidence_by_type[t]) < 5:
                            known = {e["chapter_no"] for e in hate_evidence_by_type[t]}
                            if ch_no not in known:
                                hate_evidence_by_type[t].append({
                                    "chapter_no": ch_no, "title": title, "evidence": _trim(sent, 76),
                                })
            # 爽点货币
            for cur, rex in CURRENCY_RE.items():
                cnt = len(rex.findall(sent))
                if cnt:
                    seg_stats[si]["currency"][cur] += cnt
                    ev = currency_evidence[si][cur]
                    if len(ev) < 2 and sent not in ev:
                        ev.append(_trim(sent, 72))
        # 章节六步汇总
        for step, hits in hits_by_step.items():
            step_chapters[step].add(ch_no)
            seg_stats[si]["step_chapters"][step].add(ch_no)
        distinct = len(hits_by_step)
        if distinct >= sequence_min_steps:
            firsts = []
            for step in STEP_ORDER:
                if step in hits_by_step:
                    h = hits_by_step[step][0]
                    firsts.append({"step": step, "pos": h["pos"], "sentence_index": h["sentence_index"],
                                   "cue": h["cue"], "snippet": h["snippet"]})
            firsts.sort(key=lambda x: x["pos"])
            ordered = 0
            last_idx = -1
            for f in firsts:
                idx = STEP_ORDER.index(f["step"])
                if idx > last_idx:
                    ordered += 1
                    last_idx = idx
            order_fit = round(ordered / max(1, distinct), 2)
            sequences.append({
                "chapter_no": ch_no, "title": title, "distinct": distinct,
                "completeness": round(distinct / 6.0, 2), "order_fit": order_fit,
                "score": round(distinct + order_fit, 2),
                "missing": [s for s in STEP_ORDER if s not in hits_by_step],
                "steps": firsts,
            })
        # 金手指三层
        for layer, kws in GOLD_GROUPS.items():
            layer_total = 0
            for kw in kws:
                c = text.count(kw)
                if c:
                    layer_total += c
                    gold_keywords[layer][kw] += c
            if layer_total:
                gold_mentions[layer] += layer_total
                gold_chapters[layer].add(ch_no)
                if gold_first[layer] is None:
                    gold_first[layer] = ch_no
                gold_last[layer] = ch_no
                if len(gold_evidence[layer]) < 6 and not any(e["chapter_no"] == ch_no for e in gold_evidence[layer]):
                    for sent in sents:
                        m = GOLD_RE[layer].search(sent)
                        if m:
                            gold_evidence[layer].append({
                                "chapter_no": ch_no, "title": title, "cue": m.group(0), "evidence": _trim(sent, 72),
                            })
                            break
        # 金手指候选物件
        for obj in GOLDEN_OBJECTS:
            c = text.count(obj)
            if c:
                obj_mentions[obj] += c
                if obj not in obj_first:
                    obj_first[obj] = ch_no
                if obj not in obj_evidence:
                    for sent in sents:
                        if obj in sent:
                            obj_evidence[obj] = _trim(sent, 70)
                            break

    sequences.sort(key=lambda x: (-x["distinct"], -x["order_fit"], x["chapter_no"]))
    top_sequences = sequences[:12]
    seq_chapters = {x["chapter_no"] for x in sequences}
    full6 = sum(1 for x in sequences if x["distinct"] == 6)

    # 步统计
    step_stats = []
    for step in STEP_ORDER:
        step_stats.append({
            "step": step, "definition": STEP_DEF[step],
            "hit_sentences": step_hits[step], "chapters": len(step_chapters[step]),
            "chapter_ratio": round(len(step_chapters[step]) / max(1, n_ch), 3),
            "evidence": step_evidence[step],
        })

    # 分段表
    seg_rows = []
    for i, seg in enumerate(segments):
        st = seg_stats[i]
        cur_total = sum(st["currency"].values())
        cur_shares = {}
        if cur_total:
            cur_shares = {k: round(100 * v / cur_total, 1) for k, v in st["currency"].items()}
        dominant = max(cur_shares.items(), key=lambda kv: kv[1])[0] if cur_shares else None
        seg_rows.append({
            "index": seg["index"], "label": seg["label"], "start": seg["start"], "end": seg["end"],
            "step_chapters": {s: len(st["step_chapters"][s]) for s in STEP_ORDER},
            "step_hits": {s: st["step_hits"][s] for s in STEP_ORDER},
            "hate_sentences": st["hate_sentences"],
            "currency_counts": dict(st["currency"].most_common()),
            "currency_shares": cur_shares,
            "dominant_currency": dominant,
            "dominant_evidence": [e for e in (currency_evidence[i].get(dominant) or [])][:2] if dominant else [],
        })

    # 金手指图层
    layers = []
    for layer in GOLD_GROUPS:
        chs = gold_chapters[layer]
        ratio = round(len(chs) / max(1, n_ch), 3)
        strength = "高" if ratio >= 0.5 else ("中" if ratio >= 0.2 else ("低" if chs else "无"))
        layers.append({
            "layer": layer, "mentions": gold_mentions[layer], "chapters": len(chs),
            "chapter_ratio": ratio, "strength": strength,
            "first_chapter": gold_first[layer], "last_chapter": gold_last[layer],
            "top_keywords": [{"name": k, "count": v} for k, v in gold_keywords[layer].most_common(8)],
            "evidence": gold_evidence[layer],
        })
    candidates = []
    for obj, cnt in obj_mentions.most_common(10):
        if cnt >= 2:
            candidates.append({
                "name": obj, "mentions": cnt, "first_chapter": obj_first.get(obj),
                "evidence": obj_evidence.get(obj, ""),
            })

    # 货币轮转判断
    dom_series = [r["dominant_currency"] for r in seg_rows if r["dominant_currency"]]
    currency_rotation = len(set(dom_series)) > 1
    over_limit = [r for r in seg_rows if r["dominant_currency"] and r["currency_shares"].get(r["dominant_currency"], 0) > currency_share_warn]

    # 锚点
    keywords = [k.strip() for k in (keywords_arg or "").split(",") if k.strip()]
    auto_kws = [c["name"] for c in candidates[:5]]
    anchors_words = []
    for kw in (keywords if keywords else auto_kws):
        if kw and kw not in anchors_words:
            anchors_words.append(kw)
    anchors = []
    all_text = "\n".join(c["text"] for c in chapters)
    for kw in anchors_words:
        total_m = all_text.count(kw)
        if total_m <= 0:
            anchors.append({"keyword": kw, "found": False, "first_chapter": None, "mentions": 0, "evidence": ""})
            continue
        first_ch = None
        first_title = ""
        ev = ""
        for c in chapters:
            if kw in c["text"]:
                first_ch = c["chapter_no"]
                first_title = c["title"]
                for sent in _split_sentences(c["text"]):
                    if kw in sent:
                        ev = _trim(sent, 72)
                        break
                break
        anchors.append({"keyword": kw, "found": True, "first_chapter": first_ch, "title": first_title,
                        "mentions": total_m, "evidence": ev})
    anchors.sort(key=lambda x: (x["first_chapter"] is None, x["first_chapter"] or 0))

    # 蓝图（读取 book-map 的章节节奏基线）
    bm_rows_all = [r for r in bm.get("chapters", []) if isinstance(r, dict)]
    lens = [r.get("chars") for r in bm_rows_all if isinstance(r.get("chars"), (int, float)) and r.get("chars", 0) > 0]
    ending_top = Counter(r.get("ending_type") for r in bm_rows_all if r.get("ending_type")).most_common(5)
    opening_top = Counter(r.get("opening_type") for r in bm_rows_all if r.get("opening_type")).most_common(5)
    dlg_vals = [r.get("dialogue_ratio") for r in bm_rows_all if isinstance(r.get("dialogue_ratio"), (int, float))]
    blueprint = {
        "note": "通用迁移蓝图，不是从本书自动证明的规律；写新书前按目标书自身七参数/节奏校准。",
        "base_chars_median": round(statistics.median(lens), 1) if lens else None,
        "dialogue_ratio_mean": round(statistics.mean(dlg_vals), 3) if dlg_vals else None,
        "opening_types_top": [{"type": k, "chapters": v} for k, v in opening_top],
        "ending_types_top": [{"type": k, "chapters": v} for k, v in ending_top],
        "stages": BLUEPRINT_STAGES,
        "five_questions": FIVE_QUESTIONS,
    }

    # 人工卡
    valid_cards, invalid_cards = _load_cards(cards_arg, out_dir)
    critique = dict(CRITIQUE_DEFAULT)
    if valid_cards:
        mc = valid_cards[0].get("critique")
        if isinstance(mc, dict):
            for k in ("learn", "avoid", "redline"):
                if isinstance(mc.get(k), list) and mc[k]:
                    critique[k] = mc[k]

    # 警示
    warnings = []
    for layer in ("能力层", "经济层", "身世层"):
        if gold_mentions[layer] == 0:
            warnings.append(f"金手指「{layer}」未检出关键词线索：不代表没有，可能只是词表没覆盖。")
    for r in over_limit:
        warnings.append(
            f"爽点货币偏单一：{r['label']} 中「{r['dominant_currency']}」占 {r['currency_shares'].get(r['dominant_currency'], 0)}%，"
            "中后期可能边际快感递减，建议人工确认是否需要换币种。"
        )
    for st in step_stats:
        if st["chapters"] == 0:
            warnings.append(f"六步活塞的「{st['step']}」步未检出关键词线索：可能没有，也可能只是换了一种写法。")
    if not anchors:
        warnings.append("未传 --keywords 且没有候选金手指物件，关键词锚点为空。")
    if valid_cards:
        pass
    elif invalid_cards:
        warnings.append(f"人工卡有 {len(invalid_cards)} 张无效，未合并。")
    else:
        warnings.append("未合并人工卡：自动层只是线索，建议至少补 1 张 craft 卡确认结论。")

    summary = {
        "chapters": n_ch, "total_chars": total_chars, "segments": len(segments),
        "steps_covered": [s for s in STEP_ORDER if step_chapters[s]],
        "step_chapters": {s: len(step_chapters[s]) for s in STEP_ORDER},
        "sequence_candidates": len(sequences), "full_six_sequences": full6,
        "golden_finger_layers": [l["layer"] for l in layers if l["mentions"] > 0],
        "golden_finger_candidates": len(candidates),
        "hate_sentences": sum(hate_segment_counts),
        "currency_rotation": currency_rotation,
        "dominant_currencies": [r["dominant_currency"] for r in seg_rows],
        "anchors": len(anchors),
        "manual_cards_valid": len(valid_cards), "manual_cards_invalid": len(invalid_cards),
    }

    return {
        "meta": {
            "tool": "craft_audit.py", "version": VERSION, "generated_at": _now(),
            "label": bm.get("label") or Path(source).stem,
            "source": source, "book_map": book_map_path,
            "files": [str(f) for f in files], "disclaimer": DISCLAIMER,
        },
        "summary": summary,
        "anchors": anchors,
        "pleasure_loop": {
            "definition": STEP_DEF, "order": STEP_ORDER,
            "step_stats": step_stats,
            "by_segment": seg_rows,
            "top_sequences": top_sequences,
            "sequence_candidates": len(sequences),
            "full_six_sequences": full6,
            "note": f"同一章命中 ≥{sequence_min_steps} 步才列入序列候选；distinct 是线索完整度，order_fit 是六步相对顺序贴合度（都不是质量分）。",
            "sequence_min_steps": sequence_min_steps,
            "thresholds_source": {"genre_id": tcfg["genre_id"], "genre_name": tcfg["genre_name"],
                                  "source": tcfg["source"], "config_path": tcfg["config_path"]},
        },
        "golden_finger": {
            "layers": layers, "candidates": candidates,
            "note": "三层来自关键词覆盖线索；候选物件只是高频物件名，不等于确认的金手指。",
        },
        "hate_supply": {
            "total_sentences": sum(hate_segment_counts),
            "type_counts": dict(hate_type_counts),
            "top_terms": [{"name": k, "count": v} for k, v in hate_terms.most_common(15)],
            "evidence_by_type": hate_evidence_by_type,
            "by_segment": [
                {"label": r["label"], "start": r["start"], "end": r["end"], "sentences": hate_segment_counts[i]}
                for i, r in enumerate(seg_rows)
            ],
            "note": "只统计含敌意/羞辱/威胁词句；身份压制/私仇绑定按同句词表归类，可能重叠，需回原文复核。",
        },
        "currency": {
            "categories": list(CURRENCIES),
            "segments": seg_rows,
            "rotation_detected": currency_rotation,
            "dominant_series": dom_series,
            "single_currency_warnings": [
                {"label": r["label"], "currency": r["dominant_currency"],
                 "share": r["currency_shares"].get(r["dominant_currency"], 0)} for r in over_limit
            ],
            "note": "货币按 5 段统计词频占比；仅作“爽点换币种”的线索，不代表章节实际爽点强度。",
            "single_currency_share_warn": currency_share_warn,
        },
        "blueprint": blueprint,
        "critique": critique,
        "manual": {
            "cards_valid": valid_cards, "cards_invalid": invalid_cards,
            "note": "人工卡优先于自动建议；critique 若人工卡提供则覆盖默认清单。",
        },
        "warnings": warnings,
    }


# ---------------- Markdown ----------------
def _md_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    out = ["| " + " | ".join(str(h) for h in headers) + " |",
           "|" + "|".join("---" for _ in headers) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(x).replace("|", "\\|").replace("\n", " ") for x in r) + " |")
    return "\n".join(out)


def render_md(rep: Dict[str, Any]) -> str:
    m = rep["meta"]
    s = rep["summary"]
    pl = rep["pleasure_loop"]
    gf = rep["golden_finger"]
    hs = rep["hate_supply"]
    cur = rep["currency"]
    bp = rep["blueprint"]
    lines: List[str] = []
    lines.append(f"# 写作工艺拆解报告 · {m['label']}")
    lines.append("")
    lines.append(f"> craft_audit.py v{m['version']} · {m['generated_at']} · 源：`{m['source']}`")
    lines.append("")
    lines.append(f"> {m['disclaimer']}")
    lines.append("")
    lines.append("## 0. 总览")
    lines.append("")
    lines.append(f"- 全书 **{s['chapters']}** 章 / **{s['total_chars']:,}** 字；分段 {s['segments']} 段")
    step_cov_md = "、".join(f"{k}{s['step_chapters'][k]}章" for k in pl["order"])
    lines.append(f"- 六步活塞检出：{step_cov_md}")
    lines.append(f"- 序列候选：{s['sequence_candidates']} 章（其中同章六步全命中 {s['full_six_sequences']} 章）")
    lines.append(f"- 金手指层：{'、'.join(s['golden_finger_layers']) or '未检出'}；候选物件 {s['golden_finger_candidates']} 个")
    lines.append(f"- 仇恨供应链命中句：{s['hate_sentences']}；爽点货币轮转：{'是' if s['currency_rotation'] else '未检出'}（主货币：{' → '.join(x or '—' for x in s['dominant_currencies'])}）")
    lines.append(f"- 关键词锚点：{s['anchors']} 个；人工卡：有效 {s['manual_cards_valid']} / 无效 {s['manual_cards_invalid']}")
    lines.append("")
    if rep["warnings"]:
        lines.append("**先看提醒**")
        for w in rep["warnings"]:
            lines.append(f"- {w}")
        lines.append("")
    lines.append("## 1. 关键词首现锚点（节奏/换地图线索）")
    lines.append("")
    if rep["anchors"]:
        rows = []
        for a in rep["anchors"]:
            rows.append([a["keyword"], a["first_chapter"] if a["found"] else "未出现", a["mentions"],
                         a["evidence"] or "—"])
        lines.append(_md_table(["关键词", "首现章", "次数", "原文证据"], rows))
    else:
        lines.append("（无：可传 `--keywords \"境界名,地名,关键物件,人物名\"` 重跑）")
    lines.append("")
    lines.append("## 2. 爽点六步活塞")
    lines.append("")
    lines.append("六步：压 → 忍 → 转 → 碾 → 证 → 挂；自动层只按关键词和章节位置给线索。")
    lines.append("")
    rows = [[st["step"], st["definition"], st["hit_sentences"], st["chapters"], f"{st['chapter_ratio']*100:.1f}%"]
            for st in pl["step_stats"]]
    lines.append(_md_table(["步", "定义", "命中句", "覆盖章", "章占比"], rows))
    lines.append("")
    lines.append("### 分段分布")
    rows = []
    for r in pl["by_segment"]:
        rows.append([r["label"]] + [r["step_chapters"][k] for k in pl["order"]] + [r["hate_sentences"], r["dominant_currency"] or "—"])
    lines.append(_md_table(["分段"] + pl["order"] + ["仇恨句", "主货币"], rows))
    lines.append("")
    lines.append(f"### 序列候选（同章 ≥{pl.get('sequence_min_steps', 4)} 步，Top 12）")
    if pl["top_sequences"]:
        rows = []
        for q in pl["top_sequences"]:
            path = "→".join(f"{x['step']}" for x in q["steps"])
            rows.append([q["chapter_no"], q["title"], q["distinct"], q["order_fit"], q["missing"] and "、".join(q["missing"]) or "—", path])
        lines.append(_md_table(["章", "标题", "命中步数", "顺序贴合", "缺步", "实际顺序"], rows))
        lines.append("")
        for q in pl["top_sequences"][:5]:
            lines.append(f"- **第{q['chapter_no']}章 {q['title']}**：")
            for x in q["steps"]:
                lines.append(f"  - {x['step']}（线索词「{x['cue']}」）：{x['snippet']}")
        lines.append("")
    else:
        lines.append(f"（未发现同章 ≥{pl.get('sequence_min_steps', 4)} 步的候选；可能是词表未覆盖，或本书不走这套循环。）")
        lines.append("")
    lines.append("### 各步证据抽样")
    lines.append("")
    for st in pl["step_stats"]:
        if st["evidence"]:
            lines.append(f"- **{st['step']}**：")
            for e in st["evidence"][:4]:
                lines.append(f"  - 第{e['chapter_no']}章：{e['evidence']}")
    lines.append("")
    lines.append("## 3. 金手指三层")
    lines.append("")
    rows = [[l["layer"], l["mentions"], l["chapters"], f"{l['chapter_ratio']*100:.1f}%", l["strength"],
             f"{l['first_chapter']}–{l['last_chapter']}" if l["first_chapter"] else "—",
             "、".join(f"{k['name']}×{k['count']}" for k in l["top_keywords"][:4]) or "—"] for l in gf["layers"]]
    lines.append(_md_table(["层", "词频", "覆盖章", "章占比", "线索强度", "首末章", "高频词"], rows))
    lines.append("")
    if gf["candidates"]:
        lines.append("**候选金手指物件**（高频物件名，非确认结论）")
        lines.append("")
        rows = [[c["name"], c["mentions"], c["first_chapter"], c["evidence"]] for c in gf["candidates"]]
        lines.append(_md_table(["物件", "次数", "首现章", "原文证据"], rows))
        lines.append("")
    lines.append("## 4. 仇恨供应链")
    lines.append("")
    hate_types_md = "；".join(f"{k} {v}" for k, v in hs["type_counts"].items()) or "—"
    hate_terms_md = "、".join(f"{x['name']}×{x['count']}" for x in hs["top_terms"][:12]) or "—"
    lines.append(f"- 命中句：{hs['total_sentences']}；类型线索：{hate_types_md}")
    lines.append(f"- 高频敌意词：{hate_terms_md}")
    lines.append("")
    for t, evs in hs["evidence_by_type"].items():
        if evs:
            lines.append(f"**{t}**")
            for e in evs[:3]:
                lines.append(f"- 第{e['chapter_no']}章：{e['evidence']}")
            lines.append("")
    lines.append("## 5. 爽点货币轮转")
    lines.append("")
    rows = []
    for r in cur["segments"]:
        shares = "；".join(f"{k} {v}%" for k, v in r["currency_shares"].items())
        rows.append([r["label"], r["dominant_currency"] or "—", shares or "—"])
    lines.append(_md_table(["分段", "主货币", "占比（份额）"], rows))
    lines.append("")
    lines.append(f"- 轮转判断：{'检出多币种轮转' if cur['rotation_detected'] else '未检出明显轮转'}；主导序列：{' → '.join(x or '—' for x in cur['dominant_series'])}")
    for r in cur["segments"]:
        if r["dominant_evidence"]:
            lines.append(f"- {r['label']} 主货币证据：")
            for e in r["dominant_evidence"]:
                lines.append(f"  - {e}")
    lines.append("")
    lines.append("## 6. 章节施工蓝图（可迁移模板）")
    lines.append("")
    lines.append(f"> {bp['note']}")
    lines.append(f"- 本书章节字数中位：{bp['base_chars_median'] if bp['base_chars_median'] is not None else '—'}；对白占比均值：{bp['dialogue_ratio_mean'] if bp['dialogue_ratio_mean'] is not None else '—'}")
    opening_top_md = "、".join(f"{x['type']}({x['chapters']})" for x in bp["opening_types_top"]) or "—"
    ending_top_md = "、".join(f"{x['type']}({x['chapters']})" for x in bp["ending_types_top"]) or "—"
    lines.append(f"- 开头类型 Top：{opening_top_md}")
    lines.append(f"- 结尾类型 Top：{ending_top_md}")
    lines.append("")
    rows = [[x["range"], x["task"], x["what"], x["check"]] for x in bp["stages"]]
    lines.append(_md_table(["进度", "任务", "施工说明", "自检"], rows))
    lines.append("")
    lines.append("**每章开工前五个填空**")
    for q in bp["five_questions"]:
        lines.append(f"- [ ] {q}")
    lines.append("")
    lines.append("## 7. 学与不学 + 版权红线")
    lines.append("")
    lines.append("**值得学**")
    for x in rep["critique"]["learn"]:
        lines.append(f"- {x}")
    lines.append("")
    lines.append("**不要学**")
    for x in rep["critique"]["avoid"]:
        lines.append(f"- {x}")
    lines.append("")
    lines.append("**版权红线**")
    for x in rep["critique"]["redline"]:
        lines.append(f"- {x}")
    lines.append("")
    lines.append("## 8. 人工复核卡")
    lines.append("")
    if rep["manual"]["cards_valid"]:
        for c in rep["manual"]["cards_valid"]:
            lines.append(f"- 已合并：**{c.get('title', '未命名')}**")
            lines.append("")
            lines.append("```json")
            lines.append(json.dumps(c, ensure_ascii=False, indent=2)[:4000])
            lines.append("```")
            lines.append("")
    else:
        lines.append("未提供人工卡。自动结果只是线索；请按 `craft-prompt.md` 写卡后复跑（`--strict` 会校验）。")
        lines.append("")
    lines.append("---")
    lines.append(f"*{m['disclaimer']}*")
    return "\n".join(lines)


def render_brief(rep: Dict[str, Any]) -> str:
    s = rep["summary"]
    pl = rep["pleasure_loop"]
    gf = rep["golden_finger"]
    cur = rep["currency"]
    step_cov = "、".join(f"{k}{s['step_chapters'][k]}章" for k in pl["order"])
    hate_types_b = "、".join(f"{k}{v}" for k, v in rep["hate_supply"]["type_counts"].items()) or "—"
    lines = [
        f"# 写作工艺一页版 · {rep['meta']['label']}",
        "",
        f"> craft_audit.py v{rep['meta']['version']} · {rep['meta']['generated_at']}",
        "",
        f"- 全书 {s['chapters']} 章 / {s['total_chars']:,} 字",
        f"- 六步活塞：{step_cov}；序列候选 {s['sequence_candidates']} 章（六步全中 {s['full_six_sequences']} 章）",
        f"- 金手指层：{'、'.join(s['golden_finger_layers']) or '未检出'}；候选物件：{'、'.join(c['name'] for c in gf['candidates'][:5]) or '—'}",
        f"- 仇恨供应链：{s['hate_sentences']} 句；类型：{hate_types_b}",
        f"- 货币轮转：{'检出' if s['currency_rotation'] else '未检出'}；主货币序列：{' → '.join(x or '—' for x in s['dominant_currencies'])}",
        f"- 人工卡：有效 {s['manual_cards_valid']} / 无效 {s['manual_cards_invalid']}",
        "",
        "## 最值得先复核的 3 件事",
        "",
    ]
    for w in rep["warnings"][:5]:
        lines.append(f"- {w}")
    lines += ["", "## 自动层 Top 序列", ""]
    for q in pl["top_sequences"][:5]:
        path = "→".join(x["step"] for x in q["steps"])
        lines.append(f"- 第{q['chapter_no']}章《{q['title']}》：{path}（{q['distinct']}/6，顺序贴合 {q['order_fit']}）")
    lines += ["", "## 怎么用", "",
              "1. 先看 `craft-map.md` / `craft-map.html` 的分段分布与证据，回原文确认是否真的成立。",
              "2. 按 `craft-prompt.md` 给关键结论写人工卡（`cards.json`），用 `--strict` 复跑。",
              "3. 写新书时只迁移结构与工艺（钩子/货币/六步/蓝图），不搬原句、人物关系、专名和桥段。",
              "", f"*{rep['meta']['disclaimer']}*"]
    return "\n".join(lines)


# ---------------- HTML ----------------
_HTML_CSS = """
:root{--paper:#f1efe9;--card:#fffdf8;--ink:#1d232b;--ink2:#55606c;--line:#d8d2c4;--seal:#a33a32;--steel:#33566b;--gold:#8a6d3b}
*{box-sizing:border-box}html{scroll-behavior:smooth}
body{margin:0;background:var(--paper);color:var(--ink);font-family:"Noto Serif SC","Source Han Serif SC","Songti SC","SimSun",serif;line-height:1.85;font-size:16px}
.wrap{max-width:1020px;margin:0 auto;padding:0 22px}
a{color:var(--steel)}
header.masthead{background:var(--card);border-bottom:3px solid var(--ink)}
header.masthead .wrap{padding:44px 22px 30px}
.kicker{font-family:ui-monospace,Consolas,monospace;font-size:12px;letter-spacing:.3em;color:var(--seal)}
h1{font-size:clamp(30px,5vw,46px);line-height:1.3;margin:10px 0 6px}
.sub{color:var(--ink2);font-size:14px}
.archive{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:1px;background:var(--line);border:1px solid var(--line);margin-top:22px}
.archive div{background:var(--card);padding:10px 14px}
.archive b{display:block;font-size:21px;color:var(--steel)}
.archive span{font-size:12px;color:var(--ink2);letter-spacing:.08em}
nav{position:sticky;top:0;z-index:9;background:var(--ink);overflow-x:auto;white-space:nowrap}
nav .wrap{display:flex;gap:2px;padding:0 22px}
nav a{color:#cfd7df;text-decoration:none;font-family:ui-monospace,Consolas,monospace;font-size:12.5px;padding:10px 11px}
nav a:hover{background:var(--steel);color:#fff}
section{padding:42px 0 6px}
.sec-head{display:flex;align-items:baseline;gap:12px;border-bottom:2px solid var(--ink);padding-bottom:8px;margin-bottom:18px}
.sec-no{font-family:ui-monospace,Consolas,monospace;font-size:12px;color:var(--seal);letter-spacing:.18em}
h2{font-size:clamp(22px,3.5vw,30px);margin:0}
h3{font-size:19px;color:var(--steel);margin:24px 0 8px}
p{margin:9px 0}
.card{background:var(--card);border:1px solid var(--line);padding:18px 20px;margin:14px 0}
.note{font-size:13px;color:var(--ink2)}
.warn{background:#fff6f2;border-left:4px solid var(--seal);padding:12px 16px;margin:12px 0}
.warn ul{margin:6px 0 0 1.2em}
table{width:100%;border-collapse:collapse;background:var(--card);font-size:13.5px;margin:12px 0}
th{background:var(--ink);color:#fff;text-align:left;padding:8px 10px;font-weight:600}
td{border:1px solid var(--line);padding:7px 10px;vertical-align:top}
tr:nth-child(even) td{background:#f8f6f1}
.num{font-family:ui-monospace,Consolas,monospace;color:var(--steel);white-space:nowrap}
.tag{display:inline-block;font-family:ui-monospace,Consolas,monospace;font-size:11px;background:var(--steel);color:#fff;padding:1px 8px;margin-right:5px}
.tag.red{background:var(--seal)}.tag.gold{background:var(--gold)}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px}
.mini{background:var(--card);border:1px solid var(--line);padding:13px 15px}
.mini b{display:block;font-size:15px;color:var(--steel);margin-bottom:4px}
.bar-row{display:grid;grid-template-columns:110px 1fr 58px;gap:10px;align-items:center;margin:5px 0;font-size:13px}
.bar-track{background:#e2ddd2;height:14px}.bar-fill{height:100%;background:var(--steel)}
.bar-val{font-family:ui-monospace,Consolas,monospace;text-align:right;color:var(--ink2)}
.seq{border-left:4px solid var(--seal);background:var(--card);padding:12px 15px;margin:10px 0}
.seq .path{font-family:ui-monospace,Consolas,monospace;color:var(--seal);letter-spacing:.12em}
.seq ol{margin:6px 0 0 1.2em;padding:0}.seq li{margin:3px 0;font-size:14px}
.spec{border:2px solid var(--ink);background:var(--card);margin:12px 0}
.spec-title{background:var(--ink);color:#fff;padding:8px 14px;font-size:16px}
.spec-row{display:grid;grid-template-columns:120px 1fr;border-top:1px solid var(--line)}
.spec-row div{padding:10px 14px}.spec-row div:first-child{background:#f6f3ec;border-right:1px solid var(--line);font-weight:700;color:var(--steel)}
blockquote{margin:10px 0;border-left:3px solid var(--seal);background:var(--card);padding:10px 14px;font-size:14.5px}
footer{margin-top:44px;border-top:3px solid var(--ink);background:var(--card);padding:22px 0 36px;font-size:12.5px;color:var(--ink2)}
.back{position:fixed;right:18px;bottom:18px;background:var(--ink);color:#fff;border:none;padding:9px 12px;cursor:pointer;font-family:inherit}
@media(max-width:640px){.spec-row{grid-template-columns:1fr}.spec-row div:first-child{border-right:none;border-bottom:1px solid var(--line)}.bar-row{grid-template-columns:82px 1fr 50px}}
"""


def render_html(rep: Dict[str, Any]) -> str:
    m, s, pl, gf, hs, cur, bp = rep["meta"], rep["summary"], rep["pleasure_loop"], rep["golden_finger"], rep["hate_supply"], rep["currency"], rep["blueprint"]
    h: List[str] = []
    h.append("<!DOCTYPE html><html lang='zh-CN'><head><meta charset='UTF-8'>")
    h.append("<meta name='viewport' content='width=device-width, initial-scale=1.0'>")
    h.append(f"<title>写作工艺拆解 · {_esc(m['label'])}</title>")
    h.append(f"<style>{_HTML_CSS}</style></head><body>")
    h.append("<header class='masthead'><div class='wrap'>")
    h.append("<div class='kicker'>NOVEL CRAFT · 写作工艺拆解</div>")
    h.append(f"<h1>《{_esc(m['label'])}》写作工艺拆解</h1>")
    h.append("<p class='sub'><a href='../index.html' style='color:#ffe9b8'>🏠 项目总览</a> · <a href='../world/world-map.html' style='color:#ffe9b8'>🗺️ 世界地图</a> · <a href='../martial/martial-map.html' style='color:#ffe9b8'>🥋 武学体系</a></p>")
    h.append(f"<p class='sub'>craft_audit.py v{_esc(m['version'])} · {_esc(m['generated_at'])} · {_esc(Path(m['source']).name)}</p>")
    h.append("<div class='archive'>")
    for label, val in [
        ("章节", f"{s['chapters']}"), ("字数", f"{s['total_chars']:,}"),
        ("六步覆盖", f"{len(s['steps_covered'])}/6"), ("序列候选", f"{s['sequence_candidates']}"),
        ("金手指层", f"{len(s['golden_finger_layers'])}/3"), ("货币轮转", "是" if s["currency_rotation"] else "未检出"),
        ("人工卡", f"{s['manual_cards_valid']}/{s['manual_cards_valid'] + s['manual_cards_invalid']}"),
    ]:
        h.append(f"<div><b>{_esc(val)}</b><span>{_esc(label)}</span></div>")
    h.append("</div></div></header>")
    h.append("<nav><div class='wrap'>"
             "<a href='#s0'>00 总览</a><a href='#s1'>01 锚点</a><a href='#s2'>02 六步活塞</a>"
             "<a href='#s3'>03 金手指</a><a href='#s4'>04 仇恨供应链</a><a href='#s5'>05 货币轮转</a>"
             "<a href='#s6'>06 施工蓝图</a><a href='#s7'>07 学与不学</a><a href='#s8'>08 人工卡</a></div></nav>")
    h.append("<main class='wrap'>")

    # 0 overview
    h.append("<section id='s0'><div class='sec-head'><span class='sec-no'>00</span><h2>总览与提醒</h2></div>")
    h.append(f"<div class='card'><p>{_esc(m['disclaimer'])}</p></div>")
    if rep["warnings"]:
        h.append("<div class='warn'><b>⚠️ 先看提醒</b><ul>")
        for w in rep["warnings"]:
            h.append(f"<li>{_esc(w)}</li>")
        h.append("</ul></div>")
    h.append("</section>")

    # 1 anchors
    h.append("<section id='s1'><div class='sec-head'><span class='sec-no'>01</span><h2>关键词首现锚点</h2></div>")
    if rep["anchors"]:
        h.append("<table><thead><tr><th>关键词</th><th>首现章</th><th>次数</th><th>原文证据</th></tr></thead><tbody>")
        for a in rep["anchors"]:
            h.append(f"<tr><td><b>{_esc(a['keyword'])}</b></td><td class='num'>{_esc(a['first_chapter']) if a['found'] else '未出现'}</td>"
                     f"<td class='num'>{a['mentions']}</td><td>{_esc(a['evidence'] or '—')}</td></tr>")
        h.append("</tbody></table>")
    else:
        h.append("<p class='note'>无锚点：可传 <code>--keywords \"境界名,地名,关键物件,人物名\"</code> 重跑。</p>")
    h.append("</section>")

    # 2 pleasure loop
    h.append("<section id='s2'><div class='sec-head'><span class='sec-no'>02</span><h2>爽点六步活塞</h2></div>")
    h.append("<p class='note'>压 → 忍 → 转 → 碾 → 证 → 挂；自动层只按关键词和章节位置给线索，需回原文复核。</p>")
    h.append("<div class='grid'>")
    for st in pl["step_stats"]:
        pct = max(0, min(100, round(st["chapter_ratio"] * 100)))
        h.append(f"<div class='mini'><b>{_esc(st['step'])} · {st['chapters']} 章 <span class='tag'>{_esc(st['step'])}</span></b>"
                 f"<div class='bar-row'><span class='note'>覆盖章</span><span class='bar-track'><span class='bar-fill' style='width:{pct}%'></span></span>"
                 f"<span class='bar-val'>{pct}%</span></div>"
                 f"<p class='note'>{_esc(st['definition'])}</p></div>")
    h.append("</div>")
    h.append("<h3>分段分布（各步覆盖章数）</h3><table><thead><tr><th>分段</th>")
    for k in pl["order"]:
        h.append(f"<th>{_esc(k)}</th>")
    h.append("<th>仇恨句</th><th>主货币</th></tr></thead><tbody>")
    for r in pl["by_segment"]:
        h.append(f"<tr><td>{_esc(r['label'])}</td>")
        for k in pl["order"]:
            h.append(f"<td class='num'>{r['step_chapters'][k]}</td>")
        h.append(f"<td class='num'>{r['hate_sentences']}</td><td>{_esc(r['dominant_currency'] or '—')}</td></tr>")
    h.append("</tbody></table>")
    h.append(f"<h3>序列候选（同章 ≥{pl.get('sequence_min_steps', 4)} 步，Top 12）</h3>")
    if pl["top_sequences"]:
        for q in pl["top_sequences"]:
            path = " → ".join(x["step"] for x in q["steps"])
            h.append(f"<div class='seq'><div><span class='tag red'>第{q['chapter_no']}章</span>"
                     f"<b>{_esc(q['title'])}</b> <span class='note'>命中 {q['distinct']}/6 · 顺序贴合 {q['order_fit']} · 缺步：{_esc('、'.join(q['missing']) or '—')}</span></div>"
                     f"<div class='path'>{_esc(path)}</div><ol>")
            for x in q["steps"]:
                h.append(f"<li><b>{_esc(x['step'])}</b>（{_esc(x['cue'])}）：{_esc(x['snippet'])}</li>")
            h.append("</ol></div>")
    else:
        h.append(f"<p class='note'>未发现同章 ≥{pl.get('sequence_min_steps', 4)} 步的候选；可能是词表未覆盖，或本书不走这套循环。</p>")
    h.append("<h3>各步证据抽样</h3><div class='grid'>")
    for st in pl["step_stats"]:
        if st["evidence"]:
            h.append(f"<div class='mini'><b>{_esc(st['step'])}</b><ul>")
            for e in st["evidence"][:4]:
                h.append(f"<li class='note'>第{e['chapter_no']}章：{_esc(e['evidence'])}</li>")
            h.append("</ul></div>")
    h.append("</div></section>")

    # 3 golden finger
    h.append("<section id='s3'><div class='sec-head'><span class='sec-no'>03</span><h2>金手指三层</h2></div>")
    h.append("<table><thead><tr><th>层</th><th>词频</th><th>覆盖章</th><th>章占比</th><th>线索强度</th><th>首末章</th><th>高频词</th></tr></thead><tbody>")
    for l in gf["layers"]:
        kws = "、".join(f"{k['name']}×{k['count']}" for k in l["top_keywords"][:4]) or "—"
        h.append(f"<tr><td><b>{_esc(l['layer'])}</b></td><td class='num'>{l['mentions']}</td><td class='num'>{l['chapters']}</td>"
                 f"<td class='num'>{l['chapter_ratio']*100:.1f}%</td><td>{_esc(l['strength'])}</td>"
                 f"<td class='num'>{_esc(str(l['first_chapter']) + '–' + str(l['last_chapter'])) if l['first_chapter'] else '—'}</td>"
                 f"<td>{_esc(kws)}</td></tr>")
    h.append("</tbody></table>")
    if gf["candidates"]:
        h.append("<h3>候选金手指物件（高频物件名，非确认结论）</h3><div class='grid'>")
        for c in gf["candidates"]:
            h.append(f"<div class='mini'><b>{_esc(c['name'])} × {c['mentions']}</b>"
                     f"<p class='note'>首现第 {c['first_chapter']} 章：{_esc(c['evidence'] or '—')}</p></div>")
        h.append("</div>")
    h.append("</section>")

    # 4 hate supply
    h.append("<section id='s4'><div class='sec-head'><span class='sec-no'>04</span><h2>仇恨供应链</h2></div>")
    h.append(f"<div class='card'><p>命中句 <b>{hs['total_sentences']}</b>；类型线索："
             + _esc("；".join(f"{k} {v}" for k, v in hs["type_counts"].items()) or "—") + "</p>")
    h.append("<p class='note'>高频敌意词：" + _esc("、".join(f"{x['name']}×{x['count']}" for x in hs["top_terms"][:12]) or "—") + "</p></div>")
    h.append("<div class='grid'>")
    for t, evs in hs["evidence_by_type"].items():
        if evs:
            h.append(f"<div class='mini'><b>{_esc(t)}</b><ul>")
            for e in evs[:3]:
                h.append(f"<li class='note'>第{e['chapter_no']}章：{_esc(e['evidence'])}</li>")
            h.append("</ul></div>")
    h.append("</div></section>")

    # 5 currency
    h.append("<section id='s5'><div class='sec-head'><span class='sec-no'>05</span><h2>爽点货币轮转</h2></div>")
    h.append(f"<p class='note'>判断：{'检出多币种轮转' if cur['rotation_detected'] else '未检出明显轮转'}；主导序列："
             f"{_esc(' → '.join(x or '—' for x in cur['dominant_series']))}</p>")
    h.append("<table><thead><tr><th>分段</th><th>主货币</th><th>各币种占比（词频份额）</th></tr></thead><tbody>")
    for r in cur["segments"]:
        shares = "；".join(f"{k} {v}%" for k, v in r["currency_shares"].items())
        h.append(f"<tr><td>{_esc(r['label'])}</td><td><b>{_esc(r['dominant_currency'] or '—')}</b></td><td>{_esc(shares or '—')}</td></tr>")
    h.append("</tbody></table>")
    for r in cur["segments"]:
        if r["dominant_evidence"]:
            h.append(f"<div class='card'><b>{_esc(r['label'])} · {_esc(r['dominant_currency'])} 证据</b><ul>")
            for e in r["dominant_evidence"]:
                h.append(f"<li>{_esc(e)}</li>")
            h.append("</ul></div>")
    h.append("</section>")

    # 6 blueprint
    h.append("<section id='s6'><div class='sec-head'><span class='sec-no'>06</span><h2>章节施工蓝图（可迁移模板）</h2></div>")
    h.append(f"<div class='card'><p class='note'>{_esc(bp['note'])}</p>"
             f"<p>本书章节字数中位：<b>{_esc(bp['base_chars_median'] if bp['base_chars_median'] is not None else '—')}</b>；"
             f"对白占比均值：<b>{_esc(bp['dialogue_ratio_mean'] if bp['dialogue_ratio_mean'] is not None else '—')}</b></p></div>")
    h.append("<div class='spec'><div class='spec-title'>章节施工图（按目标书字数等比缩放）</div>")
    for x in bp["stages"]:
        h.append(f"<div class='spec-row'><div>{_esc(x['range'])}<br><span class='tag'>{_esc(x['task'])}</span></div>"
                 f"<div>{_esc(x['what'])}<br><span class='note'>自检：{_esc(x['check'])}</span></div></div>")
    h.append("</div>")
    h.append("<div class='card'><b>每章开工前五个填空</b><ul>")
    for q in bp["five_questions"]:
        h.append(f"<li>{_esc(q)}</li>")
    h.append("</ul></div>")
    h.append("</section>")

    # 7 critique
    h.append("<section id='s7'><div class='sec-head'><span class='sec-no'>07</span><h2>学与不学 + 版权红线</h2></div><div class='grid'>")
    for title, items in [("值得学 ✅", rep["critique"]["learn"]), ("不要学 ⚠️", rep["critique"]["avoid"]), ("版权红线 🚫", rep["critique"]["redline"])]:
        h.append(f"<div class='mini'><b>{_esc(title)}</b><ul>")
        for x in items:
            h.append(f"<li>{_esc(x)}</li>")
        h.append("</ul></div>")
    h.append("</div></section>")

    # 8 manual
    h.append("<section id='s8'><div class='sec-head'><span class='sec-no'>08</span><h2>人工复核卡</h2></div>")
    if rep["manual"]["cards_valid"]:
        for c in rep["manual"]["cards_valid"]:
            h.append(f"<div class='card'><b>已合并：{_esc(c.get('title', '未命名'))}</b>"
                     f"<pre style='white-space:pre-wrap;font-size:12.5px;background:#f8f6f1;border:1px solid var(--line);padding:10px'>{_esc(json.dumps(c, ensure_ascii=False, indent=2)[:4000])}</pre></div>")
    else:
        h.append("<p class='note'>未提供人工卡。自动结果只是线索；请按 <code>craft-prompt.md</code> 写卡后复跑（<code>--strict</code> 校验）。</p>")
    h.append("</section></main>")
    h.append(f"<footer><div class='wrap'><p>{_esc(m['disclaimer'])}</p></div></footer>")
    h.append("<button class='back' onclick='window.scrollTo({top:0,behavior:\"smooth\"})'>↑ 回到顶部</button>")
    h.append("</body></html>")
    return "\n".join(h)


# ---------------- CLI ----------------
def cmd_scan(args: argparse.Namespace) -> int:
    out_dir = Path(args.out).expanduser()
    rep = analyze(
        source=args.source, book_map_path=args.book_map or "",
        out_dir=out_dir, keywords_arg=args.keywords or "", cards_arg=args.cards or "",
        genre_arg=getattr(args, "genre", "") or "", thresholds_path=getattr(args, "thresholds", "") or "",
    )
    cdir = out_dir / "craft"
    cdir.mkdir(parents=True, exist_ok=True)
    (cdir / "craft-map.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    (cdir / "craft-map.md").write_text(render_md(rep), encoding="utf-8")
    (cdir / "craft-brief.md").write_text(render_brief(rep), encoding="utf-8")
    (cdir / "craft-map.html").write_text(render_html(rep), encoding="utf-8")
    (cdir / "craft-card.template.json").write_text(json.dumps(CARD_TEMPLATE, ensure_ascii=False, indent=2), encoding="utf-8")
    (cdir / "craft-prompt.md").write_text(CARD_PROMPT, encoding="utf-8")
    (cdir / "cards").mkdir(exist_ok=True)
    s = rep["summary"]
    print(f"写作工艺扫描完成：{s['chapters']} 章 | 六步覆盖 {len(s['steps_covered'])}/6 | "
          f"序列候选 {s['sequence_candidates']}（六步全中 {s['full_six_sequences']}）| "
          f"金手指层 {len(s['golden_finger_layers'])}/3 | 仇恨句 {s['hate_sentences']} | "
          f"人工卡 {s['manual_cards_valid']}")
    print(f"输出目录：{cdir}")
    print(f"HTML：{cdir / 'craft-map.html'}")
    print(f"完整报告：{cdir / 'craft-map.md'} | 一页版：{cdir / 'craft-brief.md'}")
    if args.strict:
        if s["manual_cards_invalid"] > 0 or s["manual_cards_valid"] == 0:
            print("STRICT：缺少有效人工卡或存在无效卡，返回 2。", file=sys.stderr)
            return 2
    return 0


def add_craft_subparser(parser: argparse.ArgumentParser) -> None:
    sub = parser.add_subparsers(dest="craft_command", required=True)
    ps = sub.add_parser("scan", help="写作工艺扫描：爽点六步/金手指三层/仇恨供应链/货币轮转/锚点/施工蓝图")
    ps.add_argument("source", help="对标文件或目录")
    ps.add_argument("--book-map", default="", help="book_scan.py 生成的 book-map.json（可选，用于分段与章节基线）")
    ps.add_argument("--out", required=True, help="deep-dive 输出目录")
    ps.add_argument("--keywords", default="", help="逗号分隔：境界名/地名/关键人物/金手指名，用于定位首现章节锚点")
    ps.add_argument("--cards", default="", help="人工卡 JSON 或目录（cards.json / cards/*.json）")
    ps.add_argument("--genre", default="", help="题材 id/中文名/别名，读取 assets/style-thresholds.json 覆盖阈值（省略则尝试读 tags 画像）")
    ps.add_argument("--thresholds", default="", help="自定义 style-thresholds.json 路径")
    ps.add_argument("--strict", action="store_true", help="要求至少 1 张有效人工卡且无无效卡，否则返回 2")


def dispatch_craft(args: argparse.Namespace) -> int:
    if getattr(args, "craft_command", "scan") == "scan":
        return int(cmd_scan(args) or 0)
    return 0