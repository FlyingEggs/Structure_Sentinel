<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-8-15-us-stock-iv-percentile.md --write-evidence -->
# 证据 · card-8-15-us-stock-iv-percentile

- card: docs/task-cards/card-8-15-us-stock-iv-percentile.md
- card_sha256: 735a8bad971617bde2509c99bb21b9ea299e6b73b7f6cb60369b0fc1b0998af6
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | `iv_history` 纯函数 / 落盘用例 | `uv run pytest tests/test_iv_history.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | gex 归一化用例 | `uv run pytest tests/test_sources_gex.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 3 | 适配器用例 | `uv run pytest tests/test_adapters_us_stock.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 决策 / 面板 / CLI 不回归 | `uv run pytest tests/test_decision.py tests/test_panel.py tests/test_panel_render.py tests/test_cli.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 模型 / 引擎 / 阈值 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/models/ src/structure_sentinel/engine/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 6 | 注册表仍 18 | `uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())==18, a()"` | 0 | pass | e3b0c44298fc1c14 |
| 7 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 8 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | b601b99808b5744c |
| 9 | 类型检查通过 | `uv run mypy .` | 0 | pass | 7eedda804d0492e7 |
| 10 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | 8b161b7c7197344b |
| 11 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. `iv_history` 纯函数 / 落盘用例
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. gex 归一化用例
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 适配器用例
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. 决策 / 面板 / CLI 不回归
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. 模型 / 引擎 / 阈值 / 依赖零改动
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
- sha256: b601b99808b5744c0cc27e74ecad74275018c3ee5fed8e13091bb601a8610c9e
- 322 files already formatted

### 9. 类型检查通过
- exit: 0
- sha256: 7eedda804d0492e74854688a84a2c0d4c2f0b3e3e4f9c5b0a167ce7a9efb6b8d
- Success: no issues found in 198 source files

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
