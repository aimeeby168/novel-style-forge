# 41 · 四级粒度作业台（v3.27.0）

> 把《小说拆解作业手册 · 四级粒度操作法 v1.0》落成可复跑的编码与验证层；不替代原文精读，不输出作者现实人格结论，短证 ≤30 字，通用规则层零专名。

## 1. 定位

`deep_coding.py` 负责“一章一章怎么下手、数怎么算、规律怎么验”，与 `style_gap`（换哪些项）、`narrator_profile`（态度怎么定档）分工：

| 层级 | 产出 |
|---|---|
| L1 全书级 | 由 `book_map / plot_atlas / craft_audit / retention` 负责；本工具只引用抽样纪律 |
| L2 章节级 | 6 章型（IN/CF/PA/TR/EM/TW）、单章六要素候选、H1–H8 钩子、零增量章占比、信息增量 |
| L3 场景级 | 场景切分、场景六问候选（目标/阻碍/升级链/转折/代价/退出状态）、T1–T6 转场、停留字数分型、战斗场景估算 |
| L4 句段级 | 固定口径：平均句长、短句≤12、长句≥30、对白占比（不含标签）、标点节奏、感官配比、修饰密度、高频动词、10 句句式模板 |
| 反证门禁 | 零增量 >20%、连续 H8 >2、反例章解释率 <80%、双盲复拆偏差 >10%、删改测试记录 |

## 2. 抽样纪律（tier 3 / 10 / 30 / full）

| tier | 规则 | 可下结论 | 禁止 |
|---|---|---|---|
| 3 | 开篇 1 + 中段 1 + 80% 处 1 | 定性、抓气味 | 不能下“全书节奏如此”的判断 |
| 10 | 全书均匀布点 10 章 | 找规律、建初版规格 | 不能把单章特例当风格 |
| 30 | 全书均匀布点 30 章（建议再按章型配额复核） | 验证规律稳定性、章型/钩子配方 | 不能只挑精彩章节统计 |
| full | 全书轻量编码（不逐句精算） | 连续无钩子章、整书配方 | 不必逐字精读，工时会被拖垮 |

`--chapters 1,2,3` 或 `--chapters 1-5` 可覆盖自动抽样；覆盖时 `explicit_chapters=true`。

## 3. 编码字典（`assets/coding-taxonomy.json`）

- **6 章型**：IN 信息章、CF 冲突章、PA 爽点章、TR 过渡章、EM 情感章、TW 反转章
- **8 钩子**：H1 危机悬置、H2 台词炸弹、H3 动作中途、H4 信息揭露、H5 结果延后、H6 情绪悬置、H7 新问题、H8 无钩子/收束
- **场景六问**：谁要什么、谁挡着、升级链（≥3 级）、转折点原句、付出代价、退出状态
- **转场 T1–T6**：T1 硬切、T2 空行、T3 时间省略、T4 器物勾连、T5 视角接力、T6 旁白交代
- **L4 固定口径**：按句号/问号/叹号切句不按逗号；对白占比只算引号内字数，标签单独列；长短句阈值 ≤12 / ≥30
- **八个陷阱**：把题材当风格、只拆高潮章、只统计不解释、把个人习惯当内核、口径中途变动、忽略过渡章、用拆书稿代替原文、一次同时改五层

## 4. 命令

```bash
# 只看抽样计划
python -X utf8 scripts/deep_coding.py plan "<项目目录>" --tier 30

# 生成四级粒度编码报告（默认输出 <项目>/deep-dive/coding/）
python -X utf8 scripts/deep_coding.py build "<项目目录>" --tier 30

# 等价入口
python -X utf8 scripts/deep_dive.py deep-coding build "<项目目录>" --tier 30

# 人工卡模板
python -X utf8 scripts/deep_coding.py template --out "<deep-dive>/coding/coding-manual.json"

# 双盲复拆：把上次报告传给 --previous，自动比对 L4 核心指标偏差
python -X utf8 scripts/deep_coding.py build "<项目目录>" --tier 30 --previous "<上次 coding-report.json>"

# 显式指定章节
python -X utf8 scripts/deep_coding.py build "<项目目录>" --chapters 1,2,3 --tier 3
```

产物：`coding/coding-report.{json,md,html}`、`coding-manual.template.json`。输出在项目 `deep-dive` 下时自动刷新总入口，并在 `plot/plot-map.html` 挂「🔬 四级粒度作业台」子入口。

## 5. 人工卡（`coding-manual.json`）

放在输出目录即自动生效，或 `--manual` 指定。可覆盖：

- `chapter_overrides.<章号>`：`type`（IN/CF/PA/TR/EM/TW）、`hook`（H1–H8）、`zero_info`、`info_increment`、`six_elements`、`scene_overrides`
- `scene_overrides.<场景序号或场景ID>`：`goal_candidate`、`obstacle_candidate`、`escalation_chain`、`turning_point_candidate`、`cost_candidate`、`exit_state_candidate`、`transition`（T1–T6）
- `validation.counterexample`：`{"chapters":[100,200,300],"results":[true,false,true]}`；`results` 至少 3 个，解释率 ≥80% 才 pass
- `validation.deletion_test`：填删改测试结论后该项从 todo 变 pass
- `validation.double_run_note`：双盲复拆备注（偏差由 `--previous` 自动算）

## 6. 边界

1. **全部自动编码都是词表/规则候选**（章型、钩子、六要素、场景六问、战斗场景占比、高频动词均为代理口径），必须回原文复核；人工卡可覆盖并标 `manual`。
2. **零增量章**仅按“信息线索句 / 抽样内新出现实体”判定候选；真值请人工读章确认，超过 20% 只报警不直接判死刑。
3. **连续 H8** 在抽样档位只代表编码序列线索；要判全书连续无钩子请跑 `--tier full`。
4. **短证 ≤30 字**；句式模板仅抽 ≤30 字原句做语感标定，不复制整段。
5. **通用规则层零专名**：不把任何单书角色/口音/专属梗写进 `coding-taxonomy.json`。

## 7. 验收

- `python -X utf8 scripts/deep_dive.py deep-coding plan "<项目>" --tier 30` 输出抽章与档位纪律
- 两样本生成：`coding-report.{json,md,html}` 完整、内嵌 JS `node --check` 通过、项目总入口无失效链接/孤儿页
- 人工卡覆盖：章型/钩子/场景字段/转场生效并标 `manual`
- 门禁：`--previous` 相同报告偏差为 0；反例章 3/3 或 2/3 的阈值判定正确；删改测试填后 pass
- 零增量/连续 H8 超阈值有 warning，`tier=3` 有抽样纪律提醒
