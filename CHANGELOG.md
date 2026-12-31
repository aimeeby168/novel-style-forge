# Changelog

本项目遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/) 风格与语义化版本（SemVer）。
Skill 内显示版本为 `v3.29.0`，仓库发布版本号为 `3.29.0`。

## [3.29.0] - 2026-12-31

### Added
- P0 题材策略层：`assets/genre-profiles.json` 升 v2.0（module_policy / style_weights / style_axes / extra_aliases / pack 引用）。
- P0 题材路由器：`scripts/genre_router.py`（route/active/feedback/promote/rollback/status）与 `scripts/genre_profile.py`；`deep_dive.py genre` 转发；`genre_route` 注册为 optional 模块并自动刷新总入口。
- P1 题材词包：`assets/genre-packs/*.json`（12 题材 + `_generic.json`，7 类词表；learned 叠加与通用回退）。
- P2 多题材回归：`scripts/genre_regression.py`、`assets/genre-coverage.{json,md}`、`docs/genre-coverage.html`；自动进化 ≥3 本不同书晋升与版本快照回滚。
- 新增 `references/44-genre-router-and-evolution.md`。

### Changed
- `pipeline.py`：默认按题材 module_policy 自动裁剪不适用模块，`--no-auto-genre` 可关闭，`--only/--all` 显式优先，auto_confirm 依赖自动过滤；plan JSON 增加 `auto_skipped_modules`。
- `health_report.py`：题材不适用模块统一标「不适用」，不计缺失/重跑/依赖缺口。
- `style_gap.py`：五层层分 = 层内均分 × 题材权重（新增 raw_score/weight 字段），报告新增 genre_profile。
- `narrator_profile.py`：新增 style_axes（五风格轴）与 genre_profile（目标倾向 + learned 应用数），MD/HTML 展示。
- `assets/module-registry.json` 升 v1.7（35 模块，新增 genre_route）；`preflight_check.py` 增补 P0/P1/P2 脚本与 references/44。

## [3.28.0] - 2026-12-31

### Added
- 拆解→仿写桥接层 `scripts/imitation_bridge.py` + `references/43-imitation-bridge.md`：读取 narrator-profile / coding-report / style-gap，输出 `imitation-pack/imitation-pack.{json,md,html}`（写前约束卡、章节施工模板、换风格动刀清单）；缺来源跳过、不伪造；`check --draft` 对试稿验货（有 warn 返回 1）。
- `deep_dive.py imitation` 转发子命令。
- `coach.py` 接入：`build_write_brief` 自动并入 `imitation` 模块与 `write-brief.md`「1.5 仿写桥接包」节；`_cross_module_checks` 把桥接验货转为跨模块 warn/info 并进入重写指令；`review` 的 300 字验货附带 imitation；`init_coach` 自动补建桥接包。`coach.py` 升 v3.13.0。
- `style_spec.py`（升 v3.6）`verify_draft` 新增可选 `imitation` 参数与 `imitation_checks` 输出；`dispatch_spec verify` 自动读取/组装桥接包；MD/HTML 新增「🧩 仿写桥接检查」节；桥接 warn 写入 `fixes`，七参数通过时把结论降为“需修改（仿写桥接预警）”；同步修正长句改写建议 35→30 字。

### Fixed
- `coach.review` 在 `coach-map.json.source` 为字符串（健康修复写入）时崩溃：回退读取 `spec/style-spec.json.source.path`；`genre` 非字典时同样兼容。

### Changed
- `assets/module-registry.json` 升 v1.6，登记 optional 模块 `imitation_pack`，在 `coach/coach-map.html` 与 `spec/style-spec.html` 挂「🧩 仿写桥接包」子入口。
- `preflight_check.py` REQUIRED/CORE_CLIS 增补 `imitation_bridge.py` 与 `references/43-imitation-bridge.md`；版本号同步 v3.28.0。

## [3.27.0] - 2026-12-31

### Added
- 叙述者态度 14 维规格卡 `scripts/narrator_profile.py` + `assets/narrator-attitude.json`：A1 叙事距离/A2 叙述者人格/A3 知情与可信度/A4 时间姿态/A5 插话方式；B1 评价介入度 0–5/B2 语调主调+辅调/B3 情绪温度 0–5/B4 价值站位/B5 幽默机制；C1 暴力与惨烈处理/C2 抒情与留白/C3 称呼与命名/C4 镜头与注意力。默认抽开篇+中段+80% 处 3 章，自动给候选档位/置信度/≤30 字短证；`narrator-profile-manual.json` 可覆盖档位/主辅调/煽情度/固定资产；4 条组合禁忌自动检查（零度叙事+高频煽情、隐形透明+破第四面墙、毒舌旁白+悲悯主调、可靠限知+预告式剧透）；煽情度 0–5 标尺，抽样波动 range>2 档告警；`--old` 输出目标风格×旧作 14 维对照；输出 `narrator-profile/narrator-profile.{json,md,html}` 与人工模板；`deep_dive.py narrator-profile` 等价转发。
- 四级粒度作业台 `scripts/deep_coding.py` + `assets/coding-taxonomy.json`：tier 3/10/30/full 四档抽样纪律（含可下/禁止结论）；6 章型 IN/CF/PA/TR/EM/TW；H1–H8 章末钩子；单章六要素候选、零增量章占比、信息增量；场景切分与场景六问候选（目标/阻碍/升级链≥3级/转折/代价/退出状态）、T1–T6 转场、停留字数分型、战斗场景估算；L4 固定口径（句长按句号问号叹号切、短句≤12、长句≥30、对白不含标签、标点每千字、感官配比、修饰密度、高频动词、10 句句式模板≤30 字）；反证门禁（零增量>20%、连续 H8>2、反例章解释率≥80%、双盲复拆偏差>10%、删改测试记录）；`coding-manual.json` 可覆盖章型/钩子/六要素/场景并写 validation；`--previous` 比较 L4 核心指标偏差；输出 `coding/coding-report.{json,md,html}` 与人工模板；`deep_dive.py deep-coding` 等价转发。
- `references/41-four-level-workbench.md`、`references/42-narrator-attitude.md`。

### Changed
- `scripts/style_gap.py` 升 v1.1.0：新增 `--sample-tier 3/10/30` 自动选章；自动读取双方 `narrator-profile.json`（解包报告外壳 `target`），在 MD/HTML 增加「叙述者态度 14 维对照（可选子卡）」与禁忌提示；skill_version 写 3.27.0。
- `assets/style-gap-policy.json` 抽样上限 12→30、长句口径标签改 ≥30 字；`scripts/style_spec.py` 与 `verify_draft` 长句阈值 35→30，`references/19-style-spec-and-coach.md` 同步。
- `assets/module-registry.json` 升 v1.5，新增 optional 模块 `narrator_profile`（`narrator-profile/narrator-profile.html`，priority 26）与 `deep_coding`（`coding/coding-report.html`，priority 27），并在 `spec/style-spec.html`、`plot/plot-map.html` 挂子入口。
- `scripts/deep_dive.py` 新增 `narrator-profile`、`deep-coding` 转发；`scripts/preflight_check.py` REQUIRED/CORE_CLIS 增补两脚本、两策略文件、两手册。
- 版本号同步 v3.27.0（VERSION / SKILL.md / README.md / docs/DIRECTORY_STRUCTURE.md）。

## [3.26.0] - 2026-12-31

### Added
- 换风格诊断卡 `scripts/style_gap.py`（v1.0.0）+ `assets/style-gap-policy.json`：目标风格项目 × 旧作项目的跨作品对照层。自动读取 `book-map/spec/opening/plot/characters/martial/combat/craft/entity-index`，并回原文抽样章节补齐五感通道配比、叙述者态度、心理距离、每千字新设定数、事件拍点/单场景字数、代价词频等代理指标；输出 `style-gap/style-gap.{json,md,html}` 与人工覆盖模板；支持 `template` / `build`、`--target-chapters/--old-chapters/--manual/--focus-layers/--no-write/--json`；`deep_dive.py style-gap` 等价转发。
- 五层 12 项：语言指纹（句长段落/对白旁白/词频感官/叙述者态度）→ 叙事机制（视角距离/信息投放）→ 节奏骨架（事件场景/张力爽点/章末断点）→ 人物与设定（功能位称呼/升级代价）→ 商业契约（开篇契约）。数值差距分按指标口径归一化，分类不一致记 70，单项取差距最大 2 个子指标均值，层分为层内均分。
- 可迁移性三分法：`must_keep` 风格内核 / `replaceable_shell` 题材外壳 / `personal_signature` 个人习惯；每个核对项带默认标签，`transfer_overrides` 可人工改写；通用规则层零专名。
- 主攻 1–2 层与硬指标卡：层分排序取 1–2 层（第 2 层需达 `max(8, 0.6×第 1 层)`；人工指定最多 2 层，超出截断告警）；主攻项每层取最强项；硬指标最多 3 条，阈值按“旧作→目标”75% 差距收敛线；报告内置五步落地流程与 2 万字复检。
- 人工覆盖 JSON（`style-gap-manual.json`，输出目录下存在即自动读取）：支持数字/百分比/分类覆盖、三分法标签覆盖、主攻层/主攻项、人工硬指标与逐项备注；未知键与无效值写 warnings 不崩溃。
- 二手拆解稿回原文门禁：按 `project.json.source → book-map.source.files → spec.source → opening.source` 定位原文实际抽样；`source_recheck.all_verified` 记录是否已读原文；源文不可读时留空并警告、不伪造。
- 自包含 HTML5+CSS3+emoji+原生 JS：层筛选、只看本轮动刀项、全部展开/收起、复制本轮结论/硬指标卡/人工覆盖模板、CSS 差距条；移动端单列适配。
- `assets/module-registry.json` 升 v1.4：登记 `style_gap` 为 optional 模块（未生成不报健康缺失；生成后由「七参数规格卡」卡片挂 `🎭 换风格诊断卡` 子入口，刷新总入口，不计孤儿页）。
- `references/40-switch-style-gap.md` 手册；`preflight_check.py` REQUIRED/CORE_CLIS 增补 `style_gap.py`、`assets/style-gap-policy.json`、`references/40-switch-style-gap.md`。

### Changed
- `deep_dive.py` 新增 `style-gap` 转发子命令；`VERSION`、README 顶部徽章与版本亮点、SKILL.md、docs、CHANGELOG 同步至 v3.26.0。

### Fixed
- 修复“单本拆解强、跨书换风格缺统一量化对照与主攻取舍”的缺口；用一份核对清单固化“五层 12 项 + 三分法 + 只动 1–2 层 + 硬指标 + 2 万字复检”。

### Verification
- 两样本回归（《晚唐藩镇，天下第一节度使》×《让你氪金修仙，没让你包养女剑仙》）：四件套生成、JSON/MD/HTML 完整、内嵌 JS `node --check` 通过、`source_recheck.all_verified=true`、0 warnings；默认主攻层「语言指纹 / 人物与设定」，硬指标 3 条；人工覆盖（数字 75/40、备注、三分法标签、`focus_layers=语言指纹`）生效；`--focus-layers` 三层触发截断警告；源文缺失临时项目输出缺源警告且不伪造代理值；`deep_dive.py style-gap` 转发正常。

## [3.25.0] - 2026-12-31

