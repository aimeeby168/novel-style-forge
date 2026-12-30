# 04 · 长篇连续性、双时间线与因果链

## 0. 原则：文件是唯一真相源

不要依赖聊天上下文记设定。每章写前从文件加载，写后把变化写回文件：

- `roles/roles.json`：角色内核 + 当前状态 + 关系
- `world/continuity.json`：时间线、伏笔、物品、地点、事实、章节摘要
- `style/*`：文风规则、底色、样本、自动指纹
- `outline/*`：卷纲与章节 brief
- `chapters/第N章-标题/`：`brief.md`、`正文.md`、`audit.md`、`提交记录.md`（可选）

## 1. 三层信息

| 层 | 含义 | 存在哪里 |
|---|---|---|
| **作者真相** | 故事里实际发生了什么、幕后真相 | `continuity.facts` + `chapter_summaries` |
| **读者已知** | 读者读到哪一步、以为是什么 | `facts.reader_knows` + 章节正文 |
| **角色已知** | 每个角色知道/怀疑/误信什么 | `roles.json.state` + `facts.known_by` |

> 三种信息绝不能混。最常见的崩坏是：角色说出了他不可能知道的事；或者读者已经知道的秘密，叙述还当成悬念。

## 2. `continuity.json` 字段

### timeline

```json
{"id":"T001","chapter":1,"time":"故事内时间","event":"发生了什么事","status":"active"}
```

### foreshadowing

```json
{
  "id":"F001",
  "planted_chapter":1,
  "clue":"埋了什么线索（作者视角）",
  "payoff_chapter":null,
  "payoff_plan":"预期怎么回收",
  "status":"open",
  "notes":""
}
```

状态：`open`（已埋未收）→ `paid_off`（已回收，必须填 `payoff_chapter`）；`open_planned`（计划中未埋）；`dropped`（明确放弃，写明原因）。`open` 超过 20 章会触发 `check-state` 警告。

### items

```json
{"id":"I001","name":"物品","holder":"角色id / none / unknown / lost / scene","location":"","state":"物品当前状态"}
```

### facts

```json
{
  "id":"K001",
  "fact":"事实内容（作者真相）",
  "known_by":["role_id"],
  "reader_knows":true,
  "introduced_chapter":1,
  "notes":""
}
```

### chapter_summaries

```json
{
  "chapter":1,
  "summary":"本章 50–120 字摘要",
  "new_facts":["K001"],
  "state_changes":["角色A从怀疑转为确认K001","角色B失去I001"],
  "foreshadowing_in":["F001"],
  "foreshadowing_out":[]
}
```

> 不要写太长的章节摘要；只记“如果后面忘了会出问题”的信息。

## 3. 标准章节生命周期

1. **写前加载**：`style-soul.md` → `style-guide.md` → 上一章结尾 → 相关角色 state → 相关 facts / foreshadowing / items。
2. **写 brief**：填写 `chapters/第N章-标题/brief.md`。没有 brief 不写正文。
3. **写正文**：按场景节拍推进；不新增 brief 中没有的关键事件（除非先改 brief 并记录原因）。
4. **脚本审计**：`audit` 查表层漂移、套路短语、情绪标签、禁用词、称呼规则。
5. **语义复核**：按审计报告里的清单逐项检查底色、角色选择、声线、连续性。
6. **修稿**：先处理 P0 禁用项，再处理 P1 情绪说破/套路，最后看漂移分；不要为降分破坏语义。
7. **提交状态**：把本章新增事实、伏笔、物品、角色状态写回 `roles.json` 与 `continuity.json`，更新 `current_chapter`，追加 `chapter_summaries`。
8. **再检查**：`check-state` 无错误，警告逐条确认；`audit --strict` 无高风险再进入下一章。

## 4. 因果链五问

每章写完，对核心事件过一遍：

