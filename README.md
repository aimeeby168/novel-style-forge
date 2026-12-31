# 《AI短中长篇小说文风深度拆解仿写人味工具Skill软件》

> 📌 **目前对仙侠类小说友好，其它类型后续增加。**

> **novel-style-forge · v3.23.0**  
> 一套面向中文网络小说的本地化 AI Agent Skill：把“拆文风、学写法、建档案、受控仿写”变成可复核、可回溯、可复用的工程化流水线。

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](https://www.python.org/)
[![Version](https://img.shields.io/badge/version-3.23.0-orange.svg)](VERSION)
[![No Dependencies](https://img.shields.io/badge/dependencies-stdlib--only-brightgreen.svg)](#环境要求)

---

**版本亮点（按 SemVer 严格降序，最新版本置顶；发版时新条目插入顶部，禁止追加到底部）**

> **v3.23.0 拆解流水线运行治理（三省六部）**：新增 `pipeline.py`（DAG 计划 `plan / run / resume / status`，默认 21 个自动扫描模块，并发 1–4 默认 2，超时/重试，失败阻塞传播，统一收尾 index + audit）、`run_ledger.py`（运行账本 `_ops/execution-ledger.jsonl`、每模块日志、项目锁、交接卡、状态文件，北京时间）、`ops_audit.py`（统一运行审计 `audit/run-audit.{json,html}`：模块最后状态/期望产物契约/源指纹/交接卡/健康摘要）与 `assets/pipeline-defaults.json`；`deep_dive.py run/audit` 可直接转发；直接运行模块也写账本/日志并持锁；支持断点续跑、失败交接卡自动清理、流水线自锁不误报、审计页不计孤儿页；详见 `references/34-pipeline-and-audit.md`。
>
> **v3.22.2 README 版本亮点降序规范 + 读者体验进总览**：新增 `preflight_check.py` 自动校验 README 顶部版本亮点区：按 SemVer 严格降序、最新版本与 `VERSION` 一致、同一版本不得重复；同步更新 `docs/GITHUB_STANDARD.md` 与 `docs/RELEASE_CHECKLIST.md` 的发版规则。同版本内增补：`retention.py` 升 v1.1 新增 `report` 子命令（`python scripts/retention.py report <项目> [--out <dir>]`），把逐章体检汇总成 `retention-map.html` 总览页（六格统计 + 全章追读指数走势条 + 逐章表），并在模块注册表新增 `retention`「读者体验·追读体检」卡片，至此读者体验不再是「只出 md、总览里看不见」的隐形模块。
>
> **v3.22.1 短冲突与专业语境**：`combat-taxonomy` 升至 v1.1，加入 `combat_context_cues` / `non_action_cues` 与 `subdue` 短冲突/一击制敌类型，新增银针/金针/手术刀等通用兵器、脸/手臂等身体落点、室内空间与结果词；医疗/针灸语境须无冲突线索才排除，解决医题材“针灸治疗误报、银针制敌/巴掌漏报”的问题。
>
> **v3.22.0 打斗场景描写拆解（Combat Atlas）**：新增 `combat_atlas.py` + `combat_report.py`（`deep_dive.py combat scan/query/promote`），自动识别打斗场景，拆解类型、节奏拍点、动作链、胜负代价、文笔节奏与反例（报菜名/流水账/空间缺失/无代价/无余波/对白转述）；通用词表 `assets/combat-taxonomy.json` 零专名，单书新动作词/拟声词自动写 `combat/combat-local.json`，跨 ≥3 本书复现才生成 `proposals.json`，人工 `--confirm` 才晋升 `assets/combat-learned.json`；人工卡可覆盖/强制/排除，反馈走 `evolve.py record --module combat`；接入模块注册表、实体索引（`combat_scene`）、健康总览、报告政策与 `write-brief` 7.6。
>
> **v3.21.0 物价与交易拆解 P1（拆解侧经济层）**：新增 `economy_atlas.py`（`deep_dive.py economy scan/query`），从对标小说自动抽取货币单位、价格/工价、收入、交易候选、债务赊账与购买力，输出 `economy/economy-map.json`、`economy-map.md`、`economy.html`、`economy-brief.md`、`economy/prices.json`、`economy/transactions.jsonl`；通用词表零专名，未知单位自识别写入本书 `taxonomy-local.json`，人工卡可覆盖；接入模块注册表、实体索引、健康总览、报告政策与仿写陪练写前约束包。
>
> **v3.20.4 零值校验修复**：修复 `number_audit.py` 的 `to_num()` 把数值 0 当空值导致 `expect: 0` 无法计算的问题，改为仅 `None` 视为空；`100 - 20 - 80 = 0` 已作为回归用例通过。
>
> **v3.20.3 读者体验台账拆分**：根部 `读者体验台账.md` 只保留总览表（追读指数/等级/三画像续读分与弃读点/作者判定/补偿债/分章链接）；每章独立 `chapters/第N章-*/读者体验.md`（一句话诊断、八项体检原文证据、三画像冷读、修改动作、作者判定、补偿债）；`retention.py score` 一次刷新总览与各章读者体验。
>
> **v3.20.2 读者体验总览**：`retention.py score` 自动刷新项目根目录 `读者体验台账.md`；与机器账本 `world/retention-ledger.json` 分工，前者供作者一眼看走势，后者供脚本与 `brief`/`evolve` 读取。
>
> **v3.20.1 章后数字/时间核对**：新增 `number_audit.py`，支持 `world/numeric-facts.json` 的算式、禁用写法、正确写法守卫与 60 干支年差校验，产出 `number-audit.md` 与五问核对清单；接入 `forge_assist qa/brief`（口径卡）；修复 `economy_check.py balances` 把派生负债重复计入的问题。
>
> **v3.20.0 物价与记账 P0（写作侧经济层）**：新增 `economy_check.py`；`world/prices.json` 升到 schema v2，新增 `world/economy-journal.jsonl`（append-only 交易流水）与 `world/economy-balances.json`（派生余额/负债）；`chapter_commit` 提交前预检、patch 可带 `economy_transactions` 追加流水并重算余额（快照/回滚包含经济层三文件）；`forge_assist brief` 输出「1.6 物价与账本」、`qa` 输出「3.5 物价与记账」。规则：余额守恒、qty×unit_price=amount、待定价格阻断成交、与 `ledger.json` 变量对账。
>
> **v3.19.1 爽点密度预警**：新增 `LOW_PAYOFF_STREAK`（连续两章 `payoff ≤ 2` 触发，提示下一章补明确小兑现/打脸/资源落袋）；`retention-defaults.json` 增加对应阈值与 `R-PAYOFF-DENSITY` 进化规则，并在跨书统计中识别该信号。
>
> **v3.19.0 追读体检与自我进化**：新增 `retention.py`（`auto/doctor/score/feedback/import/calibrate/evolve`），八项体检加权百分制、红黄灯、补偿债、三画像冷读、番茄后台数据导入与 Spearman 校准、跨书规则 ≥3 本确认晋升；接入 `forge_assist brief/qa/drift` 与 `chapter_commit`。
>
> **v3.18.0 写作助手（forge_assist）**：新增 `brief`（写前包一键组装）、`qa`（章后一键 QA 与改哪几处）、`drift`（文风漂移看板）、`prefill`（六项一致性半自动预填）、`branch`（下一章三选一推演）、`inject`（跨书晋升规则注入）；`ledger.py extract` 从正文抽日期/时间/数字草稿。
>
> **v3.17.1 账本自动接入**：`style_forge.py init` 建项目时自动生成空账本 `world/ledger.json`；`new-chapter` 生成 brief 时自动把 `ledger.render_brief()` 的【写前状态条】贴到标题下（已有则不重复贴）。
>
> **v3.17.0 长篇账本（ledger）**：新增 `scripts/ledger.py`，管理变量加减守恒、倒计时、限额、持有人，支持写前状态条与正文数字对账（含中文数字）；接入 `chapter_commit` 快照/回滚与 `style_forge.py check-state`。
>
> **v3.16.1 全量交付铁律与更新检查**：新增 `coverage_audit.py` 覆盖率硬门禁（未逐条定性返回 1）、`spec verify --placeholder` 占位说明页、`check_update.py` 版本检查（只读公开 Release，不上传本地文本）、`pyproject.toml`；补充服装阶段自动层与门派/武学归属修复；CI 矩阵调整为 Python 3.11/3.13。
>
> **v3.16.0 人情味拆解（自识别 + 自动进化）**：新增 `human_texture.py` / `human_texture_full.py`，L0 通用5手法/4场景/3反例/25格schema + L1题材包 + L2单书自动添加；新手法/新场景/新反例/新称谓/新时间词自动进 L2，反馈调权，跨书复现生成 L1/L0 提议（显式确认才晋升）；接入健康总览、总入口、报告政策与仿写陪练。
>
> **v3.15.1 能力单元单书进化**：能力单元扫描自动读取 `book-profile.json` 题材、`book-lexicon.json` 黑白名单与 `feedback.jsonl` 的 reject/accept/rename，重跑即生效；澄清能力单元与武功秘籍内容框架的区别，总览页占位说明更明确。
>
> **v3.15.0 全局时间线与世界历史**：新增 `timeline` 模块（`timeline_atlas.py`）拆主线阶段、关键节点、演进关系与按故事时间排序的世界历史年表（单列首次揭示章与揭示顺序），接入健康总览、索引、报告政策与仿写陪练写前约束包；通用词表在 `assets/timeline-taxonomy.json`，单书覆盖与反馈走 `book-lexicon.json` + `learn record --module timeline`。
>
> **v3.14.0 去硬编码 · 自动识别 · 可进化**：P0 把书专属白名单/词表移出通用脚本（统一沉淀为 `assets/*-taxonomy.json`，单书词放项目 `_forge/book-lexicon.json`）；新增统一章节解析 `text_structure.py`（中文数字/回/节/卷/篇/Chapter N）与模块注册表 `module-registry.json`；P1 新增 `config_loader.py`、`book_profile.py`（`deep_dive.py profile`）与日期化平台快照；P2 新增反馈闭环 `evolve.py`（`deep_dive.py learn`：record/stats/rank/propose/promote/rollback/eval）与 `tests/gold/` 金标回归。
>
> **v3.12.0 敌方与能力单元**：新增公共发现层、敌方/对抗单元 v2、能力单元 v2（秘籍只是典籍功法子类），`enemies scan/prepare/aggregate/query/check` 与 `manual scan/build --from-scan/query/check` 全链路可跑；跨模块接入 entity_index / health_report / coach / report_policy / preflight。

## 目录

- [效果预览](#效果预览)
- [这是什么](#这是什么)
- [兼容的 Agent 运行环境](#兼容的-agent-运行环境)
- [核心能力](#核心能力)
- [仓库结构](#仓库结构)
- [环境要求](#环境要求)
- [安装](#安装)
- [检查更新](#检查更新)
- [快速开始](#快速开始)
- [功能说明](#功能说明)
- [输出产物](#输出产物)
- [注意事项与边界](#注意事项与边界)
- [提交前检查](#提交前检查)
- [贡献](#贡献)
- [许可证](#许可证)

---

## 效果预览

下面每一张截图，都是一本真实长篇的拆解产物，由本 skill 的自动层直接跑出来，未做美化或二次加工：

> **《强龙神医》**（番茄小说连载，作者小妖）｜3255 章 · 699 万字 · 单个 20.5 MB txt 
> 拆解耗时：全书测绘约 7 分钟，其余模块并发约 20 分钟。**28/28 页都能打开**，没有死链、没有孤儿页；其中 27 页已生成，1 页（300 字验货）是写明补法的占位页，等一份人工试稿再出数。

![拆解项目总览：模块入口与占位状态](docs/preview/qlsn/overview.png)

*总览页模块入口：28 个模块、24 张主卡 + 子报告直达链接，实体索引共 2725 个实体 / 1371 个别名 / 50 个同名组。每张卡都是可点页面：「武功秘籍内容框架」用 30 部真实秘籍出档案页，「物价与交易」「打斗场景拆解」「读者体验·追读体检」是 v3.21–v3.22 新增、已并入总览的三张卡，「敌方与行为智商」「作者画像聚合」以带补卡指引的 0 卡页存在，「300 字验货样例」挂在「七参数规格卡」卡下并标注**（占位）**，点进去是补法说明页——占位页仍可点，所以点任何卡片都不会 404*

![武功秘籍档案卡：境界—杀伤力—代价三联表](docs/preview/qlsn/martial-manual.png)

*武功秘籍档案卡：`manual build --input` 吃一份秘籍 JSON，出 18 项核心字段的档案页。示例书里为 **30 部原文功法**（天极剑经 / 如来神功 / 金刚不坏神功 / 太一皇极经 / 天地玄黄诀 / 万界雷神诀 / 紫雷轰天诀 / 赤明本源经 / 伏天破象功 / 阴阳造化功 / 昊阳神功 / 无上剑典 / 暗狱魔功 / 屠龙诀 / 接引神功 / 万象神功 / 毁灭拳经 / 八九玄经 / 天地剑诀 / 九天剑经 / 无量剑经 / 玄阴神功 / 不死经 / 万仙归圣诀 / 万界至尊功 / 太上皇天经 / 飘渺剑经 / 乱剑诀 / 天宫秘术 / 如来神藏经）共 **99 个境界、64 个招式、63 条风险反噬、70 个剧情钩子**，左侧目录按秘籍 / 门派 / 标签 / 招式检索，右栏逐项给来源与真相、修炼条件与限制、修炼方法、招式破解与消耗、代价反噬、克制关系、门禁传承、四方认知与版本钩子*

> **全量交付，不许抽样**（v3.16.1 起为硬门禁）：秘籍这类“框架/图谱”产出，先把全书候选扫出来，再逐条定性，不允许只取几部好看的交付。示例书扫出 **150 条候选**，结果：出卡 30 条 / 并入已有卡 6 条 / 判非本类 20 条（武技、百艺、篇目名）/ 判噪声 61 条（人名“刘全功”、品阶“天品功”、截句“事半功”之类）/ 已判定待补 37 条（真实功法但本批证据不足以写满 18 字段，原因与批次写进报告）——**判定率 100%**，退出码 0。跑法：

```bash
python -X utf8 scripts/coverage_audit.py manual \
  --source <源书.txt> \
  --inputs <项目>/deep-dive/inputs/martial-manuals.json \
  --verdict <项目>/deep-dive/inputs/manual-coverage-verdict.json \
  --min-count 3 \
  --write <项目>/deep-dive/coverage/manual-coverage.md
```


![全书测绘：3255 章的章节指标与 5 阶段趋势](docs/preview/qlsn/book-map.png)

*L0 全书测绘：章节数 / 有效字数 / 句长 / 对白比 / 套路密度 / 情绪标签 / 第一人称七项指标，5 阶段趋势折线可切换指标，异常章（最长、最短、对白最高与最低）单独列出*

![全书角色图谱：1673 个角色分 S/A/B/C 四层](docs/preview/qlsn/characters.png)

*角色图谱：1673 个角色（S12 / A30 / B1200 / C431）、热度 Top15、S 级深卡带身份线索、年龄变化、提及密度，另有 80 条带证据的关系边与声线样本*

![前 10 章开篇深拆：为什么让人一章接一章点下去](docs/preview/qlsn/opening.png)

*黄金开篇：自动体检 72.8 分（C），六维分（钩子 84 / 回报 45 / 代入 76 / 信息 100 / 节奏 78 / 推进 75），对白与心理两个专项分单列不计入综合，并给出逐章对白统计*

![番茄标签画像：频道、主分类与阶段漂移](docs/preview/qlsn/tags.png)

*番茄标签画像：男频 90.2 vs 女频 56.7、主分类候选打分（都市修真 92.1 / 传统玄幻 84.9 / 东方仙侠 66.6 …）、前中后阶段漂移，最后收敛成开书表单草稿*

![人情味拆解：L0 五手法 / 四场景 / 反例命中](docs/preview/qlsn/human-texture.png)

*人情味拆解：16585 条正例线索、T1–T5 手法命中（借物传情 8600 / 口是心非 4808 / 小动作泄密 1997）、四类场景分布、反例命中（情绪说明书 510 处），并支持新手法自动进 L2 单书层*

<details>
<summary><b>另外 21 个功能页面（点开看原图）</b></summary>

| 页面 | 报告内容 | 截图 |
|---|---|---|
| 剧情结构与伏笔账本 | 109 条剧情弧、250 个关键转折、60 条伏笔候选（56 条未回收） | [plot](docs/preview/qlsn/plot.png) |
| 场景表现矩阵 | 情绪×对象×情境的语气/表情/动作候选 + OOC 禁区 | [performance](docs/preview/qlsn/performance.png) |
| 全局时间线 | 主线阶段、关键节点、世界历史年表（故事时间 + 揭示顺序） | [timeline](docs/preview/qlsn/timeline.png) |
| 世界地图与势力 | 65 个地点、50 个势力、边界关系与剧情关联 | [world-map](docs/preview/qlsn/world-map.png) |
| 方位交互地图 | 东南西北分布，点地点看所在地全部角色 | [world-compass](docs/preview/qlsn/world-compass.png) |
| 种族·阶层·服化道 | 四维种族 22、组织阶梯 9、人生/服装阶段 5 段（吴北 3 + 唐紫怡 2，逐条原文取证）与一致性审计 | [identity](docs/preview/qlsn/identity.png) |
| 装备与系统 | 30 件武器、28 件饰品、11 类货币/载体、角色阶段配置 | [systems](docs/preview/qlsn/systems.png) |
| 物价与交易 | 20 种货币单位（元/仙币/两/灵币…）、78 条价格工价、5 条收入、300 条交易候选、6 条债务线索 | [economy](docs/preview/qlsn/economy.png) |
| 打斗场景拆解 | 521 场打斗（遭遇战 272 / 一对一 98 / 短冲突一击制敌 68…）、148 场高置信、253 处反例、文笔节奏分位数基准 | [combat](docs/preview/qlsn/combat.png) |
| 读者体验·追读体检 | 八项体检加权百分制、红黄灯、补偿债与三画像冷读；示例书的 20 章体检走势（当前为自动草稿，0/20 冷读） | [retention](docs/preview/qlsn/retention.png) |
| 武学体系 | 武学 56（含 16 部秘籍卡并入）、门派/势力 24、秘籍载体 37、传承 117、关系 65 与剧情钩子 | [martial](docs/preview/qlsn/martial.png) |
| 能力单元框架 v2 | 能力候选归类、路由与一张图一证据 | [capability-units](docs/preview/qlsn/capability-units.png) |
| 武功秘籍档案卡 | 30 部原文功法、99 境界、64 招式、63 条风险，含来源/限制/代价/克制/门禁/版本钩子 | [martial-manual](docs/preview/qlsn/martial-manual.png) |
| 百艺体系 | 24 类总纲、条目卡、上下游接口与自洽审计 | [arts](docs/preview/qlsn/arts.png) |
| 百艺总纲参考页 | 道—术—艺—杂 24 类设计模式与空白设定表 | [arts-taxonomy](docs/preview/qlsn/arts-taxonomy.png) |
| 人体经脉 3D 图谱 | 医武双轨、20 条经脉、362 个经穴、脏腑关系与来源校验 | [meridians](docs/preview/qlsn/meridians.png) |
| 知识领域拆解 | 6 大类学科分布、补课清单、知识→剧情用法 | [knowledge](docs/preview/qlsn/knowledge.png) |
| 七参数规格卡 | 七参数断言 + 数据 + ≤30 字原文短证 | [style-spec](docs/preview/qlsn/style-spec.png) |
| 300 字验货样例 | 未给试稿时的占位页：写清为什么空、怎么补、补完会得到什么、边界在哪 | [verify-300](docs/preview/qlsn/verify-300-placeholder.png) |
| 仿写陪练三阶段 | 同题仿写 → 异题移植 → 参数自查的任务书与进度 | [coach](docs/preview/qlsn/coach.png) |
| 敌方与行为智商 | 8 个敌方候选已取证，单卡待写；行为智商/决策质量审计框架已就位（0 卡状态） | [enemies](docs/preview/qlsn/enemies.png) |
| 敌方系统卡 | 阵营/战法/阶梯的系统卡页，含降智点、关系图与决策事件账本（0 卡状态） | [enemy-system](docs/preview/qlsn/enemy-system.png) |
| 作者画像聚合 | 主观抽卡聚合页：抽样 0 章、有效卡 0 张时的占位形态与补卡指引 | [author-profile](docs/preview/qlsn/author-profile.png) |
| 项目健康总览 | 27/28 已生成 + 1 占位待补、依赖顺序、孤儿页与失效链接（孤儿页 0 / 失效链接 0） | [health](docs/preview/qlsn/health.png) |
| 写作工艺拆解 | 爽点六步活塞、金手指三层、仇恨供应链、关键词首现锚点 | [craft](docs/preview/qlsn/craft.png) |

</details>

> 口径说明：以上全部是**自动层**产物（未写人工卡），页面内统一标注「自动层只是线索，需回原文复核」；报告里的原文证据均为 ≤30 字短引用，不含成段原文。《强龙神医》为公开连载作品，此处仅作方法演示与效果佐证，若权利人认为不妥可联系删除。
>
> **占位说明**：`敌方与行为智商`「敌方系统卡」「作者画像聚合」三页已建立页面与数据结构，但当前是 **0 卡状态**——敌方需要 8 张敌方卡（取证包与 40 条决策事件候选已生成），作者画像需要 40 张章节卡，页面内均写明下一步命令。`武功秘籍内容框架`已不是占位：把原文里能取证的功法写成 `deep-dive/inputs/martial-manuals.json`，**30 部**一次通过 `manual build --input --strict`（99 境界 / 64 招式 / 63 条风险 / 70 个钩子 / 0 错误 0 警告），并用 `coverage_audit.py` 把 150 条候选判定到 100%。
>
> **300 字验货样例只做占位**：它必须针对真实试稿才有意义（逐行标技术动作、算拟合分），没试稿时任何结论都只能编。所以 `spec verify` 新增 `--placeholder`：不给 `--draft` 时只写一页说明（为什么空、怎么补、补完得到什么、边界在哪），页面带 `<!-- NSFORGE:PLACEHOLDER -->` 标记；健康报告把它记成 **占位待补**（不混进「已生成」），总入口仍可点并标「（占位）」。补真实数据只需一条命令：`deep_dive.py spec verify <deep-dive> --draft <试稿.txt>`，占位页会被真报告覆盖。

---

## 这是什么

《短中长篇小说文风深度拆解》是一个可本地运行的 **AI Agent Skill**，面向短篇、中篇、长篇中文小说（尤其番茄小说等网文章节体），提供从全书测绘到逐章写作的全链路工具：

- **拆得清**：全书结构、黄金开篇、角色图谱、场景表现矩阵、写作工艺、世界地图、势力关系、装备/货币/角色阶段、武学体系、敌方 IQ、番茄标签、知识领域。
- **路径不迷路**：按小说名统一建项目文件夹（`<输出根>/<小说名>/book-map` + `deep-dive`），根入口自动跳总览；未生成模块卡片不可点，报告里指向未生成模块的链接自动改回总览、补生成后自动恢复直链。
- **像得有标准**：七参数文风规格卡（源书实测 ± 容差 → 试稿目标区间 + 原文短证）、300 字逐行验货、仿写陪练三阶段（同题仿写 → 异题移植 → 参数自查，不过打回重写）。
- **写得像但不像抄**：蒸馏多文档写作 DNA，通过七道去 AI 味门禁、六项一致性门禁和原创性 n-gram 审计，受控仿写原创章节；所有深拆报告统一带“学与不学 + 版权红线”。
- **管得住**：章节提交/回滚、伏笔矩阵、情感弧线、角色状态、连续性检查、本地 SQLite 检索。
- **可复核**：所有自动结论都附章节与短引文；信息不足标「原文未提及」，推断标「推测/自动判断」，人工确认标「人工确认」。
- **零外部依赖**：全部脚本仅使用 Python 标准库，无需 `pip install`，不读取网络、不上传文本。
- **拆就拆全量**（v3.16.1 起硬门禁）：凡“拆解/整理/框架/图谱”类模块，必须先扫全书候选再逐条定性，不允许只挑几部好看的交付；候选必须 100% 有结论，未出卡的真实条目要写清原因与批次。

> 项目中文名：《短中长篇小说文风深度拆解》  
> 仓库名 / Skill 标识：`novel-style-forge`

---

## 全量交付铁律（v3.16.1）

拆解类工具最容易出的毛病是：扫到了候选，但只挑几条出卡，剩下的悄悄不提，页面看起来“做完了”。这个版本把它改成了硬流程 + 硬门禁。

**四条规矩**

1. **先全量候选**：用后缀正则（经/诀/功/典/术/图/谱/真解…）+ 书名号《》扫全书，按出现次数落一张候选表；不许把 `entity-index.json` 里已有的几条当全集。
2. **逐条定性**：每个候选必须落到五类之一并写理由——出卡 / 并入某卡（别名简称）/ 非本类（武技·百艺·篇目名）/ 噪声（截句·人名·品阶·成语断字）/ 待补（真实但本批证据不足，写明缺什么、排哪一批）。
3. **门禁不许绕**：`coverage_audit.py` 判定率必须 100%，有未判定候选就返回 1，不许提交。
4. **交付带账**：报告与说明必须写“候选 N / 出卡 M / 合并 a / 非本类 b / 噪声 c / 待补 d / 判定率 100%”，待补条目要点名。

**示例书的实测结果**（《强龙神医》699 万字，秘籍模块）

| 候选 | 出卡 | 并入已有卡 | 判非本类 | 判噪声 | 已判定待补 | 未判定 | 判定率 |
|---|---|---|---|---|---|---|---|
| 150 | 30 | 6 | 20 | 61 | 37 | 0 | **100%** |

噪声长什么样：`刘全功`是人物名、`天品功`是品阶、`事半功`是“事半功倍”被截断、`太阴肺经`是经脉名——这些不判掉就会把报告写成垃圾场；判掉才叫“我扫过全量”。

```bash
python -X utf8 scripts/coverage_audit.py manual \
  --source <源书.txt> \
  --inputs <项目>/deep-dive/inputs/martial-manuals.json \
  --verdict <项目>/deep-dive/inputs/manual-coverage-verdict.json \
  --min-count 3 --write <项目>/deep-dive/coverage/manual-coverage.md
# 退出码 0 = 判定率 100%；1 = 还有候选没结论；2 = 参数或文件错
```

---

## 兼容的 Agent 运行环境

不绑平台，也不挑 Agent 品牌。这个 Skill 的本体只有两样东西：一份写给人也给模型看的 `SKILL.md` 操作说明书，和一组只用 Python 标准库的脚本。宿主只要能**读本地文件**、能**执行本地命令**，就能把整套流程跑完——换谁当大脑都行，产物格式、报告页、门禁规则完全一致。

| 宿主 | 接入方式 | 状态 |
|---|---|---|
| **豆包**（Doubao Work / 办公模式） | 把整个目录放进 workspace 的 skill 目录，重启后直接说「拆这本书的文风」 | 已实测：20 万字级到 700 万字级长篇全流程跑通 |
| **WorkBuddy** | 同样采用 skill 目录加载，放入后由对话触发 `SKILL.md` 里的命令语义 | 支持 |
| **DeepSeek Harness** | 两种用法：直接调用 `scripts/deep_dive.py` 等命令行入口，或把 `SKILL.md` 注册为工具说明层 | 支持 |
| **Claude Code / Cursor / 其它 Agent 框架** | 只要有 skill/工具目录或自定义命令机制，按同一份 `SKILL.md` 挂载即可 | 通用兼容 |
| **纯命令行（不用 Agent）** | `python -X utf8 scripts/deep_dive.py <子命令>` 手动逐条执行 | 支持 |

对宿主的实际要求只有四条：

1. **能执行本地命令**（Python 3.11+ 已在 PATH 上）；
2. **能读写本地文件**（要生成拆解项目目录、读原文本）；
3. **能容纳较长上下文或分段读取**（长篇小说建议配长上下文模型，脚本会主动切章、切段，不必一次吞全文）；
4. **不需要联网**（脚本不发起任何网络请求，文本只留在本机）。

不同宿主的差别只在"谁来编排这一串命令"：豆包/WorkBuddy 这类由 Agent 读 `SKILL.md` 自己决定顺序；DeepSeek Harness 这类可以把脚本当工具逐个调；没有 Agent 时，人按 README「快速开始」的顺序手动敲也一样出结果。

---

## 核心能力

| 层级 / 模块 | 命令入口 | 解决的问题 | 主要产物 |
|---|---|---|---|
| **统一项目目录** | `deep_dive.py project init / adopt / check` | 按小说名建 `<输出根>/<小说名>/`，book-map/deep-dive 全放其下；根 index 跳转到 deep-dive 总览；检查/保护导航链接不 404 | `project.json`、`index.html`、`book-map/`、`deep-dive/` |
| **L0 全书测绘** | `book_scan.py scan` | 几十万到几百万字先看结构：章节指标、5 阶段趋势、异常章节、角色出场 | `book-map/book-map.{json,md,html}`、`chapter-metrics.csv` |
| **L1 抽样深拆** | `deep_dive.py prepare / aggregate` | 分层抽 30–50 章真读原文写章节卡，聚合作者底色 | `plan/`、`inputs/`、`cards/`、`author-profile.*` |
| **黄金开篇** | `deep_dive.py opening scan` | 前 N 章为什么吸引人：钩子链、回报节奏、共情、信息控制、对白/心理专项与风险 | `opening/opening-map.*`、`opening-brief.md` |
| **全书角色图谱** | `deep_dive.py characters scan` | 全量角色名录、S/A/B/C 分层、年龄/时间线/技能/行为智商/关系/声线/风险 | `characters/characters-map.*`、`timeline.*`、`relationships.json` |
| **场景表现矩阵** | `deep_dive.py performance scan / query / check` | 情绪×对话对象×情境下的语气、表情、身体、行为、表里反差、OOC 禁区；写前查询与写后检查 | `characters/performance-map.*`、`performance-brief.md`、`performance-card.template.json` |
| **剧情结构与伏笔账本** | `deep_dive.py plot scan / query / check` | 全书剧情弧、关键转折、章节事件、章末钩子、伏笔埋设-回收候选；写前检查前情/伏笔/草稿 | `plot/plot-map.*`、`plot-brief.md`、`foreshadow-ledger.md`、`plot-card.template.json` |
| **写作工艺层** | `deep_dive.py craft scan` | 爽点六步活塞、金手指三层、仇恨供应链、货币轮转、关键词锚点、章节施工蓝图；阈值读题材配置 | `craft/craft-map.*`、`craft-brief.md` |
| **七参数规格卡** | `deep_dive.py spec build / verify` | 把“像不像”落成 7 参数目标区间 + ≤30 字原文短证；300 字逐行验货给技术动作、提醒、改法与拟合分 | `spec/style-spec.*`、`style-spec-brief.md`、`spec/verify/verify-300.*` |
| **仿写陪练三阶段** | `deep_dive.py coach init / brief / review / status` | 写前约束包（角色/演技/剧情/身份/武学/百艺/系统/门禁）+ 同题仿写 → 异题移植 → 参数自查；写后跨模块提示，`warn` 计入需修改，`--strict` 非通过返回 2；页面显示进度与分数趋势 | `coach/coach-map.*`、`coach/write-brief.*`、`coach/reviews/stage-N-round-R.*` |
| **项目健康总览** | `deep_dive.py health` | 模块状态/缺 JSON/HTML/源或上游过期提醒、依赖关系、建议重跑顺序、孤儿页与失效链接 | `health/health-report.{json,md,html}` |
| **拆解流水线与运行审计（v3.23.0）** | `deep_dive.py run` / `pipeline.py run/resume/status`；`deep_dive.py audit` / `ops_audit.py audit` | DAG 拓扑并行（默认并发 2、上限 4）、超时重试、项目锁、运行账本与逐模块日志、失败交接卡、断点续跑；统一审计模块最后状态/产物契约/源指纹/健康摘要 | `deep-dive/_ops/execution-ledger.jsonl`、`_ops/runs/<run_id>/*.log`、`_ops/handoff/*`、`audit/run-audit.{json,html}` |
| **报告政策统一注入** | `deep_dive.py` 自动 / `deep_dive.py policy` | 所有深拆 HTML/MD 追加“✅ 可以学 / ⚠️ 不要学 / 🚫 版权红线”，幂等；craft 自带政策段自动跳过 | 政策段标记 `POLICY_SECTION_START/END` |
| **题材阈值配置** | `style_thresholds.py` / `deep_dive.py spec thresholds` | 12 个题材的七参数基线、容差、工艺阈值、陪练阈值，可编辑 | `assets/style-thresholds.json` |
| **世界地图与势力** | `deep_dive.py world scan` | 地域/势力/边界/驻地/架构/核心人物/敌友/地形气候/地标/秘境/密室/宝藏/禁地/剧情关联 + 东/南/西/北交互图 | `world/world-map.*`、`world/world-compass.html` |
| **系统设计** | `deep_dive.py systems scan` | 武器库、饰品系统、货币系统、角色年龄/成长阶段配置对照表；别名归并、颜色变体、设计状态判断 | `systems/system-map.*`、`system-brief.md` |
| **武学体系** | `deep_dive.py martial scan` | 门派/帮派武学、秘籍、传承谱系、功能定位、修炼条件、等级、获取途径、克制、代价反噬、门禁保密、剧情钩子 | `martial/martial-map.*`、`martial-brief.md` |
| **人体经脉 3D 图谱** | `deep_dive.py meridians scan` | 十二正经+奇经八脉 20 条；医武双轨 3D 交互（医学实线/武学虚线/对比）、125 要穴、脏腑关系、GB/T 12346-2021 与 WHO 口径校验 | `meridians/meridians-map.html`、`meridians-map.*`、`meridians-brief.md` |
| **武功秘籍内容框架** | `deep_dive.py manual build` | 18 项核心字段；境界—杀伤力—代价、招式—破解—消耗、风险反噬、克制关系、门禁传承、四方认知、版本与钩子；`--strict` 校验 | `martial-manual/manual-map.*`、`manual-brief.md` |
| **百艺体系（Arts Atlas）** | `deep_dive.py arts scan / taxonomy` | 24 类总纲（四层道/术/艺/杂 × 五域；武学 7 类 + 百艺 17 类）、五要素/不可能三角/品阶锚点/18 条接口/自洽六问；自动扫描+人工卡合并，`--strict` 门禁 | `arts/arts-map.*`、`arts-brief.md`、`arts-card.template.json`、`arts/arts-taxonomy.html` |
| **统一实体索引** | `deep_dive.py index` | 跨模块名称/别名/变体 → ID 对照，项目总入口 HTML，排查同名不同类实体 | `entity-index.json`、`index.html` |
| **全量覆盖率审计**（v3.16.1） | `coverage_audit.py manual` | 扫全书候选 → 与出卡对表 → 判定表逐条定性（出卡/合并/非本类/噪声/待补），**判定率非 100% 返回 1**，防止“只写几部就交付” | `<模块>-coverage.md`、判定表 JSON |
| **L2 专题取证** | `deep_dive.py themes` | 全书专题检索取证，交叉验证抽样结论 | `themes/theme-evidence.*` |
| **敌方与 IQ 审计** | `deep_dive.py enemies scan / aggregate / iq` | 敌方/对手候选扫描、阵营卡聚合、行为智商与决策质量审计 | `enemies/enemy-system.*`、`iq-report.*` |
| **番茄标签画像** | `deep_dive.py tags scan` | 频道/主分类/阅读标签/内容标签候选、阶段漂移、按番茄上限收敛表单 | `tags/tag-profile.*`、`tag-form-fit.md` |
| **知识领域拆解** | `deep_dive.py knowledge scan` | 6 大类学科分布、硬软叙事、补课清单、官方免费参考目录、知识→剧情用法 | `knowledge/knowledge-map.*`、`knowledge-*.md` |
| **写作 DNA 蒸馏** | `writing_dna.py distill` | 自动抽样生成文风基线、语言/结构/视角/视觉 DNA 草稿 | `style/style-profile.json`、`writing-dna.auto.md` |
| **门禁与原创性** | `gate_audit.py` / `originality.py` | 七道去 AI 味门禁、六项一致性、角色 OOC、术语、连续 n-gram 重合审计 | `gate.{md,json,html}`、`originality.*` |
| **章节管理** | `chapter_commit.py` | 提交、回滚、备份、状态、伏笔矩阵、情感弧线刷新 | `status.md`、`commit.json`、`.forge/` |
| **本地检索** | `search_index.py` | SQLite + 中文二元组检索正文/角色/事实/伏笔/摘要/DNA | `.forge/search.sqlite` |
| **短剧流水线** | `shortdrama.py` | 短剧五类 JSON、质量门、分镜表、Seedance/H3 导出 | `adapters/shortdrama/` |

---

## 仓库结构

```text
novel-style-forge/
├── README.md                     # 项目说明（本文件）
├── LICENSE                       # MIT 许可证
├── VERSION                       # 语义化版本号
├── CHANGELOG.md                  # 版本变更记录
├── CONTRIBUTING.md               # 贡献指南
├── CODE_OF_CONDUCT.md            # 行为准则
├── SECURITY.md                   # 安全与隐私说明
├── SKILL.md                      # ★ Skill 主入口与完整工作流（Agent 必读）
├── .gitignore
├── .gitattributes
├── .editorconfig
├── .github/
│   ├── workflows/validate.yml    # CI：语法 / 资源 / 结构自检
│   ├── PULL_REQUEST_TEMPLATE.md
│   └── ISSUE_TEMPLATE/
│       ├── bug_report.yml
│       └── feature_request.yml
├── docs/
│   ├── DIRECTORY_STRUCTURE.md    # 目录与文件详细结构说明（本仓库全量文件）
│   ├── GITHUB_PUBLISH_GUIDE.md   # 上传 GitHub 与发版步骤
│   └── RELEASE_CHECKLIST.md      # 提交前检查清单
├── scripts/                      # 29 个核心脚本 + 仓库自检脚本
│   ├── style_forge.py
│   ├── writing_dna.py
│   ├── book_scan.py
│   ├── deep_dive.py              # 专业模块统一入口
│   ├── opening_audit.py
│   ├── character_atlas.py
│   ├── craft_audit.py
│   ├── world_atlas.py
│   ├── compass_map.py
│   ├── system_atlas.py
│   ├── martial_atlas.py
│   ├── performance_atlas.py      # v3.3 场景表现矩阵
│   ├── plot_atlas.py             # v3.4 剧情结构与伏笔账本
│   ├── style_thresholds.py       # v3.5 题材阈值配置读取/校验
│   ├── style_spec.py             # v3.5 七参数规格卡 + 300 字逐行验货
│   ├── report_policy.py          # v3.5 全报告政策统一注入
│   ├── coach.py                  # v3.11 仿写陪练三阶段 + 跨模块写前包/写后检查
│   ├── health_report.py          # v3.11 项目健康总览：模块状态/过期/孤儿页/依赖与重跑顺序
│   ├── pipeline.py               # v3.23.0 拆解流水线：DAG 调度 / 并发 / 重试 / 续跑 / 交接卡
│   ├── run_ledger.py             # v3.23.0 运行账本 / 项目锁 / 模块日志 / 交接卡
│   ├── ops_audit.py              # v3.23.0 统一运行审计（audit/run-audit.*）
│   ├── project_space.py          # v3.6 按小说名建统一项目文件夹 + 导航保护/检查
│   ├── meridian_atlas.py         # v3.7 人体经脉医武双轨 3D 交互图谱（零依赖 Canvas 3D）
│   ├── manual_forge.py           # v3.10 武功秘籍内容框架：校验与档案卡（境界—杀伤力—代价/招式破解）
│   ├── arts_atlas.py             # v3.10 百艺体系 24 类总纲：自动扫描 + 人工卡合并 + 五域矩阵/接口/自洽审计
│   ├── identity_atlas.py         # v3.10 种族·阶层·人生阶段·服化道图谱：四维种族/组织阶梯/服装阶段/一致性审计
│   ├── entity_index.py
│   ├── enemy_audit.py
│   ├── tag_profile.py
│   ├── knowledge_map.py
│   ├── gate_audit.py
│   ├── originality.py
│   ├── chapter_commit.py
│   ├── search_index.py
│   ├── shortdrama.py
│   ├── coverage_audit.py         # v1.0 全量覆盖率审计：候选→判定表逐条定性，判定率非 100% 返回 1
│   └── preflight_check.py        # 仓库提交前自检
├── references/                   # 22 份按需加载的方法论手册
│   ├── 01-github-capability-map.md
│   ├── 02-style-analysis.md
│   ├── 03-role-engine.md
│   ├── 04-narrative-continuity.md
│   ├── 05-deai-and-validation.md
│   ├── 06-prompt-templates.md
│   ├── 07-genre-profiles.md
│   ├── 08-enemy-system-and-iq.md
│   ├── 09-tomato-tag-profile.md
│   ├── 10-knowledge-domains.md
│   ├── 11-opening-audit.md
│   ├── 12-character-atlas.md
│   ├── 13-craft-playbook.md
│   ├── 14-world-atlas.md
│   ├── 15-system-atlas.md
│   ├── 16-martial-atlas.md
│   ├── 17-performance-atlas.md
│   ├── 18-plot-atlas.md
│   ├── 19-style-spec-and-coach.md
│   ├── 20-project-workspace.md
│   ├── 21-meridians-and-3d-body.md
│   ├── 22-martial-manual-framework.md
│   └── 23-arts-atlas.md
│     ├── 24-costume-identity-lifecycle.md # v3.10 种族·阶层·人生阶段·服化道连续性
│     └── 25-coach-integration-and-health.md # v3.11 陪练跨模块闭环/健康总览/双版本口径
└── assets/
    ├── lexicons.json             # AI 套路词表
    ├── genre-profiles.json       # 12 套题材画像
    ├── tomato-tags.json          # 番茄男频/女频标签清单与上限
    ├── tomato-tag-lexicon.json   # 番茄标签同义词/语境词库
    ├── knowledge-domains.json    # 知识领域词库
    ├── knowledge-sources.json    # 官方免费参考目录
    ├── style-thresholds.json     # v3.5 题材阈值配置（七参数/工艺/陪练）
    ├── meridians-data.json       # v3.7 人体经脉数据（20 经 / 125 个 3D 要穴 / 医武双路线）
    ├── martial-manual-template.json # v3.10 武功秘籍空白模板（18 项核心字段）
    ├── martial-manual-example.json  # v3.10 武功秘籍原创示例《玄河九转诀》
├── arts-taxonomy.json            # v3.10 百艺体系 24 类总纲（四层×五域/五要素/品阶/接口）
├── arts-carrier-template.json     # v3.10 百艺载体模板（丹方/阵图/符谱/曲谱等）
├── costume-card.template.json     # v3.10 服化道与角色阶段卡模板
├── identity-card.template.json    # v3.10 种族·阶层·人生阶段卡模板
    ├── project-template/         # 新小说项目模板
    └── shortdrama-template/      # 短剧五类 JSON 模板
├── examples/
│   └── martial-manual/         # v3.10 示例产物：manual-map.html / .md / .json、manual-brief.md
```

> 原则：**Skill 目录只放可分发内容**。不要提交小说原文、拆解试点产物（`book-map/`、`deep-dive/`、`chapters/`）、个人配置、`.env` 或任何密钥。
>
> 每个文件的职责、读取顺序与运行时产物目录，见 **[docs/DIRECTORY_STRUCTURE.md](docs/DIRECTORY_STRUCTURE.md)**。

---

## 环境要求

- **Python 3.11+**（CI 覆盖 3.11 与 3.13；仅使用标准库。3.9 已于 2025-10 EOL，GitHub Actions 镜像也不再提供）
- 操作系统：Windows / macOS / Linux
- 文件编码：UTF-8（Windows PowerShell 建议加 `-X utf8`）
- 无第三方依赖，无需联网、无需数据库服务

---

## 安装

### 方式 A：作为 Agent Skill 使用（推荐）

1. 克隆仓库：

```bash
git clone https://github.com/<your-name>/novel-style-forge.git
```

2. 把整个 `novel-style-forge/` 目录放入你的 AI Agent Skill 目录，例如：

```text
# 通用 Agent（以实际宿主为准）
~/.agents/skills/novel-style-forge/

# 豆包 / workspace 模式示例
<workspace>/.user_skills/novel-style-forge/
```

3. 重启或刷新 Agent，让它读取 `SKILL.md`；之后直接说：

> 帮我拆解这本小说的文风，先做全书测绘和角色图谱。

### 方式 B：直接本地运行脚本

```bash
cd novel-style-forge
python -X utf8 scripts/deep_dive.py --help
python -X utf8 scripts/preflight_check.py
```

> 所有脚本都支持从任意工作目录执行，不依赖当前路径。

---

## 检查更新

全仓库只有 `scripts/check_update.py` 会联网，而且必须显式调用；拆解、扫描、自检的默认路径全部离线。

```bash
python -X utf8 scripts/check_update.py            # 本地 vs 最新 Release，人类可读
python -X utf8 scripts/check_update.py --json      # 机器可读，供自动化解析
python -X utf8 scripts/check_update.py --quiet     # 静默：有新版本才 exit 1，适合挂定时任务
python -X utf8 scripts/check_update.py --force     # 忽略缓存，立即联网
python -X utf8 scripts/preflight_check.py --check-update   # 自检跑完后顺带查一次
```

- **只打一个接口**：`GET /repos/aimeeby168/novel-style-forge/releases/latest`，只读取公开版本号，不上传任何本地文本、小说内容或统计信息。
- **缓存 24 小时**：结果写 `.forge/update-check.json`，`--ttl 6` 可改有效期；未登录的 GitHub API 限 60 次/小时，走缓存完全够用。
- **退出码**：`0` 已是最新 / `1` 有新版本 / `2` 检查失败（离线、限流、404），脚本不会因为联网失败而谎报"已是最新"。
- **更新方式**：git 安装用 `git -C <skill 目录> pull`；zip 安装下载对应 Release 的 `novel-style-forge-vX.Y.Z.zip` 覆盖本目录即可（`VERSION` 与 `SKILL.md` 会一起换）。
- **零代码的提醒**：在仓库页点 `Watch` → `Custom` → 只勾 `Releases`，每次发版 GitHub 会发邮件通知。

---

## 快速开始

以下命令以 Windows PowerShell 为例；macOS / Linux 将 `$S` 改为 `./scripts`、路径改为 `/path/...` 即可。

```powershell
$S = "<项目目录>\novel-style-forge\scripts"
$T = "<你的小说.txt>"
$P = "<受控仿写项目目录>"      # 只写新书时用，style_forge.py init 创建
$D = "<拆解输出根>\<小说名>"   # project init 输出里的 project_dir

# 0.5 拆书第一步：按小说名建统一项目文件夹（book-map/deep-dive 都放这里）
python -X utf8 "$S\deep_dive.py" project init $T --root "<拆解输出根>"

# 0.6 v3.23.0 一键流水线（可选，自动按 DAG 跑默认 21 个扫描模块，失败可 resume）
python -X utf8 "$S\pipeline.py" plan $T --project $D --write
python -X utf8 "$S\pipeline.py" run $T --project $D --concurrency 2
python -X utf8 "$S\pipeline.py" resume $D
python -X utf8 "$S\pipeline.py" status $D
python -X utf8 "$S\ops_audit.py" audit $D --strict
# 也可以等价用统一入口：deep_dive.py run ... / deep_dive.py audit ...

# 1. 初始化写作项目（如果要受控仿写）
python -X utf8 "$S\style_forge.py" init $P --title "我的新书" --genre "都市异能" --purity "神似"

# 2. 全书测绘（L0）
python -X utf8 "$S\book_scan.py" scan $T --out "$D\book-map"

# 3. 核心深拆：开篇 + 角色 + 场景表现 + 工艺 + 世界 + 系统 + 武学 + 经脉
python -X utf8 "$S\deep_dive.py" opening scan $T --book-map "$D\book-map\book-map.json" --out "$D\deep-dive" --chapters 10
python -X utf8 "$S\deep_dive.py" characters scan $T --book-map "$D\book-map\book-map.json" --out "$D\deep-dive" --scope all
python -X utf8 "$S\deep_dive.py" performance scan $T --book-map "$D\book-map\book-map.json" --out "$D\deep-dive\characters"
python -X utf8 "$S\deep_dive.py" craft scan $T --book-map "$D\book-map\book-map.json" --out "$D\deep-dive"
python -X utf8 "$S\deep_dive.py" world scan $T --book-map "$D\book-map\book-map.json" --out "$D\deep-dive"
python -X utf8 "$S\deep_dive.py" systems scan $T --book-map "$D\book-map\book-map.json" --out "$D\deep-dive"
python -X utf8 "$S\deep_dive.py" martial scan $T --book-map "$D\book-map\book-map.json" --out "$D\deep-dive"
python -X utf8 "$S\deep_dive.py" meridians scan --out "$D\deep-dive" --name "书名"
# 百艺体系（24 类总纲 + 自动扫描 + 人工卡）
python -X utf8 "$S\deep_dive.py" arts scan "${TXT:-<原书txt>}" --out "$D\deep-dive" --strict
python -X utf8 "$S\deep_dive.py" arts taxonomy --out "$D\deep-dive"

# 武功秘籍框架（先把模板填到 inputs/martial-manuals.json）
python -X utf8 "$S\deep_dive.py" manual build --input "$D\deep-dive\inputs\martial-manuals.json" --out "$D\deep-dive" --strict

# 4. 七参数规格卡 + 300 字验货 + 仿写陪练（v3.5）
python -X utf8 "$S\deep_dive.py" spec build $T --book-map "$D\book-map\book-map.json" --out "$D\deep-dive"
python -X utf8 "$S\deep_dive.py" spec verify "$D\deep-dive" --draft "<你的试稿.txt>"
python -X utf8 "$S\deep_dive.py" coach init "$D\deep-dive" --topic "同题练笔方向"
python -X utf8 "$S\deep_dive.py" coach brief "$D\deep-dive"
python -X utf8 "$S\deep_dive.py" coach review "$D\deep-dive" --stage 1 --draft "<你的试稿.txt>"
python -X utf8 "$S\deep_dive.py" health "$D\deep-dive"

# 5. 生成统一实体索引和项目总入口（每次模块成功运行会自动重建，可手动补跑）
python -X utf8 "$S\deep_dive.py" index "$D\deep-dive"
python -X utf8 "$S\deep_dive.py" project check $D --strict

# 6. 番茄标签 + 知识领域（可选）
python -X utf8 "$S\deep_dive.py" tags scan $T --book-map "$D\book-map\book-map.json" --out "$D\deep-dive"
python -X utf8 "$S\deep_dive.py" knowledge scan $T --book-map "$D\book-map\book-map.json" --out "$D\deep-dive"

# 7. 写作 DNA 蒸馏 + 立档 + 审计
python -X utf8 "$S\writing_dna.py" distill $T --project $P --label "对标作品-作者"
python -X utf8 "$S\style_forge.py" check-state $P
```

> 各模块的完整参数、人工卡模板与 `--strict` 用法见 [SKILL.md](SKILL.md) 及 `references/01–34`；`deep_dive.py <模块> --help` 可随时查看。流水线运行治理（DAG/并发/账本/项目锁/交接卡/统一审计）见 `references/34-pipeline-and-audit.md`。

### 人工卡与严格校验

自动层只给原文线索；关键结论请按各模块的 `*-prompt.md` 真读原文填写 `*-card.template.json`，再合并并开启 `--strict`：

```powershell
python -X utf8 "$S\deep_dive.py" martial scan $T --book-map "$P\book-map\book-map.json" --out "$P\deep-dive" `
  --cards "$P\deep-dive\martial\cards.json" --strict
python -X utf8 "$S\deep_dive.py" world scan $T --book-map "$P\book-map\book-map.json" --out "$P\deep-dive" `
  --cards "$P\deep-dive\world\cards.json" --strict
python -X utf8 "$S\deep_dive.py" systems scan $T --book-map "$P\book-map\book-map.json" --out "$P\deep-dive" `
  --cards "$P\deep-dive\systems\cards.json" --strict
```

### 退出码约定

| 退出码 | 含义 |
|---|---|
| `0` | 成功 |
| `1` | 参数 / 文件 / JSON 错误 |
| `2` | 开启 `--strict` 或门禁检查发现必须处理的问题 |

---

## 功能说明

### 1. 三层漏斗拆解

- **L0 全书测绘**：不读大段原文，先用统计看整本结构，发现异常卷/章节。
- **L1 抽样深拆**：分层抽 30–50 章，真读原文写章节卡，聚合作者底色。
- **L2 专题取证**：针对具体问题全书检索，交叉验证，不靠抽样拍脑袋。

### 2. 专业模块（v3.11 完整覆盖）

| 模块 | 手册 | 重点 |
|---|---|---|
| 黄金开篇 | `references/11-opening-audit.md` | 前 10 章钩子链、回报节奏、共情、信息控制、对白/心理专项 |
| 角色图谱 | `references/12-character-atlas.md` | 全量角色、S/A/B/C 分层、年龄、时间线、技能、行为智商、声线、风险 |
| 场景表现矩阵 | `references/17-performance-atlas.md` | 六维模型、3×3 九宫格、语气/表情/身体/行为/反差/OOC、query 写前查询、check 写后检查 |
| 剧情结构与伏笔账本 | `references/18-plot-atlas.md` | 全书剧情弧、关键转折、章节事件、章末钩子、伏笔埋设-回收候选、query/check 写前写后检查 |
| 文风规格卡与陪练 | `references/19-style-spec-and-coach.md` | 七参数规格卡、300 字逐行验货、报告政策统一注入、仿写陪练三阶段（不过打回重写）、题材阈值配置 |
| 项目文件夹与导航 | `references/20-project-workspace.md` | 按小说名建统一项目目录、根入口跳转、未生成模块不可点、失效链接自动回总览/补生成后恢复直链 |
| 写作工艺 | `references/13-craft-playbook.md` | 六步活塞、金手指三层、仇恨供应链、货币轮转、施工蓝图 |
| 世界地图 | `references/14-world-atlas.md` | 地域/势力/边界/驻地/架构/核心人物/敌友/地标/秘境/禁地 + 方位交互图 |
| 装备/货币系统 | `references/15-system-atlas.md` | 武器库、饰品系统、货币系统、角色阶段配置；别名归并、颜色变体、年龄阶段修正 |
| 武学体系 | `references/16-martial-atlas.md` | 武学 10 项必答 + 来源/代价/反噬/克制/门禁/传承/钩子/信息差/缺口 |
| 人体经脉 3D 图谱 | `references/21-meridians-and-3d-body.md` | 20 经/362 经穴口径、125 个 3D 要穴、医学/武学/对比三模式、脏腑关系、数据来源与准确性边界；v1.1 场景回放 10 组、GB/WHO 口径切换、骨度比例、脏腑层、写作卡导出 |
| 武功秘籍内容框架 | `references/22-martial-manual-framework.md` | 18 项核心字段、境界—杀伤力—代价、招式破解消耗、代价反噬、克制关系、门禁传承版本、四方认知、遗漏清单与 20 条写作检查 |
| 实体索引 | `README.md` / `SKILL.md 2.2k` | 跨模块 ID/别名/变体对照 + `index.html` 项目总入口 |
| 其他 | `references/08–10` | 敌方 IQ、番茄标签画像、知识领域与官方免费参考目录 |

### 3. 文风规格卡与仿写陪练（v3.5）

1. `spec build` 把源书实测的 7 个参数（句长节奏、段落留白、对话风格、声效描写配比、视角/叙述者介入、词汇偏好、情绪处理）转成试稿目标区间与 ≤30 字原文短证。
2. `spec verify` 对试稿前 300 字逐行标技术动作、提醒与改法，给拟合分与“通过 / 需修改 / 打回重写”结论。
3. `coach init / review` 走三阶段：同题仿写 → 异题移植（专名避让 + 原文重合检查）→ 参数自查（至少覆盖 4 个参数）；非“通过”按重写指令改完再交，`--strict` 非通过返回 2。
4. 题材阈值在 `assets/style-thresholds.json`（12 个题材可编辑），`craft scan`、`spec build`、`coach init/review` 均支持 `--genre/--thresholds`。

### 4. 仿写与质量门禁

1. 蒸馏写作 DNA → 人工定稿底色（`style-soul.md`、`perspective-dna.md` 优先于自动统计）。
2. 写前读 `status.md`、`brief.md`、角色状态、连续性与 DNA。
3. 写后跑 `gate_audit.py`（七道去 AI 味 + 六项一致性）与 `originality.py`（连续 8/12 字重合检查）。
4. 用 `chapter_commit.py commit` 提交，自动刷新状态/伏笔矩阵/情感弧线，并支持回滚。

### 5. 短剧适配

`shortdrama.py` 提供 `init / check / render / export`，生成短剧五类 JSON 与分镜表，支持导出 Seedance / H3 提示词格式。

---

## 输出产物

每个拆书项目的典型目录（均带 HTML 报告与 JSON 数据）：

```text
<项目目录>/
├── <小说名>/                # 用 deep_dive.py project init 按书名创建
│   ├── index.html           # 项目根入口 → deep-dive/index.html
│   ├── project.json         # 书名/源文件/时间
│   ├── book-map/            # L0 全书测绘
│   └── deep-dive/           # 全部深拆报告
│       ├── index.html       # ★ 项目总入口（已生成模块可点，未生成灰色不可点）
│       ├── entity-index.json
│       ├── opening/         # 黄金开篇
│       ├── characters/      # 角色图谱 + performance-map.html 场景表现矩阵
│       ├── plot/            # 剧情弧/章节事件/伏笔账本 + plot-map.html + cards/
│       ├── spec/            # 七参数规格卡 + verify/verify-300.*
│       ├── coach/           # 陪练地图/阶段说明/复盘 reviews/
│       ├── craft/           # 写作工艺
│       ├── world/           # 世界地图 + world-compass.html
│       ├── systems/         # 装备/货币/角色阶段
│       ├── martial/         # 武学体系
│       ├── meridians/       # 人体经脉医武双轨 3D 图谱（可离线打开）
│       ├── martial-manual/  # 武功秘籍内容框架档案卡（manual build 生成）
│       ├── enemies/         # 敌方与行为智商
│       ├── tags/            # 番茄标签画像
│       ├── knowledge/       # 知识领域
│       ├── themes/          # L2 专题取证
│       └── plan/ · inputs/ · cards/
```

所有 HTML 均为 **HTML5 + CSS3 + emoji + 原生 JS 自包含单文件**，离线可打开，不依赖视口淡入动画，默认展示全部内容。

---

## 注意事项与边界

1. **自动层只是线索，不是文学定论**：分类、势力归属、关系、强弱、设计状态等自动判断均标「推测/自动判断」；信息不足统一标「原文未提及」，绝不补设定。关键结论请用人工卡 `--strict` 确认。
2. **只分析隐含作者**：文本拆解只能分析叙述者/隐含作者的价值取向与手法，**不得推断作者现实生平、人格或隐私**。
3. **不抄句子、不洗稿**：仿写时不得复制或近义改写对标原文的独特句子、比喻、专名组合与情节桥段；连续 12 字以上相同视为红线，由 `originality.py` 把关。
4. **版权与合规**：请确保你有权使用输入文本；不要将他人受版权保护的小说全文、拆解产物或私密手稿提交到本仓库。示例与测试请使用公版文本或自制文本。
5. **行为智商不是现实 IQ**：角色行为智商/决策质量只是写作层面的自动线索，不是心理测量或现实评价。
6. **人工卡必须真读原文**：`cards/*.json` 每张必须对应真实章节；不确定就留空/写 `null`，不许为了凑满卡数编造。
7. **本地与隐私**：脚本全程本地运行，不上传文本、不调用外部 API；请勿在公开 Issue 中粘贴未公开小说全文或敏感信息。
8. **脚本是体温计，不是判官**：不要为了降分把文字改得机械、残缺或声线趋同；删除上限 15%/25%/35%，不得删整段、伏笔、钩子和因果锚点。
9. **不编造运行结果**：脚本没跑就标注 `NOT RUN`，不要伪称已审计、已通过、已提交。

---

## 提交前检查

上传 GitHub 前请至少完成：

```bash
python -X utf8 scripts/preflight_check.py
```

并对照 [docs/GITHUB_STANDARD.md](docs/GITHUB_STANDARD.md)（仓库协作规范）与 [docs/RELEASE_CHECKLIST.md](docs/RELEASE_CHECKLIST.md) 逐项确认：版本号、CHANGELOG、许可证、README、无试跑产物/小说原文/密钥、JSON/脚本语法通过、CI 通过。GitHub 上传步骤见 [docs/GITHUB_PUBLISH_GUIDE.md](docs/GITHUB_PUBLISH_GUIDE.md)。

---

## 贡献

欢迎提交 Bug、功能建议、新模块与文档改进。开始前请阅读 [CONTRIBUTING.md](CONTRIBUTING.md)、[docs/GITHUB_STANDARD.md](docs/GITHUB_STANDARD.md) 和 [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)。

- Bug / 功能建议：使用 `.github/ISSUE_TEMPLATE/` 模板。
- 代码改动：Fork → 分支 → 修改 → 跑 `preflight_check.py` → 提交 PR。
- 新增模块：请同步更新 `SKILL.md`、本 README 功能表、`references/` 对应手册与 `CHANGELOG.md`。

---

## 许可证

本项目采用 **MIT License**，允许任何人自由使用、复制、修改、合并、发布、分发、再授权和/或销售本项目副本，只需保留版权声明与许可声明。详见 [LICENSE](LICENSE)。

> 说明：MIT 许可证覆盖本仓库代码与文档；**不授予**任何输入小说原文、第三方作品或商标的版权许可。使用者需自行确保对输入文本拥有合法使用权。

---

## 版本

当前版本：**v3.16.1**（Skill 内显示为 v3.16）。详见 [CHANGELOG.md](CHANGELOG.md) 与 [VERSION](VERSION)。

