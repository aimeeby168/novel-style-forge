# GitHub 仓库规范

> 适用仓库：`novel-style-forge`（《短中长篇小说文风深度拆解》）  
> 当前版本：`3.23.0`（Skill 内显示 `v3.23.0`）  
> 默认分支：`main` ｜ 许可证：MIT ｜ 运行依赖：仅 Python 标准库

本文是仓库的统一协作规范，覆盖仓库信息、分支、提交、Issue、PR、版本发布、CI、安全与版权。所有维护者和贡献者按此执行；与旧文档冲突时以本文为准。

---

## 1. 仓库基础规范

| 项目 | 规定 |
|---|---|
| 仓库名 | `novel-style-forge`（全小写、连字符分隔，不随意改名） |
| 中文展示名 | 《短中长篇小说文风深度拆解》 |
| 仓库根目录 | 就是 `novel-style-forge/` 这一层，`SKILL.md`、`scripts/`、`references/`、`assets/` 直接在根下 |
| 默认分支 | `main`（唯一长期分支，不建 `master`） |
| 许可证 | MIT，根目录保留 `LICENSE`，版权行年份随维护更新 |
| 语言与编码 | Python 3.9+；所有文本 UTF-8；Unicode 文件统一 LF |
| 仓库 Description | 《短中长篇小说文风深度拆解》——中文小说文风拆解、角色/世界观/武学/系统档案与受控仿写 Skill |
| Topics | `novel`、`writing`、`ai-agent`、`skill`、`chinese-webnovel`、`fanqie`、`story-analysis` |
| 运行边界 | 本地离线运行，不联网、不上传文本、不调用外部 API；不提交小说原文、私密手稿、试跑产物 |

---

## 2. 分支规范

- `main` 为受保护分支：开启 PR 合并、禁止 force push、禁止直接删除；新手/贡献者只通过 PR 合入。
- 一个任务一个分支，从最新 `main` 切出，合并后删除。

| 分支前缀 | 用途 | 示例 |
|---|---|---|
| `feat/` | 新功能、新拆解模块 | `feat/plot-ledger-v2` |
| `fix/` | 修 Bug | `fix/windows-utf8-output` |
| `docs/` | 只改文档 | `docs/github-standard` |
| `refactor/` | 不改行为的重构 | `refactor/deep-dive-dispatch` |
| `test/` | 测试与验收脚本 | `test/manual-gold-set` |
| `chore/` | CI、配置、依赖、发布杂务 | `chore/ci-matrix` |

- 分支名只用小写字母、数字、`-`，不超过 40 字符；不写中文、空格、姓名或日期。
- 单人维护时也走“分支 → 自检 → PR/合并”流程；如直接推 `main`，必须先本地跑通 `preflight_check.py` 且不跳过 CI。

---

## 3. 提交规范（Conventional Commits）

格式：

```text
<type>(<scope>): <中文简述≤50字>

<body：为什么改、改了什么、影响范围>

<footer：BREAKING CHANGE 或 Closes #123>
```

| type | 用途 |
|---|---|
| `feat` | 新功能 / 新模块 / 新命令 |
| `fix` | 修复 Bug 或错误输出 |
| `docs` | README、SKILL、references、docs、模板文案 |
| `refactor` | 重构，不改变外部行为 |
| `test` | 测试、验收样例、冒烟脚本 |
| `chore` | CI、Git 配置、版本号、发布杂务 |

- `scope` 可选，推荐用模块名：`manual`、`enemies`、`coach`、`project`、`ci`、`docs`、`release`。
- 主题用中文写清楚“做了什么”，不用“update”“修改一下”这类空话。
- 破坏兼容或改变输出结构时，在 footer 写 `BREAKING CHANGE: <影响与迁移方式>`。
- 一次提交只做一件事；不把功能改动、格式化、文档重写混在一个提交里。

示例：

```text
feat(manual): 新增能力单元效果词表与证据包
fix(enemies): 清洗敌方候选中的地点与动作噪声
docs(github): 统一仓库协作与发布规范
```

---

## 4. Issue 规范

- 提交前先搜索已有 Issue；统一使用 `.github/ISSUE_TEMPLATE/` 表单，**关闭空白 Issue**。
- Bug 必填：版本、系统、Python 版本、命令、期望结果、实际报错/退出码、最小复现输入。
- 功能建议必填：使用场景、期望命令/字段/产物、与现有模块的关系、验收方式。
- 严禁在 Issue 中粘贴未公开小说全文、私密手稿、密钥、个人路径或敏感数据；复现只用公版/自制短文本。
- 推荐标签：
  - 类型：`bug`、`enhancement`、`documentation`、`question`
  - 状态：`duplicate`、`wontfix`、`invalid`、`blocked`
  - 优先级：`priority:high`、`priority:medium`、`priority:low`
  - 协作：`good first issue`、`help wanted`
