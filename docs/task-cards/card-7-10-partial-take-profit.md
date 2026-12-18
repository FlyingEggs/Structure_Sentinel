# 卡 7-10 · 分段离场（分批止盈 partial take profit）

- **状态**：✅ 已完成（2026-12-17）｜分批止盈 6 点全 FAIL（选优落在**关闭**：PF 1.0706 → 分批后 1.0301/1.0468/1.0097/1.0350）；
  实现期发现并修掉 **R 基准缺陷**（7-8 的 trailing + 7-10 的分批都用「当前止损」算 R ⇒ 棘轮），7-8/7-9/7-10 三张表全部按修正后重跑
- **前置**：4-7（回测基建）、7-5（校准脚手架 + 1h 数据）、7-6/7-7（目标 & 止损口径）、7-8（trailing + 成本敏感性）、7-9（入场侧重扫）
- **方案依据**：卡 7-8 §7.2 读法 3（最佳点 `min_reward_risk=2 / trail_trigger_r=1 / ATR×3`：样本外 PF **1.2582**——**该数为 R 基准修正前的读数，修正后为 1.1753**，见 §7.5.1；仍 FAIL）
  ＋ 卡 7-9 结论（**阈值旋钮空间已扫完**：入场侧 9 点全 FAIL、样本外没有更好）⇒ 下一步只能动**结构**：把一笔交易拆成「先落袋一部分 + 剩余继续跑」
- **预估**：1–1.5d（`TradeOutcome` 加 2 个带默认值字段 + `exit.py` 纯函数 + `runner` 时序 + 单测 + 6 点复测 ≈ 8 分钟 + 变异 `batch29`）

## 0. 问题（为什么必须动契约）

- 现在一笔交易**只有一个出场腿**：`TradeOutcome` 只有 `exit_price` / `exit_time` / `exit_reason`，
  `runner._close` 一次算完 `gross_return`（`backtest/runner.py::_close`）。要做「到 1R 先平一半」，
  就必须让成交记录能同时表达「第一批（价 + 比例）」与「剩余腿」；
- 卡 7-9 已把**阈值**能试的都试完（样本外最好仍是 7-8 的 1.2582 < 1.5），
  剩下的结构性手段只有两条：**分批止盈**（本卡）或改入场/趋势层（多时间框架，需另立数据与契约）。
- 影响面已核对：
  - `backtest/audit/*` 只看 `net_return` / `exit_price is not None`（**不读 `exit_reason` 词汇**）⇒ 加字段不破审计；
  - `backtest/metrics.py::summarize` 用 `net_return` 算胜率/PF/期望/回撤 ⇒ 加权后的 `net_return` 直接可用；
  - `backtest/export.py::read_trades_jsonl` **严格校验字段集合**（缺字段/多字段都报错）⇒ 加字段必须同步 `tests/test_backtest_export.py::MISSING_ALL`；
  - 4 个测试夹具用关键字构造 `TradeOutcome` ⇒ 新字段**必须带默认值**，否则全炸。

## 1. 目标 (Objective)

用**最小契约增量**（两个带默认值的字段）实现「第一档分批止盈」，在同一份 1h 数据上回答：
把「到 `X`R 先平 `f` 比例」加进 7-8 的最佳出场口径后，样本外 PF 能否从 **1.2582**（修正 R 基准后为 1.1753）推到 §10.3 的 **1.5**？

## 2. 修改范围 (In-Scope)

- 修改 `src/structure_sentinel/services/thresholds.py`：新增 **`partial_take_profit_r: float = 0.0`**（0 = 关闭，默认）、
  **`partial_fraction: float = 0.5`**；`CALIBRATION_GRID` 换成 6 点
  `partial_take_profit_r(0.0, 1.0, 1.5) × partial_fraction(0.5, 0.75)`（`min_reward_risk=2.0`、`trail_trigger_r=1.0` 单值轴钉住 7-8 口径）
- 修改 `src/structure_sentinel/models/contracts.py`：**只给 `TradeOutcome` 末尾加两个带默认值的字段**：
  `partial_fraction: float = 0.0`（已分批比例，0 = 没分批）、`partial_price: float | None = None`（第一批成交价）
