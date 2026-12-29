#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
human_texture_full.py — 人情味拆解一键入口

用法：
  python -X utf8 scripts/human_texture_full.py "<小说txt>" "<该项目目录>"
  python -X utf8 scripts/human_texture_full.py "<小说txt>" "<该项目目录>" --max-samples 25
  python -X utf8 scripts/human_texture_full.py "<小说txt>" "<该项目目录>" --json

说明：
  - 输入项目目录或 deep-dive 目录均可；
  - 自动完成 L0 通用手法 + L1 题材包 + L2 单书层（book-profile/book-lexicon/feedback）自识别；
  - 新手法/新场景/新反例/新称谓/新时间词自动追加到 L2（带证据、可回滚）；
  - 跨书复现只生成 proposals，不自动写 L0；L1/L0 晋升需 human_texture.py promote 显式确认；
  - 完成后尝试重建项目总入口与报告政策（失败不影响扫描产物）。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import config_loader as cfg
import human_texture as ht


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="人情味拆解一键入口（自识别 + 自动进化）")
    ap.add_argument("source", help="源小说 txt 或目录")
    ap.add_argument("project", help="项目目录或 deep-dive 目录")
    ap.add_argument("--cards", default="", help="人工卡目录（默认 human-texture/cards）")
    ap.add_argument("--max-samples", type=int, default=0, help="最大采样数（默认 25）")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    try:
        rep = ht.scan(args.source, args.project, cards_path=args.cards, max_samples=args.max_samples)
    except Exception as e:  # noqa: BLE001
        print(f"错误：{type(e).__name__}: {e}")
        return 1
    deep = ht._deep_of(args.project)
    # 轻量刷新总入口与政策（失败不阻塞）
    try:
        import entity_index as ei
        import report_policy as rp
        ei.write_entity_index(deep)
        rp.apply_all(deep)
    except Exception as e:  # noqa: BLE001
        if args.json:
            print(json.dumps({"warning": f"总入口刷新失败：{e}"}, ensure_ascii=False), file=sys.stderr)
    if args.json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    else:
        s = rep["summary"]
        print(f"人情味拆解完成：{rep['outputs']['json']}")
        print(f"章节 {s['chapters']}｜正例 {s['candidate_positive']}｜高置信 {s['high_confidence']}｜采样 {s['samples']}｜缺口 {s['gaps']}")
        print(f"L2 自动添加：{s['auto_added']}｜跨书提议：{s['proposals']}｜零专名违规：{s['zero_proper_name_violations']}")
        print(f"HTML：{rep['outputs']['html']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())