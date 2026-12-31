#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""review_ui.py — 门下省人工复核台（v3.25.0）

把 auto_confirm 的异常复核队列变成可操作的本地单文件 HTML 复核台：
  - 按模块 / 优先级 / 状态 / 关键词筛选
  - 通过 / 驳回 / 改名 / 合并 / 不确定 / 备注
  - 决策保存在浏览器 localStorage，可导出 review-decisions.json
  - apply 把导出的决策写回 <deep-dive>/_forge/feedback.jsonl，供各模块学习/重排
  - 不篡改 auto-confirm 原始报告；不改正式卡，不冒充 human_confirmed

用法：
  python -X utf8 scripts/review_ui.py build <项目目录或 deep-dive>
  python -X utf8 scripts/review_ui.py apply <项目目录或 deep-dive> --input review-decisions.json [--dry-run] [--rerun-auto]
  python -X utf8 scripts/review_ui.py status <项目目录或 deep-dive>
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import config_loader as cfg

VERSION = "1.0.0"
ACTION_TO_FEEDBACK = {
    "approve": "accept",
    "reject": "reject",
    "rename": "rename",
    "merge": "merge",
    "uncertain": "note",
}
ACTION_LABELS = {
    "approve": "通过",
    "reject": "驳回",
    "rename": "改名",
    "merge": "合并",
    "uncertain": "不确定",
}


class ReviewError(RuntimeError):
    pass


def _now() -> str:
    return cfg.now_iso()


def _resolve(target: str) -> Tuple[Path, Path]:
    p = Path(target).expanduser().resolve()
    if p.name == "deep-dive" and p.is_dir():
        return p.parent, p
    if (p / "deep-dive").is_dir():
        return p, p / "deep-dive"
    raise ReviewError(f"找不到项目或 deep-dive 目录：{p}")


def _read_json(path: Path, default: Any = None) -> Any:
    try:
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return default
    return default


def _write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _queue(deep: Path) -> Dict[str, Any]:
    q = _read_json(deep / "_forge" / "review-queue.json", None)
    if not isinstance(q, dict):
        raise ReviewError(
            f"缺少复核队列：{deep / '_forge' / 'review-queue.json'}；"
            "请先运行 python -X utf8 scripts/auto_confirm.py run <项目>"
        )
    return q


def _html_escape(s: Any) -> str:
    import html
    return html.escape(str(s if s is not None else ""), quote=True)


def _render_review_html(queue: Dict[str, Any], project: str) -> str:
    items = queue.get("items") or []
    summary = queue.get("summary") or {}
    safe_data = json.dumps({
        "project": project,
        "generated_at": queue.get("generated_at") or "",
        "policy_version": queue.get("policy_version") or "",
        "summary": summary,
        "items": items,
    }, ensure_ascii=False).replace("</", "<\\/")

    mod_counts = Counter(str(it.get("module") or "other") for it in items)
    module_buttons = ['<button class="pill active" data-mod="all">全部 ' + str(len(items)) + '</button>']
    for mod, n in sorted(mod_counts.items()):
        module_buttons.append(
            f'<button class="pill" data-mod="{_html_escape(mod)}">{_html_escape(mod)} · {n}</button>'
        )

    html = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>人工复核台 · __TITLE__</title>
