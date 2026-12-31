#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""consistency_audit.py — 跨模块一致性审计（v3.25.0）

不只检查“单模块能不能跑”，而是把人物的关系、世界的地点势力、武学门派、
身份图谱、敌方系统、秘籍档案、时间线/剧情/经济章节号放在同一张表上，
自动找跨模块矛盾；输出：
  <deep-dive>/consistency/consistency-report.json / .md / .html

检查（可解释、带证据）：
  - CHAPTER_OUT_OF_RANGE            章节号超出全书章节数 / < 1
  - SUMMARY_CHAPTERS_MISMATCH       模块 summary.chapters 与 book-map 不一致
  - DUPLICATE_CHAPTER_NO            book-map 章节号重复（info，只提示）
  - WORLD_RELATION_ENDPOINT_MISSING 世界关系端点不在世界地点/势力表
  - MARTIAL_FACTION_MISSING         武学门派不在世界/实体图谱
  - CHAR_RELATION_ENDPOINT_MISSING  人物关系端点在实体图谱中找不到
  - IDENTITY_CHARACTER_MISSING      身份图谱人物不在实体图谱
  - ENEMY_SELECTED_MISSING          敌方自动准备选中对象不在实体图谱
  - MANUAL_TITLE_MISSING            秘籍档案标题不在能力单元/实体图谱
  - SAME_NAME_MULTI_TYPE            同名多类型（info，只提示不阻断）

