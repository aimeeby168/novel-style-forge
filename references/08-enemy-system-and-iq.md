# 08 · 敌方/对手系统与行为智商审计

> 目的：拆一本书时，不只拆主角怎么赢，也拆**对手为什么能构成威胁、为什么失败、失败是否靠作者降智**。输出用于学手法，不用于贴标签或搬运桥段。

## 1. 设计来源与原则

- 吸收 GitHub 同类项目的反派结构字段：world_diagnosis（世界诊断）、desired_order（想建立的秩序）、valid_grievance（成立的不满）、core_motive（核心动机）、competence（能力）、code（底线）、humanity_window（人性窗口）、protagonist_mirror（主角镜像）、irreconcilable_point（不可兼容点）、escalation_logic（升级逻辑）、victory_world（胜利后的世界）。
- 三条铁律：
  1. **可理解 ≠ 可原谅**：悲惨过去不能自动抵消主动伤害。
  2. **反派要有不依赖主角存在的目标与计划**：不是只在主角出现时才行动。
  3. **失败应来自自身逻辑的代价**，而不是突然降智；如果确实降智，记录证据与代价，不写“蠢/弱智”。

## 2. 命令

```powershell
$env:PYTHONIOENCODING='utf-8'
$S = "<skill_dir>\scripts"
$P = "<项目目录>"
$SRC = "<对标文件或目录>"

# 2.1 敌方候选扫描（标题敌意词 + 势力/人物正则 + 全文敌意窗口 + 套路信号）
python -X utf8 "$S\deep_dive.py" enemies scan $SRC --book-map "$P\book-map\book-map.json" --out "$P\deep-dive" --max-candidates 15

# 2.2 生成取证包（输入 txt / 模板 / 评分规则 / 提示词 / 计划）
python -X utf8 "$S\deep_dive.py" enemies prepare $SRC --book-map "$P\book-map\book-map.json" --out "$P\deep-dive" --count 11

# 2.3 写卡后聚合敌方系统 + 行为智商报告
python -X utf8 "$S\deep_dive.py" enemies aggregate "$P\deep-dive" --strict

# 2.4 只重算 IQ 报告（改了 iq_audit / dumb_moments 后）
python -X utf8 "$S\deep_dive.py" enemies iq "$P\deep-dive" --strict
```

- `--names "天龙会,清阳宗,..."`：手动指定候选，覆盖自动排序；`--exclude "误报A,误报B"`：排除误报。
- 自动候选默认门槛：`score >= 15 且 occurrences >= 3`；手动 `--names` 必保留。门槛只过滤标题碎片（如“为什么要帮”“种国家”），**不代表高分候选就一定是反派**。
- `scan` 产物：`deep-dive/enemies/candidates.json`、`candidates.md`；`prepare` 产物：`enemies/plan/`（`selected.json`、两张模板、`iq-rubric.json`、`enemy-plan.md`、`prompt-enemy.md`）与 `enemies/inputs/`（每候选一份 txt + 系统材料）。

## 3. 目录与产物

```text
deep-dive/enemies/
├── candidates.json / candidates.md
├── plan/
│   ├── selected.json
│   ├── enemy-card.template.json
│   ├── enemy-system.template.json
│   ├── iq-rubric.json
│   ├── enemy-plan.md
│   └── prompt-enemy.md
├── inputs/                          # 候选证据包（≤30 字摘录、章节号、上下文）
├── cards/<名称>.json                # 单反派/对手卡（真读输入后写）
├── system/<名称>.json               # 敌方系统卡：阵营、阶梯、战法矩阵、升级线
├── enemy-system.json / .md / .html  # aggregate 聚合
└── iq-report.json / .md / .html     # 行为智商报告（aggregate 或 iq 生成）
```

## 4. 单卡字段（`enemy-card.template.json`）

- 基础：`id`、`name`、`aliases`、`type`（person/faction/rule/unknown）、`tier`（终极反派/卷BOSS/单元反派/灰色对手/规则型压迫/舆论型/其他）、`faction`、`first_appearance_chapter`。
- 动机与结构：`world_diagnosis`、`desired_order`、`valid_grievance`、`core_motive`、`wound`、`fear`、`resources`、`methods`、`competence`、`code`、`humanity_window`、`protagonist_mirror`、`irreconcilable_point`、`escalation_logic`、`victory_world`、`ending`、`function_in_plot`。
- 声线：`voice.register / sentence_style / tics / threat_style / plea_style / sample_lines`。
- `iq_audit`：见第 6 节。
- 证据：`learnable_techniques`、`evidence_quotes`（每句 ≤30 字，带章节号与“证明了什么”）、`do_not_copy`、`confidence`（high/mid/low）。