- 修改 `src/structure_sentinel/engine/layers/exit.py`：新增纯函数
  `partial_take_profit_level(*, direction, entry, stop_loss, thresholds) -> float | None`（关闭/无止损/`R ≤ 0` → `None`）
- 修改 `src/structure_sentinel/backtest/runner.py`：`_Open` 增 `partial_price: float | None`（或等价状态）；
  `_advance` 在**止损判定之后**、目标之前判分批触发；`_close` 支持把「第一批 + 剩余腿」加权成 `gross_return`，
  并写入 `partial_fraction` / `partial_price`
- 修改 `tests/test_backtest_runner.py`：分批矩阵（关闭/触发/止损优先同根/只做一次/分批后剩余仍走原规则）、加权算术
- 修改 `tests/test_backtest_export.py`：`MISSING_ALL` 常量同步 + 带分批字段的 round-trip
- 修改 `tests/test_backtest_calibration.py`：`EXPECTED_THRESHOLD_DEFAULTS` 加两键 + `DEFAULT_GRID` 快照同步
- 修改 `scripts/mutmut_scope.py`：新增 `batch29`（`backtest/runner.py` + `engine/layers/exit.py`）
- 新增 `docs/reports/card-7-10-partial-grid.json`、`docs/reports/card-7-10-btc-1h-partial.{md,json}`、`docs/evidence/card-7-10-partial-take-profit.md`
- 修改 `docs/architecture.md`：§2 L8 行（分批）、§7.4 阈值清单加两键
- 修改 `docs/task-cards/README.md` 索引；`docs/reports/card-7-5-timeframe-assessment.md` §6 补一行

## 3. 非任务范围 (Out-of-Scope) —— 绝对不要碰

- [ ] **只做第一档分批（一次）**：不做 N 档阶梯、不做移动分批线
- [ ] **分批不改止损**（不自动保本）：要保本用 7-8 的 `trail_trigger_r`
- [ ] 不改 `TradePlan` / `ExitPlan` / `Metrics` / `Manifest`；不改 `execution/`（纸交易/实盘）与 `services/`（除 `thresholds.py`）
- [ ] 不改 `backtest/audit/*`、`backtest/metrics.py`、`backtest/report.py` 的既有语义（它们只读 `net_return`）
- [ ] 不改 §10.3 门槛；不改**既有**阈值默认值（只加两个**默认关闭/中性**的新字段）
- [ ] 不做向后兼容的 JSONL 读取（严格字段集是 `export.py` 的设计目标）
- [ ] 不引入依赖 / YAML；不使用 `skip` / `xfail` / `mock.patch` 改语义

## 4. 裁决 (Constraints)

- **D1｜契约增量最小化**：`TradeOutcome` 只加两个**带默认值**字段（放末尾）；`Thresholds` 只加两个新字段。
  其余契约（`TradePlan`/`ExitPlan`/`Metrics`/`Manifest`）零改动，`execution/` 零改动。
- **D2｜语义（写死，避免歧义）**：
  - `R = |entry − stop_loss|`；分批价 `level = entry + sign × partial_take_profit_r × R`（`sign`: 多头 +1 / 空头 −1）；
  - 触发条件：`partial_take_profit_r > 0` 且 `0 < partial_fraction < 1`，且**本根 bar 的有利极值**触及 `level`
    （多头 `high ≥ level`、空头 `low ≤ level`）——分批是**事先挂好的限价单**，用当前 bar 极值是现实合理的
    （与 7-8 trailing 的「只用已收盘极值」不同，写进注释）；
  - **止损优先（沿用 4-7 的 tie-break，悲观）**：同一根 bar 若同时触及止损与分批价 → 整笔在止损价离场、**不分批**；
  - 分批价成交 = `level`；剩余仓位 `1 − partial_fraction` 继续按现有规则（`_trail` → 止损 → 目标 → 时间止损）；
  - 最终 `exit_price` / `exit_time` / `exit_reason` = **剩余腿**的（`exit_reason` 词汇不变：`TARGET`/`STOP`/`TIME_STOP`/`END_OF_DATA`）；
    是否分批由 `partial_fraction > 0` 表达（不新增原因词，审计与报表零改）；
  - 收益：`gross_return = f × r_partial + (1 − f) × r_rest`（`r_partial = _gross_return(...level)`）；
    `net_return = gross_return − total_cost_fraction(model, days)` —— **成本按全额 × 最终持仓天数**（资金费不按腿折算，**偏悲观**，写进注释）；
  - 分批**只发生一次**（第一批成交后不再触发）。
