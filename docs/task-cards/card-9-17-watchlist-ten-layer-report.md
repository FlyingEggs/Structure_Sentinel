# 卡 9-17 · 全品种十层日报 v2（注册表 18 个逐品种：十层 + 闸门 + 波段 → 富信息）

- **状态**：✅ 已完成（2026-12-20；`services/watchlist_report.py` 138 stmts/28 branches **100%** + `scripts/watchlist_report.py`；样例 18 品种（WAIT 7 / NO_TRADE 7 / ERROR 4）；全量 3048 passed / 99.61%；`batch50` **219:1**（1 个等价，见 §7.5））
- **前置**：9-14（日报脚本 + 富渲染骨架）、9-15（波段 setup）、6c（`run_decision` 组合根）、8-11/8-13/9-13（各适配器 live）
- **预估**：1.5–2d

## 0. 背景（用户 2026-12-20 的诉求）

> 我设的那些品种（币圈 + 美股 + 国内商品期货），每天自动走十层框架筛选，配合策略；满足「观察」或
> 「适合进场」时在报告里体现，内容要丰富：理由、风险、盈亏比例和幅度等；商品期货只看主力连续，换月我自己处理。

**现状盘点（代码事实）**：

| 资产类 | 注册品种 | 十层 live | 说明 |
|---|---|---|---|
| 加密（10） | `btc` `eth` `paxg` `xaut` `nvda_b` `tsla_b` `aapl_b` `msft_b` `mstr_b` `coin_b` | ⚠️ 需 `COINGLASS_API_KEY` | `build_source(api_key or "")` → 无 key 时 CoinGlass 请求 401 → `DataSourceError`；Binance 公共行情可替代做「L3=volume_profile 代理」路径（8-1/8-2 口径） |
| 美股（4） | `nvda` `msft` `googl` `tsla` | ✅ | GEX(CBOE) + 三源日线 + IV 分位 + FINRA 镜像；ETF 占位降级 `None`；宏观/日历需 `FRED_API_KEY` |
| 商品（2） | `rebar`(RB0) `soybean_meal`(M0) | ❌ | 日线/脆弱性已通（9-13）；`_quote()`（`exchange.example.test`）与席位（`eastmoney.example.test`）仍占位 → `require_number(quote,"last")` 失败 |
| 金属（2） | `gold` `xag` | ❌ | exchange / CFTC / ETF 三源全是 `*.example.test` 占位，且无 bars |

**9-14 日报不满足这个诉求**：它的结构段是「市值榜 Top-N」不是注册表；波段段是固定 22 行；
**没有逐品种跑 `run_decision`（十层 + 闸门）**，也没有 R:R / 幅度 / 仓位 / 闸门原因 / 缺口层号这些富字段。

## 1. 目标

1. 新增 `src/structure_sentinel/services/watchlist_report.py`（**纯函数、零 I/O**）：
   - `InstrumentRow`（字段见 §4 D1）；`risk_reward(entry, stop, take_profit) -> (rr, risk_pct, reward_pct)`；
   - `tier_of(row)`：`TRADE` / `NEED_CONFIRM` / `WAIT` / `NO_TRADE` / `ERROR` 五档（**唯一事实来源**）；
   - `render_markdown` / `render_json`：重点候选段（TRADE / NEED_CONFIRM / WAIT，逐条富卡片）+ 其余一行摘要表 +
     口径与免责（复用 `daily_report.DISCLAIMER_LINES`，外加一行「商品只认主力连续，换月由人工处理」）。
2. 新增 `scripts/watchlist_report.py`（编排）：默认遍历 `available_instruments()`（18 个）→ 逐品种 `run_decision`
   （与 `--plan` **同一条组合根**）+ 9-15 波段 → 输出 Markdown / JSON；单品种失败不阻断；
   `--instruments`（子集过滤）、`--out`（md）、`--out-json`、`--swing-bars`。
3. 加密无 `COINGLASS_API_KEY` 时的**回退路径**（§4 D4）：Binance 公共 K 线 + `volume_profile` 代理 + `run_pipeline` +
   `evaluate_gate`；行内 `notes` 标注降级项（不假装十层全开）。
4. 真实样例 `docs/reports/card-9-17-watchlist-2026-12-20.md`（18 品种：14 个出十层、商品/金属如实 `ERROR` 标原因、
   波段 22 行照出）。
