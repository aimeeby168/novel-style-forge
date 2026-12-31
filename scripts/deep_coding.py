#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""deep_coding.py — 四级粒度作业台：抽样纪律 / 章节编码 / 场景编码 / L4 精算 / 反证门禁（v1.0.0 / Skill v3.27.0）

把《小说拆解作业手册 · 四级粒度操作法》做成可复跑的编码与验证层：
  - 抽样计划：tier 3 / 10 / 30 / full，四档各带“能得出什么、禁止什么”；
  - L2 章节编码：单章六要素候选、6 章型（IN/CF/PA/TR/EM/TW）、H1–H8 钩子、零增量章占比；
  - L3 场景编码：按时间/地点/人物切换切场，场景六问候选、升级链、T1–T6 转场、停留字数分型；
  - L4 固定口径：句长/短长句比（≤12 / ≥30）、对白占比（不含标签）、标点节奏、感官配比、
    修饰密度、高频动词、10 句句式模板；
  - 反证门禁：零增量 >20%、连续 H8 >2、反例章解释率 <80%、双盲复拆偏差 >10%、删改测试记录。

人工卡 deep-coding-manual.json 可覆盖章节类型/钩子/场景字段/验证记录，重跑生效。
自动层全部为词表/规则候选，必须回原文复核；短证 ≤30 字，不复制整段原文；通用规则层零专名。

用法：
  python -X utf8 scripts/deep_coding.py plan <项目> --tier 30 [--json]
  python -X utf8 scripts/deep_coding.py build <项目> --tier 30 [--out <deep-dive>/coding] [--manual <json>] [--json]
  python -X utf8 scripts/deep_coding.py template --out <deep-dive>/coding/coding-manual.json
