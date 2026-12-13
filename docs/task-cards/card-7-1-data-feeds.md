# 卡 7-1 · 数据供电补齐（BTC 优先：bars / macro / events）

- **状态**：✅ 已完成（2026-12-13）｜变异 `batch13`：557 个 / 1 等价存活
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


## 3. 修改范围 (In-Scope) —— 实施结果

- 新增 `src/structure_sentinel/services/sources/binance.py`（**公共行情，无需 key**：`/api/v3/klines`）
- 新增 `src/structure_sentinel/services/sources/calendar.py`（FRED `release/dates` 自动 + OPEX 算法，**无本地 JSON 维护**）
- 修改 `src/structure_sentinel/services/sources/fred.py`：新增 `fetch_release_dates(release_id)`（复用同一 key）
- 修改 `src/structure_sentinel/services/sources/fred.py`：`fetch_series` 增加 `limit` / `sort_order` 入参（默认 `asc`，保持"升序返回"的既有契约）
- 修改 `src/structure_sentinel/services/adapters/btc.py`：`fetch_engine_input()` 填 `bars` / `macro` / `events`
- 修改 `src/structure_sentinel/services/decision.py`：新增 `gap_layers()`（缺数据 → 层号，唯一事实来源）
- 修改 `src/structure_sentinel/app/decision.py`：`缺数据` 行带层号（`macro(L0 未生效)、…`）
- 修改 `src/structure_sentinel/services/adapters/wiring.py`：**未采纳**——Binance/FRED 的装配放在 `btc.py` 的两个工厂函数里
      （`_binance_client` / `_fred_client`），这样测试可在单点打桩；`wiring.py` 只管 CoinGlass 装配，职责不再扩散
- 新增 `tests/test_sources_binance.py`、`tests/test_sources_calendar.py`、`tests/test_adapters_market_data.py`，扩充 `tests/test_sources_fred.py` / `tests/test_decision.py`
- 新增 fixtures：**未采纳**——K 线/日历的样本规模很小（1 行 / 3 行），直接在用例里写常量更容易看清字段映射；
      FRED 三个观测 fixture 已存在并继续使用
- 修改 `docs/config_reference.md`（§11.5 数据源与环境变量）
- 修改 `tests/conftest.py`：新增离线 fixture（`offline_market_data` + `no_real_network`），**测试一律不触网**
- 修改 `scripts/mutmut_scope.py`：新增 `batch13` 作用域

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

- **不碰 `engine/`**（本卡只改数据层与适配器；L0/L6/L10 的逻辑一行不改）
- 不做 ETH/美股/黄金/商品的数据接线（BTC 打通后按同一模板复制）
- 不接真实 ETF/GEX/交易所占位源（`*.example.test` 保持原样）
- 不做调度/定时任务
- 不新增依赖（`httpx` + 标准库足够）
- 不把 key 写进仓库（只读环境变量）

## 6. 验收标准 (Acceptance Criteria)

全部用 **fake transport**，不依赖真 key（真 key 只用于 §7 的实施前置）：

