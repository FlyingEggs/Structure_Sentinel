# 卡 9-38 · 收尾小修（运行态 `data/state/*.json` 进 gitignore + `monitor --digest` 的 slot 取时点）

- **状态**：✅ 已完成（2026-12-23）
- **前置**：9-22 / 9-26 / 9-33（`scripts/monitor.py --digest` 的 slot 与 `digest_state.json`）、9-35（`data/state/daily_refresh.json`）、9-36 §7 顺带发现
- **预估**：0.25d

## 0. 背景（两个都已在既有卡里登记为「顺带发现 / 未做」）

1. **运行态文件一直挂在未跟踪列表**：`data/state/latest.json`（9-17 日报 JSON）、`data/state/daily_refresh.json`（9-35 状态）
   每次 `git status` 都在 `??` 里；`.gitignore` 目前只忽略 `data/history/`、`data/bars/`、`data/packets/`、`data/ai/`，
   **漏了 `data/state/*.json`**（9-22/9-26 的 `monitor_state.json` / `digest_state.json` 同理）。
2. **`slot` 取时点在报告跑完之后（9-36 §7 顺带发现，既有行为）**：`run_digest_round` 先 `run(instruments, report_path)`，
   之后才 `now = clock()` → `slot_of(now)`。26 品种报告耗时 ~4.5 分钟（18 品种 ~2 分钟），
   `now` 已不是 `:50` → `slot` 记成 `None` → `digest_state.json` **从不落盘**。
   因为 `ok=True` 分支仍 `sleep` 到下一个 slot，**不会刷屏**（仍每 slot 一封），但状态文件失效、`--once` 也无法记 slot。

## 1. 目标

1. `.gitignore` 增一行 `data/state/*.json`（+ 一行注释：运行时落盘，不入库；`data/state/README.md` 仍在库）；
2. `scripts/monitor.py::run_digest_round`：把 `now = clock()` 提到**子进程之前**（本轮开始时刻），
   `slot_of(now)` 与 `render_digest(now=…)` 共用同一个 `now`；
3. `tests/test_monitor.py` 增 1 例：注入 clock 序列（首读 08:50:00、次读 08:54:30，报告 4.5 分钟）→
   断言返回 `slot == "2026-12-22T08:50…"`（不是 `None`）；既有用例不改期望。

## 2. 修改范围 (In-Scope)

- [ ] `.gitignore`：+ `data/state/*.json`（含注释）
- [ ] `scripts/monitor.py`：`run_digest_round` 的 `now = clock()` 位置（1 行搬移，不改其它逻辑）
- [ ] `tests/test_monitor.py`（1 例：慢报告仍记本轮 slot）
- [ ] 文档：本卡 + 证据 + `docs/task-cards/README.md`（新增 9-38 行）

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] 不改 `services/email_digest.py` 的 `should_fire` / `slot_of` / `next_slot` / `render_digest` 口径
- [ ] 不改发信时段（工作日 08:50…23:50 每小时）、不改 `--digest` 的其它参数与 `digest_state.json` 格式
- [ ] 不改 `data/state/README.md` 的入库状态（不加 `data/state/` 整目录忽略）
- [ ] 不改 9-35 `scripts/daily_refresh.py`、不改 9-17 / 9-33 / 9-34 交付物
- [ ] 不改 `engine/**`、`models/**`、`services/adapters/**`、`services/thresholds.py`、`pyproject.toml`、`uv.lock`
- [ ] 不新增依赖、不上 GitHub Actions

## 4. 裁决 (Constraints)

- **D1｜slot 取「本轮开始时刻」**：`now = clock()` 在 `run(instruments, report_path)` **之前**取一次；全轮共用（slot / 渲染 / AI 缓存键）。
- **D2｜不改口径**：`slot_of` / `should_fire` / `next_slot` / 渲染时间格式**一字不改**；只改取时点。
- **D3｜ignore 写法**：`data/state/*.json`（**不是** `data/state/`）——`README.md` 继续入库；已入库文件不受影响（本卡不动它们）。
- **D4｜失败语义不变**：取数/解析/发信失败仍返回 `(False, None)`、不记 slot。

## 5. 验收标准 (Acceptance Criteria)

- [x] 单测通过 <!-- check: uv run pytest tests/test_monitor.py tests/test_services_email_digest.py -q --no-cov -->
- [x] 慢报告仍记本轮 slot（新增用例断言 `slot` 非 `None` 且等于本轮开始时刻的 slot） <!-- check: uv run pytest tests/test_monitor.py -q --no-cov -k slot_uses_round_start -->
- [x] 既有 `should_fire` / `slot_of` / `next_slot` 用例全绿（口径未动） <!-- check: uv run pytest tests/test_services_email_digest.py -q --no-cov -k "should_fire or slot" -->
- [x] `data/state/*.json` 已 gitignore（且 `README.md` 仍入库） <!-- check: uv run python -c "import pathlib,subprocess,sys; t=pathlib.Path('.gitignore').read_text(encoding='utf-8'); r=subprocess.run(['git','check-ignore','-q','data/state/latest.json']); ok='data/state/*.json' in t and r.returncode==0; sys.exit(0 if ok else 1)" -->
- [x] 读数写入本卡 §7（慢报告用例 + `git check-ignore` + 说明未真发信） <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('docs/task-cards/card-9-38-runtime-state-and-digest-slot.md').read_text(encoding='utf-8'); sys.exit(0 if 'slot_uses_round_start' in t and 'check-ignore' in t else 1)" -->
- [x] 上游交付物零改动 <!-- check: git diff --quiet -- src/structure_sentinel/services/email_digest.py src/structure_sentinel/services/alerting.py scripts/daily_refresh.py scripts/watchlist_report.py -->
- [x] 引擎 / 模型 / 适配器 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/adapters/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异：`email_digest.py` 未改（`batch57` 无需复跑）；`scripts/monitor.py` 按惯例不进变异（记录即可，不写 `check`、不勾）

## 6. 回退方案

`.gitignore` 去 `data/state/*.json`；`run_digest_round` 的 `now = clock()` 搬回原处；删新增用例；README 去 9-38 行。

## 7. 读数（实现期回填，2026-12-23 本机）

- 单测：`tests/test_monitor.py::test_run_digest_round_slot_uses_round_start_time`
  （clock 序列 08:50:00 → 08:54:30、报告耗时 4.5 分钟）→ `(ok, slot) == (True, "2026-12-21T08:50:00+08:00")`；
  改前同一输入 `slot` 为 `None`（跑完再取时已不是 slot 起点）。
- `git check-ignore -q data/state/latest.json` → 退出码 **0**（命中 `data/state/*.json`）；
  `data/state/README.md` 仍在库（未写整目录忽略）。
- **未真发信**：`--digest --once` 无 SMTP 配置走 `no-mail` 分支、不写 `digest_state.json`，
  所以「slot 落盘」由单测 + 既有 `test_main_digest_sends_and_records_slot` 覆盖，不为读数打扰邮箱。

## 8. 修订记录

- 2026-12-23 立项（用户「小建议接受」）：两个点分别来自 9-35 提交后的 `git status` 观察与 9-36 §7 的顺带发现，均为既有行为，不改任何业务口径。
