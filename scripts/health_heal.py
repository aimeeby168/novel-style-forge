#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""health_heal.py — 健康缺失智能修复（Phase A，三省六部分工）

用法:
  python -X utf8 health_heal.py <项目目录> [--smart] [--dry-run] [--limit N]

流程:
  中书省：读 health-report.json，按 assets/heal-policy.json 生成修复计划；
  六部：可自动模块走 pipeline；author_profile / verify_300 / coach / retention
        按证据自动聚合、自动草稿或判定不适用；人工卡模块只列清单不伪造；
  门下省：校验自动草稿标记（<!-- NSFORGE:AUTO_DRAFT -->）与证据，不冒充正式/human_confirmed；
  尚书省：所有写入前快照到 _ops/heal-backups/<时间>/，并写 _ops/heal-state.json 与 heal-plan.md。

退出码: 0=无缺失/过期（自动草稿与不适用不算缺失）  1=仍有需人工/Phase B 模块
        2=有自动动作失败  3=参数/文件错误
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import auto_prepare

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
DEFAULTS = SKILL / "assets" / "pipeline-defaults.json"
POLICY = SKILL / "assets" / "heal-policy.json"
HEALTH = HERE / "health_report.py"
PIPELINE = HERE / "pipeline.py"
DEEP_DIVE = HERE / "deep_dive.py"
RETENTION = HERE / "retention.py"
TZ = timezone(timedelta(hours=8))
AUTO_DRAFT_MARK = "<!-- NSFORGE:AUTO_DRAFT -->"
SPECIAL_IDS = {"author_profile", "verify_300", "coach", "retention", "martial_manual", "enemy_system"}
VALID_GENRES = {
    "ancient_romance", "history_spy", "infinite_flow", "modern_romance", "mystery",
    "period_farming", "republic_romance", "rule_horror", "scifi_apocalypse",
    "urban_realism", "warlord", "xuanhuan",
}

# 人工模块的真实入口修正（registry/health 里可能写着不存在的子命令）
MANUAL_HINTS = {
    "martial_manual": "Phase B 再做自动准备；当前可手工：deep_dive.py manual build --input <秘籍卡.json> --out <deep-dive>（先 manual scan 出候选，再 coverage_audit.py manual 判定）",
    "enemy_system": "Phase B 再做自动准备；当前可手工：deep_dive.py enemies prepare <源> --book-map <book-map.json> --out <deep-dive> → 手写 enemies/cards/<名>.json 与 enemies/system/<名>.json → enemies aggregate --strict → enemies iq <deep-dive>",
}


def _now() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")


def _read_json(p: Path) -> Dict[str, Any]:
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _write_json(p: Path, d: Any) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")


def _resolve(project_arg: str) -> Tuple[Path, Path]:
    p = Path(project_arg).expanduser().resolve()
    if p.name == "deep-dive" and p.is_dir():
        return p.parent, p
    return p, p / "deep-dive"


def _load_policy() -> Dict[str, Any]:
    return _read_json(POLICY) or {"modules": {}, "roles": {}}


def _run(cmd: List[str], cwd: Optional[Path] = None) -> Tuple[int, str, str]:
    p = subprocess.run(
        cmd, cwd=str(cwd) if cwd else None, capture_output=True, text=True,
        encoding="utf-8", errors="replace",
    )
    return p.returncode, (p.stdout or "").strip(), (p.stderr or "").strip()


def run_json(cmd: List[str]) -> Tuple[Optional[Dict[str, Any]], int]:
    rc, out, _ = _run(cmd)
    try:
        d = json.loads(out)
        return (d if isinstance(d, dict) else None), rc
    except Exception:
        return None, rc


def load_health(project: Path) -> Optional[Dict[str, Any]]:
    data, _ = run_json([sys.executable, "-X", "utf8", str(HEALTH), str(project), "--json", "--no-write"])
    if isinstance(data, dict):
        return data
    cand = project / "deep-dive" / "health" / "health-report.json"
    if cand.exists():
        return _read_json(cand)
    return None


def auto_ids() -> set:
    try:
        d = _read_json(DEFAULTS)
        return set((d.get("modules") or {}).keys())
    except Exception:
        return set()


def _snapshot(deep: Path, targets: List[Path], backup_dir: Path) -> List[Dict[str, Any]]:
    """把已存在的文件快照到 _ops/heal-backups/<时间>/，返回回滚记录。
    备份统一加 .bak 后缀，避免被 HTML 扫描/导航注入误当成正式产物。"""
    recs: List[Dict[str, Any]] = []
    seen = set()
    for target in targets:
        files: List[Path] = []
        if target.is_dir():
            if target.is_dir():
                files = [p for p in target.rglob("*") if p.is_file()]
        elif target.is_file():
            files = [target]
        for f in files:
            rel = str(f.relative_to(deep)).replace("\\", "/") if f.is_relative_to(deep) else str(f)
            if rel in seen:
                continue
            seen.add(rel)
            dst = backup_dir / (rel + ".bak")
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, dst)
            recs.append({"path": rel, "existed": True, "backup": str(dst)})
    return recs


