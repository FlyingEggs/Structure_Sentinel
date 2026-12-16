# 卡 7-3 · L3.6 脆弱性状态（只出「状态标签 + 敞口乘数」，不做方向否决）

- **状态**：✅ 已完成（2026-12-15）｜变异 `batch20`：见 §9
- **前置**：4-2（L7/L8）、4-4（L10 乘数先例）、7-1（bars）、7-2（L4 数据口径）、**9-1（乘数口径先修，已合入）**
- **方案依据**：`docs/architecture.md` §2 §5.1 §6 §7.3；本卡 §0 的经典文献
- **与 L3.5（基本面）的边界**：L3.5 **能否决方向**；L3.6 **只调敞口乘数**，不产生 `NO_TRADE`、不改 `allowed_directions`
- **与 L10（黑天鹅）的边界**：L10 = 已知事件窗口（时间）；L3.6 = 结构性脆弱（状态）。两者都是乘数，**叠加要定 floor/顺序**

## 0. 经典依据（为什么这样定位）

| 来源 | 结论 | 对本卡的直接约束 |
|---|---|---|
| Moreira & Muir (2016) *Volatility-Managed Portfolios*（NBER w22208 / JF 2017） | 高波动时**少拿风险**（按已实现方差反比缩放**敞口**）显著提高 Sharpe；机制是 exposure scaling | 去风险改**敞口**，不改止损 |
| Daniel & Moskowitz (2014) *Momentum Crashes*（NBER w20439 / JFE 2016） | 崩盘发生在「大跌后 + 高波动 + 反弹」的恐慌态；用均值/方差预测做**动态仓位**，alpha 与 Sharpe 约翻倍 | 压缩/拥挤是**状态条件**，不是方向信号 |
| SEC 17 CFR 240.15c3-5（Market Access Rule） | 盘前（pre-order entry）系统性限制敞口的硬控件；价格/数量上限、资本阈值、错误单拦截 | 硬限只能更严；缩放必须与硬限**同量纲**（卡 9-1 已修） |
| Barroso & Santa-Clara (2015) *Momentum has its moments*（JFE，⚠️ 未拉原文） | 用已实现方差缩放动量，Sharpe 约翻倍 | 支持「波动/脆弱度缩放」的方向 |
| Kaminski & Lo (2014) *When Do Stop-Loss Rules Stop Losses?*（JFM，⚠️ 未拉原文） | 止损是否有效依 regime 而定；不区分状态地收紧止损不是免费午餐 | **删掉 `stop_tightening`**（与 `size = risk/distance` 反推冲突，见 §4） |
| arXiv 1706.07021 / 1311.2550 | 止损位与最优杠杆（Kelly）要**联合求解**，不是各乘一个系数 | 同上：止损不收进本卡 |
| arXiv 2603.01298（Boyd 等） | 开环「敞口 ∝ 1/方差预测」有换手高、杠杆尖刺、估计误差敏感问题 | 乘数要有 **cap/floor** 与滞回 |

## 1. 目标 (Objective)

在 `EngineInput` 上增加可选的 `fragility` 输入，由纯函数层输出
`FragilityResult{label, exposure_multiplier, assessed, reason}`；流水线把乘数与 L10 乘数一起乘到
`position_size_pct`（或按 9-1 后的口径乘到仓位上限之前，见 §4.2 待裁决）。
**没填/填不全时必须 `assessed=False` 且理由可见，不得输出 `STABLE` 冒充已核验。**

## 2. 修改范围 (In-Scope) —— 实施结果

- 新增 `src/structure_sentinel/engine/layers/fragility.py`（纯函数、零 I/O、零品种名、**零 `NO_TRADE`/`veto`**）
- 修改 `src/structure_sentinel/models/market.py`：新增 `DecaySide = Literal["LONG","SHORT","NONE"]`、
  `FRAGILITY_PERCENTILE_MIN/MAX` 与 frozen dataclass `FragilityInput`
  （分位统一 **0–100**；`data_source` 供审计）
- 修改 `src/structure_sentinel/models/contracts.py`：新增 `FragilityResult{label, position_multiplier, assessed, reason}`；
  `EngineInput.fragility: FragilityInput | None = None`（**不改 `MarketSnapshot`**，见 §5.1）
- 修改 `src/structure_sentinel/services/thresholds.py`：`fragility_compression_below=15.0`、
  `fragility_crowding_above=90.0`、`fragility_deviation_above=95.0`、`fragility_decay_multiplier=1.0`、
  `min_position_multiplier=0.25`（全部是 float，`resolve_thresholds` 的覆盖机制照常可用）
- 修改 `src/structure_sentinel/engine/pipeline.py`：L3/L4 之后调用；`tail_multiplier × fragility_multiplier`
  合成一处乘（`max(..., min_position_multiplier)` floor）；reasoning 增 `layer_3_6_fragility`；
  `layer_10_tail_risk` 仍只显示 L10 自己的乘数
