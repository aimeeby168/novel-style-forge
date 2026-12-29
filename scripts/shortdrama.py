#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
shortdrama.py — 短剧结构化流水线 v2

五类结构化 JSON：
  drama.json / outline.json / characters.json / art.json / script.json / storyboard.json

子命令：
  init    <dir> [--title ...] [--genre ...] [--episode-count 12]
  check   <dir> [--strict] [--json]     质量门 + 生成 reports/quality-gate.{md,json,html}
  render  <dir>                         质量门 + 分镜表 + Seedance/H3 导出
  export  <dir> [--format seedance|h3|all]

退出码：0 正常；1 参数/文件/JSON 错误；2 --strict 且质量门非 PASS。
"""
from __future__ import annotations

import argparse
import html
import json
import shutil
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_DIR = ROOT / "assets" / "shortdrama-template"
BEIJING = timezone(timedelta(hours=8))

VALID_SHOT_SIZES = {"大远景", "远景", "全景", "中景", "中近景", "近景", "特写", "大特写"}
FILES = ("drama.json", "outline.json", "characters.json", "art.json", "script.json", "storyboard.json")


def now_bj() -> str:
    return datetime.now(BEIJING).isoformat(timespec="seconds")


def safe_console(text: str = "") -> None:
    try:
        print(text)
    except UnicodeEncodeError:
        print(text.encode("utf-8", errors="replace").decode(sys_stdout_encoding(), errors="replace"))


def sys_stdout_encoding() -> str:
    import sys
    return getattr(sys.stdout, "encoding", None) or "utf-8"


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def dump_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def s(v: Any) -> str:
    return str(v).strip() if v is not None else ""


# ---------------------------------------------------------------------------
# init
# ---------------------------------------------------------------------------

def cmd_init(args: argparse.Namespace) -> int:
    target = Path(args.dir).expanduser().resolve()
    target.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        src = TEMPLATE_DIR / name
        dst = target / name
        if not src.exists():
            safe_console(f"错误：模板缺失 {src}")
            return 1
        if not dst.exists():
            shutil.copy2(src, dst)
        elif args.force:
            shutil.copy2(src, dst)
    drama = load_json(target / "drama.json")
    if args.title:
        drama["title"] = args.title
    if args.genre:
        drama["genre"] = args.genre
    if args.episode_count:
        drama["episode_count"] = int(args.episode_count)
    if args.ratio:
        drama["aspect_ratio"] = args.ratio
    dump_json(target / "drama.json", drama)
    (target / "reports").mkdir(exist_ok=True)
    safe_console(f"[OK] 短剧项目已初始化: {target}")
    safe_console("  drama.json / outline.json / characters.json / art.json / script.json / storyboard.json")
    safe_console("下一步：填 outline → characters → art → script → storyboard，然后 check / render。")
    return 0


# ---------------------------------------------------------------------------
# check
# ---------------------------------------------------------------------------

def check_project(drama_dir: Path) -> Dict[str, Any]:
    issues: List[Dict[str, str]] = []

    def fail(code: str, msg: str) -> None:
        issues.append({"level": "fail", "code": code, "message": msg})

    def warn(code: str, msg: str) -> None:
        issues.append({"level": "warn", "code": code, "message": msg})

    data: Dict[str, Any] = {}
    missing = []
    for name in FILES:
        p = drama_dir / name
        if not p.exists():
            missing.append(name)
            continue
        try:
            data[name] = load_json(p)
        except Exception as e:  # noqa: BLE001
            fail("JSON_INVALID", f"{name} 解析失败：{e}")
    for name in missing:
        fail("FILE_MISSING", f"缺少文件 {name}")
    if missing or any(i["code"] == "JSON_INVALID" for i in issues):
        return _result(issues, {})

    drama = data["drama.json"] if isinstance(data["drama.json"], dict) else {}
    outline = data["outline.json"] if isinstance(data["outline.json"], dict) else {}
    chars_doc = data["characters.json"] if isinstance(data["characters.json"], dict) else {}
    art = data["art.json"] if isinstance(data["art.json"], dict) else {}
    script = data["script.json"] if isinstance(data["script.json"], dict) else {}
    board = data["storyboard.json"] if isinstance(data["storyboard.json"], dict) else {}

    # drama
    for field in ("title", "genre", "logline"):
        if not s(drama.get(field)):
            warn("DRAMA_FIELD_EMPTY", f"drama.json 的 {field} 为空")
    expected_eps = int(drama.get("episode_count") or 0)
    if expected_eps <= 0:
        fail("EPISODE_COUNT_INVALID", "drama.json 的 episode_count 必须为正整数")
    dur_range = drama.get("episode_duration_sec") or [60, 120]
    if not (isinstance(dur_range, list) and len(dur_range) == 2 and 0 < dur_range[0] <= dur_range[1]):
        warn("DURATION_RANGE_INVALID", "drama.json 的 episode_duration_sec 建议为 [min,max]")
        dur_range = [60, 120]

    # outline
    outline_eps = outline.get("episodes") if isinstance(outline.get("episodes"), list) else []
    if not outline_eps:
        fail("OUTLINE_EMPTY", "outline.json 的 episodes 为空")
    outline_nums = []
    for ep in outline_eps:
        if not isinstance(ep, dict):
            continue
        num = ep.get("ep")
        if not isinstance(num, int) or num <= 0:
            fail("OUTLINE_EP_INVALID", f"outline 存在非法集号: {num!r}")
        else:
            outline_nums.append(num)
        if not s(ep.get("hook")):
            warn("OUTLINE_HOOK_EMPTY", f"第 {num} 集缺少开场钩子 hook")
        if not s(ep.get("synopsis")):
            warn("OUTLINE_SYNOPSIS_EMPTY", f"第 {num} 集缺少 synopsis")
        if not s(ep.get("next_hook")):
            warn("OUTLINE_NEXT_HOOK_EMPTY", f"第 {num} 集缺少结尾钩子 next_hook")
    if len(outline_nums) != len(set(outline_nums)):
        fail("OUTLINE_EP_DUPLICATE", "outline 集号重复")
    elif outline_nums and sorted(outline_nums) != list(range(1, len(outline_nums) + 1)):
        warn("OUTLINE_EP_SEQUENCE", f"outline 集号不连续：{sorted(outline_nums)[:10]}…")
    if expected_eps and len(outline_nums) < expected_eps:
        warn("OUTLINE_INCOMPLETE", f"大纲已填 {len(outline_nums)}/{expected_eps} 集")

    # characters
    roles = chars_doc.get("roles") if isinstance(chars_doc.get("roles"), list) else []
    role_ids: List[str] = []
    if not roles:
        fail("CHARACTERS_EMPTY", "characters.json 的 roles 为空")
    for r in roles:
        if not isinstance(r, dict):
            continue
        rid = s(r.get("id"))
        if not rid:
            fail("ROLE_ID_EMPTY", "角色缺少 id")
            continue
        if rid in role_ids:
            fail("ROLE_ID_DUPLICATE", f"角色 id 重复：{rid}")
        role_ids.append(rid)
        if not s(r.get("name")):
            fail("ROLE_NAME_EMPTY", f"角色 {rid} 缺少 name")
        for f in ("goal", "fear", "voice"):
            if not s(r.get(f)):
                warn("ROLE_FIELD_EMPTY", f"角色 {rid} 缺少 {f}")
    role_set = set(role_ids)

    # art
    style = art.get("style_bible") if isinstance(art.get("style_bible"), dict) else {}
    if not style:
        warn("ART_STYLE_EMPTY", "art.json 缺少 style_bible")
    else:
        for f in ("visual_style", "tone", "lighting"):
            if not s(style.get(f)):
                warn("ART_STYLE_FIELD_EMPTY", f"art.json style_bible 缺少 {f}")
    art_chars = {s(x.get("id")): x for x in (art.get("characters") or []) if isinstance(x, dict)}
    for rid in role_ids:
        if rid not in art_chars:
            warn("ART_CHAR_MISSING", f"角色 {rid} 缺少美术定妆条目（art.characters）")
    art_locs = {s(x.get("id")): x for x in (art.get("locations") or []) if isinstance(x, dict)}
    if not art_locs:
        warn("ART_LOCATIONS_EMPTY", "art.json 缺少 locations")

    # script
    script_eps = script.get("episodes") if isinstance(script.get("episodes"), list) else []
    if not script_eps:
        fail("SCRIPT_EMPTY", "script.json 的 episodes 为空")
    scene_index: Dict[Tuple[int, int], Dict[str, Any]] = {}
    script_ep_nums: List[int] = []
    scene_count = 0
    dialogue_count = 0
    for ep in script_eps:
        if not isinstance(ep, dict):
            continue
        ep_no = ep.get("ep")
        if not isinstance(ep_no, int):
            fail("SCRIPT_EP_INVALID", f"script 集号非法：{ep_no!r}")
            continue
        if ep_no in script_ep_nums:
            fail("SCRIPT_EP_DUPLICATE", f"script 集号重复：{ep_no}")
        script_ep_nums.append(ep_no)
        scenes = ep.get("scenes") if isinstance(ep.get("scenes"), list) else []
        if not scenes:
            fail("SCRIPT_SCENES_EMPTY", f"第 {ep_no} 集没有场景")
            continue
        hook_flag = False
        for idx, sc in enumerate(scenes, 1):
            if not isinstance(sc, dict):
                continue
            scene_count += 1
            sno = sc.get("scene_no") if isinstance(sc.get("scene_no"), int) else idx
            if (ep_no, sno) in scene_index:
                fail("SCRIPT_SCENE_DUPLICATE", f"第 {ep_no} 集场景号重复：{sno}")
            scene_index[(ep_no, sno)] = sc
            loc = s(sc.get("location_id"))
            if not loc:
                fail("SCENE_LOCATION_EMPTY", f"第 {ep_no} 集第 {sno} 场缺少 location_id")
            elif loc not in art_locs:
                fail("ART_LOCATION_MISSING", f"第 {ep_no} 集第 {sno} 场引用了未定义地点 {loc}")
            for f in ("goal", "conflict", "turn"):
                if not s(sc.get(f)):
                    fail("SCENE_ARC_MISSING", f"第 {ep_no} 集第 {sno} 场缺少 {f}")
            for cid in sc.get("characters") or []:
                if s(cid) not in role_set and s(cid) not in ("旁白", "群演"):
                    fail("SCRIPT_CHARACTER_UNKNOWN", f"第 {ep_no} 集第 {sno} 场角色未登记：{cid}")
            dlg = sc.get("dialogue") if isinstance(sc.get("dialogue"), list) else []
            if not dlg:
                warn("SCENE_DIALOGUE_EMPTY", f"第 {ep_no} 集第 {sno} 场没有台词")
            for line in dlg:
                if not isinstance(line, dict):
                    continue
                dialogue_count += 1
                spk = s(line.get("speaker"))
                if spk not in role_set and spk not in ("旁白", "群演"):
                    fail("DIALOGUE_SPEAKER_UNKNOWN", f"第 {ep_no} 集第 {sno} 场台词说话人未登记：{spk}")
                if not s(line.get("line")):
                    warn("DIALOGUE_LINE_EMPTY", f"第 {ep_no} 集第 {sno} 场存在空台词")
            if sc.get("hook_end") is True:
                hook_flag = True
        if not hook_flag:
            warn("SCRIPT_HOOK_END_MISSING", f"第 {ep_no} 集没有任何场景标记 hook_end=true")
    for ep in outline_eps:
        n = ep.get("ep") if isinstance(ep, dict) else None
        if isinstance(n, int) and n not in script_ep_nums:
            warn("SCRIPT_EP_MISSING", f"第 {n} 集在 outline 中存在但 script 缺失")

    # storyboard
    shots = board.get("shots") if isinstance(board.get("shots"), list) else []
    if not shots:
        fail("STORYBOARD_EMPTY", "storyboard.json 的 shots 为空")
    shot_ids = set()
    shot_by_scene: Dict[Tuple[int, int], List[Dict[str, Any]]] = defaultdict(list)
    dur_by_ep: Dict[int, float] = defaultdict(float)
    for sh in shots:
        if not isinstance(sh, dict):
            continue
        sid = s(sh.get("shot_id"))
        if not sid:
            fail("SHOT_ID_EMPTY", "存在缺少 shot_id 的分镜")
        elif sid in shot_ids:
            fail("SHOT_ID_DUPLICATE", f"分镜 id 重复：{sid}")
        shot_ids.add(sid)
        ep_no = sh.get("ep")
        sno = sh.get("scene_no")
        if not isinstance(ep_no, int) or not isinstance(sno, int):
            fail("SHOT_REF_INVALID", f"分镜 {sid} 的 ep/scene_no 非法")
            continue
        if (ep_no, sno) not in scene_index:
            fail("SHOT_SCENE_UNKNOWN", f"分镜 {sid} 引用了不存在的场次 E{ep_no}-S{sno}")
        shot_by_scene[(ep_no, sno)].append(sh)
        dur = sh.get("duration_sec")
        if not isinstance(dur, (int, float)) or dur <= 0:
            fail("SHOT_DURATION_INVALID", f"分镜 {sid} 的 duration_sec 非法：{dur!r}")
        else:
            if dur < 1 or dur > 12:
                warn("SHOT_DURATION_RANGE", f"分镜 {sid} 时长 {dur}s 超出建议 1–12s")
            dur_by_ep[int(ep_no)] += float(dur)
        size = s(sh.get("shot_size"))
        if size not in VALID_SHOT_SIZES:
            warn("SHOT_SIZE_UNKNOWN", f"分镜 {sid} 景别非常规：{size or '空'}")
        for f in ("visual", "camera"):
            if not s(sh.get(f)):
                warn("SHOT_FIELD_EMPTY", f"分镜 {sid} 缺少 {f}")
        if not s(sh.get("seedance_prompt")):
            warn("SHOT_SEEDANCE_PROMPT_EMPTY", f"分镜 {sid} 未填 seedance_prompt（export 时会自动拼接）")
    for (ep_no, sno) in scene_index:
        if not shot_by_scene.get((ep_no, sno)):
            warn("SCENE_NO_SHOT", f"第 {ep_no} 集第 {sno} 场没有分镜")
    for ep_no, total in sorted(dur_by_ep.items()):
        lo, hi = dur_range
        if total < lo or total > hi:
            warn("EP_DURATION_OUT_OF_RANGE", f"第 {ep_no} 集分镜总时长 {total:.1f}s 不在 {lo}–{hi}s")

    counts = {
        "outline_episodes": len(outline_nums),
        "expected_episodes": expected_eps,
        "roles": len(role_ids),
        "art_characters": len(art_chars),
        "art_locations": len(art_locs),
        "script_episodes": len(script_ep_nums),
        "scenes": scene_count,
        "dialogue_lines": dialogue_count,
        "shots": len(shots),
        "episode_durations": {str(k): round(v, 1) for k, v in sorted(dur_by_ep.items())},
    }
    return _result(issues, counts)


def _result(issues: List[Dict[str, str]], counts: Dict[str, Any]) -> Dict[str, Any]:
    fails = [i for i in issues if i["level"] == "fail"]
    warns = [i for i in issues if i["level"] == "warn"]
    overall = "FAIL" if fails else ("WARN" if warns else "PASS")
    return {"checked_at": now_bj(), "overall": overall, "fails": len(fails), "warns": len(warns), "issues": issues, "counts": counts}


# ---------------------------------------------------------------------------
# render / export
# ---------------------------------------------------------------------------

def _criteria_suffix(drama: Dict[str, Any]) -> str:
    parts = []
    if s(drama.get("aspect_ratio")):
        parts.append(f"画幅 {drama['aspect_ratio']}")
    if s(drama.get("genre")):
        parts.append(f"题材 {drama['genre']}")
    return "；".join(parts)


def build_seedance(drama_dir: Path) -> Dict[str, Any]:
    drama = load_json(drama_dir / "drama.json")
    art = load_json(drama_dir / "art.json")
    chars_doc = load_json(drama_dir / "characters.json")
    script = load_json(drama_dir / "script.json")
    board = load_json(drama_dir / "storyboard.json")

    roles = {s(r.get("id")): r for r in (chars_doc.get("roles") or []) if isinstance(r, dict)}
    art_chars = {s(r.get("id")): r for r in (art.get("characters") or []) if isinstance(r, dict)}
    locs = {s(r.get("id")): r for r in (art.get("locations") or []) if isinstance(r, dict)}
    style = art.get("style_bible") or {}
    scenes: Dict[Tuple[int, int], Dict[str, Any]] = {}
    for ep in script.get("episodes") or []:
        if not isinstance(ep, dict):
            continue
        for sc in ep.get("scenes") or []:
            if isinstance(sc, dict) and isinstance(ep.get("ep"), int) and isinstance(sc.get("scene_no"), int):
                scenes[(ep["ep"], sc["scene_no"])] = sc

    shots_out = []
    for sh in board.get("shots") or []:
        if not isinstance(sh, dict):
            continue
        ep_no, sno = sh.get("ep"), sh.get("scene_no")
        sc = scenes.get((ep_no, sno), {})
        loc = locs.get(s(sc.get("location_id")), {})
        char_parts = []
        for cid in sc.get("characters") or []:
            cid = s(cid)
            ac = art_chars.get(cid, {})
            tokens = ac.get("consistency_tokens") or []
            desc = "、".join(str(x) for x in tokens) if tokens else s(ac.get("ref_prompt")) or s((roles.get(cid) or {}).get("appearance"))
            if desc:
                char_parts.append(f"{s((roles.get(cid) or {}).get('name')) or cid}：{desc}")
        dlg_lines = []
        for d in sc.get("dialogue") or []:
            if isinstance(d, dict) and s(d.get("line")):
                dlg_lines.append(f"{s(d.get('speaker'))}：{s(d.get('line'))}")
        shot_dialogue = s(sh.get("dialogue"))
        prompt_parts = []
        if s(sh.get("seedance_prompt")):
            prompt_parts.append(s(sh["seedance_prompt"]))
        else:
            if s(style.get("visual_style")):
                prompt_parts.append(f"{s(style['visual_style'])}风格")
            if s(sh.get("visual")):
                prompt_parts.append(f"画面：{s(sh['visual'])}")
            if char_parts:
                prompt_parts.append("人物：" + "；".join(char_parts))
            if loc:
                prompt_parts.append("场景：" + (s(loc.get("ref_prompt")) or s(loc.get("name"))))
            if s(sh.get("shot_size")) or s(sh.get("camera")):
                prompt_parts.append("镜头：" + "，".join(x for x in (s(sh.get("shot_size")), s(sh.get("camera"))) if x))
            if s(sh.get("action")):
                prompt_parts.append(f"动作：{s(sh['action'])}")
            if s(style.get("lighting")):
                prompt_parts.append(f"光线：{s(style['lighting'])}")
            if s(style.get("tone")):
                prompt_parts.append(f"氛围：{s(style['tone'])}")
            if shot_dialogue:
                prompt_parts.append(f"对白（角色口型同步）：{shot_dialogue}")
            elif dlg_lines:
                prompt_parts.append("对白（角色口型同步）：" + " / ".join(dlg_lines))
            if s(sh.get("sfx")):
                prompt_parts.append(f"音效：{s(sh['sfx'])}")
        suffix = _criteria_suffix(drama)
        if suffix:
            prompt_parts.append(suffix)
        shots_out.append({
            "shot_id": s(sh.get("shot_id")),
            "ep": ep_no,
            "scene_no": sno,
            "duration_sec": sh.get("duration_sec"),
            "prompt": "；".join(p for p in prompt_parts if p) + "。",
            "negative_prompt": "，".join(str(x) for x in (style.get("negative") or [])),
            "reference": {
                "characters": [c for c in (sc.get("characters") or [])],
                "location": s(sc.get("location_id")),
                "character_ref_prompts": {c: s(art_chars.get(s(c), {}).get("ref_prompt")) for c in (sc.get("characters") or [])},
                "location_ref_prompt": s(loc.get("ref_prompt")),
            },
            "dialogue": shot_dialogue or " / ".join(dlg_lines),
        })
    return {
        "schema": "seedance-storyboard-export",
        "version": "1.0",
        "exported_at": now_bj(),
        "project": s(drama.get("title")),
        "aspect_ratio": s(drama.get("aspect_ratio")) or "9:16",
        "style_bible": style,
        "shots": shots_out,
    }


def build_h3(drama_dir: Path) -> Dict[str, Any]:
    drama = load_json(drama_dir / "drama.json")
    characters = load_json(drama_dir / "characters.json")
    script = load_json(drama_dir / "script.json")
    board = load_json(drama_dir / "storyboard.json")
    shots_by_scene: Dict[Tuple[int, int], List[Dict[str, Any]]] = defaultdict(list)
    for sh in board.get("shots") or []:
        if isinstance(sh, dict) and isinstance(sh.get("ep"), int) and isinstance(sh.get("scene_no"), int):
            shots_by_scene[(sh["ep"], sh["scene_no"])].append(sh)
    episodes_out = []
    for ep in script.get("episodes") or []:
        if not isinstance(ep, dict):
            continue
        ep_no = ep.get("ep")
        scenes_out = []
        for idx, sc in enumerate(ep.get("scenes") or [], 1):
            if not isinstance(sc, dict):
                continue
            sno = sc.get("scene_no") if isinstance(sc.get("scene_no"), int) else idx
            shots = shots_by_scene.get((ep_no, sno), [])
            scenes_out.append({
                "scene_no": sno,
                "location_id": s(sc.get("location_id")),
                "time": s(sc.get("time")),
                "characters": sc.get("characters") or [],
                "goal": s(sc.get("goal")),
                "conflict": s(sc.get("conflict")),
                "turn": s(sc.get("turn")),
                "action": sc.get("action") or [],
                "dialogue": sc.get("dialogue") or [],
                "hook_end": bool(sc.get("hook_end")),
                "shots": [{
                    "shot_id": s(x.get("shot_id")),
                    "duration_sec": x.get("duration_sec"),
                    "shot_size": s(x.get("shot_size")),
                    "camera": s(x.get("camera")),
                    "visual": s(x.get("visual")),
                    "action": s(x.get("action")),
                    "dialogue": s(x.get("dialogue")),
                    "sfx": s(x.get("sfx")),
                } for x in shots],
            })
        episodes_out.append({"ep": ep_no, "title": s(ep.get("title")), "scenes": scenes_out})
    return {
        "schema": "h3-shortdrama-export",
        "version": "1.0",
        "exported_at": now_bj(),
        "project": {"title": s(drama.get("title")), "genre": s(drama.get("genre")), "aspect_ratio": s(drama.get("aspect_ratio")) or "9:16"},
        "characters": characters.get("roles") or [],
        "episodes": episodes_out,
    }


def render_quality_md(result: Dict[str, Any], drama_dir: Path) -> str:
    lines = [
        "# 短剧质量门报告 v2",
        "",
        f"- 项目：`{drama_dir}`",
        f"- 检查时间：{result['checked_at']}",
        f"- **总判定：{result['overall']}**（fail {result['fails']} / warn {result['warns']}）",
        "",
        "## 计数",
        "",
        "| 指标 | 值 |",
        "|---|---|",
    ]
    for k, v in result["counts"].items():
        lines.append(f"| {k} | {v} |")
    lines += ["", "## 问题列表", "", "| 级别 | 代码 | 说明 |", "|---|---|---|"]
    for i in result["issues"]:
        icon = "❌" if i["level"] == "fail" else "⚠️"
        lines.append(f"| {icon} {i['level']} | {i['code']} | {i['message'].replace('|', '/')} |")
    if not result["issues"]:
        lines.append("| ✅ | — | 未发现问题 |")
    lines.append("")
    return "\n".join(lines)


def render_quality_html(result: Dict[str, Any], drama_dir: Path, title: str) -> str:
    counts = "".join(f"<div class='card'><b>{html.escape(str(k))}</b><span>{html.escape(str(v))}</span></div>" for k, v in result["counts"].items())
    rows = []
    for i in result["issues"]:
        cls = "fail" if i["level"] == "fail" else "warn"
        icon = "❌" if i["level"] == "fail" else "⚠️"
        rows.append(f"<tr class='{cls}'><td>{icon} {i['level']}</td><td><code>{html.escape(i['code'])}</code></td><td>{html.escape(i['message'])}</td></tr>")
    if not rows:
        rows.append("<tr><td>✅</td><td>—</td><td>未发现问题</td></tr>")
    badge = {"PASS": "pass", "WARN": "warn", "FAIL": "fail"}.get(result["overall"], "warn")
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>短剧质量门报告 - {html.escape(title)}</title>
<style>
:root{{--bg:#0f1220;--panel:#181c30;--text:#eef1ff;--muted:#9aa3c7;--pass:#37d67a;--warn:#ffb020;--fail:#ff5d5d;}}
*{{box-sizing:border-box}}body{{margin:0;font-family:system-ui,"Microsoft YaHei",sans-serif;background:radial-gradient(1200px 600px at 10% -10%,#2b2457,transparent),var(--bg);color:var(--text);padding:28px}}
h1{{margin:0 0 6px;font-size:26px}} .sub{{color:var(--muted);margin-bottom:18px;word-break:break-all}}
.badge{{display:inline-block;padding:6px 14px;border-radius:999px;font-weight:700;margin:6px 0 18px}}
.badge.pass{{background:rgba(55,214,122,.18);color:var(--pass)}} .badge.warn{{background:rgba(255,176,32,.18);color:var(--warn)}} .badge.fail{{background:rgba(255,93,93,.18);color:var(--fail)}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:12px;margin-bottom:18px}}
.card{{background:var(--panel);border:1px solid rgba(255,255,255,.07);border-radius:14px;padding:14px}}
.card b{{display:block;color:var(--muted);font-size:12px;font-weight:500;margin-bottom:6px;word-break:break-all}} .card span{{font-size:20px;font-weight:700}}
.panel{{background:var(--panel);border-radius:16px;padding:16px;border:1px solid rgba(255,255,255,.07)}}
.filters{{display:flex;gap:8px;margin-bottom:10px}} .filters button{{background:#242a46;color:var(--text);border:1px solid rgba(255,255,255,.1);border-radius:999px;padding:6px 14px;cursor:pointer}}
.filters button.active{{background:#5b5bd6;border-color:#8a8af5}}
table{{width:100%;border-collapse:collapse}} th,td{{text-align:left;padding:10px;border-bottom:1px solid rgba(255,255,255,.07);vertical-align:top}}
th{{color:var(--muted);font-weight:500;font-size:13px}} tr.fail td:first-child{{color:var(--fail)}} tr.warn td:first-child{{color:var(--warn)}}
code{{background:#11142a;padding:2px 6px;border-radius:6px;color:#c9d1ff}}
@media(max-width:640px){{body{{padding:16px}}}}
</style></head><body>
<h1>🎬 短剧质量门报告</h1><div class="sub">{html.escape(title)} · {html.escape(str(drama_dir))} · {html.escape(result['checked_at'])}</div>
<div class="badge {badge}">总判定 {html.escape(result['overall'])} · fail {result['fails']} / warn {result['warns']}</div>
<div class="grid">{counts}</div>
<div class="panel"><div class="filters"><button class="active" data-f="all">全部</button><button data-f="fail">❌ fail</button><button data-f="warn">⚠️ warn</button></div>
<table id="t"><thead><tr><th>级别</th><th>代码</th><th>说明</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div>
<script>
document.querySelectorAll('.filters button').forEach(b=>b.onclick=()=>{{
  document.querySelectorAll('.filters button').forEach(x=>x.classList.remove('active'));b.classList.add('active');
  const f=b.dataset.f;document.querySelectorAll('#t tbody tr').forEach(tr=>{{tr.style.display=(f==='all'||tr.classList.contains(f))?'':'none';}});
}});
</script></body></html>"""


