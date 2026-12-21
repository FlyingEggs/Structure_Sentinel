<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-28-batch-bars-cache.md --write-evidence -->
# 证据 · card-9-28-batch-bars-cache

- card: docs/task-cards/card-9-28-batch-bars-cache.md
- card_sha256: 598774833cf03ba5720420fc0a9abd7b90f953bd5f41b0ae95473350deec2541
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 池 / 缓存 / 缺口 / provider / 脚本单测通过 | `uv run pytest tests/test_services_bars_pool.py tests/test_services_bars_provider.py tests/test_batch_bars.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 脚本 `--help` 可用（不触网） | `uv run python scripts/batch_bars.py --help` | 0 | pass | fa6ba8d9cafa6668 |
| 3 | 真实读数写入本卡 §7（至少 3 个品种：crypto/us/commodity 各一） | `uv run python -c "import pathlib,sys; t=pathlib.Path('docs/task-cards/card-9-28-batch-bars-cache.md').read_text(encoding='utf-8'); sys.exit(0 if t.count('bars=') >= 3 and 'source=' in t else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 4 | 引擎 / 模型 / 适配器 / 阈值 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/adapters/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 5 | 既有取数/扫描脚本未触碰 | `git diff --quiet -- scripts/watchlist_report.py scripts/scan_us_market.py scripts/scan_spot_market.py scripts/commodity_universe.py scripts/fetch_history.py src/structure_sentinel/services/watchlist_report.py` | 0 | pass | e3b0c44298fc1c14 |
| 6 | `data/bars/` 已 gitignore | `uv run python -c "import pathlib,sys; t=pathlib.Path('.gitignore').read_text(encoding='utf-8'); sys.exit(0 if 'data/bars/' in t else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 7 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 8 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | f4fcf15dd7589e83 |
| 9 | 类型检查通过 | `uv run mypy .` | 0 | pass | a4111129ef5be694 |
| 10 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
| 11 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 池 / 缓存 / 缺口 / provider / 脚本单测通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 脚本 `--help` 可用（不触网）
- exit: 0
- sha256: fa6ba8d9cafa6668de8b122c1af5567ec2539f91d9697185afb1918c98f54bc4
- usage: batch_bars.py [-h] [--pool POOL] [--asset {crypto,us,commodity}]
- [--symbols SYMBOLS] [--market MARKET] [--out-dir OUT_DIR]
- [--count COUNT] [--workers WORKERS]

### 3. 真实读数写入本卡 §7（至少 3 个品种：crypto/us/commodity 各一）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 4. 引擎 / 模型 / 适配器 / 阈值 / 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 5. 既有取数/扫描脚本未触碰
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 6. `data/bars/` 已 gitignore
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 7. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 8. 格式检查通过
- exit: 0
- sha256: f4fcf15dd7589e838cfb6b3fa22f9fc59e33b9b2c4d4fdd7c0ab6dbd2a030e77
- 464 files already formatted

### 9. 类型检查通过
- exit: 0
- sha256: a4111129ef5be694473800434dec426fe29e7c5e0d39ed5535cb8beda2da4517
- Success: no issues found in 273 source files

### 10. 分层契约 0 broken
- exit: 0
- sha256: ff9f35f64544cec27f0e2afed4752f9cc9b41a53a7508f1ece822225383f5414
- =============
- Import Linter
- =============

### 11. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
