# 卡 4-8 · L0 大趋势 + L0.5 市场状态（半自动/全自动）

- **状态**：✅ 已完成（2026-10-12；十层闭环）——**变异复跑挂卡 5 批 7**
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

## 7. 修订记录与验收数据（实现期）

| # | 偏差/决策 | 原因 |
|---|---|---|
| 1 | `MacroState` 追加 `dxy_change_pct: float | None = None` | 契约里只有 DXY **点位**，无法判断"上行"；用变化率表达，缺数据仍为 `None`（不填 0） |
| 2 | `PriceBar` 追加 `high/low: float | None = None` | ADX/ATR 必须有高低价；带默认值保证 L6 既有用例零改动。缺 high/low → 结构化报错，绝不猜 |
| 3 | `trend` 取值用 `TrendState`（`UP/DOWN/RANGE`），不是 "BULLISH/BEARISH" | 与 `MacroState.weekly_trend` 同域，避免同一概念两套字面量（方案表里的 BULLISH 只是示意） |
| 4 | 流水线对 L0.5 **降级而非抛错**（`len(bars) < 2*period` → reasoning `SKIPPED`） | 层函数本身严格报错（卡要求）；但流水线若抛错，短序列回测/纸交易会直接崩，且与 L6 既有用例冲突。降级留痕 + 层内严格 = 两者都满足 |
| 5 | `run_pipeline` 抽出 `_precheck`，并把方向许可判定并入 `_resolve_direction` | 新增两道早退后触发 ruff `PLR0911`（8 > 6）；收敛后 return 数回到 5 |
| 6 | 新增 `classify_regime(adx, thresholds)`，未给 `MarketState` 加 `regime` 字段 | 市况依赖阈值，属于"判定"而非"输入形状"，放契约里会让适配器被迫填阈值结论 |
| 7 | ADX 最小样本 = `2*period`（推导：TR 有 n-1 个 → DX 个数 = n-1-period+1 ≥ period） | 保证"前 period 个 DX"一定齐；测试用 2*period-1 与 period 两根不足样本各验一次 |

**手算对照（`tests/test_engine_market_state.py` 头部注释即推导过程）**：
period=2 / 5 根样本 → `ADX = (0+50)/2 = 25.0`（±1e-6）、`ATR% = 2.25/11*100 = 20.4545…%`（±1e-6）。

**验收数据**：`uv run pytest` → **581 passed / 覆盖率 98.28%**；`ruff check` 0；`ruff format --check` 通过；
`mypy` 86 文件 0 issue；`lint-imports` 6 条契约 KEPT。
**十层闭环**：`TradePlan.reasoning` 现含 `layer_0_trend` / `layer_0_5_state`，
且 L0 可真正拦截（`L0_TREND_BLOCKS` / `L0_DIRECTION_NOT_ALLOWED`）。

## 8. 变异状态（部分完成，复跑挂卡 5）

用「临时收窄 `source_paths` 到本卡 3 个模块 + `also_copy` 补 `src/` + 测试选择收窄到 3 个测试文件」的方式，
成功生成并跑了本卡变异体：**435 个**。跑出的 15 个幸存者已逐条修好：

| 位置 | 幸存者 | 根因 | 补的用例 |
|---|---|---|---|
| `_dx` | 1,2,3,13,14 | 退化输入（TR=0 / TR≤1 / DI 总和≤1 / 总和=0）没有直测 | `test_dx_edge_cases`（5 组手算值） |
| `_volatility_percentile` | 6,7 | `min(14, n-1)` 的窗口长度在短序列上没被钉住 | `test_percentile_short_series…`（n=10）、`test_percentile_n15…` |
| `_volatility_percentile` | 17,23,24,25,26,29,30,32 | 分位在「中间值」时不可区分（历史窗口/计数/边界） | `test_percentile_n17_mid_range_is_exact`（历史 = 16/14, 20/14, 24/14，结果 200/3） |

**复跑未完成的原因（环境限制，非代码问题）**：本机 mutmut 每个变异体要起一次 py/pytest 进程，
实测 ~80s/个（Windows Defender 扫描 sandbox），435 个 ≈ 1 小时；且 `mutmut run <名称>` 的名称过滤在 GBK 控制台下
会打乱 mutmut 的特殊分隔符（`AssertionError: Filtered for specific mutants, but nothing matches`）。
上述「收窄配方」已写入卡 5 批 6，由卡 5 在 CI（Linux）上一次性复跑确认，**本卡不声称 435 已全绿**。


