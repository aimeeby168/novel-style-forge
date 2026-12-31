#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""incremental_update.py — 连载增量更新器（v3.25.0）

解决“小说每天新增 1–2 章却要全量重跑 23 个模块”的浪费：
  1. 给源小说建立章节级基线（_ops/incremental-state.json）：
     sha256 / 大小 / 章节数 / 每章摘要；
  2. 检测新增、删除、修改章节（按章节序号+内容摘要）；
  3. 有变化时只重跑默认增量模块：
     book_map / characters / plot / timeline / economy / opening / tags
     （可用 --modules 自定义；--all 全量）；
  4. pipeline 收尾自动重建 index + consistency + audit，随后自动跑
     auto_confirm 与 health_heal --smart（可用 --no-* 关闭）；
  5. 写 _ops/incremental-report.{json,md}，成功后才推进基线，失败不丢旧基线。

用法：
  python -X utf8 scripts/incremental_update.py check <项目> [--source <源txt>] [--json]
  python -X utf8 scripts/incremental_update.py run <项目> [--source <源txt>] [--dry-run]
        [--modules book_map,characters,...] [--all] [--baseline-only] [--force-run]
        [--no-auto-confirm] [--no-heal] [--no-audit] [--no-post]
  python -X utf8 scripts/incremental_update.py status <项目>

退出码：0 无变化/已完成；1 更新或审计步骤失败；2 参数/文件/基线错误。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import config_loader as cfg
import text_structure as ts

VERSION = "1.0.0"
SCHEMA = "novel-style-forge/incremental-state@1"
DEFAULT_MODULES = ["book_map", "characters", "plot", "timeline", "economy", "opening", "tags"]
MAX_HISTORY = 20


class IncrementalError(RuntimeError):
    pass


def _now() -> str:
    return cfg.now_iso()


def _resolve(target: str) -> Tuple[Path, Path]:
    p = Path(target).expanduser().resolve()
    if p.name == "deep-dive" and p.is_dir():
        return p.parent, p
    if (p / "deep-dive").is_dir():
        return p, p / "deep-dive"
    raise IncrementalError(f"找不到项目或 deep-dive 目录：{p}")


def _read_json(path: Path, default: Any = None) -> Any:
    if not path.is_file():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return default


def _write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _state_path(deep: Path) -> Path:
    return deep / "_ops" / "incremental-state.json"


def _resolve_source(project_dir: Path, source_arg: Optional[str]) -> Path:
    raw = (source_arg or "").strip()
    if not raw:
        meta = _read_json(project_dir / "project.json", {}) or {}
        raw = str(meta.get("source") or "").strip()
    if not raw:
        raise IncrementalError("未指定 --source，且项目 project.json 没有 source 字段")
    p = Path(raw).expanduser()
    if not p.is_absolute():
        p = (project_dir / p).resolve()
    if not p.is_file():
        raise IncrementalError(f"源小说不存在：{p}")
    return p


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _fingerprint_source(path: Path) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    text = path.read_text(encoding="utf-8-sig", errors="ignore")
    try:
        rows = ts.split_chapters_tuple(text)
    except Exception:
        rows = []
    chapters: List[Dict[str, Any]] = []
    digests: List[str] = []
    for i, row in enumerate(rows, 1):
        if isinstance(row, tuple) and len(row) >= 3:
            no, title, body = row[0], str(row[1] or ""), str(row[2] or "")
        else:
            no, title, body = i, "", str(row)
        raw = f"{no}\n{title}\n{body}"
        dg = hashlib.sha1(raw.encode("utf-8", errors="ignore")).hexdigest()[:12]
        digests.append(dg)
        chapters.append({"no": int(no) if isinstance(no, (int, float)) else i, "title": title, "digest": dg})
    stat = path.stat()
    fp = {
        "source": str(path),
        "sha256": _sha256_file(path),
        "size": stat.st_size,
        "mtime": int(stat.st_mtime),
        "chapter_count": len(chapters),
        "chapter_digests": digests,
        "last_chapters": [{"no": c["no"], "title": c["title"]} for c in chapters[-3:]],
        "parser": "text_structure.split_chapters_tuple",
    }
    return fp, chapters


