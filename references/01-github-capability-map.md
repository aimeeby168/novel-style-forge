# 01 · GitHub 能力对比与本 Skill 的整合逻辑

> 目的：说明 `novel-style-forge` 吸收了哪些公开项目的能力族、哪些短板没有照搬、以及为什么这样组合。
> 说明：开源项目功能会迭代，以下按“能力族”记录，不绑定某个版本；仓库地址仅作溯源，安装或商用前请自行核对最新 LICENSE 与功能。

## 1. 能力族对比

| 能力族 | 代表项目 / 形态 | 强项 | 常见短板 | 本 Skill 吸收了什么 |
|---|---|---|---|---|
| 工程化长篇写作 | `zenstory-ai/oh-story`、InkOS、`voocel/ainovel-cli`、webnovel-writer 类 | 本地文件记忆、卷纲/细纲、伏笔追踪、章节提交、断点恢复、多 Agent 审稿 | 文风拆解偏表层；角色情感容易停留在标签；不同项目之间格式不互通 | 本地文件即数据库、章节门禁、伏笔/状态台账、写前 brief、写后提交 |
| 去 AI 腔 / 人类化 | `blader/humanizer`、`webnovel-deai-polish`、story-deslop / 去模板腔规则集 | 识别情绪说明书、表情套路、排比、AI 高频词；可量化、可定位 | 只改措辞，改不了人物动机；容易过度矫正，把文字改得机械 | 词表扫描 + 密度阈值 + “只改表达不改剧情”红线 + 人工语义复核 |
| 中文网文主路由 / 语料检索 | Chinese-WebNovel-Skill 类 | 题材判断、黄金三章、章末钩子、拆书检索、模块化下沉 | 更偏“写得好卖”，不等于复刻某位作者的底色 | 写前 brief、章末钩子、拆书沉淀为规则、按需加载 |
| 角色记忆与一致性 | CharacterGPT、firstory 类 MCP、长篇角色记忆项目 | persona 持久化、事件记忆、对话人设校验 | 多数只管人设，不管文风、节奏、伏笔与下游改编 | 角色经验—信念—防御—选择状态机；知情/怀疑/误信分离；OOC 分级 |
| 文风迁移 / 风格分析 | 风格迁移脚本、文本统计工具、风格指纹类工具 | 句长、词频、句式、相似度等表层特征提取快 | 长篇必漂移；容易隐性抄袭；抓不住作者的价值判断与留白分寸 | 表层统计 + 漂移分；人工补 `style-soul.md`；正/反样本约束 |
| 通用叙事 Agent | 多 Agent 故事生成器、自动网文流水线 | 自动推进、长循环、批量产出 | AI 味重、人设漂移、因果廉价、审美不可控 | 只吸收“分阶段校验 + 检查点”的工程思路，不追求无人值守 |

### 1.1 代表项目定性矩阵

> 按公开资料与能力族归纳，仅用于选型与整合说明，不代表任何仓库的完整功能清单；具体以各仓库当前版本为准。

| 项目 / 能力族 | 文件化长期记忆 | 拆文 / 文风规则 | 角色状态与声线 | 伏笔 / 连续性 | 去 AI 味 | 多 Agent / 分阶段 | 断点恢复 | 短剧适配 |
|---|---|---|---|---|---|---|---|---|
| `zenstory-ai/oh-story` | 有 | 有（拆文 + 题材包） | 有（角色追踪，偏基础） | 有 | 有（套路扫描） | 有 | 部分 | 未见公开说明 |
| InkOS 类故事 Agent | 有 | 部分（文风指纹/审计） | 有 | 有（多维审计） | 有 | 有 | 有 | 有（剧本方向） |
| `voocel/ainovel-cli` | 有 | 部分（审美评审） | 有 | 有 | 部分 | 有（三角色） | 有（步骤级） | 未见公开说明 |
| Chinese-WebNovel-Skill 类 | 部分 | 有（范本检索 + 拆书） | 部分 | 部分 | 有 | 无（主路由模块） | 未见公开说明 | 未见公开说明 |
| `blader/humanizer` 类 | 无 | 无 | 无 | 无 | 有（规则改写） | 无 | 无 | 无 |
| `webnovel-deai-polish`（本机已有） | 无 | 风格指纹对比 | 部分（台词区分度） | 无 | 有（12 维 + 题材档） | 无 | 无 | 无 |
| CharacterGPT / firstory 类角色记忆 | 有 | 无 | 有（人设/对话校验） | 部分（事件记忆） | 无 | 部分 | 无 | 无 |
| **novel-style-forge（本 Skill）** | 有（项目文件） | 有（表层统计 + 人工底色 + 正反样本） | 有（经验—信念—防御状态机） | 有（伏笔/物品/事实三层信息） | 有（脚本扫描 + 语义复核 + 人工） | 阶段门禁（非自动多 Agent） | 靠文件与 brief（非事务级） | 有（可复制格式模板） |

