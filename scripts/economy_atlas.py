#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
economy_atlas.py — 物价与交易拆解（拆解侧 P1，v3.21.0）

从对标小说 txt / 目录自动抽取：
- 货币单位与出现频次（内置词表 + 自动发现未知单位）
- 价格条目（药品/食物/工钱/赋税/债务/修炼资源/住宿出行/其他）
- 收入/工钱条目
- 交易候选流水（收入/支出/还账/赊借/标价）
- 债务/赊账线索
- 购买力比值（工钱中位数 ÷ 常见价格中位数，同单位才计算）

通用规则层零专名；支持人工卡覆盖（economy/cards/*.json）。
输出：economy/economy-map.json、economy-map.md、economy.html、economy-brief.md、
      economy/prices.json、economy/transactions.jsonl、cards/economy-card.template.json
"""
from __future__ import annotations

import argparse
import html as _html
import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import book_scan as bs
import config_loader as cfg
import world_atlas as wa

VERSION = "3.21.0"
SCHEMA = "novel-style-forge/economy-map@1"


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------
_DIGITS = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5,
           "六": 6, "七": 7, "八": 8, "九": 9}
_UNITS = {"十": 10, "百": 100, "千": 1000}


def cn_to_num(s: str) -> Optional[float]:
    """中文/阿拉伯数字转数值；支持小数与常见口语。"""
    s = (s or "").strip().replace(",", "").replace("，", "")
    if not s:
        return None
    try:
        if re.fullmatch(r"\d+(?:\.\d+)?", s):
            return float(s)
    except Exception:
        return None
    total = 0
    section = 0
    number = 0
    for ch in s:
        if ch in _DIGITS:
            number = _DIGITS[ch]
        elif ch in _UNITS:
            unit = _UNITS[ch]
            if number == 0:
                number = 1
            section += number * unit
            number = 0
        elif ch == "万":
            section = (section + number) * 10000
            total += section
            section = 0
            number = 0
        elif ch == "亿":
            section = (section + number) * 100000000
            total += section
            section = 0
            number = 0
        else:
            return None
    total += section + number
    return float(total) if total > 0 else None


def _num_text(v: float) -> str:
    if v is None:
        return ""
    if abs(v - round(v)) < 1e-9:
        return str(int(round(v)))
    return f"{v:.2f}".rstrip("0").rstrip(".")


def _load_json(path: Path) -> Dict[str, Any]:
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return d if isinstance(d, dict) else {}


def _load_taxonomy() -> Dict[str, Any]:
    p = Path(__file__).resolve().parent.parent / "assets" / "economy-taxonomy.json"
    tax = _load_json(p)
    if not tax:
        tax = {"currencies": [], "categories": [], "transaction_cues": {}, "debt_cues": [],
               "income_cues": [], "price_cues": [], "quantity_suffixes": [], "item_stopwords": []}
    learned = _load_json(Path(__file__).resolve().parent.parent / "assets" / "economy-learned.json")
    currencies = list(tax.get("currencies") or [])
    known = {c.get("unit") for c in currencies}
    for c in learned.get("currencies") or []:
        if isinstance(c, dict) and c.get("unit") and c.get("unit") not in known:
            currencies.append(c)
            known.add(c.get("unit"))
    categories = list(tax.get("categories") or [])
    cat_ids = {c.get("id") for c in categories}
    for c in learned.get("categories") or []:
        if isinstance(c, dict) and c.get("id") and c.get("id") not in cat_ids:
            categories.append(c)
            cat_ids.add(c.get("id"))
    tax["currencies"] = currencies
    tax["categories"] = categories
    return tax


def _load_local_taxonomy(deep: Path) -> Dict[str, Any]:
    return _load_json(deep / "economy" / "taxonomy-local.json")


def _save_local_taxonomy(deep: Path, local: Dict[str, Any]) -> None:
    out = deep / "economy"
    out.mkdir(parents=True, exist_ok=True)
    (out / "taxonomy-local.json").write_text(json.dumps(local, ensure_ascii=False, indent=2), encoding="utf-8")


def _load_characters(deep: Path) -> List[Tuple[str, str]]:
    """返回 (名字/别名, 正名) 列表，按长度降序。"""
    chs = _load_json(deep / "characters" / "characters.json").get("characters") or []
    out: List[Tuple[str, str]] = []
    for c in chs:
        if not isinstance(c, dict):
            continue
        nm = str(c.get("name") or "").strip()
        if not nm:
            continue
        out.append((nm, nm))
        for a in c.get("aliases") or []:
            a = str(a).strip()
            if len(a) >= 2:
                out.append((a, nm))
    out.sort(key=lambda x: -len(x[0]))
    return out


# ---------------------------------------------------------------------------
# 抽取
# ---------------------------------------------------------------------------
def _currency_alternation(currencies: List[Dict[str, Any]]) -> Tuple[List[Tuple[str, str]], Dict[str, str]]:
    """返回 (alias/unit -> canonical 列表按长度降序, alias->canonical 映射)。"""
    pairs: List[Tuple[str, str]] = []
    alias_map: Dict[str, str] = {}
    for c in currencies:
        unit = str(c.get("unit") or "").strip()
        if not unit:
            continue
        al = [unit] + [str(x).strip() for x in (c.get("aliases") or []) if str(x).strip()]
        for a in al:
            if a and a not in alias_map:
                alias_map[a] = unit
                pairs.append((a, unit))
    pairs.sort(key=lambda x: -len(x[0]))
    return pairs, alias_map


def _build_amount_regex(currencies: List[Dict[str, Any]]) -> Optional[re.Pattern]:
    pairs, _ = _currency_alternation(currencies)
    if not pairs:
        return None
    unit_alt = "|".join(re.escape(a) for a, _ in pairs)
    num = r"[0-9零〇一二两三四五六七八九十百千万]+(?:\.[0-9]+)?"
    return re.compile(rf"(?P<num>{num})\s*(?:多|余)?\s*(?P<unit>{unit_alt})")


_DISCOVER_STOP_CHARS = set("块颗枚粒些点个件张把只条座堆片团滴缕道声眼面天人午早晚品小大黑星心边并连男女这那一二三四五六七八九十百千万亿几半多好差快慢根种级圣火阵")
_DISCOVER_CTX = ("买", "卖", "花", "付", "收", "赚", "欠", "还", "价", "工钱", "月钱", "赏", "要", "值", "换")


def _discover_unknown_units(text_by_ch: List[Tuple[int, str, str]], known_aliases: set) -> Counter:
    """自识别未知货币单位（保守）：数字 + 币/晶/石类单位；需跨 >=2 章、>=3 次且有交易语境。"""
    rx = re.compile(r"(?:[0-9零〇一二两三四五六七八九十百千万]+)\s*(?P<unit>[\u4e00-\u9fff]{1,2}(?:币|晶|石))")
    occ: Counter = Counter()
    chs: Dict[str, set] = defaultdict(set)
    for no, _title, text in text_by_ch:
        sents = wa._split_sentences(text) or [text]
        for sent in sents:
            ctx_ok = any(c in sent for c in _DISCOVER_CTX)
            if not ctx_ok:
                continue
            for m in rx.finditer(sent):
                u = m.group("unit")
                if u in known_aliases or len(u) < 2 or len(u) > 3:
                    continue
                # 2 字单位（仙石/玄石/神晶）或 3 字且以“币”结尾；其余视为数字/量词粘连噪声
                if len(u) == 3 and not u.endswith("币"):
                    continue
                if len(u) == 2 and u[0] in _DISCOVER_STOP_CHARS:
                    continue
                if any(ch in _DISCOVER_STOP_CHARS for ch in u):
                    continue
                if u.endswith(("币", "晶", "石")) and u not in ("钱币", "纸币", "硬币", "宝石", "玉石", "矿石", "石头", "晶石", "灵石"):
                    occ[u] += 1
                    chs[u].add(no)
    found = Counter({u: n for u, n in occ.items() if n >= 3 and len(chs[u]) >= 2})
    return found


def _valid_amount_match(sentence: str, m: re.Match, val: float, raw_num: str, raw_unit: str,
                        unit: str, tax: Dict[str, Any]) -> bool:
    """过滤歧义匹配：块/两/钱/文 需看后文与语境，避免把时间、量词、成语当金额。"""
    end = m.end()
    nxt = sentence[end:end + 1]
    if unit == "元" and raw_unit == "块":
        # “一块石头/一块地/一块肉”不是钱；句末或后跟动词/助词才是钱
        if nxt and nxt in "石小大肉布地糖饼馒头柴煤炭木头铁铜金银玉器皿家具房子车船":
            return False
        if nxt and nxt not in "，。！？；：、,.!?;:”’）)》】 \t\n" and nxt not in "买花卖付给收赚要多余左右就都也了的话吧呢啊上中里":
            return False
        if not nxt:
            return True
        if nxt in "，。！？；：、,.!?;:”’）)》】 \t\n":
            return True
        return any(c in sentence for c in ("钱", "买", "卖", "花", "付", "收", "赚", "值", "要", "工钱", "工资"))
    if unit == "两":
        if nxt in "个天次年下只条张边旁头手脚侧者三四五六七八九十百千万枚颗粒件把瓶碗份次人":
            return False
        if not any(c in sentence for c in ("银", "钱", "价", "买", "卖", "付", "花", "收", "工钱", "月钱", "赏", "欠", "还", "赚", "值", "文", "铜", "黄金")):
            return False
        if raw_num.endswith(("三", "两", "几", "半")) and nxt in "个天次人":
            return False
        return True
    if unit == "钱":
        # “三钱药量”与“一百钱”区分：需货币/交易语境
        if any(c in sentence for c in ("文银", "铜", "银子", "银两", "工钱", "月钱", "赏钱", "欠钱", "还钱", "赚钱", "花钱", "付钱", "收钱", "价钱")):
            return True
        if nxt and nxt in "银":
            return True
        return False
    if unit == "文":
        if any(x in sentence for x in ("一文不值", "分文不值", "不值一文", "文钱不值")):
            return False
        return True
    return True


_AMBIG_CUE_SUBSTR = {
    "面": ["面前", "面子", "见面", "面对", "面向", "面色", "上面", "下面", "前面", "后面", "里面", "外面", "方面", "全面", "局面", "场面", "体面", "表面", "地面", "路面", "水面", "页面", "版面", "画面", "一面", "两面", "三面", "四面", "四面八方"],
    "散": ["散步", "散开", "散落", "散修", "散仙", "散漫", "散心", "散伙", "解散", "消散", "四散", "散乱", "零散"],
    "丹": ["丹田", "丹房", "丹青", "丹阳", "丹凤"],
    "房": ["房东", "房客", "厨房", "药房", "库房"],
    "车": ["车站", "车夫", "马车", "车子", "车辆"],
}
_AMBIG_ALLOW_SUBSTR = {
    "面": ["面条", "面粉", "一碗面", "碗面", "吃面", "买面", "卖面", "面钱", "牛肉面", "阳春面", "面馆"],
    "房": ["房间", "房租", "房钱", "买房", "租房", "住房", "房子"],
    "车": ["车费", "车钱", "租车", "买车", "卖车", "打车", "坐车", "开车"],
}


def _count_cue(text: str, cue: str) -> int:
    if not cue:
        return 0
    t = text
    ex = _AMBIG_CUE_SUBSTR.get(cue, [])
    if ex:
        allow = _AMBIG_ALLOW_SUBSTR.get(cue, [])
        # 若命中允许短语，直接认为命中一次；否则剔除排除短语后再数
        if any(a in t for a in allow):
            return 1
        for p in ex:
            t = t.replace(p, "□" * len(p))
    return t.count(cue)


def _classify_category(sentence: str, categories: List[Dict[str, Any]]) -> Tuple[str, str]:
    """按线索命中打分；长线索权重更高，歧义单字线索做短语剔除。"""
    best_id = "other"
    best_score = 0
    best_cue = ""
    for c in categories:
        cid = str(c.get("id") or "other")
        score = 0
        cue_hit = ""
        for cue in c.get("cues") or []:
            cue = str(cue)
            if not cue:
                continue
            n = _count_cue(sentence, cue)
            if n:
                score += n * (1 + 0.8 * len(cue))
                if len(cue) > len(cue_hit):
                    cue_hit = cue
        if score > best_score:
            best_score = score
            best_id = cid
            best_cue = cue_hit
    return best_id, best_cue


def _strip_item(s: str, stopwords: List[str]) -> str:
    s = re.sub(r"[^\u4e00-\u9fff]", "", s)
    s = re.sub(r"^[他她它我你你们这那买卖花要给收付值吃喝酒住拿去请出进来到往回上下里中外前后大小几个每都又再还只才就也都很太更最]+", "", s)
    for w in stopwords:
        if s.startswith(w):
            s = s[len(w):]
    s = s.strip("的了个着过吧呢啊呀嘛那这")
    return s


_BAD_LABEL_WORDS = ("应该", "好几", "不到", "最多", "至少", "左右", "差不多", "已经", "可以", "需要", "一共", "总共",
                    "什么", "怎么", "多少", "这样", "那样", "这里", "那里", "这个", "那个", "我们", "你们", "他们",
                    "自己", "现在", "时候", "甚至", "从口袋", "走到", "掏出", "所谓", "扫码", "象征", "开启",
                    "时间加速", "混沌塔", "帮工", "矿工", "一天", "一个月", "个月", "一斤", "多重", "连本带利",
                    "看见", "里面", "够", "像切", "剑光",
                    "漂亮", "好看", "精致", "华丽", "不错", "普通", "简单", "破旧", "崭新", "干净")


def _bad_label(label: str) -> bool:
    lab = re.sub(r"[^\u4e00-\u9fff]", "", label or "")
    if not lab or len(lab) > 10 or len(lab) < 2:
        return True
    if any(w in lab for w in _BAD_LABEL_WORDS):
        return True
    if lab[0] in "但而就又也还却只才世曾加说至再仅共需花值卖买付收赚拿要能会可刚匹" or lab[-1] in "就都也":
        return True
    if any(ch in lab for ch in "的了是在有这那我你他她它"):
        return True
    if re.search(r"[一二两三四五六七八九十百千万几半][套身件双张把条只头副款种个份杯碗瓶匹包次斤斗石坛壶剂顿枚颗盒人天月]", lab):
        return True
    return False


def _extract_item_label(sentence: str, m_start: int, m_end: int, category: str,
                        cue: str, tax: Dict[str, Any]) -> Tuple[str, bool]:
    """返回 (label, named)。named=False 表示没抽出具体名，只进未具名金额桶，不进价格表。"""
    stopwords = [str(x) for x in (tax.get("item_stopwords") or [])]
    suffixes = sorted([str(x) for x in (tax.get("quantity_suffixes") or [])], key=len, reverse=True)
    window_before = sentence[max(0, m_start - 24):m_start]
    window_after = sentence[m_end:min(len(sentence), m_end + 16)]
    if suffixes:
        suf_alt = "|".join(re.escape(x) for x in suffixes)
        mm = list(re.finditer(rf"([\u4e00-\u9fff]{{1,8}}?)({suf_alt})", window_before))
        for m2 in reversed(mm):
            head = _strip_item(m2.group(1), stopwords)
            if len(head) > 5:
                head = head[-5:]
            label = f"{head}{m2.group(2)}"
            if not head or re.fullmatch(r"[一二两三四五六七八九十百千0-9]+", head) or _bad_label(label):
                continue
            return label, True
        mm = list(re.finditer(rf"({suf_alt})([\u4e00-\u9fff]{{1,4}})", window_after))
        for m2 in mm:
            tail = _strip_item(m2.group(2), stopwords)[:4]
            label = f"{m2.group(1)}{tail}"
            if tail and not _bad_label(label):
                return label, True
    if cue and category not in ("other",) and not _bad_label(cue):
        return cue, True
    if category == "wage":
        for c in tax.get("income_cues") or []:
            if c in sentence and not _bad_label(str(c)):
                return str(c), True
        return "工钱", True
    # 尝试抽金额前的名词（如“鸡蛋值十元”“买药花了三百元”）
    before = sentence[max(0, m_start - 16):m_start]
    before = re.split(r"[，。！？；：、,.!?;:”’）)》】\s“”‘’\"']", before)[-1]
    before = re.sub(r"(值|价值|要|卖|买|花|付|给|收|赚|需|一共|总共|大约|将近|至少|最多|差不多|是|为|了|的|得|才|只|就|都|也|还|用|花了|掏|出|拿了|拿|刷|转|奖|罚|赔|挣|省|攒|欠|借|收你|给你|要你|卖你|收我|给我)+$", "", before)
    noun = _strip_item(before, stopwords)
    noun = re.sub(r"^[0-9零〇一二两三四五六七八九十百千万几半]+", "", noun)[:5]
    noun_suffixes = [str(x) for x in (tax.get("item_noun_suffixes") or [])]
    if noun and not _bad_label(noun) and (not noun_suffixes or any(noun.endswith(x) for x in noun_suffixes)):
        return noun, True
    cat_names = {str(c.get("id")): str(c.get("name")) for c in (tax.get("categories") or [])}
    return cat_names.get(category, category or "其他"), False


def _transaction_kind(sentence: str, tax: Dict[str, Any]) -> Tuple[str, str]:
    cues = tax.get("transaction_cues") or {}
    def hit(kind: str) -> str:
        for cue in cues.get(kind) or []:
            if cue and cue in sentence:
                return str(cue)
        return ""
    repay = hit("repay")
    if repay:
        return "repay", repay
    borrow = hit("borrow")
    if borrow:
        return "borrow", borrow
    income = hit("income")
    if income:
        return "income", income
    expense = hit("expense")
    if expense:
        return "expense", expense
    transfer = hit("transfer")
    if transfer:
        return "transfer", transfer
    for cue in tax.get("price_cues") or []:
        if cue and cue in sentence:
            return "price_quote", str(cue)
    return "mention", ""


def _find_actor(sentence: str, chars: List[Tuple[str, str]]) -> str:
    for name, canon in chars:
        if len(name) >= 2 and name in sentence:
            return canon
    return ""


def _find_counterparty(sentence: str, stopwords: List[str]) -> str:
    rx = re.compile(r"([\u4e00-\u9fff]{1,6}(?:堂|铺|楼|阁|店|庄|坊|行|宗|门|派|院|局|号|府))")
    bad = {"这个", "那个", "什么", "这里", "那里", "我们", "你们", "他们", "自己", "人家", "掌柜", "东家"}
    for m in rx.finditer(sentence):
        w = m.group(1)
        if w in bad or any(w.startswith(b) for b in stopwords):
            continue
        # 去掉前面的动词/介词
        w2 = re.sub(r"^[在去到从向给找见遇和跟与同被把将对于左右]+", "", w)
        if len(w2) >= 2:
            return w2
    return ""


def _read_cards(deep: Path, cards_arg: str = "") -> List[Dict[str, Any]]:
    base = Path(cards_arg).expanduser() if cards_arg else deep / "economy" / "cards"
    cards: List[Dict[str, Any]] = []
    if base.is_file():
        files = [base]
    elif base.is_dir():
        files = sorted(base.glob("*.json"))
    else:
        files = []
    for f in files:
        if f.name.endswith(".template.json") or f.name == "economy-card.template.json":
            continue
        d = _load_json(f)
        if not d:
            continue
        if isinstance(d.get("cards"), list):
            cards.extend([x for x in d["cards"] if isinstance(x, dict)])
        elif d.get("name") or d.get("label"):
            cards.append(d)
    return cards


def _chapter_excerpt(text: str, n: int) -> str:
    t = re.sub(r"\s+", " ", text or "").strip()
    return t if len(t) <= n else t[:n - 1] + "…"


def scan(source: str, out_dir: str, cards_path: str = "", max_prices: int = 80,
         max_transactions: int = 300, max_debts: int = 120) -> Dict[str, Any]:
    deep = cfg.deep_dir_of(out_dir)
    out = deep / "economy"
    out.mkdir(parents=True, exist_ok=True)
    tax = _load_taxonomy()
    local_tax = _load_local_taxonomy(deep)
    # 合并本书自动学到的单位
    currencies = list(tax["currencies"])
    known_units = {str(c.get("unit") or "") for c in currencies}
    known_aliases = set()
    for c in currencies:
        for a in [c.get("unit")] + list(c.get("aliases") or []):
            if a:
                known_aliases.add(str(a))
    for c in local_tax.get("currencies") or []:
        if isinstance(c, dict) and c.get("unit") and c.get("unit") not in known_units:
            c = dict(c)
            c["auto_discovered"] = True
            currencies.append(c)
            known_units.add(c["unit"])
            known_aliases.add(c["unit"])

    files, raw_chapters = bs.load_book([source])
    if not raw_chapters:
        raise ValueError("未读到任何章节")
    chapters: List[Dict[str, Any]] = []
    for i, ch in enumerate(raw_chapters, 1):
        no = wa._to_int(ch.get("chapter_no"), 0) or i
        chapters.append({"chapter_no": no, "seq_no": i, "title": ch.get("title") or f"第{no}章",
                         "text": ch.get("text") or ""})
    chapters.sort(key=lambda x: (x["chapter_no"], x["seq_no"]))
    text_by_ch = [(c["chapter_no"], c["title"], c["text"]) for c in chapters]

    # 自动发现未知单位（先落盘到本书 taxonomy-local，后续可复用）
    discovered = _discover_unknown_units(text_by_ch, known_aliases)
    if discovered:
        loc = dict(local_tax)
        loc_units = {str(c.get("unit")) for c in (loc.get("currencies") or []) if isinstance(c, dict)}
        loc_cur = list(loc.get("currencies") or [])
        for u, n in discovered.most_common(8):
            if u not in known_units and u not in loc_units:
                loc_cur.append({"unit": u, "aliases": [], "auto_discovered": True, "discovered_count": n})
                loc_units.add(u)
                known_units.add(u)
                known_aliases.add(u)
                currencies.append({"unit": u, "aliases": [], "auto_discovered": True})
        loc["currencies"] = loc_cur
        loc["schema"] = "novel-style-forge/economy-taxonomy-local@1"
        _save_local_taxonomy(deep, loc)

    pairs, alias_map = _currency_alternation(currencies)
    amount_rx = _build_amount_regex(currencies)
    chars = _load_characters(deep)
    categories = tax.get("categories") or []
    stopwords = [str(x) for x in (tax.get("item_stopwords") or [])]
    debt_cues = [str(x) for x in (tax.get("debt_cues") or []) if x]
    income_cues = [str(x) for x in (tax.get("income_cues") or []) if x]
    max_sent = int(tax.get("max_sentence_chars") or 160)

    curr_occ: Counter = Counter()
    curr_first: Dict[str, int] = {}
    curr_last: Dict[str, int] = {}
    curr_examples: Dict[str, List[str]] = defaultdict(list)
    mentions: List[Dict[str, Any]] = []
    txns: List[Dict[str, Any]] = []
    debts: List[Dict[str, Any]] = []
    total_sentences = 0

    if amount_rx:
        for no, title, text in text_by_ch:
            sents = wa._split_sentences(text) or [text]
            for si, sent in enumerate(sents, 1):
                sent = sent.strip()
                if not sent or len(sent) > 600:
                    continue
                total_sentences += 1
                matches = list(amount_rx.finditer(sent))
                if not matches:
                    continue
                # 一句里同类金额只取一次（避免同一句多个重复记账），但保留不同金额
                seen_in_sent = set()
                for m in matches:
                    raw_num = m.group("num")
                    raw_unit = m.group("unit")
                    val = cn_to_num(raw_num)
                    if val is None or val <= 0 or val > 1e12:
                        continue
                    unit = alias_map.get(raw_unit, raw_unit)
                    if not _valid_amount_match(sent, m, val, raw_num, raw_unit, unit, tax):
                        continue
                    key_sent = (unit, float(val), m.start())
                    if key_sent in seen_in_sent:
                        continue
                    seen_in_sent.add(key_sent)
                    curr_occ[unit] += 1
                    curr_first.setdefault(unit, no)
                    curr_last[unit] = no
                    if len(curr_examples[unit]) < 3:
                        curr_examples[unit].append(_chapter_excerpt(sent, 90))

                    # 以逗号/分号/冒号为界取金额所在小句，避免一句多笔金额互相污染
                    clause_start = 0
                    for bi in range(m.start() - 1, -1, -1):
                        if sent[bi] in "，,；;：:":
                            clause_start = bi + 1
                            break
                    clause_end = len(sent)
                    for ei in range(m.end(), len(sent)):
                        if sent[ei] in "，,；;：:":
                            clause_end = ei
                            break
                    clause = sent[clause_start:clause_end]
                    local_start = m.start() - clause_start
                    local_end = m.end() - clause_start

                    cat, cue = _classify_category(clause, categories)
                    # 工钱/收入类优先按收入线索定类
                    if any(c in clause for c in income_cues) and cat == "other":
                        cat = "wage"
                    label, named = _extract_item_label(clause, local_start, local_end, cat, cue, tax)
                    if label == unit or any(u and u in label for u in known_units) or label in ("欠", "借", "赊", "还", "还账", "清账", "债", "利息", "定钱", "押金"):
                        named = False
                    kind, verb = _transaction_kind(clause, tax)
                    # 工钱句子默认视为收入（还账/赊借除外）
                    if cat == "wage" and kind not in ("repay", "borrow"):
                        kind = "income"
                    actor = _find_actor(clause, chars) or _find_actor(sent, chars)
                    counterparty = _find_counterparty(clause, stopwords)
                    is_debt = bool(any(c in clause for c in debt_cues) or kind in ("borrow", "repay"))
                    rec = {
                        "chapter": no,
                        "chapter_title": title,
                        "sentence_index": si,
                        "sentence": _chapter_excerpt(sent, max_sent),
                        "clause": _chapter_excerpt(clause, max_sent),
                        "value": float(val),
                        "unit": unit,
                        "raw_unit": raw_unit,
                        "category": cat,
                        "label": label,
                        "named": named,
                        "kind": kind,
                        "verb_cue": verb,
                        "actor": actor,
                        "counterparty": counterparty,
                        "is_income": bool(cat == "wage" or kind == "income"),
                        "is_debt": is_debt,
                    }
                    mentions.append(rec)

                    if is_debt:
                        direction = "repay" if kind == "repay" or any(k in clause for k in ("还账", "还钱", "还清", "还债", "还上", "归还", "奉还", "清账", "结账", "清旧账", "结清")) else (
                            "borrow" if kind == "borrow" or any(c in clause for c in ("借", "赊", "欠")) else "debt")
                        debts.append({
                            "id": "",
                            "chapter": no, "chapter_title": title,
                            "sentence": rec["sentence"],
                            "value": float(val), "unit": unit,
                            "direction": direction,
                            "category": cat, "label": label,
                            "actor": actor, "counterparty": counterparty,
                            "verb_cue": verb,
                        })
                    # 交易候选：有交易/债务线索，或工钱收入，或至少 price_cue
                    if kind not in ("mention",) or is_debt:
                        txns.append({
                            "id": "",
                            "chapter": no, "chapter_title": title,
                            "sentence": rec["sentence"],
                            "value": float(val), "unit": unit,
                            "kind": kind,
                            "direction": ("income" if rec["is_income"] else
                                          ("expense" if kind in ("expense", "transfer") else
                                           ("repay" if kind == "repay" else
                                            ("borrow" if kind == "borrow" else "quote")))),
                            "category": cat, "label": label,
                            "actor": actor, "counterparty": counterparty,
                            "confidence": ("high" if verb and kind != "price_quote" else ("medium" if kind != "mention" else "low")),
                        })

    # 人工卡覆盖
    cards = _read_cards(deep, cards_path)
    manual_prices: List[Dict[str, Any]] = []
    for i, c in enumerate(cards, 1):
        name = str(c.get("name") or c.get("label") or "").strip()
        val = c.get("value", c.get("price"))
        try:
            val = float(val) if val is not None and str(val).strip() != "" else None
        except Exception:
            val = None
        if not name or val is None:
            continue
        manual_prices.append({
            "name": name,
            "category": str(c.get("category") or "other"),
            "unit": str(c.get("unit") or "文"),
            "value": val, "range": [val, val], "count": 1,
            "chapters": [int(c.get("chapter") or 0)] if c.get("chapter") else [],
            "examples": [str(c.get("note") or "人工卡")],
            "source": "manual_card",
            "confidence": "manual",
            "id": str(c.get("id") or f"pm_{i:04d}"),
        })

    # 汇总价格条目（按 label+unit 分组；未具名金额单独统计）
    groups: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    misc_groups: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for m in mentions:
        if m.get("named"):
            groups[(m["label"], m["unit"])].append(m)
        else:
            misc_groups[m["unit"]].append(m)
    prices: List[Dict[str, Any]] = []
    for (label, unit), items in groups.items():
        vals = sorted(x["value"] for x in items)
        med = float(statistics.median(vals))
        cats = Counter(x["category"] for x in items)
        cat = cats.most_common(1)[0][0] if cats else "other"
        chapters_hit = sorted({x["chapter"] for x in items})
        examples = []
        for x in items[: int(tax.get("max_examples_per_item") or 6)]:
            if x["sentence"] not in examples:
                examples.append(x["sentence"])
        prices.append({
            "name": label, "category": cat, "unit": unit,
            "value": med, "min": min(vals), "max": max(vals),
            "range": [min(vals), max(vals)],
            "count": len(items),
            "chapters": chapters_hit[:40],
            "chapter_first": chapters_hit[0] if chapters_hit else 0,
            "chapter_last": chapters_hit[-1] if chapters_hit else 0,
            "examples": examples,
            "source": "auto_extract",
            "confidence": "high" if len(items) >= 2 else "candidate",
            "kind": "income" if cat == "wage" else "price",
        })
    # 未具名金额（只给统计，不污染价格表）
    misc_amounts: List[Dict[str, Any]] = []
    for unit, items in misc_groups.items():
        vals = sorted(x["value"] for x in items)
        ex: List[str] = []
        for x in items[:4]:
            if x["sentence"] not in ex:
                ex.append(x["sentence"])
        misc_amounts.append({
            "unit": unit, "count": len(items),
            "min": min(vals), "max": max(vals),
            "median": float(statistics.median(vals)),
            "examples": ex,
        })
    misc_amounts.sort(key=lambda x: -x["count"])
    # 合并人工卡（同名同单位覆盖）
    manual_keys = {(p["name"], p["unit"]) for p in manual_prices}
    prices = [p for p in prices if (p["name"], p["unit"]) not in manual_keys]
    prices.extend(manual_prices)
    prices.sort(key=lambda p: (0 if p.get("source") == "manual_card" else 1, -p["count"], p["name"]))
    prices = prices[:max_prices]
    for i, p in enumerate(prices, 1):
        p["id"] = p.get("id") or f"p_{i:04d}"

    # 收入条目（人工卡的 wage 也纳入）
    incomes = [p for p in prices if p.get("kind") == "income" or p.get("category") == "wage"]
    # 交易候选去重、编号
    # 同一句同值同单位只保留一条
    seen_tx = set()
    dedup_tx: List[Dict[str, Any]] = []
    for t in txns:
        k = (t["chapter"], t["sentence"], t["value"], t["unit"], t["kind"])
        if k in seen_tx:
            continue
        seen_tx.add(k)
        dedup_tx.append(t)
    # 若超过上限，按章均衡保留（简单截前 N 并标注 total）
    total_tx = len(dedup_tx)
    dedup_tx = dedup_tx[:max_transactions]
    for i, t in enumerate(dedup_tx, 1):
        t["id"] = f"tx_{i:04d}"
    # 债务去重编号
    seen_debt = set()
    dedup_debt: List[Dict[str, Any]] = []
    for d in debts:
        k = (d["chapter"], d["sentence"], d["value"], d["unit"], d["direction"])
        if k in seen_debt:
            continue
        seen_debt.add(k)
        dedup_debt.append(d)
    total_debt = len(dedup_debt)
    dedup_debt = dedup_debt[:max_debts]
    for i, d in enumerate(dedup_debt, 1):
        d["id"] = f"debt_{i:04d}"

    # 货币统计
    currencies_out: List[Dict[str, Any]] = []
    for c in currencies:
        unit = str(c.get("unit") or "")
        if not unit:
            continue
        currencies_out.append({
            "unit": unit,
            "aliases": list(c.get("aliases") or []),
            "base": bool(c.get("base")),
            "auto_discovered": bool(c.get("auto_discovered")),
            "mentions": int(curr_occ.get(unit, 0)),
            "first_chapter": curr_first.get(unit, 0),
            "last_chapter": curr_last.get(unit, 0),
            "examples": curr_examples.get(unit, []),
        })
    currencies_out.sort(key=lambda x: (-x["mentions"], x["unit"]))
    used_currencies = [c for c in currencies_out if c["mentions"] > 0]

    # 购买力比（工钱中位 vs 非工钱常见价格中位，同单位）
    purchasing: List[Dict[str, Any]] = []
    for inc in incomes:
        for p in prices:
            if p["unit"] != inc["unit"] or p["kind"] == "income" or p["category"] == "wage" or p["value"] <= 0 or inc["value"] <= 0:
                continue
            price_in_income = p["value"] / inc["value"]
            income_buys = inc["value"] / p["value"]
            if income_buys >= 1:
                text = (f"1 份“{inc['name']}”（{_num_text(inc['value'])}{inc['unit']}）≈ 可买 "
                        f"{_num_text(round(income_buys, 2))} 份“{p['name']}”（{_num_text(p['value'])}{p['unit']}）")
            else:
                text = (f"1 份“{p['name']}”（{_num_text(p['value'])}{p['unit']}）≈ "
                        f"{_num_text(round(price_in_income, 2))} 份“{inc['name']}”（{_num_text(inc['value'])}{inc['unit']}）")
            purchasing.append({
                "unit": p["unit"], "income_name": inc["name"], "income_value": inc["value"],
                "price_name": p["name"], "price_value": p["value"],
                "price_in_income": round(price_in_income, 2),
                "income_buys": round(income_buys, 2),
                "text": text,
            })
            break
        if len(purchasing) >= 6:
            break

    summary = {
        "chapters": len(chapters),
        "chars": sum(len(re.sub(r"\s+", "", c["text"])) for c in chapters),
        "sentences_scanned": total_sentences,
        "currencies_found": len(used_currencies),
        "price_items": len(prices),
        "income_items": len(incomes),
        "transactions": len(dedup_tx),
        "transactions_total": total_tx,
        "debts": len(dedup_debt),
        "debts_total": total_debt,
        "manual_cards": len(manual_prices),
        "unclassified_amounts": sum(x["count"] for x in misc_amounts),
        "auto_discovered_units": sorted([u for u in discovered]),
    }
    notes: List[str] = []
    if not used_currencies:
        notes.append("未识别到货币金额：检查源文本是否含‘数字+货币单位’，或用人工卡补充。")
    if not incomes:
        notes.append("未识别到工钱/收入条目：收入类价格可能缺失。")
    if not dedup_debt:
        notes.append("未识别到赊账/欠账线索。")
    if total_tx > len(dedup_tx):
        notes.append(f"交易候选共 {total_tx} 条，已按章节顺序保留前 {len(dedup_tx)} 条。")
    if total_debt > len(dedup_debt):
        notes.append(f"债务线索共 {total_debt} 条，已保留前 {len(dedup_debt)} 条。")
    notes.append("边界：自动抽取为候选线索，不等于原文定论；成交/欠账状态需人工卡或写前核对。")
    notes.append("价格条目按跨章节中位数汇总并保留 min~max；若价格随剧情/地域变动，请按章看 examples/chapters。")
    if misc_amounts:
        notes.append(f"另有 {sum(x['count'] for x in misc_amounts)} 条未具名金额（无明确物品/事项名），只做统计，不进入价格表。")

    rep: Dict[str, Any] = {
        "schema": SCHEMA,
        "meta": {
            "tool": "economy_atlas.py",
            "version": VERSION,
            "source": str(Path(source)),
            "taxonomy": "assets/economy-taxonomy.json",
            "note": "通用规则层零专名；自动抽取的价格/交易为候选，人工卡可覆盖。",
        },
        "summary": summary,
        "currencies": currencies_out,
        "prices": prices,
        "incomes": incomes,
        "transactions": dedup_tx,
        "debts": dedup_debt,
        "purchasing_power": purchasing,
        "misc_amounts": misc_amounts,
        "notes": notes,
    }

    # 写文件
    (out / "economy-map.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "prices.json").write_text(json.dumps({
        "schema": "novel-style-forge/economy-prices@1",
        "meta": {"source": str(Path(source)), "version": VERSION},
        "prices": prices, "incomes": incomes,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    with (out / "transactions.jsonl").open("w", encoding="utf-8") as f:
        for t in dedup_tx:
            f.write(json.dumps(t, ensure_ascii=False) + "\n")
    template = {
        "schema": "novel-style-forge/economy-card@1",
        "note": "复制为 economy/cards/ 下的任意 .json 填写；name+unit 与自动条目同名时覆盖，source=manual_card。",
        "kind": "economy_override",
        "id": "pm_manual_001",
        "name": "示例物件/工钱名",
        "category": "medicine|food|wage|tax|debt|cultivation|lodging|other",
        "value": 100,
        "unit": "文",
        "chapter": 1,
        "note": "原文依据/备注",
    }
    cards_dir = out / "cards"
    cards_dir.mkdir(parents=True, exist_ok=True)
    tpl = cards_dir / "economy-card.template.json"
    if not tpl.exists():
        tpl.write_text(json.dumps(template, ensure_ascii=False, indent=2), encoding="utf-8")

    (out / "economy-map.md").write_text(render_md(rep), encoding="utf-8")
    (out / "economy-brief.md").write_text(render_brief(rep), encoding="utf-8")
    (out / "economy.html").write_text(render_html(rep), encoding="utf-8")
    return rep


# ---------------------------------------------------------------------------
# 渲染
# ---------------------------------------------------------------------------
def _fmt_val(p: Dict[str, Any]) -> str:
    lo = p.get("min", p.get("value"))
    hi = p.get("max", p.get("value"))
    if lo is None or hi is None or abs(float(lo) - float(hi)) < 1e-9:
        return f"{_num_text(float(p.get('value') or 0))}{p.get('unit', '')}"
    return f"{_num_text(float(lo))}~{_num_text(float(hi))}{p.get('unit', '')}（中位 {_num_text(float(p.get('value') or 0))}）"


def render_md(rep: Dict[str, Any]) -> str:
    s = rep.get("summary") or {}
    L: List[str] = ["# 物价与交易拆解（Economy Atlas）", ""]
    L.append(f"- 章节：{s.get('chapters', 0)} · 字数：{s.get('chars', 0)}")
    L.append(f"- 货币 {s.get('currencies_found', 0)} 种 · 价格条目 {s.get('price_items', 0)} · 收入条目 {s.get('income_items', 0)} · 交易候选 {s.get('transactions', 0)} · 债务线索 {s.get('debts', 0)}")
    L.append("")
    L.append("## 货币单位")
    if rep.get("currencies"):
        L.append("| 单位 | 出现次数 | 首章 | 末章 | 来源 |")
        L.append("|---|---:|---:|---:|---|")
        for c in rep["currencies"]:
            if c.get("mentions", 0) <= 0 and not c.get("auto_discovered"):
                continue
            L.append(f"| {c['unit']} | {c['mentions']} | {c.get('first_chapter', '')} | {c.get('last_chapter', '')} | {'自动发现' if c.get('auto_discovered') else '内置'} |")
    else:
        L.append("（未识别到货币）")
    L.append("")
    L.append("## 价格 / 工钱条目")
    if rep.get("prices"):
        L.append("| ID | 名称 | 类别 | 价格 | 出现 | 章节 | 置信 | 原文例 |")
        L.append("|---|---|---|---|---:|---|---|---|")
        for p in rep["prices"]:
            ex = (p.get("examples") or [""])[0].replace("|", "／")
            chs = p.get("chapters") or []
            ch_txt = f"{chs[0]}–{chs[-1]}" if len(chs) > 1 else (str(chs[0]) if chs else "")
            L.append(f"| {p.get('id', '')} | {p.get('name', '')} | {p.get('category', '')} | {_fmt_val(p)} | {p.get('count', 0)} | {ch_txt} | {p.get('confidence', '')} | {ex} |")
    else:
        L.append("（未识别到价格条目）")
    L.append("")
    if rep.get("incomes"):
        L.append("## 收入 / 工钱")
        L.append("| 名称 | 工价 | 出现 | 章节 | 例 |")
        L.append("|---|---|---:|---|---|")
        for p in rep["incomes"]:
            ex = (p.get("examples") or [""])[0].replace("|", "／")
            L.append(f"| {p.get('name', '')} | {_fmt_val(p)} | {p.get('count', 0)} | {p.get('chapter_first', '')}–{p.get('chapter_last', '')} | {ex} |")
        L.append("")
    if rep.get("purchasing_power"):
        L.append("## 购买力换算（自动估算）")
        for x in rep["purchasing_power"]:
            L.append(f"- {x['text']}")
        L.append("")
    if rep.get("transactions"):
        L.append("## 交易候选流水")
        L.append("| ID | 章 | 方向 | 金额 | 摘要 | 角色 | 置信 |")
        L.append("|---|---:|---|---:|---|---|---|")
        for t in rep["transactions"]:
            sent = (t.get("sentence") or "").replace("|", "／")
            L.append(f"| {t['id']} | {t.get('chapter', '')} | {t.get('direction', '')} | {_num_text(float(t.get('value') or 0))}{t.get('unit', '')} | {sent} | {t.get('actor', '')} | {t.get('confidence', '')} |")
        L.append("")
    if rep.get("debts"):
        L.append("## 债务 / 赊账线索")
        L.append("| ID | 章 | 方向 | 金额 | 摘要 |")
        L.append("|---|---:|---|---:|---|")
        for d in rep["debts"]:
            sent = (d.get("sentence") or "").replace("|", "／")
            L.append(f"| {d['id']} | {d.get('chapter', '')} | {d.get('direction', '')} | {_num_text(float(d.get('value') or 0))}{d.get('unit', '')} | {sent} |")
        L.append("")
    L.append("## 口径与边界")
    for n in rep.get("notes") or []:
        L.append(f"- {n}")
    return "\n".join(L) + "\n"


def render_brief(rep: Dict[str, Any]) -> str:
    s = rep.get("summary") or {}
    L: List[str] = [f"# 经济层速览（v{rep.get('meta', {}).get('version', VERSION)}）", ""]
    L.append(f"- 货币：{s.get('currencies_found', 0)} 种；价格 {s.get('price_items', 0)}；收入 {s.get('income_items', 0)}；交易 {s.get('transactions', 0)}；债务 {s.get('debts', 0)}")
    top_prices = rep.get("prices") or []
    if top_prices:
        L.append("- 高频价格：" + "；".join(f"{p['name']} {_fmt_val(p)}（x{p.get('count', 0)}）" for p in top_prices[:8]))
    if rep.get("incomes"):
        L.append("- 收入/工价：" + "；".join(f"{p['name']} {_fmt_val(p)}" for p in rep["incomes"][:5]))
    if rep.get("purchasing_power"):
        L.append("- 购买力：" + "；".join(x["text"] for x in rep["purchasing_power"][:4]))
    if rep.get("debts"):
        L.append("- 债务线索：" + "；".join(f"{d['chapter']}章 {d['direction']} {_num_text(float(d['value']))}{d['unit']}" for d in rep["debts"][:6]))
    for n in rep.get("notes") or []:
        if "未" in n or "共" in n:
            L.append(f"- 缺口：{n}")
    return "\n".join(L) + "\n"


def render_html(rep: Dict[str, Any]) -> str:
    esc = lambda v: _html.escape("" if v is None else str(v))
    s = rep.get("summary") or {}
    css = """
    :root{--ink:#1f2933;--muted:#6b7280;--line:#d9d2c3;--paper:#fbf8f1;--card:#fffdf8;--accent:#7c4a2d;--gold:#a87932}
    *{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font-family:"Noto Sans SC","Microsoft YaHei",system-ui,sans-serif;line-height:1.65}
    .wrap{max-width:1180px;margin:0 auto;padding:24px 18px 60px}
    header{background:linear-gradient(135deg,#2f241c,#5b3a26 55%,#7c4a2d);color:#fff8ea;border-radius:16px;padding:24px 26px}
    header h1{margin:0 0 8px;font-size:26px}header p{margin:4px 0;color:#f3e6d3;font-size:13px}
    .stats{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:10px;margin:16px 0}
    .stat{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px;text-align:center}
    .stat b{display:block;font-size:22px;color:var(--accent)}.stat span{font-size:12px;color:var(--muted)}
    section{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 18px;margin:16px 0}
    h2{margin:0 0 10px;font-size:19px;color:#4b2f1c;border-left:5px solid var(--gold);padding-left:10px}
    input[type=search]{width:100%;padding:9px 12px;border:1px solid var(--line);border-radius:10px;background:#fff;font-size:14px;margin-bottom:10px}
    table{width:100%;border-collapse:collapse;font-size:13px}th,td{border:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}
    th{background:#f3eadb;color:#4b2f1c}tr:nth-child(even) td{background:#fdfaf4}
    .tag{display:inline-block;padding:1px 7px;border-radius:999px;background:#efe3d1;color:#6d4528;font-size:11px}
    .note{font-size:12px;color:var(--muted)}
    @media(max-width:860px){.stats{grid-template-columns:repeat(3,1fr)}}
    @media(max-width:560px){.stats{grid-template-columns:repeat(2,1fr)}}
    """
    L: List[str] = ["<!DOCTYPE html><html lang='zh-CN'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"]
    L.append(f"<title>物价与交易拆解 · {esc((rep.get('meta') or {}).get('source', ''))}</title><style>{css}</style></head><body><div class='wrap'>")
    L.append("<header><h1>💰 物价与交易拆解</h1>")
    L.append(f"<p>自动抽取 · 通用规则零专名 · v{esc(VERSION)}</p>")
    L.append(f"<p class='note' style='color:#f3e6d3'>来源：{esc((rep.get('meta') or {}).get('source', ''))}</p></header>")
    L.append("<div class='stats'>")
    for val, lab in ((s.get("chapters", 0), "章节"), (s.get("currencies_found", 0), "货币单位"), (s.get("price_items", 0), "价格条目"),
                     (s.get("incomes", 0) if False else s.get("income_items", 0), "收入条目"), (s.get("transactions", 0), "交易候选"), (s.get("debts", 0), "债务线索")):
        L.append(f"<div class='stat'><b>{esc(val)}</b><span>{esc(lab)}</span></div>")
    L.append("</div>")
    L.append("<section><h2>🪙 货币单位</h2><table><thead><tr><th>单位</th><th>出现次数</th><th>首章</th><th>末章</th><th>来源</th></tr></thead><tbody>")
    for c in rep.get("currencies") or []:
        if c.get("mentions", 0) <= 0 and not c.get("auto_discovered"):
            continue
        L.append(f"<tr><td>{esc(c['unit'])}</td><td>{esc(c.get('mentions', 0))}</td><td>{esc(c.get('first_chapter', ''))}</td><td>{esc(c.get('last_chapter', ''))}</td><td>{'<span class=tag>自动发现</span>' if c.get('auto_discovered') else '内置'}</td></tr>")
    L.append("</tbody></table></section>")
    L.append("<section><h2>🏷️ 价格 / 工钱条目</h2><input type='search' id='priceSearch' placeholder='筛选名称/类别/原文例…'><table id='priceTable'><thead><tr><th>ID</th><th>名称</th><th>类别</th><th>价格</th><th>出现</th><th>章节</th><th>置信</th><th>原文例</th></tr></thead><tbody>")
    for p in rep.get("prices") or []:
        chs = p.get("chapters") or []
        ch_txt = f"{chs[0]}–{chs[-1]}" if len(chs) > 1 else (str(chs[0]) if chs else "")
        ex = (p.get("examples") or [""])[0]
        L.append(f"<tr><td>{esc(p.get('id', ''))}</td><td>{esc(p.get('name', ''))}</td><td>{esc(p.get('category', ''))}</td><td>{esc(_fmt_val(p))}</td><td>{esc(p.get('count', 0))}</td><td>{esc(ch_txt)}</td><td>{esc(p.get('confidence', ''))}</td><td class='note'>{esc(ex)}</td></tr>")
    L.append("</tbody></table></section>")
    if rep.get("purchasing_power"):
        L.append("<section><h2>⚖️ 购买力换算（自动估算）</h2><ul>")
        for x in rep["purchasing_power"]:
            L.append(f"<li>{esc(x['text'])}</li>")
        L.append("</ul></section>")
    L.append("<section><h2>🧾 交易候选流水</h2><input type='search' id='txSearch' placeholder='筛选章节/摘要/角色…'><table id='txTable'><thead><tr><th>ID</th><th>章</th><th>方向</th><th>金额</th><th>摘要</th><th>角色</th><th>置信</th></tr></thead><tbody>")
    for t in rep.get("transactions") or []:
        L.append(f"<tr><td>{esc(t['id'])}</td><td>{esc(t.get('chapter', ''))}</td><td>{esc(t.get('direction', ''))}</td><td>{esc(_num_text(float(t.get('value') or 0)))}{esc(t.get('unit', ''))}</td><td>{esc(t.get('sentence', ''))}</td><td>{esc(t.get('actor', ''))}</td><td>{esc(t.get('confidence', ''))}</td></tr>")
    L.append("</tbody></table></section>")
    if rep.get("debts"):
        L.append("<section><h2>🧮 债务 / 赊账线索</h2><table><thead><tr><th>ID</th><th>章</th><th>方向</th><th>金额</th><th>摘要</th></tr></thead><tbody>")
        for d in rep["debts"]:
            L.append(f"<tr><td>{esc(d['id'])}</td><td>{esc(d.get('chapter', ''))}</td><td>{esc(d.get('direction', ''))}</td><td>{esc(_num_text(float(d.get('value') or 0)))}{esc(d.get('unit', ''))}</td><td>{esc(d.get('sentence', ''))}</td></tr>")
        L.append("</tbody></table></section>")
    L.append("<section><h2>📌 口径与边界</h2><ul>")
    for n in rep.get("notes") or []:
        L.append(f"<li class='note'>{esc(n)}</li>")
    L.append("</ul></section></div>")
    L.append("<script>(function(){function bind(inputId,tableId){var i=document.getElementById(inputId),t=document.getElementById(tableId);if(!i||!t)return;i.addEventListener('input',function(){var q=i.value.trim().toLowerCase();Array.prototype.forEach.call(t.tBodies[0].rows,function(r){r.style.display=!q||r.textContent.toLowerCase().indexOf(q)>=0?'':'none';});});}bind('priceSearch','priceTable');bind('txSearch','txTable');})();</script></body></html>")
    return "\n".join(L)


# ---------------------------------------------------------------------------
# 查询
# ---------------------------------------------------------------------------
def _load_map(path: str) -> Tuple[Path, Dict[str, Any]]:
    p = Path(path).expanduser()
    if p.is_file() and p.name == "economy-map.json":
        return p.parent.parent, _load_json(p)
    deep = cfg.deep_dir_of(p)
    mp = deep / "economy" / "economy-map.json"
    if not mp.is_file():
        raise FileNotFoundError(f"找不到 economy-map.json：{mp}")
    return deep, _load_json(mp)


def query(path: str, chapter: Optional[int] = None, q: str = "", unit: str = "", json_out: bool = False) -> int:
    deep, rep = _load_map(path)
    q = (q or "").strip().lower()
    def keep(text: str, ch: int = 0) -> bool:
        if q and q not in (text or "").lower():
            return False
        if chapter is not None and ch and ch != chapter:
            return False
        return True
    out = {"prices": [], "incomes": [], "transactions": [], "debts": [], "currencies": []}
    for p in rep.get("prices") or []:
        if unit and p.get("unit") != unit:
            continue
        if chapter is not None:
            if chapter not in (p.get("chapters") or []):
                continue
        if q and q not in (p.get("name", "") + " " + " ".join(p.get("examples") or [])).lower():
            continue
        out["prices"].append(p)
    for t in rep.get("transactions") or []:
        if unit and t.get("unit") != unit:
            continue
        if chapter is not None and t.get("chapter") != chapter:
            continue
        if q and q not in (t.get("sentence", "") + " " + t.get("label", "") + " " + t.get("actor", "")).lower():
            continue
        out["transactions"].append(t)
    for d in rep.get("debts") or []:
        if unit and d.get("unit") != unit:
            continue
        if chapter is not None and d.get("chapter") != chapter:
            continue
        if q and q not in (d.get("sentence", "") + " " + d.get("label", "")).lower():
            continue
        out["debts"].append(d)
    if json_out:
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0
    print(f"# 经济层查询 · {deep.name}")
    if out["prices"]:
        print("\n## 价格条目")
        for p in out["prices"][:40]:
            print(f"- {p['name']}：{_fmt_val(p)}（x{p.get('count', 0)}，{p.get('category', '')}）")
    if out["transactions"]:
        print("\n## 交易候选")
        for t in out["transactions"][:40]:
            print(f"- 第{t['chapter']}章 [{t.get('direction')}] {_num_text(float(t.get('value') or 0))}{t.get('unit', '')}：{t.get('sentence', '')}")
    if out["debts"]:
        print("\n## 债务线索")
        for d in out["debts"][:30]:
            print(f"- 第{d['chapter']}章 [{d.get('direction')}] {_num_text(float(d.get('value') or 0))}{d.get('unit', '')}：{d.get('sentence', '')}")
    if not any(out[k] for k in ("prices", "transactions", "debts")):
        print("（无匹配结果）")
    return 0


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def cmd_scan(args: argparse.Namespace) -> int:
    rep = scan(args.source, args.out, args.cards, args.max_prices, args.max_transactions, args.max_debts)
    if args.json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    else:
        s = rep["summary"]
        print(f"[economy] 完成：货币 {s['currencies_found']} · 价格 {s['price_items']} · 收入 {s['income_items']} · 交易 {s['transactions']}/{s['transactions_total']} · 债务 {s['debts']}/{s['debts_total']}")
        print(f"[economy] 输出：{Path(args.out) / 'economy' / 'economy-map.json'}")
    return 0


def cmd_query(args: argparse.Namespace) -> int:
    return query(args.dir, args.chapter, args.q, args.unit, args.json)


def add_economy_subparser(parser: argparse.ArgumentParser) -> None:
    sub = parser.add_subparsers(dest="economy_command", required=True)
    ps = sub.add_parser("scan", help="物价经济扫描：货币单位、价格、收入、交易候选、债务线索")
    ps.add_argument("source", help="小说 txt 文件或目录")
    ps.add_argument("--out", required=True, help="deep-dive 输出目录")
    ps.add_argument("--cards", default="", help="人工卡 JSON 或目录；默认读取 <out>/economy/cards")
    ps.add_argument("--max-prices", type=int, default=80)
    ps.add_argument("--max-transactions", type=int, default=300)
    ps.add_argument("--max-debts", type=int, default=120)
    ps.add_argument("--json", action="store_true")
    ps.set_defaults(func=cmd_scan)

    pq = sub.add_parser("query", help="按章节/关键词/单位查询价格、交易与债务")
    pq.add_argument("dir", help="deep-dive 目录或 economy-map.json")
    pq.add_argument("--chapter", type=int, help="章节号")
    pq.add_argument("--q", default="", help="关键词")
    pq.add_argument("--unit", default="", help="货币单位（如 文/两/灵石）")
    pq.add_argument("--json", action="store_true")
    pq.set_defaults(func=cmd_query)


def dispatch_economy(args: argparse.Namespace) -> int:
    return int(args.func(args) or 0)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="economy_atlas.py", description="物价与交易拆解（价格、收入、交易、债务）")
    add_economy_subparser(p)
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    p = build_parser()
    args = p.parse_args(argv)
    try:
        return dispatch_economy(args)
    except FileNotFoundError as e:
        print(f"错误：{e}", file=sys.stderr)
        return 1
    except json.JSONDecodeError as e:
        print(f"错误：JSON 解析失败：{e}", file=sys.stderr)
        return 1
    except ValueError as e:
        print(f"错误：{e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())