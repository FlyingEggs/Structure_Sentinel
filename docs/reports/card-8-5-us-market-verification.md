# 卡 8-5 · 美股 Top-100 口径加固（SEC 官方校验 + 新浪第三日线源，2026-12-18）

> **结论先写**：① 东财 `clist` 的「总市值 Top-N」与 SEC 官方代码表 **100/100** 能对上、单类别公司的 `f20`
> 与「SEC 官方股本 × 现价」**精确相等** —— 排名源可信；② 真正的问题是**口径**：榜单里混着
> **UBS / Deutsche Bank 的 ETN**（`MLPR`/`IFED`/`DGP`）与**双重股权重复计股**（`GOOGL`+`GOOG`、`BRK_A`+`BRK_B`）；
> ③ 本轮东财 `kline` 8/8 断连、腾讯 `fqkline` 全部 501，**新浪美股日线**把 100 只全补齐
> （`ok=97 error=3 trade=1`，3 个 ERROR 都是上市不足 250 根的次新股）；
> ④ **本读数仍是待观察池，不是已验证策略**（7-x 默认阈值在 BTC 1h 回测 FAIL，PF 1.17）；不构成任何买卖建议。

## 1. 调研：权威渠道与本机实测（2026-12-18，中国大陆网络）

| # | 渠道 / 端点 | 实测 | 能给到什么 | 局限 |
|---|---|---|---|---|
| 1 | **SEC `www.sec.gov/files/company_tickers_exchange.json`** | **200** | 官方 `cik/name/ticker/exchange`，**10,344 行 / 7,941 个 CIK** | 无价格/市值/榜单；`exchange` 是发行人主上市地 |
| 2 | SEC `www.sec.gov/files/company_tickers.json` | 200 | 同上但**无** `exchange` | — |
| 3 | SEC `data.sec.gov/submissions/CIK##########.json` | 200 | 单公司档案（sic / stateOfIncorporation / category / tickers / exchanges） | 逐公司 1 次请求（100 家 = 100 次） |
| 4 | **SEC `data.sec.gov/api/xbrl/frames/dei/EntityCommonStockSharesOutstanding/shares/CY2026Q3I.json`** | **200** | 官方股本帧，**4,226 家**（`cik/entityName/end/val`） | 多类别公司（GOOGL/GOOG、BRK_A/B）与部分报告期不落帧窗口者（META/V/MA/TSM/ASML）**无值** |
| 5 | `api.nasdaq.com/api/screener/stocks?...&download=true` | ❌ Timeout | 官方 screener（`marketCap` / `country` / `exchange`） | 本机不通（卡 8-4 已记录） |
| 6 | `api.nasdaq.com/api/quote/list-type/nasdaq100` | ❌ Timeout | NDX 成分 | 同上 |
| 7 | `api.nasdaq.com/api/quote/list-type/sp500` | ❌ Timeout | S&P 500 成分 | 同上 |
| 8 | `indexes.nasdaqomx.com/Index/Weighting/NDX` | 200 HTML | NDX 权重页（NDX = 纳斯达克上市**非金融** 100 家） | 程序化取数走 GIW/GIDS 授权；**≠ 全美市值前 100** |
| 9 | `companiesmarketcap.com/usa/largest-companies-in-the-usa-by-market-cap/` | 200 | 100/页、3,498 家**仅美国公司**、日更、含 Country/Price | 非官方；CSV 付费；无官方 API |
| 10 | `stockanalysis.com/list/biggest-companies/` | 200 | 数据源标注 **S&P Global Market Intelligence**、日更、含 Country 列 | 同上 |
| 11 | iShares IVV 持仓 ajax CSV | 200 但返回 HTML | 标普 500 官方持仓 | 老参数失效（需 cookie / 新路径） |
| 12 | **SSGA SPY 日度持仓 xlsx** | **200（真 xlsx）** | 标普 500 官方日度持仓（weight/shares/market value） | 指数成分口径，不是市值排名 |
| 13 | Invesco QQQ 持仓下载 | 200 但返回 HTML | NDX-100 持仓 | SPA 页 |
| 14 | Yahoo chart（`query1.finance.yahoo.com`） | ❌ 403 | — | 反爬 |
| 15 | Stooq CSV | 200 反爬 HTML | — | 不是 CSV |
| 16 | Alpha Vantage `LISTING_STATUS`（`apikey=demo`） | **200 CSV** | symbol/name/exchange/assetType/ipoDate/status | **无市值**；正式 key 免费档限速 |
| 17 | FMP `stable/company-screener` | ❌ 401 | `marketCapMoreThan` / `country=US` / `exchange` | 需 API key |
| 18 | Polygon `v3/reference/tickers` | ❌ 401 | `market_cap` / `primary_exchange` / `locale` | 需 API key |
| 19 | 腾讯 `web.ifzq.gtimg.cn/.../fqkline/get` | ❌ **501**（本轮全挂；卡 8-4 时可用） | 美股日线（仅 `OQ`/`N`） | 单点故障；AMEX 与 `BRK_A` 不支持 |
| 20 | **新浪 `stock.finance.sina.com.cn/.../US_MinKService.getDailyK`** | **200（全套可用）** | 全历史日线数组 `d/o/h/l/c/v/a`、**含 AMEX 与 `BRK.A`** | 顶层是**数组**；单只可达 ~1 MB（AAPL 10,098 根 / 945 KB）；符号用点号 |
| 21 | 东财 `push2.eastmoney.com/api/qt/clist/get`（排名） | 200 | 美股总市值排名（`f12/f13/f14/f20`） | 含 ETN、双重股权、ADR，按代码计数 |
| 22 | 东财 `push2his.eastmoney.com/.../kline/get`（日线） | ❌ **8/8 `RemoteDisconnected`**（本轮限流复现） | 日线 | IP 级限流；`clist` 同期仍通 |
| 23 | 雪球 `stock.xueqiu.com/v5/stock/chart/kline.json` | ❌ 400 | — | 需要 cookie token |

