# 卡 7-6 · 出场/赔率口径：给「止盈 vs 止损」加 R:R 下限（关闭卡 7-5 §7.4 的根因）

- **状态**：✅ 已完成（2026-12-17）｜阈值 + L8 后闸门 + 单测 + 1h 复测报表；`batch26` 变异见 §7.3（198/452 → 19 KILLED + 2 等价，余量留 CI）
- **前置**：4-2（L8 `exit.py`）、4-12（审计）、7-5（校准脚手架 + 真实 1h 数据 + 报表）
- **方案依据**：卡 7-5 §7.4 的 FAIL 读数；`docs/reports/card-7-5-timeframe-assessment.md` §4；
  `engine/layers/exit.py:27-38`、`services/fuel_structure.py:94-109`、`engine/pipeline.py:215-222`
- **预估**：0.5–1d（阈值 + 闸门 + 单测 + 1h 复测报表）

## 0. 问题（实测 + 读码，不是推测）

卡 7-5 在 4 年 BTC 1h（35424 根 / 1476 天）上跑 6 点网格，**期望全负**：

| 网格点 | trades | win_rate | PF | expectancy |
|---|---|---|---|---|
| odds 1.2 / vol 1.5（选中） | 1553 | 0.3696 | 0.2007 | **−0.0123** |
| odds 2.0 / vol 1.5 | 1379 | 0.3691 | 0.1970 | −0.0127 |
| odds 2.0 / vol 2.0 | 714 | 0.3908 | 0.2001 | −0.0148 |

**代码里能直接指出的机制（三处，缺一不可）**：

1. `engine/layers/exit.py:27-38`：止盈 = **最近**一个燃料区（`fuel.nearest_above/below.price`），
   止损 = `price × (1 ∓ params.stop_distance_pct)`（BTC `stop_distance_pct = 0.02` → **固定 2%**）。
   **两者之间没有任何 R:R（赚赔比）检查**，也没有「目标必须 ≥ k × 止损距离」的约束。
2. `engine/pipeline.py:215-222`：`odds_threshold` 比的是 `fuel.asymmetry_ratio`
   （`services/fuel_structure.py:94-109`：上方「燃料/距离」÷ 下方「燃料/距离」）——它是**哪边燃料更厚**，
   **不是赚赔比**。所以把 `odds_threshold` 从 1.2 提到 2.0 只会改成交数，改不了「赢小亏大」的形状。
3. 于是当最近燃料区只离现价 0.3%、止损 2% 时，R:R = 0.15：**即使胜率 60% 也必亏**。
   这正好对应 PF 0.20 / 期望 −1.23%/笔 的实测形状。

**这是「口径缺失」，不是 bug**：7-5 D5 明文禁止「一次数据拟合就改系统行为」，所以本卡才动代码。

## 1. 目标 (Objective)

给「止盈距离 / 止损距离」加**硬下限**：`R:R < min_reward_risk` 时不交易（结构化原因码），
并用 7-5 的 `scripts/calibrate.py` 在**同一条 1h 数据**（sha `2ce44f6d…5293f`）上复测，
看 PF / 期望是否被拉回正区间。**结论如实写进报表，不达标就记 FAIL。**

- 新增阈值 `Thresholds.min_reward_risk`（默认 **1.5**，跨品种口径，与 `odds_threshold` 同类）；
- `engine/pipeline.py` 在 `build_exit_plan`（L8）之后、`size_position`（L7）之前做 R:R 闸门：
  `R:R = |take_profit − entry| / |entry − stop_loss|`，`< min_reward_risk` → `NO_TRADE`
  + `no_trade_reason = "L8_REWARD_RISK_BELOW_MIN"`；
- 复测网格换成 `odds_threshold × min_reward_risk`（见 D4），报表归档。

## 2. 修改范围 (In-Scope)

