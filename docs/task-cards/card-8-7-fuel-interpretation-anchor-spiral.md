# 卡 8-7 · L3 形态分支 + L3.5 锚定校验 + L3.6 螺旋（全部默认关闭）

- **状态**：✅ 已完成（2026-12-18）｜所有新旋钮默认中性（`1.0` / 80-20 分位）；全量测试通过、分支覆盖率 99.60%；`batch33` **1068:14**（幸存 14 个全部为 §7.5 的等价变异，新模块 `anchor.py` 幸存 0）
- **前置**：8-6（契约字段就位）、7-3（L3.6 只给乘数先例）、7-8/7-10（新旋钮默认关闭先例）
- **预估**：1–1.5d（1 个新模块 + L3/L5/L3.6/流水线接入 + 5 组测试 + `batch33` 变异）

## 0. 问题

8-6 已把 `FuelType` / `FundamentalAnchor` / `spiral_trigger` 的契约形状定下来（零行为变更）。
本卡把它们真正**消费**起来，但全部通过**默认中性**的阈值开关接入（`1.0` / `80/20` 分位）：

- **L3 形态分支**：`GAMMA_HEDGE` 的上方墙按 `gamma_regime` 打折/放大（负 Gamma = 加速触发位，
  正 Gamma = 压制墙）。`gamma_regime` **由 `price` 与既有 `CapitalFlow.gex_flip_level` 推导**，不新增输入。
  **不翻 `zone.side`**（会连带反转 L8 的 NEXT_FUEL 取区）。
- **L3.5 锚定校验**：燃料方向 vs `FundamentalAnchor`（估值分位 + 盈利修正）→ `ALIGNED`/`CONFLICT`/`UNKNOWN`；
  `CONFLICT` 时抬 L5 赔率门槛、降 L7 仓位乘数——**不做方向否决**（与 L3.6 同范式）。
- **L3.6 螺旋**：`spiral_trigger is True` → 只乘 `spiral_position_multiplier`（默认 1.0），
  `reasoning["layer_3_6_fragility"]` 追加 `|SPIRAL`。

## 1. 目标 (Objective)

把 8-6 的三个契约字段接入引擎/判定层，**默认阈值下所有输出与 8-6 逐字段一致**（默认关闭）；
所有新逻辑都可由 `Thresholds` 覆盖并在 `reasoning` 留审计标签，为 9-x 校准提供可调旋钮。

## 2. 修改范围 (In-Scope)

- [ ] 新增 `src/structure_sentinel/services/anchor.py`（判定层；只出状态，不做否决）：
  - `gamma_regime(price, gex_flip_level) -> GammaRegime`：`None` 或 `price == flip` → `UNKNOWN`；
    `price > flip` → `POSITIVE`；`price < flip` → `NEGATIVE`；
  - `evaluate_anchor(direction, anchor, thresholds) -> AnchorVerdict(status, reasons)`：
    方向非 `LONG/SHORT` → `UNKNOWN`；`anchor is None` → `UNKNOWN`；
    估值分位 `≤ cheap_below` → 偏多、`≥ expensive_above` → 偏空（中间无信号）；盈利修正 `UP`→偏多 / `DOWN`→偏空 / `STABLE`→无信号；
    两信号打架 → `UNKNOWN`（不猜）；无信号 → `UNKNOWN`；同向 `ALIGNED` / 反向 `CONFLICT`
- [ ] 修改 `src/structure_sentinel/models/analysis.py`：`GammaRegime`、`AnchorStatus`、`AnchorVerdict`；
  `FuelStructure` 追加 `gamma_regime: GammaRegime = "UNKNOWN"`、`resistance_inverted: bool = False`
- [ ] 修改 `src/structure_sentinel/models/contracts.py`：`FragilityResult` 追加 `spiral: bool = False`
- [ ] 修改 `src/structure_sentinel/services/thresholds.py`（7 个新标量，全部默认中性）：
  `gamma_positive_wall_factor=1.0`、`gamma_negative_wall_factor=1.0`、`anchor_valuation_cheap_below=20.0`、
  `anchor_valuation_expensive_above=80.0`、`anchor_conflict_odds_multiplier=1.0`、
  `anchor_conflict_position_multiplier=1.0`、`spiral_position_multiplier=1.0`
