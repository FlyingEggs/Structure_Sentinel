"""十层流水线（卡 4-2 版：L2~L8 全通；L0/L0.5/L9/L10 由 4-4/4-8 接入）。

早退顺序即优先级：数据质量 → 事件定价 → 方向 → 赔率 → 确认 → 仓位/退出。
任何一步不满足都返回 ``NO_TRADE`` / ``WAIT_CONFIRMATION`` 并写明原因，
不允许"猜一个方向先跑起来"。
"""

from __future__ import annotations

from datetime import datetime, timedelta

from structure_sentinel.engine.layers.confirmation import evaluate_confirmation
from structure_sentinel.engine.layers.discipline import check_discipline
from structure_sentinel.engine.layers.exit import build_exit_plan
from structure_sentinel.engine.layers.position import size_position
from structure_sentinel.engine.layers.tail_risk import evaluate_tail_risk
from structure_sentinel.models.analysis import (
    FuelStructure,
    OddsInputs,
    OddsView,
    ScenarioVerdict,
)
from structure_sentinel.models.contracts import (
    Decision,
    Direction,
    EngineInput,
    InstrumentParams,
    OrderType,
    TradePlan,
    TradeState,
)
from structure_sentinel.services.event_pricing import classify_event_pricing
from structure_sentinel.services.fuel_structure import analyze_fuel
from structure_sentinel.services.funding_flow import classify_flow
from structure_sentinel.services.gates import quality_gate
from structure_sentinel.services.odds import assess_odds
from structure_sentinel.services.thresholds import DEFAULT_THRESHOLDS, Thresholds

DIRECTION_BY_ASYMMETRY: dict[str, Direction] = {
    "up_side_heavy": "LONG",
    "down_side_heavy": "SHORT",
}
CONFIDENCE_SCALE = 3.0
ORDER_TYPE: OrderType = "LIMIT"
# L5 的概率先验由卡 4-8 接入；此处用空判定，避免用未使用的输入伪造"依据"
EMPTY_SCENARIOS = ScenarioVerdict(
    baseline=None, range_low=None, range_high=None, notes=()
)


def run_pipeline(
    inp: EngineInput,
    params: InstrumentParams,
    thresholds: Thresholds = DEFAULT_THRESHOLDS,
    *,
    trade_state: TradeState | None = None,
    now: datetime | None = None,
) -> TradePlan:
    """把一份 ``EngineInput`` 跑成 ``TradePlan``（纯函数，可回测复用）。

    ``trade_state`` / ``now`` 未提供时跳过 L9/L10（保持卡 4-2 的纯 L2~L8 行为）。
    """
    symbol = params.symbol
    timestamp = inp.market.as_of

    if not quality_gate(
        inp.quality,
        max_staleness_s=thresholds.max_staleness_s,
        min_completeness=thresholds.min_completeness,
    ):
        return _blocked("DATA_QUALITY_BELOW_GATE", symbol=symbol, timestamp=timestamp)

    event = (
        classify_event_pricing(inp.market.event, thresholds)
        if inp.market.event is not None
        else None
    )
    if (
        event is not None
        and event.kind == "unpriced"
        and params.reduce_on_high_surprise
    ):
        return _blocked("L2_UNPRICED_EVENT", symbol=symbol, timestamp=timestamp)

    fuel = analyze_fuel(inp.market.zones, inp.market.price, thresholds)
    flow = (
        classify_flow(inp.market.funding, thresholds)
        if inp.market.funding is not None
        else None
    )
    odds = assess_odds(
        OddsInputs(
            price=inp.market.price,
            change_24h_pct=inp.market.change_24h_pct,
            pricing=event,
            fuel=fuel,
            flow=flow,
            scenarios=EMPTY_SCENARIOS,
        ),
        thresholds,
    )

    resolved = _resolve_direction(fuel, odds, thresholds)
    if isinstance(resolved, str):
        return _blocked(resolved, symbol=symbol, timestamp=timestamp)
    direction, odds_ratio = resolved

    confirmation = evaluate_confirmation(inp.bars, inp.market.price, thresholds)
    if not confirmation.confirmed:
        return _waiting("L6_NOT_CONFIRMED", symbol=symbol, timestamp=timestamp)

    discipline_reason: str | None = None
    if trade_state is not None and now is not None:
        discipline = check_discipline(trade_state, params, now=now)
        if not discipline.allowed:
            return _blocked(
                f"L9_{discipline.reason}", symbol=symbol, timestamp=timestamp
            )
        discipline_reason = "OK"

    tail = (
        evaluate_tail_risk(inp.events, params, thresholds, now=now)
        if now is not None
        else None
    )

    deadline = _deadline(timestamp, params)
    exits = build_exit_plan(
        direction=direction,
        price=inp.market.price,
        fuel=fuel,
        params=params,
        deadline=deadline,
    )
    position = size_position(
        risk_pct=params.max_risk_per_trade_pct,
        entry=inp.market.price,
        stop=exits.stop_loss,
        params=params,
        constraints=inp.constraints,
    )
    multiplier = tail.position_multiplier if tail is not None else 1.0
    return TradePlan(
        symbol=symbol,
        timestamp=timestamp,
        direction=direction,
        decision="TRADE",
        no_trade_reason=None,
        confidence=min(1.0, odds_ratio / CONFIDENCE_SCALE),
        entry_price=inp.market.price,
        stop_loss=exits.stop_loss,
        take_profit=exits.take_profit,
        max_holding_deadline=exits.deadline,
        position_size_pct=position.size_pct * multiplier,
        leverage=position.leverage,
        order_type=ORDER_TYPE,
        reasoning={
            "layer_2_event": event.kind if event is not None else "NO_EVENT",
            "layer_3_fuel": odds.asymmetry,
            "layer_4_capital": flow.label if flow is not None else "NO_FLOW",
            "layer_5_odds": f"{odds_ratio:.3f}",
            "layer_5_alerts": str(len(odds.alerts)),
            "layer_6_confirmation": ",".join(confirmation.signals),
            "layer_7_position": f"size={position.size_pct:.4f}",
            "layer_8_exit": f"stop={exits.stop_loss:.2f}",
            "layer_9_discipline": discipline_reason or "SKIPPED",
            "layer_10_tail_risk": (
                f"multiplier={multiplier:.2f}" if tail is not None else "SKIPPED"
            ),
        },
    )


