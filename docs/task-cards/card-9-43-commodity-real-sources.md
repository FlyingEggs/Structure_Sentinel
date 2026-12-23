# 卡 9-43 · 商品行情真源接入：把 `exchange.example.test` / `eastmoney.example.test` 换掉

- **状态**：📝 待批准（2026-12-23 由「商品 4 个品种真网联调为何 ERROR」的根因追踪发现）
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

- [ ] 单测通过 <!-- check: uv run pytest tests/test_sources_exchange.py tests/test_sources_eastmoney.py tests/test_adapters_commodity.py -q --no-cov -->
- [ ] `secid` 映射：`SHFE HC → 113.hcm`、`DCE I → 114.im`、`CZCE MA → 115.mam` <!-- check: uv run pytest tests/test_sources_exchange.py -q --no-cov -k secid -->
- [ ] 字段顺序（开/收/高/低）用真实数字钉住 <!-- check: uv run pytest tests/test_sources_exchange.py -q --no-cov -k field_order -->
- [ ] 源失败 → 不填 0（`None` + gaps） <!-- check: uv run pytest tests/test_sources_exchange.py -q --no-cov -k failure_keeps_none -->
- [ ] 4 个商品真网读数写入报告 <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('docs/reports/card-9-36-stage-bc-real.md').read_text(encoding='utf-8'); sys.exit(0 if 'hot_rolled_coil' in t and '2026-12-23' in t and 'push2his' in t else 1)" -->
- [ ] 引擎 / 模型 / 阈值 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/evidence.py src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock -->
- [ ] Lint 0 error <!-- check: uv run ruff check . -->
- [ ] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [ ] 类型检查通过 <!-- check: uv run mypy . -->
- [ ] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [ ] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->

## 6. 回退方案

`exchange.py` / `eastmoney.py` 的 `DEFAULT_BASE_URL` 回退为占位域名；删新增解析与测试；报告里删掉商品读数段。

## 7. 读数（实现期回填）

（4 个商品的 `tier` / `decision` / `layer_4_capital` / `notes` 真网读数；`secid` 与字段顺序实测）

## 8. 修订记录

- 2026-12-23 立项：根因追踪（`exchange.example.test` 占位）＋替代源实测（东财 push2his / SHFE 日行情 200）。
