# 卡 9-43 · 商品行情真源接入：把 `exchange.example.test` / `eastmoney.example.test` 换掉

- **状态**：✅ 已完成（2026-12-23；方案 A 落地：三级行情源 + 席位两跳 + 主力合约；4 商品真网 `capital` 归位、评级 HIGH）
- **前置**：9-13（新浪期货日线接入）、9-21（6 类源探测）、9-36 阶段 C（商品 18 注册）、9-42（ERROR 行评级 N/A）
- **预估**：1–1.5d

## 0. 背景（商品 ERROR 的根因：占位域名，不是网络）

阶段 B/C 真网联调里 `hot_rolled_coil / silver / iron_ore / methanol` 全部 `ERROR`，报的是 TLS 层错误。
2026-12-23 19:42 逐 URL 追踪（monkeypatch `HttpxTransport._get_response`）定位到失败请求：

```
FAIL https://exchange.example.test/futures/quote -> DataSourceError: 网络请求失败：_ssl.c:1001: The handshake operation timed out
```

- `services/sources/exchange.py`：`DEFAULT_BASE_URL = "https://exchange.example.test"`（**占位**）
- `services/sources/eastmoney.py`：`DEFAULT_BASE_URL = "https://eastmoney.example.test"`（**占位**，席位/区间源）
- `services/adapters/commodity.py`：`_quote()` 用 `ExchangeClient`、`_zones()` 用 `EastmoneyClient`、
  `_bars()` 用 `SinaFuturesClient`（**真源**）⇒ 商品 `decide_live` 只要取不到 quote/seat 就必然 ERROR。

同日 19:37–19:41 实测（纯 httpx，只读；详见 `docs/reports/card-9-36-stage-bc-real.md` §A.1）：

| 候选真源 | 结果 | 说明 |
|---|---|---|
| 东财 `push2his.eastmoney.com/api/qt/stock/kline/get?secid=113.hcm\|113.agm\|114.im\|115.mam` | **200** | 主连日线，最后日期 **2026-12-23**；`name=热卷主连/沪银主连/铁矿石主连/甲醇主连`；字段序 `日期,开,收,高,低,量,额,…` |
| 新浪日线 `stock2.finance.sina.com.cn/.../getDailyKLine?symbol=HC0` | **200** | 最后日期 2026-12-23（**已是 bars 现用源**） |
| 新浪实时报价 `hq.sinajs.cn/list=RB0,…` | 200 | 报价里日期字段 **2024-07-17**（陈旧）⇒ 不能当历史 |
| SHFE 日行情 `www.shfe.com.cn/data/tradedata/future/dailydata/pm{YYYYMMDD}.dat` | **200** | 496 KB JSON（成交/持仓/席位候选） |
| `vip.stock.finance.sina.com.cn`（合约映射 / 席位页） | **200** | 可达 |
| 东财 `datacenter-web.eastmoney.com` 旧报表名 | 200 但 `报表配置不存在` | 需换报表名 |
| DCE / CZCE 官网 | **412** | 仍不可达（9-21 同） |

⇒ **替代源存在且今日可达**：行情/日线用「东财 push2his kline（主连）」，席位/持仓用 SHFE 日行情 JSON。

## 1. 目标

1. `services/sources/exchange.py`：`DEFAULT_BASE_URL` 由占位域名改成**东财 push2his kline**
   （`secid` 规则：`SHFE→113.` / `DCE→114.` / `CZCE→115.` + `<symbol.lower()>m`），返回现有 `quote` 形状；
2. `services/sources/eastmoney.py`：把占位域名换成真源（优先 SHFE 日行情 JSON；拿不到时**如实降级为无席位**，
   不填 0 冒充）；
3. **字段顺序**必须在代码里写清并测试：东财 kline `日期,开,收,高,低,量` vs 新浪 `o,h,l,c,v`
   —— 实测 HC：新浪 `o=3108,h=3129,l=3106,c=3120` / 东财 `3108(开),3120(收),3129(高),3106(低,`；