"""
from __future__ import annotations

import argparse
import datetime as _dt
import html as _html
import json
import math
import re
import statistics
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import book_scan as bs

VERSION = "1.0.0"
SCHEMA = "novel-style-forge/deep-coding@1"
MANUAL_SCHEMA = "novel-style-forge/deep-coding-manual@1"
SKILL_ROOT = Path(__file__).resolve().parent.parent
TAXONOMY_PATH = SKILL_ROOT / "assets" / "coding-taxonomy.json"
TZ = _dt.timezone(_dt.timedelta(hours=8))
DIALOGUE_RE = re.compile(r"“([^”]{1,1000})”|「([^」]{1,1000})」")
SENT_RE = re.compile(r"[^。！？!?…\n]+[。！？!?…]*")
TIME_CUES = ["次日", "第二日", "翌日", "三天后", "几日后", "半个时辰", "一个时辰", "与此同时", "另一头", "傍晚", "清晨", "夜里", "入夜", "片刻后", "不多时", "转眼"]
SCENE_INTRO_CUES = TIME_CUES + ["回到", "来到", "走进", "走出", "离开", "街上", "城中", "城外", "殿内", "院中", "屋内", "府中", "营地", "山道", "码头", "堂中"]
CONFLICT_CUES = ["挡", "拦", "拒", "不肯", "威胁", "逼", "杀", "追", "围", "对峙", "冷笑", "动手", "争", "吵", "骂", "怒", "挡", "喝", "质问", "按住", "抓", "推", "拽", "摔"]
PAYOFF_CUES = ["赢", "得到了", "拿到", "突破", "晋级", "打脸", "反杀", "奖励", "收获", "治好", "胜", "成功", "终于", "震惊", "佩服", "跪", "求饶", "认输"]
EMOTION_CUES = ["泪", "哭", "心疼", "舍不得", "思念", "回忆", "往事", "对不起", "谢谢", "握住", "拥抱", "沉默", "哽咽", "难受", "开心", "高兴", "笑了", "难过", "心酸"]
TRAVEL_CUES = ["赶路", "路上", "休息", "睡", "吃饭", "准备", "收拾", "启程", "抵达", "返回", "次日", "几天后", "上车", "下车", "走路", "骑马", "坐船"]
TWIST_CUES = ["竟然", "居然", "没想到", "原来", "不料", "偏偏", "谁知", "反转", "竟是", "反过来", "岂料", "谁料"]
ACTION_VERBS = ["冲", "奔", "跃", "扑", "挥", "劈", "斩", "刺", "砍", "砸", "踢", "踹", "抓", "推", "拉", "拔", "转身", "抬手", "伸手", "飞掠", "疾退", "格挡", "出手", "跑", "走", "退", "跳", "跳起", "抬手", "抬手"]
MODIFIER_WORDS = ["很", "非常", "极其", "十分", "格外", "特别", "异常", "略显", "微微", "淡淡", "缓缓", "轻轻", "猛然", "骤然", "似乎", "仿佛", "好像", "竟然", "居然", "不由", "不禁", "渐渐", "越发", "更加", "有些", "一丝", "一抹", "几分", "极为", "无比", "相当", "过于"]
VERB_PROXY = ["说", "道", "问", "看", "望", "走", "来", "去", "回", "站", "坐", "起身", "转身", "伸手", "点头", "摇头", "笑", "喝", "吃", "拿", "放", "打", "杀", "斩", "刺", "劈", "砍", "冲", "退", "追", "抓", "推", "拉", "递", "接", "听", "想", "知", "见", "让", "叫", "喊", "答", "应", "抬", "低头", "挥", "指", "拍", "踢", "跳", "跑", "跪", "拦", "挡", "拔", "收", "握"]


class CodingError(RuntimeError):
    pass


def _now() -> str:
    return _dt.datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S")


def _esc(v: Any) -> str:
    return _html.escape("" if v is None else str(v))


def _load_json(path: Path, default: Any = None) -> Any:
    if not path.is_file():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return default


def _taxonomy() -> Dict[str, Any]:
    d = _load_json(TAXONOMY_PATH, None)
    if not isinstance(d, dict) or not d.get("chapter_types"):
        raise CodingError(f"读不到编码字典：{TAXONOMY_PATH}")
    return d


def _resolve_project(target: str) -> Dict[str, Any]:
    import style_gap as sg
    return sg._resolve_project(target)


def _nonspace(s: str) -> int:
    return len(re.sub(r"\s+", "", s or ""))


def _cut(s: str, limit: int = 30) -> str:
    s = re.sub(r"\s+", "", s or "").strip()
    return (s if len(s) <= limit else s[: limit - 1] + "…")


def _sentences(text: str) -> List[str]:
    return [re.sub(r"\s+", "", m.group(0)).strip() for m in SENT_RE.finditer(text or "") if m.group(0).strip()]


def _paras(text: str) -> List[str]:
    return [p.strip() for p in re.split(r"\n+", text or "") if p.strip()]


def _parse_chapter_spec(spec: str, max_n: int = 2000) -> List[int]:
    s = (spec or "").strip()
    if not s:
        return []
    nums: List[int] = []
    m = re.fullmatch(r"(\d+)\s*[-–~]\s*(\d+)", s)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        if b < a:
            a, b = b, a
        nums = list(range(a, b + 1))
    else:
        nums = [int(x) for x in re.split(r"[,，、\s]+", s) if x.isdigit()]
    out: List[int] = []
    for n in nums:
        if n > 0 and n not in out:
            out.append(n)
    return out[:max_n]


def _eq_positions(n: int, k: int, include_last: bool = True) -> List[int]:
    if n <= 0 or k <= 0:
        return []
    if k >= n:
        return list(range(n))
    if k == 1:
        return [0]
    if include_last and k > 2:
        return sorted(set(round(i * (n - 1) / (k - 1)) for i in range(k)))
    return sorted(set(round(i * (n - 1) / k) for i in range(k)))


def select_chapters(all_nos: List[int], tier: str, spec: str = "") -> List[int]:
    """按 tier 选章：3=开篇+中段+80%位；10/30=均匀布点；full=全书。"""
    explicit = _parse_chapter_spec(spec, 2000)
    if explicit:
        return [n for n in explicit if n in set(all_nos)] or explicit
    n = len(all_nos)
    if n == 0:
        return []
    if tier == "full":
        return list(all_nos)
    if tier == "3":
        idx = sorted(set([0, n // 2, min(n - 1, round((n - 1) * 0.8))]))
        if n >= 3 and len(idx) < 3:
            idx = [0, n // 2, n - 1]
        picks = [all_nos[i] for i in idx]
        return list(dict.fromkeys(picks))
    k = 10 if tier == "10" else 30
    idx = _eq_positions(n, k, include_last=True)
    picks = [all_nos[i] for i in idx]
    return list(dict.fromkeys(picks))


def sampling_plan(pd_info: Dict[str, Any], all_nos: List[int], tier: str, spec: str = "") -> Dict[str, Any]:
    tax = _taxonomy()
    tiers = tax.get("sampling_tiers") or {}
    meta = tiers.get(str(tier)) or {}
    picked = select_chapters(all_nos, tier, spec)
    return {
        "tier": str(tier),
        "tier_label": meta.get("label", f"{tier} 章"),
        "rule": meta.get("rule", ""),
        "can_conclude": meta.get("can_conclude") or [],
        "forbidden": meta.get("forbidden") or [],
        "total_chapters": len(all_nos),
        "selected_chapters": picked,
        "selected_count": len(picked),
        "explicit_chapters": bool(spec),
        "source": pd_info.get("source", ""),
        "origin_verified": bool(pd_info.get("source_exists")),
    }


def _hits(text: str, words: Iterable[str]) -> int:
    return sum((text or "").count(w) for w in dict.fromkeys(w for w in words if w))


def _find_sent(text: str, words: Iterable[str], limit: int = 30) -> str:
    ws = [w for w in words if w]
    for s in _sentences(text):
        if any(w in s for w in ws):
            return _cut(s, limit)
    return ""


def _count_cue_sents(sents: List[str], cues: Iterable[str]) -> int:
    ws = [w for w in cues if w]
    if not ws:
        return 0
    return sum(1 for s in sents if any(w in s for w in ws))


def _ending_block(text: str) -> str:
    ps = _paras(text)
    if not ps:
        return ""
    # 取最后两段，兼顾“动作句 + 短句断章”
    return "\n".join(ps[-2:]) if len(ps) >= 2 else ps[-1]


def classify_hook(text: str, tax: Dict[str, Any]) -> Dict[str, Any]:
    ending = _ending_block(text)
    tail = re.sub(r"\s+", "", ending)[-90:]
    quotes = [m.group(1) or m.group(2) or "" for m in DIALOGUE_RE.finditer(ending)]
    last_quote = quotes[-1] if quotes else ""
    hooks = {h["code"]: h for h in tax.get("hooks") or []}

    def has(code: str, src: str = tail) -> bool:
        return any(w in src for w in (hooks.get(code, {}).get("cues") or []))

    code, conf, basis = "H8", 0.35, "章末未命中强钩子线索"
    if last_quote and has("H2", last_quote):
        code, conf, basis = "H2", 0.6, "章末台词命中反转/揭露词"
    elif has("H1"):
        code, conf, basis = "H1", 0.55, "章末出现危机/威胁/追杀线索"
    elif has("H7"):
        code, conf, basis = "H7", 0.5, "章末出现新问题/急报/来人线索"
    elif has("H4"):
        code, conf, basis = "H4", 0.5, "章末出现身份/信物/真相揭露线索"
    elif has("H5"):
        code, conf, basis = "H5", 0.45, "章末把结果延后到下一章"
    elif has("H3") or (tail and tail[-1:] not in "。！？!?…"):
        code, conf, basis = "H3", 0.45, "章末停在动作/未完成句"
    elif has("H6"):
        code, conf, basis = "H6", 0.45, "章末停在情绪动作/沉默"
    h = hooks.get(code) or {"code": code, "name": "", "label": code, "icon": ""}
    last_sent = _sentences(ending)[-1] if _sentences(ending) else ending
    return {"code": code, "name": h.get("name", ""), "label": h.get("label", code), "icon": h.get("icon", ""),
            "quote": _cut(last_sent, 30), "confidence": conf, "basis": basis, "source": "auto"}


def _scene_split(text: str, policy_scene_cues: List[str]) -> List[Dict[str, Any]]:
    paras = _paras(text)
    if not paras:
        return []
    cues = list(dict.fromkeys(SCENE_INTRO_CUES + (policy_scene_cues or [])))
    scenes: List[List[str]] = [[]]
    sep_kind: List[str] = [""]
    for p in paras:
        is_shift = any(c in p[:28] for c in cues) and scenes[-1]
        if is_shift:
            scenes.append([p])
        else:
            scenes[-1].append(p)
    out: List[Dict[str, Any]] = []
    for i, ps in enumerate(scenes, 1):
        if not ps:
            continue
        out.append({"scene_id": f"S{i}", "paras": ps, "text": "\n".join(ps)})
    return out


def _classify_transition(cur: str, nxt: str, all_names: List[str], policy: Dict[str, Any]) -> Dict[str, Any]:
    first = _sentences(nxt)[0] if _sentences(nxt) else nxt[:40]
    last = _sentences(cur)[-1] if _sentences(cur) else cur[-40:]
    boundary = first + "\n" + last
    if any(c in first[:30] for c in TIME_CUES):
        return {"code": "T3", "name": "时间省略", "quality": "中性", "basis": "下一场景开头有时间省略词"}
    if any(w in first[:40] for w in ("原来", "其实", "据说", "后来", "话说", "且说")):
        return {"code": "T6", "name": "旁白交代", "quality": "说明味重", "basis": "转场由叙述者说明带出"}
    obj_cues = (policy.get("object_markers") if isinstance(policy.get("object_markers"), list) else []) or ["剑", "刀", "令牌", "信", "杯", "茶", "灯", "门", "衣", "卷轴", "地图", "药", "玉", "书", "碗", "粥", "伞", "簪"]
    if any(o in boundary for o in obj_cues):
        return {"code": "T4", "name": "器物勾连", "quality": "高级流畅", "basis": "场景边界出现器物/声音勾连词"}
    cur_names = [n for n in all_names[:30] if n in cur]
    nxt_names = [n for n in all_names[:30] if n in nxt]
    if cur_names and nxt_names and cur_names[0] not in nxt_names[:2] and nxt_names[0] not in cur_names[:2]:
        return {"code": "T5", "name": "视角接力", "quality": "高级流畅", "basis": "下一场景主要人物切换"}
    if "\n\n" in cur + "\n\n" + nxt or len(_paras(cur)) > 1:
        return {"code": "T2", "name": "空行", "quality": "中性", "basis": "空行/分段切换"}
    return {"code": "T1", "name": "硬切", "quality": "中性", "basis": "直接切新场景"}


def code_scenes(text: str, chapter_no: int, chapter_type: str, hook: Dict[str, Any], all_names: List[str],
                policy: Dict[str, Any], tax: Dict[str, Any]) -> List[Dict[str, Any]]:
    policy_scene_cues = policy.get("scene_shift_cues") or []
    raw_scenes = _scene_split(text, policy_scene_cues)
    out: List[Dict[str, Any]] = []
    for i, sc in enumerate(raw_scenes):
        st = sc["text"]
        sents = _sentences(st)
        conflict_sents = [s for s in sents if any(w in s for w in CONFLICT_CUES)]
        action_sents = [s for s in sents if any(v in s for v in ACTION_VERBS)]
        esc_chain = [_cut(s, 24) for s in (conflict_sents or action_sents)[:5]]
        turn = _find_sent(st, TWIST_CUES + ["却", "但", "直到", "突然"], 30)
        cost_q = _find_sent(st, policy.get("cost_lexicon") or [], 30)
        exit_q = _cut(sents[-1], 30) if sents else ""
        names_here = [n for n in all_names if n in st][:4]
        participants = names_here
        combat_strong = ["打", "杀", "拳", "刀", "剑", "血", "格挡", "招式", "攻", "劈", "刺", "砍", "斩", "踹"]
        combat_like = (sum(1 for w in combat_strong if w in st) >= 2) and (len(conflict_sents) + len(action_sents) >= 2)
        if i + 1 < len(raw_scenes):
            tr = _classify_transition(st, raw_scenes[i + 1]["text"], all_names, policy)
        elif i > 0:
            tr = {"code": "T1", "name": "—", "quality": "", "basis": "章末"}
        else:
            tr = {"code": "T1", "name": "—", "quality": "", "basis": "单场景"}
        out.append({
            "scene_id": f"C{chapter_no:04d}-S{i + 1}",
            "scene_index": i + 1,
            "chars": _nonspace(st),
            "participants": participants,
            "goal_candidate": _find_sent(st, ["要", "想", "打算", "必须", "决定", "不能", "希望", "得去"], 30),
            "obstacle_candidate": _cut(conflict_sents[0], 30) if conflict_sents else "",
            "escalation_chain": esc_chain,
            "turning_point_candidate": turn,
            "cost_candidate": cost_q,
            "exit_state_candidate": exit_q,
            "transition": tr,
            "combat_like": combat_like,
            "source": "auto",
            "note": "六问为自动候选，必须人工读原文补定稿（目标/阻碍/升级链≥3级/转折原句/代价/退出状态）",
        })
    return out


def compute_l4(texts: List[str], chapter_nos: List[int], tax: Dict[str, Any]) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    import style_gap as sg
    policy = sg._policy()
    raw = "\n".join(texts)
    total = max(1, _nonspace(raw))
    sents = _sentences(raw)
    lens = [_nonspace(s) for s in sents if _nonspace(s) > 0]
    paras = _paras(raw)
    para_lens = [_nonspace(p) for p in paras if _nonspace(p) > 0]
    dlg_matches = list(DIALOGUE_RE.finditer(raw))
    dlg_segs = [(m.group(1) or m.group(2) or "").strip() for m in dlg_matches]
    dlg_chars = sum(_nonspace(x) for x in dlg_segs)
    dialogue_ratio = dlg_chars / total
    # 对白标签比例（单独给，不混进对白占比）
    tag_hits = 0
    for m in dlg_matches:
        side = raw[max(0, m.start() - 20):m.start()] + raw[m.end():m.end() + 20]
        if re.search(r"[说道问答喊叫笑吼骂叹][：:，,]?", side):
            tag_hits += 1
    punct = {
        "comma_per_1000": round((raw.count("，") + raw.count(",")) * 1000 / total, 2),
        "dash_per_1000": round(len(re.findall(r"——|—|--", raw)) * 1000 / total, 2),
        "ellipsis_per_1000": round(len(re.findall(r"…+|\.{3,}", raw)) * 1000 / total, 2),
        "exclamation_per_1000": round((raw.count("！") + raw.count("!")) * 1000 / total, 2),
        "question_per_1000": round((raw.count("？") + raw.count("?")) * 1000 / total, 2),
    }
    lex = policy.get("sensory_lexicon") or {}
    sense_counts = {k: _hits(raw, ws) for k, ws in lex.items()}
    stotal = sum(sense_counts.values()) or 1
    sense_shares = {k: round(v / stotal, 3) for k, v in sense_counts.items()}
    mod_chars = sum(len(w) * raw.count(w) for w in dict.fromkeys(MODIFIER_WORDS))
    mod_density = round(mod_chars / total, 4)
    verbs = Counter()
    for v in dict.fromkeys(VERB_PROXY):
        c = raw.count(v)
        if c:
            verbs[v] = c
    # 句式模板：按开场 / 转折 / 动作 / 收束四类抽 ≤30 字原句
    templates: List[Dict[str, Any]] = []
    seen_q = set()

    def add_tpl(cat: str, ch: int, sent: str) -> None:
        q = _cut(sent, 30)
        if len(q) < 4 or q in seen_q:
            return
        seen_q.add(q)
        templates.append({"category": cat, "chapter_no": ch, "quote": q,
                          "test": "替换人名地名后仍能认出作者语感，才算抓准指纹"})
    for ch, t in zip(chapter_nos, texts):
        ss = _sentences(t)
        for s in ss[:1]:
            add_tpl("开场", ch, s)
        for s in ss:
            if any(w in s for w in ("却", "但", "直到", "偏偏", "然而", "可")):
                add_tpl("转折", ch, s)
            if any(v in s for v in ACTION_VERBS):
                add_tpl("动作", ch, s)
        if ss:
            add_tpl("收束", ch, ss[-1])
    buckets = {"开场": [], "转折": [], "动作": [], "收束": []}
    for x in templates:
        if len(buckets[x["category"]]) < 3:
            buckets[x["category"]].append(x)
    picked_tpl: List[Dict[str, Any]] = []
    for cat in ("开场", "转折", "动作", "收束"):
        picked_tpl.extend(buckets[cat][:3 if cat != "开场" else 2])
    picked_tpl = picked_tpl[:10]
    l4 = {
        "scope": "对抽样章节合并统计（固定口径）",
        "chars": total,
        "sentences": len(lens),
        "avg_sentence_chars": round(statistics.mean(lens), 2) if lens else 0.0,
        "short_ratio": round(sum(1 for n in lens if n <= 12) / len(lens), 3) if lens else 0.0,
        "long_ratio": round(sum(1 for n in lens if n >= 30) / len(lens), 3) if lens else 0.0,
        "para_chars_median": round(statistics.median(para_lens), 1) if para_lens else 0.0,
        "para_chars_max": max(para_lens) if para_lens else 0,
        "single_sentence_para_ratio": round(sum(1 for p in paras if len(_sentences(p)) <= 1) / max(1, len(paras)), 3),
        "dialogue_ratio": round(dialogue_ratio, 3),
        "dialogue_segments": len(dlg_segs),
        "tag_ratio": round(tag_hits / max(1, len(dlg_matches)), 3),
        "punctuation_per_1000": punct,
        "sensory_shares": sense_shares,
        "sensory_counts": sense_counts,
        "modifier_density": mod_density,
        "modifier_note": "程度/修饰词表按字数占比近似，代理口径",
        "verb_top": [{"verb": k, "count": v} for k, v in verbs.most_common(15)],
        "verb_note": "固定动词词表计数，不做分词，代理口径",
        "definitions": tax.get("l4_metrics"),
    }
    return l4, picked_tpl


def analyze_chapter(row: Dict[str, Any], tax: Dict[str, Any], policy: Dict[str, Any],
                    entity_names: List[str], seen_entities: set) -> Dict[str, Any]:
    text = str(row.get("text") or "")
    no = int(row.get("chapter_no") or 0)
    title = str(row.get("title") or "")
    total = max(1, _nonspace(text))
    sents = _sentences(text)
    dlg_matches = list(DIALOGUE_RE.finditer(text))
    dlg_segs = [(m.group(1) or m.group(2) or "").strip() for m in dlg_matches]
    dlg_chars = sum(_nonspace(x) for x in dlg_segs)
    dialogue_ratio = round(dlg_chars / total, 3)
    found_names = [n for n in entity_names if n and n in text]
    new_names = [n for n in found_names if n not in seen_entities][:8]
    for n in found_names:
        seen_entities.add(n)

    type_hits: Dict[str, int] = {}
    type_cues: Dict[str, List[str]] = {}
    for t in tax.get("chapter_types") or []:
        type_hits[t["code"]] = _count_cue_sents(sents, t.get("cues") or [])
    info_sent = _find_sent(text, next((t.get("cues") for t in tax["chapter_types"] if t["code"] == "IN"), []), 30)
    info_ok = bool(info_sent) or bool(new_names)
    zero_info = not info_ok

    # 章型启发式
    scores = {code: float(hits) for code, hits in type_hits.items()}
    tw_bonus = 1.2 if (type_hits.get("TW", 0) >= 1 and any(w in _ending_block(text) for w in TWIST_CUES)) else 0
    if tw_bonus:
        scores["TW"] = scores.get("TW", 0) + tw_bonus
    if type_hits.get("PA", 0) >= 2 and type_hits.get("PA", 0) >= type_hits.get("CF", 0):
        scores["PA"] += 0.8
    if type_hits.get("TR", 0) >= 1 and max(type_hits.get("CF", 0), type_hits.get("PA", 0), type_hits.get("TW", 0), type_hits.get("EM", 0)) == 0:
        scores["TR"] += 0.5
    best = max(scores.items(), key=lambda kv: (kv[1], -["IN", "CF", "PA", "TR", "EM", "TW"].index(kv[0])))
    if best[1] <= 0:
        type_code = "TR"
        type_conf = 0.3
        type_basis = "各类词表均未命中，默认过渡章（需人工确认）"
    elif best[1] < 1.5 and best[0] == "TR":
        type_code = "TR"
        type_conf = 0.35
        type_basis = "弱过渡线索，需人工确认"
    else:
        type_code = best[0]
        type_conf = round(min(0.65, 0.38 + 0.07 * best[1]), 2)
        parts = [f"{c} {h}句" for c, h in sorted(type_hits.items(), key=lambda kv: -kv[1]) if h]
        type_basis = "词表命中：" + "、".join(parts)
    tmap = {t["code"]: t for t in tax.get("chapter_types") or []}
    ti = tmap.get(type_code) or {}
    hook = classify_hook(text, tax)

    conflict_sent = _find_sent(text, CONFLICT_CUES, 30)
    goal_sent = _find_sent(text, ["要", "想", "打算", "必须", "决定", "不能", "希望", "得去"], 30)
    action_sent = _find_sent(text, ACTION_VERBS, 30)
    result_sent = _find_sent(text, PAYOFF_CUES + ["输", "败", "死", "受伤", "离开", "答应", "拒绝"], 30)
    info_increment = info_sent or (("新实体：" + "、".join(new_names[:5])) if new_names else "")
    six = {
        "goal": goal_sent, "obstacle": conflict_sent, "action": action_sent, "result": result_sent,
        "info_increment": info_increment, "hook": hook.get("quote", ""),
    }
    scenes = code_scenes(text, no, type_code, hook, entity_names, policy, tax)
    return {
        "chapter_no": no,
        "title": title,
        "chars": total,
        "sentences": len(sents),
        "dialogue_ratio": dialogue_ratio,
        "type": type_code,
        "type_name": ti.get("name", ""),
        "type_label": ti.get("label", type_code),
        "type_icon": ti.get("icon", ""),
        "type_confidence": type_conf,
        "type_basis": type_basis,
        "type_hits": type_hits,
        "type_source": "auto",
        "hook": hook,
        "zero_info": zero_info,
        "info_increment": info_increment,
        "new_entities": new_names,
        "six_elements": six,
        "scenes": scenes,
        "scene_count": len(scenes),
        "source": "auto",
    }


def _apply_manual(chapters: List[Dict[str, Any]], manual: Dict[str, Any], tax: Dict[str, Any], warnings: List[str]) -> None:
    by_no = {str(c["chapter_no"]): c for c in chapters}
    tmap = {t["code"]: t for t in tax.get("chapter_types") or []}
    hmap = {h["code"]: h for h in tax.get("hooks") or []}
    overrides = manual.get("chapter_overrides") if isinstance(manual.get("chapter_overrides"), dict) else {}
    for ch_key, ov in overrides.items():
        c = by_no.get(str(ch_key))
        if not c:
            warnings.append(f"人工卡章节 {ch_key} 不在本次抽样内，已忽略")
            continue
        if not isinstance(ov, dict):
            continue
        if ov.get("type"):
            code = str(ov["type"]).strip().upper()
            if code in tmap:
                c["type"] = code
                c["type_name"] = tmap[code].get("name", "")
                c["type_label"] = tmap[code].get("label", code)
                c["type_icon"] = tmap[code].get("icon", "")
                c["type_source"] = "manual"
                c["type_confidence"] = 1.0
                c["type_basis"] = "人工卡覆盖"
            else:
                warnings.append(f"第 {ch_key} 章人工卡章型 {code} 不在 IN/CF/PA/TR/EM/TW 内，已忽略")
        if ov.get("hook"):
            hc = str(ov["hook"]).strip().upper()
            if hc in hmap:
                h = hmap[hc]
                c["hook"] = {**c["hook"], "code": hc, "name": h.get("name", ""), "label": h.get("label", hc),
                             "icon": h.get("icon", ""), "source": "manual", "confidence": 1.0, "basis": "人工卡覆盖"}
            else:
                warnings.append(f"第 {ch_key} 章人工卡钩子 {hc} 不在 H1–H8 内，已忽略")
        if "zero_info" in ov and isinstance(ov.get("zero_info"), bool):
            c["zero_info"] = ov["zero_info"]
        if ov.get("info_increment"):
            c["info_increment"] = str(ov["info_increment"])
            c["six_elements"]["info_increment"] = c["info_increment"]
            if not c["zero_info"]:
                pass
        if isinstance(ov.get("six_elements"), dict):
            for k in ("goal", "obstacle", "action", "result", "info_increment", "hook"):
                if ov["six_elements"].get(k):
                    c["six_elements"][k] = str(ov["six_elements"][k])
        if isinstance(ov.get("scene_overrides"), dict):
            smap = {s["scene_id"]: s for s in c.get("scenes") or []}
            idx = {s["scene_index"]: s for s in c.get("scenes") or []}
            for sk, sv in ov["scene_overrides"].items():
                if not isinstance(sv, dict):
                    continue
                target = smap.get(str(sk)) or idx.get(int(sk) if str(sk).isdigit() else -1)
                if not target:
                    warnings.append(f"第 {ch_key} 章场景覆盖 {sk} 未找到，已忽略")
                    continue
                for k in ("goal_candidate", "obstacle_candidate", "turning_point_candidate", "cost_candidate", "exit_state_candidate"):
                    if sv.get(k):
                        target[k] = str(sv[k])
                if isinstance(sv.get("escalation_chain"), list):
                    target["escalation_chain"] = [str(x) for x in sv["escalation_chain"]]
                if sv.get("transition"):
                    tc = str(sv["transition"]).strip().upper()
                    tr_map = {t["code"]: t for t in tax.get("transitions") or []}
                    if tc in tr_map:
                        target["transition"] = {**target.get("transition", {}), **tr_map[tc], "basis": "人工卡覆盖", "source": "manual"}
                target["source"] = "manual"


def _summary(chapters: List[Dict[str, Any]], l4: Dict[str, Any], tax: Dict[str, Any]) -> Dict[str, Any]:
    tmap = {t["code"]: t for t in tax.get("chapter_types") or []}
    hmap = {h["code"]: h for h in tax.get("hooks") or []}
    trmap = {t["code"]: t for t in tax.get("transitions") or []}
    n = len(chapters)
    tc = Counter(c["type"] for c in chapters)
    hc = Counter(c["hook"]["code"] for c in chapters)
    zc = sum(1 for c in chapters if c.get("zero_info"))
    # 连续 H8（编码序列）
    max_h8 = cur = 0
    for c in sorted(chapters, key=lambda x: x["chapter_no"]):
        if c["hook"]["code"] == "H8":
            cur += 1
            max_h8 = max(max_h8, cur)
        else:
            cur = 0
    all_scenes: List[Dict[str, Any]] = []
    for c in chapters:
        all_scenes.extend(c.get("scenes") or [])
    scene_chars = [s["chars"] for s in all_scenes if s.get("chars")]
    mean_scene = round(statistics.mean(scene_chars), 1) if scene_chars else 0.0
    median_scene = round(statistics.median(scene_chars), 1) if scene_chars else 0.0
    if mean_scene and mean_scene < 400:
        band = "超快切（<400 字）"
    elif mean_scene <= 700:
        band = "快切型（400–700 字）"
    elif mean_scene < 1200:
        band = "中速型（700–1200 字）"
    elif mean_scene <= 2000:
        band = "深耕型（1200–2000 字）"
    else:
        band = "超深耕（>2000 字）"
    tcnt = Counter((s.get("transition") or {}).get("code", "T1") for s in all_scenes[:-1] if s.get("transition", {}).get("code") != "—")
    combat_chars = sum(s["chars"] for s in all_scenes if s.get("combat_like"))
    total_chars = sum(c["chars"] for c in chapters) or 1
    return {
        "sampled_chapters": n,
        "sampled_chars": total_chars,
        "chapter_types": [{"code": k, "name": tmap.get(k, {}).get("name", ""), "label": tmap.get(k, {}).get("label", k),
                           "icon": tmap.get(k, {}).get("icon", ""), "count": v, "share": round(v / max(1, n), 3)}
                          for k, v in sorted(tc.items(), key=lambda kv: -kv[1])],
        "chapter_type_top": tc.most_common(1)[0][0] if tc else "",
        "hooks": [{"code": k, "name": hmap.get(k, {}).get("name", ""), "label": hmap.get(k, {}).get("label", k),
                   "icon": hmap.get(k, {}).get("icon", ""), "count": v, "share": round(v / max(1, n), 3)}
                  for k, v in sorted(hc.items(), key=lambda kv: -kv[1])],
        "zero_info_chapters": [c["chapter_no"] for c in chapters if c.get("zero_info")],
        "zero_info_count": zc,
        "zero_info_ratio": round(zc / max(1, n), 3),
        "consecutive_h8_max": max_h8,
        "consecutive_scope": "编码序列（full 档为全书连续；抽样档仅作线索）",
        "scenes": {
            "total": len(all_scenes),
            "mean_chars": mean_scene,
            "median_chars": median_scene,
            "stay_band": band,
            "transitions": [{"code": k, "name": trmap.get(k, {}).get("name", ""), "label": trmap.get(k, {}).get("label", k),
                             "count": v, "share": round(v / max(1, sum(tcnt.values())), 3)}
                            for k, v in tcnt.most_common()],
            "combat_scene_ratio": round(combat_chars / total_chars, 3),
            "combat_note": "以含冲突/动作升级链的场景估算，代理口径",
        },
        "l4": l4,
    }


def _validation(plan: Dict[str, Any], summary: Dict[str, Any], manual: Dict[str, Any], previous: Optional[Dict[str, Any]],
                tax: Dict[str, Any]) -> Dict[str, Any]:
    rules = tax.get("validation_rules") or {}
    vman = manual.get("validation") if isinstance(manual.get("validation"), dict) else {}
    checks: List[Dict[str, Any]] = []
    zi = summary["zero_info_ratio"]
    zi_max = float(rules.get("zero_info_ratio_max") or 0.2)
    checks.append({"id": "zero_info_ratio", "name": "零增量章占比", "status": "pass" if zi <= zi_max else "fail",
                   "value": zi, "threshold": f"≤ {zi_max:.0%}", "note": rules.get("zero_info_note", "")})
    h8 = summary["consecutive_h8_max"]
    h8_max = int(rules.get("consecutive_h8_max") or 2)
    checks.append({"id": "consecutive_h8", "name": "连续无钩子章", "status": "pass" if h8 <= h8_max else "fail",
                   "value": h8, "threshold": f"≤ {h8_max}", "note": rules.get("consecutive_h8_note", "")})
    # 反例章
    ce = vman.get("counterexample") if isinstance(vman.get("counterexample"), dict) else {}
    ce_results = ce.get("results") if isinstance(ce.get("results"), list) else []
    if ce_results:
        explained = sum(1 for x in ce_results if x in (True, 1, "1", "true", "符合", "yes"))
        rate = explained / max(1, len(ce_results))
        pass_ce = rate >= float(rules.get("counterexample_explain_min") or 0.8)
        checks.append({"id": "counterexample", "name": "反例章检验", "status": "pass" if pass_ce else "fail",
                       "value": round(rate, 3), "threshold": f"≥ {float(rules.get('counterexample_explain_min') or 0.8):.0%}",
                       "note": rules.get("counterexample_note", "")})
    else:
        checks.append({"id": "counterexample", "name": "反例章检验", "status": "todo", "value": None, "threshold": "≥ 80%",
                       "note": "人工卡 validation.counterexample.results 填 3 个 true/false（另抽 3 章反例）"})
    # 删改测试
    dt = str(vman.get("deletion_test") or "").strip()
    checks.append({"id": "deletion_test", "name": "删改测试", "status": "pass" if dt else "todo", "value": dt,
                   "threshold": "记录删改结论", "note": "删疑似关键段后节奏塌不塌、信息断不断；记录冗余度结论"})
    # 双盲复拆
    dev_max = float(rules.get("double_run_deviation_max") or 0.1)
    if previous and isinstance(previous.get("l4"), dict):
        keys = ["avg_sentence_chars", "short_ratio", "long_ratio", "dialogue_ratio", "single_sentence_para_ratio"]
        devs = []
        for k in keys:
            a = summary["l4"].get(k)
            b = previous["l4"].get(k)
            if isinstance(a, (int, float)) and isinstance(b, (int, float)):
                devs.append({"metric": k, "current": a, "previous": b, "deviation": round(abs(a - b) / max(abs(b), 1e-6), 4)})
        if devs:
            worst = max(devs, key=lambda x: x["deviation"])
            checks.append({"id": "double_run", "name": "双盲复拆偏差", "status": "pass" if worst["deviation"] <= dev_max else "fail",
                           "value": worst["deviation"], "threshold": f"≤ {dev_max:.0%}", "worst": worst, "details": devs,
                           "note": rules.get("double_run_note", "")})
    else:
        checks.append({"id": "double_run", "name": "双盲复拆偏差", "status": "todo", "value": None, "threshold": "≤ 10%",
                       "note": "隔三天对同一批章重跑，用 --previous 传入上次 coding-report.json 自动比对"})
    # 原文核验
    checks.append({"id": "source_recheck", "name": "原文抽样已读取", "status": "pass" if plan.get("origin_verified") else "fail",
                   "value": bool(plan.get("origin_verified")), "threshold": "必须读原文", "note": "二手拆解稿结论必须回原文重核"})
    # 抽样档位提醒
    tier = str(plan.get("tier"))
    checks.append({"id": "sample_tier", "name": "抽样档位纪律", "status": "info", "value": f"tier={tier}",
                   "threshold": "按档位说话", "note": f"本档可下结论：{'；'.join(plan.get('can_conclude') or [])}；禁止：{'；'.join(plan.get('forbidden') or [])}"})
    fails = [c for c in checks if c["status"] == "fail"]
    todos = [c for c in checks if c["status"] == "todo"]
    return {"checks": checks, "fail_count": len(fails), "todo_count": len(todos),
            "all_passed": len(fails) == 0 and len(todos) == 0}


def build_report(target: str, tier: str = "10", chapters_spec: str = "", out: Optional[str] = None,
                 manual_path: Optional[str] = None, label: str = "", previous_path: str = "") -> Dict[str, Any]:
    import style_gap as sg
    tax = _taxonomy()
    policy = sg._policy()
    pd_info = _resolve_project(target)
    out_dir = Path(out).expanduser().resolve() if out else (Path(pd_info["deep_dive"]) / "coding")
    if not manual_path:
        amp = out_dir / "coding-manual.json"
        if amp.is_file():
            manual_path = str(amp)
    manual: Dict[str, Any] = {}
    if manual_path:
        mp = Path(manual_path).expanduser().resolve()
        if not mp.is_file():
            raise CodingError(f"找不到人工卡：{mp}")
        rawm = _load_json(mp, None)
        if not isinstance(rawm, dict):
            raise CodingError(f"人工卡不是 JSON 对象：{mp}")
        manual = rawm
    previous = _load_json(Path(previous_path).expanduser().resolve(), None) if previous_path else None
    warnings: List[str] = []
    source = pd_info.get("source") or ""
    rows_by_no: Dict[int, Dict[str, Any]] = {}
    all_nos: List[int] = []
    if source and Path(source).exists():
        try:
            _files, rows = bs.load_book([source])
            for r in rows:
                no = int(r.get("chapter_no") or 0)
                if no and no not in rows_by_no:
                    rows_by_no[no] = r
            all_nos = sorted(rows_by_no)
        except Exception as e:
            warnings.append(f"读取源文失败（{e}），所有编码留空")
    if not all_nos:
        warnings.append("源文不可读或未识别到章节；无法自动编码，请恢复源文或用人工卡填写")
        plan = {"tier": str(tier), "tier_label": f"{tier} 章", "rule": "", "can_conclude": [], "forbidden": [],
                "total_chapters": 0, "selected_chapters": [], "selected_count": 0, "explicit_chapters": bool(chapters_spec),
                "source": source, "origin_verified": False}
    else:
        plan = sampling_plan(pd_info, all_nos, str(tier), chapters_spec)
    picked_rows = [rows_by_no[n] for n in plan["selected_chapters"] if n in rows_by_no]
    # 实体名表（用于新实体与视角接力；最多取前 80 个）
    ents = (pd_info.get("entity_index") or {}).get("entities") or []
    entity_names: List[str] = []
    for e in ents:
        if isinstance(e, dict):
            nm = str(e.get("name") or "").strip()
            if 2 <= len(nm) <= 8 and nm not in entity_names:
                entity_names.append(nm)
    entity_names = sorted(entity_names, key=lambda n: -len(n))[:80]
    chapters: List[Dict[str, Any]] = []
    seen_entities: set = set()
    for r in picked_rows:
        chapters.append(analyze_chapter(r, tax, policy, entity_names, seen_entities))
    if manual:
        _apply_manual(chapters, manual, tax, warnings)
    # L4 只统计最终抽样正文
    texts = [str(r.get("text") or "") for r in picked_rows]
    l4, templates = compute_l4(texts, [int(r.get("chapter_no") or 0) for r in picked_rows], tax)
    summary = _summary(chapters, l4, tax)
    validation = _validation(plan, summary, manual, previous, tax)
    if summary["zero_info_ratio"] > float((tax.get("validation_rules") or {}).get("zero_info_ratio_max", 0.2)):
        warnings.append(f"零增量章占比 {summary['zero_info_ratio']:.1%} 超过 20% 警戒线；自动判定为候选，请回原文复核（或补人工卡）")
    if summary["consecutive_h8_max"] > 2:
        warnings.append(f"编码序列连续无钩子章 {summary['consecutive_h8_max']} 章（>2），抽样档位仅作线索，建议看全书或补 30 章")
    if str(tier) == "3":
        warnings.append("当前 tier=3 只够定性抓气味，禁止下“全书节奏如此”的结论；找规律请升到 tier=10/30")
    cp = (manual.get("validation") or {}).get("counterexample") if isinstance(manual.get("validation"), dict) else None
    if cp:
        pass
    for c in validation["checks"]:
        if c["status"] == "fail":
            warnings.append(f"门禁未过：{c['name']}（{c['value']}，阈值 {c['threshold']}）")
    rep: Dict[str, Any] = {
        "schema": SCHEMA,
        "version": VERSION,
        "tool": "deep_coding.py",
        "skill_version": "3.27.0",
        "generated_at": _now(),
        "label": (label or pd_info["label"] or "").strip(),
        "project_dir": pd_info.get("project_dir", ""),
        "deep_dive": pd_info.get("deep_dive", ""),
        "source_name": Path(source).name if source else "",
        "sampling_plan": plan,
        "chapters": chapters,
        "summary": summary,
        "l4": l4,
        "sentence_templates": templates,
        "pitfalls": tax.get("pitfalls") or [],
        "worksheet_fields": tax.get("worksheet_fields") or [],
        "validation": validation,
        "manual": {"used": bool(manual), "path": str(Path(manual_path).expanduser().resolve()) if manual_path else ""},
        "previous": str(Path(previous_path).expanduser().resolve()) if previous_path else "",
        "warnings": warnings,
        "output_dir": str(out_dir),
    }
    return rep


def template() -> Dict[str, Any]:
    tax = _taxonomy()
    return {
        "schema": MANUAL_SCHEMA,
        "version": VERSION,
        "note": "只填要人工定稿的章节/场景/验证项；未填字段保留自动候选。章型只能 IN/CF/PA/TR/EM/TW，钩子只能 H1–H8，转场 T1–T6。",
        "chapter_overrides": {
            "1": {
                "type": "CF",
                "hook": "H1",
                "zero_info": False,
                "info_increment": "用一句话写清读者比上章多知道了什么",
                "scene_overrides": {
                    "1": {
                        "goal_candidate": "谁要什么（具体目标）",
                        "obstacle_candidate": "谁挡着",
                        "escalation_chain": ["试探", "逼问", "动手", "底牌", "代价"],
                        "turning_point_candidate": "转折点原句（≤30字）",
                        "cost_candidate": "付出的代价",
                        "exit_state_candidate": "退出状态：谁的位置改变了",
                        "transition": "T4"
                    }
                }
            }
        },
        "validation": {
            "counterexample": {"chapters": [], "results": []},
            "deletion_test": "",
            "double_run_note": ""
        },
        "notes": ""
    }


def _render_md(rep: Dict[str, Any]) -> str:
    plan = rep["sampling_plan"]
    s = rep["summary"]
    l4 = rep["l4"]
    L: List[str] = []
    L.append(f"# 四级粒度作业台 · {rep['label']}")
    L.append("")
    L.append(f"> deep_coding.py v{rep['version']}（Skill v{rep['skill_version']}） · {rep['generated_at']}（北京时间）")
    L.append(f"> 抽样档位：tier {plan.get('tier')}（{plan.get('tier_label')}）｜选中 {plan.get('selected_count')} 章 / 共 {plan.get('total_chapters')} 章｜抽样章：{plan.get('selected_chapters')}")
    L.append(f"> 抽样纪律：可下结论——{'；'.join(plan.get('can_conclude') or [])}；禁止——{'；'.join(plan.get('forbidden') or [])}")
    L.append("")
    L.append("## 结论速览")
    L.append("")
    L.append(f"- 章型 Top：{s['chapter_types'][0]['label'] if s['chapter_types'] else '—'}（占比 {s['chapter_types'][0]['share'] if s['chapter_types'] else 0}）")
    L.append(f"- 零增量章：{s['zero_info_count']} / {s['sampled_chapters']}（{s['zero_info_ratio']:.1%}，警戒 ≤20%）")
    L.append(f"- 连续无钩子章（编码序列）：{s['consecutive_h8_max']} 章（警戒 ≤2）")
    L.append(f"- 场景停留均值：{s['scenes']['mean_chars']} 字（{s['scenes']['stay_band']}）｜场景数 {s['scenes']['total']}")
    L.append(f"- L4 句长：均长 {l4['avg_sentence_chars']} 字｜短句 {l4['short_ratio']:.0%}｜长句 {l4['long_ratio']:.0%}｜对白 {l4['dialogue_ratio']:.0%}")
    if rep["warnings"]:
        L.append("- 提醒：" + "；".join(rep["warnings"][:10]))
    L.append("")
    L.append("## 章型配方（6 型）")
    L.append("")
    L.append("| 章型 | 数量 | 占比 |")
    L.append("|---|---|---|")
    for x in s["chapter_types"]:
        L.append(f"| {x['icon']} {x['label']} | {x['count']} | {x['share']:.0%} |")
    L.append("")
    L.append("## 章末钩子分布（H1–H8）")
    L.append("")
    L.append("| 钩子 | 数量 | 占比 |")
    L.append("|---|---|---|")
    for x in s["hooks"]:
        L.append(f"| {x['icon']} {x['label']} | {x['count']} | {x['share']:.0%} |")
    L.append("")
    L.append("## L2 章节编码表")
    L.append("")
    L.append("| 章 | 标题 | 字数 | 章型 | 钩子 | 零增量 | 信息增量候选 | 场景数 |")
    L.append("|---|---|---|---|---|---|---|---|")
    for c in rep["chapters"]:
        L.append(f"| {c['chapter_no']} | {c['title']} | {c['chars']} | {c['type_label']} | {c['hook']['label']} | {'⚠️ 是' if c['zero_info'] else '否'} | {c['info_increment'] or '—'} | {c['scene_count']} |")
    L.append("")
    L.append("## 场景停留与转场")
    L.append("")
    L.append(f"- 平均场景字数：{s['scenes']['mean_chars']}｜中位数：{s['scenes']['median_chars']}｜分型：{s['scenes']['stay_band']}")
    L.append(f"- 战斗/动作升级场景估算占比：{s['scenes']['combat_scene_ratio']:.1%}（代理口径）")
    for x in s["scenes"]["transitions"]:
        L.append(f"- {x['label']}：{x['count']} 次（{x['share']:.0%}）")
    L.append("")
    L.append("## L4 句段精算（固定口径）")
    L.append("")
    L.append(f"- 平均句长：{l4['avg_sentence_chars']} 字（按句号/问号/叹号切句，不按逗号）")
    L.append(f"- 短句（≤12字）：{l4['short_ratio']:.1%}｜长句（≥30字）：{l4['long_ratio']:.1%}")
    L.append(f"- 对白占比：{l4['dialogue_ratio']:.1%}（引号内字数/正文总字数，标签不计入对白）；标签比例 {l4['tag_ratio']:.1%}")
    L.append(f"- 单段字数中位数：{l4['para_chars_median']}｜最大：{l4['para_chars_max']}｜单句成段：{l4['single_sentence_para_ratio']:.1%}")
    p = l4["punctuation_per_1000"]
    L.append(f"- 标点/千字：逗号 {p['comma_per_1000']}｜短横 {p['dash_per_1000']}｜省略号 {p['ellipsis_per_1000']}｜叹号 {p['exclamation_per_1000']}｜问号 {p['question_per_1000']}")
    L.append(f"- 感官配比：{l4['sensory_shares']}（词表代理）")
    L.append(f"- 修饰密度：{l4['modifier_density']}（{l4['modifier_note']}）")
    L.append("- 高频动词 Top： " + "、".join(f"{x['verb']}×{x['count']}" for x in l4["verb_top"][:12]))
    L.append("")
    L.append("## 句式模板库（10 句，≤30 字）")
    L.append("")
    for i, x in enumerate(rep["sentence_templates"], 1):
        L.append(f"{i}. 【{x['category']}】第{x['chapter_no']}章：“{x['quote']}”")
    L.append("")
    L.append("> 判定：把人名地名替换掉，若这 10 句仍让人一眼认出是那位作者，说明指纹抓准了。")
    L.append("")
    L.append("## 反证与验证门禁")
    L.append("")
    L.append("| 检查 | 状态 | 值 | 阈值 | 说明 |")
    L.append("|---|---|---|---|---|")
    for ck in rep["validation"]["checks"]:
        L.append(f"| {ck['name']} | {ck['status']} | {ck.get('value') if ck.get('value') is not None else '—'} | {ck['threshold']} | {ck.get('note', '')} |")
    L.append("")
    L.append("## 八个常见拆解陷阱")
    L.append("")
    for p in rep["pitfalls"]:
        L.append(f"- **{p['name']}**：{p['fix']}")
    L.append("")
    return "\n".join(L)


def _render_html(rep: Dict[str, Any]) -> str:
    plan = rep["sampling_plan"]
    s = rep["summary"]
    l4 = rep["l4"]
    tmap = {x["code"]: x for x in s["chapter_types"]}
    hmap = {x["code"]: x for x in s["hooks"]}
    stats = [
        (str(s["sampled_chapters"]), f"抽样章 / 共 {plan.get('total_chapters')} 章"),
        (f"{s['zero_info_ratio']:.0%}", "零增量章占比（≤20%）"),
        (str(s["consecutive_h8_max"]), "连续 H8 / 无钩子"),
        (f"{l4['avg_sentence_chars']}", "平均句长（字）"),
        (f"{l4['dialogue_ratio']:.0%}", "对白占比（不含标签）"),
        (f"{s['scenes']['mean_chars']:.0f}", "场景均字数"),
    ]
    stats_html = "".join(f"<div class='stat'><b>{_esc(v)}</b><span>{_esc(k)}</span></div>" for v, k in stats)
    type_chips = "".join(
        f"<button class='fbtn' data-t='{_esc(x['code'])}'>{_esc(x['icon'])} {_esc(x['label'])} <em>{x['count']}</em></button>"
        for x in s["chapter_types"]
    )
    hook_chips = "".join(
        f"<button class='fbtn' data-h='{_esc(x['code'])}'>{_esc(x['icon'])} {_esc(x['label'])} <em>{x['count']}</em></button>"
        for x in s["hooks"]
    )
    rows_html: List[str] = []
    for c in rep["chapters"]:
        h = c["hook"]
        scenes_html = ""
        if c.get("scenes"):
            sc_cards = []
            for sc in c["scenes"]:
                tr = sc.get("transition") or {}
                chain = " → ".join(sc.get("escalation_chain") or []) or "—"
                sc_cards.append(
                    f"<div class='scene'><div class='shead'><b>{_esc(sc['scene_id'])}</b><span class='pill'>{sc['chars']} 字</span>"
                    f"<span class='pill tr'>{_esc(tr.get('label') or tr.get('code') or '—')}</span>"
                    + (f"<span class='pill manual'>人工</span>" if sc.get('source') == 'manual' else "")
                    + "</div>"
                    f"<div class='sq'><span>🎯 目标</span>{_esc(sc.get('goal_candidate') or '—')}</div>"
                    f"<div class='sq'><span>🚧 阻碍</span>{_esc(sc.get('obstacle_candidate') or '—')}</div>"
                    f"<div class='sq'><span>🪜 升级链</span>{_esc(chain)}</div>"
                    f"<div class='sq'><span>↩️ 转折</span>{_esc(sc.get('turning_point_candidate') or '—')}</div>"
                    f"<div class='sq'><span>💸 代价</span>{_esc(sc.get('cost_candidate') or '—')}</div>"
                    f"<div class='sq'><span>🚪 退出状态</span>{_esc(sc.get('exit_state_candidate') or '—')}</div></div>"
                )
            scenes_html = f"<details class='scenes'><summary>展开 {len(c['scenes'])} 个场景六问候选</summary>{''.join(sc_cards)}</details>"
        six = c.get("six_elements") or {}
        rows_html.append(
            f"<tr class='chaprow' data-type='{_esc(c['type'])}' data-hook='{_esc(h['code'])}'>"
            f"<td class='num'>{c['chapter_no']}</td><td>{_esc(c['title'])}</td><td class='num'>{c['chars']}</td>"
            f"<td><span class='chip type'>{_esc(c['type_label'])}</span>"
            + (f"<span class='pill manual'>人工</span>" if c.get('type_source') == 'manual' else "")
            + f"<div class='basis'>{_esc(c.get('type_basis', ''))}</div></td>"
            f"<td><span class='chip hook'>{_esc(h['label'])}</span>"
            + (f"<span class='pill manual'>人工</span>" if h.get('source') == 'manual' else "")
            + f"<div class='basis'>{_esc(h.get('basis', ''))}</div></td>"
            f"<td>{'⚠️ 是' if c['zero_info'] else '否'}</td>"
            f"<td><div class='basis'>{_esc(c.get('info_increment') or '—')}</div>"
            f"<details><summary>六要素候选</summary><div class='six'><div><b>目标</b>{_esc(six.get('goal') or '—')}</div><div><b>阻碍</b>{_esc(six.get('obstacle') or '—')}</div><div><b>动作</b>{_esc(six.get('action') or '—')}</div><div><b>结果</b>{_esc(six.get('result') or '—')}</div></div></details></td>"
            f"<td class='num'>{c['scene_count']}{scenes_html}</td></tr>"
        )
    checks_html = "".join(
        f"<div class='check {_esc(ck['status'])}'><div class='ckname'>{'✅' if ck['status']=='pass' else '❌' if ck['status']=='fail' else '⏳' if ck['status']=='todo' else 'ℹ️'} {_esc(ck['name'])}</div>"
        f"<div class='ckval'>{_esc(ck.get('value') if ck.get('value') is not None else '—')}</div>"
        f"<div class='ckth'>阈值：{_esc(ck.get('threshold'))}</div><div class='basis'>{_esc(ck.get('note', ''))}</div></div>"
        for ck in rep["validation"]["checks"]
    )
    template_json = json.dumps(template(), ensure_ascii=False, indent=2).replace("</", "<\\/")
    pend = l4["punctuation_per_1000"]
    tpl_html = "".join(
        f"<li><span class='tplcat'>{_esc(x['category'])}</span>第 {x['chapter_no']} 章：“{_esc(x['quote'])}”</li>"
        for x in rep["sentence_templates"]
    ) or "<li>抽样章节不足，未抽到合适句式模板</li>"
    pitfalls_html = "".join(f"<div class='pit'><b>{_esc(p['name'])}</b><span>{_esc(p['fix'])}</span></div>" for p in rep["pitfalls"])
    warn_html = ""
    if rep["warnings"]:
        warn_html = "<div class='warnbox'><b>⚠️ 提醒</b><ul>" + "".join(f"<li>{_esc(w)}</li>" for w in rep["warnings"]) + "</ul></div>"
    verb_html = "".join(f"<span class='vchip'>{_esc(x['verb'])}×{x['count']}</span>" for x in l4["verb_top"])
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>四级粒度作业台 · {_esc(rep['label'])}</title>
<style>
:root{{--ink:#1f2933;--muted:#6b7280;--line:#d9d2c3;--paper:#f6f2e8;--card:#fffdf8;--accent:#5b3a24;--gold:#a87932;--ok:#1f7a4d;--warn:#b45309;--bad:#b91c1c}}
*{{box-sizing:border-box}}body{{margin:0;background:linear-gradient(180deg,#f8f3e9,#efe7d8);color:var(--ink);font-family:"Noto Sans SC","PingFang SC","Microsoft YaHei",system-ui,sans-serif;line-height:1.7}}
.wrap{{max-width:1240px;margin:0 auto;padding:22px 16px 64px}}header{{background:linear-gradient(135deg,#1e1b16,#4d3a26 55%,#7a5a32);color:#fff8e8;border-radius:20px;padding:26px;box-shadow:0 14px 34px rgba(50,35,15,.22);position:relative;overflow:hidden}}header:after{{content:"🔬";position:absolute;right:24px;top:12px;font-size:76px;opacity:.13}}header h1{{margin:0 0 8px;font-size:26px}}header p{{margin:3px 0;font-size:13px;color:#eadfce}}
.stats{{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:9px;margin:14px 0}}.stat{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:10px 12px}}.stat b{{display:block;font-size:21px;color:var(--accent);line-height:1.3}}.stat span{{font-size:11.5px;color:var(--muted)}}
.panel{{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:18px;margin:14px 0;box-shadow:0 4px 14px rgba(90,60,25,.05)}}
h2{{margin:0 0 12px;font-size:18px;color:#4b2f1c;border-left:5px solid var(--gold);padding-left:10px}}
.plan{{display:grid;grid-template-columns:1.2fr 1fr 1fr;gap:10px;font-size:13px}}.plan>div{{background:#fbf7ee;border:1px solid #eadfce;border-radius:10px;padding:9px 11px}}.plan b{{display:block;color:#7c4a2d;font-size:12px;margin-bottom:3px}}
.warnbox{{background:#fff7e8;border:1px solid #f0c78a;border-left:5px solid #d97706;border-radius:10px;padding:10px 12px;font-size:13px;margin:10px 0}}.warnbox ul{{margin:6px 0 0;padding-left:18px}}
.toolbar{{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:8px 0}}.fbtn{{border:1px solid var(--line);background:#fff;border-radius:999px;padding:4px 10px;font-size:12px;cursor:pointer;color:#4b3a2d}}.fbtn.on{{background:#5b3a24;color:#fff;border-color:#5b3a24}}.fbtn em{{font-style:normal;opacity:.7;font-size:10.5px}}
.copybtn{{background:#e7b56b;color:#2b1b0e;border:0;border-radius:9px;padding:6px 12px;font-weight:800;cursor:pointer;font-size:12px;margin-left:auto}}
.tablewrap{{overflow-x:auto}}table{{width:100%;border-collapse:collapse;font-size:12.5px}}th,td{{padding:7px 8px;border-bottom:1px solid #eadfce;text-align:left;vertical-align:top}}th{{background:#f3eadb;color:#4b2f1c;position:sticky;top:0}}td.num{{text-align:center;white-space:nowrap}}
.chip{{display:inline-block;border-radius:999px;padding:1px 8px;font-size:11.5px;font-weight:700;white-space:nowrap}}.chip.type{{background:#fdecc8;color:#7c2d12}}.chip.hook{{background:#e0ecf8;color:#1e4e79}}.pill{{display:inline-block;border-radius:999px;padding:1px 7px;font-size:10.5px;background:#efe7d8;color:#5b4634;margin-left:4px}}.pill.manual{{background:#dcfce7;color:#166534}}.pill.tr{{background:#ede9fe;color:#5b21b6}}
.basis{{font-size:11.5px;color:#7a6a5a;margin-top:2px}}details summary{{cursor:pointer;color:var(--accent);font-size:12px;font-weight:600}}
.scenes{{margin-top:4px}}.scene{{background:#fbf7ee;border:1px solid #eadfce;border-radius:10px;padding:8px 10px;margin:6px 0;min-width:320px}}.shead{{display:flex;gap:4px;align-items:center;font-size:12px;flex-wrap:wrap}}.sq{{font-size:11.5px;margin:2px 0}}.sq span{{display:inline-block;min-width:66px;color:#8b5e34;font-weight:700}}
.six{{display:grid;grid-template-columns:1fr 1fr;gap:4px;font-size:11.5px;margin-top:4px}}.six b{{color:#8b5e34;margin-right:4px}}
.l4grid{{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:9px}}.l4cell{{background:#fbf7ee;border:1px solid #eadfce;border-radius:10px;padding:9px 11px}}.l4cell b{{display:block;font-size:18px;color:#7c4a2d}}.l4cell span{{font-size:11.5px;color:var(--muted)}}
.vchips{{display:flex;flex-wrap:wrap;gap:5px;margin:8px 0}}.vchip{{background:#f1e7d8;border-radius:6px;padding:2px 7px;font-size:11.5px}}
.check{{border:1px solid var(--line);border-radius:10px;padding:9px 11px;margin:6px 0;display:grid;grid-template-columns:1.1fr .5fr 1fr 2fr;gap:8px;align-items:center;font-size:12.5px}}.check.pass{{border-left:5px solid var(--ok);background:#f2fbf5}}.check.fail{{border-left:5px solid var(--bad);background:#fff4f2}}.check.todo{{border-left:5px solid var(--warn);background:#fffaf0}}.check.info{{border-left:5px solid #2c5f8a;background:#f4f9fd}}.ckname{{font-weight:700}}.ckval{{font-weight:700;color:#7c2d12}}.ckth{{color:var(--muted);font-size:11.5px}}
ul.tpl{{margin:6px 0;padding-left:20px}}ul.tpl li{{margin:4px 0;font-size:13px}}.tplcat{{display:inline-block;background:#efe1ca;color:#633f24;border-radius:6px;padding:0 6px;font-size:11px;margin-right:5px;font-weight:700}}
.pit{{display:grid;grid-template-columns:150px 1fr;gap:8px;padding:6px 0;border-bottom:1px dashed #eadfce;font-size:12.5px}}.pit b{{color:#7c2d12}}
textarea{{width:100%;height:150px;font-family:monospace;font-size:12px;border:1px solid #d9d2c3;border-radius:10px;padding:8px}}
@media(max-width:900px){{.stats{{grid-template-columns:repeat(3,1fr)}}.plan{{grid-template-columns:1fr}}.l4grid{{grid-template-columns:repeat(2,1fr)}}.check{{grid-template-columns:1fr 1fr}}.six{{grid-template-columns:1fr}}}}
</style></head><body><div class="wrap">
<header><h1>🔬 四级粒度作业台</h1><p>项目：{_esc(rep['label'])} ｜ 抽样 tier {_esc(plan.get('tier'))}：{_esc(plan.get('selected_count'))} 章 / 共 {_esc(plan.get('total_chapters'))} 章 ｜ 原文可读：{'✅ 是' if plan.get('origin_verified') else '⚠️ 否'}</p><p>deep_coding.py v{_esc(rep['version'])} · Skill v{_esc(rep['skill_version'])} · {_esc(rep['generated_at'])}（北京时间）</p></header>
<div class="stats">{stats_html}</div>{warn_html}
<section class="panel"><h2>🧪 抽样计划与纪律</h2><div class="plan">
<div><b>抽样规则</b>{_esc(plan.get('rule'))}<br><b>选中章节</b>{_esc('、'.join(str(x) for x in (plan.get('selected_chapters') or [])) or '—')}</div>
<div><b>✅ 本档可下结论</b>{_esc('；'.join(plan.get('can_conclude') or []) or '—')}</div>
<div><b>🚫 禁止做的事</b>{_esc('；'.join(plan.get('forbidden') or []) or '—')}</div>
</div></section>
<section class="panel"><h2>🧭 章型配方（6 型）与钩子分布（H1–H8）</h2>
<div class="toolbar" id="typeBar"><button class="fbtn on" data-t="all">全部章型</button>{type_chips}</div>
<div class="toolbar" id="hookBar"><button class="fbtn on" data-h="all">全部钩子</button>{hook_chips}</div>
<p style="font-size:12px;color:#6b7280">章型/钩子为规则词表候选，点上方按钮可筛选下表；所有短证 ≤30 字。</p></section>
<section class="panel"><h2>📑 L2 章节编码表</h2>
<div class="tablewrap"><table id="chapTable"><thead><tr><th>章</th><th>标题</th><th>字数</th><th>章型</th><th>章末钩子</th><th>零增量</th><th>信息增量 / 六要素</th><th>场景</th></tr></thead><tbody>{''.join(rows_html)}</tbody></table></div></section>
<section class="panel"><h2>🎬 L3 场景停留与转场</h2>
<div class="l4grid">
<div class="l4cell"><b>{s['scenes']['mean_chars']}</b><span>平均场景字数（中位 {s['scenes']['median_chars']}）</span></div>
<div class="l4cell"><b>{_esc(s['scenes']['stay_band'])}</b><span>场景停留分型</span></div>
<div class="l4cell"><b>{s['scenes']['combat_scene_ratio']:.0%}</b><span>战斗/动作升级场景估算占比</span></div>
<div class="l4cell"><b>{s['scenes']['total']}</b><span>估算场景总数</span></div></div>
<div class="vchips" style="margin-top:10px">{''.join(f"<span class='vchip'>{_esc(x['label'])}：{x['count']} 次（{x['share']:.0%}）</span>" for x in s['scenes']['transitions']) or '<span class="vchip">暂无转场数据</span>'}</div>
<p style="font-size:12px;color:#6b7280">场景切分与转场为线索候选；T4 器物勾连 / T5 视角接力多＝高级流畅，T6 旁白交代多＝说明味重。</p></section>
<section class="panel"><h2>🔤 L4 句段精算（固定口径）</h2>
<div class="l4grid">
<div class="l4cell"><b>{l4['avg_sentence_chars']}</b><span>平均句长（字）</span></div>
<div class="l4cell"><b>{l4['short_ratio']:.0%} / {l4['long_ratio']:.0%}</b><span>短句≤12 / 长句≥30</span></div>
<div class="l4cell"><b>{l4['dialogue_ratio']:.0%}</b><span>对白占比（不含标签；标签 {l4['tag_ratio']:.0%}）</span></div>
<div class="l4cell"><b>{l4['para_chars_median']}</b><span>单段中位字数（最大 {l4['para_chars_max']}）</span></div>
<div class="l4cell"><b>{pend['comma_per_1000']}</b><span>逗号/千字</span></div>
<div class="l4cell"><b>{pend['exclamation_per_1000']}</b><span>叹号/千字</span></div>
<div class="l4cell"><b>{pend['question_per_1000']}</b><span>问号/千字</span></div>
<div class="l4cell"><b>{l4['modifier_density']}</b><span>修饰密度（词表代理）</span></div></div>
<p style="font-size:12.5px;margin:10px 0 4px"><b>感官配比：</b>{_esc(json.dumps(l4['sensory_shares'], ensure_ascii=False))}</p>
<div class="vchips">{verb_html}</div>
<h3 style="margin:14px 0 4px;font-size:15px;color:#4b2f1c">句式模板库（10 句，≤30 字）</h3><ul class="tpl">{tpl_html}</ul>
<p style="font-size:12px;color:#6b7280">判定：把人名和地名替换掉，若这 10 句仍让人一眼认出是那位作者，说明指纹抓准了。</p></section>
<section class="panel"><h2>🛡️ 反证与验证门禁</h2>{checks_html}
<p style="font-size:12px;color:#6b7280">未通过项请回原文修编码或补人工卡；删改测试/双盲复拆需要人工执行后把结论填进 coding-manual.json 的 validation。</p></section>
<section class="panel"><h2>🕳️ 八个常见拆解陷阱</h2>{pitfalls_html}</section>
<section class="panel"><h2>📝 人工卡模板</h2><p style="font-size:12px;color:#6b7280">保存为 <code>coding-manual.json</code> 放输出目录自动生效；只填要覆盖的章节/场景/验证项。</p>
<button class="copybtn" id="copyTmpl">📋 复制人工卡模板</button>
<textarea id="tmplBox" style="margin-top:8px">{_esc(template_json)}</textarea></section>
<footer style="text-align:center;color:#8a7d6b;font-size:12px;margin-top:20px">四级粒度作业台 v1.0 ｜ 编码与统计都是可复核候选，短证 ≤30 字，不代替原文</footer>
</div><script>
const typeBtns=[...document.querySelectorAll('#typeBar .fbtn')],hookBtns=[...document.querySelectorAll('#hookBar .fbtn')],rows=[...document.querySelectorAll('.chaprow')];
let curType='all',curHook='all';
function applyFilter(){{rows.forEach(r=>{{const okT=curType==='all'||r.dataset.type===curType;const okH=curHook==='all'||r.dataset.hook===curHook;r.style.display=(okT&&okH)?'':'none';}});}}
typeBtns.forEach(b=>b.addEventListener('click',()=>{{typeBtns.forEach(x=>x.classList.remove('on'));b.classList.add('on');curType=b.dataset.t;applyFilter();}}));
hookBtns.forEach(b=>b.addEventListener('click',()=>{{hookBtns.forEach(x=>x.classList.remove('on'));b.classList.add('on');curHook=b.dataset.h;applyFilter();}}));
const cb=document.getElementById('copyTmpl'),tb=document.getElementById('tmplBox');if(cb&&tb){{cb.addEventListener('click',async()=>{{try{{await navigator.clipboard.writeText(tb.value);cb.textContent='✅ 已复制';setTimeout(()=>cb.textContent='📋 复制人工卡模板',1500);}}catch(e){{tb.select();document.execCommand('copy');cb.textContent='✅ 已复制';}}}});}}
</script></body></html>"""


