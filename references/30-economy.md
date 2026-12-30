# 30 · 物价与记账（经济层 P0）

> 作用：让写作侧“价格表 + 资金流水 + 余额”有唯一事实源，防止钱凭空出现、价格前后漂移、待定价格直接写进正文。

## 1. 三个文件

| 层 | 文件 | 说明 |
|---|---|---|
| 价格基准层 | `world/prices.json` | schema v2；每条价格含 `id/name/category/value/unit/status/region/period/source`，可选 `price_min/price_max`、`ledger_var` |
| 交易流水层 | `world/economy-journal.jsonl` | 第一行 `type=meta`（账户、opening、派生账户）；其余每行一笔交易，append-only |
| 余额与负债层 | `world/economy-balances.json` | 自动生成，不手改；改流水后重跑 `economy_check.py balances <项目> --write` |

`world/ledger.json` 仍管时间线/事件时钟/剧情变量；其中 `cash/debt_last_month/debt_this_month/debt_total` 由经济层流水反算后与之对账，两边不一致报 ERROR。

## 2. prices.json v2 字段

- `status`: `已定`（单值）/ `区间`（`price_min~price_max`）/ `待定`（正文不得写成确定数字）
- `category`: 药品 / 工钱 / 食物 / 赋税 / 账务 / 赊账规则 / 修炼资源等
- `unit`: 统一写清 `文/副`、`文/月`、`文`，避免“文、两、贯”混用
- `ledger_var`: 只有账户/账务类价格才填，必须能在 `ledger.json.variables` 找到
- 旧字段 `value` 保持兼容；`economy_check.py` 同时识别 `price` 与 `value`

## 3. 流水记录格式

```json
{
  "id": "tx_0001",
  "chapter": 1,
  "day_index": 1,
  "type": "income",
  "actor": "hero",
  "counterparty": "册房/禄爷",
  "item_id": "p_wage_10d",
  "qty": 1,
  "unit_price": 100,
  "amount": 100,
  "settlement": "cash",
  "deal_status": "成交",
  "postings": [{"account": "cash", "delta": 100}],
  "evidence": "第1章 十天的钱一百文",
  "note": "禄爷发还十天工钱一百文"
}
```

- `deal_status`: `成交 / 未成交 / 仅询价 / 记录`；非成交流水不得有非零 `postings`
- `settlement`: `cash / credit / loan / repay / barter / transfer / other`
- `postings`: 每个账户一行 `{account, delta}`；账户在 meta.accounts 里定义
- `qty × unit_price = amount`；`item_id` 引用 `prices.json` 且成交时不得用待定价格

## 4. 校验规则

`python -X utf8 scripts/economy_check.py check <项目> [--chapter N] [--strict]`

- ERROR（默认阻断）：JSON 解析错、重复 id、账户未定义、成交流水缺金额、`qty × unit_price != amount`、引用不存在的 `item_id`、成交使用待定价格、单价与已定价格表不一致/超出区间、账户余额低于下限、与 `ledger.json` 变量不一致
- WARN（默认只提示）：缺 category、未登记正文金额、正文“手里就 N 文”与流水余额不一致等
- `--strict` 时 WARN 也返回 1

## 5. 写作流集成

- `forge_assist.py brief <项目> --chapter N`：在账本状态条后输出「1.6 物价与账本（经济层）」：截至上一章的余额/欠账、常引价格、待定价格、最近流水
- `forge_assist.py qa <项目> N`：输出「3.5 物价与记账（经济层）」，ERROR/WARN 计入“改哪几处”
- `chapter_commit.py commit <项目> --chapter N --patch patch.json`：
  - 提交前预检经济层；有 ERROR 且未 `--force` 直接中止
  - patch 可带 `"economy_transactions": [...]`，提交时追加进 `world/economy-journal.jsonl` 并重算 `world/economy-balances.json`
  - 快照/回滚包含 `world/prices.json`、`world/economy-journal.jsonl`、`world/economy-balances.json`
  - `commit.json.economy` 记录本次新增流水数、ERROR/WARN、是否 forced、余额

## 6. 边界

- `economy-balances.json.summary` 只汇总基础账户；`derived_accounts`（如 `debt_total=上月+本月`）不重复计入负债/净资产（v3.20.1 修复）。
- 钱之外的天数/工天/序数/干支/相对日核对由 `number_audit.py` 负责，见 `references/31-number-audit.md`；每章 `qa` 第 3.6 节自动跑。

- P0 只做单币种/单账户线性流水；多币种换算、地区差价、通胀系数、跨书价格基准库放 P1/P2
- 不自动改 `world/ledger.json`：流水和 ledger 变量必须人工/patch 两边同步，校验器负责发现不一致
- 待定价格只能“登记为待定”，不能自动编造数字
