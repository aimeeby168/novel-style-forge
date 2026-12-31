#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""genre_router.py — 题材路由器 / 词包反馈晋升（v1.0.0，Skill v3.29.0）

P0：多标签题材识别（主类型 + 副类型 + 风格轴 + 置信度 + 低置信人工确认 + 人工覆盖）
P1：读取 assets/genre-packs 词包线索词参与打分，缺包回退通用
P2：feedback（单书人工修正沉淀）→ promote（同题材 ≥3 本不同书复现才晋升）→ rollback（按版本快照回滚）

命令：
  route <项目或源txt> [--genre ID] [--secondary id,id] [--out DIR] [--sample-chars N] [--json] [--no-write]
  active <项目> [--json]
  feedback <项目> --genre ID --category clue_terms --term "词1,词2" [--book 书名] [--note ...]
  promote [--genre ID] [--min-books 3] [--json]
  rollback <genre> [--version N]
  status [--json]

注意：默认反馈库/晋升目录写入 assets/genre-packs 下；可用 --store / --learned-dir 指向临时目录做灰度测试。
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import genre_profile as gp  # noqa: E402

VERSION = "1.0.0"
SCHEMA = "novel-style-forge/genre-route@1"
FEEDBACK_SCHEMA = "novel-style-forge/genre-feedback@1"
LEARNED_SCHEMA = "novel-style-forge/genre-learned@1"
TZ = _dt.timezone(_dt.timedelta(hours=8))
DEFAULT_STORE = gp.PACK_DIR / "_feedback.jsonl"
DEFAULT_LEARNED = gp.PACK_DIR / "learned"

CATEGORY_WEIGHTS = {
    "clue_terms": 1.3, "rule_terms": 1.4, "occupation_terms": 1.2,
    "relationship_terms": 0.9, "emotion_terms": 0.6, "payoff_terms": 0.6,
}


def now_iso() -> str:
    return _dt.datetime.now(TZ).isoformat(timespec="seconds")


def _load(path: Path, default: Any = None) -> Any:
    try:
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        pass
    return default


