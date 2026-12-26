# 卡 8-5 · 美股 Top-100 口径加固：SEC 官方交叉校验 + 新浪第三日线源

- **状态**：✅ 已完成（2026-12-18）｜顶层 100 只：`ok=97 error=3 trade=1`（新浪源补齐 BRK_A/BRK_B 与 3 只 AMEX）；
  SEC 校验 `verify` 四态 + `--dedupe cik` 落地；`batch31` 首轮 281:3 → 补边界用例后 **281:0**
- **前置**：8-4（东财排名 + 东财/腾讯日线）、4-5（`us_params`）
- **预估**：1.5–2d（2 个新数据源模块 + `http` 端口扩展 + 扫描脚本 3 个开关 + 3 组测试 + `batch31` 变异）

## 0. 问题（调研 + 本机实测，2026-12-18）

用户要求「把美股前 100 市值的股票信息查全，找网上/外网的权威渠道或官方方法，吸取到项目」。
调研结论（全部在本机实测，原始响应见 `docs/reports/card-8-5-us-market-verification.md` §1）：

| 渠道 | 实测 | 能给到什么 | 局限 |
|---|---|---|---|
| **SEC EDGAR**（官方，无 key） | ✅ 200 | `company_tickers_exchange.json`（10,344 行 / 7,941 个 CIK：`cik/name/ticker/exchange`）+ `data.sec.gov` XBRL `dei/EntityCommonStockSharesOutstanding` 股本周值（4,226 家） | 无价格 / 无市值 / 无榜单；`exchange` 是**发行人主上市地** |
| Nasdaq 官方 API（`api.nasdaq.com`） | ❌ ReadTimeout | screener（含 `marketCap`/`country`）、`nasdaq100`/`sp500` 成分 | 本机网络不通（卡 8-4 已记录） |
| Nasdaq Index（NDX 权重页） | 200 HTML | NDX 成分/权重（程序化要走 GIW 授权） | NDX 只含**纳斯达克上市非金融** 100 家 ⇒ ≠ 全美市值前 100 |
| SSGA SPY 持仓 xlsx | ✅ 200（真 xlsx） | 标普 500 官方日度持仓（含 weight/shares/market value） | 指数成分口径，不是「市值排名」 |
| iShares IVV / Invesco QQQ 下载 | 200 但返回 HTML | 同上 | 老 ajax 参数失效，需 cookie / SPA |
| Polygon / FMP | ❌ 401 | `market_cap` / screen | 需 API key |
| Alpha Vantage `LISTING_STATUS` | ✅ 200 CSV（demo key） | symbol/name/exchange/assetType/status | **无市值**；免费档限速 |
| companiesmarketcap（USA 榜） | ✅ 200 | 100/页、3,498 家**仅美国公司**、日更、含 Country | 非官方；CSV 付费；无官方 API |
| stockanalysis（全球榜） | ✅ 200 | 数据源 S&P Global、日更、含 Country 列 | 同上 |
| Yahoo chart / Stooq / 雪球 | ❌ 403 / 反爬 HTML / 400 | — | 与卡 8-4 一致 |

把 SEC 官方文件与卡 8-4 的东财 Top-100 逐行对照，得到四条**实测事实**：

1. 东财 100 行 **100/100** 都能在 SEC 代码表命中、`exchange` 无不一致；单类别公司的 `f20` 与
   「SEC 官方股本 × 现价」**精确相等**（AAPL 14,532,182,000×328.73 = 4.7772T；MSFT/AMZN/TSLA/LLY/JPM/XOM/JNJ 同）
   ⇒ 排名源本身可信，缺的是**身份与口径复核**。
2. 第 60/76/97 名 `MLPR`/`DGP`/`IFED` 在 SEC 分别是 **UBS AG（CIK 1114446，同 CIK 12 个 ticker）** 与
   **Deutsche Bank AG（CIK 1159508，7 个 ticker）** 的 **ETN / 结构化票据**；新浪日线证实其现价仅 41–106 美元、
   日成交几万股 ⇒ 东财给的 156–235B「市值」不是经营性公司口径。**不能靠「ticker 数」自动剔除**：
   实测 Alphabet CIK 4 个 ticker（GOOGL/GOOG/GOOGM/GOOGN）、Public Storage 17 个（优先股）、Bank of Montreal 45 个（ETN）
   ⇒ 本卡只**如实标注**，不猜。
