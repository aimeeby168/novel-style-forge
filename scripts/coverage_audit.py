# -*- coding: utf-8 -*-
"""覆盖率审计：把「原文里能扫到的候选」和「实际出卡的条目」逐条对表。

用途（v3.16.1 全量交付铁律的执法工具）：
    只交出几部秘籍、几套势力、几类百艺，却声称"拆完了"——这是本仓库最想杜绝的毛病。
    本脚本强制把「候选全量」摆到桌面上：候选几条、出卡几条、还差哪几条、每条出现几次。

用法：
    # 秘籍：扫原文候选，与 inputs/martial-manuals.json 的 title/aliases 对表
    python -X utf8 scripts/coverage_audit.py manual --source <全书txt> \
        --inputs <项目>/deep-dive/inputs/martial-manuals.json --min-count 3

    # 只审计、不判罪（有待补也返回 0）
    python -X utf8 scripts/coverage_audit.py manual --source <txt> --inputs <json> --no-fail

    # 输出成报告文件（放进项目 deep-dive/coverage/）
    python -X utf8 scripts/coverage_audit.py manual --source <txt> --inputs <json> \
        --write <项目>/deep-dive/coverage/manual-coverage.md

    # 机器可读
    python -X utf8 scripts/coverage_audit.py manual --source <txt> --inputs <json> --json

退出码：0 全覆盖（或 --no-fail）｜1 有候选未出卡｜2 参数错误/文件不可读
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List

VERSION = "1.0"
MIN_PY = (3, 11)

if sys.version_info < MIN_PY:
    print(f"本脚本需要 Python {MIN_PY[0]}.{MIN_PY[1]}+，当前 {sys.version_info.major}.{sys.version_info.minor}。"
          f"请升级解释器，或改用 python3.11/3.13。")
    raise SystemExit(2)

# 秘籍/典籍类后缀（按长度降序，先匹配长的）
SUFFIXES = ("神功", "秘术", "剑经", "剑诀", "拳经", "刀经", "真解", "宝典", "药典", "锻体术", "遁术", "经", "诀", "功", "典", "谱", "录", "篇", "术")
# 截取时常常把动词/量词一起吃进来，先剥掉
STRIP_PREFIX = ("修炼", "练习", "炼成", "施展", "参悟", "传授", "得到", "习得", "继续", "冲击",
                "一套", "一组", "二组", "三组", "五组", "整的", "版的", "一的", "氏的", "成熟的",
                "部分", "正儿八经", "炼的", "炼了", "炼")
# 这些词出现在开头，说明截取的是半句而不是书名
BAD_PREFIX = set("此之道品级上出将为到重古大他其你我这那有没不很就都也还又再才只把被给让使令叫说想看做听走跑打杀已未正了的而是以")
# 候选名里出现这些整词，一律判噪声
STOP_SUBSTR = ("已经", "成功", "练功", "时间", "修为", "实力", "身体", "脸色", "事情", "集体", "纪录", "发现",
               "表示", "修炼成功", "院子里", "普通", "一般", "国家", "经济", "正经", "神经", "经验", "经常",
               "神通法术", "四级", "三级", "二等", "一等", "一等功", "夺三项")
# 命中名之后紧跟这些字，多半是"经常/经历/经验"被切开
BAD_NEXT_CHAR = set("常历验济注心典")
# 候选附近出现这些词，才算"在讲功法"
CONTEXT_WORDS = ("功法", "秘籍", "秘典", "修炼", "参悟", "传授", "心法", "口诀", "经书", "册子", "武学", "神通", "宝经")

BOOK_TITLE_RE = re.compile(r"《([\u4e00-\u9fa5A-Za-z0-9·]{2,12})》")


def load_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except OSError as exc:
        print(f"读不到原文：{path}（{exc}）")
        raise SystemExit(2)


def scan_manual_candidates(text: str, min_count: int) -> List[Dict[str, Any]]:
    """扫原文里的秘籍候选：后缀正则 + 书名号，去噪后按出现次数排序。"""
    counts: Dict[str, int] = {}
    # 1) 后缀正则：前面 2-4 个汉字 + 后缀
    pat = re.compile(r"([\u4e00-\u9fa5]{2,4})(" + "|".join(SUFFIXES) + ")")
    for m in pat.finditer(text):
        name = m.group(1) + m.group(2)
        # 剥掉吃进来的动词/量词
        changed = True
        while changed:
            changed = False
            for v in STRIP_PREFIX:
                if name.startswith(v) and len(name) > len(v) + 2:
                    name = name[len(v):]
                    changed = True
        # "吴北经常/他的经历" 这类被切开的句子，丢掉
        nxt = text[m.end():m.end() + 1]
        if nxt and nxt in BAD_NEXT_CHAR:
            continue
        counts[name] = counts.get(name, 0) + 1
    # 2) 书名号里明确点名的书
    for m in BOOK_TITLE_RE.finditer(text):
        name = m.group(1)
        if name.endswith(SUFFIXES) or len(name) <= 6:
            counts[name] = counts.get(name, 0) + 1

    out: List[Dict[str, Any]] = []
    for name, cnt in counts.items():
        if cnt < min_count:
            continue
        if len(name) < 3 or len(name) > 8:
            continue
        if name[0] in BAD_PREFIX:
            continue
        if any(s in name for s in STOP_SUBSTR):
            continue
        # 上下文校验：至少有一次出现在"功法语境"附近
        hit = None
        for m in re.finditer(re.escape(name), text):
            s = max(0, m.start() - 40)
            e = min(len(text), m.end() + 40)
            seg = text[s:e].replace("\n", " ")
            if any(w in seg for w in CONTEXT_WORDS):
                hit = seg
                break
        if hit is None:
            continue
        out.append({"name": name, "count": cnt, "evidence": hit[:100]})
    out.sort(key=lambda d: (-d["count"], d["name"]))
    return out


def load_cards(path: Path) -> List[str]:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        print(f"读不到出卡文件：{path}（{exc}）")
        raise SystemExit(2)
    except json.JSONDecodeError as exc:
        print(f"出卡文件不是合法 JSON：{path}（{exc}）")
        raise SystemExit(2)
    cards = doc.get("manuals") if isinstance(doc, dict) else doc
    if not isinstance(cards, list):
        print(f"出卡文件结构不认识：{path}（期望 manuals 数组）")
        raise SystemExit(2)
    names: List[str] = []
    for c in cards:
        if not isinstance(c, dict):
            continue
        for key in ("title", "name"):
            v = c.get(key)
            if isinstance(v, str) and v.strip():
                names.append(v.strip())
                break
        for a in (c.get("aliases") or []):
            if isinstance(a, str) and a.strip():
                names.append(a.strip())
    return names


def normalize(name: str) -> str:
    return re.sub(r"[《》〈〉]", "", name).strip()


def load_verdict(path: Path | None) -> Dict[str, Dict[str, str]]:
    """判定表：把候选逐条定性，避免"扫到的都当待补"或"待补悄悄消失"。

    结构：{"merge": {"名称": "并入的卡名"}, "non_manual": {"名称": "理由"}, "noise": {"名称": "理由"}}
    """
    empty: Dict[str, Dict[str, str]] = {"merge": {}, "non_manual": {}, "noise": {}, "pending": {}}
    if not path:
        return empty
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as exc:
        print(f"读不到判定表：{path}（{exc}）")
        raise SystemExit(2)
    except json.JSONDecodeError as exc:
        print(f"判定表不是合法 JSON：{path}（{exc}）")
        raise SystemExit(2)
    out = dict(empty)
    for k in out:
        v = doc.get(k) or {}
        if isinstance(v, dict):
            out[k] = {normalize(str(kk)): str(vv) for kk, vv in v.items()}
    return out


def audit(candidates: List[Dict[str, Any]], card_names: List[str],
          verdict: Dict[str, Dict[str, str]] | None = None) -> Dict[str, Any]:
    verdict = verdict or {"merge": {}, "non_manual": {}, "noise": {}, "pending": {}}
    covered_set = {normalize(n) for n in card_names}
    covered: List[Dict[str, Any]] = []
    merged: List[Dict[str, Any]] = []
    non_manual: List[Dict[str, Any]] = []
    noise: List[Dict[str, Any]] = []
    pending: List[Dict[str, Any]] = []
    missing: List[Dict[str, Any]] = []
    for c in candidates:
        name = normalize(c["name"])
        item = dict(c)
        if name in covered_set:
            covered.append(item)
        elif name in verdict["merge"]:
            item["target"] = verdict["merge"][name]
            merged.append(item)
        elif name in verdict["non_manual"]:
            item["reason"] = verdict["non_manual"][name]
            non_manual.append(item)
        elif name in verdict["noise"]:
            item["reason"] = verdict["noise"][name]
            noise.append(item)
        elif name in verdict["pending"]:
            item["reason"] = verdict["pending"][name]
            pending.append(item)
        else:
            missing.append(item)
    total = len(candidates)
    judged = len(covered) + len(merged) + len(non_manual) + len(noise) + len(pending)
    rate = (len(covered) / total * 100) if total else 100.0
    return {"candidates": candidates, "covered": covered, "merged": merged, "non_manual": non_manual,
            "noise": noise, "pending": pending, "missing": missing, "total": total,
            "covered_count": len(covered), "judged": judged,
            "judge_rate": round(judged / total * 100, 1) if total else 100.0,
            "coverage": round(rate, 1)}


def render_md(kind: str, res: Dict[str, Any], src: str, cards: str) -> str:
    lines = [f"# {kind} 覆盖率审计", "",
             f"- 候选来源：`{src}`",
             f"- 出卡文件：`{cards}`",
             f"- 候选 {res['total']} 条｜已出卡 {res['covered_count']} 条｜合并入卡 {len(res['merged'])} 条｜"
             f"判非本类 {len(res['non_manual'])} 条｜判噪声 {len(res['noise'])} 条｜"
             f"已判定待补 {len(res['pending'])} 条｜未判定 {len(res['missing'])} 条",
             f"- 判定率 **{res['judge_rate']}%**（每个候选都有结论）｜出卡率 {res['coverage']}%",
             ""]
    if res["missing"]:
        lines += ["## 待补清单（候选有、还没出卡，也没有判定理由）", "",
                  "| 名称 | 出现次数 | 首条语境 |", "|---|---|---|"]
        for m in res["missing"]:
            lines.append(f"| {m['name']} | {m['count']} | {m['evidence'][:60]} |")
        lines.append("")
    else:
        lines += ["待补清单为空：每个候选都已出卡、已并入某卡，或已判定不是本类。", ""]
    if res["merged"]:
        lines += ["## 已并入其他卡", "", "| 名称 | 出现次数 | 并入 |", "|---|---|---|"]
        for m in res["merged"]:
            lines.append(f"| {m['name']} | {m['count']} | {m.get('target', '')} |")
        lines.append("")
    if res["non_manual"]:
        lines += ["## 判为非本类（武技/百艺/体系名，不属于典籍）", "", "| 名称 | 出现次数 | 理由 |", "|---|---|---|"]
        for m in res["non_manual"]:
            lines.append(f"| {m['name']} | {m['count']} | {m.get('reason', '')} |")
        lines.append("")
    if res["pending"]:
        lines += ["## 待补（已判定是真实功法，但本批没出卡）", "", "| 名称 | 出现次数 | 原因与批次 |", "|---|---|---|"]
        for m in res["pending"]:
            lines.append(f"| {m['name']} | {m['count']} | {m.get('reason', '')} |")
        lines.append("")
    if res["noise"]:
        lines += ["## 判为噪声（截句/人名/口头语）", "", "| 名称 | 出现次数 | 理由 |", "|---|---|---|"]
        for m in res["noise"]:
            lines.append(f"| {m['name']} | {m['count']} | {m.get('reason', '')} |")
        lines.append("")
    lines += ["## 已覆盖", "", "| 名称 | 出现次数 |", "|---|---|"]
    for c in res["covered"]:
        lines.append(f"| {c['name']} | {c['count']} |")
    lines.append("")
    lines.append("> 口径：候选由后缀正则 + 书名号扫描，并按上下文词（功法/秘籍/修炼…）过滤噪声。"
                 "**候选不是全集真理**，但它给出了可核对的底线——交付前要么出卡，要么并入某卡，"
                 "要么判非本类/噪声并写明理由；判定率为 100% 才算交清。")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="覆盖率审计：候选 vs 出卡，逐条对表")
    sub = ap.add_subparsers(dest="kind", required=True)
    pm = sub.add_parser("manual", help="秘籍/典籍类：扫原文候选，与 martial-manuals.json 对表")
    pm.add_argument("--source", required=True, help="全书 txt")
    pm.add_argument("--inputs", required=True, help="出卡 JSON（如 deep-dive/inputs/martial-manuals.json）")
    pm.add_argument("--min-count", type=int, default=3, help="候选最少出现次数（默认 3）")
    pm.add_argument("--verdict", help="判定表 JSON（merge/non_manual/noise），把候选逐条定性")
    pm.add_argument("--write", help="把 Markdown 报告写到这个路径")
    pm.add_argument("--json", action="store_true", help="输出 JSON")
    pm.add_argument("--no-fail", action="store_true", help="有待补也返回 0")
    args = ap.parse_args()

    src = load_text(Path(args.source))
    cards_path = Path(args.inputs)
    card_names = load_cards(cards_path)
    verdict = load_verdict(Path(args.verdict) if args.verdict else None)
    candidates = scan_manual_candidates(src, args.min_count)
    res = audit(candidates, card_names, verdict)

    if args.write:
        out = Path(args.write)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(render_md("秘籍", res, str(Path(args.source)), str(cards_path)), encoding="utf-8")
        print(f"覆盖率报告已写出：{out}")

    if args.json:
        print(json.dumps({"kind": "manual", "total": res["total"], "covered": res["covered_count"],
                          "merged": len(res["merged"]), "non_manual": len(res["non_manual"]),
                          "noise": len(res["noise"]), "missing": res["missing"],
                          "judge_rate": res["judge_rate"], "coverage": res["coverage"]},
                         ensure_ascii=False, indent=2))
    else:
        print(f"候选 {res['total']} 条｜已出卡 {res['covered_count']} 条｜合并 {len(res['merged'])} 条｜"
              f"判非本类 {len(res['non_manual'])} 条｜判噪声 {len(res['noise'])} 条｜"
              f"已判定待补 {len(res['pending'])} 条｜未判定 {len(res['missing'])} 条")
        print(f"判定率 {res['judge_rate']}%（每个候选都要有结论）｜出卡率 {res['coverage']}%")
        if res["missing"]:
            print("待补（还没结论）：")
            for m in res["missing"][:40]:
                print(f"  - {m['name']} ×{m['count']}")
            if len(res["missing"]) > 40:
                print(f"  … 另有 {len(res['missing']) - 40} 条，见 --write 报告")

    if res["missing"] and not args.no_fail:
        print("提示：全量交付铁律要求候选 100% 有结论——出卡、并入某卡，或判非本类/噪声并写明理由。")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
