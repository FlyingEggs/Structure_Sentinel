# 卡 7-2 · 免费补 L4 资金验证（+ L3 燃料代理）

- **状态**：✅ 已完成（Phase 1 = PR #7、Phase 2 = PR #8 均已合并）
- **前置**：7-1（数据供电，✅）、4-4（L9/L10）、4-8（L0）
- **业务动机**：`--plan` 的 `data_gaps` 现在只剩 **`capital`**（卡 7-1 后 5 项 → 1 项）。
  原因是 L4 需要的资金数据只有 CoinGlass 付费档能给（实测免费 key 全部 `Upgrade plan`）。
  本卡用**免费源**把 L4 打通，让"还债 vs 建仓"这条判定真正有数据。

## 0. 实测证据（本机两轮探针，2026-12-13）

### 0.1 L4 候选源可达性（第一轮，10 个端点）

| 端点 | 结果 | 关键字段 |
|---|---|---|
| `fapi.binance.com/fapi/v1/premiumIndex` | ✅ 200（2.8s） | `lastFundingRate`、`markPrice`、`indexPrice` |
| `fapi.binance.com/fapi/v1/openInterest` | ✅ 200（3.2s） | `openInterest`（币数） |
| `fapi.binance.com/futures/data/openInterestHist` | ✅ 200（1.9s） | `sumOpenInterestValue`（**USD 名义额**）、`timestamp` |
| `fapi.binance.com/futures/data/takerlongshortRatio` | ✅ 200（1.2s） | `buyVol`、`sellVol`、`buySellRatio`（**CVD 代理**） |
| `fapi.binance.com/futures/data/globalLongShortAccountRatio` | ✅ 200（1.3s） | `longShortRatio`、`longAccount`、`shortAccount` |
| `fapi.binance.com/futures/data/topLongShortPositionRatio` | ✅ 200（1.0s） | 大户持仓多空比 |
| `api.bybit.com/v5/market/tickers?category=linear` | ✅ 200（2.5s） | `fundingRate` + `openInterest`（**一次拿齐**） |
| `api.bybit.com/v5/market/funding/history` | ✅ 200（1.5s） | 历史费率（**交叉校验备源**） |
| `api.coingecko.com/api/v3/derivatives` | ✅ 200（1.0s，无 key） | 100 条跨所合约的 `funding_rate`/`open_interest` |
| `api.okx.com/api/v5/public/funding-rate` | ✅ 200（1.0s） | `fundingRate`（第三备源） |

> **重要更正**：`docs/architecture.md` 与卡 7-1 曾写「`fapi.binance.com` 本机不可达」——
> 今天复测**可达**（`premiumIndex` / `openInterest` / 4 个 `futures/data/*` 全部 200）。
> 卡内顺手修正该文档，避免后来人被误导。
> `data-api.binance.vision/fapi/*` 确认 404（该域名只有现货），**不可用**。

### 0.2 L4 四个输入里，免费能拿到什么

`FundingFlowSnapshot` 现有字段 vs 免费源：

| 字段 | 免费源 | 结论 |
|---|---|---|
| `funding_rate` | `premiumIndex.lastFundingRate` | ✅ 直取 |
| `cvd` | `takerlongshortRatio` 的 `Σ(buyVol − sellVol)` | ⚠️ **代理**（主动买卖差，非逐笔 CVD） |
| `short_liquidation_share` | 无（强平数据只有 CoinGlass/交易所私有） | ❌ **必须 Optional 化** |
| `etf_net_flow_usd` / `positive_days` | 无免费源（Farside 需爬网页，脆弱） | ❌ **必须 Optional 化** |

额外可得的**新信号**（模型里目前没有）：`open_interest_usd`、`oi_change_pct`、
`global_long_short_ratio`、`top_long_short_ratio`。

### 0.3 L3 燃料结构：必须换口径

CoinGlass 清算热图（免费档）**不可用**。免费替代是**成交密集区（volume profile）**：
用 Binance 现货 K 线（已通，卡 7-1 接入）按 `(high+low+close)/3` 分桶累加 `volume`，
得到"价格 → 成交额"分布，再取现价上下的最近密集带作为燃料。

