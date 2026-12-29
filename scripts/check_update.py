#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""版本检查：比对本地 VERSION 与 GitHub 最新 Release（本仓库唯一的联网脚本）。

设计原则：
- 默认离线。只有本脚本会发网络请求，且必须显式运行；preflight / 拆解命令都不会自动联网。
- 只请求一个公开接口：GET /repos/<repo>/releases/latest，不读取、不上传任何本地文本与小说内容。
- 结果缓存 24 小时（`.forge/update-check.json`），避免频繁请求；未授权 API 限 60 次/小时。

用法：
    python -X utf8 scripts/check_update.py              # 人类可读
    python -X utf8 scripts/check_update.py --json        # 机器可读
    python -X utf8 scripts/check_update.py --quiet       # 只在有新版本时 exit 1
    python -X utf8 scripts/check_update.py --force       # 忽略缓存，强制联网
    python -X utf8 scripts/check_update.py --ttl 6       # 缓存有效期改为 6 小时
    python -X utf8 scripts/check_update.py --repo owner/name

退出码：0 已是最新；1 有新版本；2 检查失败（离线 / 限流 / 接口异常）。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_REPO = "aimeeby168/novel-style-forge"
CACHE_FILE = ROOT / ".forge" / "update-check.json"
DEFAULT_TTL_HOURS = 24.0
API_TIMEOUT = 8

MIN_PYTHON = (3, 11)
if sys.version_info < MIN_PYTHON:
    sys.stderr.write(
        "[FAIL] 环境要求不满足：需要 Python 3.11 及以上，当前为 %d.%d.%d。\n"
        % (sys.version_info.major, sys.version_info.minor, sys.version_info.micro)
    )
    raise SystemExit(1)


def read_local_version() -> str:
    p = ROOT / "VERSION"
    if not p.is_file():
        raise SystemExit(f"[FAIL] 找不到 VERSION 文件：{p}")
    return p.read_text(encoding="utf-8").strip()


def split_version(text: str) -> Tuple[Tuple[int, int, int], str]:
    """把 v3.16.1 / 3.16 / 3.17.0-rc1 拆成 ((3,16,1), "rc1")。"""
    raw = (text or "").strip().lstrip("vV")
    main, _, pre = raw.partition("-")
    nums = []
    for part in main.split("."):
        m = re.match(r"\d+", part)
        nums.append(int(m.group()) if m else 0)
    while len(nums) < 3:
        nums.append(0)
    return (nums[0], nums[1], nums[2]), pre.strip()


def compare(a: str, b: str) -> int:
    """a < b 返回 -1，相等 0，a > b 返回 1。预发布版（-rc）低于同号正式版。"""
    na, pa = split_version(a)
    nb, pb = split_version(b)
    if na != nb:
        return -1 if na < nb else 1
    if pa == pb:
        return 0
    if not pa:
        return 1
    if not pb:
        return -1
    return -1 if pa < pb else 1


def load_cache() -> Optional[Dict[str, Any]]:
    try:
        return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return None


def save_cache(data: Dict[str, Any]) -> None:
    try:
        CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        CACHE_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass  # 缓存写不进去不影响主流程


def cache_age_hours(cache: Dict[str, Any]) -> float:
    ts = cache.get("checked_at_epoch")
    if not isinstance(ts, (int, float)):
        return 1e9
    return max(0.0, (time.time() - ts) / 3600.0)


def fetch_latest(repo: str, timeout: int) -> Dict[str, Any]:
    """请求 GitHub 最新 Release。失败抛 RuntimeError（带人话说明）。"""
    url = f"https://api.github.com/repos/{repo}/releases/latest"
    req = urllib.request.Request(url, method="GET")
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("User-Agent", "novel-style-forge-check-update")
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise RuntimeError(f"仓库或 Release 不存在：{repo}（404）")
        if e.code in (403, 429):
            raise RuntimeError(
                f"触发 GitHub 限流（{e.code}）：未登录每小时 60 次，可设置环境变量 GITHUB_TOKEN 提高额度"
            )
        raise RuntimeError(f"GitHub 接口返回 {e.code}")
    except urllib.error.URLError as e:
        raise RuntimeError(f"网络不可用：{e.reason}")
    except Exception as e:  # noqa: BLE001 - 任何异常都归为“检查失败”
        raise RuntimeError(f"请求失败：{e}")
    return {
        "tag": (payload.get("tag_name") or "").strip(),
        "name": (payload.get("name") or "").strip(),
        "url": (payload.get("html_url") or "").strip(),
        "published_at": (payload.get("published_at") or "").strip(),
    }


