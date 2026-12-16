# 卡 7-4 · L3.6 阶段 B：适配器填分位（compression + crowding 代理）

- **状态**：✅ 已完成（2026-12-15）｜变异 `batch21`：见 §8.3
- **前置**：7-3（L3.6 层与契约）、7-1（bars）、7-2（Binance 合约源）、9-1（乘数口径）
- **方案依据**：卡 7-3 §4.3（数据可得性表）
- **一句话**：让 L3.6 在 live 加密路径上**真的能出状态**——compression 从 bars 算 BBW 分位、
  crowding 从多空比历史算分位；其余字段/品种**如实留 None**，并把 `fragility` 接进
  `--plan` 的「缺数据」与 live 装配链路。

## 1. 目标 (Objective)

- `EngineInput.fragility` 在 BTC/ETH 的 live 路径由适配器填充（至少 compression）；
- `services/decision.build_engine_input` 的 live 分支不得把 `fragility` 丢掉；
- `data_gaps` 能看见 `fragility（L3.6 未生效）`，不伪装成"已核验稳定"。

## 2. 修改范围 (In-Scope)

- 新增 `src/structure_sentinel/services/fragility_metrics.py`（纯 stdlib）：
  `bollinger_bandwidth`、`percentile_rank`、`compression_percentile`
- 修改 `src/structure_sentinel/services/sources/binance_futures.py`：
  `LONG_SHORT_WINDOW`、`BinanceFuturesClient.long_short_history(symbol, limit=...)`、`long_short_values(payload)`
- 修改 `src/structure_sentinel/services/adapters/btc.py`（`CryptoAdapter`）：
  `_fragility(bars)`（compression + crowding；都拿不到 → `None`）、`fetch_engine_input` 传 `fragility=`
- 修改 `src/structure_sentinel/services/decision.py`：live 路径透传 `live.fragility`；
  `_GAP_FIELDS`/`_GAP_LAYERS` 增 `fragility` → `L3.6`
- 新增 `tests/test_fragility_metrics.py`；扩充 `tests/test_sources_binance_futures.py`、
  `tests/test_adapters_market_data.py`、`tests/test_decision.py`、`tests/conftest.py`（离线 fake）
- 修改 `scripts/mutmut_scope.py`：新增 `batch21`

## 3. 非任务范围 (Out-of-Scope) —— 绝对不要碰

- [ ] **不改 L3.6 判定逻辑与阈值默认值**（不做阈值回测校准，原因见 §5）
- [ ] 不做 `deviation_percentile` / `decay`（缺数据，见 §5）
- [ ] 不改美股 / 金属 / 商品适配器（它们没有 bars 或多空比历史）
- [ ] 不改 `models/market.py`、`models/contracts.py` 的 fragility 契约
- [ ] 不改 `engine/`、`execution/`

## 4. 口径（写进代码 docstring）

- **BBW**：`(upper − lower) / mid = 4·σ / mean`（`period=20`、`k=2`、σ = 总体标准差）
- **分位**：`100 × #{v < latest} / (n − 1)`（**严格小于**：全平序列 → 0 = 最压缩、严格递增 → 100）
- **最少样本** `MIN_SAMPLES = 10`（BBW 序列长度）；不足 → `None`（禁止用 0/50 冒充）
- 收盘价非正 → `SnapshotValidationError("fragility.bars", ...)`
- **crowding 代理**：`globalLongShortAccountRatio` 最近 24 个 1h 点的 `longShortRatio` 分位；
  `data_source` 里写清用了哪些源（`bars:bbw` / `futures:long_short`）

## 5. 阈值校准现状（**未做**：仓库内没有多年历史数据）

| 项 | 默认值 | 状态 | 所需数据 / 做法 |
|---|---|---|---|
| `fragility_compression_below` | 15.0 | 假设值、未校准 | 多年 1h/日线 bars → `fragility_metrics.compression_percentile` 的分布，按 p10–p20 取 |
| `fragility_crowding_above` | 90.0 | 假设值、未校准 | 多空比 / 资金费率 / OI 历史序列分位（p90+） |
| `fragility_deviation_above` | 95.0 | 假设值、**无数据** | crypto 无真清算热图；商品只有单点 basis/term；需历史序列 |
| `fragility_decay_multiplier` | 1.0 | 只留标签 | 需连续 N 日席位/CFTC 净持仓序列（现只有单点标量） |
| `min_position_multiplier` | 0.25 | 结构下限 | 不靠数据，防空叠乘 |

