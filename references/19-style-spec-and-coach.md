# 19 · 七参数文风规格卡、300 字验货与仿写陪练（v3.5）

本手册覆盖 v3.5 新增的四件事：**七参数规格卡**、**300 字逐行验货**、**全报告统一“学与不学 + 版权红线”**、**仿写陪练三阶段**，以及配套的**题材阈值配置**。

目标不是给“文风”打一个玄学分，而是把“像不像这本书”拆成可复核的技术动作：先量源书，再定试稿目标区间，再用试稿逐项对照；非“通过”必须按重写指令改完再交。

---

## 1. 七参数模型

七参数是把“语感”落到可量、可改的七个维度。所有指标都用纯标准库计算，样本为中文正文，排除空行。

| 参数 | key | 指标（metric） | 单位/口径 | 怎么改（方向性） |
|---|---|---|---|---|
| 句长节奏 | `sentence_rhythm` | `avg_sentence_chars` 平均句长；`short_ratio` 短句（≤12 字）占比；`long_ratio` 长句（≥35 字）占比 | 字 / 比例 | 偏短：合并同一动作碎句，在压迫/异象处补长句；偏长：动作处拆 1–2 个短句 |
| 段落留白 | `paragraph_space` | `avg_para_chars` 平均段长；`single_sentence_para_ratio` 独句段占比 | 字 / 比例 | 独句段少：情绪峰值/转折处独句成段；过多：合并信息段 |
| 对话风格 | `dialogue_style` | `dialogue_ratio` 对白占比；`avg_dialogue_chars` 对白均长；`question_ratio` 问句占比；`tag_ratio` 提示语覆盖率 | 比例 / 字 | 对白少：让冲突由角色自己说；对白过短：补信息、停顿与潜台词；缺提示语：补说话动作 |
| 声效描写配比 | `sensory_sound` | `sensory_per_1000` 感官词每千字；`sound_per_1000` 声音词每千字 | 次/千字 | 过高：删装饰性感官/拟声，只留推动情绪或线索的 1 个细节 |
| 视角/叙述者介入 | `pov_narrator` | `first_person_ratio` 第一人称占比；`narrator_marker_per_1000` 叙述者标记每千字；`explanation_ratio` 解释句占比 | 比例 / 次每千字 | 解释句高：把说明拆进动作和对白；第一人称偏离：改人称或标“视角切换” |
| 词汇偏好 | `lexicon` | `ai_word_per_1000` AI 套路词每千字；`simile_per_1000` 比况词每千字；`colloquial_per_1000` 口语词每千字 | 次/千字 | AI 词高：换具体动作/物件；比况过密：删到只留最准的一处；口语少：对白与心理补生活化短词 |
| 情绪处理 | `emotion_handling` | `explicit_per_1000` 直白情绪词每千字；`externalized_ratio` 情绪外化覆盖率（外化句/情绪句） | 次每千字 / 比例 | 直白高：删“他很痛苦/五味杂陈”，改手、眼、呼吸、停顿；外化低：情绪句补身体动作 |

> 说明：`externalized_ratio` 是“情绪句里带外化动作的比例”，不是越少越好——低说明只报情绪名，高说明动作可能过密。

### 1.1 规格卡怎么生成

```powershell
python -X utf8 scripts\deep_dive.py spec build "<对标文件或目录>" `
  --out "<deep-dive>" --book-map "<book-map.json>" [--genre xuanhuan]
