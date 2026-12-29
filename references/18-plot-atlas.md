# 18 · 剧情结构与伏笔账本（plot-atlas）

> 适用版本：novel-style-forge v3.4  
> 脚本：`scripts/plot_atlas.py`（入口 `deep_dive.py plot scan/query/check`）

## 1. 这个模块解决什么

长篇拆解里，`book_scan` 只给章节指标，`opening_audit` 只看前 10 章，`character_atlas` 按人物切，`enemies` 按对手切，`craft` 按写法切；但“整本书按什么单元推进、哪几章是转折、埋了什么伏笔、后来有没有回收”一直缺一张总账。

`plot_atlas.py` 补的是：

1. **全书剧情弧**：按固定章数切段（默认 30 章/弧），给出每段的核心冲突、核心人物/地点/势力、关键转折、高强章节、伏笔埋设/回收数量。
2. **关键转折章节**：标题或正文命中“突破/灭/杀/死/大结局/真相/渡劫/飞升”等强转折词，或正文转折词密度高。
3. **章节事件表**：630 章逐章一行，含事件句、冲突标签、强度分、章末钩子类型与短引文。
4. **伏笔账本**：从原文抽取“埋设候选句”，按关键词/实体在后续章节寻找“回收候选句”，形成“埋设章 → 回收章”的候选账本；未匹配到的标“未回收”。
5. **写前检查**：写作前给章节号，列出所在剧情弧、上一章事件与章末钩子、进行中的伏笔候选；给草稿可检查字数、对白比、章末钩子、伏笔关键词触达。
6. **人工覆盖层**：`plot/cards/*.json` 可覆盖自动剧情弧/伏笔，或追加人工事件。

## 2. 命令行

```powershell
$S = "<skill_dir>\scripts"

# 扫描 + 合并人工卡 + 严格模式
python -X utf8 "$S\deep_dive.py" plot scan "<小说.txt>" `
  --book-map "<项目目录>\book-map\book-map.json" `
  --out "<项目目录>\deep-dive" `
  --arc-size 30 `
  --cards "<项目目录>\deep-dive\plot\cards" --strict

# 查询单章
python -X utf8 "$S\deep_dive.py" plot query "<项目目录>\deep-dive" --chapter 467

# 查询未回收伏笔
python -X utf8 "$S\deep_dive.py" plot query "<项目目录>\deep-dive" --open

# 关键词搜索（剧情弧/伏笔/章节）
python -X utf8 "$S\deep_dive.py" plot query "<项目目录>\deep-dive" --q 太玄剑宗 --json

# 写前检查
python -X utf8 "$S\deep_dive.py" plot check "<项目目录>\deep-dive" --chapter 468

# 写后检查草稿（--strict 有警告返回 2）
python -X utf8 "$S\deep_dive.py" plot check "<项目目录>\deep-dive" --chapter 468 --draft "<草稿.txt>" --strict
```

## 3. 字段口径

### 3.1 章节记录（`plot-map.json` → `chapters[]`）

| 字段 | 说明 |
|---|---|
| `chapter_no` / `title` / `title_clean` | 章节号、原标题、去掉“第N章”后的标题 |
| `chars` / `dialogue_ratio` | 字数、引号对白占比 |
| `conflicts` | 从冲突词表命中的 Top3 标签：利益/人情/面子/亲情/权力/误会/爱情/生死/修炼/医术 |
| `characters` / `places` / `factions` / `items` | 该章出现的实体（来自 characters/world/martial/systems/enemies + 剧情补充词） |
| `event` / `event_quote` | 章节事件（标题 + 抽取出的一句事件句）与原文短引文 |
| `turning_point` / `turning_reason` | 是否关键转折及命中词 |
| `ending_hook` / `ending_quote` | 章末钩子类型：悬念/反转/新麻烦/对白/动作/其他 |
| `intensity` | 0–100 强度分（关键词密度、冲突数、转折、感叹/问号、动作词；只是检索排序线索，不是文学质量分） |
| `setup_candidate` | 伏笔埋设候选句（强句式，≤54 字） |
| `payoff_candidate` / `payoff_candidates` | 回收候选句（Top1/Top3） |
| `source` | `auto` / `manual` |

### 3.2 剧情弧（`arcs[]`）

`id`（`arc-001`…）、`name`、`chapter_start`、`chapter_end`、`chapters_count`、`summary`、`core_conflict`、`top_characters`、`top_places`、`top_factions`、`turning_points`、`key_chapters`、`hook_types`、`avg_chars`、`avg_dialogue_ratio`、`avg_intensity`、`peak_intensity`、`setup_count`、`payoff_count`、`source`。

> 剧情弧按 `--arc-size` 固定章数切分，**不等于作者原卷**；需要真实卷/单元案时，用人工卡按 `id` 覆盖，或增加新弧。

### 3.3 伏笔（`threads[]`）

| 字段 | 说明 |
|---|---|
| `id` | `fs-001`…；人工卡可用 `fs-901` 等 |
| `title` | 埋设句摘要 |
| `setup_chapter` / `setup_title` / `setup_quote` | 埋设章、标题、原文短引文 |
| `keywords` | 关联实体/关键词（人物名、地点、物件、宗门等） |
| `status` | 未回收 / 已回收候选 / 已回收 / 弃线 |
| `payoff_chapter` / `payoff_title` / `payoff_quote` | 回收候选章、标题、短引文 |
| `overlap` | 命中回收的关键词 |
| `confidence` | low/mid/high；自动匹配一般为 mid，人工卡 high |
| `source` | auto / manual |
| `note` | 口径提醒或人工备注 |