### Added
- 人工复核台 `scripts/review_ui.py`：`build` 生成单文件交互 HTML `_forge/review.html`（搜索/模块/优先级/状态筛选 + 通过/驳回/改名/合并/不确定/备注 + localStorage + 导入导出 `review-decisions.json`）；`apply --input` 幂等写回 `_forge/feedback.jsonl`（`review-applied.json` 防重复，`review-decisions.jsonl` 留审计，`review-results.json` 汇总）；`--dry-run`、`--rerun-auto`；`auto_confirm.py` 运行后自动生成复核台并在 `auto-confirm.html` 挂入口。详见 `references/37-review-console.md`。
- 连载增量更新 `scripts/incremental_update.py`：`check / run / status`；`_ops/incremental-state.json` 保存源文件 sha256/size/mtime、章节数、逐章摘要、最近三章与历史（最多 20 条）；检测新增/删除/修改章节；默认只重跑 `book_map/characters/plot/timeline/economy/opening/tags`（`--modules` 覆盖，`--all` 全量）；pipeline 成功后自动 `auto_confirm` + `health_heal --smart` + `consistency_audit` + `ops_audit`；写 `_ops/incremental-report.{json,md}`；失败不推进基线；`--baseline-only`、`--force-run`、`--dry-run`、`--no-post` 等开关。详见 `references/38-incremental-update.md`。
- 跨模块一致性审计 `scripts/consistency_audit.py check`：10 项检查（章节号越界、summary.chapters 对齐、重复章号 info、世界关系端点、武学门派、人物关系端点、身份人物、敌方选中对象、秘籍标题、同名多类型 info），输出 `consistency/consistency-report.{json,md,html}`；`--strict` 仅 error 失败；接入 `pipeline.py` 收尾（`_post_consistency`）与 `ops_audit.py` 摘要/问题汇总；`project_space.scan_links` 将 `consistency/` 视为运维页，不计孤儿页。详见 `references/39-consistency-audit.md`。
- `preflight_check.py` REQUIRED/CORE_CLIS 增加 `review_ui.py`、`incremental_update.py`、`consistency_audit.py` 与 `references/37–39`；回归：晚唐/氪金两样本复核台生成与 apply 幂等、增量基线建立/无变化跳过/临时项目新增一章只跑 book_map 成功、一致性 0 error / 0 warning / 2 info、`ops_audit --strict` 0 error、孤儿页 0。

## [3.24.0] - 2026-12-31

### Added
- 健康缺失智能修复 Phase A（三省六部）：`health_heal.py --smart [--dry-run]` + `assets/heal-policy.json` + `references/36-health-smart-heal.md`。`health_report.py` 新增 `自动草稿` / `不适用` / `缺失（无有效抽样卡）` 状态与 `auto_draft`、`not_applicable` 汇总；拆解项目 `retention` 判不适用（写作项目有章节才跑 `retention.py report`）；`author_profile` 有有效抽样卡走 `aggregate`、无卡生成不编造结论的自动草稿骨架；`verify_300` 生成固定原创非正式试稿并跑真实 `spec verify`；`coach` 自动脚手架（题材自动选择并标注待人工复核，不写 review 记录）；`martial_manual` / `enemy_system` 仍只列人工清单（Phase B）。所有写入前快照到 `_ops/heal-backups/<时间>/<相对路径>.bak`，写 `_ops/heal-state.json` / `heal-plan.md`（含回滚与历史）；自动草稿带 `<!-- NSFORGE:AUTO_DRAFT -->` 或 `status=auto_draft`，不算已生成、不进重跑队列、不冒充 `human_confirmed`，正式命令覆盖后自动进阶为“已生成”。样例《晚唐藩镇，天下第一节度使》回归：28 模块 = 已生成 22 + 自动草稿 3 + 不适用 1 + 缺失 2（Phase B），孤儿页 0、`ops_audit --strict` 0 error / 0 warning。
- 健康缺失智能修复 Phase B（六部准备器 `scripts/auto_prepare.py`）：`martial_manual` 有真实 `inputs/martial-manuals.json` 时自动 `manual build --strict`；否则确保 `manual scan` 并按通用门槛（标题 2–8 字、非人物/泛词/成语噪声、功法命名特征、类型、confidence≥0.75、显式名称证据）筛候选，有合格候选生成草稿 JSON → `manual build` → 标 `auto_draft`，无合格候选只生成 prepare-only 自动草稿页（不编造秘籍）。`enemy_system` 有真实 `enemies/cards` 时自动 `enemies aggregate --strict`；否则确保 `enemies scan` 并过滤泛称/副词/身体碎片/候选分<75/无原文片段，调用 `enemies prepare` 生成模板/证据包/提示词，再写仅取证准备的 `enemy-system.*` 自动草稿（不写卡、不伪造敌方结论）。`module-registry` 将 `enemy_system` 设为总览卡片避免孤儿页；`heal-policy.json` 升 1.1.0；`references/36-health-smart-heal.md` 同步 Phase B。回归：历史军镇样本 manual 45 单元全部淘汰→仅准备页、敌方 30 候选择 8 个；仙侠样本 manual 筛出 8 部功法（潮汐诀/潮生诀/沧海诀/健体神功/战斗经/引气诀/归元真功/修魔功）→草稿 build，敌方过滤噪声后选 8 个；两样本健康均 22 已生成 + 5 自动草稿 + 1 不适用 + 0 缺失、孤儿页 0。
- 新增门下省自动确认引擎 `scripts/auto_confirm.py`（v1.0.0）与 `assets/auto-policy.json`：按策略规则+原文证据，对人物/世界/经济/百艺/人情味/剧情/打斗/标签/知识/健康候选自动判定 `auto_confirmed / auto_rejected / review`，输出 `_forge/auto-decisions.jsonl`、`_forge/auto-confirmed.json`、`_forge/review-queue.{json,md}`、`_forge/auto-cards/<module>.json`、`_forge/auto-confirm.html`；自动结论不修改原始产物、不冒充 `human_confirmed`。
- `assets/pipeline-defaults.json` 新增 `arts_taxonomy` 与 `auto_confirm` 模块（默认流水线 23 模块，`auto_confirm` 依赖全部默认模块并用 `--strict`）；`deep_dive.py` 新增 `auto-confirm` 转发子命令；`ops_audit.py` 增加自动确认审计（缺 evidence / 缺 review-queue 记 error）；`project_space.py` 跳过 `_forge/` 运维页。
- `references/35-auto-confirm.md`：门下省自动确认引擎手册（输入输出、策略、审计边界与回滚/复核流程）。
- 同步修复新样本《让你氪金修仙，没让你包养女剑仙》暴露的确定性 BUG：
  - `text_structure.py` / `book_scan.py`：章节标题章号后必须为分隔符/空白/行尾并限制长度，避免卷名/回合名误切；重复章号保留原号并标 `chapter_no_source=title_duplicate`，不再级联成候选序号。
  - `character_atlas.py` / `assets/character-taxonomy.json`：扩充称谓/物品/动作碎片停用与姓氏规则，人物由 197 降至 121，清掉“陈怀安看/师尊/本尊/天精玉髓”等。
  - `world_atlas.py` / `assets/world-taxonomy.json`：过滤叠字尾、数词/量词开头、称谓/情态/成语断片、重复后缀与误拼碎片，清掉“灵犀谷谷/剑阁阁/刀宗宗/门大殿/长风破浪会”等报告点名畸形名。
  - `knowledge_map.py`：`_book_char_map` 支持 `characters/characters.json` 的 `chapter_mentions` 回退；`combat_atlas.py`：总字数统一为去空白字符数（样本 2,581,006，与 book-map 一致）；`arts_atlas.py`：过滤类别/泛词/动词碎片并只统计有证据的 `classes_present`；`human_texture.py`：提案/自动添加/旧词典合并均剔除战斗动作反例；`timeline_atlas.py`：无主角配置时按提及/对白回退前 5 主角；`economy_atlas.py`：拒绝单词/形容词/数量短语标签；`health_report.py`：尊重 pipeline `output_override`，`enemies` 不再误报缺失。
  - `pipeline-defaults.json`：`spec` / `knowledge` 追加 `tags` 依赖，样本 `spec.genre` 由 tags-profile 得出而非 default。

### Changed
- README 版本亮点区新增 v3.24.0 条目并置顶（SemVer 严格降序）；SKILL.md、docs、references 与 CHANGELOG 同步版本说明。

### Fixed
- 修复重复章号导致章节号级联错位、章节标题误切、人物/世界/百艺噪声、knowledge 依赖与角色回退、combat 总字数口径、timeline 主角为空、economy 标签质量与 health 对 enemies 的误报。
- 标签频道改为**只展示参考、不进入人工复核**：`tag_profile.py` 输出 `channel.display_only=true` / `review_required=false`，不再提示“建议人工确认频道”；`auto_confirm.py` 的 `tags.channel` 走展示专用规则 `tags.rule.channel_display_only`（带证据但不入复核队列），主分类/阶段漂移仍按原门禁。
- 新样本《晚唐藩镇，天下第一节度使》（1478 章 / 3,034,984 字）回归补充修复：historical 叙事下人物图谱过滤“实名+忽然/当即/恭敬/有些”等动作/语气碎片与官职称号（260→160，清掉“至于/马蹄/俗话/李籍忽然/陈刺史”等）；`arts_atlas` 对“丹/散/符/傀儡”等歧义后缀加语境校验，清掉“契丹/四散/烟消云散/于乾符/天子形同傀儡”等 16 条噪声（arts 实体归 0，不再误建卡）；`economy_atlas` 收紧价格标签校验（8→2，只保留“工资/租金”，清掉“一匹千里马一/世一包/加上一次/说一个鸡蛋”等）；`style_thresholds.guess_genre_from_tags` 改为只按标签主分类严格匹配，避免“历史古代”被通用别名“历史”误配为“历史谍战”，未命中时诚实回落 `default`；`world_atlas` 补过滤“返幽州/抵达幽州/夺取幽州/支军队/大朝会”等叙事短语碎片；样本复跑 23/23 ok、audit 0/0、auto_confirm 548 判定｜380 自动确认｜42 驳回｜126 复核｜77.0%。
- 验证：样本 1156 章完整流水线 23/23 ok，`ops_audit --strict` 0 error / 0 warning，`health` 22/28（缺 6 项均为人工材料/可选聚合），`auto_confirm` 525 判定｜376 自动确认｜31 自动驳回｜118 待复核｜自动确认率 77.5%。

## [3.23.0] - 2026-12-31

### Added
- 新增拆解流水线运行治理骨架（“三省六部”职责分离）：
  - `scripts/pipeline.py`：DAG 计划/调度 CLI（`plan / run / resume / status`），默认 21 个自动扫描模块，默认并发 2（1–4 可配），超时/重试、失败阻塞传播、统一收尾 `index` + `ops_audit`。
  - `scripts/run_ledger.py`：运行账本 `_ops/execution-ledger.jsonl`、每模块日志 `_ops/runs/<run_id>/*.log`、项目锁 `_ops/locks/project.lock`、交接卡 `_ops/handoff/<module>.{json,md}`、流水线状态 `_ops/pipeline-state.json`（北京时间）。
  - `scripts/ops_audit.py`：统一运行审计（模块最后状态、期望产物存在/非空/JSON 可解析、源文件指纹、交接卡、健康摘要），输出 `audit/run-audit.{json,html}`。
  - `assets/pipeline-defaults.json`：21 模块流水线默认配置（命令模板、依赖、并发/超时/重试、`output_override`）。
  - `references/34-pipeline-and-audit.md`：流水线、账本、审计与断点续跑手册。
- `deep_dive.py` 新增 `run` / `audit` 转发子命令；直接运行单个模块时也会使用项目锁、写运行账本与日志；支持 `NSF_NO_POST=1` 跳过全局收尾。
- `human_texture_full.py` 接入项目锁、运行账本/日志与 `NSF_NO_POST=1`，与流水线并发运行兼容。
- `preflight_check.py` 将流水线与审计脚本、配置和手册纳入必需文件与核心 CLI 自检。

### Changed
- `project_space.scan_links` 跳过 `audit/` 目录，运行审计页不再被误计为模块孤儿页。
- `ops_audit` 识别流水线自身在收尾阶段持有的项目锁，不再产生 `PROJECT_LOCKED` 误报警告。

### Fixed
- 修复拆解模块只能手动逐个执行、缺少并发调度/运行级审计/断点续跑/失败交接的问题。
- 修复流水线收尾审计自锁误报与审计页孤儿页误报。
- 验证：21 模块小样本全跑成功（21/21 ok，index/audit exit=0，abort/续跑/交接卡清理通过，审计 0 error / 0 warning）。

## [3.22.2] - 2026-12-30

