<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-4-backtest-gate.md --write-evidence -->
# 证据 · card-9-4-backtest-gate

- card: docs/task-cards/card-9-4-backtest-gate.md
- card_sha256: 90280184dbc37e84bebcab2ccf8ef8bf3c4de7196d250eac5668165bafb40b94
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 闸门夹过的仓位是回测真正用的仓位（0.2 → 上限 0.10） | `uv run pytest tests/test_backtest_runner.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | `NEED_CONFIRM`（大仓位 = 上游要求超上限 0.20）按已确认口径建仓（仓位缩到上限 0.10） | `uv run pytest tests/test_backtest_runner.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 3 | `REJECT` → 不建仓 | `uv run pytest tests/test_backtest_runner.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 闸门上下文逐字段（params/constraints/session/live/blackout） | `uv run pytest tests/test_backtest_runner.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 全量测试通过 | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 闸门夹过的仓位是回测真正用的仓位（0.2 → 上限 0.10）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. `NEED_CONFIRM`（大仓位 = 上游要求超上限 0.20）按已确认口径建仓（仓位缩到上限 0.10）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. `REJECT` → 不建仓
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. 闸门上下文逐字段（params/constraints/session/live/blackout）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. 全量测试通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
