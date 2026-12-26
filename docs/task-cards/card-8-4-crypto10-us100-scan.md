# 卡 8-4 · 币圈 Top-10 + 美股 Top-100（打通东方财富美股数据源）

- **状态**：✅ 已完成（2026-12-18）｜币圈 Top-10（0 TRADE：9 WAIT + 1 NO_TRADE）+ 美股 Top-100（`ok=92 error=8 trade=0`：58 WAIT + 34 NO_TRADE）；打通东财美股数据源（排名分页 + 日线）+ 腾讯日线降级；`batch30` **374/374 killed**
- **前置**：8-2/8-3（现货扫描与轮询，币圈 Top-10 直接复用）、4-5（`us_stock.py` 参数模板）
- **预估**：1.5–2d（1 个数据源模块 + 1 个扫描脚本（含轮询/状态）+ 2 组单测 + 1 份读数归档 + `batch30` 变异）

## 0. 问题（实测现状，2026-12-18）

- 用户要「**币圈前 10 品种 + 美股前 100 市值品种**的多空分析，**把数据源打通**」。
- 币圈：CoinLore 市值榜 + Binance 现货 klines 已在卡 8-2/8-3 打通
  ⇒ `uv run python scripts/scan_spot_market.py --top 10` 现在就能跑（本卡只归档读数，不改它）。
- 美股：卡 8-2 §0 已记录**做不了**（`gex.example.test` / `etf.example.test` 是占位域名；
  `UsStockAdapter` 不提供 `bars`；仓库没有「市值前 100 名单」数据源）。
- **本机实测了 5 类候选（2026-12-18，中国大陆网络）**：

  | 候选 | 实测结论 |
  |---|---|
  | Yahoo chart（`query1`/`query2.finance.yahoo.com`） | **403**（反爬） |
  | Stooq CSV（`stooq.com/q/d/l/`） | 200 但返回**反爬 HTML**，不是 CSV |
  | `api.nasdaq.com`（screener / historical / chart） | **ReadTimeout**（本机不通畅） |
  | **东方财富 `push2.eastmoney.com/api/qt/clist/get`（美股排名）** | ✅ **200**：`data.diff[]` 含 `f12` 代码、`f13` 市场（**105=NASDAQ、106=NYSE、107=AMEX**）、`f14` 名称、`f20` 总市值（USD）；`fid=f20&po=1` 按市值降序；**`pz` 上限 100**（要 150 只回 100）⇒ 要分页 |
  | **东方财富 `push2his.eastmoney.com/api/qt/stock/kline/get`（日线 `klt=101`）** | ✅ **200**：`data.klines[]` = `"日期,开盘,收盘,最高,最低,成交量,成交额"`（**列序与 Binance 不同**）；AAPL 单次可取 1750 根（`beg=20200701` 类区间），全历史 `dktotal=10654`；NYSE/AMEX 同样可通（`106.JPM` / `107.SPY`） |
  | 东方财富 kline（`klt=60` 60 分钟） | 200，但**只留约 130 根（≈18 个交易日）** ⇒ 不够 200 根窗口（更不够 `volume_profile` 168 根回看）⇒ **美股用日线** |
  | 东方财富 `push2.eastmoney.com/api/qt/stock/get`（报价） | 200：`fltt=2` 后 `f43=328.73`（AAPL 现价）、`f116=4.78e12`（总市值）、`f57/f58` 代码/名称 |

- 东财 Top-100 实测构成：前 15 = `AAPL, GOOGL, GOOG, NVDA, MSFT, AMZN, SPCX, AVGO, TSM, META, ANT, TSLA, LLY, BRK_A, BRK_B`；
  **Top-100 里没有 ETF**（SPY/QQQ/VOO/IVV/VTI/IWM/DIA 命中 0）；但**含双重股权**（GOOGL+GOOG、BRK_A+BRK_B）
  与**外国公司 ADR**（TSM/ASML/NVS/SHEL/HSBC/SAP/TM/BABA/MUFG…）——本卡**不去重**（东财列出的每个代码都是独立可交易线），在报告里如实写。
