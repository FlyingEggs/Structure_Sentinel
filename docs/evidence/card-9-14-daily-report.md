<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-14-daily-report.md --write-evidence -->
# 证据 · card-9-14-daily-report

- card: docs/task-cards/card-9-14-daily-report.md
- card_sha256: 8191068845118d800c07fc44641ca6879ed6ceb6f7ce3b51b49733c09ef9df13
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 渲染 / 解析 / 编排单测通过 | `uv run pytest tests/test_services_daily_report.py tests/test_daily_report.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 脚本 `--help` 可用（不触网） | `uv run python scripts/daily_report.py --help` | 0 | pass | a7973bd50f5c8927 |
| 3 | 引擎 / 模型 / 阈值 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 4 | 两个扫描脚本与 9-15 模块未触碰 | `git diff --quiet -- scripts/scan_spot_market.py scripts/scan_us_market.py src/structure_sentinel/services/swing_setups.py` | 0 | pass | e3b0c44298fc1c14 |
| 5 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 6 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | ef843c8e470f4a4f |
| 7 | 类型检查通过 | `uv run mypy .` | 0 | pass | e8235ad8436d6aee |
| 8 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
| 9 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 渲染 / 解析 / 编排单测通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 脚本 `--help` 可用（不触网）
- exit: 0
- sha256: a7973bd50f5c8927feb3b9be98f9b709b26654ac2b68b894673840d94984570b
- usage: daily_report.py [-h] [--crypto-top CRYPTO_TOP] [--us-top US_TOP]
- [--swing-bars SWING_BARS] [--sleep SLEEP] [--out OUT]
- [--json]

### 3. 引擎 / 模型 / 阈值 / 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 4. 两个扫描脚本与 9-15 模块未触碰
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 5. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 6. 格式检查通过
- exit: 0
- sha256: ef843c8e470f4a4f39aecf2d5705d00205a6bc5fc929c5101beb93177de64f09
- 389 files already formatted

### 7. 类型检查通过
- exit: 0
- sha256: e8235ad8436d6aeef8a8c79ce14ca8a82b9a1e1a215cd39ac0a38975df82aeaf
- Success: no issues found in 229 source files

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
