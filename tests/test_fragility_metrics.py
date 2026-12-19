"""卡 7-4：L3.6 分位计算——BBW、分位排名与边界（纯 stdlib，不触网）。"""

from __future__ import annotations

import math
from collections.abc import Sequence

import pytest

from structure_sentinel.models.contracts import PriceBar
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.fragility_metrics import (
    MIN_SAMPLES,
    bollinger_bandwidth,
    compression_percentile,
    deviation_percentile,
    percentile_rank,
)

BASE = 48_000.0


def _bars(closes: Sequence[float]) -> tuple[PriceBar, ...]:
    return tuple(PriceBar(close=close, volume=1.0) for close in closes)


def _wave_bars(amplitudes: Sequence[float]) -> tuple[PriceBar, ...]:
    """交替 ±amplitude 的价格序列（amplitude 控制波动，便于构造"收敛/扩张"）。"""
    return _bars(
        tuple(
            BASE + amplitude * (1.0 if index % 2 == 0 else -1.0)
            for index, amplitude in enumerate(amplitudes)
        )
    )


def test_bbw_matches_hand_calculation() -> None:
    """(1,2,3)：mean=2、σ=√(2/3) → BBW = 2·k·σ / mean = 4·σ/2 = 1.632993…"""
    widths = bollinger_bandwidth(_bars((1.0, 2.0, 3.0)), period=3)

    assert widths == pytest.approx((4.0 * math.sqrt(2.0 / 3.0) / 2.0,))


def test_bbw_returns_one_width_per_window() -> None:
    """5 个点、窗口 3 → 3 个窗口，逐个等于手算值（窗口必须滑动，不能只看最后一段）。"""
    widths = bollinger_bandwidth(_bars((1.0, 2.0, 3.0, 4.0, 5.0)), period=3)
    sigma = math.sqrt(2.0 / 3.0)

    assert widths == pytest.approx(
        (4.0 * sigma / 2.0, 4.0 * sigma / 3.0, 4.0 * sigma / 4.0)
    )


def test_bbw_returns_empty_when_window_too_long() -> None:
    """点数不足一个窗口 → 空元组（不硬算半个窗口）。"""
    assert bollinger_bandwidth(_bars((1.0, 2.0)), period=3) == ()


def test_bbw_rejects_non_positive_period() -> None:
    """period=0 必须返回空元组（不能让空窗口去算 fmean()）。"""
    assert bollinger_bandwidth(_bars((1.0, 2.0)), period=0) == ()


def test_single_bar_window_is_zero_width() -> None:
    """窗口 1：σ 恒为 0 → 宽度 0（period=1 合法，不能被"样本不足"吞掉）。"""
    assert bollinger_bandwidth(_bars((5.0, 6.0)), period=1) == pytest.approx((0.0, 0.0))


def test_non_positive_close_is_rejected() -> None:
    """收盘价非正时 BBW 无意义：结构化报错，不许静默当 0。"""
    with pytest.raises(SnapshotValidationError) as error:
        bollinger_bandwidth(_bars((0.0, 1.0, 2.0)), period=2)

    assert error.value.field == "fragility.bars"
    assert error.value.detail == "收盘价必须为正，否则 BBW 无意义"


def test_percentile_rank_needs_min_samples() -> None:
    """样本 < MIN_SAMPLES → None（禁止用 0/50 冒充"正常"）。"""
    too_short = tuple(float(index) for index in range(1, MIN_SAMPLES))

    assert percentile_rank(too_short) is None


def test_percentile_rank_counts_strictly_less() -> None:
    """递增序列最新值 → 100；递减序列 → 0（分母是 n−1，不是 n）。"""
    ascending = tuple(float(index) for index in range(1, MIN_SAMPLES + 1))

    assert percentile_rank(ascending) == pytest.approx(100.0)
    assert percentile_rank(tuple(reversed(ascending))) == pytest.approx(0.0)


def test_percentile_rank_flat_series_is_zero() -> None:
    """全平序列 → 0：对 compression 来说"最压缩"必须是低分位（用 <= 会算成 100，方向反了）。"""
    assert percentile_rank(tuple([7.0] * MIN_SAMPLES)) == pytest.approx(0.0)


def test_percentile_rank_ignores_equal_values() -> None:
    """与最新值**相等**的历史点不计入：3,1,4,1,5,9,2,6,5,3 → 前 9 个里 <3 的有 3 个。"""
    history = (3.0, 1.0, 4.0, 1.0, 5.0, 9.0, 2.0, 6.0, 5.0, 3.0)

    assert percentile_rank(history) == pytest.approx(100.0 * 3.0 / 9.0)


