#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
economy_check.py — 写作侧物价与记账 P0（novel-style-forge v3.20）

文件：
  world/prices.json            价格基准层（schema v2，兼容旧 value 字段）
  world/economy-journal.jsonl  交易流水层（append-only，一行一条）
  world/economy-balances.json  余额与负债层（由流水自动推算）

子命令：
  check    校验价格表 + 流水 + 余额 + 与 world/ledger.json 同步，可选扫描正文金额
  brief    输出写前经济状态条（给 forge_assist.py brief 用）
  balances 重算并写回 world/economy-balances.json

用法：
  python -X utf8 economy_check.py check   <项目> [--chapter N] [--no-text] [--strict] [--json-out out.json]
  python -X utf8 economy_check.py brief   <项目> --chapter N
  python -X utf8 economy_check.py balances <项目> [--write]

退出码：check 默认有 ERROR 返回 1；--strict 时 WARN 也返回 1；参数/文件错返回 2。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

BJ = timezone(timedelta(hours=8))
EPS = 1e-6

PRICES_REL = Path("world") / "prices.json"
JOURNAL_REL = Path("world") / "economy-journal.jsonl"
BALANCES_REL = Path("world") / "economy-balances.json"
LEDGER_REL = Path("world") / "ledger.json"

ALLOWED_STATUS = {"已定", "区间", "待定"}
ALLOWED_SETTLEMENT = {"cash", "credit", "loan", "repay", "barter", "transfer", "other"}
NON_DEAL = {"未成交", "仅询价", "记录"}

CN_DIGITS = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
             "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
MONEY_TOKEN_RX = re.compile(r"([0-9零〇一二三四五六七八九十百千万两]+)(?:多)?(文|两)")
CASH_HINT_RX = re.compile(
    r"(?:手里|手头|身上|囊中)[^。！？\n]{0,8}?(?:就|只|剩|还有|有)\s*"
    r"([0-9零〇一二三四五六七八九十百千万两]+)\s*(?:文|枚|个铜钱)?")


def now_bj() -> str:
    return datetime.now(BJ).strftime("%Y-%m-%d %H:%M:%S")


def load_json(path: Path, default: Any = None) -> Any:
    try:
        if not path.exists():
            return default
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def as_num(v: Any) -> Optional[float]:
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        s = v.strip()
        if s in ("", "待定", "待确认", "TBD", "tbd", "-", "—"):
            return None
        try:
            return float(s)
        except ValueError:
            return None
    return None


def cn_to_num(s: str) -> Optional[float]:
    s = (s or "").strip()
    if not s:
        return None
    if re.fullmatch(r"\d+(?:\.\d+)?", s):
        return float(s)
    if not all(ch in CN_DIGITS or ch in "十百千万" for ch in s):
        return None
    total = section = number = 0
    for ch in s:
        if ch in CN_DIGITS:
            number = CN_DIGITS[ch]
        elif ch == "十":
            section += (number or 1) * 10
            number = 0
        elif ch == "百":
            section += (number or 1) * 100
            number = 0
        elif ch == "千":
            section += (number or 1) * 1000
            number = 0
        elif ch == "万":
            total += (section + number) * 10000
            section = number = 0
    return float(total + section + number)


def price_value(row: Dict[str, Any]) -> Optional[float]:
    """价格数值：优先 price，兼容旧 value。"""
    if "price" in row:
        v = as_num(row.get("price"))
        if v is not None:
            return v
    return as_num(row.get("value"))


def price_status(row: Dict[str, Any]) -> str:
    st = str(row.get("status") or "").strip()
    if st in ALLOWED_STATUS:
        return st
    return "已定" if price_value(row) is not None else "待定"


def economy_enabled(project: Path) -> bool:
    return (project / PRICES_REL).exists() or (project / JOURNAL_REL).exists()


def _find_chapter_dir(project: Path, number: int) -> Optional[Path]:
    ms = sorted((project / "chapters").glob(f"第{number}章-*"))
    return ms[0] if ms else None


# ---------------------------------------------------------------------------
# load
# ---------------------------------------------------------------------------

