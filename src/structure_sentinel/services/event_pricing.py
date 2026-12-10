"""第一步：事件定价——先问“这事市场是不是早就知道了”。

市场交易的从来不是事件本身，而是“事件与预期的差”。
"""

from __future__ import annotations

from structure_sentinel.models.analysis import PricingKind, PricingVerdict
from structure_sentinel.models.market import EventPricing
from structure_sentinel.services.thresholds import DEFAULT_THRESHOLDS, Thresholds

_REASONS_BY_KIND: dict[PricingKind, tuple[str, ...]] = {
    "priced": (
        "事件动作本身已被市场充分定价，落地时冲击趋近于零。",
        "真正的波动源是预期差：盯住点阵图/前瞻指引相对共识的偏离，而不是动作本身。",
    ),
    "partially_priced": (
        "市场对事件方向有共识、对幅度没有共识，属于部分定价。",
        "变量在于实际值偏离共识的幅度，而不是方向本身。",
    ),
    "unpriced": (
        "市场尚未对该事件形成充分定价，预期差本身就是主要波动源。",
        "此类事件落地时的冲击幅度通常显著大于已被定价的情形。",
    ),
}


def classify_event_pricing(
    event: EventPricing, thresholds: Thresholds = DEFAULT_THRESHOLDS
) -> PricingVerdict:
    """判定事件被定价的程度，并给出预期差敏感度。"""
    implied = event.market_implied_probability
    kind = _pricing_kind(implied, thresholds)
    surprise = _surprise_ratio(event)
    reasons = _REASONS_BY_KIND[kind]
    if surprise is not None:
        reasons += (
            f"实际值 {event.actual} 相对共识 {event.consensus_expected}"
            f" 偏离 {surprise:.1%}。",
        )
    return PricingVerdict(
        kind=kind,
        implied_probability=implied,
        surprise_ratio=surprise,
        reasons=reasons,
    )


def _pricing_kind(implied: float, thresholds: Thresholds) -> PricingKind:
    if implied >= thresholds.priced_probability:
        return "priced"
    if implied >= thresholds.partial_probability:
        return "partially_priced"
    return "unpriced"


def _surprise_ratio(event: EventPricing) -> float | None:
    """相对共识的绝对偏离；缺少实际值或共识为 0 时无法计算。"""
    if event.actual is None or event.consensus_expected == 0:
        return None
    return abs(event.actual - event.consensus_expected) / abs(event.consensus_expected)
