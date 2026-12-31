#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ops_audit.py — 统一运行审计（v3.23.0）

与 health_report.py 的分工：
- health_report.py 看“产物文件有没有、页面链不链得上”；
- ops_audit.py 看“模块跑没跑、最后一次成功没有、产物合不合格、源文件变没变、有没有交接卡”。

检查项：
1. 每个默认流水线模块最近一次运行状态（ok / warning / stale / failed / blocked / interrupted / never_run）；
2. 期望产物（module-registry 的 json/html + pipeline-defaults 的 extra_outputs）是否存在、非空、JSON 可解析；
3. 源小说指纹是否变化（size/mtime_ns），旧版本生成提醒；
4. 交接卡是否待处理；
5. 合并 health_report 的产物健康摘要（孤儿页/失效链接/模块缺失）；
6. 输出 deep-dive/audit/run-audit.json 与 run-audit.html。

用法：
  python -X utf8 scripts/ops_audit.py audit "<项目目录或 deep-dive>" --strict
  python -X utf8 scripts/ops_audit.py audit "<项目目录或 deep-dive>" --json
"""
from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import health_report as hr
import run_ledger as rl

REPORT_SCHEMA = "novel-style-forge/run-audit@1"


def _issue(level: str, code: str, message: str, module: str = "") -> Dict[str, Any]:
    return {"level": level, "code": code, "message": message, "module": module}


def _validate_json_output(path: Path) -> Tuple[bool, Optional[str], bool]:
    """返回 (parse_ok, error, empty)。"""
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        return False, f"{type(e).__name__}: {e}", False
    empty = (isinstance(obj, dict) and not obj) or (isinstance(obj, list) and len(obj) == 0)
    return True, None, empty


def audit_project(
    target: str | Path,
    strict: bool = False,
    require_all: bool = False,
    write: bool = True,
) -> Tuple[Dict[str, Any], int]:
    project, deep = rl.resolve_project(target)
    registry = rl.registry_modules()
    defaults = rl.pipeline_defaults()
    cfg_modules = defaults.get("modules") or {}
    default_ids = [m for m in (defaults.get("default_modules") or []) if m in cfg_modules]
    ledger = rl.read_ledger(deep)
    latest = rl.latest_by_module(deep)
    handoff_cards = {str(c.get("module")): c for c in rl.list_handoffs(deep) if c.get("module")}

    audited_ids: List[str] = []
    for m in default_ids:
        if m not in audited_ids:
            audited_ids.append(m)
    for m in latest:
        if m not in audited_ids:
            audited_ids.append(m)
    if require_all:
        for m, reg in registry.items():
            if reg.get("health_tracked", True) and m not in audited_ids and m != "health":
                audited_ids.append(m)

    issues: List[Dict[str, Any]] = []
    module_rows: List[Dict[str, Any]] = []
    cur_version = rl.read_version()

    for m in audited_ids:
        reg = registry.get(m) or {}
        name = reg.get("name") or m
        rec = latest.get(m)
        m_issues: List[Dict[str, Any]] = []
        status = "never_run"
        last_run: Dict[str, Any] = {}
        if rec:
            raw_status = str(rec.get("status") or "failed")
            status = raw_status
            last_run = {
                "id": rec.get("id"),
                "run_id": rec.get("run_id"),
                "status": rec.get("status"),
                "attempt": rec.get("attempt"),
                "started_at": rec.get("started_at"),
                "finished_at": rec.get("finished_at"),
                "duration_ms": rec.get("duration_ms"),
                "exit_code": rec.get("exit_code"),
                "error": rec.get("error") or "",
                "warnings": rec.get("warnings") or [],
                "log": rec.get("log") or "",
                "version": rec.get("version") or "",
                "command_text": rec.get("command_text") or "",
            }
            if raw_status in ("failed", "blocked", "interrupted"):
                m_issues.append(_issue(
                    "error", "RUN_" + raw_status.upper(),
                    f"最近一次运行状态为 {raw_status}" + (f"：{rec.get('error')}" if rec.get("error") else ""), m,
                ))
            elif raw_status == "warning":
                m_issues.append(_issue("warning", "RUN_WARNING", "最近一次运行有警告：" + "；".join(rec.get("warnings") or []), m))
            elif raw_status not in ("ok", "stale"):
                m_issues.append(_issue("warning", "RUN_UNKNOWN_STATUS", f"未知运行状态：{raw_status}", m))

            # 版本提醒
            rec_ver = str(rec.get("version") or "")
            if rec_ver and cur_version and rec_ver != cur_version:
                m_issues.append(_issue("warning", "VERSION_CHANGED", f"产物由 v{rec_ver} 生成，当前为 v{cur_version}", m))

            # 源文件指纹变化
            inp = rec.get("input") if isinstance(rec.get("input"), dict) else {}
            src_path = str(inp.get("path") or "")
            if src_path:
                if not Path(src_path).exists():
                    m_issues.append(_issue("warning", "SOURCE_MISSING", f"账本记录的源文件不存在：{src_path}", m))
                else:
                    cur_fp = rl.file_fingerprint(src_path)
                    changed = (
                        cur_fp.get("size") != inp.get("size")
                        or cur_fp.get("mtime_ns") != inp.get("mtime_ns")
                    )
                    if changed:
                        m_issues.append(_issue("warning", "SOURCE_CHANGED", "源文件大小或修改时间已变化，建议重跑该模块", m))
                        if status in ("ok", "warning"):
                            status = "stale"
        else:
            level = "error" if require_all else "warning"
            m_issues.append(_issue(level, "NEVER_RUN", "运行账本中没有该模块的运行记录", m))

        # 期望产物检查
        outs_raw = rl.expected_outputs(deep, m)
        outputs: List[Dict[str, Any]] = []
        for o in outs_raw:
            p = Path(str(o.get("abs") or ""))
            info = {"path": o.get("path"), "exists": p.is_file(), "size": 0, "ok": False}
            if p.is_file():
                try:
                    info["size"] = p.stat().st_size
                except Exception:
                    info["size"] = 0
                if p.suffix.lower() == ".json":
                    parse_ok, err, empty = _validate_json_output(p)
                    info["ok"] = parse_ok and not empty
                    if not parse_ok:
                        m_issues.append(_issue("error", "OUTPUT_JSON_INVALID", f"JSON 产物无法解析：{o.get('path')} -> {err}", m))
                    elif empty:
                        m_issues.append(_issue("warning", "EMPTY_JSON", f"JSON 产物为空对象/空数组：{o.get('path')}", m))
                elif p.suffix.lower() == ".html":
                    info["ok"] = info["size"] > 0
                    if info["size"] <= 0:
                        m_issues.append(_issue("error", "OUTPUT_HTML_EMPTY", f"HTML 产物为空：{o.get('path')}", m))
                else:
                    info["ok"] = info["size"] > 0
            else:
                # 已运行过才把缺产物当错误；从未运行只记 never_run，避免噪声
                if rec and status not in ("failed", "blocked", "interrupted"):
                    m_issues.append(_issue("error", "OUTPUT_MISSING", f"期望产物缺失：{o.get('path')}", m))
            outputs.append(info)

        handoff = handoff_cards.get(m)
        if handoff:
            m_issues.append(_issue("warning", "HANDOFF_PENDING", f"存在待处理交接卡（status={handoff.get('status')}）：{handoff.get('error')}", m))

        issues.extend(m_issues)
        module_rows.append({
            "id": m,
            "name": name,
            "status": status,
            "last_run": last_run,
            "outputs": outputs,
            "issues": m_issues,
            "handoff": str(rl.handoff_paths(deep, m)[0]) if handoff else None,
        })

    # 产物健康摘要
    health_summary: Dict[str, Any] = {}
    health_error = ""
    try:
        if deep.is_dir():
            health = hr.collect_health(str(project if (project / "deep-dive").is_dir() else deep))
            health_summary = health.get("summary") or {}
            if health_summary.get("orphans"):
                issues.append(_issue("warning", "ORPHAN_PAGES", f"产物健康检查发现孤儿页 {health_summary.get('orphans')} 个", ""))
            if health_summary.get("dead_links"):
                issues.append(_issue("warning", "DEAD_LINKS", f"产物健康检查发现失效链接 {health_summary.get('dead_links')} 个", ""))
    except Exception as e:
        health_error = f"{type(e).__name__}: {e}"

    lock_info = rl.ProjectLock(deep).status()
    st = rl.read_json(rl.state_path(deep), {}) or {}
    holder = lock_info.get("holder") or {}
    # pipeline 收尾阶段会在持锁状态下调用 audit，自己的锁不算“被占用”警告
    own_pipeline_lock = (
        holder.get("module") == "pipeline"
        and bool(st.get("run_id"))
        and holder.get("run_id") == st.get("run_id")
    )
    if lock_info.get("locked") and not lock_info.get("stale") and not own_pipeline_lock:
        issues.append(_issue("warning", "PROJECT_LOCKED", f"运行账本项目锁被占用：{holder.get('module')}", ""))

    # 门下省自动确认审计：证据门禁 + 复核队列摘要（不把“待复核”当 error）
    auto_summary: Dict[str, Any] = {}
    auto_path = deep / "_forge" / "auto-confirmed.json"
    if auto_path.is_file():
        try:
            auto_rep = json.loads(auto_path.read_text(encoding="utf-8"))
        except Exception as e:
            auto_rep = {}
            issues.append(_issue("error", "AUTO_CONFIRM_JSON_INVALID", f"自动确认报告无法解析：{type(e).__name__}: {e}", "auto_confirm"))
        auto_summary = dict(auto_rep.get("summary") or {}) if isinstance(auto_rep, dict) else {}
        dec_path = deep / "_forge" / "auto-decisions.jsonl"
        missing_ev = 0
        auto_n = 0
        if dec_path.is_file():
            for line in dec_path.read_text(encoding="utf-8", errors="replace").splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    d = json.loads(line)
                except Exception:
                    continue
                if d.get("action") in ("auto_confirmed", "auto_corrected", "auto_rejected"):
                    auto_n += 1
                    if not d.get("evidence"):
                        missing_ev += 1
        auto_summary["audited_auto_decisions"] = auto_n
        auto_summary["missing_evidence"] = missing_ev
        if missing_ev:
            issues.append(_issue("error", "AUTO_EVIDENCE_MISSING", f"{missing_ev} 条自动判定缺少 evidence（不允许自动盖章）", "auto_confirm"))
        if not (deep / "_forge" / "review-queue.json").is_file():
            issues.append(_issue("error", "AUTO_REVIEW_QUEUE_MISSING", "缺少 _forge/review-queue.json", "auto_confirm"))

    # 跨模块一致性审计摘要（consistency_audit.py 生成；error 进入审计错误，warning 汇总提示）
    consistency_summary: Dict[str, Any] = {}
    cons_path = deep / "consistency" / "consistency-report.json"
    if cons_path.is_file():
        try:
            cons_rep = json.loads(cons_path.read_text(encoding="utf-8"))
            consistency_summary = dict(cons_rep.get("summary") or {}) if isinstance(cons_rep, dict) else {}
        except Exception as e:
            issues.append(_issue("error", "CONSISTENCY_JSON_INVALID", f"一致性审计报告无法解析：{type(e).__name__}: {e}", "consistency"))
        c_err = int(consistency_summary.get("errors") or 0)
        c_warn = int(consistency_summary.get("warnings") or 0)
        if c_err:
            issues.append(_issue("error", "CONSISTENCY_ERRORS", f"跨模块一致性审计发现 {c_err} 个 error；详见 consistency/consistency-report.html", "consistency"))
        if c_warn:
            issues.append(_issue("warning", "CONSISTENCY_WARNINGS", f"跨模块一致性审计发现 {c_warn} 个 warning；详见 consistency/consistency-report.html", "consistency"))
    else:
        consistency_summary = {"available": False}

    summary = {
        "modules_total": len(module_rows),
        "ok": sum(1 for r in module_rows if r["status"] == "ok"),
        "warning": sum(1 for r in module_rows if r["status"] == "warning"),
        "stale": sum(1 for r in module_rows if r["status"] == "stale"),
        "failed": sum(1 for r in module_rows if r["status"] == "failed"),
        "blocked": sum(1 for r in module_rows if r["status"] == "blocked"),
        "interrupted": sum(1 for r in module_rows if r["status"] == "interrupted"),
        "never_run": sum(1 for r in module_rows if r["status"] == "never_run"),
        "handoffs": len(handoff_cards),
        "errors": sum(1 for i in issues if i.get("level") == "error"),
        "warnings": sum(1 for i in issues if i.get("level") == "warning"),
        "health": health_summary,
        "auto_confirm": auto_summary,
        "consistency": consistency_summary,
        "ledger_records": len(ledger),
    }
    report: Dict[str, Any] = {
        "schema": REPORT_SCHEMA,
        "generated_at": rl.now_iso(),
        "version": cur_version,
        "project": str(project),
        "deep_dive": str(deep),
        "pipeline": {
            "run_id": st.get("run_id"),
            "status": st.get("status"),
            "started_at": st.get("started_at"),
            "finished_at": st.get("finished_at"),
            "post": st.get("post") or {},
        },
        "lock": lock_info,
        "summary": summary,
        "modules": module_rows,
        "issues": issues,
        "handoffs": list(handoff_cards.values()),
        "health_error": health_error,
        "recent_runs": ledger[-30:],
    }
    if write:
        audit_dir = deep / "audit"
        rl.atomic_write_json(audit_dir / "run-audit.json", report)
        rl.atomic_write_text(audit_dir / "run-audit.html", render_html(report))
    return report, (1 if strict and summary["errors"] > 0 else 0)


def _esc(x: Any) -> str:
    return html.escape(str(x if x is not None else ""), quote=True)


def _out_mark(o: Dict[str, Any]) -> str:
    if o.get("ok"):
        return '<span class="ok">✅</span>'
    if not o.get("exists"):
        return '<span class="bad">❌</span>'
    return '<span class="warn">⚠️</span>'


def render_html(rep: Dict[str, Any]) -> str:
    s = rep["summary"]
    rows = []
    status_cls = {
        "ok": "ok", "warning": "warn", "stale": "warn", "never_run": "muted",
        "failed": "bad", "blocked": "bad", "interrupted": "bad",
    }
    for r in rep["modules"]:
        lr = r.get("last_run") or {}
        outs = r.get("outputs") or []
        out_html = "<br>".join(
            f"{_out_mark(o)} <code>{_esc(o.get('path'))}</code> ({int(o.get('size') or 0)} B)"
            for o in outs
        ) or "—"
        iss = "<br>".join(
            f"<span class=\"{'bad' if i.get('level')=='error' else 'warn'}\">{_esc(i.get('code'))}</span> {_esc(i.get('message'))}"
            for i in (r.get("issues") or [])
        ) or "—"
        rows.append(
            f"<tr><td>🗂️ {_esc(r['name'])}<br><code>{_esc(r['id'])}</code></td>"
            f"<td class=\"{status_cls.get(r['status'], 'muted')}\">{_esc(r['status'])}</td>"
            f"<td>{_esc(lr.get('finished_at') or '—')}<br>{_esc(lr.get('duration_ms') or '')}{' ms' if lr.get('duration_ms') is not None else ''}</td>"
            f"<td>{out_html}</td><td>{iss}</td></tr>"
        )
    issue_items = "".join(
        f"<li><span class=\"{'bad' if i.get('level')=='error' else 'warn'}\">[{_esc(i.get('level'))}]</span> "
        f"<code>{_esc(i.get('code'))}</code> {_esc(i.get('module'))}：{_esc(i.get('message'))}</li>"
        for i in rep.get("issues") or []
    ) or "<li>无问题</li>"
    handoff_items = "".join(
        f"<li><b>{_esc(h.get('module'))}</b> · {_esc(h.get('status'))} · {_esc(h.get('error'))}</li>"
        for h in rep.get("handoffs") or []
    ) or "<li>无待处理交接卡</li>"
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>运行审计 · {_esc(rep.get('project'))}</title>
<style>
body{{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Microsoft YaHei",sans-serif;margin:0;background:#f6f7fb;color:#1f2937}}
header{{background:linear-gradient(135deg,#1e3a8a,#2563eb);color:#fff;padding:22px 28px}}
header h1{{margin:0 0 6px;font-size:22px}} header p{{margin:0;opacity:.9;font-size:13px}}
main{{max-width:1280px;margin:0 auto;padding:20px}}
.stats{{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:12px;margin:16px 0}}
.stat{{background:#fff;border-radius:12px;padding:14px;box-shadow:0 1px 4px rgba(0,0,0,.06)}}
.stat b{{display:block;font-size:24px}} .stat span{{font-size:12px;color:#6b7280}}
section{{background:#fff;border-radius:14px;padding:18px;margin:16px 0;box-shadow:0 1px 4px rgba(0,0,0,.06)}}
h2{{font-size:16px;margin:0 0 12px}}
table{{width:100%;border-collapse:collapse;font-size:13px}} th,td{{padding:8px;border-bottom:1px solid #e5e7eb;text-align:left;vertical-align:top}}
th{{background:#f8fafc;color:#475569}} code{{background:#f1f5f9;padding:1px 4px;border-radius:4px;font-size:12px}}
.ok{{color:#15803d;font-weight:600}} .warn{{color:#b45309;font-weight:600}} .bad{{color:#b91c1c;font-weight:600}} .muted{{color:#6b7280}}
ul{{margin:0;padding-left:20px;line-height:1.8}}
@media(max-width:760px){{table{{display:block;overflow-x:auto;white-space:nowrap}}}}
</style>
</head>
<body>
<header><h1>🩺 运行审计</h1><p>{_esc(rep.get('project'))} · 生成于 {_esc(rep.get('generated_at'))} · 版本 v{_esc(rep.get('version'))}</p></header>
<main>
<div class="stats">
<div class="stat"><b>{s['modules_total']}</b><span>审计模块</span></div>
<div class="stat"><b class="ok">{s['ok']}</b><span>正常</span></div>
<div class="stat"><b class="warn">{s['warning'] + s['stale']}</b><span>警告/过期</span></div>
<div class="stat"><b class="bad">{s['failed'] + s['blocked'] + s['interrupted']}</b><span>失败/阻塞/中断</span></div>
<div class="stat"><b class="muted">{s['never_run']}</b><span>未运行</span></div>
<div class="stat"><b class="bad">{s['errors']}</b><span>错误</span></div>
<div class="stat"><b class="warn">{s['warnings']}</b><span>警告</span></div>
<div class="stat"><b>{s['handoffs']}</b><span>待处理交接卡</span></div>
</div>
<section><h2>📋 模块明细</h2><table><thead><tr><th>模块</th><th>状态</th><th>最近运行</th><th>产物</th><th>问题</th></tr></thead><tbody>{''.join(rows)}</tbody></table></section>
<section><h2>⚠️ 问题清单</h2><ul>{issue_items}</ul></section>
<section><h2>🤝 交接卡</h2><ul>{handoff_items}</ul></section>
<section><h2>📎 用法</h2>
<ol><li>有 error/failed：按交接卡里的命令重跑单个模块，或运行 <code>python -X utf8 scripts/pipeline.py resume "&lt;项目目录&gt;"</code>。</li>
<li>有 never_run：只想补某模块时运行 <code>python -X utf8 scripts/pipeline.py run "&lt;源小说&gt;" --project "&lt;项目目录&gt;" --only 模块id</code>。</li>
<li>交付前运行 <code>python -X utf8 scripts/ops_audit.py audit "&lt;项目目录&gt;" --strict</code>，退出码 0 才继续。</li></ol></section>
</main></body></html>
"""