校准流程（等有 `--data` 多年 CSV 时）：
1) `uv run python scripts/run_backtest.py --data <csv> --json` 先看引擎行为；
2) 用 `fragility_metrics` 在历史上滚动算分位分布（同一函数、同一口径）；
3) 按目标触发频率（如压缩 ~15%、拥挤 ~10%）取阈值，再用卡 4-12 的审计 + 回测指标
   （Sharpe / maxDD / 换手）确认乘数方向；**在此之前默认值一律视为未校准假设**。

## 6. 验收标准 (Acceptance Criteria)

- [x] BBW / 分位 / compression 的边界与退化（样本不足、全平、非正价）都有断言 <!-- check: uv run pytest tests/test_fragility_metrics.py -q --no-cov -->
- [x] BTC 适配器：有 bars → 填 `compression_percentile`；多空比历史可用 → 填 `crowding_percentile` <!-- check: uv run pytest tests/test_adapters_market_data.py -q --no-cov -k fragility -->
- [x] 两个源都不可用 → `EngineInput.fragility is None`（不编造分位） <!-- check: uv run pytest tests/test_adapters_market_data.py -q --no-cov -k fragility -->
- [x] `data_gaps` 含 `fragility`，`gap_layers` 映射到 `L3.6` <!-- check: uv run pytest tests/test_decision.py -q --no-cov -->
- [x] live 装配不丢 `fragility`（`build_engine_input` 透传） <!-- check: uv run pytest tests/test_decision.py -q --no-cov -->
- [x] 全量 pytest 通过 <!-- check: uv run pytest -q -->

## 7. 回退方案

适配器返回 `fragility=None` 即回到卡 7-3 阶段 A 的行为（`SKIPPED|NO_INPUT`）；无需回滚其它层。

## 8. 修订记录与验收数据（实现期）

### 8.1 与计划一致 / 小幅调整

| # | 决策 | 原因 |
|---|---|---|
| 1 | 分位用「严格小于」口径（`100 × #{v<latest}/(n−1)`） | 用 `<=` 会把**全平序列**算成 100（最扩张）——方向正好相反；对 compression 必须让"最平"= 低分位 |
| 2 | `bollinger_bandwidth` 对非正收盘价抛 `SnapshotValidationError("fragility.bars", …)` | 与 `market_state._atr_pct` 的既有口径一致，脏数据不静默 |
| 3 | `crowding_percentile` 用**多空比历史**（`/futures/data/globalLongShortAccountRatio`，24 期） | 复用卡 7-2 已接的免 key 端点（只改 limit）；是**代理**，`data_source` 写明 `futures:long_short` |
| 4 | 测试替身 `_Binance.fetch_klines` 从 `object()` 改为真实 `PriceBar` | 旧替身只数条数；BBW 需要 `close`，用假对象等于测不到真行为 |
| 5 | 适配器 `_fragility` 里 crowding 取数失败只告警不留判 | 与 `_funding` 的"单源失败只影响自身"一致；`compression` 仍照常给出 |

### 8.2 验收数据

- `uv run pytest -q` → **1853 passed**（分支覆盖 **99.52%**，阈值 97%）
- `uv run ruff check .` → `All checks passed!`；`uv run ruff format --check .` → 通过
- `uv run mypy .` → `Success: no issues found in 167 source files`
- `uv run lint-imports` → `Contracts: 11 kept, 0 broken`
- `coverage_guard --min 90` → exit 0；`diff_coverage --base origin/main` → exit 0
- 定向变异 `batch21` → **679 个 / survived = 0**（§8.3）
- 证据：`docs/evidence/card-7-4-fragility-inputs.md`

### 8.3 变异结果（`batch21`）

`uv run python scripts/mutmut_scope.py --run batch21`（`fragility_metrics.py` +
`binance_futures.py` + `adapters/btc.py`）→ **679 个变异体 / survived = 0**（2.44 mutations/second；
`no tests` / `suspicious` / `timeout` 均 0）。

| 轮次 | 变异体 | survived | 处理 |
|---|---|---|---|
| 1 | 681 | 5 | ① `period < 1 or len < period` → `and`：补 `period=0` 用例；② `compression_percentile` 漏传 `period`：补自定义 `period` 用例；③ 漏传 `multiplier`：**改实现**——分位对宽度尺度不变，`compression_percentile` 直接删掉 `multiplier` 参数（否则是不可观测的等价体）；④/⑤ `long_short_values` 里 `_sequence`/`_mapping` 的路径参数被置 `None`：补 3 条逐字错误信息用例 |
| 2 | 679 | **0** | — |

### 8.4 已知缺口（下一步）

- `deviation_percentile`：加密无真清算热图；商品只有单点 basis/term → 需历史序列
- `decay`：席位/CFTC 只有单点标量 → 需连续 N 日序列
- **阈值仍为未校准假设值**（§5）：等有多年历史数据后再按 §5 流程校准