def _resolve_direction(
    fuel: FuelStructure, odds: OddsView, thresholds: Thresholds
) -> tuple[Direction, float] | str:
    """方向与赔率：任一步不成立就返回早退原因（字符串），避免流水线里堆 return。"""
    direction = DIRECTION_BY_ASYMMETRY.get(odds.asymmetry)
    if direction is None:
        return "L3_NO_DIRECTIONAL_BIAS"

    ratio = fuel.asymmetry_ratio
    if ratio is None or ratio <= 0.0:
        return "L5_ODDS_UNAVAILABLE"

    odds_ratio = ratio if direction == "LONG" else 1.0 / ratio
    if odds_ratio < thresholds.odds_threshold:
        return "L5_ODDS_BELOW_THRESHOLD"
    return direction, odds_ratio


def _deadline(timestamp: str, params: InstrumentParams) -> str | None:
    """时间止损截止 = 快照时间 + 品种天数；解析失败或 0 天时返回 None。"""
    if params.time_stop_days <= 0:
        return None
    try:
        started = datetime.fromisoformat(timestamp)
    except ValueError:
        return None
    return (started + timedelta(days=params.time_stop_days)).isoformat()


def _blocked(reason: str, *, symbol: str, timestamp: str) -> TradePlan:
    """不出计划：只记录为什么不做。"""
    return _empty_plan(
        symbol=symbol, timestamp=timestamp, decision="NO_TRADE", reason=reason
    )


def _waiting(reason: str, *, symbol: str, timestamp: str) -> TradePlan:
    """等待人工确认：条件还没成立，不是「不做」。"""
    return _empty_plan(
        symbol=symbol, timestamp=timestamp, decision="WAIT_CONFIRMATION", reason=reason
    )


def _empty_plan(
    *, symbol: str, timestamp: str, decision: Decision, reason: str
) -> TradePlan:
    return TradePlan(
        symbol=symbol,
        timestamp=timestamp,
        direction="NONE",
        decision=decision,
        no_trade_reason=reason,
        confidence=0.0,
        entry_price=None,
        stop_loss=None,
        take_profit=None,
        max_holding_deadline=None,
        position_size_pct=None,
        leverage=None,
        order_type=ORDER_TYPE,
        reasoning={},
    )
