# 卡 9-4 · 回测 runner 走闸门（关闭卡 9-1 §7.4-③）

- **状态**：✅ 已完成（2026-12-15）｜变异 `batch23`：309 个 / survived = 1（已记录等价）
- **前置**：4-7（回测 runner）、4-3（RiskGate）、9-1（闸门口径）、9-2（可执行计划）、9-3（L7 上限）
- **方案依据**：卡 9-1 §7.4-③；`docs/architecture.md` §9

## 0. 问题（卡 9-1 实测）

回测 `runner._enter` 直接 `run_pipeline(...) → 建仓`，**不过 `evaluate_gate`**：
回测里看不到闸门的夹/拒——同一份 golden 数据，引擎侧净值 `110.79`、过闸后 `100.22`。

## 1. 目标 (Objective)

`_enter` 的候选计划必须过 **同一道** `evaluate_gate`：

- `REJECT`（合规/时段/节前……）→ **不建仓**；
- `APPROVE` / `NEED_CONFIRM` → 用**可执行计划**（`adjusted_plan or plan`）建仓
  （仓位/止损/目标/截止都取可执行计划）；
- 闸门上下文：`params=run.params`、`constraints=该 bar 的 EngineInput.constraints`、
  `session=SessionState(is_open=True, label="BACKTEST")`、`live=False`、`blackout=False`。

## 2. 修改范围 (In-Scope)

- 修改 `src/structure_sentinel/backtest/runner.py`：新增 `BACKTEST_SESSION` / `_gate_plan(...)`；
  `_enter` 改用可执行计划
- 修改 `tests/test_backtest_runner.py`：既有 1 例改口径（测试计划 0.2→0.04，避免过闸被夹改变断言本意）
  + 4 条新用例（夹过的仓位 / NEED_CONFIRM 视为已确认 / REJECT 不建仓 / 闸门上下文逐字段）
- 修改 `docs/architecture.md` §9（回测同样过闸门的口径）
- 修改 `scripts/mutmut_scope.py`：新增 `batch23`（`backtest/runner.py`）
- 文档：卡 9-1 §7.4-③ 标注「已由卡 9-4 关闭」并重生成证据

## 3. 非任务范围 (Out-of-Scope) —— 绝对不要碰

- [ ] 不启用回测里的 L9/L10（`run_pipeline` 仍不传 `now` / `trade_state`；黑天鹅窗口回测另卡）
- [ ] 不改 `execution/risk_gate.py` 的判定与优先级
- [ ] 不改回测成本模型 / 指标 / 清单 / 审计（`costs` / `metrics` / `manifest` / `audit`）
- [ ] 不改 `engine/`（L7 口径属卡 9-3）

## 4. 裁决 (Constraints)

- **D1**：回测没有人工确认节点 → `NEED_CONFIRM` 按「已确认」口径建仓；**只把 `REJECT` 当作不建仓**。
  否则默认参数（`max_position_pct=0.10 > LARGE_POSITION_PCT=0.05`）下 `NEED_CONFIRM` 恒触发 → 回测恒 0 笔。
  （卡 9-5 之后大仓位判据改为「原始仓位 > 上限」，默认链路不再触发；D1 的处置口径不变，仍保留。）
- **D2**：`session` 固定 `SessionState(is_open=True, label="BACKTEST")`——K 线回放默认可交易；
  时段/节假日的实证属 adapter + 实盘闸门。
- **D3**：`blackout=False`（L10 未在回测启用，见 §3）。
- 纯函数、无新 I/O；不改 `_Open` 结构。

## 5. 验收标准 (Acceptance Criteria)

- [x] 闸门夹过的仓位是回测真正用的仓位（0.2 → 上限 0.10） <!-- check: uv run pytest tests/test_backtest_runner.py -q --no-cov -->
- [x] `NEED_CONFIRM`（大仓位 = 上游要求超上限 0.20）按已确认口径建仓（仓位缩到上限 0.10） <!-- check: uv run pytest tests/test_backtest_runner.py -q --no-cov -->
- [x] `REJECT` → 不建仓 <!-- check: uv run pytest tests/test_backtest_runner.py -q --no-cov -->
- [x] 闸门上下文逐字段（params/constraints/session/live/blackout） <!-- check: uv run pytest tests/test_backtest_runner.py -q --no-cov -->
- [x] 全量测试通过 <!-- check: uv run pytest -q -->

> 变异 `batch23` 结果记录在 §7.3（不在 `card_check` 命令白名单内，不写成带 check 的验收项）。

## 6. 回退方案

单文件回退 `git checkout -- src/structure_sentinel/backtest/runner.py`（`_enter` 去掉 `_gate_plan` 调用即恢复原行为）。

## 7. 修订记录与验收数据（实现期）

### 7.1 行为变化

- 回测的成交仓位 = 闸门夹后的仓位（配合卡 9-3，默认 BTC 仍为 0.10）；
- `HOLIDAY_EVE` 等 `REJECT` 条件在回测中不再建仓（此前回测无视闸门）；
- 幂等/指标口径不变：`TradeOutcome` / 成本 / `Metrics` / `Manifest` 逻辑未动。

### 7.2 验收数据

- `uv run pytest -q` → **1864 passed**（分支覆盖 **99.53%**，阈值 97%）
- `uv run ruff check .` → `All checks passed!`；`uv run ruff format --check .` → 通过
- `uv run mypy .` → `Success: no issues found in 167 source files`
- `uv run lint-imports` → `Contracts: 11 kept, 0 broken`
- `coverage_guard --min 90` → exit 0；`diff_coverage --base origin/main` → exit 0
- 靶向测试：`tests/test_backtest_runner.py` → 37 passed（含 4 条新用例）
- 证据：`docs/evidence/card-9-4-backtest-gate.md`

### 7.3 变异结果（`batch23`）

`uv run python scripts/mutmut_scope.py --run batch23`（`backtest/runner.py`；
测试集 `tests/test_backtest_runner.py`）→ **309 个变异体 / killed 308 / survived = 1（等价）**。

| 轮次 | 变异体 | survived | 处理 |
|---|---|---|---|
| 1 | 309 | 3 | 新增 2 个：`_gate_plan` 里 `live=False` / `blackout=False` 被整行删除——`GateContext` 的默认值本来就是 `False`，删实参**不可观测**（等价）；修法：测试改为 spy `runner_module.GateContext(**kwargs)` 并**逐字段断言实参字典**（与卡 6c/6d 对 `app/decision` 的做法一致）→ killed |
| 2 | 309 | **1** | 仅剩 `runner.x__close__mutmut_9`（`fill_price(..., opening=None)`，卡 5 §3.16 已记录等价） |

### 7.4 仍开放（不在本卡）

- 回测未启用 L9/L10（`run_pipeline` 不传 `now` / `trade_state`；黑天鹅窗口回测另卡）
- 卡 9-1 §7.4-④（`LARGE_POSITION_PCT=0.05` 与 `max_position_pct=0.10` 冲突）：回测按 D1「已确认」口径绕开，
  实盘/纸交易闸门仍恒 `NEED_CONFIRM`，需参数/阈值层裁决
