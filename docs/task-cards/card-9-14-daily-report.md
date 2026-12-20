# 卡 9-14 · 每日分析与策略日报（结构快照 + 日线波段 setup → Markdown / JSON）

- **状态**：✅ 已完成（2026-12-20；`services/daily_report.py` 153 stmts/24 branches **100%** + `scripts/daily_report.py`（子进程扫描 / 波段取数 / `--out` / `--json`）；全量 2988 passed / 99.60%；`batch49` **365:1**（1 个等价，见 §7.5）；样例见 §7.4）
- **前置**：9-15（波段 setup 纯函数）、8-3 / 8-5（两个扫描脚本）、8-1（Binance 现货日线）、8-15（新浪美股日线）、9-13（新浪期货日线）
- **预估**：0.5–1d

## 0. 背景与已实测的可行路径（2026-12-20）

「分析」目前只有两个扫描脚本各出一份文本/JSON，「策略（波段）」只有 9-15 的纯函数
`evaluate_swing_setups`——**没有任何命令把两段拼成一份日报**（9-15 §2 写明「不写日报脚本（那是卡 9-14）」）。

2026-12-20 用一次性 driver 已实测这条路径可行（本次没改仓库任何文件，临时脚本只在 `%TEMP%`）：

| 段 | 命令 / 调用 | 实测（2026-12-20 02:56Z） |
|---|---|---|
| 加密结构 | `uv run python scripts/scan_spot_market.py --top 10 --sleep 0.4` | 10/10 跑通、**0 TRADE**（6 WAIT_CONFIRMATION + 4 NO_TRADE） |
| 美股结构 | `uv run python scripts/scan_us_market.py --top 20 --sleep 0.4 --verify off` | 20 个：ok=17、error=3（新股日线不足 250 根）、**2 TRADE**（LLY SHORT / MU LONG） |
| 日线波段 | Binance 1d（`services.history.fetch_range`）+ `SinaUsClient` + `SinaFuturesClient` → `swing_metrics` / `evaluate_swing_setups` | 22 行（10 加密 + 10 美股 + 2 商品）；命中：BTC/ETH/NVDAB/MSFTB/COINB `TREND_PULLBACK`-SHORT、AVGO/META `DONCHIAN_BREAKOUT`-LONG、GOOGL/GOOG/NVDA/TSM/M `RSI2_REVERSION`-SHORT |

数据体检（已排除误报）：`RSI2=100` 是真的（AAPL 最近两日 +0.66%/+2.75%、BTC 12-18→12-19 连涨）；
BTC 当日未收盘那根日线已按 8-3 D2 丢弃。

本卡把这条一次性路径固化成「一条命令 + 可复算 + 缺数据如实标注」。

## 1. 目标

1. 新增 `src/structure_sentinel/services/daily_report.py`（**纯函数、零 I/O**）：日报数据结构、扫描 `--json` 行解析、
   波段行构造、Markdown / JSON 渲染；
2. 新增 `scripts/daily_report.py`（编排）：结构快照段 → **子进程**调用两个既有扫描脚本并解析 `--json`；
   波段段 → 直接调 9-15 纯函数（取数复用 8-1 / 8-15 / 9-13 的客户端）；固定的「缺口与免责」段；
