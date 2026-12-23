"""卡 9-40：`services/evidence.py` —— 证据折扣的评级矩阵（纯函数）。"""

from __future__ import annotations

import pytest

from structure_sentinel.services import evidence as ev


def test_grade_high_when_all_critical_layers_present() -> None:
    graded = ev.grade(l4_present=True, l36_present=True, l3_proxy=False)

    assert (graded.rating, graded.factor, graded.coverage) == (ev.EVIDENCE_HIGH, 1.0, 3)
    assert graded.missing == ()
    assert graded.proxy_l3 is False
    assert graded.abstain is False
    assert graded.label == "factor=1.00|HIGH"


def test_grade_medium_when_one_layer_missing() -> None:
    graded = ev.grade(l4_present=False, l36_present=True, l3_proxy=False)

    assert (graded.rating, graded.factor, graded.coverage) == (
        ev.EVIDENCE_MEDIUM,
        0.70,
        2,
    )
    assert graded.missing == (ev.LABEL_L4,)
    assert graded.abstain is False


def test_grade_low_when_two_layers_missing_or_proxy() -> None:
    two_missing = ev.grade(l4_present=False, l36_present=False, l3_proxy=False)
    proxy_only = ev.grade(l4_present=True, l36_present=True, l3_proxy=True)

    assert (two_missing.rating, two_missing.factor) == (ev.EVIDENCE_LOW, 0.45)
    assert two_missing.missing == (ev.LABEL_L4, ev.LABEL_L36)
    assert (proxy_only.rating, proxy_only.proxy_l3) == (ev.EVIDENCE_LOW, True)
    assert proxy_only.missing == (ev.LABEL_L3_PROXY,)
    assert proxy_only.abstain is False


def test_grade_speculative_when_l4_missing_and_l3_proxy() -> None:
    graded = ev.grade(l4_present=False, l36_present=False, l3_proxy=True)

    assert (graded.rating, graded.factor, graded.coverage) == (
        ev.EVIDENCE_SPECULATIVE,
        0.30,
        0,
    )
    assert graded.missing == (ev.LABEL_L4, ev.LABEL_L36, ev.LABEL_L3_PROXY)
    assert graded.abstain is True
    assert graded.label == "factor=0.30|SPECULATIVE"


@pytest.mark.parametrize(
    ("rating", "factor"),
    [
        (ev.EVIDENCE_HIGH, 1.0),
        (ev.EVIDENCE_MEDIUM, 0.70),
        (ev.EVIDENCE_LOW, 0.45),
        (ev.EVIDENCE_SPECULATIVE, 0.30),
    ],
)
def test_factor_table_is_pinned(rating: str, factor: float) -> None:
    """折扣因子表（暂定常量）逐档钉住；改数值必须改测试。"""
    assert ev.EVIDENCE_FACTORS[rating] == pytest.approx(factor)
    assert rating in ev.EVIDENCE_RATINGS


def test_abstain_threshold_is_speculative_only() -> None:
    """卡 9-40 D4：弃权只在 SPECULATIVE 档（LOW 档仍允许 TRADE，只打折）。"""
    assert (
        pytest.approx(ev.EVIDENCE_FACTORS[ev.EVIDENCE_SPECULATIVE])
        == ev.EVIDENCE_ABSTAIN_MAX_FACTOR
    )
