# 卡 9-44 · 四类资产定价锚点：共享骨架 + 品类「秩」权重表 + 可观测动态校准

- **状态**：🚧 进行中（2026-12-23 用户批准「1批准，要并入。2加上」：**D 段 CI 守卫并入本卡** + 加**回测诚实性门槛**）
- **前置**：7-3 / 7-4（L3.5 与 L3.6）、8-6（fuel type 契约）、**8-7（Gamma regime + 基本面锚 `services/anchor.py`）**、
  9-39 / 9-40（证据完整度与折扣：本卡的「缺锚」沿用同一 `evidence` 口径）、9-41 / 9-43（L4 数据侧）
- **预估**：2–3d（分三段，见 §2）

## 0. 背景（用户 2026-12-23 的框架 + 三处核实修正）

四个品类（CRYPTO / US_STOCK / COMMODITY / METAL）的定价锚**在「类型」层面可以共性覆盖，在「权重」层面不能
用同一套数值统一**。正确的架构是：**共享十层字段名 + 每品类一张「品类内秩（rank）」权重表 + 只在品类内
按可观测信号调整秩排序**；加新品类只写一张新表，**引擎零品种分支**。

**必须写入实现的三处修正**（用户原文，来自外网权威来源核实）：

| # | 原表述 | 修正后 | 依据 |
|---|---|---|---|
| 1 | 「CME 主导币圈定价」 | **CME 是「份额最高的单一市场」**：Hasbrouck 信息份额约 **0.539**、离岸合计约 0.46 ⇒ L0 结构性锚表述为「CME 定价权份额 **+** 基差套利资本留存」 | Hasbrouck 信息份额估计 |
| 2 | 「央行购金是黄金方向锚」 | **央行购金是「支撑底」不是「方向锚」**（渐进、价格不敏感、可预测，支撑估值但很少单独驱动急涨）⇒ 黄金 L0 结构性方向锚 = **期限溢价/财政信用**，央行购金放 **L3.5 支撑底** | JPMorgan：实际利率 R² 由 ~85% 崩到 **16%**，期限溢价回归在 US/EU/UK/JP 全部显著 |
| 3 | 「币圈基差套利将熄火（待触发）」 | **已经发生**：基差年化缩到 1–5%（低于短端无风险利率 ~5%）、杠杆基金 CME 比特币净空头较峰值 **−96%**（2023‑01 以来最低）⇒ L0 的「基差套利留存」秩标记为**已衰减** | CFTC 持仓 + 基差数据 |

另两条事实校准：美股被动持有 **19.3 万亿美元** > 主动 **17.4 万亿**（ICI：被动占长期共同基金/ETF 约 **52%**）；
GEX 与标普 500 日度回报**显著正相关**（Linköping 2025；IMF：负 Gamma 下对冲与价格同向、正 Gamma 反向）。

## 1. 目标

1. **配置层**：新增 `data/anchors/anchor_weight_table.json`（**不用 YAML**：仓库依赖只有 `httpx`，
   不新增依赖 —— 见 §4 D1），每个品类一个块，写「该品类内各锚的**秩**（1/2/3）」+ 动态校准开关；
2. **判定层**：新增 `services/anchor_table.py`（**判定层**，引擎可依赖、它不得反向 import engine）：
   - `rank_of(asset_class, layer) -> tuple[str, ...]`：按秩返回该层的锚 key（`#1` 在前）；
   - `primary_anchor(asset_class, layer) -> str`：秩 #1 的锚（引擎只读它，**不读品种名**）；
   - 缺品类 / 缺层 → `DataSourceError` 口径的显式错误（**不猜默认值**）；
3. **引擎层**：`layer_0` / `layer_3_5` / `layer_4` / `layer_5` 只读**统一字段名**与「本品类当前秩最高的锚」，
   代码里**不出现 `if asset_class ==`**（品类差异一律 `table.get(asset_class)` 查表）；
4. **动态校准（三条规则，全部用可观测观测量）**：
   - R1 叙事证伪触发 → 结构锚秩下调、战术锚秩上调（币圈基差 < 无风险利率：**已触发**）；
   - R2 动量读数进极端分位 → 动量/机械流秩上调、结构流秩下调（GRAM 动量分位 / GEX·杠杆 ETF 再平衡）；
   - R3 **跨品类秩不比较**，只做品类内相对调整；
5. **呈现**：`watchlist_report` 行 `notes` / `reasoning` 写出「本品类当前主锚 = …（秩 #1）」与「校准是否触发」。

## 2. 修改范围 (In-Scope)

