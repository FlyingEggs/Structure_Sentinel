# 卡 9-37 · 概览层分批（`--mode full` 概览按批调用，关闭 9-32 §7 的容量待拍板）

- **状态**：✅ 已完成（2026-12-23）
- **前置**：9-31（三层叙事层 D1 `max_tokens=2048` / D7 概览 1 次调用）、9-32 §7 容量实测（40/60/80 品种概览全部 `finish_reason=length`，需 ≥4096 token）、9-34（默认模式改 `focus`，概览层只在 `--mode full` 用）
- **预估**：0.5d

## 0. 背景（要解决的是什么）

卡 9-32 §7 实测（直连 API 逐点量 `finish_reason` / `usage`）：每条概览项 ≈ **41–51 token**，
80 个品种 = **3289–4090 token**，而卡 9-31 D1 写死 `max_tokens=2048`（只能装 ~40 条）→
`--mode full` 的概览层在 80 品种规模下**必然被截断**，`parse_reply` 报「回复不是合法 JSON」→ 概览层记 `error`。

9-34 已把**默认模式改成 `focus`**（概览层取消、改 0 token 的规则概览表）→ 日常链路不受影响；
但 `--mode full` 是 9-31 的兼容口径、也是**容量复核的唯一入口**（卡 9-32 §5 有一条 check 走它），
不能留着必坏。用户 2026-12-23 拍板：**用「概览分批」解决**（不改 `max_tokens`、不动 9-31 的三层结构）。

## 1. 目标

1. **`services/ai_narrative.py`（纯函数、零 I/O）**：
   - `OVERVIEW_BATCH_SIZE = 30`（常量；实测 30 条 ≈ 1230–1530 token，2048 留 ~25% 余量）；
   - `chunk_packets(packets, size=OVERVIEW_BATCH_SIZE)` → `tuple[tuple[Mapping, ...], ...]`（确定性切块，保序、不丢不重）；
   - `merge_overview(results)` → 合并多批 `validate_overview` 结果：`items` 按批序拼接、**同 symbol 只留第一条**、`problems` 按原顺序串接；
2. **`scripts/ai_report.py`**：
   - `--overview-batch N`（默认 `OVERVIEW_BATCH_SIZE`；`1 ≤ N ≤ 200`，非法 → 退出 2）；
   - `--mode full` 概览层**按批调用**：逐批 `build_overview_prompt(batch)` → `validate_overview(reply, batch)` → 合并；
     单批失败只让该批缺条目并记 `problems`，**其余批继续**（符合 9-31 D5 分层降级）；
   - `overview` 增 `batches`（实际批数，int）；`overview.error` = 第一批失败的错误文案（全成功 → `None`）；
     **全部批都失败** → 等价于「概览层失败」（参与 `_all_layers_failed` 判定）；
   - dry-run：`overview_batches`（批数）+ `overview_bytes`（**各批之和**，保持键名不变）+ `overview` 逐批明细；
3. **产物/版本**：`build_result` 的 `overview.batches` 为**新增键**（additive）；`RESULT_VERSION` **1 → 2**；
   `render_markdown` 概览段仍按 `overview.items` 渲染，空时占位不变；
