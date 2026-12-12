# 卡 4-7 · 回测基建（历史落盘 + 回放 + 成本 + 指标 + 审计清单）

- **状态**：✅ 已完成（2026-10-13；659 tests / 覆盖率 98.52%）
- **前置**：4-3（`PaperTrader` + `trade_log`）、4-8（L0/L0.5，回放才需要完整十层）
- **解锁**：策略验收（胜率/盈亏比/MDD）、卡 4-12（诚实性审计）的输入、卡 4-10 的前置证据
- **方案依据**：`docs/architecture.md` §10.3 §12 §13
- **硬约束**：**不新增依赖**（禁止 pandas / numpy / pyarrow）；全部 stdlib + 现有 `httpx`
- **定位**：本卡只负责「把历史数据喂进我们自己的引擎、把成交记准、把报表算对」。
  「回测可不可信」的判定归卡 4-12，两者不混。

## 1. 目标

建立可复现的回测链路：历史数据落盘 → 逐 bar 回放 → 复用**同一套引擎**产出 `TradePlan`
→ 交给 `PaperTrader`（带显式成本）模拟成交 → 输出指标报表 + 审计清单（manifest）。

## 2. 修改范围（In-Scope）

### 2.1 新增 `src/structure_sentinel/backtest/`

| 文件 | 职责 |
|---|---|
| `__init__.py` | 仅导出 `run_backtest` / `load_bars` / `summarize` |
| `loader.py` | `load_bars(path) -> tuple[Bar, ...]`（CSV：`timestamp,open,high,low,close,volume`，UTC ISO8601，严格递增）；`adjustment="none"\|"back"`、`continuous=False\|True` 两种口径；`split_by_time(bars, out_fraction)` 切样本内/外 |
| `costs.py` | `CostModel{spread_bps, slippage_bps, commission_bps, financing_bps_per_day, adverse_fill}` + `apply_costs(fill_price, direction, model) -> net_price`；**默认值全部为 0 且必须显式声明**（未声明由 4-12 判 `NOT VERIFIED`） |
| `runner.py` | `run_backtest(bars, inputs, params, thresholds, model, *, clock) -> BacktestResult`：逐 bar 调 `run_pipeline`，`decision=="TRADE"` 时交给 `PaperTrader` 成交并落 `TradeRecord` |
| `metrics.py` | `summarize(records, *, initial_equity) -> Metrics`：`trades / win_rate / profit_factor / expectancy / max_drawdown`（**`n_eff` 不在此处**：独立样本估计属于判定，归卡 4-12 的 `audit/stats.py`） |
| `manifest.py` | `build_manifest(data_hash, params, thresholds, engine_version) -> Manifest`；`backtest_id = sha256(canonical_json)`，**canonical 规则**：键排序、float 用 `repr`、时间统一 UTC ISO8601 |
| `export.py` | `write_trades_jsonl(records, path)` / `write_bars_csv(...)`：给卡 4-12 与外部工具（含人工交叉核对）消费 |

### 2.2 其它

- [ ] 新增 `scripts/run_backtest.py`（`uv run python scripts/run_backtest.py --data data/history/btc_1h.csv --out reports/`）
- [ ] 新增 `data/history/README.md`：CSV schema、UTC 约定、复权口径、主力拼接规则、**指标定义**（见 §4）
- [ ] 新增 `tests/fixtures/history/btc_bars_sample.csv`（≥30 行合成样本，含一段可触发交易的形态）
- [ ] 新增 `tests/test_backtest_loader.py`、`test_backtest_costs.py`、`test_backtest_runner.py`、`test_backtest_metrics.py`、`test_backtest_manifest.py`
- [ ] `docs/config_reference.md` 追加 `CostModel` 字段说明（与品种 JSON 的 `costs` 子结构对应）

## 3. 非任务范围（Out-of-Scope）

- [ ] 不做数据抓取/下载（历史数据由使用者放进 `data/history/`）
- [ ] 不做参数寻优/网格搜索（参数面/悬崖归卡 4-12 之后的独立卡）
- [ ] 不做可视化图表（只出文本/JSON 报表）
- [ ] **不改引擎任何判定逻辑**（回测必须复用 `run_pipeline`）
- [ ] 不做「回测可不可信」的判定（that's 卡 4-12）
- [ ] 不新增依赖

## 4. 实现约束

1. **引擎唯一性**：`runner` 只允许调用 `engine.pipeline.run_pipeline`；禁止复制任何层逻辑。
   架构测试新增断言：`backtest/` 内不得出现 `asymmetry_tolerance` / `adx_trend_threshold` 等判定阈值名。
2. **成交语义显式**：`PaperTrader` 一律**下一根 bar 开盘价**成交（禁止 same-bar fill），
   该语义写进 `data/history/README.md` 并由 4-12 的 `fill_timing` 检验复核。
3. **成本必须显式**：`CostModel` 四个分量全部为必填（可为零），`adverse_fill=True` 时
   多头按 `high`、空头按 `low` 成交（最坏成交假设）。禁止用"零成本"当默认且不声明。
4. **指标定义（写进 README，实现与文档一致）**：
   - 胜率 = 盈利笔数 / 总笔数；盈亏比 = 平均盈利 / 平均亏损（亏损均值为 0 时返回 `None`）
   - MDD = 峰值到谷值最大回撤（基于 equity curve，含成本）
   - 期望 = 胜率×平均盈利 −（1−胜率）×平均亏损
   - **无交易 → 全部指标返回 `None`，不返回 0**（避免"没信号看起来像完美策略"）
