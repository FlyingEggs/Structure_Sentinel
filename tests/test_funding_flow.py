"""第三步：资金流向标签（还债 / 建仓 / 矛盾待复核）。"""

from __future__ import annotations

import pytest

from structure_sentinel.models.contracts import CapitalFlow
from structure_sentinel.models.market import FundingFlowSnapshot
from structure_sentinel.services.funding_flow import (
    SUSTAINED_INFLOW_DAYS,
    classify_capital_flow,
    classify_flow,
)

# 降级路径固定两句：缺失说明 + 人工复核（不含任何"已有数据"时）
DEGRADED_REASON_COUNT = 2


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
        etf_net_flow_positive_days=0,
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
        etf_net_flow_positive_days=0,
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


# —— 卡 7-2：L4 降级语义（缺数据不许硬判）——
def test_missing_short_liquidation_degrades_to_conflict() -> None:
    """免费源没有强平占比与 ETF 净流入 → 必须 conflict，并说明缺什么。"""
    funding = FundingFlowSnapshot(
        funding_rate=-0.0035,
        cvd=-12_000_000.0,
        cvd_proxy=True,
    )

    verdict = classify_flow(funding)

    assert verdict.label == "conflict"
    assert any("空单爆仓占比" in reason for reason in verdict.reasons)
    assert any("ETF 净流入" in reason for reason in verdict.reasons)


def test_degraded_reason_lists_available_facts() -> None:
    """降级时要把「有数据」的那几项如实列出（OI / 多空比 / taker 代理）。"""
    funding = FundingFlowSnapshot(
        funding_rate=0.0001,
        cvd=5_000_000.0,
        cvd_proxy=True,
        open_interest_usd=5_050_000_000.0,
        open_interest_change_pct=2.0,
        long_short_ratio=2.1766,
        taker_buy_sell_ratio=1.5,
    )

    text = " | ".join(classify_flow(funding).reasons)

    assert "合约主动买卖差（taker 代理） 5,000,000" in text
    assert "持仓量 5,050,000,000 美元（区间变化 +2.00%）" in text
    assert "多空账户比 2.18" in text
    assert "taker 买卖比 1.50" in text
    assert "请人工复核，不要用单一指标给上涨定性。" in text


def test_degraded_never_claims_no_flow() -> None:
    """降级话术里不许出现"无流入/无爆仓"这类把缺失当成 0 的表述。"""
    funding = FundingFlowSnapshot(funding_rate=0.0001)

    text = " | ".join(classify_flow(funding).reasons)

    assert "无流入" not in text
    assert "无爆仓" not in text


def test_complete_data_lists_extra_signals() -> None:
    """数据齐全时，OI / 多空比作为补充事实出现在最后（不参与结论）。"""
    funding = FundingFlowSnapshot(
        funding_rate=-0.0035,
        short_liquidation_share=0.67,
        cvd=-12_000_000.0,
        etf_net_flow_usd=-350_000_000.0,
        etf_net_flow_positive_days=0,
        open_interest_usd=5_050_000_000.0,
        long_short_ratio=2.18,
    )

    reasons = classify_flow(funding).reasons

    assert reasons[0].startswith("资金费率 -0.3500%")
    assert any("持仓量 5,050,000,000" in reason for reason in reasons)
    assert any("多空账户比 2.18" in reason for reason in reasons)


def test_empty_snapshot_is_degraded_not_silent() -> None:
    """全空快照（免费源全挂）→ conflict，且缺失说明逐字钉死。"""
    verdict = classify_flow(FundingFlowSnapshot())

    assert verdict.label == "conflict"
    assert verdict.reasons == (
        "缺 资金费率、空单爆仓占比、合约 CVD、ETF 净流入、ETF 连续净流入天数，"
        "无法判定是还债还是建仓（免费源不提供强平占比与 ETF 净流入）。",
        "请人工复核，不要用单一指标给上涨定性。",
    )


# —— 卡 7-2 变异加固：五项缺一不可（逐项 parametrize，杀「or→and」与「漏检某项」）——
COMPLETE: dict[str, object] = {
    "funding_rate": 0.0001,
    "short_liquidation_share": 0.20,
    "cvd": 5_000_000.0,
    "etf_net_flow_usd": 200_000_000.0,
    "etf_net_flow_positive_days": 2,
}


@pytest.mark.parametrize("missing", sorted(COMPLETE))
def test_each_missing_field_alone_degrades(missing: str) -> None:
    """**任意一项**缺失都必须降级（漏检任一项 = 允许在缺数据时硬判）。"""
    payload = {**COMPLETE, missing: None}

    verdict = classify_flow(FundingFlowSnapshot(**payload))  # type: ignore[arg-type]  # reason: 逐项注入 None

    assert verdict.label == "conflict"
    assert verdict.reasons[0].startswith("缺 ")


def test_degraded_reason_lists_missing_fields_in_order() -> None:
    """缺失说明按固定顺序列出（费率 → 爆仓 → CVD → ETF → 天数）。"""
    verdict = classify_flow(FundingFlowSnapshot(funding_rate=0.0001))

    assert verdict.reasons[0] == (
        "缺 空单爆仓占比、合约 CVD、ETF 净流入、ETF 连续净流入天数，"
        "无法判定是还债还是建仓（免费源不提供强平占比与 ETF 净流入）。"
    )


