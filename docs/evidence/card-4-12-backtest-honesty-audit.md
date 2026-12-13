<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-4-12-backtest-honesty-audit.md --write-evidence -->
# 证据 · card-4-12-backtest-honesty-audit

- card: docs/task-cards/card-4-12-backtest-honesty-audit.md
- card_sha256: 6feed12869226f035b7a2bad46cfcfe38edc48509566759b3b01f35a9b5a7965
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 四项审计检验测试通过（含对抗样本） | `uv run pytest tests/test_backtest_audit_stats.py tests/test_backtest_audit_checks.py tests/test_backtest_audit_report.py tests/test_backtest_audit_adversarial.py -q --no-cov` | 0 | pass | 4482557eb570b70a |
| 2 | 全量测试通过（覆盖率 ≥ 98%） | `uv run pytest -q` | 0 | pass | 4482557eb570b70a |
| 3 | 类型检查通过 | `uv run mypy .` | 0 | pass | d8054f4c5c30e00c |
| 4 | 分层契约不破 | `uv run lint-imports` | 0 | pass | 8b161b7c7197344b |

## 输出摘要

### 1. 四项审计检验测试通过（含对抗样本）
- exit: 0
- sha256: 4482557eb570b70a315ad81d91f448743451a88b6a18b46f336a7cb9637fea29
- ============================= test session starts =============================
- platform win32 -- Python 3.15.2, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 全量测试通过（覆盖率 ≥ 98%）
- exit: 0
- sha256: 4482557eb570b70a315ad81d91f448743451a88b6a18b46f336a7cb9637fea29
- ============================= test session starts =============================
- platform win32 -- Python 3.15.2, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 类型检查通过
- exit: 0
- sha256: d8054f4c5c30e00c4a5f04c3cdac6608beeaa297f260ea25c1c248aceacad089
- Success: no issues found in 138 source files

### 4. 分层契约不破
- exit: 0
- sha256: 8b161b7c7197344bc013968c3b3290e845129de5547550c57023367bd35d885d
- ╔══╗─────────▶╔╗ ╔╗      ╔╗◀───┐
- ╚╣╠╝◀─────┐  ╔╝╚╗║║────▶╔╝╚╗   │
- ║║   ╔══╦══╦╩╗╔╝║║  ╔╦═╩╗╔╝╔═╦══╗
