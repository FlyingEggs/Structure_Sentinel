<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-4-11-combined-risk.md --write-evidence -->
# 证据 · card-4-11-combined-risk

- card: docs/task-cards/card-4-11-combined-risk.md
- card_sha256: 240658bf5ced7d51e7e3f24d096fb0cccefe9b2e972609eb574228320ff8a990
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 组合层测试通过 | `uv run pytest tests/test_engine_portfolio.py tests/test_engine_portfolio_internals.py -q --no-cov` | 0 | pass | 4482557eb570b70a |
| 2 | 单品种回归（pipeline 行为不变） | `uv run pytest tests/test_engine_pipeline.py -q --no-cov` | 0 | pass | 4482557eb570b70a |
| 3 | 全量测试通过（覆盖率 ≥ 96%） | `uv run pytest -q` | 0 | pass | 4482557eb570b70a |
| 4 | 类型检查通过 | `uv run mypy .` | 0 | pass | d8054f4c5c30e00c |
| 5 | 分层契约不破 | `uv run lint-imports` | 0 | pass | 8b161b7c7197344b |

## 输出摘要

### 1. 组合层测试通过
- exit: 0
- sha256: 4482557eb570b70a315ad81d91f448743451a88b6a18b46f336a7cb9637fea29
- ============================= test session starts =============================
- platform win32 -- Python 3.15.2, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 单品种回归（pipeline 行为不变）
- exit: 0
- sha256: 4482557eb570b70a315ad81d91f448743451a88b6a18b46f336a7cb9637fea29
- ============================= test session starts =============================
- platform win32 -- Python 3.15.2, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 全量测试通过（覆盖率 ≥ 96%）
- exit: 0
- sha256: 4482557eb570b70a315ad81d91f448743451a88b6a18b46f336a7cb9637fea29
- ============================= test session starts =============================
- platform win32 -- Python 3.15.2, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. 类型检查通过
- exit: 0
- sha256: d8054f4c5c30e00c4a5f04c3cdac6608beeaa297f260ea25c1c248aceacad089
- Success: no issues found in 138 source files

### 5. 分层契约不破
- exit: 0
- sha256: 8b161b7c7197344bc013968c3b3290e845129de5547550c57023367bd35d885d
- ╔══╗─────────▶╔╗ ╔╗      ╔╗◀───┐
- ╚╣╠╝◀─────┐  ╔╝╚╗║║────▶╔╝╚╗   │
- ║║   ╔══╦══╦╩╗╔╝║║  ╔╦═╩╗╔╝╔═╦══╗
