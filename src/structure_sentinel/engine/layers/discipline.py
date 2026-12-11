"""第 9 层：纪律强制——日内次数、冷却期、连亏降档。

系统能做的是「强制」，不是「替代」：达到阈值就拒绝开新仓并写明原因，
解除冷却仍由人工确认（执行层 `NEED_CONFIRM`）。
"""

from __future__ import annotations

from datetime import datetime

from structure_sentinel.models.contracts import (
    DisciplineResult,
    InstrumentParams,
    TradeState,
)

TRADES_LIMIT = "TRADES_LIMIT"
COOLDOWN_ACTIVE = "COOLDOWN_ACTIVE"
CONSECUTIVE_LOSSES = "CONSECUTIVE_LOSSES"


def check_discipline(
    state: TradeState, params: InstrumentParams, *, now: datetime
) -> DisciplineResult:
    """按「次数 → 冷却 → 连亏」的固定顺序判定；命中即拒绝。"""
    if state.trades_today >= params.discipline.max_trades_per_day:
        return DisciplineResult(allowed=False, reason=TRADES_LIMIT)
    if _cooling(state.cooldown_until, now):
        return DisciplineResult(allowed=False, reason=COOLDOWN_ACTIVE)
    if state.consecutive_losses >= params.discipline.no_trade_after_consecutive_losses:
        return DisciplineResult(allowed=False, reason=CONSECUTIVE_LOSSES)
    return DisciplineResult(allowed=True, reason=None)


def _cooling(cooldown_until: str | None, now: datetime) -> bool:
    """冷却是否仍在生效；时间无法解析时按「仍在冷却」保守处理。"""
    if cooldown_until is None:
        return False
    try:
        deadline = datetime.fromisoformat(cooldown_until)
    except ValueError:
        return True
    return now < deadline
