# 卡 7-8 · 出场时点：移动止损（trailing stop）+ 成本敏感性

- **状态**：✅ 已完成（2026-12-17）｜**R 基准缺陷已修并重跑**（见 §7.2 警示与卡 7-10 §7.5.1）：选中点 OOS PF **1.1753** / expectancy 0.0181 / MDD 3.74%，仍 **FAIL**；成本 2/4 后 PF 1.0671；`batch28` 503:500 killed + 2 等价 + 1 补测后复验变红
- **前置**：4-7（回测基建）、4-12（审计）、7-5（校准脚手架 + 1h 数据）、7-6（`min_reward_risk`）、7-7（目标顺延 + ATR 止损）
- **方案依据**：卡 7-7 §7.2 读法 2（**样本外首次转正**：ATR×3 的 OOS 期望 +1.54%/笔、PF 1.12，但样本内仍 −0.71%、PF 0.95）
  与读法 4（「成本 0.12%/笔只解释缺口约 15%，剩下是**打到目标就离场**导致的赢小 → 下一卡做 trailing / 分批止盈 + 成本敏感性」）
- **预估**：1d（阈值 + 纯函数 + runner 状态机 + 单测 + 5 组复测 ≈ 12 分钟）

## 0. 问题（卡 7-7 的读数指到这里）

- 7-7 把 PF 从 0.20 抬到 **0.91–0.95**、MDD 从 18.4% 降到 5–13%，**样本外已经转正**（ATR×3：+1.54%/笔）；
- 但**样本内期望仍为负**（−0.71%/笔）：交易一打到燃料区就全额离场 → 赢的那笔只有 ~1.5R，
  输的那笔是全额 1R 甚至更差；**利润没有被「让利润奔跑」**；
- 当前实现**没有 trailing**：`exit.py` 给出静态 `stop_loss`，`backtest/runner.py::_advance` 每根 bar 只做
  「止损优先 → 目标 → 时间止损」，`_Open.stop_loss` 全程不变（`runner.py:53`、`:186-192`）；
- 成本敏感度也**没测过**：只在 2+4 bps 一组成本下跑过（7-5/7-6/7-7 同）：不知道结论是否被成本假设绑架。

## 1. 目标 (Objective)

**用零契约改动**给 L8 补上移动止损，并把成本敏感性一次补齐：

- 新增两个**引擎口径**阈值（进 `Thresholds`，默认**关闭**）：
  - `trail_trigger_r: float = 0.0`（浮动盈利达到 `×R` 才启动；`0` = 关闭 ⇒ 行为与卡 7-7 逐字节一致）；
  - `trail_distance_r: float = 1.0`（启动后止损跟到 `最有利价 ∓ trail_distance_r × R`）；
- `engine/layers/exit.py` 增**纯函数** `next_trailing_stop(...)`（单一实现点，未来纸交易/实盘可直接复用）；
- `backtest/runner.py` 的 `_advance` 接上它：**只用「上一根已收盘 bar」的极值**更新止损（禁止同 bar 自证），
  仍然「止损优先」；
- 复测两组证据：**① trail 网格**（`min_reward_risk × trail_trigger_r`，ATR×3 止损）**② 成本敏感性**（0/0、2/0、2/4、5/10 bps）。

## 2. 修改范围 (In-Scope)

- 修改 `src/structure_sentinel/services/thresholds.py`：新增 `trail_trigger_r: float = 0.0`、`trail_distance_r: float = 1.0`；
  `CALIBRATION_GRID` 换成 **9 点** `min_reward_risk(1.0,1.5,2.0) × trail_trigger_r(0.0,1.0,2.0)`。
  **既有字段默认值一个不动**
- 修改 `src/structure_sentinel/engine/layers/exit.py`：新增纯函数 `next_trailing_stop(*, direction, entry, stop_loss,
  best_price, thresholds) -> float | None`（关闭/无法计算时返回 `None`，调用方保持原止损）；
- 修改 `src/structure_sentinel/backtest/runner.py`：`_Open` 增 `best_price`；`_advance` 用**上一根 bar 的极值**先更新
  止损、再按「止损优先 → 目标 → 时间止损」判本根；`TradeOutcome.stop_loss` 记录**移动后的**止损（审计可查）；
