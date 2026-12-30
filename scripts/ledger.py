#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ledger.py — 长篇写作「账本」（novel-style-forge，v3.17 起）

解决长篇写到后面必错的三类事：时间、数值、倒计时。
账本文件：<项目>/world/ledger.json（唯一事实源；改了它才算改了账）

子命令：
  init       建立 world/ledger.json 模板
  check      自动算账：日期不倒退、变量加减守恒、倒计时到期、限额未超、持有者合法
  brief      输出写前「状态条」（可直接贴到 brief.md 顶部）
  reconcile  扫正文里的数字，和账本对账（patterns 命中值不一致就报）

账本结构（schema=novel-style-forge/ledger@1）：
{
  "schema": "novel-style-forge/ledger@1",
  "updated_at": "",
  "calendar": {"era": "某年", "day_index": 1, "label": "某年正月初一", "time": "晨", "chapter": 1},
  "days": [{"index": 1, "label": "某年正月初一", "chapter": 1, "note": ""}],
  "variables": [{
      "id": "cash", "name": "主角手头现钱", "owner": "hero", "unit": "文",
      "value": 0, "min": 0,
      "history": [{"chapter": 1, "before": 0, "change": 100, "after": 100, "why": "…"}],
      "derived_from": [],
      "patterns": ["手头(?:只)?剩(\\d+)文"]
  }],
  "clocks": [{"id": "c1", "name": "三天之约", "start_day": 1, "span_days": 3,
              "due_day": 4, "due_time": "", "status": "open|done|dropped",
              "closed_day": null, "chapter": 1, "note": ""}],
  "limits": [{"id": "xi_daily", "name": "换息一日上限", "owner": "hero",
              "limit": 3, "used": 0, "day_index": 7, "note": "一日不过三"}],
  "holders": [{"item": "旧副册", "holder": "hejian", "since_chapter": 3, "note": ""}]
}
"""
from __future__ import annotations

import argparse
import copy
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

BEIJING = timezone(timedelta(hours=8))
SCHEMA = "novel-style-forge/ledger@1"
SPECIAL_OWNERS = ("world", "group", "public", "none", "unknown", "lost")
EPS = 1e-6


def now_bj() -> str:
    return datetime.now(BEIJING).strftime("%Y-%m-%dT%H:%M:%S+08:00")


def load_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def ledger_path(project: Path) -> Path:
    return project / "world" / "ledger.json"


# ---------------------------------------------------------------------------
# 默认结构 / init
# ---------------------------------------------------------------------------

def empty_ledger() -> Dict[str, Any]:
    return {
        "schema": SCHEMA,
        "updated_at": "",
        "calendar": {"era": "", "day_index": 1, "label": "", "time": "", "chapter": 0},
        "days": [],
        "variables": [],
        "clocks": [],
        "limits": [],
        "holders": [],
    }


def normalize(data: Any) -> Dict[str, Any]:
    if not isinstance(data, dict):
        data = {}
    base = empty_ledger()
    for k, v in base.items():
        data.setdefault(k, v)
    if not isinstance(data.get("calendar"), dict):
        data["calendar"] = base["calendar"]
    for k in ("days", "variables", "clocks", "limits", "holders"):
        if not isinstance(data.get(k), list):
            data[k] = []
    return data


# ---------------------------------------------------------------------------
# 检查（自动算账）
# ---------------------------------------------------------------------------

def _num(x: Any) -> Optional[float]:
    if isinstance(x, (int, float)) and not isinstance(x, bool):
        return float(x)
    return None


def check_ledger(data: Dict[str, Any], role_ids: Optional[set] = None) -> Tuple[List[str], List[str], List[str]]:
    """返回 (errors, warnings, info)。"""
    errors: List[str] = []
    warnings: List[str] = []
    info: List[str] = []
    d = normalize(data)
    cal = d["calendar"]
    day_now = cal.get("day_index")
    if not isinstance(day_now, int) or day_now < 1:
        errors.append(f"calendar.day_index 必须是 ≥1 的整数（现在: {day_now!r}）")
        day_now = None
    if not cal.get("label"):
        warnings.append("calendar.label 为空（写清「庚子年五月十六」这类世界历，写前状态条才有用）")

    # 1. 日历 / 天表
    seen_days: Dict[int, Dict[str, Any]] = {}
    last_chapter = None
    for i, d0 in enumerate(d["days"], 1):
        if not isinstance(d0, dict) or not isinstance(d0.get("index"), int):
            errors.append(f"days[{i}] 缺整数 index")
            continue
        idx = d0["index"]
        if idx in seen_days:
            errors.append(f"days 里第 {idx} 天重复登记")
        seen_days[idx] = d0
        ch = d0.get("chapter")
        if last_chapter is not None and isinstance(ch, int) and ch < last_chapter:
            warnings.append(f"days 第 {idx} 天 chapter={ch} 小于上一条的 chapter={last_chapter}（章序倒挂）")
        if isinstance(ch, int):
            last_chapter = ch
    if day_now is not None:
        if seen_days and day_now not in seen_days:
            warnings.append(f"calendar.day_index={day_now} 在 days 天表里没有对应条目（补一条 label/chapter）")
        if seen_days and max(seen_days) > day_now:
            errors.append(f"days 天表里有晚于当前日的条目（day_index={day_now}，表里最大 {max(seen_days)}）")
    if seen_days:
        idxs = sorted(seen_days)
        gaps = [x for x in range(idxs[0], idxs[-1] + 1) if x not in seen_days]
        if gaps:
            warnings.append(f"days 天表跳了这些天: {gaps}（空档可以，但确认没写漏日期）")

    # 2. 变量（数值账）
    var_map: Dict[str, Dict[str, Any]] = {}
    for i, v in enumerate(d["variables"], 1):
        if not isinstance(v, dict) or not v.get("id"):
            errors.append(f"variables[{i}] 缺 id")
            continue
        vid = v["id"]
        if vid in var_map:
            errors.append(f"变量 id 重复: {vid}")
        var_map[vid] = v
    for vid, v in var_map.items():
        val = _num(v.get("value"))
        if val is None:
            errors.append(f"变量 {vid} 的 value 不是数字: {v.get('value')!r}")
            continue
        owner = v.get("owner")
        if owner and role_ids is not None and owner not in role_ids and owner not in SPECIAL_OWNERS:
            errors.append(f"变量 {vid} 的 owner={owner} 不是 roles.json 里的角色 id")
        hist = v.get("history") or []
        if not isinstance(hist, list):
            errors.append(f"变量 {vid} 的 history 必须是数组")
            hist = []
        prev_after: Optional[float] = None
        prev_ch: Optional[int] = None
        for j, h in enumerate(hist, 1):
            if not isinstance(h, dict):
                errors.append(f"变量 {vid} history[{j}] 不是对象")
                continue
            b, c, a = _num(h.get("before")), _num(h.get("change")), _num(h.get("after"))
            if None in (b, c, a):
                errors.append(f"变量 {vid} history[{j}] 的 before/change/after 必须都是数字")
                continue
            if abs((b + c) - a) > EPS:
                errors.append(f"变量 {vid} history[{j}] 算错: {b:g} {c:+g} ≠ {a:g}")
            if prev_after is not None and abs(b - prev_after) > EPS:
                errors.append(f"变量 {vid} history[{j}] 断链: 上一条 after={prev_after:g}，本条 before={b:g}")
            if prev_ch is not None and isinstance(h.get("chapter"), int) and h["chapter"] < prev_ch:
                warnings.append(f"变量 {vid} history[{j}] chapter={h['chapter']} 小于上一条 {prev_ch}")
            if isinstance(h.get("chapter"), int):
                prev_ch = h["chapter"]
            prev_after = a
        if hist:
            last_a = _num(hist[-1].get("after")) if isinstance(hist[-1], dict) else None
            if isinstance(last_a, (int, float)) and abs(last_a - val) > EPS:
                errors.append(f"变量 {vid} 的 value={val:g} 与 history 最后一条 after={last_a:g} 不符")
        mn = _num(v.get("min"))
        if mn is not None and val < mn - EPS:
            errors.append(f"变量 {vid} 低于下限 min={mn:g}（现在 {val:g}）")
        mx = _num(v.get("max"))
        if mx is not None and val > mx + EPS:
            warnings.append(f"变量 {vid} 超过上限 max={mx:g}（现在 {val:g}）")

    # 派生变量：值 = 组成项之和
    for vid, v in var_map.items():
        deps = v.get("derived_from") or []
        if not isinstance(deps, list) or not deps:
            continue
        total = 0.0
        ok = True
        for dep in deps:
            dv = var_map.get(dep)
            if not dv or _num(dv.get("value")) is None:
                errors.append(f"派生变量 {vid} 引用了不存在的变量: {dep}")
                ok = False
                break
            total += float(dv["value"])
        if ok:
            val = _num(v.get("value"))
            if val is not None and abs(total - val) > EPS:
                errors.append(f"派生变量 {vid}: value={val:g} 但 {'+'.join(deps)}={total:g}（应等于组成项之和）")

    # 3. 倒计时（clocks）
    for i, c in enumerate(d["clocks"], 1):
        if not isinstance(c, dict) or not c.get("id"):
            errors.append(f"clocks[{i}] 缺 id")
            continue
        cid = c["id"]
        sd, sp, dd = c.get("start_day"), c.get("span_days"), c.get("due_day")
        if not all(isinstance(x, int) for x in (sd, sp, dd)):
            errors.append(f"倒计时 {cid} 的 start_day / span_days / due_day 必须是整数")
            continue
        if dd != sd + sp:
            errors.append(f"倒计时 {cid} 到期日算错: due_day={dd} ≠ start_day {sd} + span_days {sp}")
        status = c.get("status", "open")
        if status not in ("open", "done", "dropped"):
            errors.append(f"倒计时 {cid} 的 status 只能是 open/done/dropped（现在 {status!r}）")
        if status == "open" and day_now is not None:
            if day_now > dd:
                warnings.append(f"倒计时 {cid}「{c.get('name', '')}」已过期 {day_now - dd} 天仍未结（到期第 {dd} 天）")
            elif day_now == dd:
                info.append(f"倒计时 {cid}「{c.get('name', '')}」今天到期" + (f"（{c.get('due_time')}）" if c.get("due_time") else ""))
        if status == "done" and c.get("closed_day") is None:
            warnings.append(f"倒计时 {cid} 标记 done 但缺 closed_day（哪一天结的）")

    # 4. 限额（limits，如换息一日不过三）
    for i, lim in enumerate(d["limits"], 1):
        if not isinstance(lim, dict) or not lim.get("id"):
            errors.append(f"limits[{i}] 缺 id")
            continue
        lid = lim["id"]
        mx, used, ld = lim.get("limit"), lim.get("used"), lim.get("day_index")
        if not all(isinstance(x, (int, float)) for x in (mx, used, ld)):
            errors.append(f"限额 {lid} 的 limit / used / day_index 必须是数字")
            continue
        if used < 0:
            errors.append(f"限额 {lid} 的 used 不能为负: {used}")
        if used > mx + EPS:
            errors.append(f"限额 {lid}「{lim.get('name', '')}」超限: 已用 {used:g} / 上限 {mx:g}")
        if day_now is not None and ld < day_now:
            warnings.append(f"限额 {lid} 停在 day_index={ld}，当前已是第 {day_now} 天——跨日了，本章 patch 记得把 used 归零")
        elif day_now is not None and ld > day_now:
            errors.append(f"限额 {lid} 的 day_index={ld} 晚于当前日 {day_now}")

    # 5. 物品持有者（holders）
    for i, h in enumerate(d["holders"], 1):
        if not isinstance(h, dict) or not h.get("item"):
            errors.append(f"holders[{i}] 缺 item")
            continue
        holder = h.get("holder")
        if role_ids is not None and holder not in role_ids and holder not in SPECIAL_OWNERS:
            errors.append(f"物品「{h['item']}」的 holder={holder} 不是 roles.json 里的角色 id")

    return errors, warnings, info


def role_ids_of(project: Path) -> Optional[set]:
    data = load_json(project / "roles" / "roles.json", None)
    if not isinstance(data, dict):
        return None
    return {r.get("id") for r in data.get("roles", []) if isinstance(r, dict) and r.get("id")}


# ---------------------------------------------------------------------------
# patch 应用（供 chapter_commit 调用）
# ---------------------------------------------------------------------------

def has_ledger_patch(patch: Dict[str, Any]) -> bool:
    keys = ("ledger_day", "ledger_days_add", "ledger_var_deltas", "ledger_var_set", "ledger_vars_add",
            "ledger_clocks_add", "ledger_clocks_updates", "ledger_limits_add", "ledger_limits_updates",
            "ledger_holders_set")
    return any(k in (patch or {}) for k in keys)


def _as_list(v: Any) -> List[Any]:
    return v if isinstance(v, list) else ([v] if isinstance(v, dict) else [])


def apply_ledger_patch(ledger: Dict[str, Any], patch: Dict[str, Any], chapter: int) -> Dict[str, int]:
    """把 patch 里的 ledger_* 应用到账本，返回计数。抛 ValueError（调用方负责回滚）。"""
    d = normalize(copy.deepcopy(ledger))  # 先深拷贝：末尾要 clear+update 回调用方对象，不能就地算
    stats = {"day": 0, "days_added": 0, "vars_added": 0, "var_updates": 0,
             "clocks_added": 0, "clocks_updated": 0, "limits": 0, "holders": 0}

    day = patch.get("ledger_day")
    if isinstance(day, dict):
        cal = d["calendar"]
        for k in ("era", "day_index", "label", "time"):
            if k in day:
                cal[k] = day[k]
        cal["chapter"] = int(day.get("chapter", chapter))
        stats["day"] += 1

    for item in _as_list(patch.get("ledger_days_add")):
        if not isinstance(item, dict) or not isinstance(item.get("index"), int):
            continue
        item = dict(item)
        item.setdefault("chapter", chapter)
        d["days"] = [x for x in d["days"] if not (isinstance(x, dict) and x.get("index") == item["index"])]
        d["days"].append(item)
        stats["days_added"] += 1
    d["days"].sort(key=lambda x: x.get("index", 0) if isinstance(x, dict) else 0)

    # 新变量
    var_map = {v.get("id"): v for v in d["variables"] if isinstance(v, dict) and v.get("id")}
    for item in _as_list(patch.get("ledger_vars_add")):
        if not isinstance(item, dict) or not item.get("id"):
            continue
        item = dict(item)
        item.setdefault("value", 0)
        item.setdefault("history", [])
        item.setdefault("patterns", [])
        if item["id"] in var_map:
            var_map[item["id"]].update(item)
        else:
            d["variables"].append(item)
            var_map[item["id"]] = item
        stats["vars_added"] += 1

    # 增量（change）与直接设值（set）
    def _apply(vid: str, before: float, after: float, why: str, ch: int) -> None:
        v = var_map.get(vid)
        if v is None:
            raise ValueError(f"ledger patch 引用了不存在的变量 id: {vid}")
        v.setdefault("history", []).append({
            "chapter": int(ch), "before": before, "change": round(after - before, 6),
            "after": after, "why": why,
        })
        v["value"] = after

    for upd in _as_list(patch.get("ledger_var_deltas")):
        if not isinstance(upd, dict) or not upd.get("id"):
            continue
        vid = upd["id"]
        v = var_map.get(vid)
        if v is None:
            raise ValueError(f"ledger_var_deltas 引用了不存在的变量 id: {vid}")
        cur = v.get("value", 0)
        delta = upd.get("change", upd.get("delta", 0))
        if not isinstance(cur, (int, float)) or not isinstance(delta, (int, float)):
            raise ValueError(f"变量 {vid} 的当前值/增量不是数字: {cur!r} / {delta!r}")
        _apply(vid, cur, cur + delta, str(upd.get("why", "")), upd.get("chapter", chapter))
        stats["var_updates"] += 1

    for upd in _as_list(patch.get("ledger_var_set")):
        if not isinstance(upd, dict) or not upd.get("id"):
            continue
        vid = upd["id"]
        v = var_map.get(vid)
        if v is None:
            raise ValueError(f"ledger_var_set 引用了不存在的变量 id: {vid}")
        cur = v.get("value", 0)
        new = upd.get("value")
        if not isinstance(cur, (int, float)) or not isinstance(new, (int, float)):
            raise ValueError(f"变量 {vid} 的当前值/新值不是数字: {cur!r} / {new!r}")
        _apply(vid, cur, new, str(upd.get("why", "")), upd.get("chapter", chapter))
        stats["var_updates"] += 1

    # 倒计时
    clk_map = {c.get("id"): c for c in d["clocks"] if isinstance(c, dict) and c.get("id")}
    for item in _as_list(patch.get("ledger_clocks_add")):
        if not isinstance(item, dict) or not item.get("id"):
            continue
        item = dict(item)
        item.setdefault("chapter", chapter)
        if "due_day" not in item and isinstance(item.get("start_day"), int) and isinstance(item.get("span_days"), int):
            item["due_day"] = item["start_day"] + item["span_days"]
        d["clocks"] = [c for c in d["clocks"] if not (isinstance(c, dict) and c.get("id") == item["id"])]
        d["clocks"].append(item)
        clk_map[item["id"]] = item
        stats["clocks_added"] += 1
    for upd in _as_list(patch.get("ledger_clocks_updates")):
        if not isinstance(upd, dict) or not upd.get("id"):
            continue
        c = clk_map.get(upd["id"])
        if c is None:
            raise ValueError(f"ledger_clocks_updates 引用了不存在的倒计时 id: {upd['id']}")
        c.update({k: v for k, v in upd.items() if k != "id"})
        stats["clocks_updated"] += 1

    # 限额
    lim_map = {l.get("id"): l for l in d["limits"] if isinstance(l, dict) and l.get("id")}
    for item in _as_list(patch.get("ledger_limits_add")):
        if not isinstance(item, dict) or not item.get("id"):
            continue
        item = dict(item)
        item.setdefault("day_index", d["calendar"].get("day_index", 1))
        d["limits"] = [l for l in d["limits"] if not (isinstance(l, dict) and l.get("id") == item["id"])]
        d["limits"].append(item)
        lim_map[item["id"]] = item
        stats["limits"] += 1
    for upd in _as_list(patch.get("ledger_limits_updates")):
        if not isinstance(upd, dict) or not upd.get("id"):
            continue
        lim = lim_map.get(upd["id"])
        if lim is None:
            raise ValueError(f"ledger_limits_updates 引用了不存在的限额 id: {upd['id']}")
        lim.update({k: v for k, v in upd.items() if k != "id"})
        if "used" in upd and "day_index" not in upd:
            lim["day_index"] = d["calendar"].get("day_index", lim.get("day_index"))
        stats["limits"] += 1

    # 持有者
    for item in _as_list(patch.get("ledger_holders_set")):
        if not isinstance(item, dict) or not item.get("item"):
            continue
        ent = dict(item)
        ent.setdefault("since_chapter", chapter)
        d["holders"] = [x for x in d["holders"] if not (isinstance(x, dict) and x.get("item") == ent["item"])]
        d["holders"].append(ent)
        stats["holders"] += 1

    d["updated_at"] = now_bj()
    ledger.clear()
    ledger.update(d)
    return stats


# ---------------------------------------------------------------------------
# 写前状态条
# ---------------------------------------------------------------------------

def render_brief(data: Dict[str, Any], chapter: Optional[int] = None) -> str:
    d = normalize(data)
    cal = d["calendar"]
    head = f"【写前状态条】第 {cal.get('day_index', '?')} 天"
    if cal.get("label"):
        head += f" · {cal['label']}"
    if cal.get("time"):
        head += f" {cal['time']}"
    if chapter is not None:
        head += f"｜截至第 {chapter} 章"
    lines = [head]
    day_now = cal.get("day_index")
    open_clocks = [c for c in d["clocks"] if isinstance(c, dict) and c.get("status", "open") == "open"]
    if open_clocks:
        parts = []
        for c in sorted(open_clocks, key=lambda x: x.get("due_day", 0)):
            dd = c.get("due_day")
            rel = ""
            if isinstance(dd, int) and isinstance(day_now, int):
                diff = dd - day_now
                rel = "今天" if diff == 0 else (f"还有{diff}天" if diff > 0 else f"已过{-diff}天")
            seg = f"{c.get('name', c.get('id'))}（{rel}"
            if c.get("due_time"):
                seg += f" {c['due_time']}"
            seg += "）"
            parts.append(seg)
        lines.append("⏳ 倒计时：" + "；".join(parts))
    for v in d["variables"]:
        if not isinstance(v, dict):
            continue
        val = v.get("value")
        line = f"• {v.get('name', v.get('id'))}：{val}{v.get('unit', '')}"
        deps = v.get("derived_from") or []
        if deps:
            parts = []
            for dep in deps:
                dv = next((x for x in d["variables"] if isinstance(x, dict) and x.get("id") == dep), None)
                if dv:
                    parts.append(f"{dv.get('name', dep)}{dv.get('value')}{dv.get('unit', '')}")
            if parts:
                line += f"（={'＋'.join(parts)}）"
        lines.append(line)
    for lim in d["limits"]:
        if not isinstance(lim, dict):
            continue
        stale = "，⚠️跨日未重置" if isinstance(lim.get("day_index"), int) and isinstance(day_now, int) and lim["day_index"] < day_now else ""
        lines.append(f"⚡ {lim.get('name', lim.get('id'))}：今日已用 {lim.get('used')}/{lim.get('limit')}{stale}")
    if d["holders"]:
        lines.append("🗝 物品：" + "；".join(f"{h.get('item')}→{h.get('holder')}" for h in d["holders"] if isinstance(h, dict)))
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 正文数字对账
# ---------------------------------------------------------------------------

NUM_TOKEN = re.compile(r"[0-9零〇一二三四五六七八九十百千万两]+(?:多)?(?:文|两|副|剂|息|天|年|岁|个月|月|日|个|道|人|斤|石|里|步)")
CN_DIGITS = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5,
             "六": 6, "七": 7, "八": 8, "九": 9}


def cn_to_num(s: str) -> Optional[float]:
    """把 120 / 一百二十 / 三百 / 十五 这类数字转成数值；转不了返回 None。"""
    s = (s or "").strip()
    if not s:
        return None
    if re.fullmatch(r"\d+(\.\d+)?", s):
        return float(s)
    if not all(ch in CN_DIGITS or ch in "十百千万" for ch in s):
        return None
    total, section, number = 0, 0, 0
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
            section, number = 0, 0
    return float(total + section + number)


def reconcile_text(data: Dict[str, Any], text: str, chapter: Optional[int] = None) -> Tuple[List[str], List[str], List[str]]:
    """返回 (mismatches, unchecked_tokens, notes)。patterns 命中值 != 账本 value 记 mismatch。"""
    d = normalize(data)
    mismatches: List[str] = []
    notes: List[str] = []
    for v in d["variables"]:
        if not isinstance(v, dict):
            continue
        pats = v.get("patterns") or []
        if not isinstance(pats, list):
            continue
        val = v.get("value")
        for pat in pats:
            try:
                rx = re.compile(pat)
            except re.error as e:
                notes.append(f"变量 {v.get('id')} 的 pattern 非法: {pat}（{e}）")
                continue
            for m in rx.finditer(text):
                raw = next((g for g in m.groups() if g), None) or m.group(0)
                num = cn_to_num(str(raw))
                if num is None or not isinstance(val, (int, float)):
                    continue
                if abs(num - float(val)) > EPS:
                    ctx = text[max(0, m.start() - 20): m.end() + 20].replace("\n", " ")
                    mismatches.append(
                        f"变量「{v.get('name', v.get('id'))}」账本={val}{v.get('unit', '')}，正文命中「{m.group(0)}」≈{num:g}…上下文：{ctx}")
    tokens = [m.group(0) for m in NUM_TOKEN.finditer(text)]
    if chapter is not None:
        notes.append(f"第 {chapter} 章正文含数字量词 {len(tokens)} 处")
    return mismatches, tokens, notes


# ---------------------------------------------------------------------------
# extract：正文 → patch 草稿（人确认再 commit）
# ---------------------------------------------------------------------------

DATE_RX = re.compile(r"(?:[一二三四五六七八九十正冬腊]+月)?(?:初[一二三四五六七八九十]+|[一二三四五六七八九十]+[日号])")
RELDAY_RX = re.compile(r"次日|次晨|第二天|翌日|隔日|当天夜里|当夜|傍晚|清晨|天亮|中午|未时|午时|辰时|巳时|申时|酉时")


def extract_draft(data: Dict[str, Any], text: str, chapter: int) -> Dict[str, Any]:
    d = normalize(data)
    tokens = [m.group(0) for m in NUM_TOKEN.finditer(text)]
    by_unit: Dict[str, Dict[str, int]] = {}
    for tk in tokens:
        m = re.match(r"^(.*?)(文|两|副|剂|息|天|年|岁|个月|月|日|个|道|人|斤|石|里|步)$", tk)
        if not m:
            continue
        num, unit = m.group(1), m.group(2)
        by_unit.setdefault(unit, {})
        by_unit[unit][num] = by_unit[unit].get(num, 0) + 1
    dates = DATE_RX.findall(text)
    reldays = RELDAY_RX.findall(text)
    return {
        "_note": "ledger.py extract 自动抽取草稿（未提交）。人工核对后，把确认的项并入本章 patch 的 ledger_* 字段，再 chapter_commit。",
        "chapter": chapter,
        "detected_dates": sorted(set(dates)),
        "relative_time_words": sorted(set(reldays)),
        "tokens_by_unit": by_unit,
        "ledger_snapshot": {
            "calendar": d["calendar"],
            "variables": {v.get("id"): {"name": v.get("name"), "value": v.get("value"), "unit": v.get("unit")} for v in d["variables"] if isinstance(v, dict)},
            "limits": {l.get("id"): {"used": l.get("used"), "limit": l.get("limit"), "day_index": l.get("day_index")} for l in d["limits"] if isinstance(l, dict)},
            "open_clocks": [{"id": c.get("id"), "name": c.get("name"), "due_day": c.get("due_day"), "due_time": c.get("due_time")} for c in d["clocks"] if isinstance(c, dict) and c.get("status", "open") == "open"],
            "holders": {h.get("item"): h.get("holder") for h in d["holders"] if isinstance(h, dict)},
        },
        "suggested": {
            "ledger_day": {"day_index": None, "label": "", "time": "", "note": "从 detected_dates/relative_time_words 里选，day_index=上一天+过了几天"},
            "ledger_days_add": [],
            "ledger_var_deltas": [],
            "ledger_var_set": [],
            "ledger_clocks_add": [],
            "ledger_clocks_updates": [],
            "ledger_limits_updates": [{"id": x.get("id"), "used": 0, "day_index": None, "note": "跨日先归零，再按正文用了几息改成 N"} for x in d["limits"] if isinstance(x, dict)],
            "ledger_holders_set": [],
            "hints": "钱/物/药/息的变化逐条写 {id, change, why}；没有变化的省略；新倒计时写 {id,name,start_day,span_days,due_day,status:'open'}",
        },
    }


def cmd_extract(args: argparse.Namespace) -> int:
    project = Path(args.project_dir).expanduser().resolve()
    p = ledger_path(project)
    if not p.exists():
        print(f"[FAIL] 找不到账本: {p}")
        return 2
    body = Path(args.draft).expanduser().resolve()
    if not body.exists():
        print(f"[FAIL] 找不到正文: {body}")
        return 2
    data = normalize(load_json(p, {}) or {})
    text = body.read_text(encoding="utf-8")
    chapter = args.chapter if args.chapter is not None else 0
    draft = extract_draft(data, text, chapter)
    out = Path(args.out).expanduser().resolve() if args.out else body.parent / "ledger-patch.draft.json"
    write_json(out, draft)
    print(f"[OK] 账本 patch 草稿: {out}")
    print(f"  日期词: {', '.join(draft['detected_dates']) or '—'}｜相对时间: {', '.join(draft['relative_time_words']) or '—'}")
    for unit, nums in draft["tokens_by_unit"].items():
        if unit in ("文", "剂", "副", "息"):
            print(f"  含「{unit}」的数字: " + "  ".join(f"{k}×{v}" for k, v in nums.items()))
    print("  下一步：人工核对草稿里的 ledger_snapshot 与 suggested，改完并进 chapter patch 的 ledger_* 字段再 commit。")
    return 0


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def cmd_init(args: argparse.Namespace) -> int:
    project = Path(args.project_dir).expanduser().resolve()
    p = ledger_path(project)
    if p.exists() and not args.force:
        print(f"[SKIP] 账本已存在: {p}（要覆盖加 --force）")
        return 0
    data = empty_ledger()
    data["updated_at"] = now_bj()
    write_json(p, data)
    print(f"[OK] 已建账本模板: {p}")
    print("下一步：填 calendar / days / variables / clocks / limits / holders，再跑 `ledger.py check <项目>`")
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    project = Path(args.project_dir).expanduser().resolve()
    p = ledger_path(project)
    if not p.exists():
        print(f"[FAIL] 找不到账本: {p}（先跑 `ledger.py init <项目>`）")
        return 2
    data = normalize(load_json(p, {}) or {})
    errors, warnings, info = check_ledger(data, role_ids_of(project))
    print(f"账本检查: {'通过' if not errors else '失败'} | 错误 {len(errors)} | 警告 {len(warnings)}")
    if errors:
        print("\n[错误]")
        for e in errors:
            print(f"  - {e}")
    if warnings:
        print("\n[警告/待补全]")
        for w in warnings:
            print(f"  - {w}")
    if info:
        print("\n[提示]")
        for i in info:
            print(f"  - {i}")
    if not errors and not warnings:
        print("账本平：日期不倒流、加减守恒、倒计时与限额正常。")
    if args.json:
        write_json(Path(args.json).expanduser().resolve(),
                   {"ok": not errors, "errors": errors, "warnings": warnings, "info": info})
    return 0 if not errors else 2


def cmd_brief(args: argparse.Namespace) -> int:
    project = Path(args.project_dir).expanduser().resolve()
    p = ledger_path(project)
    if not p.exists():
        print(f"[FAIL] 找不到账本: {p}（先跑 `ledger.py init <项目>`）")
        return 2
    data = normalize(load_json(p, {}) or {})
    text = render_brief(data, chapter=args.chapter)
    print(text)
    if args.out:
        out = Path(args.out).expanduser().resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text + "\n", encoding="utf-8")
        print(f"\n[OK] 状态条已写入: {out}")
    return 0


def cmd_reconcile(args: argparse.Namespace) -> int:
    project = Path(args.project_dir).expanduser().resolve()
    p = ledger_path(project)
    if not p.exists():
        print(f"[FAIL] 找不到账本: {p}")
        return 2
    data = normalize(load_json(p, {}) or {})
    body = Path(args.draft).expanduser().resolve()
    if not body.exists():
        print(f"[FAIL] 找不到正文: {body}")
        return 2
    text = body.read_text(encoding="utf-8")
    mismatches, tokens, notes = reconcile_text(data, text, chapter=args.chapter)
    print(f"正文对账: {'通过' if not mismatches else '有出入'} | 不一致 {len(mismatches)} 处 | 数字量词 {len(tokens)} 处")
    for n in notes:
        print(f"  · {n}")
    if mismatches:
        print("\n[对不上账]")
        for m in mismatches:
            print(f"  - {m}")
    from collections import Counter
    c = Counter(tokens)
    if c:
        print("\n[正文数字清单（人工过一眼）] " + "  ".join(f"{k}×{v}" for k, v in c.most_common(20)))
    if args.json:
        write_json(Path(args.json).expanduser().resolve(),
                   {"ok": not mismatches, "mismatches": mismatches, "tokens": dict(c)})
    return (2 if mismatches else 0) if args.strict else 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="ledger", description="长篇写作账本：时间/数值/倒计时 自动算账")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("init", help="建立 world/ledger.json 模板")
    p.add_argument("project_dir")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("check", help="自动算账")
    p.add_argument("project_dir")
    p.add_argument("--json", default="")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("brief", help="输出写前状态条")
    p.add_argument("project_dir")
    p.add_argument("--chapter", type=int, default=None, help="截至第几章（显示在标题）")
    p.add_argument("--out", default="", help="同时写入文件（如 brief 顶部）")
    p.set_defaults(func=cmd_brief)

    p = sub.add_parser("extract", help="正文 → ledger patch 草稿（人确认再 commit）")
    p.add_argument("project_dir")
    p.add_argument("draft")
    p.add_argument("--chapter", type=int, default=None)
    p.add_argument("--out", default="")
    p.set_defaults(func=cmd_extract)

    p = sub.add_parser("reconcile", help="正文数字对账")
    p.add_argument("project_dir")
    p.add_argument("draft")
    p.add_argument("--chapter", type=int, default=None)
    p.add_argument("--strict", action="store_true", help="有不一致时退出码 2")
    p.add_argument("--json", default="")
    p.set_defaults(func=cmd_reconcile)
    return ap


def main(argv: Optional[List[str]] = None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    return int(args.func(args) or 0)


if __name__ == "__main__":
    sys.exit(main())