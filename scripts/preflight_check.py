#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""仓库提交前自检脚本（无第三方依赖）。

用法：
    python -X utf8 scripts/preflight_check.py
    python -X utf8 scripts/preflight_check.py --quiet
    python -X utf8 scripts/preflight_check.py --check-update   # 额外联网比对最新 Release（默认不做）

检查项：
1. 必要仓库文件是否存在（README/LICENSE/VERSION/CHANGELOG/CONTRIBUTING/SKILL.md 等）
2. VERSION 与 SKILL.md 版本号是否一致
3. SKILL.md frontmatter 是否包含 name / description
4. scripts/*.py 是否全部语法可编译
5. assets/**/*.json 是否全部为合法 JSON
6. 是否残留 __pycache__ / .pyc
7. scripts/*.py 是否含明显个人绝对路径（提醒项，不失败）
8. 核心 CLI 的 --help 是否可运行
9. README 顶部“版本亮点”区是否按 SemVer 严格降序、最新版本置顶、无重复

退出码：0 全部通过；1 存在失败项。`--check-update` 只打印版本信息，不影响退出码。
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import List, Tuple

ROOT = Path(__file__).resolve().parent.parent

MIN_PYTHON = (3, 11)
if sys.version_info < MIN_PYTHON:
    sys.stderr.write(
        "[FAIL] 环境要求不满足：需要 Python %d.%d 及以上，当前为 %d.%d.%d。\n"
        "       本项目使用 3.11+ 语法（f-string 表达式规则、内置泛型等），"
        "3.9/3.10 会在导入阶段直接语法报错。\n"
        "       请升级 Python 后重试，详见 README「环境要求」。\n"
        % (MIN_PYTHON[0], MIN_PYTHON[1],
           sys.version_info.major, sys.version_info.minor, sys.version_info.micro)
    )
    raise SystemExit(1)

REQUIRED = [
    "README.md", "LICENSE", "VERSION", "CHANGELOG.md", "CONTRIBUTING.md",
    "pyproject.toml",
    "CODE_OF_CONDUCT.md", "SECURITY.md", "SKILL.md", ".gitignore",
    ".github/workflows/validate.yml", "docs/DIRECTORY_STRUCTURE.md",
    "docs/RELEASE_CHECKLIST.md", "docs/GITHUB_PUBLISH_GUIDE.md",
    "references/16-martial-atlas.md", "references/17-performance-atlas.md", "references/18-plot-atlas.md",
    "references/19-style-spec-and-coach.md", "references/20-project-workspace.md",
    "references/21-meridians-and-3d-body.md", "references/22-martial-manual-framework.md",
    "references/23-arts-atlas.md", "references/24-costume-identity-lifecycle.md",
    "references/25-coach-integration-and-health.md",
    "scripts/martial_atlas.py", "scripts/meridian_atlas.py", "scripts/manual_forge.py", "scripts/entity_index.py", "scripts/performance_atlas.py", "scripts/plot_atlas.py",
    "scripts/arts_atlas.py", "scripts/identity_atlas.py", "scripts/health_report.py",
    "scripts/style_thresholds.py", "scripts/style_spec.py", "scripts/report_policy.py", "scripts/coach.py",
    "scripts/discovery_utils.py", "scripts/enemy_discovery.py", "scripts/capability_discovery.py", "scripts/evidence_pack.py",
    "scripts/project_space.py",
    "scripts/check_update.py",
    "scripts/config_loader.py", "scripts/text_structure.py", "scripts/book_profile.py", "scripts/evolve.py",
    "scripts/timeline_atlas.py", "assets/timeline-taxonomy.json", "references/27-timeline-atlas.md",
    "scripts/human_texture.py", "scripts/human_texture_full.py", "assets/human-texture-taxonomy.json",
    "assets/human-texture-learned.json", "references/28-human-texture.md",
    "scripts/economy_check.py", "references/30-economy.md",
    "scripts/economy_atlas.py", "assets/economy-taxonomy.json", "references/32-economy-atlas.md",
    "scripts/combat_atlas.py", "scripts/combat_report.py", "assets/combat-taxonomy.json", "assets/combat-learned.json", "references/33-combat-atlas.md",
    "scripts/pipeline.py", "scripts/run_ledger.py", "scripts/ops_audit.py", "assets/pipeline-defaults.json", "references/34-pipeline-and-audit.md",
    "scripts/auto_confirm.py", "assets/auto-policy.json", "references/35-auto-confirm.md",
    "scripts/health_heal.py", "scripts/auto_prepare.py", "assets/heal-policy.json", "references/36-health-smart-heal.md",
    "scripts/review_ui.py", "scripts/incremental_update.py", "scripts/consistency_audit.py",
    "references/37-review-console.md", "references/38-incremental-update.md", "references/39-consistency-audit.md",
    "scripts/style_gap.py", "assets/style-gap-policy.json", "references/40-switch-style-gap.md",
    "scripts/narrator_profile.py", "assets/narrator-attitude.json", "references/42-narrator-attitude.md",
    "scripts/deep_coding.py", "assets/coding-taxonomy.json", "references/41-four-level-workbench.md",
    "scripts/imitation_bridge.py", "references/43-imitation-bridge.md",
    "scripts/genre_profile.py", "scripts/genre_router.py", "scripts/genre_regression.py",
    "assets/genre-profiles.json", "assets/genre-packs/_generic.json", "references/44-genre-router-and-evolution.md",
    "assets/world-taxonomy.json", "assets/character-taxonomy.json", "assets/craft-taxonomy.json",
    "assets/identity-taxonomy.json", "assets/theme-taxonomy.json", "assets/module-registry.json",
    "assets/policy-defaults.json", "assets/asset-changelog.json",
    "assets/platform-profiles/tomato/2026-12.json",
    "references/26-evolution-and-config.md",
    "tests/gold/zhuangshendao-capability.json", "tests/gold/xiangcun-characters.json",
    "assets/effects-taxonomy.json",
    "assets/enemy-taxonomy.json", "assets/enemy-schema.json", "assets/enemy-templates/person_boss.json",
    "assets/manual-taxonomy.json", "assets/manual-schema.json", "assets/manual-templates/classic_manual.json",
    "assets/style-thresholds.json",
    "assets/meridians-data.json",
    "assets/martial-manual-template.json",
    "assets/martial-manual-example.json",
    "assets/arts-taxonomy.json",
    "assets/arts-carrier-template.json",
    "assets/costume-card.template.json",
    "assets/identity-card.template.json",
]
CORE_CLIS = ["style_forge.py", "deep_dive.py", "gate_audit.py", "book_scan.py", "book_profile.py", "evolve.py", "timeline_atlas.py", "human_texture.py", "human_texture_full.py", "economy_check.py", "economy_atlas.py", "combat_atlas.py", "combat_report.py", "pipeline.py", "run_ledger.py", "ops_audit.py", "auto_confirm.py", "health_heal.py", "review_ui.py", "incremental_update.py", "consistency_audit.py", "style_gap.py", "narrator_profile.py", "deep_coding.py", "imitation_bridge.py", "genre_profile.py", "genre_router.py", "genre_regression.py"]


def _version_tuple(raw: str) -> Tuple[int, int, int]:
    """把 X.Y / X.Y.Z 统一成可比较的三段元组。"""
    parts = [int(x) for x in raw.split(".")]
    while len(parts) < 3:
        parts.append(0)
    return (parts[0], parts[1], parts[2])


def check_readme_version_highlights(version: str) -> List[str]:
    """校验 README 顶部“版本亮点”区的版本顺序与当前 VERSION 一致。

    规则（与 docs/GITHUB_STANDARD.md、docs/RELEASE_CHECKLIST.md 同步）：
    - 仅在 README 第一个二级标题之前查找 `> **vX.Y[.Z] 标题**：说明` 条目；
    - 必须按 SemVer 严格降序，最新版本置顶，禁止把新版本追加到底部；
    - 同一版本只允许出现一次；
    - 最顶部条目必须等于 VERSION（X.Y 视为 X.Y.0）。
    """
    errs: List[str] = []
    readme = ROOT / "README.md"
    if not readme.is_file():
        return errs  # 缺文件由 REQUIRED 检查报错
    entries = []
    for lineno, line in enumerate(readme.read_text(encoding="utf-8").splitlines(), 1):
        if line.startswith("## "):
            break
        m = re.match(r"^>\s*\*\*v?(\d+(?:\.\d+){1,2})(?=[\s：:·—\-*])", line)
        if m:
            raw = m.group(1)
            entries.append((_version_tuple(raw), raw, lineno))

    if not entries:
        errs.append(
            "README 顶部缺少版本亮点条目（格式：`> **vX.Y.Z 标题**：说明`，置于第一个二级标题之前）"
        )
        return errs

    if version and entries[0][0] != _version_tuple(version):
        errs.append(
            f"README 版本亮点首条为 v{entries[0][1]}（第 {entries[0][2]} 行），"
            f"应为当前 VERSION v{version}（最新版本置顶）"
        )

    seen = {}
    for idx, (ver, raw, lineno) in enumerate(entries):
        if ver in seen:
            errs.append(
                f"README 版本亮点重复：v{raw}（第 {seen[ver]} 行与第 {lineno} 行）"
            )
        else:
            seen[ver] = lineno
        if idx > 0:
            prev_ver, prev_raw, prev_line = entries[idx - 1]
            if prev_ver <= ver:
                errs.append(
                    "README 版本亮点未按 SemVer 严格降序："
                    f"第 {prev_line} 行 v{prev_raw} 应高于第 {lineno} 行 v{raw}（新版本插入顶部，不追加到底部）"
                )
    return errs


def check() -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    warnings: List[str] = []

    for rel in REQUIRED:
        if not (ROOT / rel).is_file():
            errors.append(f"缺少必要文件：{rel}")

    # 版本一致性
    version = ""
    vp = ROOT / "VERSION"
    if vp.is_file():
        version = vp.read_text(encoding="utf-8").strip()
        if not re.fullmatch(r"\d+\.\d+\.\d+", version):
            errors.append(f"VERSION 不是语义化版本号：{version!r}")
    skill = ROOT / "SKILL.md"
    if skill.is_file():
        text = skill.read_text(encoding="utf-8")
        m = re.search(r"^---\s*\n(.*?)\n---", text, re.S)
        if not m:
            errors.append("SKILL.md 缺少 YAML frontmatter（--- ... ---）")
        else:
            fm = m.group(1)
            if not re.search(r"^name:\s*\S+", fm, re.M):
                errors.append("SKILL.md frontmatter 缺少 name")
            if not re.search(r"^description:\s*", fm, re.M):
                errors.append("SKILL.md frontmatter 缺少 description")
        short_ver = ".".join(version.split(".")[:2]) if version else ""
        if short_ver and f"v{short_ver}" not in text:
            errors.append(f"SKILL.md 未出现与 VERSION 一致的 v{short_ver}")

    # README 顶部版本亮点：严格降序、最新置顶、无重复
    errors.extend(check_readme_version_highlights(version))

    # Python 语法
    py_files = sorted((ROOT / "scripts").glob("*.py")) if (ROOT / "scripts").is_dir() else []
    if len(py_files) < 20:
        errors.append(f"scripts/*.py 数量不足（{len(py_files)}，期望 ≥20）")
    for p in py_files:
        try:
            ast.parse(p.read_text(encoding="utf-8"))
        except Exception as e:
            errors.append(f"Python 语法错误：{p.relative_to(ROOT)} -> {e}")

    # JSON 资源
    assets = ROOT / "assets"
    if assets.is_dir():
        for p in sorted(assets.rglob("*.json")):
            try:
                json.loads(p.read_text(encoding="utf-8"))
            except Exception as e:
                errors.append(f"JSON 无效：{p.relative_to(ROOT)} -> {e}")

    # 缓存残留
    for p in ROOT.rglob("__pycache__"):
        errors.append(f"发现缓存目录，提交前请删除：{p.relative_to(ROOT)}")
    for p in ROOT.rglob("*.pyc"):
        errors.append(f"发现 .pyc 文件，提交前请删除：{p.relative_to(ROOT)}")

    # 个人绝对路径提醒（不失败）
    abs_pat = re.compile(r"[A-Za-z]:\\Users\\|[A-Za-z]:\\小说|/Users/[^/\s]+/|/home/[^/\s]+/")
    for p in py_files:
        if p.name == "preflight_check.py":
            continue
        for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if abs_pat.search(line) and "example" not in line.lower():
                warnings.append(f"疑似个人绝对路径：{p.relative_to(ROOT)}:{i}")
                break

    # 核心 CLI 可运行
    for name in CORE_CLIS:
        p = ROOT / "scripts" / name
        if not p.is_file():
            errors.append(f"缺少核心脚本：scripts/{name}")
            continue
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        r = subprocess.run([sys.executable, "-X", "utf8", str(p), "--help"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           cwd=str(ROOT), env=env)
        if r.returncode != 0:
            errors.append(f"CLI --help 失败：scripts/{name}（exit {r.returncode}）")

    return errors, warnings


def report_update(quiet: bool) -> None:
    """按需调用 check_update.py；联网失败只提示，不影响自检结论。"""
    p = ROOT / "scripts" / "check_update.py"
    if not p.is_file():
        if not quiet:
            print("[WARN] 未找到 scripts/check_update.py，跳过版本检查")
        return
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, "-X", "utf8", str(p)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       cwd=str(ROOT), env=env)
    out = (r.stdout or "").strip()
    err = (r.stderr or "").strip()
    if not quiet:
        print("-" * 48)
        if out:
            print(out)
        if err:
            print(err)


def main() -> int:
    ap = argparse.ArgumentParser(description="novel-style-forge 仓库提交前自检")
    ap.add_argument("--quiet", action="store_true", help="只输出失败项")
    ap.add_argument("--check-update", action="store_true",
                    help="额外联网比对 GitHub 最新 Release（默认不做，离线环境可忽略）")
    args = ap.parse_args()
    errors, warnings = check()
    if not args.quiet:
        print(f"仓库：{ROOT}")
        print(f"Python：{sys.version.split()[0]}")
        print("-" * 48)
    if warnings and not args.quiet:
        for w in warnings:
            print(f"[WARN] {w}")
    if errors:
        for e in errors:
            print(f"[FAIL] {e}")
        print(f"\n自检未通过：{len(errors)} 项失败")
        return 1
    if not args.quiet:
        print(f"[OK] 必要文件、版本号、README 版本亮点降序、frontmatter、Python 语法、JSON 资源、CLI 自检全部通过")
        if warnings:
            print(f"[OK] 共 {len(warnings)} 条提醒（不阻塞提交）")
    if args.check_update:
        report_update(args.quiet)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())