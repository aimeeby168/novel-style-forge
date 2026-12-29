#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
manual_forge.py — 武功秘籍内容框架 · 校验与档案卡生成（v1.0 / Skill v3.8）

输入：符合 assets/martial-manual-template.json 的 JSON（可含多部秘籍）。
输出：<out>/martial-manual/manual-map.{json,md,html}、manual-brief.md

不做“自动编造设定”：缺失项按原文/人工卡原样输出；示例数据必须标 canon_status。

用法：
  python -X utf8 deep_dive.py manual build --input "<秘笈 JSON>" --out "<项目>\\deep-dive"
  python -X utf8 deep_dive.py manual build --input "<秘笈 JSON>" --out "<项目>\\deep-dive" --strict
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Dict, List

import capability_discovery as cd

VERSION = "2.0"

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_TEMPLATE = ROOT / "assets" / "martial-manual-template.json"
DEFAULT_EXAMPLE = ROOT / "assets" / "martial-manual-example.json"

CORE_FIELDS = (
    "id", "title", "meta", "faction", "origin", "taxonomy", "requirements",
    "practice", "realm_system", "realms", "moves", "risks", "relations",
    "access", "lineage", "knowledge_state", "versions", "hooks",
)
DAMAGE_FIELDS = ("vs_object", "vs_person", "defense", "mobility", "range", "sustain", "signature")


def load_doc(path: Path | str) -> Dict[str, Any]:
    p = Path(path)
    doc = json.loads(p.read_text(encoding="utf-8"))
    if isinstance(doc, dict) and "manuals" not in doc and doc.get("id"):
        doc = {"schema": "novel-style-forge/martial-manual@1", "version": "1.0", "manuals": [doc]}
    return doc


def _has(v: Any) -> bool:
    if v is None:
        return False
    if isinstance(v, str):
        return bool(v.strip())
    if isinstance(v, (list, dict)):
        return bool(v)
    return True


def validate_doc(doc: Dict[str, Any]) -> Dict[str, Any]:
    errors: List[str] = []
    warnings: List[str] = []
    manuals = doc.get("manuals") or []
    if not isinstance(manuals, list) or not manuals:
        errors.append("manuals 必须是非空数组")
    ids: Dict[str, int] = {}
    titles: Dict[str, int] = {}
    realm_total = moves_total = risks_total = hooks_total = 0
    for m in manuals:
        mtype = str(m.get("type") or m.get("primary_class") or "classic_manual")
        # v3.12：带 facets/payload 的非典籍能力单元按子模板校验，不套完整典籍的 realms/moves 硬门槛
        if mtype != "classic_manual" and (isinstance(m.get("facets"), dict) or isinstance(m.get("payload"), dict)):
            mid = str(m.get("id") or "")
            tag = mid or str(m.get("title") or "?")
            if not re.match(r"^(?:cu|mn)\d{3}$", mid):
                errors.append(f"{tag}：能力单元 id 必须为 cu/mn+3位数字")
            if not str(m.get("title") or "").strip():
                errors.append(f"{tag}：缺 title")
            if mtype not in ("bloodline_power", "artifact_inheritance", "law_dao", "move_set", "technique"):
                errors.append(f"{tag}：未知能力模板 {mtype}")
            ev = m.get("evidence") or []
            if not isinstance(ev, list) or not ev:
                errors.append(f"{tag}：缺 evidence（原文短证）")
            else:
                for e in ev:
                    q = str((e or {}).get("quote") or "")
                    if not q:
                        errors.append(f"{tag}：evidence.quote 为空")
                    elif len(q) > 30:
                        errors.append(f"{tag}：evidence.quote 超过 30 字")
            if not isinstance(m.get("facets"), dict):
                errors.append(f"{tag}：缺 facets 对象")
            else:
                for k in ("carrier", "domain", "structure"):
                    if not _has((m["facets"] or {}).get(k)):
                        errors.append(f"{tag}.facets 缺 {k}")
            if not isinstance(m.get("payload"), dict):
                errors.append(f"{tag}：缺 payload 对象")
            warnings.append(f"{tag}：能力单元模板 {mtype} 采用宽松校验；缺失字段必须写“原文未提及”，不要补造")
            continue
        mid = str(m.get("id") or "")
        tag = mid or str(m.get("title") or "?")
        if not re.match(r"^mn\d{3}$", mid):
            errors.append(f"{tag}：id 必须为 mn+3位数字（如 mn001）")
        if mid in ids:
            errors.append(f"{tag}：id 重复")
        ids[mid] = ids.get(mid, 0) + 1
        title = str(m.get("title") or "").strip()
        if not title:
            errors.append(f"{tag}：缺 title")
        elif title in titles:
            errors.append(f"{tag}：title 重复：{title}")
        titles[title] = titles.get(title, 0) + 1
        for f in CORE_FIELDS:
            if not _has(m.get(f)):
                errors.append(f"{tag}：缺核心字段 {f}")
                continue
            if f in ("meta", "faction", "origin", "taxonomy", "requirements", "practice", "realm_system", "access", "knowledge_state") and not isinstance(m[f], dict):
                errors.append(f"{tag}.{f} 必须是对象")
        meta = m.get("meta") or {}
        for k in ("completeness", "media", "rarity", "canon_status"):
            if not _has(meta.get(k)):
                errors.append(f"{tag}.meta 缺 {k}")
        if not _has((m.get("faction") or {}).get("name")):
            errors.append(f"{tag}.faction 缺 name")
        origin = m.get("origin") or {}
        for k in ("type", "truth"):
            if not _has(origin.get(k)):
                errors.append(f"{tag}.origin 缺 {k}")
        tax = m.get("taxonomy") or {}
        if not _has(tax.get("category")):
            errors.append(f"{tag}.taxonomy 缺 category")
        req = m.get("requirements") or {}
        if not _has(req.get("realm_min")):
            errors.append(f"{tag}.requirements 缺 realm_min")
        practice = m.get("practice") or {}
        if not _has(practice.get("method")):
            errors.append(f"{tag}.practice 缺 method")
        if not isinstance(practice.get("phases"), list) or not practice.get("phases"):
            errors.append(f"{tag}.practice.phases 至少 1 个阶段")
        rs = m.get("realm_system") or {}
        realms = m.get("realms") or []
        if not isinstance(realms, list) or len(realms) < 3:
            errors.append(f"{tag}.realms 至少 3 个境界（才能形成可读的成长梯）")
        if rs.get("count") != len(realms):
            errors.append(f"{tag}.realm_system.count={rs.get('count')} 与 realms 数量 {len(realms)} 不一致")
        levels = [int(r.get("level") or 0) for r in realms] if isinstance(realms, list) else []
        if levels and levels != list(range(1, len(levels) + 1)):
            errors.append(f"{tag}.realms.level 需从 1 连续递增，当前 {levels}")
        for r in realms:
            rt = f"{tag}.境界{r.get('level', '?')}"
            for k in ("name", "external_tier", "internal_cue", "cost", "breakthrough"):
                if not _has(r.get(k)):
                    errors.append(f"{rt} 缺 {k}")
            dmg = r.get("damage") or {}
            for k in DAMAGE_FIELDS:
                if not _has(dmg.get(k)):
                    errors.append(f"{rt}.damage 缺 {k}")
        moves = m.get("moves") or []
        if not isinstance(moves, list) or not moves:
            errors.append(f"{tag}.moves 至少 1 个招式")
        for mv in moves:
            for k in ("name", "realm_required", "effect", "counter", "cost"):
                if not _has(mv.get(k)):
                    errors.append(f"{tag}.招式{mv.get('name', '?')} 缺 {k}")
        risks = m.get("risks") or []
        if not isinstance(risks, list) or not risks:
            errors.append(f"{tag}.risks 至少 1 条代价/反噬")
        for rk in risks:
            for k in ("trigger", "short_term", "long_term", "rescue"):
                if not _has(rk.get(k)):
                    errors.append(f"{tag}.风险缺 {k}")
        rels = m.get("relations") or []
        if not isinstance(rels, list) or not rels:
            errors.append(f"{tag}.relations 至少 1 条克制/互补关系")
        for rel in rels:
            for k in ("target", "type", "condition", "counterplay"):
                if not _has(rel.get(k)):
                    errors.append(f"{tag}.关系{rel.get('target', '?')} 缺 {k}")
        access = m.get("access") or {}
        for k in ("secrecy", "locations", "acquisition", "unlock_conditions"):
            if not _has(access.get(k)):
                errors.append(f"{tag}.access 缺 {k}")
        for loc in access.get("locations") or []:
            for k in ("name", "type", "security"):
                if not _has(loc.get(k)):
                    errors.append(f"{tag}.access.locations 缺 {k}")
        for uc in access.get("unlock_conditions") or []:
            for k in ("type", "condition"):
                if not _has(uc.get(k)):
                    errors.append(f"{tag}.access.unlock_conditions 缺 {k}")
        ks = m.get("knowledge_state") or {}
        for k in ("truth", "public_belief", "protagonist_belief", "enemy_belief"):
            if not _has(ks.get(k)):
                errors.append(f"{tag}.knowledge_state 缺 {k}")
        # 非阻断性警告
        blob = json.dumps(m, ensure_ascii=False)
        if "<" in blob and ">" in blob:
            warnings.append(f"{tag}：仍有尖括号占位符未填写")
        if str(meta.get("completeness") or "").startswith(("残", "缺", "伪")) and not m.get("versions"):
            warnings.append(f"{tag}：残篇/伪本建议补 versions（真本/残篇/伪本差异）")
        if "stats" not in m:
            warnings.append(f"{tag}：缺 stats（power_curve/cost_curve/balance_note），不利于战力通胀审计")
        if not str(meta.get("canon_status") or "").strip():
            warnings.append(f"{tag}：未标 canon_status（原文/人工确认/原创示例）")
        if access.get("secrecy") in ("核心", "禁忌") and not _has(access.get("penalty")):
            warnings.append(f"{tag}：核心/禁忌秘籍建议写 penalty（泄密/外传惩罚）")
        realm_total += len(realms)
        moves_total += len(moves)
        risks_total += len(risks)
        hooks_total += len(m.get("hooks") or [])
    return {
        "manuals": len(manuals),
        "realms": realm_total,
        "moves": moves_total,
        "risks": risks_total,
        "hooks": hooks_total,
        "errors": errors,
        "warnings": warnings,
        "ok": not errors,
    }


