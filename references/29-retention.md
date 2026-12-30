# 追读体检与自我进化（retention.py，v3.19 起）

> 目标：让读者**有兴趣续费、熬夜追读下去**。评分是体温计，不是文学裁判；最终以真实读者留存校准。

## 1. 为什么单独一层

`gate_audit` 管的是“别像 AI / 别崩设定”，`style-drift` 管的是“像不像对标文风”，`ledger` 管的是“账别算错”。这些全绿的书也可能没人追：主角整章挨问、零兑现、连续憋屈、只埋不收。追读体检单独成层，写前给目标、写后出体检卡、跨章记账、用真实数据调权。

> v3.20.3：`retention.py score` 自动刷新两处人看的文件：①项目根部 **`读者体验台账.md`** 只放总览表（走势、三画像续读分与弃读点、补偿债、分章链接）；②每章 **`chapters/第N章-*/读者体验.md`** 放该章完整读者体验（八项原文证据、三画像原话、修改动作、作者判定）。机器账本仍是 `world/retention-ledger.json`，单章体检卡仍是 `chapters/第N章-*/retention.md`。

## 2. 八项体检（每项 0–5 分，默认权重可进化）

| id | 检查项 | 默认权重 | 看什么 |
|---|---|---:|---|
| opening_hook | 开篇留存 | 0.12 | 前3句/前300字有没有冲突、异常、损失或强目标 |
| protagonist_agency | 主角主动性 | 0.16 | 主角有没有主动手/后手，还是全程被问被推 |
| payoff | 本章小兑现 | 0.18 | 小胜/打脸/拿到信息/资源/关系推进/解谜小答 |
| payoff_settlement | 爽点结算质量 | 0.12 | 有无见证；爽完是否被无条件掐灭 |
| pacing_pressure | 压力/憋屈节奏 | 0.10 | 压完有没有给一口气；连续憋屈报警 |
| old_question_recovery | 旧疑回收 | 0.10 | 回收/实质推进旧问号，还是只埋新坑 |
| chapter_end_hook | 章末钩子 | 0.14 | 钩型与强度；连续同型报警 |
| reading_cost | 读懂成本 | 0.08 | 账目/规则一致性、说明书段、转述负担 |

追读指数 = 加权百分制：**≥80 稳追｜65–79 可追｜50–64 危险｜<50 重写**。默认值在 `assets/retention-defaults.json`。

## 3. 文件与命令

项目内：
- `chapters/第N章-*/retention.auto.json`：自动信号（脚本算）。
- `chapters/第N章-*/retention-prompt.md`：给模型/人的冷读提示词（含正文与模板）。
- `chapters/第N章-*/retention.assessment.json`：人工/模型填的八项评估（脚本不自动生成结论）。
- `chapters/第N章-*/retention.json` / `retention.md`：合并后的体检卡。
- `world/retention-ledger.json`：单书追读账本（每章分数、红黄灯、作者判定、真实数据）。
- `world/retention-profile.json`：单书权重档（默认 v1 先验；可校准/回滚）。
- `world/retention-actual.json`：导入的真实读者数据。
- 跨书：`<novel-direction-knowledge>/retention/rules.json`（候选/已晋升/历史）。

命令：

```powershell
$S = "<novel-style-forge>\scripts"
python -X utf8 "$S\retention.py" auto      "<项目>" 4
python -X utf8 "$S\retention.py" doctor    "<项目>" 4
# 按 retention-prompt.md 填 retention.assessment.json 后：
python -X utf8 "$S\retention.py" score     "<项目>" 4 [--strict]
python -X utf8 "$S\retention.py" feedback  "<项目>" 4 --verdict keep|rewrite [--item payoff] [--note "..."]
python -X utf8 "$S\retention.py" feedback  "<项目>" 4 --misreport --item payoff --note "误报原因"
python -X utf8 "$S\retention.py" import    "<项目>" "<番茄后台导出.csv>"
python -X utf8 "$S\retention.py" calibrate "<项目>" [--apply] [--rollback <备份>]
python -X utf8 "$S\retention.py" evolve    "<项目1>" "<项目2>" "<项目3>" [--kb <知识库>] [--apply] [--confirm]
python -X utf8 "$S\retention.py" evolve    --kb <知识库> --rollback-version 0 --confirm
```