> 口径差异必须写死：清算热图 = **待爆仓的强制平仓量**；成交密集区 = **已成交的换手量**。
> 二者都表达"价格上的阻力/支撑厚度"，但**不是同一个东西**——所以代理结果一律
> `source="volume_profile"`、`quality="MEDIUM"`（引擎按 `FUEL_QUALITY_WEIGHT["MEDIUM"]=0.7` 折算）。

## 1. 目标 (Objective)

分两阶段，**一次批准、两个 PR**（每阶段独立可回退）：

- **Phase 1（L4）**：新增免费合约数据源 → 填 `EngineInput.capital` → `data_gaps` 里 `capital` 消失；
  缺失字段（强平占比 / ETF）**显式 Optional**，判定层遇到缺数据**降级为 `conflict` 并说明缺什么**（不许假装满足）。
- **Phase 2（L3）**：新增 `volume_profile` 代理 → 填 `EngineInput.market.zones`（带 `quality=MEDIUM` / `source`），
  并加 `fuel_source: "snapshot" | "volume_profile" | "coinglass"` 开关（默认 `snapshot`，行为不变）。

## 2. 修改范围 (In-Scope)

### Phase 1（L4，先做）

- 新增 `src/structure_sentinel/services/sources/binance_futures.py`
  - `funding_rate(symbol)` / `open_interest(symbol)` / `taker_buy_sell(symbol, periods)` /
    `long_short(symbol)` 四个取数，共用 `JsonTransport`（K 线那套，返回数组也能吃）
  - 所有字段**严格解析**：缺字段/非数值 → `DataSourceError`（带字段路径），**禁止填 0**
- 修改 `src/structure_sentinel/models/market.py`：`FundingFlowSnapshot` 四个字段 Optional 化 +
  新增 `open_interest_usd` / `open_interest_change_pct` / `long_short_ratio` / `taker_buy_sell_ratio`
- 修改 `src/structure_sentinel/services/funding_flow.py`：缺字段时**降级**
  （`conflict` + "缺 X，无法定性"），并新增 OI/多空比进 `reasons`（Phase 1 **不改判定规则**，只补事实）
- 修改 `src/structure_sentinel/services/adapters/btc.py`：`fetch_engine_input()` 填 `capital`
  （任一子源失败只让该字段为 None，不整体失败；`ets`/强平直接置 None 并在 reasoning 留痕）
- 修改 `src/structure_sentinel/services/sources/binance.py`：`JsonTransport` 复用点（如需公开）
- 修改 `data/instruments/btc.json`（如需新增参数键）+ `params_io.py`（新键白名单）
- 新增 `tests/test_sources_binance_futures.py`、扩充 `tests/test_funding_flow.py` / `tests/test_adapters_market_data.py`
- 新增 `tests/fixtures/binance_funding.json`、`binance_oi_hist.json`、`binance_taker_ratio.json`

### Phase 2（L3，Phase 1 合并后再做）

- 新增 `src/structure_sentinel/services/sources/volume_profile.py`：K 线 → 价格分桶 → `LiquidationZone` 列表
  （`bins`、`lookback_bars` 可配；不足 `bins` 根时返回空而不是硬造）
- 修改 `btc.py`：`fuel_source` 开关决定 zones 来源（默认 `snapshot` 不变）
- 修改 `models/contracts.py`（`InstrumentParams.fuel_source`）+ `params_io.py` + `btc.json`
- 新增 `tests/test_sources_volume_profile.py`

## 3. 非任务范围 (Out-of-Scope) —— 绝对不要碰

- **不动 `engine/`**（L4/L3 的判定规则一行不改；本卡只供数）
- 不实现"强平占比"与"ETF 净流入"的任何**猜测/代理**（拿不到就 Optional，不许编）
- 不引入第三方数据 SDK（只用 `httpx` + 标准库；不新增依赖）
- 不改 CoinGlass 既有分支（付费 key 仍可用，`fuel_source="coinglass"` 保留）
- 不做美股/黄金/商品的 L4（同一模板，留给后续卡）
- 不做定时调度/缓存持久化（沿用 `DataSourceBase` 的进程内 TTL 缓存）

