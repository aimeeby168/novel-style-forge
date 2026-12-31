#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
knowledge_map.py — 小说知识领域 / 学科知识拆解（deep_dive.py knowledge scan）

定位：拆解一本小说“靠哪些知识与学科撑起来、这些知识在故事里怎么用、仿写前该补什么课”。
- 6 大类：叙事与写作 / 人类经验与心理 / 世界与生活 / 专业行业技艺 / 价值伦理情感 / 类型与媒介
- 每个领域给出：层级、知识类型（硬/软/叙事）、分数、置信度、覆盖章节、阶段漂移、
  ≤30 字证据、承载身份线索、知识功能、仿写价值、补课建议
- 额外输出 knowledge-gaps.md（补课清单）、knowledge-usage.md（知识→剧情用法）、
  knowledge-resources.md（官方/学术/公益免费参考目录，6 大类 51 领域）
- 自动识别只做线索与分布画像；医学/法律/工程等硬知识必须回专业资料或真人核验
"""
from __future__ import annotations

import argparse
import html
import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import book_scan as bs
import style_forge as sf
import tag_profile as tp

SKILL_DIR = Path(__file__).resolve().parent.parent
ASSETS = SKILL_DIR / "assets"
TAXONOMY_PATH = ASSETS / "knowledge-domains.json"
SOURCES_PATH = ASSETS / "knowledge-sources.json"

TYPE_LABEL = {"hard": "硬知识", "soft": "软知识/经验", "narrative": "叙事/类型"}
LEVEL_LABEL = {"core": "核心", "important": "重要", "background": "背景", "edge": "点缀"}
LEVEL_ICON = {"core": "🔴", "important": "🟠", "background": "🔵", "edge": "⚪"}
DISCLAIMER = (
    "知识领域自动识别仅做词面/语境/阶段分布画像，是候选线索，不是专业鉴定。"
    "医学、中医、法律、财务、工程、警务等硬知识只用于写作分析，不构成任何专业建议；"
    "仿写涉及硬知识时必须查专业资料或请教从业者，不能把小说桥段当事实。"
)


def safe_console(text: str = "") -> None:
    try:
        print(text)
    except UnicodeEncodeError:
        enc = getattr(sys.stdout, "encoding", None) or "utf-8"
        print(text.encode("utf-8", errors="replace").decode(enc, errors="replace"))


def load_taxonomy() -> Dict[str, Any]:
    if not TAXONOMY_PATH.exists():
        raise FileNotFoundError(f"找不到知识领域词库：{TAXONOMY_PATH}")
    data = json.loads(TAXONOMY_PATH.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or not isinstance(data.get("categories"), list):
        raise ValueError("knowledge-domains.json 结构错误：缺少 categories")
    return data


def load_sources() -> Dict[str, Any]:
    if not SOURCES_PATH.exists():
        return {"resources": {}, "categories": {}, "notes": "", "usage_rules": [], "fiction_note": ""}
    data = json.loads(SOURCES_PATH.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError("knowledge-sources.json 结构错误：根节点必须是对象")
    data.setdefault("resources", {})
    data.setdefault("categories", {})
    return data


def _pick_resources(ids: Any, defs: Dict[str, Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for rid in ids or []:
        r = defs.get(str(rid))
        if isinstance(r, dict):
            item = dict(r)
            item["id"] = str(rid)
            out.append(item)
    return out


def _resource_links_md(resources: Sequence[Dict[str, Any]], limit: Optional[int] = None) -> str:
    items = list(resources)[:limit] if limit else list(resources)
    if not items:
        return "—"
    return " · ".join(f"[{_md_escape(r.get('name'))}]({r.get('url')})" for r in items)


def _pct(x: float) -> str:
    return f"{x:.0%}"


def _md_escape(s: Any) -> str:
    return str(s if s is not None else "").replace("|", "/").replace("\n", " ")


def _book_char_map(book_map: Dict[str, Any], char_map_path: Optional[Path] = None) -> Dict[int, List[str]]:
    out: Dict[int, List[str]] = {}
    for ch in book_map.get("chapters") or []:
        try:
            cno = int(ch.get("chapter_no"))
        except Exception:
            continue
        names: List[str] = []
        rm = ch.get("role_mentions")
        if isinstance(rm, dict):
            names = [str(k) for k, v in rm.items() if isinstance(v, (int, float)) and v > 0]
        elif isinstance(rm, list):
            for item in rm:
                if isinstance(item, dict) and item.get("name"):
                    names.append(str(item["name"]))
                elif isinstance(item, str):
                    names.append(item)
        if names:
            out.setdefault(cno, [])
            for n in names:
                if n not in out[cno]:
                    out[cno].append(n)
    # book-map 无 role_mentions 时回退到角色图谱的 chapter_mentions（避免空警告）
    if not out and char_map_path and Path(char_map_path).is_file():
        try:
            data = json.loads(Path(char_map_path).read_text(encoding="utf-8-sig"))
        except Exception:
            data = {}
        for c in data.get("characters") or []:
            if not isinstance(c, dict) or not c.get("name"):
                continue
            name = str(c["name"])
            cm = c.get("chapter_mentions") or {}
            if isinstance(cm, dict):
                for k, v in cm.items():
                    try:
                        cno = int(k)
                    except Exception:
                        continue
                    if isinstance(v, (int, float)) and v > 0:
                        out.setdefault(cno, [])
                        if name not in out[cno]:
                            out[cno].append(name)
    return out


def _default_study(ktype: str, name: str) -> str:
    if ktype == "hard":
        return f"先查专业资料/从业者核验「{name}」的基本流程、术语、成本与风险；写作时落到动作、代价和后果，不堆术语也不把小说桥段当事实。"
    if ktype == "narrative":
        return f"对照 2–3 部同类作品拆「{name}」的出现频率、章末钩子与读者预期；只学结构节奏，不搬桥段和句子。"
    return f"观察真实人物与场景，记录「{name}」的对话口径、利益关系、细节动作和情绪反应；写进冲突与选择，不要只用形容词概括。"


def scan_domain(
    domain: Dict[str, Any],
    chapters: Sequence[Dict[str, Any]],
    phases: Sequence[Dict[str, Any]],
    book_char_map: Dict[int, List[str]],
) -> Dict[str, Any]:
    name = str(domain.get("name") or domain.get("id") or "未命名领域")
    ktype = str(domain.get("type") or "soft")
    terms = [str(x) for x in (domain.get("terms") or []) if str(x).strip()]
    if not terms:
        terms = [name]
    weight = float(domain.get("weight", 1.0))
    with_terms = [str(x) for x in (domain.get("with") or []) if str(x).strip()]
    with_pat = tp.compile_terms(with_terms) if with_terms else None
    pat = tp.compile_terms(terms)
    carrier_pat = tp.compile_terms(domain.get("carriers") or []) if domain.get("carriers") else None

    total = len(chapters)
    nph = max(1, len(phases))
    phase_chapters = [0] * nph
    for ch in chapters:
        p = tp._phase_idx(int(ch.get("chapter_no") or 1), phases)
        phase_chapters[p] += 1

    hits = 0
    chapters_hit = 0
    phase_chapter_hit = [0] * nph
    phase_hits = [0] * nph
    matched_counter: Counter = Counter()
    carrier_counter: Counter = Counter()
    char_counter: Counter = Counter()
    candidates: List[Dict[str, Any]] = []

    for ch in chapters:
        text = ch.get("text") or ""
        if not text:
            continue
        if with_pat is not None and not with_pat.search(text):
            continue
        ms = list(pat.finditer(text)) if pat is not None else []
        if not ms:
            continue
        cnt = len(ms)
        for m in ms:
            matched_counter[m.group(0)] += 1
        cno = int(ch.get("chapter_no") or 1)
        p = tp._phase_idx(cno, phases)
        chapters_hit += 1
        hits += cnt
        phase_chapter_hit[p] += 1
        phase_hits[p] += cnt
        if carrier_pat is not None:
            for cm in carrier_pat.finditer(text):
                carrier_counter[cm.group(0)] += 1
        for nm in book_char_map.get(cno, []):
            char_counter[nm] += 1
        candidates.append({
            "chapter_no": cno,
            "title": ch.get("title") or "",
            "phase": p,
            "hits": cnt,
            "snippet": tp.make_snippet(text, ms[0].start(), len(ms[0].group(0))),
        })

    # 书级语境组门槛
    gate_failed = False
    gate_notes: List[str] = []
    req_groups = domain.get("requires") or []
    if isinstance(req_groups, list):
        for gi, group in enumerate(req_groups):
            if isinstance(group, str):
                group = [group]
            if not isinstance(group, list):
                continue
            gpat = tp.compile_terms(group)
            if gpat is None:
                continue
            gh = 0
            for ch in chapters:
                if gpat.search(ch.get("text") or ""):
                    gh += 1
            cov = gh / total if total else 0.0
            if cov < 0.015:
                gate_failed = True
                gate_notes.append(f"语境条件 {gi + 1} 覆盖率仅 {cov:.1%}")

    coverage = chapters_hit / total if total else 0.0
    density = hits / max(sum(len(c.get("text") or "") for c in chapters) / 10000.0, 1e-9)
    cov_score = min(1.0, coverage)
    den_score = 1.0 - math.exp(-hits / 350.0)
    phase_spread = sum(1 for x in phase_chapter_hit if x > 0) / max(1, nph)
    raw = 100.0 * (0.52 * cov_score + 0.28 * den_score + 0.20 * phase_spread)
    score = max(0.0, min(99.0, raw * weight))
    if gate_failed:
        score *= 0.3
    score = round(score, 1)

    if score >= 60 and coverage >= 0.15:
        conf = "high"
    elif score >= 38 and coverage >= 0.05:
        conf = "mid"
    elif score >= 20:
        conf = "low"
    else:
        conf = "noise"

    if score >= 58 and coverage >= 0.12:
        level = "core"
    elif score >= 38 and coverage >= 0.05:
        level = "important"
    elif score >= 22:
        level = "background"
    else:
        level = "edge"

    if level == "core":
        writing_value = "high"
    elif level == "important":
        writing_value = "high" if (ktype == "hard" or coverage >= 0.25) else "medium"
    elif level == "background":
        writing_value = "medium" if ktype == "hard" else "low"
    else:
        writing_value = "low"

    phase_cov = [round((phase_chapter_hit[i] / phase_chapters[i]) if phase_chapters[i] else 0.0, 3) for i in range(nph)]

    evidence: List[Dict[str, Any]] = []
    if candidates:
        chosen: List[int] = []
        for target in (0, nph // 2, nph - 1):
            pool = [(i, c) for i, c in enumerate(candidates) if c["phase"] == target and i not in chosen]
            if pool:
                pool.sort(key=lambda x: (-x[1]["hits"], x[1]["chapter_no"]))
                chosen.append(pool[0][0])
        for i in range(len(candidates)):
            if len(chosen) >= 3:
                break
            if i not in chosen:
                chosen.append(i)
        chosen = sorted(chosen[:3])
        evidence = [
            {"chapter_no": candidates[i]["chapter_no"], "title": candidates[i]["title"],
             "phase": candidates[i]["phase"] + 1, "snippet": candidates[i]["snippet"]}
            for i in chosen
        ]

    top_terms = sorted(matched_counter.items(), key=lambda kv: (-kv[1], kv[0]))[:8]
    top_carriers = sorted(carrier_counter.items(), key=lambda kv: (-kv[1], kv[0]))[:6]
    top_chars = sorted(char_counter.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
    funcs = list(domain.get("function") or [])
    study = str(domain.get("study") or _default_study(ktype, name))
    fiction = bool(domain.get("fiction"))
    verification_type = "internal_consistency" if (ktype == "hard" and fiction) else ("professional_check" if ktype == "hard" else "none")
    verification_label = {"internal_consistency": "内部规则自洽", "professional_check": "专业资料核验", "none": "无需"}.get(verification_type, "无需")

    return {
        "id": str(domain.get("id") or name),
        "name": name,
        "type": ktype,
        "type_label": TYPE_LABEL.get(ktype, ktype),
        "score": score,
        "confidence": conf,
        "level": level,
        "level_label": LEVEL_LABEL.get(level, level),
        "hits": hits,
        "chapters_hit": chapters_hit,
        "coverage": round(coverage, 3),
        "density_per_10k": round(density, 2),
        "phase_coverage": phase_cov,
        "phase_hits": phase_hits,
        "drift": tp._drift_label(phase_cov),
        "matched_terms": [{"term": k, "hits": v} for k, v in top_terms],
        "evidence": evidence,
        "carriers": [{"name": k, "chapters": v} for k, v in top_carriers],
        "characters": [{"name": k, "chapters": v} for k, v in top_chars],
        "function": funcs or ["知识支撑"],
        "writing_value": writing_value,
        "verification_required": ktype == "hard",
        "fiction": fiction,
        "verification_type": verification_type,
        "verification_label": verification_label,
        "study_advice": study,
        "weight": weight,
        "gate_failed": gate_failed,
        "gate_notes": gate_notes,
    }


def _mean(vals: Sequence[float]) -> float:
    return sum(vals) / len(vals) if vals else 0.0


def _median(vals: Sequence[float]) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    m = len(s) // 2
    return float(s[m]) if len(s) % 2 else (s[m - 1] + s[m]) / 2.0


def build_structural_insights(book_map: Dict[str, Any], chapters: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    chs = book_map.get("chapters") or []
    summary = book_map.get("summary") or {}
    segs = book_map.get("segments") or []
    outliers = book_map.get("outliers") or []
    lengths = [float(c.get("chars") or 0) for c in chs if isinstance(c.get("chars"), (int, float))]
    dialogue = [float(c.get("dialogue_ratio") or 0) for c in chs if isinstance(c.get("dialogue_ratio"), (int, float))]
    openings = Counter(str(c.get("opening_type") or "未识别") for c in chs)
    endings = Counter(str(c.get("ending_type") or "未识别") for c in chs)
    opening_top = [{"type": k, "chapters": v} for k, v in openings.most_common(5)]
    ending_top = [{"type": k, "chapters": v} for k, v in endings.most_common(5)]
    hookish = {"悬念", "转折", "反转", "钩子", "冲突", "危机", "疑问", "留白"}
    hook_chapters = [c for c in chs if any(w in str(c.get("ending_type") or "") for w in hookish)]
    hook_evidence = []
    for c in hook_chapters[:3]:
        snip = re.sub(r"\s+", " ", str(c.get("ending_snippet") or "")).strip()
        if len(snip) > 30:
            snip = snip[:29] + "…"
        hook_evidence.append({
            "chapter_no": c.get("chapter_no"),
            "title": c.get("title") or "",
            "type": c.get("ending_type") or "",
            "snippet": snip or "—",
        })
    char_map = _book_char_map(book_map)
    char_counter: Counter = Counter()
    for names in char_map.values():
        for n in names:
            char_counter[n] += 1
    role_top = [{"name": k, "chapters": v} for k, v in char_counter.most_common(8)]

    avg_chars = _mean(lengths) if lengths else float(summary.get("chars_mean") or 0)
    avg_dialogue = _mean(dialogue) if dialogue else float(summary.get("dialogue_ratio") or 0)
    med_dialogue = _median(dialogue) if dialogue else avg_dialogue
    ending_desc = "、".join(f"{x['type']}({x['chapters']})" for x in ending_top[:4]) or "—"
    role_desc = "、".join(f"{x['name']}({x['chapters']}章)" for x in role_top[:5]) or "未抽取到角色名"
    return [
        {
            "id": "structure",
            "name": "结构与节奏",
            "type": "结构统计",
            "metrics": {
                "章节数": len(chs) or int(summary.get("chapters") or 0),
                "平均字符/章": round(avg_chars, 1),
                "最短章": int(min(lengths)) if lengths else None,
                "最长章": int(max(lengths)) if lengths else None,
                "阶段数": len(segs),
                "异常章数": len(outliers),
            },
            "finding": f"全书 {len(chs) or summary.get('chapters', 0)} 章，平均 {avg_chars:.0f} 字符/章；"
                       f"分为 {len(segs)} 个阶段，异常章 {len(outliers)} 个。"
                       "（结构统计用于模仿节奏基线，不等于文学质量评价）",
            "evidence": [],
        },
        {
            "id": "dialogue",
            "name": "对白与场景推进",
            "type": "结构统计",
            "metrics": {
                "对白比均值": round(avg_dialogue, 3),
                "对白比中位数": round(med_dialogue, 3),
                "统计章节数": len(dialogue),
            },
            "finding": f"对白占比均值 {avg_dialogue:.1%}、中位数 {med_dialogue:.1%}；"
                       "仿写时把它当作对话/叙述配比的参考线，不要机械卡死。",
            "evidence": [],
        },
        {
            "id": "hook",
            "name": "章首与章末钩子",
            "type": "结构统计",
            "metrics": {
                "章首类型Top": opening_top,
                "章末类型Top": ending_top,
                "章末偏钩子/冲突章数": len(hook_chapters),
            },
            "finding": f"章末类型 Top：{ending_desc}；"
                       f"带留白/悬念/转折/冲突类章末约 {len(hook_chapters)} 章。",
            "evidence": hook_evidence,
        },
        {
            "id": "roles",
            "name": "人物与关系承载",
            "type": "结构统计",
            "metrics": {
                "有角色名的章节数": len(char_map),
                "角色Top": role_top,
            },
            "finding": (
                f"可识别角色名 {len(role_top)} 个（book-map role_mentions 或 characters.json 回退）；{role_desc}"
                if char_map else
                "未抽取到角色名（role_mentions 与 characters.json 均为空）；人物关系/声线需结合 L1 章节卡或 roles.json 补充，本报告不编造。"
            ),
            "evidence": [],
        },
    ]


def _tag_cross_ref(tag_path: Path) -> Dict[str, Any]:
    if tag_path and tag_path.exists():
        try:
            t = json.loads(tag_path.read_text(encoding="utf-8-sig"))
            ff = t.get("form_fit") or {}
            return {
                "available": True,
                "path": str(tag_path),
                "channel": (t.get("channel") or {}).get("recommended"),
                "main_category": (t.get("main_category") or {}).get("recommended"),
                "read_names": ff.get("read_names") or {},
                "content_names": ff.get("content_names") or {},
                "note": "来自 tag-profile.json 的收敛结果；只作类型协议对照。",
            }
        except Exception as exc:
            return {"available": False, "path": str(tag_path), "note": f"读取 tag-profile.json 失败：{exc}"}
    return {"available": False, "path": str(tag_path) if tag_path else "", "note": "未发现 tag-profile.json；可先运行 `deep_dive.py tags scan` 再复跑。"}


def build_profile(
    source: str, book_map_path: Path, out_root: Path, tag_path: Optional[Path] = None,
    top_n: int = 12,
) -> Dict[str, Any]:
    book_map = json.loads(book_map_path.read_text(encoding="utf-8-sig"))
    _files, chapters = bs.load_book([source])
    if not chapters:
        raise ValueError("没有读到可分析章节")
    total_chars = sum(len(ch.get("text") or "") for ch in chapters)
    phases = tp.build_phases(book_map, chapters)
    taxonomy = load_taxonomy()
    sources = load_sources()
    source_defs = sources.get("resources") or {}
    source_cats = sources.get("categories") or {}
    char_map_path = out_root / "characters" / "characters.json"
    char_map = _book_char_map(book_map, char_map_path)
    tag_ref = _tag_cross_ref(tag_path or (out_root / "tags" / "tag-profile.json"))

    categories_out: List[Dict[str, Any]] = []
    warnings: List[str] = []
    all_core: List[Dict[str, Any]] = []

    for cat in taxonomy.get("categories") or []:
        cid = str(cat.get("id") or "")
        label = str(cat.get("label") or cid)
        icon = str(cat.get("icon") or "•")
        mode = str(cat.get("mode") or "lexicon")
        cat_src = source_cats.get(cid) or {}
        c_out: Dict[str, Any] = {
            "id": cid,
            "label": label,
            "icon": icon,
            "type": cat.get("type") or "mixed",
            "purpose": cat.get("purpose") or "",
            "mode": mode,
            "resources": _pick_resources(cat_src.get("resources") or [], source_defs),
            "resource_search": cat_src.get("search") or "",
            "resource_note": cat_src.get("note") or "",
        }
        if mode == "structural":
            c_out["structural_insights"] = build_structural_insights(book_map, chapters)
            c_out["domains"] = []
            c_out["summary"] = {"core": [], "important": [], "total_hit": 0}
            categories_out.append(c_out)
            continue

        func_default = list(cat.get("function_default") or ["知识支撑"])
        dom_src_map = cat_src.get("domains") or {}
        domains_out: List[Dict[str, Any]] = []
        for dom in cat.get("domains") or []:
            if not isinstance(dom, dict):
                continue
            r = scan_domain(dom, chapters, phases, char_map)
            if not r.get("function"):
                r["function"] = func_default
            ds = dom_src_map.get(str(dom.get("id") or "")) or {}
            r["resources"] = _pick_resources(ds.get("resources") or [], source_defs)
            r["resource_search"] = ds.get("search") or ""
            r["resource_note"] = ds.get("note") or ""
            if r["hits"] > 0:
                domains_out.append(r)
        domains_out.sort(key=lambda x: (-x["score"], -x["coverage"], -x["hits"], x["name"]))
        # 每类最多保留 top_n 个候选；低分的不展示但也不伪造
        kept = domains_out[:max(5, top_n)]
        c_out["domains"] = kept
        c_out["summary"] = {
            "core": [d["name"] for d in domains_out if d["level"] == "core"],
            "important": [d["name"] for d in domains_out if d["level"] == "important"],
            "total_hit": len(domains_out),
            "shown": len(kept),
        }
        if cid == "type_media":
            c_out["tag_cross_ref"] = tag_ref
        categories_out.append(c_out)
        for d in domains_out:
            if d["level"] in ("core", "important"):
                item = dict(d)
                item["category_id"] = cid
                item["category_label"] = label
                item["category_icon"] = icon
                all_core.append(item)

    all_core.sort(key=lambda x: (-x["score"], x["name"]))
    hard_risks = [x for x in all_core if x["type"] == "hard"]
    if hard_risks:
        real_hard = [x for x in hard_risks if x.get("verification_type") == "professional_check"]
        fantasy_hard = [x for x in hard_risks if x.get("verification_type") == "internal_consistency"]
        parts = []
        if real_hard:
            parts.append("需查专业资料/从业者核验：" + "、".join(x["name"] for x in real_hard[:8]) + (" 等" if len(real_hard) > 8 else ""))
        if fantasy_hard:
            parts.append("幻想/类型体系需核对内部规则自洽：" + "、".join(x["name"] for x in fantasy_hard[:8]))
        warnings.append("硬知识领域 " + str(len(hard_risks)) + " 个；" + "；".join(parts) + "。自动扫描只是文本线索，不能替代核验。")
    if not char_map:
        warnings.append("未抽取到角色名（role_mentions 与 characters.json 均为空）；本报告的承载角色只给身份线索，人物名需结合 L1 章节卡/roles.json 补充。")
    if not tag_ref.get("available"):
        warnings.append("未读取到 tag-profile.json；类型与媒介层的标签对照留空，可先跑 tags scan。")
    for cat in categories_out:
        for d in cat.get("domains") or []:
            if d.get("gate_failed"):
                warnings.append(f"{cat['label']}「{d['name']}」语境条件未满足，已降权：{'；'.join(d.get('gate_notes') or [])}")

    return {
        "schema_version": "1.0",
        "generated_at": sf.now_bj(),
        "book": {
            "label": book_map.get("label") or Path(source).stem,
            "source": source,
            "chapters": len(chapters),
            "chars": total_chars,
            "book_map": str(book_map_path),
        },
        "disclaimer": DISCLAIMER,
        "method": {
            "taxonomy": str(TAXONOMY_PATH),
            "sources": str(SOURCES_PATH),
            "categories": 6,
            "scope": "全量章节词面/同义词/语境扫描 + book-map 5 阶段漂移 + 结构统计 + 可选 tag-profile 对照；只做线索，不替代专业核验",
            "score": "0–100：覆盖率(52%) + 命中饱和(28%) + 阶段覆盖(20%)，再乘权重；语境条件不满足 ×0.3",
            "level": "core≥58且覆盖≥12%；important≥38且覆盖≥5%；background≥22；其余 edge",
            "note": "知识点按类型标 hard/soft/narrative；硬知识即使高分也可能有专业错误，必须人工核验。",
        },
        "sources": {
            "file": str(SOURCES_PATH),
            "count": len(source_defs),
            "notes": sources.get("notes") or "",
            "fiction_note": sources.get("fiction_note") or "",
            "usage_rules": sources.get("usage_rules") or [],
        },
        "categories": categories_out,
        "core_domains": [
            {"category": x["category_label"], "category_id": x["category_id"], "id": x["id"], "name": x["name"],
             "type": x["type"], "level": x["level"], "score": x["score"], "confidence": x["confidence"],
             "coverage": x["coverage"], "drift": x["drift"], "function": x["function"],
             "writing_value": x["writing_value"], "verification_required": x["verification_required"],
             "verification_type": x.get("verification_type"), "verification_label": x.get("verification_label"),
             "fiction": x.get("fiction", False), "study_advice": x.get("study_advice") or "",
             "resources": x.get("resources") or [], "resource_note": x.get("resource_note") or ""}
            for x in all_core
        ],
        "hard_knowledge_risks": [
            {"category": x["category_label"], "category_id": x["category_id"], "id": x["id"], "name": x["name"],
             "level": x["level"], "score": x["score"], "coverage": x["coverage"], "study_advice": x["study_advice"],
             "verification_type": x.get("verification_type"), "verification_label": x.get("verification_label"),
             "fiction": x.get("fiction", False), "resources": x.get("resources") or [],
             "resource_note": x.get("resource_note") or ""}
            for x in hard_risks
        ],
        "warnings": list(dict.fromkeys(warnings)),
        "tag_cross_ref": tag_ref,
    }


def _find_domain(profile: Dict[str, Any], category_id: str, domain_id: str) -> Optional[Dict[str, Any]]:
    for cat in profile.get("categories") or []:
        if cat.get("id") == category_id:
            for d in cat.get("domains") or []:
                if d.get("id") == domain_id:
                    return d
    return None


def _evidence_text(d: Dict[str, Any], limit: int = 1) -> str:
    ev = d.get("evidence") or []
    if not ev:
        return "—"
    return "；".join(f"第{e.get('chapter_no')}章「{_md_escape(e.get('snippet'))}」" for e in ev[:limit])


def _carrier_text(d: Dict[str, Any]) -> str:
    cs = d.get("characters") or []
    if cs:
        return "、".join(f"{c['name']}({c['chapters']})" for c in cs[:4])
    carriers = d.get("carriers") or []
    if carriers:
        return "身份线索：" + "、".join(f"{c['name']}({c['chapters']})" for c in carriers[:4])
    return "待人工确认"


def _usage_advice(d: Dict[str, Any]) -> str:
    name = d["name"]
    funcs = "、".join(d.get("function") or ["知识支撑"])
    ktype = d.get("type")
    if ktype == "hard":
        if d.get("fiction"):
            return f"先定清「{name}」的体系内部规则（等级、资源、代价、上限），用具体事件展示，服务「{funcs}」；不要临时加挂或无限万能化。"
        return f"先核验「{name}」的事实与边界；在场景里用它承担「{funcs}」，写清操作步骤、资源代价和失败后果，不堆术语。"
    if ktype == "narrative":
        return f"拆「{name}」的出现频率与章末钩子，服务「{funcs}」；学节奏与读者预期，不搬桥段。"
    return f"把「{name}」落到人物关系、对话口径、利益冲突和具体动作里，服务「{funcs}」；不要只用形容词概括。"


def render_md(profile: Dict[str, Any]) -> str:
    b = profile["book"]
    lines: List[str] = [
        f"# 知识领域拆解 · {b['label']}",
        "",
        f"- 生成时间：{profile['generated_at']}；章节：{b['chapters']}；总字符（含标点）：{b['chars']}",
        f"- 口径：{profile['disclaimer']}",
        "",
        "## 一、总览",
        "",
        "| 大类 | 核心领域 | 重要领域 | 命中领域数 |",
        "|---|---|---|---:|",
    ]
    for cat in profile["categories"]:
        if cat["mode"] == "structural":
            lines.append(f"| {cat['icon']} {cat['label']} | 由结构统计提供 | — | — |")
        else:
            s = cat.get("summary") or {}
            lines.append(f"| {cat['icon']} {cat['label']} | {'、'.join(s.get('core') or []) or '—'} | {'、'.join(s.get('important') or []) or '—'} | {s.get('total_hit', 0)} |")

    for cat in profile["categories"]:
        lines += ["", f"## {cat['icon']} {cat['label']}", "", f"**作用**：{cat.get('purpose', '')}", ""]
        if cat.get("resources"):
            lines += [f"**通用参考入口**：{_resource_links_md(cat.get('resources'))}"]
            if cat.get("resource_note"):
                lines += [f"- 说明：{cat['resource_note']}"]
            lines.append("")
        if cat["mode"] == "structural":
            for ins in cat.get("structural_insights") or []:
                lines += [f"### {ins['name']}", ""]
                metrics = ins.get("metrics") or {}
                if metrics:
                    lines.append("指标：" + "；".join(f"{k} = {v}" for k, v in metrics.items()))
                    lines.append("")
                lines.append(ins.get("finding") or "")
                if ins.get("evidence"):
                    lines += ["", "证据："]
                    for e in ins["evidence"]:
                        lines.append(f"- 第{e.get('chapter_no')}章「{_md_escape(e.get('snippet'))}」")
                lines.append("")
            if cat.get("resources"):
                lines += ["### 免费参考入口", "", f"- {_resource_links_md(cat['resources'])}", ""]
                if cat.get("resource_note"):
                    lines += [f"- 说明：{cat['resource_note']}", ""]
            continue
        if cat.get("tag_cross_ref"):
            tr = cat["tag_cross_ref"]
            lines += ["### 标签对照（来自 tag-profile）", ""]
            if tr.get("available"):
                lines.append(f"- 频道：{tr.get('channel')}；主分类：{tr.get('main_category')}")
                lines.append(f"- 阅读标签：{tr.get('read_names')}；内容标签：{tr.get('content_names')}")
            else:
                lines.append(f"- {tr.get('note')}")
            lines.append("")
        doms = cat.get("domains") or []
        if not doms:
            lines += ["未命中任何领域候选；留空待人工确认。", ""]
            continue
        lines += ["| 排名 | 领域 | 层级 | 类型 | 分数 | 置信 | 覆盖 | 阶段漂移 | 知识功能 | 证据（≤30字） |", "|---:|---|---|---|---:|---|---:|---|---|---|"]
        for i, d in enumerate(doms):
            lines.append(
                f"| {i + 1} | {d['name']} | {LEVEL_ICON.get(d['level'], '')} {d['level_label']} | {d['type_label']} | {d['score']} | {d['confidence']} | "
                f"{d['coverage']:.0%} | {d['drift']} | {'、'.join(d['function'])} | {_evidence_text(d, 1)} |"
            )
        lines.append("")
        refs = [d for d in doms if d.get("level") in ("core", "important") and d.get("resources")]
        if refs:
            lines += ["### 免费参考入口（核心 / 重要）", ""]
            for d in refs:
                lines.append(f"- **{d['name']}**（{LEVEL_ICON.get(d['level'], '')} {d['level_label']}）：{_resource_links_md(d.get('resources') or [], 4)}")
                if d.get("resource_note"):
                    lines.append(f"  - 说明：{d['resource_note']}")
            lines.append("")
        lines.append("完整候选（含结构/功能/承载角色/补课建议）见 `knowledge-map.json`；仿写前先读 `knowledge-gaps.md` 与 `knowledge-usage.md`；全部官方免费入口见 `knowledge-resources.md`。")

    if profile.get("warnings"):
        lines += ["", "## 提醒", ""] + [f"- ⚠️ {w}" for w in profile["warnings"]]
    lines += ["", "## 方法说明", "", f"- 评分：{profile['method']['score']}", f"- 层级：{profile['method']['level']}", f"- 边界：{profile['method']['note']}", ""]
    return "\n".join(lines)


def render_gaps_md(profile: Dict[str, Any]) -> str:
    items = profile.get("core_domains") or []
    lines = [
        f"# 仿写前补课清单 · {profile['book']['label']}",
        "",
        f"- 口径：{profile['disclaimer']}",
        "- 层级：核心 / 重要来自词面覆盖率与阶段分布，只是优先顺序；低分不等于不需要，高分也不等于写对了。",
        "",
        "## 一、核心 / 重要领域（按分数排序）",
        "",
        "| 类别 | 领域 | 类型 | 层级 | 分数 | 覆盖 | 阶段漂移 | 补课建议 | 核验方式 |",
        "|---|---|---|---|---:|---:|---|---|---|",
    ]
    for x in items:
        lines.append(
            f"| {x['category']} | {x['name']} | {TYPE_LABEL.get(x['type'], x['type'])} | {x['level']} | {x['score']} | {x['coverage']:.0%} | "
            f"{x['drift']} | {_md_escape(x.get('study_advice') or '')} | {x.get('verification_label') or '无需'} |"
        )
    if not items:
        lines.append("| — | — | — | — | — | — | — | 未识别到核心/重要领域候选 | — |")

    ref_groups: Dict[str, List[str]] = defaultdict(list)
    for x in items:
        if x.get("resources"):
            ref_groups[x["category"]].append(
                f"- **{x['name']}**：{_resource_links_md(x.get('resources') or [], 4)}"
                + (f"（{x.get('resource_note')}）" if x.get("resource_note") else "")
            )
    if ref_groups:
        lines += ["", "### 免费参考入口（按类别）", ""]
        for cname, rows in ref_groups.items():
            lines += [f"**{cname}**", ""] + rows + [""]

    hard = profile.get("hard_knowledge_risks") or []
    lines += ["", "## 二、硬知识核验清单", ""]
    if hard:
        for x in hard:
            refs = _resource_links_md(x.get("resources") or [], 4)
            lines.append(
                f"- **{x['name']}**（{x['category']}，{x['level']}，{x['score']} 分，覆盖 {x['coverage']:.0%}，{x.get('verification_label') or '核验'}）：{x['study_advice']}"
                + (f"；参考：{refs}" if refs != "—" else "")
            )
    else:
        lines.append("- 本次未检测到达到核心/重要层级的硬知识领域；若新书要重点写医学、法律、工程等，仍需另行补课与核验。")

    # 硬知识中覆盖较弱的领域（来自 taxonomy 与 profile）
    taxonomy = load_taxonomy()
    hard_all = []
    for cat in taxonomy.get("categories") or []:
        for dom in cat.get("domains") or []:
            if dom.get("type") == "hard":
                hard_all.append((cat.get("label", ""), dom.get("name", "")))
    strong = {(x["name"] for x in hard)}
    weak = [name for _, name in hard_all if name not in strong]
    if weak:
        lines += ["", "## 三、原书涉及较浅 / 未命中的硬知识", "",
                  "这些领域自动扫描未达到核心/重要层级（可能是原书只点缀、或词库未覆盖）。如果新书要重点写，请自己另做资料核验：", "",
                  "、".join(weak)]

    lines += ["", "## 四、怎么用这份清单", "",
              "1. 先把硬知识领域逐条回原文抽查证据，判断是“真懂”还是“只借名词”。",
              "2. 核心/重要软知识列成“生活观察清单”：对话口径、利益关系、具体动作、情绪反应。",
              "3. 仿写前只补新书真正会用到的 2–4 个领域，避免一口气开十门课；先补会直接影响主线冲突和主角职业的。",
              "4. 涉及医疗/中医/法律/财务/工程等真实领域，必须查权威资料或请教从业者；不要拿小说当操作指南。", ""]
    return "\n".join(lines)


def render_usage_md(profile: Dict[str, Any]) -> str:
    items = profile.get("core_domains") or []
    lines = [
        f"# 知识怎么变成剧情 · {profile['book']['label']}",
        "",
        "- 这份清单只列核心/重要领域，回答“原书把知识放在什么位置、承担什么功能、仿写时怎么调用”。",
        "",
        "| 类别 | 领域 | 层级/类型 | 分数 | 知识功能 | 典型证据（≤30字） | 承载角色 / 身份线索 | 仿写调用建议 |",
        "|---|---|---|---:|---|---|---|---|",
    ]
    for x in items:
        d = _find_domain(profile, x["category_id"], x["id"]) or {}
        lines.append(
            f"| {x['category']} | {x['name']} | {x['level']}/{TYPE_LABEL.get(x['type'], x['type'])} | {x['score']} | "
            f"{'、'.join(x.get('function') or [])} | {_evidence_text(d, 1)} | {_carrier_text(d)} | {_usage_advice({**d, **x})} |"
        )
    if not items:
        lines.append("| — | — | — | — | — | — | — | 未识别到核心/重要领域候选 |")
    lines += ["", "## 免费查证入口（核心 / 重要领域）", ""]
    ref_items = [x for x in items if x.get("resources")]
    if ref_items:
        for x in ref_items:
            lines.append(f"- **{x['name']}**：{_resource_links_md(x.get('resources') or [], 4)}")
            if x.get("resource_note"):
                lines.append(f"  - {x['resource_note']}")
    else:
        lines.append("- 本次未匹配到参考入口；完整目录见 `knowledge-resources.md`。")
    lines += [
        "", "## 写作调用原则", "",
        "1. **先事件，后知识**：让知识出现在诊断、交易、谈判、劳作、战斗、祭祀等事件里，而不是人物突然科普。",
        "2. **知识要产生代价**：钱、时间、体力、人情、风险、失败率；没有代价的知识只是设定。",
        "3. **按角色视角过滤**：医生看到的是病灶和风险，农民看到的是农时和收成，商人看到的是成本和利润；不要把作者的百科视角直接塞给角色。",
        "4. **保持密度节奏**：对照原书覆盖章节和阶段漂移，前期只露关键细节，后期再加深；不要一章倒完所有设定。",
        "5. **硬知识先核验**：写医学、中医、法律、财务、工程、警务等，先查资料或问从业者；不确定就模糊处理，别编造精确术语和数字。",
        "6. **学用法不搬原文**：证据只用于判断知识的功能和位置，不抄原句、不搬桥段。", "",
    ]
    return "\n".join(lines)


def render_resources_md(profile: Dict[str, Any]) -> str:
    tax = load_taxonomy()
    src = load_sources()
    defs = src.get("resources") or {}
    scats = src.get("categories") or {}
    total_res = len(defs)
    lines = [
        f"# 知识领域官方免费参考目录 · {profile['book']['label']}",
        "",
        f"- 生成时间：{profile['generated_at']}",
        f"- 收录：6 大类别 / 51 个领域 / {total_res} 个免费入口",
        f"- 口径：{src.get('notes') or profile.get('disclaimer')}",
        "",
        "## 使用原则",
        "",
    ]
    for i, rule in enumerate(src.get("usage_rules") or [], 1):
        lines.append(f"{i}. {rule}")
    if src.get("fiction_note"):
        lines += ["", f"> {src['fiction_note']}"]
    lines.append("")

    for cat in tax.get("categories") or []:
        cid = str(cat.get("id") or "")
        label = str(cat.get("label") or cid)
        icon = str(cat.get("icon") or "•")
        sc = scats.get(cid) or {}
        lines += [f"## {icon} {label}", ""]
        if cat.get("mode") == "structural":
            res = _pick_resources(sc.get("resources"), defs)
            lines.append(f"- 免费参考：{_resource_links_md(res)}")
            if sc.get("search"):
                lines.append(f"- 建议检索：{sc['search']}")
            if sc.get("note"):
                lines.append(f"- 说明：{sc['note']}")
            lines.append("")
            continue
        if sc.get("note"):
            lines += [f"> {sc['note']}", ""]
        if sc.get("resources"):
            res = _pick_resources(sc.get("resources"), defs)
            lines += [f"- 通用参考入口：{_resource_links_md(res)}", ""]
        lines += [
            "| 领域 | 本书层级 | 免费参考入口（主办方 · 访问） | 建议检索词 | 用法备注 |",
            "|---|---|---|---|---|",
        ]
        sdoms = sc.get("domains") or {}
        for dom in cat.get("domains") or []:
            did = str(dom.get("id") or "")
            d = _find_domain(profile, cid, did) or {}
            level = f"{d.get('level_label')} {d.get('score')}" if d else "未命中/未展示"
            ds = sdoms.get(did) or {}
            res = _pick_resources(ds.get("resources"), defs)
            res_txt = " · ".join(
                f"[{r.get('name')}]({r.get('url')})（{r.get('org', '')}·{r.get('access', '')}）"
                for r in res
            ) or "—"
            lines.append(
                f"| {_md_escape(dom.get('name'))} | {level} | {_md_escape(res_txt)} | "
                f"{_md_escape(ds.get('search') or '—')} | {_md_escape(ds.get('note') or '—')} |"
            )
        lines.append("")
    return "\n".join(lines)


def render_html(profile: Dict[str, Any]) -> str:
    def esc(x: Any) -> str:
        return html.escape(str(x if x is not None else ""))

    b = profile["book"]
    cats = profile["categories"]
    # summary metrics
    lexicon_cats = [c for c in cats if c.get("mode") != "structural"]
    core_count = len(profile.get("core_domains") or [])
    hard_count = len(profile.get("hard_knowledge_risks") or [])
    hit_count = sum((c.get("summary") or {}).get("total_hit", 0) for c in lexicon_cats)

    def level_badge(level: str) -> str:
        return f'<span class="badge lv-{esc(level)}">{esc(LEVEL_LABEL.get(level, level))}</span>'

    def type_badge(t: str) -> str:
        return f'<span class="badge tp-{esc(t)}">{esc(TYPE_LABEL.get(t, t))}</span>'

    def conf_badge(c: str) -> str:
        return f'<span class="badge cf-{esc(c)}">{esc({"high": "高", "mid": "中", "low": "低"}.get(c, c))}</span>'

    def res_links(items: Optional[Sequence[Dict[str, Any]]], limit: Optional[int] = None) -> str:
        arr = list(items or [])
        if limit:
            arr = arr[:limit]
        if not arr:
            return '<span class="muted small">—</span>'
        return '<div class="reslinks">' + "".join(
            f'<a href="{esc(r.get("url"))}" target="_blank" rel="noopener" title="{esc((r.get("org") or "") + " · " + (r.get("access") or "") + " · " + (r.get("note") or ""))}">{esc(r.get("name"))}</a>'
            for r in arr
        ) + "</div>"

    def phase_bars(pc: Sequence[float]) -> str:
        bars = []
        for i, v in enumerate(pc or []):
            h = max(4, int(round(min(1.0, max(0.0, v)) * 22)))
            bars.append(f'<span class="bar" title="第{i + 1}段 {v:.0%}" style="height:{h}px"></span>')
        return '<span class="bars">' + "".join(bars) + "</span>"

    category_html = []
    for cat in cats:
        cid = esc(cat["id"])
        if cat["mode"] == "structural":
            ins_cards = []
            for ins in cat.get("structural_insights") or []:
                metrics = ins.get("metrics") or {}
                mhtml = "".join(f'<div class="kv"><b>{esc(k)}</b><span>{esc(v)}</span></div>' for k, v in metrics.items())
                ev = "".join(
                    f'<div class="ev">第{esc(e.get("chapter_no"))}章「{esc(e.get("snippet"))}」</div>'
                    for e in (ins.get("evidence") or [])
                )
                ins_cards.append(
                    f'<div class="card"><div class="card-top"><b>{esc(ins.get("name"))}</b><span class="muted small">{esc(ins.get("type"))}</span></div>'
                    f'<div class="finding">{esc(ins.get("finding"))}</div>{mhtml}{ev}</div>'
                )
            cat_res = ""
            if cat.get("resources"):
                cat_res = (
                    f'<div class="xref">📚 免费参考入口：{res_links(cat.get("resources"))}'
                    + (f'<div class="muted small" style="margin-top:6px">{esc(cat.get("resource_note"))}</div>' if cat.get("resource_note") else "")
                    + "</div>"
                )
            category_html.append(
                f'<div class="panel" id="cat-{cid}"><h2>{cat["icon"]} {esc(cat["label"])}</h2>'
                f'<div class="purpose">{esc(cat.get("purpose"))}</div>{cat_res}<div class="cards">{"".join(ins_cards)}</div></div>'
            )
            continue

        rows = []
        for i, d in enumerate(cat.get("domains") or []):
            ev = _evidence_text(d, 1)
            carriers = _carrier_text(d)
            rows.append(
                f'<tr data-level="{esc(d["level"])}" data-type="{esc(d["type"])}"><td class="num">{i + 1}</td>'
                f'<td><b>{esc(d["name"])}</b></td><td>{level_badge(d["level"])}</td><td>{type_badge(d["type"])}</td>'
                f'<td class="num">{d["score"]}</td><td>{conf_badge(d["confidence"])}</td>'
                f'<td class="num">{d["coverage"]:.0%}</td><td>{phase_bars(d.get("phase_coverage") or [])}<div class="muted small">{esc(d["drift"])}</div></td>'
                f'<td class="small">{esc("、".join(d.get("function") or []))}</td>'
                f'<td class="small">{esc(carriers)}</td><td class="evcell">{esc(ev)}</td>'
                f'<td class="rescell">{res_links(d.get("resources"), 3)}</td></tr>'
            )
        if not rows:
            rows.append('<tr><td colspan="12" class="muted">未命中候选，留空待人工确认</td></tr>')
        extra = ""
        if cat.get("tag_cross_ref"):
            tr = cat["tag_cross_ref"]
            if tr.get("available"):
                extra = (
                    f'<div class="xref">🏷️ 标签对照：频道 <b>{esc(tr.get("channel"))}</b> · 主分类 <b>{esc(tr.get("main_category"))}</b>'
                    f' · 阅读标签 {esc(tr.get("read_names"))} · 内容标签 {esc(tr.get("content_names"))}</div>'
                )
            else:
                extra = f'<div class="xref muted">🏷️ {esc(tr.get("note"))}</div>'
        cat_res = ""
        if cat.get("resources"):
            cat_res = (
                f'<div class="xref">📚 通用参考入口：{res_links(cat.get("resources"))}'
                + (f'<div class="muted small" style="margin-top:6px">{esc(cat.get("resource_note"))}</div>' if cat.get("resource_note") else "")
                + "</div>"
            )
        category_html.append(
            f'<div class="panel" id="cat-{cid}"><h2>{cat["icon"]} {esc(cat["label"])}</h2>'
            f'<div class="purpose">{esc(cat.get("purpose"))}</div>{cat_res}{extra}'
            f'<div class="scroll"><table class="dom-table"><thead><tr><th>#</th><th>领域</th><th>层级</th><th>类型</th><th>分</th><th>置信</th><th>覆盖</th><th>阶段</th><th>功能</th><th>承载线索</th><th>证据（≤30字）</th><th>免费参考</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div></div>'
        )

    hard_html = "".join(
        f'<li><b>{esc(x["name"])}</b>（{esc(x["category"])} · {esc(x["level"])} · {x["score"]} 分 · 覆盖 {x["coverage"]:.0%} · {esc(x.get("verification_label") or "核验")}）：{esc(x["study_advice"])}</li>'
        for x in (profile.get("hard_knowledge_risks") or [])
    ) or '<li class="muted">未检测到核心/重要层级的硬知识领域；如新书重点写医学/法律/工程，仍需另行核验。</li>'
    warn_html = "".join(f"<li>⚠️ {esc(w)}</li>" for w in (profile.get("warnings") or [])) or "<li class=\"muted\">无</li>"

    # Full official/free resource directory (all 51 domains, not only hit domains)
    tax = load_taxonomy()
    src_data = load_sources()
    src_defs = src_data.get("resources") or {}
    src_cats = src_data.get("categories") or {}

    def pick_res(ids: Any) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for rid in ids or []:
            r = src_defs.get(str(rid))
            if isinstance(r, dict):
                item = dict(r)
                item["id"] = str(rid)
                out.append(item)
        return out

    dir_parts: List[str] = []
    for tcat in tax.get("categories") or []:
        tcid = str(tcat.get("id") or "")
        tlabel = str(tcat.get("label") or tcid)
        ticon = str(tcat.get("icon") or "•")
        tsrc = src_cats.get(tcid) or {}
        if tcat.get("mode") == "structural":
            dir_parts.append(
                f'<h3>{ticon} {esc(tlabel)}</h3>'
                + (f'<div class="res-note">{esc(tsrc.get("note"))}</div>' if tsrc.get("note") else "")
                + res_links(pick_res(tsrc.get("resources")))
            )
            continue
        cat_res = ""
        if tsrc.get("resources"):
            cat_res = (
                f'<div class="xref">📚 通用参考入口：{res_links(pick_res(tsrc.get("resources")))}'
                + (f'<div class="muted small" style="margin-top:6px">{esc(tsrc.get("note"))}</div>' if tsrc.get("note") else "")
                + "</div>"
            )
        cards = []
        srcdoms = tsrc.get("domains") or {}
        for tdom in tcat.get("domains") or []:
            did = str(tdom.get("id") or "")
            d = _find_domain(profile, tcid, did) or {}
            ds = srcdoms.get(did) or {}
            meta = f"{d.get('level_label')} {d.get('score')}" if d else "未命中/未展示"
            cards.append(
                f'<div class="res-card"><div class="rt"><b>{esc(tdom.get("name"))}</b><span class="muted small">{esc(meta)}</span></div>'
                f'{res_links(pick_res(ds.get("resources")))}'
                + (f'<div class="res-note">{esc(ds.get("note"))}</div>' if ds.get("note") else "")
                + "</div>"
            )
        dir_parts.append(f'<h3>{ticon} {esc(tlabel)}</h3>{cat_res}<div class="res-grid">{"".join(cards)}</div>')
    directory_html = "".join(dir_parts)
    source_count = int((profile.get("sources") or {}).get("count") or 0)
    source_notes = (profile.get("sources") or {}).get("notes") or ""
    fiction_note = (profile.get("sources") or {}).get("fiction_note") or ""

    page = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>知识领域拆解 · {esc(b['label'])}</title>
<style>
:root{{--bg:#0f1117;--card:#181b24;--line:#2a2f3d;--fg:#e8ebf2;--muted:#9aa3b5;--accent:#7aa2ff;--hard:#ff8b6b;--soft:#4cd4a0;--narr:#b58cff}}
*{{box-sizing:border-box}}body{{margin:0;background:radial-gradient(1000px 500px at 85% -5%,#1d2640 0,transparent 60%),var(--bg);color:var(--fg);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;line-height:1.6}}
.wrap{{max-width:1280px;margin:0 auto;padding:26px 16px 56px}}h1{{font-size:clamp(22px,3vw,32px);margin:0 0 6px}}h2{{font-size:17px;margin:0 0 10px}}
.sub{{color:var(--muted);font-size:13px;margin-bottom:10px}}.note{{color:#cfd5e3;font-size:12.5px;background:rgba(122,162,255,.08);border-left:3px solid var(--accent);padding:10px 12px;border-radius:8px;margin:10px 0}}
.metrics{{display:flex;flex-wrap:wrap;gap:10px;margin:12px 0}}.metric{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:10px 14px;min-width:130px;flex:1 1 130px}}
.metric b{{display:block;font-size:20px;color:var(--accent)}}.metric span{{color:var(--muted);font-size:12px}}
.panel{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px;margin:14px 0}}.purpose{{color:var(--muted);font-size:12.5px;margin-bottom:10px}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px}}.card{{background:#141821;border:1px solid var(--line);border-radius:12px;padding:12px}}
.card-top{{display:flex;justify-content:space-between;align-items:center;gap:8px}}.finding{{font-size:12.5px;color:#cfd5e3;margin:6px 0}}
.kv{{display:flex;gap:8px;font-size:12px;margin:4px 0}}.kv b{{flex:0 0 120px;color:var(--muted);font-weight:500}}.kv span{{color:#d8deea;word-break:break-word}}
.ev{{font-size:12px;color:#b8c0d4;margin-top:4px;border-left:2px solid #2f3850;padding-left:6px}}.muted{{color:var(--muted)}}.small{{font-size:12px}}
.scroll{{overflow-x:auto}}table{{width:100%;border-collapse:collapse;font-size:13px}}th,td{{padding:8px 8px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}}th{{color:var(--muted);font-weight:600;white-space:nowrap}}td.num{{font-variant-numeric:tabular-nums;text-align:right;white-space:nowrap}}
.evcell{{min-width:210px;color:#b8c0d4;font-size:12px}}.rescell{{min-width:190px;max-width:300px}}
.badge{{display:inline-block;padding:1px 7px;border-radius:999px;font-size:11px;font-weight:600;white-space:nowrap}}
.lv-core{{background:rgba(255,139,107,.18);color:var(--hard)}}.lv-important{{background:rgba(255,180,84,.16);color:#ffb454}}.lv-background{{background:rgba(122,162,255,.16);color:#cfe0ff}}.lv-edge{{background:#202433;color:var(--muted)}}
.tp-hard{{background:rgba(255,139,107,.14);color:var(--hard)}}.tp-soft{{background:rgba(76,212,160,.14);color:var(--soft)}}.tp-narrative{{background:rgba(181,140,255,.14);color:var(--narr)}}
.cf-high{{background:rgba(76,212,160,.16);color:var(--soft)}}.cf-mid{{background:rgba(255,180,84,.16);color:#ffb454}}.cf-low{{background:#202433;color:var(--muted)}}
.bars{{display:inline-flex;align-items:flex-end;gap:2px;height:24px;vertical-align:middle}}.bar{{display:inline-block;width:5px;background:var(--accent);border-radius:2px 2px 0 0;opacity:.9}}
.xref{{font-size:12px;color:#cfd5e3;background:rgba(122,162,255,.07);border-radius:8px;padding:8px 10px;margin:0 0 10px}}
.reslinks{{display:flex;flex-wrap:wrap;gap:6px;margin-top:4px}}.reslinks a{{display:inline-block;font-size:11.5px;color:#cfe0ff;text-decoration:none;background:rgba(122,162,255,.10);border:1px solid rgba(122,162,255,.25);border-radius:999px;padding:2px 8px;line-height:1.5}}.reslinks a:hover{{background:rgba(122,162,255,.22)}}
.res-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:10px;margin:8px 0 14px}}.res-card{{background:#141821;border:1px solid var(--line);border-radius:12px;padding:10px}}.res-card .rt{{display:flex;justify-content:space-between;gap:8px;align-items:center;font-size:13px}}
.res-note{{font-size:12px;color:var(--muted);margin:4px 0 8px}}details.panel>summary{{cursor:pointer;list-style:none}}details.panel>summary::-webkit-details-marker{{display:none}}details.panel>summary h2{{margin:0}}
.filters{{display:flex;gap:8px;flex-wrap:wrap;margin:12px 0 0}}.filters button{{background:#202433;color:var(--fg);border:1px solid var(--line);border-radius:999px;padding:4px 12px;font-size:12px;cursor:pointer}}.filters button.active{{background:rgba(122,162,255,.2);border-color:var(--accent);color:#cfe0ff}}
ul{{margin:6px 0;padding-left:20px}}li{{margin:3px 0;font-size:13px;color:#cfd5e3}}.foot{{color:var(--muted);font-size:12px;margin-top:22px;text-align:center}}
@media (max-width:760px){{th,td{{padding:7px 6px;font-size:12px}}.evcell{{min-width:170px}}}}
</style></head><body><div class="wrap">
<h1>📚 知识领域拆解 <span class="muted" style="font-size:14px;font-weight:400">自动候选 · 待人工核验</span></h1>
<div class="sub"><a href="../index.html" style="color:#7c4a2d">🏠 项目总览</a> · <a href="../world/world-map.html" style="color:#7c4a2d">🗺️ 世界地图</a> · <a href="../martial/martial-map.html" style="color:#7c4a2d">🥋 武学体系</a></div>
<div class="sub">{esc(b['label'])} · 生成时间 {esc(profile['generated_at'])} · {b['chapters']} 章 / {b['chars']} 字符（含标点）</div>
<div class="note">{esc(profile['disclaimer'])}</div>
<div class="note">📚 本报告已为每个领域匹配官方/学术/公益的免费参考入口（共 {source_count} 个站点，标注主办方与访问方式）；自动结果只是线索，硬知识请按入口交叉核对。</div>
<div class="metrics">
<div class="metric"><b>{core_count}</b><span>核心 / 重要领域</span></div>
<div class="metric"><b>{hard_count}</b><span>需核验硬知识领域</span></div>
<div class="metric"><b>{hit_count}</b><span>命中领域总数</span></div>
<div class="metric"><b>{source_count}</b><span>官方/免费参考站</span></div>
</div>
<div class="filters"><button class="active" data-f="all">全部</button><button data-f="core">只看核心</button><button data-f="important">核心+重要</button><button data-f="hard">只看硬知识</button></div>
{''.join(category_html)}
<details class="panel" open><summary><h2>📚 官方免费参考目录（全 51 领域 · {source_count} 个入口）</h2></summary>
<div class="note">{esc(source_notes)}</div>
<div class="note">{esc(fiction_note)}</div>
{directory_html}
</details>
<div class="panel"><h2>🩺 硬知识核验清单</h2><ul>{hard_html}</ul></div>
<div class="panel"><h2>⚠️ 提醒与边界</h2><ul>{warn_html}</ul></div>
<div class="panel"><h2>🔬 方法说明</h2><div class="kv"><b>扫描范围</b><span>{esc(profile['method']['scope'])}</span></div><div class="kv"><b>评分口径</b><span>{esc(profile['method']['score'])}</span></div><div class="kv"><b>层级</b><span>{esc(profile['method']['level'])}</span></div><div class="kv"><b>边界</b><span>{esc(profile['method']['note'])}</span></div></div>
<div class="foot">novel-style-forge · knowledge_map · 另见 knowledge-gaps.md / knowledge-usage.md / knowledge-map.json</div>
</div>
<script>
document.querySelectorAll('.filters button').forEach(btn=>{{btn.addEventListener('click',()=>{{
document.querySelectorAll('.filters button').forEach(b=>b.classList.remove('active'));btn.classList.add('active');
const f=btn.dataset.f;
document.querySelectorAll('.dom-table tbody tr').forEach(tr=>{{
const lv=tr.dataset.level||'', tp=tr.dataset.type||'';
const show = f==='all' || (f==='core'&&lv==='core') || (f==='important'&&(lv==='core'||lv==='important')) || (f==='hard'&&tp==='hard');
tr.style.display = show ? '' : 'none';
}});
}});}});
</script></body></html>"""
    return page