- 维护者应在 7 天内给出初步分类/回应（尽力而为，不承诺 SLA）；确认复现后补标签与里程碑。

---

## 5. Pull Request 规范

- 一个 PR 只解决一件事；标题同样使用 Conventional Commits，例如 `feat(coach): 增加跨模块写前约束包`。
- PR 描述必须填写 `.github/PULL_REQUEST_TEMPLATE.md`：改了什么、为什么、如何验证、关联 Issue、是否破坏兼容、如何回滚。
- 必须满足：
  - [ ] `python -X utf8 scripts/preflight_check.py` 退出码 0。
  - [ ] 涉及模块的 CLI 命令已实跑，并把命令与输出摘要贴进 PR。
  - [ ] 新增/修改字段符合「原文未提及 / 推测 / 人工确认」口径，不编造设定。
  - [ ] 已同步 `SKILL.md`、`README.md`、`references/`、`CHANGELOG.md`（按改动适用情况）。
  - [ ] 不包含小说原文、试跑产物、`.env`、密钥、数据库、缓存、压缩包。
  - [ ] 同意以 MIT License 授权本次贡献，并确认拥有合法权利。
- 合并策略：默认 **Squash merge**，合并后 PR 分支自动删除；合并前 `validate` 矩阵必须全绿。
- 破坏性变更需维护者明确批准，并在 `CHANGELOG.md` 标 `Changed` / `BREAKING`。
- 单人仓库可自审，但必须等 CI 通过；他人 PR 至少 1 位维护者 Approve。

---

## 6. 版本与发布规范