## 4. 实现约束 (Constraints)

1. **缺失即 Optional，缺就降级**：`classify_flow` 不许把"没数据"当成"不满足"或"满足"——
   缺 `short_liquidation_share` 或 `etf_*` 时一律返回 `conflict`，且 reasons 里写明缺哪个字段。
2. **代理必须自报家门**：`taker` 算出来的差值叫 `cvd_proxy`（进 reasoning 时标注代理），
   `volume_profile` 出的 zone 必须 `source="volume_profile"`、`quality="MEDIUM"`。
3. **单源失败不整体失败**：funding 挂、OI 在 → `cvd`/`oi` 照常，`funding_rate` 为 None
   （下游 `classify_flow` 只按"缺 X"降级，不抛错）。
4. **限频**：Binance 合约 `fapi` 与 `futures/data/*` 权重不同（后者的 limit 上限 500、权重更高）；
   本卡只取 `limit<=5` 的窗口，并复用 `DataSourceBase` 的 3 次重试 + 进程内 TTL 30s 缓存。
5. **不伪造历史**：`oi_change_pct` 必须来自**两个时间点**（`openInterestHist` limit=2），
   只有 1 个点时返回 None（不许拿 0 当"没变化"）。

## 5. 验收标准 (Acceptance Criteria)

### Phase 1（L4）

- [x] `funding_rate` 走 `premiumIndex.lastFundingRate`，字段名与符号口径正确 <!-- check: uv run pytest tests/test_sources_binance_futures.py -q --no-cov -k funding -->
- [x] `cvd` 代理 = `Σ(buyVol − sellVol)`，且注明是代理 <!-- check: uv run pytest tests/test_sources_binance_futures.py -q --no-cov -k taker -->
- [x] `oi_change_pct` 由两个时间点算出；只有 1 个点时返回 None <!-- check: uv run pytest tests/test_sources_binance_futures.py -q --no-cov -k open_interest -->
- [x] 缺字段/非数值 → `DataSourceError` 带字段路径（不填 0） <!-- check: uv run pytest tests/test_sources_binance_futures.py -q --no-cov -k rejects -->
- [x] 缺失 `short_liquidation_share` / `etf_*` 时 `classify_flow` 降级为 `conflict` 并说明缺什么 <!-- check: uv run pytest tests/test_funding_flow.py -q --no-cov -k degrade -->
- [x] 适配器填出 `market.funding` 后 `data_gaps` **不含 `capital`** <!-- check: uv run pytest tests/test_adapters_market_data.py -q --no-cov -k capital -->
- [x] 单源失败不整体失败（funding 挂、OI 在） <!-- check: uv run pytest tests/test_adapters_market_data.py -q --no-cov -k partial -->
- [x] 全量测试 / 类型 / Lint / 契约全绿 <!-- check: uv run pytest -q -->

### Phase 2（L3，Phase 1 合并后）

- [x] volume profile 分桶口径正确（含边界与不足根数时返回空） <!-- check: uv run pytest tests/test_sources_volume_profile.py -q --no-cov -->
- [x] 代理 zone 带 `source="volume_profile"`、`quality="MEDIUM"` <!-- check: uv run pytest tests/test_adapters_market_data.py -q --no-cov -k fuel_source -->
- [x] `fuel_source` 开关默认 `snapshot`（不改变既有行为） <!-- check: uv run pytest tests/test_instrument_params_io.py -q --no-cov -k fuel_source -->

## 6. 状态机

| 状态 | 允许进入的条件 | 禁止 |
|---|---|---|
| 📝 待批准 | 本文件存在 | 写业务代码 |
| 🚧 进行中 | 批准后 | 声称完成 |
| ✅ 已完成 | `card_check.py` 13+ 项全 PASS + 证据已提交 | 文字结账 |

## 7. 风险与回退

