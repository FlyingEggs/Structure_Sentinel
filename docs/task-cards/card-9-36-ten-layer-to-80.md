# 卡 9-36 · 十层结论扩到池 80（「80 品种全带 ten_layer」）——**分阶段批准：阶段 A 已交付，B / C / D 待批**

- **状态**：🚧 进行中（用户 2026-12-22 先批**阶段 A**（crypto 8）→ 已交付；阶段 B（us +46）/ C（commodity +18）/ D（配套）**待批**）
- **前置**：9-17（十层日报）、4-5（us_stock adapter）、4-6/9-13（commodity adapter + 新浪日线）、8-1（现货代币）、9-21/9-23（商品席位源）、8-9/8-15（CBOE GEX/IV）、8-16（FINRA 镜像）、9-35（每日预处理）
- **预估**：**3–4 天**（建议分 3 阶段批准；见 §8）

## 0. 现状（2026-12-22）

- 池 80 = crypto 10 + us 50 + commodity 20；**注册表只有 18 个品种**能用 `watchlist_report` 跑十层：
  `btc / eth / paxg / xaut / 8 个代币化股票（nvda_b 等）/ nvda / msft / googl / tsla / rebar / soybean_meal / gold / xag`
  → 与池重合 **8 个**（BTCUSDT、ETHUSDT、GOOGL、MSFT、NVDA、TSLA、M、RB），其余 **72 个只有日线**、`ten_layer=MISSING`。
- 需要新增登记的 72 个：**crypto 8**（BNBUSDT/XRPUSDT/SOLUSDT/TRXUSDT/HYPEUSDT/ZECUSDT/LINKUSDT/ADAUSDT）+
  **us 46**（AAPL、GOOG、GOOGL 之外…含 BRK_A/BRK_B、3 只新股 SPCX/SKHY/ANT）+ **commodity 18**（HC/MA/TA/SA/FG/V/CF/I/SR/PP/EG/JM/LH/AG/AL/OI/UR/CU）。

## 1. 要做什么（分工量）

| 阶段 | 内容 | 关键改动 | 预估 |
|---|---|---|---|
| **A · crypto 8** | 8 个币接入十层：`CryptoAdapter` 复用（Binance 1h + volume_profile 代理，与 btc/eth 同链路） | `adapters/btc.py` 或新参数表 + `data/instruments/*.json` 8 份；确认 Binance 永续 funding 覆盖（无永续的品种 funding 降级） | **0.5–1 天** |
| **B · us 46** | 46 只美股接入：`UsStockAdapter`（东财/腾讯/新浪三源日线已通用；market 取池 JSON 的 f13） | `adapters/us_stock.py::US_INSTRUMENTS` 46 项 + `data/instruments/*.json`；CBOE root 映射（如 BRK_B→BRK.B）；GEX/IV/ETF/FINRA 逐项**可缺失降级** | **1–1.5 天** |
| **C · commodity 18** | 18 个商品接入：`CommodityAdapter`（新浪期货日线/期限结构通用） | **`CONTRACT_MULTIPLIERS` 要人工补 18 个乘数**（影响名义额→L2/L3 计算，必须核对）；交易所规则（涨跌停/保证金）与席位源覆盖核对（CZCE/DCE 席位 9-21 实测 412 → 大多数品种 L3 席位会**降级为缺失**） | **1–1.5 天** |
| **D · 配套** | ①`watchlist_report` 串行 18→80：耗时约 **8–15 分钟/轮**（现在 18 个 ~2 分钟）→ 需并发+限流或分批；②邮件 18 块 → 80 块（正文 ~2200 行）→ 建议「详情只展开重点档，其余一行」；③9-17 默认 `--instruments` 全注册表：CLI/样例/测试要更新；④受影响变异批次（6/8-1/us_stock/commodity/…）复跑 | `scripts/watchlist_report.py`、`services/watchlist_report.py`、`services/email_digest.py`（选择性）、测试/样例/卡 | **0.5–1 天** |

## 2. 风险（必须如实告知）

