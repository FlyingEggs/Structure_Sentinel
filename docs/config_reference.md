# 品种配置参考（`data/instruments/*.json`）

> 配套方案：`docs/architecture.md` §7。卡 4-1b 交付。

## 1. 为什么是 JSON

- `requires-python >= 3.10` → 没有 `tomllib`；
- `pyyaml` 只是 dev 侧传递依赖（mutmut 带入），`uv sync --no-dev` 下不可用；
- JSON 属标准库，且现有 `services/snapshot_io.py` 已有一套"读文件 → 校验 → 领域对象"的成熟范式。

## 2. 位置、命名与优先级

| 项 | 规则 |
|---|---|
| 目录 | `data/instruments/`（仓库内、可回放、进版本管理） |
| 文件名 | `<instrument>.json`，与注册表键一致（如 `btc.json`） |
| 注册 | 品种必须先出现在 `services/adapters/__init__.py` 的 `_REGISTRY`，否则 `SnapshotValidationError(field="instrument")` |
| 优先级 | **代码默认值 → JSON 覆盖 → CLI `--instrument` 选择**；文件缺失即用代码默认值（不阻断启动） |
| 省略语义 | 文件里没写的键**继承代码默认值**（支持只写差异） |

## 3. 字段表（当前生效）

| 字段 | 类型 | 范围 / 枚举 | 默认 | 说明 |
|---|---|---|---|---|
| `instrument` | string | 非空 | `btc` | 必须与注册表键一致 |
| `asset_class` | string | `CRYPTO/US_STOCK/COMMODITY/METAL/FX/INDEX` | `CRYPTO` | 资产类别 |
| `symbol` | string | 非空 | `BTCUSDT` | 交易所原生标识 |
| `exchange` | string | 非空 | `Binance` | 交易所/券商 |
| `timeframe` | string | `INTRADAY/SWING/TREND` | `SWING` | 第 1 层时间框架 |
| `max_leverage` | number | `(0, 10]` | `3.0` | 风控上限；实际取 `min(该值, constraints.leverage_cap)` |
| `max_risk_per_trade_pct` | number | `(0, 0.05]` | `0.02` | 单笔最大亏损（占总资金） |
| `max_position_pct` | number | `(0, 1]` | `0.10` | 单笔最大仓位（占权益；**由闸门在复核时落实**，见卡 9-1） |
| `stop_distance_pct` | number | `(0, 1]` | `0.02` | 止损距离基准 |
| `time_stop_days` | integer | `>= 0` | `5` | 时间止损天数 |
| `anchor_symbols` | string[] | 非空字符串 | `["DXY","NDX","US10Y"]` | 第 0 层相关性锚 |
| `blackout_events` | string[] | 非空字符串 | `["FOMC","CPI","NFP"]` | 第 10 层黑名单事件名 |
| `discipline` | object | 见 §4 | 见 §4 | 第 9 层纪律参数 |
| `fuel_source` | string | `snapshot/volume_profile/coinglass` | `snapshot` | 第 3 层燃料来源；`volume_profile` = 成交密集区代理（见 §3.1） |
| `fuel_bins` | integer | `(1, 500]` | `24` | 成交密集区分桶数（仅 `volume_profile` 生效） |
| `fuel_lookback_bars` | integer | `(1, 1000]` | `168` | 成交密集区回看根数（同时决定 K 线请求上限） |

### 3.1 燃料口径：清算热图 vs 成交密集区（**别混为一谈**）

| 来源 | 是什么 | 时间性 | 本仓如何标注 |
|---|---|---|---|
| 清算热图（CoinGlass / 快照） | **待爆仓的强制平仓量** | 还没发生（将来的市价单） | `fuel_source="snapshot"`；zone 的 `source` 由数据源给 |
| 成交密集区（volume profile） | **已成交的换手量**（量 × 典型价） | 已经发生（过去的成交） | `fuel_source="volume_profile"`；zone 一律 `source="volume_profile"`、`quality="MEDIUM"` |

- 引擎按 `FUEL_QUALITY_WEIGHT={"HIGH":1.0,"MEDIUM":0.7,"LOW":0.4}` 给代理数据打折，
  面板标题也会改口成"成交密集带"，不会渲染成"清算区"。
- 代理的 `side` 只是方向标签：**现价上方 → `short`，下方 → `long`**，不代表那里真有清算单。
- 数据不足（可用 K 线 < `fuel_bins`、价格区间退化、缺 `high`/`low`）时返回**空燃料**，
  绝不硬造 zone；`fuel_source="snapshot"`（默认）行为与 Phase 1 完全一致。