| 风险 | 处理 |
|---|---|
| `fapi` 在本机是**间歇性可达**（今天通、卡 7-1 时不通） | 所有取数走 `DataSourceBase`（3 次重试）；失败只让对应字段 None，`data_gaps` 会说明；不允许"看起来成功" |
| Bybit/OKX 作为备源引入复杂度 | Phase 1 **只做 Binance**；Bybit 仅写进文档"备选路线"，不实现 |
| `classify_flow` 常出 `conflict`（因缺 ETF/强平） | 这是**诚实结果**：宁可说"无法定性"，也不拿 0 冒充"无流入"；reasons 会写明缺哪个字段 |
| volume profile 被误当成"清算热图" | `source`/`quality` 双标注 + `docs/config_reference.md` 写清口径差异 + reasoning 留痕 |

## 8. 实施记录（Phase 1 / 2026-12-14）

### 8.1 落地清单

| 项 | 文件 | 结果 |
|---|---|---|
| 合约数据源 | `services/sources/binance_futures.py`（新增） | funding / OI（USD）/ taker 买卖差 / 多空比；坏字段报结构化路径、禁填 0 |
| 重试复用 | `services/sources/binance.py` | 抽出 `fetch_json()`（数组也能吃），K 线与合约共用一处重试 |
| 模型 Optional 化 | `models/market.py` | 强平占比 / ETF 净流入 / 连正天数 → `| None`；新增 OI、OI 变化、多空比、taker 买卖比、`cvd_proxy` |
| 判定降级 | `services/funding_flow.py` | 五项不齐 → `conflict` + "缺 X，无法定性"；`_Inputs`/`_Checks` 打包消除长参数 |
| 适配器接线 | `services/adapters/btc.py` | `fetch_engine_input()` 用合约源覆盖 `market.funding`；单源失败只让该字段 None，全线失败退回快照 |
| 缺口口径 | `services/decision.py` + `app/decision.py` | `data_gaps(..., asset_class=...)`：加密看 `market.funding`，其它看 `capital` |
| 测试 | 新增 `test_sources_binance_futures.py`（27 例）；扩充 `test_funding_flow.py`（+5）、`test_adapters_market_data.py`（+4）、`test_decision.py`（+1，改 3） | 1233 passed |
| 文档 | `docs/architecture.md`（fapi 可达 + L4 输入口径）、`docs/config_reference.md` §11.6 | — |

### 8.2 与卡 §2 的偏差（都是实现期发现，不是偷懒）

| # | 计划 | 实际 | 原因 |
|---|---|---|---|
| 1 | 「填 `EngineInput.capital`」 | 填 **`market.funding`** | 引擎 L4 读的是 `inp.market.funding`；`capital`（`CapitalFlow`）是 GEX 类品种的口径。`data_gaps` 因此改成**按 `asset_class` 取源**，gap 名仍叫 `capital` |
| 2 | 新增 3 个 fixture JSON | 用内联常量 | 样本只有 2~3 行，内联更容易看清字段映射；与卡 7-1 的处理一致 |
| 3 | 「新增参数键」 | 未新增 | Phase 1 不需要调参：端点与窗口都是常量（`OI_WINDOW=2`、`TAKER_WINDOW=5`） |
| 4 | 「降级文案」 | 拆成 `_extra_raw()`（裸文案）+ 调用方统一加前缀 | 变异加固时新测试抓到前缀被加两次（见 §8.4） |

### 8.3 顺手修掉的第三个"日期依赖假测试"

`test_waived_thread_prints_waived` 原来把豁免到期日写成硬编码 `date(2026, 12, 13)`，
而 `pr_review_check.main()` 内部读 `date.today()` —— **跨零点就直接红**（本卡现场踩到，本地时间已是 12-14）。
改为 `FAR_FUTURE = date(2099, 12, 31)`，测试与墙上时钟解耦。

### 8.4 变异加固（`batch15`）现场抓到的真 bug

`_available_facts()` 原本对 `_extra_raw()` 的结果**再加一次** `已有数据：` 前缀，
而 `_extra_raw()` 自己也加了 —— 于是 OI / 多空比 / taker 三行变成
`已有数据：已有数据：持仓量 …`。这是 8.1 表里"降级文案"那条的**真缺陷**，
被新写的 `test_each_available_fact_is_rendered` 抓到。