def test_compression_percentile_is_low_when_volatility_shrinks() -> None:
    """波动收敛（后 20 根振幅远小于前 20 根）→ 最新 BBW 严格最小 → 分位 0。"""
    assert compression_percentile(_wave_bars([5.0] * 20 + [0.5] * 20)) == pytest.approx(
        0.0
    )


def test_compression_percentile_is_high_when_volatility_expands() -> None:
    """波动扩张（后 20 根振幅远大于前 20 根）→ 分位 100。"""
    bars = _wave_bars([0.5] * 20 + [5.0] * 20)

    assert compression_percentile(bars) == pytest.approx(100.0)


def test_compression_percentile_needs_enough_windows() -> None:
    """25 根只够 6 个 BBW 窗口（< MIN_SAMPLES）→ None，不许用 0 冒充"压缩"。"""
    assert compression_percentile(_wave_bars([1.0] * 25)) is None


def test_compression_percentile_honours_custom_period() -> None:
    """自定义 period 必须真的传下去：25 根默认 20 期窗口不够（None），5 期够且=0。"""
    bars = _wave_bars([5.0] * 15 + [0.5] * 10)

    assert compression_percentile(bars) is None
    assert compression_percentile(bars, period=5) == pytest.approx(0.0)


# —— 卡 9-8：deviation_percentile（|close − 均值| / σ 的滚动分位） ——


def test_deviation_percentile_flat_series_is_zero() -> None:
    """全平序列：每个窗口 σ=0 → 偏离记 0.0（不是 NaN）→ 分位 0。"""
    assert deviation_percentile(_bars([100.0] * 40)) == pytest.approx(0.0)


def test_deviation_percentile_is_high_when_price_stretches() -> None:
    """前 10 个窗口全平（z=0），最后一根跳到 110（窗口 3）→ 最新 z 严格最大 → 分位 100。"""
    bars = _bars([100.0] * 12 + [110.0])

    assert deviation_percentile(bars, period=3) == pytest.approx(100.0)


def test_deviation_percentile_is_low_after_stretch_decays() -> None:
    """先有一次跳空、之后连续走平 → 最新窗口 z=0（最小）→ 分位 0。"""
    bars = _bars([100.0, 100.0, 110.0] + [100.0] * 10)

    assert deviation_percentile(bars, period=3) == pytest.approx(0.0)


def test_deviation_percentile_needs_enough_windows() -> None:
    """25 根只够 6 个窗口（< MIN_SAMPLES）→ None，不许用 0 冒充「不偏离」。"""
    assert deviation_percentile(_wave_bars([1.0] * 25)) is None


def test_deviation_percentile_honours_custom_period() -> None:
    """自定义 period 要真的传下去：25 根默认 20 期不够（None），5 期够。"""
    bars = _wave_bars([1.0] * 25)

    assert deviation_percentile(bars) is None
    assert deviation_percentile(bars, period=5) is not None


def test_deviation_percentile_rejects_non_positive_close() -> None:
    """收盘价非正时偏离无意义：结构化报错，不许静默当 0。"""
    with pytest.raises(SnapshotValidationError) as error:
        deviation_percentile(_bars((0.0, 1.0, 2.0)), period=2)

    assert error.value.field == "fragility.bars"
    assert error.value.detail == "收盘价必须为正，否则偏离度无意义"


def test_deviation_percentile_hand_checked_mixed_series() -> None:
    """手算基准（period=3，12 根）：窗口边界 / σ 乘除 / 加减号任一处写错都会改掉这个分位。

    12 根 → 10 个窗口（正好 = MIN_SAMPLES）；正确实现 = 88.888…%（8/9）。
    """
    bars = _bars([17.0, 3.0, 40.0, 1.0, 2.0, 2.0, 17.0, 1.0, 5.0, 1.0, 2.0, 40.0])

    assert deviation_percentile(bars, period=3) == pytest.approx(
        88.8888888889, abs=1e-6
    )


def test_deviation_percentile_accepts_sub_dollar_prices() -> None:
    """正数但 < 1 的价格合法（阈值必须是 `<= 0`，不能误伤亚 1 美元标的）。"""
    assert deviation_percentile(_bars([0.5] * 40)) == pytest.approx(0.0)


def test_deviation_percentile_rejects_zero_period() -> None:
    """period=0 必须直接 None（不能滑进 `range(-1, n)` 去算）。"""
    assert deviation_percentile(_bars([1.0] * 40), period=0) is None


def test_deviation_percentile_period_one_is_legal() -> None:
    """period=1 合法：每个窗口只有 1 根 → σ=0 → 偏离 0 → 分位 0（不能被 `<=1` 吞成 None）。"""
    assert deviation_percentile(_bars([1.0] * 10), period=1) == pytest.approx(0.0)