3. 双重股权重复计股：`GOOGL` 3.441T + `GOOG` 3.384T（都等于 Alphabet 公司总市值；SEC 的 dei 帧对多类别**无单值**）；
   `BRK_A` 1.2047T + `BRK_B` 1.2038T 同理 ⇒ 需要按 **CIK** 去重的可选开关。
4. 日线源健康度：东财 `kline/get` 本轮 **8/8 `RemoteDisconnected`**（限流复现，`clist` 仍 200）；腾讯 `fqkline`
   本轮 **全部 HTTP 501**（昨天可用）；**新浪 `US_MinKService.getDailyK` 全套可用**（AAPL/JPM/SPY/BRK.A/MLPR/DGP/IFED…），
   但**顶层是 JSON 数组**、给**全历史**（AAPL 10,098 根 ≈ 945 KB）、符号用点号（`BRK_A` → `BRK.A`）。

## 1. 目标 (Objective)

把美股 Top-100 扫描从「东财单一口径」升级为「**SEC 官方代码表逐行校验 + 可选 CIK 去重 + 日线多源（东财→腾讯→新浪）**」，
全部零 API key，**不改 `engine/` / `models/` / `execution/`**，不改变 8-4 的默认排名、阈值与轮询语义。

## 2. 修改范围 (In-Scope)

- [ ] 新增 `src/structure_sentinel/services/sources/sec_edgar.py`：`SecTickerRow(cik, name, ticker, exchange)`、
  `SecSharesRow(cik, entity_name, end, val)`；`SecEdgarClient(DataSourceBase)`：
  `fetch_ticker_exchanges()`（`www.sec.gov/files/company_tickers_exchange.json`，UA = `SEC_USER_AGENT`，
  `fields` 必须等于 `["cik","name","ticker","exchange"]`、坏行跳过、空表 → `DataSourceError`）、
  `fetch_shares_outstanding(period)`（`data.sec.gov/api/xbrl/frames/dei/EntityCommonStockSharesOutstanding/shares/<period>.json`，
  `period` 必须匹配 `^CY\d{4}Q[1-4]I$`，否则 `SnapshotValidationError`）
- [ ] 修改 `src/structure_sentinel/services/sources/http.py`：新增 `HttpValueTransport` 端口
  （`get_json_value(...) -> Any`）与 `HttpxTransport.get_json_value`；`get_json` 改为复用前者、行为与文案**不变**
  （拆独立 Protocol 是为了不改存量 20+ 个测试替身）
- [ ] 新增 `src/structure_sentinel/services/sources/sina_us.py`：`SinaUsClient(DataSourceBase)` +
  `sina_symbol()`（`_` → `.`）；`_ArrayTransport` 把数组塞进 `{"rows": …}` 以复用基类重试/TTL 缓存；
  解析 `d/o/h/l/c/v`（`a` 忽略）→ `UsDailyRow`；取末 `count` 根；`count<1` / 空 symbol → `SnapshotValidationError`
- [ ] 修改 `scripts/scan_us_market.py`：
  - `--bars-source auto|eastmoney|tencent|sina`（auto：东财 → 腾讯（**仅 105/106**，107 直接跳过）→ 新浪；
    空日线视为失败并继续降级；三源全失败消息 = `日线多源失败：东财=…; 腾讯=…; 新浪=…`；单源模式保留原异常语义）
  - `--verify sec|off`（默认 `sec`；失败降级 `unavailable` 不阻塞）；`--dedupe cik|none`（默认 `none`）
  - 行新增 `verify`（`ok|multi_ticker|not_found|unavailable|off`）、`sec_cik`、`sec_exchange`、`sec_ticker_count`；
    文本渲染加 `verify=` / `cik=` / `sec_tickers=`
  - 头部文案改为「卡 8-5 …SEC 官方代码表校验 verify=…」
