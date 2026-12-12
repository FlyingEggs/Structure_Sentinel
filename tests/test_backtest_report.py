"""报表渲染：文本/JSON 两种形态，缺指标写 n/a / null。"""

from __future__ import annotations

import json

from structure_sentinel.backtest.metrics import summarize
from structure_sentinel.backtest.report import render_json, render_text
from structure_sentinel.models.contracts import (
    BacktestResult,
    Manifest,
    TradeOutcome,
)

MANIFEST = Manifest(
    backtest_id="a" * 64,
    data_hash="b" * 64,
    params_hash="c" * 64,
    thresholds_hash="d" * 64,
    engine_version="e" * 64,
)


def _trade(net: float, *, reason: str = "TARGET") -> TradeOutcome:
    return TradeOutcome(
        symbol="BTCUSDT",
        direction="SHORT",
        entry_time="2026-01-01T00:00:00+00:00",
        entry_price=101.0,
        exit_time="2026-01-01T02:00:00+00:00",
        exit_price=96.96,
        stop_loss=103.02,
        take_profit=96.96,
        size_pct=0.1,
        gross_return=net,
        net_return=net,
        exit_reason=reason,
        holding_days=0.083,
    )


def _result(outcomes: tuple[TradeOutcome, ...]) -> BacktestResult:
    return BacktestResult(
        outcomes=outcomes,
        metrics=summarize(outcomes),
        manifest=MANIFEST,
        bars=34,
    )


def test_text_report_lists_manifest_and_metrics() -> None:
    """文本报表要能人读：清单 id、指标、成交行。"""
    text = render_text(_result((_trade(0.04),)))

    assert "BACKTEST REPORT" in text
    assert MANIFEST.backtest_id in text
    assert "win_rate" in text
    assert "SHORT" in text and "TARGET" in text


def test_text_report_marks_missing_metrics() -> None:
    """没有成交时指标写 n/a，而不是 0。"""
    text = render_text(_result(()))

    assert "n/a" in text
    assert "(no trades)" in text


def test_json_report_is_machine_readable() -> None:
    """JSON 报表可解析，缺指标为 null。"""
    payload = json.loads(render_json(_result(())))

    assert payload["manifest"]["backtest_id"] == MANIFEST.backtest_id
    assert payload["metrics"]["win_rate"] is None
    assert payload["trades"] == []


def test_json_report_includes_trades() -> None:
    """有成交时逐笔写出（4-12 与外部核对都靠它）。"""
    payload = json.loads(render_json(_result((_trade(0.04),))))

    assert len(payload["trades"]) == 1
    assert payload["trades"][0]["exit_reason"] == "TARGET"
