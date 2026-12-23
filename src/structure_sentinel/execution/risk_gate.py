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
from structure_sentinel.services.evidence import EVIDENCE_INCOMPLETE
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
# 止损信息缺失时按「距离 = 100%」处理（最保守），与兜底公式 max_risk / leverage 等价
UNKNOWN_STOP_DISTANCE = 1.0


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

    if plan.no_trade_reason == EVIDENCE_INCOMPLETE:
        return GateResult(
            status="NEED_CONFIRM", reason=EVIDENCE_INCOMPLETE, adjusted_plan=adjusted
        )

    if context.blackout:
        shrunk = replace(adjusted, position_size_pct=size * BLACKOUT_MULTIPLIER)
        return GateResult(
            status="NEED_CONFIRM", reason=BLACKOUT_WINDOW, adjusted_plan=shrunk
        )
    if _requests_above_cap(plan, context.params):
        return GateResult(
            status="NEED_CONFIRM", reason=LARGE_POSITION, adjusted_plan=adjusted
        )
    return GateResult(status="APPROVE", reason=reason, adjusted_plan=adjusted)


def _requests_above_cap(plan: TradePlan, params: InstrumentParams) -> bool:
    """上游要求的仓位是否超出品种上限 ``max_position_pct``（超限 = 大仓位，需人工确认）。

    必须看**原始计划**：闸门随后会把仓位缩到上限，用缩后的仓位判定会恒为真
    ——引擎产出的仓位恰好等于上限时也会被误判成「大仓位」（卡 9-1 §7.4-④）。
    严格大于才算超限（恰好等于上限是引擎的正常产出，自动放行）。
    """
    requested = plan.position_size_pct
    return requested is not None and requested > params.max_position_pct


def _risk_adjusted_size(plan: TradePlan, params: InstrumentParams) -> float | None:
    """仓位上限复核：单笔风险（仓位×杠杆×止损距离）+ 最大仓位，只缩不放。

    ``max_risk_per_trade_pct`` 是**风险**预算（打到止损时的亏损比例），不是敞口上限；
    止损缺失或距离为 0 时算不出风险，退回"敞口 ≤ 预算"的保守口径。
    """
    size = plan.position_size_pct
    leverage = plan.leverage
    if size is None or leverage is None or leverage <= 0.0:
        return size
    distance = _stop_distance(plan)
    if distance <= 0.0:
        capped = min(size, params.max_risk_per_trade_pct / leverage)
    else:
        capped = min(size, params.max_risk_per_trade_pct / (leverage * distance))
    return min(capped, params.max_position_pct)


def _stop_distance(plan: TradePlan) -> float:
    """止损距离（|入场 − 止损| ÷ 入场）；缺字段或入场价非正返回 ``UNKNOWN_STOP_DISTANCE``。"""
    entry = plan.entry_price
    stop = plan.stop_loss
    if entry is None or stop is None or entry <= 0.0:
        return UNKNOWN_STOP_DISTANCE
    return abs(entry - stop) / entry


def _reject(reason: str) -> GateResult:
    return GateResult(status="REJECT", reason=reason, adjusted_plan=None)
