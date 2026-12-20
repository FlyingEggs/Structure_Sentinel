# 卡 9-21 · 商品期货真源探测（实时报价 / 席位 / 仓单 / 多月份合约）

- **状态**：✅ 已完成（2026-12-20；6 类 / 11 条 URL 各一次 GET：`sina_quote` **200**（GBK 正常解码）、SHFE 首页 **200**、东财 datacenter 200 但报表名不存在、DCE/CZCE **412**、仓单页全未定位、多月份合约返回空串、东财 kline 仍 `RemoteProtocolError`；**`src/` 零改动**；全量 3287 passed / 99.64%；无变异批次（无 `src/` 新模块））
- **前置**：9-13（新浪商品日线；当时记录：上期所 SSL 失败、大商所 412、东财期货 `RemoteDisconnected`）、9-16（探测卡先例）
- **预估**：0.5d

## 0. 背景

9-17 的样例里商品 `rebar`/`soybean_meal` 全 `ERROR`，根因是 `commodity` 适配器的两个源仍是占位：

- `services/sources/exchange.py` → `https://exchange.example.test`（`last`/`high`/`low`、`term_structure`、`rules`）；
- `services/sources/eastmoney.py` → `https://eastmoney.example.test`（龙虎榜席位：`seats[].net_long_change` / `net_short_change` / `top_share`）。

`commodity._zones` / `_capital` / `_seat_totals` **要求席位非空**（`seats` 缺 → `SnapshotValidationError`），所以商品十层要跑通，
**报价与席位两路都必须有真源**（或改降级口径——那是另卡）。用户同时要「供给/需求端」信息（期限结构、库存/仓单）——现在都没有。

## 1. 目标

新增 `scripts/probe_commodity_sources.py`：对下列候选源各发**一次** GET（timeout 12s、不重试、记录 `status`/`elapsed_ms`/`bytes`/`head`），
输出 JSON + 文本摘要，并把结论写入本卡 §7，作为后续「接入卡」的依据（本卡**不改适配器**）：

| 候选 | 用途 |
|---|---|
| 新浪实时 quote `hq.sinajs.cn/list=RB0,M0`（带 Referer；GBK） | 最新价 / 高 / 低 / 成交量；9-13 探测过 200，**字段形状待实测** |
| 东财期货**席位/持仓排名**候选端点 | 龙虎榜 `net_long_change`/`net_short_change`（替代 `eastmoney.example.test`） |
| 上期所 / 大商所 / 郑商所 官网持仓排名页（如 SHFE `www.shfe.com.cn`、DCE `www.dce.com.cn`） | 席位兜底源；本地不可达时看 runner 是否可达 |
| 交易所**仓单/库存日报**（SHFE/DCE/CZCE） | 用户要的「供给端」 |
| 新浪期货**多月份合约列表/报价**（如 `RB2605` 等） | 期限结构（近远月价差） |
| 东财期货日线 `push2his`（`secid=113.rbm`/`114.mm`） | 现状已知 `RemoteDisconnected`（9-13）——复测一次作对照 |

## 2. 修改范围 (In-Scope)

- [ ] `scripts/probe_commodity_sources.py`（新）：`PROBES`（上述 6 类、可多 URL）、`probe_one`、`main(argv, *, getter=…, clock=…)`、`--out`
- [ ] `tests/test_probe_commodity_sources.py`（新）：注入 fake getter（200 / 4xx / 超时 / DNS 错）→ JSON 形状、`ERR:` 文案、head 截断、退出码
- [ ] 文档：本卡 + `docs/evidence/card-9-21-commodity-source-probe.md` + `docs/task-cards/README.md` 9-21 行

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] **不改 `src/**`**（不改 `commodity.py`、不改 `exchange.py`/`eastmoney.py`；不接真源——接入是下一张卡）
- [ ] 不改 `scripts/watchlist_report.py` / `scripts/commodity_universe.py`；不做定时/提醒（9-22）
- [ ] 不提交探测产物到 main；不落盘/不打印任何密钥（本卡探测均为公开端点，无 key）

## 4. 裁决 (Constraints)

- **D1｜探测口径同 9-16**：每项一次 GET、`timeout=12s`、不重试、跟随重定向；`status` 记 HTTP 码或 `ERR:<异常类名>`；
  `elapsed_ms` 整数毫秒；`bytes` 响应体字节；`head` = 去空白后前 80 字（`errors="replace"`）；**不落全文**；
- **D2｜GBK 也要能看**：新浪 `hq.sinajs.cn` 是 GBK —— `head` 解码尝试 `utf-8` 失败后回退 `gb18030`（只影响 head，不影响状态码）；
- **D3｜退出码**：`0` 探测完成（个别失败也算）；`1` 全部条目失败；`2` 参数非法；
- **D4｜结论入卡**：§7 逐源写 `status`/`elapsed_ms`/`bytes` 与「该源能否支撑哪一层（quote / 席位 / 期限结构 / 库存）」；
  可达的记为「可接入」，不可达的记为「BLOCKED（原因）」，**不猜**；
