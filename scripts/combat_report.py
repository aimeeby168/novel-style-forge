#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""combat_report.py — 打斗场景拆解的 Markdown / Brief / HTML 渲染（Skill v3.22.0）"""
from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any, Dict, List

BEAT_LABELS = {
    "standoff": "对峙",
    "probe": "试探",
    "exchange": "交手",
    "escalation": "升级",
    "turning": "转折",
    "climax": "高潮",
    "aftermath": "余波/收束",
}
BEAT_ORDER = ["standoff", "probe", "exchange", "escalation", "turning", "climax", "aftermath"]
FLAG_NAMES = {
    "move_listing": "打斗报菜名",
    "action_log": "战斗流水账",
    "no_space": "空间缺失",
    "no_cost": "无代价开挂",
    "no_aftermath": "无余波收束",
    "dialogue_retelling": "对白转述打斗",
}


def _qtable(metrics: Dict[str, Any]) -> List[str]:
    lines = ["| 指标 | P25 | P50（中位） | P75 | 均值 |", "|---|---:|---:|---:|---:|"]
    labels = {
        "scene_chars": "场景字数",
        "sentence_len_mean": "句均长（字）",
        "short_sentence_ratio": "短句占比（≤12字）",
        "dialogue_ratio": "对白句占比",
        "action_density": "动作词密度（/100字）",
        "impact_density": "受击/结果词密度（/100字）",
        "space_density": "空间锚点密度（/100字）",
        "psych_density": "心理描写密度（/100字）",
        "cost_density": "代价/消耗密度（/100字）",
        "beat_coverage": "节拍覆盖率（/7拍）",
    }
    for k, label in labels.items():
        m = metrics.get(k) or {}
        lines.append(f"| {label} | {m.get('p25', 0)} | {m.get('p50', 0)} | {m.get('p75', 0)} | {m.get('mean', 0)} |")
    return lines


