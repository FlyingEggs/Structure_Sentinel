# 卡 8-1 · Binance 现货口径接入：金银代币 + 代币化股票（人工手动下单）

- **状态**：✅ 已完成（2026-12-17）｜8 个 Binance 现货代币标的注册（总 18）+ 零 key「看当前一根」脚本；读数见
  `docs/reports/card-8-1-spot-calibration.md`（只 paxg 有 >3 年历史；默认阈值下 5/8 PF<1，全部 INSUFFICIENT）
- **前置**：4-1b（品种参数 JSON）、4-8 / 7-5（数据管道）、7-5~7-10（回测 / 校准脚手架）
- **预估**：1–1.5d（8 个品种登记 + 8 份 JSON + 1 个「无 key 即时看板」脚本 + 单测 + 读数归档）

## 0. 问题（为什么这样切）

- 用户想在 Binance 上看「上市公司代币化股票 + 金银」的**永续**，但：① 本机连不上 `fapi.binance.com`
  （永续端点，`WinError 10060` 连接超时）；② 用户明确 **「永续只是一个下单方式，用现货数据一样能看、我手动下单」**。
- 实测（`data-api.binance.vision`，repo 的 `binance.py` 已经在用这个域名）这些对子都是 `TRADING`：
  - 金属代币：`PAXGUSDT`、`XAUTUSDT`
  - 股票代币（`*B` 系列）：`NVDABUSDT`、`TSLABUSDT`、`AAPLBUSDT`、`MSFTBUSDT`、`MSTRBUSDT`、`COINBUSDT`
- 仓库现有 10 个品种里：`gold`/`xag` 走 **COMEX + CFTC + ETF**（MetalAdapter）、`nvda/msft/googl/tsla` 走
  **GEX 期权墙 + ETF**（UsStockAdapter）——**都不是 Binance 代币口径**，且都要各自的付费/外部数据源。
- `btc.py::CryptoAdapter` **全程读 `params.symbol`**（无任何品种分支）：
  `BinanceClient.fetch_klines(symbol)` + Coinglass 快照 + Binance Futures(funding/OI/taker) + `volume_profile` 代理。
  ⇒ **只要登记 + 给参数，就能复用**，不必写新适配器、不必改引擎。

## 1. 目标 (Objective)

把 8 个 Binance **现货**对登记成新「品种」（走 `CryptoAdapter` + `fuel_source="volume_profile"`），并给一条
**零 API key 的「看当前一根」入口**（抓 K 线 → `build_engine_inputs(zones_from_bars=True)[-1]` → `run_pipeline`），
再用**可得历史**跑默认阈值回测，如实记录样本长度与读数。

## 2. 修改范围 (In-Scope)

- 新增 `src/structure_sentinel/services/adapters/binance_spot.py`：`SPOT_INSTRUMENTS: dict[str, InstrumentParams]`
  （8 条，模板 `_spot_params(instrument, symbol)`）；
- 修改 `src/structure_sentinel/services/adapters/__init__.py`：`_REGISTRY` 注册 8 条（factory=`CryptoAdapter`）；
- 新增 `data/instruments/{paxg,xaut,nvda_b,tsla_b,aapl_b,msft_b,mstr_b,coin_b}.json`
  （**与代码默认值逐字段一致**——仓库有「JSON 必须等于代码默认」的既有测试会钉这一点）；
- 新增 `scripts/run_pipeline_from_bars.py`：`--instrument <id> [--bars 200] [--interval 1h] [--json]`
  → `services.history.fetch_range`（Binance 现货 klines）→ `build_engine_inputs(bars, zones_from_bars=True)[-1]`
  → `run_pipeline(..., params, thresholds)` → 打印 TradePlan 摘要（决策 / 方向 / 入场 / 止损 / 目标 / 仓位 / 理由）；
  **不需要 `COINGLASS_API_KEY` / `FRED_API_KEY`**；
- 修改 `tests/test_adapters.py::test_registry_exposes_supported_instruments`（10 → 18 个）；
  修改 `tests/test_cli.py` 里 `--instrument` 的 help 串（「当前已注册 10 个」→ 18）；
- 新增 `tests/test_adapters_binance_spot.py`：注册表 / 参数 / JSON 一致性 / symbol 映射 / `adapter_for` 返回 `CryptoAdapter`；
- 新增 `tests/test_run_pipeline_from_bars.py`：fake transport 下的 TradePlan 输出与缺数据降级；
- 新增 `docs/reports/card-8-1-spot-calibration.md`：8 个 symbol 的**可得历史**（rows/first/last）+ 1h ATR% 中位数 +
  默认阈值回测读数（每 symbol 一行，含 trades/WR/PF/expectancy/MDD）；