**组合取舍**：保留 oh-story/InkOS/ainovel-cli 的“文件化记忆 + 门禁 + 连续性”，吸收 humanizer/webnovel-deai-polish 的“可量化去 AI 味”，吸收 Chinese-WebNovel-Skill 的“写前 brief 与章末钩子”，再补上它们共同薄弱的三块：**人工底色 `style-soul.md`、角色经验状态机、三段式跨工作流输出（小说→审计→短剧格式）**。

## 2. 各项目的共同短板（本 Skill 重点补的）

1. **只拆表层，不拆底色**：统计能算出句长和词频，算不出作者对苦难、背叛、遗憾的态度，也算不出哪些情绪绝不说破。
2. **角色只有标签，没有经验**：写“高冷/温柔”不等于写出“被背叛过所以先推开人”的行为逻辑。
3. **仿写与长篇一致性不可兼得**：短段仿写像，写长了就漂；或者人设稳了，文风变成通用 AI 腔。
4. **只服务小说，不衔接下游**：写完不能直接转成短剧剧本、分镜提示词和角色视觉锚点。
5. **缺少“禁止方向”**：只告诉模型“要学什么”，不告诉它“原作绝不会怎么写”，模型就会滑回训练分布里的套路。

## 3. 本 Skill 的六个模块与来源映射

| 模块 | 吸收来源 | 本 Skill 的新增/改造 | 落点文件 |
|---|---|---|---|
| 1. 双层文风拆解与仿写 | 风格统计工具、oh-story 拆文、Chinese-WebNovel-Skill 的范本拆解 | 自动表层统计 + 人工底色文件 + 正/反样本 + 三档仿写纯度 | `style-profile.json`、`style-guide.md`、`style-soul.md` |
| 2. 角色经验状态机 | 角色记忆项目、oh-story 角色追踪 | 强制写信念/创伤/防御/执念/私人锚点；区分 knows / suspects / misbelieves；OOC 分级 | `roles/roles.json` |
| 3. 叙事连续性与因果链 | oh-story 伏笔/双时间线、ainovel-cli 章节提交 | 作者真相 vs 读者已知 vs 角色已知；伏笔状态机；因果链五问 | `world/continuity.json` |
| 4. 三级去 AI 味校验 | humanizer、webnovel-deai-polish、story-deslop | 脚本扫描（词表+密度+漂移）+ 模型语义复核 + 人工终审；禁止过度矫正 | `scripts/style_forge.py audit`、`references/05-*` |
| 5. 拆文技法卡 | 拆书工具、题材包、网文教程 | 从“分析报告”转成“可执行规则”和“禁止清单”，不只收藏金句 | `style-guide.md`、`samples-*.md` |
| 6. 跨工作流输出 | 多数开源项目缺失 | 章节通过审计后可导出短剧场景表/台词/分镜提示词 | `adapters/shortdrama/shortdrama-format.md` |

## 4. 为什么不是“一键注入灵魂”

- 开源工具能做的是：把已有文本里的**可统计模式**提取出来，把写作流程里的**一致性和套路问题**拦住。
- 工具做不到的是：替作者决定“这个人物在这种处境下会不会低头”“这一刀该不该写出来”“哪些话必须留白”。这些判断来自作者的经验与审美，只能由人写进 `style-soul.md` 并终审。
- 因此本 Skill 的目标不是“替代作者”，而是把作者从重复劳动里解放出来：**人定底色和取舍，机器守规则和一致性，人做最后一遍删改。**

## 5. 参考入口

