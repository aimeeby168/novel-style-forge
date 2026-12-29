# 17 · 角色场景表现矩阵（Performance Atlas · v3.3）

> 解决的问题：角色在不同情绪、对话对象、情境下的**语气、表情、身体动作与行为选择**差异，避免“所有人一个腔调”“情绪只会写嘴角/眼神”“写着写着 OOC”。  
> 入口：`python -X utf8 deep_dive.py performance <scan|query|check>`（脚本 `scripts/performance_atlas.py`）。

## 1. 六维模型

| 维度 | 说明 | 自动层能给什么 | 必须人工确认什么 |
|---|---|---|---|
| 情绪状态 | 真实情绪 / 表面情绪 / 强度 0–5 / 情绪桶（平静·压抑·爆发） | 情绪词、压制词、爆发词、标点线索（标“推测”） | 真实情绪、表面伪装、强度、破防阈值 |
| 对话对象 | 具体角色、关系类型、公开/私下、观众 | 同段/邻段姓名邻近、章节共现回退（标“推测”） | 对象身份、亲密度/信任度/权力距离、在场观众 |
| 情境 | 日常/战斗/对峙/审讯/谈判/亲密/求助/危机等 | 场景关键词规则 | 潜台词、情境压力、信息差 |
| 语气台词 | 语速/音量/句长/问句/感叹/省略号/称呼/语气词/停顿/潜台词 | 句式统计、称呼、语气词、速度音量词 | 潜台词、停顿意图、称呼变化 |
| 表情身体 | 眉/眼/眼神/嘴角/脸色/呼吸/姿态/手部/距离/脚步/物件操作 | 原文动作词抽取 | 微表情泄露、标志动作、距离变化 |
| 行为反差 | 行为选择 / 表里反差 / 失控阈值 / 恢复 / 余波 / 成长阶段 / OOC 禁区 | 句式行为分类（命令/追问/安抚/陈述…） | 表里反差、失控与恢复、OOC 禁区 |

## 2. 九宫格覆盖

情绪桶 × 对话对象 3×3：

| | 亲密/平级 | 上级/权威 | 敌对/陌生 |
|---|---|---|---|
| 平静 | 必要 | 必要 | 必要 |
| 压抑 | 必要 | 必要 | 必要 |
| 爆发 | 必要 | 必要 | 必要 |

- S 级建议 8–12 场；A 级 4–6 场；B/C 只写 `baseline`。
- 自动层场景上限：S 12 / A 8；按章节均匀补齐，优先填未覆盖格。
- 覆盖度 <5/9 的 S/A 角色会在汇总中单列为缺口。

## 3. 运行

```powershell
$S = "<项目目录>\novel-style-forge\scripts"
$P = "<项目目录>\我的拆书项目"
$T = "<你的小说.txt>"

# 1) 先有角色图谱（character_atlas.py）
python -X utf8 "$S\deep_dive.py" characters scan $T --book-map "$P\book-map\book-map.json" --out "$P\deep-dive"

# 2) 自动抽取场景候选 + 合并人工卡
python -X utf8 "$S\deep_dive.py" performance scan $T --book-map "$P\book-map\book-map.json" --out "$P\deep-dive\characters"

# 3) 写前查询
python -X utf8 "$S\deep_dive.py" performance query `
  --map "$P\deep-dive\characters\performance-map.json" `
  --character 陈阳 --partner 赵婷婷 --emotion 爆发

# 4) 写后检查
python -X utf8 "$S\deep_dive.py" performance check `
  --map "$P\deep-dive\characters\performance-map.json" `
  --character 陈阳 --file "$P\chapters\第101章.txt" --strict
```

`--cards` 可指定单个 JSON 或目录；不指定时自动读取 `characters/cards/*.json`（下划线开头文件跳过）。`--strict` 要求 ≥1 张有效人工卡且 0 张坏卡，否则退出码 2。

## 4. 产物

| 文件 | 用途 |
|---|---|
| `characters/performance-map.json` | 完整数据：基线、场景、九宫格、缺口与建议 |
| `characters/performance-map.md` | 可读报告：S/A 角色基线 + 场景表 + 汇总缺口 + 建议 |
| `characters/performance-map.html` | 自包含交互页：角色切换、九宫格、场景卡；默认可见、无外部依赖 |
| `characters/performance-brief.md` | 一页版速查，写作前快速翻 |
| `characters/performance-card.template.json` | 人工卡模板 |
| `characters/performance-prompt.md` | 让 AI 按原文起草人工卡的提示词（必须人工复核） |
| `characters/cards/` | 人工卡目录（`<角色名>.json`） |
| `characters/characters.json` | 回填每个角色的 `scene_performance` 摘要（引用、覆盖格数、场景数、状态） |

