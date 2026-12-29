#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""角色与世界观系统设计：武器库 / 饰品系统 / 货币系统 / 角色阶段配置 + 人工卡（v3.2）

自动层只从原文抽线索，不给角色/作者编造设定；没有证据的字段一律标「原文未提及」，
推断标「推测」，人工卡合并后标「人工确认」。
"""

from __future__ import annotations

import datetime as _dt
import html as html_lib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import book_scan as bs
import world_atlas as wa

VERSION = "3.2"
FIELD_MISSING = wa.FIELD_MISSING
FIELD_INFER = wa.FIELD_INFER
FIELD_SRC = wa.FIELD_SRC
FIELD_MANUAL = wa.FIELD_MANUAL

DISCLAIMER = (
    "角色与世界观系统自动层基于全书后缀候选、同句共现和关键词线索：武器/饰品/货币清单、"
    "功能效果、升级进阶、角色阶段配置都只摘录原文有证据的句子；没有命中就标「原文未提及」，"
    "分类/阶段/设计状态判断标「推测」或「自动判断」，不补设定。自动结果必须回原文复核并用人工卡确认。"
)

# ------------------------- 词表 -------------------------
WEAPON_SUFFIXES = [
    "匕首", "长剑", "短刀", "长刀", "短枪", "长枪", "飞刀", "飞剑", "法杖", "权杖", "长弓", "弩箭",
    "剑", "刀", "枪", "弓", "弩", "戟", "斧", "锤", "棍", "棒", "鞭", "锏", "镰", "矛", "盾", "针",
]
WEAPON_STANDALONE = {"飞剑", "匕首", "短刀", "长剑", "长枪", "长刀", "短剑", "盾牌"}
WEAPON_STOP = set("""
剑 刀 枪 弓箭 暗器 武器 兵器 宝剑 长剑 短剑 木剑 铁剑 佩剑 拔剑 出剑 收剑 持剑 挥剑 举剑 握剑 斩剑 刺剑 挡剑
剑芒 剑气 剑意 剑法 剑招 剑势 剑光 剑影 剑身 剑尖 剑柄 剑鞘 剑魂 剑灵 剑胎 剑骨 剑心 剑道 剑术
刀身 刀锋 刀光 刀气 刀法 刀意 刀招 刀芒 刀柄 刀刃 刀术 拳脚 手掌 手指 针刺 针法 一针 两针 三针 几针 根针 枚针 支针
长枪 短枪 火枪 手枪 步枪 机枪 水枪 气枪 麻醉枪 猎枪 枪口 枪声 枪法 枪膛 枪管 枪身 刀剑 人剑 招剑 御剑 施针 扎针 刀枪 护盾
""".split())
WEAPON_TECHNIQUE_WORDS = ("剑法", "剑诀", "剑招", "剑意", "剑势", "剑技", "刀法", "刀诀", "刀意", "刀招", "功法", "武技", "秘籍")

ACCESSORY_SUFFIXES = [
    "储物戒指", "空间戒指", "储物手镯", "储物袋", "乾坤袋", "鬼脸面具", "青岚玉佩", "青岚佩", "护身符", "储物戒",
    "玉佩", "灵戒", "戒指", "手镯", "项链", "吊坠", "耳环", "耳坠", "手链", "脚链", "符箓", "腰带",
    "发簪", "簪子", "发钗", "手表", "眼镜", "面具", "披风", "法衣", "道袍", "玉牌", "令牌", "徽章", "胸针",
    "珠子", "灵珠", "玉佩挂件",
]
ACCESSORY_STANDALONE = {
    "储物戒指", "空间戒指", "储物手镯", "储物袋", "乾坤袋", "鬼脸面具", "青岚玉佩", "青岚佩", "护身符", "储物戒",
    "玉佩", "灵戒", "戒指", "手镯", "项链", "吊坠", "耳环", "耳坠", "手链", "脚链", "符箓", "腰带",
    "发簪", "簪子", "发钗", "手表", "眼镜", "面具", "披风", "法衣", "道袍", "玉牌", "令牌", "徽章", "胸针",
    "珠子", "灵珠",
}
ACCESSORY_STOP = set("""
首饰 饰品 配饰 装饰 佩戴 戴着 摘下 拿出 取出 收进 放进 空间 储物空间 玉简 衣服 裙子 包包 背包 背包带
玉镯 银手镯 金手镯 手铐 手链子 项链坠 眼镜片 眼镜框 镜片 边框 面具人 面具下 面具上 面具里 面具后
""".split())

ITEM_BAD_PREFIX_CHARS = set(
    "的了着是在和与从到去来这那个两我你他她它们把被给让又还没很就都也才只可会将正刚已曾再更最全每某各里中外边面前后左右旁周附近处时候年月日早晚今明昨当此本该另其何谁啥怎地走站坐看说道想知笑哭回进出上下收探入带往向于为有能要帮推开关敲打跑躺睡吃喝穿脱洗摸抓握拍拉踢撞扶抱背扛提放扔捡翻合睁闭咬舔扬挑眯抿低抬缩甩挥皱埋微第扎施御用招接根柄套盒枚块张次完些戴松团颗粒段截品色命人米塑眼"
) | set("拿住器好捻喷护过心识锁定料卖条么多基件把")
ITEM_BAD_SUBSTR = tuple(
    "我们 你们 他们 她们 这个 那个 一个 这家 那家 回去 出来 起来 下来 上来 这样 那样 之后 之前 里面 外面 上面 下面 "
    "手中 手里 身上 身边 面前 前面 后面 旁边 中间 心里 眼中 眼里 嘴角 脸上 抬头 低头 回头 转头 伸手 抬手 挥手 "
    "不知 本来 原来 后来 现在 当时 此时 立刻 马上 已经 曾经 正在 突然 忽然 顿时 只是 还是 就是 不是 没有 不能 不会 "
    "可以 能够 应该 必须 需要 敢 想 说 道 看着 看到 听见 听到 拿着 取出 拿出 拔出 抽 握 举 挥 砍 刺 劈 斩 杀 打 砸 "
    "接过 戴着 眼珠 塑料 扎针 施针 御剑".split()
)
ACCESSORY_FUNCTIONAL_CUES = ("储物", "空间", "灵气", "防御", "护身", "保护", "伪装", "身份", "隐身", "传送",
                             "时空", "穿梭", "治愈", "恢复", "增幅", "加持", "认主", "气息", "屏蔽", "探测", "灵戒", "玉佩", "面具")
WEAPON_EFFECT_CUES = ("攻击", "威力", "锋利", "斩杀", "杀敌", "御剑", "飞行", "传承", "剑法", "剑招", "法器", "道器",
                      "神剑", "杀伤", "防御", "护身", "法宝", "灵器", "能力", "可以", "能", "用来", "附带", "加持")
UPGRADE_CUES = ("蜕变", "升级", "进阶", "进化", "提升", "强化", "祭炼", "重铸", "炼化", "认主", "激活", "觉醒",
                "融合", "改造", "晋阶", "升阶", "突破", "淬炼", "升级为", "进化成", "变成", "成为", "该叫", "改叫")
ACCESSORY_EFFECT_CUES = ("储物", "储存", "空间", "灵气", "凝聚", "吸收", "防御", "护身", "保护", "伪装", "身份",
                         "隐身", "传送", "穿梭", "时空", "治疗", "恢复", "增幅", "加持", "认主", "气息", "屏蔽", "探测",
                         "辨别", "遮掩", "掩盖", "变化", "飞行", "攻击")

CURRENCY_EXPLICIT = [
    "龙国币", "华夏币", "人民币", "美元", "欧元", "日元", "英镑", "金币", "银币", "铜币", "银两", "铜钱",
    "灵石", "仙石", "灵晶", "元石", "晶石", "积分", "贡献点", "功勋点", "点券", "星币", "信用点", "功德点",
    "现金", "银行卡",
]
CURRENCY_STOP = {"货币", "纸币", "硬币", "钱币", "外币", "本币", "假币", "钱", "钱币", "金子", "银子", "钞票"}
CURRENCY_GRADE_PREFIXES = ("下品", "中品", "上品", "极品", "绝品", "凡品", "灵品", "仙品")
CURRENCY_KIND_MAP = {"现金": "支付载体", "银行卡": "支付载体"}
CURRENCY_USE_CUES = ("购买", "交易", "结算", "支付", "修炼", "硬通货", "货币", "价值", "购买力", "物价", "价格", "费用",
                     "报酬", "工资", "用来", "作为", "兑换", "流通", "消费", "买", "卖", "花", "出售", "收购")
ACQUIRE_CUES = ("赚", "挣", "获得", "得到", "奖励", "收入", "赚取", "拿到", "领", "赏", "奖金", "卖", "兑换", "充值",
                "收到", "入账", "到账", "挖", "开采", "矿", "进账", "分红", "提成", "赢", "收")
CONSUME_CUES = ("花", "买", "购买", "支付", "付", "花费", "消耗", "消费", "砸", "投资", "收购", "赔", "罚款", "交", "缴",
                "结账", "请客", "下单", "定金", "转账", "出售", "卖", "卖出", "打赏", "送礼", "赔钱", "支出", "用了")

WEAPON_SKIP_NEXT = set("帮宗门派城族国会殿阁寺宫山河谷府庄楼")
CARD_SECTIONS = ("weapons", "accessories", "currencies", "character_stages", "design_status", "suggestions")


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _split_names(raw: str) -> List[str]:
    return [x.strip() for x in re.split(r"[,，;；\s]+", raw or "") if x.strip()]


def _field(status: str = FIELD_MISSING, value: Any = None, evidence: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    return {"status": status, "value": value if value is not None else [], "evidence": evidence or []}


def _has_field(f: Any) -> bool:
    if not isinstance(f, dict):
        return bool(f)
    if f.get("status") == FIELD_MISSING:
        return False
    v = f.get("value")
    if isinstance(v, (list, tuple, dict)):
        return bool(v)
    return bool(v)


def _field_values(f: Any) -> List[str]:
    if not isinstance(f, dict):
        return [str(f)] if f else []
    if f.get("status") == FIELD_MISSING:
        return []
    v = f.get("value")
    if isinstance(v, list):
        out = []
        for x in v:
            if isinstance(x, dict):
                out.append(str(x.get("name") or x.get("label") or x.get("quote") or x))
            else:
                out.append(str(x))
        return out
    if v:
        return [str(v)]
    return []


def _field_ev(f: Any) -> List[Dict[str, Any]]:
    if not isinstance(f, dict):
        return []
    ev = f.get("evidence") or []
    return [e for e in ev if isinstance(e, dict)]


def _clip_around(sent: str, cue: str, before: int = 14, after: int = 26) -> str:
    s = re.sub(r"\s+", " ", sent or "").strip()
    idx = s.find(cue) if cue else -1
    if idx < 0:
        return wa._trim(s, before + after)
    a = max(0, idx - before)
    b = min(len(s), idx + len(cue) + after)
    out = s[a:b]
    if a > 0:
        out = "…" + out
    if b < len(s):
        out = out + "…"
    return out


def _add_field(f: Dict[str, Any], ch_no: int, title: str, sent: str, cue: str, phrase: str, max_n: int = 5) -> None:
    if f.get("status") == FIELD_MISSING:
        f["status"] = FIELD_SRC
        f["value"] = []
    if phrase and phrase not in f["value"] and len(f["value"]) < max_n:
        f["value"].append(phrase)
    ev = f["evidence"]
    q = wa._trim(sent, 84)
    if len(ev) < max_n and not any(e.get("chapter") == ch_no and e.get("quote") == q for e in ev):
        ev.append({"chapter": ch_no, "title": title, "quote": q, "cue": cue})


def _set_manual_field(item: Dict[str, Any], key: str, value: Any) -> None:
    if value is None:
        return
    fields = item.setdefault("fields", {})
    if isinstance(value, dict) and "status" in value and "value" in value:
        fields[key] = value
    else:
        fields[key] = _field(FIELD_MANUAL, value if isinstance(value, list) else [value], [])
    item["status"] = "人工确认"


# ------------------------- 抽取 -------------------------
def _extract_names(text: str, suffix_re: re.Pattern, max_prefix: int, validator,
                   allow_standalone: Optional[set] = None, skip_next: Optional[set] = None) -> List[str]:
    out: List[str] = []
    for m in suffix_re.finditer(text):
        suf = m.group(0)
        start = m.start()
        if skip_next and m.end() < len(text) and text[m.end()] in skip_next:
            continue
        best = ""
        for L in range(min(max_prefix, start), 0, -1):
            prefix = text[start - L:start]
            if any(p in prefix for p in "，。！？；：、\n\r\t “”‘’\"「」『』()（）[]【】"):
                continue
            cand = prefix + suf
            name = validator(cand)
            if name:
                best = name
                break
        if not best and allow_standalone and suf in allow_standalone:
            best = validator(suf)
        if best:
            out.append(best)
    return out


def clean_weapon_candidate(raw: str) -> str:
    if not raw:
        return ""
    suf = ""
    for s in sorted(WEAPON_SUFFIXES, key=len, reverse=True):
        if raw.endswith(s):
            suf = s
            break
    if not suf:
        return ""
    prefix = raw[:-len(suf)]
    name = raw
    if name in WEAPON_STOP or len(name) > 8:
        return ""
    if not prefix and name not in WEAPON_STANDALONE:
        return ""
    if prefix:
        if len(prefix) > 5 or not re.fullmatch(r"[\u4e00-\u9fff]+", prefix):
            return ""
        if re.fullmatch(r"[一二三四五六七八九十百千万两\d]+", prefix):
            return ""
        if any(ch in ITEM_BAD_PREFIX_CHARS for ch in prefix):
            return ""
        if any(bad in name for bad in ITEM_BAD_SUBSTR):
            return ""
    if any(w in name for w in WEAPON_TECHNIQUE_WORDS):
        return ""
    if re.search(r"[一二三四五六七八九十百千万两\d]+(?:剑|刀)$", name):
        # 混沌九剑 / 开天三剑 / 第X剑 多是招式名，不冒充武器
        return ""
    if len(name) < 2:
        return ""
    return name


def clean_accessory_candidate(raw: str) -> str:
    if not raw:
        return ""
    suf = ""
    for s in sorted(ACCESSORY_SUFFIXES, key=len, reverse=True):
        if raw.endswith(s):
            suf = s
            break
    if not suf:
        return ""
    prefix = raw[:-len(suf)]
    name = raw
    if name in ACCESSORY_STOP or len(name) > 10:
        return ""
    if not prefix and name not in ACCESSORY_STANDALONE:
        return ""
    if prefix:
        if len(prefix) > 5 or not re.fullmatch(r"[\u4e00-\u9fff]+", prefix):
            return ""
        if re.fullmatch(r"[一二三四五六七八九十百千万两\d]+", prefix):
            return ""
        if any(ch in ITEM_BAD_PREFIX_CHARS for ch in prefix):
            return ""
        if any(bad in name for bad in ITEM_BAD_SUBSTR):
            return ""
    if any(w in name for w in ("项链坠", "手铐", "眼镜片", "眼镜框", "镜片")):
        return ""
    if len(name) < 2:
        return ""
    return name


def clean_currency_candidate(raw: str) -> str:
    raw = (raw or "").strip()
    if not raw or raw in CURRENCY_STOP or len(raw) > 8:
        return ""
    if raw not in CURRENCY_EXPLICIT and not raw.endswith("币"):
        return ""
    if raw.endswith("币") and not raw in CURRENCY_EXPLICIT:
        pref = raw[:-1]
        if not pref or not re.fullmatch(r"[\u4e00-\u9fff]+", pref):
            return ""
        if any(ch in ITEM_BAD_PREFIX_CHARS for ch in pref):
            return ""
    return raw


def _load_characters(path_arg: str, out_dir: Path) -> List[Dict[str, Any]]:
    cands = []
    if path_arg:
        p = Path(path_arg).expanduser()
        if p.is_file():
            cands.append(p)
        elif p.is_dir():
            cands.append(p / "characters.json")
    cands.append(out_dir / "characters" / "characters.json")
    for p in cands:
        if p.is_file():
            try:
                d = _load_json(p)
                chars = d.get("characters") if isinstance(d, dict) else None
                if isinstance(chars, list):
                    return [c for c in chars if isinstance(c, dict) and c.get("name")]
            except Exception:
                pass
    return []


def _load_world_refs(path: Path) -> List[Dict[str, str]]:
    p = path if path.is_file() else (path / "world" / "world-map.json")
    if not p.is_file():
        p = path / "world-map.json"
    if not p.is_file():
        return []
    try:
        d = _load_json(p)
    except Exception:
        return []
    out: List[Dict[str, str]] = []
    for x in d.get("places") or []:
        if isinstance(x, dict) and x.get("name"):
            out.append({"id": str(x.get("id") or ""), "name": str(x["name"]), "type": "地点"})
    for x in d.get("factions") or []:
        if isinstance(x, dict) and x.get("name"):
            out.append({"id": str(x.get("id") or ""), "name": str(x["name"]), "type": "势力"})
    # 长名优先，避免“青州”抢先命中“青州城”
    out.sort(key=lambda kv: -len(kv["name"]))
    return out


def _iter_sentences(text_by_ch: List[Tuple[int, str, str]]) -> List[Tuple[int, str, str]]:
    out: List[Tuple[int, str, str]] = []
    for no, title, text in text_by_ch:
        for sent in wa._split_sentences(text):
            if sent.strip():
                out.append((no, title, sent))
    return out


_VARIANT_COLORS = ("白色", "黑色", "红色", "青色", "金色", "银色", "蓝色", "绿色", "紫色", "灰色", "粉色", "橙色")


def _group_items(items: List[Tuple[str, int]], ch_map: Dict[str, set],
                 title_map: Dict[str, str]) -> List[Dict[str, Any]]:
    """把同源别名合并成一个规范条目；颜色变体保留为独立条目但标 parent_name。"""
    names = {n for n, _ in items}
    groups: Dict[str, List[Tuple[str, int]]] = defaultdict(list)
    for nm, cnt in items:
        key = nm
        if nm == "灵戒" or ("储物" in nm and ("戒" in nm or "戒指" in nm)):
            key = "__storage_ring__"
        elif nm.endswith("玉佩") and nm.replace("玉佩", "佩") in names:
            key = nm.replace("玉佩", "佩")
        groups[key].append((nm, cnt))
    out: List[Dict[str, Any]] = []
    for key, members in groups.items():
        if key == "__storage_ring__":
            canon = "灵戒" if "灵戒" in names else max(members, key=lambda x: (x[1], -len(x[0])))[0]
        else:
            canon = max(members, key=lambda x: (x[1], -len(x[0])))[0]
        aliases = [n for n, _ in members if n != canon]
        out.append({
            "name": canon,
            "aliases": aliases,
            "names": [n for n, _ in members],
            "mentions": sum(c for _, c in members),
        })
    out.sort(key=lambda x: (-x["mentions"], x["name"]))
    return out


def _variant_parent(name: str, all_names: set) -> str:
    for color in _VARIANT_COLORS:
        if name.startswith(color) and len(name) > len(color):
            base = name[len(color):]
            if base in all_names:
                return base
    return ""


def _item_records(name: str, aliases: List[str], hits: Counter, chapters: Dict[str, set], titles: Dict[str, str],
                  all_sents: List[Tuple[int, str, str]], char_names: List[str], char_aliases: Dict[str, List[str]],
                  char_ids: Dict[str, str], world_refs: List[Dict[str, str]], kind: str) -> Dict[str, Any]:
    names = [name] + [a for a in (aliases or []) if a and a != name]
    chs_set = set()
    for n in names:
        chs_set |= set(chapters.get(n) or [])
    chs = sorted(chs_set)
    rec: Dict[str, Any] = {
        "name": name,
        "aliases": [a for a in (aliases or []) if a],
        "kind": kind,
        "status": FIELD_SRC,
        "mentions": sum(int(hits.get(n, 0)) for n in names),
        "chapters_count": len(chs),
        "first_chapter": min(chs) if chs else None,
        "last_chapter": max(chs) if chs else None,
        "chapters": chs[:80],
        "evidence": [],
        "main_evidence": [],
    }
    # 同句证据、角色候选、世界观关联
    char_counts: Counter = Counter()
    char_first: Dict[str, int] = {}
    char_last: Dict[str, int] = {}
    world_counts: Counter = Counter()
    world_types: Dict[str, str] = {}
    world_ids: Dict[str, str] = {}
    seen_ev = set()
    for no, title, sent in all_sents:
        if not any(n in sent for n in names):
            continue
        q = wa._trim(sent, 84)
        key = (no, q)
        if key not in seen_ev and len(rec["evidence"]) < 8:
            seen_ev.add(key)
            rec["evidence"].append({"chapter": no, "title": title, "quote": q})
        for cn in char_names:
            cnames = [cn] + char_aliases.get(cn, [])
            if any(n and n in sent for n in cnames):
                char_counts[cn] += 1
                char_first.setdefault(cn, no)
                char_last[cn] = no
        for wr in world_refs:
            wn = str(wr.get("name") or "")
            if wn and wn in sent:
                world_counts[wn] += 1
                world_types[wn] = str(wr.get("type") or "")
                world_ids[wn] = str(wr.get("id") or "")
        if len(rec["main_evidence"]) < 3:
            rec["main_evidence"].append({"chapter": no, "title": title, "quote": q})
    rec["owner_candidates"] = [
        {"name": n, "ref": char_ids.get(n, ""), "count": c,
         "first_chapter": char_first.get(n), "last_chapter": char_last.get(n)}
        for n, c in char_counts.most_common(6)
    ]
    rec["world_refs"] = [{"id": world_ids.get(n, ""), "name": n, "type": world_types.get(n, ""), "count": c}
                         for n, c in world_counts.most_common(6)]
    return rec


def _build_item_fields(rec: Dict[str, Any], all_sents: List[Tuple[int, str, str]], effect_cues: Sequence[str],
                       upgrade_cues: Sequence[str], other_names: Optional[set] = None) -> None:
    names = [rec["name"]] + [a for a in (rec.get("aliases") or []) if a]
    functions = _field()
    upgrade = _field()
    aliases_upgrade_cues = ("该叫", "改叫", "进化成", "升级为", "变成", "成为", "蜕变", "融合")
    for no, title, sent in all_sents:
        if not any(n in sent for n in names):
            continue
        has_other = bool(other_names and any(o in sent for o in other_names if o not in names))
        if has_other and not any(c in sent for c in aliases_upgrade_cues):
            continue
        if not has_other:
            for cue in effect_cues:
                if cue in sent:
                    _add_field(functions, no, title, sent, cue, _clip_around(sent, cue, 12, 24))
        for cue in upgrade_cues:
            if cue in sent:
                _add_field(upgrade, no, title, sent, cue, _clip_around(sent, cue, 12, 24))
    rec["fields"] = {
        "functions": functions,
        "upgrade": upgrade,
    }


def _build_currency_fields(rec: Dict[str, Any], all_sents: List[Tuple[int, str, str]]) -> None:
    name = rec["name"]
    uses = _field()
    acquire = _field()
    consume = _field()
    for no, title, sent in all_sents:
        if name not in sent:
            continue
        for cue in CURRENCY_USE_CUES:
            if cue in sent:
                _add_field(uses, no, title, sent, cue, _clip_around(sent, cue, 12, 24))
        for cue in ACQUIRE_CUES:
            if cue in sent:
                _add_field(acquire, no, title, sent, cue, _clip_around(sent, cue, 12, 24))
        for cue in CONSUME_CUES:
            if cue in sent:
                _add_field(consume, no, title, sent, cue, _clip_around(sent, cue, 12, 24))
    rec["fields"] = {
        "uses": uses,
        "acquisition": acquire,
        "consumption": consume,
    }


def _stage_segments(char: Dict[str, Any], max_chapter: int) -> List[Dict[str, Any]]:
    first = max(1, int(char.get("first_chapter") or 1))
    last = min(max_chapter, int(char.get("last_chapter") or max_chapter))
    if last < first:
        last = first
    age = char.get("age") or {}
    vals = []
    for x in age.get("values") or []:
        if isinstance(x, dict) and x.get("chapter_no") and x.get("value") is not None:
            # 约数（二十来岁）不参与阶段切分，避免被解析成精确 20 岁
            if x.get("approx"):
                continue
            vals.append((int(x["chapter_no"]), float(x["value"])))
    vals = [v for v in vals if first <= v[0] <= last + 5]
    vals.sort()
    # 合并同一年龄的连续区间，只在年龄变化处切阶段；年龄回退视为噪声（回忆/口误），保持单调
    changes: List[Tuple[int, float]] = []
    last_val: Optional[float] = None
    for ch, v in vals:
        if last_val is not None and v < last_val - 1e-6:
            continue
        if last_val is None or abs(v - last_val) > 1e-6:
            changes.append((min(max(ch, first), last), v))
            last_val = v
    if not changes:
        # 无年龄：按角色出场跨度切 3 段
        span = max(1, last - first + 1)
        cuts = [first, first + span // 3, first + 2 * span // 3, last + 1]
        cuts = sorted(set([c for c in cuts if first <= c <= last + 1]))
        labels = ["早期阶段", "中期阶段", "后期阶段"]
        segs = []
        for i in range(max(0, len(cuts) - 1)):
            a, b = cuts[i], cuts[i + 1] - 1
            if b < a:
                continue
            segs.append({"stage_index": len(segs) + 1, "stage_label": labels[min(i, len(labels) - 1)],
                         "age_start": None, "age_end": None, "age_status": FIELD_MISSING,
                         "chapter_start": a, "chapter_end": b})
        return segs or [{"stage_index": 1, "stage_label": "早期阶段", "age_start": None, "age_end": None,
                         "age_status": FIELD_MISSING, "chapter_start": first, "chapter_end": last}]
    # 有年龄：按年龄变化切段；两段/多段都保留真实年龄，不再补足三段时把年龄重置成首段
    bounds = [first] + [ch for ch, _ in changes if ch > first] + [last + 1]
    bounds = sorted(set(bounds))
    segs: List[Dict[str, Any]] = []
    phases = ["初期", "中期", "后期", "后期二段", "后期三段"]
    for i in range(len(bounds) - 1):
        a, b = bounds[i], bounds[i + 1] - 1
        if b < a:
            continue
        in_seg = [v for ch, v in vals if a <= ch <= b]
        if in_seg:
            age_v = in_seg[-1]
            age_status = "原文明示"
        else:
            prev = [v for ch, v in vals if ch <= b]
            age_v = prev[-1] if prev else vals[0][1]
            age_status = "推测（沿用最近年龄）"
        label = f"{int(age_v) if float(age_v).is_integer() else age_v}岁 · {phases[min(i, len(phases) - 1)]}"
        segs.append({"stage_index": len(segs) + 1, "stage_label": label,
                     "age_start": age_v, "age_end": age_v, "age_status": age_status,
                     "chapter_start": a, "chapter_end": b})
    # 同一年龄且跨度足够长时，才按章节跨度补成 3 个阶段（年龄保持不变）
    if len(changes) == 1 and last - first + 1 >= 6:
        span = last - first + 1
        cuts = sorted(set([first, first + span // 3, first + 2 * span // 3, last + 1]))
        base_age = vals[0][1]
        age_status = "原文明示"
        segs = []
        for i in range(len(cuts) - 1):
            a, b = cuts[i], cuts[i + 1] - 1
            if b < a:
                continue
            segs.append({"stage_index": len(segs) + 1,
                         "stage_label": f"{int(base_age) if float(base_age).is_integer() else base_age}岁 · {phases[min(i, 2)]}",
                         "age_start": base_age, "age_end": base_age,
                         "age_status": age_status if i == 0 else "推测（沿用最近年龄）",
                         "chapter_start": a, "chapter_end": b})
    return segs


def _char_names_for(char: Dict[str, Any]) -> List[str]:
    out = [str(char.get("name") or "")]
    for a in char.get("aliases") or []:
        if isinstance(a, str) and len(a) >= 2:
            out.append(a)
    return sorted({x for x in out if x}, key=len, reverse=True)


def _char_stage_other(char: Dict[str, Any], stage: Dict[str, Any]) -> Dict[str, Any]:
    profile = char.get("profile") or {}
    skills = char.get("skills") or {}
    kws = []
    if isinstance(skills, dict):
        for k in (skills.get("keywords") or [])[:6]:
            if isinstance(k, dict) and k.get("name"):
                kws.append(str(k["name"]))
    events = []
    for ev in char.get("timeline") or []:
        if not isinstance(ev, dict):
            continue
        ch = ev.get("chapter_no")
        if isinstance(ch, (int, float)) and stage["chapter_start"] <= int(ch) <= stage["chapter_end"]:
            events.append({"chapter": int(ch), "type": ev.get("type", ""), "change": ev.get("change", ""),
                           "evidence": wa._trim(str(ev.get("evidence") or ""), 48)})
    return {
        "identity": [x for x in [profile.get("identity")] if x],
        "role_labels": char.get("role_labels") or profile.get("role_labels") or [],
        "skill_keywords": kws[:4],
        "key_events": events[:3],
    }


def _item_evidence_in_stage(names: List[str], items: Any, stage: Dict[str, Any],
                            sents_by_ch: Dict[int, List[Tuple[str, str]]]) -> List[Dict[str, Any]]:
    item_list = [items] if isinstance(items, str) else list(items or [])
    out = []
    for no in range(stage["chapter_start"], stage["chapter_end"] + 1):
        for title, sent in sents_by_ch.get(no, []):
            if any(it and it in sent for it in item_list) and any(n in sent for n in names):
                out.append({"chapter": no, "title": title, "quote": wa._trim(sent, 84)})
                if len(out) >= 2:
                    return out
    return out


def _build_stage_config(char: Dict[str, Any], stages: List[Dict[str, Any]],
                        weapons: List[Dict[str, Any]], accessories: List[Dict[str, Any]], currencies: List[Dict[str, Any]],
                        sents_by_ch: Dict[int, List[Tuple[str, str]]]) -> None:
    names = _char_names_for(char)
    out_stages = []
    for st in stages:
        row = dict(st)
        row["character"] = char["name"]
        row["tier"] = char.get("tier") or ""
        row["weapons"] = []
        row["accessories"] = []
        row["currencies"] = []
        for sec_key, items in (("weapons", weapons), ("accessories", accessories), ("currencies", currencies)):
            for it in items:
                item_names = [it["name"]] + [a for a in (it.get("aliases") or []) if a]
                ev = _item_evidence_in_stage(names, item_names, st, sents_by_ch)
                if ev:
                    row[sec_key].append({"name": it["name"], "aliases": it.get("aliases") or [],
                                         "count": len(ev), "evidence": ev, "status": FIELD_SRC})
        row["other_config"] = _char_stage_other(char, st)
        out_stages.append(row)
    char["stage_config"] = out_stages


def _design_status(count: int, names: List[str], label: str) -> Dict[str, Any]:
    if count >= 5:
        return {"is_designed": "是（自动线索）", "level": "较完整（自动判断）",
                "reason": f"自动检出 {count} 个{label}候选，覆盖多个章节；仍需人工确认分类与规则。",
                "basis": names[:12]}
    if count >= 2:
        return {"is_designed": "部分是（自动线索）", "level": "有限设计（自动判断）",
                "reason": f"自动检出 {count} 个{label}候选，可能只写了个别道具/货币，未形成完整体系；需人工确认。",
                "basis": names[:12]}
    if count == 1:
        return {"is_designed": "仅少量线索（待人工确认）", "level": "疑似未系统设计",
                "reason": f"自动只检出 1 个{label}候选，不能证明存在完整系统；需人工确认。",
                "basis": names[:12]}
    return {"is_designed": "否（自动未检测到，需人工确认）", "level": "疑似尚未设计",
            "reason": f"自动层未检出{label}候选；可能是原文未写，也可能是隐式/别名写法；需人工确认。",
            "basis": []}


def _load_cards(cards_arg: str, out_dir: Path) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    files: List[Path] = []
    sdir = out_dir / "systems"
    if cards_arg:
        p = Path(cards_arg).expanduser()
        if not p.exists():
            raise FileNotFoundError(f"找不到人工卡：{p}")
        if p.is_dir():
            files = sorted(p.glob("*.json"))
        elif p.is_file():
            files = [p]
    else:
        if (sdir / "cards.json").exists():
            files.append(sdir / "cards.json")
        if (sdir / "cards").is_dir():
            files.extend(sorted((sdir / "cards").glob("*.json")))
    raw: List[Any] = []
    for f in files:
        data = _load_json(f)
        if isinstance(data, dict) and isinstance(data.get("cards"), list):
            raw.extend(data["cards"])
        elif isinstance(data, list):
            raw.extend(data)
        else:
            raw.append(data)
    valid, invalid = [], []
    for i, c in enumerate(raw):
        if not isinstance(c, dict):
            invalid.append({"index": i, "errors": ["不是 JSON 对象"]})
            continue
        errs = []
        if not isinstance(c.get("title"), str) or not c.get("title", "").strip():
            errs.append("缺少 title")
        if not any(k in c and c[k] for k in CARD_SECTIONS):
            errs.append("至少需要 weapons/accessories/currencies/character_stages/design_status/suggestions 之一")
        if errs:
            invalid.append({"index": i, "title": c.get("title", ""), "errors": errs})
        else:
            valid.append(c)
    return valid, invalid


def _manual_apply(rep: Dict[str, Any], valid_cards: List[Dict[str, Any]]) -> None:
    for card in valid_cards:
        # 设计状态覆盖
        ds = card.get("design_status")
        if isinstance(ds, dict):
            for k in ("weapons", "accessories", "currencies"):
                if isinstance(ds.get(k), dict):
                    rep["design_status"][k] = dict(ds[k], status=FIELD_MANUAL)
                elif isinstance(ds.get(k), str):
                    rep["design_status"][k] = {"is_designed": ds[k], "level": "人工确认", "reason": "人工卡填写", "basis": [], "status": FIELD_MANUAL}
        # 物品/货币合并
        for sec in ("weapons", "accessories", "currencies"):
            for m in card.get(sec) or []:
                if not isinstance(m, dict) or not m.get("name"):
                    continue
                name = str(m["name"])
                items = rep[sec]
                target = next((x for x in items if x.get("name") == name or name in (x.get("aliases") or [])), None)
                if target is None:
                    target = {"id": f"{'m' if sec == 'currencies' else ('w' if sec == 'weapons' else 'a')}{len(items)+1:03d}",
                              "name": name, "kind": "人工补充", "status": FIELD_MANUAL, "mentions": 0,
                              "chapters_count": 0, "first_chapter": None, "last_chapter": None, "chapters": [],
                              "evidence": [], "main_evidence": [], "owner_candidates": [], "world_refs": [], "fields": {}}
                    items.append(target)
                for key, val in m.items():
                    if key == "name":
                        continue
                    if key in ("functions", "upgrade", "uses", "acquisition", "consumption", "effect", "effects"):
                        _set_manual_field(target, "functions" if key in ("effect", "effects") else key, val)
                    elif key in ("evidence", "main_evidence"):
                        if isinstance(val, list):
                            target[key] = val[:8]
                    else:
                        _set_manual_field(target, key, val)
                target["status"] = FIELD_MANUAL
        # 角色阶段人工卡：按角色替换
        for cs in card.get("character_stages") or []:
            if not isinstance(cs, dict) or not cs.get("character"):
                continue
            cname = str(cs["character"])
            rows = []
            for i, st in enumerate(cs.get("stages") or []):
                if not isinstance(st, dict):
                    continue
                rows.append({
                    "stage_index": i + 1, "character": cname, "tier": cs.get("tier") or "",
                    "stage_label": st.get("stage_label") or st.get("label") or f"阶段{i+1}",
                    "age_start": st.get("age_start") if st.get("age_start") is not None else st.get("age"),
                    "age_end": st.get("age_end") if st.get("age_end") is not None else st.get("age"),
                    "age_status": st.get("age_status") or FIELD_MANUAL,
                    "chapter_start": st.get("chapter_start"), "chapter_end": st.get("chapter_end"),
                    "weapons": [{"name": x, "status": FIELD_MANUAL, "evidence": []} if isinstance(x, str) else x for x in (st.get("weapons") or [])],
                    "accessories": [{"name": x, "status": FIELD_MANUAL, "evidence": []} if isinstance(x, str) else x for x in (st.get("accessories") or [])],
                    "currencies": [{"name": x, "status": FIELD_MANUAL, "evidence": []} if isinstance(x, str) else x for x in (st.get("currencies") or [])],
                    "other_config": st.get("other_config") or {},
                    "status": FIELD_MANUAL,
                })
            if rows:
                rep["character_stages"] = [r for r in rep["character_stages"] if r.get("character") != cname] + rows
        for s in card.get("suggestions") or []:
            if isinstance(s, str) and s not in rep["suggestions"]:
                rep["suggestions"].append(s)
        # 人工补充的别名/阶段字段挂到物品上
        for sec in ("weapons", "accessories", "currencies"):
            for it in rep[sec]:
                rows = [r for r in rep["character_stages"] if any(x.get("name") == it["name"] for x in (r.get(sec) or []))]
                if rows:
                    it["usage_by_character"] = rows


TITLE_SUFFIXES = ("老祖", "长老", "宗主", "掌门", "真人", "道人", "上人", "夫人", "小姐", "公子", "少爷", "帮主", "城主", "族长", "护法", "使者", "尊者", "大帝", "神王", "妖王", "魔王", "前辈")
ORG_SUFFIXES = ("宗", "帮", "派", "门", "城", "国", "阁", "殿", "寺", "谷", "山", "族", "会", "局", "公司", "集团", "家族")


def _looks_like_org_or_person(name: str, full_text: str) -> bool:
    """候选名如果在原文里反复作为人称/组织名前缀出现，就不是武器/饰品名。"""
    for suf in TITLE_SUFFIXES:
        if full_text.count(name + suf) >= 2:
            return True
    if name.endswith(("剑", "刀", "枪")):
        for suf in ("宗", "帮", "派", "门", "阁", "殿", "寺", "局"):
            if full_text.count(name + suf) >= 2:
                return True
    return False


# ------------------------- 主分析 -------------------------
def analyze(source: str, book_map_path: str, out_dir: Path, characters_arg: str = "", world_arg: str = "",
            weapons_arg: str = "", accessories_arg: str = "", currencies_arg: str = "", cards_arg: str = "",
            max_characters: int = 15, only_seeds: bool = False) -> Dict[str, Any]:
    if not Path(source).exists():
        raise FileNotFoundError(f"找不到对标文件或目录：{source}")
    bm: Dict[str, Any] = {}
    if book_map_path:
        bmp = Path(book_map_path).expanduser()
        if not bmp.exists():
            raise FileNotFoundError(f"找不到 book-map.json：{bmp}")
        bm = _load_json(bmp)
    files, raw_chapters = bs.load_book([source])
    chapters: List[Dict[str, Any]] = []
    for i, ch in enumerate(raw_chapters, 1):
        no = wa._to_int(ch.get("chapter_no"), 0) or i
        chapters.append({"chapter_no": no, "seq_no": i, "title": ch.get("title") or f"第{no}章", "text": ch.get("text") or ""})
    chapters.sort(key=lambda x: (x["chapter_no"], x["seq_no"]))
    if not chapters:
        raise ValueError("没有读到任何章节，请检查源文件")
    n_ch = len(chapters)
    max_chapter = max(c["chapter_no"] for c in chapters)
    total_chars = sum(len(re.sub(r"\s+", "", c["text"])) for c in chapters)
    text_by_ch: List[Tuple[int, str, str]] = [(c["chapter_no"], c["title"], c["text"]) for c in chapters]
    all_sents = _iter_sentences(text_by_ch)
    sents_by_ch: Dict[int, List[Tuple[str, str]]] = defaultdict(list)
    for no, title, sent in all_sents:
        sents_by_ch[no].append((title, sent))
    full_text = "\n".join(t for _, _, t in text_by_ch)

    chars = _load_characters(characters_arg, out_dir)
    chars_sorted = sorted(chars, key=lambda c: -(c.get("mentions") or 0))
    char_names = sorted({c["name"] for c in chars_sorted[:80] if isinstance(c.get("name"), str) and len(c["name"]) >= 2}, key=len, reverse=True)
    char_aliases: Dict[str, List[str]] = {}
    for c in chars_sorted[:80]:
        al = [a for a in (c.get("aliases") or []) if isinstance(a, str) and len(a) >= 2]
        char_aliases[c["name"]] = al
    char_ids: Dict[str, str] = {str(c.get("name")): str(c.get("id") or "") for c in chars_sorted if c.get("name")}
    world_refs = _load_world_refs(Path(world_arg).expanduser()) if world_arg else _load_world_refs(out_dir)
    if world_arg and Path(world_arg).expanduser().is_file():
        try:
            wd = _load_json(Path(world_arg).expanduser())
            world_refs = []
            for x in wd.get("places") or []:
                if isinstance(x, dict) and x.get("name"):
                    world_refs.append({"id": str(x.get("id") or ""), "name": str(x["name"]), "type": "地点"})
            for x in wd.get("factions") or []:
                if isinstance(x, dict) and x.get("name"):
                    world_refs.append({"id": str(x.get("id") or ""), "name": str(x["name"]), "type": "势力"})
            world_refs.sort(key=lambda kv: -len(kv["name"]))
        except Exception:
            pass

    # ---- 武器候选 ----
    w_rx = re.compile("|".join(re.escape(s) for s in sorted(WEAPON_SUFFIXES, key=len, reverse=True)))
    w_occ: Counter = Counter()
    w_ch: Dict[str, set] = defaultdict(set)
    w_title: Dict[str, str] = {}
    for no, title, text in text_by_ch:
        for nm in _extract_names(text, w_rx, 5, clean_weapon_candidate, WEAPON_STANDALONE, WEAPON_SKIP_NEXT):
            w_occ[nm] += 1
            w_ch[nm].add(no)
            w_title.setdefault(nm, title)
    for nm in _split_names(weapons_arg):
        if nm:
            w_occ[nm] = full_text.count(nm)
            w_ch[nm] = {no for no, _, t in text_by_ch if nm in t}
            w_title.setdefault(nm, "")
    seed_w = set(_split_names(weapons_arg))
    w_occ = Counter({k: v for k, v in w_occ.items() if v >= 2 or k in seed_w})
    # 过滤：如果同名的组织/技法语境占主导，降为噪声
    w_occ = Counter({k: v for k, v in w_occ.items() if not (k in {"血刀", "太玄剑"} and k not in seed_w)})
    w_occ = Counter({k: v for k, v in w_occ.items() if k in seed_w or not _looks_like_org_or_person(k, full_text)})
    w_list = sorted(w_occ.items(), key=lambda kv: (-kv[1], kv[0]))
    w_list = [(k, v) for i, (k, v) in enumerate(w_list) if i < 30 or k in seed_w]
    if only_seeds:
        w_list = [(k, w_occ[k]) for k in sorted(seed_w, key=lambda x: (-w_occ.get(x, 0), x))]

    # ---- 饰品候选 ----
    a_rx = re.compile("|".join(re.escape(s) for s in sorted(ACCESSORY_SUFFIXES, key=len, reverse=True)))
    a_occ: Counter = Counter()
    a_ch: Dict[str, set] = defaultdict(set)
    a_title: Dict[str, str] = {}
    for no, title, text in text_by_ch:
        for nm in _extract_names(text, a_rx, 5, clean_accessory_candidate, ACCESSORY_STANDALONE, None):
            a_occ[nm] += 1
            a_ch[nm].add(no)
            a_title.setdefault(nm, title)
    for nm in _split_names(accessories_arg):
        if nm:
            a_occ[nm] = full_text.count(nm)
            a_ch[nm] = {no for no, _, t in text_by_ch if nm in t}
            a_title.setdefault(nm, "")
    seed_a = set(_split_names(accessories_arg))
    a_occ = Counter({k: v for k, v in a_occ.items() if v >= 2 or k in seed_a})
    a_occ = Counter({k: v for k, v in a_occ.items() if k in seed_a or not _looks_like_org_or_person(k, full_text)})
    # 去重：如果具体名（青岚玉佩/储物戒指/鬼脸面具）存在，保留具体名，同时保留泛称作为类型线索但排序靠后
    generic_acc = {"玉佩", "戒指", "手镯", "项链", "吊坠", "耳环", "耳坠", "手链", "脚链", "面具", "手表", "眼镜", "储物袋", "符箓", "令牌", "玉牌", "珠子"}
    a_list = sorted(a_occ.items(), key=lambda kv: (-(kv[1] + (20 if (kv[0] not in generic_acc and kv[0] not in {"储物袋", "灵戒"}) else 0)), kv[0]))
    a_list = [(k, v) for i, (k, v) in enumerate(a_list) if i < 28 or k in seed_a]
    if only_seeds:
        a_list = [(k, a_occ[k]) for k in sorted(seed_a, key=lambda x: (-a_occ.get(x, 0), x))]

    # ---- 货币候选 ----
    c_occ: Counter = Counter()
    c_ch: Dict[str, set] = defaultdict(set)
    c_title: Dict[str, str] = {}
    c_explicit = []
    for nm in CURRENCY_EXPLICIT:
        cnt = full_text.count(nm)
        if cnt >= 2 or nm in _split_names(currencies_arg):
            c_occ[nm] = cnt
            c_ch[nm] = {no for no, _, t in text_by_ch if nm in t}
            c_title.setdefault(nm, "")
            c_explicit.append(nm)
    # 未知“XX币”
    coin_rx = re.compile(r"([\u4e00-\u9fff]{1,4})币")
    for no, title, text in text_by_ch:
        for m in coin_rx.finditer(text):
            cand = clean_currency_candidate(m.group(1) + "币")
            if cand and cand not in c_occ:
                c_occ[cand] += 1
                c_ch[cand].add(no)
                c_title.setdefault(cand, title)
            elif cand:
                c_occ[cand] += 0  # 明确词已计数
    for nm in _split_names(currencies_arg):
        if nm:
            c_occ[nm] = full_text.count(nm)
            c_ch[nm] = {no for no, _, t in text_by_ch if nm in t}
            c_title.setdefault(nm, "")
    seed_c = set(_split_names(currencies_arg))
    # 晶石是材料/矿材，不列为货币；除非人工 seed 明确要求
    if "晶石" not in seed_c:
        c_occ.pop("晶石", None)
    c_occ = Counter({k: v for k, v in c_occ.items() if v >= 2 or k in seed_c})
    c_list = sorted(c_occ.items(), key=lambda kv: (-kv[1], kv[0]))
    c_list = [(k, v) for i, (k, v) in enumerate(c_list) if i < 20 or k in seed_c]
    if only_seeds:
        c_list = [(k, c_occ[k]) for k in sorted(seed_c, key=lambda x: (-c_occ.get(x, 0), x))]

    # ---- 构建物品记录 ----
    w_groups = _group_items(w_list, w_ch, w_title)
    a_groups = _group_items(a_list, a_ch, a_title)
    known_item_names = ({n for g in w_groups for n in [g["name"]] + g["aliases"]} |
                        {n for g in a_groups for n in [g["name"]] + g["aliases"]})
    w_all_names = {g["name"] for g in w_groups}
    a_all_names = {g["name"] for g in a_groups}
    weapons: List[Dict[str, Any]] = []
    for i, g in enumerate(w_groups, 1):
        nm = g["name"]
        rec = _item_records(nm, g["aliases"], w_occ, w_ch, w_title, all_sents, char_names, char_aliases, char_ids, world_refs, "武器")
        rec["id"] = f"w{i:03d}"
        rec["item_kind"] = "通用武器类型" if nm in WEAPON_STANDALONE else "具体武器"
        rec["category"] = "法器/灵器/神兵" if any(x in nm for x in ("剑", "刀", "枪", "刺", "匕首")) else "武器"
        rec["parent_name"] = _variant_parent(nm, w_all_names)
        _build_item_fields(rec, all_sents, WEAPON_EFFECT_CUES, UPGRADE_CUES, known_item_names - set(g["names"]))
        rec["fields"]["stages"] = _field(FIELD_SRC, ["出场章节见原始证据"], [{"chapter": rec["first_chapter"], "title": w_title.get(nm, ""), "quote": (rec["main_evidence"][0]["quote"] if rec["main_evidence"] else "")}] if rec["first_chapter"] else [])
        if rec["first_chapter"] is None:
            rec["fields"]["stages"] = _field()
        weapons.append(rec)

    accessories: List[Dict[str, Any]] = []
    for i, g in enumerate(a_groups, 1):
        nm = g["name"]
        rec = _item_records(nm, g["aliases"], a_occ, a_ch, a_title, all_sents, char_names, char_aliases, char_ids, world_refs, "饰品")
        rec["id"] = f"a{i:03d}"
        rec["item_kind"] = "通用饰品类型" if nm in generic_acc else "具体饰品"
        rec["parent_name"] = _variant_parent(nm, a_all_names)
        func = any(any(n in sent for n in g["names"]) and any(c in sent for c in ACCESSORY_FUNCTIONAL_CUES) for _, _, sent in all_sents)
        rec["category"] = "功能饰品" if func or nm in {"青岚玉佩", "青岚佩", "储物戒指", "储物戒", "储物手镯", "储物袋", "灵戒", "鬼脸面具", "乾坤袋"} else "普通饰品/日常佩戴"
        _build_item_fields(rec, all_sents, ACCESSORY_EFFECT_CUES, UPGRADE_CUES, known_item_names - set(g["names"]))
        # 是否升级/进阶
        if not rec["fields"]["upgrade"].get("evidence"):
            rec["fields"]["upgrade"] = _field(FIELD_MISSING, [], [])
        rec["fields"]["stages"] = _field()
        accessories.append(rec)
    # 父条目回挂变体清单
    for rec in accessories:
        if rec.get("parent_name"):
            parent = next((x for x in accessories if x["name"] == rec["parent_name"]), None)
            if parent is not None:
                parent.setdefault("variants", []).append(rec["name"])

    currencies: List[Dict[str, Any]] = []
    for i, (nm, cnt) in enumerate(c_list, 1):
        rec = _item_records(nm, [], c_occ, c_ch, c_title, all_sents, char_names, char_aliases, char_ids, world_refs, "货币")
        rec["id"] = f"m{i:03d}"
        rec["kind"] = CURRENCY_KIND_MAP.get(nm, "货币")
        rec["category"] = "现代法币" if nm in {"龙国币", "华夏币", "人民币", "美元", "欧元", "日元", "英镑"} else ("修真/仙界货币" if nm in {"灵石", "仙石", "灵晶", "元石", "金币", "银币", "铜币", "银两", "铜钱"} else ("支付载体" if nm in {"现金", "银行卡"} else "其他货币/点数"))
        grades = []
        if nm in {"灵石", "仙石", "灵晶"}:
            for pref in CURRENCY_GRADE_PREFIXES:
                gname = pref + nm
                gcnt = full_text.count(gname)
                if gcnt >= 1:
                    grades.append({"name": gname, "mentions": gcnt})
        rec["grades"] = grades
        _build_currency_fields(rec, all_sents)
        # 阶段分布（四等分）
        segs = []
        span = max(1, max_chapter)
        for si in range(4):
            a = int(round(si * span / 4)) + 1
            b = int(round((si + 1) * span / 4))
            seg_text = "\n".join(t for no, _, t in text_by_ch if a <= no <= b)
            segs.append({"index": si + 1, "label": f"第{a}-{b}章", "start": a, "end": b,
                         "mentions": seg_text.count(nm)})
        rec["stages"] = segs
        rec["dominant_stage"] = max(segs, key=lambda x: x["mentions"])["label"] if segs else FIELD_MISSING
        currencies.append(rec)

    # ---- 角色阶段配置 ----
    if max_characters and max_characters > 0:
        top_chars = sorted(chars, key=lambda c: -(c.get("mentions") or 0))[:max_characters]
    else:
        top_chars = sorted(chars, key=lambda c: -(c.get("mentions") or 0))
    character_stages: List[Dict[str, Any]] = []
    chars_used = []
    for c in top_chars:
        c = dict(c)
        segs = _stage_segments(c, max_chapter)
        _build_stage_config(c, segs, weapons, accessories, currencies, sents_by_ch)
        chars_used.append(c)
        character_stages.extend(c.get("stage_config") or [])
    character_stages.sort(key=lambda r: (-(next((x.get("mentions") or 0 for x in chars if x["name"] == r["character"]), 0)), r.get("stage_index", 0)))
    # 回挂物品的 character_stages 使用
    for sec_key, items in (("weapons", weapons), ("accessories", accessories), ("currencies", currencies)):
        for it in items:
            it["usage_by_character"] = [
                {"character": r["character"], "stage_label": r["stage_label"], "chapter_start": r["chapter_start"],
                 "chapter_end": r["chapter_end"], "evidence": x.get("evidence", [])}
                for r in character_stages for x in (r.get(sec_key) or []) if x.get("name") == it["name"]
            ]

    # ---- 设计状态 ----
    design_status = {
        "weapons": _design_status(len(weapons), [x["name"] for x in weapons], "武器"),
        "accessories": _design_status(len([x for x in accessories if x.get("category") == "功能饰品"]), [x["name"] for x in accessories if x.get("category") == "功能饰品"], "功能饰品"),
        "currencies": _design_status(len(currencies), [x["name"] for x in currencies], "货币"),
    }
    # 饰品如果功能饰品少但普通饰品多，补充说明
    if len(accessories) > 0 and design_status["accessories"]["is_designed"].startswith("否"):
        design_status["accessories"]["is_designed"] = "部分是（自动线索）"
        design_status["accessories"]["level"] = "有限设计（自动判断）"
        design_status["accessories"]["reason"] = f"自动检出 {len(accessories)} 个饰品候选，但功能饰品线索少；需人工确认是否形成体系。"

    # ---- 补充建议 ----
    suggestions: List[str] = []
    for k, label in (("weapons", "武器库"), ("accessories", "饰品系统"), ("currencies", "货币系统")):
        ds = design_status[k]
        if ds["is_designed"].startswith("否") or ds["is_designed"].startswith("仅少量"):
            suggestions.append(f"{label}：{ds['reason']} 建议补一张人工卡，先确认是否存在统一命名、获取方式、使用限制与升级/进阶流程。")
        elif ds["is_designed"].startswith("部分是"):
            suggestions.append(f"{label}：自动仅见有限线索，建议人工补全完整清单、分级规则与角色可使用条件。")
    no_up = [x["name"] for x in weapons + accessories if not (x.get("fields", {}).get("upgrade", {}).get("evidence"))]
    if no_up:
        suggestions.append(f"升级/进阶缺口：{('、'.join(no_up[:8]))} 等未检出升级/进阶原文线索；建议明确升级条件（材料/境界/熟练度/任务）与阶段效果，不要只写一次性道具。")
    no_fx = [x["name"] for x in weapons + accessories if not (x.get("fields", {}).get("functions", {}).get("evidence"))]
    if no_fx:
        suggestions.append(f"功能效果缺口：{('、'.join(no_fx[:8]))} 等未检出功能/效果线索；建议补“攻击/防御/储物/治疗/伪装”等可验证效果与限制。")
    no_owner = [x["name"] for x in weapons + accessories if not x.get("owner_candidates")]
    if no_owner:
        suggestions.append(f"归属缺口：{('、'.join(no_owner[:8]))} 等未检出同句角色归属；建议在人工卡中绑定到具体角色与阶段。")
    if accessories:
        ordinary = [x["name"] for x in accessories if x.get("category") != "功能饰品"]
        if ordinary:
            suggestions.append(f"饰品分层：自动检出的普通/日常饰品类（{('、'.join(ordinary[:8]))}）与功能饰品（空间/储物/面具等）混在一起；建议分“普通饰品/功能饰品/成长型饰品”三档并规定栏位与冲突规则。")
    missing_cur = [c["name"] for c in currencies if not (c.get("fields", {}).get("acquisition", {}).get("evidence") or c.get("fields", {}).get("consumption", {}).get("evidence"))]
    if missing_cur:
        suggestions.append(f"货币闭环缺口：{('、'.join(missing_cur[:8]))} 缺少获取/消耗原文线索；建议补“获取来源—持有形式—消费场景—跨体系兑换率”。")
    if currencies:
        suggestions.append("货币一致性：建议在角色阶段表中固定每个阶段的主货币（如现代阶段用龙国币/银行卡，修真界用灵石，仙界用仙石），并补跨区兑换/购买力锚点，避免前后物价与币种漂移。")
    # 阶段配置缺口
    no_items_stages = [f"{r['character']}·{r['stage_label']}" for r in character_stages if not (r.get("weapons") or r.get("accessories") or r.get("currencies"))]
    if no_items_stages:
        suggestions.append(f"阶段配置缺口：{('、'.join(no_items_stages[:8]))} 等阶段未检出武器/饰品/货币同句线索；建议人工补“年龄/章节阶段—可用装备—货币—身份/境界”的对应表。")
    if any(x.get("aliases") for x in accessories + weapons):
        alias_groups = [f"{x['name']}（别名：{'/'.join(x['aliases'])}）" for x in accessories + weapons if x.get("aliases")]
        suggestions.append(f"别名已归并：{('；'.join(alias_groups[:8]))}；人工卡可按规范名合并，避免同一物多名称重复计数。")
    if any(x.get("variants") for x in accessories):
        vg = [f"{x['name']}（变体：{'/'.join(x['variants'])}）" for x in accessories if x.get("variants")]
        suggestions.append(f"变体分层：{('；'.join(vg[:6]))} 已按“父条目 + 变体”展示；若要分成独立装备，请在人工卡标明功能/数值差异。")
    suggestions.append("世界观一致性：建议把武器/饰品/货币的来源绑定到势力/地域（如宗门传承、家族产业、仙界矿区），与 world-map 的势力/边界/秘境交叉核对，避免出现“势力未产出却人人持有”的断层。")
    suggestions.append("阶段配置建议：给每个主要角色建立“年龄/境界阶段—武器栏—饰品栏—主货币—可获取渠道”五行表；角色跨阶段换装/换币时，标注触发事件、代价与旧装备去向。")

    # ---- 人工卡合并 ----
    valid_cards, invalid_cards = _load_cards(cards_arg, out_dir)
    rep: Dict[str, Any] = {
        "meta": {
            "tool": "system_atlas.py", "version": VERSION, "generated_at": wa._now(),
            "label": bm.get("label") or Path(source).stem, "source": source, "book_map": book_map_path,
            "files": [str(x) for x in files], "disclaimer": DISCLAIMER,
            "only_seeds": bool(only_seeds),
        },
        "summary": {
            "chapters": n_ch, "total_chars": total_chars,
            "weapons": len(weapons), "accessories": len(accessories), "currencies": len(currencies),
            "functional_accessories": len([x for x in accessories if x.get("category") == "功能饰品"]),
            "alias_groups": len([x for x in weapons + accessories if x.get("aliases")]),
            "variant_groups": len([x for x in weapons + accessories if x.get("variants")]),
            "characters_in_scope": len(chars_used), "stage_rows": len(character_stages),
        },
        "design_status": design_status,
        "weapons": weapons,
        "accessories": accessories,
        "currencies": currencies,
        "character_stages": character_stages,
        "suggestions": suggestions,
        "manual": {"cards_valid": len(valid_cards), "cards_invalid": len(invalid_cards),
                   "note": "人工卡按 name 合并到武器/饰品/货币；character_stages 按 character 替换；人工字段状态标「人工确认」；空值不覆盖自动层。"},
        "warnings": [],
    }
    if valid_cards or invalid_cards:
        _manual_apply(rep, valid_cards)
        # 重新统计（人工补充可能新增物品/阶段）
        rep["summary"].update({
            "weapons": len(rep["weapons"]), "accessories": len(rep["accessories"]), "currencies": len(rep["currencies"]),
            "functional_accessories": len([x for x in rep["accessories"] if x.get("category") == "功能饰品"]),
            "stage_rows": len(rep["character_stages"]),
        })
    if invalid_cards:
        rep["warnings"].append(f"有 {len(invalid_cards)} 张无效人工卡未合并；请检查 title 与卡片段。")
    if not valid_cards:
        rep["warnings"].append("未合并人工卡：自动层只给线索；建议按 systems/system-prompt.md 补 1 张人工卡，再用 --strict 复跑。")
    for k, ds in rep["design_status"].items():
        rep["warnings"].append(f"{k} 设计状态（自动判断）：{ds.get('is_designed')}；{ds.get('reason')}")
    return rep


# ------------------------- 渲染 -------------------------
def _md_field(f: Any) -> str:
    if not isinstance(f, dict):
        return str(f) if f else f"「{FIELD_MISSING}」"
    if f.get("status") == FIELD_MISSING or not _has_field(f):
        return f"「{FIELD_MISSING}」"
    vals = _field_values(f)
    txt = "；".join(vals[:4]) if vals else "—"
    ev = _field_ev(f)
    if ev:
        e = ev[0]
        txt += f"（第{e.get('chapter')}章：{e.get('quote')}）"
    return f"{txt} [{f.get('status', FIELD_SRC)}]"


def _md_ev(f: Any, n: int = 2) -> str:
    ev = _field_ev(f) if isinstance(f, dict) else []
    if not ev:
        return "—"
    return "；".join(f"第{e.get('chapter')}章：{e.get('quote')}" for e in ev[:n])


def _short_list(items: Any, key: str = "name", limit: int = 6) -> str:
    if not items:
        return FIELD_MISSING
    vals = []
    for x in items[:limit]:
        if isinstance(x, dict):
            vals.append(str(x.get(key) or x.get("name") or ""))
        else:
            vals.append(str(x))
    return "、".join([v for v in vals if v]) or FIELD_MISSING


def render_md(rep: Dict[str, Any]) -> str:
    m, s = rep["meta"], rep["summary"]
    L: List[str] = []
    L.append(f"# 角色与世界观系统设计 · {m['label']}")
    L.append("")
    L.append(f"> system_atlas.py v{m['version']} · {m['generated_at']} · 源：`{m['source']}`")
    L.append("")
    L.append(f"> {m['disclaimer']}")
    L.append("")
    L.append("## 0. 总览")
    L.append("")
    L.append(f"- 全书 **{s['chapters']}** 章 / **{s['total_chars']:,}** 字")
    L.append(f"- 武器 **{s['weapons']}** 件；饰品 **{s['accessories']}** 件（功能饰品 {s['functional_accessories']} 件）；货币/支付载体 **{s['currencies']}** 种")
    L.append(f"- 角色阶段配置：**{s['characters_in_scope']}** 个角色 / **{s['stage_rows']}** 个阶段行；人工卡：有效 {s['manual_cards_valid'] if 'manual_cards_valid' in s else rep['manual']['cards_valid']} / 无效 {rep['manual']['cards_invalid']}")
    L.append("")
    L.append("## 1. 系统设计状态（明确是否尚未设计）")
    L.append("")
    rows = []
    for k, label in (("weapons", "武器库"), ("accessories", "饰品系统"), ("currencies", "货币系统")):
        ds = rep["design_status"][k]
        rows.append([label, ds.get("is_designed", ""), ds.get("level", ""), ds.get("reason", ""), "、".join(ds.get("basis") or []) or "—"])
    L.append(wa._md_table(["系统", "是否已设计（自动判断）", "程度", "判断依据", "候选"], rows))
    L.append("")
    if rep["warnings"]:
        L.append("**提醒**")
        for w in rep["warnings"]:
            L.append(f"- {w}")
        L.append("")
    L.append("## 2. 武器库（完整清单）")
    L.append("")
    if rep["weapons"]:
        rows = []
        for it in rep["weapons"]:
            rows.append([it["name"], it.get("item_kind", ""), it.get("category", ""),
                         f"{it.get('first_chapter') or '?'}–{it.get('last_chapter') or '?'}", it.get("mentions", 0),
                         _short_list(it.get("owner_candidates"), "name", 4),
                         "；".join(_field_values(it.get("fields", {}).get("functions", {}))[:2]) or FIELD_MISSING,
                         "；".join(_field_values(it.get("fields", {}).get("upgrade", {}))[:2]) or FIELD_MISSING])
        L.append(wa._md_table(["名称", "类型", "分类（推测）", "章节跨度", "次数", "同句角色线索", "功能效果", "升级/进阶"], rows))
        L.append("")
        for it in rep["weapons"]:
            L.append(f"### {it['name']}（{it['id']} · {it.get('item_kind')} · {it.get('category')}）")
            L.append(f"- 首现/末现：第{it.get('first_chapter')}章 / 第{it.get('last_chapter')}章；出现 {it.get('mentions')} 次 / {it.get('chapters_count')} 章")
            L.append(f"- 功能效果：{_md_field(it.get('fields', {}).get('functions', {}))}")
            L.append(f"- 升级/进阶：{_md_field(it.get('fields', {}).get('upgrade', {}))}")
            if it.get("owner_candidates"):
                L.append("- 同句角色线索：" + "、".join(f"{x['name']}({x['count']})" for x in it["owner_candidates"]))
            else:
                L.append(f"- 同句角色线索：{FIELD_MISSING}")
            if it.get("world_refs"):
                L.append("- 同句世界观关联：" + "、".join(f"{x['name']}({x['type']})" for x in it["world_refs"]))
            if it.get("usage_by_character"):
                L.append("- 角色阶段使用：" + "；".join(f"{u['character']}·{u['stage_label']}" for u in it["usage_by_character"][:6]))
            if it.get("main_evidence"):
                L.append("- 原文证据：" + "；".join(f"第{e['chapter']}章 {e['quote']}" for e in it["main_evidence"][:3]))
            L.append("")
    else:
        L.append(f"武器库：{FIELD_MISSING}（自动未检出；可能尚未设计，建议人工卡确认）。")
        L.append("")
    L.append("## 3. 饰品系统（完整清单）")
    L.append("")
    if rep["accessories"]:
        rows = []
        for it in rep["accessories"]:
            rows.append([it["name"], it.get("item_kind", ""), it.get("category", ""),
                         f"{it.get('first_chapter') or '?'}–{it.get('last_chapter') or '?'}", it.get("mentions", 0),
                         _short_list(it.get("owner_candidates"), "name", 4),
                         "；".join(_field_values(it.get("fields", {}).get("functions", {}))[:2]) or FIELD_MISSING,
                         "；".join(_field_values(it.get("fields", {}).get("upgrade", {}))[:2]) or FIELD_MISSING])
        L.append(wa._md_table(["名称", "类型", "分类（推测）", "章节跨度", "次数", "同句角色线索", "功能效果", "升级/进阶"], rows))
        L.append("")
        for it in rep["accessories"]:
            L.append(f"### {it['name']}（{it['id']} · {it.get('item_kind')} · {it.get('category')}）")
            L.append(f"- 首现/末现：第{it.get('first_chapter')}章 / 第{it.get('last_chapter')}章；出现 {it.get('mentions')} 次 / {it.get('chapters_count')} 章")
            L.append(f"- 功能效果：{_md_field(it.get('fields', {}).get('functions', {}))}")
            L.append(f"- 升级/进阶：{_md_field(it.get('fields', {}).get('upgrade', {}))}")
            if it.get("owner_candidates"):
                L.append("- 同句角色线索：" + "、".join(f"{x['name']}({x['count']})" for x in it["owner_candidates"]))
            else:
                L.append(f"- 同句角色线索：{FIELD_MISSING}")
            if it.get("world_refs"):
                L.append("- 同句世界观关联：" + "、".join(f"{x['name']}({x['type']})" for x in it["world_refs"]))
            if it.get("usage_by_character"):
                L.append("- 角色阶段使用：" + "；".join(f"{u['character']}·{u['stage_label']}" for u in it["usage_by_character"][:6]))
            if it.get("main_evidence"):
                L.append("- 原文证据：" + "；".join(f"第{e['chapter']}章 {e['quote']}" for e in it["main_evidence"][:3]))
            L.append("")
    else:
        L.append(f"饰品系统：{FIELD_MISSING}（自动未检出；可能尚未设计，建议人工卡确认）。")
        L.append("")
    L.append("## 4. 货币系统")
    L.append("")
    if rep["currencies"]:
        for it in rep["currencies"]:
            L.append(f"### {it['name']}（{it['id']} · {it.get('kind')} · {it.get('category')}）")
            L.append(f"- 首现/末现：第{it.get('first_chapter')}章 / 第{it.get('last_chapter')}章；出现 {it.get('mentions')} 次 / {it.get('chapters_count')} 章")
            if it.get("grades"):
                L.append("- 等级/面额：" + "、".join(f"{g['name']}({g['mentions']}次)" for g in it["grades"]))
            L.append(f"- 用途：{_md_field(it.get('fields', {}).get('uses', {}))}")
            L.append(f"- 获取场景：{_md_field(it.get('fields', {}).get('acquisition', {}))}")
            L.append(f"- 消耗场景：{_md_field(it.get('fields', {}).get('consumption', {}))}")
            if it.get("stages"):
                L.append("- 阶段分布：" + "、".join(f"{x['label']} {x['mentions']}次" for x in it["stages"]))
                L.append(f"- 主导阶段：{it.get('dominant_stage')}")
            if it.get("main_evidence"):
                L.append("- 原文证据：" + "；".join(f"第{e['chapter']}章 {e['quote']}" for e in it["main_evidence"][:3]))
            L.append("")
    else:
        L.append(f"货币系统：{FIELD_MISSING}（自动未检出；可能尚未设计，建议人工卡确认）。")
        L.append("")
    L.append("## 5. 角色阶段配置（年龄/成长阶段对照表）")
    L.append("")
    if rep["character_stages"]:
        rows = []
        for r in rep["character_stages"]:
            age = "—"
            if r.get("age_start") is not None or r.get("age_end") is not None:
                a, b = r.get("age_start"), r.get("age_end")
                age = f"{a:g}" if isinstance(a, (int, float)) else str(a or "?")
                if b is not None and b != a:
                    age += f"–{b:g}" if isinstance(b, (int, float)) else f"–{b}"
                age += f"岁（{r.get('age_status')}）"
            elif r.get("age_status"):
                age = str(r.get("age_status"))
            other = r.get("other_config") or {}
            oth = "；".join([
                f"身份：{'/'.join(other.get('identity') or [])}" if other.get("identity") else "",
                f"技能：{'/'.join(other.get('skill_keywords') or [])}" if other.get("skill_keywords") else "",
                f"事件：{len(other.get('key_events') or [])}个" if other.get("key_events") else "",
            ]).strip("；") or "—"
            rows.append([r["character"], r.get("tier", ""), r.get("stage_label", ""), age,
                         f"第{r.get('chapter_start')}–{r.get('chapter_end')}章",
                         _short_list(r.get("weapons"), "name", 6), _short_list(r.get("accessories"), "name", 6),
                         _short_list(r.get("currencies"), "name", 6), oth])
        L.append(wa._md_table(["角色", "层级", "阶段", "年龄", "章节范围", "武器", "饰品", "货币", "其他配置（身份/技能/事件）"], rows))
    else:
        L.append(f"角色阶段配置：{FIELD_MISSING}（无角色表或未选出角色）。")
    L.append("")
    L.append("## 6. 补充建议（提升完整性、一致性）")
    L.append("")
    for i, sg in enumerate(rep["suggestions"], 1):
        L.append(f"{i}. {sg}")
    L.append("")
    L.append("## 7. 人工卡")
    L.append("")
    if rep["manual"]["cards_valid"] or rep["manual"]["cards_invalid"]:
        L.append(f"- 有效人工卡 {rep['manual']['cards_valid']} 张 / 无效 {rep['manual']['cards_invalid']} 张")
    else:
        L.append("未提供人工卡。自动结果是线索；请按 `systems/system-prompt.md` 复核后写卡，再用 `--strict` 复跑。")
    L.append("")
    L.append(f"> 生成时间：{m['generated_at']}")
    return "\n".join(L)


def render_brief(rep: Dict[str, Any]) -> str:
    m, s = rep["meta"], rep["summary"]
    L = [f"# 角色与世界观系统一页版 · {m['label']}", "",
         f"> system_atlas.py v{m['version']} · {m['generated_at']}", "",
         f"- 全书 {s['chapters']} 章 / {s['total_chars']:,} 字",
         f"- 武器 {s['weapons']} 件；饰品 {s['accessories']} 件（功能饰品 {s['functional_accessories']} 件）；货币/支付载体 {s['currencies']} 种；角色阶段 {s['stage_rows']} 行",
         f"- 人工卡：有效 {rep['manual']['cards_valid']} / 无效 {rep['manual']['cards_invalid']}", ""]
    L.append("## 系统设计状态")
    for k, label in (("weapons", "武器库"), ("accessories", "饰品系统"), ("currencies", "货币系统")):
        ds = rep["design_status"][k]
        L.append(f"- **{label}**：{ds.get('is_designed')} · {ds.get('level')} — {ds.get('reason')}")
    L.append("")
    L.append("## 武器库清单")
    for it in rep["weapons"]:
        L.append(f"- **{it['name']}**（{it.get('item_kind')} · {it.get('category')}；第{it.get('first_chapter')}–{it.get('last_chapter')}章；{it.get('mentions')}次）— 功能：{_md_field(it.get('fields', {}).get('functions', {}))}；升级：{_md_field(it.get('fields', {}).get('upgrade', {}))}")
    if not rep["weapons"]:
        L.append(f"- {FIELD_MISSING}")
    L.append("")
    L.append("## 饰品系统清单")
    for it in rep["accessories"]:
        L.append(f"- **{it['name']}**（{it.get('item_kind')} · {it.get('category')}；第{it.get('first_chapter')}–{it.get('last_chapter')}章；{it.get('mentions')}次）— 功能：{_md_field(it.get('fields', {}).get('functions', {}))}；升级：{_md_field(it.get('fields', {}).get('upgrade', {}))}")
    if not rep["accessories"]:
        L.append(f"- {FIELD_MISSING}")
    L.append("")
    L.append("## 货币系统")
    for it in rep["currencies"]:
        L.append(f"- **{it['name']}**（{it.get('kind')} · {it.get('category')}；{it.get('mentions')}次）— 用途：{_md_field(it.get('fields', {}).get('uses', {}))}；获取：{_md_field(it.get('fields', {}).get('acquisition', {}))}；消耗：{_md_field(it.get('fields', {}).get('consumption', {}))}")
    if not rep["currencies"]:
        L.append(f"- {FIELD_MISSING}")
    L.append("")
    L.append("## 角色阶段配置（节选）")
    for r in rep["character_stages"][:20]:
        L.append(f"- **{r['character']} · {r['stage_label']}**（第{r.get('chapter_start')}–{r.get('chapter_end')}章）：武器 {_short_list(r.get('weapons'), 'name', 5)}；饰品 {_short_list(r.get('accessories'), 'name', 5)}；货币 {_short_list(r.get('currencies'), 'name', 5)}")
    if not rep["character_stages"]:
        L.append(f"- {FIELD_MISSING}")
    L.append("")
    L.append("## 补充建议")
    for i, sg in enumerate(rep["suggestions"][:10], 1):
        L.append(f"{i}. {sg}")
    return "\n".join(L)


# ------------------------- HTML -------------------------
def _h(v: Any) -> str:
    return html_lib.escape("" if v is None else str(v))


def _h_field(f: Any) -> str:
    if not isinstance(f, dict):
        return _h(f) if f else f"「{FIELD_MISSING}」"
    if f.get("status") == FIELD_MISSING or not _has_field(f):
        return f"<span class='muted'>「{FIELD_MISSING}」</span>"
    vals = _field_values(f)
    txt = "；".join(vals[:4]) if vals else "—"
    st = _h(f.get("status", FIELD_SRC))
    out = f"<span class='val'>{_h(txt)}</span> <span class='tag'>{st}</span>"
    ev = _field_ev(f)
    if ev:
        e = ev[0]
        out += f"<div class='ev'>第{_h(e.get('chapter'))}章：{_h(e.get('quote'))}</div>"
    return out


def _h_evidence(evs: Any, n: int = 3) -> str:
    if not evs:
        return "<span class='muted'>—</span>"
    return "<div class='ev'>" + "<br>".join(f"第{_h(e.get('chapter'))}章：{_h(e.get('quote'))}" for e in evs[:n] if isinstance(e, dict)) + "</div>"


def render_html(rep: Dict[str, Any]) -> str:
    m, s = rep["meta"], rep["summary"]
    css = """
    :root{--ink:#1f2933;--muted:#6b7280;--line:#d9d2c3;--paper:#fbf8f1;--card:#fffdf8;--accent:#7c4a2d;--gold:#a87932;--red:#a33a2a;--blue:#2f5d73;--green:#3d6b4f}
    *{box-sizing:border-box} body{margin:0;background:var(--paper);color:var(--ink);font-family:"Noto Sans SC","Microsoft YaHei",system-ui,sans-serif;line-height:1.65}
    .wrap{max-width:1240px;margin:0 auto;padding:24px 18px 60px}
    header{background:linear-gradient(135deg,#2f241c,#5b3a26 55%,#7c4a2d);color:#fff8ea;border-radius:16px;padding:24px 26px;box-shadow:0 8px 24px rgba(60,35,20,.18)}
    header h1{margin:0 0 8px;font-size:26px;letter-spacing:.5px} header p{margin:4px 0;color:#f3e6d3;font-size:13px}
    .stats{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:10px;margin:16px 0 20px}
    .stat{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px;text-align:center}
    .stat b{display:block;font-size:22px;color:var(--accent)} .stat span{font-size:12px;color:var(--muted)}
    section{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 20px;margin:16px 0;box-shadow:0 2px 8px rgba(70,50,30,.04)}
    h2{margin:0 0 12px;font-size:20px;color:#4b2f1c;border-left:5px solid var(--gold);padding-left:10px}
    h3{margin:16px 0 6px;font-size:16px;color:#4b2f1c}
    table{width:100%;border-collapse:collapse;font-size:13px;margin:8px 0 14px}
    th,td{border:1px solid var(--line);padding:7px 8px;text-align:left;vertical-align:top}
    th{background:#f3eadb;color:#4b2f1c;white-space:nowrap}
    tr:nth-child(even) td{background:#fdfaf4}
    .tag{display:inline-block;padding:1px 7px;border-radius:999px;background:#efe3d1;color:#6d4528;font-size:11px;white-space:nowrap}
    .tag.src{background:#fff1d6;color:#8a5a16}.tag.manual{background:#dff3e5;color:#2f6b45}.tag.miss{background:#f3f3f3;color:#777}
    .muted{color:var(--muted)} .ev{font-size:12px;color:#6b5a48;margin-top:3px;padding-left:8px;border-left:2px solid #e4d5bd}
    .badge{display:inline-block;padding:3px 10px;border-radius:999px;font-weight:700;font-size:12px}
    .yes{background:#dff3e5;color:#245c3b}.part{background:#fff1d6;color:#8a5a16}.no{background:#fde2dd;color:#8b2c1e}
    .card{border:1px solid var(--line);border-radius:12px;padding:12px 14px;margin:10px 0;background:#fffefa}
    .card h3{margin:0 0 4px} .kv{font-size:13px;margin:3px 0}
    .sugg{margin:6px 0;padding:8px 10px;background:#f8f1e5;border-left:3px solid var(--gold);border-radius:6px;font-size:13px}
    .status-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}
    .status-box{border:1px solid var(--line);border-radius:12px;padding:12px;background:#fffefa}
    .pill{display:inline-block;margin:2px 4px 2px 0;padding:2px 8px;border:1px solid #dbcbb2;border-radius:999px;background:#fbf5ea;font-size:12px}
    .small{font-size:12px;color:var(--muted)}
    @media(max-width:860px){.stats{grid-template-columns:repeat(3,1fr)}.status-grid{grid-template-columns:1fr}table{display:block;overflow-x:auto}}
    """
    L: List[str] = []
    L.append("<!DOCTYPE html><html lang='zh-CN'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>")
    L.append(f"<title>角色与世界观系统设计 · {_h(m['label'])}</title><style>{css}</style></head><body><div class='wrap'>")
    L.append(f"<header><h1>🧭 角色与世界观系统设计 · {_h(m['label'])}</h1>")
    L.append(f"<p>system_atlas.py v{_h(m['version'])} · {_h(m['generated_at'])} · 源：{_h(m['source'])}</p>")
    L.append(f"<p>{_h(m['disclaimer'])}</p>")
    L.append("<p class='small'><a href='../index.html' style='color:#ffe9b8'>🏠 项目总览</a> · <a href='../world/world-map.html' style='color:#ffe9b8'>🗺️ 世界地图</a> · <a href='../characters/characters-map.html' style='color:#ffe9b8'>👥 角色图谱</a> · <a href='../martial/martial-map.html' style='color:#ffe9b8'>🥋 武学体系</a></p></header>")
    L.append("<div class='stats'>")
    for val, lab in ((s['weapons'], "武器"), (s['accessories'], "饰品"), (s['functional_accessories'], "功能饰品"), (s['currencies'], "货币/载体"), (s['stage_rows'], "角色阶段行"), (rep['manual']['cards_valid'], "有效人工卡")):
        L.append(f"<div class='stat'><b>{_h(val)}</b><span>{_h(lab)}</span></div>")
    L.append("</div>")
    # 设计状态
    L.append("<section id='status'><h2>1. 系统设计状态（明确是否尚未设计）</h2><div class='status-grid'>")
    for k, label in (("weapons", "⚔️ 武器库"), ("accessories", "💍 饰品系统"), ("currencies", "💰 货币系统")):
        ds = rep["design_status"][k]
        isd = ds.get("is_designed", "")
        cls = "yes" if isd.startswith("是") else ("part" if isd.startswith("部分") or isd.startswith("仅") else "no")
        basis = "".join(f"<span class='pill'>{_h(x)}</span>" for x in (ds.get("basis") or []))
        L.append(f"<div class='status-box'><h3>{label}</h3><span class='badge {cls}'>{_h(isd)}</span> <span class='small'>{_h(ds.get('level'))}</span><p class='small'>{_h(ds.get('reason'))}</p><div>{basis or '<span class=muted>无候选</span>'}</div></div>")
    L.append("</div>")
    if rep["warnings"]:
        L.append("<div class='sugg'>" + "<br>".join("⚠️ " + _h(w) for w in rep["warnings"]) + "</div>")
    L.append("</section>")
    # 武器
    L.append("<section id='weapons'><h2>2. ⚔️ 武器库（完整清单）</h2>")
    if rep["weapons"]:
        L.append("<table><tr><th>名称</th><th>类型</th><th>分类</th><th>章节</th><th>次数</th><th>同句角色</th><th>功能效果</th><th>升级/进阶</th></tr>")
        for it in rep["weapons"]:
            f = it.get("fields") or {}
            L.append(f"<tr><td><b>{_h(it['name'])}</b><div class='small'>{_h(it['id'])}</div></td><td>{_h(it.get('item_kind'))}</td><td>{_h(it.get('category'))}</td><td>第{_h(it.get('first_chapter'))}–{_h(it.get('last_chapter'))}章</td><td>{_h(it.get('mentions'))}</td><td>{_h(_short_list(it.get('owner_candidates'), 'name', 4))}</td><td>{_h_field(f.get('functions'))}</td><td>{_h_field(f.get('upgrade'))}</td></tr>")
        L.append("</table>")
        for it in rep["weapons"]:
            f = it.get("fields") or {}
            L.append(f"<div class='card'><h3>🗡️ {_h(it['name'])} <span class='small'>{_h(it['id'])} · {_h(it.get('item_kind'))} · {_h(it.get('category'))}</span></h3>")
            L.append(f"<div class='kv'>首现/末现：第{_h(it.get('first_chapter'))}章 / 第{_h(it.get('last_chapter'))}章；出现 {_h(it.get('mentions'))} 次 / {_h(it.get('chapters_count'))} 章</div>")
            L.append(f"<div class='kv'>功能效果：{_h_field(f.get('functions'))}</div>")
            L.append(f"<div class='kv'>升级/进阶：{_h_field(f.get('upgrade'))}</div>")
            if it.get("owner_candidates"):
                L.append("<div class='kv'>同句角色线索：" + "、".join(f"{_h(x['name'])}({_h(x['count'])})" for x in it["owner_candidates"]) + "</div>")
            if it.get("world_refs"):
                L.append("<div class='kv'>同句世界观关联：" + "、".join(f"{_h(x['name'])}({_h(x['type'])})" for x in it["world_refs"]) + "</div>")
            if it.get("main_evidence"):
                L.append("<div class='ev'>原文证据：<br>" + "<br>".join(f"第{_h(e.get('chapter'))}章：{_h(e.get('quote'))}" for e in it["main_evidence"][:3]) + "</div>")
            L.append("</div>")
    else:
        L.append(f"<p class='muted'>武器库：{FIELD_MISSING}（自动未检出，建议人工卡确认是否尚未设计）。</p>")
    L.append("</section>")
    # 饰品
    L.append("<section id='accessories'><h2>3. 💍 饰品系统（完整清单）</h2>")
    if rep["accessories"]:
        L.append("<table><tr><th>名称</th><th>类型</th><th>分类</th><th>章节</th><th>次数</th><th>同句角色</th><th>功能效果</th><th>升级/进阶</th></tr>")
        for it in rep["accessories"]:
            f = it.get("fields") or {}
            L.append(f"<tr><td><b>{_h(it['name'])}</b><div class='small'>{_h(it['id'])}</div></td><td>{_h(it.get('item_kind'))}</td><td>{_h(it.get('category'))}</td><td>第{_h(it.get('first_chapter'))}–{_h(it.get('last_chapter'))}章</td><td>{_h(it.get('mentions'))}</td><td>{_h(_short_list(it.get('owner_candidates'), 'name', 4))}</td><td>{_h_field(f.get('functions'))}</td><td>{_h_field(f.get('upgrade'))}</td></tr>")
        L.append("</table>")
        for it in rep["accessories"]:
            f = it.get("fields") or {}
            L.append(f"<div class='card'><h3>💍 {_h(it['name'])} <span class='small'>{_h(it['id'])} · {_h(it.get('item_kind'))} · {_h(it.get('category'))}</span></h3>")
            L.append(f"<div class='kv'>首现/末现：第{_h(it.get('first_chapter'))}章 / 第{_h(it.get('last_chapter'))}章；出现 {_h(it.get('mentions'))} 次 / {_h(it.get('chapters_count'))} 章</div>")
            L.append(f"<div class='kv'>功能效果：{_h_field(f.get('functions'))}</div>")
            L.append(f"<div class='kv'>升级/进阶：{_h_field(f.get('upgrade'))}</div>")
            if it.get("owner_candidates"):
                L.append("<div class='kv'>同句角色线索：" + "、".join(f"{_h(x['name'])}({_h(x['count'])})" for x in it["owner_candidates"]) + "</div>")
            if it.get("world_refs"):
                L.append("<div class='kv'>同句世界观关联：" + "、".join(f"{_h(x['name'])}({_h(x['type'])})" for x in it["world_refs"]) + "</div>")
            if it.get("main_evidence"):
                L.append("<div class='ev'>原文证据：<br>" + "<br>".join(f"第{_h(e.get('chapter'))}章：{_h(e.get('quote'))}" for e in it["main_evidence"][:3]) + "</div>")
            L.append("</div>")
    else:
        L.append(f"<p class='muted'>饰品系统：{FIELD_MISSING}（自动未检出，建议人工卡确认是否尚未设计）。</p>")
    L.append("</section>")
    # 货币
    L.append("<section id='currencies'><h2>4. 💰 货币系统</h2>")
    if rep["currencies"]:
        for it in rep["currencies"]:
            f = it.get("fields") or {}
            L.append(f"<div class='card'><h3>💰 {_h(it['name'])} <span class='small'>{_h(it['id'])} · {_h(it.get('kind'))} · {_h(it.get('category'))}</span></h3>")
            L.append(f"<div class='kv'>首现/末现：第{_h(it.get('first_chapter'))}章 / 第{_h(it.get('last_chapter'))}章；出现 {_h(it.get('mentions'))} 次 / {_h(it.get('chapters_count'))} 章</div>")
            if it.get("grades"):
                L.append("<div class='kv'>等级/面额：" + "、".join(f"{_h(g['name'])}({_h(g['mentions'])}次)" for g in it["grades"]) + "</div>")
            L.append(f"<div class='kv'>用途：{_h_field(f.get('uses'))}</div>")
            L.append(f"<div class='kv'>获取场景：{_h_field(f.get('acquisition'))}</div>")
            L.append(f"<div class='kv'>消耗场景：{_h_field(f.get('consumption'))}</div>")
            if it.get("stages"):
                L.append("<div class='kv'>阶段分布：" + "、".join(f"{_h(x['label'])} {_h(x['mentions'])}次" for x in it["stages"]) + f"；主导阶段：{_h(it.get('dominant_stage'))}</div>")
            if it.get("main_evidence"):
                L.append("<div class='ev'>原文证据：<br>" + "<br>".join(f"第{_h(e.get('chapter'))}章：{_h(e.get('quote'))}" for e in it["main_evidence"][:3]) + "</div>")
            L.append("</div>")
    else:
        L.append(f"<p class='muted'>货币系统：{FIELD_MISSING}（自动未检出，建议人工卡确认是否尚未设计）。</p>")
    L.append("</section>")
    # 阶段配置
    L.append("<section id='stages'><h2>5. 🧬 角色阶段配置（年龄/成长阶段对照表）</h2>")
    if rep["character_stages"]:
        L.append("<table><tr><th>角色</th><th>层级</th><th>阶段</th><th>年龄</th><th>章节范围</th><th>武器</th><th>饰品</th><th>货币</th><th>其他配置</th></tr>")
        for r in rep["character_stages"]:
            age = "—"
            if r.get("age_start") is not None or r.get("age_end") is not None:
                a, b = r.get("age_start"), r.get("age_end")
                age = f"{a:g}" if isinstance(a, (int, float)) else str(a or "?")
                if b is not None and b != a:
                    age += f"–{b:g}" if isinstance(b, (int, float)) else f"–{b}"
                age += f"岁（{_h(r.get('age_status'))}）"
            elif r.get("age_status"):
                age = _h(r.get("age_status"))
            other = r.get("other_config") or {}
            oth = "；".join([
                f"身份：{'/'.join(_h(x) for x in (other.get('identity') or []))}" if other.get("identity") else "",
                f"技能：{'/'.join(_h(x) for x in (other.get('skill_keywords') or []))}" if other.get("skill_keywords") else "",
                f"事件：{len(other.get('key_events') or [])}个" if other.get("key_events") else "",
            ]).strip("；") or "—"
            L.append(f"<tr><td><b>{_h(r['character'])}</b></td><td>{_h(r.get('tier'))}</td><td>{_h(r.get('stage_label'))}</td><td>{age}</td><td>第{_h(r.get('chapter_start'))}–{_h(r.get('chapter_end'))}章</td><td>{_h(_short_list(r.get('weapons'), 'name', 6))}</td><td>{_h(_short_list(r.get('accessories'), 'name', 6))}</td><td>{_h(_short_list(r.get('currencies'), 'name', 6))}</td><td>{oth}</td></tr>")
        L.append("</table>")
    else:
        L.append(f"<p class='muted'>角色阶段配置：{FIELD_MISSING}（无角色表或未选出角色）。</p>")
    L.append("</section>")
    # 建议
    L.append("<section id='suggestions'><h2>6. 🧩 补充建议（提升完整性、一致性）</h2>")
    for i, sg in enumerate(rep["suggestions"], 1):
        L.append(f"<div class='sugg'><b>{i}.</b> {_h(sg)}</div>")
    L.append("</section>")
    # 人工卡
    L.append("<section id='manual'><h2>7. 📝 人工卡与复核</h2>")
    L.append(f"<p class='small'>有效人工卡 {rep['manual']['cards_valid']} 张 / 无效 {rep['manual']['cards_invalid']} 张。{_h(rep['manual'].get('note', ''))}</p>")
    if rep["manual"]["cards_valid"]:
        for it in rep["currencies"] + rep["weapons"] + rep["accessories"]:
            if it.get("status") == FIELD_MANUAL:
                L.append(f"<span class='pill'>人工确认：{_h(it['name'])}</span>")
    else:
        L.append("<p class='note small'>未提供人工卡。自动结果只是线索；请按 <code>system-prompt.md</code> 复核后写卡，再用 <code>--strict</code> 校验。</p>")
    L.append("</section>")
    L.append(f"<p class='small'>生成时间：{_h(m['generated_at'])} · 自动层不编造设定，所有推断均标「推测/自动判断」。</p>")
    L.append("</div></body></html>")
    return "\n".join(L)


# ------------------------- CLI -------------------------
def add_systems_subparser(sub: Any) -> None:
    sub = sub.add_subparsers(dest="systems_command", required=True)
    ps = sub.add_parser("scan", help="扫描角色与世界观系统：武器库/饰品系统/货币系统/角色阶段配置")
    ps.add_argument("source", help="小说 txt/md 文件或目录")
    ps.add_argument("--book-map", default="", help="book-map.json 路径")
    ps.add_argument("--out", required=True, help="deep-dive 输出目录")
    ps.add_argument("--characters", default="", help="characters.json 路径（默认 <out>/characters/characters.json）")
    ps.add_argument("--world", default="", help="world-map.json 路径（默认 <out>/world/world-map.json）")
    ps.add_argument("--weapons", default="", help="强制保留/补漏的武器名，逗号分隔")
    ps.add_argument("--accessories", default="", help="强制保留/补漏的饰品名，逗号分隔")
    ps.add_argument("--currencies", default="", help="强制保留/补漏的货币名，逗号分隔")
    ps.add_argument("--max-characters", type=int, default=15, help="角色阶段配置纳入的角色数上限；0=全部")
    ps.add_argument("--only-seeds", action="store_true", help="武器/饰品/货币只保留 --weapons/--accessories/--currencies 指定清单（用于人工精校后的完整统计）")
    ps.add_argument("--cards", default="", help="人工卡 json 文件或目录")
    ps.add_argument("--strict", action="store_true", help="要求至少 1 张有效人工卡且无无效卡，否则返回 2")
    ps.set_defaults(func=dispatch_systems)


def dispatch_systems(args: Any) -> int:
    out_dir = Path(args.out).expanduser().resolve()
    rep = analyze(
        source=args.source, book_map_path=args.book_map, out_dir=out_dir,
        characters_arg=args.characters, world_arg=args.world,
        weapons_arg=args.weapons, accessories_arg=args.accessories, currencies_arg=args.currencies,
        cards_arg=args.cards, max_characters=args.max_characters, only_seeds=bool(getattr(args, "only_seeds", False)),
    )
    sdir = out_dir / "systems"
    (sdir / "cards").mkdir(parents=True, exist_ok=True)
    (sdir / "system-map.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    (sdir / "system-map.md").write_text(render_md(rep), encoding="utf-8")
    (sdir / "system-brief.md").write_text(render_brief(rep), encoding="utf-8")
    (sdir / "system-map.html").write_text(render_html(rep), encoding="utf-8")
    template = {
        "title": "角色与世界观系统人工复核卡（示例，按原文填写；没读到就写原文未提及，推断请标推测）",
        "design_status": {
            "weapons": {"is_designed": "是/部分是/否/待确认", "level": "完整/有限/尚未设计/人工确认", "reason": "依据", "basis": ["证据名或章节"]},
            "accessories": {"is_designed": "", "level": "", "reason": "", "basis": []},
            "currencies": {"is_designed": "", "level": "", "reason": "", "basis": []}
        },
        "weapons": [{
            "name": "武器名", "kind": "具体武器/通用武器类型/法器", "category": "分类",
            "functions": ["功能效果原文短句或关键词"], "upgrade": "升级/进阶流程；没有就写原文未提及",
            "aliases": ["别名"], "usage_by_character": [{"character": "角色名", "stage_label": "22岁·初期", "chapter_start": 1, "chapter_end": 50}],
            "evidence": [{"chapter": 1, "quote": "≤30字"}]
        }],
        "accessories": [{
            "name": "饰品名", "category": "功能饰品/普通饰品/成长型饰品", "functions": ["功能效果"],
            "upgrade": "升级/进阶流程；没有就写原文未提及", "aliases": ["别名"],
            "usage_by_character": [{"character": "角色名", "stage_label": "22岁·初期"}],
            "evidence": [{"chapter": 1, "quote": "≤30字"}]
        }],
        "currencies": [{
            "name": "货币名", "kind": "货币/支付载体", "category": "现代法币/修真货币/其他",
            "grades": [{"name": "下品灵石", "mentions": 1}],
            "uses": ["用途"], "acquisition": ["获取场景"], "consumption": ["消耗场景"],
            "evidence": [{"chapter": 1, "quote": "≤30字"}]
        }],
        "character_stages": [{
            "character": "角色名", "tier": "S/A/B/C",
            "stages": [{
                "stage_label": "22岁·初期", "age_start": 22, "age_end": 22, "age_status": "原文明示",
                "chapter_start": 1, "chapter_end": 100,
                "weapons": ["武器名"], "accessories": ["饰品名"], "currencies": ["货币名"],
                "other_config": {"identity": ["身份"], "role_labels": ["角色标签"], "skill_keywords": ["技能"], "key_events": []},
                "evidence": [{"chapter": 1, "quote": "≤30字"}]
            }]
        }],
        "suggestions": ["补充建议"]
    }
    (sdir / "system-card.template.json").write_text(json.dumps(template, ensure_ascii=False, indent=2), encoding="utf-8")
    prompt = f"""# 角色与世界观系统人工复核提示词（{rep['meta']['label']}）

你是小说设定整理员。请逐章阅读原文与 `systems/system-map.json` 的证据，只做“复核 + 补缺口”，禁止编造。
只允许四种状态：`原文未提及` / `推测` / `原文线索` / `人工确认`。

## 任务
1. 先判断武器库、饰品系统、货币系统是否已设计（是/部分是/否/待确认），写出依据。
2. 武器库：逐件写名称/别名/分类/功能效果/可使用角色与阶段/升级或进阶流程；没有证据就写「原文未提及」。
3. 饰品系统：逐件写名称/别名/功能/佩戴/升级或进阶；区分普通饰品与功能/成长型饰品。
4. 货币系统：逐种写类型/面额等级/用途/获取场景/消耗场景/主导阶段；有跨体系兑换就写，没有就写「原文未提及」。
5. 角色阶段配置：按角色年龄或成长阶段列“阶段标签—年龄—章节范围—武器—饰品—货币—其他配置（身份/技能/关键事件）”。
6. 补充建议：给 5–10 条能提升完整性、一致性的设计建议（获取/升级/限制/兑换/栏位/旧装备去向/势力来源）。
7. 原文引用 ≤30 字，标章节；不要把“自动线索”写成“确认设定”。

## 输出
生成 `cards.json`（`{{"cards":[...]}}`）或 `cards/<名称>.json`，字段参考 `system-card.template.json`，然后执行：
`python -X utf8 <skill_dir>/scripts/deep_dive.py systems scan "<源>" --book-map "<book-map.json>" --out "<deep-dive>" --cards "<deep-dive>/systems/cards.json" --strict`
"""
    (sdir / "system-prompt.md").write_text(prompt, encoding="utf-8")

    s = rep["summary"]
    print(f"角色与世界观系统扫描完成：{s['chapters']} 章 | 武器 {s['weapons']} | 饰品 {s['accessories']}（功能 {s['functional_accessories']}）| 货币/载体 {s['currencies']} | 角色阶段 {s['stage_rows']} 行（{s['characters_in_scope']} 角色）| 人工卡 {rep['manual']['cards_valid']}")
    print(f"输出目录：{sdir}")
    print(f"HTML：{sdir / 'system-map.html'}")
    if args.strict:
        if rep["manual"]["cards_invalid"] > 0 or rep["manual"]["cards_valid"] == 0:
            print("STRICT：缺少有效人工卡或存在无效卡，返回 2。")
            return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(0)