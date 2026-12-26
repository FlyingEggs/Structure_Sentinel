# 卡 9-36 阶段 B / C 真网联调样例（US 46 + commodity 18 抽样）

- **命令**：
  - `uv run python scripts/watchlist_report.py --instruments aapl,cat,brk_b,xom,hot_rolled_coil,silver,iron_ore,methanol --workers 2 --out-json <tmp>/sample36.json`
  - 商品重试：`… --instruments hot_rolled_coil,silver,iron_ore,methanol --workers 1 --out-json <tmp>/cmdty4.json`
- **产物时间**：2026-12-23T19:00Z 左右（本机，无 `COINGLASS_API_KEY`、无 `FRED_API_KEY`）
- **目的**：阶段 B（us +46）/ C（commodity +18）注册后的**真实取数**一轮，确认 `symbol` / `exchange` / `gex_root`
  与降级口径在真网络上按预期工作（不是单测替身）。

## A. 结果（8 个抽样品种）

| instrument | symbol | 类别 | tier | decision | no_trade_reason | data_gaps | 评级 | error |
|---|---|---|---|---|---|---|---|---|
| aapl | AAPL | US_STOCK | WAIT | WAIT_CONFIRMATION | L6_NOT_CONFIRMED | `macro` | HIGH（3/3） | — |
| cat | CAT | US_STOCK | NO_TRADE | NO_TRADE | L3_NO_DIRECTIONAL_BIAS | `macro` | HIGH（3/3） | — |
| brk_b | BRK_B | US_STOCK | ERROR | — | — | — | HIGH（3/3）⚠️ | `gex.data.options 在 45 天窗口内没有可用合约` |
| xom | XOM | US_STOCK | WAIT | WAIT_CONFIRMATION | L6_NOT_CONFIRMED | `macro` | HIGH（3/3） | — |
| hot_rolled_coil | HC | COMMODITY | ERROR | — | — | — | HIGH（3/3）⚠️ | `exchange.example.test` 握手超时（**占位源**） |
| silver | AG | COMMODITY | ERROR | — | — | — | HIGH（3/3）⚠️ | 同上 |
| iron_ore | I | COMMODITY | ERROR | — | — | — | HIGH（3/3）⚠️ | 同上 |
| methanol | MA | COMMODITY | ERROR | — | — | — | HIGH（3/3）⚠️ | 同上 |

- **阶段 B 验证到的点**：
  1. 新注册的美股（`aapl` / `cat` / `xom`）**走通全链路**：`data_gaps` 只剩 `macro`（FRED 无 key），
     逐层 `layer_3_6_fragility=STABLE x1.00|PARTIAL`、`layer_4_capital=conflict`、`layer_5_odds=2.692`（aapl）；
  2. `brk_b` 的 **`gex_root` 生效**：请求打到 `BRK.B` 期权链，返回「45 天窗口内无可用合约」→ 该品种按 D-B3 记
     `ERROR` 行（**不静默降级**）；
  3. 评级/证据完整度按 9-39 口径计算（`coverage 3/3` → HIGH），未被 9-41 的加密改动影响。
- **阶段 C 验证到的点**：
  1. 4 个新商品的 `symbol` / `exchange` 与注册表一致（注册表读数：
     `hot_rolled_coil HC SHFE` / `silver AG SHFE` / `iron_ore I DCE` / `methanol MA CZCE`；美股对照
     `aapl AAPL NASDAQ` / `brk_b BRK_B NYSE`）；
  2. **根因（2026-12-23 19:42 更正）**：4 个商品 `ERROR` **不是网络/新浪的问题** ——
     逐 URL 追踪（monkeypatch `HttpxTransport._get_response`）显示失败请求是
     `https://exchange.example.test/futures/quote`：`services/sources/exchange.py` 的
     `DEFAULT_BASE_URL` 仍是**占位域名**（`services/sources/eastmoney.py` 的 `eastmoney.example.test` 同理，
     席位/区间源也是占位）⇒ 商品 `decide_live` **必然 ERROR**，与网络无关。
     **商品日线（bars）走的是新浪 `stock2.finance.sina.com.cn`，同日实测 200 且数据新鲜**（见下）。

