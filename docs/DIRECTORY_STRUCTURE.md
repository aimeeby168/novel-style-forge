# 目录与文件详细结构说明

> 仓库：`novel-style-forge`  
> 中文名：《短中长篇小说文风深度拆解》  
> 版本：v3.28.0（Skill 内显示 v3.28.0）

本文档说明仓库中每个目录、每个文件的职责与读取顺序，便于维护、贡献和二次开发。

---

## v3.28 新增文件（拆解 → 仿写桥接层）

- `scripts/imitation_bridge.py`：拆解→仿写桥接包（`build` / `check`；`deep_dive.py imitation` 转发）。读取 narrator-profile / coding-report / style-gap，输出写前约束卡、章节施工模板、换风格动刀清单，并对试稿验货
- `references/43-imitation-bridge.md`：桥接层手册（三层转译、命令、自动验货规则、写前用法、边界）
- 项目输出：`deep-dive/imitation-pack/imitation-pack.{json,md,html}`
- 相关改动：`coach.py` 写前约束包并入「1.5 仿写桥接包」、写后跨模块 warn 与 300 字验货接入；`style_spec.py` verify 嵌入「🧩 仿写桥接检查」；`module-registry.json` 升 v1.6 登记 optional 模块 `imitation_pack`；修复 coach-map.source 为字符串时 review 崩溃；`preflight_check.py` 增补

## v3.27 新增文件（四级粒度作业台 + 叙述者态度 14 维规格卡）

- `scripts/narrator_profile.py`：叙述者态度 14 维规格卡（`template` / `build`；`deep_dive.py narrator-profile` 转发）。自动给候选档位/置信度/短证，人工卡覆盖，4 条组合禁忌、煽情度 0–5 波动检查、目标×旧作对照
- `assets/narrator-attitude.json`：14 维定义与 options、煽情度标尺、组合禁忌、通用词表（零专名）
- `scripts/deep_coding.py`：四级粒度作业台（`plan` / `build` / `template`；`deep_dive.py deep-coding` 转发）。tier 3/10/30/full 抽样、6 章型、H1–H8、单章六要素、零增量、场景六问/T1–T6、L4 口径、反证门禁、`--previous` 双盲偏差
- `assets/coding-taxonomy.json`：抽样纪律、章型/钩子/转场/场景词表、L4 口径与验证阈值（零专名）
- `references/41-four-level-workbench.md`：四级粒度作业台手册
- `references/42-narrator-attitude.md`：叙述者态度 14 维规格卡手册
- 项目输出：`deep-dive/narrator-profile/`、`deep-dive/coding/`（JSON/MD/HTML + 人工卡模板）
- 相关改动：`style_gap.py` 升 v1.1.0（`--sample-tier`、嵌入 14 维对照）；长句口径统一 ≥30 字；`module-registry.json` 升 v1.5 登记 optional 模块 `narrator_profile` / `deep_coding`；`deep_dive.py` 新增两条转发；`preflight_check.py` 增补

## v3.26 新增文件（换风格诊断卡）

- `scripts/style_gap.py`：换风格诊断卡（`template` / `build`；`deep_dive.py style-gap` 转发）。读取目标风格与旧作两个项目，输出五层 12 项差距、三分法标签、主攻 1–2 层、2–3 条硬指标与人工覆盖重算
- `assets/style-gap-policy.json`：五层 12 项定义、指标口径/硬指标白名单、三分法、五感/态度/内心独白/事件/场景/代价词表、五步流程（通用规则层零专名，可编辑）
- `references/40-switch-style-gap.md`：换风格诊断卡手册（命令、口径、人工覆盖、源文核验、验收）
- 项目输出（`<目标项目>/deep-dive/style-gap/`）：`style-gap.json`、`style-gap.md`、`style-gap.html`、`style-gap-manual.template.json`；人工可放 `style-gap-manual.json` 自动覆盖
- 相关改动：`assets/module-registry.json` 升 v1.4 登记 optional 模块 `style_gap` 并在七参数规格卡卡片挂子入口；`deep_dive.py` 新增 `style-gap` 转发；`preflight_check.py` 增补必需文件与核心 CLI

## v3.24 新增文件（门下省自动确认 + 新样本确定性修复）

- `scripts/auto_confirm.py`：自动确认引擎（自动确认/驳回/复核队列/auto-cards/HTML 看板；不冒充人工确认）
- `assets/auto-policy.json`：自动确认阈值与分模块规则（默认 auto_confirm_min_confidence=0.85）
- `references/35-auto-confirm.md`：自动确认引擎手册
- `references/36-health-smart-heal.md`：健康缺失智能修复 Phase A 手册（三省六部分工、适用性、自动草稿、快照回滚）
- `scripts/health_heal.py` + `assets/heal-policy.json`：健康智能修复（Phase A/B），`health_report.py` 支持自动草稿/不适用/无有效抽样卡状态
- `scripts/auto_prepare.py`：Phase B 六部准备器（武功秘籍 scan/筛选/草稿 build；敌方 scan/过滤/prepare 取证包与仅取证自动草稿）
- `scripts/review_ui.py` + `references/37-review-console.md`：人工复核台（review-queue → review.html → 导出 decisions → apply 写回 feedback.jsonl）
- `scripts/incremental_update.py` + `references/38-incremental-update.md`：连载增量更新（章节级基线/变化检测/只重跑受影响模块/失败不推进基线）
- `scripts/consistency_audit.py` + `references/39-consistency-audit.md`：跨模块一致性审计（章节/实体/关系/门派/敌方/秘籍，输出 consistency/ 报告并接入 pipeline/ops_audit）
- 相关改动：`assets/pipeline-defaults.json` 默认 23 模块（含 `arts_taxonomy`、`auto_confirm`）；`ops_audit.py` 审计自动判定证据/复核队列；`deep_dive.py` 新增 `auto-confirm`；以及章节/人物/世界/知识/打斗/百艺/时间线/经济/健康等确定性修复（详见 CHANGELOG 3.24.0）

