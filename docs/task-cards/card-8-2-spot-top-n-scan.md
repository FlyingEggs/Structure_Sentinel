# 卡 8-2 · Binance 现货 Top-N 多空扫描（零 API key，结构快照）

- **状态**：✅ 已完成（2026-12-18）｜按市值 Top-20 扫描（CoinLore 排名 + `exchangeInfo` 可交易过滤）；首次扫描 20/20 跑通、**0 TRADE**（14 `L6_NOT_CONFIRMED` + 6 `L5_ODDS_BELOW_THRESHOLD`）
- **前置**：8-1（`binance_spot.py` 参数模板）、7-5（`build_engine_inputs` 尾随窗口装配）
- **预估**：0.5d（1 个扫描脚本 + 1 组单测 + 1 份读数归档）

## 0. 问题（实测现状）

- 用户要「币圈前 20 资金量的品种 + 美股前 100 市值品种的多空分析，看有没有能做的」。
- 我实测了 Binance 现货 `GET /api/v3/ticker/24hr`（本机可通、免 key）：按 `quoteVolume` 排序的 **Top-25** 是
  `USDCUSDT`、`BTCUSDT`、`ETHUSDT`、`SOLUSDT`、`USD1USDT`、`XRPUSDT`、`ZECUSDT`、`BNBUSDT`、`HYPEUSDT`、`NVDABUSDT`、
  `SOXLBUSDT`、`PEPEUSDT`、`RLUSDUSDT`、`ENAUSDT`、`NEARUSDT`、`UUSDT`、`DOGEUSDT`、`WLDUSDT`、`SNDKBUSDT`、`TRXUSDT`、
  `NOTUSDT`、`SOXSBUSDT`、`STRKUSDT`、`LTCUSDT`、`ADAUSDT`
  —— 里面**混着稳定币对（USDC/USD1/RLUSD/U）和股票代币（NVDAB/SOXLB/SNDKB/SOXSB）**，必须先过滤。
- **美股前 100 目前做不了**（不是没开工，是缺数据源）：
  - `services/sources/gex.py` 的默认 `base_url` 是 **占位域名** `https://gex.example.test`，
    `etf_flow.py` 是 `https://etf.example.test` —— 没有真实 provider；
  - `UsStockAdapter.fetch_engine_input` 只接 GEX + ETF，**不给 `EngineInput.bars`** ⇒ L0.5（ADX/ATR）、L3.6（BBW）、L6（量能确认）
    全空，引擎只剩「GEX 墙 + ETF 流」一条腿；
  - 仓库也没有「市值前 100 名单」这类数据。
  - ⇒ 美股只能用**已在 Binance 挂牌的股票代币**（NVDAB/SOXLB/SNDKB/SOXSB 等）走现货口径，这条在卡 8-1/本卡覆盖。
- 加密前 20 可以立刻做：`build_engine_inputs(zones_from_bars=True)` + `run_pipeline` 已经是 7-5/8-1 用熟的路径，
  只差一个「按成交额取 Top-N 并逐个跑一遍」的脚本。

- **排序口径改「市值」后的源探测（2026-12-18）**：
  CoinGecko `coins/markets` → **ConnectTimeout**；CoinCap `v2/assets` → **DNS 解析失败**；
  CryptoCompare `top/mktcapfull` → **401 要 key**；**CoinLore `api.coinlore.net/api/tickers/` → 200（0.61 s，免 key）** ✅
  CoinLore 前 20：`BTC ETH USDT USDC BNB XRP SOL TRX HYPE USDe STETH ZEC DOGE XMR WBTC WSTETH DAI WBETH LINK WETH`
  —— 其中 **9 个是稳定币/包装/质押品**（USDT/USDC/USDe/STETH/WBTC/WSTETH/DAI/WBETH/WETH），
  且 **XMR 在 Binance 现货没挂牌** ⇒ 必须按 D1 过滤 + 与 Binance 现货 symbol 求交集。

