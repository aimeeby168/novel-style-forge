#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""style_gap.py — 换风格诊断卡（v1.1.0 / Skill v3.27.0）

把“换风格”从换几个词，变成可核对的五层 12 项差距表：
  1. 自动读取两个 novel-style-forge 项目的已有产物（book-map / spec / opening / plot /
     characters / martial / combat / craft / entity-index）；
  2. 回到原文抽样章节，自动补齐五感配比、叙述者态度、心理距离、每千字新设定数、
     事件拍点、场景字数、代价词频等代理指标（明确标注“自动代理/待人工复核”）；
  3. 输出 12 项差距分、可迁移性三分法标签、主攻 1–2 层、2–3 条硬指标卡与 2 万字复检流程；
  4. 支持人工覆盖 JSON：数字、分类、三分法标签、主攻层和备注都可人工改写，改写后重新计算。

用法：
  python -X utf8 scripts/style_gap.py template --out "<deep-dive>/style-gap/style-gap-manual.json"
  python -X utf8 scripts/style_gap.py build "<目标风格项目>" "<本人旧作项目>" \
      --out "<目标项目>/deep-dive/style-gap" [--target-chapters 1-3] [--old-chapters 1-3] \
      [--manual style-gap-manual.json] [--target-label 目标风格] [--old-label 本人旧作]

输出：
  <out>/style-gap.json / style-gap.md / style-gap.html
  <out>/style-gap-manual.template.json

边界：
  - 自动指标是体温计，不是文学裁判；代理指标必须人工复核后再当硬指标。
  - 二手拆解稿/摘要里的“爽点、人物弧光”必须回原文重核；本工具优先读原文抽样。
  - 通用规则层零专名；个人口音/角色方言等只作为项目级人工覆盖，不写进通用词表。