def render_storyboard_md(drama_dir: Path) -> str:
    drama = load_json(drama_dir / "drama.json")
    board = load_json(drama_dir / "storyboard.json")
    lines = [
        f"# 分镜表 · {s(drama.get('title'))}",
        "",
        f"- 画幅：{s(drama.get('aspect_ratio')) or '9:16'}；集数：{s(drama.get('episode_count'))}；更新时间：{now_bj()}",
        "",
        "| 镜号 | 集 | 场 | 时长 | 景别 | 运镜 | 画面 | 动作 | 台词/音效 |",
        "|---|---:|---:|---:|---|---|---|---|---|",
    ]
    for sh in board.get("shots") or []:
        if not isinstance(sh, dict):
            continue
        audio = " / ".join(x for x in (s(sh.get("dialogue")), s(sh.get("sfx"))) if x)
        lines.append(
            f"| {s(sh.get('shot_id'))} | {sh.get('ep', '')} | {sh.get('scene_no', '')} | {sh.get('duration_sec', '')}s | "
            f"{s(sh.get('shot_size'))} | {s(sh.get('camera'))} | {s(sh.get('visual')).replace('|', '/')} | "
            f"{s(sh.get('action')).replace('|', '/')} | {audio.replace('|', '/')} |"
        )
    lines.append("")
    return "\n".join(lines)


