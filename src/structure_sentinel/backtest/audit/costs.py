"""成本闸门：成本声明了没有？核验过没有？

三态，**绝不默认干净**：
- ``VERIFIED``：声明过且有核验依据（``verified_against``）；
- ``DECLARED``：只声明、没核验 → P2 提醒（不判死，但要出现在报表里）；
- ``NOT VERIFIED``：连声明都没有 → P1（不能算通过）。
"""

from __future__ import annotations

from structure_sentinel.backtest.audit.types import SectionResult, issue
from structure_sentinel.models.contracts import CostModel


def check_costs(
    model: CostModel, *, verified_against: str | None = None
) -> SectionResult:
    """按声明与核验证据给出三态结论。"""
    metrics = {
        "spread_bps": model.spread_bps,
        "slippage_bps": model.slippage_bps,
        "commission_bps": model.commission_bps,
        "financing_bps_per_day": model.financing_bps_per_day,
    }
    if model.declared and verified_against:
        return SectionResult(
            name="costs",
            verdict="VERIFIED",
            metrics=metrics,
            warnings=(f"成本已按 {verified_against} 核验",),
        )
    if model.declared:
        return SectionResult(
            name="costs",
            verdict="DECLARED",
            metrics=metrics,
            issues=(
                issue(
                    "COSTS_DECLARED_ONLY",
                    "P2",
                    "成本已声明但未与真实成交核对，仍可能低估",
                ),
            ),
        )
    return SectionResult(
        name="costs",
        verdict="NOT VERIFIED",
        metrics=metrics,
        issues=(
            issue(
                "COSTS_NOT_VERIFIED",
                "P1",
                "成本未声明：零成本不等于零摩擦，结论不可信",
            ),
        ),
        assessed=False,
    )
