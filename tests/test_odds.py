"""第五步：赔率不对称与观察窗口告警（只提醒，不决策）。"""

from __future__ import annotations

from typing import Any

import pytest

from structure_sentinel.models.analysis import (
    FlowLabel,
    FlowVerdict,
    FuelStructure,
    OddsInputs,
    ScenarioVerdict,
    ZoneView,
)
from structure_sentinel.services.fuel_structure import analyze_fuel
from structure_sentinel.services.odds import (
    _asymmetry,
    _flow_alerts,
    _thrust_density,
    _zone_alerts,
    assess_odds,
)
from structure_sentinel.services.thresholds import DEFAULT_THRESHOLDS, Thresholds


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


def test_thrust_density_guards_against_zero_distance() -> None:
    """距离为 0 时推力密度必须返回 0，绝不能除零爆掉整个面板。"""
    zone_at_price = ZoneView(
        price=100.0,
        side="short",
        remaining_usd=500_000_000.0,
        distance_pct=0.0,
        consumed_ratio=0.0,
        top_address_share=None,
    )

    assert _thrust_density(zone_at_price) == pytest.approx(0.0)


def test_thrust_density_is_fuel_per_percent() -> None:
    """推力密度 = 剩余燃料 ÷ 距离百分比。"""
    view = ZoneView(
        price=110.0,
        side="short",
        remaining_usd=500_000_000.0,
        distance_pct=10.0,
        consumed_ratio=0.0,
        top_address_share=None,
    )

    assert _thrust_density(view) == pytest.approx(50_000_000.0)


EXACT_TOLERANCE = Thresholds(asymmetry_tolerance=0.25)


def _view(remaining_usd: float, distance_pct: float) -> ZoneView:
    """构造只用于不对称度计算的清算区视图（距离由调用方直接给定）。"""
    return ZoneView(
        price=100.0,
        side="short",
        remaining_usd=remaining_usd,
        distance_pct=distance_pct,
        consumed_ratio=0.0,
        top_address_share=None,
    )


@pytest.mark.parametrize(
    ("up", "down", "expected"),
    [
        # 单侧密度为 0：另一侧有燃料时必须给出方向，不能退回 unknown
        ((0.0, 1.0), (500.0, 10.0), "down_side_heavy"),
        ((0.0, 1.0), (10.0, 10.0), "down_side_heavy"),
        ((10.0, 10.0), (0.0, 1.0), "up_side_heavy"),
        # 两侧密度都为 0（清算区贴在现价上）才属于不可判定
        ((0.0, 0.0), (0.0, 0.0), "unknown"),
        # 完全对称，以及差异落在默认 5% 容差之内
        ((100.0, 1.0), (100.0, 1.0), "symmetric"),
        ((100.0, 1.0), (102.0, 1.0), "symmetric"),
        # 超出容差才算一侧更重
        ((150.0, 1.0), (100.0, 1.0), "up_side_heavy"),
        ((100.0, 1.0), (150.0, 1.0), "down_side_heavy"),
    ],
)
def test_asymmetry_density_matrix(
    up: tuple[float, float], down: tuple[float, float], expected: str
) -> None:
    """按“燃料 ÷ 距离”的推力密度比较两侧；单侧为零也必须给出方向。"""
    verdict = _asymmetry(_view(*up), _view(*down), DEFAULT_THRESHOLDS)

    assert verdict == expected


@pytest.mark.parametrize(
    ("up", "down", "expected"),
    [
        # 恰好等于容差边界（100 × 1.25 = 125）算对称，判定必须是严格大于
        ((125.0, 1.0), (100.0, 1.0), "symmetric"),
        ((100.0, 1.0), (125.0, 1.0), "symmetric"),
        # 越过边界立刻给出方向
        ((126.0, 1.0), (100.0, 1.0), "up_side_heavy"),
        ((100.0, 1.0), (126.0, 1.0), "down_side_heavy"),
    ],
)
def test_asymmetry_tolerance_boundary(
    up: tuple[float, float], down: tuple[float, float], expected: str
) -> None:
    """容差边界本身算对称，边界之外才算一侧更重。"""
    verdict = _asymmetry(_view(*up), _view(*down), EXACT_TOLERANCE)

    assert verdict == expected


