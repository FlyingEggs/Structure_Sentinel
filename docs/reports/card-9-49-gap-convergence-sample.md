# 卡 9-49 样例 · 数据缺口收敛三件套（HTTP 非 JSON / FRED 扇出 / 加密代理接 FRED）

- 场景：2026-12-25 一轮 `daily_refresh --force`（FRED key 刚配上）后仍有 **86 条缺口 + 5 条 ERROR**，
  逐条追因发现三处**代码性**的可修点（见卡 §0）。
- 本机时间：2026-12-25 08:4x。两轮都用同一台机器、同一份 90 品种池。

## 一、一轮前后总账

| 口径 | 改前（08:2x） | 改后（08:40） |
|---|---|---|
| `tiers` | NO_TRADE 72 / WAIT 13 / **ERROR 5** | NO_TRADE 77 / WAIT 9 / **ERROR 4** |
| 缺口总条数 | **86** | **48（−38，−44%）** |
| ERROR | brk_a、brk_b、**cotton**、gold、xag | brk_a、brk_b、gold、xag |
| watchlist 耗时 | 194.3 s / 209.3 s | **168.0 s** |

（brk_a/b 是 CBOE 403 / BRK 无期权链、gold 卡 CFTC/ETF 占位域名（卡 9-48）、xag 待拍板 —— 这四条**不该本卡修**。）

## 二、逐项对照

### 1. HTTP 非 JSON → `DataSourceError`（修掉了商品的随机 ERROR）

改前：`hog`（上一轮）/ `cotton`（这一轮）报
`JSONDecodeError: Expecting value: line 1 column 1 (char 0)` —— 东财席位页 200 + HTML；
`commodity._seats` 只 `except DataSourceError`（9-43 D5 的降级没被触发）。

改后：席位按 D5 **降级为无席位**（`_LOGGER.warning("期货席位不可用…")`），
**COMMODITY 20 只 0 ERROR**；错误文案改成可降级的那一种：

```
DataSourceError: 响应不是合法 JSON：<url>（Expecting value: line 1 column 1 (char 0)）
```

钉住：`tests/test_http_transport.py::test_non_json_body_becomes_data_source_error`。

### 2. FRED 进程内共享 TTL 缓存（修掉美股 `macro` 的偶发缺）

| 口径（50 只 × (3 序列 + 1 日历)） | FRED 请求数 |
|---|---|
| `cache_ttl_s=0`（7-1 旧口径） | **200** |
| 默认共享缓存（本卡） | **4**（−98%） |

真网对照：改前每轮 1–4 只美股丢 `macro`（`cat/lly/ma/meta`，前一轮是 `skhy`），
改后 **US_STOCK `macro` 缺口 0/50**；watchlist 步 209.3 s → **168.0 s**。

钉住：`tests/test_sources_fred.py`（共享 / TTL 过期重打 / 可关 / 失败不缓存 / 键含全部参数 / reset）。

### 3. 加密代理口径接 FRED（消掉 36 条 macro+events 缺口）

改前：`btc: gaps=['macro','events', ...]`，notes 只有
`l3=volume_profile(proxy)` / `capital=binance_futures` / `无 COINGLASS_API_KEY → Binance 代理口径`。

改后（真网一轮）：

```
btc: tier=NO_TRADE gaps=[] notes=[
  'l3=volume_profile(proxy)', 'l0=fred', 'l10=fred+opex',
  'capital=binance_futures', '无 COINGLASS_API_KEY → Binance 代理口径']
layers=[layer_0_5_state, layer_0_trend, layer_2_event, layer_3_6_fragility,
        layer_3_fuel, layer_4_capital, layer_5_alerts]
```

- CRYPTO 18 只：`macro` 18→**0**、`events` 18→**0**（省下的 36 条就是本卡第 3 项）；
- 取不到时照旧记缺（D1）：notes 会写 `macro(L0 未生效)` / `events(L10 未生效)`；
- 钉住：`tests/test_watchlist_report.py::test_proxy_decider_feeds_macro_and_events` /
  `test_proxy_gaps_are_dynamic`（5 组参数化）。

## 三、改造后仍存在的缺口（**有意保留**）

- COMMODITY `macro`/`events` 20/20：商品适配器没有宏观口径（9-43 既定；要接需另开卡）；
- `capital` 7：代币化股票 6 只（`*_b`）+ `polypropylene` 没有 L4 口径；
- US_STOCK `fragility` 1（`ant`）：GEX/分位没取到（随源抖动）；
- ERROR 4：brk_a / brk_b（结构性）、gold（卡 9-48）、xag（待拍板）。

## 四、复现

```bash
# 一轮（需要本机 FRED_API_KEY；`--force` 忽略当日已完成）
uv run python scripts/daily_refresh.py --force --json

# 三处改动的定向用例
uv run pytest tests/test_http_transport.py -q --no-cov -k non_json_body
uv run pytest tests/test_sources_fred.py -q --no-cov -k "cache or cached"
uv run pytest tests/test_watchlist_report.py -q --no-cov -k proxy
```
