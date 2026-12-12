"""时段判定：跨日窗口、节前夜盘关闭、无时区按 UTC。"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from structure_sentinel.services.session_rules import in_trading_hours

DAY_NIGHT = (("01:00", "07:00"), ("13:00", "15:00"))
CROSS_DAY = (("21:00", "01:00"),)
FULL_DAY = (("00:00", "24:00"),)


def _utc(hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 1, 6, hour, minute, tzinfo=timezone.utc)


@pytest.mark.parametrize(
    ("moment", "expected"),
    [
        (_utc(1, 0), True),
        (_utc(6, 59), True),
        (_utc(7, 0), False),
        (_utc(8, 0), False),
        (_utc(13, 0), True),
        (_utc(14, 59), True),
        (_utc(15, 0), False),
    ],
)
def test_day_and_night_windows(moment: datetime, expected: bool) -> None:
    """左闭右开：起点算可交易，终点不算。"""
    assert in_trading_hours(moment, DAY_NIGHT) is expected


@pytest.mark.parametrize(
    ("hour", "expected"),
    [(21, True), (23, True), (0, True), (1, False), (12, False)],
)
def test_cross_day_window(hour: int, expected: bool) -> None:
    """跨日窗口（21:00–01:00）两端都要认。"""
    assert in_trading_hours(_utc(hour), CROSS_DAY) is expected


@pytest.mark.parametrize(
    ("hour", "expected"),
    [(0, False), (6, True), (13, False), (14, False), (23, False)],
)
def test_holiday_eve_closes_night_session(hour: int, expected: bool) -> None:
    """节前夜盘（13:00–15:00 这段）一律关闭；日盘（01:00–07:00）不受影响。"""
    assert in_trading_hours(_utc(hour), DAY_NIGHT, is_holiday_eve=True) is expected


def test_holiday_eve_keeps_day_session() -> None:
    """节前只关夜盘，白天照常（01:00 UTC = 09:00 CST）。"""
    assert in_trading_hours(_utc(2), DAY_NIGHT, is_holiday_eve=True) is True


def test_full_day_window_covers_everything() -> None:
    """24 小时窗口（加密）任意时刻都可交易。"""
    assert in_trading_hours(_utc(3, 30), FULL_DAY) is True
    assert in_trading_hours(_utc(23, 59), FULL_DAY) is True


def test_naive_datetime_is_treated_as_utc() -> None:
    """无时区按 UTC 处理（与项目其它地方的约定一致）。"""
    naive = datetime(2026, 1, 6, 2, 0)  # noqa: DTZ001  # reason: 故意构造 naive 时间验证兜底

    assert in_trading_hours(naive, DAY_NIGHT) is True


def test_other_timezone_is_converted() -> None:
    """带时区的时间先转 UTC 再判定：10:00 +08:00 = 02:00 UTC，属日盘。"""
    beijing = datetime(2026, 1, 6, 10, 0, tzinfo=timezone(timedelta(hours=8)))

    assert in_trading_hours(beijing, DAY_NIGHT) is True


def test_empty_hours_means_closed() -> None:
    """没有任何时段配置 → 不可交易（不默认放行）。"""
    assert in_trading_hours(_utc(12), ()) is False
