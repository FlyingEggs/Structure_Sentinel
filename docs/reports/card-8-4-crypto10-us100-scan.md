# 卡 8-4 · 币圈 Top-10 + 美股 Top-100 多空结构快照（2026-12-18）

> **结论先写**：两份清单都是**待观察池**，不是已验证策略。7-x 默认阈值在 BTC 1h 回测 FAIL（PF 1.17）；
> 美股这侧还缺 GEX / ETF 流向 / 宏观 / 资金面（`gex=n/a`、`etf=n/a`、`macro=n/a`、`funding=n/a`），
> L3 燃料是 `volume_profile` 成交密集区代理（不是清算热图）。**不构成任何买卖建议。**

## 1. 数据源：美股从哪里取（本机实测，2026-12-18）

| 候选 | 结果 |
|---|---|
| Yahoo chart（`query1`/`query2.finance.yahoo.com`） | **403**（反爬） |
| Stooq CSV（`stooq.com/q/d/l/`） | 200 但返回**反爬 HTML**（不是 CSV） |
| `api.nasdaq.com`（screener / historical / chart） | **ReadTimeout**（本机不通畅） |
| **东方财富 `push2.eastmoney.com/api/qt/clist/get`（排名）** | ✅ 200：`data.diff[]` 含 `f12` 代码 / `f13` 市场（**105=NASDAQ、106=NYSE、107=AMEX**）/ `f14` 名称 / `f20` 总市值（USD）；`fid=f20&po=1` 降序；`pz` 上限 100 ⇒ 要分页 |
| **东方财富 `push2his.eastmoney.com/api/qt/stock/kline/get`（日线）** | ✅ 200：`data.klines[]` = `"日期,开盘,收盘,最高,最低,成交量,成交额"`（**列序与 Binance 不同**）；AAPL 全历史 `dktotal=10654`；`106.JPM` / `107.SPY` 也可通 |
| 东方财富 60 分钟线（`klt=60`） | 200 但**只留约 130 根（≈18 个交易日）** ⇒ 不够 200 根窗口 ⇒ **美股用日线** |
| 腾讯 `web.ifzq.gtimg.cn/appstock/app/fqkline/get`（**备选日线源**，用户 2026-12-18 批准追加） | 200：`usAAPL.OQ`（NASDAQ）/ `usJPM.N`（NYSE）可取 `[日期,开盘,收盘,最高,最低,成交量]`；`usBRK_A/BRK_B` 与 AMEX 后缀取不到 ⇒ 这几只如实落 `ERROR` |

字段与坑（都进了代码注释与单测）：

- 排名：`data.diff[]` → `f12` 代码 / `f13` 市场 / `f14` 名称 / `f20` 总市值；`pz` 上限 100 ⇒ 分页（`pn=1,2,…`）。
- 东财 Top-100 实测构成：前 15 = `AAPL, GOOGL, GOOG, NVDA, MSFT, AMZN, SPCX, AVGO, TSM, META, ANT, TSLA, LLY, BRK_A, BRK_B`；
  **无 ETF**（SPY/QQQ/VOO/IVV/VTI/IWM/DIA 命中 0），但含**双重股权**（GOOGL+GOOG、BRK_A+BRK_B）与**ADR**（TSM/ASML/NVS/SHEL/HSBC/BABA…）
  —— 东财列出的每个代码都是独立可交易线，本卡**不去重**。
- 日线：列序 `日期,开盘,收盘,最高,最低,成交量,成交额`（前 6 列必需）；`secid=<market>.<symbol>`（`BRK_A`/`BRK_B` 带下划线）；
  东财 `lmt` 不截断区间 ⇒ 窗口靠 `beg = as_of - (ceil(count*1.7)+30) 天` 反推，取返回的最后 `count` 根；
  时间戳约定 `<date>T00:00:00+00:00`（日线只有日期粒度）。
- **限流实测（重要）**：本卡实现期连续探测约 12 次后，东财对 `kline/get` 路径开始
  `RemoteProtocolError: Server disconnected without sending a response`（换 host/协议/加 `ut`/带 cookie 会话都无效，
  同时 `clist` 排名仍可通）⇒ 客户端走 `DataSourceBase` retry(3)，扫描间 `--sleep`；
  **并加腾讯日线作降级源**（D10）：`--bars-source auto`（默认）东财失败自动降级腾讯，`--bars-source tencent` 限流期直接用腾讯
  （不打东财 kline），行内 `bars_src` 记录实际来源；排名仍只用东财 `clist`。