**结论**：不存在单一「官方美股 Top-100 市值榜」接口。权威可得的是**积木**：
SEC 给**身份 + 股本**（本机可达）、交易所/ETF 给**成分名单**（本机可达 SSGA）、Nasdaq 官方 screener 本机不可达、
商业 API 需 key。⇒ 本项目走「**东财排名 + SEC 官方交叉校验 + 新浪日线兜底**」，零 key、可离线单测。

## 2. SEC 官方文件 ↔ 东财 Top-100 交叉核对（2026-12-18 实测）

用 `scripts/scan_us_market.py --verify sec` 把东财 100 行逐行对 `company_tickers_exchange.json`：

- **100/100 命中**（`unmatched=[]`），`sec_exchange` 与东财 `f13` **无不一致**；
- 单类别公司的 `f20` 与「SEC 官方股本 × 现价」**精确相等**（下表，差值=0 即逐位相等）：

| 代码 | SEC 股本（dei CY2026Q3I） | 现价 | 股本×现价 | 东财 `f20` |
|---|---|---|---|---|
| AAPL | 14,532,182,000 | 328.73 | 4,777,164,188,860 | 4,777,164,188,860 |
| MSFT | 7,426,194,552 | 439.20 | 3,261,584,647,238 | 3,261,584,647,238 |
| AMZN | 10,813,138,306 | 259.43 | 2,805,252,470,726 | 2,805,252,470,726 |
| TSLA | 3,952,757,946 | 376.03 | 1,486,355,570,434 | 1,486,355,570,434 |
| LLY | 940,745,031 | 1,325.00 | 1,246,487,166,075 | 1,246,487,166,075 |
| JPM | 2,655,609,509 | 300.90 | 799,072,901,258 | 799,072,901,258 |
| XOM | 4,079,222,444 | 150.13 | 612,413,665,518 | 612,413,665,518 |
| JNJ | 2,407,310,266 | 252.92 | 608,856,912,477 | 608,856,912,477 |
| AVGO（近似） | 4,773,629,865 | 389.05 | 1,857,180,698,978 | 1,861,205,980,682（差 0.2%） |

- **多类别无单值**：`GOOGL`/`GOOG`/`BRK_A`/`BRK_B` 在多类别下 SEC dei 帧返回空（同批实测 `META`/`V`/`MA`/`TSM`/`ASML` 也为空
  —— 它们的 10-Q 报告期不落在该帧窗口）；`GOOGL` 3.441T 与 `GOOG` 3.384T
  **都等于 Alphabet 公司总市值**（实测 `GOOGL` CIK 1652044 名下有 4 个 ticker：GOOGL/GOOG/GOOGM/GOOGN）
  ⇒ 榜单对双重股权是**重复计股**；`BRK_A` 1.2047T + `BRK_B` 1.2038T 同理（CIK 1067983，2 个 ticker）；
- **ETN 混入**（这条最要紧）：第 60/76/97 名的东财名称本身就是 ETN，SEC 的 CIK 指向发行银行：

| 名次 | 代码 | 东财名称 | 东财 `f20` | 新浪现价 | SEC CIK / 实体 | 同 CIK ticker 数 |
|---|---|---|---|---|---|---|
| 60 | `MLPR` | ETRACS Quarterly Pay 1.5X Lever… | 235.46B | 61.03 | 1114446 / **UBS AG** | **12** |
| 76 | `DGP` | 二倍做多黄金 ETN-DB | 196.28B | 105.86 | 1159508 / **Deutsche Bank AG** | **7** |
| 97 | `IFED` | ETRACS IFED Invest with the Fed | 161.82B | 41.94 | 1114446 / **UBS AG** | **12** |

  一只现价 61 美元、日成交 4 万份的 ETN 不可能有 235B「市值」⇒ 这类行的 `f20` 不是经营性公司口径。
- **但「ticker 数」不能当剔除依据**：全量分布 = 1 个 ticker **6,516** 家 / 2 个 **904** / 3 个 **371** / 4 个 **77** /
  5 个 24 / … / 最大 **45**（Bank of Montreal 的 ETN）；本轮 Top-100 里 `verify=multi_ticker` 有 34 行，
  其中 `BAC` 17 个（优先股）、`MS` 10 个、`JPM` 9 个、`WFC` 8 个、`GS`/`C` 5 个、`TMUS` 4 个、`BABA` 3 个…
  **这些都是正常公司**（优先股/多类别）。⇒ 卡 8-5 只**标注** `verify`/`sec_ticker_count`/`sec_cik`，
  不自动剔除；要「一家公司一行」用 `--dedupe cik`。


