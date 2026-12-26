# 卡 8-17 · ETF 份额快照（自建 `data/history/etf_shares`，份额 = Assets ÷ Price 估算）

- **状态**：✅ 已完成（2026-12-18）｜stockanalysis 页面解析 + `etf_shares` JSONL 快照（`shares_est = assets ÷ price`、`flow_usd_est = Δshares × price`、同日覆盖、原子写）+ `scripts/snapshot_etf_shares.py`；`batch42` 234:3（全等价）；全量 2752 passed / 99.64%
- **前置**：8-15（jsonl 同日覆盖 + 原子写先例）、**8-16**（新增的 `HttpTextTransport` / `HttpxTransport.get_text`）
- **预估**：0.5–1d
- **来源**：卡 8-14 遗留调研（ETF 真源不可得 → 改「自建份额快照」）

## 0. 问题与实测

- 「ETF 净流入」的经典口径 = **每日份额（shares outstanding）变化 × NAV**。免费源逐个试过：
  - `etf.com` / `etfdb` / ICI → 403（Cloudflare）；`Invesco` → 406；`NYSE` → 404；iShares `.ajax` CSV → 200 但返回 HTML 壳；
  - SSGA 每日 holdings xlsx 可达（200）但**不含 Shares Outstanding / Net Assets**（已解压 `sharedStrings` 验证）；
  - `stockanalysis.com/etf/<ticker>/` **可达（200）**：HTML 里有
    `Shares Out` 行（**两位有效数字**，SPY = `1.03B`，只够 sanity）、`Assets` 行（`$716.07B`）、价格元素
    （`<div class="text-4xl font-bold ...">727.39</div>`，`At close: …` 旁边）。
- 精度推算：`shares_est = assets_usd ÷ price` ≈ 716.07e9 / 727.39 ≈ 984.4M；Assets 精度 ±$5M ⇒ 份额 ±~7k（**~0.0007%**），
  足以算日度份额变化（SPY 日度申赎通常是若干个 50k 股创建单位）——**D1：用估算份额，`Shares Out` 文本仅作 sanity 留痕**。
- 语义：ETF 级才有「净流入」；**个股（NVDA 等）不适用** ⇒ 本卡只做 ETF 级数据快照，不接 `us_stock`。

## 1. 目标

`scripts/snapshot_etf_shares.py --tickers SPY,QQQ,IVV`：抓 stockanalysis 页面 → 解析（price / Assets / Shares Out）→
`shares_est = assets_usd / price` → 写 `data/history/etf_shares/<TICKER>.jsonl`（同日覆盖、原子写）→
用「上一交易日份额」算 `flow_usd_est = (shares_est − prev_shares_est) × price`，stdout 一行摘要。

## 2. 修改范围 (In-Scope)

- [ ] 新增 `src/structure_sentinel/services/sources/stockanalysis.py`：
  - 常量 `ETF_URL_TEMPLATE = "https://stockanalysis.com/etf/{ticker}/"`、`REQUEST_HEADERS`（浏览器 UA + `Accept: text/html`）
  - `parse_scale_number(text) -> float`（`1.03B` → `1.03e9`、`$716.07B` → `716070000000.0`、`12.3M` / `1,234.5K` 支持；非法 → `DataSourceError`）
  - `EtfFacts`（`@dataclass(frozen=True, slots=True)`：`price` / `assets_usd` / `shares_out_text` / `shares_est`）
  - `parse_etf_page(html: str) -> EtfFacts`：三个正则（`Assets</td>…$…`、`Shares Out</td>…`、`text-4xl font-bold…>价格<`）；
    缺任一 → `DataSourceError`（不猜）；`shares_est = assets_usd / price`（`price <= 0` → `DataSourceError`）
  - `StockAnalysisEtfClient`：`fetch(ticker) -> EtfFacts`（用 8-16 的 `HttpTextTransport.get_text`）
- [ ] 新增 `src/structure_sentinel/services/etf_shares.py`：
  - `EtfShareSnapshot`（`day` / `shares_est` / `flow_usd_est: float | None`）
  - `estimate_net_flow(prev_shares, shares, price) -> float`（纯函数）
  - `record_snapshot(path, *, day, facts) -> EtfShareSnapshot`：读 JSONL（`{"date","shares_est","price","assets_usd","shares_out_text"}`
    或已含 `flow_usd_est`；不存在 = 空；坏行 `ValueError`）→ 同日覆盖 → 上一记录（`date < day` 的最后一条）算 `flow_usd_est`
    （无上一条 → `None`）→ 临时文件 + `Path.replace` 原子写
- [ ] 新增 `scripts/snapshot_etf_shares.py`：`--tickers`（默认 `SPY,QQQ,IVV`）、`--out-dir`（默认 `data/history/etf_shares`）、
  `--day`（默认今天 UTC）；模块级 `_transport()` 工厂（测试打桩点）；逐票 `ticker=… shares_est=… flow_usd_est=…`，
  单票失败 `ERROR: …` 继续；退出码 0（至少一票成功）/ 2（全部失败或参数错）
