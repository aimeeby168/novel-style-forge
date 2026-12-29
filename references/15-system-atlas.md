# 15 · 角色与世界观系统（system_atlas.py，v3.2）

> 回答“这本书有没有武器库/饰品系统/货币系统、完整清单是什么、每个角色不同年龄/成长阶段配置什么、某个系统是不是还没设计、还缺什么”。
> 自动层只摘原文线索，不给作者/角色补设定；没有证据的字段一律写「原文未提及」，分类/阶段/设计状态判断标「推测/自动判断」，人工复核后标「人工确认」。

## 1. 入口

```powershell
# 自动扫描
python -X utf8 "$S\deep_dive.py" systems scan "<对标文件或目录>" `
  --book-map "<项目目录>\book-map\book-map.json" --out "<项目目录>\deep-dive"

# 自动扫描 + 人工精校清单（推荐：先自动看线索，再把确认过的清单传进来）
python -X utf8 "$S\deep_dive.py" systems scan "<对标文件或目录>" `
  --book-map "<项目目录>\book-map\book-map.json" --out "<项目目录>\deep-dive" `
  --max-characters 12 `
  --weapons "青冥剑,混沌神剑,太阴剑,七星盘龙剑,银针,钢针,飞剑,短刀,匕首,长刀,木棍,铁锤" `
  --accessories "青岚佩,青岚玉佩,储物戒指,储物戒,储物灵戒,灵戒,储物袋,鬼脸面具,白色鬼脸面具,黑色鬼脸面具,法衣,机械手表,古玉牌,宗主令牌,钻石项链" `
  --currencies "龙国币,现金,银行卡,灵石,仙石" `
  --only-seeds

# 合并人工卡 + 严格校验（要求 ≥1 张有效卡且 0 张坏卡，否则返回 2）
python -X utf8 "$S\deep_dive.py" systems scan "<对标文件或目录>" `
  --book-map "<项目目录>\book-map\book-map.json" --out "<项目目录>\deep-dive" `
  --cards "<项目目录>\deep-dive\systems\cards.json" --strict