## 3. 修复后的 Top-100 真实读数（2026-12-18 05:07 UTC）
命令：`uv run python scripts/scan_us_market.py --top 100 --bars-source sina --verify sec --sleep 0.2`
（本轮东财 `kline` 8/8 限流、腾讯 `fqkline` 全部 501 ⇒ 日线全走**新浪**；排名仍是东财 `clist`）
```text
# round=1 at=2026-12-18T05:07:54Z
# 卡 8-5 美股扫描：100 个（东方财富美股列表，按总市值 f20 降序；SEC 官方代码表校验 verify=…；gex/etf/macro/funding 缺、L3=volume_profile 代理）
# 注意：待观察池，不是已验证策略（7-x 默认阈值在 BTC 1h 回测 FAIL）
  1 AAPL       NASDAQ name=苹果 mcap=4777.16B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=320193 sec_tickers=1 change=NEW
  2 GOOGL      NASDAQ name=谷歌-A mcap=3441.34B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=1652044 sec_tickers=4 change=NEW
  3 GOOG       NASDAQ name=谷歌-C mcap=3384.42B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=1652044 sec_tickers=4 change=NEW
  4 NVDA       NASDAQ name=英伟达 mcap=3306.48B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1045810 sec_tickers=1 change=NEW
  5 MSFT       NASDAQ name=微软 mcap=3261.58B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=789019 sec_tickers=1 change=NEW
  6 AMZN       NASDAQ name=亚马逊 mcap=2805.25B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1018724 sec_tickers=1 change=NEW
  7 SPCX       NASDAQ mcap=2069.89B decision=ERROR error=SnapshotValidationError: bars: SPCX 只有 131 根日线（需要 250） bars_src=sina verify=ok cik=1181412 change=NEW
  8 AVGO       NASDAQ name=博通 mcap=1861.21B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1730168 sec_tickers=1 change=NEW
  9 TSM        NYSE   name=台积电 mcap=1851.93B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=1046179 sec_tickers=2 change=NEW
 10 META       NASDAQ name=Meta Platforms Inc-A mcap=1827.23B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=1326801 sec_tickers=2 change=NEW
 11 ANT        NASDAQ mcap=1799.42B decision=ERROR error=SnapshotValidationError: bars: ANT 只有 20 根日线（需要 250） bars_src=sina verify=ok cik=2130357 change=NEW
 12 TSLA       NASDAQ name=特斯拉 mcap=1486.36B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1318605 sec_tickers=1 change=NEW
 13 LLY        NYSE   name=礼来 mcap=1246.49B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=59478 sec_tickers=1 change=NEW
 14 BRK_A      NYSE   name=伯克希尔哈撒韦-A mcap=1204.70B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=1067983 sec_tickers=2 change=NEW
 15 BRK_B      NYSE   name=伯克希尔哈撒韦-B mcap=1203.80B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=1067983 sec_tickers=2 change=NEW
 16 MU         NASDAQ name=美光科技 mcap=1101.36B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=723125 sec_tickers=1 change=NEW
 17 SKHY       NASDAQ mcap=972.95B decision=ERROR error=SnapshotValidationError: bars: SKHY 只有 112 根日线（需要 250） bars_src=sina verify=multi_ticker cik=2120882 change=NEW
 18 WMT        NASDAQ name=沃尔玛 mcap=951.17B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=104169 sec_tickers=1 change=NEW
 19 AMD        NASDAQ name=超威半导体 mcap=840.05B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=2488 sec_tickers=1 change=NEW
 20 JPM        NYSE   name=摩根大通 mcap=799.07B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=19617 sec_tickers=9 change=NEW
 21 V          NYSE   name=维萨 mcap=760.56B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1403161 sec_tickers=1 change=NEW
 22 XOM        NYSE   name=埃克森美孚 mcap=612.41B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=2115436 sec_tickers=1 change=NEW
 23 JNJ        NYSE   name=强生 mcap=608.86B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=200406 sec_tickers=1 change=NEW
 24 MA         NYSE   name=万事达 mcap=562.58B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1141391 sec_tickers=1 change=NEW
 25 ASML       NASDAQ name=阿斯麦 mcap=536.28B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=937966 sec_tickers=2 change=NEW
 26 ABBV       NYSE   name=艾伯维 mcap=503.56B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1551152 sec_tickers=1 change=NEW
 27 CSCO       NASDAQ name=思科 mcap=493.67B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=858877 sec_tickers=1 change=NEW
 28 PLTR       NASDAQ name=Palantir Technologies Inc-A mcap=469.37B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1321655 sec_tickers=1 change=NEW
 29 COST       NASDAQ name=开市客 mcap=452.52B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=909832 sec_tickers=1 change=NEW
 30 KO         NYSE   name=可口可乐 mcap=399.17B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=21344 sec_tickers=1 change=NEW
 31 PG         NYSE   name=宝洁 mcap=398.43B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=80424 sec_tickers=1 change=NEW
 32 CVX        NYSE   name=雪佛龙 mcap=386.68B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=93410 sec_tickers=1 change=NEW
 33 PANW       NASDAQ name=派拓网络 mcap=382.58B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1327567 sec_tickers=1 change=NEW
 34 ORCL       NYSE   name=甲骨文 mcap=376.77B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=1341439 sec_tickers=2 change=NEW
 35 GE         NYSE   name=GE航空航天 mcap=342.92B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=40545 sec_tickers=1 change=NEW
 36 MRK        NYSE   name=默沙东 mcap=339.93B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=310158 sec_tickers=1 change=NEW
 37 HD         NYSE   name=家得宝 mcap=329.40B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=354950 sec_tickers=1 change=NEW
 38 BAC        NYSE   name=美国银行 mcap=318.17B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=70858 sec_tickers=17 change=NEW
 39 UNH        NYSE   name=联合健康 mcap=312.86B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=731766 sec_tickers=1 change=NEW
 40 INTC       NASDAQ name=英特尔 mcap=311.41B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=50863 sec_tickers=1 change=NEW
 41 NVS        NYSE   name=诺华制药 mcap=282.73B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=1114448 sec_tickers=2 change=NEW
 42 PM         NYSE   name=菲利普莫里斯国际 mcap=278.87B decision=NO_TRADE direction=NONE reason=L3_NO_DIRECTIONAL_BIAS odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1413329 sec_tickers=1 change=NEW
 43 ANET       NYSE   name=Arista Networks Inc mcap=277.53B decision=NO_TRADE direction=NONE reason=L3_NO_DIRECTIONAL_BIAS odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1596532 sec_tickers=1 change=NEW
 44 AZN        NYSE   name=阿斯利康 mcap=272.52B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=901832 sec_tickers=1 change=NEW
 45 TXN        NASDAQ name=德州仪器 mcap=265.80B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=97476 sec_tickers=1 change=NEW
 46 RTX        NYSE   name=雷神技术 mcap=265.29B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=101829 sec_tickers=1 change=NEW
 47 SHEL       NYSE   name=壳牌 mcap=264.56B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=1306965 sec_tickers=2 change=NEW
 48 TMO        NYSE   name=赛默飞世尔科技 mcap=263.83B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=97745 sec_tickers=1 change=NEW
 49 MS         NYSE   name=摩根士丹利 mcap=262.28B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=895421 sec_tickers=10 change=NEW
 50 CAT        NYSE   name=卡特彼勒 mcap=260.66B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=18230 sec_tickers=1 change=NEW
 51 HSBC       NYSE   name=汇丰控股 mcap=259.02B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=1089113 sec_tickers=2 change=NEW
 52 AMAT       NASDAQ name=应用材料 mcap=257.05B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=6951 sec_tickers=1 change=NEW
 53 IBM        NYSE   name=IBM国际商业机器 mcap=255.96B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=51143 sec_tickers=1 change=NEW
 54 AMGN       NASDAQ name=安进 mcap=255.28B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=318154 sec_tickers=1 change=NEW
 55 LRCX       NASDAQ name=拉姆研究 mcap=249.40B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=707549 sec_tickers=1 change=NEW
 56 CRWD       NASDAQ name=CrowdStrike Holdings Inc-A mcap=248.48B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1535527 sec_tickers=1 change=NEW
 57 NFLX       NASDAQ name=奈飞 mcap=248.35B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1065280 sec_tickers=1 change=NEW
 58 RY         NYSE   name=加拿大皇家银行 mcap=245.83B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=1000275 sec_tickers=2 change=NEW
 59 TM         NYSE   name=丰田汽车(ADR) mcap=238.34B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=1094517 sec_tickers=2 change=NEW
 60 MLPR       AMEX   name=ETRACS Quarterly Pay 1.5X Lever mcap=235.46B decision=TRADE direction=LONG reason=- odds=11.888 rr=1.52 fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=1114446 sec_tickers=12 change=NEW
 61 GS         NYSE   name=高盛 mcap=234.93B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=886982 sec_tickers=5 change=NEW
 62 WFC        NYSE   name=富国银行 mcap=230.99B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=72971 sec_tickers=8 change=NEW
 63 SAP        NYSE   name=思爱普 mcap=226.26B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=1000184 sec_tickers=2 change=NEW
 64 LIN        NASDAQ name=Linde plc mcap=225.98B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1707925 sec_tickers=1 change=NEW
 65 DELL       NYSE   name=戴尔科技 mcap=218.09B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1571996 sec_tickers=1 change=NEW
 66 DIS        NYSE   name=迪士尼 mcap=215.84B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1744489 sec_tickers=1 change=NEW
 67 SHOP       NASDAQ name=Shopify Inc-A mcap=214.37B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1594805 sec_tickers=1 change=NEW
 68 GEV        NYSE   name=GE Vernova Inc mcap=213.12B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1996810 sec_tickers=1 change=NEW
 69 MUFG       NYSE   name=三菱日联金融 mcap=210.53B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=67088 sec_tickers=2 change=NEW
 70 BABA       NYSE   name=阿里巴巴 mcap=208.07B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=1577552 sec_tickers=3 change=NEW
 71 ARM        NASDAQ name=Arm Holdings plc ADR mcap=206.08B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1973239 sec_tickers=1 change=NEW
 72 VZ         NYSE   name=威瑞森通讯(Verizon) mcap=200.89B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=732712 sec_tickers=1 change=NEW
 73 AXP        NYSE   name=美国运通 mcap=199.90B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=4962 sec_tickers=1 change=NEW
 74 MCD        NYSE   name=麦当劳 mcap=197.39B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=63908 sec_tickers=1 change=NEW
 75 KLAC       NASDAQ name=科磊 mcap=197.14B decision=NO_TRADE direction=NONE reason=L3_NO_DIRECTIONAL_BIAS odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=319201 sec_tickers=1 change=NEW
 76 DGP        AMEX   name=二倍做多黄金ETN-DB mcap=196.28B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=1159508 sec_tickers=7 change=NEW
 77 GILD       NASDAQ name=吉利德科学 mcap=191.71B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=882095 sec_tickers=1 change=NEW
 78 APH        NYSE   name=安费诺 mcap=191.12B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=820313 sec_tickers=1 change=NEW
 79 KOF        NYSE   name=可口可乐凡萨瓶装 mcap=188.20B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=910631 sec_tickers=2 change=NEW
 80 PEP        NASDAQ name=百事 mcap=188.12B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=77476 sec_tickers=1 change=NEW
 81 BHP        NYSE   name=必和必拓(ADR) mcap=187.15B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=811809 sec_tickers=2 change=NEW
 82 WELL       NYSE   name=Welltower Inc mcap=186.67B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=766704 sec_tickers=1 change=NEW
 83 QCOM       NASDAQ name=高通 mcap=179.77B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=804328 sec_tickers=1 change=NEW
 84 ABT        NYSE   name=雅培 mcap=179.59B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1800 sec_tickers=1 change=NEW
 85 C          NYSE   name=花旗集团 mcap=179.21B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=831001 sec_tickers=5 change=NEW
 86 WMB        NYSE   name=威廉姆斯 mcap=178.72B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=107263 sec_tickers=1 change=NEW
 87 TTE        NYSE   name=道达尔 mcap=178.45B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=879764 sec_tickers=1 change=NEW
 88 NVO        NYSE   name=诺和诺德 mcap=177.04B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=353278 sec_tickers=2 change=NEW
 89 ADI        NASDAQ name=亚德诺 mcap=175.14B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=6281 sec_tickers=1 change=NEW
 90 TD         NYSE   name=道明银行 mcap=173.81B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=947263 sec_tickers=2 change=NEW
 91 NEE        NYSE   name=新纪元能源 mcap=170.57B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=753308 sec_tickers=7 change=NEW
 92 BLK        NYSE   name=贝莱德 mcap=168.79B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=2012383 sec_tickers=1 change=NEW
 93 TMUS       NASDAQ name=T-Mobile US Inc mcap=165.75B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=1283699 sec_tickers=4 change=NEW
 94 UNP        NYSE   name=联合太平洋 mcap=165.67B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=100885 sec_tickers=1 change=NEW
 95 DE         NYSE   name=迪尔 mcap=165.41B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=315189 sec_tickers=1 change=NEW
 96 DHR        NYSE   name=丹纳赫 mcap=164.74B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=313616 sec_tickers=1 change=NEW
 97 IFED       AMEX   name=ETRACS IFED Invest with the Fed mcap=161.82B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=1114446 sec_tickers=12 change=NEW
 98 SCHW       NYSE   name=嘉信理财 mcap=158.72B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=316709 sec_tickers=3 change=NEW
 99 SAN        NYSE   name=桑坦德银行 mcap=156.74B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=891478 sec_tickers=2 change=NEW
100 MRVL       NASDAQ name=迈威尔科技 mcap=155.16B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1835632 sec_tickers=1 change=NEW
# scanned=100 ok=97 error=3 trade=1 round=1 changed=100
```