def resolve(repo: str, ttl: float, force: bool, timeout: int) -> Dict[str, Any]:
    """返回 {tag, url, published_at, source}；网络失败回退缓存，标记 source=cache-stale。"""
    cache = load_cache()
    if not force and cache and cache.get("repo") == repo and cache_age_hours(cache) < ttl:
        return {
            "tag": cache.get("tag", ""),
            "name": cache.get("name", ""),
            "url": cache.get("url", ""),
            "published_at": cache.get("published_at", ""),
            "source": "cache",
        }
    try:
        info = fetch_latest(repo, timeout)
        info["source"] = "network"
        save_cache({
            "repo": repo,
            "tag": info["tag"],
            "name": info.get("name", ""),
            "url": info.get("url", ""),
            "published_at": info.get("published_at", ""),
            "checked_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "checked_at_epoch": time.time(),
        })
        return info
    except RuntimeError as e:
        # 只有缓存来自同一仓库时才允许回退，否则宁可报错也不给错版本号
        if cache and cache.get("tag") and cache.get("repo") == repo:
            stale = dict(cache)
            stale["source"] = "cache-stale"
            stale["error"] = str(e)
            return stale
        raise


def main() -> int:
    ap = argparse.ArgumentParser(description="检查 novel-style-forge 是否有新版本（唯一联网点）")
    ap.add_argument("--repo", default=DEFAULT_REPO, help=f"GitHub 仓库，默认 {DEFAULT_REPO}")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    ap.add_argument("--quiet", action="store_true", help="静默：仅在发现新版本时返回 exit 1")
    ap.add_argument("--force", action="store_true", help="忽略缓存，强制联网")
    ap.add_argument("--ttl", type=float, default=DEFAULT_TTL_HOURS, help="缓存有效期（小时），默认 24")
    ap.add_argument("--timeout", type=int, default=API_TIMEOUT, help="请求超时（秒），默认 8")
    args = ap.parse_args()

    local = read_local_version()
    try:
        info = resolve(args.repo, args.ttl, args.force, args.timeout)
    except RuntimeError as e:
        if args.json:
            print(json.dumps({"local": local, "error": str(e)}, ensure_ascii=False, indent=2))
        elif not args.quiet:
            print(f"[FAIL] 版本检查失败：{e}")
            print(f"       本地版本：{local}（无法确认是否有更新）")
            print(f"       离线时可直接看：https://github.com/{args.repo}/releases")
        return 2

    latest = info["tag"]
    outdated = bool(latest) and compare(local, latest) < 0
    result = {
        "local": local,
        "latest": latest,
        "latest_name": info.get("name", ""),
        "outdated": outdated,
        "url": info.get("url", ""),
        "published_at": info.get("published_at", ""),
        "source": info.get("source", ""),
    }
    if info.get("error"):
        result["error"] = info["error"]

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 1 if outdated else (2 if info.get("source") == "cache-stale" else 0)

    if args.quiet:
        if info.get("source") == "cache-stale":
            return 2
        return 1 if outdated else 0

    if not latest:
        print(f"[WARN] 未取到远端版本号，本地为 {local}")
        return 2

    stale = info.get("source") == "cache-stale"
    note = "（缓存结果，可加 --force 重新联网）" if info.get("source") in ("cache", "cache-stale") else ""
    if outdated:
        print(f"[UPDATE] 有新版本：本地 {local} → 最新 {latest}{note}")
        if info.get("published_at"):
            print(f"         发布时间：{info['published_at']}")
        print(f"         更新方式一（git 安装）：git -C \"{ROOT}\" pull")
        print(f"         更新方式二（zip 安装）：下载 {args.repo} 的 {latest} 发行包覆盖本目录")
        print(f"         发布页：{info.get('url') or 'https://github.com/' + args.repo + '/releases'}")
    else:
        print(f"[OK] 已是最新：本地 {local}，远端最新 {latest}{note}")
    if info.get("error"):
        print(f"[WARN] 联网失败，以下为上次缓存结果：{info['error']}")
    if stale:
        return 2
    return 1 if outdated else 0


if __name__ == "__main__":
    raise SystemExit(main())