def _mark_html(text: str, banner: str = "🚧 自动草稿（auto_draft）· 未冒充正式完成 / human_confirmed") -> str:
    text = text if AUTO_DRAFT_MARK in text else (AUTO_DRAFT_MARK + "\n" + text)
    if banner and "<body" in text and banner not in text:
        idx = text.find(">", text.find("<body"))
        if idx != -1:
            div = (
                f'\n<div style="margin:0;padding:10px 16px;background:#fff3cd;color:#7a4b00;'
                f'border-bottom:1px solid #f0c36d;font:14px/1.6 system-ui,sans-serif">'
                f'{banner}</div>'
            )
            text = text[: idx + 1] + div + text[idx + 1:]
    return text


def _prepend_md_note(text: str, note: str) -> str:
    if "自动草稿" in text[:200]:
        return text
    return f"> 🚧 {note}\n\n" + text


def _find_book_map(project: Path, deep: Path) -> Tuple[Optional[Path], Dict[str, Any]]:
    cands = [
        project / "book-map" / "book-map.json",
        deep / "book-map.json",
        project / "book_map" / "book-map.json",
    ]
    for p in cands:
        if p.is_file():
            return p, _read_json(p)
    return None, {}


def _safe_names(data: Any, limit: int = 8) -> List[str]:
    out: List[str] = []
    items = None
    if isinstance(data, dict):
        for key in ("characters", "roles", "items", "top_characters", "list"):
            if isinstance(data.get(key), list):
                items = data[key]
                break
    elif isinstance(data, list):
        items = data
    for it in items or []:
        name = ""
        if isinstance(it, str):
            name = it
        elif isinstance(it, dict):
            name = str(it.get("name") or it.get("角色") or it.get("title") or "")
        if name and name not in out:
            out.append(name)
        if len(out) >= limit:
            break
    return out


def _top_character_names(deep: Path, limit: int = 8) -> List[str]:
    names: List[str] = []
    cdir = deep / "characters"
    if cdir.is_dir():
        for p in sorted(cdir.glob("*.json")):
            got = _safe_names(_read_json(p), limit)
            for n in got:
                if n not in names:
                    names.append(n)
            if len(names) >= limit:
                break
    return names[:limit]


def _auto_draft_author_profile(project: Path, deep: Path) -> Dict[str, Any]:
    bm_path, bm = _find_book_map(project, deep)
    meta = _read_json(project / "project.json")
    source = str(meta.get("source") or bm.get("source") or "<源小说.txt>")
    bm_stats = bm.get("stats") if isinstance(bm.get("stats"), dict) else {}
    chars = _top_character_names(deep, 8)
    cards = sorted((deep / "cards").glob("*.json")) if (deep / "cards").is_dir() else []
    how = [
        f"deep_dive.py prepare \"{source}\" --book-map \"{bm_path or '<book-map.json>'}\" --out \"{deep}\"",
        "按 deep-dive/inputs/ 抽读并填写 deep-dive/cards/*.json",
        f"deep_dive.py aggregate --strict \"{deep}\"",
    ]
    doc = {
        "schema_version": "1.0",
        "status": "auto_draft",
        "auto_draft": True,
        "generated_at": _now(),
        "source": "health_heal --smart",
        "reason": "尚无有效抽样章节卡（cards/*.json 为空或缺）；先产出可打开骨架，不编造作者画像结论。",
        "selected_count": 0,
        "valid_cards": 0,
        "cards": [],
        "auto_filled_fields": {
            "book_stats": {
                "title": (bm.get("title") or project.name),
                "chapters": bm_stats.get("chapters") or bm.get("chapters") or "—",
                "chars": bm_stats.get("chars") or bm.get("chars") or "—",
                "source": str(bm_path) if bm_path else "",
            },
            "top_characters": chars,
            "sample_coverage": {"valid_cards": 0, "cards_found": len(cards), "required": "至少 3 张有效抽样章卡"},
        },
        "missing_fields": ["抽样章节卡 cards/*.json", "作者画像聚合结果", "人工确认"],
        "how_to_complete": how,
        "disclaimer": "自动草稿，不是正式作者画像，不得当作 human_confirmed 使用。",
    }
    (deep / "author-profile.json").write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    md = [
        f"# 作者画像聚合 · {project.name}（自动草稿）", "",
        "> 🚧 自动草稿（auto_draft）：尚无有效抽样章节卡，本页只列缺口与补卡路径，不编造作者画像结论。", "",
        f"- 书籍统计：{doc['auto_filled_fields']['book_stats']['chapters']} 章 / {doc['auto_filled_fields']['book_stats']['chars']} 字",
        f"- 抽样卡：{len(cards)} 个文件 / 有效卡 0",
        f"- 代表角色（来自角色图谱，仅供核对）：{'、'.join(chars) or '—'}", "",
        "## 补齐步骤", "",
    ] + [f"{i}. `{c}`" for i, c in enumerate(how, 1)] + [
        "", "## 边界", "", "- 完成真实抽样与 aggregate 后，本页会被正式结果覆盖；人工确认前不得标记为 human_confirmed。", "",
    ]
    (deep / "author-profile.md").write_text("\n".join(md), encoding="utf-8")
    html_body = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>作者画像聚合（自动草稿）· {project.name}</title>