读法（如实）：`scanned=100 ok=97 error=3 trade=1`；决策分布 = `NO_TRADE` 37 / `WAIT_CONFIRMATION` 59 / `ERROR` 3 / `TRADE` 1；`verify` 分布 = `ok` 66 / `multi_ticker` 34（无 `not_found`、无 `unavailable`）；ERROR 的 3 只是上市不足 250 根的次新股（SPCX 131 根、ANT 20 根、SKHY 112 根）。对照卡 8-4：当时 `ok=92 error=8`（BRK_A/BRK_B 与 3 只 AMEX 取不到日线），本轮新浪源把它们全补齐。

**必须点名的风险**：第 60 名 `MLPR` 在东财名称就是 `ETRACS Quarterly Pay 1.5X Lever…`（UBS 的 ETN，`verify=multi_ticker`、`sec_cik=1114446`、`sec_tickers=12`），本轮它给出了 `decision=TRADE direction=LONG odds=11.888 rr=1.52`。这说明「ETN 混进市值榜」不只是好看不好看的问题——它会**真的产出一条看起来可交易的信号**。本项目**不**自动剔除（理由见 §2 末：ticker 数无法区分 ETN 与优先股/多类别），使用清单时必须先看 `verify=` / `sec_tickers=`，或用 `--dedupe cik` + 人工核对发行人。

