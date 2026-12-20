# 卡 9-24 · 商品全合约与期限结构：新浪全合约接口（node 映射）+ `roll_yield` 纯函数

- **状态**：✅ 已完成（2026-12-20；`services/sources/sina_contracts.py` 93 stmts / 30 branches **98%** + `services/roll_yield.py` 77 stmts / 24 branches **100%**；真机 `mark_for("螺纹钢")=lwg_qh`、13 个合约、`roll_yield=-0.0532 → CONTANGO`（RB2703/RB2705）；全量 **3512 passed / 99.61%**；`batch55` 273:0（2 等价已记录））
- **前置**：9-21（`multi_month` 判 BLOCKED 的卡）、9-13（新浪源先例）、4-6（`commodity` 的 `term_structure` / `roll_yield` 字段）、9-23（同批源接入，可并行）
- **预估**：0.5–1d

## 0. 背景（2026-12-20 二次调研）

9-21 用 `hq.sinajs.cn/list=RB2605,M2605` 探到 `var hq_str_RB2605="";` → 判 BLOCKED。调研查明**根因是候选月份过期**：
今天（12 月）活跃月份是 `RB2701 / RB2703 / RB2705 …`（实测 13 个合约，含连续合约 `RB0`）。
另一个现成接口一次就给出**该品种全部可交易合约 + 最新价 + 持仓量**：

- 品种 → node（mark）映射：`GET https://vip.stock.finance.sina.com.cn/quotes_service/view/js/qihuohangqing.js`
  （GBK；**是 JS 不是 JSON**：`ARRFUTURESNODES = { czce : ['郑州商品交易所', ['PTA', 'pta_qh', '16'], …] }`；
  螺纹钢 = `['螺纹钢', 'lwg_qh', '21']`，**node 要用 `lwg_qh` 而不是 `21`**——实测 `node=21` 返回 `[]`）；
- 全合约：`GET https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/Market_Center.getHQFuturesData`
  `?page=1&sort=position&asc=0&node={mark}&base=futures` → **200** 数组，每项含
  `symbol / exchange / name / trade / high / low / volume / position / tradedate / …`；
- 期限结构公式（akshare `futures_roll_yield.py` 现成）：取主力/次主力两个合约，
  `roll = ln(P_near / P_far) / 月数 × 12`（正 = 近月贵 = 贴水 → BACKWARDATION，与 4-6 fixture
  `annualized_roll_yield=0.118 → BACKWARDATION` 的符号一致）。

## 1. 目标

