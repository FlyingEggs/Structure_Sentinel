"""第 7 层：仓位管理——风险预算 ÷ 止损距离，杠杆取更严上限。

只做「风险预算能撑多大仓位」这一件事；组合级上限与执行闸门分别由
卡 4-11 与 4-3 负责，避免同一个数字在三个地方各算一遍。
"""

from __future__ import annotations

from structure_sentinel.models.contracts import (
    InstrumentParams,
    PositionPlan,
    TradingConstraints,
)
from structure_sentinel.services.gates import effective_leverage_cap

ZERO_STOP_DISTANCE = "ZERO_STOP_DISTANCE"


def size_position(
    *,
    risk_pct: float,
    entry: float,
    stop: float,
    params: InstrumentParams,
    constraints: TradingConstraints,
) -> PositionPlan:
    """按风险预算推导仓位；止损距离为 0 时返回 0 并说明原因（禁止除零）。"""
    distance_pct = abs(entry - stop) / entry
    if distance_pct <= 0.0:
        return PositionPlan(
            size_pct=0.0, leverage=0.0, risk_amount=0.0, reason=ZERO_STOP_DISTANCE
        )

    risk_amount = min(risk_pct, params.max_risk_per_trade_pct)
    return PositionPlan(
        size_pct=risk_amount / distance_pct,
        leverage=effective_leverage_cap(params, constraints),
        risk_amount=risk_amount,
    )
