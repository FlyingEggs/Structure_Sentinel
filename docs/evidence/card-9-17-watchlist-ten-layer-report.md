<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-17-watchlist-ten-layer-report.md --write-evidence -->
# 证据 · card-9-17-watchlist-ten-layer-report

- card: docs/task-cards/card-9-17-watchlist-ten-layer-report.md
- card_sha256: f0de777c8c9972bc59d641d76987dde9e641cdc723fd15c7076893344a516572
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 渲染 / 分档 / RR 单测 + 编排单测通过 | `uv run pytest tests/test_services_watchlist_report.py tests/test_watchlist_report.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 脚本 `--help` 可用（不触网） | `uv run python scripts/watchlist_report.py --help` | 0 | pass | d83e4971e9df474c |
| 3 | 引擎 / 模型（除 `analysis.py`）/ 阈值 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/contracts.py src/structure_sentinel/models/market.py src/structure_sentinel/models/errors.py src/structure_sentinel/models/ports.py src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 4 | 9-14 / 9-15 / 两个扫描脚本未触碰 | `git diff --quiet -- scripts/daily_report.py scripts/scan_spot_market.py scripts/scan_us_market.py src/structure_sentinel/services/daily_report.py src/structure_sentinel/services/swing_setups.py` | 0 | pass | e3b0c44298fc1c14 |
| 5 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 6 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | b58da6de2e36dbde |
| 7 | 类型检查通过 | `uv run mypy .` | 0 | pass | 5ea275449cab4848 |
| 8 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
| 9 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 渲染 / 分档 / RR 单测 + 编排单测通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 脚本 `--help` 可用（不触网）
- exit: 0
- sha256: d83e4971e9df474cb1c8932a179c360952d76d1039ae496496e3bddb39186c58
- usage: watchlist_report.py [-h] [--instruments INSTRUMENTS]
- [--swing-bars SWING_BARS] [--out OUT]
- [--out-json OUT_JSON]

### 3. 引擎 / 模型（除 `analysis.py`）/ 阈值 / 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 4. 9-14 / 9-15 / 两个扫描脚本未触碰
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 5. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 6. 格式检查通过
- exit: 0
- sha256: b58da6de2e36dbdeac7aecd922e48cd1ccd49e2597eea2499972011fb783f1de
- 399 files already formatted

### 7. 类型检查通过
- exit: 0
- sha256: 5ea275449cab4848836d2a72d7064ca631b4e35f0eb6411e59416681f7ec1f70
- Success: no issues found in 235 source files

### 8. 分层契约 0 broken
- exit: 0
- sha256: ff9f35f64544cec27f0e2afed4752f9cc9b41a53a7508f1ece822225383f5414
- =============
- Import Linter
- =============

### 9. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
