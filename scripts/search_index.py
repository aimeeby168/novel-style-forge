#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
search_index.py — 本地检索（SQLite + 中文二元组 BM25 简化打分）

用途：
  index  <project>                       重建索引 .forge/index.sqlite
  search <project> "关键词" [--top 5]     检索章节正文、角色卡、连续性、伏笔、章节摘要、文风 DNA

说明：
  - 中文按二元组切分，英文/数字按词切分；无外部依赖。
  - 首次使用或正文改动后重建索引；索引是旁路文件，不参与提交。
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sqlite3
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List, Optional, Sequence, Tuple

import style_forge as sf

DB_REL = ".forge/index.sqlite"
CJK_RE = re.compile(r"[\u4e00-\u9fff]+")
WORD_RE = re.compile(r"[A-Za-z0-9_]+")
CHAP_RE = re.compile(r"^第(\d+)章")
CHUNK_CHARS = 600


def tokenize(text: str) -> List[str]:
    text = unicodedata.normalize("NFKC", text).lower()
    tokens: List[str] = []
    for m in CJK_RE.finditer(text):
        s = m.group()
        if len(s) == 1:
            tokens.append(s)
        else:
            tokens.extend(s[i:i + 2] for i in range(len(s) - 1))
    tokens.extend(WORD_RE.findall(text))
    return tokens