1. **触发**：这件事为什么现在发生？前因是什么？
2. **动机**：角色为什么必须行动？不行动会失去什么？
3. **选择**：以他的信念/创伤/防御方式，这个选择可信吗？有没有更省事但不属于他的选项？
4. **结果**：他的行动造成了什么可见后果？谁受影响？
5. **代价**：他付出了什么？关系/资源/信息/自我认知发生了什么变化？

> 五问里有两问答不上来，说明这章可能只是“事情发生了”，不是人物驱动的戏。

## 5. 连续性检查清单

- [ ] 时间：上一章到现在过了多久？伤口、路程、通讯是否合理？
- [ ] 地点：角色怎么到这里的？门/车/路费/通行许可有没有交代？
- [ ] 物品：谁拿着？上一章丢了吗？损坏了吗？
- [ ] 信息：角色知道的事，来源是什么？读者知道的事，角色是否不该知道？
- [ ] 称呼：叙述是否误用了全名？角色之间的称呼是否随关系变化？
- [ ] 能力/规则：有没有为了本章方便，临时新增能力或打破已建立的规则？
- [ ] 伏笔：本章是否该回收/推进某条 open 伏笔？有没有无意中提前揭底？

## 6. 检查与回滚

```powershell
python -X utf8 <skill_dir>/scripts/style_forge.py check-state <项目目录>
```

- 批量修改状态文件前，先复制一份 `continuity.json.bak` 或使用 git 提交；改坏了可回滚。
- 不要删除旧章节摘要；如设定变更，新增 `notes` 说明“从第 X 章起改为……”，保留历史。 
- 如果某章写崩：保留 `正文.md` 原件为 `正文.draft.md`，重写后对比，确认状态文件没有残留错误记录。

## 7. v2：章节提交、状态入口、伏笔矩阵、情感弧线与本地检索

### 7.1 文件分层

- `status.md`：项目唯一入口。由 `chapter_commit.py` 生成，不手改；显示当前章节、核心资产计数、超期伏笔、最近提交、下一步。
- `world/foreshadowing-matrix.md`：伏笔矩阵（id / 埋设章 / 线索 / 预期回收 / 实际回收 / 状态 / 已埋章数 / 备注）。
- `world/emotional-arcs.md`：角色情感弧线（角色 / 章节 / 情绪 / 强度 / 触发事件 / 备注）。
- `chapters/第N章-标题/commit.json`：提交记录（正文字数、sha256、门禁结果、一致性状态、patch 统计、快照目录）。
- `.forge/commits/<时间戳>-chNNN/`：提交前快照（`roles.json`、`continuity.json`、`terminology.json`、报告）。
- `.forge/backups/<时间戳>/`：通用文件备份（`manifest.json` 记录原路径、sha256、时间）。
- `.forge/index.sqlite`：本地检索索引，可随时重建，不参与提交。

### 7.2 提交流程

1. 先完成 `gate_audit.py` 与 `consistency.json`；`gate.json` 的 `overall` 为 `PASS/WARN` 才允许提交（`FAIL/PENDING_MANUAL/MISSING` 默认阻断；`--force` 可强制但会记录 `forced=true`）。
2. 准备 patch JSON（只写真实变化）：
   - `role_updates`：`state` 支持 `knows_add` / `knows_remove`（同理 `suspects_add`、`misbelieves_add`）；`relationship_updates` 合并关系；`emotional_arc` 追加弧线点；`change_log` 追加变更。
   - `facts_add` / `facts_updates`、`foreshadowing_add` / `foreshadowing_updates`、`timeline_add`、`items_add` / `items_updates`。
   - `chapter_summary`：按 `chapter` 覆盖或追加章节摘要，并更新 `current_chapter`。
3. 运行 `chapter_commit.py commit <项目> --chapter N --patch patch.json`；脚本先快照，再应用 patch，最后刷新 `status.md`、矩阵、情感弧线。
4. 提交后重跑 `search_index.py index` 与 `style_forge.py check-state`。

