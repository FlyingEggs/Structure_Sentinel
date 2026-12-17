# 评估记录 · 多时间框架（MTF）主张的事实核对

> 关联：卡 7-5（`docs/task-cards/card-7-5-real-history-calibration.md`）、
> `docs/reports/card-7-5-btc-1h-calibration.md`、`docs/architecture.md` §2/§6/§8/§15。
> 结论用途：**确定下一张卡的优先级**，不是方案批准书。

## 1. 被评估的主张

「框架的层是频率无关的；BTC 的 1h 信号没被抓到，是因为 **L1 没配『日线定状态 + 1h/4h 找入场』**、
L6 写死『30 分钟观察』、L3 燃料区没在 1h 图上重算；补一个 `timeframe_alignment` 配置层
（`config/global.yaml`）就能覆盖 1–2 天波段场景。」

## 2. 逐条核对（以代码/实测为准）

| 主张 | 代码事实 | 判定 |
|---|---|---|
| 层是频率无关的 | 引擎只读 `EngineInput.bars`（`engine/layers/confirmation.py:23`、`market_state.py:33`），不读时间戳 | ✅ 基本成立；**例外**：`time_stop_days`（L8 截止）与 `discipline.max_trades_per_day` / `cooldown_after_loss_minutes`（L9）是**日历时间**，不是 bar 数 |
| L1 之前没配、所有层默认日线 | `binance.py`: `INTERVAL = "1h"`；`btc.json`: `bars_required` 默认 100 根 1h、`fuel_lookback_bars = 168`（7 天）；`fragility_metrics.py`: `BBW_PERIOD = 20`（20 小时）；`params.timeframe` 在架构 §6 标注**「无决策」** | ❌ **错**：BTC 全链路本来就跑 1h；缺的不是「频率」而是**按层切周期**的契约能力 |
| L6 写死「30 分钟观察」 | L6 = `bars_confirmation`(2 根) + `volume_multiplier`(1.5×) + `retest_tolerance_pct`(0.3%)（`engine/layers/confirmation.py`）。「30 分钟」只出现在 L10 的 `blackout_minutes_before/after = 30` | ❌ **错**：无此常量；要改的是这三个阈值的**单位语义** |
| 补 1h 配置就能抓住 | 7-5 的校准**就是 1h**（35424 根 / 1476 天）：6 点网格**期望全负**（PF 0.20、期望 −1.23%/笔）；把 `odds_threshold` 提到 2.0 后更差（−0.0127 / −0.0148） | ❌ **被实测否证**：1h 早就跑过，问题不在「有没有 1h」 |
| BTC 的 L3 实时能看到 1h 燃料区 | 线上 `btc.json` `fuel_source = "snapshot"`（Coinglass 快照）✅；**回测**只能走 `volume_profile` 代理（`services/backtest_inputs.py` → `sources/volume_profile.py`，24 桶 / 168 根），无历史清算热图 | ⚠️ **半对**：live 成立；**历史上无法验证**（卡 7-2 已写「代理 ≠ 真热图、quality=MEDIUM」） |
| 写 `config/global.yaml` | `docs/architecture.md` §15 第 11 条：**拒绝 YAML**（3.10 无 `tomllib`、`pyyaml` 非声明依赖）；配置只走 `Thresholds` / `InstrumentParams`（JSON，有金标快照测试） | ❌ **违反已冻结决策**；矩阵只能进 JSON/Thresholds 结构 |
| 商品龙虎榜 T+1 只能做背景，用实时基差补 | `services/sources/` 下**没有**基差/月差源（只有 `cftc/eastmoney/exchange/gex/etf_flow/...`） | ✅ 判断对，但**要先建数据源**，不是改配置 |

## 3. 真正缺的两样东西

1. **跨周期口径**（不是「频率」）：
   - `EngineInput` 只有**一份** `bars`，全仓仅 3 处消费（L0.5 的 `2*ADX_PERIOD` 门槛、L6、`bars_confirmation`）。
     要「周线/日线定状态 + 1h 触发」，要么改 `models/contracts.py` 契约 + 6 层签名（跨文件、破 import-linter 需要重审契约），
     要么**不让 engine 感知多周期**：由 adapter/services 把大周期结论算成 `MacroState.trend`（L0）、`MarketState.regime/atr_pct`（L0.5）、
     `FragilityInput`（L3.6）——**这些字段已经存在，L3/L6 继续吃 1h bars，零契约改动** ← 推荐这条。
   - bar-count 常量换周期会换含义：`bars_confirmation=2`、`volume_multiplier` 的基线窗口、`fuel_lookback_bars=168`、
     `BBW_PERIOD=20`、ADX/ATR 的 14 根、7-5 的 `DEFAULT_WINDOW_BARS=200`（1h 上是 **8.3 天**，日线上是 200 天）。
     要换周期，必须同时给一套 per-timeframe 的阈值集，否则只是「换了图、数没换」。
2. **可验证的数据**：BTC 的历史清算热图不可得 → 1h 燃料区的判决只能靠纸交易；商品基差源尚未存在。

## 4. 优先级（由 7-5 的读数决定）

