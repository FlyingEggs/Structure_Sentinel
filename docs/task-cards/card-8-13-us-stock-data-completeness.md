# 卡 8-13 · UsStockAdapter 数据补齐（fragility + macro + events）

- **状态**：✅ 已完成（2026-12-18）｜`fragility`（bars→BBW 分位 `bars:bbw`）+ `macro`（FRED 三序列，缺 key/失败降级 `None`）+ `events`（注入优先 → FRED 日历 → OPEX 兜底）；`batch37` 597 变异体 survived=5（逐条等价已记录）；全量 2549 passed / 分支覆盖 99.61%
- **前置**：8-11（bars 已接入）、7-1/7-4（FRED 日历 / fragility 分位组件已存在）
- **预估**：0.5–1d

## 0. 问题

- 8-11 后 `UsStockAdapter` 已有 100 根 bars，但 `fragility=None` → **L3.6 恒 `SKIPPED`**；
- `macro=None` → L0（DXY/US10Y/实际利率）恒降级为「未提供」；
- `events` 只能由构造参数注入（默认空）→ live 下 L10 无任何事件窗口（OPEX/CPI/NFP/FOMC）；
- 现成组件（7-1/7-4 已交付）：`services.fragility_metrics.compression_percentile(bars)`；
  `FredClient`（btc `_macro` 同口径：`DTWEXBGS` / `DGS10` / `DFII10`，limit 2/1/1）；
  `services.sources.calendar`（`FredCalendar`：CPI=10 / NFP=50 / FOMC=101 + `opex_windows` 纯算法）。

## 1. 目标

`fetch_engine_input()` 填 `fragility`（bars→`bars:bbw` compression 分位）、`macro`（FRED 三序列，
缺 key/失败降级 `None`）、`events`（注入优先；否则 FRED 日历 + OPEX，缺 key/失败保留 OPEX 并 warning），全部不阻断主流程。

## 2. 修改范围 (In-Scope)

- [ ] `services/adapters/us_stock.py`：
  - 常量 `FRED_API_KEY_ENV` / `DXY_SERIES` / `US10Y_SERIES` / `REAL_YIELD_SERIES` / `PERCENT` / `FRAGILITY_SOURCE_BARS`
    （与 btc 同值，本地声明，见 D5）；
  - 模块函数 `_fred_key()`（只读环境变量）、`_fred_client(transport)`（测试打桩点）、`_series(client, id, limit)`、
    `_change_pct(values)`；
  - 方法 `_macro(transport)`、`_fragility(bars)`、`_calendar_windows()`；`event_windows()` 改为「注入非空优先，否则日历」；
  - `fetch_engine_input()`：填 `bars/macro/events/fragility`（`bars` 只算一次，`_fragility(bars)` 复用）
- [ ] `tests/conftest.py`：`offline_market_data` 追加 `us_stock._fred_client` / `us_stock._fred_key` 离线桩（与 btc 同款）
- [ ] `tests/test_adapters_us_stock.py`：
  - fragility：100 根等差收盘 → 非 None、`data_source="bars:bbw"`、compression 0.0、crowding/deviation None、decay NONE；
    `bars=()` → `None`；
  - macro：三序列 + `dxy_change_pct`、limits 2/1/1 + `sort_order="desc"`；部分序列；单序列抛错隔离；全空 → None；
    缺 key → None + 精确 warning（且不构造客户端）；复用注入 transport；
  - events：注入非空 → 不读 FRED key；无 key → OPEX 单窗精确 `2025-12-19T20:00Z→21:00Z` + 精确 warning；
    有 key + 假 release → CPI/FOMC/OPEX 升序（整对象相等）；日历抛错 → OPEX only + 精确 warning
- [ ] `scripts/mutmut_scope.py`：新增 `batch37`（`services/adapters/us_stock.py` + `tests/test_adapters_us_stock.py`）
- [ ] `docs/task-cards/README.md` 8-13 行；卡片 + 证据（`card_check --write-evidence`）

## 3. 非任务范围 (Out-of-Scope)

- [ ] 不改 `engine/**`、`models/**`、`services/thresholds.py`、`services/sources/**`、`services/adapters/btc.py`、其他 adapter、
  `app/**`、`api/**`、`scripts/scan_us_market.py`、`pyproject.toml`、`uv.lock`