- [ ] 新增 `tests/test_sources_sec_edgar.py`、`tests/test_sources_sina_us.py`；
  修改 `tests/test_http_transport.py`（`get_json_value` 两条）、`tests/test_scan_us_market.py`
  （替身加 SEC/Sina 分发 + 11 条新用例；`_trade_row` 补 4 个字段；旧「双源失败」用例改「多源失败」）
- [ ] 修改 `scripts/mutmut_scope.py`：新增 `batch31`（`sec_edgar.py` + `sina_us.py` + 4 个测试集）
- [ ] 新增 `docs/reports/card-8-5-us-market-verification.md`：渠道调研表（23 个端点实测）+ 修复后 Top-100 真实读数
  + ETN 3 行标注 + CIK 去重清单 + 仍无解项；修改 `docs/task-cards/README.md` 索引 + `docs/evidence/card-8-5-us-market-verification.md`

## 3. 非任务范围 (Out-of-Scope) —— 绝对不要碰

- [ ] **不改 `engine/`、`models/`、`execution/`**；不改 `us_params` 与任何阈值
- [ ] 不接商业 API（Polygon / FMP / Alpha Vantage）与任何 API key；不新增依赖（不引 pandas/bs4/akshare）
- [ ] 不做 ADR 判定（SEC 代码表无国别；逐个 CIK 打 `submissions` 要 100 次请求 ⇒ 写进限制）
- [ ] **不做「ticker 数 > N 就剔除」**的启发式过滤（实测会误伤 Alphabet / Public Storage / BAC 优先股）
- [ ] 不改 `eastmoney_us.py` / `tencent_us.py` 的行为与默认值；不改 8-1~8-4 已归档报告
- [ ] 不自动下单、不写纸交易/实盘；不把扫描结果标 PASS/FAIL；不碰 `pyproject.toml` / `uv.lock`

## 4. 裁决 (Constraints)

- **D11｜身份校验 = SEC 官方代码表**：`--verify sec`（默认）每轮打 1 次 `company_tickers_exchange.json`；
  匹配键 = 东财符号 `_` → SEC `-`（`BRK_A` ↔ `BRK-A`）；`verify=ok`（单 ticker）/ `multi_ticker`（同 CIK 多 ticker）/
  `not_found` / `unavailable`（取不到，不阻塞）；`--verify off` 标 `off` 且不打 SEC。
  **`sec_exchange` 只用于校验，禁止用它改写东财 105/106/107 市场码**（会破坏 kline 的 `secid`）。
- **D12｜日线三源**：`auto` = 东财 → 腾讯（`market in SUFFIX_BY_MARKET`，即仅 105/106）→ 新浪；
  任一源返回**空元组**也算失败并继续降级；单源强制时原样抛错（含腾讯对 107 的 `SnapshotValidationError`）。
- **D13｜CIK 去重**：`--dedupe cik` 只留每个 CIK 的首行（东财已按市值降序）并重排名；取不到 CIK 的行各自保留；
  默认 `none`（与 8-4 完全一致）。去重后行数可能 < `--top`（如实标注，不偷偷补行）。

## 5. 验收标准 (Acceptance Criteria)

