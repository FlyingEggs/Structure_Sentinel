"""第四步：情景概率的校验与基准情景判定。"""

from __future__ import annotations

import pytest

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.models.market import Scenario
from structure_sentinel.services.scenarios import evaluate_scenarios

SCENARIOS = (
    Scenario(label="hot", probability=0.28, price_low=44_000.0, price_high=47_000.0),
    Scenario(label="inline", probability=0.53, price_low=48_000.0, price_high=52_000.0),
    Scenario(label="cold", probability=0.19, price_low=52_000.0, price_high=54_000.0),
)


def test_baseline_is_most_likely_scenario() -> None:
    """基准情景取概率最大者，并输出其价格区间。"""
    verdict = evaluate_scenarios(SCENARIOS, price=48_400.0)

    assert verdict.baseline is not None
    assert verdict.baseline.label == "inline"
    assert verdict.range_low == pytest.approx(48_000.0)
    assert verdict.range_high == pytest.approx(52_000.0)


def test_dominant_baseline_claims_range_bound_market() -> None:
    """基准情景过半时，必须提示更可能是区间拉锯而非单边清算。"""
    verdict = evaluate_scenarios(SCENARIOS, price=48_400.0)

    assert any("拉锯" in note for note in verdict.notes)


def test_weak_baseline_does_not_claim_range_bound_market() -> None:
    """基准情景不足一半时不得给出区间拉锯的结论。"""
    scenarios = (
        Scenario(
            label="hot", probability=0.40, price_low=44_000.0, price_high=47_000.0
        ),
        Scenario(
            label="inline", probability=0.35, price_low=47_000.0, price_high=50_000.0
        ),
        Scenario(
            label="cold", probability=0.25, price_low=50_000.0, price_high=53_000.0
        ),
    )

    verdict = evaluate_scenarios(scenarios, price=48_400.0)

    assert verdict.baseline is not None
    assert verdict.baseline.label == "hot"
    assert not any("拉锯" in note for note in verdict.notes)


def test_price_inside_baseline_range_is_noted() -> None:
    """现价落在基准区间内时要显式标注。"""
    verdict = evaluate_scenarios(SCENARIOS, price=48_400.0)

    assert any("基准区间内" in note for note in verdict.notes)


def test_probability_sum_out_of_tolerance_raises() -> None:
    """概率总和偏离 1 超过容差属于数据错误，必须拒绝而不是自动归一化。"""
    scenarios = (
        Scenario(
            label="hot", probability=0.40, price_low=44_000.0, price_high=47_000.0
        ),
        Scenario(
            label="inline", probability=0.40, price_low=47_000.0, price_high=52_000.0
        ),
        Scenario(
            label="cold", probability=0.30, price_low=52_000.0, price_high=54_000.0
        ),
    )

    with pytest.raises(SnapshotValidationError):
        evaluate_scenarios(scenarios, price=48_400.0)


@pytest.mark.parametrize("probability", [-0.1, 1.5])
def test_probability_outside_unit_interval_raises(probability: float) -> None:
    """单个情景概率必须落在 [0, 1]。"""
    scenarios = (
        Scenario(label="hot", probability=probability, price_low=1.0, price_high=2.0),
    )

    with pytest.raises(SnapshotValidationError):
        evaluate_scenarios(scenarios, price=1.5)


def test_inverted_price_range_raises() -> None:
    """价格区间下线高于上线属于数据错误。"""
    scenarios = (
        Scenario(label="hot", probability=1.0, price_low=52_000.0, price_high=48_000.0),
    )

    with pytest.raises(SnapshotValidationError):
        evaluate_scenarios(scenarios, price=50_000.0)


def test_empty_scenarios_skips_step_with_note() -> None:
    """没有情景数据时跳过第四步，并显式说明跳过。"""
    verdict = evaluate_scenarios((), price=48_400.0)

    assert verdict.baseline is None
    assert verdict.range_low is None
    assert any("未提供情景" in note for note in verdict.notes)