def write_outputs(profile: Dict[str, Any], out_root: Path) -> Path:
    out = out_root / "knowledge"
    out.mkdir(parents=True, exist_ok=True)
    (out / "knowledge-map.json").write_text(json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "knowledge-map.md").write_text(render_md(profile), encoding="utf-8")
    (out / "knowledge-map.html").write_text(render_html(profile), encoding="utf-8")
    (out / "knowledge-gaps.md").write_text(render_gaps_md(profile), encoding="utf-8")
    (out / "knowledge-usage.md").write_text(render_usage_md(profile), encoding="utf-8")
    (out / "knowledge-resources.md").write_text(render_resources_md(profile), encoding="utf-8")
    return out


def cmd_scan(args: argparse.Namespace) -> int:
    src_p = Path(args.source).expanduser().resolve()
    bm_p = Path(args.book_map).expanduser().resolve()
    if not src_p.exists():
        safe_console(f"错误：找不到对标源：{src_p}")
        return 1
    if not bm_p.exists():
        safe_console(f"错误：找不到 book-map.json：{bm_p}")
        return 1
    out_root = Path(args.out).expanduser().resolve()
    tag_p = Path(args.tags).expanduser().resolve() if args.tags else None
    safe_console(f"[INFO] 知识领域拆解：{src_p}")
    profile = build_profile(str(src_p), bm_p, out_root, tag_p, max(5, args.top))
    out = write_outputs(profile, out_root)
    safe_console(f"[OK] 知识领域拆解完成：{out}")
    for cat in profile["categories"]:
        if cat["mode"] == "structural":
            safe_console(f"{cat['icon']} {cat['label']}：结构统计已生成")
        else:
            top = (cat.get("domains") or [])[:4]
            safe_console(f"{cat['icon']} {cat['label']}：" + ("、".join(f"{d['name']}({d['score']},{d['level']})" for d in top) or "—"))
    if profile.get("warnings"):
        safe_console(f"提醒 {len(profile['warnings'])} 条；详见 knowledge-map.md")
    if profile.get("sources"):
        safe_console(f"免费参考入口 {profile['sources'].get('count', 0)} 个；详见 knowledge-resources.md")
    return 0


def add_knowledge_subparser(parser: argparse.ArgumentParser) -> None:
    ks = parser.add_subparsers(dest="knowledge_command", required=True)
    ps = ks.add_parser("scan", help="扫描生成知识领域分布图、补课清单与用法清单")
    ps.add_argument("source", help="对标文件或目录")
    ps.add_argument("--book-map", required=True, help="book_scan.py 生成的 book-map.json")
    ps.add_argument("--out", required=True, help="deep-dive 输出目录")
    ps.add_argument("--tags", default="", help="可选 tag-profile.json（默认读取 <out>/tags/tag-profile.json）")
    ps.add_argument("--top", type=int, default=20, help="每大类保留候选数（默认 20，基本覆盖清单全部领域）")
    ps.set_defaults(knowledge_func=cmd_scan)


def dispatch_knowledge(args: argparse.Namespace) -> int:
    fn = getattr(args, "knowledge_func", None)
    if fn is None:
        safe_console("错误：请使用 knowledge 的子命令 scan")
        return 1
    return int(fn(args) or 0)