- [x] SEC 主数据：代码表解析/坏行跳过/坏 payload、股本帧解析、`period` 校验、重试与缓存 <!-- check: uv run pytest tests/test_sources_sec_edgar.py -q --no-cov -->
- [x] 新浪日线：字段映射/`BRK_A→BRK.A`/取末 N 根/空数组/坏行与坏 payload/重试缓存 <!-- check: uv run pytest tests/test_sources_sina_us.py -q --no-cov -->
- [x] HTTP 端口扩展不破既有契约（数组允许、错误收敛一致） <!-- check: uv run pytest tests/test_http_transport.py tests/test_sources_base.py -q --no-cov -->
- [x] SEC 校验四态 + `--verify off` + SEC 失败降级 <!-- check: uv run pytest tests/test_scan_us_market.py -q --no-cov -k "verify" -->
- [x] CIK 去重 + 多源回退（107 跳过腾讯、空日线降级、失败文案逐源） <!-- check: uv run pytest tests/test_scan_us_market.py -q --no-cov -k "dedupe or fallback or bars_source or dual_source or multi_source or auto_" -->
- [x] 8-4 既有行为不变（东财/腾讯/轮询/告警全过） <!-- check: uv run pytest tests/test_scan_us_market.py tests/test_sources_eastmoney_us.py tests/test_sources_tencent_us.py -q --no-cov -->
- [x] 引擎/模型/执行层/依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/execution/ pyproject.toml uv.lock -->
- [x] 注册表只增不减（≥18；9-36/9-50 扩池后 91） <!-- check: uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())>=18, a()" -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [x] 报告归档（≥20 行 `verify=` + 待观察池 + `company_tickers_exchange` + 三个数据源结论） <!-- check: uv run python -c "import pathlib,sys; p=pathlib.Path('docs/reports/card-8-5-us-market-verification.md'); t=p.read_text(encoding='utf-8') if p.exists() else ''; sys.exit(0 if t.count('verify=') >= 20 and '待观察池' in t and 'company_tickers_exchange' in t and 'US_MinKService' in t else 1)" -->
- [ ] 变异 `batch31`（`sec_edgar.py` + `sina_us.py`）：survived = 0 或逐条记录等价/补测


## 6. 回退方案

删除 `sec_edgar.py` / `sina_us.py` / 两个新测试 / 报告与证据；
`git checkout -- src/structure_sentinel/services/sources/http.py scripts/scan_us_market.py scripts/mutmut_scope.py tests/test_scan_us_market.py tests/test_http_transport.py docs/task-cards/README.md`；
既有 8-4 扫描与 18 个品种不受影响。

## 7. 修订记录与验收数据（实现期）

### 7.1 与卡草案的偏差（先改卡再改码）

- 草案里的 `--exclude-multi-ticker` **取消**：原以为「同 CIK 多 ticker」能识别银行 ETN，实测分布是
  1 个 ticker 6,516 家 / 2 个 904 / 3 个 371 / 4 个 77 / … / 最大 45（Bank of Montreal 的 ETN），
  而 **Alphabet CIK 1652044 就有 4 个 ticker**（GOOGL/GOOG/GOOGM/GOOGN）、Public Storage 17 个（优先股）、
  BAC 17 个（优先股）⇒ 任何阈值都会误伤，改为只标注 `verify=multi_ticker` + `sec_ticker_count`。
- `--verify` 取值从草案的 4 态定为 5 态：`ok / multi_ticker / not_found / unavailable / off`。

### 7.2 改动清单

- 新增 `src/structure_sentinel/services/sources/sec_edgar.py`：`SecTickerRow(cik, name, ticker, exchange)`、
  `SecSharesRow(cik, entity_name, end, val)`；`SecEdgarClient(DataSourceBase)`：
  `fetch_ticker_exchanges()`（`fields` 必须等于 `["cik","name","ticker","exchange"]`、坏行跳过、空表报错）+
  `fetch_shares_outstanding(period)`（`period` 必须匹配 `^CY\d{4}Q[1-4]I$`）；UA = `SEC_USER_AGENT`（含项目名 + 邮箱）；
- 新增 `src/structure_sentinel/services/sources/sina_us.py`：`SinaUsClient(DataSourceBase)` + `sina_symbol()`（`_`→`.`）+
  `_ArrayTransport`（把数组塞进 `{"rows": …}` 复用基类重试/TTL 缓存）；解析 `d/o/h/l/c/v`（忽略 `a`）→ `UsDailyRow`；
- 修改 `src/structure_sentinel/services/sources/http.py`：新增 `HttpValueTransport` 端口与 `HttpxTransport.get_json_value`
  （`get_json` 改为复用前者；`get_json` 的错误文案与 `响应不是 JSON 对象` 拒绝语义**不变**；未改动 `HttpTransport`，
  以免牵动存量 20+ 个测试替身）；
