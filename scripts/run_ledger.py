#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""run_ledger.py — 运行账本 / 项目锁 / 交接卡（v3.23.0）

为拆解流水线提供最小的可观测基础（仅 Python 标准库）：
- 运行账本：`<deep-dive>/_ops/execution-ledger.jsonl`，每个模块每次运行一行 JSON；
- 运行日志：`<deep-dive>/_ops/runs/<run_id>/<module>.log`；
- 项目锁：`<deep-dive>/_ops/locks/project.lock`，防止同一项目并发写全局文件；
- 交接卡：`<deep-dive>/_ops/handoff/<module>.{json,md}`，失败/阻塞模块可直接交给下一个执行者继续；
- 时间统一北京时间（UTC+8）。

用法：
  python -X utf8 scripts/run_ledger.py --help
  python -X utf8 scripts/run_ledger.py lock status "<项目目录或 deep-dive>"
  python -X utf8 scripts/run_ledger.py ledger tail "<项目目录或 deep-dive>" --limit 20
  python -X utf8 scripts/run_ledger.py handoff list "<项目目录或 deep-dive>"
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import socket
import sys
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
TZ_BJ = timezone(timedelta(hours=8))
OPS_DIRNAME = "_ops"
LEDGER_SCHEMA = "novel-style-forge/run-record@1"
HANDOFF_SCHEMA = "novel-style-forge/handoff@1"
LOCK_SCHEMA = "novel-style-forge/project-lock@1"
DEFAULT_STALE_LOCK_SECONDS = 24 * 3600
MAX_LOG_BYTES = 2_000_000


def now_bj() -> datetime:
    return datetime.now(TZ_BJ)


def now_iso() -> str:
    return now_bj().isoformat(timespec="seconds")


def safe_console(msg: Any = "") -> None:
    """Windows 控制台尽量稳定输出中文。"""
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    print(msg, flush=True)


def read_version() -> str:
    try:
        return (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    except Exception:
        return ""


def load_asset(name: str) -> Dict[str, Any]:
    p = ROOT / "assets" / name
    try:
        obj = json.loads(p.read_text(encoding="utf-8"))
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


def module_registry() -> Dict[str, Any]:
    return load_asset("module-registry.json")


def pipeline_defaults() -> Dict[str, Any]:
    return load_asset("pipeline-defaults.json")


def registry_modules() -> Dict[str, Dict[str, Any]]:
    reg = module_registry()
    return {str(m.get("id")): m for m in (reg.get("modules") or []) if isinstance(m, dict) and m.get("id")}


def resolve_deep_dive(target: str | Path) -> Path:
    """把项目目录 / deep-dive 目录统一解析为 deep-dive 目录。"""
    p = Path(target).expanduser()
    try:
        p = p.resolve()
    except Exception:
        pass
    if p.name == "deep-dive":
        return p
    # 约定：项目目录下的深拆目录就是 deep-dive/；不存在时也返回这个约定路径，便于新建
    return p / "deep-dive"


def resolve_project(target: str | Path) -> Tuple[Path, Path]:
    """返回 (project_dir, deep_dive_dir)。"""
    deep = resolve_deep_dive(target)
    project = deep.parent if deep.name == "deep-dive" else deep
    return project, deep


def ops_dir(deep: Path) -> Path:
    return deep / OPS_DIRNAME


def ledger_path(deep: Path) -> Path:
    return ops_dir(deep) / "execution-ledger.jsonl"


def lock_path(deep: Path) -> Path:
    return ops_dir(deep) / "locks" / "project.lock"


def state_path(deep: Path) -> Path:
    return ops_dir(deep) / "pipeline-state.json"


def runs_dir(deep: Path) -> Path:
    return ops_dir(deep) / "runs"


def handoff_dir(deep: Path) -> Path:
    return ops_dir(deep) / "handoff"


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".tmp.{os.getpid()}.{uuid.uuid4().hex[:6]}")
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
    finally:
        try:
            if tmp.exists():
                tmp.unlink()
        except Exception:
            pass