@pytest.mark.parametrize(
    ("facts", "expected"),
    [
        ({"funding_rate": 0.0001}, "已有数据：资金费率 +0.0100%。"),
        ({"cvd": -1234.0}, "已有数据：合约 CVD -1,234。"),
        (
            {"cvd": -1234.0, "cvd_proxy": True},
            "已有数据：合约主动买卖差（taker 代理） -1,234。",
        ),
        (
            {"open_interest_usd": 5_000_000_000.0},
            "已有数据：持仓量 5,000,000,000 美元。",
        ),
        (
            {"open_interest_usd": 5_000_000_000.0, "open_interest_change_pct": -1.5},
            "已有数据：持仓量 5,000,000,000 美元（区间变化 -1.50%）。",
        ),
        ({"long_short_ratio": 2.1766}, "已有数据：多空账户比 2.18。"),
        ({"taker_buy_sell_ratio": 0.9166}, "已有数据：taker 买卖比 0.92。"),
    ],
)
def test_each_available_fact_is_rendered(
    facts: dict[str, object], expected: str
) -> None:
    """降级时**每一项**有数据的事实都要如实列出（漏一项 = 少一条审计线索）。"""
    verdict = classify_flow(FundingFlowSnapshot(**facts))  # type: ignore[arg-type]  # reason: 逐项注入事实

    assert expected in verdict.reasons


@pytest.mark.parametrize(
    "facts",
    [
        {},
        {"funding_rate": 0.0001},
        {"cvd": 1.0},
        {"open_interest_usd": 1.0},
        {"long_short_ratio": 1.0},
        {"taker_buy_sell_ratio": 1.0},
    ],
)
def test_no_fact_is_rendered_when_absent(facts: dict[str, object]) -> None:
    """没数据的项**不许**出现「已有数据」行（严禁把缺失写成 0/空值）。"""
    verdict = classify_flow(FundingFlowSnapshot(**facts))  # type: ignore[arg-type]  # reason: 逐项注入事实

    facts_lines = [r for r in verdict.reasons if r.startswith("已有数据：")]
    assert len(facts_lines) == len(facts)


# —— 卡 8-14：degraded 标记 + 非衍生品口径（classify_capital_flow） ——————————


def test_degraded_verdict_is_flagged() -> None:
    """缺数据降级的 conflict 必须带 degraded=True（不能与「真矛盾」混为一谈）。"""
    verdict = classify_flow(FundingFlowSnapshot(funding_rate=0.0001))

    assert verdict.label == "conflict"
    assert verdict.degraded is True


@pytest.mark.parametrize(
    ("funding", "label"),
    [
        (_funding(-0.0035, 0.67, -12_000_000.0, -350_000_000.0), "repayment"),
        (_funding(0.0001, 0.20, 5_000_000.0, 200_000_000.0, 2), "accumulation"),
        (_funding(0.0001, 0.20, 5_000_000.0, 200_000_000.0, 1), "conflict"),
    ],
)
def test_classified_verdicts_are_not_degraded(
    funding: FundingFlowSnapshot, label: str
) -> None:
    """五项齐全的判定（含真矛盾）都不是降级：degraded 恒 False。"""
    verdict = classify_flow(funding)

    assert verdict.label == label
    assert verdict.degraded is False


@pytest.mark.parametrize("capital", [None, CapitalFlow()])
def test_capital_flow_without_data_is_none(capital: CapitalFlow | None) -> None:
    """没 capital 或缺数据（全默认）→ None：不给空输入造结论。"""
    assert classify_capital_flow(capital) is None


def test_capital_flow_lists_all_available_facts() -> None:
    """三个字段都有 → 缺项 + 三条事实 + 人工复核，逐字相等且恒为 conflict/degraded。"""
    verdict = classify_capital_flow(
        CapitalFlow(etf_flow=-40_800_000.0, put_call_ratio=0.628, gex_flip_level=132.5)
    )

    assert verdict is not None
    assert verdict.label == "conflict"
    assert verdict.degraded is True
    assert verdict.reasons == (
        "缺 资金费率、空单爆仓占比、合约 CVD、ETF 连续净流入天数，"
        "无法判定是还债还是建仓（非衍生品品种不提供这些指标）。",
        "已有数据：ETF 净流入 -40,800,000 美元。",
        "已有数据：Put/Call 0.63。",
        "已有数据：Gamma flip $132.50。",
        "请人工复核，不要用单一指标给上涨定性。",
    )


@pytest.mark.parametrize(
    ("capital", "expected"),
    [
        (CapitalFlow(etf_flow=1_234_568.0), "已有数据：ETF 净流入 1,234,568 美元。"),
        (CapitalFlow(put_call_ratio=0.5), "已有数据：Put/Call 0.50。"),
        (CapitalFlow(gex_flip_level=90.0), "已有数据：Gamma flip $90.00。"),
    ],
)
def test_capital_flow_lists_only_present_facts(
    capital: CapitalFlow, expected: str
) -> None:
    """只列非 None 的字段：没数据的项不出现「已有数据」行（不写 0）。"""
    verdict = classify_capital_flow(capital)

    assert verdict is not None
    facts = [reason for reason in verdict.reasons if reason.startswith("已有数据：")]
    assert facts == [expected]
