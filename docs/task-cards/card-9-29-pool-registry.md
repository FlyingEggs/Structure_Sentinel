# 卡 9-29 · 品种池注册表（crypto 10 + us 200 + commodity 20 → `data/pools/watchlist.json`）

- **状态**：📝 待批准（2026-12-21）
- **前置**：9-28（`bars_pool.parse_pool` 池格式；`batch_bars.py --pool`）、9-19（商品 Top-N：`services/commodity_universe.py` 的 `summarize` / `rank` / `CANDIDATE_CODES`）、8-2/8-3（CoinLore 市值榜 + Binance `exchangeInfo` TRADING 过滤）、8-4/8-5（东财市值排名 `EastmoneyUsClient.fetch_rankings`，market 105/106/107）
- **预估**：0.5d

## 0. 背景（9-28 §1 的遗留边界）

9-28 交付了批量日线层，**但池文件本身是 9-28 的边界外**（当时写死「由 9-29 生成」）。现在 `scripts/batch_bars.py --pool data/pools/watchlist.json`
一跑就报「品种池文件不存在」。目标规模（用户 2026-12-21 拍板）：**币圈 10 + 美股 200 + 国内商品 20 = 230 个品种**。

三个来源都已有可复用件，本卡只是把它们**汇聚成 9-28 的池 JSON**：

| 资产类 | 已有来源（本卡直接调） | 产物形状 |
|---|---|---|
| crypto | CoinLore 市值榜（8-2 口径）+ Binance `exchangeInfo`（`status=TRADING & quoteAsset=USDT`） | `{"symbol": "BTCUSDT"}` |
| us | `EastmoneyUsClient.fetch_rankings(top)`（8-4/8-5；`f13` 即市场码） | `{"symbol": "NVDA", "market": 105}` |
| commodity | `services.commodity_universe`（9-19：窗口均 OI/量 → 门槛 → Top-N）+ `SinaFuturesClient` | `{"symbol": "RB"}`（**根代码**，非 `RB0`） |

## 1. 目标

1. **`src/structure_sentinel/services/pool_registry.py`（新，纯函数、零 I/O）**：三类来源的「选择 / 映射 / 组装 / 契约自检 / Markdown 摘要」；
2. **`scripts/build_pool.py`（新）**：三类源取数（可注入 fetcher）→ 组装池 → 原子写 `data/pools/watchlist.json` + 摘要报告；
3. **`scripts/scan_spot_market.py`（最小下沉）**：稳定币/包装品集合与「市值降序 → 过滤 → 取前 N」循环改由 `pool_registry.crypto_candidates` 提供
   （`STABLE_BASES` / `WRAPPER_SYMBOLS` 名字保留为 service 的同名导出；**行为逐字等价**，靠既有 `tests/test_scan_spot_market.py` 回归）；
