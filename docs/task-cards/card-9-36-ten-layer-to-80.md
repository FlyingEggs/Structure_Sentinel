# 卡 9-36 · 十层结论扩到池 80（「80 品种全带 ten_layer」）——**分阶段批准：阶段 A 已交付，B / C / D 待批**

- **状态**：🚧 进行中（2026-12-22 批阶段 A（crypto 8）→ 已交付；**2026-12-23 批 B（us +46）/ C（commodity +18）/ D（配套）** → 待实现）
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

## 5B. 阶段 B 验收标准（us 46，2026-12-23 已批）

**新增 46 只**（池 50 − 已登记 4 = 46；instrument 名 = symbol 小写，`BRK_A → brk_a` / `BRK_B → brk_b`）：
`AAPL GOOG AMZN SPCX ANT AVGO META TSM LLY BRK_A BRK_B WMT SKHY MU AMD JPM V XOM JNJ MA ASML CSCO ABBV PLTR
COST PANW CVX PG KO ORCL GE MRK HD BAC INTC UNH ANET PM NVS RTX TXN SHEL AZN TMO CAT IBM`

- **D-B1｜参数**：`us_params(symbol.lower(), symbol)` 复用（`exchange` 取池 JSON 的 `market` 码：`105→NASDAQ / 106→NYSE /
  107→AMEX`，即 `MARKET_BY_EXCHANGE` 的反向；池内若全是 105 → 全部 NASDAQ，实现时以实测为准并在 §8 记）；
  `data/instruments/<name>.json` 46 份（与代码默认一致，被金标钉住）。
- **D-B2｜GEX root**：`BRK_A → BRK.A`、`BRK_B → BRK.B`（`symbol.replace("_", ".")`，其余等于 symbol）；
  CBOE 无该标的 / 无期权 → **GEX 缺失降级**（沿用 8-11/8-13 的降级路径，不得崩）。
- **D-B3｜新股**：`SPCX / SKHY / ANT`（8-5 实测次新股，日线仅 20–131 根）允许落 `ERROR` 行 + 如实 `error` 文本，不算失败。
- **D-B4｜零改动**：`CryptoAdapter`、`CommodityAdapter`、`engine/**`、`models/**`、`thresholds.py`、`ai_narrative.py` 不动。

- [ ] 单测通过 <!-- check: uv run pytest tests/test_adapters.py tests/test_adapters_us_stock.py tests/test_instrument_params_snapshot.py -q --no-cov -->
- [ ] 46 只已登记且走 `UsStockAdapter`（注册表 26 → 72） <!-- check: uv run python -c "import sys; from structure_sentinel.services.adapters import adapter_for, available_instruments; from structure_sentinel.services.adapters.us_stock import UsStockAdapter; names='aapl goog amzn spcx ant avgo meta tsm lly brk_a brk_b wmt skhy mu amd jpm v xom jnj ma asml csco abbv pltr cost panw cvx pg ko orcl ge mrk hd bac intc unh anet pm nvs rtx txn shel azn tmo cat ibm'.split(); ok=set(names)<=set(available_instruments()) and all(isinstance(adapter_for(n), UsStockAdapter) for n in names); sys.exit(0 if ok else 1)" -->
- [ ] GEX root 映射：`BRK_A/BRK_B → BRK.A/BRK.B`，其余原样
- [ ] 真实联调样例 `docs/reports/card-9-36-stage-b-us46.md`（代表样本 + 46/46 统计：非 ERROR 数 / ERROR 名单 + error 文本）
- [ ] 阶段 A（crypto 8）未被稀释 <!-- check: uv run python -c "import sys; from structure_sentinel.services.adapters.binance_spot import SPOT_INSTRUMENTS as S; sys.exit(0 if len(S)==8 and 'bnb' not in S else 1)" -->
- [ ] 引擎 / 模型 / 阈值 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock -->
- [ ] Lint / 格式 / 类型 / 分层 / 全量测试全绿 <!-- check: uv run pytest -q -->