def render_seedance_md(exp: Dict[str, Any]) -> str:
    lines = [
        f"# Seedance 2.5 分镜提示词导出 · {exp['project']}",
        "",
        f"- 导出时间：{exp['exported_at']}；画幅：{exp['aspect_ratio']}；镜头数：{len(exp['shots'])}",
        "- 每个镜头一个 prompt 块，可整段复制；`seedance_prompt` 非空时优先使用人工写的版本。",
        "",
    ]
    for sh in exp["shots"]:
        lines += [
            f"## {sh['shot_id']}（{sh['duration_sec']}s）",
            "",
            "```text",
            sh["prompt"],
            "```",
            "",
            f"- 负向提示词：{sh['negative_prompt'] or '—'}",
            f"- 参考：角色 {', '.join(sh['reference']['characters']) or '—'}；地点 {sh['reference']['location'] or '—'}",
            "",
        ]
    return "\n".join(lines)


def render_h3_md(exp: Dict[str, Any]) -> str:
    lines = [
        f"# H3 结构化分镜导出 · {exp['project']['title']}",
        "",
        f"- 导出时间：{exp['exported_at']}；画幅：{exp['project']['aspect_ratio']}；集数：{len(exp['episodes'])}",
        "- 字段：集 → 场（目标/冲突/转折/台词/动作）→ 镜（时长/景别/运镜/画面/动作/音效）；可用于支持 H3 结构的工具导入。",
        "",
    ]
    for ep in exp["episodes"]:
        lines += [f"## 第 {ep['ep']} 集 · {ep['title']}", ""]
        for sc in ep["scenes"]:
            lines += [
                f"### 场 {sc['scene_no']}（{sc['location_id']} / {sc['time']}）",
                f"- 目标：{sc['goal']}；冲突：{sc['conflict']}；转折：{sc['turn']}",
                f"- 角色：{', '.join(sc['characters']) or '—'}；章末钩子：{'是' if sc['hook_end'] else '否'}",
                "",
                "| 镜号 | 时长 | 景别 | 运镜 | 画面 | 音效 |",
                "|---|---:|---|---|---|---|",
            ]
            for sh in sc["shots"]:
                lines.append(f"| {sh['shot_id']} | {sh['duration_sec']}s | {sh['shot_size']} | {sh['camera']} | {sh['visual'].replace('|', '/')} | {sh['sfx'].replace('|', '/')} |")
            lines.append("")
    return "\n".join(lines)


