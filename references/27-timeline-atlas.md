# 27 · 全局时间线与世界历史历程（timeline_atlas v1.0）

> 解决的问题：角色卡只有单角色时间线、剧情卡只有剧情弧/伏笔，缺少一张**全书级的“阶段—节点—演进关系—世界历史年表”**总览。

## 1. 它拆什么

| 层 | 内容 | 输出字段 |
|---|---|---|
| 主线阶段 | 按叙事顺序把全书切成若干阶段，标出每阶段核心驱动、核心地点/人物、关键节点、关键变化 | `phases[]` |
| 演进关系 | 每个阶段相对上一阶段“发生了什么跃迁”：换地图/新舞台、能级跃迁、冲突升级、信息揭示/因果兑现、整合/收束、阶段推进 | `phases[].relation_from_prev` |
| 关键节点 | 每阶段抽关键事件节点，标类型、证据短引（≤30字）、前后变化、驱动、后续线索、时间线索 | `nodes[]` |
| 世界历史年表 | 按**故事时间**从早到晚排（有明确“X年前”或时代词才排序），每条标首次揭示章节与排序依据 | `world_history[]` |
| 揭示顺序 | 同批历史按**叙事首次揭示章**重排，方便学“什么时候丢哪块背景” | `reveal_order[]` |
| 回忆/插叙 | 节点带 `narrative_mode=flashback`，与主线顺序分开提示 | `nodes[].narrative_mode` |

## 2. 命令

```bash
# 扫描全书
python -X utf8 scripts/deep_dive.py timeline scan "<源小说>" --out "<deep-dive>"

# 可选参数
#   --cards <人工卡 JSON/目录>  默认读取 <out>/timeline/cards（跳过 *.template.json）
#   --max-nodes 0              默认按章节数自适应，最多 260
#   --max-history 80
#   --phases 0                 默认按章节数自适应 1–10 阶段

# 查询
python -X utf8 scripts/deep_dive.py timeline query "<deep-dive>" --chapter 300
python -X utf8 scripts/deep_dive.py timeline query "<deep-dive>" --phase phase-003
python -X utf8 scripts/deep_dive.py timeline query "<deep-dive>" --q "突破"

# 写前检查（陪练写前约束包也接入了 timeline）
python -X utf8 scripts/deep_dive.py timeline check "<deep-dive>" --chapter 300 [--json] [--strict]
```

输出目录 `<deep-dive>/timeline/`：

- `timeline-map.json`（全量数据）
- `timeline-map.md`（分阶段/年表/节点明细）
- `timeline.html`（自包含、移动端可用：主线阶段 / 世界历史年表 / 关键节点筛选 / 方法与边界）
- `timeline-brief.md`（写前一页速查）
- `cards/timeline-card.template.json`（人工卡模板）

## 3. 自动识别规则（不写死单书）

通用资产 `assets/timeline-taxonomy.json`：

- `time_patterns`：距今年数/月数/天数、N 年后/次日、年月日、年龄、时辰；
- `history_cues`：时代词、世界事件词、个人往事词、回忆/插叙词；
- `node_types`：18 类节点（突破/获得者/失去/身份揭示/死亡/冲突/救助/背叛/结盟/离开/抵达/重逢/试炼/世界事件/规则变化/立誓/兑现/人工），每类带权重、关键词、短标签、可选排除正则；
- `phase_relation_rules` / `phase_boundary_cues`：阶段关系与转折边界提示；
- `era_bands`：按距今年数分时代带（远古/洪荒→上古→中古→近古→千年前→百年前→近世）；
- `node_stop_patterns`：广告/作者的话等噪声过滤。

阶段切分：先为每章计算“转折信号”（节点得分 + 剧情转折点 + 标题边界词），再用动态规划选边界，保证最小段长与阶段数自适应；也可以用单书配置 `phase_ranges` 强制覆盖。

世界历史过滤（重要，防噪声）：
1. 必须有明确时间证据：明确“≥100 年前” / 时代词+“时期/时代/大战/纪元/之前”等时期标记 / “传说/据说/古籍/记载”+历史动作；
2. 纯“上古功法/上古医术/上古传承”这类把时代词当形容词的句子不会进入年表；
3. 原文没给精确年数时，只给时代带与排序依据，**不编造精确年份**。