def test_asymmetry_reads_tolerance_from_thresholds() -> None:
    """容差来自 Thresholds：默认 5% 判上行更重，放宽到 50% 后应判对称。"""
    up, down = _view(100.0, 1.0), _view(80.0, 1.0)

    assert _asymmetry(up, down, DEFAULT_THRESHOLDS) == "up_side_heavy"
    assert _asymmetry(up, down, Thresholds(asymmetry_tolerance=0.5)) == "symmetric"


def _fuel_structure(view: ZoneView) -> FuelStructure:
    """只含一个清算区视图的燃料结构，用来单独钉住观察窗口的过滤条件。"""
    return FuelStructure(
        nearest_above=view,
        nearest_below=None,
        zones=(view,),
        unconsumed_above_usd=view.remaining_usd,
        unconsumed_below_usd=0.0,
        asymmetry_ratio=None,
        notes=(),
    )


def test_zone_alerts_skips_fully_consumed_fuel() -> None:
    """剩余燃料为 0 的清算区不打开观察窗口（燃料已被耗尽）。"""
    alerts = _zone_alerts(_fuel_structure(_view(0.0, 0.5)), 100.0, DEFAULT_THRESHOLDS)

    assert alerts == ()


def test_zone_alerts_accepts_tiny_but_positive_fuel() -> None:
    """只要还剩一点燃料（哪怕不足 1 美元）都算观察窗口。"""
    alerts = _zone_alerts(_fuel_structure(_view(0.5, 0.5)), 100.0, DEFAULT_THRESHOLDS)

    assert [alert.price_level for alert in alerts] == [pytest.approx(100.0)]


def _flow_inputs(flow: FlowVerdict | None, change_24h_pct: float) -> OddsInputs:
    """构造只关心资金流向与 24 小时涨跌幅的第五步输入。"""
    return OddsInputs(
        price=100.0,
        change_24h_pct=change_24h_pct,
        pricing=None,
        fuel=analyze_fuel((), price=100.0),
        flow=flow,
        scenarios=ScenarioVerdict(None, None, None, ()),
    )


def test_flow_alerts_empty_without_flow_data() -> None:
    """快照没提供资金数据时不产生任何告警。"""
    assert _flow_alerts(_flow_inputs(None, 1.0)) == ()


def test_flow_conflict_alert_is_exact() -> None:
    """矛盾标签的告警必须带固定 trigger 与完整文案（下游按 trigger 分发）。"""
    alerts = _flow_alerts(
        _flow_inputs(FlowVerdict(label="conflict", reasons=("费率与 CVD 不符",)), 1.0)
    )

    assert len(alerts) == 1
    assert alerts[0].level == "review"
    assert alerts[0].trigger == "flow_conflict"
    assert alerts[0].message == "资金流向指标互相矛盾，请人工复核第三步结论。"
    assert alerts[0].price_level is None


@pytest.mark.parametrize(
    ("label", "label_text"),
    [("accumulation", "建仓（主动买盘）"), ("repayment", "还债（空头回补）")],
)
@pytest.mark.parametrize(
    ("change", "expect_alert"), [(-2.0, True), (0.0, True), (0.5, False), (2.5, False)]
)
def test_flow_direction_conflict_alerts(
    label: FlowLabel, label_text: str, change: float, expect_alert: bool
) -> None:
    """标签指向主动买入而价格没有上涨（含恰好 0%）才要求人工复核。"""
    alerts = _flow_alerts(
        _flow_inputs(FlowVerdict(label=label, reasons=("占位原因",)), change)
    )

    if not expect_alert:
        assert alerts == ()
        return
    assert len(alerts) == 1
    assert alerts[0].level == "review"
    assert alerts[0].trigger == "flow_direction_conflict"
    assert alerts[0].message == (
        f"{label_text}标签指向主动买入，但 24 小时价格变化 {change:+.2f}%，"
        "出现矛盾，请人工复核。"
    )
