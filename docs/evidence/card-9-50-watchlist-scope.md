<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-50-watchlist-scope.md --write-evidence -->
# 证据 · card-9-50-watchlist-scope

- card: docs/task-cards/card-9-50-watchlist-scope.md
- card_sha256: 0823b0cea5c3bb9afe549254a15353eac01e363f9fd2cae941ac62b34dcd2525
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 默认范围 52 且四段规模固定 | `uv run pytest tests/test_services_universe.py -q --no-cov -k default_universe_sizes_are_pinned` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 范围内每个名字都已注册 | `uv run pytest tests/test_services_universe.py -q --no-cov -k every_universe_name_is_registered` | 0 | pass | 9ee9203ef08eee18 |
| 3 | 池与默认范围逐类符号相等 | `uv run pytest tests/test_services_universe.py -q --no-cov -k pool_symbols_match_universe_per_class` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 日报缺省跑 52 个 | `uv run pytest tests/test_watchlist_report.py -q --no-cov -k main_default_covers_universe` | 0 | pass | 9ee9203ef08eee18 |
| 5 | `--all` 仍跑注册表 90 | `uv run pytest tests/test_watchlist_report.py -q --no-cov -k main_all_covers_full_registry` | 0 | pass | 9ee9203ef08eee18 |
| 6 | 池默认规模 (10, 20, 20) | `uv run pytest tests/test_services_pool_registry.py -q --no-cov -k default_pool_sizes_are_pinned` | 0 | pass | 9ee9203ef08eee18 |
| 7 | 引擎 / 闸门 / 阈值 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/services/adapters/ src/structure_sentinel/services/evidence.py src/structure_sentinel/services/thresholds.py src/structure_sentinel/execution/risk_gate.py pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 8 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 9 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | b1ecddc379a1d62b |
| 10 | 类型检查通过 | `uv run mypy .` | 0 | pass | fd8f6a42d933b4df |
| 11 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
| 12 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 默认范围 52 且四段规模固定
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 范围内每个名字都已注册
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 池与默认范围逐类符号相等
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. 日报缺省跑 52 个
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. `--all` 仍跑注册表 90
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 6. 池默认规模 (10, 20, 20)
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 7. 引擎 / 闸门 / 阈值 / 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 8. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 9. 格式检查通过
- exit: 0
- sha256: b1ecddc379a1d62bf26dc0b109ed1ed63590cfb0b375b52c52c8ac38010c3e40
- 553 files already formatted

### 10. 类型检查通过
- exit: 0
- sha256: fd8f6a42d933b4df3977d7ae75739d66ea72f84a24910e91a3a0f07670238bb9
- Success: no issues found in 303 source files

### 11. 分层契约 0 broken
- exit: 0
- sha256: ff9f35f64544cec27f0e2afed4752f9cc9b41a53a7508f1ece822225383f5414
- =============
- Import Linter
- =============

### 12. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