- [ ] A 段：`data/anchors/anchor_weight_table.json` + `services/anchor_table.py` + `tests/test_services_anchor_table.py`
- [ ] B 段：`engine/layers/trend.py` / `fragility.py` / `capital`（L4 在 `engine/pipeline.py` 组装）/
      `services/odds.py` 只读「秩最高锚」；`engine/pipeline.py` 的 `reasoning` 增 `layer_*_anchor_primary`
- [ ] C 段：动态校准三条规则（`services/anchor_calibration.py`）+ 可观测阈值（基差年化、GRAM 动量分位、曲线形态）
- [ ] D 段（**2026-12-23 用户批准并入本卡**）：新增 CI 守卫 `scripts/anchor_table_guard.py`
      + `tests/test_anchor_table_guard.py`：① 表里禁品种名（只允许品类标识）② 秩必须是序数/有序列表、
      禁浮点权重 ③ 阈值必须是可观测观测量 ④ `engine/**` 无 `asset_class ==`
- [ ] 文档：本卡 + 证据 + README；样例 `docs/reports/card-9-44-anchor-table-sample.md`

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] **不新增依赖**（不引 PyYAML / ruamel；配置用 JSON）
- [ ] 不改 `services/evidence.py`（折扣表是 9-39/9-40 的裁决）
- [ ] 不改 `execution/risk_gate.py` 的闸门口径
- [ ] 不做「跨品类权重数值比较」（本卡只做**品类内秩**）
- [ ] 不改 9-31/9-33/9-34 的 AI 叙事与邮件版式
- [ ] 不引入任何**主观评分**（「叙事强度」这类不可从数据直接算的量一律不许进阈值）

## 4. 裁决 (Constraints)

- **D1｜配置用 JSON 不是 YAML**：仓库 `dependencies = ["httpx>=0.27"]`；读 `json` 用标准库。
  若坚持 YAML → 需先单独批准「加依赖」。
- **D2｜秩而非数值**：表里只允许**序数 1/2/3**（rank），**禁止浮点权重**（避免伪精确）；
  校验器必须拒绝 `0.8` 这类值。
- **D3｜表里禁止品种名**：只允许品类标识 `CRYPTO / US_STOCK / COMMODITY / METAL`；
  出现 `BTC / NVDA / RB / XAU` 等一律判不合规。
- **D4｜引擎零品种分支**：`engine/**` 不允许出现 `asset_class ==` 字符串比较；品类差异只走查表。
- **D5｜阈值必须可观测**：每条校准规则的阈值都得能写成「可从数据源直接算出的观测量」——
  「基差年化 < 无风险利率」「GRAM 动量分位 > 90%」「曲线形态 == CONTANGO」；
  **不允许**「叙事强度 > 0.7」这种主观量。
- **D6｜三处修正写进表与文案**（见 §0 表）：币圈 L0 结构性锚 = `cme_share`（0.539 已记载）**+**
  `basis_carry_retention`（标记 **已衰减**）；黄金 L0 方向锚 = `term_premium`，`cb_gold_buying` 放 L3.5；
  币圈 `basis_below_risk_free` 是**已触发**状态而不是待观察项。
- **D7｜回测诚实性门槛（2026-12-23 用户确认加上，同 9-40 D4）**：B/C 段动了引擎口径 ⇒ 必须重跑
  `uv run python scripts/run_backtest.py --data data/history/btc_1h.csv --zones-from-bars --json` 并写入 §7；
  若 **`trades` 归零**、或 **`profit_factor` 相对基线（`trades=689 / PF=1.01995 / 胜率 0.389 / MDD 5.93%`）
  变差 > 10%** ⇒ **默认回退该段**（保留配置与守卫，引擎不读新锚），并在卡里记原因。

## 5. 验收标准 (Acceptance Criteria)

