# 卡 9-48 · 金属最后两路真源：CFTC 净多（`cftc.example.test`）+ ETF 流向（`etf.example.test`）

- **状态**：📝 待批准 → **已拍板待开工**（2026-12-25 用户：**ETF 走 A**（复用 9-10 `etf_flows_data` 客户端）、
  **银源走 B**（沪银 `AG0` + 汇率换算）；并按卡 9-50 §7.3 **并入原油**：Yahoo `CL=F` 日线 + CFTC `CL` + ETF `USO`）
  → **✅ 已实现**（2026-12-25：CFTC Socrata / ETF CSV / Yahoo 三个真源 + 银 B + 原油注册；真网读数见 §7.1）
- **前置**：9-47（金属报价源换 Binance 现货，**报价这环已通**）、4-6（金属适配器本体）
- **预估**：1–1.5d（含两处真源选型拍板）

## 0. 背景（2026-12-25 卡 9-47 真网复跑）

卡 9-47 把 gold 的**报价**换成了 Binance 现货（真网 200：`PAXGUSDT` `last=3609.59`），
但 `watchlist_report --instruments gold` 里 gold **仍然 ERROR**，报错点换了人：

```
决策失败（gold）：网络请求失败：[SSL: UNEXPECTED_EOF_WHILE_READING] EOF occurred in violation of protocol
```

拆开看（9-47 §7.2 读数）：

| 数据源 | 常量 | 域名 | 本机结果 |
|---|---|---|---|
| 报价（9-47 已修） | `metal.METAL_QUOTE_SYMBOLS` | `data-api.binance.vision` | **200（通）** |
| CFTC 净多 | `services/sources/cftc.py::DEFAULT_BASE_URL` | `https://cftc.example.test` | SSL EOF（**占位域名**） |
| ETF 流向 | `services/sources/etf_flow.py::DEFAULT_BASE_URL` | `https://etf.example.test` | handshake timeout（**占位域名**） |

两者都是卡 4-6 立项时的**占位域**（单测走 fixture，故一直绿）⇒ 只要这两路不通，`gold` 恒 ERROR，
L3 燃料与 L4 资金面也永远缺两路（`_quality` 只有 1/3）。

## 1. 目标

1. **CFTC 净多 → 真源**：CFTC 官方 COT 报告（周度，公开 CSV / `publicreporting.cftcgov`），
   映射成 `CftcClient.fetch()` 现有返回形状（`net_long` / `net_long_change` / `top_share`）；
   **必须保留「周度」这个口径**（周末发布，`net_long_change` = 本周 − 上周）；
2. **ETF 流向 → 真源**：黄金 ETF（GLD）净流向。候选（**待拍板 D2**）：
   - A：`services/sources/etf_flows_data.py`（**9-10 已有客户端**，`isaergun/etf-flows-data` CSV 真源）；
   - B：`services/etf_shares.py` + `sources/stockanalysis.py`（**8-17 已有份额快照**）→ `Δshares × price`；
   - C：继续留占位（**不推荐**：gold 仍恒 ERROR）；
3. **银（xag）的银源**：卡 9-47 D4 三个选项（A 保留 ERROR / B 沪银 `AG0` + 汇率 / C SLV 代理）仍待拍板，
   本卡**可顺带一起拍**（同一族的「真源 vs 缺口」决策）；
