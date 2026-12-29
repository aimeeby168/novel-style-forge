#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""book_profile.py — 单书自动画像（v1.0 / Skill v3.14）

输出：<项目>/deep-dive/_forge/book-profile.json
内容：章节规则与置信度、题材/平台、主角候选、命名线索、主题候选、源文件相对路径模式。
自动识别结果只是“当前最佳猜测”，可由人工修订；后续模块读取该档案复用。

用法：
  python -X utf8 scripts/book_profile.py scan "<源小说或目录>" --deep-dive "<deep-dive>"
  python -X utf8 scripts/book_profile.py show "<deep-dive>"
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional

import config_loader as cfg
import text_structure as ts
import discovery_utils as du

VERSION = "1.0"
GENRE_KEYWORDS = [
    ("xuanhuan", "玄幻仙侠", ["修炼", "境界", "宗门", "灵气", "灵力", "丹药", "渡劫", "飞升", "仙", "宗", "掌门"]),
    ("urban_realism", "都市现实", ["公司", "老板", "工资", "合同", "项目", "手机", "医院", "小区", "上班"]),
    ("warlord", "战神赘婿", ["战神", "赘婿", "龙王", "战神归来", "豪门", "离婚", "岳母"]),
    ("mystery", "悬疑推理", ["线索", "尸体", "侦探", "警方", "命案", "证据", "推理"]),
    ("rule_horror", "规则怪谈", ["规则", "怪谈", "污染", "诡异", "禁忌", "不可描述"]),
    ("scifi_apocalypse", "科幻末世", ["基地", "丧尸", "末世", "机甲", "飞船", "废土", "异能"]),
    ("history_spy", "历史谍战", ["将军", "朝堂", "皇帝", "谍战", "军统", "民国"]),
    ("ancient_romance", "古言宅斗", ["嫡女", "庶女", "王妃", "侯府", "宅斗", "宫斗"]),
    ("modern_romance", "现言甜宠", ["总裁", "甜宠", "合约", "暗恋", "心动", "撩"]),
    ("period_farming", "年代种田", ["生产队", "工分", "种田", "知青", "年代", "公社"]),
    ("infinite_flow", "无限流/游戏", ["副本", "主神", "系统提示", "通关", "玩家"]),
]


def _read_text(path: Path) -> str:
    for enc in ("utf-8", "utf-8-sig", "gb18030", "gbk"):
        try:
            return path.read_text(encoding=enc)
        except Exception:
            continue
    return path.read_text(encoding="utf-8", errors="ignore")


def _source_text(source: str) -> tuple[str, List[str]]:
    p = Path(source).expanduser()
    if p.is_dir():
        files = sorted(p.glob("*.txt"))
        texts = [_read_text(f) for f in files]
        return "\n".join(texts), [f.name for f in files]
    if not p.is_file():
        raise FileNotFoundError(f"找不到源小说：{source}")
    return _read_text(p), [p.name]