def cmd_plan(args: argparse.Namespace) -> int:
    pd_info = _resolve_project(args.target)
    source = pd_info.get("source") or ""
    all_nos: List[int] = []
    if source and Path(source).exists():
        _f, rows = bs.load_book([source])
        all_nos = sorted({int(r.get("chapter_no") or 0) for r in rows if int(r.get("chapter_no") or 0)})
    plan = sampling_plan(pd_info, all_nos, str(args.tier), args.chapters)
    print(json.dumps(plan, ensure_ascii=False, indent=2))
    return 0


def cmd_template(args: argparse.Namespace) -> int:
    text = json.dumps(template(), ensure_ascii=False, indent=2)
    if args.out:
        out = Path(args.out).expanduser().resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        print(f"人工卡模板：{out}")
    else:
        print(text)
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    rep = build_report(
        args.target, tier=str(args.tier), chapters_spec=args.chapters, out=args.out,
        manual_path=args.manual, label=args.label, previous_path=args.previous,
    )
    out_dir = Path(rep["output_dir"])
    if not args.no_write:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "coding-report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
        (out_dir / "coding-report.md").write_text(_render_md(rep), encoding="utf-8")
        (out_dir / "coding-report.html").write_text(_render_html(rep), encoding="utf-8")
        (out_dir / "coding-manual.template.json").write_text(json.dumps(template(), ensure_ascii=False, indent=2), encoding="utf-8")
        try:
            deep = Path(rep["deep_dive"])
            if out_dir.parent == deep or deep in out_dir.parents:
                import entity_index as ei
                ei.write_entity_index(deep)
        except Exception as e:
            print(f"提醒：刷新项目总入口失败（不影响作业台）：{e}", file=sys.stderr)
    if args.json:
        print(json.dumps({
            "label": rep["label"], "sampling_plan": rep["sampling_plan"], "summary": rep["summary"],
            "l4": {k: rep["l4"][k] for k in ("avg_sentence_chars", "short_ratio", "long_ratio", "dialogue_ratio", "para_chars_median", "modifier_density")},
            "validation": rep["validation"], "warnings": rep["warnings"], "output_dir": rep["output_dir"],
        }, ensure_ascii=False, indent=2))
    else:
        plan = rep["sampling_plan"]
        s = rep["summary"]
        print(f"四级粒度作业台：{rep['label']}（tier {plan['tier']}，抽样 {plan['selected_count']} 章）")
        print("章型：" + "、".join(f"{x['code']} {x['count']}" for x in s["chapter_types"]))
        print("钩子：" + "、".join(f"{x['code']} {x['count']}" for x in s["hooks"]))
        print(f"零增量 {s['zero_info_ratio']:.1%}｜连续 H8 {s['consecutive_h8_max']}｜场景均字数 {s['scenes']['mean_chars']}")
        print(f"L4 句长 {rep['l4']['avg_sentence_chars']}｜短句 {rep['l4']['short_ratio']:.0%}｜长句 {rep['l4']['long_ratio']:.0%}｜对白 {rep['l4']['dialogue_ratio']:.0%}")
        print(f"门禁：fail {rep['validation']['fail_count']} / todo {rep['validation']['todo_count']}")
        for w in rep["warnings"][:8]:
            print("提醒：" + w)
        print("输出：" + str(out_dir / "coding-report.html"))
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="deep_coding.py", description="四级粒度作业台：抽样/章节编码/场景编码/L4/反证门禁")
    ap.add_argument("--version", action="version", version=f"deep_coding.py {VERSION}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    pp = sub.add_parser("plan", help="生成抽样计划（tier 3/10/30/full）")
    pp.add_argument("target", help="项目目录或 deep-dive")
    pp.add_argument("--tier", default="10", choices=["3", "10", "30", "full"])
    pp.add_argument("--chapters", default="", help="显式指定章节，如 1,2,3 或 1-5")
    pp.set_defaults(func=cmd_plan)
    pb = sub.add_parser("build", help="生成四级粒度编码报告")
    pb.add_argument("target", help="项目目录或 deep-dive")
    pb.add_argument("--tier", default="10", choices=["3", "10", "30", "full"])
    pb.add_argument("--chapters", default="", help="显式指定章节；不给按 tier 自动选")
    pb.add_argument("--out", default="", help="输出目录（默认 <项目>/deep-dive/coding）")
    pb.add_argument("--manual", default="", help="人工卡 JSON（也可自动用 <out>/coding-manual.json）")
    pb.add_argument("--previous", default="", help="上次 coding-report.json，用于双盲复拆偏差检查")
    pb.add_argument("--label", default="", help="显示名")
    pb.add_argument("--json", action="store_true", help="输出 JSON 摘要")
    pb.add_argument("--no-write", action="store_true", help="只计算不写文件")
    pb.set_defaults(func=cmd_build)
    pt = sub.add_parser("template", help="输出人工卡 JSON 模板")
    pt.add_argument("--out", default="", help="模板输出路径")
    pt.set_defaults(func=cmd_template)
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
