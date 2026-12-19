<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-9-binance-metrics-archive.md --write-evidence -->
# 证据 · card-9-9-binance-metrics-archive

- card: docs/task-cards/card-9-9-binance-metrics-archive.md
- card_sha256: ab482ca623acc36fbe2bc532a2142c4817d855af412803cb5c6b847c6231ba50
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | metrics 源单测（解析 / URL / decay_side 三态） | `uv run pytest tests/test_sources_binance_metrics.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | BTC 适配器 decay 三态 + 缺数据回退 | `uv run pytest tests/test_adapters_market_data.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 3 | http 传输端口新方法 | `uv run pytest tests/test_http_transport.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 引擎 / 模型 / 阈值 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 5 | 注册表仍 18 | `uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())==18, a()"` | 0 | pass | e3b0c44298fc1c14 |
| 6 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 7 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 5b8f4656fd0670e8 |
| 8 | 类型检查通过 | `uv run mypy .` | 0 | pass | a970c86fdd84dbb3 |
| 9 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | 8b161b7c7197344b |
| 10 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. metrics 源单测（解析 / URL / decay_side 三态）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. BTC 适配器 decay 三态 + 缺数据回退
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. http 传输端口新方法
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. 引擎 / 模型 / 阈值 / 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 5. 注册表仍 18
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 6. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 7. 格式检查通过
- exit: 0
- sha256: 5b8f4656fd0670e813750a28696ebec1c35f59cb44bb07ac37ff36b6d3eea111
- 364 files already formatted

### 8. 类型检查通过
- exit: 0
- sha256: a970c86fdd84dbb3c49a54c4d91342fe89019de3ef8b63e75371060d61e37f0c
- Success: no issues found in 219 source files

### 9. 分层契约 0 broken
- exit: 0
- sha256: 8b161b7c7197344bc013968c3b3290e845129de5547550c57023367bd35d885d
- ╔══╗─────────▶╔╗ ╔╗      ╔╗◀───┐
- ╚╣╠╝◀─────┐  ╔╝╚╗║║────▶╔╝╚╗   │
- ║║   ╔══╦══╦╩╗╔╝║║  ╔╦═╩╗╔╝╔═╦══╗

### 10. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
