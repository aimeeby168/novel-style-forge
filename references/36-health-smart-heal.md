# 36 · 健康缺失智能修复（Phase A+B，三省六部）

> 适用：`health_report.py` 报出“缺失 / 部分缺失 / 无有效抽样卡”之后，需要自动判断“能不能生成、该生成什么、是否根本不适用”。
> 边界：自动草稿不是正式完成，更不冒充 `human_confirmed`；人工卡/尚无证据的模块不伪造产物。

## 1. 三省六部分工

| 职责 | 在 Phase A 中的实现 | 产物/命令 |
|---|---|---|
| 中书省（规划） | 读健康总览 + `assets/heal-policy.json`，把缺失分成可自动补跑、自动聚合、自动草稿、不适用、人工/Phase B | `health_heal.py <项目> --smart --dry-run` 的 stdout；写入后 `_ops/heal-plan.md` |
| 六部（执行/准备） | 礼部：`author_profile` / `verify_300`；吏部：`coach`；户部：`retention`；兵部：`martial_manual` / `enemy_system`（`auto_prepare.py`） | 各模块真实脚本；自动草稿/取证准备产物 |
| 门下省（审核） | 校验自动草稿必须带 `<!-- NSFORGE:AUTO_DRAFT -->` 标记或 `status=auto_draft`；正式审计继续用 `auto_confirm.py` / `ops_audit.py` | `_ops/heal-state.json` 中的 evidence；`auto-confirm.html`；`audit/run-audit.*` |
| 尚书省（执行/记账/回滚） | 批量调用 `pipeline.py run --only ...`；所有写入前快照到 `_ops/heal-backups/<时间>/`；写 `_ops/heal-state.json` | `_ops/execution-ledger.jsonl`；`_ops/heal-state.json`；`_ops/heal-backups/` |

## 2. 健康状态口径

`health_report.py` 在原有状态之外新增：

| 状态 | 含义 | 是否算缺失 | 是否进重跑队列 |
|---|---|---|---|
| `已生成` | HTML/JSON 契约完整，且无自动草稿/占位标记 | 否 | 否（过期除外） |
| `自动草稿` | 由 `health_heal --smart` 生成，带 `<!-- NSFORGE:AUTO_DRAFT -->` 或 JSON `status=auto_draft` | 否 | 否 |
| `不适用` | 按项目类型/材料判定当前不需要（如拆解项目的 `retention`） | 否 | 否 |
| `缺失（无有效抽样卡）` | `author-profile` 有输出但 `valid_cards=0`，不能算正式完成 | 是 | 是 |
| `占位待补` | 原 `spec verify --placeholder` 占位页 | 否（单列） | 是（`health_heal` 可转自动草稿） |

`summary` 新增 `auto_draft`、`not_applicable`；`generated` 不包含自动草稿。

### 适用性识别

- `project.json` 的 `project_type` 优先；缺失时推断：
  - 有 `style` / `imitation_purity` / `chapters/` → 写作项目 `writing`；
  - 有 `book-map/` 与 `deep-dive/` 且无写作正文 → 拆解项目 `novel-analysis`。
- `retention` 仅在 `writing` 项目、或项目存在真实章节正文（`chapters/**/*.md` 非空）/ 已有 `retention-map.json` 时适用；拆解项目判 `not_applicable`，并写明原因。
- 自动草稿不会阻止依赖：健康报告做 `deps_missing` 时把 `自动草稿` / `不适用` 视为非缺口。

## 3. 六部智能修复动作