修法（改实现，不改测试）：`_extra_raw()` 只产**裸文案**，前缀由调用方统一加一次；
`_extra_facts()` 与 `_available_facts()` 都走 `tuple(f"已有数据：{fact}。")`。
`test_no_fact_is_rendered_when_absent` 进一步钉死"没数据就不许出现该行"。

`scripts/mutmut_scope.py` 新增 `batch15`（`binance_futures.py` + `funding_flow.py`，
带 4 个测试文件），`DEFAULT_BATCHES` 不含它（已清零的批次不占夜间额度）。

### 8.5 验收数据（本地，2026-12-14，网络恢复后重跑）

| 门禁 | 结果 |
|---|---|
| `uv run pytest -q` | **1332 passed**，覆盖率 **99.01%**（阈值 97%） |
| `uv run ruff check .` | All checks passed（0 error） |
| `uv run ruff format --check .` | 206 files already formatted |
| `uv run mypy .` | Success: no issues found in 159 source files |
| `uv run lint-imports` | Contracts: **11 kept, 0 broken** |
| `batch15` 变异 | **survived=0**（强平/费率/CVD/OI/多空比/taker 六类断言全杀） |
| 引擎零改动 | `git diff --quiet -- src/structure_sentinel/engine/` 通过 |

证据：`docs/evidence/card-7-2-l4-funding-free-sources.md`（脚本生成，Phase 1 每条验收项的退出码与输出指纹）。

### 8.6 Phase 2（L3 成交密集区代理）落地清单

| 项 | 文件 | 结果 |
|---|---|---|
| 分桶模块 | `services/sources/volume_profile.py`（新增） | 典型价 = (high+low+close)/3；桶内累加**成交额** = 量 × 典型价；桶中心 > 现价 → `short`，否则 `long`；每个 zone 自报 `source="volume_profile"`、`quality="MEDIUM"` |
| 数据不足 | 同上 | 可用 K 线 < `bins`、价格区间退化、缺 `high`/`low`、`volume<=0` → 一律**不硬造**（跳过或返回空） |
| 参数 | `models/contracts.py` + `models/market.py` | `InstrumentParams.fuel_source/fuel_bins/fuel_lookback_bars`；`FuelSource` 等常量下沉到 `models/market.py`（避免 panel → sources 反向依赖） |
| 校验 | `services/adapters/params_io.py` | `fuel_source` 进 `_CHOICES`；`fuel_bins ∈ (1,500]`、`fuel_lookback_bars ∈ (1,1000]` |
| 接线 | `services/adapters/btc.py` | `_zones()` 用 `match` 分派：只有 `volume_profile` 换代理；K 线 limit 追加 `max(…, fuel_lookback_bars)`；空结果记 warning，成功记 info **留痕**（"不是清算热图"） |
| 渲染口径 | `services/panel.py` | 最近燃料标题按 `zone.source` 改口：代理显示"成交密集带"，不再谎称"清算区" |
| 配置 | `data/instruments/btc.json` + `tests/test_instrument_params_snapshot.py` | 三个新键显式写入（等于代码默认值），金标同步 |
| 测试 | 新增 `test_sources_volume_profile.py`（17 例）；扩充 `test_adapters_market_data.py`（+6）、`test_instrument_params_io.py`（+15）、`test_panel.py`（+1） | — |
| 文档 | `docs/config_reference.md` §3.1 | 写死"清算热图 = 待爆仓量 / 成交密集区 = 已成交换手量"，以及代理的 `side` 只是方向标签 |

### 8.7 Phase 2 与卡 §2 的偏差

