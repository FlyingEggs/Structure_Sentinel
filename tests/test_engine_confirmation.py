"""L6 确认信号：量能放大 + 回踩不破，缺数据不许瞎确认。"""

from __future__ import annotations

from dataclasses import replace

import pytest

from structure_sentinel.engine.layers.confirmation import evaluate_confirmation
from structure_sentinel.models.contracts import PriceBar
from structure_sentinel.services.thresholds import DEFAULT_THRESHOLDS

PRICE = 100.0


def _bars(
    closes: tuple[float, ...], volumes: tuple[float, ...]
) -> tuple[PriceBar, ...]:
    return tuple(
        PriceBar(close=close, volume=volume)
        for close, volume in zip(closes, volumes, strict=True)
    )


def test_insufficient_bars_is_not_confirmed() -> None:
    """K 线不足时不允许确认（缺数据 ≠ 通过）。"""
    result = evaluate_confirmation(_bars((100.0,), (500.0,)), PRICE, DEFAULT_THRESHOLDS)

    assert result.confirmed is False
    assert result.signals == ("INSUFFICIENT_BARS",)


def test_volume_below_threshold_is_rejected() -> None:
    """量能不足 1.5 倍均量时不确认。"""
    bars = _bars((100.2, 100.1, 99.9), (100.0, 100.0, 120.0))

    result = evaluate_confirmation(bars, PRICE, DEFAULT_THRESHOLDS)

    assert result.confirmed is False
    assert result.signals == ("VOLUME_BELOW_THRESHOLD",)


def test_volume_exactly_at_threshold_is_accepted() -> None:
    """量能恰好等于 1.5 倍均量算确认（边界闭区间）。"""
    bars = _bars((100.2, 100.1, 99.9), (100.0, 100.0, 150.0))

    result = evaluate_confirmation(bars, PRICE, DEFAULT_THRESHOLDS)

    assert result.confirmed is True
    assert "VOLUME_EXPANSION" in result.signals


def test_broken_retest_is_rejected() -> None:
    """确认窗口内收盘跌破容差（0.3% → 99.7）视为回踩失败。"""
    bars = _bars((100.2, 100.1, 99.6), (100.0, 100.0, 300.0))

    result = evaluate_confirmation(bars, PRICE, DEFAULT_THRESHOLDS)

    assert result.confirmed is False
    assert result.signals == ("RETEST_BROKEN",)


@pytest.mark.parametrize("close", [99.7, 100.0])
def test_retest_at_or_above_floor_is_accepted(close: float) -> None:
    """回踩到位或站稳都算通过。"""
    bars = _bars((100.2, 100.1, close), (100.0, 100.0, 300.0))

    result = evaluate_confirmation(bars, PRICE, DEFAULT_THRESHOLDS)

    assert result.confirmed is True
    assert result.signals == ("VOLUME_EXPANSION", "RETEST_HELD")


def test_window_only_bars_use_their_own_average() -> None:
    """K 线数量恰好等于确认窗口时，用窗口自身均量比较（不返回 INSUFFICIENT_BARS）。"""
    bars = _bars((100.1, 99.9), (100.0, 300.0))

    result = evaluate_confirmation(bars, PRICE, DEFAULT_THRESHOLDS)

    assert result.confirmed is True


def test_average_uses_baseline_bars_only() -> None:
    """均量只算基线（窗口之外的）K 线，不受放量窗口自身影响。"""
    bars = _bars((100.2, 100.1, 100.0, 99.9), (100.0, 100.0, 400.0, 160.0))

    result = evaluate_confirmation(bars, PRICE, DEFAULT_THRESHOLDS)

    assert result.confirmed is True


def test_wider_confirmation_window_uses_last_bar() -> None:
    """确认窗口为 3 根时，量能比较用的是最后一根而不是倒数第二根。"""
    thresholds = replace(DEFAULT_THRESHOLDS, bars_confirmation=3)
    bars = _bars((100.2, 100.1, 100.0, 99.9), (100.0, 500.0, 500.0, 100.0))

    result = evaluate_confirmation(bars, PRICE, thresholds)

    assert result.confirmed is False
    assert result.signals == ("VOLUME_BELOW_THRESHOLD",)
