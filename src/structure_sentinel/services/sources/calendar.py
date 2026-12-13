"""事件日历：CPI / NFP / FOMC 走 FRED 发布日程（自动），期权到期用算法生成。

口径说明（写死，避免下一个人以为可以随便改）：

- FRED 只给**日期**、不给**时刻**，所以窗口时刻用下面 ``DEFAULT_TIMES_UTC`` 的三行常量补齐；
  这三个时刻是发布惯例（CPI/NFP 08:30 ET，FOMC 14:00 ET），不是"观测值"；
- 事件名与 ``InstrumentParams.blackout_events`` 保持一致（L10 按名字匹配）；
- 时间一律 UTC、ISO8601；解析失败**报错**，不静默跳过；
- 期权到期（OPEX）：每月第 3 个周五，UTC 20:00 结算 → 纯算法，不需要数据源。
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from typing import Protocol

from structure_sentinel.models.contracts import EventWindow
from structure_sentinel.models.errors import SnapshotValidationError

WHERE = "calendar"
# release_id 已用 /fred/release 核对：10=CPI、50=Employment Situation(NFP)、101=FOMC Press Release
RELEASE_IDS: dict[str, int] = {"CPI": 10, "NFP": 50, "FOMC": 101}
# FRED 不给时刻，这里按发布惯例补齐（UTC）
DEFAULT_TIMES_UTC: dict[str, time] = {
    "CPI": time(13, 30),
    "NFP": time(13, 30),
    "FOMC": time(19, 0),
}
WINDOW_MINUTES: dict[str, int] = {"CPI": 30, "NFP": 30, "FOMC": 60}
DEFAULT_LOOKAHEAD_DAYS = 30
BACKFILL_DAYS = 1
OPEX_HOUR_UTC = 20
OPEX_NAME = "OPEX"
THIRD = 3
FRIDAY = 4
DECEMBER = 12


class ReleaseDatesSource(Protocol):
    """日历只需要「某 release 的已排期日期」，不依赖 FRED 客户端的具体实现。"""

    def fetch_release_dates(self, release_id: int) -> tuple[str, ...]:
        """返回该 release 的已排期日期（ISO 字符串）。"""
        ...


class FredCalendar:
    """把 FRED 发布日程 + OPEX 算法组装成 ``EventWindow`` 列表。"""

    def __init__(
        self,
        client: ReleaseDatesSource,
        *,
        lookahead_days: int = DEFAULT_LOOKAHEAD_DAYS,
    ) -> None:
        self._client = client
        self._lookahead_days = lookahead_days

    def event_windows(self, now: datetime) -> tuple[EventWindow, ...]:
        """取 ``[now-1d, now+lookahead]`` 内的事件窗口，按开始时间升序。"""
        start = now - timedelta(days=BACKFILL_DAYS)
        end = now + timedelta(days=self._lookahead_days)
        windows: list[EventWindow] = []
        for name, release_id in RELEASE_IDS.items():
            for day in self._client.fetch_release_dates(release_id):
                moment = _moment_of(name, day)
                if start <= moment <= end:
                    windows.append(_window(name, moment, WINDOW_MINUTES[name]))
        windows.extend(opex_windows(start.date(), end.date()))
        return tuple(sorted(windows, key=lambda item: item.starts_at))


def _moment_of(name: str, raw_date: str) -> datetime:
    try:
        day = date.fromisoformat(raw_date)
    except ValueError as exc:
        raise SnapshotValidationError(
            f"{WHERE}.{name}.date", f"日期不可解析：{raw_date!r}"
        ) from exc
    return datetime.combine(day, DEFAULT_TIMES_UTC[name], tzinfo=timezone.utc)


def _window(name: str, start: datetime, minutes: int) -> EventWindow:
    return EventWindow(
        name=name,
        starts_at=start.isoformat(),
        ends_at=(start + timedelta(minutes=minutes)).isoformat(),
    )


def third_friday(year: int, month: int) -> date:
    """每月第 3 个周五（OPEX 结算日）。"""
    first = date(year, month, 1)
    offset = (FRIDAY - first.weekday()) % 7
    return first + timedelta(days=offset + (THIRD - 1) * 7)


def opex_windows(start: date, end: date) -> tuple[EventWindow, ...]:
    """区间内的所有 OPEX 窗口（UTC 20:00 起，1 小时）。"""
    windows: list[EventWindow] = []
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        day = third_friday(year, month)
        if start <= day <= end:
            moment = datetime.combine(day, time(OPEX_HOUR_UTC, 0), tzinfo=timezone.utc)
            windows.append(_window(OPEX_NAME, moment, WINDOW_MINUTES["CPI"] * 2))
        year, month = (year + 1, 1) if month == DECEMBER else (year, month + 1)
    return tuple(windows)
