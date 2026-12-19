"""第二步：燃料结构（只统计未被消耗的清算燃料）。"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from structure_sentinel.models.analysis import GammaRegime, ZoneView
from structure_sentinel.services.fuel_structure import (
    _asymmetry_ratio,
    _to_view,
    analyze_fuel,
)

PRICE = 100.0


def test_nearest_zones_and_distances(make_zone: Any) -> None:
    """上方取最近的空单清算区，下方取最近的多单清算区。"""
    zones = (
        make_zone(98.0, side="long"),
        make_zone(110.0, side="short"),
        make_zone(105.0, side="short"),
    )

    fuel = analyze_fuel(zones, price=PRICE)

    assert fuel.nearest_above is not None
    assert fuel.nearest_below is not None
    assert fuel.nearest_above.price == pytest.approx(105.0)
    assert fuel.nearest_above.distance_pct == pytest.approx(5.0)
    assert fuel.nearest_below.price == pytest.approx(98.0)
    assert fuel.nearest_below.distance_pct == pytest.approx(2.0)


def test_fully_consumed_zone_is_excluded(make_zone: Any) -> None:
    """燃料是消耗品：已扫过的清算区不再计入推力。"""
    zones = (
        make_zone(98.0, notional_usd=1_000_000_000.0, consumed_ratio=1.0),
        make_zone(102.0, notional_usd=500_000_000.0, consumed_ratio=1.0),
    )

    fuel = analyze_fuel(zones, price=PRICE)

    assert fuel.nearest_above is None
    assert fuel.nearest_below is None
    assert fuel.unconsumed_above_usd == 0.0
    assert fuel.unconsumed_below_usd == 0.0


def test_partially_consumed_fuel_is_prorated(make_zone: Any) -> None:
    """部分消耗的区域只按剩余比例计入燃料。"""
    zones = (make_zone(95.0, notional_usd=1_000_000_000.0, consumed_ratio=0.6),)

    fuel = analyze_fuel(zones, price=PRICE)

    assert fuel.unconsumed_below_usd == pytest.approx(400_000_000.0)
    assert fuel.nearest_below is not None
    assert fuel.nearest_below.remaining_usd == pytest.approx(400_000_000.0)


def test_single_address_concentration_is_flagged(make_zone: Any) -> None:
    """集中度达标时必须提示“大户单一头寸”，避免误读为散户拥挤。"""
    zones = (
        make_zone(103.0, side="short", top_address_share=0.78),
        make_zone(101.0, side="short", top_address_share=0.5),
    )

    fuel = analyze_fuel(zones, price=PRICE)

    flagged = [note for note in fuel.notes if "大户单一头寸" in note]
    assert len(flagged) == len(zones)


def test_concentration_below_threshold_is_not_flagged(make_zone: Any) -> None:
    """未达到集中度阈值的区域不得被标为大户头寸。"""
    zones = (make_zone(103.0, side="short", top_address_share=0.49),)

    fuel = analyze_fuel(zones, price=PRICE)

    assert not any("大户单一头寸" in note for note in fuel.notes)


def test_asymmetry_ratio_compares_thrust_per_distance(make_zone: Any) -> None:
    """不对称比 = 上方剩余燃料/距离 ÷ 下方剩余燃料/距离。"""
    zones = (
        make_zone(110.0, notional_usd=100_000_000.0, side="short"),
        make_zone(90.0, notional_usd=400_000_000.0),
    )

    fuel = analyze_fuel(zones, price=PRICE)

    assert fuel.asymmetry_ratio == pytest.approx(0.25)


def test_asymmetry_ratio_requires_both_sides(make_zone: Any) -> None:
    """只有单侧燃料时无法比较不对称度。"""
    zones = (make_zone(110.0, side="short"),)

    fuel = analyze_fuel(zones, price=PRICE)

    assert fuel.nearest_below is None
    assert fuel.asymmetry_ratio is None


def test_empty_zones_yield_statistical_caveat() -> None:
    """没有清算区时依然要输出方法论局限，避免把空数据读成安全。"""
    fuel = analyze_fuel((), price=PRICE)

    assert fuel.nearest_above is None
    assert fuel.nearest_below is None
    assert any("39%" in note for note in fuel.notes)


def test_zone_on_wrong_side_is_ignored_and_noted(make_zone: Any) -> None:
    """方向与现价位置矛盾的清算区不参与计算，但必须留痕。"""
    zones = (make_zone(90.0, side="short"),)

    fuel = analyze_fuel(zones, price=PRICE)

    assert fuel.nearest_above is None
    assert fuel.unconsumed_above_usd == 0.0
    assert any("方向与现价位置不一致" in note for note in fuel.notes)


def test_tiny_remaining_fuel_still_counts(make_zone: Any) -> None:
    """只要还剩一点燃料（不足 1 美元）也必须计入结构，不能被当成已耗尽。"""
    zones = (make_zone(95.0, notional_usd=10.0, consumed_ratio=0.95),)

    fuel = analyze_fuel(zones, price=PRICE)

    assert fuel.nearest_below is not None
    assert fuel.nearest_below.remaining_usd == pytest.approx(0.5)
    assert fuel.unconsumed_below_usd == pytest.approx(0.5)


def test_zone_exactly_at_price_is_not_counted_as_fuel(make_zone: Any) -> None:
    """清算区正好压在现价上时既不算上方也不算下方，但必须留痕。"""
    zones = (make_zone(PRICE, side="short"), make_zone(PRICE, side="long"))

    fuel = analyze_fuel(zones, price=PRICE)

    assert fuel.nearest_above is None
    assert fuel.nearest_below is None
    assert fuel.unconsumed_above_usd == 0.0
    assert fuel.unconsumed_below_usd == 0.0
    stale_notes = [note for note in fuel.notes if "方向与现价位置不一致" in note]
    assert len(stale_notes) == len(zones)


def test_wrong_side_long_zone_is_ignored_and_noted(make_zone: Any) -> None:
    """位于现价上方的多单清算区方向矛盾，不参与统计但必须留痕。"""
    zones = (make_zone(110.0, side="long"),)

    fuel = analyze_fuel(zones, price=PRICE)

    assert fuel.nearest_below is None
    assert fuel.unconsumed_below_usd == 0.0
    assert any("方向与现价位置不一致" in note for note in fuel.notes)


def test_correctly_placed_zones_are_not_flagged_stale(make_zone: Any) -> None:
    """方向与现价位置一致的清算区不得被误标为“已忽略”。"""
    zones = (make_zone(110.0, side="short"), make_zone(90.0, side="long"))

    fuel = analyze_fuel(zones, price=PRICE)

    assert not any("方向与现价位置不一致" in note for note in fuel.notes)


def test_nearest_zone_on_each_side_respects_direction(make_zone: Any) -> None:
    """下方取价格最高的多单区（最近），不能取最低价，也不能套用上方的排序键。"""
    zones = (
        make_zone(95.0, side="long"),
        make_zone(98.0, side="long"),
        make_zone(105.0, side="short"),
        make_zone(110.0, side="short"),
    )

    fuel = analyze_fuel(zones, price=PRICE)

    assert fuel.nearest_above is not None
    assert fuel.nearest_above.price == pytest.approx(105.0)
    assert fuel.nearest_below is not None
    assert fuel.nearest_below.price == pytest.approx(98.0)


def test_zone_view_keeps_consumption_and_concentration(make_zone: Any) -> None:
    """分析视图必须原样带上消耗比例与集中度，下游渲染依赖这两个字段。"""
    zone = make_zone(
        95.0,
        notional_usd=1_000_000_000.0,
        consumed_ratio=0.35,
        top_address_share=0.42,
    )

    view = _to_view(zone, PRICE)

    assert view.consumed_ratio == pytest.approx(0.35)
    assert view.top_address_share == pytest.approx(0.42)
    assert view.remaining_usd == pytest.approx(650_000_000.0)
    assert view.distance_pct == pytest.approx(5.0)


def _pull_view(distance_pct: float) -> ZoneView:
    """构造只用于不对称比的视图：燃料总量由调用方单独传入。"""
    return ZoneView(
        price=PRICE,
        side="short",
        remaining_usd=1.0,
        distance_pct=distance_pct,
        consumed_ratio=0.0,
        top_address_share=None,
    )


@pytest.mark.parametrize(
    ("above_total", "above_distance", "below_total", "below_distance"),
    [(100.0, 1.0, 200.0, 2.0), (200.0, 2.0, 100.0, 1.0)],
)
def test_asymmetry_ratio_accepts_one_percent_distance(
    above_total: float,
    above_distance: float,
    below_total: float,
    below_distance: float,
) -> None:
    """距离恰好为 1% 仍然可以比较：只有距离 <= 0 才是除零风险。"""
    ratio = _asymmetry_ratio(
        above_total,
        below_total,
        _pull_view(above_distance),
        _pull_view(below_distance),
    )

    assert ratio == pytest.approx(1.0)


@pytest.mark.parametrize("at_price_side", ["above", "below"])
def test_asymmetry_ratio_returns_none_when_a_side_is_at_price(
    at_price_side: str,
) -> None:
    """任意一侧距离为 0（清算区贴在现价上）就无法比较，返回 None 而不是除零。"""
    above_distance = 0.0 if at_price_side == "above" else 2.0
    below_distance = 0.0 if at_price_side == "below" else 2.0

    ratio = _asymmetry_ratio(
        100.0, 200.0, _pull_view(above_distance), _pull_view(below_distance)
    )

    assert ratio is None


def test_asymmetry_ratio_keeps_ratio_of_one() -> None:
    """下方推力恰好为 1.0 是合法输入，不能当成除零或未知。"""
    ratio = _asymmetry_ratio(5.0, 10.0, _pull_view(1.0), _pull_view(10.0))

    assert ratio == pytest.approx(5.0)


def test_consumed_zone_note_reports_actual_ratio(make_zone: Any) -> None:
    """只有真正被消耗过的区域才写“已消耗”note，并带真实比例与剩余燃料。"""
    zones = (
        make_zone(95.0, notional_usd=1_000_000_000.0, consumed_ratio=0.35),
        make_zone(105.0, side="short", notional_usd=1_000_000_000.0),
    )

    fuel = analyze_fuel(zones, price=PRICE)

    assert [note for note in fuel.notes if "已消耗" in note] == [
        "$95 的多单清算区已消耗 35%，仅剩 $650,000,000 计入燃料。"
    ]


def test_concentration_note_is_exact(make_zone: Any) -> None:
    """大户集中度提示必须完整成句，避免下游日志里出现被拼接坏的文本。"""
    zones = (make_zone(103.0, side="short", top_address_share=0.78),)

    fuel = analyze_fuel(zones, price=PRICE)

    assert [note for note in fuel.notes if "大户单一头寸" in note] == [
        "$103 的空单清算区有 78% 名义额集中于单一地址，属大户单一头寸，不是散户拥挤。"
    ]


# —— 卡 8-6：燃料形态汇总（同形态 → 该形态；混合 / 空 → UNKNOWN） ————————————


def test_zone_view_carries_quality_and_source(make_zone: Any) -> None:
    """分析视图必须原样带上燃料质量与来源（审计/加权依赖；默认值不能顶替真实标注）。"""
    zone = replace(make_zone(95.0), quality="HIGH", source="gex_put_wall")

    view = _to_view(zone, PRICE)

    assert view.quality == "HIGH"
    assert view.source == "gex_put_wall"


def test_untagged_zones_aggregate_to_unknown(make_zone: Any) -> None:
    """未标注形态（默认值）：整体形态如实为 UNKNOWN，不是任一具体形态。"""
    zones = (make_zone(95.0), make_zone(105.0, side="short"))

    fuel = analyze_fuel(zones, price=PRICE)

    assert fuel.fuel_type == "UNKNOWN"


def test_single_kind_zones_aggregate_to_that_kind(make_zone: Any) -> None:
    """所有未消耗区同形态 → 整体就是该形态（两侧都算）。"""
    zones = (
        replace(make_zone(95.0), fuel_type="FORCED_LIQUIDATION"),
        replace(make_zone(105.0, side="short"), fuel_type="FORCED_LIQUIDATION"),
    )

    fuel = analyze_fuel(zones, price=PRICE)

    assert fuel.fuel_type == "FORCED_LIQUIDATION"


def test_mixed_kinds_aggregate_to_unknown(make_zone: Any) -> None:
    """混合形态不取多数、不取最厚：按任一形态解读都会套错规则 ⇒ UNKNOWN。"""
    zones = (
        replace(make_zone(95.0, notional_usd=9_000_000_000.0), fuel_type="GAMMA_HEDGE"),
        replace(make_zone(105.0, side="short"), fuel_type="PASSIVE_FLOW"),
    )

    fuel = analyze_fuel(zones, price=PRICE)

    assert fuel.fuel_type == "UNKNOWN"


def test_empty_zones_aggregate_to_unknown() -> None:
    """没有清算区时整体形态 UNKNOWN（不猜形态）。"""
    fuel = analyze_fuel((), price=PRICE)

    assert fuel.fuel_type == "UNKNOWN"


def test_consumed_zone_does_not_pollute_fuel_type(make_zone: Any) -> None:
    """已消耗区不参与统计，也不参与形态汇总（与燃料口径一致）。"""
    zones = (
        replace(make_zone(95.0, consumed_ratio=1.0), fuel_type="GAMMA_HEDGE"),
        replace(make_zone(105.0, side="short"), fuel_type="FORCED_LIQUIDATION"),
    )

    fuel = analyze_fuel(zones, price=PRICE)

    assert fuel.fuel_type == "FORCED_LIQUIDATION"


# —— 卡 8-7：Gamma regime 与「上方墙反转」标记 ————————————————————————————————


def test_gamma_regime_defaults_to_unknown_and_not_inverted(make_zone: Any) -> None:
    """不传 gamma_regime ⇒ UNKNOWN + 不反转（默认行为与 8-6 逐字段一致）。"""
    zones = (make_zone(95.0), make_zone(105.0, side="short"))

    fuel = analyze_fuel(zones, price=PRICE)

    assert fuel.gamma_regime == "UNKNOWN"
    assert fuel.resistance_inverted is False


@pytest.mark.parametrize(
    ("regime", "expected"),
    [("NEGATIVE", True), ("POSITIVE", False), ("UNKNOWN", False)],
)
def test_gamma_hedge_inverts_only_in_negative_gamma(
    make_zone: Any, regime: GammaRegime, expected: bool
) -> None:
    """只有 GAMMA_HEDGE + 负 Gamma 才把上方墙标成加速触发位；其余组合都不反转。"""
    zones = (
        replace(make_zone(95.0), fuel_type="GAMMA_HEDGE"),
        replace(make_zone(105.0, side="short"), fuel_type="GAMMA_HEDGE"),
    )

    fuel = analyze_fuel(zones, price=PRICE, gamma_regime=regime)

    assert fuel.gamma_regime == regime
    assert fuel.resistance_inverted is expected


def test_non_gamma_fuel_never_inverts(make_zone: Any) -> None:
    """非 GAMMA_HEDGE（如强平燃料）即使负 Gamma 也不反转：形态决定解读规则。"""
    zones = (
        replace(make_zone(95.0), fuel_type="FORCED_LIQUIDATION"),
        replace(make_zone(105.0, side="short"), fuel_type="FORCED_LIQUIDATION"),
    )

    assert (
        analyze_fuel(zones, price=PRICE, gamma_regime="NEGATIVE").resistance_inverted
        is False
    )


def test_untagged_fuel_never_inverts(make_zone: Any) -> None:
    """未标注形态（UNKNOWN）时不做反转：没有形态就没有解读规则。"""
    zones = (make_zone(95.0), make_zone(105.0, side="short"))

    assert (
        analyze_fuel(zones, price=PRICE, gamma_regime="NEGATIVE").resistance_inverted
        is False
    )


def test_negative_gamma_does_not_flip_zone_side(make_zone: Any) -> None:
    """反转只体现为标记，**不翻 zone.side**（否则会连带反转 L8 的 NEXT_FUEL 取区）。"""
    zones = (
        replace(make_zone(95.0, side="long"), fuel_type="GAMMA_HEDGE"),
        replace(make_zone(105.0, side="short"), fuel_type="GAMMA_HEDGE"),
    )

    fuel = analyze_fuel(zones, price=PRICE, gamma_regime="NEGATIVE")

    assert fuel.nearest_above is not None
    assert fuel.nearest_above.side == "short"
    assert fuel.nearest_below is not None
    assert fuel.nearest_below.side == "long"
    assert fuel.resistance_inverted is True
