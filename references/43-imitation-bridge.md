# 43 · 拆解 → 仿写桥接层（v3.28.0）

> 本 Skill 只做拆解任务，最终目的是帮助仿写文风。本层不新增拆解维度，而是把 v3.27 的三份拆解产物压成可直接用于写前与写后验货的「仿写桥接包」。

## 1. 三层转译

| 拆解产物 | 桥接输出 | 仿写用途 |
|---|---|---|
| `narrator-profile.json` | 写前约束卡（14 维档位 + 煽情度区间 + 组合禁忌 + 固定资产） | 写前定叙述者声线；写后查煽情度是否越界、零度叙事禁忌 |
| `coding-report.json` | 章节施工模板（章型配方、H1–H8 钩子轮换、场景停留、L4 目标区间） | 写前定本章型/钩子/句段目标；整章写后查 L4 与章末钩子 |
| `style-gap.json` | 换风格动刀清单（主攻 1–2 层、主攻项、硬指标、其余层锁定） | 写前只改主攻层；写后查 AI 副词/比况词等可测硬指标 |

缺少任一来源就跳过对应小节，不报错、不伪造；三份全缺时 `build` 返回 2。

## 2. 命令

```bash
# 生成桥接包（<项目>/deep-dive/imitation-pack/imitation-pack.{json,md,html}）
python -X utf8 scripts/imitation_bridge.py build "<项目或deep-dive>"
python -X utf8 scripts/deep_dive.py imitation build "<项目>"

# 对试稿单独验货（有 warn 返回 1）
python -X utf8 scripts/imitation_bridge.py check "<项目>" --draft "<试稿.txt>"

# 写前：coach brief 自动读取并写入 write-brief.md 的「1.5 仿写桥接包」节
python -X utf8 scripts/coach.py brief "<项目>/deep-dive"

# 写后：style_spec verify 自动附带「🧩 仿写桥接检查」节，并写入 fixes
python -X utf8 scripts/style_spec.py verify "<项目>/deep-dive" --draft "<试稿.txt>"

# 写后：coach review 自动把桥接预警计入跨模块 warn / 重写指令
python -X utf8 scripts/coach.py review "<项目>/deep-dive" --stage 1 --draft "<试稿.txt>"
```

`coach init` 若发现三份拆解产物齐备，会顺带生成桥接包；`coach brief` 每次重算桥接包（不落盘）并写入写前约束包。

## 3. 自动验货规则

| 区域 | 规则 | 证据等级 |
|---|---|---|
| `narrator` 煽情度 | 用 `narrator_profile.analyze_chapter` 同口径估算煽情度，超出 `[floor(mean-1), ceil(mean+1)]` 判 warn | 词表代理 |
| `narrator` 零度禁忌 | B1 含“零度叙事”且试稿 heat≥3 判 warn | 词表代理 |
| `coding_l4` | 平均句长/短句占比/长句占比/对白占比/单段中位/单句成段频率对照 L4 目标区间；<800 字只记录 info | 固定口径，可复算 |
| `coding_hook` | ≥800 字才判章末钩子；H8 且目标有常用非 H8 钩子判 warn | 启发式候选 |
| `style_gap` | 仅自动判断 `ai_word_per_1000`（≤）与 `simile_per_1000`（≤/≥）；`top10_mention_share` 等需整章统计，标 info 交由人工 | 词表计数 |

短试稿（300 字验货）只让词汇类硬指标与煽情度参与 warn，L4/钩子只记录，避免误伤。

## 4. 怎么写前用

1. 先确认三份拆解产物里的人工卡已定稿（尤其 narrator 14 维与 coding 的章型/钩子）。
2. `coach brief` 后打开 `coach/write-brief.md`「1.5 仿写桥接包」：写前贴叙述者约束、章型/钩子配方、主攻层与硬指标。
3. 写的时候只动主攻 1–2 层，其余层保持旧作；角色方言等 `fixed_assets` 不要磨平。
4. 写完先跑 `spec verify` 与 `coach review`，按「仿写桥接检查」逐项改，再跑 `gate_audit` / `originality`。

## 5. 边界

1. 所有自动验收都是拆解线索的代理：煽情度是词表 + 叹号/问句估算，L4 是抽样基线外推，钩子是启发式，热指标只覆盖词汇类。
2. 不判断“是否真的换题”，也不判断文学质量；只提示偏离拆解约束的地方。
3. 不往本 Skill 加写正文、写细纲、管连载状态的功能；写正文仍交给写作侧项目（如 `novel-direction-forge`）。
4. `coach review` 历史兼容：`coach-map.json.source` 被健康修复写成字符串时，回退读取 `spec/style-spec.json.source.path`，不再崩溃。

## 6. 验收

- 两样本可 `build`：晚唐三源齐全；氪金仅 narrator 时其余小节标未生成且不报错；全无来源的项目返回 2。
- `coach brief` 的 `write-brief.md`/`write-brief.json` 含 `imitation` 模块与「1.5」节。
- 构造高煽情 + 高 AI 词 + 高比况词试稿：`imitation_bridge check` 返回 1 且三条 warn 命中；`spec verify` 报告出现「🧩 仿写桥接检查」并入 `fixes`；`coach review` 把预警计入跨模块 warn 与重写指令。
- 三个新/改 HTML（imitation-pack / verify-300 / coach 页）内嵌 JS `node --check` 通过；两样本 `project check --strict` 0 失效链接、0 孤儿页；源与安装副本 `preflight_check.py` 通过。