4. **单测 + 样例**：`docs/reports/card-9-37-overview-batching-sample.md`（dry-run 逐批字节数 + 一次 `--mode full` 的合并读数）。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/ai_narrative.py`：`OVERVIEW_BATCH_SIZE` / `chunk_packets` / `merge_overview`；
      `RESULT_VERSION` 1 → 2；`__all__` 增导出
- [ ] `scripts/ai_report.py`：`--overview-batch`；`_run_layers` 概览分批判；dry-run 增 `overview_batches`
- [ ] `tests/test_services_ai_narrative.py`（切块边界 / 合并去重 / 顺序）、`tests/test_ai_report.py`（分批调用次数 / 单批失败降级 / 全批失败退出 1 / `--overview-batch` 校验）
- [ ] `docs/reports/card-9-37-overview-batching-sample.md`（新）
- [ ] `scripts/mutmut_scope.py`：`batch62` 选择集补 `tests/test_ai_report.py`（`ai_narrative` 源文件不变，覆盖新纯函数）
- [ ] 文档：本卡 + 证据 + `docs/task-cards/README.md`（新增 9-37 行；9-32 行注明「容量修法 = 9-37」）

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] **不改 `max_tokens`**（9-31 D1 保持 2048）、不改三层结构、不改 `temperature` / `attempts`
- [ ] **不改默认模式**：默认仍是 9-34 的 `focus`（分批只作用于 `--mode full`）；`DAILY_CALL_BUDGET` / 预算 state 不动
- [ ] 不改 `services/sources/deepseek.py`、`services/market_packet.py`、`scripts/build_packets.py`
- [ ] 不改 `services/email_digest.py` / `scripts/monitor.py`（邮件读的是 `focus` 产物；`parse_ai_result` 对新增键必须**无感**——若发现不兼容，停下来先改卡）
- [ ] 不改 `engine/**`、`models/**`、`services/adapters/**`、`services/thresholds.py`、`pyproject.toml`、`uv.lock`
- [ ] 不抓新数据、不新增依赖、不做重试/缓存层

## 4. 裁决 (Constraints)

- **D1｜批大小 30**：`OVERVIEW_BATCH_SIZE = 30`；`--overview-batch` 可覆盖（`1..200`，越界 → 退出 2 并提示范围）。
- **D2｜只作用于 `--mode full`**：`focus` 模式零改动（仍 0 次概览调用、预算 ≤2 次/天）。
- **D3｜合并口径（确定性）**：`items` = 各批 `items` 按批序拼接；同 `symbol` **只留第一条**（与 9-31 D4 一致）；
  `problems` = 各批 problems 按原顺序串接（不重排、不去重）。
- **D4｜单批失败**：该批记 `error` 文案进 `problems`（`overview.batches` 仍报实际批数）；
  `overview.error` 取**第一个**失败批的错误文案（全成功 → `None`）；**所有批都失败** → 概览层算失败（参与「三层全失败 → 退出 1」）。
- **D5｜成本**：80 品种 `--mode full` = 概览 3 批（30/30/20）+ 重点按资产（≤3）+ 跨品种 1 = **≤7 次**；
  dry-run 必须打出 `overview_batches` 与逐批字节（不读 key、不调 API、不写 `data/ai`）。
- **D6｜兼容**：`render_markdown` / `email_digest.parse_ai_result` 只读 `overview.items`，对 `batches` 键**无感**；
  `RESULT_VERSION` 升 2 时不得改动 `focus` 模式产物的既有键（新增键允许）。

## 5. 验收标准 (Acceptance Criteria)

- [x] 单测通过 <!-- check: uv run pytest tests/test_services_ai_narrative.py tests/test_ai_report.py -q --no-cov -->
- [x] `chunk_packets` 边界：30/31 个 → 2 批；0 个 → 0 批；`size=1` → 每批 1 个；顺序与输入一致 <!-- check: uv run pytest tests/test_services_ai_narrative.py -q --no-cov -k chunk_packets -->
- [x] 合并去重：两批含同 symbol → 只留第一条；`problems` 按批序串接 <!-- check: uv run pytest tests/test_services_ai_narrative.py -q --no-cov -k merge_overview -->
- [x] 分批调用次数 = `ceil(n / batch)`（替身 client 计数） <!-- check: uv run pytest tests/test_ai_report.py -q --no-cov -k "run_overview_batches_in_order or run_layers_batches" -->
- [x] 单批失败不崩：其余批条目仍在，`problems` 含该批 error <!-- check: uv run pytest tests/test_ai_report.py -q --no-cov -k single_batch_failure -->
- [x] 全批失败 → 退出码 1（三层全失败口径） <!-- check: uv run pytest tests/test_ai_report.py -q --no-cov -k all_batches_failed -->
- [x] `--overview-batch 0` / `201` → 退出码 2 <!-- check: uv run pytest tests/test_ai_report.py -q --no-cov -k overview_batch -->
- [x] `--mode full --dry-run --json` 含 `overview_batches` 且 `overview_bytes == 各批字节之和` <!-- check: uv run pytest tests/test_ai_report.py -q --no-cov -k emit_dry_run_reports_overview_batches -->
- [x] 读数写入本卡 §7（`overview_batches=` / 逐批字节 / 合并条数） <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('docs/task-cards/card-9-37-overview-batching.md').read_text(encoding='utf-8'); sys.exit(0 if 'overview_batches=3' in t and 'overview_bytes=21966' in t else 1)" -->
- [x] `focus` 模式零行为变更（既有 `ai_report` 测试全绿） <!-- check: uv run pytest tests/test_ai_report.py -q --no-cov -k focus_mode -->
- [x] 9-31 / 9-34 交付物零改动（`deepseek.py` / `market_packet.py` / `email_digest.py` / `monitor.py` / `thresholds.py`） <!-- check: git diff --quiet -- src/structure_sentinel/services/sources/deepseek.py src/structure_sentinel/services/market_packet.py src/structure_sentinel/services/email_digest.py scripts/monitor.py src/structure_sentinel/services/thresholds.py -->
- [x] 引擎 / 模型 / 适配器 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/adapters/ pyproject.toml uv.lock -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异 `batch62` 复跑：survived = 0 或逐条记录等价（变异行不写 `check`、按惯例不勾）

## 6. 回退方案

删 `OVERVIEW_BATCH_SIZE` / `chunk_packets` / `merge_overview`；`RESULT_VERSION` 回 1；去掉 `--overview-batch` 与分批逻辑；
`mutmut_scope.py` 回退 `batch62` 选择集；删样例；README 去 9-37 行。

## 7. 读数（实现期回填，2026-12-23 本机）

- `uv run python scripts/ai_report.py --mode full --dry-run --json`：
  `packets=80`、**`overview_batches=3`**、`overview_chunks=[{1:30,8044 B},{2:30,8123 B},{3:20,5799 B}]`、
  **`overview_bytes=21966`**（= 各批之和）、`focus_calls=3`、`summary_bytes=699`。
- 默认 `focus` 模式对照（`--dry-run --json`）：`focus_items=12`、`skipped_items=68`、`calls_planned=2`、
  `focus_bytes=17754` —— **与 9-34 一致，未受影响**。
- 单测：`tests/test_services_ai_narrative.py` +2 例（`chunk_packets` 边界 / `merge_overview` 去重与问题顺序）；
  `tests/test_ai_report.py` +5 例（分批调用 / 单批失败 / 全批失败 / `_run_layers` 分批 / dry-run 分批读数）
  +1 例（`--overview-batch` 校验），并修正 1 处既有断言（概览失败批现在会在 `problems` 里留一条）。
- 样例：`docs/reports/card-9-37-overview-batching-sample.md`。
- **变异 `batch62`（2026-12-23 本机复跑）**：首轮 **1435 变异体 / survived = 8**，其中 **2 个真缺口**
  （`chunk_packets` 的报错文案被 `match=` 放过；`merge_overview` 顶层非对象项在**末尾**时 `break` 与否等价）→
  已补断言；复跑 **survived = 6**，**全部是 9-31 / 9-34 已记录的既有等价体**（本卡新增的
  `chunk_packets` / `merge_overview` 与 `ai_report` 的分批逻辑零幸存）。

## 8. 修订记录

- 2026-12-23 立项（用户拍板「概览分批」）：关闭卡 9-32 §7 的容量待拍板；不改 `max_tokens`、不动默认 `focus` 模式。
- 2026-12-23 实现期微调：① `merge_overview` 入参定为 `Sequence[tuple[Mapping, Sequence[str]]]`（直接吃
  `validate_overview` 的返回值）；② 失败批在 `problems` 里记 `overview: 批 i/n 失败（错误文案）`（批号 + 总批数，
  便于定位；9-31 D4 未覆盖此情形）；③ `RESULT_VERSION` 1 → 2（`overview.batches` 为新增键）。