- 探测期连续 ~12 次请求后东财出现 `RemoteProtocolError: Server disconnected without sending a response`
  （疑似短时限流）⇒ 客户端必须走 `DataSourceBase` 的 retry(3)，扫描脚本请求间带 `--sleep`。
- 老结论不变：**没有 GEX / ETF 流向 / 宏观**（`gex=n/a`、`etf=n/a`、`macro=n/a`），L3 用 `volume_profile` 代理，
  默认阈值在 BTC 1h 回测 FAIL（PF 1.17）⇒ 输出只能是**待观察池**，不是可下单清单。

## 1. 目标 (Objective)

新增**东方财富美股数据源**（零 API key）：① 按总市值取美股 Top-N 名单；② 取任意美股日线 OHLCV；
新增一条扫描命令用**真实美股数据**跑同一套十层引擎（`run_pipeline`），并**同 8-3 一样支持轮询**
（`--loop-hours` / `--max-rounds` / `--state`、`change` 标记、`WAIT_CONFIRMATION → TRADE` 打 `# ALERT`、
循环单轮失败不中断、状态文件跨进程记忆）；
并把**币圈 Top-10**（复用 8-3）与**美股 Top-100**的真实读数一起归档。
**`engine/` / `models/` / `execution/` 零改动；不下单；不下结论（待观察池）。**

## 2. 修改范围 (In-Scope)

- 新增 `src/structure_sentinel/services/sources/eastmoney_us.py`（只取数 + 解析 + 收敛 `DataSourceError`）：
  - `UsRankRow(symbol, market, name, market_cap_usd)`、`UsDailyRow(date, open, high, low, close, volume)`（`.timestamp` → `<date>T00:00:00+00:00`）；
  - `EastmoneyUsClient(DataSourceBase)`（注入 `HttpTransport`，`attempts=3`，`cache_ttl_s` 可配）：
    - `fetch_rankings(top)`：`clist/get`，`fs=m:105,m:106,m:107&fid=f20&po=1&pz=100&pn=1..` 分页（`MAX_PAGES` 上限），
      坏行（非对象 / 缺代码 / `f20≤0`）跳过，按市值降序截断 top；坏 payload → `DataSourceError`；
    - `fetch_daily_bars(symbol, market, count, *, as_of)`：`kline/get`，`secid=<market>.<symbol>`、`klt=101`、`fqt=1`、
      `beg = as_of - (ceil(count*1.7)+30) 天`、`end=20500101`、`lmt=5000`；
      解析 `klines[]`（**列序 `日期,开盘,收盘,最高,最低,成交量,成交额`**，前 6 列必需、第 7 列忽略），
      返回最后 `count` 根（不足则返回现有的）；坏行/缺列/坏 payload → `DataSourceError`（含下标/字段路径）；
- 新增 `src/structure_sentinel/services/sources/tencent_us.py`（**备选日线源**，用户 2026-12-18 批准追加）：
  `TencentUsClient(DataSourceBase)`：`web.ifzq.gtimg.cn/appstock/app/fqkline/get?param=us<SYM>.<SUFFIX>,day,,,<count>,qfq`；
  后缀 **NASDAQ→`OQ`、NYSE→`N`**（AMEX 107 未验证 ⇒ 明确拒绝，不猜）；响应 `day`（或 `qfqday`）行 =
  `[日期,开盘,收盘,最高,最低,成交量]`（6 列无成交额）；异常收敛 `DataSourceError`；
- 修改 `src/structure_sentinel/services/adapters/us_stock.py`：`_us_params` → 公开 `us_params(instrument, symbol)`
  （**行为不变**，供扫描复用；照卡 8-2 对 `spot_params` 的处理）；