## 1. 目标 (Objective)

一条命令（**零 API key**）输出「**按市值**的币圈 Top-N（默认 20，已剔除稳定币/包装币、且必须在 Binance 现货挂牌 USDT 对）的**多空结构快照**」：
每个 symbol 一行 `decision / direction / odds / R:R / 关键理由`，并显式标注「缺资金面 / 缺宏观 / L3 是代理」。
**这是观察清单，不是已验证策略**（7-x 的默认阈值在 BTC 1h 上是 FAIL）。

## 2. 修改范围 (In-Scope)

- 新增 `scripts/scan_spot_market.py`：
  - `--top 20`（默认）`--interval 1h` `--bars 200` `--sleep 1.5` `--json`；
  - 取 Top-N：**CoinLore 市值榜**（`market_cap_usd` 降序）→ 剔除稳定币/包装币（`STABLE_BASES` / `WRAPPER_SYMBOLS` 显式集合）
    → 只保留 Binance 现货有 `<SYM>USDT` 的（`/api/v3/ticker/24hr` 的 symbol 集合）→ 前 N；
  - 每 symbol：`history.FetchRequest` 抓最近 `--bars` 根 → `build_engine_inputs(bars, zones_from_bars=True)[-1]` →
    `run_pipeline(input, spot_params(symbol.lower(), symbol + "USDT"), DEFAULT_THRESHOLDS)` → 行汇总；
    **单个 symbol 失败记 `ERROR` 继续**；
- 修改 `src/structure_sentinel/services/adapters/binance_spot.py`：把 `_spot_params` 提升为公开 `spot_params(instrument, symbol)`
  （供脚本复用；行为不变）；
- 新增 `tests/test_scan_spot_market.py`（fake transport：过滤规则 / 排序 / Top-N 截断 / 单 symbol 失败不中断 / JSON 字段）；
- 新增 `docs/reports/card-8-2-scan-top20.md`（首次真实扫描：Top-N 列表 + 每行 decision/direction/odds/RR + 缺数据标注）；
- 修改 `docs/task-cards/README.md` 索引。

## 3. 非任务范围 (Out-of-Scope) —— 绝对不要碰

- [ ] **不为 20 个 symbol 逐个建 `data/instruments/*.json`、不动 `_REGISTRY`**（扫描用临时参数，不污染 `available_instruments()`）
- [ ] 不接 fapi（永续）、不接 Coinglass、不接 FRED；**零 API key**
- [ ] 不改 engine / `Thresholds` 默认值 / §10.3 门槛；不改 `us_stock`/`gex`/`etf_flow`（美股仍不可用，见 §0）
- [ ] 不自动下单、不写 `PaperTrader`/`execution/`；不做网格校准
- [ ] 不新增依赖

## 4. 裁决 (Constraints)

- **D1｜Top-N 的定义 = 市值（按用户 2026-12-18 指示，从「24h 成交额」改为「市值」）**：
  - **排名源 = CoinLore**：`GET https://api.coinlore.net/api/tickers/`（免 key，本机 0.61 s 可通）按 `market_cap_usd` 降序；
    已实测被本机网络挡掉/要 key 的候选：CoinGecko（ConnectTimeout）、CoinCap（DNS 失败）、CryptoCompare（401 要 key）。
    **CoinLore 只用来排名**——价格/K 线一律仍取 Binance（`data-api.binance.vision`），扫描结果不依赖它的价格；
  - **只保留 Binance 现货可交易的 `<SYM>USDT`**（`GET /api/v3/ticker/24hr` 里存在**且 24h 成交额 > 0**——
    首次扫描踩到：`XMRUSDT` 在 ticker 里还在但成交额 0（已下架），只靠「symbol 在列表里」会放进一个拿不到 K 线的 ERROR 行）；
  - **排除稳定币**（显式集合：`USDT/USDC/USDE/DAI/USDS/FDUSD/TUSD/USDP/...`，不做黑盒启发式）；
    **排除包装/质押重复品**（`WBTC/WETH/STETH/WSTETH/WBETH/...`，它们只是 BTC/ETH 的影子）；
  - 股票代币（`*B`）不在 CoinLore 的加密市值榜里 —— 本卡扫描的是加密市值榜；股票代币仍可用 8-1 的
    `run_pipeline_from_bars.py --instrument nvda_b` 单看。