### Added
- `scripts/preflight_check.py` 新增 `check_readme_version_highlights()`：校验 README 顶部「版本亮点」区必须按 SemVer 严格降序、最新版本与 `VERSION` 一致并置顶、同一版本不得重复；违规直接退出码 1。
- `docs/GITHUB_STANDARD.md` 与 `docs/RELEASE_CHECKLIST.md` 补充发版规则：新版本条目一律插入 README 版本亮点区顶部，禁止追加到底部；Release 正文如列多版本也按降序排列。
- `scripts/retention.py` 升 `v1.1`，新增 `report` 子命令与 `build_report()` / `render_report_md()` / `render_report_html()`：把逐章体检汇总为 `retention-map.{json,md,html}` 总览页（六格统计：体检章数/已冷读/平均指数/P0/补偿债/真实数据，全章追读指数走势条按 ≥65 绿、50–64 黄、<50 红分级，逐章表含来源、钩子、红黄灯、补偿债与一句话诊断，附「怎么把它变成结论」四步）；`--out` 可指定输出目录（默认项目根 `retention/`，接入 deep-dive 时用 `<deep-dive>/retention`）。
- `assets/module-registry.json` 新增 `retention` 模块条目（id `retention`、名「读者体验·追读体检」、html `retention/retention-map.html`、deps `["book_map"]`、icon 📖、dashboard_card + health_tracked），注册表版本升 `1.3`。

### Changed
- `assets/module-registry.json` 中 `health` 模块 `priority` 由 26 调整为 27，让「读者体验」排在健康总览前一位。
- `README.md` 效果预览新增「物价与交易」「打斗场景拆解」「读者体验·追读体检」三张真实截图与说明；总览页说明由 25 模块 / 2126 实体 / 850 别名更新为 28 模块 / 2725 实体 / 1371 别名 / 50 同名组，健康总览改为 27/28 已生成 + 1 占位。

### Changed
- 重新整理 `README.md` 顶部「版本亮点」区：补齐 v3.14.0–v3.22.2 各版本说明，统一为完整三段版本号，按 SemVer 降序排列（v3.22.2 最新置顶），修复此前 v3.22.1 追加到底部、v3.12 置于顶部等乱序问题。
- `VERSION`、`SKILL.md`、`README.md`、`docs/DIRECTORY_STRUCTURE.md` 同步到 `3.22.2` / `v3.22.2`。

### Fixed
- 修复 README 版本亮点随更新追加而失去顺序、旧版本（v3.12）长期占据顶部的问题；后续发版由 `preflight_check.py` 自动拦截乱序。

## [3.22.1] - 2026-12-30

### Added
- `combat` 词表升至 v1.1：新增 `combat_context_cues`（真实冲突线索）、`non_action_cues`（否定/悔恨/假设等非实际动作线索）与 `micro_strong_cues`（短冲突强结果词）。
- 新增通用兵器/动作/身体/空间/结果词：银针、金针、毫针、针灸针、飞针、手术刀；甩出/射出/扎在/扇在等动作；脸上/脸颊/手臂等落点；诊室/包间/走廊等室内空间；打懵/眼冒金星/倒吸一口凉气/失去战斗力等结果。
- 新增场景类型 `subdue`「短冲突/一击制敌」（巴掌、耳光、针具制敌、一脚踹飞、瞬间制服等），类型标签用于规律归纳与写前约束。

### Changed
- 医疗/专业语境过滤改为“专业/医疗术语 + 无冲突线索 ⇒ 排除”：出现银针/针灸/针刺/进针/行针/患者等术语但缺少保镖/偷袭/缩了回来/失去战斗力等冲突线索才排除；有真实冲突线索的银针制敌仍识别。
- 场景切分新增短冲突单段规则：候选段自身需 ≥2 动作词、≥1 受击/结果词、身体落点或强结果词、分数 ≥4.5 且 ≥20 字；不得只靠吸收的前后文满足条件（修复“骨折说明 + 拍后脑勺”类误报）。
- `_extract_actions` 跳过否定/悔恨等非实际动作分句；局部拟声字集加入“嘶”。

### Fixed
- 修复医疗/针灸治疗段落被误判为打斗（如“睛中穴刺法”“地仓透颊车”等，以及“股骨骨折说明 + 拍后脑勺”）。
- 修复医题材与都市短冲突漏报：银针甩出制敌、保镖被扎手臂失去力气、巴掌打懵/扇在脸上等可识别；《医术好就是可以为所欲为》685 章 3 个误报 → 9 个真实短冲突场景。

### Notes
- 回归验收：《乡村神医》91 场 / 7976 字；《葬神刀》568 场 / 53034 字；《医术好就是可以为所欲为》9 场 / 501 字（另已生成角色图谱；缺口仅余 martial 招式与 world 地点）。
- 自动识别仍为启发式，误报用人工卡 `exclude` 或 `evolve.py record --module combat --kind reject` 校准。

## [3.22.0] - 2026-12-30

### Added
- 新增打斗场景描写拆解模块 `scripts/combat_atlas.py` + `scripts/combat_report.py`「Combat Atlas」：`deep_dive.py combat scan <源> --out <deep-dive>` 自动识别打斗场景，拆解场景类型、节奏拍点、动作链、胜负代价、文笔节奏与反例，输出 `combat/combat-map.json`、`combat-map.md`、`combat.html`、`combat-brief.md`、`scenes.jsonl`、`combat-local.json`、`proposals.json` 与 `cards/combat-card.template.json`；`query` 支持按章/类型/反例/关键词查询；`promote --confirm` 支持人工晋升跨书提议。
- 新增通用词表 `assets/combat-taxonomy.json`（零专名）：动作/受击/兵器/空间/身体/速度/拟声/结果/场景类型/节奏拍点/反例规则/非打斗语境过滤；单书新动作词与拟声词自动发现并写入本书 `combat/combat-local.json`；跨 ≥3 本书复现的本地词只生成 `proposals.json`，人工 `promote --confirm` 才写入 `assets/combat-learned.json`（带 version）。
- 人工卡 `combat/cards/*.json` 支持覆盖类型/参战人/地点/结果、`force` 强制新增、`exclude` 排除误报；反馈通过 `evolve.py record --module combat` 记录，扫描时统计 `confirm_rate` 并标注 `needs_review` / `trusted`；跨书账本写入 `state/combat-ledger.json`。
- 接入：`deep_dive.py` 新增 `combat` 子命令；`assets/module-registry.json` 注册 `combat`（优先级 17，dashboard/health 自动识别）并新增 `combat_scene` 类型；`report_policy.py` 增加“打斗场景描写”学与不学/版权红线；`entity_index.py` 将每场打斗作为 `combat_scene` 并入统一索引；`coach.py` 的 `write-brief` 新增「7.6 打斗场景（combat）」；`preflight_check.py` 必检/核心 CLI 加入 combat 脚本、词表与文档。
- 文档：`references/33-combat-atlas.md`（命令、字段、自识别与进化、人工卡、反例规则与边界）。

### Notes
- 自动识别与反例为词表+位置+比例规则，存在误报/漏报，需人工复核；误报可用人工卡 `exclude` 或 `evolve.py record --kind reject` 校准。跨书晋升不会自动改通用词表。

## [3.21.0] - 2026-12-30

### Added
- 新增拆解侧 `scripts/economy_atlas.py`「物价与交易拆解（P1）」：`scan` 从对标小说 txt/目录自动抽取货币单位、价格/工价、收入、交易候选、债务赊账与购买力，输出 `economy/economy-map.json`、`economy-map.md`、`economy.html`、`economy-brief.md`、`economy/prices.json`、`economy/transactions.jsonl` 与人工卡模板；`query` 支持按章/关键词/单位查询。
- 新增通用词表 `assets/economy-taxonomy.json`（零专名）：货币单位/别名、价格类别、交易/债务/收入线索、数量后缀、名词后缀与歧义词排除；支持未知货币单位自识别（数字+币/晶/石，跨≥2章且≥3次并有交易语境）写入 `<deep-dive>/economy/taxonomy-local.json`，人工卡可覆盖同名自动条目。
- `deep_dive.py` 新增 `economy` 子命令；`assets/module-registry.json` 注册 `economy` 模块（优先级 10，dashboard/health 自动识别）；`report_policy.py` 增加“物价与交易”学与不学/版权红线；`entity_index.py` 将价格条目以 `price_item` 并入统一索引；`coach.py` 的 `write-brief` 新增「7.5 物价与交易（economy）」；`preflight_check.py` 必检/核心 CLI 加入 `economy_atlas.py`。
- 文档：`references/32-economy-atlas.md`（P1 说明与边界）。

### Notes
- 自动抽取为候选线索，不是原文定论；歧义单位（块/两/钱/文）与歧义词（面/房/车/丹/散）已做语境过滤；未抽出具名事项的金额只进 `misc_amounts` 统计，不污染价格表。

## [3.20.4] - 2026-12-30

### Fixed
- `number_audit.py` 的 `to_num()` 把数值 0 当成空值（`s or ""`），导致 `expect: 0` 的等式规则报“无法计算”；改为仅 `None` 视为空，0 可正常参与校验。第7章 `100 - 20 - 80 = 0` 已作为回归用例通过。
## [3.20.3] - 2026-12-30

### Changed
- 读者体验台账拆分：根部 `读者体验台账.md` 只保留总览表（追读指数/等级/三画像续读分与弃读点/作者判定/补偿债/分章链接）；每章独立 `chapters/第N章-*/读者体验.md`（一句话诊断、八项体检原文证据、三画像冷读、修改动作、作者判定、补偿债）。`retention.py score` 一次刷新总览与各章读者体验。
## [3.20.2] - 2026-12-30

### Added
- `retention.py score` 自动刷新项目根目录 `读者体验台账.md`：人看的单文件汇总（总览表：追读指数/等级/三画像续读分与弃读点/作者判定/补偿债；分章：一句话诊断、红黄灯、八项体检、兑现与章末钩子原文证据、三画像冷读、修改动作、作者判定、单章文件链接）。
- 与机器账本分工：`world/retention-ledger.json` 存分数/补偿债供脚本与 brief/evolve 读取；`读者体验台账.md` 供作者一眼看读者体验走势；单章细节仍在 `chapters/第N章-*/retention.md`。
## [3.20.1] - 2026-12-30

### Added
- 新增 `scripts/number_audit.py`「章后数字/时间核对」：读取 `world/numeric-facts.json` 的 `equations`（可计算算式）、`forbidden`（已翻车写法）、`guards`（正确写法防回归）；自动识别“X年…今年Y…整整N年”用 60 干支表验年差；产出 `chapters/第N章-*/number-audit.md`（自动校验 + 五问核对法 + 本章数字/时间/序数词上下文清单）。
- `forge_assist.py qa` 新增「3.6 数字与时间核对」，错误计入“改哪几处”；`forge_assist.py brief` 新增「1.7 数字口径卡」（日历锚点/账本值/硬算式/禁用写法/本章守卫，写前防呆）；SKILL.md 每章固定动作/验收清单/目录与按需读取同步加入；`references/31-number-audit.md`。
- 首轮前 5 章审计回修：第1章“两个字→三个字”、`上个月今日该结→今天该结`；第2章 `四月初七→五月初七到初十`、补明二十文是娘枕席下应急钱；第3章 `念到第九个→第十一个`、`整整十一年→整整十年，正好满期`；辛卯→庚寅全书同步；第5章 `昨天还一百→初十还了一百`、出工口径改“头十天已领100 + 剩下二十天200被扣”、木牌只认初一到初十十道痕。

### Fixed
- `economy_check.py balances` 的 `summary` 把派生负债账户 `debt_total` 重复计入，导致负债/净资产翻倍（《我不是杂役》40→20、-40→-20）。

## [3.20.0] - 2026-12-30