| 模块 | 策略 | 触发条件 | 动作 | 自动填充字段 | 正式进阶方式 |
|---|---|---|---|---|---|
| `author_profile` | `auto_aggregate_or_draft` | 缺失/缺 JSON/无有效卡 | 有 `cards/*.json` → `deep_dive.py aggregate`；无有效卡 → 写 `author-profile.{json,md,html}` 自动草稿（书籍统计/代表角色/抽样覆盖/补齐命令），不编造画像结论 | `book_stats`、`top_characters`、`sample_coverage` | 填 `cards/*.json` 后重跑 `deep_dive.py aggregate --strict`，覆盖后去掉标记 |
| `verify_300` | `auto_draft` | 缺失且存在 `spec/style-spec.json` | 生成固定原创非正式试稿 `_forge/auto-drafts/verify-300-draft.md`，调用 `spec verify`，把真实拟合分写入自动草稿产物 | `draft_path`、真实验货结论与拟合分 | 用人工试稿重跑 `spec verify`（覆盖产物，自动去掉标记） |
| `coach` | `auto_scaffold` | 缺失且存在 spec | 自动选题材（优先 spec，其次项目名/标签关键词，未命中回落 `urban_realism` 并标注待复核）→ `coach init` 生成三阶段脚手架与写前约束包；不写任何 review 记录 | `genre` 选择理由、阶段脚手架、`write-brief` | 人工确认题材/题目后用真实试稿跑 `coach review`；或重跑 `coach init` 覆盖自动标记 |
| `retention` | `applicability_then_report` | 写作项目有章节时 | 调 `retention.py report <项目> --out <deep-dive>/retention`；拆解项目判不适用 | `retention-map` | 写章节正文与逐章 `retention.assessment.json` 后 `retention.py report` |
| `martial_manual` | `auto_prepare_or_build`（Phase B） | 缺失 | 有真实 `inputs/martial-manuals.json` → `manual build --strict` 正式生成；否则确保 `manual scan`，按标题/类型/命名特征/置信度≥0.75/显式名称证据筛候选：有合格候选 → 生成 `_forge/auto-drafts/martial-manuals.draft.json` 并 `manual build` 标 `auto_draft`；无合格候选 → 只生成 prepare-only 自动草稿准备页，不编造秘籍 | `manual-prep.{json,md}`、`manual-map.*`（auto_draft） | 人工填 `inputs/martial-manuals.json` 后重跑 `manual build --strict`，覆盖即进阶 |
| `enemy_system` | `auto_prepare_or_aggregate`（Phase B） | 缺失 | 有真实 `enemies/cards/*.json` → `enemies aggregate --strict` 正式聚合；否则确保 `enemies scan`，按泛称/噪声/身体碎片/候选分≥75/原文片段筛候选，调用 `enemies prepare` 生成取证包/子模板/提示词，再写“仅取证准备”的 `enemy-system.*` 自动草稿（不写卡、不伪造敌方结论） | `enemy-prep.{json,md}`、`enemies/plan/*`、`enemies/inputs/*`、`enemy-system.*`（auto_draft） | 人工写 `enemies/cards/*.json` 后 `enemies aggregate --strict` 覆盖即进阶 |

## 4. 命令与输出

```powershell
# 先看计划（不写文件）
python -X utf8 scripts/health_heal.py "<项目目录>" --smart --dry-run
# 执行 Phase A 智能修复（默认即 smart；--smart 保留兼容）
python -X utf8 scripts/health_heal.py "<项目目录>" --smart [--limit N]
# 复查
python -X utf8 scripts/health_report.py "<项目目录>"
python -X utf8 scripts/auto_confirm.py run "<项目目录>/deep-dive" --strict
python -X utf8 scripts/ops_audit.py audit "<项目目录>" --strict
```

输出：
- `_ops/heal-plan.md`：三省六部职责、动作表、边界、快照/回滚清单；
- `_ops/heal-state.json`：机器可读（`schema=novel-style-forge/heal-state@1`，含 `actions`、`summary`、`rollback`、`recheck.health_summary`、历史 `history`）；
- `_ops/heal-backups/<YYYYMMDD-HHMMSS>/<原相对路径>.bak`：覆盖前备份（统一 `.bak` 后缀，避免被 HTML 扫描/导航注入当作正式页面）；
- 自动草稿页面顶部带 `<!-- NSFORGE:AUTO_DRAFT -->` 与黄色提示条；JSON 顶层 `status=auto_draft`、`auto_draft=true`、`source=health_heal --smart`。

退出码：`0` 无缺失/过期（自动草稿、不适用不算缺失）；`1` 仍有需人工/Phase B 模块；`2` 有自动动作失败或自动草稿证据校验失败；`3` 参数/目录/健康报告读取失败。

## 5. 回滚

- 新增文件：`heal-state.json` 的 `rollback[].files[]` 记录 `existed=false`，删除对应文件/目录即可；
- 覆盖文件：记录 `existed=true` 与 `.bak` 备份路径，复制回原相对路径即可；
- 自动草稿被正式命令覆盖后，标记自然消失，状态从 `自动草稿` 升级为 `已生成`；这是设计上的“自动进阶”，不需要改 health 代码。

## 6. 已验证样例（2026-12-31）

《晚唐藩镇，天下第一节度使》（1478 章 / 3,034,984 字，拆解项目）执行 `health_heal --smart`：
- `retention` 判 `不适用`（拆解项目无写作正文/读者数据）；
- `author_profile` 无有效抽样卡 → 自动草稿；
- `verify_300` 自动原创试稿 → 真实 `spec verify` 结论“需修改 / 62.5 分”并标自动草稿；
- `coach` 自动选 `warlord` → 生成三阶段脚手架，无 review 记录；
- 复查健康：28 模块 = 已生成 22 + 自动草稿 3 + 不适用 1 + 缺失 2（`martial_manual`、`enemy_system` Phase B）；孤儿页 0 / 失效链接 0；
- `ops_audit --strict`：0 error / 0 warning；`preflight_check.py` 通过。