- [ ] 修改 `src/structure_sentinel/services/fuel_structure.py`：`analyze_fuel(..., *, gamma_regime: GammaRegime = "UNKNOWN")`
  （keyword-only 新增）；`resistance_inverted = fuel_type == "GAMMA_HEDGE" and gamma_regime == "NEGATIVE"`
- [ ] 修改 `src/structure_sentinel/services/odds.py`：`_asymmetry(..., *, up_factor: float = 1.0)`；
  `_above_factor(fuel, thresholds)`（非 `GAMMA_HEDGE` 或 `UNKNOWN` → 1.0）；`assess_odds` 传入
- [ ] 修改 `src/structure_sentinel/engine/layers/fragility.py`：`spiral_trigger is True` → `spiral=True`、
  乘数 `× thresholds.spiral_position_multiplier`；标签不变；**不出现否决类关键词**（既有边界测试守门）
- [ ] 修改 `src/structure_sentinel/engine/pipeline.py`：
  - `analyze_fuel(..., gamma_regime=gamma_regime(price, flip))`（`flip` 取 `capital.gex_flip_level`，缺则 `None`）；
  - `_resolve_direction(..., *, anchor: FundamentalAnchor | None = None)`：`CONFLICT` 时
    `阈值 = odds_threshold × anchor_conflict_odds_multiplier`（默认 1.0）；既有 4 参调用兼容；
  - `multiplier = max(tail × fragility × anchor_factor, min_position_multiplier)`；
  - `reasoning` 增 `layer_3_5_anchor`；`layer_3_6_fragility` 在 `spiral` 时追加 `|SPIRAL`
- [ ] 修改 `pyproject.toml`：**仅**在 `[tool.importlinter]` 的「判定层（组合辅助除外）不得依赖数据层/适配层」
  契约 `source_modules` 加 `structure_sentinel.services.anchor`（**不碰依赖/`uv.lock`/mutmut 配置**）
- [ ] 测试：新增 `tests/test_anchor.py`；修改 `tests/test_fuel_structure.py`、`tests/test_odds.py`、
  `tests/test_engine_fragility.py`、`tests/test_engine_pipeline.py`、`tests/test_architecture.py`、
  `tests/test_thresholds.py`、`tests/test_backtest_calibration.py`（同步 `EXPECTED_THRESHOLD_DEFAULTS` 快照）
- [ ] 修改 `scripts/mutmut_scope.py`：新增 `batch33`（`anchor.py` + `odds.py` + `fuel_structure.py` + `fragility.py` + `pipeline.py` + 5 测试集）
- [ ] 修改 `docs/architecture.md`（层表加 L3.5 行 + 阈值清单追加）；`docs/task-cards/README.md` 索引；证据文件

## 3. 非任务范围 (Out-of-Scope) —— 绝对不要碰

- [ ] **不填 adapter 的 `fuel_type`**（推迟 8-8：GEX 仍是 `gex.example.test` 占位、扫描 `gex=n/a`，
  贴 `GAMMA_HEDGE` 只会换来恒 `UNKNOWN` 的 regime，没有意义）
- [ ] **不改 `panel.py`**（渲染文案零变化，避免牵连面板金标测试；展示另开小卡）
- [ ] **不做半衰期/时间衰减**（本仓无 zone 时间字段）、不接 GEX/ETF 真源、不引依赖/YAML/Pydantic
- [ ] 不改 `InstrumentParams` / `data/instruments/*.json`；不改任何既有阈值默认值；不改 7-x/8-x 已归档卡与报告
- [ ] 不改 `tests/test_backtest_calibration.py` 中除 `EXPECTED_THRESHOLD_DEFAULTS` 快照外的任何断言（不许放宽验收门槛）

## 4. 裁决 (Constraints)

- **D1｜负/正 Gamma 用「上方推力密度乘数」表达，不翻 `side`**：`GAMMA_HEDGE` + `POSITIVE` 用
  `gamma_positive_wall_factor`（<1 = Call Wall 是压制）；`NEGATIVE` 用 `gamma_negative_wall_factor`
  （>1 = 加速触发位）。默认都是 `1.0` ⇒ 行为零变化；数值留 9-x 校准。
