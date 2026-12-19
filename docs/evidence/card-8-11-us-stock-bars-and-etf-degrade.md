<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-8-11-us-stock-bars-and-etf-degrade.md --write-evidence -->
# 证据 · card-8-11-us-stock-bars-and-etf-degrade

- card: docs/task-cards/card-8-11-us-stock-bars-and-etf-degrade.md
- card_sha256: cb207e9dd147754f89e73a2fe47dbddc86b5ed2e1d89acd666ac8197490cfb3f
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 适配器 bars 用例 ①–⑦ 通过 | `uv run pytest tests/test_adapters_us_stock.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 三源客户端既有用例不受影响 | `uv run pytest tests/test_sources_eastmoney_us.py tests/test_sources_tencent_us.py tests/test_sources_sina_us.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 3 | GEX/面板/决策链不受影响 | `uv run pytest tests/test_sources_gex.py tests/test_panel.py tests/test_decision.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 引擎/模型/阈值/来源客户端/依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/thresholds.py src/structure_sentinel/services/sources/ pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 5 | 注册表仍 18 | `uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())==18, a()"` | 0 | pass | e3b0c44298fc1c14 |
| 6 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 7 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 05c91d218b81f6a0 |
| 8 | 类型检查通过 | `uv run mypy .` | 0 | pass | 3c4d3c63f036fbc7 |
| 9 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | 8b161b7c7197344b |
| 10 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 适配器 bars 用例 ①–⑦ 通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 三源客户端既有用例不受影响
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. GEX/面板/决策链不受影响
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. 引擎/模型/阈值/来源客户端/依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 5. 注册表仍 18
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 6. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 7. 格式检查通过
- exit: 0
- sha256: 05c91d218b81f6a092e5cbb7718e098a439900d3e74975ce2c8965e9a6ea11d4
- 312 files already formatted

### 8. 类型检查通过
- exit: 0
- sha256: 3c4d3c63f036fbc730d016edc33bb851e1ea95e18d97d421f1414cf0819bb74c
- Success: no issues found in 196 source files

### 9. 分层契约 0 broken
- exit: 0
- sha256: 8b161b7c7197344bc013968c3b3290e845129de5547550c57023367bd35d885d
- ╔══╗─────────▶╔╗ ╔╗      ╔╗◀───┐
- ╚╣╠╝◀─────┐  ╔╝╚╗║║────▶╔╝╚╗   │
- ║║   ╔══╦══╦╩╗╔╝║║  ╔╦═╩╗╔╝╔═╦══╗

### 10. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
