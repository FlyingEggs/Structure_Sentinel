"""报表渲染：把 ``BacktestResult`` 变成文本或 JSON（不打印、不写文件）。"""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any

from structure_sentinel.models.contracts import BacktestResult

NA = "n/a"
REPORT_OPTIONS: dict[str, Any] = {"ensure_ascii": False, "indent": 2, "sort_keys": True}


def render_text(result: BacktestResult) -> str:
    """人读报表：清单 + 指标 + 前几笔成交。"""
    metrics = result.metrics
    lines = [
        "=== BACKTEST REPORT ===",
        f"backtest_id : {result.manifest.backtest_id}",
        f"engine      : {result.manifest.engine_version[:12]}",
        f"bars        : {result.bars}",
        f"trades      : {metrics.trades}",
        f"win_rate    : {_fmt(metrics.win_rate)}",
        f"profit_fact : {_fmt(metrics.profit_factor)}",
        f"expectancy  : {_fmt(metrics.expectancy)}",
        f"max_dd      : {_fmt(metrics.max_drawdown)}",
        f"final_equity: {metrics.final_equity:.4f}",
        "--- trades ---",
    ]
    lines.extend(_trade_line(item) for item in result.outcomes[:10])
    if not result.outcomes:
        lines.append("(no trades)")
    return "\n".join(lines)


def render_json(result: BacktestResult) -> str:
    """机读报表：缺指标写 ``null``（而不是 0）。"""
    payload: dict[str, Any] = {
        "manifest": asdict(result.manifest),
        "bars": result.bars,
        "metrics": asdict(result.metrics),
        "trades": [asdict(item) for item in result.outcomes],
    }
    return json.dumps(payload, **REPORT_OPTIONS)


def _fmt(value: float | None) -> str:
    return NA if value is None else f"{value:.6f}"


def _trade_line(trade: Any) -> str:
    return (
        f"{trade.entry_time} -> {trade.exit_time} {trade.direction} "
        f"{trade.exit_reason} net={trade.net_return:+.5f}"
    )
