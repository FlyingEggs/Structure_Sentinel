<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-48-metal-cftc-etf-sources.md --write-evidence -->
# 证据 · card-9-48-metal-cftc-etf-sources

- card: docs/task-cards/card-9-48-metal-cftc-etf-sources.md
- card_sha256: 91ebe279901ec322f34da8def15c0f55e2bbf26bb6c2507aaadfcfd1136afe95
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | gold/xag/crude_oil 真网一行不再 ERROR | `uv run pytest tests/test_adapters_metal.py -q --no-cov -k "binance_spot or xag_quote or crude_oil_is_registered"` | 0 | pass | 9ee9203ef08eee18 |
| 2 | CFTC 周度口径（`net_long_change` = 本周 − 上周） | `uv run pytest tests/test_sources_cftc.py -q --no-cov -k parsed_section` | 0 | pass | 9ee9203ef08eee18 |
| 3 | 取不到就报错、不降级成 None | `uv run pytest tests/test_sources_cftc.py tests/test_sources_etf_flow.py -q --no-cov -k "missing"` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 引擎 / 阈值 / 闸门 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/services/evidence.py src/structure_sentinel/services/thresholds.py src/structure_sentinel/execution/risk_gate.py pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 5 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 6 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | b750c9776117e3b9 |
| 7 | 类型检查通过 | `uv run mypy .` | 0 | pass | c62235a5fec62fe0 |
| 8 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
| 9 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. gold/xag/crude_oil 真网一行不再 ERROR
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. CFTC 周度口径（`net_long_change` = 本周 − 上周）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 取不到就报错、不降级成 None
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. 引擎 / 阈值 / 闸门 / 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 5. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 6. 格式检查通过
- exit: 0
- sha256: b750c9776117e3b93c91623618815569917e05137ccda890d795b3e64b170e31
- 581 files already formatted

### 7. 类型检查通过
- exit: 0
- sha256: c62235a5fec62fe07cefa899a2e6a0948d0dc584fc88aebb6f4afbcc1034ec59
- Success: no issues found in 318 source files

### 8. 分层契约 0 broken
- exit: 0
- sha256: ff9f35f64544cec27f0e2afed4752f9cc9b41a53a7508f1ece822225383f5414
- =============
- Import Linter
- =============

### 9. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
