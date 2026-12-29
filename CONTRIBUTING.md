# 贡献指南

感谢你愿意改进《短中长篇小说文风深度拆解》（`novel-style-forge`）！

协作流程、分支、提交信息与发版规则统一见 [docs/GITHUB_STANDARD.md](docs/GITHUB_STANDARD.md)；首次建库与上传步骤见 [docs/GITHUB_PUBLISH_GUIDE.md](docs/GITHUB_PUBLISH_GUIDE.md)。

## 1. 提交 Issue

优先使用仓库的 Issue 模板：

- **Bug 报告**：说明 Python 版本、操作系统、执行的命令、完整报错、最小复现输入（请使用公版/自制文本，勿贴未公开小说全文）。
- **功能建议**：说明使用场景、期望产物、与现有模块的关系；如果是新拆解维度，请附字段口径与验收方式。

## 2. 本地开发

```bash
git clone https://github.com/<your-name>/novel-style-forge.git
cd novel-style-forge
python -X utf8 scripts/preflight_check.py
```

环境要求：

- Python 3.9+；**仅使用标准库**，不要引入第三方运行依赖。
- 所有读写文本使用 UTF-8。
- 脚本必须可从任意工作目录独立运行，不依赖当前路径。

## 3. 代码约定

- 面向所有脚本的通用约定：
  - 退出码：`0` 成功；`1` 参数/文件/JSON 错误；`2` `--strict` 或门禁发现必须处理的问题。
  - 自动层只给原文线索：缺失字段写「原文未提及」，推断写「推测/自动判断」，人工确认写「人工确认」；**不得编造设定或运行结果**。
  - 引文控制长度，附章节与短引文；报告证据句截断 ≤84 字。
  - 输出 HTML 使用 HTML5 + CSS3 + emoji + 原生 JS 自包含单文件，不引入外部库/网络资源，不依赖视口淡入动画，全部内容默认可见。
  - 新增人工卡模块时，提供 `*-card.template.json`、`*-prompt.md`，支持 `--cards` 与 `--strict`。
- 命名与 ID：
  - 复用现有 ID 口径：地点 `pNNN`、势力 `fNNN`、角色 `cNNN`、武器 `wNNN`、饰品 `aNNN`、货币 `mNNN`、武学 `arNNN`、秘籍 `mnNNN`、传承 `lnNNN`、关系 `mrNNN`、钩子 `hkNNN`。
  - 不另造重复实体；跨模块关联通过 ID 与 `entity_index.py` 对接。
- 修改 `SKILL.md` 时保持简洁；详细字段口径写进 `references/`，并确保 `SKILL.md` 有入口引用。

## 4. 新增/修改模块检查表

- [ ] 新脚本支持 `--help`，并在 `SKILL.md`、`README.md` 功能表、`references/` 手册与 `CHANGELOG.md` 同步更新。
- [ ] 更新 `scripts/deep_dive.py` 的 parser/dispatch（若属于 `deep_dive` 子命令）。
- [ ] 输出 JSON / MD / HTML / 一页版 / 人工卡模板 / 提示词（按模块需要）。
- [ ] HTML 顶部有返回 `index.html` 及相关模块的互链；无占位符残留；内联 JS 通过 `node --check`（如本机有 Node）。
- [ ] 用至少一本真实文本完整跑通，并记录在 PR 说明（不要提交小说原文与试跑产物）。
- [ ] 运行 `python -X utf8 scripts/preflight_check.py` 通过。

## 5. 分支与提交

```bash
git checkout -b feat/<short-name>
# 修改
git add .
git commit -m "feat: 简述改动"
```

提交信息建议使用 Conventional Commits：

- `feat:` 新功能 / 新模块
- `fix:` 修复
- `docs:` 文档
- `refactor:` 重构
- `test:` 测试
- `chore:` 工程/配置

## 6. Pull Request

- 一个 PR 聚焦一件事，说明**改了什么、为什么、如何验证**。
- 附上自检命令输出（`preflight_check.py` 或相关模块命令）。
- 不要在仓库中提交：小说原文、私密手稿、试跑产物（`book-map/`、`deep-dive/` 等）、`.env`、密钥、数据库、压缩包。
- 维护者合并前会检查：功能正确性、自动层边界说明、文档同步、许可证兼容性（MIT）。
- 合并策略默认 Squash merge，合并后删除分支；分支保护要求 `validate` 全矩阵通过，详细规范见 [docs/GITHUB_STANDARD.md](docs/GITHUB_STANDARD.md)。

## 7. 版权与许可

提交贡献即表示你同意以本仓库的 **MIT License** 授权你的贡献，并确认你拥有提交内容的合法权利。不要搬运他人受版权保护的代码、小说全文或独特表达。