## v3.23 新增文件（拆解流水线运行治理）

- `scripts/pipeline.py`：拆解流水线 DAG 调度 CLI（`plan / run / resume / status`；并发默认 2、上限 4；超时/重试；失败交接卡；统一收尾 index + audit）
- `scripts/run_ledger.py`：运行账本 `_ops/execution-ledger.jsonl`、模块日志 `_ops/runs/<run_id>/*.log`、项目锁 `_ops/locks/project.lock`、交接卡 `_ops/handoff/<module>.{json,md}`、状态 `_ops/pipeline-state.json`、期望产物解析（北京时间）
- `scripts/ops_audit.py`：统一运行审计 CLI（`audit`），合并运行账本、期望产物契约、源文件指纹、交接卡与 health 摘要，输出 `audit/run-audit.json` / `run-audit.html`；支持 `--strict` / `--require-all` / `--json` / `--no-write`
- `assets/pipeline-defaults.json`：21 个自动扫描模块的流水线配置（命令模板、依赖、并发/超时/重试、`output_override`）
- `references/34-pipeline-and-audit.md`：流水线/账本/项目锁/交接卡/审计/断点续跑手册
- 相关改动：`deep_dive.py` 新增 `run` / `audit` 转发与直接运行记账；`human_texture_full.py` 接入锁/账本/`NSF_NO_POST`；`project_space.py` 孤儿页检查跳过 `audit/`；项目运行产物均在 `<deep-dive>/_ops/` 与 `<deep-dive>/audit/`

## v3.22 新增文件（打斗场景描写拆解 combat）

- `scripts/combat_atlas.py`：打斗场景自动识别与拆解（`deep_dive.py combat scan/query/promote`）
- `scripts/combat_report.py`：combat 的 Markdown / Brief / 自包含 HTML 渲染
- `assets/combat-taxonomy.json`：通用打斗词表 v1.1（零专名；动作/受击/兵器/空间/身体/速度/拟声/结果/场景类型（含 `subdue` 短冲突）/拍点/反例/非打斗语境过滤/冲突线索/非动作线索/短冲突强结果词/拟声字集）
- `assets/combat-learned.json`：经人工 `--confirm` 晋升的跨书词表（带 version，初始为空）
- `references/33-combat-atlas.md`：命令、字段、自识别与自动进化、人工卡、反例规则与边界
- `state/combat-ledger.json`（首次扫描后生成）：跨书记录的本地词账本，用于 ≥3 本书晋升提议
- 项目输出（均在 `<deep-dive>/combat/` 下）：`combat-map.json`、`combat-map.md`、`combat.html`、`combat-brief.md`、`scenes.jsonl`、`combat-local.json`、`proposals.json`、`cards/combat-card.template.json`

## v3.21 新增文件（拆解侧物价与交易 P1）

- `scripts/economy_atlas.py`：物价与交易拆解扫描/查询（`deep_dive.py economy scan/query`）
- `assets/economy-taxonomy.json`：通用经济层词表（零专名；货币、类别、交易/债务线索、数量与名词后缀、歧义排除）
- `references/32-economy-atlas.md`：P1 命令、字段、自识别、人工卡与模块接入说明
- 项目输出（均在 `<deep-dive>/economy/` 下）：`economy-map.json`、`economy-map.md`、`economy.html`、`economy-brief.md`、`prices.json`、`transactions.jsonl`、`cards/economy-card.template.json`、`taxonomy-local.json`

## v3.20 新增文件

- `scripts/economy_check.py`：写作侧物价与记账 P0（`check / brief / balances`）
- `references/30-economy.md`：经济层三文件、流水 schema、校验规则与写作流集成说明
- 写作项目产物：`world/prices.json`（schema v2）、`world/economy-journal.jsonl`、`world/economy-balances.json`

## v3.16 新增文件

- `scripts/timeline_atlas.py`、`assets/timeline-taxonomy.json`、`references/27-timeline-atlas.md`
- 项目输出：`<deep-dive>/timeline/timeline-map.{json,md,html}`、`timeline-brief.md`、`cards/timeline-card.template.json`

## v3.14 新增文件

- `scripts/config_loader.py`、`scripts/text_structure.py`、`scripts/book_profile.py`、`scripts/evolve.py`
- `assets/world-taxonomy.json`、`character-taxonomy.json`、`craft-taxonomy.json`、`identity-taxonomy.json`、`theme-taxonomy.json`、`module-registry.json`、`policy-defaults.json`、`asset-changelog.json`
- `assets/platform-profiles/tomato/2026-12.json`（日期化平台快照）
- `tests/gold/`（金标回归夹具）、`references/26-evolution-and-config.md`
- 项目输出：`<deep-dive>/_forge/book-profile.json`、`book-lexicon.json`、`feedback.jsonl`、`proposals.json`

## v3.13 新增文件

- `scripts/evidence_pack.py`、`assets/effects-taxonomy.json`
- 输出：`martial-manual/evidence-pack.md`、`martial-manual/cards/*-evidence.md`、`enemies/plan/evidence-pack.md`、`enemies/inputs/*-evidence.md`

## v3.12 新增文件

- `scripts/discovery_utils.py`、`scripts/enemy_discovery.py`、`scripts/capability_discovery.py`
- `assets/enemy-taxonomy.json` / `enemy-schema.json` / `enemy-templates/*.json`
- `assets/manual-taxonomy.json` / `manual-schema.json` / `manual-templates/*.json`

## 1. 总览树