- 修改 `docs/task-cards/README.md` 索引；`docs/architecture.md`（若「已注册品种」清单写死在那）。

## 3. 非任务范围 (Out-of-Scope) —— 绝对不要碰

- [ ] **不接 fapi / 永续数据**（用户手动下单）：不加 futures K 线、不改 `fetch_history.py`、不加 Binance Futures 调用
- [ ] **不改 `CryptoAdapter` 逻辑**（只在注册表登记 + 新参数模块）；不改 `btc/eth/gold/nvda/...` 既有参数与测试
- [ ] 不改 `api/cli.py` 的 `--source`（仍只有 `file` / `live`）；新入口用独立脚本
- [ ] 不改引擎 / `Thresholds` 默认值 / §10.3 门槛；不为新品种改 `asset_class` 枚举
- [ ] 不做 8 品种的网格校准（本卡只做默认阈值单点回测；要网格留给后续卡）
- [ ] 不新增依赖 / 新 API key / 新数据源；不写 `if symbol == ...` 进 engine

## 4. 裁决 (Constraints)

- **D1｜口径**：新增品种一律 `asset_class="CRYPTO"`、`exchange="Binance"`、**`fuel_source="volume_profile"`**
  （L3 用 bars 代理，`volume_profile` 自报 `source/quality`；Coinglass 没有这些标的的清算热图）、
  `timeframe="SWING"`、`anchor_symbols=("DXY","NDX","US10Y")`（与 btc 同；FRED 没 key 时 L0 自然降级）。
- **D2｜参数起点（不拍脑袋）**：先照 `btc` 加密默认：`max_leverage=3.0`、`max_risk_per_trade_pct=0.02`、
  `max_position_pct=0.10`、`stop_distance_pct=0.02`、`time_stop_days=5`、`fuel_bins=24`、`fuel_lookback_bars=168`、
  `bars_required` 用默认 100。**本卡不改这些值**；§7 要用每个 symbol 的 1h `ATR%` 中位数与 24h 振幅给出建议值（只记录）。
- **D3｜命名**：金属代币 `paxg`、`xaut`；股票代币加 `_b` 后缀（`nvda_b`/`tsla_b`/`aapl_b`/`msft_b`/`mstr_b`/`coin_b`）
  —— 避免与「美股 GEX 口径」的 `nvda`/`msft` 撞名；`instrument` 字段必须等于文件名。
- **D4｜零 key 可用**：新脚本不得要求 `COINGLASS_API_KEY` / `FRED_API_KEY`；拿不到的部分（宏观/资金/事件）
  如实留空，由引擎自己降级（L0 `degraded`、L4 缺字段、L10 空窗口），**不许伪造**。
- **D5｜诚实判定**：不改 §10.3 门槛。可得历史不足 1095 天或笔数 < 20 时**不做 PASS/FAIL 判定**，只记读数并标 `INSUFFICIENT`。
- **D6｜与本机网络相容**：只用 `data-api.binance.vision`（现货 klines，已验证可通）；**不**依赖 `fapi.binance.com`。

## 5. 验收标准 (Acceptance Criteria)

- [x] 8 个新品种已注册（注册表只增不减 ≥18；9-36/9-50 扩池后 91）：`paxg` `xaut` `nvda_b` `tsla_b` `aapl_b` `msft_b` `mstr_b` `coin_b` <!-- check: uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; names=set(a()); need={'paxg','xaut','nvda_b','tsla_b','aapl_b','msft_b','mstr_b','coin_b'}; assert need <= names and len(a())>=18, a()" -->
- [x] 新 JSON 与代码默认逐字段一致；既有 10 品种不变 <!-- check: uv run pytest tests/test_adapters.py tests/test_adapters_binance_spot.py -q --no-cov -->
- [x] `adapter_for('paxg')` 是 `CryptoAdapter` 且 `symbol=PAXGUSDT` / `fuel_source=volume_profile` <!-- check: uv run pytest tests/test_adapters_binance_spot.py -q --no-cov -->
- [x] 新脚本在 fake transport 下能输出 TradePlan 且不要求任何 API key <!-- check: uv run pytest tests/test_run_pipeline_from_bars.py -q --no-cov -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [x] 类型检查 / Lint / 分层契约 <!-- check: uv run mypy . -->
- [x] 引擎零品种名（新增品种未改动 engine） <!-- check: uv run pytest tests/test_architecture.py -q --no-cov -->
- [x] 契约 / 执行层 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/models/ src/structure_sentinel/execution/ pyproject.toml uv.lock -->
- [x] 8 个 symbol 的历史与 ATR 读数已归档 <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('docs/reports/card-8-1-spot-calibration.md').read_text(encoding='utf-8') if pathlib.Path('docs/reports/card-8-1-spot-calibration.md').exists() else ''; need=('PAXGUSDT','XAUTUSDT','NVDABUSDT','TSLABUSDT','AAPLBUSDT','MSFTBUSDT','MSTRBUSDT','COINBUSDT','atr_pct'); sys.exit(0 if all(k in t for k in need) else 1)" -->
- [ ] 变异：本卡只加「常量注册 + 参数工厂 + 脚本」，**不新增 mutmut batch**（`batch30` 留空；脚本不在 mutmut 范围）

