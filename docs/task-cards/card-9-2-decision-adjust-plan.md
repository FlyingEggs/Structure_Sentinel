# 卡 9-2 · 决策入口采用 `gate.adjusted_plan`（关闭卡 9-1 §7.4-②）

- **状态**：✅ 已完成（2026-12-15）｜变异 `batch12`：393 个 / 1 存活（已记录的等价，见 §8.3）
- **前置**：4-3（RiskGate 三态）、6c（统一决策入口 `--plan`）、9-1（闸门口径已修）
- **方案依据**：卡 9-1 §7.4-②；`docs/architecture.md` §9

## 1. 目标 (Objective)

`run_decision` / `_record_if_needed` 一律以 **`gate.adjusted_plan or plan`** 为「可执行计划」：

- `DecisionView` 的数值字段（entry/stop/target/size/leverage/…）取自**可执行计划**；
- `_write_record` 的 `translate_order`、`TradeRecord.position_size_pct`、`decision_id` 指纹取自**可执行计划**；
- `gate.adjusted_plan is None`（即 `REJECT`）时退回原始计划，**仅用于展示**；不记账、不成交（原门禁不变）。

## 2. 修改范围 (In-Scope)

- 修改 `src/structure_sentinel/app/decision.py`：新增 `_effective_plan(plan, gate)`；
  `run_decision` 视图字段与 `_record_if_needed` 都用它
- 修改 `tests/test_decision.py`：4 条新用例（视图用调整副本 / REJECT 退回原计划 /
  记账用调整副本含 fingerprint 与状态文件 / `_record_if_needed` 直接调用同样生效）
- 文档：卡 9-1 §7.4-② 标注「已由卡 9-2 关闭」并重生成 9-1 证据；`docs/architecture.md` §9 一句

## 3. 非任务范围 (Out-of-Scope) —— 绝对不要碰

- [ ] 不改 `execution/risk_gate.py` 的口径/优先级（卡 9-1 已定）
- [ ] 不改 `decision_id` 算法本身（只是喂给它的计划换成可执行计划）
- [ ] 不改 `NEED_CONFIRM` 的记账门禁（仍不记账；人工确认流程不在本卡）
- [ ] 不改回测 `backtest/runner.py`（卡 9-1 §7.4-③，另卡）
- [ ] 不改 `engine/`、`models/`

## 4. 实现约束 (Constraints)

- `_effective_plan(plan, gate) -> TradePlan`：`gate.adjusted_plan or plan`（只在闸门给出副本时替换）
- `REJECT`（无副本）时视图保留原计划数值，但 `gate_status` 明示拒绝
- `_record_if_needed` 内部自行派生可执行计划（直接调用它的测试不必改签名）
- 纯函数、无新 I/O；不改 `render_text` / `render_json` 格式

## 5. 验收标准 (Acceptance Criteria)

- [x] 视图数值取可执行计划（size / leverage 用副本） <!-- check: uv run pytest tests/test_decision.py -q --no-cov -->
- [x] `REJECT` 时退回原计划（视图仍可读，但不记账） <!-- check: uv run pytest tests/test_decision.py -q --no-cov -->
- [x] 记账用可执行计划（`trade_log.position_size_pct` / 状态 `last_decision_id` / `decision_id` 指纹） <!-- check: uv run pytest tests/test_decision.py -q --no-cov -->
- [x] `_record_if_needed` 直接调用同样采用副本 <!-- check: uv run pytest tests/test_decision.py -q --no-cov -->
- [x] 全量测试通过 <!-- check: uv run pytest -q -->

> 变异 `batch12`：393 个 / 1 survived（等价，见 §8.3）——变异不在 `card_check` 命令白名单内，
> 结果与理由记录在 §8.3，不写成带 check 的验收项。

## 6. 回退方案

单文件回退 `git checkout -- src/structure_sentinel/app/decision.py`（改动只有「取哪份计划」一处）。

## 7. 裁决与行为变化

| # | 裁决 | 原因 |
|---|---|---|
| D1 | `REJECT` 时视图**保留**原计划数值（不清空） | 人排查需要看到"引擎本来想做什么"；`gate_status=REJECT` 已明示不可执行 |
| D2 | `decision_id` 用**可执行计划**算 | 指纹代表「实际会执行的东西」；闸门幂等 → 同输入同指纹，去重语义不变 |
| D3 | `NEED_CONFIRM` 仍不记账 | 卡 4-3/6c 的既有门禁；人工确认流程另议 |

**行为变化**：默认 BTC 参数下（卡 9-1 之后闸门夹到 `max_position_pct=0.10` 并给 `LARGE_POSITION`）
`--plan` 视图显示 **0.10 而不是 1.0**——这正是卡 9-1 §7.2 的必然结果，本卡把它落到展示与记账上。

## 8. 修订记录与验收数据（实现期）

### 8.1 实现摘要

- `src/structure_sentinel/app/decision.py`：
  - 新增 `_effective_plan(plan, gate) -> TradePlan`（`return gate.adjusted_plan or plan`）；
  - `run_decision` 的 `DecisionView` 数值字段改用可执行计划（`as_of/symbol/decision/no_trade_reason/entry/stop/target/size/leverage/confidence`）；
  - `_record_if_needed` 内部同样派生可执行计划，并把它交给 `_write_record`
    （`translate_order` / `TradeRecord.position_size_pct` / `decision_id` 指纹 / 状态 `last_decision_id`）。
- `tests/test_decision.py`：新增 4 条用例（视图用副本 / `REJECT` 退回原计划 / `_record_if_needed` 直接用副本 /
  端到端记账用副本）+ `ADJUSTED_SIZE` 常量；其余既有用例不需要改（闸门无副本时 `or plan` 退回原计划）。

### 8.2 验收数据

- `uv run pytest -q` → **1857 passed**（分支覆盖 **99.52%**，阈值 97%）
- `uv run ruff check .` → `All checks passed!`；`uv run ruff format --check .` → 通过
- `uv run mypy .` → `Success: no issues found in 167 source files`
- `uv run lint-imports` → `Contracts: 11 kept, 0 broken`
- `coverage_guard --min 90` → exit 0；`diff_coverage --base origin/main` → exit 0
- 定向变异 `batch12` → **393 个 / 1 survived（已记录等价，见 §8.3）**
- 证据：`docs/evidence/card-9-2-decision-adjust-plan.md`

### 8.3 变异结果（`batch12`：`app/decision.py` + `services/decision.py`）

393 个变异体 / 392 killed / **1 survived（等价）**：

| 变异体 | 位置 | 为什么等价 |
|---|---|---|
| `app.decision.x_render_json__mutmut_2` | `json.dumps(..., ensure_ascii=False, indent=2)` → `ensure_ascii=None` | `json.dumps` 只判 `ensure_ascii` 的**真值**，`None ≡ False` 输出逐字节相同（卡 5 §3.12 已记录；本卡未改动 `render_json`） |

其余全部 killed：含本卡新增的 `_effective_plan`（`or` 两边互换/置 `None`）与 `_record_if_needed` 的分支；
同时覆盖了卡 7-4 对 `services/decision.py`（`_GAP_FIELDS` / `_GAP_LAYERS` / `fragility=live.fragility`）的改动。

### 8.4 关闭项

- ✅ 卡 9-1 §7.4-②「决策入口不用 `adjusted_plan`」——已在卡 9-1 标注关闭并重生成其证据
- ⏳ 仍开放（另卡）：9-1 §7.4-①（L7 未落地 `max_position_pct`）、③（回测不走闸门）、④（`LARGE_POSITION_PCT` 与 `max_position_pct` 冲突）
