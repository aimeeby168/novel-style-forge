#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""pipeline.py — 拆解流水线 DAG 调度 / 续跑 / 交接（v3.23.0）

能力：
- 读取 assets/pipeline-defaults.json 与 assets/module-registry.json 生成 DAG；
- 按依赖顺序调度可自动扫描模块，默认并发 2（可配置 1–4）；
- 每个模块运行都写运行账本 + 独立日志；失败/阻塞写交接卡；
- 支持 --resume 只重跑未成功模块、--only/--skip 选模块、--dry-run 预览；
- 子进程使用 NSF_NO_POST=1 跳过全局收尾，等全部模块结束后统一重建一次总入口与审计。

用法：
  python -X utf8 scripts/pipeline.py plan "<源小说>" --project "<项目目录>"
  python -X utf8 scripts/pipeline.py run "<源小说>" --project "<项目目录>"
  python -X utf8 scripts/pipeline.py run "<源小说>" --project "<项目目录>" --only book_map,characters
  python -X utf8 scripts/pipeline.py resume "<项目目录>"
  python -X utf8 scripts/pipeline.py status "<项目目录>"
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import shlex
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

import run_ledger as rl

DEFAULT_CONFIG = "pipeline-defaults.json"
OK_STATUSES = {"ok", "warning"}
FAIL_STATUSES = {"failed", "blocked", "interrupted"}


class PipelineError(RuntimeError):
    pass


def _safe_console(msg: Any = "") -> None:
    rl.safe_console(msg)


def _defaults() -> Dict[str, Any]:
    cfg = rl.pipeline_defaults()
    if not cfg or not isinstance(cfg.get("modules"), dict):
        raise PipelineError("缺少或无效 assets/pipeline-defaults.json")
    return cfg


def _registry() -> Dict[str, Dict[str, Any]]:
    return rl.registry_modules()


def _resolve_paths(project: Optional[str], deep_dive: Optional[str], source: Optional[str]) -> Tuple[Path, Path, Path, Path, str]:
    if project:
        project_dir, deep = rl.resolve_project(project)
    elif deep_dive:
        deep = Path(deep_dive).expanduser().resolve()
        project_dir = deep.parent if deep.name == "deep-dive" else deep
    else:
        raise PipelineError("必须提供 --project 或 --deep-dive")
    project_dir = project_dir.resolve()
    deep = deep.resolve()
    book_map_dir = project_dir / "book-map"
    book_map_json = book_map_dir / "book-map.json"
    if not source:
        src = ""
        book_name = project_dir.name
    else:
        sp = Path(source).expanduser().resolve()
        if not sp.exists():
            raise PipelineError(f"源小说不存在：{sp}")
        src = str(sp)
        book_name = project_dir.name or sp.stem
    return project_dir, deep, book_map_dir, book_map_json, book_name


def _module_deps(module: str, defaults: Dict[str, Any], registry: Dict[str, Dict[str, Any]]) -> List[str]:
    contract = (defaults.get("modules") or {}).get(module) or {}
    reg = registry.get(module) or {}
    deps = list(reg.get("deps") or []) + list(contract.get("extra_deps") or [])
    seen: Set[str] = set()
    out: List[str] = []
    for d in deps:
        if d in seen:
            continue
        seen.add(d)
        out.append(str(d))
    return out


def _available_modules(defaults: Dict[str, Any]) -> List[str]:
    configured = list((defaults.get("modules") or {}).keys())
    order = list(defaults.get("default_modules") or [])
    return [m for m in order if m in configured] + [m for m in configured if m not in order]


def _parse_list(value: Optional[str]) -> List[str]:
    if not value:
        return []
    out: List[str] = []
    for part in str(value).replace("，", ",").split(","):
        for x in part.split():
            x = x.strip()
            if x and x not in out:
                out.append(x)
    return out


def _genre_auto_na(project_dir: Path) -> Tuple[Set[str], str, str]:
    """P0：读项目题材路由的 module_policy.not_applicable；无路由/未知题材返回空集合（向后兼容）。"""
    try:
        import genre_profile as _gp
        na, gid, gname = _gp.not_applicable_modules(project_dir)
        return set(na), gid or "", gname or ""
    except Exception:
        return set(), "", ""