| 顺序 | 事项 | 依据 |
|---|---|---|
| **1** | **R:R（赚赔比）下限**：`exit.py` 止盈 = **最近**燃料区、止损 = 固定 `stop_distance_pct=2%`，两者之间**没有任何 R:R 检查**；`pipeline.py:215-220` 的 `odds_threshold` 比的是 `fuel.asymmetry_ratio`（燃料/距离之比），**不是**赚赔比 ⇒ 目标 0.3% / 止损 2% 时 R:R=0.15，正对应 PF 0.20 的形状 | 卡 7-5 §7.4；本轮读码确认 → **卡 7-6** |
| 2 | 多时间框架（跨周期口径） | 需要新契约/数据，工作量大；且 7-5 未证明「换周期能救」，属**先验证再建** |
| 3 | 商品基差/月差数据源 | 尚无源，独立卡 |
| — | 纸交易 ≥50 笔 / 实盘 | 卡 4-10，需二次批准 |

## 5. 一句话

> 层是频率无关的、BTC 本来就跑 1h；缺的不是「1h 配置」，而是 ① **R:R 口径**（7-5 的 FAIL 指向这里，
> 且代码里确实没有任何一处比较止盈距离与止损距离）② 真正要「跨周期」时才需要的契约与数据。
> 先做 ①（卡 7-6），② 留到有证据说明「换周期能救」之后。

## 6. 补记（卡 7-6 落地后的实测，2026-12-17）

卡 7-6 已把 ① 做完（`Thresholds.min_reward_risk`，L8 之后的赚赔比闸门），并在同一条 1h 数据上复测：
**9 点网格（`odds_threshold × min_reward_risk`，最低门槛 1.0）全部 0 笔成交 → `INSUFFICIENT / NO_CANDIDATE`**
（详见 `docs/task-cards/card-7-6-reward-risk-floor.md` §7.2 与
`docs/reports/card-7-6-btc-1h-rr-recalibration.md`）。

含义：「止盈取**最近**燃料区（24 桶 volume_profile 的最近一档 ≈ 0.2–0.4%）vs 止损固定 2%」
在 1h 上**结构性地达不到 1:1**，所以补 R:R 闸门只会把成交清零——**下一张卡要动的是目标或止损口径**
（目标顺延到满足 R:R 的燃料区 / 按 R 倍数设目标；或把 `stop_distance_pct` 换成结构·ATR 口径），
而不是继续在阈值上微调，更不是上多时间框架。

**再补记（卡 7-7，2026-12-17）**：两条口径都已落地并复测（`docs/task-cards/card-7-7-exit-target-stop-caliber.md` §7.2）——
PF 从 0.20 抬到 **0.91–0.95**、样本外首次转正（ATR×3.0：OOS PF 1.12、expectancy 0.0154 ≈ **+0.15%/笔**），
但仍未达到 §10.3 的 PASS 门槛（PF >1.5）。下一张卡的方向是 **L8 的 trailing stop / 分批止盈**（或入场侧 L5/L6 收紧）
与成本敏感性，**不是**多时间框架。

**再补记（卡 7-8，2026-12-17，含 R 基准修正后重跑）**：`trail_trigger_r` / `trail_distance_r` 已实现并在同一份 1h 数据上跑
9 点网格（`min_reward_risk × trail_trigger_r`，ATR×3）+ 4 组成本敏感性，读数见卡 7-8 §7.2/§7.3。
**修正后**（`R` 必须用初始止损，见卡 7-10 §7.5.1）选中点 `min_reward_risk=2 / trail_trigger_r=1` 的 OOS PF **1.1753**、
MDD 3.74%，仍 FAIL。**方向仍然不是多时间框架**。

**再补记（卡 7-9，2026-12-17，含 R 基准修正后重跑）**：把 7-8 的出场口径钉住后重扫**入场侧**（`odds_threshold ×
volume_multiplier` 9 点）：`volume_multiplier` 收紧**反而降 PF**（2.5 → 0.98–1.01、4.0 → 0.87–0.91），
`odds_threshold=2.0` 样本内最好（PF 1.0972）但 **OOS 1.0868 < 7-8 的 1.1753** ⇒ 不采纳。**阈值旋钮的空间已扫完**。

**再补记（卡 7-10，2026-12-17）**：**分批止盈**（6 点，`partial_take_profit_r × partial_fraction`）落地并复测：
6 点全 FAIL，**选优落在"关闭"**（PF 1.0706 → 分批后 1.0301/1.0468/1.0097/1.0350）；分批把胜率抬起来（0.4961 → 0.5253 @r=1.0）
但把本该跑到 ≥2R 的仓位锁在 1R/1.5R，PF 反而变差。实现期还发现并修掉了 R 基准缺陷（7-8 trailing 的棘轮，见卡 7-10 §7.5.1），
7-8/7-9/7-10 三张表**全部按修正后重跑**；`expectancy` 的单位误读也一并更正（卡 7-10 §7.5.2）。
**下一步选项**：多时间框架（需数据/契约）或重审 L2/L3 的**代理质量**（回测用 volume_profile 代理而非真清算热图）——
**依然不是"再调阈值"**。