- oh-story：`https://github.com/zenstory-ai/oh-story`
- humanizer：`https://github.com/blader/humanizer`
- ainovel-cli：`https://github.com/voocel/ainovel-cli`
- Chinese-WebNovel-Skill 社区收录页：`https://skillsllm.com/skill/chinese-webnovel-skill`
- 本地已有 `webnovel-deai-polish` Skill：可作为终稿 12 维去 AI 味复检工具，与本 Skill 不冲突；本 Skill 侧重文风仿写、角色状态机、连续性。

> 本 Skill 不复制上述项目的代码或提示词原文；只整合公开的方法论与工作流，脚本与模板均为本项目独立实现。

## 6. v2 增补：第二轮 GitHub Skill 调研吸收了哪些能力

> 以下按 2026-12 第二轮检索到的公开 Skill/项目归纳；功能会随仓库迭代，引用只作方法论溯源，不代表逐行照搬。

| 来源 Skill / 项目 | 强项 | v2 吸收到哪个模块 |
|---|---|---|
| `zenstory-ai/oh-story`（story-deslop 系列） | 14 个子 Skill、文件即记忆、双时间线、分层去 AI 味、七道门禁、删除上限、备份/白名单、微动作与长段检测 | `gate_audit.py` 的 A–G 门禁、删除上限 15/25/35%、`--backup`、白名单、微动作复读/长段/章末升华检测 |
| awesome-novel-skill 类 | 8 Agent 分工、24 题材画像、三层记忆、file-handshake、reader 评审、lore-keeping | `genre-profiles.json` 12 套画像、`references/07-genre-profiles.md`、状态文件作为跨步骤握手（v2 的 `status.md`） |
| webnovel-writer / novel-master / zh30-novelist / novel-writer / ReNovel-AI / dramatica-flow 类 | `CHAPTER_COMMIT`、RAG 本地检索、跨卷伏笔矩阵、称谓术语治理、检查点回滚、status.md、独创性审计、情感弧线 | `chapter_commit.py`（commit/rollback/status/矩阵/备份恢复）、`search_index.py`（SQLite 中文二元组检索）、`world/terminology.json`、`roles.emotional_arc`、`originality.py` |
| Chinese-WebNovel-Skill / story-prose-craft / novel-harness 类 | 六项一致性、九条正文规则、L1–L4 分层加载、最小改写 | `gate_audit.py` 六项一致性读取 `consistency.json`；SKILL 写前加载顺序；最小改写与不删整段原则 |
| writing-dna-skill 类 | 多文档蒸馏：语言/结构/视角/视觉 DNA 分开写，避免一份大杂烩 | `writing_dna.py distill` + `style/writing-dna.md`、`language-dna.md`、`structure-dna.md`、`perspective-dna.md`、`visual-dna.md` |
| shuohao-skills / awesome-short-drama-skills / Seedance2-Storyboard-Generator 类 | 短剧五段式、质量门、结构化 JSON、分镜与视频提示词导出 | `shortdrama.py` + `assets/shortdrama-template/` 五类 JSON + quality-gate 报告 + `export-seedance` / `export-h3` |
| InkOS 类 | 多维度审计、文风指纹、分支推演、上下文分层 | `outline/branch-simulation.md` 分支推演模板；`style-profile.json` 与门禁分项继续作为“指纹+审计” |
| 本地 `webnovel-deai-polish` / `novel-gag-miner` | 12 类 AI 味痕迹、题材风味档；中文小说工具链约定 | 仅作为终稿复检/工具链参考，不放进本 Skill 依赖；冲突时以人工底色为准 |

### 6.1 v2 组合后的差异点

- **不是“再包一层脚本”**：把“拆文 → DNA → 写前检索/分支 → 写作 → 门禁 → 一致性 → 原创性 → 提交/回滚 → 短剧”做成闭环，任一环节都有文件落点。
- **脚本只读/只提示**：不自动改写正文；`gate_audit` 的 `--fix-punct-out` 也只输出标点规范化副本，不覆盖原稿。
- **失败可回溯**：提交前自动快照 `roles/continuity/terminology`，`rollback` 可恢复；`backup/restore` 可对任意文件做时间戳备份。
- **可迁移但不可洗稿**：`originality.py` 对对标源做字符级连续重合检测，长重合 12 字为红线；结构学得像不等于句子能搬。