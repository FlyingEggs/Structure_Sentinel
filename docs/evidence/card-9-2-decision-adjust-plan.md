<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-2-decision-adjust-plan.md --write-evidence -->
# 证据 · card-9-2-decision-adjust-plan

- card: docs/task-cards/card-9-2-decision-adjust-plan.md
- card_sha256: 01670d812178299105db354bddcb35cb0a18764b1f0e7452cdaa3378e66604ef
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 视图数值取可执行计划（size / leverage 用副本） | `uv run pytest tests/test_decision.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | `REJECT` 时退回原计划（视图仍可读，但不记账） | `uv run pytest tests/test_decision.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 3 | 记账用可执行计划（`trade_log.position_size_pct` / 状态 `last_decision_id` / `decision_id` 指纹） | `uv run pytest tests/test_decision.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 4 | `_record_if_needed` 直接调用同样采用副本 | `uv run pytest tests/test_decision.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 全量测试通过 | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 视图数值取可执行计划（size / leverage 用副本）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. `REJECT` 时退回原计划（视图仍可读，但不记账）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 记账用可执行计划（`trade_log.position_size_pct` / 状态 `last_decision_id` / `decision_id` 指纹）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. `_record_if_needed` 直接调用同样采用副本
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