- 修改 `src/structure_sentinel/services/thresholds.py`：新增 `min_reward_risk: float = 1.5`；
  `CALIBRATION_GRID` 改为 9 点（见 D4）。**不改任何既有字段默认值**
- 修改 `src/structure_sentinel/engine/pipeline.py`：R:R 闸门（早退原因 `L8_REWARD_RISK_BELOW_MIN`）
- 修改 `tests/test_engine_pipeline.py`：拒绝 / **边界（R:R == 阈值放行）** / 无燃料区走 2R 回退的回归
- 修改 `tests/test_backtest_calibration.py`：`EXPECTED_THRESHOLD_DEFAULTS` 快照新增 `min_reward_risk`；
  `test_acceptance_thresholds_are_frozen` 若断言 `DEFAULT_GRID` 结构则同步
- 修改 `scripts/mutmut_scope.py`：新增 `batch26`（`engine/pipeline.py`；测试 `tests/test_engine_pipeline.py` + `tests/test_backtest_calibration.py`）
- 新增 `docs/reports/card-7-6-btc-1h-rr-recalibration.md`、`docs/reports/card-7-6-btc-1h-rr-recalibration.json`
- 新增 `docs/evidence/card-7-6-reward-risk-floor.md`（`card_check.py` 生成）
- 修改 `docs/architecture.md`：§7.4 阈值清单加 `min_reward_risk`；§6 早退原因表加 `L8_REWARD_RISK_BELOW_MIN`
- 修改 `docs/task-cards/README.md`：加 7-6 行

## 3. 非任务范围 (Out-of-Scope) —— 绝对不要碰

- [ ] **不改 `engine/layers/exit.py` 的目标选择规则**（不改「取最近燃料区」；备选方案 A 见 D3，另卡）
- [ ] **不改 `models/contracts.py`**（`TradePlan.no_trade_reason` 已够用）
- [ ] 不改 `execution/`、`app/`、`api/`、`backtest/`、`services/adapters/`、`services/sources/`
- [ ] 不改 `DEFAULT_THRESHOLDS` 的任何**既有**字段默认值（只新增一个字段）
- [ ] 不改 §10.3 的验收门槛（45% / 1.5 / 20% / 1095 天 / 留出 20%）
- [ ] 不做多时间框架 / 周期对齐（见 `docs/reports/card-7-5-timeframe-assessment.md`，另卡）
- [ ] 不引入 YAML / 新依赖；不写 `# pragma: no mutate`；不用 `skip` / `xfail` / `mock.patch`

## 4. 裁决 (Constraints)

- **D1｜阈值住哪**：`min_reward_risk` 进 `Thresholds`（**跨品种可比口径**，与 `odds_threshold` 同类；
  架构 §7.4 已裁定「odds 属引擎口径，不进品种配置」）。默认 `1.5`，进 `CALIBRATION_GRID` 可扫。
- **D2｜闸门位置与口径**：`engine/pipeline.py` 在 `build_exit_plan` 之后、`size_position` 之前；
  `R:R = |take_profit − entry| / |entry − stop_loss|`；`risk <= 0` 时**不新造拒绝**（保持原行为，
  该分支用 `stop_distance_pct=0` 的构造型用例覆盖）；`< min_reward_risk` → `_blocked("L8_REWARD_RISK_BELOW_MIN")`。
- **D3｜不选备选方案 A**（把目标顺延到「下一个满足 R:R 的燃料区」）：那等于**造一个结构上看不到的目标**，
  与 L8「目标取结构坐标」的既有裁决冲突。A 留作下一张卡（若本卡后样本量不足再议）。
- **D4｜复测网格**：`odds_threshold(1.2, 1.5, 2.0) × min_reward_risk(1.0, 1.5, 2.0)` = **9 点**
  （≤ `MAX_GRID_POINTS=24`）；**去掉 `volume_multiplier` 轴**——7-5 已实测它只是「成交数旋钮」
  （1.5→2.0 把 trades 从 1553 压到 810/714，期望仍为负），本轮把网格名额让给新的 R:R 轴。
