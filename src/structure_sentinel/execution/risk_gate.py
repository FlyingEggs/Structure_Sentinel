"""风控闸门：唯一决定「计划能不能变成指令」的地方。

顺序即优先级：合规 → 节前 → 时段 → 杠杆 → 单笔风险 → 黑天鹅 → 大仓位人工确认。
只做缩减与放行，永不放大仓位；返回不可变 ``GateResult``（原始结论 + 调整副本）。
"""

from __future__ import annotations

from dataclasses import replace

from structure_sentinel.models.contracts import (
    GateContext,
    GateResult,
    InstrumentParams,
    TradePlan,
)
from structure_sentinel.services.gates import effective_leverage_cap

COMPLIANCE_NOT_FILED = "COMPLIANCE_NOT_FILED"
PAPER_BYPASS_COMPLIANCE = "PAPER_BYPASS_COMPLIANCE"
HOLIDAY_EVE = "HOLIDAY_EVE"
OUTSIDE_TRADING_HOURS = "OUTSIDE_TRADING_HOURS"
LEVERAGE_CAPPED = "LEVERAGE_CAPPED"
RISK_CAPPED = "RISK_CAPPED"
BLACKOUT_WINDOW = "BLACKOUT_WINDOW"
LARGE_POSITION = "LARGE_POSITION"
APPROVED = "APPROVED"

BLACKOUT_MULTIPLIER = 0.5
LARGE_POSITION_PCT = 0.05


def evaluate_gate(plan: TradePlan, context: GateContext) -> GateResult:
    """按优先级逐道过闸；任一硬约束不满足即拒绝。"""
    if (
        context.constraints.compliance_status == "REPORT_REQUIRED"
        and not context.params.programmatic_report_filed
    ):
        if context.live:
            return _reject(COMPLIANCE_NOT_FILED)
        bypassed = PAPER_BYPASS_COMPLIANCE
    else:
        bypassed = APPROVED

    if context.constraints.is_holiday_eve:
        return _reject(HOLIDAY_EVE)
    if not context.session.is_open:
        return _reject(OUTSIDE_TRADING_HOURS)

    return _apply_limits(plan, context=context, reason=bypassed)


def _apply_limits(plan: TradePlan, *, context: GateContext, reason: str) -> GateResult:
    """杠杆与仓位两道软约束：只缩不放，黑天鹅再打对折。"""
    adjusted = plan
    cap = effective_leverage_cap(context.params, context.constraints)
    if adjusted.leverage is not None and adjusted.leverage > cap:
        adjusted = replace(adjusted, leverage=cap)
        reason = LEVERAGE_CAPPED

    size = _risk_adjusted_size(adjusted, context.params)
    if size != adjusted.position_size_pct:
        adjusted = replace(adjusted, position_size_pct=size)
        reason = RISK_CAPPED

    if size is None:
        return GateResult(status="APPROVE", reason=reason, adjusted_plan=adjusted)

    if context.blackout:
        shrunk = replace(adjusted, position_size_pct=size * BLACKOUT_MULTIPLIER)
        return GateResult(
            status="NEED_CONFIRM", reason=BLACKOUT_WINDOW, adjusted_plan=shrunk
        )
    if size > LARGE_POSITION_PCT:
        return GateResult(
            status="NEED_CONFIRM", reason=LARGE_POSITION, adjusted_plan=adjusted
        )
    return GateResult(status="APPROVE", reason=reason, adjusted_plan=adjusted)


def _risk_adjusted_size(plan: TradePlan, params: InstrumentParams) -> float | None:
    """仓位 × 杠杆超过单笔风险预算时，按预算缩回。"""
    size = plan.position_size_pct
    leverage = plan.leverage
    if size is None or leverage is None or leverage <= 0.0:
        return size
    if size * leverage <= params.max_risk_per_trade_pct:
        return size
    return params.max_risk_per_trade_pct / leverage


def _reject(reason: str) -> GateResult:
    return GateResult(status="REJECT", reason=reason, adjusted_plan=None)
