# 卡 8-3 · 现货 Top-20 每小时轮询（已收盘 K 线 + 变化告警 + 状态落盘）（2026-12-18）

- **先说结论**：这是**待观察池的监控**，不是已验证策略。7-x 默认阈值在 BTC 1h 回测是 FAIL（PF 1.17），
  且 `funding=n/a`（fapi 不可达）、`macro=n/a`（无 FRED key）、`fuel=volume_profile(proxy)`（非真清算热图）
  ⇒ 轮询输出的 `TRADE` 只表示「当前已收盘 K 线上十层闸门全过」，**不是买入信号，也不代表有优势**。
- **本卡顺手修掉的 8-2 缺陷（L6 在残缺 bar 上判定）**：8-2 的 `_bars` 用 `end_ms=now` 取 klines，
  Binance 返回的**最后一根是还在形成的 K 线**（08:14 UTC 拿到的是 08:00–08:14 的残缺 bar），
  而 `engine/layers/confirmation.py` 的 L6 看的是 `bars[-1].volume ≥ 1.5×基线均量` ⇒
  **残缺量能几乎永远不够**，这就是 8-2 首次扫描 14/20 `L6_NOT_CONFIRMED`、0 TRADE 的直接原因。
  卡 8-3 D2 起 `_bars` 丢弃 `open_time + interval_ms > now` 的最后一根，只判**已收盘** K 线。
- **两种跑法**（卡 8-3 D1/D7）：
  - 进程内循环：`uv run python scripts/scan_spot_market.py --loop-hours 1 --state data/scan_watch.json --top 20`
  - 外部定时（Windows 任务计划程序 / Linux cron `5 * * * *`）：每次跑单次
    `uv run python scripts/scan_spot_market.py --max-rounds 1 --state data/scan_watch.json --top 20`，
    靠 `--state` 跨进程比较上一轮决策。

## 1. 真实单轮读数（2026-12-18 00:31 UTC，`--top 20 --sleep 0.3`）

```text
# round=1 at=2026-12-18T00:31:41Z
# 卡 8-3 扫描：20 个（按 CoinLore 市值降序；funding/macro 缺、L3=volume_profile 代理）
# 注意：结构快照，不是已验证策略（7-x 默认阈值在 BTC 1h 回测 FAIL）
 1 BTCUSDT      mcap=903.07B decision=TRADE direction=LONG reason=- odds=2.726 rr=1.60 fuel=volume_profile(proxy) funding=n/a macro=n/a change=NEW
 2 ETHUSDT      mcap=177.33B decision=TRADE direction=SHORT reason=- odds=5.050 rr=1.53 fuel=volume_profile(proxy) funding=n/a macro=n/a change=NEW
 3 BNBUSDT      mcap=60.95B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a change=NEW
 4 XRPUSDT      mcap=46.06B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a change=NEW
 5 SOLUSDT      mcap=30.66B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a change=NEW
 6 TRXUSDT      mcap=26.47B decision=TRADE direction=LONG reason=- odds=8.240 rr=2.00 fuel=volume_profile(proxy) funding=n/a macro=n/a change=NEW
 7 HYPEUSDT     mcap=21.07B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a change=NEW
 8 ZECUSDT      mcap=10.80B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a change=NEW
 9 DOGEUSDT     mcap=7.77B decision=TRADE direction=LONG reason=- odds=3.599 rr=1.59 fuel=volume_profile(proxy) funding=n/a macro=n/a change=NEW
10 LINKUSDT     mcap=5.12B decision=TRADE direction=SHORT reason=- odds=70.899 rr=1.65 fuel=volume_profile(proxy) funding=n/a macro=n/a change=NEW
11 ADAUSDT      mcap=4.61B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a change=NEW
12 XLMUSDT      mcap=3.90B decision=TRADE direction=SHORT reason=- odds=12.913 rr=1.73 fuel=volume_profile(proxy) funding=n/a macro=n/a change=NEW
13 BCHUSDT      mcap=3.62B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a change=NEW
14 LTCUSDT      mcap=3.12B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a change=NEW
15 NEARUSDT     mcap=2.82B decision=TRADE direction=LONG reason=- odds=12.134 rr=1.74 fuel=volume_profile(proxy) funding=n/a macro=n/a change=NEW
16 UNIUSDT      mcap=2.54B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a change=NEW
17 AVAXUSDT     mcap=2.52B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a change=NEW
18 SUIUSDT      mcap=2.02B decision=NO_TRADE direction=NONE reason=L5_ODDS_BELOW_THRESHOLD odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a change=NEW
19 HBARUSDT     mcap=2.02B decision=TRADE direction=LONG reason=- odds=5.020 rr=2.00 fuel=volume_profile(proxy) funding=n/a macro=n/a change=NEW
20 SHIBUSDT     mcap=1.90B decision=TRADE direction=LONG reason=- odds=3.699 rr=1.57 fuel=volume_profile(proxy) funding=n/a macro=n/a change=NEW
# scanned=20 ok=20 error=0 trade=9 round=1 changed=20
```

