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
| hot_rolled_coil | HC | COMMODITY | ERROR | — | — | — | HIGH（3/3）⚠️ | SSL: UNEXPECTED_EOF_WHILE_READING |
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
  2. 本机到**新浪期货源**（`SinaFuturesClient`）的 TLS 握手被对端打断 → 4 个商品全部 `ERROR`
     （`SSL: UNEXPECTED_EOF_WHILE_READING`；`hot_rolled_coil` 另有一次 `The handshake operation …`），
     **三次尝试（workers 2 / 1 / 1）同样失败** → 属**环境侧不可达**，不代表注册表/映射有错
     （映射由单测 `test_adapters.py` 与注册表快照钉住）。

## B. 这一轮暴露的两个问题（如实登记）

1. **`ERROR` 行的 `signal_credibility` 被算成 `HIGH (3/3)`**（上表 ⚠️ 列）：`ERROR` 行没有 `data_gaps` /
   `reasoning`，`grade()` 于是认为「三层齐全」→ 评级 HIGH。JSON 消费者会看到
   `tier=ERROR` 同时 `rating=HIGH, coverage=3/3`，**与 9-39 的初衷相反**（无信号 → 无可信度）。
   已开卡 **9-42**（待批准）修正：`tier=ERROR` → `N/A`。
2. **商品真网样例仍缺**：需在网络可达新浪源时重跑
   `uv run python scripts/watchlist_report.py --instruments hot_rolled_coil,silver,iron_ore,methanol --workers 1`
   并把读数补进本文件（卡 9-36 §7 已记该待补项）。

## C. 未做（仍挂账）

- 全部 90 品种整轮（本机 15 分钟未跑完、多次被环境回收）；
- `CZCE`/`DCE` 品种（`methanol` / `iron_ore` / `urea` …）的**夜盘时段**与 **L3 席位**仍是已知限制（卡 9-36 §7.2）。
