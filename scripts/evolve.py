#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""evolve.py — 反馈闭环、候选重排、提议/晋升/回滚与金标回归（v1.0 / Skill v3.14）

设计原则：
  - 单书反馈只写入 <项目>/deep-dive/_forge/feedback.jsonl；
  - propose 只生成提议，不改全局资产；
  - promote --apply 默认只更新本书 book-lexicon.json（并留备份，可 rollback）；
  - 全局晋升必须显式 --global，并记录到 assets/asset-changelog.json（版本+时间+原因）。

用法：
  python -X utf8 scripts/evolve.py record <deep-dive> --kind reject --module enemies --target "某噪声名"
  python -X utf8 scripts/evolve.py stats <deep-dive>
  python -X utf8 scripts/evolve.py rank <deep-dive> --candidates <candidates.json>
  python -X utf8 scripts/evolve.py propose <deep-dive>
  python -X utf8 scripts/evolve.py diff <deep-dive>
  python -X utf8 scripts/evolve.py promote <deep-dive> --apply [--global --confirm-global]
  python -X utf8 scripts/evolve.py rollback <deep-dive> --backup <path>
  python -X utf8 scripts/evolve.py eval --gold <gold.json> --deep-dive <deep-dive> [--module capability_units]
  python -X utf8 scripts/evolve.py eval --gold <gold.json> --auto <candidates.json>
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import config_loader as cfg

VERSION = "1.0"


def _load_list(path: Path) -> List[Dict[str, Any]]:
    d = cfg.load_json(path, [])
    if isinstance(d, list):
        return [x for x in d if isinstance(x, dict)]
    if isinstance(d, dict):
        for k in ("items", "records", "candidates", "units", "cards", "characters", "entities"):
            v = d.get(k)
            if isinstance(v, list):
                return [x for x in v if isinstance(x, dict)]
    return []


def cmd_record(args: argparse.Namespace) -> int:
    ev = {"kind": args.kind, "module": args.module or "", "target": args.target or "", "value": args.value or "", "note": args.note or ""}
    p = cfg.append_feedback(args.deep_dive, ev)
    print(f"反馈已记录：{p}")
    return 0


def cmd_stats(args: argparse.Namespace) -> int:
    rows = cfg.load_feedback(args.deep_dive)
    by_kind = Counter(r.get("kind") or "note" for r in rows)
    by_module = Counter(r.get("module") or "未指定" for r in rows)
    out = {"total": len(rows), "by_kind": dict(by_kind), "by_module": dict(by_module)}
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print(f"反馈总数：{out['total']}")
        for k, v in by_kind.items():
            print(f"  - {k}: {v}")
    return 0


def cmd_rank(args: argparse.Namespace) -> int:
    """按反馈重排候选：reject/merge 降权，accept/rename 加权；可读候选文件或项目现有输出。"""
    rows = cfg.load_feedback(args.deep_dive)
    pos: Counter = Counter()
    neg: Counter = Counter()
    for r in rows:
        t = str(r.get("target") or "").strip()
        if not t:
            continue
        if r.get("kind") in ("accept", "rename"):
            pos[t] += 1
        elif r.get("kind") in ("reject", "merge"):
            neg[t] += 1
    cand_path = Path(args.candidates).expanduser() if args.candidates else None
    items = _load_list(cand_path) if cand_path and cand_path.is_file() else []
    scored = []
    for it in items:
        name = str(it.get("name") or it.get("title") or "")
        if not name:
            continue
        base = float(it.get("confidence") or it.get("score") or it.get("mentions") or 0)
        score = base + pos[name] * 0.15 - neg[name] * 0.30
        scored.append({"name": name, "base": base, "score": round(score, 4), "accept": pos[name], "reject": neg[name], "type": it.get("type") or it.get("category") or ""})
    scored.sort(key=lambda x: (-x["score"], x["name"]))
    out = {"feedback_total": len(rows), "ranked": scored[: args.top], "rejected": sorted([k for k, v in neg.items() if v > pos.get(k, 0)])}
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print(f"按反馈重排候选（前 {len(out['ranked'])} 条）：")
        for i, s in enumerate(out["ranked"], 1):
            print(f"{i:>2}. {s['name']}  score={s['score']}  (+{s['accept']}/-{s['reject']})")
        if out["rejected"]:
            print("建议剔除：" + "、".join(out["rejected"]))
    return 0