## 2. 币圈 Top-10 真实读数（2026-12-18 04:05 UTC）

命令：`uv run python scripts/scan_spot_market.py --top 10 --sleep 0.5`（复用卡 8-3，未改代码）

```text
# round=1 at=2026-12-18T04:05:41Z
# 卡 8-3 扫描：10 个（按 CoinLore 市值降序；funding/macro 缺、L3=volume_profile 代理）
# 注意：结构快照，不是已验证策略（7-x 默认阈值在 BTC 1h 回测 FAIL）
 1 BTCUSDT      mcap=893.49B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a change=NEW
 2 ETHUSDT      mcap=174.83B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a change=NEW
 3 BNBUSDT      mcap=60.33B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a change=NEW
 4 XRPUSDT      mcap=45.83B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a change=NEW
 5 SOLUSDT      mcap=30.16B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a change=NEW
 6 TRXUSDT      mcap=26.40B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a change=NEW
 7 HYPEUSDT     mcap=20.98B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a change=NEW
 8 ZECUSDT      mcap=10.50B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a change=NEW
 9 DOGEUSDT     mcap=7.71B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a change=NEW
10 LINKUSDT     mcap=5.11B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a change=NEW
# scanned=10 ok=10 error=0 trade=0 round=1 changed=10
```

读法：
- 10/10 跑通、**0 TRADE**：9 个 `WAIT_CONFIRMATION`（全 `L6_NOT_CONFIRMED`，量能未放大）+ 1 个 `NO_TRADE`
  （`SOLUSDT` 是 `L5_ODDS_BELOW_THRESHOLD`，赔率门槛未过）。
- 对照卡 8-3 报告里 00:31 UTC 的 Top-20 曾出现 **9 个 TRADE**：结论随**收盘 bar 的量能**变化，不是「这些币不行」。
- 仍是半套引擎：`funding=n/a`（fapi 不可达）、`macro=n/a`（无 FRED key）、`fuel=volume_profile(proxy)`。

## 3. 美股 Top-100 真实读数（2026-12-18 04:26 UTC）

命令：`uv run python scripts/scan_us_market.py --top 100 --bars-source tencent --sleep 0.4`
（当时东财 `kline` 被本机 IP 限流 ⇒ `--bars-source tencent` 走备选源；**排名仍是东财 `clist`**；
每行 `bars_src=` 记录实际日线来源）