- **D3｜关闭即恒等**：`partial_take_profit_r = 0.0`（默认）⇒ 回测结果与卡 7-9 逐字段一致（golden 回归，
  `TradeOutcome` 的两个新字段取默认值 `0.0` / `None`）。
- **D4｜JSONL 字段集受控变更**：`read_trades_jsonl` 仍严格校验字段集合；新增两字段后**旧 JSONL 读回会报「缺少字段」**
  （`tests/test_backtest_export.py::MISSING_ALL` 同步更新）。不做向后兼容，写进卡 §7 偏差。
- **D5｜诚实判定**：仍 FAIL 就写 FAIL；**不采纳为默认**（`partial_take_profit_r` 保持 `0.0`、`min_reward_risk` 保持 `1.5`）；
  不改 §10.3 门槛。
- **D6｜可比性**：同一份数据（`sha 2ce44f6d…5293f`，35424 根 / 1476 天）、同一成本（2/4 bps）、同一 ATR×3，
  `min_reward_risk=2.0 / trail_trigger_r=1.0` 钉成**单值轴**；网格里 `partial_take_profit_r=0.0` 那两行是**关闭对照**
  （两行数值必然相同，属预期）。

## 5. 验收标准 (Acceptance Criteria)

- [x] 关闭即恒等：`partial_take_profit_r=0.0` 时 `TradeOutcome` 与卡 7-9 逐字段一致（含新字段取默认值） <!-- check: uv run pytest tests/test_backtest_calibration.py tests/test_backtest_runner.py -q --no-cov -->
- [x] 分批纯函数/时序矩阵：关闭 → None；触发价 = `entry + sign×X×R`；同根止损优先不分批；只分批一次；分批后剩余仍走目标/止损 <!-- check: uv run pytest tests/test_backtest_runner.py -q --no-cov -k partial -->
- [x] 收益加权：`gross_return = f×r_partial + (1−f)×r_rest`、`net_return` 扣一次全额成本 <!-- check: uv run pytest tests/test_backtest_runner.py -q --no-cov -k partial -->
- [x] 契约只加两字段（`TradeOutcome` 末尾是 `partial_fraction`/`partial_price`） <!-- check: uv run python -c "from dataclasses import fields; from structure_sentinel.models.contracts import TradeOutcome; names=[f.name for f in fields(TradeOutcome)]; assert names[-2:]==['partial_fraction','partial_price'], names" -->
- [x] `execution/` 零改动 <!-- check: git diff --quiet -- src/structure_sentinel/execution/ -->
- [x] 阈值默认值快照 + `DEFAULT_GRID` 冻结同步；JSONL round-trip 含新字段 <!-- check: uv run pytest tests/test_backtest_calibration.py tests/test_backtest_export.py -q --no-cov -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [x] 类型检查 / Lint / 分层契约 <!-- check: uv run mypy . -->
- [x] 不新增依赖 <!-- check: git diff --quiet -- pyproject.toml uv.lock -->
- [x] 6 点复测报表已归档（含 `data_sha256` / `verdict` / `expectancy` / `partial_take_profit_r` / `partial_fraction`） <!-- check: uv run python -c "import pathlib,sys; p=pathlib.Path('docs/reports/card-7-10-btc-1h-partial.md'); t=p.read_text(encoding='utf-8') if p.exists() else ''; sys.exit(0 if all(k in t for k in ('data_sha256','verdict','expectancy','partial_take_profit_r','partial_fraction')) else 1)" -->
- [ ] 变异 `batch29`：survived = 0 或逐条记录等价/补测（照 7-5~7-8 先例）

## 6. 回退方案

`git checkout -- src/structure_sentinel/models/contracts.py src/structure_sentinel/backtest/runner.py src/structure_sentinel/engine/layers/exit.py src/structure_sentinel/services/thresholds.py`
（两个新阈值默认关闭 ⇒ 行为回到卡 7-9；报表与证据删除即可）。

## 7. 修订记录与验收数据（实现期）