"""
from __future__ import annotations

import argparse
import datetime as _dt
import html as _html
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import book_scan as bs

VERSION = "1.1.0"
SCHEMA = "novel-style-forge/style-gap@1"
MANUAL_SCHEMA = "novel-style-forge/style-gap-manual@1"
SKILL_ROOT = Path(__file__).resolve().parent.parent
POLICY_PATH = SKILL_ROOT / "assets" / "style-gap-policy.json"

TZ = _dt.timezone(_dt.timedelta(hours=8))
SENSE_LABELS = {"visual": "视觉", "audio": "听觉", "touch": "体感/触觉", "smell_taste": "嗅觉/味觉"}
SENSE_KEYS = {
    "visual": "sense_visual_share",
    "audio": "sense_audio_share",
    "touch": "sense_touch_share",
    "smell_taste": "sense_smell_taste_share",
}


class StyleGapError(RuntimeError):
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
    data = _load_json(POLICY_PATH, None)
    if not isinstance(data, dict) or not data.get("items"):
        raise StyleGapError(f"读不到策略文件或内容无效：{POLICY_PATH}")
    return data


def _resolve_project(target: str) -> Dict[str, Any]:
    p = Path(target).expanduser().resolve()
    if p.name == "deep-dive" and p.is_dir():
        project, deep = p.parent, p
    elif (p / "deep-dive").is_dir():
        project, deep = p, p / "deep-dive"
    else:
        raise StyleGapError(f"找不到项目或 deep-dive 目录：{p}")
    meta = _load_json(project / "project.json", {}) or {}
    bm = _load_json(project / "book-map" / "book-map.json", {}) or {}
    spec = _load_json(deep / "spec" / "style-spec.json", {}) or {}
    op = _load_json(deep / "opening" / "opening-map.json", {}) or {}

    # 源文定位顺序：project.json -> book-map.source.files -> spec.source -> opening.source
    candidates: List[str] = []
    if isinstance(meta.get("source"), str):
        candidates.append(meta["source"])
    bmsrc = bm.get("source")
    if isinstance(bmsrc, dict):
        for f in bmsrc.get("files") or []:
            if isinstance(f, str):
                candidates.append(f)
    elif isinstance(bmsrc, str):
        candidates.append(bmsrc)
    for obj in (spec, op):
        if isinstance(obj.get("source"), str):
            candidates.append(obj["source"])
    source = ""
    for c in candidates:
        cp = Path(c).expanduser()
        if not cp.is_absolute():
            cp = (project / c)
        if cp.exists():
            source = str(cp.resolve())
            break
    if not source and candidates:
        source = candidates[0]
    label = str(meta.get("name") or bm.get("label") or project.name).strip()
    return {
        "label": label,
        "project_dir": str(project),
        "deep_dive": str(deep),
        "source": source,
        "source_exists": bool(source and Path(source).exists()),
        "book_map": bm,
        "spec": spec,
        "opening": op,
        "plot": _load_json(deep / "plot" / "plot-map.json", {}) or {},
        "characters": _load_json(deep / "characters" / "characters.json", {}) or {},
        "martial": _load_json(deep / "martial" / "martial-map.json", {}) or {},
        "combat": _load_json(deep / "combat" / "combat-map.json", {}) or {},
        "craft": _load_json(deep / "craft" / "craft-map.json", {}) or {},
        "entity_index": _load_json(deep / "entity-index.json", {}) or {},
    }


def _flatten_raw(raw: Any) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    if not isinstance(raw, dict):
        return out
    for group, vals in raw.items():
        if group == "summary" or not isinstance(vals, dict):
            continue
        for k, v in vals.items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                out[k] = v
    return out


def _num(v: Any) -> Optional[float]:
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        f = float(v)
        return f if math.isfinite(f) else None
    return None


def _address_noise(term: str) -> bool:
    if not (2 <= len(term) <= 6):
        return True
    if term in {"什么", "怎么", "这个", "那个", "一个", "多少", "知道", "觉得"}:
        return True
    return False


def extract_auto(pd: Dict[str, Any], policy: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, str], Dict[str, Any], List[str]]:
    """从已有拆解产物抽取全量级指标。返回 values / sources / evidence / warnings。"""
    cat = policy.get("metrics") or {}
    vals: Dict[str, Any] = {}
    src: Dict[str, str] = {}
    ev: Dict[str, Any] = {}
    warnings: List[str] = []

    def put(key: str, value: Any, source: str) -> None:
        if key not in cat or value is None:
            return
        if cat[key].get("unit") != "category":
            f = _num(value)
            if f is None:
                return
            value = f
        else:
            value = str(value).strip()
            if not value:
                return
        vals[key] = value
        src[key] = source

    bm = pd.get("book_map") or {}
    bms = bm.get("summary") or {}
    spec = pd.get("spec") or {}
    flat = _flatten_raw(spec.get("raw_metrics"))

    def pref(key: str, bm_key: Optional[str] = None) -> None:
        if key in flat:
            put(key, flat[key], "style-spec.raw_metrics")
        elif bm_key and bm_key in bms:
            put(key, bms[bm_key], "book-map.summary")

    pref("avg_sentence_chars", "sentence_len_mean")
    pref("short_ratio", "short_sentence_ratio")
    pref("long_ratio", "long_sentence_ratio")
    pref("avg_para_chars", "paragraph_len_mean")
    pref("single_sentence_para_ratio")
    pref("dialogue_ratio", "dialogue_ratio")
    pref("avg_dialogue_chars")
    pref("tag_ratio")
    pref("question_ratio")
    pref("ai_word_per_1000", "ai_adverb_per_1000")
    pref("simile_per_1000", "simile_per_1000")
    pref("colloquial_per_1000")
    pref("narrator_marker_per_1000")
    pref("explanation_ratio")
    pref("first_person_ratio")
    put("exclamation_density", bms.get("exclamation_density"), "book-map.summary")

    op = pd.get("opening") or {}
    auto = ((op.get("score") or {}).get("auto") or {}) if isinstance(op.get("score"), dict) else {}
    for k, key in (("overall", "opening_overall"), ("info", "opening_info"), ("payoff", "opening_payoff"),
                   ("empathy", "opening_empathy"), ("rhythm", "opening_rhythm")):
        put(key, auto.get(k), "opening.score.auto")
    put("info_score", auto.get("info"), "opening.score.auto")
    osum = op.get("summary") or {}
    put("payoff_coverage_pct", osum.get("payoff_coverage_pct"), "opening.summary")

    plot = pd.get("plot") or {}
    psum = plot.get("summary") or {}
    pchs = plot.get("chapters") or []
    if pchs:
        valid = [c for c in pchs if isinstance(c, dict)]
        n = len(valid)
        pay = sum(1 for c in valid if str(c.get("payoff_candidate") or "").strip())
        if pay:
            put("payoff_interval_chapters", round(n / pay, 2), "plot.chapters")
        ints = [_num(c.get("intensity")) for c in valid]
        ints = [x for x in ints if x is not None]
        if ints:
            put("avg_intensity", round(sum(ints) / len(ints), 1), "plot.chapters")
        tp = sum(1 for c in valid if c.get("turning_point"))
        if not tp:
            tp = int(_num(psum.get("turning_points")) or 0)
        if n and tp:
            put("turning_points_per_10_chapters", round(tp / n * 10, 2), "plot.chapters")
    elif psum:
        put("avg_intensity", psum.get("avg_intensity"), "plot.summary")

    # 章末断点：book-map 逐章 ending_type
    chapters = bm.get("chapters") or []
    hooks = Counter()
    for c in chapters:
        if isinstance(c, dict):
            h = str(c.get("ending_type") or c.get("ending_hook") or "").strip()
            if h:
                hooks[h] += 1
    if hooks:
        top, cnt = hooks.most_common(1)[0]
        total = sum(hooks.values())
        put("hook_top", top, "book-map.chapters")
        put("hook_top_share", round(cnt / total, 3), "book-map.chapters")
        ev["hook_distribution"] = [{"type": k, "count": v, "share": round(v / total, 3)} for k, v in hooks.most_common(8)]

    # 人物 / 称呼 / 功能位
    chars = pd.get("characters") or {}
    cs = chars.get("characters") or []
    csum = chars.get("summary") or {}
    total_chars = _num(bms.get("chars")) or _num(psum.get("total_chars")) or 0
    if cs:
        nchar = int(_num(csum.get("characters")) or len(cs))
        if total_chars:
            put("named_characters_per_100k_chars", round(nchar / total_chars * 100000, 2), "characters.summary")
        mentions = [_num(c.get("mentions")) for c in cs if isinstance(c, dict)]
        mentions = [x for x in mentions if x is not None and x > 0]
        if mentions:
            mentions.sort(reverse=True)
            put("top10_mention_share", round(sum(mentions[:10]) / sum(mentions), 3), "characters.mentions")
        suffixes = tuple(policy.get("address_suffixes") or [])
        terms = set()
        for c in cs:
            if not isinstance(c, dict):
                continue
            voice = c.get("voice") if isinstance(c.get("voice"), dict) else {}
            for t in (voice.get("address_terms") or []):
                t = str(t).strip()
                if _address_noise(t):
                    continue
                if not suffixes or any(t.endswith(s) for s in suffixes):
                    terms.add(t)
        put("address_terms_unique", len(terms), "characters.voice")
        if terms:
            ev["address_terms_sample"] = sorted(terms)[:16]
        if cs:
            cov = sum(1 for c in cs if isinstance(c, dict) and c.get("role_labels")) / len(cs)
            put("role_label_coverage", round(cov, 3), "characters.role_labels")

    # 武学 / 打斗 / 工艺
    msum = (pd.get("martial") or {}).get("summary") or {}
    if msum and total_chars:
        arts = _num(msum.get("arts")) or 0
        manuals = _num(msum.get("manuals")) or 0
        factions = _num(msum.get("factions")) or 0
        if (arts + manuals + factions) > 0:
            put("system_density_per_100k", round((arts + manuals + factions) / total_chars * 100000, 2), "martial.summary")
    csum2 = (pd.get("combat") or {}).get("summary") or {}
    scenes = _num(csum2.get("scenes")) or 0
    flags = csum2.get("flag_counts") if isinstance(csum2.get("flag_counts"), dict) else {}
    no_cost = _num(flags.get("no_cost"))
    if scenes and no_cost is not None:
        put("combat_no_cost_ratio", round(no_cost / scenes, 3), "combat.summary.flag_counts")
    craft_sum = (pd.get("craft") or {}).get("summary") or {}
    if craft_sum:
        ev["currency_rotation"] = bool(craft_sum.get("currency_rotation"))

    if not flat and not bms:
        warnings.append(f"{pd['label']}：缺少 book-map/spec 基础统计，部分指标将缺席")
    return vals, src, ev, warnings


def _parse_chapter_spec(spec: str, max_n: int) -> List[int]:
    s = (spec or "").strip()
    if not s:
        return [1, 2, 3]
    nums: List[int] = []
    m = re.fullmatch(r"(\d+)\s*[-–~]\s*(\d+)", s)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        if b < a:
            a, b = b, a
        nums = list(range(a, b + 1))
    else:
        for part in re.split(r"[,，、\s]+", s):
            if part.isdigit():
                nums.append(int(part))
    out: List[int] = []
    for x in nums:
        if x > 0 and x not in out:
            out.append(x)
    return out[:max(1, max_n)]


def _count_words(text: str, words: Iterable[str]) -> int:
    return sum(text.count(w) for w in set(w for w in words if w))


def _tier_sample_chapters(pd: Dict[str, Any], tier: str) -> str:
    """按抽样档位给 style_gap 自动选章：3=开篇+中段+80%；10/30=全书均匀布点。"""
    source = pd.get("source") or ""
    if not source or not Path(source).exists():
        return ""
    try:
        _f, rows = bs.load_book([source])
        nos = sorted({int(r.get("chapter_no") or 0) for r in rows if int(r.get("chapter_no") or 0)})
    except Exception:
        return ""
    if not nos:
        return ""
    n = len(nos)
    if tier == "10" and n > 10:
        picks = [nos[round(i * (n - 1) / 9)] for i in range(10)]
    elif tier == "30" and n > 30:
        picks = [nos[round(i * (n - 1) / 29)] for i in range(30)]
    elif tier == "3" and n > 3:
        picks = [nos[0], nos[n // 2], nos[min(n - 1, round((n - 1) * 0.8))]]
    else:
        picks = nos[: (3 if tier == "3" else 10 if tier == "10" else 30)]
    out: List[int] = []
    for x in picks:
        if x not in out:
            out.append(x)
    return ",".join(str(x) for x in out)


def _narrator_brief(deep: str) -> Optional[Dict[str, Any]]:
    """读取可选子卡 narrator-profile.json，压缩成 style_gap 可嵌入的摘要。"""
    p = Path(deep) / "narrator-profile" / "narrator-profile.json"
    data = _load_json(p, None)
    if not isinstance(data, dict):
        return None
    # narrator-profile.json 是“报告外壳 + target/old 两份 profile”；单项目也把主卡放在 target
    if not isinstance(data.get("dimensions"), dict) and isinstance(data.get("target"), dict):
        data = data["target"]
    if not isinstance(data, dict) or not isinstance(data.get("dimensions"), dict):
        return None
    dims: Dict[str, Any] = {}
    for did, d in data["dimensions"].items():
        if not isinstance(d, dict):
            continue
        if "main" in d:
            val = str(d.get("main") or "") + (" + " + "/".join(d.get("aux") or []) if d.get("aux") else "")
        else:
            val = str(d.get("value") or "")
        dims[str(did)] = {
            "name": d.get("name", did), "group": d.get("group", ""), "group_name": d.get("group_name", ""),
            "icon": d.get("icon", ""), "value": val, "source": d.get("source", "auto"),
            "note": d.get("note", ""), "evidence": d.get("evidence", ""),
        }
    return {
        "label": data.get("label", ""),
        "page": "narrator-profile/narrator-profile.html",
        "generated_at": data.get("generated_at", ""),
        "source": "narrator-profile.json",
        "manual_used": bool((data.get("manual") or {}).get("used")),
        "heat": data.get("heat") or {},
        "taboos": data.get("taboos") or [],
        "dimensions": dims,
        "fixed_assets": data.get("fixed_assets") or [],
    }


def _narrator_compare(target_deep: str, old_deep: str) -> Dict[str, Any]:
    tb = _narrator_brief(target_deep)
    ob = _narrator_brief(old_deep)
    rows: List[Dict[str, Any]] = []
    if tb and ob:
        order = list(tb["dimensions"].keys())
        for did in order:
            td = tb["dimensions"].get(did) or {}
            od = ob["dimensions"].get(did) or {}
            rows.append({
                "id": did, "name": td.get("name") or od.get("name") or did,
                "group": td.get("group") or od.get("group") or "",
                "group_name": td.get("group_name") or od.get("group_name") or "",
                "icon": td.get("icon") or od.get("icon") or "",
                "target": td.get("value", ""), "old": od.get("value", ""),
                "same": td.get("value", "") == od.get("value", ""),
                "target_note": td.get("note", ""), "old_note": od.get("note", ""),
            })
    return {
        "available": bool(tb or ob),
        "both": bool(tb and ob),
        "target": tb,
        "old": ob,
        "rows": rows,
        "diff_count": sum(1 for r in rows if not r["same"]),
        "same_count": sum(1 for r in rows if r["same"]),
        "note": "叙述者态度 14 维来自可选子卡 narrator-profile；缺一侧则只显示已生成的一侧，完整对照请对两个项目分别运行 narrator_profile.py。",
    }


def extract_sample(pd: Dict[str, Any], chapters_spec: str, policy: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, str], Dict[str, Any], Dict[str, Any], List[str]]:
    """回原文抽样章节，计算自动代理指标。"""
    vals: Dict[str, Any] = {}
    src: Dict[str, str] = {}
    ev: Dict[str, Any] = {}
    warnings: List[str] = []
    meta: Dict[str, Any] = {
        "requested": chapters_spec or "1-3",
        "chapters": [],
        "titles": [],
        "chars": 0,
        "source_found": bool(pd.get("source_exists")),
        "source_name": Path(pd["source"]).name if pd.get("source") else "",
        "proxy_metrics": [],
        "origin_verified": False,
    }
    source = pd.get("source") or ""
    if not source or not Path(source).exists():
        warnings.append(f"{pd['label']}：源文不可读，无法抽样回原文核验；文本类代理指标留空，请用 --manual 补齐或先恢复源文路径")
        return vals, src, ev, meta, warnings
    try:
        _files, rows = bs.load_book([source])
    except Exception as e:
        warnings.append(f"{pd['label']}：读取源文失败（{e}），文本类代理指标留空")
        return vals, src, ev, meta, warnings
    by_no: Dict[int, Dict[str, Any]] = {}
    for r in rows:
        no = int(r.get("chapter_no") or 0)
        if no and no not in by_no:
            by_no[no] = r
    max_n = int(policy.get("max_sample_chapters") or 12)
    wanted = _parse_chapter_spec(chapters_spec or policy.get("default_sample") or "1-3", max_n)
    picked = [by_no[n] for n in wanted if n in by_no]
    missing = [n for n in wanted if n not in by_no]
    if missing:
        warnings.append(f"{pd['label']}：抽样章节不存在：{missing}")
    if not picked:
        picked = rows[:min(3, len(rows))]
        wanted = [int(r.get("chapter_no") or 0) for r in picked]
        warnings.append(f"{pd['label']}：指定章节未命中，已回落为开头 {wanted}")
    if not picked:
        warnings.append(f"{pd['label']}：未抽到任何章节正文")
        return vals, src, ev, meta, warnings
    meta["chapters"] = [int(r.get("chapter_no") or 0) for r in picked]
    meta["titles"] = [str(r.get("title") or "") for r in picked]
    meta["origin_verified"] = True

    def put(key: str, value: Any) -> None:
        if key not in (policy.get("metrics") or {}) or value is None:
            return
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            value = round(float(value), 3)
        vals[key] = value
        src[key] = "style-gap-sample"

    texts: List[str] = []
    chapter_chars: List[int] = []
    for r in picked:
        t = str(r.get("text") or "")
        texts.append(t)
        chapter_chars.append(len(re.sub(r"\s+", "", t)))
    text = "\n".join(texts)
    chars = max(1, sum(chapter_chars))
    meta["chars"] = chars

    # 1) 五感通道配比
    lex = policy.get("sensory_lexicon") or {}
    counts = {ch: _count_words(text, words) for ch, words in lex.items()}
    total_sense = sum(counts.values())
    ev["sense_counts"] = counts
    if total_sense:
        for ch, key in SENSE_KEYS.items():
            put(key, counts.get(ch, 0) / total_sense)
        dom = max(counts.items(), key=lambda kv: kv[1])[0]
        put("dominant_sense", SENSE_LABELS.get(dom, dom))
        ev["sensory_note"] = "按通用感官词表在抽样章节中计次，属代理口径；战斗/专业语境需人工复核"
    meta["proxy_metrics"].extend(["sense_visual_share", "sense_audio_share", "sense_touch_share",
                                  "sense_smell_taste_share", "dominant_sense"])

    # 2) 叙述者态度初判
    att_lex = policy.get("attitude_lexicon") or {}
    att_hits = {k: _count_words(text, words) / chars * 1000 for k, words in att_lex.items()}
    ev["attitude_hits_per_1000"] = {k: round(v, 2) for k, v in att_hits.items()}
    best_k, best_v = max(att_hits.items(), key=lambda kv: kv[1]) if att_hits else ("", 0.0)
    if best_v < 0.8:
        label = "冷眼旁观/客观白描"
        conf = 0.45
    else:
        label = {"sarcasm": "调侃/反讽", "sentimental": "煽情/共情", "intervention": "说书人插话/解释"}.get(best_k, best_k)
        conf = min(0.85, round(0.5 + best_v / 10.0, 2))
    put("narrative_attitude", label)
    ev["attitude_confidence"] = conf
    ev["attitude_note"] = "自动初判，需人工读样章复核（置信度 %.2f）" % conf
    meta["proxy_metrics"].append("narrative_attitude")

    # 3) 心理距离（内心独白标记/千字 -> 0–100）
    inner = _count_words(text, policy.get("inner_markers") or []) / chars * 1000
    put("inner_monologue_per_1000", inner)
    idx = min(100.0, inner / 8.0 * 100.0)
    put("psych_distance_index", idx)
    if idx >= 60:
        plabel = "贴身独白"
    elif idx >= 30:
        plabel = "中等贴近"
    else:
        plabel = "外部观察"
    put("psychological_distance", plabel)
    meta["proxy_metrics"].extend(["inner_monologue_per_1000", "psych_distance_index", "psychological_distance"])

    # 4) 每千字新设定实体数（用实体索引中的设定类实体在抽样正文中命中）
    ent = pd.get("entity_index") or {}
    ents = ent.get("entities") if isinstance(ent.get("entities"), list) else []
    setting_types = set(policy.get("setting_entity_types") or [])
    names: List[Tuple[str, int]] = []
    seen = set()
    for e in ents:
        if not isinstance(e, dict) or e.get("type") not in setting_types:
            continue
        name = str(e.get("name") or "").strip()
        if len(name) < 2 or name in seen:
            continue
        seen.add(name)
        mentions = int(_num(e.get("mentions")) or 0)
        names.append((name, mentions))
    if names:
        found = [(n, m) for n, m in names if n in text]
        put("info_density_per_1000", len(found) / chars * 1000)
        ev["setting_entities_hit"] = [n for n, _ in sorted(found, key=lambda x: -x[1])[:10]]
        ev["info_density_note"] = "抽样章节内命中的设定类实体去重数/千字；不区分首次出现与旧设定复述，需人工复核"
    else:
        warnings.append(f"{pd['label']}：缺少 entity-index 设定实体，每千字新设定数留空")
    meta["proxy_metrics"].append("info_density_per_1000")

    # 5) 事件拍点 / 单场景字数（代理）
    cue_re = re.compile("|".join(re.escape(x) for x in (policy.get("event_cues") or []) if x)) if policy.get("event_cues") else None
    shift_re = re.compile("|".join(re.escape(x) for x in (policy.get("scene_shift_cues") or []) if x)) if policy.get("scene_shift_cues") else None
    beats = 0
    scenes = 0
    for t in texts:
        if cue_re:
            sents = [s.strip() for s in re.split(r"(?<=[。！？!?…])", t) if s.strip()]
            beats += sum(1 for s in sents if cue_re.search(s))
        paras = [p.strip() for p in re.split(r"\n+", t) if p.strip()]
        scenes += 1 + (sum(1 for p in paras if shift_re.search(p)) if shift_re else 0)
    if beats:
        put("event_beats_per_chapter", beats / len(picked))
    if scenes:
        put("scene_chars_mean", chars / scenes)
    ev["event_scene_note"] = f"抽样 {len(picked)} 章：事件拍点 {beats} 个、估计场景 {scenes} 个；代理口径，需人工抽读复核"
    meta["proxy_metrics"].extend(["event_beats_per_chapter", "scene_chars_mean"])

    # 6) 代价/消耗词频
    cost_hits = _count_words(text, policy.get("cost_lexicon") or [])
    put("cost_mentions_per_100k", cost_hits / chars * 100000)
    ev["cost_hits"] = cost_hits
    meta["proxy_metrics"].append("cost_mentions_per_100k")
    return vals, src, ev, meta, warnings


def _manual_template(policy: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "schema": MANUAL_SCHEMA,
        "note": "只填需要人工复核/覆盖的项；数字直接写数字（比率可写 0.35 或 35%），分类写文本；留空表示沿用自动值。",
        "target": {
            "narrative_attitude": "",
            "dominant_sense": "",
            "psychological_distance": "",
            "upgrade_cost_clarity": ""
        },
        "old": {
            "narrative_attitude": "",
            "dominant_sense": "",
            "psychological_distance": "",
            "upgrade_cost_clarity": ""
        },
        "overrides": {"target": {}, "old": {}},
        "transfer_overrides": {},
        "focus_layers": [],
        "focus_items": [],
        "notes": {},
        "hard_indicators": []
    }


def _apply_manual(pd_key: str, vals: Dict[str, Any], src: Dict[str, str],
                  manual: Optional[Dict[str, Any]], policy: Dict[str, Any], warnings: List[str]) -> None:
    if not manual:
        return
    cat = policy.get("metrics") or {}

    def set_val(k: str, raw: Any, where: str) -> None:
        if raw is None or raw == "":
            return
        if k not in cat:
            warnings.append(f"人工覆盖：未知指标键 {k}（{where}），已忽略")
            return
        unit = cat[k].get("unit")
        if unit == "category":
            v = str(raw).strip()
        else:
            if isinstance(raw, str):
                s = raw.strip().replace(",", "")
                if s.endswith("%"):
                    try:
                        v = float(s[:-1]) / 100.0
                    except ValueError:
                        warnings.append(f"人工覆盖：{k} 不是数字（{raw!r}），已忽略")
                        return
                else:
                    try:
                        v = float(s)
                    except ValueError:
                        warnings.append(f"人工覆盖：{k} 不是数字（{raw!r}），已忽略")
                        return
            else:
                v = _num(raw)
                if v is None:
                    warnings.append(f"人工覆盖：{k} 不是数字（{raw!r}），已忽略")
                    return
        vals[k] = v
        src[k] = "manual"

    flat = manual.get(pd_key) if isinstance(manual.get(pd_key), dict) else {}
    for k, v in flat.items():
        set_val(k, v, f"{pd_key}.{k}")
    nested = ((manual.get("overrides") or {}).get(pd_key) or {}) if isinstance(manual.get("overrides"), dict) else {}
    if isinstance(nested, dict):
        for item_id, d in nested.items():
            if isinstance(d, dict):
                for k, v in d.items():
                    set_val(k, v, f"{pd_key}.{item_id}.{k}")


def _fmt_value(value: Any, unit: str, digits: Optional[int] = None) -> str:
    if value is None:
        return "—"
    if unit == "category":
        return str(value)
    try:
        f = float(value)
    except Exception:
        return str(value)
    if unit == "ratio":
        pct = f * 100.0
        d = 1 if digits is None and abs(pct - round(pct)) > 0.05 else 0
        return f"{pct:.{d}f}%"
    if unit == "pct":
        d = 1 if digits is None and abs(f - round(f)) > 0.05 else 0
        return f"{f:.{d}f}%"
    if unit == "score":
        return f"{f:.0f}" if abs(f - round(f)) < 0.05 else f"{f:.1f}"
    if digits is not None:
        return f"{f:.{digits}f}"
    if abs(f - round(f)) < 0.05:
        return str(int(round(f)))
    return f"{f:.2f}".rstrip("0").rstrip(".")


def _gap_score(tv: Any, ov: Any, unit: str, floor: float = 1.0) -> Optional[float]:
    if tv is None or ov is None:
        return None
    if unit == "category":
        return 0.0 if str(tv) == str(ov) else 70.0
    t, o = _num(tv), _num(ov)
    if t is None or o is None:
        return None
    diff = abs(t - o)
    if unit == "score":
        g = diff
    elif unit == "ratio":
        g = diff * 100.0
    elif unit == "pct":
        g = diff
    else:
        denom = max(abs(t), abs(o), float(floor or 1.0))
        g = diff / denom * 100.0 if denom else 0.0
    return round(max(0.0, min(100.0, g)), 1)


def _threshold_indicator(row: Dict[str, Any], closure: float) -> Optional[Dict[str, Any]]:
    unit = row["unit"]
    if row["status"] != "ok":
        return None
    t, o = row["target"], row["old"]
    if unit == "category":
        if str(t) == str(o):
            return None
        return {
            "text": f"{row['label']}对齐「{t}」（旧作「{o}」）",
            "operator": "=", "value": t, "unit": unit, "old": o, "target": t,
        }
    tf, of = _num(t), _num(o)
    if tf is None or of is None or abs(tf - of) < 1e-9:
        return None
    if tf > of:
        op = "≥"
        th = of + closure * (tf - of)
    else:
        op = "≤"
        th = of + closure * (tf - of)
    if unit == "ratio":
        v = th * 100.0
        s = f"{v:.1f}".rstrip("0").rstrip(".")
        text = f"{row['label']} {op} {s}%（旧作 {_fmt_value(of, 'ratio')} → 目标 {_fmt_value(tf, 'ratio')}）"
    elif unit == "pct":
        s = f"{th:.1f}".rstrip("0").rstrip(".")
        text = f"{row['label']} {op} {s}%（旧作 {_fmt_value(of, 'pct')} → 目标 {_fmt_value(tf, 'pct')}）"
    elif unit == "score":
        s = f"{th:.0f}" if abs(th - round(th)) < 0.5 else f"{th:.1f}"
        text = f"{row['label']} {op} {s} 分（旧作 {_fmt_value(of, 'score')} → 目标 {_fmt_value(tf, 'score')}）"
    elif unit == "chars":
        s = f"{th:.0f}" if row.get("key") in ("avg_sentence_chars", "avg_para_chars") else f"{th:.0f}"
        text = f"{row['label']} {op} {s} 字（旧作 {_fmt_value(of, 'chars')} → 目标 {_fmt_value(tf, 'chars')}）"
    elif unit == "per1000":
        s = f"{th:.1f}"
        text = f"{row['label']} {op} {s}/千字（旧作 {_fmt_value(of, 'per1000')}/千字 → 目标 {_fmt_value(tf, 'per1000')}/千字）"
    elif unit == "per100k":
        s = f"{th:.1f}"
        text = f"{row['label']} {op} {s}/10万字（旧作 {_fmt_value(of, 'per100k')}/10万字 → 目标 {_fmt_value(tf, 'per100k')}/10万字）"
    else:
        s = f"{th:.1f}".rstrip("0").rstrip(".")
        text = f"{row['label']} {op} {s}（旧作 {_fmt_value(of, unit)} → 目标 {_fmt_value(tf, unit)}）"
    return {"text": text, "operator": op, "value": round(th, 3), "unit": unit, "old": of, "target": tf}


def compare(target_pd: Dict[str, Any], old_pd: Dict[str, Any], target_vals: Dict[str, Any], old_vals: Dict[str, Any],
            target_src: Dict[str, str], old_src: Dict[str, str], target_ev: Dict[str, Any], old_ev: Dict[str, Any],
            sample_meta_t: Dict[str, Any], sample_meta_o: Dict[str, Any], manual: Optional[Dict[str, Any]],
            policy: Dict[str, Any], labels: Dict[str, str], warnings: List[str],
            focus_layers_arg: Optional[str] = None,
            genre_ctx: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    cat = policy.get("metrics") or {}
    items_out: List[Dict[str, Any]] = []
    for item in policy.get("items") or []:
        rows: List[Dict[str, Any]] = []
        gaps: List[float] = []
        for mk in item.get("metrics") or []:
            meta = cat.get(mk) or {}
            unit = str(meta.get("unit") or "count")
            tv = target_vals.get(mk)
            ov = old_vals.get(mk)
            status = "ok"
            if tv is None and ov is None:
                status = "missing_both"
            elif tv is None:
                status = "missing_target"
            elif ov is None:
                status = "missing_old"
            row: Dict[str, Any] = {
                "key": mk, "label": meta.get("label") or mk, "unit": unit,
                "target": tv, "old": ov,
                "target_text": _fmt_value(tv, unit), "old_text": _fmt_value(ov, unit),
                "source_target": target_src.get(mk, ""), "source_old": old_src.get(mk, ""),
                "status": status,
            }
            if status == "ok":
                g = _gap_score(tv, ov, unit, float(meta.get("floor") or 1.0))
                row["gap_score"] = g
                if g is not None:
                    gaps.append(float(g))
                if unit == "ratio" and _num(tv) is not None and _num(ov) is not None:
                    row["delta_pp"] = round(abs(float(tv) - float(ov)) * 100.0, 1)
                elif unit != "category" and _num(tv) is not None and _num(ov) is not None:
                    row["delta"] = round(float(tv) - float(ov), 3)
            else:
                row["gap_score"] = None
            rows.append(row)
        top = sorted(gaps, reverse=True)[:2]
        score = round(sum(top) / len(top), 1) if top else 0.0
        if not gaps:
            level = "数据不足"
        elif score >= 60:
            level = "大"
        elif score >= 30:
            level = "中"
        elif score > 0:
            level = "小"
        else:
            level = "一致"
        tags = list(item.get("transfer_tags") or [])
        notes = ""
        if manual and isinstance(manual.get("notes"), dict):
            notes = str(manual.get("notes", {}).get(item.get("id")) or "")
        items_out.append({
            "id": item.get("id"), "no": item.get("no"), "layer": item.get("layer"),
            "icon": item.get("icon"), "title": item.get("title"), "question": item.get("question"),
            "common_misjudgment": item.get("common_misjudgment"),
            "transfer_tags": tags, "transfer_note": item.get("transfer_note", ""),
            "metrics": rows, "score": score, "gap_level": level,
            "available_metrics": len(gaps), "missing_metrics": len(rows) - len(gaps),
            "status": "ok" if gaps else "insufficient", "note": notes,
        })

    # 人工覆盖三分法标签
    if manual and isinstance(manual.get("transfer_overrides"), dict):
        by_id = {x["id"]: x for x in items_out}
        valid_tags = set((policy.get("transferability") or {}).keys())
        for iid, tag in (manual.get("transfer_overrides") or {}).items():
            if iid not in by_id:
                warnings.append(f"人工覆盖：未知核对项 {iid}（transfer_overrides），已忽略")
                continue
            tags = tag if isinstance(tag, list) else [tag]
            clean = [str(t) for t in tags if str(t) in valid_tags]
            bad = [str(t) for t in tags if str(t) not in valid_tags]
            if bad:
                warnings.append(f"人工覆盖：{iid} 的三分法标签无效 {bad}，已忽略无效项")
            if clean:
                by_id[iid]["transfer_tags"] = clean

    # 五层汇总（P1：题材加权；layer_score = 层内项均分 × 题材层权重，raw_score 保留原值便于解释）
    genre_weights = (genre_ctx or {}).get("weights") or {}
    layered = False
    layers_out: List[Dict[str, Any]] = []
    for layer in policy.get("layers") or []:
        lid = layer.get("id")
        li = [x for x in items_out if x.get("layer") == lid]
        raw_lscore = round(sum(float(x["score"]) for x in li) / len(li), 1) if li else 0.0
        w = float(genre_weights.get(lid, 1.0) or 1.0)
        w = max(0.1, min(3.0, w))
        if abs(w - 1.0) > 1e-9:
            layered = True
        lscore = round(raw_lscore * w, 1)
        layers_out.append({
            "id": lid, "name": layer.get("name"), "icon": layer.get("icon"), "desc": layer.get("desc"),
            "raw_score": raw_lscore, "weight": round(w, 2), "score": lscore, "items": [x["id"] for x in li],
            "top_item": max(li, key=lambda x: float(x["score"]))["title"] if li else "",
        })

    # 主攻层：手动优先，否则自动取差距最大的 1–2 层
    max_layers = int(policy.get("max_focus_layers") or 2)
    layer_by_name = {}
    for l in layers_out:
        layer_by_name[l["id"]] = l
        layer_by_name[l["name"]] = l
    manual_layers: List[str] = []
    if focus_layers_arg:
        manual_layers = [x.strip() for x in re.split(r"[,，、]+", focus_layers_arg) if x.strip()]
    if not manual_layers and manual and isinstance(manual.get("focus_layers"), list):
        manual_layers = [str(x).strip() for x in manual.get("focus_layers") if str(x).strip()]
    override_layers = bool(manual_layers)
    selected_layers: List[Dict[str, Any]] = []
    if manual_layers:
        for name in manual_layers:
            l = layer_by_name.get(name)
            if not l:
                warnings.append(f"主攻层人工指定：未知层 {name!r}，已忽略")
            elif l not in selected_layers:
                selected_layers.append(l)
        if len(selected_layers) > max_layers:
            warnings.append(f"主攻层最多 {max_layers} 层，已截断为：{'、'.join(l['name'] for l in selected_layers[:max_layers])}")
            selected_layers = selected_layers[:max_layers]
    if not selected_layers:
        ranked = sorted(layers_out, key=lambda x: -float(x["score"]))
        if ranked and ranked[0]["score"] > 0:
            selected_layers = [ranked[0]]
            if len(ranked) > 1 and ranked[1]["score"] >= max(8.0, 0.6 * float(ranked[0]["score"])):
                selected_layers.append(ranked[1])
    layer_ids = [l["id"] for l in selected_layers]

    # 主攻项：人工优先；否则在每个主攻层里取差距最大的 1–2 项
    manual_items: List[str] = []
    if manual and isinstance(manual.get("focus_items"), list):
        manual_items = [str(x).strip() for x in manual.get("focus_items") if str(x).strip()]
    item_by_id = {x["id"]: x for x in items_out}
    focus_items: List[Dict[str, Any]] = []
    if manual_items:
        for iid in manual_items:
            it = item_by_id.get(iid)
            if not it:
                warnings.append(f"主攻项人工指定：未知核对项 {iid!r}，已忽略")
            elif it not in focus_items:
                focus_items.append(it)
        if len(focus_items) > 3:
            warnings.append("主攻项最多 3 项，已截断")
            focus_items = focus_items[:3]
    else:
        # 两个主攻层各取最强项；只有一个主攻层时取该层前 2 项
        if len(layer_ids) == 2:
            for lid in layer_ids:
                cand = [x for x in items_out if x["layer"] == lid and float(x["score"]) > 0]
                cand.sort(key=lambda x: -float(x["score"]))
                if cand:
                    focus_items.append(cand[0])
        else:
            cand = [x for x in items_out if x["layer"] in layer_ids and float(x["score"]) > 0]
            cand.sort(key=lambda x: -float(x["score"]))
            focus_items = cand[:min(2, len(cand))]

    ranked_all = sorted(items_out, key=lambda x: -float(x["score"]))
    if selected_layers:
        if override_layers:
            reason = "人工指定主攻层（最多 2 层）：" + "、".join(
                f"{l['name']} {l['score']}" for l in selected_layers)
        else:
            if layered:
                gname = (genre_ctx or {}).get("name") or (genre_ctx or {}).get("id") or "题材"
                reason = f"自动按「{gname}」题材加权层分排序（层内均分×题材权重），取差距最大的 1–2 层：" + "、".join(
                    f"{l['name']} {l['score']}（{l['raw_score']}×{l['weight']}）" for l in selected_layers)
            else:
                reason = "自动按五层均分排序，取差距最大的 1–2 层：" + "、".join(
                    f"{l['name']} {l['score']}" for l in selected_layers)
            if len(selected_layers) == 1:
                reason += "（第 2 层差距未达主层的 60% 阈值，本轮不动）"
    else:
        reason = "五层差距都很小（最高 0），本轮不需要大改，只做局部微调。"

    # 硬指标卡：最多 3 条；优先数值型，其次分类型；同指标不重复
    closure = float(policy.get("target_closure") or 0.75)
    max_ind = int(policy.get("max_hard_indicators") or 3)
    hard: List[Dict[str, Any]] = []
    used_metrics = set()
    if manual and isinstance(manual.get("hard_indicators"), list):
        for h in manual.get("hard_indicators"):
            s = str(h or "").strip()
            if s:
                hard.append({"text": s, "item_id": "manual", "item_title": "人工指定", "metric": "", "manual": True})
        hard = hard[:max_ind]
    if not hard:
        for it in focus_items:
            if len(hard) >= max_ind:
                break
            rows = [r for r in it.get("metrics") or [] if r.get("status") == "ok" and r.get("gap_score") is not None
                    and (cat.get(r.get("key")) or {}).get("hard", True)]
            rows.sort(key=lambda r: -float(r.get("gap_score") or 0))
            numeric = [r for r in rows if r.get("unit") != "category"]
            cats = [r for r in rows if r.get("unit") == "category"]
            picked_here = 0
            for r in numeric + cats:
                if len(hard) >= max_ind:
                    break
                if r["key"] in used_metrics:
                    continue
                if float(r.get("gap_score") or 0) <= 0:
                    continue
                ind = _threshold_indicator(r, closure)
                if not ind:
                    continue
                used_metrics.add(r["key"])
                hard.append({
                    "text": ind["text"], "item_id": it["id"], "item_title": it["title"],
                    "metric": r["key"], "metric_label": r["label"], "operator": ind["operator"],
                    "value": ind["value"], "unit": r["unit"], "old": r["old"], "target": r["target"],
                    "text_target": r["target_text"], "text_old": r["old_text"], "manual": False,
                })
                picked_here += 1
                if picked_here >= 2:
                    break

    transferability = {}
    for k, v in (policy.get("transferability") or {}).items():
        transferability[k] = {"name": v.get("name"), "icon": v.get("icon"), "action": v.get("action"), "desc": v.get("desc")}
    transferability["items"] = {x["id"]: x["transfer_tags"] for x in items_out}

    recheck_t = bool(sample_meta_t.get("origin_verified"))
    recheck_o = bool(sample_meta_o.get("origin_verified"))
    report = {
        "schema": SCHEMA,
        "version": VERSION,
        "tool": "style_gap.py",
        "skill_version": "3.27.0",
        "generated_at": _now(),
        "labels": {"target": labels["target"], "old": labels["old"]},
        "target": {"label": target_pd["label"], "project_dir": target_pd["project_dir"], "deep_dive": target_pd["deep_dive"], "source_name": Path(target_pd["source"]).name if target_pd.get("source") else ""},
        "old": {"label": old_pd["label"], "project_dir": old_pd["project_dir"], "deep_dive": old_pd["deep_dive"], "source_name": Path(old_pd["source"]).name if old_pd.get("source") else ""},
        "sample": {"target": sample_meta_t, "old": sample_meta_o},
        "focus": {
            "layers": [{"id": l["id"], "name": l["name"], "icon": l["icon"], "score": l["score"]} for l in selected_layers],
            "layer_ids": layer_ids,
            "items": [{"id": x["id"], "title": x["title"], "score": x["score"], "layer": x["layer"]} for x in focus_items],
            "item_ids": [x["id"] for x in focus_items],
            "reason": reason, "override": override_layers, "max_layers": max_layers,
        },
        "items": items_out,
        "layers": layers_out,
        "ranked_items": [{"id": x["id"], "title": x["title"], "score": x["score"], "gap_level": x["gap_level"]} for x in ranked_all],
        "hard_indicators": hard,
        "workflow": policy.get("workflow") or [],
        "transferability": transferability,
        "evidence": {"target": target_ev, "old": old_ev},
        "warnings": warnings,
        "source_recheck": {
            "target_origin_verified": recheck_t,
            "old_origin_verified": recheck_o,
            "all_verified": recheck_t and recheck_o,
            "note": "抽样程序已读取原文；二手拆解稿/摘要里的爽点、人物弧光必须回原文重核，不能直接当结论。",
        },
        "manual": {
            "used": bool(manual),
            "overrides": manual or {},
            "template": _manual_template(policy),
        },
    }
    return report


def _render_md(rep: Dict[str, Any]) -> str:
    L: List[str] = []
    L.append(f"# 换风格诊断卡 · {rep['labels']['target']} × {rep['labels']['old']}")
    L.append("")
    L.append(f"> style_gap.py v{rep['version']}（Skill v{rep['skill_version']}） · {rep['generated_at']}（北京时间）")
    L.append(f"> 目标风格：{rep['target']['label']} ｜ 旧作：{rep['old']['label']}")
    gctx = rep.get("genre_profile") or {}
    if gctx.get("id"):
        w_txt = "、".join(f"{k}×{v}" for k, v in (gctx.get("weights") or {}).items())
        L.append(f"> 题材加权：{gctx.get('name')}（{gctx.get('id')}）｜ 五层权重 {w_txt}（层分 = 层内均分 × 权重；raw_score 保留原值）")
    L.append("")
    L.append("## 结论：本轮只主攻 1–2 层")
    L.append("")
    focus = rep["focus"]
    if focus["layers"]:
        for l in focus["layers"]:
            L.append(f"- **主攻层 {l['icon']} {l['name']}**（差距分 {l['score']}）")
    else:
        L.append("- 五层差距都很小，本轮不需要大改。")
    if focus["items"]:
        L.append("- 主攻项：" + "、".join(f"{x['title']}（{x['score']}）" for x in focus["items"]))
    L.append(f"- 判定理由：{focus['reason']}")
    if rep["warnings"]:
        L.append("- 警告：" + "；".join(rep["warnings"][:8]))
    L.append("")
    L.append("### 硬指标卡（2–3 条，75% 差距收敛线）")
    L.append("")
    if rep["hard_indicators"]:
        for i, h in enumerate(rep["hard_indicators"], 1):
            L.append(f"{i}. {h['text']}")
    else:
        L.append("（暂无硬指标：数据不足或差距为 0；可先补人工覆盖 JSON）")
    L.append("")
    L.append("> 复检：写满 2 万字再复查同一张卡；前 5000 字别扭是换挡，不要急着推翻方向。")
    L.append("")
    L.append("## 五层 12 项差距表")
    L.append("")
    L.append("| # | 层 | 核对项 | 差距分 | 差距 | 本轮 | 三分法 | 最大差距子指标 |")
    L.append("|---|---|---|---|---|---|---|---|")
    layer_name = {l["id"]: l["name"] for l in rep["layers"]}
    focus_ids = set(focus["item_ids"])
    for it in rep["items"]:
        rows = sorted([r for r in it["metrics"] if r.get("gap_score") is not None], key=lambda r: -float(r["gap_score"]))
        biggest = ""
        if rows:
            r = rows[0]
            biggest = f"{r['label']}：目标 {r['target_text']} / 旧作 {r['old_text']}（{r['gap_score']}）"
        tags = "、".join((rep["transferability"].get(t) or {}).get("name", t) for t in it["transfer_tags"])
        L.append(f"| {it['no']} | {it['icon']} {layer_name.get(it['layer'], it['layer'])} | {it['title']} | {it['score']} | {it['gap_level']} | "
                 f"{'✅ 动刀' if it['id'] in focus_ids else '—'} | {tags} | {biggest} |")
    L.append("")
    L.append("## 子指标明细")
    L.append("")
    L.append("| 核对项 | 子指标 | 目标 | 旧作 | 差距分 | 来源（目标/旧作） |")
    L.append("|---|---|---|---|---|---|")
    for it in rep["items"]:
        for r in it["metrics"]:
            L.append(f"| {it['title']} | {r['label']} | {r['target_text']} | {r['old_text']} | "
                     f"{r['gap_score'] if r['gap_score'] is not None else '—'} | {r['source_target'] or '—'} / {r['source_old'] or '—'} |")
    L.append("")
    L.append("## 可迁移性三分法")
    L.append("")
    for k in ("must_keep", "replaceable_shell", "personal_signature"):
        v = rep["transferability"].get(k) or {}
        L.append(f"- **{v.get('icon','')} {v.get('name','')}**（{v.get('action','')}）：{v.get('desc','')}")
    L.append("")
    for it in rep["items"]:
        tags = "、".join((rep["transferability"].get(t) or {}).get("name", t) for t in it["transfer_tags"])
        L.append(f"- {it['no']}. {it['title']} → {tags}：{it['transfer_note']}")
    L.append("")
    np = rep.get("narrator_profile") or {}
    if np.get("available"):
        L.append("## 叙述者态度 14 维对照（可选子卡）")
        L.append("")
        if np.get("both"):
            L.append("| 组 | 维度 | 目标风格 | 旧作 | 差异 |")
            L.append("|---|---|---|---|---|")
            for r in np.get("rows") or []:
                L.append(f"| {r['group']} {r['group_name']} | {r['icon']} {r['name']} | {r['target'] or '—'} | {r['old'] or '—'} | {'—' if r['same'] else '🔁 不同'} |")
            L.append("")
            L.append(f"- 14 维中 {np.get('diff_count', 0)} 项不同；完整证据与人工覆盖见两个项目 `deep-dive/narrator-profile/narrator-profile.html`。")
        else:
            side = "target" if np.get("target") else "old"
            brief = np.get(side) or {}
            L.append(f"- 仅找到一侧子卡：**{brief.get('label', '—')}**（{side}）；完整对照请对两个项目分别运行 `narrator_profile.py build`。")
        for side, label in (("target", rep["labels"]["target"]), ("old", rep["labels"]["old"])):
            b = np.get(side)
            if b and b.get("taboos"):
                L.append(f"- ⚠️ {label} 组合禁忌：" + "；".join(x.get("title", "") for x in b["taboos"]))
        L.append("")
    else:
        L.append("> 可选深化：运行 `deep_dive.py narrator-profile build <本项目> [--old <旧作>]` 可展开 14 维叙述者态度规格卡（本报告会自动引用其结果）。")
        L.append("")
    L.append("## 五步落地流程（含 2 万字复检）")
    L.append("")
    for s in rep.get("workflow") or []:
        L.append(f"{s.get('step')}. **{s.get('name')}**：{s.get('desc')}")
    L.append("")
    L.append("## 抽样与数据口径")
    L.append("")
    for key, label in (("target", rep["labels"]["target"]), ("old", rep["labels"]["old"])):
        sm = rep["sample"][key]
        L.append(f"- {label}：抽样章节 {sm.get('chapters') or '—'}（{sm.get('chars', 0)} 字），原文可读：{'是' if sm.get('origin_verified') else '否'}；"
                 f"代理指标：{'、'.join(sm.get('proxy_metrics') or []) or '无'}")
    L.append(f"- 源文复核：{rep['source_recheck']['note']}")
    L.append("- 自动代理指标只作体温计，不替代人工读章；数值为 0 或缺失时不参与差距分。")
    L.append("")
    L.append("## 人工覆盖与复跑")
    L.append("")
    L.append("```bash")
    L.append('python -X utf8 scripts/style_gap.py template --out "<deep-dive>/style-gap/style-gap-manual.json"')
    L.append('python -X utf8 scripts/style_gap.py build "<目标项目>" "<旧作项目>" --out "<deep-dive>/style-gap" --manual "<manual.json>"')
    L.append("```")
    L.append("")
    L.append("> 版权红线：不复制原书原句、独创比喻、整段描写；引用单条 ≤30 字并标注章节。学结构参数，不洗稿。")
    L.append("")
    return "\n".join(L)


def _render_html(rep: Dict[str, Any]) -> str:
    layers = rep["layers"]
    layer_name = {l["id"]: l for l in layers}
    focus_ids = set(rep["focus"]["item_ids"])
    focus_layer_ids = set(rep["focus"]["layer_ids"])
    max_item_score = max([float(x["score"]) for x in rep["items"]] + [1.0])

    def fmt_tags(tags: List[str]) -> str:
        out = []
        for t in tags:
            v = rep["transferability"].get(t) or {}
            out.append(f'<span class="tag tag-{_esc(t)}">{_esc(v.get("icon",""))} {_esc(v.get("name", t))}</span>')
        return "".join(out)

    cards = []
    for it in rep["items"]:
        rows_html = []
        for r in it["metrics"]:
            g = r.get("gap_score")
            gtxt = "—" if g is None else f"{g:.1f}"
            bar_w = 0 if g is None else max(2, min(100, int(round(float(g)))))
            st = r.get("status")
            if st != "ok":
                st_cls = "bad"
                st_txt = {"missing_both": "两侧缺数据", "missing_target": "目标缺数据", "missing_old": "旧作缺数据"}.get(st, st)
            else:
                st_cls = "ok" if (g or 0) < 30 else ("mid" if (g or 0) < 60 else "hot")
                st_txt = "已比对"
            rows_html.append(
                f"<tr><td>{_esc(r['label'])}</td>"
                f"<td class='num'>{_esc(r['target_text'])}</td>"
                f"<td class='num'>{_esc(r['old_text'])}</td>"
                f"<td class='gapcell'><span class='gaptext'>{gtxt}</span><span class='minibarbg'><i class='minibar {st_cls}' style='width:{bar_w}%'></i></span></td>"
                f"<td class='src'>{_esc(r['source_target'] or '—')}<br>{_esc(r['source_old'] or '—')}</td></tr>"
            )
        big = [r for r in it["metrics"] if r.get("gap_score") is not None]
        big.sort(key=lambda r: -float(r["gap_score"]))
        big_txt = ""
        if big:
            r = big[0]
            big_txt = f"最大差距：{_esc(r['label'])}（目标 {_esc(r['target_text'])} / 旧作 {_esc(r['old_text'])}）"
        note_html = f"<p class='note'>📝 人工备注：{_esc(it['note'])}</p>" if it.get("note") else ""
        cards.append(f"""
