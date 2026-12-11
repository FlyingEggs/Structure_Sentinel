"""跨层纯规则：杠杆裁决与数据质量闸门（单一实现点）。

为什么放在 ``services`` 而不是适配层：``engine`` 允许依赖 ``services``，
但**绝不允许**依赖适配层（铁律 2 + import-linter 契约）。适配层只做 re-export，
这样调用方（pipeline / 未来 execution）拿到的仍是同一个实现。
"""

from __future__ import annotations

from structure_sentinel.models.contracts import (
    DataQuality,
    InstrumentParams,
    TradingConstraints,
)


def effective_leverage_cap(
    params: InstrumentParams, constraints: TradingConstraints
) -> float:
    """杠杆唯一裁决点：品种风控上限与市场允许上限取更严者。"""
    return min(params.max_leverage, constraints.leverage_cap)


def quality_gate(
    quality: DataQuality, *, max_staleness_s: float, min_completeness: float
) -> bool:
    """数据质量闸门：新鲜度与完整度都是闭区间，任一不达标即拒绝。"""
    return (
        quality.staleness_seconds <= max_staleness_s
        and quality.completeness >= min_completeness
    )
