# 卡 4-1 · 品种适配层骨架（P0）

- **状态**：✅ 已完成（2026-10-12）
- **前置**：无（卡 1 已完成，核心判定层变异已清零）
- **解锁**：4-1b、4-2、4-5、4-6
- **方案依据**：`docs/architecture.md` §1 §5 §6 §7.4 §10
- **原则**：本卡**不改变任何现有输出**，只新增契约与端口，并把 BTC 供数接到端口上。

## 0. 基线
- `uv run pytest` → 196 passed / 96.05%
- 变异基线 377（本卡不要求全量清零，只要求新增模块清零）
- 品种信息现硬编码于 `services/sources/coinglass.py::CoinGlassConfig(symbol="BTCUSDT", exchange="Binance")`

## 1. 目标
落地「契约 + 适配端口 + BTC 适配器 + 参数注册表」骨架，并建立两条**可执行铁律**：
1) `effective_leverage_cap()` 作为杠杆双来源的唯一裁决点（取 min）；
2) `quality_gate()` 作为数据质量闸门（staleness + completeness）。
完成后：加品种只需新增 adapter 文件 + 注册表一行，引擎/服务层零改动。

## 2. 修改范围（In-Scope）
- [ ] 新增 `src/structure_sentinel/models/contracts.py`
      `AssetClass / TrendState / Direction / PolicyStance / ComplianceStatus`（Literal）
      `SessionState / EventWindow / MacroState / MarketState / TradingConstraints / DataQuality / InstrumentParams`
      `EngineInput`（`market: MarketSnapshot` + `macro/state/constraints/quality`，**不改 MarketSnapshot 形状**）
      全部 `@dataclass(frozen=True, slots=True)`；提供 `DEFAULT_CONSTRAINTS` / `DEFAULT_QUALITY`
- [ ] 新增 `src/structure_sentinel/services/adapters/__init__.py`
      `InstrumentAdapter`(Protocol)：`params` / `fetch_engine_input()` / `session_state(now)` / `event_windows()` / `anchor_symbols()`
      `INSTRUMENTS: dict[str, InstrumentParams]`（本卡仅 `"btc"`）
      `get_params(instrument: str) -> InstrumentParams`（未知品种 → `SnapshotValidationError("instrument", ...)`）
      `effective_leverage_cap(params, constraints) -> float`（`min` 唯一实现）
      `quality_gate(quality, *, max_staleness_s, min_completeness) -> bool`
- [ ] 新增 `src/structure_sentinel/services/adapters/btc.py`
      `BtcAdapter`：组合现有 `CoinGlassSource`；填 `EngineInput`
      `BTC_CONSTRAINTS`：7×24、T+0、无涨跌停/保证金、`leverage_cap=3.0`、`tick_size=0.01`、`min_order_size=0.001`、`compliance=FREE`
      `BTC_PARAMS`：`max_leverage=3.0`、`max_risk_per_trade_pct=0.02`、`max_position_pct=0.10`、`stop_distance_pct=0.02`、`time_stop_days=5`、`anchor_symbols=("DXY","NDX","US10Y")`、`blackout_events=("FOMC","CPI","NFP")`
- [ ] 修改 `src/structure_sentinel/services/pipeline.py`
      `collect_snapshot(..., instrument: str = "btc")`：经 `adapter` 取数；`"btc"` 路径与现状**完全等价**
- [ ] 新增 `tests/test_adapters.py`（注册表 / 未知品种 / min 杠杆 / 质量闸门 / BTC 约束值）
- [ ] 新增 `tests/test_architecture.py`：`test_engine_layer_has_no_instrument_names`（本卡先扫描 `services/` 顶层模块，`engine/` 出现后自动纳入）
- [ ] 扩充 `tests/test_pipeline.py`（instrument 等价性 + 未知品种报错）

## 3. 非任务范围（Out-of-Scope）
- [ ] 不改 `MarketSnapshot` 形状；不改 `snapshot_io` / `panel` / `odds` / `fuel_structure` / `funding_flow` / `scenarios`
- [ ] 不实现 L6/L7/L8，不在面板出现任何仓位/止损/买卖字段（`TradePlan` 留卡 4-2）
- [ ] 不建 `execution/`（RiskGate/Paper/Live 留卡 4-3），不定义 `OrderInstruction`
- [ ] 不引入 YAML/TOML/Pydantic/pandas；不改 `pyproject.toml`、`uv.lock`、import-linter 契约
- [ ] 不做参数 JSON 外置（留 4-1b）；不接 FRED/GEX/CFTC/东财
- [ ] 不改 `data/sample_snapshot.json` 与 `tests/fixtures/**`

