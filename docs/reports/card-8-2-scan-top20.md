# 卡 8-2 · Binance 现货「市值 Top-20」多空结构快照（2026-12-18）

- **排名源**：CoinLore `api.coinlore.net/api/tickers/`（免 key，`market_cap_usd` 降序）
  —— 本机实测：CoinGecko `ConnectTimeout`、CoinCap DNS 失败、CryptoCompare 401 要 key，只有 CoinLore 可通；
- **过滤**：剔除稳定币（USDT/USDC/USDe/DAI…）+ 包装/质押重复品（WBTC/WETH/STETH…）+ **Binance 现货没有 `<SYM>USDT` 的**（如 XMR）；
- **判定**：每个 symbol 取最近 200 根 1h → `build_engine_inputs(zones_from_bars=True)[-1]` → `run_pipeline`
  （参数 = 卡 8-1 的 `spot_params`：`fuel_source=volume_profile`、2% 止损、3x）；
- **缺数据如实标注**：`funding=n/a`（fapi 不可达）、`macro=n/a`（无 FRED key）、`fuel=volume_profile(proxy)`；
- ⚠️ **这是观察清单，不是已验证策略**：卡 7-5~7-10 已证明默认阈值在 BTC 1h 回测上是 FAIL（PF 1.17）。

## 扫描输出（原样贴入，2026-12-18 08:14 UTC）

```
# 卡 8-2 扫描：20 个（按 CoinLore 市值降序；funding/macro 缺、L3=volume_profile 代理）
# 注意：结构快照，不是已验证策略（7-x 默认阈值在 BTC 1h 回测 FAIL）
 1 BTCUSDT      mcap=901.57B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a
 2 ETHUSDT      mcap=177.32B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a
 3 BNBUSDT      mcap=60.97B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a
 4 XRPUSDT      mcap=45.94B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a
 5 SOLUSDT      mcap=30.69B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a
 6 TRXUSDT      mcap=26.46B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a
 7 HYPEUSDT     mcap=21.06B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a
 8 ZECUSDT      mcap=10.72B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a
 9 DOGEUSDT     mcap=7.74B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a
10 LINKUSDT     mcap=5.10B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a
11 ADAUSDT      mcap=4.59B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a
12 XLMUSDT      mcap=3.88B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a
13 BCHUSDT      mcap=3.61B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a
14 LTCUSDT      mcap=3.13B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a
15 NEARUSDT     mcap=2.81B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a
16 UNIUSDT      mcap=2.53B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a
17 AVAXUSDT     mcap=2.52B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a
18 HBARUSDT     mcap=2.01B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a
19 SUIUSDT      mcap=2.01B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a
20 SHIBUSDT     mcap=1.89B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a
# scanned=20 ok=20 error=0 trade=0
```

## 读法

- **0 个 `decision=TRADE`**：20 个里 **14 个 `WAIT_CONFIRMATION`（`L6_NOT_CONFIRMED`）**、**6 个 `NO_TRADE`（`L5_ODDS_BELOW_THRESHOLD`）**。
  也就是说：**L5 赔率门槛**挡掉 6 个、**L6 量能确认**挂起 14 个 —— 当前没有任何一个满足「既过赔率门槛又放量确认」。
- `L6_NOT_CONFIRMED` 占大头是**结构性的**：L6 要求「最后一根 1h 量能 ≥ 基线均量 × 1.5」+ 回踩不破；
  任何**单个时点**的快照里，大多数币的最后一根 K 线不会刚好放量 1.5×。所以这份清单的回答是：
  **"今天 08:14 UTC 这个时点，Top-20 里没有可做的"**，不是"这些币都不行"。
- `odds=- / rr=-`：这些行都是**早退**（没走到 L5/L8 填 reasoning 的步骤），所以赔率/赔率比为空；
  要走完到 `TRADE` 才会有 `odds`/`rr` 数值。
- XMR（CoinLore 市值第 10）已被正确剔除：Binance `exchangeInfo` 里 `XMRUSDT` 是 `BREAK`（停牌、klines 停在 2024-02）
  —— 第一版用 `ticker/24hr` 的 symbol 列表过滤时它漏了进来、变成一条 `ERROR` 行，已改成 `exchangeInfo.status=TRADING`。
- 局限（照实写）：`funding=n/a`（fapi 不可达）、`macro=n/a`（无 FRED key）、`fuel=volume_profile(proxy)`（非真清算热图）
  ⇒ 扫描用的是**只剩价格结构**的半套引擎（L0.5/L3 代理/L5/L6/L7/L8），结论只能当"待观察池"，不能直接下手。