退出码：0 无 error；1 有 error（--strict 也不把 warning 当失败）；2 参数/文件错误。
"""
from __future__ import annotations

import argparse
import html
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

import config_loader as cfg

VERSION = "1.0.0"
SCHEMA = "novel-style-forge/consistency-report@1"

CHAPTER_KEYS = {
    "chapter_no", "chapter_start", "chapter_end", "first_chapter", "last_chapter",
    "first_reveal_chapter", "reveal_chapter", "birth_chapter", "death_chapter",
    "chapter_first", "chapter_last", "first_mention_chapter", "last_mention_chapter",
}
NAME_SKIP = {"", "原文未提及", "未提及", "未知", "无", "主角", "配角", "众人", "其他"}


class ConsistencyError(RuntimeError):
    pass


def _now() -> str:
    return cfg.now_iso()


def _resolve(target: str) -> Tuple[Path, Path]:
    p = Path(target).expanduser().resolve()
    if p.name == "deep-dive" and p.is_dir():
        return p.parent, p
    if (p / "deep-dive").is_dir():
        return p, p / "deep-dive"
    raise ConsistencyError(f"找不到项目或 deep-dive 目录：{p}")


def _load(path: Path, default: Any = None) -> Any:
    if not path.is_file():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return default


def _as_list(v: Any) -> List[Any]:
    return v if isinstance(v, list) else []


def _name_of(x: Any, keys: Iterable[str] = ("name", "title", "target", "source")) -> str:
    if isinstance(x, str):
        return x.strip()
    if isinstance(x, dict):
        for k in keys:
            v = x.get(k)
            if isinstance(v, str) and v.strip():
                return v.strip()
    return ""


def _names_from(items: Any) -> Set[str]:
    out: Set[str] = set()
    for x in _as_list(items):
        n = _name_of(x)
        if n and n not in NAME_SKIP:
            out.add(n)
    return out


def _issue(level: str, code: str, module: str, message: str, evidence: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    return {"level": level, "code": code, "module": module, "message": message, "evidence": evidence or {}}


def _walk_chapters(obj: Any, path: str, issues: List[Dict[str, Any]], module: str, total: int, state: Dict[str, int]) -> None:
    """递归检查章节号字段是否越界。"""
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{path}.{k}" if path else k
            if k in CHAPTER_KEYS and isinstance(v, (int, float)) and not isinstance(v, bool):
                state["checked"] += 1
                iv = int(v)
                # 0 是拆解产物里的“未知章节”占位（如手工货币单位），不当作越界；<0 或 >总章数才算矛盾
                if iv < 0 or iv > total:
                    issues.append(_issue(
                        "error", "CHAPTER_OUT_OF_RANGE", module,
                        f"{p} = {iv} 超出全书章节范围 0..{total}（0=未知占位）",
                        {"module": module, "field": p, "value": iv, "total_chapters": total},
                    ))
            elif isinstance(v, (dict, list)):
                _walk_chapters(v, p, issues, module, total, state)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            if isinstance(v, (dict, list)):
                _walk_chapters(v, f"{path}[{i}]", issues, module, total, state)


def _check_world_relations(world: Dict[str, Any], issues: List[Dict[str, Any]], checks: Dict[str, Any]) -> int:
    places = _as_list(world.get("places"))
    factions = _as_list(world.get("factions"))
    names = _names_from(places) | _names_from(factions)
    rels = _as_list(world.get("relations"))
    bad = 0
    for i, r in enumerate(rels):
        if not isinstance(r, dict):
            continue
        src = str(r.get("source") or "").strip()
        dst = str(r.get("target") or "").strip()
        missing = [x for x in (src, dst) if x and x not in names]
        if missing:
            bad += 1
            issues.append(_issue(
                "warning", "WORLD_RELATION_ENDPOINT_MISSING", "world",
                f"世界关系 #{i} 端点不在 world 地点/势力表：{', '.join(missing)}",
                {"relation": {"source": src, "target": dst, "type": r.get("type")}, "unknown": missing},
            ))
    checks["world_relations"] = {"checked": len(rels), "issues": bad}
    return bad


def _check_character_relations(rel: Any, known: Set[str], issues: List[Dict[str, Any]], checks: Dict[str, Any]) -> int:
    edges = _as_list(rel.get("edges") if isinstance(rel, dict) else rel)
    bad = 0
    for i, e in enumerate(edges):
        if not isinstance(e, dict):
            continue
        for key in ("source_name", "target_name"):
            n = str(e.get(key) or "").strip()
            if n and n not in known:
                bad += 1
                issues.append(_issue(
                    "warning", "CHAR_RELATION_ENDPOINT_MISSING", "characters",
                    f"人物关系 #{i} 的 {key} = {n} 不在统一实体索引/人物表",
                    {"edge": i, "field": key, "name": n, "edge_type": e.get("type")},
                ))
    checks["character_relations"] = {"checked": len(edges), "issues": bad}
    return bad


def _check_martial_factions(martial: Dict[str, Any], known: Set[str], issues: List[Dict[str, Any]], checks: Dict[str, Any]) -> int:
    arts = _as_list(martial.get("arts"))
    bad = 0
    for i, a in enumerate(arts):
        if not isinstance(a, dict):
            continue
        fn = str(a.get("faction_name") or "").strip()
        if fn and fn not in NAME_SKIP and fn not in known:
            bad += 1
            issues.append(_issue(
                "warning", "MARTIAL_FACTION_MISSING", "martial",
                f"武学「{a.get('name') or a.get('id') or i}」的门派「{fn}」不在世界/实体图谱",
                {"art": a.get("name"), "faction_name": fn, "art_id": a.get("id")},
            ))
    checks["martial_factions"] = {"checked": len(arts), "issues": bad}
    return bad


def _check_identity(identity: Dict[str, Any], known: Set[str], issues: List[Dict[str, Any]], checks: Dict[str, Any]) -> int:
    chars = identity.get("characters")
    names: List[str] = []
    if isinstance(chars, dict):
        names = [str(k).strip() for k in chars.keys()]
    else:
        names = [_name_of(x) for x in _as_list(chars)]
    bad = 0
    for n in names:
        if n and n not in known:
            bad += 1
            issues.append(_issue(
                "warning", "IDENTITY_CHARACTER_MISSING", "identity",
                f"身份图谱人物「{n}」不在统一实体索引/人物表",
                {"name": n},
            ))
    checks["identity_characters"] = {"checked": len(names), "issues": bad}
    return bad


def _enemy_selected_names(enemy: Dict[str, Any]) -> List[str]:
    out: List[str] = []
    rows = enemy.get("selected")
    if isinstance(rows, list):
        for r in rows:
            n = _name_of(r, ("name", "target", "title")) if isinstance(r, dict) else str(r).strip()
            if n:
                out.append(n)
    data = enemy.get("data")
    if isinstance(data, dict):
        for key in ("selected", "enemies", "cards"):
            rows2 = data.get(key)
            if isinstance(rows2, list):
                for r in rows2:
                    n = _name_of(r, ("name", "target", "title")) if isinstance(r, dict) else str(r).strip()
                    if n:
                        out.append(n)
    return out


def _check_enemy(enemy: Dict[str, Any], known: Set[str], issues: List[Dict[str, Any]], checks: Dict[str, Any]) -> int:
    names = _enemy_selected_names(enemy)
    bad = 0
    for n in names:
        if n not in NAME_SKIP and n not in known:
            bad += 1
            issues.append(_issue(
                "warning", "ENEMY_SELECTED_MISSING", "enemies",
                f"敌方系统选中对象「{n}」不在统一实体索引/候选表",
                {"name": n},
            ))
    checks["enemy_selected"] = {"checked": len(names), "issues": bad}
    return bad


def _manual_titles(manual: Dict[str, Any]) -> List[str]:
    out: List[str] = []
    data = manual.get("data")
    if isinstance(data, dict):
        out.extend(_name_of(x, ("title", "name")) for x in _as_list(data.get("manuals")))
    out.extend(_name_of(x, ("title", "name")) for x in _as_list(manual.get("manuals")))
    out.extend(_name_of(x, ("title", "name")) for x in _as_list(manual.get("selected")))
    return [x for x in out if x]


def _check_manual(manual: Dict[str, Any], known: Set[str], unit_titles: Set[str], issues: List[Dict[str, Any]], checks: Dict[str, Any]) -> int:
    titles = _manual_titles(manual)
    all_known = known | unit_titles
    bad = 0
    for t in titles:
        if t not in all_known:
            bad += 1
            issues.append(_issue(
                "warning", "MANUAL_TITLE_MISSING", "martial_manual",
                f"秘籍档案标题「{t}」不在能力单元/实体图谱",
                {"title": t},
            ))
    checks["manual_titles"] = {"checked": len(titles), "issues": bad}
    return bad


def collect(target: str) -> Dict[str, Any]:
    project_dir, deep = _resolve(target)
    book_map_dir = project_dir / "book-map"
    bm = _load(book_map_dir / "book-map.json", {})
    if not isinstance(bm, dict) or not bm:
        raise ConsistencyError(f"缺少 book-map.json：{book_map_dir / 'book-map.json'}")
    summary = bm.get("summary") or {}
    total = int(summary.get("chapters") or 0)
    if total <= 0:
        chapters_list = _as_list(bm.get("chapters"))
        total = len(chapters_list)
    if total <= 0:
        raise ConsistencyError("book-map.json 没有可用章节数，无法做章节范围一致性审计")

    issues: List[Dict[str, Any]] = []
    checks: Dict[str, Any] = {}
    chapter_state = {"checked": 0}
    modules_files = [
        ("timeline", "timeline/timeline-map.json"),
        ("plot", "plot/plot-map.json"),
        ("characters", "characters/characters.json"),
        ("economy", "economy/economy-map.json"),
        ("world", "world/world-map.json"),
        ("martial", "martial/martial-map.json"),
        ("identity", "identity/identity-map.json"),
        ("martial_manual", "martial-manual/manual-units.json"),
        ("enemies", "enemies/enemy-system.json"),
    ]
    loaded: Dict[str, Any] = {}
    for mod, rel in modules_files:
        d = _load(deep / rel, {})
        if isinstance(d, dict) and d:
            loaded[mod] = d
            _walk_chapters(d, rel, issues, mod, total, chapter_state)
    checks["chapter_bounds"] = {"checked": chapter_state["checked"], "issues": sum(1 for i in issues if i["code"] == "CHAPTER_OUT_OF_RANGE")}

    # summary.chapters 与 book-map 对齐
    mismatch = 0
    for mod, rel in modules_files:
        d = loaded.get(mod)
        if not isinstance(d, dict):
            continue
        s = d.get("summary")
        if isinstance(s, dict) and isinstance(s.get("chapters"), (int, float)) and int(s.get("chapters") or 0) != total:
            mismatch += 1
            issues.append(_issue(
                "warning", "SUMMARY_CHAPTERS_MISMATCH", mod,
                f"{mod} summary.chapters={s.get('chapters')} 与 book-map={total} 不一致",
                {"module": mod, "summary_chapters": s.get("chapters"), "book_chapters": total, "path": rel},
            ))
    checks["summary_chapters"] = {"checked": len(loaded), "issues": mismatch}

    # 章节号重复
    dup = 0
    chapters = _as_list(bm.get("chapters"))
    nos: List[int] = []
    for ch in chapters:
        if isinstance(ch, dict):
            for k in ("no", "chapter_no", "number"):
                v = ch.get(k)
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    nos.append(int(v))
                    break
    counts = Counter(nos)
    dup_groups = [(no, cnt) for no, cnt in counts.items() if cnt > 1]
    if dup_groups:
        sample = [{"chapter_no": no, "count": cnt} for no, cnt in sorted(dup_groups)[:12]]
        issues.append(_issue(
            "info", "DUPLICATE_CHAPTER_NO", "book_map",
            f"book-map 有 {len(dup_groups)} 个重复章节号（原书章节号重复，属于原书数据特征，建议人工核对）",
            {"duplicate_groups": len(dup_groups), "sample": sample},
        ))
    checks["duplicate_chapter_no"] = {"checked": len(nos), "issues": len(dup_groups), "info_only": True}

    # 统一实体名集合
    ei = _load(deep / "entity-index.json", {}) or {}
    known: Set[str] = set()
    if isinstance(ei, dict):
        lookup = ei.get("lookup")
        if isinstance(lookup, dict):
            known.update(str(k).strip() for k in lookup.keys() if str(k).strip())
        for e in _as_list(ei.get("entities")):
            n = _name_of(e)
            if n:
                known.add(n)
        aliases = ei.get("aliases")
        if isinstance(aliases, dict):
            for k, v in aliases.items():
                if str(k).strip():
                    known.add(str(k).strip())
                if isinstance(v, str) and v.strip():
                    known.add(v.strip())
                elif isinstance(v, list):
                    known.update(str(x).strip() for x in v if str(x).strip())
    # 补全人物/世界/武学/身份/敌方候选/能力单元名
    for mod in ("characters", "world", "martial", "identity"):
        d = loaded.get(mod) or {}
        for key in ("characters", "places", "factions", "arts", "manuals"):
            known.update(_names_from(d.get(key)))
    cand = _load(deep / "enemies" / "candidates.json", {}) or {}
    known.update(_names_from(cand.get("candidates") if isinstance(cand, dict) else []))
    units = _load(deep / "martial-manual" / "manual-units.json", {}) or {}
    unit_titles = _names_from(units.get("units") if isinstance(units, dict) else [])
    for u in _as_list(units.get("units") if isinstance(units, dict) else []):
        t = _name_of(u, ("title", "name"))
        if t:
            unit_titles.add(t)
    known |= unit_titles

    # 跨模块检查
    world = loaded.get("world") or {}
    if world:
        _check_world_relations(world, issues, checks)
    rel = _load(deep / "characters" / "relationships.json", {}) or {}
    if rel:
        _check_character_relations(rel, known, issues, checks)
    martial = loaded.get("martial") or {}
    if martial:
        _check_martial_factions(martial, known, issues, checks)
    identity = loaded.get("identity") or {}
    if identity:
        _check_identity(identity, known, issues, checks)
    enemy = _load(deep / "enemies" / "enemy-system.json", {}) or {}
    if isinstance(enemy, dict) and enemy:
        _check_enemy(enemy, known, issues, checks)
    manual = _load(deep / "martial-manual" / "manual-map.json", {}) or {}
    if isinstance(manual, dict) and manual and manual.get("data"):
        _check_manual(manual, known, unit_titles, issues, checks)
    elif isinstance(manual, dict) and manual:
        _check_manual(manual, known, unit_titles, issues, checks)

    # 同名多类型 info
    same = ei.get("same_name") if isinstance(ei, dict) else None
    if isinstance(same, dict):
        n_same = len(same)
        checks["same_name"] = {"checked": n_same, "issues": 0, "info_only": True}
        if n_same:
            sample = []
            for k, v in list(same.items())[:12]:
                sample.append({"name": k, "types": v if isinstance(v, list) else [v]})
            issues.append(_issue(
                "info", "SAME_NAME_MULTI_TYPE", "entity_index",
                f"统一实体索引有 {n_same} 组同名多类型（仅提示，不阻断）",
                {"count": n_same, "sample": sample},
            ))
    else:
        checks["same_name"] = {"checked": 0, "issues": 0, "info_only": True}

    by_level = Counter(i["level"] for i in issues)
    by_module = Counter(i["module"] for i in issues)
    by_code = Counter(i["code"] for i in issues)
    error_n = by_level.get("error", 0)
    warning_n = by_level.get("warning", 0)
    info_n = by_level.get("info", 0)

    check_rows = []
    for cid, info in checks.items():
        c_issues = [i for i in issues if _code_for_check(cid) == i["code"]]
        check_rows.append({
            "id": cid,
            "checked": info.get("checked", 0),
            "issues": info.get("issues", len(c_issues)),
            "errors": sum(1 for i in c_issues if i["level"] == "error"),
            "warnings": sum(1 for i in c_issues if i["level"] == "warning"),
            "info_only": bool(info.get("info_only")),
        })
    # 没有任何问题的检查也算 passed；有 issue 的标记
    for r in check_rows:
        r["status"] = "ok" if r["issues"] == 0 else ("info" if r["info_only"] else ("error" if r["errors"] else "warning"))

    report = {
        "schema": SCHEMA,
        "version": VERSION,
        "generated_at": _now(),
        "project": str(project_dir),
        "deep_dive": str(deep),
        "book_chapters": total,
        "summary": {
            "checks_run": len(checks),
            "errors": error_n,
            "warnings": warning_n,
            "infos": info_n,
            "issues_total": len(issues),
            "modules_checked": len(loaded),
            "by_module": dict(by_module),
            "by_code": dict(by_code),
        },
        "checks": check_rows,
        "issues": issues,
    }
    return report


def _code_for_check(cid: str) -> str:
    return {
        "chapter_bounds": "CHAPTER_OUT_OF_RANGE",
        "summary_chapters": "SUMMARY_CHAPTERS_MISMATCH",
        "duplicate_chapter_no": "DUPLICATE_CHAPTER_NO",
        "world_relations": "WORLD_RELATION_ENDPOINT_MISSING",
        "character_relations": "CHAR_RELATION_ENDPOINT_MISSING",
        "martial_factions": "MARTIAL_FACTION_MISSING",
        "identity_characters": "IDENTITY_CHARACTER_MISSING",
        "enemy_selected": "ENEMY_SELECTED_MISSING",
        "manual_titles": "MANUAL_TITLE_MISSING",
        "same_name": "SAME_NAME_MULTI_TYPE",
    }.get(cid, cid)


def _render_md(rep: Dict[str, Any]) -> str:
    s = rep["summary"]
    L: List[str] = []
    L.append("# 跨模块一致性审计报告\n")
    L.append(f"- 项目：{rep['project']}")
    L.append(f"- 生成时间：{rep['generated_at']}")
    L.append(f"- 全书章节：{rep['book_chapters']} ｜ 已检查模块：{s['modules_checked']} ｜ 检查项：{s['checks_run']}")
    L.append(f"- 结果：错误 **{s['errors']}** ｜ 警告 **{s['warnings']}** ｜ 提示 **{s['infos']}**\n")
    L.append("## 检查项\n")
    L.append("| 检查 | 检查对象 | 问题 | 状态 |")
    L.append("|---|---:|---:|---|")
    for r in rep["checks"]:
        icon = "✅" if r["status"] == "ok" else ("ℹ️" if r["status"] == "info" else ("❌" if r["status"] == "error" else "⚠️"))
        L.append(f"| {r['id']} | {r['checked']} | {r['issues']} | {icon} {r['status']} |")
    L.append("")
    if rep["issues"]:
        L.append("## 问题清单\n")
        for i in rep["issues"]:
            L.append(f"- [{i['level']}] `{i['code']}` · {i['module']}：{i['message']}")
            ev = i.get("evidence") or {}
            if ev:
                L.append("  - 证据：" + json.dumps(ev, ensure_ascii=False)[:400])
        L.append("")
    else:
        L.append("✅ 未发现跨模块一致性问题。\n")
    return "\n".join(L) + "\n"


def _esc(x: Any) -> str:
    return html.escape(str(x if x is not None else ""), quote=True)


def _render_html(rep: Dict[str, Any]) -> str:
    s = rep["summary"]
    rows = []
    for r in rep["checks"]:
        icon = "✅" if r["status"] == "ok" else ("ℹ️" if r["status"] == "info" else ("❌" if r["status"] == "error" else "⚠️"))
        cls = "ok" if r["status"] == "ok" else ("bad" if r["status"] == "error" else ("warn" if r["status"] == "warning" else "muted"))
        rows.append(
            f"<tr><td>{_esc(r['id'])}</td><td>{r['checked']}</td><td>{r['issues']}</td>"
            f"<td class=\"{cls}\">{icon} {_esc(r['status'])}</td></tr>"
        )
    issue_rows = []
    for i in rep["issues"]:
        cls = "bad" if i["level"] == "error" else ("warn" if i["level"] == "warning" else "muted")
        ev = json.dumps(i.get("evidence") or {}, ensure_ascii=False)
        issue_rows.append(
            f"<tr><td class=\"{cls}\">{_esc(i['level'])}</td><td><code>{_esc(i['code'])}</code></td>"
            f"<td>{_esc(i['module'])}</td><td>{_esc(i['message'])}"
            + (f"<br><span class=\"muted\">{_esc(ev[:500])}</span>" if ev != "{}" else "")
            + "</td></tr>"
        )
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>跨模块一致性审计 · {_esc(rep.get('project'))}</title>
<style>
body{{margin:0;background:#f5f1e8;color:#2b2118;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif}}
header{{background:linear-gradient(135deg,#1f3a5f,#8b2f2f);color:#fff;padding:22px 26px}}
header h1{{margin:0 0 6px;font-size:22px}} header p{{margin:0;opacity:.92;font-size:13px}}
.wrap{{max-width:1180px;margin:0 auto;padding:18px}}
.stats{{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:10px;margin:12px 0}}
.stat{{background:#fff;border:1px solid #e8d9c2;border-radius:12px;padding:12px 14px}}
.stat b{{display:block;font-size:24px;color:#8b2f2f}} .stat span{{font-size:12px;color:#7b6a55}}
section{{background:#fff;border:1px solid #e8d9c2;border-radius:14px;padding:16px;margin:14px 0;overflow:auto}}
h2{{font-size:16px;margin:0 0 10px}} table{{border-collapse:collapse;width:100%;font-size:13px}}
th,td{{padding:8px;border-bottom:1px solid #efe2cd;text-align:left;vertical-align:top}} th{{background:#fbf5ea}}
.ok{{color:#15803d;font-weight:600}}.warn{{color:#b45309;font-weight:600}}.bad{{color:#b91c1c;font-weight:600}}.muted{{color:#6b7280}}
code{{background:#f1e8d8;border-radius:4px;padding:1px 4px;font-size:12px}}
</style></head><body>
<header><h1>🧩 跨模块一致性审计</h1><p>{_esc(rep.get('project'))} · 全书 {rep.get('book_chapters')} 章 · 生成于 {_esc(rep.get('generated_at'))} · v{_esc(rep.get('version'))}</p></header>
<div class="wrap">
<div class="stats">
<div class="stat"><b>{s['checks_run']}</b><span>检查项</span></div>
<div class="stat"><b>{s['modules_checked']}</b><span>已检查模块</span></div>
<div class="stat"><b class="bad">{s['errors']}</b><span>错误</span></div>
<div class="stat"><b class="warn">{s['warnings']}</b><span>警告</span></div>
<div class="stat"><b class="muted">{s['infos']}</b><span>提示</span></div>
</div>
<section><h2>📋 检查项</h2><table><thead><tr><th>检查</th><th>检查对象</th><th>问题</th><th>状态</th></tr></thead><tbody>{''.join(rows) or '<tr><td colspan="4" class="muted">暂无</td></tr>'}</tbody></table></section>
<section><h2>⚠️ 问题清单</h2><table><thead><tr><th>级别</th><th>代码</th><th>模块</th><th>说明 / 证据</th></tr></thead><tbody>{''.join(issue_rows) or '<tr><td colspan="4" class="muted">✅ 未发现跨模块一致性问题</td></tr>'}</tbody></table></section>
<p class="muted">同一套数据也可被 <code>ops_audit.py audit</code> 读取：error 进入审计错误，warning 汇总为 CONSISTENCY_WARNINGS。</p>
</div></body></html>
"""