1. **结论质量会"变水"**：72 个新品里，多数没有 CBOE 期权（GEX/IV 缺）、没有 FINRA 镜像覆盖、没有 ETF 流向、
   部分没有 funding/席位/宏观对齐 → 它们的十层会以 `data_gaps=[...]` 的**降级形态**给出，大量落在 `NO_TRADE / ERROR / 不确定`；
   **"80 个都有十层" ≠ "80 个都有同等质量的结论"**。
2. **商品乘数是唯一"人工事实"**：18 个乘数填错会静默影响名义额（L2/L3），需要逐一核对交易所合约表（我无法凭记忆保证）。
3. **运行成本/负载**：守护进程每工作日 16 个 slot 各跑一轮十层 → 80 品种若每轮 8–15 分钟，需重新设计刷新频率（如每小时只重算重点档 / 每天全量 1 次 + 重点增量）；否则会长期占满本机与上游（东财/新浪限流、CBOE 频率）。
4. **新股/边角标的**：`SPCX / SKHY / ANT` 在 8-4 就属"新股"（东财取数失败，当时记为 error）；东财/腾讯/新浪三源可能仍取不到日线 → 只能给 `ERROR` 行。
5. **邮件体量与可读性**：80 个详情块 ~2200 行纯文本；不调整排版会很难读（D 阶段的建议修改 9-33 的 D2 口径）。
6. **回归面大**：注册表是 CLI 默认值、架构/契约测试、变异批次（batch6/8-1/…）都按注册表长度断言；新增 72 项要同步改测试基线。

## 3. 建议（推荐 B 方案，分阶段批准）

1. **先只批阶段 A（crypto 8）**：同一适配器/数据源、风险最低、当天可验证；看一轮真实效果再决定 B/C。
2. B/C 各自单独批准；C 阶段需要你提供或确认「18 个商品合约乘数」（或授权我按交易所公开合约表填并标注来源）。
3. D 阶段的"邮件只展开重点档"会改 9-33 的渲染口径，需要你一句话确认。

## 4. 非任务范围（无论哪阶段）

- 不改 `engine/**`、`models/**`、`services/thresholds.py`、`pyproject.toml`/`uv.lock`；
- 不改 AI 叙事层判定口径（`ai_narrative` 仍只按 `ten_layer`/`bars` 读；`_is_focus` 分支②的去留另问）；
- 不引新数据源/新依赖（沿用已接入的东财/腾讯/新浪/CBOE/FRED/FINRA/Binance）；
- 不做实盘、不改 `LiveTrader`。

## 5. 阶段 A 验收标准（机器判定）

- [x] 阶段 A 单测通过 <!-- check: uv run pytest tests/test_adapters.py tests/test_adapters_binance_spot.py tests/test_adapters_crypto_majors.py tests/test_instrument_params_snapshot.py tests/test_daily_report.py tests/test_watchlist_report.py -q --no-cov -->
- [x] 8 个新币已登记且走 CryptoAdapter <!-- check: uv run python -c "import sys; from structure_sentinel.services.adapters import adapter_for, available_instruments; from structure_sentinel.services.adapters.btc import CryptoAdapter; names=('bnb','xrp','sol','trx','hype','zec','link','ada'); ok=set(names)<=set(available_instruments()) and all(isinstance(adapter_for(n), CryptoAdapter) for n in names); sys.exit(0 if ok else 1)" -->
- [x] `SPOT_INSTRUMENTS` 未被稀释（9-14「加密 10」口径不变） <!-- check: uv run python -c "import sys; from structure_sentinel.services.adapters.binance_spot import SPOT_INSTRUMENTS as S; sys.exit(0 if len(S)==8 and 'bnb' not in S else 1)" -->
- [x] 真实联调 8/8 非 ERROR 且样例已归档 <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('docs/reports/card-9-36-stage-a-crypto8.md').read_text(encoding='utf-8'); ok=all(n in t for n in ('bnb','xrp','sol','trx','hype','zec','link','ada')) and t.count('WAIT_CONFIRMATION')>=8 and '| ERROR' not in t; sys.exit(0 if ok else 1)" -->
- [x] 上游（9-14/9-17/9-28/9-30/9-34）零改动 <!-- check: git diff --quiet -- src/structure_sentinel/services/daily_report.py scripts/daily_report.py scripts/watchlist_report.py src/structure_sentinel/services/watchlist_report.py src/structure_sentinel/services/bars_pool.py src/structure_sentinel/services/market_packet.py scripts/build_packets.py src/structure_sentinel/services/ai_narrative.py -->
- [x] 引擎 / 模型 / 阈值 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异 `batch6` / `batch14` 复跑：survived = 0 或逐条记录等价（`adapters/__init__.py` 改动；变异行不写 `check`、按惯例不勾）

