"""第二步：燃料结构——清算地图上哪边燃料厚、离得近。

强平是强制市价单，是“确定会触发”的订单，所以燃料结构是结构坐标。
但统计上清算集群的吸力很弱（触及集群 39% vs 随机 38%），不是方向预言机。
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Literal

from structure_sentinel.models.analysis import FuelStructure, GammaRegime, ZoneView
from structure_sentinel.models.market import (
    FUEL_TYPE_UNKNOWN,
    FuelType,
    LiquidationZone,
    ZoneSide,
)
from structure_sentinel.services.anchor import upside_wall_factor
from structure_sentinel.services.thresholds import DEFAULT_THRESHOLDS, Thresholds

PERCENT_SCALE = 100.0

# 明确的方向枚举：用字符串而不是 bool，避免「None / False 行为等价」这类不可测变异
Direction = Literal["above", "below"]

_CONSUMED_CAVEAT = (
    "燃料是消耗品：已被扫过的区域不再计入推力，追的是“还没被消耗的那部分”。"
)
_STATISTICAL_CAVEAT = (
    "统计局限：价格触及清算集群的频率约 39%，触及随机水平约 38%，"
    "燃料结构只回答“到了那里可能发生什么”，不能预测“价格一定会去那里”。"
)
_SIDE_TEXT: dict[ZoneSide, str] = {"long": "多单", "short": "空单"}

# 方向 → 排序键：用查表而不是 if/else，非法方向会直接 KeyError，不会静默走另一支
_NEAREST_KEY: dict[Direction, Callable[[LiquidationZone], float]] = {
    "above": lambda zone: zone.price,
    "below": lambda zone: -zone.price,
}


def analyze_fuel(
    zones: Sequence[LiquidationZone],
    price: float,
    thresholds: Thresholds = DEFAULT_THRESHOLDS,
    *,
    gamma_regime: GammaRegime = "UNKNOWN",
) -> FuelStructure:
    """统计未消耗燃料，标出最近的上方空单区与下方多单区。

    ``gamma_regime``（卡 8-7，默认 ``UNKNOWN``）：只有 ``GAMMA_HEDGE`` 燃料在负 Gamma 下
    才把上方墙标成「加速触发位」（``resistance_inverted=True``）；**不翻 zone.side**。
    """
    unconsumed = [zone for zone in zones if zone.remaining_usd > 0.0]
    above = [zone for zone in unconsumed if zone.side == "short" and zone.price > price]
    below = [zone for zone in unconsumed if zone.side == "long" and zone.price < price]
    stale = [
        zone
        for zone in unconsumed
        if (zone.side == "short" and zone.price <= price)
        or (zone.side == "long" and zone.price >= price)
    ]

    nearest_above = _nearest(above, price, direction="above")
    nearest_below = _nearest(below, price, direction="below")
    above_total = sum(zone.remaining_usd for zone in above)
    below_total = sum(zone.remaining_usd for zone in below)
    fuel_type = _aggregate_fuel_type(unconsumed)
    wall_factor = upside_wall_factor(fuel_type, gamma_regime, thresholds)

    return FuelStructure(
        nearest_above=nearest_above,
        nearest_below=nearest_below,
        zones=tuple(_to_view(zone, price) for zone in unconsumed),
        unconsumed_above_usd=above_total,
        unconsumed_below_usd=below_total,
        asymmetry_ratio=_asymmetry_ratio(
            above_total,
            below_total,
            nearest_above,
            nearest_below,
            above_factor=wall_factor,
        ),
        notes=_build_notes(unconsumed, stale, thresholds),
        fuel_type=fuel_type,
        gamma_regime=gamma_regime,
        resistance_inverted=_resistance_inverted(fuel_type, gamma_regime),
    )


def _resistance_inverted(fuel_type: FuelType, gamma_regime: GammaRegime) -> bool:
    """负 Gamma 下的 GAMMA_HEDGE 上方墙不是阻力、而是加速触发位（卡 8-7）。"""
    return fuel_type == "GAMMA_HEDGE" and gamma_regime == "NEGATIVE"


def _aggregate_fuel_type(zones: Sequence[LiquidationZone]) -> FuelType:
    """整体燃料形态（卡 8-6）：只有「所有未消耗区同形态」才给该形态；混合或空 → UNKNOWN。

    为什么不取"多数"或"最厚的一侧"：形态决定 L3 的解读规则（8-7），
    混合时按任一形态解读都会把规则套错标的，宁可如实标 UNKNOWN。
    """
    kinds = {zone.fuel_type for zone in zones}
    if len(kinds) == 1:
        return next(iter(kinds))
    return FUEL_TYPE_UNKNOWN


def _nearest(
    zones: Sequence[LiquidationZone], price: float, *, direction: Direction
) -> ZoneView | None:
    """按方向取最近的一档：上方取最低价，下方取最高价。"""
    if not zones:
        return None
    target = min(zones, key=_NEAREST_KEY[direction])
    return _to_view(target, price)


def _to_view(zone: LiquidationZone, price: float) -> ZoneView:
    return ZoneView(
        price=zone.price,
        side=zone.side,
        remaining_usd=zone.remaining_usd,
        distance_pct=abs(zone.price - price) / price * PERCENT_SCALE,
        consumed_ratio=zone.consumed_ratio,
        top_address_share=zone.top_address_share,
        quality=zone.quality,
        source=zone.source,
    )


def _asymmetry_ratio(
    above_total: float,
    below_total: float,
    nearest_above: ZoneView | None,
    nearest_below: ZoneView | None,
    *,
    above_factor: float = 1.0,
) -> float | None:
    """上方与下方“燃料/距离”的比值；单侧缺失或除零时返回 None。

    ``above_factor``（卡 8-7）：上方墙解读乘数（`upside_wall_factor`），默认 1.0 = 现状。
    """
    if nearest_above is None or nearest_below is None:
        return None
    if nearest_above.distance_pct <= 0.0 or nearest_below.distance_pct <= 0.0:
        return None
    above_pull = above_total * above_factor / nearest_above.distance_pct
    below_pull = below_total / nearest_below.distance_pct
    if below_pull == 0.0:
        return None
    return above_pull / below_pull


def _build_notes(
    unconsumed: Sequence[LiquidationZone],
    stale: Sequence[LiquidationZone],
    thresholds: Thresholds,
) -> tuple[str, ...]:
    notes: list[str] = []
    notes.extend(_consumption_notes(unconsumed))
    notes.extend(_concentration_notes(unconsumed, thresholds))
    notes.extend(_stale_notes(stale))
    notes.append(_CONSUMED_CAVEAT)
    notes.append(_STATISTICAL_CAVEAT)
    return tuple(notes)


def _consumption_notes(zones: Sequence[LiquidationZone]) -> list[str]:
    return [
        f"${zone.price:,.0f} 的{_SIDE_TEXT[zone.side]}清算区已消耗 "
        f"{zone.consumed_ratio:.0%}，仅剩 ${zone.remaining_usd:,.0f} 计入燃料。"
        for zone in zones
        if zone.consumed_ratio > 0.0
    ]


def _concentration_notes(
    zones: Sequence[LiquidationZone], thresholds: Thresholds
) -> list[str]:
    return [
        f"${zone.price:,.0f} 的{_SIDE_TEXT[zone.side]}清算区有 "
        f"{zone.top_address_share:.0%} 名义额集中于单一地址，"
        "属大户单一头寸，不是散户拥挤。"
        for zone in zones
        if zone.top_address_share is not None
        and zone.top_address_share >= thresholds.top_address_concentration
    ]


def _stale_notes(zones: Sequence[LiquidationZone]) -> list[str]:
    return [
        f"${zone.price:,.0f} 的{_SIDE_TEXT[zone.side]}清算区方向与现价位置不一致，已忽略。"
        for zone in zones
    ]
