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

> **实测更新（2026-12-13）**：`api.binance.com` 在本机**连不上**，但
> `data-api.binance.vision`（币安官方公共数据域）**可用且无需任何 key**：
> `GET /api/v3/klines?symbol=BTCUSDT&interval=1h&limit=100` 返回 12 列数组。
> 因此 **K 线不需要花钱、也不需要你的币安 API key**。而 `fapi`（合约）域名本机不可达（404/连不上）。

| # | 项目 | 用途 | 阻塞程度 |
|---|---|---|---|
| 1 | **FRED API key** ✅ **已提供并实测可用**（DTWEXBGS 5460 行 / DGS10 16943 行 / DFII10 6246 行） | 填 `macro`（DXY / 10Y / 实际利率），解 L0 | 🟢 已解除 |

> **凭证纪律**：key 只在环境变量 `FRED_API_KEY` 里，**禁止**写进仓库任何文件、fixture、日志或提交信息。
> 由于密钥曾在对话中出现，建议实施完成后到 FRED 后台轮换一次（该 key 只读、免费，风险低但没必要留着）。
| 2 | 确认 K 线用 **Binance spot 公共域**（`data-api.binance.vision`，无 key） | 填 `bars`，解 L6 与 L0.5 | 🟡 需你确认这台机器/CI 能持续访问该域名（本机已实测可用） |
| 3 | **币安 API key：不需要，也不要提供** | — | ✅ 明确排除：那是交易私钥（可下单），本项目不下单；用了只是扩大泄露面 |
| 4 | CoinGlass key（若你已有） | 资金费率 / 清算热图 / ETF 流向（L3/L4） | 🟢 可选：没有则这两层继续用快照数据 |
| 5 | 事件日历：**改为自动获取**（FRED release dates，见 §4.3）✅ 已实测 | 填 `events`（FOMC/CPI/NFP 自动 + 期权到期算法生成） | 🟢 已解除（**不再需要手工维护**） |


## 3. 修改范围 (In-Scope)

- [ ] 新增 `src/structure_sentinel/services/sources/binance.py`（**公共行情，无需 key**：`/api/v3/klines`）
- [ ] 新增 `src/structure_sentinel/services/sources/calendar.py`（FRED `release/dates` 自动 + OPEX 算法，**无本地 JSON 维护**）
- [ ] 修改 `src/structure_sentinel/services/sources/fred.py`：新增 `fetch_release_dates(release_id)`（复用同一 key）
- [ ] 修改 `src/structure_sentinel/services/sources/fred.py`：`fetch_series` 增加 `limit` / `sort_order` 入参（默认 `desc, limit=2`），保持"升序返回"的既有契约
- [ ] 修改 `src/structure_sentinel/services/adapters/btc.py`：`fetch_engine_input()` 填 `bars` / `macro` / `events`
- [ ] 修改 `src/structure_sentinel/services/adapters/wiring.py`：FRED 与 Binance 客户的装配位置（`FRED_API_KEY` 只从环境变量读）
- [ ] 新增 `tests/test_sources_binance.py`、`tests/test_sources_calendar.py`、扩充 `tests/test_adapters.py` / `tests/test_decision.py`
- [ ] 新增 fixtures：`tests/fixtures/binance_klines_btc.json`、`tests/fixtures/fred_release_dates.json`、`tests/fixtures/calendar_2026.json`（FRED 三个观测 fixture 已存在）
- [ ] 修改 `docs/config_reference.md`（新增 `data/calendar/` 与两个环境变量说明）

## 4. 设计要点

### 4.1 `bars`（解 L6 + L0.5）—— 走 Binance 公共行情，**无需 key**

```
GET https://data-api.binance.vision/api/v3/klines?symbol=BTCUSDT&interval=1h&limit=100
  → [[openTime, open, high, low, close, volume, closeTime, ...], ...]
  → map_bars(payload) → tuple[PriceBar, ...]（按时间升序，只留最近 N 根）
```

实测返回（本机已验证）：

```
[1797148800000, "48656.86", "48656.86", "48200.00", "48241.74", "592.20812", ...]
   ↑ openTime(ms)  ↑open      ↑high      ↑low       ↑close     ↑volume
```

