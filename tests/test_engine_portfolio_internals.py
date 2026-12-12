"""组合层内部契约：把每个可观测值钉死（杀掉常量替换类变异体）。"""

from __future__ import annotations

from dataclasses import replace

import pytest

from structure_sentinel.engine.layers.portfolio import (
    CORRELATED_EXPOSURE,
    CORRELATION_ZERO,
    MAX_OPEN_POSITIONS,
    NO_TRADE,
    PORTFOLIO_TOTAL_RISK,
    SINGLE_INSTRUMENT_EXPOSURE,
    WITHIN_LIMITS,
    _adjust,
    _existing_risk,
    _exposure,
    _group_of,
    _group_scale,
    _reason,
    _total_scale,
    _verdict,
    apply_portfolio_limits,
    evaluate_portfolio,
    total_open_risk,
)
from structure_sentinel.models.contracts import (
    PortfolioParams,
    PortfolioState,
    PortfolioVerdict,
    TradePlan,
)

DEFAULT = PortfolioParams()


def _plan(
    symbol: str = "A", *, size: float | None = 0.02, leverage: float | None = 1.0
) -> TradePlan:
    return TradePlan(
        symbol=symbol,
        timestamp="2026-01-06T00:00:00+00:00",
        direction="SHORT",
        decision="TRADE",
        no_trade_reason=None,
        confidence=0.5,
        entry_price=100.0,
        stop_loss=102.0,
        take_profit=96.0,
        max_holding_deadline=None,
        position_size_pct=size,
        leverage=leverage,
        order_type="LIMIT",
        reasoning={},
    )


@pytest.mark.parametrize(
    "plan",
    [
        replace(_plan(), decision="NO_TRADE", position_size_pct=None),
        replace(_plan(), position_size_pct=None),
        replace(_plan(), decision="WAIT_CONFIRMATION", position_size_pct=None),
    ],
)
def test_no_trade_verdict_is_exact(plan: TradePlan) -> None:
    """非 TRADE / 无仓位的计划：verdict 必须逐字段等于"放行 + NO_TRADE + 1.0"。"""
    verdict = _verdict(plan, DEFAULT, PortfolioState(), (plan,))

    assert verdict == PortfolioVerdict(allowed=True, reason=NO_TRADE, scale=1.0)


def test_max_open_positions_verdict_is_exact() -> None:
    state = PortfolioState(
        open_risks=(("A", 0.01), ("B", 0.01), ("C", 0.01), ("D", 0.01))
    )
    plan = _plan(size=0.01)

    verdict = _verdict(plan, DEFAULT, state, (plan,))

    assert verdict == PortfolioVerdict(
        allowed=False, reason=MAX_OPEN_POSITIONS, scale=0.0
    )


def test_single_exposure_verdict_is_exact() -> None:
    plan = _plan(size=0.12)

    verdict = _verdict(plan, DEFAULT, PortfolioState(), (plan,))

    assert verdict == PortfolioVerdict(
        allowed=False, reason=SINGLE_INSTRUMENT_EXPOSURE, scale=0.0
    )


@pytest.mark.parametrize(
    ("size", "leverage", "expected"),
    [
        (0.05, 1.0, 0.05),
        (0.05, 2.0, 0.10),
        (None, 1.0, 0.0),
        (0.05, 0.0, 0.05),
        (0.05, -1.0, 0.05),
        (0.05, None, 0.05),
    ],
)
def test_exposure_formula(
    size: float | None, leverage: float | None, expected: float
) -> None:
    """敞口 = 仓位 × 杠杆；杠杆缺失/非正按 1 计（不低估）。"""
    assert _exposure(_plan(size=size, leverage=leverage)) == pytest.approx(expected)


def test_existing_risk_sums_and_floors_at_zero() -> None:
    """同品种多条持仓相加，负值按 0（不许"抵消"新开仓）。"""
    state = PortfolioState(
        open_risks=(("A", 0.02), ("A", 0.03), ("B", 0.9), ("A", -1.0))
    )

    assert _existing_risk("A", state) == pytest.approx(0.05)
    assert _existing_risk("ZZZ", state) == pytest.approx(0.0)


def test_total_open_risk_is_exact() -> None:
    state = PortfolioState(open_risks=(("A", 0.02), ("B", 0.03), ("C", -1.0)))

    assert total_open_risk(state) == pytest.approx(0.05)


@pytest.mark.parametrize(
    ("symbol", "expected"), [("A", "crypto"), ("UNKNOWN", "UNKNOWN")]
)
def test_group_of_defaults_to_symbol(symbol: str, expected: str) -> None:
    state = PortfolioState(correlation_group={"A": "crypto"})

    assert _group_of(symbol, state) == expected


# —— 相关组缩放：四个分支都要精确 ——


def test_group_scale_passes_when_within_cap() -> None:
    plan = _plan("A", size=0.05)
    state = PortfolioState(correlation_group={"A": "g"})

    assert _group_scale(plan, DEFAULT, state, (plan,)) == pytest.approx(1.0)


def test_group_scale_passes_when_no_pending() -> None:
    """组内没有新开仓时不受影响（pending=0 的守卫分支）。"""
    plan = _plan("A", size=0.05)
    idle = replace(_plan("B", size=None), decision="NO_TRADE", position_size_pct=None)
    state = PortfolioState(correlation_group={"A": "g", "B": "g"})

    assert _group_scale(plan, DEFAULT, state, (idle,)) == pytest.approx(1.0)