def atomic_write_json(path: Path, data: Any) -> None:
    atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def read_json(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def read_ledger(deep: Path) -> List[Dict[str, Any]]:
    p = ledger_path(deep)
    if not p.is_file():
        return []
    out: List[Dict[str, Any]] = []
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            if isinstance(obj, dict):
                out.append(obj)
        except Exception:
            continue
    return out


def latest_by_module(deep: Path) -> Dict[str, Dict[str, Any]]:
    latest: Dict[str, Dict[str, Any]] = {}
    for rec in read_ledger(deep):
        mid = str(rec.get("module") or "")
        if mid:
            latest[mid] = rec
    return latest


def append_record(deep: Path, record: Dict[str, Any]) -> Dict[str, Any]:
    rec = dict(record)
    rec.setdefault("schema", LEDGER_SCHEMA)
    rec.setdefault("id", uuid.uuid4().hex[:12])
    rec.setdefault("version", read_version())
    rec.setdefault("host", socket.gethostname())
    rec.setdefault("pid", os.getpid())
    p = ledger_path(deep)
    p.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(rec, ensure_ascii=False)
    with p.open("a", encoding="utf-8") as f:
        f.write(line + "\n")
        f.flush()
        try:
            os.fsync(f.fileno())
        except Exception:
            pass
    return rec


def file_fingerprint(path: str | Path) -> Dict[str, Any]:
    p = Path(path).expanduser()
    try:
        p = p.resolve()
    except Exception:
        pass
    info: Dict[str, Any] = {"path": str(p), "exists": p.exists()}
    try:
        if p.is_file():
            st = p.stat()
            info.update({
                "size": st.st_size,
                "mtime_ns": st.st_mtime_ns,
                "mtime": datetime.fromtimestamp(st.st_mtime, TZ_BJ).isoformat(timespec="seconds"),
            })
    except Exception:
        pass
    return info


def output_info(path: Path, deep: Path) -> Dict[str, Any]:
    try:
        rel = str(path.relative_to(deep))
    except Exception:
        rel = str(path)
    info: Dict[str, Any] = {"path": rel, "exists": path.is_file(), "abs": str(path)}
    try:
        if path.is_file():
            st = path.stat()
            info.update({"size": st.st_size, "mtime_ns": st.st_mtime_ns})
    except Exception:
        pass
    return info


def expected_outputs(deep: Path, module: str) -> List[Dict[str, Any]]:
    """根据 module-registry 与 pipeline-defaults 列出模块期望产物。

    pipeline-defaults 中某模块可声明 `output_override`（相对 deep-dive 的路径列表），
    用于“模块只完成阶段产物、正式报告需人工/后续构建”的场景（例如 enemies scan
    只产 candidates.json，iq-report 需 aggregate 之后才有）。
    """
    out: List[Dict[str, Any]] = []
    m = registry_modules().get(module, {})
    defaults = pipeline_defaults().get("modules", {}).get(module, {})
    override = defaults.get("output_override")
    if isinstance(override, list) and override:
        for rel in override:
            out.append(output_info((deep / str(rel)).resolve(), deep))
    else:
        for key in ("json", "html"):
            rel = str(m.get(key) or "").strip()
            if rel:
                out.append(output_info((deep / rel).resolve(), deep))
    for rel in defaults.get("extra_outputs") or []:
        out.append(output_info((deep / str(rel)).resolve(), deep))
    # 去重
    seen = set()
    uniq = []
    for item in out:
        if item["path"] in seen:
            continue
        seen.add(item["path"])
        uniq.append(item)
    return uniq


def append_log(deep: Path, run_id: str, module: str, text: str, max_bytes: int = MAX_LOG_BYTES) -> Path:
    p = runs_dir(deep) / run_id / f"{module}.log"
    p.parent.mkdir(parents=True, exist_ok=True)
    stamp = now_iso()
    payload = f"[{stamp}] {text.rstrip()}\n"
    data = payload.encode("utf-8", errors="replace")
    try:
        if p.exists() and p.stat().st_size + len(data) > max_bytes:
            with p.open("a", encoding="utf-8") as f:
                f.write(f"[{stamp}] ... 日志超过 {max_bytes} 字节，后续内容已截断；完整输出见终端或重新运行。\n")
            return p
        with p.open("a", encoding="utf-8") as f:
            f.write(payload)
    except Exception:
        pass
    return p


class ProjectLocked(RuntimeError):
    def __init__(self, message: str, holder: Optional[Dict[str, Any]] = None):
        super().__init__(message)
        self.holder = holder or {}


class ProjectLock:
    """项目级互斥锁：O_CREAT|O_EXCL 建锁，元数据带 pid/owner/token；死进程锁可自动回收。"""

    def __init__(
        self,
        deep: Path,
        owner: str = "",
        module: str = "",
        run_id: str = "",
        timeout: float = 0,
        stale_seconds: int = DEFAULT_STALE_LOCK_SECONDS,
    ):
        self.deep = deep
        self.owner = owner or os.environ.get("USERNAME") or os.environ.get("USER") or "local"
        self.module = module
        self.run_id = run_id
        self.timeout = timeout
        self.stale_seconds = stale_seconds
        self.path = lock_path(deep)
        self.token = uuid.uuid4().hex
        self._locked = False

    def status(self) -> Dict[str, Any]:
        if not self.path.is_file():
            return {"locked": False, "path": str(self.path)}
        holder = read_json(self.path, {}) or {}
        info = {
            "locked": True,
            "path": str(self.path),
            "holder": holder,
            "pid_alive": _pid_alive(holder.get("pid"), holder.get("host")),
            "age_seconds": _age_seconds(self.path),
        }
        info["stale"] = _is_stale_lock(holder, self.path, self.stale_seconds)
        return info

    def acquire(self) -> "ProjectLock":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        deadline = time.time() + max(0.0, self.timeout)
        while True:
            try:
                fd = os.open(str(self.path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
                meta = {
                    "schema": LOCK_SCHEMA,
                    "token": self.token,
                    "pid": os.getpid(),
                    "host": socket.gethostname(),
                    "owner": self.owner,
                    "module": self.module,
                    "run_id": self.run_id,
                    "acquired_at": now_iso(),
                    "updated_at": now_iso(),
                }
                try:
                    os.write(fd, json.dumps(meta, ensure_ascii=False).encode("utf-8"))
                    os.fsync(fd)
                finally:
                    os.close(fd)
                self._locked = True
                return self
            except FileExistsError:
                holder = read_json(self.path, {}) or {}
                if _is_stale_lock(holder, self.path, self.stale_seconds):
                    try:
                        self.path.unlink()
                        continue
                    except Exception:
                        pass
                if time.time() >= deadline:
                    pid = holder.get("pid")
                    mod = holder.get("module") or "未知模块"
                    since = holder.get("acquired_at") or "未知时间"
                    raise ProjectLocked(
                        f"项目正在被其他任务占用（pid={pid}, 模块={mod}, 开始={since}），请等待结束；"
                        f"确认是残留锁可运行 run_ledger.py lock clear \"{self.deep}\" --force",
                        holder,
                    )
                time.sleep(0.5)

    def refresh(self) -> None:
        if not self._locked:
            return
        holder = read_json(self.path, {}) or {}
        if holder.get("token") == self.token:
            holder["updated_at"] = now_iso()
            atomic_write_json(self.path, holder)

    def release(self) -> None:
        if not self._locked:
            return
        holder = read_json(self.path, {}) or {}
        if holder.get("token") == self.token:
            try:
                self.path.unlink()
            except Exception:
                pass
        self._locked = False

    def __enter__(self) -> "ProjectLock":
        return self.acquire()

    def __exit__(self, exc_type, exc, tb) -> None:
        self.release()


def clear_lock(deep: Path, force: bool = False) -> Dict[str, Any]:
    p = lock_path(deep)
    if not p.is_file():
        return {"cleared": False, "reason": "unlocked"}
    holder = read_json(p, {}) or {}
    if not force and not _is_stale_lock(holder, p, DEFAULT_STALE_LOCK_SECONDS):
        return {"cleared": False, "reason": "live_or_not_stale", "holder": holder}
    try:
        p.unlink()
        return {"cleared": True, "holder": holder}
    except Exception as e:
        return {"cleared": False, "reason": str(e), "holder": holder}


@contextmanager
def optional_lock(deep: Path, module: str = "", run_id: str = "", enabled: bool = True) -> Iterator[Optional[ProjectLock]]:
    """未持有锁时加锁；流水线子进程通过 NSF_LOCK_HELD=1 跳过嵌套加锁。"""
    if not enabled or os.environ.get("NSF_LOCK_HELD") == "1":
        yield None
        return
    lock = ProjectLock(deep, module=module, run_id=run_id or f"lock-{int(time.time())}")
    lock.acquire()
    try:
        yield lock
    finally:
        lock.release()


def _age_seconds(path: Path) -> float:
    try:
        return max(0.0, time.time() - path.stat().st_mtime)
    except Exception:
        return 0.0


def _pid_alive(pid: Any, host: Any) -> bool:
    try:
        pid_i = int(pid)
    except Exception:
        return False
    if not host or str(host) != socket.gethostname():
        return True  # 跨机器无法探测，默认视为活跃，避免误删
    if pid_i <= 0:
        return False
    if os.name == "nt":
        try:
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            kernel32 = ctypes.windll.kernel32
            handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid_i)
            if not handle:
                return False
            try:
                exit_code = ctypes.c_ulong()
                if kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                    return int(exit_code.value) == 259  # STILL_ACTIVE
                return True
            finally:
                kernel32.CloseHandle(handle)
        except Exception:
            return True
    try:
        os.kill(pid_i, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except Exception:
        return True


def _is_stale_lock(holder: Dict[str, Any], path: Path, stale_seconds: int) -> bool:
    if not path.is_file():
        return False
    age = _age_seconds(path)
    if holder.get("host") and str(holder.get("host")) == socket.gethostname():
        pid = holder.get("pid")
        if pid is not None and not _pid_alive(pid, holder.get("host")):
            return True
    if age > max(1, int(stale_seconds)):
        return True
    return False


def handoff_paths(deep: Path, module: str) -> Tuple[Path, Path]:
    d = handoff_dir(deep)
    return d / f"{module}.json", d / f"{module}.md"


def write_handoff(
    deep: Path,
    module: str,
    status: str,
    error: str = "",
    rerun_cmd: str = "",
    source: str = "",
    run_id: str = "",
    retry_count: int = 0,
    acceptance: Optional[List[str]] = None,
    extra: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    reg = registry_modules().get(module, {})
    outputs = expected_outputs(deep, module)
    acceptance = acceptance or [
        "重跑命令退出码为 0",
        "期望的 JSON/HTML 产物存在、非空且 JSON 可解析",
        "再次运行 pipeline.py resume / ops_audit.py audit，不再出现 failed/blocked 或 OUTPUT_MISSING",
    ]
    card: Dict[str, Any] = {
        "schema": HANDOFF_SCHEMA,
        "created_at": now_iso(),
        "module": module,
        "module_name": reg.get("name") or module,
        "status": status,
        "error": (error or "")[:1200],
        "run_id": run_id,
        "retry_count": retry_count,
        "source": source,
        "deep_dive": str(deep),
        "rerun_cmd": rerun_cmd,
        "expected_outputs": outputs,
        "acceptance": acceptance,
        "handoff_for_next_executor": "读取本卡，先复现 rerun_cmd；成功后运行 `python -X utf8 scripts/ops_audit.py audit <项目> --strict` 验收，再继续下游模块。",
    }
    if extra:
        card.update(extra)
    jp, mp = handoff_paths(deep, module)
    atomic_write_json(jp, card)
    lines = [
        f"# 交接卡 · {card['module_name']}（{module}）",
        "",
        f"- 生成时间：{card['created_at']}",
        f"- 状态：**{status}**",
        f"- 运行 ID：`{run_id or '—'}`",
        f"- 重试次数：{retry_count}",
        f"- 源文件：`{source or '—'}`",
        f"- deep-dive：`{deep}`",
        "",
        "## 上次错误",
        "",
        "```text",
        (error or "（无错误文本）").strip(),
        "```",
        "",
        "## 下次执行命令",
        "",
        "```bash",
        rerun_cmd or "# 无命令记录",
        "```",
        "",
        "## 期望产物",
        "",
    ]
    for o in outputs:
        mark = "✅" if o.get("exists") else "❌"
        size = o.get("size", 0) if o.get("exists") else 0
        lines.append(f"- {mark} `{o.get('path')}`（{size} bytes）")
    lines += ["", "## 验收标准", ""]
    for i, a in enumerate(acceptance, 1):
        lines.append(f"{i}. {a}")
    lines += [
        "",
        "## 交接说明",
        "",
        card["handoff_for_next_executor"],
        "",
    ]
    atomic_write_text(mp, "\n".join(lines))
    return card


def list_handoffs(deep: Path) -> List[Dict[str, Any]]:
    d = handoff_dir(deep)
    if not d.is_dir():
        return []
    out = []
    for p in sorted(d.glob("*.json")):
        obj = read_json(p, {}) or {}
        if isinstance(obj, dict):
            obj["_path"] = str(p)
            out.append(obj)
    return out


def clear_handoff(deep: Path, module: str) -> bool:
    jp, mp = handoff_paths(deep, module)
    removed = False
    for p in (jp, mp):
        try:
            if p.exists():
                p.unlink()
                removed = True
        except Exception:
            pass
    return removed


def cmd_lock(args: argparse.Namespace) -> int:
    deep = resolve_deep_dive(args.target)
    if args.lock_cmd == "status":
        info = ProjectLock(deep).status()
        if args.json:
            safe_console(json.dumps(info, ensure_ascii=False, indent=2))
        elif info.get("locked"):
            h = info.get("holder") or {}
            safe_console(
                f"项目已加锁：pid={h.get('pid')} 模块={h.get('module') or '—'} "
                f"开始={h.get('acquired_at') or '—'} 存活={info.get('pid_alive')} 过期={info.get('stale')}"
            )
        else:
            safe_console("项目未加锁")
        return 0
    if args.lock_cmd == "acquire":
        try:
            lk = ProjectLock(deep, module=args.module or "manual", run_id=args.run_id or "")
            lk.acquire()
            safe_console(f"已加锁：{lk.path}")
            return 0
        except ProjectLocked as e:
            safe_console(f"加锁失败：{e}")
            return 1
    if args.lock_cmd in ("release", "clear"):
        res = clear_lock(deep, force=bool(getattr(args, "force", False)))
        if args.json:
            safe_console(json.dumps(res, ensure_ascii=False, indent=2))
        elif res.get("cleared"):
            safe_console("已释放项目锁")
        else:
            safe_console(f"未释放：{res.get('reason')}（若确认是残留锁请加 --force）")
        return 0 if res.get("cleared") or res.get("reason") == "unlocked" else 1
    return 2


def cmd_ledger(args: argparse.Namespace) -> int:
    deep = resolve_deep_dive(args.target)
    recs = read_ledger(deep)
    if args.module:
        recs = [r for r in recs if r.get("module") == args.module]
    if args.ledger_cmd == "tail":
        recs = recs[-max(1, int(args.limit)):]
    if args.json:
        safe_console(json.dumps(recs, ensure_ascii=False, indent=2))
        return 0
    if not recs:
        safe_console("账本为空：尚未运行任何被记录的模块")
        return 0
    for r in recs:
        outs = r.get("outputs") or []
        ok_outs = sum(1 for o in outs if o.get("exists"))
        safe_console(
            f"{r.get('finished_at') or r.get('started_at') or '—'} | {r.get('module')} | "
            f"{r.get('status')} | exit={r.get('exit_code')} | {r.get('duration_ms', 0)}ms | "
            f"产物 {ok_outs}/{len(outs)} | run={r.get('run_id') or '—'}"
            + (f" | {r.get('error')}" if r.get("error") else "")
        )
    return 0


def cmd_handoff(args: argparse.Namespace) -> int:
    deep = resolve_deep_dive(args.target)
    if args.handoff_cmd == "list":
        cards = list_handoffs(deep)
        if args.json:
            safe_console(json.dumps(cards, ensure_ascii=False, indent=2))
        elif not cards:
            safe_console("没有待处理的交接卡")
        else:
            for c in cards:
                safe_console(f"{c.get('module')} | {c.get('status')} | {c.get('created_at')} | {c.get('error')}")
        return 0
    if args.handoff_cmd == "show":
        if not args.module:
            safe_console("请用 --module 指定模块")
            return 2
        jp, mp = handoff_paths(deep, args.module)
        if not jp.is_file():
            safe_console(f"未找到交接卡：{args.module}")
            return 1
        if args.json:
            safe_console(json.dumps(read_json(jp, {}), ensure_ascii=False, indent=2))
        else:
            safe_console(mp.read_text(encoding="utf-8"))
        return 0
    return 2


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="运行账本 / 项目锁 / 交接卡")
    sub = p.add_subparsers(dest="command", required=True)

    pl = sub.add_parser("lock", help="项目锁：status / acquire / release / clear")
    lsub = pl.add_subparsers(dest="lock_cmd", required=True)
    for name in ("status", "acquire", "release", "clear"):
        x = lsub.add_parser(name)
        x.add_argument("target", help="项目目录或 deep-dive 目录")
        x.add_argument("--json", action="store_true")
        x.add_argument("--module", default="")
        x.add_argument("--run-id", default="")
        if name in ("release", "clear"):
            x.add_argument("--force", action="store_true", help="强制清除锁（确认残留时使用）")
    pl.set_defaults(func=cmd_lock)

    lg = sub.add_parser("ledger", help="运行账本：tail / latest")
    gsub = lg.add_subparsers(dest="ledger_cmd", required=True)
    for name in ("tail", "latest"):
        x = gsub.add_parser(name)
        x.add_argument("target", help="项目目录或 deep-dive 目录")
        x.add_argument("--module", default="")
        x.add_argument("--limit", type=int, default=20)
        x.add_argument("--json", action="store_true")
    lg.set_defaults(func=cmd_ledger)

    ph = sub.add_parser("handoff", help="交接卡：list / show")
    hsub = ph.add_subparsers(dest="handoff_cmd", required=True)
    for name in ("list", "show"):
        x = hsub.add_parser(name)
        x.add_argument("target", help="项目目录或 deep-dive 目录")
        x.add_argument("--module", default="")
        x.add_argument("--json", action="store_true")
    ph.set_defaults(func=cmd_handoff)
    return p


def main(argv: Optional[Iterable[str]] = None) -> int:
    args = build_parser().parse_args(list(argv) if argv is not None else None)
    try:
        return int(args.func(args) or 0)
    except Exception as e:
        safe_console(f"错误：{type(e).__name__}: {e}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