| # | 计划 | 实际 | 原因 |
|---|---|---|---|
| 1 | §2 只列了 `fuel_source` 一个参数键 | 另加 `fuel_bins` / `fuel_lookback_bars` | §7 风险表要求"分桶参数进 `btc.json`（可调、可审计）"，否则就是拍脑袋的魔数 |
| 2 | §2 未提渲染层 | 改 `services/panel.py` 的标题 | 代理 zone 若继续渲染成"上方最近空单清算区"就是**口径造假**；`source` 只写在数据里没人看得到 |
| 3 | — | `FuelSource`/`FUEL_SOURCES`/`FUEL_SOURCE_VOLUME_PROFILE` 放 `models/market.py` | 放新模块会让 `panel.py` → `services.sources` 反向依赖；`LiquidationZone.source` 本来就在 market 层 |

### 8.8 验收数据（本地，Phase 1 + Phase 2 合并后）

| 门禁 | 结果 |
|---|---|
| `uv run pytest -q` | **1379 passed**，覆盖率 **99.03%**（新增 `volume_profile.py` 100%；Phase 1 时 1332 / 99.01%） |
| `uv run ruff check .` | All checks passed（0 error） |
| `uv run ruff format --check .` | 通过 |
| `uv run mypy .` | Success: no issues found in 161 source files |
| `uv run lint-imports` | Contracts: **11 kept, 0 broken** |
| `coverage_guard --min 90` | exit 0（逐文件 ≥90%，新模块 100%） |
| `diff_coverage --base origin/main` | exit 0（改动行 ≥95%） |
| 变异 | 本卡新增模块 `volume_profile`（`batch16`）：**90 个变异体，2 个幸存，均记录为等价**（见 §8.9）；`panel._fuel_titles` 新增分支 0 幸存（`test_fuel_titles_follow_zone_source` 覆盖缺一档/只有一档/混合来源） |
| 存量债务 | `panel.py` / `btc.py` / `params_io.py` 仍有历史幸存者（`batch2`/`batch17`/`batch18`），**不是本卡引入**，统一并入卡 5 偿还 |
| 引擎零改动 | `git diff --quiet -- src/structure_sentinel/engine/` 通过 |

### 8.9 本卡新增模块的等价变异体（必须写理由）

| 变异体 | 位置 | 为什么等价 |
|---|---|---|
| `volume_profile.x__accumulate__mutmut_4` | `if bar.volume <= 0.0` 的 `<=` → `<` | 差集只有 `volume == 0.0`：此时累加项是 `0.0 * 典型价 == 0.0`，分桶总额与"跳过"**逐位相同**，`totals` 不变（负成交量两个分支都会跳过） |
| `volume_profile.x__to_zones__mutmut_27` | `LiquidationZone(...)` 整条构造调用 | 同一位置上共 10 个变异体，9 个已被"整对象相等"杀死；剩下的这个产出的 zone 与原始**字段完全相同**（`price/notional_usd/side/quality/source` 逐一相等，测试断言的是完整对象），无可观测差异 |

**回退**：Phase 1 = 删 `binance_futures.py` + 还原 `market.py`/`funding_flow.py`/`btc.py` 三处；
`engine/` 与既有判定规则零影响。Phase 2 = 关掉 `fuel_source` 即回到现状。

## 9. 预估

- Phase 1（L4）：**1.5–2 天**（数据源 0.5d、模型 Optional 化 + 判定降级 0.5d、接线与测试 0.5d、变异与证据 0.5d）
- Phase 2（L3）：**1–1.5 天**（分桶 0.5d、开关与接线 0.5d、测试与证据 0.5d）

## 10. 需要你裁决的 3 件事

| # | 问题 | 我的建议 |
|---|---|---|
| 1 | L3 用 **volume profile 代理**（`quality=MEDIUM`、`source=volume_profile`）可以吗？ | **可以**；但默认 `fuel_source="snapshot"`，要显式打开才生效（不影响现有判定） |
| 2 | 缺 ETF/强平数据时，L4 直接判 `conflict`（"无法定性"）可以吗？ | **可以**；比拿 0 冒充"无流入"诚实得多 |
| 3 | 新增的 OI / 多空比，Phase 1 只进 `reasons`（不改判定规则），可以吗？ | **可以**；先把事实摆出来，等回测有数据再决定要不要进判定（避免拍脑袋改阈值） |

