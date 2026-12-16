"""第 7 层：仓位管理——风险预算 ÷（杠杆 × 止损距离），再取最大仓位上限。

口径（卡 9-3，与卡 9-1 的闸门口径一致）：

- **敞口 = 仓位 × 杠杆**；**单笔风险 = 敞口 × 止损距离**；
- 仓位 = ``min(risk_amount / (leverage × distance), params.max_position_pct)``
  ——杠杆必须进分母（否则杠杆会把风险放大 leverage 倍）；
- 杠杆只经 ``effective_leverage_cap()``（品种上限与市场允许取更严）。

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
ZERO_LEVERAGE = "ZERO_LEVERAGE"


def size_position(
    *,
    risk_pct: float,
    entry: float,
    stop: float,
    params: InstrumentParams,
    constraints: TradingConstraints,
) -> PositionPlan:
    """按风险预算与最大仓位推导仓位；止损距离为 0 / 杠杆为 0 时返回 0 并说明原因（禁止除零）。"""
    distance_pct = abs(entry - stop) / entry
    if distance_pct <= 0.0:
        return PositionPlan(
            size_pct=0.0, leverage=0.0, risk_amount=0.0, reason=ZERO_STOP_DISTANCE
        )
    leverage = effective_leverage_cap(params, constraints)
    if leverage <= 0.0:
        return PositionPlan(
            size_pct=0.0, leverage=0.0, risk_amount=0.0, reason=ZERO_LEVERAGE
        )
    risk_amount = min(risk_pct, params.max_risk_per_trade_pct)
    budget_size = risk_amount / (leverage * distance_pct)
    return PositionPlan(
        size_pct=min(budget_size, params.max_position_pct),
        leverage=leverage,
        risk_amount=risk_amount,
    )
