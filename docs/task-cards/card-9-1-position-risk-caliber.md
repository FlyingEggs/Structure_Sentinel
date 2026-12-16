# 卡 9-1 · 闸门「单笔风险」口径修正（风险 = 敞口 × 止损距离；接上 `max_position_pct`）

- **状态**：✅ 已完成（2026-12-15）
- **前置**：4-3（RiskGate）、4-7（回测）、4-11（组合层「敞口 = 仓位 × 杠杆」的既有定义）
- **方案依据**：`docs/architecture.md` §7.3；卡 4-3 §7
- **裁决**：
  - **D1**：`size_pct` 视为「仓位 / 保证金占权益」；**敞口 = `size_pct × leverage`**（与 `engine/layers/portfolio.py::_exposure` 同口径）；**止损距离 = `|entry − stop| / entry`**；**单笔风险 = 敞口 × 止损距离**。
  - **D2**：闸门按**风险**复核：`risk > max_risk_per_trade_pct` → `size = max_risk / (leverage × distance)`；并追加 `size ≤ max_position_pct`（把一直没被任何代码读取的参数接上）。
  - **D3**：止损缺失 / 距离 ≤ 0 / 入场价非正 → 算不出风险，退回「敞口 ≤ 预算」的保守口径（`size = max_risk / leverage`）。
  - **D4**：闸门仍只做「只缩不放」，`RISK_CAPPED` 原因常量不变，`LARGE_POSITION_PCT = 0.05` 不变。

## 0. 实测证据（改之前，只读探针）

| 事实 | 数值 / 位置 |
|---|---|
| 引擎侧 plan | `size_position` 产出 `size = 1.0`（2% 风险 ÷ 2% 止损），`leverage = 1.0`，`distance = 0.02` |
| 旧闸门 | `size × leverage = 1.0 > 0.02` → 夹到 **`0.02`**（`RISK_CAPPED`） |
| 旧闸门口径下真实风险 | `0.02 × 1.0 × 0.02 = 0.0004`（**0.04%**），不是预算的 2% |
| 旧口径与止损距离无关 | 止损距离 2× → 夹完仍是 `0.02`（风险实际放大 2 倍） |
| `max_position_pct` | `0.10`，**全仓无任何代码读取**（`git grep max_position_pct -- src` 只有 params 定义与校验） |
| 乘数被吞 | 引擎侧把 size 乘 0.5（0.5）→ 闸门仍夹到 `0.02`：**乘数完全无效** |
| golden 回测（34 根、1 笔成交） | 引擎侧净值 `110.7933`；过闸后 `100.2159`；闸门侧再乘 0.5 → `100.1079` |
| 决策入口 | `app/decision.py` 的 `DecisionView` / `trade_log` / `translate_order` 都用 **raw `plan`**，`gate.adjusted_plan` 只用于 `gate.reason`（见 §7.4） |

## 1. 目标 (Objective)

把闸门的「单笔风险」从 `size × leverage`（名义，**量纲错**）改成正的真风险 `size × leverage × 止损距离`，
并把「最大仓位」`max_position_pct` 接上——使**风险预算**与**仓位上限**两件事各自有意义，且不再静默吞掉乘数。

## 2. 修改范围 (In-Scope) —— 实施结果

- 修改 `src/structure_sentinel/execution/risk_gate.py`：
  - `_risk_adjusted_size` 改风险口径 + `min(..., params.max_position_pct)`；
  - 新增 `_stop_distance(plan) -> float`（缺字段/入场价非正返回 0.0）；
  - docstring 写清 `size / leverage / distance / risk` 四个量的关系。
- 修改 `tests/test_risk_gate.py`：按旧口径写死的 2 条用例替换为 8 条（风险边界、杠杆×距离联动、
  `max_position_pct` 上限、止损缺失/距离 0/入场价非正的兜底、零杠杆放行、超大计划 → 大仓位确认）。
