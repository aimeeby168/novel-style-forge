# 拆解流水线运行治理：DAG 调度 · 运行账本 · 统一审计（v3.23.0，v3.24.0 扩至 23 模块）

> 定位：把 23 个自动模块从“手动逐个敲命令”升级为“可计划、可并发、可观察、可续跑、可交接、可审计”的流水线。  
> 角色类比（三省六部）：**中书省** = `pipeline.py plan/run` 负责计划与 DAG 编排；**门下省** = `ops_audit.py audit` 负责执行审计与封驳；**尚书省** = `pipeline.py` 调度器 + `run_ledger.py` 负责并发、项目锁、续跑与交接；**六部** = 各拆解模块；**起居注** = `_ops/execution-ledger.jsonl` 与 `_ops/runs/<run_id>/*.log`。

## 1. 新增文件

| 文件 | 职责 |
|---|---|
| `scripts/pipeline.py` | DAG 调度 CLI：`plan / run / resume / status`；拓扑排序、并发池、超时/重试、失败阻塞传播、交接卡、统一收尾 |
| `scripts/run_ledger.py` | 运行基础设施：项目锁、执行账本 JSONL、模块日志、交接卡、状态文件、期望产物解析、北京时间 |
| `scripts/ops_audit.py` | 统一运行审计：模块最后状态、期望产物存在/非空/JSON 可解析、源文件指纹、交接卡、健康摘要，输出 `audit/run-audit.{json,html}` |
| `assets/pipeline-defaults.json` | 流水线默认任务表：23 个自动模块的命令模板、依赖、默认并发 2（上限 4）、超时 1800s、重试 1 次、`output_override` |
| `references/34-pipeline-and-audit.md` | 本手册 |

`scripts/deep_dive.py` 增加两个转发子命令：`deep_dive.py run ...` → `pipeline.py`，`deep_dive.py audit ...` → `ops_audit.py`；直接运行单个模块（如 `deep_dive.py characters scan`）也会写运行账本/日志并使用项目锁（`NSF_LOCK_HELD=1` 时跳过嵌套锁）。

## 2. 命令

```bash
# 预览 DAG 计划（不执行）
python -X utf8 scripts/pipeline.py plan "<源小说.txt>" --project "<项目目录>" --write

# 一键跑默认 21 个模块（并发默认 2，上限 4）
python -X utf8 scripts/pipeline.py run "<源小说.txt>" --project "<项目目录>"
python -X utf8 scripts/pipeline.py run "<源小说.txt>" --project "<项目目录>" --concurrency 2 --timeout 1800 --retry 1

# 只跑部分模块（自动补齐传递依赖；--skip 会跳依赖时报错）
python -X utf8 scripts/pipeline.py run "<源小说.txt>" --project "<项目目录>" --only book_map,spec

# 续跑 / 强制重跑 / 查看状态
python -X utf8 scripts/pipeline.py resume "<项目目录>"
python -X utf8 scripts/pipeline.py run "<源小说.txt>" --project "<项目目录>" --resume --force
python -X utf8 scripts/pipeline.py status "<项目目录>"

# 统一运行审计（--strict 有 error 才退出 1；--require-all 把未运行模块也算错误）
python -X utf8 scripts/ops_audit.py audit "<项目目录>" --strict
python -X utf8 scripts/ops_audit.py audit "<项目目录>" --require-all --json

# 等价入口
python -X utf8 scripts/deep_dive.py run "<源小说.txt>" --project "<项目目录>"
python -X utf8 scripts/deep_dive.py audit "<项目目录>" --strict

# 运行账本工具
python -X utf8 scripts/run_ledger.py lock status "<项目目录>"
python -X utf8 scripts/run_ledger.py ledger tail "<项目目录>" --limit 20
python -X utf8 scripts/run_ledger.py handoff list "<项目目录>"
```

## 3. 默认模块与依赖

`assets/pipeline-defaults.json` 的 21 个默认模块：

`book_map → spec / characters / performance / plot / timeline / human_texture / world / systems / economy / martial / capability_units / arts / identity / meridians / craft / combat / opening / enemies / tags / knowledge`

