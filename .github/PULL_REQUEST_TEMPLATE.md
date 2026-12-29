## 关联 Issue

Closes #

## 这个 PR 做了什么

<!-- 简要说明改动与原因；协作规范见 docs/GITHUB_STANDARD.md -->

## 类型

- [ ] feat：新功能 / 新模块
- [ ] fix：修复
- [ ] docs：文档
- [ ] refactor：重构
- [ ] test：测试
- [ ] chore：工程 / 配置

## 改动说明

- 

## 如何验证

```bash
python -X utf8 scripts/preflight_check.py
```

## 破坏性变更与回滚

- 是否破坏兼容：否 / 是（说明影响与迁移方式）
- 回滚方式：`git revert <commit>` / 其他

<!-- 附上相关模块命令与输出摘要；若涉及 HTML，请说明是否检查过链接与控制台 -->

## 提交前检查

- [ ] 已运行 `python -X utf8 scripts/preflight_check.py` 且退出码 0
- [ ] 未提交小说原文、试跑产物（`book-map/`、`deep-dive/` 等）、`.env`、密钥、数据库或缓存
- [ ] 新增/修改字段遵守「原文未提及 / 推测 / 人工确认」口径，未编造设定
- [ ] 已同步更新 `SKILL.md`、`README.md`、`references/`（如适用）
- [ ] 已更新 `CHANGELOG.md`（如适用）
- [ ] 我确认对本次贡献拥有合法权利，并同意以 MIT License 授权