```text
novel-style-forge/
├── README.md                          # 项目总说明（对外首页）
├── SKILL.md                           # ★ Agent Skill 主入口与完整工作流（必读）
├── LICENSE                            # MIT 许可证
├── VERSION                            # 语义化版本号：3.13.0
├── CHANGELOG.md                       # 版本变更记录
├── CONTRIBUTING.md                    # 贡献指南
├── CODE_OF_CONDUCT.md                 # 行为准则
├── SECURITY.md                        # 安全与隐私说明
├── .gitignore                         # Git 忽略规则（缓存/产物/原文/密钥）
├── .gitattributes                     # 统一 LF 换行与文本属性
├── .editorconfig                      # 编辑器编码/缩进规范
│
├── .github/
│   ├── workflows/
│   │   └── validate.yml               # CI：跨平台 + 多版本 Python 自检
│   ├── dependabot.yml                 # GitHub Actions 依赖每月检查
│   ├── PULL_REQUEST_TEMPLATE.md       # PR 模板与提交前勾选项
│   └── ISSUE_TEMPLATE/
│       ├── config.yml                 # 关闭空白 Issue
│       ├── bug_report.yml             # Bug 报告表单
│       └── feature_request.yml        # 功能建议表单
│
├── docs/
│   ├── DIRECTORY_STRUCTURE.md         # 本文件：目录与文件详细说明
│   ├── GITHUB_PUBLISH_GUIDE.md        # GitHub 上传、建库、发版步骤
│   └── RELEASE_CHECKLIST.md           # 提交前检查清单
│
├── scripts/                           # 29 个核心脚本 + 1 个仓库自检脚本
│   ├── style_forge.py                 # 项目初始化、表层统计、结构检查、建章
│   ├── writing_dna.py                 # 写作 DNA 自动蒸馏
│   ├── book_scan.py                   # L0 全书轻量测绘
│   ├── deep_dive.py                   # L1/L2 与各专业模块统一入口
│   ├── opening_audit.py               # 黄金开篇深拆（含对白/心理专项）
│   ├── character_atlas.py             # 全书角色图谱
│   ├── craft_audit.py                 # 写作工艺层
│   ├── world_atlas.py                 # 世界地图与势力资料
│   ├── compass_map.py                 # 东/南/西/北方位交互地图
│   ├── system_atlas.py                # 武器/饰品/货币/角色阶段系统
│   ├── martial_atlas.py               # 武学体系拆解
│   ├── performance_atlas.py           # 角色场景表现矩阵（场景候选/query/check）
│   ├── plot_atlas.py                  # 剧情结构与伏笔账本（剧情弧/转折/伏笔/query/check）
│   ├── style_thresholds.py            # v3.5 题材阈值配置读取/校验（七参数/工艺/陪练）
│   ├── style_spec.py                  # v3.5 七参数文风规格卡 + 300 字逐行验货
│   ├── report_policy.py               # v3.5 全报告统一注入“学与不学 + 版权红线”
│   ├── coach.py                       # v3.11 仿写陪练三阶段 + 跨模块写前包/写后检查/评分趋势
│   ├── health_report.py               # v3.11 项目健康总览（模块状态/过期/孤儿页/依赖/重跑顺序）
│   ├── pipeline.py                    # v3.23.0 拆解流水线：DAG 调度/并发/重试/续跑/交接卡
│   ├── run_ledger.py                  # v3.23.0 运行账本/项目锁/模块日志/交接卡
│   ├── ops_audit.py                   # v3.23.0 统一运行审计（audit/run-audit.*）
│   ├── style_gap.py                   # v3.26.0 换风格诊断卡（五层12项/三分法/主攻1–2层/硬指标）
│   ├── narrator_profile.py            # v3.27.0 叙述者态度14维规格卡（候选/禁忌/煽情度/旧作对照）
│   ├── deep_coding.py                 # v3.27.0 四级粒度作业台（抽样/章型/钩子/场景六问/L4/反证）
│   ├── imitation_bridge.py            # v3.28.0 拆解→仿写桥接层（写前约束/施工模板/动刀清单/写后验货）
│   ├── project_space.py               # v3.6 按书名建统一拆解项目文件夹 + 根入口 + 导航保护/检查
│   ├── meridian_atlas.py              # v3.10 人体经脉医武双轨 3D 交互图谱（20 经 / 125 要穴 / 场景回放 / 口径切换 / 导出）
│   ├── manual_forge.py                # v3.10 武功秘籍内容框架：18 项字段校验与档案卡（境界—杀伤力—代价 / 招式破解）
│   ├── arts_atlas.py                  # v3.10 百艺体系 24 类总纲：arts scan / taxonomy（五域矩阵/接口/自洽审计）
│   ├── entity_index.py                # 统一实体索引与项目总入口
│   ├── enemy_audit.py                 # 敌方系统与行为智商审计
│   ├── tag_profile.py                 # 番茄标签画像与表单收敛
│   ├── knowledge_map.py               # 知识领域/学科拆解与免费参考目录
│   ├── gate_audit.py                  # 七道去 AI 味 + 六项一致性命门
│   ├── originality.py                 # 原创性 n-gram 重合审计
│   ├── chapter_commit.py              # 章节提交/回滚/备份/状态刷新
│   ├── search_index.py                # SQLite 本地检索索引
│   ├── shortdrama.py                  # 短剧五类 JSON 流水线
│   └── preflight_check.py             # 仓库提交前自检
│
├── references/                        # 22 份按需加载的方法论手册
│   ├── 01-github-capability-map.md    # 能力对比、整合来源与 v2 增补
│   ├── 02-style-analysis.md           # 双层拆文、写作 DNA、仿写纯度、三层漏斗
│   ├── 03-role-engine.md              # 角色状态机与 OOC 分级
│   ├── 04-narrative-continuity.md     # 连续性、伏笔矩阵、情感弧线、提交回滚
│   ├── 05-deai-and-validation.md      # 七道门禁、六项一致性、原创性审计
│   ├── 06-prompt-templates.md         # 可直接复制的提示词模板
│   ├── 07-genre-profiles.md           # 12 套题材画像速查
│   ├── 08-enemy-system-and-iq.md      # 敌方/对手系统、阵营卡、行为智商评分
│   ├── 09-tomato-tag-profile.md       # 番茄标签画像、阶段漂移、表单上限
│   ├── 10-knowledge-domains.md        # 知识领域拆解、补课清单、免费参考目录
│   ├── 11-opening-audit.md            # 前 N 章黄金开篇深拆口径
│   ├── 12-character-atlas.md          # 角色图谱分层、字段口径与设计配方
│   ├── 13-craft-playbook.md           # 写作工艺层与章节施工蓝图
│   ├── 14-world-atlas.md              # 世界地图/势力/方位交互图口径
│   ├── 15-system-atlas.md             # 系统设计（装备/货币/阶段）口径
│   ├── 16-martial-atlas.md            # 武学体系字段口径与 ID 规则
│   ├── 17-performance-atlas.md        # 角色场景表现矩阵（六维/九宫格/query/check）
│   ├── 18-plot-atlas.md               # 剧情结构与伏笔账本（剧情弧/转折/伏笔/query/check）
│   ├── 19-style-spec-and-coach.md     # v3.5 七参数规格卡/300 字验货/报告政策/陪练三阶段/题材阈值
│   ├── 20-project-workspace.md        # v3.6 按书名建统一项目文件夹/根入口/导航保护与自检
│   ├── 21-meridians-and-3d-body.md    # v3.10 人体经脉医武双轨 3D 图谱：20 经/362 经穴口径/要穴/脏腑/来源/场景回放/边界
│   ├── 22-martial-manual-framework.md # v3.10 武功秘籍内容框架：18 项要素、境界—杀伤力示例、遗漏清单、校验与写作清单
│   ├── 23-arts-atlas.md               # v3.10 百艺体系 24 类总纲、五要素、链条接口、人工卡与自洽六问
│   ├── 24-costume-identity-lifecycle.md # v3.10 种族·阶层·人生阶段·服化道连续性
│   └── 25-coach-integration-and-health.md # v3.11 陪练跨模块闭环/健康总览/导航自检/双版本口径
│
└── assets/                            # 词库、题材画像、模板与规则资源
    ├── lexicons.json                  # AI 套路词表
    ├── genre-profiles.json            # 12 套题材画像
    ├── tomato-tags.json               # 番茄男频/女频标签清单与上限
    ├── tomato-tag-lexicon.json        # 番茄标签同义词/语境词库
    ├── knowledge-domains.json         # 知识领域词库（6 大类/51 领域）
    ├── knowledge-sources.json         # 官方免费参考目录（90 个入口）
    ├── style-thresholds.json          # v3.5 题材阈值配置（七参数/工艺/陪练，12 题材可编辑）
    ├── meridians-data.json            # v3.7 人体经脉数据（20 经 / 125 个 3D 要穴 / 医武双路线 / 来源）
    ├── martial-manual-template.json   # v3.10 武功秘籍空白模板（18 项核心字段）
    ├── martial-manual-example.json    # v3.10 武功秘籍原创示例《玄河九转诀》
├── arts-taxonomy.json             # v3.10 百艺体系 24 类总纲
├── arts-carrier-template.json      # v3.10 百艺载体模板
    ├── project-template/              # 新小说项目模板
    │   ├── project.json               # 项目元数据（题材/纯度/规则）
    │   ├── status.md                  # 项目唯一入口
    │   ├── adapters/shortdrama/shortdrama-format.md
    │   ├── outline/
    │   │   ├── branch-simulation.md   # 分支推演
    │   │   ├── chapter-brief.md       # 章节 brief 模板
    │   │   ├── consistency-review.json# 六项一致性复核模板
    │   │   └── volume-outline.md      # 卷纲模板
    │   ├── roles/roles.json           # 角色状态机/声线模板
    │   ├── style/
    │   │   ├── writing-dna.md         # 写作 DNA 总纲
    │   │   ├── language-dna.md        # 语言层 DNA
    │   │   ├── structure-dna.md       # 结构层 DNA
    │   │   ├── perspective-dna.md     # 视角与判断层 DNA
    │   │   ├── visual-dna.md          # 视觉/感官层 DNA
    │   │   ├── style-soul.md          # 人工底色
    │   │   ├── style-guide.md         # 表层施工规则
    │   │   ├── samples-positive.md    # 正例样本
    │   │   └── samples-negative.md    # 反例样本
    │   └── world/
    │       ├── continuity.json        # 时间线/伏笔/物品/事实
    │       └── terminology.json       # 专名/称谓/术语规范
    └── shortdrama-template/           # 短剧五类 JSON 模板
        ├── drama.json                 # 剧集元信息
        ├── outline.json               # 大纲
        ├── characters.json            # 角色表
        ├── script.json                # 剧本
        ├── storyboard.json            # 分镜表
        └── art.json                   # 美术/视觉设定
```