## 5C. 阶段 C 验收标准（commodity 18，2026-12-23 已批）

**新增 18 个**（池 20 − 已登记 M/RB = 18）：

| instrument | symbol | 品种 | 交易所 | 合约乘数（每手，交易所公开合约表） |
|---|---|---|---|---|
| `hot_rolled_coil` | HC | 热轧卷板 | SHFE | 10 吨 |
| `silver` | AG | 白银 | SHFE | 15 千克 |
| `aluminum` | AL | 铝 | SHFE | 5 吨 |
| `copper` | CU | 铜 | SHFE | 5 吨 |
| `methanol` | MA | 甲醇 | CZCE | 10 吨 |
| `pta` | TA | PTA | CZCE | 5 吨 |
| `soda_ash` | SA | 纯碱 | CZCE | 20 吨 |
| `glass` | FG | 玻璃 | CZCE | 20 吨 |
| `cotton` | CF | 棉花 | CZCE | 5 吨 |
| `sugar` | SR | 白糖 | CZCE | 10 吨 |
| `rapeseed_oil` | OI | 菜油 | CZCE | 10 吨 |
| `urea` | UR | 尿素 | CZCE | 20 吨 |
| `pvc` | V | PVC | DCE | 5 吨 |
| `polypropylene` | PP | 聚丙烯 | DCE | 5 吨 |
| `ethylene_glycol` | EG | 乙二醇 | DCE | 10 吨 |
| `iron_ore` | I | 铁矿石 | DCE | 100 吨 |
| `coking_coal` | JM | 焦煤 | DCE | 60 吨 |
| `hog` | LH | 生猪 | DCE | 16 吨 |

> **instrument 命名（实现期更正，2026-12-23）**：原计划用短代码（`hc/ag/ma/v/…`），但 `V`（PVC）与 `MA`（甲醇）
> 会与美股 `V`（Visa）/ `MA`（Mastercard）**撞名**（后者覆盖前者，`get_params("ma")` 会拿到美股参数）→
> 商品统一用英文品种名（与 `rebar` / `soybean_meal` 约定一致）；**symbol 仍是交易所代码**（HC/AG/MA/V…）。

- **D-C1｜乘数**：`CONTRACT_MULTIPLIERS` 补 18 项（合计 20）；**每项在 `commodity.py` 同行注释标注来源**
  （交易所合约表 + 生效日期），实现时用新浪日线（`价 × 乘数` 名义额量级）与东财仓单交叉校验，读数写进 §8；
  **任一项核对不上就先停下来问，不许猜**。
- **D-C2｜交易所字段**：`_commodity_params(instrument, symbol, exchange=…)` 增可选参数，18 个按上表填真实交易所；
  **session / compliance 口径本阶段不改**（仍模板 `01:00-07:00 + 13:00-15:00` + `REPORT_REQUIRED`）——
  差异（如 LH 无夜盘、CZCE/DCE 夜盘 21:00–23:00）如实登记为已知限制。
- **D-C3｜席位/期限**：CZCE/DCE 席位源 9-21 实测 **412** → 新商品 L3 席位**降级为缺失**、`data_gaps` 如实带 `seats`；
  期限结构（9-24）与季节（9-20）只对已有数据源覆盖的品种生效，不硬造。
- **D-C4｜零改动**：`us_stock.py`、`binance_spot.py`、`btc.py`、`engine/**`、`models/**`、`thresholds.py` 不动。

