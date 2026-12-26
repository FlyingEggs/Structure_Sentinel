# 卡 9-8 · L3.6 数据补全：`deviation_percentile`（bars 自给代理）落地；`decay` 仍 BLOCKED（fapi 全端点本机不可达）

- **状态**：✅ 已完成（2026-12-19）｜`fragility_metrics.deviation_percentile`（bars 自给 z 分位）落地并接入 btc / us_stock（`bars:bbw+bars:deviation`）；`decay` 仍 BLOCKED（fapi 5 端点实测 timeout）；`batch44` **96:1（1 等价）**；全量 2813 passed / 99.62%
- **前置**：7-3 / 7-4（L3.6 与 fragility_metrics）、8-13（us_stock 的 fragility）
- **预估**：0.5d（1 个纯函数 + 两个 adapter 接线 + 测试；**decay 不做**）

## 0. 问题与实测（2026-12-19）

卡 7-3 §4.3 / 7-4 §8.4 留了两个缺口：`deviation_percentile` 与 `decay`。本卡先做**可行性实测**：

| 候选源（Binance 合约数据，结论：**全部不可达**） | 实测 |
|---|---|
| `/futures/data/openInterestHist`（OI 历史 → decay 候选） | `URLError WinError 10060`（超时） |
| `/futures/data/topLongShortPositionRatio`（大户持仓多空比历史 → decay 候选） | 同上 |
| `/fapi/v1/premiumIndexKlines`（基差历史 → deviation 候选） | 同上 |
| `/fapi/v1/fundingRate`（资金费率历史） | 同上 |
| `/futures/data/globalLongShortAccountRatio` | 同上（既有 crowding 的真源同样是 fapi，本机也不可达） |

即：**`decay`（连续 N 日持仓/OI 序列）本机没有可用免费源** → 保持 `NONE`，登记 BLOCKED；
`deviation` 改用**不依赖外部源的 bars 自给代理**：`|close − SMA20| / σ20`（z 绝对值）的滚动分位——与 BBW 同窗口、同 σ、同 `percentile_rank`。

## 1. 目标

1. `services/fragility_metrics.py` 新增 `deviation_percentile(bars, *, period=20)`（纯 stdlib，口径写进 docstring）；
2. `adapters/btc.py`（`CryptoAdapter._fragility`）与 `adapters/us_stock.py`（`_fragility`）填 `deviation_percentile`
   并把来源标签写进 `data_source`（新常量 `FRAGILITY_SOURCE_DEVIATION = "bars:deviation"`）；