```text
# round=1 at=2026-12-18T04:26:32Z
# 卡 8-4 美股扫描：100 个（东方财富美股列表，按总市值 f20 降序；gex/etf/macro/funding 缺、L3=volume_profile 代理）
# 注意：待观察池，不是已验证策略（7-x 默认阈值在 BTC 1h 回测 FAIL）
  1 AAPL       NASDAQ name=苹果 mcap=4777.16B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
  2 GOOGL      NASDAQ name=谷歌-A mcap=3441.34B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
  3 GOOG       NASDAQ name=谷歌-C mcap=3384.42B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
  4 NVDA       NASDAQ name=英伟达 mcap=3306.48B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
  5 MSFT       NASDAQ name=微软 mcap=3261.58B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
  6 AMZN       NASDAQ name=亚马逊 mcap=2805.25B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
  7 SPCX       NASDAQ mcap=2069.89B decision=ERROR error=SnapshotValidationError: bars: SPCX 只有 131 根日线（需要 250） bars_src=tencent change=NEW
  8 AVGO       NASDAQ name=博通 mcap=1861.21B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
  9 TSM        NYSE   name=台积电 mcap=1851.93B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 10 META       NASDAQ name=Meta Platforms Inc-A mcap=1827.23B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 11 ANT        NASDAQ mcap=1799.42B decision=ERROR error=SnapshotValidationError: bars: ANT 只有 20 根日线（需要 250） bars_src=tencent change=NEW
 12 TSLA       NASDAQ name=特斯拉 mcap=1486.36B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 13 LLY        NYSE   name=礼来 mcap=1246.49B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 14 BRK_A      NYSE   mcap=1204.70B decision=ERROR error=SnapshotValidationError: bars: BRK_A 只有 0 根日线（需要 250） bars_src=tencent change=NEW
 15 BRK_B      NYSE   mcap=1203.80B decision=ERROR error=SnapshotValidationError: bars: BRK_B 只有 0 根日线（需要 250） bars_src=tencent change=NEW
 16 MU         NASDAQ name=美光科技 mcap=1101.36B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 17 SKHY       NASDAQ mcap=972.95B decision=ERROR error=SnapshotValidationError: bars: SKHY 只有 113 根日线（需要 250） bars_src=tencent change=NEW
 18 WMT        NASDAQ name=沃尔玛 mcap=951.17B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 19 AMD        NASDAQ name=超威半导体 mcap=840.05B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 20 JPM        NYSE   name=摩根大通 mcap=799.07B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 21 V          NYSE   name=维萨 mcap=760.56B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 22 XOM        NYSE   name=埃克森美孚 mcap=612.41B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 23 JNJ        NYSE   name=强生 mcap=608.86B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 24 MA         NYSE   name=万事达 mcap=562.58B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 25 ASML       NASDAQ name=阿斯麦 mcap=536.28B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 26 ABBV       NYSE   name=艾伯维 mcap=503.56B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 27 CSCO       NASDAQ name=思科 mcap=493.67B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 28 PLTR       NASDAQ name=Palantir Technologies Inc-A mcap=469.37B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 29 COST       NASDAQ name=开市客 mcap=452.52B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 30 KO         NYSE   name=可口可乐 mcap=399.17B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 31 PG         NYSE   name=宝洁 mcap=398.43B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 32 CVX        NYSE   name=雪佛龙 mcap=386.68B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 33 PANW       NASDAQ name=派拓网络 mcap=382.58B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 34 ORCL       NYSE   name=甲骨文 mcap=376.77B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 35 GE         NYSE   name=GE航空航天 mcap=342.92B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 36 MRK        NYSE   name=默沙东 mcap=339.93B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 37 HD         NYSE   name=家得宝 mcap=329.40B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 38 BAC        NYSE   name=美国银行 mcap=318.17B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 39 UNH        NYSE   name=联合健康 mcap=312.86B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 40 INTC       NASDAQ name=英特尔 mcap=311.41B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 41 NVS        NYSE   name=诺华制药 mcap=282.73B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 42 PM         NYSE   name=菲利普莫里斯国际 mcap=278.87B decision=NO_TRADE direction=NONE reason=L3_NO_DIRECTIONAL_BIAS odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 43 ANET       NYSE   name=Arista Networks Inc mcap=277.53B decision=NO_TRADE direction=NONE reason=L3_NO_DIRECTIONAL_BIAS odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 44 AZN        NYSE   name=阿斯利康 mcap=272.52B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 45 TXN        NASDAQ name=德州仪器 mcap=265.80B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 46 RTX        NYSE   name=雷神技术 mcap=265.29B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 47 SHEL       NYSE   name=壳牌 mcap=264.56B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 48 TMO        NYSE   name=赛默飞世尔科技 mcap=263.83B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 49 MS         NYSE   name=摩根士丹利 mcap=262.28B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 50 CAT        NYSE   name=卡特彼勒 mcap=260.66B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 51 HSBC       NYSE   name=汇丰控股 mcap=259.03B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 52 AMAT       NASDAQ name=应用材料 mcap=257.05B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 53 IBM        NYSE   name=IBM国际商业机器 mcap=255.96B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 54 AMGN       NASDAQ name=安进 mcap=255.28B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 55 LRCX       NASDAQ name=拉姆研究 mcap=249.40B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 56 CRWD       NASDAQ name=CrowdStrike Holdings Inc-A mcap=248.48B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 57 NFLX       NASDAQ name=奈飞 mcap=248.35B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 58 RY         NYSE   name=加拿大皇家银行 mcap=245.83B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 59 TM         NYSE   name=丰田汽车(ADR) mcap=238.34B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 60 MLPR       AMEX   mcap=235.46B decision=ERROR error=SnapshotValidationError: tencent_us.market: 腾讯源不支持该市场码：107 bars_src=- change=NEW
 61 GS         NYSE   name=高盛 mcap=234.93B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 62 WFC        NYSE   name=富国银行 mcap=230.99B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 63 SAP        NYSE   name=思爱普 mcap=226.26B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 64 LIN        NASDAQ name=Linde plc mcap=225.98B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 65 DELL       NYSE   name=戴尔科技 mcap=218.09B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 66 DIS        NYSE   name=迪士尼 mcap=215.84B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 67 SHOP       NASDAQ name=Shopify Inc-A mcap=214.37B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 68 GEV        NYSE   name=GE Vernova Inc mcap=213.12B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 69 MUFG       NYSE   name=三菱日联金融 mcap=210.53B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 70 BABA       NYSE   name=阿里巴巴 mcap=208.07B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 71 ARM        NASDAQ name=Arm Holdings plc ADR mcap=206.08B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 72 VZ         NYSE   name=威瑞森通讯(Verizon) mcap=200.89B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 73 AXP        NYSE   name=美国运通 mcap=199.90B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 74 MCD        NYSE   name=麦当劳 mcap=197.39B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 75 KLAC       NASDAQ name=科磊 mcap=197.14B decision=NO_TRADE direction=NONE reason=L3_NO_DIRECTIONAL_BIAS odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 76 DGP        AMEX   mcap=196.28B decision=ERROR error=SnapshotValidationError: tencent_us.market: 腾讯源不支持该市场码：107 bars_src=- change=NEW
 77 GILD       NASDAQ name=吉利德科学 mcap=191.71B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 78 APH        NYSE   name=安费诺 mcap=191.12B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 79 KOF        NYSE   name=可口可乐凡萨瓶装 mcap=188.20B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 80 PEP        NASDAQ name=百事 mcap=188.12B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 81 BHP        NYSE   name=必和必拓(ADR) mcap=187.15B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 82 WELL       NYSE   name=Welltower Inc mcap=186.67B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 83 QCOM       NASDAQ name=高通 mcap=179.77B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 84 ABT        NYSE   name=雅培 mcap=179.59B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 85 C          NYSE   name=花旗集团 mcap=179.21B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 86 WMB        NYSE   name=威廉姆斯 mcap=178.72B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 87 TTE        NYSE   name=道达尔 mcap=178.45B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 88 NVO        NYSE   name=诺和诺德 mcap=177.04B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 89 ADI        NASDAQ name=亚德诺 mcap=175.14B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 90 TD         NYSE   name=道明银行 mcap=173.81B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 91 NEE        NYSE   name=新纪元能源 mcap=170.57B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 92 BLK        NYSE   name=贝莱德 mcap=168.79B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 93 TMUS       NASDAQ name=T-Mobile US Inc mcap=165.75B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 94 UNP        NYSE   name=联合太平洋 mcap=165.67B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 95 DE         NYSE   name=迪尔 mcap=165.41B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 96 DHR        NYSE   name=丹纳赫 mcap=164.74B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 97 IFED       AMEX   mcap=161.82B decision=ERROR error=SnapshotValidationError: tencent_us.market: 腾讯源不支持该市场码：107 bars_src=- change=NEW
 98 SCHW       NYSE   name=嘉信理财 mcap=158.72B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
 99 SAN        NYSE   name=桑坦德银行 mcap=156.74B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
100 MRVL       NASDAQ name=迈威尔科技 mcap=155.16B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
# scanned=100 ok=92 error=8 trade=0 round=1 changed=100
```