def read_json_safe(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return sf.load_json(path) or default
    except Exception:
        return default


def iter_docs(project: Path) -> Iterator[Tuple[str, int, str, str]]:
    """产出 (source, chapter, title, content)。"""
    chapters = project / "chapters"
    if chapters.exists():
        ch_dirs = [d for d in chapters.iterdir() if d.is_dir()]
        def ch_no(d: Path) -> int:
            m = CHAP_RE.match(d.name)
            return int(m.group(1)) if m else 999999
        for d in sorted(ch_dirs, key=ch_no):
            body = d / "正文.md"
            if not body.exists():
                alt = d / "正文.txt"
                body = alt if alt.exists() else body
            if not body.exists():
                continue
            text = sf.read_text(body)
            m = CHAP_RE.match(d.name)
            no = int(m.group(1)) if m else 0
            title = d.name.split("-", 1)[1] if "-" in d.name else d.name
            # 按段落聚合到约 600 字
            paras = [p.strip() for p in re.split(r"\n\s*\n|\n", text) if p.strip()]
            buf: List[str] = []
            size = 0
            for p in paras:
                if buf and size + len(p) > CHUNK_CHARS:
                    yield ("正文", no, title, "\n".join(buf))
                    buf, size = [], 0
                buf.append(p)
                size += len(p)
            if buf:
                yield ("正文", no, title, "\n".join(buf))

    roles = read_json_safe(project / "roles" / "roles.json", {})
    for role in roles.get("roles", []) if isinstance(roles, dict) else []:
        if not isinstance(role, dict):
            continue
        name = role.get("address", {}).get("common") or role.get("name") or role.get("id") or "角色"
        yield ("角色", 0, str(name), json.dumps(role, ensure_ascii=False))

    cont = read_json_safe(project / "world" / "continuity.json", {})
    if isinstance(cont, dict):
        for f in cont.get("facts", []) or []:
            if isinstance(f, dict):
                yield ("事实", int(f.get("chapter", 0) or 0), str(f.get("id", "事实")), json.dumps(f, ensure_ascii=False))
        for f in cont.get("foreshadowing", []) or []:
            if isinstance(f, dict):
                yield ("伏笔", int(f.get("planted_chapter", 0) or 0), str(f.get("id", "伏笔")), json.dumps(f, ensure_ascii=False))
        for it in cont.get("items", []) or []:
            if isinstance(it, dict):
                yield ("物品", int(it.get("first_chapter", 0) or 0), str(it.get("name", "物品")), json.dumps(it, ensure_ascii=False))
        for s in cont.get("chapter_summaries", []) or []:
            if isinstance(s, dict):
                yield ("章节摘要", int(s.get("chapter", 0) or 0), f"第{s.get('chapter', '?')}章", json.dumps(s, ensure_ascii=False))

    for rel, label in (
        ("style/writing-dna.md", "文风DNA"),
        ("style/writing-dna.auto.md", "文风DNA自动稿"),
        ("style/perspective-dna.md", "作者底色"),
        ("world/foreshadowing-matrix.md", "伏笔矩阵"),
        ("world/emotional-arcs.md", "情感弧线"),
    ):
        p = project / rel
        if p.exists():
            text = sf.read_text(p)
            yield (label, 0, p.name, text)


def cmd_index(args: argparse.Namespace) -> int:
    project = Path(args.project).expanduser().resolve()
    db_path = project / DB_REL
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("PRAGMA journal_mode=OFF")
        conn.execute("PRAGMA synchronous=OFF")
        conn.execute("CREATE TABLE docs(id INTEGER PRIMARY KEY, source TEXT, chapter INTEGER, title TEXT, content TEXT)")
        conn.execute("CREATE TABLE postings(term TEXT NOT NULL, doc_id INTEGER NOT NULL, tf INTEGER NOT NULL, PRIMARY KEY(term, doc_id))")
        conn.execute("CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT)")
        n_docs = 0
        n_tokens = 0
        for source, chapter, title, content in iter_docs(project):
            cur = conn.execute("INSERT INTO docs(source, chapter, title, content) VALUES(?,?,?,?)", (source, chapter, title, content))
            doc_id = cur.lastrowid
            n_docs += 1
            tf = Counter(tokenize(content))
            n_tokens += sum(tf.values())
            conn.executemany("INSERT INTO postings(term, doc_id, tf) VALUES(?,?,?)", [(t, doc_id, c) for t, c in tf.items()])
        conn.execute("CREATE INDEX idx_postings_term ON postings(term)")
        conn.execute("INSERT INTO meta(key, value) VALUES('updated_at', ?)", (sf.now_bj(),))
        conn.execute("INSERT INTO meta(key, value) VALUES('n_docs', ?)", (str(n_docs),))
        conn.execute("INSERT INTO meta(key, value) VALUES('n_tokens', ?)", (str(n_tokens),))
        conn.commit()
    finally:
        conn.close()
    sf.safe_console(f"[OK] 索引完成: {db_path}")
    sf.safe_console(f"文档块 {n_docs} 个 | token 数 {n_tokens}")
    return 0


def _snippet(content: str, query: str, tokens: List[str], width: int = 90) -> str:
    hay = content
    pos = -1
    q = query.strip()
    if q:
        pos = hay.find(q)
    if pos < 0:
        for t in tokens:
            pos = hay.find(t)
            if pos >= 0:
                break
    flat = re.sub(r"\s+", " ", hay).strip()
    if pos < 0:
        return flat[:width * 2] + ("…" if len(flat) > width * 2 else "")
    start = max(0, pos - width)
    end = min(len(hay), pos + len(q) + width)
    seg = re.sub(r"\s+", " ", hay[start:end]).strip()
    return ("…" if start > 0 else "") + seg + ("…" if end < len(hay) else "")


def cmd_search(args: argparse.Namespace) -> int:
    project = Path(args.project).expanduser().resolve()
    db_path = project / DB_REL
    if not db_path.exists():
        sf.safe_console(f"错误：找不到索引 {db_path}。先运行 search_index.py index \"{project}\"")
        return 2
    query = args.query.strip()
    tokens = sorted(set(tokenize(query)))
    if not tokens:
        sf.safe_console("错误：查询词为空")
        return 1
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        n_docs = int(conn.execute("SELECT value FROM meta WHERE key='n_docs'").fetchone()[0])
        placeholders = ",".join("?" for _ in tokens)
        rows = conn.execute(
            f"SELECT term, doc_id, tf FROM postings WHERE term IN ({placeholders})", tokens
        ).fetchall()
        postings: Dict[int, Dict[str, int]] = defaultdict(dict)
        df: Dict[str, int] = defaultdict(int)
        for r in rows:
            postings[r["doc_id"]][r["term"]] = r["tf"]
            df[r["term"]] += 1
        scores: Dict[int, float] = {}
        for doc_id, tfs in postings.items():
            score = 0.0
            for term, tf in tfs.items():
                score += tf * (math.log((n_docs + 1) / (df[term] + 0.5)) + 1.0)
            scores[doc_id] = score
        if not scores:
            if args.json:
                print(json.dumps({"query": query, "results": []}, ensure_ascii=False, indent=2))
            else:
                sf.safe_console(f"未找到与「{query}」相关的片段。")
            return 0
        # 取候选，原文精确短语命中加权
        top_ids = sorted(scores, key=scores.get, reverse=True)[: max(20, args.top * 4)]
        ph = ",".join("?" for _ in top_ids)
        docs = {d["id"]: d for d in conn.execute(f"SELECT id, source, chapter, title, content FROM docs WHERE id IN ({ph})", top_ids)}
        results = []
        for doc_id in top_ids:
            d = docs.get(doc_id)
            if not d:
                continue
            bonus = 0.0
            if len(query) >= 2 and query in d["content"]:
                bonus = 4.0 + 0.05 * len(query)
            results.append({
                "score": round(scores[doc_id] + bonus, 3),
                "source": d["source"],
                "chapter": d["chapter"],
                "title": d["title"],
                "snippet": _snippet(d["content"], query, tokens),
                "doc_id": doc_id,
            })
        results.sort(key=lambda x: x["score"], reverse=True)
        results = results[: args.top]
    finally:
        conn.close()

    if args.json:
        print(json.dumps({"query": query, "results": results}, ensure_ascii=False, indent=2))
        return 0
    sf.safe_console(f"# 检索：{query}")
    sf.safe_console("")
    for i, r in enumerate(results, 1):
        loc = f"第{r['chapter']}章" if r["chapter"] else r["source"]
        sf.safe_console(f"{i}. [{r['source']} | {loc} | {r['title']}] score={r['score']}")
        sf.safe_console(f"   {r['snippet']}")
        sf.safe_console("")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="search_index", description="小说项目本地检索（SQLite 中文二元组）")
    sub = p.add_subparsers(dest="command", required=True)
    pi = sub.add_parser("index", help="重建索引")
    pi.add_argument("project")
    pi.set_defaults(func=cmd_index)
    ps = sub.add_parser("search", help="检索")
    ps.add_argument("project")
    ps.add_argument("query")
    ps.add_argument("--top", type=int, default=5)
    ps.add_argument("--json", action="store_true")
    ps.set_defaults(func=cmd_search)
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except Exception as e:  # noqa: BLE001
        sf.safe_console(f"错误：{type(e).__name__}: {e}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())