---

## 2. 根目录文件说明

| 文件 | 作用 | 何时读取 / 修改 |
|---|---|---|
| `README.md` | 对外项目说明：定位、能力表、结构、安装、快速开始、边界、许可 | GitHub 访客、新用户；改功能/安装方式时同步 |
| `SKILL.md` | Skill 主入口：定位、核心铁律、目录、命令、完整工作流、各模块口径 | Agent 触发 Skill 后必读；改流程/命令时必须同步 |
| `LICENSE` | MIT 许可证，允许所有人使用、修改、分发、商用，保留版权许可声明 | GitHub 自动识别；不要随意替换 |
| `VERSION` | 仓库语义化版本（`3.13.0`） | 发版时与 `SKILL.md`、`CHANGELOG.md` 同步；脚本 `VERSION` 为模块功能版本，允许独立演进 |
| `CHANGELOG.md` | 版本变更记录（Keep a Changelog 风格） | 每次修 Bug/加功能时追加 Unreleased 或新版本 |
| `CONTRIBUTING.md` | 贡献流程、代码约定、新模块检查表、提交规范 | 贡献者必读；改约定时同步 |
| `CODE_OF_CONDUCT.md` | 协作行为准则与违规处理 | 公众协作仓库标配 |
| `SECURITY.md` | 本地离线运行说明、支持版本、隐私与漏洞报告方式 | 安全报告、用户隐私说明 |
| `.gitignore` | 忽略 Python 缓存、虚拟环境、试跑产物、原文、密钥、数据库、压缩包 | 防止敏感/生成物入库 |
| `.gitattributes` | 统一 LF 换行，避免 Windows CRLF 噪声 | 跨平台协作 |
| `.editorconfig` | UTF-8、LF、Python 4 空格、JSON/YAML 2 空格 | 编辑器自动遵守 |