读法（如实）：

- **`trade=9` / `WAIT_CONFIRMATION` 7（全 `L6_NOT_CONFIRMED`）/ `NO_TRADE` 4（全 `L5_ODDS_BELOW_THRESHOLD`）**。
  与卡 8-2 同口径的首次扫描（0 TRADE、14 个 L6 未确认）相比，差别**几乎全部来自 L6 的输入**：
  8-2 判的是正在形成的那根残缺 1h bar（量能只有完整 bar 的零头），修掉之后才是在「完整 1h 量能」上判。
- 所以 8-2 报告里「此刻没有可做的」的结论**不能当市场结论用**——它是查询口径的 bug，不是市场没有放量。
- **`odds` 大得异常（如 `LINKUSDT odds=70.899`）**：赔率在缺 L4 资金面 / 宏观时由代理（volume_profile）算出，
  数值不稳定，**不能当成胜率或期望**读；方向（`LONG`/`SHORT`）同样只是结构读法。
- 仍然缺：`funding=n/a`、`macro=n/a`、真清算热图 ⇒ 只剩「价格结构」的半套引擎；且默认阈值在 BTC 1h 回测 FAIL
  ⇒ 这 9 行只是**待观察池**，不是可下单清单（本卡不写任何下单/执行代码）。
- 首轮全部 `change=NEW`（没有上一轮）；从第 2 轮起才有 `-` / `TO_*` 的区分。

## 2. 循环 2 轮 + `--state` 演示（2026-12-18 00:32 UTC）

命令（为了不真等 1 小时，把间隔压到 `0.005h = 18s`；生产用 `--loop-hours 1`）：

```text
uv run python scripts/scan_spot_market.py --top 5 --sleep 0.2 --loop-hours 0.005 --max-rounds 2 --state data/scan_watch.json
```

```text
# round=1 at=2026-12-18T00:32:16Z
# 卡 8-3 扫描：5 个（按 CoinLore 市值降序；funding/macro 缺、L3=volume_profile 代理）
# 注意：结构快照，不是已验证策略（7-x 默认阈值在 BTC 1h 回测 FAIL）
 1 BTCUSDT      mcap=903.28B decision=TRADE direction=LONG reason=- odds=2.726 rr=1.60 fuel=volume_profile(proxy) funding=n/a macro=n/a change=NEW
 2 ETHUSDT      mcap=177.40B decision=TRADE direction=SHORT reason=- odds=5.050 rr=1.53 fuel=volume_profile(proxy) funding=n/a macro=n/a change=NEW
 3 BNBUSDT      mcap=60.97B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a change=NEW
 4 XRPUSDT      mcap=46.08B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a change=NEW
 5 SOLUSDT      mcap=30.69B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a change=NEW
# scanned=5 ok=5 error=0 trade=2 round=1 changed=5
# round=2 at=2026-12-18T00:32:41Z
# 卡 8-3 扫描：5 个（按 CoinLore 市值降序；funding/macro 缺、L3=volume_profile 代理）
# 注意：结构快照，不是已验证策略（7-x 默认阈值在 BTC 1h 回测 FAIL）
 1 BTCUSDT      mcap=903.28B decision=TRADE direction=LONG reason=- odds=2.726 rr=1.60 fuel=volume_profile(proxy) funding=n/a macro=n/a change=-
 2 ETHUSDT      mcap=177.40B decision=TRADE direction=SHORT reason=- odds=5.050 rr=1.53 fuel=volume_profile(proxy) funding=n/a macro=n/a change=-
 3 BNBUSDT      mcap=60.97B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a change=-
 4 XRPUSDT      mcap=46.08B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a change=-
 5 SOLUSDT      mcap=30.69B decision=WAIT_CONFIRMATION direction=NONE reason=L6_NOT_CONFIRMED odds=- rr=- fuel=volume_profile(proxy) funding=n/a macro=n/a change=-
# scanned=5 ok=5 error=0 trade=2 round=2 changed=0
```

