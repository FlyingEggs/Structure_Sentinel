# 卡 9-9 · `data.binance.vision` futures metrics 归档接入 → `decay` 真源（卡 9-8 的 BLOCKED 解除）

- **状态**：✅ 已完成（2026-12-19）｜新增 `binance_metrics.py`（`data.binance.vision` futures metrics zip → `MetricsPoint`）+ `decay_side`；`btc` 适配器 `_fragility` 填 `decay`（近 3 日 top-trader 多空比）；`batch45` 100 变异体 survived=1（`decode("UTF-8")` 等价）；全量 2833 passed / 99.60%
- **前置**：7-3 / 7-4 / 9-8（L3.6 与 fragility_metrics）
- **预估**：0.5–1d

## 0. 问题（2026-12-19 调研结论）

卡 9-8 实测 `fapi.binance.com` 5 个 `/futures/data/*` 端点全部 `URLError 10060` 超时 → `decay` 无源。
本轮 GitHub/官方渠道调研找到**同字段的官方公开归档**（本机可达，免 key）：

```
https://data.binance.vision/data/futures/um/daily/metrics/{SYMBOL}/{SYMBOL}-metrics-{YYYY-MM-DD}.zip
```

zip 内单个 CSV，8 列：

```
create_time,symbol,sum_open_interest,sum_open_interest_value,
count_toptrader_long_short_ratio,sum_toptrader_long_short_ratio,
count_long_short_ratio,sum_taker_long_short_vol_ratio
```

实测：2024-01-02 / 2024-06-03 / 2025-01-02 / 2025-06-02 / 2025-12-01 / 2026-01-02 / 2026-06-01 / 2026-12-17
均 **200**（月度 zip 404 → 只有 daily）。

## 1. 目标

1. 新增 `services/sources/binance_metrics.py`：按日拉 zip → 解析 → `MetricsPoint`；
   `decay_side(ratios)` 把「近 N 日 top-trader 多空比」判成 `LONG/SHORT/NONE`；
