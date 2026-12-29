# 25 · 陪练跨模块闭环、项目健康与导航自检（v3.11）

> 适用：`novel-style-forge v3.11+`。解决“模块各自生成，但入口不通、陪练只接风格、报告过期没人提醒”的问题。

## 1. 版本口径（双字段）

- **Skill 发行版本**：根目录 `VERSION`（如 `3.11.0`）、`SKILL.md` 标题、`README.md` 徽章、`CHANGELOG.md` 顶部必须一致。
- **脚本模块版本**：各 `scripts/*.py` 内 `VERSION` 表示该模块的功能版本，可独立演进（例如 `identity_atlas.py` 仍为 `1.0`、`character_atlas.py` 仍为 `2.8`）。报告页脚的 `vX.Y` 是模块版本，不要求等于 Skill 发行版本。
- 每次发版：更新 `VERSION`、`SKILL.md` 的 `vX.Y`、`README.md`、`CHANGELOG.md`、`docs/DIRECTORY_STRUCTURE.md`；改到核心脚本时同步其 `VERSION`；跑 `preflight_check.py`。

## 2. 总入口补链与孤儿页面

- `entity_index.py` 的模块卡支持 `sub_links`：主卡可带子报告（敌方系统卡、百艺 24 类总纲、300 字验货样例），主卡用 `div.card > a.card-main` + 子链，禁止 `<a>` 嵌套 `<a>`。
- `author-profile.html`、`health/health-report.html` 作为独立卡片；所有存在的报告都必须能从 `deep-dive/index.html` 一跳进入。
- `project check` 新增孤儿页面检测：存在 HTML 但没有任何页面链接到它 → 列 `[孤儿]`；`--strict` 下失效链接或孤儿页任一存在即返回 2。
- `project_space.ensure_nav_links()` 给 `deep-dive` 下所有报告页幂等追加底部关联导航（项目总览 / 仿写陪练 / 项目健康），由 `deep_dive.py` 在 `guard_links()` 前调用。

## 3. 模板字段跨模块汇聚

- `characters/cards*.json` 中的 `costume_profile` 与 `world/cards*.json` 中的 `species_optional` / `social_ladders_optional` 是可选扩展；`identity_atlas.py` 会自动读取并合并进 Identity 图谱（`merged_from=characters/cards|world/cards`），不再“填了不出报告”。
- `character_atlas.py` 在人物卡展示 `costume_profile`；`world_atlas.py` 在世界报告展示 `species_optional` / `social_ladders_optional`；原模块卡仍是正表。

## 4. 仿写陪练跨模块闭环

- `coach init` / `coach brief` 生成写前约束包 `coach/write-brief.{json,md}`，汇总：七参数目标、角色声线/OOC 禁区、剧情弧与未回收伏笔、世界地点势力、设定模式/种族/阶层/服化道、武学百艺代价、装备货币、最近门禁；缺失模块自动跳过并记录在 `modules`。
- `coach review` 在原有七参数、300 字验货、原文重合、专名避让基础上，新增跨模块检查 `module_checks`：
  - `characters` + `performance`：命中禁用句/OOC 禁区 → `warn`（计入需修改）；信物缺失 → `info`。
  - `identity`：设定模式与服装词跨时代穿帮 → `warn`。
  - `martial` / `arts`：出现原书武学/百艺名时提示核对代价/条件 → `info`。
  - `plot`：命中未回收伏笔关键词 → `info`。
  - `systems`：异题阶段出现原书装备名 → `warn`，原题阶段 `info`。
  - `gate`：最近章节门禁异常只作上下文提示，不替代正式章节提交前重跑 `gate_audit.py`。
- 自动检查是线索，不伪装成确定性结论；`warn` 才影响 verdict，`info` 只提醒。
- `coach-map.html` 显示接入模块、写前约束包入口、逐阶段进度与复盘链接、评审历史与分数趋势（内联 SVG）；各主模块页由导航注入提供“🎯 仿写陪练”入口。

## 5. 项目健康总览（`deep_dive.py health`）

- 输出 `health/health-report.{json,md,html}`，并自动刷新总入口与导航。
- 状态：`已生成` / `缺 JSON` / `缺 HTML` / `缺失`；过期：源小说比报告新，或上游模块 JSON 比下游新超过 6 小时。
- 列出模块依赖、建议重跑顺序（按 `book_scan → characters/world → identity → martial/arts → spec → coach` 优先级）、孤儿页面与失效链接。
- 上游模块改完后，用 `deep_dive.py coach brief <deep-dive>` 刷新写前约束包。

## 6. 验收

```powershell
python -X utf8 scripts/preflight_check.py
python -X utf8 scripts/deep_dive.py index "<项目>\deep-dive"
python -X utf8 scripts/deep_dive.py coach brief "<项目>\deep-dive"
python -X utf8 scripts/deep_dive.py health "<项目>\deep-dive"
python -X utf8 scripts/deep_dive.py project check "<项目>" --strict
```

验收口径：`preflight_check.py` 0 错；`project check --strict` 返回 0（失效链接 0、孤儿页 0）；`write-brief.md` 含已接入模块清单；至少一轮 `coach review` 有 `module_checks` 字段；`coach-map.html` 能看到评分趋势与复盘链接。

## v3.12 能力单元与敌方候选接入

- `coach brief` 读入 `enemies/candidates.json` 与 `martial-manual/manual-units.json`，写前包新增能力单元与敌方候选摘要；写后 `module_checks` 对触达名称给 info 提示。
- `entity_index` 新增实体类型 `enemy_actor` / `adversarial_relation` / `capability_unit`；`health_report` 以 optional 方式纳入 `capability_units`（旧试点未生成时不计缺失）。

## v3.13 证据包与禁止推断护栏（P0）

- `evidence_pack.py` 统一证据角色：`decision(5) > dialogue(4) > inner(3) > narration(2) > cooccurrence(1)`。
- `enemies prepare` 输出 `plan/evidence-pack.md` 与 `inputs/*-evidence.md`，单候选文本≤12 条/≤2500 字符，并附 `forbidden_inferences`（禁止泛称当实体、单次共现判敌、旁白当知情、爽点当降智、无证补代价等）。
- `manual scan` Top15 半自动卡每张附 `cards/*-evidence.md`（≤8 条/≤1400 字符），缺失字段写“原文未提及”，推断标“编辑推测”。