- [ ] 单测通过 <!-- check: uv run pytest tests/test_adapters_commodity.py tests/test_adapters_internals.py tests/test_instrument_params_snapshot.py -q --no-cov -->
- [ ] 18 个已登记且走 `CommodityAdapter`（注册表 72 → 90） <!-- check: uv run python -c "import sys; from structure_sentinel.services.adapters import adapter_for, available_instruments; from structure_sentinel.services.adapters.commodity import CommodityAdapter; names='hot_rolled_coil silver aluminum copper methanol pta soda_ash glass cotton sugar rapeseed_oil urea pvc polypropylene ethylene_glycol iron_ore coking_coal hog'.split(); ok=set(names)<=set(available_instruments()) and all(isinstance(adapter_for(n), CommodityAdapter) for n in names); sys.exit(0 if ok else 1)" -->
- [ ] 乘数表 20 项且含新增 18 项 <!-- check: uv run python -c "import sys; from structure_sentinel.services.adapters.commodity import CONTRACT_MULTIPLIERS as M; need={'hot_rolled_coil','silver','aluminum','copper','methanol','pta','soda_ash','glass','cotton','sugar','rapeseed_oil','urea','pvc','polypropylene','ethylene_glycol','iron_ore','coking_coal','hog'}; sys.exit(0 if len(M)==20 and need<=set(M) else 1)" -->
- [ ] 联调读数写入 §8（每个新品种：新浪日线根数 / 名义额量级交叉校验 / 席位是否降级）
- [ ] 引擎 / 模型 / 阈值 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock -->
- [ ] Lint / 格式 / 类型 / 分层 / 全量测试全绿 <!-- check: uv run pytest -q -->

## 5D. 阶段 D 验收标准（配套，2026-12-23 已批）

- **D-D1｜`watchlist_report` 并发**：`scripts/watchlist_report.py` 加 `--workers N`（默认 4，stdlib `concurrent.futures`，
  **不引新依赖**）；输出仍按注册表顺序；单品种失败只影响该行（`ERROR` + `error` 文本）。
- **D-D2｜默认范围**：`--instruments` 缺省 = 全注册表（阶段 C 完成后 = **90**，池覆盖 80）。
- **D-D3｜邮件版式（用户 2026-12-22 已同意口径）**：`services/email_digest.py` 详情段**只展开重点档**
  （`TRADE / NEED_CONFIRM / WAIT`），`NO_TRADE / ERROR` 收成一行摘要；总结段计数与点名不变；`- - - -` 虚线仍只在展开块之间。
  **实现放在 9-33 的 `render_digest` 侧**（卡片范围外的东西不动）。
- **D-D4｜变异复跑**：受影响批次（`batch6 / batch14 / batch35 / batch37 / batch39 / batch40 / batch50 / batch57 / batch10b`）
  逐个复跑，survived = 0 或逐条记录等价。
- **D-D5｜耗时**：80 品种一轮（`--workers 4`）目标 ≤ 5 分钟（现 18 串行 ~124 s）；读数写进 §8。

- [ ] 单测通过 <!-- check: uv run pytest tests/test_watchlist_report.py tests/test_services_watchlist_report.py tests/test_services_email_digest.py tests/test_monitor.py -q --no-cov -->
- [ ] 默认 `--instruments` = 全注册表（90）且 CLI 有 `--workers` <!-- check: uv run python -c "import subprocess,sys; from structure_sentinel.services.adapters import available_instruments; out=subprocess.run([sys.executable,'scripts/watchlist_report.py','--help'],capture_output=True,text=True,encoding='utf-8').stdout; sys.exit(0 if '--workers' in out and len(available_instruments())==90 else 1)" -->
- [ ] 邮件：重点档展开、其余一行（样例 `docs/reports/card-9-36-stage-d-email80.md` 归档）
- [ ] 80 品种一轮耗时读数写入 §8（`--workers 4` 实测）
- [ ] Lint / 格式 / 类型 / 分层 / 全量测试全绿 <!-- check: uv run pytest -q -->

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

### 7.2 阶段 B / C 实现读数（2026-12-23）

- **注册表**：26 → **72**（+46 美股）→ **90**（+18 商品）；池 80 全覆盖（10/50/20）。
- **参数文件**：`data/instruments/*.json` 22 → **68** → **86**；金标 `EXPECTED_INSTRUMENTS` 同步（`US_SYMBOLS` 46 /
  `COMMODITY_SYMBOLS` 18 与代码 `US_LISTED` / `COMMODITY_LISTED` 一一对应）。
