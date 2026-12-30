# 打斗场景描写拆解（Combat Atlas）· v3.22.1

> 模块 ID：`combat` ｜ 脚本：`scripts/combat_atlas.py` + `scripts/combat_report.py` ｜ 通用词表：`assets/combat-taxonomy.json` ｜ 晋升词表：`assets/combat-learned.json`

## 1. 定位（和已有模块的分工）

`combat` 只拆**打斗场景描写本身**：
- 场景边界、起因、地点、参战人；
- 打斗类型（遭遇战、单挑、围攻、追杀/突围、擂台、伏击、兽战、短冲突/一击制敌等）；
- 节奏拍点（对峙→试探→交手→升级→转折→高潮→余波/收束）；
- 动作链（谁出手、动作类型、目标、兵器、命中结果、伤势）；
- 招式/兵器/能力调用（读取 `martial` 与 `martial-manual` 的专名做匹配，不重复拆设定）；
- 空间舞台、策略信息、胜负与代价；
- 文笔节奏（句长、短句、对白、动作/受击/空间/心理/代价密度）；
- 反例检测（打斗报菜名、战斗流水账、空间缺失、无代价开挂、无余波收束、对白转述打斗）；
- 可迁移套路骨架（按本书场景类型自动归纳，不照搬原句）。

不负责：
- 武学设定/功法秘籍：看 `martial`、`martial-manual`；
- 角色声线/演技矩阵：看 `performance`；
- 宏观爽点/金手指/仇恨链：看 `craft`；
- 全书七参数句法规格：看 `spec`。

## 2. 命令

```bash
# 整书扫描（输出到 <deep-dive>/combat/）
python -X utf8 scripts/deep_dive.py combat scan "<小说.txt或目录>" --out "<deep-dive>"

# 按章 / 类型 / 反例 / 关键词查询
python -X utf8 scripts/deep_dive.py combat query "<deep-dive>" --chapter 12 --type ambush --flag no_space --q 剑 --json

# 人工确认，把跨书提议晋升到全局词表（会改 assets/combat-learned.json 并提升 version）
python -X utf8 scripts/deep_dive.py combat promote "<deep-dive>" --kind local_action --term "撞飞" --confirm

# 反馈写入（由 evolve.py 统一管理）
python -X utf8 scripts/evolve.py record "<deep-dive>" --module combat --kind accept --target combat_0003 --note "动作链准确"
python -X utf8 scripts/evolve.py record "<deep-dive>" --module combat --kind reject --target no_space --note "误报，原文已交代空间"
```

## 3. 输出文件（全部在 `<deep-dive>/combat/`）

| 文件 | 内容 |
|---|---|
| `combat-map.json` | 全量结构化数据：summary、metrics、patterns、scenes（含动作链/拍点/证据句/反例/指标）、self_learning、gaps |
| `combat-map.md` | 可读报告：类型分布、基准、模板、反例、全部场景索引、高置信样例、自学习与缺口 |
| `combat.html` | 自包含交互报告：筛选/搜索、详情卡、反例与晋升提议 |
| `combat-brief.md` | 给 `coach write-brief` 用的紧凑参考 |
| `scenes.jsonl` | 每场一行完整 JSON，便于二次处理 |
| `combat-local.json` | 本书自识别/人工补充的本地词（L2），不污染通用词表 |
| `proposals.json` | 跨 ≥3 本书复现的本地词晋升提议（需人工确认） |
| `cards/combat-card.template.json` | 人工卡模板 |

## 4. 自识别与自动进化

### 4.1 三层词表（通用层零专名）
- **L0 通用层** `assets/combat-taxonomy.json`：动作/受击/兵器/空间/身体/速度/拟声/结果/场景类型/节奏拍点/反例规则/非打斗语境过滤；**不写任何人物名、地名、功法名、专属货币或原作梗**。
- **L1 跨书晋升层** `assets/combat-learned.json`：只有跨 ≥3 本书复现、且人工 `promote --confirm` 的本地词才进入。
- **L2 单书层** `<deep-dive>/combat/combat-local.json`：本书新发现的动作词/拟声词、人工新场景类型；单书特有留在本书层。

