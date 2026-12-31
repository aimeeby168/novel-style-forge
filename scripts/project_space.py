#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""project_space.py — 按小说名创建统一拆解项目文件夹 + 导航链接自检（v3.6）

解决的问题：
  1. 安装 Skill 后用户只说“拆解《某本小说》”时，没有统一的项目根目录，容易把
     book-map / deep-dive 散落到 Skill 目录、当前目录或小说旁边，导致 HTML 之间的
     相对链接（../index.html 等）找不到目标。
  2. deep-dive/index.html 中尚未生成的模块卡片仍然是可点击链接，点了会 404。

统一约定：
  <拆解输出根>/<小说名>/
  ├── project.json            # 项目元信息（书名、源文件、创建时间）
  ├── index.html              # 项目根入口，自动跳到 deep-dive/index.html
  ├── book-map/               # L0 全书测绘
  └── deep-dive/              # 所有深拆与报告；index.html 为项目总览

用法：
  python -X utf8 scripts/project_space.py init "<小说.txt 或章节目录>" [--name 书名] [--root 输出根]
  python -X utf8 scripts/project_space.py adopt "<已有项目目录>" --source "<小说>" [--name 书名]
  python -X utf8 scripts/project_space.py check "<项目目录或deep-dive>" [--strict] [--fix-links]
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import unquote
import config_loader as cfg

VERSION = "3.11.0"
SCHEMA_VERSION = "1.0"
TZ = timezone(timedelta(hours=8))

# Windows / macOS / Linux 都尽量安全的文件名非法字符
_BAD_NAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_TRAILING_AUTHOR = re.compile(r"\s*[-—_]\s*[^-—_]{1,24}$")
_TRAILING_TAG = re.compile(r"\s*(?:[（(\[【]\s*(?:完结|全本|精校|校对|完本|TXT|txt)\s*[）)\]】])\s*$")


def _now() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")


def safe_project_name(raw: str) -> str:
    """把书名/文件名清洗成跨平台可用的文件夹名。"""
    s = (raw or "").strip().strip("《》\"'“”")
    # 去常见后缀：- 作者 / _完结 / (全本)
    s = _TRAILING_TAG.sub("", s).strip()
    s = _TRAILING_AUTHOR.sub("", s).strip()
    s = _TRAILING_TAG.sub("", s).strip()
    s = _BAD_NAME.sub("_", s)
    s = re.sub(r"\s+", " ", s).strip(" .")
    s = s[:80].rstrip(" .")
    return s or "未命名拆解"


def derive_name(source: Path) -> str:
    p = Path(source)
    return safe_project_name(p.stem if p.is_file() else p.name)


def _resolve_source(source: str) -> Path:
    p = Path(source).expanduser()
    if not p.exists():
        raise FileNotFoundError(f"找不到小说源文件或目录：{p}")
    return p.resolve()


def default_root(source: Path, explicit: str = "") -> Path:
    """拆解输出根目录：--root > 环境变量 > 源文件所在目录/小说拆解。"""
    if explicit:
        return Path(explicit).expanduser().resolve()
    env = os.environ.get("NOVEL_FORGE_PROJECTS_ROOT", "").strip()
    if env:
        return Path(env).expanduser().resolve()
    base = source if source.is_dir() else source.parent
    return (base / "小说拆解").resolve()


def _read_json(path: Path) -> Dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _write_project_meta(project_dir: Path, name: str, source: Path, created_at: str = "") -> Path:
    meta_path = project_dir / "project.json"
    old = _read_json(meta_path) if meta_path.exists() else {}
    meta = {
        "schema_version": SCHEMA_VERSION,
        "project_type": "novel-analysis",
        "name": name,
        "source": str(source),
        "created_at": created_at or old.get("created_at") or _now(),
        "updated_at": _now(),
        "generator": f"novel-style-forge v{VERSION}",
        "paths": {
            "book_map": "book-map",
            "deep_dive": "deep-dive",
            "entry": "index.html",
            "dashboard": "deep-dive/index.html",
        },
    }
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta_path