## 5. 自动层边界与责任

- 自动层只产**候选**：说话人归属优先复用 `character_atlas._explicit_speaker`，但会排除“盯着/看着/对+姓名：”这类宾语误判；仍可能把无名说话人漏掉或归错，需要人工复核。
- “对话对象”优先取同段/邻段 100 字内最近的非说话人 S/A 角色；没有则用同章共现最多者回退，并标 `partner_inferred: true`、`relation_basis` 含“推测”。
- 真实情绪、表面情绪、潜台词、微表情泄露、表里反差、失控阈值、OOC 禁区：自动层没有证据时写「原文未提及」；规则判断写「推测」；人工卡写「人工确认」。
- 自动场景 `confidence` 为「原文线索（自动抽取，待人工确认）」；人工场景为「人工确认」。

## 6. 人工卡字段

照 `performance-card.template.json`：

```json
{
  "title": "角色场景表现卡",
  "characters": [{
    "name": "角色名",
    "aliases": [],
    "baseline": {
      "tone": {"default": "", "speed_volume": "", "syntax": "", "address_terms": [], "tics": []},
      "face": {"default_cues": []},
      "body": {"default_cues": [], "signature_actions": []},
      "behavior_defaults": [],
      "forbidden_phrases": [],
      "ooc_boundaries": []
    },
    "scenes": [{
      "scene_id": "m001", "chapter": 101, "scene_type": "日常/闲聊",
      "emotion": {"true": "", "surface": "", "intensity": 3, "bucket": "平静"},
      "partner_name": "", "partner_role": "亲密/平级", "audience": "私下",
      "context": "", "tone": {"speed_volume": "", "subtext": ""},
      "face": {"cues": [], "micro_leak": ""},
      "body": {"cues": [], "posture": "", "hands": ""},
      "behavior_choice": "", "contrast": "", "quote": "", "evidence": ""
    }],
    "contrasts": [],
    "ooc_boundaries": [],
    "suggestions": []
  }]
}
```

合并规则：按 `name`（或 `aliases`）匹配角色；人工基线字段覆盖自动字段；`scenes` 同 `scene_id` 覆盖、其余追加；非空 `forbidden_phrases` / `ooc_boundaries` / `contrasts` 合并去重；人工场景 `source=manual`、`confidence=人工确认`；空值不覆盖自动层；未在角色图谱中的角色会以 `pxNNN` 追加。

## 7. 写后检查项

`performance check` 只提示待复核项，不替代人工通读：

1. **表情套路词**：内置 14 条 AI 套路表达（嘴角勾起一抹弧度、眸色一暗、瞳孔骤缩、空气仿佛凝固等）。
2. **动作高频**：嘴角/眼神/眉头/叹了口气/点了点头/摇了摇头 在待检文本中出现 ≥4 次。
3. **禁用句 / OOC 禁区**：人工卡 `forbidden_phrases` + `ooc_boundaries` 命中即报。
4. **声线偏离**：待检文本对白平均句长 > 基线 ×1.8 或 < 基线 ×0.45 时提示（标“推测”）。

`--strict` 下发现待复核项返回退出码 2。

## 8. 试点读数（《乡村神医》630 章）

- 分析 42 个 S/A 角色；自动场景 384 条；人工卡 0（仅自动层，全部待人工确认）。
- 自动场景对白、场景分类、动作词来自原文；九宫格自动覆盖偏低（多数角色 1–3/9），原因：①多数对话未在同段点名对象，需回退“同章共现最多（推测）”；②自动角色关系边多为“亲密/平级”，缺“上级/权威”“敌对/陌生”关系；③自动情绪桶偏“平静”，压抑/爆发需要人工卡确认。
- 结论：自动层适合**发现候选与原句证据**，3×3 完整覆盖必须靠人工卡；先用 `performance-brief.md` / `performance-map.html` 看缺口，再按 `performance-prompt.md` 写 S 级角色卡。
## 9. S 级初稿卡流程（`characters/cards-draft/`）

- 初稿只取“姓名 + 说话标记”的显式归属对白，排除“盯着/看着/对+姓名：”等宾语误挂；仍可能漏对象或误判情绪，因此放 `cards-draft/` 且带 `draft: true`，**默认不被 scan 读取**。
- 复核步骤：逐条核对说话人、对象、情绪桶、场景类型、原句证据 → 补 `baseline` 的 OOC 禁区/禁用句与 `scenes` 的潜台词/微表情 → 删除 `draft` 字段 → 移入 `cards/` → 重跑 `performance scan --cards characters/cards --strict`。
- 未复核前不得把初稿称为“人工确认”；无证据字段继续写“原文未提及”。