- [ ] 不改 8-11 的 `_bars` / ETF 降级 / GEX 逻辑；不接 ETF 真源；不引入依赖
- [ ] **不把 `macro`/`fragility` 接入任何新判定**（纯数据填充；引擎消费规则不动，L4 接线是下一卡 8-14）
- [ ] 不填 `spiral_trigger`（默认 None）；不伪造 crowding/deviation/decay

## 4. 裁决 (Constraints)

- **D1**：fragility 只填 `compression_percentile`（`bars:bbw`）；`crowding/deviation/decay` 无源 → `None/"NONE"`；`spiral_trigger` 不填
- **D2**：macro 与 btc 同口径：`DTWEXBGS`(limit 2)/`DGS10`(1)/`DFII10`(1)，`dxy_change_pct` 两点变化率，不足两点或基期 0 → None
- **D3**：缺 `FRED_API_KEY` → `macro=None` + warning（不触网）；有 key 但单序列失败只让该字段 None，全失败 → None
- **D4**：events：注入非空时**完全以注入为准**（不叠加日历、不读 key）；否则尝试 FRED 日历；
  **缺 key 或日历失败 → 仅 OPEX（纯算法）** + warning；`event_windows()` 与 `fetch_engine_input().events` 同源
- **D5**：复用现有组件但**不抽公共模块**（抽取会改 btc 与其打桩测试，超出本卡）；常量与 btc 同值本地声明
- **D6**：`data_gaps` 自然变化：有 bars 时 `fragility` 不再缺、`events` 至少有 OPEX；`macro` 仍可能缺（无 FRED key）## 5. 验收标准 (Acceptance Criteria)

- [x] 适配器 fragility/macro/events 用例通过 <!-- check: uv run pytest tests/test_adapters_us_stock.py -q --no-cov -->
- [x] 既有 GEX/bars/ETF 与决策/流水线断言不回退 <!-- check: uv run pytest tests/test_adapters_us_stock.py tests/test_decision.py tests/test_engine_pipeline.py -q --no-cov -->
- [x] 引擎/模型/阈值/来源/依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/thresholds.py src/structure_sentinel/services/sources/ pyproject.toml uv.lock -->
- [x] 注册表只增不减（≥18；9-36/9-50 扩池后 91） <!-- check: uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())>=18, a()" -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异 `batch37`：survived = 0 或逐条记录等价/补测

## 6. 回退方案

回退 `services/adapters/us_stock.py`、`tests/conftest.py`、`tests/test_adapters_us_stock.py`、`scripts/mutmut_scope.py`、
`docs/task-cards/README.md`，删除本卡与证据；回退后非注入 `fragility/macro=None`、`events=()`，其它行为不变。

## 7. 修订记录与验收数据（实现期）

### 7.1 改动清单

- `services/adapters/us_stock.py`：
  - 常量 `FRED_API_KEY_ENV` / `DXY_SERIES` / `US10Y_SERIES` / `REAL_YIELD_SERIES` / `PERCENT` / `FRAGILITY_SOURCE_BARS`；
  - 模块函数 `_fred_key()`、`_fred_client(transport)`（测试打桩点）、`_series(client, id, limit)`（失败只 warning 不阻断）、
    `_change_pct(values)`（不足两点或基期 0 → None）；
  - 方法 `_macro(transport)`（缺 key → warning + None；三序列全空 → None；单序列失败只让该字段 None）、
    `_fragility(bars)`（`compression_percentile` 为 None → None，否则 `bars:bbw`）、
    `_calendar_windows()`（缺 key / 日历抛错 → 仅 `opex_windows(now-1d, now+30d)` + warning）；
  - `event_windows()`：注入非空时完全以注入为准（不读 key）；否则走 `_calendar_windows()`；
  - `fetch_engine_input()`：`bars` 只算一次并复用给 `_fragility(bars)`，同时填 `macro`/`events`。
- `tests/conftest.py`：`offline_market_data` 追加 `us_stock._fred_key` / `us_stock._fred_client` 离线桩（与 btc 同款）。
- `tests/test_adapters_us_stock.py`：fragility 2 例、macro 7 例、events 4 例；另补 8 例变异回填
  （`_change_pct` 4 例、macro 3 例、OPEX 起算 1 例）。
