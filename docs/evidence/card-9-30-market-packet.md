<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-30-market-packet.md --write-evidence -->
# 证据 · card-9-30-market-packet

- card: docs/task-cards/card-9-30-market-packet.md
- card_sha256: cfd55488f85d56b51270d7c8710e92a3043c60779279afc2e8908b6641e44fc4
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 单测通过 | `uv run pytest tests/test_services_market_packet.py tests/test_build_packets.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 脚本 `--help` 可用（不触网） | `uv run python scripts/build_packets.py --help` | 0 | pass | 30eb2f484c900e08 |
| 3 | 不联网：脚本不 import 任何 HttpTransport/client | `uv run python -c "import pathlib,sys; t=pathlib.Path('scripts/build_packets.py').read_text(encoding='utf-8'); bad=[k for k in ('HttpxTransport','HttpxJsonTransport','SinaFuturesClient','EastmoneyUsClient','fetch_json','httpx') if k in t]; sys.exit(0 if not bad else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 4 | 端到端冒烟：全池 230 品种跑通（无缓存 → MISSING 也算出包；dry-run 不落盘） | `uv run python scripts/build_packets.py --dry-run --json` | 0 | pass | 1b1ffdff4b34ab9a |
| 5 | 真实读数写入本卡 §7（≥3 行 `bars_status=`，含 `tail=` 与 `ten_layer=`） | `uv run python -c "import pathlib,sys; t=pathlib.Path('docs/task-cards/card-9-30-market-packet.md').read_text(encoding='utf-8'); sys.exit(0 if t.count('bars_status=') >= 3 and 'tail=' in t and 'ten_layer=' in t else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 6 | `data/packets/` 已 gitignore | `uv run python -c "import pathlib,sys; t=pathlib.Path('.gitignore').read_text(encoding='utf-8'); sys.exit(0 if 'data/packets/' in t else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 7 | 9-28 / 9-29 交付物零改动 | `git diff --quiet -- src/structure_sentinel/services/bars_pool.py src/structure_sentinel/services/bars_provider.py src/structure_sentinel/services/pool_registry.py src/structure_sentinel/services/sources/crypto_universe.py scripts/batch_bars.py scripts/build_pool.py` | 0 | pass | e3b0c44298fc1c14 |
| 8 | 引擎 / 模型 / 适配器 / 阈值 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/adapters/ src/structure_sentinel/services/thresholds.py src/structure_sentinel/services/watchlist_report.py pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 9 | 其它既有脚本与注册表未触碰 | `git diff --quiet -- scripts/watchlist_report.py scripts/scan_spot_market.py scripts/scan_us_market.py scripts/commodity_universe.py scripts/commodity_inventory.py scripts/daily_report.py scripts/fetch_history.py data/instruments/` | 0 | pass | e3b0c44298fc1c14 |
| 10 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 11 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | c33dee3e9619d887 |
| 12 | 类型检查通过 | `uv run mypy .` | 0 | pass | 308d9ee51d70b43e |
| 13 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
| 14 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 单测通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 脚本 `--help` 可用（不触网）
- exit: 0
- sha256: 30eb2f484c900e085e50af22077e808f638c9473a249e4aeb13013401b09abcb
- usage: build_packets.py [-h] [--pool POOL] [--bars-dir BARS_DIR]
- [--watchlist-json WATCHLIST_JSON] [--out-dir OUT_DIR]
- [--out OUT] [--tail TAIL]

### 3. 不联网：脚本不 import 任何 HttpTransport/client
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 4. 端到端冒烟：全池 230 品种跑通（无缓存 → MISSING 也算出包；dry-run 不落盘）
- exit: 0
- sha256: 1b1ffdff4b34ab9ae1e38fe64a5fd3f725a17a40953711942d403a0e16f34936
- {
- "as_of": "2026-12-21",
- "generated_at": "2026-12-21T11:41:51Z",

### 5. 真实读数写入本卡 §7（≥3 行 `bars_status=`，含 `tail=` 与 `ten_layer=`）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 6. `data/packets/` 已 gitignore
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 7. 9-28 / 9-29 交付物零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 8. 引擎 / 模型 / 适配器 / 阈值 / 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 9. 其它既有脚本与注册表未触碰
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 10. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 11. 格式检查通过
- exit: 0
- sha256: c33dee3e9619d887b64f744239e4ab9554509d5c44a42e9250dce04c10f1ea05
- 479 files already formatted

### 12. 类型检查通过
- exit: 0
- sha256: 308d9ee51d70b43ea285dea673bbe63d12d9edc39bc15fea0998376dc39ac5eb
- Success: no issues found in 282 source files

### 13. 分层契约 0 broken
- exit: 0
- sha256: ff9f35f64544cec27f0e2afed4752f9cc9b41a53a7508f1ece822225383f5414
- =============
- Import Linter
- =============

### 14. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
