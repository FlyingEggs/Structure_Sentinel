"""第二步：燃料结构（只统计未被消耗的清算燃料）。"""

from __future__ import annotations

from typing import Any

import pytest

from structure_sentinel.services.fuel_structure import analyze_fuel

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