3. 任一段失败不阻断整份日报：失败写进报告（行级 `error=` / 段级 `error`）+ `logging.warning`；
4. 支持 `--out <path>`（写文件）与 `--json`（机读），默认把 Markdown 打到 stdout；
5. 交付一份 2026-12-20 的真实样例报告（`docs/reports/`）。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/daily_report.py`（新）：`ReportMeta` / `DecisionRow` / `DecisionSection` / `SwingRow` /
  `DailyReport` / `DISCLAIMER_LINES` / `parse_scan_rows` / `summarize_decisions` / `swing_row` / `failure_swing_row` /
  `render_markdown` / `render_json`
- [ ] `scripts/daily_report.py`（新）：`main(argv, *, runner=…, fetchers=…, clock=…)`；默认取数（Binance 1d / 新浪美股 /
  新浪期货）+ `CRYPTO_PAIRS` / `US_SYMBOLS` / `FUTURES_SYMBOLS` 三个 universe 常量
- [ ] `tests/test_services_daily_report.py`（新）：解析（好行 / 坏行）、汇总、波段行（含 `error`）、Markdown / JSON 渲染
  （空段 / 段失败 / 多行 / 多命中）
- [ ] `tests/test_daily_report.py`（新）：`main()` 注入 fake runner / fetchers 的组装、`--out` 落盘、`--json`、退出码、
  单标失败不阻断、universe 与注册表一致
- [ ] `scripts/mutmut_scope.py`：新增 `batch49`（`services/daily_report.py` + `tests/test_services_daily_report.py`）
- [ ] `docs/task-cards/card-9-14-daily-report.md`（本卡）、`docs/evidence/card-9-14-daily-report.md`（证据）、
  `docs/task-cards/README.md`（9-14 行）
- [ ] `docs/reports/card-9-14-daily-report-2026-12-20.md`（真实样例）

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] 不改 `engine/**`、`models/**`、`services/thresholds.py`、`pyproject.toml` / `uv.lock`
- [ ] 不改 `scripts/scan_spot_market.py` / `scripts/scan_us_market.py`（只作为子进程调用，**不 import 它们的内部函数**）
- [ ] 不改 `src/structure_sentinel/services/swing_setups.py`（只调用）
- [ ] 不做定时（cron / GitHub Actions 另卡）、不发通知、不接实盘 / 不下单、不改任何默认阈值
- [ ] 不提交「每天一份」的自动产物（只提交本卡这一份样例）

## 4. 裁决 (Constraints)

- **D1｜渲染层纯函数**：`services/daily_report.py` 不发请求、不读文件、不取当前时间（`generated_at` 由调用方传入）→
  可离线测、可被 `mutmut` 打；标题层级固定 H1 → H2 → H3，表格先表头后分隔行（标准 Markdown 表）；
- **D2｜结构快照只走子进程 + `--json`**：`scripts/daily_report.py` 以
  `[sys.executable, "scripts/scan_spot_market.py", "--top", N, "--sleep", S, "--json"]` 与
  `[sys.executable, "scripts/scan_us_market.py", "--top", N, "--sleep", S, "--verify", "off", "--json"]` 调用，
  只解析 stdout 的 JSON 数组；**非 0 退出 / 非 JSON → 段级 `error`**（不抛、不静默）；美股固定 `--verify off`
  （SEC 校验对日报非必需，省 20 次请求，不额外加开关）；
- **D3｜行解析严格**：`parse_scan_rows(payload)` 只认数组；非数组 / 行非对象 / 缺 `rank`（int）/ `symbol`（str）/
  `decision`（str）→ `SnapshotValidationError("daily_report…")`；可缺键（`direction` / `no_trade_reason` / `odds` /
  `reward_risk` / `market_cap_usd` / `error`）一律回落 `-`，`market_cap_usd` 是 float 才渲染成 `mcap=…B`；
  `decision == "ERROR"` 的行把 `error` 原样带出；
- **D4｜波段段取数可注入 + universe 锁死**：三个 loader 经 `fetchers` 参数注入（默认：Binance 日线 / 新浪美股日线 /
  新浪期货日线，**逐字复用** 8-1 / 8-15 / 9-13 的客户端与参数）；单标异常（`DataSourceError` /
  `SnapshotValidationError`）→ 该行 `error=` + `logging.warning`，不阻断；未收盘的最后一根日线丢弃（同 8-3 D2）；
  `CRYPTO_PAIRS` = `btc`/`eth` + 8 个现货代币的 `symbol`（与注册表逐字一致，测试锁死防漂移）；
  `US_SYMBOLS` = `AAPL, GOOGL, GOOG, NVDA, MSFT, AMZN, AVGO, TSM, META, TSLA`；`FUTURES_SYMBOLS` = `RB, M`；
- **D5｜退出码**：`0` = 报告已产出（**允许含 ERROR 行 / 失败段**）；`1` = 三段全失败（两个扫描段都有段级 `error`
  且波段段没有任何非 error 行）——报告仍照写（`--out` 照落盘），退出码只用于外部告警；`2` = 参数非法（argparse 默认）；
- **D6｜缺口与免责是常量**：`DISCLAIMER_LINES`（加密 `funding=n/a`、`macro=n/a`；美股 `gex/etf/macro/funding=n/a`；
  L3 燃料 = `volume_profile(proxy)`；7-x 默认阈值回测 FAIL、修正 R 基准后样本外最好 PF≈1.17；**不构成任何买卖建议**）
  由 `services/daily_report.py` 提供并**每份报告都带**（不许因为「数据齐了」就漏）；
- **D7｜`--json` 机读**：`{"meta": {...}, "sections": [...], "swing": [...], "notes": [...]}`，键稳定、
  `sort_keys=True`、`ensure_ascii=False`，必须能被 `json.loads` 原样读回；`--out` 写的就是当前格式的文本
  （UTF-8，`newline="\n"`）。

## 5. 验收标准 (Acceptance Criteria)

- [x] 渲染 / 解析 / 编排单测通过 <!-- check: uv run pytest tests/test_services_daily_report.py tests/test_daily_report.py -q --no-cov -->
- [x] 脚本 `--help` 可用（不触网） <!-- check: uv run python scripts/daily_report.py --help -->
- [x] 引擎 / 模型 / 阈值 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock -->
- [x] 两个扫描脚本与 9-15 模块未触碰 <!-- check: git diff --quiet -- scripts/scan_spot_market.py scripts/scan_us_market.py src/structure_sentinel/services/swing_setups.py -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异 `batch49`：survived = 0（或全部为等价并逐条记录理由；变异不写 `check`，按仓库惯例不勾）

## 6. 回退方案

删 `src/structure_sentinel/services/daily_report.py`、`scripts/daily_report.py`、两个测试文件与样例报告；
`scripts/mutmut_scope.py` 去掉 `batch49`；`docs/task-cards/README.md` 去掉 9-14 行。

## 7. 修订记录与验收数据（实现期）

### 7.1 改动清单

- `src/structure_sentinel/services/daily_report.py`（新，**153 stmts / 24 branches，覆盖 100%**）：
  `ReportMeta` / `DecisionRow` / `DecisionSection` / `SwingRow` / `DailyReport` / `DISCLAIMER_LINES` /
  `parse_scan_rows`（严格形状）/ `summarize_decisions` / `swing_row`（调 9-15 的 `swing_metrics` + `evaluate_swing_setups`）/
  `failure_swing_row` / `render_markdown` / `render_json`（`sort_keys=True`、`ensure_ascii=False`）+ 私有渲染/解析辅助；
- `scripts/daily_report.py`（新）：`main(argv, *, runner=…, fetchers=…, clock=…)`、`run_scan`（子进程 + **600s 超时** +
  `PYTHONIOENCODING=utf-8`）、`crypto_daily` / `us_daily` / `futures_daily`、`CRYPTO_PAIRS` / `US_SYMBOLS` /
  `FUTURES_SYMBOLS`、`_scan_args` / `_run_scan_section` / `_swing_rows` / `_produced` / `_emit`；
- `tests/test_services_daily_report.py`（新，**53 例** / 24 个用例函数，含 parametrize）与
  `tests/test_daily_report.py`（新，**22 例** / 17 个用例函数）；
- `scripts/mutmut_scope.py`：新增 `batch49`；
- 文档：`docs/task-cards/README.md` 9-14 行、本卡 + 证据、`docs/reports/card-9-14-daily-report-2026-12-20.md`（真实样例）。

### 7.2 验证数据

- 子集：`uv run pytest tests/test_services_daily_report.py tests/test_daily_report.py -q --no-cov` → **75 passed**；
- 全量：`uv run pytest -q` → **2988 passed / 分支覆盖 99.60%**；本卡新增模块 `services/daily_report.py` **100%**；
- `ruff check .` / `ruff format --check .`（388 files） / `mypy .`（229 files） / `lint-imports`（11 kept, 0 broken）全绿；
- `uv run python scripts/daily_report.py --help` → 可用（不触网）；
- `engine/**`、`models/**`、`services/thresholds.py`、`pyproject.toml`、`uv.lock` 零改动；
  `scripts/scan_spot_market.py` / `scripts/scan_us_market.py` / `services/swing_setups.py` 未触碰。

### 7.3 实现期修正

- **子进程编码（真网跑样例时发现）**：`run_scan` 用管道收 stdout，Windows 下子进程按本地代码页（GBK）写 →
  美股 ERROR 行的中文（`bars: SPCX 只有 132 根日线（需要 250）`）变乱码；修法：子进程注入
  `PYTHONIOENCODING=utf-8`（`CHILD_ENV`），并加断言锁住（`seen["encoding"] == "utf-8"`）；
- **子进程超时**：按卡 6b 纪律 `subprocess.run(..., timeout=…)`（`SCAN_TIMEOUT_S = 600.0`），
  `TimeoutExpired` 与 `OSError` 一并折成段级 `error`（有 parametrize 用例）。

### 7.4 真实样例（2026-12-20 03:26Z，`docs/reports/card-9-14-daily-report-2026-12-20.md`）

- 加密 Top-10：`scanned=10 ok=10 error=0 trade=0`；
- 美股 Top-20：`scanned=20 ok=17 error=3 trade=2`（LLY SHORT odds 5.236 rr 1.77；MU LONG odds 157.941 rr 2.80；
  SPCX/ANT/SKHY 日线不足 250 根 → ERROR 行带原因）；
- 日线波段 22 行（10 加密 + 10 美股 + 2 商品）：命中 `BTCUSDT/NVDAB/MSFTB/COINB`·`TREND_PULLBACK`-SHORT、
  `ETHUSDT/TSM` 双命中、`AVGO/META` `DONCHIAN_BREAKOUT`-LONG、`GOOGL/GOOG/NVDA/M` `RSI2_REVERSION`-SHORT。

### 7.5 变异 `batch49`（`services/daily_report.py`，365 变异体）

- **首轮**：**365 / 341 killed / survived = 24**，全是**测试看得见的缺口**（不是实现错）：
  - `x_swing_row__mutmut_10/11/23/24`：`sma20|sma50|sma200|… = None` —— 30 根样本下这些字段本就是 `None`，
    断言 `row.sma50 == metrics.sma50` 恒真；→ 改成 210 根序列让 8 个指标**全部非 None**并逐字段断言 + `is not None`；
  - `x__decision_row__mutmut_60..88`（10 个）：`_text(item.get("no_trade_reason"))` 等键被改名 → 回落 `-`，
    而首轮 full-row 用例里 `no_trade_reason`/`error` 本就写的 `-` ⇒ 无从区分；→ 新增
    `test_optional_text_keys_map_one_to_one`（5 个可选键各自映射且**其余键仍是 `-`**）；
  - `x_render_markdown__mutmut_2/3/5/19/23/25` 与 `x__markdown_section__mutmut_2/7/13`：标题/空行/顺序被改
    （如 `""` → `"XXXX"`）—— 原测试只做 `in lines` 子串断言；→ 改成**整份 Markdown 逐字相等**
    （正常报告 1 份 + 段失败报告 1 份）；
  - `x_render_json__mutmut_18`：见下（等价）。
- **复跑**（只重跑了受测试改动影响的 365 个变异体）：**365 / 364 killed / survived = 1**，唯一幸存为**等价变异**：
  - `x_render_json__mutmut_18`：`ensure_ascii=False` → `ensure_ascii=None`；
    `json.encode_basestring` 的分支条件是 `if self.ensure_ascii:`，`None` 与 `False` 同为假值 ⇒ **输出逐字节相同**，
    任何合法输入都无法区分（实现侧也已按 D7 固定写 `ensure_ascii=False`）。
- 结论：本卡新代码**非等价幸存 = 0**。