**状态口径**：

- `未回收`：自动层找到埋设候选，但未匹配到同关键词的回收句。
- `已回收候选`：同关键词 + 后续 120 章内回收句式（原来/果然/真相/竟然…）命中；**必须回原文复核**。
- `已回收` / `弃线`：建议只在人工卡中使用，表示人工确认。
- 自动层不再把“同角色再次出场”当作回收；关键词只剩人物名/泛词时，标“未回收”并提示人工复核。

### 3.4 汇总（`summary`）

`chapters`、`arcs`、`turning_points`、`avg_intensity`、`peak_intensity`、`setup_candidates`、`payoff_candidates`、`threads`、`threads_open`、`threads_paid`、`threads_dropped`、`manual_threads`、`manual_arcs`、`manual_cards_valid`、`manual_cards_invalid`。

## 4. 自动层边界

1. **只抽线索，不做定论**：伏笔埋设/回收都是候选；不能仅凭自动账本断言“作者埋了/忘了伏笔”。
2. **剧情弧是等距切片**：30 章一弧只用于定位与检索；真实卷章结构需人工卡按事件重划。
3. **转折词/强度分不是质量分**：强度高只说明冲突词、感叹号、动作词密集；不要据此判断章节好坏。
4. **人名别名与实体覆盖**：实体来自同目录的 characters/world/martial/systems/enemies；如果这些模块未跑，实体覆盖会下降。
5. **不编造**：没有证据的字段写“原文未提及”或不写；人工卡备注需说明依据。

## 5. 人工卡（`plot-card.template.json`）

最低要求：`title` 必填，`arcs` / `threads` / `events` 至少填一项。示例：

```json
{
  "title": "主线伏笔人工复核卡",
  "threads": [
    {
      "id": "fs-901",
      "title": "太玄剑宗三年之约",
      "setup_chapter": 467,
      "setup_quote": "三年内必定杀上太玄剑宗",
      "keywords": ["太玄剑宗", "三年之约"],
      "status": "未回收",
      "payoff_chapter": null,
      "payoff_quote": "",
      "confidence": "high",
      "note": "第467章立约；结局前是否兑现待逐章复核。",
      "source": "manual"
    }
  ]
}
```

覆盖规则：

- 剧情弧：同 `id` 替换自动弧；不同 `id` 追加（按 `chapter_start` 排序）。
- 伏笔：同 `id` 替换自动伏笔；不同 `id` 追加。
- 事件：按 `chapter_no` 覆盖该章 `event`，并把该章 `source` 标 `manual`。
- `--strict`：要求 ≥1 张有效人工卡、0 张坏卡，否则返回 2。

## 6. 写前/写后检查

`plot check <deep-dive> --chapter N [--draft 草稿.txt]` 输出：

- 所在剧情弧（名称、范围、摘要）；
- 上一章事件与章末钩子；
- 进行中伏笔候选（埋设章 ≤ N 且未回收/回收章 ≥ N）；
- 若给草稿：字数、对白比、章末钩子判定、触达的伏笔 id、警告项（偏短、章末钩子弱、未触达任何伏笔）。

`--strict` 在存在警告时返回 2，适合仿写流水线的写前门禁。

## 7. 产物清单

```text
<deep-dive>/plot/
├── plot-map.json              # 全量结构化数据（630 章 + 剧情弧 + 伏笔）
├── plot-map.md                # 剧情弧 / 关键转折 / 伏笔账本简表
├── plot-map.html              # 交互页：剧情弧卡片、伏笔账本筛选、章节事件表
├── plot-brief.md              # 写前参考：未回收伏笔 + 剧情弧速览 + 写前建议
├── foreshadow-ledger.md       # 伏笔账本独立表
├── plot-card.template.json    # 人工复核卡模板
├── plot-prompt.md             # 人工复核提示词
└── cards/
    ├── _README.txt
    └── 乡村神医-主线人工卡.json
```

统一入口 `deep-dive/index.html` 会自动增加“剧情结构与伏笔账本”卡片；`plot-map.html` 顶部互链总入口、角色图谱、场景表现、世界地图、系统设定、武学体系。

## 8. 《乡村神医》630 章试点读数

- 章节：630；剧情弧：21（默认 30 章/弧）；关键转折：166；`summary.avg_intensity`=96.8、`peak_intensity`=100（强度口径见 `plot-map.json`）。
- 伏笔：53 条（自动 50 + 人工 3）；未回收 51、已回收候选 2。
- 自动回收候选示例：
  - `fs-007` 第 232 章“神药谷背后有没有人？” → 第 303 章“制药厂原来是神药谷的产业”。
  - `fs-017` 第 467 章“三年内必定杀上太玄剑宗” → 第 557 章“太玄剑宗老祖动用最强杀阵”（注：这是人工卡 id 与自动匹配的候选，仍需复核）。
- 人工卡 1 张（3 条主线伏笔：三年之约、余嫣然被追杀、白马寺密室囚女）。
- 局限：自动伏笔偏“强句式”抽取，仍有少量通用句入账；剧情弧为等距切片，不是真实卷名；建议后续用人工卡逐卷重划。