def cmd_audit(args: argparse.Namespace) -> int:
    try:
        report, rc = audit_project(args.target, strict=bool(args.strict), require_all=bool(args.require_all), write=not bool(args.no_write))
        s = report["summary"]
        if args.json:
            rl.safe_console(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            rl.safe_console(
                f"运行审计：{report['project']} ｜ 模块 {s['modules_total']} ｜ 正常 {s['ok']} ｜ 警告/过期 {s['warning'] + s['stale']} ｜ "
                f"失败/阻塞/中断 {s['failed'] + s['blocked'] + s['interrupted']} ｜ 未运行 {s['never_run']}"
            )
            rl.safe_console(f"错误 {s['errors']} ｜ 警告 {s['warnings']} ｜ 待处理交接卡 {s['handoffs']}")
            if s.get("health"):
                h = s["health"]
                rl.safe_console(f"产物健康：已生成 {h.get('generated')}/{h.get('modules')} ｜ 孤儿页 {h.get('orphans')} ｜ 失效链接 {h.get('dead_links')}")
            if s.get("consistency") and s["consistency"].get("available") is not False:
                c = s["consistency"]
                rl.safe_console(f"跨模块一致性：错误 {c.get('errors', 0)} ｜ 警告 {c.get('warnings', 0)} ｜ 提示 {c.get('infos', 0)}")
            errs = [i for i in (report.get("issues") or []) if i.get("level") == "error"]
            if errs:
                rl.safe_console("错误明细：")
                for i in errs[:30]:
                    rl.safe_console(f"  [{i.get('code')}] {i.get('module')}：{i.get('message')}")
            if not args.no_write:
                rl.safe_console(f"报告：{Path(report['deep_dive']) / 'audit' / 'run-audit.html'}")
                rl.safe_console(f"JSON：{Path(report['deep_dive']) / 'audit' / 'run-audit.json'}")
        return int(rc)
    except Exception as e:
        rl.safe_console(f"错误：{type(e).__name__}: {e}")
        return 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="统一运行审计：执行账本 + 产物契约 + 交接卡 + 产物健康摘要")
    sub = p.add_subparsers(dest="command", required=True)
    pa = sub.add_parser("audit", help="审计项目或 deep-dive 目录")
    pa.add_argument("target", help="项目目录或 deep-dive 目录")
    pa.add_argument("--strict", action="store_true", help="存在 error 时返回退出码 1")
    pa.add_argument("--require-all", action="store_true", help="把默认模块/健康模块未运行也视为 error")
    pa.add_argument("--json", action="store_true")
    pa.add_argument("--no-write", action="store_true", help="不写 audit/run-audit.{json,html}")
    pa.set_defaults(func=cmd_audit)
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except Exception as e:
        rl.safe_console(f"错误：{type(e).__name__}: {e}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