5. **时间**：全链路 UTC；`Bar.timestamp` 严格递增，重复/回退时刻直接报错（`SnapshotValidationError("bars", ...)`）。
6. **可复现**：`Manifest` 必须能由 `backtest_id` 校验——同一份数据 + 同一份参数 + 同一引擎版本 ⇒ 同一 id；
   报表里打印 `backtest_id` 与 `engine_version`。
7. 禁止 `print`；报表与 CLI 输出由函数返回字符串。

## 5. 验收标准

- [ ] `uv run pytest` 全绿，覆盖率 ≥ 98%（不低于上一卡）
- [ ] `uv run ruff check .` / `ruff format --check .` / `uv run mypy .` / `uv run lint-imports` 全绿
- [ ] 样本 CSV 回测：`trades > 0`、`win_rate ∈ [0,1]`、`max_drawdown ∈ [0,1]`、`profit_factor ≥ 0`
- [ ] 全亏损样本：`win_rate == 0.0`、`profit_factor == 0.0`；无交易样本：`win_rate is None` 且 `expectancy is None`
- [ ] **成交语义**：断言成交价取 `bars[i+1].open`（在 `bar[i]` 出信号），并有一条测试证明"改成 same-bar 会立刻变红"
- [ ] **成本可见**：同一份数据 `costs=0` 与 `costs>0` 两次跑，后者收益严格更低（差额可解释）
- [ ] **清单可复现**：同输入两次 `build_manifest` 得到同一 `backtest_id`；改一个参数则 id 变化
- [ ] 复权/主力双轨：`adjustment=none` 与 `back` 都能跑完并输出对比（差异可解释）
- [ ] `scripts/run_backtest.py --data tests/fixtures/history/btc_bars_sample.csv` 跑通并输出报表
- [ ] 导出：`write_trades_jsonl` 产出的文件可被 `loader` 重新读回（round-trip 断言）
- [ ] `git diff --stat` 仅含上述文件
- [ ] 定向变异：`backtest/` 五个模块 survived = 0（跑法见卡 5「收窄配方」）

## 6. 回退方案

回测为独立子包，不参与 CLI 主链路；删除 `backtest/` 与 `scripts/` 不影响现有系统与十层引擎。

## 7. 实现记录与验收数据（实现期）

| # | 偏差/决策 | 原因 |
|---|---|---|
| 1 | 新增 `backtest/report.py`（卡 §2.1 未列） | 报表渲染从脚本里拆出来才可测、也供卡 4-12 复用；脚本只负责 `sys.stdout.write`（禁止 print） |
| 2 | `run_backtest` 去掉 `initial_equity` 参数 | 3 位置参数 + 2 关键字才满足 ruff `PLR0913`(≤5)；`summarize` 仍保留该参数，净值默认从 100 起算 |
| 3 | **`manifest` 增 `inputs_hash` / `combined_data_hash`** | 实现期发现：只哈希 K 线时，"换清算区"的两次回测结果不同却共用同一个 `backtest_id` —— 那等于假的可复现。已补测试 `test_manifest_changes_when_engine_inputs_change` |
| 4 | 契约（`Bar`/`CostModel`/`TradeOutcome`/`Metrics`/`Manifest`/`BacktestResult`）放 `models/contracts.py` | 项目约定：数据形状单点、行为分层；`backtest/` 只放计算 |
| 5 | 主力拼接方向修正 | 初版把历史价格**压低**到旧合约价位，仍留跳空；正确做法是抬到新合约价位（因子 = 新开盘 / 前收）。被 `test_continuous_splices_rollover_gap` 抓到后修正实现 |
| 6 | 私有 `_Run` / `_Open` 上下文对象 | 一次回放的固定参数打包，避免 `PLR0913` 与长参数表 |
| 7 | 引擎版本 = `engine/` 源码内容哈希 | 手写版本号会"忘了 bump"，导致两份不同逻辑的回测共用 id |

**验收数据**：`uv run pytest` → **659 passed / 覆盖率 98.52%**（`backtest/` 除 `runner.py:120` 一个防御分支外全绿）；
`ruff check` 0；`ruff format --check` 通过；`mypy` 102 文件 0 issue；`lint-imports` 6 条契约 KEPT。

**脚本实跑**：
- `--data tests/fixtures/history/btc_bars_sample.csv` → `trades=0`、指标 `n/a`（无清算区即无方向，如实输出）；
- 加 `--zones tests/fixtures/history/btc_zones_sample.json` → 1 笔 SHORT、`TARGET`、`net=+0.10891`、`final_equity=110.89`。

**未覆盖**：`runner.py:120`（"计划缺止损/仓位时不建仓"）——引擎在 `decision=TRADE` 时必定给出 stop 与仓位，
该分支是防御性代码，实际不可达；保留而不写假测试。

## 7. 与卡 4-12 的边界

| 归属 | 4-7（本卡） | 4-12 |
|---|---|---|
| 关注点 | 数据、成交、成本、指标、清单 | 这套结果**可不可信** |
| 产物 | `BacktestResult` / `TradeRecord` / `Metrics` / `Manifest` | `AuditReport{verdict, severity, issues}` |
| 判定 | 无（只算数） | `PASS / CONDITIONAL PASS / FAIL / INSUFFICIENT` + `P0..P3` |
