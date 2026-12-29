# 28 · 人情味拆解（human_texture v1.0 / Skill v3.16）

## 定位

把“人情味”拆成可统计、可复核、可进化的三层结构，服务仿写陪练写前约束与写后检查，不复制原句、不编造事实。

- **L0 通用手法本体**：`assets/human-texture-taxonomy.json`，5 手法（借物传情 / 留白不解释 / 口是心非 / 小动作泄密 / 日常烟火气）、4 场景（饭桌·饮食 / 病中·照料 / 离别·重逢 / 冲突·和解）、3 反例（情绪说明书 / 战斗流水账 / 说教·总结升华）、终审三问、25 格 schema；**零专名**。
- **L1 题材包**：称谓 / 时间词 / 场景词（仙侠修真、都市现代、古代历史、通用），按 `book-profile.json` 题材自动选择。
- **L2 单书层**：`_forge/book-profile.json` 的 `human_texture` 段 + `_forge/book-lexicon.json` 的 `human_texture` 段 + `_forge/feedback.jsonl`；单书专名、新候选只进 L2。

## 自识别六步

1. 章节规范化（复用 `book_scan.load_book`）；
2. 题材与称谓自识别（`book-profile.genre` → L1 题材包，文本线索兜底）；
3. 逐句手法/场景归类（线索词 + 对白 + 上下文触发）；
4. 本书反例自动发现（3 类 L0 反例 + 正则新短语）；
5. 去噪分级（动作/留白须带情绪触发；战斗句降权；反例不进正例）；
6. 25 格多样采样（5 手法 × 5 场景，优先每格 1 条高置信；无高置信显式标缺口，不补造）。

## 自动进化闭环

- **L2 自动添加**：新手法（如拍肩/咬唇）、新场景（如门口/路上）、新反例短语、新称谓、新时间词达到阈值后自动写入 `book-lexicon.json` 的 `human_texture.auto_added`，带 `count / chapters / sample_quote / status=auto_l2 / needs_review`，只影响本书；
- **人工反馈**：`deep_dive.py learn record <deep-dive> --kind reject|accept|rename --module human_texture --target <候选/手法>`；重跑 `human_texture` 立即生效；
- **确认率调权**：按 target 统计 `accept/reject`，Beta(2,2) 平滑；样本不足只标 `needs_review`，低确认率降权、高确认率升权；
- **跨书复现**：技能级 `state/human-texture-ledger.json` 按 `book_id` 去重计书数；≥2 本生成 L1 提议，≥3 本生成 L0 提议；只写 `proposals.json`，不自动写 L0；
- **晋升/回滚**：`human_texture.py promote <deep-dive> --scope l1 --apply --confirm-l1`（L0 需 `--confirm-global`）；晋升写入 `assets/human-texture-learned.json` 并备份，可 `rollback --backup`；
- **版本化**：每次扫描写 `human-texture/rules.json`（规则快照）、`run-manifest.json`（输入哈希/规则版本/参数/seed），旧规则自动备份 `rules.bak-*.json`。

## 复跑命令

```bash
python -X utf8 scripts/human_texture_full.py "<小说txt>" "<项目目录>"
python -X utf8 scripts/deep_dive.py human-texture scan "<小说txt>" --out "<项目目录>"
python -X utf8 scripts/human_texture.py query "<deep-dive>" --technique T2
python -X utf8 scripts/human_texture.py promote "<deep-dive>" --scope l1 --apply --confirm-l1
python -X utf8 scripts/human_texture.py rollback --backup "assets/backups/human-texture-learned.<时间>.json"
```

## 产物

`deep-dive/human-texture/`：`human-texture-map.json/md`、`human-texture.html`、`human-texture-brief.md`、`rules.json`、`run-manifest.json`、`proposals.json`、`cards/human-texture-card.template.json`。

## 边界

- 自动归类与置信度只是候选，必须回原文复核；
- 引用原文单条 ≤30 字；不复制人物专名/关系/桥段；
- L0 零专名自动守卫：用本书主角名扫描 L0，命中即报违规；
- 无高置信样本显式标缺口，不补造；
- 单书反馈不能直接改 L0；跨书 L1/L0 晋升必须显式确认。