### Added
- 新增 `scripts/economy_check.py`「物价与记账 P0」：`check / brief / balances` 三子命令；支持 `--chapter`、`--strict`、`--json-out`、`--no-text`。
- 写作侧经济层三文件：`world/prices.json` 升级 schema v2（`category/status/region/period/price_min/price_max`，兼容旧 `value`）；新增 `world/economy-journal.jsonl`（meta + append-only 交易流水）与 `world/economy-balances.json`（由流水自动重算）。
- 校验规则：JSON/重复 id/账户未定义、成交流水缺 amount、`qty × unit_price != amount`、引用不存在 item_id、成交使用 `status=待定` 价格、单价偏离已定价格/超区间、账户余额低于下限、与 `world/ledger.json` 变量（cash/debt_last_month/debt_this_month/debt_total）对账；正文金额未登记/现金口径不一致报 WARN（`--strict` 返回 1）。
- `chapter_commit.py`：提交前预检经济层（ERROR 未 `--force` 中止）；patch 支持 `economy_transactions` 追加流水并重算 balances；快照/回滚覆盖 prices/journal/balances；`commit.json.economy` 记录新增流水数、ERROR/WARN、forced、余额；支持 patch 中 `ledger_var_*` 预演后再与经济层对账。
- `forge_assist.py`：`brief` 输出「1.6 物价与账本（经济层）」；`qa` 输出「3.5 物价与记账」并把 ERROR/WARN 计入「改哪几处」。
- 文档：`references/30-economy.md`；`preflight_check.py` 必检与核心 CLI 加入 `economy_check.py`。
- 首跑《我不是杂役》1–4章：`prices.json` 升 v2 并补登记「回春堂抓药定钱 80 文」；流水 3 条（工钱+100 / 还旧账-100 / 本月添药钱+20），余额 cash=0、debt_last_month=20、debt_this_month=20、debt_total=40；检出 1 条 WARN（第2章正文「手里就二十」≈20文 vs 流水现金 0 文）。
- `novel-direction-forge/scripts/settings_check.py`：价格条目缺 `value` 时接受 `price` 字段，兼容 v2 schema。

## [3.19.1] - 2026-12-30
- 新增爽点密度信号 `LOW_PAYOFF_STREAK`（P1）：连续两章 `payoff ≤ 2` 触发，提示“缺少可出口气的波峰”，下一章必须补一次明确小兑现/打脸/拿到资源，并把结算写在场面上（有人看见、对手受损或主角实利落袋）。
- `retention-defaults.json` 增 `low_payoff_max`/`low_payoff_streak_trigger` 与进化规则 `R-PAYOFF-DENSITY`；`_detect_codes` 支持跨书统计该信号。
- 踩坑回写：爽文不能只看单章有没有兑现，还要看“连续压抑”的密度；已有 `ZERO_PAYOFF_STREAK` 只卡 0–1 分，改成再加一条 ≤2 分连续预警。

## [3.19.0] - 2026-12-30

### Added
- 新增 `scripts/retention.py`「追读体检与自我进化」：
  - 八项体检（开篇留存 0.12 / 主角主动性 0.16 / 本章小兑现 0.18 / 爽点结算质量 0.12 / 压力憋屈节奏 0.10 / 旧疑回收 0.10 / 章末钩子 0.14 / 读懂成本 0.08），加权百分制：≥80 稳追 / 65–79 可追 / 50–64 危险 / <50 重写；默认值在 `assets/retention-defaults.json`。
  - 子命令：`auto`（自动信号）、`doctor`（冷读提示词）、`score`（合并评估→`retention.json/md` + `world/retention-ledger.json`）、`feedback`（作者判定/误报）、`import`（番茄后台读完率/追读率/时长/收益 CSV）、`calibrate`（≥8章评估+真实数据 Spearman 调权，可回滚）、`evolve`（跨书规则候选→≥3本 `--confirm` 晋升/版本/hash/回滚）。
  - 红黄灯：`ZERO_PAYOFF_PASSIVE`/`NO_END_HOOK`/`AUTO_LEDGER_MISMATCH`（P0）、`PAYOFF_CLAMPED`/`COMPENSATION_MISSED`/`NO_RECOVERY_STREAK`/`ZERO_PAYOFF_STREAK`/`SAME_HOOK_STREAK`/`READING_COST_HIGH`（P1）；语义型 `RULE_CONTRADICTION` 由评估卡举证填写。
  - 补偿债：本章兑现≤1 记入账本，下章 `brief` 强制提醒补小兑现。
  - 三画像冷读：老书虫 / 番茄爽文党 / 养书党（0–10 续读分 + 弃读点 + 一句话）；AI/脚本不能自提分，无评估只出自动草稿。
- `forge_assist.py`：`brief` 加「6.5 本章追读目标」（细纲/上章追读分/红黄灯/补偿债/KB 已晋升规则）；`qa` 加「5. 追读体检」并把 P0 计入改哪几处；`drift` 加追读漂移表。
- `chapter_commit.py`：`commit.json` 记录追读摘要；快照/回滚包含 `world/retention-ledger.json` 与 `world/retention-profile.json`。
- `config_loader.py`：`FEEDBACK_KINDS` 新增 `retention_keep / retention_rewrite / retention_misreport / retention_note`。
- 文档：`references/29-retention.md`、SKILL.md 第 7.7 步、质量门禁、踩坑；跨书知识库 `<novel-direction-knowledge>/retention/rules.json`。
- 首跑《我不是杂役》第1–4章：64.8（危险，P0 账目口径矛盾）/ 84.0（稳追）/ 70.8（可追，P1 爽点被掐灭）/ 24.4（重写，P0 整章被动零兑现），第4章记补偿债。

### Fixed
- 无破坏性改动；新增层默认只提示不阻断，`--strict` 才会因 P0 返回 1。

## [3.18.0] - 2026-12-30

### Added
- 新增 `scripts/forge_assist.py`「写作助手」六子命令：
  - `brief` 写前包一键组装（账本状态条 + 文风卡 + 未回收伏笔 + 最近三章摘要 + 角色 state + 禁用词/章长 + 跨书规则 + 可选检索召回），写入章目录 `brief.md` 的 `<!-- AUTO-BRIEF:START/END -->` 块（替换旧块、不伤手写内容）。
  - `qa` 章后一键 QA：串跑 gate_audit + originality + ledger reconcile + check-state，写 `qa.md` 并给「改哪几处（按优先级）」；原创性源文件自动从 `style-learn.json.source_dir → style-profile.json.source.files` 找；只有硬错误返回 1。
  - `drift` 文风漂移看板：逐章 `style_spec.compute_metrics` 对比 `style-spec.json.metric_checks.target`，✓ / △公差外（仍在 genre_range）/ ✗；写 `world/style-drift.md`，`--strict` 有 ✗ 返回 1。
  - `prefill` 六项一致性半自动预填：自动摘出场角色/数字量词/章末/账本条写进 pending 项 note，状态保持 pending 不代判。
  - `branch` 下一章三选一推演：从账本倒计时 + 未回收伏笔 + 卷表生成 A/B/C 三条互斥分支与取舍表，写 `outline/branch-candidates-第N章.md`。
  - `inject` 跨书知识库 `rules.json.promoted` → `project.json.rules.evolve_rules` + `evolve_version/updated_at`；无晋升规则不假装有。
- `ledger.py` 新增 `extract` 子命令：从正文抽日期词/相对时间词/带单位数字并按单位分组，结合账本快照产出 `ledger-patch.draft.json` 草稿（ledger_day / var_deltas / clocks / limits 跨日归零模板），人确认后写进 `chapter_commit` 的 `ledger_*` 字段。
- SKILL.md 新增「第 7.6 步：写作助手（forge_assist.py）」，补 ledger extract 命令与踩坑（qa 源文件路径链、drift 的 △/✗ 口径、prefill 不代判、branch 卷表需人工对照）。

### Fixed
- 无破坏性改动；仅新增脚本与文档。
## [3.17.1] - 2026-12-30

### Added
- `style_forge.py init` 建项目时自动生成空账本 `world/ledger.json`（模板：calendar/days/variables/clocks/limits/holders）。
- `style_forge.py new-chapter` 生成 brief 时自动把 `ledger.render_brief()` 的【写前状态条】贴到 brief 标题下（已有则不重复贴）。

## [3.17.0] - 2026-12-30

### Added
- 新增 `scripts/ledger.py`「长篇账本」：`init` 建 `world/ledger.json`（schema=novel-style-forge/ledger@1）；`check` 自动算账（变量 history 加减守恒、value 与末条 after 一致、derived_from 合计、倒计时 due=start+span、过期未结警告、限额超限报错、跨日未归零提醒、owner/holder 必须是角色 id）；`brief` 输出写前状态条；`reconcile` 扫正文数字与账本对账（支持中文数字，按变量 `patterns` 正则比对）。
- `chapter_commit.py` 接入账本：commit 支持 `ledger_day / ledger_days_add / ledger_var_deltas / ledger_var_set / ledger_vars_add / ledger_clocks_add / ledger_clocks_updates / ledger_limits_add / ledger_limits_updates / ledger_holders_set`；快照与 rollback 纳入 `world/ledger.json`。
- `style_forge.py check-state` 存在 `world/ledger.json` 时自动附带账本校验（错误/警告带 `[账本]` 前缀）。
- SKILL.md 新增「第 7.5 步：账本」小节；references/04 新增 7.7 节。

## [3.16.1] - 2026-12-29

### Added
- `spec verify --placeholder`（`scripts/style_spec.py`）：不给 `--draft` 或显式加 `--placeholder` 时，只写一页**占位说明**（为什么空 / 怎么补 / 补完会得到什么 / 边界），不产出任何验货结论与拟合分，页面带 `<!-- NSFORGE:PLACEHOLDER -->` 标记；输出 `spec/verify/verify-300.{md,html}`，真跑验货时被覆盖。
- `scripts/health_report.py` v3.13.0：识别占位标记，模块状态新增「占位待补」，汇总与页面统计单列一栏（不再把占位混进「已生成」）；`scripts/entity_index.py` v3.13.0：总入口卡片识别占位页，主卡标「占位页 · 待补」、子报告链接标「（占位）」，仍可点击不产生 404。
- `scripts/identity_atlas.py` v1.2 新增自动层服装阶段 `_auto_costume()`：只认「角色名 + 4 字内穿衣动词（穿着/身着/换上/披着…）+ 衣饰词」连读的强证据，按章节位置切早/中/晚三段，产出带章节与短引文、`canon_status=原文线索`；同句里别人的衣服不算到本人头上（先松后严三次收敛，误归属从 5 条降到 0）。这是服化道「服装阶段」长期为 0 的直接原因——该字段原先只有人工卡能填。
- `assets/identity-card.template.json` 补 `characters[].stages`（外衣/中层/内层/下装/鞋袜/发型/配饰 七栏）与 `palette` / `signature_item` 字段说明：模板原来只写了 `life_stages`，照着填永远填不出服装阶段。
- 新增 `scripts/coverage_audit.py`（全量覆盖率审计）：扫全书候选 → 与出卡 JSON 对表 → 用判定表逐条定性（出卡 / 合并 / 非本类 / 噪声 / 待补），输出 `*coverage.md` 报告；**判定率非 100% 返回 1**，把“只写几部就交付”变成过不去的门禁。参数 `--source / --inputs / --verdict / --min-count / --write / --json / --no-fail`，退出码 `0` 全覆盖 / `1` 有候选没结论 / `2` 参数或文件错。
- `SKILL.md` 新增核心铁律第 11 条「全量优先，禁止抽样交付」与独立小节「全量交付铁律（不可抽样）」：四步硬流程（全量候选 → 逐条定性 → 硬门禁 → 交付带账）、门禁命令、禁止清单；质量门禁新增“全量交付已交账”检查项；frontmatter 补触发语（用户强调“每次拆解必须全量/不许抽样”时走该流程）。
- README 新增「全量交付铁律（v3.16.1）」章节：四条规矩 + 示例书实测表（候选 150 / 出卡 30 / 并入 6 / 非本类 20 / 噪声 61 / 待补 37 / 未判定 0 / 判定率 100%）+ 门禁命令；核心能力表新增「全量覆盖率审计」一行。
- 新增 `scripts/check_update.py`：比对本地 `VERSION` 与 GitHub 最新 Release，支持 `--json` / `--quiet`（有新版本才 exit 1）/ `--force` / `--ttl`。这是全仓库唯一的联网脚本，只请求 `GET /repos/<repo>/releases/latest` 读公开版本号，不上传任何本地文本；结果缓存 24 小时于 `.forge/update-check.json`。退出码 `0` 已最新 / `1` 有新版本 / `2` 检查失败（离线、限流、404），联网失败时不谎报"已是最新"。
- `scripts/preflight_check.py` 新增 `--check-update` 开关：本地自检通过后顺带查一次版本，联网失败只提示、不影响自检结论；默认仍完全离线，CI 四个 job 不受影响。
- README 新增「检查和更新」章节，`SKILL.md` 新增「版本与更新检查」小节并在 frontmatter 补触发语（用户问"有没有新版本 / 怎么更新"时先跑 `check_update.py --json`）。
- README 新增「兼容的 Agent 运行环境」章节：说明本 Skill 不绑定平台，豆包（Doubao Work / 办公模式）、WorkBuddy、DeepSeek Harness 以及 Claude Code / Cursor 等通用 Agent 框架均可接入，并列出宿主需满足的四条硬要求（可执行本地命令、可读写本地文件、可容纳分段读取、无需联网）。
- 新增 `pyproject.toml`：声明 `requires-python = ">=3.11"`、MIT 许可与 3.11/3.12/3.13 分类器，并注明本目录为 Agent Skill、无需 `pip install`；同时纳入 preflight 必需文件清单。