```

- 读取源书全文（按章节切分，复用 `book_scan`/`writing_dna` 的读取逻辑），计算上述 19 个指标与全书统计。
- **题材基线**：用 `assets/style-thresholds.json` 的 `default` + `genres.<id>.override` 合并结果判断源书是否常见。题材识别顺序：`--genre` → `tags/tag-profile.json` 主分类映射 → `default`。
- **试稿目标**：源书实测值 ± `thresholds_engine.tolerance`（见配置），不是“通用基线”。目标用来验收仿写试稿是否贴近**这本书**；通用基线只用来提示“源书本身是否偏科”。
- **原文短证**：每个参数抽 1–3 条 ≤30 字原文短引，注明章节；只用于理解写法，不用于抄。
- **产物**：`spec/style-spec.json`、`spec/style-spec.md`、`spec/style-spec.html`、`spec/style-spec-brief.md`（一页速查）。HTML 自包含（HTML5+CSS3+emoji+原生 JS），顶部互链验货/陪练/项目总入口。

### 1.2 规格卡字段

`style-spec.json` 的主要字段：

| 字段 | 含义 |
|---|---|
| `schema_version` | 数据版本 |
| `generated_at` | 生成时间（北京时间） |
| `source` | 对标源路径、章节数、有效字数 |
| `genre` | 题材 id/中文名/识别来源 |
| `thresholds_source` | 阈值配置文件与容差 |
| `params[]` | 七个参数对象：`key/name/summary/metrics[]`；每项含 `key/label/value/target_min/target_max/baseline_min/baseline_max/status/direction/advice/evidence[]` |
| `all_in_baseline`、`deviations` | 源书是否落在题材基线内、偏离项列表 |
| `evidence_count` | 原文短证条数 |
| `policy` | 与报告政策段对应的结构化摘要（可学/不学/红线） |

---

## 2. 300 字逐行验货

```powershell
python -X utf8 scripts\deep_dive.py spec verify "<deep-dive>" `
  --draft "<试稿.txt>" [--chars 300] [--out "<deep-dive>\spec\verify"] [--title "试稿一"]
```

- 取试稿前 `--chars` 个非空白字符（默认 300，取 `default.coach.sample_chars`）。
- 逐行（按段落；若只有一段则按句）标注：**技术动作**（例如“短句收束动作”“对白无提示语”）→ **提醒**（偏离哪个参数、方向）→ **改法**（可直接照做的动作）。
- 逐指标对照：当前值 vs 目标区间，给偏差、方向与改写建议；计算七个参数的拟合分（0–100）与“通过 / 需修改 / 打回重写”结论。
- 产物：`spec/verify/verify-300.json`、`.md`、`.html`；HTML 自包含并带政策段，返回链接指向 `../../index.html`。
- 结论口径：拟合分 ≥ `pass_score`（默认 75）且无硬失败 → 通过；≥ `revise_score`（默认 55）→ 需修改；否则打回重写。**通过不等于完美**，仍保留可选打磨建议。
- 样本太短（少于 300 字）时仍会报告，但结论会提示“样本不足”，不要拿 100 字判断整本风格。

---

## 3. 全报告统一“学与不学 + 版权红线”

`scripts/report_policy.py` 给深拆目录下的 HTML/MD 报告统一追加政策段：

- **✅ 可以学**：句法节奏、段落留白、对话策略、钩子工程、信息差调度、情绪外化、视角距离等**抽象手法**。
- **⚠️ 不要学**：把原书缺陷当风格（全员同腔、解释句成堆、动作复读）、把个别角色口癖套给所有角色、为爽感牺牲因果与人物逻辑。
- **🚫 版权红线**：不复制/近义改写原句与独创比喻，不搬人物名、关系与具体情节序列；引用原文不超过 30 字并注明章节；不冒充原作者。

触发方式：

1. `deep_dive.py` 任意子命令成功且带 `--out`（或 `aggregate` 的 `dir`）→ 自动对该目录全部 HTML/MD 执行 `apply_all`。
2. `deep_dive.py index <deep-dive>` 生成总入口后再补注入一次。
3. 手动补跑：`deep_dive.py policy <deep-dive>`（幂等，重复跑不重复追加）。
4. 幂等标记：`<!-- POLICY_SECTION_START -->` / `<!-- POLICY_SECTION_END -->`；HTML 插在 `</main>` 或 `</body>` 前，MD 追加在文末。
5. 已自带“学与不学 + 版权红线”的 `craft-map.*` 会被识别并跳过，避免重复。
6. 例外 / 提醒：`*-prompt.md`、模板文件、`inputs/`、`cards/` 等不注入；`spec/style-spec.*`、`spec/verify/*`、`coach/*` 在生成时已显式注入。

