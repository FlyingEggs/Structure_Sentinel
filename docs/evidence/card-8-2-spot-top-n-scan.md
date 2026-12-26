<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-8-2-spot-top-n-scan.md --write-evidence -->
# 证据 · card-8-2-spot-top-n-scan

- card: docs/task-cards/card-8-2-spot-top-n-scan.md
- card_sha256: 6cbcc48aad5ead06beae0a8b248c449cd0e191344c2421e839cd982d62766df7
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 过滤/排序/Top-N 正确：按市值降序；稳定币、包装币被剔除；Binance 没挂牌/停牌的被剔除；`--top` 截断 | `uv run pytest tests/test_scan_spot_market.py -q --no-cov -k "filter or rank or top or select or tradable"` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 单 symbol 失败不中断扫描（行里 `ERROR`，其它行照常） | `uv run pytest tests/test_scan_spot_market.py -q --no-cov -k "error"` | 0 | pass | 9ee9203ef08eee18 |
| 3 | `--json` 输出字段齐全（symbol/decision/direction/no_trade_reason/odds/reward_risk/fuel/funding/macro） | `uv run pytest tests/test_scan_spot_market.py -q --no-cov -k "json"` | 0 | pass | 9ee9203ef08eee18 |
| 4 | `spot_params` 仍与 8-1 的行为一致（`SPOT_INSTRUMENTS`/JSON 不变） | `uv run pytest tests/test_adapters_binance_spot.py tests/test_instrument_params_snapshot.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 注册表只增不减（≥18；9-36/9-50 扩池后 91） | `uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())>=18, a()"` | 0 | pass | e3b0c44298fc1c14 |
| 6 | 引擎/契约/依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 7 | 全量测试 + 类型/lint/契约 | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |
| 8 | 真实扫描归档（含市值榜单 + 至少 20 行 `decision=` / `mcap=` 字段） | `uv run python -c "import pathlib,sys; p=pathlib.Path('docs/reports/card-8-2-scan-top20.md'); t=p.read_text(encoding='utf-8') if p.exists() else ''; sys.exit(0 if t.count('decision=') >= 20 and t.count('mcap=') >= 20 else 1)"` | 0 | pass | e3b0c44298fc1c14 |

## 输出摘要

### 1. 过滤/排序/Top-N 正确：按市值降序；稳定币、包装币被剔除；Binance 没挂牌/停牌的被剔除；`--top` 截断
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 单 symbol 失败不中断扫描（行里 `ERROR`，其它行照常）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. `--json` 输出字段齐全（symbol/decision/direction/no_trade_reason/odds/reward_risk/fuel/funding/macro）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. `spot_params` 仍与 8-1 的行为一致（`SPOT_INSTRUMENTS`/JSON 不变）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. 注册表只增不减（≥18；9-36/9-50 扩池后 91）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 6. 引擎/契约/依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 7. 全量测试 + 类型/lint/契约
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 8. 真实扫描归档（含市值榜单 + 至少 20 行 `decision=` / `mcap=` 字段）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