<article class="item-card {'focus' if it['id'] in focus_ids else ''}" data-layer="{_esc(it['layer'])}" data-focus="{'1' if it['id'] in focus_ids else '0'}" data-score="{it['score']}">
  <div class="item-head">
    <div><span class="ino">{it['no']}</span><span class="iicon">{_esc(it['icon'])}</span><h3>{_esc(it['title'])}</h3>
      <span class="chip layer">{_esc(layer_name.get(it['layer'],{}).get('icon',''))} {_esc(layer_name.get(it['layer'],{}).get('name',it['layer']))}</span>
      {'<span class="chip cut">✅ 本轮动刀</span>' if it['id'] in focus_ids else '<span class="chip idle">— 本轮不动</span>'}
    </div>
    <div class="scorebox {'hot' if it['score']>=60 else ('mid' if it['score']>=30 else 'low')}"><b>{it['score']}</b><span>差距分 · {_esc(it['gap_level'])}</span></div>
  </div>
  <p class="q">量什么：{_esc(it['question'])}</p>
  <p class="misjudge">⚠️ 常见误判：{_esc(it['common_misjudgment'])}</p>
  <div class="tags">{fmt_tags(it['transfer_tags'])}</div>
  {f'<p class="bigtxt">{big_txt}</p>' if big_txt else ''}
  <details {'open' if it['id'] in focus_ids else ''}><summary>展开 {len(it['metrics'])} 个子指标对照</summary>
  <div class="tablewrap"><table><thead><tr><th>子指标</th><th>目标风格</th><th>旧作</th><th>差距分</th><th>数据来源<br>目标 / 旧作</th></tr></thead>
  <tbody>{''.join(rows_html)}</tbody></table></div></details>
  <p class="note">{_esc(it['transfer_note'])}</p>
  {note_html}