- **D2｜`gamma_regime` 只推导、不新增输入**：用既有 `CapitalFlow.gex_flip_level`；缺值 → `UNKNOWN` → 乘数不生效。
- **D3｜锚定只改门槛/仓位，不做方向否决**：`UNKNOWN` 分支一律不改任何数值。
- **D4｜所有新阈值默认中性**：倍率 `1.0`；分位边界 `80/20` 只定“信号区间”，中间区间不产生信号。
- **D5｜审计可见**：`reasoning["layer_3_5_anchor"]` 恒出现（`UNKNOWN/ALIGNED/CONFLICT`）；
  `spiral` 以 `|SPIRAL` 后缀进 `reasoning["layer_3_6_fragility"]`。

## 5. 验收标准 (Acceptance Criteria)

- [x] `gamma_regime` 与 `evaluate_anchor` 规则矩阵（边界/冲突/缺项/方向不合法） <!-- check: uv run pytest tests/test_anchor.py -q --no-cov -->
- [x] L3 形态分支：`GAMMA_HEDGE+NEGATIVE → resistance_inverted=True`；非 GEX/默认 `UNKNOWN` 均 `False` <!-- check: uv run pytest tests/test_fuel_structure.py -q --no-cov -->
- [x] L5 上方乘数：默认阈值中性；`POSITIVE/0.5` 把 `up_side_heavy` 压回；`NEGATIVE/2.0` 放大；非 GEX 忽略 <!-- check: uv run pytest tests/test_odds.py -q --no-cov -->
- [x] L3.6 螺旋：默认 1.0 不改数、覆盖后按比例缩仓、只降仓且无否决词 <!-- check: uv run pytest tests/test_engine_fragility.py -q --no-cov -->
- [x] 流水线：`CONFLICT` 抬门槛（默认 1.0 不变）/降仓、`layer_3_5_anchor` + `|SPIRAL` 标签、锚为 `None` 时与 8-6 一致 <!-- check: uv run pytest tests/test_engine_pipeline.py -q --no-cov -->
- [x] 阈值默认快照与新键覆盖 <!-- check: uv run pytest tests/test_thresholds.py tests/test_backtest_calibration.py -q --no-cov -->
- [x] 架构：燃料/锚定模块无 `asset_class`/品种分支、且不做否决 <!-- check: uv run pytest tests/test_architecture.py -q --no-cov -->
- [x] 分层契约覆盖 `services.anchor` <!-- check: uv run lint-imports -->
- [x] 依赖未动 + 契约已扩（口径回填：9-54 已加 websockets，断言改「httpx 仍在 + websockets 已入」） <!-- check: uv run python -c "import pathlib; t=pathlib.Path('pyproject.toml').read_text(encoding='utf-8'); assert 'httpx>=0.27' in t and 'websockets>=16.1.1' in t and 'structure_sentinel.services.anchor' in t" -->
- [x] `uv.lock` 零改动 <!-- check: git diff --quiet -- uv.lock -->
- [x] 注册表只增不减（≥18；9-36/9-50 扩池后 91） <!-- check: uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())>=18, a()" -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异 `batch33`：survived = 0 或逐条记录等价/补测


## 6. 回退方案

删除 `src/structure_sentinel/services/anchor.py` 与 `tests/test_anchor.py`，回退 `models/analysis.py`、`models/contracts.py`、
`services/thresholds.py`、`services/fuel_structure.py`、`services/odds.py`、`engine/layers/fragility.py`、`engine/pipeline.py`、
`pyproject.toml`、`scripts/mutmut_scope.py`、相关测试与文档；所有开关默认中性 ⇒ 回退无行为残留。

## 7. 修订记录与验收数据（实现期）

### 7.1 改动清单

- 新增 `src/structure_sentinel/services/anchor.py`：`gamma_regime(price, gex_flip_level)`（>`flip` → POSITIVE、`<` → NEGATIVE、
  缺值/相等 → `UNKNOWN`）、**`upside_wall_factor(fuel_type, regime, thresholds)`**（上方墙推力密度乘数：只有 `GAMMA_HEDGE`
  才按 regime 读阈值；其余 1.0）、`evaluate_anchor(direction, anchor, thresholds)`（四态输入 → `ALIGNED/CONFLICT/UNKNOWN`，
  估值边界与盈利修正只出「偏多/偏空」信号，冲突/无信号一律 `UNKNOWN`）；模块内**无** `NO_TRADE`/`veto`/`allowed_directions` 字样；