---

## 3. `.github/` 说明

| 文件 | 作用 |
|---|---|
| `workflows/validate.yml` | push/PR/手动触发时，在 Ubuntu/Windows × Python 3.9/3.13 上运行 `preflight_check.py`，并对核心 CLI 与 `deep_dive.py` 子命令做 `--help` 冒烟测试 |
| `PULL_REQUEST_TEMPLATE.md` | PR 类型、改动说明、验证方式、提交前检查清单（不提交原文/产物/密钥、口径、文档同步、MIT 授权） |
| `ISSUE_TEMPLATE/bug_report.yml` | Bug 表单：版本、系统、Python、命令、期望/实际、最小复现、隐私确认 |
| `ISSUE_TEMPLATE/feature_request.yml` | 功能建议表单：场景、期望功能、期望产物、替代方案、查重确认 |
| `ISSUE_TEMPLATE/config.yml` | 关闭空白 Issue，统一走表单模板 |
| `dependabot.yml` | 每月检查 GitHub Actions 更新，PR 前缀 `chore(ci)` |

---

## 4. `docs/` 说明

| 文件 | 作用 |
|---|---|
| `DIRECTORY_STRUCTURE.md` | 本文件：完整目录树 + 每个文件职责 + 运行时产物目录 + 命名约定 |
| `GITHUB_STANDARD.md` | 仓库协作总规范：分支、提交、Issue、PR、SemVer 发布、CI、安全与版权、设置清单 |
| `GITHUB_PUBLISH_GUIDE.md` | GitHub 建库、首次提交、tag、Release、仓库设置、克隆后验证、常见问题 |
| `RELEASE_CHECKLIST.md` | 提交前逐项勾选：内容清理、版本文档、自动检查、功能验收、Git 发布、上传后复核 |

---

## 5. `scripts/` 逐个说明

> 全部仅使用 Python 标准库，UTF-8，可从任意目录执行；退出码：`0` 成功、`1` 参数/文件/JSON 错误、`2` `--strict` 或门禁发现必须处理的问题。

### 5.1 入口与基础

| 脚本 | 核心职责 | 主要子命令 / 调用关系 |
|---|---|---|
| `deep_dive.py` | 专业深拆模块的统一命令行入口：导入并分发到各 Atlas/Audit 模块 | `prepare / themes / aggregate / opening / characters / performance / craft / world / systems / martial / meridians / manual / index / enemies / tags / knowledge` |
| `style_forge.py` | v1 基础：初始化项目、表层统计、旧版审计、JSON 结构检查、建章节目录 | `init / analyze / audit / check-state / new-chapter` |
| `writing_dna.py` | 自动抽样对标文本，生成文风基线与 DNA 草稿 | `distill` |
| `book_scan.py` | L0 全书轻量测绘：逐章指标、5 阶段趋势、异常章节、角色出场 | `scan` |
| `preflight_check.py` | 仓库提交前自检：必要文件、版本一致性、frontmatter、Python 语法、JSON 合法、缓存残留、核心 CLI `--help` | 直接运行，无子命令 |

### 5.2 深拆模块（由 `deep_dive.py` 调用）

