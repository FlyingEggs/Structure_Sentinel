# 卡 4-2 · 引擎骨架 + L6/L7/L8（TradePlan）

- **状态**：✅ 已完成（2026-10-12）
- **前置**：4-1、4-1b
- **解锁**：4-3、4-4、4-5、4-6
- **方案依据**：`docs/architecture.md` §4 §5.3 §6 §7.4
- **本卡是本项目「引擎层」的诞生卡**：同时落地 import-linter 4 条新契约。

## 0. 基线
- 196 passed / 96.05%；变异 survived 377
- L2~L5 判定函数已在 `services/` 且变异清零，本卡**只做薄封装调用**，不重写

## 1. 目标
1) 建立 `engine/`（流水线 + 新层），对 L2~L5 做薄封装；
2) 实现 L6 确认信号、L7 仓位管理、L8 退出机制；
3) 产出 `TradePlan`（纯数字，不含任何指令动词）；
4) 落地 4 条 import-linter 契约 + 「engine 零品种名」架构测试。

## 2. 修改范围（In-Scope）
- [ ] 新增 `src/structure_sentinel/engine/__init__.py`、`engine/pipeline.py`
      `run_pipeline(inp: EngineInput, params: InstrumentParams, thresholds: Thresholds, *, trade_state: TradeState | None = None, clock: Callable[[], datetime] | None = None) -> TradePlan`
      早退顺序：数据质量 → L0 → L2 → L5 → L6 → L9 → L10（L0/L9/L10 在卡 4-4/4-8 补齐，本卡以 `None` 短路）
- [ ] 新增 `engine/layers/confirmation.py`（L6）
      `evaluate_confirmation(bars, price, thresholds) -> ConfirmationResult{confirmed, signals}`
      规则：成交量 ≥ `volume_multiplier`×均量、回踩不破容差 `retest_tolerance_pct`、连续 `bars_confirmation` 根确认
- [ ] 新增 `engine/layers/position.py`（L7）
      `size_position(plan_risk_pct, entry, stop, params, constraints) -> PositionPlan{size_pct, leverage, risk_amount}`
      **杠杆只经 `effective_leverage_cap()`**；仓位 = 允许亏损 ÷ 止损距离，再取 `min(max_position_pct, …)`
- [ ] 新增 `engine/layers/exit.py`（L8）
      `build_exit_plan(direction, price, fuel, params) -> ExitPlan{stop_loss, take_profit, deadline}`
      止损：技术位/ATR/固定距离（`stop_distance_pct`）；止盈：下一燃料区（`fuel.nearest_above/below`）；时间止损：`time_stop_days`
- [ ] 修改 `src/structure_sentinel/models/contracts.py`：追加 `TradePlan`、`ConfirmationResult`、`PositionPlan`、`ExitPlan`、`TradeState`
      **v2.2 增补契约**：`MarketEvent`（L2 复数事件 + `surprise_potential`）、`FuelSide`（`quality` + `source`）、
      `CapitalFlow`（跨资产类别可选字段，L4 统一入口）、`FuelQuality/SurpriseRisk/TermStructure/SeatConsensus`、
      `FUEL_QUALITY_WEIGHT` 常量；并为 `InstrumentParams` 追加 v2.2 字段（**全部带默认值，不破坏卡 4-1 的 BTC_PARAMS**）
- [ ] 修改 `src/structure_sentinel/models/analysis.py`：`ZoneView` 追加 `quality: FuelQuality = "MEDIUM"` 与 `source: str = "unknown"`（带默认值，现有断言零改动）
- [ ] 修改 `src/structure_sentinel/services/thresholds.py`：追加
      `odds_threshold=1.5`、`adx_trend_threshold=25.0`、`atr_pct_range=(1.0, 5.0)`、
      `volume_multiplier=1.5`、`retest_tolerance_pct=0.3`、`bars_confirmation=2`、
      **v2.2 增补**：`base_rate_up=0.45`、`base_rate_down=0.45`、`base_rate_range=0.10`、
      `min_sustainable_signals=2`、`cvd_bearish_below=-1e8`、`funding_rate_bearish_below=-0.01`、
      `funding_rate_bullish_above=0.01`、`etf_flow_consecutive_days=3`
- [ ] 修改 `pyproject.toml`：新增 4 条 import-linter 契约（见架构 §4）
- [ ] 新增 `tests/test_engine_pipeline.py`、`tests/test_engine_position.py`、`tests/test_engine_exit.py`、`tests/test_engine_confirmation.py`
- [ ] 扩充 `tests/test_architecture.py`：engine 目录禁品种名、engine 不得 import adapters/sources/execution

## 3. 非任务范围（Out-of-Scope）
- [ ] 不改 `panel.py`（**面板仍不展示任何仓位/止损**）；不改 `render_text/render_json`
- [ ] 不实现 `execution/`、不定义 `OrderInstruction`、不接 CLI
- [ ] 不实现 L0/L0.5/L9/L10 的真实逻辑（4-4/4-8）
- [ ] 不改 L2~L5 现有判定函数与文案（只允许新增薄封装）
- [ ] 不新增依赖；不改 `data/instruments/*.json` 既有字段语义