- `models/analysis.py`：`GammaRegime`、`AnchorStatus`、`AnchorVerdict`；`FuelStructure.gamma_regime` / `resistance_inverted`；
- `models/contracts.py`：`FragilityResult.spiral: bool = False`；
- `services/thresholds.py`：7 个新标量（全部默认中性）：`gamma_positive_wall_factor=1.0`、`gamma_negative_wall_factor=1.0`、
  `anchor_valuation_cheap_below=20.0`、`anchor_valuation_expensive_above=80.0`、`anchor_conflict_odds_multiplier=1.0`、
  `anchor_conflict_position_multiplier=1.0`、`spiral_position_multiplier=1.0`；
- `services/fuel_structure.py`：`analyze_fuel(..., *, gamma_regime="UNKNOWN")`；`_resistance_inverted()`；
  `_asymmetry_ratio(..., above_factor=1.0)`，上方 pull 乘 `upside_wall_factor(...)`（**与 L5 同口径**）；
- `services/odds.py`：`_above_factor(fuel, thresholds)` 委托 `anchor.upside_wall_factor`；`_asymmetry(..., up_factor=1.0)`；
  `assess_odds` 传入按 `fuel_type/gamma_regime` 选出的乘数；
- `engine/layers/fragility.py`：`_apply_spiral`（`spiral_trigger is True` → 乘 `spiral_position_multiplier`、`spiral=True`；标签不变，只降仓）；
- `engine/pipeline.py`：`gamma_regime(price, _flip_level(inp))` 传入 `analyze_fuel`；`_resolve_direction(..., *, anchor=None)`
  用 `odds_threshold × _anchor_odds_factor`；`anchor_factor` 进 `multiplier`；`reasoning["layer_3_5_anchor"]`；
  `_fragility_label` 追加 `|SPIRAL`；`_flip_level` / `_anchor_odds_factor` / `_anchor_position_factor` 三个纯辅助；
- `pyproject.toml`：**仅**给「判定层（组合辅助除外）不得依赖数据层/适配层」契约的 `source_modules` 加 `structure_sentinel.services.anchor`
  （`git diff --stat` = 1 file / 1 insertion；`uv.lock` 零改动，依赖声明逐字未变）；
- 测试：新增 `tests/test_anchor.py`（锚定/γ/因子矩阵 + 逐字文案 + veto-token 边界）；`tests/test_fuel_structure.py`（形态分支 + 默认 `UNKNOWN` 不反转 + **不翻 zone.side**）、
  `tests/test_odds.py`（因子中性/压制/放大 + `up_factor` + 观察窗口文案逐字）、`tests/test_engine_fragility.py`（默认只置标记/覆盖倍率/缺输入 False）、
  `tests/test_engine_pipeline.py`（锚定 ALIGNED/CONFLICT/UNKNOWN、门槛与仓位、`|SPIRAL`、`_flip_level`、gamma 因子翻向、阈值透传用例）、
  `tests/test_architecture.py`（`FUEL_SCOPE` 加 `anchor.py`）、`tests/test_thresholds.py`（7 键覆盖）、
  `tests/test_backtest_calibration.py`（`EXPECTED_THRESHOLD_DEFAULTS` 快照同步 7 项）；
- 文档：`docs/architecture.md`（层表新增 L3.5 行 + L3 行补注 + 阈值清单追加）、`docs/task-cards/README.md` 索引。

### 7.2 实现期偏差（先改卡再改码）

- **Gamma 反转必须「单一来源」**：只把乘数放到 L5（`odds._asymmetry`）会出现方向与赔率打架——`odds.asymmetry` 被压成
  `down_side_heavy`（→ SHORT），但 `FuelStructure.asymmetry_ratio` 仍是原始比值 4.0（→ 空头赔率 `1/4=0.25 < 1.5`）直接 `L5_ODDS_BELOW_THRESHOLD`。
  故新增 `anchor.upside_wall_factor(...)` 作**唯一**乘数来源，L3 的 `_asymmetry_ratio` 与 L5 的 `_asymmetry` 都用它；
  默认 1.0 时两处都与卡前逐字段等价（实现期实测踩到、已修）。
- `gamma_regime` 改为**分支写法**（幂等早退改顺序判断）：原 `price > flip if ... else` 在 `price == flip` 已被前置早退吞掉，
  `>` → `>=` 是等价变异；改写法后等价消失、边界被测试钉死。
- 未做：adapter 的 `fuel_type` 标注（留 8-8，GEX 仍占位）、`panel.py` 展示、时间半衰期（本仓无机制）——按卡 §3。

### 7.3 与卡 8-6 用例的接口调整（零行为承诺的延续）

