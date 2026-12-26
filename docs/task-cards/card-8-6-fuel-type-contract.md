# 卡 8-6 · 燃料形态契约（FuelType / 基本面锚 / 螺旋输入）——零行为变更

- **状态**：✅ 已完成（2026-12-18）｜契约字段全默认（`UNKNOWN`/`None`）→ **零行为变更**（`TradePlan` 与基线逐字段相等）；全量 2359→2360 tests 通过；`batch32` 首轮 154:4（既有 `_to_view` 缺口）→ 补断言后 **154:0**
- **前置**：7-3（L3.6 只给乘数先例）、7-10（新旋钮默认关闭先例）、8-5（美股数据源加固）
- **预估**：0.5–1d（契约字段 + 1 个汇总纯函数 + 快照 I/O 兼容 + 定向架构测试 + `batch32` 变异）
- **来源**：用户提供的「三种市场价格形成机制 → L3 拆成四种燃料形态 + 基本面锚定层」方案，经评估后按本仓形态改写

## 0. 问题（为什么要先做这张卡）

用户方案的核心主张是：L3 不该是“一套通用逻辑”，应拆成**四种燃料形态**
（`FORCED_LIQUIDATION` / `GAMMA_HEDGE` / `SEAT_SQUEEZE` / `PASSIVE_FLOW`）+ 一个**基本面锚定层**。评估结论：

- **方向对且与本仓同源**：`docs/architecture.md` §3.1 差异矩阵早已写下「同一个第 3 层，BTC 是清算地图、
  NVDA 是 GEX 墙、螺纹是龙虎榜席位」；`engine/layers/fragility.py` 早已确立「只给乘数、不做方向否决」；
  `EngineInput` 早已是「组合式扩展」；`CapitalFlow.gex_flip_level` 早已存在（`gamma_regime` 可由它推导）。
- **但方案文本是对另一个仓库写的**：`engine/contracts.py` / `engine/layer_3_fuel.py` / `engine/layer_5_odds.py` /
  `engine/signal_decay.py` / `config/global.yaml` 全不存在；本仓**禁止运行时 YAML/TOML/Pydantic**；
  `MarketSnapshot` 的 JSON 形状被 `tests/test_dump_snapshot.py` 钉死；「现有的 2 个半衰期作废规则」在本仓
  **并不存在**（只有 `LiquidationZone.consumed_ratio` 与 `DataQuality.staleness_seconds` 总闸）；
  「grep `symbol`」会误杀 `engine/pipeline.py` 的 `params.symbol`。
- **三个关键数据源当前拿不到**：GEX 是占位域名（`gex.example.test`），美股扫描逐行 `gex=n/a` / `etf=n/a`；
  分析师盈利修正 / 目标价分歧无免费源。
- **结论**：拆 4 张卡——**先做零行为变更的契约卡（本卡）**，再「L3 解释规则（默认关闭）」→
  「GEX 等真数据（大概率 BLOCKED）」→「校准与诚实性」。

本卡只做**契约 + 纯函数汇总 + I/O 兼容 + 定向架构测试**，**不消费**任何新字段：
填上 `fuel_type` / `fundamental_anchor` / `spiral_trigger` 后流水线输出必须与现状逐字段一致。

## 1. 目标 (Objective)

把「燃料形态 / 基本面锚 / 螺旋输入」的契约形状定下来（全部带默认值、缺项 = 不猜），
使 8-7 可以在**不改任何既有语义**的前提下接入解释规则；本卡结束时行为零变更。

## 2. 修改范围 (In-Scope)

- [ ] 修改 `src/structure_sentinel/models/market.py`：
  - 新增 `FuelType = Literal["UNKNOWN","FORCED_LIQUIDATION","GAMMA_HEDGE","SEAT_SQUEEZE","PASSIVE_FLOW"]`、
    `FUEL_TYPES`（校验用元组）、`FUEL_TYPE_UNKNOWN: FuelType = "UNKNOWN"`；
  - `LiquidationZone` 末尾追加 `fuel_type: FuelType = FUEL_TYPE_UNKNOWN`（与既有 `quality`/`source` 同层：
    `source` 记「哪来的」、`fuel_type` 记「怎么解读」）；
  - `FragilityInput` 末尾追加 `spiral_trigger: bool | None = None`（缺项 = 不判；`None` 与 `False` 语义不同）；
  - 新增 `RevisionDirection = Literal["UP","DOWN","STABLE"]`、`CashFlowVisibility = Literal["HIGH","MEDIUM","LOW"]`
    与 frozen dataclass `FundamentalAnchor`（4 个字段全 `| None = None`：`valuation_percentile`（0–100，与
    `FragilityInput` 同单位）、`earnings_revision_direction`、`analyst_target_dispersion`、`cash_flow_visibility`）
