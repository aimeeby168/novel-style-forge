# 31 · 物价与交易拆解（拆解侧 P1 · Economy Atlas）

> 作用：从对标小说自动抽取货币单位、价格/工价、收入、交易候选、债务赊账与购买力，作为拆解侧经济层线索；给写作侧 `30-economy.md`（价格表 + 记账）提供可迁移的结构参考。通用规则零专名，支持自识别与人工卡覆盖。

## 1. 命令

```bash
# 扫描：输出 <deep-dive>/economy/economy-map.json、economy-map.md、economy.html、economy-brief.md、prices.json、transactions.jsonl
python -X utf8 scripts/deep_dive.py economy scan <源txt或目录> --out <deep-dive目录>

# 查询：按章/关键词/单位筛选价格、交易、债务
python -X utf8 scripts/deep_dive.py economy query <deep-dive目录> --chapter 12 --q 药 --unit 文
```

也支持直接调用 `scripts/economy_atlas.py scan/query`。

## 2. 抽取字段

| 区块 | 说明 |
|---|---|
| `currencies` | 货币单位、出现次数、首末章、例证、`auto_discovered`（本书自动发现） |
| `prices` | 价格/工钱条目：`name/category/value/min/max/unit/count/chapters/examples/confidence/source`；跨章中位数 + 区间 |
| `incomes` | 工钱/收入子集（category=wage 或 kind=income） |
| `transactions` | 交易候选流水：章节、方向（income/expense/repay/borrow/quote）、金额、摘要、角色、置信 |
| `debts` | 赊账/欠账/还账线索 |
| `purchasing_power` | 同单位下“1 份工钱≈可买几份某价”或“1 份某价≈几份工钱” |
| `misc_amounts` | 未抽出具名事项的金额统计，不进入价格表 |
| `notes` | 缺口与边界说明 |

## 3. 通用词表与自识别

- 词表：`assets/economy-taxonomy.json`（零专名）：货币单位/别名、价格类别（药品/食物/工钱/赋税/债务/修炼资源/住宿出行/其他）、交易线索、数量后缀、常见名词后缀、歧义线索排除表。
- 自识别未知货币单位：数字 + `币/晶/石` 类单位，跨 ≥2 章、≥3 次且句含交易语境，写入 `<deep-dive>/economy/taxonomy-local.json`（本书层）。
- 歧义过滤：`块/两/钱/文` 结合后文与语境判定，避免把“一块石头/三两个/时候不早”等当金额；`面/房/车/丹/散` 等歧义词做短语排除。
- 自识别新类别（可扩展）：可在 `taxonomy-local.json` 追加 `categories` 词表，下一轮扫描生效；跨书复现后再考虑晋升到 `assets/economy-learned.json`。

## 4. 人工卡覆盖

模板：`economy/cards/economy-card.template.json`，复制为 `economy/cards/*.json` 填写 `name/category/value/unit/chapter/note`；`name+unit` 与自动条目相同时覆盖，`source=manual_card`、`confidence=manual`。

## 5. 模块接入

- `assets/module-registry.json`：注册 `economy` 模块，总入口/健康检查自动识别。
- `scripts/report_policy.py`：`economy` 模块“学与不学 + 版权红线”，`deep_dive.py policy` 自动注入 HTML。
- `scripts/entity_index.py`：价格条目以 `price_item` 类型并入统一实体索引。
- `scripts/coach.py`：`write-brief` 增加「7.5 物价与交易（economy）」。
- `scripts/health_report.py`：按注册表自动跟踪模块存在/缺失/孤儿页。

## 6. 边界

- 自动抽取是候选线索，不等于原文定论；成交/欠账状态需人工卡或回原文核对。
- 跨章价格可能随剧情/地域变动，`prices` 已保留 `min~max`、`chapters` 与 `examples`，不要只看中位数。
- P1 只做单书抽取与展示；跨书价格基准库、通胀/汇率换算与可视化看板留 P2。