- 修改 `scripts/scan_us_market.py`：`--bars-source` 增 `sina`、auto 链 = 东财 → 腾讯（仅 105/106）→ 新浪，
  空日线视为失败并继续降级，三源全失败文案 `日线多源失败：东财=…; 腾讯=…; 新浪=…`；单源模式保留原异常；
  新增 `--verify sec|off`、`--dedupe cik|none`；行新增 `verify / sec_cik / sec_exchange / sec_ticker_count`，
  文本渲染加 `verify= / cik= / sec_tickers=`；`--json` 与 `--loop-hours` 互斥等既有校验不变；
- 测试：新增 `tests/test_sources_sec_edgar.py`（31 例）、`tests/test_sources_sina_us.py`（27 例）；
  修改 `tests/test_http_transport.py`（`get_json_value` 2 例）、`tests/test_scan_us_market.py`（11 例新用例 + 替身）；
- 修改 `scripts/mutmut_scope.py`：新增 `batch31`；
- 文档：新增 `docs/reports/card-8-5-us-market-verification.md` 与 `docs/evidence/card-8-5-us-market-verification.md`；
  修改 `docs/task-cards/README.md` 索引。

### 7.3 真实读数（2026-12-18，本机实测）

- `scan_us_market.py --top 100 --bars-source sina --verify sec --sleep 0.2`：
  `scanned=100 ok=97 error=3 trade=1`（`NO_TRADE` 37 / `WAIT_CONFIRMATION` 59 / `ERROR` 3 / `TRADE` 1）；
  `verify` = `ok` 66 / `multi_ticker` 34；3 个 `ERROR` 全是次新股（SPCX 131 根、ANT 20 根、SKHY 112 根）。
  对照卡 8-4 的 `ok=92 error=8`：**BRK_A/BRK_B 与 3 只 AMEX 已被新浪源补齐**。
- `--dedupe cik`：`scanned=97 ok=94 error=3 trade=1`，去掉了 `GOOG`、`BRK_B`、`IFED` 三条同 CIK 重复线。
- **风险实证**：第 60/58 名 `MLPR`（东财名 `ETRACS Quarterly Pay 1.5X Lever…`，UBS AG 的 ETN，`verify=multi_ticker`、
  `sec_cik=1114446`、`sec_tickers=12`）本轮给出 `decision=TRADE direction=LONG odds=11.888 rr=1.52`
  ⇒ 「ETN 混进市值榜」会真的产出可交易信号；清单必须看 `verify=` / `sec_tickers=`（详情见报告 §3/§4）。

### 7.4 变异 `batch31`（`sec_edgar.py` + `sina_us.py`）

`uv run python scripts/mutmut_scope.py --run batch31 --max-children 12`（清 `mutants/` 重跑）：

- 首轮：281 个变异体 / **278 killed / 3 survived** —— 全是边界缺口：
  `_ticker_row` 的 `cik <= 0 → cik <= 1`（无 cik=1 保留用例）、`_shares_row` 的 `cik <= 0 → cik <= 1` 与
  `val <= 0.0 → val <= 1.0`（无 0<val≤1 保留用例）；
- 补测（不是绕过）：`test_tickers_skip_bad_rows_and_normalize` 增加 `[1, "最小 CIK", "CIKONE", "NYSE"]` 保留断言；
  `test_shares_skip_bad_rows_and_normalize` 增加 `{"cik": 1, …, "val": 0.5}` 保留断言；
  另补 `XCY2026Q3I` / `CY2026Q3IX` 两个 period 越界用例；
- 复跑（清 `mutants/`）：**281 / 281 killed / survived = 0**（3.06 mutations/second）。

### 7.5 遗留

- 变异项 `[ ]` 保持未勾（与卡 8-4 先例一致：`mutmut` 耗时且不能进 `card_check` 的 600s 白名单命令）；
  结论已写在 §7.4：**281:0**。可另行开卡把「变异结果机读化」做成门禁。
- ADR 识别、ETN 自动剔除、次新股短历史三项限制见报告 §5；要接商业 API（Polygon/FMP/AV）需另卡 + key。


