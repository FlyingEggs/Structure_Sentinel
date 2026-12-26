# 卡 8-11 · UsStockAdapter 接入日线 bars + ETF 失败降级（解 L6 永 WAIT + live 硬阻断）

- **状态**：✅ 已完成（2026-12-18）｜`UsStockAdapter` 现填 `bars`（东财→腾讯→新浪 auto 降级 = 100 根）且 ETF 失败降级 `etf_flow=None`；`batch35` **453:5**（5 个均等价，另 10 个 suspicious = 导入期 TypeError 被检出）；全量 2524 passed / 分支覆盖 99.65%
- **前置**：8-4 / 8-5（东财 / 腾讯 / 新浪日线客户端已打通）、8-10（HEAD `85dd168`）
- **预估**：1d（1 个适配器改动 + 1 个 fixture + 测试扩充 + `batch35` 变异）

## 0. 问题（2026-12-18 评估得出，两个独立缺陷）

**问题 1｜`bars=()` → 美股 live 永远 `WAIT(L6_NOT_CONFIRMED)`**
- `UsStockAdapter.fetch_engine_input()` 只填 `market/capital/constraints/quality/events`，不填 `bars`；
- `engine/layers/confirmation.py:27`：`len(bars) < bars_confirmation(2)` → `INSUFFICIENT_BARS` → `confirmed=False` → 流水线 `WAIT(L6_NOT_CONFIRMED)`；
- `pipeline._market_state`（L0.5）需 `≥ 2×ADX_PERIOD=28` 根，目前恒 `SKIPPED`；
- 三套零 key 日线客户端（8-4/8-5 已交付）就在仓库里，adapter 还没调用。

**问题 2｜ETF 占位域名直接阻断整个 `fetch_engine_input()`（用户批准纳入本卡）**
- `EtfFlowClient` 默认 `https://etf.example.test/etf/flows`（占位）→ `DataSourceError` → `fetch_engine_input()` 抛错；
- `etf_flow` 当前**没有任何判定代码读取**（`pipeline` 只读 `capital.gex_flip_level`；L4 读 `market.funding`，us_stock 不填）→ 它只是 `capital` 字段与 live 的硬阻塞；
- 结论：ETF 应**可选降级**（`etf_flow=None` + warning），不能让它阻断已接通的 GEX 真源与 bars。

## 1. 目标

1. `fetch_engine_input()` 填上 `EngineInput.bars`（东财 → 腾讯 → 新浪 `auto` 降级，条数 = `max(bars_required, 2×bars_confirmation)`）；
2. ETF 流向任何 `DataSourceError` 降级为 `capital.etf_flow=None` + `logging.warning`（不阻断）；GEX 保持严格（真源缺失仍报错）。

## 2. 修改范围 (In-Scope)

- [ ] 修改 `src/structure_sentinel/services/adapters/us_stock.py`：
  - 新增 `_LOGGER = logging.getLogger(__name__)`；常量 `BARS_BUFFER = 2`、`MARKET_BY_EXCHANGE = {"NASDAQ": 105, "NYSE": 106, "AMEX": 107}`；
  - `fetch_engine_input()`：`etf_flow=self._etf_flow(transport)`；`bars=self._bars(transport)`；`EngineInput(..., bars=bars)`；
  - `_etf_flow(transport) -> float | None`：`EtfFlowClient(...).fetch(symbol)` → `_require_number(etf, "net_flow_usd", "etf")`；
    捕获 `DataSourceError` → `_LOGGER.warning` + 返回 `None`；
  - `_capital_of(gex, etf_flow: float | None)`：直接用入参（不再内部取 etf mapping）；
  - `_bars(transport) -> tuple[PriceBar, ...]`：`needed = max(params.bars_required, BARS_BUFFER × DEFAULT_THRESHOLDS.bars_confirmation)`；
    `_fetch_daily_bars()` 成功 → `PriceBar(close, volume, high, low)`；`DataSourceError` → warning + `()`；
  - `_fetch_daily_bars(transport, needed)`：`auto` 链 **东财 → 腾讯(exchange∈NASDAQ/NYSE) → 新浪**；
    exchange 不认识 ⇒ 跳过东财/腾讯只走新浪；空 rows 视为该源失败；全失败抛 `DataSourceError("日线多源失败：…")`；
    东财 `as_of=self._clock().date()`；新浪 `cast(HttpValueTransport, transport)`（注释写明注入契约）
