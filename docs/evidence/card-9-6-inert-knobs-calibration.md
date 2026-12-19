<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-6-inert-knobs-calibration.md --write-evidence -->
# 证据 · card-9-6-inert-knobs-calibration

- card: docs/task-cards/card-9-6-inert-knobs-calibration.md
- card_sha256: ea720c0875b75476b3ff0757f8979ff6ce9bf8c6896e3e5e8a254f7ac3bf1b58
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 契约测试通过（不敏感 + 正向对照） | `uv run pytest tests/test_neutral_multipliers.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 引擎 / 模型 / 阈值 / 回测 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/thresholds.py src/structure_sentinel/backtest/ pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 3 | 既有 pipeline 回归不破 | `uv run pytest tests/test_engine_pipeline.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 注册表仍 18 | `uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())==18, a()"` | 0 | pass | e3b0c44298fc1c14 |
| 5 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 6 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | e2461f30d7c6a300 |
| 7 | 类型检查通过 | `uv run mypy .` | 0 | pass | 9b6c31197598dac6 |
| 8 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | 8b161b7c7197344b |
| 9 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 契约测试通过（不敏感 + 正向对照）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 引擎 / 模型 / 阈值 / 回测 / 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 3. 既有 pipeline 回归不破
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. 注册表仍 18
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 5. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 6. 格式检查通过
- exit: 0
- sha256: e2461f30d7c6a300e761439f84d7e9eb1c4de92d74bb40d3255d6347f7a72e41
- 354 files already formatted

### 7. 类型检查通过
- exit: 0
- sha256: 9b6c31197598dac64108fc32fcaebf095ea50d1bfa228b37b584565c9b0b2905
- Success: no issues found in 215 source files

### 8. 分层契约 0 broken
- exit: 0
- sha256: 8b161b7c7197344bc013968c3b3290e845129de5547550c57023367bd35d885d
- ╔══╗─────────▶╔╗ ╔╗      ╔╗◀───┐
- ╚╣╠╝◀─────┐  ╔╝╚╗║║────▶╔╝╚╗   │
- ║║   ╔══╦══╦╩╗╔╝║║  ╔╦═╩╗╔╝╔═╦══╗

### 9. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
