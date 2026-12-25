"""卡 9-51：`services.sweep_events` —— 扫荡事件（swing / band）+ 前向收益与基线统计。"""

from __future__ import annotations

import pytest

from structure_sentinel.models.contracts import PriceBar
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services import sweep_events as se

LOOKBACK = 20
# 20 根「平的」K 线：high=101 / low=99 / close=100
FLAT = PriceBar(close=100.0, volume=1.0, high=101.0, low=99.0)


def _bar(
    close: float,
    *,
    high: float | None = None,
    low: float | None = None,
    volume: float = 1.0,
) -> PriceBar:
    return PriceBar(close=close, volume=volume, high=high, low=low)


def _series(*tail: PriceBar) -> tuple[PriceBar, ...]:
    """``LOOKBACK`` 根平盘 + 尾巴（事件在 index = LOOKBACK）。"""
    return (*(FLAT for _ in range(LOOKBACK)), *tail)


def test_swing_sweep_above_is_detected_when_pierced_and_reclaimed() -> None:
    """刺破前高、收盘收回前高下方 → 上方 swing 扫荡（level = 前高 101）。"""
    events = se.swing_sweeps(
        _series(_bar(100.5, high=105.0, low=99.0)), lookback=LOOKBACK
    )

    assert len(events) == 1
    event = events[0]
    assert (event.kind, event.side, event.index) == (
        se.KIND_SWING,
        se.SIDE_ABOVE,
        LOOKBACK,
    )
    assert event.level == pytest.approx(101.0)
    assert event.penetration_pct == pytest.approx((105.0 - 101.0) / 101.0 * 100.0)
    assert event.reclaimed is True


def test_swing_sweep_below_is_detected() -> None:
    """刺破前低、收盘收回前低上方 → 下方 swing 扫荡（level = 前低 99）。"""
    events = se.swing_sweeps(
        _series(_bar(99.5, high=101.0, low=95.0)), lookback=LOOKBACK
    )

    assert [(e.side, e.level, e.reclaimed) for e in events] == [
        (se.SIDE_BELOW, 99.0, True)
    ]


def test_breakout_without_reclaim_is_flagged_not_reclaimed() -> None:
    """刺破后**没有收回**（收在 106）不是「扫荡」：事件照记但 ``reclaimed=False``。"""
    events = se.swing_sweeps(
        _series(_bar(106.0, high=105.0, low=99.0)), lookback=LOOKBACK
    )

    assert events[0].reclaimed is False


def test_bars_without_high_low_are_skipped() -> None:
    """缺 high/low 的当根不参与（不猜）；窗口里也不能拿 ``None`` 去比大小。"""
    assert (
        se.swing_sweeps(_series(_bar(100.5, high=None, low=99.0)), lookback=LOOKBACK)
        == ()
    )
    assert se.swing_sweeps((_bar(100.0, high=None, low=None),) * 3, lookback=3) == ()


def test_invalid_lookback_and_horizon_are_rejected() -> None:
    with pytest.raises(SnapshotValidationError) as lookback_error:
        se.swing_sweeps(_series(), lookback=0)
    assert lookback_error.value.field == "sweep_events.lookback"
    with pytest.raises(SnapshotValidationError) as horizon_error:
        se.forward_return(_series(), 0, horizon=0)
    assert horizon_error.value.field == "sweep_events.horizon"


def test_forward_return_is_none_when_not_enough_bars() -> None:
    """越界 / 非法基价 → ``None``（不拿截断样本凑统计）。"""
    bars = (_bar(10.0, high=11.0, low=9.0), _bar(11.0, high=12.0, low=10.0))
    assert se.forward_return(bars, 0, horizon=1) == pytest.approx(0.1)
    assert se.forward_return(bars, 1, horizon=1) is None
    assert se.forward_return(bars, -1, horizon=1) is None
    zero = (_bar(0.0, high=1.0, low=0.0), _bar(1.0, high=1.0, low=0.0))
    assert se.forward_return(zero, 0, horizon=1) is None


def test_summarize_compares_events_against_the_all_bars_baseline() -> None:
    """手算样例：closes 10→11→12→10→9，horizon=1 ⇒ 基线 50% 涨 / 50% 跌。"""
    bars = tuple(
        _bar(close, high=close + 1.0, low=close - 1.0)
        for close in (10.0, 11.0, 12.0, 10.0, 9.0)
    )
    events = (
        se.SweepEvent(se.KIND_SWING, se.SIDE_ABOVE, 2, 12.0, 0.5, True),
        se.SweepEvent(se.KIND_BAND, se.SIDE_BELOW, 0, 10.0, 0.5, True),
    )

    rows = {(row.kind, row.side): row for row in se.summarize(bars, events, horizon=1)}

    above = rows[(se.KIND_SWING, se.SIDE_ABOVE)]
    assert (above.events, above.reversals) == (1, 1)
    assert above.reversal_rate == pytest.approx(1.0)
    assert above.baseline_rate == pytest.approx(0.5)
    assert above.edge_pp == pytest.approx(50.0)
    below = rows[(se.KIND_BAND, se.SIDE_BELOW)]
    assert below.reversal_rate == pytest.approx(1.0)
    assert below.edge_pp == pytest.approx(50.0)
    empty = rows[(se.KIND_BAND, se.SIDE_ABOVE)]
    assert (empty.events, empty.reversal_rate, empty.edge_pp) == (0, None, None)


