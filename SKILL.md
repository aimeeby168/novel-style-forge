---
name: novel-style-forge
description: >-
  文风锻造 v3.29.0：拆解对标小说文风并受控仿写（12 题材路由器 + 题材词包 + 自动进化）。按小说名创建统一拆解项目文件夹（book-map/deep-dive 全放其下，自动导航、无失效链接）。支持全书测绘（L0）、分层抽样深拆与前N章开篇、全书角色图谱、角色场景表现矩阵（情绪×对象×情境的语气/表情/行为/OOC，写前查询/写后检查）、剧情结构与伏笔账本、全局时间线与世界历史历程（主线阶段/关键节点/演进关系/世界历史年表+揭示顺序，自识别+反馈进化）、写作工艺与题材阈值、世界地图/势力/方位交互图、角色与世界观系统（武器/饰品/货币/阶段配置）、武学体系、百艺体系（四艺+20类总纲、接口与自洽审计）、人体经脉医武双轨3D交互图谱（20经/362经穴口径/要穴/脏腑/场景回放/口径切换/写作导出）、种族·阶层·人生阶段·服化道图谱（四维种族/组织阶梯/12节点人物阶段/三色信物与阶段服装/一致性审计）、武功秘籍内容框架（境界—杀伤力—代价、招式—破解—消耗、门禁/传承/版本/钩子校验）、统一实体索引与项目总入口、全书专题取证（L2）、敌方系统与行为智商审计、番茄标签画像、知识领域拆解；新增七参数文风规格卡、300字逐行验货、全报告固定“学与不学+版权红线”、仿写陪练三阶段（同题仿写→异题移植→参数自查，不过打回重写）。用多文档写作DNA蒸馏底色，管理长篇角色状态、伏笔、情感弧线与章节提交/回滚，做七道去AI味门禁、六项一致性门禁和原创性审计，支持短剧流水线；v3.14 去硬编码、统一章节解析与模块注册表，新增单书画像 `profile`、分层配置、日期化平台快照与反馈进化 `learn`（record/rank/propose/promote/rollback/eval）；v3.15 新增 `timeline` 全局时间线（阶段/节点/演进关系/世界历史年表，接入健康总览、索引、报告政策与仿写陪练写前约束包）；v3.16 新增 `human_texture` 人情味拆解（L0通用5手法/4场景/3反例/25格schema+L1题材包+L2单书自动添加，支持新手法/新场景/新反例/新称谓/新时间词自动发现、确认率调权、跨书L1/L0晋升提议与版本回滚）；v3.20 新增写作侧物价与记账 P0（`economy_check.py`：`world/prices.json` v2 + `world/economy-journal.jsonl` 流水 + `world/economy-balances.json` 余额，`chapter_commit` 预检/追加流水/快照回滚，`forge_assist brief/qa` 接入）；v3.20.1 新增章后数字/时间核对 `number_audit.py`（禁用旧错/算式/干支年差/序数守卫 + 五问人工清单，已接入 `qa` 第 3.6 节，项目硬口径写 `world/numeric-facts.json`），并修复 `economy_check.py balances` 汇总把派生负债账户重复计入的问题；v3.21 新增拆解侧物价与交易 `economy`（`economy_atlas.py`：货币单位/价格工价/收入/交易候选/债务赊账/购买力抽取，输出 `economy-map.json` 与 `economy.html`，通用词表零专名，支持未知单位自识别与人工卡覆盖，接入模块注册表/实体索引/健康总览/报告政策/仿写陪练写前约束包）；v3.22 新增打斗场景描写拆解 `combat`（`combat_atlas.py`：场景自动识别/类型/节奏拍点/动作链/胜负代价/文笔节奏/反例检测与可迁移模板，输出 `combat/combat.html` 等，通用词表零专名，支持本地词自识别、人工卡覆盖、反馈统计与跨≥3本书晋升提议，按 `promote --confirm` 人工确认写入 `combat-learned.json`，接入模块注册表/实体索引/健康总览/报告政策/仿写陪练写前约束包）；v3.22.1 优化 combat：区分医疗/针灸等专业语境与真实冲突，新增否定/悔恨等非实际动作过滤与短冲突（巴掌/针具制敌/一击制敌）识别（`subdue` 场景类型 + `micro_strong_cues`），补充银针/金针/手术刀等通用兵器与职业/室内空间/身体落点词，修复医疗章节误报与短打斗漏报；v3.23.0 新增拆解流水线运行治理（`pipeline.py` DAG 调度/并发 1–4/超时重试/断点续跑/交接卡 + `run_ledger.py` 执行账本/日志/项目锁 + `ops_audit.py` 统一运行审计），`deep_dive.py run/audit` 可直接转发，21 个自动扫描模块可一键编排并行、失败可定位续跑、全流程可审计；v3.24.0 新增门下省自动确认引擎 `auto_confirm.py`（自动确认/自动驳回/待复核队列 + 自动确认卡 + HTML 页面 + `assets/auto-policy.json`），并接入默认流水线 23 模块、`ops_audit` 与 `deep_dive.py auto-confirm`；同时修复新样本暴露的章节标题/重复章号、人物/世界/百艺噪声、knowledge 依赖、combat 字数口径、timeline 主角、economy 标签与 health output_override 等确定性 BUG；v3.25.0 新增人工复核台 `review_ui.py`（review-queue → 可交互 review.html → 导回 feedback.jsonl）、连载增量更新 `incremental_update.py`（章节级基线/变化检测/只重跑受影响模块）、跨模块一致性审计 `consistency_audit.py`（实体/章节/关系/门派/敌方/秘籍 10 项检查，接入 pipeline 收尾与 ops_audit）；v3.26.0 新增换风格诊断卡 `style_gap.py`（目标风格 vs 旧作：五层 12 项量化对照、自动读取已有模块并回原文抽样补五感/叙述态度/心理距离/信息密度等代理指标、可迁移性三分法标签、只主攻差距最大的 1–2 层、2–3 条硬指标卡、五步落地与 2 万字复检、人工覆盖 JSON 可重算，输出 style-gap.{json,md,html}）；v3.27.0 新增四级粒度作业台 `deep_coding.py`（tier 3/10/30/full 抽样纪律、6 章型 IN/CF/PA/TR/EM/TW、H1–H8 章末钩子、单章六要素、零增量章占比、场景六问候选与 T1–T6 转场、L4 固定口径精算、10 句句式模板、反例章/删改测试/双盲复拆门禁，人工卡可覆盖；输出 coding-report.{json,md,html}）与叙述者态度 14 维规格卡 `narrator_profile.py`（A 位置与声音 5 / B 态度与温度 5 / C 处理手法 4、0–5 煽情度与 ±1 波动检查、4 条组合禁忌、人工覆盖、目标×旧作 14 维对照；输出 narrator-profile.{json,md,html}）；`style_gap.py` 升 1.1.0 支持 `--sample-tier 3/10/30` 并自动嵌入叙述者 14 维对照，`style_spec` 长句口径统一为 ≥30 字，模块注册表升 v1.5，预检增补脚本/策略/手册；v3.28.0 新增拆解→仿写桥接层 `imitation_bridge.py`（把 narrator-profile / coding-report / style-gap 压成「仿写桥接包」：写前约束卡=叙述者14维+煽情度区间+禁忌、章节施工模板=章型/钩子/场景/L4 目标区间、换风格动刀清单=主攻1–2层+硬指标+锁定层；输出 imitation-pack.{json,md,html}；`coach brief` 自动并入写前约束包 1.5 节，`spec verify` 自动附带仿写桥接检查并入 fixes，`coach review` 把预警计入跨模块 warn 与重写指令；`imitation build/check` 可独立运行；修复 coach-map.source 为字符串时 review 崩溃）；v3.29.0 新增题材路由器与策略层 `genre_profile.py` / `genre_router.py`（多标签题材识别+置信度+人工覆盖；module_policy 驱动 pipeline 自动跳过不适用模块与 health 标不适用；12 题材词包+通用回退；style_gap 题材加权；narrator 五风格轴；反馈≥3本不同书晋升 learned 包并可按版本回滚；`genre_regression.py` 输出题材×模块覆盖矩阵，无样本显式标未验）。
  当用户要求“拆文风/学某个作者的文风/仿写小说/续写/文风迁移/避免AI腔/角色不OOC/伏笔不丢/长篇一致性/把小说改成短剧剧本/识别小说番茄标签或生成开书标签/拆解知识领域/分析前10章为什么吸引人/拆解全书角色与声线/拆写作工艺与爽点金手指/拆角色不同情绪与对象下的语气表情行为/梳理剧情弧与伏笔账本/梳理全局时间线与世界历史年表（阶段、节点、演进关系、按故事时间排序+揭示顺序）/整理世界地图与势力/整理武器库饰品货币与角色阶段装备/判断某系统是否尚未设计/拆解武学体系与秘籍传承/拆解百艺体系（丹道/阵法/医术/符文/炼器/机关/傀儡/御兽/毒术/蛊术/卜算/堪舆/文道等）/梳理人物种族·宗门弟子阶梯·人生阶段·服化道服装阶段（含三色信物与防穿帮）/梳理人体经脉与穴位或做医武双轨3D图谱/设计武功秘籍内容框架与境界杀伤力/生成七参数文风规格卡并按300字逐行验货/做仿写陪练并按参数打回重写/做换风格诊断卡（目标风格 vs 旧作五层12项量化对照、主攻1–2层、硬指标、三分法）/做叙述者态度规格卡（14维档位、组合禁忌、煽情度0–5）/按四级粒度作业手册拆章节（6章型、H1–H8钩子、场景六问、L4精算、反例章/双盲复拆）/把拆解结果转成仿写写前约束与写后验货（仿写桥接包）”或提供对标文本要求写出“像原作但情节原创”的章节时使用。
  用户强调“每次拆解必须全量完成/不许抽样只挑几条/候选取齐”时也必须使用：按“全量交付铁律”先扫全书候选、逐条定性进判定表，跑 `scripts/coverage_audit.py` 到判定率 100% 再交付。
  用户询问“这个 skill 有没有新版本 / 是不是旧版 / 怎么更新 / 怎么自检”时，也使用：先跑 `python -X utf8 scripts/check_update.py --json` 比对本地 VERSION 与 GitHub 最新 Release，再给更新命令（离线环境退回本地 `preflight_check.py`）。
  不适用于：论文、公文、营销文案等非虚构写作；不适用于直接复制、洗稿或冒充原作者。
---

# 文风锻造（novel-style-forge v3.29.0）

## 定位

把“仿写文风”拆成一条可控流水线：

**L0 全书轻量测绘 → L1 分层抽样深拆 + 前 N 章黄金开篇深拆（可选） + 全书角色图谱（可选） + 角色场景表现矩阵（可选） + 剧情结构与伏笔账本（可选） + 写作工艺层（可选） + 完整世界地图与势力资料（可选） + 角色与世界观系统设计（可选） + 武学体系拆解（可选） + 百艺体系拆解（可选） + 统一实体索引/项目总入口（可选） + L2 全书专题取证 → 番茄标签画像与表单收敛（可选） → 知识领域与学科拆解（可选） → 写作 DNA 蒸馏 → 七参数文风规格卡 + 300 字逐行验货 → 仿写陪练三阶段 → 角色/连续性/术语立档 → 本地检索 → 分支推演与写前 brief → 受控仿写 → 七道去 AI 味门禁 + 六项一致性 + 原创性审计 → 章节提交/状态/回溯 → 短剧结构化流水线**。

抓文风“可执行”的一步是**七参数规格卡**（句长节奏/段落留白/对话风格/声效描写配比/视角与叙述者介入/词汇偏好/情绪处理）：把对标书实测值翻译成试稿目标区间与原文短证，再用 300 字逐行验货和仿写陪练三阶段（同题仿写 → 异题移植 → 参数自查）验收；所有深拆报告统一追加“学与不学 + 版权红线”。题材阈值集中在 `assets/style-thresholds.json`，可按题材调整。

长篇小说（几十万到几百万字）不要一上来逐章深拆，也不要随手抽 3 章就下结论；按“三层漏斗”走：先全量扫结构，再分层抽 30–50 章深拆，最后用全书专题检索取证交叉验证。只有发现异常卷/异常章节时，才对那一卷做定向补拆。

核心信念：机器负责守规则、查套路、记状态、做回溯；作者负责定底色、做取舍、终审人味。不要承诺“一键复刻灵魂”。文本只能分析“隐含作者”，**不能推断作者现实生平、真实人格或私生活**。

开始任务前先确定用户处于哪一步；若用户只给了一段文本和“仿写成这样”，默认走完整流程：初始化 → DNA 蒸馏 → 问 3–5 个底色问题（能推断的先写候选，标“待确认”）→ 写一版试稿。不要一次性问十几个问题阻塞执行。

## 核心铁律

1. **不抄句子**：不得复制或近义改写对标原文的独特句子、比喻、专有名词组合、情节桥段；连续 12 字以上相同视为红线，由 `originality.py` 扫描把关。
2. **先底色，后表层**：仿写时 `style/style-soul.md`、`style/perspective-dna.md` 的人工判断优先于 `style-profile.json` 和自动统计。
3. **只改表达，不改事实**：精修时不得改剧情、人物关系、设定、数值、时间线、伏笔和结局。
4. **角色靠经验驱动**：关键选择必须能追溯到信念、创伤、防御方式或当前处境，不为剧情方便降智。
5. **情绪优先演出来**：能通过动作、物件、停顿、潜台词呈现，就不直接写“他很痛苦/五味杂陈”；门禁 C 会拦截情绪标签。
6. **脚本是体温计，不是判官**：分数高先看分项；不要为了降分把文字改得机械、残缺或声线趋同；删除上限 15%/25%/35%，且不得删整段、伏笔、钩子和因果锚点。
7. **写前加载，写后提交**：没读 `status.md`、`brief.md`、角色状态、连续性和 DNA 就写正文，视为违规；写完必须审计、填 `consistency.json`、提交并更新状态。
8. **不编造运行结果**：脚本没跑就标注 `NOT RUN`，不要伪称已审计、已通过、已提交。
9. **文本只分析隐含作者**：从正文推断的是“叙述者/隐含作者”的价值取向与手法，不得写成作者现实人格、经历或隐私结论。
10. **抽样卡必须真读原文**：`cards/*.json` 每张必须对应 `inputs/` 里的一章；不确定就填 `null`/空数组并说明，不许为了凑满 40 张编造。
11. **全量优先，禁止抽样交付**：凡“拆解/整理/框架/图谱”类产出（秘籍、武学、百艺、势力、器物、角色、伏笔、专题、标签），必须先回原文扫全量候选，再逐条定性；禁止只取 `entity-index.json`、工具自带索引或页面里已有的几条就交付，禁止“先写几部凑满页面”。候选必须 100% 有结论（出卡 / 并入某卡 / 判非本类 / 判噪声，并写明理由），真实但本批未出卡的必须进“待补”并写清原因与批次；交付时必须报出候选数、出卡数、判定率。抽查发现漏项，视为未完成。

## 全量交付铁律（不可抽样）

这条铁律针对一类反复出现的失败：扫到了候选，但只挑几条好看的出卡，剩下的悄悄不提，页面看起来“做完了”。从 v3.16.1 起改为硬流程 + 硬门禁。

**执行四步，顺序不可换**

1. **全量候选**：用后缀正则（经/诀/功/典/术/图/谱/真解/秘录…）+ 书名号《》在全书中文字段扫一遍，按出现次数排序，先落一个候选表。候选表白纸黑字存在项目里，不要只在脑子里过。
2. **逐条定性**：每个候选落到五类之一，写进判定表 JSON（`deep-dive/inputs/<模块>-coverage-verdict.json`）：
   - `merge`：其实是某张已有卡的别名/简称 → 并入那张卡；
   - `non_manual`：不是本类（武技、百艺、体系名、篇目名）→ 写明归属；
   - `noise`：截句、人名、品阶、口头语、成语断字 → 写明为什么是噪声；
   - `pending`：确实是本类真条目，但本批证据不足没出卡 → 写明次数、缺什么、排在哪一批；
   - 出卡：直接写进 `inputs/<模块>.json`。
3. **硬门禁**：`coverage_audit.py` 判定率必须 100%（未判定 0 条），有未判定就返回 1，不许提交。
4. **交付带账**：报告/页面/README 必须写“候选 N 条｜出卡 M 条｜合并 a｜非本类 b｜噪声 c｜待补 d｜判定率 100%”，待补条目要在交付说明里点名，不能只留在 JSON 里。

**门禁命令**

```bash
python -X utf8 scripts/coverage_audit.py manual \
  --source <源书.txt> \
  --inputs <项目>/deep-dive/inputs/martial-manuals.json \
  --verdict <项目>/deep-dive/inputs/manual-coverage-verdict.json \
  --min-count 3 \
  --write <项目>/deep-dive/coverage/manual-coverage.md
# 退出码：0 = 判定率 100%；1 = 还有候选没结论；2 = 参数或文件错
```

**禁止清单**

- 禁止用 `entity-index.json` 的 `manual` 类当全集（它只收已出卡或碎片，天然不全）。
- 禁止“先出 3 张演示卡，剩下以后再说”当成交付；要出就出全量，出不全就走 `pending` 并明说。
- 禁止把“次数少”当不存在：次数少也要有判定，噪声就判噪声。
- 禁止在报告里省掉噪声与非本类的条目——那份清单正是“我扫过全量”的证据。

## 技能目录