- 两轮相隔 25 s（18 s 轮间 sleep + 一轮耗时）：**同一根已收盘 1h K 线** ⇒ 第 2 轮全部 `change=-`、`changed=0`，
  没有误报（形成中的新 bar 已被 D2 丢弃，不会因为「分钟不同」抖动）。
- `--state data/scan_watch.json` 落盘内容（D4 格式；已被 `.gitignore` 忽略）：

```json
{"version": 1, "round": 2, "as_of": "2026-12-18T00:32:41Z", "decisions": {"BNBUSDT": "WAIT_CONFIRMATION", "BTCUSDT": "TRADE", "ETHUSDT": "TRADE", "SOLUSDT": "WAIT_CONFIRMATION", "XRPUSDT": "WAIT_CONFIRMATION"}}
```

## 3. 每小时轮询怎么跑

```powershell
# A. 进程内循环（一直跑；Ctrl+C 结束）：每小时一轮，每轮重取市值榜
uv run python scripts/scan_spot_market.py --loop-hours 1 --state data/scan_watch.json --top 20

# B. 外部定时（Windows 任务计划程序）：每小时第 5 分钟跑一次「单轮」，靠 --state 跨进程记忆
uv run python scripts/scan_spot_market.py --max-rounds 1 --state data/scan_watch.json --top 20
```

```cron
# B'. 外部定时（Linux cron）
5 * * * * cd /path/to/Structure_Sentinel && uv run python scripts/scan_spot_market.py --max-rounds 1 --state data/scan_watch.json --top 20
```

- `WAIT_CONFIRMATION → TRADE` 时，该轮头部会多一行 `# ALERT: <symbol> <prev> -> TRADE direction=.. odds=.. rr=..`（D3），
  其余变化只标 `change=TO_<decision>` / `NEW` / `-`。
- 离线告警样例（D3 契约，见 `tests/test_scan_spot_market.py::test_trade_transition_emits_alert`）：

```text
# ALERT: BTCUSDT WAIT_CONFIRMATION -> TRADE direction=LONG odds=2.1 rr=1.80
```

- 注意：L6 过了之后还有 L7/L8（`L8_REWARD_RISK_BELOW_MIN`）与 L9/L10 纪律/尾部风险闸门，
  「放量」不等于一定 `TRADE`；轮询只是把「这十层闸门在当前已收盘 K 线上的结果」逐小时摆出来。

## 4. 局限（照实写）

- `funding=n/a`（fapi 不可达）、`macro=n/a`（无 FRED key）、`fuel=volume_profile(proxy)`（非真清算热图）
  ⇒ 只剩价格结构那半套引擎；`odds` 数值会大幅抖动，**不是胜率/期望**。
- 默认阈值在 BTC 1h 回测是 **FAIL（PF 1.17，卡 7-8 修正 R 基准后）**，7-9/7-10 的 15 个旋钮点也全 FAIL
  ⇒ 这份清单是**待观察池**，不是已验证优势；真下单前必须补资金面/宏观/真清算热图并重新过 §10.3。
- 本卡仍然**零 API key、不改注册表、不下单**；`--json` 与 `--loop-hours` 互斥（多轮 JSON 数组不是合法 JSON）。