## 4. `--dedupe cik` 去重后的清单（同一发行人只留市值最大的一行）
命令：`uv run python scripts/scan_us_market.py --top 100 --bars-source sina --verify sec --dedupe cik --sleep 0.2`
```text
# round=1 at=2026-12-18T05:09:07Z
# 卡 8-5 美股扫描：97 个（东方财富美股列表，按总市值 f20 降序；SEC 官方代码表校验 verify=…；gex/etf/macro/funding 缺、L3=volume_profile 代理）
# 注意：待观察池，不是已验证策略（7-x 默认阈值在 BTC 1h 回测 FAIL）
  1 AAPL       NASDAQ name=苹果 mcap=4777.16B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=320193 sec_tickers=1 change=NEW
  2 GOOGL      NASDAQ name=谷歌-A mcap=3441.34B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=1652044 sec_tickers=4 change=NEW
  3 NVDA       NASDAQ name=英伟达 mcap=3306.48B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1045810 sec_tickers=1 change=NEW
  4 MSFT       NASDAQ name=微软 mcap=3261.58B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=789019 sec_tickers=1 change=NEW
  5 AMZN       NASDAQ name=亚马逊 mcap=2805.25B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1018724 sec_tickers=1 change=NEW
  6 SPCX       NASDAQ mcap=2069.89B decision=ERROR error=SnapshotValidationError: bars: SPCX 只有 131 根日线（需要 250） bars_src=sina verify=ok cik=1181412 change=NEW
  7 AVGO       NASDAQ name=博通 mcap=1861.21B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1730168 sec_tickers=1 change=NEW
  8 TSM        NYSE   name=台积电 mcap=1851.93B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=1046179 sec_tickers=2 change=NEW
  9 META       NASDAQ name=Meta Platforms Inc-A mcap=1827.23B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=1326801 sec_tickers=2 change=NEW
 10 ANT        NASDAQ mcap=1799.42B decision=ERROR error=SnapshotValidationError: bars: ANT 只有 20 根日线（需要 250） bars_src=sina verify=ok cik=2130357 change=NEW
 11 TSLA       NASDAQ name=特斯拉 mcap=1486.36B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1318605 sec_tickers=1 change=NEW
 12 LLY        NYSE   name=礼来 mcap=1246.49B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=59478 sec_tickers=1 change=NEW
 13 BRK_A      NYSE   name=伯克希尔哈撒韦-A mcap=1204.70B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=1067983 sec_tickers=2 change=NEW
 14 MU         NASDAQ name=美光科技 mcap=1101.36B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=723125 sec_tickers=1 change=NEW
 15 SKHY       NASDAQ mcap=972.95B decision=ERROR error=SnapshotValidationError: bars: SKHY 只有 112 根日线（需要 250） bars_src=sina verify=multi_ticker cik=2120882 change=NEW
 16 WMT        NASDAQ name=沃尔玛 mcap=951.17B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=104169 sec_tickers=1 change=NEW
 17 AMD        NASDAQ name=超威半导体 mcap=840.05B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=2488 sec_tickers=1 change=NEW
 18 JPM        NYSE   name=摩根大通 mcap=799.07B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=19617 sec_tickers=9 change=NEW
 19 V          NYSE   name=维萨 mcap=760.56B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1403161 sec_tickers=1 change=NEW
 20 XOM        NYSE   name=埃克森美孚 mcap=612.41B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=2115436 sec_tickers=1 change=NEW
 21 JNJ        NYSE   name=强生 mcap=608.86B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=200406 sec_tickers=1 change=NEW
 22 MA         NYSE   name=万事达 mcap=562.58B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1141391 sec_tickers=1 change=NEW
 23 ASML       NASDAQ name=阿斯麦 mcap=536.28B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=937966 sec_tickers=2 change=NEW
 24 ABBV       NYSE   name=艾伯维 mcap=503.56B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1551152 sec_tickers=1 change=NEW
 25 CSCO       NASDAQ name=思科 mcap=493.67B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=858877 sec_tickers=1 change=NEW
 26 PLTR       NASDAQ name=Palantir Technologies Inc-A mcap=469.37B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1321655 sec_tickers=1 change=NEW
 27 COST       NASDAQ name=开市客 mcap=452.52B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=909832 sec_tickers=1 change=NEW
 28 KO         NYSE   name=可口可乐 mcap=399.17B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=21344 sec_tickers=1 change=NEW
 29 PG         NYSE   name=宝洁 mcap=398.43B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=80424 sec_tickers=1 change=NEW
 30 CVX        NYSE   name=雪佛龙 mcap=386.68B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=93410 sec_tickers=1 change=NEW
 31 PANW       NASDAQ name=派拓网络 mcap=382.58B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1327567 sec_tickers=1 change=NEW
 32 ORCL       NYSE   name=甲骨文 mcap=376.77B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=1341439 sec_tickers=2 change=NEW
 33 GE         NYSE   name=GE航空航天 mcap=342.92B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=40545 sec_tickers=1 change=NEW
 34 MRK        NYSE   name=默沙东 mcap=339.93B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=310158 sec_tickers=1 change=NEW
 35 HD         NYSE   name=家得宝 mcap=329.40B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=354950 sec_tickers=1 change=NEW
 36 BAC        NYSE   name=美国银行 mcap=318.17B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=70858 sec_tickers=17 change=NEW
 37 UNH        NYSE   name=联合健康 mcap=312.86B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=731766 sec_tickers=1 change=NEW
 38 INTC       NASDAQ name=英特尔 mcap=311.41B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=50863 sec_tickers=1 change=NEW
 39 NVS        NYSE   name=诺华制药 mcap=282.73B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=1114448 sec_tickers=2 change=NEW
 40 PM         NYSE   name=菲利普莫里斯国际 mcap=278.87B decision=NO_TRADE direction=NONE reason=L3_NO_DIRECTIONAL_BIAS odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1413329 sec_tickers=1 change=NEW
 41 ANET       NYSE   name=Arista Networks Inc mcap=277.53B decision=NO_TRADE direction=NONE reason=L3_NO_DIRECTIONAL_BIAS odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1596532 sec_tickers=1 change=NEW
 42 AZN        NYSE   name=阿斯利康 mcap=272.52B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=901832 sec_tickers=1 change=NEW
 43 TXN        NASDAQ name=德州仪器 mcap=265.80B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=97476 sec_tickers=1 change=NEW
 44 RTX        NYSE   name=雷神技术 mcap=265.29B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=101829 sec_tickers=1 change=NEW
 45 SHEL       NYSE   name=壳牌 mcap=264.56B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=1306965 sec_tickers=2 change=NEW
 46 TMO        NYSE   name=赛默飞世尔科技 mcap=263.83B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=97745 sec_tickers=1 change=NEW
 47 MS         NYSE   name=摩根士丹利 mcap=262.28B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=895421 sec_tickers=10 change=NEW
 48 CAT        NYSE   name=卡特彼勒 mcap=260.66B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=18230 sec_tickers=1 change=NEW
 49 HSBC       NYSE   name=汇丰控股 mcap=259.02B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=1089113 sec_tickers=2 change=NEW
 50 AMAT       NASDAQ name=应用材料 mcap=257.05B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=6951 sec_tickers=1 change=NEW
 51 IBM        NYSE   name=IBM国际商业机器 mcap=255.96B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=51143 sec_tickers=1 change=NEW
 52 AMGN       NASDAQ name=安进 mcap=255.28B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=318154 sec_tickers=1 change=NEW
 53 LRCX       NASDAQ name=拉姆研究 mcap=249.40B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=707549 sec_tickers=1 change=NEW
 54 CRWD       NASDAQ name=CrowdStrike Holdings Inc-A mcap=248.48B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1535527 sec_tickers=1 change=NEW
 55 NFLX       NASDAQ name=奈飞 mcap=248.35B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1065280 sec_tickers=1 change=NEW
 56 RY         NYSE   name=加拿大皇家银行 mcap=245.83B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=1000275 sec_tickers=2 change=NEW
 57 TM         NYSE   name=丰田汽车(ADR) mcap=238.34B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=1094517 sec_tickers=2 change=NEW
 58 MLPR       AMEX   name=ETRACS Quarterly Pay 1.5X Lever mcap=235.46B decision=TRADE direction=LONG reason=- odds=11.888 rr=1.52 fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=1114446 sec_tickers=12 change=NEW
 59 GS         NYSE   name=高盛 mcap=234.93B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=886982 sec_tickers=5 change=NEW
 60 WFC        NYSE   name=富国银行 mcap=230.99B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=72971 sec_tickers=8 change=NEW
 61 SAP        NYSE   name=思爱普 mcap=226.26B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=1000184 sec_tickers=2 change=NEW
 62 LIN        NASDAQ name=Linde plc mcap=225.98B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1707925 sec_tickers=1 change=NEW
 63 DELL       NYSE   name=戴尔科技 mcap=218.09B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1571996 sec_tickers=1 change=NEW
 64 DIS        NYSE   name=迪士尼 mcap=215.84B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1744489 sec_tickers=1 change=NEW
 65 SHOP       NASDAQ name=Shopify Inc-A mcap=214.37B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1594805 sec_tickers=1 change=NEW
 66 GEV        NYSE   name=GE Vernova Inc mcap=213.12B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1996810 sec_tickers=1 change=NEW
 67 MUFG       NYSE   name=三菱日联金融 mcap=210.53B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=67088 sec_tickers=2 change=NEW
 68 BABA       NYSE   name=阿里巴巴 mcap=208.07B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=1577552 sec_tickers=3 change=NEW
 69 ARM        NASDAQ name=Arm Holdings plc ADR mcap=206.08B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1973239 sec_tickers=1 change=NEW
 70 VZ         NYSE   name=威瑞森通讯(Verizon) mcap=200.89B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=732712 sec_tickers=1 change=NEW
 71 AXP        NYSE   name=美国运通 mcap=199.90B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=4962 sec_tickers=1 change=NEW
 72 MCD        NYSE   name=麦当劳 mcap=197.39B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=63908 sec_tickers=1 change=NEW
 73 KLAC       NASDAQ name=科磊 mcap=197.14B decision=NO_TRADE direction=NONE reason=L3_NO_DIRECTIONAL_BIAS odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=319201 sec_tickers=1 change=NEW
 74 DGP        AMEX   name=二倍做多黄金ETN-DB mcap=196.28B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=1159508 sec_tickers=7 change=NEW
 75 GILD       NASDAQ name=吉利德科学 mcap=191.71B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=882095 sec_tickers=1 change=NEW
 76 APH        NYSE   name=安费诺 mcap=191.12B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=820313 sec_tickers=1 change=NEW
 77 KOF        NYSE   name=可口可乐凡萨瓶装 mcap=188.20B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=910631 sec_tickers=2 change=NEW
 78 PEP        NASDAQ name=百事 mcap=188.12B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=77476 sec_tickers=1 change=NEW
 79 BHP        NYSE   name=必和必拓(ADR) mcap=187.15B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=811809 sec_tickers=2 change=NEW
 80 WELL       NYSE   name=Welltower Inc mcap=186.67B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=766704 sec_tickers=1 change=NEW
 81 QCOM       NASDAQ name=高通 mcap=179.77B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=804328 sec_tickers=1 change=NEW
 82 ABT        NYSE   name=雅培 mcap=179.59B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1800 sec_tickers=1 change=NEW
 83 C          NYSE   name=花旗集团 mcap=179.21B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=831001 sec_tickers=5 change=NEW
 84 WMB        NYSE   name=威廉姆斯 mcap=178.72B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=107263 sec_tickers=1 change=NEW
 85 TTE        NYSE   name=道达尔 mcap=178.45B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=879764 sec_tickers=1 change=NEW
 86 NVO        NYSE   name=诺和诺德 mcap=177.04B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=353278 sec_tickers=2 change=NEW
 87 ADI        NASDAQ name=亚德诺 mcap=175.14B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=6281 sec_tickers=1 change=NEW
 88 TD         NYSE   name=道明银行 mcap=173.81B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=947263 sec_tickers=2 change=NEW
 89 NEE        NYSE   name=新纪元能源 mcap=170.57B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=753308 sec_tickers=7 change=NEW
 90 BLK        NYSE   name=贝莱德 mcap=168.79B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=2012383 sec_tickers=1 change=NEW
 91 TMUS       NASDAQ name=T-Mobile US Inc mcap=165.75B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=1283699 sec_tickers=4 change=NEW
 92 UNP        NYSE   name=联合太平洋 mcap=165.67B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=100885 sec_tickers=1 change=NEW
 93 DE         NYSE   name=迪尔 mcap=165.41B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=315189 sec_tickers=1 change=NEW
 94 DHR        NYSE   name=丹纳赫 mcap=164.74B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=313616 sec_tickers=1 change=NEW
 95 SCHW       NYSE   name=嘉信理财 mcap=158.72B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=316709 sec_tickers=3 change=NEW
 96 SAN        NYSE   name=桑坦德银行 mcap=156.74B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=multi_ticker cik=891478 sec_tickers=2 change=NEW
 97 MRVL       NASDAQ name=迈威尔科技 mcap=155.16B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) gex=n/a etf=n/a macro=n/a funding=n/a bars_src=sina verify=ok cik=1835632 sec_tickers=1 change=NEW
# scanned=97 ok=94 error=3 trade=1 round=1 changed=97
```

