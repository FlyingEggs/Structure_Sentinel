<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-8-15b-iv-history-backfill.md --write-evidence -->
# 证据 · card-8-15b-iv-history-backfill

- card: docs/task-cards/card-8-15b-iv-history-backfill.md
- card_sha256: fce96d63216ec5cde383ea16788191cbab324fc093d762033d752a3430e10b55
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | dolthub 客户端 / 查询用例 | `uv run pytest tests/test_sources_dolthub.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 回填纯函数用例 | `uv run pytest tests/test_iv_backfill.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 3 | CLI 用例 | `uv run pytest tests/test_backfill_iv_history_cli.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 8-15 回归（iv_history / us_stock） | `uv run pytest tests/test_iv_history.py tests/test_adapters_us_stock.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 模型 / 引擎 / 阈值 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/models/ src/structure_sentinel/engine/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 6 | 注册表仍 18 | `uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())==18, a()"` | 0 | pass | e3b0c44298fc1c14 |
| 7 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 8 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 3cdc314676f196ac |
| 9 | 类型检查通过 | `uv run mypy .` | 0 | pass | d6a553c170601bc1 |
| 10 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | 8b161b7c7197344b |
| 11 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. dolthub 客户端 / 查询用例
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 回填纯函数用例
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. CLI 用例
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. 8-15 回归（iv_history / us_stock）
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
- sha256: 3cdc314676f196ac1fab502fc334b8cd1dd285c5028df4d2d384e83ee34fdadc
- 332 files already formatted

### 9. 类型检查通过
- exit: 0
- sha256: d6a553c170601bc1d60f9101ad93416264173fd4570988b1ba8c7d67b95e04c0
- Success: no issues found in 204 source files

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
