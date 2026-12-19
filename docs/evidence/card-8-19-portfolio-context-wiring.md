<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-8-19-portfolio-context-wiring.md --write-evidence -->
# 证据 · card-8-19-portfolio-context-wiring

- card: docs/task-cards/card-8-19-portfolio-context-wiring.md
- card_sha256: f5c885ab8927ea3dfae4e9e9682ca0f1bc09e1e38ec43c70ad1fa6e8fd3a76fd
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 决策装配测试通过（含新用例） | `uv run pytest tests/test_decision.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | CLI 回归通过 | `uv run pytest tests/test_cli.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 3 | 组合层单测不受影响 | `uv run pytest tests/test_engine_portfolio.py tests/test_engine_portfolio_internals.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 引擎 / 模型 / 阈值 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 5 | 状态存储零改动 | `git diff --quiet -- src/structure_sentinel/services/state_store.py` | 0 | pass | e3b0c44298fc1c14 |
| 6 | 注册表仍 18 | `uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())==18, a()"` | 0 | pass | e3b0c44298fc1c14 |
| 7 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 8 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 3eb356127f701a01 |
| 9 | 类型检查通过 | `uv run mypy .` | 0 | pass | 6bfaebd961be6d54 |
| 10 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | 8b161b7c7197344b |
| 11 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 决策装配测试通过（含新用例）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. CLI 回归通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 组合层单测不受影响
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. 引擎 / 模型 / 阈值 / 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 5. 状态存储零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 6. 注册表仍 18
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 7. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 8. 格式检查通过
- exit: 0
- sha256: 3eb356127f701a01a5ab61e8bd65866da461660001e0a966ca226c912fecc4fa
- 349 files already formatted

### 9. 类型检查通过
- exit: 0
- sha256: 6bfaebd961be6d54114c15fa765b61fac5e2e3c31f23ccc9831055d86b97c528
- Success: no issues found in 214 source files

### 10. 分层契约 0 broken
- exit: 0
- sha256: 8b161b7c7197344bc013968c3b3290e845129de5547550c57023367bd35d885d
- ╔══╗─────────▶╔╗ ╔╗      ╔╗◀───┐
- ╚╣╠╝◀─────┐  ╔╝╚╗║║────▶╔╝╚╗   │
- ║║   ╔══╦══╦╩╗╔╝║║  ╔╦═╩╗╔╝╔═╦══╗

### 11. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