<style>
:root{--ink:#2b2118;--muted:#7b6a55;--paper:#fffaf0;--line:#e8d9c2;--red:#8b2f2f;--blue:#1f3a5f;--green:#1f6f4a;--amber:#b45309}
*{box-sizing:border-box}
body{margin:0;background:linear-gradient(180deg,#f7f1e6,#efe5d4);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif}
header{background:linear-gradient(135deg,#1f3a5f,#8b2f2f);color:#fff;padding:22px 26px}
header h1{margin:0 0 6px;font-size:22px} header p{margin:0;opacity:.92;font-size:13px}
.wrap{max-width:1280px;margin:0 auto;padding:18px 18px 60px}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:10px;margin:14px 0}
.stat{background:#fff;border:1px solid var(--line);border-radius:12px;padding:12px 14px;box-shadow:0 1px 3px rgba(80,50,20,.05)}
.stat b{display:block;font-size:22px;color:var(--red)} .stat span{font-size:12px;color:var(--muted)}
.toolbar{background:#fff;border:1px solid var(--line);border-radius:14px;padding:12px;margin-bottom:14px;display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.toolbar input[type=search]{flex:1;min-width:200px;padding:8px 10px;border:1px solid var(--line);border-radius:9px;font-size:13px}
select{padding:8px 10px;border:1px solid var(--line);border-radius:9px;background:#fff;font-size:13px}
.pill{border:1px solid var(--line);background:#fbf5ea;color:var(--ink);border-radius:999px;padding:6px 11px;font-size:12px;cursor:pointer}
.pill.active{background:var(--blue);color:#fff;border-color:var(--blue)}
.btn{border:1px solid transparent;border-radius:9px;padding:7px 11px;font-size:12px;cursor:pointer;font-weight:600}
.btn.ghost{background:#fff;border-color:var(--line);color:var(--ink)}
.btn.primary{background:var(--blue);color:#fff}
.btn.good{background:#e8f5ee;color:var(--green);border-color:#b9dfc9}
.btn.bad{background:#fdecec;color:#b91c1c;border-color:#f3c1c1}
.btn.warn{background:#fff4e5;color:var(--amber);border-color:#f0d0a0}
.card{background:#fff;border:1px solid var(--line);border-radius:14px;padding:14px 16px;margin:10px 0;box-shadow:0 1px 3px rgba(80,50,20,.04)}
.card.decided{opacity:.72;border-style:dashed}
.card .top{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-bottom:6px}
.badge{font-size:11px;border-radius:999px;padding:2px 8px;background:#f1e6d2;color:#5a4630}
.badge.high{background:#fde2e2;color:#9b1c1c}.badge.medium{background:#fff0d5;color:#9a5b00}.badge.low{background:#eef5e4;color:#456416}
.card h3{margin:0;font-size:16px;flex:1;min-width:180px}
.card .meta{font-size:12px;color:var(--muted);line-height:1.7}
.evidence{margin-top:8px;padding:9px 11px;background:#fbf7ef;border-left:3px solid #c8a97e;border-radius:6px;font-size:12px;line-height:1.65}
.evidence code{background:#f1e8d8;border-radius:4px;padding:1px 4px}
.actions{display:flex;flex-wrap:wrap;gap:6px;margin-top:10px;align-items:center}
.actions input.naming{padding:6px 8px;border:1px solid var(--line);border-radius:8px;font-size:12px;min-width:120px}
.actions input.note{padding:6px 8px;border:1px solid var(--line);border-radius:8px;font-size:12px;min-width:180px;flex:1}
.decision-tag{font-size:12px;font-weight:700;padding:3px 8px;border-radius:999px;background:#edf3ff;color:#1e3a8a}
.empty{background:#fff;border:1px dashed var(--line);border-radius:14px;padding:34px;text-align:center;color:var(--muted)}
.footer{position:fixed;left:0;right:0;bottom:0;background:#fffdf8;border-top:1px solid var(--line);padding:9px 18px;display:flex;gap:8px;flex-wrap:wrap;align-items:center;box-shadow:0 -2px 8px rgba(80,50,20,.06);z-index:5}
.footer .grow{flex:1;font-size:12px;color:var(--muted)}
.toast{position:fixed;right:16px;bottom:64px;background:#2b2118;color:#fff;padding:9px 13px;border-radius:9px;font-size:12px;opacity:0;transition:.2s;z-index:9}
.toast.show{opacity:.95}
.hidden{display:none!important}
@media(max-width:700px){header{padding:16px}.wrap{padding:12px}.footer{position:static;margin-top:16px}}
</style>
</head>
<body>
<header>
  <h1>🗂️ 门下省 · 人工复核台</h1>
  <p>__TITLE__ · 策略版本 __POLICY__ · 队列生成 __GENERATED__ · 决策只写本地 feedback，不冒充 human_confirmed</p>
</header>
<div class="wrap">
  <div class="stats" id="stats"></div>
  <div class="toolbar">
    <input type="search" id="q" placeholder="🔍 搜索对象 / 原因 / 建议 / 证据 / 规则 ID">
    <select id="priority">
      <option value="all">全部优先级</option>
      <option value="high">🔴 高</option>
      <option value="medium">🟠 中</option>
      <option value="low">🟡 低</option>
    </select>
    <select id="status">
      <option value="all">全部状态</option>
      <option value="pending">未处理</option>
      <option value="decided">已处理</option>
    </select>
    <button class="btn ghost" id="resetFilter">↺ 重置筛选</button>
  </div>
  <div class="toolbar" style="padding:9px 12px">
    <div id="modulePills" style="display:flex;flex-wrap:wrap;gap:6px">__MODULE_BUTTONS__</div>
  </div>
  <div id="list"></div>
</div>
<div class="footer">
  <div class="grow" id="footerInfo">已载入本地决策</div>
  <button class="btn ghost" id="importBtn">📥 导入决策 JSON</button>
  <input type="file" id="importFile" accept="application/json,.json" class="hidden">
  <button class="btn warn" id="clearAll">🗑️ 清空本地决策</button>
  <button class="btn primary" id="exportBtn">📤 导出 review-decisions.json</button>
</div>
<div class="toast" id="toast"></div>
<script>
const DATA = __DATA__;
const STORAGE_KEY = 'nsforge-review:' + DATA.project;
let decisions = {};
try { decisions = JSON.parse(localStorage.getItem(STORAGE_KEY) || '{}') || {}; } catch (e) { decisions = {}; }
const filter = { mod: 'all', priority: 'all', status: 'all', q: '' };
const $ = (id) => document.getElementById(id);

function esc(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}
function save() {
  try { localStorage.setItem(STORAGE_KEY, JSON.stringify(decisions)); } catch (e) {}
  render();
}
function toast(msg) {
  const t = $('toast'); t.textContent = msg; t.classList.add('show');
  setTimeout(() => t.classList.remove('show'), 1800);
}
function decisionOf(it) { return decisions[it.id] || null; }
function stats() {
  const items = DATA.items || [];
  let approved=0, rejected=0, renamed=0, merged=0, uncertain=0, decided=0;
  for (const it of items) {
    const d = decisionOf(it);
    if (!d) continue;
    decided++;
    if (d.action === 'approve') approved++;
    else if (d.action === 'reject') rejected++;
    else if (d.action === 'rename') renamed++;
    else if (d.action === 'merge') merged++;
    else if (d.action === 'uncertain') uncertain++;
  }
  return { total: items.length, pending: items.length - decided, decided, approved, rejected, renamed, merged, uncertain };
}
function renderStats() {
  const s = stats();
  const cards = [
    ['待复核', s.pending, '📋'],
    ['已处理', s.decided, '✅'],
    ['通过', s.approved, '👍'],
    ['驳回', s.rejected, '⛔'],
    ['改名', s.renamed, '✏️'],
    ['合并', s.merged, '🔗'],
    ['不确定', s.uncertain, '❓'],
  ];
  $('stats').innerHTML = cards.map(([label, value, icon]) =>
    '<div class="stat"><b>' + icon + ' ' + value + '</b><span>' + label + '</span></div>'
  ).join('');
  $('footerInfo').textContent = '共 ' + s.total + ' 项 · 已处理 ' + s.decided + ' · 未处理 ' + s.pending + ' · 导出后执行 review_ui.py apply 写回 feedback.jsonl';
}
function render() {
  renderStats();
  const items = (DATA.items || []).filter((it) => {
    if (filter.mod !== 'all' && String(it.module || 'other') !== filter.mod) return false;
    if (filter.priority !== 'all' && String(it.priority || 'medium') !== filter.priority) return false;
    const d = decisionOf(it);
    if (filter.status === 'pending' && d) return false;
    if (filter.status === 'decided' && !d) return false;
    if (filter.q) {
      const hay = [it.target, it.reason, it.recommended_action, it.module, it.kind, JSON.stringify(it.evidence || []), (it.rule || {}).id].join(' ').toLowerCase();
      if (!hay.includes(filter.q.toLowerCase())) return false;
    }
    return true;
  });
  if (!items.length) {
    $('list').innerHTML = '<div class="empty">🎉 没有符合条件的复核项（或已全部处理）。</div>';
    return;
  }
  $('list').innerHTML = items.map((it) => {
    const d = decisionOf(it) || {};
    const pr = String(it.priority || 'medium');
    const priLabel = pr === 'high' ? '🔴 高' : (pr === 'low' ? '🟡 低' : '🟠 中');
    const evs = (it.evidence || []).map((e) => {
      const q = e.quote || e.note || '';
      return '<div class="evidence">📎 <code>' + esc(e.path || '') + '</code>' +
        (e.chapter != null ? ' · 第' + esc(e.chapter) + '章' : '') +
        (q ? '<br>“' + esc(q) + '”' : '') + '</div>';
    }).join('');
    const decTag = d.action ? '<span class="decision-tag">已标记：' + esc(d.label || d.action) + (d.new_name ? ' → ' + esc(d.new_name) : '') + '</span>' : '';
    const renameVal = esc(d.new_name || '');
    const noteVal = esc(d.note || '');
    return '<div class="card ' + (d.action ? 'decided' : '') + '" data-id="' + esc(it.id) + '">' +
      '<div class="top">' +
        '<span class="badge ' + esc(pr) + '">' + priLabel + '</span>' +
        '<span class="badge">' + esc(it.module) + ' · ' + esc(it.kind || '') + '</span>' +
        '<h3>🎯 ' + esc(it.target) + '</h3>' +
        '<span class="badge">置信度 ' + esc(it.confidence) + '</span>' +
        decTag +
      '</div>' +
      '<div class="meta">原因：' + esc(it.reason || '—') + '<br>建议：' + esc(it.recommended_action || '—') +
        '<br>规则：<code>' + esc((it.rule || {}).id || '') + '</code> · 版本 ' + esc((it.rule || {}).version || '') + '</div>' +
      evs +
      '<div class="actions">' +
        '<input class="naming" data-role="name" placeholder="改名/合并到…" value="' + renameVal + '">' +
        '<button class="btn good" data-act="approve">👍 通过</button>' +
        '<button class="btn bad" data-act="reject">⛔ 驳回</button>' +
        '<button class="btn" data-act="rename">✏️ 改名</button>' +
        '<button class="btn" data-act="merge">🔗 合并</button>' +
        '<button class="btn warn" data-act="uncertain">❓ 不确定</button>' +
        '<input class="note" data-role="note" placeholder="备注（可选）" value="' + noteVal + '">' +
        '<button class="btn ghost" data-act="clear">↺ 清除</button>' +
      '</div>' +
    '</div>';
  }).join('');
}
const LABELS = {approve:'通过', reject:'驳回', rename:'改名', merge:'合并', uncertain:'不确定'};
document.addEventListener('click', (ev) => {
  const pill = ev.target.closest('.pill');
  if (pill) {
    filter.mod = pill.dataset.mod || 'all';
    document.querySelectorAll('.pill').forEach((p) => p.classList.toggle('active', p === pill));
    render(); return;
  }
  const btn = ev.target.closest('button[data-act]');
  if (!btn) return;
  const card = btn.closest('.card'); if (!card) return;
  const id = card.dataset.id;
  const act = btn.dataset.act;
  const name = (card.querySelector('input[data-role=name]') || {}).value || '';
  const note = (card.querySelector('input[data-role=note]') || {}).value || '';
  if (act === 'clear') { delete decisions[id]; save(); toast('已清除该条决策'); return; }
  if ((act === 'rename' || act === 'merge') && !name.trim()) { toast('请先填写改名/合并目标'); return; }
  decisions[id] = {action: act, label: LABELS[act] || act, new_name: (act === 'rename' || act === 'merge') ? name.trim() : '', note: note.trim(), decided_at: new Date().toISOString()};
  save();
  toast('已标记：' + (LABELS[act] || act));
});
$('q').addEventListener('input', (e) => { filter.q = e.target.value.trim(); render(); });
$('priority').addEventListener('change', (e) => { filter.priority = e.target.value; render(); });
$('status').addEventListener('change', (e) => { filter.status = e.target.value; render(); });
$('resetFilter').addEventListener('click', () => {
  filter.mod = 'all'; filter.priority = 'all'; filter.status = 'all'; filter.q = '';
  $('q').value = ''; $('priority').value = 'all'; $('status').value = 'all';
  document.querySelectorAll('.pill').forEach((p) => p.classList.toggle('active', p.dataset.mod === 'all'));
  render();
});
$('exportBtn').addEventListener('click', () => {
  const rows = [];
  for (const it of (DATA.items || [])) {
    const d = decisionOf(it);
    if (!d) continue;
    rows.push({id: it.id, module: it.module, kind: it.kind, target: it.target, action: d.action,
      new_name: d.new_name || '', note: d.note || '', decided_at: d.decided_at || ''});
  }
  const payload = {schema: 'novel-style-forge/review-decisions@1', project: DATA.project,
    exported_at: new Date().toISOString(), queue_generated_at: DATA.generated_at, decisions: rows};
  const blob = new Blob([JSON.stringify(payload, null, 2)], {type: 'application/json'});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'review-decisions.json';
  document.body.appendChild(a); a.click(); a.remove();
  toast('已导出 ' + rows.length + ' 条决策');
});
$('importBtn').addEventListener('click', () => $('importFile').click());
$('importFile').addEventListener('change', (e) => {
  const f = e.target.files && e.target.files[0]; if (!f) return;
  const rd = new FileReader();
  rd.onload = () => {
    try {
      const obj = JSON.parse(String(rd.result || '{}'));
      const rows = Array.isArray(obj) ? obj : (obj.decisions || []);
      let n = 0;
      for (const row of rows) {
        if (!row || !row.id) continue;
        decisions[row.id] = {action: row.action || row.label, label: row.label || LABELS[row.action] || row.action,
          new_name: row.new_name || '', note: row.note || '', decided_at: row.decided_at || new Date().toISOString()};
        n++;
      }
      save(); toast('已导入 ' + n + ' 条决策');
    } catch (err) { toast('导入失败：JSON 格式不对'); }
  };
  rd.readAsText(f); e.target.value = '';
});
$('clearAll').addEventListener('click', () => {
  if (confirm('确定清空浏览器里保存的全部复核决策？')) { decisions = {}; save(); toast('已清空本地决策'); }
});
render();
</script>
</body>
</html>
"""
    return (html
            .replace("__TITLE__", _html_escape(project))
            .replace("__POLICY__", _html_escape(queue.get("policy_version") or ""))
            .replace("__GENERATED__", _html_escape(queue.get("generated_at") or ""))
            .replace("__MODULE_BUTTONS__", "".join(module_buttons))
            .replace("__DATA__", safe_data))


def build(target: str) -> Path:
    project_dir, deep = _resolve(target)
    queue = _queue(deep)
    out = deep / "_forge" / "review.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(_render_review_html(queue, str(project_dir)), encoding="utf-8")
    n = len(queue.get("items") or [])
    print(f"[OK] 人工复核台已生成：{out} ｜ 待复核 {n} 条")
    print("    浏览器打开后可筛选/标记/导出 review-decisions.json，再用 review_ui.py apply 写回 feedback。")
    return out


def _normalize_decisions(obj: Any) -> List[Dict[str, Any]]:
    if isinstance(obj, dict):
        if isinstance(obj.get("decisions"), list):
            return [x for x in obj["decisions"] if isinstance(x, dict)]
        # 兼容 {id: {action: ...}} 形式
        rows: List[Dict[str, Any]] = []
        for id_, d in obj.items():
            if isinstance(d, dict):
                row = dict(d)
                row.setdefault("id", id_)
                rows.append(row)
        return rows
    if isinstance(obj, list):
        return [x for x in obj if isinstance(x, dict)]
    return []


def apply(target: str, input_path: str, dry_run: bool = False, rerun_auto: bool = False) -> int:
    project_dir, deep = _resolve(target)
    queue = _queue(deep)
    items = {str(it.get("id")): it for it in (queue.get("items") or []) if isinstance(it, dict)}
    inp = Path(input_path).expanduser()
    if not inp.is_file():
        raise ReviewError(f"决策文件不存在：{inp}")
    try:
        raw = json.loads(inp.read_text(encoding="utf-8-sig"))
    except Exception as e:
        raise ReviewError(f"决策文件 JSON 解析失败：{type(e).__name__}: {e}")
    rows = _normalize_decisions(raw)
    if not rows:
        print("[WARN] 决策文件里没有可用的 decisions")
        return 0

    forge = deep / "_forge"
    applied_path = forge / "review-applied.json"
    applied = _read_json(applied_path, {})
    if not isinstance(applied, dict):
        applied = {}
    applied_keys = set(applied.get("keys") or [])
    accepted_rows: List[Dict[str, Any]] = []
    skipped: List[str] = []
    unknown: List[str] = []

    for row in rows:
        id_ = str(row.get("id") or "").strip()
        if not id_ or id_ not in items:
            unknown.append(id_ or "(空 id)")
            continue
        it = items[id_]
        action = str(row.get("action") or "").strip().lower()
        if action not in ACTION_TO_FEEDBACK:
            skipped.append(f"{id_}: 未知 action={action!r}")
            continue
        new_name = str(row.get("new_name") or "").strip()
        if action in ("rename", "merge") and not new_name:
            skipped.append(f"{id_}: {action} 缺少 new_name")
            continue
        kind = ACTION_TO_FEEDBACK[action]
        value = new_name if action in ("rename", "merge") else ""
        key = f"{id_}|{kind}|{value}"
        if key in applied_keys:
            skipped.append(f"{id_}: 相同决策已写入过，跳过重复")
            continue
        note_parts = [f"review:{action}", f"target={it.get('target')}", f"module={it.get('module')}"]
        if it.get("reason"):
            note_parts.append(f"reason={it.get('reason')}")
        if row.get("note"):
            note_parts.append(f"note={row.get('note')}")
        rec = {
            "kind": kind,
            "module": it.get("module") or "",
            "target": it.get("target") or "",
            "value": value,
            "note": "；".join(note_parts),
            "source": "review_ui",
            "review_id": id_,
            "review_action": action,
            "decided_at": row.get("decided_at") or _now(),
        }
        accepted_rows.append(rec)
        applied_keys.add(key)

    if dry_run:
        print(f"[dry-run] 将写入 feedback {len(accepted_rows)} 条 ｜ 跳过 {len(skipped)} ｜ 未知 id {len(unknown)}")
        for r in accepted_rows[:20]:
            print(f"  - {r['module']} · {r['target']} · {r['kind']} -> {r['value'] or '(无)'}")
        return 0

    for rec in accepted_rows:
        cfg.append_feedback(deep, rec)
    # 记录可审计的复核结果（追加式，不覆盖历史）
    if accepted_rows:
        with (forge / "review-decisions.jsonl").open("a", encoding="utf-8") as f:
            for rec in accepted_rows:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        _write_json(applied_path, {
            "schema": "novel-style-forge/review-applied@1",
            "updated_at": _now(),
            "keys": sorted(applied_keys),
            "total_applied": len(applied_keys),
        })
    summary = {
        "schema": "novel-style-forge/review-results@1",
        "updated_at": _now(),
        "project": str(project_dir),
        "queue_total": len(items),
        "applied_now": len(accepted_rows),
        "skipped": skipped,
        "unknown_ids": unknown,
        "by_action": dict(Counter(r.get("review_action") for r in accepted_rows)),
    }
    _write_json(forge / "review-results.json", summary)
    print(f"[OK] 复核决策已写回：{print_path(forge / 'feedback.jsonl')} ｜ 新增 {len(accepted_rows)} 条")
    if skipped:
        print(f"     跳过 {len(skipped)} 条（重复/缺参数/未知动作）")
    if unknown:
        print(f"     未知 id {len(unknown)} 条（队列可能已刷新，已忽略）")
    if accepted_rows:
        print("     提示：feedback.jsonl 已写入；重跑相关模块（或 pipeline.py run --only 模块）后生效。")
    if rerun_auto:
        import subprocess
        py = sys.executable
        cmd = [py, "-X", "utf8", str(Path(__file__).resolve().parent / "auto_confirm.py"), "run", str(project_dir)]
        r = subprocess.run(cmd, cwd=str(Path(__file__).resolve().parent.parent), text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0:
            print(f"[WARN] auto_confirm 重跑返回 {r.returncode}", file=sys.stderr)
    return 0


def print_path(p: Path) -> str:
    return str(p)


def status(target: str) -> int:
    _project, deep = _resolve(target)
    queue = _queue(deep)
    forge = deep / "_forge"
    results = _read_json(forge / "review-results.json", {}) or {}
    applied = _read_json(forge / "review-applied.json", {}) or {}
    total = len(queue.get("items") or [])
    print(json.dumps({
        "queue_total": total,
        "last_apply": {
            "updated_at": results.get("updated_at"),
            "applied_now": results.get("applied_now"),
            "by_action": results.get("by_action"),
        },
        "total_applied_keys": applied.get("total_applied", 0),
        "review_html": str(forge / "review.html"),
        "feedback": str(forge / "feedback.jsonl"),
    }, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="门下省 · 人工复核台（review-queue → HTML → feedback）")
    sub = ap.add_subparsers(dest="command", required=True)
    pb = sub.add_parser("build", help="生成 _forge/review.html 交互复核台")
    pb.add_argument("target", help="项目目录或 deep-dive 目录")
    pa = sub.add_parser("apply", help="把导出的 review-decisions.json 写回 feedback.jsonl")
    pa.add_argument("target")
    pa.add_argument("--input", required=True, help="浏览器导出的 review-decisions.json")
    pa.add_argument("--dry-run", action="store_true")
    pa.add_argument("--rerun-auto", action="store_true", help="写回后重跑 auto_confirm 刷新队列")
    ps = sub.add_parser("status", help="查看复核台 / 决策写回摘要")
    ps.add_argument("target")
    return ap


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "build":
            build(args.target)
            return 0
        if args.command == "apply":
            return apply(args.target, args.input, dry_run=bool(args.dry_run), rerun_auto=bool(args.rerun_auto))
        if args.command == "status":
            return status(args.target)
        return 2
    except ReviewError as e:
        print(f"[FAIL] {e}", file=sys.stderr)
        return 2
    except Exception as e:
        print(f"[FAIL] {type(e).__name__}: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