读法（如实）：

- `scanned=100 ok=92 error=8 trade=0`：**0 个 TRADE**。92 个正常判定里：
  **58 `WAIT_CONFIRMATION`（全 `L6_NOT_CONFIRMED`：日线量能未放大到 1.5×基线）**、
  **34 `NO_TRADE`**（31 个 `L5_ODDS_BELOW_THRESHOLD` + 3 个 `L3_NO_DIRECTIONAL_BIAS`：PM / ANET / KLAC）。
- `ERROR=8` 的原因（全部如实标注、不猜不补 0）：`SPCX`（131 根）、`ANT`（20 根）、`SKHY`（113 根）是次新股不足 250 根；
  `BRK_A` / `BRK_B` 腾讯取不到（0 根）；`MLPR` / `DGP` / `IFED` 是 AMEX（107），腾讯后缀未验证被明确拒绝。
- **双重股权与 ADR**：`GOOGL+GOOG`、`BRK_A+BRK_B`、`TSM`/`ASML`/`NVS`/`SHEL`/`HSBC`/`SAP`/`TM`/`BABA`/`MUFG` 等都在榜
  —— 东财列出的每个代码按独立可交易线计数，**未去重**。
- 口径限制：`gex=n/a`、`etf=n/a`、`macro=n/a`、`funding=n/a`、`fuel=volume_profile(proxy)` ⇒ 只剩价格结构半套引擎；
  默认阈值在 BTC 1h 回测 FAIL（PF 1.17）⇒ 这是**待观察池**，不是买卖清单。
