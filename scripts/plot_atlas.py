#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
plot_atlas.py — 全书剧情结构、事件链与伏笔/悬念账本（v3.4）

功能：
  scan   扫描全书章节，生成剧情弧、关键转折、章节事件、章末钩子、伏笔埋设-回收候选；
         支持人工卡覆盖/补充；输出 JSON + MD + HTML + 写前参考 + 伏笔账本 + 模板。
  query  按章节/剧情弧/关键词查询事件、实体与未回收伏笔。
  check  写前/写后检查：给章节号，列出可用伏笔、前情与剧情弧位置；给草稿可检查长度/钩子/伏笔触达。

边界：
  - 自动层只做线索抽取，不把“候选”当定论；伏笔回收为“已回收候选”，必须回原文复核。
  - 不编造剧情；没读到就写“原文未提及”；推断标“推测”；人工卡标“人工确认”。
"""
from __future__ import annotations

import argparse
import datetime as _dt
import html as html_lib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import book_scan as bs

VERSION = "3.4"
DISCLAIMER = (
    "剧情弧与伏笔账本自动层基于章节标题、冲突词、转折词、实体共现与伏笔/回收句式抽取；"
    "剧情弧边界默认按固定章数切分，不等于作者原卷；伏笔回收只是“同实体/同关键词 + 回收句式”的候选，"
    "必须回原文复核。人工卡可覆盖/补充并标“人工确认”。"
)

FIELD_MISSING = "原文未提及"
SETUP_CUES = [
    "秘密", "真相", "身份", "来历", "背后", "黑手", "幕后", "暗中", "隐藏", "隐瞒", "到底", "究竟",
    "为什么", "为何", "奇怪", "不对劲", "总觉得", "似乎", "仿佛", "总有一天", "迟早", "三年内",
    "等着", "记住", "不要告诉", "别告诉", "不知道", "没说", "没有说", "未解", "谜", "留了一手", "日后",
]
PAYOFF_CUES = [
    "原来", "竟然", "居然", "果然", "果然如此", "真相", "揭晓", "水落石出", "正是", "才知道", "这才知道",
    "终于明白", "这才明白", "身份暴露", "幕后", "黑手", "答案", "谜底", "果然是他", "果然是她",
]
TURN_TITLE_WORDS = [
    "突破", "灭", "杀", "死", "大结局", "决战", "新的开始", "归来", "回归", "暴露", "身份", "真相",
    "拜师", "求婚", "结婚", "决裂", "背叛", "反击", "复仇", "大仇得报", "出关", "渡劫", "飞升", "初成",
]
ACTION_WORDS = ["打", "杀", "灭", "拳头", "剑", "刀", "冲", "抓", "救", "逃", "追", "围攻", "爆炸", "突破", "渡劫"]
HOOK_ENDING_WORDS = ["死", "杀", "灭", "麻烦", "危险", "追", "围", "突然", "竟然", "居然", "没想到", "原来", "到底", "究竟"]

CONFLICT_LEX: Dict[str, List[str]] = {
    "利益": ["钱", "合同", "生意", "股份", "工资", "赔偿", "买", "卖", "赚", "分红", "药材", "资源", "灵石", "丹药", "产业", "收购"],
    "人情": ["人情", "面子", "帮", "求", "请", "谢", "报答", "恩", "照顾", "求医", "救", "乡亲"],
    "面子": ["丢脸", "面子", "看不起", "瞧不起", "羞辱", "下跪", "道歉", "赔罪", "打脸", "丢人", "立威"],
    "亲情": ["爸", "妈", "父亲", "母亲", "爷爷", "奶奶", "家人", "妹妹", "姐姐", "女儿", "儿子", "老婆", "婶子", "家人"],
    "权力": ["老板", "领导", "村长", "家主", "宗主", "掌门", "会长", "长老", "命令", "权力", "身份", "背景", "执事"],
    "误会": ["误会", "以为", "原来", "错怪", "解释", "不是你想"],
    "爱情": ["喜欢", "爱", "女朋友", "男朋友", "老婆", "媳妇", "未婚", "表白", "嫁", "娶", "亲", "抱", "吃醋"],
    "生死": ["死", "杀", "命", "救", "伤", "血", "危险", "毒", "病", "手术", "断气", "追杀"],
    "修炼": ["修炼", "境界", "突破", "灵力", "真气", "金丹", "筑基", "元婴", "化神", "大乘", "渡劫", "功法", "丹药", "灵气"],
    "医术": ["治病", "医术", "针灸", "把脉", "药方", "病人", "病症", "手术", "医院", "诊"],
}

EXTRA_THREAD_TERMS = [
    "玉佩", "空间", "灵石", "修炼", "境界", "宗门", "身世", "父母", "师父", "大长老", "宗主",
    "仙界", "小世界", "修真界",
]
STOP_ENTITY_NAMES = {"老板", "自己", "他们", "她们", "我们", "你们", "众人", "大家", "村里", "镇上", "医院", "公司", "仙界", "修真界", "小世界"}
STOP_NGRAMS = {"什么", "怎么", "为什么", "这个", "那个", "一个", "没有", "知道", "不是", "就是", "可是", "但是", "然后", "已经", "还是", "如果", "因为", "所以", "现在", "这里", "那里", "起来", "出来", "过去", "时候", "事情", "东西", "地方", "问题", "办法", "可能", "应该", "一定", "不会", "不能", "不要"}


def now_bj() -> str:
    return _dt.datetime.now(_dt.timezone(_dt.timedelta(hours=8))).isoformat(timespec="seconds")


def clip(s: Any, n: int = 46) -> str:
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def split_sentences(text: str) -> List[str]:
    parts = re.split(r"(?<=[。！？!?…])|\n+", text or "")
    out: List[str] = []
    for p in parts:
        p = re.sub(r"\s+", " ", p).strip()
        if len(p) >= 5:
            out.append(p)
    return out


def title_clean(title: str) -> str:
    return re.sub(r"^第\s*\d+\s*章[\s·:：.\-]*", "", str(title or "")).strip() or str(title or "")


def load_json(path: Path) -> Optional[Dict[str, Any]]:
    if not path.is_file():
        return None
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else None
    except Exception:
        return None


def _as_list(v: Any) -> List[Any]:
    return v if isinstance(v, list) else ([] if v is None else [v])


def _dedupe(items: Sequence[str]) -> List[str]:
    out: List[str] = []
    seen = set()
    for x in items:
        s = str(x or "").strip()
        if s and s not in seen:
            seen.add(s)
            out.append(s)
    return out


# ---------------------------------------------------------------------------
# 实体词表
# ---------------------------------------------------------------------------

def load_entity_terms(out_dir: Path) -> List[Dict[str, Any]]:
    terms: List[Dict[str, Any]] = []
    seen = set()

    def add(name: str, etype: str, aliases: Optional[List[str]] = None) -> None:
        name = str(name or "").strip()
        if etype == "character" and len(name) > 3 and name[-1] in "看说道想笑问听走来去的了着喊叫站坐":
            return
        if len(name) < 2 or name in seen or name in STOP_ENTITY_NAMES:
            return
        seen.add(name)
        al = []
        for a in aliases or []:
            a = str(a or "").strip()
            if len(a) >= 2 and a != name and a not in STOP_ENTITY_NAMES and a not in al:
                al.append(a)
        terms.append({"name": name, "type": etype, "aliases": al})

    chars = load_json(out_dir / "characters" / "characters.json") or {}
    for x in chars.get("characters") or []:
        if isinstance(x, dict):
            add(x.get("name", ""), "character", _as_list(x.get("aliases")))
    world = load_json(out_dir / "world" / "world-map.json") or {}
    for sec, etype in (("places", "place"), ("factions", "faction")):
        for x in world.get(sec) or []:
            if isinstance(x, dict):
                add(x.get("name", ""), etype, _as_list(x.get("aliases")))
    martial = load_json(out_dir / "martial" / "martial-map.json") or {}
    for sec, etype in (("arts", "martial_art"), ("manuals", "manual"), ("factions", "martial_faction")):
        for x in martial.get(sec) or []:
            if isinstance(x, dict):
                add(x.get("name", ""), etype, _as_list(x.get("aliases")))
    systems = load_json(out_dir / "systems" / "system-map.json") or {}
    for sec, etype in (("weapons", "weapon"), ("accessories", "accessory"), ("currencies", "currency")):
        for x in systems.get(sec) or []:
            if isinstance(x, dict):
                add(x.get("name", ""), etype, _as_list(x.get("aliases")))
    enemies = load_json(out_dir / "enemies" / "candidates.json") or {}
    for x in enemies.get("candidates") or []:
        if isinstance(x, dict):
            add(x.get("name", ""), "enemy", [])
    for t in EXTRA_THREAD_TERMS:
        add(t, "thread_term", [])
    terms.sort(key=lambda x: -len(x["name"]))
    return terms


def analyze(source: str, book_map_path: str, out_dir: Path, cards_arg: str = "", arc_size: int = 30) -> Dict[str, Any]:
    _files, raw_chapters = bs.load_book([source])
    bm = load_json(Path(book_map_path)) if book_map_path else None
    bm_metrics: Dict[int, Dict[str, Any]] = {}
    if bm:
        for r in bm.get("chapters") or []:
            if isinstance(r, dict) and "chapter_no" in r:
                try:
                    bm_metrics[int(r["chapter_no"])] = r
                except Exception:
                    pass
    terms = load_entity_terms(out_dir)
    term_names = [t["name"] for t in terms]

    chapters: List[Dict[str, Any]] = []
    for idx, ch in enumerate(raw_chapters, 1):
        no = int(ch.get("chapter_no") or idx)
        title = str(ch.get("title") or f"第{no}章")
        text = str(ch.get("text") or "")
        body = text
        if title and body.lstrip().startswith(title):
            body = body.lstrip()[len(title):]
        sents = split_sentences(body)
        clean_body = re.sub(r"\s+", "", body)
        metric = bm_metrics.get(no, {})
        nchar = int(metric.get("chars") or len(clean_body))
        quote_chars = sum(len(x) for x in re.findall(r"[“\"]([^”\"]{2,})[”\"]", body))
        dialogue_ratio = round(min(1.0, quote_chars / max(1, nchar)), 3)

        conflict_counts = Counter()
        for label, kws in CONFLICT_LEX.items():
            c = sum(body.count(k) for k in kws)
            if c:
                conflict_counts[label] = c
        conflicts = [k for k, _ in conflict_counts.most_common(3)] or ["其他"]

        ent_hits: List[Tuple[int, str, str]] = []
        for t in terms:
            cnt = body.count(t["name"])
            for al in t["aliases"]:
                cnt += body.count(al)
            if cnt:
                ent_hits.append((cnt, t["name"], t["type"]))
        ent_hits.sort(key=lambda x: (-x[0], -len(x[1])))
        chars_found = [n for _, n, ty in ent_hits if ty == "character"][:6]
        places_found = [n for _, n, ty in ent_hits if ty == "place"][:4]
        factions_found = [n for _, n, ty in ent_hits if ty in ("faction", "enemy", "martial_faction")][:4]
        other_found = [n for _, n, ty in ent_hits if ty in ("weapon", "accessory", "currency", "martial_art", "manual")][:4]

        title_hits = [w for w in TURN_TITLE_WORDS if w in title]
        body_turn_hits = [w for w in ["突破", "大结局", "灭门", "击杀", "大仇得报", "身份暴露", "真相", "渡劫", "飞升", "决战"] if w in body]
        turning = bool(title_hits or len(body_turn_hits) >= 2)
        turning_reason = "、".join(title_hits + body_turn_hits[:2]) or ""

        # event sentence
        def sent_score(s: str) -> int:
            sc = 0
            if any(w in s for w in TURN_TITLE_WORDS + ["突破", "大仇得报", "真相", "身份暴露"]):
                sc += 6
            if any(k in s for kws in CONFLICT_LEX.values() for k in kws):
                sc += 2
            if any(n in s for n in chars_found[:4] + places_found[:3] + factions_found[:3]):
                sc += 2
            if 12 <= len(s) <= 56:
                sc += 2
            if s.startswith("“") or s.startswith('"'):
                sc -= 1
            if any(w in s for w in SETUP_CUES + PAYOFF_CUES):
                sc += 1
            return sc

        event_sent = ""
        if sents:
            ranked = sorted(sents, key=lambda s: (-sent_score(s), abs(len(s) - 32)))
            event_sent = ranked[0]
        event = f"{title_clean(title)}：{clip(event_sent, 48)}" if event_sent else title_clean(title)

        # hook / ending
        tail_text = "".join(sents[-2:]) if sents else body[-80:]
        last_sent = sents[-1] if sents else title
        if any(w in tail_text for w in ["没想到", "竟然", "居然", "原来", "不料", "谁知", "反转"]):
            hook_type = "反转"
        elif "？" in tail_text or "?" in tail_text or any(w in tail_text for w in ["到底", "究竟", "为什么", "秘密", "不知道", "怎么办"]):
            hook_type = "悬念"
        elif any(w in tail_text for w in ["死", "杀", "灭", "麻烦", "危险", "追", "围", "逃"]):
            hook_type = "新麻烦"
        elif "“" in last_sent or "”" in last_sent or "：" in last_sent:
            hook_type = "对白"
        elif any(w in last_sent for w in ["走", "跑", "冲", "打", "抓", "抱", "推", "拉", "飞", "落", "关", "停"]):
            hook_type = "动作"
        else:
            hook_type = "其他"

        # setup / payoff candidates（强线索优先，避免把“身份证/背后说”误当伏笔）
        def setup_score(s: str) -> int:
            if re.search(r"诈骗电话|广告推销|免打扰", s):
                return 0
            sc = 0
            if re.search(r"秘密|真相|来历|幕后|黑手|谜底|未解之谜|留了一手|不要告诉|别告诉|总有一天|迟早有一天|早晚有一天|三年内", s):
                sc += 4
            if re.search(r"(?:隐藏|隐瞒).{0,8}(?:身份|秘密|实力|真实|真相)", s):
                sc += 4
            if re.search(r"身份.{0,12}(?:不简单|没那么简单|不仅仅是|不只是|是什么|神秘|秘密|隐藏|揭晓|真相|到底|究竟)|神秘.{0,4}身份", s):
                sc += 4
            if re.search(r"背后(?:站着|有人|势力|靠山|藏着|黑手|秘密)|背后.{0,8}(?:有人|势力|靠山|黑手)", s):
                sc += 4
            if re.search(r"(?:到底|究竟).{0,10}(?:秘密|真相|身份|来历|谁|为什么)|(?:秘密|真相|身份|来历).{0,10}(?:到底|究竟)", s):
                sc += 3
            if re.search(r"不知道.{0,10}(?:秘密|真相|身份|来历|为什么.{0,8}(?:会|要|是|杀|抓|找)|到底.{0,6}(?:是|有|为什么)|究竟.{0,6}(?:是|有|为什么)|背后.{0,6}(?:是谁|有人|有什么))", s):
                sc += 3
            if re.search(r"(?:奇怪|不对劲|总觉得|似乎|仿佛)", s) and re.search(r"有人|什么|不对|秘密|来历|身份|背后|原因|怪", s):
                sc += 2
            if 10 <= len(s) <= 70:
                sc += 1
            if any(n in s for n in chars_found[:4] + places_found[:3] + factions_found[:3] + other_found[:3]):
                sc += 1
            if s.startswith("“") or s.startswith('"'):
                sc -= 1
            return sc

        setup_sents = []
        payoff_sents = []
        for s in sents:
            if 10 <= len(s) <= 70:
                ssc = setup_score(s)
                if ssc >= 5:
                    setup_sents.append((ssc, s))
                psc = sum(2 if c in s else 0 for c in PAYOFF_CUES)
                if psc >= 2:
                    payoff_sents.append((psc, s))
        setup_sents.sort(key=lambda x: (-x[0], abs(len(x[1]) - 28)))
        payoff_sents.sort(key=lambda x: (-x[0], abs(len(x[1]) - 28)))
        setup = setup_sents[0][1] if setup_sents else ""
        payoff = payoff_sents[0][1] if payoff_sents else ""
        payoff_candidates = [clip(s, 54) for _, s in payoff_sents[:3]]

        intensity = min(100, int(
            18 + len(chars_found) * 3 + len(factions_found) * 2 + min(12, sum(conflict_counts.values()) // 5)
            + body.count("！") * 2 + body.count("？") * 2
            + sum(body.count(w) for w in ACTION_WORDS) * 2
            + (12 if turning else 0)
        ))

        chapters.append({
            "chapter_no": no,
            "title": title,
            "title_clean": title_clean(title),
            "chars": nchar,
            "dialogue_ratio": dialogue_ratio,
            "conflicts": conflicts,
            "characters": chars_found,
            "places": places_found,
            "factions": factions_found,
            "items": other_found,
            "event": event,
            "event_quote": clip(event_sent, 50),
            "turning_point": turning,
            "turning_reason": turning_reason,
            "ending_hook": hook_type,
            "ending_quote": clip(last_sent, 34),
            "intensity": intensity,
            "setup_candidate": clip(setup, 54) if setup else "",
            "payoff_candidate": clip(payoff, 54) if payoff else "",
            "payoff_candidates": payoff_candidates,
            "source": "auto",
        })

    # arcs
    arcs: List[Dict[str, Any]] = []
    step = max(5, int(arc_size or 30))
    for i in range(0, len(chapters), step):
        seg = chapters[i:i + step]
        if not seg:
            continue
        a_no = len(arcs) + 1
        c_start, c_end = seg[0]["chapter_no"], seg[-1]["chapter_no"]
        c_counter = Counter(c for ch in seg for c in ch["conflicts"])
        char_counter = Counter(c for ch in seg for c in ch["characters"])
        place_counter = Counter(c for ch in seg for c in ch["places"])
        faction_counter = Counter(c for ch in seg for c in ch["factions"])
        hook_counter = Counter(ch["ending_hook"] for ch in seg)
        turning = [ch for ch in seg if ch["turning_point"]]
        by_int = sorted(seg, key=lambda ch: -ch["intensity"])
        key_ch = by_int[:3]
        lead_turn = turning[0] if turning else (key_ch[0] if key_ch else seg[0])
        name = f"{c_start}-{c_end}章 · {lead_turn['title_clean']}"
        tp = [{"chapter_no": ch["chapter_no"], "title": ch["title"], "reason": ch["turning_reason"], "event": ch["event"]} for ch in turning[:8]]
        kc = [{"chapter_no": ch["chapter_no"], "title": ch["title"], "intensity": ch["intensity"], "event": ch["event"]} for ch in key_ch]
        top_c = [k for k, _ in char_counter.most_common(6)]
        top_f = [k for k, _ in faction_counter.most_common(5)]
        top_p = [k for k, _ in place_counter.most_common(4)]
        top_conf = [k for k, _ in c_counter.most_common(4)]
        summary = (
            f"本段 {len(seg)} 章（{c_start}-{c_end}），主冲突：{'/'.join(top_conf)}；"
            f"核心人物：{'、'.join(top_c[:4]) or '原文未提及'}；"
            f"关键转折：{'；'.join(title_clean(t['title']) for t in tp[:3]) or lead_turn['title_clean']}。"
        )
        arcs.append({
            "id": f"arc-{a_no:03d}",
            "name": name,
            "chapter_start": c_start,
            "chapter_end": c_end,
            "chapters_count": len(seg),
            "summary": summary,
            "core_conflict": top_conf,
            "top_characters": top_c,
            "top_places": top_p,
            "top_factions": top_f,
            "turning_points": tp,
            "key_chapters": kc,
            "hook_types": dict(hook_counter),
            "avg_chars": round(sum(ch["chars"] for ch in seg) / len(seg), 1),
            "avg_dialogue_ratio": round(sum(ch["dialogue_ratio"] for ch in seg) / len(seg), 3),
            "avg_intensity": round(sum(ch["intensity"] for ch in seg) / len(seg), 1),
            "peak_intensity": max(ch["intensity"] for ch in seg),
            "setup_count": sum(1 for ch in seg if ch["setup_candidate"]),
            "payoff_count": sum(1 for ch in seg if ch["payoff_candidate"]),
            "source": "auto",
        })

    # threads
    global_terms = set(term_names) | set(EXTRA_THREAD_TERMS)
    entity_names_all = [t["name"] for t in terms]
    char_names = {t["name"] for t in terms if t["type"] == "character"}
    generic_kws = {"修炼", "境界", "宗门", "灵石", "仙界", "小世界", "修真界", "修炼", "资源", "丹药", "功法"}
    threads: List[Dict[str, Any]] = []
    used_setup = set()
    candidates = []
    for ch in chapters:
        q = ch.get("setup_candidate") or ""
        if not q:
            continue
        score = 0
        if any(e in q for e in entity_names_all + EXTRA_THREAD_TERMS):
            score += 3
        score += sum(0.5 for c in SETUP_CUES[:18] if c in q)
        if 12 <= len(q) <= 46:
            score += 1
        candidates.append((score, ch, q))
    candidates.sort(key=lambda x: (-x[0], x[1]["chapter_no"]))
    for score, ch, q in candidates[:60]:
        if ch["chapter_no"] in used_setup:
            continue
        used_setup.add(ch["chapter_no"])
        kws = [e for e in entity_names_all + EXTRA_THREAD_TERMS if e in q]
        # 加少量 2-3 字关键词，便于无实体句也能关联；跳过人物名/泛词，避免“同角色出现=回收”
        cleanq = re.sub(r"[^\u4e00-\u9fff]", "", q)
        for n in (2, 3):
            for i in range(0, len(cleanq) - n + 1):
                g = cleanq[i:i + n]
                if g in STOP_NGRAMS or len(g) < 2:
                    continue
                if g in global_terms and g not in kws:
                    kws.append(g)
        kws = _dedupe(kws)[:6]
        link_kws = [k for k in kws if k not in char_names and k not in generic_kws]
        setup_no = ch["chapter_no"]
        best = None
        if link_kws:
            for later in chapters:
                if later["chapter_no"] <= setup_no or later["chapter_no"] > setup_no + 120:
                    continue
                pqs = later.get("payoff_candidates") or []
                if not pqs and later.get("payoff_candidate"):
                    pqs = [later["payoff_candidate"]]
                if not pqs:
                    continue
                for pq in pqs:
                    overlap = [k for k in link_kws if k in pq]
                    if not overlap:
                        continue
                    strong = any(c in pq for c in ["原来", "真相", "果然", "竟然", "居然", "揭晓", "谜底", "身份暴露"])
                    if not strong and len(overlap) < 2:
                        continue
                    sc = 4 + min(3, len(overlap)) + (2 if strong else 0)
                    if best is None or sc > best[0]:
                        best = (sc, later, pq, overlap)
                    if sc >= 7:
                        break
                if best and best[0] >= 7:
                    break
        status = "已回收候选" if best else "未回收"
        if not link_kws:
            note = "自动线索仅含人物名/泛词，未做自动回收匹配；请人工复核或写人工卡"
        else:
            note = "自动抽取候选；回收仅按同实体/关键词+回收句式匹配，需回原文复核"
        threads.append({
            "id": f"fs-{len(threads) + 1:03d}",
            "title": clip(q, 26),
            "setup_chapter": setup_no,
            "setup_title": ch["title"],
            "setup_quote": q,
            "keywords": kws,
            "status": status,
            "payoff_chapter": best[1]["chapter_no"] if best else None,
            "payoff_title": best[1]["title"] if best else "",
            "payoff_quote": best[2] if best else "",
            "overlap": best[3] if best else [],
            "confidence": "mid" if best else "low",
            "source": "auto",
            "note": note,
        })
    threads.sort(key=lambda t: (int(t.get("setup_chapter") or 0), str(t.get("id") or "")))

    # manual cards
    manual_arcs, manual_threads, manual_events, invalid, valid_cards = _load_manual_cards(cards_arg, out_dir)
    arc_map = {str(a.get("id")): a for a in arcs}
    for ma in manual_arcs:
        mid = str(ma.get("id") or "")
        ma = dict(ma)
        ma["source"] = "manual"
        if mid and mid in arc_map:
            for k in range(len(arcs)):
                if str(arcs[k].get("id")) == mid:
                    arcs[k] = ma
                    break
        else:
            arcs.append(ma)
    arcs.sort(key=lambda a: (int(a.get("chapter_start") or 0), int(a.get("chapter_end") or 0)))
    thread_map = {str(t.get("id")): i for i, t in enumerate(threads)}
    for mt in manual_threads:
        mt = dict(mt)
        mt["source"] = "manual"
        mt["confidence"] = mt.get("confidence") or "high"
        tid = str(mt.get("id") or "")
        if tid and tid in thread_map:
            threads[thread_map[tid]] = mt
        else:
            threads.append(mt)
    threads.sort(key=lambda t: (int(t.get("setup_chapter") or 0), str(t.get("id") or "")))
    ch_map = {int(c["chapter_no"]): c for c in chapters}
    for me in manual_events:
        try:
            no = int(me.get("chapter_no"))
        except Exception:
            continue
        if no in ch_map:
            if me.get("event"):
                ch_map[no]["event"] = str(me["event"])
            ch_map[no]["source"] = "manual"
    # manual arc summaries can override auto default? already replaced.

    cnt_open = sum(1 for t in threads if t.get("status") in ("未回收", "open", "待回收"))
    cnt_paid = sum(1 for t in threads if t.get("status") in ("已回收候选", "已回收", "paid", "已兑付"))
    cnt_drop = sum(1 for t in threads if t.get("status") in ("弃线", "dropped"))
    summary = {
        "chapters": len(chapters),
        "arcs": len(arcs),
        "turning_points": sum(1 for c in chapters if c["turning_point"]),
        "avg_intensity": round(sum(c["intensity"] for c in chapters) / max(1, len(chapters)), 1),
        "peak_intensity": max((c["intensity"] for c in chapters), default=0),
        "setup_candidates": sum(1 for c in chapters if c["setup_candidate"]),
        "payoff_candidates": sum(1 for c in chapters if c["payoff_candidate"]),
        "threads": len(threads),
        "threads_open": cnt_open,
        "threads_paid": cnt_paid,
        "threads_dropped": cnt_drop,
        "manual_threads": sum(1 for t in threads if t.get("source") == "manual"),
        "manual_arcs": sum(1 for a in arcs if a.get("source") == "manual"),
        "manual_cards_valid": valid_cards,
        "manual_cards_invalid": len(invalid),
        "invalid_cards": invalid,
        "entities_indexed": len(terms),
        "arc_size": step,
    }
    return {
        "schema_version": "1.0",
        "generated_at": now_bj(),
        "tool": "plot_atlas.py",
        "version": VERSION,
        "source": source,
        "book_map": book_map_path,
        "disclaimer": DISCLAIMER,
        "summary": summary,
        "arcs": arcs,
        "threads": threads,
        "chapters": chapters,
        "manual_notes": [],
    }


def _load_manual_cards(cards_arg: str, out_dir: Path) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]], int]:
    cards: List[Dict[str, Any]] = []
    invalid: List[Dict[str, Any]] = []
    paths: List[Path] = []
    if cards_arg:
        p = Path(cards_arg)
        if p.is_dir():
            paths = sorted(p.glob("*.json"))
        elif p.is_file():
            paths = [p]
    else:
        d = out_dir / "plot" / "cards"
        if d.is_dir():
            paths = sorted(d.glob("*.json"))
    for fp in paths:
        try:
            j = json.loads(fp.read_text(encoding="utf-8"))
        except Exception as e:
            invalid.append({"file": fp.name, "errors": [f"JSON 解析失败：{e}"]})
            continue
        items = j.get("cards") if isinstance(j, dict) and isinstance(j.get("cards"), list) else [j]
        for i, c in enumerate(items):
            errs = []
            if not isinstance(c, dict):
                errs.append("顶层不是对象")
            else:
                if not str(c.get("title") or "").strip():
                    errs.append("缺少 title")
                if not any(isinstance(c.get(k), list) and c.get(k) for k in ("arcs", "threads", "events")):
                    errs.append("arcs/threads/events 至少填一项")
            if errs:
                invalid.append({"file": fp.name, "index": i, "errors": errs})
            else:
                c = dict(c)
                c["_file"] = fp.name
                cards.append(c)
    arcs, threads, events = [], [], []
    for c in cards:
        arcs.extend([a for a in (c.get("arcs") or []) if isinstance(a, dict)])
        threads.extend([t for t in (c.get("threads") or []) if isinstance(t, dict)])
        events.extend([e for e in (c.get("events") or []) if isinstance(e, dict)])
    return arcs, threads, events, invalid, len(cards)


# ---------------------------------------------------------------------------
# 渲染
# ---------------------------------------------------------------------------

def render_md(rep: Dict[str, Any]) -> str:
    s = rep["summary"]
    L = [
        "# 剧情结构与伏笔账本（plot-map）", "",
        f"- 生成时间：{rep['generated_at']}",
        f"- 章节：{s['chapters']} · 剧情弧：{s['arcs']} · 关键转折：{s['turning_points']} · 伏笔：{s['threads']}（未回收 {s['threads_open']} / 已回收候选 {s['threads_paid']}）",
        f"- 人工卡：有效 {s['manual_cards_valid']} / 无效 {s['manual_cards_invalid']}",
        "", f"> {rep['disclaimer']}", "", "## 一、剧情弧（自动切分，非作者原卷）", "",
        "| 弧 | 章节范围 | 摘要 | 核心冲突 | 强度均值 | 伏笔/回收 |",
        "|---|---|---|---|---:|---|",
    ]
    for a in rep["arcs"]:
        L.append(f"| {a.get('id','')} | {a.get('chapter_start')}-{a.get('chapter_end')} | {clip(a.get('summary',''), 80)} | {'/'.join(a.get('core_conflict') or [])} | {a.get('avg_intensity','')} | {a.get('setup_count',0)}/{a.get('payoff_count',0)} |")
    L += ["", "## 二、关键转折章节（标题命中或正文强转折）", "", "| 章 | 标题 | 强度 | 转折词 |", "|---:|---|---:|---|"]
    for c in rep["chapters"]:
        if c["turning_point"]:
            L.append(f"| {c['chapter_no']} | {c['title_clean']} | {c['intensity']} | {c['turning_reason']} |")
    L += ["", "## 三、伏笔账本（候选，需人工复核）", "", "| ID | 埋设章 | 埋设句 | 关键词 | 状态 | 回收章 | 回收句 |", "|---|---:|---|---|---|---:|---|"]
    for t in rep["threads"]:
        L.append(f"| {t.get('id','')} | {t.get('setup_chapter','')} | {clip(t.get('setup_quote',''), 42)} | {'、'.join(t.get('keywords') or [])} | {t.get('status','')} | {t.get('payoff_chapter') or '—'} | {clip(t.get('payoff_quote',''), 40) or '—'} |")
    L += ["", "## 四、人工复核", "",
          "- 模板：`plot-card.template.json`；把复核后的卡片放在 `plot/cards/*.json`，再跑 `deep_dive.py plot scan ... --cards plot/cards --strict`。",
          "- 人工卡可覆盖同 `id` 的剧情弧/伏笔，或追加新事件；人工条目标 `source=manual`。", ""]
    return "\n".join(L)


def render_brief(rep: Dict[str, Any]) -> str:
    s = rep["summary"]
    L = [
        "# 剧情与伏笔写前参考（plot-brief）", "",
        f"- 覆盖 {s['chapters']} 章 / {s['arcs']} 个剧情弧；未回收伏笔候选 {s['threads_open']} 条。",
        f"- 自动层口径：{rep['disclaimer']}", "",
        "## 当前未回收伏笔（优先复核）", "",
    ]
    opens = [t for t in rep["threads"] if t.get("status") in ("未回收", "open", "待回收")]
    if not opens:
        L.append("- 无自动候选；请检查人工卡。")
    for t in opens[:30]:
        L.append(f"- **{t.get('id','')}｜第{t.get('setup_chapter')}章**：{clip(t.get('setup_quote',''), 56)}（关键词：{'、'.join(t.get('keywords') or []) or '原文未提及'}）")
    L += ["", "## 剧情弧速览", ""]
    for a in rep["arcs"]:
        L.append(f"- **{a.get('chapter_start')}-{a.get('chapter_end')}章**：{clip(a.get('summary',''), 90)}")
    L += ["", "## 写前检查建议", "",
          "1. 先确认本章属于哪个剧情弧、上一章章末钩子是什么。",
          "2. 从“未回收伏笔”里选 0–2 条推进；不要一章同时兑付多条。",
          "3. 章末至少留下一个钩子类型：悬念/反转/新麻烦/对白/动作。",
          "4. 写完用 `deep_dive.py plot check <deep-dive> --chapter N --draft <草稿>` 自检。", ""]
    return "\n".join(L)


def render_ledger_md(rep: Dict[str, Any]) -> str:
    L = [
        "# 伏笔/悬念账本（foreshadow-ledger）", "",
        f"- 生成时间：{rep['generated_at']}",
        f"- 总数：{len(rep['threads'])}；已回收候选 {sum(1 for t in rep['threads'] if '已回收' in str(t.get('status','')))}；未回收 {sum(1 for t in rep['threads'] if t.get('status') in ('未回收','open','待回收'))}",
        "", "| ID | 状态 | 埋设章 | 埋设句 | 关键词 | 回收章 | 回收句 | 置信 | 来源 |",
        "|---|---|---:|---|---|---:|---|---|---|",
    ]
    for t in rep["threads"]:
        L.append(
            f"| {t.get('id','')} | {t.get('status','')} | {t.get('setup_chapter','')} | {clip(t.get('setup_quote',''), 50)} | "
            f"{'、'.join(t.get('keywords') or []) or '—'} | {t.get('payoff_chapter') or '—'} | {clip(t.get('payoff_quote',''), 45) or '—'} | "
            f"{t.get('confidence','')} | {'人工确认' if t.get('source')=='manual' else '原文线索'} |"
        )
    return "\n".join(L)


def render_html(rep: Dict[str, Any]) -> str:
    data = {
        "meta": {"title": "剧情结构与伏笔账本", "version": VERSION, "generated_at": rep["generated_at"], "disclaimer": rep["disclaimer"]},
        "summary": rep["summary"],
        "arcs": rep["arcs"],
        "threads": rep["threads"],
        "chapters": rep["chapters"],
    }
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    css = """
    :root{--ink:#1f2933;--muted:#6b7280;--line:#d9d2c3;--paper:#fbf8f1;--card:#fffdf8;--accent:#7c4a2d;--gold:#a87932;--green:#2f7d4f;--red:#b43a2f}
    *{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font-family:"Noto Sans SC","Microsoft YaHei",system-ui,sans-serif;line-height:1.65}
    .wrap{max-width:1220px;margin:0 auto;padding:22px 16px 64px}
    header{background:linear-gradient(135deg,#2f241c,#5b3a26 55%,#7c4a2d);color:#fff8ea;border-radius:16px;padding:22px 24px}
    header h1{margin:0 0 6px;font-size:25px}header p{margin:3px 0;font-size:13px;color:#f3e6d3}
    nav{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px}nav a{color:#fff8ea;text-decoration:none;background:rgba(255,255,255,.14);border:1px solid rgba(255,255,255,.25);padding:4px 10px;border-radius:999px;font-size:12px}
    nav a:hover{background:rgba(255,255,255,.25)}
    .stats{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:10px;margin:14px 0}
    .stat{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:11px;text-align:center}
    .stat b{display:block;font-size:21px;color:var(--accent)}.stat span{font-size:12px;color:var(--muted)}
    .tabs{display:flex;flex-wrap:wrap;gap:8px;margin:14px 0 10px}
    .tab{border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:999px;padding:7px 14px;cursor:pointer;font-size:13px}
    .tab.active{background:#5b3a26;color:#fff8ea;border-color:#5b3a26}
    .panel{display:none}.panel.active{display:block}
    section{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 16px;margin:12px 0}
    h2{margin:0 0 10px;font-size:18px;color:#4b2f1c;border-left:5px solid var(--gold);padding-left:10px}
    input[type=search],select{padding:8px 11px;border:1px solid var(--line);border-radius:9px;background:#fff;font-size:13px}
    input[type=search]{width:100%;margin-bottom:10px}
    .arc-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
    .arc{border:1px solid var(--line);border-radius:12px;padding:12px 14px;background:#fffdf8;cursor:pointer;transition:.15s}
    .arc:hover{border-color:var(--gold);box-shadow:0 5px 16px rgba(80,50,20,.1)}
    .arc h3{margin:0 0 4px;font-size:15px;color:#4b2f1c}.arc p{margin:4px 0;font-size:13px}
    .muted{color:var(--muted);font-size:12px}.chip{display:inline-block;padding:1px 8px;border-radius:999px;background:#efe3d1;color:#6d4528;font-size:11px;margin:2px 4px 2px 0}
    .chip.green{background:#e2f0e6;color:var(--green)}.chip.red{background:#f7e1de;color:var(--red)}
    .detail{display:none;margin-top:8px;border-top:1px dashed var(--line);padding-top:8px}
    .arc.open .detail{display:block}
    table{width:100%;border-collapse:collapse;font-size:12.5px}th,td{border:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}
    th{background:#f3eadb;color:#4b2f1c;position:sticky;top:0}tr:nth-child(even) td{background:#fdfaf4}
    .scroll{max-height:620px;overflow:auto;border:1px solid var(--line);border-radius:10px}
    .thread{border:1px solid var(--line);border-left:5px solid var(--red);border-radius:10px;padding:10px 12px;margin:9px 0;background:#fffdf8}
    .thread.paid{border-left-color:var(--green)}
    .thread h3{margin:0 0 4px;font-size:14px}.thread p{margin:3px 0;font-size:13px}
    .filters{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:8px}
    .btn{border:1px solid var(--line);background:var(--card);border-radius:999px;padding:5px 12px;cursor:pointer;font-size:12px}
    .btn.active{background:#efe3d1;border-color:var(--gold);color:#5b3a26}
    .note{font-size:12px;color:var(--muted)}
    .danger{color:var(--red)}.ok{color:var(--green)}
    @media(max-width:900px){.stats{grid-template-columns:repeat(3,1fr)}.arc-grid{grid-template-columns:1fr}}
    @media(max-width:540px){.stats{grid-template-columns:repeat(2,1fr)}}
    """
    html = [
        "<!DOCTYPE html><html lang='zh-CN'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>",
        "<title>剧情结构与伏笔账本 · 小说拆解</title>", f"<style>{css}</style></head><body><div class='wrap'>",
        "<header><h1>📖 剧情结构与伏笔账本</h1>",
        f"<p>全书剧情弧 · 关键转折 · 章节事件 · 伏笔埋设与回收候选 · v{VERSION}</p>",
        "<p class='note' style='color:#f3e6d3'>自动层为线索抽取，剧情弧按固定章数切分，不等同作者原卷；伏笔回收为候选，需回原文复核。</p>",
        "<nav><a href='../index.html'>🏠 项目总入口</a><a href='../characters/characters-map.html'>👥 角色图谱</a>"
        "<a href='../characters/performance-map.html'>🎭 场景表现</a><a href='../world/world-map.html'>🗺️ 世界地图</a>"
        "<a href='../systems/system-map.html'>⚔️ 系统设定</a><a href='../martial/martial-map.html'>🥋 武学体系</a></nav></header>",
        "<div class='stats' id='stats'></div>",
        "<div class='tabs'><button class='tab active' data-panel='arcs'>📚 剧情弧</button>"
        "<button class='tab' data-panel='threads'>🧵 伏笔账本</button>"
        "<button class='tab' data-panel='chapters'>📄 章节事件</button>"
        "<button class='tab' data-panel='about'>📝 人工复核</button></div>",
        "<div class='panel active' id='panel-arcs'><section><h2>剧情弧时间线</h2>"
        "<input id='arcSearch' type='search' placeholder='🔍 搜索剧情弧、人物、冲突、转折…'><div id='arcList' class='arc-grid'></div></section></div>",
        "<div class='panel' id='panel-threads'><section><h2>伏笔 / 悬念账本</h2>"
        "<div class='filters'><button class='btn active' data-filter='all'>全部</button><button class='btn' data-filter='open'>未回收</button>"
        "<button class='btn' data-filter='paid'>已回收候选</button><button class='btn' data-filter='manual'>人工确认</button></div>"
        "<input id='threadSearch' type='search' placeholder='🔍 搜索伏笔句、关键词、章节…'><div id='threadList'></div></section></div>",
        "<div class='panel' id='panel-chapters'><section><h2>章节事件表（630 章）</h2>"
        "<input id='chapterSearch' type='search' placeholder='🔍 搜索章节号、标题、事件、人物、地点…'>"
        "<div class='scroll'><table id='chapterTable'><thead><tr><th>章</th><th>标题</th><th>事件</th><th>冲突</th><th>强度</th><th>章末钩子</th><th>人物 / 地点</th></tr></thead><tbody id='chapterBody'></tbody></table></div></section></div>",
        "<div class='panel' id='panel-about'><section><h2>人工复核与覆盖</h2>",
        "<p>1. 复制 <code>plot-card.template.json</code> 到 <code>plot/cards/&lt;名称&gt;.json</code>，填写 <code>arcs</code> / <code>threads</code> / <code>events</code>。</p>",
        "<p>2. 人工卡中同 <code>id</code> 的剧情弧或伏笔会覆盖自动层；未给 <code>id</code> 则追加；来源标记为 <code>manual</code>。</p>",
        "<p>3. 重新运行：<code>python -X utf8 scripts/deep_dive.py plot scan \"&lt;小说.txt&gt;\" --book-map \"&lt;book-map.json&gt;\" --out \"&lt;deep-dive&gt;\" --cards \"&lt;deep-dive&gt;/plot/cards\" --strict</code>。</p>",
        "<p class='note'>伏笔状态口径：未回收 / 已回收候选 / 已回收 / 弃线。自动层置信默认 low/mid，人工卡为 high。</p></section></div>",
        "</div>",
        "<script id='plot-data' type='application/json'>" + payload + "</script>",
        "<script>",
        "const DATA = JSON.parse(document.getElementById('plot-data').textContent);",
        "const esc = s => String(s==null?'':s).replace(/[&<>\"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',\"'\":'&#39;'}[c]));",
        "const S = DATA.summary;",
        "document.getElementById('stats').innerHTML = [",
        "  [S.chapters,'章'], [S.arcs,'剧情弧'], [S.turning_points,'关键转折'], [S.threads,'伏笔候选'], [S.threads_open,'未回收'], [S.manual_cards_valid,'人工卡']",
        "].map(([v,l]) => `<div class='stat'><b>${esc(v)}</b><span>${esc(l)}</span></div>`).join('');",
        "// tabs",
        "document.querySelectorAll('.tab').forEach(btn => btn.onclick = () => {",
        "  document.querySelectorAll('.tab').forEach(b => b.classList.toggle('active', b===btn));",
        "  document.querySelectorAll('.panel').forEach(p => p.classList.toggle('active', p.id === 'panel-'+btn.dataset.panel));",
        "});",
        "// arcs",
        "function renderArcs(q){",
        "  q = (q||'').trim().toLowerCase();",
        "  const list = DATA.arcs.filter(a => !q || [a.name,a.summary,(a.core_conflict||[]).join(' '),(a.top_characters||[]).join(' '),(a.top_factions||[]).join(' '),JSON.stringify(a.turning_points||[])].join(' ').toLowerCase().includes(q));",
        "  document.getElementById('arcList').innerHTML = list.map(a => {",
        "    const tps = (a.turning_points||[]).map(t => `<li><b>第${esc(t.chapter_no)}章</b> ${esc(t.title)} <span class='muted'>${esc(t.reason||'')}</span></li>`).join('');",
        "    const kcs = (a.key_chapters||[]).map(k => `<li>第${esc(k.chapter_no)}章 ${esc(k.title)}（强度 ${esc(k.intensity)}）</li>`).join('');",
        "    return '<div class=\"arc\" onclick=\"this.classList.toggle(\\'open\\')\"><h3>' + esc(a.id) + ' · ' + esc(a.name) + '</h3>'",
        "      + `<p>${esc(a.summary)}</p>`",
        "      + `<div><span class='chip'>${esc(a.chapter_start)}-${esc(a.chapter_end)}章</span><span class='chip'>均强 ${esc(a.avg_intensity)}</span><span class='chip'>伏笔 ${esc(a.setup_count)}/回收 ${esc(a.payoff_count)}</span></div>`",
        "      + `<div class='detail'><p><b>核心冲突：</b>${esc((a.core_conflict||[]).join(' / '))}</p>`",
        "      + `<p><b>核心人物：</b>${esc((a.top_characters||[]).join('、')||'原文未提及')}</p>`",
        "      + `<p><b>势力：</b>${esc((a.top_factions||[]).join('、')||'原文未提及')}</p>`",
        "      + `<p><b>地点：</b>${esc((a.top_places||[]).join('、')||'原文未提及')}</p>`",
        "      + (tps ? `<p><b>转折章节：</b></p><ul>${tps}</ul>` : '')",
        "      + (kcs ? `<p><b>高强章节：</b></p><ul>${kcs}</ul>` : '') + `</div></div>`;",
        "  }).join('') || '<p class=\"muted\">无匹配剧情弧</p>';",
        "}",
        "document.getElementById('arcSearch').oninput = e => renderArcs(e.target.value); renderArcs('');",
        "// threads",
        "let tf = 'all';",
        "function threadStatusClass(t){ return String(t.status||'').includes('已回收') ? 'paid' : ''; }",
        "function renderThreads(){",
        "  const q = (document.getElementById('threadSearch').value||'').trim().toLowerCase();",
        "  const list = DATA.threads.filter(t => {",
        "    if (tf==='open' && !['未回收','open','待回收'].includes(t.status)) return false;",
        "    if (tf==='paid' && !String(t.status||'').includes('已回收')) return false;",
        "    if (tf==='manual' && t.source!=='manual') return false;",
        "    if (!q) return true;",
        "    return [t.id,t.title,t.setup_quote,t.payoff_quote,t.setup_chapter,t.payoff_chapter,(t.keywords||[]).join(' ')].join(' ').toLowerCase().includes(q);",
        "  });",
        "  document.getElementById('threadList').innerHTML = list.map(t => `<div class='thread ${threadStatusClass(t)}'>`",
        "    + `<h3>${esc(t.id)} · ${esc(t.title)} <span class='chip ${threadStatusClass(t)?'green':'red'}'>${esc(t.status)}</span>${t.source==='manual'?'<span class=\"chip\">人工确认</span>':''}</h3>`",
        "    + `<p><b>埋设：</b>第${esc(t.setup_chapter)}章「${esc(t.setup_quote)}」</p>`",
        "    + `<p><b>关键词：</b>${esc((t.keywords||[]).join('、')||'—')}</p>`",
        "    + (t.payoff_chapter ? `<p><b>回收：</b>第${esc(t.payoff_chapter)}章「${esc(t.payoff_quote)}」</p>` : `<p class='muted'>尚未匹配到回收句</p>`)",
        "    + `<p class='note'>${esc(t.note||'')}</p></div>`).join('') || '<p class=\"muted\">无匹配伏笔</p>';",
        "}",
        "document.querySelectorAll('.btn[data-filter]').forEach(b => b.onclick = () => { tf=b.dataset.filter; document.querySelectorAll('.btn[data-filter]').forEach(x=>x.classList.toggle('active',x===b)); renderThreads(); });",
        "document.getElementById('threadSearch').oninput = renderThreads; renderThreads();",
        "// chapters",
        "function renderChapters(){",
        "  const q = (document.getElementById('chapterSearch').value||'').trim().toLowerCase();",
        "  const list = DATA.chapters.filter(c => !q || [c.chapter_no,c.title,c.event,c.event_quote,(c.conflicts||[]).join(' '),(c.characters||[]).join(' '),(c.places||[]).join(' '),(c.factions||[]).join(' ')].join(' ').toLowerCase().includes(q));",
        "  const rows = list.slice(0, 400).map(c => `<tr>`",
        "    + `<td>${esc(c.chapter_no)}</td><td>${esc(c.title_clean)}</td><td>${esc(c.event)}</td>`",
        "    + `<td>${esc((c.conflicts||[]).join('/'))}</td><td>${esc(c.intensity)}</td><td>${esc(c.ending_hook)}</td>`",
        "    + `<td>${esc((c.characters||[]).slice(0,3).join('、'))}${c.places&&c.places.length?' / '+esc(c.places.slice(0,2).join('、')):''}</td></tr>`).join('');",
        "  document.getElementById('chapterBody').innerHTML = rows || '<tr><td colspan=\"7\" class=\"muted\">无匹配章节</td></tr>';",
        "}",
        "document.getElementById('chapterSearch').oninput = renderChapters; renderChapters();",
        "</script></body></html>",
    ]
    return "\n".join(html)


CARD_TEMPLATE = {
    "title": "剧情弧与伏笔人工复核卡（按原文填写；没读到写原文未提及，推断标推测）",
    "arcs": [{
        "id": "arc-001",
        "name": "剧情弧名称（可自定义，如同一卷/一个单元案）",
        "chapter_start": 1,
        "chapter_end": 30,
        "summary": "这一段发生了什么、主角目标/阻碍/结果",
        "core_conflict": ["利益", "亲情"],
        "top_characters": ["角色A"],
        "top_places": ["地点A"],
        "top_factions": ["势力A"],
        "turning_points": [{"chapter_no": 1, "title": "章节标题", "reason": "转折原因", "event": "事件"}],
        "source": "manual",
    }],
    "threads": [{
        "id": "fs-001",
        "title": "伏笔短标题",
        "setup_chapter": 1,
        "setup_quote": "原文证据（≤30字）",
        "keywords": ["关键词"],
        "status": "未回收",
        "payoff_chapter": None,
        "payoff_quote": "",
        "confidence": "high",
        "note": "人工复核备注",
        "source": "manual",
    }],
    "events": [{"chapter_no": 1, "event": "章节事件（人工确认）", "type": "冲突/转折/兑现", "importance": "high"}],
    "notes": ["该卡用于覆盖自动层的剧情弧/伏笔，或补充自动层漏掉的线索。"],
}

CARD_PROMPT = """# 剧情弧与伏笔人工复核提示词（plot）

先读 `plot/plot-map.md`、`plot/foreshadow-ledger.md` 与对应原文，再填 `plot-card.template.json`，写到：
`<deep-dive>/plot/cards/<名称>.json`（可多个文件），然后运行：

`python -X utf8 scripts/deep_dive.py plot scan "<小说.txt>" --book-map "<book-map.json>" --out "<deep-dive>" --cards "<deep-dive>/plot/cards" --strict`

要点：
1. `title` 必填，且 `arcs` / `threads` / `events` 至少填一项。
2. 剧情弧：建议按真实卷/单元案重划，写清 `chapter_start`、`chapter_end`、`summary`、`core_conflict`、`turning_points`。
3. 伏笔：`id` 与自动账本相同则覆盖；建议至少写 `setup_chapter`、`setup_quote`、`keywords`、`status`（未回收/已回收/弃线）；有回收写 `payoff_chapter` 与 `payoff_quote`。
4. 引用 ≤30 字；不编造；不抄长段原文；没读到写“原文未提及”，推断写“推测”。
"""


def _write_outputs(rep: Dict[str, Any], out_dir: Path) -> Path:
    pdir = out_dir / "plot"
    pdir.mkdir(parents=True, exist_ok=True)
    (pdir / "plot-map.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    (pdir / "plot-map.md").write_text(render_md(rep), encoding="utf-8")
    (pdir / "plot-brief.md").write_text(render_brief(rep), encoding="utf-8")
    (pdir / "foreshadow-ledger.md").write_text(render_ledger_md(rep), encoding="utf-8")
    (pdir / "plot-map.html").write_text(render_html(rep), encoding="utf-8")
    (pdir / "plot-card.template.json").write_text(json.dumps(CARD_TEMPLATE, ensure_ascii=False, indent=2), encoding="utf-8")
    (pdir / "plot-prompt.md").write_text(CARD_PROMPT, encoding="utf-8")
    (pdir / "cards").mkdir(exist_ok=True)
    (pdir / "cards" / "_README.txt").write_text(
        "把人工复核卡放在本目录（*.json），格式见 ../plot-card.template.json；\n"
        "复跑：python -X utf8 scripts/deep_dive.py plot scan \"<小说.txt>\" --book-map \"<book-map.json>\" --out \"<deep-dive>\" --cards \"<deep-dive>/plot/cards\" --strict\n",
        encoding="utf-8",
    )
    return pdir


def cmd_scan(args: argparse.Namespace) -> int:
    out_dir = Path(args.out).expanduser()
    rep = analyze(
        source=args.source, book_map_path=args.book_map or "", out_dir=out_dir,
        cards_arg=args.cards or "", arc_size=args.arc_size,
    )
    _write_outputs(rep, out_dir)
    s = rep["summary"]
    print(f"剧情账本完成：{s['chapters']} 章 | 剧情弧 {s['arcs']} | 关键转折 {s['turning_points']} | "
          f"伏笔 {s['threads']}（未回收 {s['threads_open']} / 已回收候选 {s['threads_paid']}） | 人工卡 {s['manual_cards_valid']}")
    print(f"输出目录：{out_dir / 'plot'}")
    if args.strict and (s["manual_cards_invalid"] > 0 or s["manual_cards_valid"] == 0):
        print("STRICT：缺少有效人工卡或存在无效卡，返回 2。", file=sys.stderr)
        return 2
    return 0


def _load_rep(args: argparse.Namespace) -> Dict[str, Any]:
    d = args.dir if hasattr(args, "dir") else args.deep_dir
    p = Path(d).expanduser()
    if p.is_dir():
        p = p / "plot" / "plot-map.json"
    if not p.is_file():
        raise FileNotFoundError(f"找不到 plot-map.json: {p}")
    return json.loads(p.read_text(encoding="utf-8"))


def cmd_query(args: argparse.Namespace) -> int:
    rep = _load_rep(args)
    out: Dict[str, Any] = {"query": {}, "result": []}
    if args.chapter is not None:
        n = int(args.chapter)
        ch = next((c for c in rep["chapters"] if int(c["chapter_no"]) == n), None)
        arc = next((a for a in rep["arcs"] if int(a.get("chapter_start", 0)) <= n <= int(a.get("chapter_end", 0))), None)
        active = [t for t in rep["threads"] if int(t.get("setup_chapter") or 0) <= n and (
            t.get("payoff_chapter") in (None, "") or int(t.get("payoff_chapter") or 0) >= n
        )]
        out["query"] = {"chapter": n}
        out["result"] = {"chapter": ch, "arc": arc, "active_threads": active}
        if args.json:
            print(json.dumps(out, ensure_ascii=False, indent=2))
            return 0
        if not ch:
            print(f"第{n}章：未找到")
            return 0
        print(f"第{n}章 · {ch['title']}")
        print(f"事件：{ch['event']}")
        print(f"冲突：{'/'.join(ch['conflicts'])} | 强度：{ch['intensity']} | 章末钩子：{ch['ending_hook']}（{ch['ending_quote']}）")
        print(f"人物：{'、'.join(ch['characters']) or '原文未提及'} | 地点：{'、'.join(ch['places']) or '原文未提及'} | 势力：{'、'.join(ch['factions']) or '原文未提及'}")
        if arc:
            print(f"所在剧情弧：{arc['id']} {arc['name']}（{arc['chapter_start']}-{arc['chapter_end']}）")
            print(f"弧摘要：{arc['summary']}")
        print(f"进行中伏笔候选（{len(active)}）：")
        for t in active[:12]:
            print(f"  - {t['id']} 第{t['setup_chapter']}章 [{t['status']}] {clip(t['setup_quote'], 48)}")
        return 0
    if args.arc:
        key = str(args.arc)
        arcs = [a for a in rep["arcs"] if str(a.get("id")) == key or key in str(a.get("name", ""))]
        if key.isdigit():
            n = int(key)
            arcs = [a for a in rep["arcs"] if int(a.get("chapter_start", 0)) <= n <= int(a.get("chapter_end", 0))]
        out["query"] = {"arc": key}
        out["result"] = arcs
        if args.json:
            print(json.dumps(out, ensure_ascii=False, indent=2))
            return 0
        for a in arcs:
            print(f"{a['id']} · {a['name']}（{a['chapter_start']}-{a['chapter_end']}）")
            print(a["summary"])
            print("转折：" + "；".join(f"第{t['chapter_no']}章 {t['title']}" for t in a.get("turning_points") or []))
        return 0
    if args.open or args.thread:
        threads = rep["threads"]
        if args.open:
            threads = [t for t in threads if t.get("status") in ("未回收", "open", "待回收")]
        if args.thread:
            q = str(args.thread)
            threads = [t for t in threads if q in str(t.get("id")) or q in str(t.get("title")) or q in str(t.get("setup_quote"))]
        out["query"] = {"open": bool(args.open), "thread": args.thread}
        out["result"] = threads
        if args.json:
            print(json.dumps(out, ensure_ascii=False, indent=2))
            return 0
        for t in threads:
            print(f"{t['id']} [{t['status']}] 第{t['setup_chapter']}章：{t['setup_quote']}")
            if t.get("payoff_chapter"):
                print(f"    回收候选：第{t['payoff_chapter']}章：{t['payoff_quote']}")
        return 0
    q = str(args.q or "").strip()
    if not q:
        print("请指定 --chapter / --arc / --open / --thread / --q 之一")
        return 1
    ql = q.lower()
    arcs = [a for a in rep["arcs"] if ql in json.dumps(a, ensure_ascii=False).lower()]
    threads = [t for t in rep["threads"] if ql in json.dumps(t, ensure_ascii=False).lower()]
    chs = [c for c in rep["chapters"] if ql in json.dumps(c, ensure_ascii=False).lower()]
    out["query"] = {"q": q}
    out["result"] = {"arcs": arcs, "threads": threads, "chapters": chs[:100]}
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0
    print(f"匹配：剧情弧 {len(arcs)} | 伏笔 {len(threads)} | 章节 {len(chs)}")
    for a in arcs[:10]:
        print(f"  [弧] {a['id']} {a['name']}")
    for t in threads[:15]:
        print(f"  [伏笔] {t['id']} [{t['status']}] 第{t['setup_chapter']}章 {clip(t['setup_quote'], 46)}")
    for c in chs[:15]:
        print(f"  [章] 第{c['chapter_no']}章 {c['title_clean']} — {clip(c['event'], 52)}")
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    rep = _load_rep(args)
    n = int(args.chapter)
    max_no = max((int(c["chapter_no"]) for c in rep["chapters"]), default=0)
    arc = next((a for a in rep["arcs"] if int(a.get("chapter_start", 0)) <= n <= int(a.get("chapter_end", 0))), None)
    prev = next((c for c in rep["chapters"] if int(c["chapter_no"]) == n - 1), None)
    active = [t for t in rep["threads"] if int(t.get("setup_chapter") or 0) <= n and (
        t.get("payoff_chapter") in (None, "") or int(t.get("payoff_chapter") or 0) >= n
    )]
    report: Dict[str, Any] = {
        "chapter": n, "max_chapter": max_no, "arc": arc, "previous_chapter": prev,
        "active_threads": active, "warnings": [], "draft": None,
    }
    if args.draft:
        fp = Path(args.draft)
        if fp.is_file():
            text = fp.read_text(encoding="utf-8")
            body = re.sub(r"\s+", "", text)
            dial = round(sum(len(x) for x in re.findall(r"[“\"]([^”\"]{2,})[”\"]", text)) / max(1, len(body)), 3)
            sents = split_sentences(text)
            tail = "".join(sents[-2:]) if sents else text[-80:]
            hook = "有钩子" if (any(w in tail for w in HOOK_ENDING_WORDS + PAYOFF_CUES) or "？" in tail or "?" in tail or "！" in tail) else "章末钩子偏弱"
            hit_threads = []
            for t in active:
                kws = t.get("keywords") or []
                if any(k and k in text for k in kws):
                    hit_threads.append(t["id"])
            warnings = []
            if len(body) < 1200:
                warnings.append(f"草稿偏短（{len(body)}字，参考均值约 2500 字）")
            if hook != "有钩子":
                warnings.append("章末未见明显钩子（悬念/反转/新麻烦/对白/动作）")
            if not hit_threads and active:
                warnings.append("草稿未触达任何进行中的伏笔关键词（可能正常，也可能是孤立章）")
            report["draft"] = {
                "path": str(fp), "chars": len(body), "dialogue_ratio": dial,
                "hook": hook, "ending": clip(sents[-1] if sents else "", 40),
                "thread_hits": hit_threads, "warnings": warnings,
            }
            report["warnings"] = warnings
        else:
            report["warnings"].append(f"草稿文件不存在：{fp}")
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 2 if args.strict and report["warnings"] else 0
    print(f"第{n}章写前检查（全书 {max_no} 章）")
    if arc:
        print(f"剧情弧：{arc['id']} {arc['name']}（{arc['chapter_start']}-{arc['chapter_end']}）")
        print(f"弧摘要：{arc['summary']}")
    if prev:
        print(f"上一章：第{prev['chapter_no']}章 {prev['title_clean']} — {prev['event']}")
        print(f"上一章章末：{prev['ending_hook']} | {prev['ending_quote']}")
    print(f"进行中伏笔候选（{len(active)}）：")
    for t in active[:15]:
        print(f"  - {t['id']} 第{t['setup_chapter']}章 [{t['status']}] {clip(t['setup_quote'], 48)}")
    if report["draft"]:
        d = report["draft"]
        print(f"草稿：{d['chars']}字 | 对白比 {d['dialogue_ratio']} | {d['hook']} | 章末：{d['ending']}")
        print(f"触达伏笔：{'、'.join(d['thread_hits']) or '无'}")
        for w in report["warnings"]:
            print(f"  ⚠ {w}")
    if args.strict and report["warnings"]:
        return 2
    return 0


def add_plot_subparser(parser: argparse.ArgumentParser) -> None:
    sub = parser.add_subparsers(dest="plot_command", required=True)

    ps = sub.add_parser("scan", help="剧情结构/伏笔账本扫描：剧情弧、转折、章节事件、伏笔埋设与回收候选")
    ps.add_argument("source", help="小说 txt 文件或目录")
    ps.add_argument("--book-map", default="", help="book-map.json（可选，用于章节字数等指标）")
    ps.add_argument("--out", required=True, help="deep-dive 输出目录")
    ps.add_argument("--arc-size", type=int, default=30, help="剧情弧切分章数（默认 30，不代表作者原卷）")
    ps.add_argument("--cards", default="", help="人工卡 JSON 或目录；默认 <out>/plot/cards")
    ps.add_argument("--strict", action="store_true", help="要求至少 1 张有效人工卡且无无效卡，否则返回 2")
    ps.set_defaults(func=cmd_scan)

    pq = sub.add_parser("query", help="查询章节事件/剧情弧/伏笔")
    pq.add_argument("dir", help="deep-dive 目录或 plot-map.json")
    pq.add_argument("--chapter", type=int, help="章节号")
    pq.add_argument("--arc", help="剧情弧 id（如 arc-001）或章节号")
    pq.add_argument("--open", action="store_true", help="只列未回收伏笔")
    pq.add_argument("--thread", help="按伏笔 id/标题/埋设句过滤")
    pq.add_argument("--q", help="全文关键词搜索剧情弧/伏笔/章节")
    pq.add_argument("--json", action="store_true", help="输出 JSON")
    pq.set_defaults(func=cmd_query)

    pc = sub.add_parser("check", help="写前检查：前情、剧情弧、进行中伏笔；给草稿检查长度/钩子/伏笔触达")
    pc.add_argument("dir", help="deep-dive 目录或 plot-map.json")
    pc.add_argument("--chapter", type=int, required=True, help="要写的章节号")
    pc.add_argument("--draft", default="", help="可选：本章草稿 txt")
    pc.add_argument("--json", action="store_true", help="输出 JSON")
    pc.add_argument("--strict", action="store_true", help="有警告时返回 2")
    pc.set_defaults(func=cmd_check)


def dispatch_plot(args: argparse.Namespace) -> int:
    return int(args.func(args) or 0)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="plot_atlas.py", description="全书剧情结构、剧情弧、章节事件与伏笔账本")
    add_plot_subparser(p)
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    p = build_parser()
    args = p.parse_args(argv)
    try:
        return dispatch_plot(args)
    except FileNotFoundError as e:
        print(f"错误：{e}", file=sys.stderr)
        return 1
    except json.JSONDecodeError as e:
        print(f"错误：JSON 解析失败：{e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())