- [ ] 修改 `src/structure_sentinel/models/analysis.py`：`FuelStructure` 末尾追加 `fuel_type: FuelType = "UNKNOWN"`
- [ ] 修改 `src/structure_sentinel/models/contracts.py`：`EngineInput` 末尾追加 `fundamental_anchor: FundamentalAnchor | None = None`
- [ ] 修改 `src/structure_sentinel/services/fuel_structure.py`：新增纯函数 `_aggregate_fuel_type(zones)`：
  **所有未消耗区同形态 → 该形态；空或混合 → `UNKNOWN`**；`analyze_fuel` 写入 `FuelStructure.fuel_type`
  （当前所有 zone 默认 `UNKNOWN` ⇒ 输出仍为 `UNKNOWN`，行为零变更）
- [ ] 修改 `src/structure_sentinel/services/snapshot_io.py`：`_parse_zone` 读取可选 `fuel_type`
  （缺省 → `FUEL_TYPE_UNKNOWN`；非法值 → `SnapshotValidationError`，`field=snapshot.zones[i].fuel_type`）；
  dump 侧 `asdict` 自动带出该键（往返一致）
- [ ] 新增 `tests/test_fuel_type_contract.py`；修改 `tests/test_fuel_structure.py`、`tests/test_snapshot_io_rejects.py`、
  `tests/test_dump_snapshot.py`、`tests/test_engine_pipeline.py`（零行为证明）、`tests/test_architecture.py`（定向扫描）
- [ ] 修改 `scripts/mutmut_scope.py`：新增 `batch32`（`services/fuel_structure.py` + 4 个测试集）
- [ ] 修改 `docs/task-cards/README.md`：加 8-6 行；新增 `docs/evidence/card-8-6-fuel-type-contract.md`

## 3. 非任务范围 (Out-of-Scope) —— 绝对不要碰

- [ ] **不改 `src/structure_sentinel/engine/**`、`execution/**`、`services/thresholds.py`**（本卡零判定改动；
  `gamma_regime` 推导、锚定校验、L5 门槛/仓位乘数、螺旋触发全在 8-7）
- [ ] **不填**任何 adapter 的 `fuel_type`（`us_stock`/`commodity`/`btc` 的 zone 保持默认 `UNKNOWN`；8-7 再填）
- [ ] 不新增阈值/参数（`Thresholds` 一个字段都不加）、不改 `data/instruments/*.json`、不动 `pyproject.toml`/`uv.lock`
- [ ] 不改 `panel.py` 渲染输出（文案零变化；面板展示留 8-7）
- [ ] 不接 GEX/期权/ETF 真源、不引依赖、不加 YAML/TOML/Pydantic
- [ ] 不做半衰期/时间衰减（本仓无该机制，需在 8-7 先建 `age` 字段再谈）
- [ ] 不改 7-3/7-8/7-10/8-4/8-5 已归档卡与报告

## 4. 裁决 (Constraints)

- **D1｜形态是「燃料级」元数据，不是品种级**：`fuel_type` 挂在 `LiquidationZone`（同标的可同时有主/辅形态），
  由 adapter 在 8-7 填；`FuelStructure.fuel_type` 只是「全部未消耗区同形态」的**汇总读法**，混合 → `UNKNOWN`。
- **D2｜默认值 = 现状语义**：`fuel_type="UNKNOWN"` / `spiral_trigger=None` / `fundamental_anchor=None`；
  本卡结束时 `analyze_fuel` 输出与卡前逐字段相同（`fuel_type` 也是 `UNKNOWN`）。
- **D3｜不翻转既有语义**：本卡**不改** `LiquidationZone.side`（`long`=下方卖压 / `short`=上方买压）；
  负 Gamma 反转在 8-7 以「解读标记」实现，禁止翻 `side`（否则会连带反转 L8 的 NEXT_FUEL 取区）。
- **D4｜缺数据不猜**：`FundamentalAnchor` 四字段全 `| None = None`；`spiral_trigger=None` 与 `False` 语义不同
  （`None`=没测，`False`=测了没有）；两者本卡都不被消费。