### 4.2 自识别
1. 段落候选打分：动作词 + 受击/身体/位移/速度共现才判打斗；过滤“打算/打开/刺激/挑战”等非打斗复合词；专业/医疗语境（针灸/针刺/进针/行针/患者/处方等）须与 `combat_context_cues` 对账——无真实冲突线索才排除，有保镖/偷袭/缩了回来/失去战斗力等冲突线索的针具制敌仍识别；否定/悔恨/假设（`non_action_cues`，如“恨不得给自己一巴掌”）按非实际动作排除。
2. 场景切分：连续候选段合并，允许 1 段短对白/拟声桥接；吸收 1 段对峙/余波承接；过短的纯余波碎片不成场景。新增“短冲突”单段规则：候选段自身 ≥2 动作词 + ≥1 受击/结果词 + 身体落点或强结果词（`micro_strong_cues`）+ 分数 ≥4.5 + ≥20 字（用于巴掌/耳光/针具制敌/一脚踹飞），且不能用吸收的前后文凑条件。
3. 场景内识别：参战人（`characters`）、地点（`world`）、招式/功法（`martial`/`martial-manual`）、兵器（命中词频）。
4. 场景类型：优先线索词；无线索时按识别到的参战人数回退到 一对一/多人混战/遭遇战。
5. 节奏拍点：先按拍点线索词定位，缺失的关键拍（试探/交手/高潮/收束）只用动作/受击位置做结构补拍，并标注 `source: "structure"`，不伪装成原文明确写出的拍点。
6. 本书本地词自动发现：高复现（≥3 次且跨 ≥2 章）的动作词/拟声词自动写入 `combat-local.json`，并在下次扫描参与识别。

### 4.3 反馈与晋升闭环
- 人工用 `evolve.py record --module combat` 记录 accept/reject；扫描时读取 `_forge/feedback.jsonl` 生成 `confirm_rate`：
  - 同一 target ≥2 条且确认率 <0.5 → `needs_review`；
  - ≥2 条且确认率 ≥0.85 → `trusted`；
  - 反馈标记回写到场景 `review` 与 `proposals.json`。
- 本地词写入 Skill 根目录 `state/combat-ledger.json` 跨书账本；同一 `kind:term` 在 ≥3 本书复现 → `proposals.json` 生成提议，**不会自动修改通用词表**。
- 只有人工执行 `promote ... --confirm` 才写入 `assets/combat-learned.json`，并提升其 `version`、记录来源书与时间，可随仓库版本回滚。

## 5. 人工卡（`combat/cards/*.json`）

复制 `cards/combat-card.template.json` 改任意文件名放回 `combat/cards/` 后重跑 scan：

- 覆盖：`chapter` + `paragraph_start/end`（或 `scene_id`）+ `type` / `participants` / `location` / `outcome` / `note`；
- 强制新增：加 `"force": true`（段落没有被自动识别为场景时，按指定段落建立人工场景）；
- 排除误报：加 `"exclude": true`（删除与指定段落重叠的自动场景）。

人工卡场景 `confidence` 记为 `manual`，`source` 记为 `manual_card`；不会被自动覆盖掉。

## 6. 反例规则（自动提示，需人工复核）

| id | 名称 | 触发规则（简介） |
|---|---|---|
| `move_listing` | 打斗报菜名 | 兵器/招式名密集，但受击结果和空间锚点少 |
| `action_log` | 战斗流水账 | 动作连打，但无受击结果/代价/对白/余波 |
| `no_space` | 空间缺失 | 字数 ≥120 且无方位/距离/地形等空间锚点 |
| `no_cost` | 无代价开挂 | 爆发/杀招/多门功法后获胜，但没有消耗、伤势或后果 |
| `no_aftermath` | 无余波收束 | 没有余波/胜负结果/后续影响 |
| `dialogue_retelling` | 对白转述打斗 | 对白占比 ≥80% 且场景较短（<160 字）、动作词 ≤3，缺现场动作/空间/结果 |

## 7. 已知边界

- 自动识别基于词表与位置规则，**不保证 100% 精准**；低置信场景与反例提示要人工复核，误报用人工卡 `exclude` 或反馈 `reject` 处理。
- 医疗/专业语境与冲突线索是词表对账而非语义理解：同段既有治疗术语又有冲突线索时优先按打斗候选，再由人工复核。
- 短冲突类型 `subdue` 只覆盖“动作—结果”完整的小场景；纯对白威胁、回忆转述、拥抱/拍肩等非敌对接触不保证识别。
- 招式/功法字段依赖 `martial`/`martial-manual` 已有专名；未跑这些模块时为空，不补造。
- 战斗类型里的“可迁移套路”当前以类型模板 + 常见节拍/动作/结局归纳，未做语义聚类；跨书打斗风格基准库留待后续版本（P2）。
- 反馈只作用于本书报告标记与跨书提议状态，不会自动改写原书/写作项目正文。