> **待解锁**（卡 4-2 落地后再写入本文件，届时本表同步扩充）：
> `currency`、`bars_required`、`reduce_on_high_surprise`、`blackout_minutes_before/after`、
> `stop_method`、`atr_multiplier`、`target_method`、`fuel_min_strength`、`fuel_max_distance_pct`、
> `weekly_trend_method`、`dxy_rising_block_long`、`programmatic_report_filed`。

## 4. `discipline` 子结构

| 字段 | 类型 | 范围 | 默认 |
|---|---|---|---|
| `max_trades_per_day` | integer | `>= 0` | `3` |
| `cooldown_after_loss_minutes` | integer | `>= 0` | `60` |
| `no_trade_after_consecutive_losses` | integer | `>= 0` | `3` |

同样支持部分覆盖，未知键报错。

## 5. 错误契约（`SnapshotValidationError`）

| 情形 | `field` | `detail` 片段 |
|---|---|---|
| 文件不存在 | `instrument_params` | `无法读取文件 <path>` |
| JSON 语法错误 | `instrument_params` | `JSON 解析失败：<msg>（第 N 行）` |
| 顶层不是对象 | `instrument_params` | `必须是 JSON 对象` |
| 未知键 | `instrument_params.<key>` | `未知参数键` |
| 未知子键 | `instrument_params.discipline.<key>` | `未知参数键` |
| 类型不符 | `instrument_params.<key>` | `必须是数字 / 整数 / 非空字符串 / 字符串数组` |
| 枚举越界 | `instrument_params.<key>` | `必须是 [...] 之一` |
| 数值越界 | `instrument_params.<key>` | `必须位于 (low, high]` / `不能为负数` |
| 品种未注册 | `instrument` | `未知品种：<name>` |

## 6. 新增一个品种（3 步）

1. 在 `services/adapters/` 加适配器（或复用现有）并在 `_REGISTRY` 注册 1 行；
2. 在 `data/instruments/` 加 `<instrument>.json`（只写差异即可）；
3. `uv run pytest` + `uv run python -m structure_sentinel.api --instrument <name> --snapshot data/sample_snapshot.json`。

## 7. 修改参数的纪律

- 只改 JSON、不改代码：`max_leverage` 等风控数字改完**立即生效**，无需发版；
- **禁止**为了让某个测试变绿去改 JSON 里的黄金样本相关值（`data/sample_snapshot.json` 与本目录互不影响）；
- 每次改参数都要在 PR 描述里写明"为什么改、改了哪个品种、影响哪一层"。

## 8. 回测成本模型（`CostModel`，卡 4-7）

回测的成本假设**不写在品种 JSON 里**（品种 JSON 只管风控），由回测入口显式传入，
避免"某个品种的配置悄悄改变了回测结论"。

| 字段 | 单位 | 含义 | 默认 |
|---|---|---|---|
| `spread_bps` | bps（万分之一） | 买卖价差，开平各一半 | `0.0` |
| `slippage_bps` | bps | 滑点，开平各一半 | `0.0` |
| `commission_bps` | bps | 手续费，开平各收一次 | `0.0` |
| `financing_bps_per_day` | bps/天 | 资金费（持仓天数计价） | `0.0` |
| `adverse_fill` | bool | 是否按最坏价成交（多 `high` / 空 `low`） | `False` |
| `declared` | bool | **是否已显式声明成本** | `False` |

规则：
1. 单边成本 = `(spread_bps + slippage_bps) / 2 / 10000`，买入永远上浮、卖出永远下浮；
2. 手续费与资金费从**净收益**里扣，价差滑点已含在成交价内（不重复扣）；
3. `declared=False` 时卡 4-12 判 `NOT VERIFIED`——**零成本 ≠ 成本已核验**；
4. CLI 对应参数：`--spread-bps` / `--commission-bps` / `--adverse-fill`。

## 9. 金属与商品期货的品种口径（卡 4-6）

### 9.1 交易时段（UTC）

| 类别 | 窗口 | 说明 |
|---|---|---|
| 金属（gold/xag） | `07:00–21:00` | 伦敦/纽约时段；其余闭市 |
| 商品（rebar/soybean_meal） | `01:00–07:00` + `13:00–15:00` | 日盘 09:00–15:00 CST、夜盘 21:00–23:00 CST |
| 加密（btc/eth） | `00:00–24:00` | 7×24 |