- 修改 `docs/architecture.md` §7.3：新增「单笔风险」行与口径说明。
- 修改 `docs/config_reference.md`：`max_position_pct` 说明补上「由闸门落实」。
- 修改 `docs/task-cards/card-4-3-execution-risk-gate-paper.md` §7：第 7 条注明口径被本卡取代。
- 修改 `scripts/mutmut_scope.py`：新增 `batch19`（`execution/risk_gate.py` + `tests/test_risk_gate.py`、`tests/test_decision.py`）。
- 新增 `docs/evidence/card-9-1-position-risk-caliber.md`（`card_check.py` 生成）。
- **未改**（见 §3）。

## 3. 非任务范围 (Out-of-Scope) —— 绝对不要碰

- [ ] 不改 `engine/layers/position.py`（L7 的 `min(max_position_pct, …)` 落地见 §7.4-①）
- [ ] 不改 `app/decision.py`（`adjusted_plan` 尚未被采用，见 §7.4-②）
- [ ] 不改 `backtest/runner.py`（回测不经闸门，见 §7.4-③）
- [ ] 不改参数默认值、不改 `LARGE_POSITION_PCT`（见 §7.2 / §7.4-④）
- [ ] 不动引擎/执行层其它模块；**不做卡 7-3（L3.6 脆弱性）**

## 4. 实现约束 (Constraints)

- 纯函数、零 I/O、零时钟（与卡 4-3 一致）；
- 只缩不放：一路 `min(...)`，`RISK_CAPPED` 原因常量不变；
- 缺字段不炸：`size / leverage / entry / stop` 为 `None` 或非正都有明确分支（禁止除零）；
- 禁止 `print`；日志用 `logging`。

## 5. 验收标准 (Acceptance Criteria)

- [x] 风险恰好等于预算时不缩减（二进制精确边界 `1/32 × 2 × 0.5`） <!-- check: uv run pytest tests/test_risk_gate.py -q --no-cov -->
- [x] 风险超预算按 `max_risk / (leverage × distance)` 缩（杠杆翻倍 → 上限减半） <!-- check: uv run pytest tests/test_risk_gate.py -q --no-cov -->
- [x] `size > max_position_pct` 时按上限缩 <!-- check: uv run pytest tests/test_risk_gate.py -q --no-cov -->
- [x] 止损缺失 / 距离为 0 / 入场价非正 → 退回「敞口 ≤ 预算」兜底 <!-- check: uv run pytest tests/test_risk_gate.py -q --no-cov -->
- [x] 杠杆为 0 / None 原样放行（禁止除零） <!-- check: uv run pytest tests/test_risk_gate.py -q --no-cov -->
- [x] 闸门全量用例通过 <!-- check: uv run pytest tests/test_risk_gate.py -q --no-cov -->
- [x] 全量测试通过（分支覆盖 ≥ 97%） <!-- check: uv run pytest -q -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约不破 <!-- check: uv run lint-imports -->

## 6. 回退方案

单文件回退：`git checkout -- src/structure_sentinel/execution/risk_gate.py`（口径只由这个函数决定；
`RISK_CAPPED` / `LARGE_POSITION` 的对外契约未变）。

## 7. 修订记录与验收数据（实现期）

### 7.1 验收数据

- `uv run pytest -q` → **1796 passed**（分支覆盖 **99.51%**，阈值 97%）
- `uv run ruff check .` → `All checks passed!`；`uv run ruff format --check .` → 通过
- `uv run mypy .` → `Success: no issues found in 163 source files`
- `uv run lint-imports` → `Contracts: 11 kept, 0 broken`
- `coverage_guard --min 90` → exit 0；`diff_coverage --base origin/main` → exit 0
- 定向变异（`batch19`）→ **131 个 / survived = 0**（见 §7.6）
- 证据文件：`docs/evidence/card-9-1-position-risk-caliber.md`（`card_check.py` 生成）

### 7.2 行为变化（必须知道）