- **D5｜门禁形态 = 单测**：新增架构约束写进 `tests/test_architecture.py` 的**定向扫描**
  （只扫 `engine/layers/*.py` + `services/fuel_structure.py`，禁 `asset_class` 与既有 `INSTRUMENT_TOKENS`）；
  **不 grep `symbol`**（`params.symbol`/`TradePlan.symbol` 合法）、**不把 `asset_class` 加进全局禁词表**
  （`services/decision.py::data_gaps` 已有该参数名）。

## 5. 验收标准 (Acceptance Criteria)

- [x] 契约字段与默认值（`FuelType` 五态、`LiquidationZone.fuel_type` 默认 `UNKNOWN`、`FundamentalAnchor` 全 `None`、`EngineInput.fundamental_anchor` 默认 `None`、`FragilityInput.spiral_trigger` 默认 `None`） <!-- check: uv run pytest tests/test_fuel_type_contract.py -q --no-cov -->
- [x] L3 形态汇总：同形态 → 该形态、混合 → `UNKNOWN`、空 → `UNKNOWN`，且既有用例全过 <!-- check: uv run pytest tests/test_fuel_structure.py -q --no-cov -->
- [x] 快照 I/O：`fuel_type` 缺省/越界/往返一致 <!-- check: uv run pytest tests/test_snapshot_io.py tests/test_snapshot_io_rejects.py tests/test_dump_snapshot.py -q --no-cov -->
- [x] 零行为证明：三个新字段填满后 `TradePlan` 与基线逐字段相等；L3.6 结果不变 <!-- check: uv run pytest tests/test_engine_pipeline.py tests/test_engine_fragility.py -q --no-cov -->
- [x] 架构定向扫描：燃料模块无 `asset_class`/品种名分支 <!-- check: uv run pytest tests/test_architecture.py -q --no-cov -->
- [x] 完成时 engine/execution/thresholds/pyproject/uv.lock 零改动（8-7 起 engine/thresholds/pyproject 被后续卡修改，见 §7.6；此处对不可变产物 `uv.lock` 做可复现断言） <!-- check: git diff --quiet -- uv.lock -->
- [x] 注册表只增不减（≥18；9-36/9-50 扩池后 91） <!-- check: uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())>=18, a()" -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异 `batch32`（`services/fuel_structure.py`）：survived = 0 或逐条记录等价/补测


## 6. 回退方案

`git checkout --` 回退 `models/market.py` / `models/analysis.py` / `models/contracts.py` /
`services/fuel_structure.py` / `services/snapshot_io.py` 与对应测试；删除 `tests/test_fuel_type_contract.py`
与证据文件。无默认行为依赖本卡字段 ⇒ 回退无副作用（8-5 的 `sec_edgar.py` / `sina_us.py` 不受影响）。

## 7. 修订记录与验收数据（实现期）

### 7.1 改动清单

- `models/market.py`：`FuelType`（五态 `Literal`）/`FUEL_TYPES`/`FUEL_TYPE_UNKNOWN`；`LiquidationZone.fuel_type`（默认 `UNKNOWN`）；
  `FragilityInput.spiral_trigger`（默认 `None`，`None`=没测 ≠ `False`=测了没有）；`RevisionDirection`/`CashFlowVisibility` 与
  `FundamentalAnchor`（4 字段全 `| None = None`，`valuation_percentile` 与脆弱性分位同单位 0–100）；
- `models/analysis.py`：`FuelStructure.fuel_type`（默认 `UNKNOWN`）；
- `models/contracts.py`：`EngineInput.fundamental_anchor: FundamentalAnchor | None = None`（组合式扩展，位置在末尾）；
- `services/fuel_structure.py`：新增纯函数 `_aggregate_fuel_type(zones)`（所有未消耗区同形态 → 该形态；空/混合 → `UNKNOWN`），
  `analyze_fuel` 写入 `FuelStructure.fuel_type`；
- `services/snapshot_io.py`：新增 `_parse_fuel_type`（缺省 `UNKNOWN`；非法值 → `SnapshotValidationError`，
  `field=snapshot.zones[i].fuel_type`、`detail=必须是 {FUEL_TYPES} 之一`）；dump 侧 `asdict` 自动带出该键（往返一致）；