5. `scripts/mutmut_scope.py`：新增 `batch50`（`services/watchlist_report.py` + 其单测）。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/watchlist_report.py`（新）
- [ ] `src/structure_sentinel/models/analysis.py`（改，**仅 `DecisionView` 追加 `direction: str = "-"`**，带默认值保持旧构造点兼容）
- [ ] `src/structure_sentinel/app/decision.py`（改，`run_decision` 填 `direction=executable.direction`；渲染逻辑不动）
- [ ] `scripts/watchlist_report.py`（新）
- [ ] `tests/test_decision.py`（改，`render_json` 的键序断言补 `direction` + 一条 `run_decision` 填 direction 的断言）
- [ ] `tests/test_services_watchlist_report.py`（新）：RR/分档/渲染（富卡片、空段、error 行、Markdown 逐字、JSON 往返）
- [ ] `tests/test_watchlist_report.py`（新）：注入 fake decision runner + 波段 fetcher → 18 品种循环、子集过滤、
  单品种失败不阻断、加密无 key 回退、`--out`/`--out-json`、退出码 0/1/2
- [ ] `scripts/mutmut_scope.py`：`batch50`
- [ ] 文档：本卡 + 证据 + `docs/task-cards/README.md` 9-17 行 + `docs/reports/card-9-17-watchlist-2026-12-20.md`

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] 不改 `engine/**`、`models/`（**只有 `analysis.py` 允许加 `direction` 字段**；`contracts.py`/`market.py`/`errors.py`/`ports.py` 不动）、`services/thresholds.py`、`pyproject.toml` / `uv.lock`
- [ ] 不改 9-14 的 `scripts/daily_report.py` / `services/daily_report.py`，不改 9-15 的 `services/swing_setups.py`
- [ ] 不改两个扫描脚本（`scan_spot_market.py` / `scan_us_market.py`）
- [ ] 不补数据源（金属 gold/xag 三源、商品 quote/rules/seats 是另卡）；不把 `example.test` 占位换成假数据
- [ ] 不做定时（卡 9-18）、不做通知、不下单、不生成合约月份/不判换月

## 4. 裁决 (Constraints)

- **D1｜`InstrumentRow` 字段（渲染层的稳定契约）**：`instrument` / `asset_class` / `symbol` / `decision` / `direction` /
  `no_trade_reason` / `entry` / `stop_loss` / `take_profit` / `reward_risk`(rr) / `risk_pct` / `reward_pct` /
  `position_size_pct` / `leverage` / `confidence` / `gate_status` / `gate_reason` / `data_gaps`(tuple) /
  `swing_hits`(tuple) / `notes`(tuple) / `error`；缺失一律 `None` / `-`（**不填 0**）；
- **D2｜R:R 与幅度口径**（与 `scan_us_market._reward_risk` 同）：`rr = |tp − entry| / |entry − stop|`；
  `risk_pct = |entry − stop| / entry × 100`；`reward_pct = |tp − entry| / entry × 100`；
  `entry <= 0` 或 `|entry − stop| == 0` 或任一价缺失 → 三者全 `None`；
- **D3｜十层只走 `run_decision`**：每品种 `DecisionRequest(snapshot_path=data/sample_snapshot.json, source="live",
  instrument=…, api_key=os.environ.get("COINGLASS_API_KEY"), transport=…, clock=…)`；**不在报告脚本里自己拼引擎/闸门**，
  唯一例外是 D4 的加密回退；
- **D4｜加密无 key 回退（八层代理口径）**：`api_key` 缺失时，加密品种用
  `services.history.fetch_range(interval="1h", …已收盘 K 线，同 8-3 D2 丢弃未收盘)` →
  `build_engine_inputs(bars, zones_from_bars=True)[-1]` → `replace(..., constraints=CRYPTO_CONSTRAINTS)` →
  `run_pipeline(engine_input, get_params(instrument), now=…)` →
  `evaluate_gate(plan, GateContext(…, session=adapter.session_state(now), live=False, blackout=False))`；
  行 `notes` 固定写 `l3=volume_profile(proxy)`、`capital(L4 未生效)`；**有 key 时一律走 `run_decision`**（两路不混）；
- **D5｜分档 `tier_of`**：`error` 非空 → `ERROR`；`decision == "TRADE"` → `TRADE`；`gate_status == "NEED_CONFIRM"` →
  `NEED_CONFIRM`；`decision == "WAIT_CONFIRMATION"` → `WAIT`；`decision == "NO_TRADE"` → `NO_TRADE`；其余 → `ERROR`；
- **D6｜商品只认主力连续**：波段取数用 `sina_futures`（`RB`→`RB0`、`M`→`M0`）；**不读** `main_contract()` /
  `next_rollover_date`，报告里写一行「主力连续，换月人工处理」；`--instruments` 可任意子集，默认全部注册表；
- **D7｜输出**：`--out`（Markdown）与 `--out-json`（机读）可独立给；都不给 → Markdown 打 stdout；
  JSON `{"meta": {...}, "instruments": [...], "notes": [...]}`，`sort_keys=True`、`ensure_ascii=False`、
  `json.loads` 可回读；写文件 UTF-8 + `newline="\n"`（父目录自动建）；
- **D8｜退出码**：`0` 产出（允许含 ERROR 行）；`1` 全部品种失败；`2` 参数非法。
- **D9｜方向从组合根来（实现期补）**：`models/analysis.DecisionView` 原本**没有 `direction` 字段**（只有 `entry/stop/…`），
  而本卡 D1 要展示方向；按「先改卡再改代码」在 `DecisionView` 末尾追加带默认值 `direction: str = "-"`，
  `app/decision.run_decision` 填 `direction=executable.direction`（`render_text` 不改，旧输出逐字不变；
  `render_json` 因 `asdict` 多一个键，`tests/test_decision.py` 的键序断言同步补 `direction`）。**不猜方向**：不从
  `entry/stop` 反推。

## 5. 验收标准 (Acceptance Criteria)

- [x] 渲染 / 分档 / RR 单测 + 编排单测通过 <!-- check: uv run pytest tests/test_services_watchlist_report.py tests/test_watchlist_report.py -q --no-cov -->
- [x] 脚本 `--help` 可用（不触网） <!-- check: uv run python scripts/watchlist_report.py --help -->
- [x] 引擎 / 模型（除 `analysis.py`）/ 阈值 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/contracts.py src/structure_sentinel/models/market.py src/structure_sentinel/models/errors.py src/structure_sentinel/models/ports.py src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock -->
- [x] 9-14 / 9-15 / 两个扫描脚本未触碰 <!-- check: git diff --quiet -- scripts/daily_report.py scripts/scan_spot_market.py scripts/scan_us_market.py src/structure_sentinel/services/daily_report.py src/structure_sentinel/services/swing_setups.py -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异 `batch50`：**219:1**（复跑 survived = 1，为等价变异，见 §7.5；变异不写 `check`，按惯例不勾）

## 6. 回退方案

删 `services/watchlist_report.py`、`scripts/watchlist_report.py`、两个测试文件与样例报告；
`mutmut_scope.py` 去 `batch50`；`docs/task-cards/README.md` 去 9-17 行。

## 7. 修订记录与验收数据（实现期）

### 7.1 改动清单

- `src/structure_sentinel/services/watchlist_report.py`（新，纯函数）：`InstrumentRow` / `RiskReward` / `NO_RISK_REWARD` /
  `WatchlistReport` / `WATCHLIST_NOTES` / `FOCUS_TIERS` / `risk_reward` / `tier_of` / `render_markdown` / `render_json`；
- `src/structure_sentinel/models/analysis.py`（改，D9）：`DecisionView` 末尾追加 `direction: str = "-"`；
- `src/structure_sentinel/app/decision.py`（改）：`run_decision` 填 `direction=executable.direction`；
- `scripts/watchlist_report.py`（新）：`main(argv, *, decide=…, swing=…, clock=…, env=…)`、`build_decider`（路由）、
  `decide_live` / `decide_crypto_proxy`、`build_row`、`default_swing`、`_crypto_daily` / `_us_daily` / `_futures_daily`、
  `_crypto_hourly`、`_resolve_instruments`、`_parse` / `_validate` / `_write`；
- 测试：`tests/test_services_watchlist_report.py`（新，**21 例**）、`tests/test_watchlist_report.py`（新，**17 例**）、
  `tests/test_decision.py`（改：`render_json` 键序补 `direction` + `test_run_decision_maps_every_field` 加
  `view.direction == "SHORT"`）；
- `scripts/mutmut_scope.py`：新增 `batch50`；
- 文档：`docs/task-cards/README.md` 9-17 行、本卡 + 证据、`docs/reports/card-9-17-watchlist-2026-12-20.md`（真实样例）。

### 7.2 验证数据

- 子集：`uv run pytest tests/test_services_watchlist_report.py tests/test_watchlist_report.py -q --no-cov` → **38 passed**
  （21 + 17）；`tests/test_decision.py` 81 passed（D9 后仍全绿）；
- 全量：`uv run pytest -q` → **3048 passed / 分支覆盖 99.61%**；`services/watchlist_report.py` **100%**（138 stmts / 28 branches）；
  `models/analysis.py`、`app/decision.py` 仍 100%；
- `ruff check .` / `ruff format --check .`（398 files） / `mypy .`（235 files） / `lint-imports` 全绿；
- `uv run python scripts/watchlist_report.py --help` → 可用（不触网）。

### 7.3 真实样例（2026-12-20 04:20Z，`uv run python scripts/watchlist_report.py --out … --out-json …`）

- 18 个注册品种全覆盖：**WAIT 7 / NO_TRADE 7 / ERROR 4**（TRADE 0、NEED_CONFIRM 0 —— 周日美股闭市、加密未确认）；
- 加密 10 个走 **D4 代理口径**（无 `COINGLASS_API_KEY`）：`btc` / `eth` / `mstr_b` / `nvda_b` / `paxg` / `xaut` WAIT（`L6_NOT_CONFIRMED`），
  `aapl_b` / `coin_b` / `msft_b` / `tsla_b` NO_TRADE（`L5_ODDS_BELOW_THRESHOLD`）；行 notes 明写
  `l3=volume_profile(proxy)`、`capital(L4 未生效)`、`无 COINGLASS_API_KEY → Binance 代理口径`；`data_gaps = macro, events, capital, fragility`；
- 美股 4 个走 `run_decision`：`tsla` WAIT（闸门 `REJECT：OUTSIDE_TRADING_HOURS`）；`nvda` / `msft` / `googl` NO_TRADE
  （`L3_NO_DIRECTIONAL_BIAS`）；`data_gaps = macro`（本机无 `FRED_API_KEY`；ETF 流向/FINRA 镜像降级为 `None`，warning 已记录）；
- 金属 `gold` / `xag` 与商品 `rebar` / `soybean_meal`：`ERROR`（`DataSourceError: 网络请求失败：[SSL: UNEXPECTED_EOF…]`，
  即 `*.example.test` 占位源；**波段行仍照出**——商品 2 个用新浪主力连续 `RB0`/`M0`，金属无日线源 → 命中为空）；
- 波段命中（9-15）：`btc` RSI2_REVERSION/SHORT、`eth` 双命中、`nvda_b` TREND_PULLBACK/SHORT（与 9-14 日报同口径一致）。

### 7.4 实现期修正（D9）

`DecisionView` 原本没有 `direction`（只有 entry/stop/tp），而 D1 要求展示方向；按「先改卡再改代码」在 `DecisionView`
末尾加了带默认值 `direction: str = "-"`，`run_decision` 透传 `executable.direction`；`render_text` 未改（旧文本输出逐字不变），
`render_json` 因 `asdict` 多一个键，`tests/test_decision.py` 的键序断言同步补 `direction`。**不从 entry/stop 反推方向**。

### 7.5 变异 `batch50`（`services/watchlist_report.py`，219 变异体）

- **首轮**：**219 / 215 killed / survived = 4**（3 个测试缺口 + 1 个等价）：
  - `x_risk_reward__mutmut_7`：`entry <= 0.0` → `<= 1.0` —— 没有「(0,1) 区间入场价」的用例 → 新增
    `test_risk_reward_accepts_small_positive_entry`（0.5 / 0.4 / 0.6 → rr 1.0、风险与目标各 20%）；
  - `x__cell__mutmut_18/19`：`replace("\r", " ")` → `"XX\rXX"` / `"XX XX"` —— 转义用例只喂了 `\n` 没喂 `\r`
    → 用例里 instrument 改成 `"x|y\nz\rw"`（断言 `x\|y z w`）；
  - `x_render_json__mutmut_15`：`ensure_ascii=False` → `None`（等价，同 9-14 §7.5：`json` 判 `if self.ensure_ascii:`，
    `None` 与 `False` 同为假值 ⇒ 输出逐字节相同）。
- **复跑**（只重跑受测试改动影响的 219 个变异体）：**219 / 218 killed / survived = 1**（上述等价变异）。
- 结论：本卡新代码**非等价幸存 = 0**。