def detect(project_dir: Path, deep: Path, source_path: Path) -> Dict[str, Any]:
    fp, chapters = _fingerprint_source(source_path)
    state = _read_json(_state_path(deep), {}) or {}
    base = state.get("baseline") if isinstance(state, dict) else None
    if not isinstance(base, dict) or not base.get("sha256"):
        return {
            "mode": "baseline_init",
            "source": str(source_path),
            "fingerprint": fp,
            "baseline": None,
            "added": [], "removed": [], "changed": [],
            "added_count": 0, "removed_count": 0, "changed_count": 0,
            "chapter_count": fp["chapter_count"],
            "baseline_chapter_count": 0,
            "reason": "尚无基线；首次建立基线，不自动重跑（--force-run 可同时跑增量模块）",
        }
    old_digests = list(base.get("chapter_digests") or [])
    new_digests = list(fp.get("chapter_digests") or [])
    old_chapters = base.get("chapters") or []
    changed: List[Dict[str, Any]] = []
    added: List[Dict[str, Any]] = []
    removed: List[Dict[str, Any]] = []
    same_len = min(len(old_digests), len(new_digests))
    for i in range(same_len):
        if old_digests[i] != new_digests[i]:
            ch = chapters[i]
            old_title = old_chapters[i].get("title") if i < len(old_chapters) and isinstance(old_chapters[i], dict) else ""
            changed.append({"index": i + 1, "no": ch["no"], "title": ch["title"], "old_title": old_title})
    if len(new_digests) > len(old_digests):
        added = [{"index": i + 1, "no": chapters[i]["no"], "title": chapters[i]["title"]}
                 for i in range(len(old_digests), len(new_digests))]
    elif len(old_digests) > len(new_digests):
        old_list = base.get("last_chapters") or []
        removed = [{"index": i + 1, "note": "基线章节尾部减少"} for i in range(len(new_digests), len(old_digests))]
        if old_list:
            removed = [{"index": i + 1, "title": old_list[-1].get("title") if isinstance(old_list[-1], dict) else ""}
                       for i in range(len(new_digests), len(old_digests))]
    source_changed = str(base.get("source") or "") != str(source_path)
    changed_all = bool(fp["sha256"] != base.get("sha256")) or bool(added or removed or changed) or source_changed
    if not changed_all:
        mode = "unchanged"
        reason = "源小说未变化"
    else:
        mode = "updated"
        reason = "检测到源小说变化"
    return {
        "mode": mode,
        "source": str(source_path),
        "fingerprint": fp,
        "baseline": base,
        "added": added[:200],
        "removed": removed[:200],
        "changed": changed[:200],
        "added_count": len(added),
        "removed_count": len(removed),
        "changed_count": len(changed),
        "chapter_count": fp["chapter_count"],
        "baseline_chapter_count": len(old_digests),
        "source_changed": source_changed,
        "reason": reason,
    }


def _baseline_from_fp(fp: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "source": fp["source"],
        "sha256": fp["sha256"],
        "size": fp["size"],
        "mtime": fp["mtime"],
        "chapter_count": fp["chapter_count"],
        "chapter_digests": fp["chapter_digests"],
        "last_chapters": fp["last_chapters"],
        "updated_at": _now(),
    }


def _save_baseline(deep: Path, fp: Dict[str, Any], history_entry: Optional[Dict[str, Any]] = None) -> Path:
    path = _state_path(deep)
    old = _read_json(path, {}) or {}
    history = list(old.get("history") or []) if isinstance(old, dict) else []
    if history_entry:
        history.append(history_entry)
        history = history[-MAX_HISTORY:]
    state = {
        "schema": SCHEMA,
        "version": VERSION,
        "updated_at": _now(),
        "baseline": _baseline_from_fp(fp),
        "history": history,
    }
    _write_json(path, state)
    return path