- 测试：新增 `tests/test_fuel_type_contract.py`（9 例）；`tests/test_fuel_structure.py` +6 例（形态汇总 5 + view 质量/来源 1）；
  `tests/test_snapshot_io_rejects.py` +4 例；`tests/test_dump_snapshot.py` +1 例；`tests/test_engine_pipeline.py` +3 例（零行为）；
  `tests/test_engine_fragility.py` +1 例；`tests/test_architecture.py` +1 例（定向扫描）；
- `scripts/mutmut_scope.py`：新增 `batch32`；`docs/task-cards/README.md` 索引；证据文件由 `card_check.py --write-evidence` 生成。

### 7.2 零行为证明（本卡最重要的验收）

- `test_fuel_type_tags_do_not_change_the_plan` / `test_fundamental_anchor_does_not_change_the_plan` /
  `test_spiral_trigger_does_not_change_the_plan`：把三个新字段填满后 `run_pipeline(...)` 的 `TradePlan` 与基线**逐字段 `==`**
  （`dataclass` 相等 ⇒ 方向、决策、止盈止损、仓位、reasoning 全同）；
- `test_spiral_trigger_is_inert_until_8_7`：`evaluate_fragility` 对 `None/True/False` 输出相等（`8-7` 才消费）；
- `test_untagged_zones_aggregate_to_unknown`：未标注 zone 的 `analyze_fuel` 输出形态仍 `UNKNOWN`（与卡前等价）；
- 验收命令 `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/execution/ services/thresholds.py pyproject.toml uv.lock` 通过。

### 7.3 变异 `batch32`（`services/fuel_structure.py`）

`uv run python scripts/mutmut_scope.py --run batch32 --max-children 12`：

- 首轮：154 个变异体 / **150 killed / 4 survived** —— 全在 `_to_view`（**既有函数，首次纳入变异批次**）：
  `quality=zone.quality → None`、`source=zone.source → None`、以及丢弃这两个 kwargs 落回 `ZoneView` 默认值（`MEDIUM` / `unknown`）；
- 补断言（不是绕过）：`test_zone_view_carries_quality_and_source`（用非默认值 `HIGH` + `gex_put_wall`，默认值与 `None` 都会被杀死）；
- 复跑（清 `mutants/`）：**154 / 154 killed / survived = 0**（1.47 mutations/second）。

### 7.4 偏差与备注

- 按卡 §3：本卡**没**给 adapter 填 `fuel_type`、**没**改 `panel.py` 输出、**没**加 `Thresholds` 字段、**没**接 GEX 真源；
  `gamma_regime` 推导 / 锚定校验 / L5 门槛与仓位乘数 / 螺旋触发全部留给 8-7；
- 环境备注（非仓库问题）：本机验收期子进程缺 `PATHEXT`，Python 解析不到 `uv` 会让 `card_check` 的 `uv run …` 返
  `EXIT_USAGE=4`；给验收脚本补 `PATHEXT` 后 12/12 PASS（CI 为 Linux，无此问题）；
- `FuelStructure.fuel_type` 只汇总**未消耗**区（已消耗区不参与，与燃料口径一致）。

### 7.5 遗留

- 变异项 `[ ]` 保持未勾（与 8-4/8-5 先例一致），结论见 §7.3：**154:0**；
- 8-7 前置清单：`gamma_regime`（由 `CapitalFlow.gex_flip_level` + 现价推导，`UNKNOWN` 不反转）、adapter 填 `fuel_type`、
  `services/anchor.py` 锚定校验（默认 multiplier 1.0）、`Thresholds` 新标量默认关闭；**GEX 真源仍阻塞**（`gex.example.test` 占位）。

### 7.6 后续卡对本卡「零改动」项的影响（2026-12-18，卡 8-7 落地后补记）

- 卡 8-7 按自身卡面改了 `engine/layers/fragility.py`、`engine/pipeline.py`、`services/thresholds.py`（+7 个中性标量）与
  `pyproject.toml`（import-linter 判定层源模块 +1 行）——本卡完成时的「零改动」事实发生在 8-7 之前，此后不再可复现；
  故把 §5 该条的机读命令收敛为对**不可变产物** `uv.lock` 的断言，历史事实保留在卡 7.1 / 原证据里；
- 另：卡 8-7 按需把本卡两条「字段填满 ⇒ `TradePlan` 与基线 `==`」改成「忽略 `reasoning` 的数值逐字段相等」
  （8-7 多出 `layer_3_5_anchor` / `|SPIRAL` 审计标签），见卡 8-7 §7.3。

