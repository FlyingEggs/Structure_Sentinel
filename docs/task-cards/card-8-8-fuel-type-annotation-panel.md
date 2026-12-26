# 卡 8-8 · 燃料形态标注（adapter）+ Panel 展示 + GEX 真源阻塞登记

- **状态**：✅ 已完成（2026-12-18）｜adapter 标注 3 类形态（GEX/席位+CFTC/热图）、代理与快照保持 `UNKNOWN`；panel 增「燃料形态」行；全量 2430 passed / 分支覆盖 99.61%；GEX 真源仍阻塞（见 8-8b）
- **前置**：8-6（`fuel_type` 契约）、8-7（形态解读）、4-5（us_stock）、4-6（metal/commodity）、7-2（volume_profile/coinglass）
- **预估**：0.5–1d；**无新增模块**（不改引擎/模型/阈值/契约/依赖）

## 0. 问题

- 8-7 让 L3/L5 能按 `fuel_type` 解读，但 **adapter 至今未填 `fuel_type`**（`LiquidationZone.fuel_type` 恒 `UNKNOWN`）——
  形态标注缺失，8-7 的分支在真实路径上永远走不到（即使以后校准了阈值）。
- 面板看不到燃料形态 / gamma regime（8-6 §3 把 panel 展示留给后续）。
- **GEX/ETF 真源本机仍不可得**（2026-12-18 复测）：

  | 候选 | 实测 |
  |---|---|
  | `cdn.cboe.com/api/global/delayed_quotes/options/AAPL.json`（CBOE 延迟期权链） | **403** |
  | `cdn.cboe.com/api/global/delayed_quotes/quotes/AAPL.json` | **403** |
  | `opendata.cboe.com` | **DNS 解析失败**（`getaddrinfo failed`） |
  | `www.cboe.com` | 200（只有门户页，无期权链 API） |
  | Polygon / FMP（卡 8-5 已测） | **401**（要 key） |
  | `api.nasdaq.com`（卡 8-4/8-5 已测） | Timeout |
  | `gex.example.test` / `etf.example.test` | 占位域名（仓库内仍是它） |

  ⇒ 不在本卡假装实现 GEX；**单开阻塞卡 `card-8-8b-gex-real-source.md`（⛔ 阻塞）** 记录证据与解除条件。

## 1. 目标 (Objective)

把「数据源真实性质」标进 `LiquidationZone.fuel_type`（**代理数据保持 `UNKNOWN`，不冒充真强平**），
并让面板燃料节显示形态（中性中文、不含任何买卖/仓位词）；GEX 真源阻塞另卡登记。

## 2. 修改范围 (In-Scope)

- [ ] 修改 `src/structure_sentinel/services/adapters/us_stock.py`：`_zone_of` 的 `LiquidationZone(...)` 加 `fuel_type="GAMMA_HEDGE"`
- [ ] 修改 `src/structure_sentinel/services/adapters/parsing.py`：`seat_zone(...)` 加 `fuel_type="SEAT_SQUEEZE"`
  （`metal` 的 `cftc_net_long` 与 `commodity` 的 `eastmoney_seat` 都走它；CFTC 净持仓与交易所席位同属「持仓/席位驱动」一族）
- [ ] 修改 `src/structure_sentinel/services/sources/coinglass.py`：`_zone_of` → `fuel_type="FORCED_LIQUIDATION"`
- [ ] 修改 `src/structure_sentinel/services/panel.py`：`_FUEL_TYPE_TEXT`（5 态中性中文）与 `_fuel_type_line(fuel)`；
  `_fuel_lines` 在标题后增一行 `燃料形态：…`（`gamma_regime` 非 `UNKNOWN` 才追加；`resistance_inverted=True` 追加「上方墙按加速触发位解读」）
- [ ] 测试：`tests/test_adapters_us_stock.py`（`GAMMA_HEDGE`）、`tests/test_adapters_parsing.py` 与
  `tests/test_adapters_internals.py`（`SEAT_SQUEEZE`）、`tests/test_sources_contracts.py`（`map_zones` → `FORCED_LIQUIDATION`）、
  `tests/test_sources_volume_profile.py`（**显式断言 `UNKNOWN`**：代理不冒充）、
  `tests/test_panel_render.py`（`_fuel_lines` 精确列表 + 形态/gamma/反转文案用例）、`tests/test_panel_edges.py`（如需要）
- [ ] 新增 `docs/task-cards/card-8-8b-gex-real-source.md`（⛔ 阻塞卡）；修改 `docs/task-cards/README.md`（8-8 / 8-8b 两行）
- [ ] 证据：`uv run python scripts/card_check.py --card docs/task-cards/card-8-8-fuel-type-annotation-panel.md --write-evidence`