def _root_redirect_html(name: str, source: Path) -> str:
    esc = html.escape
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="refresh" content="0; url=deep-dive/index.html">
<title>{esc(name)} · 拆解项目入口</title>
<style>
body{{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:#fbf8f1;color:#1f2933;font-family:"Noto Sans SC","Microsoft YaHei",system-ui,sans-serif}}
.box{{max-width:640px;margin:24px;padding:28px 30px;background:#fffdf8;border:1px solid #d9d2c3;border-radius:14px;box-shadow:0 10px 28px rgba(60,40,20,.08)}}
h1{{margin:0 0 8px;font-size:22px}}p{{line-height:1.75;color:#4b5563}}a{{color:#7c4a2d;font-weight:700}}
code{{background:#f3eee3;padding:2px 6px;border-radius:5px}}
</style></head><body><div class="box">
<h1>📚 《{esc(name)}》拆解项目</h1>
<p>正在进入项目总览：<a href="deep-dive/index.html">打开 deep-dive/index.html</a></p>
<p style="color:#6b7280;font-size:13px">源文件：<code>{esc(str(source))}</code><br>若没有自动跳转，请点击上面的链接。</p>
</div></body></html>
"""


def _placeholder_dashboard_html(name: str, source: Path) -> str:
    esc = html.escape
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>拆解项目总览 · {esc(name)}</title>
<style>
body{{margin:0;background:#fbf8f1;color:#1f2933;font-family:"Noto Sans SC","Microsoft YaHei",system-ui,sans-serif;line-height:1.7}}
.wrap{{max-width:860px;margin:0 auto;padding:30px 18px 60px}}
.box{{background:#fffdf8;border:1px solid #d9d2c3;border-radius:14px;padding:24px 26px}}
h1{{margin:0 0 8px;font-size:24px}}p{{color:#4b5563}}code{{background:#f3eee3;padding:2px 6px;border-radius:5px}}
a{{color:#7c4a2d;font-weight:700}} li{{margin:6px 0}}
</style></head><body><div class="wrap"><div class="box">
<h1>📚 《{esc(name)}》拆解项目总览</h1>
<p>项目文件夹已就绪，尚未生成或尚未汇总分析报告。</p>
<p>源文件：<code>{esc(str(source))}</code></p>
<ol>
<li>先跑全书测绘 <code>book_scan.py scan</code>，输出到 <code>book-map/</code>。</li>
<li>再跑 <code>deep_dive.py</code> 各模块，输出统一到 <code>deep-dive/</code>（performance 模块输出到 <code>deep-dive/characters/</code>）。</li>
<li>跑 <code>deep_dive.py index</code>，本页会刷新为真正的项目总览，自动列出所有已生成模块。</li>
</ol>
<p>说明：本页未生成的模块不会显示为可点击链接，避免点到不存在的文件。</p>
</div></div></body></html>
"""


def _ensure_project_files(project_dir: Path, name: str, source: Path, created_at: str = "") -> None:
    project_dir.mkdir(parents=True, exist_ok=True)
    (project_dir / "book-map").mkdir(exist_ok=True)
    deep = project_dir / "deep-dive"
    deep.mkdir(exist_ok=True)
    _write_project_meta(project_dir, name, source, created_at)
    root_index = project_dir / "index.html"
    if not root_index.exists():
        root_index.write_text(_root_redirect_html(name, source), encoding="utf-8")
    dash = deep / "index.html"
    if not dash.exists():
        dash.write_text(_placeholder_dashboard_html(name, source), encoding="utf-8")


def _load_project_meta(project_dir: Path) -> Dict[str, Any]:
    return _read_json(project_dir / "project.json")


def create_project(source_arg: str, name_arg: str = "", root_arg: str = "") -> Dict[str, Any]:
    source = _resolve_source(source_arg)
    name = safe_project_name(name_arg) if name_arg.strip() else derive_name(source)
    root = default_root(source, root_arg)
    root.mkdir(parents=True, exist_ok=True)

    # 同名目录：同源项目复用；不同源/非项目目录自动加 -2/-3
    chosen: Optional[Path] = None
    chosen_meta: Dict[str, Any] = {}
    for i in range(1, 100):
        cand = root / (name if i == 1 else f"{name}-{i}")
        if not cand.exists():
            chosen = cand
            break
        meta = _load_project_meta(cand)
        same_source = False
        if meta.get("source"):
            try:
                same_source = Path(str(meta["source"])).expanduser().resolve() == source
            except Exception:
                same_source = False
        if same_source and (cand / "deep-dive").exists():
            chosen = cand
            chosen_meta = meta
            break
    if chosen is None:
        raise RuntimeError(f"同名项目目录超过 99 个，请手动指定 --name：{root / name}")

    reused = bool(chosen_meta)
    _ensure_project_files(chosen, chosen.name, source, chosen_meta.get("created_at", ""))

    return {
        "ok": True,
        "reused": reused,
        "name": chosen.name,
        "source": str(source),
        "project_dir": str(chosen),
        "book_map_dir": str(chosen / "book-map"),
        "deep_dive_dir": str(chosen / "deep-dive"),
        "entry": str(chosen / "index.html"),
        "dashboard": str(chosen / "deep-dive" / "index.html"),
        "note": "performance 模块的 --out 用 deep-dive/characters；其余深拆模块 --out 用 deep-dive。",
    }


def adopt_project(project_dir_arg: str, source_arg: str, name_arg: str = "") -> Dict[str, Any]:
    project_dir = Path(project_dir_arg).expanduser().resolve()
    if not project_dir.exists():
        raise FileNotFoundError(f"找不到已有项目目录：{project_dir}")
    source = _resolve_source(source_arg)
    old = _load_project_meta(project_dir)
    raw_name = name_arg.strip() or old.get("name") or re.sub(r"^试点[-_]?", "", project_dir.name)
    name = safe_project_name(raw_name)
    _ensure_project_files(project_dir, name, source, old.get("created_at", ""))
    return {
        "ok": True,
        "adopted": True,
        "name": name,
        "source": str(source),
        "project_dir": str(project_dir),
        "book_map_dir": str(project_dir / "book-map"),
        "deep_dive_dir": str(project_dir / "deep-dive"),
        "entry": str(project_dir / "index.html"),
        "dashboard": str(project_dir / "deep-dive" / "index.html"),
    }


# ------------------------- 导航链接自检 -------------------------

_HREF_RE = re.compile(r'<a\b([^>]*?)\bhref=(["\'])([^"\']+)\2([^>]*)>(.*?)</a>', re.S | re.I)
_ANCHOR_RE = re.compile(r'<a\b([^>]*)>(.*?)</a>', re.S | re.I)
_HREF_ATTR_RE = re.compile(r'\bhref\s*=\s*(["\'])(.*?)\1', re.S | re.I)
_TARGET_ATTR_RE = re.compile(r'\bdata-target\s*=\s*(["\'])(.*?)\1', re.S | re.I)
_TITLE_ATTR_RE = re.compile(r'\btitle\s*=\s*(["\'])(.*?)\1', re.S | re.I)
_PENDING_TITLE = "该模块尚未生成，点击回项目总览"


def _is_external(href: str) -> bool:
    h = href.strip().lower()
    return h.startswith(("http://", "https://", "mailto:", "tel:", "#", "javascript:", "data:"))


def _target_for(html_file: Path, href: str) -> Path:
    raw = unquote(href.split("#", 1)[0].split("?", 1)[0])
    return (html_file.parent / raw).resolve()


def scan_links(root_arg: str) -> Dict[str, Any]:
    root = Path(root_arg).expanduser().resolve()
    if root.name == "deep-dive" and root.is_dir():
        project_dir = root.parent
        deep = root
    else:
        project_dir = root
        deep = root / "deep-dive"
    problems: List[Dict[str, str]] = []
    html_count = 0
    pending_links = 0
    inbound: Dict[str, set] = {}
    pages: List[str] = []
    deep_res = deep.resolve()
    if deep.is_dir():
        for p in sorted(deep.rglob("*.html")):
            rel_p = p.relative_to(deep).as_posix()
            # 运行审计页/自动确认页/一致性审计页是运维产物（audit/、_forge/、consistency/），不属于模块知识页；
            # 它们由 pipeline/audit/auto_confirm/consistency 命令直接产出，不计入孤儿页与模块导航检查。
            if rel_p.startswith("audit/") or rel_p.startswith("_forge/") or rel_p.startswith("consistency/"):
                continue
            html_count += 1
            pages.append(rel_p)
            try:
                text = p.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue

            def _mark(tgt_path: Path) -> None:
                try:
                    rel_t = tgt_path.resolve().relative_to(deep_res).as_posix()
                except Exception:
                    return
                if rel_t != rel_p:
                    inbound.setdefault(rel_t, set()).add(rel_p)

            for m in _HREF_RE.finditer(text):
                href = m.group(3)
                if _is_external(href):
                    continue
                target = _target_for(p, href)
                if not target.exists():
                    problems.append({
                        "file": rel_p,
                        "href": href,
                        "target": str(target),
                    })
                else:
                    _mark(target)
            for m in _TARGET_ATTR_RE.finditer(text):
                tgt = m.group(2)
                if not _is_external(tgt):
                    tp = _target_for(p, tgt)
                    if not tp.exists():
                        pending_links += 1
                    else:
                        _mark(tp)
    orphan_pages = [rel for rel in pages if rel != "index.html" and not inbound.get(rel)]
    return {
        "project_dir": str(project_dir),
        "deep_dive": str(deep),
        "html_count": html_count,
        "dead_links": problems,
        "orphan_pages": orphan_pages,
        "pending_module_links": pending_links,
        "has_meta": (project_dir / "project.json").is_file(),
        "has_root_entry": (project_dir / "index.html").is_file(),
        "has_dashboard": (deep / "index.html").is_file(),
        "has_book_map": (project_dir / "book-map" / "book-map.json").is_file(),
    }


def _strip_attr(attrs: str, name: str) -> str:
    return re.sub(rf'\s+\b{name}\s*=\s*(["\'])(.*?)\1', "", attrs, flags=re.S | re.I)


def guard_links(root_arg: str) -> Dict[str, Any]:
    """自动修复导航：目标不存在 -> href 改回项目总览并保留 data-target；目标后来生成 -> 恢复原链接。

    这样无论只跑了部分模块，所有导航点击都不会 404；补跑新模块后再执行一次即可恢复直链。
    """
    root = Path(root_arg).expanduser().resolve()
    deep = root if root.name == "deep-dive" and root.is_dir() else root / "deep-dive"
    if not deep.is_dir():
        return {"pending_files": 0, "restored_files": 0, "pending_links": 0}
    index_file = deep / "index.html"
    touched_pending = touched_restore = pending_count = 0
    for p in sorted(deep.rglob("*.html")):
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        rel_index = os.path.relpath(index_file, p.parent).replace("\\", "/")
        changed = [False]
        restored_any = [False]
        pending_any = [False]

        def repl(m: re.Match[str]) -> str:
            nonlocal pending_count
            attrs = m.group(1)
            body = m.group(2)
            hm = _HREF_ATTR_RE.search(attrs)
            if not hm:
                return m.group(0)
            href = hm.group(2)
            tm = _TARGET_ATTR_RE.search(attrs)
            target_href = tm.group(2) if tm else href
            if _is_external(target_href):
                return m.group(0)
            exists = _target_for(p, target_href).exists()
            if exists:
                if tm:
                    new = attrs
                    new = _HREF_ATTR_RE.sub(lambda h: f'href={hm.group(1)}{target_href}{hm.group(1)}', new, count=1)
                    new = _strip_attr(new, "data-target")
                    new = _strip_attr(new, "data-nsf-pending")
                    ti = _TITLE_ATTR_RE.search(new)
                    if ti and ti.group(2) == _PENDING_TITLE:
                        new = _strip_attr(new, "title")
                    changed[0] = True
                    restored_any[0] = True
                    return f"<a{new}>{body}</a>"
                return m.group(0)
            # 目标不存在
            pending_count += 1
            if tm:
                return m.group(0)
            esc_t = html.escape(target_href, quote=True)
            new = attrs
            new = _HREF_ATTR_RE.sub(lambda h: f'href={h.group(1)}{html.escape(rel_index, quote=True)}{h.group(1)}', new, count=1)
            new = new.rstrip() + f' data-target="{esc_t}" data-nsf-pending="1"'
            if not _TITLE_ATTR_RE.search(new):
                new += f' title="{html.escape(_PENDING_TITLE, quote=True)}"'
            changed[0] = True
            pending_any[0] = True
            return f"<a{new}>{body}</a>"

        new_text = _ANCHOR_RE.sub(repl, text)
        if changed[0]:
            p.write_text(new_text, encoding="utf-8")
            if pending_any[0]:
                touched_pending += 1
            if restored_any[0]:
                touched_restore += 1
    return {"pending_files": touched_pending, "restored_files": touched_restore, "pending_links": pending_count}


def ensure_nav_links(root_arg: str) -> Dict[str, int]:
    """给 deep-dive 下每个报告页补统一的底部导航（总览 + 注册表 nav_footer 模块），幂等。

    导航目标由 assets/module-registry.json 的 nav_footer 决定（当前为 coach/health），
    新增常驻入口只需改注册表。
    """
    root = Path(root_arg).expanduser().resolve()
    deep = root if root.name == "deep-dive" and root.is_dir() else root / "deep-dive"
    if not deep.is_dir():
        return {"injected": 0}
    index_p = (deep / "index.html").resolve()
    reg = cfg.module_registry()
    nav_ids = list(reg.get("nav_footer") or [])
    mods = {m.get("id"): m for m in (reg.get("modules") or [])}
    targets = []
    for mid in nav_ids:
        m = mods.get(mid) or {}
        if not m.get("html"):
            continue
        tp = (deep / m["html"]).resolve()
        if tp.exists():
            targets.append((f"{m.get('icon', '•')} {m.get('name', mid)}", tp))
    injected = 0
    for p in sorted(deep.rglob("*.html")):
        rel_p = p.relative_to(deep).as_posix()
        if rel_p == "index.html":
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        if 'data-nsf-cross="1"' in text:
            continue
        linked = set()
        for m in _HREF_RE.finditer(text):
            href = m.group(3)
            if not _is_external(href):
                linked.add(_target_for(p, href).resolve())
        need = [(label, tp) for label, tp in targets if tp not in linked]
        need_index = index_p.exists() and index_p not in linked
        if not need and not need_index:
            continue
        parts = []
        for label, tp in need:
            rel = os.path.relpath(tp, p.parent).replace("\\", "/")
            parts.append(f"<a href='{html.escape(rel, quote=True)}'>{html.escape(label)}</a>")
        if need_index:
            rel = os.path.relpath(index_p, p.parent).replace("\\", "/")
            parts.append(f"<a href='{html.escape(rel, quote=True)}'>🧭 项目总览</a>")
        if not parts:
            continue
        rel_idx = os.path.relpath(index_p, p.parent).replace("\\", "/")
        if index_p.exists():
            parts.append(f"<a href='{html.escape(rel_idx, quote=True)}'>↑ 返回项目总览</a>")
        nav = (
            f"<nav data-nsf-cross=\"1\" style=\"margin:24px auto 10px;max-width:1040px;padding:10px 14px;"
            f"border-top:1px dashed #d8d2c4;text-align:center;font:13px/1.9 system-ui,'Microsoft YaHei',sans-serif;color:#6b5a45\">"
            f"🧭 关联模块：{' · '.join(parts)}</nav>"
        )
        if "</body>" in text:
            text = text.replace("</body>", nav + "\n</body>", 1)
        else:
            text += nav
        p.write_text(text, encoding="utf-8")
        injected += 1
    return {"injected": injected}


def fix_dead_links(root_arg: str) -> Dict[str, Any]:
    """把指向不存在目标的 <a> 变成不可点击的 span，避免用户点到 404。"""
    root = Path(root_arg).expanduser().resolve()
    deep = root if root.name == "deep-dive" and root.is_dir() else root / "deep-dive"
    fixed = 0
    if deep.is_dir():
        for p in sorted(deep.rglob("*.html")):
            try:
                text = p.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue
            changed = [False]

            def repl(m: re.Match[str]) -> str:
                href = m.group(3)
                if _is_external(href):
                    return m.group(0)
                if _target_for(p, href).exists():
                    return m.group(0)
                changed[0] = True
                inner = m.group(5)
                return f'<span class="nav-off" title="该模块尚未生成或路径失效" style="opacity:.55;cursor:default">{inner}</span>'

            new_text = _HREF_RE.sub(repl, text)
            if changed[0]:
                p.write_text(new_text, encoding="utf-8")
                fixed += 1
    return {"fixed_files": fixed}


def cmd_init(args: Any) -> int:
    try:
        res = create_project(args.source, args.name, args.root)
    except PermissionError as e:
        print(f"错误：无法在目标目录创建项目：{e}；请用 --root 指定可写目录。")
        return 1
    if getattr(args, "json", False):
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    print(f"拆解项目{'已复用' if res['reused'] else '已创建'}：{res['project_dir']}")
    print(f"书名：{res['name']}")
    print(f"源文件：{res['source']}")
    print(f"book-map 目录：{res['book_map_dir']}")
    print(f"deep-dive 目录：{res['deep_dive_dir']}")
    print(f"项目入口：{res['entry']}  →  {res['dashboard']}")
    print("后续统一路径：")
    print(f'  book_scan.py scan "<源>" --out "{res["book_map_dir"]}" ...')
    print(f'  deep_dive.py <模块> ... --out "{res["deep_dive_dir"]}"')
    print(f'  deep_dive.py performance scan ... --out "{res["deep_dive_dir"]}\\characters"')
    print(f'  deep_dive.py index "{res["deep_dive_dir"]}"')
    return 0


def cmd_adopt(args: Any) -> int:
    try:
        res = adopt_project(args.project, args.source, args.name)
    except Exception as e:
        print(f"错误：{type(e).__name__}: {e}")
        return 1
    if getattr(args, "json", False):
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    print(f"已接管为规范拆解项目：{res['project_dir']}")
    print(f"项目入口：{res['entry']}  →  {res['dashboard']}")
    return 0


def cmd_check(args: Any) -> int:
    rep = scan_links(args.project)
    fixed = {"fixed_files": 0}
    if getattr(args, "fix_links", False) and rep["dead_links"]:
        fixed = fix_dead_links(args.project)
        rep = scan_links(args.project)
    if getattr(args, "json", False):
        print(json.dumps({"check": rep, "fix": fixed}, ensure_ascii=False, indent=2))
    else:
        print(f"项目目录：{rep['project_dir']}")
        print(f"HTML 文件：{rep['html_count']} ｜ 失效链接：{len(rep['dead_links'])} ｜ 孤儿页面：{len(rep.get('orphan_pages') or [])}")
        if not rep["has_meta"]:
            print("提示：缺少 project.json（可用 project adopt 补齐）")
        if not rep["has_root_entry"]:
            print("提示：缺少项目根入口 index.html（可用 project adopt 补齐）")
        if not rep["has_dashboard"]:
            print("提示：缺少 deep-dive/index.html（先运行 deep_dive.py index）")
        if not rep["has_book_map"]:
            print("提示：尚未生成 book-map/book-map.json（先运行 book_scan.py scan）")
        for item in rep["dead_links"][:30]:
            print(f"  [失效] {item['file']} -> {item['href']}")
        if len(rep["dead_links"]) > 30:
            print(f"  … 其余 {len(rep['dead_links']) - 30} 条省略")
        for item in (rep.get("orphan_pages") or [])[:30]:
            print(f"  [孤儿] {item}（没有任何页面链接到它；请从总入口或父报告补链）")
        if len(rep.get("orphan_pages") or []) > 30:
            print(f"  … 其余 {len(rep['orphan_pages']) - 30} 个孤儿页省略")
        if fixed.get("fixed_files"):
            print(f"已把失效链接改为不可点击文本：{fixed['fixed_files']} 个 HTML")
    if getattr(args, "strict", False) and (rep["dead_links"] or rep.get("orphan_pages")):
        return 2
    return 0


def add_project_subparser(sub: argparse._SubParsersAction) -> None:
    p = sub.add_parser("project", help="按小说名创建统一拆解项目文件夹（book-map/deep-dive 全放其下）与导航自检")
    sp = p.add_subparsers(dest="project_command", required=True)

    pi = sp.add_parser("init", help="按小说名新建（或复用）统一项目文件夹")
    pi.add_argument("source", help="小说文件或章节目录")
    pi.add_argument("--name", default="", help="书名（默认取文件名，自动去作者后缀）")
    pi.add_argument("--root", default="", help="拆解输出根目录（默认：源文件同级/小说拆解，或环境变量 NOVEL_FORGE_PROJECTS_ROOT）")
    pi.add_argument("--json", action="store_true", help="输出 JSON（便于 Agent 解析路径）")
    pi.set_defaults(func=cmd_init)

    pa = sp.add_parser("adopt", help="把已有项目目录接管为规范结构（补 project.json 与入口页，不移动内部文件）")
    pa.add_argument("project", help="已有项目目录（内含 book-map/、deep-dive/）")
    pa.add_argument("--source", required=True, help="该项目对应的小说文件或章节目录")
    pa.add_argument("--name", default="", help="书名（默认取目录名，去掉“试点-”前缀）")
    pa.add_argument("--json", action="store_true", help="输出 JSON")
    pa.set_defaults(func=cmd_adopt)

    pc = sp.add_parser("check", help="检查项目结构、失效链接与孤儿页面；--strict 有问题返回 2")
    pc.add_argument("project", help="项目目录或 deep-dive 目录")
    pc.add_argument("--strict", action="store_true", help="存在失效链接或孤儿页面时返回 2")
    pc.add_argument("--fix-links", action="store_true", help="把失效链接改为不可点击文本（会改写 HTML）")
    pc.add_argument("--json", action="store_true", help="输出 JSON")
    pc.set_defaults(func=cmd_check)


def dispatch_project(args: Any) -> int:
    return int(args.func(args) or 0)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="project_space", description="按小说名创建统一拆解项目文件夹 + 导航链接自检")
    sub = ap.add_subparsers(dest="command", required=True)
    add_project_subparser(sub)
    args = ap.parse_args(argv)
    try:
        return dispatch_project(args)
    except Exception as e:  # noqa: BLE001
        print(f"错误：{type(e).__name__}: {e}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())