采用仓库级 [SemVer 2.0.0](https://semver.org/lang/zh-CN/)：

- `MAJOR`：不兼容的 CLI/数据 schema/产物结构变更；
- `MINOR`：向后兼容的新模块、新能力、新增字段；
- `PATCH`：向后兼容的 Bug 修复、文档/提示词修正。

发版必须同步以下位置，缺一不可：

1. `VERSION`：写 `X.Y.Z`（不带 `v`）。
2. `SKILL.md`：标题与 frontmatter/描述为 `vX.Y`（与 `VERSION` 对应）。
3. `README.md`：顶部版本徽章、版本说明、底部当前版本；**顶部「版本亮点」区必须按 SemVer 严格降序排列，最新版本置顶**（如 `v3.22.2` → `v3.22.1` → `v3.22.0` → …），新版本一律**插入顶部**，禁止追加到底部或按更新时间乱序；每个版本只保留一条，版本号统一写完整三段 `vX.Y.Z`（历史 `vX.Y` 视同 `vX.Y.0`）；由 `preflight_check.py` 强制校验，不通过不得发版。
4. `CHANGELOG.md`：顶部新增 `## [X.Y.Z] - YYYY-MM-DD`，按 Added / Changed / Fixed / Docs 分类。
5. `docs/DIRECTORY_STRUCTURE.md`：新增/改名文件与目录树同步。
6. `docs/RELEASE_CHECKLIST.md`：逐项打勾；`preflight_check.py` 退出码 0。

Git 标签与 Release：

- 标签统一 `vX.Y.Z`（如 `v3.15.0`），使用附注标签 `git tag -a vX.Y.Z -m "..."`，推送到远端后不改写。
- 预发布用 `vX.Y.Z-rc.1`，GitHub Release 勾选 Pre-release。
- GitHub Release 标题：`vX.Y.Z — <一句话主题>`；正文直接取 `CHANGELOG.md` 对应版本段落，并附升级/回滚说明；如列多个版本，同样按版本号降序（最新在前）。
- 不把未通过 CI 的提交打成正式 Release；发布后复核 Release 附件与源码包可下载。

发布命令示例：

```bash
python -X utf8 scripts/preflight_check.py
git checkout main && git pull --ff-only
git tag -a v3.15.0 -m "v3.15.0: 全局时间线与世界历史历程"
git push origin v3.15.0
```

---

## 7. CI 与质量门禁

- `.github/workflows/validate.yml` 在 `push` / `pull_request` 到 `main` 以及手动触发时运行。
- 矩阵：`ubuntu-latest`、`windows-latest` × Python `3.9`、`3.13`；权限 `contents: read`，不使用写权限或仓库密钥。
- 通过标准：
  1. `preflight_check.py` 全部 OK（必要文件、版本、frontmatter、Python 语法、JSON 资源、CLI 自检）。
  2. 核心脚本与 `deep_dive.py` 子命令 `--help` 冒烟全部退出码 0。
  3. 所有 `assets/**/*.json` 可解析。
- 新增/修改脚本时不得引入第三方 Python 运行依赖；必须从任意工作目录独立运行，不依赖本地绝对路径。
- 新增 HTML 生成逻辑时，需人工离线打开验证：无控制台错误、链接无 404、无模板占位符残留、移动端可用、不依赖视口淡入动画。
- 分支保护必须将 `validate` 全矩阵设为 Required check；禁止绕过 CI 合并。

---

## 8. 安全、隐私与版权规范

- 漏洞与隐私问题走 `SECURITY.md` 流程，优先启用仓库 **Private vulnerability reporting**，不在公开 Issue 贴利用细节或敏感数据。
- 禁止提交：小说原文/手稿、试跑产物（`book-map/`、`deep-dive/`、`chapters/`、`.forge/`）、`.env`、密钥、数据库、压缩包、个人绝对路径。
- 自动产物的引文遵守：单条 ≤30 字原文短证，报告证据句 ≤84 字，必须可回查原文；缺失写「原文未提及」，推断写「推测/自动判断」，人工确认写「人工确认」。
- 自动拆解不得推断作者现实生平、人格或隐私，只分析叙述者/隐含作者。
- 许可证边界：MIT 覆盖本仓库代码与文档；不授予任何输入小说原文、第三方作品或商标的版权许可。贡献者须确认自己拥有提交内容的合法权利。
- 不在仓库里写死个人 GitHub 用户名、内网地址、真实路径或私人联系方式；联系方式统一放 `SECURITY.md` 的公开入口。

---

## 9. 仓库文件与目录规范

根目录必备：

```text
README.md  SKILL.md  LICENSE  VERSION  CHANGELOG.md
CONTRIBUTING.md  CODE_OF_CONDUCT.md  SECURITY.md
.gitignore  .gitattributes  .editorconfig
```

`.github/` 必备：

```text
.github/
├── workflows/validate.yml
├── ISSUE_TEMPLATE/
│   ├── config.yml
│   ├── bug_report.yml
│   └── feature_request.yml
├── PULL_REQUEST_TEMPLATE.md
└── dependabot.yml
```

`docs/` 必备：

```text
docs/
├── DIRECTORY_STRUCTURE.md
├── GITHUB_STANDARD.md       # 本文，仓库协作规范
├── GITHUB_PUBLISH_GUIDE.md  # 首次建库与上传步骤
└── RELEASE_CHECKLIST.md     # 发版逐项检查
```

- 文件命名：脚本/资源用小写英文 + 连字符或下划线（与现有目录一致）；文档用大写英文名；中文只用于内容，不用于仓库路径和分支名。
- 单文件建议 ≤1 MB，仓库保持轻量；大文件/生成物一律不入库。
- 修改目录结构或文件名时，同步 `docs/DIRECTORY_STRUCTURE.md` 与 `SKILL.md` 技能目录树。
- 不把 `examples/` 里的示例改成真实小说原文；示例只用公版/自制文本并标注来源。

---

## 10. GitHub 仓库设置清单（维护者）

- [ ] About 已填中文 Description 与 Topics。
- [ ] Issues 开启，空白 Issue 关闭，模板可用；Discussions 可选开启。
- [ ] Actions 开启；`validate` 在 push / PR 上运行正常。
- [ ] `main` 分支保护：Require PR、Require status checks → `validate` 全矩阵、Require branches up to date、禁止 force push / 删除。
- [ ] Security → Private vulnerability reporting 开启（如可用）。
- [ ] Dependabot alerts / security updates 开启；Dependabot 每月检查 GitHub Actions。
- [ ] LICENSE 被 GitHub 识别为 MIT；Release 页面可看到最新版本。
- [ ] 若以后启用 GitHub Pages / Wiki，须在 README 增加入口并同步本文档。

---

## 11. 每个 PR 的最小自检命令

```bash
cd novel-style-forge
python -X utf8 scripts/preflight_check.py
python -X utf8 scripts/deep_dive.py --help
python -X utf8 scripts/deep_dive.py project check '/path/to/试点项目' --strict
```

以上全部退出码 0，再提交 PR。发布前再逐项对照 `docs/RELEASE_CHECKLIST.md`。