### A.1 商品数据源实测（2026-12-23 19:37–19:41，纯 httpx，只读）

| 端点 | 结果 | 最后日期 / 说明 |
|---|---|---|
| 新浪日线 `stock2.finance.sina.com.cn/futures/api/jsonp.php/.../InnerFuturesNewService.getDailyKLine?symbol=HC0\|AG0\|I0\|MA0\|RB0\|M0` | **200** | **2026-12-23**（新鲜）；rows 2909–5348；RC 已接入的 bars 路径正常 |
| 东财 `push2his.eastmoney.com/api/qt/stock/kline/get?secid=113.hcm\|113.agm\|114.im\|115.mam` | **200** | **2026-12-23**；`name=热卷主连/沪银主连/铁矿石主连/甲醇主连`；**字段序 = 日期,开,收,高,低,量,额…（≠ 新浪 o,h,l,c）** |
| 新浪实时报价 `hq.sinajs.cn/list=RB0,HC0,AG0,I0,MA0` | **200** | 报价里日期字段是 **2024-07-17**（陈旧）⇒ 不能当历史用 |
| SHFE 日行情 `www.shfe.com.cn/data/tradedata/future/dailydata/pm{YYYYMMDD}.dat` | **200** | 496 KB JSON（可做席位/成交持仓） |
| `vip.stock.finance.sina.com.cn`（合约映射 `qihuohangqing.js` / 席位页） | **200** | 可达 |
| 东财席位 `datacenter-web.eastmoney.com`（9-21 探过的报表名） | 200 但 `报表配置不存在` | 需换报表名 |
| DCE / CZCE 官网 | **412** | 与 9-21 一致，仍不可达 |

⇒ **替代源已找到且今日可用**：商品行情/日线可用「东财 push2his kline（主连日线）」或「新浪日线（已接 bars）」；
席位/持仓可用 SHFE 日行情 JSON。**下一张卡（9-43）**负责把 `exchange.py` / `eastmoney.py` 的占位域名换成真源
（`exchange.example.test` → 东财 kline；`eastmoney.example.test` → 席位真源），并把 4 个商品的联调跑通。

## B. 这一轮暴露的两个问题（如实登记）

1. **`ERROR` 行的 `signal_credibility` 被算成 `HIGH (3/3)`**（上表 ⚠️ 列）：`ERROR` 行没有 `data_gaps` /
   `reasoning`，`grade()` 于是认为「三层齐全」→ 评级 HIGH。JSON 消费者会看到
   `tier=ERROR` 同时 `rating=HIGH, coverage=3/3`，**与 9-39 的初衷相反**（无信号 → 无可信度）。
   → **已修**（卡 9-42，2026-12-23）：`tier=ERROR` → `rating=N/A`、`coverage 0/3`。
2. **商品真网样例仍缺 —— 因为商品适配器的行情/席位源还是占位域名**（见 §A.1）：
   要等卡 9-43 接上真源后才能跑出 `WAIT` / `NO_TRADE` 的真实读数。

## C. 未做（仍挂账）

- 全部 90 品种整轮（本机 15 分钟未跑完、多次被环境回收）；
- `CZCE`/`DCE` 品种（`methanol` / `iron_ore` / `urea` …）的**夜盘时段**与 **L3 席位**仍是已知限制（卡 9-36 §7.2）。

## D. 2026-12-23 晚：卡 9-43 之后的商品真网读数

- `--instruments hot_rolled_coil,silver,iron_ore,methanol --workers 1` →
  4 个商品 **`NO_TRADE / L3_NO_DIRECTIONAL_BIAS`**，`data_gaps=['macro','events']`（`capital` 已不再缺），
  信号可信度 **HIGH**（此前是 `DATA_QUALITY_BELOW_GATE` + MEDIUM）。
- 行情源顺序：`push2his` kline → `push2` 快照（`f59` 缩放）→ **新浪日线**（东财限流时兜底）；
  席位 = 新浪全合约（按持仓量最大派生主力合约）→ 持仓页（当天未发布时往回最多 2 天）。
