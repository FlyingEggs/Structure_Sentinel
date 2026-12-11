"""第三步：资金流向标签（还债 / 建仓 / 矛盾待复核）。"""

from __future__ import annotations

import pytest

from structure_sentinel.models.market import FundingFlowSnapshot
from structure_sentinel.services.funding_flow import (
    SUSTAINED_INFLOW_DAYS,
    classify_flow,
)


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


def test_conflict_reason_enumerates_all_four_conditions() -> None:
    """四条判定条件必须逐条列出并与实际指标一致（防止判定被静默改坏）。"""
    funding = _funding(0.0001, 0.20, 5_000_000.0, 200_000_000.0, 1)

    text = " | ".join(classify_flow(funding).reasons)

    assert "资金费率为负（空头付费）：不满足" in text
    assert "空单爆仓占比达到阈值：不满足" in text
    assert "CVD 净流出（主动买盘未接手）：不满足" in text
    assert "ETF 连续净流入 ≥2 日：不满足" in text
    assert "请人工复核，不要用单一指标给上涨定性。" in text


def test_repayment_reason_carries_actual_metrics() -> None:
    """还债结论必须把费率、爆仓占比、CVD、ETF 的真实数值写进理由。"""
    funding = _funding(-0.0035, 0.67, -12_000_000.0, -350_000_000.0)

    text = " | ".join(classify_flow(funding).reasons)

    assert "-0.3500%" in text
    assert "67%" in text
    assert "-12,000,000" in text
    assert "-350,000,000" in text
    assert "狗停下来它就不跑了" in text


def test_accumulation_reason_carries_actual_metrics() -> None:
    """建仓结论同样必须带真实数值与连续净流入天数。"""
    funding = _funding(0.0001, 0.20, 5_000_000.0, 200_000_000.0, 2)

    text = " | ".join(classify_flow(funding).reasons)

    assert "+0.0100%" in text
    assert "20%" in text
    assert "5,000,000" in text
    assert "200,000,000" in text
    assert "连续 2 日" in text


@pytest.mark.parametrize(
    ("funding", "label"),
    [
        # CVD 只要大于 0 就算主动买盘，不必等到 1.0
        (_funding(0.0001, 0.20, 0.5, 200_000_000.0, 2), "accumulation"),
        # ETF 净流入恰好为 0 不算可持续净流入
        (_funding(0.0001, 0.20, 5_000_000.0, 0.0, 2), "conflict"),
        # ETF 净流入只要为正（不足 1 美元也算）才构成建仓
        (_funding(0.0001, 0.20, 5_000_000.0, 0.5, 2), "accumulation"),
    ],
)
def test_tiny_positive_values_still_count_as_positive(
    funding: FundingFlowSnapshot, label: str
) -> None:
    """阈值必须是严格大于 0，微小正值与 0 之间的边界不能被挪动。"""
    assert classify_flow(funding).label == label


CONFLICT_CONDITIONS = (
    "资金费率为负（空头付费）",
    "空单爆仓占比达到阈值",
    "CVD 净流出（主动买盘未接手）",
    f"ETF 连续净流入 ≥{SUSTAINED_INFLOW_DAYS} 日",
)


@pytest.mark.parametrize(
    ("funding", "flags"),
    [
        # 费率满足 + 空单爆仓满足；CVD 与 ETF 不满足
        (_funding(-0.0035, 0.70, 1_000_000.0, 0.0), (True, True, False, False)),
        # 费率与空单爆仓不满足；CVD 与 ETF 满足
        (
            _funding(0.0001, 0.20, -1_000_000.0, 200_000_000.0, 2),
            (False, False, True, True),
        ),
        # 空单爆仓与 ETF 满足；费率与 CVD 不满足
        (
            _funding(0.0001, 0.70, 5_000_000.0, 200_000_000.0, 2),
            (False, True, False, True),
        ),
    ],
)
def test_conflict_conditions_match_actual_metrics(
    funding: FundingFlowSnapshot, flags: tuple[bool, bool, bool, bool]
) -> None:
    """矛盾结论的四条判定必须与真实指标一一对应，不能恒为“不满足”。"""
    verdict = classify_flow(funding)

    assert verdict.label == "conflict"
    expected = [
        f"{name}：{'满足' if flag else '不满足'}"
        for name, flag in zip(CONFLICT_CONDITIONS, flags, strict=True)
    ]
    assert [r for r in verdict.reasons if r.split("：")[0] in CONFLICT_CONDITIONS] == (
        expected
    )
    assert verdict.reasons[-1] == "请人工复核，不要用单一指标给上涨定性。"


def test_repayment_reasons_are_exact() -> None:
    """还债理由必须逐句完整，避免结论句被改坏后仍靠关键词蒙混通过。"""
    funding = _funding(-0.0035, 0.67, -12_000_000.0, -350_000_000.0)

    assert classify_flow(funding).reasons == (
        "资金费率 -0.3500%，空头在付费维持仓位。",
        "近 24 小时爆仓中空单占 67%，上涨由空头回补推动。",
        "合约 CVD 为 -12,000,000，主动买盘并未接手；ETF 净流入 -350,000,000 美元。",
        "结论：这是还债，不是建仓。还债能量有限、会耗尽——狗停下来它就不跑了。",
    )


def test_accumulation_reasons_are_exact() -> None:
    """建仓理由同样必须逐句完整，防止“建仓”结论句被替换。"""
    funding = _funding(0.0001, 0.20, 5_000_000.0, 200_000_000.0, 2)

    assert classify_flow(funding).reasons == (
        "资金费率 +0.0100%，空头不再付费。",
        "空单爆仓占比仅 20%，上涨不是靠轧空推动。",
        "合约 CVD 转正为 5,000,000，主动买盘在接手。",
        "ETF 净流入 200,000,000 美元，且已连续 2 日为净流入。",
        "结论：这是建仓，续航取决于主动买盘是否延续。",
    )