### 7.3 回滚与备份

```powershell
# 回滚某章最近一次提交快照（恢复 roles/continuity/terminology/status）
python -X utf8 "$S\chapter_commit.py" rollback "<项目>" --chapter 1

# 备份任意文件（如改稿前）
python -X utf8 "$S\chapter_commit.py" backup "<项目>" "<文件>"
# 按 backup_id 恢复（默认回原路径，可用 --to 另存）
python -X utf8 "$S\chapter_commit.py" restore "<项目>" --id "<backup_id>" --to "<另存路径>"
```

- 回滚只恢复状态文件和报告，**不会回滚正文与 `commit.json`**；回滚后请重新审计并再次提交。
- 提交失败（如 patch 角色 id 不存在）不会留下可用快照；修正 patch 后重跑。

### 7.4 术语/称谓表 `world/terminology.json`

```json
{
  "terms": [
    {"canonical": "谭小商", "variants": ["谭小尚"], "forbidden": ["谭小伤"], "notes": "正式名，仅正式场合使用"}
  ]
}
```

- `gate_audit.py` 门禁 A 会检查：正文出现 `forbidden` → 错误；出现 `variants` → 提醒；统一写法计入报告。
- 角色常用称呼与全名规则仍在 `roles.json` 的 `address_policy`；二者冲突时以 `roles.json` 的 `name_rules` 与用户最新确认的称呼规则为准，并同步修复 terminology。

### 7.5 情感弧线

- `roles.json` 每个角色有 `state.emotion`（当前情绪与强度）与 `emotional_arc` 数组；每次提交用 `role_updates.emotional_arc` 追加一个点。
- 写前读 `world/emotional-arcs.md`，检查：情绪是否有来路、强度是否连续、有没有上一章还在暴怒下一章突然无所谓。
- 门禁六项一致性里的 `emotion_relationship` 与情感弧线互相校验。

### 7.6 本地检索（`search_index.py`）

```powershell
python -X utf8 "$S\search_index.py" index "<项目>"
python -X utf8 "$S\search_index.py" search "<项目>" "阿青 雨夜 地契" --top 5
```

- 中文按二元组切分，英文/数字按词切分；SQLite 存储 `docs` 与 `postings`，简化 TF-IDF/BM25 打分，原文精确短语有加权。
- 检索范围：章节正文（约 600 字分块）、角色卡、事实、伏笔、物品、章节摘要、文风 DNA、作者底色、伏笔矩阵、情感弧线。
- 索引文件在 `.forge/index.sqlite`；正文大改或提交后重建。不要在索引里手改内容。

### 7.7 账本（`ledger.py`，v3.17 起）

- 文件：`world/ledger.json`（`schema=novel-style-forge/ledger@1`），唯一事实源；不需要数据库。
- 结构：`calendar`（era/day_index/label/time/chapter）、`days`（每天对应哪章）、`variables`（数值 + `history` before/change/after/why + `derived_from` + `patterns`）、`clocks`（start_day/span_days/due_day/due_time/status）、`limits`（limit/used/day_index）、`holders`（item/holder/since_chapter）。
- `ledger.py check`：变量链式算术守恒、value==最后一条 after、derived_from 合计、倒计时 due=start+span、过期未结 WARN、limit 超限 ERROR、跨日未归零 WARN、owner/holder 必须是 roles.json 角色 id。
- `chapter_commit` 的 patch 新增 `ledger_day / ledger_days_add / ledger_var_deltas / ledger_var_set / ledger_vars_add / ledger_clocks_add / ledger_clocks_updates / ledger_limits_add / ledger_limits_updates / ledger_holders_set`；快照与 rollback 都含 `ledger.json`。
- `reconcile` 只对挂了 `patterns` 的变量做数值比对（正则取第 1 组，支持中文数字），其余数字列清单人工过目——不要把所有“一百文”都当成本人现钱。
