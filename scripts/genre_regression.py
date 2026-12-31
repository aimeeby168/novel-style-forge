#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""genre_regression.py — 多题材黄金样本回归 + 题材×模块覆盖矩阵（v1.0.0，Skill v3.29.0）

P2：
  - 对指定样本根目录下每个含 deep-dive 的拆解项目：确保有题材路由 → 跑 health_report（不写盘）→ 读 imitation-pack
  - 检查：不崩溃 / 路由结果（可传期望，用于准确率）/ 必做模块缺失 / 不适用模块是否被误报为缺失 / 章节模板线索（章型/钩子/L4 目标）
  - 输出 题材×模块 覆盖矩阵；没有任何真书样本的题材显式标「未验」，不伪造
  - 输出 assets/genre-coverage.json 与 docs/genre-coverage.html

用法：
  python -X utf8 scripts/genre_regression.py --roots "<样本根目录>" [--expect "书名=题材id"] [--json]
  python -X utf8 scripts/genre_regression.py --project "<样本项目目录>" --expect "某书=mystery"
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import genre_profile as gp  # noqa: E402

VERSION = "1.0.0"
SCHEMA = "novel-style-forge/genre-coverage@1"
SKILL_ROOT = HERE.parent
DEFAULT_JSON = SKILL_ROOT / "assets" / "genre-coverage.json"
DEFAULT_HTML = SKILL_ROOT / "docs" / "genre-coverage.html"
TZ = _dt.timezone(_dt.timedelta(hours=8))


def now_iso() -> str:
    return _dt.datetime.now(TZ).isoformat(timespec="seconds")


def _load(p: Path, default: Any = None) -> Any:
    try:
        if p.is_file():
            return json.loads(p.read_text(encoding="utf-8-sig"))
    except Exception:
        return default
    return default


def _discover(projects: Optional[List[str]], roots: Optional[List[str]]) -> List[Path]:
    out: List[Path] = []
    for x in projects or []:
        p = Path(x).expanduser()
        if (p / "deep-dive").is_dir():
            out.append(p)
    for r in roots or []:
        rp = Path(r).expanduser()
        if not rp.is_dir():
            continue
        if (rp / "deep-dive").is_dir():
            out.append(rp)
        for c in sorted(rp.iterdir()):
            if c.is_dir() and c.name not in ("novel-style-forge", "novel-direction-forge", "novel-direction-knowledge") and (c / "deep-dive").is_dir():
                out.append(c)
    seen, uniq = set(), []
    for p in out:
        k = str(p.resolve())
        if k not in seen:
            seen.add(k)
            uniq.append(p.resolve())
    return uniq


def _expect_map(items: Optional[List[str]]) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for s in items or []:
        if "=" in s:
            k, v = s.split("=", 1)
            if k.strip() and v.strip():
                out[k.strip()] = v.strip()
    return out