def load_prices(project: Path) -> Tuple[Dict[str, Any], List[str]]:
    errors: List[str] = []
    path = project / PRICES_REL
    if not path.exists():
        return {"raw": {}, "rows": [], "index": {}}, [f"缺 {PRICES_REL.as_posix()}"]
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        return {"raw": {}, "rows": [], "index": {}}, [f"prices.json 解析失败：{e}"]
    rows = raw.get("prices") if isinstance(raw, dict) else raw
    if not isinstance(rows, list):
        return {"raw": raw, "rows": [], "index": {}}, ["prices.json 缺 prices 数组"]
    index: Dict[str, Dict[str, Any]] = {}
    for i, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            errors.append(f"prices[{i}] 不是对象")
            continue
        pid = str(row.get("id") or "").strip()
        if not pid:
            errors.append(f"prices[{i}] 缺 id")
            continue
        if pid in index:
            errors.append(f"prices 重复 id：{pid}")
        index[pid] = row
    return {"raw": raw, "rows": rows, "index": index}, errors


def load_journal(project: Path) -> Tuple[Dict[str, Any], List[Dict[str, Any]], List[str]]:
    path = project / JOURNAL_REL
    errors: List[str] = []
    if not path.exists():
        return {}, [], [f"缺 {JOURNAL_REL.as_posix()}"]
    meta: Dict[str, Any] = {}
    txns: List[Dict[str, Any]] = []
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except Exception as e:
            errors.append(f"economy-journal.jsonl 第 {i} 行解析失败：{e}")
            continue
        if not isinstance(obj, dict):
            errors.append(f"economy-journal.jsonl 第 {i} 行不是对象")
            continue
        if obj.get("type") == "meta":
            meta = obj
        else:
            txns.append(obj)
    if not meta:
        errors.append("economy-journal.jsonl 缺少 meta 头（type=meta）")
    return meta, txns, errors


def normalize_meta(meta: Dict[str, Any]) -> Dict[str, Any]:
    accounts = meta.get("accounts") if isinstance(meta.get("accounts"), list) else []
    acc_list: List[Dict[str, Any]] = []
    acc_map: Dict[str, Dict[str, Any]] = {}
    for a in accounts:
        if not isinstance(a, dict):
            continue
        aid = str(a.get("id") or "").strip()
        if not aid:
            continue
        item = dict(a)
        item["id"] = aid
        item.setdefault("kind", "asset")
        item.setdefault("unit", meta.get("currency") or meta.get("base_unit") or "文")
        acc_list.append(item)
        acc_map[aid] = item
    opening_raw = meta.get("opening") if isinstance(meta.get("opening"), dict) else {}
    opening: Dict[str, float] = {}
    for aid, v in opening_raw.items():
        n = as_num(v)
        if aid in acc_map and n is not None:
            opening[aid] = n
    for aid in acc_map:
        opening.setdefault(aid, 0.0)
    derived_raw = meta.get("derived_accounts") if isinstance(meta.get("derived_accounts"), list) else []
    derived: List[Dict[str, Any]] = []
    for d in derived_raw:
        if isinstance(d, dict) and d.get("id"):
            derived.append(dict(d))
    return {
        "meta": meta,
        "accounts": acc_list,
        "account_map": acc_map,
        "opening": opening,
        "derived": derived,
        "currency": meta.get("currency") or meta.get("base_unit") or "文",
    }


def compute_balances(meta: Dict[str, Any], txns: List[Dict[str, Any]],
                     upto_chapter: Optional[int] = None) -> Dict[str, float]:
    nm = normalize_meta(meta)
    bal: Dict[str, float] = dict(nm["opening"])
    for tx in txns:
        if not isinstance(tx, dict):
            continue
        ch = tx.get("chapter")
        if upto_chapter is not None and isinstance(ch, int) and ch > upto_chapter:
            continue
        postings = tx.get("postings")
        if not isinstance(postings, list) and tx.get("account") and tx.get("delta") is not None:
            postings = [{"account": tx.get("account"), "delta": tx.get("delta")}]
        for p in postings or []:
            if not isinstance(p, dict):
                continue
            aid = p.get("account")
            delta = as_num(p.get("delta"))
            if aid in bal and delta is not None:
                bal[aid] += delta
    for d in nm["derived"]:
        did = str(d.get("id"))
        frm = d.get("from") if isinstance(d.get("from"), list) else []
        op = str(d.get("op") or "sum")
        if op == "sum":
            bal[did] = sum(bal.get(x, 0.0) for x in frm)
        elif op == "diff" and frm:
            bal[did] = bal.get(frm[0], 0.0) - sum(bal.get(x, 0.0) for x in frm[1:])
    return bal