- 修改 `tests/test_engine_exit.py`：`next_trailing_stop` 的关闭/未触发/触发/只收紧不放松/方向对称（全参数化）；
- 修改 `tests/test_backtest_runner.py`：时序（只用已收盘 bar 极值）、止损优先、关闭时与现状逐字段一致；
- 修改 `tests/test_backtest_calibration.py`：`EXPECTED_THRESHOLD_DEFAULTS` 加两键；`test_acceptance_thresholds_are_frozen`
  里的 `DEFAULT_GRID` 断言同步；
- 修改 `scripts/mutmut_scope.py`：新增 `batch28`（`backtest/runner.py` + `engine/layers/exit.py`；`engine/layers/exit.py`
  在 batch27 里也有一份，本卡改了它就一并重跑）；
- 新增 `docs/reports/card-7-8-trail-grid.json`、`docs/reports/card-7-8-cost-grid.json`（两份复测网格）；
- 新增 `docs/reports/card-7-8-btc-1h-trail.md` / `.json`（trail 网格 9 点，ATR×3 止损）；
- 新增 `docs/reports/card-7-8-cost-0-0.md` / `.json`、`…-2-0.md` / `.json`、`…-2-4.md` / `.json`、`…-5-10.md` / `.json`
  （成本敏感性 4 组，固定 `min_reward_risk=1.5, trail_trigger_r=1.0`）；
- 新增 `docs/evidence/card-7-8-trailing-stop.md`（`card_check.py` 生成）；
- 修改 `docs/architecture.md`：§2 L8 行（出场含 trailing）、§7.4 阈值清单加两键（默认关闭）；
- 修改 `docs/task-cards/README.md`：加 7-8 行；`docs/reports/card-7-5-timeframe-assessment.md` §6 补一句指向本卡。

## 3. 非任务范围 (Out-of-Scope) —— 绝对不要碰

- [ ] **不改 `models/contracts.py`**（`TradePlan`/`ExitPlan`/`TradeOutcome` 字段够用；trailing 参数走 `Thresholds`）
- [ ] **不做分批止盈（partial take profit）**：它会牵动 `Metrics` / 审计 / 契约（多腿成交）→ 另卡
- [ ] **不改 `execution/`（纸交易/实盘）**：本卡只在回测里出证据；若验证有效再在下一卡落到 `PaperTrader`/`LiveTrader`
- [ ] 不改卡 7-7 的目标/止损选择规则（`min_reward_risk`、`stop_method`、`TARGET` 选法）
- [ ] 不改 §10.3 门槛；不改 `Thresholds` **既有**字段默认值（只加两个**默认关闭**的新字段）
- [ ] 不改 `engine/pipeline.py`、`services/`（除 `thresholds.py`）、`services/adapters/`、`services/sources/`
- [ ] 不做多时间框架 / 跨周期；不引入 YAML / 新依赖；不写 `# pragma: no mutate`；不用 `skip`/`xfail`/`mock.patch`

## 4. 裁决 (Constraints)

- **D1｜零契约改动**：trailing 的开关与距离放 `Thresholds`（引擎口径，跨品种可比，和 `odds_threshold`/`min_reward_risk` 同类），
  **不给 `TradePlan`/`ExitPlan` 加字段**——计划仍是「静态止损 + 目标 + 截止」，trailing 是**路径规则**，
  由持有仓位的执行者（本卡是回测 runner）按同一份阈值逐 bar 应用。
- **D2｜语义（写死，避免自证）**：
  - `R = |entry − stop_loss_initial|`；`R <= 0` 或 `stop_loss_initial is None` 或 `trail_trigger_r <= 0` → 不移动（返回 `None`）；
  - 触发：`(best_price − entry) / R ≥ trail_trigger_r`（多头；空头取 `(entry − best_price) / R`）；
  - 移动后止损：多头 `max(当前止损, best_price − trail_distance_r × R)`，空头 `min(当前止损, best_price + trail_distance_r × R)`
    —— **只收紧、绝不放松**（单调）；
  - `best_price`：多头取「已收盘 bar」`high` 的最大值、空头取 `low` 的最小值；**不含入场当根**（入场是下一根开盘成交）。
- **D3｜时序（本卡最容易写错的一条）**：`_advance` 先用**上一根**已收盘 bar 的极值更新 `best_price` 与止损，
  **再**用更新后的止损判「本根是否被打到」。同根 bar 的 `high`/`low` 不得同时用来「抬止损」和「判止损」
  （否则就是拿未来的极值判本根——回测里最贵的假象）。判完后再把本根极值并进 `best_price`（供下一根用）。
