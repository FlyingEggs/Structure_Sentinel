# 卡 9-30 · 标准化输入包样例（2026-12-21）

- 命令：`uv run python scripts/build_packets.py`（池 = `data/pools/watchlist.json`；日线 = `data/bars/`；未给 `--watchlist-json`）
- manifest：pool_size=230 · written=230 · with_bars=3 · with_ten_layer=0 · as_of=2026-12-21 · generated_at=2026-12-21T11:28:02Z
- 说明：`data/bars/` 现有 3 份 9-28 缓存（BTCUSDT / NVDA / RB）→ 3 份带 bars；其余 227 份 `bars=MISSING`；未接 9-17 日报 JSON（`--watchlist-json`）→ 全部 `ten_layer=MISSING`。
- 产物 `data/packets/**` 已 gitignore；本文件只放人读摘要（`market_packet.render_markdown`）。

## 0. manifest 摘要（3 行有 bars + 1 行 MISSING 代表）

```text
asset symbol bars_status count gaps stale ten_layer data_gaps
crypto BTCUSDT OK 400 0 1 false ten_layer
crypto ETHUSDT MISSING 0 0 0 false bars,ten_layer
us NVDA GAPS 400 15 3 false ten_layer
commodity RB GAPS 400 29 3 false ten_layer
```

## 1. us/NVDA（有 bars；ten_layer 缺）

```markdown
# 输入包 · us · NVDA

- 生成时间（UTC）：2026-12-21T11:28:02Z
- 池：asset=us symbol=NVDA market=105
- 包级缺失：ten_layer

## 一、日线（bars）

- 状态：GAPS
- 来源：tencent（fetched_at 2026-12-21T04:28:37Z）
- 根数：400 · 首 2025-05-19 · 末 2026-12-18
- 缺线：15 条（列前 15）· 更多 0 · 过期 3 天
- 窗口：末 60 根 · 收盘 141.22 · 涨跌 -37.26% · 高 243.37 · 低 118.25 · 均量 233115858

### 末 5 根

| 日期 | 开 | 高 | 低 | 收 | 量 |
|---|---|---|---|---|---|
| 2026-12-14 | 127.31 | 129.67 | 123.54 | 123.62 | 213387707 |
| 2026-12-15 | 123.14 | 123.57 | 119.11 | 119.22 | 304348375 |
| 2026-12-16 | 121.57 | 124.44 | 118.25 | 123.28 | 313009179 |
| 2026-12-17 | 130.41 | 138.46 | 130.35 | 137.77 | 391140005 |
| 2026-12-18 | 137.69 | 141.72 | 134.57 | 141.22 | 380979974 |

## 二、十层（ten_layer）

- 状态：MISSING

## 三、口径

- 包只给「干净、带缺失标记」的输入：缺什么显式写 MISSING，不填 0、不伪造。
- ten_layer 是 9-17 十层日报行的原样投影；bars 是 9-28 日线缓存的末 N 根 + 缺失/过期标记。
- 程序不在包里做叙事或决策——结论留给 9-31 的 LLM 与人工。待观察池，不是已验证策略。
```

## 2. commodity/RB（有 bars；ten_layer 缺）

```markdown
# 输入包 · commodity · RB

- 生成时间（UTC）：2026-12-21T11:28:02Z
- 池：asset=commodity symbol=RB market=-
- 包级缺失：ten_layer

## 一、日线（bars）

- 状态：GAPS
- 来源：sina_futures（fetched_at 2026-12-21T04:28:38Z）
- 根数：400 · 首 2025-04-29 · 末 2026-12-18
- 缺线：29 条（列前 20）· 更多 9 · 过期 3 天
- 窗口：末 60 根 · 收盘 2947 · 涨跌 -4.81% · 高 3132 · 低 2930 · 均量 692308

### 末 5 根

| 日期 | 开 | 高 | 低 | 收 | 量 |
|---|---|---|---|---|---|
| 2026-12-14 | 2970 | 2973 | 2930 | 2938 | 1041827 |
| 2026-12-15 | 2938 | 2950 | 2933 | 2949 | 632484 |
| 2026-12-16 | 2956 | 2977 | 2952 | 2961 | 927024 |
| 2026-12-17 | 2960 | 2974 | 2956 | 2967 | 592116 |
| 2026-12-18 | 2970 | 2973 | 2946 | 2947 | 693463 |

## 二、十层（ten_layer）

- 状态：MISSING

## 三、口径

- 包只给「干净、带缺失标记」的输入：缺什么显式写 MISSING，不填 0、不伪造。
- ten_layer 是 9-17 十层日报行的原样投影；bars 是 9-28 日线缓存的末 N 根 + 缺失/过期标记。
- 程序不在包里做叙事或决策——结论留给 9-31 的 LLM 与人工。待观察池，不是已验证策略。
```

## 3. crypto/BTCUSDT（有 bars；ten_layer 缺）

```markdown
# 输入包 · crypto · BTCUSDT

- 生成时间（UTC）：2026-12-21T11:28:02Z
- 池：asset=crypto symbol=BTCUSDT market=-
- 包级缺失：ten_layer

## 一、日线（bars）

- 状态：OK
- 来源：binance（fetched_at 2026-12-21T04:28:39Z）
- 根数：400 · 首 2025-11-16 · 末 2026-12-20
- 缺线：0 条（列前 0）· 更多 0 · 过期 1 天
- 窗口：末 60 根 · 收盘 46443 · 涨跌 -42.96% · 高 84377.2 · 低 40832.9 · 均量 27300

### 末 5 根

| 日期 | 开 | 高 | 低 | 收 | 量 |
|---|---|---|---|---|---|
| 2026-12-16 | 44306.4 | 45240 | 42507 | 44038 | 34991 |
| 2026-12-17 | 44038.3 | 46493.3 | 43869.1 | 44843.4 | 28590 |
| 2026-12-18 | 44843.4 | 46222 | 43817.8 | 45741.6 | 27390 |
| 2026-12-19 | 45741.6 | 47478 | 45712.2 | 47076.7 | 17217 |
| 2026-12-20 | 47076.7 | 47442.2 | 45738 | 46443 | 15087 |

## 二、十层（ten_layer）

- 状态：MISSING

## 三、口径

- 包只给「干净、带缺失标记」的输入：缺什么显式写 MISSING，不填 0、不伪造。
- ten_layer 是 9-17 十层日报行的原样投影；bars 是 9-28 日线缓存的末 N 根 + 缺失/过期标记。
- 程序不在包里做叙事或决策——结论留给 9-31 的 LLM 与人工。待观察池，不是已验证策略。
```

## 4. crypto/ETHUSDT（bars 与 ten_layer 全 MISSING）

```markdown
# 输入包 · crypto · ETHUSDT

- 生成时间（UTC）：2026-12-21T11:28:02Z
- 池：asset=crypto symbol=ETHUSDT market=-
- 包级缺失：bars, ten_layer

## 一、日线（bars）

- 状态：MISSING

## 二、十层（ten_layer）

- 状态：MISSING

## 三、口径

- 包只给「干净、带缺失标记」的输入：缺什么显式写 MISSING，不填 0、不伪造。
- ten_layer 是 9-17 十层日报行的原样投影；bars 是 9-28 日线缓存的末 N 根 + 缺失/过期标记。
- 程序不在包里做叙事或决策——结论留给 9-31 的 LLM 与人工。待观察池，不是已验证策略。
```
