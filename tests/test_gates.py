"""跨层纯规则（services.gates）的边界：杠杆裁决与数据质量闸门。"""

from __future__ import annotations

from dataclasses import replace

import pytest

from structure_sentinel.models.contracts import DataQuality
from structure_sentinel.services.adapters.btc import BTC_CONSTRAINTS, BTC_PARAMS
from structure_sentinel.services.gates import effective_leverage_cap, quality_gate

STALENESS_LIMIT = 60.0
COMPLETENESS_FLOOR = 0.80


@pytest.mark.parametrize(
    ("staleness", "completeness", "expected"),
    [
        (0.0, 1.0, True),
        (STALENESS_LIMIT, COMPLETENESS_FLOOR, True),
        (STALENESS_LIMIT, COMPLETENESS_FLOOR - 0.001, False),
        (STALENESS_LIMIT + 0.001, 1.0, False),
    ],
)
def test_quality_gate_boundaries(
    staleness: float, completeness: float, expected: bool
) -> None:
    """新鲜度与完整度都是闭区间：等于边界放行，越界拒绝。"""
    quality = DataQuality(
        sources=("probe",), staleness_seconds=staleness, completeness=completeness
    )

    assert (
        quality_gate(
            quality,
            max_staleness_s=STALENESS_LIMIT,
            min_completeness=COMPLETENESS_FLOOR,
        )
        is expected
    )


@pytest.mark.parametrize(
    ("params_cap", "market_cap", "expected"),
    [(3.0, 2.0, 2.0), (2.0, 3.0, 2.0)],
)
def test_leverage_takes_stricter_side(
    params_cap: float, market_cap: float, expected: float
) -> None:
    """杠杆永远取更严的一侧，任何一边都不能被忽略。"""
    params = replace(BTC_PARAMS, max_leverage=params_cap)
    constraints = replace(BTC_CONSTRAINTS, leverage_cap=market_cap)

    assert effective_leverage_cap(params, constraints) == pytest.approx(expected)