def write_markdown(out_dir: Path, data: Dict[str, Any]) -> None:
    s = data.get("summary") or {}
    lines: List[str] = []
    lines.append(f"# 打斗场景描写拆解报告 · {data.get('book') or ''}")
    lines.append("")
    lines.append(f"- 生成时间：{data.get('generated_at')} ｜ 模块版本：{data.get('module_version')} ｜ 词表版本：{(data.get('taxonomy') or {}).get('version')}")
    lines.append(f"- 源文件：`{data.get('source')}`")
    lines.append(f"- 扫描：{s.get('chapters', 0)} 章 / {s.get('paragraphs', 0)} 段；识别打斗场景 **{s.get('scenes', 0)}** 场，覆盖 {s.get('scene_paragraphs', 0)} 段（{round(float(s.get('scene_paragraph_ratio') or 0) * 100, 1)}%），场景文本 {s.get('scene_chars', 0)} 字（{round(float(s.get('scene_char_ratio') or 0) * 100, 1)}%）。")
    lines.append("")
    lines.append("## 1. 场景类型与结果分布")
    lines.append("")
    lines.append("| 类型 | 场数 | 平均字数 | 平均分 | 常见结局 | 常见反例 |")
    lines.append("|---|---:|---:|---:|---|---|")
    for p in data.get("patterns") or []:
        outs = "、".join(f"{k}({v})" for k, v in list((p.get("outcomes") or {}).items())[:3]) or "未明"
        flags = "、".join(f"{FLAG_NAMES.get(k, k)}({v})" for k, v in list((p.get("flag_counts") or {}).items())[:3]) or "-"
        lines.append(f"| {p.get('name')} | {p.get('scene_count')} | {p.get('avg_chars')} | {p.get('avg_score')} | {outs} | {flags} |")
    if not (data.get("patterns") or []):
        lines.append("| 未识别 | 0 | 0 | 0 | - | - |")
    lines.append("")
    lines.append("## 2. 打斗文笔节奏基准（本书）")
    lines.append("")
    lines.extend(_qtable(data.get("metrics") or {}))
    lines.append("")
    lines.append("## 3. 节奏拍点与可迁移模板（自动归纳）")
    lines.append("")
    for p in data.get("patterns") or []:
        if int(p.get("scene_count") or 0) <= 0:
            continue
        seqs = " / ".join(f"{x.get('label')}×{x.get('count')}" for x in (p.get("common_beat_sequences") or [])[:2]) or "未识别"
        acts = "、".join(f"{k}({v})" for k, v in list((p.get("top_action_types") or {}).items())[:4]) or "未分类"
        bp = "、".join(f"{BEAT_LABELS.get(k, k)}{round(float(v or 0) * 100)}%" for k, v in (p.get("beat_presence") or {}).items())
        lines.append(f"- **{p.get('name')}**（{p.get('scene_count')} 场）：节拍 `{seqs}`；动作类型 {acts}；节拍出现率：{bp or '-'}。")
    lines.append("")
    lines.append("## 4. 反例检测")
    lines.append("")
    ce = data.get("counterexamples") or {}
    counts = ce.get("counts") or {}
    if counts:
        lines.append("| 反例 | 命中场数 | 示例场景 |")
        lines.append("|---|---:|---|")
        for fid, cnt in sorted(counts.items(), key=lambda kv: -kv[1]):
            ex = "、".join((ce.get("examples") or {}).get(fid) or []) or "-"
            lines.append(f"| {FLAG_NAMES.get(fid, fid)} `{fid}` | {cnt} | {ex} |")
    else:
        lines.append("未命中反例提示。")
    lines.append("")
    lines.append("## 5. 全部打斗场景索引")
    lines.append("")
    lines.append("| 场景 | 章 | 段落 | 类型 | 结果 | 参战人 | 评分 | 置信 | 字数 | 反例 |")
    lines.append("|---|---:|---|---|---|---|---:|---|---:|---|")
    for sc in data.get("scenes") or []:
        ppl = "、".join(sc.get("participants") or []) or "未识别"
        fl = "、".join(FLAG_NAMES.get(f.get("id"), f.get("id")) for f in (sc.get("flags") or [])) or "-"
        lines.append(
            f"| {sc.get('id')} | {sc.get('chapter')} | {sc.get('paragraph_start')}-{sc.get('paragraph_end')} | "
            f"{sc.get('type_name')} | {(sc.get('outcome') or {}).get('label', '未明')} | {ppl} | "
            f"{sc.get('score')} | {sc.get('confidence')} | {sc.get('chars')} | {fl} |"
        )
    lines.append("")
    lines.append("## 6. 高置信场景样例（评分前 12）")
    lines.append("")
    top = sorted(data.get("scenes") or [], key=lambda x: (-float(x.get("score") or 0), -int(x.get("chars") or 0)))[:12]
    for sc in top:
        lines.append(f"### {sc.get('id')} · 第{sc.get('chapter')}章 段{sc.get('paragraph_start')}-{sc.get('paragraph_end')} · {sc.get('type_name')}")
        lines.append("")
        lines.append(f"- 结局：{(sc.get('outcome') or {}).get('label', '未明')}；参战人：{'、'.join(sc.get('participants') or []) or '未识别'}；地点：{sc.get('location') or '未识别'}；评分 {sc.get('score')}（{sc.get('confidence')}）")
        seq = " → ".join(BEAT_LABELS.get(b, b) for b in (sc.get("beat_sequence") or [])) or "未识别"
        lines.append(f"- 节拍：{seq}")
        acts = sc.get("actions") or []
        if acts:
            lines.append("- 动作链（前 6 拍）：" + "；".join(
                f"{a.get('actor') or '某人'}→{'/'.join(a.get('action_types') or [])}"
                + (f"（{a.get('target')}）" if a.get("target") else "")
                + (f" 命中:{a.get('impact')}" if a.get("impact") else "")
                for a in acts[:6]
            ))
        if sc.get("flags"):
            lines.append("- 反例提示：" + "、".join(FLAG_NAMES.get(f.get("id"), f.get("id")) for f in sc.get("flags") or []))
        for b in sc.get("key_sentences") or []:
            lines.append(f"- 「{b.get('text')}」")
        lines.append("")
    sl = data.get("self_learning") or {}
    loc = sl.get("local") or {}
    lines.append("## 7. 自识别与自动进化")
    lines.append("")
    lines.append(f"- 本书本地动作词：{len(loc.get('local_actions') or [])} 个：{'、'.join((loc.get('local_actions') or [])[:20]) or '无'}")
    lines.append(f"- 本书本地拟声/声响词：{len(loc.get('onomatopoeia') or [])} 个：{'、'.join((loc.get('onomatopoeia') or [])[:20]) or '无'}")
    props = sl.get("proposals") or []
    lines.append(f"- 跨书晋升提议：{len(props)} 条" + ("：" + "、".join(f"{p.get('kind')}:{p.get('term')}({p.get('book_count')}本)" for p in props[:10]) if props else "（需 ≥3 本书复现才会出现）"))
    fb = sl.get("feedback") or {}
    lines.append(f"- 人工反馈（module=combat）：{fb.get('total', 0)} 条；类型：{fb.get('by_kind') or '无'}")
    lines.append("")
    lines.append("## 8. 缺口与说明")
    lines.append("")
    gaps = data.get("gaps") or []
    if gaps:
        for g in gaps:
            lines.append(f"- {g}")
    else:
        lines.append("- 暂无自动识别的缺口。")
    for n in data.get("notes") or []:
        lines.append(f"- {n}")
    lines.append("")
    (out_dir / "combat-map.md").write_text("\n".join(lines), encoding="utf-8")


