#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""
arts_atlas.py — 百艺体系拆解（Arts Atlas · v3.9）

定位：
  - 一套总纲：assets/arts-taxonomy.json（24 类 = 已有四艺 + 20 类补全）
  - 两个执行器：martial_atlas.py 负责 7 类武学；本脚本负责 17 类百艺/杂术，
    并在总览中引用 martial 的 7 类，不复制武学实体卡。
  - 自动层只摘原文候选、同句证据与关键词线索；缺失字段一律写「原文未提及」，
    推断标「推测/自动判断」，人工卡确认后标「人工确认」。不编造设定。

用法：
  python -X utf8 deep_dive.py arts scan <源小说> --book-map <...> --out <项目>\deep-dive
  python -X utf8 deep_dive.py arts scan <源小说> --book-map <...> --out <项目>\deep-dive --cards <...\arts\cards> --strict
  python -X utf8 deep_dive.py arts taxonomy --out <项目>\deep-dive
"""
from __future__ import annotations

import argparse
import html as _html
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

VERSION = "3.9"
SCHEMA = "novel-style-forge/arts-map@1"
SKILL_ROOT = Path(__file__).resolve().parent.parent
TAXONOMY_PATH = SKILL_ROOT / "assets" / "arts-taxonomy.json"
CARRIER_TEMPLATE_PATH = SKILL_ROOT / "assets" / "arts-carrier-template.json"

MARTIAL_CATEGORY_MAP = {
    "内功心法": "neigong", "内功": "neigong", "心法": "neigong",
    "炼体": "liti", "外功": "liti", "炼体/外功": "liti", "横练": "liti",
    "炼神": "lianshen", "心境": "lianshen", "精神秘术": "lianshen", "元神": "lianshen",
    "兵器武技": "wuji", "武技": "wuji", "拳掌腿指": "wuji", "拳掌": "wuji", "兵刃": "wuji",
    "轻功身法": "qinggong", "轻功": "qinggong", "身法": "qinggong",
    "暗器": "anqi",
    "御物": "yuwu", "御剑": "yuwu", "飞剑": "yuwu", "御物/飞剑": "yuwu",
    # 旧版 martial 把医术/阵法符箓也扫进武学分类，这里做兼容引用，不复制实体
    "医术": "yishu", "阵法符箓": "zhenfa", "阵法": "zhenfa", "符箓": "fuwen",
}

BAD_START_CHARS = set("这那门种套张枚座本部卷道个颗粒瓶株把柄尊一几两每某滴用有份人杯碗团缕丝股口块根支批堆层重十百千万半点斤比吨名位众")
BAD_PREFIXES = (
    "大量", "很多", "不少", "一些", "许多", "收入", "头发", "全部", "所有", "这些", "那些",
    "天一滴", "区区", "一滴", "点点",
    "这门", "那门", "一种", "一套", "这本", "那本", "这部", "那种", "这种",
    "布置", "布下", "施展", "使用", "催动", "启动", "祭出", "拿出", "得到", "获得",
    "修炼", "炼制", "炼成", "画出", "刻下", "记载", "名为", "叫做", "所谓", "服用",
    "服下", "吞下", "写下", "留下", "找到", "发现", "学会", "掌握", "催发", "激活",
    "制成", "制作", "配制", "制",
)
STOP_CHARS = set("的了是在我你他她它这那吗呢吧没不没和与就才都也还把被给让从到得着过很太更最再又只刚正将已经能会可要想着说看听做去来进出起上下里外前后中内间对些多几每某卖买送找偷教谁哪啥门")
BAD_WORDS = (
    "布置", "突破", "没有", "无视", "一切", "隔绝", "施展", "修炼", "使用", "催动", "拿出",
    "得到", "知道", "交流", "出去", "年轻", "不光", "可以", "一个", "这个", "那个", "什么",
    "怎么", "如果", "因为", "所以", "但是", "然后", "已经", "还是", "就是", "不是", "自己",
    "扩散", "品丹", "漂亮", "好看", "精致", "华丽", "不错", "溃散", "消散", "魂飞魄散",
    "契丹", "奚人", "形同", "如同", "犹如", "仿佛", "好像",
    "对方", "大家", "众人", "身上", "浑身", "嘴里", "手里", "心里", "眼中", "脸上", "专门",
    "针对", "针对", "许多", "不少", "一些", "那些", "这些", "各种", "所有", "整个", "其中",
    "收入", "头发", "收回", "消散", "涣散", "零零", "散散", "小杯", "普通", "低阶", "高阶", "小小", "一大", "一大杯", "品仙", "五十", "喝一", "一杯", "长老", "三十", "四十", "二十", "供大", "大量", "子灵", "几滴", "滴灵", "功法引导", "相当于", "长期喝", "引导丹",
    "里面", "外面", "上面", "下面", "前面", "后面", "中间", "旁边", "附近", "周围",
)
CARRIER_SUFFIXES = {
    "丹方", "丹经", "丹诀", "丹谱", "丹书", "阵图", "阵盘", "阵旗", "阵诀", "大阵",
    "医经", "药方", "秘方", "古方", "药典", "医案", "针法", "符谱", "符宝", "符器", "符纹", "符经",
    "毒经", "毒方", "毒谱", "机关图", "机关兽", "兽契", "兽袋", "驭兽环", "曲谱", "琴谱", "箫谱",
    "笛谱", "棋谱", "诗谱", "画作", "书帖", "卦经", "星盘", "龙脉图", "风水局",
}
GENERIC_NAMES = {
    "功法", "武学", "神通", "秘籍", "丹药", "灵丹", "仙丹", "灵药", "药液", "毒液", "血液",
    "阵法", "符箓", "符文", "医书", "医术", "药方", "古方", "药液", "分散", "消毒液",
    "七星盘", "金丹", "毒经", "蛊术", "机关", "傀儡", "灵兽", "异兽",
    "心法", "内功", "外功", "招式", "兵器", "法器", "灵器", "道器", "乐器", "曲谱",
}

CARD_TEMPLATE = {
    "title": "百艺人工卡标题",
    "entries": [
        {
            "name": "条目名称（必填，须与原文一致）",
            "class_id": "dandao",
            "aliases": [],
            "faction_refs": [],
            "power_source": "",
            "function": {"primary": "", "secondary": [], "effect_summary": ""},
            "method": {"steps": [], "materials_tools": [], "environment": "", "recipe": ""},
            "conditions": [],
            "tier": {"label": "", "rank": None, "scale": ""},
            "costs": [],
            "risks": [],
            "counters": [],
            "acquisition": "",
            "secrecy": {"level": "", "rules": [], "penalty": ""},
            "carriers": [],
            "lineage_refs": [],
            "hooks": [],
            "knowledge_state": {"truth": "", "public_belief": "", "protagonist_belief": "", "enemy_belief": ""},
            "evidence": [{"chapter": 1, "quote": "原文短证（≤30字）"}],
            "confidence": "人工确认",
            "status": "人工确认",
            "gaps": []
        }
    ],
    "class_notes": [
        {"class_id": "yishu", "present": True, "note": "原文已出现/未出现说明（可选）"}
    ],
    "carriers": [],
    "interfaces": [],
    "hooks": [],
    "suggestions": []
}


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _taxonomy() -> Dict[str, Any]:
    if not TAXONOMY_PATH.is_file():
        raise FileNotFoundError(f"缺少百艺总纲：{TAXONOMY_PATH}")
    return _load_json(TAXONOMY_PATH)


def _load_book_map(book_map_arg: str) -> Dict[str, Any]:
    if not book_map_arg:
        return {}
    p = Path(book_map_arg).expanduser()
    if not p.is_file():
        return {}
    try:
        return _load_json(p)
    except Exception:
        return {}


def _collect_source_text(source: str) -> Tuple[str, str]:
    p = Path(source).expanduser()
    if not p.exists():
        raise FileNotFoundError(f"源文件不存在：{p}")
    if p.is_dir():
        files = sorted([x for x in p.rglob("*") if x.suffix.lower() in (".txt", ".md") and x.is_file()])
        if not files:
            raise FileNotFoundError(f"目录中没有 .txt/.md 文件：{p}")
        chunks = []
        for f in files:
            try:
                chunks.append(f.read_text(encoding="utf-8", errors="ignore"))
            except Exception:
                chunks.append(f.read_text(encoding="gb18030", errors="ignore"))
        return "\n".join(chunks), p.name
    try:
        text = p.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        text = p.read_text(encoding="gb18030", errors="ignore")
    return text, p.stem


def _split_chapters(text: str) -> List[Tuple[int, str, str]]:
    pat = re.compile(r"(?m)^\s*(第\s*[0-9０-９零一二三四五六七八九十百千万两]+\s*章[^\n]{0,80})\s*$")
    parts = pat.split(text)
    chapters: List[Tuple[int, str, str]] = []
    if len(parts) >= 3:
        idx = 0
        for i in range(1, len(parts), 2):
            title = parts[i].strip()
            body = parts[i + 1] if i + 1 < len(parts) else ""
            m = re.search(r"第\s*([0-9０-９零一二三四五六七八九十百千万两]+)\s*章", title)
            no = _cn_num(m.group(1)) if m else idx + 1
            if no <= 0:
                no = idx + 1
            chapters.append((no, title, body))
            idx += 1
    if not chapters:
        chapters = [(1, "全文", text)]
    return chapters


def _cn_num(s: str) -> int:
    s = s.strip().translate(str.maketrans("０１２３４５６７８９", "0123456789"))
    if s.isdigit():
        return int(s)
    digits = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
    units = {"十": 10, "百": 100, "千": 1000, "万": 10000}
    total, section, num = 0, 0, 0
    for ch in s:
        if ch in digits:
            num = digits[ch]
        elif ch in units:
            u = units[ch]
            if u >= 10000:
                section = (section + num) * u
                total += section
                section = 0
            else:
                if num == 0:
                    num = 1
                section += num * u
            num = 0
        else:
            continue
    return total + section + num


def _sentences(chapters: List[Tuple[int, str, str]]) -> List[Tuple[int, str, str]]:
    out: List[Tuple[int, str, str]] = []
    for no, title, body in chapters:
        for raw in re.split(r"(?<=[。！？!?；;…])|\n+", body):
            s = re.sub(r"\s+", " ", raw).strip()
            if 4 <= len(s) <= 220:
                out.append((no, title, s))
    return out


def _ev(no: int, title: str, quote: str, cue: str = "", max_len: int = 84) -> Dict[str, Any]:
    q = re.sub(r"\s+", " ", quote).strip()
    if len(q) > max_len:
        q = q[:max_len] + "…"
    return {"chapter": no, "title": title, "quote": q, "cue": cue}


def _clean_name(raw: str, suffix: str) -> str:
    name = raw.strip()
    changed = True
    while changed and name:
        changed = False
        for p in BAD_PREFIXES:
            if name.startswith(p) and len(name) - len(p) >= 1:
                name = name[len(p):]
                changed = True
                break
        if changed:
            continue
        while name and name[0] in BAD_START_CHARS and len(name) > 1:
            # 保留“百草解毒丹/百花…”等以数词开头的真实专名
            if name[0] in "百千万" and name[1] in "草花兽艺器药毒丹剑法宝":
                break
            name = name[1:]
            changed = True
    return name


def _context_ok(text: str, start: int, end: int, suffix: str, name: str = "") -> bool:
    """对歧义后缀补原文语境校验：符需符箓/画符语境，散需药散/散剂语境。"""
    win = text[max(0, start - 16):min(len(text), end + 16)]
    if suffix == "符":
        cues = ("符箓", "符篆", "灵符", "神符", "符咒", "符纸", "符水", "画符", "制符", "符修", "符师", "符道", "符阵", "符宝", "符纹", "符经", "符谱")
        return any(c in win or c in name for c in cues)
    if suffix == "散":
        cues = ("药散", "丹散", "散剂", "金创", "止血", "解毒", "清热", "药材", "研末", "内服", "外敷")
        return any(c in win or c in name for c in cues)
    if suffix == "傀儡" and len(name) > 4:
        return False
    return True


def _valid_candidate(name: str, suffix: str, char_names: Tuple[str, ...] = ()) -> bool:
    if len(name) < 2 or len(name) > 7:
        return False
    if name[0] in BAD_START_CHARS:
        return False
    if name == suffix or name in GENERIC_NAMES:
        return False
    if any(ch in STOP_CHARS for ch in name):
        return False
    if any(w in name for w in BAD_WORDS):
        return False
    for cn in char_names:
        if cn and len(cn) >= 2 and name != cn and name.startswith(cn):
            return False
    return True


def _extract_candidates(text: str, cls: Dict[str, Any], char_names: Tuple[str, ...] = ()) -> List[Dict[str, Any]]:
    cand: Dict[str, int] = {}
    class_names = {str(cls.get("name") or "")} | {str(x) for x in (cls.get("aliases") or [])}
    for suf in cls.get("name_suffixes") or []:
        if not suf:
            continue
        pat = re.compile(r"([\u4e00-\u9fa5]{2,4})" + re.escape(suf))
        for m in pat.finditer(text):
            nxt = text[m.end():m.end() + 1]
            if nxt and nxt in "乱落开去来走布发为出的了在地里上中下外尽":
                continue
            name = _clean_name(m.group(1) + suf, suf)
            if name in class_names:
                continue
            if _valid_candidate(name, suf, char_names) and _context_ok(text, m.start(), m.end(), suf, name):
                cand[name] = cand.get(name, 0) + 1
    for suf in cls.get("pattern_suffixes") or []:
        if not suf:
            continue
        pat = re.compile(r"([\u4e00-\u9fa5]{2,4})" + re.escape(suf))
        for m in pat.finditer(text):
            nxt = text[m.end():m.end() + 1]
            if nxt and nxt in "乱落开去来走布发为出的了在地里上中下外尽":
                continue
            name = _clean_name(m.group(1) + suf, suf)
            if name in class_names:
                continue
            if not _valid_candidate(name, suf, char_names):
                continue
            if not _context_ok(text, m.start(), m.end(), suf, name):
                continue
            if len(name) <= 2 and text.count(name) < 3:
                continue
            cand[name] = cand.get(name, 0) + 1
    items = []
    for n, c in cand.items():
        # 真正出现次数以全文计数为准；太短且只出现一两次的候选不进入条目卡，避免噪声
        total = text.count(n)
        if total < 2:
            continue
        if len(n) <= 2 and total < 3:
            continue
        items.append((n, total))
    items.sort(key=lambda kv: (-kv[1], -len(kv[0]), kv[0]))
    return [{"name": n, "hits": c} for n, c in items[:8]]


def _find_ev(sents: List[Tuple[int, str, str]], needle: str, max_n: int = 2) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for no, title, s in sents:
        if needle in s:
            out.append(_ev(no, title, s, needle))
            if len(out) >= max_n:
                break
    return out


def _empty_art_entry(name: str, class_id: str, mentions: int, evs: List[Dict[str, Any]], role: str) -> Dict[str, Any]:
    return {
        "id": "",
        "class_id": class_id,
        "name": name,
        "aliases": [],
        "mentions": mentions,
        "chapters": sorted({e.get("chapter") for e in evs if e.get("chapter")}),
        "role": role,
        "faction_refs": [],
        "power_source": "原文未提及",
        "function": {"primary": "原文未提及", "secondary": [], "effect_summary": "原文未提及"},
        "method": {"steps": [], "materials_tools": [], "environment": "原文未提及", "recipe": "原文未提及"},
        "conditions": [],
        "tier": {"label": "原文未提及", "rank": None, "scale": "原文未提及"},
        "costs": [],
        "risks": [],
        "counters": [],
        "acquisition": "原文未提及",
        "secrecy": {"level": "原文未提及", "rules": [], "penalty": "原文未提及"},
        "carriers": [],
        "lineage_refs": [],
        "hooks": [],
        "knowledge_state": {"truth": "原文未提及", "public_belief": "原文未提及", "protagonist_belief": "原文未提及", "enemy_belief": "原文未提及"},
        "evidence": evs,
        "confidence": "低（自动关键词候选）" if mentions < 4 else "中（自动关键词候选）",
        "status": "自动候选",
        "gaps": [],
    }


MISSING_FIELDS = (
    ("faction_refs", "所属势力"), ("power_source", "力量来源"), ("function", "功能定位"),
    ("method", "方法/配方"), ("conditions", "修炼条件"), ("tier", "等级品阶"),
    ("costs", "代价"), ("risks", "风险反噬"), ("counters", "克制/反制"),
    ("acquisition", "获取途径"), ("secrecy", "门禁保密"), ("lineage_refs", "传承"),
)


def _is_empty(v: Any) -> bool:
    if v is None:
        return True
    if isinstance(v, str):
        return v.strip() in ("", "原文未提及", "—", "无")
    if isinstance(v, (list, dict)):
        return len(v) == 0
    return False


def _deep_merge(dst: Any, src: Any) -> Any:
    if isinstance(dst, dict) and isinstance(src, dict):
        out = dict(dst)
        for k, v in src.items():
            if k in out and isinstance(out[k], dict) and isinstance(v, dict):
                out[k] = _deep_merge(out[k], v)
            elif not _is_empty(v):
                out[k] = v
        return out
    return src if not _is_empty(src) else dst


def _load_cards(cards_arg: str, out_dir: Path) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    paths: List[Path] = []
    if cards_arg:
        p = Path(cards_arg).expanduser()
        if p.is_file():
            paths = [p]
        elif p.is_dir():
            paths = sorted(p.glob("*.json"))
    else:
        d = out_dir / "arts" / "cards"
        if d.is_dir():
            paths = sorted(d.glob("*.json"))
    cards: List[Dict[str, Any]] = []
    bad: List[Dict[str, Any]] = []
    for p in paths:
        try:
            doc = _load_json(p)
        except Exception as e:
            bad.append({"file": str(p), "reason": f"JSON 解析失败：{e}"})
            continue
        items = doc if isinstance(doc, list) else [doc]
        for i, card in enumerate(items):
            if not isinstance(card, dict):
                bad.append({"file": str(p), "index": i, "reason": "卡片不是对象"})
                continue
            title = str(card.get("title") or card.get("name") or "").strip()
            if not title:
                bad.append({"file": str(p), "index": i, "reason": "缺 title"})
                continue
            # 允许单条目简卡：{title/name, class_id, ...}
            if not any(k in card for k in ("entries", "class_notes", "carriers", "interfaces", "hooks", "suggestions", "world_power_source")) and card.get("class_id"):
                card = {"title": title, "entries": [card]}
            card["_file"] = str(p)
            card["_title"] = title
            cards.append(card)
    return cards, bad


def _apply_cards(rep: Dict[str, Any], cards: List[Dict[str, Any]], tax: Dict[str, Any]) -> List[Dict[str, Any]]:
    class_by_id = {c["id"]: c for c in rep.get("classes") or []}
    entry_by_name: Dict[str, Dict[str, Any]] = {e["name"]: e for e in rep.get("entries") or []}
    id_seq = len(rep.get("entries") or []) + 1
    carrier_seq = len(rep.get("carriers") or []) + 1
    bad: List[Dict[str, Any]] = []
    for card in cards:
        title = card.get("_title") or "未命名人工卡"
        suppressed = {str(x).strip() for x in (card.get("suppress_auto_classes") or []) if str(x).strip()}
        if suppressed:
            kept = [e for e in rep.get("entries") or [] if not (e.get("status") == "自动候选" and e.get("class_id") in suppressed)]
            if len(kept) != len(rep.get("entries") or []):
                rep["entries"] = kept
                entry_by_name = {e["name"]: e for e in kept}
        # 1) entries
        entries = card.get("entries")
        if isinstance(entries, dict):
            entries = [entries]
        for ent in entries or []:
            if not isinstance(ent, dict):
                bad.append({"card": title, "reason": "entries 中存在非对象"})
                continue
            name = str(ent.get("name") or "").strip()
            cid = str(ent.get("class_id") or "").strip()
            if not cid:
                cname = str(ent.get("class_name") or "").strip()
                for c in tax.get("classes") or []:
                    if cname and (cname == c["name"] or cname in (c.get("aliases") or [])):
                        cid = c["id"]
                        break
            if not name:
                bad.append({"card": title, "reason": "entries 条目缺 name"})
                continue
            if cid not in class_by_id:
                bad.append({"card": title, "reason": f"条目《{name}》class_id 无效：{cid or '空'}"})
                continue
            if class_by_id[cid].get("owner_module") != "arts":
                bad.append({"card": title, "reason": f"条目《{name}》属于武学类 {class_by_id[cid]['name']}，请走 martial 人工卡，避免重复实体"})
                continue
            if name in entry_by_name:
                target = entry_by_name[name]
                if target.get("class_id") != cid:
                    bad.append({"card": title, "reason": f"条目《{name}》class_id 与自动层不一致（{target.get('class_id')} vs {cid}）"})
                    continue
                target.update({k: v for k, v in ent.items() if k not in ("class_id",) and not _is_empty(v)})
                if "gaps" in ent:
                    target["gaps"] = list(ent.get("gaps") or [])
                target["status"] = "人工确认"
                target["confidence"] = "人工确认"
            else:
                new_e = _empty_art_entry(name, cid, 0, list(ent.get("evidence") or []), "人工补录")
                new_e["id"] = f"by{id_seq:03d}"
                id_seq += 1
                entry_by_name[name] = new_e
                rep.setdefault("entries", []).append(new_e)
                rep.setdefault("_entries_new", []).append(new_e)
                target = new_e
                target.update({k: v for k, v in ent.items() if k != "class_id"})
                if "gaps" in ent:
                    target["gaps"] = list(ent.get("gaps") or [])
                target["status"] = "人工确认"
                target["confidence"] = "人工确认"
        # 2) class notes
        for cn in card.get("class_notes") or []:
            if not isinstance(cn, dict):
                continue
            cid = str(cn.get("class_id") or "").strip()
            if cid not in class_by_id:
                bad.append({"card": title, "reason": f"class_notes 的 class_id 无效：{cid or '空'}"})
                continue
            cls = class_by_id[cid]
            if cn.get("present") is not None:
                cls["present"] = bool(cn.get("present"))
                cls["status"] = "人工确认"
            if cn.get("note"):
                cls["manual_note"] = str(cn.get("note"))
        # 3) carriers
        for car in card.get("carriers") or []:
            if not isinstance(car, dict):
                continue
            name = str(car.get("name") or "").strip()
            cid = str(car.get("class_id") or "").strip()
            if not name or cid not in class_by_id:
                bad.append({"card": title, "reason": f"carrier 无效：{name or '缺 name'} / {cid or '缺 class_id'}"})
                continue
            item = dict(car)
            item.setdefault("id", f"bc{carrier_seq:03d}")
            item.setdefault("class_id", cid)
            item["status"] = "人工确认"
            carrier_seq += 1
            rep.setdefault("carriers", []).append(item)
        # 4) interfaces
        for itf in card.get("interfaces") or []:
            if not isinstance(itf, dict):
                continue
            f, t = str(itf.get("from") or ""), str(itf.get("to") or "")
            if f not in class_by_id or t not in class_by_id:
                bad.append({"card": title, "reason": f"interface 类别无效：{f or '空'} → {t or '空'}"})
                continue
            item = dict(itf)
            item["source"] = "人工卡"
            item["evidence_status"] = "人工确认"
            rep.setdefault("interfaces", []).append(item)
        # 5) hooks / suggestions / world power source
        for hk in card.get("hooks") or []:
            if isinstance(hk, dict) and hk.get("name"):
                item = dict(hk)
                item["source"] = "人工卡"
                rep.setdefault("hooks", []).append(item)
        for sg in card.get("suggestions") or []:
            if isinstance(sg, str) and sg.strip():
                rep.setdefault("suggestions", []).append(sg.strip())
        wps = card.get("world_power_source")
        if isinstance(wps, dict) and wps.get("primary"):
            rep["world_power_source"] = _deep_merge(rep.get("world_power_source") or {}, wps)
            rep["world_power_source"]["status"] = "人工确认"
    return bad


def analyze(source: str, book_map_arg: str, out_dir: Path, cards_arg: str = "") -> Dict[str, Any]:
    tax = _taxonomy()
    text, src_name = _collect_source_text(source)
    chapters = _split_chapters(text)
    sents = _sentences(chapters)
    bm = _load_book_map(book_map_arg)
    label = str(bm.get("label") or src_name or "未命名").strip()

    martial_path = out_dir / "martial" / "martial-map.json"
    martial = _load_json(martial_path) if martial_path.is_file() else {}
    martial_arts = martial.get("arts") if isinstance(martial, dict) else []

    # 每个类别的关键词计数与证据
    class_ev: Dict[str, List[Dict[str, Any]]] = {}
    class_chapters: Dict[str, List[int]] = {}
    class_mentions: Dict[str, int] = {}
    for cls in tax.get("classes") or []:
        cid = cls["id"]
        kws = [k for k in (cls.get("keywords") or []) if k]
        mentions = sum(text.count(k) for k in kws)
        class_mentions[cid] = mentions
        evs: List[Dict[str, Any]] = []
        chs: List[int] = []
        if mentions:
            for no, title, s in sents:
                if any(k in s for k in kws):
                    if no not in chs:
                        chs.append(no)
                    if len(evs) < 4:
                        cue = next((k for k in kws if k in s), "")
                        evs.append(_ev(no, title, s, cue))
                    if len(evs) >= 4 and len(chs) >= 4:
                        break
        class_ev[cid] = evs
        class_chapters[cid] = sorted(chs)[:80]

    # 武学类引用（只引用，不复制实体）
    martial_refs: Dict[str, List[Dict[str, Any]]] = {}
    legacy_refs: Dict[str, List[Dict[str, Any]]] = {}
    for art in martial_arts or []:
        if not isinstance(art, dict):
            continue
        cat = str(((art.get("taxonomy") or {}).get("category")) or "").strip()
        cid = MARTIAL_CATEGORY_MAP.get(cat)
        if not cid:
            continue
        ref = {"id": art.get("id") or "", "name": art.get("name") or "", "category": cat, "mentions": art.get("mentions") or 0}
        owner = next((c for c in tax["classes"] if c["id"] == cid), {}).get("owner_module")
        if owner == "martial":
            martial_refs.setdefault(cid, []).append(ref)
        else:
            legacy_refs.setdefault(cid, []).append(ref)

    # arts 负责的 17 类做具名候选抽取
    entries: List[Dict[str, Any]] = []
    by_id = {c["id"]: c for c in tax["classes"]}
    char_names: Tuple[str, ...] = ()
    cpath = out_dir / "characters" / "characters.json"
    if cpath.is_file():
        try:
            cj = _load_json(cpath)
            char_names = tuple(str(x.get("name") or "") for x in (cj.get("characters") or [])[:120] if isinstance(x, dict))
        except Exception:
            char_names = ()
    seq = 1
    for cls in tax.get("classes") or []:
        cid = cls["id"]
        if cls.get("owner_module") != "arts":
            continue
        cands = _extract_candidates(text, cls, char_names)
        for cd in cands:
            name = cd["name"]
            evs = _find_ev(sents, name, 2)
            mentions = text.count(name)
            role = "载体" if any(name.endswith(s) for s in CARRIER_SUFFIXES) else "技艺/产物"
            e = _empty_art_entry(name, cid, mentions, evs, role)
            e["id"] = f"by{seq:03d}"
            seq += 1
            # 缺口
            gaps = [lab for fld, lab in MISSING_FIELDS if _is_empty(e.get(fld))]
            e["gaps"] = gaps
            entries.append(e)

    # 类别汇总
    classes_out: List[Dict[str, Any]] = []
    for cls in tax.get("classes") or []:
        cid = cls["id"]
        ents = [e for e in entries if e.get("class_id") == cid]
        refs = martial_refs.get(cid, [])
        legacy = legacy_refs.get(cid, [])
        present = bool(ents or refs or legacy)
        if (cls.get("owner_module") == "arts") and not ents and class_mentions.get(cid, 0) > 0:
            status = "仅有词频线索"
        elif present:
            status = "原文线索"
        else:
            status = "原文未提及"
        out = {
            "id": cid, "name": cls["name"], "aliases": cls.get("aliases") or [], "layer": cls["layer"],
            "domain": cls["domain"], "secondary_domains": cls.get("secondary_domains") or [],
            "owner_module": cls.get("owner_module") or "arts", "icon": cls.get("icon") or "🧩",
            "core": cls.get("core") or "", "uses": cls.get("uses") or [], "patterns": cls.get("patterns") or [],
            "five_elements": cls.get("five_elements") or {},
            "forbidden_triangle": cls.get("forbidden_triangle") or "",
            "environment_dependency": cls.get("environment_dependency") or "",
            "tier_scale": cls.get("tier_scale") or "",
            "interfaces": cls.get("interfaces") or [],
            "mentions": class_mentions.get(cid, 0), "chapters": class_chapters.get(cid, []),
            "evidence": class_ev.get(cid, []),
            "present": present, "status": status,
            "entries_count": len(ents),
            "examples": [e["name"] for e in ents[:6]] + [r["name"] for r in refs[:6]] + [("旧版引用：" + r["name"]) for r in legacy[:3]],
            "martial_refs": refs, "legacy_refs": legacy,
            "manual_note": "",
        }
        classes_out.append(out)

    # 世界总电源（自动关键词线索）
    pcounts: List[Dict[str, Any]] = []
    for kw in tax.get("world_power_sources") or []:
        if kw == "其他":
            continue
        c = text.count(kw)
        if c:
            pcounts.append({"name": kw, "mentions": c})
    pcounts.sort(key=lambda x: -x["mentions"])
    wps = {
        "primary": pcounts[0]["name"] if pcounts else "原文未提及",
        "candidates": pcounts[:6],
        "status": "自动关键词线索（需人工确认）" if pcounts else "原文未提及",
        "note": "只统计力量关键词出现频次，不等于世界总电源结论；人工卡可覆盖。",
    }

    # 接口：总纲边 + 原文是否两类均有线索
    present_ids = {c["id"] for c in classes_out if c["present"]}
    interfaces: List[Dict[str, Any]] = []
    for e in tax.get("interfaces") or []:
        both = e["from"] in present_ids and e["to"] in present_ids
        interfaces.append({
            "from": e["from"], "to": e["to"], "type": e.get("type") or "", "desc": e.get("desc") or "",
            "evidence_status": "两类均有原文线索（具体关系待人工确认）" if both else "总纲设计接口（原文未验证）",
            "source": "总纲",
        })

    carriers = [e for e in entries if e.get("role") == "载体"]
    rep: Dict[str, Any] = {
        "meta": {"tool": "arts_atlas.py", "version": VERSION, "schema": SCHEMA, "label": label, "source_file": src_name, "chapters": len(chapters)},
        "summary": {},
        "world_power_source": wps,
        "taxonomy_ref": {"asset": "assets/arts-taxonomy.json", "version": tax.get("version"), "classes_total": len(tax.get("classes") or [])},
        "classes": classes_out,
        "entries": entries,
        "carriers": carriers,
        "interfaces": interfaces,
        "hooks": [],
        "audit": [],
        "gaps": [],
        "suggestions": [],
        "manual": {"cards_loaded": 0, "cards_valid": 0, "bad_cards": [], "warnings": []},
    }

    # 人工卡合并
    cards, bad_load = _load_cards(cards_arg, out_dir)
    bad_apply = _apply_cards(rep, cards, tax) if cards else []
    rep["manual"] = {
        "cards_loaded": len(cards),
        "cards_valid": max(0, len(cards) - len(bad_apply) - len(bad_load)),
        "bad_cards": bad_load + bad_apply,
        "warnings": [],
    }

    # 重新汇总 classes（人工卡可能修改了 present/status 或新增了条目）
    by_class_entries: Dict[str, List[Dict[str, Any]]] = {}
    for e in rep["entries"]:
        by_class_entries.setdefault(e.get("class_id") or "", []).append(e)
    by_class_carriers: Dict[str, List[Dict[str, Any]]] = {}
    for c0 in rep.get("carriers") or []:
        by_class_carriers.setdefault(c0.get("class_id") or "", []).append(c0)
    for c in rep["classes"]:
        ents = by_class_entries.get(c["id"], [])
        cars = by_class_carriers.get(c["id"], [])
        c["entries_count"] = len(ents)
        c["carriers_count"] = len(cars)
        c["examples"] = [e["name"] for e in ents[:6]] + [x.get("name") for x in cars[:6] if x.get("name")] + [r["name"] for r in c.get("martial_refs") or []][:6]
        if c["status"] == "人工确认":
            if ents or cars:
                c["present"] = True
        c["gaps"] = []
        if c["present"] and c["owner_module"] == "arts" and not ents and not cars and not str(c.get("manual_note") or "").strip():
            c["gaps"].append("仅有词频/接口线索，尚未提取到具名条目，需人工卡确认")
        if c["owner_module"] == "arts" and not c["present"]:
            pass
        if c["owner_module"] == "martial" and not c["present"]:
            pass

    # 全局缺口
    gaps: List[Dict[str, Any]] = []
    for c in rep["classes"]:
        if c["present"] and c["owner_module"] == "arts" and not c["entries_count"] and not c.get("carriers_count") and not str(c.get("manual_note") or "").strip():
            gaps.append({"scope": "class", "id": c["id"], "name": c["name"], "gap": "原文有词频线索但无具名条目；需回原文确认/补人工卡"})
        for e in by_class_entries.get(c["id"], []):
            if e.get("gaps"):
                gaps.append({"scope": "entry", "id": e.get("id"), "name": e.get("name"), "gap": "缺字段：" + "、".join(e["gaps"])})
    for e in rep["entries"]:
        if e.get("status") == "人工确认":
            e["gaps"] = list(e.get("gaps") or [])
            continue
        if e.get("gaps") == [] and not e.get("gaps"):
            e["gaps"] = [lab for fld, lab in MISSING_FIELDS if _is_empty(e.get(fld))]
    rep["gaps"] = gaps

    # 自洽性六问
    present_classes = [c for c in rep["classes"] if c["present"]]
    active_arts = [c for c in present_classes if c["owner_module"] == "arts"]
    both_interfaces = [i for i in rep["interfaces"] if i.get("source") == "总纲" and i["from"] in present_ids and i["to"] in present_ids]
    entry_with_cost = sum(1 for e in rep["entries"] if not _is_empty(e.get("costs")) or not _is_empty(e.get("risks")))
    wps = rep["world_power_source"]
    wps_manual = wps.get("status") == "人工确认"
    audit = [
        {"id": "power_source", "question": query(tax, "power_source"), "status": "pass" if wps_manual else ("warn" if pcounts else "unknown"),
         "finding": (f"人工确认：{wps.get('primary')}" if wps_manual else (f"自动关键词首位：{wps.get('primary')}（{pcounts[0]['mentions'] if pcounts else 0} 次）；需人工确认是否世界总电源" if pcounts else "原文未检出力量关键词")),
         "suggestion": "在人工卡 world_power_source 中写明主电源与例外，再判断各类别是否接在同一套电源上。"},
        {"id": "overlap", "question": query(tax, "overlap"), "status": "warn" if len(present_classes) >= 8 else "unknown",
         "finding": f"本书有线索的类别 {len(present_classes)} 个（其中 arts 负责 {len(active_arts)} 个）；自动层无法判断效果重叠，只提示多类同时活跃。",
         "suggestion": "优先核对同时出现在同一战斗/剧情场景的两类：如医术×毒术、阵法×符文、御兽×蛊术，确认谁主导、谁辅助、谁被克制。"},
        {"id": "low_tier_prep", "question": query(tax, "low_tier_prep"), "status": "unknown",
         "finding": "自动层未抽取具体越阶战例；需人工卡记录“低阶靠什么准备越阶、代价是什么”。",
         "suggestion": "给 2–3 个越阶场景补人工卡：材料/阵法/符箓/毒/傀儡分别能弥补多少战力、消耗多少资源。"},
        {"id": "resource_cost", "question": query(tax, "resource_cost"), "status": "warn" if entry_with_cost == 0 else "unknown",
         "finding": f"具名条目 {len(rep['entries'])} 个，其中带已填代价/风险的 {entry_with_cost} 个；自动层默认不编造代价。",
         "suggestion": "为高提及条目补 costs / risks：丹道补丹毒与药材、阵法补灵石与地脉、符补材料与废符、御兽补养成周期。"},
        {"id": "interfaces", "question": query(tax, "interfaces"), "status": "pass" if len(both_interfaces) >= 4 else ("warn" if both_interfaces else "unknown"),
         "finding": f"总纲接口 {len(rep['interfaces'])} 条，其中两端在本书均有线索的 {len(both_interfaces)} 条。",
         "suggestion": "把“两类都出现”升级为“具体如何上下游”：谁供给材料、谁负责选址、谁反制谁，并挂章节证据。"},
        {"id": "loss_recovery", "question": query(tax, "loss_recovery"), "status": "unknown",
         "finding": "自动层未抽取失传/断资源后的替代路径；需人工卡确认世界是否还能转。",
         "suggestion": "至少为本书主线依赖的一类写“断了会怎样”：断药材、断地脉、断符纸、断灵兽、断传承后的替代与崩盘后果。"},
    ]
    rep["audit"] = audit

    # 自动建议
    auto_sugs: List[str] = []
    if active_arts:
        top = sorted(active_arts, key=lambda c: -int(c.get("mentions") or 0))[:3]
        if rep["gaps"]:
            auto_sugs.append("优先复核高提及百艺类：" + "、".join(f"{c['name']}（{c['mentions']}词次/{c['entries_count']}条目）" for c in top) + "；自动候选只作线索，回原文补人工卡后再定稿。")
        else:
            parts = []
            for c in top:
                if not c["entries_count"] and not c.get("carriers_count") and c.get("manual_note"):
                    parts.append(f"{c['name']}（人工核查：仅有职业/泛称，无具名条目）")
                else:
                    parts.append(f"{c['name']}（{c['entries_count']}条目/{c.get('carriers_count',0)}载体）")
            auto_sugs.append("高提及百艺类已人工复核：" + "、".join(parts) + "；全局缺口已清零。")
    if not any(c["id"] == "dandao" and c["present"] for c in rep["classes"]):
        auto_sugs.append("本书未检出丹道线索：不代表世界没有炼丹，只说明原文未提及；如后续仿写需要炼丹，需自建设定并检查与医术/毒术的接口。")
    if rep["gaps"] or not wps_manual or rep["manual"]["bad_cards"]:
        auto_sugs.append("先补世界总电源与 2–3 个核心条目的人工卡，再跑一次 --strict；严格模式要求至少 1 张有效卡且 0 张坏卡。")
    else:
        auto_sugs.append("世界总电源与核心条目已人工确认、全局缺口清零；后续若新增原文线索或换新书仿写，按人工卡模板增量补录并重跑 arts scan --strict 验证。")
    auto_sugs.append("载体（丹方/阵图/符谱/毒经/机关图/兽契/曲谱）不要塞进武功秘籍模板：武功秘籍走 martial-manual，其他载体走 assets/arts-carrier-template.json。")
    rep["suggestions"] = auto_sugs + [s for s in (rep.get("suggestions") or []) if s not in auto_sugs]

    # 汇总
    type_counts: Dict[str, int] = {}
    for e in rep["entries"]:
        type_counts[e.get("class_id") or ""] = type_counts.get(e.get("class_id") or "", 0) + 1
    rep["summary"] = {
        "classes_total": len(rep["classes"]),
        "classes_present": len(present_classes),
        "classes_absent": len(rep["classes"]) - len(present_classes),
        "martial_classes_present": len([c for c in present_classes if c["owner_module"] == "martial"]),
        "arts_classes_present": len(active_arts),
        "entries": len(rep["entries"]),
        "carriers": len(rep["carriers"]),
        "interfaces": len(rep["interfaces"]),
        "interfaces_both_present": len(both_interfaces),
        "hooks": len(rep["hooks"]),
        "gaps": len(rep["gaps"]),
        "cards_loaded": rep["manual"]["cards_loaded"],
        "cards_valid": rep["manual"]["cards_valid"],
        "bad_cards": len(rep["manual"]["bad_cards"]),
        "auto_entries": len([e for e in rep["entries"] if e.get("status") == "自动候选"]),
        "manual_entries": len([e for e in rep["entries"] if e.get("status") == "人工确认"]),
    }
    # 清除内部临时键
    rep.pop("_entries_new", None)
    return rep


def query(tax: Dict[str, Any], qid: str) -> str:
    for q in tax.get("audit_questions") or []:
        if q.get("id") == qid:
            return q.get("question") or ""
    return qid


def _md(v: Any) -> str:
    if v is None:
        return "—"
    if isinstance(v, (list, tuple)):
        return "、".join(_md(x) for x in v) if v else "—"
    if isinstance(v, dict):
        return "；".join(f"{k}：{_md(x)}" for k, x in v.items() if not _is_empty(x)) or "—"
    return str(v).replace("|", "／").replace("\n", " ")


def render_md(rep: Dict[str, Any]) -> str:
    s = rep["summary"]
    L: List[str] = []
    L.append(f"# 百艺体系拆解（Arts Atlas）· {rep['meta'].get('label')}")
    L.append("")
    L.append(f"- 对标：{rep['meta'].get('label')}｜{rep['meta'].get('chapters')} 章｜24 类总纲｜本书有线索 {s['classes_present']} 类｜具名条目 {s['entries']}｜载体 {s['carriers']}｜人工卡 {s['cards_valid']} 张（坏卡 {s['bad_cards']}）")
    L.append("- 口径：一套总纲（24 类 = 已有四艺 + 20 类补全）；martial_atlas 负责 7 类武学，本模块负责 17 类百艺/杂术并引用武学类，不复制实体。自动层只做原文候选与关键词线索；缺失字段写「原文未提及」，推断标「推测/自动判断」，人工卡确认后标「人工确认」。")
    L.append("")
    L.append("## 一、世界总电源（自动关键词线索）")
    L.append(f"- 首位候选：**{_md(rep['world_power_source'].get('primary'))}**｜状态：{_md(rep['world_power_source'].get('status'))}")
    if rep["world_power_source"].get("candidates"):
        L.append("- 候选频次：" + "；".join(f"{x['name']} {x['mentions']} 次" for x in rep["world_power_source"]["candidates"]))
    L.append(f"- 说明：{rep['world_power_source'].get('note')}")
    L.append("")
    L.append("## 二、24 类总纲矩阵")
    L.append("| 类别 | 层 | 域 | 负责模块 | 本书状态 | 词次 | 具名条目 | 代表/引用 |")
    L.append("|---|---|---|---|---|---:|---:|---|")
    for c in rep["classes"]:
        L.append(f"| {c['icon']} {c['name']} | {c['layer']} | {c['domain']} | {c['owner_module']} | {c['status']} | {c['mentions']} | {c['entries_count']} | {_md(c['examples'][:4])} |")
    L.append("")
    L.append("## 三、本书百艺类别详情（按总纲顺序）")
    for c in rep["classes"]:
        if not c["present"] and c["owner_module"] == "martial":
            continue
        L.append(f"### {c['icon']} {c['name']}（{c['layer']}·{c['domain']}·{c['owner_module']}）")
        L.append(f"- 核心：{c['core']}")
        L.append(f"- 典型用途：{_md(c['uses'])}")
        fe = c.get("five_elements") or {}
        L.append("- 五要素：" + "；".join(f"{k}：{_md(v)}" for k, v in fe.items()))
        L.append(f"- 不可能三角：{c['forbidden_triangle']}｜环境依赖：{c['environment_dependency']}｜品阶口径：{c['tier_scale']}")
        if c.get("martial_refs"):
            L.append("- 武学引用（由 martial 负责，不复制实体）：" + "；".join(f"{r['name']}（{r['id']}，{r['category']}）" for r in c["martial_refs"]))
        if c.get("legacy_refs"):
            L.append("- 旧版 martial 兼容引用：" + "；".join(f"{r['name']}（{r['id']}，{r['category']}）" for r in c["legacy_refs"]))
        ents = [e for e in rep["entries"] if e.get("class_id") == c["id"]]
        if ents:
            L.append("- 自动/人工条目：" + "；".join(f"{e['name']}（{e['id']}，{e['mentions']}次，{e['status']}）" for e in ents))
        elif c["present"] and c["owner_module"] == "arts":
            L.append("- 自动层只检出词频线索，尚未抽取具名条目。")
        if c.get("evidence"):
            L.append("- 原文短证：" + "；".join(f"第{e['chapter']}章「{e['quote']}」" for e in c["evidence"][:2]))
        if c.get("manual_note"):
            L.append(f"- 人工备注：{c['manual_note']}")
        L.append("")
    L.append("## 四、具名条目卡（自动候选，需人工复核）")
    if not rep["entries"]:
        L.append("- 原文尚未提取到具名条目；请用 `arts-prompt.md` 与 `arts-card.template.json` 补人工卡。")
    for e in rep["entries"]:
        L.append(f"### {e['name']}（{e['id']} · {e['class_id']} · {e['status']}）")
        L.append(f"- 提及：{e['mentions']} 次｜角色：{e['role']}｜置信：{e['confidence']}")
        for k in ("power_source", "function", "method", "conditions", "tier", "costs", "risks", "counters", "acquisition", "secrecy", "lineage_refs", "hooks", "knowledge_state"):
            L.append(f"- {k}：{_md(e.get(k))}")
        if e.get("evidence"):
            L.append("- 证据：" + "；".join(f"第{x['chapter']}章「{x['quote']}」" for x in e["evidence"]))
        if e.get("gaps"):
            L.append("- 缺口：" + "、".join(e["gaps"]))
        L.append("")
    L.append("## 五、载体（丹方/阵图/符谱/毒经/机关图/兽契/曲谱等）")
    if not rep["carriers"]:
        L.append("- 自动层暂未识别到明确载体名；人工卡可用 `assets/arts-carrier-template.json` 补录。")
    for c in rep["carriers"]:
        L.append(f"- {c.get('name')}（{c.get('id', '—')}，{c.get('class_id', '—')}）")
    L.append("")
    L.append("## 六、上下游接口")
    L.append("| 从 | 到 | 类型 | 关系说明 | 原文证据状态 |")
    L.append("|---|---|---|---|---|")
    for i in rep["interfaces"]:
        L.append(f"| {i['from']} | {i['to']} | {_md(i.get('type'))} | {_md(i.get('desc'))} | {_md(i.get('evidence_status'))} |")
    L.append("")
    L.append("## 七、自洽性六问审计")
    for a in rep["audit"]:
        L.append(f"- **[{a['status']}] {a['question']}**")
        L.append(f"  - 发现：{a['finding']}")
        L.append(f"  - 建议：{a['suggestion']}")
    L.append("")
    L.append("## 八、缺口与建议")
    if rep["gaps"]:
        for g in rep["gaps"][:40]:
            L.append(f"- [{g['scope']}] {g.get('name')}：{g['gap']}")
    else:
        L.append("- 暂无全局缺口。")
    L.append("")
    for sg in rep["suggestions"]:
        L.append(f"- {sg}")
    L.append("")
    return "\n".join(L)


def render_brief(rep: Dict[str, Any]) -> str:
    s = rep["summary"]
    L = [f"# 百艺体系一页版 · {rep['meta'].get('label')}", ""]
    L.append(f"- 24 类总纲：本书有线索 {s['classes_present']} 类（arts {s['arts_classes_present']} / martial {s['martial_classes_present']}）；无迹象 {s['classes_absent']} 类")
    L.append(f"- 具名条目 {s['entries']}（自动 {s['auto_entries']} / 人工 {s['manual_entries']}）；载体 {s['carriers']}；接口 {s['interfaces']}（两端均有线索 {s['interfaces_both_present']}）；人工卡 {s['cards_valid']} 张 / 坏卡 {s['bad_cards']} 张")
    L.append(f"- 世界总电源候选：{rep['world_power_source'].get('primary')}（{rep['world_power_source'].get('status')}）")
    L.append("")
    L.append("## 有线索类别")
    for c in rep["classes"]:
        if c["present"]:
            L.append(f"- {c['icon']} {c['name']}（{c['layer']}·{c['domain']}）｜词次 {c['mentions']}｜条目 {c['entries_count']}｜{c['status']}")
    L.append("")
    L.append("## 自洽性提醒")
    for a in rep["audit"]:
        if a["status"] in ("warn", "unknown"):
            L.append(f"- [{a['status']}] {a['question']}：{a['suggestion']}")
    return "\n".join(L)


def render_html(rep: Dict[str, Any]) -> str:
    import html as H
    def esc(v: Any) -> str:
        return H.escape("" if v is None else str(v))
    s = rep["summary"]
    label = rep["meta"].get("label") or "未命名"
    css = """
