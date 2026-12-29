#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
performance_atlas.py — 角色场景表现矩阵（v3.3）

功能：
  scan   自动抽取角色在不同情绪 / 对话对象 / 情境下的对白、表情、身体与行为候选，
         合并人工卡，输出 performance-map.json / .md / .html 与模板文件。
  query  写作前查询：按角色 + 对象 + 场景 + 情绪返回声线模板、表情动作、OOC 禁区。
  check  写作后检查：声线趋同、表情套路、禁用句 / OOC 风险提示。

边界：
  - 自动层只产候选线索，真实情绪、潜台词、表里反差、破防阈值、OOC 禁区必须由人工卡确认。
  - 原文没有的信息写“原文未提及”，规则推断写“推测”，人工卡写“人工确认”。
"""
from __future__ import annotations

import argparse
import html as html_lib
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import book_scan as bs
import character_atlas as ca

VERSION = "3.3"
TOOL = "novel-style-forge/performance_atlas"

DISCLAIMER = (
    "角色场景表现矩阵的自动层来自原文中对白归属、情绪/动作/场景词表的规则线索，"
    "不是文学定论；真实情绪、潜台词、表里反差、破防阈值与 OOC 禁区没有原文证据时写“原文未提及”，"
    "规则推断写“推测”，人工卡确认的内容写“人工确认”。"
)

# ---------------------------------------------------------------------------
# 词表
# ---------------------------------------------------------------------------
BUCKETS = ["平静", "压抑", "爆发"]
PARTNER_ROLES = ["亲密/平级", "上级/权威", "敌对/陌生"]
GRID_ORDER = [(b, r) for b in BUCKETS for r in PARTNER_ROLES]

SCENE_RULES: List[Tuple[str, re.Pattern]] = [
    ("战斗/冲突", re.compile(r"打|杀|攻|出手|战斗|血|挡|劈|拳|剑|炸|轰|冲锋|搏斗|交手|偷袭")),
    ("公开批评/对峙", re.compile(r"质问|批评|指责|反驳|嘲讽|吵|吼|骂|滚|对峙|羞辱|挑衅|逼问")),
    ("审讯/施压", re.compile(r"审讯|审问|逼问|威胁|老实|交出|交代|警告|威胁|压迫|跪下|饶命")),
    ("谈判/交易", re.compile(r"谈|条件|交易|合作|合同|价格|买|卖|签|协议|投资|分成|贷款")),
    ("亲密/情感", re.compile(r"抱|亲|吻|牵手|怀里|想你|喜欢|爱|媳妇|老婆|老公|宝贝|心跳|脸颊|靠在")),
    ("求助/安慰", re.compile(r"求|帮帮我|救|安慰|别哭|没事|放心|照顾|拜托|求求|原谅")),
    ("危机/受伤", re.compile(r"危险|受伤|流血|中毒|快跑|逃|救命|昏倒|倒下|虚弱|急救|医院")),
    ("日常/闲聊", re.compile(r"吃|喝|聊|笑|问道|说道|回答|点点头|摇头|寒暄|坐下|喝茶|吃饭")),
]

EMOTION_RULES: List[Tuple[str, re.Pattern]] = [
    ("愤怒", re.compile(r"怒|愤怒|吼|骂|咬牙|冷声|杀意|滚|恨|拍桌|瞪|咆哮|暴怒|阴沉|沉声|老子|竟敢|放干净")),
    ("恐惧", re.compile(r"怕|恐惧|颤|发抖|惊|慌|骇|冷汗|脸色发白|腿软")),
    ("悲伤", re.compile(r"悲|哭|泪|痛|伤心|委屈|难过|哽咽|红了眼|酸楚")),
    ("喜悦", re.compile(r"笑|喜|开心|高兴|兴奋|乐|哈哈|喜悦|满意")),
    ("羞耻/尴尬", re.compile(r"羞|脸红|尴尬|窘|不好意思|低头|难为情|讪讪")),
    ("焦虑/紧张", re.compile(r"紧张|担心|急|不安|焦虑|忐忑|着急|心慌")),
    ("轻蔑", re.compile(r"冷|蔑|讽|不屑|嗤|嘲笑|横了|冷哼|淡淡|冷笑")),
]

SUPPRESS_RE = re.compile(r"强忍|忍住|压住|压抑|克制|表面|装作|假装|不动声色|面无表情|挤出|咬着牙|硬撑|沉默|低下头|攥紧")
OUTBURST_RE = re.compile(r"暴怒|失控|咆哮|吼|拍桌|砸|掀|怒吼|大骂|歇斯底里|发飙|厉声")

SPEED_VOLUME_RULES: List[Tuple[str, re.Pattern]] = [
    ("低声/压低", re.compile(r"低声|轻声|压低|小声|呢喃|喃喃")),
    ("沉声/缓慢", re.compile(r"沉声|缓缓|慢慢|淡淡|不紧不慢|停顿")),
    ("急促/拔高", re.compile(r"急声|急促|大喊|大声|吼|咆哮|惊叫|脱口|抢着")),
    ("结巴/犹豫", re.compile(r"结巴|支支吾吾|犹豫|顿了顿|吞吐|半晌")),
]

FACE_RE = re.compile(r"眼神|目光|眼睛|眼眶|眉头|眉梢|嘴角|脸色|脸颊|嘴唇|咬牙|冷笑|微笑|面无表情|神色|表情|抬头|低头|眯眼|瞪大|红了眼|翻白眼")
BODY_RE = re.compile(r"手指|指尖|拳头|拳头|手掌|握紧|攥紧|拍桌|挥手|摆手|双手|肩膀|转身|起身|后退|上前|脚步|站着|坐着|靠着|抱住|推开|拉住|点头|摇头|低头|抬头|背过身|双手叉腰|搓手|挠头")
FACE_CUES_RE = re.compile(r"眼神|目光|眼睛|眼眶|眉头|眉梢|嘴角|脸色|脸颊|嘴唇|咬牙|冷笑|微笑|面无表情|神色|表情|眯眼|瞪大|红了眼|翻白眼")
BODY_CUES_RE = re.compile(r"手指|指尖|拳头|握紧|攥紧|拍桌|挥手|摆手|双手|肩膀|转身|起身|后退|上前|脚步|站着|坐着|靠着|抱住|推开|拉住|点头|摇头|低头|抬头|叉腰|搓手|挠头")
TONE_WORDS_RE = re.compile(r"([呵哈哼嗯哎唉嘿哟哦啊呀吧呢罢了])(?=[，。！？…,\s]|$)")
ADDRESS_RE = re.compile(r"(老板|老板娘|师父|师傅|师兄|师姐|师弟|师妹|爷爷|奶奶|大伯|大叔|阿姨|叔叔|医生|陈先生|小姐|先生|女士|哥|姐|兄弟|混蛋|畜生|小子|老东西|大人|长老|掌门|宗主|陛下|殿下)")

CLICHE_CUES = [
    "嘴角勾起一抹弧度", "露出一抹意味深长的笑容", "眼神中闪过一丝不易察觉的",
    "眸色一暗", "眸色一沉", "瞳孔骤缩", "浑身一震", "不由得一怔", "脸色瞬间铁青",
    "嘴角抽搐", "倒吸一口凉气", "空气仿佛凝固", "心中翻江倒海", "心中掀起惊涛骇浪",
]

DISCLAIMER_SHORT = "自动线索需人工复核"

# ---------------------------------------------------------------------------
# 通用工具
# ---------------------------------------------------------------------------
def _now_cn() -> str:
    return datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S")


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def _trim(text: str, limit: int = 80) -> str:
    s = re.sub(r"\s+", " ", str(text or "")).strip()
    return s if len(s) <= limit else s[: limit - 1] + "…"


def _slug(s: str) -> str:
    return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "_", str(s or "")).strip("_") or "card"


def _match_label(rules: Sequence[Tuple[str, re.Pattern]], text: str, default: str) -> str:
    for label, pat in rules:
        if pat.search(text):
            return label
    return default


def _match_all(rules: Sequence[Tuple[str, re.Pattern]], text: str) -> List[str]:
    out = []
    for label, pat in rules:
        if pat.search(text):
            out.append(label)
    return out


def _cues(regex: re.Pattern, text: str) -> List[str]:
    return list(dict.fromkeys(m.group(0) for m in regex.finditer(text or "")))[:4]


def _relation_role(rel_type: str) -> str:
    t = str(rel_type or "")
    if any(k in t for k in ("敌", "仇", "对立", "冲突", "反目", "对手")):
        return "敌对/陌生"
    if any(k in t for k in ("师", "父", "母", "长", "上司", "老板", "领导", "主", "下", "徒", "晚辈", "爷", "奶", "叔", "伯")):
        return "上级/权威"
    if any(k in t for k in ("情感", "暧昧", "亲", "妻", "夫", "男", "女", "友", "兄弟", "姐妹", "同", "伴", "恋")):
        return "亲密/平级"
    return "亲密/平级"


def _normalize_role(role: str) -> str:
    r = str(role or "")
    if not r or "未识别" in r or "未提及" in r:
        return "未识别"
    if any(k in r for k in ("亲密", "平级", "朋友", "同级", "友", "伴侣", "亲人")):
        return "亲密/平级"
    if any(k in r for k in ("上级", "权威", "长辈", "老板", "领导", "师父", "父", "母", "统治")):
        return "上级/权威"
    if any(k in r for k in ("敌对", "陌生", "敌人", "对手", "敌对", "仇", "对立")):
        return "敌对/陌生"
    return "亲密/平级"


def _bucket_from(emotion: str, context: str, intensity: int, surface: str) -> str:
    if OUTBURST_RE.search(context) or (emotion in ("愤怒", "恐惧", "悲伤") and intensity >= 4 and not SUPPRESS_RE.search(context)):
        return "爆发"
    if SUPPRESS_RE.search(context) or surface or (emotion in ("悲伤", "恐惧", "羞耻/尴尬", "焦虑/紧张") and intensity <= 2):
        return "压抑"
    if emotion in ("愤怒", "恐惧", "悲伤") and intensity >= 3:
        return "压抑"
    return "平静"


# ---------------------------------------------------------------------------
# 自动抽取
# ---------------------------------------------------------------------------
def _all_name_map(characters: Sequence[Dict[str, Any]]) -> Tuple[Dict[str, str], Dict[str, Dict[str, Any]]]:
    by_name: Dict[str, str] = {}
    by_id: Dict[str, Dict[str, Any]] = {}
    for c in characters:
        cid = c.get("id") or ""
        if not cid:
            continue
        by_id[cid] = c
        names = [c.get("name", "")] + list(c.get("aliases") or [])
        for n in names:
            n = str(n or "").strip()
            if len(n) >= 2 and n not in by_name:
                by_name[n] = cid
    return by_name, by_id


def _find_partner(para: str, qstart: int, qend: int, speaker_cid: str,
                  all_names: Sequence[Tuple[str, str]]) -> Tuple[str, str, str]:
    """返回 (partner_id, partner_name, relation_basis)。只取段内最近的非说话人姓名。"""
    best = None
    for name, cid in all_names:
        if cid == speaker_cid or len(name) < 2:
            continue
        for m in re.finditer(re.escape(name), para):
            if qstart <= m.start() < qend:
                continue
            dist = qstart - m.end() if m.end() <= qstart else (m.start() - qend if m.start() >= qend else 0)
            if best is None or dist < best[0]:
                best = (dist, cid, name)
    if best and best[0] <= 100:
        return best[1], best[2], "同段姓名邻近"
    return "", "", "原文未提及"


def _extract_auto_scenes(
    chapters: Sequence[Dict[str, Any]],
    characters: Sequence[Dict[str, Any]],
    selected_ids: Sequence[str],
    max_per_char: Dict[str, int],
    max_quotes_per_char: int = 5000,
) -> Dict[str, List[Dict[str, Any]]]:
    by_id = {c["id"]: c for c in characters}
    selected = set(selected_ids)
    name_aliases: Dict[str, List[str]] = {
        c["id"]: list(dict.fromkeys([c.get("name", "")] + list(c.get("aliases") or [])))
        for c in characters if c["id"] in selected
    }
    all_names: List[Tuple[str, str]] = []
    # 只用 S/A 主角色做对话对象候选，避免 C 级候选噪声（如“主角语气”）被误认成人名
    for c in characters:
        if c.get("tier") not in ("S", "A"):
            continue
        for n in dict.fromkeys([c.get("name", "")] + list(c.get("aliases") or [])):
            if len(n) >= 2:
                all_names.append((n, c["id"]))
    # 长名优先，避免“主角”与“主角阳”互抢
    all_names.sort(key=lambda x: -len(x[0]))

    rel_map: Dict[Tuple[str, str], List[str]] = defaultdict(list)
    for c in characters:
        for r in c.get("relationships") or []:
            oid = r.get("other_id") or ""
            if oid:
                rel_map[(c["id"], oid)].append(str(r.get("type") or ""))

    scenes: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    seen_keys: Dict[str, set] = defaultdict(set)
    quote_count: Counter = Counter()

    # 只给有对白标记的章节建立 present 集合
    for ch in chapters:
        ch_no = ch.get("chapter_no")
        text = ch.get("text") or ""
        if not text or "“" not in text and '"' not in text and "「" not in text:
            continue
        present = []
        for cid in selected:
            c = by_id[cid]
            cm = c.get("chapter_mentions") or {}
            if ch_no in cm or str(ch_no) in cm:
                present.append(cid)
        if not present:
            continue
        paras = [p.strip() for p in re.split(r"\n+", text) if p.strip()]
        # 同章 S/A 角色共现，供无明确对象的场景做“推测对象”回退
        chapter_present = [cid for cid in selected if cid in present]
        for pi, para in enumerate(paras):
            if len(para) > 1200:
                para = para[:1200]
            prev_para = paras[pi - 1] if pi > 0 else ""
            next_para = paras[pi + 1] if pi + 1 < len(paras) else ""
            window_prefix = (prev_para[-140:] + "\n") if prev_para else ""
            window = window_prefix + para + ("\n" + next_para[:140] if next_para else "")
            for m in ca.QUOTE_RE.finditer(para):
                qstart, qend = m.start(), m.end()
                quote = (m.group(1) or "").strip()
                if len(quote) < 2 or len(quote) > 120:
                    continue
                if len(quote) <= 3 and not re.search(r"[。！？!?…]", quote):
                    continue
                speaker = ca._explicit_speaker(para, qstart, qend, present, name_aliases)
                # 修正复用函数的“冒号前取最左姓名”盲点：若冒号前是“盯着/看着/对+姓名”，该姓名是宾语不是说话人
                if speaker:
                    seg = para[max(0, qstart - 40):qstart].rstrip().rstrip("：:").rstrip()
                    obj_names = sorted(name_aliases.get(speaker, []), key=len, reverse=True)
                    if obj_names and re.search(r"(?:盯着|看着|望着|看向|望向|冲着|对着|朝着|指着|对着|拉住|扶住|抓住|对|向|朝|跟|给|冲|问|叫|喊|拉|扶|拍|打|推|抱|搂|递|塞|指|瞥|瞪)(?:" + "|".join(re.escape(x) for x in obj_names) + r")$", seg):
                        speaker = None
                if not speaker:
                    # 宽松回退：引号前 24 字内最近的非宾语姓名
                    before = para[max(0, qstart - 32):qstart]
                    best = None
                    for cid in present:
                        for n in name_aliases[cid]:
                            p = before.rfind(n)
                            if p < 0:
                                continue
                            prior = before[max(0, p - 3):p]
                            # “向主角倾诉/盯着主角：”里姓名是宾语，不是说话人
                            if re.search(r"(?:[对向朝跟给冲]|盯着|看着|望着|看向|望向|冲着|对着|朝着|问|叫|喊|拉|扶|拍|打|推|抱|搂|扶住|抓住|递|塞|指|瞥|瞪)$", prior):
                                continue
                            tail = before[p + len(n):].lstrip("，, ")
                            speech_ok = bool(re.match(r"(?:说|道|问|笑|喊|叫|答|解释|叹|骂|开口|沉声|轻声|低声|淡淡|冷声|点头|摇头|抬头|转头|看着|望着|走向|走到|走过去|站在|坐)", tail)) or bool(re.search(r"[：:]$", tail))
                            if not speech_ok:
                                continue
                            if len(tail) > 14 and re.search(r"[。！？；]", tail):
                                continue
                            score = p + (8 if re.match(r"(?:说|道|问|笑|喊|叫|答|解释|叹|骂)", tail) else 0)
                            if best is None or score > best[0]:
                                best = (score, cid)
                    speaker = best[1] if best else None
                if not speaker:
                    continue
                quote_count[speaker] += 1
                if quote_count[speaker] > max_quotes_per_char:
                    continue
                context = para[max(0, qstart - 70): min(len(para), qend + 70)]
                # 场景与情绪
                scene_type = _match_label(SCENE_RULES, context + " " + quote, "日常/闲聊")
                wq, wqe = len(window_prefix) + qstart, len(window_prefix) + qend
                partners = _find_partner(window, wq, wqe, speaker, all_names)
                pid, pname, pbasis = partners
                inferred_partner = False
                # 回退：同章 S/A 共现最多者（推测，不是原文同段明示）
                if not pid:
                    owner_co: Dict[str, int] = {}
                    speaker_char = by_id.get(speaker) or {}
                    for r in speaker_char.get("relationships") or []:
                        oid = r.get("other_id") or ""
                        if oid in chapter_present and oid != speaker:
                            owner_co[oid] = max(owner_co.get(oid, 0), int(r.get("co_sentences") or 0))
                    if owner_co:
                        pid = max(owner_co, key=lambda k: owner_co[k])
                        pname = (by_id.get(pid) or {}).get("name", "")
                        pbasis = "同章共现最多（推测，原文未指名对象）"
                        inferred_partner = True
                if pid:
                    rels = rel_map.get((speaker, pid), [])
                    partner_role = _relation_role(rels[0]) if rels else "亲密/平级"
                    if inferred_partner:
                        relation_basis = f"{pbasis}；关系：{'、'.join(rels[:2]) if rels else '无关系边，按默认平级（推测）'}"
                    else:
                        relation_basis = "、".join(rels[:2]) if rels else "无人工关系边（自动按默认平级，推测）"
                else:
                    partner_role = "未识别"
                    relation_basis = "原文未提及"
                # 情绪
                emo_hits = _match_all(EMOTION_RULES, context + " " + quote)
                if not emo_hits:
                    emotion = "平静"
                    intensity = 1
                else:
                    # 强情绪优先
                    priority = ["愤怒", "悲伤", "恐惧", "羞耻/尴尬", "焦虑/紧张", "喜悦", "轻蔑"]
                    emo_hits.sort(key=lambda x: priority.index(x) if x in priority else 99)
                    emotion = emo_hits[0]
                    intensity = min(5, 2 + len(emo_hits) + (1 if "！" in quote else 0))
                surface_emotion = "伪装/克制" if SUPPRESS_RE.search(context) else "原文未提及"
                bucket = _bucket_from(emotion, context, intensity, surface_emotion if surface_emotion != "原文未提及" else "")
                audience = "公开" if re.search(r"众人|大家|所有人|当场|会议|宴会|当着|围观|记者|人群", context) else "私下"
                speed_volume = _match_label(SPEED_VOLUME_RULES, context, "常规（原文未明示语速音量）")
                q_marks = quote.count("？") + quote.count("?")
                e_marks = quote.count("！") + quote.count("!")
                ellipsis = quote.count("…")
                addresses = list(dict.fromkeys(ADDRESS_RE.findall(quote)))[:3]
                tone_words = list(dict.fromkeys(TONE_WORDS_RE.findall(quote)))[:4]
                face_cues = _cues(FACE_CUES_RE, context)
                body_cues = _cues(BODY_CUES_RE, context)
                if not face_cues:
                    face_cues = ["原文未提及"]
                if not body_cues:
                    body_cues = ["原文未提及"]
                # 行为选择：按句式和动作线索
                if re.search(r"滚|闭嘴|跪下|出去|走开|别动|站住|给我", quote):
                    behavior = "命令/驱逐"
                elif re.search(r"为什么|怎么|难道|凭什么|是不是|什么|谁", quote) and (q_marks or "？" in quote):
                    behavior = "追问/试探"
                elif re.search(r"对不起|抱歉|求|拜托|帮我|饶命|原谅", quote):
                    behavior = "道歉/求助"
                elif re.search(r"别怕|放心|没事|我来|交给我|保护", quote):
                    behavior = "安抚/承担"
                elif re.search(r"好|行|可以|知道了|明白|嗯", quote) and len(quote) <= 10:
                    behavior = "简短应下/回避"
                elif "……" in quote or quote.endswith("。"):
                    behavior = "陈述/保留"
                else:
                    behavior = "原文未提及"
                contrast = ""
                if surface_emotion != "原文未提及":
                    contrast = f"表面{surface_emotion}，真实情绪线索为{emotion}（推测）"
                key = (bucket, partner_role if partner_role != "未识别" else "未识别", scene_type, emotion, pname)
                if key in seen_keys[speaker]:
                    continue
                seen_keys[speaker].add(key)
                sid = f"sp{len(scenes[speaker]) + 1:03d}"
                scene = {
                    "id": sid,
                    "scene_id": sid,
                    "character_ref": speaker,
                    "character": by_id[speaker].get("name", ""),
                    "source": "auto",
                    "chapter": ch_no,
                    "chapter_title": ch.get("title") or "",
                    "scene_type": scene_type,
                    "emotion": {
                        "true": f"{emotion}（推测）",
                        "surface": surface_emotion,
                        "intensity": intensity,
                        "bucket": bucket,
                    },
                    "partner_ref": pid,
                    "partner_name": pname or "原文未提及",
                    "partner_role": partner_role,
                    "partner_inferred": inferred_partner,
                    "relation_basis": relation_basis,
                    "audience": audience,
                    "context": _trim(context, 110),
                    "tone": {
                        "speed_volume": speed_volume,
                        "avg_len": len(re.sub(r"\s+", "", quote)),
                        "question_count": q_marks,
                        "exclamation_count": e_marks,
                        "ellipsis_count": ellipsis,
                        "address_terms": addresses,
                        "tone_words": tone_words,
                        "subtext": "原文未提及（需人工卡确认）",
                    },
                    "face": {"cues": face_cues, "micro_leak": "原文未提及"},
                    "body": {"cues": body_cues, "posture": "原文未提及", "hands": "原文未提及"},
                    "behavior_choice": behavior,
                    "contrast": contrast,
                    "quote": _trim(quote, 70),
                    "evidence": _trim(f"{quote} ｜ {context}", 110),
                    "confidence": "原文线索（自动抽取，待人工确认）",
                }
                scenes[speaker].append(scene)

    # 每个角色限流并保证 3×3 尽量均衡：每桶/角色组合先取 1 条，再补
    out: Dict[str, List[Dict[str, Any]]] = {}
    for cid in selected_ids:
        c = by_id[cid]
        tier = c.get("tier") or "B"
        cap = max_per_char.get(tier, 3)
        arr = scenes.get(cid, [])
        # 排序按章节，优先覆盖未出现的格子
        arr.sort(key=lambda x: (x.get("chapter") or 0, x["id"]))
        chosen: List[Dict[str, Any]] = []
        used_ids = set()
        covered_cells = set()
        for s in arr:
            cell = (s["emotion"]["bucket"], s["partner_role"])
            if cell not in covered_cells and cell[1] != "未识别" and len(chosen) < cap:
                chosen.append(s)
                used_ids.add(s["id"])
                covered_cells.add(cell)
        rest = [s for s in arr if s["id"] not in used_ids]
        need = max(0, cap - len(chosen))
        if need and rest:
            # 按章节分位均匀补齐，避免只取前几章
            step = max(1, len(rest) // need)
            picks = [rest[min(len(rest) - 1, i * step)] for i in range(need)]
            chosen.extend(picks)
        chosen.sort(key=lambda x: (x.get("chapter") or 0, x["id"]))
        for i, s in enumerate(chosen, 1):
            s["id"] = f"sp{i:03d}"
            s["scene_id"] = s["id"]
        out[cid] = chosen
    return out


def _baseline_for(c: Dict[str, Any], scenes: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    voice = c.get("voice") or {}
    face_counter: Counter = Counter()
    body_counter: Counter = Counter()
    behavior_counter: Counter = Counter()
    for s in scenes:
        for x in s.get("face", {}).get("cues", []):
            if x != "原文未提及":
                face_counter[x] += 1
        for x in s.get("body", {}).get("cues", []):
            if x != "原文未提及":
                body_counter[x] += 1
        if s.get("behavior_choice") and s["behavior_choice"] != "原文未提及":
            behavior_counter[s["behavior_choice"]] += 1
    return {
        "status": "自动线索（原文统计，非人工确认）",
        "tone": {
            "avg_len": voice.get("avg_len", "原文未提及"),
            "question_ratio": voice.get("question_ratio", "原文未提及"),
            "exclamation_ratio": voice.get("exclamation_ratio", "原文未提及"),
            "explicit_ratio": voice.get("explicit_ratio", "原文未提及"),
            "address_terms": (voice.get("address_terms") or [])[:8],
            "sample_lines": (voice.get("samples") or [])[:3],
            "tics": "原文未提及（需人工卡确认）",
        },
        "face": {"default_cues": [k for k, _ in face_counter.most_common(5)] or ["原文未提及"]},
        "body": {"default_cues": [k for k, _ in body_counter.most_common(5)] or ["原文未提及"]},
        "behavior_defaults": [k for k, _ in behavior_counter.most_common(4)] or ["原文未提及"],
        "forbidden_phrases": [],
        "ooc_boundaries": [],
    }


# ---------------------------------------------------------------------------
# 人工卡载入与合并
# ---------------------------------------------------------------------------
def _load_manual_cards(cards_arg: str, out_dir: Path, template_dir: Path) -> Tuple[List[Dict[str, Any]], List[str]]:
    cards: List[Dict[str, Any]] = []
    errors: List[str] = []
    paths: List[Path] = []
    if cards_arg:
        p = Path(cards_arg)
        if p.is_file():
            paths = [p]
        elif p.is_dir():
            paths = sorted(p.glob("*.json"))
    else:
        for d in (out_dir / "cards", template_dir / "cards", Path.cwd() / "cards"):
            if d.is_dir():
                paths.extend(sorted(d.glob("*.json")))
    seen = set()
    for p in paths:
        if p.name == "performance-card.template.json" or p.name.startswith("_") or p.resolve() in seen:
            continue
        seen.add(p.resolve())
        try:
            obj = _load_json(p)
        except Exception as e:  # noqa: BLE001
            errors.append(f"{p.name}: JSON 解析失败：{e}")
            continue
        if isinstance(obj, dict) and isinstance(obj.get("characters"), list):
            cards.append({"file": p.name, "path": str(p), "data": obj})
        elif isinstance(obj, dict) and obj.get("name"):
            cards.append({"file": p.name, "path": str(p), "data": {"title": obj.get("name"), "characters": [obj]}})
        else:
            errors.append(f"{p.name}: 缺少 characters 列表或 name 字段")
    return cards, errors


def _empty_manual_card(name: str, voice: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    return {
        "title": f"{name}·场景表现卡",
        "characters": [{
            "name": name,
            "aliases": [],
            "baseline": {
                "tone": {"default": "", "speed_volume": "", "syntax": "", "address_terms": [], "tics": []},
                "face": {"default_cues": []},
                "body": {"default_cues": [], "signature_actions": []},
                "behavior_defaults": [],
                "forbidden_phrases": [],
                "ooc_boundaries": [],
                "voice_manual": voice or None,
            },
            "scenes": [],
            "contrasts": [],
            "ooc_boundaries": [],
        }],
    }


def _manual_scene_entry(s: Dict[str, Any], character_name: str, prefix: str, idx: int) -> Dict[str, Any]:
    sid = str(s.get("scene_id") or s.get("id") or f"{prefix}{idx:03d}")
    emo = s.get("emotion") or {}
    if isinstance(emo, str):
        emo = {"true": emo}
    true_emo = str(emo.get("true") or emo.get("emotion") or "原文未提及")
    bucket = str(emo.get("bucket") or "")
    if bucket not in BUCKETS:
        bucket = _bucket_from(true_emo, str(s.get("context") or ""), int(emo.get("intensity") or 2), str(emo.get("surface") or ""))
    return {
        "id": sid,
        "scene_id": sid,
        "character_ref": str(s.get("character_ref") or ""),
        "character": character_name,
        "source": "manual",
        "chapter": s.get("chapter") or "原文未提及",
        "chapter_title": s.get("chapter_title") or "",
        "scene_type": s.get("scene_type") or "原文未提及",
        "emotion": {
            "true": true_emo,
            "surface": emo.get("surface") or "原文未提及",
            "intensity": int(emo.get("intensity") or 2),
            "bucket": bucket,
        },
        "partner_ref": s.get("partner_ref") or "",
        "partner_name": s.get("partner_name") or "原文未提及",
        "partner_role": _normalize_role(s.get("partner_role") or "亲密/平级"),
        "relation_basis": s.get("relation_basis") or "人工确认",
        "audience": s.get("audience") or "未标注",
        "context": s.get("context") or "",
        "tone": s.get("tone") or {},
        "face": s.get("face") or {},
        "body": s.get("body") or {},
        "behavior_choice": s.get("behavior_choice") or "",
        "contrast": s.get("contrast") or "",
        "quote": s.get("quote") or "",
        "evidence": s.get("evidence") or "",
        "confidence": "人工确认",
    }


# ---------------------------------------------------------------------------
# 覆盖度、风险、建议
# ---------------------------------------------------------------------------
def _coverage(scenes: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    counts = {f"{b}×{r}": 0 for b, r in GRID_ORDER}
    unknown_partner = 0
    inferred_partners = 0
    for s in scenes:
        b = (s.get("emotion") or {}).get("bucket") or "平静"
        r = s.get("partner_role") or "未识别"
        if r == "未识别":
            unknown_partner += 1
            continue
        if s.get("partner_inferred"):
            inferred_partners += 1
        key = f"{b}×{r}"
        if key in counts:
            counts[key] += 1
    gaps = [k for k, v in counts.items() if v == 0]
    return {
        "total_scenes": len(scenes),
        "covered_cells": 9 - len(gaps),
        "total_cells": 9,
        "grid": counts,
        "gaps": gaps,
        "unknown_partner_scenes": unknown_partner,
        "inferred_partner_scenes": inferred_partners,
    }


def _character_risks(c: Dict[str, Any], scenes: Sequence[Dict[str, Any]], cov: Dict[str, Any]) -> List[str]:
    risks: List[str] = []
    tier = c.get("tier") or "B"
    if tier in ("S", "A") and not scenes:
        risks.append(f"{tier} 级角色尚无场景表现线索，需人工补卡")
    if tier in ("S", "A") and cov["covered_cells"] < 5:
        risks.append(f"3×3 覆盖仅 {cov['covered_cells']}/9，存在明显空白格")
    if scenes and all(s.get("source") == "auto" for s in scenes):
        risks.append("仅有自动线索，尚无人工确认卡（真实情绪/潜台词/OOC 未定）")
    if any((s.get("tone") or {}).get("subtext", "").startswith("原文未提及") for s in scenes):
        risks.append("潜台词字段待人工补全")
    if any(len((s.get("face") or {}).get("cues") or []) == 0 for s in scenes):
        risks.append("部分场景缺少表情/身体线索")
    return risks


def _suggestions(summary: Dict[str, Any], char_rows: Sequence[Dict[str, Any]]) -> List[str]:
    out: List[str] = []
    if summary.get("cards_valid", 0) == 0:
        out.append("尚无有效人工卡：先为 S 级角色各写 1 张 8–12 场卡，A 级 4–6 场，B/C 只写 baseline。")
    low = [c["name"] for c in char_rows if c.get("tier") in ("S", "A") and c["coverage"]["covered_cells"] < 5]
    if low:
        out.append(f"{len(low)} 个 S/A 角色 3×3 覆盖不足 5 格（如 {'、'.join(low[:5])}），优先补齐「爆发×上级/权威」「压抑×敌对/陌生」等空白格。")
    no_partner = sum(c["coverage"]["unknown_partner_scenes"] for c in char_rows)
    if no_partner:
        out.append(f"有 {no_partner} 条场景未识别对话对象：补写时把“对谁/在谁面前”写清，或人工卡补 partner_name。")
    out.append("每个场景至少固定四件事：对象是谁、公开还是私下、表面情绪与真实情绪、说完后的第一个身体动作。")
    out.append("为 S 级角色各写 3 条 OOC 禁区（绝不会说的话/不会做的动作）与 3 条破防触发条件，防止写作时人物漂移。")
    out.append("写作前用 `performance query` 取模板，写后用 `performance check` 扫声线趋同、表情套路与禁用句。")
    return out


# ---------------------------------------------------------------------------
# 合并与审查
# ---------------------------------------------------------------------------
def _merge_manual(
    auto_chars: List[Dict[str, Any]],
    cards: Sequence[Dict[str, Any]],
    all_chars: Sequence[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], List[str], int]:
    by_id = {c["id"]: c for c in auto_chars}
    lookup: Dict[str, str] = {}
    for c in all_chars:
        for n in dict.fromkeys([c.get("name", "")] + list(c.get("aliases") or [])):
            if n:
                lookup.setdefault(n, c["id"])
    errors: List[str] = []
    valid = 0
    ext_seq = 0
    for card in cards:
        data = card["data"]
        fname = card["file"]
        clist = data.get("characters")
        if not isinstance(clist, list) or not clist:
            errors.append(f"{fname}: characters 为空")
            continue
        for entry in clist:
            if not isinstance(entry, dict) or not entry.get("name"):
                errors.append(f"{fname}: 角色条目缺少 name")
                continue
            name = str(entry["name"]).strip()
            cid = lookup.get(name)
            if not cid:
                # 尝试别名
                for al in entry.get("aliases") or []:
                    if al in lookup:
                        cid = lookup[al]
                        break
            if not cid:
                ext_seq += 1
                cid = f"px{ext_seq:03d}"
                new_c = {
                    "id": cid, "name": name, "aliases": list(entry.get("aliases") or []),
                    "tier": "A", "voice": {},
                }
                by_id[cid] = {
                    "id": cid, "name": name, "aliases": list(entry.get("aliases") or []),
                    "tier": "A", "source": "manual",
                    "baseline": _baseline_for(new_c, []),
                    "scenes": [], "coverage": _coverage([]),
                    "contrasts": [], "ooc_boundaries": [], "risks": [], "manual": True,
                }
                lookup[name] = cid
            target = by_id[cid]
            target["manual"] = True
            # baseline 合并
            bl_in = entry.get("baseline") or {}
            bl = target["baseline"]
            if isinstance(bl_in, dict):
                for key in ("tone", "face", "body"):
                    if isinstance(bl_in.get(key), dict):
                        for k, v in bl_in[key].items():
                            if v not in (None, "", [], {}):
                                bl[key][k] = v
                for key in ("forbidden_phrases", "ooc_boundaries", "behavior_defaults"):
                    if isinstance(bl_in.get(key), list) and bl_in[key]:
                        bl[key] = list(dict.fromkeys(list(bl.get(key) or []) + [str(x) for x in bl_in[key]]))
                if bl_in.get("voice"):
                    bl["tone"]["voice_manual"] = bl_in["voice"]
                bl["status"] = "人工确认"
            # 手工 scenes 覆盖同名 scene_id，其余追加
            manual_scenes = entry.get("scenes") or []
            existing = {s.get("scene_id"): i for i, s in enumerate(target["scenes"])}
            for idx, ms in enumerate(manual_scenes, 1):
                if not isinstance(ms, dict):
                    continue
                new_s = _manual_scene_entry(ms, target["name"], f"m{idx:02d}_", idx)
                new_s["character_ref"] = cid
                sid = new_s["scene_id"]
                if sid in existing:
                    target["scenes"][existing[sid]] = new_s
                else:
                    target["scenes"].append(new_s)
                    existing[sid] = len(target["scenes"]) - 1
            if isinstance(entry.get("contrasts"), list) and entry["contrasts"]:
                target["contrasts"] = list(dict.fromkeys(list(target.get("contrasts") or []) + [str(x) for x in entry["contrasts"]]))
            if isinstance(entry.get("ooc_boundaries"), list) and entry["ooc_boundaries"]:
                target["ooc_boundaries"] = list(dict.fromkeys(list(target.get("ooc_boundaries") or []) + [str(x) for x in entry["ooc_boundaries"]]))
            if isinstance(entry.get("suggestions"), list) and entry["suggestions"]:
                target.setdefault("suggestions", [])
                target["suggestions"] = list(dict.fromkeys(list(target.get("suggestions") or []) + [str(x) for x in entry["suggestions"]]))
        valid += 1
    return list(by_id.values()), errors, valid


# ---------------------------------------------------------------------------
# 渲染
# ---------------------------------------------------------------------------
def _render_md(pm: Dict[str, Any]) -> str:
    s = pm["summary"]
    L = ["# 角色场景表现矩阵", "",
         f"- 版本：v{VERSION} ｜ 生成时间：{pm['meta']['generated_at']}",
         f"- 覆盖：{s['characters_analyzed']} 角色 ｜ 自动场景 {s['auto_scenes']} ｜ 人工场景 {s['manual_scenes']} ｜ 有效人工卡 {s['cards_valid']} ｜ 坏卡 {s['cards_invalid']}",
         f"- 说明：{DISCLAIMER}", ""]
    if pm.get("manual_errors"):
        L += ["## 人工卡错误", ""] + [f"- {e}" for e in pm["manual_errors"]] + [""]
    for c in pm["characters"]:
        if c.get("tier") not in ("S", "A") and not c.get("manual"):
            continue
        bl = c["baseline"]
        L += [f"## {c['name']}（{c['id']} / {c.get('tier', '?')} 级）", "",
              f"- 状态：{'人工卡已确认' if c.get('manual') else '仅自动线索'} ｜ 3×3 覆盖：{c['coverage']['covered_cells']}/9",
              f"- 默认声线：句长 {bl['tone'].get('avg_len', '原文未提及')}，问句比例 {bl['tone'].get('question_ratio', '原文未提及')}，感叹比例 {bl['tone'].get('exclamation_ratio', '原文未提及')}",
              f"- 默认表情：{'、'.join(bl['face'].get('default_cues') or ['原文未提及'])}",
              f"- 默认身体：{'、'.join(bl['body'].get('default_cues') or ['原文未提及'])}",
              f"- 禁忌 / 禁用句：{'；'.join(bl.get('forbidden_phrases') or []) or '原文未提及'}",
              f"- OOC 禁区：{'；'.join(c.get('ooc_boundaries') or bl.get('ooc_boundaries') or []) or '原文未提及'}", ""]
        if c["scenes"]:
            L += ["| 场次 | 章 | 场景 | 情绪（真实/表面/强度） | 对象/关系 | 公开 | 语气线索 | 表情 | 身体 | 行为 | 证据 | 置信 |",
                  "|---|---|---|---|---|---|---|---|---|---|---|---|"]
            for sc in c["scenes"]:
                emo = sc.get("emotion") or {}
                tone = sc.get("tone") or {}
                L.append("| {id} | {ch} | {st} | {tr} / {su} / {it} | {pn}（{pr}） | {au} | {sv}；句长{ln} | {fc} | {bc} | {bh} | {q} | {cf} |".format(
                    id=sc["scene_id"], ch=sc.get("chapter"), st=sc.get("scene_type"),
                    tr=emo.get("true"), su=emo.get("surface"), it=emo.get("intensity"),
                    pn=sc.get("partner_name"), pr=sc.get("partner_role"), au=sc.get("audience"),
                    sv=tone.get("speed_volume", "原文未提及"), ln=tone.get("avg_len", "-"),
                    fc="、".join((sc.get("face") or {}).get("cues") or ["原文未提及"]),
                    bc="、".join((sc.get("body") or {}).get("cues") or ["原文未提及"]),
                    bh=sc.get("behavior_choice", "原文未提及"),
                    q=str(sc.get("quote", "")).replace("|", "｜"), cf=sc.get("confidence", "")
                ))
            L.append("")
        else:
            L += ["- 暂无场景表现线索（原文未提及，或用人工卡补充）。", ""]
    L += ["## 汇总缺口", ""] + [f"- {g}" for g in pm.get("gaps", [])] + [""]
    L += ["## 补充建议", ""] + [f"- {x}" for x in pm.get("suggestions", [])] + [""]
    return "\n".join(L)


def _render_html(pm: Dict[str, Any]) -> str:
    data_json = json.dumps(pm, ensure_ascii=False).replace("</", "<\\/")
    s = pm["summary"]
    rows = []
    for c in pm["characters"]:
        if c.get("tier") not in ("S", "A") and not c.get("manual"):
            continue
        rows.append(f'<button class="chip" data-cid="{html_lib.escape(c["id"])}">{html_lib.escape(c["name"])} <small>{html_lib.escape(str(c.get("tier", "")))}</small></button>')
    return """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>角色场景表现矩阵 · {title}</title>