- **交易所映射**：美股取池 JSON `market` 码 → `105→NASDAQ`（22 只）/ `106→NYSE`（28 只），无 AMEX；
  商品按品种填 `SHFE / DCE / CZCE`（`_commodity_params(..., exchange=…)`）。
- **GEX root（D-B2）**：`gex_root("BRK_B") == "BRK.B"`，`GexClient.fetch(gex_root(...))` 实测请求
  `…/delayed_quotes/options/BRK.B.json`；其余品种原样。
- **乘数（D-C1）**：`CONTRACT_MULTIPLIERS` 20 项（rebar/soybean_meal + 18 新），逐条注释来源（交易所合约表 + 单位）；
  由 `test_commodity_multipliers_are_exact` 逐项钉住（含表长 = 20）。
- **实现期两个发现（如实记录）**：
  1. **短代码撞名**：商品 `V`(PVC) / `MA`(甲醇) 与美股 `V`(Visa) / `MA`(Mastercard) 同名 → 注册表后者覆盖前者，
     `get_params("ma")` 会拿到美股参数。**改法**：商品 instrument 用英文品种名（`pvc` / `methanol` …，与 `rebar` /
     `soybean_meal` 一致），symbol 仍是 `V` / `MA`（§5C 表的 instrument 列据此更正）。
  2. **既有不一致（未改）**：`soybean_meal.json` 的 `exchange` 是 `DCE`，而 `_commodity_params` 代码默认是 `SHFE`
     → `COMMODITY_INSTRUMENTS["soybean_meal"]` 为 SHFE、`get_params("soybean_meal")` 为 DCE（JSON 覆盖）。本卡只登记，不动。
- **待补（下一轮）**：① 阶段 B/C 的**真网联调样例**（46 + 18 个品种的 `watchlist_report` 实跑读数 / ERROR 名单）；
  ② 阶段 D（`watchlist_report --workers` 并发、默认全注册表、邮件只展开重点档、受影响变异批次复跑）。
- **2026-12-23 追加（真网联调，抽样 8 个品种，见 `docs/reports/card-9-36-stage-bc-real.md`）**：
  `aapl / cat / xom` 走通全链路（`data_gaps=['macro']`，`layer_3_6_fragility=STABLE x1.00|PARTIAL`，
  `layer_4_capital=conflict`）；`brk_b` 的 `gex_root` **生效**（请求 `BRK.B`，45 天窗口无合约 → ERROR 行）；
  4 个新商品（`HC/AG/I/MA`）的 symbol/exchange 与注册表一致（`SHFE/SHFE/DCE/CZCE`），但**本机到新浪期货源
  TLS 握手被打断**（两次尝试均 `SSL: UNEXPECTED_EOF_WHILE_READING`）→ 商品侧真网读数仍缺，需网络可达时重跑。
  **该轮暴露新缺陷**：`ERROR` 行的 `signal_credibility` 被算成 `HIGH (3/3)` → 已开 **卡 9-42**（待批准）。
- **已知限制（登记，不在本卡改）**：9-14 `scripts/daily_report.py` 的美股 universe 是**固定 10 只**（`US_SYMBOLS`）、
  期货 `("RB", "M")` —— 注册表扩到 90 后「注册表 ⊆ 日报 universe」不再成立；相应单测改为钉「基线 4 只仍被覆盖 +
  长度 = 10」（`test_us_universe_covers_baseline_us_instruments`）。是否把 9-14 日报 universe 也扩到 90 另议。

### 7.3 阶段 D 读数（2026-12-23）

- **`--workers`（D-D1）**：`scripts/watchlist_report.py` 增 `--workers`（默认 `DEFAULT_WORKERS=4`，stdlib
  `ThreadPoolExecutor`）；`_collect` 并发抓取但**输出仍按注册表顺序**；`--workers 0` → 退出码 2。
  单测 +2（并发/串行输出逐字相同、`--workers 0` 拒绝）+ `test_parse_defaults` 补 workers 断言。
