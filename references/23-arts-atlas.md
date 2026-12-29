# 23 · 百艺体系拆解（Arts Atlas · v3.9）

> 回答“这本书的修行/百艺体系有哪些类别、哪些已经出现、各有什么功能与代价、哪些是上下游、缺什么、是否自洽”。
> 本模块把 **已有四艺（丹道/阵法/医术/符文）+ 20 类补全 = 24 类** 组织成一套总纲，并按项目统一规则做拆解与审计。

## 1. 定位：一套总纲，两个执行器

- **总纲**：`assets/arts-taxonomy.json` 定义 24 类的四层（道/术/艺/杂）、五域（己身/外物/场域/他者/天机）、五要素、上下游接口、品阶换算锚点与自洽性六问。
- **执行器 A：`martial_atlas.py`** 继续负责 7 类武学：内功心法、炼体/外功、炼神/心境、武技/兵刃、轻功/身法、暗器、御物/飞剑。
- **执行器 B：`arts_atlas.py`** 负责 17 类非武学百艺/杂术：丹道、阵法、医术、符文、音律、瞳术/望气、易容/潜行、炼器、机关、傀儡、御兽、毒术、蛊术、卜算、堪舆、文道、杂学。
- 两套执行器共用同一份总纲：`arts` 只引用 `martial-map.json` 的 `ar###` 卡片，不复制武学实体；旧版 martial 的“医术/阵法符箓”分类在 arts 报告中作为兼容引用显示。

## 2. 入口

```powershell
$S = "<skill_dir>\scripts"
$D = "<项目目录>\deep-dive"

# 全书扫描（自动层）
python -X utf8 "$S\deep_dive.py" arts scan "<源小说>" `
  --book-map "<项目目录>\book-map\book-map.json" --out "$D"

# 人工卡严格校验
python -X utf8 "$S\deep_dive.py" arts scan "<源小说>" `
  --book-map "<项目目录>\book-map\book-map.json" --out "$D" `
  --cards "$D\arts\cards" --strict

# 只输出 24 类总纲参考页 + 新书设定空白表（设计模式）
python -X utf8 "$S\deep_dive.py" arts taxonomy --out "$D"
```

## 3. 参数

| 参数 | 说明 |
|---|---|
| `source` | 小说 txt/md 文件或目录 |
| `--book-map` | `book-map.json`，读取书名标签 |
| `--out` | deep-dive 输出目录；产物写到 `<out>/arts/` |
| `--cards` | 人工卡 JSON 文件或目录；默认读 `<out>/arts/cards/` |
| `--strict` | 严格模式：至少 1 张有效人工卡且 0 张坏卡，否则退出码 2 |

## 4. 24 类与 ID 口径

| 归属 | 类别 |
|---|---|
| `martial` 负责（7） | 内功心法、炼体/外功、炼神/心境、武技/兵刃、轻功/身法、暗器、御物/飞剑 |
| `arts` 负责（17） | 丹道、阵法、医术、符文、音律、瞳术/望气、易容/潜行、炼器、机关、傀儡、御兽、毒术、蛊术、卜算、堪舆、文道、杂学 |

| 实体 | ID 规则 | 说明 |
|---|---|---|
| 百艺条目 | `by001...` | 丹方/阵图/符谱/毒经/机关图/兽契/曲谱等条目或产物 |
| 百艺载体 | `bc001...` | 独立载体卡；不套用武功秘籍的“五境界—五招式” |
| 武学/秘籍 | `ar001...` / `mn001...` | 直接复用 `martial-map.json` |
| 势力/地点/角色 | `f###` / `p###` / `c###` | 直接复用 `world-map.json` / `characters.json` |

跨模块引用统一走 `deep_dive.py index` 生成的 `entity-index.json`，不另造重复实体。

## 5. 字段口径

### 5.1 总纲类别卡 `classes[]`

- `id / name / aliases / layer / domain / secondary_domains / owner_module`
- `core / uses / patterns`
- `five_elements`：力量来源、天赋门槛、工具与材料、代价与反噬、反制手段
- `forbidden_triangle`：不可能三角
- `environment_dependency`：环境依赖
- `tier_scale`：该类品阶口径
- `interfaces`：与哪些类别有上下游接口
- 本书侧：`mentions / chapters / evidence / present / status / entries_count / examples / martial_refs / legacy_refs / manual_note`

### 5.2 条目卡 `entries[]`