def write_outputs(drama_dir: Path) -> Dict[str, Any]:
    reports = drama_dir / "reports"
    reports.mkdir(exist_ok=True)
    result = check_project(drama_dir)
    drama = load_json(drama_dir / "drama.json") if (drama_dir / "drama.json").exists() else {}
    title = s(drama.get("title")) or drama_dir.name
    (reports / "quality-gate.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    (reports / "quality-gate.md").write_text(render_quality_md(result, drama_dir), encoding="utf-8")
    (reports / "quality-gate.html").write_text(render_quality_html(result, drama_dir, title), encoding="utf-8")
    if all((drama_dir / n).exists() for n in FILES):
        (reports / "storyboard.md").write_text(render_storyboard_md(drama_dir), encoding="utf-8")
        seed = build_seedance(drama_dir)
        h3 = build_h3(drama_dir)
        dump_json(reports / "export-seedance.json", seed)
        (reports / "export-seedance.md").write_text(render_seedance_md(seed), encoding="utf-8")
        dump_json(reports / "export-h3.json", h3)
        (reports / "export-h3.md").write_text(render_h3_md(h3), encoding="utf-8")
    return result


def print_result(result: Dict[str, Any]) -> None:
    safe_console(f"质量门判定: {result['overall']} | fail {result['fails']} / warn {result['warns']}")
    for i in result["issues"][:30]:
        icon = "❌" if i["level"] == "fail" else "⚠️"
        safe_console(f"  {icon} [{i['code']}] {i['message']}")
    if len(result["issues"]) > 30:
        safe_console(f"  … 其余 {len(result['issues']) - 30} 条见 reports/quality-gate.md")


def cmd_check(args: argparse.Namespace) -> int:
    drama_dir = Path(args.dir).expanduser().resolve()
    result = write_outputs(drama_dir)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print_result(result)
    if result["counts"]:
        safe_console(f"报告：{drama_dir / 'reports' / 'quality-gate.md'}")
    return 2 if (args.strict and result["overall"] != "PASS") else 0


def cmd_render(args: argparse.Namespace) -> int:
    drama_dir = Path(args.dir).expanduser().resolve()
    result = write_outputs(drama_dir)
    print_result(result)
    safe_console(f"已生成：{drama_dir / 'reports'}（quality-gate.* / storyboard.md / export-seedance.* / export-h3.*）")
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    drama_dir = Path(args.dir).expanduser().resolve()
    reports = drama_dir / "reports"
    reports.mkdir(exist_ok=True)
    fmt = args.format
    if fmt in ("seedance", "all"):
        exp = build_seedance(drama_dir)
        dump_json(reports / "export-seedance.json", exp)
        (reports / "export-seedance.md").write_text(render_seedance_md(exp), encoding="utf-8")
        safe_console(f"[OK] Seedance 导出：{reports / 'export-seedance.json'}（{len(exp['shots'])} 镜）")
    if fmt in ("h3", "all"):
        exp = build_h3(drama_dir)
        dump_json(reports / "export-h3.json", exp)
        (reports / "export-h3.md").write_text(render_h3_md(exp), encoding="utf-8")
        safe_console(f"[OK] H3 导出：{reports / 'export-h3.json'}（{len(exp['episodes'])} 集）")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="shortdrama", description="短剧结构化流水线（五类 JSON、质量门、分镜/提示词导出）")
    sub = p.add_subparsers(dest="command", required=True)

    pi = sub.add_parser("init", help="初始化短剧项目")
    pi.add_argument("dir")
    pi.add_argument("--title", default="")
    pi.add_argument("--genre", default="")
    pi.add_argument("--episode-count", type=int, default=0)
    pi.add_argument("--ratio", default="")
    pi.add_argument("--force", action="store_true", help="覆盖已存在的 JSON")
    pi.set_defaults(func=cmd_init)

    pc = sub.add_parser("check", help="质量门检查并写报告")
    pc.add_argument("dir")
    pc.add_argument("--strict", action="store_true")
    pc.add_argument("--json", action="store_true")
    pc.set_defaults(func=cmd_check)

    pr = sub.add_parser("render", help="质量门 + 分镜表 + 全部导出")
    pr.add_argument("dir")
    pr.set_defaults(func=cmd_render)

    pe = sub.add_parser("export", help="导出 Seedance / H3")
    pe.add_argument("dir")
    pe.add_argument("--format", choices=("seedance", "h3", "all"), default="all")
    pe.set_defaults(func=cmd_export)
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except json.JSONDecodeError as e:
        safe_console(f"错误：JSON 解析失败：{e}")
        return 1
    except FileNotFoundError as e:
        safe_console(f"错误：{e}")
        return 1
    except Exception as e:  # noqa: BLE001
        safe_console(f"错误：{type(e).__name__}: {e}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())