def _genre_from_tags(tag_profile: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if not tag_profile:
        return None
    main = tag_profile.get("main_category") or {}
    name = str(main.get("recommended") or "")
    if not name:
        return None
    gid = "urban_realism"
    if any(k in name for k in ("仙侠", "玄幻", "修真", "洪荒", "高武")):
        gid = "xuanhuan"
    elif any(k in name for k in ("悬疑", "推理", "灵异", "惊悚")):
        gid = "mystery"
    elif any(k in name for k in ("科幻", "末世", "星际")):
        gid = "scifi_apocalypse"
    elif any(k in name for k in ("历史", "军事", "谍战")):
        gid = "history_spy"
    elif any(k in name for k in ("古言", "宅斗", "宫斗")):
        gid = "ancient_romance"
    elif any(k in name for k in ("现言", "甜宠", "婚恋")):
        gid = "modern_romance"
    elif any(k in name for k in ("种田", "年代", "乡村")):
        gid = "period_farming"
    elif any(k in name for k in ("战神", "赘婿", "神豪", "逆袭")):
        gid = "warlord"
    return {
        "id": gid, "name": name, "source": "tag-profile",
        "confidence": str(main.get("confidence") or "mid"),
    }


def _guess_genre(text: str) -> Dict[str, Any]:
    sample = text[:400000]
    scores = []
    for gid, name, kws in GENRE_KEYWORDS:
        hits = sum(sample.count(k) for k in kws)
        scores.append((hits, gid, name))
    scores.sort(reverse=True)
    top = scores[0]
    total = max(1, sum(x[0] for x in scores[:3]))
    return {
        "id": top[1], "name": top[2], "source": "keyword-heuristic",
        "confidence": round(min(1.0, top[0] / total), 3) if top[0] else 0.0,
    }


def _protagonists(deep: Path) -> List[Dict[str, Any]]:
    p = deep / "characters" / "characters.json"
    d = cfg.load_json(p, {}) or {}
    ct = cfg.load_asset("character-taxonomy.json", {}) or {}
    stop = set(ct.get("name_stop") or [])
    bad = set(ct.get("bad_chars") or [])
    out = []
    for c in (d.get("characters") or []):
        name = str(c.get("name") or "")
        if not name or name in stop or any(ch in bad for ch in name) or du.is_noise_entity(name):
            continue
        out.append({
            "name": name, "mentions": c.get("mentions"),
            "tier": c.get("tier"), "source": "characters.json",
        })
        if len(out) >= 8:
            break
    return out


def _naming_cues(text: str) -> Dict[str, Any]:
    sample = text[:800000]
    address = Counter()
    for pat in (r"[\u4e00-\u9fff]{1,2}(?:老板|老板娘|师父|师傅|师兄|师姐|师弟|师妹|大爷|大娘|叔|婶|哥|姐|爷|奶)",
                r"[小老阿][\u4e00-\u9fff]"):
        for m in re.finditer(pat, sample):
            address[m.group(0)] += 1
    surnames = Counter()
    for m in re.finditer(r"([赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦尤许何吕施张孔曹严华金魏陶姜]{1})[\u4e00-\u9fff]{1,2}", sample[:200000]):
        surnames[m.group(1)] += 1
    return {
        "address_forms": [{"form": k, "hits": v} for k, v in address.most_common(12)],
        "top_surnames": [{"surname": k, "hits": v} for k, v in surnames.most_common(12)],
        "nickname_patterns": [p for p in ("小X", "老X", "阿X") if re.search(p.replace("X", "[\u4e00-\u9fff]"), sample)],
    }


def _theme_candidates(text: str) -> List[Dict[str, Any]]:
    asset = cfg.load_asset("theme-taxonomy.json", {}) or {}
    sample = text[:600000]
    rows = []
    for t in asset.get("themes") or []:
        hits = sum(sample.count(k) for k in (t.get("keywords") or []))
        if hits:
            rows.append({"id": t.get("id"), "label": t.get("label"), "hits": hits, "pack": t.get("pack")})
    rows.sort(key=lambda x: -x["hits"])
    return rows[:10]


def build_profile(source: str, deep_dir: str | Path) -> Dict[str, Any]:
    deep = Path(deep_dir).expanduser().resolve()
    if deep.name != "deep-dive":
        deep = deep / "deep-dive"
    text, files = _source_text(source)
    chapter_info = ts.detect_chapter_pattern(text)
    tags = cfg.load_json(deep / "tags" / "tag-profile.json", {}) or {}
    genre = _genre_from_tags(tags) or _guess_genre(text)
    platform = cfg.platform_profile("tomato")
    profile = {
        "schema": "novel-style-forge/book-profile@1",
        "version": "1.0",
        "generated_at": cfg.now_iso(),
        "source": {
            "input": str(Path(source).expanduser().resolve()),
            "files": files,
            "chars": len(text),
        },
        "chapter_pattern": {
            "id": chapter_info.get("id") or "",
            "label": chapter_info.get("label") or "",
            "pattern": chapter_info.get("pattern") or "",
            "flags": chapter_info.get("flags") or "",
            "matches": chapter_info.get("matches") or 0,
            "confidence": chapter_info.get("confidence") or 0.0,
            "samples": chapter_info.get("samples") or [],
        },
        "genre": genre,
        "platform": {
            "id": "tomato", "name": platform.get("name") or "番茄小说",
            "profile_version": platform.get("version"),
            "effective_date": platform.get("effective_date"),
            "checked_at": platform.get("checked_at"),
            "channel": (tags.get("channel") or {}).get("recommended") if tags else None,
            "main_category": (tags.get("main_category") or {}).get("recommended") if tags else None,
            "tag_profile": str(deep / "tags" / "tag-profile.json") if (deep / "tags" / "tag-profile.json").is_file() else "",
        },
        "protagonist_candidates": _protagonists(deep),
        "naming_cues": _naming_cues(text),
        "theme_candidates": _theme_candidates(text),
        "source_relative_mode": "project-relative" if str(deep).split("/deep-dive")[0] in str(Path(source).resolve()) else "external-absolute",
    }
    return profile


def cmd_scan(args: argparse.Namespace) -> int:
    prof = build_profile(args.source, args.deep_dive)
    p = cfg.save_book_profile(args.deep_dive, prof)
    if args.json:
        print(json.dumps(prof, ensure_ascii=False, indent=2))
    else:
        print(f"单书画像已写入：{p}")
        print(f"章节规则：{prof['chapter_pattern'].get('label')}（命中 {prof['chapter_pattern'].get('matches')}，置信度 {prof['chapter_pattern'].get('confidence')}）")
        print(f"题材：{prof['genre'].get('name')}（{prof['genre'].get('source')}）")
        print(f"主角候选：{', '.join(x['name'] for x in prof['protagonist_candidates'][:3]) or '暂无（先跑 characters scan）'}")
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    d = cfg.load_book_profile(args.deep_dive)
    print(json.dumps(d, ensure_ascii=False, indent=2))
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="book_profile.py", description="单书自动画像（章节规则/题材/主角/命名/主题）")
    sub = ap.add_subparsers(dest="cmd", required=True)
    ps = sub.add_parser("scan", help="扫描源小说并写入 book-profile.json")
    ps.add_argument("source", help="源小说 txt 或目录")
    ps.add_argument("--deep-dive", required=True, help="项目 deep-dive 目录")
    ps.add_argument("--json", action="store_true")
    ps.set_defaults(func=cmd_scan)
    pp = sub.add_parser("show", help="显示已有 book-profile.json")
    pp.add_argument("deep_dive")
    pp.set_defaults(func=cmd_show)
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())