- **D5｜不改既有默认值**：只新增 `min_reward_risk`；`EXPECTED_THRESHOLD_DEFAULTS` 快照同步加键（7-5 的守卫测试要求）。
- **D6｜诚实交付**：复测沿用 7-5 的 `data/history/btc_1h.csv`（`data_sha256=2ce44f6d…5293f`，`rows=35424`）；
  判定仍按 7-5 的 `PASS / FAIL / INSUFFICIENT` 三态；**仍 FAIL 就写 FAIL**，不许调阈值/放宽门槛刷绿。
- **D7｜架构**：R:R 闸门只读 `Thresholds` 与 `ExitPlan`，**引擎里不出现品种名**（`tests/test_architecture.py` 强制）。

## 5. 验收标准 (Acceptance Criteria)

- [x] `min_reward_risk` 默认 1.5 且可被阈值覆盖 <!-- check: uv run pytest tests/test_thresholds.py -q --no-cov -->
- [x] R:R < 阈值 → `NO_TRADE` + `no_trade_reason == "L8_REWARD_RISK_BELOW_MIN"` <!-- check: uv run pytest tests/test_engine_pipeline.py -q --no-cov -k reward_risk -->
- [x] 边界：R:R **恰等于**阈值 → 放行（不是失败） <!-- check: uv run pytest tests/test_engine_pipeline.py -q --no-cov -k reward_risk_boundary -->
- [x] 无燃料区（走 2R 回退，R:R=2.0）行为不变（回归） <!-- check: uv run pytest tests/test_engine_exit.py tests/test_engine_pipeline.py -q --no-cov -->
- [x] 阈值快照与验收门槛冻结测试同步通过 <!-- check: uv run pytest tests/test_backtest_calibration.py -q --no-cov -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [x] 类型检查 / Lint / 分层契约 <!-- check: uv run mypy . -->
- [x] 引擎零品种名 <!-- check: uv run pytest tests/test_architecture.py -q --no-cov -->
- [x] 契约/执行层/回测零改动 <!-- check: git diff --quiet -- src/structure_sentinel/models/ src/structure_sentinel/execution/ src/structure_sentinel/backtest/ -->
- [x] 不新增依赖 <!-- check: git diff --quiet -- pyproject.toml uv.lock -->
- [x] 1h 复测报表已归档（含 `data_sha256` / `verdict` / `expectancy` / `profit_factor`） <!-- check: uv run python -c "import pathlib,sys; p=pathlib.Path('docs/reports/card-7-6-btc-1h-rr-recalibration.md'); t=p.read_text(encoding='utf-8') if p.exists() else ''; sys.exit(0 if all(k in t for k in ('data_sha256','verdict','expectancy','profit_factor')) else 1)" -->
- [ ] 变异 `batch26`：本地跑到 198/452（177 killed / 21 survived → 逐个复验 **19 KILLED + 2 等价**，见 §7.3）；
      余 254 个登记为 **CI 待办**（`uv run python scripts/mutmut_scope.py --run batch26` 或 `workflow_dispatch`）

## 6. 回退方案

单点回退：`git checkout -- src/structure_sentinel/engine/pipeline.py src/structure_sentinel/services/thresholds.py`
（`min_reward_risk` 是带默认值的**新增字段**，回退后行为回到卡 7-5 的现状）。

## 7. 修订记录与验收数据（实现期）

### 7.1 行为变化

- 新增阈值 `Thresholds.min_reward_risk = 1.5`（引擎口径，跨品种）；`CALIBRATION_GRID` 换成
  **9 点** = `odds_threshold(1.2, 1.5, 2.0) × min_reward_risk(1.0, 1.5, 2.0)`（去掉 `volume_multiplier` 轴）。