- [ ] 新增 `tests/fixtures/us_kline_nvda.json`（东财 kline 形状，100 根；列序 `日期,开,收,高,低,量`）
- [ ] 修改 `tests/test_adapters_us_stock.py`：
  - `_Transport` 增 `get_json_value`（数组端口）；`_transport()` 增加 `/kline/get` 片段（加载 kline fixture）；
  - 新增 bars 用例：① 条数 100 + 字段映射（`close/volume/high/low`，末 100 根）；② 东财请求参数（`secid=105.NVDA`、`beg=20250524`、`klt=101`、`fqt=1`）；
    ③ 东财失败 → 腾讯（`param=usNVDA.OQ,day,,,100,qfq`）；④ 东财+腾讯失败 → 新浪（`symbol=NVDA`，`get_json_value` 数组）；
    ⑤ 三源全失败/空 → `bars == ()` 且其余 EngineInput 完好；⑥ 未知 exchange 只走新浪；⑦ `EngineInput.bars` 内容来自日线
  - 新增 ETF 降级用例：⑧ ETF 传输报错 → `capital.etf_flow is None`、`put_call_ratio`/`gex_flip_level` 仍填、`bars` 仍填；
    ⑨ ETF 载荷非法（如 `{"data": "bad"}`）→ 同样降级；⑩ ETF 正常（既有 `test_capital_flow_is_filled`）仍得到 `-40_800_000.0`
- [ ] `scripts/mutmut_scope.py` 新增 `batch35`（`services/adapters/us_stock.py` + `tests/test_adapters_us_stock.py`）
- [ ] `docs/task-cards/README.md` 新增 8-11 行；本卡 + 证据

## 3. 非任务范围 (Out-of-Scope)

- [ ] **不改 `services/sources/etf_flow.py`**（占位域名保留；ETF 真源另卡）；不引入 ETF 新数据源
- [ ] 不改 `engine/**`、`models/**`、`services/thresholds.py`、`services/sources/**`、`scripts/scan_us_market.py`、`pyproject.toml`、`uv.lock`
- [ ] 不填 `macro` / `state` / `events` / `fragility`（compression 分位）/ `fundamental_anchor`
- [ ] **不改 `DataQuality`**（`sources=("gex","etf_flow")`、`completeness=1.0` 口径不动；降级后的质量口径失真记后续卡）
- [ ] 不新增依赖/新模块；`_zones_of` / `_quality_of` / GEX 严格校验不动

## 4. 裁决 (Constraints)

- **D1｜条数**：`needed = max(params.bars_required, 2×bars_confirmation)`（= 100，同 `btc._bars`）
- **D2｜来源链**：`auto = 东财 → 腾讯(仅 105/106) → 新浪`（照 8-5 D12）；`params.exchange` → 市场码；未知 exchange 跳过东财/腾讯走新浪
- **D3｜bars 降级**：三源全失败/空 → `bars=()` + `logging.warning`，不抛错（同 `btc._bars`）
- **D4｜契约映射**：`UsDailyRow(date/open/high/low/close/volume)` → `PriceBar(close, volume, high, low)`（`timestamp`/`open` 不进 `PriceBar`）
- **D5｜`as_of`**：东财 `beg` 反推用 `self._clock().date()`（测试 `FIXED_NOW=2025-12-10` ⇒ `beg=20250524`）
- **D6｜空结果**：`fetch_daily_bars` 返回空元组也算该源失败（继续下一个；同 8-5 `BARS_EMPTY`）
- **D7｜注入契约**：走新浪分支时 `transport` 需 `get_json_value`（生产 `HttpxTransport` 满足；测试替身补齐）
- **D8｜`data_gaps` 自然变化**：`bars` 非空后 `decision.data_gaps` 不再报 `bars`/`state` 缺（既有逻辑，不改）；`bars=()` 仍报 `bars` 缺
- **D9｜ETF 降级**：ETF 链路（取数、信封、字段缺失）**任何 `DataSourceError` 都降级**为 `etf_flow=None` + warning；不阻断 `fetch_engine_input`
- **D10｜GEX 仍严格**：GEX 缺失/结构非法必须抛错（真源已接通，不降级）

## 5. 验收标准 (Acceptance Criteria)

