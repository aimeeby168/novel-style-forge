#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
forge_assist.py — 写作流程智能助手（novel-style-forge v3.19）

六个子命令，把"靠人记"的环节变成"一条命令"：
  brief    写前包一键组装：账本状态条 + 文风卡 + 未回收伏笔 + 最近摘要 + 角色 state + 跨书规则 + 本章追读目标 +（可选）检索召回
  qa       章后一键 QA：gate + originality + ledger reconcile + check-state + 追读体检 → 一页"改哪几处"
  drift    文风漂移看板：每章指标 vs 对标 spec 容差（超差标 ✗）+ 追读漂移
  prefill  六项一致性半自动预填：给 ledger/角色/数字证据，status 保持 pending 待判
  branch   下一章三选一推演：从账本倒计时 + 未回收伏笔 + 卷纲生成 3 条互斥分支候选
  inject   跨书知识库晋升规则写进 project.json.rules.evolve_rules（brief 会带上）

用法示例：
  python -X utf8 forge_assist.py brief   <项目> --chapter 4 --title 西厢
  python -X utf8 forge_assist.py qa      <项目> 4
  python -X utf8 forge_assist.py drift   <项目> [--strict]
  python -X utf8 forge_assist.py prefill <项目> 4
  python -X utf8 forge_assist.py branch  <项目> 4
  python -X utf8 forge_assist.py inject  <项目> [--kb <知识库目录>]
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
import ledger as ledger_mod  # noqa: E402
import style_spec  # noqa: E402
try:
    import economy_check as economy_mod  # noqa: E402
except Exception:  # pragma: no cover
    economy_mod = None
try:
    import retention as retention_mod  # noqa: E402
except Exception:  # pragma: no cover - 保留旧版可运行
    retention_mod = None
try:
    import number_audit as number_mod  # noqa: E402
except Exception:  # pragma: no cover
    number_mod = None

BJ = timezone(timedelta(hours=8))


def now() -> str:
    return datetime.now(BJ).strftime("%Y-%m-%d %H:%M:%S")


