"""TCA（卡 9-7）：实际滑点汇总 + 与 CostModel 单边假设的三态对照。"""

from __future__ import annotations

from dataclasses import replace

import pytest

from structure_sentinel.execution.tca import (
    EXCEEDS_COST_MODEL,
    INSUFFICIENT,
    WITHIN_COST_MODEL,
    SlippageSummary,
    assumed_one_side_bps,
    compare_to_cost_model,
    summarize_slippage,
)
from structure_sentinel.models.contracts import CostModel, TradeRecord

BASE = TradeRecord(
    recorded_at="2025-12-10T20:30:00+00:00",
    symbol="BTCUSDT",
    decision="TRADE",
    direction="SHORT",
    position_size_pct=0.02,
    gate_reason="APPROVED",
    fill_price=100.0,
)
MODEL = CostModel(spread_bps=2.0, slippage_bps=4.0, declared=True)


def _records(*values: float | None) -> tuple[TradeRecord, ...]:
    return tuple(replace(BASE, slippage_bps=value) for value in values)


def test_empty_records_have_no_summary() -> None:
    """没有任何记录 → None（不用 0 冒充「零滑点」）。"""
    assert summarize_slippage(()) is None


def test_records_without_slippage_are_ignored() -> None:
    """没有 slippage_bps 的记录（老日志 / 未模拟）不计入样本。"""
    assert summarize_slippage(_records(None, None)) is None


def test_summary_statistics() -> None:
    """mean / median / worst 只按带 slippage 的记录算。"""
    summary = summarize_slippage(_records(1.0, None, 3.0, 5.0))

    assert summary == SlippageSummary(
        count=3, mean_bps=3.0, median_bps=3.0, worst_bps=5.0
    )


def test_assumed_one_side_is_half_of_round_trip() -> None:
    """单边假设 = (spread + slippage) / 2（与回测 fill_price 同口径）。"""
    assert assumed_one_side_bps(MODEL) == pytest.approx(3.0)


def test_missing_summary_is_insufficient() -> None:
    """没样本 → INSUFFICIENT。"""
    assert compare_to_cost_model(None, MODEL) == INSUFFICIENT


def test_mean_equal_to_assumption_is_within() -> None:
    """均值 == 假设（边界）→ WITHIN_COST_MODEL（不含等号会把它误判成超支）。"""
    summary = summarize_slippage(_records(3.0))

    assert compare_to_cost_model(summary, MODEL) == WITHIN_COST_MODEL


def test_mean_below_assumption_is_within() -> None:
    """均值 < 假设 → WITHIN_COST_MODEL。"""
    summary = summarize_slippage(_records(1.0, 2.0))

    assert compare_to_cost_model(summary, MODEL) == WITHIN_COST_MODEL


def test_mean_above_assumption_is_exceeds() -> None:
    """均值 > 假设 → EXCEEDS_COST_MODEL。"""
    summary = summarize_slippage(_records(3.5))

    assert compare_to_cost_model(summary, MODEL) == EXCEEDS_COST_MODEL