## 6. 回退

按阶段回退：删对应 `US_INSTRUMENTS`/`COMMODITY_INSTRUMENTS`/乘数/`data/instruments/*.json` 新增项与测试；
恢复 `scripts/watchlist_report.py` 默认范围。

## 7. 实测读数（阶段 A，2026-12-22）

- 注册表 **18 → 26**：新增 `bnb/xrp/sol/trx/hype/zec/link/ada`（`binance_spot.MAJOR_INSTRUMENTS` + `data/instruments/<name>.json` 8 份，参数 = `spot_params` = btc 加密默认）；
  `__init__.py::_REGISTRY` 用同一 `CryptoAdapter` 工厂注册；**`SPOT_INSTRUMENTS` 未动**（9-14「加密 10」口径不变）。
- **真实联调**（`watchlist_report --instruments bnb,…,ada`，无 `COINGLASS_API_KEY` → 9-17 D4 代理口径）：
  **8/8 非 ERROR**，全部 `WAIT_CONFIRMATION / NONE / gate APPROVE`，`data_gaps=[macro, events, capital, fragility]`、`error=null`；
  样例 `docs/reports/card-9-36-stage-a-crypto8.md`。
- 测试：新增 `tests/test_adapters_crypto_majors.py`（35 例）；`test_adapters.py` 注册表清单 18→26 + 新增「8 币走 CryptoAdapter」1 例；
  `test_instrument_params_snapshot.py` 金标 14→22（`MAJOR_SYMBOLS`）；相关子集 **207 passed**。
- 后续影响（待 `latest.json` 刷新后）：`with_ten_layer` 预计 **8 → 16**（+ 这 8 个 `*USDT`）。
- **接线实测（20:50 digest slot 刷新后）**：
  - `data/state/latest.json` = **26 品种**（20:54:33，守护进程 20:50 轮）；
  - `build_packets --watchlist-json data/state/latest.json` → `written=80 / with_bars=80 /` **`with_ten_layer=16`**
    （`BTCUSDT/ETHUSDT/BNBUSDT/XRPUSDT/SOLUSDT/TRXUSDT/HYPEUSDT/ZECUSDT/LINKUSDT/ADAUSDT` + `GOOGL/MSFT/NVDA/TSLA` + `M/RB`）；
  - `ai_report --dry-run --json`：`focus_items=12`、`skipped_items=68`、`calls_planned=2`、`focus_bytes=18244`；
  - 真实一轮（清当日产物重跑，key 来自用户级环境变量）：`rc=0`、`called=2`、`focus_items=12`
    （`ZECUSDT/BTCUSDT/SOLUSDT/XRPUSDT/BNBUSDT/ADAUSDT/ETHUSDT/LINKUSDT/TRXUSDT/HYPEUSDT/GOOGL/ANT`）、
    跨品种 5 条、`problems=0` —— 8 个新币已进入 AI 叙事（数据来自刚接入的 `ten_layer`）。
- **顺带发现（既有行为，本卡不改）**：`monitor --digest` 的 `slot_of(now)` 在 `run_digest_round` **报告跑完之后**才取时间；
  26 品种报告耗时 ~4.5 分钟（18 品种 ~2 分钟）→ `now` 已不是 `:50` → `slot` 记成 `None` → `digest_state.json` 从不落盘；
  但 `ok=True` 分支会 `sleep` 到下一个 slot，所以**仍是每 slot 一封**（不会刷屏）。登记为后续小修（D 阶段一起看）。
