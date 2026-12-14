"""第 0 层（大趋势）：规则顺序、方向许可、降级留痕。"""

from __future__ import annotations

from dataclasses import replace

import pytest

from structure_sentinel.engine.layers.trend import evaluate_trend
from structure_sentinel.models.contracts import MacroState, PolicyStance, TrendState
from structure_sentinel.services.thresholds import DEFAULT_THRESHOLDS

BOTH = ("LONG", "SHORT")
DXY_RISE_BLOCK = MacroState(dxy=98.9, dxy_change_pct=0.7, us10y_yield=4.9)


def test_missing_macro_is_degraded_but_not_blocking() -> None:
    """缺宏观不阻断交易，但必须标记降级（否则等于悄悄放行）。"""
    result = evaluate_trend(None)

    assert result.allowed_directions == BOTH
    assert result.degraded is True
    assert result.trend == "RANGE"


def test_strong_dollar_and_high_yield_blocks_long() -> None:
    """DXY 上行 + 10Y 高于阈值 → 只允许做空。"""
    result = evaluate_trend(DXY_RISE_BLOCK)

    assert result.allowed_directions == ("SHORT",)
    assert result.trend == "DOWN"
    assert result.degraded is False


@pytest.mark.parametrize("dxy_change_pct", [None, 0.0, -0.4])
def test_dollar_not_rising_keeps_long_enabled(dxy_change_pct: float | None) -> None:
    """DXY 没上行（含缺数据）时这条规则不得触发。"""
    macro = replace(DXY_RISE_BLOCK, dxy_change_pct=dxy_change_pct)

    assert evaluate_trend(macro).allowed_directions == BOTH


@pytest.mark.parametrize("us10y_yield", [None, 4.5, 4.4])
def test_yield_at_or_below_threshold_keeps_long_enabled(
    us10y_yield: float | None,
) -> None:
    """利率必须**严格高于**阈值才压制多头（4.5 正好等于阈值不放行）。"""
    macro = replace(DXY_RISE_BLOCK, us10y_yield=us10y_yield)

    assert evaluate_trend(macro).allowed_directions == BOTH


def test_hawkish_with_weekly_down_blocks_long() -> None:
    """鹰派 + 周线向下 → 禁止做多（即使美元没动）。"""
    macro = MacroState(policy_stance="HAWKISH", weekly_trend="DOWN")

    result = evaluate_trend(macro)

    assert result.allowed_directions == ("SHORT",)
    assert result.trend == "DOWN"


def test_dovish_with_weekly_up_blocks_short() -> None:
    """鸽派 + 周线向上 → 禁止做空。"""
    macro = MacroState(policy_stance="DOVISH", weekly_trend="UP")

    result = evaluate_trend(macro)

    assert result.allowed_directions == ("LONG",)
    assert result.trend == "UP"


@pytest.mark.parametrize(
    ("stance", "weekly"),
    [("NEUTRAL", "UP"), ("HAWKISH", "UP"), ("DOVISH", "RANGE"), ("DOVISH", "DOWN")],
    ids=["weekly-up-only", "hawkish-up", "dovish-range", "dovish-down"],
)
def test_policy_rule_needs_both_conditions(
    stance: PolicyStance, weekly: TrendState
) -> None:
    """第 3 条规则必须"鸽派 **且** 周线向上"同时满足：只满足一半时不得禁空。"""
    macro = MacroState(policy_stance=stance, weekly_trend=weekly)

    assert evaluate_trend(macro).allowed_directions == BOTH


def test_conflicting_rules_block_both_directions() -> None:
    """多头与空头同时被禁 → 空元组（流水线据此 NO_TRADE，而不是猜一个）。"""
    macro = MacroState(
        dxy=98.9,
        dxy_change_pct=0.7,
        us10y_yield=4.9,
        policy_stance="DOVISH",
        weekly_trend="UP",
    )

    result = evaluate_trend(macro)

    assert result.allowed_directions == ()
    assert result.trend == "UP"
    assert result.degraded is False


@pytest.mark.parametrize(
    ("stance", "weekly", "expected"),
    [
        ("HAWKISH", "RANGE", "RANGE"),
        ("DOVISH", "RANGE", "RANGE"),
        ("NEUTRAL", "RANGE", "RANGE"),
        ("NEUTRAL", "UP", "UP"),
        ("NEUTRAL", "DOWN", "DOWN"),
        ("HAWKISH", "DOWN", "DOWN"),
        ("DOVISH", "UP", "UP"),
    ],
)
def test_trend_falls_back_to_weekly_then_to_bias(
    stance: PolicyStance, weekly: TrendState, expected: str
) -> None:
    """周线优先；周线不明时用被禁方向反推（政策立场单独不足以定趋势）。"""
    macro = MacroState(policy_stance=stance, weekly_trend=weekly)

    assert evaluate_trend(macro).trend == expected


def test_threshold_is_configurable() -> None:
    """阈值来自 ``Thresholds``，调整后规则随之变化。"""
    macro = replace(DXY_RISE_BLOCK, us10y_yield=4.7)
    stricter = replace(DEFAULT_THRESHOLDS, us10y_above=4.9)

    assert evaluate_trend(macro).allowed_directions == ("SHORT",)
    assert evaluate_trend(macro, stricter).allowed_directions == BOTH