- **D2｜参数**：每个 symbol 用 `spot_params(symbol.lower(), symbol)`（= 8-1 的模板：`asset_class=CRYPTO`、
  `fuel_source=volume_profile`、2% 止损、3x 杠杆）；**不改任何默认值**，不写 JSON。
- **D3｜诚实标注**：报告开头固定写「结构快照，不是已验证策略」；每行带缺失数据标记：
  `funding=n/a`（fapi 不可达）、`macro=n/a`（无 FRED key）、`fuel=volume_profile(proxy)`；
  决策若因 `L0/L3/L5/L6` 早退，把 `no_trade_reason` 原样带出（便于按原因码分类统计）。
- **D4｜限流友好**：每 symbol 最多 1 次 klines + 全局 1 次 ticker；请求间 `--sleep` 默认 1.5 s；
  单 symbol 失败不中断（行里记 `ERROR <原因>`），最后打印成功/失败计数。
- **D5｜不做回测/不做判定**：扫描只给「当前一根」的快照；**不给 PASS/FAIL**（那是 §10.3 的事，样本也不够）。
- **D6｜不改注册表**：`available_instruments()` 仍是 18 个（8-1 的结果），扫描不新增品种。

## 5. 验收标准 (Acceptance Criteria)

- [x] 过滤/排序/Top-N 正确：按市值降序；稳定币、包装币被剔除；Binance 没挂牌/停牌的被剔除；`--top` 截断 <!-- check: uv run pytest tests/test_scan_spot_market.py -q --no-cov -k "filter or rank or top or select or tradable" -->
- [x] 单 symbol 失败不中断扫描（行里 `ERROR`，其它行照常） <!-- check: uv run pytest tests/test_scan_spot_market.py -q --no-cov -k "error" -->
- [x] `--json` 输出字段齐全（symbol/decision/direction/no_trade_reason/odds/reward_risk/fuel/funding/macro） <!-- check: uv run pytest tests/test_scan_spot_market.py -q --no-cov -k "json" -->
- [x] `spot_params` 仍与 8-1 的行为一致（`SPOT_INSTRUMENTS`/JSON 不变） <!-- check: uv run pytest tests/test_adapters_binance_spot.py tests/test_instrument_params_snapshot.py -q --no-cov -->
- [x] 注册表只增不减（≥18；9-36/9-50 扩池后 91） <!-- check: uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())>=18, a()" -->
- [x] 引擎/契约/依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ pyproject.toml uv.lock -->
- [x] 全量测试 + 类型/lint/契约 <!-- check: uv run pytest -q -->
- [x] 真实扫描归档（含市值榜单 + 至少 20 行 `decision=` / `mcap=` 字段） <!-- check: uv run python -c "import pathlib,sys; p=pathlib.Path('docs/reports/card-8-2-scan-top20.md'); t=p.read_text(encoding='utf-8') if p.exists() else ''; sys.exit(0 if t.count('decision=') >= 20 and t.count('mcap=') >= 20 else 1)" -->
- [ ] 变异：不新增 mutmut batch（脚本不在 mutmut 范围；`binance_spot.py` 只把 `_spot_params` 改名公开，既有 batch29 的测试集已覆盖）

## 6. 回退方案

删除 `scripts/scan_spot_market.py`、`tests/test_scan_spot_market.py`、`docs/reports/card-8-2-scan-top20.md`，
并把 `spot_params` 改名回 `_spot_params`（`git checkout -- src/structure_sentinel/services/adapters/binance_spot.py docs/task-cards/README.md`）。