## 7. Phase B：武功秘籍 / 敌方系统卡的自动准备器

实现文件：`scripts/auto_prepare.py`（由 `health_heal.py --smart` 调用的六部准备器）。

### 7.1 `martial_manual`

1. 真实人工输入优先：若存在 `deep-dive/inputs/martial-manuals.json`，直接 `manual build --input ... --strict`；通过则状态 `done`（正式完成）。
2. 否则确保 `martial-manual/manual-units.json`（缺则自动 `manual scan`）。
3. 候选门槛（通用规则，零书名专名）：标题 2–8 字；非人物/停用泛词/成语短语/叙事前缀；有功法命名特征（来自 `manual-taxonomy.json` 的 suffixes）；类型在武功能力单元集合；`confidence_score ≥ 0.75`；`facets.evidence == explicit_name` 且有原文短证。
4. 有合格候选：生成 `_forge/auto-drafts/martial-manuals.draft.json`（只保留原文短证与扫描字段，短证截到 ≤30 字），调用 `manual build` 生成 `manual-map.{html,json,md}`，再注入 `status=auto_draft` 与 `<!-- NSFORGE:AUTO_DRAFT -->`。
5. 无合格候选（如历史军镇样本 scans 全是人物/成语碎片）：只写 `manual-prep.{json,md}` 与 prepare-only 的 `manual-map.*` 自动草稿页，列出淘汰原因与补卡命令，**不生成任何秘籍内容**。
6. 自动准备包固定产物：`martial-manual/manual-prep.{json,md}`；模板：`assets/martial-manual-template.json`。

### 7.2 `enemy_system`

1. 真实敌方卡优先：若存在 `enemies/cards/*.json`，直接 `enemies aggregate --strict`；通过则状态 `done`。
2. 否则确保 `enemies/candidates.json`（缺则 `enemies scan`）。
3. 候选门槛：名字长度 2–10；不在 `enemy-taxonomy.json` 的 `extra_non_names`/`noise_phrases` 与本脚本泛称/副词/身体碎片停用表；`score ≥ 75`；有原文 `snippets`。
4. 对通过门槛的候选（最多 8 个）调用 `enemies prepare --names ...`，生成 `plan/selected.json`、`enemy-card.template.json`、`enemy-system.template.json`、子模板、`plan/evidence-pack.md`、`inputs/*`、`enemy-plan.md`、`prompt-enemy.md`。
5. 生成 `enemies/enemy-system.{json,html,md}` 自动草稿页（仅取证准备，列出选中候选/分数/证据入口/写卡步骤）与 `enemies/enemy-prep.{json,md}`；不写 `enemies/cards/*.json` / `system/*.json`，不伪造敌方结论。
6. 人工写卡后 `enemies aggregate <deep> --strict` 覆盖 `enemy-system.html/json`，标记消失即自动进阶为“已生成”。

### 7.3 已验证样例（2026-12-31 Phase B 回归）

- 《晚唐藩镇，天下第一节度使》（历史军镇）：`manual scan` 45 单元全部淘汰（人物名/成语/短语/低置信/无命名特征）→ martial_manual 仅准备自动草稿；敌方候选池 30 → 过滤泛称/低分后选 8 个历史人物/势力候选 → `enemies prepare` 成功；健康：22 已生成 + 5 自动草稿 + 1 不适用 + 0 缺失，孤儿页 0。
- 《让你氪金修仙，没让你包养女剑仙》（仙侠）：manual scan 45 单元筛出 8 个功法候选（潮汐诀/潮生诀/沧海诀/健体神功/战斗经/引气诀/归元真功/修魔功）→ `manual build` 自动草稿；敌方候选 30 过滤“霸肌/心里/络腮胡”等噪声后选 8 个候选 → prepare 成功；健康同样 22+5+1+0，孤儿页 0。

## 8. 边界与后续

- 自动草稿永远不能写 `human_confirmed`，也不得作为“全量完成”对外宣称；
- Phase B 只做到“自动准备候选/模板/证据包/草稿”，**不会自动生成正式秘籍卡或敌方卡**；没有证据的字段不补造；
- 通用规则层零专名：`heal-policy.json` 只保留模块/策略/字段规则；题材关键词只用于自动草稿的初始选择，且标注“需人工复核”；`auto_prepare.py` 的停用表只含通用成语/泛称/副词/身体碎片，不含任何书名或人物专名。
