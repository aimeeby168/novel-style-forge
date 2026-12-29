# 短剧改编输出格式 v2（结构化流水线）

> 小说正文通过 `gate_audit.py` 与 `originality.py` 后，进入短剧结构化流水线。
> 目标：把“小说 → 大纲 → 人物 → 美术 → 剧本 → 分镜 → 视频提示词”拆成可校验的 JSON 阶段，而不是直接写散文式剧本。

## 0. 工具入口

```powershell
python -X utf8 "$S\shortdrama.py" init "<短剧目录>" --title "<剧名>" --genre "<题材>" --episode-count 12
python -X utf8 "$S\shortdrama.py" check "<短剧目录>" --strict
python -X utf8 "$S\shortdrama.py" render "<短剧目录>"
python -X utf8 "$S\shortdrama.py" export "<短剧目录>" --format all
```

模板位于 `<skill_dir>\assets\shortdrama-template\`。

## 1. 五类 JSON 文件

| 文件 | 作用 | 关键字段 |
|---|---|---|
| `drama.json` | 项目设定 | `title`、`genre`、`platform`、`episode_count`、`episode_duration_sec`、`aspect_ratio`、`logline` |
| `outline.json` | 分集大纲 | `world`、`main_conflict`、`episodes[].{ep,title,hook,synopsis,beats,payoff,next_hook}` |
| `characters.json` | 人物小传 | `roles[].{id,name,address,identity,goal,fear,secret,arc,voice,appearance}` |
| `art.json` | 美术风格圣经 | `style_bible.{visual_style,tone,palette,lighting,camera,negative}`、`characters[].{id,ref_prompt,outfit,consistency_tokens}`、`locations[].{id,name,ref_prompt,lighting}` |
| `script.json` | 分场剧本 | `episodes[].scenes[].{scene_no,location_id,time,characters,goal,conflict,turn,action,dialogue,hook_end}` |
| `storyboard.json` | 分镜与视频提示词 | `shots[].{shot_id,ep,scene_no,duration_sec,shot_size,camera,visual,action,dialogue,sfx,seedance_prompt}` |

## 2. 质量门（`shortdrama.py check`）

- **大纲**：集号合法且不重复；每集必须有 `hook`、`synopsis`、`next_hook`；已填集数少于 `episode_count` 只警告，不阻断。
- **人物**：`id` 唯一，`name` 必填；`goal/fear/voice` 缺失警告。
- **美术**：`style_bible` 不得缺项；每个角色应有定妆条目；剧本引用的地点必须在 `art.locations` 中登记。
- **剧本**：每场必须有 `goal / conflict / turn`；角色与台词说话人必须在 `characters.json` 登记（“旁白”“群演”例外）；每集至少一场 `hook_end=true`。
- **分镜**：每场至少一个镜头；`shot_id` 唯一；时长 1–12 秒（超出警告）；景别必须是 `大远景/远景/全景/中景/中近景/近景/特写/大特写`；每集总时长建议落在 `episode_duration_sec` 区间；`seedance_prompt` 为空只警告，导出时会自动拼接。
- `--strict`：非 `PASS` 返回 2。

## 3. 报告与导出（输出到 `reports/`）

- `quality-gate.md` / `quality-gate.json` / `quality-gate.html`（HTML5+CSS3+JS+emoji，可筛选 fail/warn）
- `storyboard.md`：分镜表
- `export-seedance.json` / `export-seedance.md`：逐镜 Seedance 2.5 提示词，包含人物固定特征、场景、光线、运镜、对白口型、画幅、负向提示词
- `export-h3.json` / `export-h3.md`：H3 结构（集 → 场 → 镜）的通用结构化导出，便于导入支持该结构的工具

## 4. 改编铁律

1. 保留原章节的因果链、角色动机和结尾钩子；只压缩，不改人物选择逻辑。
2. 心理描写必须外化为动作、对白、潜台词、道具或环境；不能直接配音“他心里很痛苦”。
3. 每场必须有戏剧目的：推进冲突 / 揭示人物 / 埋设钩子；三者都没有就删。
4. 对白要口语、短句、能演；删除小说里的解释性旁白。
5. 保留称呼规则：人物表写清常用称呼，台词按角色关系使用。
6. 画面中不要出现无法生成或无法拍摄的抽象内容。
7. 角色视觉特征写入 `consistency_tokens`，同一角色跨镜头不得随意换装/换脸型。