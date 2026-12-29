# 20 · 拆解项目文件夹与导航路径（v3.6）

本手册解决“Skill 安装到新环境后，用户只说拆解某本小说，产物散落/链接失效”的问题。

---

## 1. 统一目录约定

每次拆解指定小说，先建一个**按小说名命名的项目文件夹**，全部产物都放进去：

```text
<拆解输出根>/
└── <小说名>/                         # 拆解项目目录
    ├── project.json                  # 书名、源文件、创建/更新时间
    ├── index.html                    # 项目根入口：自动跳到 deep-dive/index.html
    ├── book-map/                     # L0 全书测绘
    │   ├── book-map.json
    │   ├── chapter-metrics.csv
    │   ├── book-map.md
    │   └── book-map.html
    └── deep-dive/                    # 所有深拆模块的唯一输出根
        ├── index.html                # ★ 项目总览（已生成模块可点，未生成灰色不可点）
        ├── entity-index.json
        ├── world/ · characters/ · plot/ · craft/ · systems/ · martial/
        ├── opening/ · enemies/ · tags/ · knowledge/ · spec/ · coach/
        └── plan/ · inputs/ · cards/ · themes/ · author-profile.*
```

- **拆解输出根默认值**：`<源小说所在目录>/小说拆解/`。可用 `--root` 指定，或设环境变量 `NOVEL_FORGE_PROJECTS_ROOT`。
- **项目名来源**：默认取源文件名（无扩展名），去掉 ` - 作者`、`_完结`、`(全本)` 等后缀；`--name "书名"` 可手动指定。非法字符会替换为 `_`。
- **同名处理**：同源项目复用原目录；同名不同源或已有非项目目录时自动用 `-2`、`-3`，不覆盖旧项目。
- **唯一例外**：`performance scan` 的 `--out` 传 `<拆解项目目录>\deep-dive\characters`，其余深拆模块一律 `--out "<拆解项目目录>\deep-dive"`。

---

## 2. 命令

```powershell
$S = "<skill_dir>\scripts"

# 新建（或复用）项目，--json 便于 Agent 解析路径
python -X utf8 "$S\deep_dive.py" project init "<小说.txt 或章节目录>" --root "<拆解输出根>" --json

# 接管已有项目目录（补齐 project.json 与根入口，不移动内部文件）
python -X utf8 "$S\deep_dive.py" project adopt "<已有项目目录>" --source "<小说>" --name "<书名>"

# 检查结构与导航链接；--strict 有失效链接返回 2；--fix-links 把失效链接改为不可点文本
python -X utf8 "$S\deep_dive.py" project check "<拆解项目目录>" --strict
```

`project init` 输出：

| 字段 | 含义 |
|---|---|
| `project_dir` | 小说名项目目录 |
| `book_map_dir` | `book-map/` 绝对路径 |
| `deep_dive_dir` | `deep-dive/` 绝对路径 |
| `entry` | 根 `index.html` |
| `dashboard` | `deep-dive/index.html` |
| `reused` | 是否复用了同源已有项目 |

---

## 3. 导航为什么不会再 404

1. **相对路径基准固定**：所有报告都固定在 `deep-dive/<模块>/`，它们写的 `../index.html`、`../world/world-map.html` 只在 `deep-dive/` 作为唯一输出根时成立；把 `book-map/` 与 `deep-dive/` 统一放进 `<小说名>/`，整个文件夹可整体移动/复制/备份，链接仍有效。
2. **根入口跳转**：`<小说名>/index.html` 用 `<meta http-equiv="refresh">` 跳到 `deep-dive/index.html`，用户打开项目文件夹或根入口都能进入总览。
3. **未生成模块不可点**：`deep-dive/index.html` 中已生成模块是 `<a class="card">`，未生成模块是 `<div class="card missing">`（灰色虚线、不可点击），不会跳到不存在的文件。
4. **自动重建总览**：每次 `deep_dive.py` 子命令成功后，自动重建 `deep-dive/index.html` 并注入报告政策段，卡片状态与当前已生成文件一致。
5. **导航保护 `guard_links`**：
   - 报告里硬编码跳向尚未生成模块的 `<a href="../systems/system-map.html">` 会被改成 `href="../index.html"`，保留 `data-target` 与提示“该模块尚未生成，点击回项目总览”；点它只会回到总览，不会 404。
   - 对应模块补生成后，下一次 `deep_dive.py` 成功执行会自动把 `href` 恢复为原直链，并移除 `data-target` / `data-nsf-pending`。
   - 该处理只作用于 `deep-dive/**/*.html`，不改 JSON/MD 内容；幂等，可反复执行。
6. **空项目先有占位页**：`project init` 在没有报告时先放一个占位 `deep-dive/index.html`，因此报告即使先生成，`../index.html` 也始终存在。

---

## 4. 安装后推荐执行顺序

```powershell
python -X utf8 "$S\deep_dive.py" project init "<小说>" --root "<输出根>"
# 读取输出里的 book_map_dir / deep_dive_dir / dashboard
python -X utf8 "$S\book_scan.py" scan "<小说>" --out "<book_map_dir>" --label "<书名>"
python -X utf8 "$S\deep_dive.py" world scan "<小说>" --book-map "<book_map_dir>\book-map.json" --out "<deep_dive_dir>"
python -X utf8 "$S\deep_dive.py" characters scan "<小说>" --book-map "<book_map_dir>\book-map.json" --out "<deep_dive_dir>"
python -X utf8 "$S\deep_dive.py" performance scan "<小说>" --book-map "<book_map_dir>\book-map.json" --out "<deep_dive_dir>\characters"
# …其余模块同 deep_dive_dir
python -X utf8 "$S\deep_dive.py" index "<deep_dive_dir>"
python -X utf8 "$S\deep_dive.py" project check "<project_dir>" --strict
```

给用户展示时，优先打开 `<project_dir>\index.html` 或 `<deep_dive_dir>\index.html`。

---

## 5. 边界与排查

- `project check --strict` 只把“指向不存在相对目标的 href”算失效；指向未生成模块但已被 `guard_links` 改回总览并保留 `data-target` 的锚点算“待补模块”，不算失效。`project check` 会显示 `pending_module_links` 数量（JSON）。
- `--fix-links` 是手动兜底：把失效锚点直接改成不可点击 `<span>`，适合项目已定稿、不再补模块时；它不会保留恢复能力，正常流程不需要用。
- 若手动改过目录名/移动过 `deep-dive/` 下的报告导致链接失效，先跑 `deep_dive.py index "<deep_dive>"` 重建总览，再跑 `project check --strict`；模块导航链接会在下一次 `deep_dive.py` 成功后按目标是否存在自动保护/恢复。
- 源小说文件本身不会被复制进项目目录；`project.json` 只记录绝对路径。源文件被移动后只影响“追溯到源”，不影响已有报告与链接。