def _write_outputs(deep: Path, report: Dict[str, Any], out_dir: Optional[str] = None) -> Path:
    d = Path(out_dir).expanduser() if out_dir else deep / "consistency"
    d.mkdir(parents=True, exist_ok=True)
    (d / "consistency-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (d / "consistency-report.md").write_text(_render_md(report), encoding="utf-8")
    (d / "consistency-report.html").write_text(_render_html(report), encoding="utf-8")
    return d


def run(target: str, out_dir: Optional[str] = None, strict: bool = False, no_write: bool = False) -> int:
    project_dir, deep = _resolve(target)
    report = collect(str(project_dir))
    if not no_write:
        d = _write_outputs(deep, report, out_dir)
    else:
        d = None
    s = report["summary"]
    print(f"[consistency] 项目={project_dir.name} ｜ 检查 {s['checks_run']} 项 ｜ 错误 {s['errors']} ｜ 警告 {s['warnings']} ｜ 提示 {s['infos']}")
    for i in report["issues"]:
        if i["level"] == "error":
            print(f"  [ERROR] {i['code']} · {i['module']}：{i['message']}")
        elif i["level"] == "warning":
            print(f"  [WARN ] {i['code']} · {i['module']}：{i['message']}")
    if d:
        print(f"[consistency] 报告：{d / 'consistency-report.html'}")
        print(f"[consistency] JSON：{d / 'consistency-report.json'}")
    if strict and s["errors"] > 0:
        return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="跨模块一致性审计（实体/章节/关系/门派/敌方/秘籍）")
    sub = p.add_subparsers(dest="command", required=True)
    pc = sub.add_parser("check", help="运行一致性审计并输出报告")
    pc.add_argument("target", help="项目目录或 deep-dive 目录")
    pc.add_argument("--out", default="", help="输出目录（默认 <deep-dive>/consistency）")
    pc.add_argument("--strict", action="store_true", help="存在 error 时返回退出码 1")
    pc.add_argument("--no-write", action="store_true", help="只打印不写报告")
    return p


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "check":
            return run(args.target, args.out or None, strict=bool(args.strict), no_write=bool(args.no_write))
        return 2
    except ConsistencyError as e:
        print(f"[FAIL] {e}", file=sys.stderr)
        return 2
    except Exception as e:
        print(f"[FAIL] {type(e).__name__}: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
