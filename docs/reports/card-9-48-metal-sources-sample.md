# 卡 9-48 样例：金属三品种（gold / xag / crude_oil）真网一轮

- 采集：2026-12-25（本机，`uv run python scripts/watchlist_report.py --instruments gold,xag,crude_oil`，已注入 `FRED_API_KEY`）
- 目的：证明 CFTC / ETF / 银 B / 原油四条真源接上后，**三行不再 ERROR**

## 一、三个真源的原始读数（同日探针）

```
cftc[GC]: {'report_date': '2026-12-21', 'net_long': 169813.0, 'net_long_change': 1256.0, 'open_interest': 370718.0, 'source': 'cftc:socrata'}
cftc[SI]: {'report_date': '2026-12-21', 'net_long': 11837.0,  'net_long_change': -1690.0, 'open_interest': 113162.0, 'source': 'cftc:socrata'}
cftc[CL]: {'report_date': '2026-12-21', 'net_long': 30039.0,  'net_long_change': 1215.0, 'open_interest': 1826935.0, 'source': 'cftc:socrata'}
etf[GLD]: {'date': '2026-03-31', 'net_flow_usd': -513287988.28125, 'source': 'etf_flows_data'}
etf[SLV]: {'date': '2026-05-15', 'net_flow_usd': 145582493.5913086, 'source': 'etf_flows_data'}
etf[USO]: DataSourceError: etf_flow.USO 在 etf_flows_data 里没有记录
yahoo[CL=F]: {'trade_date': '2026-12-24', 'open': 81.18, 'last': 80.93, 'high': 81.43, 'low': 80.24, 'volume': 190959.0, 'source': 'yahoo:CL=F'}
fx[DEXCHUS]: 6.703
```

- `etf[USO]` 这条失败**是已知且已拍板的**：真源表共 51 只 ticker，没有 USO/DBO/BNO ⇒ 原油的 ETF 腿留空
  （`etf_gold_flow=None`），完整度按已配置的两条腿算（D7 修订）。
- 沪银 AG0 2026-12-24 收 10,136 元/kg ÷ 32.1507 ÷ 6.703 ≈ **47.0 USD/oz**（与 XAGUSD 同量纲）。

## 二、十层日报三行（改后）

| 品种 | 资产类 | 决策 | 方向 | 原因 | 闸门 | 缺失层 |
|---|---|---|---|---|---|---|
| gold | METAL | NO_TRADE | NONE | `L3_NO_DIRECTIONAL_BIAS` | APPROVE | macro, state, bars, events, fragility |
| xag | METAL | NO_TRADE | NONE | `L3_NO_DIRECTIONAL_BIAS` | APPROVE | macro, state, bars, events, fragility |
| crude_oil | COMMODITY | NO_TRADE | NONE | `L3_NO_DIRECTIONAL_BIAS` | APPROVE | macro, state, bars, events, fragility |

对照改前：`gold` / `xag` 两行是 **ERROR**（`cftc.example.test`、`etf.example.test` 不可达；银是 exchange 三级全失败），
`crude_oil` 根本不在范围内。

## 三、口径与免责

- CFTC 是**周度**口径：`net_long_change` = 本期净多 − 上期净多（2026-12-21 vs 上周），不是当日环比。
- CFTC 的「前 4 名集中度」与 4-6 的 `top_share` **不同量纲** ⇒ 不映射（D8），金属 zone 质量中性 `MEDIUM`。
- 金属/原油仍缺 `macro`/`state`/`bars`/`events`/`fragility` 五层输入（结构缺口，不在本卡范围）⇒ 三行都是 NO_TRADE。
- 本报告是结构判定，不构成任何买卖建议。
