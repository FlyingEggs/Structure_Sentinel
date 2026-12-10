"""第五步：赔率不对称与观察窗口告警（只提醒，不决策）。"""

from __future__ import annotations

from typing import Any

import pytest

from structure_sentinel.models.analysis import FlowVerdict, OddsInputs, ScenarioVerdict
from structure_sentinel.services.fuel_structure import analyze_fuel
from structure_sentinel.services.odds import assess_odds


def _inputs(
    make_zone: Any,
    *,
    price: float,
    zones: tuple[Any, ...] = (),
    flow: FlowVerdict | None = None,
) -> OddsInputs:
    return OddsInputs(
        price=price,
        change_24h_pct=0.0,
        pricing=None,
        fuel=analyze_fuel(zones, price=price),
        flow=flow,
        scenarios=ScenarioVerdict(
            baseline=None, range_low=None, range_high=None, notes=()
        ),
    )


@pytest.mark.parametrize(
    ("zone_price", "expect_alert"),
    [(101.0, True), (100.5, True), (101.01, False), (105.0, False)],
)
def test_zone_window_boundary(
    make_zone: Any, zone_price: float, expect_alert: bool
) -> None:
    """进入关键清算区 ±1% 才打开观察窗口。"""
    inputs = _inputs(
        make_zone, price=100.0, zones=(make_zone(zone_price, side="short"),)
    )

    view = assess_odds(inputs)

    triggers = [alert for alert in view.alerts if alert.trigger == "zone_window"]
    assert bool(triggers) is expect_alert
    if expect_alert:
        assert triggers[0].level == "observe"
        assert triggers[0].price_level == pytest.approx(zone_price)


def test_consumed_zone_does_not_open_window(make_zone: Any) -> None:
    """已被完全消耗的区域即使贴近现价也不算观察窗口。"""
    inputs = _inputs(
        make_zone,
        price=100.0,
        zones=(make_zone(100.5, side="short", consumed_ratio=1.0),),
    )

    view = assess_odds(inputs)

    assert not [alert for alert in view.alerts if alert.trigger == "zone_window"]


def test_conflicting_flow_requires_manual_review() -> None:
    """资金标签矛盾时必须推送人工复核。"""
    inputs = OddsInputs(
        price=100.0,
        change_24h_pct=1.0,
        pricing=None,
        fuel=analyze_fuel((), price=100.0),
        flow=FlowVerdict(label="conflict", reasons=("费率与 CVD 方向不符",)),
        scenarios=ScenarioVerdict(None, None, None, ()),
    )

    view = assess_odds(inputs)

    reviews = [alert for alert in view.alerts if alert.level == "review"]
    assert reviews
    assert any("人工复核" in alert.message for alert in reviews)


def test_accumulation_label_against_falling_price_is_review() -> None:
    """建仓标签与下跌价格方向矛盾时必须复核。"""
    inputs = OddsInputs(
        price=100.0,
        change_24h_pct=-2.0,
        pricing=None,
        fuel=analyze_fuel((), price=100.0),
        flow=FlowVerdict(label="accumulation", reasons=("CVD 转正",)),
        scenarios=ScenarioVerdict(None, None, None, ()),
    )

    view = assess_odds(inputs)

    assert any(alert.level == "review" for alert in view.alerts)


def test_repayment_label_with_rising_price_is_consistent() -> None:
    """空头回补推动上涨属于一致信号，不应触发复核。"""
    inputs = OddsInputs(
        price=100.0,
        change_24h_pct=2.5,
        pricing=None,
        fuel=analyze_fuel((), price=100.0),
        flow=FlowVerdict(label="repayment", reasons=("空头付费",)),
        scenarios=ScenarioVerdict(None, None, None, ()),
    )

    view = assess_odds(inputs)

    assert not any(alert.level == "review" for alert in view.alerts)


def test_asymmetry_marks_nearer_up_side_risk(make_zone: Any) -> None:
    """上行风险更近时，不对称度必须指向 up_side_heavy。"""
    inputs = _inputs(
        make_zone,
        price=100.0,
        zones=(
            make_zone(101.0, side="short"),
            make_zone(90.0, notional_usd=400_000_000.0),
        ),
    )

    view = assess_odds(inputs)

    assert view.asymmetry == "up_side_heavy"
    assert view.up_side_distance_pct == pytest.approx(1.0)
    assert view.down_side_distance_pct == pytest.approx(10.0)


def test_asymmetry_unknown_without_zones() -> None:
    """没有燃料结构时不对称度未知，不得猜测方向。"""
    inputs = OddsInputs(
        price=100.0,
        change_24h_pct=0.0,
        pricing=None,
        fuel=analyze_fuel((), price=100.0),
        flow=None,
        scenarios=ScenarioVerdict(None, None, None, ()),
    )

    view = assess_odds(inputs)

    assert view.asymmetry == "unknown"
    assert view.up_side_distance_pct is None


def test_notes_forbid_directional_instruction(make_zone: Any) -> None:
    """第五步只做结构提示，必须自证不产生交易指令。"""
    inputs = _inputs(make_zone, price=100.0, zones=(make_zone(101.0, side="short"),))

    view = assess_odds(inputs)

    assert any("不产生任何买卖指令" in note for note in view.notes)
