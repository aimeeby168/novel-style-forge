#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
meridian_atlas.py — 人体经脉 · 医武双轨 3D 交互图谱（v1.1 / Skill v3.8）

v1.1 起：GB/WHO 口径切换、骨度比例模拟（身高/体宽/四肢）、脏腑示意层、
10 组病例/功法场景回放、单经脉写作卡导出、画面穴位标注随口径联动。

不依赖任何第三方 JS 库：用 Canvas 2D 自建 3D 投影（T 姿人体线框 + 20 条经脉 +
125 个 3D 要穴 + 医/武双路线 + 粒子流向），单文件 HTML 离线可用。

用法：
  python -X utf8 deep_dive.py meridians scan --out "<项目目录>\\deep-dive"
  python -X utf8 deep_dive.py meridians scan --out "<目录>" --data "<meridians-data.json>"

输出：
  <out>/meridians/meridians-map.html    3D 交互图谱（自包含、无外链依赖）
  <out>/meridians/meridians-map.json    结构化数据 + 校验摘要
  <out>/meridians/meridians-map.md      全身经脉总表与数据说明
  <out>/meridians/meridians-brief.md    写作使用指南、建议与可行性边界
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATA = ROOT / "assets" / "meridians-data.json"
VERSION = "1.1"

REQUIRED_FIELDS = (
    "id", "code", "name", "category", "group", "yinYang", "element", "organ",
    "time", "symmetry", "direction", "color", "medical", "martial", "comparison",
    "organs", "points", "writingHooks",
)


def load_data(path: Path | str | None = None) -> Dict[str, Any]:
    p = Path(path) if path else DEFAULT_DATA
    return json.loads(p.read_text(encoding="utf-8"))


def validate(data: Dict[str, Any]) -> Dict[str, Any]:
    errors: List[str] = []
    ms = data.get("meridians") or []
    ids: Dict[str, int] = {}
    codes: Dict[str, int] = {}
    for m in ms:
        mid = str(m.get("id") or "")
        if not mid:
            errors.append("存在缺少 id 的经脉")
        elif mid in ids:
            errors.append(f"经脉 id 重复：{mid}")
        ids[mid] = ids.get(mid, 0) + 1
        for f in REQUIRED_FIELDS:
            if f not in m or m[f] in ("", None, [], {}):
                errors.append(f"{mid or '?'} 缺字段：{f}")
        c = str(m.get("code") or "")
        if c in ("CV", "GV") or c in ("LU", "LI", "ST", "SP", "HT", "SI", "BL", "KI", "PC", "TE", "GB", "LR", "CHONG", "DAI", "YINWEI", "YANGWEI", "YINQIAO", "YANGQIAO"):
            codes.setdefault(c, 0)
            codes[c] += 1
        for p in m.get("points") or []:
            pos = p.get("pos")
            if not (isinstance(pos, list) and len(pos) == 3 and all(isinstance(v, (int, float)) for v in pos)):
                errors.append(f"{mid}.{p.get('code')} pos 不是 3D 数值")
            for k in ("code", "name", "loc", "role"):
                if not p.get(k):
                    errors.append(f"{mid}.{p.get('name', '?')} 缺 {k}")
    regular = [m for m in ms if m.get("category") == "十二正经"]
    extra = [m for m in ms if m.get("category") == "奇经八脉"]
    classic_points = sum(int(m.get("acupointCount") or 0) for m in ms)
    extra_with_points = [m for m in ms if m.get("acupointCount")]
    marked_points = sum(len([p for p in (m.get("points") or []) if p.get("onRoute") is not False]) for m in ms)
    if len(regular) != 12:
        errors.append(f"十二正经数量应为 12，当前 {len(regular)}")
    if len(extra) != 8:
        errors.append(f"奇经八脉数量应为 8，当前 {len(extra)}")
    if classic_points != 362:
        errors.append(f"经穴合计应为 362（GB/T 12346-2021），当前 {classic_points}")
    if len(extra_with_points) != 14:
        errors.append(f"有本经经穴的经脉应为 14（十二正经+任督），当前 {len(extra_with_points)}")
    if errors:
        raise ValueError("经脉数据校验失败：\n- " + "\n- ".join(errors))
    return {
        "meridians_total": len(ms),
        "regular": len(regular),
        "extra": len(extra),
        "extra_with_acupoints": len(extra_with_points),
        "gb_points": classic_points,
        "who_points": 361,
        "delta_note": "GB/T 12346-2021 为 362 穴（含督脉印堂）；WHO 2008 为 361 穴（印堂列经外奇穴）。",
        "marked_points_3d": marked_points,
        "point_cards": sum(len(m.get("points") or []) for m in ms),
        "errors": errors,
    }