- `engine/pipeline.py` 在 `build_exit_plan`（L8）之后、`size_position`（L7）之前新增赚赔比闸门：
  `R:R = |take_profit − entry| ÷ |entry − stop_loss|`；`< min_reward_risk` →
  `NO_TRADE` + `no_trade_reason = "L8_REWARD_RISK_BELOW_MIN"`。
  算不出来（`take_profit is None` 或止损距离 ≤ 0）时**返回 None 并放行**，不新造拒绝（D2）。
- **副作用（rail 约束）**：`run_pipeline` 加一个 return 会触发 ruff `PLR0911`（7 > 6），
  所以把 L2「未定价事件」闸门并入 `_precheck`；判定顺序**完全不变**（质量 → L0 → L2 → 方向 → …），
  既有 200 条流水线用例零改动通过。
- **影响面**：任何「止盈距离 < 1.5 × 止损距离」的候选不再出 TRADE（BTC 默认止损 2% ⇒ 要求止盈 ≥ 3%）。
  既有夹具（`SHORT_BIAS_ZONES` 110/90，R:R = 5）与全部既有测试不受影响。

### 7.2 复测读数（1h · 同一份数据 `sha 2ce44f6d…5293f` · 35424 根 / 1476 天）

命令：

```bash
uv run python scripts/calibrate.py --data data/history/btc_1h.csv --instrument btc \
    --spread-bps 2 --commission-bps 4 \
    --report docs/reports/card-7-6-btc-1h-rr-recalibration --json
```

**9 点网格全部 0 笔成交**（连最松的 `min_reward_risk = 1.0` 也是 0）：

| `min_reward_risk` | odds 1.2 | odds 1.5 | odds 2.0 |
|---|---|---|---|
| 1.0 | 0 笔 | 0 笔 | 0 笔 |
| 1.5 | 0 笔 | 0 笔 | 0 笔 |
| 2.0 | 0 笔 | 0 笔 | 0 笔 |

→ 判定 **`INSUFFICIENT`** / 原因码 `NO_CANDIDATE`（没有候选点达到 `MIN_TRADES=20`，
按卡 7-5 的三态口径**不拿「0 笔」宣称通过**）。

**A/B 对照（证明差异只来自 R:R 闸门）**：把同一命令的网格换成 `{"min_reward_risk": [0.0]}`
（等于关掉闸门）→ 复现卡 7-5 的同一网格点（默认 `odds_threshold=1.5`）：
`in_sample: trades=1482 win_rate=0.3698 profit_factor=0.1993 expectancy=-0.0124 max_drawdown=0.1837`、
`out_of_sample: trades=371 win_rate=0.2803 profit_factor=0.1661 expectancy=-0.0128`、
`verdict: FAIL`（原因码 `WIN_RATE_BELOW_45 / PROFIT_FACTOR_BELOW_1_5 / OOS_DEGRADED`，`audit_verdict: PASS`）。
**逐项等于卡 7-5 报表里 `odds_threshold=1.5, volume_multiplier=1.5` 那一行** ⇒ 闸门是唯一的行为差异。

**这条负结果比「又 FAIL 一次」有用**：

1. 卡 7-5 的 PF 0.20 确实由「止盈取**最近**燃料区 vs 止损固定 2%」造成：把 R:R < 1.0 的候选全拒掉后**一笔不剩**；
2. 原因是**结构性**的：1h 尾随窗口经 `volume_profile` 折成 24 桶后，最近一档燃料区通常只离现价
   0.2–0.4%（不足 1 个桶宽），而 BTC 止损恒为 2% ⇒ **R:R 天然 ≈ 0.1–0.25，达不到 1:1**；
3. 所以「加一条 R:R 下限」不是解药——它把「赢小亏大」暴露成了「零成交」。真正要改的是**目标或止损口径**：
   - 方案 A：目标顺延到「下一个满足 R:R 的燃料区」/ 按 R 倍数定目标（动 L8 目标规则，本卡 D3 已排除 → 另卡）；
   - 或把 `stop_distance_pct` 从固定 2% 改成结构/ATR 口径（Out-of-Scope）。