```

## 2. 参数

| 参数 | 说明 |
|---|---|
| `source` | 小说 txt/md 文件或目录 |
| `--book-map` | `book-map.json`，取书名标签 |
| `--out` | deep-dive 输出目录；产物写到 `<out>/systems/` |
| `--characters` | 角色表路径，默认 `<out>/characters/characters.json` |
| `--world` | 世界地图路径，默认 `<out>/world/world-map.json`，用于武器/饰品/货币同句地点/势力关联 |
| `--weapons` / `--accessories` / `--currencies` | 补漏/精校清单，逗号分隔；不传则自动抽候选（自动候选含噪声，适合当线索） |
| `--only-seeds` | 只保留上面三个参数指定的清单，输出精校后的完整统计与报告 |
| `--max-characters` | 角色阶段配置纳入角色数上限，默认 15；0=全部角色（会很长） |
| `--cards` | 人工卡 JSON 文件或目录；默认读 `<out>/systems/cards.json` 与 `cards/*.json` |
| `--strict` | 严格模式：无有效卡或有无效卡返回退出码 2 |

## 3. 字段口径

### 3.1 设计状态 `design_status`

对 `weapons` / `accessories` / `currencies` 分别输出：
- `is_designed`：`是（自动线索）` / `部分是（自动线索）` / `仅少量线索（待人工确认）` / `否（自动未检测到，需人工确认）`
- `level`：`较完整（自动判断）` / `有限设计（自动判断）` / `疑似未系统设计` / `疑似尚未设计`
- `reason`、`basis`

> 自动未检出 ≠ 作者没设计；可能是隐式/别名/代词写法，必须人工卡复核。

### 3.2 武器库 `weapons[]`

`id` / `name` / `kind`（具体武器/通用武器类型）/ `category`（推测）/ `mentions` / `chapters_count` / `first_chapter` / `last_chapter` / `fields`：
- `functions`：功能效果（攻击/威力/锋利/御剑/飞行/传承/防御等原文线索）
- `upgrade`：升级/进阶线索（蜕变/升级/进阶/重塑/认主/激活/该叫/改叫等）
- `stages`：出场章节线索
- `owner_candidates`：同句出现的角色候选及次数
- `world_refs`：同句地点/势力关联
- `main_evidence` / `evidence`：章节+短引文（证据句截断 ≤84 字）

### 3.3 饰品系统 `accessories[]`

字段同武器；`category` 区分「功能饰品」（储物/空间/灵液/面具/传送/护身等）与「普通饰品/日常佩戴」。自动层会保留泛称（玉佩/戒指/面具等）作为类型线索，具体名优先级更高。升级/进阶无证据时明确写「原文未提及」。

**v3.2 别名与变体口径**：
- 同物异名合并：`灵戒 / 储物灵戒 / 储物戒 / 储物戒指` 合并为 `灵戒`，其余写入 `aliases`；`青岚佩 / 青岚玉佩` 合并为 `青岚佩`。汇总新增 `alias_groups`。
- 颜色/款式变体不吞掉：`白色鬼脸面具 / 黑色鬼脸面具` 保留独立条目并标 `parent_name: 鬼脸面具`，父条目 `variants: [...]`；汇总新增 `variant_groups`。
- `world_refs` 通过同句地点/势力名映射到 `world-map.json` 的 `pNNN/fNNN` ID（不再全空）；`owner_candidates` 同时给角色 ID `ref`。

### 3.4 货币系统 `currencies[]`

`id` / `name` / `kind`（货币/支付载体）/ `category`（现代法币/修真·仙界货币/支付载体/其他）/ `mentions` / `first_chapter` / `last_chapter` / `grades`（下品/中品/上品/极品等次数）/ `fields`：
- `uses`：用途（购买/交易/结算/修炼/硬通货/兑换等）
- `acquisition`：获取场景（赚/挣/获得/奖励/收入/兑换等）
- `consumption`：消耗场景（花/买/支付/投资/收购/罚款等）
- `stages`：全书四等分章节段分布；`dominant_stage`：主导阶段

### 3.5 角色阶段配置 `character_stages[]`

按 `characters.json` 的 `age.values` 年龄变化切段；无年龄时按出场章节跨度切早/中/晚三段；同一年龄但跨度大时补成 3 段。每行：
- `character` / `tier` / `stage_label` / `age_start` / `age_end` / `age_status`（原文明示 / 推测（沿用最近年龄））
- `chapter_start` / `chapter_end`
- `weapons[]` / `accessories[]` / `currencies[]`：该阶段同句/上下文线索（含章节+短引文）
- `other_config`：`identity`（身份）、`role_labels`、`skill_keywords`（技能关键词）、`key_events`（该阶段关键事件）
- 某阶段没有同句线索就留空并在补充建议里列缺口，不补设定。

**v3.2 年龄修正**：过滤 `二十来岁 / 十几岁` 等约数年龄（不转成 20.0/10.0 硬年龄）；年龄回退按噪声丢弃；取消“年龄变化只切出 2 段就强制补 3 段并重置年龄”的回退逻辑，只在“单一相同年龄且跨度足够长”时补 3 段。试点《乡村神医》苏媚儿阶段为 21 岁 46–268 / 22 岁 269–632，林婉清不再出现 23/23/22/23/20 倒挂。

### 3.6 补充建议 `suggestions[]`

自动生成：升级/功能/归属/阶段配置缺口、饰品分层、货币闭环与阶段漂移、别名一致性、与 `world-map` 势力/地域绑定、角色装备栏/货币栏跨阶段切换等。用于人工完善系统设计，不是正文设定。

## 4. 人工卡

模板：`systems/system-card.template.json`
提示词：`systems/system-prompt.md`
位置：`systems/cards.json`（`{"cards":[...]}`）或 `systems/cards/<名称>.json`

合并规则：
- `weapons` / `accessories` / `currencies` 按 `name` 合并；人工字段标「人工确认」，空值不覆盖自动层；新名字会新增条目。
- `character_stages` 按 `character` 替换自动阶段；阶段里可直接列武器/饰品/货币字符串或对象。
- `design_status` 可按系统覆盖 `is_designed/level/reason/basis`。
- `suggestions` 追加去重。
- 必填 `title` + 至少一个卡片段；否则记为无效卡；`--strict` 下无效卡/无有效卡返回 2。

## 5. 产物

- `systems/system-map.json`：完整结构化数据（含 `meta/summary/design_status/weapons/accessories/currencies/character_stages/suggestions/manual/warnings`）
- `systems/system-map.md`：完整 Markdown 报告（表格 + 逐条证据）
- `systems/system-map.html`：HTML5+CSS3+emoji 自包含档案卡版式；全部内容默认可见，不依赖视口淡入；顶部互链 `index.html`、世界地图、角色图谱、武学体系
- `systems/system-brief.md`：一页版摘要
- `systems/system-card.template.json`：人工复核卡模板
- `systems/system-prompt.md`：人工复核提示词
- `systems/cards/`：人工卡目录

## 6. 自动层边界与已知噪声

- 武器/饰品候选按后缀 + 前缀清洗：剔除量词/动词/数字前缀（一根/拿/过/枚/块/张/次/过/被/戴等）、招式名（混沌九剑/开天三剑）、人名/组织名（血剑老祖/太玄剑宗/血刀帮）；`晶石` 多为矿石/水晶石，不列为货币；`现金/银行卡` 列为支付载体。
- 自动候选仍可能有噪声；试点推荐先用自动候选找到真实名字，再用 `--weapons/--accessories/--currencies + --only-seeds` 输出精校清单。
- 同句共现只证明“同句出现”，不证明归属/使用；角色阶段同句线索稀疏时标缺口，不推断。
- 不将“爽点货币轮转”统计与本书的货币系统混为一谈：前者是写作工艺层的叙事货币，后者是设定里的钱/灵石/仙石。

## 7. 试点结果（《乡村神医》630 章）

命令见 `SKILL.md 2.2i`；人工精校清单：武器 12、饰品 11（功能 8，已归并 2 组别名 + 1 组颜色变体）、货币/载体 5、角色阶段 35 行 / 12 角色、人工卡 0。
- 武器：青冥剑 395、银针 256、飞剑 154、短刀 65、匕首 25、长刀 17、混沌神剑 16、七星盘龙剑 15、太阴剑 15、铁锤 11、木棍 10、钢针 10
- 饰品：灵戒 330（别名：储物灵戒/储物戒/储物戒指）、鬼脸面具 78（变体：白色/黑色鬼脸面具）、储物袋 49、白色鬼脸面具 36、黑色鬼脸面具 21、青岚佩 15（别名：青岚玉佩）、法衣 14、机械手表 4、钻石项链 3、古玉牌 2、宗主令牌 2
- 货币/载体：灵石 461（下品/中品/上品/极品）、仙石 152（四品阶）、银行卡 32、现金 24、龙国币 13
- 已识别线索：青冥剑 → 混沌神剑别名/进阶（“青冥剑的器灵，现在该叫混沌神剑”）；青岚佩/青岚玉佩别名与“真正功能青岚宗并没有激活”；灵戒=储物戒指（“那是储物戒指，也叫灵戒，是灵器的一种”）。