去重后 `scanned=97 ok=94 error=3 trade=1`：`verify` 分布 = `ok` 66 / `multi_ticker` 31；`decision` 分布 = `NO_TRADE` 36 / `WAIT_CONFIRMATION` 57 / `ERROR` 3 / `TRADE` 1。少掉的 3 行正是同一 CIK 的第二条线：`GOOG`（Alphabet 1652044）、`BRK_B`（Berkshire 1067983）、`IFED`（UBS 1114446，被同为 UBS 但市值更大的 `MLPR` 合并）。
注意：`--dedupe cik` 只保证**同 CIK 一行**；`MLPR`（UBS 1114446）与 `DGP`（DB 1159508）仍是各自 CIK 唯一上榜的 ticker，**不会被去重消掉**——而且 `MLPR` 去重后仍 `decision=TRADE`（第 58 名）⇒ 仍需按 `verify=` / `sec_tickers=` 人工判读。

## 5. 局限（照实写）

- **ADR 不识别**：SEC 代码表没有国别字段，`TSM`/`ASML`/`NVS`/`SHEL`/`HSBC`/`SAP`/`TM`/`BABA`/`MUFG`/`RY`/`TD`/`SAN`/`TTE`/`KOF`/`BHP`/`NVO`/`AZN` 等外国公司 ADR 仍在榜；
  要判定得逐个 CIK 打 `submissions`（100 次请求）⇒ 本卡不做，写进限制。
