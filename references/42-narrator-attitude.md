# 42 · 叙述者态度 14 维规格卡（v3.27.0）

> 把《叙述者态度 · 文风规格卡 v1.0》落成可复跑子卡：自动只给候选档位 + 原文短证，人工勾选后定稿；通用规则层零专名。

## 1. 定位

`style_gap` 的「叙述者态度」项原本只是词袋单标签 + 置信度；本工具把它展开为 14 个可勾选维度、0–5 煽情度、4 条组合禁忌，并支持目标风格 × 旧作逐项对照。`style_gap` 会自动读取两项目的 `narrator-profile.json`，在换风格诊断卡里增加「🎙️ 叙述者态度 14 维对照」子段；没有子卡时只提示可运行，不报错。

## 2. 14 维结构（`assets/narrator-attitude.json`）

| 组 | 维度 |
|---|---|
| A 位置与声音 | A1 叙事距离、A2 叙述者人格、A3 知情与可信度、A4 时间姿态、A5 插话方式 |
| B 态度与温度 | B1 评价介入度 0–5、B2 语调光谱（主调 1 + 辅调 1–2）、B3 情绪温度 0–5、B4 价值站位、B5 幽默机制 |
| C 处理手法 | C1 惨烈与暴力处理、C2 抒情与留白、C3 称呼与命名态度、C4 镜头与注意力 |

每个维度（B2 为主调+辅调）在策略文件里有固定 `options`；自动层只能从 options 里给候选，人工覆盖的未知档位会写 warning 但保留人工值。

## 3. 组合禁忌（4 条）

1. 零度叙事 + 高频煽情/升温
2. 隐形透明 + 破第四面墙
3. 旁白毒舌 + 悲悯主调（B2 内自相矛盾）
4. 可靠限知 + 预告式剧透

只对“当前已生效档位”检查（人工覆盖优先于自动候选）；命中即出现在 JSON/MD/HTML 顶部警告。

## 4. 煽情度 0–5 标尺与稳定性

- 标尺：0 零度 / 1 克制 / 2 平实 / 3 升温 / 4 直给 / 5 浓烈
- 自动代理：按抽样章的显性情绪词 + 叹号/问句密度估 0–5（`heat.scores`）；标 `source=auto`
- 人工可用 `heat_scores: [0-5, ...]` 覆盖（建议抽 3 章高潮段）；`heat_mean / heat_std / range` 重算
- 波动 `range=max-min > 2` 触发告警（±1 档稳定线）；注意自动代理只是线索，不能当文学定论

## 5. 命令

```bash
# 人工卡模板
python -X utf8 scripts/narrator_profile.py template --out "<deep-dive>/narrator-profile/narrator-profile-manual.json"

# 单项目规格卡（默认抽开篇 + 中段 + 80% 处，共 3 章）
python -X utf8 scripts/narrator_profile.py build "<项目目录>"

# 目标风格 × 旧作 14 维对照
python -X utf8 scripts/narrator_profile.py build "<目标风格项目>" --old "<旧作项目>" \
  --label "目标风格" --old-label "本人旧作"

# 等价入口（deep_dive 转发）
python -X utf8 scripts/deep_dive.py narrator-profile build "<目标风格项目>" --old "<旧作项目>"

# 指定抽样章
python -X utf8 scripts/narrator_profile.py build "<项目目录>" --chapters 1,2,3
```

产物：`narrator-profile/narrator-profile.{json,md,html}`、`narrator-profile-manual.template.json`。输出在项目 `deep-dive` 下时自动刷新总入口，并在 `spec/style-spec.html` 与 `style-gap/style-gap.html` 挂子入口（后者仅当存在时渲染，避免死链）。

## 6. 人工覆盖（`narrator-profile-manual.json`）

放输出目录自动生效，或 `--manual` 指定：

```json
{
  "schema": "novel-style-forge/narrator-profile-manual@1",
  "dimensions": {
    "A1": {"value": "半步跟随", "evidence": "第1章：“……”", "note": "关键处退半步留悬念"},
    "B1": {"value": "1 隐性褒贬", "score": 1},
    "B2": {"main": "冷峻克制", "aux": ["温情悲悯"]},
    "B3": {"value": "常温/平稳", "score": 2},
    "C3": {"value": "随关系递变"}
  },
  "heat_scores": [1, 2, 1],
  "fixed_assets": [
    {"dimension": "B5", "item": "某人方言谐趣", "note": "角色对白层固定标识，换风格时不磨平"}
  ],
  "notes": ""
}
```

- 只填要定稿的维度；留空保留自动候选并标 `auto`；填了后 `source=manual`、置信度由人工定稿标 1.0 不参与自动置信展示。
- B2 用 `main` + `aux`（最多 2 个辅调）；B1/B3 可给 `score` 0–5，不给则从 option 自带的 score 取。
- `fixed_assets` 是**单书层**的固定保护项（角色方言/口音/个人标识），绝不能写进通用 `narrator-attitude.json`。

## 7. 边界

1. 自动候选是词表/密度代理，置信度 0.3–0.6；**必须人工读样章复核**，尤其是 A3 知情可信度、B4 价值站位、C3 称呼与命名（自动只给弱候选）。
2. 短证 ≤30 字并带章号；不复制整段原文，不推断作者现实人格/私生活。
3. 角色方言/口音（如“某主角四川口音”）属于 B5 幽默机制/人物对白层的单书固定资产；换风格时可调 A1 距离、B2 主调、C4 镜头，但别把它磨成通用腔。
4. 与 `style_gap` 的关系：`style_gap` 的「叙述者态度」项仍保留词袋代理值，用于 12 项统一算分；`narrator_profile` 是其展开子卡，完整结论以子卡的人工定稿为准。若两侧都生成，`style_gap` 报告自动嵌入 14 维对照表并列出各自命中禁忌。

## 8. 验收

- 两样本生成：`narrator-profile.{json,md,html}` + 模板四件套，内嵌 JS `node --check` 通过
- 自动候选都在 options 内；B2 主调/辅调合法
- 人工覆盖：改 A2/A5/B1/B3/B2/C3 + `heat_scores` 后重跑，值、来源、禁忌与波动告警正确
- `style_gap` 自动读到两项目的 `narrator-profile.json`，生成 14 维对照段与子入口链接；无子卡时不报错
- `preflight_check.py` 通过；项目 `project check --strict` 无失效链接/孤儿页