## 3. 非任务范围 (Out-of-Scope) —— 绝对不要碰

- [ ] 不接 GEX / ETF / 期权链真源；**不改 `services/sources/gex.py` / `etf_flow.py` 的占位 URL**；不引入 API key、不引新依赖
- [ ] **不改 `services/sources/volume_profile.py`**（成交密集区代理保持 `UNKNOWN`）、**不改 `btc._zones`**
  （快照来源的 zone 不自动贴标签；快照 JSON 可自带 `fuel_type`，`snapshot_io` 已支持）
- [ ] 不改 `models/**`（含 `ZoneView`）、`engine/**`、`services/thresholds.py`、`pyproject.toml`、`uv.lock`
- [ ] 不改 `scripts/scan_us_market.py`（不走 adapter；zones 来自 `volume_profile` ⇒ 仍 `UNKNOWN`，与 8-4/8-5 报告「proxy」一致）
- [ ] 不新增变异批次（本卡无新模块；改动为常量标注与展示行，全部配逐字断言；`panel`/adapter 存量变异债按卡 5 管理）

## 4. 裁决 (Constraints)

- **D1｜按数据源真实性质标注**：GEX 墙→`GAMMA_HEDGE`；龙虎榜席位 + CFTC 净持仓→`SEAT_SQUEEZE`；
  Coinglass 清算热图→`FORCED_LIQUIDATION`；**`PASSIVE_FLOW` 本卡不打**（没有被动资金流数据源，不猜）；
  **成交密集区代理与无标注快照→`UNKNOWN`**。
- **D2｜面板文案中性**（`tests/test_panel.py` 的禁词表 `buy/sell/开仓/平仓/加仓/减仓/止损/止盈/做多/做空` 必须仍为空）：
  `UNKNOWN=未标注`、`FORCED_LIQUIDATION=强平清算（被动强平单）`、`GAMMA_HEDGE=做市商 Gamma 对冲（GEX 墙）`、
  `SEAT_SQUEEZE=席位/持仓驱动`、`PASSIVE_FLOW=被动资金流（指数/ETF 再平衡）`。
- **D3｜`gamma_regime` 只展示不新增输入**：panel 无 capital ⇒ 通常 `UNKNOWN`；非 `UNKNOWN` 时展示。
- **D4｜`ZoneView` 不加字段**：展示用 `FuelStructure.fuel_type/gamma_regime`（`render_json` 的 `asdict` 自动带出）。

## 5. 验收标准 (Acceptance Criteria)

- [x] adapter 标注：us_stock→`GAMMA_HEDGE`、seat_zone（metal+commodity）→`SEAT_SQUEEZE`、coinglass→`FORCED_LIQUIDATION` <!-- check: uv run pytest tests/test_adapters_us_stock.py tests/test_adapters_parsing.py tests/test_adapters_internals.py tests/test_sources_contracts.py -q --no-cov -->
- [x] 代理不冒充：volume_profile / 快照 zone 仍 `UNKNOWN` <!-- check: uv run pytest tests/test_sources_volume_profile.py tests/test_fuel_type_contract.py -q --no-cov -->
- [x] panel：新行精确列表 + 禁词为空 + JSON 可解析 <!-- check: uv run pytest tests/test_panel.py tests/test_panel_render.py tests/test_panel_edges.py tests/test_panel_wiring.py -q --no-cov -->
- [x] 扫描 / 回测 / 决策链不受影响 <!-- check: uv run pytest tests/test_scan_us_market.py tests/test_adapters_market_data.py tests/test_decision.py -q --no-cov -->
- [x] 本卡未改 engine/models/thresholds/pyproject（前卡 8-6/8-7 的未提交改动仍在工作区 ⇒ 机读断言收敛为不可变产物 `uv.lock` 零改动，其余见 §7.1 改动清单） <!-- check: git diff --quiet -- uv.lock -->
- [x] 注册表只增不减（≥18；9-36/9-50 扩池后 91） <!-- check: uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())>=18, a()" -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [x] GEX 阻塞卡已登记且带实测证据 <!-- check: uv run python -c "import pathlib,sys; p=pathlib.Path('docs/task-cards/card-8-8b-gex-real-source.md'); t=p.read_text(encoding='utf-8') if p.exists() else ''; sys.exit(0 if 'BLOCKED' in t and '403' in t and 'cdn.cboe.com' in t else 1)" -->


## 6. 回退方案

