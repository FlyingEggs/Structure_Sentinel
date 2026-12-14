"""第 0 层：大趋势（宏观锚）——半自动，只给方向许可，不改任何交易参数。

规则顺序固定（先宏观量、再政策/周线），避免"最后命中者获胜"的隐式行为：
1. ``dxy`` 上行 且 ``us10y_yield > us10y_above`` → 禁止 ``LONG``
2. ``policy_stance == HAWKISH`` 且 ``weekly_trend == DOWN`` → 禁止 ``LONG``
3. ``policy_stance == DOVISH`` 且 ``weekly_trend == UP`` → 禁止 ``SHORT``

缺宏观（``macro is None``）不阻断交易，但必须 ``degraded=True`` 并在 reasoning 留痕：
"这次没看宏观"是审计信息，不是可以悄悄吞掉的细节。
"""

from __future__ import annotations

from structure_sentinel.models.contracts import (
    Direction,
    MacroState,
    TrendResult,
    TrendState,
)
from structure_sentinel.services.thresholds import DEFAULT_THRESHOLDS, Thresholds

LONG: Direction = "LONG"
SHORT: Direction = "SHORT"
ALL_DIRECTIONS: tuple[Direction, ...] = (LONG, SHORT)


def evaluate_trend(
    macro: MacroState | None,
    thresholds: Thresholds = DEFAULT_THRESHOLDS,
) -> TrendResult:
    """按固定顺序判定宏观是否允许某个方向。"""
    if macro is None:
        return TrendResult(
            trend="RANGE", allowed_directions=ALL_DIRECTIONS, degraded=True
        )

    blocked: set[Direction] = set()
    if _rates_block_long(macro, thresholds):
        blocked.add(LONG)
    if macro.policy_stance == "HAWKISH" and macro.weekly_trend == "DOWN":
        blocked.add(LONG)
    if macro.policy_stance == "DOVISH" and macro.weekly_trend == "UP":
        blocked.add(SHORT)

    allowed = tuple(item for item in ALL_DIRECTIONS if item not in blocked)
    return TrendResult(
        trend=_trend_of(macro, blocked), allowed_directions=allowed, degraded=False
    )


def _rates_block_long(macro: MacroState, thresholds: Thresholds) -> bool:
    """美元强 + 长端利率高 = 压制风险资产多头。"""
    if macro.dxy_change_pct is None or macro.dxy_change_pct <= 0.0:
        return False
    return macro.us10y_yield is not None and macro.us10y_yield > thresholds.us10y_above


def _trend_of(macro: MacroState, blocked: set[Direction]) -> TrendState:
    """周线优先；周线不明时用"多头被禁"反推（多头被禁 = 周线偏空）。

    只在 ``weekly_trend == "RANGE"`` 时被调用；此时唯一可能被禁的方向是 ``LONG``
    （禁 ``SHORT`` 的第 3 条规则要求周线向上，会在上面提前返回）。
    """
    if macro.weekly_trend != "RANGE":
        return macro.weekly_trend
    return "DOWN" if LONG in blocked else "RANGE"
