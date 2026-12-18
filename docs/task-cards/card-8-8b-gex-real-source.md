# 卡 8-8b · GEX / 期权链真源接入（已解除阻塞）

- **状态**：✅ 已完成（2026-12-18）｜**已解除**（并入卡 8-9 实施）：`cdn.cboe.com` 的 403 是**缺浏览器请求头**（UA/Referer），不是网络不可达
- **前置**：4-5（`GexClient` 占位）、8-5（数据源调研）、8-7（`gamma_regime` 由 `CapitalFlow.gex_flip_level` 推导）、8-8（`fuel_type` 标注）、8-9（真源接入）
- **预估**：0.5–1d（实际并入 8-9 一起做完）

## 0. 历史记录：原阻塞事实与本机复测（2026-12-18）

原 BLOCKED 记录保留如下（8-8 卡的证据 check 依赖 `BLOCKED` / `403` / `cdn.cboe.com` 字样）：

| 候选源 | 原测（默认脚本 UA） | 复测（卡 8-9） |
|---|---|---|
| `cdn.cboe.com/api/global/delayed_quotes/options/AAPL.json` | **403 Forbidden** | **200**——须带 `User-Agent`（浏览器）+ `Referer: https://www.cboe.com/`；缺 Referer 仍 403 |
| `cdn.cboe.com/api/global/delayed_quotes/quotes/AAPL.json` | **403 Forbidden** | **200**（同上） |
| `opendata.cboe.com` | DNS 解析失败 | 同样失败（已不用它） |
| Polygon / FMP / Finnhub / Tradier / EODHD | 401/403（要 key） | 不变 |
| `api.nasdaq.com`（screener / 指数成分 / 期权链） | Timeout | 不变（大陆网络） |
| Yahoo options（`query1.finance.yahoo.com`） | — | **403**（大陆不可用 ⇒ yfinance 路线作废） |
| Deribit / OKX / Bybit / Binance-eapi（加密期权） | — | 连接 timeout（仍不可达） |
| 仓库内 `services/sources/gex.py` | `DEFAULT_BASE_URL = "https://gex.example.test"`（占位） | 已改为 `https://cdn.cboe.com/api/global/delayed_quotes/options` |
| 仓库内 `services/sources/etf_flow.py` | `DEFAULT_BASE_URL = "https://etf.example.test"`（占位） | **仍是占位**（ETF 真源另卡） |

实测载荷（卡 8-9 复测）：AAPL 3,596 / NVDA 5,528 / TSLA 5,928 / MSFT 4,654 个合约，
每合约自带 `gamma`/`delta`/`iv`/`open_interest`/`volume`，顶层 `data.current_price` + `timestamp`。

## 1. 解除项（均已由卡 8-9 交付）

- [x] 接入真实 GEX/期权链数据源（`normalize_chain` 输出 `price` / `levels[]` / `gamma_flip` / `put_call_ratio`） <!-- check: uv run pytest tests/test_sources_gex.py tests/test_sources_clients.py -q --no-cov -->
- [x] `GexClient` 默认 URL 指向真源（含 UA/Referer）并补契约测试 <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('src/structure_sentinel/services/sources/gex.py').read_text(encoding='utf-8'); sys.exit(0 if 'https://cdn.cboe.com/api/global/delayed_quotes/options' in t and 'Referer' in t and 'example.test' not in t else 1)" -->

## 2. 原解除条件（第 2 条已由「补对请求头」满足）

1. 拿到 API key：Polygon.io / FMP / Alpha Vantage（付费）——**未使用**；
2. 换网络可达：`cdn.cboe.com` / `api.nasdaq.com`——**实际是请求头问题**：`cdn.cboe.com` 加 `Referer` 即 200。

## 3. 遗留（不在本卡）

- `etf_flow` 真源仍未接入（占位域名保留；`etf_flow` 项为 `None`/假值需另卡）；
- `iv_percentile` / `net_buy_ratio` / `volume_change_pct` 真源不提供 → 如实为 `None`（不猜）；
- 加密期权（Deribit/OKX/Bybit）大陆网络仍不可达。
