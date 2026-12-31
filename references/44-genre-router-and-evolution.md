# 44 · 题材路由器、题材包与自动进化（v3.29.0）

> 对应脚本：`scripts/genre_profile.py`、`scripts/genre_router.py`、`scripts/genre_regression.py`
> 对应资产：`assets/genre-profiles.json`（v2.0）、`assets/genre-packs/*.json`、`assets/genre-packs/learned/*.json`、`assets/genre-coverage.json`
> 一句话：**先认题材，再决定拆什么、怎么加权、按什么风格轴验收；新规则同题材 ≥3 本不同书复现才晋升，可回滚。**

## 1. 解决什么问题

旧版只有 12 个题材的描述字段（节奏/开篇/对白等文字建议），不能驱动流水线、健康检查和换风格诊断；导致“仙侠友好、其它题材靠人记”。v3.29.0 把题材升级为**可执行策略层**：

| 能力 | 落点 | 行为 |
|---|---|---|
| P0 题材路由 | `genre_router.py route <项目>` | 用书名+全书均匀抽样最多 8 万字打分；输出主题材/副题材/置信度/需人工确认/命中词；写入 `deep-dive/genre/genre-route.{json,md,html}` |
| P0 模块适用性 | `assets/genre-profiles.json` 的 `module_policy` | 每题材分 `required / optional / not_applicable`；`pipeline.py` 默认自动跳过不适用模块（`--only`/`--all`/`--no-auto-genre` 可覆盖） |
| P0 健康联动 | `health_report.py` | `not_applicable` 模块显示「不适用」，不算缺失、不进重跑队列、不触发生成 |
| P1 题材词包 | `assets/genre-packs/<id>.json` | 12 个题材包 + `_generic.json` 通用回退：`clue_terms / relationship_terms / occupation_terms / rule_terms / emotion_terms / payoff_terms / counterexample_patterns`；缺包或缺类自动回退通用 |
| P1 换风格加权 | `style_gap.py` + `style_weights` | 五层层分 = 层内项均分 × 题材层权重；保留 `raw_score`，主攻层按加权分排序；报告记录 `genre_profile` |
| P1 五风格轴 | `narrator_profile.py` + `style_axes` | 自动候选 + 题材目标倾向：语体 / 叙事复杂度 / 幽默机制 / 抒情密度 / 可靠叙述度 |
| P2 回归覆盖矩阵 | `genre_regression.py` | 对真书样本跑路由 + health（不写盘）+ 读 imitation-pack；输出 `assets/genre-coverage.{json,md}` 与 `docs/genre-coverage.html`；无样本题材显式「未验/缺样本」，未人工标注题材的样本不计入验收 |
| P2 自动进化 | `genre_router.py feedback / promote / rollback` | 单书人工修正词 → `_feedback.jsonl` 候选；同题材同一词在 ≥3 本不同书复现才晋升 `learned/<genre>.json`（版本号递增、写前快照）；`rollback` 按版本快照回滚；已存在的通用/题材词不重复写入 |

## 2. 常用命令

```powershell
# 识别题材（低置信会 needs_review=true，需要人工确认；--genre 人工覆盖）
python -X utf8 scripts/genre_router.py route "<项目目录>"
python -X utf8 scripts/genre_router.py route "<项目目录>" --genre mystery --secondary urban_realism
python -X utf8 scripts/genre_router.py active "<项目目录>"
python -X utf8 scripts/deep_dive.py genre route "<项目目录>"

# P0：流水线按题材裁剪（默认启用；--no-auto-genre 关闭；--only 指定模块时显式优先）
python -X utf8 scripts/pipeline.py plan "<源txt>" --project "<项目>" --json
python -X utf8 scripts/pipeline.py run  "<源txt>" --project "<项目>"

# P1：重建换风格诊断（自动读取题材权重）与叙述者规格卡（自动合并五风格轴）
python -X utf8 scripts/style_gap.py build "<目标项目>" "<旧作项目>" --sample-tier 30
python -X utf8 scripts/narrator_profile.py build "<项目>"

# P2：回归 + 覆盖矩阵
python -X utf8 scripts/genre_regression.py --roots "<样本根目录>" `
  --expect "晚唐藩镇，天下第一节度使=history_spy" `
  --expect "让你氪金修仙，没让你包养女剑仙=xuanhuan"

# P2：反馈 → 晋升（≥3 本不同书）→ 回滚
python -X utf8 scripts/genre_router.py feedback "<项目>" --genre mystery --category clue_terms --term "测谎仪,时间戳"
python -X utf8 scripts/genre_router.py promote
python -X utf8 scripts/genre_router.py rollback mystery --version 1
python -X utf8 scripts/genre_router.py status
```

`--store` / `--learned-dir` 可把反馈库与 learned 目录指向临时目录做灰度测试，不污染正式 `assets/genre-packs`。

## 3. 文件格式要点

- `genre-route.json`：`schema=novel-style-forge/genre-route@1`，含 `genre / genre_name / secondary / confidence / confidence_parts / needs_review / review_reason / style_axes / style_weights / module_policy / pack / scores`。
- 12 个 `genre-packs/<id>.json`：`schema=novel-style-forge/genre-pack@1`、`genre`、7 类词表；`_generic.json` 是通用回退。
- `learned/<id>.json`：`schema=novel-style-forge/genre-learned@1`，`version` 从 1 递增；`rules` 每条为 `{type:"keyword", category, value, books, distinct_books, promoted_at}`；写前旧版本存 `learned/_snapshots/<id>/v<n>.json`（回滚前也会保留当前快照）。
- `_feedback.jsonl`：一行一条 `{book, genre, category, value, note, ts}`；晋升按 `(genre, category, value)` 聚合不同 `book` 去重计数。

## 4. 验收口径与边界

1. **单书初验不等于全战验收**：回归脚本只对 `--expect` 给出人工期望的样本计算路由准确率；未标注样本即使自动路由也不计入“已验”。
2. **未验显式标缺**：12 个题材中没有真书样本/样本未通过必做模块的，矩阵标「未验」或「待人工确认题材」，不得伪造结论。
3. **不适用 ≠ 缺失**：`module_policy.not_applicable` 的模块在 `health_report` 中状态为「不适用」，不计缺失与重跑；如果历史已生成旧产物也统一显示不适用。
4. **自动进化有门槛**：单书反馈只是候选，≥3 本不同书复现才晋升；晋升写前快照、版本递增，可回滚。
5. **不替代人工**：低置信（`confidence<0.45`、领先幅度不足、样本缺失）会 `needs_review=true`，应用 `route --genre` 人工确认后再跑全量；已存在的非适用模块不会删除文件，仅从调度与缺失判定中排除。
