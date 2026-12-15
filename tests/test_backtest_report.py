"""报表渲染：文本/JSON 两种形态，缺指标写 n/a / null。"""

from __future__ import annotations

import json
from dataclasses import asdict

from structure_sentinel.backtest.metrics import summarize
from structure_sentinel.backtest.report import render_json, render_text
from structure_sentinel.models.contracts import (
    BacktestResult,
    Manifest,
    TradeOutcome,
)

REPORT_LINE_COUNT = 21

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


def test_text_report_without_trades_is_exact() -> None:
    """没有成交时整份报表逐行相等（n/a、final_equity、分隔符、结尾行都不许漂）。"""
    expected = "\n".join(
        [
            "=== BACKTEST REPORT ===",
            f"backtest_id : {MANIFEST.backtest_id}",
            f"engine      : {MANIFEST.engine_version[:12]}",
            "bars        : 34",
            "trades      : 0",
            "win_rate    : n/a",
            "profit_fact : n/a",
            "expectancy  : n/a",
            "max_dd      : n/a",
            "final_equity: 100.0000",
            "--- trades ---",
            "(no trades)",
        ]
    )

    assert render_text(_result(())) == expected


def test_text_report_lists_at_most_ten_trades() -> None:
    """有成交时逐行精确：报告只列前 10 笔，且每个指标都要用真实数值格式化。"""
    outcomes = (
        *(_trade(0.01 * (n + 1)) for n in range(10)),
        _trade(-0.05),
    )
    result = _result(outcomes)
    metrics = result.metrics

    lines = render_text(result).splitlines()

    assert len(lines) == REPORT_LINE_COUNT
    assert lines[0] == "=== BACKTEST REPORT ==="
    assert lines[2] == f"engine      : {MANIFEST.engine_version[:12]}"
    assert lines[4] == "trades      : 11"
    assert lines[5] == f"win_rate    : {metrics.win_rate:.6f}"
    assert metrics.profit_factor is not None
    assert lines[6] == f"profit_fact : {metrics.profit_factor:.6f}"
    assert lines[7] == f"expectancy  : {metrics.expectancy:.6f}"
    assert lines[8] == f"max_dd      : {metrics.max_drawdown:.6f}"
    assert lines[9] == f"final_equity: {metrics.final_equity:.4f}"
    assert lines[10] == "--- trades ---"
    assert lines[11] == (
        f"{outcomes[0].entry_time} -> {outcomes[0].exit_time} "
        f"{outcomes[0].direction} {outcomes[0].exit_reason} "
        f"net={outcomes[0].net_return:+.5f}"
    )
    assert "(no trades)" not in lines


def test_json_report_is_byte_exact() -> None:
    """JSON 报表逐字节相等（中文不转义、两格缩进、键按字典序）。"""
    result = _result((_trade(0.04, reason="目标"),))
    payload = {
        "bars": 34,
        "manifest": asdict(MANIFEST),
        "metrics": asdict(result.metrics),
        "trades": [asdict(result.outcomes[0])],
    }
    expected = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)

    assert render_json(result) == expected
    assert "目标" in render_json(result)