def write_brief(out_dir: Path, data: Dict[str, Any]) -> None:
    s = data.get("summary") or {}
    m = data.get("metrics") or {}
    lines = [f"# 打斗场景拆解 Brief · {data.get('book') or ''}", ""]
    lines.append(f"- 全书 {s.get('chapters', 0)} 章，识别打斗场景 {s.get('scenes', 0)} 场；类型分布：{s.get('type_counts') or '无'}。")
    lines.append(f"- 场景字数中位 {((m.get('scene_chars') or {}).get('p50', 0))} 字；句均长中位 {((m.get('sentence_len_mean') or {}).get('p50', 0))} 字；短句占比中位 {((m.get('short_sentence_ratio') or {}).get('p50', 0))}；对白占比中位 {((m.get('dialogue_ratio') or {}).get('p50', 0))}。")
    lines.append(f"- 动作词密度中位 {((m.get('action_density') or {}).get('p50', 0))}/100 字；受击词密度中位 {((m.get('impact_density') or {}).get('p50', 0))}/100 字；空间锚点密度中位 {((m.get('space_density') or {}).get('p50', 0))}/100 字。")
    lines.append("")
    lines.append("## 类型模板（自动归纳，写前参考）")
    lines.append("")
    pats = data.get("patterns") or []
    if not pats:
        lines.append("- 未识别到打斗类型模板，先检查源文本或补词表/人工卡。")
    for p in pats[:8]:
        seqs = " / ".join(x.get("label") or "" for x in (p.get("common_beat_sequences") or [])[:2]) or "未识别"
        acts = "、".join(list((p.get("top_action_types") or {}).keys())[:4]) or "未分类"
        lines.append(f"- **{p.get('name')}**（{p.get('scene_count')}场，均{p.get('avg_chars')}字，均分{p.get('avg_score')}）：常见节拍 {seqs}；动作 {acts}；常见结局 {'、'.join(list((p.get('outcomes') or {}).keys())[:2]) or '未明'}。")
    lines.append("")
    lines.append("## 写打斗场景自检（来自本书反例统计）")
    lines.append("")
    fc = s.get("flag_counts") or {}
    if fc:
        for fid, cnt in sorted(fc.items(), key=lambda kv: -kv[1]):
            lines.append(f"- {FLAG_NAMES.get(fid, fid)}（{fid}）：{cnt} 场命中——写时避免同类问题。")
    else:
        lines.append("- 自动反例提示为 0，仍需人工复核动作链/空间/代价/余波。")
    lines.append("")
    lines.append("## 样例场景")
    lines.append("")
    for sc in sorted(data.get("scenes") or [], key=lambda x: (-float(x.get("score") or 0), -int(x.get("chars") or 0)))[:4]:
        seq = "→".join(BEAT_LABELS.get(b, b) for b in (sc.get("beat_sequence") or [])) or "未识别"
        lines.append(f"- {sc.get('id')} 第{sc.get('chapter')}章·{sc.get('type_name')}·{seq}·{(sc.get('outcome') or {}).get('label', '未明')}")
    sl = data.get("self_learning") or {}
    loc = sl.get("local") or {}
    lines.append("")
    lines.append(f"自识别：本地动作词 {len(loc.get('local_actions') or [])}、本地拟声 {len(loc.get('onomatopoeia') or [])}；跨书提议 {len(sl.get('proposals') or [])} 条；人工反馈 {((sl.get('feedback') or {}).get('total', 0))} 条。")
    if data.get("gaps"):
        lines.append("缺口：" + "；".join(data.get("gaps") or []))
    lines.append("")
    (out_dir / "combat-brief.md").write_text("\n".join(lines), encoding="utf-8")