- 修改 `tests/test_adapters_us_stock.py`：仅把 `_us_params` 的导入/调用改名 `us_params`（断言一条不动）；
- 新增 `tests/test_sources_eastmoney_us.py`（fake transport，离线）：
  请求参数/请求头逐字断言、分页合并（top>100 要两页）、按 `f20` 降序、坏行跳过、top 截断、空页即停、`MAX_PAGES` 封顶、坏 payload 报错（match 文案）；
  日线列序（用与 Binance 不同的列序样本钉死）、`secid` 拼装、`beg` 由 `count` 反推（钉 `ceil`）、取最近 count 根、坏行报错、重试与缓存（默认无缓存）；
- 新增 `tests/test_sources_tencent_us.py`（fake transport，离线）：列序钉死、后缀映射（OQ/N）、`qfqday` 优先/`day` 回退、
  取最近 count 根、AMEX 拒绝、坏行/坏 payload（match 文案）、重试与缓存；
- 新增 `scripts/scan_us_market.py`：
  - `--top 100`（默认 100）`--bars 250`（默认 250，**≥200**）`--sleep 0.3` `--json`；
  - **轮询（同 8-3）**：`--loop-hours FLOAT`（默认 0 = 单次）`--max-rounds N`（0 = 无限）`--state PATH`（可选；
    格式同 8-3 `{version, round, as_of, decisions}`，原子写；坏文件启动即 exit 2；建议路径 `data/scan_watch_us.json`）；
    每轮头 `# round=k at=<ISO8601Z>`、行带 `change`（`-`/`NEW`/`TO_TRADE`/`TO_<decision>`）、`TO_TRADE` 打 `# ALERT`；
    循环模式单轮元数据失败记 stderr 后继续、全部失败 exit 2、单次模式错误仍 exit 2；`--json` 与 `--loop-hours` 互斥；
  - **日线双源**：`--bars-source auto|eastmoney|tencent`（默认 `auto` = 东财优先、失败降级腾讯；行带 `bars_src`）；
  - 排名 → 逐 symbol 取日线 → `Bar`（timestamp = `UsDailyRow.timestamp`）→
    `build_engine_inputs(bars, zones_from_bars=True, bins=params.fuel_bins, zones_lookback=params.fuel_lookback_bars)[-1]` →
    `run_pipeline(inputs[-1], us_params(symbol.lower(), symbol), DEFAULT_THRESHOLDS)`；
  - 单 symbol 失败记 `decision=ERROR` 并继续（双源都失败时消息写清两源各自原因）；
    行字段：`rank/symbol/market/name/market_cap_usd/decision/direction/no_trade_reason/odds/reward_risk/fuel=volume_profile(proxy)/gex=n/a/etf=n/a/macro=n/a/bars_src/change`；
  - 头部固定写「待观察池，不是已验证策略」；`--bars < 200` 拒绝（exit 2）；
- 新增 `tests/test_scan_us_market.py`（fake transport）：单 symbol 失败不中断、`ERROR` 行、`--json` 字段、`--bars` 拒绝、sleep 只在 symbol 之间；
  轮询两轮/轮间 sleep、状态文件往返与轮号递增、`change`/`# ALERT`、`TO_*` 规则（parametrize）、单轮失败不中断、全部失败 exit 2、坏状态/参数拒绝；
- 修改 `.gitignore`：忽略建议的美股状态文件 `data/scan_watch_us.json`；
- 新增 `docs/reports/card-8-4-crypto10-us100-scan.md`：数据源探测结论表 + **币圈 Top-10** 真实输出 +
  **美股 Top-100** 真实输出（100 行 `decision=`/`mcap=`）+ 局限（待观察池、无 GEX/ETF/macro、日线时间戳约定、双重股权/ADR、60m 不够）；
- 修改 `scripts/mutmut_scope.py`：新增 `batch30`（`services/sources/eastmoney_us.py` + `tests/test_sources_eastmoney_us.py`）；
- 修改 `docs/task-cards/README.md`：加 8-4 行；新增 `docs/evidence/card-8-4-crypto10-us100-scan.md`（`card_check.py --write-evidence` 生成）。

## 3. 非任务范围 (Out-of-Scope) —— 绝对不要碰