<style>
:root{{--bg:#f5f1e8;--card:#fffdf8;--ink:#25211c;--muted:#756b5d;--line:#e4dccd;--accent:#9a3b2e;--accent2:#2e6b5e;--gold:#b07d2b}}
*{{box-sizing:border-box}} body{{margin:0;background:var(--bg);color:var(--ink);font:15px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI","Microsoft YaHei",sans-serif}}
header{{background:linear-gradient(135deg,#2b1f1a,#5a3127 60%,#7c4a2c);color:#fff8ea;padding:26px 28px}}
header h1{{margin:0 0 6px;font-size:26px;letter-spacing:1px}} header p{{margin:0;opacity:.85;font-size:13px}}
nav{{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px}} nav a{{color:#ffe9c9;text-decoration:none;border:1px solid rgba(255,255,255,.35);padding:3px 10px;border-radius:99px;font-size:12px}}
.wrap{{max-width:1180px;margin:0 auto;padding:20px}}
.stats{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-bottom:18px}}
.stat{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 14px}}
.stat b{{display:block;font-size:22px;color:var(--accent)}} .stat span{{color:var(--muted);font-size:12px}}
.chips{{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0 16px}}
.chip{{cursor:pointer;border:1px solid var(--line);background:var(--card);border-radius:99px;padding:6px 14px;font-size:14px;color:var(--ink)}}
.chip.active{{background:var(--accent);color:#fff;border-color:var(--accent)}}
.chip small{{opacity:.7;margin-left:4px}}
.panel{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px;margin-bottom:16px}}
.cname{{font-size:22px;margin:0 0 4px}} .badge{{display:inline-block;font-size:12px;border-radius:99px;padding:1px 9px;margin-right:6px;background:#efe6d5;color:#5a4a36}}
.badge.manual{{background:#dcefe7;color:#1d5a4a}} .badge.auto{{background:#f7e8d4;color:#8a521a}}
.grid{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin:12px 0}}
.cell{{border:1px solid var(--line);border-radius:10px;padding:8px;min-height:58px;font-size:12px}}
.cell.empty{{background:#faf5ec;color:#a89a86;border-style:dashed}} .cell b{{display:block;font-size:11px;color:var(--muted);margin-bottom:4px}}
.cell .hit{{display:inline-block;background:#f2e3cf;color:#6c3f16;border-radius:6px;padding:1px 6px;margin:2px 3px 0 0}}
.bl{{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:10px}}
.bl div{{background:#faf6ee;border:1px solid var(--line);border-radius:10px;padding:10px}}
.bl h4{{margin:0 0 4px;font-size:13px;color:var(--accent2)}} .bl p{{margin:0;font-size:13px;color:#463f36}}
.scene{{border:1px solid var(--line);border-radius:12px;padding:12px;margin:10px 0;background:#fffefa}}
.scene h4{{margin:0 0 6px;font-size:14px}} .scene .tag{{display:inline-block;background:#eef3ef;color:#285747;border-radius:6px;padding:1px 7px;font-size:11px;margin:0 4px 4px 0}}
.scene table{{width:100%;border-collapse:collapse;font-size:13px}} .scene td{{border-top:1px dashed var(--line);padding:5px 4px;vertical-align:top}}
.scene td:first-child{{width:86px;color:var(--muted);white-space:nowrap}}
.quote{{background:#faf4e8;border-left:3px solid var(--gold);padding:6px 10px;border-radius:0 8px 8px 0;margin:6px 0;font-size:13px}}
.gaps li{{margin-bottom:6px}} .note{{font-size:12px;color:var(--muted)}}
details summary{{cursor:pointer;font-weight:600;color:var(--accent)}}
@media(max-width:640px){{.grid{{grid-template-columns:1fr}} header{{padding:18px}}}}
</style></head><body>
<header>
  <h1>🎭 角色场景表现矩阵</h1>
  <p>{title} ｜ v{VERSION} ｜ 生成于 {gen}</p>
  <nav>
    <a href="../index.html">🏠 项目总入口</a>
    <a href="characters-map.html">👥 角色图谱</a>
    <a href="../world/world-map.html">🗺️ 世界地图</a>
    <a href="../systems/system-map.html">⚙️ 世界观系统</a>
    <a href="../martial/martial-map.html">🥋 武学体系</a>
    <a href="performance-map.html">🎭 场景表现矩阵</a>
  </nav>
</header>
<div class="wrap">
  <div class="stats">
    <div class="stat"><b>{n_char}</b><span>角色档案</span></div>
    <div class="stat"><b>{n_auto}</b><span>自动场景线索</span></div>
    <div class="stat"><b>{n_man}</b><span>人工确认场景</span></div>
    <div class="stat"><b>{n_card}</b><span>有效人工卡</span></div>
    <div class="stat"><b>{n_low}</b><span>S/A 覆盖不足 5 格</span></div>
  </div>
  <p class="note">{disclaimer}</p>
  <div class="chips" id="chips">{chips}</div>
  <div id="detail"></div>
  <div class="panel"><h3>🧭 汇总缺口</h3><ul class="gaps">{gaps}</ul></div>
  <div class="panel"><h3>💡 补充建议</h3><ul>{suggestions}</ul></div>
  <div class="panel"><details><summary>查看人工卡模板与字段说明</summary>
    <p class="note">在 deep-dive/characters/cards/ 下新建 &lt;角色名&gt;.json，复制 performance-card.template.json；也可用 performance-prompt.md 让 AI 按原文先起草再人工核对。真实情绪、潜台词、表里反差、破防阈值与 OOC 禁区必须由人工卡确认。</p>
  </details></div>
</div>
<script>
const PM = {data_json};
const ORDER = [["平静","亲密/平级"],["平静","上级/权威"],["平静","敌对/陌生"],["压抑","亲密/平级"],["压抑","上级/权威"],["压抑","敌对/陌生"],["爆发","亲密/平级"],["爆发","上级/权威"],["爆发","敌对/陌生"]];
const esc = s => String(s ?? "原文未提及").replace(/[&<>"]/g, c => ({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}}[c]));
let current = (PM.characters.find(c => c.tier === "S") || PM.characters[0] || {{}}).id;
function render(){{
  const c = PM.characters.find(x => x.id === current); if(!c) return;
  const bl = c.baseline || {{}};
  const cov = c.coverage || {{grid:{{}}, gaps:[]}};
  let grid = "";
  ORDER.forEach(([b,r]) => {{
    const k = b + "×" + r, hits = (c.scenes || []).filter(s => (s.emotion||{{}}).bucket === b && s.partner_role === r);
    grid += `<div class="cell ${{hits.length ? "" : "empty"}}"><b>${{k}}（${{hits.length}}）</b>` + (hits.length ? hits.map(s => `<span class="hit">${{esc(s.scene_id)}} · ${{esc(s.scene_type)}}</span>`).join("") : `空白格 · 待补（原文未提及）`) + `</div>`;
  }});
  const scenes = (c.scenes || []).map(s => {{
    const e = s.emotion || {{}}, t = s.tone || {{}}, f = s.face || {{}}, b = s.body || {{}};
    return `<div class="scene"><h4>${{esc(s.scene_id)}} · 第${{esc(s.chapter)}}章 · ${{esc(s.scene_type)}} <span class="badge ${{s.source === "manual" ? "manual" : "auto"}}">${{s.source === "manual" ? "人工确认" : "自动线索"}}</span></h4>
      <span class="tag">真实：${{esc(e.true)}}</span><span class="tag">表面：${{esc(e.surface)}}</span><span class="tag">强度：${{esc(e.intensity)}}</span><span class="tag">桶：${{esc(e.bucket)}}</span><span class="tag">对象：${{esc(s.partner_name)}}（${{esc(s.partner_role)}}）</span><span class="tag">${{esc(s.audience)}}</span>
      <div class="quote">“${{esc(s.quote)}}”</div>
      <table>
        <tr><td>语境</td><td>${{esc(s.context)}}</td></tr>
        <tr><td>语气台词</td><td>${{esc(t.speed_volume)}}；句长 ${{esc(t.avg_len)}}；问号 ${{esc(t.question_count)}}；感叹 ${{esc(t.exclamation_count)}}；省略 ${{esc(t.ellipsis_count)}}；称呼：${{esc((t.address_terms||[]).join("、") || "原文未提及")}}；语气词：${{esc((t.tone_words||[]).join("、") || "原文未提及")}}；潜台词：${{esc(t.subtext)}}</td></tr>
        <tr><td>表情</td><td>${{esc((f.cues || ["原文未提及"]).join("、"))}}；微表情泄露：${{esc(f.micro_leak)}}</td></tr>
        <tr><td>身体</td><td>${{esc((b.cues || ["原文未提及"]).join("、"))}}；姿态：${{esc(b.posture)}}；手部：${{esc(b.hands)}}</td></tr>
        <tr><td>行为选择</td><td>${{esc(s.behavior_choice)}}</td></tr>
        <tr><td>表里反差</td><td>${{esc(s.contrast || "原文未提及")}}</td></tr>
        <tr><td>证据</td><td>${{esc(s.evidence)}}（${{esc(s.confidence)}}）</td></tr>
      </table></div>`;
  }}).join("") || `<p class="note">暂无场景表现线索（原文未提及，可用人工卡补充）。</p>`;
  document.getElementById("detail").innerHTML = `<div class="panel">
    <h2 class="cname">${{esc(c.name)}} <span class="badge">${{esc(c.id)}} · ${{esc(c.tier)}} 级</span><span class="badge ${{c.manual ? "manual" : "auto"}}">${{c.manual ? "人工卡已确认" : "自动线索"}}</span></h2>
    <p class="note">别名：${{esc((c.aliases || []).join("、") || "无")}} ｜ 3×3 覆盖：${{cov.covered_cells}}/9 ｜ 缺口：${{esc((cov.gaps || []).join("、") || "无")}}</p>
    <div class="bl">
      <div><h4>默认声线</h4><p>句长 ${{esc((bl.tone||{{}}).avg_len)}} ｜ 问句比 ${{esc((bl.tone||{{}}).question_ratio)}} ｜ 感叹比 ${{esc((bl.tone||{{}}).exclamation_ratio)}}</p><p>称呼：${{esc(((bl.tone||{{}}).address_terms||[]).join("、") || "原文未提及")}}</p><p>口头禅：${{esc((bl.tone||{{}}).tics)}}</p></div>
      <div><h4>默认表情 / 身体</h4><p>表情：${{esc(((bl.face||{{}}).default_cues||["原文未提及"]).join("、"))}}</p><p>身体：${{esc(((bl.body||{{}}).default_cues||["原文未提及"]).join("、"))}}</p><p>默认行为：${{esc((bl.behavior_defaults||["原文未提及"]).join("、"))}}</p></div>
      <div><h4>禁用句 / OOC 禁区</h4><p>禁用句：${{esc(((bl.forbidden_phrases)||[]).join("；") || "原文未提及")}}</p><p>OOC 禁区：${{esc(((c.ooc_boundaries || (bl.ooc_boundaries) || []).join("；") || "原文未提及"))}}</p><p>破防/反差：${{esc((c.contrasts || []).join("；") || "原文未提及")}}</p></div>
    </div>
    <h3 style="margin:16px 0 6px">情绪 × 对象 九宫格</h3>
    <div class="grid">${{grid}}</div>
    <h3 style="margin:14px 0 4px">场景表现（${{(c.scenes||[]).length}} 条）</h3>${{scenes}}
  </div>`;
  document.querySelectorAll(".chip").forEach(b => b.classList.toggle("active", b.dataset.cid === current));
}}
document.querySelectorAll(".chip").forEach(b => b.addEventListener("click", () => {{ current = b.dataset.cid; render(); }}));
render();
</script></body></html>""".format(
        title=html_lib.escape(pm["meta"].get("label") or "未命名"),
        VERSION=VERSION,
        gen=html_lib.escape(pm["meta"]["generated_at"]),
        n_char=s["characters_analyzed"], n_auto=s["auto_scenes"], n_man=s["manual_scenes"],
        n_card=s["cards_valid"], n_low=s["low_coverage"], disclaimer=html_lib.escape(DISCLAIMER),
        chips="".join(rows),
        gaps="".join(f"<li>{html_lib.escape(g)}</li>" for g in pm.get("gaps", [])),
        suggestions="".join(f"<li>{html_lib.escape(x)}</li>" for x in pm.get("suggestions", [])),
        data_json=data_json,
    )


def _render_brief(pm: Dict[str, Any]) -> str:
    L = ["# 角色场景表现速查（写作前查询用）", "",
         f"- 生成时间：{pm['meta']['generated_at']} ｜ v{VERSION}",
         f"- 写法：`python scripts/deep_dive.py performance query --map <.../performance-map.json> --character 角色 --partner 对象 --emotion 情绪 --scene 场景`", ""]
    for c in pm["characters"]:
        if c.get("tier") not in ("S", "A") and not c.get("manual"):
            continue
        bl = c["baseline"]
        L += [f"## {c['name']}（{c['id']}·{c.get('tier','')}）", "",
              f"- 默认声线：句长 {bl['tone'].get('avg_len','原文未提及')}；问句比 {bl['tone'].get('question_ratio','原文未提及')}；感叹比 {bl['tone'].get('exclamation_ratio','原文未提及')}",
              f"- 默认表情：{'、'.join(bl['face'].get('default_cues') or ['原文未提及'])}",
              f"- 默认身体：{'、'.join(bl['body'].get('default_cues') or ['原文未提及'])}",
              f"- 禁用句：{'；'.join(bl.get('forbidden_phrases') or []) or '原文未提及'}",
              f"- OOC 禁区：{'；'.join(c.get('ooc_boundaries') or []) or '原文未提及'}"]
        for sc in c["scenes"][:12]:
            e = sc.get("emotion") or {}
            L.append(f"  - {sc['scene_id']}｜{sc.get('scene_type')}｜{e.get('bucket')}（{e.get('true')} / 表面{e.get('surface')} / 强度{e.get('intensity')}）｜对象 {sc.get('partner_name')}（{sc.get('partner_role')}）｜{sc.get('behavior_choice')}｜{sc.get('quote')}")
        L.append("")
    return "\n".join(L)


def _render_prompt() -> str:
    return """# 角色场景表现卡 · AI 起草提示词

你是小说角色台词与场景表演编辑。请逐字阅读指定章节原文，只提取有文本证据的内容；不要编造原文没有的设定。

对指定角色输出一个 JSON（结构照 performance-card.template.json），包含：
1. `baseline`：默认语速/音量、句式、称呼、口头禅、默认表情、默认身体动作、禁用句、OOC 禁区。
2. `scenes`：按「情绪桶（平静/压抑/爆发）× 对话对象（亲密/平级、上级/权威、敌对/陌生）」列 3×3 九格，S 级至少 8 场，A 级至少 4 场，B/C 只写 baseline。
3. 每个场景必须写：`chapter`、`scene_type`、`emotion.true/surface/intensity`、`partner_name`、`partner_role`、`audience`、`context`、`tone`、`face`、`body`、`behavior_choice`、`contrast`、`quote`（原文引用）、`evidence`。
4. 原文没有证据的字段写「原文未提及」；推断写「推测」并说明依据；你确认过的内容写「人工确认」。不得把推测写成定论。

请优先检查：表里不一（表面平静/内心爆发）、对上级与对敌人的语气差异、破防前后反差、失控后的恢复动作与余波。
"""


def _render_template() -> Dict[str, Any]:
    return {
        "_comment": "复制本文件到 characters/cards/<角色名>.json 后填写。原文没有的写“原文未提及”，推断写“推测”，确认过的写“人工确认”。",
        "title": "角色场景表现卡",
        "characters": [{
            "name": "角色名",
            "aliases": [],
            "baseline": {
                "tone": {
                    "default": "",
                    "speed_volume": "",
                    "syntax": "",
                    "address_terms": [],
                    "tics": [],
                    "voice_manual": {"avg_len": None, "question_ratio": None, "exclamation_ratio": None, "notes": ""}
                },
                "face": {"default_cues": []},
                "body": {"default_cues": [], "signature_actions": []},
                "behavior_defaults": [],
                "forbidden_phrases": [],
                "ooc_boundaries": []
            },
            "scenes": [{
                "scene_id": "m001",
                "chapter": 0,
                "scene_type": "",
                "emotion": {"true": "", "surface": "", "intensity": 3, "bucket": "平静"},
                "partner_name": "",
                "partner_role": "亲密/平级",
                "audience": "私下",
                "context": "",
                "tone": {
                    "speed_volume": "",
                    "avg_len": 0,
                    "question_count": 0,
                    "exclamation_count": 0,
                    "ellipsis_count": 0,
                    "address_terms": [],
                    "tone_words": [],
                    "subtext": ""
                },
                "face": {"cues": [], "micro_leak": ""},
                "body": {"cues": [], "posture": "", "hands": "", "action": ""},
                "behavior_choice": "",
                "contrast": "",
                "quote": "",
                "evidence": ""
            }],
            "contrasts": [],
            "ooc_boundaries": [],
            "suggestions": []
        }],
        "suggestions": []
    }


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def analyze_performance(
    source: str,
    out_dir: Path,
    book_map_path: str = "",
    cards_arg: str = "",
    max_per_tier: Optional[Dict[str, int]] = None,
) -> Dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    chars_path = out_dir / "characters.json"
    if not chars_path.exists():
        for cand in (out_dir / "characters" / "characters.json", out_dir.parent / "characters" / "characters.json"):
            if cand.exists():
                chars_path = cand
                break
    if not chars_path.exists():
        raise FileNotFoundError(f"未找到 {out_dir / 'characters.json'}（也检查了 characters/characters.json），请先运行 `deep_dive.py characters scan`")
    cj = _load_json(chars_path)
    all_chars = cj.get("characters") or []
    files, chapters = bs.load_book([source])
    for i, ch in enumerate(chapters, 1):
        ch["seq_no"] = i

    # 选分析对象：S/A 默认全部（可配置上限），人工卡可补任意角色
    scoped = [c for c in all_chars if c.get("tier") in ("S", "A")]
    if max_per_tier:
        scoped.sort(key=lambda c: ({"S": 0, "A": 1}.get(c.get("tier"), 2), -(c.get("mentions") or 0)))
        scoped = scoped[: sum(max_per_tier.values())]
    selected_ids = [c["id"] for c in scoped]
    max_per_char = {"S": 12, "A": 8, "B": 3, "C": 2}
    auto_scenes = _extract_auto_scenes(chapters, all_chars, selected_ids, max_per_char)

    rows: List[Dict[str, Any]] = []
    for c in scoped:
        scenes = auto_scenes.get(c["id"], [])
        cov = _coverage(scenes)
        rows.append({
            "id": c["id"], "name": c["name"], "aliases": list(c.get("aliases") or []),
            "tier": c.get("tier"), "mentions": c.get("mentions"), "source": "auto",
            "baseline": _baseline_for(c, scenes), "scenes": scenes, "coverage": cov,
            "contrasts": [], "ooc_boundaries": [], "risks": _character_risks(c, scenes, cov),
            "manual": False,
        })
    template_dir = out_dir
    cards, parse_errors = _load_manual_cards(cards_arg, out_dir, template_dir)
    rows, merge_errors, valid_cards = _merge_manual(rows, cards, all_chars)
    # 合并后重算覆盖与风险
    for r in rows:
        r["coverage"] = _coverage(r.get("scenes") or [])
        base_char = next((c for c in all_chars if c["id"] == r["id"]), r)
        r["risks"] = _character_risks(base_char, r.get("scenes") or [], r["coverage"])
    rows.sort(key=lambda r: ({"S": 0, "A": 1, "B": 2, "C": 3}.get(r.get("tier"), 4), -(r.get("mentions") or 0)))

    auto_n = sum(1 for r in rows for s in r["scenes"] if s.get("source") == "auto")
    manual_n = sum(1 for r in rows for s in r["scenes"] if s.get("source") == "manual")
    low_cov = sum(1 for r in rows if r.get("tier") in ("S", "A") and r["coverage"]["covered_cells"] < 5)
    gaps: List[str] = []
    for r in rows:
        if r.get("tier") in ("S", "A"):
            if not r["scenes"]:
                gaps.append(f"{r['name']}：无任何场景表现线索（原文未提及）。")
            else:
                if r["coverage"]["gaps"]:
                    gaps.append(f"{r['name']}：3×3 缺格 {'、'.join(r['coverage']['gaps'])}。")
                if r["coverage"]["unknown_partner_scenes"]:
                    gaps.append(f"{r['name']}：{r['coverage']['unknown_partner_scenes']} 条场景未识别对话对象。")
    summary = {
        "chapters": len(chapters),
        "characters_analyzed": len(rows),
        "auto_scenes": auto_n,
        "manual_scenes": manual_n,
        "cards_valid": valid_cards,
        "cards_invalid": len(parse_errors) + len(merge_errors),
        "low_coverage": low_cov,
    }
    pm = {
        "meta": {
            "tool": TOOL, "version": VERSION, "generated_at": _now_cn(),
            "label": Path(source).stem, "source": str(source),
            "out_dir": str(out_dir), "book_map": book_map_path,
        },
        "disclaimer": DISCLAIMER,
        "summary": summary,
        "manual_errors": parse_errors + merge_errors,
        "characters": rows,
        "gaps": gaps,
        "suggestions": _suggestions(summary, rows),
    }

    # 写主产物
    _write_json(out_dir / "performance-map.json", pm)
    (out_dir / "performance-map.md").write_text(_render_md(pm), encoding="utf-8")
    (out_dir / "performance-map.html").write_text(_render_html(pm), encoding="utf-8")
    (out_dir / "performance-brief.md").write_text(_render_brief(pm), encoding="utf-8")
    _write_json(out_dir / "performance-card.template.json", _render_template())
    (out_dir / "performance-prompt.md").write_text(_render_prompt(), encoding="utf-8")
    cards_dir = out_dir / "cards"
    cards_dir.mkdir(exist_ok=True)
    readme = cards_dir / "_README.txt"
    if not readme.exists():
        readme.write_text("把每个角色的人工卡 JSON 放在此目录（文件名=<角色名>.json），\n"
                          "复制 ../performance-card.template.json，或先按 ../performance-prompt.md 让 AI 起草。\n"
                          "重跑 performance scan 会自动读取本目录的 .json（下划线开头的文件跳过）。\n", encoding="utf-8")

    # 回填 characters.json 的 scene_performance 摘要（不删除原字段）
    by_pm = {r["id"]: r for r in rows}
    changed = False
    for c in all_chars:
        r = by_pm.get(c.get("id"))
        if not r:
            continue
        c["scene_performance"] = {
            "ref": "characters/performance-map.json",
            "html": "characters/performance-map.html",
            "manual_confirmed": bool(r.get("manual")),
            "coverage_cells": r["coverage"]["covered_cells"],
            "scenes": len(r["scenes"]),
            "status": "人工卡已确认" if r.get("manual") else "自动线索（原文统计，待人工确认）",
            "updated_at": pm["meta"]["generated_at"],
        }
        changed = True
    if changed:
        _write_json(chars_path, cj)

    # 人工基线样例：若无 cards，自动写一个草稿模板到 characters/performance-card.template.json（主产物同名）
    return pm


# ---------------------------------------------------------------------------
# CLI 子命令
# ---------------------------------------------------------------------------
def cmd_scan(args: argparse.Namespace) -> int:
    out_arg = Path(args.out)
    out_dir = out_arg
    # 兼容用户直接传 deep-dive 根目录：characters scan 实际把 characters.json 写在 characters/ 子目录
    if out_arg.name != "characters" and not (out_arg / "characters.json").exists() and (out_arg / "characters" / "characters.json").exists():
        out_dir = out_arg / "characters"
    try:
        pm = analyze_performance(
            source=args.source,
            out_dir=out_dir,
            book_map_path=args.book_map or "",
            cards_arg=args.cards or "",
        )
    except Exception as e:  # noqa: BLE001
        print(f"错误：{e}", file=sys.stderr)
        return 1
    s = pm["summary"]
    print(f"[performance] 角色 {s['characters_analyzed']} ｜ 自动场景 {s['auto_scenes']} ｜ 人工场景 {s['manual_scenes']} ｜ 有效卡 {s['cards_valid']} ｜ 坏卡 {s['cards_invalid']}")
    print(f"[performance] 输出：{out_dir / 'performance-map.json'}")
    print(f"[performance] 页面：{out_dir / 'performance-map.html'}")
    if pm.get("manual_errors"):
        for e in pm["manual_errors"]:
            print(f"  人工卡错误：{e}", file=sys.stderr)
    if args.strict and s["cards_valid"] < 1:
        print("[performance] --strict：没有有效人工卡，按空卡处理退出 2", file=sys.stderr)
        return 2
    if args.strict and s["cards_invalid"] > 0:
        print("[performance] --strict：存在坏人工卡，退出 2", file=sys.stderr)
        return 2
    return 0


def cmd_query(args: argparse.Namespace) -> int:
    pm = _load_json(Path(args.map))
    chars = pm.get("characters") or []
    target = None
    for c in chars:
        names = [c.get("name", "")] + list(c.get("aliases") or [])
        if args.character in names or args.character == c.get("id"):
            target = c
            break
    if not target:
        print(f"未找到角色：{args.character}", file=sys.stderr)
        return 1
    bl = target.get("baseline") or {}
    print(f"# {target['name']}（{target['id']}·{target.get('tier','?')}）")
    print(f"- 状态：{'人工卡已确认' if target.get('manual') else '仅自动线索（待人工确认）'}")
    print(f"- 默认声线：句长 {bl.get('tone',{}).get('avg_len','原文未提及')}，问句比 {bl.get('tone',{}).get('question_ratio','原文未提及')}，感叹比 {bl.get('tone',{}).get('exclamation_ratio','原文未提及')}")
    print(f"- 默认表情：{'、'.join(bl.get('face',{}).get('default_cues') or ['原文未提及'])}")
    print(f"- 默认身体：{'、'.join(bl.get('body',{}).get('default_cues') or ['原文未提及'])}")
    print(f"- 禁用句：{'；'.join(bl.get('forbidden_phrases') or []) or '原文未提及'}")
    print(f"- OOC 禁区：{'；'.join(target.get('ooc_boundaries') or []) or '原文未提及'}")
    scenes = target.get("scenes") or []
    if args.emotion:
        scenes = [s for s in scenes if args.emotion in str((s.get("emotion") or {}).get("true", "")) + str((s.get("emotion") or {}).get("bucket", ""))]
    if args.scene:
        scenes = [s for s in scenes if args.scene in str(s.get("scene_type", ""))]
    if args.partner:
        scenes = [s for s in scenes if args.partner in str(s.get("partner_name", "")) or args.partner in str(s.get("partner_role", ""))]
    # 优先人工场景，其次按相关性
    scenes = sorted(scenes, key=lambda s: (0 if s.get("source") == "manual" else 1, s.get("chapter") if isinstance(s.get("chapter"), int) else 9999))[:5]
    if not scenes:
        print("\n未找到匹配场景（原文未提及或需补人工卡）；先用基线声线，并标“推测”。")
        return 0
    for s in scenes:
        e = s.get("emotion") or {}
        t = s.get("tone") or {}
        print(f"\n## {s.get('scene_id')} · {s.get('scene_type')} · 第{s.get('chapter')}章 · {s.get('source')}")
        print(f"- 情绪：真实 {e.get('true')} / 表面 {e.get('surface')} / 强度 {e.get('intensity')} / 桶 {e.get('bucket')}")
        print(f"- 对象：{s.get('partner_name')}（{s.get('partner_role')}，{s.get('audience')}）")
        print(f"- 语气：{t.get('speed_volume','原文未提及')}；句长 {t.get('avg_len')}；称呼 {'、'.join(t.get('address_terms') or []) or '原文未提及'}；潜台词 {t.get('subtext','原文未提及')}")
        print(f"- 表情：{'、'.join((s.get('face') or {}).get('cues') or ['原文未提及'])}；身体：{'、'.join((s.get('body') or {}).get('cues') or ['原文未提及'])}")
        print(f"- 行为：{s.get('behavior_choice')}；反差：{s.get('contrast') or '原文未提及'}")
        print(f"- 原句：{s.get('quote')}")
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    text = ""
    if args.file:
        text = Path(args.file).read_text(encoding="utf-8-sig")
    if args.text:
        text += "\n" + args.text
    if not text.strip():
        print("错误：请用 --text 或 --file 提供待检查文本", file=sys.stderr)
        return 1
    pm = _load_json(Path(args.map))
    issues: List[str] = []
    # 表情套路
    cued = []
    for cue in CLICHE_CUES:
        n = text.count(cue)
        if n:
            cued.append(f"{cue}×{n}")
    if cued:
        issues.append("表情/情绪套路词：" + "；".join(cued))
    body = re.sub(r"\s+", "", text)
    for cue in ("嘴角", "眼神", "眉头", "叹了口气", "点了点头", "摇了摇头"):
        n = body.count(cue)
        if n >= 4:
            issues.append(f"同一表情/动作高频：{cue}×{n}（{len(body)} 字）")
    # 角色声线基线
    chars = pm.get("characters") or []
    target = None
    if args.character:
        for c in chars:
            if args.character in ([c.get("name")] + list(c.get("aliases") or []) + [c.get("id")]):
                target = c
                break
        if not target:
            issues.append(f"未找到角色：{args.character}（无法检查禁用句与 OOC）")
    for c in ([target] if target else chars):
        if not c:
            continue
        bl = c.get("baseline") or {}
        forb = list(bl.get("forbidden_phrases") or []) + list(c.get("ooc_boundaries") or [])
        for p in forb:
            if p and len(p) >= 2 and p in text:
                issues.append(f"{c['name']} 触发禁用句/OOC 禁区：{p}")
        avg = bl.get("tone", {}).get("avg_len")
        quotes = [m.group(1) for m in ca.QUOTE_RE.finditer(text)]
        if quotes and isinstance(avg, (int, float)) and avg > 0:
            q_avg = sum(len(re.sub(r"\s+", "", q)) for q in quotes) / len(quotes)
            if q_avg > avg * 1.8 or q_avg < avg * 0.45:
                issues.append(f"{c['name']} 对白句长 {q_avg:.1f} 与基线 {avg} 偏离较大（可能声线漂移，推测）")
                break  # 全文文本只能做整体检查，命中一次即可
    if not issues:
        print("检查通过：未发现明显表情套路/禁用句/OOC 风险。")
        return 0
    print("发现待复核项：")
    for i, x in enumerate(issues, 1):
        print(f"{i}. {x}")
    print("\n提示：自动检查只给线索，不替代人工通读；请逐条核对是否真的 OOC。")
    return 2 if args.strict else 0


def add_performance_subparser(parser: Any) -> None:
    sp = parser.add_subparsers(dest="perf_cmd", required=True)
    sc = sp.add_parser("scan", help="扫描并生成 performance-map.json/md/html")
    sc.add_argument("--source", required=True, help="小说 txt 或章节目录")
    sc.add_argument("--book-map", default="", help="book-map.json（可选）")
    sc.add_argument("--cards", default="", help="人工卡 JSON 或目录（可选）")
    sc.add_argument("--out", default=".", help="输出目录（默认 characters/）")
    sc.add_argument("--strict", action="store_true", help="要求至少 1 张有效人工卡且 0 坏卡")
    sc.set_defaults(func=cmd_scan)
    q = sp.add_parser("query", help="写作前按角色/对象/场景/情绪查询")
    q.add_argument("--map", required=True, help="performance-map.json")
    q.add_argument("--character", required=True)
    q.add_argument("--partner", default="")
    q.add_argument("--emotion", default="")
    q.add_argument("--scene", default="")
    q.set_defaults(func=cmd_query)
    ck = sp.add_parser("check", help="写作后检查表情套路/禁用句/OOC/声线偏离")
    ck.add_argument("--map", required=True, help="performance-map.json")
    ck.add_argument("--character", default="")
    ck.add_argument("--text", default="")
    ck.add_argument("--file", default="")
    ck.add_argument("--strict", action="store_true")
    ck.set_defaults(func=cmd_check)


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="performance_atlas", description="角色场景表现矩阵（v3.3）")
    sub = ap.add_subparsers(dest="cmd", required=True)
    pp = sub.add_parser("performance", help="角色场景表现矩阵（v3.3）")
    add_performance_subparser(pp)
    args = ap.parse_args(argv)
    return int(args.func(args) or 0)


if __name__ == "__main__":
    sys.exit(main())