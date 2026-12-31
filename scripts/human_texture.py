#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
human_texture.py — 人情味拆解：自识别 + 单书自动添加 + 跨书晋升候选（v1.0 / Skill v3.16）

三层结构：
  L0 通用手法本体：assets/human-texture-taxonomy.json（零专名）
  L1 题材包：称谓 / 时间词 / 场景词（按题材自动选择）
  L2 单书层：_forge/book-profile.json + _forge/book-lexicon.json + feedback.jsonl
             新手法/新场景/新反例/新称谓/新时间词自动追加到 L2（带证据、可回滚）

用法：
  python -X utf8 scripts/human_texture_full.py "<小说txt>" "<项目目录>"
  python -X utf8 scripts/deep_dive.py human-texture scan "<小说txt>" --out "<项目目录>"
  python -X utf8 scripts/human_texture.py scan "<小说txt>" --out "<deep-dive>"
  python -X utf8 scripts/human_texture.py query "<deep-dive>" --technique T2
  python -X utf8 scripts/human_texture.py promote "<deep-dive>" --scope l1 --apply --confirm-l1
  python -X utf8 scripts/human_texture.py rollback --backup "<backup.json>"

边界：
  - 自动层只抽原文线索，不把自动候选当定论；证据只摘短句（≤30 字）。
  - L0 零专名；L1 只放题材通用称谓/时间词；单书专名与候选只进 L2。
  - 无高置信样本时显式标缺口，不补造。
  - 跨书晋升只生成 proposals，不自动写 L0；L1/L0 晋升需显式 --apply + 确认。
