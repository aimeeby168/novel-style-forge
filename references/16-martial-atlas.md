# 16 · 武学体系拆解（martial_atlas.py · v3.2）

> 回答“这本书有哪些门派/帮派武学、每门武功怎么练/有什么门槛、怎么分类分级、秘籍/传承在哪、怎么获取、是否克制、有什么代价与反噬、还缺什么设定”。
> 自动层只摘原文候选、同句共现与关键词线索；缺失字段一律写「原文未提及」，分类/强弱/来源等推断标「推测/自动判断」，人工卡确认后标「人工确认」。不编造设定。

## 1. 入口

```powershell
$S = "<skill_dir>\scripts"

# 自动扫描
python -X utf8 "$S\deep_dive.py" martial scan "<对标文件或目录>" `
  --book-map "<项目目录>\book-map\book-map.json" --out "<项目目录>\deep-dive"

# 自动候选有噪声：用 --arts 补漏/精校真实武学名，--only-seeds 只保留确认清单
python -X utf8 "$S\deep_dive.py" martial scan "<对标文件或目录>" `
  --book-map "<项目目录>\book-map\book-map.json" --out "<项目目录>\deep-dive" `
  --arts "青玄心经,五形长生拳,混沌九剑,开天三剑,法天象地" --only-seeds

# 按 martial/martial-prompt.md 真读原文写人工卡（martial/cards.json 或 martial/cards/<名称>.json），再合并 + 严格校验
python -X utf8 "$S\deep_dive.py" martial scan "<对标文件或目录>" `
  --book-map "<项目目录>\book-map\book-map.json" --out "<项目目录>\deep-dive" `
  --cards "<项目目录>\deep-dive\martial\cards.json" --strict