`is_holiday_eve=True` 时**夜盘一律关闭**（起点 ≥12:00 的窗口），日盘照常。

### 9.2 合约乘数（每手标的数量）

| 品种 | 乘数 | 位置 |
|---|---|---|
| rebar（螺纹钢） | 10 吨/手 | `commodity.CONTRACT_MULTIPLIERS` |
| soybean_meal（豆粕） | 10 吨/手 | 同上 |
| gold（黄金） | 100 盎司/手 | `metal.CONTRACT_SIZE_OZ` |

名义额 = 持仓变化（手） × 乘数 × 最新价。**改乘数只改这两处常量**，不要散落到代码里。

### 9.3 合规状态

商品期货 `compliance_status="REPORT_REQUIRED"`，是否放行由 `RiskGate` 依
`params.programmatic_report_filed` 判定：实盘未报备 → `REJECT("COMPLIANCE_NOT_FILED")`；
纸交易放行但 `reason="PAPER_BYPASS_COMPLIANCE"`（写进日志，便于复盘）。
品种 JSON 里把 `programmatic_report_filed` 改成 `true` 才会放行实盘。

## 10. 组合级风控（卡 4-11）

### 10.1 参数文件 `data/portfolio.json`

| 字段 | 默认 | 含义 |
|---|---|---|
| `max_total_risk_pct` | 0.06 | 组合总敞口上限（= Σ 新开仓 + 已持仓） |
| `max_single_instrument_pct` | 0.10 | 单品种敞口上限（含已持仓） |
| `max_correlated_pct` | 0.15 | 同相关组合计上限 |
| `correlation_zero_multiplier` | 0.5 | 相关性归零时在已缩放结果上**再乘**的系数 |
| `max_open_positions` | 4 | 同时持仓笔数上限（只拦新开仓） |

**敞口口径** = `position_size_pct × leverage`（2 倍杠杆的小仓位同样占风险预算）。

### 10.2 行为约定

- 组合层**只缩不放**：`scale ∈ [0, 1]`，永远不会因为"组合优化"而加杠杆；
- 拒绝 = 该计划变为 `decision="NO_TRADE"` + `no_trade_reason`（不是把仓位写成 0）；
- 多个约束同时命中时取**最严者**（`min` 链），原因常量按固定优先级报告；
- 未注入 `EngineInput.portfolio` 时整层跳过，`reasoning["layer_11_portfolio"] == "SKIPPED"`；
- **卡 8-19 起已接线**：`services/decision.py::build_engine_input` 的**三条返回路径**（file / 加密 live 合并 / 非加密 live）
  都会注入 `PortfolioContext`——参数读本文件（`state_store.DEFAULT_PORTFOLIO_PARAMS` → `load_portfolio_params`），
  状态读 `<state_dir>/portfolio.json`（`state_dir` 来自 CLI `--data-dir`，缺省 = 空态不读文件）；
  **适配器自带 `portfolio`（非 `None`）时保留其值**，不覆盖。

### 10.3 状态文件 `data/state/portfolio.json`

```json
{"open_risks": [["BTCUSDT", 0.02]], "correlation_group": {"BTCUSDT": "crypto"}, "correlation_zero": false}
```

读写入口：`state_store.load_portfolio_state(data_dir)` / `save_portfolio_state(data_dir, state)`；
文件缺失 = 空态，坏数据一律结构化报错（含字段路径）。
卡 8-19 起 `build_engine_input` 会调用 `load_portfolio_state(state_dir)`（`state_dir` 来自 `DecisionRequest.state_dir`，
即 CLI `--data-dir`）；回测（`services/backtest_inputs.py`）**不注入**组合上下文（D5）。

---

## 11. 统一决策入口 `--plan`（卡 6c）

一条命令走完 **取数 → 十层引擎 → 风控闸门 →（可选）纸交易记账**。

```bash
# 只看结论（不写任何文件）
uv run python -m structure_sentinel.api --plan --snapshot data/sample_snapshot.json

# 机器读
uv run python -m structure_sentinel.api --plan --format json --snapshot data/sample_snapshot.json

# 连状态一起用（启用 L9 纪律层）+ 允许记账
uv run python -m structure_sentinel.api --plan --record --data-dir data/state \
  --snapshot data/sample_snapshot.json

# 闸门不放行时让脚本失败（返回 5）
uv run python -m structure_sentinel.api --plan --fail-on-reject --snapshot data/sample_snapshot.json
```