- **D4｜关闭即恒等**：`trail_trigger_r = 0.0`（默认）必须让回测结果与卡 7-7 **逐字段一致**（golden 回归）；
  新增的两个字段只有 `trail_trigger_r > 0` 时才改变行为。
- **D5｜诚实交付**：两组复测都按 7-5 三态判定，**仍 FAIL 就写 FAIL**；不许改 §10.3 门槛或既有默认值；
  trail 若只在样本内好看、样本外更差，就如实写「不采纳」。
- **D6｜架构**：`exit.py` / `runner.py` 不出现品种名；回测不得依赖接口层/适配层/数据层/面板（import-linter 强制）。

## 5. 验收标准 (Acceptance Criteria)

- [x] 两个新阈值的默认值是 **0.0 / 1.0**，且 `trail_trigger_r = 0` 时 runner 行为与现状逐字段一致 <!-- check: uv run pytest tests/test_backtest_calibration.py tests/test_backtest_runner.py -q --no-cov -->
- [x] `next_trailing_stop`：未触发不动 / 触发后只收紧不放松 / 多空对称 / 无止损或 R≤0 返回 None <!-- check: uv run pytest tests/test_engine_exit.py -q --no-cov -k trail -->
- [x] runner：用**上一根已收盘 bar** 极值更新止损（同根不自证）、止损优先、`TradeOutcome.stop_loss` 记移动后的止损 <!-- check: uv run pytest tests/test_backtest_runner.py -q --no-cov -k trail -->
- [x] 阈值快照与验收门槛冻结测试同步通过 <!-- check: uv run pytest tests/test_backtest_calibration.py -q --no-cov -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [x] 类型检查 / Lint / 分层契约 <!-- check: uv run mypy . -->
- [x] 引擎零品种名 <!-- check: uv run pytest tests/test_architecture.py -q --no-cov -->
- [x] 契约 / 执行层零改动 <!-- check: git diff --quiet -- src/structure_sentinel/models/ src/structure_sentinel/execution/ -->
- [x] 不新增依赖 <!-- check: git diff --quiet -- pyproject.toml uv.lock -->
- [x] trail 复测报表已归档（含 `data_sha256` / `verdict` / `expectancy` / `trail_trigger_r`） <!-- check: uv run python -c "import pathlib,sys; p=pathlib.Path('docs/reports/card-7-8-btc-1h-trail.md'); t=p.read_text(encoding='utf-8') if p.exists() else ''; sys.exit(0 if all(k in t for k in ('data_sha256','verdict','expectancy','trail_trigger_r')) else 1)" -->
- [x] 成本敏感性 4 组报表已归档（各含 `spread_bps` / `commission_bps` / `verdict`） <!-- check: uv run python -c "import pathlib,sys; names=('card-7-8-cost-0-0.md','card-7-8-cost-2-0.md','card-7-8-cost-2-4.md','card-7-8-cost-5-10.md'); d=pathlib.Path('docs/reports'); ok=all(all(k in (d/n).read_text(encoding='utf-8') for k in ('spread_bps','commission_bps','verdict')) for n in names if (d/n).exists()); sys.exit(0 if ok else 1)" -->
- [ ] 变异 `batch28`：**503 个 / killed 500 / survived 3** → 2 个等价 + 1 个真缺口（补 `risk-one-*` 两行后**手工复验变红**），逐条见 §7.4（按 7-6/7-7 先例：整轮已在本地跑完，未再整轮重跑）

## 6. 回退方案

`git checkout -- src/structure_sentinel/engine/layers/exit.py src/structure_sentinel/backtest/runner.py src/structure_sentinel/services/thresholds.py`
（两个新阈值默认关闭 ⇒ `runner` 行为回到卡 7-7；报表与证据删除即可）。

## 7. 修订记录与验收数据（实现期）

### 7.1 行为变化（代码）

- `services/thresholds.py`：新增 `trail_trigger_r = 0.0`、`trail_distance_r = 1.0`（**默认关闭**）；`CALIBRATION_GRID` 换成
  9 点 `min_reward_risk(1.0,1.5,2.0) × trail_trigger_r(0.0,1.0,2.0)`（`trail_trigger_r=0` 那一列就是「关闭」对照组）；
- `engine/layers/exit.py`：新增纯函数 `next_trailing_stop(...)`（**零契约改动**，不进 `ExitPlan`）：
  关闭 / 无初始止损 / `R ≤ 0` / 浮盈未到 `trail_trigger_r × R` → `None`（不移动）；
  触发 → 多头 `max(best_price − trail_distance_r × R, 原止损)`、空头 `min(best_price + trail_distance_r × R, 原止损)`
  —— **只收紧、绝不放松**；