</article>""")

    layer_cards = []
    for l in layers:
        layer_cards.append(
            f"<div class='layer-card {'focus' if l['id'] in focus_layer_ids else ''}' data-layer='{_esc(l['id'])}'>"
            f"<div class='licon'>{_esc(l['icon'])}</div><div><b>{_esc(l['name'])}</b><p>{_esc(l['desc'])}</p>"
            f"<div class='lscore'><span style='width:{min(100, max(2, int(l['score'])))}%'></span></div>"
            f"<small>层差距分 {l['score']}（层内均分 {l.get('raw_score', l['score'])} × 权重 {l.get('weight', 1.0)}）｜ 最大项：{_esc(l.get('top_item','—'))}</small></div></div>"
        )

    focus_layers_html = "".join(
        f"<div class='focus-pill'>{_esc(l['icon'])} {_esc(l['name'])} <b>{l['score']}</b></div>" for l in rep["focus"]["layers"]
    ) or "<div class='focus-pill muted'>五层差距都很小，本轮无需大改</div>"
    focus_items_txt = "、".join(f"{x['title']}（{x['score']}）" for x in rep["focus"]["items"]) or "—"

    hard_html = "".join(f"<li><span class='hnum'>{i}</span><span>{_esc(h['text'])}</span></li>"
                       for i, h in enumerate(rep["hard_indicators"], 1)) or "<li>暂无硬指标：数据不足或差距为 0；可在人工覆盖 JSON 里补数字或手动指定。</li>"
    hard_copy = "\n".join(f"{i}. {h['text']}" for i, h in enumerate(rep["hard_indicators"], 1)) or "（暂无硬指标）"

    warnings_html = ""
    if rep["warnings"]:
        warnings_html = "<div class='warnbox'><b>⚠️ 数据提醒</b><ul>" + "".join(f"<li>{_esc(w)}</li>" for w in rep["warnings"]) + "</ul></div>"
    recheck = rep["source_recheck"]
    recheck_html = (
        f"<div class='recheck {'ok' if recheck['all_verified'] else 'warnbox'}'>"
        f"<b>{'✅ 原文抽样已执行' if recheck['all_verified'] else '⚠️ 原文未完整核验'}</b>"
        f"<span>{_esc(recheck['note'])}</span></div>"
    )

    workflow_html = "".join(
        f"<li><span class='stepno'>{_esc(s.get('step'))}</span><div><b>{_esc(s.get('name'))}</b><p>{_esc(s.get('desc'))}</p></div></li>"
        for s in (rep.get("workflow") or [])
    )
    transfer_cards = []
    for k in ("must_keep", "replaceable_shell", "personal_signature"):
        v = rep["transferability"].get(k) or {}
        transfer_cards.append(
            f"<div class='tr-card tr-{_esc(k)}'><div class='tri'>{_esc(v.get('icon',''))}</div>"
            f"<h3>{_esc(v.get('name',''))}</h3><div class='tact'>{_esc(v.get('action',''))}</div><p>{_esc(v.get('desc',''))}</p></div>"
        )
    mapping_html = "".join(
        f"<div class='maprow'><b>{it['no']} {_esc(it['title'])}</b>{fmt_tags(it['transfer_tags'])}<span>{_esc(it['transfer_note'])}</span></div>"
        for it in rep["items"]
    )
    np = rep.get("narrator_profile") or {}
    if np.get("available"):
        np_rows_html = ""
        if np.get("both"):
            trs = []
            for r in np.get("rows") or []:
                trs.append(
                    f"<tr class='{'diffrow' if not r['same'] else ''}'><td>{_esc(r['group'])} {_esc(r['group_name'])}</td>"
                    f"<td>{_esc(r['icon'])} {_esc(r['name'])}</td><td>{_esc(r['target'] or '—')}</td>"
                    f"<td>{_esc(r['old'] or '—')}</td><td>{'🔁 不同' if not r['same'] else '—'}</td></tr>"
                )
            np_rows_html = (
                f"<div class='tablewrap'><table><thead><tr><th>组</th><th>维度</th><th>{_esc(rep['labels']['target'])}</th>"
                f"<th>{_esc(rep['labels']['old'])}</th><th>差异</th></tr></thead><tbody>{''.join(trs)}</tbody></table></div>"
                f"<p class='note'>14 维中 <b>{np.get('diff_count', 0)}</b> 项不同；完整证据、人工定稿与组合禁忌见两个项目 <code>deep-dive/narrator-profile/narrator-profile.html</code>。</p>"
            )
        else:
            side = "target" if np.get("target") else "old"
            brief = np.get(side) or {}
            np_rows_html = (
                f"<p class='note'>仅找到一侧子卡：<b>{_esc(brief.get('label', '—'))}</b>（{side}）；"
                f"对两个项目分别运行 <code>deep_dive.py narrator-profile build &lt;项目&gt; [--old &lt;旧作&gt;]</code> 可生成完整 14 维对照。</p>"
            )
        taboos_li = []
        for side in ("target", "old"):
            b = np.get(side)
            if b and b.get("taboos"):
                for x in b["taboos"]:
                    taboos_li.append(
                        f"<div class='warnbox'><b>🚫 {_esc(rep['labels'][side])} · {_esc(x.get('title', ''))}</b>：{_esc(x.get('desc', ''))}</div>"
                    )
        narrator_html = (
            "<section class='panel'>"
            "<h2>🎙️ 叙述者态度 14 维对照（可选子卡）</h2>"
            + np_rows_html + "".join(taboos_li) +
            "</section>"
        )
    else:
        narrator_html = ""
    sample_rows = []
    for key, label in (("target", rep["labels"]["target"]), ("old", rep["labels"]["old"])):
        sm = rep["sample"][key]
        sample_rows.append(
            f"<tr><td>{_esc(label)}</td><td>{_esc('、'.join(str(x) for x in (sm.get('chapters') or [])) or '—')}</td>"
            f"<td class='num'>{sm.get('chars', 0)}</td><td>{'✅ 已读原文' if sm.get('origin_verified') else '⚠️ 未读到原文'}</td>"
            f"<td class='src'>{_esc('、'.join(sm.get('proxy_metrics') or []) or '—')}</td></tr>"
        )
    manual_json = json.dumps(rep["manual"]["template"], ensure_ascii=False, indent=2).replace("</", "<\\/")
    hard_json = json.dumps(hard_copy, ensure_ascii=False).replace("</", "<\\/")
    focus_layers_json = json.dumps("、".join(f"{l['name']} {l['score']}" for l in rep["focus"]["layers"]) or "—", ensure_ascii=False).replace("</", "<\\/")
    focus_items_json = json.dumps(focus_items_txt, ensure_ascii=False).replace("</", "<\\/")
    reason_json = json.dumps(rep["focus"]["reason"], ensure_ascii=False).replace("</", "<\\/")

    css = r"""
