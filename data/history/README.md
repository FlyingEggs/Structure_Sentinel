# 历史数据目录约定（卡 4-7）

本目录存放**你自己准备好的**历史行情，回测链路只读不抓。

## 0. 怎么拿到数据（卡 7-5）

仓里**不放**历史 CSV（`.gitignore` 忽略 `data/history/*.csv`）：可复算性靠
「下载命令 + 数据指纹 + 报表」，而不是把几 MB 数据塞进 git。

```bash
# 1) 下载（Binance 公共端点，无需 key；分页按 startTime 递进，写前校验严格递增）
uv run python scripts/fetch_history.py --symbol BTCUSDT --interval 1h \
    --start 2022-12-01 --end 2026-12-16 --out data/history/btc_1h.csv
# stdout: rows=… first=… last=… span_days=… sha256=…   ← 指纹抄进报表

# 2) 回测（清算区由逐 bar 尾随窗口现算，禁止前视）
uv run python scripts/run_backtest.py --data data/history/btc_1h.csv \
    --zones-from-bars --spread-bps 2 --commission-bps 4 --audit

# 3) 首轮阈值校准（样本内选优 + 样本外判定 §10.3）
uv run python scripts/calibrate.py --data data/history/btc_1h.csv --instrument btc \
    --spread-bps 2 --commission-bps 4 \
    --report docs/reports/card-7-5-btc-1h-calibration
```

两次运行的口径差异（卡 7-5 D3）：``run_backtest.py`` 现在把每根 bar 的 ``EngineInput.bars``
裁成**定长尾随窗口**（默认 200 根，≥ 2×ADX(14)=28），所以 L6 的成交量均值基线是「近 200 根」，
不再是「从头到当前」；换来的是 O(n·w) 内存（旧写法 5 年 1h 约 9.6 亿个对象）。

## 1. 文件与命令

```bash
uv run python scripts/run_backtest.py --data tests/fixtures/history/btc_bars_sample.csv
uv run python scripts/run_backtest.py --data tests/fixtures/history/btc_bars_sample.csv \
    --zones tests/fixtures/history/btc_zones_sample.json --spread-bps 2 --commission-bps 4
```

不给 `--zones` 时清算区为空 → 引擎在 L3 判「无方向偏好」→ 报表输出 `trades=0` 与 `null` 指标。
这是**正确行为**：没有燃料结构就不该有交易。

## 2. CSV schema

| 列 | 必填 | 说明 |
|---|---|---|
| `timestamp` | ✅ | UTC ISO8601（如 `2026-01-01T00:00:00+00:00`）；解析后必须**严格递增** |
| `open/high/low/close/volume` | ✅ | 浮点数；缺失或非数字直接报错（不补 0） |
| `factor` | 复权时必填 | 复权因子（> 0）；`--adjustment back` 时价格 × factor |
| `contract` | 拼接时必填 | 合约代码；`--continuous` 时按此列消除换月跳空 |

## 3. 两种口径

- **后复权（`adjustment="back"`）**：价格 × `factor`，成交量不变。**要求 `factor` 列**，缺列报错——绝不假装复权过。
- **主力拼接（`continuous=True`）**：换月处把**历史价格**整体抬到新合约价位（因子 = 新合约开盘 / 前一根收盘），
  消除跳空；顺序是「先拼接、后复权」。

两者都可以跑同一份策略并输出对比；差异必须能解释，解释不了就是数据有问题。

## 4. 指标定义（实现与本文必须一致）

| 指标 | 定义 |
|---|---|
| 胜率 | 盈利笔数 / 总笔数 |
| 盈亏比 | 平均盈利 / 平均亏损（没有亏损单时返回 `None`，不是 `inf`） |
| 期望 | 每笔盈亏的算术均值（按 `size_pct` 参与的账户货币） |
| 最大回撤 | 含成本净值曲线的峰值到谷值最大跌幅（0-1） |
| 无交易 | 全部指标为 `None`，`final_equity` 保持初始值 |

## 5. 成交语义（卡 4-12 会复核）

1. 第 `i` 根出信号 → 第 `i+1` 根**开盘价**成交（禁止同 bar 成交）；
2. 同一根 bar 同时触及止损与目标 → **按止损计**（悲观假设）；
3. 越过计划的时间止损截止 → 按该 bar 开盘价平仓，原因 `TIME_STOP`；
4. 数据跑完仍未平仓 → 最后一根开盘价平仓，原因 `END_OF_DATA`。

## 6. 成本声明

`CostModel` 的四个分量（价差 / 滑点 / 手续费 / 资金费）**全部必须显式声明**（可以为零），
`declared=False` 时卡 4-12 会判 `NOT VERIFIED`——零成本 ≠ 成本已核验。

## 7. IV 滚动历史（卡 8-15 / 8-15b）

`us_stock` 每次 live 运行把 CBOE `iv30` 追加到 `data/history/iv/<SYMBOL>.jsonl`（gitignore；`IV_HISTORY_DIR` 可覆盖目录）。
冷启动可用 DoltHub 历史期权库回填（**近似口径** `dolthub_atm30_approx`，与 CBOE `iv30` 有约 +10% 系统偏差；只补缺失日）：

```bash
uv run python scripts/backfill_iv_history.py --symbol NVDA --days 30
# stdout: symbol=NVDA days=22 picked=22 skipped=0 added=22 dup=0 first=… last=…
```

- 逐日窄查询很慢（单日 10–40s；**区间查询会 `context deadline exceeded`**）——默认只回 30 个自然日
  （≈ 20+ 交易日，够 `MIN_SAMPLES = 20` 起步）；
- 已有日期（live 值）一律不覆盖；`--dry-run` 只查不写。

## 8. ETF 份额快照（卡 8-17）

ETF 级「净流入」的免费替代：从 stockanalysis ETF 页解析 价格 / Assets / Shares Out，按
`shares_est = assets_usd ÷ price` **估算**份额，写 `data/history/etf_shares/<TICKER>.jsonl`（gitignore），
并用上一交易日的份额算 `flow_usd_est = Δshares_est × price`。

- **估算而非官方份额**：Assets ±$5M ⇒ 份额 ±~7k（约 0.0007%）；`Shares Out` 文本只有两位有效数字（仅留痕）；
- 只做 ETF 级（个股没有「ETF 净流入」语义，不接 `us_stock`）；历史只能从上线日起逐日累积。

```bash
uv run python scripts/snapshot_etf_shares.py --tickers SPY,QQQ,IVV
# stdout: ticker=SPY day=2026-12-17 shares_est=… flow_usd_est=None
```