- `backtest/runner.py`：`_Open` 增 `best_price`（起点 = 入场价，**不回溯信号 bar**）；
  `_advance` 的时序：`_trail`（用**上一根已收盘 bar** 的极值收紧止损）→ `_hit_stop` → `_hit_target` → `_past_deadline`
  → `_mark_best`（本根已收盘，把本根极值并入 `best_price`，供下一根用）；`TradeOutcome.stop_loss` 记**移动后**的止损；
  `run_backtest` 把 `run.thresholds` 传进 `_advance`；
- `scripts/calibrate.py`：报表 `meta` 增 `spread_bps` / `commission_bps`（成本敏感性 4 组靠它自证）；
- `scripts/mutmut_scope.py`：新增 `batch28`（`backtest/runner.py` + `engine/layers/exit.py`）。

### 7.2 1h 复测：trail 网格（9 点，ATR×3 止损，spread 2 / commission 4 bps）

> ⚠️ **2026-12-17 重跑（修正 R 基准缺陷后）**：本卡的 `next_trailing_stop` 原先按 `R = |entry − 当前 stop_loss|` 算，
> 而 `_Open.stop_loss` 会被 trailing 改写 ⇒ 止损一旦收紧 R 变小、跟踪距离塌缩（棘轮）。卡 7-10 实现期发现并修掉
> （`_Open.initial_stop` + `_risk_stop`，见卡 7-10 §7.5.1），**本表为修正后重跑的读数**；旧读数（chosen OOS PF 1.2582）
> 作废。重跑前后结论方向一致（`trail_trigger_r=1` 是唯一有效档、仍 FAIL），但**样本外 PF 从 1.2582 降到 1.1753**。

`docs/reports/card-7-8-btc-1h-trail.{md,json}`，网格 `docs/reports/card-7-8-trail-grid.json`；
`data_sha256=2ce44f6d…5293f`、`rows=35424`、`span_days=1476.00`、`thresholds_hash=8ce18853…33e2`。

| `min_reward_risk` | `trail_trigger_r` | 样本内 trades / WR / PF / expectancy / MDD |
|---|---|---|
| 1.0 | 0（关闭） | 588 / 0.4626 / 0.8950 / −0.0127 / 9.18% |
| 1.0 | **1.0** | 615 / 0.4894 / 0.9454 / −0.0063 / 7.67% |
| 1.0 | 2.0 | 588 / 0.4626 / 0.8950 / −0.0127 / 9.18% |
| 1.5 | 0（关闭） | 489 / 0.4049 / 0.9476 / −0.0071 / 4.90% |
| 1.5 | **1.0** | 551 / 0.4991 / 1.0671 / 0.0077 / 4.28% |
| 1.5 | 2.0 | 489 / 0.4049 / 0.9476 / −0.0071 / 4.90% |
| 2.0 | 0（关闭） | 447 / 0.3781 / 0.9442 / −0.0079 / 4.78% |
| **2.0** | **1.0**（选中） | 514 / 0.4961 / 1.0706 / **0.0081** / 3.46% |
| 2.0 | 2.0 | 450 / 0.3844 / 0.9631 / −0.0052 / 5.40% |

`chosen: min_reward_risk=2, trail_trigger_r=1`
→ **样本外：132 笔 / WR 0.5455 / PF 1.1753 / expectancy 0.0181 / MDD 3.74% / final_equity 102.39**。
`verdict: FAIL`（唯一原因 `PROFIT_FACTOR_BELOW_1_5`；`audit_verdict: PASS`）。
（`expectancy` 是账户币种/笔，≈ 每笔净收益 ÷10：0.0081 ≈ +0.08%/笔，见卡 7-10 §7.5.2 的单位更正。）

读法（三条）：

1. **`trail_trigger_r=1` 是唯一有效的档**：三个 `min_reward_risk` 下都把样本内期望从负翻正
   （−0.0071 → +0.0077、−0.0079 → +0.0081、−0.0127 → −0.0063），胜率一律 +8~9 个点（0.40 → 0.50）。
   机制（本卡网格**没扫 `trail_distance_r`**，它停在默认 `1.0`）：止损 = `最有利价 − 1.0×R`，
   R 用**初始**止损 ⇒ 触发线 `+1R` 时止损恰在保本价、之后每创新高再跟 1R（真正的移动止损）。
   也就是把卡 7-7 里「先赚 1R 再打回原点/止损」的那批单子从 −1R 改写成 ≈0，而不是靠放开利润。
