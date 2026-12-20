<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-15-swing-setups.md --write-evidence -->
# 证据 · card-9-15-swing-setups

- card: docs/task-cards/card-9-15-swing-setups.md
- card_sha256: 7d2912f2316bba6deae6fe43fc3dbe5abda5d84e8d05cd4bb7c3a906a02396e4
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 波段 setup 单测通过 | `uv run pytest tests/test_swing_setups.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 引擎 / 模型 / 阈值 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 3 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 4 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | c375d3988d0df23a |
| 5 | 类型检查通过 | `uv run mypy .` | 0 | pass | 2871b67b761c724f |
| 6 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
| 7 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 波段 setup 单测通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 引擎 / 模型 / 阈值 / 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 3. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 4. 格式检查通过
- exit: 0
- sha256: c375d3988d0df23aa71a53958521642ef03d8c5dc50af435e08eafdbdab1e824
- 382 files already formatted

### 5. 类型检查通过
- exit: 0
- sha256: 2871b67b761c724f1edf8d7b841efa20f60e7c6b4b2324fafcdb6b059559e9b2
- Success: no issues found in 225 source files

### 6. 分层契约 0 broken
- exit: 0
- sha256: ff9f35f64544cec27f0e2afed4752f9cc9b41a53a7508f1ece822225383f5414
- =============
- Import Linter
- =============

### 7. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