def select_modules(defaults: Dict[str, Any], only: Optional[str] = None, skip: Optional[str] = None, all_modules: bool = False,
                   auto_not_applicable: Optional[Set[str]] = None) -> List[str]:
    registry = _registry()
    configured = list((defaults.get("modules") or {}).keys())
    avail = _available_modules(defaults)
    only_list = _parse_list(only)
    skip_list = set(_parse_list(skip))
    auto_na = set(auto_not_applicable or set())
    # 显式 --only / --all 优先于题材自动裁剪；显式 --skip 仍然优先
    if all_modules or only_list:
        auto_na = auto_na - set(only_list)

    if all_modules:
        selected = list(avail)
    elif only_list:
        unknown = [m for m in only_list if m not in configured]
        if unknown:
            raise PipelineError(f"未知或不可自动运行的模块：{', '.join(unknown)}；可用：{', '.join(avail)}")
        selected = []
        stack = list(only_list)
        while stack:
            m = stack.pop(0)
            if m in selected:
                continue
            if m not in configured:
                raise PipelineError(f"模块 {m} 需要依赖 {m}，但它不在 pipeline-defaults 中，无法自动调度")
            selected.append(m)
            for d in _module_deps(m, defaults, registry):
                if d not in selected:
                    stack.append(d)
    else:
        selected = list(avail)

    # 去掉 skip（显式跳过）与题材不适用模块（auto_na）；仅显式 skip 触发依赖报错，auto_na 的依赖自动从 DAG 过滤
    final = [m for m in selected if m not in skip_list and m not in auto_na]
    skipped_deps: List[str] = []
    for m in final:
        for d in _module_deps(m, defaults, registry):
            if d in skip_list and d not in final:
                skipped_deps.append(f"{m} -> {d}")
    if skipped_deps:
        raise PipelineError("以下模块依赖被 --skip 跳过，无法调度：" + "；".join(skipped_deps))

    # 拓扑排序；稳定顺序按 avail 顺序
    order_index = {m: i for i, m in enumerate(avail)}
    final_set = set(final)
    indeg = {m: 0 for m in final}
    children: Dict[str, List[str]] = {m: [] for m in final}
    for m in final:
        for d in _module_deps(m, defaults, registry):
            if d in final_set:
                indeg[m] += 1
                children[d].append(m)
    ready = sorted([m for m in final if indeg[m] == 0], key=lambda x: order_index.get(x, 999))
    out: List[str] = []
    while ready:
        m = ready.pop(0)
        out.append(m)
        for c in children[m]:
            indeg[c] -= 1
            if indeg[c] == 0:
                ready.append(c)
                ready.sort(key=lambda x: order_index.get(x, 999))
    if len(out) != len(final):
        raise PipelineError("模块依赖存在环：" + ", ".join(sorted(final_set - set(out))))
    return out


def _render_cmd(module: str, source: str, project_dir: Path, deep: Path, book_map_dir: Path, book_map_json: Path, book_name: str) -> List[str]:
    defaults = _defaults()
    contract = (defaults.get("modules") or {}).get(module) or {}
    argv = contract.get("argv")
    if not isinstance(argv, list) or not argv:
        raise PipelineError(f"模块 {module} 未配置 argv 命令模板")
    vals = {
        "scripts": str((rl.ROOT / "scripts").resolve()),
        "source": source,
        "project": str(project_dir),
        "deep_dive": str(deep),
        "book_map": str(book_map_json),
        "book_map_dir": str(book_map_dir),
        "book_name": book_name,
    }
    out: List[str] = []
    for a in argv:
        s = str(a)
        try:
            out.append(s.format_map(vals))
        except KeyError as e:
            raise PipelineError(f"模块 {module} 命令模板占位符未知：{e}")
    if out and out[0].lower().endswith(".py"):
        out = [sys.executable, "-X", "utf8"] + out
    return out


def build_plan(
    source: str,
    project_dir: Path,
    deep: Path,
    book_map_dir: Path,
    book_map_json: Path,
    book_name: str,
    modules: Sequence[str],
) -> Dict[str, Any]:
    defaults = _defaults()
    registry = _registry()
    items: List[Dict[str, Any]] = []
    for m in modules:
        contract = (defaults.get("modules") or {}).get(m) or {}
        reg = registry.get(m) or {}
        argv = _render_cmd(m, source, project_dir, deep, book_map_dir, book_map_json, book_name)
        items.append({
            "id": m,
            "name": reg.get("name") or m,
            "deps": [d for d in _module_deps(m, defaults, registry) if d in set(modules)],
            "all_deps": _module_deps(m, defaults, registry),
            "stage": contract.get("stage") or "scan",
            "parallel_safe": bool(contract.get("parallel_safe", True)),
            "timeout": int(contract.get("timeout") or defaults.get("timeout_seconds") or 1800),
            "argv": argv,
            "command": shlex.join(argv),
            "outputs": [
                {"path": rel, "kind": kind}
                for kind, rel in (("json", reg.get("json")), ("html", reg.get("html")))
                if rel
            ],
        })
    return {
        "schema": "novel-style-forge/pipeline-plan@1",
        "generated_at": rl.now_iso(),
        "source": source,
        "project": str(project_dir),
        "deep_dive": str(deep),
        "book_name": book_name,
        "concurrency": int(defaults.get("default_concurrency") or 2),
        "max_concurrency": int(defaults.get("max_concurrency") or 4),
        "timeout_seconds": int(defaults.get("timeout_seconds") or 1800),
        "retry_attempts": int(defaults.get("retry_attempts") or 0),
        "modules": items,
    }


def _print_plan(plan: Dict[str, Any], as_json: bool = False) -> None:
    if as_json:
        _safe_console(json.dumps(plan, ensure_ascii=False, indent=2))
        return
    _safe_console(f"项目：{plan['project']} ｜ deep-dive：{plan['deep_dive']}")
    _safe_console(f"并发：{plan['concurrency']}（上限 {plan['max_concurrency']}）｜ 超时：{plan['timeout_seconds']}s ｜ 重试：{plan['retry_attempts']} 次")
    _safe_console("-" * 60)
    for i, it in enumerate(plan["modules"], 1):
        deps = ", ".join(it["deps"]) or "-"
        _safe_console(f"{i:>2}. {it['id']:<18} 依赖: {deps:<28} 超时: {it['timeout']}s")
        _safe_console(f"    {it['command']}")


