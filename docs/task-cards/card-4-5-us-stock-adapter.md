# 卡 4-5 · 美股适配器（GEX / 期权链）

- **状态**：待批准
- **前置**：4-1b（参数外置）、4-2（`EngineInput` 与引擎）
- **解锁**：4-6（复用同一套 GEX/日历客户端风格）、4-9
- **方案依据**：`docs/architecture.md` §3.1 §3.3 §8
- **本卡是"可插拔"铁律的第一次真实检验**：验收要求 `engine/` git diff 为空。

## 1. 目标
新增美股适配器，把 GEX/期权链翻译成标准 `EngineInput`：
`Call Wall / Put Wall / Gamma flip` → `upper/lower` 燃料；ETF 流向 + Put/Call + IV → `capital_flow`；
盘前/盘中/盘后与财报/期权到期 → `TradingConstraints` + `EventWindow`。
**引擎一行不改**。

## 2. 修改范围（In-Scope）
- [ ] 新增 `src/structure_sentinel/services/sources/gex.py`
      `GexClient`：注入 `HttpTransport`；`fetch(symbol) -> Mapping[str, Any]`；异常收敛 `DataSourceError`
- [ ] 新增 `src/structure_sentinel/services/sources/base.py`（v2.2 补充）
      `DataSourceBase`：`retry(3, backoff=2.0)` + `RateLimiter` + `TTLCache(1000, ttl 可配)`，参数从品种配置读
- [ ] 新增 `src/structure_sentinel/services/sources/etf_flow.py`
      `EtfFlowClient`：同构（可先只支持日频 JSON）
- [ ] 新增 `tests/fixtures/gex_nvda.json`、`tests/fixtures/etf_flow_nvda.json`（**录制样本，禁止真实网络**）
- [ ] 新增 `src/structure_sentinel/services/adapters/us_stock.py`
      `UsStockAdapter`：
      - `fetch_engine_input()`：GEX → `LiquidationZone(side="short"/"long")` 且填
        `FuelSide.quality`（Call/Put 未平仓集中度）与 `FuelSide.source="gex_call_wall|gex_put_wall"`；
        资金 → **`CapitalFlow`**（`etf_flow`/`put_call_ratio`/`gex_flip_level`/`iv_percentile`/`net_buy_ratio`/`volume_change_pct`）
      - `session_state(now)`：`PRE_MARKET / REGULAR / AFTER_HOURS / CLOSED`（美东时段 → UTC 换算）
      - `event_windows()`：财报日、月度期权到期日（来自注入的 `calendar` 或 fixture）
      - `constraints`：`leverage_cap=2.0`、`t_plus=0`、`price_limit_pct=None`、`compliance=FREE`、`tick_size=0.01`
- [ ] 新增 `data/instruments/nvda.json`（`asset_class=US_STOCK`、`max_leverage=2.0`、`stop_distance_pct=0.015`、`anchor_symbols=("NDX","US10Y")`、`fuel_min_strength=1e8`）
- [ ] 修改 `services/adapters/__init__.py`：注册 `"nvda"`、`"msft"`、`"googl"`、`"tsla"`（参数文件可先共用模板）
- [ ] 新增 `tests/test_adapters_us_stock.py`
- [ ] 新增 `docs/adapter_guide.md`（加品种 5 步：写 adapter → 填 json → 注册 1 行 → 录 fixture → 跑契约测试）

## 3. 非任务范围（Out-of-Scope）
- [ ] **不改 `engine/` 任何文件**（本卡验收项）
- [ ] 不做券商 API 对接、不做下单翻译的月份/合约细节（留 4-6 与实盘卡）
- [ ] 不做盘中实时推送/WebSocket（先日频 + 快照回放）
- [ ] 不做 GEX 的 IV 曲面精算（只取 Call/Put Wall 与 flip 三档）
- [ ] 不新增依赖（`httpx` 已有）

## 4. 实现约束
- GEX 解析只在 adapter 内，`services/sources/gex.py` 只负责取数与异常收敛
- 燃料口径复用现有 `LiquidationZone`：`notional_usd` 填 GEX 名义额，`consumed_ratio=0.0`（GEX 无消耗概念，文档注明）
- **禁止**把 GEX 名义额当"实际清算金额"相加（与 CoinGlass 口径一致的限制）
- 时区换算必须显式（`zoneinfo`，stdlib），禁止硬编码偏移
- 测试注入 `FakeTransport`/`httpx.MockTransport`，禁止真实网络
- adapter 内不得出现任何"多空/买卖"指令文案

## 5. 验收标准
- [ ] `uv run pytest` 全绿，覆盖率 ≥ 96%
- [ ] `uv run ruff check .` / `ruff format --check .` / `uv run mypy .` / `uv run lint-imports` 全绿
- [ ] **`git diff --stat src/structure_sentinel/engine/` 为空**（零改动）
- [ ] `fetch_engine_input()` 的 `market.price > 0`、`len(market.zones) > 0`、`constraints.tick_size == 0.01`
- [ ] Call Wall → 上方 `side=="short"`，Put Wall → 下方 `side=="long"`（字段语义断言）
- [ ] `session_state()` 在美东 08:00 / 10:00 / 17:00 / 20:00 四个时刻分别返回 `PRE_MARKET / REGULAR / AFTER_HOURS / CLOSED`
- [ ] `get_params("nvda").max_leverage == 2.0` 且 `asset_class == "US_STOCK"`
- [ ] JSON 损坏 / 字段缺失 → `DataSourceError`（结构化，含字段路径）
- [ ] `git diff --stat` 仅含上述 8 个文件
- [ ] 定向变异：`adapters/us_stock.py`、`sources/gex.py` survived = 0

## 6. 回退方案
删除 `us_stock.py` 与注册表 4 行即可回退；`engine/` 与 BTC 链路完全不受影响（零 diff 已证明）。