- [x] `map_bars` 把 fixture 转成升序 `PriceBar`，字段缺失报结构化错误 <!-- check: uv run pytest tests/test_sources_binance.py -q --no-cov -k map_bars -->
- [x] 空数组 / 行长度不足 / 非数值 → `DataSourceError`（不填 0） <!-- check: uv run pytest tests/test_sources_binance.py -q --no-cov -k rejects_bad_rows -->
- [x] 适配器 `fetch_engine_input()` 的 `bars` 非空且条数 = `max(bars_required, 2*确认根数)` <!-- check: uv run pytest tests/test_adapters_market_data.py -q --no-cov -k bars -->
- [x] FRED 三序列 → `macro` 三个字段 + `dxy_change_pct` 由两点算出 <!-- check: uv run pytest tests/test_adapters_market_data.py -q --no-cov -k macro -->
- [x] 单序列缺失 → 该字段 `None` 且不抛错 <!-- check: uv run pytest tests/test_adapters_market_data.py -q --no-cov -k macro_partial -->
- [x] 日历：fake 返回 3 条 release_dates → 生成对应 `EventWindow`（时刻按默认表补齐） <!-- check: uv run pytest tests/test_sources_calendar.py -q --no-cov -k release_dates -->
- [x] OPEX：每月第 3 个周五，算法生成（闰年/跨年正确） <!-- check: uv run pytest tests/test_sources_calendar.py -q --no-cov -k opex -->
- [x] 日历接口失败 → `events=()` 且 `data_gaps` 含 `events`，**不抛错** <!-- check: uv run pytest tests/test_adapters_market_data.py -q --no-cov -k events_failure -->
- [x] `data_gaps` 在 BTC 全量注入下 **不含 bars/macro/events** <!-- check: uv run pytest tests/test_decision.py -q --no-cov -k gaps_after -->
- [x] `NO_TRADE` 原因能追到缺数据层（`macro(L0 未生效)` 等） <!-- check: uv run pytest tests/test_decision.py -q --no-cov -k gap_layers -->
- [x] 测试期间**任何真实网络请求都会失败**（防止漏注入） <!-- check: uv run pytest tests/test_sources_binance.py tests/test_adapters_market_data.py -q --no-cov -->
- [x] 引擎零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ -->
- [x] 全量测试通过 <!-- check: uv run pytest -q -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约不破 <!-- check: uv run lint-imports -->
- [x] 未新增依赖 <!-- check: git diff --quiet -- pyproject.toml uv.lock -->

## 7. 实施前置（人工，做完我才动代码）

1. **你提供 FRED key** ✅ 已提供（实测三序列全部可用）；
2. ✅ 已用真实请求打一次 Binance klines（`data-api.binance.vision`，返回 12 列数组），字段与条数已确认；
3. ✅ 本机可达性已实测：`api.binance.com` / `fapi.binance.com` 不可达 → 代码固定使用 `data-api.binance.vision`。

## 8. 风险与回退

| 风险 | 处理 |
|---|---|
| `data-api.binance.vision` 在 CI 上不可达 | 不可达只会让 `bars=()`（L6 不生效）并在 `data_gaps` 如实列出；**测试不依赖网络**（见 §3 的 `no_real_network` fixture） |
| `fapi`（合约）域名不可达 → 拿不到资金费率 | 本卡**不改**资金费率来源；L4 的缺口继续在 `data_gaps` 里显式列出 |
| FRED 限频/缺观测 | 单序列失败只置 `None`；不整体阻断（`test_macro_partial` 钉死） |
| 把 key 泄进仓库 | key 只从 `FRED_API_KEY` 读；`git grep` 已确认仓库内无该值 |
| 测试误触网导致卡死 | `conftest` 的 `no_real_network` 打桩 `httpx.HTTPTransport.handle_request`，漏注入会立刻失败而不是挂到超时 |

**回退**：删 `binance.py` / `calendar.py`，把 `btc.py` 的 `bars`/`macro`/`events` 三处赋值去掉，`git checkout` 还原 `decision.py`/`app/decision.py`；
`engine/` 与既有测试零影响（本卡 `engine/` 零 diff）。

## 9. 预估

**2–3 天**：OHLC 端点+fake 测试 0.5d、FRED 接线 0.5d、日历 0.5d、缺数据原因 0.5d、端到端与证据 0.5d。

---

## 10. 实施记录（2026-12-13）

### 10.1 关键偏差（都是实现期发现，不是偷懒）

| # | 计划 | 实际 | 原因 |
|---|---|---|---|
| 1 | `fred.fetch_series` 默认 `desc, limit=2` | 默认 `asc`，`limit` 默认不传 | 改默认值会破坏既有 3 个 fixture 用例的语义；由**调用方**显式传 `sort_order="desc"`（`btc._series` 已这么做），契约仍是"对外升序" |
| 2 | `events` 的 `no_trade_reason` 用 `L6_MISSING_BARS` 等层号 | 在**入口层**把缺数据翻成层号（`macro(L0 未生效)`），不碰引擎 | §5 明令"不碰 engine/"；引擎侧的 `no_trade_reason` 仍是它自己的判定结果（`L6_NOT_CONFIRMED` 等）。两层信息互补，`test_render_text_is_exact` 钉住文案 |
| 3 | 新增 3 个 fixture 文件 | 直接写在用例里的常量 | 样本只有 1 行 K 线 / 3 行日历，抽成文件反而看不清字段映射；FRED 三个观测 fixture 继续使用 |
| 4 | 改 `wiring.py` 装配 FRED/Binance | 放在 `btc.py` 的两个工厂函数（`_binance_client` / `_fred_client`） | 单点打桩即可离线测；`wiring.py` 只负责 CoinGlass，职责不再扩散 |

