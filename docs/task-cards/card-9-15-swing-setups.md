# 卡 9-15 · 经典波段（swing）setup 判定 `services/swing_setups.py`

- **状态**：✅ 已完成（2026-12-20；`swing_setups.py` 四个 setup 纯函数 + `batch48` **331:3**（3 全等价）；全量 2918 passed / 99.59%；`swing_setups.py` 100%）
- **前置**：9-13（商品 bars）、8-11（三源 bars）、7-3/7-4（BBW 分位）
- **预估**：0.5–1d

## 0. 方法论（GitHub + 经典做法，卡 9-15 调研）

| Setup | 经典出处 / 规则 | 本卡落地条件（纯函数） |
|---|---|---|
| **TREND_PULLBACK** | `casoukmilert/swing-trading`（208★，breakout/pullback/momentum）、`sofus-nl/swing-trading-strategies` | 多：`SMA20>SMA50`、`close>SMA50`、`close ≤ SMA20×1.02`、`RSI14∈[30,55]`；空为镜像（`RSI14∈[45,70]`） |
| **DONCHIAN_BREAKOUT** | 海龟 20 日通道（`timchepeleff/turtles` 18★、Donchian+ATR 系列仓） | 收盘 > **不含当根**前 20 根最高（`donchian_high`）；空：< 前 20 根最低 |
| **RSI2_REVERSION** | Connors RSI(2) 均值回归（多个仓库） | `RSI2<10` 且 `close>SMA200` → 多；`RSI2>90` 且 `close<SMA200` → 空；无 SMA200 不判 |
| **SQUEEZE_BREAKOUT** | 波动压缩后突破（BBW 低分位 + 通道突破） | `compression_percentile ≤ thresholds.fragility_compression_below` 且上破/下破唐奇安通道 |

纪律：只输出「命中 / 原因」，**不下单、不定仓位、不做风控**（引擎与闸门负责）；样本不足一律 `None`（不拿 0/50 冒充）。

## 1. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/swing_setups.py`（新）：`SwingMetrics` / `SetupHit` / `sma` / `rsi` /
  `atr_pct` / `volume_ratio` / `donchian` / `swing_metrics` / `evaluate_swing_setups`
- [ ] `tests/test_swing_setups.py`（新）：指标精确值 + 四个 setup 命中（多/空）+ 阈值收紧 + 空 bars / 非正收盘报错
- [ ] `scripts/mutmut_scope.py`：新增 `batch48`
- [ ] 文档：`docs/task-cards/README.md` 9-15 行；本卡 + 证据

## 2. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] 不改 `engine/**`、`models/**`、`services/thresholds.py`、`pyproject.toml` / `uv.lock`
- [ ] 不改既有 `fragility_metrics.py`（只调用 `compression_percentile`）
- [ ] 不写日报脚本（那是卡 9-14）

## 3. 裁决 (Constraints)

- **D1｜指标口径**：`RSI` 用简单平均（Cutler）：无跌 → 100、无涨无跌 → 50；`ATR%` = 平均真实波幅 ÷ 收盘 ×100；
  `vol_ratio` = 当根量 ÷ 近 20 根均量（均量 ≤ 0 → `None`）；`donchian` **不含当根**（`bars[-window-1:-1]`）；
- **D2｜样本不足不猜**：`sma/rsi/atr_pct/volume_ratio/donchian` 样本不足或周期 < 1 一律 `None`；
- **D3｜收盘价非正报错**：`swing_metrics` / `evaluate_swing_setups` / `atr_pct` 遇 `close ≤ 0` →
  `SnapshotValidationError("swing_setups.bars", "收盘价必须为正")`；空 bars → `"bars 不能为空"`；
- **D4｜阈值复用**：压缩突破用 `thresholds.fragility_compression_below`（不新增魔法数），并允许注入 `thresholds`；
- **D5｜只读不写**：不改任何引擎契约与阈值默认值。

## 4. 验收标准 (Acceptance Criteria)

- [x] 波段 setup 单测通过 <!-- check: uv run pytest tests/test_swing_setups.py -q --no-cov -->
- [x] 引擎 / 模型 / 阈值 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异 `batch48`：**331:3**（复跑 survived = 3，全部为等价变异，见 §6.3；变异不写 `check`，按仓库惯例不勾）