```text
novel-style-forge/
├── SKILL.md
├── scripts/
│   ├── style_forge.py          # v1 基础：init / analyze / audit / check-state / new-chapter
│   ├── writing_dna.py          # 写作 DNA 蒸馏：distill（单文件/目录，自动抽样）
│   ├── book_scan.py            # L0 全书轻量测绘：book-map.json / 章节指标 CSV / MD / HTML
│   ├── deep_dive.py            # L1/L2：prepare 分层抽样 → themes 全书专题取证 → aggregate 聚合章节卡
│   ├── opening_audit.py        # 前 N 章黄金开篇深拆：章末钩子链/回报节奏/共情/信息控制/风险 + 人工卡合并（由 deep_dive.py opening 调用）
│   ├── character_atlas.py      # v2.8 全书角色图谱：全量名录/年龄/技能/时间线/行为智商/关系/声线/风险 + 人工卡合并（由 deep_dive.py characters 调用）
│   ├── performance_atlas.py    # v3.3 角色场景表现矩阵：自动候选场景/3×3 九宫格/人工卡合并 + query 写前查询 + check 写后检查（由 deep_dive.py performance 调用）
│   ├── plot_atlas.py           # v3.4 剧情结构与伏笔账本：全书剧情弧/关键转折/章节事件/伏笔埋设-回收 + 人工卡 + query/check（由 deep_dive.py plot 调用）
│   ├── timeline_atlas.py       # v1.0 全局时间线与世界历史：主线阶段/关键节点/演进关系/世界历史年表+揭示顺序 + 人工卡 + 反馈进化 + query/check
│   ├── craft_audit.py          # v2.9 写作工艺层：爽点六步活塞/金手指三层/仇恨供应链/货币轮转/关键词锚点/施工蓝图 + 人工卡合并（由 deep_dive.py craft 调用）
│   ├── style_thresholds.py     # v3.5 题材阈值配置读取/校验：七参数基线、工艺占比、陪练阈值（deep_dive.py spec thresholds 调用）
│   ├── style_spec.py           # v3.5 七参数文风规格卡 + 300 字逐行验货（由 deep_dive.py spec 调用）
│   ├── report_policy.py        # v3.5 全报告统一注入“学与不学 + 版权红线”（deep_dive.py 自动执行 / policy 子命令手动补跑）
│   ├── coach.py                # v3.11 仿写陪练三阶段 + 跨模块写前约束包/写后检查（角色/演技/剧情/身份/武学/百艺/系统）
│   ├── project_space.py        # v3.11 按小说名建立统一拆解项目文件夹 + 根入口跳转 + 导航链接保护/孤儿页自检（deep_dive.py project 调用）
│   ├── health_report.py        # v3.11 项目健康总览：模块状态/过期/孤儿页/依赖与建议重跑顺序（deep_dive.py health 调用）
│   ├── meridian_atlas.py       # v3.8 人体经脉医武双轨 3D 交互图谱：20经/362经穴口径/要穴/脏腑/场景回放/口径切换/导出（deep_dive.py meridians 调用）
│   ├── manual_forge.py         # v3.8 武功秘籍内容框架：18项核心字段/境界—杀伤力—代价/招式破解/门禁版本校验与档案卡（deep_dive.py manual 调用）
│   ├── coverage_audit.py       # v1.0 全量覆盖率审计：扫全文候选 → 与出卡对表 → 判定表逐条定性（出卡/合并/非本类/噪声/待补），判定率非 100% 返回 1
│   ├── world_atlas.py          # v3.2 世界地图与势力资料：地域/势力/边界/驻地/架构/核心人物/敌友/地形气候氛围/地标/秘境/密室/宝藏/禁地/剧情关联 + 人工卡合并（由 deep_dive.py world 调用）
│   ├── compass_map.py          # v3.2 东/南/西/北方位交互地图：读取 world-map.json + characters.json，输出自包含 world-compass.html（点击地点看说明与全部关联角色）
│   ├── system_atlas.py         # v3.2 角色与世界观系统：武器库/饰品系统/货币系统/角色阶段配置 + 别名归并/变体/年龄修正 + 人工卡合并（由 deep_dive.py systems 调用）
│   ├── arts_atlas.py           # v3.10 百艺体系：24类总纲、17类条目、接口、自洽审计与人工卡（deep_dive.py arts 调用）
│   ├── identity_atlas.py       # v3.10 种族·阶层·人生阶段·服化道图谱：四维种族/组织阶梯/人生阶段/服装阶段卡/一致性审计/视觉提示词导出（deep_dive.py identity 调用）
│   ├── martial_atlas.py        # v3.2 武学体系：所属势力/武功名称/功能定位/修炼方法/条件限制/分类/等级/传承存放/获取途径/解锁条件 + 来源/代价/反噬/克制/门禁/钩子 + 人工卡合并（由 deep_dive.py martial 调用）
│   ├── entity_index.py         # v3.2 统一实体索引：world/characters/systems/martial ID/别名/变体 → entity-index.json + 项目总入口 index.html（由 deep_dive.py index 调用）
│   ├── enemy_audit.py          # 敌方/对手系统：候选扫描 → 取证包 → 阵营卡聚合 + 行为智商/决策质量审计（由 deep_dive.py enemies 调用）
│   ├── tag_profile.py          # 番茄标签画像：频道/主分类/阅读标签/内容标签候选 + 阶段漂移 + form-fit 表单收敛（由 deep_dive.py tags 调用）
│   ├── knowledge_map.py        # 知识领域拆解：6 大类/学科分布/硬软类型/补课清单/官方免费参考目录/知识→剧情用法（由 deep_dive.py knowledge 调用）
│   ├── gate_audit.py           # 七道门禁 A–G + 六项一致性 + HTML/MD/JSON 报告 + 备份
│   ├── originality.py          # 原创性审计：字符 n-gram 连续重合（短 8 / 长 12）
│   ├── chapter_commit.py       # 章节提交/回滚/status/伏笔矩阵/情感弧线/备份恢复
│   ├── ledger.py               # v3.17 长篇账本：时间/数值/倒计时/限额/物品持有者 + extract 草稿（v3.18）
│   ├── forge_assist.py         # v3.18 写作助手：brief 写前包 / qa 章后QA / drift 漂移看板 / prefill 一致性预填 / branch 分支推演 / inject 跨书规则注入
│   ├── number_audit.py         # v3.20.1 章后数字/时间核对：禁用旧错/算式/干支年差/序数守卫 + 五问人工清单
│   ├── search_index.py         # SQLite 本地检索（正文/角色/事实/伏笔/摘要/DNA）
│   ├── pipeline.py             # v3.23.0 拆解流水线：DAG 调度/并发/超时重试/续跑/交接卡（plan/run/resume/status）
│   ├── run_ledger.py           # v3.23.0 运行账本/项目锁/模块日志/交接卡/期望产物解析
│   ├── ops_audit.py            # v3.23.0 统一运行审计：模块状态/产物契约/源指纹/交接卡 → audit/run-audit.*
│   ├── style_gap.py            # v1.1.0 换风格诊断卡：五层12项差距、三分法、主攻1–2层、硬指标、--sample-tier、嵌入14维态度对照
│   ├── narrator_profile.py     # v3.27.0 叙述者态度14维规格卡：自动候选+人工勾选+组合禁忌+煽情度0–5+旧作对照
│   ├── deep_coding.py          # v3.27.0 四级粒度作业台：tier3/10/30/full、6章型、H1–H8、场景六问、L4精算、反证门禁
│   ├── imitation_bridge.py     # v3.28.0 拆解→仿写桥接：写前约束卡/章节施工模板/动刀清单 + 写后验货
│   ├── genre_profile.py        # v3.29.0 题材上下文：module_policy/style_weights/style_axes/词包+learned
│   ├── genre_router.py         # v3.29.0 题材路由 + 反馈晋升 + 回滚
│   ├── genre_regression.py     # v3.29.0 多题材回归与题材×模块覆盖矩阵
│   └── shortdrama.py           # 短剧五类 JSON 流水线：init/check/render/export
├── assets/
│   ├── lexicons.json           # 可编辑的 AI 套路词表
│   ├── genre-profiles.json     # 12 套题材画像
│   ├── tomato-tags.json        # 番茄男频/女频标签清单与表单上限（与 novel-direction-forge 同源）
│   ├── tomato-tag-lexicon.json # 番茄标签同义词/语境词库（可编辑）
│   ├── knowledge-domains.json  # 知识领域词库：6 大类/51 个领域、硬软类型、功能与补课建议（可编辑）
│   ├── knowledge-sources.json  # 官方免费参考目录：90 个政府/学术/行业/高校/公益入口，按领域映射（可编辑）
│   ├── style-thresholds.json   # v3.5 题材阈值配置：七参数容差与目标、工艺占比阈值、陪练通过/打回/字数阈值（12 题材可编辑）
│   ├── meridians-data.json     # v3.7 人体经脉数据：20经/125个3D要穴/医学路线/武学路线/脏腑/来源口径（可编辑）
│   ├── martial-manual-template.json # v3.8 武功秘籍空白模板：18项核心字段/境界—杀伤力—代价/招式破解/门禁传承版本
│   ├── martial-manual-example.json  # v3.8 武功秘籍原创示例《玄河九转诀》：5境界/5招式/3风险/3关系/6钩子
│   ├── arts-taxonomy.json      # v3.10 百艺24类总纲：四层/五域/五要素/接口/品阶锚点/自洽六问（可编辑）
│   ├── arts-carrier-template.json # v3.10 百艺载体模板：丹方/阵图/符谱/毒经/机关图/兽契/曲谱等
│   ├── costume-card.template.json # v3.10 服化道与角色阶段卡模板
│   ├── identity-card.template.json # v3.10 种族·阶层·人生阶段卡模板
│   ├── narrator-attitude.json  # v3.27 叙述者态度14维策略：档位 options、煽情度0–5、4条组合禁忌、通用词表
│   ├── coding-taxonomy.json    # v3.27 四级粒度编码字典：抽样纪律、6章型、H1–H8、场景六问、T1–T6、L4口径、验证阈值
│   ├── project-template/       # 新小说项目模板（含 5 份 DNA 模板）
│   └── shortdrama-template/    # 短剧五类 JSON 模板
└── references/
    ├── 01-github-capability-map.md   # 能力对比、整合来源、v2 增补
    ├── 02-style-analysis.md          # 双层拆文、写作 DNA、仿写纯度
    ├── 03-role-engine.md             # 角色状态机与 OOC 分级
    ├── 04-narrative-continuity.md    # 连续性、伏笔矩阵、情感弧线、提交回滚
    ├── 05-deai-and-validation.md     # 七道门禁、六项一致性、原创性审计
    ├── 06-prompt-templates.md        # 可直接复制的提示词
    ├── 07-genre-profiles.md          # 12 套题材速查
    ├── 08-enemy-system-and-iq.md     # 敌方/对手系统、阵营卡、行为智商/决策质量评分
    ├── 09-tomato-tag-profile.md      # 番茄标签画像、阶段漂移、表单上限与 form-fit
    ├── 10-knowledge-domains.md       # 知识领域/学科拆解、硬软类型、补课清单、官方免费参考目录与知识→剧情用法
    ├── 11-opening-audit.md           # 前 N 章黄金开篇深拆：为什么吸引人、章末钩子链、回报节奏、第1-3章配方与人工卡口径
    ├── 12-character-atlas.md         # v2.8 全书角色图谱：S/A/B/C 分层、字段口径、行为智商免责声明、人工卡与设计配方
    ├── 13-craft-playbook.md          # v2.9 写作工艺层：三遍读法、六步活塞、金手指三层、仇恨供应链、货币轮转、锚点、五填空/施工蓝图、人工卡与红线
    ├── 14-world-atlas.md             # v3.2 世界地图与势力资料：字段口径、自动层边界、人工卡、--strict、产物与一致性建议
    ├── 15-system-atlas.md            # v3.2 角色与世界观系统：武器/饰品/货币/角色阶段配置、别名/变体/年龄阶段口径、人工卡、--strict、产物与建议
    ├── 16-martial-atlas.md           # v3.2 武学体系：字段口径、ID 规则（ar/mn/ln/mr/hk）、自动层边界、人工卡、--strict、产物与缺口建议
    ├── 17-performance-atlas.md       # v3.3 角色场景表现矩阵：六维模型、3×3 九宫格、自动层边界、人工卡、query/check、试点读数
    ├── 18-plot-atlas.md              # v3.4 剧情结构与伏笔账本：剧情弧/转折/章节事件/伏笔埋设-回收、人工卡、query/check、试点读数
    ├── 27-timeline-atlas.md          # v1.0 全局时间线与世界历史：阶段/节点/演进关系/年表排序与揭示顺序、人工卡、反馈进化
    ├── 19-style-spec-and-coach.md    # v3.5 七参数文风规格卡、300 字逐行验货、报告政策统一注入、仿写陪练三阶段、题材阈值配置与验收口径
    ├── 20-project-workspace.md       # v3.6 按小说名建立统一拆解项目文件夹、默认输出根、导航链接保护/恢复、project init/adopt/check 用法
    ├── 21-meridians-and-3d-body.md     # v3.8 人体经脉医武双轨 3D 交互图谱：20经/362经穴口径、要穴、脏腑、来源校验、场景回放/口径切换/导出、技术与可行性边界
    ├── 22-martial-manual-framework.md  # v3.8 武功秘籍内容框架：18项核心要素、境界—杀伤力示例、缺口清单、校验与写作清单
    ├── 23-arts-atlas.md                # v3.10 百艺体系拆解：24类总纲、四层五域、五要素、接口、自洽六问、人工卡与验收
    ├── 24-costume-identity-lifecycle.md # v3.10 种族·阶层·人生阶段·服化道连续性：四维种族、组织阶梯、12节点人生阶段、三色信物、场合适配与审计
    ├── 25-coach-integration-and-health.md # v3.11 陪练跨模块闭环、模板字段汇聚、孤儿页检测、健康总览与双版本口径
    ├── 29-retention.md               # v3.19 追读体检与自我进化：八项体检/红黄灯/补偿债/三画像/权重校准/跨书晋升
    ├── 30-economy.md                 # v3.20 物价与记账 P0：价格表/流水/余额/校验/写入流
    ├── 31-number-audit.md            # v3.20.1 数字与时间核对：五问核对法/numeric-facts 规则/首轮审计与踩坑
    ├── 32-economy-atlas.md           # v3.21 拆解侧物价与交易：货币单位/价格工价/交易/债务/购买力抽取与模块接入
    ├── 33-combat-atlas.md            # v3.22 打斗场景描写拆解：场景识别/动作链/节奏拍点/胜负代价/反例/人工卡与自学习
    ├── 34-pipeline-and-audit.md      # v3.23 拆解流水线：DAG/并发/项目锁/运行账本/交接卡/统一审计/断点续跑
    ├── 35-auto-confirm.md            # v3.24 门下省自动确认：策略/证据/复核队列/自动确认卡
    ├── 36-health-smart-heal.md       # v3.24 健康缺失智能修复 Phase A/B：适用性/自动草稿/快照回滚/三省六部
    ├── 37-review-console.md          # v3.25 人工复核台：review.html / decisions / apply 写回 feedback
    ├── 38-incremental-update.md      # v3.25 连载增量更新：章节基线 / 变化检测 / 受影响模块重跑
    ├── 39-consistency-audit.md       # v3.25 跨模块一致性审计：章节/实体/关系/门派/敌方/秘籍
    ├── 40-switch-style-gap.md        # v3.26 换风格诊断卡：五层12项、三分法、主攻1–2层、硬指标与2万字复检
    ├── 41-four-level-workbench.md    # v3.27 四级粒度作业台：抽样纪律/章型/钩子/场景六问/L4口径/反证门禁
    ├── 42-narrator-attitude.md       # v3.27 叙述者态度14维规格卡：档位/禁忌/煽情度/人工覆盖/旧作对照
    ├── 43-imitation-bridge.md        # v3.28 拆解→仿写桥接层：写前约束卡/章节施工模板/动刀清单/写后验货
└── 44-genre-router-and-evolution.md # v3.29 题材路由器/词包/五风格轴/回归覆盖矩阵/自动进化
```

按需读取：拆文/DNA 读 `02`（长篇小说三层漏斗看第 10 节）；建角色读 `03`；长篇/伏笔/提交读 `04`；审计/改稿读 `05`；提示词读 `06`；题材画像读 `07`；拆敌方/对手与 IQ 审计读 `08`；番茄标签自动识别/表单收敛读 `09`；知识领域/学科拆解与补课清单读 `10`；被问“前10章为什么吸引人/怎么仿开篇”读 `11`；拆全书所有角色/角色年龄/时间线/技能/智商/关系/声线/风险读 `12`；拆写作工艺（爽点循环/金手指/仇恨供应链/货币轮转/施工蓝图）读 `13`；整理世界地图/势力资料/地域边界/驻地秘境读 `14`；整理武器库/饰品系统/货币系统/角色年龄成长阶段装备配置/判断某系统是否尚未设计读 `15`；拆武学体系/门派武功/秘籍/传承/克制/修炼代价读 `16`；拆百艺体系/24类总纲/丹道阵法医术符文/接口与自洽审计读 `23`；拆角色在不同情绪/对话对象/情境下的语气、表情、行为差异与写前查询/写后检查读 `17`；拆全书剧情弧/关键转折/章节事件/伏笔埋设与回收账本、做写前剧情检查读 `18`；七参数规格卡/300 字验货/报告政策/仿写陪练/题材阈值读 `19`；按书名建统一项目文件夹/根入口/导航保护与自检读 `20`；拆人体经脉/穴位/医武双轨 3D 图谱/场景回放/口径切换/数据来源与准确性边界读 `21`；拆武功秘籍内容框架/境界—杀伤力—代价/招式破解/门禁版本读 `22`；拆种族/组织弟子阶梯/人生阶段/服化道与角色服装阶段/一致性审计读 `24`；追读体检/爽点密度/补偿债读 `29`；写作侧物价与记账/流水/余额读 `30`；章后数字/时间核对/干支/序数/相对日读 `31`；被问“和 GitHub 项目什么关系”读 `01`；做换风格诊断卡读 `40`；按四级粒度作业台做章节/场景/句段编码与反证门禁读 `41`；做叙述者态度 14 维规格卡与旧作对照读 `42`；把拆解结果接进仿写写前约束与写后验货读 `43`。

## 命令行约定

先定位 `<skill_dir>`（本文件所在目录），再执行。Windows PowerShell：

```powershell
$env:PYTHONIOENCODING='utf-8'
$S = "<skill_dir>\scripts"
python -X utf8 "$S\style_forge.py" --help
python -X utf8 "$S\writing_dna.py" --help
python -X utf8 "$S\book_scan.py" --help
python -X utf8 "$S\deep_dive.py" --help
python -X utf8 "$S\deep_dive.py" enemies --help
python -X utf8 "$S\deep_dive.py" tags --help
python -X utf8 "$S\deep_dive.py" knowledge --help
python -X utf8 "$S\deep_dive.py" opening --help
python -X utf8 "$S\deep_dive.py" characters --help
python -X utf8 "$S\deep_dive.py" craft --help
python -X utf8 "$S\deep_dive.py" world --help
python -X utf8 "$S\deep_dive.py" world scan --help
python -X utf8 "$S\deep_dive.py" systems --help
python -X utf8 "$S\deep_dive.py" systems scan --help
python -X utf8 "$S\deep_dive.py" martial --help
python -X utf8 "$S\deep_dive.py" martial scan --help
python -X utf8 "$S\deep_dive.py" arts --help
python -X utf8 "$S\deep_dive.py" arts scan --help
python -X utf8 "$S\deep_dive.py" performance --help
python -X utf8 "$S\deep_dive.py" performance scan --help
python -X utf8 "$S\deep_dive.py" plot --help
python -X utf8 "$S\deep_dive.py" plot scan --help
python -X utf8 "$S\deep_dive.py" spec --help
python -X utf8 "$S\deep_dive.py" spec thresholds --help
python -X utf8 "$S\deep_dive.py" coach --help
python -X utf8 "$S\deep_dive.py" project --help
python -X utf8 "$S\deep_dive.py" project init --help
python -X utf8 "$S\deep_dive.py" policy --help
python -X utf8 "$S\deep_dive.py" index --help
python -X utf8 "$S\pipeline.py" --help
python -X utf8 "$S\pipeline.py" run --help
python -X utf8 "$S\ops_audit.py" --help
python -X utf8 "$S\run_ledger.py" --help
python -X utf8 "$S\gate_audit.py" --help
python -X utf8 "$S\originality.py" --help
python -X utf8 "$S\chapter_commit.py" --help
python -X utf8 "$S\search_index.py" --help
python -X utf8 "$S\shortdrama.py" --help
```

所有命令都要能独立运行；不要依赖当前工作目录。退出码统一：`0` 成功；`1` 参数/文件/JSON 错误；`2` 开启 `--strict` 或门禁检查发现必须处理的问题。

### 一键流水线（v3.24.0，建议长篇小说优先使用）

```powershell
# 预览 DAG 计划（23 个自动模块：默认扫描 + arts_taxonomy + auto_confirm，自动补依赖）
python -X utf8 "$S\pipeline.py" plan "<小说.txt>" --project "<项目目录>" --write
# 并发跑默认 23 模块（默认并发 2、上限 4；超时 1800s、失败重试 1 次）
python -X utf8 "$S\pipeline.py" run "<小说.txt>" --project "<项目目录>" --concurrency 2
# 失败/中断后续跑（只重跑未成功模块，成功后自动清理交接卡）
python -X utf8 "$S\pipeline.py" resume "<项目目录>"
# 查看状态/锁/账本/交接卡
python -X utf8 "$S\pipeline.py" status "<项目目录>"
# 统一运行审计（--strict 有 error 返回 1；--require-all 把未运行模块算错误）
python -X utf8 "$S\ops_audit.py" audit "<项目目录>" --strict
```

运行产物在 `<项目>/deep-dive/_ops/`：`execution-ledger.jsonl`（运行账本）、`runs/<run_id>/*.log`（日志）、`locks/project.lock`（项目锁）、`handoff/<module>.{json,md}`（交接卡）、`pipeline-state.json`；统一审计报告在 `deep-dive/audit/run-audit.{json,html}`。`deep_dive.py run` / `deep_dive.py audit` 可等价转发。详细职责、状态口径与边界见 `references/34-pipeline-and-audit.md`。

### 门下省自动确认（v3.24.0，三省六部：审官院 / 封驳司）

把原“人工确认”降级为异常复核队列：`auto_confirm.py` 读取各模块候选与证据，按 `assets/auto-policy.json` 自动判定 `auto_confirmed / auto_rejected / review`；自动结论只写入 `_forge/auto-confirmed.json` 与 `auto-cards/<module>.json`，**不改六部原始产物，也不冒充 `human_confirmed`**。

```powershell
# 单独运行自动确认（流水线默认已包含 auto_confirm 模块）
python -X utf8 "$S\auto_confirm.py" run "<项目>/deep-dive" --strict
# 等价入口
python -X utf8 "$S\deep_dive.py" auto-confirm "<项目>/deep-dive" --strict
```

产物：`_forge/auto-decisions.jsonl`（逐条判定与证据）、`_forge/auto-confirmed.json`（汇总/按模块计数）、`_forge/review-queue.json`、`_forge/review-queue.md`（只列需人工复核的异常项）、`_forge/auto-cards/<module>.json`（模块消费卡）、`_forge/auto-confirm.html`（自包含看板）。审计由 `ops_audit.py` 校验每条自动判定必须有 evidence、必须存在 review-queue；完整规则见 `references/35-auto-confirm.md`。

### 健康缺失智能修复（v3.24.0 Phase A+B，中书省规划 + 六部自动准备/草稿 + 尚书省快照）

`health_heal.py <项目> --smart [--dry-run]` 把“健康缺失”分成五类处理：可自动模块走 `pipeline.py run --only`；`author_profile` 有有效抽样卡走 `deep_dive.py aggregate`，无卡则生成带缺口的自动草稿骨架；`verify_300` 用固定原创非正式试稿跑真实 `spec verify` 并标自动草稿；`coach` 调 `coach init` 生成三阶段脚手架（自动选题材并注明待复核，不写 review 记录）；`retention` 在拆解项目判 `不适用`（写作项目有章节才跑 `retention.py report`）；`martial_manual` 有真实 `inputs/martial-manuals.json` 自动 `manual build --strict`，否则 `manual scan` 后按「2–8 字标题 / 功法命名特征 / 非人物泛词 / confidence≥0.75 / 显式名称原文证据」筛候选：有合格候选自动生成草稿 JSON 并 `manual build` 标自动草稿，无合格候选只生成 prepare-only 自动草稿准备页、不编造秘籍；`enemy_system` 有真实 `enemies/cards` 自动 `enemies aggregate --strict`，否则 `enemies scan` + 过滤泛称/副词/身体碎片/低分候选后 `enemies prepare` 生成模板/证据包，并写“仅取证准备”的自动草稿页，不写敌方正卡。