- 与币圈 Top-10 的对照：两边此刻都是 0 TRADE（收盘 bar 没有同时过赔率门槛 + 量能确认），不是「这些标的不行」。

## 4. 美股轮询（同 8-3；本卡附加要求）

演示命令（把间隔压到 `0.005h = 18s`；生产用 `--loop-hours 1`）：
`uv run python scripts/scan_us_market.py --top 3 --loop-hours 0.005 --max-rounds 2 --bars-source tencent --sleep 0.2 --state data/scan_watch_us.json`

```text
# round=1 at=2026-12-18T04:27:36Z
# 卡 8-4 美股扫描：3 个（东方财富美股列表，按总市值 f20 降序；gex/etf/macro/funding 缺、L3=volume_profile 代理）
# 注意：待观察池，不是已验证策略（7-x 默认阈值在 BTC 1h 回测 FAIL）
  1 AAPL       NASDAQ name=苹果 mcap=4777.16B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
  2 GOOGL      NASDAQ name=谷歌-A mcap=3441.34B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
  3 GOOG       NASDAQ name=谷歌-C mcap=3384.42B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=NEW
# scanned=3 ok=3 error=0 trade=0 round=1 changed=3
# round=2 at=2026-12-18T04:27:55Z
# 卡 8-4 美股扫描：3 个（东方财富美股列表，按总市值 f20 降序；gex/etf/macro/funding 缺、L3=volume_profile 代理）
# 注意：待观察池，不是已验证策略（7-x 默认阈值在 BTC 1h 回测 FAIL）
  1 AAPL       NASDAQ name=苹果 mcap=4777.16B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=-
  2 GOOGL      NASDAQ name=谷歌-A mcap=3441.34B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=-
  3 GOOG       NASDAQ name=谷歌-C mcap=3384.42B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=tencent change=-
# scanned=3 ok=3 error=0 trade=0 round=2 changed=0
```

- 第 1 轮 `changed=3`（全 `NEW`）→ 18 s 后第 2 轮 `changed=0`（全 `-`，同一根日线）；状态文件 `round` 1→2。
- 生产跑法：进程内 `--loop-hours 1 --state data/scan_watch_us.json`，或外部定时每次单轮 `--max-rounds 1 --state data/scan_watch_us.json`；
  `WAIT_CONFIRMATION → TRADE` 时该轮头部会多一行 `# ALERT: <sym> <prev> -> TRADE ...`
  （离线契约见 `tests/test_scan_us_market.py::test_trade_transition_emits_alert`）。

## 5. 局限（照实写）

- 东财 `kline/get` 在连续请求后会被本机 IP 限流（`RemoteProtocolError`，同期 `clist` 仍通）；本卡加了腾讯日线降级 +
  `--bars-source`，但腾讯覆盖不完整（AMEX、`BRK_A/BRK_B` 落 ERROR）且**没有排名** ⇒ 排名仍依赖东财。批量跑请慢（`--sleep ≥ 0.4`）。
- 美股全部是**日线**（东财 60 分钟线只留 ~130 根，不够 200 根窗口）；时间戳约定为当日 `00:00:00+00:00`（不是盘中时刻）。
- 无 GEX / ETF 流向 / 宏观 / 资金面 ⇒ 半套引擎；`odds/rr` 多数为空是因为早退（走到 `TRADE` 才会填）。
- 默认阈值在 BTC 1h 回测是 FAIL（PF 1.17），7-9/7-10 的旋钮也全 FAIL ⇒ 两份清单都只是**待观察池**，不构成任何买卖建议。
