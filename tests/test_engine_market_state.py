"""第 0.5 层（市场状态）：ADX/ATR 手算对照、结构判定、样本不足报错。

手算样本（period=2，5 根）：
    B0 h=10 l=8  c=9
    B1 h=11 l=9  c=10
    B2 h=11 l=8  c=9
    B3 h=12 l=9  c=11
    B4 h=12 l=10.5 c=11

    TR  = [2, 3, 3, 1.5]；+DM = [1, 0, 1, 0]；-DM = [0, 1, 0, 0.5]
    初值(p=2)：TR=2+3=5，+DM=1，-DM=1 → DX₀ = 100*|20-20|/40 = 0
    下一步：TR=5-2.5+3=5.5，+DM=1-0.5+1=1.5，-DM=1-0.5+0=0.5
            → DI+=27.27…，DI-=9.09… → DX₁ = 100*18.18/36.36 = 50
    ADX = mean(DX₀, DX₁) = (0+50)/2 = **25.0**
    ATR% = mean(最后 2 个 TR = 3 与 1.5) / close = 2.25 / 11 * 100 = **20.4545…%**
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import replace

import pytest

from structure_sentinel.engine.layers.market_state import (
    ADX_PERIOD,
    _atr_pct,
    _components,
    _dx,
    _high,
    _low,
    _volatility_percentile,
    classify_regime,
    classify_structure,
    compute_adx,
    compute_atr_pct,
    evaluate_market_state,
)
from structure_sentinel.models.contracts import PriceBar
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.thresholds import DEFAULT_THRESHOLDS

HAND_PERIOD = 2
HAND_ADX = 25.0
HAND_ATR_PCT = 225.0 / 11.0
PERCENT_MAX = 100.0
TREND_LENGTH = 2 * ADX_PERIOD
HAND_BARS: tuple[PriceBar, ...] = (
    PriceBar(close=9.0, volume=1.0, high=10.0, low=8.0),
    PriceBar(close=10.0, volume=1.0, high=11.0, low=9.0),
    PriceBar(close=9.0, volume=1.0, high=11.0, low=8.0),
    PriceBar(close=11.0, volume=1.0, high=12.0, low=9.0),
    PriceBar(close=11.0, volume=1.0, high=12.0, low=10.5),
)
# 第二组手算样本（period=2，6 根）——专门用来钉死"滑动窗口从第 period 根开始"
# TR  = [1.5, 2.5, 1.0, 2.3, 2.0]；+DM = [1, 0, 0, 1.5, 1.5]；-DM = [0, 2, 0, 0, 0]
# 初值(p=2)：TR=1.5+2.5=4.0，+DM=1，-DM=2 → DX₀ = 100*|25-50|/75 = 100/3
# 下一步(index=2)：TR=4-2+1=3.0，+DM=1-0.5=0.5，-DM=2-1=1.0 → DX₁ = 100/3
# ADX = mean(DX₀, DX₁) = **100/3**（若循环起止写错会得到 26.67 或 16.67）
SECOND_HAND_BARS: tuple[PriceBar, ...] = (
    PriceBar(close=9.5, volume=1.0, high=10.0, low=9.0),
    PriceBar(close=10.5, volume=1.0, high=11.0, low=10.0),
    PriceBar(close=8.5, volume=1.0, high=10.0, low=8.0),
    PriceBar(close=8.2, volume=1.0, high=9.0, low=8.0),
    PriceBar(close=10.0, volume=1.0, high=10.5, low=9.0),
    PriceBar(close=11.5, volume=1.0, high=12.0, low=11.0),
)
SECOND_HAND_ADX = 100.0 / 3.0


def _bars(highs: Sequence[float], lows: Sequence[float]) -> tuple[PriceBar, ...]:
    return tuple(
        PriceBar(close=(high + low) / 2.0, volume=1.0, high=high, low=low)
        for high, low in zip(highs, lows, strict=True)
    )


def _flat_bars(count: int) -> tuple[PriceBar, ...]:
    return tuple(
        PriceBar(close=100.0, volume=1.0, high=100.5, low=99.5) for _ in range(count)
    )


def _rising_bars(count: int) -> tuple[PriceBar, ...]:
    """单调上行序列：每根高低点同时抬升（结构 = UP）。"""
    return tuple(
        PriceBar(
            close=100.0 + index,
            volume=1.0,
            high=100.5 + index,
            low=99.5 + index,
        )
        for index in range(count)
    )


def test_adx_matches_hand_calculation() -> None:
    """ADX 必须等于手算值（±1e-6，防止"看起来像趋势"的近似被放过）。"""
    assert compute_adx(HAND_BARS, HAND_PERIOD) == pytest.approx(HAND_ADX, abs=1e-6)


def test_adx_second_hand_sample_is_exact() -> None:
    """第二组手算样本：Wilder 平滑必须从第 ``period`` 根起算（100/3，不是 26.67/16.67）。"""
    assert compute_adx(SECOND_HAND_BARS, HAND_PERIOD) == pytest.approx(
        SECOND_HAND_ADX, abs=1e-6
    )


def test_atr_pct_matches_hand_calculation() -> None:
    """ATR% = 最近 period 个 TR 的均值 / 最新收盘价。"""
    assert compute_atr_pct(HAND_BARS, HAND_PERIOD) == pytest.approx(
        HAND_ATR_PCT, abs=1e-6
    )


@pytest.mark.parametrize(
    ("length", "expected_min"),
    [(2 * ADX_PERIOD - 1, 2 * ADX_PERIOD), (ADX_PERIOD, 2 * ADX_PERIOD)],
)
def test_adx_requires_two_periods(length: int, expected_min: int) -> None:
    """样本不足必须报错（结构化字段路径 + 精确文案），禁止返回 0。"""
    with pytest.raises(SnapshotValidationError) as error:
        compute_adx(_flat_bars(length))

    assert error.value.field == "bars"
    assert error.value.detail == (
        f"样本不足以计算 ADX：需要 ≥{expected_min} 根，实际 {length} 根"
    )


def test_atr_requires_period_plus_one() -> None:
    """ATR 至少需要 period+1 根（要有 TR 可算）。"""
    with pytest.raises(SnapshotValidationError) as error:
        compute_atr_pct(_flat_bars(ADX_PERIOD))

    assert error.value.field == "bars"
    assert error.value.detail == (
        f"样本不足以计算 ATR：需要 ≥{ADX_PERIOD + 1} 根，实际 {ADX_PERIOD} 根"
    )


def test_missing_high_low_is_rejected() -> None:
    """只有 close 的旧 K 线不能算 ADX，必须报错而不是猜。"""
    bars = (PriceBar(close=100.0, volume=1.0),) * (2 * ADX_PERIOD)

    with pytest.raises(SnapshotValidationError) as error:
        compute_adx(bars)

    assert error.value.field == "bars"
    assert error.value.detail == "缺 high/low，无法计算市场状态"


@pytest.mark.parametrize(
    ("high", "low"),
    [(None, 99.5), (100.5, None), (None, None)],
    ids=["no-high", "no-low", "neither"],
)
def test_any_missing_side_is_rejected(high: float | None, low: float | None) -> None:
    """任一侧缺失都要拦截（只缺 high 也要报错，不能被 `and` 放过）。"""
    bars = (PriceBar(close=100.0, volume=1.0, high=high, low=low),)

    with pytest.raises(SnapshotValidationError) as error:
        compute_adx(bars)

    assert error.value.field == "bars"
    assert error.value.detail == "缺 high/low，无法计算市场状态"


def test_empty_bars_is_rejected() -> None:
    """空序列直接报错（字段与文案逐字）。"""
    with pytest.raises(SnapshotValidationError) as error:
        compute_adx(())

    assert error.value.field == "bars"
    assert error.value.detail == "K 线为空，无法计算市场状态"


def test_non_positive_close_is_rejected() -> None:
    """收盘价为 0 时 ATR% 无意义，必须报错。"""
    bars = _flat_bars(ADX_PERIOD + 1)
    bars = (*bars[:-1], replace(bars[-1], close=0.0))

    with pytest.raises(SnapshotValidationError) as error:
        compute_atr_pct(bars)

    assert error.value.field == "bars"
    assert error.value.detail == "收盘价必须为正，否则 ATR% 无意义"


def test_small_positive_close_is_accepted() -> None:
    """收盘价只要为正就算得动：0.5 美元的标的不该被当成 0。"""
    assert _atr_pct([0.1, 0.2], 0.5, HAND_PERIOD) == pytest.approx(30.0)


@pytest.mark.parametrize(
    ("helper", "detail"),
    [
        (_high, "缺 high，无法计算市场状态"),
        (_low, "缺 low，无法计算市场状态"),
    ],
    ids=["high", "low"],
)
def test_high_low_helpers_reject_missing_values(
    helper: Callable[[PriceBar], float], detail: str
) -> None:
    """`_high`/`_low` 的兜底守卫也要逐字报错（`_require_high_low` 之外的第二道闸）。"""
    with pytest.raises(SnapshotValidationError) as error:
        helper(PriceBar(close=100.0, volume=1.0))

    assert error.value.field == "bars"
    assert error.value.detail == detail


# 结构判定用例：(highs, lows, expected)
# 后 7 组专门钉死"严格大于/严格小于"与"两侧条件必须同时成立"：
# 上沿持平、下沿持平、只有一半成立时，都不能被误判成 UP / DOWN。
STRUCTURE_CASES: list[tuple[tuple[float, ...], tuple[float, ...], str]] = [
    ((10, 11, 12, 13), (8, 9, 10, 11), "UP"),
    ((13, 12, 11, 10), (11, 10, 9, 8), "DOWN"),
    ((10, 12, 10, 12), (8, 8, 8, 8), "RANGE"),
    ((12, 10, 12, 10), (10, 8, 10, 8), "RANGE"),
    # 高点上沿持平 + 低点抬升 → 上沿必须"严格更高"，否则不算 HH+HL
    ((20, 21, 20, 21), (8, 9, 19, 10), "RANGE"),
    # 低点下沿持平 + 高点抬升 → 下沿必须"严格更高"
    ((10, 11, 12, 13), (8, 9, 8, 9), "RANGE"),
    # 只有 high 条件成立（`and` 写成 `or` 会误判 UP）
    ((10, 11, 12, 13), (8, 6, 6, 7), "RANGE"),
    # 高点上沿持平 + 低点下移 → 上沿必须"严格更低"
    ((11, 10, 11, 11), (9, 8, 7, 6), "RANGE"),
    # 低点下沿持平 + 高点下移 → 下沿必须"严格更低"
    ((12, 11, 10, 9), (9, 8, 9, 8), "RANGE"),
    # 只有 low 条件成立（`and` 写成 `or` 会误判 DOWN）
    ((12, 11, 10, 9), (8, 9, 8, 9), "RANGE"),
    # 6 根：中位索引必须是 len//2 = 3（写成 3 之外的除数会换切分点）
    ((10, 11, 10, 11, 12, 13), (8, 9, 8, 9, 10, 11), "UP"),
]


@pytest.mark.parametrize(("highs", "lows", "expected"), STRUCTURE_CASES)
def test_structure_classification(
    highs: Sequence[float], lows: Sequence[float], expected: str
) -> None:
    """HH+HL → UP；LH+LL → DOWN；其余一律 RANGE。"""
    assert classify_structure(_bars(highs, lows)) == expected


def test_structure_requires_four_bars() -> None:
    """结构判断至少 4 根（两侧各 2 根才能比较高低点）。"""
    with pytest.raises(SnapshotValidationError) as error:
        classify_structure(_flat_bars(3))

    assert error.value.field == "bars"
    assert error.value.detail == "样本不足以判断结构：需要 ≥4 根，实际 3 根"


@pytest.mark.parametrize(
    ("adx", "expected"),
    [(25.0, "TREND"), (24.9, "RANGE"), (60.0, "TREND")],
)
def test_regime_boundary_is_inclusive(adx: float, expected: str) -> None:
    """ADX 恰好等于阈值算趋势市（闭区间下界）。"""
    assert classify_regime(adx, DEFAULT_THRESHOLDS) == expected


def test_regime_threshold_is_configurable() -> None:
    """阈值来自 ``Thresholds``。"""
    stricter = replace(DEFAULT_THRESHOLDS, adx_trend_threshold=30.0)

    assert classify_regime(26.0, stricter) == "RANGE"


def test_evaluate_market_state_assembles_contract() -> None:
    """输出必须补齐 MarketState 四个字段（波动分位为 0-100）。"""
    bars = _rising_bars(TREND_LENGTH)

    state = evaluate_market_state(bars)

    assert state.trend_direction == "UP"
    assert state.atr_pct > 0.0
    assert 0.0 <= state.volatility_percentile <= PERCENT_MAX
    assert state.adx_14 > 0.0


def test_volatility_percentile_is_monotonic_in_atr() -> None:
    """波动放大后，分位不得下降（否则分位方向就反了）。"""
    calm = _flat_bars(2 * ADX_PERIOD)
    wild = (*calm[:-1], PriceBar(close=110.0, volume=1.0, high=120.0, low=100.0))

    calm_state = evaluate_market_state(calm)
    wild_state = evaluate_market_state(wild)

    assert wild_state.atr_pct > calm_state.atr_pct
    assert wild_state.volatility_percentile >= calm_state.volatility_percentile


# —— 以下三组用手算序列钉死分位口径（period 由 min(14, n-1) 决定）——


def test_percentile_short_series_uses_all_available_history() -> None:
    """10 根平坦序列：窗口只够 1 个历史点，当前值必然等于它 → 100。"""
    bars = _flat_bars(10)

    assert _volatility_percentile(bars, 1.0) == pytest.approx(PERCENT_MAX)


def test_percentile_n15_keeps_period_fourteen() -> None:
    """15 根：period=min(14,14)=14，历史只 1 点（含末两根放大的 TR）→ 100。"""
    bars = (
        *_flat_bars(13),
        PriceBar(close=100.0, volume=1.0, high=102.0, low=98.0),
        PriceBar(close=100.0, volume=1.0, high=104.0, low=96.0),
    )

    assert _volatility_percentile(bars, 24.0 / 14.0) == pytest.approx(PERCENT_MAX)


def test_percentile_n17_mid_range_is_exact() -> None:
    """17 根：历史 = [16/14, 20/14, 24/14]（period=14 的滑窗均值），当前 1.5 → 2/3。"""
    bars = (
        *_flat_bars(14),
        PriceBar(close=100.0, volume=1.0, high=101.5, low=98.5),
        PriceBar(close=100.0, volume=1.0, high=102.5, low=97.5),
        PriceBar(close=100.0, volume=1.0, high=102.5, low=97.5),
    )

    assert _volatility_percentile(bars, 1.5) == pytest.approx(200.0 / 3.0)


@pytest.mark.parametrize(
    ("tr_sum", "plus_sum", "minus_sum", "expected"),
    [
        (0.0, 0.0, 0.0, 0.0),
        (0.5, 0.5, 0.0, 100.0),
        (100.0, 0.9, 0.1, 80.0),
        (10.0, 0.0, 0.0, 0.0),
        (10.0, 5.0, 5.0, 0.0),
    ],
)
def test_dx_edge_cases(
    tr_sum: float, plus_sum: float, minus_sum: float, expected: float
) -> None:
    """DX 的退化输入：TR 为 0、TR 极小、DI 总和为 0/极小都必须返回 0，而不是 1 或崩溃。"""
    assert _dx(tr_sum, plus_sum, minus_sum) == pytest.approx(expected)


def _bar(high: float, low: float, close: float) -> PriceBar:
    return PriceBar(close=close, volume=1.0, high=high, low=low)


@pytest.mark.parametrize(
    "bars",
    [
        (
            _bar(11.0, 10.0, 10.0),
            _bar(20.0, 19.5, 19.8),
        ),
        (
            _bar(21.0, 20.0, 20.0),
            _bar(10.5, 10.0, 10.2),
        ),
    ],
    ids=["gap-up", "gap-down"],
)
def test_true_range_uses_the_largest_of_three_gaps(bars: Sequence[PriceBar]) -> None:
    """TR = max(高-低, |high-前收|, |low-前收|)：跳空时由**收盘价缺口**决定（10.0 而非 0.5）。"""
    true_ranges, _, _ = _components(bars)

    assert true_ranges == [pytest.approx(10.0)]


@pytest.mark.parametrize(
    ("previous", "current", "expected_plus", "expected_minus"),
    [
        # 方向相反但都是负数（高点 -1、低点位移 -5）→ 两个方向都必须归零
        ((20.0, 10.0, 15.0), (19.0, 15.0, 17.0), 0.0, 0.0),
        # up == down == 1 → 谁都"不占优"（必须严格大于对方）
        ((10.0, 9.0, 9.5), (11.0, 8.0, 9.0), 0.0, 0.0),
        # 明确上涨：+DM = 4，-DM = 0
        ((10.0, 9.0, 9.5), (14.0, 8.0, 12.0), 4.0, 0.0),
        # 明确下跌：+DM = 0，-DM = 2
        ((10.0, 9.0, 9.5), (10.0, 7.0, 8.0), 0.0, 2.0),
        # 微小上涨（0 < up < 1）→ 不能因为"小于 1"就被归零
        ((10.0, 9.0, 9.5), (10.5, 9.2, 10.0), 0.5, 0.0),
        # 微小下跌（0 < down < 1）→ 同理不能归零
        ((10.0, 9.0, 9.5), (9.8, 8.5, 9.0), 0.0, 0.5),
    ],
    ids=["both-negative", "tie", "strong-up", "strong-down", "small-up", "small-down"],
)
def test_directional_movement_needs_strict_dominance(
    previous: tuple[float, float, float],
    current: tuple[float, float, float],
    expected_plus: float,
    expected_minus: float,
) -> None:
    """+DM/-DM 必须"严格大于对方且为正"：持平、双负、微小位移都要给出确定结果。"""
    bars = (_bar(*previous), _bar(*current))

    _, plus_dm, minus_dm = _components(bars)

    assert plus_dm == [pytest.approx(expected_plus)]
    assert minus_dm == [pytest.approx(expected_minus)]