> `--out` 仅面板模式支持：计划模式不落盘快照，传了会直接返回退出码 2（不静默忽略）。
>
> **卡 8-12**：`--source live` 对**非加密品种**（如美股 `nvda`）不需要 `COINGLASS_API_KEY`，也**不读基准快照**
> （`event/scenarios` 为空是如实结果，不会把默认 BTC 快照的事件/情景串进来）；加密 live 仍用基准快照保留人工事件/情景。

### 11.1 输出字段（`DecisionView`）

| 字段 | 含义 |
|---|---|
| `decision` / `no_trade_reason` | 引擎结论与层号原因（如 `L5_ODDS_BELOW_THRESHOLD`） |
| `gate_status` / `gate_reason` | `APPROVE` / `REJECT` / `NEED_CONFIRM` + 原因 |
| `entry_price` / `stop_loss` / `take_profit` / `position_size_pct` / `leverage` | `NO_TRADE` 时全为 `null` |
| `data_gaps` | **未提供的输入**：`macro` / `state` / `bars` / `events` / `capital`（file 模式恒为五项全缺；有 `bars` 时 `state` 不再单列，L0.5 自行推导） |
| `notes` | 记账结果或"为什么没记账" |

> 人读文本里的 `缺数据` 行会带上层号（如 `macro(L0 未生效)、bars(L6 未生效)`），
> 让人一眼看出"哪一层因为缺数据没跑起来"；JSON 只保留原始字段名，层映射由
> `services.decision.gap_layers()` 提供（唯一事实来源）。

### 11.2 退出码

| 码 | 含义 |
|---|---|
| 0 | 出结论（`TRADE` 与 `NO_TRADE` 都算成功） |
| 2 | 输入错误（快照非法、未知品种、`--live-trading`、`--record` 缺 `--data-dir`） |
| 3 | 数据源不可用 |
| 5 | 传了 `--fail-on-reject` 且闸门非 `APPROVE` |

### 11.3 记账规则（`--record`）

- 只有 `decision=TRADE` **且** `gate=APPROVE` 才写 `data/state/trades.jsonl` 并 `trades_today += 1`；
- 幂等：同一决策的指纹写入 `TradeState.last_decision_id`，重复执行 → `notes` 为 `已记账（重复）`，日志不增行；
- 若上一次"日志已写、状态未存"（`save_state` 抛错），重试只**补登状态**（`notes` 为 `已记账（补登）`），不会重复追加日志；
- 旧 `data/state/<instrument>.json`（无 `last_decision_id`）与旧 `trades.jsonl`（无 `decision_id`）**仍可读**，缺失按 `null` 处理。

### 11.4 限制（刻意为之）

- `--live-trading` 一律拒绝（实盘属卡 4-10，需二次批准）；
- file 模式只支持加密品种（`btc`/`eth`）：其他品种的合约约束需 live 报价派生；
- live 模式下（加密）`bars` 走 Binance 公共域、`macro`/`events` 需 `FRED_API_KEY`；
  任一源不可用只让对应字段降级为空，`data_gaps` 会明说，不会假装通过。
- 非加密 live（美股/金属/商品）直接使用适配器的实时数据（美股：GEX + 日线，ETF 占位降级为 `None`），不读基准快照、不要求 `COINGLASS_API_KEY`。

### 11.5 live 数据源与环境变量（卡 7-1）

| 项 | 值 | 说明 |
|---|---|---|
| K 线 | `GET https://data-api.binance.vision/api/v3/klines` | 币安官方公共数据域，**无需 key**（`api.binance.com` 与 `fapi` 在国内/部分网络不可达，故不用） |
| K 线条数 | `max(params.bars_required, 2 × thresholds.bars_confirmation)` | BTC 默认 100 根 1h |
| 宏观序列 | `DTWEXBGS` / `DGS10` / `DFII10` | 广义美元指数 / 10Y 名义 / 10Y 实际（**`DTWEXBGS` 不是 ICE 的 DXY**，量级不同，勿混用） |
| 事件日历 | FRED `release/dates`（`release_id` 10=CPI、50=NFP、101=FOMC）+ OPEX 算法 | 每月第 3 个周五 20:00 UTC 为期权到期，纯算法生成 |
| `FRED_API_KEY` | 环境变量 | **只从环境读**，缺失时 `macro` 与 `events` 降级为空并在 `data_gaps` 显式列出；**禁止**写进仓库/日志/fixture |
| `IV_HISTORY_DIR` | 环境变量（缺省 `data/history/iv`） | 卡 8-15：IV 滚动历史 JSONL 目录（`<SYMBOL>.jsonl`，gitignore；测试打桩到临时目录） |
| `FINRA_MIRROR_URL` | 环境变量（缺省 `raw.githubusercontent.com/…/data/finra/finra/short_volume/latest.json`） | 卡 8-16：FINRA 卖空量镜像地址（GitHub Actions 每日推到 `data/finra` 分支；`us_stock` 只读不写；失败 → `short_volume_ratio=None`） |

