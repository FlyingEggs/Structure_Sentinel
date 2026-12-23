<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-36-ten-layer-to-80.md --write-evidence -->
# 证据 · card-9-36-ten-layer-to-80

- card: docs/task-cards/card-9-36-ten-layer-to-80.md
- card_sha256: 68c87ba491d3aaccd12bc3aaadcedcf310f07da7265c5915ff37f40cadf16155
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 阶段 A 单测通过 | `uv run pytest tests/test_adapters.py tests/test_adapters_binance_spot.py tests/test_adapters_crypto_majors.py tests/test_instrument_params_snapshot.py tests/test_daily_report.py tests/test_watchlist_report.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 8 个新币已登记且走 CryptoAdapter | `uv run python -c "import sys; from structure_sentinel.services.adapters import adapter_for, available_instruments; from structure_sentinel.services.adapters.btc import CryptoAdapter; names=('bnb','xrp','sol','trx','hype','zec','link','ada'); ok=set(names)<=set(available_instruments()) and all(isinstance(adapter_for(n), CryptoAdapter) for n in names); sys.exit(0 if ok else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 3 | `SPOT_INSTRUMENTS` 未被稀释（9-14「加密 10」口径不变） | `uv run python -c "import sys; from structure_sentinel.services.adapters.binance_spot import SPOT_INSTRUMENTS as S; sys.exit(0 if len(S)==8 and 'bnb' not in S else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 4 | 真实联调 8/8 非 ERROR 且样例已归档 | `uv run python -c "import pathlib,sys; t=pathlib.Path('docs/reports/card-9-36-stage-a-crypto8.md').read_text(encoding='utf-8'); ok=all(n in t for n in ('bnb','xrp','sol','trx','hype','zec','link','ada')) and t.count('WAIT_CONFIRMATION')>=8 and '\| ERROR' not in t; sys.exit(0 if ok else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 5 | 上游（9-14/9-17/9-28/9-30/9-34）零改动 | `git diff --quiet -- src/structure_sentinel/services/daily_report.py scripts/daily_report.py scripts/watchlist_report.py src/structure_sentinel/services/watchlist_report.py src/structure_sentinel/services/bars_pool.py src/structure_sentinel/services/market_packet.py scripts/build_packets.py src/structure_sentinel/services/ai_narrative.py` | 0 | pass | e3b0c44298fc1c14 |
| 6 | 引擎 / 模型 / 阈值 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 7 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 8 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | d7180a55f9138f74 |
| 9 | 类型检查通过 | `uv run mypy .` | 0 | pass | 69ac08eaf0fddd59 |
| 10 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | 8b161b7c7197344b |
| 11 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 阶段 A 单测通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 8 个新币已登记且走 CryptoAdapter
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 3. `SPOT_INSTRUMENTS` 未被稀释（9-14「加密 10」口径不变）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 4. 真实联调 8/8 非 ERROR 且样例已归档
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 5. 上游（9-14/9-17/9-28/9-30/9-34）零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 6. 引擎 / 模型 / 阈值 / 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 7. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 8. 格式检查通过
- exit: 0
- sha256: d7180a55f9138f74784ac80964c413d91f76931febda5904c60fac5d5c70e9b2
- 523 files already formatted

### 9. 类型检查通过
- exit: 0
- sha256: 69ac08eaf0fddd59d1205df043da3d1ebee09c30c44e6920e93ee734a1473881
- Success: no issues found in 293 source files

### 10. 分层契约 0 broken
- exit: 0
- sha256: 8b161b7c7197344bc013968c3b3290e845129de5547550c57023367bd35d885d
- ╔══╗─────────▶╔╗ ╔╗      ╔╗◀───┐
- ╚╣╠╝◀─────┐  ╔╝╚╗║║────▶╔╝╚╗   │
- ║║   ╔══╦══╦╩╗╔╝║║  ╔╦═╩╗╔╝╔═╦══╗

### 11. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
