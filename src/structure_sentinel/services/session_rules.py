"""交易时段判定：纯函数、UTC 入参、支持跨日与"节前夜盘关闭"。

为什么单独成模块：金属（伦敦/纽约）与商品期货（日盘 + 夜盘）都要用同一套判定，
放在适配器里就会出现两份实现（本项目吃过"双份真相"的亏）。

口径：
- ``hours`` 为 UTC ``("HH:MM", "HH:MM")`` 列表，左闭右开；
- ``end <= start`` 视为**跨日**窗口（如 ``("21:00", "01:00")``）；
- ``end == "24:00"`` 视为当天结束；
- ``is_holiday_eve=True`` 时**夜盘一律关闭**（夜盘 = 起点在 12:00 之后的窗口）。
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, time, timezone

DAY_END = time(23, 59, 59, 999999)
NIGHT_START_HOUR = 12

Hours = Sequence[tuple[str, str]]


def in_trading_hours(
    now_utc: datetime,
    hours: Hours,
    *,
    is_holiday_eve: bool = False,
) -> bool:
    """给定时段（UTC）内是否可交易。"""
    moment = _as_utc(now_utc)
    for start_text, end_text in hours:
        start = _parse(start_text, end_of_day=False)
        end = _parse(end_text, end_of_day=True)
        if is_holiday_eve and start.hour >= NIGHT_START_HOUR:
            continue
        if _within(moment.time(), start, end):
            return True
    return False


def _as_utc(moment: datetime) -> datetime:
    """无时区按 UTC 处理（与项目其它地方的约定一致）。"""
    if moment.tzinfo is None:
        return moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def _parse(text: str, *, end_of_day: bool) -> time:
    hours, minutes = text.split(":")
    if end_of_day and hours == "24" and minutes == "00":
        return DAY_END
    return time(int(hours), int(minutes))


def _within(moment: time, start: time, end: time) -> bool:
    if start <= end:
        return start <= moment < end
    # 跨日窗口：起点之后或终点之前都算（如 21:00–01:00）
    return moment >= start or moment < end
