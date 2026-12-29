# GitHub 上传与发布指南

本文档给首次把《短中长篇小说文风深度拆解》上传到 GitHub 的维护者使用。日常协作、分支、提交与发版规则以 [GITHUB_STANDARD.md](GITHUB_STANDARD.md) 为准。

## 1. 仓库定位

- **GitHub 仓库名**：`novel-style-forge`
- **中文展示名**：《短中长篇小说文风深度拆解》
- **当前版本**：`3.15.0`（Skill 内显示 `v3.15`）
- **仓库 Description**：

```text
《短中长篇小说文风深度拆解》——中文小说文风拆解、角色/世界观/武学/系统档案与受控仿写 Skill（v3.15）
```

- **Topics**：

```text
novel writing ai-agent skill chinese-webnovel fanqie story-analysis
```

> 仓库根目录就是 `novel-style-forge/` 这一层；`SKILL.md`、`scripts/`、`references/`、`assets/` 直接位于仓库根。

## 2. 上传前准备

1. 确认当前目录结构与 README 的“仓库结构”以及 `docs/DIRECTORY_STRUCTURE.md` 一致。
2. 清理缓存与试跑产物（云电脑/Linux/macOS）：

```bash
find . -type d -name '__pycache__' -prune -exec rm -rf {} +
find . -type f \( -name '*.pyc' -o -name '*.pyo' \) -delete
```

Windows PowerShell：

```powershell
Get-ChildItem -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force
```

3. 运行自检（Linux/macOS 用 `python3`，Windows 用 `python`）：

```bash
python3 -X utf8 scripts/preflight_check.py
```

4. 对照 `docs/RELEASE_CHECKLIST.md` 逐项确认：无小说原文、试跑产物、密钥、绝对路径、缓存与大文件。

## 3. 初始化 Git 并首次提交

在 `novel-style-forge/` 仓库根目录执行：

```bash
git init -b main
git add .
git status
git commit -m "chore: import《短中长篇小说文风深度拆解》v3.15.0"
git tag -a v3.15.0 -m "v3.15.0: 全局时间线与世界历史历程"
```

> 如本机未配置 Git 身份：
> ```bash
> git config user.name "<你的 GitHub 昵称>"
> git config user.email "<你的 GitHub 邮箱>"
> ```

提交前确认 `git status` 中没有 `book-map/`、`deep-dive/`、`chapters/`、`.forge/`、`.env`、数据库、压缩包或小说原文。

## 4. 在 GitHub 创建仓库

1. 打开 GitHub → **New repository**。
2. Repository name 填 `novel-style-forge`。
3. Description 填上面的中文描述；Visibility 选 Public（MIT 许可证允许公开使用；暂不公开可选 Private）。
4. **不要**勾选 “Add a README / .gitignore / license”，本仓库已自带，避免冲突。
5. 创建后按页面提示关联远端并推送：

```bash
git remote add origin https://github.com/<your-name>/novel-style-forge.git
git push -u origin main
git push origin v3.15.0
```

## 5. 发布 GitHub Release

1. 进入仓库 → **Releases** → **Draft a new release**。
2. 选择已推送的 tag：`v3.15.0`。
3. Title：`v3.15.0 — 全局时间线与世界历史历程`。
4. 正文：复制 `CHANGELOG.md` 中 `## [3.15.0]` 段落，并补充升级/回滚说明。
5. 勾选 **Set as the latest release**，发布。
6. 后续版本按 `docs/GITHUB_STANDARD.md` 第 6 节执行：先同步版本与 CHANGELOG，再打附注标签 `vX.Y.Z`。

## 6. 仓库设置（维护者清单）

- **About**：填写中文 Description 与 Topics。
- **Issues**：启用；使用 `.github/ISSUE_TEMPLATE/` 的 Bug/功能表单，空白 Issue 已在 `config.yml` 中关闭。
- **Discussions**：可选，用于使用问答。
- **Actions**：默认启用；`validate.yml` 在 push / PR / 手动触发时运行跨平台矩阵自检。
- **Branches / Branch protection**：保护 `main`，要求 PR 合并、要求 `validate` 全矩阵状态检查通过、分支需与 main 同步，禁止 force push 与删除。
- **Security**：启用 Private vulnerability reporting（如可用）与 Dependabot alerts；`dependabot.yml` 每月检查 GitHub Actions。
- **LICENSE**：GitHub 自动识别 MIT（仓库根 `LICENSE`）。
- **Releases**：只从通过 CI 的 tag 发布；标题与正文格式见 `GITHUB_STANDARD.md`。

## 7. 克隆后验证

```bash
git clone https://github.com/<your-name>/novel-style-forge.git
cd novel-style-forge
python3 -X utf8 scripts/preflight_check.py
python3 -X utf8 scripts/deep_dive.py --help
```

全部退出码 0 即完成首次发布。后续改动流程：

```bash
git checkout -b feat/<name>
# 修改并运行 python3 -X utf8 scripts/preflight_check.py
git add .
git commit -m "feat: ..."
git push -u origin feat/<name>
# 在 GitHub 开 PR；等待 validate 全矩阵通过，按 GITHUB_STANDARD.md 合并
```

## 8. 常见问题

- **`.gitignore` 把产物忽略了，`git status` 看不到测试输出？** 这是预期行为：试跑产物不入库，请另存到独立项目目录。
- **如何更新版本？** 同步 `VERSION`、`SKILL.md`、`README.md`、`CHANGELOG.md`、`docs/DIRECTORY_STRUCTURE.md`，运行 `preflight_check.py`，再按规范打新 tag 与发布 Release。
- **Windows 下中文乱码？** 使用 `python -X utf8`，并确保终端与文件均为 UTF-8。
- **GitHub Actions 在 Windows 上失败？** 工作流使用 `python -X utf8` 与跨平台命令；新增脚本避免依赖 PowerShell 专属语法或本地绝对路径。
- **云电脑/Linux 上路径与 Windows 不同？** 仓库代码不得写死 `E:\`、`F:\` 或 `/home/user/...` 绝对路径；测试输入用参数传入。