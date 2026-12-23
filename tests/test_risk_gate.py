"""执行层风控闸门：三态判定、检查顺序与可审计理由。"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from structure_sentinel.engine.layers.position import size_position
from structure_sentinel.execution import risk_gate as risk_gate_module
from structure_sentinel.execution.risk_gate import (
    APPROVED,
    BLACKOUT_WINDOW,
    COMPLIANCE_NOT_FILED,
    HOLIDAY_EVE,
    LARGE_POSITION,
    LEVERAGE_CAPPED,
    OUTSIDE_TRADING_HOURS,
    PAPER_BYPASS_COMPLIANCE,
    RISK_CAPPED,
    evaluate_gate,
)
from structure_sentinel.models.contracts import GateContext, SessionState
from structure_sentinel.services.adapters.btc import BTC_CONSTRAINTS, BTC_PARAMS

OPEN = SessionState(is_open=True, label="24x7")
CLOSED = SessionState(is_open=False, label="closed")
REPORTING = replace(BTC_CONSTRAINTS, compliance_status="REPORT_REQUIRED")
LARGE_RISK = replace(BTC_PARAMS, max_risk_per_trade_pct=0.10)
BASE_CONTEXT = GateContext(params=BTC_PARAMS, constraints=BTC_CONSTRAINTS, session=OPEN)


def _ctx(**overrides: Any) -> GateContext:
    """按需覆盖上下文的一两项，其余沿用默认（BTC、7×24、纸交易）。"""
    return replace(BASE_CONTEXT, **overrides)


def test_paper_mode_bypasses_compliance_with_reason(make_trade_plan: Any) -> None:
    """纸交易放行未报备的合规状态，但必须留下放行理由。"""
    result = evaluate_gate(make_trade_plan(), _ctx(constraints=REPORTING))

    assert result.status == "APPROVE"
    assert result.reason == PAPER_BYPASS_COMPLIANCE


def test_live_mode_rejects_unfiled_compliance(make_trade_plan: Any) -> None:
    """实盘 + 未报备 = 一票否决，且不给出可执行计划。"""
    result = evaluate_gate(make_trade_plan(), _ctx(constraints=REPORTING, live=True))

    assert result.status == "REJECT"
    assert result.reason == COMPLIANCE_NOT_FILED
    assert result.adjusted_plan is None


def test_filed_compliance_passes_in_live(make_trade_plan: Any) -> None:
    """已报备的品种在实盘下正常过闸。"""
    context = _ctx(
        params=replace(BTC_PARAMS, programmatic_report_filed=True),
        constraints=REPORTING,
        live=True,
    )

    result = evaluate_gate(make_trade_plan(), context)

    assert result.status == "APPROVE"


def test_holiday_eve_rejects(make_trade_plan: Any) -> None:
    """节前夜盘一律拒绝。"""
    context = _ctx(constraints=replace(BTC_CONSTRAINTS, is_holiday_eve=True))

    result = evaluate_gate(make_trade_plan(), context)

    assert (result.status, result.reason) == ("REJECT", HOLIDAY_EVE)


def test_closed_session_rejects(make_trade_plan: Any) -> None:
    """非交易时段拒绝。"""
    result = evaluate_gate(make_trade_plan(), _ctx(session=CLOSED))

    assert (result.status, result.reason) == ("REJECT", OUTSIDE_TRADING_HOURS)


def test_compliance_beats_everything(make_trade_plan: Any) -> None:
    """检查顺序即优先级：合规问题先于时段问题暴露。"""
    context = _ctx(
        constraints=replace(REPORTING, is_holiday_eve=True), session=CLOSED, live=True
    )

    result = evaluate_gate(make_trade_plan(), context)

    assert result.reason == COMPLIANCE_NOT_FILED


def test_holiday_eve_beats_closed_session(make_trade_plan: Any) -> None:
    """节前夜盘比「非交易时段」更具体，优先报告。"""
    context = _ctx(
        constraints=replace(BTC_CONSTRAINTS, is_holiday_eve=True), session=CLOSED
    )

    result = evaluate_gate(make_trade_plan(), context)

    assert result.reason == HOLIDAY_EVE


def test_leverage_is_capped_and_flagged(make_trade_plan: Any) -> None:
    """杠杆超限：降到更严上限，并标记为已调整。"""
    context = _ctx(constraints=replace(BTC_CONSTRAINTS, leverage_cap=2.0))

    result = evaluate_gate(make_trade_plan(leverage=3.0), context)

    assert result.status == "APPROVE"
    assert result.reason == LEVERAGE_CAPPED
    assert result.adjusted_plan is not None
    assert result.adjusted_plan.leverage == pytest.approx(2.0)


def test_position_is_capped_by_max_position_pct(make_trade_plan: Any) -> None:
    """原始仓位超上限：缩到上限，并且「上游要求超限」必须人工确认（卡 9-5）。"""
    params = replace(BTC_PARAMS, max_position_pct=0.04)

    result = evaluate_gate(
        make_trade_plan(position_size_pct=1.0, leverage=1.0), _ctx(params=params)
    )

    assert result.status == "NEED_CONFIRM"
    assert result.reason == LARGE_POSITION
    assert result.adjusted_plan is not None
    assert result.adjusted_plan.position_size_pct == pytest.approx(0.04)


def test_risk_budget_cap_within_limit_is_approved(make_trade_plan: Any) -> None:
    """风险预算咬合（0.08 → 0.05）但未超品种上限 → 只缩仓位、自动放行（卡 9-5）。"""
    params = replace(BTC_PARAMS, max_risk_per_trade_pct=0.001)

    result = evaluate_gate(make_trade_plan(position_size_pct=0.08), _ctx(params=params))

    assert result.status == "APPROVE"
    assert result.reason == RISK_CAPPED
    assert result.adjusted_plan is not None
    assert result.adjusted_plan.position_size_pct == pytest.approx(0.05)


def test_oversized_plan_is_capped_then_needs_confirm(make_trade_plan: Any) -> None:
    """上游要 100%（远超上限 10%）→ 缩到上限，且因超限 → 必须人工确认。"""
    result = evaluate_gate(
        make_trade_plan(position_size_pct=1.0, leverage=1.0), BASE_CONTEXT
    )

    assert result.status == "NEED_CONFIRM"
    assert result.reason == LARGE_POSITION
    assert result.adjusted_plan is not None
    assert result.adjusted_plan.position_size_pct == pytest.approx(0.10)


def test_blackout_halves_size_and_needs_confirm(make_trade_plan: Any) -> None:
    """黑天鹅窗口：仓位减半并转为人工确认。"""
    context = _ctx(params=LARGE_RISK, blackout=True)

    result = evaluate_gate(make_trade_plan(position_size_pct=0.04), context)

    assert result.status == "NEED_CONFIRM"
    assert result.reason == BLACKOUT_WINDOW
    assert result.adjusted_plan is not None
    assert result.adjusted_plan.position_size_pct == pytest.approx(0.02)


def test_large_position_needs_confirm(make_trade_plan: Any) -> None:
    """上游要求的仓位超上限（0.20 > 0.10）必须人工确认。"""
    result = evaluate_gate(
        make_trade_plan(position_size_pct=0.20), _ctx(params=LARGE_RISK)
    )

    assert result.status == "NEED_CONFIRM"
    assert result.reason == LARGE_POSITION


def test_clean_plan_is_approved_without_adjustment(make_trade_plan: Any) -> None:
    """完全合规的小仓位直接放行，且不产生调整副本。"""
    plan = make_trade_plan()

    result = evaluate_gate(plan, BASE_CONTEXT)

    assert result.status == "APPROVE"
    assert result.reason == APPROVED
    assert result.adjusted_plan == plan


def test_leverage_equal_to_cap_is_not_flagged(make_trade_plan: Any) -> None:
    """杠杆恰好等于上限不算超限（严格大于才裁）。"""
    context = _ctx(constraints=replace(BTC_CONSTRAINTS, leverage_cap=2.0))

    result = evaluate_gate(make_trade_plan(leverage=2.0), context)

    assert result.reason == APPROVED


def test_risk_boundary_is_inclusive(make_trade_plan: Any) -> None:
    """单笔风险恰好等于预算时不缩减（size×leverage×distance == max_risk_per_trade_pct）。

    取二进制精确值（1/32 × 2 × 0.5 == 1/32），避免浮点误差把边界推过线。
    """
    params = replace(BTC_PARAMS, max_risk_per_trade_pct=1.0 / 32.0)
    plan = make_trade_plan(
        position_size_pct=1.0 / 32.0, leverage=2.0, entry_price=100.0, stop_loss=50.0
    )

    result = evaluate_gate(plan, _ctx(params=params))

    assert result.reason == APPROVED
    assert result.adjusted_plan is not None
    assert result.adjusted_plan.position_size_pct == pytest.approx(1.0 / 32.0)


def test_risk_budget_scales_with_leverage_and_stop_distance(
    make_trade_plan: Any,
) -> None:
    """风险预算 = size × 杠杆 × 止损距离：杠杆翻倍 → 上限减半。"""
    params = replace(BTC_PARAMS, max_risk_per_trade_pct=0.01)
    single = evaluate_gate(
        make_trade_plan(position_size_pct=0.5, leverage=1.0, stop_loss=130.0),
        _ctx(params=params),
    )
    doubled = evaluate_gate(
        make_trade_plan(position_size_pct=0.5, leverage=2.0, stop_loss=130.0),
        _ctx(params=params),
    )

    assert single.adjusted_plan is not None
    assert doubled.adjusted_plan is not None
    single_size = single.adjusted_plan.position_size_pct
    assert single_size is not None
    assert single_size == pytest.approx(0.01 / 0.30)
    assert doubled.adjusted_plan.position_size_pct == pytest.approx(single_size / 2.0)


@pytest.mark.parametrize(
    ("overrides", "leverage", "expected"),
    [
        ({"stop_loss": None}, 2.0, 0.01),
        ({"stop_loss": 100.0}, 2.0, 0.01),
        ({"entry_price": 0.0}, 1.0, 0.02),
    ],
)
def test_unknown_stop_distance_falls_back_to_exposure_budget(
    make_trade_plan: Any, overrides: dict[str, Any], leverage: float, expected: float
) -> None:
    """止损缺失/距离为 0/入场价非正时算不出风险 → 退回「敞口 ≤ 预算」的保守口径。"""
    plan = make_trade_plan(position_size_pct=0.08, leverage=leverage, **overrides)

    result = evaluate_gate(plan, BASE_CONTEXT)

    assert result.reason == RISK_CAPPED
    assert result.adjusted_plan is not None
    assert result.adjusted_plan.position_size_pct == pytest.approx(expected)


def test_zero_leverage_is_passed_through(make_trade_plan: Any) -> None:
    """杠杆为 0 时不换算风险（禁止除零），仓位原样保留；但超上限仍要人工确认。"""
    plan = make_trade_plan(position_size_pct=0.5, leverage=0.0)

    result = evaluate_gate(plan, BASE_CONTEXT)

    assert result.reason == LARGE_POSITION
    assert result.adjusted_plan is not None
    assert result.adjusted_plan.position_size_pct == pytest.approx(0.5)


def test_small_price_entry_still_computes_distance(make_trade_plan: Any) -> None:
    """入场价 ≤ 1 也要按真实价格算止损距离（不能把 0 < entry ≤ 1 当成"未知"）。"""
    params = replace(BTC_PARAMS, max_risk_per_trade_pct=0.004)
    plan = make_trade_plan(
        position_size_pct=0.08, leverage=1.0, entry_price=0.5, stop_loss=0.4
    )

    result = evaluate_gate(plan, _ctx(params=params))

    assert result.reason == RISK_CAPPED
    assert result.adjusted_plan is not None
    assert result.adjusted_plan.position_size_pct == pytest.approx(0.02)


def test_plan_without_size_is_approved_as_is(make_trade_plan: Any) -> None:
    """没有仓位的计划（例如仅观察）原样放行，不炸也不改。"""
    plan = make_trade_plan(position_size_pct=None, leverage=None)

    result = evaluate_gate(plan, BASE_CONTEXT)

    assert result.status == "APPROVE"
    assert result.reason == APPROVED
    assert result.adjusted_plan == plan


def test_plan_with_leverage_missing_is_passed_through(make_trade_plan: Any) -> None:
    """杠杆缺失（只观察不下单）时不做风险换算，原样放行。"""
    plan = make_trade_plan(position_size_pct=0.01, leverage=None)

    result = evaluate_gate(plan, BASE_CONTEXT)

    assert result.status == "APPROVE"
    assert result.reason == APPROVED
    assert result.adjusted_plan == plan


def test_large_position_boundary_needs_no_confirm(make_trade_plan: Any) -> None:
    """仓位恰等于上限不算「大仓位」（严格大于才算超限，卡 9-5）。"""
    result = evaluate_gate(
        make_trade_plan(position_size_pct=BTC_PARAMS.max_position_pct),
        _ctx(params=LARGE_RISK),
    )

    assert result.status == "APPROVE"


def test_large_position_confirm_keeps_adjusted_plan(make_trade_plan: Any) -> None:
    """需要确认时也必须带上可直接使用的计划，不能只给一个空结论。"""
    result = evaluate_gate(
        make_trade_plan(position_size_pct=0.20), _ctx(params=LARGE_RISK)
    )

    assert result.reason == LARGE_POSITION
    assert result.adjusted_plan is not None
    assert result.adjusted_plan.position_size_pct == pytest.approx(0.10)


def test_no_fixed_large_position_constant() -> None:
    """卡 9-5：全局「大仓位 5%」魔数已删除，判据改为相对品种上限。"""
    assert not hasattr(risk_gate_module, "LARGE_POSITION_PCT")


def test_default_engine_plan_is_auto_approved(make_trade_plan: Any) -> None:
    """卡 9-5：默认 BTC 链路（L7 产出 = 上限 0.10）不再恒需人工确认，必须自动放行。"""
    position = size_position(
        risk_pct=BTC_PARAMS.max_risk_per_trade_pct,
        entry=100.0,
        stop=98.0,
        params=BTC_PARAMS,
        constraints=BTC_CONSTRAINTS,
    )
    plan = make_trade_plan(
        position_size_pct=position.size_pct,
        leverage=position.leverage,
        stop_loss=98.0,
    )

    result = evaluate_gate(plan, BASE_CONTEXT)

    assert position.size_pct == pytest.approx(BTC_PARAMS.max_position_pct)
    assert result.status == "APPROVE"
    assert result.reason == APPROVED


def test_evidence_incomplete_requires_manual_confirmation(make_trade_plan: Any) -> None:
    """卡 9-40：证据不足（引擎已弃权）的计划过闸 → NEED_CONFIRM（不是 APPROVE）。"""
    plan = replace(
        make_trade_plan(),
        decision="WAIT_CONFIRMATION",
        no_trade_reason="EVIDENCE_INCOMPLETE",
    )

    result = evaluate_gate(plan, BASE_CONTEXT)

    assert (result.status, result.reason) == ("NEED_CONFIRM", "EVIDENCE_INCOMPLETE")
    assert result.adjusted_plan == plan