- [ ] **不改 `src/structure_sentinel/engine/**`、`models/**`、`execution/**`**；
      **不改 `UsStockAdapter.fetch_engine_input`**（GEX/ETF 占位保持原样，接真实源另卡）
- [ ] 不改 `services/sources/gex.py` / `etf_flow.py` / `eastmoney.py`（期货席位占位）/ `exchange.py` 等既有客户端
- [ ] 不改 `scripts/scan_spot_market.py`（币圈 Top-10 直接复用 8-3；循环/状态/告警不动；
      美股脚本的轮询/状态逻辑**自包含**，不抽公共模块、不回改 8-3 脚本）
- [ ] 不新增注册表品种（`available_instruments()` 仍 18 个）、不写 `data/instruments/*.json`
- [ ] 不接 fapi（永续）/ Coinglass / FRED / GEX / ETF 真实源；**零 API key**；不新增依赖（不引 pandas/numpy/调度库）
- [ ] 不自动下单、不写纸交易/实盘；不修改 8-1/8-2/8-3 已归档报告；不把扫描结果标 PASS/FAIL
- [ ] 不做美股 60 分钟线（东财只留 ~130 根，实测不够窗口）、不做盘中实时（REST + 日线快照）

## 4. 裁决 (Constraints)

- **D1｜美股数据源 = 东方财富（实测本机唯一可通）**：`clist/get`（排名）+ `kline/get`（日线）；
  `f13` 市场码 → `105=NASDAQ / 106=NYSE / 107=AMEX` 写进行字段 `market`（字符串）；
  **零 API key**；请求头带普通 UA + `Referer: https://quote.eastmoney.com/`。
- **D2｜排名口径 = 总市值 `f20` 降序**：`pz=100` 分页（`pn=1,2,…`，`MAX_PAGES` 上限防死循环）；
  坏行（非对象 / 缺 `f12` / `f20` 缺失或 ≤0）跳过；**不剔除**双重股权（GOOGL/GOOG、BRK_A/BRK_B）与 ADR
  ——东财列出的每个代码都是独立可交易线，报告如实写；Top-100 实测无 ETF，未来若混入记为已知限制（不猜 ETF 名单）。
- **D3｜日线口径**：`klt=101`、`fqt=1`（前复权）；**列序 `日期,开盘,收盘,最高,最低,成交量,成交额`**（与 Binance 不同，必须用测试钉死）；
  东财 `lmt` 不截断区间 ⇒ 窗口靠 `beg` 控制：`beg = as_of - (ceil(count*1.7)+30) 天`，取返回的**最后 `count` 根**；
  时间戳约定 `<date>T00:00:00+00:00`（日线只有日期，不假装有盘中时刻）。
- **D4｜参数**：`us_params(symbol.lower(), symbol)`（= 卡 4-5 模板：`US_STOCK`、2x、1.5% 止损、`fuel_min_strength=1e8`）；
  **不改任何默认值**；`params.fuel_source` 仍是 `snapshot`，扫描直接注入 `volume_profile` 清算区并如实标 `fuel=volume_profile(proxy)`。
- **D5｜缺数据如实标注**：`gex=n/a`、`etf=n/a`、`macro=n/a`、`funding=n/a`、`fuel=volume_profile(proxy)`；
  报告与分析输出固定写「待观察池，不是已验证策略」；**不给 PASS/FAIL、不给买卖建议**。
- **D6｜限流友好**：排名 1–2 次请求 + 每 symbol 1 次 kline；symbol 间 `--sleep 0.3`；
  单 symbol 失败不中断（`ERROR` 行）；客户端走 `DataSourceBase` retry(3)（探测期实测连续请求后东财会断连）。