### Fixed
- `scripts/martial_atlas.py` 门派/势力概览的构建时机错误：原来只在自动层扫完后算一次，人工卡 / 秘籍卡合并到 `arts` 之后不重算，于是出现「已有 30 部秘籍归属、势力却显示 0」。现抽成 `_build_factions()`，人工卡合并后再算一遍；同时保留世界势力表漏收的小门派/家族（标记 `source=人工卡/秘籍卡归属`），并过滤「座大殿 / 户人家 / 第五层」这类截断词位。示例书效果：势力 `0 → 24`、武学 `40 → 56`、秘籍载体 `7 → 37`、传承谱系 `0 → 117`、关系边 `1 → 65`、缺口 `41 → 26`。
- 补环境守卫：`scripts/preflight_check.py` 与 `scripts/deep_dive.py` 在导入本地模块前检测解释器版本，低于 3.11 时直接输出中文提示并 `exit 1`，不再让用户只看到 `f-string expression part cannot include a backslash` 这类语法报错。
- `scripts/tag_profile.py` 第 948 行 f-string 表达式内含反斜杠（PEP 701，3.12+ 才允许），导致 3.11 及以下整套 CLI 导入失败；改为先取 `badge` 变量再拼进 f-string。

### Changed
- 效果预览按《强龙神医》最新拆解状态更新（第一轮）：`overview.png` 换为模块入口区，`health.png` 换为当时状态；新增 `enemies.png`、`enemy-system.png`、`author-profile.png` 三张页面图（0 卡占位形态），README 折叠表由 17 项扩到 20 项，并补「占位说明」口径段。
- 效果预览第二轮：`overview.png` 换为完整模块入口区（1400×1500，24/25 可点、只剩 1 张灰卡），`health.png` 换为 24/25 状态；新增 `martial-manual.png` 作为第 7 张主页图（3 部真实秘籍的档案页），README 折叠表补「武功秘籍档案卡」一项（21 项），并把「占位说明」改为"秘籍卡已出、只剩 300 字验货样例是灰位"。
- 示例拆解从 23/25 提升到 24/25：把原文里能取证的功法逐部写成 `deep-dive/inputs/martial-manuals.json`，`manual build --input --strict` 校验 0 错误 0 警告，规模从 3 部扩到 **18 部**（63 境界、40 招式、39 条风险、46 个钩子）；README 的秘籍图说明同步改为 18 部，并列出仍待补的 12 部功法与补法。
- 示例拆解第三轮（全量）：秘籍卡从 18 部续补到 **30 部**（99 境界、64 招式、63 条风险、70 个钩子、64 条克制关系），`manual build --strict` 仍 0 错误 0 警告；`martial-manual.png` 与 `overview.png` 按 30 部版重截；README 秘籍说明与「占位说明」数字同步，原“仍待补 12 部”一段改为全量口径段（150 条候选的判定账）。
- 示例拆解补「覆盖率审计」产物：`deep-dive/coverage/manual-coverage.md`（150 条候选逐条定性）与 `deep-dive/inputs/manual-coverage-verdict.json`（merge 6 / non_manual 20 / noise 61 / pending 37 的判定表）；`deep_dive.py health` 与 `index` 重算后仍为模块 24/25、HTML 26 个、孤儿页 0、失效链接 0，`project check --strict` 返回 0。
- 武学体系补人工卡 `deep-dive/martial/cards.json`：把 30 部秘籍的势力归属、84 条传承、64 条克制关系同步进 martial 层，`martial scan --cards --strict` 返回 0；`martial.png` 重截为 56 武学 / 24 势力版，README 预览表同步。
- CI 矩阵由 `3.9 / 3.13` 调整为 `3.11 / 3.13`（ubuntu + windows 共 4 个 job），`actions/checkout@v4 → v7`、`actions/setup-python@v5 → v7`；README 徽章与「环境要求」统一为 Python 3.11+，并注明 3.9 已于 2025-10 EOL、Actions 镜像不再提供。
- 角色图谱停用词表 `assets/character-taxonomy.json` 的 `name_stop` 由 218 项扩至 248 项，清理「无数 / 当即 / 纷纷」等被误判为 S 级角色的副词与泛称。

## [3.16.0] - 2026-12-29

### Added
- 新增 `human_texture.py`（v1.0）与一键入口 `human_texture_full.py`：人情味拆解 L0/L1/L2 三层、自识别六步、25 格 schema 与 5手法×5场景采样、缺口显式标注。
- 新增 `assets/human-texture-taxonomy.json`（L0 零专名：借物传情/留白不解释/口是心非/小动作泄密/日常烟火气；4场景；3反例；终审三问；25格字段；L1题材包）与 `assets/human-texture-learned.json`（L1/L0 晋升资产）。
- 自动进化：新手法/新场景/新反例/新称谓/新时间词达到阈值自动写入 L2（`book-profile.json` + `book-lexicon.json` 的 `human_texture.auto_added`），反馈 reject/accept/rename 重跑即生效；确认率 Beta(2,2) 平滑调权，小样本标 `needs_review`；跨书 ledger 按 book_id 去重，≥2 本生成 L1 提议、≥3 本生成 L0 提议，`promote` 显式确认才晋升并备份/可回滚。
- 版本化：每次扫描写 `human-texture/rules.json` 与 `run-manifest.json`，旧规则自动备份 `rules.bak-*.json`；L0 零专名自动守卫。
- 接入 `deep_dive.py human-texture`、module-registry、entity_index 总入口、health_report、report_policy、coach 写前约束包与 review 反例提醒、preflight 与 GitHub Actions。
- 两本小说实跑：试点《乡村神医》630章、正例4998、采样25、L2自动添加（手法9/场景7/反例6/称谓38/时间16）；《葬神刀》3591章、正例11010、采样25、L2自动添加（手法7/场景6/反例25/称谓40/时间12），跨书 L1 提议14条。

## [3.15.1] - 2026-12-29

### Fixed / Changed
- 能力单元扫描（`capability_discovery.py` v2.3）接入单书自动进化：`manual scan` 现在自动读取 `book-profile.json` 题材、`book-lexicon.json` 的 `blacklist/whitelist` 与 `feedback.jsonl`（`--module capability_units/capability/manual/manual_capability`）的 `reject/accept/rename`，并在输出 `feedback_applied` 统计；重跑 `manual scan` 即生效。
- 澄清“武功秘籍内容框架”与“能力单元框架 v2”的区别：`manual scan` 产出能力单元图与 `manual-units.json`；`manual build --from-scan` 只校验不生成 `manual-map.html`，典籍档案页需 `manual build --input <秘籍 JSON>`。`manual_forge.py` 校验完成时打印该提示。
- 总览页缺失卡片更明确：若能力单元已扫描但典籍档案未构建，显示“能力单元已扫描；典籍档案待构建（manual build --input）”，不再只显示“尚未生成”。

## [3.15.0] - 2026-12-29

### Added（全局时间线与世界历史历程）
- 新增 `scripts/timeline_atlas.py`（v1.0）与 `deep_dive.py timeline` 子命令：
  - `scan`：主线阶段自动切分（动态规划转折边界，1–10 阶段自适应）、阶段关键节点（18 类节点、前后变化、驱动、后续线索、回忆/插叙标记）、阶段演进关系（换地图/能级跃迁/冲突升级/信息揭示/整合/推进）；
  - 世界历史年表：按“故事时间从早到晚”排序（仅明确 ≥100 年/时代词+时期标记/传说记载+历史动作才入选，防“上古功法”等形容词噪声），标 `revealed_at_chapter` 与 `order_basis`，另出 `reveal_order` 揭示顺序；
  - `query`（章节/阶段/关键词）与 `check`（当前阶段、上一阶段演进、近期节点、截至本章已揭示历史）；
  - 人工卡 `--cards`（阶段可覆盖自动阶段；节点/世界历史合并标 `source=manual`）；默认读取 `<deep-dive>/timeline/cards/`（跳过模板）。
- 新增 `assets/timeline-taxonomy.json`（v1.0）：时间线索、18 类节点及排除正则、短标签、阶段边界/演进关系、时代带、噪声过滤；单书差异走 `_forge/book-lexicon.json` 的 `timeline` 段（`extra_node_keywords / blocked_keywords / phase_ranges`）与 `learn record --module timeline` 反馈闭环。
- 模块联动：`module-registry.json` 新增 `timeline`（priority 6、dashboard 卡片、health 跟踪）并把 `coach` 依赖追加 `timeline`；`report_policy.py` 新增 timeline “学与不学 + 版权红线”；`coach.py` 写前约束包 `write-brief.md` 增加“3.5 全局时间线与世界历史”、`coach-map.html` 增加时间线链接，review 对时代线索给 timeline info 提醒。
- 文档：新增 `references/27-timeline-atlas.md`；同步 `VERSION / SKILL.md / README.md / docs/GITHUB_* / RELEASE_CHECKLIST / DIRECTORY_STRUCTURE` 与 `docs/DIRECTORY_STRUCTURE.md`。

### 验证
- `preflight_check.py` 通过（清 `__pycache__` 后）。
- 《乡村神医》：630 可扫描正文章 / 6 阶段 / 200 节点 / 48 条世界历史；`project check --strict` HTML 26，孤儿 0，失效链接 0。
- 《葬神刀》：3591 章 / 10 阶段 / 260 节点 / 80 条世界历史；`project check --strict` HTML 21，孤儿 0，失效链接 0。
- 临时目录验证：`learn record reject --module timeline` 过滤生效；人工卡阶段覆盖 + 人工节点/历史合并且 `source=manual`；`timeline query` / `timeline check --json` 可用。

## [3.14.0] - 2026-12-29

### Added（P0 去书专属硬编码与统一基础层）
- 新增 `scripts/config_loader.py`：分层配置/资产加载、单书 `book-profile.json` 与 `book-lexicon.json`、反馈 JSONL、平台快照读取。
- 新增 `scripts/text_structure.py`：统一章节解析（阿拉伯/中文数字、章/回/节/卷/篇、Chapter N），自动评分与置信度；`book_scan`、`writing_dna`、`identity_atlas` 复用。
- 新增 `assets/world-taxonomy.json`、`character-taxonomy.json`、`craft-taxonomy.json`、`identity-taxonomy.json`、`theme-taxonomy.json`、`module-registry.json`、`policy-defaults.json`。
- 扩展 `assets/enemy-taxonomy.json` / `manual-taxonomy.json` 吸收 `discovery_utils`、`enemy_discovery`、`enemy_audit`、`capability_discovery` 的词表；通用资产清理《乡村神医》《葬神刀》专属实体名/白名单，单书词改由项目 `_forge/book-lexicon.json` 注入。
- `health_report.py` / `entity_index.py` / `project_space.py` 改读 `module-registry.json`（模块、卡片、类型标签、子链接、底部导航统一注册）。