- 指标索引映射：`close=4`、`high=2`、`low=3`、`volume=5`（**用命名常量，不写裸数字**）；
- `PriceBar(close, volume, high, low)` 已有契约（`models/contracts.py:190`），**不改契约**；
- 条数：`max(params.bars_required, thresholds.bars_confirmation * 2)`（BTC 参数 `bars_required=100`）；
- 域名选择：**必须**用 `data-api.binance.vision`（`api.binance.com` 本机不可达；`fapi.binance.com` 也不可达）；
- 任一行长度不足 6、或字段非数值 → `DataSourceError`（结构化字段路径，含行号），**禁止填 0**；
- 服务器返回空数组 → `DataSourceError`（"没数据"不能当成"0 根 K 线"）。


### 4.2 `macro`（解 L0）—— FRED，已实测可用

```
GET /fred/series/observations?series_id=DTWEXBGS&file_type=json&sort_order=desc&limit=2
  → {"observations": [{"date": "2026-12-04", "value": "124.5892"}, {"date": "2026-12-03", "value": "124.6154"}]}
```

实测结论（本机已用你的 key 打通三个序列）：

| 序列 | 含义 | 最新点 |
|---|---|---|
| `DTWEXBGS` | 广义美元指数（**不是** ICE 的 DXY，数值量级不同，文档要写清） | 2026-12-04 = 124.5892 |
| `DGS10` | 10 年期国债收益率（%） | 已有到 2026-12-11 |
| `DFII10` | 10 年期实际利率（%） | 已有到 2026-12-11 |

映射与口径：

- `dxy = 最新 DTWEXBGS`；`us10y_yield = 最新 DGS10`；`real_yield = 最新 DFII10`；
- `dxy_change_pct = (最新 / 前一点 − 1) × 100`（L0 判"上行/下行"需要变化率，只有点位不够）；
- **必须 `sort_order=desc&limit=2` 再反转**：默认 `asc` 会拉全量历史（DGS10 有 16943 行），纯浪费；
  这需要给 `FredClient` 增加 `limit` / `sort_order` 两个入参（本卡内的最小改造）；
- 某序列失败 → 该字段 `None`（**不整体阻断**：宏观缺一天不该挡住交易判定）；
- 缺失观测（FRED 用 `"."`）→ 客户端已抛错，保持。


### 4.3 `events`（解 L10）—— FRED release dates 自动 + OPEX 算法，**零手工维护**

**实测（本机，用你的 key）**：

```
GET /fred/release/dates?release_id=<id>&file_type=json&sort_order=desc&limit=N
    &include_release_dates_with_no_data=true
→ {"release_dates": [{"release_id": 101, "date": "2026-12-31"}, ...]}
```

| release_id | 名称（已用 `/fred/release` 核对） | 实测 |
|---|---|---|
| **10** | Consumer Price Index（CPI） | ✅ 最近三次：2026-12-10 / 11-10 / 10-14 |
| **50** | Employment Situation（NFP） | ✅ 可用 |
| **101** | FOMC Press Release | ✅ **含未来日期**：2026-12-29/30/31 |

实现要点：

1. **只调 3 次**（三个 release 各一次），带 `include_release_dates_with_no_data=true` 才能拿到"已排期但未发生"的日期；
2. **窗口时刻需补默认值**（FRED 只给日期、不给时刻，这是它的硬限制）：
   | 事件 | 默认时刻（UTC） | 窗口长度 |
   |---|---|---|
   | CPI | 13:30（08:30 ET） | 30 分钟 |
   | NFP | 13:30（08:30 ET） | 30 分钟 |
   | FOMC | 19:00（14:00 ET） | 60 分钟 |
   这三行放在 `calendar.py` 的常量里，**不写进每一条数据**，并在 `docs/config_reference.md` 说明口径；
3. **期权到期（OPEX）不用源**：每月第 3 个周五，UTC 20:00 结算 → 由算法生成（`_third_friday(year, month)`）；
4. 取窗口：`[now - 1 天, now + lookahead_days]`（默认 30 天），超出范围丢弃；
5. FRED 调用失败 → `events = ()` 且 `data_gaps` 含 `events`（**不阻断**交易判定），日志 `warning`；
6. **不写死任何具体日期**：以后每年不用改代码，也不用改 JSON。

