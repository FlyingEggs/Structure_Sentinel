<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-8-1-binance-spot-token-instruments.md --write-evidence -->
# 证据 · card-8-1-binance-spot-token-instruments

- card: docs/task-cards/card-8-1-binance-spot-token-instruments.md
- card_sha256: 3bf70e3048bfd0de4476c395d1bbe474ce2e8eb391dacd039af937ee722b18eb
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 8 个新品种已注册（注册表只增不减 ≥18；9-36/9-50 扩池后 91）：`paxg` `xaut` `nvda_b` `tsla_b` `aapl_b` `msft_b` `mstr_b` `coin_b` | `uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; names=set(a()); need={'paxg','xaut','nvda_b','tsla_b','aapl_b','msft_b','mstr_b','coin_b'}; assert need <= names and len(a())>=18, a()"` | 0 | pass | e3b0c44298fc1c14 |
| 2 | 新 JSON 与代码默认逐字段一致；既有 10 品种不变 | `uv run pytest tests/test_adapters.py tests/test_adapters_binance_spot.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 3 | `adapter_for('paxg')` 是 `CryptoAdapter` 且 `symbol=PAXGUSDT` / `fuel_source=volume_profile` | `uv run pytest tests/test_adapters_binance_spot.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 新脚本在 fake transport 下能输出 TradePlan 且不要求任何 API key | `uv run pytest tests/test_run_pipeline_from_bars.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |
| 6 | 类型检查 / Lint / 分层契约 | `uv run mypy .` | 0 | pass | 0a4eb2ba4018559f |
| 7 | 引擎零品种名（新增品种未改动 engine） | `uv run pytest tests/test_architecture.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 8 | 契约 / 执行层 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/models/ src/structure_sentinel/execution/ pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 9 | 8 个 symbol 的历史与 ATR 读数已归档 | `uv run python -c "import pathlib,sys; t=pathlib.Path('docs/reports/card-8-1-spot-calibration.md').read_text(encoding='utf-8') if pathlib.Path('docs/reports/card-8-1-spot-calibration.md').exists() else ''; need=('PAXGUSDT','XAUTUSDT','NVDABUSDT','TSLABUSDT','AAPLBUSDT','MSFTBUSDT','MSTRBUSDT','COINBUSDT','atr_pct'); sys.exit(0 if all(k in t for k in need) else 1)"` | 0 | pass | e3b0c44298fc1c14 |

## 输出摘要

### 1. 8 个新品种已注册（注册表只增不减 ≥18；9-36/9-50 扩池后 91）：`paxg` `xaut` `nvda_b` `tsla_b` `aapl_b` `msft_b` `mstr_b` `coin_b`
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 2. 新 JSON 与代码默认逐字段一致；既有 10 品种不变
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. `adapter_for('paxg')` 是 `CryptoAdapter` 且 `symbol=PAXGUSDT` / `fuel_source=volume_profile`
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. 新脚本在 fake transport 下能输出 TradePlan 且不要求任何 API key
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 6. 类型检查 / Lint / 分层契约
- exit: 0
- sha256: 0a4eb2ba4018559f8e4bab57cacd04d375055775465466b374169ce552077cc5
- Success: no issues found in 320 source files

### 7. 引擎零品种名（新增品种未改动 engine）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 8. 契约 / 执行层 / 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 9. 8 个 symbol 的历史与 ATR 读数已归档
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
