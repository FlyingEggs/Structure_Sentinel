# 卡 9-6 · 新旋钮（L3 形态 / 锚定 / 螺旋）的校准尝试 —— 数据前置不足，保持默认关闭

- **状态**：✅ 已完成（2026-12-19）｜实测两组网格（全 0.5 / 全 2.0）读数**逐字段相同**（trades 563 / expectancy −0.0087 / OOS 126 全同）→ **不可校准**；5 个旋钮保持默认 1.0；`tests/test_neutral_multipliers.py` 22 passed；零 `src/` 改动
- **前置**：8-7（5 个中性乘数）、7-8（trail 口径）、7-10（calibrate 现行流程）
- **预估**：0.5–1d（实测 2 组网格 + 1 个契约测试 + 报告；**零业务代码改动**）

## 0. 问题（2026-12-19 核查）

卡 8-7 引入 5 个默认中性乘数，需要校准才能启用：

| 旋钮 | 默认 | 何时才生效 |
|---|---|---|
| `gamma_positive_wall_factor` | 1.0 | `fuel_type == "GAMMA_HEDGE"` 且 `gamma_regime == "POSITIVE"` |
| `gamma_negative_wall_factor` | 1.0 | `fuel_type == "GAMMA_HEDGE"` 且 `gamma_regime == "NEGATIVE"` |
| `anchor_conflict_odds_multiplier` | 1.0 | `evaluate_anchor(...) == "CONFLICT"`（要有 `FundamentalAnchor`） |
| `anchor_conflict_position_multiplier` | 1.0 | 同上（CONFLICT） |
| `spiral_position_multiplier` | 1.0 | `FragilityInput.spiral_trigger is True` |

**但历史回放里这些输入一个都没有**：`services/backtest_inputs.py::build_engine_inputs` 只产
`market` + `bars`，其余全是默认值 → `capital`(`gex_flip_level`)=`None`、分区 `fuel_type` 来自
`volume_profit` 代理 = `UNKNOWN`、`fundamental_anchor=None`、`fragility=None`。
于是 5 个乘数在回放中**恒走到 1.0 分支**；任何网格取值都会得到**逐字段相同的读数**——
若按 `select_best` 的 tie-break 去「选优」，选出来的只是字典序最小点，是**假校准**。

## 1. 目标

1. 用**实测**证明：这 5 个旋钮在当前回放里**不可区分**（不是像 7-5~7-10 那样「跑出 FAIL」，而是「读数全同、没有信息量」）；
2. 结论落到「**保持默认 1.0（关闭）**」+ 写清**数据前置清单**（缺哪几类历史数据才能开始校准）；
3. 用契约测试把「无输入时 5 个旋钮不改变 `TradePlan`」钉住（将来数据接进去后此测试会红 → 那正是可以开始校准的信号），
   并补一条「有 `GAMMA_HEDGE` + 负 Gamma 时旋钮确实起作用」的正向对照（证明只是缺输入，不是线没接）。

## 2. 修改范围 (In-Scope)

- [ ] 新增 `docs/reports/card-9-6-inert-knobs-calibration.md`：两段实测（`scripts/calibrate.py --grid-file` 外部网格：
  全 0.5 / 全 2.0 各 1 点，BTC 1h，成本 2/4，7-8 口径）+ 数据指纹 + 数据前置清单；
- [ ] 新增 `tests/test_neutral_multipliers.py`：
  - `test_neutral_multipliers_are_inert_without_their_inputs`（5 键 × 3 值 参数化，`TradePlan` 与基线全等）；
  - `test_gamma_wall_factor_bites_when_inputs_exist`（`GAMMA_HEDGE` + `gex_flip_level` 下的正向对照：读数确实变化）；
- [ ] `docs/task-cards/README.md`：索引加 9-6 行
- [ ] 证据：`card_check --card ... --strict --write-evidence`

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] **不改任何阈值默认值**（`services/thresholds.py` 的 5 个乘数保持 1.0）、**不改 `CALIBRATION_GRID`**（保持 7-10 的 6 点）
- [ ] 不改 `engine/**`、`models/**`、`services/decision.py`、`services/backtest_inputs.py`（**不往回放里造数据**）
- [ ] 不改 `scripts/calibrate.py` / `backtest/**`（校准工具本卡不动）
- [ ] 不新增依赖、不改 `pyproject.toml` / `uv.lock`

## 4. 裁决 (Constraints)

- **D1｜结论是「不可校准（UNAVAILABLE）」**：不是 PASS/FAIL，也不改默认值（与 7-5 起「选点只进报表、不回写」一致）；
- **D2｜不把 5 个键塞进 `CALIBRATION_GRID`**：会把 7-10 的 6 点网格挤爆（5×2^5=32 > `MAX_GRID_POINTS=24`）且稀释语义；
  改用 `--grid-file` 的一次性外部网格（`scripts/calibrate.py` 已支持）；