### 7.1 行为变化（代码）

- `models/contracts.py`：`TradeOutcome` 末尾加 **`partial_fraction: float = 0.0`**、**`partial_price: float | None = None`**
  （带默认值 ⇒ 4 处测试夹具与「关闭即恒等」都不破）；`exit_price`/`exit_time`/`exit_reason` 仍描述**剩余腿**；
- `services/thresholds.py`：加 `partial_take_profit_r: float = 0.0`（0 = 关闭）、`partial_fraction: float = 0.5`；
  `CALIBRATION_GRID` 换成 6 点（`min_reward_risk=2.0` / `trail_trigger_r=1.0` 单值轴 + `partial_take_profit_r` + `partial_fraction`）；
- `engine/layers/exit.py`：新增纯函数 `partial_take_profit_level(...)`（关闭 / 无止损 / `partial_fraction` 不在 `(0,1)` / `R ≤ 0` → `None`）；
- `backtest/runner.py`：
  - `_Open` 加 `partial_price` / `partial_size`（默认 `None` / `0.0`）；
  - `_advance` 的顺序：`_trail` → `_hit_stop` → **`_take_partial`** → `_hit_target` → `_past_deadline` → `_mark_best`
    （止损优先：同根既打止损又触及分批价 → 整笔止损离场、不分批）；
  - 新增 `_partial_touched`（多头看 `high ≥ level`、空头看 `low ≤ level`）与 `_blended_gross`
    （`f × r_partial + (1 − f) × r_rest`，分批腿的成交价同样过 `fill_price(opening=False)`）；
  - `_close` 写入 `partial_fraction` / `partial_price`；
- `tests/`：`test_engine_exit.py` 分批价 10 行矩阵；`test_backtest_runner.py` 8 条（关闭/触发即一次/同根止损优先/
  加权/空头对称/分批腿吃价差/END_OF_DATA/端到端关闭恒等）；`test_backtest_export.py` `MISSING_ALL` 同步 + 分批字段 round-trip；
  `test_backtest_calibration.py` 阈值快照 + `DEFAULT_GRID` 同步；
- `scripts/mutmut_scope.py`：新增 `batch29`（`backtest/runner.py` + `engine/layers/exit.py`）。

### 7.2 1h 复测读数（6 点，`min_reward_risk=2 / trail_trigger_r=1` 固定，ATR×3，2/4 bps）

`docs/reports/card-7-10-btc-1h-partial.{md,json}`、网格 `docs/reports/card-7-10-partial-grid.json`；
`data_sha256=2ce44f6d…5293f`、`rows=35424`、`span_days=1476.00`、`thresholds_hash=8ce18853…33e2`
（**修正 R 基准后的读数**；修正前的失真读数见 §7.5.1）。

| `partial_take_profit_r` | `partial_fraction` | 样本内 trades / WR / PF / expectancy / MDD |
|---|---|---|
| 0（关闭） | 0.5 | 514 / 0.4961 / **1.0706** / 0.0081 / 3.46% |
| 1.0 | 0.5 | 514 / 0.5253 / 1.0301 / 0.0034 / 4.00% |
| 1.5 | 0.5 | 514 / 0.4961 / 1.0468 / 0.0054 / 3.61% |
| 0（关闭） | 0.75 | 514 / 0.4961 / 1.0706 / 0.0081 / 3.46% |
| 1.0 | 0.75 | 514 / 0.5253 / 1.0097 / 0.0011 / 4.48% |
| 1.5 | 0.75 | 514 / 0.4961 / 1.0350 / 0.0040 / 3.89% |

`chosen: partial_take_profit_r=0（关闭）, partial_fraction=0.5`
→ 样本内 514 笔 / WR 0.4961 / PF 1.0706 / expectancy 0.0081 / MDD 3.46%；
→ **样本外 132 笔 / WR 0.5455 / PF 1.1753 / expectancy 0.0181 / MDD 3.74%**；
`verdict: FAIL`（唯一原因 `PROFIT_FACTOR_BELOW_1_5`），`audit_verdict: PASS`。
（`expectancy` 单位是账户币种/笔，≈ 每笔净收益 ÷10：0.0081 ≈ +0.08%/笔；见 §7.5.2。）

读法（四条）：

