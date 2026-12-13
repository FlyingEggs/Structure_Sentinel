"""事件日历：FRED release dates 映射 + OPEX 算法（零网络）。"""

from __future__ import annotations

from datetime import date, datetime, timezone

import pytest

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.calendar import (
    FredCalendar,
    opex_windows,
    third_friday,
)

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
EXPECTED_CROSS_YEAR = 2


class FakeFred:
    """按 release_id 返回预置日期；可指定某个 id 抛错。"""

    def __init__(self, dates: dict[int, tuple[str, ...]], *, boom: int | None = None):
        self._dates = dates
        self._boom = boom
        self.calls: list[int] = []

    def fetch_release_dates(self, release_id: int, **_: object) -> tuple[str, ...]:
        self.calls.append(release_id)
        if release_id == self._boom:
            raise DataSourceError(f"boom.{release_id}")
        return self._dates.get(release_id, ())


@pytest.mark.parametrize(
    ("year", "month", "expected"),
    [
        (2026, 12, date(2026, 12, 18)),
        (2026, 1, date(2026, 1, 16)),
        (2024, 3, date(2024, 3, 15)),
        (2027, 1, date(2027, 1, 15)),
        # 该月 1 号是周日：(4 - 6) % 7 = 5 → 第 3 个周五是 20 日（取模写成 %8 会算成 21 日）
        (2026, 3, date(2026, 3, 20)),
    ],
)
def test_third_friday(year: int, month: int, expected: date) -> None:
    """每月第 3 个周五（OPEX 结算日）。"""
    assert third_friday(year, month) == expected


def test_opex_windows_cover_range() -> None:
    """区间内的 OPEX 生成窗口，区间外不生成。"""
    windows = opex_windows(date(2026, 12, 1), date(2026, 12, 31))

    assert len(windows) == 1
    assert windows[0].name == "OPEX"
    assert windows[0].starts_at.startswith("2026-12-18T20:00:00")
    assert windows[0].ends_at.startswith("2026-12-18T21:00:00")


def test_opex_window_bounds_are_inclusive() -> None:
    """区间端点当天也算在内（半开区间会把 12-18 漏掉）。"""
    windows = opex_windows(date(2026, 12, 18), date(2026, 12, 18))

    assert len(windows) == 1


def test_opex_windows_cross_year() -> None:
    """跨年区间要同时覆盖两年（12 月与次年 1 月）。"""
    windows = opex_windows(date(2026, 12, 1), date(2027, 1, 31))

    assert len(windows) == EXPECTED_CROSS_YEAR


def test_opex_windows_cover_three_consecutive_months() -> None:
    """连续三个月都要各生成一次（月份推进不能跳格，也不能一律跳到 1 月）。"""
    windows = opex_windows(date(2026, 12, 1), date(2027, 2, 28))

    assert [window.starts_at[:10] for window in windows] == [
        "2026-12-18",
        "2027-01-15",
        "2027-02-19",
    ]
    assert all(window.starts_at.endswith("+00:00") for window in windows)


def test_release_dates_become_windows_with_default_times() -> None:
    """FRED 只给日期：CPI 用 13:30Z、FOMC 用 19:00Z 补齐，并生成窗口。"""
    calendar = FredCalendar(
        FakeFred({10: ("2026-12-15",), 101: ("2026-12-16",)}),
        lookahead_days=30,
    )

    windows = calendar.event_windows(NOW)

    by_name = {window.name: window for window in windows if window.name != "OPEX"}
    assert by_name["CPI"].starts_at == "2026-12-15T13:30:00+00:00"
    assert by_name["CPI"].ends_at == "2026-12-15T14:00:00+00:00"
    assert by_name["FOMC"].starts_at == "2026-12-16T19:00:00+00:00"
    assert by_name["FOMC"].ends_at == "2026-12-16T20:00:00+00:00"


def test_windows_outside_lookahead_are_dropped() -> None:
    """超出 [now-1d, now+lookahead] 的发布日必须丢弃（不制造远期噪音）。"""
    calendar = FredCalendar(FakeFred({10: ("2027-06-15",)}), lookahead_days=30)

    names = {window.name for window in calendar.event_windows(NOW)}

    assert "CPI" not in names


def test_backfill_window_is_one_day() -> None:
    """回补只覆盖 1 天：前天的事件必须丢弃，昨天的事件必须保留。"""
    calendar = FredCalendar(
        FakeFred({10: ("2026-12-08", "2026-12-09")}), lookahead_days=30
    )

    starts = [
        window.starts_at
        for window in calendar.event_windows(NOW)
        if window.name == "CPI"
    ]

    assert starts == ["2026-12-09T13:30:00+00:00"]


def test_lookahead_upper_bound_is_inclusive() -> None:
    """恰好落在 now+lookahead 当天的发布日必须保留，次日的必须丢弃。"""
    calendar = FredCalendar(
        FakeFred({10: ("2027-01-08", "2027-01-09")}), lookahead_days=30
    )

    starts = [
        window.starts_at
        for window in calendar.event_windows(NOW)
        if window.name == "CPI"
    ]

    assert starts == ["2027-01-08T13:30:00+00:00"]


def test_unparseable_date_raises() -> None:
    """日期不可解析必须报错，并指出事件名（不能只抛个裸错）。"""
    calendar = FredCalendar(FakeFred({10: ("not-a-date",)}))

    with pytest.raises(SnapshotValidationError) as error:
        calendar.event_windows(NOW)

    assert error.value.field == "calendar.CPI.date"
    assert "not-a-date" in error.value.detail


def test_event_exactly_at_lower_bound_is_kept() -> None:
    """恰好等于 now-1d 的事件必须保留（区间是闭区间）。"""
    now = datetime(2026, 12, 10, 13, 30, tzinfo=timezone.utc)
    calendar = FredCalendar(FakeFred({10: ("2026-12-09",)}), lookahead_days=30)

    starts = [
        window.starts_at
        for window in calendar.event_windows(now)
        if window.name == "CPI"
    ]

    assert starts == ["2026-12-09T13:30:00+00:00"]


def test_event_exactly_at_upper_bound_is_kept() -> None:
    """恰好等于 now+lookahead 的事件必须保留（区间是闭区间）。"""
    now = datetime(2027, 1, 8, 13, 30, tzinfo=timezone.utc)
    calendar = FredCalendar(FakeFred({10: ("2027-02-07",)}), lookahead_days=30)

    starts = [
        window.starts_at
        for window in calendar.event_windows(now)
        if window.name == "CPI"
    ]

    assert starts == ["2027-02-07T13:30:00+00:00"]


def test_windows_are_sorted_by_start() -> None:
    """输出按开始时间升序（引擎按顺序匹配黑名单）。"""
    calendar = FredCalendar(
        FakeFred({50: ("2026-12-16",), 10: ("2026-12-14",)}), lookahead_days=30
    )

    starts = [window.starts_at for window in calendar.event_windows(NOW)]

    assert starts == sorted(starts)