- 自动草稿统一带 `<!-- NSFORGE:AUTO_DRAFT -->` 或 JSON `status=auto_draft`，`health_report.py` 单独计数为“自动草稿”、不算已生成、不进重跑队列；`retention` 记为“不适用”；`author_profile` 的 `valid_cards=0` 记为“缺失（无有效抽样卡）”。
- 所有写入前快照到 `_ops/heal-backups/<时间>/<相对路径>.bak`，并写 `_ops/heal-state.json` 与 `_ops/heal-plan.md`（含三省六部分工、动作、证据、回滚清单）。
- 自动草稿进阶为正式完成：用真实材料/人工试稿重跑对应命令覆盖产物，标记自然消失；自动草稿绝不冒充 `human_confirmed`。
- 详细规则与边界见 `references/36-health-smart-heal.md`。

### 人工复核台（v3.25.0，门下省·审官院）
```bash
python -X utf8 scripts/review_ui.py build "<项目目录>"          # auto_confirm 运行时已自动生成 review.html
python -X utf8 scripts/review_ui.py apply "<项目目录>" --input review-decisions.json --dry-run
python -X utf8 scripts/review_ui.py apply "<项目目录>" --input review-decisions.json
python -X utf8 scripts/review_ui.py status "<项目目录>"
```
- `build` 把 `_forge/review-queue.json` 变成 `_forge/review.html`：筛选、通过/驳回/改名/合并/不确定、备注、导出 `review-decisions.json`；
- `apply` 幂等写回 `_forge/feedback.jsonl`（`review-applied.json` 防重复），决策留痕 `review-decisions.jsonl`，不冒充 `human_confirmed`；详见 `references/37-review-console.md`。

### 连载增量更新（v3.25.0，尚书省·增量调度）
```bash
python -X utf8 scripts/incremental_update.py check "<项目目录>" [--source <源txt>] [--json]
python -X utf8 scripts/incremental_update.py run "<项目目录>" --baseline-only   # 首次只建基线
python -X utf8 scripts/incremental_update.py run "<项目目录>" [--dry-run] [--modules ...] [--all]
python -X utf8 scripts/incremental_update.py status "<项目目录>"
```
- 章节级基线 `_ops/incremental-state.json`；检测新增/删除/修改章节；默认只重跑 `book_map/characters/plot/timeline/economy/opening/tags`（pipeline 自动补依赖），随后自动 `auto_confirm` + `health_heal --smart` + `consistency_audit` + `ops_audit`；失败不推进基线；详见 `references/38-incremental-update.md`。

### 跨模块一致性审计（v3.25.0，门下省·封驳司）
```bash
python -X utf8 scripts/consistency_audit.py check "<项目目录>" --strict
```
- 输出 `consistency/consistency-report.{json,md,html}`；10 项检查（章节越界/章节数不一致/重复章号 info/世界关系端点/武学门派/人物关系端点/身份人物/敌方选中对象/秘籍标题/同名多类型 info）；error 阻断 `--strict`，warning 只提示；pipeline 收尾自动执行并写入 `ops_audit` 摘要；详见 `references/39-consistency-audit.md`。

### 换风格诊断卡（v3.26.0，跨作品对照层）
```bash
python -X utf8 scripts/style_gap.py template --out "<deep-dive>/style-gap/style-gap-manual.json"
python -X utf8 scripts/style_gap.py build "<目标风格项目>" "<本人旧作项目>" \
  [--target-chapters 1-3] [--old-chapters 1-3] [--manual style-gap-manual.json] \
  [--focus-layers "语言指纹,叙事机制"]
# 等价入口
python -X utf8 scripts/deep_dive.py style-gap build "<目标风格项目>" "<本人旧作项目>"
```
- 输出 `<目标项目>/deep-dive/style-gap/style-gap.{json,md,html}` 与人工模板；HTML5+CSS3+emoji+原生 JS，支持层筛选/只看动刀项/复制硬指标卡/复制人工模板；
- 五层 12 项：语言指纹（句长段落/对白旁白/词频感官/叙述者态度）→ 叙事机制（视角距离/信息投放）→ 节奏骨架（事件场景/张力爽点/章末断点）→ 人物与设定（功能位称呼/升级代价）→ 商业契约（开篇契约）；
- 自动读取 book-map/spec/opening/plot/characters/martial/combat/craft/entity-index，并回原文抽样补五感配比、叙述者态度、心理距离、每千字新设定数、事件拍点/场景字数、代价词频（标 `style-gap-sample` 代理）；
- 可迁移性三分法：`must_keep` 风格内核 / `replaceable_shell` 题材外壳 / `personal_signature` 个人习惯；每个核对项带标签，可用 `transfer_overrides` 人工改写；
- 只主攻层差距最大的 1–2 层（人工 `focus_layers` 优先，最多 2 层）；硬指标最多 3 条，按“旧作→目标”75% 差距收敛线；五步落地 + 2 万字复检；人工覆盖 JSON（数字/分类/标签/主攻层/备注）复跑重算；
- 二手拆解稿/摘要必须回原文重核：优先按 `project.json.source → book-map.source.files → spec.source → opening.source` 读原文抽样；源文缺失时 `source_recheck.all_verified=false` 并警告，不伪造；详见 `references/40-switch-style-gap.md`。

### 四级粒度作业台（v3.27.0，章节/场景/句段编码层）
```bash
python -X utf8 scripts/deep_coding.py plan "<项目目录>" --tier 30
python -X utf8 scripts/deep_coding.py build "<项目目录>" --tier 30 [--chapters 1-3] [--manual coding-manual.json] [--previous 上次coding-report.json]
python -X utf8 scripts/deep_coding.py template --out "<deep-dive>/coding/coding-manual.json"
# 等价入口
python -X utf8 scripts/deep_dive.py deep-coding build "<项目目录>" --tier 30
```
- 输出 `<项目>/deep-dive/coding/coding-report.{json,md,html}` + 人工模板；HTML5+CSS3+emoji+原生 JS，支持章型/钩子筛选、场景展开、复制人工卡模板；
- 四档抽样：3（开篇+中段+80%，只抓气味）/ 10（均匀找规律）/ 30（均匀验证稳定性）/ full（全书轻量编码）；`--chapters` 可显式覆盖；
- 内容：6 章型 IN 信息/CF 冲突/PA 爽点/TR 过渡/EM 情感/TW 反转；H1–H8 钩子；单章六要素、零增量章占比、信息增量；场景六问候选（目标/阻碍/升级链≥3级/转折/代价/退出状态）、T1–T6 转场、停留字数分型、战斗场景估算；L4 固定口径（句长按句号问号叹号切、短句≤12、长句≥30、对白不含标签、标点每千字、感官配比、修饰密度、高频动词、10 句句式模板≤30 字）；
- 反证门禁：零增量>20%、连续 H8>2、反例章解释率≥80%、双盲复拆偏差>10%、删改测试记录；`coding-manual.json` 可覆盖章型/钩子/六要素/场景，写 `validation` 后自动判定；全部自动结果都是候选/线索，须回原文复核；详见 `references/41-four-level-workbench.md`。

### 叙述者态度 14 维规格卡（v3.27.0，叙述层）
```bash
python -X utf8 scripts/narrator_profile.py template --out "<deep-dive>/narrator-profile/narrator-profile-manual.json"
python -X utf8 scripts/narrator_profile.py build "<项目目录>" [--old "<旧作项目>"] [--chapters 1,2,3] [--manual narrator-profile-manual.json]
# 等价入口
python -X utf8 scripts/deep_dive.py narrator-profile build "<项目目录>" [--old "<旧作项目>"]
```
- 输出 `<项目>/deep-dive/narrator-profile/narrator-profile.{json,md,html}` + 人工模板；HTML5+CSS3+emoji+原生 JS；
- 14 维：A1 叙事距离 / A2 叙述者人格 / A3 知情与可信度 / A4 时间姿态 / A5 插话方式；B1 评价介入度 0–5 / B2 语调主调+辅调 / B3 情绪温度 0–5 / B4 价值站位 / B5 幽默机制；C1 暴力处理 / C2 抒情留白 / C3 称呼与命名 / C4 镜头与注意力；
- 自动只给候选档位、置信度与 ≤30 字短证（默认抽开篇+中段+80% 处 3 章）；`narrator-profile-manual.json` 可覆盖维度/煽情度/固定资产；自动检查 4 条组合禁忌（零度叙事+高频煽情、隐形透明+破第四面墙、毒舌旁白+悲悯主调、可靠限知+预告式剧透）；煽情度 0–5，抽样波动 range>2 档告警；
- `--old` 输出目标 vs 旧作 14 维对照；`style_gap.py build --sample-tier 3/10/30` 会自动读取两项目的 `narrator-profile.json` 并在换风格诊断卡嵌入 14 维对照子卡；详见 `references/42-narrator-attitude.md`。

### 拆解 → 仿写桥接层（v3.28.0，写前约束 + 写后验货）
```bash
python -X utf8 scripts/imitation_bridge.py build "<项目或deep-dive>"
python -X utf8 scripts/imitation_bridge.py check "<项目>" --draft "<试稿.txt>"
python -X utf8 scripts/deep_dive.py imitation build "<项目>"
# 写前：coach brief 自动读本包写入 write-brief.md「1.5 仿写桥接包」
python -X utf8 scripts/coach.py brief "<项目>/deep-dive"
# 写后：spec verify 自动附带「🧩 仿写桥接检查」并入 fixes；coach review 计入跨模块 warn 与重写指令
python -X utf8 scripts/style_spec.py verify "<项目>/deep-dive" --draft "<试稿.txt>"
```
- 输出 `<项目>/deep-dive/imitation-pack/imitation-pack.{json,md,html}`；把三份拆解产物压成三块：写前约束卡（叙述者 14 维 + 煽情度区间 + 禁忌 + 固定资产）、章节施工模板（章型配方 / H1–H8 钩子轮换 / 场景停留 / L4 目标区间）、换风格动刀清单（主攻 1–2 层 + 硬指标 + 其余层锁定）；缺哪份来源就跳过对应小节，不报错、不伪造；
- `check` / `verify` / `review` 自动验货：煽情度代理越界、零度叙事+高煽情禁忌、L4 六项区间（<800 字只记录）、章末 H8 钩子（≥800 字才判）、style-gap 可测硬指标（AI 副词/千词、比况词/千词）；`top10_mention_share` 等需整章统计的标 info 交人工；有 warn 返回 1；
- 边界：桥接包只做拆解到仿写的转译，不在本 Skill 里写正文/写细纲；自动结果全是线索，不替代作者终审与版权红线；详见 `references/43-imitation-bridge.md`。

### 题材路由与策略层（v3.29.0，P0/P1/P2）

```powershell
python -X utf8 scripts/genre_router.py route "<项目>"                 # 识别题材，写 deep-dive/genre/genre-route.{json,md,html}
python -X utf8 scripts/genre_router.py route "<项目>" --genre mystery # 低置信/改判：人工指定
python -X utf8 scripts/pipeline.py plan "<源txt>" --project "<项目>" # 默认按 module_policy 自动跳过不适用模块
python -X utf8 scripts/genre_regression.py --roots "<样本根目录>" --expect "书名=题材id"  # 回归 + 覆盖矩阵
python -X utf8 scripts/genre_router.py feedback "<项目>" --genre mystery --category clue_terms --term "词1,词2"
python -X utf8 scripts/genre_router.py promote     # 同题材同词 ≥3 本不同书才晋升
python -X utf8 scripts/genre_router.py rollback mystery --version 1
```

- 12 题材：`assets/genre-profiles.json`（v2.0）定义 `module_policy` / `style_weights` / `style_axes` / `extra_aliases`；`assets/genre-packs/` 放 12 个题材词包 + `_generic.json` 通用回退。
- 路由低置信（`needs_review=true`）不冒充确定结论，用 `route --genre` 人工确认；`--no-auto-genre` 可关闭流水线题材裁剪。
- health 将题材不适用模块统一标「不适用」，不算缺失/重跑；`style_gap` 五层按题材加权；`narrator_profile` 增五风格轴候选与目标倾向。
- `genre_regression.py` 输出 `assets/genre-coverage.json` / `.md` 与 `docs/genre-coverage.html`：无真书样本显式标「未验/缺样本」，未人工标注的样本不计入已验。
- 反馈词只是候选，≥3 本不同书复现才晋升 learned 包，写前快照、版本递增、可回滚；详见 `references/44-genre-router-and-evolution.md`。

## 工作流

### 第 0 步：确认任务模式

- **拆书建档**：用户给对标文本，想学文风 / 准备仿写 → 走第 1–3 步。
- **仿写新章**：项目已初始化 → 直接走第 4–8 步；先读 `status.md` 与项目文件，不要重新造一套设定。
- **续写**：先读最近 2–3 章正文结尾 + `status.md` + 根目录 `world/foreshadowing-matrix.md` + `search_index.py search` 召回相关条目 → 写 brief → 续写；不得擅自改前文。
- **精修/去 AI 味**：走第 7 步，优先跑 `gate_audit.py` 与 `originality.py`；若只是通用 AI 味且本机有 `webnovel-deai-polish`，可联合使用，但以项目底色为准。
- **短剧改编**：章节已通过门禁 → 走第 9 步的结构化流水线。
- 缺少项目目录、书名、题材等信息时，用合理默认值（标题“未命名项目”、纯度“神似”）先建骨架；只在最后问必要问题。
- **拆书必须先建统一项目文件夹**：只要用户说“拆解某本小说/拆这本书/分析这本小说”，先执行第 2 步 2.0 的 `project init`，把 `book-map/` 与 `deep-dive/` 全部放进 `<拆解输出根>/<小说名>/`。**禁止**把产物散落在 Skill 安装目录、当前工作目录或小说文件旁边；下文拆书流程里的 `<项目目录>` 默认指这个 `<拆解项目目录>`（第 1 步受控仿写项目的 `style_forge.py init` 目录另算，用于写新书）。

### 第 1 步：初始化项目

```powershell
python -X utf8 "$S\style_forge.py" init "<项目目录>" --title "<书名>" --genre "<题材>" --purity 神似
```

生成：`project.json`、`style/`（含 `writing-dna.md`、`language-dna.md`、`structure-dna.md`、`perspective-dna.md`、`visual-dna.md`）、`roles/roles.json`、`world/continuity.json`、`world/terminology.json`、`outline/`（含 `branch-simulation.md`、`consistency-review.json`）、`chapters/`、`adapters/shortdrama/`。
不要用 `--force` 覆盖用户已写好的文件，除非用户明确同意。

### 第 2 步：全书测绘、分层深拆与写作 DNA 蒸馏（L0→L1→L2）

长篇小说（建议 ≥20 章或 ≥20 万字）先走三层漏斗；短篇或单段文本可直接跳到 2.3 的蒸馏。不要一上来逐章深拆，也不要随手抽 3 章就下结论。

#### 2.0 先建统一拆解项目文件夹（v3.6 必做第一步）

```powershell
# 默认输出根 = 源小说所在目录/小说拆解；也可用 --root 指定（或环境变量 NOVEL_FORGE_PROJECTS_ROOT）
python -X utf8 "$S\deep_dive.py" project init "<小说.txt 或章节目录>" --root "<拆解输出根>" --json
```

- 自动按书名（取文件名并去作者后缀，`--name` 可覆盖）新建 `<拆解输出根>/<小说名>/`，内含：
  - `project.json`（书名、源文件、创建/更新时间）；
  - `index.html`（项目根入口，自动跳 `deep-dive/index.html`）；
  - `book-map/`（L0 测绘唯一输出目录）；
  - `deep-dive/`（**所有**深拆模块的唯一输出根；`index.html` 为总入口）。
- 同名同源项目会复用；同名不同源自动加 `-2/-3`，不覆盖旧项目。已有项目目录用 `project adopt "<项目目录>" --source "<小说>"` 补齐 `project.json` 与根入口，不移动内部文件。
- 后续所有命令：`book_scan.py scan --out "<拆解项目目录>\book-map"`；`deep_dive.py <模块> ... --out "<拆解项目目录>\deep-dive"`（**唯一例外**：`performance scan --out "<拆解项目目录>\deep-dive\characters"`，脚本内部会按 `characters/` 处理）。
- 导航保护：每次 `deep_dive.py` 成功后自动重建 `deep-dive/index.html`，并运行 `guard_links`——已生成模块卡片可点击，未生成模块是灰色不可点击占位；报告里指向未生成模块的相对链接自动改回 `../index.html`（保留 `data-target`），模块补生成后自动恢复直链，点任何导航都不会 404。
- 自检：`python -X utf8 "$S\deep_dive.py" project check "<拆解项目目录>" --strict`（有失效链接返回 2）；不要在 Skill 安装目录里写任何拆解产物。

#### 2.1 L0 全书轻量测绘（全量机器扫描）

```powershell
python -X utf8 "$S\book_scan.py" scan "<对标文件或目录>" --out "<项目目录>\book-map" --project "<项目目录>" --label "<对标作品-作者>"
```

产出：`book-map/book-map.json`、`chapter-metrics.csv`（Excel 可开）、`book-map.md`、`book-map.html`（HTML5+CSS3+JS+emoji，可切指标、hover 看章节）。

- 逐章算：有效字数、句长均值/方差、对白比、情绪标签密度、套路密度、第一人称密度、角色出场、开篇/结尾类型。
- 再汇总：全书指标、5 阶段趋势、角色出场 Top、异常章节（最长/最短/对白高低/句长极值/套路/情绪标签）。
- 先读 `book-map.md`/`book-map.html`，只找三件事：**阶段变化、异常章、角色分布**；这一步不读大段原文。
- 源文件可能跳章号：`seq_no` 是文件顺序号，`chapter_no` 优先取标题里的阿拉伯数字/中文数字章号，冲突或无章号时退回 `seq_no` 并顺延保证唯一，在 `chapter_no_source` 标记。

#### 2.2 L1 分层抽样深拆 + L2 全书专题取证

```powershell
# 分层选 30–50 章，生成深拆计划与章节输入（默认 40）
python -X utf8 "$S\deep_dive.py" prepare "<对标文件或目录>" --book-map "<项目目录>\book-map\book-map.json" --out "<项目目录>\deep-dive" --count 40

# 全书 12 个专题取证（可与写卡并行）
python -X utf8 "$S\deep_dive.py" themes "<对标文件或目录>" --out "<项目目录>\deep-dive" --per-theme 6
```

- `prepare` 抽样：5 阶段每段首/中/尾（保阶段覆盖）+ 异常章（章长/对白/句长/套路/情绪标签极值）+ 固定种子随机基线；输出 `plan/selected.json`、`plan/deep-dive-plan.md`、`plan/chapter-card.template.json`、`plan/prompt-deep-dive.md`、`inputs/第NNNN章-标题.txt`、`cards/`。
- **分批写章节卡**：每批 8–12 章。每章只读 `inputs/` 对应文本，按 `plan/chapter-card.template.json` 输出 `cards/第NNNN章.json`。硬规则：只分析不改写；证据引用 ≤30 字；`do_not_copy` 只记位置和原因；不确定填 `null`/空数组；**没读原文不许编卡**。
- `themes` 内置 12 个专题（亲情/爱情/金钱/权力/打脸/暴力/医术/死亡/乡村/修炼/面子/幽默），输出 `themes/theme-evidence.json` 与 `.md`，每主题给 6 条跨章节证据。关键词命中的是**线索**不是结论，覆盖率过高（如 >90%）要在报告里标“关键词过宽，需人工复核”。可用 `--themes-file` 传自定义主题 JSON。
- 卡片写完后聚合：

```powershell
python -X utf8 "$S\deep_dive.py" aggregate "<项目目录>\deep-dive" --strict
```

产出：`author-profile.md`、`author-profile.json`、`author-profile.html`（HTML5+CSS3+JS+emoji）。校验缺卡/坏卡，`--strict` 有问题返回退出码 2。自动汇总只写“候选画像（待确认）”；把人工/模型确认结果写回 `style/perspective-dna.md`、`style/writing-dna.md`，并标“待九哥/作者确认”。

- 只有在某卷明显异常、抽样不够时，才对那一卷做定向补拆（L3），不默认全书逐章深拆。
- 文本只能分析**隐含作者/叙述者**；不要推断作者现实职业、家庭、私生活。

#### 2.2b 敌方/对手系统与行为智商审计（长篇推荐，由 `deep_dive.py enemies` 调用 `enemy_audit.py`）

写完 L1 章节卡后（或与 L1 并行），拆敌方/对手阵营，回答“对手为什么强、为什么输、输得是否合理”：

```powershell
# 1) 扫描候选（标题敌意词 + 势力/人物正则 + 全文敌意窗口 + 套路信号）
python -X utf8 "$S\deep_dive.py" enemies scan "<对标文件或目录>" --book-map "<项目目录>\book-map\book-map.json" --out "<项目目录>\deep-dive" --max-candidates 15
# 2) 生成取证包（每候选输入 txt + 两张卡模板 + IQ 评分规则 + 提示词 + 计划）
python -X utf8 "$S\deep_dive.py" enemies prepare "<对标文件或目录>" --book-map "<项目目录>\book-map\book-map.json" --out "<项目目录>\deep-dive" --count 11
# 3) 真读 inputs/ 后写 cards/<名称>.json 与 system/<名称>.json，再聚合
python -X utf8 "$S\deep_dive.py" enemies aggregate "<项目目录>\deep-dive" --strict
# 4) 只重算 IQ 报告（改了 iq_audit / dumb_moments 后）
python -X utf8 "$S\deep_dive.py" enemies iq "<项目目录>\deep-dive" --strict
```