- 修改 `scripts/mutmut_scope.py`：新增 `batch20`（`engine/layers/fragility.py`）
- 修改 `docs/architecture.md`（§2 分级表 + §6 输入/输出来源 + §7.4 阈值清单）
- 新增 `tests/test_engine_fragility.py`（含"无方向否决"的架构断言）
- 新增 `docs/evidence/card-7-3-fragility-state.md`（`card_check.py` 生成）

## 3. 非任务范围 (Out-of-Scope) —— 绝对不要碰

- [ ] 不改 `MarketSnapshot`（`architecture.md` §5.1 硬约束）
- [ ] 不做方向否决：不出现 `NO_TRADE` / `no_trade_reason` / `veto` / `allowed_directions`
- [ ] **不做 `stop_tightening`**（止损收紧）；L8 `exit.py` 零改动
- [ ] 不改 L7 `position.py`（L7 的 `max_position_pct` 落地另卡，见卡 9-1 §7.4-①）
- [ ] 不改 `app/decision.py` / `backtest/runner.py`（见卡 9-1 §7.4-②③）
- [ ] 不引入 YAML 配置；不接真实数据源（分位由适配器/后续卡填）

## 4. 设计要点与裁决

### 4.1 状态机（只用**条件**，不猜方向）

| 条件 | label | 乘数（初值，待回测校准） |
|---|---|---|
| 压缩 **且** 拥挤 | `HIGH_FRAGILE` | 0.50 |
| （压缩 或 拥挤）**且** 偏离极高 | `FRAGILE_TENSION`（不叫 BULLISH/BEARISH，避免方向误读） | 0.70 |
| 仅衰减（`decay != NONE`） | `FRAGILE_DECAY`（`penalize_decay_alone=false` 时按 1.0 处理，但 label 仍记录） | 0.80 |
| 都不成立 | `STABLE` | 1.00 |
| 输入缺失/不全 | `UNKNOWN`（`assessed=False`） | 1.00 |

**必须修掉初稿的 3 个逻辑 bug**（初稿伪代码）：
1. `(compressed or crowded) and deviated` 分支没判 `decay_flag` → `decay=False` 也会报 `DECAYING_*`；
2. `decay_direction` 可为 `None` → `None == "LONG"` 落进"空头衰减"分支，**凭空造方向**；
3. `label` 注释 4 个 vs 配置 5 个不一致；`HIGH_FRAGILE` 丢掉"哪一侧"信息。

### 4.2 乘数怎么乘（**待你裁决**，卡 9-1 之后才成立）

- **A（推荐）**：`EngineInput.fragility` → `pipeline` 把 `layer10_multiplier × fragility_multiplier` 合成**一个**乘数，
  乘到 `TradePlan.position_size_pct`（与 L10 现位置一致）；由卡 9-1 后的闸门夹上限。
- **B**：乘数改由闸门在夹之后乘（像 `BLACKOUT_MULTIPLIER`）。回测不经闸门 → B 在回测里无效。
- 无论 A/B，都要写「L10 × L3.6 同时命中」的断言（0.5 × 0.5 = 0.25，并定 floor）。

### 4.3 数据可得性（决定只能先做阶段 A）

| 输入 | 现在能不能算 | 来源 |
|---|---|---|
| `compression_percentile`（BBW 分位） | ✅ 能（`bars` 自给，与 `market_state._volatility_percentile` 同源算法） | 卡 7-1 |
| `crowding_percentile` | ⚠️ 字段有、阈值未校准（卡 7-2：OI/多空比「只进 reasons 不进判定」） | 卡 7-2 |
| `deviation_percentile` | ❌ 加密侧无真清算热图（免费档 8/9 端点 401）；商品用基差/月差可分位 | 卡 4-6 |
| `decay`（连续 N 日持仓衰减） | ❌ 适配器只有单点标量（`seat_net_long_change`/`cftc_net_long`），没有连续序列 | 需新数据卡 |

**结论**：阶段 A 只做 `compression`（其余为 `None` → 该条件不触发、`assessed` 反映完整性）；
阶段 B 等 crowding/decay 的数据与校准。

## 5. 实现约束 (Constraints)

- 纯函数、零 I/O、零时钟、零品种名（沿用 `tests/test_engine_arch.py` 的扫描断言）
- **缺输入**：`fragility is None` → `FragilityResult` 的 `assessed=False`、`reason="NO_INPUT"`，
  reasoning 写 `layer_3_6_fragility: "SKIPPED|NO_INPUT"`（不是 `STABLE`）
- **分位单位 0–100**；越界 → `SnapshotValidationError`（禁止静默当 0）
- 新模块 **变异 survived = 0**；逐文件覆盖 ≥ 90%

## 6. 验收标准 (Acceptance Criteria)