### Added（P1 自动识别与单书级配置）
- 新增 `scripts/book_profile.py` 与 `deep_dive.py profile`：自动输出章节规则/置信度、题材、平台、主角候选、命名线索、主题候选与源路径模式。
- 新增 `assets/platform-profiles/tomato/2026-12.json` 日期化平台快照；健康报告显示快照日期与超期提醒。
- `deep_dive.py themes` 按 `book-profile` / 标签自动启用 general 主题与命中的题材包。
- `coach.py` 默认值改读 `policy-defaults.json`，旧 `style-thresholds.json` 覆盖仍优先生效。

### Added（P2 反馈闭环、金标回归与可进化资产）
- 新增 `scripts/evolve.py`（`deep_dive.py learn`）：`record / stats / rank / propose / diff / promote / rollback / eval`。
- 单书反馈写入 `<项目>/deep-dive/_forge/feedback.jsonl`；`promote --apply` 默认只改本书 `book-lexicon.json` 并留备份；全局晋升需 `--global --confirm-global` 并写入 `assets/asset-changelog.json`。
- 新增 `tests/gold/` 金标回归夹具（《乡村神医》角色 5 项、《葬神刀》能力 22 项）与 CI 冒烟快照。
- 新增 `references/26-evolution-and-config.md`。

### Verification
- `preflight_check.py` 通过（清理 `__pycache__` 后）；两项目 `project check --strict`：孤儿页 0、失效链接 0。
- `book_profile`：《乡村神医》633 章 / 都市修真 / 主角候选 陈阳、苏媚儿、林婉清；《葬神刀》3594 章 / 传统玄幻 / 主角候选 江寒、寇天帝。
- 金标回归：《葬神刀》能力 22/22 通过；《乡村神医》角色 5/5 通过。

## [3.13.0] - 2026-12-29

### Added（P0：效果词表 + 证据包护栏）
- `assets/effects-taxonomy.json`：通用效果分类法 v1.0.0（战斗/成长/资源/信息/社会/约束 6 类 × 4 子类），采用“改变对象×方向×抽象量级”，不引入任何游戏数值/固定境界。
- `scripts/evidence_pack.py` v1.0：`evidence_role=decision|dialogue|inner|narration|cooccurrence` 优先级排序、条数/字符预算裁剪、`forbidden_inferences` 7 条固定禁止推断；支持 markdown/compact 渲染。
- 能力单元 v2.1：`classify_unit` 输出 `effects_evidence / facets.effects / effects_taxonomy_version / evidence_pack`；置信度权重改为 naming .25 / carrier .22 / structure .18 / usage .13 / cost_limit .10 / effects_taxonomy .12；缺效果只降分不丢候选。
- `manual scan`：Top15 半自动卡写 `cards/*-evidence.md`，根目录写 `evidence-pack.md`；自动清理过期 `cu*.json`。
- `enemies prepare`：写 `plan/evidence-pack.md` 与 `inputs/*-evidence.md`，候选输入文本按证据角色裁剪并附禁止推断护栏；`enemy-plan.md` 硬规则补充证据包说明。
- `manual-schema.json`、`preflight_check.py`、`references/22`、`references/25` 同步。

### Verification
- 《葬神刀》能力金标保持 22/22；`manual scan` 输出 high 120 / mid 560 / low 1、路由 367、拒绝 120、半自动卡 15 张。
- `enemies prepare --count 2` 成功生成取证包与证据包；`project check --strict` 孤儿页 0、失效链接 0；`preflight_check.py` 通过。

## [3.12.0] - 2026-12-29

### Added
- **公共发现层** `scripts/discovery_utils.py`：停用词/专名/清洗/cap_quote≤30/原文子串校验/book_segments 阶段回退/项目源路径解析。
- **敌方与对抗单元 v2**：`assets/enemy-taxonomy.json`、`enemy-schema.json`、`enemy-templates/*.json`（5 类）；`scripts/enemy_discovery.py` 多信号候选、主角/别名排除、盟友单列、facets/置信度、prepare v2、ladder/relations/query/check。
- **能力单元 v2（Capability Unit）**：`assets/manual-taxonomy.json`、`manual-schema.json`、`manual-templates/*.json`（6 类：典籍功法/血脉神通/神器传承/道法法则/招式集/单一秘术）；`scripts/capability_discovery.py` 发现—归类—路由—取证（12 维 facets、证据/代价/缺口、Top-15 半自动卡、HTML/MD/CSV/JSON）。
- **CLI**：`enemies scan/prepare/aggregate/query/check`、`manual scan|classify/build --from-scan/query/check`。
- **跨模块**：`entity_index.py` 并入 `enemy_actor/adversarial_relation/capability_unit`；`health_report.py` 增加可选 `capability_units` 模块（不破坏旧试点 22 项口径）；`coach.py` 写前约束包纳入能力单元与敌方候选，写后给触达提示；`report_policy.py` 增加能力单元政策；`preflight_check.py` 校验新脚本/资产。

### Changed
- 仓库版本升至 `3.12.0`；《乡村神医》旧 `manual-map.json` 试点保持兼容；新增 `references/08/22/25` v3.12 章节与目录说明。

### Fixed（v3.12.0 补丁）
- 能力扫描：新增“招式枚举”抽取（如“杀神七式分为天杀、地杀……”），补回 `天杀`；恢复 `青帝鼎` 神器归属（artifact_inheritance）；去除裸“法”后缀与招式“第N式+任意四字”误抽；按“强命名信号 + sqrt(频次) + 置信度”排序并为低频强命名候选保留兜底名额，使《葬神刀》22 个能力金标全部进入输出（含 routed_out）。
- 敌方扫描：过滤动作/地点/阵法碎片（偷袭、过去后、圣星阵、无尽雷渊、北殇城等），按名称后缀修正 `族/宗/门/宫` 等势力类型；输出 120 候选、盟友 40、拒绝 80 的更干净排序。

### Known limits
- 自动扫描仍是线索级候选；《葬神刀》敌方/能力金标仍未 100% 召回，低配扫描时低频金标可能落在截断线外，需提高 `--max-candidates` 或回原文补卡。

## [3.11.0] - 2026-12-29

### Added
- **仿写陪练跨模块闭环**：`coach init/brief` 生成 `coach/write-brief.{json,md}`（七参数目标、角色声线/OOC、剧情弧与未回收伏笔、世界势力、种族/阶层/服化道、武学百艺代价、装备与最近门禁）；`coach review` 新增 `module_checks`（prompt/OOC、服化道穿帮、武学/百艺代价、伏笔关键词、原书装备名、门禁提示），`warn` 计入需修改、`info` 仅提醒。
- **项目健康总览**：新增 `scripts/health_report.py` 与 `deep_dive.py health`，输出 `health/health-report.{json,md,html}`，含模块状态、缺页、源/上游过期提醒、依赖关系、建议重跑顺序、孤儿页与失效链接。
- **孤儿页面检测与总入口补链**：`project check --strict` 新增孤儿页检测；总入口补齐 `author-profile.html`、`enemies/enemy-system.html`、`arts/arts-taxonomy.html`、`spec/verify/verify-300.html`、`health/health-report.html`；主卡子链用 `div.card > a.card-main` 避免嵌套 `<a>`。
- **统一导航注入**：`project_space.ensure_nav_links()` 给 deep-dive 页面幂等追加“项目总览 / 仿写陪练 / 项目健康”底部导航。
- **模板字段真正联动**：`identity_atlas.py` 自动读取 `characters/cards*` 的 `costume_profile` 与 `world/cards*` 的 `species_optional` / `social_ladders_optional` 合并进 Identity 图谱；`character_atlas.py` / `world_atlas.py` 报告展示对应可选段。
- **陪练历史与评分趋势**：`coach-map.html` 增加逐阶段复盘链接、内联 SVG 分数趋势、写前约束包与接入模块清单。
- **新增手册**：`references/25-coach-integration-and-health.md`（跨模块闭环、健康总览、导航自检、Skill/模块双版本口径）。

### Changed
- 仓库版本升至 `3.11.0`；同步 `VERSION`、`SKILL.md`、`README.md`、`CHANGELOG.md`、`docs/DIRECTORY_STRUCTURE.md`、`scripts/preflight_check.py`；改动到的核心脚本 `coach.py`、`entity_index.py`、`health_report.py`、`project_space.py`、`report_policy.py` 模块版本升至 `3.11.0`。
- 《乡村神医》Identity 试点服装卡由“自建示例”替换为原文证据卡（3 角色 11 阶段，逐条章节引文；原文未写字段标“原文未细写”，不再补造夹克/西装/银铃等）。
- 试点跑通 1 轮陪练：阶段 1 试稿《石桥镇雨夜》通过（85 分，跨模块 0 warn）；`coach-map.json` 已有真实进度与历史记录。

### Fixed
- 修复 `coach` 页面与 `spec/style-spec` 等模块页只有单一入口、互链不足的问题。
- 修复 `entity_index` 子链接若写在主卡 `<a>` 内会产生非法嵌套 `<a>` 的问题（改为 `div.card` 包裹主链与子链）。

## [3.10.0] - 2026-12-29

### Added
- **种族·阶层·人生阶段·服化道图谱（Identity Atlas）**：新增 `scripts/identity_atlas.py`、`deep_dive.py identity scan`、`assets/costume-card.template.json`、`assets/identity-card.template.json`、`references/24-costume-identity-lifecycle.md`。
- **四维种族**：血统族裔/形态类别/修炼阵营/位阶果位/文明种族分开，内置东方仙侠/西幻/科幻/都市异能题材包；自动扫描原文关键词并附章节短证。
- **组织与弟子阶梯**：宗门/家族/皇朝/魔门/妖族/神族/鬼族/兽族/现代企业阶梯，自动标注原文实际出现层级；人工卡确认本书生效层级。
- **人生阶段与服化道**：人生阶段 6–12 节点；角色×阶段服装卡含三色、材质、轮廓、磨损、信物、场合适配、叙事功能与 canon_status；贴身层默认折叠、未成年不填。
- **一致性审计与视觉导出**：校验设定模式穿帮、平台安全、种族四维混用、阶梯覆盖、三色/信物衔接、人生阶段节点与原文/自建标注；输出 `identity/identity-prompts.md` 供 Seedream/Seedance 参考图提示词使用（不导出贴身层）。
- **试点**：《乡村神医》以现代都市+修真混合模式、3 个角色×4 阶段自建示例卡验证，缺口 0、坏卡 0；实体索引新增 species/social_ladder/costume_stage 类型与「🧬 种族·阶层·阶段·服化道」总览卡。
- **P0 模板扩展**：`characters-card.template.json` 新增可选 `costume_profile`；`world-card.template.json` 新增可选 `species_optional` / `social_ladders_optional`。
- **武功秘籍全量拆解（《乡村神医》）**：`manual build` 从单部《青玄心经》扩展为 14 部武功秘籍全量卡（42 境界 / 46 招式 / 0 错误 / 0 警告），覆盖青玄心经、混沌金身诀、混沌创世经、混沌九剑、开天三剑、五形长生拳、杀神六拳、千幻九影、太虚敛息诀、太虚敛神诀、混元太虚经、玄元素女经、斩神剑诀、兰陵侯炼体法。
- **百艺人工补全卡与缺口清零**：`arts_atlas.py` 支持 `suppress_auto_classes` 关闭指定类别的自动候选噪声；新增 `arts-audit-fill.json` 补齐 13 条具名条目、5 个载体、8 条类别核查说明；`arts-map` 全局缺口 24 → 0。
- **武学建议更新**：`martial_atlas.py` 在人工卡合并、缺口清零后移除过时的自动建议，改为记录关系/传承/钩子数量与留白提醒。

### Changed
- 仓库版本升至 `3.10.0`；同步 `VERSION`、`SKILL.md`、`README.md`、`docs/DIRECTORY_STRUCTURE.md`、`scripts/entity_index.py`、`scripts/report_policy.py`、`scripts/preflight_check.py`。