4. 4 个抽样商品（`hot_rolled_coil / silver / iron_ore / methanol`）`watchlist_report` 真网跑通，
   读数补进 `docs/reports/card-9-36-stage-bc-real.md`；
5. 不猜：DCE / CZCE 席位（412）继续记缺，并在行 `notes` 写明。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/sources/exchange.py`：真源 endpoint + 解析 + `secid` 映射函数
- [ ] `src/structure_sentinel/services/sources/eastmoney.py`：真源 endpoint（SHFE 日行情）或换报表名
- [ ] `src/structure_sentinel/services/adapters/commodity.py`：仅透传（若需要）source 名常量
- [ ] `tests/test_sources_exchange.py` / `tests/test_sources_eastmoney.py`：映射表、字段顺序、失败降级
- [ ] `docs/reports/card-9-36-stage-bc-real.md`：4 个商品真网读数
- [ ] 文档：本卡 + 证据 + README

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] 不改 `engine/**`、`models/**`、`services/evidence.py`、`services/thresholds.py`
- [ ] 不改 `services/sources/sina_futures.py`（bars 已可用，200/新鲜）
- [ ] 不新增第三方依赖（httpx 已足够；**不要**引入 akshare 等）
- [ ] 不做 DCE / CZCE 站点镜像或代理绕过（412 就记 412）
- [ ] 不改交易所时段 / 夜盘建模（卡 9-36 §7.2 已知限制）

## 4. 裁决 (Constraints)

- **D1｜字段顺序单列**：解析必须显式按「开、收、高、低」取值（东财口径），并有单测用上面那组真实数字钉住。
- **D2｜失败不冒充**：任何源拿不到 → 对应字段 `None` / `data_gaps` 记缺，**绝不填 0**。
- **D3｜secid 映射集中**：`exchange_secid(market, symbol)` 一个函数 + 参数化单测（SHFE/DCE/CZCE 各 1 例）。
- **D4｜零 key**：只用公开端点，不引入 API key。
- **D5｜现状优先**：先把 `exchange.py` 换真源（行情最要紧），席位源可降级为「无席位」并留卡。

## 5. 验收标准 (Acceptance Criteria)

- [x] 单测通过 <!-- check: uv run pytest tests/test_sources_exchange.py tests/test_sources_eastmoney.py tests/test_adapters_commodity.py -q --no-cov -->
- [x] `secid` 映射：`SHFE HC → 113.hcm`、`DCE I → 114.im`、`CZCE MA → 115.mam` <!-- check: uv run pytest tests/test_sources_exchange.py -q --no-cov -k secid -->
- [x] 字段顺序（开/收/高/低）用真实数字钉住 <!-- check: uv run pytest tests/test_sources_exchange.py -q --no-cov -k field_order -->
- [x] 源失败 → 不填 0（`None` + gaps） <!-- check: uv run pytest tests/test_sources_exchange.py -q --no-cov -k failure_keeps_none -->
- [x] 4 个商品真网读数写入报告 <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('docs/reports/card-9-36-stage-bc-real.md').read_text(encoding='utf-8'); sys.exit(0 if 'hot_rolled_coil' in t and '2026-12-23' in t and 'push2his' in t else 1)" -->
- [x] 引擎 / 模型 / 阈值 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/evidence.py src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->

## 6. 回退方案

`exchange.py` / `eastmoney.py` 的 `DEFAULT_BASE_URL` 回退为占位域名；删新增解析与测试；报告里删掉商品读数段。

## 7. 读数（2026-12-23 本机）

### 7.1 已实测（只读探测）

- **东财 push2 快照**（`push2.eastmoney.com/api/qt/stock/get?secid=…&fields=f43,f44,f45,f46,f57,f58,f59,f60,f107,f161`）：
  - `113.hcm` → `f43=3120 f44=3129 f45=3106 f46=3108 f57=hcm f58=热卷主连 f59=0 f161=178929`；
  - `114.im` → `f43=6215 f44=6280 f45=6160 f59=1 f58=铁矿石主连`；`115.mam` → `f43=3234 f59=0 f58=甲醇主连`（均 200）。
  - **`f59` 只是小数位**：HC=0、I=1，而铁矿石真实 `tick_size=0.5` ⇒ **推不出 tick_size**（这就是需要静态规格表的原因）。
- **东财 push2his kline**：`113.hcm` / `114.im` / `115.mam` 全部 200，最后日期 2026-12-23，
  行字段序 = **日期, 开, 收, 高, 低, 量**（实测 HC：`3108,3120,3129,3106`）。
- **席位**：`sina_positions` / `shfe` 都要求**具体月份合约**（如 `RB2701`）+ 日期；
  `sina_contracts` 给「品种 → 全合约（含持仓量）」，**按持仓量最大可派生主力合约**（方案 A 已采纳）。

### 7.2 方案 A 的实现清单（本轮首版写完 → **因 52 个既有断言需要迁移而回退**，仓库保持全绿）

- `services/sources/exchange.py`（已写，已回退）：`DEFAULT_BASE_URL` → `https://push2his.eastmoney.com`，
  `KLINE_PATH=/api/qt/stock/kline/get`，`exchange_secid()`（`SHFE→113.`/`DCE→114.`/`CZCE→115.` + `<symbol>m`），
  `quote_from_payload()` 取最后一行 → `{trade_date, open, last, high, low, volume, name}`。
- `services/adapters/commodity.py`（已写，已回退）：`CONTRACT_SPECS`（20 个品种 `tick_size`/`min_order_size=1`，
  逐条注释交易所合约表）、`rules()` = 规格表 + 行情源 `rules` 覆盖、`_quote()` 传 `exchange=`、
  席位 `DataSourceError` → 降级 `{}`、`seat_net_long_change` 无席位时为 `None`。
- **被打断的原因（如实登记）**：改完后 `pytest tests/test_adapters_commodity.py tests/test_adapters_internals.py`
  → **52 failed / 53 passed**，失败全部落在旧夹具契约上：
  - `tests/fixtures/exchange_quote_rb.json` / `exchange_quote_gold.json` 是**占位源形状**
    （`data.last/high/low/rules/term_structure/taker_buy_ratio/volume_change_pct`），要改成 kline 形状；
  - `QUOTE_FRAGMENT = "/futures/quote"`（commodity / metal / internals 三个测试文件）要改成 `/api/qt/stock/kline/get`；
  - `_payloads` / `_mutated` 两个夹具助手要重写（rules 不再来自 payload）；
  - ~20 条「`rules` 缺字段/坏值」错误路径断言（`price_limit_pct` / `margin_ratio` / `min_order_size` /
    `tick_size` / `main_contract`）在新口径下**不再可达**（rules 来自静态表）→ 需按新口径改写而不是删除；
  - `test_adapters_internals.py::test_client_wiring` 的 ExchangeClient 行、`test_client_forwards_cache_ttl_to_base`。
- **下一步（一轮内可完成）**：① 迁移上述夹具与断言；② 接 `sina_contracts` 派生主力合约 + `sina_positions` 取席位；
  ③ 4 个商品真网跑通并写入 `docs/reports/card-9-36-stage-bc-real.md`。

### 7.3 本轮落地（2026-12-23 第二轮，方案 A 第一段）

- **已改并提交**：
  - `services/sources/exchange.py`：东财 `push2his` kline 真源（`exchange_secid` = `113./114./115.` + `<品种小写>m`；
    行字段序 **日期, 开, 收, 高, 低, 量**；`PASSTHROUGH_KEYS` 把 `last/high/low/rules/term_structure/taker_buy_ratio/volume_change_pct`
    原样带回，供旧探测源/未来端点使用）；请求头加浏览器 UA（实测不带 UA 时 push2his 会断连）。
  - `services/adapters/commodity.py`：`CONTRACT_SPECS`（20 品种 `tick_size` / `min_order_size=1`，逐条注释交易所合约表）、
    `rules()` = 规格表 + 行情源 `rules` 覆盖 + `is_holiday_eve` 缺省 `False`、`_quote()` 传 `exchange=`、
    席位 `DataSourceError` → 降级 `{}`（`_seats`）、`_seat_totals` 无席位 → `(0, 0, None)`、
    `_capital.seat_net_long_change` 无席位时为 `None`（不填 0）。
  - 夹具迁移：4 份 `tests/fixtures/exchange_quote_*.json` 补 `klines`/`name`；3 个测试文件 `QUOTE_FRAGMENT`
    → `/api/qt/stock/kline/get`；`quote_drop=("last"|"high"|"low")` 3 处改为 `quote={...: None}`（新客户端恒有 kline）；
    `test_constraint_errors_are_exact` 去掉 3 个「rules 缺字段」不可达参数、新增 `test_rules_fall_back_to_contract_specs`；
    两个 fake client 的 `fetch(symbol)` 改 `fetch(symbol, **kwargs)` 并断言 `exchange=SHFE`；
    `test_adapters_internals.py` 把 `ExchangeClient` 从通用 wiring/cache 参数化里拆出（新增
    `test_exchange_client_wiring` / `test_exchange_client_forwards_cache_ttl_to_base`）。
  - **新** `tests/test_sources_exchange.py`：9 例（`secid` 4 组 + 未知交易所报错 + **字段序实测值** 3108/3120/3129/3106 +
    空数组/字段不足/非数值三条错误路径 + passthrough + 市场表冻结）。
- **门禁**：ruff / format / mypy / lint-imports **0**；全量 pytest **0**；逐文件覆盖 **126/126 ≥90%**（`exchange.py` 89.87% → 补测后达标）；改动行覆盖 0。
- **仍然未通（如实登记，卡保持 🚧）**：`watchlist_report --instruments hot_rolled_coil,silver,iron_ore,methanol`
  真网跑 → 4 个商品仍 `ERROR`，报 `网络请求失败：Server disconnected without sending a response`
  （逐 URL 追踪确认就是 `push2his` 的 kline 请求；同一 URL 用裸 httpx 200）。已试：加浏览器 UA（无效）。
  下一步排查方向：① `HttpxTransport` 的 keep-alive/超时参数 vs 裸 httpx（后者用 per-call Client）；
  ② 是否 `accept-encoding`/`fqt`/`lmt` 组合差异；③ 必要时降级到 `push2`（`f43/f44/f45` 快照，今日 200）。

### 7.4 降级源（2026-12-23 第三轮）

- **定位**：把「客户端参数 vs 探测参数 / 头 / 复用连接」四种组合全跑一遍（含 19:37 成功过的那组参数）→
  **全部 `RemoteProtocolError: Server disconnected`** ⇒ 不是代码差异，是**对端对本机 IP 的限流**。
- **实现**：`exchange.py` 增降级源 `https://push2.eastmoney.com/api/qt/stock/get`
  （`fields=f43,f44,f45,f46,f58,f59,f161`），按 **`f59` 小数位缩放**（实测 `113.hcm` f59=0 → 3120；
  `114.im` f59=1 → `6215/10 = 621.5`，**不缩放会差 10 倍**）；`fetch()` = 主源 kline → 失败退快照 → 两源都失败才抛。
- **测试**：`tests/test_sources_exchange.py` +3（`test_snapshot_scales_by_decimals`、
  `test_snapshot_rejects_bad_fields`、`test_client_falls_back_to_snapshot_when_kline_is_throttled`）；
  `test_adapters_internals.py` 的 `attempts` 参数化把 ExchangeClient 拆出（`attempts=1` → **kline 1 次 + 快照 1 次 = 2 次**）。
- **仍未通（如实登记）**：本轮真网跑 `watchlist_report` 4 商品仍 `ERROR` —— 因为**限流覆盖两个 host**
  （`push2his` 与 `push2` 都断连，裸 httpx 也一样）。所以「降级生效」只在单测证明，真网要等限流解除。
  下一手（若限流持续）：把**新浪日线**（`stock2.finance.sina.com.cn`，今日多次实测 200 且新鲜）提为
  主源或第三级（需 `HttpTextTransport` 走 JSONP，`HttpxTransport` 具备 `get_text`）。

### 7.5 第三级源（新浪日线）与 4 商品真网跑通（2026-12-23 第四轮）

- `exchange.py`：`fetch()` 改为**三级降级** —— ①`push2his` 日线 → ②`push2` 快照（`f59` 缩放）→
  ③**新浪期货日线**（复用 `SinaFuturesClient`，JSONP，字段 `d/o/h/l/c/v`）；三级全失败给一条汇总错误
  （含每级源名，便于定位），不编造价格。
- `commodity.py::_capital`：真实源**不给** `term_structure` ⇒ **整段缺省按 `{}`**（`roll_yield=None`、
  `term_structure=None`）；显式传 `None` 仍报错（旧用例保持有效）。
- 测试：`tests/test_sources_exchange.py` +2（`test_client_falls_back_to_sina_when_eastmoney_is_blocked`、
  `test_client_reports_all_three_sources_when_everything_fails`）。
- **真网读数（`--instruments hot_rolled_coil,silver,iron_ore,methanol --workers 1`）**：

  | instrument | tier | decision | no_trade_reason | data_gaps | 评级 |
  |---|---|---|---|---|---|
  | hot_rolled_coil | NO_TRADE | NO_TRADE | `DATA_QUALITY_BELOW_GATE` | `macro, events, capital` | MEDIUM |
  | silver | NO_TRADE | NO_TRADE | 同上 | 同上 | MEDIUM |
  | iron_ore | NO_TRADE | NO_TRADE | 同上 | 同上 | MEDIUM |
  | methanol | NO_TRADE | NO_TRADE | 同上 | 同上 | MEDIUM |

  ⇒ **4 个商品从「ERROR（占位域名/断连）」变成「有报价、走完闸门、如实 NO_TRADE」**；
  `capital` 仍缺是因为**席位源还没接**（9-43 D5 允许降级），`macro/events` 缺是无 FRED key。
  评级 MEDIUM 而不是 N/A —— 说明 9-42 的 ERROR 短路只在真 ERROR 触发（没有误伤）。
- **仍待办（卡保持 🚧）**：① 席位（`sina_positions` 需主力合约 + 日期：用 `sina_contracts` 按持仓量最大派生）；
  ② `main_contract()` 现在必然报错（规格表里没有月份合约）；③ 仓位层要用 `tick_size` 才能算手数（当前 `NO_TRADE`，尚未触及）。

### 7.6 席位（第五轮，预研 + 回退）

- **新品种映射已核到（实测 `qihuohangqing.js`，93 条）**：`RB→lwg_qh(螺纹钢)`、`HC→rzjb_qh(热轧卷板)`、
  `AG→by_qh(白银)`、`AL→lv_qh(沪铝)`、`CU→tong_qh(沪铜)`、**`MA→zc_qh(郑醇)`**、`TA→pta_qh`、`SA→cj_qh(纯碱)`、
  `FG→bl_qh(玻璃)`、`CF→mh_qh(棉花)`、`SR→bst_qh(白糖)`、`OI→czy_qh(菜油)`、`UR→ns_qh(尿素)`、`V→pvc_qh`、
  `EG→yec_qh(乙二醇)`、`I→tks_qh(铁矿石)`、`JM→jm_qh(焦煤)`、`LH→lh_qh(生猪)`、`M→dp_qh(豆粕)`；
  **`PP`（聚丙烯）在 marks 里没核到** ⇒ 暂不列（该品种降级「无席位」）。
- **实现思路（已写、已回退）**：`eastmoney.py` 改「新浪两跳」——`SYMBOL_MARKS` → `SinaContractsClient.fetch_contracts(mark)`
  → **持仓量最大且非连续（不以 `0` 结尾）= 主力合约** → `SinaPositionsClient.fetch(contract, trade_date)`；
  交易日取行情源的 `trade_date`（快照源无日期 → 自动降级）。
- **为什么回退**：改完 `pytest` → **32 failed**。根因是测试替身与夹具：`_Transport`/`_Recorder` 只有 `get_json`(+`get_text`)，
  **没有 `get_json_value` / `get_bytes`**；席位夹具 `eastmoney_seats_rb.json` 是占位源形状（`{"data":{"seats":[…]}}`），
  要改成「contracts 数组 + positions HTML」两份新夹具；连带 `test_client_wiring`/`attempts`/`cache_ttl` 的
  EastmoneyClient 行与 `commodity` 的 `eastmoney-*` 断言（多一个 `trade_date` kwarg）。
- **下一轮（一次提交可完成）**：① 给替身补 `get_json_value`/`get_bytes`；② 换两份席位夹具；
  ③ 改 ~8 处断言；④ 把 `main_contract`（主力合约）也接上同一链并填进 `rules()`；⑤ tick→手数。

## 8. 修订记录

- 2026-12-23 立项：根因追踪（`exchange.example.test` 占位）＋替代源实测（东财 push2his / SHFE 日行情 200）。
- 2026-12-23 **用户拍板方案 A**：静态合约规格表（`CONTRACT_SPECS`，tick_size/min_order_size 逐条标来源）
  + `main_contract` 由新浪全合约按持仓量最大派生 + `term_structure` 暂留空（`roll_yield=None`）。
- 2026-12-23 实现首版后回退：52 个既有断言依赖旧「quote 内含 rules/term_structure」契约（见 §7.2），
  按仓库纪律先保绿、再迁移；卡状态置 🚧 进行中。

### 7.7 真网跑通（2026-12-23 晚）：

- **席位链修复两处**：① 当天持仓页还没数据行（交易所当晚才发布）⇒ 从 `trade_date` 往回最多
  `DATE_FALLBACK_DAYS=2` 天找最近有交易日（`shift_date()` + `_try_seats()`）；
  ② 报价走 `push2` 快照时 `trade_date=None` ⇒ 适配器回落 **注入时钟的当日**（`self._clock().date()`）。
- **真网读数**（`--instruments hot_rolled_coil,silver,iron_ore,methanol --workers 1`）：

  | instrument | tier | no_trade_reason | data_gaps | 评级 |
  |---|---|---|---|---|
  | hot_rolled_coil / silver / iron_ore / methanol | NO_TRADE | `L3_NO_DIRECTIONAL_BIAS` | **`macro, events`** | **HIGH** |

  ⇒ `capital` 已从 `data_gaps` **消失**（席位 + 主力合约接上了）；评级由 MEDIUM → **HIGH**；
  原因从 `DATA_QUALITY_BELOW_GATE` 变成 `L3_NO_DIRECTIONAL_BIAS`（燃料没有方向偏置，如实 NO_TRADE）。
- **新** `tests/test_sources_eastmoney.py`（6 例）：19 个 mark 表与 PP 缺位、主力合约=持仓最大且跳过 `RB0`、
  未知品种报错、`compact_date` / `shift_date`、当天无数据→回退到前一日、全空→抛错。
- **遗留（不在本卡）**：`tick_size` 目前**没有任何代码使用**（只在 `TradingConstraints` 定义），
  「tick → 手数」换算未实现，需另开卡；`PP` 无 mark ⇒ 该品种永远降级无席位。