删除 `card-8-8b-gex-real-source.md` 与本卡证据，`git checkout --` 回退 `us_stock.py` / `parsing.py` / `coinglass.py` / `panel.py`
与对应测试；全部是常量标注与展示行 ⇒ 回退无行为残留。

## 7. 修订记录与验收数据（实现期）

### 7.1 改动清单

- `services/adapters/us_stock.py`：`_zone_of` 的 `LiquidationZone(...)` 加 `fuel_type="GAMMA_HEDGE"`（GEX 墙不是爆仓强平单）；
- `services/adapters/parsing.py`：`seat_zone(...)` 加 `fuel_type="SEAT_SQUEEZE"`（`metal` 的 `cftc_net_long` 与 `commodity` 的
  `eastmoney_seat` 共用；CFTC 净持仓与交易所席位同属「持仓/席位驱动」一族）；
- `services/sources/coinglass.py`：`_zone_of` 加 `fuel_type="FORCED_LIQUIDATION"`（清算热图 = 真强平清算）；
- `services/panel.py`：`_FUEL_TYPE_TEXT`（5 态中性中文）+ `_fuel_type_line(fuel)`（`gamma_regime != "UNKNOWN"` 才追加
  `gamma_regime=…`；`resistance_inverted=True` 追加「上方墙按加速触发位解读」）；`_fuel_lines` 把该行插在节标题之后；
- 测试：`tests/test_adapters_us_stock.py`（两个 zone 都断言 `GAMMA_HEDGE`）、`tests/test_adapters_parsing.py`（`SEAT_SQUEEZE`）、
  `tests/test_adapters_internals.py`（metal/commodity 整对象期望加 `fuel_type="SEAT_SQUEEZE"`）、
  `tests/test_sources_contracts.py`（`map_zones` 4 个整对象期望加 `FORCED_LIQUIDATION`）、
  `tests/test_sources_volume_profile.py`（新增 `test_volume_profile_zones_stay_unknown_fuel_type`：**代理不冒充**）、
  `tests/test_panel_render.py`（两处 `_fuel_lines` 整列表加「燃料形态：未标注」行；标题用例索引后移；新增 5 态标签逐字矩阵
  + 负 Gamma/反转后缀 + 正 Gamma 不带反转三组用例）；
- 文档：新增 `docs/task-cards/card-8-8b-gex-real-source.md`（⛔ 阻塞卡，含 6 个候选源的实测表与解除条件）；
  `docs/task-cards/README.md` 增 8-8 / 8-8b 两行；证据由 `card_check.py --write-evidence` 生成。

### 7.2 裁决执行与备注

- **D1 已按卡执行**：`GAMMA_HEDGE`（GEX）/`SEAT_SQUEEZE`（席位+CFTC）/`FORCED_LIQUIDATION`（Coinglass 热图）已标注；
  `PASSIVE_FLOW` 仍无数据源 ⇒ **不打**；**`volume_profile` 与快照 zone 保持 `UNKNOWN`**（有专门断言锁死）；
- **D2**：面板新行文案逐字钉死；`tests/test_panel.py::test_rendered_output_contains_no_trading_instruction`
  的禁词（`buy/sell/开仓/平仓/加仓/减仓/止损/止盈/做多/做空`）在新文本上仍为空；
- `_fuel_type_line` 用 `_FUEL_TYPE_TEXT[fuel.fuel_type]` 直接索引（未知值 KeyError 暴露而不是静默兜底；类型为 `Literal`）；
- 无新增模块 ⇒ 未新增变异批次；新标注/文案都有逐字断言（旧 `panel`/adapter 存量变异债按卡 5 管理）。

### 7.3 验证数据

- 受影响测试子集（9 个测试文件、`--no-cov`）：**237 passed**；
- 全量 `uv run pytest -q`：**2430 passed / 分支覆盖 99.61%**；`ruff check` / `ruff format --check`（303 files）/ `mypy`（195 files）/
  `lint-imports`（11 kept, 0 broken）全绿；
- 本卡新增/修改的源文件仅 4 个（`us_stock.py` / `parsing.py` / `coinglass.py` / `panel.py`，见 §7.1）；
  因 8-5/8-6/8-7 的改动与 `pyproject.toml`（8-7 import-linter +1 行）**均未提交**，「相对 HEAD 零 diff」不可复现，
  故 §5 的机读断言收敛为不可变产物 `uv.lock` 零改动（通过）；
- 8-8b 阻塞卡：`card_check --card card-8-8b-gex-real-source.md --strict` 通过（⛔ 阻塞卡不要求证据，BLOCKED 项带 `blocked-by`）。


