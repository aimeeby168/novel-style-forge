#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
chapter_commit.py — 长篇工程 2.0

子命令：
  status    生成/刷新 status.md、伏笔矩阵、情感弧线
  commit    提交一章：校验门禁 → 快照 → 应用 patch → 写回 roles/continuity → 生成 status/矩阵
  rollback  回滚某章最近一次提交（恢复 roles.json / continuity.json 快照）
  backup    备份任意文件到 .forge/backups/<时间戳>/
  restore   按 backup_id 恢复备份
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import style_forge as sf

try:
    import ledger as ledger_mod
except Exception:  # pragma: no cover
    ledger_mod = None

try:
    import economy_check as economy_mod
except Exception:  # pragma: no cover
    economy_mod = None

COMMIT_ROOT = ".forge/commits"
BACKUP_ROOT = ".forge/backups"
SNAPSHOT_FILES = (
    "roles/roles.json", "world/continuity.json", "world/terminology.json", "world/ledger.json",
    "world/retention-ledger.json", "world/retention-profile.json",
    "world/prices.json", "world/economy-journal.jsonl", "world/economy-balances.json",
    "world/foreshadowing-matrix.md", "world/emotional-arcs.md", "status.md",
)


def _load(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        data = sf.load_json(path)
        return data if data is not None else default
    except Exception:
        return default


def _snapshot_id(chapter: int) -> str:
    return f"{sf.datetime.now(sf.BEIJING).strftime('%Y%m%d-%H%M%S')}-ch{chapter:03d}"


def ensure_continuity(cont: Dict[str, Any]) -> Dict[str, Any]:
    defaults = {
        "schema_version": "1.0", "updated_at": "", "current_chapter": 0,
        "timeline": [], "foreshadowing": [], "items": [], "locations": [],
        "facts": [], "chapter_summaries": [],
    }
    for k, v in defaults.items():
        cont.setdefault(k, v)
    for k in ("timeline", "foreshadowing", "items", "locations", "facts", "chapter_summaries"):
        if not isinstance(cont.get(k), list):
            cont[k] = []
    return cont


def find_chapter_dir(project: Path, number: int) -> Path:
    chapters = project / "chapters"
    matches = sorted(chapters.glob(f"第{number}章-*"))
    if not matches:
        raise FileNotFoundError(f"找不到章节目录: {chapters / f'第{number}章-*'}")
    if len(matches) > 1:
        raise RuntimeError(f"找到多个第 {number} 章目录: {[m.name for m in matches]}")
    return matches[0]


def find_gate(chapter_dir: Path) -> Tuple[Optional[Path], Dict[str, Any]]:
    for name in ("gate.json", "gate-report.json", "audit-v2.json"):
        p = chapter_dir / name
        if p.exists():
            try:
                data = sf.load_json(p)
                return p, data if isinstance(data, dict) else {}
            except Exception:
                return p, {}
    return None, {}


def _as_list(v: Any) -> List[Any]:
    return v if isinstance(v, list) else []


def _append_unique(lst: List[Any], items: Any) -> None:
    for item in _as_list(items):
        if item not in lst:
            lst.append(item)


def apply_patch(roles_data: Dict[str, Any], cont: Dict[str, Any], patch: Dict[str, Any], chapter: int) -> Dict[str, Any]:
    roles_data = roles_data if isinstance(roles_data, dict) else {}
    roles_data.setdefault("roles", [])
    roles = roles_data["roles"]
    role_map = {r.get("id"): r for r in roles if isinstance(r, dict) and r.get("id")}
    ensure_continuity(cont)
    stats = {"role_updates": 0, "facts_added": 0, "foreshadowing_updated": 0, "timeline_added": 0, "items_updated": 0}

    for upd in _as_list(patch.get("role_updates")):
        if not isinstance(upd, dict):
            continue
        rid = upd.get("id")
        role = role_map.get(rid)
        if not role:
            raise ValueError(f"role_updates 引用了不存在的角色 id: {rid}")
        st = role.setdefault("state", {})
        for k, v in (upd.get("state") or {}).items():
            if k.endswith("_add"):
                base = k[:-4]
                target = st.setdefault(base, [])
                if isinstance(target, list):
                    _append_unique(target, v)
                else:
                    st[base] = v
            elif k.endswith("_remove"):
                base = k[:-7]
                target = st.get(base)
                if isinstance(target, list):
                    st[base] = [x for x in target if x not in _as_list(v)]
            else:
                st[k] = v
        # 关系更新
        rels = role.setdefault("relationships", {})
        for other, rv in (upd.get("relationship_updates") or {}).items():
            if not isinstance(rv, dict):
                continue
            cur = rels.setdefault(other, {})
            if isinstance(cur, dict):
                cur.update(rv)
            else:
                rels[other] = rv
        # 情感弧线
        arcs = role.setdefault("emotional_arc", [])
        if not isinstance(arcs, list):
            arcs = []
            role["emotional_arc"] = arcs
        emo = upd.get("emotional_arc")
        if isinstance(emo, dict):
            emo = [emo]
        emo_items = _as_list(emo)
        if emo_items:
            for item in emo_items:
                if isinstance(item, dict):
                    entry = {"chapter": chapter}
                    entry.update(item)
                    arcs.append(entry)
        elif st.get("emotion"):
            arcs.append({"chapter": chapter, "emotion": st.get("emotion")})
        # change_log
        ch = upd.get("change_log")
        if isinstance(ch, dict):
            entry = {"chapter": chapter}
            entry.update(ch)
            logs = role.setdefault("change_log", [])
            if isinstance(logs, list):
                logs.append(entry)
        stats["role_updates"] += 1

    for key, stat_key in (("facts_add", "facts_added"), ("timeline_add", "timeline_added")):
        target_key = "facts" if key == "facts_add" else "timeline"
        for item in _as_list(patch.get(key)):
            if isinstance(item, dict):
                cont[target_key].append(item)
                stats[stat_key] += 1
    for item in _as_list(patch.get("items_add")):
        if isinstance(item, dict):
            cont["items"].append(item)
            stats["items_updated"] += 1

    for key, target_key in (("facts_updates", "facts"), ("foreshadowing_updates", "foreshadowing"), ("items_updates", "items")):
        for upd in _as_list(patch.get(key)):
            if not isinstance(upd, dict) or not upd.get("id"):
                continue
            target = cont[target_key]
            found = next((x for x in target if isinstance(x, dict) and x.get("id") == upd["id"]), None)
            if found is None:
                target.append(upd)
            else:
                found.update(upd)
            if target_key == "foreshadowing":
                stats["foreshadowing_updated"] += 1
            else:
                stats["items_updated"] += 1

    for item in _as_list(patch.get("foreshadowing_add")):
        if isinstance(item, dict):
            cont["foreshadowing"].append(item)
            stats["foreshadowing_updated"] += 1

    # 章节摘要
    summary = patch.get("chapter_summary")
    summaries = cont["chapter_summaries"]
    for item in (_as_list(summary) if isinstance(summary, list) else ([summary] if isinstance(summary, dict) else [])):
        if not isinstance(item, dict):
            continue
        item = dict(item)
        item.setdefault("chapter", chapter)
        existing = next((x for x in summaries if isinstance(x, dict) and x.get("chapter") == item.get("chapter")), None)
        if existing is not None:
            existing.update(item)
        else:
            summaries.append(item)
    summaries.sort(key=lambda x: x.get("chapter", 0) if isinstance(x, dict) else 0)

    cont["current_chapter"] = max(int(chapter), int(cont.get("current_chapter") or 0))
    return stats


def snapshot_project(project: Path, chapter: int) -> Path:
    sid = _snapshot_id(chapter)
    snap = project / COMMIT_ROOT / sid
    snap.mkdir(parents=True, exist_ok=True)
    for rel in SNAPSHOT_FILES:
        src = project / rel
        if src.exists():
            dst = snap / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
    meta = {"snapshot_id": sid, "chapter": chapter, "created_at": sf.now_bj(), "project": str(project)}
    (snap / "snapshot.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return snap


def compute_stats(project: Path, roles_data: Dict[str, Any], cont: Dict[str, Any]) -> Dict[str, Any]:
    roles = roles_data.get("roles", []) if isinstance(roles_data, dict) else []
    cur = int(cont.get("current_chapter") or 0)
    fs = cont.get("foreshadowing", []) or []
    open_items = [x for x in fs if isinstance(x, dict) and x.get("status", "open") == "open"]
    overdue = []
    for x in open_items:
        planted = x.get("planted_chapter")
        if isinstance(planted, int) and cur - planted >= 20:
            overdue.append(x.get("id", "?"))
    return {
        "roles": len(roles),
        "facts": len(cont.get("facts", []) or []),
        "foreshadowing_total": len(fs),
        "foreshadowing_open": len(open_items),
        "foreshadowing_overdue": overdue,
        "items": len(cont.get("items", []) or []),
        "current_chapter": cur,
        "chapters_committed": len(cont.get("chapter_summaries", []) or []),
    }


def generate_reports(project: Path) -> Dict[str, Any]:
    pj = _load(project / "project.json", {})
    roles_data = _load(project / "roles" / "roles.json", {"roles": []})
    cont = ensure_continuity(_load(project / "world" / "continuity.json", {}))
    stats = compute_stats(project, roles_data, cont)

    # 最近提交记录
    commits: List[Dict[str, Any]] = []
    for p in sorted((project / "chapters").glob("*/commit.json")):
        d = _load(p, {})
        if isinstance(d, dict):
            d["_path"] = str(p)
            commits.append(d)
    commits.sort(key=lambda x: (x.get("chapter", 0), x.get("committed_at", "")), reverse=True)
    last = commits[0] if commits else None

    status_lines = [
        "# 项目状态（唯一入口）",
        "",
        f"- 更新时间：{sf.now_bj()}",
        f"- 项目：{pj.get('title', '未命名项目')}",
        f"- 题材：{pj.get('genre', '') or '未设置'}",
        f"- 仿写纯度：{pj.get('imitation_purity', '神似')}",
        f"- 当前章节：第 {stats['current_chapter']} 章",
        f"- 已提交章节数：{stats['chapters_committed']}",
        "",
        "## 核心资产",
        "",
        f"- 写作 DNA：`style/writing-dna.md`（自动草稿 `style/writing-dna.auto.md`）",
        f"- 作者底色：`style/perspective-dna.md`",
        f"- 角色卡：{stats['roles']} 个角色；事实 {stats['facts']} 条；物品 {stats['items']} 件",
        f"- 伏笔：共 {stats['foreshadowing_total']} 条，未回收 {stats['foreshadowing_open']} 条",
        f"- 门禁/缺口：超 20 章未回收伏笔 {len(stats['foreshadowing_overdue'])} 条" + (f"（{', '.join(stats['foreshadowing_overdue'])}）" if stats['foreshadowing_overdue'] else ""),
        "",
        "## 最近提交",
        "",
    ]
    if last:
        status_lines.extend([
            f"- 第 {last.get('chapter')} 章：`{last.get('title', '')}`",
            f"- 提交时间：{last.get('committed_at', '')}",
            f"- 字数：{last.get('body_chars', '—')}；门禁：{last.get('gate_overall', '—')}；一致性：{last.get('consistency_status', '—')}",
            f"- 提交记录：`{Path(last.get('_path', '')).relative_to(project)}`" if last.get("_path") else "",
            "",
        ])
    else:
        status_lines.extend(["尚未提交任何章节。", ""])

    status_lines.extend([
        "## 下一步（写下一章前）",
        "",
        "1. 运行 `search_index.py search <项目> \"本章关键词\" --top 5` 召回相关角色/伏笔/旧文。",
        "2. 读 `style/writing-dna.md`、`style/perspective-dna.md`、`world/foreshadowing-matrix.md`。",
        "3. 填写 `outline/branch-simulation.md`（2–3 条分支），选一条写 `chapters/第N章-标题/brief.md`。",
        "4. 写完正文 → `gate_audit.py` → 填 `consistency.json` → 复扫 → `chapter_commit.py commit`。",
        "5. 提交前更新 `world/terminology.json`（新专名/称谓）。",
        "",
        "## 提醒",
        "",
        f"- 超期伏笔：{', '.join(stats['foreshadowing_overdue']) if stats['foreshadowing_overdue'] else '无'}",
        "- 不要手改 `status.md`；由 `chapter_commit.py` 重新生成。",
        "",
    ])
    (project / "status.md").write_text("\n".join(status_lines), encoding="utf-8")

    # 伏笔矩阵
    cur = stats["current_chapter"]
    mat = [
        "# 伏笔矩阵（按卷/章）",
        "",
        f"- 当前章节：第 {cur} 章；更新时间：{sf.now_bj()}",
        "- 状态：open 已埋未收 / open_planned 计划中 / paid_off 已回收 / dropped 已放弃",
        "",
        "| id | 埋设章 | 线索 | 预期回收 | 实际回收 | 状态 | 已埋章数 | 备注 |",
        "|---|---:|---|---:|---:|---|---:|---|",
    ]
    for f in cont.get("foreshadowing", []) or []:
        if not isinstance(f, dict):
            continue
        planted = f.get("planted_chapter")
        age = (cur - planted) if isinstance(planted, int) else ""
        expected = f.get("promised_payoff") or f.get("payoff_plan") or f.get("payoff_chapter") or ""
        if isinstance(expected, int) and f.get("payoff_chapter") is None:
            expected = f"第{expected}章"
        actual = f.get("payoff_chapter", "") if f.get("payoff_chapter") is not None else ""
        mat.append(
            f"| {f.get('id', '')} | {planted if planted is not None else ''} | {str(f.get('clue', '')).replace('|', '/')} | "
            f"{expected if expected is not None else ''} | {actual} | "
            f"{f.get('status', 'open')} | {age} | {str(f.get('notes', '')).replace('|', '/')} |"
        )
    if not cont.get("foreshadowing"):
        mat.append("| — | — | 尚未登记伏笔 | — | — | — | — | — |")
    mat.append("")
    (project / "world" / "foreshadowing-matrix.md").write_text("\n".join(mat), encoding="utf-8")

    # 情感弧线
    arcs = [
        "# 情感弧线",
        "",
        f"- 更新时间：{sf.now_bj()}",
        "",
        "| 角色 | 章节 | 情绪 | 强度 | 触发事件 | 备注 |",
        "|---|---:|---|---:|---|---|",
    ]
    for role in roles_data.get("roles", []) or []:
        if not isinstance(role, dict):
            continue
        name = role.get("address", {}).get("common") or role.get("name") or role.get("id")
        role_arcs = role.get("emotional_arc", []) or []
        if not role_arcs:
            arcs.append(f"| {name} | — | {role.get('state', {}).get('emotion', '未记录')} | — | — | 尚无历史记录 |")
        for a in role_arcs:
            if not isinstance(a, dict):
                continue
            arcs.append(
                f"| {name} | {a.get('chapter', '')} | {a.get('emotion', '')} | {a.get('intensity', '')} | "
                f"{str(a.get('cause', '')).replace('|', '/')} | {str(a.get('note', '')).replace('|', '/')} |"
            )
    arcs.append("")
    (project / "world" / "emotional-arcs.md").write_text("\n".join(arcs), encoding="utf-8")
    return stats


def cmd_status(args: argparse.Namespace) -> int:
    project = Path(args.project).expanduser().resolve()
    stats = generate_reports(project)
    sf.safe_console(f"[OK] 已刷新 status.md / foreshadowing-matrix.md / emotional-arcs.md")
    sf.safe_console(f"进度: 第 {stats['current_chapter']} 章 | 角色 {stats['roles']} | 未回收伏笔 {stats['foreshadowing_open']} | 超期 {len(stats['foreshadowing_overdue'])}")
    return 0


def cmd_commit(args: argparse.Namespace) -> int:
    project = Path(args.project).expanduser().resolve()
    pj_path = project / "project.json"
    if not pj_path.exists():
        sf.safe_console(f"错误：找不到 project.json: {pj_path}")
        return 1
    chapter = args.chapter
    ch_dir = find_chapter_dir(project, chapter)
    body_path = ch_dir / "正文.md"
    if not body_path.exists():
        sf.safe_console(f"错误：找不到正文: {body_path}")
        return 1
    gate_path, gate = find_gate(ch_dir)
    overall = str(gate.get("overall", "MISSING")) if gate else "MISSING"
    blocked = overall in ("FAIL", "PENDING_MANUAL", "MISSING")
    if blocked and not args.force:
        sf.safe_console(f"错误：门禁未通过（{overall}）。先运行 gate_audit.py 并完成 consistency.json；确需强制提交用 --force。")
        return 2

    patch = {}
    if args.patch:
        p = Path(args.patch).expanduser().resolve()
        if not p.exists():
            sf.safe_console(f"错误：找不到 patch: {p}")
            return 1
        patch = sf.load_json(p)
        if not isinstance(patch, dict):
            sf.safe_console("错误：patch 顶层必须是 JSON 对象")
            return 1

    # 经济层预检（world/prices.json + economy-journal.jsonl；存在才启用）
    econ_enabled = bool(economy_mod is not None and economy_mod.economy_enabled(project))
    econ_txns = []
    for i, t in enumerate(patch.get("economy_transactions") or [], 1):
        if not isinstance(t, dict):
            continue
        obj = dict(t)
        obj.setdefault("chapter", chapter)
        obj.setdefault("id", f"tx_ch{chapter}_{i:03d}")
        econ_txns.append(obj)
    econ_eval = None
    if econ_enabled:
        proj_ledger_vars = None
        lpath = project / "world" / "ledger.json"
        if ledger_mod is not None and lpath.exists() and ledger_mod.has_ledger_patch(patch):
            try:
                pcopy = ledger_mod.normalize(sf.load_json(lpath) or {})
                ledger_mod.apply_ledger_patch(pcopy, patch, chapter)
                proj_ledger_vars = {str(v.get("id")): v.get("value")
                                    for v in pcopy.get("variables") or [] if isinstance(v, dict) and v.get("id")}
            except Exception:
                proj_ledger_vars = None
        econ_eval = economy_mod.validate(project, chapter=chapter, extra_transactions=econ_txns,
                                         scan_text=False, ledger_override_vars=proj_ledger_vars)
        if econ_eval.get("errors") and not args.force:
            sf.safe_console("错误：经济层检查未通过（world/prices.json / economy-journal.jsonl）：")
            for x in econ_eval["errors"][:10]:
                sf.safe_console(f"  - {x}")
            sf.safe_console("修正后重提；确需强制提交用 --force（会记录 economy.forced=true）。")
            return 1

    roles_path = project / "roles" / "roles.json"
    cont_path = project / "world" / "continuity.json"
    roles_data = _load(roles_path, {"schema_version": "1.0", "roles": []})
    cont = ensure_continuity(_load(cont_path, {}))

    snap = snapshot_project(project, chapter)
    try:
        patch_stats = apply_patch(roles_data, cont, patch, chapter)
    except ValueError as e:
        shutil.rmtree(snap, ignore_errors=True)
        sf.safe_console(f"错误：{e}")
        return 1

    # 账本 patch（world/ledger.json；存在才应用）
    ledger_path = project / "world" / "ledger.json"
    ledger_stats = None
    if ledger_mod is not None and ledger_path.exists() and ledger_mod.has_ledger_patch(patch):
        ledger_data = ledger_mod.normalize(sf.load_json(ledger_path) or {})
        try:
            ledger_stats = ledger_mod.apply_ledger_patch(ledger_data, patch, chapter)
        except ValueError as e:
            shutil.rmtree(snap, ignore_errors=True)
            sf.safe_console(f"错误：{e}")
            return 1
        sf.write_json(ledger_path, ledger_data)
        patch_stats["ledger_updates"] = sum(ledger_stats.values())

    # 经济层：追加本章流水并重算余额（校验已在提交前完成）
    econ_added = 0
    if econ_enabled:
        try:
            if econ_txns and economy_mod is not None:
                econ_added = economy_mod.append_transactions(project, chapter, econ_txns)
            elif economy_mod is not None:
                economy_mod.write_balances(project)
        except Exception as e:
            # 恢复快照内已写的文件，避免半提交
            for rel in SNAPSHOT_FILES:
                src = snap / rel
                if src.exists():
                    dst = project / rel
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, dst)
            shutil.rmtree(snap, ignore_errors=True)
            sf.safe_console(f"错误：经济层写入失败，已回滚：{type(e).__name__}: {e}")
            return 1

    roles_data["updated_at"] = sf.now_bj()
    cont["updated_at"] = sf.now_bj()
    sf.write_json(roles_path, roles_data)
    sf.write_json(cont_path, cont)

    body_text = sf.read_text(body_path)
    retention_summary = {}
    ret_p = ch_dir / "retention.json"
    if ret_p.exists():
        ret = _load(ret_p, {})
        if isinstance(ret, dict):
            retention_summary = {
                "index": ret.get("index"), "level": ret.get("level"), "source": ret.get("source"),
                "has_p0": ret.get("has_p0"), "compensation_due": ret.get("compensation_due"),
                "flags": [f.get("code") for f in (ret.get("flags") or []) if isinstance(f, dict)],
                "author_verdict": ret.get("author_verdict"),
            }
    record = {
        "schema_version": "1.0",
        "chapter": chapter,
        "title": ch_dir.name.split("-", 1)[1] if "-" in ch_dir.name else ch_dir.name,
        "committed_at": sf.now_bj(),
        "body_file": str(body_path),
        "body_chars": sf.count_chars(body_text),
        "body_sha256": hashlib.sha256(body_text.encode("utf-8")).hexdigest(),
        "gate_file": str(gate_path) if gate_path else None,
        "gate_overall": overall,
        "consistency_status": ((gate.get("consistency") or {}).get("status") if gate else None),
        "forced": bool(args.force and blocked),
        "retention": retention_summary,
        "snapshot_id": snap.name,
        "snapshot_dir": str(snap),
        "patch_stats": patch_stats,
        "economy": {
            "enabled": econ_enabled,
            "transactions_added": econ_added,
            "errors": (econ_eval or {}).get("errors", []),
            "warnings": (econ_eval or {}).get("warnings", []),
            "forced": bool(args.force and econ_eval and econ_eval.get("errors")),
            "balances": (econ_eval or {}).get("balances", {}),
        },
        "stats": compute_stats(project, roles_data, cont),
    }
    (ch_dir / "commit.json").write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    (snap / "commit_record.json").write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    stats = generate_reports(project)
    sf.safe_console(f"[OK] 第 {chapter} 章已提交: {ch_dir.name}")
    sf.safe_console(f"门禁 {overall} | 一致性 {record['consistency_status']} | 字数 {record['body_chars']} | patch {patch_stats}")
    sf.safe_console(f"快照: {snap}")
    if econ_enabled and econ_eval is not None:
        sf.safe_console(f"经济层: 新增流水 {econ_added} 条｜ERROR {len(econ_eval.get('errors') or [])}｜WARN {len(econ_eval.get('warnings') or [])}｜余额 " + "，".join(f"{k}={v:g}" for k, v in (econ_eval.get("balances") or {}).items()))
    sf.safe_console(f"当前进度: 第 {stats['current_chapter']} 章 | 未回收伏笔 {stats['foreshadowing_open']} | 超期 {len(stats['foreshadowing_overdue'])}")
    return 0


def cmd_rollback(args: argparse.Namespace) -> int:
    project = Path(args.project).expanduser().resolve()
    chapter = args.chapter
    root = project / COMMIT_ROOT
    cands = sorted(root.glob(f"*-ch{chapter:03d}")) if root.exists() else []
    cands = [d for d in cands if (d / "commit_record.json").exists()]
    if args.snapshot:
        snap = root / args.snapshot
        if not snap.exists():
            sf.safe_console(f"错误：找不到快照: {snap}")
            return 1
    elif cands:
        snap = cands[-1]
    else:
        sf.safe_console(f"错误：第 {chapter} 章没有可回滚的快照")
        return 1
    restored = []
    for rel in SNAPSHOT_FILES:
        src = snap / rel
        if src.exists():
            dst = project / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            restored.append(rel)
    ch_dir = find_chapter_dir(project, chapter)
    log = {"rolled_back_at": sf.now_bj(), "chapter": chapter, "snapshot": str(snap), "restored": restored}
    (ch_dir / "rollback.json").write_text(json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")
    generate_reports(project)
    sf.safe_console(f"[OK] 已回滚第 {chapter} 章到快照 {snap.name}: {', '.join(restored)}")
    sf.safe_console("注意：章节正文与 commit.json 不会自动回滚；如 gate.json 记录与状态不一致，请重新审计。")
    return 0


def cmd_backup(args: argparse.Namespace) -> int:
    project = Path(args.project).expanduser().resolve()
    target = Path(args.file).expanduser().resolve()
    if not target.exists():
        sf.safe_console(f"错误：找不到文件: {target}")
        return 1
    ts = sf.datetime.now(sf.BEIJING).strftime("%Y%m%d-%H%M%S")
    bdir = project / BACKUP_ROOT / ts
    bdir.mkdir(parents=True, exist_ok=True)
    dst = bdir / target.name
    if dst.exists():
        dst = bdir / f"{target.stem}-{sf.datetime.now(sf.BEIJING).strftime('%f')}{target.suffix}"
    shutil.copy2(target, dst)
    manifest = {"backup_id": ts, "created_at": sf.now_bj(), "original": str(target), "backup": str(dst), "sha256": hashlib.sha256(dst.read_bytes()).hexdigest()}
    (bdir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    latest = project / BACKUP_ROOT / "LATEST.json"
    latest.parent.mkdir(parents=True, exist_ok=True)
    latest.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    sf.safe_console(f"[OK] 备份 ID: {ts}")
    sf.safe_console(f"  {dst}")
    return 0


def cmd_restore(args: argparse.Namespace) -> int:
    project = Path(args.project).expanduser().resolve()
    bdir = project / BACKUP_ROOT / args.id
    manifest_path = bdir / "manifest.json"
    if not manifest_path.exists():
        sf.safe_console(f"错误：找不到备份记录: {manifest_path}")
        return 1
    manifest = sf.load_json(manifest_path)
    src = Path(manifest.get("backup", ""))
    if not src.exists():
        sf.safe_console(f"错误：备份文件丢失: {src}")
        return 1
    dst = Path(args.to).expanduser().resolve() if args.to else Path(manifest.get("original", ""))
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    sf.safe_console(f"[OK] 已恢复备份 {args.id} → {dst}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="chapter_commit", description="章节提交、状态、伏笔矩阵、情感弧线、备份回滚")
    sub = p.add_subparsers(dest="command", required=True)

    ps = sub.add_parser("status", help="刷新 status.md / 伏笔矩阵 / 情感弧线")
    ps.add_argument("project")
    ps.set_defaults(func=cmd_status)

    pc = sub.add_parser("commit", help="提交一章")
    pc.add_argument("project")
    pc.add_argument("--chapter", type=int, required=True)
    pc.add_argument("--patch", default="", help="状态变更 JSON（role_updates/facts_add/foreshadowing_updates/chapter_summary/ledger_*...）")
    pc.add_argument("--force", action="store_true", help="门禁 FAIL/PENDING/MISSING 时仍强制提交（记录 forced=true）")
    pc.set_defaults(func=cmd_commit)

    pr = sub.add_parser("rollback", help="回滚到某章最近的提交快照")
    pr.add_argument("project")
    pr.add_argument("--chapter", type=int, required=True)
    pr.add_argument("--snapshot", default="", help="指定快照目录名（默认最近一个）")
    pr.set_defaults(func=cmd_rollback)

    pb = sub.add_parser("backup", help="备份文件")
    pb.add_argument("project")
    pb.add_argument("file")
    pb.set_defaults(func=cmd_backup)

    prest = sub.add_parser("restore", help="按 backup_id 恢复")
    prest.add_argument("project")
    prest.add_argument("--id", required=True)
    prest.add_argument("--to", default="", help="恢复到指定路径（默认原路径）")
    prest.set_defaults(func=cmd_restore)
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except FileNotFoundError as e:
        sf.safe_console(f"错误：{e}")
        return 1
    except RuntimeError as e:
        sf.safe_console(f"错误：{e}")
        return 1
    except json.JSONDecodeError as e:
        sf.safe_console(f"错误：JSON 解析失败：{e}")
        return 1
    except Exception as e:  # noqa: BLE001
        sf.safe_console(f"错误：{type(e).__name__}: {e}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())