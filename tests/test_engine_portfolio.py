"""组合级风控：只缩不放、min 链、稳定原因、单品种回归。"""

from __future__ import annotations

from dataclasses import replace

import pytest

from structure_sentinel.engine.layers.portfolio import (
    CORRELATED_EXPOSURE,
    CORRELATION_ZERO,
    MAX_OPEN_POSITIONS,
    PORTFOLIO_TOTAL_RISK,
    SINGLE_INSTRUMENT_EXPOSURE,
    WITHIN_LIMITS,
    apply_portfolio_limits,
    evaluate_portfolio,
    total_open_risk,
)
from structure_sentinel.models.contracts import (
    PortfolioParams,
    PortfolioState,
    TradePlan,
)

DEFAULT = PortfolioParams()
SIZE = 0.02


def _plan(
    symbol: str = "BTCUSDT", *, size: float = SIZE, leverage: float = 1.0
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


def test_within_limits_keeps_plan_untouched() -> None:
    """未超限 → 逐字段原样返回（单品种回归的基石）。"""
    plan = _plan()

    result = apply_portfolio_limits((plan,), DEFAULT, PortfolioState())

    assert result == (plan,)
    assert result[0] is plan


def test_no_trade_plan_is_untouched() -> None:
    """本来就 NO_TRADE 的计划不参与组合计算。"""
    plan = replace(_plan(), decision="NO_TRADE", position_size_pct=None)

    verdict = evaluate_portfolio((plan,), DEFAULT, PortfolioState())[0]

    assert verdict.allowed is True
    assert apply_portfolio_limits((plan,), DEFAULT, PortfolioState())[0] is plan


@pytest.mark.parametrize(
    ("size", "expected_scale"),
    [(0.04, 1.0), (0.08, 0.75), (0.09, 0.06 / 0.09)],
)
def test_total_risk_scales_proportionally(size: float, expected_scale: float) -> None:
    """组合总敞口 > 6% → 所有新开仓按比例缩减到上限（单品种上限仍放行）。"""
    verdict = evaluate_portfolio((_plan(size=size),), DEFAULT, PortfolioState())[0]

    assert verdict.scale == pytest.approx(expected_scale)
    assert verdict.reason in {PORTFOLIO_TOTAL_RISK, WITHIN_LIMITS}


def test_total_risk_scaling_applies_to_position_size() -> None:
    """缩减必须落到 position_size_pct 上（不是只写进 verdict）。"""
    plan = _plan(size=0.08)

    adjusted = apply_portfolio_limits((plan,), DEFAULT, PortfolioState())[0]

    assert adjusted.position_size_pct == pytest.approx(DEFAULT.max_total_risk_pct)
    assert adjusted.decision == "TRADE"


def test_single_instrument_exposure_rejects() -> None:
    """单品种 12% > 10% → 拒绝并给出稳定原因。"""
    verdict = evaluate_portfolio((_plan(size=0.12),), DEFAULT, PortfolioState())[0]

    assert verdict.allowed is False
    assert verdict.scale == 0.0
    assert verdict.reason == SINGLE_INSTRUMENT_EXPOSURE


def test_single_instrument_rejection_marks_no_trade() -> None:
    """拒绝要反映到计划上（NO_TRADE + 原因），不是偷偷缩成 0 继续下单。"""
    adjusted = apply_portfolio_limits((_plan(size=0.12),), DEFAULT, PortfolioState())[0]

    assert adjusted.decision == "NO_TRADE"
    assert adjusted.no_trade_reason == SINGLE_INSTRUMENT_EXPOSURE
    assert adjusted.position_size_pct is None


def test_existing_exposure_counts_toward_single_limit() -> None:
    """已持仓 8% + 新开 4% > 10% → 拒绝。"""
    state = PortfolioState(open_risks=(("BTCUSDT", 0.08),))

    verdict = evaluate_portfolio((_plan(size=0.04),), DEFAULT, state)[0]

    assert verdict.reason == SINGLE_INSTRUMENT_EXPOSURE


def test_correlated_group_is_capped_but_others_unaffected() -> None:
    """同相关组合计 18% > 15% → 组内缩减，组外照常（总敞口上限放宽以隔离本约束）。"""
    relaxed = replace(DEFAULT, max_total_risk_pct=1.0)
    plans = (
        _plan("A", size=0.06),
        _plan("B", size=0.06),
        _plan("C", size=0.06),
        _plan("Z", size=0.05),
    )
    state = PortfolioState(
        correlation_group={"A": "crypto", "B": "crypto", "C": "crypto", "Z": "other"}
    )

    verdicts = evaluate_portfolio(plans, relaxed, state)

    group_scale = relaxed.max_correlated_pct / 0.18
    assert verdicts[0].scale == pytest.approx(group_scale, rel=0.01)
    assert verdicts[1].scale == pytest.approx(group_scale, rel=0.01)
    assert verdicts[2].scale == pytest.approx(group_scale, rel=0.01)
    assert verdicts[3].scale == pytest.approx(1.0, rel=0.01)
    assert verdicts[0].reason == CORRELATED_EXPOSURE


def test_correlation_zero_halves_everything() -> None:
    """相关性强归零 → 全体再乘 0.5（且仍只缩不放）。"""
    plan = _plan(size=0.04)
    state = PortfolioState(correlation_zero=True)

    verdict = evaluate_portfolio((plan,), DEFAULT, state)[0]

    assert verdict.scale == pytest.approx(0.5)
    assert verdict.reason == CORRELATION_ZERO


def test_correlation_zero_combines_with_total_cap() -> None:
    """两个约束同时生效时取更严者（min 链，不是后来者覆盖）。"""
    plan = _plan(size=0.08)
    state = PortfolioState(correlation_zero=True)

    verdict = evaluate_portfolio((plan,), DEFAULT, state)[0]

    assert verdict.scale == pytest.approx(0.375)


def test_max_open_positions_blocks_new_entries() -> None:
    """已开 4 笔（上限 4）→ 新开仓拒绝。"""
    state = PortfolioState(
        open_risks=(("A", 0.01), ("B", 0.01), ("C", 0.01), ("D", 0.01))
    )

    verdict = evaluate_portfolio((_plan(size=0.01),), DEFAULT, state)[0]

    assert verdict.allowed is False
    assert verdict.reason == MAX_OPEN_POSITIONS


def test_scale_never_exceeds_one() -> None:
    """永远不允许放大（组合优化不许变相加杠杆）。"""
    plans = tuple(_plan(f"S{index}", size=0.001) for index in range(3))

    verdicts = evaluate_portfolio(plans, DEFAULT, PortfolioState())

    assert all(verdict.scale <= 1.0 for verdict in verdicts)


def test_negative_existing_risk_is_ignored() -> None:
    """脏数据里的负敞口按 0 计，不能"抵消"新开仓。"""
    state = PortfolioState(open_risks=(("X", -1.0),))

    assert total_open_risk(state) == pytest.approx(0.0)


def test_leverage_counts_toward_exposure() -> None:
    """敞口 = 仓位 × 杠杆：2 倍杠杆的小仓位也可能超限。"""
    plan = _plan(size=0.04, leverage=2.0)

    verdict = evaluate_portfolio((plan,), DEFAULT, PortfolioState())[0]

    assert verdict.scale < 1.0