```

## 2. 参数

| 参数 | 说明 |
|---|---|
| `source` | 小说 txt/md 文件或目录 |
| `--book-map` | `book-map.json`，取书名标签 |
| `--out` | deep-dive 输出目录；产物写到 `<out>/martial/` |
| `--world` | `world-map.json` 路径，默认 `<out>/world/world-map.json`，取势力/地点名称与 ID |
| `--characters` | `characters.json` 路径，默认 `<out>/characters/characters.json`，取角色 ID 与名称 |
| `--systems` | `system-map.json` 路径，默认 `<out>/systems/system-map.json` |
| `--arts` | 强制保留/补漏武学名，逗号分隔；可配合 `--only-seeds` 精校 |
| `--exclude` | 排除误报词，逗号分隔（叠加自动误报过滤） |
| `--cards` | 人工卡 JSON 文件或目录；默认读 `<out>/martial/cards.json` 与 `cards/*.json` |
| `--strict` | 严格模式：无有效卡或有无效卡返回退出码 2；需要 `--only-seeds` 时同样传入 |

## 3. ID 口径（与现有模块对齐）

| 实体 | ID 规则 | 说明 |
|---|---|---|
| 武学 | `ar001...` | art；不使用 `m001`，避免与货币 `m001...` 冲突 |
| 武学秘籍 | `mn001...` | manual；`art_ref` 指向武学 |
| 传承谱系 | `ln001...` | lineage；`art_ref` 指向武学，`person_ref` 指向角色 |
| 武学关系 | `mr001...` | relation；克制/互补/冲突等 |
| 剧情钩子 | `hk001...` | hook；`art_ref` 指向武学 |
| 势力/地点/角色 | `f001...` / `p001...` / `c001...` | 直接复用 `world-map.json` / `characters.json` 的 ID |

跨模块引用统一走 `deep_dive.py index` 生成的 `entity-index.json`，不另造重复实体。

## 4. 每项武学字段

### 4.1 必答 10 项

| 必答项 | 字段 | 说明 |
|---|---|---|
| 所属势力 | `faction_ref` / `faction_name` / `faction_relation` | 优先复用世界地图势力 ID；同句共现只是自动线索，需人工复核 |
| 武功名称 | `name` / `aliases` | 正名 + 别名/简称/旧称 |
| 功能定位 | `function.primary` / `secondary` / `effect_summary` / `scenario` / `cooldown` / `windup` | 输出/控制/防御/身法/侦查/辅助/医术等；带原文摘要 |
| 修炼方法 | `practice.method` / `medium` / `steps` / `requirements` / `restrictions` / `duration` / `environment` | 功法口诀/药材/器械/环境/时长 |
| 修炼条件与限制 | `practice.requirements` / `restrictions`、`grade.realm_requirement` | 境界、体质、性别、心性、材料、师承、心魔等 |
| 分类方式 | `taxonomy.category` / `subcategory` / `tags` / `element` / `alignment` / `scope` | 内功心法/兵器武技/拳掌腿指/轻功身法/精神秘术/医术/阵法符箓/暗器/炼体等 |
| 等级划分 | `grade.label` / `rank` / `scale` / `mastery_levels` / `realm_requirement` / `combat_tier` | 原书品阶 + 修炼层次（入门/小成/大成/圆满）+ 实战评级 |
| 传承与存放位置 | `lineage_refs` + `manuals[].location_ref/name` | 谁传给谁、代际、秘籍/玉简/石碑/秘境存放地 |
| 获取途径 | `access.acquisition` / `manuals` | 师承、秘境、遗迹、任务、交易、夺经、残篇补全等 |
| 解锁条件 | `access.unlock_conditions` | 类型（境界/资格/血脉/信物/任务/试炼）、是否硬门槛、失败结果 |

### 4.2 扩展设定

| 扩展项 | 字段 | 说明 |
|---|---|---|
| 武学来源 | `origin.type` / `creator_ref` / `creator_name` / `first_chapter` / `evidence` | 自创、师承、遗迹、血脉、系统、交易等；推断标「推测」 |
| 版本/残篇 | `versions` | 完整版/残篇/改良版/上下篇差异 |
| 代价 | `costs[]` | 阶段、类型（真气/精血/寿元/金钱/冷却/身份）、严重度、原文证据 |
| 风险与反噬 | `risks[]` | 触发条件、效果、严重度、缓解方式 |
| 克制关系 | `relations[]`（及 `relation_refs`） | source/target/type/condition/degree/countermeasure/bidirectional |
| 门禁与保密 | `access.secrecy`（level/rules/penalty）、`factions[].gate_rules` | 核心/内门/外门、传男不传女、叛门追责等 |
| 传承人物 | `lineages[]` | 代际、传人/师承/守护者/叛徒、习得章节、掌握程度、状态 |
| 掌握者 | `practitioner_refs` | 同句角色候选（自动层为线索） |
| 势力关系 | `factions[].relations` | 结盟/敌对/竞争/从属；与 `world-map.json` 关系表互链 |
| 剧情钩子 | `hooks[]` | 秘籍出世/夺经/断章传承/走火入魔/禁地开启；埋伏-兑现章节、悬念筹码、状态 |
| 信息差 | `knowledge_state` | `truth`（真相）/ `public_belief`（江湖认知）/ `protagonist_belief` / `enemy_belief` |
| 缺口与建议 | `gaps[]` / `suggestions[]` | 每门武学缺哪些字段；体系层的完整性/一致性补充建议 |

## 5. 自动扫描怎么取候选

1. **后缀候选**：`剑法/刀法/拳法/掌法/身法/轻功/心法/内功/功法/武技/秘术/神通/剑诀/剑经/剑谱/九剑/三剑/神功/真经/大法/心诀/口诀/心经/真解/宝典/神诀/刀谱/招式/暗器` 等。
2. **候选清洗**：去掉前缀量词/代词/动词（这门/这套/施展/传承/用出/……）、去掉“宗门+的+功法”产生的组织名、去掉“第 N 剑/第 N 招”序号招式、过滤泛称（功法/武学/神通/秘籍/一套功法/基础剑法/修真功法/主修功法等）、用全文计数挑“出现多且较长”的专名。
3. **同句取证**：每门武学聚合所在句子，确定首现/末现章、次数、势力同句线索、功能/修炼/代价/风险/获取/保密/钩子等关键词字段。
4. **自动层边界**：不带明显后缀的功法（如只叫“长生诀”“吞天”）、异名别称、反讽/否定句、回忆句、他书引用可能漏检或误检；必须用 `--arts` 补漏、`--exclude` 排噪，并用人工卡 `--strict` 定稿。

## 6. 人工卡与 `--strict`

模板：`martial/martial-card.template.json`。支持顶层 `title` 与：
- `arts[]`：按 `name` 合并自动层（别名匹配），人工字段标「人工确认」；新武学追加。
- `manuals[]` / `lineages[]` / `relations[]` / `hooks[]`：按 `art_name` 或 `name` 关联武学并追加/覆盖。
- `suggestions[]`：人工补充建议追加到报告。
- 空值不覆盖自动层；`--strict` 要求 ≥1 张有效卡且 0 张坏卡，否则返回 2；坏卡写入 warnings，不静默吞掉。

必填最小卡：`title` + 至少 1 条含 `name` 的 `arts`；其余字段可留空由自动层补。

## 7. 产物

- `martial/martial-map.json`：`meta / summary / arts / factions / manuals / lineages / relations / hooks / gaps / suggestions / manual / warnings`
- `martial/martial-map.md`：完整报告（含表格、证据、缺口、建议）
- `martial/martial-map.html`：HTML5+CSS3+emoji+JS 自包含档案卡；搜索、分类筛选、详情、门派/秘籍/传承/关系/钩子/缺口分页；顶部互链 `index.html`、世界地图、角色图谱、装备/货币系统；全部内容默认可见、不依赖视口淡入
- `martial/martial-brief.md`：一页版
- `martial/martial-card.template.json`、`martial/martial-prompt.md`、`martial/cards/`

## 8. 拆解后的体系建议（自动生成）

- **层级**：补品阶/修炼层次/实战评级三列，核对低境界角色为何能练高阶武学（外挂/代价/环境/残缺版）。
- **代价守恒**：高爆发/禁忌/镇派武学至少绑定一项可兑现代价（消耗/冷却/反噬/身份暴露/寿元），防战力通胀。
- **克制闭环**：每条克制补触发条件与反制方式，禁无解武学，可做 A×B 克制矩阵。
- **门禁与信息差**：核心功法写清“谁知道/谁假装不知道/谁偷学”和外传后果。
- **传承断点**：门派覆灭后秘籍流向、残篇与完整版差异、守护者/叛徒要能回收。
- **与世界观对齐**：每门武学挂到 `world-map.json` 的势力/地点 ID；跨地域武学要说明传播路径。

## 9. 试点与验收口径

《乡村神医》630 章自动扫描（`v3.2`）：
- 武学 8：青玄心经、混沌九剑、开天三剑、敛息功法、五形长生拳、敛神诀、法天象地、阵道真解
- 势力 6、秘籍 1、传承 12、关系 0、钩子 5、缺口 7
- 人工卡 0（自动层只是线索；势力归属/传承人物等需回原文复核或人工卡确认）

验收检查：
1. `python -X utf8 deep_dive.py martial scan <源> --out <deep-dive>` 退出码 0，`martial-map.{json,md,html}` 生成。
2. `python -X utf8 deep_dive.py index <deep-dive>` 生成 `entity-index.json` 与 `index.html`，`martial_art` / `manual` 进入实体索引。
3. HTML 打开无控制台错误，搜索/筛选/详情可用；所有导航链接目标存在。
4. 信息不足项显示「原文未提及」；推断项显示「推测/自动判断」，不出现编造设定。