def _md(v: Any) -> str:
    return str(v if v is not None else "").replace("|", "｜").replace("\n", " ").strip()


def build_markdown(doc: Dict[str, Any], v: Dict[str, Any]) -> str:
    L: List[str] = []
    L.append(f"# {doc.get('collection_title') or '武功秘籍内容框架'} · 秘籍档案")
    L.append("")
    L.append(f"- 项目：{doc.get('book') or '—'}")
    L.append(f"- 校验：{v['manuals']} 部秘籍 / {v['realms']} 个境界 / {v['moves']} 个招式 / {v['risks']} 条风险 / {v['hooks']} 个钩子；错误 {len(v['errors'])}，警告 {len(v['warnings'])}")
    if doc.get("note"):
        L.append(f"- 说明：{doc['note']}")
    L.append("")
    for m in doc.get("manuals") or []:
        meta = m.get("meta") or {}
        L.append(f"## {m.get('title')}（{m.get('id')}）")
        L.append("")
        L.append(f"> {m.get('tagline') or m.get('subtitle') or ''}")
        L.append("")
        L.append("### 1. 基础档案")
        L.append("")
        L.append(f"- 别名：{'、'.join(m.get('aliases') or []) or '无'}")
        L.append(f"- 定位：{m.get('subtitle') or '—'}")
        L.append(f"- 作者 / 年代 / 题材：{meta.get('author', '—')} / {meta.get('era', '—')} / {meta.get('genre', '—')}")
        L.append(f"- 稀有度 / 完整度 / 载体：{meta.get('rarity', '—')} / {meta.get('completeness', '—')} / {meta.get('media', '—')}")
        L.append(f"- 篇幅 / 阅读难度 / 状态：{meta.get('length', '—')} / {meta.get('reading_difficulty', '—')} / {meta.get('canon_status', '—')}")
        L.append(f"- 所属势力：{(m.get('faction') or {}).get('name', '—')}（{(m.get('faction') or {}).get('relation', '—')}）")
        L.append("")
        L.append("### 2. 来源与真相")
        L.append("")
        origin = m.get("origin") or {}
        L.append(f"- 来源类型：{origin.get('type', '—')}；创法者：{origin.get('creator', '—')}")
        L.append(f"- 来历：{origin.get('event', '—')}")
        L.append(f"- 真相：{origin.get('truth', '—')}")
        L.append(f"- 江湖传言：{origin.get('rumor', '—')}")
        L.append("")
        L.append("### 3. 分类与获取")
        L.append("")
        tax = m.get("taxonomy") or {}
        L.append(f"- 分类：{tax.get('category', '—')} / {tax.get('subcategory', '—')}；标签：{'、'.join(tax.get('tags') or [])}")
        L.append(f"- 五行 / 正邪 / 距离 / 伤害 / 刚柔：{tax.get('element', '—')} / {tax.get('alignment', '—')} / {tax.get('range', '—')} / {tax.get('damage_type', '—')} / {tax.get('hardness', '—')}")
        acc = m.get("access") or {}
        L.append(f"- 保密等级：{acc.get('secrecy', '—')}；门禁：{'；'.join(acc.get('gate_rules') or [])}")
        L.append(f"- 外传惩罚：{acc.get('penalty', '—')}")
        L.append(f"- 存放位置：{'；'.join(str(x.get('name', '')) + '（' + str(x.get('type', '')) + '，' + str(x.get('security', '')) + '）' for x in (acc.get('locations') or []))}")
        L.append(f"- 获取途径：{'、'.join(acc.get('acquisition') or [])}")
        L.append("")
        L.append("| 解锁类型 | 条件 | 硬门槛 | 失败结果 |")
        L.append("|---|---|---|---|")
        for uc in acc.get("unlock_conditions") or []:
            L.append(f"| {_md(uc.get('type'))} | {_md(uc.get('condition'))} | {'是' if uc.get('hard') else '否'} | {_md(uc.get('failure') or '—')} |")
        L.append("")
        L.append("### 4. 修炼条件与限制")
        L.append("")
        req = m.get("requirements") or {}
        L.append(f"- 最低境界：{req.get('realm_min', '—')}；体质：{req.get('constitution', '—')}；年龄窗口：{req.get('age_window', '—')}")
        L.append(f"- 心性 / 资源 / 环境 / 师承：{req.get('qualities', '—')} / {'、'.join(req.get('resources') or [])} / {req.get('environment', '—')} / {req.get('teacher', '—')}")
        L.append(f"- 誓言门规：{'；'.join(req.get('oaths') or []) or '无'}")
        L.append(f"- 硬性限制：{'；'.join(req.get('hard_blocks') or []) or '无'}")
        L.append(f"- 软性限制：{'；'.join(req.get('soft_blocks') or []) or '无'}")
        L.append("")
        L.append("### 5. 修炼方法")
        L.append("")
        pr = m.get("practice") or {}
        L.append(f"- 总法：{pr.get('method', '—')}")
        L.append(f"- 每日功课：{pr.get('daily', '—')}")
        L.append(f"- 替代与代价：{pr.get('substitute', '—')}")
        L.append(f"- 练错纠正：{pr.get('failure_correction', '—')}")
        L.append("")
        L.append("| 阶段 | 时长 | 进境征兆 | 风险 |")
        L.append("|---|---|---|---|")
        for ph in pr.get("phases") or []:
            L.append(f"| {_md(ph.get('stage'))} | {_md(ph.get('duration'))} | {_md('；'.join(ph.get('signs') or []))} | {_md(ph.get('risk'))} |")
        L.append("")
        L.append(f"里程碑：{'；'.join(pr.get('milestones') or [])}")
        L.append("")
        L.append("### 6. 境界 — 杀伤力效果")
        L.append("")
        L.append(f"> 体系：{(m.get('realm_system') or {}).get('name', '—')}；{(m.get('realm_system') or {}).get('mapping_note', '')}")
        L.append("")
        L.append("| 境界 | 通用战力梯 | 对物 | 对人 | 防御 | 身法 | 范围 | 续航 | 代价 | 突破 |")
        L.append("|---|---|---|---|---|---|---|---|---|---|")
        for r in m.get("realms") or []:
            d = r.get("damage") or {}
            L.append(f"| {r.get('level')}. {_md(r.get('name'))} | {_md(r.get('external_tier'))} | {_md(d.get('vs_object'))} | {_md(d.get('vs_person'))} | {_md(d.get('defense'))} | {_md(d.get('mobility'))} | {_md(d.get('range'))} | {_md(d.get('sustain'))} | {_md(r.get('cost'))} | {_md(r.get('breakthrough'))} |")
        L.append("")
        L.append("### 7. 招式")
        L.append("")
        L.append("| 招式 | 所需境界 | 类型 / 起手 / 距离 | 效果 | 画面 | 破解 | 消耗 |")
        L.append("|---|---|---|---|---|---|---|")
        for mv in m.get("moves") or []:
            L.append(f"| {_md(mv.get('name'))} | {_md(mv.get('realm_required'))} | {_md(mv.get('type'))} / {_md(mv.get('windup'))} / {_md(mv.get('range'))} | {_md(mv.get('effect'))} | {_md(mv.get('visible'))} | {_md(mv.get('counter'))} | {_md(mv.get('cost'))} |")
        L.append("")
        L.append("### 8. 风险、代价与反噬")
        L.append("")
        L.append("| 类型 | 触发 | 短期 | 长期 | 严重度 | 救治 | 预防 |")
        L.append("|---|---|---|---|---|---|---|")
        for rk in m.get("risks") or []:
            L.append(f"| {_md(rk.get('type'))} | {_md(rk.get('trigger'))} | {_md(rk.get('short_term'))} | {_md(rk.get('long_term'))} | {_md(rk.get('severity'))} | {_md(rk.get('rescue'))} | {_md(rk.get('prevent'))} |")
        L.append("")
        L.append("### 9. 克制与互补关系")
        L.append("")
        L.append("| 对象 | 类型 | 条件 | 强度 | 反制 |")
        L.append("|---|---|---|---|---|")
        for rel in m.get("relations") or []:
            L.append(f"| {_md(rel.get('target'))} | {_md(rel.get('type'))} | {_md(rel.get('condition'))} | {_md(rel.get('degree'))} | {_md(rel.get('counterplay'))} |")
        L.append("")
        L.append("### 10. 传承、信息差与版本")
        L.append("")
        for ln in m.get("lineage") or []:
            L.append(f"- 第 {ln.get('generation', '?')} 代：{ln.get('person', '—')}（{ln.get('role', '—')}，{ln.get('status', '—')}）")
        ks = m.get("knowledge_state") or {}
        L.append("")
        L.append(f"- 真相：{ks.get('truth', '—')}")
        L.append(f"- 江湖认知：{ks.get('public_belief', '—')}")
        L.append(f"- 主角认知：{ks.get('protagonist_belief', '—')}")
        L.append(f"- 敌方认知：{ks.get('enemy_belief', '—')}")
        L.append("")
        L.append("| 版本 | 差异 | 风险 / 用途 |")
        L.append("|---|---|---|")
        for ver in m.get("versions") or []:
            L.append(f"| {_md(ver.get('name'))} | {_md(ver.get('differences'))} | {_md(ver.get('risk'))} |")
        L.append("")
        L.append("### 11. 剧情钩子")
        L.append("")
        for h in m.get("hooks") or []:
            L.append(f"- {h}")
        L.append("")
        st = m.get("stats") or {}
        if st:
            L.append("### 12. 数值曲线与平衡提示")
            L.append("")
            L.append(f"- 战力曲线：{st.get('power_curve')}")
            L.append(f"- 代价曲线：{st.get('cost_curve')}")
            L.append(f"- 说明：{st.get('balance_note', '—')}")
            L.append("")
    if v.get("warnings"):
        L.append("## ⚠️ 校验警告")
        L.append("")
        for w in v["warnings"]:
            L.append(f"- {w}")
        L.append("")
    L.append("> 边界：本框架用于小说设定与写作拆解；境界杀伤力为虚构示例，不是现实训练/搏击指导。")
    return "\n".join(L) + "\n"