- 候选可用 `--names "名A,名B"` 手动指定、`--exclude "误报"` 排除；自动候选门槛 `score>=15 且 occurrences>=3`，只是线索，**高分不等于反派**（可能是主角、别名、被打脸者）。
- 写单卡按 `enemies/plan/enemy-card.template.json`：世界诊断/想建立的秩序/成立的不满/核心动机/伤口/恐惧/资源/手段/能力/底线/人性窗口/主角镜像/不可兼容点/升级逻辑/胜利世界/退场方式/声线/证据/`do_not_copy`。写系统卡按 `enemy-system.template.json`：敌方阶梯、阵营利益链、战法→主角反制矩阵、威胁升级时间线、共同弱点。
- **行为智商/决策质量评分**（不是现实 IQ，只衡量虚构角色文本内决策表现）：个人 8 维（信息利用 15%、计划与后手 15%、风险控制 15%、学习与应变 10%、识人/读对手 15%、情绪控制 10%、资源调度 10%、撤退/止损 10%）1–5 分；阵营 5 维（协同/信息共享/长期计划/风控/组织学习）各 20%；加权平均×20=0–100。等级 S≥90/A≥80/B≥65/C≥50/D<50；风险 high（高影响降智点≥2 或总分<50）/mid（高影响=1 或总分<65）/low/unknown。必须同时填 `counter_evidence`（做对了什么）防止只挑黑点。
- 降智点只记录“忽略了什么信息、少了什么后手、代价是什么”，禁止用“蠢/弱智”贴标签；自动信号（没想到/竟然/跪下等）只是待审线索，不等于降智；**没读 inputs/ 不许编卡**。
- 产物：`enemies/enemy-system.{json,md,html}`、`enemies/iq-report.{json,md,html}`；`--strict` 有缺卡/坏卡/无有效卡返回 2。详细口径读 `references/08-enemy-system-and-iq.md`。

#### 2.2c 番茄标签画像与表单收敛（可选，由 `deep_dive.py tags` 调用 `tag_profile.py`）

需要在拆解阶段回答“它在番茄属于什么频道、主分类、阅读标签、内容标签”，或为开书表单准备标签草稿时跑：

```powershell
python -X utf8 "$S\deep_dive.py" tags scan "<对标文件或目录>" `
  --book-map "<项目目录>\book-map\book-map.json" --out "<项目目录>\deep-dive"
# 人工确认后覆盖 form-fit
python -X utf8 "$S\deep_dive.py" tags scan "<对标文件或目录>" `
  --book-map "<项目目录>\book-map\book-map.json" --out "<项目目录>\deep-dive" `
  --set "主分类=都市修真;主题=玄幻,都市异能;角色=神医,多女主;阅读情节=乡村,空间;内容情节=两界穿梭,收徒;情感=师徒;人设=修仙者,神医;世界观=乡村"
```

- **两层输出**：`deep-dive/tags/tag-profile.{json,md,html}` 是多候选画像（可多标签、带分数/置信度/阶段漂移/≤30 字证据）；`tag-form-fit.md` 是按番茄上限收敛的开书表单草稿（主分类/世界观只选 1 个）。
- **三层识别**：同义词词库全量扫 → `book-map` 5 阶段漂移 → 高歧义人工复核；`--set` 用于人工覆盖并校验清单外标签、超上限与互斥（多女主 × 1v1/双洁/单女主/无女主、无CP × 追妻/宠妻/1v1 等）。
- **表单只填 high/mid**：低置信候选留作备选/提醒，不强行凑满；频道/主分类在番茄签约后一般不可改，必须人工确认。
- 自动结果是**线索/候选**，不是平台审核结论；词库可在 `assets/tomato-tag-lexicon.json` 调整。详细口径读 `references/09-tomato-tag-profile.md`。

#### 2.2d 知识领域与学科拆解（可选，由 `deep_dive.py knowledge` 调用 `knowledge_map.py`）

需要回答“这本书靠哪些知识与学科领域撑起来、在故事里怎么用、仿写前补什么课”时跑：

```powershell
python -X utf8 "$S\deep_dive.py" knowledge scan "<对标文件或目录>" `
  --book-map "<项目目录>\book-map\book-map.json" --out "<项目目录>\deep-dive"
```

- **6 大类**：叙事与写作（结构统计）、人类经验与心理、世界与生活、专业/行业/技艺、价值伦理与情感、类型与媒介（可选对照 `tag-profile.json`）。
- **每个领域**：层级（core/important/background/edge）、类型（hard/soft/narrative）、分数与置信度、覆盖章节、阶段漂移、≤30 字证据、承载身份线索、知识功能、仿写价值、补课建议、**官方免费参考入口**；硬知识区分“专业资料核验”与“幻想体系内部规则自洽”。
- **六份产物**：`knowledge/knowledge-map.{json,md,html}`、`knowledge-gaps.md`（补课清单）、`knowledge-usage.md`（知识→剧情用法清单）、`knowledge-resources.md`（全 51 领域官方免费参考目录，6 大类 × 90 个政府/学术/行业/高校/公益入口）。
- **参考入口口径**：优先政府/国家级学术机构/行业组织/高校开放课程；每个入口标注主办方、类型与访问方式；幻想体系（修仙/武道/炼丹/宗门）标注“无现实官方标准，参考古籍文化 + 内部规则自洽”；访问异常时按机构名站内检索。
- 自动识别只做词面/结构线索；医学、中医、法律、财务、工程、警务等硬知识必须回专业资料或请教从业者；`book-map` 缺角色名时只给身份线索，不编造角色名。详细口径读 `references/10-knowledge-domains.md`。

#### 2.2e 前 N 章黄金开篇深拆（可选，由 `deep_dive.py opening` 调用 `opening_audit.py`）

需要回答“前 10 章为什么吸引人、用了什么写作手法、哪里会劝退、怎么迁移到新书开篇”时跑：

```powershell
# 1) 自动扫描前 10 章（不传 --cards 也能出自动报告）
python -X utf8 "$S\deep_dive.py" opening scan "<对标文件或目录>" `
  --book-map "<项目目录>\book-map\book-map.json" --out "<项目目录>\deep-dive" --chapters 10

# 2) 按 opening/opening-prompt.md 真读原文，把 10 张人工卡合并进 cards.json 后再跑一次
python -X utf8 "$S\deep_dive.py" opening scan "<对标文件或目录>" `
  --book-map "<项目目录>\book-map\book-map.json" --out "<项目目录>\deep-dive" --chapters 10 `
  --cards "<项目目录>\deep-dive\opening\cards.json"
```

- **自动层只做线索**：章末钩子分类与强度（悬念/危机/反转/情感/新目标/对白/留白/推进）、回报词线索、信息密度、句长/段长、连续同型钩子、低对白/弱钩子/缺少回报等风险；v2.7 新增 **对白专项**（引号对白段数/占比/平均段长/问句/感叹/省略/提示词覆盖/对白段占比）与 **心理专项**（内心/认知/动机/身体反应/直接情绪五类千字密度、8 类情绪分布、外化比）；不要把它说成文学裁判。
- **人工卡必填**：`one_line`（一句话留人点）、`reader_question`（读完最想知道什么）、`next_click_reason`（点下一章的直接理由）、`beats`（节拍+功能）、`techniques`（手法名+怎么用+≤30字原文证据）、`payoff`（回报类型/强度）、`ending_hook`（章末钩子类型/原文/为什么有效）、`open_loops`（悬念→回收章/状态）、`info_control`（新给/扣住）、`risk`、`scores`（hook/payoff/empathy/immersion 各1–5）。模板见 `opening/opening-card.template.json`，提示词见 `opening/opening-prompt.md`；**没读 `opening/inputs/` 不许编卡**。
- **七份产物**：`opening/opening-map.{json,md,html}`（总报告）、`opening-brief.md`（一页版：为什么追读+迁移单）、`opening-card.template.json`、`opening-prompt.md`、`opening/inputs/第NNNN章-标题.txt`；人工卡写 `opening/cards.json`（`{"cards":[...]}`）或 `opening/cards/第NNNN章.json`。
- **评分口径**：自动综合 100 分按钩子25/回报25/代入20/信息10/节奏10/推进10；人工综合 100 分按钩子30/回报30/共情20/沉浸20；对白专项分与心理专项分单列在 `score.special`，**不计入综合**（保持与旧报告可比）。最终分优先用人工复核分；自动分与人工分都要展示，不能只报总分。
- **核心分析框架**：①前三章是否形成“钩子→危机→金手指/能力”闭环；②情绪债（缺钱/亲情/羞辱/危险）是否具体、多久回收；③回报是否每1–2章小步兑现、类型是否单一；④章末钩子是否轮换、是否有连续同型；⑤信息是否一条条放、是否出现低对白说明书；⑥可迁移的是结构（钩子位置/回报间隔/情绪债/信息控制），不是人物关系、桥段、专名或原句。
- 详细口径读 `references/11-opening-audit.md`；示例产物在 `试点-乡村神医/deep-dive/opening/`（10 张人工卡，综合 80.8 / 自动 87.1；对白专项 83.5 / 心理专项 71.1）。

#### 2.2f 全书角色图谱（可选，由 `deep_dive.py characters` 调用 `character_atlas.py`）

需要回答“整本书所有角色分别是谁、多大、会什么、聪明/决策如何、什么关系、声线怎样、何时掉线、有哪些风险”时跑：

```powershell
python -X utf8 "$S\deep_dive.py" characters scan "<对标文件或目录>" `
  --book-map "<项目目录>\book-map\book-map.json" --out "<项目目录>\deep-dive" --scope all
# 人工卡写 cards/<角色名>.json 或 cards.json 后复跑；--strict 对 S/A 缺卡/坏卡返回 2
python -X utf8 "$S\deep_dive.py" characters scan "<对标文件或目录>" `
  --book-map "<项目目录>\book-map\book-map.json" --out "<项目目录>\deep-dive" `
  --cards "<项目目录>\deep-dive\characters\cards.json" --strict
```

- **分层**：S/A 深卡（年龄、身份、技能、时间线、行为智商、关系、声线、信息账本、弧线、风险）；B 简卡；C 只进名录。`--scope all|s|sa` 控制输出范围。
- **年龄**：只认名字附近直接表述；过滤差值/比较、他人名夹在中间、亲属身份间隔、经历起点（“从六岁开始/六岁那年/三岁时”）；引号内年龄按说话人归属；`age.values` 保留逐章值，年龄变化可能来自变年轻/回忆，必须复核。
- **技能与时间线**：只留能力类事件与重大变化；弱事件需强语境；同一变化最多 6 条；S 级跨全书均匀抽样，避免只覆盖前 100 章。
- **行为智商/决策质量**：复用 8 维加权（信息15/后手15/风控15/应变10/识人15/情绪10/资源10/止损10），等级 S≥90/A≥80/B≥65/C≥50/D<50；自动分只是线索，**不是现实 IQ**，S/A 以人工卡 `iq_audit` 为准；必须写 `counter_evidence`。
- **关系**：优先级 情感/暧昧 → 敌对 → 师徒/师门 → 上下级/雇佣 → 盟友/合作 → 亲属/亲密 → 同场/熟识；未成年（<14岁）不判情感；每条边附证据。
- **声线**：对白只在同一自然段归属，例句优先用“同段明确说话标记（名字+说/道/问/：，排除宾语‘对沈乐乐说’）”；`explicit_ratio` 标例句可靠度；对白计数不靠例句条数封顶。
- **风险**：长期掉线、声线缺失/样本少、目标/动机线索少、能力膨胀、退场后仍出场、疑似工具人、年龄冲突/骤降；只是提醒，不等于缺陷。
- **产物**：`characters/characters.json`、`characters-map.{md,html}`、`characters-brief.md`（一页版）、`timeline.json/md`、`relationships.json`、`characters-card.template.json`、`characters-prompt.md`、`aliases.suggested.json`、`cards/`。HTML 为 HTML5+CSS3+emoji+JS 筛选搜索，全部内容默认可见，不依赖视口淡入。
- **人工卡**：S/A 必补 `personality`、`voice`、`iq_audit`、`relationships`、`knowledge_ledger`、`arc`；没读原文不许编卡；不确定填 `null`/空数组。
- 详细口径读 `references/12-character-atlas.md`；试点产物在 `试点-乡村神医/deep-dive/characters/`（630 章 → 253 角色：S12/A30/B103/C108；1,589,225 字；80 条关系边；自动层无人工卡）。

#### 2.2g 写作工艺层（可选，由 `deep_dive.py craft` 调用 `craft_audit.py`）

需要回答“这书为什么爽、金手指怎么分层、仇恨怎么供给、爽点货币怎么轮转、关键词什么时候首次出现、每章怎么施工”时跑：

```powershell
# 自动扫描（--keywords 可选：境界名/地名/关键物件/人物名，给首现锚点；不传则用候选金手指物件）
python -X utf8 "$S\deep_dive.py" craft scan "<对标文件或目录>" `
  --book-map "<项目目录>\book-map\book-map.json" --out "<项目目录>\deep-dive" `
  --keywords "玉佩,灵液,医术,混沌塔,青州"

# 按 craft/craft-prompt.md 真读原文写人工卡（craft/cards.json 或 craft/cards/<名称>.json），再合并 + 严格校验
python -X utf8 "$S\deep_dive.py" craft scan "<对标文件或目录>" `
  --book-map "<项目目录>\book-map\book-map.json" --out "<项目目录>\deep-dive" `
  --cards "<项目目录>\deep-dive\craft\cards.json" --strict
```

- **三遍读法**：反应遍（读者情绪峰谷/弃读点）→ 结构遍（每章兑现钩子/新信息/小颠簸/章末钩子）→ 文风遍（七参数规格卡）。人工复核按这个顺序，不要先统计句长。
- **六步活塞**：压→忍→转→碾→证→挂；自动层按句匹配线索词，`挂` 只扫章节后 28%；同章 ≥4 步才进 `top_sequences`（`distinct` 线索完整度、`order_fit` 顺序贴合度，都不是质量分）。
- **金手指三层**：能力层/经济层/身世层；输出词频、覆盖章、首末章、强度标签与高频候选物件（候选不等于确认）；缺层给提醒。
- **仇恨供应链**：身份压制 / 羞辱台词 / 私仇绑定；同句可重叠归类；只统计含敌意词句；与 `enemies/iq-report.*` 联动，仇恨强 ≠ 反派不降智。
- **爽点货币轮转**：战力/境界、财富、权柄、情感、声望/认可；按 5 段统计词频份额、主导货币与轮转；某币种 >70% 提醒“偏单一”；词频不是爽点强度。
- **关键词首现锚点**：首现章/次数/首现句证据；传了 `--keywords` 就只用给定词，不混入自动候选。
- **章节施工蓝图 + 五填空**：0–15% 承接钩子、15–45% 推进+盘算、45–55% 小转折、55–85% 动作/交锋、85–100% 挂新钩；每章五填空（兑现哪个钩子/释放什么信息/小颠簸/情绪峰值行/章末钩子型与兑现距离）。蓝图是迁移模板，不是从本书自动证明的规律。
- **学与不学 + 版权红线**：可继承句法节奏/段落策略/钩子工程/信息差调度/情绪外化；不能拿原句与独创比喻、人物名与关系、具体设定表达、情节序列；原文引用 ≤30 字并注明章节。
- **产物**：`craft/craft-map.{json,md,html}`、`craft-brief.md`（一页版）、`craft-card.template.json`、`craft-prompt.md`、`cards/`；HTML 为 HTML5+CSS3+emoji+JS 自包含纸墨档案卡版式，全部内容默认可见。
- **人工卡**：必填 `title`、`pleasure_loop.steps`、`golden_finger`、`hate_supply`、`critique`、`chapter_blueprint`；`critique` 会覆盖默认清单；没读原文不许编卡；`--strict` 要求 ≥1 张有效卡且 0 张坏卡，否则返回 2。
- **自动层只是线索**：不是文学定论，不推断作者现实人格/私生活；详细口径读 `references/13-craft-playbook.md`；试点产物在 `试点-乡村神医/deep-dive/craft/`（630 章自动扫描：六步 6/6 覆盖、同章六步全中 22 章、金手指三层齐全、仇恨句 648；无人工卡）。

#### 2.2h 世界地图与势力资料（可选，由 `deep_dive.py world` 调用 `world_atlas.py`）

需要回答“这本书的世界有多大、有哪些地域/国家/位面、势力怎么分布、谁和谁接壤/敌对、宗门帮派家族驻地在哪、秘境密室宝藏禁地在哪、地图场景和剧情怎么关联”时跑：

```powershell
# 自动扫描（--places/--factions 可选：补漏真实地名/势力名；--cards 可传人工卡文件或目录）
python -X utf8 "$S\deep_dive.py" world scan "<对标文件或目录>" `
  --book-map "<项目目录>\book-map\book-map.json" --out "<项目目录>\deep-dive" `
  --places "清风别院,青云谷,南州市" --factions "洛族,万剑阁"

# 按 world/world-prompt.md 真读原文写人工卡（world/cards.json 或 world/cards/<名称>.json），再合并 + 严格校验
python -X utf8 "$S\deep_dive.py" world scan "<对标文件或目录>" `
  --book-map "<项目目录>\book-map\book-map.json" --out "<项目目录>\deep-dive" `
  --cards "<项目目录>\deep-dive\world\cards.json" --strict
```

- **地域地点**：扫描全书出现的地名后缀候选（界/域/国/州/城/村/镇/县/山/脉/谷/林/宫/殿/阁/楼/塔/寺/观/院/府/庄/别院/机场/酒店/公司等），带人名/境界/泛词清噪与别名归并；每个地点输出类别（按后缀推测）、首现章、次数、关联人物、原文证据。
- **地点字段**：地形环境、气候、氛围、标志性建筑、秘境、密室、宝藏、禁地、边界关系、剧情关联；没有命中关键词句就明确写「原文未提及」，有命中标「原文线索」并附章节+≤84字原文句。
- **势力资料**：宗门/教派、家族/族群、帮派/会社、公司/企业、官方/公共组织、其他势力；字段含驻地、势力范围、边界、组织架构（宗主/长老/弟子等角色词线索）、核心人物（人物名+角色提示+句数）、盟友、敌人、竞争/对峙、特点；缺项列 `missing_fields`。
- **关系与边界**：同句共现判定敌对/合作盟友/从属归属/竞争对峙/邻近边界；输出关系表、边界对、原文证据；自动关系只是同句线索，需人工复核。
- **地图场景**：秘境/密室/宝藏/禁地/地标等场景句，标地点、场景类型、环境、剧情关联、证据章节；`map_scenes` 供写地图/秘境/禁地桥段时取材。
- **世界层级**：由“界/域/国/位面/大世界”等名称线索推得大世界/国家/大域层级，状态标「推测」；不把推测当设定。
- **人工卡**：模板 `world/world-card.template.json`；可按 `world_layers` / `places` / `factions` / `relations` / `map_scenes` / `suggestions` 填；按 name 合并，人工字段标「人工确认」；空值不覆盖自动层；`--strict` 要求 ≥1 张有效卡且 0 张坏卡，否则返回 2。
- **不编造**：信息不足统一标「原文未提及」；自动推断统一标「推测」；原文线索标「原文线索」并给章节+短引文；引用 ≤30 字（报告证据句截断 ≤84 字）；绝不补设定。
- **产物**：`world/world-map.{json,md,html}`、`world/world-compass.html`（方位交互地图）、`world-brief.md`（一页版）、`world-card.template.json`、`world-prompt.md`、`cards/`；HTML 为 HTML5+CSS3+emoji+JS 自包含纸墨档案卡版式，全部内容默认可见、不依赖视口淡入。
- **方位交互地图**：`compass_map.py` 读取 `world-map.json` 与 `characters.json`，生成 1400×900 内联 SVG 的 `world/world-compass.html`（无外部库、无网络依赖）。按上北下南左西右东布局：中心罗盘、三层同心圈（核心/常往/远域）、区域着色、剧情足迹路线、地点关系/边界线；支持搜索、区域筛选、全部地名切换、点击标记/列表查看地点字段「原文未提及」、关联关系、原文证据及该地全部角色卡片（层级/身份/年龄/章节范围/技能/行为智商均值）。方位口径：只认地名以「东南西北」开头（避免江北市/平南市等专名误判）与绝对方位句（排除“朝着…方向”移动句），其余按区域推测，页面标注“方位示意图，非测绘”。`world-map.html` 顶部有「🧭 方位交互地图」互链入口。
- **补充建议**：报告自动生成 `suggestions`（缺失字段、未检出敌友、同名地点/势力、人工卡与一致性复核清单），用于完善世界观与地图一致性；详见 `references/14-world-atlas.md`；试点产物在 `试点-乡村神医/deep-dive/world/`（630 章，自动扫描 + 人工卡 0）。