1. **修好 R 基准后，分批不再"毁掉"收益**（对比 §7.5.1 的失真读数：PF 0.6791 / 0.4995）：
   `r=1.0 / f=0.5` 把胜率从 0.4961 抬到 **0.5253（+2.9pp）**，PF 从 1.0706 降到 1.0301；
   `r=1.5 / f=0.5` 胜率不变（0.4961）、PF 1.0468。**方向是合理的**（分批确实把一部分单子变成了赢家）。
2. **但 PF 一律变差**：`partial_fraction` 越大越差（0.5 → 0.75 时 PF 1.0301 → 1.0097）、
   `r=1.5` 比 `r=1.0` 好一点（1.0468 vs 1.0301）——因为分批把一部分仓位锁在 1R/1.5R，
   而目标本来就 ≥2R，**锁住的正是本该跑到 2R 的那部分**。⇒ 选优落在 **关闭**（`partial_take_profit_r=0`）。
3. **chosen = 关闭** ⇒ 本卡最优配置与卡 7-8 的出场口径**重合**：IS 514 / 0.4961 / PF 1.0706 / 0.0081，
   OOS 132 / 0.5455 / PF 1.1753 / 0.0181 / MDD 3.74%，仍 `FAIL`（PF 1.5 门槛）。
   注意交易数由 580 → **514**：这是 trailing 的 R 基准从「当前止损」改成「初始止损」带来的直接差别（见 §7.5.1）。
4. **结论**：分批止盈**不是**把 PF 推到 1.5 的办法（在这份 1h 数据 + 这套出场口径下）。
   0.5/0.75 两档比例、1.0R/1.5R 两档触发线全部不如"不分批"。`partial_take_profit_r` / `partial_fraction`
   保持默认（`0.0` / `0.5`）；`min_reward_risk` 保持 `1.5`、`trail_trigger_r` 保持 `0.0`。

### 7.4 变异测试 `batch29`（618 个 / 612 killed / 6 survived / 0 timeout）

`uv run python scripts/mutmut_scope.py --run batch29 --max-children 4`
（`backtest/runner.py` + `engine/layers/exit.py`；测试集 5 个：`test_backtest_runner.py` / `test_engine_exit.py` /
`test_backtest_export.py` / `test_backtest_metrics.py` / `test_backtest_calibration.py`）。

首轮（修 R 基准之前）597 个 → 10 survived；补了 6 条回归（4 条 R 基准 + `_partial_touched` 矩阵 + 不一致态）后
第二轮 **618 个 / 6 survived**。逐条判定：

1. `runner.x__take_partial__mutmut_15`：`_partial_touched(opened.direction, …)` → `_partial_touched(None, …)` ⇒ **真缺口**：
   `None == "LONG"` 为假 → 走空头分支（看 `low`）⇒ 多头「low 在分批价上方」的单子会漏触发。
   补 `test_take_partial_long_uses_high_not_low`；**手工施加复验**：`pytest tests/test_backtest_runner.py -q --no-cov -k partial`
   → **1 failed / 16 passed**（随后从备份还原）；
2. `exit.x_partial_take_profit_level__mutmut_14`：`risk <= 0.0` → `risk <= 1.0` ⇒ **真缺口**（R=1 的分批价被判成「算不出 R」）。
   补 `risk-one-long` / `risk-one-short` 两行；**手工施加复验**：`pytest tests/test_engine_exit.py -q --no-cov -k partial`
   → **2 failed / 10 passed**（随后还原）；
3. `runner.x__close__mutmut_9` 与 `runner.x__blended_gross__mutmut_16`（`opening=False → None`）⇒ **等价**：
   `fill_price` 把 `opening` 当真值用（`None` 与 `False` 同真值）；
4. `runner.x__blended_gross__mutmut_10`（`partial_size <= 0.0` → `< 0.0`）⇒ **等价**：`fraction = 0` 时
   `0×first + 1×rest = rest`，与提前返回同值；
5. `exit.x__target_price__mutmut_15`（`* sign` → `/ sign`）⇒ **等价**（`sign ∈ {±1}`，卡 7-7 同款）。