- 默认 BTC 参数：`size_position` 产出 `size = 1.0` → 闸门夹到 `max_position_pct = 0.10`，
  而 `0.10 > LARGE_POSITION_PCT (0.05)` → **真实 TRADE 计划的闸门结论由
  `APPROVE / RISK_CAPPED` 变成 `NEED_CONFIRM / LARGE_POSITION`**。
- 这是「按风险口径算出来的仓位本来就该是 10%（2% 风险 ÷ 2% 止损）」的必然结果，不是 bug；
  要让默认计划回到自动放行，应在**参数层**把 `max_position_pct` 调到 ≤ 0.05，或另开卡调 `LARGE_POSITION_PCT`
  （都属阈值裁决，不在本卡）——**实际由卡 9-5 以第三种方式关闭**：判据改为「原始仓位 > 上限」，删除该魔数。
- 风险预算现在**真的**与止损距离挂钩：止损越远，允许的仓位越小（旧口径完全无关）。

### 7.3 测试改动说明（不是"改断言迁就实现"）

`tests/test_risk_gate.py` 两条旧用例按旧口径写死（`size×leverage ≤ 预算`）：
`test_position_is_scaled_to_risk_budget`（期望 0.02）与 `test_risk_scale_divides_by_leverage`（期望 0.01）。
本卡把口径改对之后，它们对应的**新事实**分别是「被 `max_position_pct` 夹到上限」与
「风险预算按 `leverage × distance` 缩放」，因此替换为同名语义的新用例 + 新增 6 条边界/兜底用例。

### 7.4 同批发现的其它口径不一致（**未修**，待后续卡）

| # | 事实 | 影响 | 建议 |
|---|---|---|---|
| ① | L7 `size_position` 没落地 `min(max_position_pct, …)`（卡 4-2 文字有、验收数字 1.0 没有） | `size = 1.0` 表示"全仓保证金"，与 10% 上限矛盾；回测用 1.0 算净值 | ✅ **已由卡 9-3 关闭**（同时把杠杆放进分母） |
| ② | `app/decision.py` 用 raw `plan`：`DecisionView` / `trade_log` / `translate_order` 都**不用** `gate.adjusted_plan` | 闸门夹出来的仓位/杠杆只是"建议"，实际记账与纸交易用的是未夹的计划 | ✅ **已由卡 9-2 关闭** |
| ③ | 回测 `runner` 不走 `evaluate_gate` | 回测里看不到闸门效果（本轮实验：`110.79` vs 过闸后 `100.22`） | ✅ **已由卡 9-4 关闭** |
| ④ | `LARGE_POSITION_PCT = 0.05` 与 `max_position_pct = 0.10` 冲突（见 §7.2） | 默认参数恒 `NEED_CONFIRM` | ✅ **已由卡 9-5 关闭**（判据改为「原始仓位 > 上限」，删除魔数） |

### 7.5 定向变异

`uv run python scripts/mutmut_scope.py --run batch19`（作用域 `execution/risk_gate.py`；
测试集 `tests/test_risk_gate.py` + `tests/test_decision.py`；跑完自动还原 `pyproject.toml`）。
结果：见 §7.6。

### 7.6 变异结果

`uv run python scripts/mutmut_scope.py --run batch19` → **131 个变异体 / survived = 0**
（`no tests` / `suspicious` / `timeout` 均 0，2.34 mutations/second）。

| 轮次 | 变异体 | survived | 处理 |
|---|---|---|---|
| 1 | 132 | 2 | `entry <= 0.0 → <= 1.0`（补「入场价 0.5」迷你报价用例）；`return 0.0 → 1.0`（等价：下游遇 1.0 走 `max_risk/leverage`，与兜底同式）→ **改实现**：提成常量 `UNKNOWN_STOP_DISTANCE = 1.0` |
| 2 | 131 | 1 | `distance <= 0.0` 分支 `/ leverage → * leverage`（补 `stop == entry` 且 `leverage = 2.0` 的兜底用例） |
| 3 | 131 | **0** | — |