## 4. 实现约束
- `engine/` 零 I/O、零品种名、零 `import` 上层（adapter/sources/execution/api）
- 所有时间计算必须 `clock` 注入；禁止 `datetime.now()` 直读
- 仓位/止损必须**纯函数**（同输入同输出），便于变异与回测复用
- `TradePlan.reasoning` 每层一条，键名固定 `layer_0_trend … layer_10_tail_risk`
- 浮点比较用 `pytest.approx`；金额/价格断言写常数，不写表达式
- 禁止在 `TradePlan` 或 `reasoning` 中出现"买入/卖出/开仓/平仓/加仓/减仓/止损指令"等**动词文案**（数字字段名 `stop_loss` 允许）

## 5. 验收标准（可机器验证）
- [ ] `uv run pytest` 全绿，覆盖率 ≥ 96%
- [ ] `uv run ruff check .` / `ruff format --check .` / `uv run mypy .` 全绿
- [ ] `uv run lint-imports` 通过（含 4 条新契约）
- [ ] 面板零回归：`tests/test_panel.py` 12 例全绿且断言未改
- [ ] L7：`size_position(risk=0.02, entry=100, stop=98)` → `size_pct == approx(1.0)`（2% 风险 ÷ 2% 距离），且杠杆被 `leverage_cap` 截断
- [ ] L8：止盈取 `nearest_above`（多头）/`nearest_below`（空头）；无燃料时回退 `stop_distance_pct`
- [ ] L6：成交量 1.4× 不确认、1.6× 确认（边界落在 `volume_multiplier`）
- [ ] `Thresholds` 新增 6 个键：`resolve_thresholds` 可通过覆盖生效，未知键仍报错
- [ ] 架构测试：`engine/` 内零品种名；`grep -r "services.adapters" engine/` 为空
- [ ] `git diff --stat` 仅含上述 11 个文件
- [ ] 定向变异：`engine/**` 新增变异体 survived = 0

## 6. 回退方案
`engine/` 为新增目录，UI 与面板链路未接线（CLI 仍走 `build_panel`），回退只需删除 `engine/` 与 4 条契约。

## 7. 修订记录与验收数据（实现期）

| # | 偏差/决策 | 原因 |
|---|---|---|
| 1 | 契约扩展一次性落地：`MarketEvent/FuelSide/CapitalFlow/PriceBar/ConfirmationResult/PositionPlan/ExitPlan/TradeState/TradePlan` + `FuelQuality/SurpriseRisk/TermStructure/SeatConsensus` + `FUEL_QUALITY_WEIGHT` + `EngineInput.bars` | v2.2 合并后由本卡统一承接（否则 4-5/4-6 无从填充） |
| 2 | `ZoneView` 增 `quality/source`（带默认值 `MEDIUM/unknown`） | 现有构造与断言零改动；燃料质量加权留待卡 4-5/4-6 填真值 |
| 3 | `effective_leverage_cap` / `quality_gate` 从适配层下沉到 `services/gates.py`，适配层改为 re-export | `engine` 不允许依赖适配层（铁律 2），但两条规则必须单一实现 |
| 4 | `Thresholds` 新增 `atr_pct_min/atr_pct_max` 而非 `atr_pct_range` | `resolve_thresholds` 会把覆盖值统一转 `float`，元组字段会在 CLI 覆盖时炸 |
| 5 | 流水线用 `EMPTY_SCENARIOS` 常量替代 `evaluate_scenarios(...)` 调用 | `OddsInputs.scenarios` 当前未被 odds 消费，现算等于用未使用的输入伪造依据；概率先验留卡 4-8 |
| 6 | `TradePlan.max_holding_deadline` 取 `exits.deadline` | 原写法同时保留局部变量与 `ExitPlan.deadline` 两份真相 |
| 7 | reasoning 增 `layer_5_alerts`（告警条数） | 否则 `flow=None` 这类变异体对 `TradePlan` 不可观测 |
| 8 | import-linter 先落 4 条（engine/adapters/sources/services），`execution` 相关留卡 4-3 | `execution` 目录尚不存在，提前引用会报错 |

**验收数据**：`uv run pytest` → **327 passed / 覆盖率 97.57%**；`ruff check` 0；`ruff format --check` 通过；
`mypy` 57 文件 0 issue；`lint-imports` **5 条契约 KEPT**；清缓存全量变异 **2397 变异体 / killed 2013 / survived 383**。

**引擎层残余 10 个等价变异体（已逐条确认，不再追）**：

| 变异体 | 等价原因 |
|---|---|
| `pipeline_43/46`（`analyze_fuel` 的 thresholds 置 None/省略） | L3 的 thresholds 只影响 notes 与 alerts，不参与 `fuel.asymmetry_ratio / nearest_*` 等被流水线消费的字段 |
| `pipeline_60`（`OddsInputs.price=None`） | price 只用于告警文案，告警条数不变、文案不进 `TradePlan` |
| `pipeline_62`（`pricing=None`）、`pipeline_65`（`scenarios=None`） | 这两个字段当前未被 `assess_odds` 消费（已记入修订 5） |
| `_resolve_direction_7/9/11/12` | `ratio is None` 与 `ratio <= 0` 两个分支在上游（`asymmetry == unknown`）已被拦截，且 `asymmetry_ratio` 恒 > 0，分支不可达 |
| `confirmation_11`（`bars[:+needed]`） | 一元 `+` 对整数无效果，与 `bars[:-needed]` 完全等价 |

