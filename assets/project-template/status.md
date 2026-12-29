# 项目状态（唯一入口）

- 更新时间：尚未提交
- 项目：未命名项目（由 `project.json` 填写）
- 当前章节：第 0 章
- 已提交章节数：0

> 首次执行 `chapter_commit.py commit` 后，本文件会自动刷新为完整状态。
> 首次提交前：先完成 `writing_dna.py distill`、五份 DNA、`roles/roles.json`、`world/continuity.json`、`world/terminology.json`，再建索引、做分支推演、写 brief 与正文。

## 下一步

1. `writing_dna.py distill <对标文件或目录> --project <项目> --label "<作品-作者>"`
2. 人工填写 `style/writing-dna.md`、`language-dna.md`、`structure-dna.md`、`perspective-dna.md`、`visual-dna.md`、`style-soul.md`、`style-guide.md`
3. `style_forge.py check-state <项目>`
4. `search_index.py index <项目>`
5. `style_forge.py new-chapter <项目> --number 1 --title "<章节名>"`
6. 写完正文 → `gate_audit.py` → 填 `consistency.json` → 复跑 → `originality.py` → `chapter_commit.py commit`