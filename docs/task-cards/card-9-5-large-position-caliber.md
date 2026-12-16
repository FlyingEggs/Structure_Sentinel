# 卡 9-5 · 大仓位确认口径统一（关闭卡 9-1 §7.4-④）

- **状态**：✅ 已完成（2026-12-16）｜变异 `batch24`：138 个 / survived = 0
- **前置**：4-3（RiskGate）、9-1（风险口径）、9-3（L7 上限）
- **方案依据**：卡 9-1 §7.4-④；`docs/architecture.md` §9；本卡裁决 **D1**（选方案 C）

## 0. 问题（实测，不是推测）

默认 BTC 链路（卡 9-3 之后）：

```
effective_leverage_cap(BTC_PARAMS, BTC_CONSTRAINTS) = 3.0
size_position(...) = PositionPlan(size_pct=0.10, leverage=3.0, risk_amount=0.02)
```

即 **保证金 10%、名义敞口 30%、止损 2% 时的真实风险只有 0.6%**（远低于 2% 预算）。

但 `execution/risk_gate.py` 里：

```python
if size > LARGE_POSITION_PCT:   # 0.10 > 0.05 → 恒真
```

**默认参数下每个 TRADE 计划恒 `NEED_CONFIRM / LARGE_POSITION`**，`APPROVE` 分支不可达。

结构性根因（比卡 9-1 §7.2 记的更严重）：

1. `_risk_adjusted_size` 已经先 `min(..., params.max_position_pct)`，**之后**才判 `LARGE_POSITION_PCT`；
2. 而 `LARGE_POSITION_PCT = 0.05` 低于**所有**品种的上限（BTC/ETH/GOLD/NVDA 0.10、螺纹/豆粕 0.08）；
3. ⇒ 缩完的仓位必落在 `(0.05, 上限]` ⇒ 该分支对默认参数恒为真。

量纲也不对：判据比的是「保证金占比」，经济含义却是「敞口」（10% 保证金 × 3 倍 = 30% 敞口）。

## 1. 目标 (Objective)

把「大仓位人工确认」的判据改成语义自洽的**相对判据**：**上游要求的仓位（原始计划）超出品种上限
`params.max_position_pct` 才是「大仓位」**；删除全局魔数 `LARGE_POSITION_PCT`。

- 默认引擎计划（L7 已把仓位夹在上限内，`raw == cap`）→ 自动放行（`APPROVE`）；
- 外部/手工计划要求超上限（`raw > cap`）→ `NEED_CONFIRM / LARGE_POSITION`，同时给出被夹到上限的
  `adjusted_plan`（「要了 30% 只批 10%」本来就是最该人工看一眼的场景）；
- 各品种自动适配（螺纹/豆粕上限 0.08 无需另配阈值）。

## 2. 修改范围 (In-Scope)

- 修改 `src/structure_sentinel/execution/risk_gate.py`：删 `LARGE_POSITION_PCT`；新增
  `_requests_above_cap(plan, params)`（用**原始 `plan.position_size_pct`** 与 `params.max_position_pct`
  比较）；`_apply_limits` 的大仓位分支改用它
- 修改 `tests/test_risk_gate.py`：3 条 `LARGE_POSITION` 用例改口径（0.06 → 0.20 超上限）+ 边界用例
  改为「恰好等于上限 → APPROVE」+ 3 条旧用例的输入从「超上限」改为「预算咬合」以免混测两件事
  + 新增「默认 L7 计划 → APPROVE」端到端断言
- 修改 `tests/test_backtest_runner.py`：`NEED_CONFIRM` 用例改用超上限计划并用 spy 记录真实 status
- 修改 `docs/architecture.md` §9（大仓位确认判据 + 闸门第 4/6 行）
- 修改 `scripts/mutmut_scope.py`：新增 `batch24`（`execution/risk_gate.py`）
- 文档：卡 9-1 §7.4-④ 标注「已由卡 9-5 关闭」并重生成证据