## 5. 系统卡字段（`enemy-system.template.json`）

- `enemy_ladder`：敌方阶梯（层级 / 敌方名单 / 章节范围 / 施压方式）。
- `factions`：阵营/势力（目标 / 资源 / 首领 / 内部矛盾 / 与主角关系）。
- `tactics_matrix`：敌方战法 → 例子 → 主角反制 → 作者态度。
- `escalation_timeline`：章节 → 事件 → 敌方动作 → 主角应对。
- `shared_weaknesses`：阵营共同弱点 / 结构性矛盾。
- `system_iq_audit`：阵营协同 / 信息共享 / 长期计划 / 风控 / 组织学习。
- `learnable_techniques`、`do_not_copy`、`confidence`。

## 6. 行为智商/决策质量评分（不是现实 IQ）

**口径**：只衡量虚构角色在文本中的决策表现，不评价真实人物，也不是现实智商测验；分数低只说明作者可能把对手写降智了。

- 个人 8 维（1–5 分，加权平均 ×20 = 0–100）：
  - 信息利用 `info_use` 15%
  - 计划与后手 `planning` 15%
  - 风险控制 `risk_control` 15%
  - 学习与应变 `learning` 10%
  - 识人/读对手 `reading_opponent` 15%
  - 情绪控制 `emotional_control` 10%
  - 资源调度 `resource_management` 10%
  - 撤退/止损 `exit_discipline` 10%
- 阵营 5 维（各 20%）：协同 `coordination`、信息共享 `intel_sharing`、长期计划 `long_term_planning`、风险控制 `risk_control`、组织学习 `adaptation`。
- 等级：S ≥ 90，A ≥ 80，B ≥ 65，C ≥ 50，D < 50。
- 降智风险：`high`（高影响降智点 ≥ 2 或总分 < 50）；`mid`（高影响 = 1 或总分 < 65）；`low`（其余）；`unknown`（无有效评分）。
- `dumb_moments` 类型：`ignores_known_info` 忽略已知信息、`no_backup` 无后手、`sudden_mercy` 关键时心软、`arrogant_explains` 胜券在握还解释/炫耀、`solo_trap` 放弃优势单独赴局、`forgets_power` 忘记自身资源、`underestimates_repeatedly` 被同一招反复骗、`holds_idiot_ball` 强行送人头/队友降智、`no_retreat` 不撤退/不止损、`misreads_loyalty` 误判忠诚/内耗、`other`。
- 每条降智点必须有：章节号、`type`、`evidence`（≤30 字）、`impact`（high/mid/low）、`why`（为什么算降智）。
- 必须同时填 `counter_evidence`（他/阵营做对了什么），防止只挑黑点；没有反证时诚实留空并在复核中说明。
- 自动信号（“没想到/竟然/跪下/脸色一变”等）只作**待审线索**，不等于降智；必须人工回到原文看信息、资源与决策链。

## 7. 写卡与复核

- 每批 2–4 个候选，先读 `inputs/<候选>.txt`，再写 `cards/<名称>.json`；整本系统认知写 `system/<名称>.json`。不确定的字段填 `null` 或空数组，不编。
- 定级前先确认候选站哪边：候选可能是主角、别名、被主角打脸的人或误报；不能直接把候选贴成反派。
- 人工复核 8 问：他是否知道关键情报却不用？计划失败时有没有备用方案？能赢时是否因解释/炫耀/心软放走主角？是否忘记自身资源/规则保护？是否被同一招骗两次以上？失败来自自身逻辑还是作者突然降智？阵营内部是否信息不共享、抢功甩锅？去掉“反派”标签后行为还成立吗？
- `aggregate --strict` / `iq --strict` 在缺卡、坏卡、无有效卡时返回 2；HTML 报告不依赖按视口触发的淡入，手机端直接可见。

## 8. 禁止事项

- 不写“蠢/弱智/脑残”等标签，写“忽略了什么信息、少了什么后手、付出什么代价”。
- 不把隐含作者/文本内角色分析成作者现实人格或智商。
- 不整段抄原文；`do_not_copy` 只记独特设定/桥段的位置与原因。

## v3.12 敌方发现—取证—聚合（enemy_discovery v3）

- `enemies scan`：多信号候选（known/旧候选/原始文本模式），主角/别名排除，盟友单列到 `allies.json`，其余写 `candidates.json/rejected.json`；`facets` 与置信度只是线索。
- `enemies prepare` 生成取证包；`aggregate` 输出 `enemy-system.json`、`ladder.md`、`relations.json`、`decision-episodes.json` 与行为智商；`query/check` 用于写前/写后检查。
- 极端行为智商分数必须绑定决策事件，否则标 `evidence_insufficient=true`。