def _state_template(
    run_id: str,
    plan: Dict[str, Any],
    concurrency: int,
    timeout: int,
    retry: int,
    resume_from: Optional[Dict[str, Any]] = None,
    source_changed: bool = False,
) -> Dict[str, Any]:
    prev_tasks = (resume_from or {}).get("tasks") or {}
    items = modules_plan_list(plan)
    tasks: Dict[str, Any] = {}
    for it in items:
        m = it["id"]
        prev = prev_tasks.get(m) or {}
        status = str(prev.get("status") or "pending")
        if source_changed:
            status = "pending"
        if status == "running":
            status = "pending"
        tasks[m] = {
            "module": m,
            "status": status if status in ("ok", "warning", "failed", "blocked", "skipped") else "pending",
            "attempts": int(prev.get("attempts") or 0) if not source_changed else 0,
            "run_id": prev.get("run_id") or run_id if not source_changed else run_id,
            "record_id": prev.get("record_id") if not source_changed else None,
            "exit_code": prev.get("exit_code") if not source_changed else None,
            "duration_ms": prev.get("duration_ms") if not source_changed else None,
            "started_at": prev.get("started_at") if not source_changed else None,
            "finished_at": prev.get("finished_at") if not source_changed else None,
            "error": prev.get("error") if not source_changed else "",
            "warnings": list(prev.get("warnings") or []) if not source_changed else [],
            "log": prev.get("log") if not source_changed else "",
            "outputs": prev.get("outputs") or [],
            "handoff": prev.get("handoff") if not source_changed else None,
        }
    return {
        "schema": "novel-style-forge/pipeline-state@1",
        "run_id": run_id,
        "project": plan["project"],
        "deep_dive": plan["deep_dive"],
        "source": plan["source"],
        "book_name": plan["book_name"],
        "started_at": rl.now_iso(),
        "finished_at": "",
        "updated_at": rl.now_iso(),
        "status": "running",
        "concurrency": concurrency,
        "timeout_seconds": timeout,
        "retry_attempts": retry,
        "order": [it["id"] for it in items],
        "modules": {it["id"]: it for it in items},
        "tasks": tasks,
        "post": {},
    }


def _save_state(deep: Path, state: Dict[str, Any], lock: threading.Lock) -> None:
    with lock:
        state["updated_at"] = rl.now_iso()
        rl.atomic_write_json(rl.state_path(deep), state)


def _validate_outputs(deep: Path, module: str) -> Tuple[List[Dict[str, Any]], List[str], Optional[str]]:
    """返回 (outputs, warnings, fatal_error)。"""
    outs = rl.expected_outputs(deep, module)
    warnings: List[str] = []
    missing = [o for o in outs if not o.get("exists")]
    if outs and len(missing) == len(outs):
        return outs, warnings, "期望产物全部缺失：" + "、".join(str(o.get("path")) for o in missing)
    if missing:
        warnings.append("缺少部分产物：" + "、".join(str(o.get("path")) for o in missing))
    for o in outs:
        if not o.get("exists"):
            continue
        p = Path(str(o.get("abs") or ""))
        if p.suffix.lower() == ".json":
            try:
                json.loads(p.read_text(encoding="utf-8"))
            except Exception as e:
                return outs, warnings, f"JSON 产物无法解析：{o.get('path')} -> {e}"
        if p.suffix.lower() == ".html":
            try:
                if p.stat().st_size <= 0:
                    return outs, warnings, f"HTML 产物为空：{o.get('path')}"
            except Exception:
                pass
    return outs, warnings, None


