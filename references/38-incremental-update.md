# 38 · 连载增量更新（incremental_update.py，v3.25.0）

## 定位

长篇网文连载时，源 txt 每天可能只新增 1–2 章。全量重跑 23 个 pipeline 模块既慢又可能覆盖人工确认成果。  
`incremental_update.py` 负责：

1. **章节级基线**：记录源文件 sha256/size/mtime、章节数、每章内容摘要（sha1 前 12 位）、最近三章标题；
2. **变化检测**：新增 / 删除 / 修改章节；
3. **增量重跑**：默认只跑受影响最大的 7 个模块；
4. **收尾治理**：pipeline 后自动 `auto_confirm` → `health_heal --smart` → `consistency_audit` → `ops_audit`；
5. **安全推进**：只有 pipeline 成功才推进基线，失败保留旧基线，下次可直接重试。

## 命令

```bash
# 只检测，不写状态、不重跑
python -X utf8 scripts/incremental_update.py check "<项目目录>" [--source <源txt>] [--json]

# 首次建立基线（不重跑，推荐先跑一次）
python -X utf8 scripts/incremental_update.py run "<项目目录>" --baseline-only

# 正常增量更新（有变化才跑）
python -X utf8 scripts/incremental_update.py run "<项目目录>"

# 只预览将检测到什么、将跑哪些模块
python -X utf8 scripts/incremental_update.py run "<项目目录>" --dry-run

# 自定义重跑模块（pipeline 自动补依赖）/ 全量
python -X utf8 scripts/incremental_update.py run "<项目目录>" --modules book_map,characters,plot
python -X utf8 scripts/incremental_update.py run "<项目目录>" --all

# 无基线但想立刻按增量模块跑一次
python -X utf8 scripts/incremental_update.py run "<项目目录>" --force-run

# 查看基线与历史
python -X utf8 scripts/incremental_update.py status "<项目目录>"
```

## 默认增量模块

```text
book_map, characters, plot, timeline, economy, opening, tags
```

理由：新增章节最直接影响全书测绘、新人物/关系、剧情弧、时间线节点、新交易/物价、开篇统计、标签漂移；  
其他重模块（world / martial / identity / combat / arts / knowledge / meridians 等）按需手动 `--modules` 补跑。  
pipeline 收尾会自动重建 index、一致性审计、运行审计；随后 `auto_confirm` 与 `health_heal --smart` 重算复核队列与健康。

## 基线文件

`<deep-dive>/_ops/incremental-state.json`：

```json
{
  "schema": "novel-style-forge/incremental-state@1",
  "version": "1.0.0",
  "updated_at": "...",
  "baseline": {
    "source": "E:/.../书.txt",
    "sha256": "...",
    "size": 123456,
    "mtime": 1790000000,
    "chapter_count": 1156,
    "chapter_digests": ["...12位...", "..."],
    "last_chapters": [{"no": 1154, "title": "..."}],
    "updated_at": "..."
  },
  "history": [
    {"at": "...", "mode": "updated", "added": 2, "removed": 0, "changed": 0,
     "modules": ["book_map", "..."],
     "steps": [{"name": "pipeline", "exit_code": 0}]}
  ]
}
```

- history 最多保留 20 条；
- 逐章摘要按章节序号对比，因此同序号内容改动会被识别为 `changed`，尾部新增识别为 `added`，尾部减少识别为 `removed`；
- 源文件路径变化会在输出中提示 `source_changed`。

## 报告

- `<deep-dive>/_ops/incremental-report.json`
- `<deep-dive>/_ops/incremental-report.md`

包含：模式（`baseline_init` / `initial_update` / `updated` / `unchanged`）、新增/删除/修改章节数与样例、重跑模块、各步骤退出码、基线是否推进。

## 选项

| 选项 | 作用 |
|---|---|
| `--source <txt>` | 显式指定源小说；默认读 `<项目>/project.json` 的 `source` |
| `--modules a,b` | 覆盖默认增量模块（pipeline 自动补依赖） |
| `--all` | 全量重跑所有 pipeline 模块 |
| `--dry-run` | 只打印检测和计划，不重跑、不推进基线 |
| `--baseline-only` | 只建立基线，不重跑 |
| `--force-run` | 无基线时也按增量模块跑一次 |
| `--no-auto-confirm` / `--no-heal` / `--no-audit` / `--no-post` | 跳过对应收尾步骤（调试/测试用） |

## 边界

- 这是“增量调度”，不是模块内部增量算法：重跑模块仍会扫描全书，但模块数从 23 个降到默认 7 个（pipeline 依赖可能再加少量）；
- 新增章节如果引入新地图/新势力/新武学，需要按需加 `--modules world,martial,identity` 等；
- 失败不推进基线，因此修复后重新 `run` 即可，不会漏章；
- 不修改源小说文件，只读。
