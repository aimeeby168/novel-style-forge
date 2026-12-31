#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""health_report.py — 项目健康总览（v3.10）

一眼看清：
  - 哪些模块已生成 / 部分缺失 / 过期（源文件比报告新）；
  - 哪些 HTML 是孤儿页（没有任何页面链接到它）；
  - 模块依赖关系与建议重跑顺序。

用法：
  python -X utf8 scripts/health_report.py "<项目目录或 deep-dive>"
  python -X utf8 scripts/deep_dive.py health "<项目目录或 deep-dive>"
"""
from __future__ import annotations

import argparse
import html
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import config_loader as cfg

VERSION = "3.13.0"
TZ = timezone(timedelta(hours=8))

# 占位页标记：页面只写“怎么补”的说明、不含数据，状态记“占位待补”而不是“已生成”
PLACEHOLDER_MARK = "<!-- NSFORGE:PLACEHOLDER -->"
# 自动草稿标记：由 health_heal --smart 等自动生成的脚手架，不冒充正式完成 / human_confirmed
AUTO_DRAFT_MARK = "<!-- NSFORGE:AUTO_DRAFT -->"

# 模块元数据统一来自 assets/module-registry.json；新增模块只改注册表，不改本文件。
_REG = cfg.module_registry()
MODULES: List[Dict[str, Any]] = [m for m in (_REG.get("modules") or []) if m.get("health_tracked", True)]
_PRIORITY = [m["id"] for m in sorted(MODULES, key=lambda x: int(x.get("priority") or 999))]


def _now() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")


def _read_json(p: Path) -> Dict[str, Any]:
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _resolve(root_arg: str) -> tuple[Path, Path]:
    root = Path(root_arg).expanduser().resolve()
    if root.name == "deep-dive" and root.is_dir():
        return root.parent, root
    deep = root / "deep-dive"
    return root, deep


def _meta_of(obj: Dict[str, Any]) -> tuple[str, str]:
    meta = obj.get("meta") if isinstance(obj.get("meta"), dict) else {}
    gen = str(obj.get("generated_at") or meta.get("generated_at") or "")
    ver = str(meta.get("version") or obj.get("version") or obj.get("generator") or "")
    return gen, ver


def _detect_project_type(project_dir: Path, meta: Dict[str, Any]) -> str:
    """识别项目类型：写作项目 / 拆解项目 / 未知；用于健康模块适用性判断。"""
    pt = str(meta.get("project_type") or "").strip()
    if pt:
        return pt
    if "style" in meta or "imitation_purity" in meta or (project_dir / "chapters").is_dir():
        return "writing"
    if (project_dir / "book-map").is_dir() and (project_dir / "deep-dive").is_dir():
        return "novel-analysis"
    return "unknown"


def _module_applicable(mid: str, project_dir: Path, deep: Path, meta: Dict[str, Any], ptype: str) -> tuple[bool, str]:
    """Phase A 适用性识别：拆解项目没有写作正文与读者数据时，retention 不适用。"""
    if mid == "retention":
        chapters = project_dir / "chapters"
        has_chapters = False
        if chapters.is_dir():
            has_chapters = any(
                p.is_file() and p.suffix.lower() in (".md", ".txt") and p.stat().st_size > 40
                for p in chapters.rglob("*")
            )
        explicit = any((p / "retention-map.json").is_file() for p in (deep / "retention", project_dir / "world"))
        if ptype == "writing" or has_chapters or explicit:
            return True, ""
        return False, "拆解项目暂无写作正文/读者数据；建立写作项目并写入章节后启用"
    # P0：题材 module_policy.not_applicable → 判「不适用」，不再算缺失/触发自动补产
    try:
        import genre_profile as _gp
        na, reason = _gp.is_not_applicable(project_dir, mid)
        if na:
            return False, reason
    except Exception:
        pass
    return True, ""


def collect_health(root_arg: str) -> Dict[str, Any]:
    project_dir, deep = _resolve(root_arg)
    if not deep.is_dir():
        raise FileNotFoundError(f"找不到 deep-dive 目录：{deep}")
    src = None
    meta = _read_json(project_dir / "project.json")
    ptype = _detect_project_type(project_dir, meta)
    if meta.get("source"):
        sp = Path(str(meta["source"]))
        if sp.is_file():
            src = sp
    src_mtime = src.stat().st_mtime if src and src.is_file() else 0.0

    rows: List[Dict[str, Any]] = []
    mtimes: Dict[str, float] = {}
    # pipeline-defaults 的 output_override 表示模块的正式契约产物（如 enemies 的 candidates.*）
    try:
        pdefs = (cfg.load_asset("pipeline-defaults.json", {}) or {}).get("modules") or {}
    except Exception:
        pdefs = {}
    # optional 且两边都不存在的模块不纳入本轮（保持旧项目 22 项口径兼容）
    active_modules = []
    for m in MODULES:
        if m.get("optional"):
            hp0 = deep / m["html"]
            jp0 = deep / m["json"] if m.get("json") else None
            if not hp0.is_file() and not (jp0 and jp0.is_file()):
                continue
        active_modules.append(m)
    for m in active_modules:
        hp = deep / m["html"]
        jp = deep / m["json"] if m["json"] else None
        override = (pdefs.get(m["id"]) or {}).get("output_override")
        if isinstance(override, list) and override:
            ov_paths = [deep / str(rel) for rel in override if rel]
            h_exists = any(p.is_file() for p in ov_paths)
            j_exists = bool(ov_paths) and all(p.is_file() for p in ov_paths)
            json_ov = next((p for p in ov_paths if p.suffix.lower() == ".json"), None)
            html_ov = next((p for p in ov_paths if p.suffix.lower() in (".html", ".md")), ov_paths[0] if ov_paths else hp)
            jp = json_ov if json_ov else None
            hp = html_ov if html_ov else hp
            html_rel = str(hp.relative_to(deep)) if hp.is_relative_to(deep) else str(hp)
            json_rel = str(jp.relative_to(deep)) if jp and jp.is_relative_to(deep) else ""
        else:
            h_exists = hp.is_file()
            j_exists = bool(jp and jp.is_file())
            html_rel, json_rel = m["html"], m["json"]
        jdata = _read_json(jp) if j_exists and jp else {}
        gen, ver = _meta_of(jdata)
        mt = 0.0
        if jp and jp.is_file():
            mt = jp.stat().st_mtime
        elif hp.is_file():
            mt = hp.stat().st_mtime
        mtimes[m["id"]] = mt
        applicable, applicable_reason = _module_applicable(m["id"], project_dir, deep, meta, ptype)
        if h_exists and (not m["json"] or j_exists):
            status = "已生成"
        elif h_exists and m["json"] and not j_exists:
            status = "缺 JSON"
        elif not h_exists and j_exists:
            status = "缺 HTML"
        else:
            status = "缺失"
        # 占位页（只写说明、不产出数据）单独记状态，避免把“占位”当“已生成”
        html_text = ""
        if h_exists:
            try:
                html_text = hp.read_text(encoding="utf-8", errors="ignore")
                if PLACEHOLDER_MARK in html_text:
                    status = "占位待补"
                if AUTO_DRAFT_MARK in html_text or jdata.get("status") == "auto_draft":
                    status = "自动草稿"
            except Exception:
                pass
        # 自动聚合 0 张有效抽样卡时，author-profile 不算正式完成（区别于自动草稿）
        if m["id"] == "author_profile" and status == "已生成":
            ap = jdata or _read_json(deep / "author-profile.json")
            if ap and int(ap.get("valid_cards") or 0) == 0 and ap.get("status") != "auto_draft":
                status = "缺失（无有效抽样卡）"
        if not applicable:
            # 题材不适用/拆解项目无正文：统一标「不适用」（即使历史上已生成旧产物，也不再计入缺失或重跑）
            status = "不适用"
        stale_reason = ""
        if applicable and status == "已生成" and h_exists and src_mtime and mt and src_mtime > mt + 60:
            stale_reason = "源小说比报告新"
        rows.append({
            "id": m["id"], "name": m["name"], "html": html_rel, "json": json_rel, "deps": m["deps"],
            "hint": m["hint"], "exists_html": h_exists, "exists_json": j_exists,
            "status": status, "applicable": applicable, "applicable_reason": applicable_reason,
            "generated_at": gen, "version": ver, "stale_reason": stale_reason,
            "mtime": mt,
        })

    # 上游比下游新 -> 下游可能过期
    by_id = {r["id"]: r for r in rows}
    for r in rows:
        if r["status"] != "已生成":
            continue
        for dep in r["deps"]:
            dm = mtimes.get(dep, 0.0)
            if dm and r["mtime"] and dm > r["mtime"] + 6 * 3600:
                r["stale_reason"] = f"上游 {dep} 比它新（超过 6 小时）"
                break

    # 依赖缺口（缺失的上游；自动草稿/不适用不算缺口）
    for r in rows:
        r["deps_missing"] = [
            d for d in r["deps"]
            if d in by_id and by_id[d]["status"] not in ("已生成", "自动草稿", "不适用")
        ]

    # 孤儿页面
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import project_space as proj
        scan = proj.scan_links(str(deep))
    except Exception:
        scan = {"orphan_pages": [], "dead_links": [], "html_count": 0}
    orphans = scan.get("orphan_pages") or []

    # 建议重跑顺序：缺失/缺页/过期，按依赖顺序；自动草稿与不适用不进重跑队列
    need_ids = {
        r["id"] for r in rows
        if (r["status"] not in ("已生成", "自动草稿", "不适用") or r["stale_reason"])
    }
    rerun: List[Dict[str, Any]] = []
    for rank, mid in enumerate(_PRIORITY, 1):
        r = by_id.get(mid)
        if not r or mid not in need_ids:
            continue
        reason = []
        if r["status"] not in ("已生成", "自动草稿", "不适用"):
            reason.append(r["status"])
        if r["stale_reason"]:
            reason.append(r["stale_reason"])
        rerun.append({"order": len(rerun) + 1, "id": mid, "name": r["name"], "reason": "；".join(reason), "hint": r["hint"]})

    summary = {
        "modules": len(rows),
        "generated": sum(1 for r in rows if r["status"] == "已生成"),
        "auto_draft": sum(1 for r in rows if r["status"] == "自动草稿"),
        "not_applicable": sum(1 for r in rows if r["status"] == "不适用"),
        "missing": sum(1 for r in rows if r["status"].startswith("缺失")),
        "partial": sum(1 for r in rows if r["status"] in ("缺 JSON", "缺 HTML")),
        "placeholder": sum(1 for r in rows if r["status"] == "占位待补"),
        "stale": sum(1 for r in rows if r["stale_reason"]),
        "orphans": len(orphans),
        "dead_links": len(scan.get("dead_links") or []),
        "rerun": len(rerun),
        "html_count": scan.get("html_count", 0),
    }
    plat = cfg.platform_profile("tomato")
    stale_days = cfg.platform_stale_days(plat) if plat else None
    limit_days = int(cfg.policy_get("platform.stale_days", 90) or 90)
    platform = {
        "id": "tomato", "name": plat.get("name") or "番茄小说",
        "effective_date": plat.get("effective_date"), "checked_at": plat.get("checked_at"),
        "stale_days": stale_days, "stale_limit_days": limit_days,
        "stale_warning": bool(stale_days is not None and stale_days > limit_days),
    }
    return {
        "schema_version": "1.0", "version": VERSION, "generated_at": _now(),
        "project": project_dir.name, "project_type": ptype, "deep_dive": str(deep), "source": str(src) if src else "",
        "summary": summary, "modules": rows, "orphan_pages": orphans,
        "dead_links": scan.get("dead_links") or [], "rerun_plan": rerun, "platform": platform,
    }


def _esc(x: Any) -> str:
    return html.escape(str(x if x is not None else ""), quote=True)


def render_md(rep: Dict[str, Any]) -> str:
    s = rep["summary"]
    L = [
        f"# 项目健康总览 · {rep['project']}", "",
        f"> health_report.py v{rep['version']} · {rep['generated_at']} · deep-dive：`{rep['deep_dive']}`", "",
        f"- 模块 {s['modules']} 个：已生成 {s['generated']} ｜ 自动草稿 {s.get('auto_draft', 0)} ｜ 不适用 {s.get('not_applicable', 0)} ｜ 缺失 {s['missing']} ｜ 半成品 {s['partial']} ｜ 占位待补 {s.get('placeholder', 0)} ｜ 可能过期 {s['stale']}",
        f"- HTML 页面 {s['html_count']} 个：孤儿页 {s['orphans']} ｜ 失效链接 {s['dead_links']}",
        f"- 建议重跑 {s['rerun']} 项",
        f"- 平台快照：{rep.get('platform', {}).get('name', '番茄小说')} {rep.get('platform', {}).get('effective_date', '—')}（已检查 {rep.get('platform', {}).get('checked_at', '—')}，距今 {rep.get('platform', {}).get('stale_days', '—')} 天）" + (" ⚠️ 已超期，请更新 assets/platform-profiles/tomato/YYYY-MM.json" if rep.get('platform', {}).get('stale_warning') else ""), "",
        "## 1. 模块状态", "",
        "| 模块 | 状态 | 依赖 | 生成时间 / 版本 | 提醒 | 重跑命令 |",
        "|---|---|---|---|---|---|",
    ]
    for r in rep["modules"]:
        warn = r.get("stale_reason") or ("缺依赖：" + "、".join(r.get("deps_missing") or []) if r.get("deps_missing") else "")
        if r["status"] == "不适用" and r.get("applicable_reason"):
            warn = warn or r["applicable_reason"]
        meta = " / ".join(x for x in (r.get("generated_at"), r.get("version")) if x) or "—"
        L.append(f"| {r['name']} | {r['status']} | {'、'.join(r['deps']) or '—'} | {meta} | {warn or '—'} | `{r['hint']}` |")
    L += ["", "## 2. 依赖关系与建议重跑顺序", ""]
    if rep["rerun_plan"]:
        for x in rep["rerun_plan"]:
            L.append(f"{x['order']}. **{x['name']}**（{x['reason']}）：`{x['hint']}`")
    else:
        L.append("当前没有缺失/过期模块；如刚改过上游模块，仍建议按依赖顺序重跑下游。")
    L += ["", "## 3. 孤儿页面（没有任何页面链接到它）", ""]
    if rep["orphan_pages"]:
        L += [f"- `{p}`" for p in rep["orphan_pages"]]
    else:
        L.append("无。所有报告页都能从某个页面一跳进入。")
    L += ["", "## 4. 模块依赖图（文字版）", ""]
    for r in rep["modules"]:
        if r["deps"]:
            L.append(f"- {r['name']} ← {'、'.join(r['deps'])}")
    L += ["", "## 5. 怎么用", "",
          "1. 先看“建议重跑顺序”，只补缺失/过期模块，不必每次全量重跑。",
          "2. 上游改完（如 characters/world/identity）后，再跑 `coach brief` 刷新写前约束包。",
          "3. 提交前跑 `project check --strict`，确认失效链接与孤儿页都是 0。", ""]
    return "\n".join(L)


def render_html(rep: Dict[str, Any]) -> str:
    s = rep["summary"]
    rows = []
    for r in rep["modules"]:
        if r["status"] == "已生成" and not r.get("stale_reason"):
            cls = "ok"
        elif r["status"].startswith("缺失") or r["status"] in ("缺 JSON", "缺 HTML"):
            cls = "bad"
        else:
            cls = "warn"
        warn = r.get("stale_reason") or ("缺依赖：" + "、".join(r.get("deps_missing") or []) if r.get("deps_missing") else "")
        if r["status"] == "不适用" and r.get("applicable_reason"):
            warn = warn or r["applicable_reason"]
        meta = " / ".join(x for x in (r.get("generated_at"), r.get("version")) if x) or "—"
        rows.append(
            f"<tr><td>🗂️ {_esc(r['name'])}</td><td class='{cls}'>{_esc(r['status'])}</td>"
            f"<td>{_esc('、'.join(r['deps']) or '—')}</td><td class='muted'>{_esc(meta)}</td>"
            f"<td class='{'warn' if warn else 'muted'}'>{_esc(warn or '—')}</td><td><code>{_esc(r['hint'])}</code></td></tr>"
        )
    rerun = "".join(
        f"<li><b>{_esc(x['name'])}</b>（{_esc(x['reason'])}）：<code>{_esc(x['hint'])}</code></li>" for x in rep["rerun_plan"]
    ) or "<li>当前无缺失/过期模块；改过上游后仍建议按依赖顺序重跑下游。</li>"
    orphans = "".join(f"<li><code>{_esc(p)}</code></li>" for p in rep["orphan_pages"]) or "<li>无，所有报告页都能从某个页面一跳进入。</li>"
    dep_items = "".join(
        f"<li><b>{_esc(r['name'])}</b> ← {_esc('、'.join(r['deps']))}</li>" for r in rep["modules"] if r["deps"]
    )
    body = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"/><meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>项目健康总览 · {_esc(rep['project'])}</title>
<style>
:root{{--ink:#1f2933;--muted:#6b7280;--line:#d9d2c3;--paper:#fbf8f1;--card:#fffdf8;--accent:#7c4a2d;--ok:#1f7a4d;--warn:#b45309;--bad:#b91c1c}}
body{{margin:0;background:var(--paper);color:var(--ink);font-family:"Noto Sans SC","Microsoft YaHei",system-ui,sans-serif;line-height:1.7}}
.wrap{{max-width:1140px;margin:0 auto;padding:22px 16px 56px}}
header{{background:linear-gradient(135deg,#1f2e26,#2f4a3a 55%,#4b6b50);color:#f4fff7;border-radius:16px;padding:22px 24px}}
header h1{{margin:0 0 8px;font-size:26px}}header p{{margin:4px 0;color:#dcefe0;font-size:13px}}
.stats{{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:10px;margin:14px 0}}
.stat{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 14px}}
.stat b{{display:block;font-size:24px;color:var(--accent)}}.stat span{{font-size:12px;color:var(--muted)}}
section{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 18px;margin:14px 0}}
h2{{font-size:18px;color:#2f4a3a;margin:4px 0 10px}}.scroll{{overflow-x:auto}}table{{width:100%;border-collapse:collapse;font-size:13px}}
th,td{{border-bottom:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}}th{{background:#f2f7f1;color:#355443}}
td.ok{{color:var(--ok);font-weight:700}}td.warn{{color:var(--warn);font-weight:700}}td.bad{{color:var(--bad);font-weight:700}}
code{{background:#f3eee3;padding:1px 5px;border-radius:5px;font-size:12px}}.muted{{color:var(--muted);font-size:12.5px}}
ol,ul{{margin:6px 0;padding-left:20px}}footer{{font-size:12px;color:var(--muted);margin-top:18px}}
</style></head><body><div class="wrap">
<header><h1>🩺 项目健康总览</h1><p>{_esc(rep['project'])} ｜ 生成：{_esc(rep['generated_at'])} ｜ health_report v{_esc(rep['version'])}</p>
<p>平台快照：{_esc(rep.get('platform', {}).get('name', '番茄小说'))} {_esc(rep.get('platform', {}).get('effective_date', '—'))}（距今 {_esc(rep.get('platform', {}).get('stale_days', '—'))} 天）{' ⚠️ 已超期' if rep.get('platform', {}).get('stale_warning') else ''}</p>
<p>模块状态 · 过期提醒 · 孤儿页面 · 依赖与重跑顺序 ｜ <a style="color:#fff" href="../index.html">← 返回项目总览</a> ｜ <a style="color:#fff" href="../coach/coach-map.html">🎯 仿写陪练</a></p></header>
<div class="stats">
<div class="stat"><b>{s['generated']}/{s['modules']}</b><span>模块已生成</span></div>
<div class="stat"><b>{s.get('auto_draft', 0)}</b><span>自动草稿</span></div>
<div class="stat"><b>{s.get('not_applicable', 0)}</b><span>不适用</span></div>
<div class="stat"><b>{s['missing'] + s['partial']}</b><span>缺失 / 半成品</span></div>
<div class="stat"><b>{s.get('placeholder', 0)}</b><span>占位待补</span></div>
<div class="stat"><b>{s['stale']}</b><span>可能过期</span></div>
<div class="stat"><b>{s['orphans']}</b><span>孤儿页面</span></div>
<div class="stat"><b>{s['dead_links']}</b><span>失效链接</span></div>
<div class="stat"><b>{s['rerun']}</b><span>建议重跑</span></div>
</div>
<section><h2>🗂️ 模块状态</h2><div class="scroll"><table><thead><tr><th>模块</th><th>状态</th><th>依赖</th><th>生成时间 / 版本</th><th>提醒</th><th>重跑命令</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div></section>
<section><h2>🚀 建议重跑顺序</h2><ol>{rerun}</ol></section>
<section><h2>🧭 模块依赖关系</h2><ul>{dep_items}</ul></section>
<section><h2>👻 孤儿页面</h2><ul>{orphans}</ul>
<p class="muted">孤儿页=存在 HTML 但没有任何页面链接到它；请从总入口或父报告补链，不要靠记路径打开。项目根节点为 book-map（位于 deep-dive 目录之外）。</p></section>
<section><h2>📎 用法</h2><ol><li>先看“建议重跑顺序”，只补缺失/过期模块，不必每次全量重跑。</li><li>上游改完（characters/world/identity）后，跑 <code>deep_dive.py coach brief &lt;deep-dive&gt;</code> 刷新写前约束包。</li><li>提交前跑 <code>project check --strict</code>，确认失效链接与孤儿页均为 0。</li></ol></section>
<footer>novel-style-forge · health_report v{_esc(rep['version'])} ｜ 自包含 HTML5，无外部依赖</footer>
</div></body></html>"""
    return body