def _run_module_once(
    module: str,
    argv: List[str],
    plan_item: Dict[str, Any],
    deep: Path,
    run_id: str,
    attempt: int,
    timeout: int,
    source: str,
) -> Dict[str, Any]:
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["NSF_LOCK_HELD"] = "1"
    env["NSF_NO_POST"] = "1"
    env.setdefault("PYTHONUTF8", "1")
    started_dt = rl.now_bj()
    started = time.time()
    started_at = rl.now_iso()
    exit_code: Optional[int] = None
    output_text = ""
    error = ""
    timed_out = False
    try:
        proc = subprocess.Popen(
            argv,
            cwd=str(rl.ROOT),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        try:
            output_text, _ = proc.communicate(timeout=max(1, timeout))
            exit_code = proc.returncode
        except subprocess.TimeoutExpired:
            timed_out = True
            try:
                proc.kill()
            except Exception:
                pass
            try:
                output_text, _ = proc.communicate(timeout=10)
            except Exception:
                output_text = ""
            exit_code = 124
            error = f"超时（>{timeout}s）"
    except FileNotFoundError as e:
        exit_code = 127
        error = f"命令未找到：{argv[0]} -> {e}"
    except Exception as e:
        exit_code = 1
        error = f"{type(e).__name__}: {e}"

    finished_at = rl.now_iso()
    duration_ms = int((time.time() - started) * 1000)
    log_path = rl.append_log(
        deep,
        run_id,
        module,
        f"===== attempt {attempt} | {started_at} -> {finished_at} | exit={exit_code} | {duration_ms}ms =====\n"
        f"$ {shlex.join(argv)}\n{output_text or ''}\n",
    )
    try:
        log_rel = str(log_path.relative_to(deep))
    except Exception:
        log_rel = str(log_path)

    warnings: List[str] = []
    outputs: List[Dict[str, Any]] = []
    if exit_code == 0:
        outputs, warnings, fatal = _validate_outputs(deep, module)
        if fatal:
            exit_code = 1
            error = fatal
            status = "failed"
        else:
            status = "warning" if warnings else "ok"
    else:
        outputs = rl.expected_outputs(deep, module)
        status = "failed"
        if not error:
            tail_lines = [l.strip() for l in (output_text or "").splitlines() if l.strip()]
            error = " / ".join(tail_lines[-3:])[-800:] or f"命令退出码 {exit_code}"
    if timed_out and not error:
        error = f"超时（>{timeout}s）"

    record = {
        "run_id": run_id,
        "module": module,
        "module_name": plan_item.get("name") or module,
        "attempt": attempt,
        "command": argv,
        "command_text": shlex.join(argv),
        "started_at": started_at,
        "finished_at": finished_at,
        "duration_ms": duration_ms,
        "exit_code": exit_code,
        "status": status,
        "error": error,
        "warnings": warnings,
        "input": rl.file_fingerprint(source) if source else {},
        "outputs": outputs,
        "log": log_rel,
        "timeout": timeout,
    }
    rec = rl.append_record(deep, record)
    record["id"] = rec.get("id")
    return record


def _rerun_command_for_module(plan: Dict[str, Any], module: str) -> str:
    item = (plan.get("modules") or {}).get(module) if isinstance(plan.get("modules"), dict) else None
    if not item:
        for it in plan.get("modules_list") or []:
            if it.get("id") == module:
                item = it
                break
    if item and item.get("command"):
        return str(item["command"])
    # fallback: resume 命令
    return f'python -X utf8 scripts/pipeline.py resume "{plan.get("project")}"'


def _write_task_handoff(state: Dict[str, Any], deep: Path, module: str, status: str, error: str, retry_count: int) -> str:
    plan_item = (state.get("modules") or {}).get(module) or {}
    argv = plan_item.get("argv") or []
    rerun = shlex.join(argv) if argv else f'python -X utf8 scripts/pipeline.py resume "{state.get("project")}"'
    card = rl.write_handoff(
        deep=deep,
        module=module,
        status=status,
        error=error,
        rerun_cmd=rerun,
        source=str(state.get("source") or ""),
        run_id=str(state.get("run_id") or ""),
        retry_count=retry_count,
        extra={
            "pipeline_resume_cmd": f'python -X utf8 scripts/pipeline.py resume "{state.get("project")}"',
            "dependencies": plan_item.get("all_deps") or [],
        },
    )
    jp, _ = rl.handoff_paths(deep, module)
    try:
        return str(jp.relative_to(deep))
    except Exception:
        return str(jp)


def _run_post(deep: Path, project_dir: Path, run_id: str) -> Dict[str, Any]:
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["NSF_LOCK_HELD"] = "1"
    env.setdefault("PYTHONUTF8", "1")
    post: Dict[str, Any] = {"started_at": rl.now_iso()}
    py = sys.executable
    index_cmd = [py, "-X", "utf8", str(rl.ROOT / "scripts" / "deep_dive.py"), "index", str(deep)]
    consistency_cmd = [py, "-X", "utf8", str(rl.ROOT / "scripts" / "consistency_audit.py"), "check", str(project_dir), "--strict"]
    audit_cmd = [py, "-X", "utf8", str(rl.ROOT / "scripts" / "ops_audit.py"), "audit", str(project_dir), "--strict"]
    try:
        r1 = subprocess.run(index_cmd, cwd=str(rl.ROOT), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
        post["index_exit_code"] = r1.returncode
        post["index_log"] = str(rl.append_log(deep, run_id, "_post_index", f"$ {shlex.join(index_cmd)}\nexit={r1.returncode}\n{r1.stdout or ''}\n{r1.stderr or ''}").relative_to(deep))
    except Exception as e:
        post["index_exit_code"] = 1
        post["index_error"] = f"{type(e).__name__}: {e}"
    try:
        rc = subprocess.run(consistency_cmd, cwd=str(rl.ROOT), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
        post["consistency_exit_code"] = rc.returncode
        post["consistency_log"] = str(rl.append_log(deep, run_id, "_post_consistency", f"$ {shlex.join(consistency_cmd)}\nexit={rc.returncode}\n{rc.stdout or ''}\n{rc.stderr or ''}").relative_to(deep))
    except Exception as e:
        post["consistency_exit_code"] = 1
        post["consistency_error"] = f"{type(e).__name__}: {e}"
    try:
        r2 = subprocess.run(audit_cmd, cwd=str(rl.ROOT), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
        post["audit_exit_code"] = r2.returncode
        post["audit_log"] = str(rl.append_log(deep, run_id, "_post_audit", f"$ {shlex.join(audit_cmd)}\nexit={r2.returncode}\n{r2.stdout or ''}\n{r2.stderr or ''}").relative_to(deep))
    except Exception as e:
        post["audit_exit_code"] = 1
        post["audit_error"] = f"{type(e).__name__}: {e}"
    post["finished_at"] = rl.now_iso()
    return post


def run_pipeline(
    source: str,
    project_dir: Path,
    deep: Path,
    book_map_dir: Path,
    book_map_json: Path,
    book_name: str,
    modules: Sequence[str],
    concurrency: int,
    timeout: int,
    retry: int,
    resume: bool = False,
    force: bool = False,
    dry_run: bool = False,
    no_post: bool = False,
) -> int:
    defaults = _defaults()
    max_conc = int(defaults.get("max_concurrency") or 4)
    if concurrency < 1:
        raise PipelineError("--concurrency 必须 >= 1")
    if concurrency > max_conc:
        _safe_console(f"[WARN] --concurrency={concurrency} 超过上限 {max_conc}，已降到 {max_conc}")
        concurrency = max_conc

    plan = build_plan(source, project_dir, deep, book_map_dir, book_map_json, book_name, modules)
    plan["modules_list"] = plan["modules"]
    plan["modules"] = {it["id"]: it for it in plan["modules"]}
    if dry_run:
        display = dict(plan)
        display["modules"] = [plan["modules"][m] for m in modules]
        _print_plan(display)
        return 0

    deep.mkdir(parents=True, exist_ok=True)
    run_id = rl.now_bj().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
    prev_state = rl.read_json(rl.state_path(deep), {}) if resume else None
    if resume and not isinstance(prev_state, dict):
        _safe_console("[WARN] 未找到可续跑状态，按新任务运行")
        prev_state = None
    prev_source = (prev_state or {}).get("source") if isinstance(prev_state, dict) else None
    source_changed = bool(prev_state and prev_source and prev_source != source)
    if source_changed:
        _safe_console("[WARN] 源小说路径与上次不同，本次按全新任务执行")

    state = _state_template(run_id, plan, concurrency, timeout, retry, prev_state if not source_changed else None, source_changed)
    state["modules"] = plan["modules"]
    state["modules_list"] = plan["modules_list"]

    lock = rl.ProjectLock(deep, module="pipeline", run_id=run_id)
    try:
        lock.acquire()
    except rl.ProjectLocked as e:
        _safe_console(f"[FAIL] {e}")
        return 2

    state_lock = threading.Lock()
    _save_state(deep, state, state_lock)
    _safe_console(f"[pipeline] run_id={run_id} 模块={len(modules)} 并发={concurrency} 项目={project_dir}")
    _safe_console(f"[pipeline] 账本：{rl.ledger_path(deep)}")

    tasks = state["tasks"]
    deps_map = {it["id"]: list(it.get("deps") or []) for it in modules_plan_list(plan)}
    pending: Set[str] = set()
    for m in modules:
        t = tasks.get(m) or {}
        if not force and t.get("status") in OK_STATUSES:
            _safe_console(f"[SKIP] {m} 上次已成功（status={t.get('status')}），续跑跳过；--force 可重跑")
            continue
        if t.get("status") in OK_STATUSES and force:
            t["status"] = "pending"
        if t.get("status") in ("failed", "blocked"):
            t["status"] = "pending"
        if t.get("status") == "pending":
            pending.add(m)

    def mark_blocked(m: str, reason: str) -> None:
        t = tasks[m]
        t["status"] = "blocked"
        t["error"] = reason
        t["finished_at"] = rl.now_iso()
        rec = rl.append_record(deep, {
            "run_id": run_id,
            "module": m,
            "module_name": (plan["modules"].get(m) or {}).get("name") or m,
            "attempt": 0,
            "command": (plan["modules"].get(m) or {}).get("argv") or [],
            "started_at": rl.now_iso(),
            "finished_at": rl.now_iso(),
            "duration_ms": 0,
            "exit_code": None,
            "status": "blocked",
            "error": reason,
            "warnings": [],
            "input": rl.file_fingerprint(source),
            "outputs": rl.expected_outputs(deep, m),
            "log": "",
        })
        t["record_id"] = rec.get("id")
        t["handoff"] = _write_task_handoff(state, deep, m, "blocked", reason, 0)
        _save_state(deep, state, state_lock)

    def worker(m: str) -> Dict[str, Any]:
        item = plan["modules"][m]
        argv = list(item.get("argv") or [])
        timeout_s = int(item.get("timeout") or timeout or 1800)
        last_rec: Dict[str, Any] = {}
        attempts = 0
        for attempt in range(1, max(1, retry + 1) + 1):
            attempts = attempt
            rec = _run_module_once(m, argv, item, deep, run_id, attempt, timeout_s, source)
            last_rec = rec
            if rec.get("status") in OK_STATUSES:
                break
            if attempt <= retry:
                rl.append_log(deep, run_id, m, f"[retry] {m} 第 {attempt} 次失败，准备重试：{rec.get('error')}")
        return {"module": m, "attempts": attempts, "record": last_rec}

    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as ex:
            futures: Dict[concurrent.futures.Future, str] = {}
            while pending or futures:
                # 阻塞传播
                changed = True
                while changed:
                    changed = False
                    for m in list(pending):
                        ds = deps_map.get(m) or []
                        bad = [d for d in ds if tasks.get(d, {}).get("status") in FAIL_STATUSES]
                        if bad:
                            pending.remove(m)
                            mark_blocked(m, f"上游失败/阻塞：{', '.join(bad)}")
                            changed = True
                # 启动所有依赖已完成的模块
                for m in list(pending):
                    if len(futures) >= concurrency:
                        break
                    ds = deps_map.get(m) or []
                    if all(tasks.get(d, {}).get("status") in OK_STATUSES for d in ds):
                        pending.remove(m)
                        t = tasks[m]
                        t["status"] = "running"
                        t["started_at"] = rl.now_iso()
                        t["run_id"] = run_id
                        _save_state(deep, state, state_lock)
                        _safe_console(f"[RUN ] {m} ...")
                        futures[ex.submit(worker, m)] = m
                if not futures:
                    # 没有可运行任务但还有 pending（理论上只在依赖缺失时发生）
                    for m in list(pending):
                        pending.remove(m)
                        mark_blocked(m, "依赖无法满足或依赖模块未纳入本次调度")
                    continue
                done, _ = concurrent.futures.wait(list(futures.keys()), timeout=1.0, return_when=concurrent.futures.FIRST_COMPLETED)
                for fut in done:
                    m = futures.pop(fut)
                    try:
                        res = fut.result()
                    except Exception as e:
                        res = {"module": m, "attempts": 1, "record": {"status": "failed", "error": f"{type(e).__name__}: {e}", "exit_code": 1}}
                    rec = res.get("record") or {}
                    t = tasks[m]
                    t["status"] = rec.get("status") or "failed"
                    t["attempts"] = res.get("attempts", 1)
                    t["record_id"] = rec.get("id")
                    t["exit_code"] = rec.get("exit_code")
                    t["duration_ms"] = rec.get("duration_ms")
                    t["finished_at"] = rec.get("finished_at") or rl.now_iso()
                    t["error"] = rec.get("error") or ""
                    t["warnings"] = list(rec.get("warnings") or [])
                    t["log"] = rec.get("log") or ""
                    t["outputs"] = rec.get("outputs") or []
                    if t["status"] in OK_STATUSES:
                        rl.clear_handoff(deep, m)
                        t["handoff"] = None
                        icon = "WARN" if t["status"] == "warning" else "OK"
                        _safe_console(f"[{icon}] {m} ({t.get('duration_ms', 0)}ms)" + (" | " + "；".join(t["warnings"]) if t["warnings"] else ""))
                    else:
                        t["handoff"] = _write_task_handoff(state, deep, m, t["status"], t.get("error") or "", int(t.get("attempts") or 0))
                        _safe_console(f"[FAIL] {m} ({t.get('duration_ms', 0)}ms) | {t.get('error')}")
                    _save_state(deep, state, state_lock)

        # 收尾：统一重建总入口 + 运行统一审计（防止并发写全局文件）
        statuses = [tasks[m].get("status") for m in modules]
        ok_count = sum(1 for s in statuses if s in OK_STATUSES)
        if ok_count == len(modules):
            overall = "success"
        elif ok_count > 0:
            overall = "partial"
        else:
            overall = "failed"
        state["status"] = overall
        state["finished_at"] = rl.now_iso()
        if not no_post:
            state["post"] = _run_post(deep, project_dir, run_id)
            state["post"]["audit_exit_code"] = state["post"].get("audit_exit_code")
        _save_state(deep, state, state_lock)

        _safe_console("-" * 60)
        _safe_console(f"[pipeline] 完成：{overall} ｜ ok/warning {ok_count}/{len(modules)}")
        for m in modules:
            t = tasks[m]
            _safe_console(f"  {m:<18} {t.get('status'):<8} {t.get('duration_ms') or 0}ms" + (f" | {t.get('error')}" if t.get("error") else ""))
        if state.get("post"):
            _safe_console(f"[pipeline] 收尾：index_exit={state['post'].get('index_exit_code')} audit_exit={state['post'].get('audit_exit_code')}")
        return 0 if overall == "success" else 1
    except Exception as e:
        state["status"] = "failed"
        state["finished_at"] = rl.now_iso()
        state["fatal_error"] = f"{type(e).__name__}: {e}"
        _save_state(deep, state, state_lock)
        _safe_console(f"[FAIL] pipeline 异常：{type(e).__name__}: {e}")
        return 1
    finally:
        lock.release()


def modules_plan_list(plan: Dict[str, Any]) -> List[Dict[str, Any]]:
    if isinstance(plan.get("modules_list"), list):
        return plan["modules_list"]
    if isinstance(plan.get("modules"), dict):
        return list(plan["modules"].values())
    return list(plan.get("modules") or [])


def cmd_plan(args: argparse.Namespace) -> int:
    try:
        project_dir, deep, bm_dir, bm_json, book_name = _resolve_paths(args.project, args.deep_dive, args.source)
        source_path = str(Path(args.source).expanduser().resolve())
        defaults = _defaults()
        auto_na: Set[str] = set()
        if not bool(getattr(args, "no_auto_genre", False)):
            auto_na, gid, gname = _genre_auto_na(project_dir)
            if auto_na:
                msg = f"[genre] 题材路由：{gname}（{gid}）→ 自动跳过不适用模块：{', '.join(sorted(auto_na))}"
                if bool(getattr(args, "json", False)):
                    print(msg, file=sys.stderr)
                else:
                    _safe_console(msg)
        modules = select_modules(defaults, args.only, args.skip, all_modules=bool(args.all), auto_not_applicable=auto_na)
        plan = build_plan(source_path, project_dir, deep, bm_dir, bm_json, book_name, modules)
        plan["auto_skipped_modules"] = sorted(auto_na & set((defaults.get("modules") or {}).keys()))
        _print_plan(plan, as_json=bool(args.json))
        if args.write:
            rl.atomic_write_json(rl.ops_dir(deep) / "plan.json", plan)
            _safe_console(f"计划已写入：{rl.ops_dir(deep) / 'plan.json'}")
        return 0
    except PipelineError as e:
        _safe_console(f"[FAIL] {e}")
        return 2


def cmd_run(args: argparse.Namespace) -> int:
    try:
        project_dir, deep, bm_dir, bm_json, book_name = _resolve_paths(args.project, args.deep_dive, args.source)
        defaults = _defaults()
        auto_na: Set[str] = set()
        if not bool(getattr(args, "no_auto_genre", False)):
            auto_na, gid, gname = _genre_auto_na(project_dir)
            if auto_na:
                _safe_console(f"[genre] 题材路由：{gname}（{gid}）→ 自动跳过不适用模块：{', '.join(sorted(auto_na))}")
        modules = select_modules(defaults, args.only, args.skip, all_modules=bool(args.all), auto_not_applicable=auto_na)
        concurrency = int(args.concurrency if args.concurrency is not None else defaults.get("default_concurrency") or 2)
        timeout = int(args.timeout if args.timeout is not None else defaults.get("timeout_seconds") or 1800)
        retry = int(args.retry if args.retry is not None else defaults.get("retry_attempts") or 0)
        return run_pipeline(
            source=str(Path(args.source).expanduser().resolve()),
            project_dir=project_dir,
            deep=deep,
            book_map_dir=bm_dir,
            book_map_json=bm_json,
            book_name=book_name,
            modules=modules,
            concurrency=concurrency,
            timeout=timeout,
            retry=retry,
            resume=bool(args.resume),
            force=bool(args.force),
            dry_run=bool(args.dry_run),
            no_post=bool(args.no_post),
        )
    except PipelineError as e:
        _safe_console(f"[FAIL] {e}")
        return 2


def cmd_resume(args: argparse.Namespace) -> int:
    try:
        project, deep = rl.resolve_project(args.project)
        st = rl.read_json(rl.state_path(deep), {}) or {}
        if not st:
            _safe_console(f"[FAIL] 未找到运行状态：{rl.state_path(deep)}；请先运行 pipeline.py run")
            return 2
        source = str(st.get("source") or "")
        if not source or not Path(source).exists():
            _safe_console(f"[FAIL] 状态里的源小说不存在：{source}")
            return 2
        defaults = _defaults()
        auto_na, _, _ = (set(), "", "") if bool(getattr(args, "no_auto_genre", False)) else _genre_auto_na(project)
        # 续跑沿用上次的模块选择，也允许 --only/--skip 缩小范围；新题材路由下不适用模块不补跑
        modules = select_modules(defaults, args.only, args.skip, all_modules=bool(args.all), auto_not_applicable=auto_na) if (args.only or args.skip or args.all) else [m for m in (st.get("order") or select_modules(defaults, auto_not_applicable=auto_na)) if m not in auto_na]
        concurrency = int(args.concurrency if args.concurrency is not None else st.get("concurrency") or defaults.get("default_concurrency") or 2)
        timeout = int(args.timeout if args.timeout is not None else st.get("timeout_seconds") or defaults.get("timeout_seconds") or 1800)
        retry = int(args.retry if args.retry is not None else st.get("retry_attempts") or defaults.get("retry_attempts") or 0)
        bm_dir = project / "book-map"
        bm_json = bm_dir / "book-map.json"
        return run_pipeline(
            source=source,
            project_dir=project,
            deep=deep,
            book_map_dir=bm_dir,
            book_map_json=bm_json,
            book_name=str(st.get("book_name") or project.name),
            modules=modules,
            concurrency=concurrency,
            timeout=timeout,
            retry=retry,
            resume=True,
            force=bool(args.force),
            dry_run=bool(args.dry_run),
            no_post=bool(args.no_post),
        )
    except PipelineError as e:
        _safe_console(f"[FAIL] {e}")
        return 2


def cmd_status(args: argparse.Namespace) -> int:
    project, deep = rl.resolve_project(args.project)
    st = rl.read_json(rl.state_path(deep), {}) or {}
    ledger = rl.read_ledger(deep)
    latest = rl.latest_by_module(deep)
    handoffs = rl.list_handoffs(deep)
    lock = rl.ProjectLock(deep).status()
    summary = {
        "project": str(project),
        "deep_dive": str(deep),
        "lock": lock,
        "pipeline": {
            "run_id": st.get("run_id"),
            "status": st.get("status"),
            "started_at": st.get("started_at"),
            "finished_at": st.get("finished_at"),
            "order": st.get("order") or [],
            "tasks": st.get("tasks") or {},
            "post": st.get("post") or {},
        },
        "ledger_records": len(ledger),
        "latest_by_module": latest,
        "handoffs": handoffs,
    }
    if args.json:
        _safe_console(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0
    _safe_console(f"项目：{project}")
    _safe_console(f"项目锁：{'已锁' if lock.get('locked') else '未锁'}")
    if st:
        _safe_console(f"最近流水线：run_id={st.get('run_id')} status={st.get('status')} 开始={st.get('started_at')} 结束={st.get('finished_at') or '—'}")
        for m in st.get("order") or []:
            t = (st.get("tasks") or {}).get(m) or {}
            _safe_console(f"  {m:<18} {str(t.get('status')):<8} exit={t.get('exit_code')} {t.get('duration_ms') or 0}ms" + (f" | {t.get('error')}" if t.get("error") else ""))
        if st.get("post"):
            _safe_console(f"收尾：index_exit={st['post'].get('index_exit_code')} audit_exit={st['post'].get('audit_exit_code')}")
    else:
        _safe_console("尚无流水线运行状态")
    _safe_console(f"账本记录：{len(ledger)} 条 ｜ 交接卡：{len(handoffs)} 张")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="novel-style-forge 拆解流水线：DAG 调度 / 续跑 / 交接")
    sub = p.add_subparsers(dest="command", required=True)

    def add_target(x: argparse.ArgumentParser, source_required: bool = True) -> None:
        if source_required:
            x.add_argument("source", help="源小说 txt 或目录")
        g = x.add_mutually_exclusive_group(required=True)
        g.add_argument("--project", "-p", help="项目目录（含 deep-dive / book-map）")
        g.add_argument("--deep-dive", "--out", dest="deep_dive", help="deep-dive 目录")
        x.add_argument("--only", default="", help="只跑指定模块（逗号分隔，自动补依赖）")
        x.add_argument("--skip", default="", help="跳过指定模块（逗号分隔）")
        x.add_argument("--all", action="store_true", help="包含 pipeline-defaults 里全部可自动运行模块（默认已是全部）")
        x.add_argument("--no-auto-genre", action="store_true", help="禁用题材 module_policy 自动裁剪不适用模块（默认启用）")

    pp = sub.add_parser("plan", help="生成/预览 DAG 计划（不执行）")
    add_target(pp)
    pp.add_argument("--json", action="store_true")
    pp.add_argument("--write", action="store_true", help="写入 deep-dive/_ops/plan.json")
    pp.set_defaults(func=cmd_plan)

    pr = sub.add_parser("run", help="按 DAG 调度执行模块")
    add_target(pr)
    pr.add_argument("--concurrency", type=int, default=None, help="并发 worker 数（默认 2，上限 4）")
    pr.add_argument("--timeout", type=int, default=None, help="单模块超时秒数（默认 1800）")
    pr.add_argument("--retry", type=int, default=None, help="失败自动重试次数（默认 1）")
    pr.add_argument("--resume", action="store_true", help="基于上次状态续跑（只重跑失败/未完成模块）")
    pr.add_argument("--force", action="store_true", help="强制重跑已成功模块")
    pr.add_argument("--dry-run", action="store_true", help="只打印计划，不执行")
    pr.add_argument("--no-post", action="store_true", help="收尾不运行 index/audit")
    pr.set_defaults(func=cmd_run)

    prs = sub.add_parser("resume", help="按上次 pipeline-state 续跑")
    prs.add_argument("project", help="项目目录或 deep-dive 目录")
    prs.add_argument("--only", default="")
    prs.add_argument("--skip", default="")
    prs.add_argument("--all", action="store_true")
    prs.add_argument("--no-auto-genre", action="store_true", help="禁用题材 module_policy 自动裁剪")
    prs.add_argument("--concurrency", type=int, default=None)
    prs.add_argument("--timeout", type=int, default=None)
    prs.add_argument("--retry", type=int, default=None)
    prs.add_argument("--force", action="store_true")
    prs.add_argument("--dry-run", action="store_true")
    prs.add_argument("--no-post", action="store_true")
    prs.set_defaults(func=cmd_resume)

    ps = sub.add_parser("status", help="查看流水线状态、锁、账本与交接卡")
    ps.add_argument("project", help="项目目录或 deep-dive 目录")
    ps.add_argument("--json", action="store_true")
    ps.set_defaults(func=cmd_status)
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except Exception as e:
        _safe_console(f"[FAIL] {type(e).__name__}: {e}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
