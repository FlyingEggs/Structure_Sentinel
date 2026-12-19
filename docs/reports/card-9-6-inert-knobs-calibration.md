# 卡 9-6 · 新旋钮（L3 形态 / 锚定 / 螺旋）校准实测：不可区分 → 保持默认关闭

> 生成命令（2026-12-19，本机 Windows）：
>
> ```bash
> uv run python scripts/fetch_history.py --symbol BTCUSDT --interval 1h \
>     --start 2022-12-01 --end 2026-12-19 --out data/history/btc_1h.csv
> # rows=35496 first=2022-12-01T00:00:00+00:00 last=2026-12-19T00:00:00+00:00
> # span_days=1479.00 sha256=f4cee57405b7713d755477d6910dda3f480461e016f9b130567a59048bb63575
>
> uv run python scripts/calibrate.py --data data/history/btc_1h.csv --instrument btc \
>     --spread-bps 2 --commission-bps 4 \
>     --grid-file docs/reports/card-9-6-knobs-low-grid.json  --report docs/reports/card-9-6-inert-knobs-low
> uv run python scripts/calibrate.py --data data/history/btc_1h.csv --instrument btc \
>     --spread-bps 2 --commission-bps 4 \
>     --grid-file docs/reports/card-9-6-knobs-high-grid.json --report docs/reports/card-9-6-inert-knobs-high
> ```

## 1. 目的

卡 8-7 引入 5 个默认 1.0 的乘数：`gamma_positive_wall_factor` / `gamma_negative_wall_factor` /
`anchor_conflict_odds_multiplier` / `anchor_conflict_position_multiplier` / `spiral_position_multiplier`。
本卡按 7-8 的现行口径（`calibrate.py`、成本 2/4、`zones_from_bars=True`）试校准，看能否决定启用与否。

## 2. 两组网格（每次只把 5 个键一起放到同一个极端值）

| 组 | 网格文件 | 5 个键取值 |
|---|---|---|
| low | `card-9-6-knobs-low-grid.json` | 全 **0.5** |
| high | `card-9-6-knobs-high-grid.json` | 全 **2.0** |

（5 键 × 2 值 = 32 点 > `MAX_GRID_POINTS=24`，不能塞进单次笛卡尔积；且 `CALIBRATION_GRID` 属 7-10 的 6 点网格语义，
本卡不往里面加，改用 `--grid-file`。）

## 3. 读数：两组**逐字段相同**

| 指标 | low（全 0.5） | high（全 2.0） | 是否相同 |
|---|---|---|---|
| in-sample trades | 563 | 563 | ✅ |
| in-sample win_rate | 0.3872 | 0.3872 | ✅ |
| in-sample profit_factor | 0.9301 | 0.9301 | ✅ |
| in-sample expectancy | -0.0087 | -0.0087 | ✅ |
| in-sample max_drawdown | 0.0838 | 0.0838 | ✅ |
| in-sample final_equity | 95.1210 | 95.1210 | ✅ |
| out-of-sample trades | 126 | 126 | ✅ |
| out-of-sample win_rate | 0.4048 | 0.4048 | ✅ |
| out-of-sample profit_factor | 1.0052 | 1.0052 | ✅ |
| out-of-sample expectancy | 0.0006 | 0.0006 | ✅ |
| out-of-sample max_drawdown | 0.0352 | 0.0352 | ✅ |
| out-of-sample final_equity | 100.0801 | 100.0801 | ✅ |
| verdict | FAIL（`WIN_RATE_BELOW_45`, `PROFIT_FACTOR_BELOW_1_5`） | 同左 | ✅ |
| audit_verdict | PASS | PASS | ✅ |

`thresholds_hash` 不同（`1826c1e3…` vs `2ba1f5f4…`）**只因为 5 个字段本身的取值不同**，不代表行为不同。

**结论：两组读数完全相同 → 这些旋钮在当前回放里走不到任何取值分支，无法校准**
（`select_best` 的 tie-break 在读数相同的情况下选谁都一样，属假校准，不采纳）。

## 4. 为什么不可区分：回放输入里没有触发条件

`services/backtest_inputs.py::build_engine_inputs` 只产出 `market` + `bars`，其余字段为默认值：

| 旋钮 | 需要什么才会生效 | 回放里有吗 |
|---|---|---|
| `gamma_positive_wall_factor` / `gamma_negative_wall_factor` | `fuel_type == "GAMMA_HEDGE"` **且** `gamma_regime`（来自 `CapitalFlow.gex_flip_level`）为 POSITIVE/NEGATIVE | ❌ 分区来自 `volume_profile` 代理 → `fuel_type=UNKNOWN`；`capital=None` → `gamma_regime=UNKNOWN` |
| `anchor_conflict_odds_multiplier` / `anchor_conflict_position_multiplier` | `FundamentalAnchor` 与方向相反（`evaluate_anchor == CONFLICT`） | ❌ `fundamental_anchor=None` → 恒 `UNKNOWN` |
| `spiral_position_multiplier` | `FragilityInput.spiral_trigger is True` | ❌ `fragility=None` → 走不到 `_apply_spiral` |

正向对照（`tests/test_neutral_multipliers.py::test_gamma_wall_factor_bites_when_inputs_exist`）：
手工给 `fuel_type="GAMMA_HEDGE"` + `gex_flip_level=105`（价格 100 → 负 Gamma），把
`gamma_negative_wall_factor` 从 1.0 改到 2.0 后 `TradePlan` **确实变化** —— 线是通的，只是回放没有这套数据。

## 5. 数据前置清单（要开始校准，至少得先有其中一项）

1. **历史 GEX / gamma flip**：`CapitalFlow.gex_flip_level` 的历史序列（当前只有 CBOE 实时期权链 + `iv30` 滚动历史，没有 GEX 历史）；
2. **历史 `GAMMA_HEDGE` 分区**：历史期权墙（Call Wall / Put Wall）而非 `volume_profile` 代理；
3. **`FundamentalAnchor` 历史**：估值分位（可用 SEC `companyfacts` 滞后推算）与盈利修正方向（目前无免费源）；
4. **`spiral_trigger` 历史**：资金费率极端 / 保证金上调 / OI 分位等螺旋触发器的历史序列。

## 6. 判定与后续

- 5 个旋钮**保持默认 1.0（全部关闭）**；不改 `Thresholds` 默认值与 `CALIBRATION_GRID`；
- `tests/test_neutral_multipliers.py` 钉住「无输入 → 不敏感」（21 个参数点 + 1 条正向对照）：
  将来把上述数据接进回放后，这条测试**会红** —— 那正是「可以开始按本卡方法校准」的信号；
- 数据到位后的网格设计建议：一次只动一个键（`--grid-file` 单键 3 点），避免 24 点上限与交互混淆。