### Fixed
- 修复 `arts_atlas.py` 人工卡 `class_notes` 误改临时总纲对象导致类别 `present/manual_note` 不生效的问题；改为作用于报告类别对象。
- 修复人工卡写入 `world_power_source` 后，自洽审计仍读取旧世界总电源对象导致误报 `warn` 的问题。
- 修复 `arts_atlas.py` 中人工确认条目仍被重算缺口、载体未计入类别缺口判定，以及人工卡无法覆盖 `gaps` 的问题。

## [3.9.0] - 2026-12-29

### Added
- **百艺体系（Arts Atlas）**：新增 `scripts/arts_atlas.py`、`deep_dive.py arts scan/taxonomy`、`assets/arts-taxonomy.json`、`assets/arts-carrier-template.json`、`references/23-arts-atlas.md`。一套总纲 24 类 = 已有四艺（丹道/阵法/医术/符文）+ 20 类补全（内功心法/炼体/炼神/武技/轻功/暗器/御物/音律/瞳术/易容/炼器/机关/傀儡/御兽/毒术/蛊术/卜算/堪舆/文道/杂学）。
- **职责边界**：`martial_atlas` 继续负责 7 类武学，`arts_atlas` 负责 17 类百艺/杂术并引用武学卡，不复制 `ar` 实体；旧版 martial 的医术/阵法符箓分类做兼容引用。
- **拆解产物**：`arts/arts-map.{json,md,html}`、`arts-brief.md`、`arts-card.template.json`、`arts-prompt.md`；含 24 类矩阵、世界总电源关键词、具名条目候选、载体、上下游接口、自洽性六问审计、缺口与建议；HTML 支持标签切换与搜索过滤。
- **P1/P2 设计模式与产业链**：`arts taxonomy` 输出 `arts-taxonomy.html/.md` 与 `arts-design-template.json` 空白设定表；品阶九级换算锚点、五要素、不可能三角、环境依赖写入总纲；接口表带“总纲设计接口/两端均有原文线索”状态。
- **人工卡与严格模式**：支持 `entries/class_notes/carriers/interfaces/hooks/suggestions/world_power_source`；`--strict` 要求至少 1 张有效卡且 0 张坏卡（退出码 2）；武学 7 类在 arts 人工卡中被拒绝，防止重复实体。
- **统一索引与总入口**：`entity_index.py` 新增 `art_skill`（`by###`）/`art_carrier`（`bc###`）实体与「🏯 百艺体系」卡片；`report_policy.py` 新增 arts 报告政策；`preflight_check.py` 新增资产/脚本/手册必需项。

### Changed
- 仓库版本升至 `3.9.0`；同步 `VERSION`、`SKILL.md`、`README.md`、`CHANGELOG.md`、`docs/`、`scripts/entity_index.py`、`scripts/report_policy.py`。

### Fixed
- `performance scan` 的 `--out` 路径兼容提示：当 `<out>/characters.json` 不存在但 `<out>/characters/characters.json` 存在时，自动读取角色子目录（兼容用户直接传 deep-dive 根目录）。

### Known Limits
- 百艺自动层只做关键词与候选抽取，条目字段默认「原文未提及」，需人工卡定稿；不自动判断实际战力。
- 世界总电源、自洽性六问中无法由自动层判定的项目只标 `warn/unknown`，不伪造 `pass`。

## [3.8.0] - 2026-12-29

### Added
- **人体经脉图谱 v1.1 增强**：`meridian_atlas.py` 与生成页升级——GB/T 362（含印堂）与 WHO 361（印堂为奇穴）口径切换（督脉 28/29 穴、3D 隐藏印堂同步）、10 组病例/功法场景回放（医学 6 + 武学 4，编号步骤点可逐步回放联动）、骨度比例模拟（身高/体宽/四肢 92%–108%，整体拉伸示意）、脏腑示意层（肺心肝胃脾肾丹田透明椭圆+标签）、单经写作卡 `.md` 导出与摘要复制。
- **武功秘籍内容框架**：新增 `scripts/manual_forge.py`、`deep_dive.py manual build`、`assets/martial-manual-template.json`、`assets/martial-manual-example.json`、`references/22-martial-manual-framework.md`。18 项核心字段（身份/元信息/势力/来源真相/分类/门槛/修炼/境界体系/境界—杀伤力—代价/招式—破解—消耗/风险救治/克制反制/门禁与解锁/传承/四方认知/版本/钩子/数值曲线）；`--strict` 校验 id、境界数量与连续、7 项伤害、招式破解与消耗、风险救治、关系反制、access 与 knowledge_state；生成 `martial-manual/manual-map.{json,md,html}`、`manual-brief.md`。
- **原创示例**：`玄河九转诀`（5 境界 / 5 招式 / 3 风险 / 3 关系 / 2 版本线 / 6 钩子），输出到 `examples/martial-manual/`；总入口新增“📜 武功秘籍内容框架”卡片（文件存在时可点）。

### Fixed
- 修复 `meridian_atlas.py` 直接运行时 `ArgumentParser.add_parser` 的 CLI 入口错误；`deep_dive.py meridians` 路径不变。

### Changed
- 仓库版本升至 `3.8.0`；同步 `VERSION`、`SKILL.md`（2.2p、目录树、验收清单）、`README.md`、`docs/`、`preflight_check.py`（新增模板/示例/手册/脚本必需项）。

### Known Limits
- 经脉 362 穴逐穴坐标、GLB 人体、逐穴骨度分寸换算与执业中医师复核仍属 v2 待办；当前骨度与脏腑层均为示意。
- 秘籍示例为原创虚构，不是任何既有小说原文；杀伤力为写作示例尺度，不构成现实训练/搏击指导。

## [3.7.0] - 2026-12-29

### Added
- **人体经脉医武双轨 3D 交互图谱**：新增 `assets/meridians-data.json`、`scripts/meridian_atlas.py` 与 `deep_dive.py meridians scan`。基于 HTML5 Canvas 2D 自建 3D 投影（零外部依赖、单文件离线可开），生成 `meridians/meridians-map.{html,json,md}` 与 `meridians-brief.md`；总入口 `index.html` 新增“🫀 人体经脉 3D 图谱”卡片。
- **20 经脉与要穴数据**：十二正经 12 条 + 奇经八脉 8 条；14 条经穴主干共 362 穴（GB/T 12346-2021，含督脉印堂 GV24+；WHO 2008 为 361 穴并显式标注差异）；按经选取 125 个 3D 标注要穴（远端八脉交会穴公孙/足临泣标 `onRoute:false` 不连线）。每条经含 `medical`（循行/传统应用/健康益处）、`martial`（路线名/行气顺序/重点/阶段/招式/反噬）、`comparison`、`organs`、`points`（代码/要穴/坐标/定位/功能/连线标记）、`writingHooks`。
- **3D 页面交互**：T 姿线框人体（头颈躯干双腿双臂脚掌）、双侧经脉镜像、带脉环腰闭合折线；医学实线 / 武学金色虚线 / 医武对比三模式；粒子流向；正/背/左/右/复位视图；拖拽旋转、滚轮缩放、自动旋转；悬停穴位提示；点击目录/总表/3D 联动；搜索与分组（十二正经/奇经八脉/手三阴/手三阳/足三阳/足三阴/任督）；总表、医武对比、脏腑关系、来源与校验清单、建议与可行性边界。默认选中任脉并显示对比模式。
- **写作手册**：新增 `references/21-meridians-and-3d-body.md`（数据口径、字段字典、CLI、医武对比写法、3D 技术难点、可行性与验收）。

### Fixed
- **报告政策段 HTML 属性引号嵌套**：`report_policy.py` 注入样式含单引号字体名导致 `markupIntegrity` 误报，改为双引号字体名。

### Changed
- 仓库版本升至 `3.7.0`；同步 `VERSION`、`SKILL.md`（第 2.2o 节、目录树、验收清单）、`README.md`、`docs/`、`使用说明.md`、`preflight_check.py`（新增 3 个必需文件）。
- 更新 `scripts/deep_dive.py`（注册 `meridians`）、`scripts/entity_index.py`（新增经脉卡片、版本 3.6）、`scripts/report_policy.py`（新增经脉政策与路径规则）。

### Known Limits
- 3D 坐标为比例示意（y=0–100），不是毫米级解剖定位；当前标注 125 个示范要穴，非 362 穴全量坐标；页面为教学示意与写作设定参考，不构成诊疗或针刺定位建议；武学路线为小说设定，非医学结论。

## [3.6.0] - 2026-12-29

### Added
- **按书名统一建拆解项目文件夹**：新增 `scripts/project_space.py` 与 `deep_dive.py project init / adopt / check`。`project init` 自动从小说文件名取书名（去 ` - 作者` 等后缀，支持 `--name` 与 `--root`），新建 `<拆解输出根>/<小说名>/`，统一包含 `project.json`、根 `index.html`（自动跳 `deep-dive/index.html`）、`book-map/`、`deep-dive/`；同源复用、同名不同源自动 `-2/-3`，不覆盖旧项目。默认输出根为 `<源小说所在目录>/小说拆解`，可用 `NOVEL_FORGE_PROJECTS_ROOT` 覆盖。
- **项目根入口与占位页**：根 `index.html` 自动跳转 `deep-dive/index.html`；`project init` 先创建占位总览页，报告里的 `../index.html` 始终存在；`project adopt` 可把已有项目目录接管为规范结构（如本次试点），不移动内部文件。
- **导航链接保护 `guard_links`**：每次 `deep_dive.py` 子命令成功后自动重建 `deep-dive/index.html` 并执行导航保护——报告里指向尚未生成模块的 `<a>` 自动改回 `../index.html`（保留 `data-target` 与提示），模块补生成后下一次命令自动恢复原直链；幂等、不产生 404。
- **导航自检**：`deep_dive.py project check <项目目录或deep-dive> [--strict] [--fix-links] [--json]` 扫描全部 HTML 的相对 `href`，报告失效链接与待补模块链接；`--strict` 有失效链接返回 2；`--fix-links` 可手动把失效链接改为不可点文本兜底。

### Fixed
- **未生成模块卡片会点出 404**：`entity_index.py` 总览页中尚未生成的模块由 `<a class="card missing">` 改为不可点击的 `<div class="card missing">`（灰色虚线 + “尚未生成”），不再跳到不存在的文件。
- **总览书名读取**：`entity_index.py` 优先读取 `project.json` 的 `name` 作为总览标题，其次才回退到目录名（兼容 `试点-` 前缀）。
- **模块 `--out` 不一致**：`deep_dive.py` 主流程识别 `--out ...\deep-dive\characters`（performance 模块）并自动把导航/政策根目录上提到 `deep-dive`，避免只处理子目录。
- **每次模块完成自动刷新总览**：`deep_dive.py` 成功执行后自动重建 `deep-dive/index.html`，总览卡片状态与已生成文件同步。

### Changed
- 仓库版本升级至 `3.6.0`（Skill 显示 v3.6）；新增 `references/20-project-workspace.md`；同步 `SKILL.md`（第 2.0 节必做第一步）、`README.md`、`docs/`、`使用说明.md`、`preflight_check.py`。
- 拆解指定小说的标准流程改为：`project init` → `book_scan --out <项目>\book-map` → `deep_dive <模块> --out <项目>\deep-dive` → `project check --strict`；禁止把产物写进 Skill 安装目录。

### Known Limits
- `project check` 只检查 HTML 相对 `href`；`data-target` 指向未生成模块时算“待补模块”不算失效，用户点击会安全回到总览。
- 源小说不会被复制进项目目录，`project.json` 只记录源绝对路径；移动源文件不影响已有报告与导航。

## [3.5.0] - 2026-12-29

