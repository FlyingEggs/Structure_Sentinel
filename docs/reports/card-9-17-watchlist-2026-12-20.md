# 全品种十层日报 · 2026-12-20

- 生成时间（UTC）：2026-12-20T04:20:47Z

## 一、重点候选（TRADE / NEED_CONFIRM / WAIT）

### TRADE（0）

（无）

### NEED_CONFIRM（0）

（无）

### WAIT（7）

#### btc（CRYPTO · BTCUSDT）· WAIT_CONFIRMATION / NONE
- 理由：L6_NOT_CONFIRMED
- 入场 - / 止损 - / 目标 -
- R:R -（风险 - · 目标 -）
- 仓位 - / 杠杆 - / 置信度 0.00
- 闸门 APPROVE：APPROVED
- 缺失层：macro, events, capital, fragility
- 波段命中：RSI2_REVERSION/SHORT
- 备注：l3=volume_profile(proxy), capital(L4 未生效), 无 COINGLASS_API_KEY → Binance 代理口径
#### eth（CRYPTO · ETHUSDT）· WAIT_CONFIRMATION / NONE
- 理由：L6_NOT_CONFIRMED
- 入场 - / 止损 - / 目标 -
- R:R -（风险 - · 目标 -）
- 仓位 - / 杠杆 - / 置信度 0.00
- 闸门 APPROVE：APPROVED
- 缺失层：macro, events, capital, fragility
- 波段命中：TREND_PULLBACK/SHORT, RSI2_REVERSION/SHORT
- 备注：l3=volume_profile(proxy), capital(L4 未生效), 无 COINGLASS_API_KEY → Binance 代理口径
#### mstr_b（CRYPTO · MSTRBUSDT）· WAIT_CONFIRMATION / NONE
- 理由：L6_NOT_CONFIRMED
- 入场 - / 止损 - / 目标 -
- R:R -（风险 - · 目标 -）
- 仓位 - / 杠杆 - / 置信度 0.00
- 闸门 APPROVE：APPROVED
- 缺失层：macro, events, capital, fragility
- 波段命中：-
- 备注：l3=volume_profile(proxy), capital(L4 未生效), 无 COINGLASS_API_KEY → Binance 代理口径
#### nvda_b（CRYPTO · NVDABUSDT）· WAIT_CONFIRMATION / NONE
- 理由：L6_NOT_CONFIRMED
- 入场 - / 止损 - / 目标 -
- R:R -（风险 - · 目标 -）
- 仓位 - / 杠杆 - / 置信度 0.00
- 闸门 APPROVE：APPROVED
- 缺失层：macro, events, capital, fragility
- 波段命中：TREND_PULLBACK/SHORT
- 备注：l3=volume_profile(proxy), capital(L4 未生效), 无 COINGLASS_API_KEY → Binance 代理口径
#### paxg（CRYPTO · PAXGUSDT）· WAIT_CONFIRMATION / NONE
- 理由：L6_NOT_CONFIRMED
- 入场 - / 止损 - / 目标 -
- R:R -（风险 - · 目标 -）
- 仓位 - / 杠杆 - / 置信度 0.00
- 闸门 APPROVE：APPROVED
- 缺失层：macro, events, capital, fragility
- 波段命中：-
- 备注：l3=volume_profile(proxy), capital(L4 未生效), 无 COINGLASS_API_KEY → Binance 代理口径
#### tsla（US_STOCK · TSLA）· WAIT_CONFIRMATION / NONE
- 理由：L6_NOT_CONFIRMED
- 入场 - / 止损 - / 目标 -
- R:R -（风险 - · 目标 -）
- 仓位 - / 杠杆 - / 置信度 0.00
- 闸门 REJECT：OUTSIDE_TRADING_HOURS
- 缺失层：macro
- 波段命中：-
- 备注：-
#### xaut（CRYPTO · XAUTUSDT）· WAIT_CONFIRMATION / NONE
- 理由：L6_NOT_CONFIRMED
- 入场 - / 止损 - / 目标 -
- R:R -（风险 - · 目标 -）
- 仓位 - / 杠杆 - / 置信度 0.00
- 闸门 APPROVE：APPROVED
- 缺失层：macro, events, capital, fragility
- 波段命中：-
- 备注：l3=volume_profile(proxy), capital(L4 未生效), 无 COINGLASS_API_KEY → Binance 代理口径

## 二、其余（NO_TRADE / ERROR）

| 品种 | 资产类 | 决策 | 方向 | 原因 | 闸门 | 缺失层 | 错误 |
|---|---|---|---|---|---|---|---|
| aapl_b | CRYPTO | NO_TRADE | NONE | L5_ODDS_BELOW_THRESHOLD | APPROVE | macro, events, capital, fragility | - |
| coin_b | CRYPTO | NO_TRADE | NONE | L5_ODDS_BELOW_THRESHOLD | APPROVE | macro, events, capital, fragility | - |
| googl | US_STOCK | NO_TRADE | NONE | L3_NO_DIRECTIONAL_BIAS | REJECT | macro | - |
| msft | US_STOCK | NO_TRADE | NONE | L3_NO_DIRECTIONAL_BIAS | REJECT | macro | - |
| msft_b | CRYPTO | NO_TRADE | NONE | L5_ODDS_BELOW_THRESHOLD | APPROVE | macro, events, capital, fragility | - |
| nvda | US_STOCK | NO_TRADE | NONE | L3_NO_DIRECTIONAL_BIAS | REJECT | macro | - |
| tsla_b | CRYPTO | NO_TRADE | NONE | L5_ODDS_BELOW_THRESHOLD | APPROVE | macro, events, capital, fragility | - |
| gold | METAL | - | - | - | - | - | DataSourceError: 网络请求失败：[SSL: UNEXPECTED_EOF_WHILE_READING] EOF occurred in violation of protocol (_ssl.c:1018) |
| rebar | COMMODITY | - | - | - | - | - | DataSourceError: 网络请求失败：[SSL: UNEXPECTED_EOF_WHILE_READING] EOF occurred in violation of protocol (_ssl.c:1018) |
| soybean_meal | COMMODITY | - | - | - | - | - | DataSourceError: 网络请求失败：[SSL: UNEXPECTED_EOF_WHILE_READING] EOF occurred in violation of protocol (_ssl.c:1018) |
| xag | METAL | - | - | - | - | - | DataSourceError: 网络请求失败：[SSL: UNEXPECTED_EOF_WHILE_READING] EOF occurred in violation of protocol (_ssl.c:1018) |

## 三、口径与免责

- 加密：funding=n/a、macro=n/a；L3 燃料 = volume_profile(proxy)（成交密集区代理，不是清算热图）。
- 美股：gex=n/a、etf=n/a、macro=n/a、funding=n/a；L3 燃料 = volume_profile(proxy)。
- 口径：默认阈值在 7-x 回测 FAIL（修正 R 基准后样本外最好 PF≈1.17）→ 本报告是待观察池 / 结构监控，不构成任何买卖建议。
- 商品期货：只认主力连续（RB0 / M0），不考虑换月，合约月份由人工处理。
