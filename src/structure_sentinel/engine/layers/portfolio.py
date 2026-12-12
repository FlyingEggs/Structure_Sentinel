"""第 11 层（组合级风控）：多品种并行时只做**缩减**，永不放大。

三条铁律（卡 4-11 §4）：
1. ``scale`` 恒在 ``[0, 1]``——组合层的职责是"少做"，不是"加杠杆"；
2. 全部约束用 ``min()`` 链式取最严，禁止"最后命中者获胜"；
3. 纯函数：只读注入的 ``PortfolioState``，不读文件、不看时钟。

原因常量稳定，便于日志与审计：
``PORTFOLIO_TOTAL_RISK`` / ``SINGLE_INSTRUMENT_EXPOSURE`` / ``CORRELATED_EXPOSURE`` /
``MAX_OPEN_POSITIONS`` / ``CORRELATION_ZERO``。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

from structure_sentinel.models.contracts import (
    PortfolioParams,
    PortfolioState,
    PortfolioVerdict,
    TradePlan,
)

PORTFOLIO_TOTAL_RISK = "PORTFOLIO_TOTAL_RISK"
SINGLE_INSTRUMENT_EXPOSURE = "SINGLE_INSTRUMENT_EXPOSURE"
CORRELATED_EXPOSURE = "CORRELATED_EXPOSURE"
MAX_OPEN_POSITIONS = "MAX_OPEN_POSITIONS"
CORRELATION_ZERO = "CORRELATION_ZERO"
WITHIN_LIMITS = "WITHIN_LIMITS"
NO_TRADE = "NO_TRADE"

MIN_SCALE = 0.0
MAX_SCALE = 1.0
DECIMALS = 12


def evaluate_portfolio(
    plans: Sequence[TradePlan],
    params: PortfolioParams,
    state: PortfolioState,
) -> tuple[PortfolioVerdict, ...]:
    """逐个计划给出裁决（放行/拒绝 + 缩减系数 + 原因）。"""
    return tuple(_verdict(plan, params, state, plans) for plan in plans)


def apply_portfolio_limits(
    plans: Sequence[TradePlan],
    params: PortfolioParams,
    state: PortfolioState,
) -> tuple[TradePlan, ...]:
    """按裁决缩减计划仓位；``scale == 0`` 的计划改为 ``NO_TRADE``。"""
    verdicts = evaluate_portfolio(plans, params, state)
    return tuple(
        _adjust(plan, verdict) for plan, verdict in zip(plans, verdicts, strict=True)
    )


def total_open_risk(state: PortfolioState) -> float:
    """已持仓的敞口合计（缺失/负数按 0 计，不放大也不掩盖）。"""
    return sum(max(value, 0.0) for _, value in state.open_risks)


def _verdict(
    plan: TradePlan,
    params: PortfolioParams,
    state: PortfolioState,
    plans: Sequence[TradePlan],
) -> PortfolioVerdict:
    if plan.position_size_pct is None or plan.decision != "TRADE":
        return PortfolioVerdict(allowed=True, reason=NO_TRADE, scale=MAX_SCALE)
    if len(state.open_risks) >= params.max_open_positions:
        return PortfolioVerdict(
            allowed=False, reason=MAX_OPEN_POSITIONS, scale=MIN_SCALE
        )

    exposure = _exposure(plan)
    existing = _existing_risk(plan.symbol, state)
    if existing + exposure > params.max_single_instrument_pct:
        return PortfolioVerdict(
            allowed=False, reason=SINGLE_INSTRUMENT_EXPOSURE, scale=MIN_SCALE
        )

    scale = min(
        MAX_SCALE,
        _group_scale(plan, params, state, plans),
        _total_scale(plan, params, state, plans),
    )
    if state.correlation_zero:
        scale = min(
            MAX_SCALE, scale * max(params.correlation_zero_multiplier, MIN_SCALE)
        )
    return PortfolioVerdict(
        allowed=scale > MIN_SCALE,
        reason=_reason(plan, params, state, plans, scale),
        scale=_round(scale),
    )


def _exposure(plan: TradePlan) -> float:
    """敞口 = 仓位比例 × 杠杆（杠杆缺省按 1 计，不低估）。"""
    size = plan.position_size_pct or 0.0
    leverage = plan.leverage if plan.leverage and plan.leverage > 0.0 else MAX_SCALE
    return size * leverage


def _existing_risk(symbol: str, state: PortfolioState) -> float:
    return sum(max(value, 0.0) for name, value in state.open_risks if name == symbol)


def _group_of(symbol: str, state: PortfolioState) -> str:
    return state.correlation_group.get(symbol, symbol)


def _group_scale(
    plan: TradePlan,
    params: PortfolioParams,
    state: PortfolioState,
    plans: Sequence[TradePlan],
) -> float:
    """同相关组合计超限时，按比例把**新开仓**压到上限以内。"""
    group = _group_of(plan.symbol, state)
    existing = sum(
        max(value, 0.0)
        for name, value in state.open_risks
        if _group_of(name, state) == group
    )
    pending = sum(
        _exposure(item)
        for item in plans
        if item.position_size_pct is not None and _group_of(item.symbol, state) == group
    )
    if existing + pending <= params.max_correlated_pct or pending <= 0.0:
        return MAX_SCALE
    allowed = max(params.max_correlated_pct - existing, 0.0)
    return min(MAX_SCALE, allowed / pending)


def _total_scale(
    plan: TradePlan,
    params: PortfolioParams,
    state: PortfolioState,
    plans: Sequence[TradePlan],
) -> float:
    """组合总敞口超限时，按比例把所有新开仓压到上限以内。"""
    existing = total_open_risk(state)
    pending = sum(
        _exposure(item) for item in plans if item.position_size_pct is not None
    )
    if existing + pending <= params.max_total_risk_pct or pending <= 0.0:
        return MAX_SCALE
    allowed = max(params.max_total_risk_pct - existing, 0.0)
    return min(MAX_SCALE, allowed / pending)


def _reason(
    plan: TradePlan,
    params: PortfolioParams,
    state: PortfolioState,
    plans: Sequence[TradePlan],
    scale: float,
) -> str:
    """在多个约束同时生效时，报告"最严那一条"（顺序固定）。"""
    if scale >= MAX_SCALE:
        return WITHIN_LIMITS
    if _group_scale(plan, params, state, plans) < MAX_SCALE:
        return CORRELATED_EXPOSURE
    if _total_scale(plan, params, state, plans) < MAX_SCALE:
        return PORTFOLIO_TOTAL_RISK
    return CORRELATION_ZERO


def _adjust(plan: TradePlan, verdict: PortfolioVerdict) -> TradePlan:
    if verdict.reason == NO_TRADE or plan.position_size_pct is None:
        return plan
    if not verdict.allowed or verdict.scale <= MIN_SCALE:
        return replace(
            plan,
            decision="NO_TRADE",
            no_trade_reason=verdict.reason,
            position_size_pct=None,
        )
    if verdict.scale >= MAX_SCALE:
        return plan
    return replace(plan, position_size_pct=plan.position_size_pct * verdict.scale)


def _round(value: float) -> float:
    return round(min(max(value, MIN_SCALE), MAX_SCALE), DECIMALS)