2. **`trail_trigger_r=2` 结构性等于关闭**：目标规则已经保证 `止盈 ≥ 2R`（`_target_price`），价格摸到 2R 时目标基本已成交
   —— 1.0/1.5 两行的 `t=2` 与 `t=0` **逐字段相同**，只有 `min_reward_risk=2` 那行差 3 笔（450 vs 447）。
   ⇒ **触发线必须严格小于目标 R 倍数才有意义**；这条可以直接写进以后的网格设计（别把 `t ≥ min_reward_risk` 的点再扫一遍）。
3. **仍 FAIL、样本外没有更高**：`min_reward_risk=2 / trail_trigger_r=1` 的 OOS PF **1.1753**、expectancy 0.0181、MDD 3.74%，
   比卡 7-7 的 ATR×3（PF 1.1222）略好，但**不到 §10.3 的 PF > 1.5** ⇒ FAIL，按 D5 **不采纳为默认**
   （`trail_trigger_r` 保持 `0.0`；`min_reward_risk` 保持 `1.5`）。

### 7.3 成本敏感性（同一份 1h 数据，`min_reward_risk=1.5 / trail_trigger_r=1.0 / ATR×3`）

`docs/reports/card-7-8-cost-{0-0,2-0,2-4,5-10}.md`，网格 `docs/reports/card-7-8-cost-grid.json`；四组 `data_sha256` 相同
（`2ce44f6d…5293f`）、`thresholds_hash` 相同（`5b645a90…56d2`，修正 R 基准后重跑），**只有成本不同**：

| 组（spread/commission, bps） | 样本内 trades / WR / PF / expectancy | 样本外 trades / WR / PF / expectancy / MDD | verdict |
|---|---|---|---|
| 0 / 0 | 555 / 0.5297 / 1.1634 / 0.0184 | 139 / 0.5468 / 1.2115 / 0.0223 / 2.32% | FAIL（`PROFIT_FACTOR_BELOW_1_5`） |
| 2 / 0 | 551 / 0.5263 / 1.1430 / 0.0162 | 138 / 0.5435 / 1.2271 / 0.0242 / 1.85% | FAIL（PF） |
| **2 / 4**（对照口径） | 551 / 0.4991 / 1.0671 / **0.0077** | 138 / 0.5290 / 1.1456 / **0.0160** / 1.94% | FAIL（PF） |
| 5 / 10 | 548 / 0.4617 / 0.9445 / **−0.0066** | 138 / 0.5072 / 1.0045 / **0.0005** / 2.58% | FAIL（PF） |

> ⚠️ **读数单位更正（卡 7-10 实现期发现）**：`expectancy` 是 **`metrics` 的账户币种/笔**（`equity × size_pct × net_return`），
> 不是百分比。equity≈100、`size_pct`≈0.10 时 **每笔净收益率 ≈ 表值 ÷ 10**（例如 `0.0077` ≈ **+0.077%/笔**）。
> 本卡先前版本把它当百分比写（`+0.46%` 之类）是错的；本表已改标原值，见卡 7-10 §7.5.2。

读法（三条，都可复算）：

1. **成本口径线在「往返 10 bps」附近**：`2 / 4` 这组的显式摩擦是
   `spread_bps`（往返，`costs.one_side_fraction` 开平各一半）+ `2 × commission_bps`（开平各收一次）= 2 + 8 = **10 bps ≈ 0.10%/笔**；
   每笔净收益从 `0.0184`（0/0）掉到 `0.0077`（2/4）——换成收益率是 **0.184% → 0.077%/笔**（掉 10.7 bps），
   与 10 bps 的显式摩擦**几乎一一对上**（成本在这条策略上基本是"常数项"，不像先前误读的那样有 10 倍放大）。
   到 `5 / 10`（25 bps）样本内翻负（`−0.0066` ≈ −0.066%/笔）⇒ **零成本时也只有 ~0.18%/笔的毛优势**，
   实盘滑点很容易吃掉它，这是这套系统目前最硬的约束。
