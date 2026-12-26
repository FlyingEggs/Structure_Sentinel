# 卡 9-7 · TCA 最小闭环：成交记录带 `expected_price` / `slippage_bps`，并与 `CostModel` 对照

- **状态**：✅ 已完成（2026-12-19）｜`Fill`/`TradeRecord` 增 `expected_price`/`slippage_bps`（默认 None）；`paper_trader.execute(..., slippage_bps=0.0)` 按方向不利偏移；新增 `execution/tca.py`（汇总 + 三态对照）；`batch43` 172:1（1 等价）；全量 2803 passed / 99.64%
- **前置**：4-3（`paper_trader` / `trade_log`）、4-7（`CostModel`）、4-12（成本声明审计）
- **预估**：0.5–1d

## 0. 问题（2026-12-19 核查）

| 事实 | 证据 |
|---|---|
| 滑点只是**假设**（静态 bps），没有任何「实际滑点」记录 | `CostModel.slippage_bps`（默认 0.0，须显式声明）；`backtest/costs.py` 静态偏移 |
| 纸交易撮合只有 `fee_rate`，**没有滑点参数** | `execution/paper_trader.py::execute(instruction, *, fee_rate=0.0)` |
| `Fill` 只有 `price`/`fee`，`TradeRecord` 只有 `fill_price` | `models/contracts.py` |
| 没有 TCA 模块（「实际 vs 模型」的对照） | 全库 `TCA` 零命中 |

即：回测赔率与 paper 成交之间**没有可量化的滑点反馈**。

## 1. 目标

1. `Fill` / `TradeRecord` 增可选字段 `expected_price`（委托价）与 `slippage_bps`（实际滑点，正=不利）；
2. `paper_trader.execute(..., slippage_bps=0.0)`：按方向做**不利**偏移（买上浮、卖下浮），默认 0.0 与改动前逐字一致；
3. 新增 `execution/tca.py`：`summarize_slippage(records)`（mean/median/worst，空样本 `None` 不用 0 冒充）
   + `compare_to_cost_model(summary, model)` 三态（`INSUFFICIENT` / `WITHIN_COST_MODEL` / `EXCEEDS_COST_MODEL`）；