### Added
- **题材阈值配置**：新增 `assets/style-thresholds.json` 与 `scripts/style_thresholds.py`。含引擎容差、默认七参数基线、12 个题材 `override`、`craft`（六步覆盖/单一货币占比）与 `coach`（验货字数/通过分/打回分/最大轮数/最少字数）；`craft_audit.py` 改为读取本配置并支持 `--genre/--thresholds`。
- **七参数文风规格卡**：新增 `scripts/style_spec.py` 与 `deep_dive.py spec build / thresholds`。七参数（句长节奏、段落留白、对话风格、声效描写配比、视角/叙述者介入、词汇偏好、情绪处理）输出源书实测、题材基线、试稿目标区间（实测 ± 容差）与 ≤30 字原文短证；产物 `spec/style-spec.{json,md,html}`、`spec/style-spec-brief.md`。
- **300 字逐行验货**：`deep_dive.py spec verify` 取试稿前 300 个非空白字符，逐行（段落；单段按句）标技术动作/提醒/改法，逐指标对照给拟合分与“通过 / 需修改 / 打回重写”，输出 `spec/verify/verify-300.{json,md,html}`。
- **报告政策统一注入**：新增 `scripts/report_policy.py`。`deep_dive.py` 成功后自动给该 out 目录下全部深拆 HTML/MD 追加“✅ 可以学 / ⚠️ 不要学 / 🚫 版权红线”，幂等标记 `POLICY_SECTION_START/END`；`craft-map` 自带政策段自动跳过；新增 `deep_dive.py policy` 手动补跑。`spec`/`coach` 生成路径显式注入。
- **仿写陪练三阶段**：新增 `scripts/coach.py` 与 `deep_dive.py coach init / review / status`。阶段 1 同题仿写 → 阶段 2 异题移植（专名避让 + `originality` 原文重合检查）→ 阶段 3 参数自查（`--selfcheck` 至少覆盖 4 个参数）；非“通过”给重写指令，`--strict` 非通过返回 2；产物 `coach/coach-map.{json,md,html}`、`coach-brief.md`、`coach-prompt.md`、模板与 `coach/reviews/stage-N-round-R.*`。
- **统一入口与自检**：`entity_index.py` 版本 3.5，总入口新增 `spec/style-spec.html`（📐）与 `coach/coach-map.html`（🎯）卡片；`preflight_check.py` 必需项新增 6 个文件；新增 `references/19-style-spec-and-coach.md`；同步 `SKILL.md`、`README.md`、`docs/`、`使用说明.md`。

### Changed
- `craft_audit.py` 的六步序列最少步数与单一货币占比提醒改为读题材阈值，报告写入阈值来源；修复模块别名被局部变量遮蔽的 `UnboundLocalError`。
- 规格卡词汇偏好指标用每千字频率（`ai_word_per_1000`、`simile_per_1000`、`colloquial_per_1000`），不用随文本长度失真的 `unique_char_ratio`。
- 陪练专名避让只收角色/地点/势力/武学/秘籍，普通物件（如银针）不误判；“通过”时的改写项改称可选打磨项。
- 仓库版本升级至 `3.5.0`（Skill 显示 v3.5）。

### Known Limits
- 300 字验货与拟合分只做技术动作体检，不是文学裁判；不要为分数把稿子改机械。
- 阶段 2 是否真的“换题”无法由脚本证明，自动只查专名/重合/参数，需作者确认。
- `min_chars=300` 默认按硬失败处理，只差几个字也会打回；练笔建议直接写 800–1200 字。
- 改阈值或容差后旧报告与新阈值不可直接比分数；`craft` 报告继续使用自带政策段。

## [3.4.0] - 2026-12-29

### Added
- **剧情结构与伏笔账本（Plot Atlas）**：新增 `scripts/plot_atlas.py` 与 `deep_dive.py plot`（`scan / query / check`）。按章切剧情弧（默认 30 章）、抽关键转折、章节事件与章末钩子；按强句式抽伏笔并给出 ≤120 章内回收候选；合并人工卡 `plot/cards/*.json`（同 `id` 覆盖），输出 `plot/plot-map.{json,md,html}`、`plot-brief.md`、`foreshadow-ledger.md`、`plot-card.template.json`、`plot-prompt.md`。
- **写前查询与写后检查**：`plot query` 支持 `--chapter/--arc/--open/--thread/--q/--json`，返回所在弧、上一章、进行中伏笔；`plot check` 给 `--draft` 时检查字数、对白比、章末钩子与伏笔关键词触达，`--strict` 有警告返回 2。
- **人工主线卡**：试点新增 `plot/cards/乡村神医-主线人工卡.json`，登记 3 条自动层难识别的主线伏笔（太玄剑宗三年之约、余嫣然被追杀、白马寺密室囚女）。
- **统一入口与自检**：`entity_index.py` 总入口页新增「剧情结构与伏笔账本」卡片；`preflight_check.py` 必需文件加入 `references/18-plot-atlas.md` 与 `scripts/plot_atlas.py`。
- **文档**：新增 `references/18-plot-atlas.md`；同步 `SKILL.md`、`README.md`、`docs/`、`使用说明.md`。

### Changed
- 试点《乡村神医》630 章运行 `plot scan --cards plot/cards --strict`：21 个剧情弧、166 个关键转折、53 条伏笔（50 自动 + 3 人工；未回收 51、已回收候选 2）。
- 试点补齐 L1 抽样 40 章章节卡并聚合作者画像（40/40 有效，`--strict` 通过）；补齐 11 个敌方单卡与 1 张敌方系统卡（平均行为智商 36.9，`--strict` 通过）。
- 仓库版本升级至 `3.4.0`（Skill 显示 v3.4）。

### Known Limits
- 剧情弧为等距切片，不等于作者原卷；伏笔「已回收候选」只是同关键词 + 回收句式候选，需回原文复核；自动层抽取结果不替代人工定稿。

## [3.3.0] - 2026-12-29

### Added
- **角色场景表现矩阵（Performance Atlas）**：新增 `scripts/performance_atlas.py` 与 `deep_dive.py performance`，按「情绪 × 对话对象 × 情境」自动抽取角色语气、表情、身体动作、行为选择与表里反差的候选，输出 `characters/performance-map.{json,md,html}`、`performance-brief.md` 与人工卡模板/提示词；支持 3×3 九宫格覆盖、缺口汇总与补充建议。
- **写前查询与写后检查**：`performance query` 按角色/对象/情绪/场景返回基线声线、场景模板与 OOC 禁区；`performance check` 检查表情套路词、动作高频、人工卡禁用句/OOC 禁区与对白句长偏离，`--strict` 发现问题返回退出码 2。
- **人工卡与严格模式**：`performance-card.template.json` 支持 `baseline` + `scenes` 合并，同 `scene_id` 覆盖、人工字段标「人工确认」；`--strict` 要求 ≥1 张有效卡且 0 坏卡。
- **统一入口**：`entity_index.py` 总入口页新增「角色场景表现矩阵」卡片；`characters.json` 回填 `scene_performance` 摘要；角色图谱页补互链。
- **文档**：新增 `references/17-performance-atlas.md`；同步 `SKILL.md`、`README.md`、`references/12-character-atlas.md`、`docs/DIRECTORY_STRUCTURE.md` 与 `preflight_check.py`。

### Changed
- 试点《乡村神医》630 章运行场景表现扫描：42 个 S/A 角色、自动场景 384 条、人工卡 0；自动层全部标「原文线索（待人工确认）」，九宫格自动覆盖偏低时在汇总缺口与建议中列出。
- 仓库版本升级至 `3.3.0`（Skill 显示 v3.3）。

## [Unreleased]

- 计划：更多平台的安装说明、示例拆解报告（使用公版/自制文本）、自动化单元测试。

## [3.2.0] - 2026-12-29

### Added
- **武学体系拆解（Martial Atlas）**：新增 `scripts/martial_atlas.py` 与 `deep_dive.py martial scan`，覆盖所属势力、名称、功能定位、修炼方法、条件限制、分类、等级、传承存放、获取途径、解锁条件 10 项必答字段，并补充来源、代价反噬、克制关系、门禁保密、传承谱系、剧情钩子、信息差与缺口建议；支持 `--arts/--exclude/--cards/--strict`。
- **统一实体索引**：新增 `scripts/entity_index.py` 与 `deep_dive.py index`，生成 `entity-index.json` 与项目总入口 `index.html`（模块入口 + 实体类型统计 + 可搜索实体表 + 同名提醒）。
- **仓库工程化文件**：`README.md`、`LICENSE`（MIT）、`VERSION`、`CHANGELOG.md`、`CONTRIBUTING.md`、`CODE_OF_CONDUCT.md`、`SECURITY.md`、`.gitignore`、`.gitattributes`、`.editorconfig`、GitHub Issue/PR 模板、CI 校验、`scripts/preflight_check.py`。

### Fixed
- **饰品别名重复**：`灵戒 / 储物灵戒 / 储物戒 / 储物戒指` 归并、`青岚佩 / 青岚玉佩` 归并，记录 `aliases` 与 `alias_groups`。
- **颜色变体被吞**：`白色鬼脸面具 / 黑色鬼脸面具` 保留独立条目并标 `parent_name` / `variants`。
- **年龄阶段错误**：过滤“二十来岁/十几岁”等约数年龄；年龄回退按噪声丢弃；取消“年龄变化只切 2 段就强制补 3 段并重置年龄”的回退逻辑。
- **`world_refs` 全空**：修复世界地图路径解析与同句地点/势力 ID 回填；`owner_candidates` 增加角色引用 ID。
- **HTML 互链缺失**：各报告 HTML 顶部增加项目总入口与相关模块导航；`world-compass.html` 可返回世界地图；解决 `__TITLE__` 等占位符残留。
- **文档漏项与版本不一致**：统一 `SKILL.md`、`使用说明`、脚本与参考手册到 v3.2；补 `references/16-martial-atlas.md`；补全 `systems/martial/index` 命令清单；修正方案文档 ID 口径（武学使用 `ar/mn/ln/mr/hk`，避开货币 `m001`）。

### Changed
- 武学候选抽取增加泛称/组织名/序号招式/截断名清洗，并用全文计数挑选专名候选。
- 试点《乡村神医》630 章重跑：武学 8、势力 6、秘籍 1、传承 12、钩子 5、缺口 7；系统饰品 11（功能 8）、角色阶段 35 行 / 12 角色；实体索引 405 个实体 / 159 条别名。

## [3.1.0] - 2026-12

### Added
- 角色与世界观系统设计（`system_atlas.py`）：武器库、饰品系统、货币系统、角色年龄/成长阶段配置对照表、设计状态判断、人工卡与补充建议。
- 方位交互地图（`compass_map.py`）：东/南/西/北分布、区域着色、同心圈层、主角足迹路线、地点关系/边界线，点击地点查看说明与所在地全部角色。

## [3.0.0] - 2026-12

### Added
- 完整世界地图与势力资料（`world_atlas.py`）：地域地点、势力、边界关系、驻地、组织架构、核心人物、敌友关系、地形气候氛围、地标、秘境、密室、宝藏、禁地、剧情关联。

## [2.9.0] - 2026-12

### Added
- 写作工艺层（`craft_audit.py`）：爽点六步活塞、金手指三层、仇恨供应链、爽点货币轮转、关键词首现锚点、章节施工蓝图与五填空。

## [2.8.0] - 2026-12

### Added
- 全书角色图谱（`character_atlas.py`）：全量名录、S/A/B/C 分层、年龄、身份、技能事件、时间线、行为智商、关系边、声线、信息账本与风险。

## [2.7.0] - 2026-12

### Added
- 黄金开篇深拆（`opening_audit.py`）：前 N 章钩子链、回报节奏、共情、信息控制、风险。
- 对白专项与心理专项统计（v2.6→v2.7）。

## [2.6.0] - 2026-12

### Added
- 前 10 章黄金开篇深拆初版。

## [2.0.0] - 2026

### Added
- 三层漏斗（L0/L1/L2）、多文档写作 DNA 蒸馏、七道去 AI 味门禁、六项一致性门禁、原创性审计、章节提交/回滚、短剧流水线。
- 敌方/对手系统与行为智商审计、番茄标签画像、知识领域拆解与官方免费参考目录。





