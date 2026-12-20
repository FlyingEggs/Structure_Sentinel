# 每日分析与策略日报 · 2026-12-20

- 生成时间（UTC）：2026-12-20T03:26:22Z

## 一、结构快照（引擎十层）

### 1) 加密 Top-10（CoinLore 市值 → Binance 现货）

| # | 标的 | 决策 | 方向 | 原因 | odds | rr | 市值 | 错误 |
|---|---|---|---|---|---|---|---|---|
| 1 | BTCUSDT | NO_TRADE | NONE | L5_ODDS_BELOW_THRESHOLD | - | - | mcap=925.36B | - |
| 2 | ETHUSDT | WAIT_CONFIRMATION | NONE | L6_NOT_CONFIRMED | - | - | mcap=188.53B | - |
| 3 | BNBUSDT | WAIT_CONFIRMATION | NONE | L6_NOT_CONFIRMED | - | - | mcap=62.39B | - |
| 4 | XRPUSDT | WAIT_CONFIRMATION | NONE | L6_NOT_CONFIRMED | - | - | mcap=46.58B | - |
| 5 | SOLUSDT | WAIT_CONFIRMATION | NONE | L6_NOT_CONFIRMED | - | - | mcap=32.10B | - |
| 6 | TRXUSDT | NO_TRADE | NONE | L5_ODDS_BELOW_THRESHOLD | - | - | mcap=26.65B | - |
| 7 | HYPEUSDT | WAIT_CONFIRMATION | NONE | L6_NOT_CONFIRMED | - | - | mcap=21.92B | - |
| 8 | ZECUSDT | WAIT_CONFIRMATION | NONE | L6_NOT_CONFIRMED | - | - | mcap=10.73B | - |
| 9 | DOGEUSDT | NO_TRADE | NONE | L5_ODDS_BELOW_THRESHOLD | - | - | mcap=8.25B | - |
| 10 | LINKUSDT | WAIT_CONFIRMATION | NONE | L6_NOT_CONFIRMED | - | - | mcap=5.29B | - |
- scanned=10 ok=10 error=0 trade=0

### 2) 美股 Top-20（东财市值榜 → 日线）

| # | 标的 | 决策 | 方向 | 原因 | odds | rr | 市值 | 错误 |
|---|---|---|---|---|---|---|---|---|
| 1 | AAPL | NO_TRADE | NONE | L5_ODDS_BELOW_THRESHOLD | - | - | mcap=4908.39B | - |
| 2 | GOOGL | NO_TRADE | NONE | L5_ODDS_BELOW_THRESHOLD | - | - | mcap=3472.93B | - |
| 3 | GOOG | NO_TRADE | NONE | L5_ODDS_BELOW_THRESHOLD | - | - | mcap=3425.23B | - |
| 4 | NVDA | WAIT_CONFIRMATION | NONE | L6_NOT_CONFIRMED | - | - | mcap=3389.28B | - |
| 5 | MSFT | WAIT_CONFIRMATION | NONE | L6_NOT_CONFIRMED | - | - | mcap=3357.75B | - |
| 6 | AMZN | WAIT_CONFIRMATION | NONE | L6_NOT_CONFIRMED | - | - | mcap=2858.78B | - |
| 7 | SPCX | ERROR | - | - | - | - | mcap=2091.48B | SnapshotValidationError: bars: SPCX 只有 132 根日线（需要 250） |
| 8 | ANT | ERROR | - | - | - | - | mcap=2029.35B | SnapshotValidationError: bars: ANT 只有 21 根日线（需要 250） |
| 9 | AVGO | WAIT_CONFIRMATION | NONE | L6_NOT_CONFIRMED | - | - | mcap=1870.77B | - |
| 10 | META | NO_TRADE | NONE | L5_ODDS_BELOW_THRESHOLD | - | - | mcap=1849.72B | - |
| 11 | TSM | WAIT_CONFIRMATION | NONE | L6_NOT_CONFIRMED | - | - | mcap=1841.51B | - |
| 12 | TSLA | WAIT_CONFIRMATION | NONE | L6_NOT_CONFIRMED | - | - | mcap=1554.74B | - |
| 13 | LLY | TRADE | SHORT | - | 5.236 | 1.77 | mcap=1237.08B | - |
| 14 | BRK_B | NO_TRADE | NONE | L5_ODDS_BELOW_THRESHOLD | - | - | mcap=1224.08B | - |
| 15 | BRK_A | NO_TRADE | NONE | L5_ODDS_BELOW_THRESHOLD | - | - | mcap=1222.64B | - |
| 16 | WMT | WAIT_CONFIRMATION | NONE | L6_NOT_CONFIRMED | - | - | mcap=964.31B | - |
| 17 | SKHY | ERROR | - | - | - | - | mcap=940.52B | SnapshotValidationError: bars: SKHY 只有 114 根日线（需要 250） |
| 18 | MU | TRADE | LONG | - | 157.941 | 2.80 | mcap=911.73B | - |
| 19 | AMD | WAIT_CONFIRMATION | NONE | L6_NOT_CONFIRMED | - | - | mcap=849.43B | - |
| 20 | JPM | NO_TRADE | NONE | L5_ODDS_BELOW_THRESHOLD | - | - | mcap=807.92B | - |
- scanned=20 ok=17 error=3 trade=2

## 二、日线波段 setup（卡 9-15）