---

## 4. 仿写陪练三阶段

陪练不是“AI 帮你写”，而是“你写、脚本按规格卡复盘、不过打回重写”。

### 4.1 初始化

```powershell
python -X utf8 scripts\deep_dive.py coach init "<deep-dive>" `
  --topic "同题练笔场景" [--genre xuanhuan] [--source "<对标文件或目录>"]
```

- 读取 `spec/style-spec.json`；若不存在且传了 `--source`，先自动 `spec build`。
- 从 `entity-index.json` 收集角色/地点/势力/武学/秘籍的高提及专名，生成“原书专名避让表”（上限 150），用于阶段 2/3 查重；普通物件名（如银针）不入表。
- 产物：`coach/coach-map.{json,md,html}`、`coach-brief.md`、`coach-prompt.md`、`coach-card.template.json`、`coach-selfcheck.template.md`、`stage-1-same_topic.md`、`stage-2-cross_transfer.md`、`stage-3-self_check.md`、`coach/reviews/`。

### 4.2 三阶段规则

| 阶段 | 任务 | 验收重点 | 硬失败示例 |
|---|---|---|---|
| 1 同题仿写 | 用与原书相近的情境/冲突写一段（不抄原句、不搬原人物关系） | 七参数拟合分 + 300 字逐行验货 | 字数不足、原文重合、参数严重偏离 |
| 2 异题移植 | 换题材/换人物/换场景写一段，保留学到的句法节奏与情绪外化 | 专名避让命中、原文重合、七参数拟合分 | 命中大量原书专名、重合超阈值、字数不足 |
| 3 参数自查 | 交定稿 + 自查表（至少覆盖 4 个参数） | 自查表覆盖度、七参数拟合分、原文重合 | 自查表缺失/覆盖不足、字数不足 |

### 4.3 复盘与打回重写

```powershell
python -X utf8 scripts\deep_dive.py coach review "<deep-dive>" --stage 1 --draft "<稿.txt>"
python -X utf8 scripts\deep_dive.py coach review "<deep-dive>" --stage 2 --draft "<稿.txt>" --strict
python -X utf8 scripts\deep_dive.py coach review "<deep-dive>" --stage 3 --draft "<稿.txt>" --selfcheck "<自查表.md>"
python -X utf8 scripts\deep_dive.py coach status "<deep-dive>" [--json]
```

- 每轮输出结论：`通过` / `需修改` / `打回重写`，写入 `coach/reviews/stage-N-round-R.{json,md,html}` 并更新 `coach-map.json` 进度与复盘索引。
- 失败分两类：**hard_fails**（字数不足、原文重合 HIGH、自查表不达标等）→ 直接打回重写；**soft_fails**（专名命中、七参数偏离等）→ 按重写指令改完再交。
- `rewrite_orders` 是按优先级排序的可执行改法；结论为“通过”时改称“可选打磨项”，不强制重写。
- `--strict`：非“通过”返回退出码 2，适合脚本化验收；不加 `--strict` 只写报告并返回 0。
- 默认阈值（`default.coach`）：`sample_chars=300`、`pass_score=75`、`revise_score=55`、`max_rounds=3`、`min_chars=300`。
- **已知边界**：阶段 2 是否真的“换题”无法由脚本证明，自动只查专名/重合/参数；需作者或人工卡确认主题确实换了。`min_chars` 默认按硬失败处理，只差几个字也会打回，建议练笔直接写 800–1200 字。

### 4.4 自查表模板

`coach-selfcheck.template.md` 要求逐项填“试稿目标 / 实测 / 偏差 / 改动句”，至少覆盖 4 个参数；`coach review --stage 3` 会检查覆盖度。

---

## 5. 题材阈值配置

文件：`assets/style-thresholds.json`；读取器：`scripts/style_thresholds.py`。

- `default.seven_params`：12 个题材共享的七参数默认基线区间。
- `genres.<id>.override`：按题材覆盖若干指标（12 个题材：玄幻仙侠、都市现实、战神赘婿、悬疑推理、规则怪谈、科幻末世、历史谍战、古言宅斗、现言甜宠、年代种田、无限流/游戏、民国言情）。
- `thresholds_engine.tolerance`：源书实测值 → 试稿目标区间的容差。
- `default.craft`：`sequence_min_steps`（同章六步活塞进入候选的最少步数，默认 4）、`single_currency_share_warn`（单一爽点货币占比提醒线，默认 70%）。
- `default.coach`：陪练阈值（见 4.3）。
- 命令：

```powershell
python -X utf8 scripts\style_thresholds.py validate
python -X utf8 scripts\style_thresholds.py show --genre xuanhuan
python -X utf8 scripts\deep_dive.py spec thresholds --genre xuanhuan
```

- 兼容参数：`craft scan`、`spec build`、`coach init/review` 均支持 `--genre` 与 `--thresholds`；`craft_audit.py` 的报告会写入“阈值来源”。
- **改阈值后必须重跑相关模块**；旧报告与新阈值不可直接比分数。阈值只是起手式，最终以对标文本与人工判断为准。

---

## 6. 试点读数（《乡村神医》630 章）

- 七参数源书实测：平均句长 21.69、短句占比 21.5%、长句占比 12.5%、平均段长 27、独句段占比 79.5%、对白占比 26.7%、对白均长 19.5、问句占比 28.5%、提示语覆盖率 47.2%、感官词 7.24/千字、声音词 4.37/千字、第一人称 0.35%、叙述者标记 0.31/千字、解释句 1.3%、AI 词 1.22/千字、比况词 0.49/千字、口语词 0.43/千字、直白情绪 0.81/千字、情绪外化 16.7%。
- 规格卡：19 项指标全部落在题材基线内（7/7 参数），原文短证 21 条。
- 300 字验货：285 字测试稿结论“需修改”，拟合分 64.0；637 字测试稿经专名避让修正后阶段 1/2 通过，拟合分 76.0（仍有 7 项可选打磨项）。
- 陪练：初始化 3 阶段、题材玄幻仙侠、专名避让 150 个；阶段 1 第 2 轮严格模式因字数不足（285<300）返回退出码 2；阶段 3 带自查表（覆盖 4 参数）通过。
- 工艺阈值联动：`craft scan --genre xuanhuan` 630 章、六步覆盖 6/6、序列候选 241（六步全中 22）、金手指 3/3、仇恨句 648；阈值来源写入报告。

---

## 7. 边界与使用建议

1. **脚本是体温计，不是裁判**：拟合分高先看分项；不要为降分把文字改得机械、残缺或声线趋同。
2. **目标区间是个性化的**：试稿目标来自源书实测，宽容但可解释；若觉得太紧/太松，改 `tolerance` 或题材 override，不要改口径。
3. **词汇指标用每千字频率**：不要用 `unique_char_ratio` 这类随文本长度变化的指标判断“词汇丰富度”。
4. **报告政策段统一但不覆盖 craft**：`craft-map` 自带政策段；其他报告由 `report_policy.py` 自动补，手动补跑用 `deep_dive.py policy`。
5. **改完必跑**：`deep_dive.py index <deep-dive>` 重建总入口（新增 `spec/style-spec.html` 与 `coach/coach-map.html` 卡片），再用 `deep_dive.py policy` 复核政策标记覆盖。
6. **试稿是自己的**：陪练试稿与验货稿只应放在项目工作区，不要把原文大段粘进报告；报告中原文引用 ≤30 字。