## 5. 回退方案

删 `swing_setups.py` 与 `tests/test_swing_setups.py`；`mutmut_scope.py` 去掉 `batch48`。

## 6. 修订记录与验收数据（实现期）

### 6.1 改动清单

- `src/structure_sentinel/services/swing_setups.py`（新）：`SwingMetrics` / `SetupHit` / `sma` / `rsi` / `atr_pct` /
  `volume_ratio` / `donchian` / `swing_metrics` / `evaluate_swing_setups`（+ `_require_positive` /
  `_trend_pullback` / `_donchian_breakout` / `_rsi2_reversion` / `_squeeze_breakout`）；
- `tests/test_swing_setups.py`（新）：**24 条**（指标精确值 / 四个 setup 多空命中 / 阈值收紧 / 边界 / 报错 / 小正价）；
- `scripts/mutmut_scope.py`：新增 `batch48`（`swing_setups.py` + `tests/test_swing_setups.py`）。

### 6.2 验证数据

- 受影响子集（`uv run pytest tests/test_swing_setups.py -q --no-cov`）：**24 passed**；
- 全量 `uv run pytest -q`：**2918 passed / 分支覆盖 99.59%**；`swing_setups.py` **100%**（145 stmts / 54 branches）；
- `ruff check` / `ruff format --check`（381 files）/ `mypy`（225 files）/ `lint-imports`（11 kept, 0 broken）全绿；
- `engine/**`、`models/**`、`services/thresholds.py`、`pyproject.toml`、`uv.lock` 零改动（验收 2 已机读确认）。

### 6.3 变异 `batch48`（`swing_setups.py`，331 变异体）

- 首轮：**331 / 307 killed / survived = 24**，全是新函数的边界缺口：
  - 周期下界：`sma / rsi / atr_pct / volume_ratio / donchian` 的 `period < 1` → `<= 1` / `< 2`（`period = 1` 合法）；
  - 长度边界：`rsi` 的 `len < period + 1` → `< period - 1`、`atr_pct` 同、`volume_ratio` 的 `len < window` → `<= window`、
    `donchian` 的 `len < window + 1` → `<= window + 1` / `< window + 2`；
  - `atr_pct`：窗口 `bars[-(period + 1):]` → `bars[+(period + 1):]` / `bars[-(period + 2):]`；真实波幅少了「上跳空」或「下跳空」一项；
    `close <= 0.0` → `<= 1.0`；报错文案被改成 `None` / `XX收盘价必须为正XX`；
  - `volume_ratio`：`average <= 0.0` → `<= 1.0`。
- 补的断言（都落在 `tests/test_swing_setups.py`）：`sma(bars, 1)`；`rsi(bars, 1)` 多/空 + `len == period` → `None`；
  `atr_pct(bars, 5) is None`；新增 `test_atr_pct_window_and_true_range_terms`（混合振幅 + 上下跳空 + `close = 0.6`）；
  `atr_pct` 报错 `detail` 逐字；`volume_ratio(seq, 1)` / `(seq, 6)` / 均量 0.5；`donchian(bars, 1)` / `(bars, 4)`；
- 复跑：**331 / 328 killed / survived = 3**，3 个全部为**等价变异**：
  - `x_rsi__mutmut_21`：`change > 0.0` → `>= 0.0`（把 0.0 也收进涨幅列表，求和不变，`average_gain` 恒等）；
  - `x_rsi__mutmut_25`：`change < 0.0` → `<= 0.0`（同上，跌幅列表多收 0.0，求和不变）；
  - `x_swing_metrics__mutmut_51`：`rsi(bars, RSI_STANDARD)` → `rsi(bars)`（`rsi` 的默认周期就是 `RSI_STANDARD` = 14，同一份实现）。
- 结论：新代码**非等价幸存 = 0**。

### 6.4 实现期修正

- 首轮 `ruff check` 报 `RUF007`（`atr_pct` 用 `zip(window[:-1], window[1:])` 逐对取相邻）→ 改用
  `itertools.pairwise(window)`（语义相同）；改后重跑 `card_check` 7/7 PASS，重跑 `batch48` 数字不变。