- 依赖来自 `assets/module-registry.json` 与 `pipeline-defaults.json` 合并；`book_map` 为根，`spec` / `world` 等依赖 `book_map`，`combat` 依赖 `martial` 等。
- 只自动运行“纯扫描/自动层”模块；需要人工卡、秘籍 JSON、试稿或聚合的 `martial_manual`、`verify_300`、`coach`、`author_profile`、`enemies aggregate` 不自动执行，仍按各自工作流手动跑。
- 并发默认 2、允许范围 1–4；调度用 `ThreadPoolExecutor` + 每个任务独立子进程，解析 DAG 前置完成才入队。不同模块尽量只写各自目录；全局 `index` / `policy` 由流水线收尾统一执行，避免并发写冲突。
- 子进程设置环境变量：`NSF_LOCK_HELD=1`（不重复抢项目锁）、`NSF_NO_POST=1`（跳过模块内的全局导航/政策收尾，等流水线统一做）、`PYTHONDONTWRITEBYTECODE=1`。

## 4. 运行产物（均位于 `<项目>/deep-dive/_ops/`）

| 路径 | 内容 |
|---|---|
| `_ops/execution-ledger.jsonl` | 追加式运行账本，每次模块运行一行：`run_id`、`module`、`status`、`exit_code`、`duration_ms`、`attempts`、`command`、`log`、`outputs`、`warnings`、`error`、北京时间起止 |
| `_ops/runs/<run_id>/<module>.log` | 每模块独立 stdout/stderr 日志；收尾另有 `_post_index.log` / `_post_audit.log` |
| `_ops/locks/project.lock` | 项目独占锁（PID/host/run_id/时间）；防止同项目并发写全局索引/政策/导航；异常退出可用 `run_ledger.py lock clear` 清理 |
| `_ops/pipeline-state.json` | 最近一次流水线总体状态、run_id、各模块任务状态、收尾退出码 |
| `_ops/handoff/<module>.json` / `.md` | 失败/阻塞模块的交接卡：状态、错误、重试次数、命令、下一步建议；模块下次成功后自动清除 |
| `_ops/plan.json` | `plan --write` 写入的 DAG 计划快照 |
| `audit/run-audit.json` / `audit/run-audit.html` | 统一运行审计报告（门户/JSON），记录模块状态、产物契约、源文件指纹变化、交接卡与健康摘要 |

## 5. 状态与退出码

- 模块状态：`ok` / `warning`（成功但产物缺失/源变化等提示）/ `stale` / `failed` / `blocked`（上游失败未执行）/ `interrupted` / `never_run`。
- 流水线总体：`success`（全部 ok/warning）、`partial`（部分成功）、`failed`；`pipeline.py` 返回 0 仅在 `success`，否则 1；参数/计划错误返回 2。
- `ops_audit.py --strict`：有 `error` 级别问题返回 1；默认把未运行模块记为 `never_run` 但不算 error（除非 `--require-all`）；pipeline 收尾调用自身审计时不会把自己的项目锁误报为 `PROJECT_LOCKED`。
- 断点续跑：`resume` 跳过上次 `ok/warning` 模块，重跑失败/阻塞/中断/未完成；修好原因后直接 `resume` 即可，交接卡成功后自动清理。
- 失败定位：先看 `pipeline.py status <项目>`，再看 `_ops/handoff/<module>.md` 与 `_ops/runs/<run_id>/<module>.log`，最后看 `audit/run-audit.html`。

## 6. 边界与注意事项

- 运行治理不改变各拆解模块的算法与输出契约；`enemies` 在 `pipeline-defaults.json` 中使用 `output_override: ["enemies/candidates.json","enemies/candidates.md"]`，因为 `enemies scan` 只产候选，`iq-report` 需要 `aggregate` 后才存在；正式 `iq-report` 缺失会由 health 提示而不是把 scan 误判失败。
- `audit/run-audit.html` 是运维产物，不计入模块孤儿页检查（`project_space.scan_links` 跳过 `audit/` 目录）。
- 项目锁只保护同一项目；不同项目可并行。锁超过 24 小时视为 stale，可在 `lock status` 看到并清理。
- 流水线默认覆盖 23 个自动模块（含 `arts_taxonomy` 与门下省 `auto_confirm`）；人工卡/秘籍/试稿类模块保持手动或由后续阶段扩展配置。