- [x] `anchor_weight_table.json` 四个品类齐全、每层秩唯一且 ∈{1,2,3} <!-- check: uv run pytest tests/test_services_anchor_table.py -q --no-cov -k rank_values -->
- [x] 表里**没有品种名**、只有品类标识 <!-- check: uv run pytest tests/test_services_anchor_table.py -q --no-cov -k no_instrument_names -->
- [x] `engine/**` 无 `asset_class ==` 分支 <!-- check: uv run python -c "import pathlib,sys; bad=[p for p in pathlib.Path('src/structure_sentinel/engine').rglob('*.py') if 'asset_class ==' in p.read_text(encoding='utf-8')]; sys.exit(0 if not bad else 1)" -->
- [x] 三处修正：币圈含 `cme_share` 且 `basis_carry_retention` 标 `decayed`；黄金 L0= `term_premium`、`cb_gold_buying` 在 L3.5 <!-- check: uv run pytest tests/test_services_anchor_table.py -q --no-cov -k three_corrections -->
- [x] 校准规则阈值均为可观测观测量（无主观量） <!-- check: uv run pytest tests/test_services_anchor_calibration.py -q --no-cov -k observable_thresholds -->
- [x] 缺品类/缺层显式报错（不猜默认） <!-- check: uv run pytest tests/test_services_anchor_table.py -q --no-cov -k missing_class_raises -->
- [x] 依赖零改动 <!-- check: git diff --quiet -- pyproject.toml uv.lock -->
- [x] 引擎 / 证据折扣表 / 闸门零改动（B 段落地前此条保持） <!-- check: git diff --quiet -- src/structure_sentinel/services/evidence.py src/structure_sentinel/execution/risk_gate.py -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->

## 6. 回退方案

删 `data/anchors/anchor_weight_table.json` + `services/anchor_table.py` + `services/anchor_calibration.py` 与对应测试；
`engine/**` 回退到不做「主锚」读取（`reasoning` 去掉新键）；README 去 9-44 行。

## 7. 读数（2026-12-23 本机，A + B 段）

### 7.1 A 段（配置 + 查询层）

- `data/anchors/anchor_weight_table.json`：4 品类 × 4 层，每层**有序锚 key 列表**（秩 ≤3、无浮点权重）；
- 三处修正的机读断言（`tests/test_services_anchor_table.py::test_three_corrections_are_encoded`）：
  币圈 `L0 = [cme_share, basis_carry_retention, usd_rates_event_transmission]`、`flags.basis_carry_retention=decayed`、
  `flags.basis_below_risk_free=triggered`、`evidence_notes.cme_information_share=0.539`（离岸 0.46）；
  黄金 `L0[0]=term_premium_fiscal_credit`、`cb_gold_buying` 只在 `L3_5`、`gold_real_rate_r2_2022_plus=0.16`（1990–2021=0.85）。
- 查询层：`rank_of` / **`primary_anchor`** / `primary_anchor_or_unknown`（引擎用安全版）/ `flag_of` / `calibration_of`；
  未知品类·未知层 → `DataSourceError`（不猜默认）。

### 7.2 B 段（引擎读「秩 #1 主锚」，零品种分支）

- `engine/pipeline.py`：新增 `_anchor_primaries(asset_class)`（**查表**，无 `asset_class ==`），
  在 TRADE 的 `reasoning` 追加四键：`layer_0_anchor_primary` / `layer_3_5_anchor_primary` /
  `layer_4_anchor_primary` / `layer_5_anchor_primary`；
- 实测（`BTC_PARAMS` = CRYPTO）：`cme_share` / `etf_allocation` / `etf_flow` / `tactical_odds`；
  未登记品类 → 四层 `UNKNOWN`（不阻断、不编锚）；**早退 reasoning 不加这四键**（保持「只写已评估层」）。
- 单测：`tests/test_engine_pipeline.py` +3（主锚来自表 / 未知品类 `UNKNOWN` / 早退不带主锚）；
  `tests/test_anchor_table_guard.py` 5 例；`tests/test_services_anchor_table.py` 7 例。

### 7.3 D7 回测诚实性对照（`btc_1h --zones-from-bars`）

| 指标 | 基线（9-40） | 本卡 B 段后 | 判定 |
|---|---|---|---|
| `trades` | 689 | **689** | 一致 |
| `profit_factor` | 1.0199546729911075 | **1.0199546729911075** | 一致 |
| `win_rate` | 0.3889695210449927 | **0.3889695210449927** | 一致 |
| `max_drawdown` | 0.05925184663449655 | **0.05925184663449655** | 一致 |
| `final_equity` | 101.664404562494 | **101.664404562494** | 一致 |

⇒ **逐位相同、不触发回退**（本段只追加 `reasoning` 键，判定/仓位/成交未变）。

### 7.4 仍待（C 段 + 收尾）

`services/anchor_calibration.py` 三条规则（证伪触发 → 结构锚降秩/战术锚升秩；动量极端分位 → 动量升秩/结构流降秩；
跨品类不比较）+ `tests/test_services_anchor_calibration.py`（含 `observable_thresholds`）+ 受影响变异批次
（`batch26/33/35/37/39/40`）复跑 + 证据生成 + 卡转 ✅。

## 8. 修订记录