## 4. 实现约束
- 类型：`list / dict / X | None`；内部模型 `frozen=True, slots=True`；端口用 `Protocol`
- adapter 只翻译：不 import `engine/`，不含 `if symbol == ...`
- 唯一真相：杠杆只经 `effective_leverage_cap`；`symbol` 由 adapter 提供
- 禁止静默回退：未知品种必须报错，不得默认回 BTC
- 时钟必须可注入：`staleness` 用注入 clock 计算，禁止读系统时间
- 测试：`parametrize` + `conftest` fixture；禁止 mock 被测逻辑

## 5. 验收标准（可机器验证）
- [ ] `uv run pytest` 全绿（196 → 约 215），覆盖率 ≥ 96%
- [ ] `uv run ruff check .` / `uv run ruff format --check .` / `uv run mypy .` 全绿
- [ ] `uv run lint-imports` 通过
- [ ] 等价性：`collect_snapshot(p) == collect_snapshot(p, instrument="btc")`
- [ ] 未知品种：`instrument="nvda"` 抛 `SnapshotValidationError` 且 `field == "instrument"`
- [ ] `effective_leverage_cap(params(3.0), constraints(2.0)) == 2.0`
- [ ] `quality_gate(completeness=0.79, min_completeness=0.80) is False`
- [ ] 架构测试通过：`services/` 顶层模块零品种名
- [ ] `git diff --stat` 仅含上述 7 个文件
- [ ] 定向变异：`models/contracts.py`、`services/adapters/**`、`pipeline.py` 新增变异体 survived = 0

## 6. 回退方案
本卡为纯新增 + 一处参数化接线，回退 = `git revert` 单提交，不影响现有 CLI/面板行为。

## 7. 修订记录（实现期偏差，已同步到 `architecture.md`）

| # | 偏差 | 原因 | 影响 |
|---|---|---|---|
| 1 | 新增 `services/adapters/wiring.py`（原卡未列） | `pipeline._fetch_live` 与 `BtcAdapter` 都要装配同一个数据源；分开写就是两份接线（本项目反复踩过的"双份真相"）。`build_source` / `compute_staleness` 收敛到一处 | 文件数 7 → 8；`pipeline._fetch_live` 改为 1 行委托，签名与默认值不变（卡 1 的 3 条断言零修改） |
| 2 | `InstrumentParams` 增加 `exchange: str` | 卡片要求「`symbol`/`exchange` 由参数驱动」，而原契约缺 `exchange` 字段 | 4-1b 的 `btc.json` 需同步该字段 |
| 3 | 注册表用「参数 + 工厂」成对登记（`_REGISTRY`），对外暴露 `available_instruments()`，保留 `INSTRUMENTS` 只读视图 | 两套独立 dict 会漂移（参数有、工厂无 / 反之） | 现为单一来源，无法出现"注册了品种却没有适配器"的中间态 |
| 4 | `collect_snapshot` 增加 `# noqa: PLR0913`（带理由注释） | 参数 6 个（路径/模式/3 个注入依赖/品种）触发 ruff PLR0913；拆 `SourceOptions` 会改动卡 1 已验收的调用面 | 未改 `pyproject.toml` 规则 |
| 5 | 架构测试扫描 `services/*.py`（顶层）+ `engine/**`，白名单 `services/adapters`、`services/sources` | `engine/` 尚未建立（卡 4-2 才出现），需要提前把铁律挂上 | 测试在 engine 出现后自动纳入；`_scanned_files` 有自检用例防止空扫描 |

**验收数据（回填）**：`uv run pytest` → **230 passed / 覆盖率 96.76%**（基线 196 / 96.05%）；
`ruff check` 0 error；`ruff format --check` 62 文件已格式化；`mypy` 42 文件 0 issue；`lint-imports` 1 契约 KEPT。
清缓存全量变异：**1799 变异体 / killed 1430 / survived 368**（本卡 4 个新模块 + `pipeline.py` **survived = 0**；全仓 377 → 368）。

| # | 偏差 | 原因 | 影响 |
|---|---|---|---|
| 6 | 架构测试改为锚定**真实仓库根**（`_repo_root()` 向上找 `pyproject.toml`，跳过 `mutants/`） | mutmut 沙箱会把所有变异体写进同一份源码（如有 `"btc"` 的大写变异 `"BTC"`），按 `__file__` 相对路径扫描会在沙箱内**恒失败**、导致变异统计无法收集（首次跑即 `failed to collect stats`） | 断言强度不变、无 `skip`；沙箱内外都在检查真实源码 |
| 7 | `compute_staleness` 用 `math.inf` 取代 `float("inf")` | `float("INF")` 是语言层面等价写法（大小写不敏感），属不可杀的等价变异体；换实现从根上消除 | 变异数 -1，wiring 全部可测 |