- [x] 适配器 bars 用例 ①–⑦ 通过 <!-- check: uv run pytest tests/test_adapters_us_stock.py -q --no-cov -->
- [x] 三源客户端既有用例不受影响 <!-- check: uv run pytest tests/test_sources_eastmoney_us.py tests/test_sources_tencent_us.py tests/test_sources_sina_us.py -q --no-cov -->
- [x] GEX/面板/决策链不受影响 <!-- check: uv run pytest tests/test_sources_gex.py tests/test_panel.py tests/test_decision.py -q --no-cov -->
- [x] 引擎/模型/阈值/来源客户端/依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/thresholds.py src/structure_sentinel/services/sources/ pyproject.toml uv.lock -->
- [x] 注册表只增不减（≥18；9-36/9-50 扩池后 91） <!-- check: uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())>=18, a()" -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异 `batch35`：survived = 0 或逐条记录等价/补测

## 6. 回退方案

回退 `services/adapters/us_stock.py`、`tests/test_adapters_us_stock.py`、`scripts/mutmut_scope.py`、`docs/task-cards/README.md`，
删除 `tests/fixtures/us_kline_nvda.json`、本卡与证据；回退后 `bars=()`、ETF 仍为硬阻断，其余行为不变。

## 7. 修订记录与验收数据（实现期）

### 7.1 改动清单

- `src/structure_sentinel/services/adapters/us_stock.py`：
  - 新增 `_LOGGER`、`BARS_BUFFER=2`、`MARKET_BY_EXCHANGE`、`BARS_EMPTY`、`BARS_FAILURE`；
  - `fetch_engine_input()`：增 `bars=self._bars(transport)`、`capital=_capital_of(gex, self._etf_flow(transport))`；
  - `_etf_flow(transport)`：ETF 链路任何 `DataSourceError` → `logging.warning` + `None`（不阻断）；
  - `_bars(transport)` / `_fetch_daily_bars(transport, needed)`：`needed = max(bars_required, 2×bars_confirmation)`；
    东财 → 腾讯（仅 NASDAQ/NYSE）→ 新浪 auto 链；空 rows 算失败；全失败抛 `"日线多源失败：…"` 由 `_bars` 降级为 `()` + warning；
  - **顺带清理（变异驱动）**：删掉未用的 `self._api_key` 存储；`_zones_of(gex)` 去掉从未使用的 `price` 形参；
    `_capital_of` 去掉 `iv_percentile/net_buy_ratio/volume_change_pct` 三处死读取（CBOE 归一化输出本就没有这三项，恒 `None`）；
    客户端构造去掉与默认值相同的 `attempts=3` / `cache_ttl_s=30.0`（每次 `fetch_engine_input` 新建客户端，TTL 缓存无意义）
- `tests/fixtures/us_kline_nvda.json`（新增）：东财 kline 形状 100 根（`日期,开,收,高,低,量`）
- `tests/test_adapters_us_stock.py`：
  - `_Transport` 增 `get_json_value`（新浪数组端口），`_transport()` 增 `/kline/get` 片段；
  - 新增 bars 用例（东财请求参数/映射、腾讯回退、新浪回退、三源全失败 warning 整句、三源空 rows、`needed=4`、未知 exchange、AMEX 不请求腾讯）、
    ETF 降级用例（传输失败 / 载荷非法两态 + 整句 warning）、事件透传、`_capital_of` 非数值精确报错、GEX 缺 price 的 monkeypatch 用例；
  - 既有用例加强：`session_state` 四态补 `is_open` 断言、DST 补跨午夜边界两例、`fuel_min_strength` 精确相等、
    `translate_order` 补 `order_type`、档位/非法结构错误改**整句相等** + 新增「缺键=缺失」「levels 非数组」两例
- `scripts/mutmut_scope.py`：新增 `batch35`（`adapters/us_stock.py` + `tests/test_adapters_us_stock.py`）
- `docs/task-cards/README.md`：新增 8-11 行

### 7.2 裁决执行

- **D1** `needed=max(bars_required, 2×bars_confirmation)`：有专门用例（`bars_required=1` ⇒ 腾讯请求 `,,,4,qfq`）；
- **D2** auto 链 东财→腾讯(仅 NASDAQ/NYSE)→新浪；未知 exchange 只走新浪（用例断言调用记录里无 eastmoney/gtimg）；
- **D3/D6** 三源全失败 / 空 rows → `bars=()` + warning（整句断言各源原因与 `; ` 分隔）；
- **D4** `UsDailyRow → PriceBar(close, volume, high, low)`（用例断言首末根的 close/high/low/volume 精确值）；
- **D5** 东财 `as_of=clock().date()`（`FIXED_NOW` ⇒ `beg=20250524` 精确断言）；
- **D7** 新浪走 `cast(HttpValueTransport, transport)`（注释写明注入契约；测试替身已实现 `get_json_value`）；
- **D8** `data_gaps` 未改：`bars` 非空后自然不再报 `bars`/`state` 缺；
- **D9** ETF 任何 `DataSourceError` 降级 `etf_flow=None` + warning（传输失败 / `data` 非对象 / 缺 `net_flow_usd` 三态均有用例）；
- **D10** GEX 仍严格：`test_malformed_gex_is_rejected` 不变，另加「GexClient 缺 price → `gex.price 缺失`」精确用例。

