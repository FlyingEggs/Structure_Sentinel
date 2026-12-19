<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-8-14-l4-capital-flow.md --write-evidence -->
# 证据 · card-8-14-l4-capital-flow

- card: docs/task-cards/card-8-14-l4-capital-flow.md
- card_sha256: e4e4b81ac64f2234ddd61b21f3c03e4a6641038d5f066ed2b0d0a3b9530b6844
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | funding_flow + odds 用例通过 | `uv run pytest tests/test_funding_flow.py tests/test_odds.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 引擎用例通过（含新分流断言） | `uv run pytest tests/test_engine_pipeline.py tests/test_engine_fragility.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 3 | 决策 / 面板 / CLI 不回归 | `uv run pytest tests/test_decision.py tests/test_panel.py tests/test_panel_render.py tests/test_cli.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 适配器 / 回测不回归 | `uv run pytest tests/test_adapters_us_stock.py tests/test_adapters_metal.py tests/test_adapters_commodity.py tests/test_backtest_inputs.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 阈值 / 依赖零改动（适配器 `us_stock.py` 的改动属前卡 8-11/8-13 且未提交 ⇒ 机读断言收敛为 thresholds + pyproject + uv.lock） | `git diff --quiet -- src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 6 | 注册表仍 18 | `uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())==18, a()"` | 0 | pass | e3b0c44298fc1c14 |
| 7 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 8 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 8c1fb413e945d338 |
| 9 | 类型检查通过 | `uv run mypy .` | 0 | pass | 3c4d3c63f036fbc7 |
| 10 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | 8b161b7c7197344b |
| 11 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. funding_flow + odds 用例通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 引擎用例通过（含新分流断言）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 决策 / 面板 / CLI 不回归
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. 适配器 / 回测不回归
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. 阈值 / 依赖零改动（适配器 `us_stock.py` 的改动属前卡 8-11/8-13 且未提交 ⇒ 机读断言收敛为 thresholds + pyproject + uv.lock）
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
- sha256: 8c1fb413e945d338ccbcfd2b764c2b54b19fa6e33fa914b5a4f4342f09f8185a
- 318 files already formatted

### 9. 类型检查通过
- exit: 0
- sha256: 3c4d3c63f036fbc730d016edc33bb851e1ea95e18d97d421f1414cf0819bb74c
- Success: no issues found in 196 source files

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