## 4. 人工卡与进化

### 4.1 单书配置 `_forge/book-lexicon.json`

```json
{
  "timeline": {
    "extra_node_keywords": {"breakthrough": ["破限", "开脉"]},
    "blocked_keywords": ["噪声词"],
    "phase_ranges": [[1, 120], [121, 300], [301, 632]]
  }
}
```

### 4.2 反馈闭环（复用 `deep_dive.py learn` / `evolve.py`）

```bash
# 丢弃含某词的节点/历史（module=timeline）
python -X utf8 scripts/deep_dive.py learn record "<deep-dive>" --kind reject --module timeline --target "噪声词"
# 改显示名（证据短引仍保留原文）
python -X utf8 scripts/deep_dive.py learn record "<deep-dive>" --kind rename --module timeline --target "旧称" --value "新称"
# 加权
python -X utf8 scripts/deep_dive.py learn record "<deep-dive>" --kind accept --module timeline --target "关键线索"
# 重跑即生效
python -X utf8 scripts/deep_dive.py timeline scan "<源>" --out "<deep-dive>"
```

### 4.3 人工卡

`timeline/cards/*.json` 支持：

```json
{
  "phases": [{"name": "阶段1：...", "chapter_start": 1, "chapter_end": 80, "core_driver": "冲突/升级", "key_changes": ["..."], "summary": "..."}],
  "nodes": [{"chapter_no": 12, "node_type": "breakthrough", "event": "...", "evidence": "原文短引≤30字", "before": "...", "after": "...", "change": "..."}],
  "world_history": [{"time_label": "万年前", "ago_years": 10000, "event": "...", "evidence": "...", "revealed_at_chapter": 20}]
}
```

- 人工 `phases` 存在时会**覆盖**自动阶段（标 `source=manual`）；
- 人工 `nodes` / `world_history` 合并进结果并标 `source=manual`；
- 无效条目写入 `manual.invalid`，不影响其他部分。

## 5. 与其它模块的联动

- `module-registry.json`：新增 `timeline` 模块（priority 6，dashboard 卡片、health 跟踪）；`coach` 依赖追加 `timeline`。
- `entity-index.json` / `index.html`：自动出现“全局时间线”入口。
- `health-report`：统计 `timeline/timeline.html` + `timeline/timeline-map.json` 是否生成、是否过期。
- `report_policy.py`：新增 `timeline` 的“学与不学 + 版权红线”策略，自动注入 HTML/MD。
- `coach.py`：写前约束包 `write-brief.md` 增加“3.5 全局时间线与世界历史（timeline）”；`coach-map.html` 增加时间线链接；`review` 遇到试稿出现“年前/上古/远古/纪元”等线索时给 `timeline` 级别 info 提醒，核对是否在首次揭示章之后。

## 6. 对仿写是否有帮助

有，但按“拆结构不搬表达”的方式用：

1. **阶段节奏**：看全书分几段、每段多长、每阶段换挡动作是什么，仿写大纲时给每段定一个明确演进动作，避免平推。
2. **节点写法**：看节点是否留下 `before/after/change/consequence`，训练“事件必须有状态变化或后续后果”。
3. **世界历史释放**：看 `revealed_at_chapter` 与 `reveal_order`，学“背景分批揭示”的节奏，不把年表开局倒完。
4. **边界**：不照搬原书年表事件序列、人物/势力专名与具体桥段；只学阶段关系、节点功能和信息释放方式。

## 7. 验收口径（本次）

- `preflight_check.py` 通过；
- 《乡村神医》：630 可扫描正文章 / 6 阶段 / 200 节点 / 48 条世界历史；
- 《葬神刀》：3591 章 / 10 阶段 / 260 节点 / 80 条世界历史；
- 两项目 `project check --strict`：孤儿页 0、失效链接 0；
- 临时目录验证：`learn record reject --module timeline` 生效（目标词节点不再出现）、人工卡阶段覆盖 + 人工节点/历史合并且 `source=manual`、`query` / `check --json` 可用。