def generate_health(root_arg: str, write: bool = True) -> Dict[str, Any]:
    rep = collect_health(root_arg)
    if write:
        deep = Path(rep["deep_dive"])
        hdir = deep / "health"
        hdir.mkdir(parents=True, exist_ok=True)
        (hdir / "health-report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
        (hdir / "health-report.md").write_text(render_md(rep), encoding="utf-8")
        (hdir / "health-report.html").write_text(render_html(rep), encoding="utf-8")
        try:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            import entity_index as ei
            ei.write_entity_index(deep)
            import report_policy as rp
            rp.apply_all(deep)
            import project_space as proj
            proj.ensure_nav_links(str(deep))
            proj.guard_links(str(deep))
        except Exception:
            pass
    return rep


def cmd_health(args: argparse.Namespace) -> int:
    try:
        rep = generate_health(args.target, write=not getattr(args, "no_write", False))
    except FileNotFoundError as e:
        print(f"错误：{e}")
        return 1
    if getattr(args, "json", False):
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        return 0
    s = rep["summary"]
    print(f"项目健康：{rep['project']} ｜ 模块 {s['generated']}/{s['modules']} 已生成 ｜ 自动草稿 {s.get('auto_draft', 0)} ｜ 不适用 {s.get('not_applicable', 0)} ｜ 缺失/半成品 {s['missing'] + s['partial']} ｜ 占位待补 {s.get('placeholder', 0)} ｜ 可能过期 {s['stale']}")
    print(f"HTML {s['html_count']} 个 ｜ 孤儿页 {s['orphans']} ｜ 失效链接 {s['dead_links']} ｜ 建议重跑 {s['rerun']} 项")
    if rep["rerun_plan"]:
        print("建议重跑顺序：")
        for x in rep["rerun_plan"]:
            print(f"  {x['order']}. {x['name']}（{x['reason']}）：{x['hint']}")
    if rep["orphan_pages"]:
        print("孤儿页面：")
        for p in rep["orphan_pages"][:30]:
            print(f"  - {p}")
    out = Path(rep["deep_dive"]) / "health" / "health-report.html"
    print(f"输出：{out}")
    return 0


def _standalone(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="health_report", description="项目健康总览：模块状态、孤儿页、依赖与重跑顺序")
    ap.add_argument("target", help="项目目录或 deep-dive 目录")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--no-write", action="store_true", help="只检查不写文件")
    args = ap.parse_args(argv)
    return cmd_health(args)


if __name__ == "__main__":
    raise SystemExit(_standalone())