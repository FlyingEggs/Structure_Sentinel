"""第五步：赔率与确认——决定“站哪边、什么时候站”，但只给提醒。

赔率口径：推力密度 = 最近清算区剩余燃料 ÷ 距离百分比。
距离越近、燃料越厚的一侧越容易被引爆，跌进“引信”里是最大的风险来源。

硬约束：本模块只产出 ``observe`` / ``review`` 两种提醒，
**不产出任何开/平仓、买卖、加减仓字段或文案**，扣扳机永远由人完成。
"""

from __future__ import annotations

from structure_sentinel.models.analysis import (
    Asymmetry,
    FlowLabel,
    FuelStructure,
    ObservationAlert,
    OddsInputs,
    OddsView,
    ZoneView,
)
from structure_sentinel.models.market import ZoneSide
from structure_sentinel.services.anchor import upside_wall_factor
from structure_sentinel.services.thresholds import DEFAULT_THRESHOLDS, Thresholds

PERCENT_SCALE = 100.0
NEUTRAL_FACTOR = 1.0

_SIDE_TEXT: dict[ZoneSide, str] = {"long": "多单", "short": "空单"}
_FLOW_TEXT: dict[FlowLabel, str] = {
    "repayment": "还债（空头回补）",
    "accumulation": "建仓（主动买盘）",
}
_NOTES: tuple[str, ...] = (
    "第五步只把“观察窗口”与“需要人工复核”推给你，不产生任何买卖指令，"
    "也不替你决定扣扳机的时机。",
    "赔率口径：最近清算区剩余燃料 ÷ 距离百分比；距离越近、燃料越厚的一侧更容易被引爆。",
    "事件窗口 0–15 分钟是算法双向插针的屠宰场，只观察到第 15 分钟；"
    "第二波方向 + 回踩是否被破坏属于语境判断，必须人工完成。",
)


def assess_odds(
    inputs: OddsInputs, thresholds: Thresholds = DEFAULT_THRESHOLDS
) -> OddsView:
    """合成赔率不对称度与观察窗口告警。"""
    up_side = inputs.fuel.nearest_above
    down_side = inputs.fuel.nearest_below
    alerts = _zone_alerts(inputs.fuel, inputs.price, thresholds) + _flow_alerts(inputs)

    return OddsView(
        asymmetry=_asymmetry(
            up_side,
            down_side,
            thresholds,
            up_factor=_above_factor(inputs.fuel, thresholds),
        ),
        up_side_distance_pct=None if up_side is None else up_side.distance_pct,
        down_side_distance_pct=None if down_side is None else down_side.distance_pct,
        alerts=alerts,
        notes=_NOTES,
    )


def _above_factor(fuel: FuelStructure, thresholds: Thresholds) -> float:
    """上方墙推力密度乘数（卡 8-7）：委托 `anchor.upside_wall_factor`，与 L3 的比值同口径。"""
    return upside_wall_factor(fuel.fuel_type, fuel.gamma_regime, thresholds)


def _asymmetry(
    up_side: ZoneView | None,
    down_side: ZoneView | None,
    thresholds: Thresholds,
    *,
    up_factor: float = NEUTRAL_FACTOR,
) -> Asymmetry:
    if up_side is None or down_side is None:
        return "unknown"

    up_density = _thrust_density(up_side) * up_factor
    down_density = _thrust_density(down_side)
    if up_density == 0.0 and down_density == 0.0:
        return "unknown"

    tolerance = 1.0 + thresholds.asymmetry_tolerance
    if up_density > down_density * tolerance:
        return "up_side_heavy"
    if down_density > up_density * tolerance:
        return "down_side_heavy"
    return "symmetric"


def _thrust_density(view: ZoneView) -> float:
    if view.distance_pct <= 0.0:
        return 0.0
    return view.remaining_usd / view.distance_pct


def _zone_alerts(
    fuel: FuelStructure, price: float, thresholds: Thresholds
) -> tuple[ObservationAlert, ...]:
    return tuple(
        _window_alert(view, price, thresholds)
        for view in fuel.zones
        if view.remaining_usd > 0.0 and view.distance_pct <= thresholds.zone_window_pct
    )


def _window_alert(
    view: ZoneView, price: float, thresholds: Thresholds
) -> ObservationAlert:
    return ObservationAlert(
        level="observe",
        trigger="zone_window",
        message=(
            f"现价 ${price:,.0f} 距 ${view.price:,.0f} 的{_SIDE_TEXT[view.side]}清算区 "
            f"{view.distance_pct:.2f}%（窗口 ≤{thresholds.zone_window_pct:.2f}%），"
            f"该区剩余燃料 ${view.remaining_usd:,.0f}，观察窗口已打开。"
        ),
        price_level=view.price,
    )


def _flow_alerts(inputs: OddsInputs) -> tuple[ObservationAlert, ...]:
    flow = inputs.flow
    if flow is None or flow.degraded:
        # 卡 8-14：缺数据降级（degraded）不是「互相矛盾」——不打扰人工复核
        return ()
    if flow.label == "conflict":
        return (
            ObservationAlert(
                level="review",
                trigger="flow_conflict",
                message="资金流向指标互相矛盾，请人工复核第三步结论。",
            ),
        )
    if inputs.change_24h_pct <= 0.0:
        return (
            ObservationAlert(
                level="review",
                trigger="flow_direction_conflict",
                message=(
                    f"{_FLOW_TEXT[flow.label]}标签指向主动买入，但 24 小时价格变化 "
                    f"{inputs.change_24h_pct:+.2f}%，出现矛盾，请人工复核。"
                ),
            ),
        )
    return ()
