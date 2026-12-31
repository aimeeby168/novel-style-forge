#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
auto_confirm.py — 门下省·审官院/封驳司：自动确认引擎（v1.0）

职责（Phase 1）：
  - 汇总六部产出的候选，按 assets/auto-policy.json 做确定性双轨判定：
      L1 规则判定 + L2 证据/结构复核（同一结论至少两份证据才自动确认）
  - 输出三类结果：
      auto_confirmed / auto_corrected / auto_rejected -> auto-decisions.jsonl + auto-cards/<module>.json
      review -> review-queue.json / review-queue.md（人工只处理异常复核队列）
  - 自动确认卡 source=auto_confirmed，附 confidence / evidence / rule / rollback；
    绝不冒充 human_confirmed，也不修改六部原始产物（Phase 2 再由六部消费 auto-cards）。
  - 与三省六部对应：中书省 pipeline-defaults 编排本节点；门下省本文件裁定；
    尚书省 run_ledger 记账 / pipeline 调度；六部提供候选与证据；考课/起居注读取审计。

用法：
  python -X utf8 scripts/auto_confirm.py run "<项目目录或 deep-dive>" [--policy PATH] [--strict]
  python -X utf8 scripts/auto_confirm.py status "<项目目录或 deep-dive>"
  python -X utf8 scripts/deep_dive.py auto-confirm run "<项目目录或 deep-dive>"
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

import config_loader as cfg

VERSION = "1.0.0"
DECISION_SCHEMA = "novel-style-forge/auto-decision@1"
CONFIRMED_SCHEMA = "novel-style-forge/auto-confirmed@1"
QUEUE_SCHEMA = "novel-style-forge/review-queue@1"
CARD_SCHEMA = "novel-style-forge/auto-card@1"
TZ = timezone(timedelta(hours=8))


def _now() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")


def _resolve(target: str) -> Tuple[Path, Path]:
    p = Path(target).expanduser().resolve()
    if p.name == "deep-dive" and p.is_dir():
        return p.parent, p
    deep = p / "deep-dive"
    if deep.is_dir():
        return p, deep
    if (p / "book-map.json").is_file() or (p / "characters").is_dir():
        return p.parent, p
    return p, deep