## 3. 非任务范围 (Out-of-Scope) —— 绝对不要碰

- [ ] 不改任何 `max_position_pct` 参数值（`data/instruments/*.json`、各 adapter 默认值）
- [ ] 不改 `_risk_adjusted_size` / `_stop_distance` 的风险口径（属卡 9-1）
- [ ] 不改 `engine/`（L7 公式属卡 9-3）、不改 `app/decision.py`（属卡 9-2）
- [ ] 不改黑天鹅（`BLACKOUT_WINDOW`）、合规、时段、杠杆各道判定与优先级
- [ ] 不改回测成本模型 / 指标 / 清单 / 审计

## 4. 裁决 (Constraints)

- **D1（方案 C）**：判据 = `原始 plan.position_size_pct > params.max_position_pct`。
  候选方案对比：A（参数层把上限降到 0.05，回测基线再刷一轮）、B（承认默认恒需人工确认，
  `APPROVE` 成死代码）——均被否。
- **D2**：仍**先夹后确认**（`adjusted_plan` 是夹过的计划），但「要不要确认」看**原始请求**；
  这样「超限」这件事不会被夹掉（否则该分支恒不可达）。
- **D3**：`plan.position_size_pct is None` 的路径不变（`_risk_adjusted_size` 返回 `None` → 提前 `APPROVE`）。
- 纯函数、无新 I/O、无新依赖。

## 5. 验收标准 (Acceptance Criteria)

- [x] 默认 L7 计划（= 上限 0.10）自动放行，不再是 `NEED_CONFIRM` <!-- check: uv run pytest tests/test_risk_gate.py -q --no-cov -->
- [x] 原始仓位超上限（0.20 > 0.10）→ `NEED_CONFIRM / LARGE_POSITION` 且 `adjusted_plan` 为上限 <!-- check: uv run pytest tests/test_risk_gate.py -q --no-cov -->
- [x] 原始仓位恰等于上限 → `APPROVE`（严格大于才算超限） <!-- check: uv run pytest tests/test_risk_gate.py -q --no-cov -->
- [x] 预算咬合但未超上限 → `RISK_CAPPED` + `APPROVE` <!-- check: uv run pytest tests/test_risk_gate.py -q --no-cov -->
- [x] 回测 `NEED_CONFIRM` 按「已确认」口径建仓 <!-- check: uv run pytest tests/test_backtest_runner.py -q --no-cov -->
- [x] 全局不再存在 `LARGE_POSITION_PCT` 魔数 <!-- check: uv run pytest tests/test_risk_gate.py::test_no_fixed_large_position_constant -q --no-cov -->
- [x] 品种参数文件零改动（判据相对化，不靠改参数） <!-- check: git diff --quiet -- data/instruments/btc.json data/instruments/eth.json data/instruments/gold.json data/instruments/nvda.json data/instruments/rebar.json data/instruments/soybean_meal.json -->
- [x] 全量测试通过（分支覆盖 ≥ 97%） <!-- check: uv run pytest -q -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] Lint 通过 <!-- check: uv run ruff check . -->
- [x] 分层契约不破 <!-- check: uv run lint-imports -->

## 6. 回退方案

单文件回退 `git checkout -- src/structure_sentinel/execution/risk_gate.py`（判据只由
`_requests_above_cap` 决定，对外 `GateResult` 契约未变）。

## 7. 修订记录与验收数据（实现期）

### 7.1 行为变化

- **默认链路恢复自动放行**：L7 产出 `size = params.max_position_pct`（BTC 0.10）→ 闸门
  `APPROVE / APPROVED`（卡 9-1 §7.4-④ 的「恒 `NEED_CONFIRM`」消失）；
- **超上限仍要确认**：外部/手工计划 `position_size_pct > max_position_pct`（0.20 > 0.10）→
  `NEED_CONFIRM / LARGE_POSITION`，同时给出被缩到上限的 `adjusted_plan`；