#### 2.2i 角色与世界观系统设计（可选，由 `deep_dive.py systems` 调用 `system_atlas.py`）

需要回答“这本书有没有武器库/饰品系统/货币系统、完整清单是什么、每个角色不同年龄/成长阶段能用什么、某系统是不是还没设计、还缺什么”时跑：

```powershell
# 自动扫描（先用 --weapons/--accessories/--currencies 复核清洗清单，再用 --only-seeds 输出精校清单）
python -X utf8 "$S\deep_dive.py" systems scan "<对标文件或目录>" `
  --book-map "<项目目录>\book-map\book-map.json" --out "<项目目录>\deep-dive" `
  --max-characters 12 `
  --weapons "青冥剑,银针,飞剑,短刀" --accessories "青岚佩,储物戒指,灵戒,鬼脸面具" --currencies "龙国币,现金,银行卡,灵石,仙石" `
  --only-seeds

# 按 systems/system-prompt.md 真读原文写人工卡（systems/cards.json 或 systems/cards/<名称>.json），再合并 + 严格校验
python -X utf8 "$S\deep_dive.py" systems scan "<对标文件或目录>" `
  --book-map "<项目目录>\book-map\book-map.json" --out "<项目目录>\deep-dive" `
  --cards "<项目目录>\deep-dive\systems\cards.json" --strict
```

- **系统设计状态**：对武器库/饰品系统/货币系统分别输出 `is_designed`（`是（自动线索）`/`部分是（自动线索）`/`仅少量线索（待人工确认）`/`否（自动未检测到，需人工确认）`）、`level`、`reason`、`basis`；自动未检出不能直接断言作者没设计，必须由人工卡复核。
- **武器库**：名称/别名、类型（具体武器/通用武器类型）、分类（推测）、首现/末现章、次数、同句角色线索、功能效果、升级/进阶线索、原文证据；无证据字段标「原文未提及」。
- **饰品系统**：名称/别名、普通饰品 vs 功能饰品分层、功能效果、升级/进阶、佩戴/归属线索；无证据标「原文未提及」。v3.2 增加别名归并（如 `灵戒/储物灵戒/储物戒/储物戒指`、`青岚佩/青岚玉佩` 合并并记录 `aliases`）、颜色变体保留独立条目并标 `parent_name`/`variants`；`world_refs` 按同句地点/势力 ID 回填。
- **货币系统**：货币/支付载体、现代法币/修真货币/其他、品阶（下品/中品/上品/极品等次数）、用途/获取场景/消耗场景、全书四阶段分布与主导阶段。
- **角色阶段配置**：按 `characters.json` 的年龄变化或出场跨度切阶段（年龄缺失按章节跨度切早/中/晚），输出年龄范围+状态（原文明示/推测）、章节范围、武器/饰品/货币同句线索、其他配置（身份/技能关键词/关键事件）；v3.2 已过滤“二十来岁/十几岁”等约数年龄和回忆句倒挂，证据不足标「原文未提及」。
- **人工卡与 `--strict`**：模板 `systems/system-card.template.json`；按 `weapons` / `accessories` / `currencies` / `character_stages` / `design_status` / `suggestions` 填；按 name/别名合并，人工字段标「人工确认」；空值不覆盖自动层；`--strict` 要求 ≥1 张有效卡且 0 张坏卡，否则返回 2。
- **不编造**：信息不足统一标「原文未提及」；自动推断统一标「推测/自动判断」；原文线索标「原文线索」并给章节+短引文；引用 ≤30 字（报告证据句截断 ≤84 字）；绝不补设定。
- **产物**：`systems/system-map.{json,md,html}`、`systems/system-brief.md`（一页版）、`systems/system-card.template.json`、`systems/system-prompt.md`、`systems/cards/`；HTML 为 HTML5+CSS3+emoji 自包含档案卡版式，全部内容默认可见、不依赖视口淡入；顶部互链世界地图/角色图谱/武学体系/总入口。
- **补充建议**：报告自动生成 `suggestions`（未检出升级/功能/归属/阶段配置、饰品分层、货币兑换与阶段漂移、同名别名、与 world-map 势力/地域绑定等），用于提升系统完整性、一致性；详见 `references/15-system-atlas.md`；试点产物在 `试点-乡村神医/deep-dive/systems/`（630 章：武器 12、饰品 11/功能 8、货币/载体 5、角色阶段 35 行/12 角色，人工卡 0）。

#### 2.2j 武学体系拆解（可选，由 `deep_dive.py martial` 调用 `martial_atlas.py`）

需要回答“这本书有哪些门派/帮派武学、各武功怎么练/有什么门槛、等级怎么分、秘籍藏在哪、谁传给谁、是否克制、有什么代价/反噬、还缺哪些设定”时跑：

```powershell
# 自动扫描（自动候选有噪声，可用 --arts 补漏/精校真实武学名后加 --only-seeds）
python -X utf8 "$S\deep_dive.py" martial scan "<对标文件或目录>" `
  --book-map "<项目目录>\book-map\book-map.json" --out "<项目目录>\deep-dive"

python -X utf8 "$S\deep_dive.py" martial scan "<对标文件或目录>" `
  --book-map "<项目目录>\book-map\book-map.json" --out "<项目目录>\deep-dive" `
  --arts "青玄心经,五形长生拳,混沌九剑,开天三剑,法天象地" --only-seeds

# 按 martial/martial-prompt.md 真读原文写人工卡（martial/cards.json 或 martial/cards/<名称>.json），再合并 + 严格校验
python -X utf8 "$S\deep_dive.py" martial scan "<对标文件或目录>" `
  --book-map "<项目目录>\book-map\book-map.json" --out "<项目目录>\deep-dive" `
  --cards "<项目目录>\deep-dive\martial\cards.json" --strict
```

- **ID 口径**：武学 `ar001...`、武学秘籍 `mn001...`、传承谱系 `ln001...`、克制/冲突关系 `mr001...`、剧情钩子 `hk001...`；`m001...` 已分配给货币，不混用。
- **每项武学必答 10 项**：所属势力、武功名称、功能定位、修炼方法、修炼条件与限制、分类方式、等级划分、传承与存放位置、获取途径、解锁条件；缺失字段统一标「原文未提及」，自动推断标「推测/自动判断」，线索附章节+≤84 字原文句。
- **扩展设定**：武学来源、代价与反噬、修炼风险、克制关系、门禁与保密规则、传承谱系（传人/师承/代际）、掌握者、剧情钩子（埋伏/兑现/断章）、信息差（读者知道 vs 角色知道）、版本/残篇差异与设定缺口建议。
- **自动扫描边界**：只从后缀候选与同句线索取证；候选会做泛称/组织名/截断名清洗，仍可能漏掉未带明显后缀的功法（用 `--arts` 补漏），自动归属势力只是同句线索，需人工复核。
- **人工卡与 `--strict`**：模板 `martial/martial-card.template.json`；按 `arts` / `factions` / `manuals` / `lineages` / `relations` / `hooks` / `suggestions` 填；按 name 合并，人工字段标「人工确认」；空值不覆盖自动层；`--strict` 要求 ≥1 张有效卡且 0 张坏卡，否则返回 2。
- **产物**：`martial/martial-map.{json,md,html}`、`martial/martial-brief.md`、`martial/martial-card.template.json`、`martial/martial-prompt.md`、`martial/cards/`；HTML 为 HTML5+CSS3+emoji+JS 自包含档案卡版式，全部内容默认可见、不依赖视口淡入，顶部互链总入口/世界地图/角色图谱/装备系统。详见 `references/16-martial-atlas.md`；试点《乡村神医》630 章自动扫描：武学 8（青玄心经/混沌九剑/开天三剑/敛息功法/五形长生拳/敛神诀/法天象地/阵道真解）、势力 6、秘籍 1、传承 12、关系 0、钩子 5、缺口 7（人工卡 0，自动层为线索）。

#### 2.2l 角色场景表现矩阵（可选，由 `deep_dive.py performance` 调用 `performance_atlas.py`）

需要拆解一个角色在不同情绪、对话对象、情境下的**语气 / 表情 / 动作 / 表里反差**，或写作前查模板、写作后查 OOC 时跑：

```powershell
# 自动候选 + 合并人工卡 + 输出 HTML/MD/JSON/模板
python -X utf8 "$S\deep_dive.py" performance scan "<小说.txt>" `
  --book-map "<项目目录>\book-map\book-map.json" `
  --out "<项目目录>\deep-dive\characters" `
  --cards "<项目目录>\deep-dive\characters\cards" --strict

# 写前查询：角色 + 对象 + 情绪/场景
python -X utf8 "$S\deep_dive.py" performance query `
  --map "<项目目录>\deep-dive\characters\performance-map.json" `
  --character 陈阳 --partner 赵婷婷 --emotion 爆发

# 写后检查：表情套路/动作高频/禁用句/OOC/声线偏离，--strict 有问题返回 2
python -X utf8 "$S\deep_dive.py" performance check `
  --map "<项目目录>\deep-dive\characters\performance-map.json" `
  --character 陈阳 --file "<待检章节.txt>" --strict
```

- **六维**：情绪（真实/表面/强度0–5/桶：平静·压抑·爆发）× 对话对象（具体角色/关系/公开私下/观众）× 情境（日常/战斗/对峙/审讯/谈判/亲密/求助/危机…）× 语气台词 × 表情身体 × 行为反差。
- **3×3 九宫格**：情绪桶 × 对话对象（亲密/平级、上级/权威、敌对/陌生）；S 级建议 8–12 场，A 级 4–6 场，B/C 只写 baseline；自动上限 S12/A8，优先填未覆盖格，缺口会列出。
- **自动层只产候选**：对白归属复用 `character_atlas` 并排除“盯着/看着/对+姓名”宾语误判；对话对象优先同段/邻段姓名邻近，否则同章共现最多者（标 `partner_inferred` 与“推测”）；真实情绪/表面情绪/潜台词/微表情/表里反差/OOC 无证据写「原文未提及」，规则判断写「推测」，人工卡写「人工确认」。
- **人工卡**：模板 `performance-card.template.json`；按 `characters[].name` 合并 `baseline`（默认声线/表情/身体/行为/禁用句/OOC）与 `scenes`（同 `scene_id` 覆盖，其余追加）；`performance-prompt.md` 可让 AI 按原文起草后再人工复核；`--strict` 要求 ≥1 张有效卡、0 坏卡。
- **产物**：`characters/performance-map.{json,md,html}`、`performance-brief.md`、`performance-card.template.json`、`performance-prompt.md`、`cards/`；`characters.json` 回填 `scene_performance` 摘要。HTML 自包含、默认可见、顶部互链总入口/角色图谱/世界地图/系统/武学；统一入口 `index.html` 自动加入该页。详细字段读 `references/17-performance-atlas.md`；《乡村神医》630 章试点：42 个 S/A 角色、自动场景 384 条、人工卡 0（仅自动线索，3×3 完整覆盖需人工卡）。

#### 2.2m 剧情结构与伏笔账本（可选，由 `deep_dive.py plot` 调用 `plot_atlas.py`）

需要梳理全书剧情弧、关键转折、章节事件，或建立伏笔埋设-回收账本、写前检查前情与未回收伏笔时跑：

```powershell
# 自动扫描 + 合并人工卡 + 输出 JSON/MD/HTML/伏笔账本/模板
python -X utf8 "$S\deep_dive.py" plot scan "<小说.txt>" `
  --book-map "<项目目录>\book-map\book-map.json" `
  --out "<项目目录>\deep-dive" `
  --arc-size 30 `
  --cards "<项目目录>\deep-dive\plot\cards" --strict

# 查询：单章事件/所在弧/进行中伏笔，或按弧/关键词/未回收查询
python -X utf8 "$S\deep_dive.py" plot query "<项目目录>\deep-dive" --chapter 467
python -X utf8 "$S\deep_dive.py" plot query "<项目目录>\deep-dive" --open

# 写前检查：前情 + 剧情弧 + 进行中伏笔；给草稿检查长度/章末钩子/伏笔触达
python -X utf8 "$S\deep_dive.py" plot check "<项目目录>\deep-dive" --chapter 468 --draft "<草稿.txt>"
```

- **自动层**：按 `--arc-size` 切剧情弧（默认 30 章，不等于作者原卷）；抽章节事件句、冲突标签、人物/地点/势力、关键转折、章末钩子类型、强度分；按“伏笔句式 + 同关键词 + 回收句式”匹配伏笔回收候选。
- **口径**：伏笔状态为“未回收 / 已回收候选 / 已回收 / 弃线”；自动只标“候选/原文线索”，没有证据写“原文未提及”，回收必须回原文复核；`query` 的 `--chapter` 会列出埋设章≤N 且尚未回收/回收章≥N 的进行中伏笔。
- **人工卡与 `--strict`**：模板 `plot/plot-card.template.json`；填 `arcs` / `threads` / `events`；同 `id` 覆盖自动层，其余追加；人工条目标 `manual`；`--strict` 要求 ≥1 张有效卡、0 坏卡，否则返回 2。
- **产物**：`plot/plot-map.{json,md,html}`、`plot-brief.md`、`foreshadow-ledger.md`、`plot-card.template.json`、`plot-prompt.md`、`cards/`；HTML 自包含、顶部互链总入口/角色图谱/场景表现/世界地图/系统/武学；统一入口 `index.html` 自动加入该页。详细字段读 `references/18-plot-atlas.md`；《乡村神医》630 章试点（30 章/弧）：21 弧、166 个关键转折、53 条伏笔（自动 50 + 人工 3；未回收 51、已回收候选 2）。
- **与 `chapter_commit.py` 的分工**：本模块用于“读对标 / 拆结构 / 仿写前查账”；`chapter_commit.py` 的伏笔矩阵用于“自己写新书时逐章提交与状态管理”，两者数据不直接混写。

#### 2.2k 统一实体索引与项目总入口（可选，由 `deep_dive.py index` 调用 `entity_index.py`）

需要把各模块报告串成一个入口、按名称/别名/变体查 ID、排查同名不同类实体时跑：

```powershell
python -X utf8 "$S\deep_dive.py" index "<项目目录>\deep-dive"
```

- 读取 `world/world-map.json`、`characters/characters.json`、`systems/system-map.json`、`martial/martial-map.json`，生成 `deep-dive/entity-index.json`（实体 405：地点 65、势力 50、角色 253、武器 12、饰品 11、货币 5、武学 8、秘籍 1；别名 159；同名组 10）与自包含 `deep-dive/index.html`（模块入口卡片 + 实体类型统计 + 可搜索实体表 + 同名提醒）。
- 保留各模块原始 ID，不替换正表；`lookup` 正名优先、别名/变体补充；同名不同类只在 `same_name` 提示，不擅自合并。
- 各报告 HTML 顶部互链：`index.html`、`world-map.html`、`world-compass.html`、`characters-map.html`、`performance-map.html`、`plot-map.html`、`system-map.html`、`martial-map.html`。

#### 2.2n 七参数文风规格卡、300 字验货与仿写陪练（v3.5，可选但仿写强烈推荐）

需要把“像这本书”落成可执行验收标准，或要练仿写、检查试稿像不像、是否该打回重写时跑：

```powershell
# 1) 生成七参数规格卡（默认读 style-profile.json / book-map.json；--genre 可手动指定题材）
python -X utf8 "$S\deep_dive.py" spec build "<对标文件或目录>" `
  --out "<项目目录>\deep-dive" --book-map "<项目目录>\book-map\book-map.json"

# 2) 300 字逐行验货（--chars 可改，默认取配置 300）
python -X utf8 "$S\deep_dive.py" spec verify "<项目目录>\deep-dive" `
  --draft "<试稿.txt>" --title "试稿一"

# 3) 查看/校验题材阈值（12 个题材可编辑 assets/style-thresholds.json）
python -X utf8 "$S\deep_dive.py" spec thresholds --genre xuanhuan
python -X utf8 "$S\style_thresholds.py" validate

# 4) 仿写陪练：初始化 → 提交阶段稿复盘 → 查看进度
python -X utf8 "$S\deep_dive.py" coach init "<项目目录>\deep-dive" --topic "同题练笔方向"
python -X utf8 "$S\deep_dive.py" coach review "<项目目录>\deep-dive" --stage 1 --draft "<试稿.txt>"
python -X utf8 "$S\deep_dive.py" coach review "<项目目录>\deep-dive" --stage 2 --draft "<异题稿.txt>" --strict
python -X utf8 "$S\deep_dive.py" coach review "<项目目录>\deep-dive" --stage 3 --draft "<定稿.txt>" --selfcheck "<自查表.md>"
python -X utf8 "$S\deep_dive.py" coach status "<项目目录>\deep-dive"
python -X utf8 "$S\deep_dive.py" coach brief "<项目目录>\deep-dive"

# 5) 旧报告补注入“学与不学 + 版权红线”；项目健康总览
python -X utf8 "$S\deep_dive.py" policy "<项目目录>\deep-dive"
python -X utf8 "$S\deep_dive.py" health "<项目目录>\deep-dive"
```

- **七参数**：句长节奏（平均句长/短句占比/长句占比）、段落留白（平均段长/独句段占比）、对话风格（对白占比/对白均长/问句占比/提示语覆盖率）、声效描写配比（感官词/声音词每千字）、视角/叙述者介入（第一人称占比、叙述者标记每千字）、词汇偏好（AI 词/比况词/口语词每千字）、情绪处理（直白情绪每千字、情绪外化覆盖率）。每项给目标区间（源书实测 ± 容差，读 `style-thresholds.json`）与 ≤30 字原文证据。
- **规格卡产物**：`spec/style-spec.{json,md,html}`、`spec/style-spec-brief.md`（一页速查）；HTML 自包含、带政策段，顶部互链总入口与验货/陪练页。
- **300 字验货**：`spec verify` 取试稿前 300 个非空白字符，逐行（段落；单段按句）标技术动作/提醒/改法，逐指标对照并给拟合分与“通过/需修改/打回重写”结论；产物 `spec/verify/verify-300.{json,md,html}`。目标区间是“像不像”的参考，不是文学裁判；一句话“通过”仍可保留打磨建议。
- **占位规则（不做假数据）**：没给 `--draft` 或加 `--placeholder` 时，`spec verify` 只写占位说明页（为什么空 / 怎么补 / 补完得到什么 / 边界），页面带 `<!-- NSFORGE:PLACEHOLDER -->` 标记；健康报告 `health_report.py` 把它记 **占位待补**（不混进“已生成”），总入口 `entity_index.py` 的卡片仍可点并标「（占位）」/「占位页 · 待补」。占位不是交付：拿到试稿后必须跑真实验货覆盖它。
- **仿写陪练三阶段**：阶段 1 同题仿写（用原书相似情境练笔，严禁抄原句）→ 阶段 2 异题移植（换题材/换人物，自动检查专名避让与原文重合）→ 阶段 3 参数自查（提交自检表，至少覆盖 4 个参数）。`coach init` 生成 `coach/coach-map.{json,md,html}`、`coach-brief.md`、`coach-prompt.md`、三阶段说明、打卡表模板与 `coach-card.template.json`；`coach review` 写 `coach/reviews/stage-N-round-R.{json,md,html}` 并更新进度。**非“通过”必须按重写指令改完再交下一轮**；`--strict` 非通过返回 2；`min_chars`（默认 300）不足按硬失败打回重写（建议真正练笔 800–1200 字）。
- **专名避让**：`coach init` 从 `entity-index.json` 取角色/地点/势力/武学/秘籍高提及专名作避让表（上限 150），阶段 2/3 命中即提醒；普通物件（如银针）不算专名。`coach review` 联动 `originality.py` 查原文重合。
- **报告政策统一注入**：`report_policy.py` 在 `deep_dive.py` 成功后自动给该 out 目录下全部深拆 HTML/MD 追加“✅ 可以学 / ⚠️ 不要学 / 🚫 版权红线”（幂等标记 `POLICY_SECTION_START/END`）；已自带政策段的 `craft-map` 自动跳过。手动补跑用 `deep_dive.py policy <deep-dive>`。
- **题材阈值**：`assets/style-thresholds.json` 含引擎容差、默认七参数目标、12 个题材 `override`、`craft`（六步覆盖/单一货币占比）与 `coach`（验货字数/通过分/打回分/最大轮数/最少字数）。`craft_audit.py` 与 `style_spec.py`、`coach.py` 均支持 `--genre/--thresholds`（`craft scan --genre xuanhuan`）。
- **边界**：自动分层验货与拟合分只是“技术动作”体检；阶段 2 是否真的“换题”无法靠脚本证明，需作者确认；不要为了分数把稿子改得机械。详细口径读 `references/19-style-spec-and-coach.md`；试点产物在 `试点-乡村神医/deep-dive/spec/` 与 `coach/`。

#### 2.2p 陪练跨模块闭环、健康总览与导航（v3.11，P0/P1/P2）

