"""第三步：资金流向验证——反弹是“还债”还是“建仓”。

还债＝空头回补，能量有限、会耗尽；建仓＝主动买盘，能量可持续。
同样是上涨，燃料不同，续航完全不同。
"""

from __future__ import annotations

from typing import Literal

from structure_sentinel.models.analysis import FlowLabel, FlowVerdict
from structure_sentinel.models.market import FundingFlowSnapshot
from structure_sentinel.services.thresholds import DEFAULT_THRESHOLDS, Thresholds

RateState = Literal["negative", "non_negative"]
CvdState = Literal["positive", "non_positive"]

SUSTAINED_INFLOW_DAYS = 2

_FLOW_TEXT: dict[FlowLabel, str] = {
    "repayment": "还债",
    "accumulation": "建仓",
    "conflict": "矛盾",
}


def classify_flow(
    funding: FundingFlowSnapshot, thresholds: Thresholds = DEFAULT_THRESHOLDS
) -> FlowVerdict:
    """按资金费率、爆仓结构、CVD、ETF 流向给出定性标签。"""
    rate_state: RateState = (
        "negative"
        if funding.funding_rate < -thresholds.funding_neutral_band
        else "non_negative"
    )
    squeeze = (
        funding.short_liquidation_share >= thresholds.squeeze_short_liquidation_share
    )
    cvd_state: CvdState = "positive" if funding.cvd > 0.0 else "non_positive"
    sustained = (
        funding.etf_net_flow_usd > 0.0
        and funding.etf_net_flow_positive_days >= SUSTAINED_INFLOW_DAYS
    )

    match (rate_state, squeeze, cvd_state, sustained):
        case ("negative", True, "non_positive", _):
            return _repayment(funding)
        case ("non_negative", False, "positive", True):
            return _accumulation(funding)
        case _:
            return _conflict(funding, rate_state, squeeze, cvd_state, sustained)


def _repayment(funding: FundingFlowSnapshot) -> FlowVerdict:
    return FlowVerdict(
        label="repayment",
        reasons=(
            f"资金费率 {funding.funding_rate:+.4%}，空头在付费维持仓位。",
            f"近 24 小时爆仓中空单占 {funding.short_liquidation_share:.0%}，"
            "上涨由空头回补推动。",
            f"合约 CVD 为 {funding.cvd:,.0f}，主动买盘并未接手；"
            f"ETF 净流入 {funding.etf_net_flow_usd:,.0f} 美元。",
            "结论：这是还债，不是建仓。还债能量有限、会耗尽——狗停下来它就不跑了。",
        ),
    )


def _accumulation(funding: FundingFlowSnapshot) -> FlowVerdict:
    return FlowVerdict(
        label="accumulation",
        reasons=(
            f"资金费率 {funding.funding_rate:+.4%}，空头不再付费。",
            f"空单爆仓占比仅 {funding.short_liquidation_share:.0%}，"
            "上涨不是靠轧空推动。",
            f"合约 CVD 转正为 {funding.cvd:,.0f}，主动买盘在接手。",
            f"ETF 净流入 {funding.etf_net_flow_usd:,.0f} 美元，"
            f"且已连续 {funding.etf_net_flow_positive_days} 日为净流入。",
            "结论：这是建仓，续航取决于主动买盘是否延续。",
        ),
    )


def _conflict(
    funding: FundingFlowSnapshot,
    rate_state: RateState,
    squeeze: bool,
    cvd_state: CvdState,
    sustained: bool,
) -> FlowVerdict:
    checks = (
        ("资金费率为负（空头付费）", rate_state == "negative"),
        ("空单爆仓占比达到阈值", squeeze),
        ("CVD 净流出（主动买盘未接手）", cvd_state == "non_positive"),
        (f"ETF 连续净流入 ≥{SUSTAINED_INFLOW_DAYS} 日", sustained),
    )
    reasons = [
        f"资金流向指标无法拼出统一结论（费率 {funding.funding_rate:+.4%}、"
        f"空单爆仓 {funding.short_liquidation_share:.0%}、CVD {funding.cvd:,.0f}、"
        f"ETF 净流入 {funding.etf_net_flow_usd:,.0f}）。"
    ]
    reasons.extend(f"{name}：{'满足' if ok else '不满足'}" for name, ok in checks)
    reasons.append("请人工复核，不要用单一指标给上涨定性。")
    return FlowVerdict(label="conflict", reasons=tuple(reasons))