- **ETN 只标注不剔除**：`MLPR`/`IFED`（UBS AG 1114446）、`DGP`（Deutsche Bank 1159508）的 `f20` 明显不是公司市值；
  但「同 CIK ticker 数」分不开 ETN 与多类别/优先股（实测 Alphabet 4、BAC 17、Bank of Montreal 45），
  所以 `--verify sec` 只给 `verify=multi_ticker` + `sec_ticker_count`，不做自动剔除（要严格清单需人工复核发行人）。
- **次新股无解**：`SPCX`（131 根）、`SKHY`（112 根）、`ANT`（20 根）不足 `MIN_BARS=200`（`volume_profile` 要 168 根回看）
  ⇒ 如实 `decision=ERROR`，不拿短样本硬跑。
- **新浪源代价**：返回**全历史**（AAPL 10,098 根 ≈ 945 KB），100 只一轮 ≈ 数十 MB；默认缓存关闭（`cache_ttl_s=0`），需要时按需开 TTL。
  符号规则是「下划线 → 点号」（`BRK_A` → `BRK.A`），与 SEC 的「下划线 → 连字符」（`BRK_A` → `BRK-A`）**不同**，两套映射都在代码里钉了单测。
- **东财 / 腾讯都不稳**：本轮东财 `kline` 8/8 断连（排名 `clist` 仍通）、腾讯 `fqkline` 全部 501；三源都在时 `auto` 仍会先打东财（慢），
  限流期请显式 `--bars-source sina`。
- **SEC 帧覆盖不全**：`dei/EntityCommonStockSharesOutstanding` 只在被 `fetch_shares_outstanding` 用到时才算抽查；
  实测 4,226 家里 Top-25 有 10 家为空（多类别 / 报告期不落窗口）⇒ 不能拿它当市值主数据，只能校验。
- **仍是待观察池**：引擎缺 `gex`/`etf`/`macro`/`funding`，`fuel=volume_profile(proxy)`；默认阈值在 BTC 1h 回测 FAIL（PF 1.17）
  ⇒ 本报告不构成任何买卖建议。