4. 不做：不改引擎/阈值/闸门；不改 `metal.py` 的报价链（9-47 已冻结）；不加新依赖。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/sources/cftc.py`：占位域 → CFTC 官方 COT 端点（Socrata 两期 + 周度差分）
- [ ] `src/structure_sentinel/services/sources/etf_flow.py`：接 9-10 `etf_flows_data`（CSV + 进程内共享缓存）
- [ ] `src/structure_sentinel/services/sources/yahoo.py`（新）：外盘期货日线（`CL=F`）
- [ ] `src/structure_sentinel/services/adapters/metal.py`：银 B（沪银 `AG0` × FRED `DEXCHUS`）、原油（Yahoo）、
      每手规模表、ETF 腿可选（D7 修订）
- [ ] `src/structure_sentinel/services/adapters/__init__.py` + `services/universe.py`：注册 `crude_oil`（52 → 53）
- [ ] `tests/test_sources_cftc.py`（新）/ `tests/test_sources_etf_flow.py`（新）/ `tests/test_sources_yahoo.py`（新）
- [ ] 文档：本卡 + 证据 + README + 样例 `docs/reports/card-9-48-metal-sources-sample.md`（真网三行）

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] 不改 `engine/**`、`services/evidence.py`、`services/thresholds.py`、`execution/risk_gate.py`
- [ ] 不改 `metal.METAL_QUOTE_SYMBOLS` / `_quote_from_klines` / `METAL_CONTRACT_SPECS`（9-47 已冻结）
- [ ] 不把 CFTC / ETF 失败降级成 `None`（**D1：不猜数据**；缺就是缺，仍 ERROR）
- [ ] 不加新依赖、不改 `pyproject.toml` / `uv.lock`

## 4. 裁决 (Constraints)

- **D1｜不猜数据**：取不到就抛 `DataSourceError`（与现在一致）；只用**官方或已核实可达**的源；
- **D2｜ETF 流向选型待拍板**：见 §1-2 的 A/B/C（9-10 / 8-17 都有现成客户端，优先复用而不是新写一个）；
- **D3｜周度口径必须显式**：COT 是周报，`net_long_change` 必须写清「相对上周」，不许当日环比糊过去；
- **D4｜诚实标注**：`quote` 之外的两路也把来源写进 `notes`（如 `cftc=cot`、`etf_flow=etf_flows_data`）；
- **D5｜银源 = B（已拍板 2026-12-25）**：上期所沪银 `AG0`（CNY/kg）+ **汇率换算** → 折成 USD/oz 与
  `XAGUSD` 同量纲（1 kg = 32.1507 troy oz）。汇率源优先 **FRED `DEXCHUS`**（CNY per USD，日频，已有客户端 + 9-49 共享缓存），
  取不到就照 D1 报错（不猜汇率）；
- **D6｜ETF 流向 = A（已拍板 2026-12-25）**：复用卡 9-10 的 `services/sources/etf_flows_data.py` 客户端
  （`isaergun/etf-flows-data` CSV），把它翻成 `EtfFlowClient.fetch()` 现有形状（`net_flow_usd`），
  占位域名 `etf.example.test` 退役；
- **D7｜并入原油（卡 9-50 §7.3）**：`crude_oil` 走同一套外部源 —— 报价 Yahoo `CL=F` 日线、
  CFTC `CL`（NYMEX WTI）、ETF `USO`；合约规格表按 NYMEX CL（1000 桶/手、tick 0.01 美元/桶）逐条注明来源。
- **D8｜`top_share` 不映射（2026-12-25 勘察新增）**：真源 CFTC 的 `conc_net_le_4_tdr_*`（前 4 名集中度，实测
  13–38%）与 4-6 的 `top_share`（0–1，≥0.6 才 HIGH）不是同一个量纲 ⇒ **不产出这个键**（D1 不猜），
  金属 zone 的 `quality` 由 HIGH 落回中性 `MEDIUM`（既有断言按此同步，卡里写明是口径修正不是削弱断言）。

## 5. 验收标准 (Acceptance Criteria)

- [x] gold/xag/crude_oil 真网一行不再 ERROR <!-- check: uv run pytest tests/test_adapters_metal.py -q --no-cov -k "binance_spot or xag_quote or crude_oil_is_registered" -->
- [x] CFTC 周度口径（`net_long_change` = 本周 − 上周）<!-- check: uv run pytest tests/test_sources_cftc.py -q --no-cov -k parsed_section -->
- [x] 取不到就报错、不降级成 None <!-- check: uv run pytest tests/test_sources_cftc.py tests/test_sources_etf_flow.py -q --no-cov -k "missing" -->
- [x] 引擎 / 阈值 / 闸门 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/services/evidence.py src/structure_sentinel/services/thresholds.py src/structure_sentinel/execution/risk_gate.py pyproject.toml uv.lock -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->

## 6. 回退方案

两路真源各自独立：哪一路不可用就退回该路的占位实现（`gold` 回到 ERROR，不产生假数据）。

## 7. 读数（实现期回填）

### 7.0 开工前勘察（2026-12-25，本轮只做勘察与拍板记录，代码未落）

**① CFTC Socrata**（`publicreporting.cftc.gov/resource/6dca-aqww.json`，COT · Futures Only）：

| 合约 | `cftc_contract_market_code` | 最新报告日 | `noncomm_positions_long_all` / `short_all` | 净多（手） |
|---|---|---|---|---|
| COMEX 黄金 `GC` | `088691` | 2026-12-21 | 219,516 / 49,703 | **169,813** |
| COMEX 白银 `SI` | `084691` | 2026-12-21 | 32,444 / 20,607 | **11,837** |
| NYMEX WTI `CL` | `067651` | 2026-12-21 | 282,012 / 251,973 | **30,039** |

- 字段：`report_date_as_yyyy_mm_dd`、`open_interest_all`、`noncomm_positions_long_all/short_all`（字符串型数值）；
  取最近 2 期（12-21 与 12-16）→ `net_long_change` = 本期净多 − 上期净多（D3）；
- **架构注意**：响应是**数组** ⇒ 走 `get_json_value`（`HttpValueTransport`），不是 `get_json`；
- 实测 flake：gold 那次 `SSL: UNEXPECTED_EOF_WHILE_READING`（银/原油同刻 200）⇒ 客户端必须带 `attempts` 重试；
- **`top_share` 不映射**（新增 D8）：`conc_net_le_4_tdr_long_all` 实测 13.2 / 13.4 / 20.7（%）——
  与 4-6 的「席位集中度」（0–1，≥0.6 才 HIGH）**不是同一个量纲** ⇒ 不写这个键，
  适配器 `seat_zone(concentration=None)` 走中性 `MEDIUM`（如实反映「拿不到集中度」，D1）。

**② ETF 流向 = A**（9-10 `etf_flows_data`）：`etf_flows.csv`（`date,ticker,flow_usd`）**全 ticker 一张表** ⇒
必须加**进程内共享缓存**（同 9-49 FRED 的做法），否则 53 个品种各拉一遍整表；
传输要 `get_text`（`HttpxTransport` 有）。

**③ 银 B + 原油（D7）**：新浪 `AG0` 2026-12-24 收 **10,136 元/kg**；FRED `DEXCHUS` = **6.703**（CNY/USD）
⇒ 折算 ≈ `10136 / 32.1507 / 6.703 ≈ 47.0 USD/oz`；Yahoo `CL=F` 最近 4 根日线可取（`chart.result[0].timestamp`
+ `indicators.quote[0].{open,high,low,close,volume}`）。

**④ 本轮为何未落代码（如实记录）**：CFTC / ETF 换真源是**响应形状变更**（JSON 对象 → Socrata 数组 / CSV 文本），
牵动 `test_adapters_metal.py`（~30 处）、`test_adapters_internals.py`（~15）、`test_adapters_us_stock.py`（~25）、
`test_sources_clients.py`（3）共 **≈70 处测试 + 3 个 fixture**，另需新写 Yahoo 客户端与 `crude_oil` 的参数/规格/注册。
一轮内做完风险过高 ⇒ **已把改动回滚，仓库保持绿灯**（242 passed），留下一轮按下面清单开工。

**⑤ 下一轮实施清单（照单做）**：
1. `cftc.py`：`CONTRACT_CODES{GC/SI/CL}`、Socrata 两期查询（`get_json_value` + `attempts` 重试）、
   输出 `net_long / net_long_change / open_interest / report_date / source`（**无 top_share**）；
2. `etf_flow.py`：接 9-10 `EtfFlowsDataClient`（`get_text`）+ 共享 TTL 缓存(`reset_cache`) → `net_flow_usd`；
3. `metal.py`：`xag` 走「新浪 AG0 × FRED DEXCHUS → USD/oz」（`source=sina:AG0+fred:DEXCHUS`）；
4. 新增 `services/sources/yahoo.py`（chart API 日线）+ `crude_oil` 注册（Yahoo `CL=F` / CFTC `CL` / ETF `USO` /
   规格按 NYMEX CL 1000 桶/手、tick 0.01）+ `universe.py` 52→53 + `test_instrument_params_snapshot` 金标；
5. 同步测试：3 个 fixture（CFTC 数组 / ETF CSV）+ 上述 ≈70 处断言（zone 质量 HIGH→MEDIUM）；
   `conftest` 加 `etf_flow.reset_cache()`；
6. 真网读数：`gold`/`xag`（+`crude_oil`）不再 ERROR；一轮 52/53 品种；证据 + README 行转 ✅。

### 7.1 实现期真网读数（2026-12-25，本机）

| 源 | 真网结果 |
|---|---|
| **CFTC Socrata** | GC 报告日 2026-12-21：净多 **169,813**（环比 **+1,256**）、总持仓 370,718；SI：净多 **11,837**（**−1,690**）、113,162；CL：净多 **30,039**（**+1,215**）、1,826,935 |
| **ETF（9-10 CSV）** | GLD 2026-03-31 **−513,287,988.28**；SLV 2026-05-15 **+145,582,493.59**；**USO 不在表里**（全表 51 只 ticker，无 USO/DBO/BNO，最接近的 XLE 是能源股） |
| **Yahoo `CL=F`** | 2026-12-24：收 **80.93**（开 81.18 / 高 81.43 / 低 80.24 / 量 190,959） |
| **FRED `DEXCHUS`** | **6.703**（CNY/USD）→ 沪银 10,136 元/kg ÷ 32.1507 ÷ 6.703 ≈ **47.0 USD/oz** |

`watchlist_report --instruments gold,xag,crude_oil`（真网一轮）：

| 品种 | 改前 | 改后 |
|---|---|---|
| gold | **ERROR**（`cftc.example.test` / `etf.example.test` 不可达） | **NO_TRADE**（`L3_NO_DIRECTIONAL_BIAS`，闸门 APPROVE） |
| xag | **ERROR**（exchange 三级全失败） | **NO_TRADE**（同上） |
| crude_oil | 不在范围 | **NO_TRADE**（同上；完整度按已配置两条腿算 → 不再 `DATA_QUALITY_BELOW_GATE`） |

**实现期两处口径修订**（都写进代码注释与本表）：

1. **ETF 腿可选（D7 修订）**：原油的 ETF（USO）在真源里**不存在** ⇒
   `ETF_SYMBOLS` 只配 `gold/xag`；没配 ETF 代码的品种该腿留空（`etf_gold_flow=None`），
   `_sources_for()` 让「完整度」只按**已配置的腿**算（原油 2/2=1.0，否则 2/3<0.80 会被质量闸门挡成
   `DATA_QUALITY_BELOW_GATE`）。**不是**给空值填 0 —— 字段仍是 `None`，只是不再把「本来没配的腿」算成缺失。
2. **ETF 空值行要丢**：真表 6,509 行里有几百行形如 `2026-01-13,AGG,`（flow 为空），
   9-10 的严格解析器会**整表** `DataSourceError` ⇒ `etf_flow.drop_blank_flows()` 只丢「流量列为空」的行
   （列数不对仍然报错、不静默）。9-10 的解析器本身**未改**。

**仍未打通（与 9-47 同，属结构缺口不是本卡范围）**：`macro` / `state` / `bars` / `events` / `fragility`
五种层输入金属与原油都还没有接线（金属没有宏观口径、日线也没接进 watchlist）⇒ 三行仍是 NO_TRADE。

**遗留（另开小卡）**：watchlist 行的 `notes` 列对金属为空（`MetalAdapter.notes()` 在探针里返回
`bars_source=…`，但 `run_decision` 的 `_adapter_notes()` 没取到 —— 怀疑 9-46 的可选协议在金属这条路径上
被实例重建绕开）⇒ 待查，不影响判定的正确性，只影响「本轮用了哪个源」的可观测性。

## 8. 修订记录

- 2026-12-25 立项（由卡 9-47 §7.2 的真网复跑结论派生：报价已通，卡在 CFTC/ETF 两个占位域名）。
- 2026-12-25 拍板（用户）：**ETF 走 A**（9-10 `etf_flows_data` 客户端）、**银源走 B**（沪银 `AG0` + 汇率，
  汇率优先 FRED `DEXCHUS`）；并按卡 9-50 §7.3 **并入原油**（Yahoo `CL=F` + CFTC `CL` + ETF `USO`）
  ⇒ 见 D5 / D6 / D7。开工时把 `crude_oil` 一并注册（`COMMODITY_*`? 不：原油走的是**外盘口径**，
  注册到 `metal.py` 同族的外部源适配器更合适，见开工时的修订）。
- 2026-12-25 开工勘察（用户「就按这顺序做 9-48」）：源全部探通（CFTC Socrata 三合约 / FRED DEXCHUS /
  新浪 AG0 / Yahoo `CL=F`），**新增 D8（`top_share` 不映射）**；发现改动是响应形状变更、牵动 ≈70 处测试
  ⇒ 本轮**回滚代码保住绿灯**，勘察结论 + 实施清单见 §7.0，下一轮按单施工。
- 2026-12-25 实现期修订（用户「按照建议做 9-48」，第二轮按 §7.0 ⑤ 的清单落地）：
  1. **D7 修订**：真源数据集里**没有** USO/DBO/BNO ⇒ 原油的 ETF 腿不配（留空 `None`），
     `_sources_for()` 让完整度只按**已配置的腿**算（否则 2/3<0.80 被质量闸门挡死）；
  2. **ETF 空值行**：真表有 `2026-01-13,AGG,` 这类空值行 ⇒ 适配层 `drop_blank_flows()` 丢空行
     （9-10 的严格解析器不改；列数不对仍然报错）；
  3. 客户端端口按 8-5/9-13 的既有手法分层：`CftcClient` 吃 `HttpValueTransport`（数组）、
     `EtfFlowClient` 吃 `HttpTextTransport`（CSV），各自包一层 `{rows/text: …}` 以复用基类的重试与缓存；
  4. 契约回归面：`test_adapters_metal.py` / `test_adapters_internals.py` / `test_adapters_us_stock.py` /
     `test_sources_clients.py` / `test_adapters.py`（注册表 90 → 91）同步；2 个旧 fixture 退役。
