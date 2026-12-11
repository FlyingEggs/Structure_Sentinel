"""第四步：情景概率的校验与基准情景判定。"""

from __future__ import annotations

import pytest

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.models.market import Scenario
from structure_sentinel.services.scenarios import evaluate_scenarios
from structure_sentinel.services.thresholds import Thresholds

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


def test_notes_are_exact_for_golden_scenarios() -> None:
    """情景结论必须逐句精确，包含基准概率与区间数字。"""
    verdict = evaluate_scenarios(SCENARIOS, price=48_400.0)

    assert verdict.notes == (
        "概率是估算区间而非精确预报：用它比较情景的相对可能性，不是当成天气预报。"
        "基准情景为「符合」，概率约 53%。",
        "基准情景过半：单边清算行情不易出现，价格更可能在 $48,000–$52,000 之间拉锯。",
        "现价 $48,400 位于基准区间内。",
    )


def _pair(probability: float) -> tuple[Scenario, ...]:
    """构造两个情景且概率总和恰好为 1，用来验证区间端点。"""
    return (
        Scenario(
            label="hot",
            probability=probability,
            price_low=44_000.0,
            price_high=47_000.0,
        ),
        Scenario(
            label="inline",
            probability=1.0 - probability,
            price_low=48_000.0,
            price_high=52_000.0,
        ),
    )


@pytest.mark.parametrize("probability", [0.0, 1.0])
def test_probability_bounds_are_inclusive(probability: float) -> None:
    """概率端点 0 与 1 都是合法取值，不能把闭区间写成开区间。"""
    verdict = evaluate_scenarios(_pair(probability), price=48_400.0)

    assert verdict.baseline is not None


def test_equal_range_bounds_are_allowed() -> None:
    """价格区间上下线相等（单一价位情景）不违规，只有下限更高才报错。"""
    scenarios = (
        Scenario(label="hot", probability=1.0, price_low=50_000.0, price_high=50_000.0),
    )

    verdict = evaluate_scenarios(scenarios, price=50_000.0)

    assert verdict.range_low == pytest.approx(50_000.0)
    assert verdict.range_high == pytest.approx(50_000.0)


def test_baseline_probability_at_threshold_claims_range_bound_market() -> None:
    """基准概率恰好等于阈值（50%）也要给出区间拉锯结论。"""
    scenarios = (
        Scenario(
            label="hot", probability=0.30, price_low=44_000.0, price_high=47_000.0
        ),
        Scenario(
            label="inline", probability=0.50, price_low=48_000.0, price_high=52_000.0
        ),
        Scenario(
            label="cold", probability=0.20, price_low=52_000.0, price_high=54_000.0
        ),
    )

    verdict = evaluate_scenarios(scenarios, price=48_400.0)

    assert any("拉锯" in note for note in verdict.notes)


@pytest.mark.parametrize("price", [48_000.0, 52_000.0])
def test_price_on_range_boundary_counts_as_inside(price: float) -> None:
    """区间端点算“位于基准区间内”（闭区间）。"""
    verdict = evaluate_scenarios(SCENARIOS, price=price)

    assert f"现价 ${price:,.0f} 位于基准区间内。" in verdict.notes


def test_probability_sum_tolerance_boundary_is_allowed() -> None:
    """概率总和恰好等于容差边界不报错（容差是闭区间）。"""
    scenarios = (
        Scenario(label="hot", probability=0.5, price_low=44_000.0, price_high=47_000.0),
        Scenario(
            label="inline", probability=0.5, price_low=47_000.0, price_high=50_000.0
        ),
        Scenario(
            label="cold", probability=0.25, price_low=50_000.0, price_high=53_000.0
        ),
    )

    verdict = evaluate_scenarios(
        scenarios,
        price=48_400.0,
        thresholds=Thresholds(probability_sum_tolerance=0.25),
    )

    assert verdict.baseline is not None


def test_probability_error_reports_exact_field_and_detail() -> None:
    """概率越界必须报出精确字段路径与原因，方便定位快照里写错的那一条。"""
    scenarios = (
        Scenario(label="hot", probability=1.5, price_low=44_000.0, price_high=47_000.0),
    )

    with pytest.raises(SnapshotValidationError) as error:
        evaluate_scenarios(scenarios, price=48_400.0)

    assert error.value.field == "scenarios[0].probability"
    assert error.value.detail == "概率必须位于 [0, 1]，实际为 1.5"


def test_price_range_error_reports_exact_field_and_detail() -> None:
    """区间倒挂必须报出精确字段路径与原因。"""
    scenarios = (
        Scenario(label="hot", probability=1.0, price_low=52_000.0, price_high=48_000.0),
    )

    with pytest.raises(SnapshotValidationError) as error:
        evaluate_scenarios(scenarios, price=50_000.0)

    assert error.value.field == "scenarios[0]"
    assert error.value.detail == "价格区间下线不能高于上线"


def test_probability_sum_error_reports_exact_field_and_detail() -> None:
    """概率总和越界必须报出精确字段路径与实际总和。"""
    scenarios = (
        Scenario(label="hot", probability=0.5, price_low=44_000.0, price_high=47_000.0),
        Scenario(
            label="inline", probability=0.5, price_low=48_000.0, price_high=52_000.0
        ),
        Scenario(
            label="cold", probability=0.25, price_low=52_000.0, price_high=54_000.0
        ),
    )

    with pytest.raises(SnapshotValidationError) as error:
        evaluate_scenarios(scenarios, price=48_400.0)

    assert error.value.field == "scenarios"
    assert error.value.detail == "概率总和必须接近 1（容差 0.02），实际为 1.2500"
