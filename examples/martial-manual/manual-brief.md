# 武功秘籍内容框架 · 一页版 Brief

## 是什么

`manual_forge.py` 把一部武功秘籍拆成可校验的 18 个核心字段，核心是 **“境界—杀伤力—代价”三联表** 与 **“招式—破解—消耗”三联表**；任何一门功夫强在哪、贵在哪、怎么破、谁在守、能从哪偷到，都能在一页里查清。

## 怎么用

```powershell
python -X utf8 deep_dive.py manual build --input "<项目>\deep-dive\inputs\martial-manuals.json" --out "<项目>\deep-dive"
python -X utf8 deep_dive.py manual build --input "<...>" --out "<...>" --strict
```

- 模板：`assets/martial-manual-template.json`（占位符 `<...>` 全部替换）
- 示例：`assets/martial-manual-example.json`（原创示例「玄河九转诀」，可直接浏览产物）
- 产物：`<out>/martial-manual/manual-map.{json,md,html}`、`manual-brief.md`

## 18 个核心字段

1. `id`（mn001）/ `title` / `aliases` / `subtitle` / `tagline`
2. `meta`：作者、年代、题材、稀有度、完整度、载体、篇幅、阅读难度、canon_status
3. `faction`：所属势力与关系（对齐 `world-map.json` 的 f 编号）
4. `origin`：来源类型、创法者、来历、真相、传言
5. `taxonomy`：大类、细类、标签、五行、正邪、距离、伤害类型、刚柔
6. `requirements`：境界、体质、年龄窗口、心性、资源、环境、师承、誓言、硬/软限制
7. `practice`：总法、每日功课、阶段表、里程碑、替代材料、纠错
8. `realm_system`：内部境界名、数量、与通用战力梯换算
9. `realms[]`：境界名、通用档位、体内感受、7 项杀伤力、代价、突破、失败
10. `moves[]`：招式名、所需境界、类型、起手、距离、效果、画面、破解、消耗
11. `risks[]`：类型、触发、短期、长期、严重度、救治、预防
12. `relations[]`：对象、克制/被克制/互补/同源冲突、条件、强度、反制
13. `access`：保密等级、门禁、惩罚、存放地、获取途径、解锁条件
14. `lineage[]`：代际、人物、角色（创法/传人/守护/叛徒）、状态
15. `knowledge_state`：真相 / 江湖认知 / 主角认知 / 敌方认知
16. `versions[]`：真本 / 残篇 / 伪本 / 改良本差异与风险
17. `hooks[]`：剧情钩子
18. `stats`：战力曲线、代价曲线、平衡说明

## 校验规则（`--strict` 下错误返回 2）

- 结构错误：id 非 `mn\d{3}`、必填字段为空、`realm_system.count != len(realms)`、`level` 不连续、境界少于 3、`damage` 七项缺一、招式缺破解或消耗、风险缺救治、关系缺反制、解锁条件缺类型/条件。
- 警告不阻断：残留占位符、残篇/伪本无 versions、核心/禁忌无 penalty、缺 stats、canon_status 为空。

## 写作使用顺序

1. 先写 `realms` 的“境界—杀伤力—代价”表，确认战力不膨胀；
2. 再写 `moves`，每招至少有一个“破解”与一个“消耗”；
3. 写 `risks`、`relations`，把强项和代价配对；
4. 写 `access`、`lineage`、`knowledge_state`，制造信息差；
5. 最后写 `hooks`，把残页、伪本、守护者、叛徒串进主线。

> 所有示例、境界杀伤力均为虚构写作设定，不构成现实训练/搏击指导。