- **D5｜本机 vs runner**：若结论分歧（如交易所站点本机 SSL 失败），§7 同时记两处结论并注明（与 9-16 对照）。

## 5. 验收标准 (Acceptance Criteria)

- [x] 探测脚本单测通过 <!-- check: uv run pytest tests/test_probe_commodity_sources.py -q --no-cov -->
- [x] 脚本 `--help` 可用 <!-- check: uv run python scripts/probe_commodity_sources.py --help -->
- [x] `src/**` 与依赖零改动 <!-- check: git diff --quiet -- src/ pyproject.toml uv.lock -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [x] 6 类源的探测结论写入本卡 §7（每源带 elapsed_ms） <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('docs/task-cards/card-9-21-commodity-source-probe.md').read_text(encoding='utf-8'); need=('sina_quote','eastmoney_seats','exchange_rank','warehouse_receipt','multi_month','eastmoney_kline'); sys.exit(0 if all(k in t for k in need) and t.count('elapsed_ms=') >= 6 else 1)" -->

> 本卡只加探测脚本 + 文档、无 `src/` 新模块 ⇒ 不设 mutmut 批次。

## 6. 回退方案

删 `scripts/probe_commodity_sources.py`、`tests/test_probe_commodity_sources.py`；`docs/task-cards/README.md` 去 9-21 行。

## 7. 修订记录与验收数据（实现期）

### 7.1 改动清单

- `scripts/probe_commodity_sources.py`（新）：`Probe` / `ProbeResult` / `HttpGetter` / `httpx_get` /
  `PROBE_CLASSES`（6 类）/ `build_probes`（11 条 URL：新浪 2 + 东财席位 1 + 交易所 3 + 仓单 3 + 东财日线 2）/
  `probe_one` / `probe_all` / `head_text`（utf-8 失败回退 gb18030）/ `render_text` / `render_json` / `main`；
- `tests/test_probe_commodity_sources.py`（新，**22 例**）：6 类清单与顺序、新浪两处复用 `sina_futures.HEADERS`、
  三站点与两个 secid、200 / 404 / 超时 → `ERR:TimeoutError`、GBK 与 UTF-8 中文 head、head 压平截断 80 字、
  不可解码字节 → `\ufffd`、JSON 往返、文本摘要、退出码 0/1、`--out`、`sys.argv` 回退、未知选项 → 2；
- **`src/**` 零改动**（`git diff --quiet -- src/ pyproject.toml uv.lock` 通过）；未设 mutmut 批次（无 `src/` 新模块）；
- 文档：本卡 + `docs/evidence/card-9-21-commodity-source-probe.md` + `docs/task-cards/README.md` 9-21 行。

### 7.2 验证数据

- `uv run pytest tests/test_probe_commodity_sources.py -q --no-cov` → **22 passed**；
- 全量：`uv run pytest -q` → **3287 passed / 分支覆盖 99.64%**；
- `ruff check .` 0 error / `ruff format --check .`（426 files）/ `mypy .` 0 issue（249 files）/ `lint-imports` 11 kept；
- `uv run python scripts/probe_commodity_sources.py --help` → 可用（不触网）。

### 7.3 本机实测（2026-12-20T09:07:18Z，`uv run python scripts/probe_commodity_sources.py --out …`）

| key | target | status | 耗时 | bytes | head（前 80 字；GBK 已回退解码） |
|---|---|---|---|---|---|
| sina_quote | RB0,M0 | 200 | elapsed_ms=212 | 454 | `var hq_str_RB0="螺纹钢连续,145957,3538.00,3556.00,3484.00,3544.00,3486.00,3487.00,348` |
| eastmoney_seats | datacenter | 200 | elapsed_ms=172 | 114 | `{"version":null,"result":null,"success":false,"message":"报表配置不存在,RPT_FUTU_POSITI` |
| exchange_rank | shfe | 200 | elapsed_ms=231 | 175123 | `<!DOCTYPE html> … <title>上海期货交易所</title>` |
| exchange_rank | dce | 412 | elapsed_ms=161 | 2590 | HTML（412 Precondition Failed） |
| exchange_rank | czce | 412 | elapsed_ms=402 | 2718 | HTML（412） |
| warehouse_receipt | shfe | 404 | elapsed_ms=174 | 4832 | HTML（候选页 URL 不对） |
| warehouse_receipt | dce | 412 | elapsed_ms=151 | 2705 | HTML（412） |
| warehouse_receipt | czce | 412 | elapsed_ms=374 | 2706 | HTML（412） |
| multi_month | RB2605,M2605 | 200 | elapsed_ms=103 | 43 | `var hq_str_RB2605=""; var hq_str_M2605="";` |
| eastmoney_kline | 113.rbm | `ERR:RemoteProtocolError` | elapsed_ms=144 | 0 | `-` |
| eastmoney_kline | 114.mm | `ERR:RemoteProtocolError` | elapsed_ms=176 | 0 | `-` |

### 7.4 逐类判定（D4：能撑哪一层；可达 = 可接入，不可达 = BLOCKED，不猜）

