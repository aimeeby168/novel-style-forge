# 门下省自动确认引擎（audit / review queue / auto-cards，v3.24.0）

> 三省六部分工：**中书省** `pipeline.py` 编排 → 六部产出候选与证据 → **门下省** `auto_confirm.py`（审官院 / 封驳司）+ `ops_audit.py` 复核封驳 → **尚书省** `run_ledger.py` 记账、锁与交接卡。  
> 目标：把“每条候选都等人工确认”降级为“高置信规则+证据自动确认，异常项只进复核队列”；自动确认 **不等于** 人工确认，跨书晋升仍保留人工确认门禁。

## 1. 命令

```powershell
# 单独运行（流水线默认已含 auto_confirm 节点，依赖全部默认模块）
python -X utf8 scripts/auto_confirm.py run "<项目>/deep-dive" --strict
python -X utf8 scripts/deep_dive.py auto-confirm "<项目>/deep-dive" --strict

# 全流程
python -X utf8 scripts/pipeline.py run "<源小说.txt>" --project "<项目>" --concurrency 2 --timeout 1800 --retry 0
python -X utf8 scripts/ops_audit.py audit "<项目>" --strict
python -X utf8 scripts/deep_dive.py health "<项目>"
```

退出码：`0` 成功；`--strict` 且存在阻断问题或自动确认产物不完整时返回非 0；参数/文件错误返回 2。

## 2. 输入与策略

读取项目 `deep-dive/` 下已有产物（缺文件时按空处理，不伪造）：

| 模块 | 来源 | 自动确认判定对象 |
|---|---|---|
| `characters` | `characters/characters.json` | 角色候选：称谓/泛词自动驳回；提及 + 对白/动作证据达标自动确认；证据少进复核 |
| `world` | `world/world-map.json` | 地点/势力：停用词表、叠字尾、数量词/情态/成语断片自动驳回；`会` 结尾势力进复核；其余有证据自动确认 |
| `economy` | `economy/economy-map.json` | 货币/价格/交易候选：标签形态与证据；可疑标签进复核 |
| `arts` | `arts/arts-map.json` | 百艺实体：类别/泛词/噪声驳回，有证据实体确认，低证据复核 |
| `human_texture` | `human-texture/human-texture.json` | 新手法/场景/反例/称谓/时间词提案：已剔除战斗动作反例；低证据复核 |
| `plot` | `plot/plot-map.json` | 伏笔/转折候选：自动驳回明确噪声，确认有证据项，其余复核 |
| `combat` | `combat/combat-map.json` | 打斗场景：`score >= min_score_high` 且证据齐全确认，其余复核 |
| `tags` | `tags/tag-profile.json` | 频道/主分类：margin/score 达标确认，否则复核 |
| `knowledge` | `knowledge/knowledge-map.json` | 学科/知识域：硬知识提示进复核 |
| `health` | `health/health-report.json` | 人工材料/可选聚合模块（ martial_manual、enemy_system、verify_300、author_profile、coach、retention）列入复核提示，不自动补造 |

策略文件：`assets/auto-policy.json`

- `auto_confirm_min_confidence` 默认 `0.85`：低于阈值自动降级 `review`。
- `max_review_items_per_module` 默认 `80`：复核队列超限时写入 `review_overflow` 计数，完整结果仍在 `auto-decisions.jsonl`。
- `modules`：分模块开关与阈值（tags margin/score、combat `min_score_high=8`、health 人工材料清单等）。

## 3. 输出（均位于 `<项目>/deep-dive/_forge/`）

| 文件 | 内容 |
|---|---|
| `auto-decisions.jsonl` | 追加/本次逐条判定：`module`、`action`、`target`、`status`（`auto_confirmed` / `auto_rejected` / `review`）、`payload`、`confidence`、`evidence[]`、`rule`、`reason`、`recommended_action`、优先级 |
| `auto-confirmed.json` | 汇总：`summary.decisions_total`、`auto_confirmed`、`auto_rejected`、`auto_applied`、`review`、`auto_confirmed_rate`、`by_module`、`review_overflow`、`modules_covered` |
| `review-queue.json` | 仅需人工复核的异常项（含证据、原因、建议动作、优先级） |
| `review-queue.md` | 复核队列人读版 |
| `auto-cards/<module>.json` | 自动确认卡（供 Phase 2 模块消费；来源标 `source=auto_confirmed`，绝不写 `human_confirmed`） |
| `auto-confirm.html` | 自包含看板（HTML5+CSS3+emoji+JS，统计卡 + 模块分布 + 复核队列，可离线打开） |

## 4. 审计与边界

- `ops_audit.py` 已接入自动确认审计：自动确认/驳回判定缺少 `evidence` 记 `error`；缺少 `review-queue.json/md` 记 `error`；summary 写入审核报告。
- **不改六部原始产物**：所有结论只写 `_forge/`，模块原 JSON/HTML 保持原样；下游消费必须读取 `_forge/auto-cards/<module>.json` 并保留来源标记。
- `source=auto_confirmed` 不是 `human_confirmed`：跨书规则晋升（evolve/learn）、法律/版权判断、人工材料补齐仍需显式人工确认。
- 语言规则零专名：`auto_confirm.py` 与 `assets/auto-policy.json` 只使用通用词形/证据规则；单书停用词进 `assets/*-taxonomy.json` 或项目 `_forge/book-lexicon.json`，不得把书名/角色名写进通用脚本。
- 回滚：产物全在 `_forge/`，可整目录备份/删除重跑；不会破坏原模块结果。样本测试后如需回到干净状态，仅清理对应项目 `_forge/` 下自动确认产物并重跑流水线即可。

## 5. 当前样本基线（《让你氪金修仙，没让你包养女剑仙》，1156 章）

- 流水线：23/23 模块 ok；`ops_audit --strict`：错误 0 ｜ 警告 0 ｜ 待处理交接卡 0。
- `auto_confirm`：判定 525 ｜ 自动确认/修正 376 ｜ 自动驳回 31 ｜ 待复核 118 ｜ 自动确认率 77.5%。
- 分模块（确认/驳回/复核）：arts 30/0/11、characters 120/0/1、combat 22/0/61、economy 9/0/14、health 0/0/6、human_texture 63/0/9、knowledge 0/0/1、plot 16/31/13、tags 2/0/1、world 114/0/1。
- 已知残余风险：世界地图抽取仍有少量短语断片（受上限 65 地点 / 50 势力影响会补位），Phase 2 需继续收紧世界名称证据门槛或把低置信地点/势力批量转入复核队列；`economy` 少量可疑价格标签、`arts` 个别条目也仍会在复核队列暴露，按队列清单回原文确认即可。

## 6. 后续阶段

- Phase 2：让 `characters / world / economy / arts / human_texture / combat / tags` 真正消费 `_forge/auto-cards`（写前 brief、报告页注明来源），并统一“自动确认 / 人工确认 / 待复核”三态。
- Phase 3：`evolve.py` 接入自动确认反馈与跨书统计（同一规则 ≥3 本复现才提议晋升），继续回归《葬神刀》《医术好就是可以为所欲为》与本样本。
