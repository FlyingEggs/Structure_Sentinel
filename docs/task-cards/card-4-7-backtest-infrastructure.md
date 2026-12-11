# 卡 4-7 · 回测基建（历史落盘 + 复权/主力拼接 + 阈值报表）

- **状态**：待批准
- **前置**：4-3（`PaperTrader` + `trade_log`）
- **解锁**：策略验收（胜率/盈亏比/MDD）、实盘卡 4-10 的前置证据
- **方案依据**：`docs/architecture.md` §10.3 §12 §13
- **硬约束**：**不新增依赖**（禁止 pandas / numpy / pyarrow）→ 全部用 stdlib + 现有 `httpx`

## 1. 目标
建立可复现的回测链路：历史数据落盘 → 逐 bar 回放 → 复用**同一套引擎**产出 `TradePlan` → 交给 `PaperTrader` 模拟成交 → 输出指标报表。
让"策略有效性"从口头判断变成一张可核对的报表（胜率 / 盈亏比 / 最大回撤 / 样本外表现）。

## 2. 修改范围（In-Scope）
- [ ] 新增 `src/structure_sentinel/backtest/__init__.py`、`loader.py`、`runner.py`、`metrics.py`、`report.py`
      - `loader.load_bars(path) -> tuple[Bar, ...]`（CSV：`timestamp,open,high,low,close,volume`，UTC ISO8601）
      - `loader.load_snapshots(path) -> tuple[MarketSnapshot, ...]`（复用 `snapshot_io.parse_snapshot`）
      - `runner.run_backtest(inputs, params, thresholds, *, clock) -> BacktestResult`
      - `metrics.summarize(trades) -> Metrics{win_rate, profit_factor, max_drawdown, trades, expectancy}`
      - `report.render_text(metrics)` / `report.render_json(metrics)`
- [ ] 新增 `scripts/run_backtest.py`（入口：`uv run python scripts/run_backtest.py --data data/history/...`）
- [ ] 新增 `data/history/README.md`（目录约定、CSV schema、复权说明、主力拼接规则）
- [ ] 新增 `tests/fixtures/history/btc_bars_sample.csv`（≥20 行合成样本，用于单测）
- [ ] 新增 `tests/test_backtest_loader.py`、`test_backtest_runner.py`、`test_backtest_metrics.py`
- [ ] 修改 `services/panel.py`？**不**（回测不经过面板）

## 3. 非任务范围（Out-of-Scope）
- [ ] 不做数据抓取/下载（历史数据由使用者放到 `data/history/`）
- [ ] 不做参数寻优/网格搜索
- [ ] 不做可视化图表（只出文本/JSON 报表）
- [ ] 不改引擎任何判定逻辑（回测必须复用现有 `run_pipeline`）
- [ ] 不新增依赖

## 4. 实现约束
- **引擎复用**：回测必须调用 `engine.pipeline.run_pipeline`，禁止复制一份"回测专用逻辑"（否则回测与实盘分叉）
- **复权/主力拼接双轨**：`loader` 支持 `adjustment="none" | "back"` 与 `continuous="true"`，两种口径都要能跑同一份策略并输出对比
- 时间：全部 UTC；`Bar.timestamp` 严格递增校验
- 指标定义写进 `data/history/README.md`：
  - 胜率 = 盈利笔数 / 总笔数；盈亏比 = 平均盈利 / 平均亏损；MDD = 峰值到谷值最大回撤
  - 期望 = 胜率×平均盈利 −（1−胜率）×平均亏损
- 无交易时指标返回 `None` 而不是 0（避免"没信号看起来像完美策略"）
- 禁止 `print`；报表由 CLI/函数返回字符串

## 5. 验收标准
- [ ] `uv run pytest` 全绿，覆盖率 ≥ 96%
- [ ] `uv run ruff check .` / `ruff format --check .` / `uv run mypy .` / `uv run lint-imports` 全绿
- [ ] 样本 CSV 回测：`trades > 0`，`win_rate ∈ [0,1]`，`max_drawdown ∈ [0,1]`
- [ ] 全亏损样本：`win_rate == 0.0`、`profit_factor == 0.0`；无交易样本：`win_rate is None`
- [ ] 同一份数据，`adjustment=none` 与 `back` 两次运行都能完成并输出对比（差异可解释）
- [ ] 回测调用的是 `run_pipeline`（`grep -r "def run_backtest" -A20 backtest/runner.py` 可见调用；架构测试断言 `backtest` 不得复制层逻辑）
- [ ] `scripts/run_backtest.py --data tests/fixtures/history/btc_bars_sample.csv` 可跑通并打印报表
- [ ] `git diff --stat` 仅含上述 9 个文件
- [ ] 定向变异：`backtest/metrics.py`、`backtest/loader.py` survived = 0

## 6. 回退方案
回测为独立子包，不参与 CLI 主链路；删除 `backtest/` 与 `scripts/` 不影响现有系统。