:root{--ink:#1f2933;--muted:#6b7280;--line:#ded4c2;--paper:#f7f2e8;--card:#fffdf8;--accent:#7c4a2d;--gold:#a87932;--ok:#1f7a4d;--warn:#b45309;--bad:#b91c1c;--blue:#2c5f8a}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:linear-gradient(180deg,#f8f3e9 0%,#f3ecdf 100%);color:var(--ink);font-family:"Noto Sans SC","PingFang SC","Microsoft YaHei",system-ui,sans-serif;line-height:1.7}
.wrap{max-width:1180px;margin:0 auto;padding:22px 16px 64px}
header{background:linear-gradient(135deg,#241a14 0%,#5a3622 52%,#8a5a2e 100%);color:#fff7e8;border-radius:20px;padding:26px 26px 22px;box-shadow:0 14px 34px rgba(70,40,15,.22);position:relative;overflow:hidden}
header:after{content:"🎭";position:absolute;right:22px;top:14px;font-size:74px;opacity:.13}
header h1{margin:0 0 8px;font-size:27px;letter-spacing:.5px}
header p{margin:4px 0;font-size:13px;color:#f1dfc7}
.vs{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-top:12px}
.vs .pill{background:rgba(255,255,255,.12);border:1px solid rgba(255,255,255,.24);border-radius:999px;padding:5px 12px;font-size:13px}
.vs .arrow{font-weight:800;color:#ffd79a}
.stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin:14px 0}
.stat{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px 14px}
.stat b{display:block;font-size:22px;color:var(--accent);line-height:1.3}
.stat span{font-size:12px;color:var(--muted)}
.panel{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:18px 18px 16px;margin:14px 0;box-shadow:0 4px 14px rgba(90,60,25,.05)}
h2{margin:0 0 12px;font-size:19px;color:#4b2f1c;border-left:5px solid var(--gold);padding-left:10px}
h3{margin:0 0 6px;font-size:16px;color:#4b2f1c}
.focus-grid{display:grid;grid-template-columns:1.2fr .8fr;gap:14px}
.focus-box{background:linear-gradient(135deg,#fff7e8,#fbf0d9);border:1px solid #e8d3ad;border-radius:14px;padding:14px}
.focus-pills{display:flex;flex-wrap:wrap;gap:8px;margin:8px 0 10px}
.focus-pill{background:#fff;border:1px solid #e2cda8;border-radius:999px;padding:5px 12px;font-size:13px;color:#5b3a24}
.focus-pill b{color:#b45309}
.focus-pill.muted{color:var(--muted)}
.focus-meta{font-size:13px;color:#5d4a3b;margin:6px 0}
.hardcard{background:#231a14;color:#ffefd2;border-radius:14px;padding:14px 16px;position:relative}
.hardcard ol{margin:8px 0 0;padding:0;list-style:none;display:grid;gap:8px}
.hardcard li{display:flex;gap:8px;align-items:flex-start;font-size:14px}
.hnum{flex:0 0 22px;height:22px;border-radius:50%;background:#c98a3c;color:#1f130b;font-weight:800;display:inline-flex;align-items:center;justify-content:center;font-size:12px}
.copybtn{background:#e7b56b;color:#2b1b0e;border:0;border-radius:9px;padding:7px 12px;font-weight:800;cursor:pointer;font-size:12.5px}
.copybtn:hover{background:#f4c985}
.copybtn.ghost{background:transparent;color:#ffefd2;border:1px solid #8a6a45}
.hardcard .copybtn{margin-top:10px}
.warnbox{background:#fff7e8;border:1px solid #f0c78a;border-left:5px solid #d97706;border-radius:10px;padding:10px 12px;font-size:13px;margin:10px 0}
.warnbox ul{margin:6px 0 0;padding-left:18px}
.recheck{display:flex;gap:10px;flex-wrap:wrap;align-items:center;background:#eef8f1;border:1px solid #a8d8b9;border-radius:10px;padding:9px 12px;font-size:13px;margin:10px 0;color:#185c3a}
.recheck.warnbox{background:#fff7e8;color:#8a4b08;border-color:#f0c78a}
.layer-grid{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:9px}
.layer-card{border:1px solid var(--line);border-radius:12px;padding:10px;background:#fdfaf4;display:flex;gap:8px}
.layer-card.focus{border-color:#d18f3c;background:#fff3dc;box-shadow:0 0 0 2px rgba(209,143,60,.12)}
.licon{font-size:22px;line-height:1.2}
.layer-card b{font-size:13.5px}.layer-card p{margin:2px 0;font-size:11.5px;color:var(--muted);min-height:34px}
.lscore{height:6px;background:#eadfcd;border-radius:99px;overflow:hidden;margin:5px 0 3px}
.lscore span{display:block;height:100%;background:linear-gradient(90deg,#d6a35a,#b45309);border-radius:99px}
.layer-card small{font-size:11px;color:#7a6655}
.toolbar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:6px 0 12px;position:sticky;top:6px;z-index:5;background:rgba(255,253,248,.94);backdrop-filter:blur(6px);padding:8px;border:1px solid var(--line);border-radius:12px}
.fbtn{border:1px solid var(--line);background:#fff;border-radius:999px;padding:5px 11px;font-size:12.5px;cursor:pointer;color:#4b3a2d}
.fbtn.on{background:#7c4a2d;color:#fff;border-color:#7c4a2d}
.toggle{font-size:12.5px;color:#4b3a2d;display:flex;align-items:center;gap:5px;margin-left:auto}
.hint{font-size:12px;color:var(--muted);margin:0 0 10px}
.item-card{background:var(--card);border:1px solid var(--line);border-left:5px solid #d9c7ab;border-radius:14px;padding:14px 16px;margin:10px 0;transition:.18s}
.item-card.focus{border-left-color:#c47a24;background:#fffaf0;box-shadow:0 5px 18px rgba(150,95,35,.10)}
.item-head{display:flex;justify-content:space-between;gap:10px;align-items:flex-start}
.item-head>div:first-child{display:flex;flex-wrap:wrap;align-items:center;gap:7px}
.item-head h3{font-size:16.5px;margin:0}
.ino{width:24px;height:24px;border-radius:8px;background:#efe1ca;color:#633f24;font-weight:800;display:inline-flex;align-items:center;justify-content:center;font-size:12px}
.iicon{font-size:18px}
.chip{font-size:11.5px;border-radius:999px;padding:2px 8px;background:#f1e7d8;color:#65452c}
.chip.cut{background:#ffe6bf;color:#9a4a05;font-weight:700}
.chip.idle{background:#efeae2;color:#8a7d70}
.scorebox{text-align:right;flex:0 0 86px}
.scorebox b{display:block;font-size:24px;line-height:1.2}
.scorebox span{font-size:11px;color:var(--muted)}
.scorebox.hot b{color:#b91c1c}.scorebox.mid b{color:#b45309}.scorebox.low b{color:#1f7a4d}
.q{margin:8px 0 3px;font-size:13.5px}
.misjudge{margin:0 0 8px;font-size:12.5px;color:#8a4b08;background:#fff7e8;border-radius:8px;padding:5px 8px;display:inline-block}
.tags{display:flex;flex-wrap:wrap;gap:6px;margin:4px 0 8px}
.tag{font-size:11.5px;border-radius:999px;padding:2px 9px;border:1px solid transparent}
.tag-must_keep{background:#e8f4ff;color:#1e5481;border-color:#b9d8f2}
.tag-replaceable_shell{background:#f3efe7;color:#6b5747;border-color:#dccfbd}
.tag-personal_signature{background:#fff0e4;color:#9a4b17;border-color:#f1c7a6}
.bigtxt{margin:2px 0 8px;font-size:12.5px;color:#5b4a3d;font-weight:600}
details{border-top:1px dashed var(--line);padding-top:7px;margin-top:4px}
summary{cursor:pointer;font-size:12.5px;color:var(--accent);font-weight:700;user-select:none}
.tablewrap{overflow-x:auto;margin-top:8px}
table{width:100%;border-collapse:collapse;font-size:12.5px}
th,td{border:1px solid var(--line);padding:6px 7px;text-align:left;vertical-align:top}
th{background:#f5ecdd;color:#513620;font-weight:700}
tr:nth-child(even) td{background:#fdfaf4}
td.num{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}
td.src{font-size:10.5px;color:var(--muted);white-space:nowrap}
.gapcell{white-space:nowrap;min-width:92px}
.gaptext{display:inline-block;width:30px;font-weight:700;font-variant-numeric:tabular-nums}
.minibarbg{display:inline-block;width:48px;height:7px;background:#eadfcd;border-radius:99px;overflow:hidden;vertical-align:middle}
.minibar{display:block;height:100%;border-radius:99px;background:#d6a35a}
.minibar.mid{background:#c47a24}.minibar.hot{background:#b91c1c}.minibar.bad{background:#b8aa99}
.note{font-size:12px;color:var(--muted);margin:7px 0 0}
.tr-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}
.tr-card{border-radius:13px;padding:13px;border:1px solid var(--line)}
.tr-must_keep{background:#eef7ff;border-color:#b9d8f2}
.tr-replaceable_shell{background:#f7f3eb;border-color:#dccfbd}
.tr-personal_signature{background:#fff3e9;border-color:#f1c7a6}
.tri{font-size:24px}.tr-card h3{margin:4px 0 2px}
.tact{font-size:12px;font-weight:800;color:#7c4a2d;margin-bottom:4px}
.tr-card p{margin:0;font-size:12px;color:#5f5146}
.maprow{display:flex;flex-wrap:wrap;gap:7px;align-items:center;border-bottom:1px dashed var(--line);padding:7px 0;font-size:12.5px}
.maprow>span:last-child{color:var(--muted);flex-basis:100%}
.flow{display:grid;gap:9px;margin:0;padding:0;list-style:none}
.flow li{display:flex;gap:10px;align-items:flex-start;background:#fdfaf4;border:1px solid var(--line);border-radius:11px;padding:9px 11px}
.stepno{flex:0 0 25px;height:25px;border-radius:50%;background:#7c4a2d;color:#fff;font-weight:800;display:inline-flex;align-items:center;justify-content:center;font-size:12px}
.flow b{font-size:13.5px}.flow p{margin:2px 0 0;font-size:12.5px;color:#5f5146}
details.manual summary{font-size:13px}
pre{background:#231a14;color:#ffe7c4;border-radius:10px;padding:12px;overflow:auto;font-size:12px;line-height:1.55}
footer{text-align:center;color:#8a7867;font-size:12px;margin-top:22px}
@media(max-width:900px){.stats{grid-template-columns:repeat(2,1fr)}.focus-grid{grid-template-columns:1fr}.layer-grid{grid-template-columns:repeat(2,1fr)}.tr-grid{grid-template-columns:1fr}}
@media(max-width:560px){.wrap{padding:12px 10px 48px}header{padding:20px 16px}.stats{grid-template-columns:1fr 1fr}.layer-grid{grid-template-columns:1fr}.item-head{flex-direction:column}.scorebox{text-align:left}.toggle{margin-left:0}.toolbar{position:static}}
@media print{.toolbar,.copybtn{display:none}body{background:#fff}.item-card{break-inside:avoid}details{display:block}}
"""
    html_text = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"/><meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>换风格诊断卡 · {_esc(rep['labels']['target'])} × {_esc(rep['labels']['old'])}</title>
<style>{css}</style></head>
<body><div class="wrap">
<header>
  <h1>🎭 换风格诊断卡</h1>
  <p>五层 12 项量化对照 · 可迁移性三分法 · 只主攻差距最大的 1–2 层 · 2–3 条硬指标卡</p>
  <div class="vs"><span class="pill">🎯 {_esc(rep['labels']['target'])}：{_esc(rep['target']['label'])}</span><span class="arrow">⇄</span><span class="pill">📜 {_esc(rep['labels']['old'])}：{_esc(rep['old']['label'])}</span></div>
  <p>style_gap.py v{_esc(rep['version'])}（Skill v{_esc(rep['skill_version'])}） · {_esc(rep['generated_at'])}（北京时间）</p>
</header>

<div class="stats">
  <div class="stat"><b>{len(rep['focus']['layers'])}</b><span>本轮主攻层（最多 2）</span></div>
  <div class="stat"><b>{len(rep['focus']['items'])}</b><span>本轮主攻项</span></div>
  <div class="stat"><b>{len(rep['hard_indicators'])}</b><span>硬指标（2–3 条）</span></div>
  <div class="stat"><b>{'✅ 已回原文' if recheck['all_verified'] else '⚠️ 待核验'}</b><span>源文抽样复核</span></div>
</div>
{recheck_html}
{warnings_html}

<section class="panel">
  <h2>🧭 本轮结论：只主攻 1–2 层</h2>
  <div class="focus-grid">
    <div class="focus-box">
      <div class="focus-pills">{focus_layers_html}</div>
      <div class="focus-meta"><b>主攻项：</b>{_esc(focus_items_txt)}</div>
      <div class="focus-meta"><b>判定理由：</b>{_esc(rep['focus']['reason'])}</div>
      <div class="focus-meta">🚫 同时换五层容易四不像；其余层本轮保持不动，先看差距最大处的收益。</div>
      <button class="copybtn" onclick="copyFocus(this)">📋 复制本轮结论</button>
    </div>
    <div class="hardcard">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px"><b>🎯 硬指标卡 · 75% 差距收敛线</b><span style="font-size:11px;color:#d8b98f">最多 3 条</span></div>
      <ol>{hard_html}</ol>
      <button class="copybtn ghost" onclick="copyHard(this)">📋 复制硬指标卡</button>
    </div>
  </div>
</section>

<section class="panel">
  <h2>🧱 五层差距雷达（层差距分）</h2>
  <div class="layer-grid">{''.join(layer_cards)}</div>
</section>

<section class="panel">
  <h2>📊 五层 12 项逐项对照</h2>
  <p class="hint">差距分 0–100：数值项按归一化差距，分类项不一致记 70；每项取差距最大的 2 个子指标均值。点击卡片展开子指标。
  <button class="copybtn" style="margin-left:6px" onclick="toggleAll(true)">全部展开</button>
  <button class="copybtn ghost" style="color:#5b3a24;border-color:#d6c3a7" onclick="toggleAll(false)">全部收起</button></p>
  <div class="toolbar">
    <button class="fbtn on" data-f="all" onclick="filterLayer('all',this)">全部 12 项</button>
    {''.join(f'<button class="fbtn" data-f="{_esc(l["id"])}" onclick="filterLayer(\'{_esc(l["id"])}\',this)">{_esc(l["icon"])} {_esc(l["name"])}</button>' for l in layers)}
    <label class="toggle"><input type="checkbox" id="focusOnly" onchange="applyFilters()"/> 只看本轮动刀项</label>
  </div>
  <div id="itemList">{''.join(cards)}</div>
</section>

<section class="panel">
  <h2>🛡️ 可迁移性三分法</h2>
  <div class="tr-grid">{''.join(transfer_cards)}</div>
  <h3 style="margin-top:14px">12 项归类</h3>
  <div>{mapping_html}</div>
</section>

{narrator_html}

<section class="panel">
  <h2>🚀 换风格五步落地流程（含 2 万字复检）</h2>
  <ol class="flow">{workflow_html}</ol>
  <p class="note">⏱️ 前 5000 字别扭是手在换挡，不是方向错了；写满 2 万字用同一张卡复测。</p>
</section>

<section class="panel">
  <h2>🔬 抽样与数据口径</h2>
  <div class="tablewrap"><table><thead><tr><th>角色</th><th>抽样章节</th><th>抽样字数</th><th>原文核验</th><th>自动代理指标</th></tr></thead>
  <tbody>{''.join(sample_rows)}</tbody></table></div>
  <p class="note">自动代理指标（五感/叙述态度/心理距离/新设定密度/事件拍点/场景字数/代价词频）由抽样正文启发式估算，只作体温计，必须人工复核后再定稿；数字缺失或为 0 时不计入差距分。拆书稿或摘要里的“爽点、人物弧光”必须回原文重核。</p>
</section>

<section class="panel">
  <h2>✍️ 人工覆盖与复跑</h2>
  <p class="hint">自动值不准时，复制下面模板到 <code>style-gap-manual.json</code>，只改要改的项（数字/分类/三分法标签/主攻层/备注），再带 <code>--manual</code> 复跑即可重算。</p>
  <details class="manual"><summary>展开人工覆盖 JSON 模板（可复制）</summary>
    <pre id="manualPre">{_esc(manual_json)}</pre>
    <button class="copybtn" onclick="copyManual(this)">📋 复制人工覆盖模板</button>
  </details>
  <details class="manual" style="margin-top:8px"><summary>复跑命令</summary>
    <pre>python -X utf8 scripts/style_gap.py build "{_esc(rep['target']['project_dir'])}" "{_esc(rep['old']['project_dir'])}" --out "{_esc(rep['target']['deep_dive'])}/style-gap" --manual "style-gap-manual.json"</pre>
  </details>
</section>

<footer>novel-style-forge · style_gap.py v{_esc(rep['version'])} · 自包含 HTML5 + CSS3 + 原生 JavaScript，无外部依赖<br/>
不复制原书原句/独创比喻/整段描写；引用单条 ≤30 字并标注章节。学结构参数，不洗稿。</footer>
</div>
<script>
const HARD_TEXT = {hard_json};
const FOCUS_LAYERS = {focus_layers_json};
const FOCUS_ITEMS = {focus_items_json};
const FOCUS_REASON = {reason_json};
const MANUAL_TEXT = document.getElementById('manualPre').textContent;
async function copyText(t, btn){{
  try{{ await navigator.clipboard.writeText(t); }}
  catch(e){{
    const ta=document.createElement('textarea'); ta.value=t; document.body.appendChild(ta); ta.select();
    try{{document.execCommand('copy');}}catch(_){{}} ta.remove();
  }}
  if(btn){{ const old=btn.textContent; btn.textContent='✅ 已复制'; setTimeout(()=>btn.textContent=old,1400); }}
}}
function copyHard(btn){{ copyText(HARD_TEXT, btn); }}
function copyFocus(btn){{ copyText('主攻层：'+FOCUS_LAYERS+'\\n主攻项：'+FOCUS_ITEMS+'\\n理由：'+FOCUS_REASON, btn); }}
function copyManual(btn){{ copyText(MANUAL_TEXT, btn); }}
function filterLayer(id, btn){{
  window.__layer = id;
  document.querySelectorAll('.fbtn').forEach(b=>b.classList.remove('on'));
  if(btn) btn.classList.add('on');
  applyFilters();
}}
function applyFilters(){{
  const only = document.getElementById('focusOnly').checked;
  const layer = window.__layer || 'all';
  document.querySelectorAll('.item-card').forEach(c=>{{
    const okLayer = layer==='all' || c.dataset.layer===layer;
    const okFocus = !only || c.dataset.focus==='1';
    c.style.display = (okLayer && okFocus) ? '' : 'none';
  }});
}}
function toggleAll(open){{ document.querySelectorAll('.item-card details').forEach(d=>d.open=open); }}
</script>
</body></html>"""
    return html_text


def build_report(target: str, old: str, out: Optional[str] = None, target_chapters: str = "", old_chapters: str = "",
                 manual_path: Optional[str] = None, labels: Optional[Dict[str, str]] = None,
                 focus_layers_arg: Optional[str] = None, write: bool = True, sample_tier: str = "") -> Dict[str, Any]:
    policy = _policy()
    labels = labels or {}
    t_label = (labels.get("target") or "目标风格").strip()
    o_label = (labels.get("old") or "本人旧作").strip()
    tpd = _resolve_project(target)
    opd = _resolve_project(old)
    warnings: List[str] = []
    if sample_tier:
        sample_tier = str(sample_tier).strip()
        if sample_tier not in ("3", "10", "30"):
            warnings.append(f"--sample-tier={sample_tier!r} 不支持（可选 3/10/30）；已回退默认抽样")
        else:
            if not target_chapters:
                picked = _tier_sample_chapters(tpd, sample_tier)
                if picked:
                    target_chapters = picked
            if not old_chapters:
                picked = _tier_sample_chapters(opd, sample_tier)
                if picked:
                    old_chapters = picked

    out_dir = Path(out).expanduser().resolve() if out else (Path(tpd["deep_dive"]) / "style-gap")
    manual: Optional[Dict[str, Any]] = None
    if not manual_path:
        # 约定：把 style-gap-manual.json 放在输出目录即可自动生效
        auto_mp = out_dir / "style-gap-manual.json"
        if auto_mp.is_file():
            manual_path = str(auto_mp)
    if manual_path:
        mp = Path(manual_path).expanduser().resolve()
        if not mp.is_file():
            raise StyleGapError(f"找不到人工覆盖文件：{mp}")
        manual = _load_json(mp, None)
        if not isinstance(manual, dict):
            raise StyleGapError(f"人工覆盖文件不是合法 JSON 对象：{mp}")
        if manual.get("schema") and manual.get("schema") != MANUAL_SCHEMA:
            warnings.append(f"人工覆盖文件 schema={manual.get('schema')!r}，按 {MANUAL_SCHEMA} 处理")

    tvals, tsrc, tev, tw = extract_auto(tpd, policy)
    ovals, osrc, oev, ow = extract_auto(opd, policy)
    warnings.extend(tw)
    warnings.extend(ow)
    tv_sample, ts_sample, te_sample, tmeta, tw_s = extract_sample(tpd, target_chapters or str(policy.get("default_sample") or "1-3"), policy)
    ov_sample, os_sample, oe_sample, ometa, ow_s = extract_sample(opd, old_chapters or str(policy.get("default_sample") or "1-3"), policy)
    warnings.extend(tw_s)
    warnings.extend(ow_s)
    # 样本指标覆盖/补充自动层（样本只提供文本代理指标；已有数值如 exclamation 等不覆盖）
    for k, v in tv_sample.items():
        tvals[k] = v
        tsrc[k] = ts_sample.get(k, "style-gap-sample")
    for k, v in ov_sample.items():
        ovals[k] = v
        osrc[k] = os_sample.get(k, "style-gap-sample")
    tev.update(te_sample)
    oev.update(oe_sample)
    _apply_manual("target", tvals, tsrc, manual, policy, warnings)
    _apply_manual("old", ovals, osrc, manual, policy, warnings)
    try:
        import genre_profile as _gp
        genre_ctx = _gp.style_context(tpd["project_dir"])
    except Exception:
        genre_ctx = {"id": "", "name": "", "source": "default",
                     "weights": {l["id"]: 1.0 for l in (policy.get("layers") or []) if l.get("id")}}
    rep = compare(
        tpd, opd, tvals, ovals, tsrc, osrc, tev, oev, tmeta, ometa, manual, policy,
        {"target": t_label, "old": o_label}, warnings, focus_layers_arg,
        genre_ctx=genre_ctx,
    )
    rep["genre_profile"] = genre_ctx
    rep["output_dir"] = str(out_dir)
    rep["sample_tier"] = sample_tier if sample_tier in ("3", "10", "30") else ""
    rep["narrator_profile"] = _narrator_compare(tpd["deep_dive"], opd["deep_dive"])
    rep["manual"]["path"] = str(Path(manual_path).expanduser().resolve()) if manual_path else ""
    rep["manual"]["template"] = _manual_template(policy)
    if write:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "style-gap.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
        (out_dir / "style-gap.md").write_text(_render_md(rep), encoding="utf-8")
        (out_dir / "style-gap.html").write_text(_render_html(rep), encoding="utf-8")
        (out_dir / "style-gap-manual.template.json").write_text(json.dumps(_manual_template(policy), ensure_ascii=False, indent=2), encoding="utf-8")
        # 若输出位于目标项目 deep-dive 下，刷新总入口以挂上卡片（失败不阻断）
        try:
            deep = Path(tpd["deep_dive"])
            if out_dir.parent == deep or deep in out_dir.parents:
                import entity_index as ei
                ei.write_entity_index(deep)
        except Exception as e:
            rep["warnings"].append(f"刷新项目总入口失败（不影响诊断卡）：{e}")
            (out_dir / "style-gap.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    return rep


def _print_summary(rep: Dict[str, Any], as_json: bool = False) -> None:
    if as_json:
        print(json.dumps({k: rep[k] for k in ("labels", "focus", "hard_indicators", "ranked_items", "warnings", "source_recheck", "output_dir")}, ensure_ascii=False, indent=2))
        return
    print(f"换风格诊断卡：{rep['labels']['target']} × {rep['labels']['old']}")
    print("主攻层：" + ("、".join(f"{l['name']}({l['score']})" for l in rep["focus"]["layers"]) or "无（差距很小）"))
    print("主攻项：" + ("、".join(f"{x['title']}({x['score']})" for x in rep["focus"]["items"]) or "—"))
    print("硬指标：")
    for i, h in enumerate(rep["hard_indicators"], 1):
        print(f"  {i}. {h['text']}")
    if rep["warnings"]:
        print("提醒：")
        for w in rep["warnings"][:10]:
            print(f"  - {w}")
    print(f"输出：{Path(rep['output_dir']) / 'style-gap.html'}")


def cmd_template(args: argparse.Namespace) -> int:
    policy = _policy()
    out = Path(args.out).expanduser().resolve() if args.out else None
    text = json.dumps(_manual_template(policy), ensure_ascii=False, indent=2)
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        print(f"人工覆盖模板：{out}")
    else:
        print(text)
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    rep = build_report(
        target=args.target, old=args.old, out=args.out,
        target_chapters=args.target_chapters, old_chapters=args.old_chapters,
        manual_path=args.manual, labels={"target": args.target_label, "old": args.old_label},
        focus_layers_arg=args.focus_layers, write=not args.no_write, sample_tier=args.sample_tier,
    )
    _print_summary(rep, args.json)
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="style_gap.py", description="换风格诊断卡：五层 12 项对照、三分法、主攻 1–2 层与硬指标卡")
    ap.add_argument("--version", action="version", version=f"style_gap.py {VERSION}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    pt = sub.add_parser("template", help="输出人工覆盖 JSON 模板")
    pt.add_argument("--out", default="", help="模板输出路径（不给则打印到终端）")
    pt.set_defaults(func=cmd_template)
    pb = sub.add_parser("build", help="生成换风格诊断卡 JSON/MD/HTML")
    pb.add_argument("target", help="目标风格项目目录或 deep-dive（如对标书拆解项目）")
    pb.add_argument("old", help="本人旧作项目目录或 deep-dive（用来对比的旧文）")
    pb.add_argument("--out", default="", help="输出目录（默认 <目标项目>/deep-dive/style-gap）")
    pb.add_argument("--target-chapters", default="", help="目标抽样章节，如 1-3 或 1,2,3（默认 1-3）")
    pb.add_argument("--old-chapters", default="", help="旧作抽样章节，如 1-3 或 1,2,3（默认 1-3）")
    pb.add_argument("--sample-tier", default="", choices=["", "3", "10", "30"], help="抽样档位：3/10/30（显式章节优先；默认 1-3）")
    pb.add_argument("--manual", default="", help="人工覆盖 JSON（也可自动使用 <out>/style-gap-manual.json）")
    pb.add_argument("--target-label", default="目标风格", help="目标角色显示名")
    pb.add_argument("--old-label", default="本人旧作", help="旧作角色显示名")
    pb.add_argument("--focus-layers", default="", help="人工指定主攻层（最多 2 层，逗号分隔）")
    pb.add_argument("--json", action="store_true", help="终端输出 JSON 摘要")
    pb.add_argument("--no-write", action="store_true", help="只计算不写文件")
    pb.set_defaults(func=cmd_build)
    args = ap.parse_args(argv)
    try:
        return args.func(args)
    except StyleGapError as e:
        sys.stderr.write(f"[ERROR] {e}\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