- **写前约束包**：`coach init` / `coach brief` 生成 `coach/write-brief.{json,md}`，汇集七参数目标、角色声线/OOC、剧情弧与未回收伏笔、世界势力、种族/阶层/服化道、武学百艺代价、系统装备与最近门禁；模块缺失自动跳过并在 `modules` 标记。写前先读它。
- **写后跨模块检查**：`coach review` 增加 `module_checks`：角色禁用句/OOC 警告、信物缺失提示、设定模式服装穿帮警告、原书武学/百艺代价提示、未回收伏笔关键词提示、异题阶段原书装备名警告、最近门禁提示；`warn` 计入需修改，`info` 仅提示；自动项需人工复核。
- **模板字段汇聚**：`identity_atlas.py` 自动读取 `characters/cards*` 的 `costume_profile` 与 `world/cards*` 的 `species_optional` / `social_ladders_optional` 并合并进 Identity 图谱；`character_atlas.py` / `world_atlas.py` 报告也展示这些可选段，避免“填了不出报告”。
- **总入口补链**：模块卡支持子报告入口（敌方系统卡、百艺总纲、300 字验货样例），并补 `author-profile.html`、`health/health-report.html` 卡片；`project check --strict` 新增孤儿页检测（存在 HTML 却无页面链接到它即返回 2）。
- **统一导航**：`deep_dive.py` 成功后自动给 deep-dive 页面幂等追加“项目总览 / 仿写陪练 / 项目健康”底部链接，再由 `guard_links` 兜底。
- **健康总览**：`deep_dive.py health "<项目或deep-dive>"` 生成 `health/health-report.{json,md,html}`，列出模块状态、缺 JSON/HTML、源/上游过期提醒、依赖关系、建议重跑顺序、孤儿页与失效链接。
- **陪练趋势**：`coach-map.html` 显示已接入模块、写前包入口、逐阶段复盘链接、评审历史与评分趋势（内联 SVG）。
- **版本口径**：根 `VERSION` = Skill 发行版本；各脚本 `VERSION` = 模块功能版本，可独立演进；说明见 `references/25-coach-integration-and-health.md`。
- **边界**：`health` 的上游过期以“上游 JSON 比下游新超过 6 小时”作提醒，不代表下游结论必然失效；跨模块自动检查只产线索，不替代人工复核与正式章节 `gate_audit.py`。试点 `《乡村神医》` 已跑通 1 轮 `coach review`（阶段 1，通过 85 分，跨模块提示 0 warn），并生成写前约束包与健康总览。

#### 2.2o 人体经脉医武双轨 3D 交互图谱（v3.7，可选）

需要把中医经络与小说武学写成“可查、可看、可对比”的一套设定时跑：

```powershell
python -X utf8 "$S\deep_dive.py" meridians scan --out "<项目目录>\deep-dive" --name "书名"
# 生成后自动刷新总入口 index.html、报告政策段与导航保护
python -X utf8 "$S\deep_dive.py" project check "<项目目录>" --strict
```

- **产物**：`meridians/meridians-map.html`（零外部依赖、离线可开的 3D 交互图谱）、`meridians-map.json`、`meridians-map.md`、`meridians-brief.md`。
- **数据范围**：20 条经脉（十二正经 12 + 奇经八脉 8）；14 条经穴主干（十二正经+任督）共 362 穴（GB/T 12346-2021，含督脉印堂 GV24+）；WHO 2008 为 361 穴（印堂列经外奇穴），页面显式标注差的 1 穴来自归属；125 个 3D 标注要穴（远端交会穴公孙/足临泣不连线）。
- **交互**：医学路线（实线）/武学路线（金色虚线）/医武对比（叠加）三模式；20 经目录搜索与分组（十二正经/奇经八脉/手三阴/手三阳/足三阳/足三阴/任督）；T 姿线框人体、拖拽旋转、滚轮缩放、正/背/侧/复位视图；穴位 hover 显示代码、定位、功能与武学映射；点击经脉/总表“查看”联动；总表/脏腑关系/来源/校验清单/建议与可行性边界。
- **数据资产**：`assets/meridians-data.json` 可编辑；每条经含 `medical`（循行/传统应用/健康益处）、`martial`（路线名/行气顺序/重点/阶段/招式/反噬）、`comparison`、`organs`、`points`（代码/要穴/3D 坐标/定位/功能/`onRoute`）、`writingHooks`。坐标是示意比例（y=0–100），不是毫米级解剖坐标。
- **3D 实现**：`meridian_atlas.py` 在单文件 HTML 内用 Canvas 2D 自建 3D 投影（yaw/pitch/透视/深度明暗/样条/粒子流向），不引 Three.js/CDN，本地 `file://` 可开；适合教学示意与写作设定，不是临床定位工具。
- **红线**：不提供针刺深度；页面头部、数据说明、政策段三处写明“教学示意，不构成诊疗建议”；武学路线明确标“小说设定，非医学结论”；不要把 3D 坐标宣传成临床取穴或 AI 自动定位准确率。
- **边界与验收**：详细数据口径、技术难点、可行性边界与验收读 `references/21-meridians-and-3d-body.md`；试点产物在 `试点-乡村神医/deep-dive/meridians/`。

#### 2.2p 武功秘籍内容框架（v3.8，可选）

需要为一部或多部武功秘籍建立“能校验、能写作、能查境界战力”的完整档案时跑：

```powershell
# 复制模板先填：assets/martial-manual-template.json → <项目>\deep-dive\inputs\martial-manuals.json
python -X utf8 "$S\deep_dive.py" manual build --input "<项目>\deep-dive\inputs\martial-manuals.json" --out "<项目>\deep-dive" --strict
```

- **18 项核心字段**：`id/title/aliases`、`meta`（作者/年代/稀有度/完整度/载体/canon_status）、`faction`、`origin`（来源/真相/传言）、`taxonomy`、`requirements`（硬/软限制）、`practice`（阶段/征兆/替代/纠错）、`realm_system`、`realms[]`（7 项杀伤力+代价+突破+失败）、`moves[]`（效果/画面/破解/消耗）、`risks[]`（触发/短期/长期/救治/预防）、`relations[]`（克制/互补/反制）、`access`（门禁/惩罚/存放/获取/解锁）、`lineage[]`、`knowledge_state`（真相/江湖/主角/敌方）、`versions[]`（真本/残篇/伪本）、`hooks[]`、`stats`（战力/代价曲线）。
- **境界—杀伤力**：通用示例梯 `凡俗武人→三流→二流→一流→宗师`，每档给对物/对人/防御/身法/范围/续航 + 代价；示例《玄河九转诀》5 境界完整演示。
- **校验**：id 必须 `mn\d{3}`；`realm_system.count == len(realms)`；`level` 连续且 ≥3 境；每境 7 项伤害、代价、突破、失败齐全；每招必须有破解与消耗；每风险必须有救治；每关系必须有反制；每解锁条件必须有类型/条件。`--strict` 有错误返回 2。
- **产物**：`martial-manual/manual-map.{json,md,html}`、`manual-brief.md`；总入口在文件存在时显示“📜 武功秘籍内容框架”卡片。
- **模板与示例**：`assets/martial-manual-template.json`、`assets/martial-manual-example.json`（原创虚构示例，不对应任何既有小说/现实门派）；生成示例在 `examples/martial-manual/`。
- **边界**：杀伤力与境界为虚构写作尺度，不提供现实训练/搏击指导；来源未提及项写“原文未提及”，原创示例必须标 `canon_status=原创示例`。
- **方法论**：字段定义、遗漏设定清单、20 条检查清单与优化建议读 `references/22-martial-manual-framework.md`。

#### 2.3 写作 DNA 蒸馏

1. 收集对标文本：可单文件、多文件或目录（支持 `.txt`/`.md`）。超长文本会自动等距抽样，避免整本塞上下文。
2. 跑蒸馏：

```powershell
python -X utf8 "$S\writing_dna.py" distill "<对标文件或目录>" --project "<项目目录>" --label "<对标作品-作者>"
```

产出：`style/style-profile.json`、`style/style-auto-analysis.md`、`style/writing-dna.auto.md`。自动抽取：篇幅/章节数、句长均值与方差、对白比例、常用词、视觉词频、章节结构观察、候选原文片段、题材画像命中。
3. 读 `writing-dna.auto.md`、`book-map.md`、`deep-dive/themes/theme-evidence.md`，把自动结论人工改写进五份 DNA：
   - `writing-dna.md`：总纲（底色、叙事姿态、不可替代的阅读体验）
   - `language-dna.md`：语言层（句子、词汇、对白、留白、禁用方向）
   - `structure-dna.md`：结构层（章节节奏、场景切换、钩子、信息释放）
   - `perspective-dna.md`：视角与判断层（叙述距离、作者态度、角色怎么看世界）
   - `visual-dna.md`：视觉/感官层（镜头感、色彩、物件、身体反应）
   **`style-soul.md` 与 `perspective-dna.md` 的人工底色优先于自动统计。**
4. 填 `style/style-guide.md`（表层施工规则）、`style/samples-positive.md`、`style/samples-negative.md`。
5. 可选：需要更深的表层统计时，再跑 `style_forge.py analyze`（对白、情绪词、漂移基线）。把明确禁用的词/句式写进 `project.json` 的 `rules.banned_words` / `rules.banned_patterns`，需要豁免的词写入 `rules.whitelist`。

详细方法见 `references/02-style-analysis.md`（长篇小说三层漏斗见第 10 节）。

### 第 3 步：角色、连续性、术语立档

- 编辑 `roles/roles.json`：至少补齐主要角色的 `core_beliefs`、`fears`、`wounds`、`defenses`、`obsessions`、`private_anchors`、`voice`、`state`（含 `emotion`）、`emotional_arc`、`ooc_guardrails`。不要只写“高冷/温柔”。
- 填写 `world/continuity.json`：当前章、时间线、已埋伏笔、物品、事实（区分 `known_by` 与 `reader_knows`）。
- 编辑 `world/terminology.json`：专名、称谓、术语的统一写法与禁用错写。
- 跑检查：

```powershell
python -X utf8 "$S\style_forge.py" check-state "<项目目录>"
```

错误必须修；警告逐条决定“补全/接受”。字段说明见 `references/03-role-engine.md`、`references/04-narrative-continuity.md`。

### 第 4 步：本地检索与写前 brief

建索引（首次或正文大批改动后）：

```powershell
python -X utf8 "$S\search_index.py" index "<项目目录>"
python -X utf8 "$S\search_index.py" search "<项目目录>" "本章关键词 角色名 伏笔" --top 5
```

检索范围：章节正文（600 字分块）、角色卡、事实、伏笔、物品、章节摘要、文风 DNA、伏笔矩阵、情感弧线。

建章节目录：

```powershell
python -X utf8 "$S\style_forge.py" new-chapter "<项目目录>" --number 1 --title "<章节名>"
```

生成 `chapters/第1章-<章节名>/brief.md`、`正文.md`、`consistency.json`。若项目启用了分支推演，先填根目录 `outline/branch-simulation.md`（2–3 条互斥走向，对比后选一条写进 brief）。

写前按以下顺序加载，不要全量塞入无关内容：

1. `status.md`（项目唯一入口）
2. `style/writing-dna.md` + `style/perspective-dna.md` 的“一句话校准卡”
3. `style/language-dna.md` 的句式/对话/情绪/禁止清单
4. 本章 `brief.md` + 检索召回的相关条目
5. 本章出场角色的 `roles.json` 字段（信念、创伤、防御、声线、当前 state、关系、OOC guardrails、情绪弧线）
6. `world/continuity.json` 相关 facts / foreshadowing / items + `world/foreshadowing-matrix.md`
7. `style/samples-positive.md` 1–3 段 + `samples-negative.md` 摘要

### 第 5 步：写正文

- 写入 `chapters/第N章-<章节名>/正文.md`。
- 按 brief 的场景节拍推进；不新增重大事件或改变结局；必须新增时先改 brief 并说明原因。
- 遵守 `project.json` 的 `imitation_purity`：默认“神似”，只学叙事逻辑、语气、节奏、留白；不搬原句。
- 每写 800–1200 字做一次内省：有没有说破情绪、套路短语、OOC、台词同腔。发现问题只重写最近段落，不要等全文写完再大改。
- 禁止把 brief 中的“潜台词”直接写进正文；潜台词要藏在动作和台词里。
- 角色称呼按 `roles.json` 的 `address_policy` 与 `world/terminology.json` 执行。

提示词模板见 `references/06-prompt-templates.md` 第 4 节。

### 第 6 步：门禁审计（七道 + 六项 + 原创性）

1. 先跑自动门禁：

```powershell
python -X utf8 "$S\gate_audit.py" "<项目目录>\chapters\第1章-章节名\正文.md" --project "<项目目录>" --out "<同目录>\gate.md" --json "<同目录>\gate.json" --html "<同目录>\gate.html" --backup
```

门禁 A–G：A 禁用词与术语 / B 套路句式与 AI 辞藻 / C 情绪呈现 / D 节奏与段落呼吸 / E 对白自然度 / F 总结升华与说教 / G 旁白侵入。另含六项一致性（读取同目录 `consistency.json`）：剧情逻辑、人物目标、情绪与关系、身体与信息、场景与转场、章末承接。
- 缺 `consistency.json` 或存在 `pending` 时总判定 `PENDING_MANUAL`，`--strict` 退出码 2；任意两项一致性 warn/fail 会阻断。
- 备份与白名单：`--backup` 自动备份原稿；`project.json` 的 `rules.whitelist` 可豁免指定词/短语（记录豁免数量，不静默忽略）。
- `--fix-punct-out` 仅修复引号/标点，不改正文语义。

2. 人工/模型逐项填写 `chapters/第N章-章节名/consistency.json`（六项分别给 `pass`/`warn`/`fail` + 说明），然后复跑 `gate_audit.py`。
3. 跑原创性审计（对标源文件可多个，或目录）：

```powershell
python -X utf8 "$S\originality.py" "<项目目录>\chapters\第1章-章节名\正文.md" "<对标源文件或目录>" --project "<项目目录>" --out "<同目录>\originality.md" --json "<同目录>\originality.json"
```

（对标源可传多个位置参数；省略时读取 `style-profile.json` 的 `source.files`，都没有会报错，不会假装 LOW。）

阈值：短重合 8 字、长重合 12 字；`HIGH`（≥12 字重合或短覆盖 ≥5%）必须重写相关段落；`MEDIUM` 人工逐条复核；`--strict` 对 HIGH/MEDIUM 返回 2。
4. 处理优先级：
   - **P0**：禁用词/术语错写、一致性 fail、原创性 HIGH、剧情事实冲突 → 必须改。
   - **P1**：情绪标签、套路句式、章末升华、旁白侵入 → 优先改。
   - **P2**：微动作复读、长段、节奏均匀、对白长句 → 适度改。
   - **P3**：漂移分微调 → 只在语义不受损时改。
5. 改完复跑 `gate_audit.py` 与 `originality.py`，附前后对比。**不得为了降分牺牲角色声线或把正文改得机械。**

详细规则见 `references/05-deai-and-validation.md`。

### 第 7 步：章节提交、回滚与状态

先把本章真实变化写成 patch JSON（只写确实发生的，不要编造），字段支持：
`role_updates`（`state` / `state.knows_add` / `relationship_updates` / `emotional_arc` / `change_log`）、`facts_add`、`facts_updates`、`foreshadowing_add`、`foreshadowing_updates`、`timeline_add`、`items_add`、`items_updates`、`chapter_summary`。

```powershell
python -X utf8 "$S\chapter_commit.py" commit "<项目目录>" --chapter 1 --patch "<patch.json>"
```

提交会自动：校验 `gate.json`（FAIL/PENDING_MANUAL/MISSING 默认阻断，确需强制用 `--force` 并记录 forced）→ 快照 `roles.json`/`continuity.json`/`terminology.json` → 应用 patch → 写章节 `commit.json` → 刷新 `status.md`、`world/foreshadowing-matrix.md`、`world/emotional-arcs.md`。

回滚（恢复提交前快照）：

```powershell
python -X utf8 "$S\chapter_commit.py" rollback "<项目目录>" --chapter 1
```

备份/恢复任意文件：

```powershell
python -X utf8 "$S\chapter_commit.py" backup "<项目目录>" "<文件路径>"
python -X utf8 "$S\chapter_commit.py" restore "<项目目录>" --id "<backup_id>" [--to "<目标路径>"]
```

提交后重跑 `search_index.py index` 与 `style_forge.py check-state`；有错误必须修，有警告说明取舍。

### 第 7.5 步：账本（ledger.py，v3.17 起）——时间 / 数值 / 倒计时

长篇写到后面必错的三类事，交给 `world/ledger.json` 当**唯一事实源**（纯 JSON，不需要数据库；检索仍用 `.forge/index.sqlite` 即可）。有账本时 `check-state` 会自动带上账本校验。

```powershell
$S = "<novel-style-forge>\scripts"
python -X utf8 "$S\ledger.py" init   "<项目>"                 # 建 world/ledger.json 模板
python -X utf8 "$S\ledger.py" check  "<项目>"                 # 自动算账：加减守恒 / 日期不倒流 / 倒计时 / 限额
python -X utf8 "$S\ledger.py" brief  "<项目>" --chapter 3     # 写前状态条（贴到 brief.md 顶部）
python -X utf8 "$S\ledger.py" reconcile "<项目>" "<正文.md>" --chapter 4 --strict   # 正文数字对账
python -X utf8 "$S\ledger.py" extract  "<项目>" "<正文.md>" --chapter 4 --out "<章目录>\ledger-patch.draft.json"  # 从正文抽数字/日期/相对时间 → patch 草稿（v3.18）
```

- **五类账**：`calendar/days` 时间账（世界历 + 故事第几天 + 今天）｜`variables` 数值账（钱/药/换息累计，每条 `history` 记 `before/change/after/why`，支持 `derived_from` 合计、`patterns` 正文对账正则）｜`clocks` 倒计时（`start_day + span_days = due_day`，过期未结报警）｜`limits` 限额（如“换息一日不过三”，跨日未归零报警）｜`holders` 物品持有者（必须是角色 id）。
- **写进账本要过 `chapter_commit` patch**：`ledger_day` / `ledger_days_add` / `ledger_var_deltas`（`{id, change, why}`）/ `ledger_var_set` / `ledger_vars_add` / `ledger_clocks_add` / `ledger_clocks_updates` / `ledger_limits_add` / `ledger_limits_updates` / `ledger_holders_set`。commit 会快照并在 rollback 时一并恢复 `ledger.json`。
- **口径**：账本 > 正文/摘要。对不上改正文；真要改账走 commit 留痕。没变化的也要显式写（`change: 0` 可省，但“跨日重置限额”必须写）。
- **每章固定动作**：`ledger.py brief` 贴 brief 顶部 → 按状态条写正文 → `ledger.py extract` 出 patch 草稿 → `ledger.py reconcile` → 写 ledger_* patch → `chapter_commit` → `forge_assist.py qa`（一键串起 gate/originality/对账/经济层/数字核对/check-state/追读）→ 看 `qa.md`；**数字核对不过不得交付**。
- **v3.18 起**：`extract` 的草稿只做“候选”，`ledger_day / var_deltas / clocks / limits` 里的值必须人对一遍（它不知道“卖木牌换钱”这种隐含变动），确认后再写进 `chapter_commit` 的 `ledger_*` 字段。

### 第 7.6 步：写作助手（forge_assist.py，v3.18 起）——写前 / 写后 / 推演 / 注入

把“靠人记”的环节收成六条命令（纯读本地文件；`qa` 会写章目录 `gate.* / originality.* / qa.md`）：

```powershell
python -X utf8 "$S\forge_assist.py" brief   "<项目>" --chapter 4 --title "西厢" [--recall 关键词] [--out <brief.md>]
python -X utf8 "$S\forge_assist.py" qa      "<项目>" 4
python -X utf8 "$S\forge_assist.py" drift   "<项目>" [--last 3] [--spec <style-spec.json>] [--strict]
python -X utf8 "$S\forge_assist.py" prefill "<项目>" 4 [--force]
python -X utf8 "$S\forge_assist.py" branch  "<项目>" 4 [--out <outline/branch-candidates-第4章.md>]
python -X utf8 "$S\forge_assist.py" inject  "<项目>" [--kb <novel-direction-knowledge>]
```

