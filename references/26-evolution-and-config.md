# 26 · 去硬编码、单书画像与反馈进化（v3.14）

> 目标：通用脚本/资产不写死任何单书专名；能自动识别的自动识别；人工确认后能沉淀回项目词表；全局资产改动必须显式晋升。

## 1. 三层原则

| 层 | 放什么 | 例子 | 规则 |
|---|---|---|---|
| 红线固定（代码） | 引文≤30字、证据句≤84字、缺失写“原文未提及”、不编造设定、版权红线 | `report_policy.py`、`evidence_pack.py` | 不随书变化 |
| 可配置外置（assets） | 停用词、后缀、字段线索、题材包、平台快照、模块注册表、策略默认 | `assets/enemy-taxonomy.json`、`module-registry.json`、`platform-profiles/tomato/2026-12.json` | 跨书通用；只放跨题材词 |
| 自动识别 + 反馈（项目） | 单书 `book-profile.json`、`book-lexicon.json`、`feedback.jsonl`、`proposals.json` | `<deep-dive>/_forge/` | 单书隔离；不自动改全局 |

## 2. 配置加载顺序（低 → 高）

1. `assets/policy-defaults.json`（全局默认策略）
2. `assets/style-thresholds.json`（题材覆盖，由 `style_thresholds.resolve` 处理）
3. `assets/platform-profiles/<platform>/<YYYY-MM>.json`（平台快照，带 `effective_date/checked_at`）
4. `<deep-dive>/_forge/book-profile.json`（自动识别：章节/题材/主角/主题/命名）
5. `<deep-dive>/_forge/book-lexicon.json`（人工确认：blacklist / whitelist / aliases / extra_places / extra_factions）

模块使用示例：

- `world_atlas.apply_book_lexicon(deep)` 在扫描开始时叠加单书白名单/黑名单；通用资产里不再写书专属地名/势力名。
- `health_report.py` 模块状态、依赖、重跑顺序与页面底部导航从 `assets/module-registry.json` 读取；`entity_index.py` 卡片、类型标签、子链接也读同一份注册表。
- `deep_dive.py themes` 先读 `book-profile.json` 与 `tags/tag-profile.json`，自动启用 general 主题与命中的题材包（medicine/rural 等）。

## 3. 自适应章节解析

`scripts/text_structure.py` 支持并自动打分选择：

- `第N章 / 第N回 / 第N节 / 第N卷 / 第N篇`（阿拉伯数字或中文数字，含大写/“两”）
- `Chapter N`
- 返回 `id / label / pattern / flags / matches / confidence / samples`

调用方：
- `writing_dna.split_chapters`（以及 `book_scan.load_book`）→ `[{"title","text"}]`
- `identity_atlas._split_chapters` → `[(chapter_no, title, text)]`

## 4. 单书画像（`book_profile.py` / `deep_dive.py profile`）

```bash
python -X utf8 scripts/deep_dive.py profile "源小说.txt" --deep-dive "<项目>/deep-dive"
```

输出 `<deep-dive>/_forge/book-profile.json`：

```json
{
  "chapter_pattern": {"id": "cn_chapter_all", "matches": 633, "confidence": 1.0},
  "genre": {"id": "urban_realism", "name": "都市修真", "source": "tag-profile"},
  "platform": {"id": "tomato", "effective_date": "2026-12-01", "checked_at": "2026-12-29"},
  "protagonist_candidates": [{"name": "..."}],
  "naming_cues": {"address_forms": [], "top_surnames": [], "nickname_patterns": []},
  "theme_candidates": [{"id": "medicine", "hits": 120}],
  "source_relative_mode": "project-relative"
}
```

自动结果只是最佳猜测，可直接编辑该 JSON 或在后续 `learn` 中修正。

## 5. 反馈闭环（`evolve.py` / `deep_dive.py learn`）

```bash
# 记录人工判断（每行一条 JSONL）
python -X utf8 scripts/deep_dive.py learn record "<deep-dive>" --kind reject --module enemies --target "噪声名"
python -X utf8 scripts/deep_dive.py learn record "<deep-dive>" --kind rename --module world --target "旧名" --value "新名"

# 查看统计 / 按反馈重排候选
python -X utf8 scripts/deep_dive.py learn stats "<deep-dive>"
python -X utf8 scripts/deep_dive.py learn rank "<deep-dive>" --candidates "<candidates.json>"

# 生成提议（不动任何资产）→ 看差异 → 只晋升到本书（自动备份）
python -X utf8 scripts/deep_dive.py learn propose "<deep-dive>"
python -X utf8 scripts/deep_dive.py learn diff "<deep-dive>"
python -X utf8 scripts/deep_dive.py learn promote "<deep-dive>" --apply

# 回滚
python -X utf8 scripts/deep_dive.py learn rollback "<deep-dive>" --backup "<deep-dive>/_forge/book-lexicon.bak-xxx.json"

# 全局晋升（必须双确认；记录到 assets/asset-changelog.json + assets/learned-lexicon.json 版本号）
python -X utf8 scripts/deep_dive.py learn promote "<deep-dive>" --global --apply --confirm-global --note "人工复核通过"
```

反馈类型：`accept / reject / rename / merge / type_correct / theme_correct / note`。

## 6. 金标回归

```bash
python -X utf8 scripts/evolve.py eval \
  --gold tests/gold/zhuangshendao-capability.json \
  --deep-dive "<项目>/deep-dive" --module capability_units
```

- 金标文件字段：`must_include`（必须召回）、`must_exclude`（禁止出现）、`min_recall`（默认 0.95）。
- CI 使用 `tests/gold/zhuangshendao-capability.snapshot.json` 做轻量冒烟，不依赖外部小说原文。

## 7. 资产版本与变更

- 每个 `assets/*.json` 带 `schema/version`；变更记录追加到 `assets/asset-changelog.json`。
- 平台快照不覆盖旧文件：新增 `assets/platform-profiles/tomato/YYYY-MM.json`；健康报告超过 `platform.stale_days`（默认 90 天）提醒更新。
- 修改 Skill 后仍需同步 `VERSION / SKILL.md / README.md / CHANGELOG.md / docs`，清理 `__pycache__` 后跑 `preflight_check.py` 与两项目 `project check --strict`。