- [ ] `.gitignore`：加 `data/history/etf_shares/`（运行期落盘，不入库）
- [ ] 测试：`tests/fixtures/stockanalysis_spy.html`（从真页面截取的最小片段：Assets 行 / Shares Out 行 / 价格 div）；
  `tests/test_sources_stockanalysis.py`（`parse_scale_number` 矩阵、页面解析、缺字段 / 坏数 / 非正价格 → 精确错误、请求 URL/headers）；
  `tests/test_etf_shares.py`（首日 `flow=None`、次日 flow 公式、同日覆盖、坏行 `ValueError`、原子写、文件逐字）；
  `tests/test_snapshot_etf_shares_cli.py`（FakeTransport 注入：多票、单票失败继续、退出码、摘要）
- [ ] `scripts/mutmut_scope.py`：`batch42`（`services/sources/stockanalysis.py` + `services/etf_shares.py`；测试：上述 3 个测试文件）
- [ ] 文档：`data/history/README.md`（加「ETF 份额快照」命令 + 估算口径/精度）、
  `docs/config_reference.md` §11.5（ETF 快照命令与落盘目录）、`docs/task-cards/README.md` 8-17 行、卡片 + 证据

## 3. 非任务范围 (Out-of-Scope) —— 绝对不要碰

- [ ] **不接 `us_stock` / `CapitalFlow` / `funding_flow`**（个股无 ETF 语义；ETF 级消费另卡）
- [ ] 不改 `models/**`、`engine/**`、`thresholds.py`、`gex.py`、`iv_history.py`
- [ ] 不引新依赖（只复用 8-16 的 `HttpTextTransport` + 现有 httpx）；不改 `http.py`（8-16 已改完）
- [ ] 不做历史回填（stockanalysis 只给当前快照；历史只能自建快照逐日累积 —— 从上线日起）
- [ ] 不写任何「付费/被 403 的源」兜底（etf.com / etfdb / ICI / Invesco / iShares 一律不接）

## 4. 裁决 (Constraints)

- **D1**：`shares_est = assets_usd / price`（**估算**，非发行人官方份额）；`Shares Out` 文本（两位有效数字）只作 sanity 留痕；
  精度：Assets ±$5M ⇒ 份额 ±~7k（~0.0007%）
- **D2**：日度净流入估算 `flow_usd_est = (shares_est − prev_shares_est) × price`（`prev` = `date < day` 的最后一条；无则 `None`）；
  同日重跑覆盖、原子写
- **D3**：解析失败 → `DataSourceError`（严格，不猜）；单票失败不阻断其它票；退出码 0（至少一票）/ 2（全失败/参数错）
- **D4**：快照落盘 `data/history/etf_shares/<TICKER>.jsonl`（gitignore；`--out-dir` 可覆盖；测试打桩到临时目录）
- **D5**：依赖 8-16 的 `HttpTextTransport`（本卡不新增传输口）

## 5. 验收标准 (Acceptance Criteria)

- [x] stockanalysis 解析用例 <!-- check: uv run pytest tests/test_sources_stockanalysis.py -q --no-cov -->
- [x] etf_shares 纯函数 / 落盘用例 <!-- check: uv run pytest tests/test_etf_shares.py -q --no-cov -->
- [x] 快照 CLI 用例 <!-- check: uv run pytest tests/test_snapshot_etf_shares_cli.py -q --no-cov -->
- [x] 8-15 / 8-16 回归 <!-- check: uv run pytest tests/test_iv_history.py tests/test_sources_finra.py tests/test_adapters_us_stock.py -q --no-cov -->
- [x] 模型 / 引擎 / 阈值 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/models/ src/structure_sentinel/engine/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock -->
- [x] 注册表只增不减（≥18；9-36/9-50 扩池后 91） <!-- check: uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())>=18, a()" -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异 `batch42`：survived = 3（全部等价，已逐条记入 §7.3；无自动 check 标注，按既有卡片惯例不勾）


## 6. 回退方案

删 `stockanalysis.py` / `etf_shares.py` / `scripts/snapshot_etf_shares.py` / `.gitignore` 行 / 测试与文档/卡片/证据；
回退后仓库不产生 `data/history/etf_shares/`，其它行为不变。

## 7. 修订记录与验收数据（实现期）

### 7.1 改动清单

- `services/sources/stockanalysis.py`（新）：常量 `ETF_URL_TEMPLATE` / `REQUEST_HEADERS` / `SCALE` / `TICKER_PATTERN` / `PRICE_PATTERN`；
  `EtfFacts`；`parse_scale_number`（`$` / 千分位 / K·M·B·T，大小写均可；非法 → `DataSourceError`）；
  `parse_etf_page`（按 Assets → Shares Out → 价格 顺序检查；`price <= 0` 报错；`shares_est = assets_usd / price`）；
  `StockAnalysisEtfClient.fetch(ticker)`（ticker 校验 `^[A-Z][A-Z0-9.-]*$` → 小写进 URL；走 8-16 的 `HttpTextTransport.get_text`）；