| 脚本 | 对应子命令 | 核心职责 | 主要产物 |
|---|---|---|---|
| `opening_audit.py` | `opening scan` | 前 N 章钩子链、回报节奏、共情、信息控制；对白专项 + 心理专项；人工卡合并 | `opening/opening-map.{json,md,html}`、`opening-brief.md`、`opening-card.template.json`、`opening-prompt.md` |
| `character_atlas.py` | `characters scan` | 全量角色名录、S/A/B/C 分层、年龄、技能、时间线、8 维行为智商、关系、声线、风险 | `characters/characters-map.{json,md,html}`、`characters-brief.md`、`timeline.*`、`relationships.json` |
| `craft_audit.py` | `craft scan` | 爽点六步活塞、金手指三层、仇恨供应链、货币轮转、关键词锚点、章节施工蓝图 | `craft/craft-map.{json,md,html}`、`craft-brief.md` |
| `world_atlas.py` | `world scan` | 地域/地点、势力、关系与边界、世界层级、地图场景；输出后自动调用 `compass_map.py` | `world/world-map.{json,md,html}`、`world-brief.md` |
| `compass_map.py` | 由 `world_atlas.py` 自动调用 | 读取世界与角色数据，生成东/南/西/北交互示意地图（内联 SVG + 原生 JS） | `world/world-compass.html` |
| `system_atlas.py` | `systems scan` | 武器库、饰品系统、货币系统、角色阶段配置；别名归并、颜色变体、年龄阶段修正、设计状态判断、`world_refs` 回填 | `systems/system-map.{json,md,html}`、`system-brief.md` |
| `martial_atlas.py` | `martial scan` | 武学 10 项必答 + 来源/代价/反噬/克制/门禁/传承/钩子/信息差/缺口；人工卡合并与 `--strict` | `martial/martial-map.{json,md,html}`、`martial-brief.md` |
| `meridian_atlas.py` | `meridians scan` | 读取 `assets/meridians-data.json`，生成 20 经医武双轨 3D 交互图谱（Canvas 3D 零依赖）；校验 20 经/362 经穴/125 要穴；v1.1 场景回放、口径切换、骨度比例、脏腑层、写作导出 | `meridians/meridians-map.{html,json,md}`、`meridians-brief.md` |
| `arts_atlas.py` | `arts scan / taxonomy` | 24 类百艺总纲（四层×五域，武学 7 类 + 百艺 17 类）；自动候选+人工卡合并；18 条接口与自洽六问审计；`taxonomy` 生成设计模式页 | `arts/arts-map.{json,md,html}`、`arts-brief.md`、`arts/arts-taxonomy.{md,html}` |
| `manual_forge.py` | `manual build` | 校验秘籍 JSON 的 18 项核心字段（境界连续/7 项伤害/招式破解/风险救治/关系反制/门禁解锁/四方认知）；生成档案卡与示例页 | `martial-manual/manual-map.{json,md,html}`、`manual-brief.md` |
| `performance_atlas.py` | `performance scan / query / check` | 角色场景表现矩阵：自动抽取情绪×对象×情境的语气/表情/身体/行为候选，合并人工卡，3×3 九宫格覆盖与缺口；写前查询、写后检查 | `characters/performance-map.{json,md,html}`、`performance-brief.md`、`performance-card.template.json`、`performance-prompt.md`、`cards/` |
| `plot_atlas.py` | `plot scan / query / check` | 剧情结构与伏笔账本：分章事件/冲突/转折/章末钩子，按 arc-size 切剧情弧；强句式抽伏笔并给回收候选，合并人工卡；写前查前情/伏笔、写后检查草稿 | `plot/plot-map.{json,md,html}`、`plot-brief.md`、`foreshadow-ledger.md`、`plot-card.template.json`、`plot-prompt.md`、`cards/` |
| `style_thresholds.py` | `spec thresholds` / 独立 `validate/show` | 读取/校验 `assets/style-thresholds.json`，按题材 id/中文名/别名合并 default + override，输出容差、七参数基线、工艺/陪练阈值 | 阈值校验结果、题材阈值视图 |
| `style_spec.py` | `spec build / verify` | 七参数规格卡：源书 19 项指标实测 + 题材基线 + 试稿目标（实测 ± 容差）+ ≤30 字短证；300 字逐行验货给技术动作/提醒/改法与拟合分 | `spec/style-spec.{json,md,html}`、`style-spec-brief.md`、`spec/verify/verify-300.*` |
| `report_policy.py` | 自动注入 / `policy <deep-dive>` | 统一给深拆 HTML/MD 追加“✅ 可以学 / ⚠️ 不要学 / 🚫 版权红线”，幂等标记；craft 自带段跳过；`deep_dive.py` 成功后自动执行 | 所有深拆 HTML/MD 的政策段 |
| `coach.py` | `coach init / brief / review / status` | 写前约束包（跨模块）；陪练三阶段初始化；阶段稿复盘（七参数 + 300 字验货 + 原文重合 + 专名命中 + 跨模块检查 + 自查覆盖）；进度与评分趋势 | `coach/coach-map.{json,md,html}`、`coach/write-brief.*`、`coach-brief.md`、`coach-prompt.md`、`coach/reviews/stage-N-round-R.*` |
| `health_report.py` | `deep_dive.py health` | 项目健康总览：模块状态/缺页/过期、孤儿页、依赖与建议重跑顺序 | `health/health-report.{json,md,html}` |
| `project_space.py` | `project init / adopt / check` | 按书名创建 `<输出根>/<小说名>/`（project.json、根 index 跳转、book-map、deep-dive）；adopt 接管已有目录；check 扫描 HTML 相对链接；guard_links 自动把未生成模块链接改回总览、补生成后恢复直链 | `project.json`、`index.html`、`deep-dive/index.html` |
| `entity_index.py` | `index` | 读取 world/characters/systems/martial/plot/spec/coach JSON，生成统一实体索引与项目总入口 HTML（含场景表现矩阵、剧情账本、规格卡、陪练卡片） | `entity-index.json`、`index.html` |
| `enemy_audit.py` | `enemies scan/prepare/aggregate/iq` | 敌方/对手候选扫描、取证包、单卡/系统卡校验、行为智商与决策质量报告 | `enemies/candidates.*`、`enemy-system.*`、`iq-report.*` |
| `tag_profile.py` | `tags scan` | 番茄频道/主分类/阅读标签/内容标签候选、阶段漂移、按上限收敛表单 | `tags/tag-profile.{json,md,html}`、`tag-form-fit.md` |
| `knowledge_map.py` | `knowledge scan` | 知识领域/学科分布、硬软类型、阶段漂移、补课清单、知识→剧情用法、官方免费参考 | `knowledge/knowledge-map.{json,md,html}`、`knowledge-gaps.md`、`knowledge-usage.md`、`knowledge-resources.md` |

### 5.3 质量门禁与写作管理

| 脚本 | 核心职责 | 主要产物 |
|---|---|---|
| `gate_audit.py` | 七道去 AI 味门禁 A–G + 六项一致性 + 术语/白名单 + 删除上限；支持 `--backup`、`--fix-punct-out`、`--strict` | `gate.md`、`gate.json`、`gate.html` |
| `originality.py` | 字符 n-gram 连续重合审计（默认短 8 / 长 12 字），输出 LOW/MEDIUM/HIGH 与片段对照 | `originality.md`、`originality.json` |
| `chapter_commit.py` | 章节 patch 应用、提交快照、回滚、备份/恢复、刷新 `status.md`/伏笔矩阵/情感弧线 | `commit.json`、`.forge/` |
| `search_index.py` | SQLite + 中文二元组本地检索：正文/角色/事实/伏笔/摘要/DNA | `.forge/search.sqlite` |
| `shortdrama.py` | 短剧五类 JSON 流水线：初始化、质量门、分镜表渲染、Seedance/H3 导出 | `adapters/shortdrama/` |

---

## 6. `references/` 说明

按需加载：`SKILL.md` 按用户问题指向对应手册，不必一次读完全部。