写前/写后接入：
- `forge_assist.py brief` 自动带「6.5 本章追读目标」：细纲章型/事件/计划钩子、上章追读分与红黄灯、补偿债提醒。
- `forge_assist.py qa` 自动多出「5. 追读体检」并把 P0 计入“改哪几处”；无评估时只出自动草稿并按提示先填 assessment。
- `forge_assist.py drift` 末尾附「追读漂移」表（不参与文风 ✓/✗ 判定）。
- `chapter_commit.py commit` 把追读摘要记进 `commit.json`；快照/回滚包含追读账本与权重档。

## 4. 红黄灯

自动/派生：
- `ZERO_PAYOFF_PASSIVE`（P0）：整章被动（agency≤1）且零兑现（payoff≤1）。
- `NO_END_HOOK`（P0）：章末钩子≤1。
- `OPENING_FLAT`（P1）：开篇留存≤1。
- `PAYOFF_CLAMPED`（P1）：兑现≥3 但结算≤1（视为未兑现）。
- `COMPENSATION_MISSED`（P1）：上章欠补偿债，本章兑现仍≤2。
- `NO_RECOVERY_STREAK` / `ZERO_PAYOFF_STREAK`（P1）：连续两章只埋不收 / 零兑现。
- `LOW_PAYOFF_STREAK`（P1）：连续两章兑现≤2（没有可出口气的波峰）——爽点密度不足；下一章必须给一次明确小兑现/打脸/拿到资源，并把结算写在场面上。
- `SAME_HOOK_STREAK`（P1）：连续三章同一钩型。
- `READING_COST_HIGH`（P1）：读懂成本≤2 且有规则冲突/账本不一致。
- `AUTO_LEDGER_MISMATCH`（P0）：`ledger.py reconcile` 对不上。

评估显式（`retention.assessment.json.flags`）：`RULE_CONTRADICTION` 等语义型硬伤由人或模型引原文证据填；脚本不猜语义。

补偿债：本章 payoff≤1 → 记入追读账本 `compensation_due=true`，下一章 `brief` 会强制提醒补一次明确小兑现。

## 5. 三画像冷读

`assets/retention-defaults.json.personas`：老书虫 / 番茄爽文党 / 养书党。各自给 0–10 续读分、弃读点、一句话吐槽（引≤30字原文）。要求 AI/脚本不能自提分：评估必须引原文证据；没有评估时只出草稿并标 `自动草稿（未冷读）`。

## 6. 自我进化（门禁）

1. **单书自适应** `calibrate`：需要 **≥8 章**同时有评估分与真实读者指标（优先追读率，其次读完率/平均时长/收益）。用 Spearman 相关算每项与真实指标的关系，按 `先验权重 × (0.6+相关)` 调权（负相关/低相关给 0.35 降权因子），写 `world/retention-profile.json` 新版本并备份；低相关项（<0.1）列为降权/退休候选。样本不足只提示，不硬调。`--rollback` 可恢复。
2. **跨书规则库** `evolve`：从各书追踪账本抽规则证据（条件→动作，零专名）。同一条规则在 **≥3 本书**复现（自定义新检查项 ≥3 章次出现）才 `status=ready`；`--apply` 只写候选；晋升必须显式 `--confirm`，写版本号 + hash + 证据章 + `history/rules-v<n>.json` 备份；`--rollback-version` 可回滚。
3. **误报/新项**：`feedback --misreport` 写 `_forge/feedback.jsonl`（`retention_misreport`）与账本 `feedback`；评估里的自定义 flag code 会在 `evolve` 里聚成 `CUSTOM-*` 新检查项候选，≥3 章次才 ready。
4. **防跑偏**：AI 不能自提分；规则不能静默上线；晋升三道门 = 证据达标 + 人工 `--confirm` + 版本可回滚；评分是体温计，最终拿真实读者留存校准。

## 7. 边界

- 自动信号只是线索（关键词/位置/字频/重复短语），不是判断；结论必须落评估卡 + 原文证据。
- 没有真实读者数据时，权重保持先验；模拟读者分与作者判定只作参考，不冒充平台数据。
- 不替作者改文；`edits` 只给最小改法，回修与否由作者拍板。
- 真实数据 CSV 表头支持：`章节/章号` + `读完率/追读率/平均阅读时长/订阅收益`（带%自动转小数）。