- **D7｜币圈 Top-10 复用 8-3**：`uv run python scripts/scan_spot_market.py --top 10`，本卡不改其代码，只在报告里归档真实读数。
- **D8｜窗口要求**：`--bars` 默认 250、**最小 200**（`volume_profile` 168 根回看 + ADX 余量）；不足直接记 `ERROR`，不拿短样本硬跑。
- **D9｜轮询与状态（同 8-3 D1/D3/D4/D5/D6）**：`--loop-hours`/`--max-rounds`/`--state`；轮间 `sleep(loop_hours*3600)`（可注入）；
  状态文件 `{"version": 1, "round": k, "as_of": "<ISO8601Z>", "decisions": {symbol: decision}}`，原子写（tmp + replace），坏文件启动即 exit 2；
  `change` = `-`/`NEW`/`TO_TRADE`/`TO_<decision>`，仅 `TO_TRADE` 打 `# ALERT`；每轮重取市值榜（新进榜记 `NEW`）；
  循环模式单轮元数据失败记 stderr 继续、全部失败 exit 2、单次模式错误仍 exit 2；`--json` 与循环互斥；
  `main(..., transport=, sleep=, clock=)` 可注入（测试离线）。
- **D10｜日线备选源（腾讯；用户 2026-12-18 批准追加）**：东财 `kline/get` 在实现期实测被 IP 限流（`clist` 排名仍通）⇒
  加腾讯日线作降级：`--bars-source auto`（默认）先东财、`DataSourceError`/`OSError` 才降级腾讯；`eastmoney`/`tencent` 可强制单源
  （限流期用 `tencent` 避免反复打被限流的端点）；行内 `bars_src` 如实记 `eastmoney`/`tencent`/`-`；
  腾讯只支持 NASDAQ/NYSE 后缀（AMEX 与 `BRK_A`/`BRK_B` 这类会如实落 `ERROR`，不猜）；排名仍只用东财。

## 5. 验收标准 (Acceptance Criteria)

- [x] 排名：分页合并、按市值降序、坏行跳过、`--top` 截断 <!-- check: uv run pytest tests/test_sources_eastmoney_us.py -q --no-cov -k "rank or page or top" -->
- [x] 日线：列序正确、`secid` 拼装、`beg` 推算、取最近 count 根、坏 payload → DataSourceError <!-- check: uv run pytest tests/test_sources_eastmoney_us.py -q --no-cov -k "kline or daily or secid or beg or bad" -->
- [x] 客户端重试/缓存与既有基类契约不破 <!-- check: uv run pytest tests/test_sources_eastmoney_us.py tests/test_sources_base.py -q --no-cov -->
- [x] `us_params` 行为与 4-5 一致（模板/注册表/JSON 不变） <!-- check: uv run pytest tests/test_adapters_us_stock.py tests/test_instrument_params_snapshot.py -q --no-cov -->
- [x] 扫描脚本：单 symbol 失败不中断、`ERROR` 行、`--json` 字段齐全、`--bars<200` 拒绝 <!-- check: uv run pytest tests/test_scan_us_market.py -q --no-cov -->
- [x] 美股轮询：`--loop-hours`/`--max-rounds`/`--state` + `change`/`# ALERT` + 单轮失败不中断 + 参数/状态校验 <!-- check: uv run pytest tests/test_scan_us_market.py -q --no-cov -k "loop or state or change or alert or reject" -->
- [x] 腾讯备选源：列序/后缀/回退/坏行/重试 <!-- check: uv run pytest tests/test_sources_tencent_us.py -q --no-cov -->
- [x] 降级契约：auto 失败降级腾讯、`--bars-source tencent` 不打东财 kline、eastmoney 不降级、双源失败写清两因 <!-- check: uv run pytest tests/test_scan_us_market.py -q --no-cov -k "fallback or bars_source or dual_source" -->
- [x] `.gitignore` 已忽略建议的美股状态文件 <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('.gitignore').read_text(encoding='utf-8'); sys.exit(0 if 'data/scan_watch_us.json' in t else 1)" -->
- [x] 引擎/模型/执行层/依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/execution/ pyproject.toml uv.lock -->
- [x] 注册表只增不减（≥18；9-36/9-50 扩池后 91） <!-- check: uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())>=18, a()" -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [x] 报告归档：币圈 Top-10 + 美股 Top-100（≥110 行 `decision=`）+ 东财探测结论 + 待观察池声明 <!-- check: uv run python -c "import pathlib,sys; p=pathlib.Path('docs/reports/card-8-4-crypto10-us100-scan.md'); t=p.read_text(encoding='utf-8') if p.exists() else ''; sys.exit(0 if t.count('decision=') >= 110 and '待观察池' in t and 'push2.eastmoney.com' in t else 1)" -->
- [ ] 变异 `batch30`（`eastmoney_us.py`）：survived = 0 或逐条记录等价/补测（照 7-5~7-10 先例）