- **D3｜实测必须同数据同成本**：BTC 1h（`fetch_history.py` 重下，记指纹）＋ `--spread-bps 2 --commission-bps 4`；
- **D4｜两条对照都要有**：无输入的「不敏感」是结论；有输入（`GAMMA_HEDGE`+负 Gamma）的「敏感」是反证（证明线是通的，只是回放没数据）；
- **D5｜数据前置清单必须可核对**：写明每类缺口的对应字段与当前不存在的原因（无历史 GEX、无基本面锚数据、无螺旋触发器历史）。

## 5. 验收标准 (Acceptance Criteria)

- [x] 契约测试通过（不敏感 + 正向对照） <!-- check: uv run pytest tests/test_neutral_multipliers.py -q --no-cov -->
- [x] 引擎 / 模型 / 阈值 / 回测 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/thresholds.py src/structure_sentinel/backtest/ pyproject.toml uv.lock -->
- [x] 既有 pipeline 回归不破 <!-- check: uv run pytest tests/test_engine_pipeline.py -q --no-cov -->
- [x] 注册表只增不减（≥18；9-36/9-50 扩池后 91） <!-- check: uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())>=18, a()" -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异：本卡不改 `src/`（只加测试 + 文档），无批次

## 6. 回退方案

删 `docs/reports/card-9-6-inert-knobs-calibration.md`、`tests/test_neutral_multipliers.py`、本卡与证据；
回退后代码与阈值与 8-19 收尾时逐字一致。

## 7. 修订记录与验收数据（实现期）

### 7.1 改动清单

- `docs/reports/card-9-6-inert-knobs-calibration.md`（新）：实测报告（数据指纹、两组读数表、不可区分的原因、数据前置清单）；
- `docs/reports/card-9-6-knobs-low-grid.json` / `card-9-6-knobs-high-grid.json`（新）：外部网格（5 键全 0.5 / 全 2.0，各 1 点）；
- `docs/reports/card-9-6-inert-knobs-low.{md,json}`、`card-9-6-inert-knobs-high.{md,json}`（新）：`calibrate.py --report` 的原始产出；
- `tests/test_neutral_multipliers.py`（新，22 用例）：`test_baseline_replay_input_is_a_trade` +
  `test_neutral_multipliers_are_inert_without_their_inputs`（5 键 × 4 值 = 20 点）+ `test_gamma_wall_factor_bites_when_inputs_exist`；
- `docs/task-cards/README.md` 9-6 行；本卡 + 证据；
- **`src/` 零改动**（不改阈值默认、不改 `CALIBRATION_GRID`、不改 engine/backtest）。

### 7.2 裁决执行

- **D1**：结论 = 不可校准（不是 PASS/FAIL）；`git diff --quiet -- …thresholds.py engine/ …` 通过（默认值未动）；
- **D2**：未把 5 键塞进 `CALIBRATION_GRID`（会 32 点 > 24 上限）；用 `--grid-file`（`card-9-6-knobs-*-grid.json`）；
- **D3**：同一数据（`btc_1h.csv` sha256 `f4cee574…`，rows 35496、span 1479.00）+ 同一成本（`--spread-bps 2 --commission-bps 4`）；
- **D4**：双向对照：20 个「无输入→不敏感」参数点 + 1 个「有 `GAMMA_HEDGE`+负 Gamma→敏感」正对照；
- **D5**：报告 §5 列出数据前置（历史 GEX / `GAMMA_HEDGE` 分区 / `FundamentalAnchor` / `spiral_trigger`）。

### 7.3 实测数据（详见报告）

| | low（全 0.5） | high（全 2.0） |
|---|---|---|
| in-sample | trades=563 win=0.3872 PF=0.9301 exp=−0.0087 MDD=0.0838 equity=95.1210 | **完全相同** |
| out-of-sample | trades=126 win=0.4048 PF=1.0052 exp=0.0006 MDD=0.0352 equity=100.0801 | **完全相同** |
| verdict | FAIL（WIN_RATE_BELOW_45, PROFIT_FACTOR_BELOW_1_5） | 同左 |

`thresholds_hash` 不同（`1826c1e3…` vs `2ba1f5f4…`）只因 5 个字段取值不同；读数完全相同 ⇒ 无信息量。
一次 calibrate 单点耗时 ≈4–5 分钟（35 496 根 1h，本机 Windows）。

### 7.4 验证数据

- `tests/test_neutral_multipliers.py`：**22 passed**；
- 全量 `uv run pytest -q`：**2788 passed / 分支覆盖 99.64%**（阈值 97%）；
- `ruff check .` / `ruff format --check .` / `mypy .`（214 files）/ `lint-imports`（11 kept, 0 broken）全绿；
- `card_check --card docs/task-cards/card-9-6-inert-knobs-calibration.md --strict --write-evidence`：**9/9 PASS**。