# ---------------------------------------------------------------------------
# validate
# ---------------------------------------------------------------------------

def _transaction_postings(tx: Dict[str, Any]) -> List[Dict[str, Any]]:
    postings = tx.get("postings")
    if isinstance(postings, list):
        return [p for p in postings if isinstance(p, dict)]
    if tx.get("account") and tx.get("delta") is not None:
        return [{"account": tx.get("account"), "delta": tx.get("delta")}]
    return []


def validate(project: Path, chapter: Optional[int] = None,
             extra_transactions: Optional[List[Dict[str, Any]]] = None,
             scan_text: bool = True,
             ledger_override_vars: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """校验经济层；extra_transactions / ledger_override_vars 用于 chapter_commit 提交前预演。"""
    project = Path(project).expanduser().resolve()
    errors: List[str] = []
    warnings: List[str] = []
    notes: List[str] = []

    prices, p_err = load_prices(project)
    errors.extend(p_err)
    p_index = prices.get("index") or {}
    pending_prices: List[str] = []

    # 1. 价格表
    for row in prices.get("rows") or []:
        if not isinstance(row, dict):
            continue
        pid = str(row.get("id") or "?")
        name = str(row.get("name") or pid)
        st = price_status(row)
        pv = price_value(row)
        if st == "待定":
            pending_prices.append(f"{name}（{pid}）")
            if pv is not None:
                warnings.append(f"价格 {name} 标为待定但仍写了数值 {pv:g}；确认后改成已定/区间")
            continue
        if pv is None:
            errors.append(f"价格 {name}（{pid}）状态={st} 但没有数值")
            continue
        pmin = as_num(row.get("price_min"))
        pmax = as_num(row.get("price_max"))
        if pmin is not None and pmax is not None and pmin > pmax:
            errors.append(f"价格 {name} 区间倒置：price_min={pmin:g} > price_max={pmax:g}")
        if pmin is not None and pv < pmin - EPS:
            errors.append(f"价格 {name} 数值 {pv:g} < price_min {pmin:g}")
        if pmax is not None and pv > pmax + EPS:
            errors.append(f"价格 {name} 数值 {pv:g} > price_max {pmax:g}")
        if not row.get("category"):
            warnings.append(f"价格 {name}（{pid}）缺 category（建议：药品/工钱/食物/赋税/修炼资源等）")

    # 2. 流水
    meta, disk_txns, j_err = load_journal(project)
    errors.extend(j_err)
    txns = list(disk_txns) + [dict(x) for x in (extra_transactions or []) if isinstance(x, dict)]
    nm = normalize_meta(meta) if meta else {"accounts": [], "account_map": {}, "opening": {}, "derived": [], "currency": "文"}
    acc_map = nm["account_map"]
    if not acc_map:
        if meta:
            errors.append("economy-journal.jsonl meta 里没有 accounts")
    seen_ids: Dict[str, str] = {}
    for i, tx in enumerate(txns, 1):
        tid = str(tx.get("id") or "").strip()
        if not tid:
            errors.append(f"流水第 {i} 条缺 id")
            tid = f"line{i}"
        elif tid in seen_ids:
            errors.append(f"流水 id 重复：{tid}（第 {seen_ids[tid]} 与第 {i} 条）")
        else:
            seen_ids[tid] = f"第{i}条"
        t_ch = tx.get("chapter")
        if t_ch is not None and not isinstance(t_ch, int):
            errors.append(f"流水 {tid} 的 chapter 不是整数：{t_ch!r}")
        deal = str(tx.get("deal_status") or "成交")
        settlement = str(tx.get("settlement") or "cash")
        if settlement not in ALLOWED_SETTLEMENT:
            warnings.append(f"流水 {tid} 的 settlement={settlement} 不在约定枚举里")
        postings = _transaction_postings(tx)
        if deal in NON_DEAL and any(abs(as_num(p.get("delta")) or 0.0) > EPS for p in postings):
            errors.append(f"流水 {tid} 标记为「{deal}」但仍有资金变动 postings")
        amount = as_num(tx.get("amount"))
        if deal not in NON_DEAL and amount is None:
            errors.append(f"流水 {tid} 缺 amount（成交流水必须写金额）")
        qty = as_num(tx.get("qty"))
        unit_price = as_num(tx.get("unit_price"))
        if amount is not None and qty is not None and unit_price is not None:
            if abs(abs(qty * unit_price) - abs(amount)) > 0.01:
                errors.append(
                    f"流水 {tid} 金额不一致：qty {qty:g} × unit_price {unit_price:g} = {qty * unit_price:g}，amount={amount:g}")
        item_id = str(tx.get("item_id") or "").strip()
        if item_id:
            prow = p_index.get(item_id)
            if not prow:
                errors.append(f"流水 {tid} 引用了 prices.json 不存在的 item_id：{item_id}")
            else:
                pname = str(prow.get("name") or item_id)
                pst = price_status(prow)
                pv = price_value(prow)
                if deal not in NON_DEAL and pst == "待定":
                    errors.append(f"流水 {tid} 用了待定价格「{pname}」（{item_id}）；先把 prices.json 状态改成已定/区间")
                if unit_price is not None and pv is not None and deal not in NON_DEAL:
                    pmin = as_num(prow.get("price_min"))
                    pmax = as_num(prow.get("price_max"))
                    if pst == "区间":
                        lo = pmin if pmin is not None else pv
                        hi = pmax if pmax is not None else pv
                        if unit_price < lo - EPS or unit_price > hi + EPS:
                            errors.append(f"流水 {tid} 的 {pname} 单价 {unit_price:g} 超出区间 [{lo:g}, {hi:g}]")
                    elif abs(unit_price - pv) > EPS:
                        errors.append(f"流水 {tid} 的 {pname} 单价 {unit_price:g} 与价格表 {pv:g} 不一致")
        for p in postings:
            aid = str(p.get("account") or "")
            delta = as_num(p.get("delta"))
            if aid not in acc_map:
                errors.append(f"流水 {tid} 的 posting 引用了未定义账户：{aid or '(空)'}")
            if delta is None:
                errors.append(f"流水 {tid} 的 posting 缺数值 delta")
        if not postings and deal not in NON_DEAL:
            warnings.append(f"流水 {tid} 是成交流水但没有 postings（只登记了金额，未进余额）")

    # 3. 余额与下限
    bal = compute_balances(meta, txns) if meta else {}
    if meta:
        for acc in nm["accounts"]:
            aid = acc["id"]
            v = bal.get(aid, 0.0)
            mn = as_num(acc.get("min"))
            if mn is None and acc.get("kind", "asset") in ("asset", "liability"):
                mn = 0.0
            if mn is not None and v < mn - EPS:
                errors.append(f"账户「{acc.get('name', aid)}」余额 {v:g} 低于下限 {mn:g}")
        for d in nm["derived"]:
            did = str(d.get("id"))
            for src in d.get("from") or []:
                if src not in acc_map:
                    errors.append(f"派生账户 {did} 引用了未定义来源账户：{src}")

    # 4. 与 ledger.json 同步
    ledger = load_json(project / LEDGER_REL, {}) or {}
    lvars = {v.get("id"): v for v in (ledger.get("variables") or []) if isinstance(v, dict) and v.get("id")}
    if meta and (lvars or ledger_override_vars):
        for acc in nm["accounts"] + nm["derived"]:
            aid = acc.get("id")
            var_id = acc.get("ledger_var") or aid
            if ledger_override_vars is not None and var_id in ledger_override_vars:
                lv = as_num(ledger_override_vars.get(var_id))
                if lv is not None and abs(bal.get(aid, 0.0) - lv) > EPS:
                    errors.append(
                        f"余额与 ledger.json（提交后）不一致：{acc.get('name', aid)} 流水算出 {bal.get(aid, 0.0):g}，账本变量 {var_id}={lv:g}")
            elif var_id in lvars:
                lv = as_num(lvars[var_id].get("value"))
                if lv is not None and abs(bal.get(aid, 0.0) - lv) > EPS:
                    errors.append(
                        f"余额与 ledger.json 不一致：{acc.get('name', aid)} 流水算出 {bal.get(aid, 0.0):g}，账本变量 {var_id}={lv:g}")

    # 5. 正文数字口径（WARN，不直接阻断）
    if scan_text:
        known: set = {0.0}
        for row in prices.get("rows") or []:
            if not isinstance(row, dict):
                continue
            for k in ("value", "price", "price_min", "price_max"):
                n = as_num(row.get(k))
                if n is not None:
                    known.add(round(n, 6))
        for tx in txns:
            for k in ("amount", "unit_price", "qty"):
                n = as_num(tx.get(k))
                if n is not None:
                    known.add(round(abs(n), 6))
        for v in (bal.values() if bal else []):
            known.add(round(abs(v), 6))
        for v in (nm.get("opening") or {}).values():
            known.add(round(abs(v), 6))
        for v in lvars.values():
            n = as_num(v.get("value"))
            if n is not None:
                known.add(round(abs(n), 6))
        targets = []
        if chapter is not None:
            cd = _find_chapter_dir(project, chapter)
            if cd:
                targets = [(chapter, cd / "正文.md")]
        else:
            for cd in sorted((project / "chapters").glob("第*章-*")):
                m = re.match(r"第(\d+)章-", cd.name)
                if m and (cd / "正文.md").exists():
                    targets.append((int(m.group(1)), cd / "正文.md"))
        cash_hist = {}
        for ch_no, body in targets:
            if not body.exists():
                continue
            text = body.read_text(encoding="utf-8")
            for m in MONEY_TOKEN_RX.finditer(text):
                num = cn_to_num(m.group(1))
                if num is None:
                    continue
                if round(num, 6) not in known:
                    ctx = text[max(0, m.start() - 18): m.end() + 18].replace("\n", " ")
                    warnings.append(f"第{ch_no}章出现未登记金额「{m.group(0)}」≈{num:g}；若是新价钱先登记 prices.json（上下文：{ctx}）")
            if meta and "cash" in acc_map:
                if ch_no not in cash_hist:
                    cash_hist[ch_no] = compute_balances(meta, txns, upto_chapter=ch_no).get("cash", 0.0)
                expect = cash_hist[ch_no]
                for m in CASH_HINT_RX.finditer(text):
                    num = cn_to_num(m.group(1))
                    if num is None:
                        continue
                    if abs(num - expect) > EPS:
                        ctx = text[max(0, m.start() - 16): m.end() + 16].replace("\n", " ")
                        warnings.append(
                            f"第{ch_no}章现金口径不一致：正文「{m.group(0).strip()}」≈{num:g} 文，流水算出现钱 {expect:g} 文（上下文：{ctx}）")

    pending_prices = sorted(set(pending_prices))
    return {
        "schema": "novel-style-forge/economy-check@1",
        "generated_at": now_bj(),
        "project": str(project),
        "chapter": chapter,
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "notes": notes,
        "balances": {k: round(v, 6) for k, v in (bal or {}).items()},
        "accounts": nm.get("accounts") or [],
        "derived": nm.get("derived") or [],
        "meta": meta,
        "prices_pending": pending_prices,
        "tx_count": len(txns),
    }


# ---------------------------------------------------------------------------
# write balances / append transactions
# ---------------------------------------------------------------------------

def build_balances_doc(project: Path) -> Dict[str, Any]:
    meta, txns, _ = load_journal(project)
    prices, _ = load_prices(project)
    nm = normalize_meta(meta) if meta else {"accounts": [], "account_map": {}, "opening": {}, "derived": [], "currency": "文"}
    bal = compute_balances(meta, txns) if meta else {}
    accs: List[Dict[str, Any]] = []
    for acc in nm["accounts"]:
        aid = acc["id"]
        item = {
            "id": aid,
            "name": acc.get("name", aid),
            "kind": acc.get("kind", "asset"),
            "owner": acc.get("owner", ""),
            "unit": acc.get("unit", nm["currency"]),
            "value": round(bal.get(aid, 0.0), 6),
            "ledger_var": acc.get("ledger_var") or aid,
        }
        if acc.get("min") is not None:
            item["min"] = acc.get("min")
        accs.append(item)
    for d in nm["derived"]:
        did = str(d.get("id"))
        accs.append({
            "id": did,
            "name": d.get("name", did),
            "kind": d.get("kind", "liability"),
            "owner": d.get("owner", ""),
            "unit": d.get("unit", nm["currency"]),
            "value": round(bal.get(did, 0.0), 6),
            "derived_from": d.get("from") or [],
            "op": d.get("op", "sum"),
            "ledger_var": d.get("ledger_var") or did,
        })
    max_ch = max([t.get("chapter") for t in txns if isinstance(t.get("chapter"), int)] or [0])
    # 汇总只算基础账户；派生账户（如 debt_total=上月+本月）会重复计债
    base_accs = [a for a in accs if not a.get("derived_from")]
    assets = sum(a["value"] for a in base_accs if a.get("kind") == "asset")
    liabilities = sum(a["value"] for a in base_accs if a.get("kind") == "liability")
    return {
        "schema": "novel-style-forge/economy-balances@1",
        "updated_at": now_bj(),
        "currency": nm["currency"],
        "as_of_chapter": max_ch,
        "note": "自动生成：由 world/economy-journal.jsonl 重算，不手改；改流水后重跑 economy_check.py balances <项目> --write",
        "accounts": accs,
        "summary": {
            "assets": round(assets, 6),
            "liabilities": round(liabilities, 6),
            "net_worth": round(assets - liabilities, 6),
            "pending_prices": len([
                r for r in (prices.get("rows") or [])
                if isinstance(r, dict) and price_status(r) == "待定"
            ]),
            "transactions": len(txns),
        },
    }


def write_balances(project: Path) -> Dict[str, Any]:
    doc = build_balances_doc(project)
    write_json(project / BALANCES_REL, doc)
    return doc


def append_transactions(project: Path, chapter: int, transactions: List[Dict[str, Any]]) -> int:
    """把本章流水追加到 jsonl 并重算 balances；不负责校验（调用方先 validate）。"""
    project = Path(project).expanduser().resolve()
    jpath = project / JOURNAL_REL
    if not jpath.exists():
        raise FileNotFoundError(f"找不到 {jpath}")
    lines = [ln for ln in jpath.read_text(encoding="utf-8").splitlines() if ln.strip()]
    added = 0
    for tx in transactions or []:
        if not isinstance(tx, dict):
            continue
        obj = dict(tx)
        obj.setdefault("chapter", chapter)
        if not obj.get("id"):
            obj["id"] = f"tx_{len(lines) + added:04d}"
        lines.append(json.dumps(obj, ensure_ascii=False))
        added += 1
    jpath.write_text("\n".join(lines) + "\n", encoding="utf-8")
    write_balances(project)
    return added


# ---------------------------------------------------------------------------
# brief
# ---------------------------------------------------------------------------

def brief(project: Path, chapter: int) -> str:
    project = Path(project).expanduser().resolve()
    if not economy_enabled(project):
        return "### 1.6 物价与账本（经济层）\n- （未建 world/prices.json / economy-journal.jsonl）"
    meta, txns, _ = load_journal(project)
    prices, _ = load_prices(project)
    nm = normalize_meta(meta) if meta else {"accounts": [], "account_map": {}, "opening": {}, "derived": [], "currency": "文"}
    upto = chapter - 1 if chapter > 1 else 0
    bal = compute_balances(meta, txns, upto_chapter=upto) if meta else {}
    L: List[str] = ["### 1.6 物价与账本（经济层）"]
    if not meta:
        L.append("- 流水缺 meta 头；先补 world/economy-journal.jsonl")
        return "\n".join(L)
    acc_bits = []
    for acc in nm["accounts"] + nm["derived"]:
        aid = acc.get("id")
        v = bal.get(aid, 0.0)
        acc_bits.append(f"{acc.get('name', aid)} {v:g}{acc.get('unit', nm['currency'])}")
    L.append(f"- 截至第 {upto} 章：{'｜'.join(acc_bits)}")
    # 常引价格
    rows = [r for r in (prices.get("rows") or []) if isinstance(r, dict)]
    fixed = [r for r in rows if price_status(r) != "待定" and price_value(r) is not None
             and str(r.get("category") or "") != "账务" and not r.get("derived_from")]
    if fixed:
        bits = []
        for r in fixed[:6]:
            bits.append(f"{r.get('name', r.get('id'))} {price_value(r):g}{r.get('unit', '')}")
        L.append("- 价格表：" + "｜".join(bits))
    pending = [r for r in rows if price_status(r) == "待定"]
    if pending:
        L.append("- ⏳ 待定（正文不能写成确定数字）：" + "、".join(str(r.get("name", r.get("id"))) for r in pending))
    # 最近流水（截至上一章）
    recent = [t for t in txns if isinstance(t, dict) and isinstance(t.get("chapter"), int) and t.get("chapter") <= upto]
    if recent:
        L.append("- 最近流水：")
        for t in recent[-3:]:
            ps = _transaction_postings(t)
            seg = "；".join(f"{p.get('account')} {as_num(p.get('delta')) or 0:+g}" for p in ps)
            L.append(f"  - 第{t.get('chapter')}章 {t.get('id', '')} {t.get('type', '')} {as_num(t.get('amount')) or 0:g}（{seg or '无余额变动'}）{(' — ' + str(t.get('note', ''))) if t.get('note') else ''}")
    else:
        L.append("- 最近流水：（无）")
    return "\n".join(L)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def cmd_check(args: argparse.Namespace) -> int:
    project = Path(args.project).expanduser().resolve()
    if not economy_enabled(project):
        print(f"[SKIP] 未启用经济层（缺 {PRICES_REL.as_posix()} / {JOURNAL_REL.as_posix()}）")
        return 0
    res = validate(project, chapter=args.chapter, scan_text=not args.no_text)
    if args.json_out:
        out = Path(args.json_out).expanduser().resolve()
        write_json(out, res)
    status = "OK" if not res["errors"] else "FAIL"
    print(f"[{status}] 经济层检查：{project.name}" + (f" 第{args.chapter}章" if args.chapter else ""))
    print(f"  流水 {res['tx_count']} 条｜ERROR {len(res['errors'])}｜WARN {len(res['warnings'])}")
    for e in res["errors"]:
        print(f"  [ERROR] {e}")
    for w in res["warnings"]:
        print(f"  [WARN] {w}")
    if res['balances']:
        print("  余额：" + "｜".join(f"{k}={v:g}" for k, v in res['balances'].items()))
    if res["errors"] or (args.strict and res["warnings"]):
        return 1
    return 0


def cmd_brief(args: argparse.Namespace) -> int:
    project = Path(args.project).expanduser().resolve()
    print(brief(project, args.chapter))
    return 0


def cmd_balances(args: argparse.Namespace) -> int:
    project = Path(args.project).expanduser().resolve()
    if not economy_enabled(project):
        print(f"[FAIL] 未启用经济层：{project}")
        return 2
    if args.write:
        doc = write_balances(project)
        print(f"[OK] 已重算余额：{project / BALANCES_REL}")
    else:
        doc = build_balances_doc(project)
    for a in doc.get("accounts", []):
        print(f"- {a.get('name')}（{a.get('id')}）：{a.get('value'):g}{a.get('unit', '')}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="economy_check", description="物价与记账 P0：价格表 + 流水 + 余额校验")
    sub = p.add_subparsers(dest="command", required=True)

    pc = sub.add_parser("check", help="校验经济层")
    pc.add_argument("project")
    pc.add_argument("--chapter", type=int, default=None)
    pc.add_argument("--no-text", action="store_true", help="不扫描正文金额口径")
    pc.add_argument("--strict", action="store_true", help="WARN 也返回 1")
    pc.add_argument("--json-out", default="")
    pc.set_defaults(func=cmd_check)

    pb = sub.add_parser("brief", help="输出写前经济状态条")
    pb.add_argument("project")
    pb.add_argument("--chapter", type=int, default=1)
    pb.set_defaults(func=cmd_brief)

    pbal = sub.add_parser("balances", help="重算余额")
    pbal.add_argument("project")
    pbal.add_argument("--write", action="store_true", help="写回 world/economy-balances.json")
    pbal.set_defaults(func=cmd_balances)
    return p


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except FileNotFoundError as e:
        print(f"[FAIL] {e}")
        return 2
    except Exception as e:  # pragma: no cover
        print(f"[FAIL] {type(e).__name__}: {e}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