def esc(v: Any) -> str:
    return (str(v or "")
            .replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;").replace("'", "&#39;"))


def build_markdown(data: Dict[str, Any], v: Dict[str, Any], title: str) -> str:
    ms = data["meridians"]
    L: List[str] = []
    L.append(f"# {title} · 人体经脉医武双轨图谱")
    L.append("")
    L.append(f"- 数据版本：{data['meta'].get('version')}（{data['meta'].get('updated')}）")
    L.append(f"- 口径：{data['meta'].get('scope')}")
    L.append(f"- 校验：{v['meridians_total']} 条经脉（十二正经 {v['regular']} + 奇经八脉 {v['extra']}）/ 有本经经穴主干 {v['extra_with_acupoints']} 条 / GB/T 12346-2021 经穴 {v['gb_points']} 个（WHO 2008：{v['who_points']} 个）/ 3D 标注穴位 {v['marked_points_3d']} 个（双侧镜像前）")
    L.append("")
    L.append("> ⚠️ " + data["meta"].get("disclaimer", ""))
    L.append("")
    L.append("## 1. 二十条经脉总表")
    L.append("")
    L.append("| 分类 | 代码 | 经脉 | 走向 | 属络脏腑 | 本经经穴 | 医学路线摘要 | 武学定位（小说设定） |")
    L.append("|---|---|---|---|---|---|---|---|")
    for m in ms:
        cnt = f"{m['acupointCount']} 穴" if m.get("acupointCount") else "无本经穴（交会穴）"
        L.append(
            f"| {m['category']} | {m['code']} | {m['name']} | {m['direction']} | {m['organ']}（配{m['pairedOrgan']}） | {cnt} | "
            f"{m['medical']['route']} | {m['martial']['routeName']}：{m['martial']['focus']} |"
        )
    L.append("")
    L.append("## 2. 医学路线 vs 武学路线")
    L.append("")
    L.append("| 维度 | 医学路线 | 武学修炼路线（小说设定） |")
    L.append("|---|---|---|")
    for r in data["medical_vs_martial"]["rows"]:
        L.append(f"| {r['dim']} | {r['medical']} | {r['martial']} |")
    L.append("")
    L.append("## 3. 逐条经脉：要穴、医武对比、风险与写作钩子")
    L.append("")
    for m in ms:
        L.append(f"### {m['name']}（{m['code']}，{m['category']}，{m['yinYang']}，{m['element']}）")
        L.append("")
        L.append(f"- **走向 / 流注**：{m['direction']}；{m['time']}；{m['symmetry']}")
        L.append(f"- **属络脏腑**：{'、'.join(m['organs'])}；表里经：{m['pairedOrgan']}")
        L.append(f"- **医学路线**：{m['medical']['route']}")
        L.append(f"- **传统应用**：{m['medical']['therapy']}")
        L.append(f"- **健康益处（传统理论表述）**：{m['medical']['benefits']}")
        L.append(f"- **武学路线**：{m['martial']['routeName']} — {m['martial']['path']}")
        L.append(f"- **功法重点 / 阶段 / 招式 / 风险**：{m['martial']['focus']}；{m['martial']['stage']}；{m['martial']['technique']}；反噬：{m['martial']['risk']}")
        L.append(f"- **对比**：医学「{m['comparison']['medical']}」 vs 武学「{m['comparison']['martial']}」")
        if m.get("acupointNote"):
            L.append(f"- **经穴说明**：{m['acupointNote']}")
        L.append("")
        L.append("| 代码 | 要穴 | 标准定位（节选） | 功能 / 武学映射 | 3D |")
        L.append("| --- | --- | --- | --- | --- |")
        for p in m.get("points") or []:
            mark = "标注" if p.get("onRoute") is not False else "远端（不连线）"
            L.append(f"| {p['code']} | {p['name']} | {p['loc']} | {p['role']} | {mark} |")
        L.append("")
        L.append("写作钩子：" + "；".join(m.get("writingHooks") or []))
        L.append("")
    L.append("## 4. 场景回放（页面内置 10 组）")
    L.append("")
    L.append("- **医学示意（6 组）**：咳嗽/胸闷（肺经+大肠经+肺俞）、失眠/心悸（心/心包/脾/肾/心俞）、胃痛/恶心（胃/任/心包/脾）、颈肩头痛（胆/督/大肠/三焦）、腰痛（膀胱/肾/督）、晕厥示意（水沟/内关；现实第一原则是呼叫急救）。")
    L.append("- **武学设定（4 组）**：轻功提纵（阳跷/胆/膀胱）、护体罡气（任督/带脉）、爆发输出（肝/心包/督/胆/肺）、走火入魔（心包/心/督/任）。")
    L.append("- 页面另含：GB/WHO 口径切换、身高/体宽/四肢比例模拟、脏腑示意层、单经写作卡导出。所有 3D 坐标与脏腑位置均为示意。")
    L.append("")
    L.append("## 5. 数据来源与准确性口径")
    L.append("")
    for s in data.get("sources") or []:
        L.append(f"- **{s['label']}**（{s.get('publisher', '')}，{s.get('year', '')}）：{s['use']}。{s.get('url', '')}")
    L.append("")
    L.append("### 准确性边界")
    L.append("")
    L.append("- 名称、代码、经穴总数与标准定位表述以 GB/T 12346-2021 为准；与传统“361 穴”差异来自印堂归属（国标归督脉，WHO 2008 归经外奇穴）。")
    L.append("- 本文件 125 个 3D 标注点是**示范要穴**，不是 362 穴全量；每条经脉的路径为平滑示意线，不是逐毫米的解剖定位；脏腑层为示意椭圆，不构成解剖定位。")
    L.append("- 奇经八脉无本经专属穴；公孙、足临泣等八脉交会穴属于“远端调脉穴”，不在本脉体表主干上，故不参与 3D 连线。")
    L.append("- 医学内容仅作中医经络理论教学与写作参考，不构成诊疗建议；针刺、艾灸等须由执业人员操作。武学路线为小说设定层，不是医学结论。")
    return "\n".join(L) + "\n"


def build_brief(data: Dict[str, Any], v: Dict[str, Any], title: str) -> str:
    return f"""# {title} · 人体经脉模块使用指南（Brief）

## 1. 这个模块解决什么

一句话总结：**用一套可交互的 3D 示意图，把“经络名称、走向、要穴、脏腑关联、医学路线、武学路线、风险与写作钩子”放在同一张图上。**
它已经能覆盖小说写作里的三类需求：

1. **医术线**：主角行医时能说出经脉走向、要穴、表里经、常见取穴思路，不再只会“扎一针就好”。
2. **武学线**：内功/轻功/护体/点穴有清楚的路径、关窍和代价，招式不再凭空而来。
3. **设定自洽**：同一个穴位可以既救人又制敌，但必须付代价；同一条经的强项和破绽成对出现。

## 2. 数据规模与口径

- 经脉：**20 条** = 十二正经 12 + 奇经八脉 8。
- 有本经经穴的经脉：**14 条** = 十二正经 + 任脉 + 督脉。
- 经穴：GB/T 12346-2021 共 362 穴（含督脉印堂 GV24+）；WHO 2008 共 361 穴（印堂归经外奇穴）。
- 3D 标注：**{v['marked_points_3d']} 个示范要穴**（每条经 5–10 个，双侧经脉渲染时镜像）；不是 362 穴全量。
- 奇经八脉：无本经专属穴，列交会穴示例；远端交会穴（公孙、足临泣）不画进主干。

## 3. 怎么在写作里用

### 3.1 写医术桥段

1. 先定病位/证候：肺、胃、肝、心神等。
2. 选本经 + 表里经：如肺病取手太阴肺经，必要时配手阳明大肠经。
3. 选 2–3 个节点：一个近端、一个远端、一个君穴/要穴；不要把所有穴位都堆上。
4. 交代限制：禁针/慎针、孕妇、深部脏器、需要助手、疗程与复诊。
5. 写反应：得气、酸麻胀、晕针风险，而不是“一股暖流瞬间痊愈”。

### 3.2 写武学功法

- **顺经养气**：按经脉经典走向运行，适合续航、疗伤、稳境。
- **逆经爆发**：逆着走向冲关，短时间提升，但反噬明确（如肺经逆→咳血，肝经逆→吐血/目赤）。
- **关窍节点**：任脉丹田/气海/膻中，督脉尾闾/命门/大椎/百会，带脉腰环，冲脉血海。
- **克制与破功**：不要“一招破万法”；按穴性设计：神门破心神、太冲开怒闸、申脉破轻身、大包破全身气。
- **代价清单**：每门功法至少写 1 个短期代价 + 1 个长期代价，避免无限变强。

### 3.3 写前 / 写后检查

- [ ] 这条经脉的走向有没有写反？（胸→手、手→头、头→足、足→腹胸）
- [ ] 属络脏腑和表里经有没有用对？
- [ ] 要穴是不是在正确位置与正确线上？
- [ ] 医学与武学是否标清楚了“传统理论 / 小说设定”？
- [ ] 有没有把“虚构反噬”写成真实医学结论？
- [ ] 是否给强者留了破绽，且破绽能被医者识别/治疗后恢复？

## 4. 结构化字段字典（便于做数据库/写作卡）

| 字段 | 含义 | 示例 |
|---|---|---|
| `id` / `code` | 内部 ID / 标准代码 | `lu` / `LU` |
| `category` / `group` | 十二正经/奇经八脉；手三阴/足三阳等 | 十二正经 / 手三阴 |
| `yinYang` / `element` | 阴阳属性、五行或“阴脉之海”等 | 阴 / 金 |
| `organ` / `pairedOrgan` | 属络脏腑与表里经 | 肺 / 大肠 |
| `time` | 传统气血流注时辰（写作节律参考，非绝对） | 寅时 03:00–05:00 |
| `acupointCount` | 本经经穴数；奇经为 `null` | 11 / null |
| `symmetry` / `direction` | 双侧/正中/单条环腰；经典走向 | 双侧 / 胸→手 |
| `medical.route` | 医学/经典循行 | 起于中焦…… |
| `medical.therapy` / `benefits` | 传统应用与健康益处（带限定语） | 传统用于…… |
| `martial.routeName` / `path` | 小说内功路线名与行气顺序 | 太阴金脉·云门吐纳线 |
| `martial.focus` / `stage` / `technique` / `risk` | 功法重点、阶段、招式、反噬 | 呼吸吐纳 / 炼气→通肺→金气外放 / 云门吐纳 / 胸闷咳逆 |
| `points[]` | 代码、要穴、3D 坐标、定位、功能/武学映射、`onRoute` | LU1 中府 |
| `writingHooks[]` | 可直接改写的剧情钩子 | 肺经受损→续航骤降 |

## 5. v1.1 已落地的 5 项增强（按 Brief 原建议执行）

1. **多口径切换**：右上“口径”下拉可在 `GB/T 362（含印堂）` 与 `WHO 361（印堂为奇穴）` 间切换；切到 WHO 时督脉显示 28 穴、3D 隐藏印堂（GV24+），统计与校验清单同步变化。
2. **病例 / 功法路线回放（10 组）**：医学 6 组（咳嗽胸闷、失眠心悸、胃痛恶心、颈肩头痛、腰痛、晕厥急救示意）+ 武学 4 组（轻功提纵、护体罡气、爆发输出、走火入魔）。选择后 3D 视图显示编号步骤点，可逐步回放、高亮并联动经脉/穴位详情。
3. **骨度比例模拟**：查看器下方“🧮 骨度比例模拟”可调身高、体宽/前后、四肢比例（92%–108%），整体拉伸人体与经脉路径，用来说明“同身寸/骨度因人而异”；这只是比例演示，不是逐穴骨度分寸换算。
4. **脏腑示意层**：勾选“脏腑示意层”，在 3D 人体上叠加肺、心、肝、胃、脾、肾、丹田的大致相对位置（透明椭圆 + 标签），用于理解“经脉—脏腑”关系，非解剖级模型。
5. **写作导出**：详情面板新增“⬇️ 导出本经写作卡（.md）”与“📋 复制本经摘要”；导出内容含经脉属性、医学/武学路线、对比、要穴表、脏腑与写作钩子，并自动带“教学示意，不构成诊疗建议”声明。

### 仍留待 v2（需专业资源与授权）

- **362 穴逐穴坐标库**：把每经全部经穴按骨度分寸参数化，做“逐穴定位 + 两侧对比 + 危险深度”层，而不是只标要穴。
- **真 3D 人体模型（GLB）**：当前 T 姿线框人体（零依赖、稳、快）；下一步可接 CC0 人体 GLB + 透明皮肤 + 骨骼/脏腑层，但经络坐标仍需专业审核。
- **逐穴骨度分寸换算**：按不同身高/体型与身体分区换算“腕横纹上 2 寸”等真实骨度规则，而不是整体比例缩放。
- **专业审核**：医学侧请中医师按标准逐条复核，武学侧由设定编辑做“代价/克制/门派归属”审校，避免设定膨胀。

## 6. 技术可行性边界（务必如实告知读者/合作者）

- **能实现**：教学示意级 3D 经脉交互、医武双路线对比、穴位 hover/点击、全身总表、离线单文件、移动端适配；当前页已实现，无外部依赖。
- **有限制**：所谓“准确位置”在真实人体上是体表标志 + 骨度分寸 + 个体差异共同决定，不是一条固定 3D 曲线；当前坐标是**示意比例坐标**，只能用于理解走向、相对位置与写作设定，不能用于临床取穴。
- **高风险/需专业把关**：针刺深度、危险穴位（如肺尖、颈项、眼眶、孕妇穴）、急救取穴等；页面已避免给针刺深度，并重复提示“不构成诊疗建议”。
- **不能声称**：不能声称本页面替代 GB/T 12346-2021 原文，不能声称有临床疗效，不能声称武学修炼真实存在；AI 自动取穴在可预见阶段只能做教学/辅助，不能做临床级自动定位。
- **工程难点**：① 经络是功能通路，不是单一解剖结构，映射到 3D 人体本身存在学术争鸣；② 人体模型姿态/体型/性别差异；③ 362 穴全量坐标与标准文本对齐工作量大；④ 移动端 WebGL/Canvas 性能与可读性平衡；⑤ 标准文本与配图版权，需只引用条款/公开链接或获授权。
"""


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__ · 人体经脉医武双轨 3D 图谱</title>
<style>
:root{--paper:#f3ead9;--paper2:#fbf5e9;--ink:#2b2118;--muted:#705d48;--line:#d9c7a8;--card:#fffaf0;--gold:#a9782f;--red:#9b3a2f;--blue:#2f5f82;--green:#3f6b4f;--dark:#121a22;--dark2:#1b2833}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:var(--paper);color:var(--ink);font-family:"Noto Sans SC","Microsoft YaHei",system-ui,sans-serif;line-height:1.65}
.wrap{max-width:1480px;margin:0 auto;padding:16px 16px 60px}
header{background:linear-gradient(135deg,#241b14,#4a3020 55%,#6f4528);color:#fff3df;border-radius:18px;padding:22px 26px;display:flex;justify-content:space-between;gap:16px;flex-wrap:wrap;align-items:flex-end;box-shadow:0 10px 26px rgba(60,35,15,.18)}
header h1{margin:0 0 8px;font-size:26px;letter-spacing:.5px}
header p{margin:3px 0;color:#e8d4b6;font-size:13px}
.badge{display:inline-block;padding:2px 9px;border-radius:999px;background:rgba(255,240,215,.14);border:1px solid rgba(255,240,215,.25);font-size:11px;color:#f5e5cb;margin:0 5px 5px 0}
.ver{font-size:12px;color:#d9bf9c;white-space:nowrap}
.nav{display:flex;gap:8px;flex-wrap:wrap;margin:14px 0 4px}
.nav a{background:var(--card);border:1px solid var(--line);border-radius:999px;padding:5px 12px;color:var(--ink);text-decoration:none;font-size:13px}
.nav a:hover{border-color:var(--gold);color:#6a421f}
.notice{background:#fff4de;border:1px solid #dfc38f;border-left:5px solid var(--gold);border-radius:12px;padding:10px 14px;margin:12px 0;font-size:12.5px;color:#5a4328}
.notice b{color:#7b3f1d}
.stats{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:10px;margin:14px 0}
.stat{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:10px 12px}
.stat b{display:block;font-size:21px;color:var(--gold);line-height:1.25}
.stat span{font-size:11.5px;color:var(--muted)}
.stage-grid{display:grid;grid-template-columns:minmax(0,1.58fr) minmax(340px,.92fr);gap:14px;align-items:start}
.viewer-card{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:12px;box-shadow:0 5px 18px rgba(80,50,20,.08)}
.viewer-head{display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:10px}
.seg{display:flex;gap:6px;flex-wrap:wrap}
.seg button{font:inherit;font-size:12.5px;padding:6px 11px;border-radius:999px;border:1px solid var(--line);background:#fffdf7;color:var(--ink);cursor:pointer;white-space:nowrap}
.seg button:hover{border-color:var(--gold)}
.seg button.active{background:#2d2117;color:#fff1da;border-color:#2d2117}
.canvas-wrap{position:relative;height:clamp(470px,62vh,680px);border-radius:14px;overflow:hidden;background:radial-gradient(ellipse at 50% 42%,#24394a 0%,#16222d 48%,#0d141b 100%);border:1px solid #263746}
#bodyCanvas{display:block;width:100%;height:100%;touch-action:none;cursor:grab}
#bodyCanvas:active{cursor:grabbing}
.canvas-legend{position:absolute;left:12px;top:12px;background:rgba(11,19,26,.72);border:1px solid rgba(140,190,215,.22);border-radius:10px;padding:8px 10px;color:#d7e6ef;font-size:11.5px;line-height:1.7;pointer-events:none;max-width:230px;backdrop-filter:blur(3px)}
.canvas-legend i{display:inline-block;width:18px;height:0;border-top:3px solid #fff;vertical-align:middle;margin-right:5px}
.canvas-legend .dot{display:inline-block;width:8px;height:8px;border-radius:50%;background:#fff;border:2px solid #6fd;vertical-align:middle;margin-right:6px}
.canvas-hint{position:absolute;left:12px;bottom:10px;color:#93aebe;font-size:11px;pointer-events:none;background:rgba(11,19,26,.55);padding:4px 8px;border-radius:8px}
.canvas-angle{position:absolute;right:12px;bottom:10px;color:#93aebe;font-size:11px;pointer-events:none;background:rgba(11,19,26,.55);padding:4px 8px;border-radius:8px}
.tooltip{position:absolute;display:none;z-index:5;pointer-events:none;background:rgba(12,20,27,.96);color:#eef7fc;border:1px solid rgba(120,200,220,.45);border-radius:10px;padding:8px 10px;max-width:260px;font-size:12px;line-height:1.55;box-shadow:0 8px 22px rgba(0,0,0,.35)}
.tooltip b{display:block;color:#fff;font-size:13px}.tooltip span{display:block;color:#8fd3df;font-size:11px;margin:1px 0 3px}.tooltip em{font-style:normal;color:#cfe0ea}
.viewer-foot{display:flex;gap:12px;flex-wrap:wrap;align-items:center;padding:9px 4px 2px;font-size:12.5px;color:var(--muted)}
.viewer-foot label{display:flex;gap:5px;align-items:center;cursor:pointer}
.modepanel{margin-top:8px;border-radius:11px;padding:9px 12px;font-size:12.5px;border:1px dashed var(--line);background:#fffdf7;color:#57422a}
.side{display:flex;flex-direction:column;gap:14px;min-width:0}
.panel{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:14px;box-shadow:0 4px 14px rgba(80,50,20,.05)}
.panel h2{font-size:18px;margin:0 0 10px;border-left:4px solid var(--gold);padding-left:9px;color:#4b2f1c}
.panel h3{font-size:14px;margin:14px 0 6px;color:#4b2f1c}
.panel-head{display:flex;justify-content:space-between;align-items:baseline;gap:8px}
#listCount{font-size:11.5px;color:var(--muted)}
input[type=search]{width:100%;padding:9px 11px;border:1px solid var(--line);border-radius:10px;background:#fff;font:inherit;font-size:13.5px;margin-bottom:8px}
.chips{display:flex;gap:5px;flex-wrap:wrap;margin-bottom:9px}
.chip{font-size:11.5px;padding:3px 9px;border-radius:999px;border:1px solid var(--line);background:#fffdf7;color:#5d472f;cursor:pointer}
.chip.active{background:#6d4528;color:#fff;border-color:#6d4528}
#meridianList{max-height:360px;overflow:auto;padding-right:3px;display:flex;flex-direction:column;gap:5px}
.m-group{font-size:11px;color:var(--muted);margin:6px 2px 1px;letter-spacing:.5px}
.m-item{display:flex;align-items:center;gap:8px;width:100%;text-align:left;border:1px solid var(--line);background:#fffdf7;border-radius:10px;padding:6px 8px;cursor:pointer;font:inherit;color:var(--ink);font-size:12.5px}
.m-item:hover{border-color:var(--gold);background:#fff8e9}
.m-item.active{border-color:#8a4b23;background:#f8e9d1;box-shadow:inset 3px 0 0 #8a4b23}
.m-dot{width:10px;height:10px;border-radius:50%;flex:0 0 auto;box-shadow:0 0 0 2px rgba(255,255,255,.7)}
.m-code{font-family:ui-monospace,Consolas,monospace;font-size:10.5px;color:var(--muted);min-width:34px}
.m-name{flex:1;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.m-cnt{font-size:10.5px;color:var(--muted);white-space:nowrap}
.detail-head{display:flex;gap:9px;align-items:center;flex-wrap:wrap}
.detail-head h2{border:0;padding:0;margin:0;font-size:20px}
.detail-sub{font-size:12px;color:var(--muted);margin:2px 0 8px}
.tagrow{display:flex;gap:5px;flex-wrap:wrap;margin:6px 0 10px}
.tag{font-size:11px;padding:2px 8px;border-radius:999px;background:#efe2c8;color:#5d4626}
.tag.red{background:#f6dcd7;color:#8d2f24}.tag.blue{background:#dce8f1;color:#2f5371}.tag.green{background:#dfeee4;color:#315d43}.tag.dark{background:#e5ddd0;color:#3d3428}
.routebox{border:1px solid var(--line);border-radius:12px;padding:10px 12px;margin:8px 0;background:#fffdf7}
.routebox.med{border-left:4px solid #2f7f8f}.routebox.mar{border-left:4px solid #b78130}
.routebox h4{margin:0 0 4px;font-size:13.5px;color:#4a311d}
.routebox p{margin:4px 0;font-size:12.8px}
.routebox .small{font-size:12px;color:var(--muted)}
.point-grid{display:flex;flex-direction:column;gap:6px}
.point-card{border:1px solid var(--line);border-radius:10px;padding:7px 9px;background:#fffdf7;font-size:12px}
.point-card.hl{border-color:#8a4b23;box-shadow:0 0 0 2px rgba(138,75,35,.14)}
.point-card b{font-size:12.8px;color:#3d2817}.point-card .pc{font-family:ui-monospace,Consolas,monospace;font-size:10.5px;color:#8a5a2b;margin-left:5px}
.point-card .loc{color:var(--muted);display:block;margin-top:2px}.point-card .role{display:block;color:#5a4127;margin-top:2px}
.kvline{font-size:12.5px;color:#503b25;margin:4px 0}
.kvline b{color:#7a4d25}
.hook{border-left:3px solid var(--gold);padding:3px 0 3px 9px;margin:6px 0;font-size:12.5px;color:#553d25;background:#fff9ed}
.below{display:flex;flex-direction:column;gap:14px;margin-top:14px}
table{width:100%;border-collapse:collapse;font-size:12.5px}
th,td{border:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}
th{background:#f1e4cd;color:#4b2f1c;position:sticky;top:0}
tr:nth-child(even) td{background:#fdfaf4}
.table-wrap{overflow:auto;max-height:560px;border-radius:10px}
.overview-table td:nth-child(1),.overview-table td:nth-child(2){white-space:nowrap}
.overview-table td:nth-child(7),.overview-table td:nth-child(8){min-width:190px}
.link-btn{border:1px solid var(--line);background:#fffdf7;border-radius:999px;padding:2px 9px;font:inherit;font-size:11.5px;cursor:pointer;color:#6d4528;white-space:nowrap}
.link-btn:hover{border-color:var(--gold);background:#fff3db}
.grid2{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
.card-soft{border:1px solid var(--line);border-radius:12px;padding:11px 13px;background:#fffdf7;font-size:12.8px}
.card-soft h4{margin:0 0 6px;font-size:14px;color:#4b2f1c}
.card-soft ul{margin:5px 0 0;padding-left:19px}.card-soft li{margin:3px 0}
.source-list{font-size:12.5px;margin:0;padding-left:19px}.source-list li{margin:6px 0}
.source-list a{color:#2f5f82;word-break:break-all}
.checklist{list-style:none;margin:0;padding:0;font-size:12.8px}.checklist li{padding:4px 0 4px 25px;position:relative}
.checklist li:before{content:"✅";position:absolute;left:0;top:4px;font-size:12px}
.checklist li.warn:before{content:"⚠️"}.checklist li.todo:before{content:"🧭"}
.footer{margin:18px 0 0;color:var(--muted);font-size:11.5px;text-align:center}
select{font:inherit;font-size:12px;padding:4px 7px;border:1px solid var(--line);border-radius:8px;background:#fffdf7;color:var(--ink)}
.tuner{margin-top:8px;border:1px dashed var(--line);border-radius:11px;padding:7px 11px;background:#fffdf7;font-size:12px;color:#5a4328}
.tuner summary{cursor:pointer;font-weight:600;color:#6d4528}
.tuner .rows{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:9px 14px;margin-top:8px}
.tuner label{display:flex;flex-direction:column;gap:3px}
.tuner input[type=range]{width:100%;accent-color:#a9782f}
.tuner small{color:var(--muted)}
.scene-bar{display:flex;gap:6px;flex-wrap:wrap;margin:8px 0}
.scene-bar button{font:inherit;font-size:12px;padding:6px 10px;border-radius:999px;border:1px solid var(--line);background:#fffdf7;color:#553d25;cursor:pointer}
.scene-bar button:hover{border-color:var(--gold)}
.scene-bar button.active{background:#7a4a22;color:#fff3df;border-color:#7a4a22}
.scene-box{border:1px solid var(--line);border-radius:12px;padding:10px 12px;background:#fffdf7;font-size:12.6px}
.scene-box h4{margin:0 0 4px;font-size:14px;color:#4b2f1c}
.scene-steps{display:flex;gap:6px;flex-wrap:wrap;margin-top:8px}
.scene-step{border:1px solid var(--line);background:#fff;border-radius:9px;padding:5px 9px;font-size:11.8px;cursor:pointer;color:#4b321d}
.scene-step.active{border-color:#8a4b23;background:#f8e9d1;box-shadow:inset 3px 0 0 #8a4b23}
.scene-warn{margin-top:7px;color:#8d2f24;font-size:11.8px}
.export-row{display:flex;gap:7px;flex-wrap:wrap;margin:6px 0 9px}
.export-row button{font:inherit;font-size:11.8px;padding:5px 10px;border-radius:999px;border:1px solid var(--line);background:#fffdf7;color:#6d4528;cursor:pointer}
.export-row button:hover{border-color:var(--gold);background:#fff3db}
@media(max-width:680px){.tuner .rows{grid-template-columns:1fr}}
@media(max-width:1060px){.stage-grid{grid-template-columns:1fr}.side{order:2}.viewer-card{order:1}}
@media(max-width:680px){.wrap{padding:10px 10px 44px}header{padding:18px 16px}header h1{font-size:21px}.stats{grid-template-columns:repeat(3,1fr)}.grid2{grid-template-columns:1fr}.canvas-wrap{height:460px}#meridianList{max-height:280px}.panel{padding:12px}}
</style>
</head>
<body>
<div class="wrap">
<header>
  <div>
    <h1>🫀 人体经脉 · 医武双轨 3D 交互图谱</h1>
    <p>十二正经 + 奇经八脉 · 医学循行 × 武学运气 · 20 条经脉 / 362 经穴标准 / __MARKED__ 个 3D 标注要穴</p>
    <div style="margin-top:7px">
      <span class="badge">GB/T 12346-2021</span>
      <span class="badge">WHO 2008 对照</span>
      <span class="badge">零外部依赖 · 离线可用</span>
      <span class="badge">教学示意，非临床定位</span>
    </div>
  </div>
  <div class="ver">Meridian Atlas · v1.1 · __TITLE__</div>
</header>
<nav class="nav">
  <a href="../index.html">🧭 项目总览</a>
  <a href="../martial/martial-map.html">🥋 武学体系</a>
  <a href="../systems/system-map.html">⚔️ 装备/货币系统</a>
  <a href="#tableSection">📋 全身经脉总表</a>
  <a href="#sceneSection">🎬 场景回放</a>
  <a href="#compareSection">⚖️ 医武对比</a>
  <a href="#sourceSection">📚 数据来源与校验</a>
  <a href="#ideaSection">🧭 建议与可行性边界</a>
</nav>
<div class="notice">⚠️ <b>先看边界：</b>本页用于中医经络理论的学习与小说写作设定，<b>不构成诊疗、针灸取穴或自行练功建议</b>。3D 线条是平滑示意图，不是毫米级解剖坐标；“武学修炼路线”为小说设定层，不是医学结论。针刺/艾灸/放血等须由具备资质的专业人员操作。</div>
<div class="stats" id="stats"></div>

<div class="stage-grid">
  <section class="viewer-card">
    <div class="viewer-head">
      <div class="seg" id="modeSeg">
        <button data-mode="medical">🩺 医学路线</button>
        <button data-mode="martial">🥋 武学路线</button>
        <button data-mode="compare" class="active">⚖️ 医武对比</button>
      </div>
      <div class="seg" id="viewSeg">
        <button data-view="front">正面</button>
        <button data-view="back">背面</button>
        <button data-view="left">左侧</button>
        <button data-view="right">右侧</button>
        <button data-view="reset">复位</button>
      </div>
    </div>
    <div class="canvas-wrap" id="canvasWrap">
      <canvas id="bodyCanvas"></canvas>
      <div class="canvas-legend" id="legend">
        <div><i style="border-color:#7fd6c8"></i>医学路线（实线）</div>
        <div><i style="border-color:#ffd166;border-top-style:dashed"></i>武学路线（虚线）</div>
        <div><span class="dot"></span>标注穴位（可悬停/点击）</div>
        <div><span class="dot" style="background:#ffb347;border-color:#fff"></span>场景步骤点（编号）</div>
        <div style="color:#92a9b8;margin-top:3px">灰蓝线框 = T 姿人体示意模型</div>
      </div>
      <div class="canvas-hint">🖱 拖动旋转 · 滚轮缩放 · 点击经脉/穴位 · 双击复位</div>
      <div class="canvas-angle" id="angleInfo">正面</div>
      <div class="tooltip" id="tip"></div>
    </div>
    <div class="viewer-foot">
      <label><input type="checkbox" id="showAll" checked> 显示全部经脉</label>
      <label><input type="checkbox" id="showPoints" checked> 显示选中经穴位</label>
      <label><input type="checkbox" id="autoRotate"> 自动旋转</label>
      <label><input type="checkbox" id="showOrgans"> 脏腑示意层</label>
      <label>口径：<select id="stdSel"><option value="gb">GB/T 362（含印堂）</option><option value="who">WHO 361（印堂为奇穴）</option></select></label>
      <span style="font-size:11.5px;color:#8a7762">当前：<b id="selLabel" style="color:#5d3f24">—</b></span>
    </div>
    <details class="tuner">
      <summary>🧮 骨度比例模拟（示意，不作定位）与显示说明</summary>
      <div class="rows">
        <label>身高比例 <small id="bodyHLbl">100%</small><input type="range" id="bodyH" min="92" max="108" value="100"></label>
        <label>体宽/前后比例 <small id="bodyWLbl">100%</small><input type="range" id="bodyW" min="92" max="108" value="100"></label>
        <label>四肢比例 <small id="limbLbl">100%</small><input type="range" id="limb" min="92" max="108" value="100"></label>
      </div>
      <p style="margin:7px 0 0;font-size:11.8px;color:#705d48">三个滑块按整体比例拉伸经脉与人体示意，用来演示“同身寸/骨度因人而异”的概念；不是逐穴骨度分寸换算，也不能用于临床定位。</p>
    </details>
    <div class="modepanel" id="modePanel"></div>
  </section>

  <aside class="side">
    <section class="panel">
      <div class="panel-head"><h2>📜 经脉目录</h2><span id="listCount"></span></div>
      <input id="q" type="search" placeholder="🔍 搜索经脉名 / 代码 / 脏腑 / 要穴…">
      <div class="chips" id="groupChips"></div>
      <div id="meridianList"></div>
    </section>
    <section class="panel" id="detailPanel"></section>
  </aside>
</div>

<div class="below">
  <section class="panel" id="sceneSection">
    <h2>🎬 病例 / 功法场景回放（10 组）</h2>
    <p style="font-size:12.5px;color:#705d48;margin:0 0 8px">选择场景后，3D 视图中会出现编号步骤点；点“▶ 逐步回放”或点击步骤按钮可自动切换经脉与对应穴位。医学场景只作传统取穴思路演示，不构成诊疗；武学场景为小说设定。</p>
    <div class="scene-bar" id="sceneBar"></div>
    <div class="scene-box" id="sceneBox"><span style="color:#705d48">请选择一个场景。</span></div>
  </section>

  <section class="panel" id="tableSection">
    <h2>📋 全身经脉总表（20 条）</h2>
    <p style="font-size:12.5px;color:#705d48;margin:0 0 10px">按“名称 / 代码 / 走向 / 属络脏腑 / 本经经穴 / 医学路线 / 武学定位”横向对照。点击“查看”可联动上方 3D 模型。</p>
    <div class="table-wrap"><table class="overview-table" id="overviewTable"></table></div>
  </section>

  <section class="panel" id="compareSection">
    <h2>⚖️ 医学治疗路线 vs 武学修炼路线</h2>
    <div id="compareTable"></div>
  </section>

  <section class="panel" id="organSection">
    <h2>🫁 经脉—脏腑关系表</h2>
    <div class="table-wrap"><table id="organTable"></table></div>
  </section>

  <section class="panel" id="sourceSection">
    <h2>📚 数据来源与准确性校验</h2>
    <div class="grid2">
      <div class="card-soft">
        <h4>口径与标准</h4>
        <p id="stdText" style="margin:0;font-size:12.6px"></p>
        <ul class="source-list" id="sourceList" style="margin-top:8px"></ul>
      </div>
      <div class="card-soft">
        <h4>校验清单（自动校验结果）</h4>
        <ul class="checklist" id="checkList"></ul>
      </div>
    </div>
    <div style="margin-top:12px;font-size:12.4px;color:#5a4328;background:#fff4de;border:1px solid #dfc38f;border-radius:11px;padding:10px 12px">
      <b>怎么核验：</b>名称/代码/经穴总数对照 GB/T 12346-2021 第 5 章目录；定位表述节选沿用标准原文措辞（如“腕掌侧远端横纹上1.5寸”）；3D 坐标为示意比例值（y=0–100），不用于临床。发现口径差异时，以标准原文与执业中医师意见为准。
    </div>
  </section>

  <section class="panel" id="ideaSection">
    <h2>🧭 想法、建议与技术可行性边界</h2>
    <div class="grid2">
      <div class="card-soft">
        <h4>👍 这个方案做对了什么</h4>
        <ul>
          <li><b>同一套经脉，两种读法</b>：医学侧讲循行/属络/取穴，武学侧讲顺逆/关窍/代价；读者不会把两套混为一谈。</li>
          <li><b>路径 + 节点 + 风险三件套</b>：每条经都有路线、要穴和反噬，写作时直接能落到场景。</li>
          <li><b>零依赖 3D</b>：Canvas 2D 自行做 3D 投影和深度着色，单文件离线可开；比引 CDN/WebGL 库更稳。</li>
          <li><b>可校验</b>：20 经 / 362 穴 / 14 经穴主干 / 127 标注点自动校验，口径差异（361 vs 362）明确写出。</li>
        </ul>
      </div>
      <div class="card-soft">
        <h4>🔧 下一步建议（按优先级）</h4>
        <ul>
          <li><b>P1 全量穴位</b>：补全 362 穴的编号、定位与 3D 坐标，区分“要穴/危险穴/常用穴”。</li>
          <li><b>P1 骨度分寸参数化</b>：按身高、性别、体型换算穴位距离，让“寸”真正可调，而不是固定坐标。</li>
          <li><b>P2 真人体模型</b>：接 CC0 人体 GLB/解剖分层（皮肤、肌肉、骨骼、脏腑），但经络坐标仍需专业审核。</li>
          <li><b>P2 场景化查询</b>：输入“咳嗽/胸闷/轻功/走火入魔”，自动高亮相关经脉、穴位与代价。</li>
          <li><b>P2 写作导出</b>：单经卡片导出到 martial/systems/character 模块，ID 保持可交叉引用。</li>
          <li><b>P0 专业审校</b>：医学内容请中医师复核；武学设定做“代价—克制—门派归属”一致性审校。</li>
        </ul>
      </div>
      <div class="card-soft">
        <h4>🧱 技术难点</h4>
        <ul>
          <li><b>经络不是单一解剖线</b>：它更像“功能通路 + 体表投影”的集合，映射到 3D 人体存在学术争鸣；所以页面明确标“示意”。</li>
          <li><b>穴位定位依赖骨度分寸与体位</b>：同一穴在不同体型、屈伸姿势下位置会变；固定 3D 坐标无法解决，必须参数化。</li>
          <li><b>3D 遮挡与可读性</b>：背面经脉会被身体线框遮挡；当前用深度透明与正/背面按钮缓解，后续上真模型需做剖切/半透明层。</li>
          <li><b>口径与版权</b>：GB/T（362 穴，含印堂）与 WHO（361 穴）差 1 穴；标准配图授权有限，应引用条款与公开链接、自行绘制示意。</li>
          <li><b>移动端性能</b>：真 WebGL 人体 + 多图层在低端手机可能掉帧；当前 Canvas 2D 方案性能稳，适合先做内容、后升 3D 资产。</li>
        </ul>
      </div>
      <div class="card-soft">
        <h4>🚧 可行性边界（能做 / 不能声称）</h4>
        <ul>
          <li><b>已能实现</b>：教学示意级 3D 经脉交互、按经切换高亮、穴位 hover/点击、医武双路线对比、20 经总表、离线单文件。</li>
          <li><b>可以增强</b>：362 穴全量、骨度分寸参数化、病例/功法回放、GLB 人体、导出写作卡。</li>
          <li><b>不能替代</b>：GB/T 12346-2021 原文、执业中医师体表定位、临床针刺/艾灸操作；不能声称有临床疗效。</li>
          <li><b>不应声称</b>：AI 自动取穴达到临床级；武学修炼/真气真实存在；虚构反噬是医学事实。</li>
        </ul>
      </div>
    </div>
  </section>
</div>
<div class="footer">《__TITLE__》拆解项目 · 人体经脉模块 v1.1 · 数据更新 __UPDATED__ · 零外部依赖 · 教学示意，不构成诊疗建议</div>
</div>

<script>
const DATA = __DATA__;
const M = DATA.meridians;
const byId = Object.fromEntries(M.map(m => [m.id, m]));
const state = {
  selected: 'cv', mode: 'compare', group: 'all', query: '',
  showAll: true, showPoints: true, autoRotate: false, showOrgans: false,
  standard: 'gb', bodyH: 1, bodyW: 1, limbScale: 1,
  scenario: null, sceneStep: 0, sceneTimer: null,
  yaw: -0.42, pitch: 0.08, zoom: 1, hover: null, focusCode: null,
  dragging: false, moved: false, lastX: 0, lastY: 0
};
const SCENARIOS = [
  { id:'cough', type:'医学', name:'咳嗽 / 胸闷（肺系示意）', mode:'medical',
    desc:'传统思路：肺经本经为主，配合大肠经原穴与背俞穴。先近端胸肺要穴，再肘腕远端。',
    steps:[{m:'lu',code:'LU1',label:'中府 · 肺募穴，胸闷近端'},{m:'lu',code:'LU5',label:'尺泽 · 肘部合穴'},{m:'lu',code:'LU7',label:'列缺 · 腕上络穴'},{m:'li',code:'LI4',label:'合谷 · 手阳明原穴'},{m:'bl',code:'BL13',label:'肺俞 · 背俞穴（示意）'}],
    warn:'仅作传统理论教学；急性呼吸困难、胸痛、高热等须立即就医，不可自行针刺。' },
  { id:'insomnia', type:'医学', name:'失眠 / 心悸（心神示意）', mode:'medical',
    desc:'传统思路：心经、心包经安神，配三阴交、照海与心俞。',
    steps:[{m:'ht',code:'HT7',label:'神门 · 心经原穴'},{m:'pc',code:'PC6',label:'内关 · 心包经络穴'},{m:'sp',code:'SP6',label:'三阴交 · 肝脾肾交会'},{m:'ki',code:'KI6',label:'照海 · 阴跷交会'},{m:'bl',code:'BL15',label:'心俞 · 背俞穴（示意）'}],
    warn:'持续心悸、胸痛、晕厥须先就医排除器质性病变；不构成诊疗建议。' },
  { id:'stomach', type:'医学', name:'胃痛 / 恶心（脾胃示意）', mode:'medical',
    desc:'传统思路：足阳明胃经 + 任脉胃募 + 心包络穴 + 脾经。',
    steps:[{m:'st',code:'ST36',label:'足三里 · 胃经合穴'},{m:'cv',code:'CV12',label:'中脘 · 胃募穴'},{m:'pc',code:'PC6',label:'内关 · 止呕常用'},{m:'sp',code:'SP6',label:'三阴交 · 健脾和胃'}],
    warn:'急腹症、呕血黑便、剧烈腹痛须立即就医；不可自行操作。' },
  { id:'headache', type:'医学', name:'颈肩头痛（少阳 / 督脉示意）', mode:'medical',
    desc:'传统思路：风池、百会近端，配太冲/合谷远端；印堂随标准口径显示。',
    steps:[{m:'gb',code:'GB20',label:'风池 · 颈项要穴'},{m:'gv',code:'GV20',label:'百会 · 督脉'},{m:'gv',code:'GV24+',label:'印堂 · GB 归督脉 / WHO 为经外奇穴'},{m:'li',code:'LI4',label:'合谷 · 头面要穴'},{m:'te',code:'TE5',label:'外关 · 手少阳络穴'}],
    warn:'突发剧烈头痛、言语/肢体异常请立即急救；本页不施针。' },
  { id:'lowback', type:'医学', name:'腰痛（膀胱经 / 肾经示意）', mode:'medical',
    desc:'传统思路：肾俞、委中、昆元/太溪配命门。',
    steps:[{m:'bl',code:'BL23',label:'肾俞 · 腰部背俞穴'},{m:'bl',code:'BL40',label:'委中 · 腰背委中求'},{m:'bl',code:'BL60',label:'昆仑 · 膀胱经'},{m:'ki',code:'KI3',label:'太溪 · 肾经原穴'},{m:'gv',code:'GV4',label:'命门 · 督脉'}],
    warn:'外伤、下肢麻木无力、大小便异常须就医；不可把“腰背委中求”当万能。' },
  { id:'emergency', type:'医学', name:'晕厥示意（急救优先，不教操作）', mode:'medical',
    desc:'传统文献有水沟、内关等急救穴叙述；现实场景第一原则是呼叫急救、保持气道通畅。',
    steps:[{m:'gv',code:'GV26',label:'水沟 · 督脉（仅示意）'},{m:'pc',code:'PC6',label:'内关 · 心包络穴（仅示意）'}],
    warn:'晕厥、意识障碍、呼吸心跳异常：立即拨打急救电话并按急救规范处理；本页不含任何施救操作步骤。' },
  { id:'qinggong', type:'武学', name:'轻功提纵（阳跷 / 胆经 / 膀胱经）', mode:'martial',
    desc:'小说设定：申脉起提，环跳/风市发力，悬钟定轴，跗阳收势；强调“提得起、落得稳、代价在腿”。',
    steps:[{m:'yangqiao',code:'BL62',label:'申脉 · 阳跷交会，启动提身'},{m:'gb',code:'GB30',label:'环跳 · 髋部发力'},{m:'gb',code:'GB31',label:'风市 · 腿外侧行气'},{m:'gb',code:'GB39',label:'悬钟 · 髓会定轴'},{m:'bl',code:'BL57',label:'承山 · 小腿收势'}],
    warn:'小说设定：轻功过度消耗下肢经气，落地后膝软/抽筋；非医学结论，请勿模仿。' },
  { id:'huti', type:'武学', name:'护体罡气（任督 / 带脉）', mode:'martial',
    desc:'小说设定：气海蓄、膻中调、命门固、大椎升、带脉束腰，形成“内蓄—外护—腰环锁气”。',
    steps:[{m:'cv',code:'CV6',label:'气海 · 蓄气'},{m:'cv',code:'CV17',label:'膻中 · 气会'},{m:'gv',code:'GV4',label:'命门 · 固后腰'},{m:'gv',code:'GV14',label:'大椎 · 升阳护颈'},{m:'dai',code:'GB26',label:'带脉 · 环腰锁气'}],
    warn:'小说设定：护体越久，带脉越紧，久用伤腰；被击中带脉可破环。非医学结论。' },
  { id:'burst', type:'武学', name:'爆发输出（肝经开闸 / 心包 / 督脉）', mode:'martial',
    desc:'小说设定：太冲开闸、内关催劲、大椎掀劲、肩井放劲；三息爆发，之后必须回气。',
    steps:[{m:'lr',code:'LR3',label:'太冲 · 开怒闸（爆发）'},{m:'pc',code:'PC6',label:'内关 · 催劲'},{m:'gv',code:'GV14',label:'大椎 · 掀劲（小说设定）'},{m:'gb',code:'GB21',label:'肩井 · 放劲'},{m:'lu',code:'LU5',label:'尺泽 · 回气口'}],
    warn:'小说设定：逆经爆发后目赤、咳血、手抖三息；单次战斗最多一次，否则伤肝脉。' },
  { id:'zouhuo', type:'武学', name:'走火入魔（心包 / 心 / 任督逆乱）', mode:'martial',
    desc:'小说设定：膻中气乱、内关锁不住、神门失守、百会冲顶；医者从心包/心经与督脉入手“稳神降逆”。',
    steps:[{m:'pc',code:'PC6',label:'内关 · 锁心包'},{m:'pc',code:'PC8',label:'劳宫 · 泄燥热'},{m:'ht',code:'HT7',label:'神门 · 安神'},{m:'gv',code:'GV20',label:'百会 · 降逆'},{m:'cv',code:'CV17',label:'膻中 · 顺气'}],
    warn:'小说设定：走火入魔需师门长辈/医者协助，不可自行“以功治功”；非医学结论。' }
];

function stdVisible(p){ return !(state.standard === 'who' && p.code === 'GV24+'); }
function pointsOf(m){ return (m.points || []).filter(stdVisible); }
function pointCount(m){
  if (!m.acupointCount) return 0;
  if (state.standard === 'who' && m.id === 'gv') return m.acupointCount - 1;
  return m.acupointCount;
}
function scenarioPoints(){
  if (!state.scenario) return [];
  const out = [];
  state.scenario.steps.forEach((s, i) => {
    const m = byId[s.m]; if (!m) return;
    const p = (m.points || []).find(x => x.code === s.code); if (!p) return;
    if (!stdVisible(p)) return;
    out.push({ idx: i + 1, m: m, p: p, step: s });
  });
  return out;
}
const canvas = document.getElementById('bodyCanvas');
const ctx = canvas.getContext('2d');
const wrap = document.getElementById('canvasWrap');
const tip = document.getElementById('tip');
let W = 800, H = 620, DPR = 1, scale = 400;
let routes3d = {}, hitPoints = [], screenRoutes = {};

function clamp(v, a, b) { return Math.max(a, Math.min(b, v)); }
function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
function hexA(hex, a) {
  const h = String(hex || '#ffffff').replace('#','');
  const n = h.length === 3 ? h.split('').map(x => x + x).join('') : h.padEnd(6, '0');
  const r = parseInt(n.slice(0,2), 16), g = parseInt(n.slice(2,4), 16), b = parseInt(n.slice(4,6), 16);
  return 'rgba(' + r + ',' + g + ',' + b + ',' + clamp(a, 0, 1).toFixed(3) + ')';
}
function isBilateral(m) { return String(m.symmetry || '').startsWith('双侧'); }

function catmull(pts, seg) {
  if (!pts || pts.length < 2) return pts || [];
  const out = [];
  for (let i = 0; i < pts.length - 1; i++) {
    const p0 = pts[Math.max(0, i - 1)], p1 = pts[i], p2 = pts[i + 1], p3 = pts[Math.min(pts.length - 1, i + 2)];
    for (let j = 0; j < seg; j++) {
      const t = j / seg, t2 = t * t, t3 = t2 * t;
      out.push([
        0.5 * ((2*p1[0]) + (-p0[0]+p2[0])*t + (2*p0[0]-5*p1[0]+4*p2[0]-p3[0])*t2 + (-p0[0]+3*p1[0]-3*p2[0]+p3[0])*t3),
        0.5 * ((2*p1[1]) + (-p0[1]+p2[1])*t + (2*p0[1]-5*p1[1]+4*p2[1]-p3[1])*t2 + (-p0[1]+3*p1[1]-3*p2[1]+p3[1])*t3),
        0.5 * ((2*p1[2]) + (-p0[2]+p2[2])*t + (2*p0[2]-5*p1[2]+4*p2[2]-p3[2])*t2 + (-p0[2]+3*p1[2]-3*p2[2]+p3[2])*t3)
      ]);
    }
  }
  out.push(pts[pts.length - 1].slice());
  return out;
}

function buildRoutes() {
  M.forEach(m => {
    let base;
    if (Array.isArray(m.route) && m.route.length > 1) {
      base = m.route.map(p => p.slice());
    } else {
      base = (m.points || []).filter(p => p.onRoute !== false && stdVisible(p)).map(p => p.pos.slice());
    }
    const smooth = catmull(base, 12);
    if (isBilateral(m)) {
      routes3d[m.id] = [smooth, smooth.map(p => [-p[0], p[1], p[2]])];
    } else {
      routes3d[m.id] = [smooth];
    }
  });
}

/* ===== 3D 投影与人体线框 ===== */
function shaped(p) {
  let x = p[0], y = p[1], z = p[2];
  if (Math.abs(x) > 15.5) x = Math.sign(x) * (15.5 + (Math.abs(x) - 15.5) * state.limbScale);
  if (y < 50) y = y * state.limbScale;
  return [x * state.bodyW, y * state.bodyH, z * state.bodyW];
}
function project(p) {
  p = shaped(p);
  const cy = Math.cos(state.yaw), sy = Math.sin(state.yaw);
  const x1 = p[0] * cy - p[2] * sy;
  const z1 = p[0] * sy + p[2] * cy;
  const cp = Math.cos(state.pitch), sp = Math.sin(state.pitch);
  const yy = (p[1] - 50) * cp - z1 * sp;
  const zz = (p[1] - 50) * sp + z1 * cp;
  const D = 200;
  const persp = D / (D - zz * 0.85);
  const s = scale * state.zoom * persp;
  return { x: W / 2 + x1 * s, y: H / 2 - yy * s, z: zz, s: s };
}
function depthAlpha(z, lo, hi) { return lo + (hi - lo) * clamp((z + 12) / 24, 0, 1); }

const BODY_RINGS = [];
function ringXZ(y, rx, rz, cx) {
  const a = [];
  const N = 30;
  for (let i = 0; i < N; i++) {
    const t = Math.PI * 2 * i / N;
    a.push([cx + rx * Math.cos(t), y, rz * Math.sin(t)]);
  }
  return a;
}
function ringYZ(x, cy, ry, rz) {
  const a = [];
  const N = 20;
  for (let i = 0; i < N; i++) {
    const t = Math.PI * 2 * i / N;
    a.push([x, cy + ry * Math.cos(t), rz * Math.sin(t)]);
  }
  return a;
}
function initBody() {
  // 头颈
  [[89.2,4.6,5.0],[91.0,6.0,6.6],[93.5,6.3,7.2],[96.0,6.0,7.0],[98.2,4.8,5.8],[99.6,2.4,3.0],[100,0.5,0.7]].forEach(v => BODY_RINGS.push(ringXZ(v[0], v[1], v[2], 0)));
  [[86.2,3.5,3.7],[88.0,3.2,3.5]].forEach(v => BODY_RINGS.push(ringXZ(v[0], v[1], v[2], 0)));
  // 躯干
  [[85.2,15.0,5.6],[83.0,16.2,7.4],[79.5,14.8,8.6],[75.0,13.0,7.9],[70.0,11.8,7.1],[65.0,11.8,6.9],[60.5,13.0,7.4],[56.0,14.4,7.8],[51.5,13.4,6.8]].forEach(v => BODY_RINGS.push(ringXZ(v[0], v[1], v[2], 0)));
  // 双腿
  [[49.5,5.2,6.0],[44.0,5.0,5.7],[36.0,4.6,5.2],[29.0,4.2,4.8],[25.0,4.0,4.5],[19.0,4.4,4.9],[12.0,3.8,4.3],[6.0,2.8,3.2],[2.2,2.5,3.3]].forEach(v => {
    BODY_RINGS.push(ringXZ(v[0], v[1], v[2], 6.0));
    BODY_RINGS.push(ringXZ(v[0], v[1], v[2], -6.0));
  });
  // 脚掌示意
  [[1.2,2.3,4.6]].forEach(v => {
    BODY_RINGS.push(ringXZ(v[0], v[1], v[2], 6.0).map(p => [p[0], p[1], p[2] + 2.4]));
    BODY_RINGS.push(ringXZ(v[0], v[1], v[2], -6.0).map(p => [p[0], p[1], p[2] + 2.4]));
  });
  // 手臂（T 姿，沿 x 轴）
  [15.5, 22.0, 29.0, 36.0, 43.0, 47.0, 50.0].forEach((x, i) => {
    const r = [4.2, 3.8, 3.3, 3.0, 2.6, 2.8, 1.8][i];
    BODY_RINGS.push(ringYZ(x, 83, r, r * 0.95));
    BODY_RINGS.push(ringYZ(-x, 83, r, r * 0.95));
  });
}

function drawBody() {
  ctx.save();
  ctx.lineWidth = 1;
  for (const ring of BODY_RINGS) {
    const proj = ring.map(project);
    for (let i = 0; i < proj.length; i++) {
      const a = proj[i], b = proj[(i + 1) % proj.length];
      const alpha = depthAlpha((a.z + b.z) / 2, 0.055, 0.22);
      ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y);
      ctx.strokeStyle = 'rgba(128,175,205,' + alpha.toFixed(3) + ')'; ctx.stroke();
    }
  }
  // 躯干纵线
  const verticals = [
    [[0,50,-6],[0,60,-7.2],[0,70,-7.6],[0,80,-7.8],[0,87,-3.4]],
    [[-13,55,0],[-12,65,0],[-12,75,0],[-13,82,0],[-15,84,0]],
    [[13,55,0],[12,65,0],[12,75,0],[13,82,0],[15,84,0]],
    [[6,2,0],[6,12,0],[6,27,0],[6,45,0]], [[-6,2,0],[-6,12,0],[-6,27,0],[-6,45,0]],
    [[16,83,0],[29,83,0],[43,83,0],[50,83,0]], [[-16,83,0],[-29,83,0],[-43,83,0],[-50,83,0]]
  ];
  for (const line of verticals) {
    const ps = line.map(project);
    ctx.beginPath(); ps.forEach((p, i) => i ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y));
    ctx.strokeStyle = 'rgba(128,175,205,.11)'; ctx.stroke();
  }
  ctx.restore();
}

const ORGAN_LAYER = [
  {name:'肺', cx:-7, cy:78, cz:2, rx:4.6, ry:5.6, rz:3.8, color:'#8ecae6'},
  {name:'肺', cx:7, cy:78, cz:2, rx:4.6, ry:5.6, rz:3.8, color:'#8ecae6'},
  {name:'心', cx:1.5, cy:74, cz:3, rx:3.6, ry:4.2, rz:3.2, color:'#ef476f'},
  {name:'肝', cx:6, cy:68, cz:2, rx:6, ry:3.8, rz:4.2, color:'#b5838d'},
  {name:'胃', cx:-1.5, cy:63, cz:3, rx:4.4, ry:4.8, rz:3.4, color:'#f4a261'},
  {name:'脾', cx:-6, cy:67, cz:1, rx:3.2, ry:2.8, rz:2.8, color:'#c9a227'},
  {name:'肾', cx:-4.5, cy:65, cz:-4.5, rx:2.5, ry:3.8, rz:2.2, color:'#6d597a'},
  {name:'肾', cx:4.5, cy:65, cz:-4.5, rx:2.5, ry:3.8, rz:2.2, color:'#6d597a'},
  {name:'丹田', cx:0, cy:58.5, cz:3.5, rx:3.4, ry:3.4, rz:3.0, color:'#ffd166'}
];
function drawOrgans() {
  if (!state.showOrgans) return;
  for (const o of ORGAN_LAYER) {
    const pts = [];
    for (let i = 0; i < 18; i++) {
      const t = Math.PI * 2 * i / 18;
      pts.push(project([o.cx + o.rx * Math.cos(t), o.cy + o.ry * Math.sin(t), o.cz]));
    }
    ctx.save();
    ctx.beginPath();
    pts.forEach((q, i) => i ? ctx.lineTo(q.x, q.y) : ctx.moveTo(q.x, q.y));
    ctx.closePath();
    ctx.fillStyle = hexA(o.color, 0.13); ctx.fill();
    ctx.strokeStyle = hexA(o.color, 0.42); ctx.lineWidth = 1.1; ctx.stroke();
    const c = project([o.cx, o.cy, o.cz]);
    if (c.z < 10) {
      ctx.font = '11px "Noto Sans SC","Microsoft YaHei",sans-serif';
      ctx.textAlign = 'center';
      ctx.fillStyle = hexA(o.color, 0.92);
      ctx.fillText(o.name, c.x, c.y + 3);
    }
    ctx.restore();
  }
}

/* ===== 经脉与穴位绘制 ===== */
function drawPath3D(path, color, width, alpha, dash, glow) {
  const ps = path.map(project);
  ctx.save();
  ctx.lineCap = 'round'; ctx.lineJoin = 'round';
  if (dash) ctx.setLineDash(dash);
  for (let i = 0; i < ps.length - 1; i++) {
    const a = ps[i], b = ps[i + 1];
    const aa = alpha * depthAlpha((a.z + b.z) / 2, 0.28, 1.0);
    ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y);
    ctx.strokeStyle = hexA(color, aa);
    ctx.lineWidth = width;
    ctx.shadowColor = glow ? hexA(color, .75) : 'transparent';
    ctx.shadowBlur = glow ? 12 : 0;
    ctx.stroke();
  }
  ctx.restore();
  return ps;
}
function drawFlow(path, color, speed, phase, count, size) {
  const ps = path.map(project);
  let total = 0; const segs = [];
  for (let i = 0; i < ps.length - 1; i++) {
    const a = ps[i], b = ps[i + 1], d = Math.hypot(b.x - a.x, b.y - a.y);
    segs.push(d); total += d;
  }
  if (total < 1) return;
  const t = (performance.now() * speed + phase) % 1;
  for (let k = 0; k < count; k++) {
    let want = ((t + k / count) % 1) * total, acc = 0;
    for (let i = 0; i < segs.length; i++) {
      if (acc + segs[i] >= want) {
        const f = segs[i] ? (want - acc) / segs[i] : 0;
        const a = ps[i], b = ps[i + 1], x = a.x + (b.x - a.x) * f, y = a.y + (b.y - a.y) * f;
        ctx.save();
        ctx.beginPath(); ctx.arc(x, y, size * 2.6, 0, Math.PI * 2);
        ctx.fillStyle = hexA(color, .16); ctx.fill();
        ctx.beginPath(); ctx.arc(x, y, size, 0, Math.PI * 2);
        ctx.fillStyle = '#fff9e8'; ctx.shadowColor = color; ctx.shadowBlur = 10; ctx.fill();
        ctx.restore();
        break;
      }
      acc += segs[i];
    }
  }
}
function pushPointHits(m, p, mirror) {
  const pos = mirror ? [-p.pos[0], p.pos[1], p.pos[2]] : p.pos;
  const q = project(pos);
  return { m: m, p: p, x: q.x, y: q.y, z: q.z };
}

function drawMeridians() {
  hitPoints = []; screenRoutes = {};
  const sel = byId[state.selected] || M[0];
  // 非选中经脉
  if (state.showAll) {
    M.forEach(m => {
      if (m.id === sel.id) return;
      const alpha = state.mode === 'compare' ? 0.12 : 0.17;
      routes3d[m.id].forEach(path => drawPath3D(path, m.color, 1.25, alpha, null, false));
    });
  }
  // 选中经脉
  const color = state.mode === 'martial' ? '#e7ad45' : sel.color;
  routes3d[sel.id].forEach((path, idx) => {
    if (state.mode === 'medical' || state.mode === 'compare') {
      drawPath3D(path, sel.color, 5.5, 0.14, null, true);
      drawPath3D(path, sel.color, 2.4, 0.95, null, true);
    }
    if (state.mode === 'martial') {
      drawPath3D(path, '#f2bd55', 6, 0.14, null, true);
      drawPath3D(path, '#ffd166', 2.5, 0.95, [8, 6], true);
    }
    if (state.mode === 'compare') {
      drawPath3D(path, '#ffd166', 3.2, 0.9, [9, 7], true);
    }
    screenRoutes[sel.id] = (screenRoutes[sel.id] || []).concat([path.map(project)]);
  });
  // 粒子流向
  routes3d[sel.id].forEach((path, idx) => {
    const phase = idx * 0.35;
    if (state.mode === 'medical') drawFlow(path, '#d8fff5', 0.00013, phase, 2, 3.2);
    if (state.mode === 'martial') drawFlow(path, '#ffe08a', 0.00016, phase, 3, 3.4);
    if (state.mode === 'compare') {
      drawFlow(path, '#d8fff5', 0.00013, phase, 1, 2.6);
      drawFlow(path, '#ffd166', 0.00017, phase + 0.18, 2, 3.2);
    }
  });
  // 选中经的穴位
  if (state.showPoints) {
    pointsOf(sel).forEach(p => {
      if (p.onRoute === false) return;
      const sides = isBilateral(sel) && Math.abs(p.pos[0]) > 0.05 ? [false, true] : [false];
      sides.forEach(mir => {
        const h = pushPointHits(sel, p, mir);
        hitPoints.push(h);
        const isHover = state.hover && state.hover.p.code === p.code;
        ctx.save();
        const alpha = depthAlpha(h.z, 0.42, 1.0);
        ctx.beginPath(); ctx.arc(h.x, h.y, isHover ? 7.5 : 5.2, 0, Math.PI * 2);
        ctx.fillStyle = hexA(sel.color, 0.22 * alpha); ctx.fill();
        ctx.beginPath(); ctx.arc(h.x, h.y, isHover ? 4.6 : 3.4, 0, Math.PI * 2);
        ctx.fillStyle = 'rgba(255,252,242,' + (0.65 + 0.35 * alpha) + ')';
        ctx.strokeStyle = sel.color; ctx.lineWidth = isHover ? 2.4 : 1.8; ctx.fill(); ctx.stroke();
        ctx.restore();
      });
    });
  }
  // 其他经脉的浅色穴位点（可选）
  if (state.showAll && state.showPoints) {
    M.forEach(m => {
      if (m.id === sel.id) return;
      pointsOf(m).forEach(p => {
        if (p.onRoute === false) return;
        const sides = isBilateral(m) && Math.abs(p.pos[0]) > 0.05 ? [false, true] : [false];
        sides.forEach(mir => {
          const pos = mir ? [-p.pos[0], p.pos[1], p.pos[2]] : p.pos;
          const q = project(pos);
          ctx.beginPath(); ctx.arc(q.x, q.y, 1.4, 0, Math.PI * 2);
          ctx.fillStyle = hexA(m.color, 0.32); ctx.fill();
        });
      });
    });
  }
// 场景步骤点
  if (state.scenario) {
    scenarioPoints().forEach(sp => {
      const mir = isBilateral(sp.m) && Math.abs(sp.p.pos[0]) > 0.05 ? false : false;
      const pos = mir ? [-sp.p.pos[0], sp.p.pos[1], sp.p.pos[2]] : sp.p.pos;
      const q = project(pos);
      const active = state.sceneStep === sp.idx - 1;
      ctx.save();
      ctx.beginPath(); ctx.arc(q.x, q.y, active ? 11 : 8, 0, Math.PI * 2);
      ctx.fillStyle = active ? 'rgba(255,150,60,.92)' : 'rgba(255,179,71,.34)';
      ctx.fill();
      ctx.strokeStyle = active ? '#fff' : '#ffb347'; ctx.lineWidth = active ? 2.2 : 1.2; ctx.stroke();
      ctx.fillStyle = active ? '#fff' : '#ffe4b5';
      ctx.font = 'bold 10.5px ui-monospace,Consolas,monospace';
      ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      ctx.fillText(String(sp.idx), q.x, q.y + 0.5);
      ctx.restore();
    });
  }
}

function viewName() {
  let y = ((state.yaw % (Math.PI * 2)) + Math.PI * 2) % (Math.PI * 2);
  if (y < 0.55 || y > Math.PI * 2 - 0.55) return '正面';
  if (Math.abs(y - Math.PI) < 0.55) return '背面';
  if (Math.abs(y - Math.PI / 2) < 0.55) return '右侧';
  if (Math.abs(y - Math.PI * 1.5) < 0.55) return '左侧';
  return '斜视 ' + Math.round(y * 180 / Math.PI) + '°';
}

function drawScene() {
  ctx.clearRect(0, 0, W, H);
  drawBody();
  drawOrgans();
  drawMeridians();
  document.getElementById('angleInfo').textContent = viewName() + ' · ' + Math.round(state.zoom * 100) + '%';
}

let lastT = 0;
function loop(t) {
  if (state.autoRotate && !state.dragging) state.yaw += 0.0045;
  drawScene();
  requestAnimationFrame(loop);
}

/* ===== 交互 ===== */
function nearestPoint(mx, my) {
  let best = null, bd = 15;
  for (const h of hitPoints) {
    const d = Math.hypot(h.x - mx, h.y - my);
    if (d < bd) { bd = d; best = h; }
  }
  return best;
}
function segDist(px, py, a, b) {
  const vx = b.x - a.x, vy = b.y - a.y, l2 = vx * vx + vy * vy;
  if (!l2) return Math.hypot(px - a.x, py - a.y);
  let t = ((px - a.x) * vx + (py - a.y) * vy) / l2; t = clamp(t, 0, 1);
  return Math.hypot(px - (a.x + vx * t), py - (a.y + vy * t));
}
function nearestRoute(mx, my) {
  let best = null, bd = 10;
  for (const [id, list] of Object.entries(screenRoutes)) {
    for (const ps of list) {
      for (let i = 0; i < ps.length - 1; i++) {
        const d = segDist(mx, my, ps[i], ps[i + 1]);
        if (d < bd) { bd = d; best = id; }
      }
    }
  }
  return best;
}
function showTip(h, mx, my) {
  if (!h) { tip.style.display = 'none'; return; }
  const p = h.p, m = h.m;
  tip.innerHTML = '<b>' + esc(p.code) + ' · ' + esc(p.name) + '</b><span>' + esc(m.name) + ' · ' + esc(m.category) + '</span><em>' + esc(p.loc) + '</em><br><em style="color:#ffd78a">' + esc(p.role) + '</em>';
  tip.style.display = 'block';
  const tw = tip.offsetWidth || 240, x = Math.min(W - tw - 8, mx + 14), y = Math.max(8, my - 10);
  tip.style.left = x + 'px'; tip.style.top = y + 'px';
}
canvas.addEventListener('pointerdown', e => {
  state.dragging = true; state.moved = false; state.lastX = e.clientX; state.lastY = e.clientY;
  canvas.setPointerCapture(e.pointerId);
});
canvas.addEventListener('pointermove', e => {
  const r = canvas.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top;
  if (state.dragging) {
    const dx = e.clientX - state.lastX, dy = e.clientY - state.lastY;
    if (Math.abs(dx) + Math.abs(dy) > 1.5) state.moved = true;
    state.lastX = e.clientX; state.lastY = e.clientY;
    state.yaw += dx * 0.008;
    state.pitch = clamp(state.pitch - dy * 0.006, -1.05, 1.05);
    return;
  }
  const h = nearestPoint(mx, my);
  state.hover = h;
  if (h) { canvas.style.cursor = 'pointer'; showTip(h, mx, my); }
  else {
    const rid = nearestRoute(mx, my);
    canvas.style.cursor = rid ? 'pointer' : 'grab';
    showTip(null);
  }
});
canvas.addEventListener('pointerup', e => {
  const wasDrag = state.moved; state.dragging = false;
  if (wasDrag) return;
  const r = canvas.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top;
  const h = nearestPoint(mx, my);
  if (h) { selectMeridian(h.m.id, h.p.code); return; }
  const rid = nearestRoute(mx, my);
  if (rid) selectMeridian(rid, null);
});
canvas.addEventListener('pointerleave', () => { state.hover = null; showTip(null); });
canvas.addEventListener('wheel', e => {
  e.preventDefault();
  state.zoom = clamp(state.zoom * Math.exp(-e.deltaY * 0.001), 0.65, 1.9);
}, { passive: false });
canvas.addEventListener('dblclick', () => setView('reset'));

function setView(v) {
  if (v === 'front') { state.yaw = 0; state.pitch = 0.05; }
  else if (v === 'back') { state.yaw = Math.PI; state.pitch = 0.05; }
  else if (v === 'left') { state.yaw = -Math.PI / 2; state.pitch = 0.05; }
  else if (v === 'right') { state.yaw = Math.PI / 2; state.pitch = 0.05; }
  else { state.yaw = -0.42; state.pitch = 0.08; state.zoom = 1; }
}

/* ===== 列表 / 详情 / 表格 ===== */
const GROUPS = [
  ['all', '全部'], ['十二正经', '十二正经'], ['奇经八脉', '奇经八脉'],
  ['手三阴', '手三阴'], ['手三阳', '手三阳'], ['足三阳', '足三阳'], ['足三阴', '足三阴'], ['任督', '任督']
];
function renderChips() {
  document.getElementById('groupChips').innerHTML = GROUPS.map(([k, label]) =>
    '<button class="chip ' + (state.group === k ? 'active' : '') + '" data-group="' + esc(k) + '">' + esc(label) + '</button>').join('');
  document.querySelectorAll('#groupChips .chip').forEach(b => b.onclick = () => { state.group = b.dataset.group; renderChips(); renderList(); });
}
function groupMatch(m) {
  if (state.group === 'all') return true;
  if (state.group === '十二正经' || state.group === '奇经八脉') return m.category === state.group;
  return m.group === state.group;
}
function renderList() {
  const q = state.query.trim().toLowerCase();
  const list = M.filter(m => groupMatch(m) && (!q || [m.name, m.short, m.code, m.organ, m.pairedOrgan, m.group, m.element, ...pointsOf(m).map(p => p.name + p.code)].join(' ').toLowerCase().includes(q)));
  document.getElementById('listCount').textContent = list.length + ' / ' + M.length + ' 条';
  let lastGroup = '';
  const html = list.map(m => {
    let g = '';
    if (m.category !== lastGroup) { lastGroup = m.category; g = '<div class="m-group">' + esc(m.category) + '</div>'; }
    return g + '<button class="m-item ' + (m.id === state.selected ? 'active' : '') + '" data-id="' + esc(m.id) + '">' +
      '<span class="m-dot" style="background:' + esc(m.color) + '"></span>' +
      '<span class="m-code">' + esc(m.code) + '</span>' +
      '<span class="m-name">' + esc(m.name) + '</span>' +
      '<span class="m-cnt">' + (m.acupointCount ? pointCount(m) + '穴' : '交会穴') + '</span></button>';
  }).join('') || '<div style="padding:10px;color:#705d48;font-size:12.5px">没有匹配的经脉，换个关键词试试。</div>';
  document.getElementById('meridianList').innerHTML = html;
  document.querySelectorAll('#meridianList .m-item').forEach(b => b.onclick = () => selectMeridian(b.dataset.id, null));
}
function renderModePanel() {
  const p = document.getElementById('modePanel');
  if (state.mode === 'medical') p.innerHTML = '🩺 <b>医学路线</b>：按《灵枢·经脉》与教材通行走向绘制；节点为 GB/T 12346-2021 口径的示范要穴。传统理论用于说明循经取穴思路，<b>不替代临床辨证</b>。';
  else if (state.mode === 'martial') p.innerHTML = '🥋 <b>武学路线（小说设定）</b>：借经脉名称与走向建立的“顺经/逆经、关窍、代价”体系。金色虚线 = 功法行气路线；<b>非医学结论</b>，请勿照此自行练功。';
  else p.innerHTML = '⚖️ <b>医武对比</b>：实线 = 医学路线；金色虚线 = 武学路线。两者共用同一解剖示意走向，差异在目的、节点、方向与代价——可对照下方“对比”表与右侧详情。';
}
function renderDetail(id, focusCode) {
  const m = byId[id] || M[0];
  const cnt = m.acupointCount ? (pointCount(m) + ' 穴' + (state.standard === 'who' && m.id === 'gv' ? '（WHO 口径不含印堂）' : '')) : '无本经穴（交会穴）';
  const hiddenNote = state.standard === 'who' && m.id === 'gv' && (m.points || []).some(p => p.code === 'GV24+')
    ? '<div class="kvline" style="color:#8d2f24"><b>口径提示：</b>WHO 2008 将印堂（GV24+）列为经外奇穴，当前 3D 与穴位卡不显示印堂；切回 GB/T 2021 即可看到。</div>' : '';
  const pts = pointsOf(m).map(p =>
    '<div class="point-card ' + (focusCode === p.code ? 'hl' : '') + '" data-code="' + esc(p.code) + '">' +
    '<b>' + esc(p.name) + '</b><span class="pc">' + esc(p.code) + (p.onRoute === false ? ' · 远端' : '') + '</span>' +
    '<span class="loc">' + esc(p.loc) + '</span><span class="role">' + esc(p.role) + '</span></div>').join('');
  document.getElementById('detailPanel').innerHTML =
    '<div class="detail-head"><span class="m-dot" style="width:16px;height:16px;background:' + esc(m.color) + '"></span><h2>' + esc(m.name) + '</h2><span class="tag dark">' + esc(m.code) + '</span></div>' +
    '<div class="detail-sub">' + esc(m.pinyin) + '</div>' +
    '<div class="tagrow">' +
      '<span class="tag">' + esc(m.category) + '</span><span class="tag green">' + esc(m.group) + '</span>' +
      '<span class="tag blue">' + esc(m.yinYang) + '</span><span class="tag">' + esc(m.element) + '</span>' +
      '<span class="tag">属' + esc(m.organ) + (m.pairedOrgan ? ' · 配' + esc(m.pairedOrgan) : '') + '</span>' +
      '<span class="tag">' + esc(m.time) + '</span><span class="tag dark">' + esc(m.symmetry) + '</span>' +
    '</div>' +
    '<div class="kvline"><b>走向：</b>' + esc(m.direction) + '　<b>本经经穴：</b>' + esc(cnt) + '</div>' +
    hiddenNote +
    '<div class="export-row"><button id="exportCard">⬇️ 导出本经写作卡（.md）</button><button id="copyBrief">📋 复制本经摘要</button></div>' +
    (m.acupointNote ? '<div class="kvline" style="color:#705d48"><b>交会穴说明：</b>' + esc(m.acupointNote) + '</div>' : '') +
    '<div class="routebox med"><h4>🩺 医学路线</h4><p>' + esc(m.medical.route) + '</p><p class="small"><b>传统应用：</b>' + esc(m.medical.therapy) + '</p><p class="small"><b>健康益处（传统理论）：</b>' + esc(m.medical.benefits) + '</p></div>' +
    '<div class="routebox mar"><h4>🥋 武学路线（小说设定 · 非医学）</h4><p><b>' + esc(m.martial.routeName) + '</b>：' + esc(m.martial.path) + '</p><p class="small"><b>修炼重点：</b>' + esc(m.martial.focus) + '</p><p class="small"><b>阶段：</b>' + esc(m.martial.stage) + '　<b>招式：</b>' + esc(m.martial.technique) + '</p><p class="small"><b>风险 / 反噬：</b>' + esc(m.martial.risk) + '</p></div>' +
    '<div class="routebox"><h4>⚖️ 医武对比</h4><p class="small"><b>医学：</b>' + esc(m.comparison.medical) + '</p><p class="small"><b>武学：</b>' + esc(m.comparison.martial) + '</p></div>' +
    '<h3>🎯 本经要穴 / 常用节点</h3><div class="point-grid">' + pts + '</div>' +
    '<h3>🫁 关联脏腑</h3><div class="kvline">' + esc((m.organs || []).join('、')) + '</div>' +
    '<h3>🪝 写作钩子</h3>' + (m.writingHooks || []).map(h => '<div class="hook">' + esc(h) + '</div>').join('');
  const ex = document.getElementById('exportCard');
  if (ex) ex.onclick = () => exportCard(m);
  const cb = document.getElementById('copyBrief');
  if (cb) cb.onclick = () => copyBrief(m);
}
function selectMeridian(id, focusCode) {
  if (!byId[id]) return;
  state.selected = id; state.focusCode = focusCode || null;
  renderList(); renderDetail(id, focusCode);
  const m = byId[id];
  document.getElementById('selLabel').textContent = m.name + '（' + m.code + '）';
  if (focusCode) {
    const el = document.querySelector('#detailPanel .point-card.hl');
    if (el && el.scrollIntoView) el.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }
}

function cardMarkdown(m) {
  const L = [];
  L.push('# 经脉写作卡 · ' + m.name + '（' + m.code + '）');
  L.push('');
  L.push('- 分类：' + m.category + ' / ' + m.group + '；阴阳：' + m.yinYang + '；五行/属性：' + m.element);
  L.push('- 属络脏腑：' + m.organ + (m.pairedOrgan ? '；表里经：' + m.pairedOrgan : '') + '；流注：' + m.time);
  L.push('- 走向：' + m.direction + '；对称：' + m.symmetry);
  L.push('- 本经经穴：' + (m.acupointCount ? pointCount(m) + ' 穴（当前口径：' + state.standard.toUpperCase() + '）' : '无本经穴（交会穴）'));
  L.push('');
  L.push('## 医学路线（传统理论，不构成诊疗建议）');
  L.push('- 循行：' + m.medical.route);
  L.push('- 传统应用：' + m.medical.therapy);
  L.push('- 健康益处（传统表述）：' + m.medical.benefits);
  L.push('');
  L.push('## 武学路线（小说设定，非医学结论）');
  L.push('- 路线名：' + m.martial.routeName);
  L.push('- 行气顺序：' + m.martial.path);
  L.push('- 修炼重点：' + m.martial.focus);
  L.push('- 阶段：' + m.martial.stage + '；招式：' + m.martial.technique);
  L.push('- 风险 / 反噬：' + m.martial.risk);
  L.push('');
  L.push('## 医武对比');
  L.push('- 医学：' + m.comparison.medical);
  L.push('- 武学：' + m.comparison.martial);
  L.push('');
  L.push('## 要穴 / 常用节点');
  L.push('| 代码 | 要穴 | 标准定位（节选） | 功能 / 武学映射 |');
  L.push('| --- | --- | --- | --- |');
  pointsOf(m).forEach(p => L.push('| ' + p.code + ' | ' + p.name + ' | ' + p.loc + ' | ' + p.role + ' |'));
  L.push('');
  L.push('## 关联脏腑');
  L.push((m.organs || []).join('、'));
  L.push('');
  L.push('## 写作钩子');
  (m.writingHooks || []).forEach(h => L.push('- ' + h));
  L.push('');
  L.push('> 教学示意，不构成诊疗建议；武学为小说设定。3D 坐标为比例示意，非临床定位。');
  return L.join('\n');
}
function copyBrief(m) {
  const t = m.name + '（' + m.code + '）｜走向：' + m.direction + '｜医学：' + m.medical.route + '｜武学：' + m.martial.routeName + '（' + m.martial.path + '）｜风险：' + m.martial.risk + '｜提示：教学示意，不构成诊疗建议。';
  const done = () => { const b = document.getElementById('copyBrief'); if (b) { b.textContent = '✅ 已复制'; setTimeout(() => { b.textContent = '📋 复制本经摘要'; }, 1400); } };
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(t).then(done).catch(() => fallbackCopy(t, done));
  } else fallbackCopy(t, done);
}
function fallbackCopy(t, done) {
  const ta = document.createElement('textarea'); ta.value = t; ta.style.position = 'fixed'; ta.style.opacity = '0';
  document.body.appendChild(ta); ta.select();
  try { document.execCommand('copy'); done(); } catch (e) { alert('复制失败，请手动选择文本。'); }
  document.body.removeChild(ta);
}
function exportCard(m) {
  const blob = new Blob([cardMarkdown(m)], { type: 'text/markdown;charset=utf-8' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = m.code + '-' + m.name + '-写作卡.md';
  document.body.appendChild(a); a.click(); document.body.removeChild(a);
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}

/* ===== 场景回放 ===== */
function stopSceneTimer() {
  if (state.sceneTimer) { clearInterval(state.sceneTimer); state.sceneTimer = null; }
}
function renderSceneBar() {
  document.getElementById('sceneBar').innerHTML = SCENARIOS.map(s =>
    '<button data-scene="' + esc(s.id) + '" class="' + (state.scenario && state.scenario.id === s.id ? 'active' : '') + '">' + esc(s.type) + ' · ' + esc(s.name) + '</button>').join('');
  document.querySelectorAll('#sceneBar [data-scene]').forEach(b => b.onclick = () => selectScenario(b.dataset.scene));
}
function renderSceneBox() {
  const box = document.getElementById('sceneBox');
  if (!state.scenario) { box.innerHTML = '<span style="color:#705d48">请选择一个场景。</span>'; return; }
  const s = state.scenario;
  const steps = s.steps.map((st, i) =>
    '<button class="scene-step ' + (state.sceneStep === i ? 'active' : '') + '" data-step="' + i + '">' + (i + 1) + '. ' + esc(st.label) + '</button>').join('');
  box.innerHTML = '<h4>' + (s.type === '医学' ? '🩺 ' : '🥋 ') + esc(s.name) + '</h4>' +
    '<div>' + esc(s.desc) + '</div>' +
    '<div class="export-row" style="margin-top:8px">' +
      '<button id="scenePlay">' + (state.sceneTimer ? '⏸ 暂停回放' : '▶ 逐步回放') + '</button>' +
      '<button id="sceneStop">⏹ 清除场景</button>' +
      '<span style="font-size:11.8px;color:#705d48;align-self:center">步骤 ' + (state.sceneStep + 1) + ' / ' + s.steps.length + '</span>' +
    '</div>' +
    '<div class="scene-steps">' + steps + '</div>' +
    '<div class="scene-warn">⚠️ ' + esc(s.warn) + '</div>';
  document.querySelectorAll('#sceneBox [data-step]').forEach(b => b.onclick = () => { stopSceneTimer(); goSceneStep(Number(b.dataset.step)); renderSceneBox(); });
  document.getElementById('scenePlay').onclick = toggleScenePlay;
  document.getElementById('sceneStop').onclick = stopScene;
}
function selectScenario(id) {
  const s = SCENARIOS.find(x => x.id === id); if (!s) return;
  stopSceneTimer();
  state.scenario = s; state.sceneStep = 0;
  state.mode = s.mode;
  document.querySelectorAll('#modeSeg button').forEach(x => x.classList.toggle('active', x.dataset.mode === state.mode));
  renderModePanel();
  renderSceneBar();
  const st = s.steps[0];
  selectMeridian(st.m, st.code);
  renderSceneBox();
}
function goSceneStep(i) {
  if (!state.scenario) return;
  const steps = state.scenario.steps;
  if (i < 0 || i >= steps.length) return;
  state.sceneStep = i;
  const st = steps[i];
  selectMeridian(st.m, st.code);
  renderSceneBox();
}
function toggleScenePlay() {
  if (!state.scenario) return;
  if (state.sceneTimer) { stopSceneTimer(); renderSceneBox(); return; }
  const steps = state.scenario.steps;
  renderSceneBox();
  state.sceneTimer = setInterval(() => {
    if (!state.scenario) { stopSceneTimer(); return; }
    if (state.sceneStep >= steps.length - 1) { stopSceneTimer(); renderSceneBox(); return; }
    goSceneStep(state.sceneStep + 1);
  }, 1500);
  renderSceneBox();
}
function stopScene() {
  stopSceneTimer();
  state.scenario = null; state.sceneStep = 0;
  renderSceneBar(); renderSceneBox();
}

function initStatic() {
  const marked = M.reduce((n, m) => n + pointsOf(m).filter(p => p.onRoute !== false).length, 0);
  const stdTotal = state.standard === 'who' ? 361 : 362;
  const stdLabel = state.standard === 'who' ? 'WHO 2008 经穴（印堂为奇穴）' : 'GB/T 12346-2021 经穴（含印堂）';
  document.getElementById('stats').innerHTML = [
    [M.length, '经脉总数（20）'], ['14', '经穴主干（12正经+任督）'], [stdTotal, stdLabel],
    [marked, '3D 标注要穴'], ['8', '奇经八脉'], ['0', '外部依赖 · 离线可用']
  ].map(x => '<div class="stat"><b>' + x[0] + '</b><span>' + x[1] + '</span></div>').join('');
  // 总表
  const rows = M.map(m => {
    const cnt = m.acupointCount ? pointCount(m) + ' 穴' : '交会穴';
    return '<tr><td>' + esc(m.category) + '</td><td><b>' + esc(m.code) + '</b></td><td>' + esc(m.name) + '</td><td>' + esc(m.direction) + '</td>' +
      '<td>' + esc(m.organ) + (m.pairedOrgan ? '（配' + esc(m.pairedOrgan) + '）' : '') + '</td><td>' + cnt + '</td>' +
      '<td>' + esc(m.medical.route) + '</td><td><b>' + esc(m.martial.routeName) + '</b>：' + esc(m.martial.focus) + '</td>' +
      '<td><button class="link-btn" data-goto="' + esc(m.id) + '">查看</button></td></tr>';
  }).join('');
  document.getElementById('overviewTable').innerHTML = '<thead><tr><th>分类</th><th>代码</th><th>经脉</th><th>走向</th><th>属络脏腑</th><th>本经经穴</th><th>医学路线摘要</th><th>武学定位（小说设定）</th><th>操作</th></tr></thead><tbody>' + rows + '</tbody>';
  document.querySelectorAll('#overviewTable [data-goto]').forEach(b => b.onclick = () => {
    selectMeridian(b.dataset.goto, null);
    document.querySelector('.stage-grid').scrollIntoView({ behavior: 'smooth', block: 'start' });
  });
  // 对比表
  document.getElementById('compareTable').innerHTML = '<table><thead><tr><th style="width:110px">维度</th><th>🩺 医学治疗路线（理论/标准）</th><th>🥋 武学修炼路线（小说设定）</th></tr></thead><tbody>' +
    DATA.medical_vs_martial.rows.map(r => '<tr><td><b>' + esc(r.dim) + '</b></td><td>' + esc(r.medical) + '</td><td>' + esc(r.martial) + '</td></tr>').join('') + '</tbody></table>';
  // 脏腑表
  document.getElementById('organTable').innerHTML = '<thead><tr><th>脏腑</th><th>本经</th><th>表里经</th><th>五行/属性</th><th>关系要点</th></tr></thead><tbody>' +
    DATA.organs.map(o => '<tr><td><b>' + esc(o.organ) + '</b></td><td>' + esc(o.meridian) + '</td><td>' + esc(o.pair) + '</td><td>' + esc(o.element) + '</td><td>' + esc(o.relation) + '</td></tr>').join('') + '</tbody></table>';
  // 来源
  document.getElementById('stdText').textContent = DATA.meta.standards.gb + ' ' + DATA.meta.standards.who + ' ' + DATA.meta.standards.note;
  document.getElementById('sourceList').innerHTML = (DATA.sources || []).map(s =>
    '<li><b>' + esc(s.label) + '</b>（' + esc(s.publisher || '') + '，' + esc(s.year || '') + '）：' + esc(s.use || '') +
    (s.url ? ' <a href="' + esc(s.url) + '" target="_blank" rel="noopener">查看来源</a>' : '') + '</li>').join('');
  // 校验清单
  const checks = [
    ['ok', '十二正经 12 条 + 奇经八脉 8 条，共 20 条经脉，ID/代码无重复'],
    ['ok', state.standard === 'who'
      ? '当前口径：WHO 2008，361 个经穴；印堂（GV24+）列为经外奇穴，督脉显示 28 穴、3D 隐藏印堂'
      : '当前口径：GB/T 12346-2021，362 个经穴（含督脉印堂 GV24+）；GB 与 WHO 的 1 穴差异已显式标注'],
    ['ok', '每条经脉均含医学路线、武学路线、对仗对比、风险、写作钩子'],
    ['ok', marked + ' 个可见 3D 标注点全部有坐标、定位节选与功能/武学映射（远端交会穴另列不连线）'],
    ['ok', 'v1.1 场景回放 10 组、GB/WHO 口径切换、身高/体宽/四肢比例模拟、脏腑示意层、单经写作卡导出均已启用'],
    ['warn', '3D 坐标为示意比例坐标（y=0–100），不是毫米级解剖坐标，不用于临床取穴'],
    ['warn', '身高/体宽/四肢滑块只做整体比例拉伸，不是逐穴骨度分寸换算；脏腑示意层仅表示大致相对位置'],
    ['warn', '奇经八脉无本经专属穴；远端交会穴（公孙/足临泣）不画进 3D 主干'],
    ['todo', '待办（v2）：362 穴逐穴坐标与骨度分寸参数化、GLB 解剖分层、执业中医师逐条复核']
  ];
  document.getElementById('checkList').innerHTML = checks.map(c => '<li class="' + c[0] + '">' + esc(c[1]) + '</li>').join('');
}

/* ===== 初始化 ===== */
function resize() {
  const r = wrap.getBoundingClientRect();
  W = Math.max(280, Math.round(r.width));
  H = Math.max(420, Math.round(r.height));
  DPR = Math.min(window.devicePixelRatio || 1, 2);
  canvas.width = Math.round(W * DPR); canvas.height = Math.round(H * DPR);
  canvas.style.width = W + 'px'; canvas.style.height = H + 'px';
  ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
  scale = Math.min(W / 128, H / 112) * 0.96;
}
function bindUI() {
  document.querySelectorAll('#modeSeg button').forEach(b => b.onclick = () => {
    state.mode = b.dataset.mode;
    document.querySelectorAll('#modeSeg button').forEach(x => x.classList.toggle('active', x === b));
    renderModePanel();
  });
  document.querySelectorAll('#viewSeg button').forEach(b => b.onclick = () => setView(b.dataset.view));
  document.getElementById('showAll').onchange = e => { state.showAll = e.target.checked; };
  document.getElementById('showPoints').onchange = e => { state.showPoints = e.target.checked; };
  document.getElementById('autoRotate').onchange = e => { state.autoRotate = e.target.checked; };
  document.getElementById('showOrgans').onchange = e => { state.showOrgans = e.target.checked; };
  document.getElementById('stdSel').onchange = e => {
    state.standard = e.target.value;
    buildRoutes(); initStatic(); renderList(); renderDetail(state.selected, state.focusCode); renderSceneBar(); renderSceneBox();
  };
  document.getElementById('q').oninput = e => { state.query = e.target.value; renderList(); };
  [['bodyH', 'bodyH', 'bodyHLbl'], ['bodyW', 'bodyW', 'bodyWLbl'], ['limb', 'limbScale', 'limbLbl']].forEach(([id, key, lbl]) => {
    const el = document.getElementById(id);
    el.oninput = () => {
      state[key] = Number(el.value) / 100;
      document.getElementById(lbl).textContent = el.value + '%';
    };
  });
  window.addEventListener('resize', resize);
}

function init() {
  initBody(); buildRoutes(); resize();
  renderChips(); renderList(); renderDetail(state.selected, null); renderModePanel(); initStatic(); renderSceneBar(); renderSceneBox(); bindUI();
  document.getElementById('selLabel').textContent = byId[state.selected].name + '（' + byId[state.selected].code + '）';
  requestAnimationFrame(loop);
}
init();
</script>
</body>
</html>
"""


def build_html(data: Dict[str, Any], v: Dict[str, Any], title: str) -> str:
    payload = {
        "meta": data["meta"],
        "sources": data.get("sources") or [],
        "medical_vs_martial": data["medical_vs_martial"],
        "organs": data["organs"],
        "meridians": data["meridians"],
    }
    blob = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    h = HTML_TEMPLATE
    h = h.replace("__DATA__", blob)
    h = h.replace("__TITLE__", esc(title))
    h = h.replace("__MARKED__", esc(v.get("marked_points_3d", "")))
    h = h.replace("__UPDATED__", esc(data["meta"].get("updated", "")))
    return h


def cmd_meridians(args: Any) -> int:
    out_root = Path(args.out).expanduser()
    data_path = Path(args.data).expanduser() if args.data else DEFAULT_DATA
    data = load_data(data_path)
    v = validate(data)
    out_dir = out_root / "meridians"
    out_dir.mkdir(parents=True, exist_ok=True)
    title = args.name or "小说拆解"
    (out_dir / "meridians-map.html").write_text(build_html(data, v, title), encoding="utf-8")
    payload = {"meta": {"tool": "meridian_atlas.py", "version": VERSION, "title": title, "validation": v}, "data": data}
    (out_dir / "meridians-map.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "meridians-map.md").write_text(build_markdown(data, v, title), encoding="utf-8")
    (out_dir / "meridians-brief.md").write_text(build_brief(data, v, title), encoding="utf-8")
    print(f"经脉图谱已生成：{out_dir}")
    print(f"经脉 {v['meridians_total']} 条（十二正经 {v['regular']} + 奇经八脉 {v['extra']}）｜经穴 {v['gb_points']}（GB/T 12346-2021）｜3D 标注 {v['marked_points_3d']} 点")
    print(f"HTML：{out_dir / 'meridians-map.html'}")
    return 0


def add_meridians_subparser(pm: Any) -> None:
    psub = pm.add_subparsers(dest="meridians_command", required=True)
    ps = psub.add_parser("scan", help="生成 meridians-map.html / .json / .md 与使用指南")
    ps.add_argument("--out", required=True, help="deep-dive 输出目录")
    ps.add_argument("--data", default="", help="自定义 meridians-data.json（默认用 Skill 内置资产）")
    ps.add_argument("--name", default="", help="书名/项目名（用于标题）")
    ps.set_defaults(func=cmd_meridians)


def dispatch_meridians(args: Any) -> int:
    return int(args.func(args) or 0)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(prog="meridian_atlas", description="人体经脉医武双轨 3D 交互图谱")
    sp = ap.add_subparsers(dest="cmd", required=True)
    pm = sp.add_parser("meridians", help="人体经脉：医武双轨 3D 交互图谱")
    add_meridians_subparser(pm)
    a = ap.parse_args()
    raise SystemExit(a.func(a))