- **brief（写前包）**：把账本状态条、文风卡（指标/校准/红线）、未回收伏笔（按埋设章）、最近三章摘要、角色 state、禁用词/句式和章长、跨书规则 `evolve_rules`、可选检索召回，一口气写进章目录 `brief.md`（替换 `<!-- AUTO-BRIEF:START/END -->` 之间的旧块，不伤手写内容）。
- **qa（章后 QA）**：串跑 `gate_audit`、`originality`（自动从 `style-learn.json → source_dir → style-profile.json → source.files` 找对标原文）、`ledger reconcile`、`economy_check`、`number_audit`（v3.20.1，第 3.6 节）、`check-state`、追读体检，写 `qa.md` 并输出“改哪几处（按优先级）”。
- **drift（文风漂移看板）**：逐章算 `style_spec.compute_metrics`，对 `style-spec.json` 每项 `metric_checks.target` 打 ✓ / ✗；`△公差外` = 超出目标容差但仍在 `genre_range` 题材合理区间（提示级），`✗` = 连题材区间都出了（必修）。写 `world/style-drift.md`；`--strict` 有 ✗ 返回 1。
- **prefill（六项一致性半自动预填）**：自动摘出场角色（按 roles.json 名字/称呼匹配）、数字量词 Top10、章末两段、账本条，填进 `consistency.json` 里仍 pending 的六项 note，**status 保持 pending 不代判**；人改 pass/warn/fail 后再跑 gate。
- **branch（下一章三选一推演）**：从账本倒计时、未回收伏笔、卷表生成 A 按约赴面 / B 反将一军 / C 换视角 三条互斥分支与取舍表，写 `outline/branch-candidates-第N章.md`（只是骨架，选定后抄进 `outline/branch-simulation.md`）。
- **inject（跨书规则注入）**：读 `novel-direction-knowledge/rules.json` 的 `promoted` → 写 `project.json.rules.evolve_rules` + `evolve_version/updated_at`；没有晋升规则就写明“候选在攒证据”，不假装有。
- **口径**：`brief` 的 `截至第 N 章` 用账本当前状态（写第 N 章时为第 N-1 章末）；`qa` 的原创性源文件来自 `style-learn.json.source_dir`；`drift` 的 spec 也走同一条链。
- **自动建立（v3.17.1）**：`style_forge.py init` 建项目时自动生成空账本 `world/ledger.json`；`new-chapter` 生成 brief 时自动把【写前状态条】贴到 brief 标题下（已有则不重复贴）；立项交接建项目后，第 1 章写前只需把第 1 天日历、起始数值、金手指限额填进账本。

### 第 7.6.1 步：数字与时间核对（number_audit.py，v3.20.1）——每章必跑

**门禁 PASS + 账本 0 不一致 ≠ 数字没算错**。跨章硬伤（“昨天”其实是七天前、出工十天却写二十天、干支差九年写“十一年”、正册第十一行点丁念到第九个、原写三个字写成两个字）由本层专门抓。详见 `references/31-number-audit.md`。

```powershell
python -X utf8 "$S\number_audit.py" "<项目>" --chapter 5 --write     # 单章：自动规则 + 人工清单 number-audit.md
python -X utf8 "$S\number_audit.py" "<项目>" --write                 # 全书逐章
```

- **项目硬口径**：`world/numeric-facts.json` —— `equations`（月钱/欠款链/门槛/余款等可计算算式）、`forbidden`（已翻过的车禁用写法）、`guards`（防回归的正确写法必须命中）；另自动识别“X年…今年Y…整整N年”用 60 干支表验年差。没有该文件也能出人工清单，但不编规则。
- **五问核对法**：①钱从哪来、到哪去、余额=流水；②实际出工天数/已领+未领=总额；③第X行/第X个/第X名/第X字；④干支年差/年龄/十年之期；⑤今天/昨天/明天对 `ledger.day_index`。
- **写前防呆**：`forge_assist.py brief` 自动带「1.7 数字口径卡」——日历锚点、写前账本值（cash/debt/med/xi/限额）、硬算式、禁用写法、本章必须命中的正确写法；写前先照这张卡设定本章数字，写后 `qa 3.6` 再对一遍。
- **接入**：`forge_assist.py qa` 第 3.6 节自动跑并写 `chapters/第N章-*/number-audit.md`；数字错误计入“改哪几处”。每章交付前必须看过一次清单，不把自动 PASS 当免检。
- **边界**：自动规则只防回归与已知算式；相对日/事件归属（谁在哪天说过什么）仍需对 `ledger.days` 与 `continuity.timeline`。

### 第 7.7 步：追读体检与自我进化（retention.py，v3.19 起）——目标：让读者续费、熬夜追读

门禁/文风漂移/账本全绿也不等于有人追：主角整章挨问、零兑现、连续憋屈、只埋不收，读者照样划走。追读体检单独成层，写前给目标、写后出体检卡、跨章记补偿债、用真实数据调权。详见 `references/29-retention.md`。

```powershell
python -X utf8 "$S\retention.py" auto      "<项目>" 4                 # 自动信号（只作线索）
python -X utf8 "$S\retention.py" doctor    "<项目>" 4                 # 写 retention-prompt.md；有评估则出体检卡
# 按提示词填 chapters/第N章-*/retention.assessment.json（八项 0–5 + ≤30字证据 + flags + 三画像 + edits）
python -X utf8 "$S\retention.py" score     "<项目>" 4 [--strict]      # 合并 → retention.json/md + 更新 world/retention-ledger.json
python -X utf8 "$S\retention.py" feedback  "<项目>" 4 --verdict keep|rewrite [--item payoff] [--note "..."]
python -X utf8 "$S\retention.py" feedback  "<项目>" 4 --misreport --item payoff --note "误报原因"
python -X utf8 "$S\retention.py" import    "<项目>" "<番茄后台导出.csv>"   # 章节读完率/追读率/时长/收益
python -X utf8 "$S\retention.py" calibrate "<项目>" [--apply] [--rollback <备份>]  # ≥8章有评估+真实数据才调权
python -X utf8 "$S\retention.py" evolve    "<书1>" "<书2>" "<书3>" [--kb <知识库>] [--apply] [--confirm]  # ≥3本晋升/可回滚
python -X utf8 "$S\retention.py" report    "<项目>" [--out "<输出目录>"]   # 汇总总览页 retention-map.html/json/md（v1.1 起）
```

- **总览页（v3.22.2 起，retention.py v1.1）**：`report` 把逐章体检汇总成一张可点总览页，默认写 `<项目>/retention/`；接入 deep-dive 时用 `--out "<项目>/deep-dive/retention"`，使路径与 `assets/module-registry.json` 的 `retention` 条目（html `retention/retention-map.html`）一致，总入口与健康报告即可看到「读者体验·追读体检」卡片。页内含六格统计（体检章数/已冷读/平均指数/P0/补偿债/真实数据）、全章追读指数走势条（≥65 绿 / 50–64 黄 / <50 红）、逐章表（章/标题/指数/等级/来源/钩子/红黄灯/补偿债/一句话诊断）与「怎么把它变成结论」四步。**只跑 `auto` 不填 `retention.assessment.json` 时，`已冷读` 会是 0、全章 `source=auto_draft`，页面会标注「自动草稿只作线索，不可当选稿结论」——此时不要把分数当作品质判定。**

- **八项体检**（每项 0–5，默认权重可进化）：开篇留存 0.12｜主角主动性 0.16｜本章小兑现 0.18｜爽点结算质量 0.12｜压力/憋屈节奏 0.10｜旧疑回收 0.10｜章末钩子 0.14｜读懂成本 0.08。默认值：`assets/retention-defaults.json`。追读指数 = 加权百分制：**≥80 稳追｜65–79 可追｜50–64 危险｜<50 重写**。
- **写前/写后接入**：`forge_assist.py brief` 自动加「6.5 本章追读目标」（细纲章型/事件/钩子 + 上章追读分/红黄灯 + 补偿债 + KB 已晋升规则）；`qa` 自动加「5. 追读体检」并把 P0 计入“改哪几处”；`drift` 末尾附追读漂移表（不参与文风判定）；`chapter_commit` 把追读摘要写进 `commit.json`，快照/回滚含追读账本与权重档；`retention.py score` 自动刷新项目根部 `读者体验台账.md`（只放总览走势表，单章详情不进总览）与每章 `chapters/第N章-*/读者体验.md`（独立分章读者体验：八项原文证据/三画像冷读/修改/判定/补偿债）。
- **硬信号**（自动/派生）：`ZERO_PAYOFF_PASSIVE`（P0，整章被动且零兑现）、`NO_END_HOOK`（P0）、`OPENING_FLAT`（P1）、`PAYOFF_CLAMPED`（P1，爽点无补偿掐灭）、`COMPENSATION_MISSED`（P1，上章欠债本章仍≤2）、`NO_RECOVERY_STREAK`/`ZERO_PAYOFF_STREAK`/`LOW_PAYOFF_STREAK`（P1 连续信号；`LOW_PAYOFF_STREAK`=连续两章兑现≤2，爽点密度不足）/`SAME_HOOK_STREAK`、`READING_COST_HIGH`（P1）、`AUTO_LEDGER_MISMATCH`（P0，账本对不上）。语义型硬伤如 `RULE_CONTRADICTION` 由评估卡填（引≤30字原文证据），脚本不猜。
- **补偿债**：本章 `payoff≤1` → 账本记 `compensation_due=true`；下章 `brief` 强制提醒补一次明确小兑现，未补则 `COMPENSATION_MISSED`。
- **三画像冷读**：老书虫 / 番茄爽文党 / 养书党；各自给 0–10 续读分、弃读点、一句话（引原文）。**AI/脚本不能自提分**：无评估时只出 `自动草稿（未冷读）`；评估必须有原文证据。
- **自我进化**：①单书调权 `calibrate` 需≥8章评估+真实数据（追读率/读完率优先），Spearman 相关调权、写 `world/retention-profile.json` 版本+备份，可回滚，样本不足不硬调；②跨书 `evolve` 规则写成条件→动作零专名，≥3本书（新检查项≥3章次）才 ready，`--apply` 只写候选，晋升必须 `--confirm`，版本+hash+证据+`history/`备份，`--rollback-version` 可回滚；③自定义 flag 在 `evolve` 聚成 `CUSTOM-*` 新检查项候选；④防跑偏三关：证据达标+人工确认+版本可回滚。

### 第 8 步：迭代校准

- 每 1–3 章跑一次 `gate_audit.py`；漂移分高时只看拉高分数的指标，定向微调。
- 每 5–10 章回读 `writing-dna.md`、`perspective-dna.md`、`style-soul.md`，防止滑回通用 AI 腔。
- 角色每次重大变化记 `change_log` 与 `emotional_arc`；`foreshadowing-matrix.md` 中超 20 章未回收（`status=open` 且 `planted_chapter` 距今 ≥20 章）在 `status.md` 自动提醒。
- 过度矫正信号：全篇短句、角色声线趋同、句子残缺、每段都有怪动作 → 回退该批修改。
- 每卷结束或重大转折前重填 `outline/branch-simulation.md`，把未采用分支留在文件里，不污染正史。

### 第 9 步：短剧结构化流水线（可选）

章节通过门禁后：

```powershell
python -X utf8 "$S\shortdrama.py" init "<短剧目录>" --title "<剧名>" --genre "<题材>" --episode-count 12
```

按顺序填五类 JSON：`outline.json`（集梗概/钩子）→ `characters.json`（角色目标/恐惧/秘密/声线/外观）→ `art.json`（风格圣经/角色定妆/场景）→ `script.json`（场：目标/冲突/转折/台词/动作/章末钩子）→ `storyboard.json`（镜：景别/运镜/时长/画面/动作/台词/音效/seedance_prompt）。

```powershell
python -X utf8 "$S\shortdrama.py" check "<短剧目录>" --strict
python -X utf8 "$S\shortdrama.py" render "<短剧目录>"
python -X utf8 "$S\shortdrama.py" export "<短剧目录>" --format all
```

产出到 `reports/`：`quality-gate.md/json/html`（HTML5+CSS3+JS+emoji 报告）、`storyboard.md`、`export-seedance.json/md`、`export-h3.json/md`。
质量门检查：集梗概与钩子、角色字段、美术引用一致性、场景目标/冲突/转折、对白说话人登记、分镜覆盖每场、时长区间、景别合法性、Seedance 提示词；`--strict` 非 PASS 返回 2。

改编铁律：保留因果链、动机、关键选择与结尾钩子；只压缩，不改人物逻辑；每场必须推进冲突/揭示人物/埋钩子，否则删；心理必须外化。

## 质量门禁（交付前逐项确认）

- [ ] `writing-dna.md` 与 `perspective-dna.md` 已由作者/用户确认，不是模型单方面猜测。
- [ ] 长篇小说已跑 L0 `book_scan.py`；如声称做过深拆，`deep-dive/plan/selected.json`、`inputs/`、`cards/` 与 `themes/` 齐全，`aggregate --strict` 返回 0；没有读原文的卡不得编造。
- [ ] 如声称做过敌方/对手分析：`deep-dive/enemies/plan/selected.json`、`inputs/`、`cards/` 与 `enemies/iq-report.*` 齐全，`enemies aggregate --strict` 返回 0；IQ 分只称“行为智商/决策质量分（不是现实 IQ）”，每张卡有 `counter_evidence`，未把自动信号当降智结论或给角色/作者贴智商标签。
- [ ] 如声称做过番茄标签识别：`deep-dive/tags/tag-profile.{json,md,html}` 与 `tag-form-fit.md` 齐全；未把自动候选说成官方分类/平台审核结论，主分类与低置信项保留人工确认提醒，互斥标签已规避。
- [ ] 如声称做过知识领域拆解：`deep-dive/knowledge/knowledge-map.{json,md,html}`、`knowledge-gaps.md`、`knowledge-usage.md`、`knowledge-resources.md` 齐全；未把词面候选说成专业正确性结论，硬知识标注核验方式与免费参考入口，缺角色名时未编造。
- [ ] 如声称做过前 10 章开篇深拆：`deep-dive/opening/opening-map.{json,md,html}`、`opening-brief.md`、`inputs/` 齐全；人工卡与原文证据对得上（≤30字），自动钩子/回报只是线索，未把规则分当文学裁判；能说清“为什么追读、用了什么手法、风险与迁移配方”；v2.7 对白/心理专项已写入 JSON/MD/HTML 且明确标注“不计综合、只作纹理线索”。
- [ ] 如声称做过全书角色图谱：`deep-dive/characters/characters.json`、`characters-map.{md,html}`、`characters-brief.md`、`timeline.json/md`、`relationships.json`、模板/提示词齐全；S/A 深卡、B 简卡、C 名录分层正确；年龄/技能/时间线/关系均有证据可回溯；行为智商明确标注“自动线索分，不是现实 IQ”，人工卡 `iq_audit` 有 `counter_evidence`；未把自动候选/风险当最终设定或给角色贴蠢标签。
- [ ] 如声称做过写作工艺拆解：`deep-dive/craft/craft-map.{json,md,html}`、`craft-brief.md`、`craft-card.template.json`、`craft-prompt.md` 齐全；自动层明确标注“只是关键词/位置线索”；人工卡存在时已合并、`--strict` 返回 0；未把序列候选当质量分、未把金手指候选当确认设定、未把货币词频当爽点强度；报告含“学与不学 + 版权红线”；原文引用 ≤30 字且不复制大段原文。
- [ ] 如声称做过世界地图与势力资料：`deep-dive/world/world-map.{json,md,html}`、`world-brief.md`、`world-card.template.json`、`world-prompt.md` 齐全；信息不足明确标「原文未提及」/自动推断标「推测」/原文线索标「原文线索」并附章节+短引文；未编造设定；人工卡存在时已合并、`--strict` 返回 0；补充建议用于世界观与地图一致性复核。
- [ ] 如声称做过角色与世界观系统设计：`deep-dive/systems/system-map.{json,md,html}`、`system-brief.md`、`system-card.template.json`、`system-prompt.md` 齐全；武器/饰品/货币/角色阶段配置字段完整，信息不足标「原文未提及」/推断标「推测」/原文线索标「原文线索」并附章节+短引文；未编造设定；人工卡存在时已合并、`--strict` 返回 0；补充建议用于系统完整性与一致性复核。
- [ ] 如声称做过剧情结构与伏笔账本：`deep-dive/plot/plot-map.{json,md,html}`、`plot-brief.md`、`foreshadow-ledger.md`、`plot-card.template.json`、`plot-prompt.md`、`cards/` 齐全；剧情弧标注“自动切分不等于作者原卷”，伏笔回收标“候选”并注明需回原文复核，人工卡标 `manual`/人工确认；`plot query`/`plot check` 可用；`--strict` 返回 0；统一入口 `index.html` 有剧情账本卡片。
- [ ] 如声称做过七参数规格卡/300 字验货/仿写陪练：`deep-dive/spec/style-spec.{json,md,html}`、`style-spec-brief.md`、`spec/verify/verify-300.*`、`coach/coach-map.*`、`coach-brief.md` 齐全；300 字验货逐行与逐指标对照完整，结论与拟合分一致；陪练阶段稿已落 `coach/reviews/` 且非“通过”已按重写指令修改；阶段 3 自查表覆盖至少 4 个参数；专名避让表未混入普通物件；未把拟合分当文学裁判或为降分改机械。
- [ ] 如声称做过人体经脉 3D 图谱：`deep-dive/meridians/meridians-map.{html,json,md}`、`meridians-brief.md` 齐全；页面可离线打开、20 条经脉目录/总表/校验清单完整；显式写出 GB/T 12346-2021（362 穴，含印堂）与 WHO 2008（361 穴）差异；3D 坐标标为示意比例，不宣传为临床定位；含“不构成诊疗建议”与“武学为小说设定”提示；统一入口 `index.html` 有“人体经脉 3D 图谱”卡片。
- [ ] 如声称做过武功秘籍框架：`manual build --strict` 错误 0；每部秘籍有 ≥3 个连续境界且每境 7 项杀伤力/代价/突破/失败齐全；每招有破解与消耗；有风险救治、克制反制、门禁与解锁、四方认知、版本差异、剧情钩子；示例数据明确标 `原创示例`，不冒充原书设定。
- [ ] **全量交付已交账**：凡“拆解/整理/框架”类模块，`coverage_audit.py` 判定率 100%（未判定 0 条、退出码 0）；判定表 JSON 已落 `deep-dive/inputs/`；报告与 README 写明“候选 N / 出卡 M / 合并 a / 非本类 b / 噪声 c / 待补 d”，待补条目已点名并写清缺什么、排哪一批；不得以 `entity-index.json` 的次数少为由省略候选。
- [ ] 如声称报告带“学与不学 + 版权红线”：深拆目录所有 HTML/MD 含 `POLICY_SECTION_START/END` 标记（`craft-map` 自带政策段可豁免）；手动补跑 `deep_dive.py policy <deep-dive>` 返回 0。
- [ ] 拆解项目已用 `project init` 建在 `<拆解输出根>/<小说名>/`（或 `project adopt` 接管），`project.json`、根 `index.html`、`book-map/`、`deep-dive/` 齐全；`project check "<拆解项目目录>" --strict` 返回 0，无失效链接；所有产物未写入 Skill 安装目录。
- [ ] 自动汇总只标“候选画像（待确认）”；未把隐含作者结论写成作者现实人格/私生活。
- [ ] 正文没有复制/近义改写对标原文的独特句子、比喻、桥段；`originality.py` 为 LOW 或 MEDIUM 已逐条处理。
- [ ] `gate_audit.py` 已运行，`gate.md/json/html` 已保存；七道门禁中 P0/P1 已处理或说明豁免。
- [ ] `number_audit.py` / `qa` 第 3.6 节已跑：`chapters/第N章-*/number-audit.md` 自动校验 PASS，人工五问清单已看；钱、天数、序数、干支、今天/昨天无算错。
- [ ] `consistency.json` 六项全部复核；无 pending，warn/fail ≤1 项且已说明。
- [ ] `chapter_commit.py commit` 已成功；`status.md`、伏笔矩阵、情感弧线已刷新。
- [ ] 如做过追读体检：`chapters/第N章-*/retention.md/json` 已出，评估卡 `retention.assessment.json` 有原文证据与三画像；P0（整章被动零兑现/无章末钩/规则矛盾）已处理或作者明确保留；`retention-ledger.json` 已记补偿债；未把自动草稿当冷读结论，未让 AI 自提分。
- [ ] 如做过权重校准/跨书晋升：`calibrate` 有≥8章真实数据且留备份；`evolve` 晋升有≥3本证据 + `--confirm` + 版本/hash + 可回滚历史；无静默改全局。
- [ ] 没有为了降分造成过度矫正；删除未超过上限（15%/25%/35%）。
- [ ] 交付时说明：改了什么、分数前后、仍有哪些需要作者拍板。

## 边界

- 本 Skill 不训练模型，不替代作者的生命经验与审美判断；它让“仿写”更可控、更一致，但不能保证“一键写出灵魂”。
- 对标文本仅用于分析风格；用户未获授权时，不得用于复制原作表达、冒充原作者或商业洗稿。
- 若用户要求“照搬原文只改人名/逐句改写”，拒绝该部分，改为提供原创情节的仿写流程。
- 若脚本因环境不可用，可手工完成同样的检查并明确标注脚本未运行；不要编造审计分数。
- [ ] 如声称做过角色场景表现矩阵：`deep-dive/characters/performance-map.{json,md,html}`、`performance-brief.md`、`performance-card.template.json`、`performance-prompt.md`、`cards/` 齐全；`characters.json` 已回填 `scene_performance`；自动场景标“原文线索（待人工确认）”，人工卡标“人工确认”，无证据写“原文未提及”；`performance query`/`performance check` 可用；统一入口 `index.html` 有场景表现矩阵卡片。



## v3.12 新增命令（敌方与能力单元 v2）