def load_json(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default
    except Exception:
        return default


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def find_chapter(project: Path, num: int) -> Optional[Path]:
    ms = sorted((project / "chapters").glob(f"第{num}章-*"))
    return ms[0] if ms else None


def _pj(project: Path) -> Dict[str, Any]:
    d = load_json(project / "project.json", {}) or {}
    return d if isinstance(d, dict) else {}


def _direction_dir(project: Path) -> Optional[Path]:
    ds = _pj(project).get("direction_source")
    if isinstance(ds, str) and ds:
        p = Path(ds).expanduser()
        if p.exists():
            return p.parent if p.suffix.lower() == ".json" else p
    return None


# ---------------------------------------------------------------------------
# brief
# ---------------------------------------------------------------------------

def build_brief(project: Path, chapter: int, title: str = "", recall: str = "") -> str:
    pj = _pj(project)
    rules = pj.get("rules") or {}
    card = rules.get("style_card") or {}
    L: List[str] = ["<!-- AUTO-BRIEF:START -->"]
    L.append(f"**写前包 · 第 {chapter} 章{' · ' + title if title else ''}**（自动组装 {now()}）")
    L.append("")
    # 1 账本状态条
    led_file = project / "world" / "ledger.json"
    if led_file.exists():
        L.append("### 1. 账本状态条（唯一事实源）")
        L.append(ledger_mod.render_brief(ledger_mod.normalize(load_json(led_file, {}) or {}), chapter=chapter - 1 if chapter > 1 else None))
    else:
        L.append("### 1. 账本状态条\n（还没有 world/ledger.json——先 `ledger.py init`）")
    L.append("")
    if economy_mod is not None and economy_mod.economy_enabled(project):
        L.append(economy_mod.brief(project, chapter))
        L.append("")
    if number_mod is not None:
        nc = number_mod.brief_card(project, chapter)
        if nc:
            L.append(nc)
            L.append("")
    # 2 文风卡
    L.append("### 2. 文风卡（写前 30 秒）")
    bits = []
    for k in ("sentence_len_mean", "short_sentence_ratio", "long_sentence_ratio", "paragraph_len_mean", "dialogue_ratio", "question_density"):
        if card.get(k) is not None:
            bits.append(f"{k}={card[k]}")
    L.append("- 指标：" + ("；".join(bits) if bits else "（无 style_card，见 文风卡.md）"))
    for c in (card.get("calibration") or [])[:3]:
        L.append(f"- 校准：{c}")
    for r in (card.get("redlines") or [])[:3]:
        L.append(f"- 红线：{r}")
    L.append("")
    # 3 未回收伏笔
    cont = load_json(project / "world" / "continuity.json", {}) or {}
    cur = int(cont.get("current_chapter") or 0)
    op = [f for f in (cont.get("foreshadowing") or []) if isinstance(f, dict) and f.get("status", "open") == "open"]
    L.append("### 3. 未回收伏笔（按埋设章）")
    if op:
        for f in sorted(op, key=lambda x: x.get("planted_chapter", 0)):
            age = cur - (f.get("planted_chapter") or cur)
            L.append(f"- {f.get('id')}（第{f.get('planted_chapter')}章埋，已{age}章）：{f.get('clue', '')}")
    else:
        L.append("- （无）")
    L.append("")
    # 4 最近三章摘要
    sums = cont.get("chapter_summaries") or []
    if sums:
        L.append("### 4. 最近三章")
        for s in sorted(sums, key=lambda x: x.get("chapter", 0))[-3:]:
            L.append(f"- 第{s.get('chapter')}章 {s.get('title', '')}：{s.get('one_line', '')}")
        L.append("")
    # 5 角色 state
    roles = (load_json(project / "roles" / "roles.json", {}) or {}).get("roles") or []
    if roles:
        L.append("### 5. 角色当前 state")
        for r in roles:
            st = r.get("state") or {}
            if not isinstance(st, dict):
                continue
            seg = "；".join(f"{k}={st[k]}" for k in ("location", "emotion", "body") if st.get(k))
            if not seg:
                continue
            addr = (r.get("address") or {}).get("common") or r.get("name") or r.get("id")
            L.append(f"- {r.get('id')}（{addr}）：{seg}")
        L.append("")
    # 6 规则
    L.append("### 6. 本章规则")
    banned_w = rules.get("banned_words") or []
    banned_p = rules.get("banned_patterns") or []
    ch_t = rules.get("chapter_chars", "见 1900–2600")
    if isinstance(ch_t, dict):
        ch_t = f"{ch_t.get('min')}–{ch_t.get('max')}（目标 {ch_t.get('target')}）"
    hooks = rules.get("hook_types", "")
    L.append(f"- 禁用词 {len(banned_w)} 个｜禁用句式 {len(banned_p)} 条｜章长 {ch_t}｜钩子 {hooks}")
    ev = rules.get("evolve_rules") or []
    if ev:
        L.append("- 跨书规则（知识库晋升）：")
        for r in ev:
            L.append(f"  - {r}")
    L.append("")
    # 6.5 追读目标（v3.19）
    L.append("### 6.5 本章追读目标（续费/熬夜追读）")
    beats = (load_json(project / "outline" / "chapter-beats.json", {}) or {}).get("beats") or []
    beat = next((b for b in beats if isinstance(b, dict) and b.get("chapter") == chapter), None)
    if isinstance(beat, dict):
        L.append(f"- 章型：{beat.get('step', '—')}｜本章事件：{str(beat.get('event', ''))[:120]}")
        L.append(f"- 计划钩子：{str(beat.get('hook', ''))[:120]}")
        if beat.get("foreshadow"):
            L.append(f"- 本章涉及伏笔：{'、'.join(str(x) for x in beat.get('foreshadow') or [])}")
    else:
        L.append("- 细纲：本章未登记在 outline/chapter-beats.json（写前先补细纲，明确章型/兑现点/钩子）")
    if retention_mod is not None:
        try:
            rl = retention_mod.load_ledger(project)
            prev = rl.get("chapters", {}).get(str(chapter - 1))
        except Exception:
            prev = None
        if isinstance(prev, dict):
            L.append(f"- 上章追读：第{chapter - 1}章 **{prev.get('index', '?')} 分 / {prev.get('level', '?')}**（{prev.get('source', '?')}）")
            if prev.get("compensation_due"):
                L.append(f"- ⏳ 上章欠了补偿债（兑现≤1）：本章必须安排一次明确小兑现/打脸/拿到资源，最好主角亲手完成。")
            pflags = prev.get("flags") or []
            hot = [f"{f.get('severity')} {f.get('code')}" for f in pflags if isinstance(f, dict) and f.get("severity") in ("P0", "P1")]
            if hot:
                L.append("- 上章红黄灯：" + "；".join(hot[:4]))
        else:
            L.append("- 上章追读：无记录（第一章或尚未跑 retention.py score）")
    kb_ret = SCRIPTS.parent.parent / "novel-direction-knowledge" / "retention" / "rules.json"
    if kb_ret.exists():
        kbd = load_json(kb_ret, {}) or {}
        for pr in kbd.get("promoted") or []:
            if isinstance(pr, dict) and pr.get("rule"):
                L.append(f"- 追读跨书规则（v{pr.get('version', '?')}）：{pr.get('rule')}")
    L.append("")
    # 7 可选检索召回
    if recall:
        L.append(f"### 7. 检索召回「{recall}」")
        try:
            si = SCRIPTS / "search_index.py"
            p = subprocess.run([sys.executable, "-X", "utf8", str(si), "search", str(project), recall, "--top", "5"],
                               capture_output=True, text=True, encoding="utf-8")
            L.append((p.stdout or p.stderr or "").strip()[:1500] or "（无结果）")
        except Exception as e:
            L.append(f"（检索失败：{e}）")
        L.append("")
    L.append("<!-- AUTO-BRIEF:END -->")
    return "\n".join(L)


def cmd_brief(args: argparse.Namespace) -> int:
    project = Path(args.project_dir).expanduser().resolve()
    ch_dir = find_chapter(project, args.chapter)
    block = build_brief(project, args.chapter, args.title, args.recall)
    if args.out:
        out = Path(args.out).expanduser().resolve()
    elif ch_dir is not None:
        out = ch_dir / "brief.md"
    else:
        print(block)
        print(f"\n[提示] 还没建第 {args.chapter} 章目录：先 `style_forge.py new-chapter <项目> --number {args.chapter} --title <章名>`；加 --out 可写到指定文件")
        return 0
    if out.suffix.lower() == ".md" and out.exists():
        text = out.read_text(encoding="utf-8")
        if "<!-- AUTO-BRIEF:START -->" in text and "<!-- AUTO-BRIEF:END -->" in text:
            pre = text.split("<!-- AUTO-BRIEF:START -->")[0]
            post = text.split("<!-- AUTO-BRIEF:END -->", 1)[1]
            new_text = pre + block + post
        else:
            lines = text.splitlines()
            if lines and lines[0].startswith("#"):
                new_text = lines[0] + "\n\n" + block + "\n" + "\n".join(lines[1:])
            else:
                new_text = block + "\n\n" + text
        out.write_text(new_text, encoding="utf-8")
        print(f"[OK] 写前包已写入 {out}")
    else:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(block + "\n", encoding="utf-8")
        print(f"[OK] 写前包已写入 {out}")
    return 0


# ---------------------------------------------------------------------------
# qa
# ---------------------------------------------------------------------------

def cmd_qa(args: argparse.Namespace) -> int:
    project = Path(args.project_dir).expanduser().resolve()
    ch_dir = find_chapter(project, args.chapter)
    if ch_dir is None:
        print(f"[FAIL] 找不到第 {args.chapter} 章目录")
        return 1
    body = ch_dir / "正文.md"
    if not body.exists():
        print(f"[FAIL] 找不到正文: {body}")
        return 1
    py = sys.executable
    items: List[str] = []
    lines: List[str] = [f"# 章后 QA · 第 {args.chapter} 章（{ch_dir.name}）", "", f"> {now()} ｜ 一条命令：gate + originality + ledger reconcile + check-state + 数字核对 + 追读体检", ""]
    # 1 gate
    gate_p = ch_dir / "gate.json"
    r = subprocess.run([py, "-X", "utf8", str(SCRIPTS / "gate_audit.py"), str(body), "--project", str(project),
                        "--out", str(ch_dir / "gate.md"), "--json", str(gate_p), "--html", str(ch_dir / "gate.html"), "--backup"],
                       capture_output=True, text=True, encoding="utf-8")
    gate = load_json(gate_p, {}) or {}
    overall = gate.get("overall", "?")
    lines.append(f"## 1. 门禁：**{overall}**")
    for g in gate.get("gates", []) or []:
        if isinstance(g, dict) and g.get("status") != "PASS":
            lines.append(f"- 门 {g.get('code')} {g.get('name')}：{g.get('status')} — {g.get('detail', '')}")
            items.append(f"[门禁 {g.get('code')}] {g.get('detail', '')[:120]}")
    if not any(isinstance(g, dict) and g.get("status") != "PASS" for g in (gate.get("gates") or [])):
        lines.append("- A–G 全 PASS")
    cons = gate.get("consistency") or {}
    if isinstance(cons, dict) and cons.get("status") not in (None, "pass", "PASS"):
        lines.append(f"- 六项一致性：{cons.get('status')}")
        for k, v in cons.items():
            if isinstance(v, dict) and v.get("status") not in ("pass", "PASS"):
                items.append(f"[一致性 {k}] {v.get('status')} {str(v.get('note', ''))[:100]}")
    lines.append("")
    # 2 originality
    src_files = []
    for prof in [project / "style" / "style-profile.json"]:
        sp = load_json(prof, {}) or {}
        sf = (sp.get("source") or {}).get("files") if isinstance(sp.get("source"), dict) else None
        if isinstance(sf, list) and sf:
            src_files = [x for x in sf if x and Path(x).exists()]
            break
    if not src_files:
        dd = _direction_dir(project)
        sl = load_json(dd / "style-learn.json", {}) if dd else {}
        sdir = (sl or {}).get("source_dir")
        if sdir:
            sp = load_json(Path(sdir) / "style" / "style-profile.json", {}) or {}
            sf = (sp.get("source") or {}).get("files") if isinstance(sp.get("source"), dict) else None
            if isinstance(sf, list):
                src_files = [x for x in sf if x and Path(x).exists()]
    lines.append("## 2. 原创性")
    if src_files:
        orig_p = ch_dir / "originality.json"
        subprocess.run([py, "-X", "utf8", str(SCRIPTS / "originality.py"), str(body)] + src_files + [
            "--project", str(project), "--out", str(ch_dir / "originality.md"), "--json", str(orig_p)],
            capture_output=True, text=True, encoding="utf-8")
        o = load_json(orig_p, {}) or {}
        lines.append(f"- verdict：**{o.get('verdict', '?')}**｜最长重合 {o.get('longest_match', '?')} 字｜长重合 {o.get('long_match_count', '?')} 段")
        if o.get("verdict") not in ("LOW", None):
            items.append(f"[原创性] {o.get('verdict')} 最长重合 {o.get('longest_match')} 字")
    else:
        lines.append("- 跳过：style-profile.json 里没有 source.files，可手动跑 `originality.py <正文> <对标.txt> --project <项目>`")
    lines.append("")
    # 3 ledger reconcile + check
    lines.append("## 3. 账本对账")
    led_file = project / "world" / "ledger.json"
    if led_file.exists():
        ld = ledger_mod.normalize(load_json(led_file, {}) or {})
        mm, tokens, _ = ledger_mod.reconcile_text(ld, body.read_text(encoding="utf-8"), chapter=args.chapter)
        le, lw, li = ledger_mod.check_ledger(ld, ledger_mod.role_ids_of(project))
        lines.append(f"- 数字对账不一致：{len(mm)} 处｜数字量词：{len(tokens)} 处")
        for m in mm:
            lines.append(f"  - {m}")
            items.append(f"[账本对账] {m[:120]}")
        for e in le:
            lines.append(f"  - 账本错误：{e}")
            items.append(f"[账本] {e[:120]}")
        for w in lw:
            lines.append(f"  - 账本警告：{w}")
        for i in li:
            lines.append(f"  - 提示：{i}")
    else:
        lines.append("- 无账本（跳过）")
    lines.append("")
    # 3.5 economy
    if economy_mod is not None and economy_mod.economy_enabled(project):
        lines.append("## 3.5 物价与记账（经济层）")
        er = economy_mod.validate(project, chapter=args.chapter, scan_text=True)
        lines.append(f"- ERROR {len(er.get('errors') or [])}｜WARN {len(er.get('warnings') or [])}｜流水 {er.get('tx_count', 0)} 条")
        if er.get("balances"):
            lines.append("- 余额：" + "｜".join(f"{k}={v:g}" for k, v in er["balances"].items()))
        for e in er.get("errors") or []:
            lines.append(f"  - 经济错误：{e}")
            items.append(f"[经济层] {e[:120]}")
        for w in er.get("warnings") or []:
            lines.append(f"  - 经济提醒：{w}")
            items.append(f"[经济提醒] {w[:120]}")
        lines.append("")
    # 3.6 数字与时间核对（v3.20.1）
    if number_mod is not None:
        lines.append("## 3.6 数字与时间核对")
        try:
            nr = number_mod.audit_chapter(project, args.chapter)
            number_mod.write_report(nr)
            nerr = nr.get("errors") or []
            lines.append(f"- 自动校验：**{'PASS' if not nerr else 'FAIL'}**｜错误 {len(nerr)} 条｜数字/时间/序数词 {len(nr.get('rows') or [])} 处（人工清单见 `number-audit.md`）")
            for e in nerr:
                lines.append(f"  - 数字错误：{e}")
                items.append(f"[数字核对] {e[:140]}")
            for n in (nr.get("notes") or [])[:3]:
                lines.append(f"  - 提示：{n}")
            lines.append("- 人工五问：钱从哪来到哪去｜出工天数/已领未领｜第X行/第X个/第X字｜干支年差｜今天/昨天是否对账本 day_index")
        except Exception as e:
            lines.append(f"- 跳过（number_audit 运行失败：{e}）")
        lines.append("")
    # 4 check-state
    lines.append("## 4. 状态检查")
    cs = subprocess.run([py, "-X", "utf8", str(SCRIPTS / "style_forge.py"), "check-state", str(project)],
                        capture_output=True, text=True, encoding="utf-8")
    out_txt = (cs.stdout or "").strip().splitlines()
    lines.append(f"- {out_txt[0] if out_txt else '（无输出）'}")
    for ln in out_txt[1:]:
        if ln.strip().startswith("-"):
            clean = ln.strip().lstrip("-").strip()
            lines.append(f"  - {clean}")
            if ("警告" not in clean) and ("跳了" not in clean) and ("已过期" not in clean) and ("今天到期" not in clean):
                items.append(f"[状态检查] {clean[:120]}")
    lines.append("")
    # 5 追读体检（v3.19）
    if retention_mod is not None:
        lines.append("## 5. 追读体检")
        try:
            rr = retention_mod.score_chapter(project, args.chapter, write=True)
            rec = rr["record"]
            src = "评估" if rec.get("source") == "assessment" else "自动草稿（未冷读，待补 assessment）"
            lines.append(f"- 追读指数 **{rec.get('index')} / 100**（{rec.get('level')} · {rec.get('level_action', '')}）｜来源：{src}｜权重 v{rec.get('profile_version', 1)}")
            if rec.get("summary"):
                lines.append(f"- 一句话诊断：{rec.get('summary')}")
            for fl in rec.get("flags") or []:
                if not isinstance(fl, dict):
                    continue
                sev = fl.get("severity")
                if sev == "P0":
                    lines.append(f"  - 🔴 P0 `{fl.get('code')}`：{fl.get('note', '')}")
                    items.append(f"[追读 P0 {fl.get('code')}] {str(fl.get('note', ''))[:120]}")
                elif sev == "P1":
                    lines.append(f"  - 🟠 P1 `{fl.get('code')}`：{fl.get('note', '')}")
                elif sev == "P2" and rec.get("source") == "auto_draft":
                    lines.append(f"  - 🔵 P2 线索 `{fl.get('code')}`：{fl.get('note', '')}")
            if rec.get("compensation_due"):
                lines.append("- ⏳ 兑现≤1：已记下章补偿债（下一章必须给一次明确小兑现）。")
            if rec.get("source") != "assessment":
                lines.append("- 提示：先跑 `retention.py doctor <项目> <章>` 生成冷读提示词，填 `retention.assessment.json` 后重跑 `retention.py score`。")
            lines.append(f"- 完整体检卡：`{rr['chapter_dir'] / 'retention.md'}`")
        except Exception as e:
            lines.append(f"- 跳过（retention 运行失败：{e}）")
        lines.append("")
    # 汇总（去重）
    lines.append("## 改哪几处（按优先级）")
    seen = []
    for it in items:
        if it not in seen:
            seen.append(it)
    if seen:
        for i, it in enumerate(seen, 1):
            lines.append(f"{i}. {it}")
    else:
        lines.append("- 自动项全绿：没有脚本层要改的；账本警告/提醒见上，确认即可；六项一致性仍要人工判一遍（`consistency.json`）。")
    md = "\n".join(lines) + "\n"
    (ch_dir / "qa.md").write_text(md, encoding="utf-8")
    print(md)
    print(f"[OK] 已写 {ch_dir / 'qa.md'}")
    return 0 if not seen else 1


# ---------------------------------------------------------------------------
# drift
# ---------------------------------------------------------------------------

def _find_spec(project: Path, spec_arg: str = "") -> Optional[Path]:
    if spec_arg:
        p = Path(spec_arg).expanduser()
        return p if p.exists() else None
    dd = _direction_dir(project)
    if dd:
        sl = load_json(dd / "style-learn.json", {}) or {}
        src = sl.get("source_dir")
        if src:
            p = Path(src) / "deep-dive" / "spec" / "style-spec.json"
            if p.exists():
                return p
    for p in (project / "style" / "style-spec.json", project / "style-spec.json"):
        if p.exists():
            return p
    return None


def _spec_checks(spec: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows = []
    for g in spec.get("seven_params") or []:
        if not isinstance(g, dict):
            continue
        gk = g.get("key")
        for mc in g.get("metric_checks") or []:
            if not isinstance(mc, dict) or not mc.get("key"):
                continue
            t = mc.get("target") or {}
            rows.append({"group": gk, "group_name": g.get("name", gk), "key": mc["key"], "label": mc.get("label", mc["key"]),
                         "min": t.get("min"), "max": t.get("max"),
                         "gen_min": (mc.get("genre_range") or {}).get("min"),
                         "gen_max": (mc.get("genre_range") or {}).get("max")})
    return rows


def cmd_drift(args: argparse.Namespace) -> int:
    project = Path(args.project_dir).expanduser().resolve()
    spec_path = _find_spec(project, args.spec)
    if not spec_path:
        print("[FAIL] 找不到 style-spec.json（用 --spec 指定，或确认 project.json.direction_source 指向立项 handoff.json）")
        return 2
    spec = load_json(spec_path, {}) or {}
    checks = _spec_checks(spec)
    if not checks:
        print("[FAIL] style-spec.json 里没有 seven_params.metric_checks")
        return 2
    chs = sorted([d for d in (project / "chapters").glob("第*章-*") if (d / "正文.md").exists()],
                 key=lambda d: int(re.match(r"第(\d+)章", d.name).group(1)) if re.match(r"第(\d+)章", d.name) else 0)
    if args.last:
        chs = chs[-args.last:]
    rows_metrics: Dict[int, Dict[str, Any]] = {}
    for d in chs:
        n = int(re.match(r"第(\d+)章", d.name).group(1))
        m = style_spec.compute_metrics((d / "正文.md").read_text(encoding="utf-8"))
        flat: Dict[str, Any] = {}
        for sec, val in m.items():
            if isinstance(val, dict):
                for k, v in val.items():
                    if isinstance(v, (int, float)):
                        flat[k] = v
        rows_metrics[n] = flat
    nums = list(rows_metrics.keys())
    L = [f"# 文风漂移看板 · {_pj(project).get('title', project.name)}", "", f"> {now()} ｜ 对标 spec：{spec_path}", ""]
    L.append("| 指标（目标区间） | " + " | ".join(f"第{n}章" for n in nums) + " |")
    L.append("|---|" + "---|" * len(nums))
    bad = 0
    warn = 0
    for c in checks:
        cells = []
        for n in nums:
            v = rows_metrics[n].get(c["key"])
            if v is None:
                cells.append("—")
                continue
            over = (c["min"] is not None and v < c["min"]) or (c["max"] is not None and v > c["max"])
            if not over:
                mark = "✓"
            else:
                in_genre = True
                if c["gen_min"] is not None and v < c["gen_min"]:
                    in_genre = False
                if c["gen_max"] is not None and v > c["gen_max"]:
                    in_genre = False
                if in_genre:
                    mark = "△公差外"
                    warn += 1
                else:
                    mark = "✗低" if (c["min"] is not None and v < c["min"]) else "✗高"
                    bad += 1
            cells.append(f"{v:g} {mark}")
        rng = f"{c['min']}–{c['max']}" if c["min"] is not None else "?"
        L.append(f"| {c['label']}（{rng}） | " + " | ".join(cells) + " |")
    verdict = "无漂移，全部落在目标容差内" if (bad == 0 and warn == 0) else (
        f"超容差 {bad} 项次（✗，必须定向改），轻度偏离 {warn} 项次（△，仍在题材合理区间、仅提示）" if bad else
        f"目标容差内全中；{warn} 项次为 △轻度偏离（仍在题材合理区间，可选微调）")
    L += ["", f"**结论**：{verdict}", "", "> ✓=目标区间内；△=超出目标容差但仍在题材合理区间；✗=连题材合理区间都出了，优先改。"]
    # 追读漂移（若有追读账本）
    if retention_mod is not None:
        try:
            rl = retention_mod.load_ledger(project)
            rows = [(int(k), v) for k, v in (rl.get("chapters") or {}).items() if str(k).isdigit() and isinstance(v, dict)]
            if rows:
                rows.sort(key=lambda x: x[0])
                L += ["", "## 追读漂移（追读体检，不参与文风判定）", "",
                      "| 章 | 追读指数 | 等级 | 来源 | 兑现 | 主动 | 钩子 | 补偿债 |",
                      "|---|---:|---|---|---:|---:|---:|---|"]
                limit = args.last or 10
                for n, r in rows[-limit:]:
                    sc = r.get("scores") or {}
                    L.append(f"| 第{n}章 | {r.get('index', '?')} | {r.get('level', '?')} | {r.get('source', '?')} | {sc.get('payoff', '—')} | {sc.get('protagonist_agency', '—')} | {sc.get('chapter_end_hook', '—')} | {'⏳' if r.get('compensation_due') else '—'} |")
                L.append("")
        except Exception:
            pass
    md = "\n".join(L) + "\n"
    out = project / "world" / "style-drift.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(md, encoding="utf-8")
    print(md)
    print(f"[OK] 已写 {out}")
    if bad and args.strict:
        return 1
    return 0


# ---------------------------------------------------------------------------
# prefill（六项一致性）
# ---------------------------------------------------------------------------

SIX = ("plot_logic", "character_goal", "emotion_relationship", "body_information", "scene_transition", "chapter_end")
SIX_LABEL = {"plot_logic": "剧情逻辑", "character_goal": "人物目标", "emotion_relationship": "情绪与关系",
             "body_information": "身体与信息", "scene_transition": "场景与转场", "chapter_end": "章末承接"}


def cmd_prefill(args: argparse.Namespace) -> int:
    project = Path(args.project_dir).expanduser().resolve()
    ch_dir = find_chapter(project, args.chapter)
    if ch_dir is None or not (ch_dir / "正文.md").exists():
        print(f"[FAIL] 找不到第 {args.chapter} 章正文")
        return 1
    text = (ch_dir / "正文.md").read_text(encoding="utf-8")
    paras = [p.strip() for p in text.split("\n") if p.strip() and not p.strip().startswith("#")]
    last_paras = " ".join(paras[-2:]) if paras else ""
    # 出场角色
    roles = (load_json(project / "roles" / "roles.json", {}) or {}).get("roles") or []
    present = []
    for r in roles:
        names = {r.get("name"), (r.get("address") or {}).get("common")}
        if any(n and n in text for n in names):
            present.append(f"{r.get('id')}({(r.get('address') or {}).get('common') or r.get('name')})")
    # 数字
    tk = Counter(m.group(0) for m in ledger_mod.NUM_TOKEN.finditer(text))
    # 账本
    led_line = ""
    led_file = project / "world" / "ledger.json"
    if led_file.exists():
        bar = ledger_mod.render_brief(ledger_mod.normalize(load_json(led_file, {}) or {}), chapter=args.chapter - 1 if args.chapter > 1 else None)
        led_line = bar.replace("\n", "｜")
    ev = {
        "characters": "、".join(present) or "（未识别到角色卡里的名字）",
        "numbers": "、".join(f"{k}×{v}" for k, v in tk.most_common(10)),
        "last_paragraph": last_paras[:120],
        "ledger": led_line,
    }
    cons_p = ch_dir / "consistency.json"
    cons = load_json(cons_p, None)
    if not isinstance(cons, dict):
        cons = {}
    for k in SIX:
        item = cons.get(k)
        if not isinstance(item, dict):
            item = {"status": "pending", "note": ""}
        if item.get("status") not in ("pass", "warn", "fail") or args.force:
            if not (item.get("note") or "").strip() or args.force:
                item = {"status": "pending", "note": f"【自动预填·待判】出场：{ev['characters']}｜数字：{ev['numbers']}｜章末：“{ev['last_paragraph']}”→ 请写一句因果/情绪/身体的判断"}
        cons[k] = item
    write_json(cons_p, cons)
    print(f"[OK] 已预填待判项: {cons_p}")
    print(f"  证据包：\n  - 出场角色：{ev['characters']}\n  - 数字量词：{ev['numbers']}\n  - 章末：{ev['last_paragraph']}\n  - 账本：{ev['ledger'][:300]}")
    print("  下一步：把 pending 的六项逐条改 pass/warn/fail，note 写判断，再跑 gate_audit --strict")
    return 0


# ---------------------------------------------------------------------------
# branch（下一章三选一推演）
# ---------------------------------------------------------------------------

def cmd_branch(args: argparse.Namespace) -> int:
    project = Path(args.project_dir).expanduser().resolve()
    n = args.chapter
    cont = load_json(project / "world" / "continuity.json", {}) or {}
    ld_file = project / "world" / "ledger.json"
    ld = ledger_mod.normalize(load_json(ld_file, {}) or {}) if ld_file.exists() else ledger_mod.empty_ledger()
    day_now = ld["calendar"].get("day_index")
    clocks = [c for c in ld["clocks"] if isinstance(c, dict) and c.get("status", "open") == "open"]
    fores = [f for f in (cont.get("foreshadowing") or []) if isinstance(f, dict) and f.get("status", "open") == "open"]
    dd = _direction_dir(project)
    vols = []
    if dd:
        v = load_json(dd / "volumes.json", {}) or {}
        vols = v.get("volumes") or []
    L = [f"# 第 {n} 章 · 分支推演候选（自动生成，待拍板）", "", f"> {now()} ｜ 依据：账本倒计时 + 未回收伏笔 + 卷纲", ""]
    L.append("## 依据")
    if clocks:
        for c in sorted(clocks, key=lambda x: x.get("due_day", 0)):
            rel = ""
            if isinstance(c.get("due_day"), int) and isinstance(day_now, int):
                diff = c["due_day"] - day_now
                rel = "今天到期" if diff == 0 else (f"还有{diff}天" if diff > 0 else f"已过{-diff}天")
            L.append(f"- ⏳ {c.get('name')}（{rel}{' ' + str(c.get('due_time')) if c.get('due_time') else ''}）")
    for f in sorted(fores, key=lambda x: x.get("planted_chapter", 0))[:5]:
        L.append(f"- 🕳 {f.get('id')}（第{f.get('planted_chapter')}章埋）：{f.get('clue', '')}")
    if vols:
        L.append("- 📖 卷表（对一下当前故事落在哪卷；卷末钩子：`python direction_forge.py volume <立项> --hooks`）：")
        for v in vols:
            if isinstance(v, dict):
                L.append(f"  - 第{v.get('no')}卷《{v.get('goal', '')}》｜转折：{v.get('turn', '')}")
    L.append("")
    L.append("## A / B / C 三条互斥分支（挑一条写进 outline/branch-simulation.md）")
    L.append("")
    A = "**A · 按约赴面**：直接接最早的倒计时/传话，正面回应，用账本信息（欠账/息数/第几天）当筹码换取信息——推进主线、稳。"
    B = "**B · 反将一军**：不按对方的时间去，先在本章内另起一手（亮账/借人/放话），把对方逼到台前——爽点高、风险是提前得罪大人物。"
    C = "**C · 换视角拉悬念**：切到对手/盟友（阿豪、娘、禄爷、三叔公）的视角给一段反向信息，主角在章末出场——悬疑感强、爽点延后。"
    for x in (A, B, C):
        L.append(f"- {x}")
    L.append("")
    L.append("| 分支 | 主线推进 | 爽点/情绪 | 暴露风险 | 适合章位 |")
    L.append("|---|---|---|---|---|")
    L.append("| A | 高 | 中（智斗） | 低 | 连续推进章的默认项 |")
    L.append("| B | 中 | 高（打脸/反杀） | 中 | 每 3 章一次高潮的章 |")
    L.append("| C | 低 | 中（悬疑） | 低 | 大转折前后做铺垫 |")
    L.append("")
    L.append("> 自动生成只给骨架与依据；选 C/B 时把“对手视角/不按约”的代价写进 brief，不许白捡便宜。")
    md = "\n".join(L) + "\n"
    out = Path(args.out).expanduser().resolve() if args.out else project / "outline" / f"branch-candidates-第{n}章.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(md, encoding="utf-8")
    print(md)
    print(f"[OK] 已写 {out}（采用哪条请抄进 outline/branch-simulation.md）")
    return 0


# ---------------------------------------------------------------------------
# inject（跨书知识库 → project.rules.evolve_rules）
# ---------------------------------------------------------------------------

def cmd_inject(args: argparse.Namespace) -> int:
    project = Path(args.project_dir).expanduser().resolve()
    kb = Path(args.kb).expanduser().resolve() if args.kb else (SCRIPTS.parent.parent / "novel-direction-knowledge")
    rules_file = kb / "rules.json"
    if not rules_file.exists():
        print(f"[FAIL] 找不到知识库 rules.json: {rules_file}")
        return 2
    data = load_json(rules_file, {}) or {}
    promoted = []
    for r in data.get("promoted") or []:
        if isinstance(r, dict):
            promoted.append(r.get("rule") or json.dumps(r, ensure_ascii=False))
        elif isinstance(r, str):
            promoted.append(r)
    pj_path = project / "project.json"
    pj = load_json(pj_path, {}) or {}
    pj.setdefault("rules", {})
    pj["rules"]["evolve_rules"] = promoted
    pj["rules"]["evolve_version"] = data.get("version", 0)
    pj["rules"]["evolve_updated_at"] = now()
    write_json(pj_path, pj)
    print(f"[OK] 已注入跨书规则 {len(promoted)} 条（知识库 v{data.get('version', 0)}）→ project.json.rules.evolve_rules")
    if not promoted:
        c = len(data.get("candidates") or [])
        print(f"  知识库暂无晋升通用规则（候选 {c} 条在攒证据，≥3 本才晋升）——evolve_rules 置空，brief 不会假装有")
    else:
        for r in promoted:
            print(f"  - {str(r)[:120]}")
    return 0


# ---------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="forge_assist", description="写作流程智能助手：写前包/章后QA/漂移看板/一致性预填/分支推演/规则注入")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("brief", help="写前包一键组装")
    p.add_argument("project_dir")
    p.add_argument("--chapter", type=int, required=True)
    p.add_argument("--title", default="")
    p.add_argument("--recall", default="", help="检索召回关键词（可选）")
    p.add_argument("--out", default="")
    p.set_defaults(func=cmd_brief)

    p = sub.add_parser("qa", help="章后一键 QA")
    p.add_argument("project_dir")
    p.add_argument("chapter", type=int)
    p.set_defaults(func=cmd_qa)

    p = sub.add_parser("drift", help="文风漂移看板")
    p.add_argument("project_dir")
    p.add_argument("--spec", default="")
    p.add_argument("--last", type=int, default=0, help="只看最近 N 章")
    p.add_argument("--strict", action="store_true")
    p.set_defaults(func=cmd_drift)

    p = sub.add_parser("prefill", help="六项一致性半自动预填")
    p.add_argument("project_dir")
    p.add_argument("chapter", type=int)
    p.add_argument("--force", action="store_true", help="连已有 pass 的也重置为待判（慎用）")
    p.set_defaults(func=cmd_prefill)

    p = sub.add_parser("branch", help="下一章三选一推演")
    p.add_argument("project_dir")
    p.add_argument("chapter", type=int)
    p.add_argument("--out", default="")
    p.set_defaults(func=cmd_branch)

    p = sub.add_parser("inject", help="跨书知识库晋升规则注入 project.rules.evolve_rules")
    p.add_argument("project_dir")
    p.add_argument("--kb", default="")
    p.set_defaults(func=cmd_inject)
    return ap


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args) or 0)


if __name__ == "__main__":
    sys.exit(main())
