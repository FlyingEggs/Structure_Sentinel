"""第 10 层：黑天鹅窗口——命中黑名单事件时打折仓位。

只做「识别窗口 + 给乘数」；真正的减仓仍由流水线把乘数乘到仓位上、
由执行层闸门决定是否需要人工确认。时间无法解析的窗口直接跳过，
避免一条脏日历把所有交易都打成黑天鹅。
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from structure_sentinel.models.contracts import (
    EventWindow,
    InstrumentParams,
    TailRiskResult,
)
from structure_sentinel.services.thresholds import DEFAULT_THRESHOLDS, Thresholds

CLEAR_MULTIPLIER = 1.0


def evaluate_tail_risk(
    events: Sequence[EventWindow],
    params: InstrumentParams,
    thresholds: Thresholds = DEFAULT_THRESHOLDS,
    *,
    now: datetime,
) -> TailRiskResult:
    """命中品种黑名单且落在窗口内 → 打折；否则放行。"""
    for window in events:
        if window.name not in params.blackout_events:
            continue
        if _inside(window, now):
            return TailRiskResult(
                blackout=True,
                position_multiplier=thresholds.blackout_position_multiplier,
            )
    return TailRiskResult(blackout=False, position_multiplier=CLEAR_MULTIPLIER)


def _inside(window: EventWindow, now: datetime) -> bool:
    starts = _parse(window.starts_at)
    ends = _parse(window.ends_at)
    if starts is None or ends is None:
        return False
    return starts <= now <= ends


def _parse(value: str) -> datetime | None:
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None