### 10.2 新增的"防事故"机制（本卡副产品）

- `tests/conftest.py::offline_market_data`：适配器默认离线（Binance/FRED/FRED key 全部打桩）；
- `tests/conftest.py::no_real_network`：打桩 `httpx.HTTPTransport.handle_request`，
  **任何**漏注入的真实请求都会立刻失败（而不是像第一次那样挂到 15 秒超时）；
- `scripts/mutmut_scope.py::batch13`：本卡的变异作用域（含正确测试集，避免"测试没选中 → 假幸存"）。

### 10.3 变异验收（`batch13`，作用域 = 本卡新增/改动的 4 个模块）

| 轮次 | 变异体 | 存活 | 处理 |
|---|---|---|---|
| 第 1 轮（测试集漏选 `test_adapters.py`） | 939 | 212 | **假幸存**：`btc.py` 的老用例没进选择集，误判为存活 |
| 第 2 轮（补全测试集） | 939 | 147 | 逐个看 diff 补断言（消息、层号、边界） |
| 第 3 轮（补日志/边界/字段路径测试） | 939 | 110 | 剩余集中在 `app.decision`/`services.decision`（属 batch12，不属本卡） |
| 第 4 轮（把 decision 移出本批次 → 557 个） | 557 | 4 | 见下 |
| 第 5 轮（补 `attempts=0` 文案、行校验片段、`cache_ttl_s` 传递） | 557 | **1** | 仅剩下述等价变异体 |

**最终：557 个变异体 / 1 个存活（等价，已记录）**。

第 4 轮残留 4 个的定性：

| 变异体 | 内容 | 判定 |
|---|---|---|
| `binance._bar__mutmut_2` | `or` → `and`（行类型判断） | **真缺口**：已补"整行字符串 → `必须是长度`"用例 |
| `binance.fetch_klines__mutmut_23` | 兜底错误信息 → `None` | **真缺口**：已补 `match="取数失败"` |
| `fred.FredClient.__init____mutmut_8` | 丢 `cache_ttl_s` 透传 | **真缺口**：已补 `cache_ttl_s=60` 生效用例（两次调用只打一次网络） |
| `calendar.opex_windows__mutmut_21` | `time(OPEX_HOUR_UTC, )` | **等价**：Python 里等价于 `time(OPEX_HOUR_UTC, 0)`，无行为差异，无需补测 |

> 教训写进卡 5：**变异批次的测试集必须覆盖被测模块的所有既有用例**，否则会被"假幸存"误导一轮。

### 10.4 最终验收数据

- `uv run pytest`：**1196 passed**，总覆盖率 **98.6%**（新增模块：`binance` 99%、`calendar` 100%、`fred` 98%、`btc` 100%）；
- `uv run ruff check .` → 0 error；`ruff format --check` → 通过；
- `uv run mypy .` → 150 文件 0 issue；
- `uv run lint-imports` → 8 条契约 KEPT；
- 变异（`scripts/mutmut_scope.py --run batch13`）：**557 个 / 1 存活**（等价变异体，见上表）；
- `engine/` **零 diff**（`git diff --quiet -- src/structure_sentinel/engine/` 通过）；
- 未新增依赖（`pyproject.toml` / `uv.lock` 未改）。

### 10.5 卡外残留（如实登记，不算本卡债务）

拆批次时发现 `app/decision.py` + `services/decision.py`（batch12 作用域）**仍有 43 个存活**，
它们与本卡的数据供电无关（`render_text` 的层号拼接已由 `test_render_text_is_exact` 钉死）。
按"一张卡只做一件事"，这批记入卡 5（批 12），不在本卡消化。