- 全局魔数 `LARGE_POSITION_PCT = 0.05` 删除；判据随品种参数自动适配（螺纹/豆粕上限 0.08）；
- 预算咬合（`RISK_CAPPED`）而未超上限的情形现在走 `APPROVE`，不再被「大仓位」拦下；
- **所有参数值未动**（`data/instruments/*.json` 与各 adapter 默认值零 diff），回测基线不变。

### 7.2 测试改动说明（不是"改断言迁就实现"）

`tests/test_risk_gate.py` 里按旧判据写死的用例对应**新事实**，逐条替换：

| 旧用例 | 旧输入 | 新输入 / 新断言 |
|---|---|---|
| `test_large_position_needs_confirm` | `size=0.06`（旧：> 5%） | `size=0.20`（新：> 上限 0.10） |
| `test_large_position_confirm_keeps_adjusted_plan` | `0.06` → 调整值 `0.06` | `0.20` → 调整值 `0.10` |
| `test_large_position_boundary_needs_no_confirm` | `0.05`（旧边界） | `== max_position_pct`（新边界） |
| `test_position_is_capped_by_max_position_pct` | 断言 `APPROVE` | 断言 `NEED_CONFIRM / LARGE_POSITION`（超上限即确认）+ 新增 `test_risk_budget_cap_within_limit_is_approved` 覆盖「预算咬合但未超上限 → APPROVE」 |
| `test_unknown_stop_distance_falls_back_to_exposure_budget` / `test_small_price_entry_still_computes_distance` | `size=0.5`（会顺带触发大仓位） | 改 `0.08`，把「预算兜底」与「超上限确认」两件事分开测 |
| `test_zero_leverage_is_passed_through` | 只断言仓位不变 | 增断言「不做风险换算但超上限仍要确认」 |

新增 `test_default_engine_plan_is_auto_approved`：**真实** L7（`size_position`）+ **真实**闸门，
断言默认 BTC 计划得到 `APPROVE / APPROVED`（这是本卡的端到端判据）。
新增 `test_no_fixed_large_position_constant`：断言模块里**不再有** `LARGE_POSITION_PCT` 属性，
给「删除魔数」这条验收项一个真正可执行的判据（而不是只检查参数文件没动）。

`tests/test_backtest_runner.py` 的 `test_enter_accepts_need_confirm_as_confirmed` 改用 `0.2`
并用 spy 包住**真实** `evaluate_gate` 记录 status，断言 `statuses == ["NEED_CONFIRM"]` 且
建仓仓位为上限——不再靠「0.06 恰好触发旧阈值」这类脆弱前提。

### 7.3 变异结果（`batch24`）

`uv run python scripts/mutmut_scope.py --run batch24`（`execution/risk_gate.py`；
测试集 `tests/test_risk_gate.py` + `tests/test_decision.py`）：
**138 个变异体 / survived = 0**（`no tests` / `suspicious` / `timeout` 均 0，2.61 mutations/second）。

### 7.4 验收数据

- `uv run pytest -q` → **1866 passed**（分支覆盖 **99.53%**，阈值 97%）
- `uv run ruff check .` → `All checks passed!`；`uv run ruff format --check .` → 208 文件通过
- `uv run mypy .` → `Success: no issues found in 167 source files`
- `uv run lint-imports` → `Contracts: 11 kept, 0 broken`
- `coverage_guard --min 90` → exit 0；`diff_coverage --base origin/main` → exit 0
- 证据：`docs/evidence/card-9-5-large-position-caliber.md`

### 7.5 未做（不在本卡）

- 卡 9-1 §7.4 的四项现已全部关闭；`LiveTrader`（卡 4-10）仍需二次批准。
- `LARGE_POSITION` 现在只在「上游超上限」时触发；若将来希望「接近上限也提醒」，
  需在 `Thresholds` 里引入相对比例（如 `0.9 × max_position_pct`），属策略变更另卡。
