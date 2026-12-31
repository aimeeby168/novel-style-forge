# 39 · 跨模块一致性审计（consistency_audit.py，v3.25.0）

## 定位

现有健康检查看“页面有没有、链不链得上”，运行审计看“模块跑没跑成功、产物契约对不对”。  
`consistency_audit.py` 补第三层：**把跨模块数据放在同一张表上，找互相矛盾的地方**。

输出：

```text
<deep-dive>/consistency/consistency-report.json
<deep-dive>/consistency/consistency-report.md
<deep-dive>/consistency/consistency-report.html
```

## 命令

```bash
python -X utf8 scripts/consistency_audit.py check "<项目目录或 deep-dive>" --strict
python -X utf8 scripts/consistency_audit.py check "<项目目录>" --out <输出目录> --no-write
```

退出码：

- `0`：无 error（warning/info 不阻断；`--strict` 也只把 error 当失败）
- `1`：存在 error 且 `--strict`
- `2`：项目/book-map 缺失或参数错误

## 10 项检查

| 检查 ID | 级别 | 说明 |
|---|---|---|
| `CHAPTER_OUT_OF_RANGE` | error | timeline / plot / characters / economy / world / martial / identity / manual-units / enemy-system 中章节号字段 > 全书章节数或 < 0（0 视为未知占位，不报错） |
| `SUMMARY_CHAPTERS_MISMATCH` | warning | 模块 `summary.chapters` 与 `book-map.summary.chapters` 不一致 |
| `DUPLICATE_CHAPTER_NO` | info | `book-map.chapters` 章节号重复（原书数据特征；聚合为 1 条，附样例） |
| `WORLD_RELATION_ENDPOINT_MISSING` | warning | `world-map.relations` 的 source/target 不在 world 地点/势力表 |
| `CHAR_RELATION_ENDPOINT_MISSING` | warning | `characters/relationships.json` 的 `source_name`/`target_name` 不在统一实体索引/人物表 |
| `MARTIAL_FACTION_MISSING` | warning | `martial-map.arts[].faction_name` 不在世界/实体图谱 |
| `IDENTITY_CHARACTER_MISSING` | warning | `identity-map.characters` 人物不在实体索引/人物表 |
| `ENEMY_SELECTED_MISSING` | warning | `enemy-system.json` 的 selected 不在实体索引/敌方候选表 |
| `MANUAL_TITLE_MISSING` | warning | `manual-map.json` 的秘籍标题不在 manual-units/实体索引 |
| `SAME_NAME_MULTI_TYPE` | info | 实体索引 same_name 同名多类型（只提示，不阻断） |

## 接入既有流程

1. `pipeline.py` 收尾：`deep_dive.py index` → `consistency_audit.py check --strict` → `ops_audit.py audit --strict`；  
   `pipeline-state.json.post` 记录 `consistency_exit_code` 与 `_post_consistency` 日志。
2. `ops_audit.py`：读取 `consistency/consistency-report.json`，在 `summary.consistency` 输出摘要；  
   - 有 error → 追加 `CONSISTENCY_ERRORS` error；
   - 有 warning → 追加 `CONSISTENCY_WARNINGS` warning；
   - 报告 JSON 无法解析 → `CONSISTENCY_JSON_INVALID` error。
3. `project_space.scan_links`：把 `consistency/` 与 `audit/`、`_forge/` 一样视为运维页，不计入孤儿页。

## 样例回归（2026-12-31）

- 《晚唐藩镇，天下第一节度使》：10 项检查，error 0 / warning 0 / info 2（重复章号 2 组 + 同名多类型 30 组）；`ops_audit --strict` 0 error / 0 warning；孤儿页 0。
- 《让你氪金修仙，没让你包养女剑仙》：10 项检查，error 0 / warning 0 / info 2（重复章号 54 组 + 同名多类型 51 组）；`ops_audit --strict` 0 error（余下 22 warning 为旧产物版本变更提示）；孤儿页 0。

## 边界

- 这是规则+实体名的**确定性**一致性审计，不做语义推理；同名不同人、别名未合并等可能只报 info 或不报；
- 章节号 0 是拆解脚本给“未知章节/手工卡”的占位，不视为错误；
- 重复章号来自原书标题重复，归为 info；需要人工核对时看报告中的样例；
- 只读已有 JSON 产物，不改任何模块数据。
