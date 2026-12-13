<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-7-1-data-feeds.md --write-evidence -->
# 证据 · card-7-1-data-feeds

- card: docs/task-cards/card-7-1-data-feeds.md
- card_sha256: d65aadd2576a3d240033031deb2e135ab4336e4ff99c9ce72aa7672f38eb1dbd
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | `map_bars` 把 fixture 转成升序 `PriceBar`，字段缺失报结构化错误 | `uv run pytest tests/test_sources_binance.py -q --no-cov -k map_bars` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 空数组 / 行长度不足 / 非数值 → `DataSourceError`（不填 0） | `uv run pytest tests/test_sources_binance.py -q --no-cov -k rejects_bad_rows` | 0 | pass | 9ee9203ef08eee18 |
| 3 | 适配器 `fetch_engine_input()` 的 `bars` 非空且条数 = `max(bars_required, 2*确认根数)` | `uv run pytest tests/test_adapters_market_data.py -q --no-cov -k bars` | 0 | pass | 9ee9203ef08eee18 |
| 4 | FRED 三序列 → `macro` 三个字段 + `dxy_change_pct` 由两点算出 | `uv run pytest tests/test_adapters_market_data.py -q --no-cov -k macro` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 单序列缺失 → 该字段 `None` 且不抛错 | `uv run pytest tests/test_adapters_market_data.py -q --no-cov -k macro_partial` | 0 | pass | 9ee9203ef08eee18 |
| 6 | 日历：fake 返回 3 条 release_dates → 生成对应 `EventWindow`（时刻按默认表补齐） | `uv run pytest tests/test_sources_calendar.py -q --no-cov -k release_dates` | 0 | pass | 9ee9203ef08eee18 |
| 7 | OPEX：每月第 3 个周五，算法生成（闰年/跨年正确） | `uv run pytest tests/test_sources_calendar.py -q --no-cov -k opex` | 0 | pass | 9ee9203ef08eee18 |
| 8 | 日历接口失败 → `events=()` 且 `data_gaps` 含 `events`，**不抛错** | `uv run pytest tests/test_adapters_market_data.py -q --no-cov -k events_failure` | 0 | pass | 9ee9203ef08eee18 |
| 9 | `data_gaps` 在 BTC 全量注入下 **不含 bars/macro/events** | `uv run pytest tests/test_decision.py -q --no-cov -k gaps_after` | 0 | pass | 9ee9203ef08eee18 |
| 10 | `NO_TRADE` 原因能追到缺数据层（`macro(L0 未生效)` 等） | `uv run pytest tests/test_decision.py -q --no-cov -k gap_layers` | 0 | pass | 9ee9203ef08eee18 |
| 11 | 测试期间**任何真实网络请求都会失败**（防止漏注入） | `uv run pytest tests/test_sources_binance.py tests/test_adapters_market_data.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 12 | 引擎零改动 | `git diff --quiet -- src/structure_sentinel/engine/` | 0 | pass | e3b0c44298fc1c14 |
| 13 | 全量测试通过 | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |
| 14 | 类型检查通过 | `uv run mypy .` | 0 | pass | 48800c98e4825b38 |
| 15 | 分层契约不破 | `uv run lint-imports` | 0 | pass | 8b161b7c7197344b |
| 16 | 未新增依赖 | `git diff --quiet -- pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |

## 输出摘要

### 1. `map_bars` 把 fixture 转成升序 `PriceBar`，字段缺失报结构化错误
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 空数组 / 行长度不足 / 非数值 → `DataSourceError`（不填 0）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 适配器 `fetch_engine_input()` 的 `bars` 非空且条数 = `max(bars_required, 2*确认根数)`
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. FRED 三序列 → `macro` 三个字段 + `dxy_change_pct` 由两点算出
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. 单序列缺失 → 该字段 `None` 且不抛错
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 6. 日历：fake 返回 3 条 release_dates → 生成对应 `EventWindow`（时刻按默认表补齐）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 7. OPEX：每月第 3 个周五，算法生成（闰年/跨年正确）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 8. 日历接口失败 → `events=()` 且 `data_gaps` 含 `events`，**不抛错**
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 9. `data_gaps` 在 BTC 全量注入下 **不含 bars/macro/events**
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 10. `NO_TRADE` 原因能追到缺数据层（`macro(L0 未生效)` 等）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 11. 测试期间**任何真实网络请求都会失败**（防止漏注入）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 12. 引擎零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 13. 全量测试通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 14. 类型检查通过
- exit: 0
- sha256: 48800c98e4825b38a87d371c571f4d3737704a306234ce501496da2975f0b5b8
- Success: no issues found in 150 source files

### 15. 分层契约不破
- exit: 0
- sha256: 8b161b7c7197344bc013968c3b3290e845129de5547550c57023367bd35d885d
- ╔══╗─────────▶╔╗ ╔╗      ╔╗◀───┐
- ╚╣╠╝◀─────┐  ╔╝╚╗║║────▶╔╝╚╗   │
- ║║   ╔══╦══╦╩╗╔╝║║  ╔╦═╩╗╔╝╔═╦══╗

### 16. 未新增依赖
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