def test_group_scale_zero_when_existing_already_over_cap() -> None:
    """已持仓就超过组上限 → 新开仓额度为 0。"""
    plan = _plan("A", size=0.05)
    state = PortfolioState(open_risks=(("A", 0.2),), correlation_group={"A": "g"})

    assert _group_scale(plan, DEFAULT, state, (plan,)) == pytest.approx(0.0)


def test_group_scale_is_exact_proportion() -> None:
    """existing 0.05 + pending 0.20，上限 0.15 → (0.15-0.05)/0.20 = 0.5。"""
    plan = _plan("A", size=0.20)
    state = PortfolioState(open_risks=(("A", 0.05),), correlation_group={"A": "g"})

    assert _group_scale(plan, DEFAULT, state, (plan,)) == pytest.approx(0.5)


def test_group_scale_only_counts_same_group() -> None:
    """别的组的新开仓不占本组额度。"""
    plan = _plan("A", size=0.20)
    other = _plan("Z", size=0.50)
    state = PortfolioState(correlation_group={"A": "g", "Z": "other"})

    assert _group_scale(plan, DEFAULT, state, (plan, other)) == pytest.approx(0.75)


# —— 总敞口缩放 ——


def test_total_scale_passes_when_within_cap() -> None:
    plan = _plan(size=0.05)

    assert _total_scale(plan, DEFAULT, PortfolioState(), (plan,)) == pytest.approx(1.0)


def test_total_scale_passes_without_pending() -> None:
    plan = replace(_plan(size=None), decision="NO_TRADE", position_size_pct=None)

    assert _total_scale(plan, DEFAULT, PortfolioState(), (plan,)) == pytest.approx(1.0)


def test_total_scale_zero_when_existing_over_cap() -> None:
    plan = _plan(size=0.05)
    state = PortfolioState(open_risks=(("OLD", 0.2),))

    assert _total_scale(plan, DEFAULT, state, (plan,)) == pytest.approx(0.0)


def test_total_scale_is_exact_proportion() -> None:
    """existing 0.03 + pending 0.06，上限 0.06 → 0.03/0.06 = 0.5。"""
    plan = _plan(size=0.06)
    state = PortfolioState(open_risks=(("OLD", 0.03),))

    assert _total_scale(plan, DEFAULT, state, (plan,)) == pytest.approx(0.5)


# —— 原因优先级 ——


def test_reason_within_limits() -> None:
    plan = _plan(size=0.01)

    assert _reason(plan, DEFAULT, PortfolioState(), (plan,), 1.0) == WITHIN_LIMITS


def test_reason_prefers_correlated_over_total() -> None:
    """两条同时生效时报相关组（优先级更高）。"""
    plan = _plan("A", size=0.2)
    state = PortfolioState(correlation_group={"A": "g"})

    assert _reason(plan, DEFAULT, state, (plan,), 0.5) == CORRELATED_EXPOSURE


def test_reason_reports_total_when_only_total_binds() -> None:
    """组上限放宽后，只剩总敞口生效 → 报 PORTFOLIO_TOTAL_RISK。"""
    relaxed = replace(DEFAULT, max_correlated_pct=9.0)
    plan = _plan(size=0.2)

    assert (
        _reason(plan, relaxed, PortfolioState(), (plan,), 0.3) == PORTFOLIO_TOTAL_RISK
    )


def test_reason_reports_correlation_zero_when_only_that_binds() -> None:
    relaxed = replace(DEFAULT, max_total_risk_pct=9.0, max_correlated_pct=9.0)
    plan = _plan(size=0.02)

    assert _reason(plan, relaxed, PortfolioState(), (plan,), 0.5) == CORRELATION_ZERO


# —— 计划改写 ——


def test_adjust_passes_no_trade_through() -> None:
    plan = replace(_plan(), decision="NO_TRADE", position_size_pct=None)
    verdict = PortfolioVerdict(allowed=True, reason=NO_TRADE, scale=1.0)

    assert _adjust(plan, verdict) is plan


def test_adjust_rejects_when_scale_zero() -> None:
    plan = _plan(size=0.05)
    verdict = PortfolioVerdict(allowed=False, reason="X", scale=0.0)

    adjusted = _adjust(plan, verdict)

    assert adjusted.decision == "NO_TRADE"
    assert adjusted.no_trade_reason == "X"
    assert adjusted.position_size_pct is None


def test_adjust_keeps_plan_when_scale_is_one() -> None:
    plan = _plan(size=0.05)
    verdict = PortfolioVerdict(allowed=True, reason=WITHIN_LIMITS, scale=1.0)

    assert _adjust(plan, verdict) is plan


def test_adjust_multiplies_when_scale_between() -> None:
    plan = _plan(size=0.10)
    verdict = PortfolioVerdict(allowed=True, reason=PORTFOLIO_TOTAL_RISK, scale=0.25)

    adjusted = _adjust(plan, verdict)

    assert adjusted.decision == "TRADE"
    assert adjusted.position_size_pct == pytest.approx(0.025)


# —— 批量接口 ——


def test_apply_keeps_alignment_and_order() -> None:
    """多计划输入时结果与输入一一对应（不能错位）。"""
    plans = (_plan("A", size=0.01), _plan("B", size=0.2), _plan("C", size=0.01))

    adjusted = apply_portfolio_limits(plans, DEFAULT, PortfolioState())
    verdicts = evaluate_portfolio(plans, DEFAULT, PortfolioState())

    assert [item.symbol for item in adjusted] == ["A", "B", "C"]
    assert len(adjusted) == len(verdicts) == len(plans)
    assert adjusted[1].decision == "NO_TRADE"