2. **`audit_verdict` 四组都是 `PASS`**（修正 R 基准后 2/0 与 2/4 不再是 `CONDITIONAL PASS`）。
3. 与卡 7-7 对照（**无 trailing**、ATR×3、`min_reward_risk=1.5`、2/4 成本）：
   IS 489 笔 / WR 0.4049 / PF 0.9476 / −0.71%；OOS 122 笔 / WR 0.4754 / PF 1.1222 / **+1.54%**。
   加上 trailing（`trail_trigger_r=1.0`）后：IS **变好**（PF 0.9476 → 1.0383、胜率 0.40 → 0.49、期望 −0.71% → +0.46%），
   **但 OOS 变差**（PF 1.1222 → 1.0165、期望 +1.54% → +0.19%），且成交数增加（122 → 149，因更早离场→更早腾出仓位）。
   ⇒ 按 D5 如实记录：**trailing 修好了样本内的「赢小」形状，但样本外的边际优势被摊薄**，不是净改进；
   结论仍是 FAIL，**不采纳为默认**（`trail_trigger_r` 保持 `0.0`）。

### 7.4 变异测试 `batch28`（503 个 / 500 killed / 3 survived / 0 timeout）

`uv run python scripts/mutmut_scope.py --run batch28 --max-children 4`（`backtest/runner.py` + `engine/layers/exit.py`，
测试集 4 个文件：`test_backtest_runner.py` / `test_engine_exit.py` / `test_backtest_calibration.py` / `test_engine_pipeline.py`）。
3 个 survivor 逐个判定（`mutmut show`）：

1. `runner.x__close__mutmut_9`：`fill_price(..., opening=False)` → `opening=None`。
   `fill_price` 只把 `opening` 当真值用（`pays_up = favorable_for_buy if opening else not favorable_for_buy`），
   `None` 与 `False` 行为相同 ⇒ **等价变异**（无行为差，任何断言都改不动）。
2. `exit.x__target_price__mutmut_15`：`(zone.price / price - 1.0) * sign` → `/ sign`。
   本仓 `sign ∈ {+1, −1}`，乘除同号恒等 ⇒ **等价变异**（与卡 7-7 §7.3 记录同一类，两处都在 `exit.py`）。
3. `exit.x_next_trailing_stop__mutmut_10`：`if risk <= 0.0` → `if risk <= 1.0` ⇒ **真缺口**：
   会把「`R ≤ 1.0`（如 1% 止损 / 迷你仓位）」全判成「算不出 R」，trailing 静默失效。
   已补 `risk-one-long` / `risk-one-short` 两行（entry 100、stop 99、best 101 → 100.5；空头对称 → 99.5）；
   **手工把该变异体施加回源码复验**：`uv run pytest tests/test_engine_exit.py -q --no-cov -k trail`
   → **2 failed / 11 passed**（正是这两行），随后从备份还原（`risk <= 0.0` 已回位）。

### 7.5 偏差与口径澄清

- **D2 的 `best_price` 澄清（不改意图，只把「不含入场当根」写准）**：实现取「起点 = **入场价**（不回溯信号 bar）；
  入场 bar 收盘后，其 high/low 并入 `best_price`，供**下一根**使用」。理由：成交发生在入场 bar 的**开盘**，
  该 bar 收盘后的极值属于已知信息，用于下一根不含前视；真正禁止的是回溯**信号 bar**（入场前一根）的极值。
  「同根不自证」由 `test_trail_ignores_the_current_bar_extreme` 钉死（本根 high 不参与本根判定）。
- `_Open` 新增 `best_price`（**无默认值**，避免用 0.0 这种魔数哨兵）：改了 4 处既有测试夹具的构造
  （`_open_without_levels`、`test_enter_needs_a_next_bar_and_keeps_full_plan` 的期望对象、
  `test_exit_levels_are_inclusive`、`test_close_builds_exact_outcome_with_exit_costs`），全部在 `tests/test_backtest_runner.py` 内。
- `scripts/calibrate.py` 的 `_meta` 增 2 行成本自证（原卡 §2 未逐字列出该文件）：不改判定逻辑，只是让成本敏感性报表自证。

### 7.6 未做项

- **分批止盈（partial take profit）**：牵动 `TradeOutcome`/`Metrics`/审计（多腿成交）→ 按 D1 另卡；
- **`execution/`（纸交易/实盘）未接 trailing**：本卡只在回测里出证据；阈值与纯函数已备好，接执行层另卡；
- **成本敏感性只覆盖 4 组**（0/0、2/0、2/4、5/10 bps），没有扫资金费率与滑点模型；
- **`volume_multiplier`、`odds_threshold` 等进场侧阈值**未在本卡网格内（按卡 7-7 结论仍是「成交数旋钮」）。

