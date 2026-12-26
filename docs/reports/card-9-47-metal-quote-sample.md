# 卡 9-47 样例 · 金属报价源切换（金：Binance 现货 → 兜底 exchange）

- 场景：2026-12-24 全量扫描里 `gold` / `xag` 恒 ERROR —— `metal.MetalAdapter` 用
  `ExchangeClient().fetch("XAUUSD")`（默认 `SHFE` 口径），三级源全挂在「国内期货代码」上。
- 口径：**不猜价格、不猜规格**（D1）—— Binance 拿不到就降级原 exchange 三级；全挂照旧 ERROR。
- 本机时间：2026-12-25。读数脚本一次性，读后删除（等价逻辑在 §5 的四条 `-k` 用例里）。

## 一、gold 报价：改前 vs 改后

| 环节 | 改前（9-46 状态） | 改后（本卡） |
|---|---|---|
| 报价 | `exchange 全部行情源失败（push2his: 熔断中（跳过） / push2: 熔断中（跳过） / sina: sina_futures.kline 顶层不是数组）` | `PAXGUSDT` 日线：`trade_date=2026-12-24`，`open=3597.03`，`high=3638.94`，`low=3586.5`，`last=3609.59`，`volume=862.5225` |
| `quote["source"]` | —（没取到） | `binance:PAXGUSDT` |
| 适配器 `notes()` | —（不假装有来源） | `bars_source=binance:PAXGUSDT` |
| 规格（`tick_size`/`min_order_size`） | 依赖报价里的 `rules` 段（真实报价没有） | 静态表：`0.1` / `1.0`（COMEX GC） |
| 量纲 | — | PAXG 3609.59 vs XAUUSD ≈ 3600（1 代币 = 1 金衡盎司，误差 < 1%） |

候选顺序：`binance:PAXGUSDT` → `binance:XAUTUSDT` → 原 `exchange` 三级（东财 `push2his` → `push2` → 新浪）。
`PAXGUSDT` / `XAUTUSDT` 两个 `data-api.binance.vision/api/v3/klines?interval=1d&limit=1` 本机均 200。

## 二、xag：**不动**（D4 待拍板）

Binance 没有白银代币 ⇒ `METAL_QUOTE_SYMBOLS` 里不配 `xag` ⇒ 连 Binance 请求都不发，仍只走 exchange 三级，
失败文案与 9-46 **一字不差**：

```
exchange 全部行情源失败（push2his: … / push2: … / sina: sina_futures.kline 顶层不是数组）
```

（A 保留 ERROR / B 沪银 AG0 + 汇率 / C SLV 代理 —— 三个选项仍待用户拍板，见卡 §1-4。）

## 三、复跑暴露的下一个阻塞（不在本卡范围）

改后 `watchlist_report --instruments gold,xag` 里 gold **仍然 ERROR**，但报错点换了人：

```
决策失败（gold）：网络请求失败：[SSL: UNEXPECTED_EOF_WHILE_READING] EOF occurred in violation of protocol
```

| 数据源 | 域名 | 本机结果 |
|---|---|---|
| 报价（**本卡**） | `data-api.binance.vision` | **200（通）** |
| CFTC 净多 | `cftc.example.test`（卡 4-6 起的占位域名） | SSL EOF |
| ETF 流向 | `etf.example.test`（同上） | handshake timeout |

⇒ 这两路是**占位域名**、本机永不可达；要让 gold 真的出结论，需要另开卡把 CFTC / ETF 换成真源。
本卡**没有**把它们降级成 `None` 来「让 gold 跑通」。

## 四、复现

```bash
uv run pytest tests/test_adapters_metal.py tests/test_adapters_internals.py -q --no-cov
uv run pytest tests/test_adapters_metal.py -q --no-cov -k "metal_quote or metal_specs or metal_source or binance"
uv run pytest tests/test_sources_exchange.py -q --no-cov -k "health_helpers or pauses"
```
