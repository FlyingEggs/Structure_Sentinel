"""按批次收窄 mutmut 作用域（本地与 CI 共用的小工具）。

为什么需要它：全量跑要 7000+ 个变异体（数小时），而 mutmut 的批次隔离只能靠
「临时改 `pyproject.toml` 的三个键」实现。手工改容易漏、也容易忘记还原，所以收敛成脚本。

用法：
    uv run python scripts/mutmut_scope.py --list
    uv run python scripts/mutmut_scope.py --batch batch1_3     # 只改配置
    uv run python scripts/mutmut_scope.py --run batch1_3       # 改配置 → 跑 → 汇总
    uv run python scripts/mutmut_scope.py --run-all            # CI 夜间用
    uv run python scripts/mutmut_scope.py --restore            # 等价 git checkout -- pyproject.toml

纪律：只改 `source_paths` / `pytest_add_cli_args_test_selection` / `also_copy` 三个键，
不动依赖、不动 pytest 配置；任何路径结束都会还原 pyproject.toml。
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYPROJECT = ROOT / "pyproject.toml"
# 卡 6a：patch 前把原文备份到这里，restore 逐字还原（避免 git checkout 误删无关改动）
_BACKUP = ROOT / ".mutmut-scope.pyproject.bak"
SRC = "src/structure_sentinel"
EXIT_OK = 0
EXIT_FAIL = 1
EXIT_INPUT_ERROR = 2


@dataclass(frozen=True, slots=True)
class Batch:
    """一个变异批次：作用域 + 对应的测试选择。"""

    sources: tuple[str, ...]
    tests: tuple[str, ...]


BATCHES: dict[str, Batch] = {
    "batch1_3": Batch(
        sources=(
            f"{SRC}/services/sources/http.py",
            f"{SRC}/services/sources/__init__.py",
            f"{SRC}/services/sources/coinglass.py",
        ),
        tests=(
            "tests/test_http_transport.py",
            "tests/test_sources_coinglass.py",
            "tests/test_sources_base.py",
            "tests/test_sources_contracts.py",
            "tests/test_sources_errors.py",
        ),
    ),
    "batch2": Batch(
        sources=(f"{SRC}/services/panel.py",),
        tests=(
            "tests/test_panel.py",
            "tests/test_panel_wiring.py",
            "tests/test_panel_render.py",
        ),
    ),
    "batch4": Batch(
        sources=(f"{SRC}/services/snapshot_io.py",),
        tests=(
            "tests/test_snapshot_io.py",
            "tests/test_snapshot_io_rejects.py",
            "tests/test_dump_snapshot.py",
            "tests/test_cli.py",
        ),
    ),
    "batch5": Batch(
        sources=(f"{SRC}/api/cli.py",),
        tests=("tests/test_cli.py", "tests/test_decision.py"),
    ),
    # 卡 9-36 阶段 A：批 6 原选择集（卡 4-1 时代的 2 个文件）没覆盖 btc.py 后来的方法
    # （funding/fragility/bars/macro/zones/event_windows… 的测试在别的文件里）→ 大片「假幸存」。
    # 这里把覆盖 CryptoAdapter 的测试并进来（并集 = batch13/15/17/21 + 现货/主流币/内部用例）。
    "batch6": Batch(
        sources=(
            f"{SRC}/services/adapters/btc.py",
            f"{SRC}/services/adapters/eth.py",
            f"{SRC}/services/adapters/__init__.py",
        ),
        tests=(
            "tests/test_adapters.py",
            "tests/test_adapters_eth.py",
            "tests/test_adapters_binance_spot.py",
            "tests/test_adapters_crypto_majors.py",
            "tests/test_adapters_internals.py",
            "tests/test_adapters_market_data.py",
            "tests/test_sources_binance.py",
            "tests/test_sources_binance_futures.py",
            "tests/test_sources_calendar.py",
            "tests/test_sources_fred.py",
            "tests/test_fragility_metrics.py",
            "tests/test_funding_flow.py",
            "tests/test_decision.py",
            # 同 batch14 的强测试：get_params / registration 的变异要靠它们才杀得掉
            "tests/test_quality_gates.py",
            "tests/test_instrument_params_snapshot.py",
            "tests/test_instrument_params_io.py",
        ),
    ),
    "batch7": Batch(
        sources=(
            f"{SRC}/engine/layers/trend.py",
            f"{SRC}/engine/layers/market_state.py",
            f"{SRC}/services/sources/fred.py",
        ),
        tests=(
            "tests/test_engine_trend.py",
            "tests/test_engine_market_state.py",
            "tests/test_sources_fred.py",
        ),
    ),
    "batch8": Batch(
        sources=tuple(
            f"{SRC}/backtest/{name}.py"
            for name in (
                "loader",
                "costs",
                "metrics",
                "manifest",
                "export",
                "report",
                "runner",
            )
        ),
        tests=tuple(
            f"tests/test_backtest_{name}.py"
            for name in (
                "loader",
                "costs",
                "metrics",
                "manifest",
                "export",
                "report",
                "runner",
            )
        ),
    ),
    "batch9": Batch(
        sources=tuple(
            f"{SRC}/backtest/audit/{name}.py"
            for name in (
                "__init__",
                "types",
                "stats",
                "fill_timing",
                "lookahead",
                "expansion",
                "randomized",
                "independence",
                "oos",
                "costs",
                "report",
            )
        ),
        tests=(
            "tests/test_backtest_audit_stats.py",
            "tests/test_backtest_audit_checks.py",
            "tests/test_backtest_audit_report.py",
            "tests/test_backtest_audit_adversarial.py",
        ),
    ),
    "batch10a": Batch(
        sources=(
            f"{SRC}/services/adapters/parsing.py",
            f"{SRC}/services/session_rules.py",
        ),
        tests=("tests/test_adapters_parsing.py", "tests/test_session_rules.py"),
    ),
    "batch10b": Batch(
        sources=(
            f"{SRC}/services/adapters/metal.py",
            f"{SRC}/services/adapters/commodity.py",
            f"{SRC}/services/sources/cftc.py",
            f"{SRC}/services/sources/eastmoney.py",
            f"{SRC}/services/sources/exchange.py",
        ),
        tests=(
            "tests/test_adapters_metal.py",
            "tests/test_adapters_commodity.py",
            "tests/test_adapters_internals.py",
            "tests/test_adapters_parsing.py",
            "tests/test_instrument_params_io.py",
            "tests/test_instrument_params_snapshot.py",
        ),
    ),
    "batch11": Batch(
        sources=(f"{SRC}/engine/layers/portfolio.py",),
        tests=(
            "tests/test_engine_portfolio.py",
            "tests/test_engine_portfolio_internals.py",
        ),
    ),
    # 卡 6c：组合根 + 引擎输入翻译
    "batch12": Batch(
        sources=(
            f"{SRC}/app/decision.py",
            f"{SRC}/services/decision.py",
        ),
        tests=("tests/test_decision.py", "tests/test_cli.py"),
    ),
    # 卡 7-1：数据供电（K 线 / FRED release dates / 事件日历 / 适配器接线）
    "batch13": Batch(
        sources=(
            f"{SRC}/services/sources/binance.py",
            f"{SRC}/services/sources/calendar.py",
            f"{SRC}/services/sources/fred.py",
            f"{SRC}/services/adapters/btc.py",
        ),
        tests=(
            "tests/test_sources_binance.py",
            "tests/test_sources_calendar.py",
            "tests/test_sources_fred.py",
            "tests/test_adapters.py",
            "tests/test_adapters_eth.py",
            "tests/test_adapters_market_data.py",
        ),
    ),
    # 卡 6a：端口位移（InstrumentAdapter 从适配层迁到 models.ports）
    "batch14": Batch(
        sources=(
            f"{SRC}/models/ports.py",
            f"{SRC}/services/adapters/__init__.py",
            f"{SRC}/execution/order_translator.py",
        ),
        tests=(
            "tests/test_quality_gates.py",
            "tests/test_adapters.py",
            "tests/test_adapters_eth.py",
            "tests/test_order_translator.py",
            "tests/test_instrument_params_snapshot.py",
            "tests/test_instrument_params_io.py",
        ),
    ),
    # 卡 7-2：L4 免费资金面（合约端点 + 缺数据降级）
    "batch15": Batch(
        sources=(
            f"{SRC}/services/sources/binance_futures.py",
            f"{SRC}/services/funding_flow.py",
        ),
        tests=(
            "tests/test_sources_binance_futures.py",
            "tests/test_funding_flow.py",
            "tests/test_adapters_market_data.py",
            "tests/test_decision.py",
        ),
    ),
    # 卡 7-2 Phase 2：L3 成交密集区代理（本卡新增模块 —— 门槛 survivors=0）
    "batch16": Batch(
        sources=(f"{SRC}/services/sources/volume_profile.py",),
        tests=(
            "tests/test_sources_volume_profile.py",
            "tests/test_adapters_market_data.py",
            "tests/test_panel.py",
        ),
    ),
    # 参数校验（存量模块，历史上的变异债务并入卡 5 统一处理）
    "batch18": Batch(
        sources=(f"{SRC}/services/adapters/params_io.py",),
        tests=(
            "tests/test_instrument_params_io.py",
            "tests/test_instrument_params_snapshot.py",
        ),
    ),
    # 卡 7-2 Phase 2：加密适配器的 L3 燃料来源开关（代理路径）
    "batch17": Batch(
        sources=(f"{SRC}/services/adapters/btc.py",),
        tests=(
            "tests/test_adapters_market_data.py",
            "tests/test_adapters.py",
        ),
    ),
    # 卡 9-1：闸门「单笔风险」口径（风险 = 敞口 × 止损距离 + max_position_pct）
    "batch19": Batch(
        sources=(f"{SRC}/execution/risk_gate.py",),
        tests=(
            "tests/test_risk_gate.py",
            "tests/test_decision.py",
        ),
    ),
    # 卡 7-3：L3.6 脆弱性状态（只出敞口乘数，不做方向否决）
    "batch20": Batch(
        sources=(f"{SRC}/engine/layers/fragility.py",),
        tests=(
            "tests/test_engine_fragility.py",
            "tests/test_engine_pipeline.py",
        ),
    ),
    # 卡 7-4：L3.6 阶段 B（BBW / 多空比历史分位 → 适配器填 FragilityInput）
    "batch21": Batch(
        sources=(
            f"{SRC}/services/fragility_metrics.py",
            f"{SRC}/services/sources/binance_futures.py",
            f"{SRC}/services/adapters/btc.py",
        ),
        tests=(
            "tests/test_fragility_metrics.py",
            "tests/test_sources_binance_futures.py",
            "tests/test_adapters_market_data.py",
            "tests/test_adapters.py",
        ),
    ),
    # 卡 9-3：L7 仓位上限 + 杠杆进分母
    "batch22": Batch(
        sources=(f"{SRC}/engine/layers/position.py",),
        tests=(
            "tests/test_engine_position.py",
            "tests/test_engine_pipeline.py",
            "tests/test_engine_fragility.py",
        ),
    ),
    # 卡 9-4：回测 runner 走闸门
    "batch23": Batch(
        sources=(f"{SRC}/backtest/runner.py",),
        tests=("tests/test_backtest_runner.py",),
    ),
    # 卡 9-5：大仓位确认口径（原始仓位超上限才需人工确认）
    "batch24": Batch(
        sources=(f"{SRC}/execution/risk_gate.py",),
        tests=(
            "tests/test_risk_gate.py",
            "tests/test_decision.py",
        ),
    ),
    # 卡 7-5：历史数据管道 + 回测供电 + 策略验收脚手架
    "batch25": Batch(
        sources=(
            f"{SRC}/services/history.py",
            f"{SRC}/services/backtest_inputs.py",
            f"{SRC}/backtest/calibration.py",
        ),
        tests=(
            "tests/test_history.py",
            "tests/test_backtest_inputs.py",
            "tests/test_backtest_calibration.py",
            "tests/test_run_backtest_cli.py",
        ),
    ),
    # 卡 7-7：L8 出场口径（止损 FIXED/ATR 与来源、目标取「满足 R:R 的燃料区」）
    # 说明：`engine/pipeline.py` 本体已归 batch26；这里只放 `exit.py`，
    # 但测试集必须带上 pipeline/fragility/fuel/trend/market_state —— exit 的口径最终由流水线用例覆盖。
    "batch27": Batch(
        sources=(f"{SRC}/engine/layers/exit.py",),
        tests=(
            "tests/test_engine_exit.py",
            "tests/test_engine_pipeline.py",
            "tests/test_engine_fragility.py",
            "tests/test_fuel_structure.py",
            "tests/test_engine_trend.py",
            "tests/test_engine_market_state.py",
            "tests/test_backtest_calibration.py",
        ),
    ),
    # 卡 7-10：分批止盈（`exit.py` 的分批价 + `runner.py` 的两腿加权）
    # 测试集带上 exit 口径、runner 时序、导出（字段集）与 metrics（加权净收益直接进指标）。
    "batch29": Batch(
        sources=(
            f"{SRC}/backtest/runner.py",
            f"{SRC}/engine/layers/exit.py",
        ),
        tests=(
            "tests/test_backtest_runner.py",
            "tests/test_engine_exit.py",
            "tests/test_backtest_export.py",
            "tests/test_backtest_metrics.py",
            "tests/test_backtest_calibration.py",
        ),
    ),
    # 卡 7-8：移动止损（`exit.py` 的纯函数 + 回测 `runner.py` 的逐 bar 时序）
    # 测试集必须同时带上 exit 的口径用例、runner 的时序用例，以及校准/流水线（阈值默认值快照）。
    "batch28": Batch(
        sources=(
            f"{SRC}/backtest/runner.py",
            f"{SRC}/engine/layers/exit.py",
        ),
        tests=(
            "tests/test_backtest_runner.py",
            "tests/test_engine_exit.py",
            "tests/test_backtest_calibration.py",
            "tests/test_engine_pipeline.py",
        ),
    ),
    # 卡 8-4：美股数据源（东财排名/日线 + 腾讯日线备选；扫描脚本不在变异范围）
    "batch30": Batch(
        sources=(
            f"{SRC}/services/sources/eastmoney_us.py",
            f"{SRC}/services/sources/tencent_us.py",
        ),
        tests=(
            "tests/test_sources_eastmoney_us.py",
            "tests/test_sources_tencent_us.py",
            "tests/test_scan_us_market.py",
        ),
    ),
    # 卡 8-5：SEC 官方校验源 + 新浪美股日线第三源（扫描脚本与 http 端口不进批次，只保新模块）
    "batch31": Batch(
        sources=(
            f"{SRC}/services/sources/sec_edgar.py",
            f"{SRC}/services/sources/sina_us.py",
        ),
        tests=(
            "tests/test_sources_sec_edgar.py",
            "tests/test_sources_sina_us.py",
            "tests/test_scan_us_market.py",
            "tests/test_http_transport.py",
        ),
    ),
    # 卡 8-6：燃料形态契约（models 仅追加字段；可变异的是 L3 形态汇总纯函数）
    "batch32": Batch(
        sources=(f"{SRC}/services/fuel_structure.py",),
        tests=(
            "tests/test_fuel_structure.py",
            "tests/test_fuel_type_contract.py",
            "tests/test_engine_pipeline.py",
            "tests/test_snapshot_io.py",
            "tests/test_snapshot_io_rejects.py",
        ),
    ),
    # 卡 8-7：L3 形态解读 + L3.5 锚定 + L3.6 螺旋（默认中性；跨 L3/L5/L3.6/流水线一起收口）
    "batch33": Batch(
        sources=(
            f"{SRC}/services/anchor.py",
            f"{SRC}/services/odds.py",
            f"{SRC}/services/fuel_structure.py",
            f"{SRC}/engine/layers/fragility.py",
            f"{SRC}/engine/pipeline.py",
        ),
        tests=(
            "tests/test_anchor.py",
            "tests/test_odds.py",
            "tests/test_fuel_structure.py",
            "tests/test_engine_fragility.py",
            "tests/test_engine_pipeline.py",
        ),
    ),
    # 卡 8-9：GEX 真源（CBOE 延迟期权链）：URL/请求头/窗口/墙/份额/名义/翻转/比率全在 gex.py
    "batch34": Batch(
        sources=(f"{SRC}/services/sources/gex.py",),
        tests=(
            "tests/test_sources_gex.py",
            "tests/test_sources_clients.py",
            "tests/test_adapters_us_stock.py",
        ),
    ),
    # 卡 8-11：UsStockAdapter 日线 bars（三源 auto 降级）+ ETF 可选降级
    "batch35": Batch(
        sources=(f"{SRC}/services/adapters/us_stock.py",),
        tests=("tests/test_adapters_us_stock.py",),
    ),
    # 卡 8-12：非加密 live 入口（按 asset_class 分流不混基准快照 + CLI key 按品种校验）
    "batch36": Batch(
        sources=(
            f"{SRC}/api/cli.py",
            f"{SRC}/services/decision.py",
            f"{SRC}/services/pipeline.py",
        ),
        tests=(
            "tests/test_cli.py",
            "tests/test_decision.py",
            "tests/test_pipeline.py",
        ),
    ),
    # 卡 8-13：UsStockAdapter 数据补齐（fragility / macro / events）
    "batch37": Batch(
        sources=(f"{SRC}/services/adapters/us_stock.py",),
        tests=("tests/test_adapters_us_stock.py",),
    ),
    # 卡 7-6：L8 之后的赚赔率（R:R）闸门
    # 测试集必须覆盖 pipeline 调用的每一层（漏掉谁，谁的断言就不在选中范围里 → 假幸存）：
    # 首次跑时只因少了 fragility/fuel/trend/market_state 四个文件，_fragility_label 的 9 个
    # 变异体全部"幸存"（其实 tests/test_engine_fragility.py 里有精确断言）。
    "batch26": Batch(
        sources=(f"{SRC}/engine/pipeline.py",),
        tests=(
            "tests/test_engine_pipeline.py",
            "tests/test_engine_fragility.py",
            "tests/test_fuel_structure.py",
            "tests/test_engine_trend.py",
            "tests/test_engine_market_state.py",
            "tests/test_backtest_calibration.py",
        ),
    ),
    # 卡 8-14：L4 capital 分流 + degraded 区分（funding_flow / odds / pipeline）
    # 测试集 = batch26 的 pipeline 覆盖 ∪ funding_flow/odds/panel 断言（漏文件 → 假幸存）
    "batch38": Batch(
        sources=(
            f"{SRC}/services/funding_flow.py",
            f"{SRC}/services/odds.py",
            f"{SRC}/engine/pipeline.py",
        ),
        tests=(
            "tests/test_engine_pipeline.py",
            "tests/test_engine_fragility.py",
            "tests/test_fuel_structure.py",
            "tests/test_engine_trend.py",
            "tests/test_engine_market_state.py",
            "tests/test_backtest_calibration.py",
            "tests/test_funding_flow.py",
            "tests/test_odds.py",
            "tests/test_panel_render.py",
        ),
    ),
    # 卡 8-15：IV 分位（iv_history 纯函数/落盘 + gex iv30 + us_stock iv_percentile）
    "batch39": Batch(
        sources=(
            f"{SRC}/services/iv_history.py",
            f"{SRC}/services/sources/gex.py",
            f"{SRC}/services/adapters/us_stock.py",
        ),
        tests=(
            "tests/test_iv_history.py",
            "tests/test_sources_gex.py",
            "tests/test_sources_clients.py",
            "tests/test_adapters_us_stock.py",
        ),
    ),
    # 卡 8-15b：IV 历史回填（DoltHub 客户端 + iv_backfill 纯函数）
    "batch41": Batch(
        sources=(
            f"{SRC}/services/sources/dolthub.py",
            f"{SRC}/services/iv_backfill.py",
        ),
        tests=(
            "tests/test_sources_dolthub.py",
            "tests/test_iv_backfill.py",
            "tests/test_backfill_iv_history_cli.py",
        ),
    ),
    # 卡 8-16：FINRA 卖空量（http 文本口 + finra 解析/客户端 + us_stock 接线）
    "batch40": Batch(
        sources=(
            f"{SRC}/services/sources/http.py",
            f"{SRC}/services/sources/finra.py",
            f"{SRC}/services/adapters/us_stock.py",
        ),
        tests=(
            "tests/test_sources_finra.py",
            "tests/test_sources_clients.py",
            "tests/test_http_transport.py",
            "tests/test_adapters_us_stock.py",
            "tests/test_mirror_finra_short_volume.py",
        ),
    ),
    # 卡 8-17：ETF 份额快照（stockanalysis 解析 + etf_shares 落盘/净流入）
    "batch42": Batch(
        sources=(
            f"{SRC}/services/sources/stockanalysis.py",
            f"{SRC}/services/etf_shares.py",
        ),
        tests=(
            "tests/test_sources_stockanalysis.py",
            "tests/test_etf_shares.py",
            "tests/test_snapshot_etf_shares_cli.py",
        ),
    ),
    # 卡 9-7：TCA 最小闭环（paper_trader 滑点 + tca 汇总/对照 + trade_log 新列）
    "batch43": Batch(
        sources=(
            f"{SRC}/execution/paper_trader.py",
            f"{SRC}/execution/tca.py",
            f"{SRC}/execution/trade_log.py",
        ),
        tests=(
            "tests/test_paper_trader.py",
            "tests/test_tca.py",
            "tests/test_trade_log.py",
            "tests/test_decision.py",
        ),
    ),
    # 卡 9-8：L3.6 deviation（bars 自给 z 分位）—— 只测 fragility_metrics（新函数所在文件）
    "batch44": Batch(
        sources=(f"{SRC}/services/fragility_metrics.py",),
        tests=("tests/test_fragility_metrics.py",),
    ),
    # 卡 9-9：Binance futures metrics 归档（data.binance.vision）→ decay 真源
    "batch45": Batch(
        sources=(f"{SRC}/services/sources/binance_metrics.py",),
        tests=(
            "tests/test_sources_binance_metrics.py",
            "tests/test_adapters_market_data.py",
        ),
    ),
    # 卡 9-10：ETF 流向/份额数据集客户端（isaergun/etf-flows-data CSV）
    "batch46": Batch(
        sources=(f"{SRC}/services/sources/etf_flows_data.py",),
        tests=("tests/test_sources_etf_flows_data.py",),
    ),
    # 卡 9-13：新浪国内商品期货日线源（JSONP 剥壳 + 行解析）→ commodity 适配器 bars
    "batch47": Batch(
        sources=(f"{SRC}/services/sources/sina_futures.py",),
        tests=(
            "tests/test_sources_sina_futures.py",
            "tests/test_adapters_commodity.py",
        ),
    ),
    # 卡 9-15：经典波段 setup 判定（趋势回调 / 唐奇安突破 / RSI2 均值回归 / 压缩突破）
    "batch48": Batch(
        sources=(f"{SRC}/services/swing_setups.py",),
        tests=("tests/test_swing_setups.py",),
    ),
    # 卡 9-14：每日分析与策略日报（解析 / 汇总 / 波段行 / 渲染的纯函数层）
    "batch49": Batch(
        sources=(f"{SRC}/services/daily_report.py",),
        tests=("tests/test_services_daily_report.py",),
    ),
    # 卡 9-17：全品种十层日报 v2（R:R / 分档 / 富信息渲染的纯函数层）
    "batch50": Batch(
        sources=(f"{SRC}/services/watchlist_report.py",),
        tests=("tests/test_services_watchlist_report.py",),
    ),
    # 卡 9-19：商品期货品种池筛选（滚动均值 / 门槛 / 排序 / 渲染的纯函数层）
    "batch51": Batch(
        sources=(f"{SRC}/services/commodity_universe.py",),
        tests=("tests/test_services_commodity_universe.py",),
    ),
    # 卡 9-20：商品季节性统计（月收益 / 月份效应 / 渲染的纯函数层）
    "batch52": Batch(
        sources=(f"{SRC}/services/seasonality.py",),
        tests=("tests/test_services_seasonality.py",),
    ),
    # 卡 9-22：实时监控提醒（tier 跃迁 / 邮件渲染 / 状态读写的纯函数层）
    "batch53": Batch(
        sources=(f"{SRC}/services/alerting.py",),
        tests=("tests/test_services_alerting.py",),
    ),
    # 卡 9-23：商品席位真源（新浪龙虎榜 HTML + SHFE 持仓排名 JSON → 统一 seats[]）
    "batch54": Batch(
        sources=(
            f"{SRC}/services/sources/sina_positions.py",
            f"{SRC}/services/sources/shfe.py",
        ),
        tests=(
            "tests/test_sources_sina_positions.py",
            "tests/test_sources_shfe.py",
        ),
    ),
    # 卡 9-24：商品全合约（新浪 node 映射 + getHQFuturesData）与期限结构（roll_yield 纯函数）
    "batch55": Batch(
        sources=(
            f"{SRC}/services/sources/sina_contracts.py",
            f"{SRC}/services/roll_yield.py",
        ),
        tests=(
            "tests/test_sources_sina_contracts.py",
            "tests/test_roll_yield.py",
        ),
    ),
    # 卡 9-25：商品供给端（东财库存 RPT_FUTU_POSITIONCODE / RPT_FUTU_STOCKDATA）
    "batch56": Batch(
        sources=(f"{SRC}/services/sources/eastmoney_inventory.py",),
        tests=("tests/test_sources_eastmoney_inventory.py",),
    ),
    # 卡 9-26：十层分析定时邮件（报告解析 / 邮件渲染 / 时段调度的纯函数层）
    "batch57": Batch(
        sources=(f"{SRC}/services/email_digest.py",),
        tests=(
            "tests/test_services_email_digest.py",
            "tests/test_monitor.py",
        ),
    ),
    # 卡 9-27：十层逐层留痕 + 参考模型（层解读 / 保本胜率 / 几何胜率 / 期望 / Kelly）
    "batch58": Batch(
        sources=(
            f"{SRC}/services/layer_notes.py",
            f"{SRC}/services/expectancy.py",
        ),
        tests=(
            "tests/test_services_layer_notes.py",
            "tests/test_services_expectancy.py",
        ),
    ),
    # 卡 9-28：批量日线行情层（池 / 缓存 / 缺口 / 源路由的纯函数与编排层；脚本层按惯例不进变异）
    "batch59": Batch(
        sources=(
            f"{SRC}/services/bars_pool.py",
            f"{SRC}/services/bars_provider.py",
        ),
        tests=(
            "tests/test_services_bars_pool.py",
            "tests/test_services_bars_provider.py",
        ),
    ),
    # 卡 9-29：品种池注册表（三类选择 / 映射 / 组装 / 契约自检 / 摘要；脚本层按惯例不进变异）
    "batch60": Batch(
        sources=(f"{SRC}/services/pool_registry.py",),
        tests=("tests/test_services_pool_registry.py",),
    ),
    # 卡 9-30：标准化输入包（bars 块 / 十层投影 / 组包 / manifest / 摘要；脚本层按惯例不进变异）
    "batch61": Batch(
        sources=(f"{SRC}/services/market_packet.py",),
        tests=("tests/test_services_market_packet.py",),
    ),
    # 卡 9-31：DeepSeek 叙事层（prompt 组装 / 解析 / 硬校验 / 渲染 + 聊天客户端；脚本层按惯例不进变异）
    # 卡 9-37：新增 chunk_packets / merge_overview（概览分批），选择集补 test_ai_report.py
    "batch62": Batch(
        sources=(
            f"{SRC}/services/ai_narrative.py",
            f"{SRC}/services/sources/deepseek.py",
        ),
        tests=(
            "tests/test_services_ai_narrative.py",
            "tests/test_sources_deepseek.py",
            "tests/test_ai_report.py",
        ),
    ),
}


# 夜间默认只跑"尚未清零"的批次；已清零的批次留给手动 dispatch
DEFAULT_BATCHES: tuple[str, ...] = (
    "batch1_3",
    "batch4",
    "batch5",
    "batch7",
    "batch8",
    "batch9",
    "batch10b",
)

_SCOPE_KEYS = ("source_paths", "pytest_add_cli_args_test_selection", "also_copy")


def _toml_list(values: tuple[str, ...]) -> str:
    """单元素写成行内数组，多元素写成多行数组（与仓库现有风格一致）。"""
    if len(values) == 1:
        return f'["{values[0]}"]'
    body = ",\n".join(f'    "{value}"' for value in values)
    return f"[\n{body},\n]"


def apply_scope(text: str, batch: Batch) -> str:
    """把三个键替换成本批次作用域；缺键直接报错（不做静默兜底）。"""
    replacements = {
        "source_paths": _toml_list(batch.sources),
        "pytest_add_cli_args_test_selection": _toml_list(batch.tests),
        # sandbox 必须仍能 import 其余模块与门禁脚本（卡 6a：tests import scripts.*）
        "also_copy": '["data/", "src/", "scripts/"]',
    }
    updated = text
    for key in _SCOPE_KEYS:
        pattern = re.compile(rf"^{key} = .*?(?=^[A-Za-z_\[])", re.M | re.S)
        if not pattern.search(updated):
            raise SystemExit(f"pyproject.toml 里找不到可替换的键：{key}")
        updated = pattern.sub(f"{key} = {replacements[key]}\n", updated, count=1)
    return updated


def patch(batch_name: str) -> Batch:
    batch = BATCHES[batch_name]
    original = PYPROJECT.read_text(encoding="utf-8")
    # 只在首次覆盖前备份：连续跑多个批次时，备份必须始终是"最初的干净版本"
    if not _BACKUP.is_file():
        _BACKUP.write_text(original, encoding="utf-8")
    PYPROJECT.write_text(apply_scope(original, batch), encoding="utf-8")
    return batch


def restore() -> None:
    """还原 ``pyproject.toml`` 的作用域三键。

    卡 6a 事故：原实现直接 ``git checkout -- pyproject.toml``，
    会把**同一文件里与变异无关的未提交改动一起清掉**（本卡的门槛/规则集就是这么丢的）。
    改为：patch 时把原文备份到 ``_BACKUP``，restore 优先从备份逐字还原。
    """
    if _BACKUP.is_file():
        PYPROJECT.write_text(_BACKUP.read_text(encoding="utf-8"), encoding="utf-8")
        _BACKUP.unlink()
        return
    subprocess.run(["git", "checkout", "--", "pyproject.toml"], cwd=ROOT, check=False)


def _survivors(output: str) -> list[str]:
    return [line.strip() for line in output.splitlines() if ": survived" in line]


MAX_CHILDREN = 8


def default_children() -> int:
    """按可用核数留一个核给系统，并封顶 8。

    为什么封顶：pytest 进程是 I/O + CPU 混合型，超过 8 个并发在 Windows/共享 runner 上
    反而变慢（本机 16 核实测）；CI 的 4 vCPU runner 会得到 3，2 vCPU 会得到 1。
    """
    return max(1, min(MAX_CHILDREN, (os.cpu_count() or 2) - 1))


def run_batch(batch_name: str, *, children: int | None = None) -> int:
    """收窄 → 跑 mutmut → 汇总存活数（返回退出码，供 CI 判断）。"""
    workers = default_children() if children is None else children
    patch(batch_name)
    stdout = ""
    try:
        print(f"[{batch_name}] mutmut run --max-children {workers}")
        run = subprocess.run(
            ["uv", "run", "mutmut", "run", "--max-children", str(workers)],
            cwd=ROOT,
            check=False,
        )
        if run.returncode != 0:
            print(f"[{batch_name}] mutmut run 失败，退出码 {run.returncode}")
            return EXIT_FAIL
        results = subprocess.run(
            ["uv", "run", "mutmut", "results"],
            cwd=ROOT,
            check=False,
            capture_output=True,
            text=True,
        )
        stdout = results.stdout
    finally:
        restore()
    survivors = _survivors(stdout)
    print(f"[{batch_name}] survived={len(survivors)}")
    for item in survivors:
        print(f"  {item}")
    return EXIT_OK if not survivors else EXIT_FAIL


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="按批次收窄 mutmut 作用域")
    parser.add_argument("--list", action="store_true", help="列出批次")
    parser.add_argument("--batch", choices=sorted(BATCHES), help="只改配置")
    parser.add_argument("--run", choices=sorted(BATCHES), help="改配置并跑一个批次")
    parser.add_argument("--run-all", action="store_true", help="按默认清单依次跑")
    parser.add_argument("--restore", action="store_true", help="还原 pyproject.toml")
    parser.add_argument(
        "--max-children",
        type=int,
        default=None,
        help="mutmut 并发数；缺省按 CPU 核数自适应（核数-1）",
    )
    args = parser.parse_args(argv)

    if args.list:
        for name in sorted(BATCHES):
            batch = BATCHES[name]
            print(f"{name:<10} sources={len(batch.sources)} tests={len(batch.tests)}")
        print(f"max_children={default_children()} (cpu={os.cpu_count()})")
        return EXIT_OK
    if args.restore:
        restore()
        return EXIT_OK
    if args.batch:
        batch = patch(args.batch)
        print(
            f"[{args.batch}] scope set: {len(batch.sources)} sources / {len(batch.tests)} tests"
        )
        return EXIT_OK
    return _run(args)


def _run(args: argparse.Namespace) -> int:
    """跑单个批次或默认清单；两者都没给时打印帮助。"""
    if args.run:
        return run_batch(args.run, children=args.max_children)
    if args.run_all:
        failed = [
            name
            for name in DEFAULT_BATCHES
            if run_batch(name, children=args.max_children) != EXIT_OK
        ]
        if failed:
            print(f"批次仍有幸存者：{', '.join(failed)}")
            return EXIT_FAIL
        return EXIT_OK
    args_parser = argparse.ArgumentParser(description="按批次收窄 mutmut 作用域")
    args_parser.print_help()
    return EXIT_INPUT_ERROR


if __name__ == "__main__":
    raise SystemExit(main())