def build_brief(doc: Dict[str, Any], v: Dict[str, Any]) -> str:
    return f"""# 武功秘籍内容框架 · 一页版 Brief

## 是什么

`manual_forge.py` 把一部武功秘籍拆成可校验的 18 个核心字段，核心是 **“境界—杀伤力—代价”三联表** 与 **“招式—破解—消耗”三联表**；任何一门功夫强在哪、贵在哪、怎么破、谁在守、能从哪偷到，都能在一页里查清。

## 怎么用

```powershell
python -X utf8 deep_dive.py manual build --input "<项目>\\deep-dive\\inputs\\martial-manuals.json" --out "<项目>\\deep-dive"
python -X utf8 deep_dive.py manual build --input "<...>" --out "<...>" --strict
```

- 模板：`assets/martial-manual-template.json`（占位符 `<...>` 全部替换）
- 示例：`assets/martial-manual-example.json`（原创示例「玄河九转诀」，可直接浏览产物）
- 产物：`<out>/martial-manual/manual-map.{{json,md,html}}`、`manual-brief.md`

## 18 个核心字段

1. `id`（mn001）/ `title` / `aliases` / `subtitle` / `tagline`
2. `meta`：作者、年代、题材、稀有度、完整度、载体、篇幅、阅读难度、canon_status
3. `faction`：所属势力与关系（对齐 `world-map.json` 的 f 编号）
4. `origin`：来源类型、创法者、来历、真相、传言
5. `taxonomy`：大类、细类、标签、五行、正邪、距离、伤害类型、刚柔
6. `requirements`：境界、体质、年龄窗口、心性、资源、环境、师承、誓言、硬/软限制
7. `practice`：总法、每日功课、阶段表、里程碑、替代材料、纠错
8. `realm_system`：内部境界名、数量、与通用战力梯换算
9. `realms[]`：境界名、通用档位、体内感受、7 项杀伤力、代价、突破、失败
10. `moves[]`：招式名、所需境界、类型、起手、距离、效果、画面、破解、消耗
11. `risks[]`：类型、触发、短期、长期、严重度、救治、预防
12. `relations[]`：对象、克制/被克制/互补/同源冲突、条件、强度、反制
13. `access`：保密等级、门禁、惩罚、存放地、获取途径、解锁条件
14. `lineage[]`：代际、人物、角色（创法/传人/守护/叛徒）、状态
15. `knowledge_state`：真相 / 江湖认知 / 主角认知 / 敌方认知
16. `versions[]`：真本 / 残篇 / 伪本 / 改良本差异与风险
17. `hooks[]`：剧情钩子
18. `stats`：战力曲线、代价曲线、平衡说明

## 校验规则（`--strict` 下错误返回 2）

- 结构错误：id 非 `mn\\d{{3}}`、必填字段为空、`realm_system.count != len(realms)`、`level` 不连续、境界少于 3、`damage` 七项缺一、招式缺破解或消耗、风险缺救治、关系缺反制、解锁条件缺类型/条件。
- 警告不阻断：残留占位符、残篇/伪本无 versions、核心/禁忌无 penalty、缺 stats、canon_status 为空。

## 写作使用顺序

1. 先写 `realms` 的“境界—杀伤力—代价”表，确认战力不膨胀；
2. 再写 `moves`，每招至少有一个“破解”与一个“消耗”；
3. 写 `risks`、`relations`，把强项和代价配对；
4. 写 `access`、`lineage`、`knowledge_state`，制造信息差；
5. 最后写 `hooks`，把残页、伪本、守护者、叛徒串进主线。

> 所有示例、境界杀伤力均为虚构写作设定，不构成现实训练/搏击指导。
"""


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__ · 武功秘籍内容框架</title>
<style>
:root{--paper:#f3ead9;--card:#fffaf0;--ink:#2b2118;--muted:#705d48;--line:#d9c7a8;--gold:#a9782f;--red:#9b3a2f;--green:#3f6b4f;--blue:#2f5f82}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font-family:"Noto Sans SC","Microsoft YaHei",system-ui,sans-serif;line-height:1.65}
.wrap{max-width:1400px;margin:0 auto;padding:16px 16px 56px}
header{background:linear-gradient(135deg,#231a13,#4b3020 55%,#6f4528);color:#fff3df;border-radius:18px;padding:20px 24px;box-shadow:0 10px 26px rgba(60,35,15,.18)}
header h1{margin:0 0 6px;font-size:25px;letter-spacing:.5px}
header p{margin:2px 0;color:#e8d4b6;font-size:13px}
.badge{display:inline-block;padding:2px 9px;border-radius:999px;background:rgba(255,240,215,.14);border:1px solid rgba(255,240,215,.25);font-size:11px;color:#f5e5cb;margin:6px 5px 0 0}
.nav{display:flex;gap:8px;flex-wrap:wrap;margin:13px 0 4px}
.nav a{background:var(--card);border:1px solid var(--line);border-radius:999px;padding:5px 12px;color:var(--ink);text-decoration:none;font-size:13px}
.nav a:hover{border-color:var(--gold)}
.notice{background:#fff4de;border:1px solid #dfc38f;border-left:5px solid var(--gold);border-radius:12px;padding:10px 14px;margin:12px 0;font-size:12.5px;color:#5a4328}
.stats{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:10px;margin:13px 0}
.stat{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:10px 13px}
.stat b{display:block;font-size:22px;color:var(--gold);line-height:1.25}
.stat span{font-size:11.5px;color:var(--muted)}
.layout{display:grid;grid-template-columns:280px minmax(0,1fr);gap:14px;align-items:start}
.side{position:sticky;top:10px}
.panel{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:14px;box-shadow:0 4px 14px rgba(80,50,20,.05);margin-bottom:14px}
.panel h2{font-size:19px;margin:0 0 10px;border-left:4px solid var(--gold);padding-left:9px;color:#4b2f1c}
.panel h3{font-size:14.5px;margin:15px 0 7px;color:#4b2f1c;border-bottom:1px dashed var(--line);padding-bottom:4px}
input[type=search]{width:100%;padding:9px 11px;border:1px solid var(--line);border-radius:10px;background:#fff;font:inherit;font-size:13px;margin-bottom:8px}
.m-item{display:block;width:100%;text-align:left;border:1px solid var(--line);background:#fffdf7;border-radius:10px;padding:8px 10px;cursor:pointer;font:inherit;color:var(--ink);margin-bottom:6px}
.m-item:hover{border-color:var(--gold);background:#fff8e9}
.m-item.active{border-color:#8a4b23;background:#f8e9d1;box-shadow:inset 3px 0 0 #8a4b23}
.m-item small{display:block;color:var(--muted);font-size:11px}
.detail-head{display:flex;gap:9px;align-items:center;flex-wrap:wrap}
.detail-head h2{border:0;padding:0;margin:0;font-size:22px}
.tagrow{display:flex;gap:5px;flex-wrap:wrap;margin:7px 0 10px}
.tag{font-size:11px;padding:2px 8px;border-radius:999px;background:#efe2c8;color:#5d4626}
.tag.red{background:#f6dcd7;color:#8d2f24}.tag.blue{background:#dce8f1;color:#2f5371}.tag.green{background:#dfeee4;color:#315d43}.tag.dark{background:#e5ddd0;color:#3d3428}
.quote{border-left:4px solid var(--gold);background:#fff7e6;border-radius:8px;padding:8px 12px;font-size:13.5px;color:#553d25;margin:6px 0 10px}
.kv{font-size:12.8px;margin:4px 0;color:#4f3a25}.kv b{color:#7a4d25}
.grid2{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
.box{border:1px solid var(--line);border-radius:12px;padding:10px 12px;background:#fffdf7;font-size:12.7px}
.box h4{margin:0 0 5px;font-size:13.5px;color:#4b2f1c}
.box ul{margin:4px 0 0;padding-left:18px}.box li{margin:2px 0}
.box.med{border-left:4px solid var(--blue)}
.box.mar{border-left:4px solid var(--gold)}
.box.red{border-left:4px solid var(--red)}
.box.green{border-left:4px solid var(--green)}
.table-wrap{overflow:auto;border-radius:10px;margin-top:6px}
table{width:100%;border-collapse:collapse;font-size:12.4px;min-width:760px}
th,td{border:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}
th{background:#f1e4cd;color:#4b2f1c;position:sticky;top:0}
tr:nth-child(even) td{background:#fdfaf4}
.curve{display:flex;gap:5px;align-items:flex-end;height:70px;margin:8px 0 4px}
.bar{flex:1;background:linear-gradient(#d5a55a,#8a5a2b);border-radius:5px 5px 0 0;min-height:4px;position:relative}
.bar span{position:absolute;bottom:-19px;left:0;right:0;text-align:center;font-size:10.5px;color:var(--muted)}
.bar b{position:absolute;top:-17px;left:0;right:0;text-align:center;font-size:10.5px;color:#6d4528}
.curve-wrap{padding:18px 0 22px}
.hook{border-left:3px solid var(--gold);padding:4px 0 4px 9px;margin:6px 0;font-size:12.8px;color:#553d25;background:#fff9ed}
.footer{margin:18px 0 0;color:var(--muted);font-size:11.5px;text-align:center}
.warnlist{font-size:12.5px;color:#7b3f1d;background:#fff4de;border:1px solid #dfc38f;border-radius:11px;padding:8px 12px;margin-top:8px}
@media(max-width:960px){.layout{grid-template-columns:1fr}.side{position:static}.grid2{grid-template-columns:1fr}}
@media(max-width:640px){.wrap{padding:10px 10px 44px}.stats{grid-template-columns:repeat(2,1fr)}header h1{font-size:20px}.panel{padding:12px}}
</style>
</head>
<body>
<div class="wrap">
<header>
  <h1>📜 武功秘籍内容框架 · 档案卡</h1>
  <p>境界—杀伤力—代价三联表 · 招式—破解—消耗三联表 · 来源/门禁/传承/版本/信息差/剧情钩子</p>
  <div>
    <span class="badge">18 项核心字段</span>
    <span class="badge">零外部依赖 · 离线可用</span>
    <span class="badge">示例与杀伤力均为虚构设定</span>
  </div>
</header>
<nav class="nav">
  <a href="../index.html">🧭 项目总览</a>
  <a href="../martial/martial-map.html">🥋 武学体系</a>
  <a href="../meridians/meridians-map.html">🫀 人体经脉</a>
  <a href="#detailPanel">📖 秘籍详情</a>
</nav>
<div class="notice">⚠️ <b>先看边界：</b>本页是小说写作设定档案，不是现实武学/医学训练指南。“境界—杀伤力效果”为虚构示例尺度，用于写作对照，不构成任何现实训练、搏击或医疗建议。</div>
<div class="stats" id="stats"></div>

<div class="layout">
  <aside class="side">
    <section class="panel">
      <h2>📚 秘籍目录</h2>
      <input id="q" type="search" placeholder="🔍 搜索秘籍 / 门派 / 标签 / 招式…">
      <div id="manualList"></div>
      <div id="warnBox"></div>
    </section>
  </aside>
  <main>
    <section class="panel" id="detailPanel"></section>
    <section class="panel" id="frameworkNote">
      <h2>🧭 这套框架怎么用</h2>
      <div class="grid2">
        <div class="box green"><h4>写前先填 3 张表</h4><ul><li><b>境界表</b>：每一境的对物/对人/防御/身法/范围/续航 + 代价 + 突破条件。</li><li><b>招式表</b>：每招必须有“破解窗口”和“消耗”，禁无解招式。</li><li><b>关系表</b>：至少 1 个克制、1 个被克制/互补，禁“一招破万法”。</li></ul></div>
        <div class="box med"><h4>强项必须配代价</h4><ul><li>短期代价：气机亏空、畏寒、手抖、冷却。</li><li>长期代价：寒毒、寿元、心性异化、地形依赖。</li><li>代价要能被医者/队友/敌人识别，才能回收成剧情。</li></ul></div>
      </div>
    </section>
  </main>
</div>
<div class="footer">《__TITLE__》· 武功秘籍内容框架 v1.0 · 零外部依赖 · 虚构写作设定</div>
</div>

<script>
const DOC = __DATA__;
const V = __VALIDATION__;
const manuals = DOC.manuals || [];
const byId = Object.fromEntries(manuals.map(m => [m.id, m]));
const state = { selected: manuals.length ? manuals[0].id : null, query: '' };

function esc(s){ return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
function arr(v){ return Array.isArray(v) ? v : []; }
function list(v){ return arr(v).length ? arr(v).join('、') : '原文未提及'; }

function renderStats(){
  document.getElementById('stats').innerHTML = [
    [V.manuals, '秘籍'], [V.realms, '境界'], [V.moves, '招式'], [V.risks, '风险 / 反噬'], [V.hooks, '剧情钩子']
  ].map(x => '<div class="stat"><b>' + esc(x[0]) + '</b><span>' + esc(x[1]) + '</span></div>').join('');
  const errs = arr(V.errors), warns = arr(V.warnings);
  document.getElementById('warnBox').innerHTML = (errs.length || warns.length)
    ? '<div class="warnlist"><b>⚠️ 校验：</b>错误 ' + errs.length + '，警告 ' + warns.length + '<br>' + esc(errs.concat(warns).slice(0, 6).join('；')) + '</div>'
    : '<div class="warnlist" style="background:#eef7ee;border-color:#bcd6bd;color:#315d43"><b>✅ 校验通过：</b>核心字段、境界连续、伤害七项、招式破解与风险救治齐全。</div>';
}

function renderList(){
  const q = state.query.trim().toLowerCase();
  const hit = manuals.filter(m => {
    const s = [m.title, m.id, m.subtitle, (m.meta||{}).completeness, (m.faction||{}).name, list((m.taxonomy||{}).tags), ...arr(m.moves).map(x => x.name)].join(' ').toLowerCase();
    return !q || s.includes(q);
  });
  document.getElementById('manualList').innerHTML = hit.length ? hit.map(m =>
    '<button class="m-item ' + (m.id === state.selected ? 'active' : '') + '" data-id="' + esc(m.id) + '"><b>' + esc(m.title) + '</b> <small>' + esc(m.id) + ' · ' + esc((m.taxonomy||{}).category || '') + ' · ' + esc((m.meta||{}).completeness || '') + '</small></button>'
  ).join('') : '<div style="font-size:12.5px;color:#705d48;padding:8px">没有匹配的秘籍。</div>';
  document.querySelectorAll('#manualList .m-item').forEach(b => b.onclick = () => { state.selected = b.dataset.id; renderList(); renderDetail(); });
}

function realmRows(m){
  return arr(m.realms).map(r => {
    const d = r.damage || {};
    return '<tr><td><b>' + esc(r.level) + '. ' + esc(r.name) + '</b><br><span style="color:#705d48">' + esc(r.external_tier) + '</span></td>' +
      '<td>' + esc(d.vs_object) + '</td><td>' + esc(d.vs_person) + '</td><td>' + esc(d.defense) + '</td>' +
      '<td>' + esc(d.mobility) + '</td><td>' + esc(d.range) + '</td><td>' + esc(d.sustain) + '</td>' +
      '<td>' + esc(r.cost) + '</td><td>' + esc(r.breakthrough) + '<br><span style="color:#8d2f24">失败：' + esc(r.failure || '—') + '</span></td></tr>';
  }).join('');
}
function moveRows(m){
  return arr(m.moves).map(mv => '<tr><td><b>' + esc(mv.name) + '</b></td><td>' + esc(mv.realm_required) + '</td><td>' + esc(mv.type) + '<br>' + esc(mv.windup) + ' · ' + esc(mv.range) + '</td><td>' + esc(mv.effect) + '<br><span style="color:#705d48">画面：' + esc(mv.visible || '—') + '</span></td><td>' + esc(mv.counter) + '</td><td>' + esc(mv.cost) + '</td></tr>').join('');
}
function riskRows(m){
  return arr(m.risks).map(r => '<tr><td><b>' + esc(r.type) + '</b><br>' + esc(r.severity || '') + '</td><td>' + esc(r.trigger) + '</td><td>' + esc(r.short_term) + '</td><td>' + esc(r.long_term) + '</td><td>' + esc(r.rescue) + '</td><td>' + esc(r.prevent || '—') + '</td></tr>').join('');
}
function relRows(m){
  return arr(m.relations).map(r => '<tr><td><b>' + esc(r.target) + '</b></td><td>' + esc(r.type) + '<br>' + esc(r.degree || '') + '</td><td>' + esc(r.condition) + '</td><td>' + esc(r.counterplay) + '</td></tr>').join('');
}
function curve(arrv, label){
  const a = arr(arrv); if (!a.length) return '<div style="font-size:12px;color:#705d48">未提供</div>';
  const mx = Math.max.apply(null, a.map(Number)) || 1;
  return '<div class="curve-wrap"><div class="curve">' + a.map((v, i) => '<div class="bar" style="height:' + Math.max(6, Math.round(Number(v) / mx * 100)) + '%"><b>' + esc(v) + '</b><span>' + (i + 1) + '</span></div>').join('') + '</div><div style="font-size:11px;color:#705d48">' + esc(label) + '</div></div>';
}

function renderDetail(){
  const m = byId[state.selected] || manuals[0];
  const el = document.getElementById('detailPanel');
  if (!m) { el.innerHTML = '<p>暂无秘籍数据。</p>'; return; }
  const meta = m.meta || {}, fac = m.faction || {}, org = m.origin || {}, tax = m.taxonomy || {}, req = m.requirements || {}, pr = m.practice || {}, rs = m.realm_system || {}, acc = m.access || {}, ks = m.knowledge_state || {}, st = m.stats || {};
  const phases = arr(pr.phases).map(p => '<tr><td>' + esc(p.stage) + '</td><td>' + esc(p.duration) + '</td><td>' + esc(list(p.signs)) + '</td><td>' + esc(p.risk) + '</td></tr>').join('');
  const unlocks = arr(acc.unlock_conditions).map(u => '<tr><td>' + esc(u.type) + '</td><td>' + esc(u.condition) + '</td><td>' + (u.hard ? '是' : '否') + '</td><td>' + esc(u.failure || '—') + '</td></tr>').join('');
  const locs = arr(acc.locations).map(l => '<li><b>' + esc(l.name) + '</b>（' + esc(l.type) + '）：' + esc(l.security) + '</li>').join('');
  const lineage = arr(m.lineage).map(l => '<li>第 ' + esc(l.generation) + ' 代 · <b>' + esc(l.person) + '</b>（' + esc(l.role) + '，' + esc(l.status) + '）</li>').join('');
  const versions = arr(m.versions).map(v => '<tr><td><b>' + esc(v.name) + '</b></td><td>' + esc(v.differences) + '</td><td>' + esc(v.risk) + '</td></tr>').join('');
  el.innerHTML =
    '<div class="detail-head"><h2>' + esc(m.title) + '</h2><span class="tag dark">' + esc(m.id) + '</span></div>' +
    '<div class="quote">「' + esc(m.tagline || m.subtitle || '') + '」</div>' +
    '<div class="tagrow"><span class="tag">' + esc(tax.category) + ' / ' + esc(tax.subcategory) + '</span><span class="tag green">' + esc(meta.rarity) + '</span><span class="tag blue">' + esc(meta.completeness) + '</span><span class="tag">' + esc(meta.media) + '</span><span class="tag dark">' + esc(meta.canon_status) + '</span></div>' +
    '<div class="kv"><b>所属势力：</b>' + esc(fac.name) + '（' + esc(fac.relation) + '）　<b>作者：</b>' + esc(meta.author) + '　<b>年代：</b>' + esc(meta.era) + '</div>' +
    '<div class="kv"><b>五行/属性：</b>' + esc(tax.element) + '　<b>正邪：</b>' + esc(tax.alignment) + '　<b>范围：</b>' + esc(tax.range) + '　<b>伤害：</b>' + esc(tax.damage_type) + '　<b>刚柔：</b>' + esc(tax.hardness) + '</div>' +

    '<h3>1. 来源与真相</h3><div class="grid2"><div class="box"><h4>来历（' + esc(org.type) + '）</h4><p>' + esc(org.event || '—') + '</p><p style="color:#705d48">创法者：' + esc(org.creator || '—') + '</p></div><div class="box med"><h4>真相 vs 传言</h4><p><b>真相：</b>' + esc(org.truth || '—') + '</p><p><b>江湖传言：</b>' + esc(org.rumor || '—') + '</p></div></div>' +

    '<h3>2. 修炼条件与限制</h3><div class="grid2"><div class="box green"><h4>基本条件</h4><ul><li><b>最低境界：</b>' + esc(req.realm_min) + '</li><li><b>体质：</b>' + esc(req.constitution) + '</li><li><b>年龄窗口：</b>' + esc(req.age_window) + '</li><li><b>心性：</b>' + esc(req.qualities) + '</li><li><b>资源：</b>' + esc(list(req.resources)) + '</li><li><b>环境：</b>' + esc(req.environment) + '</li><li><b>师承：</b>' + esc(req.teacher) + '</li></ul></div><div class="box red"><h4>门槛与禁忌</h4><ul><li><b>硬性限制：</b>' + esc(list(req.hard_blocks)) + '</li><li><b>软性限制：</b>' + esc(list(req.soft_blocks)) + '</li><li><b>誓言门规：</b>' + esc(list(req.oaths)) + '</li></ul></div></div>' +

    '<h3>3. 修炼方法</h3><div class="box"><p><b>总法：</b>' + esc(pr.method) + '</p><p><b>每日功课：</b>' + esc(pr.daily || '—') + '</p><p><b>替代与代价：</b>' + esc(pr.substitute || '—') + '</p><p><b>练错纠正：</b>' + esc(pr.failure_correction || '—') + '</p></div>' +
    '<div class="table-wrap"><table><thead><tr><th>阶段</th><th>时长</th><th>进境征兆</th><th>风险</th></tr></thead><tbody>' + phases + '</tbody></table></div>' +
    '<div class="kv"><b>里程碑：</b>' + esc(list(pr.milestones)) + '</div>' +

    '<h3>4. 境界 — 杀伤力效果表（虚构示例尺度）</h3>' +
    '<div class="kv" style="color:#705d48">体系：' + esc(rs.name) + '；' + esc(rs.mapping_note || '') + '</div>' +
    '<div class="table-wrap"><table><thead><tr><th>境界 / 通用梯</th><th>对物</th><th>对人</th><th>防御</th><th>身法</th><th>范围</th><th>续航</th><th>代价</th><th>突破 / 失败</th></tr></thead><tbody>' + realmRows(m) + '</tbody></table></div>' +

    '<h3>5. 招式 — 破解 — 消耗</h3><div class="table-wrap"><table><thead><tr><th>招式</th><th>所需境界</th><th>类型 / 起手 / 距离</th><th>效果 / 画面</th><th>破解</th><th>消耗</th></tr></thead><tbody>' + moveRows(m) + '</tbody></table></div>' +

    '<h3>6. 风险、代价与反噬</h3><div class="table-wrap"><table><thead><tr><th>类型</th><th>触发</th><th>短期</th><th>长期</th><th>救治</th><th>预防</th></tr></thead><tbody>' + riskRows(m) + '</tbody></table></div>' +

    '<h3>7. 克制与互补关系</h3><div class="table-wrap"><table><thead><tr><th>对象</th><th>类型</th><th>条件</th><th>反制</th></tr></thead><tbody>' + relRows(m) + '</tbody></table></div>' +

    '<h3>8. 门禁、存放与获取</h3><div class="grid2"><div class="box"><h4>保密等级：' + esc(acc.secrecy) + '</h4><ul><li><b>门禁：</b>' + esc(list(acc.gate_rules)) + '</li><li><b>外传惩罚：</b>' + esc(acc.penalty || '—') + '</li><li><b>获取途径：</b>' + esc(list(acc.acquisition)) + '</li></ul><p><b>存放位置：</b></p><ul>' + locs + '</ul></div><div class="box med"><h4>解锁条件</h4><div class="table-wrap"><table style="min-width:0"><thead><tr><th>类型</th><th>条件</th><th>硬门槛</th><th>失败</th></tr></thead><tbody>' + unlocks + '</tbody></table></div></div></div>' +

    '<h3>9. 传承与信息差</h3><div class="grid2"><div class="box"><h4>传承谱系</h4><ul>' + lineage + '</ul></div><div class="box mar"><h4>四方认知</h4><ul><li><b>真相：</b>' + esc(ks.truth) + '</li><li><b>江湖认知：</b>' + esc(ks.public_belief) + '</li><li><b>主角认知：</b>' + esc(ks.protagonist_belief) + '</li><li><b>敌方认知：</b>' + esc(ks.enemy_belief) + '</li></ul></div></div>' +
    '<div class="table-wrap"><table><thead><tr><th>版本</th><th>差异</th><th>风险 / 用途</th></tr></thead><tbody>' + versions + '</tbody></table></div>' +

    '<h3>10. 剧情钩子</h3>' + arr(m.hooks).map(h => '<div class="hook">' + esc(h) + '</div>').join('') +

    '<h3>11. 数值曲线与平衡提示</h3><div class="grid2"><div class="box"><h4>战力曲线</h4>' + curve(st.power_curve, '每一境相对战力（示例）') + '</div><div class="box"><h4>代价曲线</h4>' + curve(st.cost_curve, '每一境相对代价（示例）') + '</div></div>' +
    (st.balance_note ? '<div class="kv" style="margin-top:8px"><b>平衡说明：</b>' + esc(st.balance_note) + '</div>' : '');
}

function init(){
  renderStats(); renderList(); renderDetail();
  document.getElementById('q').oninput = e => { state.query = e.target.value; renderList(); };
}
init();
</script>
</body>
</html>
"""


def build_html(doc: Dict[str, Any], v: Dict[str, Any], title: str) -> str:
    blob = json.dumps(doc, ensure_ascii=False).replace("</", "<\\/")
    val = json.dumps(v, ensure_ascii=False).replace("</", "<\\/")
    h = HTML_TEMPLATE
    h = h.replace("__DATA__", blob).replace("__VALIDATION__", val)
    h = h.replace("__TITLE__", title.replace("<", "&lt;").replace(">", "&gt;"))
    return h


def cmd_manual(args: Any) -> int:
    if getattr(args, "from_scan", ""):
        sp = Path(args.from_scan).expanduser()
        if not sp.is_file():
            print(f"扫描结果不存在：{sp}")
            return 2
        data = json.loads(sp.read_text(encoding="utf-8-sig"))
        units = data.get("units") or data.get("manuals") or []
        errors: List[str] = []
        for u in units:
            uid = str(u.get("id") or "?")
            for k in ("id", "title", "type", "facets", "evidence"):
                if not _has(u.get(k)):
                    errors.append(f"{uid}：缺 {k}")
            ev = u.get("evidence") or []
            if isinstance(ev, list):
                for e in ev:
                    q = str((e or {}).get("quote") or "")
                    if len(q) > 30:
                        errors.append(f"{uid}：quote 超过 30 字")
            if u.get("type") and u.get("type") not in ("classic_manual", "bloodline_power", "artifact_inheritance", "law_dao", "move_set", "technique"):
                errors.append(f"{uid}：未知 type {u.get('type')}")
            if getattr(args, "type", "") and u.get("type") != args.type:
                pass
        out_root = Path(args.out).expanduser()
        mdir = out_root if out_root.name == "martial-manual" else out_root / "martial-manual"
        mdir.mkdir(parents=True, exist_ok=True)
        result = {"schema_version": "3.0", "validated_at": __import__("style_forge").now_bj(),
                  "units": len([u for u in units if not getattr(args, "type", "") or u.get("type") == args.type]),
                  "type_filter": getattr(args, "type", "") or "", "errors": errors, "warnings": [
                      "能力单元扫描/构建产物为原文线索；缺失字段必须写“原文未提及”"]}
        (mdir / "manual-capability-build.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"能力单元校验：{result['units']} 个｜错误 {len(errors)}")
        print("提示：--from-scan 只做能力单元校验（生成 manual-capability-build.json）；武功秘籍内容框架页 manual-map.html 需用 manual build --input <秘籍 JSON> 构建。")
        for e in errors:
            print("  - " + e)
        if args.strict and errors:
            return 2
        return 0
    if not args.input:
        print("错误：请提供 --input <秘籍 JSON>，或使用 --from-scan <manual-units.json>。")
        return 2
    inp = Path(args.input).expanduser()
    if not inp.is_file():
        print(f"输入文件不存在：{inp}")
        return 2
    doc = load_doc(inp)
    v = validate_doc(doc)
    out_root = Path(args.out).expanduser()
    out_dir = out_root / "martial-manual"
    out_dir.mkdir(parents=True, exist_ok=True)
    title = args.name or doc.get("book") or "小说拆解"
    (out_dir / "manual-map.html").write_text(build_html(doc, v, title), encoding="utf-8")
    (out_dir / "manual-map.md").write_text(build_markdown(doc, v), encoding="utf-8")
    (out_dir / "manual-brief.md").write_text(build_brief(doc, v), encoding="utf-8")
    payload = {"meta": {"tool": "manual_forge.py", "version": VERSION, "title": title, "validation": v}, "data": doc}
    (out_dir / "manual-map.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"秘籍档案已生成：{out_dir}")
    print(f"秘籍 {v['manuals']} 部｜境界 {v['realms']} 个｜招式 {v['moves']} 个｜错误 {len(v['errors'])}｜警告 {len(v['warnings'])}")
    if v["errors"]:
        print("校验错误：")
        for e in v["errors"]:
            print("  - " + e)
    if v["warnings"]:
        print("校验警告：")
        for w in v["warnings"]:
            print("  - " + w)
    if args.strict and not v["ok"]:
        return 2
    return 0


def add_manual_subparser(pm: Any) -> None:
    psub = pm.add_subparsers(dest="manual_command", required=True)
    pb = psub.add_parser("build", help="校验秘籍/能力单元 JSON 并生成档案卡；或 --from-scan 校验扫描结果")
    pb.add_argument("--input", default="", help="秘籍 JSON 文件（模板 assets/martial-manual-template.json）")
    pb.add_argument("--from-scan", default="", help="读取 manual scan 输出的 manual-units.json 做校验")
    pb.add_argument("--type", default="", help="按能力模板过滤：classic_manual/bloodline_power/artifact_inheritance/law_dao/move_set/technique")
    pb.add_argument("--out", required=True, help="deep-dive 输出目录；产物写到 <out>/martial-manual/")
    pb.add_argument("--name", default="", help="书名/项目名（用于标题）")
    pb.add_argument("--strict", action="store_true", help="有校验错误返回退出码 2")
    pb.set_defaults(func=cmd_manual)

    ps = psub.add_parser("scan", aliases=["classify"], help="发现并归类能力单元（Capability Unit）：能力候选、路由、证据与缺口")
    ps.add_argument("source", help="对标文件或目录")
    ps.add_argument("--book-map", required=True, help="book_scan.py 生成的 book-map.json")
    ps.add_argument("--out", required=True, help="deep-dive 输出目录")
    ps.add_argument("--names", default="", help="手动追加/指定能力名（逗号分隔）")
    ps.add_argument("--genre", default="", help="题材包（如 xianxia/urban/wuxia）")
    ps.add_argument("--max-candidates", type=int, default=45)
    ps.set_defaults(func=cd.run_scan)

    pq = psub.add_parser("query", help="按角色/章节查询已获得或可用能力单元")
    pq.add_argument("dir", help="deep-dive 输出目录")
    pq.add_argument("--character", default="", help="角色名")
    pq.add_argument("--chapter", type=int, default=None)
    pq.add_argument("--json", action="store_true")
    pq.set_defaults(func=cd.run_query)

    pc = psub.add_parser("check", help="检查试稿中的能力获得章节/代价线索")
    pc.add_argument("dir", help="deep-dive 输出目录")
    pc.add_argument("--draft", required=True, help="试稿 txt/md")
    pc.add_argument("--chapter", type=int, default=None)
    pc.add_argument("--strict", action="store_true")
    pc.add_argument("--json", action="store_true")
    pc.set_defaults(func=cd.run_check)


def dispatch_manual(args: Any) -> int:
    return int(args.func(args) or 0)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(prog="manual_forge", description="武功秘籍内容框架：校验与档案卡生成")
    sp = ap.add_subparsers(dest="cmd", required=True)
    pm = sp.add_parser("manual", help="武功秘籍内容框架")
    add_manual_subparser(pm)
    a = ap.parse_args()
    raise SystemExit(a.func(a))