- `scripts/mutmut_scope.py`：新增 `batch37`（`us_stock.py` + `tests/test_adapters_us_stock.py`）。
- 文档：`docs/task-cards/README.md` 8-13 行；`docs/architecture.md` L3.6 一行追加「美股由 100 根日线填
  `compression_percentile`（`bars:bbw`，卡 8-13）」。

### 7.2 裁决执行

- **D1**：`fragility` 只有 `compression_percentile`（`data_source="bars:bbw"`）；`crowding/deviation` 保持 `None`、
  `decay="NONE"`、`spiral_trigger` 不填 ⇒ L3.6 不再缺输入，但「重影/偏离/衰减」仍如实标为无源；
- **D2**：`_macro` 与 btc 同口径（`DTWEXBGS` limit 2 / `DGS10` 1 / `DFII10` 1、`sort_order="desc"`），
  测试逐条断言 `series_calls`、`dxy_change_pct`、单点/零基期行为；
- **D3**：缺 key 时**不构造** FRED 客户端（测试用抛错的工厂锁死）；单序列失败只 warning；
- **D4**：`event_windows()` 与 `fetch_engine_input().events` 同源；注入优先且不读 key（测试用抛错的 `_fred_key` 锁死）；
  无 key/日历失败 → OPEX 单窗（`2025-12-19T20:00Z→21:00Z`），起算点从「今天 - 1 天」（`BACKFILL_DAYS`）——
  有专测把时钟拨到 2025-12-20 断言「昨天的 OPEX 仍在窗口里」；
- **D5**：常量在 `us_stock.py` 本地声明（与 btc 同值、注释指明），**没有**抽公共模块 ⇒ btc 与其打桩测试零改动。

### 7.3 变异 `batch37`（`us_stock.py`，597 变异体）

- 首轮：**survived = 15** → 补 8 个用例后重跑：**survived = 5，均为等价**。

| 等价变异体 | 理由 |
|---|---|
| `UsStockAdapter.fetch_engine_input__mutmut_52` | 删 `staleness_seconds=0.0`：`DataQuality.staleness_seconds` 默认值就是 `0.0` ⇒ 构造结果逐字段相等 |
| `UsStockAdapter.fetch_engine_input__mutmut_53` | 删 `completeness=COMPLETE`：`COMPLETE = 1.0` 且 `DataQuality.completeness` 默认 `1.0` ⇒ 相等 |
| `UsStockAdapter._fetch_daily_bars__mutmut_37` | `cast(None, transport)`：`typing.cast` 运行时是恒等（只影响静态类型），`SinaUsClient` 收到的仍是同一个 transport |
| `x__zone_of__mutmut_30` | 删 `consumed_ratio=RATIO_MIN`：`LiquidationZone.consumed_ratio` 默认值就是 `RATIO_MIN`（0.0）⇒ 相等 |
| `x__nth_sunday__mutmut_13` | `% 7` → `% 8`：`6 - first.weekday() ∈ [0, 6]`，对 0..6 的整数 `% 7` 与 `% 8` 恒等 ⇒ 不可观测 |

- 被新用例杀掉的 10 个：`_change_pct` 的 4 个（`and` 短路、`values[1]`、`values[0]==1.0`、`values[+1]`）、
  `_series` warning 文案 3 个（`None` 代 `series_id`、`None` 代 `exc`、`XX` 包裹）、
  `_macro` 2 个（DXY 空序列时 `dxy[-1]`、`dxy[1]`）、`_calendar_windows` 1 个（起点 `+BACKFILL_DAYS`）。

### 7.4 验证数据

- `tests/test_adapters_us_stock.py`：**101 passed**；
- 全量 `uv run pytest -q`：**2549 passed / 分支覆盖 99.61%**；`ruff check`（All checks passed）/ `ruff format --check`
  （316 files）/ `mypy`（196 source files）/ `lint-imports`（11 kept, 0 broken）全绿；
- 引擎/模型/阈值/来源/契约/依赖零改动（`git diff --quiet -- engine/ models/ thresholds.py sources/ pyproject.toml uv.lock` 通过）。