2. `http.py` 增 `HttpBytesTransport` 端口 + `HttpxTransport.get_bytes`（zip 是二进制；沿用 8-16 的拆端口先例）；
3. `adapters/btc.py`（`CryptoAdapter`）的 `_fragility` 填 `decay`（取最近 3 个自然日；缺任一天 → `NONE`）；
   `data_source` 不改（`decay` 不是分位，标签只列分位来源）。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/sources/http.py`：`HttpBytesTransport`（`get_bytes`）+ `HttpxTransport.get_bytes`
- [ ] `src/structure_sentinel/services/sources/binance_metrics.py`（新）：
  `BASE_URL` / `PATH_TEMPLATE` / `REQUEST_HEADERS` / `DECAY_DAYS = 3`；`MetricsPoint`；
  `parse_metrics_zip(raw) -> tuple[MetricsPoint, ...]`（坏 zip / 缺列 / 坏数字 → `DataSourceError`，带行号）；
  `BinanceMetricsClient(transport).fetch_day(symbol, day)`；`decay_side(ratios, *, days=3) -> DecaySide`
- [ ] `src/structure_sentinel/services/adapters/btc.py`：`_metrics_client()` 工厂；`_decay()`；`_fragility` 传 `decay=`
- [ ] 测试：新增 `tests/test_sources_binance_metrics.py`；扩充 `tests/test_adapters_market_data.py`（decay 三态 + 缺数据回退）
- [ ] `scripts/mutmut_scope.py`：新增 `batch45`（`binance_metrics.py` + 新测试）
- [ ] 文档：`docs/task-cards/README.md` 9-9 行；本卡 + 证据

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] 不改 `crowding` 的取数（仍用 `binance_futures.long_short_history`，本卡不动）
- [ ] 不改 `engine/**`、`models/**`、`services/thresholds.py`
- [ ] 不做 `binance_metrics` 的落盘缓存（每次现拉；样本小）
- [ ] 不改 `us_stock` adapter；不改 `pyproject.toml` / `uv.lock`

## 4. 裁决 (Constraints)

- **D1｜口径**：`decay` = 最近 `DECAY_DAYS=3` 个自然日（UTC，**今天-3 → 今天-1** 时间序）每天**最后一个**
  `sum_toptrader_long_short_ratio`：严格递减 → `"LONG"`（多头持仓在衰减）；严格递增 → `"SHORT"`（空头持仓在衰减）；
  其它（持平/非单调）→ `"NONE"`；
- **D2｜缺数据不猜**：任一天拉取失败（网络/404/坏 zip）→ `"NONE"` + `logging.warning`（不拿两天硬拼）；
- **D3｜端口拆分**：新增 `HttpBytesTransport` 而不改 `HttpTransport`（沿用 8-5/8-16 的拆端口先例，存量替身不受影响）；
- **D4｜解析严格**：zip 不合法 / 无 CSV / 多 CSV / 缺列 / 空数据 / 坏数字 → `DataSourceError`（带行号），不静默跳过；
- **D5｜零阈值改动**：`decay` 的乘数 `fragility_decay_multiplier` 仍 1.0（只留标签）；阈值校准另卡。

## 5. 验收标准 (Acceptance Criteria)

- [x] metrics 源单测（解析 / URL / decay_side 三态） <!-- check: uv run pytest tests/test_sources_binance_metrics.py -q --no-cov -->
- [x] BTC 适配器 decay 三态 + 缺数据回退 <!-- check: uv run pytest tests/test_adapters_market_data.py -q --no-cov -->
- [x] http 传输端口新方法 <!-- check: uv run pytest tests/test_http_transport.py -q --no-cov -->
- [x] 引擎 / 模型 / 阈值 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock -->
- [x] 注册表只增不减（≥18；9-36/9-50 扩池后 91） <!-- check: uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())>=18, a()" -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异 `batch45`：survived = 0 或逐条记录等价

## 6. 回退方案

删 `binance_metrics.py` 与它的测试；`http.py` 去掉 `HttpBytesTransport` / `get_bytes`；`btc.py` 去掉 `_metrics_client` / `_decay`，
`_fragility` 不传 `decay`（回到恒 `NONE`）；`mutmut_scope.py` 去掉 `batch45`。

## 7. 修订记录与验收数据（实现期）

### 7.1 改动清单

- `src/structure_sentinel/services/sources/http.py`：新增 `HttpBytesTransport`（`get_bytes`）Protocol + `HttpxTransport.get_bytes`
  （返回 `.content`，错误同样收敛成 `DataSourceError`）；
- `src/structure_sentinel/services/sources/binance_metrics.py`（新）：`BASE_URL` / `PATH_TEMPLATE` / `REQUEST_HEADERS` / `DECAY_DAYS = 3`；
  `MetricsPoint`（5 列）；`parse_metrics_zip(raw)`（坏 zip / CSV 数≠1 / 无数据行 / 缺列（按 `_REQUIRED` 顺序列出）/ 坏数字（带行号）
  → `DataSourceError`）；`decay_side(ratios, *, days=3)`（`itertools.pairwise` 判严格单调）；
  `BinanceMetricsClient(transport).fetch_day(symbol, day)`；
- `src/structure_sentinel/services/adapters/btc.py`：新增 `_metrics_client()` 工厂 + `_decay()`（今天-3 → 今天-1 三个 UTC 自然日，
  每天取最后一点的 `sum_toptrader_long_short_ratio`；任一天失败/空 → `NONE` + warning）；`_fragility` 传 `decay=self._decay()`；
- 测试：新增 `tests/test_sources_binance_metrics.py`（15 条）；`tests/test_adapters_market_data.py` +5
  （LONG / SHORT / 非单调 NONE / 归档失败 NONE / 某日空 NONE）；`tests/conftest.py`：`_OfflineMetrics` + `offline_market_data`
  打桩 `_metrics_client`（卡 7-1 先例，测试不触 `data.binance.vision`）；
- `scripts/mutmut_scope.py`：新增 `batch45`（`binance_metrics.py` + 2 个测试文件）。

### 7.2 裁决执行

- **D1｜decay 口径**：`["2026-12-07","2026-12-08","2026-12-09"]` 时间序断言（NOW=2026-12-10）；
  `decay_side` 参数化 6 组（含「取最后 3 个」用例）；
- **D2｜缺数据不猜**：归档不可达 / 某日空 → `decay == "NONE"`（2 条 adapter 用例）；
- **D3｜拆端口**：`HttpBytesTransport` 独立；既有 `test_http_transport.py` 18 passed；
- **D4｜解析严格**：7 条解析错误用例（坏 zip / 无 CSV / 双 CSV / 缺两列（精确文案）/ 空表 / 坏数字带「第 2 行」）；
- **D5｜阈值未动**：`git diff --quiet -- …thresholds.py engine/ models/` 通过；`fragility_decay_multiplier` 仍 1.0。

### 7.3 变异 `batch45`（`binance_metrics.py`，100 变异体）

- 首轮：**100 / 98 killed / survived = 2**：
  - `parse_metrics_zip__mutmut_17`：`decode("utf-8")` → `decode("UTF-8")` —— **等价**（codec 名大小写不敏感）；
  - `parse_metrics_zip__mutmut_29`：`", ".join(missing)` → `"XX, XX".join(missing)` —— 缺口（原用例只删 1 列、只断言列名在文案里）；
- 补测：缺列用例改为删 **两列** 并断言精确文案 `缺列：sum_toptrader_long_short_ratio, sum_taker_long_short_vol_ratio`；
- 复跑：**100 / 99 killed / survived = 1**（只剩 `decode("UTF-8")` 等价）。

### 7.4 验证数据

- `tests/test_sources_binance_metrics.py` 15 passed；`tests/test_adapters_market_data.py` / `test_http_transport.py` 通过；
- 全量 `uv run pytest -q`：**2833 passed / 分支覆盖 99.60%**（阈值 97%）；`coverage_guard` 100 文件 ≥90%；
- `ruff check .` / `ruff format --check .` / `mypy .`（219 files）/ `lint-imports`（11 kept, 0 broken）全绿；
- 实测（2026-12-19）：`data.binance.vision` 每日 metrics zip **200**（2024-01-02 / 2024-06-03 / 2025-01-02 / 2025-06-02 /
  2025-12-01 / 2026-01-02 / 2026-06-01 / 2026-12-17）；月度 zip 404（只有 daily）；
- `card_check --card docs/task-cards/card-9-9-binance-metrics-archive.md --strict --write-evidence`：**10/10 PASS**。