def _write(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _resolve_target(target: str) -> Tuple[Path, Path, Optional[Path]]:
    """返回 (project_dir, deep_dir, source_path_or_None)。"""
    p = Path(target).expanduser()
    if p.is_file():
        proj = p.parent
        return proj, proj / "deep-dive", p
    if p.is_dir():
        deep = p / "deep-dive" if (p / "deep-dive").is_dir() else (p if p.name == "deep-dive" else p / "deep-dive")
        src: Optional[Path] = None
        meta = _load((deep.parent if deep.name == "deep-dive" else p) / "project.json", {}) or {}
        if isinstance(meta, dict) and meta.get("source"):
            cand = Path(str(meta["source"]))
            if cand.is_file():
                src = cand
        if not src:
            for cand in (deep / "inputs" / "source.txt", deep / "source.txt"):
                if cand.is_file():
                    src = cand
                    break
        return (deep.parent if deep.name == "deep-dive" else p), deep, src
    raise SystemExit(f"[FAIL] 找不到目标：{target}")


def _read_sample(src: Optional[Path], max_chars: int = 80000, chunks: int = 16) -> str:
    if not src or not src.is_file():
        return ""
    try:
        size = src.stat().st_size
        if size <= max_chars * 1.5:
            return src.read_text(encoding="utf-8", errors="ignore")[:max_chars]
        out: List[str] = []
        per = max(4000, max_chars // chunks)
        with src.open("rb") as f:
            for i in range(chunks):
                pos = int((size - per) * i / max(1, chunks - 1))
                f.seek(max(0, pos))
                out.append(f.read(per).decode("utf-8", errors="ignore"))
        return "".join(out)[:max_chars]
    except Exception:
        return ""


def _book_title(project: Path, deep: Path, source: Optional[Path]) -> str:
    bm = _load(deep / "book-map" / "book-map.json", None) or _load(deep / "book-map.json", None)
    if isinstance(bm, dict) and bm.get("title"):
        return str(bm["title"])
    meta = _load(project / "project.json", None)
    if isinstance(meta, dict) and meta.get("title"):
        return str(meta["title"])
    if source:
        return re.sub(r"\s*[-—–]\s*[^-—–]+$", "", source.stem).strip() or source.stem
    return project.name


def _terms_from_pack(pack: Dict[str, Any]) -> Dict[str, List[str]]:
    return {cat: gp.term_list(None, cat, pack) for cat in gp.PACK_CATEGORIES}


def score_genres(title: str, sample: str, profiles: Optional[Dict[str, Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
    """对全部题材打分，返回按分降序列表（可测试、纯函数）。"""
    profs = profiles or gp.load_profiles()
    text = sample or ""
    title_l = (title or "").lower()
    rows: List[Dict[str, Any]] = []
    for gid, g in profs.items():
        pack = gp.load_pack(gid)
        terms = _terms_from_pack(pack)
        score = 0.0
        matched: List[Dict[str, Any]] = []
        cat_hits: Dict[str, int] = {}
        for t in list(g.get("aliases") or []) + list(g.get("extra_aliases") or []):
            s = str(t).strip()
            if not s:
                continue
            th = 5.0 if s.lower() in title_l else 0.0
            cnt = text.count(s) if text else 0
            if cnt or th:
                add = th + (min(cnt, 6) * 1.2)
                score += add
                matched.append({"term": s, "category": "alias", "in_title": bool(th), "count": cnt, "score": round(add, 2)})
                cat_hits["alias"] = cat_hits.get("alias", 0) + cnt
        for cat, weight in CATEGORY_WEIGHTS.items():
            for s in terms.get(cat) or []:
                if not s:
                    continue
                cnt = text.count(s) if text else 0
                if cnt:
                    add = min(cnt, 6) * weight
                    score += add
                    matched.append({"term": s, "category": cat, "in_title": False, "count": cnt, "score": round(add, 2)})
                    cat_hits[cat] = cat_hits.get(cat, 0) + cnt
        matched.sort(key=lambda x: (-float(x["score"]), -int(x["count"])))
        rows.append({
            "id": gid, "name": g.get("name") or gid, "score": round(score, 2),
            "pack_fallback": bool(pack.get("fallback_to_generic")),
            "learned_applied": int(pack.get("learned_applied") or 0),
            "category_hits": cat_hits, "matched_terms": matched[:12],
        })
    total = sum(r["score"] for r in rows) or 0.0
    for r in rows:
        r["share"] = round(r["score"] / total, 3) if total else 0.0
    rows.sort(key=lambda x: (-float(x["score"]), x["id"]))
    return rows


def route(target: str, source: Optional[str] = None, out: Optional[str] = None,
          genre: Optional[str] = None, secondary: Optional[str] = None,
          sample_chars: int = 80000, write: bool = True) -> Dict[str, Any]:
    project, deep, src = _resolve_target(target)
    if source:
        src = Path(source).expanduser()
    profs = gp.load_profiles()
    warnings: List[str] = []
    manual_genre = (genre or "").strip() or None
    if manual_genre and manual_genre not in profs:
        raise SystemExit(f"[FAIL] 未知题材：{manual_genre}（可选：{', '.join(profs)}）")
    title = _book_title(project, deep, src)
    sample = _read_sample(src, max_chars=sample_chars)
    if not sample:
        warnings.append("未读到原文样本（source 缺失或为空）；仅按书名打分，结论必须人工复核")
    rows = score_genres(title, sample, profs)
    top = rows[0] if rows else None
    top_score = float(top["score"]) if top else 0.0
    second_score = float(rows[1]["score"]) if len(rows) > 1 else 0.0
    tot = sum(float(r["score"]) for r in rows) or 0.0
    if top_score > 0 and top is not None:
        share = top_score / tot if tot else 0.0
        margin = (top_score - second_score) / top_score if top_score else 0.0
        conf = round(min(1.0, 0.5 * share + 0.3 * margin + 0.2 * min(1.0, top_score / 15.0)), 2)
    else:
        share, margin, conf = 0.0, 0.0, 0.0
    if manual_genre:
        gid = manual_genre
        conf = 1.0
        needs_review = False
        decided_by = "manual"
    else:
        gid = top["id"] if top and top_score > 0 else ""
        decided_by = "auto" if gid else "none"
        needs_review = bool((conf < 0.45) or (top_score < 3.0) or (margin < 0.08) or not gid)
    sec_ids: List[str] = []
    if secondary is not None:
        for x in re.split(r"[,，、]+", secondary):
            x = x.strip()
            if not x:
                continue
            if x not in profs:
                warnings.append(f"副类型忽略未知题材：{x}")
            elif x != gid and x not in sec_ids:
                sec_ids.append(x)
    elif not manual_genre and gid and len(rows) > 1:
        for r in rows[1:3]:
            if r["id"] != gid and float(r["score"]) >= 0.55 * top_score and float(r["score"]) > 0:
                sec_ids.append(r["id"])
    prof = profs.get(gid) if gid else None
    pack = gp.load_pack(gid) if gid else {}
    route_doc: Dict[str, Any] = {
        "schema": SCHEMA, "version": VERSION, "skill_version": "3.29.0",
        "generated_at": now_iso(),
        "book": project.name, "title": title,
        "source_name": src.name if src else "",
        "sample_chars": len(sample),
        "genre": gid, "genre_name": (prof or {}).get("name") or "", "decided_by": decided_by,
        "secondary": [{"id": x, "name": profs[x].get("name") or x} for x in sec_ids],
        "confidence": conf, "confidence_parts": {"share": round(share, 3), "margin": round(margin, 3), "top_score": round(top_score, 2)},
        "needs_review": needs_review, "review_reason": (
            "人工指定，无需确认" if manual_genre else
            ("未识别到任何题材线索，需人工指定 --genre" if not gid else
             ("置信度/领先幅度偏低，建议人工确认（route --genre 覆盖即可）" if needs_review else "自动识别置信度达标"))
        ),
        "style_axes": dict((prof or {}).get("style_axes") or {}),
        "style_weights": gp.style_weights(gid) if gid else gp.style_weights(None),
        "module_policy": gp.module_policy(gid) if gid else {"required": [], "optional": [], "not_applicable": []},
        "pack": {"file": (prof or {}).get("pack") if prof else "", "fallback_to_generic": bool(pack.get("fallback_to_generic", True)),
                 "learned_version": int(pack.get("learned_version") or 0), "learned_applied": int(pack.get("learned_applied") or 0)},
        "scores": rows,
        "warnings": warnings,
    }
    if write:
        out_dir = Path(out).expanduser() if out else deep / "genre"
        out_dir.mkdir(parents=True, exist_ok=True)
        _write(out_dir / "genre-route.json", route_doc)
        (out_dir / "genre-route.md").write_text(render_md(route_doc), encoding="utf-8")
        (out_dir / "genre-route.html").write_text(render_html(route_doc), encoding="utf-8")
        route_doc["output_dir"] = str(out_dir)
        try:
            import entity_index  # type: ignore
            entity_index.write_entity_index(deep)  # 刷新总入口卡片，避免 genre-route.html 成孤儿页
        except Exception:
            pass
    return route_doc


def render_md(d: Dict[str, Any]) -> str:
    L = [f"# 题材路由 · {d.get('title') or d.get('book')}", "",
         f"> genre_router.py v{VERSION}（Skill v3.29.0） · {d.get('generated_at')}（北京时间）", "",
         "## 结论", "",
         f"- 主题材：**{d.get('genre_name') or '未识别'}**（`{d.get('genre') or '—'}`，{d.get('decided_by')}）",
         f"- 副题材：{'、'.join(x['name'] for x in d.get('secondary') or []) or '无'}",
         f"- 置信度：**{d.get('confidence')}** ｜ 需人工确认：{'是' if d.get('needs_review') else '否'}",
         f"- 判定说明：{d.get('review_reason')}", "",
         "## 五风格轴目标倾向", ""]
    for k, v in (d.get("style_axes") or {}).items():
        L.append(f"- **{k}**：{v}")
    L += ["", "## 五层权重（style_gap）", ""] + [f"- {k}: ×{v}" for k, v in (d.get("style_weights") or {}).items()]
    mp = d.get("module_policy") or {}
    L += ["", "## 模块适用性（module_policy）", "",
          f"- 必做：{'、'.join(mp.get('required') or []) or '—'}",
          f"- 可选：{'、'.join(mp.get('optional') or []) or '—'}",
          f"- 不适用（pipeline 自动跳过、health 标「不适用」）：{'、'.join(mp.get('not_applicable') or []) or '无'}", "",
          "## 打分排行（Top 6）", "", "| 排名 | 题材 | 得分 | 占比 | 代表命中词 |", "|---:|---|---:|---:|---|"]
    for i, r in enumerate((d.get("scores") or [])[:6], 1):
        terms = "、".join(x["term"] for x in (r.get("matched_terms") or [])[:5]) or "—"
        L.append(f"| {i} | {r['name']} | {r['score']} | {r['share']:.0%} | {terms} |")
    if d.get("warnings"):
        L += ["", "## 警告", ""] + [f"- {w}" for w in d["warnings"]]
    L += ["", "> 低置信或需要改判：`genre_router.py route <项目> --genre <id> --secondary <id>`；人工修正词可用 `genre_router.py feedback` 沉淀，满 3 本自动晋升（`promote`）。", ""]
    return "\n".join(L)


def render_html(d: Dict[str, Any]) -> str:
    def esc(x: Any) -> str:
        return (str(x).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
    mp = d.get("module_policy") or {}
    rows_html = "".join(
        f"<tr><td>{i}</td><td><b>{esc(r.get('name'))}</b><br><code>{esc(r.get('id'))}</code></td><td>{r.get('score')}</td>"
        f"<td>{float(r.get('share') or 0):.0%}</td><td>{esc('、'.join(x['term'] for x in (r.get('matched_terms') or [])[:8]) or '—')}</td></tr>"
        for i, r in enumerate((d.get("scores") or [])[:8], 1))
    axes_html = "".join(f"<li><b>{esc(k)}</b>：{esc(v)}</li>" for k, v in (d.get("style_axes") or {}).items()) or "<li>—</li>"
    weights_html = "".join(f"<span class='pill'>{esc(k)} ×{esc(v)}</span>" for k, v in (d.get("style_weights") or {}).items())
    conf = int(round(float(d.get("confidence") or 0) * 100))
    badge = "⚠️ 需人工确认" if d.get("needs_review") else "✅ 自动识别通过"
    warn = "".join(f"<li>{esc(w)}</li>" for w in (d.get("warnings") or [])) or "<li>无</li>"
    sec = "、".join(x.get("name", "") for x in (d.get("secondary") or [])) or "无"
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"/><meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>题材路由 · {esc(d.get('title') or d.get('book'))}</title>
<style>
:root{{--ink:#1f2937;--muted:#6b7280;--bg:#f5f2ea;--card:#fffdf8;--line:#ded5c3;--accent:#8a5a2b}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font-family:"Noto Sans SC","Microsoft YaHei",system-ui,sans-serif;line-height:1.7}}
.wrap{{max-width:1040px;margin:0 auto;padding:20px 16px 52px}}
header{{background:linear-gradient(135deg,#3b2a1a,#8a5a2b);color:#fff7e8;border-radius:16px;padding:22px 24px}}
header h1{{margin:0 0 6px;font-size:24px}}header p{{margin:0;opacity:.9}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 20px;margin:14px 0}}
.big{{font-size:30px;font-weight:800;color:var(--accent)}} .badge{{display:inline-block;border-radius:999px;padding:3px 12px;font-size:13px;font-weight:700;background:#fdecc8;color:#7a4b00}}
.badge.ok{{background:#dff3e4;color:#1f6b3a}} .bar{{height:10px;border-radius:99px;background:#eee5d4;overflow:hidden;margin-top:8px}} .bar span{{display:block;height:100%;background:linear-gradient(90deg,#c9894a,#8a5a2b);width:{conf}%}}
.pill{{display:inline-block;background:#f3ecdf;border:1px solid var(--line);border-radius:999px;padding:2px 10px;margin:3px 4px 3px 0;font-size:13px}}
table{{width:100%;border-collapse:collapse;font-size:14px}}th,td{{border-bottom:1px solid var(--line);padding:8px 6px;text-align:left;vertical-align:top}}th{{background:#f7f1e5}}
code{{background:#f1eadc;padding:1px 5px;border-radius:5px;font-size:12px}}ul{{margin:6px 0 0 18px;padding:0}}
@media(max-width:640px){{.big{{font-size:24px}}table{{font-size:12px}}}}
</style></head><body><div class="wrap">
<header><h1>🧭 题材路由 · {esc(d.get('title') or d.get('book'))}</h1><p>genre_router.py v{VERSION} · Skill v3.29.0 · {esc(d.get('generated_at'))}（北京时间）</p></header>
<section class="card"><div class="big">{esc(d.get('genre_name') or '未识别')}</div>
<p>主题材 <code>{esc(d.get('genre') or '—')}</code> · 副题材：{esc(sec)} · 判定方式：{esc(d.get('decided_by'))}</p>
<p><span class="badge {'ok' if not d.get('needs_review') else ''}">{badge}</span> 置信度 <b>{conf}%</b></p><div class="bar"><span></span></div>
<p style="color:var(--muted);margin-bottom:0">{esc(d.get('review_reason'))}</p></section>
<section class="card"><h2>🎨 五风格轴目标倾向</h2><ul>{axes_html}</ul></section>
<section class="card"><h2>⚖️ 五层权重（style_gap）</h2>{weights_html}</section>
<section class="card"><h2>🧩 模块适用性（module_policy）</h2>
<p><b>必做</b>：{esc('、'.join(mp.get('required') or []) or '—')}</p>
<p><b>可选</b>：{esc('、'.join(mp.get('optional') or []) or '—')}</p>
<p><b>不适用</b>（pipeline 自动跳过 · health 标「不适用」）：{esc('、'.join(mp.get('not_applicable') or []) or '无')}</p></section>
<section class="card"><h2>📊 打分排行（Top 8）</h2><table><thead><tr><th>#</th><th>题材</th><th>得分</th><th>占比</th><th>命中词</th></tr></thead><tbody>{rows_html}</tbody></table></section>
<section class="card"><h2>⚠️ 警告</h2><ul>{warn}</ul></section>
<section class="card"><h2>🔁 人工确认与自动进化</h2><ul>
<li>人工改判：<code>genre_router.py route &lt;项目&gt; --genre &lt;id&gt; --secondary &lt;id&gt;</code></li>
<li>沉淀修正：<code>genre_router.py feedback &lt;项目&gt; --genre &lt;id&gt; --category clue_terms --term "词1,词2"</code></li>
<li>满 3 本不同书复现才晋升：<code>genre_router.py promote</code>；回滚：<code>genre_router.py rollback &lt;genre&gt; --version N</code></li>
</ul></section></div></body></html>"""


# ---------------- 自动进化：feedback / promote / rollback ----------------

def _read_feedback(store: Path) -> List[Dict[str, Any]]:
    if not store.is_file():
        return []
    out: List[Dict[str, Any]] = []
    for line in store.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            d = json.loads(line)
            if isinstance(d, dict):
                out.append(d)
        except Exception:
            continue
    return out


def _base_pack(genre_id: str, pack_dir: Optional[Path] = None) -> Dict[str, Any]:
    pdir = pack_dir or gp.PACK_DIR
    return _load(pdir / f"{genre_id}.json", {}) or {}


def add_feedback(project: str, genre_id: str, category: str, terms: List[str], book: Optional[str] = None,
                 note: str = "", store: Optional[str] = None) -> Dict[str, Any]:
    if genre_id not in gp.load_profiles():
        raise SystemExit(f"[FAIL] 未知题材：{genre_id}")
    if category not in gp.PACK_CATEGORIES:
        raise SystemExit(f"[FAIL] 未知词类：{category}（可选：{', '.join(gp.PACK_CATEGORIES)}）")
    proj, _, _ = _resolve_target(project)
    bid = (book or proj.name).strip()
    st = Path(store).expanduser() if store else DEFAULT_STORE
    st.parent.mkdir(parents=True, exist_ok=True)
    clean = [t.strip() for t in terms if t and t.strip()]
    if not clean:
        raise SystemExit("[FAIL] --term 为空")
    recs = []
    with st.open("a", encoding="utf-8") as f:
        for t in clean:
            rec = {"schema": FEEDBACK_SCHEMA, "ts": now_iso(), "book": bid, "genre": genre_id,
                   "category": category, "value": t, "note": note}
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            recs.append(rec)
    return {"store": str(st), "recorded": recs}


def load_learned(genre_id: str, learned_dir: Optional[Path] = None) -> Dict[str, Any]:
    ld = learned_dir or DEFAULT_LEARNED
    d = _load(ld / f"{genre_id}.json", None)
    if isinstance(d, dict):
        return d
    return {"schema": LEARNED_SCHEMA, "genre": genre_id, "version": 0, "rules": [], "history": []}


def promote(store: Optional[str] = None, learned_dir: Optional[str] = None, genre: Optional[str] = None,
            min_books: int = 3, pack_dir: Optional[str] = None) -> Dict[str, Any]:
    """同题材同一修正词在 ≥min_books 本不同书复现才晋升；写前快照，版本号递增。"""
    st = Path(store).expanduser() if store else DEFAULT_STORE
    ld = Path(learned_dir).expanduser() if learned_dir else DEFAULT_LEARNED
    pdir = Path(pack_dir).expanduser() if pack_dir else gp.PACK_DIR
    profs = gp.load_profiles()
    fb = _read_feedback(st)
    groups: Dict[Tuple[str, str, str], set] = {}
    for r in fb:
        gid = str(r.get("genre") or "").strip()
        cat = str(r.get("category") or "").strip()
        val = str(r.get("value") or "").strip()
        book = str(r.get("book") or "").strip()
        if not gid or not cat or not val or not book:
            continue
        if genre and gid != genre:
            continue
        if gid not in profs or cat not in gp.PACK_CATEGORIES:
            continue
        groups.setdefault((gid, cat, val), set()).add(book)
    by_genre: Dict[str, List[Dict[str, Any]]] = {}
    for (gid, cat, val), books in sorted(groups.items()):
        if len(books) >= int(min_books):
            by_genre.setdefault(gid, []).append({"category": cat, "value": val, "books": sorted(books)})
    promoted: List[Dict[str, Any]] = []
    waiting: List[Dict[str, Any]] = []
    for (gid, cat, val), books in sorted(groups.items()):
        if len(books) < int(min_books):
            waiting.append({"genre": gid, "category": cat, "value": val, "books": sorted(books), "distinct_books": len(books), "need": int(min_books)})
    for gid, cands in by_genre.items():
        base = _base_pack(gid, pdir)
        base_vals = {str(x) for x in (base.get(cat) or [])}
        gen = gp.load_pack("_generic", pack_dir=pdir, learned_dir=ld)
        learned = load_learned(gid, ld)
        rules = list(learned.get("rules") or [])
        existing = {(r.get("category"), r.get("value")) for r in rules if isinstance(r, dict)}
        changed: List[Dict[str, Any]] = []
        for c in cands:
            cat, val = c["category"], c["value"]
            if val in base_vals or val in set(gp.term_list(None, cat, gen)) or (cat, val) in existing:
                continue
            rec = {"type": "keyword", "category": cat, "value": val, "books": c["books"],
                   "distinct_books": len(c["books"]), "promoted_at": now_iso()}
            rules.append(rec)
            changed.append(rec)
        if not changed:
            continue
        prev_ver = int(learned.get("version") or 0)
        new_ver = prev_ver + 1
        snap_dir = ld / "_snapshots" / gid
        snap_dir.mkdir(parents=True, exist_ok=True)
        if (ld / f"{gid}.json").is_file():
            snap = snap_dir / f"v{prev_ver}.json"
            if not snap.exists():
                snap.write_text((ld / f"{gid}.json").read_text(encoding="utf-8"), encoding="utf-8")
        learned = {
            "schema": LEARNED_SCHEMA, "genre": gid, "version": new_ver,
            "updated_at": now_iso(), "rules": rules,
            "history": list(learned.get("history") or []) + [{"version": new_ver, "at": now_iso(), "added": changed}],
        }
        _write(ld / f"{gid}.json", learned)
        promoted.extend({"genre": gid, "version": new_ver, **c} for c in changed)
    return {"store": str(st), "learned_dir": str(ld), "min_books": int(min_books),
            "promoted": promoted, "waiting": waiting,
            "note": "同一修正词需 ≥{} 本不同书复现才晋升；已存在的词不重复写入。".format(int(min_books))}


def rollback(genre_id: str, version: Optional[int] = None, learned_dir: Optional[str] = None) -> Dict[str, Any]:
    if genre_id not in gp.load_profiles():
        raise SystemExit(f"[FAIL] 未知题材：{genre_id}")
    ld = Path(learned_dir).expanduser() if learned_dir else DEFAULT_LEARNED
    cur_p = ld / f"{genre_id}.json"
    cur = load_learned(genre_id, ld)
    cur_ver = int(cur.get("version") or 0)
    snap_dir = ld / "_snapshots" / genre_id
    if version is None:
        version = cur_ver - 1 if cur_ver > 0 else 0
    snap = snap_dir / f"v{int(version)}.json"
    if not snap.is_file():
        snaps = sorted(snap_dir.glob("v*.json"), key=lambda p: int(re.sub(r"\D", "", p.stem) or 0)) if snap_dir.is_dir() else []
        raise SystemExit(f"[FAIL] 找不到快照 v{version}；可用：{', '.join(p.stem for p in snaps) or '无'}")
    before = cur_ver
    # 回滚前保留当前版本快照，便于再滚回来
    if cur_p.is_file():
        bk = snap_dir / f"v{before}.json"
        if not bk.exists():
            bk.write_text(cur_p.read_text(encoding="utf-8"), encoding="utf-8")
    data = json.loads(snap.read_text(encoding="utf-8"))
    restored_ver = int(data.get("version") or version)
    _write(cur_p, data)
    return {"genre": genre_id, "from_version": before, "restored_version": restored_ver, "snapshot": str(snap)}


def status(store: Optional[str] = None, learned_dir: Optional[str] = None) -> Dict[str, Any]:
    st = Path(store).expanduser() if store else DEFAULT_STORE
    ld = Path(learned_dir).expanduser() if learned_dir else DEFAULT_LEARNED
    fb = _read_feedback(st)
    groups: Dict[Tuple[str, str, str], set] = {}
    for r in fb:
        k = (str(r.get("genre")), str(r.get("category")), str(r.get("value")))
        if all(k):
            groups.setdefault(k, set()).add(str(r.get("book") or ""))
    candidates = [{"genre": g, "category": c, "value": v, "distinct_books": sorted(bs)} for (g, c, v), bs in sorted(groups.items())]
    learned = {}
    if ld.is_dir():
        for p in sorted(ld.glob("*.json")):
            d = _load(p, {})
            if isinstance(d, dict) and d.get("genre"):
                learned[d["genre"]] = {"version": d.get("version"), "rules": len(d.get("rules") or [])}
    return {"store": str(st), "learned_dir": str(ld), "feedback_records": len(fb),
            "candidates": candidates, "learned": learned, "min_books": 3}


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="genre_router.py", description="题材路由器与词包进化")
    sub = ap.add_subparsers(dest="cmd", required=True)
    pr = sub.add_parser("route", help="识别题材并写入 deep-dive/genre/")
    pr.add_argument("target", help="项目目录、deep-dive 目录或源 txt")
    pr.add_argument("--source", help="显式指定源 txt")
    pr.add_argument("--out", help="输出目录（默认 <deep-dive>/genre）")
    pr.add_argument("--genre", help="人工指定主题材（覆盖自动结果，置信度=1）")
    pr.add_argument("--secondary", help="人工指定副题材，逗号分隔")
    pr.add_argument("--sample-chars", type=int, default=80000)
    pr.add_argument("--json", action="store_true")
    pr.add_argument("--no-write", action="store_true")

    pa = sub.add_parser("active", help="查看项目当前生效题材")
    pa.add_argument("target")
    pa.add_argument("--json", action="store_true")

    pf = sub.add_parser("feedback", help="记录单书人工修正词（候选）")
    pf.add_argument("target")
    pf.add_argument("--genre", required=True)
    pf.add_argument("--category", required=True, choices=list(gp.PACK_CATEGORIES))
    pf.add_argument("--term", required=True, help="修正词，逗号分隔")
    pf.add_argument("--book", help="书名标识（默认项目目录名）")
    pf.add_argument("--note", default="")
    pf.add_argument("--store", help="反馈库路径（默认 assets/genre-packs/_feedback.jsonl）")
    pf.add_argument("--json", action="store_true")

    pp = sub.add_parser("promote", help="同题材同词 ≥3 本不同书复现才晋升")
    pp.add_argument("--genre")
    pp.add_argument("--min-books", type=int, default=3)
    pp.add_argument("--store")
    pp.add_argument("--learned-dir")
    pp.add_argument("--pack-dir")
    pp.add_argument("--json", action="store_true")

    pb = sub.add_parser("rollback", help="回滚 learned 词包到历史快照")
    pb.add_argument("genre")
    pb.add_argument("--version", type=int)
    pb.add_argument("--learned-dir")
    pb.add_argument("--json", action="store_true")

    ps = sub.add_parser("status", help="查看候选词与 learned 版本")
    ps.add_argument("--store")
    ps.add_argument("--learned-dir")
    ps.add_argument("--json", action="store_true")

    args = ap.parse_args(argv)
    if args.cmd == "route":
        d = route(args.target, args.source, args.out, args.genre, args.secondary, args.sample_chars, write=not args.no_write)
        if args.json:
            print(json.dumps(d, ensure_ascii=False, indent=2))
        else:
            print(f"[OK] 题材：{d['genre']} {d['genre_name']} ｜ 置信度 {d['confidence']} ｜ 需人工确认：{'是' if d['needs_review'] else '否'}")
            print(f"     副题材：{'、'.join(x['name'] for x in d['secondary']) or '无'}")
            if d.get("output_dir"):
                print(f"     输出：{Path(d['output_dir']) / 'genre-route.html'}")
            if d.get("warnings"):
                for w in d["warnings"]:
                    print(f"[WARN] {w}")
        return 0
    if args.cmd == "active":
        act = gp.active_genre(args.target)
        if args.json:
            print(json.dumps(act, ensure_ascii=False, indent=2, default=str))
        else:
            print(f"{act['name']} ({act['id']})" if act else "未识别题材（未写 genre-route.json，且 project.json 无 genre）")
        return 0 if act else 2
    if args.cmd == "feedback":
        terms = [x.strip() for x in re.split(r"[,，、]+", args.term) if x.strip()]
        res = add_feedback(args.target, args.genre, args.category, terms, args.book, args.note, args.store)
        print(json.dumps(res, ensure_ascii=False, indent=2) if args.json else f"[OK] 已记录 {len(res['recorded'])} 条候选：{res['store']}")
        return 0
    if args.cmd == "promote":
        res = promote(args.store, args.learned_dir, args.genre, args.min_books, args.pack_dir)
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            print(f"[OK] 晋升 {len(res['promoted'])} 条，待复现 {len(res['waiting'])} 条（≥{res['min_books']} 本不同书）")
            for p in res["promoted"]:
                print(f"  ✅ {p['genre']} / {p['category']} / {p['value']} ← {len(p['books'])} 本 (v{p['version']})")
            for w in res["waiting"]:
                print(f"  ⏳ {w['genre']} / {w['category']} / {w['value']} ← {w['distinct_books']}/{w['need']} 本")
        return 0
    if args.cmd == "rollback":
        res = rollback(args.genre, args.version, args.learned_dir)
        print(json.dumps(res, ensure_ascii=False, indent=2) if args.json else f"[OK] {res['genre']} 已从 v{res['from_version']} 回滚到 v{res['restored_version']}")
        return 0
    if args.cmd == "status":
        res = status(args.store, args.learned_dir)
        print(json.dumps(res, ensure_ascii=False, indent=2) if args.json else f"候选 {len(res['candidates'])} 组；learned 题材 {len(res['learned'])} 个")
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