| 组 | 标的 | n | close | SMA20 | SMA50 | SMA200 | RSI14 | RSI2 | ATR% | 量比 | BBW分位 | 命中 | 错误 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| CRYPTO | BTCUSDT | 400 | 47076.7 | 48607.48 | 60294.73 | 68956.20 | 60.9 | 100.0 | 5.57 | 0.39 | 95.3 | RSI2_REVERSION/SHORT | - |
| CRYPTO | ETHUSDT | 400 | 1564.01 | 1481.01 | 1753.99 | 2041.15 | 69.4 | 100.0 | 5.92 | 0.56 | 78.7 | TREND_PULLBACK/SHORT; RSI2_REVERSION/SHORT | - |
| CRYPTO | PAXGUSDT | 400 | 3636.89 | 3691.43 | 3769.03 | 4109.49 | 39.6 | 6.7 | 1.91 | 0.19 | 28.2 | - | - |
| CRYPTO | XAUTUSDT | 269 | 3643.14 | 3692.51 | 3767.00 | 4104.63 | 40.3 | 7.7 | 1.89 | 0.19 | 35.7 | - | - |
| CRYPTO | NVDABUSDT | 192 | 140.61 | 135.28 | 154.22 | - | 54.9 | 90.3 | 5.90 | 0.10 | 86.0 | TREND_PULLBACK/SHORT | - |
| CRYPTO | TSLABUSDT | 192 | 393.45 | 382.19 | 381.52 | - | 43.9 | 100.0 | 4.17 | 0.11 | 89.5 | - | - |
| CRYPTO | AAPLBUSDT | 144 | 340.42 | 342.70 | 347.17 | - | 43.1 | 100.0 | 1.77 | 0.52 | 96.0 | - | - |
| CRYPTO | MSFTBUSDT | 173 | 455.41 | 451.51 | 489.23 | - | 53.9 | 100.0 | 2.63 | 0.15 | 80.4 | TREND_PULLBACK/SHORT | - |
| CRYPTO | MSTRBUSDT | 180 | 62.22 | 65.04 | 89.54 | - | 56.3 | 100.0 | 8.25 | 0.23 | 90.0 | - | - |
| CRYPTO | COINBUSDT | 166 | 96.54 | 96.93 | 112.35 | - | 60.4 | 100.0 | 6.64 | 0.13 | 67.8 | TREND_PULLBACK/SHORT | - |
| US_STOCK | AAPL | 400 | 337.76 | 344.90 | 345.49 | 310.65 | 35.2 | 100.0 | 2.00 | 2.96 | 65.3 | - | - |
| US_STOCK | GOOGL | 400 | 282.49 | 279.58 | 297.49 | 334.19 | 40.5 | 100.0 | 3.01 | 1.55 | 66.1 | RSI2_REVERSION/SHORT | - |
| US_STOCK | GOOG | 400 | 278.61 | 276.17 | 294.44 | 331.70 | 40.1 | 100.0 | 2.96 | 1.98 | 66.3 | RSI2_REVERSION/SHORT | - |
| US_STOCK | NVDA | 400 | 141.22 | 139.40 | 174.14 | 198.93 | 42.3 | 100.0 | 5.53 | 1.14 | 96.1 | RSI2_REVERSION/SHORT | - |
| US_STOCK | MSFT | 400 | 452.15 | 462.56 | 501.83 | 449.39 | 38.4 | 100.0 | 3.35 | 2.09 | 86.6 | - | - |
| US_STOCK | AMZN | 400 | 264.38 | 255.14 | 256.59 | 249.71 | 56.0 | 100.0 | 2.78 | 1.98 | 28.4 | - | - |
| US_STOCK | AVGO | 400 | 391.05 | 332.55 | 334.77 | 368.24 | 73.4 | 100.0 | 4.69 | 2.64 | 93.7 | DONCHIAN_BREAKOUT/LONG | - |
| US_STOCK | TSM | 400 | 355.06 | 346.86 | 383.40 | 401.85 | 46.5 | 92.2 | 4.02 | 0.79 | 89.5 | TREND_PULLBACK/SHORT; RSI2_REVERSION/SHORT | - |
| US_STOCK | META | 400 | 712.46 | 643.91 | 649.70 | 628.06 | 69.2 | 100.0 | 3.61 | 1.24 | 78.7 | DONCHIAN_BREAKOUT/LONG | - |
| US_STOCK | TSLA | 400 | 393.33 | 381.74 | 381.61 | 379.07 | 42.6 | 100.0 | 4.59 | 1.53 | 92.1 | - | - |
| FUTURES | RB | 400 | 2947 | 3014.65 | 3028.44 | 3096.70 | 21.7 | 23.1 | 0.86 | 0.99 | 77.1 | - | - |
| FUTURES | M | 400 | 2902 | 3057.30 | 3136.36 | 3098.72 | 20.8 | 100.0 | 1.89 | 1.52 | 100.0 | RSI2_REVERSION/SHORT | - |

## 三、缺口与免责

- 加密：funding=n/a、macro=n/a；L3 燃料 = volume_profile(proxy)（成交密集区代理，不是清算热图）。
- 美股：gex=n/a、etf=n/a、macro=n/a、funding=n/a；L3 燃料 = volume_profile(proxy)。
- 口径：默认阈值在 7-x 回测 FAIL（修正 R 基准后样本外最好 PF≈1.17）→ 本报告是待观察池 / 结构监控，不构成任何买卖建议。