| 类 | 支撑层 | 判定 |
|---|---|---|
| `sina_quote` | 实时报价（最新价 / 高 / 低 / 成交量） | **可接入**：200，GBK 正常解出中文名与数值；**字段含义未逐一定义**（head 只截 80 字）→ 接入卡须先做一份完整串实测（照 9-13 的 JSONP 先例） |
| `eastmoney_seats` | 龙虎榜席位（`net_long_change` / `net_short_change`） | **BLOCKED（端点可达、报表名不存在）**：HTTP 200 但 body 是 `success:false` + `报表配置不存在,RPT_FUTU_POSITIONRANK` → 候选报表名错，需另找 reportName 或换端点 |
| `exchange_rank` | 持仓排名（席位兜底源） | **部分可达**：`shfe` 首页 **200**（站点可达，持仓排名页本身**未验证**）；`dce` / `czce` **412**（与 9-13 一致）⇒ 只有 SHFE 值得继续找页，DCE / CZCE **BLOCKED（412）** |
| `warehouse_receipt` | 供给端（仓单 / 库存） | **全部 BLOCKED**：`shfe` 404（候选页路径不对，站点本身 200 可达）；`dce` / `czce` 412 |
| `multi_month` | 期限结构（近远月价差） | **BLOCKED（符号不存在）**：200 但 `var hq_str_RB2605=""; var hq_str_M2605="";` → 候选月份代码无效，需按主力 / 月份规则重新生成候选（本卡不猜） |
| `eastmoney_kline` | 日线对照 | **BLOCKED**：两个 secid 均 `ERR:RemoteProtocolError`，**与 9-13 记录一致**（复测复现） |

**结论**：商品侧目前**能立刻接的真源只有新浪实时报价**（`quote` 层）；**席位**、**仓单 / 库存**、**期限结构**都还没定位到可用端点/报表名/合约代码。
下一张接入卡之前应再做一轮**定向定位**（东财 reportName 枚举、SHFE 持仓排名页路径、SHFE 仓单页路径、月份合约代码规则），而不是猜着接。

### 7.5 本机 vs runner（D5）

- 本卡**未加 workflow**；9-16 的 9 项清单**不含**商品源 ⇒ runner 侧**无对照数据**（不猜、不写「应与本机相同」）；
- 时间维度的分歧已记录：9-13 当时本机对 `www.shfe.com.cn` 是 **SSL 证书校验失败**，本次（2026-12-20 09:07Z）
  `https://www.shfe.com.cn/` **200** ⇒ 以本次为准并保留旧记录；`www.dce.com.cn` **412 两次一致**。

## 8. 修订记录（2026-12-20 二次调研 → 由卡 9-23 / 9-24 / 9-25 落地）

> 本卡 §7 的判定是**当时（09:07Z）**按 6 类候选 URL 跑出来的；二次调研（GitHub `akfamily/akshare` 源码 +
> 交易所官网 + 本机复测）发现多条 BLOCKED 是**候选 URL / 报表名 / 合约月份选错**，不是源不可用。
> 正式结论以卡 9-23（席位）、9-24（全合约/期限结构）、9-25（库存）为准。

| 类 | 本卡 §7 原判 | 二次调研复核（2026-12-20） |
|---|---|---|
| `sina_quote` | 可接入 | **不变**（200，GBK 正常解码） |
| `multi_month` | BLOCKED（符号不存在） | **误判：候选月份过期** —— 活跃月份是 `RB2701/2703/2705…`（实测 13 个合约）；改用 `qihuohangqing.js` 的 mark（螺纹钢 = `lwg_qh`）+ `getHQFuturesData` → **200**（卡 9-24） |
| `eastmoney_seats` | BLOCKED（报表名不存在） | 结论不变：东财 datacenter **没有**期货持仓排名报表（6 个 `RPT_FUTU_*` 候选名全 `code 9501`）→ 改为**新浪龙虎榜** `vFutures_Positions_cjcc.php`（**200**，卡 9-23） |
| `exchange_rank` | SHFE 200 / DCE·CZCE 412 | SHFE `pm20261218.dat` 实测 **200**（JSON `o_cursor`，卡 9-23）；DCE `memberDealPosi/batchDownload` POST 仍 **412**（瑞数反爬）；CZCE `FutureDataHolding.xlsx` 静态文件本机 **200**（xlsx 解析另卡） |
| `warehouse_receipt` | 全部 BLOCKED | SHFE 旧 `.dat` 确于 2025-11-18 下线（404）→ 新版网页 `stockdata/dailystock_{date}/ZH/all.html` **200**；CZCE `FutureDataWhsheet.xlsx` **200**；DCE `wbillWeeklyQuotes` POST 仍 412；**绕行**：东财 `RPT_FUTU_STOCKDATA` **200**（卡 9-25） |
| `eastmoney_kline` | BLOCKED（RemoteProtocolError） | 结论不变：带 akshare 的 `ut/forcect/iscca` 参数复测仍断连；`push2` 行情同样断 |

附：合约列表 / 期限结构现成方案见卡 9-24；库存（供给端）现成方案见卡 9-25。
