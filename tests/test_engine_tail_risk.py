"""第 10 层：黑天鹅窗口——命中黑名单事件时打折仓位。"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from structure_sentinel.engine.layers.tail_risk import evaluate_tail_risk
from structure_sentinel.models.contracts import EventWindow
from structure_sentinel.services.adapters.btc import BTC_PARAMS
from structure_sentinel.services.thresholds import DEFAULT_THRESHOLDS

NOW = datetime(2025, 12, 10, 20, 30, tzinfo=timezone.utc)
WINDOW = EventWindow(
    name="FOMC",
    starts_at=(NOW - timedelta(minutes=10)).isoformat(),
    ends_at=(NOW + timedelta(minutes=10)).isoformat(),
)


def test_blackout_inside_window() -> None:
    """命中黑名单事件且落在窗口内：打折并标记黑天鹅。"""
    result = evaluate_tail_risk((WINDOW,), BTC_PARAMS, DEFAULT_THRESHOLDS, now=NOW)

    assert result.blackout is True
    assert result.position_multiplier == pytest.approx(0.5)


@pytest.mark.parametrize("offset_minutes", [0, 10, -10])
def test_window_bounds_are_inclusive(offset_minutes: int) -> None:
    """窗口起止时刻都算在黑天鹅内（闭区间）。"""
    moment = NOW + timedelta(minutes=offset_minutes)

    result = evaluate_tail_risk((WINDOW,), BTC_PARAMS, DEFAULT_THRESHOLDS, now=moment)

    assert result.blackout is True


def test_outside_window_is_clear() -> None:
    """窗口之外正常放行。"""
    result = evaluate_tail_risk(
        (WINDOW,), BTC_PARAMS, DEFAULT_THRESHOLDS, now=NOW + timedelta(hours=1)
    )

    assert result.blackout is False
    assert result.position_multiplier == pytest.approx(1.0)


def test_unlisted_event_is_ignored() -> None:
    """不在品种黑名单里的事件不打折。"""
    window = EventWindow(
        name="USDA",
        starts_at=WINDOW.starts_at,
        ends_at=WINDOW.ends_at,
    )

    result = evaluate_tail_risk((window,), BTC_PARAMS, DEFAULT_THRESHOLDS, now=NOW)

    assert result.blackout is False


def test_no_events_is_clear() -> None:
    """没有事件日历就按无黑天鹅处理。"""
    result = evaluate_tail_risk((), BTC_PARAMS, DEFAULT_THRESHOLDS, now=NOW)

    assert result.blackout is False
    assert result.position_multiplier == pytest.approx(1.0)


def test_unparsable_window_is_skipped() -> None:
    """时间无法解析的窗口跳过（宁可不打折，也不误伤全部交易）。"""
    broken = EventWindow(name="FOMC", starts_at="bad", ends_at="bad")

    result = evaluate_tail_risk((broken,), BTC_PARAMS, DEFAULT_THRESHOLDS, now=NOW)

    assert result.blackout is False


@pytest.mark.parametrize(
    ("starts_at", "ends_at"), [("bad", WINDOW.ends_at), (WINDOW.starts_at, "bad")]
)
def test_partially_unparsable_window_is_skipped(starts_at: str, ends_at: str) -> None:
    """窗口只有一端可解析时也不能当成命中（否则会误伤全部交易）。"""
    broken = EventWindow(name="FOMC", starts_at=starts_at, ends_at=ends_at)

    result = evaluate_tail_risk((broken,), BTC_PARAMS, DEFAULT_THRESHOLDS, now=NOW)

    assert result.blackout is False


def test_non_listed_event_does_not_stop_scanning() -> None:
    """前面的非黑名单事件不能打断扫描，后面的命中事件仍要生效。"""
    usda = EventWindow(name="USDA", starts_at=WINDOW.starts_at, ends_at=WINDOW.ends_at)

    result = evaluate_tail_risk((usda, WINDOW), BTC_PARAMS, DEFAULT_THRESHOLDS, now=NOW)

    assert result.blackout is True


def test_multiplier_comes_from_thresholds() -> None:
    """折扣系数是引擎口径，可被阈值覆盖。"""
    thresholds = replace(DEFAULT_THRESHOLDS, blackout_position_multiplier=0.25)

    result = evaluate_tail_risk((WINDOW,), BTC_PARAMS, thresholds, now=NOW)

    assert result.position_multiplier == pytest.approx(0.25)
