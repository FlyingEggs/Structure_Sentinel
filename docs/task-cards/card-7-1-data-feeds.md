# 卡 7-1 · 数据供电补齐（BTC 优先：bars / macro / events）

- **状态**：📝 待批准
- **前置**：4-8（L0/0.5 骨架）、4-9（加密双品种）、6c（`--plan` 单一入口）
- **业务动机**：十层引擎目前只有 **6 层有数据**。`--plan` 的 `data_gaps` 恒为
  `macro / state / bars / events / capital`，即 L0、L0.5、L6、L10 因缺输入而不工作——
  「十层」名不副实，纸面交易只用了半个系统。

## 0. 实测证据（不是推测）

| 事实 | 命令/证据 |
|---|---|
| `bars` 从未被适配器填过 | `git grep "bars=" -- src/structure_sentinel/services/adapters` → **无命中** |
| `FredClient` 写好了但没人调用 | `git grep -l FredClient -- src` → 只有 `sources/fred.py` 自己 |
| 事件窗口恒为空 | 各适配器 `event_windows()` 返回 `()` |
| 结果 | `--plan` 输出 `缺数据 : macro、state、bars、events、capital` |

## 1. 目标 (Objective)

**只做 BTC**，把 `EngineInput` 的 `bars` / `macro` / `events` 三项接上真实数据（或可维护的本地数据），
使 `data_gaps` 从 5 项降到 **0–1 项**，并让 L0 / L0.5 / L6 / L10 真正参与判定。

## 2. 需要你提供/确认的清单（本卡开工前必须齐）

| # | 项目 | 用途 | 阻塞程度 |
|---|---|---|---|
| 1 | **CoinGlass API key**（`COINGLASS_API_KEY`）+ 确认套餐含 **K 线/OHLC** 端点 | 填 `bars`（解 L6 与 L0.5 的 ADX/ATR） | 🔴 **硬阻塞**：无 key 无法确认真实路径与字段，只能写猜测代码 |
| 2 | **FRED API key**（`FRED_API_KEY`，免费：fredaccount.stlouisfed.org/apikeys） | 填 `macro`（DXY / 10Y / 实际利率） | 🔴 硬阻塞（若选下面的替代方案则不需要） |
| 3 | **事件日历由谁维护**：接受"手工 JSON + 每年更新一次"吗？ | 填 `events`（FOMC/CPI/NFP/期权到期） | 🟡 需决策：手工 JSON（推荐，零依赖）vs 接外部日历源（多一个数据源要接） |
| 4 | BTC 的 **ETF 流向**是否必须（当前只能从 CoinGlass 拿，`etf.example.test` 是占位） | 填 `capital.etf_flow` | 🟢 不阻塞：缺了只影响 L4 的一路 |

> 若你**不想申请 FRED**：可选 `stooq`/`yahoo` 之类公共源替代，但会增加一个抓取器与解析口径；
> 我建议先用 FRED（它已有客户端，只差接线）。

## 3. 修改范围 (In-Scope)

- [ ] 新增 `src/structure_sentinel/services/sources/calendar.py`（本地事件日历读 `data/calendar/<year>.json`）
- [ ] 新增 `data/calendar/2026.json`（FOMC/CPI/NFP 时点，结构见 §4.3）
- [ ] 修改 `src/structure_sentinel/services/sources/coinglass.py`：新增 OHLC 端点 + `map_bars()`（纯函数）
- [ ] 修改 `src/structure_sentinel/services/adapters/btc.py`：`fetch_engine_input()` 填 `bars` / `macro` / `events`
- [ ] 修改 `src/structure_sentinel/services/gates.py`（或 `adapters/wiring.py`）：FRED 客户的装配位置
- [ ] 新增 `tests/test_sources_calendar.py`、扩充 `tests/test_adapters.py` / `tests/test_sources_coinglass.py`
- [ ] 新增 fixtures：`tests/fixtures/coinglass_ohlc.json`、`tests/fixtures/fred_dxy.json`（已有）、`tests/fixtures/calendar_2026.json`
- [ ] 修改 `docs/config_reference.md`（新增 `data/calendar/` 与两个环境变量说明）

## 4. 设计要点

### 4.1 `bars`（解 L6 + L0.5）

```
CoinGlass OHLC(fetch) → map_bars(payload) → tuple[PriceBar, ...]（按时间升序，只留最近 N 根）
```

- `PriceBar(close, volume, high, low)` 已有契约（`models/contracts.py:190`），**不改契约**；
- 条数：`max(params.bars_required, thresholds.bars_confirmation * 2)`（`bars_required` 已在参数里，BTC=100）；
- 端点路径与字段名**必须先用你的 key 实测**再写死；实施第一步就是拿 key 打一次真实请求，把响应存成 fixture；
- 字段缺失/非数值 → `DataSourceError`（结构化字段路径），**禁止填 0**。

### 4.2 `macro`（解 L0）

```
FredClient.fetch_series("DTWEXBGS")  → dxy            （广义美元指数）
FredClient.fetch_series("DGS10")     → us10y_yield
FredClient.fetch_series("DFII10")    → real_yield
变化率：最近两点比值 → dxy_change_pct（L0 需要"上行/下行"，只有点位不够）
```