- 卡 8-6 的两条「填字段后 `TradePlan` 与基线逐字段相等」改为**忽略 `reasoning` 的数值逐字段相等**：
  `test_fundamental_anchor_does_not_change_numbers_at_default_thresholds`、`test_spiral_trigger_does_not_change_numbers_at_default_thresholds`
  （默认倍率 1.0 下只多 `layer_3_5_anchor` 状态与 `|SPIRAL` 标签；方向/止损止盈/仓位/决策全等）；
- 卡 8-6 的 `test_spiral_trigger_is_inert_until_8_7` 由 `test_spiral_trigger_only_sets_flag_at_default_multiplier` 取代
  （8-7 起 `spiral` 标记会置 `True`，乘数仍默认 1.0）。

### 7.4 变异 `batch33`（`anchor.py`＋`odds.py`＋`fuel_structure.py`＋`fragility.py`＋`pipeline.py`）

`uv run python scripts/mutmut_scope.py --run batch33 --max-children 12`（清 `mutants/` 重跑）：

- 首轮：**1069 个变异体 / 1044 killed / 25 survived**；逐个看 diff 后分两类处理：
  - **补测（11 个）**：anchor 4（`gamma_regime` 的 `>`→`>=` 等价结构 + `_revision_signal` 文案 3 处）、odds 1（`_window_alert` 文案被改成 `None`）、
    pipeline 6（`anchor=` 未传给 `_resolve_direction` 2 个、`evaluate_anchor` 丢 `thresholds`、`_anchor_odds_factor` 丢 `thresholds`、
    `ExitRequest` 丢 `thresholds`、`_precheck` 的 `evaluate_trend` 丢 `thresholds`）；
  - **判定为等价（14 个，记录理由）**：见 §7.5。
- 复跑（清 `mutants/`）：**1068 个变异体 / 1054 killed / survived = 14**（**全部是 §7.5 的等价变异**；新模块 `anchor.py` 幸存 **0**）。

### 7.5 等价变异清单（14 个，均在 `engine/pipeline.py`）

| 变异体 | 变化 | 等价理由 |
|---|---|---|
| `run_pipeline` mutmut_10 / `_market_state` mutmut_5、mutmut_7 | `_market_state(inp, None)`；`evaluate_market_state(inp.bars, None)` / 省略 `thresholds` | `evaluate_market_state` 在当前实现里**不消费 `thresholds`**（签名留有参数）⇒ 传 `None`、省略默认、传原值三者结果相同 |
| `run_pipeline` mutmut_71 / mutmut_74 | `OddsInputs(pricing=None)` / `scenarios=None` | `services/odds.py` 当前**不消费** `OddsInputs.pricing/scenarios`（契约留位），改 `None` 不影响任何输出 |
| `run_pipeline` mutmut_122 | `discipline_reason = ""`（原 `None`） | 后续只用 `discipline_reason or "SKIPPED"` 与 `"OK"` 赋值 ⇒ `None` 与 `""` 等价 |
| `run_pipeline` mutmut_170 | `ExitRequest(params=None)` | 流水线始终传 `stop=StopChoice`，`build_exit_plan` 只在 `stop is None` 时才读 `params` |
| `run_pipeline` mutmut_181、189、190、191、192、193、194 | `exit_gate=None` / `_blocked(...)` 里改 `reason/symbol/timestamp=None` 或删关键字 | 7-7 之后目标要么取「满足 `min_reward_risk` 的燃料区」要么合成 `max(2R, min_reward_risk)` ⇒ `_exit_gate` 在流水线里**恒为 `None`、早退分支不可达**（`pipeline.py:161` 在覆盖率报告里本就未覆盖）；属**不可达分支上的等价**，建议另开卡清理该死分支 |

### 7.6 遗留

- 变异项 `[ ]` 保持未勾（与 8-4/8-5/8-6 先例），结论见 §7.4/§7.5：**1068:14（等价已记录）**；
- 新阈值默认全中性（1.0 / 80-20 分位边界）：**9-x 校准前禁止改默认**；`gamma_positive/negative_wall_factor`、
  `anchor_conflict_*`、`spiral_position_multiplier` 的数值需要挂回测（7-8 口径）才有资格启用；
- 8-8 前置：GEX/期权链真源（`gex.example.test` 占位）、`us_stock` 等 adapter 填 `fuel_type`、`panel` 展示 `fuel_type/gamma_regime`。