def build_proposals(deep_dir: str | Path) -> Dict[str, Any]:
    rows = cfg.load_feedback(deep_dir)
    prop: Dict[str, Any] = {
        "schema": "novel-style-forge/book-proposals@1",
        "generated_at": cfg.now_iso(),
        "source_feedback": len(rows),
        "blacklist": [], "whitelist": [], "aliases": {}, "type_correct": {}, "theme_correct": {},
    }
    bl, wl = [], []
    for r in rows:
        kind, target, value = r.get("kind"), str(r.get("target") or "").strip(), str(r.get("value") or "").strip()
        if not target:
            continue
        if kind == "reject":
            bl.append(target)
        elif kind == "accept":
            wl.append(target)
        elif kind == "rename" and value:
            prop["aliases"][target] = value
            wl.append(value)
        elif kind == "merge" and value:
            prop["aliases"][target] = value
            bl.append(target)
        elif kind == "type_correct" and value:
            prop["type_correct"][target] = value
        elif kind == "theme_correct" and value:
            prop["theme_correct"][target] = value
    prop["blacklist"] = sorted(set(bl))
    prop["whitelist"] = sorted(set(wl))
    return prop


def cmd_propose(args: argparse.Namespace) -> int:
    prop = build_proposals(args.deep_dive)
    out = cfg.forge_dir(args.deep_dive) / "proposals.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(prop, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"提议已生成（未改任何资产）：{out}")
    print(f"  reject→blacklist: {len(prop['blacklist'])}  accept→whitelist: {len(prop['whitelist'])}  alias: {len(prop['aliases'])}")
    return 0


