# 卡 9-36 阶段 A 样例 · 现货主流币 8 个接入十层（2026-12-22）

- **命令**：`uv run python scripts/watchlist_report.py --instruments bnb,xrp,sol,trx,hype,zec,link,ada --out <tmp>/stage_a.md --out-json <tmp>/stage_a.json`
  （真实取数；输出写在临时目录，不动 `data/state/latest.json`）
- **注册表**：18 → **26**（新增 `bnb / xrp / sol / trx / hype / zec / link / ada`，`MAJOR_INSTRUMENTS`，工厂 `CryptoAdapter`）
- **口径**：CRYPTO / Binance 现货 1h 已收盘 K + `volume_profile` 代理（与 8-1 现货代币同一 `spot_params`，参数 = btc 加密默认；
  本机无 `COINGLASS_API_KEY` → 走 9-17 D4 代理：`data_gaps=[macro, events, capital, fragility]`、`notes` 3 条）
- **未动**：`SPOT_INSTRUMENTS`（9-14 日报的「加密 10」定义）保持不变；`MAJOR_INSTRUMENTS` 与它分开

## 结果（8/8 非 ERROR）

| instrument | symbol | decision | direction | gate_status | error |
|---|---|---|---|---|---|
| bnb | BNBUSDT | WAIT_CONFIRMATION | NONE | APPROVE | null |
| xrp | XRPUSDT | WAIT_CONFIRMATION | NONE | APPROVE | null |
| sol | SOLUSDT | WAIT_CONFIRMATION | NONE | APPROVE | null |
| trx | TRXUSDT | WAIT_CONFIRMATION | NONE | APPROVE | null |
| hype | HYPEUSDT | WAIT_CONFIRMATION | NONE | APPROVE | null |
| zec | ZECUSDT | WAIT_CONFIRMATION | NONE | APPROVE | null |
| link | LINKUSDT | WAIT_CONFIRMATION | NONE | APPROVE | null |
| ada | ADAUSDT | WAIT_CONFIRMATION | NONE | APPROVE | null |

- 8 行均为 `data_gaps=[macro, events, capital, fragility]`（无 key 代理口径，**如实标注缺失**）；`error=null`。
- 对应 `data/instruments/<name>.json` 8 份（与代码默认一致，被 `test_instrument_params_snapshot.py` 金标钉住）。
- 下一步影响：`latest.json` 刷新后 `build_packets --watchlist-json` 的 `with_ten_layer` 预计 **8 → 16**
  （原 8 个 + BNBUSDT/XRPUSDT/SOLUSDT/TRXUSDT/HYPEUSDT/ZECUSDT/LINKUSDT/ADAUSDT）。
