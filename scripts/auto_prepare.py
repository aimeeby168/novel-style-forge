#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""auto_prepare.py — 健康智能修复 Phase B（六部准备器：武功秘籍内容框架 / 敌方系统卡）

职责：
  - martial_manual：有真实 inputs/martial-manuals.json 时自动 manual build；
    否则确保 manual scan 产物，筛出有原文证据的候选生成自动草稿；
    无合格候选时只生成“准备页”自动草稿，不编造秘籍设定。
  - enemy_system：有真实 enemies/cards/*.json 时自动 enemies aggregate --strict；
    否则确保候选扫描并筛选非噪声候选，调用 enemies prepare 生成取证包/模板/提示词，
    生成“待人工写卡”的自动草稿页，不冒充正式敌方系统卡。

所有自动草稿统一带 <!-- NSFORGE:AUTO_DRAFT --> 标记，JSON 顶层 status=auto_draft；
由 health_heal.py 调用并纳入快照/回滚/状态账本。真实命令覆盖产物后标记消失即自动进阶。
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
DEEP_DIVE = HERE / "deep_dive.py"
AUTO_DRAFT_MARK = "<!-- NSFORGE:AUTO_DRAFT -->"
TZ = timezone(timedelta(hours=8))

MANUAL_TYPES = {"classic_manual", "bloodline_power", "law_dao", "move_set", "technique"}
# 通用噪声标题/前缀：避免把成语、叙事短语、功劳/力道短语当成功法名；不含任何书名专名。
MANUAL_NOISE_PARTS = (
    "正儿八经", "漫不经", "手无缚鸡", "费吹灰", "回天乏术", "好大喜功", "先登", "护驾",
    "此番", "皆无", "算有", "渴望", "博取", "博得", "屡立", "场大", "立大", "十万",
    "人声鼎", "今四海", "今陛下", "江湖术", "之力", "之功", "一回事", "之后", "之前",
)
MANUAL_NOISE_PREFIX = ("只是", "虽然", "刚刚", "地方", "此番", "皆", "算", "渴望", "博取", "博得", "屡", "立", "先登", "护驾")
MANUAL_GENERIC_ONLY = {"内功心法", "体功法", "炼体功法", "功法", "心法", "神通", "秘术", "武学", "招式"}
ENEMY_GROUP_NOISE = {
    "家眷", "家人", "家小", "亲眷", "亲族", "族人", "百姓", "士兵", "军士", "众人", "部下",
    "属下", "随从", "使者", "间谍", "斥候", "细作", "商队", "车队", "人马", "军队", "朝廷",
    "官府", "衙门", "地方", "天下", "世道", "时局", "局势", "情况", "事情", "东西",
    "心里", "心中", "眼中", "脸上", "嘴角", "目光", "眼神", "脸色", "神情", "声音", "气氛",
    "背影", "身影", "气势", "杀意", "敌意", "危机", "危险", "机会", "计划", "阴谋", "消息",
    "情报", "命令", "承诺", "规矩", "道理", "实力", "力量", "速度", "拳头", "手掌",
    "当即", "随即", "立刻", "马上", "顿时", "突然", "忽然", "果然", "仍然", "居然", "竟然",
    "于是", "然后", "但是", "不过", "而且", "并且", "以及", "因为", "所以", "如果", "虽然",
    "可是", "只是", "就是", "还是", "或者", "已经", "曾经", "正在", "还在", "可能", "应该",
    "必须", "需要", "可以", "能够", "自己", "对方", "双方", "大家", "我们", "你们", "他们",
    "她们", "它们", "这里", "那里", "哪里", "什么", "怎么", "为什么", "怎样", "如此", "这样",
    "那样", "一样", "一般", "一直", "始终", "终于", "毕竟", "当然", "其实", "确实", "似乎",
    "仿佛", "好像", "犹如", "如同",
}
ENEMY_BODY_SUFFIX = ("肌", "脸", "眼", "胡", "须", "手", "脚", "腿", "胸", "背", "腰", "肚")


def _now() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")


def _read_json(p: Path) -> Dict[str, Any]:
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _write_json(p: Path, d: Any) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")


def _run(cmd: List[str]) -> Tuple[int, str, str]:
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout or "").strip(), (p.stderr or "").strip()


def _project_source(project: Path) -> str:
    meta = _read_json(project / "project.json")
    return str(meta.get("source") or "")


def _book_map(project: Path, deep: Path) -> Optional[Path]:
    for p in (project / "book-map" / "book-map.json", deep / "book-map.json", project / "book_map" / "book-map.json"):
        if p.is_file():
            return p
    return None


def _mark_html(text: str) -> str:
    if AUTO_DRAFT_MARK not in text:
        text = AUTO_DRAFT_MARK + "\n" + text
    banner = "🚧 自动草稿（auto_draft）· 六部自动准备/取证，未冒充正式完成或 human_confirmed"
    if "<body" in text and "自动草稿" not in text[:2000]:
        idx = text.find(">", text.find("<body"))
        if idx != -1:
            text = text[: idx + 1] + (
                f'\n<div style="margin:0;padding:10px 16px;background:#fff3cd;color:#7a4b00;'
                f'border-bottom:1px solid #f0c36d;font:14px/1.6 system-ui,sans-serif">{banner}</div>'
            ) + text[idx + 1:]
    return text


def _prepend_md_note(text: str, note: str) -> str:
    if note in text[:260]:
        return text
    return f"> 🚧 {note}\n\n" + text


def _draft_page(title: str, project: Path, module: str, summary: str,
                stats: List[Tuple[str, Any]], rows: List[Dict[str, str]],
                columns: List[Tuple[str, str]], steps: List[str], extra_html: str = "") -> str:
    head = "".join(
        f'<div class="stat"><b>{_esc(v)}</b><span>{_esc(k)}</span></div>' for k, v in stats
    )
    th = "".join(f"<th>{_esc(c[1])}</th>" for c in columns)
    body_rows = []
    for r in rows:
        tds = "".join(f"<td>{_esc(r.get(c[0], ''))}</td>" for c in columns)
        body_rows.append(f"<tr>{tds}</tr>")
    if not body_rows:
        body_rows.append(f'<tr><td colspan="{max(1, len(columns))}" class="muted">暂无</td></tr>')
    steps_li = "".join(f"<li><code>{_esc(s)}</code></li>" for s in steps)
    return f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>{_esc(title)}（自动草稿）· {_esc(project.name)}</title>
<style>
:root{{--ink:#1f2933;--muted:#6b7280;--line:#d9d2c3;--paper:#f7f4ec;--card:#fffdf8;--accent:#6b4e2e}}
body{{margin:0;background:var(--paper);color:var(--ink);font-family:"Noto Sans SC","Microsoft YaHei",system-ui,sans-serif;line-height:1.7}}
.wrap{{max-width:1040px;margin:0 auto;padding:20px 16px 52px}}
header{{background:linear-gradient(135deg,#2a241c,#5b452c 60%,#7c5a34);color:#fff8ea;border-radius:16px;padding:20px 22px}}
header h1{{margin:0 0 6px;font-size:24px}}header p{{margin:4px 0;color:#f1e3c9;font-size:13px}}
.stats{{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:10px;margin:14px 0}}
.stat{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:10px 14px}}
.stat b{{display:block;font-size:22px;color:var(--accent)}}.stat span{{font-size:12px;color:var(--muted)}}
section{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 18px;margin:14px 0}}
h2{{font-size:17px;color:#4b3a26;margin:4px 0 10px}}.scroll{{overflow-x:auto}}
table{{width:100%;border-collapse:collapse;font-size:13px}}th,td{{border-bottom:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}}
th{{background:#f3ecdf;color:#4b3a26}}code{{background:#f3eee3;padding:1px 5px;border-radius:5px;font-size:12px}}
.muted{{color:var(--muted);font-size:12.5px}}.tag{{display:inline-block;background:#fff3cd;color:#7a4b00;border-radius:999px;padding:2px 10px;font-size:12px;font-weight:700}}
footer{{font-size:12px;color:var(--muted);margin-top:16px}}
</style></head>
<body>{AUTO_DRAFT_MARK}
<div class="wrap"><header><h1>{_esc(title)} · 自动草稿</h1>
<p>{_esc(project.name)} ｜ 生成：{_esc(_now())} ｜ <span class="tag">auto_draft</span> ｜ 六部准备器</p>
<p>{_esc(summary)}</p></header>
<div class="stats">{head}</div>
<section><h2>🚧 边界</h2><p>本页由 <code>health_heal.py --smart</code>（Phase B）自动生成，只整理原文证据/候选/模板/缺口；不冒充正式完成，不写 <code>human_confirmed</code>。用真实人工卡或真实输入重跑正式命令后，本页会被覆盖，标记消失即自动进阶为“已生成”。</p></section>
{extra_html}
<section><h2>📋 候选/证据</h2><div class="scroll"><table><thead><tr>{th}</tr></thead><tbody>{''.join(body_rows)}</tbody></table></div></section>
<section><h2>🧭 补齐步骤</h2><ol>{steps_li}</ol></section>
<footer>novel-style-forge · auto_prepare.py · {_esc(module)} · auto_draft</footer></div></body></html>"""


def _esc(x: Any) -> str:
    import html
    return html.escape(str(x if x is not None else ""), quote=True)


# ---------------------------------------------------------------------------
# 武功秘籍内容框架
# ---------------------------------------------------------------------------

def _character_names(deep: Path) -> set:
    out = set()
    cdir = deep / "characters"
    for p in (cdir / "characters.json", cdir / "roles.json"):
        if not p.is_file():
            continue
        d = _read_json(p)
        for key in ("characters", "roles", "items", "list"):
            items = d.get(key)
            if isinstance(items, list):
                for it in items:
                    if isinstance(it, dict):
                        name = str(it.get("name") or it.get("title") or "").strip()
                        if name:
                            out.add(name)
    return out


def _manual_candidates(deep: Path) -> Tuple[List[Dict[str, Any]], List[Dict[str, str]], int]:
    p = deep / "martial-manual" / "manual-units.json"
    data = _read_json(p)
    units = data.get("units") or []
    if not isinstance(units, list):
        return [], [], 0
    taxonomy = _read_json(SKILL / "assets" / "manual-taxonomy.json")
    stopwords = set(str(x) for x in (taxonomy.get("stopwords") or []))
    suffixes = tuple(str(x) for x in (taxonomy.get("suffixes") or []) if x)
    names = _character_names(deep)
    selected: List[Dict[str, Any]] = []
    rejected: List[Dict[str, str]] = []
    for u in units:
        title = str(u.get("title") or "").strip()
        reason = ""
        if not title or len(title) < 2 or len(title) > 8:
            reason = "标题长度不合"
        elif title in names or title in stopwords or title in MANUAL_GENERIC_ONLY:
            reason = "人物名/泛词停用"
        elif u.get("type") not in MANUAL_TYPES:
            reason = "非武功秘籍类能力单元"
        elif not any(title.endswith(s) or s in title for s in suffixes):
            reason = "无武功/功法命名特征（疑似人物或叙事词）"
        elif any(x in title for x in MANUAL_NOISE_PARTS) or title.endswith(("之力", "之功")):
            reason = "短语/成语/力道噪声"
        elif title.startswith(MANUAL_NOISE_PREFIX):
            reason = "叙事前缀碎片"
        elif float(u.get("confidence_score") or 0) < 0.75:
            reason = "置信度低于 0.75"
        elif not (u.get("evidence") or []):
            reason = "无原文证据"
        elif str((u.get("facets") or {}).get("evidence") or "") != "explicit_name":
            reason = "非显式名称证据"
        if reason:
            rejected.append({"title": title or "?", "reason": reason})
        else:
            selected.append(u)
    selected.sort(key=lambda x: (-float(x.get("confidence_score") or 0), -len(x.get("evidence") or [])))
    return selected, rejected, len(units)


def _manual_draft_doc(project: Path, selected: List[Dict[str, Any]]) -> Dict[str, Any]:
    manuals = []
    for u in selected[:8]:
        ev = []
        for e in (u.get("evidence") or [])[:5]:
            if isinstance(e, dict):
                q = str(e.get("quote") or "")[:30]  # manual_forge 校验原文短证 ≤30 字
                if q:
                    ev.append({"chapter": e.get("chapter"), "quote": q, "field": e.get("field")})
        item = {
            "id": u.get("id"),
            "title": u.get("title"),
            "aliases": u.get("aliases") or [],
            "type": u.get("type"),
            "primary_class": u.get("primary_class") or u.get("type"),
            "secondary_classes": u.get("secondary_classes") or [],
            "facets": u.get("facets") or {},
            "payload": u.get("payload") or {},
            "evidence": ev,
            "canon_status": "原文线索（自动草稿）",
            "confidence_score": u.get("confidence_score"),
            "confidence": u.get("confidence"),
        }
        manuals.append(item)
    return {
        "schema": "novel-style-forge/martial-manual@1",
        "version": "1.0",
        "collection_title": f"武功秘籍内容框架 · 自动草稿 · {project.name}",
        "book": project.name,
        "note": "六部自动准备草稿：来自 manual scan 的原文显式名称候选，字段未补全处按“原文未提及”处理；必须人工核对/补卡后才能当正式秘籍框架。",
        "manuals": manuals,
    }


def prepare_martial_manual(project: Path, deep: Path) -> Dict[str, Any]:
    mdir = deep / "martial-manual"
    # 1) 真实人工输入存在：自动走正式 build，直接生成正式产物
    real_input = deep / "inputs" / "martial-manuals.json"
    if real_input.is_file():
        cmd = [sys.executable, "-X", "utf8", str(DEEP_DIVE), "manual", "build", "--input", str(real_input),
               "--out", str(deep), "--name", project.name, "--strict"]
        rc, out, err = _run(cmd)
        if rc == 0 and (mdir / "manual-map.html").is_file() and (mdir / "manual-map.json").is_file():
            return {
                "status": "done",
                "outputs": ["martial-manual/manual-map.html", "martial-manual/manual-map.json", "martial-manual/manual-map.md"],
                "evidence": [str(real_input), "manual build 成功"],
                "note": "检测到真实 inputs/martial-manuals.json，自动构建正式秘籍框架。",
            }
    source = _project_source(project)
    bm = _book_map(project, deep)
    units_path = mdir / "manual-units.json"
    # 2) 缺扫描产物则先扫
    if not units_path.is_file():
        if not source or not bm:
            return {"status": "blocked", "outputs": [], "evidence": [], "note": "缺 manual-units.json 且缺源文件/book-map，无法自动扫描候选"}
        cmd = [sys.executable, "-X", "utf8", str(DEEP_DIVE), "manual", "scan", source,
               "--book-map", str(bm), "--out", str(deep)]
        rc, out, err = _run(cmd)
        if rc != 0 or not units_path.is_file():
            return {"status": "blocked", "outputs": [], "evidence": [], "note": f"manual scan 失败 rc={rc}: {(err or out)[:300]}"}
    selected, rejected, total = _manual_candidates(deep)
    mdir.mkdir(parents=True, exist_ok=True)
    prep = {
        "schema": "novel-style-forge/manual-prep@1",
        "generated_at": _now(),
        "source": "auto_prepare.py (health_heal --smart Phase B)",
        "total_units": total,
        "selected_count": len(selected),
        "rejected_count": len(rejected),
        "selection_gate": "title 2-8 字 + 非人物/停用词/短语噪声 + 有功法命名特征 + 类型为武功类 + confidence>=0.75 + 显式名称原文证据",
        "selected": [{"id": u.get("id"), "title": u.get("title"), "type": u.get("type"),
                      "confidence": u.get("confidence_score"), "chapters": (u.get("facets") or {}).get("validity")} for u in selected[:20]],
        "rejected_sample": rejected[:30],
        "templates": {"manual_template": "assets/martial-manual-template.json", "example": "assets/martial-manual-example.json"},
        "how_to_complete": [
            "复制 assets/martial-manual-template.json 到 inputs/martial-manuals.json 并按原文填卡（未知写“原文未提及”，不补造）",
            f"deep_dive.py manual build --input \"{deep / 'inputs' / 'martial-manuals.json'}\" --out \"{deep}\" --name \"{project.name}\" --strict",
            f"deep_dive.py coverage_audit manual \"{project.name}\"（按全书核对候选是否漏/误）",
        ],
    }
    _write_json(mdir / "manual-prep.json", prep)
    (mdir / "manual-prep.md").write_text(
        f"# 武功秘籍内容框架 · 自动准备包\n\n- 生成：{prep['generated_at']}\n- manual scan 单元：{total} ｜ 通过候选：{len(selected)} ｜ 淘汰：{len(rejected)}\n- 门槛：{prep['selection_gate']}\n\n## 通过候选\n\n" +
        ("\n".join(f"- {x['id']} · {x['title']}（{x['type']}，置信 {x['confidence']}）" for x in prep["selected"]) or "- 无（不编造秘籍）") +
        "\n\n## 补齐步骤\n\n" + "\n".join(f"{i}. `{c}`" for i, c in enumerate(prep["how_to_complete"], 1)) + "\n",
        encoding="utf-8",
    )
    outputs = ["martial-manual/manual-prep.json", "martial-manual/manual-prep.md"]

    # 3) 有合格候选：生成草稿 JSON → manual build → 标 auto_draft；否则准备页自动草稿
    if selected:
        draft_path = deep / "_forge" / "auto-drafts" / "martial-manuals.draft.json"
        _write_json(draft_path, _manual_draft_doc(project, selected))
        cmd = [sys.executable, "-X", "utf8", str(DEEP_DIVE), "manual", "build", "--input", str(draft_path),
               "--out", str(deep), "--name", project.name]
        rc, out, err = _run(cmd)
        if rc == 0 and (mdir / "manual-map.html").is_file() and (mdir / "manual-map.json").is_file():
            jp = _read_json(mdir / "manual-map.json")
            jp["status"] = "auto_draft"
            jp["auto_draft"] = True
            jp["auto_draft_reason"] = "自动从 manual scan 候选生成的武功秘籍框架草稿，字段/归类未经人工确认"
            jp["source"] = "auto_prepare.py (health_heal --smart Phase B)"
            jp["next_step"] = f"人工核对 inputs/martial-manuals.json 后重跑：deep_dive.py manual build --input \"{deep / 'inputs' / 'martial-manuals.json'}\" --out \"{deep}\" --name \"{project.name}\" --strict"
            _write_json(mdir / "manual-map.json", jp)
            hp = mdir / "manual-map.html"
            hp.write_text(_mark_html(hp.read_text(encoding="utf-8")), encoding="utf-8")
            mp = mdir / "manual-map.md"
            if mp.is_file():
                mp.write_text(_prepend_md_note(mp.read_text(encoding="utf-8"), "自动草稿：来自 manual scan 候选；人工核对并填卡后重跑 manual build 覆盖本页。"), encoding="utf-8")
            outputs += ["martial-manual/manual-map.html", "martial-manual/manual-map.json", "martial-manual/manual-map.md",
                        "_forge/auto-drafts/martial-manuals.draft.json"]
            return {
                "status": "auto_draft",
                "outputs": outputs,
                "evidence": [f"manual scan {total} 单元", f"通过候选 {len(selected)} 个", str(units_path)],
                "note": f"自动筛选 {len(selected)}/{total} 个候选并生成秘籍框架草稿（字段未确认，标 auto_draft）。",
            }
        prep["build_error"] = f"manual build rc={rc}: {(err or out)[:300]}"
        prep["fallback"] = "build 失败，回落准备页自动草稿"
        _write_json(mdir / "manual-prep.json", prep)

    # 4) 无合格候选/构建失败：准备页自动草稿（不编造秘籍）
    doc = {
        "schema": "novel-style-forge/martial-manual-prep-draft@1",
        "status": "auto_draft",
        "auto_draft": True,
        "mode": "prepare_only",
        "generated_at": _now(),
        "source": "auto_prepare.py (health_heal --smart Phase B)",
        "reason": "没有通过证据门槛的武功秘籍候选；不编造秘籍框架，只保留自动准备包、模板与缺口。",
        "total_units": total,
        "selected_count": len(selected),
        "rejected_count": len(rejected),
        "selected": prep["selected"],
        "rejected_sample": rejected[:30],
        "templates": prep["templates"],
        "how_to_complete": prep["how_to_complete"],
    }
    _write_json(mdir / "manual-map.json", doc)
    (mdir / "manual-map.md").write_text(
        f"# 武功秘籍内容框架 · {project.name}（自动草稿·仅准备）\n\n> 🚧 本页为 auto_draft 准备页：无通过证据门槛的候选，不编造秘籍。\n\n- manual scan 单元：{total} ｜ 通过候选：{len(selected)} ｜ 淘汰：{len(rejected)}\n- 补齐：见 `manual-prep.md` 与 `inputs/martial-manuals.json` 模板\n",
        encoding="utf-8",
    )
    rows = [{"title": x.get("title", ""), "reason": x.get("reason", "")} for x in rejected[:20]]
    html = _draft_page(
        "📜 武功秘籍内容框架（仅准备）", project, "martial_manual", doc["reason"],
        [("scan 单元", total), ("通过候选", len(selected)), ("淘汰候选", len(rejected)), ("模板", 2)],
        rows, [("title", "候选/碎片"), ("reason", "淘汰原因")],
        prep["how_to_complete"],
        extra_html='<section><h2>📦 自动准备包</h2><p>已写出 <code>martial-manual/manual-prep.json</code> / <code>manual-prep.md</code>；模板：<code>assets/martial-manual-template.json</code>；扫描证据：<code>martial-manual/manual-units.json</code>。</p></section>',
    )
    (mdir / "manual-map.html").write_text(html, encoding="utf-8")
    outputs += ["martial-manual/manual-map.html", "martial-manual/manual-map.json", "martial-manual/manual-map.md"]
    return {
        "status": "auto_draft",
        "outputs": outputs,
        "evidence": [f"manual scan {total} 单元", f"通过候选 {len(selected)} 个", "未编造秘籍"],
        "note": f"无合格秘籍候选（{total} 单元全部淘汰），生成仅准备自动草稿页与补卡步骤。",
    }


# ---------------------------------------------------------------------------
# 敌方系统卡
# ---------------------------------------------------------------------------

def _enemy_candidates(deep: Path) -> Tuple[List[Dict[str, Any]], List[Dict[str, str]], int]:
    data = _read_json(deep / "enemies" / "candidates.json")
    cands = data.get("candidates") or []
    if not isinstance(cands, list):
        return [], [], 0
    et = _read_json(SKILL / "assets" / "enemy-taxonomy.json")
    non_names = set(str(x) for x in (et.get("extra_non_names") or []))
    noise = set(str(x) for x in (et.get("noise_phrases") or []))
    safe: List[Dict[str, Any]] = []
    rejected: List[Dict[str, str]] = []
    for c in cands:
        name = str(c.get("name") or "").strip()
        reason = ""
        if not name or len(name) < 2 or len(name) > 10:
            reason = "名字长度不合"
        elif name in non_names or name in noise or name in ENEMY_GROUP_NOISE:
            reason = "泛称/噪声词"
        elif name.endswith(ENEMY_BODY_SUFFIX):
            reason = "身体/外貌碎片"
        elif float(c.get("score") or 0) < 75:
            reason = "候选分低于 75"
        elif not (c.get("snippets") or []):
            reason = "无原文片段证据"
        if reason:
            rejected.append({"name": name or "?", "reason": reason})
        else:
            safe.append(c)
    safe.sort(key=lambda x: (-float(x.get("score") or 0), -float(x.get("hostile_mentions") or 0)))
    return safe, rejected, len(cands)


def prepare_enemy_system(project: Path, deep: Path) -> Dict[str, Any]:
    edir = deep / "enemies"
    # 1) 有真实人工卡：自动正式 aggregate
    cards = sorted((edir / "cards").glob("*.json")) if (edir / "cards").is_dir() else []
    if cards:
        cmd = [sys.executable, "-X", "utf8", str(DEEP_DIVE), "enemies", "aggregate", str(deep), "--strict"]
        rc, out, err = _run(cmd)
        hp, jp = edir / "enemy-system.html", edir / "enemy-system.json"
        if rc == 0 and hp.is_file() and jp.is_file():
            return {
                "status": "done",
                "outputs": ["enemies/enemy-system.html", "enemies/enemy-system.json", "enemies/enemy-system.md"],
                "evidence": [f"enemies/cards {len(cards)} 张", "enemies aggregate --strict 成功"],
                "note": "检测到真实敌方卡，自动正式聚合敌方系统卡。",
            }
    source = _project_source(project)
    bm = _book_map(project, deep)
    cand_path = edir / "candidates.json"
    # 2) 缺候选则先 scan
    if not cand_path.is_file():
        if not source or not bm:
            return {"status": "blocked", "outputs": [], "evidence": [], "note": "缺 enemies/candidates.json 且缺源文件/book-map，无法自动扫描候选"}
        cmd = [sys.executable, "-X", "utf8", str(DEEP_DIVE), "enemies", "scan", source,
               "--book-map", str(bm), "--out", str(deep)]
        rc, out, err = _run(cmd)
        if rc != 0 or not cand_path.is_file():
            return {"status": "blocked", "outputs": [], "evidence": [], "note": f"enemies scan 失败 rc={rc}: {(err or out)[:300]}"}
    safe, rejected, total = _enemy_candidates(deep)
    edir.mkdir(parents=True, exist_ok=True)
    selected: List[Dict[str, Any]] = []
    prepared_note = ""
    if safe and source and bm:
        names = ",".join(str(c["name"]) for c in safe[:8])
        cmd = [sys.executable, "-X", "utf8", str(DEEP_DIVE), "enemies", "prepare", source,
               "--book-map", str(bm), "--out", str(deep), "--count", str(min(8, len(safe))),
               "--names", names]
        rc, out, err = _run(cmd)
        if rc == 0:
            sel = _read_json(edir / "plan" / "selected.json")
            selected = sel.get("selected") or []
            prepared_note = f"enemies prepare 完成：选中 {len(selected)} 个候选（已过滤泛称/噪声候选）"
        else:
            prepared_note = f"enemies prepare 失败 rc={rc}: {(err or out)[:200]}"
    else:
        prepared_note = "没有通过噪声门槛的候选，未调用 enemies prepare"
    prep = {
        "schema": "novel-style-forge/enemy-prep@1",
        "generated_at": _now(),
        "source": "auto_prepare.py (health_heal --smart Phase B)",
        "total_candidates": total,
        "safe_candidates": len(safe),
        "rejected_count": len(rejected),
        "selection_gate": "非泛称/噪声 + 候选分>=75 + 有原文片段证据；仅取证不写卡",
        "selected_names": [str(x.get("name")) for x in selected] or [str(x.get("name")) for x in safe[:8]],
        "rejected_sample": rejected[:30],
        "templates": {
            "plan_dir": "enemies/plan/",
            "enemy_card": "enemies/plan/enemy-card.template.json",
            "enemy_system": "enemies/plan/enemy-system.template.json",
            "sub_templates": "assets/enemy-templates/*.json",
        },
        "prepare_note": prepared_note,
        "how_to_complete": [
            "先读 enemies/plan/evidence-pack.md 与 enemies/inputs/*（每候选证据包）",
            "按子模板写 enemies/cards/<名称>.json 与 enemies/system/<名称>.json（无证据字段填 null/空数组，不脑补）",
            f"deep_dive.py enemies aggregate \"{deep}\" --strict",
            f"deep_dive.py enemies iq \"{deep}\"",
        ],
    }
    _write_json(edir / "enemy-prep.json", prep)
    (edir / "enemy-prep.md").write_text(
        f"# 敌方系统卡 · 自动准备包\n\n- 生成：{prep['generated_at']}\n- 候选池：{total} ｜ 通过噪声门槛：{len(safe)} ｜ 淘汰：{len(rejected)}\n- {prepared_note}\n\n## 选中候选\n\n" +
        ("\n".join(f"- {n}" for n in prep["selected_names"]) or "- 无（不写卡）") +
        "\n\n## 补齐步骤\n\n" + "\n".join(f"{i}. `{c}`" for i, c in enumerate(prep["how_to_complete"], 1)) + "\n",
        encoding="utf-8",
    )
    doc = {
        "schema": "novel-style-forge/enemy-system-prep-draft@1",
        "status": "auto_draft",
        "auto_draft": True,
        "mode": "prepare_only",
        "generated_at": _now(),
        "source": "auto_prepare.py (health_heal --smart Phase B)",
        "reason": "自动层只完成敌方候选筛选与取证准备，尚未有足够证据/人工确认的敌方卡，不伪造敌方系统卡。",
        "prepared_note": prepared_note,
        "total_candidates": total,
        "safe_candidates": len(safe),
        "selected": [{"name": x.get("name"), "type_hint": x.get("type_hint"), "score": x.get("score"),
                      "confidence": x.get("confidence"), "hostile_mentions": x.get("hostile_mentions")} for x in (selected or safe[:8])],
        "rejected_sample": rejected[:30],
        "templates": prep["templates"],
        "how_to_complete": prep["how_to_complete"],
    }
    _write_json(edir / "enemy-system.json", doc)
    (edir / "enemy-system.md").write_text(
        f"# 敌方系统卡 · {project.name}（自动草稿·仅准备）\n\n> 🚧 本页为 auto_draft 取证准备页：只列候选/证据/模板，不冒充正式敌方系统卡。\n\n- {prepared_note}\n- 候选池 {total} ｜ 通过噪声门槛 {len(safe)} ｜ 淘汰 {len(rejected)}\n- 补齐步骤见 `enemy-prep.md`\n",
        encoding="utf-8",
    )
    rows = []
    for x in (selected or safe[:8]):
        rows.append({
            "name": str(x.get("name") or ""), "type": str(x.get("type_hint") or ""),
            "score": str(x.get("score") or ""), "conf": str(x.get("confidence") or ""),
            "host": str(x.get("hostile_mentions") or ""),
        })
    html = _draft_page(
        "🏛️ 敌方系统卡（仅取证准备）", project, "enemy_system", doc["reason"],
        [("候选池", total), ("通过门槛", len(safe)), ("淘汰候选", len(rejected)), ("已准备", len(selected or safe[:8]))],
        rows, [("name", "候选"), ("type", "类型"), ("score", "候选分"), ("conf", "置信"), ("host", "敌意提及")],
        prep["how_to_complete"],
        extra_html=f'<section><h2>📦 自动准备包</h2><p>{_esc(prepared_note)}；已写出 <code>enemies/enemy-prep.json</code> / <code>enemy-prep.md</code>；模板：<code>enemies/plan/enemy-card.template.json</code>、<code>enemy-system.template.json</code>；证据：<code>enemies/plan/evidence-pack.md</code>、<code>enemies/inputs/</code>。</p></section>',
    )
    (edir / "enemy-system.html").write_text(html, encoding="utf-8")
    outputs = ["enemies/enemy-system.html", "enemies/enemy-system.json", "enemies/enemy-system.md",
               "enemies/enemy-prep.json", "enemies/enemy-prep.md"]
    for rel in ("candidates.md", "plan/selected.json", "plan/evidence-pack.md", "plan/enemy-plan.md"):
        if (edir / rel).is_file():
            outputs.append(f"enemies/{rel}")
    return {
        "status": "auto_draft",
        "outputs": outputs,
        "evidence": [f"候选池 {total}", f"通过门槛 {len(safe)}", f"淘汰 {len(rejected)}", prepared_note],
        "note": f"敌方系统卡自动准备完成：{prepared_note}；仅取证草稿，待人工写卡后 aggregate。",
    }
