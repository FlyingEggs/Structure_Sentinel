"""第三步：资金流向验证——反弹是“还债”还是“建仓”。

还债＝空头回补，能量有限、会耗尽；建仓＝主动买盘，能量可持续。
同样是上涨，燃料不同，续航完全不同。

卡 7-2：免费源拿不到「强平占比」与「ETF 净流入」。缺任何一项都不许硬判——
统一降级成 ``conflict``（"缺 X，无法定性"），宁可让人复核，也不拿 0 冒充"无流入"。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from structure_sentinel.models.analysis import FlowLabel, FlowVerdict
from structure_sentinel.models.contracts import CapitalFlow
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

# 判定必需的五项（缺一项就只能 conflict）
_REQUIRED: tuple[tuple[str, str], ...] = (
    ("funding_rate", "资金费率"),
    ("short_liquidation_share", "空单爆仓占比"),
    ("cvd", "合约 CVD"),
    ("etf_net_flow_usd", "ETF 净流入"),
    ("etf_net_flow_positive_days", "ETF 连续净流入天数"),
)


@dataclass(frozen=True, slots=True)
class _Inputs:
    """五项判定输入都齐了之后才构造（类型上强制非 Optional）。"""

    funding_rate: float
    short_liquidation_share: float
    cvd: float
    etf_net_flow_usd: float
    etf_net_flow_positive_days: int


@dataclass(frozen=True, slots=True)
class _Checks:
    """四条判据的中间结果（打包传递，避免长参数列表）。"""

    rate_state: RateState
    squeeze: bool
    cvd_state: CvdState
    sustained: bool


def classify_flow(
    funding: FundingFlowSnapshot, thresholds: Thresholds = DEFAULT_THRESHOLDS
) -> FlowVerdict:
    """按资金费率、爆仓结构、CVD、ETF 流向给出定性标签；缺数据降级为 conflict。"""
    inputs = _decode(funding)
    if inputs is None:
        return _degraded(funding)
    return _classify(funding, inputs, thresholds)


def classify_capital_flow(capital: CapitalFlow | None) -> FlowVerdict | None:
    """非衍生品口径的 L4 输入（卡 8-14）：只出「缺项 + 已有事实」，不判还债/建仓。

    股票/金属/商品没有资金费率、爆仓占比、合约 CVD 与 ETF 连续净流入天数 ⇒ 恒出
    ``conflict`` 且 ``degraded=True``（不触发 review 告警）；``capital`` 为 ``None``
    或全默认（= 没数据）时返回 ``None`` —— 缺数据不造结论。
    """
    if capital is None or capital == CapitalFlow():
        return None
    reasons = [
        "缺 资金费率、空单爆仓占比、合约 CVD、ETF 连续净流入天数，"
        "无法判定是还债还是建仓（非衍生品品种不提供这些指标）。",
    ]
    reasons.extend(f"已有数据：{fact}。" for fact in _capital_facts(capital))
    reasons.append("请人工复核，不要用单一指标给上涨定性。")
    return FlowVerdict(label="conflict", reasons=tuple(reasons), degraded=True)


def _decode(funding: FundingFlowSnapshot) -> _Inputs | None:
    """五项齐全才返回；任一缺失返回 None（调用方降级，不做默认值填充）。"""
    rate = funding.funding_rate
    share = funding.short_liquidation_share
    cvd = funding.cvd
    etf = funding.etf_net_flow_usd
    days = funding.etf_net_flow_positive_days
    if rate is None or share is None or cvd is None or etf is None or days is None:
        return None
    return _Inputs(
        funding_rate=rate,
        short_liquidation_share=share,
        cvd=cvd,
        etf_net_flow_usd=etf,
        etf_net_flow_positive_days=days,
    )


def _missing(funding: FundingFlowSnapshot) -> tuple[str, ...]:
    """按人话列出缺了哪几项（用于降级说明）。"""
    return tuple(label for name, label in _REQUIRED if getattr(funding, name) is None)


def _classify(
    funding: FundingFlowSnapshot, inputs: _Inputs, thresholds: Thresholds
) -> FlowVerdict:
    checks = _Checks(
        rate_state=(
            "negative"
            if inputs.funding_rate < -thresholds.funding_neutral_band
            else "non_negative"
        ),
        squeeze=(
            inputs.short_liquidation_share >= thresholds.squeeze_short_liquidation_share
        ),
        cvd_state="positive" if inputs.cvd > 0.0 else "non_positive",
        sustained=(
            inputs.etf_net_flow_usd > 0.0
            and inputs.etf_net_flow_positive_days >= SUSTAINED_INFLOW_DAYS
        ),
    )

    match (checks.rate_state, checks.squeeze, checks.cvd_state, checks.sustained):
        case ("negative", True, "non_positive", _):
            return _repayment(inputs, funding)
        case ("non_negative", False, "positive", True):
            return _accumulation(inputs, funding)
        case _:
            return _conflict(funding, inputs, checks)


def _repayment(inputs: _Inputs, funding: FundingFlowSnapshot) -> FlowVerdict:
    return FlowVerdict(
        label="repayment",
        reasons=(
            f"资金费率 {inputs.funding_rate:+.4%}，空头在付费维持仓位。",
            f"近 24 小时爆仓中空单占 {inputs.short_liquidation_share:.0%}，"
            "上涨由空头回补推动。",
            f"合约 CVD 为 {inputs.cvd:,.0f}，主动买盘并未接手；"
            f"ETF 净流入 {inputs.etf_net_flow_usd:,.0f} 美元。",
            "结论：这是还债，不是建仓。还债能量有限、会耗尽——狗停下来它就不跑了。",
            *_extra_facts(funding),
        ),
    )


def _accumulation(inputs: _Inputs, funding: FundingFlowSnapshot) -> FlowVerdict:
    return FlowVerdict(
        label="accumulation",
        reasons=(
            f"资金费率 {inputs.funding_rate:+.4%}，空头不再付费。",
            f"空单爆仓占比仅 {inputs.short_liquidation_share:.0%}，"
            "上涨不是靠轧空推动。",
            f"合约 CVD 转正为 {inputs.cvd:,.0f}，主动买盘在接手。",
            f"ETF 净流入 {inputs.etf_net_flow_usd:,.0f} 美元，"
            f"且已连续 {inputs.etf_net_flow_positive_days} 日为净流入。",
            "结论：这是建仓，续航取决于主动买盘是否延续。",
            *_extra_facts(funding),
        ),
    )


def _conflict(
    funding: FundingFlowSnapshot, inputs: _Inputs, checks: _Checks
) -> FlowVerdict:
    conditions = (
        ("资金费率为负（空头付费）", checks.rate_state == "negative"),
        ("空单爆仓占比达到阈值", checks.squeeze),
        ("CVD 净流出（主动买盘未接手）", checks.cvd_state == "non_positive"),
        (f"ETF 连续净流入 ≥{SUSTAINED_INFLOW_DAYS} 日", checks.sustained),
    )
    reasons = [
        f"资金流向指标无法拼出统一结论（费率 {inputs.funding_rate:+.4%}、"
        f"空单爆仓 {inputs.short_liquidation_share:.0%}、CVD {inputs.cvd:,.0f}、"
        f"ETF 净流入 {inputs.etf_net_flow_usd:,.0f}）。"
    ]
    reasons.extend(f"{name}：{'满足' if ok else '不满足'}" for name, ok in conditions)
    reasons.append("请人工复核，不要用单一指标给上涨定性。")
    reasons.extend(_extra_facts(funding))
    return FlowVerdict(label="conflict", reasons=tuple(reasons))


def _degraded(funding: FundingFlowSnapshot) -> FlowVerdict:
    """缺数据：明确说出缺什么，绝不硬判成还债/建仓。"""
    missing = "、".join(_missing(funding))
    reasons = [
        f"缺 {missing}，无法判定是还债还是建仓（免费源不提供强平占比与 ETF 净流入）。",
    ]
    reasons.extend(_available_facts(funding))
    reasons.append("请人工复核，不要用单一指标给上涨定性。")
    return FlowVerdict(label="conflict", reasons=tuple(reasons), degraded=True)


def _available_facts(funding: FundingFlowSnapshot) -> tuple[str, ...]:
    """把「有数据」的那几项如实列出（缺的不列，不写 0）。"""
    bare: list[str] = []
    if funding.funding_rate is not None:
        bare.append(f"资金费率 {funding.funding_rate:+.4%}")
    if funding.cvd is not None:
        label = "合约主动买卖差（taker 代理）" if funding.cvd_proxy else "合约 CVD"
        bare.append(f"{label} {funding.cvd:,.0f}")
    bare.extend(_extra_raw(funding))
    return tuple(f"已有数据：{fact}。" for fact in bare)


def _extra_facts(funding: FundingFlowSnapshot) -> tuple[str, ...]:
    """完整判定时追加的**额外信号**（OI / 多空比 / taker 买卖比），已带前缀。

    只列费率与 CVD 之外的东西：那两项已写进结论句，重复列会让理由变噪音。
    """
    return tuple(f"已有数据：{fact}。" for fact in _extra_raw(funding))


def _extra_raw(funding: FundingFlowSnapshot) -> tuple[str, ...]:
    """额外信号的**裸文案**（不加前缀，由调用方统一加，避免前缀重复）。"""
    facts: list[str] = []
    if funding.open_interest_usd is not None:
        text = f"持仓量 {funding.open_interest_usd:,.0f} 美元"
        if funding.open_interest_change_pct is not None:
            text += f"（区间变化 {funding.open_interest_change_pct:+.2f}%）"
        facts.append(text)
    if funding.long_short_ratio is not None:
        facts.append(f"多空账户比 {funding.long_short_ratio:.2f}")
    if funding.taker_buy_sell_ratio is not None:
        facts.append(f"taker 买卖比 {funding.taker_buy_sell_ratio:.2f}")
    return tuple(facts)


def _capital_facts(capital: CapitalFlow) -> tuple[str, ...]:
    """非衍生品口径能拿到的「已有数据」（只列非 None 字段，缺失不写 0）。"""
    facts: list[str] = []
    if capital.etf_flow is not None:
        facts.append(f"ETF 净流入 {capital.etf_flow:,.0f} 美元")
    if capital.put_call_ratio is not None:
        facts.append(f"Put/Call {capital.put_call_ratio:.2f}")
    if capital.gex_flip_level is not None:
        facts.append(f"Gamma flip ${capital.gex_flip_level:,.2f}")
    return tuple(facts)
