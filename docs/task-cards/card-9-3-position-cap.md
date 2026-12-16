# 卡 9-3 · L7 仓位上限落地（关闭卡 9-1 §7.4-①）

- **状态**：✅ 已完成（2026-12-15）｜变异 `batch22`：53 个 / survived = 0
- **前置**：4-2（L7）、9-1（闸门口径）、9-2（决策入口用可执行计划）
- **方案依据**：卡 9-1 §7.4-①；`docs/architecture.md` §7.3

## 0. 问题（卡 9-1 实测）

- L7 `size_position` 只算 `risk_amount / distance_pct`：**没落地 `params.max_position_pct`**
  （卡 4-2 文字与 §7.3 都写了 `min(…, max_position_pct, …)`，实现里没有）；
- 杠杆没进分母：`size = risk / distance` 在 `leverage > 1` 时实际风险是 `size × leverage × distance`
  = 预算 × leverage（**风险被放大 leverage 倍**）。
- 结果：BTC 默认参数下引擎出 `size = 1.0`（"全仓保证金"），与 `max_position_pct=0.10` 矛盾。

## 1. 目标 (Objective)

`size_position` 改成一式到底：

```
size = min(risk_amount / (leverage × distance_pct), params.max_position_pct)
risk_amount = min(risk_pct, params.max_risk_per_trade_pct)
```

与卡 9-1 的闸门口径（`risk = size × leverage × distance`）**同一条公式**，让 L7 算出来的数字过闸不再被改；
`leverage ≤ 0` 返回全 0 + `ZERO_LEVERAGE`（禁止除零）。

## 2. 修改范围 (In-Scope)

- 修改 `src/structure_sentinel/engine/layers/position.py`：新公式 + `ZERO_LEVERAGE`
- 修改 `tests/test_engine_position.py`：按新口径重写（上限 / 杠杆进分母 / 零杠杆）
- 修改 `tests/test_engine_pipeline.py`：尺寸期望（1.0→0.10、0.5→0.05、0.25→0.025）+ 组合层两例
- 修改 `tests/test_engine_fragility.py`：尺寸期望（1.0→0.10、0.5→0.05、0.25→0.025、0.4→0.04）
- 修改 `docs/architecture.md` §7.3 仓位行
- 修改 `scripts/mutmut_scope.py`：新增 `batch22`（`engine/layers/position.py`）
- 文档：卡 9-1 §7.4-① 标注「已由卡 9-3 关闭」并重生成证据

## 3. 非任务范围 (Out-of-Scope) —— 绝对不要碰

- [ ] 不改 `execution/risk_gate.py`（口径 9-1 已定）
- [ ] 不改 `backtest/runner.py`（属于卡 9-4）
- [ ] 不改 `InstrumentParams` / 参数 JSON 的默认值（`max_position_pct` 仍 0.10）
- [ ] 不改 `LARGE_POSITION_PCT`（卡 9-1 §7.4-④ 仍开放，另卡）
- [ ] 不改组合层 `portfolio.py`

## 4. 实现约束 (Constraints)

- 纯函数、零 I/O、零时钟；禁止除零（距离 0 / 杠杆 0 都有明确分支）
- 杠杆唯一裁决点仍是 `effective_leverage_cap(params, constraints)`

## 5. 验收标准 (Acceptance Criteria)

- [x] 上限触发：BTC 默认参数 `size == 0.10`（不是 1.0 / 0.33） <!-- check: uv run pytest tests/test_engine_position.py -q --no-cov -->
- [x] 上限未触发：`size == risk / (leverage × distance)`（杠杆进分母） <!-- check: uv run pytest tests/test_engine_position.py -q --no-cov -->
- [x] 距离 0 / 杠杆 0 → 全 0 + 原因码，不除零 <!-- check: uv run pytest tests/test_engine_position.py -q --no-cov -->
- [x] 流水线/脆弱性尺寸全部按新口径 <!-- check: uv run pytest tests/test_engine_pipeline.py tests/test_engine_fragility.py -q --no-cov -->
- [x] 全量测试通过 <!-- check: uv run pytest -q -->

> 变异 `batch22` 结果记录在 §7.3（不在 `card_check` 命令白名单内，不写成带 check 的验收项）。

## 6. 回退方案

单文件回退 `git checkout -- src/structure_sentinel/engine/layers/position.py` + 对应测试期望。

## 7. 修订记录与验收数据（实现期）

### 7.1 行为变化

- **BTC 默认引擎 `size`：1.0 → 0.10**（`max_position_pct` 生效）；`L10`/`L3.6` 乘数作用在 0.10 上
  （黑天鹅 0.05、黑天鹅×脆弱 0.025、floor 0.4 → 0.04）；
- 组合层默认参数下：原 `SINGLE_INSTRUMENT_EXPOSURE`（size 1.0 > 10%）不再发生，改为
  `PORTFOLIO_TOTAL_RISK` 按比例缩到 6%（`scale=0.60`）；单品种否决分支改由 `open_risks=0.05` 用例覆盖；
- 卡 9-1 §7.4-④ 更显性：默认参数下 `size=0.10 > LARGE_POSITION_PCT=0.05` → 实盘/纸交易闸门恒 `NEED_CONFIRM`
  （仍开放，需参数或阈值层裁决；卡 9-4 在回测里用「已确认」口径处理）。

### 7.2 验收数据

- `uv run pytest -q` → **1864 passed**（分支覆盖 **99.53%**，阈值 97%）
- `uv run ruff check .` → `All checks passed!`；`uv run ruff format --check .` → 通过
- `uv run mypy .` → `Success: no issues found in 167 source files`
- `uv run lint-imports` → `Contracts: 11 kept, 0 broken`
- `coverage_guard --min 90` → exit 0；`diff_coverage --base origin/main` → exit 0
- 证据：`docs/evidence/card-9-3-position-cap.md`

### 7.3 变异结果（`batch22`）

`uv run python scripts/mutmut_scope.py --run batch22`（`engine/layers/position.py`；
测试集 `test_engine_position.py` + `test_engine_pipeline.py` + `test_engine_fragility.py`）
→ **53 个变异体 / survived = 0**（一轮清零）。