## 6. 回退方案

删除 `services/adapters/binance_spot.py`、8 份 `data/instruments/*.json`、`scripts/run_pipeline_from_bars.py` 及对应测试，
并从 `_REGISTRY` 撤掉 8 条登记（`git checkout -- src/structure_sentinel/services/adapters/__init__.py tests/test_adapters.py tests/test_cli.py`）。

## 7. 修订记录与验收数据（实现期）

### 7.1 新增/改动清单

- 新增 `src/structure_sentinel/services/adapters/binance_spot.py`：`SPOT_INSTRUMENTS` 8 条（`_spot_params` 模板 +
  常量 `LEVERAGE_CAP=3.0` 等），只放参数，不含逻辑；
- 修改 `services/adapters/__init__.py`：`_REGISTRY` 注册 8 条，`factory=CryptoAdapter`（复用 `btc.py`，**零适配器新代码**）；
  `available_instruments()` 从 10 个变 **18 个**；
- 新增 `data/instruments/{paxg,xaut,nvda_b,tsla_b,aapl_b,msft_b,mstr_b,coin_b}.json`（与代码默认**逐字段一致**，
  `get_params(name) == SPOT_INSTRUMENTS[name]` 有测试钉住）；
- 新增 `scripts/run_pipeline_from_bars.py`：零 API key 的「看当前一根」——抓 Binance 现货 1h klines →
  `build_engine_inputs(bars, zones_from_bars=True)[-1]` → `run_pipeline` → 打印 TradePlan（`--json` 可机器读）；
- 修改 `src/structure_sentinel/api/cli.py`：仅 `--instrument` 的 help 文案「当前已注册 10 个」→「18 个」；
- 修改 `tests/test_adapters.py`（10 → 18 个名单）、`tests/test_cli.py`（help 文案）；
- 新增 `tests/test_adapters_binance_spot.py`（8 项：symbol 映射 / 注册 / Crypto 口径 / JSON=默认 / 与 btc 只差 3 项 /
  `adapter_for` 返回 `CryptoAdapter`）、`tests/test_run_pipeline_from_bars.py`（文本/JSON 输出、少 bar 拒绝、缺历史拒绝、坏 interval 拒绝）；
- 修改 `docs/architecture.md` §3.2 适配器清单加一行；新增 `docs/reports/card-8-1-spot-calibration.md`。

### 7.2 8 个 symbol 的可得历史 / ATR% / 默认阈值回测

见 `docs/reports/card-8-1-spot-calibration.md`（表格由临时采集脚本生成，采集口径写在该文件开头）。
关键读数与解读见该文件「读法」；**不做 §10.3 判定**（D5：多数标的上市不满 3 年）。

### 7.5 偏差与说明

- **`api/cli.py` 有一行改动**（原卡 §2 未列）：`--instrument` 的 help 文案里写死了「当前已注册 10 个」，注册 8 个新品种后
  必须同步为「18 个」——纯文案，不动任何行为；
- **采集脚本不入库**：本机对 `data-api.binance.vision` 的**连续分页很敏感**（单页 ~1–4 s；紧跟着再发请求会长时间阻塞），
  临时采集脚本自己加了「页间 sleep 2s + 3 次重试」才稳定；正式代码（`services/history.py`）**未改动**；
- **「上市日期」的取法**：单次请求 `startTime=2017-01-01&limit=1` 拿到该 symbol 最早可得的那根 K 线日期（不是 §10.3 口径，只是读数）。