## 6. 回退方案

`git checkout -- src/structure_sentinel/services/adapters/us_stock.py tests/test_adapters_us_stock.py scripts/mutmut_scope.py docs/task-cards/README.md`，
删除 `src/structure_sentinel/services/sources/eastmoney_us.py`、`scripts/scan_us_market.py`、两个测试文件、
报告与证据文件；既有 18 个品种与币圈扫描不受影响。

## 7. 修订记录与验收数据（实现期）

### 7.1 改动清单

- 新增 `src/structure_sentinel/services/sources/eastmoney_us.py`：东财美股**排名**（`clist/get`，`pz=100` 分页、`f20` 降序、坏行跳过、空页即停、`MAX_PAGES` 封顶）
  + **日线**（`kline/get`，`secid=<market>.<symbol>`、`klt=101`、`fqt=1`、`beg=ceil(count*1.7)+30` 天、列序 `日期,开盘,收盘,最高,最低,成交量[,成交额]`）；
  重试/缓存走 `DataSourceBase`；异常统一 `DataSourceError`；
- 新增 `src/structure_sentinel/services/sources/tencent_us.py`（**备选日线源**，用户批准追加）：
  `web.ifzq.gtimg.cn/appstock/app/fqkline/get`，`us<SYM>.<SUFFIX>`（NASDAQ→`OQ`、NYSE→`N`；AMEX 明确拒绝），
  响应 `day`/`qfqday` 行 = `[日期,开盘,收盘,最高,最低,成交量]`（6 列无成交额）；
- 修改 `src/structure_sentinel/services/adapters/us_stock.py`：`_us_params` → 公开 `us_params`（**行为不变**）；
  `tests/test_adapters_us_stock.py` 仅改导入/调用名（断言一条不动）；
- 新增 `scripts/scan_us_market.py`：`--top 100 --bars 250 --sleep 0.3 --bars-source auto|eastmoney|tencent --json`
  + 轮询（`--loop-hours`/`--max-rounds`/`--state`、`change`/`# ALERT`、单轮失败不中断、坏状态/参数 exit 2）；
  排名东财 + 日线双源 + `build_engine_inputs(zones_from_bars=True)` + `run_pipeline(us_params)`；行带 `bars_src`；
- 新增 `tests/test_sources_eastmoney_us.py`（请求参数/头逐字断言、分页/停止/MAX_PAGES、列序、`beg` 钉 `ceil`、match 文案、默认重试/无缓存）、
  `tests/test_sources_tencent_us.py`（列序、后缀、`qfqday`/`day`、AMEX 拒绝、match 文案、重试/缓存）、
  `tests/test_scan_us_market.py`（扫描/JSON/ERROR 不中断/sleep、轮询 2 轮、状态往返与坏状态、`change` 规则、`# ALERT`、降级/强制源/双源失败）；
- 修改 `scripts/mutmut_scope.py`：新增 `batch30`（`eastmoney_us.py` + `tencent_us.py`）；`.gitignore` 加 `data/scan_watch_us.json`；
  `docs/task-cards/README.md` 索引；新增 `docs/reports/card-8-4-crypto10-us100-scan.md` 与证据文件。

### 7.2 真实读数（2026-12-18）

