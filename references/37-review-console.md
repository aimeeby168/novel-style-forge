# 37 · 人工复核台（review_ui.py，v3.25.0）

## 定位

`auto_confirm.py` 的门下省审官院会把低置信/证据不足候选放进 `_forge/review-queue.json`。  
`review_ui.py` 把队列变成**可筛选、可标记、可导出、可回写**的本地单文件 HTML 复核台，解决“109 条待复核只能看 Markdown/JSON”的问题。

- 不修改任何模块原始产物
- 不冒充 `human_confirmed`
- 不覆盖 `auto_confirm` 的历史报告
- 决策只追加写入 `_forge/feedback.jsonl`，供后续 `evolve.py` / 模块反馈学习读取

## 命令

```bash
# 1) 生成交互复核台（auto_confirm.py run 结束后会自动生成）
python -X utf8 scripts/review_ui.py build "<项目目录或 deep-dive>"

# 2) 浏览器打开 _forge/review.html，标记后导出 review-decisions.json

# 3) 先预览将要写回什么（不写文件）
python -X utf8 scripts/review_ui.py apply "<项目目录>" --input review-decisions.json --dry-run

# 4) 幂等写回 feedback.jsonl
python -X utf8 scripts/review_ui.py apply "<项目目录>" --input review-decisions.json

# 可选：写回后重跑 auto_confirm 刷新复核队列
python -X utf8 scripts/review_ui.py apply "<项目目录>" --input review-decisions.json --rerun-auto

# 查看复核台 / 最近写回摘要
python -X utf8 scripts/review_ui.py status "<项目目录>"
```

退出码：`0` 成功；`2` 缺少队列/参数/文件错误；`1` 其他异常。

## 复核台功能

`_forge/review.html` 为自包含单文件（HTML5 + CSS3 + JS，无外部依赖）：

- 顶部统计：待复核 / 已处理 / 通过 / 驳回 / 改名 / 合并 / 不确定
- 搜索：对象 / 原因 / 建议 / 证据 / 规则 ID
- 筛选：模块胶囊、优先级（高/中/低）、状态（未处理/已处理）
- 卡片信息：对象、模块·kind、置信度、原因、建议动作、规则 ID + 版本、证据 path / 章节 / 引文
- 操作：`👍 通过`、`⛔ 驳回`、`✏️ 改名`（需填新名）、`🔗 合并`（需填目标名）、`❓ 不确定`、备注、`↺ 清除`
- 决策保存在浏览器 `localStorage`（key 带项目路径），刷新不丢
- 底部：导入决策 JSON、清空本地决策、导出 `review-decisions.json`

导出格式：

```json
{
  "schema": "novel-style-forge/review-decisions@1",
  "project": "项目路径",
  "exported_at": "...",
  "queue_generated_at": "...",
  "decisions": [
    {"id": "ad-xxxxxxxx", "module": "world", "kind": "faction_normalize",
     "target": "张简会", "action": "rename", "new_name": "新名称",
     "note": "备注", "decided_at": "..."}
  ]
}
```

## apply 的写回规则

| 复核动作 | feedback.jsonl 的 kind | value |
|---|---|---|
| `approve` 通过 | `accept` | 空 |
| `reject` 驳回 | `reject` | 空 |
| `rename` 改名 | `rename` | 新名称 |
| `merge` 合并 | `merge` | 合并到目标名 |
| `uncertain` 不确定 | `note` | 空 |

- 每条 feedback 记录带 `source=review_ui`、`review_id`、`review_action`、`target`、`module`、`reason`、`note`、`decided_at`；
- `_forge/review-applied.json` 保存已写回 key（`id|kind|value`），同一决策重复 apply 自动跳过（幂等）；
- 每次写回追加 `_forge/review-decisions.jsonl`（审计留痕），并刷新 `_forge/review-results.json` 汇总；
- 未知 id（队列刷新后消失）会被忽略并记录在 `unknown_ids`；
- 改名/合并缺 `new_name` 会跳过并在 `skipped` 中报告。

## 注意

1. 写回 feedback 后，需要重跑相关模块（`pipeline.py run <源> --project <项目> --only <模块> --force`）或对应自动确认/学习流程，反馈才会体现在新产物中。
2. 本地 HTML 不能直接写项目文件，这是浏览器安全限制；因此设计为“导出 JSON → CLI apply”。
3. 100 条以上队列建议先用模块胶囊和优先级筛选，批量处理高优先级后再处理低优先级。
4. `review.html` 位于 `_forge/`，属于运维页面，不计入健康孤儿页。
