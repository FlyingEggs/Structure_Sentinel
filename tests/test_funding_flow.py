"""第三步：资金流向标签（还债 / 建仓 / 矛盾待复核）。"""

from __future__ import annotations

import pytest

from structure_sentinel.models.market import FundingFlowSnapshot
from structure_sentinel.services.funding_flow import classify_flow


def _funding(
    rate: float, share: float, cvd: float, etf: float, days: int = 0
) -> FundingFlowSnapshot:
    return FundingFlowSnapshot(
        funding_rate=rate,
        short_liquidation_share=share,
        cvd=cvd,
        etf_net_flow_usd=etf,
        etf_net_flow_positive_days=days,
    )


@pytest.mark.parametrize(
    ("funding", "label"),
    [
        # 空头付费 + 空单爆仓占多数 + CVD 净流出 → 空头回补（还债）
        (_funding(-0.0035, 0.67, -12_000_000.0, -350_000_000.0), "repayment"),
        (_funding(-0.0001, 0.60, 0.0, 0.0), "repayment"),
        # 费率转正 + 空单爆仓占比低 + CVD 转正 + ETF 连续两日净流入 → 主动买盘（建仓）
        (_funding(0.0001, 0.20, 5_000_000.0, 200_000_000.0, 2), "accumulation"),
        (_funding(0.0100, 0.10, 8_000_000.0, 900_000_000.0, 5), "accumulation"),
        # 其余组合一律进入人工复核
        (_funding(0.0001, 0.20, 5_000_000.0, 200_000_000.0, 1), "conflict"),
        (_funding(0.0001, 0.20, 5_000_000.0, -200_000_000.0, 3), "conflict"),
        (_funding(0.0001, 0.70, 5_000_000.0, 200_000_000.0, 3), "conflict"),
        (_funding(-0.0035, 0.50, -1_000_000.0, 0.0), "conflict"),
        (_funding(-0.0035, 0.70, 1_000_000.0, 0.0), "conflict"),
        (_funding(0.0, 0.30, 0.0, 0.0), "conflict"),
    ],
)
def test_flow_label_truth_table(funding: FundingFlowSnapshot, label: str) -> None:
    """真值表逐组校验定性标签。"""
    verdict = classify_flow(funding)

    assert verdict.label == label
    assert verdict.reasons


def test_neutral_band_boundary_is_not_repayment() -> None:
    """费率恰好落在中性带边界时不构成空头付费。"""
    funding = FundingFlowSnapshot(
        funding_rate=-0.00005,
        short_liquidation_share=0.67,
        cvd=-1_000_000.0,
        etf_net_flow_usd=0.0,
    )

    verdict = classify_flow(funding)

    assert verdict.label == "conflict"


def test_repayment_reason_mentions_repayment_nature() -> None:
    """还债标签必须解释“能量有限、会耗尽”，防止被当成建仓。"""
    funding = FundingFlowSnapshot(
        funding_rate=-0.0035,
        short_liquidation_share=0.67,
        cvd=-12_000_000.0,
        etf_net_flow_usd=-350_000_000.0,
    )

    verdict = classify_flow(funding)

    assert verdict.label == "repayment"
    assert any("还债" in reason for reason in verdict.reasons)


def test_conflict_reason_lists_failed_conditions() -> None:
    """矛盾标签必须说明哪一条不满足，方便人工复核。"""
    funding = FundingFlowSnapshot(
        funding_rate=0.0001,
        short_liquidation_share=0.20,
        cvd=5_000_000.0,
        etf_net_flow_usd=200_000_000.0,
        etf_net_flow_positive_days=1,
    )

    verdict = classify_flow(funding)

    assert verdict.label == "conflict"
    assert any("ETF" in reason for reason in verdict.reasons)
