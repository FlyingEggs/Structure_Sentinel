"""十层流水线（卡 4-2 版：L2~L8 全通；L0/L0.5/L9/L10 由 4-4/4-8 接入）。

早退顺序即优先级：数据质量 → 事件定价 → 方向 → 赔率 → 确认 → 仓位/退出。
任何一步不满足都返回 ``NO_TRADE`` / ``WAIT_CONFIRMATION`` 并写明原因，
不允许"猜一个方向先跑起来"。
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from datetime import datetime, timedelta

from structure_sentinel.engine.layers.confirmation import evaluate_confirmation
from structure_sentinel.engine.layers.discipline import check_discipline
from structure_sentinel.engine.layers.exit import (
    ExitRequest,
    build_exit_plan,
    choose_stop,
)
from structure_sentinel.engine.layers.fragility import NO_INPUT, evaluate_fragility
from structure_sentinel.engine.layers.market_state import (
    ADX_PERIOD,
    classify_regime,
    evaluate_market_state,
)
from structure_sentinel.engine.layers.portfolio import (
    apply_portfolio_limits,
    evaluate_portfolio,
)
from structure_sentinel.engine.layers.position import size_position
from structure_sentinel.engine.layers.tail_risk import evaluate_tail_risk
from structure_sentinel.engine.layers.trend import evaluate_trend
from structure_sentinel.models.analysis import (
    AnchorStatus,
    FlowVerdict,
    FuelStructure,
    OddsInputs,
    OddsView,
    PricingVerdict,
    ScenarioVerdict,
)
from structure_sentinel.models.contracts import (
    Decision,
    Direction,
    EngineInput,
    ExitPlan,
    FragilityResult,
    InstrumentParams,
    MarketState,
    OrderType,
    PortfolioContext,
    TradePlan,
    TradeState,
    TrendResult,
)
from structure_sentinel.models.market import FundamentalAnchor
from structure_sentinel.services.anchor import evaluate_anchor, gamma_regime
from structure_sentinel.services.anchor_table import (
    LAYER_L0,
    LAYER_L3_5,
    LAYER_L4,
    LAYER_L5,
    primary_anchor_or_unknown,
)
from structure_sentinel.services.event_pricing import classify_event_pricing
from structure_sentinel.services.evidence import (
    EVIDENCE_INCOMPLETE,
    PROXY_FUEL_SOURCE,
    grade,
)
from structure_sentinel.services.fuel_structure import analyze_fuel
from structure_sentinel.services.funding_flow import (
    classify_capital_flow,
    classify_flow,
)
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

    trend = evaluate_trend(inp.macro, thresholds)
    state = _market_state(inp, thresholds)
    event = (
        classify_event_pricing(inp.market.event, thresholds)
        if inp.market.event is not None
        else None
    )

    precheck = _precheck(inp, params, thresholds, event)
    if precheck is not None:
        return _blocked(
            precheck,
            symbol=symbol,
            timestamp=timestamp,
            reasoning=_head_reasoning(trend, state, event),
        )

    fuel = analyze_fuel(
        inp.market.zones,
        inp.market.price,
        thresholds,
        gamma_regime=gamma_regime(inp.market.price, _flip_level(inp)),
    )
    # 卡 8-14：L4 按「数据是否存在」分流（funding 优先，其次 capital；不按品种分支）
    flow = (
        classify_flow(inp.market.funding, thresholds)
        if inp.market.funding is not None
        else classify_capital_flow(inp.capital)
    )
    # 卡 7-3：L3.6 脆弱性状态——只影响敞口乘数，不产生方向/早退（L3 之后、L5 之前）
    fragility = evaluate_fragility(inp.fragility, thresholds)
    # 卡 9-40：证据折扣（缺 L4 / 缺 L3.6 / L3 代理 → 降级；LOW/SPECULATIVE 时 TRADE 弃权）
    evidence = grade(
        l4_present=inp.market.funding is not None or inp.capital is not None,
        l36_present=fragility.reason != NO_INPUT,
        l3_proxy=params.fuel_source == PROXY_FUEL_SOURCE,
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

    resolved = _resolve_direction(
        fuel,
        odds,
        thresholds,
        trend.allowed_directions,
        anchor=inp.fundamental_anchor,
    )
    if isinstance(resolved, str):
        return _blocked(
            resolved,
            symbol=symbol,
            timestamp=timestamp,
            reasoning=_mid_reasoning(
                trend, state, event, odds=odds, flow=flow, fragility=fragility
            ),
        )
    direction, odds_ratio = resolved
    # 卡 8-7：L3.5 锚定校验——只影响 L5 门槛与 L7 仓位乘数，不做方向否决
    anchor_verdict = evaluate_anchor(direction, inp.fundamental_anchor, thresholds)

    confirmation = evaluate_confirmation(inp.bars, inp.market.price, thresholds)
    # 卡 9-27：L6 之前（含 L6）的逐层标签先攒好——早退（L6/L9/L8）也要能审计
    reasoning = {
        **_mid_reasoning(
            trend, state, event, odds=odds, flow=flow, fragility=fragility
        ),
        "layer_3_5_anchor": anchor_verdict.status,
        "layer_5_odds": f"{odds_ratio:.3f}",
        "layer_6_confirmation": ",".join(confirmation.signals),
    }
    if not confirmation.confirmed:
        return _waiting(
            "L6_NOT_CONFIRMED",
            symbol=symbol,
            timestamp=timestamp,
            reasoning=reasoning,
        )

    discipline_reason: str | None = None
    if trade_state is not None and now is not None:
        discipline = check_discipline(trade_state, params, now=now)
        if not discipline.allowed:
            return _blocked(
                f"L9_{discipline.reason}",
                symbol=symbol,
                timestamp=timestamp,
                reasoning=reasoning,
            )
        discipline_reason = "OK"

    tail = (
        evaluate_tail_risk(inp.events, params, thresholds, now=now)
        if now is not None
        else None
    )

    deadline = _deadline(timestamp, params)
    stop = choose_stop(params, inp.bars)
    exits = build_exit_plan(
        ExitRequest(
            direction=direction,
            price=inp.market.price,
            fuel=fuel,
            params=params,
            deadline=deadline,
            thresholds=thresholds,
            stop=stop,
        )
    )
    # 卡 7-6：赚赔比下限（L8 止盈 vs 止损）。缺 R:R 检查正是卡 7-5 实测 PF 0.20 的根因：
    # 止盈取最近燃料区、止损固定 2%，两者之间原本没有任何比较。
    exit_gate = _exit_gate(inp.market.price, exits, thresholds)
    if exit_gate is not None:
        return _blocked(
            exit_gate, symbol=symbol, timestamp=timestamp, reasoning=reasoning
        )

    position = size_position(
        risk_pct=params.max_risk_per_trade_pct,
        entry=inp.market.price,
        stop=exits.stop_loss,
        params=params,
        constraints=inp.constraints,
    )
    tail_multiplier = tail.position_multiplier if tail is not None else 1.0
    anchor_factor = _anchor_position_factor(anchor_verdict.status, thresholds)
    multiplier = max(
        tail_multiplier * fragility.position_multiplier * anchor_factor,
        thresholds.min_position_multiplier,
    )
    plan = TradePlan(
        symbol=symbol,
        timestamp=timestamp,
        direction=direction,
        decision="TRADE",
        no_trade_reason=None,
        confidence=min(1.0, odds_ratio / CONFIDENCE_SCALE) * evidence.factor,
        entry_price=inp.market.price,
        stop_loss=exits.stop_loss,
        take_profit=exits.take_profit,
        max_holding_deadline=exits.deadline,
        position_size_pct=position.size_pct * multiplier,
        leverage=position.leverage,
        order_type=ORDER_TYPE,
        reasoning={
            "layer_0_trend": _trend_label(trend),
            "layer_0_5_state": _state_label(state),
            "layer_2_event": event.kind if event is not None else "NO_EVENT",
            "layer_3_fuel": odds.asymmetry,
            "layer_3_5_anchor": anchor_verdict.status,
            "layer_3_6_fragility": _fragility_label(fragility),
            "layer_4_capital": flow.label if flow is not None else "NO_FLOW",
            "layer_5_odds": f"{odds_ratio:.3f}",
            "layer_5_alerts": str(len(odds.alerts)),
            "layer_6_confirmation": ",".join(confirmation.signals),
            "layer_7_position": f"size={position.size_pct:.4f}",
            "layer_8_exit": f"stop={exits.stop_loss:.2f}|{stop.source}",
            "layer_9_discipline": discipline_reason or "SKIPPED",
            "layer_10_tail_risk": (
                f"multiplier={tail_multiplier:.2f}" if tail is not None else "SKIPPED"
            ),
            "layer_11_portfolio": "SKIPPED",
            "layer_evidence": evidence.label,
            **_anchor_primaries(params.asset_class),
        },
    )
    if evidence.abstain:
        # 卡 9-40 D3：证据不足（LOW / SPECULATIVE）→ 弃权（等人工确认），价位与折扣后置信度仍保留
        plan = replace(
            plan, decision="WAIT_CONFIRMATION", no_trade_reason=EVIDENCE_INCOMPLETE
        )
    return _with_portfolio(plan, inp.portfolio)


def _anchor_primaries(asset_class: str) -> dict[str, str]:
    """卡 9-44：本品类四层**秩 #1 的主锚**（查表，不按 asset_class 分支、不读品种名）。

    未登记的品类/层 → ``UNKNOWN``（不阻断流水线，也不编一个锚出来）。
    """
    return {
        "layer_0_anchor_primary": primary_anchor_or_unknown(asset_class, LAYER_L0),
        "layer_3_5_anchor_primary": primary_anchor_or_unknown(asset_class, LAYER_L3_5),
        "layer_4_anchor_primary": primary_anchor_or_unknown(asset_class, LAYER_L4),
        "layer_5_anchor_primary": primary_anchor_or_unknown(asset_class, LAYER_L5),
    }


def _flip_level(inp: EngineInput) -> float | None:
    """Gamma flip 价位（`CapitalFlow.gex_flip_level`）；缺资金上下文/缺该字段 → ``None``。"""
    if inp.capital is None:
        return None
    return inp.capital.gex_flip_level


def _anchor_odds_factor(
    direction: Direction,
    anchor: FundamentalAnchor | None,
    thresholds: Thresholds,
) -> float:
    """锚定冲突（CONFLICT）才抬赔率门槛（卡 8-7）；`UNKNOWN`/`ALIGNED` → 1.0（默认中性）。"""
    if evaluate_anchor(direction, anchor, thresholds).status == "CONFLICT":
        return thresholds.anchor_conflict_odds_multiplier
    return 1.0


def _anchor_position_factor(status: AnchorStatus, thresholds: Thresholds) -> float:
    """锚定冲突（CONFLICT）才降仓位（卡 8-7）；其余状态 → 1.0（默认中性）。"""
    if status == "CONFLICT":
        return thresholds.anchor_conflict_position_multiplier
    return 1.0


def _resolve_direction(
    fuel: FuelStructure,
    odds: OddsView,
    thresholds: Thresholds,
    allowed: tuple[Direction, ...],
    *,
    anchor: FundamentalAnchor | None = None,
) -> tuple[Direction, float] | str:
    """方向与赔率：任一步不成立就返回早退原因（字符串），避免流水线里堆 return。"""
    direction = DIRECTION_BY_ASYMMETRY.get(odds.asymmetry)
    if direction is None:
        return "L3_NO_DIRECTIONAL_BIAS"

    if direction not in allowed:
        return "L0_DIRECTION_NOT_ALLOWED"

    ratio = fuel.asymmetry_ratio
    if ratio is None or ratio <= 0.0:
        return "L5_ODDS_UNAVAILABLE"

    odds_ratio = ratio if direction == "LONG" else 1.0 / ratio
    effective = thresholds.odds_threshold * _anchor_odds_factor(
        direction, anchor, thresholds
    )
    if odds_ratio < effective:
        return "L5_ODDS_BELOW_THRESHOLD"
    return direction, odds_ratio


def _reward_risk(price: float, exits: ExitPlan) -> float | None:
    """赚赔比 = |止盈距离| ÷ |止损距离|；算不出来（无止盈 / 止损距离非正）返回 ``None``。

    ``None`` 表示「这条口径在这里不适用」，调用方必须原样放行——否则会用一个
    算不出来的比值把交易拒掉（卡 7-6 D2）。
    """
    if exits.take_profit is None:
        return None
    risk = abs(price - exits.stop_loss)
    if risk <= 0.0:
        return None
    return abs(exits.take_profit - price) / risk


def _exit_gate(price: float, exits: ExitPlan, thresholds: Thresholds) -> str | None:
    """L8 之后、L7 之前的赚赔比闸门；不到 ``min_reward_risk`` 就给出早退原因。"""
    reward_risk = _reward_risk(price, exits)
    if reward_risk is None or reward_risk >= thresholds.min_reward_risk:
        return None
    return "L8_REWARD_RISK_BELOW_MIN"


def _with_portfolio(plan: TradePlan, context: PortfolioContext | None) -> TradePlan:
    """L11 组合层：未注入上下文时原样返回（单品种行为不变）。"""
    if context is None:
        return plan
    verdict = evaluate_portfolio((plan,), context.params, context.state)[0]
    adjusted = apply_portfolio_limits((plan,), context.params, context.state)[0]
    label = f"scale={verdict.scale:.2f}|{verdict.reason}"
    return replace(
        adjusted, reasoning={**adjusted.reasoning, "layer_11_portfolio": label}
    )


def _precheck(
    inp: EngineInput,
    params: InstrumentParams,
    thresholds: Thresholds,
    event: PricingVerdict | None,
) -> str | None:
    """进入逐层判定前的三道闸：数据质量 → L0 方向许可 → L2 未定价事件。

    返回 ``None`` 表示放行；返回字符串即 ``NO_TRADE`` 原因。
    （卡 7-6 把 L2 并进来以腾出 ``run_pipeline`` 的 return 名额，避免 ``PLR0911``；
    判定顺序与并入前完全一致。）
    """
    if not quality_gate(
        inp.quality,
        max_staleness_s=thresholds.max_staleness_s,
        min_completeness=thresholds.min_completeness,
    ):
        return "DATA_QUALITY_BELOW_GATE"
    if not evaluate_trend(inp.macro, thresholds).allowed_directions:
        return "L0_TREND_BLOCKS"
    if (
        event is not None
        and event.kind == "unpriced"
        and params.reduce_on_high_surprise
    ):
        return "L2_UNPRICED_EVENT"
    return None


def _market_state(inp: EngineInput, thresholds: Thresholds) -> MarketState | None:
    """L0.5：样本足够才算状态；不足时返回 None（不阻断，但 reasoning 标记 SKIPPED）。

    为什么不直接抛错：短序列在纸交易/回测早期很常见，
    层函数本身仍然严格报错（``compute_adx`` 要求 ≥2*period），流水线只负责降级留痕。
    """
    if len(inp.bars) < 2 * ADX_PERIOD:
        return None
    return evaluate_market_state(inp.bars, thresholds)


def _head_reasoning(
    trend: TrendResult, state: MarketState | None, event: PricingVerdict | None
) -> dict[str, str]:
    """L0 之前就早退时也要留痕：把已经算出来的三层标签带出（未算的层不补、不猜）。"""
    return {
        "layer_0_trend": _trend_label(trend),
        "layer_0_5_state": _state_label(state),
        "layer_2_event": event.kind if event is not None else "NO_EVENT",
    }


def _mid_reasoning(  # noqa: PLR0913  # reason: 早退留痕把 L0~L5 已算出的结果打包，逐项传参便于单测与审计
    trend: TrendResult,
    state: MarketState | None,
    event: PricingVerdict | None,
    *,
    odds: OddsView,
    flow: FlowVerdict | None,
    fragility: FragilityResult,
) -> dict[str, str]:
    """L5 及之前早退时已评估的层标签（L3.5 / L5 赔率 / L6 需要方向与确认，故不在内）。"""
    return {
        **_head_reasoning(trend, state, event),
        "layer_3_fuel": odds.asymmetry,
        "layer_3_6_fragility": _fragility_label(fragility),
        "layer_4_capital": flow.label if flow is not None else "NO_FLOW",
        "layer_5_alerts": str(len(odds.alerts)),
    }


def _trend_label(trend: TrendResult) -> str:
    """reasoning 里的 L0 标签：降级必须显式可见，不能悄悄放行。"""
    return f"{trend.trend}|DEGRADED" if trend.degraded else trend.trend


def _state_label(state: MarketState | None) -> str:
    """reasoning 里的 L0.5 标签：ADX + 结构 + 市况。"""
    if state is None:
        return "SKIPPED"
    regime = classify_regime(state.adx_14)
    return f"{state.trend_direction}|ADX={state.adx_14:.1f}|{regime}"


def _fragility_label(fragility: FragilityResult) -> str:
    """reasoning 里的 L3.6 标签：整体缺输入写 SKIPPED，证据不全标 PARTIAL，螺旋触发标 SPIRAL。"""
    if fragility.reason == NO_INPUT:
        return "SKIPPED|NO_INPUT"
    suffix = "" if fragility.assessed else "|PARTIAL"
    if fragility.spiral:
        suffix = f"{suffix}|SPIRAL"
    return f"{fragility.label} x{fragility.position_multiplier:.2f}{suffix}"


def _deadline(timestamp: str, params: InstrumentParams) -> str | None:
    if params.time_stop_days <= 0:
        return None
    try:
        started = datetime.fromisoformat(timestamp)
    except ValueError:
        return None
    return (started + timedelta(days=params.time_stop_days)).isoformat()


def _blocked(
    reason: str, *, symbol: str, timestamp: str, reasoning: Mapping[str, str]
) -> TradePlan:
    """不出计划：只记录为什么不做（卡 9-27 起同时留下已评估层的 reasoning）。"""
    return _empty_plan(
        symbol=symbol,
        timestamp=timestamp,
        decision="NO_TRADE",
        reason=reason,
        reasoning=reasoning,
    )


def _waiting(
    reason: str, *, symbol: str, timestamp: str, reasoning: Mapping[str, str]
) -> TradePlan:
    """等待人工确认：条件还没成立，不是「不做」。"""
    return _empty_plan(
        symbol=symbol,
        timestamp=timestamp,
        decision="WAIT_CONFIRMATION",
        reason=reason,
        reasoning=reasoning,
    )


def _empty_plan(
    *,
    symbol: str,
    timestamp: str,
    decision: Decision,
    reason: str,
    reasoning: Mapping[str, str],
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
        reasoning=dict(reasoning),
    )