- 2026-12-23 立项（用户提供框架 + 三处外网核实修正）：共享十层字段名 + 品类内「秩」权重表 + 可观测动态校准；
  **纠正**：CME 份额 0.539（非垄断）、央行购金=支撑底（非方向锚）、币圈基差套利退出**已发生**（非待触发）。

- 2026-12-23 实现期更正：nchor_table 的报错类型改为 models.errors.SnapshotValidationError（原计划用 services.sources.DataSourceError，会撞 import-linter「回测不得依赖数据层」：backtest → engine → anchor_table → sources）。


### 7.5 C 段（品类内校准，2026-12-23）

- **`services/anchor_calibration.py`**：`evaluate(asset_class, observables) -> CalibrationResult`
  - **R1** 证伪触发（`falsification`）→ **L0** 末位（战术锚）提到最前；
  - **R2** 动量极端（`momentum_extreme`）→ **L4** 末位（动量锚）提到最前；
  - **R3** 跨品类不可比：API 只吃一个 `asset_class`；
  - 约定「每层末位 = 战术/动量锚」由 `test_l0_tactical_and_l4_momentum_are_last` 钉住；
  - 阈值全部取自表里的 `observable`（`lt/gt/eq/ge/le`）；**缺观测量 / 非数值 → 显式报错**（不猜「大概没触发」）。
- **单测** `tests/test_services_anchor_calibration.py` **8 例**：`promote_last` 轮转 / 末位约定 ×4 品类 /
  `observable_thresholds_drive_calibration`（不触发→秩不变；双触发→L0·L4 各提末位）/ 只动量只动 L4 /
  `eq` 走曲线形态（BACKWARDATION 不触发、CONTANGO 触发）/ 缺观测量报错 / 非数值报错 / 跨品类不可比。
- **门禁**：`ruff check` / `ruff format --check` / `mypy`（301 files）/ `lint-imports` **0**。
- **仍挂账（下一轮）**：受影响变异批次复跑（`batch26 / batch33 / batch35 / batch37 / batch39 / batch40`，
  因为 `engine/pipeline.py` 与 `services/anchor_table.py` 是新增依赖）—— 按 9-36 §7.4 的坑先删 `mutants/` 再跑。

### 7.6 受影响变异批次复跑（2026-12-24，先删 `mutants/` 再跑）

- **`batch26`（`engine/pipeline.py`，623 变异体）：survived = 16** —— 与 9-40 §7.3 **逐条相同**
  （`run_pipeline mut_10 / 92 / 95 / 180 / 230 / 241 / 249…256` + `_market_state 5 / 7`；全是 8-14 §7.3
  已记录的等价体）⇒ **B 段（`_anchor_primaries` + 4 个 `layer_*_anchor_primary` 键）零新增幸存、零真缺口**。
- **`batch33`（`pipeline.py` + `exit.py`）：survived = 16** —— dump 去重后与 `batch26` **同一 16 个**（无新增幸存者）
  ⇒ 与上一条同结论（`exit.py` 未被 9-44 动过）。
- **`batch35` / `batch37`（us_stock）：6 / 6** —— 与 9-36 §7.4 同一批（`_nth_sunday 13`、`_zone_of 30` 已判等价；
  另 4 个方法级幸存者名字带 mutmut 分隔符转义，解析不出 diff，**仍挂账**）。
- **`batch39`（`iv_history`）16 / `batch40`（`gex`）7**：可解析 diff 8 + 2 条，**全部落在 9-36 §7.4 已判定清单内**
  （`iv_history` 5 条平台相关等价 + 3 条 `utf-8/UTF-8`/`ensure_ascii=None` 等价；`gex` 2 条等价）⇒ **无新增真缺口**。
  计数大于可解析数（`batch39` 16 vs 8、`batch40` 7 vs 2）的差额来自**方法名被 mutmut 转义**（`x<sep>Class<sep>method`）
  导致 `get_diff_for_mutant` 解析失败，与 us_stock 那 4 个同一根因 → **统一挂账（不可解析，需重跑该批后用 `^def x` 反查真名）**。
- **汇总（6 批 = 67 次幸存计数）**：**可解析 28 条全部为既有等价体（零真缺口）** ⇒ **9-44 无回归**；
  `mut_rest5` `ALLDONE 20:02:40`，`post5.ps1` 已自动 `--restore` 并删除 `mutants/`。

## 8.5 修订记录（续）

- 2026-12-23 C 段落地：校准模块 + 8 例单测；`anchor_table.clean_layers()` 供校准/呈现共用四层顺序。