### 11.6 L4 资金面（卡 7-2）

| 项 | 值 | 说明 |
|---|---|---|
| 资金费率 | `fapi/v1/premiumIndex.lastFundingRate` | 小数（`-0.0035` = -0.35%），负值=空头付费 |
| 持仓量 | `futures/data/openInterestHist.sumOpenInterestValue` | **USD 名义额**（不是币数）；`limit=2` 才算得出变化率 |
| CVD（代理） | `futures/data/takerlongshortRatio` 的 `Σ(buyVol − sellVol)` | **代理**，`FundingFlowSnapshot.cvd_proxy=True` 标记 |
| 多空比 | `futures/data/globalLongShortAccountRatio.longShortRatio` | 账户口径（>1 表示多头账户更多） |
| **拿不到的两项** | 强平占比、ETF 净流入 | 免费源没有 → 字段留 `None`，判定层降级 `conflict`（不许填 0） |

`data_gaps` 的 `capital` 一项按品种口径取：

- **加密**：L4 的输入是 `market.funding`，有它就**不算缺**；
- **股票/金属/商品**：L4 的输入是 `EngineInput.capital`（`CapitalFlow`）。

> 免费源全线失败时：`market.funding` 退回快照里的值（付费源可能已提供）；
> 快照也没有 → `data_gaps` 报 `capital`，且 L4 输出 `conflict`（附"缺 X"说明）。

> 卡 8-14：引擎 L4 已按**数据是否存在**分流——`market.funding` 非空走 `classify_flow`；否则 `EngineInput.capital`
> 非空走 `classify_capital_flow`（只出「缺项 + 已有事实」，恒 `conflict` 且 `degraded=True`）；
> `degraded=True` 的 `conflict` **不再发** 「资金流向指标互相矛盾」review 告警（那是真矛盾 `degraded=False` 才发的）。

> FRED 只给日期不给时刻，窗口时刻按发布惯例补齐：CPI/NFP `13:30Z`（30 分钟），FOMC `19:00Z`（60 分钟）。
> 这三行是**口径常量**（`services/sources/calendar.py` 的 `DEFAULT_TIMES_UTC`），不是观测值。

> 卡 8-15（IV 分位）：`us_stock` 用 CBOE 链的 `data.iv30`（30 天 IV，**百分点** —— 50.497 表示 50.5%）
> 写入滚动历史 `data/history/iv/<SYMBOL>.jsonl`，并把「当日值在**当日之前**历史中的**严格小于**分位」
> 填进 `CapitalFlow.iv_percentile`（0–100）；样本 `< MIN_SAMPLES`（20）→ `None`；IO / 坏行 → warning + `None`。
> 只做数据填充，**不参与任何判定**（`capital` 里引擎只读 `gex_flip_level` 的现状不变）。

> 卡 8-15b（IV 冷启动回填，离线命令）：
> `uv run python scripts/backfill_iv_history.py --symbol NVDA --days 30`
> —— 逐日窄查询 DoltHub `post-no-preference/options`（区间查询会 `context deadline exceeded`），取「到期 20–45 天、
> `|delta−0.5|` 最小」的 call 的 `vol×100`（**近似口径** `dolthub_atm30_approx`，与 CBOE `iv30` 有约 +10% 系统偏差，
> 只用于冷启动）→ 只补**缺失日**写入同一 `data/history/iv/<SYMBOL>.jsonl`（已有 live 值不覆盖）。

> 卡 8-17（ETF 份额快照，日频命令）：`uv run python scripts/snapshot_etf_shares.py --tickers SPY,QQQ,IVV`
> → 写 `data/history/etf_shares/<TICKER>.jsonl`（gitignore）；`shares_est = assets_usd ÷ price`（**估算**，非官方份额）、
> `flow_usd_est = Δshares_est × price`；只服务 ETF 级，**不接 `us_stock`**。