| 编号 / 文件 | 回答什么问题 |
|---|---|
| `01-github-capability-map.md` | 本 Skill 与 GitHub 同类项目的能力对比、整合来源、v2 增补说明 |
| `02-style-analysis.md` | 双层拆文、多文档写作 DNA、仿写纯度、长篇小说三层漏斗（第 10 节） |
| `03-role-engine.md` | 角色经验—信念—状态机、OOC 分级、写前加载顺序 |
| `04-narrative-continuity.md` | 连续性、伏笔矩阵、情感弧线、章节提交/回滚/备份 |
| `05-deai-and-validation.md` | 七道去 AI 味门禁、六项一致性、原创性审计、精修流程 |
| `06-prompt-templates.md` | 可直接复制的拆文/仿写/改写提示词模板 |
| `07-genre-profiles.md` | 12 套题材画像速查（与 `assets/genre-profiles.json` 对应） |
| `08-enemy-system-and-iq.md` | 敌方/对手候选、阵营卡、行为智商与决策质量评分口径 |
| `09-tomato-tag-profile.md` | 番茄频道/主分类/阅读标签/内容标签画像、阶段漂移、表单上限与 form-fit |
| `10-knowledge-domains.md` | 知识领域/学科拆解、硬软类型、补课清单、官方免费参考目录、知识→剧情用法 |
| `11-opening-audit.md` | 前 N 章黄金开篇深拆：为什么吸引人、章末钩子链、回报节奏、第 1–3 章配方 |
| `12-character-atlas.md` | 全书角色图谱：S/A/B/C 分层、字段口径、行为智商免责声明、人工卡与设计配方 |
| `13-craft-playbook.md` | 写作工艺层：三遍读法、六步活塞、金手指三层、仇恨供应链、货币轮转、施工蓝图 |
| `14-world-atlas.md` | 世界地图/势力/边界/驻地/秘境口径、方位交互图规则、互链与边界 |
| `15-system-atlas.md` | 系统设计：武器/饰品/货币/角色阶段配置、别名/变体/年龄阶段口径、人工卡与试点结果 |
| `16-martial-atlas.md` | 武学体系：10 项必答、扩展字段、ID 规则（`ar/mn/ln/mr/hk`）、自动层边界、人工卡与缺口建议 |
| `17-performance-atlas.md` | 角色场景表现矩阵：六维模型、3×3 九宫格、自动层候选边界、人工卡、query 写前查询、check 写后检查与试点读数 |
| `18-plot-atlas.md` | 剧情结构与伏笔账本：字段口径、剧情弧/转折/伏笔抽取规则、自动层边界、人工主线卡、query/check 用法与试点读数 |
| `19-style-spec-and-coach.md` | 七参数规格卡、300 字逐行验货、全报告政策统一注入、仿写陪练三阶段、题材阈值配置、试点读数与边界 |
| `20-project-workspace.md` | 按小说名建统一拆解项目文件夹、默认输出根、根入口跳转、导航保护/恢复、project init/adopt/check 与排查 |
| `21-meridians-and-3d-body.md` | 人体经脉医武双轨 3D 图谱：20 经与 362/361 经穴口径、字段字典、3D 坐标体系、医武双路线写法、v1.1 场景回放/口径切换/导出、技术难点与可行性边界 |
| `22-martial-manual-framework.md` | 武功秘籍内容框架：18 项核心字段、通用战力梯与境界—杀伤力示例、《玄河九转诀》5 境示例、25 条遗漏设定、额外建议与 20 条写作清单 |

---

## 7. `assets/` 说明

### 7.1 顶层词库与规则

| 文件 | 作用 | 被谁读取 |
|---|---|---|
| `lexicons.json` | 可编辑的 AI 套路词表（词汇/句式） | `gate_audit.py`、`style_forge.py`、`writing_dna.py` |
| `genre-profiles.json` | 12 套题材画像（都市/玄幻/仙侠/科幻等） | `style_forge.py`、`writing_dna.py` 等 |
| `tomato-tags.json` | 番茄男频/女频标签清单与表单上限 | `tag_profile.py` |
| `tomato-tag-lexicon.json` | 番茄标签同义词/语境词库 | `tag_profile.py` |
| `knowledge-domains.json` | 6 大类、51 个知识领域、硬软类型、功能与补课建议 | `knowledge_map.py` |
| `knowledge-sources.json` | 90 个官方免费参考入口，按领域映射 | `knowledge_map.py` |
| `style-thresholds.json` | 题材阈值：引擎容差、默认七参数基线、12 题材 override、工艺与陪练阈值 | `style_thresholds.py`、`style_spec.py`、`coach.py`、`craft_audit.py` |

### 7.2 `project-template/` 新小说项目模板

由 `style_forge.py init` 复制到目标项目目录。

| 文件 | 作用 |
|---|---|
| `project.json` | 项目元数据：题材、平台、纯度、禁用词、白名单、DNA 路径 |
| `status.md` | 项目唯一入口：当前进度、下一步、状态摘要 |
| `roles/roles.json` | 角色状态机模板：信念/恐惧/创伤/防御/执念/锚点/声线/状态/OOC 护栏 |
| `world/continuity.json` | 时间线、伏笔、物品、事实与章节摘要 |
| `world/terminology.json` | 专名、称谓、术语统一写法与禁用错写 |
| `outline/volume-outline.md` | 卷纲模板 |
| `outline/branch-simulation.md` | 分支推演模板（2–3 条互斥走向） |
| `outline/chapter-brief.md` | 写前 brief 模板 |
| `outline/consistency-review.json` | 六项一致性复核模板 |
| `style/writing-dna.md` | 写作 DNA 总纲（人工定稿） |
| `style/language-dna.md` | 语言层 DNA |
| `style/structure-dna.md` | 结构层 DNA |
| `style/perspective-dna.md` | 视角与判断层 DNA（人工底色优先） |
| `style/visual-dna.md` | 视觉/感官层 DNA |
| `style/style-soul.md` | 项目底色与审美灵魂（人工定稿） |
| `style/style-guide.md` | 表层施工规则 |
| `style/samples-positive.md` | 正例样本 |
| `style/samples-negative.md` | 反例样本 |
| `adapters/shortdrama/shortdrama-format.md` | 短剧适配格式说明 |

