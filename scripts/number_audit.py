#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""number_audit.py — 章后数字/时间核对（v3.20.1）

目的：钱、天数、工钱、名次、字数、干支年份、相对日——这些“算错就出戏”的硬数字，
每写完一章都要过一遍。脚本能做：
  1) 项目规则 world/numeric-facts.json 的自动校验（禁用旧错、算术等式、干支年差、序数守卫）
  2) 把本章所有数字/时间/序数词连上下文抽成人工核对清单 number-audit.md
  3) 打印五问核对法（钱从哪来到哪去 / 出工天数 / 序数 / 年份 / 今天昨天）

用法：
  python -X utf8 scripts/number_audit.py <项目> --chapter 5 --write
  python -X utf8 scripts/number_audit.py <项目> --write          # 全书各章
  python -X utf8 scripts/number_audit.py <项目> --chapter 5 --strict

world/numeric-facts.json（可选；没有也能跑，只是只有人工清单，没有自动规则）：
{
  "equations": [{"id": "wage_month", "expr": "10*10+20*10", "expect": 300, "note": "..."}],
  "forbidden": [{"pattern": "整整十一年", "reason": "..."}],
  "guards": [{"pattern": "念到第十一个[^。\\n]{0,30}彭小江", "chapter": 3, "reason": "..."}]
}
"""
from __future__ import annotations

import argparse
import ast
import datetime
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
try:
    from ledger import cn_to_num
except Exception:  # pragma: no cover
    cn_to_num = None

VERSION = "3.20.4"
FACTS_REL = Path("world") / "numeric-facts.json"
STEMS = "甲乙丙丁戊己庚辛壬癸"
BRANCHES = "子丑寅卯辰巳午未申酉戌亥"
GANZHI60 = [STEMS[i % 10] + BRANCHES[i % 12] for i in range(60)]
CN_NUM = "0-9零〇一二两三四五六七八九十百千万"

MONEY_RX = re.compile(rf"[{CN_NUM}]+(?:文|两|贯|钱)")
DATE_RX = re.compile(
    rf"(?:[{CN_NUM}]+月(?:初[{CN_NUM}]+|[一二三四五六七八九十]+[日号])?|"
    rf"(?:初[{CN_NUM}]+|[一二三四五六七八九十]+[日号])|"
    rf"第[{CN_NUM}]+天|今天|昨天|前天|明天|后天|次日|第二天|次日清早|"
    rf"今年|去年|前年|明年|十?几年前?|整[{CN_NUM}]+年|"
    rf"[甲乙丙丁戊己庚辛壬癸][子丑寅卯辰巳午未申酉戌亥]年|"
    rf"[{CN_NUM}]+岁)"
)
ORDINAL_RX = re.compile(rf"第[{CN_NUM}]+(?:行|个|名|位|页|字|副|剂|包|盒|道|回|次)")
QUANTITY_RX = re.compile(rf"[{CN_NUM}]+(?:天|日|年|月|个人|人|副|剂|包|盒|道|条|层|指|息|下|步|遍|个|位|名|页|字)")
YEAR_CLAIM_RX = re.compile(
    rf"([{STEMS}][{BRANCHES}])年的?[^。\n]{{0,18}}?今年([{STEMS}][{BRANCHES}])[^。\n]{{0,12}}?整整?([{CN_NUM}]+)年"
    r"|"
    rf"([{STEMS}][{BRANCHES}])年[^。\n]{{0,22}}?今年([{STEMS}][{BRANCHES}])[^。\n]{{0,16}}?([{CN_NUM}]+)年"
)
CIRCLED = "①②③④⑤"


def now_bj() -> str:
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).strftime("%Y-%m-%d %H:%M")


def load_json(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def to_num(s: Any) -> Optional[float]:
    s = str("" if s is None else s).strip()
    if not s:
        return None
    if cn_to_num is not None:
        return cn_to_num(s)
    if re.fullmatch(r"\d+(?:\.\d+)?", s):
        return float(s)
    return None


def ganzhi_diff(from_gz: str, to_gz: str) -> Optional[int]:
    """from_gz 到 to_gz 隔多少年（0–59）；不合法返回 None。"""
    if from_gz not in GANZHI60 or to_gz not in GANZHI60:
        return None
    return (GANZHI60.index(to_gz) - GANZHI60.index(from_gz)) % 60


def safe_eval(expr: str) -> Optional[float]:
    try:
        node = ast.parse(expr, mode="eval")
    except Exception:
        return None

    def ev(n: ast.AST) -> float:
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return float(n.value)
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.UAdd, ast.USub)):
            v = ev(n.operand)
            return v if isinstance(n.op, ast.UAdd) else -v
        if isinstance(n, ast.BinOp):
            a, b = ev(n.left), ev(n.right)
            if isinstance(n.op, ast.Add):
                return a + b
            if isinstance(n.op, ast.Sub):
                return a - b
            if isinstance(n.op, ast.Mult):
                return a * b
            if isinstance(n.op, ast.Div):
                return a / b
        raise ValueError("unsupported expr")

    try:
        return ev(node)
    except Exception:
        return None


def _lines_with(text: str, start: int, end: int) -> int:
    return text.count("\n", 0, start) + 1


def _snippet(text: str, start: int, end: int, pad: int = 14) -> str:
    a = max(0, start - pad)
    b = min(len(text), end + pad)
    return text[a:b].replace("\n", " ").strip()


def audit_chapter(project: Path, chapter: int, facts: Optional[Dict[str, Any]] = None, verbose: bool = False) -> Dict[str, Any]:
    """对单章跑数字/时间核对，返回 {errors, warnings, notes, rows, chapter, path}。"""
    project = Path(project).expanduser().resolve()
    ch_dir = None
    for d in (project / "chapters").glob("第*章-*"):
        m = re.match(r"第(\d+)章", d.name)
        if m and int(m.group(1)) == chapter and (d / "正文.md").exists():
            ch_dir = d
            break
    if ch_dir is None:
        return {"chapter": chapter, "errors": [f"找不到第 {chapter} 章正文"], "warnings": [], "notes": [], "rows": [], "path": None}
    body = ch_dir / "正文.md"
    text = body.read_text(encoding="utf-8")
    facts = facts if isinstance(facts, dict) else (load_json(project / FACTS_REL, {}) or {})
    errors: List[str] = []
    warnings: List[str] = []
    notes: List[str] = []

    # 1) 规则：禁用旧错（全书生效）
    for rule in facts.get("forbidden") or []:
        if not isinstance(rule, dict) or not rule.get("pattern"):
            continue
        if rule.get("chapter") not in (None, chapter):
            continue
        try:
            rx = re.compile(rule["pattern"])
        except re.error as e:
            errors.append(f"规则 forbidden 正则非法：{rule['pattern']}（{e}）")
            continue
        for m in rx.finditer(text):
            ln = _lines_with(text, m.start(), m.end())
            errors.append(f"第{ln}行命中禁用写法「{m.group(0)}」：{rule.get('reason', '')}｜{_snippet(text, m.start(), m.end())}")

    # 2) 算术等式（规则自检）
    for eq in facts.get("equations") or []:
        if not isinstance(eq, dict) or not eq.get("expr"):
            continue
        got = safe_eval(str(eq["expr"]))
        exp = to_num(eq.get("expect"))
        if got is None or exp is None:
            errors.append(f"等式规则无法计算：{eq.get('id', eq.get('expr'))} expr={eq.get('expr')} expect={eq.get('expect')}")
            continue
        if abs(got - exp) > 1e-6:
            errors.append(f"等式规则算错：{eq.get('id', eq.get('expr'))} {eq.get('expr')}={got:g} ≠ {exp:g}（{eq.get('note', '')}）")

    # 3) 干支年差：从正文里抓“X年…今年Y…整整N年/…N年”自动验算
    for m in YEAR_CLAIM_RX.finditer(text):
        if m.group(1):
            a, b, nraw = m.group(1), m.group(2), m.group(3)
        else:
            a, b, nraw = m.group(4), m.group(5), m.group(6)
        n = to_num(nraw)
        d = ganzhi_diff(a, b)
        if d is None or n is None:
            continue
        if abs(d - n) > 1e-6:
            ln = _lines_with(text, m.start(), m.end())
            errors.append(f"第{ln}行干支年数算错：{a}→{b} 相隔 {d} 年，正文写「{nraw}年」｜{_snippet(text, m.start(), m.end())}")
        else:
            notes.append(f"干支验算通过：{a}→{b}={d}年")

    # 4) 序数守卫（规则指定某章必须出现的正确写法，防止改回旧错）
    for g in facts.get("guards") or []:
        if not isinstance(g, dict) or not g.get("pattern"):
            continue
        if g.get("chapter") not in (None, chapter):
            continue
        try:
            ok = re.search(g["pattern"], text) is not None
        except re.error as e:
            errors.append(f"规则 guards 正则非法：{g['pattern']}（{e}）")
            continue
        if not ok:
            errors.append(f"序数守卫未命中：缺「{g.get('expect_text') or g['pattern']}」（{g.get('reason', '')}）")

    # 5) 抽人工核对清单：钱 / 时间 / 序数 / 数量
    rows: List[Dict[str, str]] = []
    seen = set()
    for cat, rx in (("钱", MONEY_RX), ("时间", DATE_RX), ("序数", ORDINAL_RX), ("数量", QUANTITY_RX)):
        for m in rx.finditer(text):
            key = (m.start(), m.end())
            if key in seen:
                continue
            seen.add(key)
            rows.append({
                "line": str(_lines_with(text, m.start(), m.end())),
                "category": cat,
                "token": m.group(0),
                "context": _snippet(text, m.start(), m.end()),
            })
    rows.sort(key=lambda r: (int(r["line"]), r["token"]))
    if not facts:
        notes.append("没有 world/numeric-facts.json：跳过自动规则，只出人工核对清单")
    res = {
        "chapter": chapter,
        "chapter_dir": str(ch_dir),
        "body": str(body),
        "errors": errors,
        "warnings": warnings,
        "notes": notes,
        "rows": rows,
        "facts": facts,
        "path": str(ch_dir / "number-audit.md"),
    }
    return res


def render_report(res: Dict[str, Any]) -> str:
    ch = res["chapter"]
    facts = res.get("facts") or {}
    L: List[str] = [f"# 数字与时间核对 · 第 {ch} 章", "", f"> {now_bj()} ｜ number_audit v{VERSION} ｜ 每章写完必跑；自动项全绿也要人工扫一遍清单", ""]
    L.append("## 1. 自动校验")
    if res["errors"]:
        L.append(f"- 判定：**FAIL**｜错误 {len(res['errors'])} 条")
        for e in res["errors"]:
            L.append(f"  - ❌ {e}")
    else:
        L.append("- 判定：**PASS**｜禁用写法 / 算术等式 / 干支年差 / 序数守卫 全部通过")
    if res["notes"]:
        for n in res["notes"]:
            L.append(f"- {n}")
    L.append("")
    L.append("## 2. 五问核对法（人过一遍，30 秒）")
    eqs = facts.get("equations") or []
    if eqs:
        L.append("1. **钱**：每笔收支有来源去向，余额=流水（跑 `economy_check.py check`）。本项目等式：")
        for eq in eqs:
            if isinstance(eq, dict):
                L.append(f"   - `{eq.get('expr')} = {eq.get('expect')}`：{eq.get('note', '')}")
    else:
        L.append("1. **钱**：每笔收支有来源去向，余额=流水（跑 `economy_check.py check`）。")
    L.append("2. **天数/工钱**：实际出工天数、已领/未领、日钱×天数=总额，别把没干的天写成干了。")
    L.append("3. **序数/字数**：第X行、第X个、第X名、第X字、第X页与登记簿前后一致（正册/副册/名单最容易打架）。")
    L.append("4. **年份/年龄**：干支年差=周岁年差（庚寅→庚子=10年，不是11年）；十年一抽/十年之期按周岁算。")
    L.append("5. **相对日**：今天/昨天/明天/三天后必须落在 `ledger.json` 的 day_index 上；“初十还的钱”不能写“昨天还”。")
    L.append("")
    L.append("## 3. 本章数字/时间/序数清单（人工核对）")
    rows = res.get("rows") or []
    if rows:
        L.append("| 行 | 类别 | 词 | 上下文 | 核对 |")
        L.append("|---:|---|---|---|---|")
        for r in rows:
            ctx = (r["context"] or "").replace("|", "｜")
            L.append(f"| {r['line']} | {r['category']} | {r['token']} | {ctx} | ☐ |")
    else:
        L.append("- 本章没有抽到数字/时间词。")
    L.append("")
    L.append("## 4. 常见翻车点（本项目已踩）")
    L.append("- 同一件事跨章写成不同天数/金额（如“初十还100”写成“昨天还100”）。")
    L.append("- 把“被夺差事前的出工天数”写成整月/二十天。")
    L.append("- 干支年差算错（辛卯→庚子是9年，别写十年/十一年；改庚寅→庚子才是整十年）。")
    L.append("- 名次/字数：正册第十一行 vs 念到第九个；原写三个字 vs 原本写着两个字。")
    L.append("")
    return "\n".join(L) + "\n"


def write_report(res: Dict[str, Any]) -> Path:
    p = Path(res["path"])
    p.write_text(render_report(res), encoding="utf-8")
    return p


def brief_card(project: Path, chapter: int) -> str:
    """写前数字口径卡：把硬算式/禁用写法/本章守卫/账本当前值贴进 brief，写前防呆。"""
    project = Path(project).expanduser().resolve()
    facts = load_json(project / FACTS_REL, {}) or {}
    led = load_json(project / "world" / "ledger.json", {}) or {}
    L: List[str] = ["### 1.7 数字口径卡（写前防呆 · v3.20.1）"]
    if not facts and not led:
        return ""
    cal = led.get("calendar") if isinstance(led, dict) else None
    if isinstance(cal, dict) and cal:
        L.append(f"- 日历锚点：{cal.get('label', '?')}（第 {cal.get('day_index', '?')} 天，本章为第 {chapter} 章）")
    vars_ = led.get("variables") if isinstance(led, dict) else None
    if isinstance(vars_, list) and vars_:
        bits = []
        for v in vars_:
            if isinstance(v, dict) and v.get("id") in ("cash", "debt_last_month", "debt_this_month", "debt_total", "med_left", "xi_total"):
                bits.append(f"{v.get('id')}={v.get('value')}{v.get('unit', '')}")
        if bits:
            L.append("- 写前账本值（唯一事实源）：" + "；".join(bits))
    lims = led.get("limits") if isinstance(led, dict) else None
    if isinstance(lims, list) and lims:
        for lim in lims:
            if isinstance(lim, dict):
                L.append(f"- 限额：{lim.get('name', lim.get('id'))} 已用 {lim.get('used')}/{lim.get('limit')}（day_index={lim.get('day_index')}，跨日先归零再写）")
    eqs = facts.get("equations") or []
    if eqs:
        L.append("- 硬算式（正文数字必须与此一致）：")
        for eq in eqs:
            if isinstance(eq, dict):
                L.append(f"  - `{eq.get('expr')} = {eq.get('expect')}`：{eq.get('note', '')}")
    forb = facts.get("forbidden") or []
    if forb:
        L.append("- 禁用写法（全书）：" + "；".join(f"「{r.get('pattern')}」（{r.get('reason', '')}）" for r in forb if isinstance(r, dict))[:700])
    gs = [g for g in (facts.get("guards") or []) if isinstance(g, dict) and g.get("chapter") in (None, chapter)]
    if gs:
        L.append("- 本章必须命中的正确写法：")
        for g in gs:
            L.append(f"  - {g.get('reason', '')}：`{g.get('expect_text') or g.get('pattern')}`")
    L.append("- 写完必跑：`number_audit.py <项目> --chapter N`（已并入 `forge_assist.py qa` 第 3.6 节），并看 `number-audit.md` 五问清单。")
    return "\n".join(L)


def find_chapters(project: Path) -> List[int]:
    out = []
    for d in (project / "chapters").glob("第*章-*"):
        m = re.match(r"第(\d+)章", d.name)
        if m and (d / "正文.md").exists():
            out.append(int(m.group(1)))
    return sorted(out)


def cmd_audit(args: argparse.Namespace) -> int:
    project = Path(args.project_dir).expanduser().resolve()
    facts = load_json(project / FACTS_REL, {}) or {}
    chapters = [args.chapter] if args.chapter else find_chapters(project)
    if not chapters:
        print("[FAIL] 没有找到任何章节正文")
        return 2
    bad = 0
    for n in chapters:
        res = audit_chapter(project, n, facts)
        if args.write:
            p = write_report(res)
        else:
            p = None
        errors = res["errors"]
        print(f"第{n}章：{'PASS' if not errors else 'FAIL'}｜数字/时间词 {len(res['rows'])} 处｜错误 {len(errors)}")
        for e in errors:
            print(f"  - {e}")
        if p:
            print(f"  → {p}")
        if errors:
            bad += 1
    return 1 if bad else 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="章后数字/时间核对（钱、天数、工钱、序数、干支、相对日）")
    p.add_argument("project_dir", help="小说项目目录（含 chapters/ 与 world/）")
    p.add_argument("--chapter", type=int, default=None, help="只核对第 N 章；不填=全书各章")
    p.add_argument("--write", action="store_true", help="写 chapters/第N章-*/number-audit.md")
    p.add_argument("--strict", action="store_true", help="保留参数：当前错误已默认返回 1；警告可升级为错误")
    return p


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    return cmd_audit(args)


if __name__ == "__main__":
    sys.exit(main())