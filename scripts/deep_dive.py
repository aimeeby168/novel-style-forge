#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
deep_dive.py — 分层抽样深拆 + 全书专题取证 + 章节卡聚合（L1/L2）

三个子命令：
  prepare    读取 book_scan.py 的 book-map.json，分层选 30–50 章，生成抽样计划、章节输入、深拆卡模板与提示词
  themes     对全书做 12 个专题检索取证（亲情/爱情/金钱/权力/打脸/暴力/医术/死亡/乡村/修炼/面子/幽默）
  aggregate  读取 cards/*.json，校验完整性，汇总作者画像候选、可学习手法、禁止搬运清单与 HTML 报告
  enemies    敌方/对手系统：scan / prepare / aggregate / iq
  tags       番茄标签画像：scan 自动识别频道/主分类/阅读标签/内容标签候选与 form-fit 表单收敛
  knowledge  知识领域拆解：scan 生成知识分布图、补课清单与知识→剧情用法清单
  opening    前 N 章黄金开篇深拆：scan 生成钩子链、回报节奏、共情、信息控制、风险与迁移配方
  characters 全书角色图谱：scan 生成全量角色名录、年龄/技能/行为智商/时间线/关系/风险
  performance 角色场景表现矩阵：scan 自动候选场景/合并人工卡，query 写前查询，check 写后检查
  plot       剧情结构与伏笔账本：scan 剧情弧/转折/章节事件/伏笔埋设与回收，query 查询，check 写前检查
  timeline   全局时间线与世界历史：scan 主线阶段/关键节点/演进关系/世界历史年表，query 查询，check 写前检查
  human-texture 人情味拆解：scan L0/L1/L2 手法/场景/反例、25格采样、L2 自动添加、跨书晋升提议
  spec       七参数规格卡：build 断言+证据+数据，verify 300 字逐行验货
  coach      仿写陪练三阶段：init / review（通过/需修改/打回重写） / status
  policy     为 deep-dive 全部 HTML/MD 报告注入“学与不学 + 版权红线”
  project    按小说名创建统一拆解项目文件夹（book-map/deep-dive 全放其下）与导航自检
  meridians  人体经脉医武双轨 3D 交互图谱：20 经 / 362 经穴口径 / 要穴 / 脏腑 / 来源校验
manual     武功秘籍内容框架：18 项核心字段 / 境界—杀伤力—代价 / 招式—破解—消耗校验
style-gap  换风格诊断卡：目标风格 vs 旧作，五层 12 项量化对照、三分法、主攻 1–2 层与硬指标
narrator-profile 叙述者态度 14 维规格卡：自动候选 + 人工勾选 + 组合禁忌 + 旧作对照
deep-coding 四级粒度作业台：tier 3/10/30/full 抽样、6 章型、H1–H8 钩子、场景六问、L4 精算与反证门禁
imitation 拆解→仿写桥接包：写前约束卡/章节施工模板/换风格动刀清单，写后按试稿验货

用法：
  python -X utf8 deep_dive.py prepare "<对标文件或目录>" --book-map "<book-map.json>" --out "<deep-dive目录>" --count 40
  python -X utf8 deep_dive.py themes "<对标文件或目录>" --out "<deep-dive目录>" --per-theme 6
  python -X utf8 deep_dive.py aggregate "<deep-dive目录>" --strict
"""
from __future__ import annotations

import argparse
import html
import json
import math
import os
import random
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

# 环境守卫：3.9/3.10 会在导入期语法报错，先给一句人话再退出。
if sys.version_info < (3, 11):
    sys.stderr.write(
        "[FAIL] 环境要求不满足：需要 Python 3.11 及以上，当前为 %d.%d.%d。\n"
        "       本项目使用 3.11+ 语法，3.9/3.10 会直接语法报错；请升级 Python 后重试（详见 README「环境要求」）。\n"
        % (sys.version_info.major, sys.version_info.minor, sys.version_info.micro)
    )
    raise SystemExit(1)

import style_forge as sf
import book_scan as bs
import enemy_audit as ea
import tag_profile as tp
import knowledge_map as km
import opening_audit as oa
import character_atlas as ca
import craft_audit as cf
import world_atlas as wa
import system_atlas as sy
import martial_atlas as ma
import performance_atlas as pf
import plot_atlas as plota
import timeline_atlas as tla
import human_texture as htx
import economy_atlas as econ
import combat_atlas as cba
import style_spec as sspec
import health_report as hr
import coach as coachm
import report_policy as rpol
import entity_index as ei
import project_space as proj
import meridian_atlas as mer
import manual_forge as manf
import arts_atlas as arts
import identity_atlas as ida
import config_loader as cfg
import run_ledger as rl
import text_structure as ts
import book_profile as bprof
import evolve as evm
import auto_confirm as ac

CARD_REQUIRED = (
    "chapter_no", "title", "scene_beats", "conflict_source", "emotion_handling",
    "ending", "author_attitude", "learnable_techniques", "do_not_copy",
)

_THEME_ASSET = cfg.load_asset("theme-taxonomy.json", {}) or {}
DEFAULT_THEMES: List[Dict[str, Any]] = list(_THEME_ASSET.get("themes") or [])
THEME_PACK_KEYWORDS: Dict[str, List[str]] = dict(_THEME_ASSET.get("pack_keywords") or {})


def select_themes(profile: Optional[Dict[str, Any]] = None, tags_text: str = "") -> List[Dict[str, Any]]:
    """按单书 book-profile / 标签文本自动启用 general 主题与命中的题材包。"""
    profile = profile or {}
    raw_cands = profile.get("theme_candidates") or []
    theme_text = " ".join(
        str(x.get("name") or x.get("label") or "") if isinstance(x, dict) else str(x)
        for x in raw_cands
        if not isinstance(x, dict) or (x.get("name") or x.get("label"))
    )
    blob = " ".join([tags_text or "", str(profile.get("genre") or ""), theme_text])
    active_packs = {pack for pack, kws in THEME_PACK_KEYWORDS.items() if any(k in blob for k in kws)}
    out = []
    for t in DEFAULT_THEMES:
        pack = t.get("pack")
        if t.get("scope") == "genre_pack" and pack and pack not in active_packs:
            continue
        out.append(t)
    return out or DEFAULT_THEMES


CARD_TEMPLATE: Dict[str, Any] = {
    "chapter_no": 0,
    "title": "",
    "stratum": "phase|outlier|random",
    "reader_experience": "读者读完这一章最直接的感受（1–2 句）",
    "scene_beats": [
        {"beat": 1, "goal": "谁想要什么", "obstacle": "阻碍", "turn": "转折", "cost": "代价", "exit": "怎么退场"}
    ],
    "conflict_source": ["利益", "人情", "面子", "亲情", "权力", "误会"],
    "character_choices": [
        {"role": "角色", "choice": "关键选择", "why_fits": "为什么符合其信念/创伤/防御", "credibility": "high|mid|low"}
    ],
    "emotion_handling": {
        "trigger": "情绪触发事件",
        "shown_through": ["动作", "物件", "停顿", "对白"],
        "told_directly": False,
        "evidence": "原文证据（不超过 30 字）"
    },
    "information_release": {"reader_new": "读者新知道什么", "character_new": "角色新知道什么", "withheld": "作者故意扣住什么"},
    "ending": {"type": "对白|动作|新麻烦|反转|悬念|其他", "evidence": "章末证据（不超过 30 字）"},
    "author_attitude": {
        "kindness": "作者对善意的态度",
        "power": "作者对权力/压迫的态度",
        "money": "作者对金钱/利益的态度",
        "betrayal": "作者对背叛的态度",
        "poor_rich": "作者对穷/富的态度",
        "keywords": ["克制", "护短", "算账"],
        "note": "不超过 80 字"
    },
    "humor_satire": "幽默/讽刺怎么写（没有就写“无明显幽默”）",
    "visual_motifs": ["手", "门", "药"],
    "learnable_techniques": ["可学习的手法 1", "可学习的手法 2"],
    "do_not_copy": ["独特句子/比喻/桥段（只记录位置和为什么不能搬，不要整段抄）"],
    "evidence_quotes": [{"quote": "不超过 30 字", "why": "它证明了什么"}],
    "scores": {"pacing": 4, "dialogue": 4, "emotion_restraint": 4}
}


def safe_console(text: str = "") -> None:
    try:
        print(text)
    except UnicodeEncodeError:
        enc = getattr(sys.stdout, "encoding", None) or "utf-8"
        print(text.encode("utf-8", errors="replace").decode(enc, errors="replace"))


def safe_name(name: str) -> str:
    s = re.sub(r'[\\/:*?"<>|\r\n\t]+', "_", name).strip(" ._")
    return s[:36] or "未命名"


def load_json_file(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------------------------------------------------------------------------
# prepare
# ---------------------------------------------------------------------------

def phase_index(pos: int, total: int, n_phases: int = 5) -> int:
    if total <= 0:
        return 0
    return min(n_phases - 1, int(pos * n_phases / total))


def select_chapters(rows: Sequence[Dict[str, Any]], count: int, seed: int, outlier_groups: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    total = len(rows)
    count = max(1, min(count, total))
    by_no = {int(r["chapter_no"]): r for r in rows}
    pos_of = {int(r["chapter_no"]): i for i, r in enumerate(rows)}
    selected: Dict[int, Dict[str, Any]] = {}

    def add(no: int, reason: str, stratum: str, priority: int) -> None:
        no = int(no)
        if no not in by_no:
            return
        item = selected.setdefault(no, {
            "chapter_no": no, "title": by_no[no]["title"],
            "phase": phase_index(pos_of[no], total) + 1,
            "reasons": [], "strata": [], "priority": 0,
        })
        if reason not in item["reasons"]:
            item["reasons"].append(reason)
        if stratum not in item["strata"]:
            item["strata"].append(stratum)
        item["priority"] = max(item["priority"], priority)

    # 1) 阶段边界：每段首/中/尾 3 章（priority 5，保证阶段覆盖）
    n_phases = min(5, total)
    for ph in range(n_phases):
        a = int(ph * total / n_phases)
        b = int((ph + 1) * total / n_phases) - 1
        if b < a:
            continue
        pts = sorted(set([a, (a + b) // 2, b]))
        for idx in pts:
            r = rows[idx]
            add(r["chapter_no"], f"阶段{ph + 1}边界样本（第{r['chapter_no']}章）", "phase", 5)

    # 2) book_scan 的异常章节：每组前 2 个
    for group in outlier_groups:
        for c in (group.get("chapters") or [])[:2]:
            add(c.get("chapter_no"), f"{group.get('label')}（{c.get('value_text')}）", "outlier", 4)

    # 3) 额外异常：对白/套路/情绪/句长/章长 的极端，防止 book-map 缺少 outliers
    specs = [
        ("对白占比最高", "dialogue_ratio", True, 3, "对白"),
        ("对白占比最低", "dialogue_ratio", False, 2, "对白"),
        ("套路密度最高", "cliche_per_1000", True, 3, "套路"),
        ("情绪标签密度最高", "emotion_label_per_1000", True, 2, "情绪标签"),
        ("章长最长", "chars", True, 2, "章长"),
        ("章长最短", "chars", False, 2, "章长"),
    ]
    for label, key, desc, k, tag in specs:
        ranked = sorted(rows, key=lambda r: float(r.get(key, 0) or 0), reverse=desc)[:k]
        for r in ranked:
            v = float(r.get(key, 0) or 0)
            add(r["chapter_no"], f"{label}（{v:g}）", "outlier", 4)

    # 4) 随机基线
    rng = random.Random(seed)
    n_random = min(total, max(5, count // 6))
    for r in rng.sample(list(rows), n_random):
        add(r["chapter_no"], "随机基线（避免只挑好章/异常章）", "random", 1)

    # 5) 不够 count 时随机补足
    if len(selected) < count:
        pool = [r for r in rows if int(r["chapter_no"]) not in selected]
        rng.shuffle(pool)
        for r in pool[: count - len(selected)]:
            add(r["chapter_no"], "随机补足", "random", 1)

    # 6) 超出 count 时按优先级裁剪；阶段边界(5)保留
    items = sorted(selected.values(), key=lambda x: (-x["priority"], x["chapter_no"]))
    items = items[:count]
    items.sort(key=lambda x: x["chapter_no"])
    return items


def cmd_prepare(args: argparse.Namespace) -> int:
    source = [args.source]
    book_map_path = Path(args.book_map).expanduser().resolve()
    if not book_map_path.exists():
        safe_console(f"错误：找不到 book-map.json: {book_map_path}")
        return 1
    bm = load_json_file(book_map_path)
    rows = bm.get("chapters") if isinstance(bm, dict) else None
    if not isinstance(rows, list) or not rows:
        safe_console("错误：book-map.json 中没有 chapters 指标；请先运行 book_scan.py scan")
        return 1
    selected = select_chapters(rows, args.count, args.seed, bm.get("outliers") or [])
    _files, chapters = bs.load_book(source)
    chapter_map = {int(c["chapter_no"]): c for c in chapters}
    out = Path(args.out).expanduser().resolve()
    for sub in ("plan", "inputs", "cards", "themes"):
        (out / sub).mkdir(parents=True, exist_ok=True)

    write_json(out / "plan" / "selected.json", {
        "schema_version": "1.0",
        "generated_at": sf.now_bj(),
        "source": str(Path(args.source).expanduser().resolve()),
        "book_map": str(book_map_path),
        "count": len(selected),
        "seed": args.seed,
        "selected": selected,
    })
    write_json(out / "plan" / "chapter-card.template.json", CARD_TEMPLATE)

    missing_text = []
    for item in selected:
        c = chapter_map.get(int(item["chapter_no"]))
        if not c:
            missing_text.append(item["chapter_no"])
            continue
        fname = f"第{item['chapter_no']:04d}章-{safe_name(item['title'])}.txt"
        header = (
            f"【深拆样本】第 {item['chapter_no']} 章 · {item['title']}\n"
            f"选取原因：{'；'.join(item['reasons'])}\n"
            f"分层：{'/'.join(item['strata'])} | 阶段：{item['phase']}\n"
            "说明：只做分析，不要复制原句、比喻和桥段；证据引用不超过 30 字。\n"
            "--- 正文 ---\n"
        )
        (out / "inputs" / fname).write_text(header + c["text"], encoding="utf-8")

    # 分层计划
    strata_count = Counter(x for item in selected for x in item["strata"])
    lines = [
        f"# 分层抽样深拆计划 · {bm.get('label', '')}",
        "",
        f"- 生成时间：{sf.now_bj()}",
        f"- 全书章节：{len(rows)}；抽样章节：{len(selected)}；随机种子：{args.seed}",
        f"- 分层分布：{', '.join(f'{k} {v}' for k, v in strata_count.items())}",
        f"- 章节输入：`inputs/`；章节卡输出：`cards/第NNNN章.json`；模板：`plan/chapter-card.template.json`",
        "",
        "## 抽样方法",
        "",
        "1. 阶段边界：全书按顺序等分 5 段，每段首/中/尾各取 1 章；",
        "2. 异常章节：最长/最短/对白最高最低/套路最高/情绪标签最高/句长最值等；",
        "3. 随机基线：固定种子随机抽若干章，避免只挑好章造成偏差；",
        "4. 一张卡只对应一章，不写读后感长文；所有结论必须带正文证据。",
        "",
        "## 抽样章节",
        "",
        "| 章节 | 标题 | 阶段 | 分层 | 选取原因 | 输入文件 |",
        "|---|---|---:|---|---|---|",
    ]
    for item in selected:
        fname = f"第{item['chapter_no']:04d}章-{safe_name(item['title'])}.txt"
        lines.append(
            f"| 第{item['chapter_no']}章 | {item['title'].replace('|', '/')} | {item['phase']} | {'/'.join(item['strata'])} | "
            f"{'；'.join(item['reasons']).replace('|', '/')} | `inputs/{fname}` |"
        )
    if missing_text:
        lines += ["", f"> 注意：以下章节在源文件中未找到正文：{missing_text}"]
    lines += [
        "",
        "## 批次建议",
        "",
        "每批处理 8–12 章；每章读 `inputs/` 中对应文本，输出一个 `cards/第NNNN章.json`，不要在一次回复里塞完全部章节。",
        "",
        "| 批次 | 章节 |",
        "|---|---|",
    ]
    batch_size = 10
    for i in range(0, len(selected), batch_size):
        chunk = selected[i:i + batch_size]
        lines.append(f"| 第{i // batch_size + 1}批 | {', '.join('第%d章' % x['chapter_no'] for x in chunk)} |")
    lines += [
        "",
        "全部卡片写完后运行：",
        "",
        "```powershell",
        f'python -X utf8 "<skill_dir>\\scripts\\deep_dive.py" aggregate "{out}" --strict',
        "```",
        "",
        "## 深拆规则",
        "",
        "- 只分析，不改写，不续写；不要复制整段原文。",
        "- `evidence_quotes` 每条 ≤30 字，并说明它证明了什么；`do_not_copy` 记位置和原因，不抄长段。",
        "- 如果一章读不出某字段，填 `null` 或空数组并说明，不要编造。",
        "- 先完成分层抽样卡片，再用 `themes` 的全书专题证据做交叉验证；两者冲突时以原文为准。",
        "",
    ]
    (out / "plan" / "deep-dive-plan.md").write_text("\n".join(lines), encoding="utf-8")

    prompt = f"""# 单章深拆提示词（复制给模型/自己执行）

你是小说文风分析编辑。请只读下面这一章，把它拆成一张 JSON 卡（字段严格按 `plan/chapter-card.template.json`）：

- 章节：第 {{{{chapter_no}}}} 章《{{{{title}}}}》
- 原文：见 `inputs/` 对应文件

硬规则：
1. 只分析，不改写、不续写、不评价作者现实人格。
2. 所有判断必须能落到原文动作、对白或物件；引用证据 ≤30 字。
3. `do_not_copy` 只写“不能搬什么、为什么”，不要整段抄原文。
4. 不把单章偶然当全书规律；不确定就写 `null` 或“待确认”。
5. 输出一个合法 JSON 文件，保存为 `cards/第{{{{chapter_no:04d}}}}章.json`。

字段：
{json.dumps(CARD_TEMPLATE, ensure_ascii=False, indent=2)}
"""
    (out / "plan" / "prompt-deep-dive.md").write_text(prompt, encoding="utf-8")

    safe_console(f"[OK] 分层抽样计划已生成：{out}")
    safe_console(f"抽样 {len(selected)}/{len(rows)} 章；输入 {len(list((out / 'inputs').glob('*.txt')))} 个；批次 {(len(selected) + batch_size - 1) // batch_size} 批")
    safe_console(f"看 plan/deep-dive-plan.md 与 plan/prompt-deep-dive.md；写卡到 cards/")
    return 0


# ---------------------------------------------------------------------------
# themes
# ---------------------------------------------------------------------------

def _compile_theme(theme: Dict[str, Any]) -> Optional[re.Pattern]:
    kws = [str(k) for k in (theme.get("keywords") or []) if str(k).strip()]
    if not kws:
        return None
    return re.compile("|".join(re.escape(k) for k in sorted(set(kws), key=len, reverse=True)))


def snippet_around(text: str, pos: int, length: int, radius: int = 48) -> str:
    start = max(0, pos - radius)
    end = min(len(text), pos + length + radius)
    s = text[start:end].replace("\n", " ").strip()
    s = re.sub(r"\s+", " ", s)
    if start > 0:
        s = "…" + s
    if end < len(text):
        s = s + "…"
    return s[:180]


def scan_theme_evidence(chapters: Sequence[Dict[str, Any]], themes: Sequence[Dict[str, Any]], per_theme: int = 6) -> Dict[str, Any]:
    total = len(chapters)
    results: Dict[str, Any] = {}
    compiled = {t["id"]: _compile_theme(t) for t in themes}
    for t in themes:
        results[t["id"]] = {
            "id": t["id"], "label": t.get("label", t["id"]), "description": t.get("description", ""),
            "keywords": t.get("keywords", []), "hits": 0, "chapters_hit": 0, "coverage": 0.0,
            "top_chapters": [], "evidence": [],
        }
    candidates: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    top_chapters: Dict[str, Counter] = defaultdict(Counter)

    for ch in chapters:
        text = ch["text"]
        seq = int(ch.get("seq_no") or ch["chapter_no"])
        for t in themes:
            pat = compiled.get(t["id"])
            if pat is None:
                continue
            matches = list(pat.finditer(text))
            if not matches:
                continue
            res = results[t["id"]]
            res["chapters_hit"] += 1
            res["hits"] += len(matches)
            top_chapters[t["id"]][int(ch["chapter_no"])] += len(matches)
            # 每章每个主题最多取 6 个候选片段，避免某个爆炸主题占满
            for m in matches[:6]:
                kw = m.group(0)
                snip = snippet_around(text, m.start(), len(kw))
                score = 1 + min(len(snip), 120) / 120.0
                candidates[t["id"]].append({
                    "chapter_no": int(ch["chapter_no"]), "title": ch["title"], "seq_no": seq,
                    "keyword": kw, "snippet": snip, "score": round(score, 2),
                })

    for t in themes:
        tid = t["id"]
        res = results[tid]
        res["coverage"] = round(res["chapters_hit"] / total, 3) if total else 0.0
        res["top_chapters"] = [
            {"chapter_no": no, "hits": hits}
            for no, hits in top_chapters[tid].most_common(5)
        ]
        # 按全书 5 段尽量各取代表，再补足
        cands = candidates[tid]
        chosen: List[Dict[str, Any]] = []
        used_snips = set()
        used_chapters = set()
        for ph in range(min(5, total)):
            bucket = [c for c in cands if phase_index(c["seq_no"] - 1, total) == ph]
            bucket.sort(key=lambda c: (-c["score"], c["chapter_no"]))
            for c in bucket:
                key = re.sub(r"\W+", "", c["snippet"])[:50]
                if key in used_snips:
                    continue
                chosen.append(c)
                used_snips.add(key)
                used_chapters.add(c["chapter_no"])
                break
        # 补足：优先不重复章节，其次允许重复章节但不同片段
        for pool in (
            [c for c in cands if c["chapter_no"] not in used_chapters],
            cands,
        ):
            pool = sorted(pool, key=lambda c: (-c["score"], c["chapter_no"]))
            for c in pool:
                if len(chosen) >= per_theme:
                    break
                key = re.sub(r"\W+", "", c["snippet"])[:50]
                if key in used_snips:
                    continue
                chosen.append(c)
                used_snips.add(key)
                used_chapters.add(c["chapter_no"])
        chosen.sort(key=lambda c: c["chapter_no"])
        res["evidence"] = [
            {"chapter_no": c["chapter_no"], "title": c["title"], "keyword": c["keyword"], "snippet": c["snippet"]}
            for c in chosen[:per_theme]
        ]
    return {
        "schema_version": "1.0",
        "generated_at": sf.now_bj(),
        "chapters": total,
        "per_theme": per_theme,
        "themes": list(results.values()),
    }


def render_themes_md(data: Dict[str, Any]) -> str:
    lines = [
        "# 全书专题取证报告（L2）",
        "",
        f"- 生成时间：{data['generated_at']}；扫描章节：{data['chapters']}；每主题证据：{data['per_theme']} 条",
        "- 说明：关键词命中只是定位线索，不代表作者态度；必须结合上下文人工读。片段只截取 90 字左右，不代替原文。",
        "",
        "## 主题覆盖总览",
        "",
        "| 主题 | 命中次数 | 命中章节 | 覆盖率 | 最集中章节 |",
        "|---|---:|---:|---:|---|",
    ]
    for t in data["themes"]:
        tops = "、".join(f"第{c['chapter_no']}章×{c['hits']}" for c in t["top_chapters"][:3]) or "—"
        lines.append(f"| {t['label']} | {t['hits']} | {t['chapters_hit']} | {t['coverage']:.1%} | {tops} |")
    for t in data["themes"]:
        lines += [
            "",
            f"## {t['label']}（{t['description']}）",
            "",
            f"- 关键词：{'、'.join(t['keywords'])}",
            f"- 命中：{t['hits']} 次 / {t['chapters_hit']} 章；覆盖率 {t['coverage']:.1%}",
            "",
        ]
        if not t["evidence"]:
            lines.append("未命中，可换关键词或确认该主题在原作中不常见。")
            continue
        lines.append("| 章节 | 命中词 | 片段 |")
        lines.append("|---|---|---|")
        for e in t["evidence"]:
            lines.append(f"| 第{e['chapter_no']}章《{e['title'].replace('|', '/')}》 | {e['keyword']} | {e['snippet'].replace('|', '/')} |")
    lines += [
        "",
        "## 下一步",
        "",
        "1. 用这些片段确认作者在全书反复处理哪些主题、怎么处理、哪些是反例。",
        "2. 把结论写进 `style/perspective-dna.md` 与 `writing-dna.md`，并标“待作者确认”。",
        "3. 与 `prepare` 的抽样章节卡交叉验证；单靠关键词命中不能当结论。",
        "",
    ]
    return "\n".join(lines)


def cmd_themes(args: argparse.Namespace) -> int:
    out_root = Path(args.out).expanduser().resolve()
    profile = cfg.load_book_profile(out_root)
    tags_obj = cfg.load_json(out_root / "tags" / "tag-profile.json", {}) or {}
    tags_text = json.dumps(tags_obj, ensure_ascii=False)[:4000] if tags_obj else ""
    themes = select_themes(profile, tags_text)
    if args.themes_file:
        p = Path(args.themes_file).expanduser().resolve()
        data = load_json_file(p)
        if not isinstance(data, list) or not data:
            safe_console("错误：--themes-file 必须是 JSON 数组，每项含 id/label/keywords")
            return 1
        themes = data
    for t in themes:
        t.setdefault("id", t.get("label", "theme"))
        t.setdefault("label", t["id"])
    _files, chapters = bs.load_book([args.source])
    safe_console(f"[INFO] 全书专题取证：{len(chapters)} 章 × {len(themes)} 主题…")
    data = scan_theme_evidence(chapters, themes, args.per_theme)
    out = Path(args.out).expanduser().resolve() / "themes"
    out.mkdir(parents=True, exist_ok=True)
    (out / "theme-evidence.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "theme-evidence.md").write_text(render_themes_md(data), encoding="utf-8")
    safe_console(f"[OK] 专题取证完成：{out}")
    for t in data["themes"]:
        safe_console(f"  - {t['label']}: {t['hits']} 次 / {t['chapters_hit']} 章 / 覆盖 {t['coverage']:.1%}")
    return 0


# ---------------------------------------------------------------------------
# aggregate
# ---------------------------------------------------------------------------

def _as_list(v: Any) -> List[Any]:
    return v if isinstance(v, list) else ([] if v is None else [v])


def _dedupe(items: Iterable[str]) -> List[str]:
    out: List[str] = []
    seen = set()
    for x in items:
        x = str(x).strip()
        if x and x not in seen:
            seen.add(x)
            out.append(x)
    return out


def validate_card(card: Any) -> List[str]:
    errs: List[str] = []
    if not isinstance(card, dict):
        return ["顶层不是 JSON 对象"]
    for k in CARD_REQUIRED:
        if k not in card or card.get(k) in (None, ""):
            errs.append(f"缺少字段 {k}")
    if "chapter_no" in card and not isinstance(card.get("chapter_no"), int):
        errs.append("chapter_no 必须是整数")
    if "emotion_handling" in card and not isinstance(card.get("emotion_handling"), dict):
        errs.append("emotion_handling 必须是对象")
    if "ending" in card and not isinstance(card.get("ending"), dict):
        errs.append("ending 必须是对象")
    if "author_attitude" in card and not isinstance(card.get("author_attitude"), dict):
        errs.append("author_attitude 必须是对象")
    return errs


def aggregate_cards(deep_dir: Path) -> Dict[str, Any]:
    selected_path = deep_dir / "plan" / "selected.json"
    selected_nos: List[int] = []
    if selected_path.exists():
        try:
            sel = load_json_file(selected_path)
            selected_nos = [int(x["chapter_no"]) for x in sel.get("selected", []) if isinstance(x, dict) and "chapter_no" in x]
        except Exception:
            selected_nos = []
    cards_dir = deep_dir / "cards"
    cards_by_no: Dict[int, Dict[str, Any]] = {}
    invalid: List[Dict[str, Any]] = []
    duplicates: List[int] = []
    if cards_dir.exists():
        for p in sorted(cards_dir.glob("*.json")):
            try:
                card = load_json_file(p)
            except Exception as e:  # noqa: BLE001
                invalid.append({"file": p.name, "errors": [f"JSON 解析失败：{e}"]})
                continue
            errs = validate_card(card)
            if errs:
                invalid.append({"file": p.name, "errors": errs})
                continue
            no = int(card["chapter_no"])
            if no in cards_by_no:
                duplicates.append(no)
            cards_by_no[no] = card
    cards = [cards_by_no[k] for k in sorted(cards_by_no)]
    missing = [n for n in selected_nos if n not in cards_by_no]

    conflict = Counter()
    endings = Counter()
    shown = Counter()
    motifs = Counter()
    attitude_kw = Counter()
    scores: Dict[str, List[float]] = defaultdict(list)
    learnable: List[str] = []
    dont_copy: List[str] = []
    quotes: List[Dict[str, Any]] = []
    quote_seen = set()
    attitude_notes: List[Dict[str, Any]] = []
    scene_beats_count = 0

    for c in cards:
        no = int(c["chapter_no"])
        for x in _as_list(c.get("conflict_source")):
            if str(x).strip():
                conflict[str(x).strip()] += 1
        ending = c.get("ending") if isinstance(c.get("ending"), dict) else {}
        et = ending.get("type")
        for x in _as_list(et):
            if str(x).strip():
                endings[str(x).strip()] += 1
        emo = c.get("emotion_handling") if isinstance(c.get("emotion_handling"), dict) else {}
        for x in _as_list(emo.get("shown_through")):
            if str(x).strip():
                shown[str(x).strip()] += 1
        for x in _as_list(c.get("visual_motifs")):
            if str(x).strip():
                motifs[str(x).strip()] += 1
        att = c.get("author_attitude") if isinstance(c.get("author_attitude"), dict) else {}
        for x in _as_list(att.get("keywords")):
            if str(x).strip():
                attitude_kw[str(x).strip()] += 1
        if str(att.get("note") or "").strip():
            attitude_notes.append({"chapter_no": no, "note": str(att["note"]).strip()})
        sc = c.get("scores") if isinstance(c.get("scores"), dict) else {}
        for k in ("pacing", "dialogue", "emotion_restraint"):
            try:
                scores[k].append(float(sc.get(k)))
            except (TypeError, ValueError):
                pass
        learnable.extend(str(x) for x in _as_list(c.get("learnable_techniques")) if str(x).strip())
        dont_copy.extend(str(x) for x in _as_list(c.get("do_not_copy")) if str(x).strip())
        scene_beats_count += len(_as_list(c.get("scene_beats")))
        for q in _as_list(c.get("evidence_quotes")):
            if not isinstance(q, dict):
                continue
            quote = str(q.get("quote") or "").strip()
            if not quote:
                continue
            key = re.sub(r"\W+", "", quote)[:40]
            if key in quote_seen:
                continue
            quote_seen.add(key)
            quotes.append({"chapter_no": no, "quote": quote[:60], "why": str(q.get("why") or "").strip()})

    avg_scores = {k: round(sum(v) / len(v), 2) for k, v in scores.items() if v}
    return {
        "schema_version": "1.0",
        "generated_at": sf.now_bj(),
        "selected_count": len(selected_nos),
        "valid_cards": len(cards),
        "missing_chapters": missing,
        "invalid": invalid,
        "duplicates": duplicates,
        "cards": [{"chapter_no": c["chapter_no"], "title": c.get("title", ""), "stratum": c.get("stratum", "")} for c in cards],
        "summary": {
            "avg_scores": avg_scores,
            "conflict_sources": conflict.most_common(12),
            "ending_types": endings.most_common(10),
            "emotion_shown_through": shown.most_common(10),
            "visual_motifs": motifs.most_common(15),
            "attitude_keywords": attitude_kw.most_common(15),
            "learnable_techniques": _dedupe(learnable),
            "do_not_copy": _dedupe(dont_copy),
            "evidence_quotes": quotes[:40],
            "attitude_notes": attitude_notes[:30],
            "scene_beats_total": scene_beats_count,
        },
    }


def render_profile_md(agg: Dict[str, Any]) -> str:
    s = agg["summary"]
    lines = [
        "# 作者画像候选（分层深拆聚合）",
        "",
        f"- 生成时间：{agg['generated_at']}",
        f"- 抽样 {agg['selected_count']} 章；有效章节卡 {agg['valid_cards']} 张；缺失 {len(agg['missing_chapters'])} 章；无效 {len(agg['invalid'])} 张",
        "- 注意：以下为抽样卡片的自动汇总，是“候选线索”，不是作者定论；请结合 `themes/theme-evidence.md` 与原文确认。",
        "",
    ]
    if agg["missing_chapters"] or agg["invalid"]:
        lines += ["## 覆盖缺口", ""]
        if agg["missing_chapters"]:
            lines.append(f"- 缺失章节卡：{', '.join('第%d章' % n for n in agg['missing_chapters'])}")
        if agg["invalid"]:
            for x in agg["invalid"]:
                lines.append(f"- 无效文件 `{x['file']}`：{'；'.join(x['errors'])}")
        if agg["duplicates"]:
            lines.append(f"- 重复章节：{agg['duplicates']}（已按最后读取覆盖）")
        lines.append("")
    if not agg["valid_cards"]:
        lines += ["尚未读取到有效章节卡。先按 `plan/prompt-deep-dive.md` 写 `cards/第NNNN章.json`。", ""]
        return "\n".join(lines)

    lines += [
        "## 一、自动汇总（候选线索）",
        "",
        f"- 平均评分：{'；'.join(f'{k}={v}' for k, v in s['avg_scores'].items()) or '—'}",
        f"- 冲突来源 Top：{', '.join(f'{k}×{v}' for k, v in s['conflict_sources'][:8]) or '—'}",
        f"- 章末类型：{', '.join(f'{k}×{v}' for k, v in s['ending_types'][:8]) or '—'}",
        f"- 情绪呈现方式：{', '.join(f'{k}×{v}' for k, v in s['emotion_shown_through'][:8]) or '—'}",
        f"- 视觉/物件母题：{', '.join(f'{k}×{v}' for k, v in s['visual_motifs'][:12]) or '—'}",
        f"- 作者态度关键词：{', '.join(f'{k}×{v}' for k, v in s['attitude_keywords'][:12]) or '—'}",
        f"- 章节卡场景节拍总数：{s['scene_beats_total']}",
        "",
        "### 候选画像（自动生成，待确认）",
        "",
    ]
    if s["conflict_sources"]:
        lines.append(f"- 最常出现的冲突来源是“{s['conflict_sources'][0][0]}”，其次“{s['conflict_sources'][1][0] if len(s['conflict_sources']) > 1 else '—'}”。")
    if s["ending_types"]:
        lines.append(f"- 章末最常停在“{s['ending_types'][0][0]}”；可对照 `themes` 里的章末证据确认是风格还是抽样偏差。")
    if s["emotion_shown_through"]:
        lines.append(f"- 情绪优先通过“{s['emotion_shown_through'][0][0]}”呈现，直接说破较少（以卡片 `told_directly` 为准）。")
    if s["visual_motifs"]:
        lines.append(f"- 反复出现的视觉母题：{'、'.join(k for k, _ in s['visual_motifs'][:6])}。")
    lines += [
        "",
        "## 二、可学习手法（来自章节卡，去重）",
        "",
    ]
    for x in s["learnable_techniques"][:30]:
        lines.append(f"- {x}")
    if not s["learnable_techniques"]:
        lines.append("- 暂无")
    lines += ["", "## 三、禁止搬运清单（来自章节卡，只记位置/原因）", ""]
    for x in s["do_not_copy"][:30]:
        lines.append(f"- {x}")
    if not s["do_not_copy"]:
        lines.append("- 暂无")
    lines += ["", "## 四、证据摘录", ""]
    if s["evidence_quotes"]:
        lines += ["| 章节 | 摘录（≤30字） | 证明了什么 |", "|---|---|---|"]
        for q in s["evidence_quotes"][:25]:
            lines.append(f"| 第{q['chapter_no']}章 | {q['quote'].replace('|', '/')} | {q['why'].replace('|', '/')} |")
    else:
        lines.append("暂无证据摘录。")
    lines += ["", "## 五、作者态度卡片摘录", ""]
    if s["attitude_notes"]:
        for a in s["attitude_notes"][:15]:
            lines.append(f"- 第{a['chapter_no']}章：{a['note']}")
    else:
        lines.append("暂无。")
    lines += [
        "",
        "## 六、人工/模型确认区（写回 `style/perspective-dna.md` 前必须填）",
        "",
        "1. 作者对苦难/善意的态度（至少 2 条原文证据）：",
        "2. 作者对权力/金钱/背叛的态度：",
        "3. 作者最痛时怎么写、哪些情绪绝不说破：",
        "4. 作者绝不会写什么（禁区）：",
        "5. 抽样中发现的早期/后期变化（与 `book-map.md` 阶段趋势对照）：",
        "6. 仍待确认或反例：",
        "",
    ]
    return "\n".join(lines)


def render_profile_html(agg: Dict[str, Any]) -> str:
    s = agg["summary"]
    data = {
        "generated_at": agg["generated_at"],
        "selected": agg["selected_count"], "valid": agg["valid_cards"],
        "missing": agg["missing_chapters"], "invalid": agg["invalid"],
        "summary": s,
        "cards": agg["cards"],
    }
    data_json = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")

    def bars(items: Sequence[Sequence[Any]], total: int, unit: str = "") -> str:
        mx = max([int(v) for _, v in items[:10]] or [1])
        out = []
        for k, v in items[:10]:
            w = max(4, round(int(v) * 100 / mx))
            out.append(f'<div class="bar-row"><div class="bar-label">{html.escape(str(k))}</div><div class="bar-track"><div class="bar-fill" style="width:{w}%"></div></div><div class="bar-val">{v}{unit}</div></div>')
        return "".join(out) or '<div class="muted">暂无数据</div>'

    learnable_html = "".join(f"<li>{html.escape(str(x))}</li>" for x in s["learnable_techniques"][:30]) or "<li>暂无</li>"
    dont_html = "".join(f"<li>{html.escape(str(x))}</li>" for x in s["do_not_copy"][:30]) or "<li>暂无</li>"
    quotes_html = "".join(
        f'<tr><td>第{q["chapter_no"]}章</td><td>{html.escape(q["quote"])}</td><td>{html.escape(q["why"])}</td></tr>'
        for q in s["evidence_quotes"][:25]
    ) or '<tr><td colspan="3">暂无证据摘录</td></tr>'
    notes_html = "".join(
        f'<li><b>第{a["chapter_no"]}章</b>：{html.escape(a["note"])}</li>' for a in s["attitude_notes"][:15]
    ) or "<li>暂无</li>"
    cards_html = "".join(
        f'<tr><td>第{c["chapter_no"]}章</td><td>{html.escape(c.get("title", ""))}</td><td>{html.escape(str(c.get("stratum", "")))}</td></tr>'
        for c in agg["cards"]
    )
    score_html = "".join(f'<div class="mini"><b>{html.escape(k)}</b><span>{v}</span></div>' for k, v in s["avg_scores"].items()) or '<div class="muted">暂无评分</div>'
    tpl = r"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>作者画像候选 · 分层深拆聚合</title>
<style>
:root{--bg:#0c1020;--panel:#161b31;--panel2:#1d2440;--ink:#eef1ff;--muted:#98a2c6;--line:rgba(255,255,255,.08);--accent:#7c8cff;--accent2:#42d6c3;--warn:#ffb347;}
*{box-sizing:border-box}body{margin:0;font-family:system-ui,"Microsoft YaHei",sans-serif;color:var(--ink);background:radial-gradient(900px 500px at 8% -10%,#2a2458,transparent),radial-gradient(700px 400px at 100% 0,#123b46,transparent),var(--bg);padding:26px;}
.wrap{max-width:1180px;margin:0 auto}h1{margin:0 0 6px;font-size:26px}.sub{color:var(--muted);font-size:13px;word-break:break-all;margin-bottom:18px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(165px,1fr));gap:12px;margin-bottom:16px}.card{background:linear-gradient(160deg,var(--panel2),var(--panel));border:1px solid var(--line);border-radius:16px;padding:14px}
.card b{display:block;color:var(--muted);font-size:12px;font-weight:500;margin-bottom:6px}.card span{font-size:21px;font-weight:750}
.panel{background:linear-gradient(160deg,var(--panel2),var(--panel));border:1px solid var(--line);border-radius:18px;padding:16px;margin-bottom:16px;box-shadow:0 12px 34px rgba(0,0,0,.16)}
h2{font-size:17px;margin:0 0 12px}h3{font-size:14px;margin:14px 0 8px;color:#cfd6ff}
.two{display:grid;grid-template-columns:1fr 1fr;gap:16px}@media(max-width:900px){.two{grid-template-columns:1fr}body{padding:16px}}
.bar-row{display:grid;grid-template-columns:110px 1fr 48px;gap:8px;align-items:center;margin:7px 0;font-size:12px}.bar-label{color:#dbe1ff;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.bar-track{height:9px;background:#0f1530;border-radius:999px;overflow:hidden}.bar-fill{height:100%;border-radius:999px;background:linear-gradient(90deg,#5866e8,#42d6c3);animation:grow .7s ease both}@keyframes grow{from{width:0}}.bar-val{text-align:right;color:var(--muted);font-variant-numeric:tabular-nums}
ul{margin:6px 0 0 18px;padding:0;line-height:1.8;font-size:13px}li{margin-bottom:4px}
table{width:100%;border-collapse:collapse;font-size:13px}th,td{text-align:left;padding:8px;border-bottom:1px solid var(--line);vertical-align:top}th{color:var(--muted);font-size:12px;font-weight:550}
.mini{display:inline-block;background:#222b4c;border-radius:10px;padding:8px 12px;margin:4px 6px 4px 0}.mini b{color:var(--muted);font-weight:500;margin-right:8px;font-size:12px}.mini span{font-weight:700}
.muted{color:var(--muted);font-size:12px;line-height:1.7}
.notice{border-left:3px solid var(--warn);padding:8px 12px;background:rgba(255,179,71,.08);border-radius:8px;color:#ffe2b0;font-size:12px;line-height:1.7;margin-top:10px}
.foot{color:var(--muted);font-size:12px;margin-top:16px}
</style></head><body><div class="wrap">
<h1>👤 作者画像候选 · 分层深拆聚合</h1>
<div class="sub">生成时间 __GEN__ · 抽样 __SELECTED__ 章 · 有效卡片 __VALID__ 张 · 缺失 __MISSING__ 章 · 无效 __INVALID__ 张</div>
<div class="grid">
<div class="card"><b>📋 有效章节卡</b><span>__VALID__ / __SELECTED__</span></div>
<div class="card"><b>🎬 场景节拍总数</b><span>__BEATS__</span></div>
<div class="card"><b>🧩 可学习手法</b><span>__LEARN_N__</span></div>
<div class="card"><b>🚫 禁止搬运条目</b><span>__DONT_N__</span></div>
<div class="card"><b>📝 证据摘录</b><span>__QUOTE_N__</span></div>
<div class="card"><b>⭐ 平均评分</b><div style="margin-top:4px">__SCORE_HTML__</div></div>
</div>
<div class="panel"><h2>📊 自动汇总（候选线索）</h2>
<div class="two">
<div><h3>冲突来源</h3>__CONFLICT_BARS__<h3>章末类型</h3>__ENDING_BARS__<h3>情绪呈现方式</h3>__SHOWN_BARS__</div>
<div><h3>视觉/物件母题</h3>__MOTIF_BARS__<h3>作者态度关键词</h3>__ATT_BARS__<h3>作者态度摘录</h3><ul>__NOTES__</ul></div>
</div>
<div class="notice">⚠️ 以上只是抽样卡片的自动汇总，是线索不是结论；必须结合 <code>themes/theme-evidence.md</code> 和原文复核，再写进 style/perspective-dna.md。</div>
</div>
<div class="two">
<div class="panel"><h2>✅ 可学习手法</h2><ul>__LEARN_HTML__</ul></div>
<div class="panel"><h2>🚫 禁止搬运清单</h2><ul>__DONT_HTML__</ul><div class="muted">只记位置和原因；不整段抄原文，不洗稿。</div></div>
</div>
<div class="panel"><h2>🔎 证据摘录</h2><table><thead><tr><th>章节</th><th>摘录</th><th>证明了什么</th></tr></thead><tbody>__QUOTES_HTML__</tbody></table></div>
<div class="panel"><h2>🗂️ 章节卡索引</h2><table><thead><tr><th>章节</th><th>标题</th><th>分层</th></tr></thead><tbody>__CARDS_HTML__</tbody></table></div>
<div class="foot">novel-style-forge · deep_dive aggregate v1 · 数据在 author-profile.json / author-profile.md</div>
</div></body></html>"""
    return (tpl
            .replace("__GEN__", html.escape(agg["generated_at"]))
            .replace("__SELECTED__", str(agg["selected_count"]))
            .replace("__VALID__", str(agg["valid_cards"]))
            .replace("__MISSING__", str(len(agg["missing_chapters"])))
            .replace("__INVALID__", str(len(agg["invalid"])))
            .replace("__BEATS__", str(s["scene_beats_total"]))
            .replace("__LEARN_N__", str(len(s["learnable_techniques"])))
            .replace("__DONT_N__", str(len(s["do_not_copy"])))
            .replace("__QUOTE_N__", str(len(s["evidence_quotes"])))
            .replace("__SCORE_HTML__", score_html)
            .replace("__CONFLICT_BARS__", bars(s["conflict_sources"], 0))
            .replace("__ENDING_BARS__", bars(s["ending_types"], 0))
            .replace("__SHOWN_BARS__", bars(s["emotion_shown_through"], 0))
            .replace("__MOTIF_BARS__", bars(s["visual_motifs"], 0))
            .replace("__ATT_BARS__", bars(s["attitude_keywords"], 0))
            .replace("__NOTES__", notes_html)
            .replace("__LEARN_HTML__", learnable_html)
            .replace("__DONT_HTML__", dont_html)
            .replace("__QUOTES_HTML__", quotes_html)
            .replace("__CARDS_HTML__", cards_html))


def cmd_aggregate(args: argparse.Namespace) -> int:
    deep_dir = Path(args.dir).expanduser().resolve()
    if not deep_dir.exists():
        safe_console(f"错误：找不到深拆目录: {deep_dir}")
        return 1
    agg = aggregate_cards(deep_dir)
    (deep_dir / "author-profile.json").write_text(json.dumps(agg, ensure_ascii=False, indent=2), encoding="utf-8")
    (deep_dir / "author-profile.md").write_text(render_profile_md(agg), encoding="utf-8")
    (deep_dir / "author-profile.html").write_text(render_profile_html(agg), encoding="utf-8")
    safe_console(f"[OK] 聚合完成：{deep_dir / 'author-profile.md'} / .json / .html")
    safe_console(f"有效卡 {agg['valid_cards']}/{agg['selected_count']} | 缺失 {len(agg['missing_chapters'])} | 无效 {len(agg['invalid'])} | 重复 {len(agg['duplicates'])}")
    if agg["missing_chapters"]:
        safe_console(f"缺失章节：{agg['missing_chapters']}")
    for x in agg["invalid"][:5]:
        safe_console(f"无效 {x['file']}: {'；'.join(x['errors'])}")
    if args.strict and (agg["missing_chapters"] or agg["invalid"] or not agg["valid_cards"]):
        return 2
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="deep_dive", description="分层抽样深拆（L1）+ 全书专题取证（L2）+ 聚合")
    sub = p.add_subparsers(dest="command", required=True)

    pp = sub.add_parser("prepare", help="生成分层抽样计划、章节输入与深拆模板")
    pp.add_argument("source", help="对标文件或目录")
    pp.add_argument("--book-map", required=True, help="book_scan.py 生成的 book-map.json")
    pp.add_argument("--out", required=True, help="deep-dive 输出目录")
    pp.add_argument("--count", type=int, default=40, help="抽样章节数（默认 40）")
    pp.add_argument("--seed", type=int, default=20261226, help="随机种子（默认 20261226）")
    pp.set_defaults(func=cmd_prepare)

    pt = sub.add_parser("themes", help="全书主题取证（12 个内置专题）")
    pt.add_argument("source", help="对标文件或目录")
    pt.add_argument("--out", required=True, help="deep-dive 输出目录")
    pt.add_argument("--per-theme", type=int, default=6)
    pt.add_argument("--themes-file", default="", help="自定义主题 JSON 数组（id/label/description/keywords）")
    pt.set_defaults(func=cmd_themes)

    pa = sub.add_parser("aggregate", help="聚合 cards/*.json 生成作者画像候选")
    pa.add_argument("dir", help="deep-dive 输出目录")
    pa.add_argument("--strict", action="store_true", help="有缺失/无效/无有效卡时返回 2")
    pa.set_defaults(func=cmd_aggregate)

    pe = sub.add_parser("enemies", help="敌方/对手系统：候选扫描、取证准备、聚合与行为智商审计")
    ea.add_enemies_subparser(pe)
    pe.set_defaults(func=ea.dispatch_enemies)

    ptags = sub.add_parser("tags", help="番茄标签画像：频道/主分类/阅读标签/内容标签自动候选与表单收敛")
    tp.add_tags_subparser(ptags)
    ptags.set_defaults(func=tp.dispatch_tags)

    pk = sub.add_parser("knowledge", help="知识领域拆解：知识大类/学科领域分布、补课清单与知识→剧情用法")
    km.add_knowledge_subparser(pk)
    pk.set_defaults(func=km.dispatch_knowledge)

    po = sub.add_parser("opening", help="前 N 章黄金开篇深拆：钩子链、回报节奏、共情、信息控制与风险")
    oa.add_opening_subparser(po)
    po.set_defaults(func=oa.dispatch_opening)

    pc = sub.add_parser("characters", help="全书角色图谱：全量名录、年龄/技能/行为智商/时间线/关系/风险")
    ca.add_characters_subparser(pc)
    pc.set_defaults(func=ca.dispatch_characters)

    pcf = sub.add_parser("craft", help="写作工艺：爽点六步活塞、金手指三层、仇恨供应链、货币轮转、锚点与施工蓝图")
    cf.add_craft_subparser(pcf)
    pcf.set_defaults(func=cf.dispatch_craft)

    pw = sub.add_parser("world", help="世界地图与势力资料：地域/势力/边界关系/地图场景/人工卡")
    wa.add_world_subparser(pw)
    pw.set_defaults(func=wa.dispatch_world)

    psy = sub.add_parser("systems", help="角色与世界观系统：武器库/饰品系统/货币系统/角色阶段配置/人工卡")
    sy.add_systems_subparser(psy)
    psy.set_defaults(func=sy.dispatch_systems)

    pma = sub.add_parser("martial", help="武学体系：武学/门派/秘籍/传承/克制/代价反噬/剧情钩子/人工卡")
    ma.add_martial_subparser(pma)
    pma.set_defaults(func=ma.dispatch_martial)

    pmer = sub.add_parser("meridians", help="人体经脉：医武双轨 3D 交互图谱、20 经总表、要穴、脏腑关系与来源校验")
    mer.add_meridians_subparser(pmer)
    pmer.set_defaults(func=mer.dispatch_meridians)

    pman = sub.add_parser("manual", help="武功秘籍内容框架：校验秘籍 JSON 并生成境界—杀伤力档案卡")
    manf.add_manual_subparser(pman)
    pman.set_defaults(func=manf.dispatch_manual)

    par = sub.add_parser("arts", help="百艺体系：24 类总纲（四艺+20类）、17类百艺条目、接口、自洽审计与人工卡")
    arts.add_arts_subparser(par)
    par.set_defaults(func=arts.dispatch_arts)

    pid = sub.add_parser("identity", help="种族·阶层·人生阶段·服化道图谱：四维种族、组织阶梯、人生阶段、服装阶段卡与一致性审计")
    ida.add_identity_subparser(pid)
    pid.set_defaults(func=ida.dispatch_identity)

    ppf = sub.add_parser("performance", help="角色场景表现矩阵：情绪×对象×情境的语气/表情/行为候选、人工卡、写前查询与写后检查")
    pf.add_performance_subparser(ppf)
    ppf.set_defaults(func=lambda args: int(args.func(args) or 0))

    pplot = sub.add_parser("plot", help="剧情结构与伏笔账本：剧情弧/关键转折/章节事件/伏笔埋设与回收、查询与写前检查")
    plota.add_plot_subparser(pplot)
    pplot.set_defaults(func=lambda args: int(args.func(args) or 0))

    ptl = sub.add_parser("timeline", help="全局时间线与世界历史：主线阶段/关键节点/演进关系/世界历史年表（故事时间+揭示顺序）")
    tla.add_timeline_subparser(ptl)
    ptl.set_defaults(func=lambda args: int(args.func(args) or 0))

    pht = sub.add_parser("human-texture", help="人情味拆解：L0通用手法+L1题材包+L2单书自动进化、25格采样与跨书晋升提议")
    htx.add_human_texture_subparser(pht)
    pht.set_defaults(func=lambda args: int(args.func(args) or 0))

    peco = sub.add_parser("economy", help="物价与交易：scan 抽取货币/价格/收入/交易/债务，query 按章/关键词/单位查询")
    econ.add_economy_subparser(peco)
    peco.set_defaults(func=lambda args: int(args.func(args) or 0))

    cba.add_combat_subparser(sub)

    pspec = sub.add_parser("spec", help="七参数规格卡：build 断言+证据+数据，verify 300 字逐行验货")
    sspec.add_spec_subparser(pspec)
    pspec.set_defaults(func=sspec.dispatch_spec)

    pcoach = sub.add_parser("coach", help="仿写陪练三阶段：同题仿写→异题移植→参数自查")
    coachm.add_coach_subparser(pcoach)
    pcoach.set_defaults(func=coachm.dispatch_coach)

    ppol = sub.add_parser("policy", help="为 deep-dive 下所有报告注入/刷新“学与不学 + 版权红线”")
    ppol.add_argument("deep", help="deep-dive 目录")
    ppol.set_defaults(func=rpol.cmd_policy)

    plearn = sub.add_parser("learn", help="反馈闭环：record/stats/rank/propose/diff/promote/rollback/eval（转发 evolve.py）")
    plearn.add_argument("evolve_args", nargs=argparse.REMAINDER)
    plearn.set_defaults(func=lambda a: evm.main(a.evolve_args))

    pprofile = sub.add_parser("profile", help="单书自动画像：章节规则/题材/主角/命名/主题 → _forge/book-profile.json")
    pprofile.add_argument("source", help="源小说 txt 或目录")
    pprofile.add_argument("--deep-dive", required=True, help="deep-dive 目录")
    pprofile.add_argument("--json", action="store_true")
    pprofile.set_defaults(func=cmd_profile)

    proj.add_project_subparser(sub)

    pidx = sub.add_parser("index", help="重建 deep-dive/entity-index.json 统一实体索引与总览页")
    pidx.add_argument("out", help="deep-dive 输出目录")
    pidx.set_defaults(func=cmd_index)

    phl = sub.add_parser("health", help="项目健康总览：模块状态 / 过期 / 孤儿页 / 依赖 / 建议重跑顺序")
    phl.add_argument("target", help="项目目录或 deep-dive 目录")
    phl.add_argument("--json", action="store_true")
    phl.add_argument("--no-write", action="store_true", help="只检查不写文件")
    phl.set_defaults(func=hr.cmd_health)

    paud = sub.add_parser("audit", help="统一运行审计：账本 / 产物契约 / 交接卡 / 健康摘要 → audit/run-audit.{json,html}")
    paud.add_argument("target", help="项目目录或 deep-dive 目录")
    paud.add_argument("--strict", action="store_true", help="存在 error 时退出码 1")
    paud.add_argument("--require-all", action="store_true", help="未运行模块也按错误处理")
    paud.add_argument("--json", action="store_true")
    paud.add_argument("--no-write", action="store_true")
    paud.set_defaults(func=cmd_audit)

    prun = sub.add_parser("run", help="流水线入口（转发 pipeline.py：plan/run/resume/status）")
    prun.add_argument("pipeline_args", nargs=argparse.REMAINDER)
    prun.set_defaults(func=cmd_pipeline)

    pauto = sub.add_parser("auto-confirm", help="门下省自动确认：自动确认卡 + 异常复核队列（转发 auto_confirm.py）")
    pauto.add_argument("auto_args", nargs=argparse.REMAINDER)
    pauto.set_defaults(func=lambda args: ac.main(args.auto_args))

    psg = sub.add_parser("style-gap", help="换风格诊断卡：五层12项对照、三分法、主攻1–2层与硬指标（转发 style_gap.py）")
    psg.add_argument("style_gap_args", nargs=argparse.REMAINDER)
    psg.set_defaults(func=lambda args: __import__("style_gap").main(args.style_gap_args))

    pnp = sub.add_parser("narrator-profile", help="叙述者态度 14 维规格卡：自动候选 + 人工勾选 + 组合禁忌（转发 narrator_profile.py）")
    pnp.add_argument("narrator_args", nargs=argparse.REMAINDER)
    pnp.set_defaults(func=lambda args: __import__("narrator_profile").main(args.narrator_args))

    pdc = sub.add_parser("deep-coding", help="四级粒度作业台：抽样/章节编码/场景编码/L4/反证门禁（转发 deep_coding.py）")
    pdc.add_argument("coding_args", nargs=argparse.REMAINDER)
    pdc.set_defaults(func=lambda args: __import__("deep_coding").main(args.coding_args))

    pib = sub.add_parser("imitation", help="拆解→仿写桥接包：写前约束卡/章节施工模板/动刀清单与写后验货（转发 imitation_bridge.py）")
    pib.add_argument("imitation_args", nargs=argparse.REMAINDER)
    pib.set_defaults(func=lambda args: __import__("imitation_bridge").main(args.imitation_args))

    pgenre = sub.add_parser("genre", help="题材路由/词包进化：route/active/feedback/promote/rollback（转发 genre_router.py）")
    pgenre.add_argument("genre_args", nargs=argparse.REMAINDER)
    pgenre.set_defaults(func=lambda args: __import__("genre_router").main(args.genre_args))
    return p


def cmd_audit(args: Any) -> int:
    import ops_audit as oa
    argv = ["audit", args.target]
    if getattr(args, "strict", False):
        argv.append("--strict")
    if getattr(args, "require_all", False):
        argv.append("--require-all")
    if getattr(args, "json", False):
        argv.append("--json")
    if getattr(args, "no_write", False):
        argv.append("--no-write")
    return oa.main(argv)


def cmd_pipeline(args: Any) -> int:
    import pipeline as pl
    return pl.main(list(getattr(args, "pipeline_args", []) or []))


def _lock_root_for_out(out_arg: Any) -> Optional[Path]:
    """从 --out 路径推断 deep-dive 根目录，用于项目锁。"""
    try:
        p = Path(str(out_arg)).expanduser().resolve()
    except Exception:
        return None
    for anc in [p] + list(p.parents):
        if anc.name == "deep-dive":
            return anc
    return p


def cmd_profile(args: Any) -> int:
    prof = bprof.build_profile(args.source, args.deep_dive)
    p = cfg.save_book_profile(args.deep_dive, prof)
    if getattr(args, "json", False):
        safe_console(json.dumps(prof, ensure_ascii=False, indent=2))
    else:
        cp = prof.get("chapter_pattern") or {}
        safe_console(f"单书画像已写入：{p}")
        safe_console(f"章节规则：{cp.get('label')}（命中 {cp.get('matches')}，置信度 {cp.get('confidence')}）")
        safe_console(f"题材：{(prof.get('genre') or {}).get('name')}（{(prof.get('genre') or {}).get('source')}）")
        safe_console(f"主角候选：{', '.join(x.get('name','') for x in prof.get('protagonist_candidates', [])[:3]) or '暂无（先跑 characters scan）'}")
    return 0


def cmd_index(args: Any) -> int:
    out = Path(args.out).expanduser()
    p = ei.write_entity_index(out)
    try:
        pol = rpol.apply_all(out)
        safe_console(f"报告政策注入：HTML {pol['html']} / MD {pol['md']}（已自带跳过 {pol['skipped_existing']}）")
    except Exception as e:
        safe_console(f"提示：报告政策注入失败（不影响实体索引）：{e}")
    rep = json.loads(p.read_text(encoding="utf-8"))
    s = rep.get("summary", {})
    safe_console(f"实体索引已生成：{p}")
    safe_console(f"实体 {s.get('entities')}｜类型：{s.get('types')}｜别名 {s.get('alias_entries')}｜同名实体 {s.get('same_name_entities')}")
    return 0


def _direct_run_module(args: Any) -> str:
    """直接调用时映射到 module-registry 的模块 id；管理与流水线命令不记模块运行。"""
    cmd = str(getattr(args, "command", "") or "").strip()
    if not cmd or cmd in {
        "index", "audit", "run", "health", "policy", "project", "learn", "profile",
        "coach", "prepare", "themes", "aggregate",
    }:
        return ""
    if cmd == "human-texture":
        return "human_texture"
    if cmd == "manual":
        sub = str(getattr(args, "manual_command", "") or "")
        return "martial_manual" if sub == "build" else "capability_units"
    return cmd


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    lock = None
    rc = 1
    err_text = ""
    track_mod = ""
    track_deep: Optional[Path] = None
    track_run_id = ""
    track_started = ""
    track_t0 = 0.0
    try:
        # 直接调用模块命令时自动加项目锁；流水线子进程通过 NSF_LOCK_HELD=1 跳过嵌套加锁。
        out_arg = getattr(args, "out", None)
        if out_arg and os.environ.get("NSF_LOCK_HELD") != "1":
            lock_root = _lock_root_for_out(out_arg)
            if lock_root is not None:
                lock = rl.ProjectLock(
                    lock_root,
                    module=str(getattr(args, "command", "") or "deep_dive"),
                    run_id=f"direct-{os.getpid()}",
                )
                try:
                    lock.acquire()
                except rl.ProjectLocked as e:
                    safe_console(f"错误：{e}")
                    return 2
                track_mod = _direct_run_module(args)
                if track_mod and lock_root.name == "deep-dive":
                    track_deep = lock_root
                    track_run_id = "direct-" + rl.now_bj().strftime("%Y%m%d-%H%M%S") + "-" + str(os.getpid())
                    track_started = rl.now_iso()
                    track_t0 = time.time()
        rc = int(args.func(args) or 0)
        if rc == 0 and os.environ.get("NSF_NO_POST") != "1":
            root = None
            if getattr(args, "out", None):
                root = Path(args.out).expanduser()
            elif getattr(args, "command", "") == "aggregate" and getattr(args, "dir", None):
                root = Path(args.dir).expanduser()
            # performance 等模块的 --out 可能指向 deep-dive/characters，导航根目录要上提一层
            if root and root.name == "characters" and root.parent.name == "deep-dive":
                root = root.parent
            if root and root.exists() and root.is_dir():
                # 自动重建项目总入口：已生成模块可点击，未生成模块为不可点击占位卡
                if root.name == "deep-dive":
                    try:
                        ei.write_entity_index(root)
                    except Exception:
                        pass
                try:
                    rpol.apply_all(root)
                except Exception:
                    pass
                # 统一底部导航（总览 / 陪练 / 健康），幂等；必须在 guard_links 之前
                try:
                    proj.ensure_nav_links(str(root))
                except Exception:
                    pass
                # 导航保护：目标不存在的相对链接自动改回项目总览；目标补生成后自动恢复直链
                try:
                    proj.guard_links(root)
                except Exception:
                    pass
        return rc
    except FileNotFoundError as e:
        err_text = f"FileNotFoundError: {e}"
        safe_console(f"错误：{e}")
        return 1
    except json.JSONDecodeError as e:
        err_text = f"JSONDecodeError: {e}"
        safe_console(f"错误：JSON 解析失败：{e}")
        return 1
    except Exception as e:  # noqa: BLE001
        err_text = f"{type(e).__name__}: {e}"
        safe_console(f"错误：{err_text}")
        return 1
    finally:
        if track_run_id and track_deep is not None:
            try:
                status = "ok" if rc == 0 else "failed"
                argv_used = list(argv) if argv is not None else list(sys.argv[1:])
                cmd_text = shlex_cmd = "python -X utf8 deep_dive.py " + " ".join(str(x) for x in argv_used)
                log_path = rl.append_log(
                    track_deep, track_run_id, track_mod,
                    f"$ {cmd_text}\nstatus={status} exit_code={rc}\n{err_text}".strip(),
                )
                outputs = []
                try:
                    outputs = rl.expected_outputs(track_deep, track_mod)
                except Exception:
                    pass
                src = str(getattr(args, "source", "") or "")
                try:
                    log_rel = str(log_path.relative_to(track_deep))
                except Exception:
                    log_rel = str(log_path)
                rl.append_record(track_deep, {
                    "run_id": track_run_id,
                    "module": track_mod,
                    "module_name": (rl.registry_modules().get(track_mod) or {}).get("name") or track_mod,
                    "attempt": 1,
                    "command": ["python", "-X", "utf8", "deep_dive.py"] + [str(x) for x in argv_used],
                    "command_text": shlex_cmd,
                    "started_at": track_started,
                    "finished_at": rl.now_iso(),
                    "duration_ms": int((time.time() - track_t0) * 1000) if track_t0 else 0,
                    "exit_code": rc,
                    "status": status,
                    "error": err_text[-800:],
                    "warnings": [],
                    "input": rl.file_fingerprint(src) if src else {},
                    "outputs": outputs,
                    "log": log_rel,
                    "mode": "direct",
                })
            except Exception:
                pass
        if lock is not None:
            lock.release()


if __name__ == "__main__":
    raise SystemExit(main())