- [x] 缺输入：`assessed is False`、乘数 1.0、reasoning 含 `SKIPPED|NO_INPUT` <!-- check: uv run pytest tests/test_engine_fragility.py -q --no-cov -->
- [x] 压缩且拥挤 → `HIGH_FRAGILE`、乘数 0.5 <!-- check: uv run pytest tests/test_engine_fragility.py -q --no-cov -->
- [x] 仅单侧条件不产生虚假的衰减/方向理由 <!-- check: uv run pytest tests/test_engine_fragility.py -q --no-cov -->
- [x] `decay` 只用三态 `Literal`（`LONG/SHORT/NONE`），非法组合不可表示 <!-- check: uv run pytest tests/test_engine_fragility.py -q --no-cov -->
- [x] L10 × L3.6 同时命中：乘数与 floor 精确断言 <!-- check: uv run pytest tests/test_engine_fragility.py -q --no-cov -->
- [x] 模块内无 `NO_TRADE` / `veto` / `allowed_directions` 关键词 <!-- check: uv run pytest tests/test_engine_fragility.py -q --no-cov -->
- [x] L7/L8 零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/layers/position.py src/structure_sentinel/engine/layers/exit.py -->
- [x] 全量测试通过 <!-- check: uv run pytest -q -->

## 7. 回退方案

`EngineInput.fragility = None`（默认）即完全无行为变化；删除 `fragility.py` 与 pipeline 两行即回退。

## 8. 裁决（2026-12-15，按推荐）

1. **乘数走 A（pipeline 合成）**：`max(tail_multiplier × fragility_multiplier, thresholds.min_position_multiplier)`，
   在 `TradePlan.position_size_pct` 一处相乘；`layer_10_tail_risk` 只显示 L10 自己的乘数，L3.6 单独一行。
2. **阶段 A 只交付引擎层与契约**（结构支持三项分位，测试用全量输入验证 `HIGH_FRAGILE` / `FRAGILE_TENSION`）；
   **适配器填充留阶段 B**（§3 已把"不接真实数据源"列为 Out-of-Scope）——生产默认 `fragility=None` → `SKIPPED|NO_INPUT`。
3. **不调 `LARGE_POSITION_PCT` / `max_position_pct`**（卡 9-1 §7.4-④ 的冲突另卡裁决 —— 已由卡 9-5 关闭）。

与卡 9-1 的相互作用（已知，文档化）：BTC 默认参数下引擎 `size=1.0`，闸门先夹 `max_position_pct=0.10`；
所以 `0.5` 这类乘数只有**夹后仍生效**时才改变最终仓位——本卡不改闸门，沿用卡 9-1 §7.4-① 的遗留结论。

## 9. 实施结果与验收数据（2026-12-15）

### 9.1 与计划的偏差（均记录）

| # | 偏差/决策 | 原因 |
|---|---|---|
| 1 | 阈值不另起 `FragilityThresholds`，直接进 `Thresholds`（5 个 float） | `Thresholds` 是唯一可覆盖口（`resolve_thresholds` 未知键报错）；拆嵌套会变成两套覆盖机制 |
| 2 | `penalize_decay_alone: bool` → `fragility_decay_multiplier: float = 1.0` | `Thresholds` 覆盖值一律 `float(...)`；用乘数表达"是否惩罚"既合法又可调（1.0 = 只留标签不惩罚） |
| 3 | 标签不叫 `FRAGILE_BULLISH/BEARISH`，改 `FRAGILE_TENSION`；`decay` 用 `Literal["LONG","SHORT","NONE"]` | 初稿这对标签与"哪侧衰减"是反向关系、且 `decay_direction` 可为 `None` → 会凭空造方向；三态 `Literal` 让非法组合不可表示 |
| 4 | 三项分位可部分缺失：有输入就按已知条件给标签，但 `assessed=False`（`reasoning` 带 `|PARTIAL`） | 阶段 A 生产上只有 `compression` 可给；若"不全即 UNKNOWN"，本层在阶段 A 永远不可观测 |
| 5 | 新增 `min_position_multiplier=0.25` floor | L10(0.5) × L3.6(0.5) = 0.25；防止以后叠更多乘数把仓位乘成噪声（经典文献提醒开环缩放要有 cap/floor） |
| 6 | `FragilityResult` 字段叫 `position_multiplier`（不是 `exposure_multiplier`） | 与 `TailRiskResult.position_multiplier` 同名，流水线合成处不用做名字翻译 |

### 9.2 验收数据

- `uv run pytest -q` → **1828 passed**（分支覆盖 **99.52%**，阈值 97%）
- `uv run ruff check .` → 通过；`uv run ruff format --check .` → 通过
- `uv run mypy .` → 0 issue（165 文件）
- `uv run lint-imports` → 11 kept, 0 broken
- `coverage_guard --min 90` → exit 0；`diff_coverage --base origin/main` → exit 0
- 定向变异 `batch20`（`engine/layers/fragility.py`，测试集 `tests/test_engine_fragility.py` + `tests/test_engine_pipeline.py`）→ §9.3
- 证据：`docs/evidence/card-7-3-fragility-state.md`

### 9.3 变异结果

`uv run python scripts/mutmut_scope.py --run batch20` → **106 个变异体 / survived = 0**（一轮清零；
`no tests` / `suspicious` / `timeout` 均 0，1.45 mutations/second）。

作用域说明：只含 `engine/layers/fragility.py`；`engine/pipeline.py` 的接线改动不在本批
（其既有 10 个等价变异体沿用卡 4-2 §7 的记录，本卡未新增 pipeline 变异体）。
