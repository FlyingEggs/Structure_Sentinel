<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-5-large-position-caliber.md --write-evidence -->
# 证据 · card-9-5-large-position-caliber

- card: docs/task-cards/card-9-5-large-position-caliber.md
- card_sha256: 91de79b7f7d03825a65cfbf607107ee3c05fc308a0cae687e4358ca2a4e80d85
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 默认 L7 计划（= 上限 0.10）自动放行，不再是 `NEED_CONFIRM` | `uv run pytest tests/test_risk_gate.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 原始仓位超上限（0.20 > 0.10）→ `NEED_CONFIRM / LARGE_POSITION` 且 `adjusted_plan` 为上限 | `uv run pytest tests/test_risk_gate.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 3 | 原始仓位恰等于上限 → `APPROVE`（严格大于才算超限） | `uv run pytest tests/test_risk_gate.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 预算咬合但未超上限 → `RISK_CAPPED` + `APPROVE` | `uv run pytest tests/test_risk_gate.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 回测 `NEED_CONFIRM` 按「已确认」口径建仓 | `uv run pytest tests/test_backtest_runner.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 6 | 全局不再存在 `LARGE_POSITION_PCT` 魔数 | `uv run pytest tests/test_risk_gate.py::test_no_fixed_large_position_constant -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 7 | 品种参数文件零改动（判据相对化，不靠改参数） | `git diff --quiet -- data/instruments/btc.json data/instruments/eth.json data/instruments/gold.json data/instruments/nvda.json data/instruments/rebar.json data/instruments/soybean_meal.json` | 0 | pass | e3b0c44298fc1c14 |
| 8 | 全量测试通过（分支覆盖 ≥ 97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |
| 9 | 类型检查通过 | `uv run mypy .` | 0 | pass | 403d3b46572f037d |
| 10 | Lint 通过 | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 11 | 分层契约不破 | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |

## 输出摘要

### 1. 默认 L7 计划（= 上限 0.10）自动放行，不再是 `NEED_CONFIRM`
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 原始仓位超上限（0.20 > 0.10）→ `NEED_CONFIRM / LARGE_POSITION` 且 `adjusted_plan` 为上限
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 原始仓位恰等于上限 → `APPROVE`（严格大于才算超限）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. 预算咬合但未超上限 → `RISK_CAPPED` + `APPROVE`
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. 回测 `NEED_CONFIRM` 按「已确认」口径建仓
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 6. 全局不再存在 `LARGE_POSITION_PCT` 魔数
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 7. 品种参数文件零改动（判据相对化，不靠改参数）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 8. 全量测试通过（分支覆盖 ≥ 97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 9. 类型检查通过
- exit: 0
- sha256: 403d3b46572f037d433ec7d96f365cbeb8bcaeef973cf1776ecc2945acac3b89
- Success: no issues found in 167 source files

### 10. Lint 通过
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 11. 分层契约不破
- exit: 0
- sha256: ff9f35f64544cec27f0e2afed4752f9cc9b41a53a7508f1ece822225383f5414
- =============
- Import Linter
- =============
