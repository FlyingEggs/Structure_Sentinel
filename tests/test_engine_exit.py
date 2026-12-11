"""L8 退出：止损按方向、止盈取下一燃料区、无燃料时回退。"""

from __future__ import annotations

from dataclasses import replace

import pytest

from structure_sentinel.engine.layers.exit import build_exit_plan
from structure_sentinel.models.analysis import FuelStructure
from structure_sentinel.models.contracts import Direction
from structure_sentinel.models.market import LiquidationZone
from structure_sentinel.services.adapters.btc import BTC_PARAMS
from structure_sentinel.services.fuel_structure import analyze_fuel

PRICE = 100.0
DEADLINE = "2026-12-15T00:00:00+00:00"
TARGETS = (
    LiquidationZone(price=105.0, notional_usd=200_000_000.0, side="short"),
    LiquidationZone(price=95.0, notional_usd=200_000_000.0, side="long"),
)


def _fuel(zones: tuple[LiquidationZone, ...] = ()) -> FuelStructure:
    return analyze_fuel(zones, price=PRICE)


@pytest.mark.parametrize(
    ("direction", "expected_stop", "expected_target"),
    [("LONG", 98.0, 105.0), ("SHORT", 102.0, 95.0)],
)
def test_stop_and_target_follow_direction(
    direction: Direction, expected_stop: float, expected_target: float
) -> None:
    """多头止损在下方、目标取上方燃料区；空头反之。"""
    plan = build_exit_plan(
        direction=direction,
        price=PRICE,
        fuel=_fuel(TARGETS),
        params=BTC_PARAMS,
        deadline=DEADLINE,
    )

    assert plan.stop_loss == pytest.approx(expected_stop)
    assert plan.take_profit == pytest.approx(expected_target)
    assert plan.deadline == DEADLINE


@pytest.mark.parametrize(
    ("direction", "expected_target"),
    [("LONG", 104.0), ("SHORT", 96.0)],
)
def test_target_falls_back_to_two_r(
    direction: Direction, expected_target: float
) -> None:
    """没有燃料区时，止盈回退为两倍止损距离。"""
    plan = build_exit_plan(
        direction=direction,
        price=PRICE,
        fuel=_fuel(),
        params=BTC_PARAMS,
        deadline=DEADLINE,
    )

    assert plan.take_profit == pytest.approx(expected_target)


@pytest.mark.parametrize(
    ("direction", "expected_stop"),
    [("LONG", 98.5), ("SHORT", 101.5)],
)
def test_stop_uses_instrument_distance(
    direction: Direction, expected_stop: float
) -> None:
    """止损距离来自品种参数（1.5%）。"""
    plan = build_exit_plan(
        direction=direction,
        price=PRICE,
        fuel=_fuel(),
        params=replace(BTC_PARAMS, stop_distance_pct=0.015),
        deadline=None,
    )

    assert plan.stop_loss == pytest.approx(expected_stop)
    assert plan.take_profit is not None
    assert plan.deadline is None
