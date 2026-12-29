---
name: novel-style-forge
description: >-
  文风锻造 v3.16.1：拆解对标小说文风并受控仿写（新增敌方/能力单元 v2 发现—归类—路由—取证—复核框架）。按小说名创建统一拆解项目文件夹（book-map/deep-dive 全放其下，自动导航、无失效链接）。支持全书测绘（L0）、分层抽样深拆与前N章开篇、全书角色图谱、角色场景表现矩阵（情绪×对象×情境的语气/表情/行为/OOC，写前查询/写后检查）、剧情结构与伏笔账本、全局时间线与世界历史历程（主线阶段/关键节点/演进关系/世界历史年表+揭示顺序，自识别+反馈进化）、写作工艺与题材阈值、世界地图/势力/方位交互图、角色与世界观系统（武器/饰品/货币/阶段配置）、武学体系、百艺体系（四艺+20类总纲、接口与自洽审计）、人体经脉医武双轨3D交互图谱（20经/362经穴口径/要穴/脏腑/场景回放/口径切换/写作导出）、种族·阶层·人生阶段·服化道图谱（四维种族/组织阶梯/12节点人物阶段/三色信物与阶段服装/一致性审计）、武功秘籍内容框架（境界—杀伤力—代价、招式—破解—消耗、门禁/传承/版本/钩子校验）、统一实体索引与项目总入口、全书专题取证（L2）、敌方系统与行为智商审计、番茄标签画像、知识领域拆解；新增七参数文风规格卡、300字逐行验货、全报告固定“学与不学+版权红线”、仿写陪练三阶段（同题仿写→异题移植→参数自查，不过打回重写）。用多文档写作DNA蒸馏底色，管理长篇角色状态、伏笔、情感弧线与章节提交/回滚，做七道去AI味门禁、六项一致性门禁和原创性审计，支持短剧流水线；v3.14 去硬编码、统一章节解析与模块注册表，新增单书画像 `profile`、分层配置、日期化平台快照与反馈进化 `learn`（record/rank/propose/promote/rollback/eval）；v3.15 新增 `timeline` 全局时间线（阶段/节点/演进关系/世界历史年表，接入健康总览、索引、报告政策与仿写陪练写前约束包）；v3.16 新增 `human_texture` 人情味拆解（L0通用5手法/4场景/3反例/25格schema+L1题材包+L2单书自动添加，支持新手法/新场景/新反例/新称谓/新时间词自动发现、确认率调权、跨书L1/L0晋升提议与版本回滚）。
  当用户要求“拆文风/学某个作者的文风/仿写小说/续写/文风迁移/避免AI腔/角色不OOC/伏笔不丢/长篇一致性/把小说改成短剧剧本/识别小说番茄标签或生成开书标签/拆解知识领域/分析前10章为什么吸引人/拆解全书角色与声线/拆写作工艺与爽点金手指/拆角色不同情绪与对象下的语气表情行为/梳理剧情弧与伏笔账本/梳理全局时间线与世界历史年表（阶段、节点、演进关系、按故事时间排序+揭示顺序）/整理世界地图与势力/整理武器库饰品货币与角色阶段装备/判断某系统是否尚未设计/拆解武学体系与秘籍传承/拆解百艺体系（丹道/阵法/医术/符文/炼器/机关/傀儡/御兽/毒术/蛊术/卜算/堪舆/文道等）/梳理人物种族·宗门弟子阶梯·人生阶段·服化道服装阶段（含三色信物与防穿帮）/梳理人体经脉与穴位或做医武双轨3D图谱/设计武功秘籍内容框架与境界杀伤力/生成七参数文风规格卡并按300字逐行验货/做仿写陪练并按参数打回重写”或提供对标文本要求写出“像原作但情节原创”的章节时使用。
  用户强调“每次拆解必须全量完成/不许抽样只挑几条/候选取齐”时也必须使用：按“全量交付铁律”先扫全书候选、逐条定性进判定表，跑 `scripts/coverage_audit.py` 到判定率 100% 再交付。
  用户询问“这个 skill 有没有新版本 / 是不是旧版 / 怎么更新 / 怎么自检”时，也使用：先跑 `python -X utf8 scripts/check_update.py --json` 比对本地 VERSION 与 GitHub 最新 Release，再给更新命令（离线环境退回本地 `preflight_check.py`）。
  不适用于：论文、公文、营销文案等非虚构写作；不适用于直接复制、洗稿或冒充原作者。
---

# 文风锻造（novel-style-forge v3.16.1）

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
│   ├── search_index.py         # SQLite 本地检索（正文/角色/事实/伏笔/摘要/DNA）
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
└── 25-coach-integration-and-health.md # v3.11 陪练跨模块闭环、模板字段汇聚、孤儿页检测、健康总览与双版本口径
```

按需读取：拆文/DNA 读 `02`（长篇小说三层漏斗看第 10 节）；建角色读 `03`；长篇/伏笔/提交读 `04`；审计/改稿读 `05`；提示词读 `06`；题材画像读 `07`；拆敌方/对手与 IQ 审计读 `08`；番茄标签自动识别/表单收敛读 `09`；知识领域/学科拆解与补课清单读 `10`；被问“前10章为什么吸引人/怎么仿开篇”读 `11`；拆全书所有角色/角色年龄/时间线/技能/智商/关系/声线/风险读 `12`；拆写作工艺（爽点循环/金手指/仇恨供应链/货币轮转/施工蓝图）读 `13`；整理世界地图/势力资料/地域边界/驻地秘境读 `14`；整理武器库/饰品系统/货币系统/角色年龄成长阶段装备配置/判断某系统是否尚未设计读 `15`；拆武学体系/门派武功/秘籍/传承/克制/修炼代价读 `16`；拆百艺体系/24类总纲/丹道阵法医术符文/接口与自洽审计读 `23`；拆角色在不同情绪/对话对象/情境下的语气、表情、行为差异与写前查询/写后检查读 `17`；拆全书剧情弧/关键转折/章节事件/伏笔埋设与回收账本、做写前剧情检查读 `18`；七参数规格卡/300 字验货/报告政策/仿写陪练/题材阈值读 `19`；按书名建统一项目文件夹/根入口/导航保护与自检读 `20`；拆人体经脉/穴位/医武双轨 3D 图谱/场景回放/口径切换/数据来源与准确性边界读 `21`；拆武功秘籍内容框架/境界—杀伤力—代价/招式破解/门禁版本读 `22`；拆种族/组织弟子阶梯/人生阶段/服化道与角色服装阶段/一致性审计读 `24`；被问“和 GitHub 项目什么关系”读 `01`。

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
python -X utf8 "$S\gate_audit.py" --help
python -X utf8 "$S\originality.py" --help
python -X utf8 "$S\chapter_commit.py" --help
python -X utf8 "$S\search_index.py" --help
python -X utf8 "$S\shortdrama.py" --help
```

所有命令都要能独立运行；不要依赖当前工作目录。退出码统一：`0` 成功；`1` 参数/文件/JSON 错误；`2` 开启 `--strict` 或门禁检查发现必须处理的问题。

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
- [ ] `consistency.json` 六项全部复核；无 pending，warn/fail ≤1 项且已说明。
- [ ] `chapter_commit.py commit` 已成功；`status.md`、伏笔矩阵、情感弧线已刷新。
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