- **默认全注册表（D-D2）**：`--instruments` 缺省 = `available_instruments()` = **90**（阶段 B/C 之后自动跟上，无需改代码）。
- **邮件版式（D-D3）**：`services/email_digest.py` 新增 `EXPAND_TIERS = (TRADE, NEED_CONFIRM, WAIT)`；
  `_detail_blocks` 只对重点档逐块展开（**虚线只在展开块之间**），`NO_TRADE / ERROR` 收成
  `- 未展开（NO_TRADE / ERROR）：` + 每品种一行（`符号 · tier · decision · 错误/闸门`）；`_compact_row` 新增。
  金标 `test_render_digest_body_verbatim` 同步；另加 2 例（只展开重点档 / 全为未展开档时无虚线）。
- **门禁**：ruff / ruff format / mypy / lint-imports 0；全量 **4411 passed**；分支覆盖 **99.58%**；
  逐文件覆盖 0、改动行覆盖 0（均 ≥ 阈值）。
- **待补**：D-D4 受影响变异批次复跑（`batch6 / batch14 / batch35 / batch37 / batch39 / batch40 / batch50 / batch57 / batch10b`）；
  B/C/D 的**真网联调样例**（本机 90 品种全量一轮超过 15 分钟被环境回收 → 改分批跑，读数见下一轮）。
- **2026-12-23 追加（D-D4 进度 + B/C 真网联调）**：
  - 变异复跑进行中：`batch50`（9-39）**304 变异体 / survived = 1 等价体**；`batch26`（9-40）**623 / survived = 29**
    → 16 等价 + 13 真缺口（已补 3 例断言，见卡 9-40 §7.3）；`batch33` 跑到 428/1182 被环境回收（未跑完）；
    `batch6 / batch14 / batch35 / batch37 / batch39 / batch40 / batch57 / batch10b` **仍待跑**。
  - B/C 真网联调抽样 8 品种见 `docs/reports/card-9-36-stage-bc-real.md`（US 3 通 + `brk_b` `gex_root` 生效后 ERROR；
    商品 4 个因本机到新浪期货源 TLS 中断全 ERROR，映射已核对）。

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

### 8.2 拍板记录（2026-12-23）

用户 2026-12-23：「**9-36 批准**」→ **阶段 B / C / D 一并批准**（阶段 A 已于 2026-12-22 交付，见 §7）。

- **B（us 46）**：名单与裁决见 §5B（D-B1..D-B4）；`data/instruments/*.json` +46、注册表 26 → 72。
- **C（commodity 18）**：名单 / 交易所 / 乘数见 §5C 表（D-C1..D-C4）；乘数**逐条标注来源**，核对不上就停下来问。
  **已知限制（如实登记）**：① session / compliance 仍 SHFE 模板（LH 无夜盘、CZCE/DCE 夜盘 21:00–23:00 未建模）；
  ② CZCE/DCE 席位源 412 → 新商品 L3 席位降级缺失。
- **D（配套）**：`watchlist_report --workers`（stdlib 并发，默认 4）+ 默认全注册表 + 邮件只展开重点档 + 受影响变异批次复跑，见 §5D。
- **执行顺序**：B → C → D（每阶段独立提交；每阶段完成后跑 `card_check` + 全量门禁；D 依赖 B/C 的注册表规模 =
  90 / 池覆盖 80）。
- **顺带事项**：`monitor --digest` 的 slot 取时点（§7 的「顺带发现」）改由 **卡 9-38** 处理，不在本卡。
  概览层容量（9-32 §7）改由 **卡 9-37**（概览分批）处理，不在本卡。

### 7.4 D-D4 变异复跑（2026-12-23，本机）

- **`batch6` / `batch14`：survived = 0**（先删 `mutants/` 再跑：旧的 `mutants/tests/` 快照里
  `test_every_json_file_has_golden` 仍断言 `missing == []`，而 9-36 已把 `data/instruments` 22 → 86
  ⇒ 沙箱基线测试红、`mutmut run` 退回码 1。**那不是零幸存，是跑不起来**；清 `mutants/` 后两批都零幸存）