- **币圈 Top-10**（04:05 UTC，`scan_spot_market.py --top 10 --sleep 0.5`）：`scanned=10 ok=10 error=0 trade=0`：
  9 `WAIT_CONFIRMATION`（全 `L6_NOT_CONFIRMED`）+ 1 `NO_TRADE`（`SOLUSDT` `L5_ODDS_BELOW_THRESHOLD`）。
- **美股 Top-100**（04:26 UTC，`scan_us_market.py --top 100 --bars-source tencent --sleep 0.4`）：
  `scanned=100 ok=92 error=8 trade=0`：58 `WAIT_CONFIRMATION`（全 L6）/ 34 `NO_TRADE`（31 L5 + 3 L3：PM/ANET/KLAC）/
  8 `ERROR`（SPCX/ANT/SKHY 新上市不足 250 根；BRK_A/BRK_B 腾讯无；MLPR/DGP/IFED 为 AMEX 107 腾讯不支持）。
- **美股轮询 2 轮**（04:27 UTC，`--top 3 --loop-hours 0.005 --max-rounds 2 --bars-source tencent --state data/scan_watch_us.json`）：
  round1 `changed=3`（全 NEW）→ round2 `changed=0`（全 `-`），状态文件 `round` 1→2。

### 7.5 偏差与说明

- **东财 kline 限流（实现期发现）**：连续请求约 12 次后 `push2his.../kline/get` 开始 `RemoteProtocolError`（同机 `clist` 仍通；
  换 host/协议/`ut`/cookie 会话均无效）⇒ 用户 2026-12-18 批准加腾讯日线备选（D10）。真实 Top-100 用 `--bars-source tencent`
  （不反复打被限流的端点），行内 `bars_src=tencent` 如实记录；`auto` 默认仍东财优先。
- **美股只做日线**：东财 60 分钟线实测只留 ~130 根（不够 200 根窗口）⇒ `klt=101`；时间戳约定 `<date>T00:00:00+00:00`。
- **腾讯覆盖缺口**：仅 NASDAQ(`OQ`)/NYSE(`N`)；`BRK_A`/`BRK_B` 取不到；AMEX(107) 明确拒绝 → 5 个 ERROR；另有 3 个次新股 < 250 根 → 共 8 ERROR。
- **Top-100 构成**：含双重股权（GOOGL/GOOG、BRK_A/BRK_B）与 ADR（TSM/ASML/NVS/SHEL/HSBC/SAP/TM/BABA/MUFG…），
  按东财代码独立计数、**未去重**；实测无 ETF。
- **首轮 `batch30` 62 survived**（263 变异体）：多为「请求参数/头未逐字断言」「错误文案未 match」「边界输入/默认参数/MAX_PAGES 未钉」；
  已补强测试并清 `mutants/` 重跑。
- **第二轮 `batch30`（378 变异体）26 survived**：22 个是 `SnapshotValidationError` 的 `field`/`detail` 未逐字断言、
  3 个是 `attempts` 覆写与腾讯默认缓存未测、1 个是 `_rank_row` 未用参数（**删掉该参数**消除等价变异）；
  已补断言/用例并清 `mutants/` 复跑，见 §7.4。

### 7.4 变异 `batch30`（东财 + 腾讯数据源）

`uv run python scripts/mutmut_scope.py --run batch30 --max-children 14`（清 `mutants/` 后全量重跑）
→ **374 个变异体 / 374 killed / survived = 0**（`eastmoney_us.py` + `tencent_us.py`；测试集 3 个：
`tests/test_sources_eastmoney_us.py` / `tests/test_sources_tencent_us.py` / `tests/test_scan_us_market.py`）。

- 首轮（263 变异体 / 62 survived）⇒ 补「请求参数/头逐字断言」+ 错误文案 `match`；
- 第二轮（378 / 26 survived）⇒ 22 个 `SnapshotValidationError.field/detail` 逐字断言 + 3 个 `attempts` 覆写/默认缓存用例
  + 删掉 `_rank_row` 的未用参数（等价变异直接消除，变异体 378→374）；
- 终轮 **374 / 0 survived**。


