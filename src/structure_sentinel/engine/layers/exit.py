"""第 8 层：退出机制——止损按方向、止盈取下一燃料区、时间止损按截止时刻。

三个数字全部来自可复算的输入：止损距离（品种参数）、燃料区（结构坐标）、
时间止损（品种参数 + 快照时间）。没有燃料区时回退为两倍止损距离，绝不"凭感觉"。
"""

from __future__ import annotations

from structure_sentinel.models.analysis import FuelStructure
from structure_sentinel.models.contracts import Direction, ExitPlan, InstrumentParams

TWO_R_MULTIPLIER = 2.0


def build_exit_plan(
    *,
    direction: Direction,
    price: float,
    fuel: FuelStructure,
    params: InstrumentParams,
    deadline: str | None,
) -> ExitPlan:
    """多头：止损在下方、目标上方燃料区；空头反之。"""
    distance = params.stop_distance_pct
    if direction == "LONG":
        stop_loss = price * (1.0 - distance)
        target = (
            fuel.nearest_above.price
            if fuel.nearest_above is not None
            else price * (1.0 + TWO_R_MULTIPLIER * distance)
        )
    else:
        stop_loss = price * (1.0 + distance)
        target = (
            fuel.nearest_below.price
            if fuel.nearest_below is not None
            else price * (1.0 - TWO_R_MULTIPLIER * distance)
        )
    return ExitPlan(stop_loss=stop_loss, take_profit=target, deadline=deadline)