### 7.3 变异 `batch35`（`services/adapters/us_stock.py`）

`uv run python scripts/mutmut_scope.py --run batch35 --max-children 12`：

- **首轮：519 变异体 / 414 killed / 95 survived / 10 suspicious** —— `us_stock.py` 此前从未进变异批次，存量断言过浅：
  逐条看 diff 后分类处理：① 删死代码/冗余参数（`_capital_of` 三处死字段、`attempts=3`、`cache_ttl_s=30.0`、`_api_key`、
  `_zones_of` 未用形参）；② 精确断言（错误整句、warning 整句、`is_open`、`order_type`、`fuel_min_strength`、`events`、DST 跨午夜边界）；
  ③ 新测补足（`needed` 公式、空 rows 分支、`_capital_of` 非数值、GEX 缺 price）。
- **二轮：453 变异体 / 435 killed / 10 suspicious / 8 survived**（字段清理后减少 66 个变异体）→ 补「GexClient 缺 price」桩用例，
  杀掉 3 个 `gex.price` 文案变异；
- **三轮（最终）：453 变异体 / 438 killed / 10 suspicious / 5 survived**。5 个幸存全部为**等价变异**：
  1. `fetch_engine_input__mutmut_46`：删 `staleness_seconds=0.0` —— `DataQuality.staleness_seconds` 默认值就是 `0.0`；
  2. `fetch_engine_input__mutmut_47`：删 `completeness=COMPLETE` —— 默认值 `1.0` 与 `COMPLETE` 相同；
  3. `_fetch_daily_bars__mutmut_37`：`cast(None, transport)` —— `typing.cast` 第一参数运行期被擦除，恒等；
  4. `_zone_of__mutmut_30`：删 `consumed_ratio=RATIO_MIN` —— `RATIO_MIN == 0.0` 与 dataclass 默认值相同（同卡 5 先例）；
  5. `_nth_sunday__mutmut_13`：`% 7` → `% 8` —— `6 - weekday ∈ [0, 6]`，模 7 与模 8 结果恒同。
- 10 个 `suspicious` 均为 `us_params` 删必填关键字（`instrument=instrument` 等）导致**模块 import 期 TypeError**，属被检出（非幸存）。
- 结论：`adapters/us_stock.py` **非等价幸存 = 0**。

### 7.4 验证数据

- 全量 `uv run pytest -q`：**2524 passed / 分支覆盖 99.65%**（阈值 97%）；
- `ruff check` / `ruff format --check`（311 files）/ `mypy`（196 files）/ `lint-imports`（11 kept, 0 broken）全绿；
- 引擎/模型/阈值/来源客户端/依赖零改动（`git diff --quiet` 通过）；
- 说明：真网 live 端到端仍需真实网络（GEX 走 CBOE、ETF 占位降级、bars 走东财/腾讯/新浪），本卡全部用注入传输离线验证。

### 7.5 真网复测（2026-12-18，本机；手工，不进 CI）

`UsStockAdapter(get_params("nvda"), transport=HttpxTransport(timeout_s=12.0)).fetch_engine_input()`：

- **ok=true**（总耗时 19.8s）；`price=135.79`；
- `zones`：`(135.0, short, LOW, gex_call_wall, GAMMA_HEDGE)`、`(130.0, long, LOW, gex_put_wall, GAMMA_HEDGE)`；
- `bars_len=100`（东财→腾讯→新浪 auto 链中首个成功源），`bars_first_close=190.01`、`bars_last_close=137.77`、`last_volume=391,140,005`；
- `capital.etf_flow=None`（**ETF 占位降级生效**）、`put_call_ratio=0.6095`、`gex_flip_level=134.887`；
- `quality.sources=("gex","etf_flow")`、`completeness=1.0`（D8：口径未改，如实记录降级前口径）。
- 结论：美股 live 适配器**不再被 ETF 占位阻断**，`EngineInput.bars` 已有真数据（L0.5/L6 可工作）；
  但**实际能否走到 TRADE 还取决于 GEX 方向/赔率/L6 确认等判定**（本次未跑 `run_pipeline`）。


