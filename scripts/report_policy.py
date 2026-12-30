#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
report_policy.py — 所有深拆报告固定的“学与不学 + 版权红线”（v3.5 / P1）

作用：
  - 把“能学的手艺 / 不能拿的表达 / 版权红线”统一写进每份 deep-dive HTML/MD 报告
  - 幂等：用 HTML/MD 标记替换，重复运行不重复追加
  - 已自带“学与不学 + 版权红线”的 craft 报告自动跳过，避免重复
"""
from __future__ import annotations

import argparse
import html as _html
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

VERSION = "3.11.0"
HTML_START = "<!-- POLICY_SECTION_START -->"
HTML_END = "<!-- POLICY_SECTION_END -->"
MD_START = "<!-- POLICY_SECTION_START -->"
MD_END = "<!-- POLICY_SECTION_END -->"

CORE_REDLINE = [
    "不复制原书原句、独创比喻、整段描写；引用原文单条 ≤30 字并标注章节。",
    "不照搬人物姓名/关系/具体设定表达/情节序列；换皮洗稿不算学文风。",
    "交付物只给结构、参数、证据线索与可执行写法，不提供“把原文改几个词就发”的洗稿稿。",
]

POLICIES: Dict[str, Dict[str, Any]] = {
    "author_profile": {
        "title": "L1 作者画像", "icon": "🧬",
        "learn": ["冲突来源与配比、情绪处理方式、章末钩子类型、信息释放节奏", "作者底色中可迁移的取舍：哪些先写、哪些留白、哪些反复强化"],
        "avoid": ["把抽样结论当全书定论", "把作者现实人格/私生活当分析对象", "只背性格形容词，不落到可写的句法/场景动作"],
    },
    "characters": {
        "title": "全书角色图谱", "icon": "👥",
        "learn": ["角色功能位与关系结构、年龄/阶段与能力变化的对应", "声线差异、行为智商线索、长期掉线/能力膨胀的风险提示"],
        "avoid": ["复制角色姓名、外形与身份组合", "把“行为智商线索”当现实智商或给角色贴死标签", "只抄人设卡，不写选择与代价"],
    },
    "performance": {
        "title": "角色场景表现矩阵", "icon": "🎭",
        "learn": ["情绪×对话对象×情境下的语气/表情/身体/行为差异", "表里反差如何用动作与停顿外化、OOC 禁区怎么设"],
        "avoid": ["套用同一种“嘴角上扬/眼中闪过”表情", "把推测情绪写成定论", "为了反差让角色做违背动机的事"],
    },
    "opening": {
        "title": "黄金开篇拆解", "icon": "🪝",
        "learn": ["前 N 章钩子链、回报节奏、共情建立、信息控制与视角选择", "开篇的句长/对白/段落呼吸怎么配合追读"],
        "avoid": ["照搬原开篇事件序列与人物关系", "只学“黄金三章”口号不设计具体钩子", "为了快把必要信息全塞说明段"],
    },
    "craft": {
        "title": "写作工艺层", "icon": "🛠️",
        "learn": ["爽点六步活塞、金手指三层、仇恨供应链、货币轮转的工程结构", "章节百分比施工蓝图与五填空"],
        "avoid": ["无脑套六步导致每章同质", "把词频当质量分", "反派降智/无代价开挂/羞辱堆量"],
    },
    "world": {
        "title": "世界地图与势力资料", "icon": "🗺️",
        "learn": ["地域与势力的功能分工、边界/驻地/资源如何产生冲突", "地点—角色—事件三者如何互相咬合"],
        "avoid": ["整体照搬地图专名与势力关系", "堆设定不落到人物行动与代价", "把自动推断当原文事实"],
    },
    "systems": {
        "title": "角色与世界观系统", "icon": "⚔️",
        "learn": ["武器/饰品/货币/角色阶段如何服务成长与冲突", "系统的升级流程、获取门槛与消耗场景怎么设计"],
        "avoid": ["复制原书专有系统名词与数值表", "只列清单不写获取/消耗/限制", "系统无代价膨胀"],
    },
    "economy": {
        "title": "物价与交易", "icon": "💰",
        "learn": ["货币单位、价格区间、工钱/收入与购买力的相对关系", "交易、赊账、欠账与债务如何制造人物压力、动机和冲突", "物价如何随地域/身份/剧情阶段变化，支撑世界可信度"],
        "avoid": ["照搬原书货币名、店名与具体数值表", "把自动抽取的候选价格/交易当原文定论", "只列价格不写获取门槛、欠账代价与流通限制"],
    },
    "combat": {
        "title": "打斗场景描写", "icon": "🥊",
        "learn": ["打斗场景的节奏拍点、动作链、空间调度与胜负代价如何配合", "短句/动作词/受击词/对白密度如何形成本书打斗文风", "可迁移的以弱胜强、藏拙反杀、救援突围等套路骨架"],
        "avoid": ["照搬原书专有招式名、人物名、地名与原文句子", "打斗报菜名（堆招式名无结果）、战斗流水账（无空间/代价/余波）", "越级开挂无消耗、无伤势、无后续麻烦", "把自动反例提示当最终结论，需人工复核后再仿写"],
    },
    "martial": {
        "title": "武学体系", "icon": "🥋",
        "learn": ["武功的功能定位、修炼条件、等级/克制/代价/反噬怎么咬合", "传承、门禁保密、获取途径与剧情钩子"],
        "avoid": ["照搬门派/武功/秘籍专名", "只写招式名不写代价与限制", "越级无代价/反派送功法"],
    },
    "arts": {
        "title": "百艺体系", "icon": "🏯",
        "learn": ["24类百艺的四层五域坐标、五要素、上下游接口与自洽性六问", "丹道/阵法/医术/符文等类别的资源依赖、代价与反制如何驱动冲突"],
        "avoid": ["照搬原书丹方/阵图/符谱/毒经专名与具体配方", "把总纲设计接口当原书已写关系", "只堆类别不写材料来源、代价与限制", "把武功秘籍模板硬套到丹方/阵图/符谱"],
    },
    "meridians": {
        "title": "人体经脉医武双轨图谱", "icon": "🫀",
        "learn": ["经脉名称、走向、属络脏腑与要穴的相对位置如何用 3D 示意讲清楚", "医学循行与武学修炼路线怎么共用一套解剖路径、又区分目的/节点/代价", "每条经的强项与破绽成对设计，并用风险与写作钩子落地"],
        "avoid": ["把教学示意 3D 坐标当临床取穴定位或针刺深度的依据", "把小说武学反噬写成真实医学结论", "只堆功法名，不写顺逆经、关窍、代价与恢复限制", "自行实操针刺/艾灸/放血等医疗行为"],
    },
    "identity": {
        "title": "种族·阶层·阶段·服化道图谱", "icon": "🧬",
        "learn": ["血统/形态/阵营/位阶四维分开的种族设定方法", "组织与弟子阶梯如何用资源、功法、师承、继承权分层", "服化道三色/材质/轮廓/信物/磨损如何服务身份与阶段变化"],
        "avoid": ["照搬原书角色服装/族群专名与具体桥段", "把模板阶梯当原著设定", "给所有角色硬套古风/薄纱/黑红/全白刻板印象", "在正文逐件报菜名或对未成年角色写贴身层/身体描写"],
    },
    "manual_capability": {
        "title": "能力单元框架 v2", "icon": "✨",
        "learn": ["先发现—归类—路由—取证—复核的分阶段方法：秘籍只是典籍功法的子类", "血脉/神器/道法/招式集/秘术的载体、结构、代价、门槛与获取方式", "把阵法/丹道/体质/神器本体路由到对应模块，避免重复建卡"],
        "avoid": ["照搬原书能力名、招式名、血脉名与具体数值", "把自动分类与置信度当原文定论", "只写能力效果不写代价/冷却/门槛/反制"],
    },
    "enemies": {
        "title": "敌方与行为智商报告", "icon": "🧠",
        "learn": ["反派/对手的动机、资源、手法、升级阶梯与止损逻辑", "对手系统如何持续供给冲突而不降智"],
        "avoid": ["照搬原书反派姓名/势力关系", "把行为智商分当现实 IQ 或人格审判", "用羞辱/降智堆爽点"],
    },
    "human_texture": {
        "title": "人情味拆解", "icon": "💗",
        "learn": ["借物传情、留白不解释、口是心非、小动作泄密、日常烟火气五类手法如何用动作/物件/停顿承载情绪", "动作与留白如何绑定情绪触发、关系变化如何不靠说明句写出来", "反例（情绪说明书/战斗流水账/说教升华）与缺口如何用于仿写避坑"],
        "avoid": ["把自动归类与置信度当定论", "照搬原书人物专名、称谓组合与具体桥段", "为了人情味硬塞煽情或总结升华", "把单书自动添加的 L2 候选直接当通用规则"],
    },
    "tags": {
        "title": "番茄标签画像", "icon": "🏷️",
        "learn": ["频道/主分类/阅读标签/内容标签如何描述读者预期", "标签与内容实际卖点的对齐方法"],
        "avoid": ["堆热标签骗流量导致标签与内容错位", "把候选当平台官方结论", "照搬原书书名/人设组合"],
    },
    "knowledge": {
        "title": "知识领域拆解", "icon": "📚",
        "learn": ["知识如何给金手指与冲突提供可信度", "硬/软知识与叙事功能的配比、补课清单"],
        "avoid": ["复制原书具体医术/商战桥段", "把资料说明直接贴进正文", "用错专业常识"],
    },
    "plot": {
        "title": "剧情结构与伏笔账本", "icon": "📖",
        "learn": ["剧情弧推进、关键转折位置、伏笔埋设/回收节奏、章末钩子", "写前查前情/进行中伏笔、写后查草稿触达"],
        "avoid": ["照搬原书剧情序列与具体桥段", "把自动回收候选当已兑现", "只追伏笔不顾人物动机"],
    },
    "spec": {
        "title": "七参数规格卡", "icon": "📐",
        "learn": ["把句长、段落、对白、声效、视角、词汇、情绪拆成可断言参数", "用原文短引与试稿目标区间校准仿写"],
        "avoid": ["把 300 字初筛当全章质量分", "把源书数据当唯一正确写法", "只堆数字不回到具体句子"],
    },
    "coach": {
        "title": "仿写陪练", "icon": "🎯",
        "learn": ["同题仿写→异题移植→参数自查的三阶段迁移路径", "按参数偏差拿试稿打回重写"],
        "avoid": ["在原书人物/事件上换皮", "一稿过、不按阈值修订", "为了合参数把角色声线改平"],
    },
    "themes": {
        "title": "L2 专题取证", "icon": "🔎",
        "learn": ["主题在全书如何反复出现、证据如何交叉验证", "抽样结论与全书证据如何互证"],
        "avoid": ["只抓关键词不看语境", "把个别段落当全书规律", "大段复制原文证据"],
    },
    "index": {
        "title": "项目总入口", "icon": "🧭",
        "learn": ["按“测绘→深拆→规格→试稿→门禁→提交”的流水线使用各报告", "跨模块实体/参数/伏笔互相校验"],
        "avoid": ["只看总入口不看单项报告的证据与边界", "把自动层线索直接当定论", "跳过人工卡与原创性检查"],
    },
    "default": {
        "title": "深拆报告", "icon": "📄",
        "learn": ["从报告中提取可迁移的结构、参数与写法", "用证据与边界判断自动结论是否可信"],
        "avoid": ["照搬原书专名、句子与情节序列", "把自动线索当定论", "跳过人工复核"],
    },
}

# 从文件名/路径推断模块，优先具体文件名
_PATH_RULES = [
    ("performance-map", "performance"), ("performance-brief", "performance"),
    ("characters-map", "characters"), ("characters-brief", "characters"), ("timeline", "characters"),
    ("opening-map", "opening"), ("opening-brief", "opening"),
    ("craft-map", "craft"), ("craft-brief", "craft"),
    ("world-compass", "world"), ("world-map", "world"), ("world-brief", "world"),
    ("system-map", "systems"), ("system-brief", "systems"),
    ("economy-map", "economy"), ("economy.html", "economy"), ("economy-brief", "economy"),
    ("combat-map", "combat"), ("combat.html", "combat"), ("combat-brief", "combat"),
    ("martial-map", "martial"), ("martial-brief", "martial"),
    ("arts-map", "arts"), ("arts-brief", "arts"), ("arts-taxonomy", "arts"),
    ("identity-map", "identity"), ("identity-brief", "identity"), ("identity-prompts", "identity"),
    ("arts-prompt", "arts"), ("arts-design-template", "arts"),
    ("meridians-map", "meridians"), ("meridians-brief", "meridians"),
    ("enemy-system", "enemies"), ("iq-report", "enemies"), ("candidates", "enemies"),
    ("tag-profile", "tags"), ("tag-form-fit", "tags"),
    ("knowledge-map", "knowledge"), ("knowledge-gaps", "knowledge"),
    ("knowledge-usage", "knowledge"), ("knowledge-resources", "knowledge"),
    ("plot-map", "plot"), ("plot-brief", "plot"), ("foreshadow-ledger", "plot"),
    ("timeline-map", "timeline"), ("timeline.html", "timeline"), ("timeline-brief", "timeline"),
    ("human-texture-map", "human_texture"), ("human-texture.html", "human_texture"), ("human-texture-brief", "human_texture"),
    ("style-spec", "spec"), ("verify-300", "spec"), ("coach-map", "coach"), ("coach-brief", "coach"),
    ("theme-evidence", "themes"), ("author-profile", "author_profile"),
]


def detect_module(path: Any, deep_dir: Optional[Path] = None) -> str:
    p = Path(path)
    rel = str(p).replace("\\", "/").lower()
    if deep_dir:
        try:
            rel = str(p.relative_to(Path(deep_dir))).replace("\\", "/").lower()
        except Exception:
            pass
    name = p.name.lower()
    if name == "index.html" or rel.endswith("/index.html"):
        return "index"
    for needle, mod in _PATH_RULES:
        if needle in rel:
            return mod
    return "default"


def get_policy(module: str) -> Dict[str, Any]:
    return POLICIES.get(module, POLICIES["default"])


def policy_data(module: str) -> Dict[str, Any]:
    pol = get_policy(module)
    return {
        "module": module, "title": pol.get("title"), "icon": pol.get("icon", "📄"),
        "learn": list(pol.get("learn") or []),
        "avoid": list(pol.get("avoid") or []),
        "redline": list(CORE_REDLINE),
    }


def section_md(module: str) -> str:
    p = policy_data(module)
    lines = [MD_START, f"## {p['icon']} 学与不学 + 版权红线（{p['title']}）", "", "**✅ 可以学（手艺无版权）**"]
    lines += [f"- {x}" for x in p["learn"]]
    lines += ["", "**⚠️ 不要学（容易变成洗稿或失真）**"]
    lines += [f"- {x}" for x in p["avoid"]]
    lines += ["", "**🚫 版权红线**"]
    lines += [f"- {x}" for x in p["redline"]]
    lines += ["", "> 自检：两书并排应觉得“笔法同源”，不是“似曾相识”；交付前用 `gate_audit.py` 与 `originality.py` 复核。", MD_END]
    return "\n".join(lines)


def section_html(module: str) -> str:
    p = policy_data(module)
    def ul(items: List[str]) -> str:
        return "".join(f"<li>{_html.escape(str(x))}</li>" for x in items)
    style = (
        "margin:18px 0;padding:14px 16px;border:1px solid #d9d2c3;border-radius:14px;background:#fffdf8;"
        "color:#1f2933;font-family:\"Noto Sans SC\",\"Microsoft YaHei\",system-ui,sans-serif;line-height:1.7;"
    )
    return (
        f"{HTML_START}\n<section id='learn-avoid' style='{style}'>"
        f"<h2 style='margin:0 0 8px;font-size:19px;color:#4b2f1c'>{_html.escape(p['icon'])} 学与不学 + 版权红线"
        f"<span style='font-size:12px;font-weight:400;color:#6b7280'> · {_html.escape(p['title'])}</span></h2>"
        "<div style='display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px'>"
        f"<div style='background:#eef7f1;border-radius:10px;padding:10px 12px'><b>✅ 可以学（手艺无版权）</b><ul style='margin:6px 0 0;padding-left:18px;font-size:13px'>{ul(p['learn'])}</ul></div>"
        f"<div style='background:#fff5e6;border-radius:10px;padding:10px 12px'><b>⚠️ 不要学（容易失真/洗稿）</b><ul style='margin:6px 0 0;padding-left:18px;font-size:13px'>{ul(p['avoid'])}</ul></div>"
        f"<div style='background:#fdeeee;border-radius:10px;padding:10px 12px'><b>🚫 版权红线</b><ul style='margin:6px 0 0;padding-left:18px;font-size:13px'>{ul(p['redline'])}</ul></div>"
        "</div><p style='margin:8px 0 0;font-size:12px;color:#6b7280'>自检：两书并排应觉得“笔法同源”，不是“似曾相识”；交付前用 "
        "<code>gate_audit.py</code> 与 <code>originality.py</code> 复核。</p></section>\n"
        f"{HTML_END}\n"
    )


def _has_marker(text: str) -> bool:
    return HTML_START in text or MD_START in text or "id='learn-avoid'" in text or 'id="learn-avoid"' in text


def _has_policy_content(text: str) -> bool:
    return ("学与不学" in text) and ("版权红线" in text)


def _strip_existing(text: str, start: str, end: str) -> str:
    pat = re.compile(re.escape(start) + r".*?" + re.escape(end) + r"\s*", re.S)
    return pat.sub("", text)


def inject_md(text: str, module: str) -> str:
    if MD_START in text and MD_END in text:
        return _strip_existing(text, MD_START, MD_END) + section_md(module) + "\n"
    if _has_policy_content(text):
        return text
    return text.rstrip() + "\n\n---\n\n" + section_md(module) + "\n"


def _insert_html(text: str, module: str) -> str:
    block = section_html(module)
    for close in ("</main>", "</body>"):
        idx = text.rfind(close)
        if idx >= 0:
            return text[:idx] + block + text[idx:]
    return text + "\n" + block


def inject_html(text: str, module: str) -> str:
    if HTML_START in text and HTML_END in text:
        return _insert_html(_strip_existing(text, HTML_START, HTML_END), module)
    if _has_policy_content(text):
        return text
    return _insert_html(text, module)


def _md_candidate(p: Path) -> bool:
    name = p.name.lower()
    if name.endswith("-prompt.md") or "template" in name or name == "readme.md":
        return False
    rel = str(p).replace("\\", "/").lower()
    if any(x in rel for x in ("/inputs/", "/plan/", "/cards/", "/cards-draft/")):
        return False
    return True


def apply_all(deep_dir: Any, verbose: bool = False) -> Dict[str, Any]:
    root = Path(deep_dir).expanduser()
    if not root.exists():
        raise FileNotFoundError(f"找不到 deep-dive 目录：{root}")
    stats = {"html": 0, "md": 0, "skipped_existing": 0, "files": []}
    for p in sorted(root.rglob("*.html")):
        rel = str(p.relative_to(root)).replace("\\", "/")
        if any(x in rel.lower() for x in ("/inputs/", "/plan/", "/cards/", "/cards-draft/")):
            continue
        try:
            old = p.read_text(encoding="utf-8")
        except Exception:
            continue
        mod = detect_module(p, root)
        new = inject_html(old, mod)
        if new != old:
            p.write_text(new, encoding="utf-8")
            stats["html"] += 1
            stats["files"].append({"path": rel, "module": mod, "kind": "html"})
        elif _has_policy_content(old) and not _has_marker(old):
            stats["skipped_existing"] += 1
    for p in sorted(root.rglob("*.md")):
        if not _md_candidate(p):
            continue
        try:
            old = p.read_text(encoding="utf-8")
        except Exception:
            continue
        mod = detect_module(p, root)
        new = inject_md(old, mod)
        if new != old:
            p.write_text(new, encoding="utf-8")
            stats["md"] += 1
            stats["files"].append({"path": str(p.relative_to(root)).replace("\\", "/"), "module": mod, "kind": "md"})
        elif _has_policy_content(old) and not _has_marker(old):
            stats["skipped_existing"] += 1
    if verbose:
        print(f"报告政策注入：HTML {stats['html']} 个 / MD {stats['md']} 个 / 已自带跳过 {stats['skipped_existing']} 个")
    return stats


def add_policy_subparser(parser: argparse.ArgumentParser) -> None:
    sub = parser.add_subparsers(dest="policy_command", required=True)
    ps = sub.add_parser("policy", help="为 deep-dive 下所有报告注入/刷新“学与不学 + 版权红线”")
    ps.add_argument("deep", help="deep-dive 目录")
    ps.set_defaults(func=cmd_policy)


def cmd_policy(args: argparse.Namespace) -> int:
    st = apply_all(args.deep, verbose=True)
    if not st["html"] and not st["md"] and not st["skipped_existing"]:
        print("未找到可注入的 HTML/MD 报告。", file=sys.stderr)
        return 1
    return 0


def _standalone(argv: Optional[list] = None) -> int:
    ap = argparse.ArgumentParser(description="所有深拆报告固定的学与不学 + 版权红线")
    add_policy_subparser(ap)
    args = ap.parse_args(argv)
    return cmd_policy(args)


if __name__ == "__main__":
    raise SystemExit(_standalone())