3. `decay` 保持 `NONE`（不改契约、不造数据），BLOCKED 证据写进本卡与证据。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/fragility_metrics.py`：新增 `deviation_percentile(bars, *, period=BBW_PERIOD)`；
  口径：滚动 20 根窗口 `z = |close − mean| / pstdev`（σ=0 → `0.0`，不是 NaN）；分位用既有 `percentile_rank`（严格小于）；
  样本不足（`len(bars) < period` 或分位样本 < `MIN_SAMPLES`）→ `None`；收盘价非正 → `SnapshotValidationError("fragility.bars")`
- [ ] `src/structure_sentinel/services/adapters/btc.py`：`FRAGILITY_SOURCE_DEVIATION = "bars:deviation"`；
  `_fragility` 计算并填 `deviation_percentile`；`data_source` 按 `bars:bbw` → `bars:deviation` → `futures:long_short` 顺序拼接
- [ ] `src/structure_sentinel/services/adapters/us_stock.py`：同常量 + `_fragility` 填 `deviation_percentile` 与 `data_source`
- [ ] 测试：`tests/test_fragility_metrics.py`（deviation 口径：全平 → 0、单调偏移 → 100 方向、样本不足 → None、非正价报错）；
  `tests/test_adapters_market_data.py` / `tests/test_adapters_us_stock.py`（断言更新为新分位/来源）
- [ ] 文档：`docs/task-cards/README.md` 9-8 行；本卡 + 证据

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] **不做 `decay`**（无可用源，见 §0 实测）；不动 `DecaySide` 契约
- [ ] 不改 `engine/**`、`models/**`、`services/thresholds.py`（**阈值仍 95 未校准**）
- [ ] 不改 `binance_futures.py`（fapi 端点本机不可达，改了也验不了；crowding 真源同上）
- [ ] 不改 `pyproject.toml` / `uv.lock`

## 4. 裁决 (Constraints)

- **D1｜deviation 定义**：`z = |close − mean(20)| / pstdev(20)` 的滚动分位（0–100）；**越大 = 越偏离均线**；
  σ=0 的窗口记 `0.0`（不是 NaN、不跳过，否则全平序列的分位样本会变短）；
- **D2｜样本不足 = None**：`len(bars) < period` 直接 None；`scores` 长度 < `MIN_SAMPLES` 时 `percentile_rank` 也返回 None；
- **D3｜来源标签**：新常量 `bars:deviation`，与 `bars:bbw` 并列（`+` 连接）；审计能区分代理与真值；
- **D4｜不动阈值**：`fragility_deviation_above=95` 仍为假设值 —— 本卡只把「恒 None 的字段」变成「可计算」，
  校准按 9-6 方法（等有历史分位分布）再说；
- **D5｜decay 保持 BLOCKED**：不伪造 OI/持仓序列；本卡记录 5 个 fapi 端点 timeout 的实测证据。

## 5. 验收标准 (Acceptance Criteria)

- [x] deviation 口径测试 <!-- check: uv run pytest tests/test_fragility_metrics.py -q --no-cov -->
- [x] btc / eth 适配器分位与来源标签 <!-- check: uv run pytest tests/test_adapters_market_data.py -q --no-cov -->
- [x] us_stock 适配器分位与来源标签 <!-- check: uv run pytest tests/test_adapters_us_stock.py -q --no-cov -->
- [x] 引擎 / 模型 / 阈值 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock -->
- [x] 注册表只增不减（≥18；9-36/9-50 扩池后 91） <!-- check: uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())>=18, a()" -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异：`batch21` 复跑（含 `fragility_metrics.py`）→ survived = 0 或逐条等价

## 6. 回退方案

删 `fragility_metrics.deviation_percentile` 与两个 adapter 的 deviation 接线；`data_source` 退回 `bars:bbw` / `futures:long_short`；
删新卡与证据。回退后 `deviation_percentile` 又回到恒 `None`（与 7-4 交付状态一致）。

## 7. 修订记录与验收数据（实现期）

### 7.1 改动清单

- `src/structure_sentinel/services/fragility_metrics.py`：新增 `deviation_percentile(bars, *, period=BBW_PERIOD)`——
  `|close − mean| / pstdev` 的滚动分位（σ=0 → 0.0；`period < 1` 或 `len(bars) < period` → `None`；
  分位样本 < `MIN_SAMPLES` → `None`；收盘价 ≤ 0 → `SnapshotValidationError("fragility.bars")`）；
- `src/structure_sentinel/services/adapters/btc.py`：新增 `FRAGILITY_SOURCE_DEVIATION = "bars:deviation"`；
  `_fragility` 计算并填 `deviation_percentile`，`data_source` 顺序 `bars:bbw` → `bars:deviation` → `futures:long_short`；
- `src/structure_sentinel/services/adapters/us_stock.py`：同常量 + `_fragility` 填 `deviation_percentile` 与 `data_source`；
- `tests/test_fragility_metrics.py`：+11 条（全平 → 0、拉高 → 100、回落 → 0、样本不足 → None、自定义 period、
  非正价报错、**手算混合序列 88.888…**、亚 1 美元价合法、period=0 → None、period=1 合法）；
- `tests/test_adapters_market_data.py`：2 处断言更新（`deviation_percentile=95.0`、`data_source="bars:bbw+bars:deviation[+futures:long_short]"`）；
- `tests/test_adapters_us_stock.py`：断言更新（`deviation_percentile=60.0`、`data_source="bars:bbw+bars:deviation"`）；
- `scripts/mutmut_scope.py`：新增 `batch44`（仅 `fragility_metrics.py` + `test_fragility_metrics.py`）。

### 7.2 裁决执行

- **D1**：`deviation_percentile` 定义见 docstring（与 BBW 同窗口/同 σ）；σ=0 记 0.0（`test_deviation_percentile_flat_series_is_zero`）；
- **D2**：样本不足 → `None`（`..._needs_enough_windows`；`period=0` → None；`period=1` 合法 = 0）；
- **D3**：来源标签 `bars:deviation`（btc/us_stock 断言已更新）；
- **D4**：`git diff --quiet -- …thresholds.py engine/ models/` 通过（阈值仍 95 未校准）；
- **D5**：`decay` 未填（保持 `NONE`）；**实测**：`fapi.binance.com` 的 5 个候选端点（openInterestHist /
  topLongShortPositionRatio / premiumIndexKlines / fundingRate / globalLongShortAccountRatio）全部
  `URLError WinError 10060` 超时 → 无可用源，不伪造。

### 7.3 变异 `batch44`（`fragility_metrics.py`，96 变异体）

- 首轮：**96 变异体 / 87 killed / survived = 9**（全部是新函数 `deviation_percentile` 的缺口）：
  `close <= 0.0 → <= 1.0`、`period < 1 or len < period → and`、`period < 1 → <= 1`、`period < 1 → < 2`、
  窗口上/下界 ±1、`/ σ → * σ`、`close − mean → close + mean`、`len < period → <=`；
- 补 5 条用例（手算混合序列 88.888…、亚 1 美元价、`period=0`、`period=1`、）后复跑：
  **96 变异体 / 95 killed / survived = 1**：`x_deviation_percentile__mutmut_13`（`len(closes) <= period`）——
  **等价**：`len == period` 时 `scores` 只有 1 个元素，`percentile_rank`（`MIN_SAMPLES=10`）同样返回 `None`，
  与提前返回 `None` 无差别；
- 说明：整批 `batch21`（含 `binance_futures.py` / `adapters/btc.py`）本机复跑 **30 分钟未结束被中止**
  （btc.py 变异体多）；`binance_futures.py` 本卡未改；`btc.py` 只加了常量 + deviation 字段 + data_source 拼接，
  由 `test_adapters_market_data` 断言覆盖，但**未做 btc.py 的整批变异复跑**（如实记录）。

### 7.4 验证数据

- `tests/test_fragility_metrics.py`：**24 passed**；
- 受影响子集（fragility_metrics + adapters_market_data + adapters_us_stock）：通过（全量见下）；
- 全量 `uv run pytest -q`：**2813 passed / 分支覆盖 99.62%**（阈值 97%）；
- `ruff check .` / `ruff format --check .` / `mypy .` / `lint-imports`（11 kept, 0 broken）全绿；
- `card_check --card docs/task-cards/card-9-8-fragility-deviation-bars.md --strict --write-evidence`：**10/10 PASS**。