<style>body{{margin:0;background:#f7f4ec;color:#1f2933;font-family:"Noto Sans SC","Microsoft YaHei",system-ui,sans-serif;line-height:1.7}}
.wrap{{max-width:960px;margin:0 auto;padding:20px 16px 48px}}header{{background:linear-gradient(135deg,#3a2f1f,#6b4e2e);color:#fff8ea;border-radius:14px;padding:20px 22px}}
section{{background:#fffdf8;border:1px solid #d9d2c3;border-radius:12px;padding:14px 18px;margin:14px 0}}code{{background:#f3eee3;padding:1px 5px;border-radius:5px;font-size:12px}}
.tag{{display:inline-block;background:#fff3cd;color:#7a4b00;border-radius:999px;padding:2px 10px;font-size:12px;font-weight:700}}</style></head>
<body>{AUTO_DRAFT_MARK}
<div class="wrap"><header><h1>🪶 作者画像聚合 · 自动草稿</h1>
<p>{project.name} ｜ 生成：{doc['generated_at']} ｜ <span class="tag">auto_draft</span></p></header>
<section><h2>🚧 状态说明</h2><p>{doc['reason']}</p><p>自动草稿仅作骨架，不冒充正式完成或 human_confirmed。</p></section>
<section><h2>📊 已自动填充字段</h2><ul>
<li>书籍统计：{doc['auto_filled_fields']['book_stats']['chapters']} 章 / {doc['auto_filled_fields']['book_stats']['chars']} 字</li>
<li>抽样卡：{len(cards)} 个文件 / 有效卡 0</li>
<li>代表角色（角色图谱）：{'、'.join(chars) or '—'}</li></ul></section>
<section><h2>🧭 补齐步骤</h2><ol>{''.join(f'<li><code>{h}</code></li>' for h in how)}</ol></section>
<footer style="color:#6b7280;font-size:12px">novel-style-forge · health_heal --smart · auto_draft</footer></div></body></html>"""
    (deep / "author-profile.html").write_text(html_body, encoding="utf-8")
    return {
        "status": "auto_draft",
        "outputs": ["author-profile.json", "author-profile.md", "author-profile.html"],
        "evidence": [str(bm_path) if bm_path else "book-map.json（未找到）"],
        "note": doc["reason"],
    }


def _auto_aggregate_author_profile(deep: Path) -> Dict[str, Any]:
    rc, out, err = _run([sys.executable, "-X", "utf8", str(DEEP_DIVE), "aggregate", str(deep)])
    data = _read_json(deep / "author-profile.json")
    if rc == 0 and int(data.get("valid_cards") or 0) > 0:
        return {
            "status": "done",
            "outputs": ["author-profile.json", "author-profile.md", "author-profile.html"],
            "evidence": [f"{int(data.get('valid_cards') or 0)} 张有效抽样卡"],
            "note": "deep_dive.py aggregate 聚合成功",
        }
    # 没有有效卡：回落自动草稿
    res = _auto_draft_author_profile(deep.parent, deep)
    res["note"] = "aggregate 未得到有效卡（rc=%s），回落自动草稿；%s" % (rc, res.get("note", ""))
    return res


def _original_draft_text() -> str:
    """固定原创非正式试稿（不引用任何样本原文/专名），只用于自动草稿占位验货。"""
    return (
        "天色刚亮，河埠头的石阶还带着潮气。\n"
        "船家把缆绳往木桩上绕了两圈，抬头看了看水面，低声说今日的水比昨天急，得早半个时辰开船。\n"
        "岸边的早点摊刚支起棚子，油锅响了一声，白汽顺着风往桥上飘。\n"
        "“船家，货都装齐了吗？”一个穿灰布短褂的年轻人踩着石阶下来，手里攥着一张折了角的单子。\n"
        "船家接过单子扫了一眼，没有立刻回答，只把最上面那包货挪到船舱角落，又用麻布盖好。\n"
        "年轻人看出了不对劲，压低声音问：“少了哪一包？”\n"
        "船家朝桥头努了努嘴。那里停着一辆青篷车，车帘垂着，车夫坐在辕上打盹，像是等了很久。\n"
        "“不是少，是有人先来问过价。”船家把单子还回去，“他说那包货今日不走了。”\n"
        "年轻人把单子重新折好，塞进袖口，站在岸边没动。\n"
        "河风把他的衣角吹得贴在腿上，他看了那辆车一会儿，转身往桥上走，脚步不快，却也没有回头。\n"
        "船家在后头喊了一声：“还开不开？”\n"
        "“开。”年轻人抬手摆了摆，“货留下，人先走。”"
    )


def _auto_draft_verify_300(project: Path, deep: Path) -> Dict[str, Any]:
    spec_path = deep / "spec" / "style-spec.json"
    if not spec_path.is_file():
        return {"status": "blocked", "outputs": [], "evidence": [], "note": "缺 spec/style-spec.json，先跑 spec build"}
    draft_dir = deep / "_forge" / "auto-drafts"
    draft_dir.mkdir(parents=True, exist_ok=True)
    draft_path = draft_dir / "verify-300-draft.md"
    draft_path.write_text(_original_draft_text() + "\n", encoding="utf-8")
    cmd = [
        sys.executable, "-X", "utf8", str(DEEP_DIVE), "spec", "verify", str(deep),
        "--draft", str(draft_path), "--title", "自动草稿试稿（非正式，待人工重写）", "--chars", "300",
    ]
    rc, out, err = _run(cmd)
    vdir = deep / "spec" / "verify"
    jp, mp, hp = vdir / "verify-300.json", vdir / "verify-300.md", vdir / "verify-300.html"
    if rc != 0 or not jp.is_file() or not hp.is_file():
        return {"status": "blocked", "outputs": [str(draft_path)], "evidence": [], "note": f"spec verify 失败 rc={rc}: {(err or out)[:300]}"}
    rep = _read_json(jp)
    rep.update({
        "status": "auto_draft", "auto_draft": True, "source": "health_heal --smart",
        "auto_draft_reason": "自动生成的非正式原创试稿，仅用于跑通验货流程；不可当正式验收或 human_confirmed",
        "draft_path": str(draft_path),
        "next_step": "用真实人工试稿重跑：deep_dive.py spec verify <deep-dive> --draft <试稿.txt>",
    })
    _write_json(jp, rep)
    if mp.is_file():
        mp.write_text(_prepend_md_note(mp.read_text(encoding="utf-8"), "自动草稿试稿验货结果，非正式验收；用真实试稿重跑后覆盖本页。"), encoding="utf-8")
    html_text = _mark_html(hp.read_text(encoding="utf-8"))
    hp.write_text(html_text, encoding="utf-8")
    verdict = rep.get("verdict") or "—"
    score = rep.get("fit_score")
    return {
        "status": "auto_draft",
        "outputs": [
            "spec/verify/verify-300.json", "spec/verify/verify-300.md", "spec/verify/verify-300.html",
            "_forge/auto-drafts/verify-300-draft.md",
        ],
        "evidence": [str(spec_path), f"verdict={verdict}", f"fit_score={score}"],
        "note": f"自动原创试稿验货完成（结论 {verdict}，拟合分 {score}）；仅占位草稿，需人工重写正式试稿。",
    }


def _genre_ids() -> set:
    return set(VALID_GENRES)


def _pick_auto_genre(project: Path, deep: Path) -> Tuple[str, str]:
    spec = _read_json(deep / "spec" / "style-spec.json")
    g = spec.get("genre") if isinstance(spec.get("genre"), dict) else {}
    gid = str(g.get("id") or "").strip()
    if gid in _genre_ids():
        return gid, "来自 spec/style-spec.json"
    meta = _read_json(project / "project.json")
    text = " ".join([
        str(meta.get("title") or ""), project.name, str(meta.get("genre") or ""),
        str(meta.get("tags") or ""),
    ])
    tag = _read_json(deep / "tags" / "tag-profile.json")
    if isinstance(tag.get("classification"), dict):
        for k in ("primary", "main_category", "channel"):
            v = tag["classification"].get(k)
            if isinstance(v, dict):
                text += " " + str(v.get("name") or v.get("label") or v.get("id") or "")
            elif v:
                text += " " + str(v)
    rules = [
        (("藩镇", "节度使", "军阀", "乱世", "兵权"), "warlord"),
        (("谍", "朝堂", "权谋", "历史", "古代"), "history_spy"),
        (("修仙", "仙侠", "玄幻", "宗门", "灵根"), "xuanhuan"),
        (("无限流", "副本", "轮回"), "infinite_flow"),
        (("科幻", "末日", "丧尸", "废土"), "scifi_apocalypse"),
        (("规则怪谈", "诡异", "恐怖", "怪谈"), "rule_horror"),
        (("悬疑", "推理", "探案", "灵异"), "mystery"),
        (("种田", "家长里短", "田园"), "period_farming"),
        (("民国",), "republic_romance"),
        (("古代言情", "古言", "宫斗"), "ancient_romance"),
        (("现代言情", "总裁", "甜宠", "婚"), "modern_romance"),
        (("都市", "现实", "赘婿", "神豪", "职场"), "urban_realism"),
    ]
    for kws, gid2 in rules:
        if any(k in text for k in kws):
            return gid2, f"关键词匹配：{text.strip()[:80]}"
    return "urban_realism", "未命中题材关键词，回落通用基线（需人工复核题材）"


def _auto_draft_coach(project: Path, deep: Path) -> Dict[str, Any]:
    spec_path = deep / "spec" / "style-spec.json"
    if not spec_path.is_file():
        return {"status": "blocked", "outputs": [], "evidence": [], "note": "缺 spec/style-spec.json，先跑 spec build"}
    gid, gnote = _pick_auto_genre(project, deep)
    topic = f"{project.name} · 同题仿写训练（自动草稿）"
    cmd = [
        sys.executable, "-X", "utf8", str(DEEP_DIVE), "coach", "init", str(deep),
        "--genre", gid, "--topic", topic,
    ]
    rc, out, err = _run(cmd)
    cdir = deep / "coach"
    jp, hp, mp = cdir / "coach-map.json", cdir / "coach-map.html", cdir / "coach-map.md"
    if rc != 0 or not jp.is_file() or not hp.is_file():
        return {"status": "blocked", "outputs": [], "evidence": [], "note": f"coach init 失败 rc={rc}: {(err or out)[:300]}"}
    rep = _read_json(jp)
    rep.update({
        "status": "auto_draft", "auto_draft": True, "source": "health_heal --smart",
        "auto_draft_reason": "coach init 只生成三阶段脚手架与写前约束包，未执行任何 review；不可当正式完成",
        "auto_draft_genre": {"id": gid, "pick_reason": gnote},
        "next_step": "人工确认题材与训练题目后，用真实试稿跑 coach review；通过后才移除 auto_draft",
    })
    _write_json(jp, rep)
    if mp.is_file():
        mp.write_text(_prepend_md_note(mp.read_text(encoding="utf-8"), "coach 自动脚手架（auto_draft），未做任何 review；请人工确认题材与题目。"), encoding="utf-8")
    hp.write_text(_mark_html(hp.read_text(encoding="utf-8")), encoding="utf-8")
    for fn in ("coach-brief.md", "coach-prompt.md", "write-brief.md"):
        p = cdir / fn
        if p.is_file():
            p.write_text(_prepend_md_note(p.read_text(encoding="utf-8"), "随 coach 自动脚手架生成（auto_draft），写前请人工确认题材/题目。"), encoding="utf-8")
    outputs = sorted(str(p.relative_to(deep)).replace("\\", "/") for p in cdir.rglob("*") if p.is_file())
    return {
        "status": "auto_draft",
        "outputs": outputs,
        "evidence": [str(spec_path), f"genre={gid}（{gnote}）"],
        "note": "coach init 脚手架完成；无任何 review 记录，需人工确认题材与试稿。",
    }


def _run_retention(project: Path, deep: Path) -> Dict[str, Any]:
    out_dir = deep / "retention"
    cmd = [sys.executable, "-X", "utf8", str(RETENTION), "report", str(project), "--out", str(out_dir)]
    rc, out, err = _run(cmd)
    hp, jp = out_dir / "retention-map.html", out_dir / "retention-map.json"
    if rc == 0 and hp.is_file() and jp.is_file():
        return {
            "status": "done", "outputs": ["retention/retention-map.html", "retention/retention-map.json"],
            "evidence": ["retention.py report 成功"], "note": (out.splitlines()[-1] if out else "retention report 完成")[:200],
        }
    return {"status": "blocked", "outputs": [], "evidence": [], "note": f"retention report 失败 rc={rc}: {(err or out)[:300]}"}


def _build_actions(rep: Dict[str, Any]) -> List[Dict[str, Any]]:
    policy = _load_policy()
    pmods = policy.get("modules") or {}
    auto = auto_ids()
    plan_by_id = {x["id"]: x for x in (rep.get("rerun_plan") or [])}
    actions: List[Dict[str, Any]] = []
    # 不适用模块也写入计划，便于看清为什么跳过
    for r in rep.get("modules") or []:
        if r.get("status") == "不适用":
            actions.append({
                "id": r["id"], "name": r["name"], "strategy": "not_applicable",
                "province": "户部" if r["id"] == "retention" else "中书省",
                "status": "skipped", "reason": r.get("applicable_reason") or r.get("status"),
                "hint": r.get("hint", ""), "note": r.get("applicable_reason") or "不适用，不生成产物",
            })
    for item in rep.get("rerun_plan") or []:
        mid = item["id"]
        pm = pmods.get(mid) or {}
        if mid in auto and mid not in SPECIAL_IDS:
            strategy = "pipeline_run"
            province = "六部"
        elif mid == "martial_manual":
            strategy = "auto_prepare_manual"
            province = pm.get("province") or "兵部"
        elif mid == "enemy_system":
            strategy = "auto_prepare_enemy"
            province = pm.get("province") or "兵部"
        elif mid == "author_profile":
            strategy = "auto_aggregate_or_draft"
            province = pm.get("province") or "礼部"
        elif mid == "verify_300":
            strategy = "auto_draft"
            province = pm.get("province") or "礼部"
        elif mid == "coach":
            strategy = "auto_scaffold"
            province = pm.get("province") or "吏部"
        elif mid == "retention":
            strategy = "retention_report"
            province = pm.get("province") or "户部"
        elif mid in auto:
            strategy = "pipeline_run"
            province = "六部"
        else:
            strategy = "manual_pending"
            province = "兵部"
        actions.append({
            "id": mid, "name": item["name"], "strategy": strategy, "province": province,
            "status": "planned" if strategy != "manual_pending" else "manual",
            "reason": item.get("reason", ""), "hint": item.get("hint", ""),
            "note": MANUAL_HINTS.get(mid, "") if strategy == "manual_pending" else "",
        })
    return actions


def _render_plan_md(state: Dict[str, Any]) -> str:
    s = state.get("summary", {})
    L = [
        f"# 健康智能修复计划 · {state.get('project')}", "",
        f"> health_heal --smart · {state.get('generated_at')} ｜ 模式：{state.get('mode')} ｜ v{state.get('version')}", "",
        "## 三省六部职责", "",
    ]
    for k, v in (state.get("roles") or {}).items():
        L.append(f"- **{k}**：{v}")
    L += [
        "", "## 汇总", "",
        f"- 计划动作 {s.get('planned', 0)} 项：完成 {s.get('done', 0)} ｜ 自动草稿 {s.get('auto_draft', 0)} ｜ 需人工/Phase B {s.get('manual', 0)} ｜ 阻塞 {s.get('blocked', 0)} ｜ 不适用/跳过 {s.get('skipped', 0)}", "",
        "## 动作清单", "",
        "| 模块 | 策略 | 六部/省 | 状态 | 说明 | 产物 |",
        "|---|---|---|---|---|---|",
    ]
    for a in state.get("actions") or []:
        outputs = "、".join(a.get("outputs") or []) or "—"
        note = str(a.get("note") or a.get("reason") or "").replace("|", "｜")[:160]
        L.append(f"| {a.get('name')}（{a.get('id')}） | {a.get('strategy')} | {a.get('province')} | {a.get('status')} | {note} | {outputs} |")
    L += ["", "## 自动草稿边界", "",
          "- 自动草稿带 `<!-- NSFORGE:AUTO_DRAFT -->` 标记或 `status=auto_draft`，不算“已生成”，不进入重跑队列，不冒充 `human_confirmed`。",
          "- 自动草稿要进阶为正式完成：用真实材料/人工试稿重跑对应命令，去掉标记后再跑 `health_report.py` 与 `auto_confirm.py`/`ops_audit.py`。", "",
          "## 快照与回滚", ""]
    rb = state.get("rollback") or []
    if not rb:
        L.append("本次没有写入文件。")
    else:
        for rec in rb:
            for f in rec.get("files") or []:
                path = str(f.get("path", "")).replace("\\", "/")
                if f.get("existed"):
                    bk = str(f.get("backup", "")).replace("\\", "/")
                    L.append(f"- 覆盖前备份：`{path}` ← `{bk}`")
                else:
                    L.append(f"- 新增文件（回滚删除）：`{path}`")
    L += ["", "## 产物", "", "- `_ops/heal-state.json`（机器可读）", "- `_ops/heal-plan.md`（本文件）", ""]
    return "\n".join(L)


def main() -> int:
    ap = argparse.ArgumentParser(description="健康缺失智能修复（Phase A，三省六部）")
    ap.add_argument("project")
    ap.add_argument("--smart", action="store_true", help="启用 Phase A 智能修复（默认即启用，保留兼容）")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--limit", type=int, default=0, help="最多执行几个可自动动作（0=不限）")
    a = ap.parse_args()

    project, deep = _resolve(a.project)
    if not deep.is_dir():
        print(f"错误：找不到 deep-dive 目录：{deep}")
        return 3
    rep = load_health(project)
    if not rep:
        print("错误：读不到健康报告，请先跑 python -X utf8 deep_dive.py health <项目>")
        return 3

    policy = _load_policy()
    actions = _build_actions(rep)
    executable = [x for x in actions if x["status"] == "planned"]
    if a.limit and a.limit > 0:
        for x in executable[a.limit:]:
            x["status"] = "skipped_limit"
            x["note"] = f"--limit {a.limit} 限制，本次未执行"

    if a.dry_run:
        print(f"[健康·smart] {rep.get('project')}：计划 {len(actions)} 项")
        for x in actions:
            print(f"  - {x['name']}（{x['id']}）[{x['strategy']}] {x['status']}：{x.get('note') or x.get('reason') or ''}")
        return 1 if any(x["strategy"] == "manual_pending" or x["status"] in ("planned", "manual") for x in actions) else 0

    stamp = datetime.now(TZ).strftime("%Y%m%d-%H%M%S")
    backup_dir = deep / "_ops" / "heal-backups" / stamp
    rollback_records: List[Dict[str, Any]] = []
    auto = auto_ids()
    src = rep.get("source") or ""

    # 先快照所有可能被覆盖的产物
    def snap_for(mid: str) -> List[Dict[str, Any]]:
        targets: List[Path] = []
        if mid == "author_profile":
            targets = [deep / "author-profile.json", deep / "author-profile.md", deep / "author-profile.html"]
        elif mid == "verify_300":
            targets = [deep / "spec" / "verify", deep / "_forge" / "auto-drafts" / "verify-300-draft.md"]
        elif mid == "coach":
            targets = [deep / "coach"]
        elif mid == "retention":
            targets = [deep / "retention"]
        elif mid == "martial_manual":
            targets = [deep / "martial-manual" / "manual-map.json", deep / "martial-manual" / "manual-map.html",
                       deep / "martial-manual" / "manual-map.md"]
        elif mid == "enemy_system":
            targets = [deep / "enemies" / "enemy-system.json", deep / "enemies" / "enemy-system.html",
                       deep / "enemies" / "enemy-system.md", deep / "enemies" / "plan",
                       deep / "enemies" / "candidates.json", deep / "enemies" / "candidates.md",
                       deep / "enemies" / "ladder-skeleton.md"]
        if not targets:
            return []
        recs = _snapshot(deep, targets, backup_dir)
        # 补记还不存在但会被创建的文件（如 coach 首次生成）
        if mid == "author_profile":
            existing = {r["path"] for r in recs}
            for rel in ("author-profile.json", "author-profile.md", "author-profile.html"):
                if rel not in existing:
                    recs.append({"path": rel, "existed": False, "backup": ""})
        elif mid == "verify_300":
            existing = {r["path"] for r in recs}
            for rel in ("spec/verify/verify-300.json", "spec/verify/verify-300.md", "spec/verify/verify-300.html", "_forge/auto-drafts/verify-300-draft.md"):
                if rel not in existing:
                    recs.append({"path": rel, "existed": False, "backup": ""})
        elif mid == "coach":
            existing = {r["path"] for r in recs}
            if not (deep / "coach").is_dir():
                recs.append({"path": "coach/", "existed": False, "backup": ""})
            elif not existing:
                pass
        elif mid == "retention":
            existing = {r["path"] for r in recs}
            for rel in ("retention/retention-map.json", "retention/retention-map.html", "retention/retention-map.md"):
                if rel not in existing:
                    recs.append({"path": rel, "existed": False, "backup": ""})
        elif mid == "martial_manual":
            existing = {r["path"] for r in recs}
            for rel in ("martial-manual/manual-map.json", "martial-manual/manual-map.html", "martial-manual/manual-map.md",
                        "martial-manual/manual-prep.json", "martial-manual/manual-prep.md"):
                if rel not in existing:
                    recs.append({"path": rel, "existed": False, "backup": ""})
        elif mid == "enemy_system":
            existing = {r["path"] for r in recs}
            for rel in ("enemies/enemy-system.json", "enemies/enemy-system.html", "enemies/enemy-system.md",
                        "enemies/enemy-prep.json", "enemies/enemy-prep.md"):
                if rel not in existing:
                    recs.append({"path": rel, "existed": False, "backup": ""})
        return recs

    # 1) pipeline 批量动作
    pipe_actions = [x for x in executable if x["strategy"] == "pipeline_run"]
    if pipe_actions:
        ids = ",".join(x["id"] for x in pipe_actions)
        print(f"[尚书省] pipeline run --only {ids}")
        rc, out, err = _run([
            sys.executable, "-X", "utf8", str(PIPELINE), "run", src,
            "--project", str(project), "--only", ids,
        ])
        for x in pipe_actions:
            x["status"] = "done" if rc == 0 else "error"
            x["note"] = "pipeline 补跑完成" if rc == 0 else f"pipeline rc={rc}: {(err or out)[-300:]}"
            x["outputs"] = []

    # 2) 六部智能动作
    for x in executable:
        if x["strategy"] == "pipeline_run":
            continue
        mid = x["id"]
        recs = snap_for(mid)
        x["backups"] = recs
        if recs:
            rollback_records.append({"module": mid, "files": recs})
        try:
            if mid == "author_profile":
                # 有抽样卡才走 aggregate；否则直接自动草稿
                cards = sorted((deep / "cards").glob("*.json")) if (deep / "cards").is_dir() else []
                res = _auto_aggregate_author_profile(deep) if cards else _auto_draft_author_profile(project, deep)
            elif mid == "verify_300":
                res = _auto_draft_verify_300(project, deep)
            elif mid == "coach":
                res = _auto_draft_coach(project, deep)
            elif mid == "retention":
                res = _run_retention(project, deep)
            elif mid == "martial_manual":
                res = auto_prepare.prepare_martial_manual(project, deep)
            elif mid == "enemy_system":
                res = auto_prepare.prepare_enemy_system(project, deep)
            else:
                res = {"status": "manual", "outputs": [], "evidence": [], "note": MANUAL_HINTS.get(mid, x.get("hint", ""))}
        except Exception as e:
            res = {"status": "error", "outputs": [], "evidence": [], "note": f"异常：{type(e).__name__}: {e}"}
        x["status"] = res.get("status", "error")
        x["outputs"] = res.get("outputs", [])
        x["evidence"] = res.get("evidence", [])
        x["note"] = res.get("note", "")
        # 门下省证据校验：自动草稿必须带标记/状态，否则降级为 error
        if x["status"] == "auto_draft":
            if not _verify_auto_draft_marker(deep, mid):
                x["status"] = "error"
                x["note"] = (x.get("note", "") + "；门下省校验失败：缺少 auto_draft 标记").strip("；")

    # 3) 刷新索引与健康报告
    _run([sys.executable, "-X", "utf8", str(DEEP_DIVE), "index", str(deep)])
    _run([sys.executable, "-X", "utf8", str(HEALTH), str(project)])
    rep2 = load_health(project) or rep

    # 4) 回填 pipeline 动作的复查状态
    mod_status = {m["id"]: m["status"] for m in (rep2.get("modules") or [])}
    for x in actions:
        if x["strategy"] == "pipeline_run" and x["status"] == "done":
            st = mod_status.get(x["id"], "")
            if st and st != "已生成":
                x["status"] = "error"
                x["note"] = f"pipeline 退出 0 但复查状态={st}"

    summary = {
        "planned": len(actions),
        "done": sum(1 for x in actions if x["status"] == "done"),
        "auto_draft": sum(1 for x in actions if x["status"] == "auto_draft"),
        "manual": sum(1 for x in actions if x["status"] in ("manual", "manual_pending")),
        "blocked": sum(1 for x in actions if x["status"] in ("error", "blocked")),
        "skipped": sum(1 for x in actions if x["status"] in ("skipped", "skipped_limit")),
    }
    ops = deep / "_ops"
    old_state = _read_json(ops / "heal-state.json")
    history = old_state.get("history") if isinstance(old_state.get("history"), list) else []
    if old_state.get("actions"):
        history.append({
            "generated_at": old_state.get("generated_at"),
            "summary": old_state.get("summary"),
            "actions": [
                {k: a.get(k) for k in ("id", "strategy", "status", "province", "note")}
                for a in (old_state.get("actions") or [])
            ],
        })
    state = {
        "schema": "novel-style-forge/heal-state@1",
        "version": "1.0.0",
        "generated_at": _now(),
        "updated_at": _now(),
        "project": rep.get("project") or project.name,
        "project_dir": str(project),
        "deep_dive": str(deep),
        "project_type": rep.get("project_type", ""),
        "mode": "smart-dry-run" if a.dry_run else "smart",
        "roles": {
            "中书省": "health_heal --smart 读 health-report + heal-policy 出计划",
            "门下省": "自动草稿标记/证据校验；正式审计继续用 auto_confirm.py / ops_audit.py",
            "尚书省": "pipeline/run_ledger 执行；写入前快照 _ops/heal-backups",
            "六部": "author_profile/verify_300/coach/retention 的 prep/autofill/validate",
        },
        "summary": summary,
        "actions": actions,
        "rollback": rollback_records,
        "backup_dir": str(backup_dir) if rollback_records else "",
        "history": history[-20:],
        "recheck": {
            "health_summary": rep2.get("summary", {}),
            "rerun_plan": rep2.get("rerun_plan", []),
        },
    }
    ops.mkdir(parents=True, exist_ok=True)
    _write_json(ops / "heal-state.json", state)
    (ops / "heal-plan.md").write_text(_render_plan_md(state), encoding="utf-8")

    for x in actions:
        print(f"  {x['status']:12s} {x['name']}（{x['id']}）[{x['strategy']}] {x.get('note') or x.get('reason') or ''}")
    s2 = rep2.get("summary", {})
    print(f"[复查] 已生成 {s2.get('generated')}/{s2.get('modules')} ｜ 自动草稿 {s2.get('auto_draft', 0)} ｜ 不适用 {s2.get('not_applicable', 0)} ｜ 缺失/半成品 {int(s2.get('missing') or 0) + int(s2.get('partial') or 0)} ｜ 重跑 {s2.get('rerun', 0)}")
    print(f"[产出] {ops / 'heal-state.json'} ｜ {ops / 'heal-plan.md'}")
    if any(x["status"] in ("error", "blocked") for x in actions):
        return 2
    manual_left = any(
        (m.get("status", "").startswith("缺失") or m.get("status") in ("缺 JSON", "缺 HTML")) and m.get("id") not in ("author_profile", "verify_300", "coach", "retention")
        for m in (rep2.get("modules") or [])
    )
    return 1 if manual_left else 0


def _verify_auto_draft_marker(deep: Path, mid: str) -> bool:
    """门下省：检查自动草稿产物是否带标记/状态，防止冒充正式完成。"""
    checks = {
        "author_profile": ["author-profile.html", "author-profile.json"],
        "verify_300": ["spec/verify/verify-300.html", "spec/verify/verify-300.json"],
        "coach": ["coach/coach-map.html", "coach/coach-map.json"],
        "martial_manual": ["martial-manual/manual-map.html", "martial-manual/manual-map.json"],
        "enemy_system": ["enemies/enemy-system.html", "enemies/enemy-system.json"],
    }.get(mid) or []
    if not checks:
        return True
    text = ""
    for rel in checks:
        p = deep / rel
        if p.is_file():
            try:
                text += "\n" + p.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                pass
    return AUTO_DRAFT_MARK in text or '"status": "auto_draft"' in text


if __name__ == "__main__":
    sys.exit(main())