def _esc(x: Any) -> str:
    return html.escape("" if x is None else str(x), quote=True)


def write_html(out_dir: Path, data: Dict[str, Any]) -> None:
    s = data.get("summary") or {}
    m = data.get("metrics") or {}
    scenes = data.get("scenes") or []
    patterns = data.get("patterns") or []
    ce = data.get("counterexamples") or {}
    sl = data.get("self_learning") or {}
    loc = sl.get("local") or {}
    book = _esc(data.get("book") or "未命名")
    detail_limit = 90
    top_scenes = sorted(scenes, key=lambda x: (-float(x.get("score") or 0), -int(x.get("chars") or 0)))[:detail_limit]

    css = """
:root{--bg:#f7f3ec;--card:#fffdf9;--ink:#2f2a24;--muted:#7a7064;--line:#e6dccd;--accent:#8a5a44;--accent2:#b07a54;--red:#a94438;--amber:#a66a1f;--green:#4f6f52;--shadow:0 2px 10px rgba(80,55,35,.06)}
*{box-sizing:border-box}
body{margin:0;background:linear-gradient(180deg,#faf7f1,#f3ede2 500px,#f7f3ec);color:var(--ink);font-family:"Noto Sans SC","PingFang SC","Microsoft YaHei",system-ui,sans-serif;line-height:1.65}
.wrap{max-width:1180px;margin:0 auto;padding:22px 16px 60px}
header{background:linear-gradient(135deg,#5d4033,#8a5a44 55%,#b07a54);color:#fff;border-radius:18px;padding:24px 24px 20px;box-shadow:var(--shadow)}
header h1{margin:0 0 6px;font-size:24px;letter-spacing:.5px}
header .sub{opacity:.9;font-size:13px;word-break:break-all}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px;margin:16px 0}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 16px;box-shadow:var(--shadow)}
.card .k{color:var(--muted);font-size:12px}.card .v{font-size:22px;font-weight:700;margin-top:2px;color:var(--accent)}
section{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:18px;margin:14px 0;box-shadow:var(--shadow)}
h2{margin:0 0 12px;font-size:18px;color:#4a372c}
h3{margin:0 0 6px;font-size:15px}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{padding:8px 8px;border-bottom:1px solid var(--line);vertical-align:top;text-align:left}
th{position:sticky;top:0;background:#f5eee4;z-index:1;color:#5d4a3d}
tr:hover td{background:#fbf7ef}
.badge{display:inline-block;padding:1px 7px;border-radius:999px;font-size:11px;border:1px solid var(--line);background:#faf6ef;white-space:nowrap;margin:1px}
.b-red{color:var(--red);border-color:#e3b8b2;background:#fdf3f1}.b-amber{color:var(--amber);border-color:#ead0a8;background:#fef8ee}.b-green{color:var(--green);border-color:#c9d8c8;background:#f4f9f3}
.filters{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:10px}
.filters input,.filters select{padding:7px 10px;border:1px solid var(--line);border-radius:9px;background:#fff;color:var(--ink);font-size:13px}
.filters input{flex:1;min-width:180px}
.table-wrap{overflow:auto;max-height:560px;border:1px solid var(--line);border-radius:10px}
.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:12px}
.pattern{border:1px solid var(--line);border-radius:12px;padding:12px 14px;background:#fdfaf5}
.pattern .meta{color:var(--muted);font-size:12px}
.scene{border:1px solid var(--line);border-radius:12px;padding:13px 14px;margin:10px 0;background:#fefcf8}
.scene .head{display:flex;flex-wrap:wrap;gap:6px;align-items:center;justify-content:space-between}
.scene .title{font-weight:700;color:#4a372c}
.quote{border-left:3px solid var(--accent2);padding:3px 9px;margin:5px 0;color:#5a4c40;background:#f9f4ec;border-radius:0 6px 6px 0;font-size:12.5px}
.actions{margin:6px 0;padding-left:18px;font-size:12.5px}
.metrics{display:flex;flex-wrap:wrap;gap:6px;margin:6px 0}
.small{color:var(--muted);font-size:12px}
.gap{color:var(--red)}
footer{color:var(--muted);font-size:12px;text-align:center;margin-top:20px}
@media(max-width:640px){.wrap{padding:12px 10px 40px}header{padding:18px 16px}header h1{font-size:20px}section{padding:14px;border-radius:13px}th,td{padding:6px 6px;font-size:12px}}
"""

    def flag_html(flags: List[Dict[str, Any]]) -> str:
        if not flags:
            return '<span class="badge b-green">无</span>'
        return "".join(f'<span class="badge b-amber">{_esc(FLAG_NAMES.get(f.get("id"), f.get("id")))}</span>' for f in flags)

    def conf_class(c: str) -> str:
        return {"high": "b-green", "medium": "b-amber", "low": "b-red", "manual": "b-green"}.get(c, "b-amber")

    parts: List[str] = []
    parts.append(f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>打斗场景描写拆解 · {book}</title><style>{css}</style></head><body><div class="wrap">
<header><h1>⚔️ 打斗场景描写拆解 · {book}</h1>
<div class="sub">生成时间：{_esc(data.get('generated_at'))} ｜ 模块 v{_esc(data.get('module_version'))} ｜ 词表 v{_esc((data.get('taxonomy') or {}).get('version'))} ｜ 源文件：{_esc(data.get('source'))}</div></header>
<div class="cards">
<div class="card"><div class="k">识别场景</div><div class="v">{s.get('scenes', 0)} 场</div><div class="small">{s.get('scene_paragraphs', 0)} 段 / {s.get('scene_chars', 0)} 字</div></div>
<div class="card"><div class="k">场景占全书</div><div class="v">{round(float(s.get('scene_char_ratio') or 0) * 100, 1)}%</div><div class="small">按字数 · 段落占比 {round(float(s.get('scene_paragraph_ratio') or 0) * 100, 1)}%</div></div>
<div class="card"><div class="k">高置信</div><div class="v">{(s.get('confidence_counts') or {}).get('high', 0)} 场</div><div class="small">中 {(s.get('confidence_counts') or {}).get('medium', 0)} · 低 {(s.get('confidence_counts') or {}).get('low', 0)}</div></div>
<div class="card"><div class="k">反例提示</div><div class="v">{sum((s.get('flag_counts') or {}).values())} 处</div><div class="small">人工复核后可用反馈校准</div></div>
<div class="card"><div class="k">跨书晋升提议</div><div class="v">{len(sl.get('proposals') or [])} 条</div><div class="small">≥3 本书复现才提出</div></div>
</div>""")

    # 类型分布
    type_counts = s.get("type_counts") or {}
    parts.append('<section><h2>1. 场景类型分布</h2><div class="metrics">')
    if type_counts:
        for k, v in type_counts.items():
            parts.append(f'<span class="badge">{_esc(k)}：{v} 场</span>')
    else:
        parts.append('<span class="small">未识别到打斗场景</span>')
    parts.append('</div>')
    parts.append('<h3 style="margin-top:12px">类型模板（自动归纳）</h3><div class="grid2">')
    for p in patterns:
        seqs = " / ".join(f"{x.get('label')}×{x.get('count')}" for x in (p.get("common_beat_sequences") or [])[:2]) or "未识别"
        acts = "、".join(list((p.get("top_action_types") or {}).keys())[:5]) or "未分类"
        outs = "、".join(f"{k}({v})" for k, v in list((p.get("outcomes") or {}).items())[:3]) or "未明"
        parts.append(
            f'<div class="pattern"><h3>{_esc(p.get("name"))} <span class="meta">· {p.get("scene_count")} 场 · 均 {p.get("avg_chars")} 字 · 均分 {p.get("avg_score")}</span></h3>'
            f'<div class="small">常见节拍：{_esc(seqs)}</div>'
            f'<div class="small">动作类型：{_esc(acts)}</div>'
            f'<div class="small">结局：{_esc(outs)}</div>'
            f'<div class="small">样例：{_esc("、".join(p.get("example_scene_ids") or []))}</div></div>'
        )
    if not patterns:
        parts.append('<div class="small">暂无类型模板。</div>')
    parts.append('</div></section>')

    # 基准指标
    parts.append('<section><h2>2. 打斗文笔节奏基准（本书分位数）</h2><div class="table-wrap"><table><thead><tr><th>指标</th><th>P25</th><th>P50（中位）</th><th>P75</th><th>均值</th></tr></thead><tbody>')
    labels = {
        "scene_chars": "场景字数",
        "sentence_len_mean": "句均长（字）",
        "short_sentence_ratio": "短句占比（≤12字）",
        "dialogue_ratio": "对白句占比",
        "action_density": "动作词密度（/100字）",
        "impact_density": "受击/结果词密度（/100字）",
        "space_density": "空间锚点密度（/100字）",
        "psych_density": "心理描写密度（/100字）",
        "cost_density": "代价/消耗密度（/100字）",
        "beat_coverage": "节拍覆盖率（/7拍）",
    }
    for k, label in labels.items():
        q = m.get(k) or {}
        parts.append(f'<tr><td>{_esc(label)}</td><td>{q.get("p25", 0)}</td><td><b>{q.get("p50", 0)}</b></td><td>{q.get("p75", 0)}</td><td>{q.get("mean", 0)}</td></tr>')
    parts.append('</tbody></table></div></section>')

    # 场景表
    all_types = sorted({str(sc.get("type") or "other") for sc in scenes})
    type_options = "".join(f'<option value="{_esc(t)}">{_esc(next((p.get("name") for p in patterns if p.get("type") == t), t))}</option>' for t in all_types)
    flag_options = "".join(f'<option value="{_esc(fid)}">{_esc(FLAG_NAMES.get(fid, fid))}</option>' for fid in (s.get("flag_counts") or {}))
    parts.append(f"""<section><h2>3. 全部打斗场景（{len(scenes)} 场）</h2>
<div class="filters">
<input id="q" type="search" placeholder="搜索：人物 / 地点 / 招式 / 场景编号 / 证据句">
<select id="ftype"><option value="">全部类型</option>{type_options}</select>
<select id="fflag"><option value="">全部反例</option>{flag_options}</select>
</div>
<div class="table-wrap"><table id="sceneTable"><thead><tr><th>场景</th><th>章/段</th><th>类型</th><th>结果</th><th>参战人</th><th>评分</th><th>字数</th><th>反例</th></tr></thead><tbody>""")
    for sc in scenes:
        ppl = "、".join(sc.get("participants") or []) or "未识别"
        flags = sc.get("flags") or []
        fids = " ".join(str(f.get("id")) for f in flags)
        search_blob = " ".join([
            str(sc.get("id")), str(sc.get("chapter")), str(sc.get("type_name")),
            sc.get("location") or "", ppl, " ".join(b.get("text") or "" for b in (sc.get("key_sentences") or [])),
            " ".join(t.get("name") or "" for t in (sc.get("techniques") or [])),
        ])
        conf = str(sc.get("confidence") or "low")
        parts.append(
            f'<tr data-type="{_esc(sc.get("type"))}" data-flags="{_esc(fids)}" data-search="{_esc(search_blob)}">'
            f'<td><b>{_esc(sc.get("id"))}</b><br><span class="small">{_esc(sc.get("type_name"))} · <span class="badge {conf_class(conf)}">{_esc(conf)}</span></span></td>'
            f'<td>第{_esc(sc.get("chapter"))}章<br><span class="small">段 {_esc(sc.get("paragraph_start"))}-{_esc(sc.get("paragraph_end"))}</span></td>'
            f'<td>{_esc(sc.get("type_name"))}</td>'
            f'<td>{_esc((sc.get("outcome") or {}).get("label", "未明"))}</td>'
            f'<td>{_esc(ppl)}</td><td>{_esc(sc.get("score"))}</td><td>{_esc(sc.get("chars"))}</td>'
            f'<td>{flag_html(flags)}</td></tr>'
        )
    parts.append('</tbody></table></div><div class="small" id="countHint" style="margin-top:8px"></div></section>')

    # 详情卡
    parts.append(f'<section><h2>4. 场景详情卡（评分前 {len(top_scenes)} 场）</h2><div class="small" style="margin-bottom:8px">全量动作链与指标见 combat/scenes.jsonl 与 combat-map.json。</div>')
    for sc in top_scenes:
        seq = " → ".join(BEAT_LABELS.get(b, b) for b in (sc.get("beat_sequence") or [])) or "未识别"
        ppl = "、".join(sc.get("participants") or []) or "未识别"
        loc_txt = sc.get("location") or "未识别"
        mm = sc.get("metrics") or {}
        conf = str(sc.get("confidence") or "low")
        parts.append(f'<div class="scene"><div class="head"><div class="title">{_esc(sc.get("id"))} · 第{_esc(sc.get("chapter"))}章 段{_esc(sc.get("paragraph_start"))}-{_esc(sc.get("paragraph_end"))} · {_esc(sc.get("type_name"))}</div>'
                     f'<div><span class="badge {conf_class(conf)}">置信 {_esc(conf)}</span> <span class="badge">评分 {_esc(sc.get("score"))}</span></div></div>')
        parts.append(f'<div class="small">人物：{_esc(ppl)} ｜ 地点：{_esc(loc_txt)} ｜ 结局：{_esc((sc.get("outcome") or {}).get("label", "未明"))} ｜ 字数：{_esc(sc.get("chars"))} ｜ 段数：{_esc(sc.get("paragraph_count"))}</div>')
        parts.append(f'<div class="metrics"><span class="badge">节拍：{_esc(seq)}</span>'
                     f'<span class="badge">句均 {mm.get("sentence_len_mean")} 字</span>'
                     f'<span class="badge">短句 {round(float(mm.get("short_sentence_ratio") or 0) * 100)}%</span>'
                     f'<span class="badge">对白 {round(float(mm.get("dialogue_ratio") or 0) * 100)}%</span>'
                     f'<span class="badge">动作密度 {mm.get("action_density")}</span>'
                     f'<span class="badge">受击密度 {mm.get("impact_density")}</span>'
                     f'<span class="badge">空间密度 {mm.get("space_density")}</span>'
                     + flag_html(sc.get("flags") or []) + '</div>')
        if sc.get("techniques"):
            parts.append('<div class="small">招式/功法：' + _esc("、".join(f"{t.get('name')}×{t.get('count')}" for t in sc.get("techniques")[:6])) + '</div>')
        if sc.get("weapons"):
            parts.append('<div class="small">兵器/法宝：' + _esc("、".join(f"{t.get('name')}×{t.get('count')}" for t in sc.get("weapons")[:6])) + '</div>')
        acts = sc.get("actions") or []
        if acts:
            parts.append('<ol class="actions">')
            for a in acts[:6]:
                detail = f"{a.get('actor') or '某人'} → {'/'.join(a.get('action_types') or [])}"
                if a.get("weapon"):
                    detail += f"（{a.get('weapon')}）"
                if a.get("target"):
                    detail += f" 对 {a.get('target')}"
                if a.get("impact"):
                    detail += f" · 结果:{a.get('impact')}"
                parts.append(f'<li>{_esc(detail)} <span class="small">{_esc(a.get("clause"))}</span></li>')
            parts.append('</ol>')
        for b in sc.get("key_sentences") or []:
            parts.append(f'<div class="quote"><b>{_esc(b.get("role"))}</b>　{_esc(b.get("text"))}</div>')
        parts.append('</div>')
    if not top_scenes:
        parts.append('<div class="small">无场景。</div>')
    parts.append('</section>')

    # 反例
    parts.append('<section><h2>5. 反例检测</h2>')
    defs = {d.get("id"): d for d in (ce.get("definitions") or []) if isinstance(d, dict)}
    counts = ce.get("counts") or {}
    parts.append('<div class="table-wrap"><table><thead><tr><th>反例</th><th>命中场数</th><th>判定规则</th><th>示例场景</th></tr></thead><tbody>')
    for fid, cnt in sorted(counts.items(), key=lambda kv: -kv[1]):
        d = defs.get(fid) or {}
        ex = "、".join((ce.get("examples") or {}).get(fid) or []) or "-"
        parts.append(f'<tr><td><b>{_esc(FLAG_NAMES.get(fid, fid))}</b> <span class="small">{_esc(fid)}</span></td><td>{cnt}</td><td class="small">{_esc(d.get("desc") or "")}<br>规则：{_esc(d.get("rule") or "")}</td><td>{_esc(ex)}</td></tr>')
    if not counts:
        parts.append('<tr><td colspan="4" class="small">未命中反例提示。</td></tr>')
    parts.append('</tbody></table></div></section>')

    # 自学习
    fb = sl.get("feedback") or {}
    parts.append('<section><h2>6. 自识别与自动进化</h2>')
    parts.append(f'<div class="small">人工卡应用 {data.get("manual_cards_applied", 0)} 张 ｜ 写入本书本地词：动作 {len(loc.get("local_actions") or [])} 个、拟声 {len(loc.get("onomatopoeia") or [])} 个 ｜ 跨书账本覆盖 {sl.get("ledger_books", 0)} 本 ｜ 反馈 {fb.get("total", 0)} 条</div>')
    parts.append('<div class="metrics" style="margin-top:8px">')
    for t in (loc.get("local_actions") or [])[:24]:
        parts.append(f'<span class="badge">动作·{_esc(t)}</span>')
    for t in (loc.get("onomatopoeia") or [])[:16]:
        parts.append(f'<span class="badge">拟声·{_esc(t)}</span>')
    parts.append('</div>')
    props = sl.get("proposals") or []
    if props:
        parts.append('<h3 style="margin-top:10px">晋升提议（需人工确认）</h3><ul>')
        for p in props[:12]:
            parts.append(f'<li><b>{_esc(p.get("kind"))}:{_esc(p.get("term"))}</b> — 来自 {p.get("book_count")} 本书：{_esc("、".join(p.get("books") or []))}；状态 {_esc(p.get("status"))}</li>')
        parts.append('</ul>')
    else:
        parts.append('<div class="small" style="margin-top:8px">暂无跨书晋升提议（同一本地词需在 ≥3 本书复现）。</div>')
    if data.get("gaps"):
        parts.append('<h3 style="margin-top:10px">缺口</h3><ul>')
        for g in data.get("gaps") or []:
            parts.append(f'<li class="gap">{_esc(g)}</li>')
        parts.append('</ul>')
    parts.append('<div class="small" style="margin-top:8px">反馈写入：<code>python -X utf8 scripts/evolve.py record &lt;deep-dive&gt; --module combat --kind accept|reject --target &lt;场景ID或类型&gt; --note "..."</code></div>')
    parts.append('</section>')

    js = """
(function(){
  var q=document.getElementById('q'), ft=document.getElementById('ftype'), ff=document.getElementById('fflag');
  var rows=Array.prototype.slice.call(document.querySelectorAll('#sceneTable tbody tr'));
  var hint=document.getElementById('countHint');
  function apply(){
    var kw=(q&&q.value||'').trim().toLowerCase(), t=ft?ft.value:'', f=ff?ff.value:'', n=0;
    rows.forEach(function(tr){
      var ok=true;
      if(t && tr.getAttribute('data-type')!==t) ok=false;
      if(f && (tr.getAttribute('data-flags')||'').split(/\\s+/).indexOf(f)<0) ok=false;
      if(kw && (tr.getAttribute('data-search')||'').toLowerCase().indexOf(kw)<0) ok=false;
      tr.style.display=ok?'':'none'; if(ok)n++;
    });
    if(hint) hint.textContent='当前显示 '+n+' / '+rows.length+' 场';
  }
  if(q)q.addEventListener('input',apply); if(ft)ft.addEventListener('change',apply); if(ff)ff.addEventListener('change',apply);
  apply();
})();
"""
    parts.append(f'<footer>打斗场景描写拆解（Combat Atlas）· novel-style-forge v{_esc(data.get("module_version"))} · 全量数据见 combat-map.json / scenes.jsonl</footer>')
    parts.append(f'<script>{js}</script></div></body></html>')
    (out_dir / "combat.html").write_text("\n".join(parts), encoding="utf-8")