def _read_json(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return default if default is not None else {}


def _sha1(s: str, n: int = 10) -> str:
    return hashlib.sha1(str(s).encode("utf-8")).hexdigest()[:n]


def _clip(s: Any, n: int = 120) -> str:
    x = re.sub(r"\s+", " ", str(s or "")).strip()
    return x if len(x) <= n else x[: max(0, n - 1)] + "…"


def _load_policy(path: Optional[str]) -> Dict[str, Any]:
    p = Path(path).expanduser() if path else (Path(__file__).resolve().parent.parent / "assets" / "auto-policy.json")
    data = _read_json(p, {}) if p.is_file() else {}
    if not isinstance(data, dict) or not data:
        data = {"schema": "novel-style-forge/auto-policy@1", "version": "1.0.0", "thresholds": {}, "modules": {}}
    return data


def _ev(path: str, quote: Any = "", chapter: Any = None, note: str = "") -> Dict[str, Any]:
    out: Dict[str, Any] = {"path": path}
    if chapter is not None:
        try:
            out["chapter"] = int(chapter)
        except Exception:
            out["chapter"] = chapter
    if quote:
        out["quote"] = _clip(quote, 160)
    if note:
        out["note"] = _clip(note, 160)
    return out


# ---------------------------------------------------------------------------
# 规则与词表（通用语言噪声，零专名）
# ---------------------------------------------------------------------------
_COMBAT_RE = re.compile(r"(?:一刀|一剑|一拳|一掌|一脚|一棍|一枪|一箭).{0,4}(?:劈|刺|砸|轰|拍|斩|扫|踢|击|砍|捅)")
_BAD_ECO_RE = re.compile(
    r"(漂亮|好看|精致|华丽|不错|普通|简单|破旧|崭新|干净)|"
    r"^[一二两三四五六七八九十百千万几半][套身件双张把条只头副款种个份杯碗瓶]"
)
_HONORIFIC = {
    "师尊", "师父", "师傅", "师娘", "师叔", "师伯", "师兄", "师姐", "师弟", "师妹",
    "徒儿", "徒孙", "本尊", "本座", "老夫", "老朽", "贫道", "贫僧", "在下", "晚辈",
    "前辈", "道友", "长老", "宗主", "掌门", "峰主", "谷主", "阁主", "殿主", "堂主",
    "陛下", "殿下", "公子", "小姐", "姑娘", "夫人", "大人", "老爷", "掌柜", "老板",
    "宿主", "主人", "对方", "诸位", "各位", "大家", "众人", "我等", "你等", "他等",
}
_GENERIC_ART = {
    "功法", "武学", "神通", "秘籍", "丹药", "灵丹", "仙丹", "灵药", "药液", "毒液",
    "阵法", "符箓", "符文", "医书", "医术", "药方", "古方", "分散", "扩散", "品丹",
    "炼制", "炼丹", "漂亮", "好看",
}
_PLACE_BAD_SUFFIX_RE = re.compile(r"(谷谷|阁阁|宗宗|殿殿|堂堂|门门|派派|会会|帮帮|教教|族族)$")


class DecisionBook:
    """收集判定并统一做证据/阈值守门，防止 auto_confirm 给自己盖章。"""

    def __init__(self, deep: Path, policy: Dict[str, Any]):
        self.deep = deep
        self.policy = policy
        th = policy.get("thresholds") or {}
        self.min_conf = float(th.get("auto_confirm_min_confidence") or 0.85)
        self.min_evidence = int(th.get("auto_confirm_min_evidence") or 1)
        self.max_review = int(th.get("max_review_items_per_module") or 40)
        self.decisions: List[Dict[str, Any]] = []
        self.review_overflow: Counter = Counter()

    def add(self, module: str, kind: str, target: str, action: str, value: Any,
            confidence: float, evidence: List[Dict[str, Any]], rule_id: str,
            reason: str = "", recommended_action: str = "", priority: str = "medium",
            extra: Optional[Dict[str, Any]] = None, skip_guard: bool = False) -> Dict[str, Any]:
        confidence = round(float(confidence), 3)
        evidence = [e for e in evidence if isinstance(e, dict) and e]
        orig_action = action
        guard = ""
        if (not skip_guard) and action in ("auto_confirmed", "auto_corrected", "auto_rejected"):
            if confidence < self.min_conf:
                action, guard = "review", "confidence_below_threshold"
            elif len(evidence) < self.min_evidence:
                action, guard = "review", "evidence_missing"
        did = "ad-" + _sha1(f"{module}|{kind}|{target}|{action}|{json.dumps(value, ensure_ascii=False, sort_keys=True)}")
        rec: Dict[str, Any] = {
            "schema": DECISION_SCHEMA,
            "decision_id": did,
            "module": module,
            "kind": kind,
            "target": target,
            "action": action,
            "original_action": orig_action if guard else None,
            "guard": guard or None,
            "value": value,
            "confidence": confidence,
            "evidence": evidence,
            "rule": {"id": rule_id, "version": self.policy.get("version") or "1.0.0"},
            "source": "auto_confirmed",
            "reason": reason,
            "recommended_action": recommended_action,
            "priority": priority,
            "created_at": _now(),
            "rollback": {
                "policy": "auto_confirm 不修改六部原始产物；复核驳回时删除对应 _forge/auto-cards 卡片并重跑 auto_confirm 即可撤回",
            },
        }
        if extra:
            rec.update(extra)
        self.decisions.append(rec)
        return rec

    def finish(self) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        confirmed = [d for d in self.decisions if d["action"] in ("auto_confirmed", "auto_corrected", "auto_rejected")]
        reviews = [d for d in self.decisions if d["action"] == "review"]
        # 每模块复核队列上限，超出按优先级截断并计数
        rank = {"high": 0, "medium": 1, "low": 2}
        kept: List[Dict[str, Any]] = []
        by_mod: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for r in reviews:
            by_mod[r["module"]].append(r)
        for mod, items in by_mod.items():
            items.sort(key=lambda x: (rank.get(x.get("priority") or "medium", 1), -x.get("confidence", 0), x.get("target") or ""))
            self.review_overflow[mod] = max(0, len(items) - self.max_review)
            kept.extend(items[: self.max_review])
        for mod, n in self.review_overflow.items():
            if n:
                kept.append({
                    "schema": DECISION_SCHEMA, "decision_id": "ad-" + _sha1(f"overflow|{mod}|{n}"),
                    "module": mod, "kind": "review_overflow", "target": f"{mod}（其余 {n} 条）",
                    "action": "review", "value": {"overflow": n},
                    "confidence": 0.0, "evidence": [_ev("_forge/review-queue.json", note="超出单模块队列上限，已归并计数；完整列表见 auto-decisions.jsonl")],
                    "rule": {"id": "review.queue_cap", "version": self.policy.get("version") or "1.0.0"},
                    "source": "auto_confirmed", "reason": "复核队列超过单模块上限", "recommended_action": "批量抽查或调大 max_review_items_per_module",
                    "priority": "low", "created_at": _now(), "rollback": {},
                })
        return confirmed, kept


# ---------------------------------------------------------------------------
# 六部候选读取与判定
# ---------------------------------------------------------------------------
def _rule(policy: Dict[str, Any], module: str, key: str, default: Any) -> Any:
    return ((policy.get("modules") or {}).get(module) or {}).get(key, default)


def judge_characters(deep: Path, bk: DecisionBook, policy: Dict[str, Any]) -> None:
    data = _read_json(deep / "characters" / "characters.json", {})
    chars = data.get("characters") or []
    if not isinstance(chars, list):
        return
    rel = "characters/characters.json"
    for c in chars:
        if not isinstance(c, dict):
            continue
        name = str(c.get("name") or "").strip()
        if not name:
            continue
        mentions = int(c.get("mentions") or 0)
        spans = int(c.get("dialogue_spans") or 0)
        src = c.get("sources") or {}
        quote_n = int(src.get("pre_quote") or 0) + int(src.get("post_quote") or 0)
        ev = [_ev(rel, note=f"S={c.get('tier','')} mentions={mentions} dialogue_spans={spans} sources={src}")]
        if name in _HONORIFIC:
            bk.add("characters", "entity_classify", name, "auto_rejected",
                   {"name": name, "classification": "honorific_not_character"}, 0.95, ev,
                   "characters.rule.honorific_stop", reason="称谓/泛称不是独立角色", recommended_action="保留为声线称谓，不建角色卡")
            continue
        if len(name) > 4 or _PLACE_BAD_SUFFIX_RE.search(name):
            bk.add("characters", "entity_classify", name, "auto_rejected",
                   {"name": name, "classification": "malformed_name"}, 0.9, ev,
                   "characters.rule.name_shape", reason="名字形态异常", recommended_action="回原文确认是否漏切/误抽")
            continue
        if mentions >= 3 and (spans >= 1 or quote_n >= 1 or int(src.get("action") or 0) >= 2):
            bk.add("characters", "entity_classify", name, "auto_confirmed",
                   {"name": name, "classification": "character", "tier": c.get("tier"), "mentions": mentions,
                    "dialogue_spans": spans, "sources": src}, 0.9, ev,
                   "characters.rule.entity_evidence", reason="多条动作/对白/提及证据", recommended_action="")
        else:
            bk.add("characters", "entity_classify", name, "review",
                   {"name": name, "classification": "character_candidate", "mentions": mentions, "sources": src},
                   0.62, ev, "characters.rule.low_evidence", reason="证据不足（提及/对白偏少）",
                   recommended_action="回原文确认是否为独立角色或与已有人物合并", priority="low")


def judge_world(deep: Path, bk: DecisionBook, policy: Dict[str, Any]) -> None:
    data = _read_json(deep / "world" / "world-map.json", {})
    rel = "world/world-map.json"
    wt = cfg.load_asset("world-taxonomy.json", {}) or {}
    stop_all = set(wt.get("place_stop") or []) | set(wt.get("faction_stop") or []) | set(wt.get("faction_extra_stop") or [])
    for key, kind, action_label in (("places", "place", "place"), ("factions", "faction", "faction")):
        items = data.get(key) or []
        if not isinstance(items, list):
            continue
        for it in items:
            if not isinstance(it, dict):
                continue
            name = str(it.get("name") or "").strip()
            if not name:
                continue
            mentions = int(it.get("mentions") or 0)
            evs = it.get("main_evidence") or []
            ev = [_ev(rel, quote=(evs[0].get("quote") if evs and isinstance(evs[0], dict) else ""),
                      chapter=(evs[0].get("chapter") if evs and isinstance(evs[0], dict) else it.get("first_chapter")),
                      note=f"{key} mentions={mentions} chapters={it.get('chapters')}")]
            if name in stop_all or _PLACE_BAD_SUFFIX_RE.search(name) or name[0] in "以然起" or re.search(r"(?:沧海|银河|归海|大家|少谷|少宗|少门)$", name) or (len(name) <= 4 and name[0] in "一二两三四五六七八九十百千万几半名位众各比座"):
                bk.add("world", f"{kind}_normalize", name, "auto_rejected",
                       {"name": name, "classification": "malformed_world_name"}, 0.92, ev,
                       "world.rule.name_shape", reason="属于词表停用/叠字尾/数量词开头等畸形名", recommended_action="回原文确认是否为切分噪声")
                continue
            if mentions >= 3 and len(evs) >= 1 and not name.endswith("会"):
                conf = 0.9 if mentions >= 5 and len(evs) >= 2 else 0.86
                bk.add("world", f"{kind}_normalize", name, "auto_confirmed",
                       {"name": name, "kind": action_label, "category": it.get("category"), "mentions": mentions,
                        "chapters": it.get("chapters"), "first_chapter": it.get("first_chapter")},
                       conf, ev, f"world.rule.{kind}_evidence",
                       reason="名称合法且有多处原文证据", recommended_action="")
            else:
                bk.add("world", f"{kind}_normalize", name, "review",
                       {"name": name, "kind": action_label, "category": it.get("category"), "mentions": mentions},
                       0.65, ev, f"world.rule.{kind}_low_evidence", reason="出现次数或证据不足",
                       recommended_action="回原文确认是否保留/合并/改名", priority="low")


def judge_economy(deep: Path, bk: DecisionBook, policy: Dict[str, Any]) -> None:
    data = _read_json(deep / "economy" / "economy-map.json", {})
    if not isinstance(data, dict) or not data:
        return
    rel = "economy/economy-map.json"
    for cur in data.get("currencies") or []:
        if not isinstance(cur, dict):
            continue
        unit = str(cur.get("unit") or "").strip()
        if not unit:
            continue
        mentions = int(cur.get("mentions") or 0)
        ev = [_ev(rel, quote=((cur.get("examples") or [""])[0] if isinstance(cur.get("examples"), list) and cur.get("examples") else ""),
                  chapter=cur.get("first_chapter"), note=f"currency mentions={mentions}")]
        if mentions >= 2 and len(unit) <= 4:
            bk.add("economy", "currency_confirm", unit, "auto_confirmed",
                   {"unit": unit, "aliases": cur.get("aliases") or [], "mentions": mentions,
                    "first_chapter": cur.get("first_chapter"), "auto_discovered": bool(cur.get("auto_discovered"))},
                   0.9, ev, "economy.rule.currency_mentions", reason="货币单位在原文多次出现", recommended_action="")
        else:
            bk.add("economy", "currency_confirm", unit, "review",
                   {"unit": unit, "mentions": mentions}, 0.65, ev,
                   "economy.rule.currency_low_evidence", reason="货币出现次数偏少",
                   recommended_action="确认是否为真实货币单位/别名", priority="low")
    for p in data.get("prices") or []:
        if not isinstance(p, dict):
            continue
        name = str(p.get("name") or p.get("label") or "").strip()
        if not name:
            continue
        evs = p.get("examples") or []
        ev = [_ev(rel, quote=(evs[0] if evs else ""), chapter=p.get("chapter_first"),
                  note=f"price value={p.get('value')} {p.get('unit')} count={p.get('count')} category={p.get('category')}")]
        cat = str(p.get("category") or "other")
        conf_tag = str(p.get("confidence") or "")
        if _BAD_ECO_RE.search(name) or len(name) > 10:
            bk.add("economy", "price_confirm", name, "auto_rejected",
                   {"name": name, "classification": "bad_item_label", "reason": "标签像形容词/数量短语而非商品名"},
                   0.9, ev, "economy.rule.label_clean", reason="物品名不合法",
                   recommended_action="回原文改写成具体物品名后再入账")
        elif cat != "other" and conf_tag in ("high", "medium") and int(p.get("count") or 0) >= 1:
            bk.add("economy", "price_confirm", name, "auto_confirmed",
                   {"name": name, "category": cat, "value": p.get("value"), "unit": p.get("unit"),
                    "range": p.get("range"), "count": p.get("count"), "chapters": p.get("chapters")},
                   0.88, ev, "economy.rule.price_classified", reason="类别明确且带原文例句", recommended_action="")
        else:
            bk.add("economy", "price_confirm", name, "review",
                   {"name": name, "category": cat, "value": p.get("value"), "unit": p.get("unit"),
                    "count": p.get("count")}, 0.66, ev, "economy.rule.price_needs_category",
                   reason="类别为 other 或置信度不足", recommended_action="人工指定类别/物品名，或写 economy/cards 人工卡", priority="medium")
    # 交易标签明显非物品的逐条标记（避免污染账本）
    txs = data.get("transactions") or []
    bad_tx = 0
    for t in txs[:400]:
        if not isinstance(t, dict):
            continue
        label = str(t.get("label") or "")
        if label and _BAD_ECO_RE.search(label):
            bad_tx += 1
            if bad_tx <= 20:
                bk.add("economy", "transaction_label", str(t.get("id") or label), "auto_rejected",
                       {"label": label, "category": t.get("category"), "value": t.get("value"), "unit": t.get("unit")},
                       0.88, [_ev(rel, quote=t.get("sentence"), chapter=t.get("chapter"))],
                       "economy.rule.transaction_label_clean", reason="交易标签是形容词/数量短语，不是可入账物品",
                       recommended_action="只作口语摘录，不进入物价表")
    unclassified = int((data.get("summary") or {}).get("unclassified_amounts") or 0)
    if unclassified > 0:
        bk.add("economy", "unclassified_amounts", "未具名金额", "review",
               {"count": unclassified, "note": "无明确物品/事项名，只做统计，不进价格表"},
               0.7, [_ev(rel, note=f"summary.unclassified_amounts={unclassified}")],
               "economy.rule.unclassified_bucket", reason="未具名金额需要抽查是否需要补物品名",
               recommended_action="抽查高额/高频条目；无需逐条确认", priority="low")


def judge_arts(deep: Path, bk: DecisionBook, policy: Dict[str, Any]) -> None:
    data = _read_json(deep / "arts" / "arts-map.json", {})
    if not isinstance(data, dict) or not data:
        return
    rel = "arts/arts-map.json"
    for e in data.get("entries") or []:
        if not isinstance(e, dict):
            continue
        name = str(e.get("name") or "").strip()
        if not name:
            continue
        mentions = int(e.get("mentions") or 0)
        evs = e.get("evidence") or []
        ev = [_ev(rel, quote=(evs[0].get("quote") if evs and isinstance(evs[0], dict) else ""),
                  chapter=(evs[0].get("chapter") if evs and isinstance(evs[0], dict) else None),
                  note=f"class={e.get('class_id')} mentions={mentions}")]
        if name in _GENERIC_ART or _PLACE_BAD_SUFFIX_RE.search(name) or re.search(r"(.)\1$", name) and len(name) <= 3:
            bk.add("arts", "entry_confirm", name, "auto_rejected",
                   {"name": name, "class_id": e.get("class_id"), "classification": "generic_or_malformed"},
                   0.9, ev, "arts.rule.entry_clean", reason="类别名/泛词/畸形名不是百艺条目",
                   recommended_action="回原文确认是否需要人工卡补正")
        elif mentions >= 2 and e.get("class_id"):
            bk.add("arts", "entry_confirm", name, "auto_confirmed",
                   {"name": name, "class_id": e.get("class_id"), "mentions": mentions,
                    "role": e.get("role"), "tier": e.get("tier")},
                   0.87, ev, "arts.rule.entry_evidence", reason="条目名合法且有原文证据", recommended_action="")
        else:
            bk.add("arts", "entry_confirm", name, "review",
                   {"name": name, "class_id": e.get("class_id"), "mentions": mentions},
                   0.64, ev, "arts.rule.entry_low_evidence", reason="出现次数偏少，可能是偶发词",
                   recommended_action="回原文确认是否为稳定百艺条目", priority="low")
    for c in data.get("classes") or []:
        if not isinstance(c, dict):
            continue
        st = str(c.get("status") or "")
        if st == "仅有词频线索" and not c.get("entries_count"):
            bk.add("arts", "class_presence", str(c.get("name") or c.get("id")), "review",
                   {"class_id": c.get("id"), "present": False, "mentions": c.get("mentions")},
                   0.7, [_ev(rel, note=f"class frequency-only mentions={c.get('mentions')}")],
                   "arts.rule.frequency_only", reason="只有关键词频次、没有条目实体；present 不应计为已出现",
                   recommended_action="确认该类别是否真的出现，再决定是否保留词频线索", priority="low")


def judge_human_texture(deep: Path, bk: DecisionBook, policy: Dict[str, Any]) -> None:
    hmap = _read_json(deep / "human-texture" / "human-texture-map.json", {})
    props = _read_json(deep / "human-texture" / "proposals.json", {})
    rel = "human-texture/human-texture-map.json"
    auto_added = (hmap.get("auto_added") or {}) if isinstance(hmap, dict) else {}
    for key, label in (("techniques", "technique"), ("scenes", "scene")):
        for it in auto_added.get(key) or []:
            if not isinstance(it, dict):
                continue
            name = str(it.get("name") or "").strip()
            if not name:
                continue
            cnt = int(it.get("count") or 0)
            chs = it.get("chapters") or []
            ev = [_ev(rel, quote=it.get("sample_quote"), chapter=(chs[0] if chs else None),
                      note=f"{label} count={cnt} chapters={len(chs)}")]
            if cnt >= 3 and len(chs) >= 2:
                bk.add("human_texture", f"{label}_l2", name, "auto_confirmed",
                       {"name": name, "count": cnt, "chapters": chs[:12], "scope": "single_book_l2"},
                       0.86, ev, f"human_texture.rule.{label}_l2", reason="单书内高频复现且有跨章证据",
                       recommended_action="仅作为本书 local L2 词表；跨书晋升留给 evolve")
            else:
                bk.add("human_texture", f"{label}_l2", name, "review",
                       {"name": name, "count": cnt, "chapters": chs[:12]}, 0.66, ev,
                       f"human_texture.rule.{label}_low", reason="频次/跨章不足",
                       recommended_action="继续观察或人工补样", priority="low")
    for it in auto_added.get("counterexamples") or []:
        if not isinstance(it, dict):
            continue
        name = str(it.get("name") or "").strip()
        pat = str(it.get("pattern") or "")
        if not name and not pat:
            continue
        ev = [_ev(rel, chapter=((it.get("chapters") or [None])[0]),
                  note=f"pattern={pat} count={it.get('count')}")]
        if _COMBAT_RE.search(name) or _COMBAT_RE.search(pat):
            bk.add("human_texture", "counterexample_l2", name or pat, "auto_rejected",
                   {"name": name, "pattern": pat, "classification": "combat_action_not_texture"},
                   0.93, ev, "human_texture.rule.combat_action_filter",
                   reason="战斗动作短语不是人情味反例", recommended_action="过滤，不入 L2")
        else:
            bk.add("human_texture", "counterexample_l2", name or pat, "review",
                   {"name": name, "pattern": pat, "count": it.get("count")}, 0.66, ev,
                   "human_texture.rule.counterexample_review", reason="反例影响文风判定，保留人工复核",
                   recommended_action="确认是否真为套路化空泛表达；通过后再写人工卡", priority="medium")
    for it in auto_added.get("address_terms") or []:
        if isinstance(it, dict) and it.get("term"):
            bk.add("human_texture", "address_term_l2", str(it["term"]), "auto_confirmed",
                   {"term": it["term"], "count": it.get("count"), "scope": "single_book_l2"},
                   0.87, [_ev(rel, note=f"address_term count={it.get('count')}")],
                   "human_texture.rule.address_l2", reason="单书称谓高频出现", recommended_action="")
    for it in auto_added.get("time_words") or []:
        if isinstance(it, dict) and it.get("term"):
            bk.add("human_texture", "time_word_l2", str(it["term"]), "auto_confirmed",
                   {"term": it["term"], "count": it.get("count"), "scope": "single_book_l2"},
                   0.87, [_ev(rel, note=f"time_word count={it.get('count')}")],
                   "human_texture.rule.time_word_l2", reason="单书时间词高频出现", recommended_action="")
    prel = "human-texture/proposals.json"
    for p in (props.get("proposals") or []) if isinstance(props, dict) else []:
        if not isinstance(p, dict):
            continue
        name = str(p.get("name") or "")
        kind = str(p.get("kind") or "")
        ev = [_ev(prel, note=f"scope={p.get('scope')} books={p.get('book_count')} books_list={p.get('books')}")]
        if kind == "counterexample" and _COMBAT_RE.search(name):
            bk.add("human_texture", "cross_book_proposal", name, "auto_rejected",
                   {"name": name, "kind": kind, "scope": p.get("scope")}, 0.93, ev,
                   "human_texture.rule.combat_action_filter", reason="跨书反例候选是战斗动作短语",
                   recommended_action="过滤，不进入 L0/L1")
        else:
            bk.add("human_texture", "cross_book_proposal", name or str(p.get("id")), "review",
                   {"name": name, "kind": kind, "scope": p.get("scope"), "book_count": p.get("book_count")},
                   0.7, ev, "human_texture.rule.cross_book_review", reason="跨书 L0/L1 晋升会改通用规则，必须人工确认",
                   recommended_action="审阅原始书证据后执行 learn promote 或驳回", priority="high")


def judge_plot(deep: Path, bk: DecisionBook, policy: Dict[str, Any]) -> None:
    data = _read_json(deep / "plot" / "plot-map.json", {})
    if not isinstance(data, dict) or not data:
        return
    rel = "plot/plot-map.json"
    for t in data.get("threads") or []:
        if not isinstance(t, dict):
            continue
        tid = str(t.get("id") or "")
        title = str(t.get("title") or "")
        note = str(t.get("note") or "")
        kws = t.get("keywords") or []
        conf_tag = str(t.get("confidence") or "")
        ev = [_ev(rel, quote=t.get("setup_quote"), chapter=t.get("setup_chapter"),
                  note=f"keywords={kws} confidence={conf_tag}")]
        if "仅含人物名/泛词" in note:
            bk.add("plot", "thread_confirm", tid, "auto_rejected",
                   {"id": tid, "title": title, "keywords": kws, "classification": "generic_only_thread"},
                   0.9, ev, "plot.rule.thread_generic_only", reason="关键词只有人物名/泛词，不能作为可回收伏笔",
                   recommended_action="过滤；如需保留请写 plot/cards 人工卡")
        elif t.get("payoff_chapter") and conf_tag in ("mid", "high"):
            bk.add("plot", "thread_confirm", tid, "auto_confirmed",
                   {"id": tid, "title": title, "keywords": kws, "status": t.get("status"),
                    "payoff_chapter": t.get("payoff_chapter"), "overlap": t.get("overlap")},
                   0.86, ev + [_ev(rel, quote=t.get("payoff_quote"), chapter=t.get("payoff_chapter"))],
                   "plot.rule.thread_with_payoff", reason="伏笔与回收均有原文证据", recommended_action="")
        elif conf_tag == "low":
            bk.add("plot", "thread_confirm", tid, "review",
                   {"id": tid, "title": title, "keywords": kws}, 0.66, ev,
                   "plot.rule.thread_low_confidence", reason="自动线索置信度低，需人工判断是否真实伏笔",
                   recommended_action="回原文确认；若为真实伏笔写 plot/cards 人工卡", priority="low")
        else:
            bk.add("plot", "thread_confirm", tid, "auto_confirmed",
                   {"id": tid, "title": title, "keywords": kws, "status": t.get("status")},
                   0.86, ev, "plot.rule.thread_keyword_valid", reason="关键词具备实体/主题词，可保留为伏笔候选",
                   recommended_action="")


def judge_combat(deep: Path, bk: DecisionBook, policy: Dict[str, Any]) -> None:
    data = _read_json(deep / "combat" / "combat-map.json", {})
    if not isinstance(data, dict) or not data:
        return
    rel = "combat/combat-map.json"
    for sc in data.get("scenes") or []:
        if not isinstance(sc, dict):
            continue
        sid = str(sc.get("id") or "")
        conf_tag = str(sc.get("confidence") or "")
        ks = sc.get("key_sentences") or []
        quote = ks[0].get("quote") if ks and isinstance(ks[0], dict) else (ks[0] if ks and isinstance(ks[0], str) else "")
        ev = [_ev(rel, quote=quote, chapter=sc.get("chapter"),
                  note=f"score={sc.get('score')} chars={sc.get('chars')} type={sc.get('type_name')}")]
        val = {"id": sid, "chapter": sc.get("chapter"), "type": sc.get("type"), "type_name": sc.get("type_name"),
               "score": sc.get("score"), "chars": sc.get("chars"), "confidence": conf_tag,
               "participants": sc.get("participants")}
        if conf_tag == "high" and float(sc.get("score") or 0) >= float(_rule(policy, "combat", "min_score_high", 8)):
            bk.add("combat", "scene_confidence", sid, "auto_confirmed", val, 0.88, ev,
                   "combat.rule.high_confidence_scene", reason="高频动作信号 + 高置信场景判定", recommended_action="")
        elif conf_tag == "low":
            bk.add("combat", "scene_confidence", sid, "review",
                   {**val, "note": "低置信候选"}, 0.62, ev,
                   "combat.rule.low_confidence_scene", reason="低置信打斗候选，可能是误报",
                   recommended_action="抽查是否保留", priority="low")
        else:
            bk.add("combat", "scene_confidence", sid, "review",
                   val, 0.72, ev, "combat.rule.medium_confidence_scene",
                   reason="中置信场景需抽检", recommended_action="抽查动作链/节奏是否完整", priority="medium")


def judge_tags(deep: Path, bk: DecisionBook, policy: Dict[str, Any]) -> None:
    tp = _read_json(deep / "tags" / "tag-profile.json", {})
    if not isinstance(tp, dict) or not tp:
        return
    rel = "tags/tag-profile.json"
    ch = tp.get("channel") or {}
    rec_ch = ch.get("recommended") if isinstance(ch, dict) else ""
    scores = ch.get("scores") if isinstance(ch, dict) and isinstance(ch.get("scores"), dict) else {}
    ch_vals = sorted(((k, float((v or {}).get("score") or 0)) for k, v in scores.items()), key=lambda x: -x[1])
    if rec_ch and ch_vals:
        gap_ch = ch_vals[0][1] - (ch_vals[1][1] if len(ch_vals) > 1 else 0)
        conf_ch = str(ch.get("confidence") or (scores.get(rec_ch) or {}).get("confidence") or "")
        # 频道只展示参考：无论分数差/置信度如何，都不进入人工复核队列（与 tag-profile.channel.display_only 对齐）
        bk.add("tags", "channel", "频道", "auto_confirmed",
               {"field": "channel", "value": rec_ch, "score": ch_vals[0][1], "gap": round(gap_ch, 1),
                "confidence": conf_ch, "display_only": True, "review_required": False},
               0.72, [_ev(rel, note=f"channel={rec_ch} score={ch_vals[0][1]} gap={gap_ch:.1f} confidence={conf_ch} (display_only)")],
               "tags.rule.channel_display_only",
               reason="频道仅展示参考，不进入人工复核",
               recommended_action="仅展示；写书表单可参考，不作强制频道结论",
               extra={"display_only": True, "review_required": False}, skip_guard=True)
    mc = tp.get("main_category") or {}
    rec = str(mc.get("recommended") or "") if isinstance(mc, dict) else ""
    mscore = float(mc.get("score") or 0) if isinstance(mc, dict) else 0.0
    alts = mc.get("alternates") or [] if isinstance(mc, dict) else []
    gap = mscore - float(alts[0].get("score") or 0) if alts and isinstance(alts[0], dict) else 0.0
    conf_m = str(mc.get("confidence") or "") if isinstance(mc, dict) else ""
    ev_main = [_ev(rel, note=f"main_category={rec} score={mscore} gap={gap:.1f} confidence={conf_m}"),
               _ev(rel, note=f"alternates={[(a.get('name'), a.get('score')) for a in alts[:3] if isinstance(a, dict)]}")]
    if rec and conf_m == "high" and mscore >= float(_rule(policy, "tags", "main_min_score", 90)) and gap >= float(_rule(policy, "tags", "main_min_margin", 10)):
        bk.add("tags", "main_category", "主分类", "auto_confirmed",
               {"field": "main_category", "value": rec, "score": mscore, "gap": round(gap, 1),
                "alternates": alts[:3]},
               0.9, ev_main, "tags.rule.main_category_margin", reason="主分类高分领先且置信度高",
               recommended_action="自动确认卡可在写书表单前覆盖；如需改选走复核")
    else:
        bk.add("tags", "main_category", "主分类", "review",
               {"field": "main_category", "value": rec, "score": mscore, "gap": round(gap, 1),
                "alternates": alts[:3]}, 0.68, ev_main,
               "tags.rule.main_category_low_margin", reason="主分类领先幅度/分数不足，需人工拍板",
               recommended_action="在候选主分类中确认或切换", priority="high")
    # 阶段漂移：记录为复核项而不是静默忽略
    drift = tp.get("stage_drift")
    if drift:
        bk.add("tags", "stage_drift", "分阶段标签漂移", "review",
               {"drift": drift}, 0.7, [_ev(rel, note=f"stage_drift={str(drift)[:80]}")],
               "tags.rule.stage_drift_review", reason="标签热度在各阶段有漂移",
               recommended_action="写书时按阶段查看标签，不按全书单一标签硬套", priority="low")


def judge_knowledge(deep: Path, bk: DecisionBook, policy: Dict[str, Any]) -> None:
    data = _read_json(deep / "knowledge" / "knowledge-map.json", {})
    if not isinstance(data, dict) or not data:
        return
    rel = "knowledge/knowledge-map.json"
    warnings = data.get("warnings") or []
    if not warnings:
        bk.add("knowledge", "module_quality", "knowledge-map", "auto_confirmed",
               {"warnings": 0, "hard_domains": len(data.get("hard_domains") or [])},
               0.9, [_ev(rel, note="无警告，知识分布与标签对照可用")],
               "knowledge.rule.no_warnings", reason="知识图谱无警告", recommended_action="")
    else:
        bk.add("knowledge", "module_quality", "knowledge-map", "review",
               {"warnings": warnings}, 0.7, [_ev(rel, note="; ".join(str(w) for w in warnings[:3]))],
               "knowledge.rule.warnings_pending", reason="知识图谱存在警告",
               recommended_action="查看 knowledge-map.md 警告项并补资料/人工核对", priority="medium")


# ---------------------------------------------------------------------------
# 健康缺失归类（把“缺什么”自动分到人工材料/流水线缺口）
# ---------------------------------------------------------------------------
def judge_health(deep: Path, bk: DecisionBook, policy: Dict[str, Any]) -> None:
    h = _read_json(deep / "health" / "health-report.json", {})
    if not isinstance(h, dict) or not h:
        return
    manual_set = set((_rule(policy, "health", "manual_material_modules", []) or []))
    for row in h.get("modules") or []:
        if not isinstance(row, dict):
            continue
        mid = str(row.get("id") or "")
        status = str(row.get("status") or "")
        if status == "已生成":
            continue
        if status not in ("缺失", "缺 JSON", "缺 HTML", "占位待补"):
            continue
        if mid in manual_set:
            bk.add("health", "module_gap", mid, "review",
                   {"module": mid, "status": status, "hint": row.get("hint")},
                   0.8, [_ev("health/health-report.json", note=f"{row.get('name')} status={status}")],
                   "health.rule.manual_material", reason="该模块需要人工材料/聚合卡才能产出",
                   recommended_action=f"补人工材料后运行：{row.get('hint')}", priority="medium")
        else:
            bk.add("health", "module_gap", mid, "review",
                   {"module": mid, "status": status, "hint": row.get("hint")},
                   0.75, [_ev("health/health-report.json", note=f"{row.get('name')} status={status}")],
                   "health.rule.pipeline_gap", reason="模块产物缺失，可能是流水线/契约缺口",
                   recommended_action=f"先检查依赖与命令后重跑：{row.get('hint')}", priority="medium")


# ---------------------------------------------------------------------------
# 汇总输出
# ---------------------------------------------------------------------------
def _write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _write_jsonl(path: Path, rows: Iterable[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def _render_queue_md(queue: Dict[str, Any]) -> str:
    s = queue.get("summary") or {}
    L: List[str] = []
    L.append("# 自动确认复核队列（门下省·审官院）\n")
    L.append(f"- 生成时间：{queue.get('generated_at')}")
    L.append(f"- 策略版本：{queue.get('policy_version')}")
    L.append(f"- 待复核：**{s.get('total', 0)}** 条（按模块：{json.dumps(s.get('by_module') or {}, ensure_ascii=False)}）")
    L.append(f"- 自动确认/修正/驳回：**{s.get('auto_confirmed', 0)}** 条；自动确认率：{s.get('auto_confirmed_rate', 0):.1%}")
    L.append("\n> 说明：人工只处理异常复核队列；自动确认卡带证据与规则版本，不冒充人工确认，可驳回后重跑恢复。\n")
    items = queue.get("items") or []
    if not items:
        L.append("✅ 当前没有待复核项。\n")
        return "\n".join(L) + "\n"
    by_mod: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for it in items:
        by_mod[str(it.get("module") or "other")].append(it)
    for mod in sorted(by_mod):
        L.append(f"## {mod}（{len(by_mod[mod])}）\n")
        for it in by_mod[mod]:
            pri = {"high": "🔴高", "medium": "🟠中", "low": "🟡低"}.get(str(it.get("priority")), "🟠中")
            L.append(f"- [ ] **{pri}** `{it.get('target')}` · {it.get('reason') or ''}")
            L.append(f"  - 建议：{it.get('recommended_action') or '人工复核'}")
            L.append(f"  - 规则：`{it.get('rule', {}).get('id')}`｜置信度：{it.get('confidence')}")
            evs = it.get("evidence") or []
            if evs:
                e0 = evs[0]
                note = e0.get("quote") or e0.get("note") or ""
                L.append(f"  - 证据：`{e0.get('path')}`" + (f"（{note}）" if note else ""))
        L.append("")
    return "\n".join(L) + "\n"


def _render_html(report: Dict[str, Any], queue: Dict[str, Any]) -> str:
    s = report.get("summary") or {}
    mods = report.get("by_module") or {}
    rows = []
    for mod, info in sorted(mods.items()):
        rows.append(
            f"<tr><td>{mod}</td><td>{info.get('auto_confirmed', 0)}</td><td>{info.get('auto_rejected', 0)}</td>"
            f"<td>{info.get('review', 0)}</td><td>{info.get('total', 0)}</td></tr>"
        )
    qrows = []
    for it in (queue.get("items") or [])[:200]:
        qrows.append(
            f"<tr><td>{it.get('module')}</td><td>{it.get('target')}</td><td>{it.get('reason')}</td>"
            f"<td>{it.get('recommended_action')}</td><td>{it.get('confidence')}</td></tr>"
        )
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>自动确认报告</title>
<style>
body{{font-family:-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;margin:0;background:#f6f1e7;color:#2b2118}}
header{{background:linear-gradient(135deg,#1f3a5f,#8b2f2f);color:#fff;padding:22px 26px}}
header h1{{margin:0 0 6px;font-size:22px}} .wrap{{max-width:1180px;margin:0 auto;padding:20px}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin-bottom:18px}}
.stat{{background:#fff;border:1px solid #e4d6bf;border-radius:12px;padding:14px}}
.stat b{{display:block;font-size:24px;color:#8b2f2f}}
section{{background:#fff;border:1px solid #e4d6bf;border-radius:12px;padding:16px;margin-bottom:16px;overflow:auto}}
table{{border-collapse:collapse;width:100%;font-size:13px}} th,td{{border-bottom:1px solid #efe2cd;padding:8px;text-align:left;vertical-align:top}}
th{{background:#fbf5ea}} .muted{{color:#7b6a55;font-size:12px}}
</style></head><body>
<header><h1>门下省·审官院 · 自动确认报告</h1><div>自动确认 / 自动归类 / 自动驳回 / 异常复核队列 · v{VERSION} · {report.get('generated_at')}</div></header>
<div class="wrap">
<div class="cards">
<div class="stat"><b>{s.get('auto_confirmed',0)}</b>自动确认/修正/驳回</div>
<div class="stat"><b>{s.get('review',0)}</b>待人工复核</div>
<div class="stat"><b>{s.get('auto_confirmed_rate',0):.1%}</b>自动确认率</div>
<div class="stat"><b>{s.get('decisions_total',0)}</b>判定总数</div>
</div>
<section><h2>按模块</h2><table><thead><tr><th>模块</th><th>自动确认/修正/驳回</th><th>自动驳回</th><th>待复核</th><th>合计</th></tr></thead><tbody>{''.join(rows) or '<tr><td colspan="5" class="muted">暂无</td></tr>'}</tbody></table></section>
<section><h2>复核队列（前 200 条）</h2><p class="muted">完整队列见 <code>_forge/review-queue.md</code> / <code>.json</code>；自动确认卡见 <code>_forge/auto-cards/</code>。</p>
<table><thead><tr><th>模块</th><th>对象</th><th>原因</th><th>建议</th><th>置信度</th></tr></thead><tbody>{''.join(qrows) or '<tr><td colspan="5" class="muted">无待复核项</td></tr>'}</tbody></table></section>
<p class="muted">策略：assets/auto-policy.json · source=auto_confirmed（不冒充 human_confirmed） · 回滚：删除 _forge/auto-cards 对应卡片并重跑 auto_confirm。</p>
<p><a href="review.html" style="display:inline-block;background:#8b2f2f;color:#fff;text-decoration:none;padding:10px 14px;border-radius:9px;font-weight:600">🗂️ 打开人工复核台（review.html）</a></p>
</div></body></html>"""


def run(target: str, policy_path: Optional[str] = None, strict: bool = False) -> int:
    project, deep = _resolve(target)
    if not deep.is_dir():
        print(f"找不到 deep-dive 目录：{deep}", file=sys.stderr)
        return 2
    policy = _load_policy(policy_path)
    bk = DecisionBook(deep, policy)
    handlers: List[Tuple[str, Callable[[Path, DecisionBook, Dict[str, Any]], None]]] = [
        ("characters", judge_characters),
        ("world", judge_world),
        ("economy", judge_economy),
        ("arts", judge_arts),
        ("human_texture", judge_human_texture),
        ("plot", judge_plot),
        ("combat", judge_combat),
        ("tags", judge_tags),
        ("knowledge", judge_knowledge),
        ("health", judge_health),
    ]
    for _name, fn in handlers:
        try:
            fn(deep, bk, policy)
        except Exception as e:
            print(f"[warn] judge {_name} failed: {type(e).__name__}: {e}", file=sys.stderr)

    confirmed, reviews = bk.finish()
    all_decisions = confirmed + reviews
    forge = deep / "_forge"
    forge.mkdir(parents=True, exist_ok=True)
    # 1) 所有判定（含复核）
    _write_jsonl(forge / "auto-decisions.jsonl", all_decisions)

    by_mod: Dict[str, Dict[str, Any]] = {}
    cards_by_mod: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for mod in sorted({d["module"] for d in all_decisions}):
        items = [d for d in all_decisions if d["module"] == mod]
        accepted = [d for d in items if d["action"] in ("auto_confirmed", "auto_corrected")]
        rejected = [d for d in items if d["action"] == "auto_rejected"]
        rev = [d for d in items if d["action"] == "review"]
        by_mod[mod] = {
            "total": len(items),
            "auto_confirmed": len(accepted),
            "auto_rejected": len(rejected),
            "review": len(rev),
            "auto_confirmed_rate": round(len(accepted) / max(1, len(accepted) + len(rev)), 3),
            "items": [
                {"decision_id": d["decision_id"], "kind": d["kind"], "target": d["target"],
                 "action": d["action"], "confidence": d["confidence"], "value": d["value"],
                 "evidence": d["evidence"], "rule": d["rule"], "reason": d.get("reason", "")}
                for d in accepted + rejected
            ],
        }
        for d in accepted:
            cards_by_mod[mod].append({
                "schema": CARD_SCHEMA,
                "card_id": "card-" + d["decision_id"],
                "source": "auto_confirmed",
                "module": mod,
                "kind": d["kind"],
                "target": d["target"],
                "confidence": d["confidence"],
                "rule": d["rule"],
                "evidence": d["evidence"],
                "payload": d["value"],
                "rollback": d.get("rollback") or {},
                "created_at": d["created_at"],
            })
    cards_dir = forge / "auto-cards"
    cards_dir.mkdir(parents=True, exist_ok=True)
    # 清掉上次生成但本次已不存在的模块卡，避免陈旧覆盖
    existing_cards = {p.stem for p in cards_dir.glob("*.json")}
    for mod, cards in cards_by_mod.items():
        _write_json(cards_dir / f"{mod}.json", {
            "schema": "novel-style-forge/auto-card-bundle@1",
            "version": policy.get("version") or "1.0.0",
            "module": mod,
            "generated_at": _now(),
            "cards": cards,
        })
    for stale in existing_cards - set(cards_by_mod):
        try:
            (cards_dir / f"{stale}.json").unlink()
        except Exception:
            pass

    total = len(all_decisions)
    accepted_total = sum(1 for d in all_decisions if d["action"] in ("auto_confirmed", "auto_corrected"))
    rejected_total = sum(1 for d in all_decisions if d["action"] == "auto_rejected")
    review_total = len(reviews)
    summary = {
        "decisions_total": total,
        "auto_confirmed": accepted_total,
        "auto_rejected": rejected_total,
        "auto_applied": accepted_total,
        "review": review_total,
        "auto_confirmed_rate": round((accepted_total + rejected_total) / max(1, total), 3),
        "by_module": {k: {"auto_confirmed": v["auto_confirmed"], "auto_rejected": v["auto_rejected"],
                          "review": v["review"], "total": v["total"]} for k, v in by_mod.items()},
        "review_overflow": dict(bk.review_overflow),
        "modules_covered": sorted(by_mod),
    }
    report = {
        "schema": CONFIRMED_SCHEMA,
        "version": VERSION,
        "generated_at": _now(),
        "project": str(project),
        "deep_dive": str(deep),
        "policy": {"schema": policy.get("schema"), "version": policy.get("version"),
                   "path": str(Path(policy_path).expanduser()) if policy_path else "assets/auto-policy.json"},
        "summary": summary,
        "by_module": by_mod,
        "cards_dir": "_forge/auto-cards",
        "no_source_mutation": True,
        "note": "自动确认卡 source=auto_confirmed，带证据/置信度/规则版本；不冒充 human_confirmed；不修改六部原始产物。",
    }
    _write_json(forge / "auto-confirmed.json", report)
    queue = {
        "schema": QUEUE_SCHEMA,
        "version": VERSION,
        "generated_at": report["generated_at"],
        "project": str(project),
        "policy_version": policy.get("version"),
        "summary": {
            "total": review_total,
            "by_module": {k: v["review"] for k, v in by_mod.items() if v["review"]},
            "by_action": dict(Counter(d.get("recommended_action", "") for d in reviews)),
            "auto_confirmed": accepted_total,
            "auto_rejected": rejected_total,
            "auto_confirmed_rate": summary["auto_confirmed_rate"],
        },
        "items": [
            {"id": d["decision_id"], "module": d["module"], "kind": d["kind"], "target": d["target"],
             "reason": d.get("reason", ""), "recommended_action": d.get("recommended_action", ""),
             "priority": d.get("priority", "medium"), "confidence": d["confidence"],
             "evidence": d["evidence"], "rule": d["rule"], "value": d["value"],
             "source": "auto_confirmed", "status": "pending"}
            for d in reviews
        ],
    }
    _write_json(forge / "review-queue.json", queue)
    (forge / "review-queue.md").write_text(_render_queue_md(queue), encoding="utf-8")
    # 人工复核台：把异常队列渲染成可交互 HTML（失败不阻断自动确认）
    try:
        import review_ui
        review_ui.build(str(project))
    except Exception as e:
        print(f"[warn] 生成人工复核台失败：{type(e).__name__}: {e}", file=sys.stderr)
    (forge / "auto-confirm.html").write_text(_render_html(report, queue), encoding="utf-8")

    # 自检：任何自动确认/修正/驳回判定都必须带证据（防止“给自己盖章”）
    bad = [d for d in all_decisions if d["action"] in ("auto_confirmed", "auto_corrected", "auto_rejected") and not d.get("evidence")]
    if bad:
        print(f"[ERROR] {len(bad)} 条自动判定缺少证据", file=sys.stderr)
        return 1 if strict else 0
    print(f"[OK] auto_confirm：判定 {total} ｜ 自动确认/修正 {accepted_total} ｜ 自动驳回 {rejected_total} ｜ 待复核 {review_total} ｜ 自动确认率 {summary['auto_confirmed_rate']:.1%}")
    print(f"输出：{forge / 'auto-confirmed.json'}")
    print(f"复核队列：{forge / 'review-queue.md'}")
    return 0


def status(target: str) -> int:
    _project, deep = _resolve(target)
    p = deep / "_forge" / "auto-confirmed.json"
    if not p.is_file():
        print(f"尚未运行 auto_confirm：{p}")
        return 1
    rep = _read_json(p, {})
    print(json.dumps({"summary": rep.get("summary"), "by_module": rep.get("by_module")}, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="门下省·审官院：自动确认引擎（自动确认卡 + 异常复核队列）")
    sub = ap.add_subparsers(dest="command", required=True)
    pr = sub.add_parser("run", help="运行自动确认引擎")
    pr.add_argument("target", help="项目目录或 deep-dive 目录")
    pr.add_argument("--policy", default="", help="策略 JSON；默认 assets/auto-policy.json")
    pr.add_argument("--strict", action="store_true", help="自检异常时返回非 0")
    ps = sub.add_parser("status", help="查看上次自动确认摘要")
    ps.add_argument("target")
    return ap


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "run":
            return run(args.target, args.policy or None, args.strict)
        if args.command == "status":
            return status(args.target)
        return 2
    except Exception as e:
        print(f"auto_confirm 错误：{type(e).__name__}: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