def _merge_lexicon(lex: Dict[str, Any], prop: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(lex or {})
    out.setdefault("schema", "novel-style-forge/book-lexicon@1")
    out.setdefault("version", "1.0")
    out["updated_at"] = cfg.now_iso()
    for key in ("blacklist", "whitelist"):
        cur = list(out.get(key) or [])
        for x in prop.get(key) or []:
            if x not in cur:
                cur.append(x)
        out[key] = cur
    aliases = dict(out.get("aliases") or {})
    aliases.update(prop.get("aliases") or {})
    out["aliases"] = aliases
    if prop.get("type_correct"):
        out["type_correct"] = {**dict(out.get("type_correct") or {}), **prop["type_correct"]}
    if prop.get("theme_correct"):
        out["theme_correct"] = {**dict(out.get("theme_correct") or {}), **prop["theme_correct"]}
    return out


def cmd_diff(args: argparse.Namespace) -> int:
    prop_p = cfg.forge_dir(args.deep_dive) / "proposals.json"
    prop = cfg.load_json(prop_p, {}) or {}
    if not prop:
        print("尚无 proposals.json，请先运行 propose")
        return 1
    lex = cfg.load_book_lexicon(args.deep_dive)
    lines = ["# 单书词表提议差异", f"- 提议：{prop_p}", f"- 现有书词表：{len(lex.get('blacklist', []))} blacklist / {len(lex.get('whitelist', []))} whitelist"]
    for key in ("blacklist", "whitelist"):
        add = [x for x in (prop.get(key) or []) if x not in (lex.get(key) or [])]
        lines.append(f"- {key} 新增：{len(add)}" + (f" → {'、'.join(add[:30])}" if add else ""))
    add_alias = {k: v for k, v in (prop.get("aliases") or {}).items() if (lex.get("aliases") or {}).get(k) != v}
    lines.append(f"- aliases 新增：{len(add_alias)}")
    print("\n".join(lines))
    return 0


def cmd_promote(args: argparse.Namespace) -> int:
    prop_p = cfg.forge_dir(args.deep_dive) / "proposals.json"
    prop = cfg.load_json(prop_p, {}) or {}
    if not prop:
        print("尚无 proposals.json，请先运行 propose")
        return 1
    if args.global_scope:
        if not args.confirm_global:
            print("拒绝：全局晋升必须显式加 --confirm-global（单书反馈不能自动改全局）")
            return 2
        gp = cfg.ASSETS / "learned-lexicon.json"
        cur = cfg.load_json(gp, {}) or {"schema": "novel-style-forge/learned-lexicon@1", "version": 0, "lexicons": []}
        cur["version"] = int(cur.get("version") or 0) + 1
        cur["updated_at"] = cfg.now_iso()
        cur.setdefault("lexicons", []).append({
            "version": cur["version"], "from_project": str(Path(args.deep_dive).expanduser()),
            "proposal": {k: prop.get(k) for k in ("blacklist", "whitelist", "aliases", "type_correct", "theme_correct")},
            "note": args.note or "",
        })
        if args.apply:
            gp.write_text(json.dumps(cur, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            cl = cfg.load_json(cfg.ASSETS / "asset-changelog.json", []) or []
            cl.append({"asset": "learned-lexicon.json", "version": cur["version"], "changed_at": cfg.now_iso(), "reason": args.note or "manual promote"})
            (cfg.ASSETS / "asset-changelog.json").write_text(json.dumps(cl, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"已全局晋升（版本 {cur['version']}）：{gp}")
        else:
            print("预览：未加 --apply，未写入。")
        return 0
    lex_p = cfg.forge_dir(args.deep_dive) / "book-lexicon.json"
    cur = cfg.load_book_lexicon(args.deep_dive)
    new = _merge_lexicon(cur, prop)
    if not args.apply:
        print(f"预览：将更新 {lex_p}（blacklist +{len(prop.get('blacklist', []))}, whitelist +{len(prop.get('whitelist', []))}）；加 --apply 才写入。")
        return 0
    lex_p.parent.mkdir(parents=True, exist_ok=True)
    if lex_p.is_file():
        stamp = cfg.now_iso().replace(":", "").replace("-", "")[:15]
        bak = lex_p.with_suffix(f".bak-{stamp}.json")
        shutil.copy2(lex_p, bak)
        print(f"已备份：{bak}")
    lex_p.write_text(json.dumps(new, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"已更新本书词表：{lex_p}")
    return 0


def cmd_rollback(args: argparse.Namespace) -> int:
    bak = Path(args.backup).expanduser()
    if not bak.is_file():
        print(f"找不到备份：{bak}")
        return 1
    lex_p = cfg.forge_dir(args.deep_dive) / "book-lexicon.json"
    shutil.copy2(bak, lex_p)
    print(f"已回滚：{lex_p} ← {bak}")
    return 0


def _extract_names(obj: Any, kind: Optional[str] = None) -> List[str]:
    names: List[str] = []
    if isinstance(obj, dict):
        # 直接带 name 的条目
        _n = obj.get("name") or obj.get("title")
        if _n and (kind is None or obj.get("type") == kind or obj.get("category") == kind):
            names.append(str(_n))
        for k in ("units", "candidates", "characters", "places", "factions", "entities", "items", "cards", "accepted"):
            v = obj.get(k)
            if isinstance(v, list):
                for x in v:
                    if isinstance(x, dict) and (x.get("name") or x.get("title")):
                        names.append(str(x.get("name") or x.get("title")))
                    elif isinstance(x, str) and k not in ("forbidden_inferences",):
                        names.append(x)
            elif isinstance(v, dict):
                names.extend(_extract_names(v, kind))
        if not names:
            for v in obj.values():
                if isinstance(v, (dict, list)):
                    names.extend(_extract_names(v, kind))
    elif isinstance(obj, list):
        for x in obj:
            if isinstance(x, dict) and (x.get("name") or x.get("title")):
                names.append(str(x.get("name") or x.get("title")))
            elif isinstance(x, str):
                names.append(x)
            elif isinstance(x, (dict, list)):
                names.extend(_extract_names(x, kind))
    return [n for n in dict.fromkeys(names) if n]


def _auto_path(deep: Path, module: str) -> Optional[Path]:
    mapping = {
        "capability_units": deep / "martial-manual" / "manual-units.json",
        "enemies": deep / "enemies" / "candidates.json",
        "world": deep / "world" / "world-map.json",
        "characters": deep / "characters" / "characters.json",
    }
    if module in mapping:
        return mapping[module]
    return None


def cmd_eval(args: argparse.Namespace) -> int:
    gold_p = Path(args.gold).expanduser()
    gold = cfg.load_json(gold_p, {}) or {}
    must = [str(x) for x in (gold.get("must_include") or [])]
    must_not = [str(x) for x in (gold.get("must_exclude") or [])]
    auto_p = Path(args.auto).expanduser() if args.auto else _auto_path(cfg.deep_dir_of(args.deep_dive), args.module or gold.get("module") or "")
    if not auto_p or not auto_p.is_file():
        print(f"找不到自动结果文件：{auto_p}")
        return 1
    auto = cfg.load_json(auto_p, {}) or {}
    kind = args.kind or gold.get("kind") or None
    names = _extract_names(auto, kind=kind)
    auto_set = set(names)
    hit = [x for x in must if x in auto_set]
    miss = [x for x in must if x not in auto_set]
    bad = [x for x in must_not if x in auto_set]
    recall = len(hit) / len(must) if must else 1.0
    precision = (len(hit) / (len(hit) + len(bad))) if (hit or bad) else 1.0
    min_recall = float(gold.get("min_recall") or 0.95)
    passed = recall >= min_recall and not miss and not bad
    rep = {"gold": str(gold_p), "auto": str(auto_p), "must_include": len(must), "hit": len(hit), "miss": miss,
           "forbidden_hit": bad, "recall": round(recall, 4), "precision": round(precision, 4),
           "min_recall": min_recall, "passed": passed}
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    return 0 if passed else 1


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="evolve.py", description="反馈闭环、提议/晋升/回滚与金标回归")
    sub = ap.add_subparsers(dest="cmd", required=True)

    pr = sub.add_parser("record", help="记录一条人工反馈")
    pr.add_argument("deep_dive")
    pr.add_argument("--kind", required=True, choices=list(cfg.FEEDBACK_KINDS))
    pr.add_argument("--target", default="")
    pr.add_argument("--value", default="")
    pr.add_argument("--module", default="")
    pr.add_argument("--note", default="")
    pr.set_defaults(func=cmd_record)

    ps = sub.add_parser("stats", help="反馈统计")
    ps.add_argument("deep_dive")
    ps.add_argument("--json", action="store_true")
    ps.set_defaults(func=cmd_stats)

    pk = sub.add_parser("rank", help="按反馈重排候选或剔除噪声")
    pk.add_argument("deep_dive")
    pk.add_argument("--candidates", default="")
    pk.add_argument("--top", type=int, default=20)
    pk.add_argument("--json", action="store_true")
    pk.set_defaults(func=cmd_rank)

    pp = sub.add_parser("propose", help="把反馈汇总成 book-proposals.json（不改资产）")
    pp.add_argument("deep_dive")
    pp.set_defaults(func=cmd_propose)

    pd = sub.add_parser("diff", help="查看提议与现有书词表的差异")
    pd.add_argument("deep_dive")
    pd.set_defaults(func=cmd_diff)

    pm = sub.add_parser("promote", help="晋升提议到本书词表（默认）或全局（--global）")
    pm.add_argument("deep_dive")
    pm.add_argument("--apply", action="store_true")
    pm.add_argument("--global", dest="global_scope", action="store_true")
    pm.add_argument("--confirm-global", action="store_true")
    pm.add_argument("--note", default="")
    pm.set_defaults(func=cmd_promote)

    pb = sub.add_parser("rollback", help="从备份恢复 book-lexicon.json")
    pb.add_argument("deep_dive")
    pb.add_argument("--backup", required=True)
    pb.set_defaults(func=cmd_rollback)

    pe = sub.add_parser("eval", help="金标回归：must_include 召回 + must_exclude 拦截")
    pe.add_argument("--gold", required=True)
    pe.add_argument("--auto", default="")
    pe.add_argument("--deep-dive", default="")
    pe.add_argument("--module", default="")
    pe.add_argument("--kind", default="")
    pe.set_defaults(func=cmd_eval)

    args = ap.parse_args(argv)
    return int(args.func(args) or 0)


if __name__ == "__main__":
    raise SystemExit(main())