- **改动文件清单（阶段 A）**：`services/adapters/binance_spot.py`（+`MAJOR_INSTRUMENTS` + docstring）、
  `services/adapters/__init__.py`（注册表 +1 组 `**{}`，同一 `CryptoAdapter` 工厂）、`data/instruments/` 新增 8 个 JSON、
  `tests/test_adapters.py`（清单 18→26 + 1 新例）、`tests/test_adapters_crypto_majors.py`（新，35 例）、
  `tests/test_instrument_params_snapshot.py`（`MAJOR_SYMBOLS` + `EXPECTED_INSTRUMENTS` 14→22）、
  `scripts/mutmut_scope.py`（**batch6 选择集修正**：原选择集是卡 4-1 时代的 2 个文件，没覆盖 `btc.py` 后来的
  `funding/fragility/bars/macro/zones/event_windows…` 方法 → 重跑时 207 个「假幸存」；并集 = batch13/15/17/21 + 现货/主流币/内部用例
  + batch14 的三个强测试后复跑结果见 §8）、
  `tests/test_adapters_market_data.py`（**补 3 个真缺口**：decay 必须把 `symbol` 传给 metrics 客户端；告警文案逐字断言
  → 连带杀掉该处 6 个消息/格式变异；`_metrics_client()` 默认工厂必须是 `BinanceMetricsClient(HttpxTransport())`
  （conftest 的全局打桩会盖住它 → 测试里先 `monkeypatch.undo()`））、`tests/test_adapters_eth.py`（**补 1 个真缺口**：
  `EthAdapter(source_factory=…)` 必须穿透到基类并真正用于取数）、样例/本卡/README。
- **变异**：`batch14`（含 `adapters/__init__.py`）复跑 **survived = 0**；`batch6` 选择集修正后复跑 477 个 =
  **466 killed / 0 survived / 0 timeout / 0 无测试 + 11 项 mutmut worker 异常（exit 35，全在 `x_get_params__mutmut_{1,2,3,4,6,7,8,10,11,12,13}`；非幸存者，详见 §8.1）**。

## 8. 拍板记录（2026-12-22）与待批

用户 2026-12-22 回复：
1. **先批阶段 A**（crypto 8）→ 本卡 §5 全部按 A 验收（B/C/D 未批、未做）；
2. **商品乘数（C 阶段）**：按交易所公开合约表填（实现时逐条标注来源）；
3. **邮件排版（D 阶段）**：接受「详情只展开重点档（TRADE/NEED_CONFIRM/WAIT），其余档一行摘要」。
待批：阶段 B（us +46）、阶段 C（commodity +18）、阶段 D（配套）——等后续单独批准。

### 8.1 变异复跑细节（阶段 A，2026-12-22/23）

- **`batch14`**（`models/ports.py` + `adapters/__init__.py` + `execution/order_translator.py`）：`survived = 0`（原样复跑，无需改动）。
- **`batch6` 选择集修正**：原选择集是卡 4-1 时代的 2 个文件（`test_adapters.py` + `test_adapters_eth.py`），
  `btc.py` 后来长的 `funding / fragility / bars / macro / zones / event_windows / decay …` 测试都在别的文件里 →
  重跑时 207 个「假幸存」。修正为并集（16 个测试文件）：
  `test_adapters.py / _eth.py / _binance_spot.py / _crypto_majors.py / _internals.py / _market_data.py /
  test_sources_binance.py / _binance_futures.py / _calendar.py / _fred.py /
  test_fragility_metrics.py / test_funding_flow.py / test_decision.py /
  test_quality_gates.py / test_instrument_params_snapshot.py / test_instrument_params_io.py`。
- **`batch6` 结果（477 个变异体）**：**killed 466 / survived 0 / timeout 0 / 无测试 0**，
  另 **11 个 `x_get_params__mutmut_{1,2,3,4,6,7,8,10,11,12,13}`** 是 mutmut worker 内部异常（exit 35 = worker 捕获
  `BadTestExecutionCommandsException`，即沙箱里 pytest 退出码 4）；**不是幸存者**。同文件其余 `get_params` 变异
  （_5/_9）被杀；`get_params` 映射的 62 个测试节点在干净代码下全绿（`62 passed`），未定位到具体触发用例。
  复现：`uv run python scripts/mutmut_scope.py --run batch6 --max-children 12`；单跑 `--max-children 4` 结果相同（可复现）。
- 过程中顺手补掉的 4 处**真缺口**（原选择集下全是 survived）：
  `decay` 传 `symbol`、`decay` 告警文案、`EthAdapter(source_factory=…)` 穿透、`_metrics_client()` 默认工厂。