4. 本卡**没有**为了刷出成交而放宽闸门、下调默认值或改 §10.3 门槛（D6）。

### 7.3 变异结果（`batch26`）

命令：`uv run python scripts/mutmut_scope.py --run batch26`（`engine/pipeline.py`，测试集 6 个文件）。

| 段 | 变异体 | killed | survived | 说明 |
|---|---|---|---|---|
| 本地跑到 198/452 | 198 | 177 | 21 | 452 个整轮在本机要 40+ 分钟；余 254 个按卡 7-5 的做法留 CI（`workflow_dispatch batch26`） |

21 个 survivor 逐个处理（逐个施加变异体 → 跑 6 个测试文件 → 必须变红）：**19 个 KILLED**，**2 个等价**：

| 变异体 | 位置 | 为什么等价 |
|---|---|---|
| `run_pipeline__mutmut_10` | `state = _market_state(inp, None)` | `evaluate_market_state` 的 `thresholds` 形参在函数体内**从未被读取**（ADX/ATR%/波动分位都不依赖阈值）→ 传 `None` 与传 `thresholds` 输出逐字段相同 |
| `run_pipeline__mutmut_43` | `analyze_fuel(..., )`（退回默认阈值） | 只影响 `FuelStructure.notes` 的集中度提示文案，而 `TradePlan` 不带 fuel notes（`reasoning.layer_3_fuel` 是 `odds.asymmetry`）→ 公开输出不可观测；要可观测就得把 notes 塞进 `TradePlan`（契约变更，另卡） |

**13 个 survivor 的真正根因是「batch 的测试集选漏了」**（不是断言弱）：`batch26` 起初只选
`tests/test_engine_pipeline.py` + `tests/test_backtest_calibration.py`，而 `_fragility_label` 的 9 个、
L0/L3/L3.6 阈值传递的 3 个变异体，精确断言分别在 `tests/test_engine_fragility.py` /
`tests/test_engine_trend.py` / `tests/test_fuel_structure.py` 里 → **已把 4 个文件补进 `batch26` 测试集**
（并在 `scripts/mutmut_scope.py` 留了注释，避免下一个人再踩）。

补的断言（都在 `tests/test_engine_pipeline.py`）：

1. `test_odds_unavailable_blocks_with_l5_reason[None/0.0/-1.0]` —— `_resolve_direction` 的
   `L5_ODDS_UNAVAILABLE` 分支此前没有任何用例（杀掉 3 个变异体，含 `or`→`and`、`<=`→`<`、文案改写）；
2. `test_l0_uses_passed_thresholds` —— `us10y_above` 抬到 5.0 后同一份强美元+高利率不再禁多；
3. `test_l3_reads_zones_with_top_address_share` —— 带 `top_address_share` 的燃料区（L3 才真正读到集中度阈值）；
4. `test_l3_6_uses_passed_thresholds` —— `fragility_compression_below` 降到 5.0 后标签必须变；
5. `test_reward_risk_helper_edges` 增加「止损距离 0.5%（< 1%）」一档 —— `risk <= 0.0` 被改成 `<= 1.0` 时能抓住。

### 7.4 未做（不在本卡）

- **不改 L8 的目标选择规则**（方案 A）——D3 已裁决，另卡；
- **不做多时间框架 / 跨周期口径**（见 `docs/reports/card-7-5-timeframe-assessment.md`）；
- **不把 `min_reward_risk` 下沉到品种参数**：它现在是跨品种口径（与 `odds_threshold` 同类）；
  若将来有数据显示「1h 与日线需要不同下限」，再单独立卡（会动 `InstrumentParams` 的冻结 schema）；
- **不动 §10.3 的验收门槛**，也**不把复测里的任何取值写回 `Thresholds` 默认值**（沿用卡 7-5 D5）。