- `FredClient(transport, api_key=...)` 已存在，**只需接线**（顺手把 `api_key` 从环境变量读进适配器）；
- 任一系列取不到 → 该字段 `None`，并在 `data_gaps` 里如实体现（**不整体失败**：宏观缺一天不该阻断交易判定）；
- 缺观测（FRED 的 `"."`）→ 客户端已抛错，保持。

### 4.3 `events`（解 L10）

`data/calendar/2026.json`：

```json
{"events": [
  {"name": "FOMC", "starts_at": "2026-01-28T19:00:00Z", "ends_at": "2026-01-28T20:00:00Z"},
  {"name": "CPI",  "starts_at": "2026-01-13T13:30:00Z", "ends_at": "2026-01-13T14:00:00Z"}
]}
```

- `event_windows()` 读当年文件并转成 `EventWindow`；**跨年**时读 `<year>` 与 `<year+1>`；
- 文件缺失 = 空窗口（不阻断，但 `data_gaps` 记 `events`）；
- 时区一律 UTC、ISO8601；解析失败 → `SnapshotValidationError`（不静默跳过）。

### 4.4 缺数据要"可追到层"

`--plan` 的 `no_trade_reason` 目前只有层号（`L5_ODDS_BELOW_THRESHOLD`）。本卡追加**缺数据原因**：
`L6_MISSING_BARS`、`L0_MISSING_MACRO`、`L10_MISSING_CALENDAR`——让"为什么没交易"一眼可查。

## 5. 非任务范围 (Out-of-Scope) —— 绝对不要碰

- [ ] **不碰 `engine/`**（本卡只改数据层与适配器；L0/L6/L10 的逻辑一行不改）
- [ ] 不做 ETH/美股/黄金/商品的数据接线（BTC 打通后按同一模板复制）
- [ ] 不接真实 ETF/GEX/交易所占位源（`*.example.test` 保持原样）
- [ ] 不做调度/定时任务
- [ ] 不新增依赖（`httpx` + 标准库足够）
- [ ] 不把 key 写进仓库（只读环境变量）

## 6. 验收标准 (Acceptance Criteria)

全部用 **fake transport**，不依赖真 key（真 key 只用于 §7 的实施前置）：

- [ ] `map_bars` 把 fixture 转成升序 `PriceBar`，字段缺失报结构化错误 <!-- check: uv run pytest tests/test_sources_coinglass.py -q --no-cov -k bars -->
- [ ] 适配器 `fetch_engine_input()` 的 `bars` 非空且条数 = `max(bars_required, 2*确认根数)` <!-- check: uv run pytest tests/test_adapters.py -q --no-cov -k bars_supplied -->
- [ ] FRED 三序列 → `macro` 三个字段 + `dxy_change_pct` 由两点算出 <!-- check: uv run pytest tests/test_adapters.py -q --no-cov -k macro -->
- [ ] 单序列缺失 → 该字段 `None` 且不抛错 <!-- check: uv run pytest tests/test_adapters.py -q --no-cov -k macro_partial -->
- [ ] 日历命中窗口 → `event_windows()` 非空；文件缺失 → 空且 `data_gaps` 含 `events` <!-- check: uv run pytest tests/test_sources_calendar.py -q --no-cov -k calendar -->
- [ ] `data_gaps` 在 BTC 全量注入下 **不含 bars/macro/events** <!-- check: uv run pytest tests/test_decision.py -q --no-cov -k gaps_after -->
- [ ] `NO_TRADE` 原因能追到缺数据层（`L6_MISSING_BARS` 等） <!-- check: uv run pytest tests/test_engine_pipeline.py -q --no-cov -k missing_data -->
- [ ] 引擎零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ -->
- [ ] 全量测试通过 <!-- check: uv run pytest -q -->
- [ ] 类型检查通过 <!-- check: uv run mypy . -->
- [ ] 分层契约不破 <!-- check: uv run lint-imports -->
- [ ] 未新增依赖 <!-- check: git diff --quiet -- pyproject.toml uv.lock -->

## 7. 实施前置（人工，做完我才动代码）

1. 你把 `COINGLASS_API_KEY`、`FRED_API_KEY` 配到本机环境变量；
2. 我**先用真实 key 打一次** OHLC 与 FRED 三序列，把响应存成 fixture，并确认端点与字段；
   **若端点不在套餐内**：停下来向你报告，改走替代方案（不猜、不硬编码假字段）。

## 8. 风险与回退

| 风险 | 处理 |
|---|---|
| CoinGlass 套餐不含 OHLC | 实施前置即暴露；备选：用 `price/current` 轮询攒 K 线（不推荐）或换源 |
| FRED 限频/缺观测 | 单序列失败只置 `None`；不整体阻断 |
| 手工日历过期 | 文件按年存放；跨年读两个文件；缺失只记 `data_gaps`，不阻断 |
| 把 key 泄进 fixture | fixture 只存响应体；**提交前用 `git grep` 检查 key 未出现** |

**回退**：删 `calendar.py` / `data/calendar/` 与适配器那三处赋值即可；`engine/` 与既有测试零影响。

## 9. 预估

**2–3 天**：OHLC 端点+fake 测试 0.5d、FRED 接线 0.5d、日历 0.5d、缺数据原因 0.5d、端到端与证据 0.5d。
