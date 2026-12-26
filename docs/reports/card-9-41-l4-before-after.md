# 卡 9-41 样例 · 代理口径接上免费 L4 资金面 / L3.6（BNB · ADA 前后对照）

- **命令**：`uv run python scripts/watchlist_report.py --instruments bnb,ada --workers 1 --out-json <tmp>/bnb_ada.json`
  （真实取数，无 `COINGLASS_API_KEY`；产物在临时目录，不入库）
- **产物时间**：`2026-12-23T10:46:08Z`
- **口径**：1h 已收盘 K + `volume_profile` 代理（L3 **不变**）；新增 `CryptoAdapter.free_funding()`（7-2 的 Binance 合约
  funding/OI/taker/多空比）与 `fragility_from(bars)`（7-4/9-8 的 compression/deviation/多空比分位）→ 喂进
  `EngineInput.market.funding` / `EngineInput.fragility`；`data_gaps` 改**动态**。

## A. 前后对照（同一品种、同一天）

| 项 | 接入前（卡 9-39 时） | 接入后（本卡） |
|---|---|---|
| `data_gaps` | `macro, events, capital, fragility` | **`macro, events`**（capital / fragility 已取到） |
| `notes` | `l3=volume_profile(proxy)` + `capital(L4 未生效)` + 无 key 提示 | `l3=volume_profile(proxy)` + **`capital=binance_futures`** + 无 key 提示 |
| `layer_4_capital` | `NO_FLOW` | **`conflict`** ← L4 现在能看见「资金面与方向冲突」 |
| `layer_3_6_fragility` | `SKIPPED\|NO_INPUT` | bnb `STABLE x1.00` / ada `FRAGILE_DECAY x1.00` |
| `signal_credibility.rating` | `SPECULATIVE`（×0.30，0/3） | **`LOW`**（×0.45，**2/3**，缺 `L3 代理`） |
| 引擎 `decision` | `TRADE`（9-39 时 4 个 TRADE，无 L4） | **`WAIT_CONFIRMATION` / `L6_NOT_CONFIRMED`**（9-40 起 `TRADE` 需过 L6；本次 L6 量能未过） |
| `layer_5_odds` / `layer_5_alerts` | — | bnb `13.408` / 4 条；ada `1.855` / 2 条 |

## B. 两个品种的 L4 读数（费率冲突「让程序知道」）

| 品种 | `layer_4_capital` | `layer_5_alerts` | `layer_3_fuel` | `data_gaps` | 评级 | 建议 |
|---|---|---|---|---|---|---|
| bnb | **conflict** | 4 | `down_side_heavy`（偏空） | `macro, events` | LOW ×0.45（2/3） | 降半仓候选 |
| ada | **conflict** | 2 | `down_side_heavy`（偏空） | `macro, events` | LOW ×0.45（2/3） | 降半仓候选 |

- 用户 2026-12-23 指出的正是这两条：**做空方向 + 资金费率（bnb 正 / ada 负）冲突**。接入前 `layer_4_capital` 恒 `NO_FLOW`
  （L4 整层缺），现在 L4 有数据并直接给出 **`conflict`** 结论（8-14 的 degraded/conflict 口径，未改任何阈值）。
- 评级从 `SPECULATIVE`（L4 缺 + L3 代理）升到 `LOW`（只缺 L3 代理）：**引擎 9-40 的弃权条件因此不再触发**，
  但 L6 量能确认没过 → 仍是 `WAIT_CONFIRMATION`。**「补数据」把『假高置信』换成了『真实的待确认』**。

## C. 仍需登记的限制

- `macro` / `events` 依旧缺（**没有 `FRED_API_KEY`**，本卡不改）；
- L3 仍 `volume_profile` 代理（真实清算热图需要 Coinglass key）；
- 免费源失败时仍记 `capital` / `fragility` 缺（单测 `test_proxy_decider_keeps_gaps_when_free_sources_fail` 钉住）。