def _one_project(project: Path, expected: Dict[str, str], run_router: bool = True) -> Dict[str, Any]:
    deep = project / "deep-dive"
    book = project.name
    warnings: List[str] = []
    route_file = deep / "genre" / "genre-route.json"
    if run_router and not route_file.is_file():
        try:
            proc = subprocess.run([sys.executable, "-X", "utf8", str(HERE / "genre_router.py"), "route", str(project), "--json"],
                                  capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
            if proc.returncode != 0:
                warnings.append(f"genre_router 失败 rc={proc.returncode}: {(proc.stderr or proc.stdout)[:160]}")
        except Exception as e:
            warnings.append(f"genre_router 异常：{type(e).__name__}: {e}")
    route = _load(route_file, {}) or {}
    gid = str(route.get("genre") or "")
    exp = expected.get(book) or expected.get(Path(book).stem) or ""
    # health_report --json --no-write
    health: Dict[str, Any] = {}
    health_rc = -1
    try:
        proc = subprocess.run([sys.executable, "-X", "utf8", str(HERE / "health_report.py"), str(project), "--json", "--no-write"],
                              capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240)
        health_rc = proc.returncode
        try:
            health = json.loads((proc.stdout or "").strip())
        except Exception:
            health = {}
            warnings.append(f"health_report 输出非 JSON（rc={proc.returncode}）")
    except Exception as e:
        warnings.append(f"health_report 异常：{type(e).__name__}: {e}")
    modules: Dict[str, str] = {}
    for r in (health.get("modules") or []):
        if isinstance(r, dict) and r.get("id"):
            modules[str(r["id"])] = str(r.get("status") or "")
    pol = gp.module_policy(gid) if gid else {"required": [], "optional": [], "not_applicable": []}
    required_missing = sorted(m for m in pol.get("required") or [] if (modules.get(m) or "").startswith("缺失"))
    na_misreported = sorted(m for m in pol.get("not_applicable") or [] if (modules.get(m) or "").startswith("缺失"))
    na_shown = sorted(m for m in pol.get("not_applicable") or [] if modules.get(m) == "不适用")
    pack = _load(deep / "imitation-pack" / "imitation-pack.json", {}) or {}
    coding = pack.get("coding") if isinstance(pack.get("coding"), dict) else {}
    coding_avail = bool(coding.get("available"))
    hooks = coding.get("hooks") if isinstance(coding.get("hooks"), (list, dict)) else []
    chapter_types = coding.get("chapter_types") if isinstance(coding.get("chapter_types"), (list, dict)) else []
    l4_targets = coding.get("l4_targets") if isinstance(coding.get("l4_targets"), dict) else {}
    checks = {
        "router_ok": bool(gid),
        "health_ok": health_rc == 0 and bool(modules),
        "imitation_pack_available": bool(pack.get("available")),
        "coding_available": coding_avail,
        "hook_rotation_present": bool(hooks) if coding_avail else None,
        "chapter_types_present": bool(chapter_types) if coding_avail else None,
        "l4_targets_present": (len(l4_targets) >= 5) if coding_avail else None,
        "required_missing": required_missing,
        "na_misreported": na_misreported,
        "na_shown": na_shown,
    }
    if coding_avail and not hooks:
        warnings.append("coding 可用但未抽取到钩子表（hooks 为空），需检查编码报告")
    if coding_avail and len(l4_targets) < 5:
        warnings.append(f"coding 可用但 L4 目标字段仅 {len(l4_targets)} 个，可能不完整")
    return {
        "book": book, "project": book, "genre": gid, "genre_name": route.get("genre_name") or "",
        "confidence": route.get("confidence"), "needs_review": route.get("needs_review"),
        "expected_genre": exp, "expected_match": (gid == exp) if exp else None,
        "health_rc": health_rc, "health_summary": health.get("summary") or {},
        "modules": modules, "module_policy": pol, "checks": checks, "warnings": warnings,
        "secondary": [x.get("id") for x in (route.get("secondary") or []) if isinstance(x, dict)],
        "pack": route.get("pack") or {},
    }


def build_coverage(projects: List[str], roots: List[str], expected: Optional[List[str]] = None,
                   run_router: bool = True) -> Dict[str, Any]:
    exp = _expect_map(expected)
    found = _discover(projects, roots)
    books = [_one_project(p, exp, run_router=run_router) for p in found]
    profs = gp.load_profiles()
    all_modules = set((gp._load(gp.SKILL_ROOT / "assets" / "pipeline-defaults.json", {}) or {}).get("default_modules") or [])
    for b in books:
        all_modules |= set(b.get("modules", {}).keys())
    module_list = sorted(all_modules)
    genres_out: List[Dict[str, Any]] = []
    matrix: Dict[str, Dict[str, str]] = {}
    gaps: List[Dict[str, Any]] = []
    for gid, g in profs.items():
        mine = [b for b in books if b.get("genre") == gid]
        cells: Dict[str, str] = {}
        for m in module_list:
            if not mine:
                cells[m] = "未验"
                continue
            sts = [(b.get("modules") or {}).get(m) for b in mine]
            if any(s == "已生成" for s in sts):
                cells[m] = "已验证"
            elif any(s == "不适用" for s in sts):
                cells[m] = "不适用（设计）"
            elif any((s or "").startswith("缺失") for s in sts):
                cells[m] = "缺失"
            elif any(s for s in sts):
                cells[m] = str(next(s for s in sts if s))
            else:
                cells[m] = "未执行"
        matrix[gid] = cells
        matched = [b for b in mine if b.get("expected_match") is True]
        passed = [b for b in matched if b["checks"]["health_ok"] and not b["checks"]["required_missing"]]
        mismatch = [b for b in mine if b.get("expected_match") is False]
        if not mine:
            level = "未验"
        elif len(passed) >= 2:
            level = "多书复验"
        elif len(passed) == 1:
            level = "单书初验"
        elif mismatch:
            level = "题材标注不一致"
        elif not matched:
            level = "待人工确认题材（不计已验）"
        else:
            level = "初验未过（必做缺失）"
        entry = {
            "id": gid, "name": g.get("name") or gid, "sample_count": len(mine),
            "books": [b["book"] for b in mine], "labeled_books": [b["book"] for b in matched],
            "passed_books": [b["book"] for b in passed],
            "verified": bool(passed), "level": level,
        }
        genres_out.append(entry)
        if not passed:
            if not mine:
                need = "至少 1 本真书样本回归"
            elif mismatch:
                need = "人工核对期望题材（--expect）并修正路由或预期"
            elif not matched:
                need = "给出人工期望题材（--expect 书名=题材id），自动路由猜测不计入验收"
            else:
                need = "样本存在必做模块缺失，先补齐或人工确认 module_policy 后再判定"
            gaps.append({"genre": gid, "name": g.get("name") or gid, "need": need,
                         "status": "未验/缺样本" if not mine else level})
    # 期望准确率（仅统计有人工标注期望的样本）
    labeled = [b for b in books if b.get("expected_match") is not None]
    acc = round(sum(1 for b in labeled if b["expected_match"]) / len(labeled), 3) if labeled else None
    overall_checks = {
        "all_books_router_ok": all(b["checks"]["router_ok"] for b in books) if books else False,
        "all_books_health_ok": all(b["checks"]["health_ok"] for b in books) if books else False,
        "required_missing_total": sum(len(b["checks"]["required_missing"]) for b in books),
        "na_misreported_total": sum(len(b["checks"]["na_misreported"]) for b in books),
        "router_labeled_accuracy": acc,
        "labeled_books": len(labeled),
    }
    return {
        "schema": SCHEMA, "version": VERSION, "skill_version": "3.29.0", "generated_at": now_iso(),
        "roots": [Path(x).expanduser().name for x in roots or []],  # 只记录样例根目录名，不入库个人绝对路径
        "books": books, "genres": genres_out, "module_list": module_list,
        "coverage_matrix": matrix, "gaps": gaps, "overall": overall_checks,
        "disclaimer": "仅对实际存在的真书样本做回归；无样本题材显式标「未验/缺样本」。单书初验不等于全题材验收；路由准确率仅统计人工给定期望的样本（非盲测）。",
    }


def render_md(d: Dict[str, Any]) -> str:
    ov = d["overall"]
    L = [f"# 题材×模块覆盖矩阵 · 回归报告", "",
         f"> genre_regression.py v{VERSION}（Skill v3.29.0） · {d['generated_at']}（北京时间）", "",
         "## 总览", "",
         f"- 真书样本：{len(d['books'])} 本 ｜ 已验题材：{sum(1 for g in d['genres'] if g['verified'])}/{len(d['genres'])}",
         f"- 全部样本路由成功：{'是' if ov['all_books_router_ok'] else '否'} ｜ health 正常：{'是' if ov['all_books_health_ok'] else '否'}",
         f"- 必做模块缺失合计：{ov['required_missing_total']} ｜ 不适用误报缺失：{ov['na_misreported_total']}",
         f"- 路由准确率（{ov['labeled_books']} 本人工标注意望）：{ov['router_labeled_accuracy'] if ov['router_labeled_accuracy'] is not None else '未标注'}", "",
         "## 样本回归", "",
         "| 书名 | 路由题材 | 置信度 | 期望 | 匹配 | health | 必做缺失 | 不适用误报 | 章型/钩子/L4 |",
         "|---|---|---:|---|---|---|---:|---:|---|"]
    for b in d["books"]:
        c = b["checks"]
        flags = "/".join(x if c.get(x) is not None else "—" for x in ("chapter_types_present", "hook_rotation_present", "l4_targets_present"))
        L.append(f"| {b['book']} | {b['genre_name']}（{b['genre']}） | {b['confidence']} | {b['expected_genre'] or '—'} | "
                 f"{'✅' if b['expected_match'] is True else ('❌' if b['expected_match'] is False else '待标注')} | "
                 f"{'ok' if c['health_ok'] else 'FAIL'} | {len(c['required_missing'])} | {len(c['na_misreported'])} | {flags} |")
    L += ["", "## 题材覆盖缺口（显式未验，不伪造）", ""]
    if d["gaps"]:
        L += [f"- **{x['name']}**（{x['genre']}）：{x['status']} — {x['need']}" for x in d["gaps"]]
    else:
        L.append("- 全部题材均已有真书样本。")
    L += ["", "## 题材×模块覆盖矩阵", "",
          "> 单元格：已验证 / 不适用（设计） / 缺失 / 未验。未验题材不推断结论。", "",
          "| 题材 | " + " | ".join(d["module_list"]) + " |", "|---|" + "---|" * len(d["module_list"])]
    for g in d["genres"]:
        cells = d["coverage_matrix"].get(g["id"], {})
        L.append(f"| {g['name']}（{g['sample_count']}本） | " + " | ".join(cells.get(m, "—") for m in d["module_list"]) + " |")
    L += ["", f"> {d['disclaimer']}", ""]
    return "\n".join(L)


def render_html(d: Dict[str, Any]) -> str:
    import html as _h
    def esc(x: Any) -> str:
        return _h.escape(str(x if x is not None else ""), quote=True)
    ov = d["overall"]
    book_rows = "".join(
        f"<tr><td><b>{esc(b['book'])}</b></td><td>{esc(b['genre_name'])}<br><code>{esc(b['genre'])}</code></td>"
        f"<td>{b['confidence']}</td><td>{esc(b['expected_genre'] or '—')}</td>"
        f"<td>{'✅' if b['expected_match'] is True else ('❌' if b['expected_match'] is False else '待标注')}</td>"
        f"<td>{'✅ ok' if b['checks']['health_ok'] else '❌ FAIL'}</td>"
        f"<td>{len(b['checks']['required_missing'])}</td><td>{len(b['checks']['na_misreported'])}</td>"
        f"<td>{esc('/'.join(str(b['checks'].get(x)) for x in ('chapter_types_present', 'hook_rotation_present', 'l4_targets_present')))}</td></tr>"
        for b in d["books"])
    gap_html = "".join(f"<li><b>{esc(x['name'])}</b>（{esc(x['genre'])}）· {esc(x['status'])} — {esc(x['need'])}</li>" for x in d["gaps"]) or "<li>全部题材均已有真书样本</li>"
    def cell_class(v: str) -> str:
        if v == "已验证": return "ok"
        if v == "不适用（设计）": return "na"
        if v == "缺失": return "bad"
        if v == "未验": return "unk"
        return "other"
    head = "".join(f"<th>{esc(m)}</th>" for m in d["module_list"])
    rows_html = ""
    for g in d["genres"]:
        cells = d["coverage_matrix"].get(g["id"], {})
        tds = "".join(f"<td class='{cell_class(cells.get(m, ''))}' title='{esc(cells.get(m, ''))}'>{'●' if cells.get(m) == '已验证' else ('○' if cells.get(m) == '不适用（设计）' else ('✕' if cells.get(m) == '缺失' else '·'))}</td>" for m in d["module_list"])
        rows_html += f"<tr><td class='genre'>{esc(g['name'])}<small>{g['sample_count']} 本 · {esc(g['level'])}</small></td>{tds}</tr>"
    stat = lambda v, l: f"<div class='stat'><b>{esc(v)}</b><span>{esc(l)}</span></div>"
    acc = ov["router_labeled_accuracy"]
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"/><meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>题材×模块覆盖矩阵 · 回归报告</title>
<style>
:root{{--ink:#1f2937;--muted:#6b7280;--bg:#f5f2ea;--card:#fffdf8;--line:#ded5c3;--accent:#8a5a2b}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font-family:"Noto Sans SC","Microsoft YaHei",system-ui,sans-serif;line-height:1.65}}
.wrap{{max-width:1280px;margin:0 auto;padding:20px 16px 52px}}
header{{background:linear-gradient(135deg,#3b2a1a,#8a5a2b);color:#fff7e8;border-radius:16px;padding:22px 24px}}
header h1{{margin:0 0 6px;font-size:24px}}header p{{margin:0;opacity:.9}}
.stats{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:14px 0}}
.stat{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 14px}}.stat b{{display:block;font-size:22px;color:var(--accent)}}.stat span{{font-size:12px;color:var(--muted)}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 18px;margin:14px 0}}
h2{{margin:2px 0 10px;font-size:18px;color:#4b2f1c;border-left:5px solid #c9894a;padding-left:10px}}
table{{width:100%;border-collapse:collapse;font-size:13px}}th,td{{border-bottom:1px solid var(--line);padding:7px 6px;text-align:left;vertical-align:top}}th{{background:#f7f1e5;position:sticky;top:0}}
.tablewrap{{overflow-x:auto}}code{{background:#f1eadc;padding:1px 5px;border-radius:5px;font-size:11.5px}}
td.ok{{background:#dff3e4;color:#1f6b3a;text-align:center;font-weight:800}}td.na{{background:#eef0f3;color:#6b7280;text-align:center}}td.bad{{background:#fde2e1;color:#b91c1c;text-align:center;font-weight:800}}td.unk{{background:#faf7f1;color:#b8b0a3;text-align:center}}td.other{{text-align:center}}
td.genre{{white-space:nowrap;font-weight:700}}td.genre small{{display:block;color:var(--muted);font-weight:400;font-size:11px}}
.legend{{font-size:12.5px;color:var(--muted)}}ul{{margin:6px 0 0 18px;padding:0}}
</style></head><body><div class="wrap">
<header><h1>🧪 题材×模块覆盖矩阵 · 回归报告</h1><p>genre_regression.py v{VERSION} · Skill v3.29.0 · {esc(d['generated_at'])}（北京时间）</p></header>
<div class="stats">
{stat(len(d['books']), '真书样本')}{stat(sum(1 for g in d['genres'] if g['verified']), '已验题材 / 12')}{stat(len(d['gaps']), '未验题材缺口')}{stat(ov['required_missing_total'], '必做模块缺失')}{stat(ov['na_misreported_total'], '不适用误报缺失')}{stat(f"{int((acc or 0)*100)}%" if acc is not None else '—', f"路由准确率（{ov['labeled_books']} 本标注）")}
</div>
<section class="card"><h2>📚 样本回归</h2><div class="tablewrap"><table><thead><tr><th>书名</th><th>路由题材</th><th>置信度</th><th>期望</th><th>匹配</th><th>health</th><th>必做缺失</th><th>不适用误报</th><th>章型/钩子/L4</th></tr></thead><tbody>{book_rows}</tbody></table></div></section>
<section class="card"><h2>🚫 题材覆盖缺口（显式未验）</h2><ul>{gap_html}</ul></section>
<section class="card"><h2>🧩 题材×模块覆盖矩阵</h2>
<p class="legend">图例：<b style="color:#1f6b3a">● 已验证</b> ｜ <b style="color:#6b7280">○ 不适用（设计）</b> ｜ <b style="color:#b91c1c">✕ 缺失</b> ｜ · 未验</p>
<div class="tablewrap"><table><thead><tr><th>题材</th>{head}</tr></thead><tbody>{rows_html}</tbody></table></div></section>
<section class="card"><h2>📌 边界</h2><p>{esc(d['disclaimer'])}</p></section>
</div></body></html>"""


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="genre_regression.py", description="多题材黄金样本回归与覆盖矩阵")
    ap.add_argument("--project", action="append", help="单个样本项目（可重复）")
    ap.add_argument("--roots", action="append", help="样本根目录（扫描含 deep-dive 的一级子目录，可重复）")
    ap.add_argument("--expect", action="append", help="人工期望：书名=题材id（可重复），用于计算路由准确率")
    ap.add_argument("--no-router", action="store_true", help="不自动补跑 genre_router（只读取已有路由）")
    ap.add_argument("--out", default=str(DEFAULT_JSON), help="JSON 输出路径")
    ap.add_argument("--html", default=str(DEFAULT_HTML), help="HTML 输出路径")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    if not args.project and not args.roots:
        ap.error("至少给 --project 或 --roots")
    d = build_coverage(args.project or [], args.roots or [], args.expect or [], run_router=not args.no_router)
    outp = Path(args.out).expanduser()
    outp.parent.mkdir(parents=True, exist_ok=True)
    outp.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.html:
        hp = Path(args.html).expanduser()
        hp.parent.mkdir(parents=True, exist_ok=True)
        hp.write_text(render_html(d), encoding="utf-8")
    md = outp.with_suffix(".md")
    md.write_text(render_md(d), encoding="utf-8")
    if args.json:
        print(json.dumps(d, ensure_ascii=False, indent=2))
    else:
        ov = d["overall"]
        print(f"[OK] 样本 {len(d['books'])} 本；已验题材 {sum(1 for g in d['genres'] if g['verified'])}/{len(d['genres'])}；必做缺失 {ov['required_missing_total']}；不适用误报 {ov['na_misreported_total']}")
        print(f"     JSON：{outp}\n     HTML：{args.html}\n     MD：{md}")
        for g in d["gaps"]:
            print(f"     [未验] {g['name']}（{g['genre']}）：{g['need']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