> 为什么不用 GitHub 上的现成项目：绝大多数是**爬 investing.com / 财经日历网页**的脚本，页面一改就碎，
> 且多数有条款风险。FRED 是官方 API、免费、稳定，且我们**已经有它的 key**——复用同一把钥匙最省事。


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

- [ ] `map_bars` 把 fixture 转成升序 `PriceBar`，字段缺失报结构化错误 <!-- check: uv run pytest tests/test_sources_binance.py -q --no-cov -k map_bars -->
- [ ] 空数组 / 行长度不足 / 非数值 → `DataSourceError`（不填 0） <!-- check: uv run pytest tests/test_sources_binance.py -q --no-cov -k rejects_bad_rows -->
- [ ] 适配器 `fetch_engine_input()` 的 `bars` 非空且条数 = `max(bars_required, 2*确认根数)` <!-- check: uv run pytest tests/test_adapters.py -q --no-cov -k bars_supplied -->
- [ ] FRED 三序列 → `macro` 三个字段 + `dxy_change_pct` 由两点算出 <!-- check: uv run pytest tests/test_adapters.py -q --no-cov -k macro -->
- [ ] 单序列缺失 → 该字段 `None` 且不抛错 <!-- check: uv run pytest tests/test_adapters.py -q --no-cov -k macro_partial -->
- [ ] 日历：fake 返回 3 条 release_dates → 生成对应 `EventWindow`（时刻按默认表补齐） <!-- check: uv run pytest tests/test_sources_calendar.py -q --no-cov -k release_dates -->
- [ ] OPEX：每月第 3 个周五，算法生成（闰年/跨年正确） <!-- check: uv run pytest tests/test_sources_calendar.py -q --no-cov -k opex -->
- [ ] 日历接口失败 → `events=()` 且 `data_gaps` 含 `events`，**不抛错** <!-- check: uv run pytest tests/test_sources_calendar.py -q --no-cov -k calendar_failure -->
- [ ] `data_gaps` 在 BTC 全量注入下 **不含 bars/macro/events** <!-- check: uv run pytest tests/test_decision.py -q --no-cov -k gaps_after -->
- [ ] `NO_TRADE` 原因能追到缺数据层（`L6_MISSING_BARS` 等） <!-- check: uv run pytest tests/test_engine_pipeline.py -q --no-cov -k missing_data -->
- [ ] 引擎零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ -->
- [ ] 全量测试通过 <!-- check: uv run pytest -q -->
- [ ] 类型检查通过 <!-- check: uv run mypy . -->
- [ ] 分层契约不破 <!-- check: uv run lint-imports -->
- [ ] 未新增依赖 <!-- check: git diff --quiet -- pyproject.toml uv.lock -->

## 7. 实施前置（人工，做完我才动代码）

1. **你提供 FRED key**（或回一句"先用本地 JSON 兜底"——那我就把 macro 做成可选的本地文件 + 后续补 key）；
2. 我**先用真实请求**打一次 Binance klines（无 key，本机已通）与 FRED 三序列，把响应存成 fixture，并确认字段与条数；
3. **若 Binance 域名在你 CI 环境不可达**：我在 PR 里加一步 `curl` 验证并报告，不静默降级。


## 8. 风险与回退

| 风险 | 处理 |
|---|---|
| `data-api.binance.vision` 在 CI 上不可达 | 实施时先在 CI 里 `curl` 一次；不可达则 K 线改走 CoinGlass（需 key）或本地 fixture 兜底，并在 `data_gaps` 如实体现 |
| `fapi`（合约）域名不可达 → 拿不到资金费率 | 本卡**不改**资金费率来源（仍用 CoinGlass 或快照）；L4 的缺口继续在 `data_gaps` 里显式列出 |
| FRED 限频/缺观测 | 单序列失败只置 `None`；不整体阻断 |
| 手工日历过期 | 文件按年存放；跨年读两个文件；缺失只记 `data_gaps`，不阻断 |
| 把 key 泄进 fixture | fixture 只存响应体；**提交前用 `git grep` 检查 key 未出现** |

**回退**：删 `binance.py` / `calendar.py` / `data/calendar/` 与适配器那三处赋值即可；`engine/` 与既有测试零影响。

## 9. 预估

**2–3 天**：OHLC 端点+fake 测试 0.5d、FRED 接线 0.5d、日历 0.5d、缺数据原因 0.5d、端到端与证据 0.5d。
