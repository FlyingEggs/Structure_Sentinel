# 卡 4-8 · L0 大趋势 + L0.5 市场状态（半自动/全自动）

- **状态**：待批准
- **前置**：4-2（`engine/` 与 `EngineInput.macro/state` 已就位）
- **解锁**：完整十层链路（L0→L10 全通）
- **方案依据**：`docs/architecture.md` §2 §6 §8
- **定位**：本卡之后十层逻辑**全部可运行**，引擎不再有 `None` 短路。

## 1. 目标
1) L0：把 DXY / 10Y / 实际利率 / 纳指期货翻译成 `allowed_directions`（半自动：给出方向许可，人可覆盖）；
2) L0.5：用 OHLC 序列算 ADX(14)、ATR%、HH/HL 结构，输出 `MarketState`（全自动）。
两者均为纯函数，禁止 I/O。

## 2. 修改范围（In-Scope）
- [ ] 新增 `src/structure_sentinel/services/sources/fred.py`
      `FredClient`：注入 `HttpTransport`；`fetch_series(series_id) -> tuple[float, ...]`（DXY/10Y/实际利率）
      异常收敛 `DataSourceError`；缺观测值 → 抛错而不是 0 填充
- [ ] 新增 `tests/fixtures/fred_dxy.json`、`fred_us10y.json`、`fred_real_yield.json`
- [ ] 新增 `engine/layers/trend.py`（L0）
      `evaluate_trend(macro: MacroState | None, thresholds: Thresholds) -> TrendResult{trend, allowed_directions}`
      规则（默认，可在 `Thresholds` 调）：
      - `dxy` 上行 且 `us10y_yield > us10y_above` → 禁止 `LONG`
      - `policy_stance == "HAWKISH"` 且 `weekly_trend == "DOWN"` → 禁止 `LONG`
      - `policy_stance == "DOVISH"` 且 `weekly_trend == "UP"` → 禁止 `SHORT`
      - `macro is None` → 返回 `allowed_directions = ("LONG","SHORT")` 并标记 `degraded=True`（**不阻断**，但要可审计）
- [ ] 新增 `engine/layers/market_state.py`（L0.5）
      `compute_adx(bars, period=14) -> float`、`compute_atr_pct(bars, period=14) -> float`
      `classify_structure(bars) -> TrendState`（HH/HL vs LH/LL vs RANGE）
      `evaluate_market_state(bars, thresholds) -> MarketState`
- [ ] 修改 `models/contracts.py`：追加 `TrendResult{trend, allowed_directions, degraded}`
- [ ] 修改 `services/thresholds.py`：`us10y_above=4.5`、`adx_trend_threshold=25.0`、`atr_pct_range=(1.0,5.0)`（若 4-2 已加则复用）
- [ ] 修改 `engine/pipeline.py`：接入 L0/L0.5（替换 `None` 短路）
- [ ] 新增 `tests/test_engine_trend.py`、`tests/test_engine_market_state.py`、`tests/test_sources_fred.py`

## 3. 非任务范围（Out-of-Scope）
- [ ] 不做"鹰派/鸽派"的 NLP 判定（`policy_stance` 由人在快照里填，系统只读）
- [ ] 不做多周期（周/日/小时）聚合，只用传入的单一序列
- [ ] 不做形态识别（头肩/三角等），只做 HH/HL 结构
- [ ] 不改 L2~L10 现有逻辑
- [ ] 不新增依赖（ADX/ATR 用纯 Python 实现）

## 4. 实现约束
- **ADX/ATR 必须有手算对照测试**：用教科书样例或自算的小序列，断言到 `1e-6`
- `bars` 长度不足 `2*period` → 抛 `SnapshotValidationError("bars", "样本不足以计算 ADX")`，禁止返回 0
- `degraded=True` 时必须写入 `TradePlan.reasoning["layer_0_trend"]`，便于事后审计"这次没看宏观"
- L0 规则顺序固定，先判 DXY/利率，再判 policy/weekly，避免"最后命中者获胜"的隐式行为
- 纯函数：禁止在层内 import `services/sources`

## 5. 验收标准
- [ ] `uv run pytest` 全绿，覆盖率 ≥ 96%
- [ ] `uv run ruff check .` / `ruff format --check .` / `uv run mypy .` / `uv run lint-imports` 全绿
- [ ] ADX 对照：已知序列算出 `≈ 27.5`（±1e-6）；`bars` 不足 → 结构化报错
- [ ] L0：`dxy` 上行 + `us10y=4.9` → `allowed_directions == ("SHORT",)`
- [ ] L0：`macro=None` → 双向放行且 `degraded=True`（引擎不阻断，但 `reasoning` 有标注）
- [ ] L0.5：上升趋势序列（HH/HL）→ `trend_direction == "UP"`；震荡序列 → `"RANGE"`
- [ ] 引擎集成：十层全通后 `TradePlan.reasoning` 含 `layer_0_trend` 与 `layer_0_5_state`
- [ ] 架构测试：`engine/layers/trend.py` 与 `market_state.py` 零品种名、零 I/O
- [ ] `git diff --stat` 仅含上述 9 个文件
- [ ] 定向变异：`trend.py`、`market_state.py`、`fred.py` survived = 0

## 6. 回退方案
`macro/state` 为 `None` 时引擎按现有行为放行（本卡已显式定义降级路径），删除两个层文件即回到 4-2 状态。
