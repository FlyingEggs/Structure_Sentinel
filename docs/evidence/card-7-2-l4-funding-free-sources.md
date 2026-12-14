<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-7-2-l4-funding-free-sources.md --write-evidence -->
# 证据 · card-7-2-l4-funding-free-sources

- card: docs/task-cards/card-7-2-l4-funding-free-sources.md
- card_sha256: e8665e90834c65f125d45ca1c1ead3ecc7dafd6eaf21ad088d8f3ce439da97fd
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | `funding_rate` 走 `premiumIndex.lastFundingRate`，字段名与符号口径正确 | `uv run pytest tests/test_sources_binance_futures.py -q --no-cov -k funding` | 0 | pass | 9ee9203ef08eee18 |
| 2 | `cvd` 代理 = `Σ(buyVol − sellVol)`，且注明是代理 | `uv run pytest tests/test_sources_binance_futures.py -q --no-cov -k taker` | 0 | pass | 9ee9203ef08eee18 |
| 3 | `oi_change_pct` 由两个时间点算出；只有 1 个点时返回 None | `uv run pytest tests/test_sources_binance_futures.py -q --no-cov -k open_interest` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 缺字段/非数值 → `DataSourceError` 带字段路径（不填 0） | `uv run pytest tests/test_sources_binance_futures.py -q --no-cov -k rejects` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 缺失 `short_liquidation_share` / `etf_*` 时 `classify_flow` 降级为 `conflict` 并说明缺什么 | `uv run pytest tests/test_funding_flow.py -q --no-cov -k degrade` | 0 | pass | 9ee9203ef08eee18 |
| 6 | 适配器填出 `market.funding` 后 `data_gaps` **不含 `capital`** | `uv run pytest tests/test_adapters_market_data.py -q --no-cov -k capital` | 0 | pass | 9ee9203ef08eee18 |
| 7 | 单源失败不整体失败（funding 挂、OI 在） | `uv run pytest tests/test_adapters_market_data.py -q --no-cov -k partial` | 0 | pass | 9ee9203ef08eee18 |
| 8 | 全量测试 / 类型 / Lint / 契约全绿 | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |
| 9 | volume profile 分桶口径正确（含边界与不足根数时返回空） | `uv run pytest tests/test_sources_volume_profile.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 10 | 代理 zone 带 `source="volume_profile"`、`quality="MEDIUM"` | `uv run pytest tests/test_adapters_market_data.py -q --no-cov -k fuel_source` | 0 | pass | 9ee9203ef08eee18 |
| 11 | `fuel_source` 开关默认 `snapshot`（不改变既有行为） | `uv run pytest tests/test_instrument_params_io.py -q --no-cov -k fuel_source` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. `funding_rate` 走 `premiumIndex.lastFundingRate`，字段名与符号口径正确
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. `cvd` 代理 = `Σ(buyVol − sellVol)`，且注明是代理
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. `oi_change_pct` 由两个时间点算出；只有 1 个点时返回 None
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. 缺字段/非数值 → `DataSourceError` 带字段路径（不填 0）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. 缺失 `short_liquidation_share` / `etf_*` 时 `classify_flow` 降级为 `conflict` 并说明缺什么
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 6. 适配器填出 `market.funding` 后 `data_gaps` **不含 `capital`**
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 7. 单源失败不整体失败（funding 挂、OI 在）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 8. 全量测试 / 类型 / Lint / 契约全绿
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 9. volume profile 分桶口径正确（含边界与不足根数时返回空）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 10. 代理 zone 带 `source="volume_profile"`、`quality="MEDIUM"`
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 11. `fuel_source` 开关默认 `snapshot`（不改变既有行为）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
