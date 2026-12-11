"""第一步：事件定价的判定边界与预期差计算。"""

from __future__ import annotations

import pytest

from structure_sentinel.models.market import EventPricing
from structure_sentinel.services.event_pricing import classify_event_pricing


@pytest.mark.parametrize(
    ("implied", "expected_kind"),
    [
        (1.00, "priced"),
        (0.94, "priced"),
        (0.90, "priced"),
        (0.89, "partially_priced"),
        (0.60, "partially_priced"),
        (0.59, "unpriced"),
        (0.05, "unpriced"),
    ],
)
def test_pricing_kind_boundaries(implied: float, expected_kind: str) -> None:
    """隐含概率落在不同区间时给出对应的定价结论。"""
    event = EventPricing(
        event="FOMC",
        consensus_expected=0.25,
        market_implied_probability=implied,
    )

    verdict = classify_event_pricing(event)

    assert verdict.kind == expected_kind
    assert verdict.implied_probability == implied
    assert verdict.reasons


def test_priced_event_points_to_forward_guidance() -> None:
    """已被定价的事件，结论必须把注意力导向前瞻指引而非动作本身。"""
    event = EventPricing(
        event="加息25bp",
        consensus_expected=0.25,
        market_implied_probability=0.96,
    )

    verdict = classify_event_pricing(event)

    assert verdict.kind == "priced"
    assert any("点阵图" in reason for reason in verdict.reasons)


def test_surprise_ratio_uses_absolute_deviation() -> None:
    """实际值偏离共识的幅度按绝对值折算。"""
    event = EventPricing(
        event="CPI",
        consensus_expected=0.2,
        market_implied_probability=0.94,
        actual=0.3,
    )

    verdict = classify_event_pricing(event)

    assert verdict.surprise_ratio == pytest.approx(0.5)


@pytest.mark.parametrize(
    ("actual", "expected_surprise"),
    [(0.2, 0.0), (0.1, 0.5)],
)
def test_surprise_ratio_boundaries(actual: float, expected_surprise: float) -> None:
    """符合共识时偏离为 0，偏冷同样计入偏离。"""
    event = EventPricing(
        event="CPI",
        consensus_expected=0.2,
        market_implied_probability=0.5,
        actual=actual,
    )

    verdict = classify_event_pricing(event)

    assert verdict.surprise_ratio == pytest.approx(expected_surprise)


def test_missing_actual_yields_no_surprise() -> None:
    """数据未公布时不做偏离推断，也不得伪造数字。"""
    event = EventPricing(
        event="CPI",
        consensus_expected=0.2,
        market_implied_probability=0.5,
    )

    verdict = classify_event_pricing(event)

    assert verdict.surprise_ratio is None


def test_zero_consensus_does_not_divide_by_zero() -> None:
    """共识为 0 时无法计算相对偏离，返回 None 而不是抛异常。"""
    event = EventPricing(
        event="非农",
        consensus_expected=0.0,
        market_implied_probability=0.5,
        actual=0.1,
    )

    verdict = classify_event_pricing(event)

    assert verdict.surprise_ratio is None


def test_surprise_note_is_appended_after_kind_reasons() -> None:
    """有实际值时只在原有定价理由之后追偏离说明，不能把定价理由整体丢掉。"""
    event = EventPricing(
        event="CPI",
        consensus_expected=0.2,
        market_implied_probability=0.94,
        actual=0.3,
    )

    verdict = classify_event_pricing(event)

    assert verdict.reasons == (
        "事件动作本身已被市场充分定价，落地时冲击趋近于零。",
        "真正的波动源是预期差：盯住点阵图/前瞻指引相对共识的偏离，而不是动作本身。",
        "实际值 0.3 相对共识 0.2 偏离 50.0%。",
    )