:root{--ink:#1f2933;--muted:#6b7280;--line:#d9d2c3;--paper:#fbf8f1;--card:#fffdf8;--accent:#7c4a2d;--gold:#a87932;--ok:#2f6f4e;--warn:#9a5b12;--bad:#9b2c2c}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font-family:"Noto Sans SC","Microsoft YaHei",system-ui,sans-serif;line-height:1.65}
.wrap{max-width:1280px;margin:0 auto;padding:22px 16px 70px}
header{background:linear-gradient(135deg,#2f241c,#5b3a26 55%,#7c4a2d);color:#fff8ea;border-radius:16px;padding:22px 24px}
header h1{margin:0 0 6px;font-size:25px}header p{margin:4px 0;color:#f3e6d3;font-size:13px}
.nav{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0 0}.nav a{color:#fff3df;text-decoration:none;border:1px solid rgba(255,255,255,.35);border-radius:999px;padding:3px 10px;font-size:12px}
.stats{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:10px;margin:16px 0}
.stat{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:11px;text-align:center}.stat b{display:block;font-size:21px;color:var(--accent)}.stat span{font-size:12px;color:var(--muted)}
.tabs{display:flex;flex-wrap:wrap;gap:6px;margin:12px 0}.tab{border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:999px;padding:6px 12px;cursor:pointer;font-size:13px}.tab.active{background:var(--accent);color:#fff;border-color:var(--accent)}
.panel{display:none}.panel.active{display:block}
section.box{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:15px 16px;margin:14px 0}
h2{margin:0 0 10px;font-size:19px;color:#4b2f1c;border-left:5px solid var(--gold);padding-left:10px}
h3{margin:12px 0 6px;font-size:16px;color:#4b2f1c}
.grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px}
.cell{border:1px solid var(--line);border-radius:12px;padding:10px;background:#fff}.cell.off{opacity:.62;background:#f7f3ea}.cell .ico{font-size:20px}.cell b{display:block;font-size:14px}.cell small{color:var(--muted)}
.chip{display:inline-block;font-size:11px;padding:1px 7px;border-radius:999px;background:#efe3d1;color:#6d4528;margin:2px 3px 2px 0}
.chip.ok{background:#e0efe5;color:var(--ok)}.chip.warn{background:#f7e6c8;color:var(--warn)}.chip.bad{background:#f5dcdc;color:var(--bad)}
table{width:100%;border-collapse:collapse;font-size:13px}th,td{border:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}th{background:#f3eadb;color:#4b2f1c}tr:nth-child(even) td{background:#fdfaf4}
input[type=search]{width:100%;padding:9px 12px;border:1px solid var(--line);border-radius:10px;background:#fff;font-size:14px;margin:4px 0 10px}
details{border:1px solid var(--line);border-radius:12px;background:#fff;padding:9px 12px;margin:8px 0}summary{cursor:pointer;font-weight:600;color:#4b2f1c}
.ev{background:#f8f4ec;border-left:3px solid var(--gold);padding:6px 9px;margin:6px 0;font-size:12.5px;color:#4b3a2a}
.small{font-size:12px;color:var(--muted)}.entry{border:1px solid var(--line);border-radius:12px;background:#fff;padding:11px 13px;margin:8px 0}
.edge{display:flex;flex-wrap:wrap;align-items:center;gap:6px;font-size:13px;margin:6px 0}.arrow{color:var(--gold);font-weight:700}
.audit{border:1px solid var(--line);border-radius:12px;background:#fff;padding:10px 12px;margin:8px 0}.audit .st{font-size:11px;padding:2px 8px;border-radius:999px;margin-right:6px}.st.pass{background:#e0efe5;color:var(--ok)}.st.warn{background:#f7e6c8;color:var(--warn)}.st.unknown{background:#eee;color:#555}
.legend{display:flex;flex-wrap:wrap;gap:6px;margin:6px 0}.legend span{font-size:12px;padding:3px 8px;border-radius:999px;background:#f1e8d7}
@media(max-width:960px){.grid{grid-template-columns:repeat(2,minmax(0,1fr))}.stats{grid-template-columns:repeat(3,1fr)}}
@media(max-width:560px){.grid{grid-template-columns:1fr}.stats{grid-template-columns:repeat(2,1fr)}}
"""
    L: List[str] = []
    L.append("<!DOCTYPE html><html lang='zh-CN'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>")
    L.append(f"<title>百艺体系拆解 · {esc(label)}</title><style>{css}</style></head><body><div class='wrap'>")
    L.append(f"<header><h1>🏯 《{esc(label)}》百艺体系拆解 · Arts Atlas</h1>")
    L.append("<p>一套总纲：24 类 = 已有四艺（丹道/阵法/医术/符文）+ 20 类补全｜道—术—艺—杂 × 己身·外物·场域·他者·天机</p>")
    L.append("<p class='small' style='color:#f3e6d3'>自动层只做原文候选、关键词线索与证据定位；缺失字段写「原文未提及」，推断标「推测/自动判断」，人工卡确认后标「人工确认」。武学 7 类由 martial 负责，本页只引用不复制。</p>")
    L.append("<div class='nav'>")
    for rel, txt in (("../index.html", "🧭 项目总览"), ("../martial/martial-map.html", "🥋 武学体系"), ("../world/world-map.html", "🗺️ 世界地图"), ("../systems/system-map.html", "⚔️ 系统"), ("../meridians/meridians-map.html", "🫀 经脉图谱")):
        L.append(f"<a href='{rel}'>{txt}</a>")
    L.append("</div></header>")
    L.append("<div class='stats'>")
    for val, lab in ((s["classes_total"], "总纲类别"), (s["classes_present"], "本书有线索"), (s["entries"], "具名条目"), (s["carriers"], "载体"), (s["interfaces_both_present"], "有线索接口"), (s["cards_valid"], "人工卡")):
        L.append(f"<div class='stat'><b>{esc(val)}</b><span>{esc(lab)}</span></div>")
    L.append("</div>")
    L.append("<div class='tabs'>")
    tabs = [("overview", "📌 总览"), ("matrix", "🧱 24类矩阵"), ("classes", "📖 类别卡"), ("entries", "🔍 条目卡"), ("interfaces", "🔗 产业链/接口"), ("audit", "⚖️ 自洽审计"), ("gaps", "🧩 缺口与建议")]
    for i, (tid, txt) in enumerate(tabs):
        L.append(f"<button class='tab{' active' if i == 0 else ''}' data-tab='{tid}'>{txt}</button>")
    L.append("</div>")

    # Overview
    L.append("<div id='overview' class='panel active'>")
    L.append("<section class='box'><h2>⚡ 世界总电源（自动关键词线索）</h2>")
    L.append(f"<p><b>{esc(rep['world_power_source'].get('primary'))}</b> <span class='chip warn'>{esc(rep['world_power_source'].get('status'))}</span></p>")
    if rep["world_power_source"].get("candidates"):
        L.append("<p class='small'>候选频次：" + "；".join(f"{esc(x['name'])} {esc(x['mentions'])} 次" for x in rep["world_power_source"]["candidates"]) + "</p>")
    L.append(f"<p class='small'>{esc(rep['world_power_source'].get('note'))}</p></section>")
    L.append("<section class='box'><h2>🧭 五域 × 四层定位</h2><div class='legend'>")
    L.append("<span>道：根本法</span><span>术：应用技</span><span>艺：百艺</span><span>杂：杂学</span><span>己身 / 外物 / 场域 / 他者 / 天机</span></div>")
    L.append("<p class='small'>每个类别只归一个主域（次要域另记）；交叉只在效果层发生，避免同物异名/同名异物。</p></section>")
    L.append("<section class='box'><h2>✅ 最先要做的 3 件事</h2><ul>")
    top = sorted([c for c in rep["classes"] if c["present"] and c["owner_module"] == "arts"], key=lambda c: -int(c.get("mentions") or 0))[:3]
    if top:
        for c in top:
            L.append(f"<li>复核 {c['icon']} <b>{esc(c['name'])}</b>：{esc(c['mentions'])} 词次 / {esc(c['entries_count'])} 具名条目，回原文补人工卡。</li>")
    L.append("<li>补世界总电源与 2–3 个核心条目的五要素（力量来源、门槛、工具材料、代价反噬、反制）。</li>")
    L.append("<li>把“两类都出现”的接口升级为具体的上下游关系与章节证据。</li></ul></section>")
    L.append("</div>")

    # Matrix
    L.append("<div id='matrix' class='panel'><section class='box'><h2>🧱 24 类总览矩阵</h2>")
    L.append("<input id='classQ' type='search' placeholder='🔍 输入类别、层、域或状态过滤…'><table id='classT'><thead><tr><th>类别</th><th>层</th><th>域</th><th>负责</th><th>本书状态</th><th>词次</th><th>条目</th><th>代表 / 引用</th></tr></thead><tbody>")
    for c in rep["classes"]:
        L.append(f"<tr><td>{c['icon']} <b>{esc(c['name'])}</b></td><td>{esc(c['layer'])}</td><td>{esc(c['domain'])}</td><td>{esc(c['owner_module'])}</td><td>{esc(c['status'])}</td><td>{esc(c['mentions'])}</td><td>{esc(c['entries_count'])}</td><td>{esc('、'.join(c['examples'][:4]) or '—')}</td></tr>")
    L.append("</tbody></table></section></div>")

    # Classes
    L.append("<div id='classes' class='panel'><section class='box'><h2>📖 类别卡（总纲定义 + 本书线索）</h2>")
    L.append("<input id='classCardQ' type='search' placeholder='🔍 过滤类别卡…'>")
    for c in rep["classes"]:
        fe = c.get("five_elements") or {}
        tag = "ok" if c["present"] else ""
        L.append(f"<details class='class-card'><summary>{c['icon']} {esc(c['name'])} <span class='chip {tag}'>{esc(c['status'])}</span> <span class='small'>{esc(c['layer'])}·{esc(c['domain'])} · {esc(c['owner_module'])} · {esc(c['mentions'])}词次/{esc(c['entries_count'])}条目</span></summary>")
        L.append(f"<p><b>核心：</b>{esc(c['core'])}</p><p><b>典型用途：</b>{esc('、'.join(c['uses']))}</p>")
        L.append("<table><tbody>")
        for k, v in fe.items():
            L.append(f"<tr><th style='width:130px'>{esc(k)}</th><td>{esc(v)}</td></tr>")
        L.append("</tbody></table>")
        L.append(f"<p class='small'><b>不可能三角：</b>{esc(c['forbidden_triangle'])}<br><b>环境依赖：</b>{esc(c['environment_dependency'])}<br><b>品阶口径：</b>{esc(c['tier_scale'])}</p>")
        if c.get("martial_refs"):
            L.append("<p class='small'>武学引用（martial 负责）：" + "；".join(f"{esc(r['name'])}（{esc(r['id'])}）" for r in c["martial_refs"]) + "</p>")
        if c.get("legacy_refs"):
            L.append("<p class='small'>旧版 martial 兼容引用：" + "；".join(f"{esc(r['name'])}（{esc(r['id'])}）" for r in c["legacy_refs"]) + "</p>")
        if c.get("evidence"):
            for ev in c["evidence"][:2]:
                L.append(f"<div class='ev'>第{esc(ev['chapter'])}章「{esc(ev['quote'])}」</div>")
        if c.get("manual_note"):
            L.append(f"<p class='small'>人工备注：{esc(c['manual_note'])}</p>")
        L.append("</details>")
    L.append("</section></div>")

    # Entries
    L.append("<div id='entries' class='panel'><section class='box'><h2>🔍 具名条目卡（自动候选，需人工复核）</h2>")
    if not rep["entries"]:
        L.append("<p class='small'>原文尚未提取到具名条目。请按 arts-prompt.md 回原文阅读，用 arts-card.template.json 补人工卡后重跑 --strict。</p>")
    else:
        L.append("<input id='entryQ' type='search' placeholder='🔍 输入条目名、类别或状态过滤…'>")
        for e in rep["entries"]:
            L.append(f"<div class='entry'><h3>{esc(e['name'])} <span class='chip'>{esc(e['id'])}</span> <span class='chip {'ok' if e['status']=='人工确认' else 'warn'}'>{esc(e['status'])}</span></h3>")
            L.append(f"<p class='small'>类别：{esc(e['class_id'])}｜提及 {esc(e['mentions'])} 次｜{esc(e['role'])}｜置信：{esc(e['confidence'])}</p>")
            L.append("<table><tbody>")
            for k, lab in (("power_source", "力量来源"), ("function", "功能定位"), ("method", "方法/配方"), ("conditions", "修炼条件"), ("tier", "等级品阶"), ("costs", "代价"), ("risks", "风险反噬"), ("counters", "克制/反制"), ("acquisition", "获取途径"), ("secrecy", "门禁保密"), ("lineage_refs", "传承"), ("hooks", "剧情钩子")):
                L.append(f"<tr><th style='width:110px'>{lab}</th><td>{esc(_md(e.get(k)))}</td></tr>")
            L.append("</tbody></table>")
            if e.get("evidence"):
                for ev in e["evidence"][:2]:
                    L.append(f"<div class='ev'>第{esc(ev['chapter'])}章「{esc(ev['quote'])}」</div>")
            if e.get("gaps"):
                L.append(f"<p class='small'>缺口：{esc('、'.join(e['gaps']))}</p>")
            L.append("</div>")
    L.append("</section></div>")

    # Interfaces
    L.append("<div id='interfaces' class='panel'><section class='box'><h2>🔗 产业链 / 上下游接口</h2>")
    L.append("<p class='small'>实线=总纲设计接口；绿色=两端在本书均有原文线索（具体关系仍待人工确认）。</p>")
    for itf in rep["interfaces"]:
        both = "两类均有原文线索" in str(itf.get("evidence_status"))
        L.append(f"<div class='edge'><span class='chip'>{esc(itf['from'])}</span><span class='arrow'>→</span><span class='chip'>{esc(itf['to'])}</span><span class='chip {'ok' if both else ''}'>{esc(itf.get('type'))}</span><span class='small'>{esc(itf.get('desc'))} · {esc(itf.get('evidence_status'))}</span></div>")
    L.append("</section></div>")

    # Audit
    L.append("<div id='audit' class='panel'><section class='box'><h2>⚖️ 自洽性六问审计</h2>")
    for a in rep["audit"]:
        L.append(f"<div class='audit'><div><span class='st {esc(a['status'])}'>{esc(a['status'])}</span><b>{esc(a['question'])}</b></div><p class='small'>发现：{esc(a['finding'])}</p><p class='small'>建议：{esc(a['suggestion'])}</p></div>")
    L.append("</section></div>")

    # Gaps
    L.append("<div id='gaps' class='panel'><section class='box'><h2>🧩 缺口与建议</h2>")
    if rep["gaps"]:
        L.append("<ul>" + "".join(f"<li>[{esc(g['scope'])}] {esc(g.get('name'))}：{esc(g['gap'])}</li>" for g in rep["gaps"][:60]) + "</ul>")
    else:
        L.append("<p class='small'>暂无全局缺口。</p>")
    L.append("<h3>建议</h3><ul>" + "".join(f"<li>{esc(x)}</li>" for x in rep["suggestions"]) + "</ul>")
    if rep["carriers"]:
        L.append("<h3>载体</h3><ul>" + "".join(f"<li>{esc(c.get('name'))}（{esc(c.get('id','—'))}，{esc(c.get('class_id','—'))}）</li>" for c in rep["carriers"]) + "</ul>")
    if rep["manual"].get("bad_cards"):
        L.append("<h3>坏卡 / 警告</h3><ul>" + "".join(f"<li>{esc(b.get('card') or b.get('file'))}：{esc(b.get('reason'))}</li>" for b in rep["manual"]["bad_cards"]) + "</ul>")
    L.append(f"<p class='small'>版本：{VERSION}｜总纲：assets/arts-taxonomy.json｜人工卡目录：arts/cards/</p>")
    L.append("</section></div>")

    js = """
(function(){
  var tabs = document.querySelectorAll('.tab');
  var panels = document.querySelectorAll('.panel');
  tabs.forEach(function(btn){
    btn.addEventListener('click', function(){
      tabs.forEach(function(b){ b.classList.remove('active'); });
      panels.forEach(function(p){ p.classList.remove('active'); });
      btn.classList.add('active');
      var el = document.getElementById(btn.getAttribute('data-tab'));
      if(el){ el.classList.add('active'); }
    });
  });
  function filterTable(inputId, tableId){
    var q = document.getElementById(inputId), t = document.getElementById(tableId);
    if(!q || !t) return;
    q.addEventListener('input', function(){
      var v = q.value.trim().toLowerCase();
      t.querySelectorAll('tbody tr').forEach(function(tr){
        tr.style.display = (!v || tr.textContent.toLowerCase().indexOf(v) >= 0) ? '' : 'none';
      });
    });
  }
  filterTable('classQ', 'classT');
  var cq = document.getElementById('classCardQ');
  if(cq){
    cq.addEventListener('input', function(){
      var v = cq.value.trim().toLowerCase();
      document.querySelectorAll('.class-card').forEach(function(d){
        d.style.display = (!v || d.textContent.toLowerCase().indexOf(v) >= 0) ? '' : 'none';
      });
    });
  }
  var eq = document.getElementById('entryQ');
  if(eq){
    eq.addEventListener('input', function(){
      var v = eq.value.trim().toLowerCase();
      document.querySelectorAll('.entry').forEach(function(d){
        d.style.display = (!v || d.textContent.toLowerCase().indexOf(v) >= 0) ? '' : 'none';
      });
    });
  }
})();
"""
    L.append(f"<script>{js}</script></div></body></html>")
    return "\n".join(L)


def render_prompt() -> str:
    return r"""# 百艺人工卡写作提示（Arts Atlas）

先真读原文，再写卡；不要凭关键词猜设定。每张卡 = 一个 JSON 文件，放在 `deep-dive/arts/cards/`。

## 先做 3 件事
1. 读 `arts-map.md`：确认本书出现/未出现的 24 类与自动候选条目。
2. 回原文核对：给每个要定稿的条目补 1–2 条原文短证（单条 ≤30 字，标章节）。
3. 复制 `arts-card.template.json` 填写；缺什么写 `原文未提及` 或留空，**不要编造**。

## 最小卡
```json
{
  "title": "本书百艺人工卡 1",
  "entries": [
    {
      "name": "原文条目名",
      "class_id": "yishu",
      "function": {"primary": "疗伤", "secondary": ["解毒"], "effect_summary": "原文摘要"},
      "method": {"steps": ["原文做法"], "materials_tools": ["银针"], "environment": "原文未提及", "recipe": "原文未提及"},
      "conditions": ["原文线索：..."],
      "tier": {"label": "原文未提及", "rank": null, "scale": "按原文"},
      "costs": ["原文线索：..."],
      "risks": ["原文线索：..."],
      "counters": ["原文线索：..."],
      "acquisition": "师承/秘境/...",
      "secrecy": {"level": "内门", "rules": [], "penalty": ""},
      "evidence": [{"chapter": 1, "quote": "原文短证"}],
      "confidence": "人工确认",
      "status": "人工确认"
    }
  ],
  "class_notes": [{"class_id": "dandao", "present": false, "note": "原文未提及炼丹；不代表世界没有"}],
  "suggestions": []
}
```

## 边界
- `class_id` 必须来自 `assets/arts-taxonomy.json`；武学 7 类请用 `martial` 人工卡，不要在本模块重复建实体。
- 丹方/阵图/符谱/毒经/机关图/兽契/曲谱等载体用 `carriers[]`，不要强行套进武功秘籍的“五境界—五招式”。
- 写完运行：`python -X utf8 deep_dive.py arts scan <源> --book-map <...> --out <deep-dive> --cards <...\arts\cards> --strict`
"""


def _write_scan_outputs(rep: Dict[str, Any], out_dir: Path) -> Path:
    arts_dir = out_dir / "arts"
    arts_dir.mkdir(parents=True, exist_ok=True)
    (arts_dir / "cards").mkdir(exist_ok=True)
    (arts_dir / "arts-map.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    (arts_dir / "arts-map.md").write_text(render_md(rep), encoding="utf-8")
    (arts_dir / "arts-brief.md").write_text(render_brief(rep), encoding="utf-8")
    (arts_dir / "arts-map.html").write_text(render_html(rep), encoding="utf-8")
    (arts_dir / "arts-card.template.json").write_text(json.dumps(CARD_TEMPLATE, ensure_ascii=False, indent=2), encoding="utf-8")
    (arts_dir / "arts-prompt.md").write_text(render_prompt(), encoding="utf-8")
    return arts_dir


def cmd_scan(args: argparse.Namespace) -> int:
    out_dir = Path(args.out).expanduser()
    rep = analyze(args.source, getattr(args, "book_map", "") or "", out_dir, getattr(args, "cards", "") or "")
    arts_dir = _write_scan_outputs(rep, out_dir)
    s = rep["summary"]
    print(f"[OK] 百艺体系拆解完成：{arts_dir}")
    print(f"24 类｜本书有线索 {s['classes_present']} 类（arts {s['arts_classes_present']} / martial {s['martial_classes_present']}）｜具名条目 {s['entries']}（自动 {s['auto_entries']} / 人工 {s['manual_entries']}）｜载体 {s['carriers']}｜接口 {s['interfaces']}｜人工卡 {s['cards_valid']} 张（坏卡 {s['bad_cards']}）")
    if rep["manual"]["bad_cards"]:
        for b in rep["manual"]["bad_cards"][:5]:
            print(f"[WARN] 坏卡：{b.get('card') or b.get('file')} -> {b.get('reason')}")
    print(f"HTML：{arts_dir / 'arts-map.html'}")
    if args.strict and (s["cards_valid"] < 1 or s["bad_cards"] > 0):
        print("[FAIL] --strict 要求至少 1 张有效人工卡且 0 张坏卡")
        return 2
    return 0


def render_taxonomy_html(tax: Dict[str, Any]) -> str:
    import html as H
    def esc(v: Any) -> str:
        return H.escape("" if v is None else str(v))
    css = """
:root{--ink:#1f2933;--muted:#6b7280;--line:#d9d2c3;--paper:#fbf8f1;--card:#fffdf8;--accent:#7c4a2d;--gold:#a87932}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font-family:"Noto Sans SC","Microsoft YaHei",system-ui,sans-serif;line-height:1.65}.wrap{max-width:1180px;margin:0 auto;padding:22px 16px 60px}header{background:linear-gradient(135deg,#2f241c,#5b3a26 55%,#7c4a2d);color:#fff8ea;border-radius:16px;padding:22px 24px}header h1{margin:0 0 6px;font-size:25px}header p{margin:3px 0;color:#f3e6d3;font-size:13px}h2{margin:0 0 10px;font-size:19px;color:#4b2f1c;border-left:5px solid var(--gold);padding-left:10px}section{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 16px;margin:14px 0}.grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}.c{border:1px solid var(--line);border-radius:12px;background:#fff;padding:11px}.c h3{margin:0 0 4px;font-size:15px;color:#4b2f1c}.small{font-size:12px;color:var(--muted)}.chip{display:inline-block;font-size:11px;padding:1px 7px;border-radius:999px;background:#efe3d1;color:#6d4528;margin:2px 3px 0 0}table{width:100%;border-collapse:collapse;font-size:13px}th,td{border:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}th{background:#f3eadb;color:#4b2f1c}@media(max-width:860px){.grid{grid-template-columns:1fr 1fr}}@media(max-width:560px){.grid{grid-template-columns:1fr}}
"""
    L = ["<!DOCTYPE html><html lang='zh-CN'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"]
    L.append(f"<title>{esc(tax.get('name'))}</title><style>{css}</style></head><body><div class='wrap'>")
    L.append(f"<header><h1>🏯 {esc(tax.get('name'))}</h1><p>{esc(tax.get('description'))}</p><p class='small' style='color:#f3e6d3'>版本 {esc(tax.get('version'))}｜总纲只做分类坐标与接口，不替代任何小说的原文设定</p></header>")
    L.append("<section><h2>🧭 四层 × 五域</h2><p class='small'>" + "；".join(f"{x['name']}：{x['meaning']}" for x in tax["axes"]["layers"]) + "</p><p class='small'>" + "；".join(f"{x['name']}：{x['meaning']}" for x in tax["axes"]["domains"]) + "</p></section>")
    L.append("<section><h2>📚 24 类总纲</h2><div class='grid'>")
    for c in tax.get("classes") or []:
        L.append(f"<div class='c'><h3>{c['icon']} {esc(c['name'])}</h3><div><span class='chip'>{esc(c['layer'])}</span><span class='chip'>{esc(c['domain'])}</span><span class='chip'>{esc(c['owner_module'])}</span></div><p class='small'>{esc(c['core'])}</p><p class='small'>用途：{esc('、'.join(c['uses']))}</p></div>")
    L.append("</div></section>")
    L.append("<section><h2>🔗 上下游接口</h2><table><thead><tr><th>从</th><th>到</th><th>类型</th><th>说明</th></tr></thead><tbody>")
    for e in tax.get("interfaces") or []:
        L.append(f"<tr><td>{esc(e['from'])}</td><td>{esc(e['to'])}</td><td>{esc(e.get('type'))}</td><td>{esc(e.get('desc'))}</td></tr>")
    L.append("</tbody></table></section>")
    L.append("<section><h2>📐 统一品阶换算锚点</h2><table><thead><tr><th>层级</th><th>锚点</th></tr></thead><tbody>")
    for x in tax.get("tier_anchors") or []:
        L.append(f"<tr><td>{esc(x['label'])}</td><td>{esc(x['anchor'])}</td></tr>")
    L.append("</tbody></table><p class='small'>" + esc(tax.get("tier_note")) + "</p></section>")
    L.append("<section><h2>⚖️ 自洽性六问</h2><ol>" + "".join(f"<li>{esc(q['question'])}</li>" for q in tax.get("audit_questions") or []) + "</ol></section>")
    L.append("</div></body></html>")
    return "\n".join(L)


def cmd_taxonomy(args: argparse.Namespace) -> int:
    tax = _taxonomy()
    out_dir = Path(args.out).expanduser()
    arts_dir = out_dir / "arts"
    arts_dir.mkdir(parents=True, exist_ok=True)
    (arts_dir / "arts-taxonomy.html").write_text(render_taxonomy_html(tax), encoding="utf-8")
    lines = [f"# {tax.get('name')}", "", tax.get("description", ""), "", "## 24 类总纲", "", "| 类别 | 层 | 域 | 负责 | 核心 |", "|---|---|---|---|---|"]
    for c in tax.get("classes") or []:
        lines.append(f"| {c['icon']} {c['name']} | {c['layer']} | {c['domain']} | {c['owner_module']} | {_md(c.get('core'))} |")
    lines += ["", "## 自洽性六问", ""] + [f"- {q['question']}" for q in tax.get("audit_questions") or []]
    (arts_dir / "arts-taxonomy.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    design = {
        "schema": "novel-style-forge/arts-design@1",
        "note": "新书设定模式空白表：填 world_power_source、24 类 present/notes/五要素、接口与自洽审计。",
        "world_power_source": {"primary": "", "secondary": [], "notes": ""},
        "classes": [
            {"class_id": c["id"], "name": c["name"], "layer": c["layer"], "domain": c["domain"], "present": None, "notes": "", "five_elements": {k: "" for k in (c.get("five_elements") or {})}}
            for c in tax.get("classes") or []
        ],
        "interfaces": [],
        "audit": [],
    }
    (arts_dir / "arts-design-template.json").write_text(json.dumps(design, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] 百艺总纲已生成：{arts_dir / 'arts-taxonomy.html'}")
    print(f"类别 {len(tax.get('classes') or [])}｜接口 {len(tax.get('interfaces') or [])}｜空白设定表：{arts_dir / 'arts-design-template.json'}")
    return 0


def add_arts_subparser(parser: Any) -> None:
    sub = parser.add_subparsers(dest="arts_command", required=True)
    ps = sub.add_parser("scan", help="扫描目标小说的百艺体系，生成 24 类矩阵、条目卡、接口、自洽审计与 HTML")
    ps.add_argument("source", help="对标小说 txt/md 文件或目录")
    ps.add_argument("--book-map", default="", help="book_scan.py 生成的 book-map.json")
    ps.add_argument("--out", required=True, help="deep-dive 输出目录，产物写到 <out>/arts/")
    ps.add_argument("--cards", default="", help="人工卡 JSON 文件或目录；默认读 <out>/arts/cards/")
    ps.add_argument("--strict", action="store_true", help="严格模式：至少 1 张有效人工卡且 0 张坏卡，否则返回 2")
    ps.set_defaults(func=cmd_scan)

    pt = sub.add_parser("taxonomy", help="输出 24 类百艺总纲参考页与空白设定表（设计模式）")
    pt.add_argument("--out", required=True, help="deep-dive 输出目录，产物写到 <out>/arts/")
    pt.set_defaults(func=cmd_taxonomy)


def dispatch_arts(args: Any) -> int:
    return int(getattr(args, "func", lambda a: 1)(args) or 0)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="百艺体系拆解（Arts Atlas）")
    sub = ap.add_subparsers(dest="command", required=True)
    add_arts_subparser(sub)
    ns = ap.parse_args()
    raise SystemExit(dispatch_arts(ns))