1. 新增 `services/sources/sina_contracts.py`：`qihuohangqing.js` 的 **node 映射** + `getHQFuturesData` 的**全合约报价**；
2. 新增 `services/roll_yield.py`（**纯函数、零 I/O**）：从全合约里选 near/far、算年化展期收益率、判 `term_structure`；
3. 只出客户端 + 纯函数，**不接适配器 / 引擎**（接线与规则源另卡）。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/sources/sina_contracts.py`（新）：`MARKS_URL` / `CONTRACTS_URL` / `HEADERS` /
  `SymbolMark`（name / mark）/ `parse_marks(js)` / `ContractQuote`（symbol / exchange / name / trade / high / low /
  position / volume / trade_date）/ `parse_contracts(payload)` / `SinaContractsClient(transport).fetch_marks()` /
  `.fetch_contracts(mark)` / `.mark_for(name)`；
- [ ] `src/structure_sentinel/services/roll_yield.py`（新，纯函数）：`MonthPair`（near / far / months）/
  `is_continuous(symbol)` / `pick_pair(quotes)` / `annualized_roll_yield(near_price, far_price, months)` /
  `term_type(value)` / `term_signal(quotes)`；
- [ ] `tests/test_sources_sina_contracts.py`（新）、`tests/test_roll_yield.py`（新）；
- [ ] `scripts/mutmut_scope.py`：新增 `batch55`（上述两模块 + 两测试）；
- [ ] 文档：本卡 + 证据 + `docs/task-cards/README.md` 9-24 行。

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] 不改 `services/adapters/commodity.py`、`services/sources/exchange.py`、`services/sources/eastmoney.py`；
- [ ] 不改 `engine/**`、`models/**`、`services/thresholds.py`、`pyproject.toml` / `uv.lock`；
- [ ] 不接交易所官方合约表（SHFE `ContractBaseInfo{date}.dat` / CZCE `FutureDataReferenceData.xml`）——另卡；
- [ ] 不用 `hq.sinajs.cn` 单合约报价（9-21 已探）；不抓日线（9-13 已有）；不引新依赖、不做定时 / 落盘。

## 4. 裁决 (Constraints)

- **D1｜node 映射必须正则取三元组**：`qihuohangqing.js` 是**非合法 JSON**（单引号 + 未加引号键）→ 用
  `re.findall(r"\[\s*'([^']+)'\s*,\s*'([^']+)'\s*,\s*'?\d*'?\s*\]", text)` 取 `(中文名, mark)`；解码走
  `HttpTextTransport.get_text`（GBK）；解析出 0 条 / 目标品种不存在 → `DataSourceError("sina_contracts.marks …")`；
- **D2｜全合约接口**：`CONTRACTS_URL` + `params={"page": "1", "sort": "position", "asc": "0", "node": mark, "base": "futures"}`；
  头带 `Referer: https://finance.sina.com.cn/futuremarket/`；顶层是**数组** → 用 `HttpValueTransport.get_json_value`
  （`get_json` 只收对象）；`mark` 不能为空（否则 `SnapshotValidationError`，不请求网络）；
- **D3｜`ContractQuote` 校验（不填 0）**：`symbol` 必须匹配 `^[A-Za-z]{1,2}\d{0,4}$`；`trade` / `high` / `low` /
  `position` / `volume` 是**字符串数字**→ `float`，缺失或非数字 → `DataSourceError("sina_contracts.contracts[i].…")`；
  `position` 允许 0；`tradedate` 原样带出（`YYYY-MM-DD`）；
- **D4｜选合约对**：`is_continuous(symbol)` = 无 4 位月份后缀（`RB0` 连续、`RB2705` 不是）→ 连续合约**不进**期限结构；
  `pick_pair`：只在真实合约里按 `position` **降序**取前 2 个 → 不足 2 个返回 `None`（不猜）；再按 `(year, month)`
  升序定为 near / far，`months = (fy − ny) × 12 + (fm − nm)`（必须 > 0，否则 `None`）；
- **D5｜公式与符号**：`annualized_roll_yield = ln(P_near / P_far) / months × 12`；
  `> 0` → `BACKWARDATION`、`< 0` → `CONTANGO`、`== 0` → `FLAT`（与 `tests/fixtures/exchange_quote_rb.json`
  的 `0.118 → BACKWARDATION` 同符号）；任一价格 `<= 0` → `None`；**价格用 `trade`（最新价）**——新浪的
  `close / settlement` 盘中是 `0.00`；文档必须写明这是**估算口径**（非结算价），不接引擎阈值；
- **D6｜纯函数边界**：`roll_yield.py` 零 I/O、不取当前时间；`term_signal(quotes)` 任一步给不出 → 返回 `None`（不猜）；
  错误前缀 `sina_contracts.…`；不缓存、不落盘；新浪注意采集频率（一次调用只发一次请求）。

## 5. 验收标准 (Acceptance Criteria)

- [x] 两模块单测通过 <!-- check: uv run pytest tests/test_sources_sina_contracts.py tests/test_roll_yield.py -q --no-cov -->
- [x] 真实读数写入本卡 §7（`RB` 的 mark、合约数、主力/次主力、roll_yield 与 term_structure） <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('docs/task-cards/card-9-24-commodity-contracts-term-structure.md').read_text(encoding='utf-8'); sys.exit(0 if 'lwg_qh' in t and 'RB2705' in t and 'status=200' in t else 1)" -->
- [x] 适配器与两个占位源未触碰 <!-- check: git diff --quiet -- src/structure_sentinel/services/adapters/commodity.py src/structure_sentinel/services/sources/eastmoney.py src/structure_sentinel/services/sources/exchange.py -->
- [x] 引擎 / 模型 / 阈值 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异 `batch55`：survived = 0（或全部等价并逐条记录；变异不写 `check`，按惯例不勾）

## 6. 回退方案

删 `services/sources/sina_contracts.py`、`services/roll_yield.py` 与两个测试文件；`mutmut_scope.py` 去 `batch55`；
`docs/task-cards/README.md` 去 9-24 行。

## 7. 修订记录与验收数据（实现期）

### 7.1 改动清单

- `src/structure_sentinel/services/sources/sina_contracts.py`（新）：`MARKS_URL` / `CONTRACTS_URL` / `HEADERS` /
  `SymbolMark` / `ContractQuote` / `parse_marks`（**逐行**正则取 `['中文名', 'mark', …]`，跳过 `//` 注释行）/
  `parse_contracts` / `SinaContractsTransport(Protocol)`（`get_bytes` + `get_json_value` 两个端口）/
  `SinaContractsClient(transport)`（`fetch_marks` / `mark_for(name)` / `fetch_contracts(mark)`）；
- `src/structure_sentinel/services/roll_yield.py`（新，纯函数）：`MonthPair` / `TermSignal` / `is_continuous` /
  `pick_pair` / `annualized_roll_yield` / `term_type` / `term_signal`；
- 测试：`tests/test_sources_sina_contracts.py`、`tests/test_roll_yield.py`（具体例数见 §7.4）；
- `scripts/mutmut_scope.py`：新增 `batch55`（两模块 + 两测试）；
- 文档：本卡 + 证据 + `docs/task-cards/README.md` 9-24 行。

### 7.2 实现期修正（两处，均来自真机第一跑）

1. **JS 响应头不带 charset**：`qihuohangqing.js` 是 `Content-Type: application/javascript`（**无 charset**），
   走 `get_text` 会被 httpx 按 utf-8 解成乱码、`mark_for("螺纹钢")` 找不到 → 改 **`get_bytes` + utf-8 严格失败回退
   gb18030**（与 9-21 `head_text` 同一手法）；
2. **JS 条目有 3 元组也有 4 元组**（如 `['黄金', 'hj_qh', '19', 'futures.fu_dig2']`），且文件尾部有 `//` 注释掉的
   交易所块 → 正则放宽为 `['中文名', 'mark', …]`（第三段之后允许任意非括号内容），并**跳过 `//` 注释行**
   （测试断言注释块里的 `现货` 不出现在结果里）；
3. **去掉 `cast(HttpValueTransport, …)`** → 改为本模块的 `SinaContractsTransport(Protocol)`（`get_bytes` +
   `get_json_value` 两个端口；`HttpxTransport` 天然满足）—— 顺带消掉 `cast(None, …)` 这类**运行时无作用**的等价变异；
4. **`parse_marks` 逐行解析**（不再把过滤后的行 `join` 回一个大串）—— 去掉了「换行连接符被改」的等价变异。

### 7.3 真实读数（2026-12-20 09:4xZ，`螺纹钢`）

- 品种映射：`sina_contracts marks` **status=200**（11,169 B，267 ms）→ `mark_for("螺纹钢") == lwg_qh`；
- 全合约：`sina_contracts contracts` **status=200**（5,989 B，171 ms）→ **13 个合约**：
  `RB0, RB2705, RB2703, RB2701, RB2707, RB2710, RB2704, RB2702, RB2706, RB2709, RB2711, RB2708, RB2712`；
- `pick_pair` → `MonthPair(near='RB2703', far='RB2705', months=2)`（连续合约 `RB0` 被剔除；按 `position` 取前 2 后按月份排序）；
- `term_signal` → `roll_yield=-0.0532426701945082`（= `ln(2917/2943)/2×12`，RB2703 2917 / RB2705 2943）、
  `term_structure='CONTANGO'`（远月贵）、`near='RB2703'`、`far='RB2705'`、`months=2`；
- ⚠️ 口径：用 `trade`（最新价）而非结算价，是**估算**；不接引擎阈值。

### 7.4 验证数据

- 子集：`uv run pytest tests/test_sources_sina_contracts.py tests/test_roll_yield.py -q --no-cov` → **96 passed**
  （`test_sources_sina_contracts.py` 64 + `test_roll_yield.py` 32）；
- 全量：`uv run pytest -q --cov-report=json` → **3512 passed / 99.61%**（分支覆盖门槛 97%）；
  `services/sources/sina_contracts.py` **98%**（93 stmts / 30 branches）、`services/roll_yield.py` **100%**（77 stmts / 24 branches）；
- `uv run ruff check .` → **All checks passed**；`uv run ruff format --check .` → **443 files already formatted**；
  `uv run mypy .` → **Success: no issues found in 261 source files**；
  `uv run lint-imports` → **116 files / 369 dependencies / 11 contracts kept / 0 broken**；
  `scripts/coverage_guard.py`（逐文件 ≥90%）与 `scripts/diff_coverage.py`（改动行 ≥95%）均退出码 0；
- **架构铁律**：`services/roll_yield.py` 的 docstring 原写 `RB2705` / `RB0` → 触发
  `tests/test_architecture.py::test_engine_layer_has_no_instrument_names`（services 顶层禁词含 `RB2`）→
  改成中性占位 `AB2705` / `AB0`（**只改注释，行为零变化**；全量复跑通过）。

### 7.5 变异 `batch55`（`sina_contracts.py` + `roll_yield.py`）

- 首跑 `survived = 3`：`parse_marks` 的 `continue → break`（当时 fixture 的注释行正好是最后一行，`break`
  恰好不改变结果 → **真缺口**）+ `_decode` 两处 codec 名大小写（等价体）；
- 修法：**只补测试、不动实现**——新增 `test_parse_marks_keeps_parsing_after_commented_line`
  （注释行在中间、后面还有品种；断言强度只增不减，没有删断言 / skip / mock 核心逻辑）→ 杀掉 `continue/break`；
- 复跑 `uv run python scripts/mutmut_scope.py --run batch55` → **273 个变异体，survived = 2**，全部为等价变异体：

| 变异体 | 变化 | 为什么等价 |
|---|---|---|
| `x__decode__mutmut_3` | `body.decode("utf-8")` → `body.decode("UTF-8")` | Python codec 名大小写不敏感（`codecs.lookup` 会归一化），解码结果逐字节相同 |
| `x__decode__mutmut_9` | `body.decode("gb18030", errors="replace")` → `body.decode("GB18030", errors="replace")` | 同上 |

> 按仓库惯例，变异行不写 `check`、不勾选。