def _print_delta(d: Dict[str, Any], modules: List[str]) -> None:
    print(f"[incremental] 模式={d['mode']} ｜ 源={d['source']}")
    print(f"              章节：基线 {d.get('baseline_chapter_count', 0)} → 当前 {d['chapter_count']} ｜ 新增 {d['added_count']} ｜ 删除 {d['removed_count']} ｜ 修改 {d['changed_count']}")
    if d.get("source_changed"):
        print("              ⚠️ 源路径与基线不同")
    for label, key in (("新增", "added"), ("修改", "changed"), ("删除", "removed")):
        rows = d.get(key) or []
        if rows:
            sample = "；".join(f"#{r.get('index', '?')} {r.get('title') or r.get('no') or ''}" for r in rows[:8])
            print(f"              {label}样例：{sample}" + ("…" if len(rows) > 8 else ""))
    if modules:
        print(f"              计划重跑模块：{', '.join(modules)}")


def _run_step(name: str, cmd: List[str], cwd: Path, timeout: int = 3600) -> Dict[str, Any]:
    print(f"[incremental] ▶ {name}: {' '.join(cmd)}")
    try:
        r = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
        out = (r.stdout or "").strip()
        err = (r.stderr or "").strip()
        if out:
            lines = out.splitlines()
            print("\n".join(lines[-12:]))
        if err and r.returncode != 0:
            print(err[-2000:], file=sys.stderr)
        return {"name": name, "command": cmd, "exit_code": r.returncode, "stdout_tail": out[-4000:], "stderr_tail": err[-2000:]}
    except Exception as e:
        print(f"[incremental] ✖ {name} 异常：{type(e).__name__}: {e}", file=sys.stderr)
        return {"name": name, "command": cmd, "exit_code": 1, "error": f"{type(e).__name__}: {e}"}


