<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-6a-quality-gate-hardening.md --write-evidence -->
# 证据 · card-6a-quality-gate-hardening

- card: docs/task-cards/card-6a-quality-gate-hardening.md
- card_sha256: c443722ce74e194fc352811f5b30bb7c1768c29ed94e1b52079edda67fca8677
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 全局分支覆盖率 ≥97%，`--cov-branch` 已进 addopts | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 逐文件覆盖率守卫可用（含 allowlist 理由校验） | `uv run pytest tests/test_quality_gates.py -q --no-cov -k coverage_guard` | 0 | pass | 9ee9203ef08eee18 |
| 3 | 改动行覆盖率守卫可用（无改动→通过；脏行→失败） | `uv run pytest tests/test_quality_gates.py -q --no-cov -k "parse_diff or evaluate or check_"` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 三条新分层契约生效 | `uv run lint-imports` | 0 | pass | 8b161b7c7197344b |
| 5 | 执行层不再 import 适配层（Protocol 已迁 `models/ports.py`） | `uv run pytest tests/test_quality_gates.py -q --no-cov -k port` | 0 | pass | 9ee9203ef08eee18 |
| 6 | 架构扫描覆盖 `execution/` 与 `backtest/` | `uv run pytest tests/test_architecture.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 7 | 6 个品种 JSON 全部有整体金标 | `uv run pytest tests/test_instrument_params_snapshot.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 8 | `ruff` 新规则集 0 error（含 `T20` / `PGH003`） | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 9 | `mypy` 加严后 0 error | `uv run mypy .` | 0 | pass | d5fdb2aa9a811207 |
| 10 | 全量测试通过且覆盖率达标 | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |
| 11 | `uv.lock` 未被改动（无新依赖） | `git diff --quiet -- uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 12 | 引擎零改动 | `git diff --quiet -- src/structure_sentinel/engine/` | 0 | pass | e3b0c44298fc1c14 |
| 13 | 业务阈值零改动 | `git diff --quiet -- src/structure_sentinel/services/thresholds.py` | 0 | pass | e3b0c44298fc1c14 |

## 输出摘要

### 1. 全局分支覆盖率 ≥97%，`--cov-branch` 已进 addopts
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 逐文件覆盖率守卫可用（含 allowlist 理由校验）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 改动行覆盖率守卫可用（无改动→通过；脏行→失败）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. 三条新分层契约生效
- exit: 0
- sha256: 8b161b7c7197344bc013968c3b3290e845129de5547550c57023367bd35d885d
- ╔══╗─────────▶╔╗ ╔╗      ╔╗◀───┐
- ╚╣╠╝◀─────┐  ╔╝╚╗║║────▶╔╝╚╗   │
- ║║   ╔══╦══╦╩╗╔╝║║  ╔╦═╩╗╔╝╔═╦══╗

### 5. 执行层不再 import 适配层（Protocol 已迁 `models/ports.py`）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 6. 架构扫描覆盖 `execution/` 与 `backtest/`
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 7. 6 个品种 JSON 全部有整体金标
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 8. `ruff` 新规则集 0 error（含 `T20` / `PGH003`）
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 9. `mypy` 加严后 0 error
- exit: 0
- sha256: d5fdb2aa9a8112073a5f3ede110069c407940767dde7bfaef6265c0f6fba975a
- Success: no issues found in 157 source files

### 10. 全量测试通过且覆盖率达标
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 11. `uv.lock` 未被改动（无新依赖）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 12. 引擎零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 13. 业务阈值零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
