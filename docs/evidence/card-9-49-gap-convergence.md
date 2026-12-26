<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-49-gap-convergence.md --write-evidence -->
# 证据 · card-9-49-gap-convergence

- card: docs/task-cards/card-9-49-gap-convergence.md
- card_sha256: 7b19014850fe3e7fe96c521b24dfdc88e185b47837aa4efe4ef497885cde4889
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 非 JSON 响应收敛成 `DataSourceError` | `uv run pytest tests/test_http_transport.py -q --no-cov -k non_json_body_becomes_data_source_error` | 0 | pass | 9ee9203ef08eee18 |
| 2 | FRED 共享缓存：多客户端同参数只打一次 | `uv run pytest tests/test_sources_fred.py -q --no-cov -k cache_is_shared_across_clients` | 0 | pass | 9ee9203ef08eee18 |
| 3 | FRED 缓存 TTL 到点会重打 | `uv run pytest tests/test_sources_fred.py -q --no-cov -k cache_ttl_expires_and_refetches` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 代理口径喂进 macro/events | `uv run pytest tests/test_watchlist_report.py -q --no-cov -k proxy_decider_feeds_macro_and_events` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 代理口径缺口动态（取到就不记缺） | `uv run pytest tests/test_watchlist_report.py -q --no-cov -k proxy_gaps_are_dynamic` | 0 | pass | 9ee9203ef08eee18 |
| 6 | 引擎 / 闸门 / 阈值 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/services/evidence.py src/structure_sentinel/services/thresholds.py src/structure_sentinel/execution/risk_gate.py pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 7 | 金属报价链零改动 | `git diff --quiet -- src/structure_sentinel/services/adapters/metal.py` | 0 | pass | e3b0c44298fc1c14 |
| 8 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 9 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | c8ad7acc7b222de3 |
| 10 | 类型检查通过 | `uv run mypy .` | 0 | pass | 0802f772f5c63f0d |
| 11 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
| 12 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 非 JSON 响应收敛成 `DataSourceError`
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. FRED 共享缓存：多客户端同参数只打一次
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. FRED 缓存 TTL 到点会重打
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. 代理口径喂进 macro/events
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. 代理口径缺口动态（取到就不记缺）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 6. 引擎 / 闸门 / 阈值 / 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 7. 金属报价链零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 8. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 9. 格式检查通过
- exit: 0
- sha256: c8ad7acc7b222de3bcd2a251dacb7b02a7af2f1cdf7efc9f2d56305708124665
- 548 files already formatted

### 10. 类型检查通过
- exit: 0
- sha256: 0802f772f5c63f0d0452077e8afad6a0eeecc04ec9907068e7fa773beaaf2792
- Success: no issues found in 301 source files

### 11. 分层契约 0 broken
- exit: 0
- sha256: ff9f35f64544cec27f0e2afed4752f9cc9b41a53a7508f1ece822225383f5414
- =============
- Import Linter
- =============

### 12. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
