# 40 · 换风格诊断卡（style_gap.py，v3.26.0）

## 定位

`novel-style-forge` 原先强在“单本深拆”，弱在“两本书/新旧作放一起逐项量化对照、只挑差距最大的 1–2 层动刀”。
`style_gap.py` 把《换风格：小说拆解核对清单 v1.0》落成可执行模块：

- **五层 12 项**：语言指纹（4 项）→ 叙事机制（2 项）→ 节奏骨架（3 项）→ 人物与设定（2 项）→ 商业契约（1 项）；
- **目标风格 vs 本人旧作**：自动读取两个项目的已有产物，回原文抽样 3 章补文本代理指标；
- **可迁移性三分法**：`must_keep` 风格内核（必须保）/ `replaceable_shell` 题材外壳（可整块换）/ `personal_signature` 个人习惯（不该硬抄，也不该磨掉）；
- **主攻 1–2 层 + 2–3 条硬指标**：取五层差距最大的 1–2 层，按 75% 差距收敛线给硬指标卡，配五步落地和 2 万字复检；
- **人工覆盖可重算**：所有数字、分类、三分法标签、主攻层、备注都能用 JSON 覆盖，复跑即生效。

边界：它不替代拆解模块，而是跨作品对照层/验收清单；自动代理指标只是体温计，不能当文学质量分。

## 命令

```bash
# 1) 生成人工覆盖模板（可选）
python -X utf8 scripts/style_gap.py template --out "<deep-dive>/style-gap/style-gap-manual.json"

# 2) 生成诊断卡（输出默认 <目标项目>/deep-dive/style-gap）
python -X utf8 scripts/style_gap.py build "<目标项目>" "<旧作项目>"
python -X utf8 scripts/deep_dive.py style-gap build "<目标项目>" "<旧作项目>"

# 3) 指定抽样章节、角色名、主攻层或人工覆盖
python -X utf8 scripts/style_gap.py build "<目标项目>" "<旧作项目>" \
  --target-chapters 1-3 --old-chapters 1-3 \
  --target-label 目标风格 --old-label 本人旧作 \
  --manual "<deep-dive>/style-gap/style-gap-manual.json" \
  --focus-layers "语言指纹,叙事机制"

# 只计算不写文件
python -X utf8 scripts/style_gap.py build "<目标项目>" "<旧作项目>" --no-write --json
```

约定：如果 `<out>/style-gap-manual.json` 存在，不传 `--manual` 也会自动读取。输出目录位于目标项目 `deep-dive/` 下时，自动重建总入口，在「七参数规格卡」卡片下挂「🎭 换风格诊断卡」子入口。

## 输出产物

`<out>/`（默认 `<目标项目>/deep-dive/style-gap/`）：

- `style-gap.json`：完整结构化结果（五层、12 项、子指标、差距分、主攻层、硬指标、三分法、抽样元数据、警告）
- `style-gap.md`：可读版报告
- `style-gap.html`：自包含 HTML5 + CSS3 + emoji + 原生 JS，支持层筛选、只看动刀项、展开明细、复制硬指标卡与人工模板
- `style-gap-manual.template.json`：空白人工覆盖模板

## 自动取数与代理口径

| 核对项 | 自动来源 | 说明 |
|---|---|---|
| 句长与段落 | `spec.raw_metrics` / `book-map.summary` | 全量统计 |
| 对白与旁白 | `spec.raw_metrics` | 全量统计 |
| 词频与感官 | `spec.raw_metrics` + 抽样正文五感词表 | 五感通道占比为抽样代理 |
| 叙述者态度 | 抽样正文三类标记 + 介入/解释/感叹指标 | 自动初判，带置信度，需人工复核 |
| 视角与距离 | `spec` 第一人称 + 抽样内心独白标记/千字（→ 0–100 指数） | 心理距离档位为代理 |
| 信息投放 | `entity-index` 设定类实体在抽样正文命中数/千字 + `opening.info` | 新设定密度为抽样代理 |
| 事件与场景 | 抽样正文事件拍点/场景切换线索 | 自动代理，明确标注“自动代理” |
| 张力与爽点 | `plot.chapters` 回收线索间隔/强度/转折 + `opening.payoff_coverage_pct` | 全量统计 |
| 章末断点 | `book-map.chapters` 的 `ending_type` 分布 | 全量统计 |
| 功能位与称呼 | `characters` 角色数/提及集中度/去噪称呼词/功能位标注 | 称呼词做后缀与噪声过滤 |
| 升级与代价 | 抽样正文代价词频 + `combat` 缺代价占比 + `martial` 密度 + 人工清晰度 | 人工 `upgrade_cost_clarity` 可补 |
| 开篇与契约 | `opening.score.auto` + `payoff_coverage_pct` | 全量统计 |