- 身份：`id / class_id / name / aliases / role`
- 归属：`faction_refs`
- 力量与功能：`power_source / function`
- 方法：`method`（steps / materials_tools / environment / recipe）
- 条件：`conditions`
- 等级：`tier`
- 代价与反制：`costs / risks / counters`
- 获取与门禁：`acquisition / secrecy`
- 传承与载体：`lineage_refs / carriers / hooks`
- 认知：`knowledge_state`
- 证据：`evidence / confidence / status / gaps`

自动层默认值一律为「原文未提及」；分类、强弱、来源等推断标「推测/自动判断」；人工卡确认后标「人工确认」。

## 6. 自洽性六问

扫描结果中的 `audit[]` 按以下六问输出 `pass / warn / unknown`：

1. 力量来源：世界总电源是否统一？
2. 重叠与最优：哪两类效果重叠？有没有一类明显最优？
3. 低阶越阶：低阶能否靠准备、材料、阵法越阶？代价是否成正比？
4. 资源与代价：资源谁生产、代价是否真的痛？
5. 接口覆盖：每类是否至少与两类有上下游接口？
6. 失传恢复：失传、断地脉、断材料之后世界怎么转？

自动层不能判断的项目不得伪造 `pass`；只写 `warn` 或 `unknown`，并给出补卡建议。

## 7. 人工卡与 `--strict`

模板：`arts/arts-card.template.json`；提示词：`arts/arts-prompt.md`。人工卡支持：

- `entries[]`：按 `name` 合并自动条目；新条目追加；`class_id` 必须是 `arts` 负责的 17 类（武学 7 类请走 `martial` 人工卡，防止重复实体）
- `class_notes[]`：`class_id / present / note`，用于确认“原文未提及”或人工说明
- `carriers[]`：载体卡，按 `assets/arts-carrier-template.json` 填写
- `interfaces[] / hooks[] / suggestions[]`：人工补充
- `world_power_source`：人工确认世界总电源

`--strict`：至少 1 张有效卡且 0 张坏卡，否则返回退出码 2；坏卡写入 `manual.bad_cards` 并在报告显示，不静默吞掉。

## 8. 产物

- `arts/arts-map.json`：`meta / summary / world_power_source / taxonomy_ref / classes / entries / carriers / interfaces / hooks / audit / gaps / suggestions / manual`
- `arts/arts-map.md`：完整报告
- `arts/arts-map.html`：HTML5 + CSS3 + emoji + 原生 JS 自包含页面；含总览、24 类矩阵、类别卡、条目卡、产业链/接口、自洽审计、缺口建议；支持标签切换与搜索过滤；全部内容默认可见，不依赖视口淡入
- `arts/arts-brief.md`：一页版
- `arts/arts-card.template.json`、`arts/arts-prompt.md`、`arts/cards/`
- `arts/arts-taxonomy.html/.md`、`arts/arts-design-template.json`（仅 `taxonomy` 子命令）

## 9. 边界

1. 自动候选只是线索，不能直接当定稿设定；必须回原文核对并用人工卡确认。
2. 总纲接口是“设计参考”，默认标「总纲设计接口（原文未验证）」；两端在本书均有线索时才升级为「两类均有原文线索（具体关系待人工确认）」。
3. 载体（丹方/阵图/符谱/毒经/机关图/兽契/曲谱）不套用武功秘籍的五境界模板；武功秘籍仍走 `manual_forge.py`。
4. 不复制原书专名、配方、阵图、符谱与具体桥段；只提炼结构、接口、代价机制与证据线索。

## 10. 验收口径

1. `python -X utf8 scripts/preflight_check.py` 通过，`VERSION`、`SKILL.md`、preflight 必需项同步到 `3.9.0`。
2. `art scan` 退出码 0；`arts-map.json/md/html/brief` 生成；24 类矩阵无空白，缺失类别写「原文未提及」。
3. `--strict` 在 0 张卡或 1 张坏卡时返回 2；有效人工卡合并后不产生重复实体 ID。
4. `deep_dive.py index <deep-dive>` 后 `entity-index.json` 出现 `art_skill` / `art_carrier`，总入口出现「百艺体系」卡片。
5. `deep_dive.py project check <项目> --strict` 失效链接 0；`arts-map.html` 经 `shot.py` 检查 `STATUS OK`、0 控制台错误、0 裂图。
6. 不修改既有 `martial` 的 8 门武学结果；arts 对武学 7 类只引用不复制。