- `services/etf_shares.py`（新）：`EtfShareSnapshot`；`estimate_net_flow(prev, shares, price)`；
  `record_snapshot(path, day=, facts=)`（读 JSONL → `prev` = 日期更早中最新一条 → 同日覆盖 → 原子写；返回含 flow 的快照）；
  坏行 `ValueError` 带 1 起算行号；
- `scripts/snapshot_etf_shares.py`（新）：`--tickers`（默认 `SPY,QQQ,IVV`）/ `--day` / `--out-dir` / `--base-url`；
  逐票 fetch + record；单票失败打 `ERROR:` 行并继续；摘要 `ticker=… day=… shares_est=… flow_usd_est=…`；全失败 exit 2；
- `.gitignore`：加 `data/history/etf_shares/`；
- fixtures：`tests/fixtures/stockanalysis_spy.html`（真页面最小片段：Assets / Shares Out / 价格 div）；
- 测试：`tests/test_sources_stockanalysis.py`（28 条）、`tests/test_etf_shares.py`（18 条）、`tests/test_snapshot_etf_shares_cli.py`（7 条）；
- `scripts/mutmut_scope.py`：`batch42`（`stockanalysis.py` + `etf_shares.py`；3 个测试文件）；
- 文档：`data/history/README.md` §8（ETF 份额快照命令与精度）、`docs/config_reference.md`（8-17 段）、README 8-17 行。

### 7.2 裁决执行与备注

- **D1**：`shares_est = assets_usd / price`（**估算**；`Shares Out` 文本仅作 sanity 留痕）；
- **D2**：`flow_usd_est = (shares_est − prev_shares_est) × price`，`prev` = 日期更早中最新一条（乱序回填也取对）；同日覆盖、原子写；
- **D3**：缺字段 / 坏数字 / `price <= 0` → 精确 `DataSourceError`；单票失败不阻断其它票；均失败 exit 2；
- **D4**：落盘 `data/history/etf_shares/<TICKER>.jsonl`（gitignore；`--out-dir` 可覆盖；测试用 `tmp_path`）；
- **D5**：复用 8-16 新增的 `HttpTextTransport`；**未改** `http.py`；
- 口径提示（如实）：价格用的是页面**收盘价**（不是 NAV）；`flow_usd_est` 是「份额变化 × 收盘价」的近似（溢价/折价噪声未建模）；
- 未做（按 §3）：不接 `us_stock` / `CapitalFlow` / L4；不做历史回填。

### 7.3 变异 `batch42`（`stockanalysis.py` + `etf_shares.py`，234 变异体）

- **234 变异体 / 231 killed（🎉173 + 🤔58）/ survived = 3**（3.04 mutations/s）；首轮 survived=21 → 处置（新增用例杀掉 18 个）：
  - `stockanalysis.py` 6 个：`parse_scale_number` 的 `lstrip` 多剥字母（补「`"X123"` → 报错」）、
    `replace(" ", "")` 被改（补「`"1 234.5"` → 1234.5」）；`parse_etf_page` 的 `price <= 0.0` 被改 `<= 1.0`
    （补「亚 1 美元价格合法」用例）；`_ticker_of` 的两处 `raise ValueError(None)`（补「错误消息逐字」断言）；
  - `etf_shares.py` 12 个：`_previous_shares` 的 `max(..., key=…)` 被改（补「多条更早记录取最晚一条」用例）；
    `_upsert` 的 `or True`（同日覆盖用例补「另一日行不被覆盖」断言）；`_write_atomic` 的 `parents` 三种被改
    （补「嵌套目录自动创建」用例）；`encoding=None / 省略` 与 `ensure_ascii` 三种被改（补「非 ASCII 文本按 UTF-8 原样落盘且可读回」用例）；
- 重跑后 3 个幸存体**均为等价**：
  - `etf_shares._read_records__mutmut_5` 与 `_write_atomic__mutmut_28`：`encoding="UTF-8"` —— Python codec 名大小写不敏感，与 `"utf-8"` 完全同义；
  - `etf_shares._write_atomic__mutmut_9`：`json.dumps(..., ensure_ascii=None, ...)` —— `ensure_ascii` 在 json 里按真值判断，`None` 为假 ⇒ 与 `ensure_ascii=False` 逐字节相同。

### 7.4 验证数据

- 全量 `uv run pytest -q`：**2752 passed / 分支覆盖 99.64%**；`stockanalysis.py` / `etf_shares.py` 覆盖率 100%；
  `ruff check`（All checks passed）/ `ruff format --check`（344 files）/ `mypy`（214 files）/
  `lint-imports`（11 kept, 0 broken）全绿；
- 受影响子集（8-17 三个测试文件）：**53 passed**（含本轮补的 6 条变异回填用例 / 参数）；
- 未做（按 §3）：不接 `us_stock` / `CapitalFlow` / L4；不做历史回填；不碰付费/被 403 的源。