- 敌方候选发现：`deep_dive.py enemies scan <源> --book-map <book-map.json> --out <deep-dive> --max-candidates 120`（输出 `candidates/allies/rejected/ladder-skeleton`）
- 敌方取证/聚合/查询/检查：`enemies prepare ...`、`enemies aggregate <deep-dive>`、`enemies query <deep-dive> --chapter N --actor 名`、`enemies check <deep-dive> --draft 试稿`
- 能力单元 v2：`deep_dive.py manual scan <源> --book-map <book-map.json> --out <deep-dive> --max-candidates 150`（输出 `manual-units.json / manual-capability-map.html / manual-gaps.md / cards/`）
- 能力校验/查询/检查：`manual build --from-scan <manual-units.json> --out <deep-dive>`、`manual query <deep-dive> --chapter N`、`manual check <deep-dive> --draft 试稿`
- 口径：自动分类是原文线索，必须回读 snippets 复核；缺字段写“原文未提及”；quote ≤30 字；旧 `manual-map.json` 试点保持兼容。


## v3.15 新增（全局时间线与世界历史历程）

- 新模块：`deep_dive.py timeline` → `scripts/timeline_atlas.py`；输出 `<deep-dive>/timeline/timeline-map.{json,md,html}`、`timeline-brief.md`、`cards/timeline-card.template.json`。
- 拆解层次：主线阶段（叙事顺序）→ 阶段关键节点与前后变化 → `relation_from_prev` 演进关系（换地图/能级跃迁/冲突升级/信息揭示/整合/推进）→ 世界历史年表（故事时间从早到晚，标首次揭示章与排序依据）→ `reveal_order` 揭示顺序；节点标 `narrative_mode=flashback` 区分回忆/插叙。
- 自动识别：通用规则在 `assets/timeline-taxonomy.json`（时间线索、18 类节点、阶段边界/关系、时代带、噪声过滤）；阶段切分用转折信号动态规划，不写死单书。
- 自动进化：`_forge/book-lexicon.json` 的 `timeline` 段（`extra_node_keywords / blocked_keywords / phase_ranges`）；`deep_dive.py learn record ... --module timeline --kind reject|rename|accept` 后重跑 `timeline scan` 生效；人工卡可覆盖阶段/补充节点与世界历史。
- 联动：`module-registry.json`（priority 6、dashboard 卡片、health 跟踪）、`index.html/entity-index`、`report_policy.py`（timeline 学与不学 + 版权红线）、`coach.py` 写前约束包 `write-brief.md` 增加时间线/世界历史章节与 `coach-map.html` 时间线链接，review 对试稿时代线索给 `timeline` info 提醒。
- 命令：
  `python -X utf8 scripts/deep_dive.py timeline scan "<源>" --out "<deep-dive>" [--cards <file/dir>] [--max-nodes 0] [--max-history 80] [--phases 0]`
  `python -X utf8 scripts/deep_dive.py timeline query "<deep-dive>" --chapter N | --phase ID | --q 关键词`
  `python -X utf8 scripts/deep_dive.py timeline check "<deep-dive>" --chapter N [--json] [--strict]`
- 边界：阶段边界/节点类型/世界历史排序都是自动候选，需回原文复核；原文没写精确年份时只给时代带与排序依据，不编造；不照搬原书年表事件、专名与桥段。详见 `references/27-timeline-atlas.md`。

## v3.14 新增 P0（能力效果词表 + 证据包护栏）

- 新增 `assets/effects-taxonomy.json`（6 大类 × 4 子类通用效果词表：战斗/成长/资源/信息/社会/约束；只给抽象量级，不含游戏数值）。
- 能力单元 `classify_unit` 增补 `effects_evidence`、`facets.effects`、`effects_taxonomy_version`，置信度组成新增 `effects_taxonomy`（0.12，重新归一化）；缺效果词表只降置信度，不直接判噪声。
- 新增 `scripts/evidence_pack.py`：证据按 `decision > dialogue > inner > narration > cooccurrence` 排序，预算默认 12 条/2500 字（能力卡 8 条/1400 字）；输出 `forbidden_inferences` 固定护栏。
- `manual scan` 输出 `martial-manual/evidence-pack.md` 与 Top15 `cards/*-evidence.md`；`enemies prepare` 输出 `plan/evidence-pack.md` 与 `inputs/*-evidence.md`，单候选输入内附证据包与禁止推断。
- 验证基准：《葬神刀》能力金标 22/22 保持；项目 `project check --strict` 孤儿页 0/失效链接 0。


## v3.16 新增（人情味拆解与自动进化）

- 一键入口：`python -X utf8 scripts/human_texture_full.py "<小说txt>" "<项目目录>"`
- 子命令：`deep_dive.py human-texture scan/query/promote`；`human_texture.py scan/query/promote/rollback`
- 三层：L0 `assets/human-texture-taxonomy.json`（零专名，5手法/4场景/3反例/终审三问/25格schema）；L1 题材包（称谓/时间词/场景词）；L2 `_forge/book-profile.json` + `book-lexicon.json` + `feedback.jsonl`
- 自识别：题材/称谓识别 → 逐句归类 → 本书反例发现 → 去噪分级（动作/留白须带情绪触发、战斗句降权）→ 5手法×5场景采样，无高置信标缺口
- 自动进化：新手法/新场景/新反例/新称谓/新时间词达阈值自动写 L2；反馈 `learn record --module human_texture` 重跑即生效；确认率 Beta 平滑调权；跨书≥2本生成 L1 提议、≥3本生成 L0 提议；`promote --apply --confirm-l1/--confirm-global` 显式晋升；`rules.json` + `run-manifest.json` 版本化可回滚
- 集成：module-registry / entity_index / health_report / report_policy / coach（写前约束包 + review 反例提醒）/ preflight / GitHub Actions

## 版本与更新检查（v3.16.1）

- 本地自检：`python -X utf8 scripts/preflight_check.py`（离线；加 `--check-update` 会顺带联网比对一次版本）
- 查版本：`python -X utf8 scripts/check_update.py`；`--json` 给自动化、`--quiet` 只在有新版本时 exit 1、`--force` 忽略 24 小时缓存
- 口径：这是全仓库唯一的联网脚本，只请求 `GET /repos/<owner>/<repo>/releases/latest` 读公开版本号；不上传原文、拆解产物或任何本地文本。退出码 0 已最新 / 1 有新版本 / 2 检查失败（离线、限流、404）
- 更新方式：git 安装 `git -C "<skill 目录>" pull`；zip 安装下载对应 Release 包覆盖本目录；更新后重跑 `preflight_check.py` 确认版本一致
- 触发语：用户问“这个 skill 有没有新版本 / 是不是旧版 / 怎么更新”时，先跑 `check_update.py --json`，再按结果给更新命令

## 实测踩坑（写作项目首跑 1–3 章，2026-12-30 补充）

- `style_forge.py check-state` 报「known_by 引用了不存在的角色 id」：`world/continuity.json` 里 `facts[].known_by` **只能填 `roles/roles.json` 里的角色 id**（如 hero/brother/villain/mother），不能填称呼或大名。新角色（如贺监/三叔公/阿贵/钱伙计）出场先建角色卡再引用；报错信息已补修正提示。
- 伏笔回收字段名是 `payoff_chapter`（不是 `paid_chapter`）；`status` 只能取 `open / paid_off / dropped / open_planned`。改完跑 `chapter_commit.py status <项目>` 重刷伏笔矩阵。
- `world/terminology.json` 两个坑：`forbidden` 不能是某条 term 名的子串（如 `小江` 是 `彭小江` 的子串 → gate A 误报）；`variants` 非空会让 gate A 降成 WARN。称呼约定改写进 `notes`。
- 正文指标别靠眼估：先 `import style_spec` 用 `compute_metrics` 算句长均值/短句/长句/对白/tag/问号，对齐 `style-spec.json` 的 tolerance 区间再跑 `gate_audit --strict`。
- 每章流程固定：`forge_assist.py brief` → 正文 → `forge_assist.py qa`（内含 gate_audit + originality + ledger reconcile + economy_check + number_audit + check-state + 追读）→ 人工改完剩项（含看 `number-audit.md` 五问清单）→ `forge_assist.py prefill` 预填六项一致性 note → 判 pass/warn/fail → `chapter_commit` → `search_index.py index` → `forge_assist.py drift`（每 1–3 章看一次）→ `chapter_commit.py status`。
- `forge_assist.py qa` 的原创性源文件不读 `project.json`，而是 `direction_source → 立项/style-learn.json → source_dir → style/style-profile.json → source.files`；`drift` 的 spec 走同一条链。找不到 `style-learn.json/source_dir` 时用 `--spec` 指定。
- `forge_assist.py drift` 超 `target` 但还在 `genre_range` 里只标 `△公差外`（提示级，不算真漂移）；`✗` 才是连题材合理区间都出了。别把 △ 当硬伤乱改。
- `forge_assist.py prefill` 只填 `consistency.json` 里仍 pending 的 note 并保留 pending 状态（不代判）；已在 pass 的项不会被覆盖（除非 `--force`）。
- `forge_assist.py branch` 生成的卷表是全五卷对照，不自动猜“当前第几卷”（volumes.json 没章节区间）；用 `continuity.json.chapter_summaries` 对一下再选。
- 写作侧设定包（总纲/地图/势力/体系/敌方/细纲/开篇/表现矩阵/身份/时间线）是拆解侧 24 模块的镜像，唯一清单在 `novel-direction-forge/assets/writing-bible-manifest.json`，校验脚本 `novel-direction-forge/scripts/settings_check.py <写作项目> --stage P0|P1|all`。**规划写作侧设定前先跑它做差集，不凭记忆列**；触发点只有 4 个（立项后/开新卷前/拆解模块升级/卷末体检），不是每章固定动作；每章由 `forge_assist brief` 把本章 beat/场景/对手/表现提示带进写前包。
- `roles[].address` 写清称呼/大名与允许用大名的场合，与 `project.json.rules.name_rules` 对齐。
- **追读体检（v3.19 首跑《我不是杂役》1–4章）**：`retention.py auto` 的自动草稿分只作线索（关键词会误命中“没/只/还”），结论必须填 `retention.assessment.json`；`score` 要按章顺序跑，连续信号（补偿债/连续只埋不收/同型钩子）依赖 `world/retention-ledger.json` 里前一章记录；`qa` 在 `retention.md` 未填评估时会提示先跑 `doctor`，此时只有自动草稿、不要当结论；`RULE_CONTRADICTION` 这种语义冲突脚本测不出，要由评估人引原文证据填 `flags`；`evolve` 单书只产候选（书数<3 不会晋升），`--apply` 写候选但晋升必须 `--confirm`，`--rollback-version 0` 回滚；`calibrate` 不足8章只提示不调权。

## v3.20 新增（物价与记账 P0）

- 写作侧经济层三文件：`world/prices.json`（schema v2，价格基准）+ `world/economy-journal.jsonl`（append-only 流水）+ `world/economy-balances.json`（由流水自动重算余额/负债）。
- 校验：`python -X utf8 scripts/economy_check.py check <项目> [--chapter N] [--strict]`；`brief <项目> --chapter N`；`balances <项目> --write`。
- 规则：余额守恒、`qty × unit_price = amount`、成交不得用 `status=待定` 的价格、单价不得偏离已定价格表/超出区间、与 `world/ledger.json` 变量（cash/debt_last_month/debt_this_month/debt_total）对账；正文金额与现金口径不一致报 WARN。
- 写入流程：`forge_assist.py brief` 自动带「1.6 物价与账本」；`chapter_commit.py commit` 提交前预检经济层（有 ERROR 且未 `--force` 中止），patch 可带 `"economy_transactions": [...]` 追加流水并重算余额；快照/回滚包含 prices/journal/balances；`forge_assist.py qa` 输出「3.5 物价与记账」。
- 首跑《我不是杂役》1–4章：流水 3 条（工钱+100 / 还旧账-100 / 本月添药钱+20），余额 cash=0、debt_last_month=20、debt_this_month=20、debt_total=40；检出 1 条 WARN：第2章正文「手里就二十」≈20文与流水现金 0 文不一致（待作者定是改文还是补流水）。
- 价格表补登记「回春堂抓药定钱 80 文」；`status=待定` 的供奉/香火/丁银在写正文前必须先补价，否则成交流水会被阻断。

## v3.20.1 新增（数字与时间核对 + 经济汇总修复）

- 新增 `scripts/number_audit.py`：每章写完必跑；`world/numeric-facts.json` 管 `equations`（月钱/欠款链/门槛/余款算式）、`forbidden`（已知翻车写法）、`guards`（正确写法防回归）；自动抓“X年…今年Y…整整N年”干支年差；产出 `chapters/第N章-*/number-audit.md`（自动校验 + 五问核对法 + 本章数字/时间/序数清单）。
- `forge_assist.py qa` 新增「3.6 数字与时间核对」，数字错误进“改哪几处”；SKILL 每章固定流程/验收清单同步加入。
- 修复 `economy_check.py balances` 的 `summary` 把派生负债 `debt_total` 重复计入：汇总改为只算基础账户（《我不是杂役》负债 40→20、净资产 -40→-20）。
- 首轮前5章审计回修：《我不是杂役》第1章“两个字→三个字”、`上个月今日该结→今天该结`；第2章 `四月初七→五月初七到初十`、补明二十文来源；第3章 `念到第九个→第十一个`、`整整十一年→整整十年，正好满期`；辛卯→庚寅全书同步（2010→2020 整十年）；第5章 `昨天还一百→初十还了一百`，出工口径改为“头十天已领100 + 剩下二十天200被扣”，木牌只认初一到初十十道痕。
- 文档：`references/31-number-audit.md`；`references/30-economy.md` 同步汇总口径。

## v3.21 新增（拆解侧物价与交易 P1）

- 新增 `scripts/economy_atlas.py`：`deep_dive.py economy scan <源> --out <deep-dive>` 自动抽取货币单位、价格/工价、收入、交易候选、债务赊账与购买力；输出 `economy/economy-map.json`、`economy-map.md`、`economy.html`、`economy-brief.md`、`economy/prices.json`、`economy/transactions.jsonl` 与人工卡模板；`query` 按章/关键词/单位查询。
- 词表 `assets/economy-taxonomy.json` 零专名；未知货币单位（数字+币/晶/石，跨≥2章≥3次且有交易语境）自动写入本书 `economy/taxonomy-local.json`；人工卡 `economy/cards/*.json` 同名同单位覆盖自动条目。
- 歧义过滤：块/两/钱/文按后文与语境判断；面/房/车/丹/散等做短语排除；未抽出具名事项的金额只进 `misc_amounts`，不污染价格表。
- 接入：`module-registry.json` 注册 `economy`（优先级10，总入口/健康自动跟踪）；`report_policy.py` 加入“物价与交易”学与不学/版权红线；`entity_index.py` 以 `price_item` 并入统一索引；`coach.py` write-brief 增加「7.5 物价与交易（economy）」；`preflight_check.py` 必检/核心 CLI 加入 `economy_atlas.py`。
- 文档：`references/32-economy-atlas.md`；自动抽取为候选，成交/欠账状态需人工卡或回原文核对。

## v3.22 新增（打斗场景描写拆解 combat）

- 新增 `scripts/combat_atlas.py` + `scripts/combat_report.py`：`deep_dive.py combat scan <源> --out <deep-dive>` 自动识别打斗场景并拆解类型、节奏拍点、动作链、胜负代价、文笔节奏与反例；输出 `combat/combat-map.json`、`combat-map.md`、`combat.html`、`combat-brief.md`、`scenes.jsonl`、`combat-local.json`、`proposals.json` 与 `cards/combat-card.template.json`；`query` 按章/类型/反例/关键词查询；`promote --confirm` 人工晋升跨书提议。
- 通用词表 `assets/combat-taxonomy.json` 零专名（动作/受击/兵器/空间/身体/速度/拟声/结果/场景类型/拍点/反例/非打斗语境过滤）；单书新动作词/拟声词自动写入本书 `combat-local.json`；跨 ≥3 本书复现才在 `proposals.json` 生成提议，人工确认后才写入 `assets/combat-learned.json`（带 version）。
- 人工卡 `combat/cards/*.json` 支持覆盖类型/参战人/地点/结果、`force` 强制新增、`exclude` 排除误报；反馈用 `evolve.py record --module combat`，扫描时统计 confirm_rate 并标记 `needs_review` / `trusted`。
- 接入：`module-registry.json` 注册 `combat`（优先级 17，dashboard/health 自动跟踪）；`entity_index.py` 新增 `combat_scene`；`report_policy.py` 加“打斗场景描写”学与不学/版权红线；`coach.py` write-brief 新增「7.6 打斗场景（combat）」；`preflight_check.py` 必检/核心 CLI 加入 combat 脚本与词表。
- 文档：`references/33-combat-atlas.md`；自动识别与反例提示需人工复核，误报用人工卡或反馈处理。

## v3.22.1 优化（combat 医疗/专业语境与短冲突识别）

- 词表 `assets/combat-taxonomy.json` 升至 `1.1`：新增 `combat_context_cues`（真实冲突线索）与 `non_action_cues`（否定/悔恨/假设等非实际动作线索）；`non_fight_context` 不再只看是否出现“银针/针灸”，而是与冲突线索对账：**专业/医疗语境 + 无冲突线索 ⇒ 排除**，有真实冲突线索（保镖/偷袭/缩了回来/失去战斗力等）仍识别为打斗。
- 补充通用兵器/动作/身体/空间/结果词：银针、金针、毫针、针灸针、飞针、手术刀；甩出/射出/扎在/扇在等；脸上/脸颊/手臂等；诊室/包间/走廊等室内空间；打懵/眼冒金星/倒吸一口凉气/失去战斗力等结果。新增场景类型 `subdue`「短冲突/一击制敌」。
- 场景切分新增“短冲突”规则：单段候选自身同时具备 ≥2 动作词 + ≥1 受击/结果词 + 身体落点或强结果词（`micro_strong_cues`），即可成短场景（用于巴掌、针具制敌、一击放倒）；要求证据落在候选段自身而非仅靠吸收的前后文，避免“骨折说明+拍后脑勺”这类误报。
- 新增 `micro_strong_cues`；`_extract_actions` 跳过否定/悔恨等非实际动作分句；局部拟声字集加入“嘶”。
- 验收：医术/都市样本《医术好就是可以为所欲为》685 章由基线 3 个医疗误报 → 9 个真实短冲突（银针制敌 4、巴掌 5）；回归《乡村神医》91 场、《葬神刀》568 场；`preflight_check.py` 通过。

## v3.22.2 规范（README 版本亮点降序门禁）

- `README.md` 顶部「版本亮点」区统一按 SemVer **严格降序**排列：最新版本置顶，新版本插入顶部，禁止追加到底部；同一版本不得重复；版本号写完整三段 `vX.Y.Z`（历史 `vX.Y` 视同 `vX.Y.0`）。
- `preflight_check.py` 新增 `check_readme_version_highlights()`：检查首条版本等于 `VERSION`、全列表严格降序、无重复；违规直接退出码 1，挡住发版。
- 同步规则到 `docs/GITHUB_STANDARD.md`（§6 发版必须同步项与 Release 正文降序）与 `docs/RELEASE_CHECKLIST.md`（§2 版本与文档、§3 自动检查）。

## 实测踩坑（v3.24.0 后追补：拆解项目交付前审核）

- **健康缺项自愈**：`health_report.py` 只给“建议重跑顺序”。`scripts/health_heal.py <项目> --smart [--dry-run]`：可自动模块走 `pipeline.py run --only`；`author_profile` 有卡自动 aggregate / 无卡自动草稿；`verify_300` 自动原创试稿跑 `spec verify`；`coach` 自动脚手架；拆解项目的 `retention` 判 `不适用`；**`martial_manual` / `enemy_system` 由 `auto_prepare.py`（Phase B）自动准备候选/模板/证据包/草稿，绝不伪造正式卡**；有未解决缺失项时退出码 1。自动草稿记“自动草稿”不算已生成，写入前快照到 `_ops/heal-backups/`（`.bak` 后缀），产物 `_ops/heal-state.json` / `heal-plan.md`，详见 `references/36-health-smart-heal.md`。
- **enemy_system 提示命令修正**：`module-registry.json` 原写 `deep_dive.py enemies system --out`，`enemies` 子命令只有 scan/prepare/aggregate/iq/query/check，已改为 `enemies prepare → 手写 cards/system → enemies aggregate --strict`。
- **拆解项目跑前 10 章追读体检**：在 `<项目>/chapters/第N章-标题/` 放拆出的 `正文.md` + 手填 `retention.assessment.json`（`items` 8 项 `score/evidence`、`personas[{id,name,continue_score,drop_point,comment}]`、`edits[{at,do}]`、`flags[{code,severity,note}]`、`hook_type`、`summary`），逐章 `retention.py score <项目> N`，再 `retention.py report <项目> --out <deep-dive>/retention`。
- **ops_audit 口径**：缺失模块会记 `OUTPUT_MISSING` 错误（`audit` 仍 exit 0），写审核报告时如实列“错误 N”，不要写“0 错”。
- **孤儿页**：`retention-map.html`、`spec/verify/verify-300.html` 不会被流水线自动挂链，需手补到 `deep-dive/index.html`；新建的 `审核报告.html` 同理。
- **人情味自动层噪声**：`借物传情` 易被“放下茶杯/端起茶”类句式淹没，且 L1 题材易落 `default`；需人工卡 `human-texture/cards/*.json`（模板 `human-texture-card.template.json`）+ 题材词表后再 `human-texture scan --cards` 合并。