首轮被新测试杀掉的（第二轮已不再出现）：`_partial_touched` 的 3 个（方向互换、`>=`→`>`、`<=`→`<`）与
`_blended_gross__mutmut_8`（`or`→`and`，不一致态会去调 `fill_price(None)` 崩掉）。

### 7.5 偏差与说明

- **D4 的落地**：`TradeOutcome` 多了两个字段 ⇒ `export.read_trades_jsonl` 的**严格字段集**变了：**旧 JSONL 读回会报
  「缺少字段：partial_fraction, partial_price」**（`MISSING_ALL` 已同步）。仓库里没有入库的 JSONL 产物
  （`docs/reports/` 只有汇总 md/json，不含逐笔），所以没有数据迁移成本。
- **分批 + trailing 同时开的交互**（网格里 `trail_trigger_r=1.0` 与 `partial_take_profit_r>0` 同时生效）：
  两者触发线都按 `R` 计；`_trail` 用的是**上一根已收盘**极值、`_take_partial` 用的是**本根**极值（限价单语义），
  所以同一根 bar 首次触及 +1R 时**先落袋分批**、止损到下一根才被 trailing 收紧——这是 D2 时序的直接结果，不是 bug。
- **成本口径**：价差/手续费按名义额线性（两腿合计 = 一次往返，精确）；**资金费按全额 × 最终持仓天数**
  （不按腿折算）⇒ 成本**偏悲观**（已写进 `_close` 注释）。

#### 7.5.1 实现期发现的 R 基准缺陷（卡 7-8 的 trailing 与卡 7-10 的分批同根因，一起修）

- **症状**：7-10 第一轮 6 点网格里 `partial_take_profit_r` 越大、`partial_fraction` 越大，PF 越差
  （1.0410 → 0.9664 → 0.6791；f=0.75 时 0.4995），且**胜率与关闭行一字不差**（0.4879）——说明不是「分批有害」，
  而是**赢家被砍在小价位**（探针：赢家单笔 +2.46% → +1.66%，正好对上 PF ×0.65）。
- **根因**：`next_trailing_stop` 与 `partial_take_profit_level` 都按 `R = |entry − 当前 stop_loss|` 算，
  但 `_Open.stop_loss` 会被 trailing **改写**。止损一旦收紧，`R` 变小 ⇒
  ① 跟踪距离 `trail_distance_r × R` 塌缩，止损被**棘轮**推到贴近最高价（甚至 `risk ≤ 0` 时函数直接返回 `None` 冻结）；
  ② 分批价 `entry ± X×R` 从 `1.5R` 漂到接近保本 ⇒ 分批腿成交在很低的位置。
  **两张卡的 D2 写的都是 `R = |entry − 初始止损|`** —— 是实现偏离了批准的设计。
- **修法**：`_Open` 增 `initial_stop`（`_enter` 从计划 `stop_loss` 填）；新增 `_risk_stop(opened)` 返回初始止损，
  `_trail` 与 `_take_partial` 都用它作 R 基准；`_trail` 的结果再与**当前**止损取较紧者（只收紧不放松）。
  新增 4 条回归测试（初始止损作 R / 钳位用当前止损 / 空头对称 / 分批价用初始止损）。
- **影响**：卡 7-8 的 trail 网格、7-8 的成本敏感性 4 组、卡 7-9 的入场网格、卡 7-10 的分批网格**全部按修正后的实现重跑**
  （旧读数作废，已在卡 7-8 §7.2 / 卡 7-9 §7.2 覆盖并标注）。

#### 7.5.2 `expectancy` 的单位更正（7-5 ~ 7-9 的卡文）

`backtest/metrics.py::summarize` 的 `expectancy` 是 **账户币种/笔**（`amount = equity × size_pct × net_return` 的均值），
不是百分比。equity ≈ 100、BTC `size_pct` ≈ 0.10 时 **每笔净收益率 ≈ 表值 ÷ 10**（`0.0049` ≈ **+0.049%/笔**）。
7-5~7-9 的卡文把它当百分比写（「+0.49%」之类），量级放大 ~10 倍；
**排序与 verdict 不受影响**（`win_rate` / `profit_factor` / `max_drawdown` 与 expectancy 的线性缩放无关），
但读「每笔赚多少」必须以 ÷10 后的数值为准。本卡与 7-8 §7.3 的新表已改标原值。
