# 提交前检查清单（Release Checklist）

发布新版本或首次上传 GitHub 前，请逐项确认。

## 1. 内容清理

- [ ] 仓库中**没有**小说原文、私密手稿、试跑产物（`book-map/`、`deep-dive/`、`chapters/`、`.forge/`）。
- [ ] 没有 `.env`、API Key、密码、个人绝对路径、本地数据库（`*.sqlite` / `*.db`）。
- [ ] 没有 `__pycache__/`、`*.pyc`、`.DS_Store`、`Thumbs.db`、临时文件或压缩包。
- [ ] 示例引文均为公版/自制文本，单条引用 ≤30 字；没有未授权内容。
- [ ] 截图/示例报告（如新增）已脱敏。

## 2. 版本与文档

- [ ] `VERSION` 为新版本号（SemVer，如 `3.15.0`）。
- [ ] `SKILL.md` 标题与 frontmatter 的版本与 `VERSION` 一致（`v3.16` ↔ `3.15.0`）。
- [ ] `CHANGELOG.md` 顶部已写 `[版本] - 日期`，列出 Added / Fixed / Changed。
- [ ] `README.md` 功能表、仓库结构、安装与快速开始与实际一致。
- [ ] `README.md` 顶部「版本亮点」区按 SemVer **严格降序**，最新版本与 `VERSION` 一致并置顶；新条目插入顶部，未追加到底部，同一版本不重复，版本号写完整三段 `vX.Y.Z`。
- [ ] 新增/修改脚本已同步 `SKILL.md`、`references/` 对应手册。
- [ ] `LICENSE`、`CONTRIBUTING.md`、`CODE_OF_CONDUCT.md`、`SECURITY.md`、`docs/GITHUB_STANDARD.md` 存在且年份/联系方式无误。

## 3. 自动检查

```bash
python -X utf8 scripts/preflight_check.py
```

- [ ] `preflight_check.py` 退出码 0（含 README 版本亮点降序、最新置顶、无重复校验）。
- [ ] GitHub Actions `validate` 工作流全矩阵通过（Ubuntu/Windows × Python 3.9/3.13，首次 push 后检查 Actions 页）。
- [ ] 所有 `assets/**/*.json` 可解析。
- [ ] 核心 CLI `--help` 正常：`style_forge.py`、`deep_dive.py`、`gate_audit.py`、`book_scan.py`。
- [ ] 若修改了 HTML 生成逻辑：用无头浏览器或本地打开检查无控制台错误，链接无 404，无模板占位符残留。

## 4. 功能验收

- [ ] 用一本可用文本（公版/自制）跑通：
  - `book_scan.py scan`
  - `deep_dive.py characters/performance/plot/opening/craft/world/systems/martial/meridians scan；manual build --strict`
  - `deep_dive.py project init`、`project check --strict`、`project adopt`
  - `deep_dive.py spec build`、`spec verify`、`coach init`、`coach review`
  - `deep_dive.py policy`、`deep_dive.py index`
  - `pipeline.py plan/run/resume/status`（21 模块小样本跑通、失败交接卡与续跑）、`ops_audit.py audit --strict`
  - `style_forge.py init`、`gate_audit.py`、`originality.py`
- [ ] 修改 `project_space.py` / `entity_index.py` 时，检查按书名建目录、根入口跳转、未生成模块不可点、导航保护/恢复与 `project check --strict`。
- [ ] 修改 `style_spec.py` / `coach.py` / `report_policy.py` / `style_thresholds.py` 时，检查七参数口径、300 字验货、专名避让、报告政策幂等标记、题材 override 与 `--strict` 行为。
- [ ] 修改 `system_atlas.py` / `world_atlas.py` / `martial_atlas.py` / `meridian_atlas.py` / `performance_atlas.py` / `plot_atlas.py` 时，检查别名归并、`world_refs`、年龄阶段、互链与 `--strict` 行为。
- [ ] 修改 `meridian_atlas.py` / `meridians-data.json` 时：`meridians scan` 校验 20 经/362 经穴/125 要穴通过；页面能离线打开、默认任脉+对比模式、医学/武学/对比与正/背/侧视图切换正常；显式保留 GB/T 12346-2021（362，含印堂 GV24+）与 WHO 2008（361）差异说明；页面保留“教学示意，不构成诊疗建议”与“武学为小说设定”；不出现针刺深度等危险操作参数。
- [ ] 修改 `meridian_atlas.py` 时：场景回放 10 组可逐步切换并联动经脉/穴位；GB/WHO 口径切换后督脉穴数 29↔28、统计 362↔361；骨度三个滑块与脏腑层 toggle 无报错；单经写作卡导出/复制可用。
- [ ] 修改 `arts_atlas.py` / `arts-taxonomy.json` 时：`arts scan --strict` 至少 1 张有效人工卡且 0 坏卡；`arts taxonomy` 生成设计页；24 类总纲五域/接口/自洽六问齐全；人工卡不重复武学 7 类实体。
- [ ] 修改 `manual_forge.py` / `martial-manual-*.json` 时：`manual build --strict` 示例错误 0；境界 ≥3 且 level 连续、每境 7 项伤害+代价+突破+失败；每招有破解与消耗；风险有救治；关系有反制；四方认知/版本/钩子齐全；示例标 `原创示例`；HTML 无控制台错误。
- [ ] 生成报告中没有编造字段；缺失项显示「原文未提及」，推断显示「推测」。

## 5. Git 提交与发布

- [ ] `git status` 只包含预期文件，无大文件（单文件建议 ≤1MB，总计 ≤10MB）。
- [ ] 首次提交信息清晰，例如：`chore: import《短中长篇小说文风深度拆解》v3.16.0`。
- [ ] 打标签：`git tag -a v3.16.0 -m "v3.16.0：全局时间线与世界历史历程"`，推送到远端。
- [ ] GitHub 仓库 Description 填：《短中长篇小说文风深度拆解》——中文小说文风拆解、角色/世界观/武学/系统档案与受控仿写 Skill。
- [ ] GitHub Topics 建议：`novel`, `writing`, `ai-agent`, `skill`, `chinese-webnovel`, `fanqie`, `story-analysis`。
- [ ] 如启用 GitHub Release：标题 `v3.16.0 — 全局时间线与世界历史历程`，正文可直接用 `CHANGELOG.md` 对应段落。

## 6. 上传后复核

- [ ] GitHub 仓库首页能正确渲染 LICENSE、README、Actions。
- [ ] `git clone` 到全新目录后，`python -X utf8 scripts/preflight_check.py` 仍通过。
- [ ] 检查 Issues / PR 模板可用、空白 Issue 已关闭、Dependabot 已启用，Actions 权限为默认只读即可。
- [ ] 仓库体积与语言统计符合预期（Python + Markdown + JSON）。