## 7. 修订记录与验收数据（实现期）

### 7.1 改动清单

- 新增 `scripts/scan_spot_market.py`：CoinLore 市值榜 → 剔除稳定币/包装品 → `exchangeInfo` 里 `TRADING`+`USDT` 的才留
  → 按市值取前 N → 每 symbol 200 根 1h → `build_engine_inputs(zones_from_bars=True)[-1]` → `run_pipeline`（参数 `spot_params`）；
  单 symbol 失败记 `decision=ERROR` 并继续；`--top/--interval/--bars/--sleep/--json`；
- 修改 `services/adapters/binance_spot.py`：`_spot_params` → 公开 `spot_params`（**行为不变**，供扫描复用）；
- 新增 `tests/test_scan_spot_market.py`（**10 条**：剔除稳定币/包装/停牌/非 USDT、按市值降序、`--top` 截断、坏 payload 报错、
  正常输出含 `decision=/mcap=/funding=n/a/macro=n/a`、单 symbol 失败不中断、JSON 字段齐全、`--bars<200` 拒绝、sleep 只在 symbol 之间）；
- 新增 `docs/reports/card-8-2-scan-top20.md`；`docs/task-cards/README.md` 索引。

### 7.2 首次扫描读数（2026-12-18 08:14 UTC，`--top 20`）

- `scanned=20 ok=20 error=0`，**`trade=0`**：
  - `WAIT_CONFIRMATION` **14**（全部 `L6_NOT_CONFIRMED`）：BTC/ETH/BNB/XRP/SOL/TRX/ZEC/LINK/XLM/BCH/NEAR/UNI/HBAR/SHIB
  - `NO_TRADE` **6**（全部 `L5_ODDS_BELOW_THRESHOLD`）：HYPE/DOGE/ADA/LTC/AVAX/SUI
- 被剔除：稳定币（USDT/USDC/USDe/DAI…）、包装/质押（STETH/WBTC/WSTETH/WBETH/WETH）、**停牌 `XMRUSDT`**（`status=BREAK`）、
  非 USDT 计价（如 `BTCFDUSD`）。
- 读法：单时点快照里 **L6 量能确认是主要堵点（14/20）** —— L6 要求「最后一根 1h 量能 ≥ 1.5×基线均量」+ 回踩不破，
  任何一天「刚好放量」的币都是少数 ⇒ 这份清单回答的是「此刻没有可做的」，不是「这些币不行」；
  `odds/rr` 为空是因为全部早退（没走到 L5/L8 填 reasoning 的那一步）。
- 局限：`funding=n/a`（fapi 不可达）、`macro=n/a`（无 FRED key）、`fuel=volume_profile(proxy)` ⇒ 只剩价格结构的那半套引擎。

### 7.5 偏差与说明

- **实现期修正 1（过滤口径）**：原 D1 写「Binance 有 `<SYM>USDT` 就算可交易」，实测发现 **`XMRUSDT` 在 `ticker/24hr` 里仍在**
  （quoteVolume 48 美元、count=1、bid/ask 全 0）但 `exchangeInfo.status = BREAK`（停牌，klines 停在 2024-02）⇒
  第一版扫描它变成了 1 条 `ERROR`；已改为 **`exchangeInfo` 里 `status=TRADING` 且 `quoteAsset=USDT`**（并加测试）。
- **实现期修正 2（窗口余量）**：`_bars` 请求窗口右端多取 `BUFFER_BARS=5` 根，避免交易所少给 1 根导致 `rows[-count:]` 不足 200。
- **输出编码**：首版 `_render` 头部带 `⚠️`（U+26A0），Windows 重定向 stdout 是 GBK → `UnicodeEncodeError`；已换成中文「注意」。
- CoinLore 只用于**排名**（其价格/K 线不用）；`market_cap_usd` 是它的快照值（量级可用，未做审计）。