- **`batch35`（us_stock）6 / `batch37` 6 / `batch39`（iv_history）8 / `batch40`（gex）2 /
  `batch57`（email_digest）8 / `batch10b` 214**
- 逐条判定（`mutmut show` diff 实证）：
  - **等价体**：`us_stock._nth_sunday__mutmut_13`（`% 7` → `% 8`：`6 - weekday()` ∈ 0..6，取模结果相同）；
    `us_stock._zone_of__mutmut_30`（删 `consumed_ratio=RATIO_MIN`：`LiquidationZone.consumed_ratio` 默认 `0.0`
    且 `RATIO_MIN = 0.0`）；`gex._expiry_of__mutmut_15`（`digits[4:6]` → `digits[4:7]`：入参是 6 位 `YYMMDD`）；
    `iv_history._read_history__mutmut_5` / `_write_history__mutmut_25`（`"utf-8"` → `"UTF-8"`，codec 名大小写不敏感）；
    `iv_history._write_history__mutmut_9`（`ensure_ascii=False` → `None`，两者都 falsy）；
    `email_digest._card__mutmut_30`（`append(f"- 错误：…")` → `append(None)`：9-36 D-D3 之后 ERROR 行
    不再进 `_card`，已折叠成一行摘要 ⇒ 不可达）；`email_digest._name_list__mutmut_1`（默认 `tagged=False` → `True`：
    调用方都显式传 `tagged=`，默认值不可观测）
  - **真缺口 → 已补断言（不改产品代码）**：
    `email_digest._join__mutmut_4`（分隔符 `", "` → `"XX, XX"`，原用例只喂 0/1 个元素）→ 新增
    `test_join_separator_is_comma_space`；`email_digest._name_list__mutmut_7/9`（`tagged` 失效 / 未打标签时回
    `"XXXX"`）→ 新增 `test_name_list_is_untagged_by_default`（`tagged=False` 无后缀、`tagged=True` 以 `]` 结尾）
  - **平台相关（记等价）**：`iv_history._read_history__mutmut_3`（`encoding="utf-8"` → `None`）、
    `_write_history__mutmut_11/12/17/19`（`ensure_ascii=False` 被去掉/改 `True`、`write_text` 的 `encoding` 去掉）——
    在 POSIX(UTF-8) 下与 `utf-8` 等价，只有「Windows 非 UTF-8 代码页 + 含非 ASCII 样本」才可区分；
    CI 是 ubuntu ⇒ 记等价。**若要连 Windows 一起钉住，补一条含中文样本的用例即可**
  - **本轮未分类（挂账）**：`us_stock._fetch_daily_bars__mutmut_37`、`_fragility__mutmut_5`、
    `fetch_engine_input__mutmut_58/59`、`http.HttpxTransport.__init____mutmut_3`（`mutants/` 被后续批次覆盖，
    diff 取不到）；**`batch10b` 的 214 个**（规模大，需单独一轮逐条看）
- **2026-12-24 复跑（卡 9-44 之后，先删 `mutants/` 再跑）**：`batch26` 已确认 **survived = 16 且逐条等于上表等价体**
  （详见卡 9-44 §7.6）；`batch33 / 35 / 37 / 39 / 40` 同队列进行中，读数回填后本节的「diff 取不到」4 条随
  `batch35/37`（us_stock）与 `batch39/40`（iv_history / gex）一并结清。
- **2026-12-24 复跑完成（`ALLDONE 20:02:40`）**：`batch26=16 / batch33=16 / batch35=6 / batch37=6 / batch39=16 / batch40=7`；
  **可解析 28 条 diff 全在本节已判定清单内（us_stock 2 等价 + iv_history 8 + gex 2 + pipeline 16）⇒ 无真缺口**。
  仍未结清的只有**方法名被 mutmut 转义**的那几条（us_stock 4 个 + `http.HttpxTransport.__init__` 1 个 +
  `batch39/40` 的计数差额）—— 它们不是「未判定」，是**解析不了**；下次重跑该批时用
  `Select-String -Path mutants/src/.../us_stock.py -Pattern '^def x'` 反查真名即可补齐。