4. `app/decision.py::_write_record` 把 `fill.expected_price` / `fill.slippage_bps` 写进 `TradeRecord`。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/models/contracts.py`：`Fill` 增 `expected_price: float | None = None`、`slippage_bps: float | None = None`；
  `TradeRecord` 增同两个字段（默认 `None`）
- [ ] `src/structure_sentinel/execution/paper_trader.py`：`execute(instruction, *, fee_rate=0.0, slippage_bps=0.0)`；
  不利偏移 `price × (1 ± slippage_bps/10000)`；`slippage_bps < 0` → `ValueError`；`Fill` 填 `expected_price` 与 `slippage_bps`
- [ ] `src/structure_sentinel/execution/tca.py`（新）：`SlippageSummary`、`summarize_slippage`、`compare_to_cost_model`（纯函数）
- [ ] `src/structure_sentinel/execution/trade_log.py`：`OPTIONAL_RECORD_FIELDS` 加 `expected_price` / `slippage_bps`，`_record` 读 `raw.get(...)`
- [ ] `src/structure_sentinel/app/decision.py`：`_write_record` 的 `TradeRecord(...)` 补两字段
- [ ] 测试：`tests/test_paper_trader.py`（滑点方向/默认 0/负值报错）、`tests/test_trade_log.py`（新字段往返 + 旧行无这两字段仍可读）、
  新增 `tests/test_tca.py`、`tests/test_decision.py`（精确载荷补两字段）
- [ ] `scripts/mutmut_scope.py`：新增 `batch43`（`execution/paper_trader.py` + `execution/tca.py` + `execution/trade_log.py`；
  测试 `test_paper_trader.py` + `test_tca.py` + `test_trade_log.py` + `test_decision.py`）
- [ ] 文档：`docs/task-cards/README.md` 9-7 行；本卡 + 证据

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] **不做执行算法**（TWAP/VWAP/POV/冰山）；不做真实盘口滑点测量（实盘被卡 4-10 锁着）
- [ ] 不改 `backtest/**`（`CostModel` / `fill_price` 假设不动）、不改 `engine/**`、不改 `services/**`
- [ ] 不改 `risk_gate.py` / `order_translator.py`；不新增 CLI 入口
- [ ] 不改 `pyproject.toml` / `uv.lock`

## 4. 裁决 (Constraints)

- **D1｜符号约定**：`slippage_bps` **正数 = 不利成本**（买价上浮 / 卖价下浮）；`< 0` 直接 `ValueError`（不静默取绝对值）；
- **D2｜默认兼容**：`Fill` / `TradeRecord` 新字段默认 `None`；**老 JSONL 行没有这两字段仍可读**（列入
  `OPTIONAL_RECORD_FIELDS`）；默认 `slippage_bps=0.0` 时 `fill.price == instruction.price`（与改动前逐字一致）；
- **D3｜对照口径**：单边假设成本 = `(spread_bps + slippage_bps) / 2`（与 `backtest/costs.one_side_fraction` 同口径，
  但不在 `execution` 里 import `backtest`，就地算并写注释）；`mean_bps > 假设` → `EXCEEDS_COST_MODEL`；
- **D4｜空样本不冒充**：没有带 `slippage_bps` 的记录 → `summarize_slippage` 返回 `None`、`compare_to_cost_model` 返回 `INSUFFICIENT`；
- **D5｜诚实边界**：paper 默认滑点 0，所以当前记录的 realized 也是 0 —— 本卡交付的是**记录格式 + 汇总 + 对照**，
  真实测量要等 4-10；报告/卡里写明。

## 5. 验收标准 (Acceptance Criteria)

- [x] 纸交易滑点方向 / 默认 0 / 负值报错 <!-- check: uv run pytest tests/test_paper_trader.py -q --no-cov -->
- [x] TCA 汇总与三态对照 <!-- check: uv run pytest tests/test_tca.py -q --no-cov -->
- [x] 交易日志新字段往返 + 旧行兼容 <!-- check: uv run pytest tests/test_trade_log.py -q --no-cov -->
- [x] 决策记账精确载荷 <!-- check: uv run pytest tests/test_decision.py -q --no-cov -->
- [x] 引擎 / 回测 / 阈值 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/backtest/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock -->
- [x] 注册表只增不减（≥18；9-36/9-50 扩池后 91） <!-- check: uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())>=18, a()" -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异 `batch43`：survived = 0 或逐条记录等价

## 6. 回退方案

删除 `execution/tca.py` 与 `tests/test_tca.py`；`Fill`/`TradeRecord` 去掉两字段；`paper_trader` 去掉 `slippage_bps` 形参；
`trade_log` 去掉两个 optional 字段；`app/decision.py` 去掉两实参；`mutmut_scope.py` 去掉 `batch43`。

## 7. 修订记录与验收数据（实现期）

### 7.1 改动清单

- `src/structure_sentinel/models/contracts.py`：`Fill` 增 `expected_price` / `slippage_bps`（默认 `None`）；`TradeRecord` 增同两字段（默认 `None`）；
- `src/structure_sentinel/execution/paper_trader.py`：`execute(..., slippage_bps=0.0)`；新增 `_adverse_price`（`LONG` 上浮 / 其余下浮，
  0 原样）；`slippage_bps < 0` → `ValueError`；`Fill` 填 `expected_price=instruction.price`、`slippage_bps`；
- `src/structure_sentinel/execution/tca.py`（新）：`SlippageSummary(count, mean_bps, median_bps, worst_bps)`、
  `summarize_slippage()`、`assumed_one_side_bps()`、`compare_to_cost_model()`（`INSUFFICIENT` / `WITHIN_COST_MODEL` / `EXCEEDS_COST_MODEL`）；
- `src/structure_sentinel/execution/trade_log.py`：`OPTIONAL_RECORD_FIELDS` 增 `expected_price` / `slippage_bps`；`_record` 读 `raw.get(...)`；
- `src/structure_sentinel/app/decision.py`：`_write_record` 的 `TradeRecord(...)` 补 `expected_price=fill.expected_price` / `slippage_bps=fill.slippage_bps`；
- 测试：`tests/test_paper_trader.py` +5（默认 0 / 买上浮 / 卖下浮 / 手续费按成交价 / 负值报错）；
  `tests/test_tca.py`（新，8 条）；`tests/test_trade_log.py` +2（新字段往返 / 旧行无两字段可读）；`tests/test_decision.py` 精确载荷补两字段；
- `scripts/mutmut_scope.py`：新增 `batch43`（`paper_trader.py` + `tca.py` + `trade_log.py`；4 个测试文件）。

### 7.2 裁决执行

- **D1**：正=不利；`< 0` 抛 `ValueError`（`test_negative_slippage_is_rejected`）；买上浮 / 卖下浮各一条；
- **D2**：新字段默认 `None`；默认 `slippage_bps=0.0` 时 `fill.price == instruction.price`（`test_default_slippage_is_zero_and_keeps_price`）；
  旧 JSONL 行无 `expected_price`/`slippage_bps`/`decision_id` 仍可读（`test_legacy_line_without_tca_fields_is_readable`）；
- **D3**：`assumed_one_side_bps = (spread_bps + slippage_bps) / 2`（`test_assumed_one_side_is_half_of_round_trip`）；
  比较**不含等号**：均值 == 假设 → `WITHIN`（边界用例）；
- **D4**：无记录 / 无 `slippage_bps` → `None` + `INSUFFICIENT`（三条用例）；
- **D5**：模块 docstring 写明「纸交易默认滑点 0 → realized 也是 0；真实测量等 4-10」，本卡只交付记录格式 + 汇总 + 对照。

### 7.3 变异 `batch43`（`paper_trader.py` + `tca.py` + `trade_log.py`，172 变异体）

- **172 变异体 / 171 killed / survived = 1**：`execution.trade_log.x_append__mutmut_16` =
  `json.dumps(..., ensure_ascii=False)` → `ensure_ascii=None` —— **等价**（`json.dumps` 按真值判断，输出字节相同；
  同类等价体在卡 8-17 / 9-2 已记录）→ **新代码零非等价幸存**。

### 7.4 验证数据

- 受影响子集（`test_paper_trader` + `test_tca` + `test_trade_log` + `test_decision`）：**115 passed**；
- 全量 `uv run pytest -q`：**2803 passed / 分支覆盖 99.64%**（阈值 97%）；
- `ruff check .` / `ruff format --check .` / `mypy .` / `lint-imports`（11 kept, 0 broken）全绿；
- `card_check --card docs/task-cards/card-9-7-tca-minimal.md --strict --write-evidence`：**11/11 PASS**。