def test_summarize_excludes_unreclaimed_events_by_default() -> None:
    """``reclaimed_only=True``（默认）只统计收回内侧的扫荡；放宽开关必须可关。"""
    bars = tuple(
        _bar(close, high=close + 1.0, low=close - 1.0)
        for close in (10.0, 11.0, 12.0, 10.0)
    )
    events = (se.SweepEvent(se.KIND_SWING, se.SIDE_ABOVE, 1, 11.0, 0.5, False),)

    strict = se.summarize(bars, events, horizon=1)
    loose = se.summarize(bars, events, horizon=1, reclaimed_only=False)

    assert {row.events for row in strict} == {0}
    assert next(row.events for row in loose if row.kind == se.KIND_SWING) == 1


def test_band_sweep_uses_prior_window_only() -> None:
    """带由**截至 i−1 根**的窗口算（不偷看当根）：刺破最近一档下沿并收回 → 下方带扫荡。"""
    window = tuple(_bar(110.0, high=110.0, low=100.0) for _ in range(24))
    event_bar = _bar(107.0, high=111.0, low=105.0)
    events = se.band_sweeps((*window, event_bar), lookback_bars=24, bins=4)

    assert [(e.kind, e.side, e.index) for e in events] == [
        (se.KIND_BAND, se.SIDE_BELOW, 24)
    ]
    assert events[0].level == pytest.approx(106.25)
    assert events[0].reclaimed is True


def test_band_sweep_above_when_price_is_below_the_band() -> None:
    """窗口量集中在 116.25 一带、现价 111 → 该带在上方；刺破并收回 → 上方带扫荡。"""
    heavy = tuple(_bar(120.0, high=120.0, low=110.0) for _ in range(23))
    last_window = _bar(111.0, high=112.0, low=110.0, volume=0.0)
    event_bar = _bar(116.0, high=117.0, low=110.0)
    events = se.band_sweeps((*heavy, last_window, event_bar), lookback_bars=24, bins=4)

    assert [(e.side, e.reclaimed) for e in events] == [(se.SIDE_ABOVE, True)]
    assert events[0].level == pytest.approx(116.25)


def test_bar_inside_prior_range_is_not_a_sweep() -> None:
    """既没创高也没创低 → 不是扫荡（走 ``elif`` 的假分支，循环继续）。"""
    assert (
        se.swing_sweeps(_series(_bar(100.0, high=100.5, low=99.5)), lookback=LOOKBACK)
        == ()
    )


def test_window_with_all_bars_missing_high_low_is_skipped() -> None:
    """窗口里一根合格的都没有 → 当根不判（``_prior_range`` 返回 None，不猜）。"""
    bars = (_bar(100.0, high=None, low=None), _bar(200.0, high=201.0, low=199.0))

    assert se.swing_sweeps(bars, lookback=1) == ()


def test_band_sweep_skips_bar_without_high_low() -> None:
    """带扫荡也跳过缺 high/low 的当根（不拿 ``None`` 去比大小）。"""
    window = tuple(_bar(110.0, high=110.0, low=100.0) for _ in range(24))

    events = se.band_sweeps(
        (*window, _bar(105.0, high=None, low=None)), lookback_bars=24, bins=4
    )

    assert events == ()


def test_summarize_without_forward_window_reports_none() -> None:
    """样本太短（没有一根能算出 horizon 前向收益）→ 基线/反转率/edge 都是 None（不编数字）。"""
    bars = (_bar(10.0, high=11.0, low=9.0), _bar(11.0, high=12.0, low=10.0))

    rows = se.summarize(bars, (), horizon=5)

    assert {(row.baseline_rate, row.reversal_rate, row.edge_pp) for row in rows} == {
        (None, None, None)
    }


def test_all_sweeps_merges_both_kinds() -> None:
    """``all_sweeps`` = swing + band（先 swing 后 band）。"""
    events = se.all_sweeps(
        _series(_bar(100.5, high=105.0, low=99.0)), lookback=LOOKBACK, lookback_bars=24
    )

    assert [event.kind for event in events] == [se.KIND_SWING]