"""
from __future__ import annotations

import argparse
import hashlib
import html as html_lib
import json
import math
import re
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import book_scan as bs
import config_loader as cfg
import report_policy as rp

VERSION = "1.0"
SCHEMA = "novel-style-forge/human-texture-map@1"
FIELD_MISSING = "原文未提及"
DISCLAIMER = (
    "人情味自动层基于题材词表、单书词表、原文线索词与上下文触发抽取；"
    "手法/场景/反例均为候选，不是定论。证据只摘原文短句（≤30字）；"
    "无高置信样本时显式标缺口，不补造。新发现先自动进 L2 单书层，跨书复现只生成 L1/L0 提议，"
    "需显式确认才晋升。"
)
SENT_SPLIT_RE = re.compile(r"(?<=[。！？!?…])|\n+")
DIALOGUE_RE = re.compile(r"[“”「」『』\"]")
SKIP_RE = re.compile(r"点击|收藏|推荐票|月票|打赏|求收藏|求推荐|本章完|未完待续|作者的话|http|www\.|QQ群|公众号|网址|更新|请假")
EMOTION_WORDS = ["感动", "难过", "伤心", "开心", "高兴", "愤怒", "生气", "委屈", "心疼", "心酸", "心暖", "害怕", "紧张", "失落", "担心", "关心", "在意", "喜欢", "想念", "舍不得", "放心", "愧疚", "后悔", "尴尬", "温柔", "宠溺", "安心", "疲惫", "孤独", "欣慰"]
TRIGGER_WORDS = EMOTION_WORDS + ["不用", "没事", "不要", "不必", "照顾", "陪", "等", "回来", "回家", "留下", "别走", "谢谢", "对不起", "麻烦", "辛苦", "小心", "保重", "想你", "我来", "有我"]
ACTION_WORDS = ["攥", "捏", "递", "塞", "留", "收", "放", "摸", "擦", "抹", "搓", "扣", "掐", "按", "扶", "抱", "捧", "端", "盛", "添", "倒", "夹", "推", "拉", "拦", "拽", "扯", "拍", "敲", "关", "掩", "点", "吹", "生火", "烧水", "缝", "补", "洗", "收拾", "低头", "转身", "别过脸", "点头", "摇头", "笑", "看", "盯", "望", "叹", "咽", "抿", "咬"]
OBJECT_WORDS = ["碗", "筷", "杯", "茶", "酒", "饭", "菜", "粥", "汤", "药", "伞", "灯", "衣", "袖", "帕", "信", "包袱", "钱袋", "钥匙", "照片", "针线", "鞋", "被", "枕", "门", "窗", "灶", "锅", "柴", "花", "包袱", "伞", "扇", "玉", "珠"]
ADDRESS_SUFFIXES = ("哥", "姐", "叔", "伯", "婶", "姨", "爷", "奶", "兄", "弟", "妹", "嫂", "大夫", "掌柜", "师父", "师傅", "前辈", "道友", "公子", "姑娘", "小姐", "大人", "老爷", "夫人", "娘子")
ADDRESS_RE = re.compile(r"[\u4e00-\u9fff]{1,2}(?:" + "|".join(ADDRESS_SUFFIXES) + r")")
ADDRESS_STOP_FIRST = set("这那哪什么怎谁其某该此")
# 未知反例模式（出现频次达阈值时自动进 L2，不改 L0）
AUTO_COUNTER_PATTERNS = {
    "C1": re.compile(r"(?:很|十分|非常|格外|特别|无比)(?:感动|难过|伤心|开心|高兴|愤怒|生气|委屈|心疼|害怕|紧张|失落|震惊|温暖)|(?:心里|心中)(?:一暖|一酸|一痛|很难受|暖暖的)"),
    "C3": re.compile(r"(?:这|那)(?:让|使)(?:他|她|我).{0,5}(?:明白|懂得|意识到)|从此以后|由此可见|总而言之"),
    "C2": re.compile(r"(?:一刀|一剑|一拳|一掌).{0,4}(?:劈|刺|砸|轰|拍)|刀光剑影|拳拳到肉|杀声震天"),
}
# 战斗动作短语不应当作“人情味反例”入账（C2 只收套路化空泛词）
COMBAT_ACTION_RE = re.compile(r"(?:一刀|一剑|一拳|一掌|一脚|一棍|一枪|一箭).{0,4}(?:劈|刺|砸|轰|拍|斩|扫|踢|击|砍|捅)")
TIME_RE = re.compile(r"(?:半晌|片刻|须臾|良久|不多时|没一会儿|过了一会儿|一盏茶|一炷香|次日|翌日|隔天|第二日|第二天|入夜|黄昏|拂晓|天光|天亮|夜深|傍晚|晌午|午后|昨儿|今儿|明儿|大半夜|三更|五更|昨晚|今天|明天|周末|半夜|凌晨)")
GENERIC_PLACE_RE = re.compile(r"(?:路上|街上|集市|田里|山上|河边|桥头|村口|门口|院子|屋里|书房|学堂|客栈|酒楼|茶铺|药铺|医馆|码头|车站|车上|船上)")


def now_bj() -> str:
    return cfg.now_iso()


def _dedupe(items: Iterable[Any]) -> List[Any]:
    out, seen = [], set()
    for x in items:
        k = str(x)
        if not k or k in seen:
            continue
        seen.add(k)
        out.append(x)
    return out


def _as_list(v: Any) -> List[Any]:
    return v if isinstance(v, list) else []


def clip(s: Any, n: int = 30) -> str:
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    return s if len(s) <= n else s[: max(0, n - 1)] + "…"


def _sha1(s: str, n: int = 6) -> str:
    return hashlib.sha1(str(s).encode("utf-8")).hexdigest()[:n]


def _sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _deep_of(target: Path | str, create: bool = True) -> Path:
    p = Path(target).expanduser()
    if p.name == "deep-dive":
        deep = p
    elif (p / "deep-dive").is_dir():
        deep = p / "deep-dive"
    else:
        deep = p / "deep-dive"
    if create:
        deep.mkdir(parents=True, exist_ok=True)
    return deep


def _read_json(path: Path, default: Any = None) -> Any:
    try:
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        pass
    return default


def _load_tax() -> Dict[str, Any]:
    d = cfg.load_asset("human-texture-taxonomy.json", {})
    return d if isinstance(d, dict) else {}


def _load_learned() -> Dict[str, Any]:
    d = cfg.load_asset("human-texture-learned.json", {})
    return d if isinstance(d, dict) else {"schema": "novel-style-forge/human-texture-learned@1", "version": 0, "entries": []}


def _book_id(source_files: Sequence[Path], source_path: str) -> str:
    base = "|".join(f.name for f in source_files) or Path(source_path).name
    return "bk-" + _sha1(base, 10)


def _resolve_genre(profile: Dict[str, Any], sample_text: str, tax: Dict[str, Any]) -> Tuple[str, str]:
    g = profile.get("genre") if isinstance(profile.get("genre"), dict) else {}
    gid = str(g.get("id") or "")
    gname = str(g.get("name") or "")
    if gid in ("xianxia", "xuanhuan") or any(k in gname for k in ("仙侠", "修真", "玄幻")):
        return "xianxia", "book-profile"
    if any(k in gname for k in ("都市", "现代", "现实")):
        return "urban", "book-profile"
    if any(k in gname for k in ("古代", "历史", "武侠", "宫廷", "言情")):
        return "ancient", "book-profile"
    sample = sample_text[:20000]
    if sum(sample.count(k) for k in ("修仙", "灵气", "宗门", "灵石", "飞剑", "丹炉", "筑基", "元婴")) >= 8:
        return "xianxia", "text-detect"
    if sum(sample.count(k) for k in ("手机", "微信", "公司", "老板", "出租屋", "医院", "地铁")) >= 8:
        return "urban", "text-detect"
    if sum(sample.count(k) for k in ("王爷", "皇帝", "江湖", "客栈", "衙门", "小姐", "公子")) >= 8:
        return "ancient", "text-detect"
    return "default", "default"


def _load_context(deep: Path) -> Dict[str, Any]:
    prof = cfg.load_book_profile(deep)
    lex = cfg.load_book_lexicon(deep)
    fb = cfg.load_feedback(deep)
    chars = _read_json(deep / "characters" / "characters.json", {}) or {}
    names: List[str] = []
    for c in prof.get("protagonist_candidates") or []:
        if isinstance(c, dict) and str(c.get("name") or "").strip():
            names.append(str(c["name"]).strip())
    for c in (chars.get("characters") or [])[:40]:
        if isinstance(c, dict) and str(c.get("name") or "").strip():
            names.append(str(c["name"]).strip())
    names = _dedupe(names)
    guard_names: List[str] = []
    for c in prof.get("protagonist_candidates") or []:
        if isinstance(c, dict) and str(c.get("name") or "").strip():
            guard_names.append(str(c["name"]).strip())
    if not guard_names:
        top_chars = sorted([c for c in (chars.get("characters") or []) if isinstance(c, dict)],
                           key=lambda x: -int(x.get("mentions") or 0))[:8]
        guard_names = [str(c.get("name") or "").strip() for c in top_chars if str(c.get("name") or "").strip()]
    guard_names = _dedupe(guard_names)[:8]
    rels: List[Dict[str, Any]] = []
    for r in (chars.get("relationships") or [])[:80]:
        if isinstance(r, dict):
            rels.append({
                "from": str(r.get("from") or r.get("a") or r.get("source") or ""),
                "to": str(r.get("to") or r.get("b") or r.get("target") or ""),
                "type": str(r.get("type") or r.get("label") or ""),
            })
    if not rels:
        for c in (chars.get("characters") or [])[:10]:
            if not isinstance(c, dict):
                continue
            for r in c.get("relationships") or []:
                if isinstance(r, dict) and r.get("other"):
                    rels.append({"from": str(c.get("name") or ""), "to": str(r.get("other") or ""), "type": str(r.get("type") or "")})
    # 单书反馈：只取 human_texture 模块
    fb_ht = [r for r in fb if str(r.get("module") or "") in ("human_texture", "human-texture") or str(r.get("module") or "").startswith("human_texture")]
    return {
        "profile": prof, "lexicon": lex, "feedback": fb, "fb_ht": fb_ht,
        "characters": chars, "names": names, "guard_names": guard_names, "relationships": rels[:120],
    }


def _merge_feedback(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    accept: Counter = Counter()
    reject: Counter = Counter()
    rename: Dict[str, str] = {}
    for r in rows:
        target = str(r.get("target") or "").strip()
        if not target:
            continue
        kind = str(r.get("kind") or "")
        if kind == "accept":
            accept[target] += 1
        elif kind in ("reject", "merge"):
            reject[target] += 1
        elif kind == "rename" and str(r.get("value") or "").strip():
            rename[target] = str(r.get("value")).strip()
    return {"accept": dict(accept), "reject": dict(reject), "rename": rename}


def _feedback_weight(accept: int, reject: int, thresholds: Dict[str, Any]) -> Dict[str, Any]:
    n = accept + reject
    raw = (accept / n) if n else None
    # Beta(2,2) 平滑：小样本不直接下结论
    smoothed = (accept + 2.0) / (n + 4.0)
    min_n = int(thresholds.get("confirm_min_samples") or 6)
    low = float(thresholds.get("confirm_downweight_below") or 0.5)
    high = float(thresholds.get("confirm_upweight_above") or 0.85)
    if n == 0:
        weight, status = 1.0, "no_review"
    elif n < min_n:
        weight, status = 1.0, "needs_review"
    elif smoothed < low:
        weight, status = 0.6, "downweighted"
    elif smoothed >= high:
        weight, status = 1.25, "upweighted"
    else:
        weight, status = 1.0, "normal"
    return {"accept": accept, "reject": reject, "n": n, "raw_rate": round(raw, 4) if raw is not None else None,
            "smoothed_rate": round(smoothed, 4), "weight": weight, "status": status}


def load_rules(deep: str | Path, ctx: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    deep = _deep_of(deep)
    ctx = ctx or _load_context(deep)
    tax = _load_tax()
    l0 = tax.get("l0") or {}
    thresholds = tax.get("thresholds") or {}
    techniques = json.loads(json.dumps(l0.get("techniques") or [], ensure_ascii=False))
    scenes = json.loads(json.dumps(l0.get("scenes") or [], ensure_ascii=False))
    counterexamples = json.loads(json.dumps(l0.get("counterexamples") or [], ensure_ascii=False))
    lex = ctx.get("lexicon") or {}
    ht = lex.get("human_texture") if isinstance(lex.get("human_texture"), dict) else {}
    fb = _merge_feedback(ctx.get("fb_ht") or [])
    blocked = set(str(x).strip() for x in (lex.get("blacklist") or []) if str(x).strip())
    blocked |= set(str(x).strip() for x in (ht.get("blacklist") or []) if str(x).strip())
    blocked |= set(str(x).strip() for x in (ht.get("blocked_keywords") or []) if str(x).strip())
    blocked |= set(fb["reject"].keys())
    # 单书手工/自动扩展
    auto = ht.get("auto_added") if isinstance(ht.get("auto_added"), dict) else {}
    def _extra_list(key: str) -> List[Dict[str, Any]]:
        out = []
        for x in (ht.get(key) or []):
            if isinstance(x, str) and x.strip():
                out.append({"id": f"L2-{_sha1(x)}", "name": x.strip(), "cues": [x.strip()], "extra": True})
            elif isinstance(x, dict) and str(x.get("name") or x.get("label") or "").strip():
                out.append(dict(x))
        for x in (auto.get(key) or []):
            if isinstance(x, dict) and str(x.get("name") or "").strip():
                out.append(dict(x))
        return out
    def _not_blocked(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        out = []
        for it in items:
            nm = str(it.get("name") or "")
            iid = str(it.get("id") or "")
            cues = " ".join(str(x) for x in (it.get("cues") or []))
            if nm in blocked or iid in blocked or any(b and b in cues for b in blocked):
                continue
            out.append(it)
        return out
    techniques += _not_blocked(_extra_list("techniques"))
    scenes += _not_blocked(_extra_list("scenes"))
    counterexamples += _not_blocked(_extra_list("counterexamples"))
    # 全局 learned（L1/L0 晋升后的规则）
    learned = _load_learned()
    for e in learned.get("entries") or []:
        if not isinstance(e, dict):
            continue
        scope = str(e.get("scope") or "")
        if scope not in ("l1", "l0"):
            continue
        rule = e.get("rule") if isinstance(e.get("rule"), dict) else {}
        kind = str(e.get("kind") or "")
        item = dict(rule)
        if str(item.get("id") or "") in blocked or str(item.get("name") or "") in blocked:
            continue
        if kind == "technique":
            techniques.append(item)
        elif kind == "scene":
            scenes.append(item)
        elif kind == "counterexample":
            counterexamples.append(item)
    # rename 只改展示名，不改证据
    rename = fb["rename"]
    for coll in (techniques, scenes, counterexamples):
        for it in coll:
            nm = str(it.get("name") or "")
            if nm in rename:
                it["original_name"] = nm
                it["name"] = rename[nm]
    # 反馈权重
    weights: Dict[str, Any] = {}
    targets = set()
    for coll in (techniques, scenes, counterexamples):
        for it in coll:
            targets.add(str(it.get("id") or ""))
            targets.add(str(it.get("name") or ""))
    for t in list(targets) + list(fb["accept"].keys()) + list(fb["reject"].keys()):
        if t:
            weights[t] = _feedback_weight(fb["accept"].get(t, 0), fb["reject"].get(t, 0), thresholds)
    # L1 题材包
    sample_text = ctx.get("sample_text") or ""
    genre, genre_src = _resolve_genre(ctx.get("profile") or {}, sample_text, tax)
    gpack = ((tax.get("l1") or {}).get("genres") or {}).get(genre) or ((tax.get("l1") or {}).get("genres") or {}).get("default") or {}
    address_terms = list(gpack.get("address_terms") or [])
    time_words = list(gpack.get("time_words") or [])
    # 单书补充
    for x in (ht.get("address_terms") or []):
        if isinstance(x, dict) and str(x.get("term") or "").strip():
            address_terms.append(str(x["term"]).strip())
        elif isinstance(x, str) and x.strip():
            address_terms.append(x.strip())
    for x in (ht.get("time_words") or []):
        if isinstance(x, dict) and str(x.get("term") or "").strip():
            time_words.append(str(x["term"]).strip())
        elif isinstance(x, str) and x.strip():
            time_words.append(x.strip())
    for x in (auto.get("address_terms") or []):
        if isinstance(x, dict) and str(x.get("term") or "").strip():
            address_terms.append(str(x["term"]).strip())
    for x in (auto.get("time_words") or []):
        if isinstance(x, dict) and str(x.get("term") or "").strip():
            time_words.append(str(x["term"]).strip())
    return {
        "tax": tax, "l0": l0, "thresholds": thresholds,
        "techniques": techniques, "scenes": scenes, "counterexamples": counterexamples,
        "blocked": blocked, "fb": fb, "weights": weights,
        "genre": genre, "genre_source": genre_src, "genre_pack": gpack,
        "address_terms": _dedupe(address_terms), "time_words": _dedupe(time_words),
        "auto_added_existing": auto,
        "rules_source": "assets/human-texture-taxonomy.json + assets/human-texture-learned.json + _forge/book-profile.json + _forge/book-lexicon.json + _forge/feedback.jsonl",
    }


def _proto_names(ctx: Dict[str, Any]) -> List[str]:
    src = ctx.get("guard_names") if ctx.get("guard_names") else ctx.get("names")
    names = [str(x) for x in (src or []) if len(str(x).strip()) >= 2]
    return _dedupe(names)


def zero_proper_name_check(rule: Dict[str, Any], names: Sequence[str]) -> List[str]:
    txt = json.dumps(rule, ensure_ascii=False)
    return [n for n in names if n and n in txt]


def _split_sentences(text: str) -> List[str]:
    out = []
    for part in SENT_SPLIT_RE.split(str(text or "")):
        p = part.strip()
        if len(p) >= 6 and not SKIP_RE.search(p):
            out.append(p)
    return out


def _cue_in_sentence(cue: str, sent: str) -> bool:
    if not cue:
        return False
    if cue in sent:
        return True
    if len(cue) == 2 and cue[0] in sent and cue[1] in sent:
        i = sent.find(cue[0]); j = sent.find(cue[1])
        return abs(i - j) <= 6
    return False


def _cue_hits(text: str, cues: Sequence[str]) -> List[str]:
    return [c for c in cues if c and c in text]


def _trigger_from_context(prev_s: str, next_s: str, text: str) -> Tuple[str, str]:
    for label, s in (("前句", prev_s), ("后句", next_s), ("本句", text)):
        if not s:
            continue
        emo = [w for w in TRIGGER_WORDS if w in s]
        if emo:
            return label + "：" + clip(s, 26), emo[0]
    return FIELD_MISSING, ""


def _extract_action(text: str) -> str:
    hits = [w for w in ACTION_WORDS if w in text]
    return "、".join(hits[:4]) if hits else ""


def _extract_object(text: str) -> str:
    hits = [w for w in OBJECT_WORDS if w in text]
    return "、".join(_dedupe(hits)[:4]) if hits else ""


def _extract_subtext(text: str) -> str:
    if any(w in text for w in ("沉默", "没说话", "没吭声", "没接话", "不答", "半晌", "低头", "别过脸", "转身", "顿了顿")):
        return "话未说尽/情绪压住不说"
    if any(w in text for w in ("不用", "没事", "不要", "我不要", "不必", "我能行")):
        return "嘴上推开，实际在意"
    if any(w in text for w in ("攥", "捏", "搓", "扣", "掐", "抖", "颤", "抿", "咬")):
        return "手部小动作泄出紧张/在意"
    return FIELD_MISSING


def classify_sentence(text: str, prev_s: str, next_s: str, rules: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """对单句进行手法/场景/反例归类；不命中返回 None。"""
    has_quote = bool(DIALOGUE_RE.search(text))
    # 反例检测优先：命中反例不与正向手法混用
    counter_hits = []
    for c in rules.get("counterexamples") or []:
        cues = [str(x) for x in (c.get("cues") or []) if str(x)]
        hit = _cue_hits(text, cues)
        if hit:
            counter_hits.append((str(c.get("id") or ""), str(c.get("name") or ""), hit))
    if counter_hits:
        cid, cname, hit = max(counter_hits, key=lambda x: len(x[2]))
        return {
            "counterexample_id": cid, "counterexample_name": cname, "counterexample_hit": hit[:4],
            "technique_id": "", "technique_name": "", "scene_id": "", "scene_name": "",
            "confidence": 0.35, "positive": False, "quote": clip(text, 30),
            "downgrade_reason": f"命中反例「{cname}」",
        }
    # 正向手法
    tech_scores: List[Tuple[float, Dict[str, Any], List[str]]] = []
    for t in rules.get("techniques") or []:
        cues = [str(x) for x in (t.get("cues") or []) if str(x)]
        hit = _cue_hits(text, cues)
        if not hit:
            continue
        score = 0.28 + 0.13 * min(len(hit), 4) + (0.08 if has_quote else 0.0)
        tech_scores.append((min(0.96, score), t, hit))
    if not tech_scores:
        return None
    tech_scores.sort(key=lambda x: -x[0])
    base_conf, tech, hit = tech_scores[0]
    trigger, emo = _trigger_from_context(prev_s, next_s, text)
    # 场景
    scene_scores: List[Tuple[float, Dict[str, Any], List[str]]] = []
    for sc in rules.get("scenes") or []:
        cues = [str(x) for x in (sc.get("cues") or []) if str(x)]
        sh = _cue_hits(text, cues)
        if sh:
            scene_scores.append((len(sh) + 0.1 * len(sh), sc, sh))
    if scene_scores:
        scene_scores.sort(key=lambda x: -x[0])
        scene = scene_scores[0][1]
    else:
        scene = {"id": "S0", "name": "其他/综合"}
    conf = base_conf
    if trigger != FIELD_MISSING:
        conf += 0.07
    downgrade = []
    # 动作/留白须带情绪触发；战斗句降权
    if str(tech.get("id")) in ("T2", "T4") and trigger == FIELD_MISSING:
        conf -= 0.22
        downgrade.append("动作/留白缺少情绪触发")
    if any(w in text for w in ("劈", "砍", "刺", "轰", "砸", "杀", "拳", "掌风", "剑气", "招式")):
        conf -= 0.18
        downgrade.append("疑似战斗句降权")
    conf = max(0.05, min(0.98, conf))
    # 反馈权重调整（技术名/ID均可）
    wmap = rules.get("weights") or {}
    for key in (str(tech.get("id") or ""), str(tech.get("name") or "")):
        w = wmap.get(key)
        if isinstance(w, dict) and float(w.get("weight") or 1.0) != 1.0:
            conf *= float(w["weight"])
            downgrade.append(f"反馈权重 {w['weight']}（{w.get('status')}）")
            break
    conf = max(0.05, min(0.98, conf))
    threshold = float((rules.get("thresholds") or {}).get("mid_confidence") or 0.45)
    hard_downgrade = [d for d in downgrade if not d.startswith("反馈权重")]
    return {
        "technique_id": str(tech.get("id") or ""), "technique_name": str(tech.get("name") or ""),
        "scene_id": str(scene.get("id") or "S0"), "scene_name": str(scene.get("name") or "其他/综合"),
        "confidence": round(conf, 3), "positive": conf >= threshold and not hard_downgrade,
        "quote": clip(text, 30), "trigger": trigger, "emotion_word": emo,
        "action": _extract_action(text), "object": _extract_object(text),
        "dialogue": clip(text, 30) if has_quote else FIELD_MISSING,
        "subtext": _extract_subtext(text), "downgrade_reason": "；".join(downgrade) or FIELD_MISSING,
        "cue_hits": hit[:5],
    }


def _sample_from_candidate(book_id: str, chapter_no: int, cand: Dict[str, Any], rules: Dict[str, Any],
                           ctx: Dict[str, Any], idx: int) -> Dict[str, Any]:
    tech = cand.get("technique_name") or FIELD_MISSING
    scene = cand.get("scene_name") or FIELD_MISSING
    rel = FIELD_MISSING
    if ctx.get("relationships") and ctx.get("names"):
        # 只做极轻量的关系提示：不编造，仅在有同句人物名时标注
        pass
    fields = {
        "id": f"ht-{idx:03d}", "book_id": book_id, "chapter_no": chapter_no,
        "quote": clip(cand.get("quote"), 30), "source_type": cand.get("source_type") or "auto",
        "technique_id": cand.get("technique_id") or FIELD_MISSING,
        "technique_name": tech, "scene_id": cand.get("scene_id") or "S0",
        "scene_name": scene, "confidence": cand.get("confidence") or 0.0,
        "trigger": cand.get("trigger") or FIELD_MISSING,
        "action": cand.get("action") or FIELD_MISSING,
        "object": cand.get("object") or FIELD_MISSING,
        "dialogue": cand.get("dialogue") or FIELD_MISSING,
        "subtext": cand.get("subtext") or FIELD_MISSING,
        "relation_from": rel, "relation_to": rel, "power_delta": FIELD_MISSING,
        "emotional_shift": cand.get("emotion_word") or FIELD_MISSING,
        "timeline_phase": FIELD_MISSING,
        "why_human": f"以「{tech}」承载情绪，线索：{'、'.join(cand.get('cue_hits') or []) or tech}",
        "anti_pattern": cand.get("downgrade_reason") if cand.get("downgrade_reason") not in (None, "", FIELD_MISSING) else "情绪说明书/战斗流水账/说教升华",
        "coach_cue": f"仿写时用{tech}：先写可拍动作/物件/停顿，再让关系变化自己露出来。",
        "downgrade_reason": cand.get("downgrade_reason") or FIELD_MISSING,
        "status": "high" if float(cand.get("confidence") or 0) >= 0.65 else "mid",
    }
    # 只保留 25 格 schema 中的字段
    keys = []
    for f in (((rules.get("l0") or {}).get("grid_schema") or {}).get("fields") or []):
        if isinstance(f, dict) and f.get("key"):
            keys.append(str(f["key"]))
    return {k: fields.get(k, FIELD_MISSING) for k in (keys or fields.keys())}


def _merge_auto_added(existing: Dict[str, Any], new: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(existing or {})
    for key in ("techniques", "scenes", "counterexamples", "address_terms", "time_words"):
        cur = [x for x in (out.get(key) or []) if isinstance(x, dict)]
        by_id = {str(x.get("id") or x.get("term") or x.get("pattern") or ""): x for x in cur}
        for x in (new.get(key) or []):
            k = str(x.get("id") or x.get("term") or x.get("pattern") or "")
            if not k:
                continue
            old = by_id.get(k)
            if old:
                merged = dict(old)
                merged.update({kk: vv for kk, vv in x.items() if vv not in (None, "")})
                by_id[k] = merged
            else:
                by_id[k] = x
        out[key] = list(by_id.values())
    return out


def _update_ledger(ledger_path: Path, book_id: str, book_label: str, auto: Dict[str, Any], now: str) -> Dict[str, Any]:
    led = _read_json(ledger_path, {}) or {}
    led.setdefault("schema", "novel-style-forge/human-texture-ledger@1")
    led.setdefault("books", {})
    led.setdefault("candidates", {})
    led["books"][book_id] = {"label": book_label, "last_seen": now}
    cands = led["candidates"]
    kind_map = (("techniques", "technique"), ("scenes", "scene"), ("counterexamples", "counterexample"),
                ("address_terms", "address_term"), ("time_words", "time_word"))
    for key, kind in kind_map:
        for x in auto.get(key) or []:
            if not isinstance(x, dict):
                continue
            name = str(x.get("name") or x.get("term") or x.get("pattern") or "").strip()
            if not name:
                continue
            cid = f"{kind}:{name}"
            rec = cands.get(cid) or {"kind": kind, "name": name, "books": {}}
            b = rec["books"].get(book_id) or {"count": 0, "chapters": [], "first_seen": now}
            b["count"] = max(int(b.get("count") or 0), int(x.get("count") or x.get("occurrences") or 0))
            chs = b.get("chapters") or []
            for ch in (x.get("chapters") or []):
                if ch not in chs:
                    chs.append(ch)
            b["chapters"] = chs[:20]
            b["last_seen"] = now
            rec["books"][book_id] = b
            rec["book_count"] = len(rec["books"])
            rec["last_seen"] = now
            rec["needs_review"] = True
            rec["source"] = x.get("status") or "auto_l2"
            cands[cid] = rec
    led["updated_at"] = now
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    ledger_path.write_text(json.dumps(led, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return led


def _build_proposals(led: Dict[str, Any], tax: Dict[str, Any], rules: Dict[str, Any]) -> List[Dict[str, Any]]:
    th = tax.get("thresholds") or {}
    l1_min = int(th.get("cross_book_l1_min_books") or 2)
    l0_min = int(th.get("cross_book_l0_min_books") or 3)
    l0_names = set()
    for key in ("techniques", "scenes", "counterexamples"):
        for x in ((tax.get("l0") or {}).get(key) or []):
            if isinstance(x, dict):
                l0_names.add(str(x.get("name") or ""))
                l0_names.add(str(x.get("id") or ""))
    props = []
    for cid, rec in (led.get("candidates") or {}).items():
        if not isinstance(rec, dict):
            continue
        kind = str(rec.get("kind") or "")
        if kind not in ("technique", "scene", "counterexample"):
            continue  # 称谓/时间词不进 L0 通用晋升
        name = str(rec.get("name") or "")
        if kind == "counterexample" and COMBAT_ACTION_RE.search(name):
            continue
        bc = int(rec.get("book_count") or len(rec.get("books") or {}))
        if bc < l1_min:
            continue
        if name in l0_names:
            continue
        # 零专名检查：候选名不能带当前书角色/地名
        if zero_proper_name_check({"name": name}, _proto_names({"names": rules.get("names") or []})):
            continue
        scope = "l0" if bc >= l0_min else "l1"
        props.append({
            "id": f"prop-{_sha1(cid)}", "kind": kind, "name": name,
            "book_count": bc, "books": sorted((rec.get("books") or {}).keys()),
            "scope": scope, "min_books": l0_min if scope == "l0" else l1_min,
            "status": "proposal", "needs_review": True,
            "proposed_rule": {"id": f"L{scope[-1].upper()}-{_sha1(cid)}", "name": name,
                              "desc": "跨书复现候选（需确认后生效）",
                              "cues": [str(rec.get("cue") or name)]},
        })
    props.sort(key=lambda x: (-int(x["book_count"]), x["kind"], x["name"]))
    return props


def _read_cards(cards_path: str) -> Tuple[List[Dict[str, Any]], List[str]]:
    out, errs = [], []
    root = Path(cards_path).expanduser()
    if not root.is_dir():
        return out, errs
    for p in sorted(root.glob("*.json")):
        if "template" in p.name.lower():
            continue
        d = _read_json(p, {})
        if not isinstance(d, dict):
            errs.append(f"{p.name}: 不是 JSON 对象")
            continue
        for s in d.get("samples") or []:
            if isinstance(s, dict):
                out.append(s)
    return out, errs


def scan(source: str, out_dir: str, cards_path: str = "", max_samples: int = 0) -> Dict[str, Any]:
    deep = _deep_of(out_dir)
    out = deep / "human-texture"
    out.mkdir(parents=True, exist_ok=True)
    tax = _load_tax()
    thresholds = tax.get("thresholds") or {}
    # 读取章节
    files, chapters = bs.load_book([source])
    if not chapters:
        raise ValueError("未读到任何章节")
    sample_text = "\n".join(str(c.get("text") or "")[:3000] for c in chapters[:20])
    ctx = _load_context(deep)
    ctx["sample_text"] = sample_text
    rules = load_rules(deep, ctx)
    # 为 rules 附上当前书角色名，供晋升前零专名检查
    rules["names"] = _proto_names(ctx)
    book_id = _book_id(files, source)
    book_label = (deep.parent / "project.json")
    label = ""
    if book_label.is_file():
        d = _read_json(book_label, {}) or {}
        label = str(d.get("name") or d.get("book_name") or "").strip()
    if not label:
        label = Path(source).stem
    now = now_bj()
    max_samples = int(max_samples or thresholds.get("max_samples") or 25)
    # 统计
    stats = Counter()
    chapter_count = len(chapters)
    sample_pool: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    counter_freq: Counter = Counter()
    counter_phrases: Dict[str, Counter] = defaultdict(Counter)
    unknown_cues: Dict[str, Counter] = defaultdict(Counter)
    unknown_chapters: Dict[str, set] = defaultdict(set)
    scene_cues: Dict[str, Counter] = defaultdict(Counter)
    scene_chapters: Dict[str, set] = defaultdict(set)
    address_counter: Counter = Counter()
    time_counter: Counter = Counter()
    new_counter_phrases: Dict[str, Counter] = defaultdict(Counter)
    new_counter_chapters: Dict[str, set] = defaultdict(set)
    chapter_first_last: Dict[str, Dict[str, int]] = {}
    new_cues = list((tax.get("l0") or {}).get("new_candidate_cues") or [])
    all_settings = set()
    for g in ((tax.get("l1") or {}).get("genres") or {}).values():
        all_settings.update(str(x) for x in (g.get("setting_words") or []))
    for ch in chapters:
        chapter_no = int(ch.get("chapter_no") or 0)
        text = str(ch.get("text") or "")
        sents: List[str] = []
        for para in re.split(r"\n+", text):
            if para.strip():
                sents.extend(_split_sentences(para))
        for i, sent in enumerate(sents):
                sent = sent.lstrip("”’」』\"' \t")  # 清理引号残留
                stats["total_sentences"] += 1
                if any(b and b in sent for b in rules.get("blocked") or []):
                    stats["blocked_sentences"] += 1
                    continue
                prev_s = sents[i - 1] if i > 0 else ""
                next_s = sents[i + 1] if i + 1 < len(sents) else ""
                for cid, pat in AUTO_COUNTER_PATTERNS.items():
                    for m in pat.findall(sent):
                        phrase = m if isinstance(m, str) else str(m[0] if m else "")
                        if phrase and len(phrase) <= 14:
                            new_counter_phrases[cid][phrase] += 1
                            new_counter_chapters[phrase].add(chapter_no)
                # 称谓与时间词（全书扫描，不强依赖正例）
                if DIALOGUE_RE.search(sent) or any(w in sent for w in ("说", "问", "喊", "叫", "道", "笑")):
                    for m in ADDRESS_RE.findall(sent):
                        if m not in ctx["names"] and len(m) <= 5 and m[0] not in ADDRESS_STOP_FIRST and not any(ch in "个的了好这那呢吗吧啊他她它我你您们是" for ch in m):
                            address_counter[m] += 1
                for m in TIME_RE.findall(sent):
                    time_counter[m] += 1
                # 新手法候选：不依赖已知 5 手法是否命中，命中新动作线索且有情绪触发/对白即计数
                if DIALOGUE_RE.search(sent) or any(w in sent or w in prev_s or w in next_s for w in TRIGGER_WORDS):
                    for cue in new_cues:
                        if _cue_in_sentence(cue, sent):
                            unknown_cues[cue][sent[:40]] += 1
                            unknown_chapters[cue].add(chapter_no)
                cand = classify_sentence(sent, prev_s, next_s, rules)
                if cand is None:
                    stats["unclassified"] += 1
                    continue
                if not cand.get("positive"):
                    stats["downgraded"] += 1
                    if cand.get("counterexample_id"):
                        cid = cand["counterexample_id"]
                        counter_freq[cid] += 1
                        for h in cand.get("counterexample_hit") or []:
                            counter_phrases[cid][h] += 1
                    continue
                stats["positive"] += 1
                if cand["confidence"] >= float(thresholds.get("high_confidence") or 0.65):
                    stats["high"] += 1
                else:
                    stats["mid"] += 1
                key = (cand["technique_id"], cand["scene_id"])
                cand["chapter_no"] = chapter_no
                sample_pool[key].append(cand)
                # 未知场景线索：未命中 4 场景但出现地点词 + 情感/对白
                if cand["scene_id"] == "S0":
                    for w in list(all_settings) + GENERIC_PLACE_RE.findall(sent):
                        if w and w in sent:
                            scene_cues[w][sent[:40]] += 1
                            scene_chapters[w].add(chapter_no)
    # 计数：场景分布、手法分布
    tech_counter = Counter()
    scene_counter = Counter()
    for (tid, sid), items in sample_pool.items():
        tech_counter[tid] += len(items)
        scene_counter[sid] += len(items)
    # 自动添加候选
    th_auto = thresholds.get("auto_add") or {}
    auto: Dict[str, Any] = {k: [] for k in ("techniques", "scenes", "counterexamples", "address_terms", "time_words")}
    # 新手法
    ac = th_auto.get("technique") or {}
    for cue, counter in unknown_cues.items():
        chs = sorted(unknown_chapters.get(cue) or [])
        occ = sum(counter.values())
        if occ >= int(ac.get("min_occurrences") or 3) and len(chs) >= min(int(ac.get("min_chapters") or 2), chapter_count):
            auto["techniques"].append({
                "id": "L2T-" + _sha1(cue), "name": f"新手法候选·{cue}", "cues": [cue],
                "count": occ, "chapters": chs[:12], "sample_quote": clip(list(counter)[0], 30),
                "status": "auto_l2", "needs_review": True, "created_at": now, "book_id": book_id,
            })
    # 新场景
    asc = th_auto.get("scene") or {}
    for cue, counter in scene_cues.items():
        chs = sorted(scene_chapters.get(cue) or [])
        occ = sum(counter.values())
        if occ >= int(asc.get("min_occurrences") or 5) and len(chs) >= min(int(asc.get("min_chapters") or 2), chapter_count):
            auto["scenes"].append({
                "id": "L2S-" + _sha1(cue), "name": f"新场景候选·{cue}", "cues": [cue],
                "count": occ, "chapters": chs[:12], "sample_quote": clip(list(counter)[0], 30),
                "status": "auto_l2", "needs_review": True, "created_at": now, "book_id": book_id,
            })
    # 新反例短语：已知 3 类里出现的高频具体短语（只进 L2）
    acc = th_auto.get("counterexample") or {}
    for cid, counter in counter_phrases.items():
        base_cues = set()
        for c in rules.get("counterexamples") or []:
            if str(c.get("id")) == cid:
                base_cues = set(str(x) for x in (c.get("cues") or []))
                cname = str(c.get("name") or cid)
                break
        else:
            cname = cid
        for phrase, occ in counter.items():
            if phrase in base_cues:
                continue
            if COMBAT_ACTION_RE.search(phrase):
                continue
            if occ >= int(acc.get("min_occurrences") or 3):
                auto["counterexamples"].append({
                    "id": "L2C-" + _sha1(cid + phrase), "name": f"新反例候选·{phrase}",
                    "pattern": phrase, "base": cname, "cues": [phrase],
                    "count": occ, "status": "auto_l2", "needs_review": True, "created_at": now, "book_id": book_id,
                })
    # 新反例模式（正则发现，未知短语不依赖原词表）
    for cid, counter in new_counter_phrases.items():
        cname = cid
        base_cues = set()
        for c in rules.get("counterexamples") or []:
            if str(c.get("id")) == cid:
                cname = str(c.get("name") or cid)
                base_cues = set(str(x) for x in (c.get("cues") or []))
                break
        for phrase, occ in counter.items():
            if phrase in base_cues:
                continue
            if COMBAT_ACTION_RE.search(phrase):
                continue
            chs = sorted(new_counter_chapters.get(phrase) or [])
            if occ >= int(acc.get("min_occurrences") or 3) and len(chs) >= min(int(acc.get("min_chapters") or 2), chapter_count):
                if any(x.get("pattern") == phrase for x in auto["counterexamples"]):
                    continue
                auto["counterexamples"].append({
                    "id": "L2C-" + _sha1(cid + "|" + phrase), "name": f"新反例候选·{phrase}",
                    "pattern": phrase, "base": cname, "cues": [phrase],
                    "count": occ, "chapters": chs[:12], "status": "auto_l2", "needs_review": True,
                    "created_at": now, "book_id": book_id,
                })
    # 新称谓
    aat = th_auto.get("address_term") or {}
    l1_addr = set(rules.get("address_terms") or [])
    for term, occ in address_counter.most_common(40):
        if term in l1_addr:
            continue
        if occ >= int(aat.get("min_occurrences") or 2):
            auto["address_terms"].append({
                "id": "L2A-" + _sha1(term), "term": term, "kind": "address",
                "count": occ, "status": "auto_l2", "needs_review": True, "created_at": now,
            })
    # 新时间词
    att = th_auto.get("time_word") or {}
    l1_time = set(rules.get("time_words") or [])
    for term, occ in time_counter.most_common(30):
        if term in l1_time:
            continue
        if occ >= int(att.get("min_occurrences") or 2):
            auto["time_words"].append({
                "id": "L2W-" + _sha1(term), "term": term, "kind": "time",
                "count": occ, "status": "auto_l2", "needs_review": True, "created_at": now,
            })
    # 过滤：反馈 reject 的候选不自动添加
    reject_set = set((rules.get("fb") or {}).get("reject", {}).keys())
    def _is_rejected(x: Dict[str, Any]) -> bool:
        nm = str(x.get("name") or x.get("term") or x.get("pattern") or "")
        return nm in reject_set or str(x.get("id") or "") in reject_set
    for k in auto:
        auto[k] = [x for x in auto[k] if not _is_rejected(x)]
    # 写 L2：book-lexicon.json → human_texture（先合并持久化，再写 profile）
    lex = ctx.get("lexicon") or {}
    if not isinstance(lex, dict):
        lex = {}
    ht = lex.get("human_texture") if isinstance(lex.get("human_texture"), dict) else {}
    merged_auto = _merge_auto_added(ht.get("auto_added") or {}, auto)
    for _k in ("techniques", "scenes", "counterexamples", "address_terms", "time_words"):
        merged_auto[_k] = [
            x for x in (merged_auto.get(_k) or [])
            if not _is_rejected(x)
            and not (
                _k == "counterexamples"
                and COMBAT_ACTION_RE.search(str(x.get("name") or "") + " " + str(x.get("pattern") or ""))
            )
        ]
    auto = merged_auto
    ht["auto_added"] = auto
    ht["updated_at"] = now
    ht["rules_version"] = f"{tax.get('version') or '1.0'}+book-{book_id}"
    lex["human_texture"] = ht
    cfg.save_book_lexicon(deep, lex)
    # book-profile.json → human_texture（L2 单书层）
    prof = ctx.get("profile") or {}
    if not isinstance(prof, dict):
        prof = {}
    prof.setdefault("schema", "novel-style-forge/book-profile@1")
    prof["human_texture"] = {
        "schema": "novel-style-forge/human-texture-l2@1", "version": VERSION,
        "book_id": book_id, "book_label": label, "updated_at": now,
        "genre": rules["genre"], "genre_source": rules["genre_source"],
        "protagonists": ctx.get("guard_names") or ctx.get("names", [])[:8],
        "relationships": ctx.get("relationships", [])[:20],
        "counterexample_freq": dict(counter_freq),
        "address_terms": [x.get("term") for x in auto["address_terms"]][:20],
        "time_words": [x.get("term") for x in auto["time_words"]][:20],
        "auto_added_counts": {k: len(v) for k, v in auto.items()},
        "last_run": now,
    }
    cfg.save_book_profile(deep, prof)
    # 跨书 ledger / proposals
    ledger_path = cfg.SKILL_ROOT / "state" / "human-texture-ledger.json"
    led = _update_ledger(ledger_path, book_id, label, auto, now)
    proposals = _build_proposals(led, tax, rules)
    (out / "proposals.json").write_text(json.dumps({
        "schema": "novel-style-forge/human-texture-proposals@1", "generated_at": now,
        "book_id": book_id, "min_books_l1": int(thresholds.get("cross_book_l1_min_books") or 2),
        "min_books_l0": int(thresholds.get("cross_book_l0_min_books") or 3),
        "proposals": proposals,
        "note": "L2 已自动生效；L1/L0 仅生成提议，需显式 promote + 确认，不自动写通用层。",
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # 手工卡（可选）
    m_samples, m_errs = _read_cards(cards_path or str(out / "cards"))
    # 25 格采样：5 手法 × 5 场景（4 + 其他），每格优先 1 条，最多 max_samples
    grid_fields = []
    for f in (((tax.get("l0") or {}).get("grid_schema") or {}).get("fields") or []):
        if isinstance(f, dict) and f.get("key"):
            grid_fields.append(str(f["key"]))
    l0_tech_ids = [str(t.get("id")) for t in ((tax.get("l0") or {}).get("techniques") or [])]
    tech_ids = l0_tech_ids
    scene_ids = [str(s.get("id")) for s in ((tax.get("l0") or {}).get("scenes") or [])] + ["S0"]
    chosen: List[Dict[str, Any]] = []
    used_cells = set()
    gaps: List[Dict[str, Any]] = []
    high_thr = float(thresholds.get("high_confidence") or 0.65)
    # 先每格挑最高置信且 high
    for tid in tech_ids:
        for sid in scene_ids:
            items = [x for x in sample_pool.get((tid, sid), []) if float(x.get("confidence") or 0) >= high_thr]
            if items:
                items.sort(key=lambda x: (-float(x.get("confidence") or 0), int(x.get("chapter_no") or 0)))
                chosen.append(items[0])
                used_cells.add((tid, sid))
            else:
                gaps.append({"cell": f"{tid}×{sid}", "technique_id": tid, "scene_id": sid,
                             "reason": "无高置信样本（不补造）"})
    # 若不足 max_samples，用剩余高置信样本补（仍按置信度）
    if len(chosen) < max_samples:
        extra = []
        for key, items in sample_pool.items():
            for x in items:
                if float(x.get("confidence") or 0) >= high_thr and not any(x is c for c in chosen):
                    extra.append(x)
        extra.sort(key=lambda x: (-float(x.get("confidence") or 0), int(x.get("chapter_no") or 0)))
        chosen.extend(extra[: max(0, max_samples - len(chosen))])
    chosen = chosen[:max_samples]
    samples = [_sample_from_candidate(book_id, int(c.get("chapter_no") or 0), c, rules, ctx, i) for i, c in enumerate(chosen, 1)]
    for s in m_samples:
        if len(samples) >= max_samples:
            break
        rec = _sample_from_candidate(book_id, int(s.get("chapter_no") or s.get("chapter") or 0), {
            **s, "source_type": "manual", "confidence": 1.0, "positive": True,
        }, rules, ctx, len(samples) + 1)
        rec["source_type"] = "manual"
        samples.append(rec)
    # 反馈统计（confirm_rate）
    fb_stats = {}
    for target, w in (rules.get("weights") or {}).items():
        if w.get("n", 0) > 0:
            fb_stats[target] = w
    # 技术统计（含权重/反馈状态）
    tech_rows = []
    for t in rules["techniques"]:
        tid, name = str(t.get("id") or ""), str(t.get("name") or "")
        w = (rules.get("weights") or {}).get(tid) or (rules.get("weights") or {}).get(name) or {}
        tech_rows.append({
            "id": tid, "name": name, "desc": t.get("desc") or "",
            "hits": tech_counter.get(tid, 0),
            "auto_added": str(t.get("status") or "") == "auto_l2",
            "weight": w.get("weight", 1.0), "feedback_status": w.get("status", "no_review"),
            "confirm": w,
        })
    scene_rows = []
    for s in rules["scenes"]:
        sid, name = str(s.get("id") or ""), str(s.get("name") or "")
        scene_rows.append({"id": sid, "name": name, "hits": scene_counter.get(sid, 0),
                           "auto_added": str(s.get("status") or "") == "auto_l2"})
    counter_rows = []
    for c in rules["counterexamples"]:
        cid, name = str(c.get("id") or ""), str(c.get("name") or "")
        counter_rows.append({"id": cid, "name": name, "hits": counter_freq.get(cid, 0),
                             "patterns": [x for x, _ in counter_phrases.get(cid, Counter()).most_common(6)],
                             "auto_added": str(c.get("status") or "") == "auto_l2"})
    # L0 零专名自检
    l0_guard = []
    for key in ("techniques", "scenes", "counterexamples"):
        for x in (tax.get("l0") or {}).get(key) or []:
            hits = zero_proper_name_check(x, _proto_names(ctx))
            if hits:
                l0_guard.append({"kind": key, "name": x.get("name"), "hits": hits})
    # rules 快照（版本化、可回滚）
    rules_snapshot = {
        "schema": "novel-style-forge/human-texture-rules@1",
        "rules_version": f"{tax.get('version') or '1.0'}+book-{book_id}",
        "taxonomy_version": tax.get("version") or "1.0",
        "learned_version": _load_learned().get("version") or 0,
        "generated_at": now, "l1_genre": rules["genre"], "l1_genre_source": rules["genre_source"],
        "techniques": rules["techniques"], "scenes": rules["scenes"], "counterexamples": rules["counterexamples"],
        "address_terms": rules["address_terms"], "time_words": rules["time_words"],
        "blocked": sorted(rules["blocked"]), "weights": rules["weights"],
    }
    rules_p = out / "rules.json"
    if rules_p.is_file():
        try:
            prev = _read_json(rules_p, {}) or {}
            if prev.get("taxonomy_version") or prev.get("techniques"):
                stamp = now.replace(":", "").replace("-", "")[:15]
                (out / f"rules.bak-{stamp}.json").write_text(json.dumps(prev, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        except Exception:
            pass
    rules_p.write_text(json.dumps(rules_snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    summary = {
        "chapters": len(chapters), "sentence_total": stats["total_sentences"],
        "candidate_positive": stats["positive"], "high_confidence": stats["high"],
        "mid_confidence": stats["mid"], "downgraded": stats["downgraded"],
        "unclassified": stats["unclassified"],
        "unclassified_rate": round(stats["unclassified"] / max(1, stats["total_sentences"]), 4),
        "samples": len(samples), "gaps": len(gaps),
        "techniques_found": sum(1 for t in tech_rows if t["hits"] > 0),
        "scenes_found": sum(1 for s in scene_rows if s["hits"] > 0),
        "counterexamples_found": sum(1 for c in counter_rows if c["hits"] > 0),
        "auto_added": {k: len(v) for k, v in auto.items()},
        "proposals": len(proposals), "manual_cards": len(m_samples),
        "zero_proper_name_violations": len(l0_guard),
    }
    rep: Dict[str, Any] = {
        "schema": SCHEMA, "version": VERSION, "generated_at": now,
        "source": {"files": [f.name for f in files], "path": str(Path(source).expanduser()), "sha256": _sha256_file(files[0]) if files else ""},
        "book_id": book_id, "book_label": label,
        "book_profile": {"genre": rules["genre"], "genre_source": rules["genre_source"],
                          "protagonists": ctx.get("names", [])[:8], "relationships": ctx.get("relationships", [])[:10]},
        "disclaimer": DISCLAIMER, "rules_source": rules["rules_source"], "rules_version": rules_snapshot["rules_version"],
        "summary": summary, "techniques": tech_rows, "scenes": scene_rows, "counterexamples": counter_rows,
        "samples": samples, "gaps": gaps, "auto_added": auto, "proposals": proposals,
        "feedback_stats": fb_stats, "feedback_applied": {k: len(v) for k, v in (rules.get("fb") or {}).items() if isinstance(v, (dict, list))},
        "zero_proper_name_guard": l0_guard,
        "l1_pack": {"genre": rules["genre"], "name": (rules.get("genre_pack") or {}).get("name"),
                    "address_terms": rules["address_terms"], "time_words": rules["time_words"]},
        "manual": {"cards_dir": str(cards_path or (out / "cards")), "valid": len(m_samples), "invalid": m_errs},
        "feedback_hint": {
            "accept": "deep_dive.py learn record <deep-dive> --kind accept --module human_texture --target <手法ID或名称>",
            "reject": "deep_dive.py learn record <deep-dive> --kind reject --module human_texture --target <噪声词/候选名>",
            "rename": "deep_dive.py learn record <deep-dive> --kind rename --module human_texture --target <旧名> --value <新名>",
            "auto_l2": "新手法/场景/反例/称谓/时间词自动追加在 _forge/book-lexicon.json 的 human_texture.auto_added；反馈后重跑 scan 即生效。",
        },
        "outputs": {
            "json": str(out / "human-texture-map.json"), "md": str(out / "human-texture-map.md"),
            "html": str(out / "human-texture.html"), "brief": str(out / "human-texture-brief.md"),
            "rules": str(rules_p), "manifest": str(out / "run-manifest.json"), "proposals": str(out / "proposals.json"),
        },
    }
    (out / "human-texture-map.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    md_text = rp.inject_md(render_md(rep), "human_texture")
    (out / "human-texture-map.md").write_text(md_text, encoding="utf-8")
    (out / "human-texture-brief.md").write_text(rp.inject_md(render_brief(rep), "human_texture"), encoding="utf-8")
    (out / "human-texture.html").write_text(rp.inject_html(render_html(rep), "human_texture"), encoding="utf-8")
    # manifest
    manifest = {
        "schema": "novel-style-forge/human-texture-run-manifest@1",
        "generated_at": now, "input": {"path": str(Path(source).expanduser()), "files": [f.name for f in files],
                                       "sha256": _sha256_file(files[0]) if files else ""},
        "book_id": book_id, "rules_version": rules_snapshot["rules_version"],
        "taxonomy_version": tax.get("version") or "1.0", "seed": 0,
        "params": {"max_samples": max_samples, "mid_confidence": thresholds.get("mid_confidence"), "high_confidence": thresholds.get("high_confidence")},
        "summary": summary, "outputs": rep["outputs"],
    }
    (out / "run-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # 人工卡模板
    cdir = out / "cards"
    cdir.mkdir(exist_ok=True)
    tpl = cdir / "human-texture-card.template.json"
    if not tpl.exists():
        tpl.write_text(json.dumps({
            "note": "复制为任意文件名放到 cards/；人工卡会按 source_type=manual 加入采样，并作为高置信证据。",
            "samples": [{"chapter_no": 1, "quote": "原文短引≤30字", "technique_id": "T2", "technique_name": "留白不解释",
                         "scene_id": "S1", "scene_name": "饭桌/饮食", "trigger": "前句：...", "action": "...", "object": "...",
                         "dialogue": "...", "subtext": "...", "why_human": "..."}],
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return rep


def _md_escape(s: Any) -> str:
    return str(s if s is not None else "").replace("|", "\\|").replace("\n", " ")


def render_md(rep: Dict[str, Any]) -> str:
    s = rep["summary"]
    L = [
        "# 人情味拆解（自识别 + 自动进化）", "",
        f"> 自动扫描：{rep['generated_at']} ｜ 章节 {s['chapters']} ｜ 正例 {s['candidate_positive']} ｜ 高置信 {s['high_confidence']} ｜ 采样 {s['samples']} ｜ 缺口 {s['gaps']} ｜ 未分类率 {s['unclassified_rate'] * 100:.1f}%", "",
        f"> **边界**：{rep['disclaimer']}", "",
        "## 一、总览", "",
        "| 项 | 值 |", "|---|---|",
        f"| 书ID | {rep['book_id']} |",
        f"| 题材（L1） | {rep['book_profile']['genre']}（{rep['book_profile']['genre_source']}） |",
        f"| 规则版本 | {rep['rules_version']} |",
        f"| 自动添加（L2） | {s['auto_added']} |",
        f"| 跨书晋升提议 | {s['proposals']} |",
        f"| L0 零专名违规 | {s['zero_proper_name_violations']} |", "",
        "## 二、手法分布（L0 5 手法 + L2 自动候选）", "",
        "| ID | 手法 | 命中 | 权重 | 反馈状态 | 来源 |", "|---|---|---|---|---|---|",
    ]
    for t in rep["techniques"]:
        L.append(f"| {t['id']} | {_md_escape(t['name'])} | {t['hits']} | {t['weight']} | {t['feedback_status']} | {'自动L2' if t['auto_added'] else 'L0'} |")
    L += ["", "## 三、场景分布", "", "| ID | 场景 | 命中 | 来源 |", "|---|---|---|---|"]
    for sc in rep["scenes"]:
        L.append(f"| {sc['id']} | {_md_escape(sc['name'])} | {sc['hits']} | {'自动L2' if sc['auto_added'] else 'L0'} |")
    L += ["", "## 四、反例", "", "| ID | 反例 | 命中 | 高频短语 | 来源 |", "|---|---|---|---|---|"]
    for c in rep["counterexamples"]:
        L.append(f"| {c['id']} | {_md_escape(c['name'])} | {c['hits']} | {_md_escape('、'.join(c.get('patterns') or []))} | {'自动L2' if c['auto_added'] else 'L0'} |")
    L += ["", "## 五、25 格采样", ""]
    if rep["samples"]:
        L += ["| ID | 章 | 手法 | 场景 | 置信 | 原文短引 | 触发 | 潜台词 |", "|---|---|---|---|---|---|---|---|"]
        for x in rep["samples"]:
            L.append(f"| {x['id']} | {x['chapter_no']} | {_md_escape(x['technique_name'])} | {_md_escape(x['scene_name'])} | {x['confidence']} | {_md_escape(x['quote'])} | {_md_escape(x['trigger'])} | {_md_escape(x['subtext'])} |")
    else:
        L.append("- 无高置信样本，已显式标缺口，不补造。")
    L += ["", "## 六、缺口清单", ""]
    if rep["gaps"]:
        for g in rep["gaps"][:80]:
            L.append(f"- {g['cell']}：{g['reason']}")
    else:
        L.append("- 无缺口（25 格均有高置信样本）。")
    L += ["", "## 七、自动添加到 L2 的候选", ""]
    for k, items in (rep.get("auto_added") or {}).items():
        if items:
            L.append(f"### {k}（{len(items)}）")
            for x in items[:30]:
                nm = x.get("name") or x.get("term") or x.get("pattern") or ""
                L.append(f"- **{nm}**：出现 {x.get('count', '—')} 次｜状态 {x.get('status')}｜待复核")
            L.append("")
    L += ["## 八、反馈进化", "", f"- 反馈统计：{_md_escape(json.dumps(rep.get('feedback_stats') or {}, ensure_ascii=False))}", ""]
    L += ["## 九、跨书晋升提议（不自动写 L0）", ""]
    if rep.get("proposals"):
        for p in rep["proposals"]:
            L.append(f"- [{p['scope'].upper()}] {p['kind']} **{p['name']}**（{p['book_count']} 本书复现）")
    else:
        L.append("- 暂无跨书复现达到阈值的候选项。")
    return "\n".join(L)


def render_brief(rep: Dict[str, Any]) -> str:
    s = rep["summary"]
    L = ["# 写前人情味约束包（human-texture-brief）", "",
         f"> 生成：{rep['generated_at']} ｜ 书：{rep.get('book_label') or rep['book_id']} ｜ L1 题材：{rep['book_profile']['genre']} ｜ 规则：{rep['rules_version']}", "",
         "## 写前可用手法（按是否高置信/权重）", ""]
    for t in rep["techniques"]:
        if t["hits"] or t["auto_added"]:
            L.append(f"- **{t['name']}**（{t['id']}，命中 {t['hits']}，权重 {t['weight']}）：{t['desc']}")
    L += ["", "## 本书高频反例（写时避开）", ""]
    for c in rep["counterexamples"]:
        if c["hits"]:
            L.append(f"- **{c['name']}**（命中 {c['hits']}）：{'、'.join(c.get('patterns') or []) or '见 L0 反例词表'}")
    L += ["", "## 终审三问", ""]
    for q in ((_load_tax().get("l0") or {}).get("final_three_questions") or []):
        L.append(f"- {q}")
    L += ["", "## 高置信样例（可直接看写法，不抄句子）", ""]
    for x in rep["samples"][:8]:
        L.append(f"- 第{x['chapter_no']}章｜{x['technique_name']}×{x['scene_name']}：`{x['quote']}`")
    if not rep["samples"]:
        L.append("- 暂无高置信样例（已标缺口，不补造）。")
    return "\n".join(L)


def _esc(v: Any) -> str:
    return html_lib.escape("" if v is None else str(v))


def render_html(rep: Dict[str, Any]) -> str:
    s = rep["summary"]
    css = """
    :root{--ink:#1f2933;--muted:#6b7280;--line:#d9d2c3;--paper:#fbf8f1;--card:#fffdf8;--accent:#7c4a2d;--gold:#a87932}
    *{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font-family:"Noto Sans SC","Microsoft YaHei",system-ui,sans-serif;line-height:1.65}
    .wrap{max-width:1180px;margin:0 auto;padding:24px 16px 60px}
    header{background:linear-gradient(135deg,#2f241c,#5b3a26 55%,#7c4a2d);color:#fff8ea;border-radius:16px;padding:22px 24px}
    header h1{margin:0 0 8px;font-size:26px}header p{margin:4px 0;color:#f3e6d3;font-size:13px}
    .stats{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:10px;margin:16px 0}
    .stat{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px;text-align:center}
    .stat b{display:block;font-size:22px;color:var(--accent)}.stat span{font-size:12px;color:var(--muted)}
    section{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 18px;margin:16px 0}
    h2{margin:0 0 10px;font-size:19px;color:#4b2f1c;border-left:5px solid var(--gold);padding-left:10px}
    table{width:100%;border-collapse:collapse;font-size:13px}th,td{border:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}
    th{background:#f3eadb;color:#4b2f1c}tr:nth-child(even) td{background:#fdfaf4}
    .tag{display:inline-block;padding:1px 7px;border-radius:999px;background:#efe3d1;color:#6d4528;font-size:11px}
    .note{font-size:12px;color:var(--muted)} .pill{display:inline-block;padding:1px 8px;border-radius:999px;background:#e8f3e8;color:#2f6b3a;font-size:11px;margin-right:4px}
    .pill.warn{background:#fbe9d6;color:#8a4b12}.pill.auto{background:#e6effa;color:#24557f}
    input[type=search]{width:100%;padding:9px 12px;border:1px solid var(--line);border-radius:10px;background:#fff;font-size:14px;margin-bottom:10px}
    .grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
    .sample{background:#fffdf8;border:1px solid var(--line);border-radius:12px;padding:10px 12px}
    .sample h4{margin:0 0 4px;font-size:14px;color:#4b2f1c}.sample p{margin:3px 0;font-size:12.5px}
    .quote{background:#f6f0e4;border-left:3px solid var(--gold);padding:6px 8px;border-radius:6px;font-size:13px}
    @media(max-width:860px){.stats{grid-template-columns:repeat(3,1fr)}.grid{grid-template-columns:1fr}}
    """
    L = ["<!DOCTYPE html><html lang='zh-CN'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>",
         f"<title>人情味拆解 · {_esc(rep.get('book_label') or rep['book_id'])}</title><style>{css}</style></head><body><div class='wrap'>",
         f"<header><h1>💗 人情味拆解（自识别 + 自动进化）</h1><p>书：{_esc(rep.get('book_label') or rep['book_id'])} ｜ 规则：{_esc(rep['rules_version'])} ｜ 生成：{_esc(rep['generated_at'])}</p>",
         f"<p class='note' style='color:#f3e6d3'>{_esc(rep['disclaimer'])}</p></header>"]
    L.append("<div class='stats'>")
    for val, lab in ((s["candidate_positive"], "正例线索"), (s["high_confidence"], "高置信"), (s["samples"], "25格采样"),
                     (s["gaps"], "缺口"), (sum(s["auto_added"].values()), "L2自动添加"), (s["proposals"], "跨书提议")):
        L.append(f"<div class='stat'><b>{_esc(val)}</b><span>{_esc(lab)}</span></div>")
    L.append("</div>")
    L.append(f"<section><h2>📊 总览</h2><p>章节 {s['chapters']} ｜ 句数 {s['sentence_total']} ｜ 未分类率 {s['unclassified_rate']*100:.1f}% ｜ 题材 {_esc(rep['book_profile']['genre'])}（{_esc(rep['book_profile']['genre_source'])}） ｜ 零专名违规 {s['zero_proper_name_violations']}</p>")
    L.append("<p class='note'>L2 自动添加的新手法/场景/反例/称谓/时间词只影响本书；跨书复现只生成 L1/L0 提议，不自动写通用层。</p></section>")
    # techniques
    L.append("<section><h2>🎭 手法分布</h2><table><thead><tr><th>ID</th><th>手法</th><th>命中</th><th>权重/反馈</th><th>来源</th><th>说明</th></tr></thead><tbody>")
    for t in rep["techniques"]:
        src = "<span class='pill auto'>自动L2</span>" if t["auto_added"] else "<span class='pill'>L0</span>"
        L.append(f"<tr><td>{_esc(t['id'])}</td><td>{_esc(t['name'])}</td><td>{t['hits']}</td><td>{t['weight']} · {_esc(t['feedback_status'])}</td><td>{src}</td><td>{_esc(t['desc'])}</td></tr>")
    L.append("</tbody></table></section>")
    # scenes
    L.append("<section><h2>🍚 场景分布</h2><table><thead><tr><th>ID</th><th>场景</th><th>命中</th><th>来源</th></tr></thead><tbody>")
    for sc in rep["scenes"]:
        L.append(f"<tr><td>{_esc(sc['id'])}</td><td>{_esc(sc['name'])}</td><td>{sc['hits']}</td><td>{'自动L2' if sc['auto_added'] else 'L0'}</td></tr>")
    L.append("</tbody></table></section>")
    # counterexamples
    L.append("<section><h2>🚫 反例命中</h2><table><thead><tr><th>ID</th><th>反例</th><th>命中</th><th>高频短语</th><th>来源</th></tr></thead><tbody>")
    for c in rep["counterexamples"]:
        L.append(f"<tr><td>{_esc(c['id'])}</td><td>{_esc(c['name'])}</td><td>{c['hits']}</td><td>{_esc('、'.join(c.get('patterns') or []))}</td><td>{'自动L2' if c['auto_added'] else 'L0'}</td></tr>")
    L.append("</tbody></table></section>")
    # samples
    L.append("<section><h2>🪞 25 格采样</h2><input id='q' type='search' placeholder='🔍 过滤手法/场景/原文/潜台词…'><div class='grid' id='samples'>")
    for x in rep["samples"]:
        L.append(f"<div class='sample'><h4>{_esc(x['id'])} · 第{_esc(x['chapter_no'])}章 · {_esc(x['technique_name'])} × {_esc(x['scene_name'])} <span class='tag'>{_esc(x['confidence'])}</span></h4>"
                 f"<p class='quote'>{_esc(x['quote'])}</p>"
                 f"<p><b>触发</b>：{_esc(x['trigger'])}</p><p><b>动作/物件</b>：{_esc(x['action'])} / {_esc(x['object'])}</p>"
                 f"<p><b>潜台词</b>：{_esc(x['subtext'])}</p><p class='note'>{_esc(x['why_human'])}</p></div>")
    if not rep["samples"]:
        L.append("<p class='note'>无高置信样本，已显式标缺口，不补造。</p>")
    L.append("</div></section>")
    # gaps
    L.append("<section><h2>🕳️ 缺口清单</h2>")
    if rep["gaps"]:
        L.append("<table><thead><tr><th>格</th><th>原因</th></tr></thead><tbody>")
        for g in rep["gaps"][:80]:
            L.append(f"<tr><td>{_esc(g['cell'])}</td><td>{_esc(g['reason'])}</td></tr>")
        L.append("</tbody></table>")
    else:
        L.append("<p>无缺口（25 格均有高置信样本）。</p>")
    L.append("</section>")
    # auto added
    L.append("<section><h2>🧬 自动添加到 L2 的候选</h2>")
    any_auto = False
    for k, items in (rep.get("auto_added") or {}).items():
        if not items:
            continue
        any_auto = True
        L.append(f"<h3 style='font-size:15px;color:#4b2f1c'>{_esc(k)}（{len(items)}）</h3><table><thead><tr><th>候选</th><th>次数</th><th>状态</th><th>复核</th></tr></thead><tbody>")
        for x in items[:40]:
            nm = x.get("name") or x.get("term") or x.get("pattern") or ""
            L.append(f"<tr><td>{_esc(nm)}</td><td>{_esc(x.get('count'))}</td><td><span class='pill auto'>{_esc(x.get('status'))}</span></td><td>待人工确认/驳回（learn record --module human_texture）</td></tr>")
        L.append("</tbody></table>")
    if not any_auto:
        L.append("<p class='note'>本次没有达到自动添加阈值的 L2 新候选。</p>")
    L.append("</section>")
    # proposals
    L.append("<section><h2>🌱 跨书晋升提议（不自动写 L0）</h2>")
    if rep.get("proposals"):
        L.append("<table><thead><tr><th>层级</th><th>类型</th><th>候选</th><th>复现书数</th></tr></thead><tbody>")
        for p in rep["proposals"]:
            L.append(f"<tr><td>{_esc(p['scope'].upper())}</td><td>{_esc(p['kind'])}</td><td>{_esc(p['name'])}</td><td>{p['book_count']}</td></tr>")
        L.append("</tbody></table><p class='note'>晋升：<code>human_texture.py promote &lt;deep-dive&gt; --scope l1 --apply --confirm-l1</code>（L0 需 --confirm-global）</p>")
    else:
        L.append("<p class='note'>暂无跨书复现达到阈值的候选项。</p>")
    L.append("</section>")
    L.append("<script>const q=document.getElementById('q');const cards=[...document.querySelectorAll('#samples .sample')];q.addEventListener('input',()=>{const v=q.value.trim().toLowerCase();cards.forEach(c=>{c.style.display=!v||c.textContent.toLowerCase().includes(v)?'':'none';});});</script>")
    L.append("</div></body></html>")
    return "\n".join(L)


def _load_map(target: str) -> Tuple[Dict[str, Any], Path]:
    p = Path(target).expanduser()
    deep = _deep_of(p, create=False)
    mp = p if p.is_file() else deep / "human-texture" / "human-texture-map.json"
    d = _read_json(mp, {})
    if not isinstance(d, dict) or not d:
        raise FileNotFoundError(f"找不到 human-texture-map.json：{mp}（先运行 scan）")
    return d, deep


def cmd_query(args: argparse.Namespace) -> int:
    rep, _ = _load_map(args.target)
    items = rep.get("samples") or []
    if args.technique:
        items = [x for x in items if args.technique in (str(x.get("technique_id")), str(x.get("technique_name")))]
    if args.scene:
        items = [x for x in items if args.scene in (str(x.get("scene_id")), str(x.get("scene_name")))]
    if args.chapter:
        items = [x for x in items if int(x.get("chapter_no") or 0) == int(args.chapter)]
    if args.json:
        print(json.dumps(items[: args.limit], ensure_ascii=False, indent=2))
    else:
        print(f"命中 {len(items)} 条（显示前 {min(len(items), args.limit)} 条）：")
        for x in items[: args.limit]:
            print(f"- {x['id']} 第{x['chapter_no']}章 {x['technique_name']}×{x['scene_name']}（{x['confidence']}）：「{x['quote']}」触发：{x['trigger']}")
    return 0


def cmd_promote(args: argparse.Namespace) -> int:
    deep = _deep_of(args.target)
    out = deep / "human-texture"
    prop_p = out / "proposals.json"
    prop = _read_json(prop_p, {}) or {}
    props = prop.get("proposals") or []
    if not props:
        print(f"没有可晋升的提议：{prop_p}")
        return 1
    scope = str(args.scope or "l1").lower()
    if scope not in ("l1", "l0"):
        print("scope 只支持 l1 或 l0")
        return 2
    if scope == "l0" and not args.confirm_global:
        print("拒绝：L0 全局晋升必须显式加 --confirm-global（且需跨书复现达标）")
        return 2
    if scope == "l1" and not args.confirm_l1 and not args.confirm_global:
        print("拒绝：L1 晋升必须显式加 --confirm-l1")
        return 2
    tax = _load_tax()
    th = tax.get("thresholds") or {}
    min_books = int(th.get("cross_book_l1_min_books" if scope == "l1" else "cross_book_l0_min_books") or (2 if scope == "l1" else 3))
    ctx = _load_context(deep)
    names = _proto_names(ctx)
    picked = []
    for p in props:
        if str(p.get("scope")) != scope and not (scope == "l1" and str(p.get("scope")) == "l1"):
            continue
        if int(p.get("book_count") or 0) < min_books:
            continue
        rule = p.get("proposed_rule") or {"id": p.get("id"), "name": p.get("name"), "cues": [p.get("name")]}
        hits = zero_proper_name_check(rule, names)
        if hits:
            print(f"跳过（L0 零专名检查失败：{hits}）：{p.get('name')}")
            continue
        picked.append(p)
    if not picked:
        print(f"没有满足 {scope.upper()} 晋升门槛（≥{min_books} 本）的提议。")
        return 1
    gp = cfg.ASSETS / "human-texture-learned.json"
    cur = _load_learned()
    stamp = now_bj().replace(":", "").replace("-", "")[:15]
    bak_dir = cfg.ASSETS / "backups"
    bak_dir.mkdir(exist_ok=True)
    bak = bak_dir / f"human-texture-learned.{stamp}.json"
    if gp.is_file():
        shutil.copy2(gp, bak)
    if not args.apply:
        print(f"预览（未加 --apply）：将晋升 {len(picked)} 条到 {scope.upper()}；备份将写入 {bak}")
        for p in picked:
            print(f"  - {p['kind']} {p['name']}（{p['book_count']} 本）")
        return 0
    cur["version"] = int(cur.get("version") or 0) + 1
    cur["updated_at"] = now_bj()
    cur.setdefault("entries", [])
    for p in picked:
        cur["entries"].append({
            "version": cur["version"], "scope": scope, "kind": p.get("kind"),
            "name": p.get("name"), "rule": p.get("proposed_rule") or {"id": p.get("id"), "name": p.get("name")},
            "book_count": p.get("book_count"), "source_project": str(deep.parent if deep.name == "deep-dive" else deep),
            "note": args.note or "", "promoted_at": now_bj(),
        })
    gp.write_text(json.dumps(cur, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    clp = cfg.ASSETS / "asset-changelog.json"
    cl = _read_json(clp, []) or []
    if isinstance(cl, list):
        cl.append({"asset": "human-texture-learned.json", "version": cur["version"], "changed_at": now_bj(),
                   "reason": args.note or f"promote {scope}"})
        clp.write_text(json.dumps(cl, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"已晋升 {len(picked)} 条到 {scope.upper()}（learned version {cur['version']}）：{gp}")
    print(f"备份：{bak}")
    return 0


def cmd_rollback(args: argparse.Namespace) -> int:
    bak = Path(args.backup).expanduser()
    if not bak.is_file():
        print(f"找不到备份：{bak}")
        return 1
    gp = cfg.ASSETS / "human-texture-learned.json"
    shutil.copy2(bak, gp)
    print(f"已回滚：{gp} ← {bak}")
    return 0


def add_human_texture_subparser(parser: argparse.ArgumentParser) -> None:
    sub = parser.add_subparsers(dest="human_texture_cmd", required=True)
    ps = sub.add_parser("scan", help="扫描全书：L0/L1/L2 人情味拆解、25格采样、L2 自动添加、跨书提议")
    ps.add_argument("source", help="源小说 txt 或目录")
    ps.add_argument("--out", required=True, help="项目目录或 deep-dive 目录")
    ps.add_argument("--cards", default="", help="人工卡目录（默认 human-texture/cards）")
    ps.add_argument("--max-samples", type=int, default=0, help="最大采样数（默认 25）")
    ps.add_argument("--json", action="store_true")
    ps.set_defaults(func=cmd_scan)
    pq = sub.add_parser("query", help="查询采样")
    pq.add_argument("target", help="项目目录、deep-dive 或 human-texture-map.json")
    pq.add_argument("--technique", default="")
    pq.add_argument("--scene", default="")
    pq.add_argument("--chapter", type=int, default=0)
    pq.add_argument("--limit", type=int, default=20)
    pq.add_argument("--json", action="store_true")
    pq.set_defaults(func=cmd_query)
    pp = sub.add_parser("promote", help="将跨书提议晋升到 L1/L0（需显式确认）")
    pp.add_argument("target", help="项目目录或 deep-dive")
    pp.add_argument("--scope", choices=("l1", "l0"), default="l1")
    pp.add_argument("--apply", action="store_true")
    pp.add_argument("--confirm-l1", action="store_true")
    pp.add_argument("--confirm-global", action="store_true")
    pp.add_argument("--note", default="")
    pp.set_defaults(func=cmd_promote)
    pr = sub.add_parser("rollback", help="回滚 learned 规则资产")
    pr.add_argument("--backup", required=True)
    pr.set_defaults(func=cmd_rollback)


def dispatch_human_texture(args: argparse.Namespace) -> int:
    return int(getattr(args, "func", lambda a: 1)(args) or 0)


def cmd_scan(args: argparse.Namespace) -> int:
    rep = scan(args.source, args.out, cards_path=args.cards, max_samples=args.max_samples)
    if args.json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    else:
        s = rep["summary"]
        print(f"人情味拆解完成：{rep['outputs']['json']}")
        print(f"章节 {s['chapters']}｜正例 {s['candidate_positive']}｜高置信 {s['high_confidence']}｜采样 {s['samples']}｜缺口 {s['gaps']}")
        print(f"L2 自动添加：{s['auto_added']}｜跨书提议：{s['proposals']}｜零专名违规：{s['zero_proper_name_violations']}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="人情味拆解：L0 通用手法 + L1 题材包 + L2 单书自动进化")
    p.add_argument("--version", action="version", version=VERSION)
    sub = p.add_subparsers(dest="cmd", required=True)
    ps = sub.add_parser("scan", help="扫描全书")
    ps.add_argument("source")
    ps.add_argument("--out", required=True)
    ps.add_argument("--cards", default="")
    ps.add_argument("--max-samples", type=int, default=0)
    ps.add_argument("--json", action="store_true")
    ps.set_defaults(func=cmd_scan)
    pq = sub.add_parser("query", help="查询采样")
    pq.add_argument("target")
    pq.add_argument("--technique", default="")
    pq.add_argument("--scene", default="")
    pq.add_argument("--chapter", type=int, default=0)
    pq.add_argument("--limit", type=int, default=20)
    pq.add_argument("--json", action="store_true")
    pq.set_defaults(func=cmd_query)
    pp = sub.add_parser("promote", help="晋升跨书提议")
    pp.add_argument("target")
    pp.add_argument("--scope", choices=("l1", "l0"), default="l1")
    pp.add_argument("--apply", action="store_true")
    pp.add_argument("--confirm-l1", action="store_true")
    pp.add_argument("--confirm-global", action="store_true")
    pp.add_argument("--note", default="")
    pp.set_defaults(func=cmd_promote)
    pr = sub.add_parser("rollback", help="回滚 learned 资产")
    pr.add_argument("--backup", required=True)
    pr.set_defaults(func=cmd_rollback)
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except FileNotFoundError as e:
        print(f"错误：{e}")
        return 1
    except Exception as e:  # noqa: BLE001
        print(f"错误：{type(e).__name__}: {e}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())