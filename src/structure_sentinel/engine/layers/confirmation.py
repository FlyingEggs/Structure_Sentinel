"""第 6 层：确认信号——量能放大 + 回踩不破。

缺数据不等于通过：K 线不足、量能不够、回踩破位都会如实返回 ``confirmed=False``，
由流水线转成「等待人工确认」，绝不放行。
"""

from __future__ import annotations

from collections.abc import Sequence

from structure_sentinel.models.contracts import ConfirmationResult, PriceBar
from structure_sentinel.services.thresholds import DEFAULT_THRESHOLDS, Thresholds

INSUFFICIENT_BARS = "INSUFFICIENT_BARS"
VOLUME_BELOW_THRESHOLD = "VOLUME_BELOW_THRESHOLD"
RETEST_BROKEN = "RETEST_BROKEN"
VOLUME_EXPANSION = "VOLUME_EXPANSION"
RETEST_HELD = "RETEST_HELD"

PERCENT = 100.0


def evaluate_confirmation(
    bars: Sequence[PriceBar], price: float, thresholds: Thresholds = DEFAULT_THRESHOLDS
) -> ConfirmationResult:
    """先看量能、再看回踩；任一不满足即不确认。"""
    needed = thresholds.bars_confirmation
    if len(bars) < needed:
        return ConfirmationResult(confirmed=False, signals=(INSUFFICIENT_BARS,))

    window = bars[-needed:]
    baseline = bars[:-needed]
    if baseline:
        average_volume = sum(bar.volume for bar in baseline) / len(baseline)
    else:
        average_volume = sum(bar.volume for bar in window) / len(window)

    if window[-1].volume < average_volume * thresholds.volume_multiplier:
        return ConfirmationResult(confirmed=False, signals=(VOLUME_BELOW_THRESHOLD,))

    floor = price * (1.0 - thresholds.retest_tolerance_pct / PERCENT)
    if any(bar.close < floor for bar in window):
        return ConfirmationResult(confirmed=False, signals=(RETEST_BROKEN,))

    return ConfirmationResult(confirmed=True, signals=(VOLUME_EXPANSION, RETEST_HELD))