代理指标统一标 `source=style-gap-sample`；源文不可读时留空并发出警告，不编造。

## 差距分与主攻层规则

- 数值项：`score` 直接取差值；`ratio` 取百分点差；`pct` 取差值；`chars/count/per1000/per100k` 用 `|a-b| / max(|a|,|b|,floor) × 100`；均截断到 0–100。
- 分类项：相同 0，不同 70。
- 单项分：取该项差距最大的 2 个子指标均值（缺数据不参与；全部缺则“数据不足”）。
- 层分：该层所有核对项均分。
- 主攻层：按层分降序取第 1 名；第 2 名达到 `max(8, 0.6×第 1 名)` 才纳入；人工 `focus_layers` / `--focus-layers` 优先，最多 2 层（超出截断并警告）。
- 主攻项：两个主攻层各取本层最强项；只有一层时取该层前 2 项。
- 硬指标：最多 3 条，取自 `hard=true` 的可执行指标；阈值为“旧作 → 目标”的 75% 收敛线（`target_closure`）。非可执行指标（角色数/称呼词数/功能位覆盖率/设定密度）不进硬指标。

## 可迁移性三分法

| 标签 | 名称 | 动作 | 典型内容 |
|---|---|---|---|
| `must_keep` | 风格内核 | 必须保 | 爽点周期、压抑/释放比、升级代价写法、视角心理距离、情绪底色 |
| `replaceable_shell` | 题材外壳 | 可整块换 | 势力、法宝、地图、境界名、服装、门派设定 |
| `personal_signature` | 个人习惯 | 不该硬抄，也不该磨掉 | 专属意象、口头禅、怪癖比喻、角色方言 |

每个核对项自带默认标签（见 `assets/style-gap-policy.json`），可用 `transfer_overrides` 人工改写。**通用策略层零专名**：具体角色的口音/方言/身份标识只放项目的人工覆盖或项目记忆，不写进通用词表。

## 人工覆盖 JSON

模板生成后只改需要的字段：

```json
{
  "schema": "novel-style-forge/style-gap-manual@1",
  "target": {"narrative_attitude": "冷眼旁观", "upgrade_cost_clarity": 75},
  "old": {"narrative_attitude": "调侃/反讽", "upgrade_cost_clarity": 40},
  "overrides": {"target": {"wordfreq_sensory": {"dominant_sense": "视觉"}}, "old": {}},
  "transfer_overrides": {"narrator_attitude": ["must_keep"]},
  "focus_layers": ["语言指纹"],
  "focus_items": [],
  "notes": {"upgrade_cost": "人工读 3 章：目标对代价写得更显性"},
  "hard_indicators": []
}
```

- 数字可写 `0.35` 或 `35%`；分类写文本；空字符串/留空忽略。
- `hard_indicators` 非空时直接采用人工硬指标（仍受最多 3 条限制）。
- 未知指标键、未知核对项、无效三分法标签都会写进 `warnings` 并忽略，不崩溃。

## 五步落地流程（报告内置）

1. 读 3 章抓气味：能说出“它跟我的差别具体在哪一句”。
2. 拆 10 章找规律：按 12 项逐条记录。
3. 抽 30 章验证：确认不是单章特例，可换不同章段复跑 `--target-chapters/--old-chapters` 核对。
4. 同段仿写标定 + 定 2–3 条硬指标。
5. 写满 2 万字再复查；前 5000 字别扭是换挡，不急着推翻方向。

## 二手拆解稿回原文门禁

“拆书稿/摘要里的爽点、人物弧光”属于二手结论，不能直接当证据：

- 工具优先从 `project.json.source` → `book-map.source.files` → `spec.source` → `opening.source` 定位原文并实际抽样；
- `source_recheck.all_verified=true` 才表示两侧原文抽样已执行；
- 源文缺失时在报告顶部挂警告，文本代理指标留空，要求用 `--manual` 补或恢复原文路径，不伪造数值。

## 复跑与验收

- 修改 `assets/style-gap-policy.json` 可调整层/项/阈值/词表；改完先跑 `preflight_check.py`。
- 回归：两样本 `晚唐藩镇，天下第一节度使` × `让你氪金修仙，没让你包养女剑仙` 均生成四件套、0 error、原文抽样已执行；人工覆盖数字/备注/三分法/主攻层/最多两层截断均生效；源文缺失样本给出警告且不伪造。
- 该模块为 `optional`：未生成时不计入健康缺失；生成后由总入口「七参数规格卡」卡片挂子入口，不计孤儿页。