### 7.3 `shortdrama-template/` 短剧模板

由 `shortdrama.py init` 复制使用。

| 文件 | 内容 |
|---|---|
| `drama.json` | 剧名、类型、集数、画幅等元信息 |
| `outline.json` | 分集/剧情大纲 |
| `characters.json` | 角色设定表 |
| `script.json` | 剧本（场次、动作、对白、OS/VO/SFX） |
| `storyboard.json` | 分镜表（镜号、景别、运镜、画面、声音、时长等） |
| `art.json` | 美术/视觉资产设定 |

---

## 8. 运行时产物目录（不在仓库中）

这些目录由脚本在用户项目目录生成，已被 `.gitignore` 忽略，**不要提交到 GitHub**。

```text
<项目目录>/
├── project.json / status.md
├── style/                    # 写作 DNA、style-guide、正反例
├── roles/roles.json
├── world/                    # continuity.json、terminology.json、伏笔矩阵、情感弧线
├── outline/                  # 卷纲、分支推演、一致性复核、chapter-brief
├── chapters/第N章-标题/      # brief.md、正文.md、gate.*、originality.*、commit.json
├── .forge/                   # 索引、提交快照、备份
├── <小说名>/                 # 拆解项目根（project init 创建）
│   ├── project.json / index.html   # 根入口跳到 deep-dive/index.html
│   ├── book-map/             # L0 全书测绘：book-map.*、chapter-metrics.csv
│   └── deep-dive/            # 深拆产物
│       ├── index.html        # ★ 项目总入口（未生成模块为不可点击占位）
│       ├── entity-index.json # 统一实体索引
│       ├── plan/ · inputs/ · cards/ · themes/ · author-profile.*
│       ├── opening/          # opening-map.*、opening-brief.md、模板/提示词/卡片
│       ├── characters/       # characters-map.*、performance-map.*、performance-brief.md、模板/提示词、timeline.*、relationships.json
│       ├── craft/            # craft-map.*、craft-brief.md（读题材阈值）
│       ├── spec/             # style-spec.*、style-spec-brief.md、verify/verify-300.*
│       ├── coach/            # coach-map.*、write-brief.*、coach-brief.md、stage-*.md、reviews/stage-N-round-R.*
│       ├── health/           # health-report.{json,md,html}（项目健康总览）
│       ├── world/            # world-map.*、world-compass.html、world-brief.md
│       ├── systems/          # system-map.*、system-brief.md
│       ├── martial/          # martial-map.*、martial-brief.md
│       ├── enemies/          # candidates.*、enemy-system.*、iq-report.*
│       ├── tags/             # tag-profile.*、tag-form-fit.md
│       └── knowledge/        # knowledge-map.*、knowledge-gaps/usage/resources.md
```

---

## 9. 命名与维护约定

1. **文档编号**：`references/NN-topic.md` 按能力顺序递增；新增手册接在末尾并在 `SKILL.md` 建入口。
2. **脚本命名**：动词/模块 + `_atlas`（档案类）/ `_audit`（审计类）/ `_map`（图谱/地图类）/ `_forge` / `_index` 等；子命令统一挂在 `deep_dive.py`。
3. **ID 口径**：
   - 地点 `p001...`、势力 `f001...`、角色 `c001...`
   - 武器 `w001...`、饰品 `a001...`、货币 `m001...`
   - 武学 `ar001...`、秘籍 `mn001...`、传承 `ln001...`、关系 `mr001...`、钩子 `hk001...`
4. **证据口径**：自动层只给「原文线索」，推断标「推测/自动判断」，人工确认标「人工确认」，缺失标「原文未提及」；不编造设定。
5. **HTML 规范**：HTML5 + CSS3 + emoji + 原生 JS 自包含；离线可开、不依赖视口淡入、顶部互链 `index.html` 及相关模块。
6. **不要入库**：`__pycache__/`、`*.pyc`、`.venv/`、小说原文、`book-map/`、`deep-dive/`、`chapters/`、`.forge/`、`.env`、密钥、`*.sqlite`、`*.zip`、`*.bak`。
7. **发版同步**：`VERSION` ↔ `SKILL.md` 标题/描述 ↔ `CHANGELOG.md` ↔ README/本结构文档 ↔ Git tag/Release。
8. **提交前自检**：`python -X utf8 scripts/preflight_check.py` 必须退出码 0；详见 `docs/RELEASE_CHECKLIST.md`。


---

## 10. v3.29.0 新增结构（P0/P1/P2 题材能力）

| 路径 | 说明 |
|---|---|
| `scripts/genre_profile.py` | 题材上下文加载：module_policy / style_weights / style_axes / 词包 + learned 叠加、通用回退 |
| `scripts/genre_router.py` | 题材路由（多标签/置信度/人工覆盖）+ feedback / promote（≥3 本）/ rollback / status |
| `scripts/genre_regression.py` | 真书样本回归 + 题材×模块覆盖矩阵（未验显式标缺） |
| `assets/genre-profiles.json` | v2.0，12 题材策略（module_policy / style_weights / style_axes / extra_aliases） |
| `assets/genre-packs/*.json` | 12 题材词包 + `_generic.json`；`learned/*.json` 升晋包；`_snapshots/` 回滚快照；`_feedback.jsonl` 候选库 |
| `assets/genre-coverage.{json,md}` / `docs/genre-coverage.html` | 回归输出：样本回归、题材覆盖缺口、题材×模块矩阵 |
| `references/44-genre-router-and-evolution.md` | P0/P1/P2 说明、命令、格式与验收边界 |
| `<项目>/deep-dive/genre/genre-route.{json,md,html}` | 单书题材路由产物（optional 模块 `genre_route`） |
