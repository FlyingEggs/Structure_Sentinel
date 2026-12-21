<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-29-pool-registry.md --write-evidence -->
# 证据 · card-9-29-pool-registry

- card: docs/task-cards/card-9-29-pool-registry.md
- card_sha256: 3b000fefad2ebaf9132b0fd56af9a58441e95639711ffe1c7ecc4f0392a2f551
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 单测通过（含 8-2/8-3 回归） | `uv run pytest tests/test_services_pool_registry.py tests/test_build_pool.py tests/test_scan_spot_market.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 脚本 `--help` 可用（不触网） | `uv run python scripts/build_pool.py --help` | 0 | pass | 9d6af7841b52e18b |
| 3 | 真实池入库且通过 9-28 契约、规模达标（10 / 200 / ≥15） | `uv run python -c "import json,pathlib; from structure_sentinel.services.bars_pool import parse_pool; p=json.loads(pathlib.Path('data/pools/watchlist.json').read_text(encoding='utf-8')); a=p['assets']; e=parse_pool(p); assert len(a['crypto'])==10 and len(a['us'])==200 and len(a['commodity'])>=15, (len(a['crypto']), len(a['us']), len(a['commodity'])); assert len(e)==len(a['crypto'])+len(a['us'])+len(a['commodity']); print('entries', len(e))"` | 0 | pass | 064ef32c0c88ca0c |
| 4 | 9-28 联动：池能被 `batch_bars --dry-run` 读取（不联网） | `uv run python scripts/batch_bars.py --pool data/pools/watchlist.json --dry-run --workers 1` | 0 | pass | a0431089d1d74db4 |
| 5 | 真实读数写入本卡 §7（三类各一行 `crypto=10 / us=200 / commodity=…`） | `uv run python -c "import pathlib,sys; t=pathlib.Path('docs/task-cards/card-9-29-pool-registry.md').read_text(encoding='utf-8'); sys.exit(0 if 'crypto=10' in t and 'us=200' in t and 'commodity=' in t else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 6 | 9-28 交付物零改动 | `git diff --quiet -- src/structure_sentinel/services/bars_pool.py src/structure_sentinel/services/bars_provider.py scripts/batch_bars.py` | 0 | pass | e3b0c44298fc1c14 |
| 7 | 引擎 / 模型 / 适配器 / 阈值 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/adapters/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 8 | 其它既有脚本与注册表未触碰 | `git diff --quiet -- scripts/scan_us_market.py scripts/commodity_universe.py scripts/daily_report.py scripts/watchlist_report.py scripts/fetch_history.py data/instruments/` | 0 | pass | e3b0c44298fc1c14 |
| 9 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 10 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 9b883e1008d99dd2 |
| 11 | 类型检查通过 | `uv run mypy .` | 0 | pass | 06bf7e86cccd1c95 |
| 12 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
| 13 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 单测通过（含 8-2/8-3 回归）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 脚本 `--help` 可用（不触网）
- exit: 0
- sha256: 9d6af7841b52e18b41809fcb6c4bc95e02a5d94563473c5bef946c9974feb3e9
- usage: build_pool.py [-h] [--crypto-top CRYPTO_TOP] [--us-top US_TOP]
- [--commodity-top COMMODITY_TOP] [--window WINDOW]
- [--min-oi MIN_OI] [--min-volume MIN_VOLUME]

### 3. 真实池入库且通过 9-28 契约、规模达标（10 / 200 / ≥15）
- exit: 0
- sha256: 064ef32c0c88ca0c6009dcef4bc73fb92868a396e6e469831167ec8b0c07bc2a
- entries 230

### 4. 9-28 联动：池能被 `batch_bars --dry-run` 读取（不联网）
- exit: 0
- sha256: a0431089d1d74db41ff39e0c2d29fd46d78c36b6461481c82fa817a16d0bd73e
- asset symbol status bars first last gaps stale source error
- crypto BTCUSDT OK 400 2025-11-16 2026-12-20 0 1 binance -
- crypto ETHUSDT EMPTY 0 - - 0 0 - -

### 5. 真实读数写入本卡 §7（三类各一行 `crypto=10 / us=200 / commodity=…`）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 6. 9-28 交付物零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 7. 引擎 / 模型 / 适配器 / 阈值 / 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 8. 其它既有脚本与注册表未触碰
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 9. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 10. 格式检查通过
- exit: 0
- sha256: 9b883e1008d99dd274c6077e689c8ed52b7654a1615a6b0422d0981340b3d9a6
- 473 files already formatted

### 11. 类型检查通过
- exit: 0
- sha256: 06bf7e86cccd1c9571124e5e96b38c976b4ecf5cc99d6c56f844911fff1865ee
- Success: no issues found in 278 source files

### 12. 分层契约 0 broken
- exit: 0
- sha256: ff9f35f64544cec27f0e2afed4752f9cc9b41a53a7508f1ece822225383f5414
- =============
- Import Linter
- =============

### 13. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
