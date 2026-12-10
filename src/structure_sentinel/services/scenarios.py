"""第四步：情景概率推演——把“可能发生的事”标上数字。

概率来自机构共识集中度、博彩赔率、历史频率的综合估算，
系统只做一致性校验与呈现，主观权重仍然由人设定。
"""

from __future__ import annotations

from collections.abc import Sequence

from structure_sentinel.models.analysis import ScenarioVerdict
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.models.market import Scenario
from structure_sentinel.services.thresholds import DEFAULT_THRESHOLDS, Thresholds

PROBABILITY_MIN = 0.0
PROBABILITY_MAX = 1.0

_LABEL_TEXT = {"hot": "偏热", "inline": "符合", "cold": "偏冷"}
_SKIPPED_NOTE = "快照未提供情景概率，第四步已跳过（不猜、不补）。"
_ESTIMATE_NOTE = (
    "概率是估算区间而非精确预报：用它比较情景的相对可能性，不是当成天气预报。"
)


def evaluate_scenarios(
    scenarios: Sequence[Scenario],
    price: float,
    thresholds: Thresholds = DEFAULT_THRESHOLDS,
) -> ScenarioVerdict:
    """校验情景概率一致性，并标出基准情景。"""
    if not scenarios:
        return ScenarioVerdict(
            baseline=None, range_low=None, range_high=None, notes=(_SKIPPED_NOTE,)
        )

    _validate(scenarios, thresholds)
    baseline = max(scenarios, key=lambda scenario: scenario.probability)
    notes = [
        f"{_ESTIMATE_NOTE}基准情景为「{_LABEL_TEXT[baseline.label]}」，"
        f"概率约 {baseline.probability:.0%}。"
    ]
    if baseline.probability >= thresholds.baseline_probability:
        notes.append(
            "基准情景过半：单边清算行情不易出现，价格更可能在 "
            f"${baseline.price_low:,.0f}–${baseline.price_high:,.0f} 之间拉锯。"
        )
    if baseline.price_low <= price <= baseline.price_high:
        notes.append(f"现价 ${price:,.0f} 位于基准区间内。")

    return ScenarioVerdict(
        baseline=baseline,
        range_low=baseline.price_low,
        range_high=baseline.price_high,
        notes=tuple(notes),
    )


def _validate(scenarios: Sequence[Scenario], thresholds: Thresholds) -> None:
    total = 0.0
    for index, scenario in enumerate(scenarios):
        if not PROBABILITY_MIN <= scenario.probability <= PROBABILITY_MAX:
            raise SnapshotValidationError(
                f"scenarios[{index}].probability",
                f"概率必须位于 [0, 1]，实际为 {scenario.probability}",
            )
        if scenario.price_low > scenario.price_high:
            raise SnapshotValidationError(
                f"scenarios[{index}]",
                "价格区间下线不能高于上线",
            )
        total += scenario.probability

    if abs(total - 1.0) > thresholds.probability_sum_tolerance:
        raise SnapshotValidationError(
            "scenarios",
            "概率总和必须接近 1（容差 "
            f"{thresholds.probability_sum_tolerance}），实际为 {total:.4f}",
        )