def _write_report(deep: Path, report: Dict[str, Any]) -> Path:
    ops = deep / "_ops"
    ops.mkdir(parents=True, exist_ok=True)
    _write_json(ops / "incremental-report.json", report)
    L: List[str] = []
    L.append("# 连载增量更新报告\n")
    L.append(f"- 时间：{report.get('updated_at')}")
    L.append(f"- 项目：{report.get('project')}")
    L.append(f"- 源：{report.get('source')}")
    L.append(f"- 模式：**{report.get('mode')}**")
    L.append(f"- 章节：基线 {report.get('baseline_chapter_count', 0)} → 当前 {report.get('chapter_count', 0)} ｜ 新增 {report.get('added_count', 0)} ｜ 删除 {report.get('removed_count', 0)} ｜ 修改 {report.get('changed_count', 0)}")
    if report.get("modules"):
        L.append(f"- 重跑模块：{', '.join(report['modules'])}")
    for label, key in (("新增章节", "added"), ("修改章节", "changed"), ("删除章节", "removed")):
        rows = report.get(key) or []
        if rows:
            L.append(f"\n## {label}（{len(rows)}）\n")
            for r in rows[:100]:
                L.append(f"- #{r.get('index', '?')} {r.get('title') or r.get('no') or ''}")
    steps = report.get("steps") or []
    if steps:
        L.append("\n## 执行步骤\n")
        L.append("| 步骤 | 退出码 |")
        L.append("|---|---:|")
        for s in steps:
            L.append(f"| {s.get('name')} | {s.get('exit_code')} |")
    L.append("\n## 下一步\n")
    if report.get("mode") == "unchanged":
        L.append("- 源小说没有变化，无需更新。")
    elif report.get("mode") == "baseline_init":
        L.append("- 已建立基线；发布新章节后再次运行 `incremental_update.py run <项目>`。")
    else:
        L.append("- 检查 `_ops/incremental-report.json` 与 `audit/run-audit.html`；失败步骤按 pipeline 续跑命令重试。")
    (ops / "incremental-report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    return ops / "incremental-report.md"


def run(target: str, source_arg: Optional[str] = None, modules_arg: Optional[str] = None,
        all_modules: bool = False, dry_run: bool = False, baseline_only: bool = False,
        force_run: bool = False, no_auto_confirm: bool = False, no_heal: bool = False,
        no_audit: bool = False, no_post: bool = False) -> int:
    project_dir, deep = _resolve(target)
    source_path = _resolve_source(project_dir, source_arg)
    d = detect(project_dir, deep, source_path)
    if all_modules:
        mods: List[str] = []
    elif modules_arg:
        mods = [m.strip() for m in modules_arg.split(",") if m.strip()]
    else:
        mods = list(DEFAULT_MODULES) if d["mode"] != "baseline_init" else []
    _print_delta(d, mods)

    now = _now()
    report: Dict[str, Any] = {
        "schema": "novel-style-forge/incremental-report@1",
        "version": VERSION,
        "updated_at": now,
        "project": str(project_dir),
        "deep_dive": str(deep),
        "source": str(source_path),
        "mode": d["mode"],
        "baseline_chapter_count": d.get("baseline_chapter_count", 0),
        "chapter_count": d["chapter_count"],
        "added_count": d["added_count"],
        "removed_count": d["removed_count"],
        "changed_count": d["changed_count"],
        "added": d["added"],
        "removed": d["removed"],
        "changed": d["changed"],
        "source_changed": bool(d.get("source_changed")),
        "modules": mods,
        "steps": [],
    }

    if baseline_only:
        report["mode"] = "baseline_only"
        if not dry_run:
            p = _save_baseline(deep, d["fingerprint"], {"at": now, "mode": "baseline_only", "chapters": d["chapter_count"]})
            print(f"[incremental] 已建立/刷新基线：{p}")
            report["steps"] = [{"name": "baseline_only", "exit_code": 0}]
            _write_report(deep, report)
        else:
            print("[incremental] dry-run：仅显示将建立/刷新基线")
        return 0

    if d["mode"] == "baseline_init":
        if not force_run:
            if not dry_run:
                p = _save_baseline(deep, d["fingerprint"], {"at": now, "mode": "baseline_init", "chapters": d["chapter_count"]})
                print(f"[incremental] 已建立基线：{p}（不自动重跑；需要同时刷新增量模块请加 --force-run）")
                report["steps"] = [{"name": "baseline_init", "exit_code": 0}]
                _write_report(deep, report)
            else:
                print("[incremental] dry-run：仅显示将建立基线")
            return 0
        mods = mods or list(DEFAULT_MODULES)
        report["modules"] = mods
        report["mode"] = "initial_update"

    if d["mode"] == "unchanged":
        print("[incremental] 没有新增/修改章节，跳过重跑。")
        if not dry_run:
            _write_report(deep, report)
        return 0

    if dry_run:
        print("[incremental] dry-run：不执行重跑、不推进基线")
        return 0

    scripts = Path(__file__).resolve().parent
    root = scripts.parent
    py = sys.executable
    pipeline_cmd = [py, "-X", "utf8", str(scripts / "pipeline.py"), "run", str(source_path), "--project", str(project_dir), "--force"]
    if mods:
        pipeline_cmd += ["--only", ",".join(mods)]
    if no_post:
        pipeline_cmd.append("--no-post")
    step = _run_step("pipeline", pipeline_cmd, root, timeout=7200)
    report["steps"].append(step)
    if step.get("exit_code") != 0:
        print("[incremental] ✖ pipeline 失败，基线不推进；修复后重新运行即可。", file=sys.stderr)
        _write_report(deep, report)
        return 1

    # 收尾增强：auto_confirm / health_heal / consistency + audit
    if not no_auto_confirm:
        report["steps"].append(_run_step("auto_confirm", [py, "-X", "utf8", str(scripts / "auto_confirm.py"), "run", str(project_dir)], root, timeout=600))
    if not no_heal:
        report["steps"].append(_run_step("health_heal", [py, "-X", "utf8", str(scripts / "health_heal.py"), str(project_dir), "--smart"], root, timeout=900))
    if not no_post:
        report["steps"].append(_run_step("consistency_audit", [py, "-X", "utf8", str(scripts / "consistency_audit.py"), "check", str(project_dir), "--strict"], root, timeout=300))
    if not no_audit and not no_post:
        report["steps"].append(_run_step("ops_audit", [py, "-X", "utf8", str(scripts / "ops_audit.py"), "audit", str(project_dir), "--strict"], root, timeout=300))

    # 只要 pipeline 成功，推进基线；辅助步骤失败记录在报告里但不丢本次已更新的基线
    hist = {
        "at": now,
        "mode": report["mode"],
        "source": str(source_path),
        "added": d["added_count"],
        "removed": d["removed_count"],
        "changed": d["changed_count"],
        "modules": mods or ["ALL"],
        "steps": [{"name": s.get("name"), "exit_code": s.get("exit_code")} for s in report["steps"]],
    }
    _save_baseline(deep, d["fingerprint"], hist)
    report["updated_at"] = _now()
    report["baseline_updated"] = True
    _write_report(deep, report)
    failed = [s for s in report["steps"] if s.get("exit_code") != 0]
    if failed:
        print(f"[incremental] ⚠️ pipeline 已成功并推进基线，但 {len(failed)} 个收尾步骤非 0：" + ", ".join(str(s.get("name")) for s in failed))
        return 1
    print(f"[incremental] ✅ 增量更新完成：新增 {d['added_count']} 章 / 修改 {d['changed_count']} 章；基线已推进。")
    print(f"[incremental] 报告：{deep / '_ops' / 'incremental-report.md'}")
    return 0


def check(target: str, source_arg: Optional[str] = None, as_json: bool = False) -> int:
    project_dir, deep = _resolve(target)
    source_path = _resolve_source(project_dir, source_arg)
    d = detect(project_dir, deep, source_path)
    if as_json:
        slim = {k: v for k, v in d.items() if k not in ("fingerprint", "baseline")}
        slim["sha256"] = d["fingerprint"].get("sha256")
        print(json.dumps(slim, ensure_ascii=False, indent=2))
    else:
        _print_delta(d, list(DEFAULT_MODULES) if d["mode"] == "updated" else [])
    return 0


def status(target: str) -> int:
    project_dir, deep = _resolve(target)
    st = _read_json(_state_path(deep), {}) or {}
    base = st.get("baseline") or {}
    out = {
        "state_path": str(_state_path(deep)),
        "baseline": {k: base.get(k) for k in ("source", "size", "chapter_count", "updated_at")} if base else None,
        "history_count": len(st.get("history") or []),
        "last_history": (st.get("history") or [])[-1] if st.get("history") else None,
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="连载增量更新：章节级基线 / 变化检测 / 只重跑受影响模块")
    sub = p.add_subparsers(dest="command", required=True)
    pc = sub.add_parser("check", help="只检测变化，不写状态、不重跑")
    pc.add_argument("target")
    pc.add_argument("--source", default="", help="源小说 txt（默认读 project.json.source）")
    pc.add_argument("--json", action="store_true")
    pr = sub.add_parser("run", help="检测变化并增量重跑")
    pr.add_argument("target")
    pr.add_argument("--source", default="")
    pr.add_argument("--modules", default="", help="覆盖默认增量模块（逗号分隔，pipeline 会自动补依赖）")
    pr.add_argument("--all", action="store_true", help="全量重跑全部 pipeline 模块")
    pr.add_argument("--dry-run", action="store_true")
    pr.add_argument("--baseline-only", action="store_true", help="只建立基线，不重跑")
    pr.add_argument("--force-run", action="store_true", help="无基线时也按增量模块重跑一次")
    pr.add_argument("--no-auto-confirm", action="store_true")
    pr.add_argument("--no-heal", action="store_true")
    pr.add_argument("--no-audit", action="store_true")
    pr.add_argument("--no-post", action="store_true", help="透传给 pipeline，且跳过 consistency/audit 收尾")
    ps = sub.add_parser("status", help="查看增量基线与历史")
    ps.add_argument("target")
    return p


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "check":
            return check(args.target, args.source or None, as_json=bool(args.json))
        if args.command == "run":
            return run(
                args.target, source_arg=args.source or None, modules_arg=args.modules or None,
                all_modules=bool(args.all), dry_run=bool(args.dry_run), baseline_only=bool(args.baseline_only),
                force_run=bool(args.force_run), no_auto_confirm=bool(args.no_auto_confirm),
                no_heal=bool(args.no_heal), no_audit=bool(args.no_audit), no_post=bool(args.no_post),
            )
        if args.command == "status":
            return status(args.target)
        return 2
    except IncrementalError as e:
        print(f"[FAIL] {e}", file=sys.stderr)
        return 2
    except Exception as e:
        print(f"[FAIL] {type(e).__name__}: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