4. **落库**：真实 `data/pools/watchlist.json`（10 / 200 / 20）与读数报告 `docs/reports/card-9-29-pool-2026-12-21.md`。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/pool_registry.py`（新）：`POOL_VERSION`、`DEFAULT_CRYPTO_TOP=10` / `DEFAULT_US_TOP=200` / `DEFAULT_COMMODITY_TOP=20`、
  `QUOTE_ASSET="USDT"`、`STABLE_BASES`、`WRAPPER_SYMBOLS`、`crypto_candidates(market_caps, trading_symbols, *, top)`、
  `crypto_entries(candidates)`、`us_entries(rankings, *, top)`、`commodity_entries(codes)`、
  `build_pool(*, crypto, us, commodity, generated_at)`（**写前用 `bars_pool.parse_pool` 自检**）、`render_markdown(...)`
- [ ] `scripts/build_pool.py`（新）：CLI + 三个 fetcher（CoinLore/exchangeInfo、东财排名、新浪期货 + `commodity_universe`）+ 原子写 + `--report` / `--json` / `--dry-run`
- [ ] `scripts/scan_spot_market.py`（改，**仅**：常量改从 service import；`select_candidates` 委托 `pool_registry.crypto_candidates`；不动其它逻辑）
- [ ] `tests/test_services_pool_registry.py`、`tests/test_build_pool.py`（新）；`tests/test_scan_spot_market.py` 不改（回归用）
- [ ] `data/pools/watchlist.json`（新，真实池，**入库**）
- [ ] `docs/reports/card-9-29-pool-2026-12-21.md`（新，读数）
- [ ] `scripts/mutmut_scope.py`：新增 `batch60`（`pool_registry.py` + 其单测；脚本层按惯例不进变异）
- [ ] 文档：本卡 + 证据 + `docs/task-cards/README.md` 9-29 行

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] **不改** 9-28 已交付物：`services/bars_pool.py`、`services/bars_provider.py`、`scripts/batch_bars.py`（只 import `bars_pool.parse_pool` 做契约校验）
- [ ] 不改 `engine/**`、`models/**`、`services/adapters/**`、`services/thresholds.py`、`services/commodity_universe.py`、
  `services/watchlist_report.py`、`pyproject.toml` / `uv.lock`；**不引新依赖**
- [ ] 不改别的既有脚本：`scripts/scan_us_market.py`、`scripts/commodity_universe.py`、`scripts/daily_report.py`、
  `scripts/watchlist_report.py`、`scripts/fetch_history.py`、`data/instruments/**`（18 个品种的引擎注册表保持不动）
- [ ] **不接 LLM**（9-31）、不做 `packet.json`（9-30）、不做定时调度（池按需重建；是否每日重建留给后续卡）
- [ ] 不做盘中/分钟级；不抓基本面/席位/库存/期权；不把任何 key 写进仓库

## 4. 裁决 (Constraints)

- **D1｜池 JSON 形状 = 9-28 D1**：`{"version": 1, "generated_at": "<UTC Z>", "assets": {"crypto": [{"symbol"}], "us": [{"symbol", "market"}], "commodity": [{"symbol"}]}}`；
  `us` 条目**必须带 `market ∈ {105,106,107}`**；crypto/commodity 只有 `symbol`；**写出前必须通过 `bars_pool.parse_pool` 自检**
  （不合格 → 抛 `SnapshotValidationError`，不写文件）。
- **D2｜crypto（复用 8-2 口径，单点住在 service）**：CoinLore `market_cap_usd` 降序 → 剔除 `STABLE_BASES` / `WRAPPER_SYMBOLS`
  → 必须 `f"{base}USDT"` 在 Binance `exchangeInfo(status=TRADING, quoteAsset=USDT)` 集合里 → 取前 `--crypto-top`（默认 10）
  → `symbol = f"{base}USDT"`。集合与筛选函数**只在 `pool_registry.py` 定义**；`scan_spot_market.py` 改为 import + 委托（不再各写一份）。
- **D3｜us**：`EastmoneyUsClient(HttpxTransport(timeout_s=30)).fetch_rankings(--us-top)`（默认 200；分页 100/页 → 2 页）→
  `PoolEntry("us", symbol.upper(), market)`，`market` 直接取东财 `f13`（**不猜、不映射**）；`market ∉ {105,106,107}` 的行**跳过并计数**；
  同 symbol 去重（保留首次出现）；上限可按 `--us-top` 调到 500（用户规模 200–500）。
- **D4｜commodity（复用 9-19 口径）**：遍历 `CANDIDATE_CODES`（31 个根代码）逐个 `SinaFuturesClient.fetch_daily_bars(code, window)`
  （`--window` 默认 20）→ `services.commodity_universe.summarize` → `rank(top=--commodity-top 默认 20, min_oi=10 万, min_volume=10 万, sort_by=oi)`
  → 取 `status == "selected"` 的 `code`（**根代码**；9-28 的 provider 会补 `0` 成 `RB0`）；`--sleep` 默认 0.3（仅不同代码之间 sleep）；
  单代码失败不阻断（计入 `failures` 并在报告写明）。
- **D5｜跳过 / 空类 / 退出码**：`--crypto-top 0` / `--us-top 0` / `--commodity-top 0` = 该类**跳过**（不请求、不写 assets 键）；
  请求了但入选 0 的类同样**不写**该键并在报告里写明（不写空数组，避免下游误判「池里有这一类但为空」）；
  **三类合计 0 → 退出码 1 且不写文件**；参数非法 → 2；成功 → 0。
- **D6｜输出与落盘**：`--out`（默认 `data/pools/watchlist.json`）**原子写**（`.tmp` + `replace`）+ 末尾换行 + `ensure_ascii=False` / `sort_keys=True` / `indent=2`；
  `--json` 把池 JSON 同时打到 stdout；`--report PATH`（可选）写 Markdown 摘要（`pool_registry.render_markdown`）；`--dry-run` 只打印不写盘。
- **D7｜时间**：`generated_at` 来自注入的 `clock`（UTC，`%Y-%m-%dT%H:%M:%SZ`），**不取系统当前时间于函数内**。
- **D8｜报告**：每资产类给出「请求 / 入选 / 跳过 / 失败」计数 + crypto 全列 / us 前 5 + commodity 全列 + 数据源（CoinLore + Binance exchangeInfo / 东财 /
  新浪期货）+ 口径 3 条与免责（含「待观察池，不是已验证策略」一行，同 9-17/9-28 口径）。

## 5. 验收标准 (Acceptance Criteria)

- [x] 单测通过（含 8-2/8-3 回归） <!-- check: uv run pytest tests/test_services_pool_registry.py tests/test_build_pool.py tests/test_scan_spot_market.py -q --no-cov -->
- [x] 脚本 `--help` 可用（不触网） <!-- check: uv run python scripts/build_pool.py --help -->
- [x] 真实池入库且通过 9-28 契约、规模达标（10 / 200 / ≥15） <!-- check: uv run python -c "import json,pathlib; from structure_sentinel.services.bars_pool import parse_pool; p=json.loads(pathlib.Path('data/pools/watchlist.json').read_text(encoding='utf-8')); a=p['assets']; e=parse_pool(p); assert len(a['crypto'])==10 and len(a['us'])==200 and len(a['commodity'])>=15, (len(a['crypto']), len(a['us']), len(a['commodity'])); assert len(e)==len(a['crypto'])+len(a['us'])+len(a['commodity']); print('entries', len(e))" -->
- [x] 9-28 联动：池能被 `batch_bars --dry-run` 读取（不联网） <!-- check: uv run python scripts/batch_bars.py --pool data/pools/watchlist.json --dry-run --workers 1 -->
- [x] 真实读数写入本卡 §7（三类各一行 `crypto=10 / us=200 / commodity=…`） <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('docs/task-cards/card-9-29-pool-registry.md').read_text(encoding='utf-8'); sys.exit(0 if 'crypto=10' in t and 'us=200' in t and 'commodity=' in t else 1)" -->
- [x] 9-28 交付物零改动 <!-- check: git diff --quiet -- src/structure_sentinel/services/bars_pool.py src/structure_sentinel/services/bars_provider.py scripts/batch_bars.py -->
- [x] 引擎 / 模型 / 适配器 / 阈值 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/adapters/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock -->
- [x] 其它既有脚本与注册表未触碰 <!-- check: git diff --quiet -- scripts/scan_us_market.py scripts/commodity_universe.py scripts/daily_report.py scripts/watchlist_report.py scripts/fetch_history.py data/instruments/ -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异 `batch60`：survived = 0（或全部等价并逐条记录；变异行不写 `check`、按惯例不勾）

## 6. 回退方案

删 `services/pool_registry.py`、`scripts/build_pool.py`、两个新测试、`data/pools/watchlist.json`、读数报告；
`scripts/scan_spot_market.py` 还原（常量与 `select_candidates` 循环写回本地）；`mutmut_scope.py` 去 `batch60`；README 去 9-29 行。

## 7. 使用方式（交付后）

```powershell
# 1) 全量重建池（默认写 data/pools/watchlist.json，并出摘要报告）
uv run python scripts/build_pool.py --report docs/reports/card-9-29-pool-2026-12-21.md

# 2) 调规模（美股上限可到 500）
uv run python scripts/build_pool.py --us-top 300

# 3) 只看不写（dry-run 打摘要；--json 同时把池 JSON 打到 stdout）
uv run python scripts/build_pool.py --crypto-top 0 --us-top 5 --commodity-top 0 --dry-run --json

# 4) 池 → 日线（9-28）
uv run python scripts/batch_bars.py --pool data/pools/watchlist.json --workers 4 --out data/reports/bars-manifest.json --json
```

### 7.1 实测读数（2026-12-21T10:55Z，`build_pool.py --report …`）

```text
crypto=10    BTCUSDT ETHUSDT BNBUSDT XRPUSDT SOLUSDT TRXUSDT HYPEUSDT ZECUSDT LINKUSDT ADAUSDT
us=200       前 5：AAPL(105) GOOGL(105) GOOG(105) NVDA(105) MSFT(105)（全 200 条在 data/pools/watchlist.json）
commodity=20 M RB HC MA TA SA FG V CF I SR PP EG JM AG LH AL OI UR CU
```

- **合计 230**（10 / 200 / 20）；`skipped_us=0`、`failures=0`（31 个商品候选全部过 10 万门槛）。
- 报告全文：`docs/reports/card-9-29-pool-2026-12-21.md`；池：`data/pools/watchlist.json`（入库，可被 9-28 `batch_bars --pool` 直接读）。
- crypto 里稳定币/包装品（USDT/USDC/USDe/DAI、WBTC/WETH/STETH…）与停牌对（XMRUSDT `BREAK`）均被剔除（8-2 口径）。

## 8. 修订记录与验收数据（实现期）

### 8.1 交付清单

- 新增 `src/structure_sentinel/services/pool_registry.py`（纯函数）：`crypto_candidates` / `crypto_entries` / `us_selection` / `commodity_entries` /
  `build_pool` / `pool_counts` / `render_markdown`；`STABLE_BASES` / `WRAPPER_SYMBOLS` **单点**在这里；
- 新增 `scripts/build_pool.py`：`market_caps` / `trading_symbols` / `fetch_crypto` / `fetch_us` / `fetch_commodity` + `main`（`_run_fetchers` / `_gather` / `_emit`）；
- 改 `scripts/scan_spot_market.py`：删本地两个 frozenset；`select_candidates` 委托 `pool_registry.crypto_candidates`（只包回 `Candidate`）；
- 改 `scripts/mutmut_scope.py`：新增 `batch60`（`pool_registry.py` + 其单测）；
- 新增 `src/structure_sentinel/services/sources/crypto_universe.py`：`STABLE_BASES` / `WRAPPER_SYMBOLS` 的**单点住处**
  （见 §8.2-6：架构测试不允许 services 顶层出现品种名，数据层豁免）；`pool_registry` 从这里 import 并继续对外导出；
- 新增 `data/pools/watchlist.json`、`docs/reports/card-9-29-pool-2026-12-21.md`；
- 测试：`tests/test_services_pool_registry.py`、`tests/test_build_pool.py`（新）；`tests/test_scan_spot_market.py` 不改（回归）。

### 8.2 实现期修正（如实记录）

1. **`_validate` 改表驱动**（`(条件, 文案)` 元组逐条判）——初版 9 个 `return` 触发 `PLR0911`（>6）；
2. **`main` 拆分** `_run_fetchers` / `_gather` / `_emit`——初版 `C901` 复杂度 12（>10）；
3. **fetch 层未改 8-2 脚本**：`market_caps` / `trading_symbols`（CoinLore / exchangeInfo 的**解析**）在 `build_pool.py` 按 8-2 口径重写（~45 行），
   而「稳定币/包装品剔除 + 市值降序 + Top-N」的**筛选**已单点下沉到 `pool_registry.crypto_candidates`，与 `scan_spot_market.py` 共用同一份实现；
4. **`select_candidates(top=0)` 语义收紧**：委托后 `top < 1` 抛 `SnapshotValidationError`（旧实现 `top=0` 会返回 1 个）；CLI 的 `--top < 1`
   早已被 `_validate` 拒绝，无外部行为变化（8-2 的 38 条单测全绿）；
5. 测试里裸数字比较用模块常量（`CRYPTO_TOP` / `US_TOP` / `TWO` / `THREE` / `COMMODITY_CANDIDATES`，`PLR2004`）；
6. **名单迁到数据层**：初版把 `STABLE_BASES` / `WRAPPER_SYMBOLS` 放在 `services/pool_registry.py`，被
   `tests/test_architecture.py::test_engine_layer_has_no_instrument_names` 拦下（services 顶层禁品种名，而包装品名单里带主币代号子串）
   → 新建 `services/sources/crypto_universe.py` 持有这两个 frozenset（数据层是架构测试豁免的「品种相关代码」），
   `pool_registry` 只 re-export；**单点事实来源不变**，且 `scan_spot_market.py` 仍与 `build_pool.py` 共用同一份。
   同一条规则还逼出一处文案微调：`POOL_NOTES` 的免责句里「在 BTC 1h 回测 FAIL」含禁词 → 改为「在加密 1h 回测 FAIL」
   （意思不变；`build_pool.py` docstring 与当日报告同步）。

### 8.3 门槛与变异

- 全量：`uv run pytest -q --cov-report=json` ✅ 见 §8.5；`ruff check .` / `ruff format --check .` / `mypy .` / `lint-imports` 全绿（见 §8.5）；
- 变异 `batch60`：**328 变异体，终轮 survived = 4（4 条均为等价，见 §8.4）**。

### 8.4 变异 `batch60`（首轮 328:36 → 黄金文本 + 边界补齐 → 终轮 328:4，全部等价）

首轮 36 个 survivor 集中在 `render_markdown` 的固定文案 / 计数表 / 小节标题 / `_cell` 转义 / `_symbols` 缺键默认值，
以及 `crypto_candidates` 的 `top <= 1` / `top < 2`（它们等价于 `top < 1` 只在 `top == 1` 时可见）。白盒补了 4 条测试：

1. `test_render_markdown_full_golden_text`：整段黄金文本逐字断言（33 行；一次覆盖所有固定文案 / 小节 / 顺序 / 编号）；
2. `test_render_markdown_missing_symbol_falls_back_to_dash` / `test_cell_handles_none_and_escapes_markdown`：
   `_symbols` 缺 `symbol` → `-`；`_cell(None)` → `-`；`\r`/`\n` → 空格、`|` → `\|`；
3. `test_crypto_candidates_accepts_top_of_one`：`top=1` 是合法输入（旧断言只测了 `0/-2` 拒绝）；
4. 既有 `test_render_markdown_escapes_pipes_and_newlines` 补断 `requested={}` 时 crypto/commodity 计数行的默认值。

余下 4 条等价变异体：

| 变异体 | 改动 | 为何等价 |
|---|---|---|
| `pool_registry.x__us_block__mutmut_12` / `_14` | `row.get('symbol', DASH)` → 默认 `None` / 无默认 | `_cell(None)` 自己就返回 `DASH`（`"-"`），两者输出逐字相同 |
| `pool_registry.x__us_block__mutmut_19` / `_21` | `row.get('market', DASH)` → 默认 `None` / 无默认 | 同上：`_cell(None) == DASH` |

（注：变异缓存不跟踪测试文件，两轮都先删 `mutants/` 再 `--run batch60`；`mutmut_scope --restore` 已恢复 `pyproject.toml`。）

### 8.5 最终门禁（2026-12-21）

- `uv run pytest -q --cov-report=json`：**3982 passed**，总分支覆盖 **99.55%**（≥97%）；
- `coverage_guard --min 90`：退出 0（122 文件全 ≥90%）；`diff_coverage --base origin/main`：退出 0（改动行 **283/283 = 100.00%**）；
- `ruff check .` / `ruff format --check .`（473 files）/ `mypy .`（278 files）/ `lint-imports`（11 contracts 0 broken）：全绿；
- `uv run python scripts/batch_bars.py --pool data/pools/watchlist.json --dry-run --workers 1`：退出 0（9-28 能读本池）；
- `card_check --card … --strict --write-evidence`：**13/13 pass**，证据 `docs/evidence/card-9-29-pool-registry.md`。