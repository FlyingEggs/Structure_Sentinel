"""引擎流水线：早退顺序、活跃路径与可审计理由。"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from structure_sentinel.engine.layers.market_state import ADX_PERIOD
from structure_sentinel.engine.pipeline import (
    _anchor_primaries,
    _exit_gate,
    _flip_level,
    _resolve_direction,
    _reward_risk,
    run_pipeline,
)
from structure_sentinel.models.analysis import FuelStructure, OddsView
from structure_sentinel.models.contracts import (
    DEFAULT_CONSTRAINTS,
    DEFAULT_QUALITY,
    CapitalFlow,
    DataQuality,
    EngineInput,
    EventWindow,
    ExitPlan,
    InstrumentParams,
    MacroState,
    PortfolioContext,
    PortfolioParams,
    PortfolioState,
    PriceBar,
    TradeState,
)
from structure_sentinel.models.market import (
    EventPricing,
    FragilityInput,
    FundamentalAnchor,
    FundingFlowSnapshot,
    LiquidationZone,
    MarketSnapshot,
)
from structure_sentinel.services.adapters.btc import BTC_PARAMS
from structure_sentinel.services.thresholds import DEFAULT_THRESHOLDS, Thresholds

AS_OF = "2025-12-10T20:30:00Z"
PRICE = 100.0
SHORT_BIAS_ZONES = (
    LiquidationZone(price=110.0, notional_usd=100_000_000.0, side="short"),
    LiquidationZone(price=90.0, notional_usd=400_000_000.0, side="long"),
)
BARS = (
    PriceBar(close=100.2, volume=100.0),
    PriceBar(close=100.1, volume=100.0),
    PriceBar(close=99.9, volume=300.0),
)
LONG_BIAS_ZONES = (
    LiquidationZone(price=110.0, notional_usd=400_000_000.0, side="short"),
    LiquidationZone(price=90.0, notional_usd=100_000_000.0, side="long"),
)
# —— 卡 7-6：赚赔比（R:R）下限 ——
# PRICE=100、BTC stop_distance_pct=2% → risk 恒为 2；做空时 target = 下方最近燃料区，
# 因此「下方燃料区离多近」直接决定 R:R；下方体量足够大以保证方向仍是 SHORT。
RR_SHORT_ZONES = (
    LiquidationZone(price=110.0, notional_usd=100_000_000.0, side="short"),
    LiquidationZone(price=99.5, notional_usd=400_000_000.0, side="long"),
)
RR_BOUNDARY_ZONES = (
    LiquidationZone(price=110.0, notional_usd=100_000_000.0, side="short"),
    LiquidationZone(price=97.0, notional_usd=400_000_000.0, side="long"),
)
DXY_RISE_MACRO = MacroState(dxy=98.9, dxy_change_pct=0.7, us10y_yield=4.9)
# 单调上行序列的 +DM 恒为正、-DM 恒为 0 → 每根 DX = 100 → ADX = 100
RISING_ADX = 100.0


def _rising_bars(count: int) -> tuple[PriceBar, ...]:
    """构造单调上行 OHLC（每根高/低/收各抬 1；末两根放量以满足 L6）。"""
    return tuple(
        PriceBar(
            close=100.0 + index,
            volume=300.0 if index >= count - 2 else 100.0,
            high=100.5 + index,
            low=99.5 + index,
        )
        for index in range(count)
    )


def _input(
    *,
    zones: tuple[LiquidationZone, ...] = SHORT_BIAS_ZONES,
    event: EventPricing | None = None,
    bars: tuple[PriceBar, ...] = BARS,
    quality: DataQuality = DEFAULT_QUALITY,
    macro: MacroState | None = None,
) -> EngineInput:
    return EngineInput(
        market=MarketSnapshot(as_of=AS_OF, price=PRICE, zones=zones, event=event),
        macro=macro,
        constraints=DEFAULT_CONSTRAINTS,
        quality=quality,
        bars=bars,
    )


def test_active_path_produces_trade_plan() -> None:
    """活跃路径：空头偏好 → 止损在上、目标取下方燃料区、仓位按风险预算。"""
    plan = run_pipeline(_input(), BTC_PARAMS, DEFAULT_THRESHOLDS)

    assert plan.decision == "TRADE"
    assert plan.direction == "SHORT"
    assert plan.symbol == BTC_PARAMS.symbol
    assert plan.timestamp == AS_OF
    assert plan.order_type == "LIMIT"
    # 卡 9-40：`_input()` 缺 L4（capital/funding）与 L3.6（fragility）→ LOW → 置信度 ×0.45（1.0 → 0.45）
    assert plan.confidence == pytest.approx(0.45)
    assert plan.entry_price == pytest.approx(PRICE)
    assert plan.stop_loss == pytest.approx(102.0)
    assert plan.take_profit == pytest.approx(90.0)
    assert plan.position_size_pct == pytest.approx(0.10)
    assert plan.leverage == pytest.approx(1.0)
    assert plan.max_holding_deadline is not None
    assert plan.max_holding_deadline.startswith("2025-12-15")


# —— 卡 8-6：新契约字段在流水线里是惰性的（零行为变更） ————————————————————————


def test_fuel_type_tags_do_not_change_the_plan() -> None:
    """给全部 zone 标上 GAMMA_HEDGE：8-6 不消费它，TradePlan 必须与基线逐字段相等。"""
    baseline = run_pipeline(_input(), BTC_PARAMS, DEFAULT_THRESHOLDS)
    tagged = tuple(replace(zone, fuel_type="GAMMA_HEDGE") for zone in SHORT_BIAS_ZONES)

    assert (
        run_pipeline(_input(zones=tagged), BTC_PARAMS, DEFAULT_THRESHOLDS) == baseline
    )


def test_fundamental_anchor_does_not_change_numbers_at_default_thresholds() -> None:
    """填满基本面锚（8-7 默认倍率 1.0）：除审计标签外，TradePlan 与基线逐字段相等。"""
    baseline = run_pipeline(_input(), BTC_PARAMS, DEFAULT_THRESHOLDS)
    anchored = replace(
        _input(),
        fundamental_anchor=FundamentalAnchor(
            valuation_percentile=72.0,
            earnings_revision_direction="DOWN",
            analyst_target_dispersion=0.35,
            cash_flow_visibility="LOW",
        ),
    )

    with_anchor = run_pipeline(anchored, BTC_PARAMS, DEFAULT_THRESHOLDS)

    assert replace(with_anchor, reasoning={}) == replace(baseline, reasoning={})
    assert with_anchor.reasoning["layer_3_5_anchor"] == "ALIGNED"
    assert baseline.reasoning["layer_3_5_anchor"] == "UNKNOWN"


def test_spiral_trigger_does_not_change_numbers_at_default_thresholds() -> None:
    """螺旋触发（默认倍率 1.0）：除 `|SPIRAL` 审计标签外，TradePlan 与基线逐字段相等。"""
    benign = FragilityInput(
        compression_percentile=50.0,
        crowding_percentile=50.0,
        deviation_percentile=50.0,
    )
    baseline = run_pipeline(
        replace(_input(), fragility=benign), BTC_PARAMS, DEFAULT_THRESHOLDS
    )
    with_spiral = run_pipeline(
        replace(_input(), fragility=replace(benign, spiral_trigger=True)),
        BTC_PARAMS,
        DEFAULT_THRESHOLDS,
    )

    assert replace(with_spiral, reasoning={}) == replace(baseline, reasoning={})
    assert with_spiral.reasoning["layer_3_6_fragility"] == "STABLE x1.00|SPIRAL"
    assert baseline.reasoning["layer_3_6_fragility"] == "STABLE x1.00"


def test_reasoning_covers_each_active_layer() -> None:
    """决策依据必须逐层可审计（缺层就不许出 TRADE）。"""
    plan = run_pipeline(_input(), BTC_PARAMS, DEFAULT_THRESHOLDS)

    assert set(plan.reasoning) >= {
        "layer_0_trend",
        "layer_0_5_state",
        "layer_2_event",
        "layer_3_fuel",
        "layer_5_odds",
        "layer_6_confirmation",
        "layer_7_position",
        "layer_8_exit",
    }


def test_reasoning_uses_stable_tokens() -> None:
    """没有事件/资金时写 NO_EVENT / NO_FLOW，确认信号用固定分隔符。"""
    plan = run_pipeline(_input(), BTC_PARAMS, DEFAULT_THRESHOLDS)

    assert plan.reasoning["layer_2_event"] == "NO_EVENT"
    assert plan.reasoning["layer_4_capital"] == "NO_FLOW"
    assert plan.reasoning["layer_6_confirmation"] == "VOLUME_EXPANSION,RETEST_HELD"
    assert plan.reasoning["layer_5_alerts"] == "0"


def test_degraded_macro_is_visible_in_reasoning() -> None:
    """缺宏观时放行，但 reasoning 必须写明 DEGRADED（事后能查"这次没看宏观"）。"""
    plan = run_pipeline(_input(), BTC_PARAMS, DEFAULT_THRESHOLDS)

    assert plan.decision == "TRADE"
    assert plan.reasoning["layer_0_trend"] == "RANGE|DEGRADED"


def test_short_series_skips_market_state() -> None:
    """样本不足 2*period 时 L0.5 记 SKIPPED，而不是抛错阻塞整条链路。"""
    plan = run_pipeline(_input(), BTC_PARAMS, DEFAULT_THRESHOLDS)

    assert plan.reasoning["layer_0_5_state"] == "SKIPPED"


def test_market_state_is_reported_for_long_series() -> None:
    """样本足够时 reasoning 必须带结构 + ADX + 市况。"""
    plan = run_pipeline(
        _input(bars=_rising_bars(2 * ADX_PERIOD)), BTC_PARAMS, DEFAULT_THRESHOLDS
    )

    assert plan.reasoning["layer_0_5_state"] == f"UP|ADX={RISING_ADX:.1f}|TREND"


def test_portfolio_layer_is_skipped_without_context() -> None:
    """未注入组合上下文时 L11 记 SKIPPED（单品种行为完全不变）。"""
    plan = run_pipeline(_input(), BTC_PARAMS, DEFAULT_THRESHOLDS)

    assert plan.reasoning["layer_11_portfolio"] == "SKIPPED"
    assert plan.position_size_pct == pytest.approx(0.10)


def test_portfolio_layer_scales_oversized_plan_by_total_risk() -> None:
    """默认组合上限下：单品种 10% 敞口未超 10% 上限，但 10% > 总上限 6% → 按比例缩到 6%。"""
    ctx = PortfolioContext()
    plan = run_pipeline(
        replace(_input(), portfolio=ctx), BTC_PARAMS, DEFAULT_THRESHOLDS
    )

    assert plan.decision == "TRADE"
    assert plan.position_size_pct == pytest.approx(0.06)
    assert plan.reasoning["layer_11_portfolio"] == "scale=0.60|PORTFOLIO_TOTAL_RISK"


def test_portfolio_layer_rejects_when_open_risk_breaks_single_limit() -> None:
    """已有持仓风险 + 新敞口超过单品种上限（10%）→ 一票否决。"""
    ctx = PortfolioContext(state=PortfolioState(open_risks=(("BTCUSDT", 0.05),)))
    plan = run_pipeline(
        replace(_input(), portfolio=ctx), BTC_PARAMS, DEFAULT_THRESHOLDS
    )

    assert plan.decision == "NO_TRADE"
    assert plan.no_trade_reason == "SINGLE_INSTRUMENT_EXPOSURE"


RELAXED = PortfolioParams(
    max_total_risk_pct=2.0, max_single_instrument_pct=2.0, max_correlated_pct=2.0
)


def test_portfolio_layer_scales_within_limits() -> None:
    """放宽三条上限后放行，并把裁决写进 reasoning。"""
    ctx = PortfolioContext(params=RELAXED)
    plan = run_pipeline(
        replace(_input(), portfolio=ctx), BTC_PARAMS, DEFAULT_THRESHOLDS
    )

    assert plan.decision == "TRADE"
    assert plan.reasoning["layer_11_portfolio"] == "scale=1.00|WITHIN_LIMITS"


def test_portfolio_layer_applies_correlation_zero() -> None:
    """相关性归零时仓位再打对折（0.10 → 0.05）。"""
    ctx = PortfolioContext(params=RELAXED, state=PortfolioState(correlation_zero=True))
    plan = run_pipeline(
        replace(_input(), portfolio=ctx), BTC_PARAMS, DEFAULT_THRESHOLDS
    )

    assert plan.position_size_pct == pytest.approx(0.05)
    assert "CORRELATION_ZERO" in plan.reasoning["layer_11_portfolio"]


def test_macro_blocks_long_direction() -> None:
    """DXY 上行 + 高利率只允许做空；多头偏好必须被 L0 拦下。"""
    plan = run_pipeline(
        _input(zones=LONG_BIAS_ZONES, macro=DXY_RISE_MACRO),
        BTC_PARAMS,
        DEFAULT_THRESHOLDS,
    )

    assert plan.decision == "NO_TRADE"
    assert plan.no_trade_reason == "L0_DIRECTION_NOT_ALLOWED"


def test_macro_conflict_blocks_all_directions() -> None:
    """多空同时被禁 → L0_TREND_BLOCKS（不去猜一个方向）。"""
    conflicting = replace(DXY_RISE_MACRO, policy_stance="DOVISH", weekly_trend="UP")

    plan = run_pipeline(_input(macro=conflicting), BTC_PARAMS, DEFAULT_THRESHOLDS)

    assert plan.decision == "NO_TRADE"
    assert plan.no_trade_reason == "L0_TREND_BLOCKS"


def test_macro_allows_short_direction() -> None:
    """ "只允许做空"时，空头偏好照常出计划（L0 不能误伤正确方向）。"""
    plan = run_pipeline(_input(macro=DXY_RISE_MACRO), BTC_PARAMS, DEFAULT_THRESHOLDS)

    assert plan.decision == "TRADE"
    assert plan.direction == "SHORT"
    assert plan.reasoning["layer_0_trend"] == "DOWN"


def test_stale_data_blocks_before_any_layer() -> None:
    """数据质量不达标时最先早退。"""
    plan = run_pipeline(
        _input(quality=DataQuality(staleness_seconds=999.0)),
        BTC_PARAMS,
        DEFAULT_THRESHOLDS,
    )

    assert plan.decision == "NO_TRADE"
    assert plan.no_trade_reason == "DATA_QUALITY_BELOW_GATE"


def test_unpriced_event_blocks_when_configured() -> None:
    """未被定价的事件在 reduce_on_high_surprise 打开时早退。"""
    event = EventPricing(
        event="CPI", consensus_expected=0.2, market_implied_probability=0.30
    )

    plan = run_pipeline(_input(event=event), BTC_PARAMS, DEFAULT_THRESHOLDS)

    assert plan.decision == "NO_TRADE"
    assert plan.no_trade_reason == "L2_UNPRICED_EVENT"


def test_no_directional_bias_blocks() -> None:
    """只有单侧燃料时无法给出方向，必须早退而不是硬猜。"""
    zones = (LiquidationZone(price=110.0, notional_usd=1e8, side="short"),)

    plan = run_pipeline(_input(zones=zones), BTC_PARAMS, DEFAULT_THRESHOLDS)

    assert plan.decision == "NO_TRADE"
    assert plan.no_trade_reason == "L3_NO_DIRECTIONAL_BIAS"


def test_odds_below_threshold_blocks() -> None:
    """赔率门槛是引擎口径，调高后必须拦住。"""
    thresholds = replace(DEFAULT_THRESHOLDS, odds_threshold=10.0)

    plan = run_pipeline(_input(), BTC_PARAMS, thresholds)

    assert plan.decision == "NO_TRADE"
    assert plan.no_trade_reason == "L5_ODDS_BELOW_THRESHOLD"


@pytest.mark.parametrize(
    "bars",
    [
        (PriceBar(close=100.0, volume=100.0),),
        (
            PriceBar(close=100.2, volume=100.0),
            PriceBar(close=100.1, volume=100.0),
            PriceBar(close=99.0, volume=300.0),
        ),
    ],
)
def test_unconfirmed_bars_wait_for_human(bars: tuple[PriceBar, ...]) -> None:
    """K 线不足或回踩失败时只给「等待确认」，不出交易计划。"""
    plan = run_pipeline(_input(bars=bars), BTC_PARAMS, DEFAULT_THRESHOLDS)

    assert plan.decision == "WAIT_CONFIRMATION"
    assert plan.no_trade_reason == "L6_NOT_CONFIRMED"


def test_thresholds_object_is_not_mutated() -> None:
    """引擎不得改写入参（阈值与参数都是不可变契约）。"""
    thresholds: Thresholds = DEFAULT_THRESHOLDS

    run_pipeline(_input(), BTC_PARAMS, thresholds)

    assert thresholds == DEFAULT_THRESHOLDS


def test_zero_time_stop_days_means_no_deadline() -> None:
    """时间止损为 0 表示不设截止，而不是算出一个过去的时刻。"""
    plan = run_pipeline(
        _input(), replace(BTC_PARAMS, time_stop_days=0), DEFAULT_THRESHOLDS
    )

    assert plan.decision == "TRADE"
    assert plan.max_holding_deadline is None


def test_unparsable_timestamp_means_no_deadline() -> None:
    """快照时间无法解析时宁可不给截止，也不瞎猜。"""
    inp = _input()
    broken = replace(inp, market=replace(inp.market, as_of="not-a-timestamp"))

    plan = run_pipeline(broken, BTC_PARAMS, DEFAULT_THRESHOLDS)

    assert plan.max_holding_deadline is None


UNPRICED = EventPricing(
    event="CPI", consensus_expected=0.2, market_implied_probability=0.30
)
PRICED = EventPricing(
    event="CPI", consensus_expected=0.2, market_implied_probability=0.94
)
LONG_BIAS_ZONES = (
    LiquidationZone(price=110.0, notional_usd=400_000_000.0, side="short"),
    LiquidationZone(price=90.0, notional_usd=100_000_000.0, side="long"),
)
PlanFactory = Callable[[], tuple[EngineInput, InstrumentParams, Thresholds]]
BLOCK_CASES: dict[str, PlanFactory] = {
    "quality": lambda: (
        _input(quality=DataQuality(staleness_seconds=999.0)),
        BTC_PARAMS,
        DEFAULT_THRESHOLDS,
    ),
    "event": lambda: (_input(event=UNPRICED), BTC_PARAMS, DEFAULT_THRESHOLDS),
    "bias": lambda: (
        _input(zones=(LiquidationZone(price=110.0, notional_usd=1e8, side="short"),)),
        BTC_PARAMS,
        DEFAULT_THRESHOLDS,
    ),
    "odds": lambda: (
        _input(),
        BTC_PARAMS,
        replace(DEFAULT_THRESHOLDS, odds_threshold=10.0),
    ),
    "confirm": lambda: (
        _input(bars=(PriceBar(close=100.0, volume=100.0),)),
        BTC_PARAMS,
        DEFAULT_THRESHOLDS,
    ),
}


@pytest.mark.parametrize("case", sorted(BLOCK_CASES))
def test_blocked_plans_keep_identity(case: str) -> None:
    """早退也必须带正确的品种与时间戳（审计要求，不允许 None）。"""
    builder = BLOCK_CASES[case]
    inp, params, thresholds = builder()

    plan = run_pipeline(inp, params, thresholds)

    assert plan.symbol == params.symbol
    assert plan.timestamp == AS_OF
    assert plan.decision in {"NO_TRADE", "WAIT_CONFIRMATION"}
    assert plan.direction == "NONE"
    assert plan.confidence == pytest.approx(0.0)
    assert plan.order_type == "LIMIT"
    assert plan.entry_price is None and plan.stop_loss is None
    # 卡 9-27：早退也要逐层留痕（只含已评估层，不给没走到的层补假值）
    assert "layer_0_trend" in plan.reasoning
    assert "layer_7_position" not in plan.reasoning


def test_early_exit_reasoning_keeps_only_evaluated_layers() -> None:
    """卡 9-27：早退 reasoning 逐层累积——预检早退只有 L0/L0.5/L2，L5 早退多出 L3~L5 预警数。"""
    head_inp, head_params, head_thresholds = BLOCK_CASES["quality"]()
    head = run_pipeline(head_inp, head_params, head_thresholds)
    assert head.reasoning == {
        "layer_0_trend": "RANGE|DEGRADED",
        "layer_0_5_state": "SKIPPED",
        "layer_2_event": "NO_EVENT",
    }

    mid_inp, mid_params, mid_thresholds = BLOCK_CASES["bias"]()
    mid = run_pipeline(mid_inp, mid_params, mid_thresholds)
    assert mid.reasoning == {
        "layer_0_trend": "RANGE|DEGRADED",
        "layer_0_5_state": "SKIPPED",
        "layer_2_event": "NO_EVENT",
        "layer_3_fuel": "unknown",
        "layer_3_6_fragility": "SKIPPED|NO_INPUT",
        "layer_4_capital": "NO_FLOW",
        "layer_5_alerts": "0",
    }

    wait_inp, wait_params, wait_thresholds = BLOCK_CASES["confirm"]()
    wait = run_pipeline(wait_inp, wait_params, wait_thresholds)
    assert wait.decision == "WAIT_CONFIRMATION"
    assert wait.reasoning == {
        "layer_0_trend": "RANGE|DEGRADED",
        "layer_0_5_state": "SKIPPED",
        "layer_2_event": "NO_EVENT",
        "layer_3_fuel": "down_side_heavy",
        "layer_3_6_fragility": "SKIPPED|NO_INPUT",
        "layer_4_capital": "NO_FLOW",
        "layer_5_alerts": "0",
        "layer_3_5_anchor": "UNKNOWN",
        "layer_5_odds": "4.000",
        "layer_6_confirmation": "INSUFFICIENT_BARS",
    }


def test_precheck_early_exit_keeps_state_and_event_labels() -> None:
    """卡 9-40 变异复跑：预检早退也要带出**真实** L0.5 状态与 L2 事件标签（不许退化成 SKIPPED/NO_EVENT）。"""
    inp = _input(
        quality=DataQuality(staleness_seconds=999.0),
        bars=_rising_bars(2 * ADX_PERIOD),
        event=PRICED,
    )

    plan = run_pipeline(inp, BTC_PARAMS, DEFAULT_THRESHOLDS)

    assert plan.no_trade_reason == "DATA_QUALITY_BELOW_GATE"
    assert plan.reasoning == {
        "layer_0_trend": "RANGE|DEGRADED",
        "layer_0_5_state": f"UP|ADX={RISING_ADX:.1f}|TREND",
        "layer_2_event": "priced",
    }


def test_direction_early_exit_keeps_state_event_and_capital_labels() -> None:
    """L3 无方向偏置早退时，L0.5 状态 / L2 事件 / L4 资金标签同样必须是真实值。"""
    funding = FundingFlowSnapshot(
        funding_rate=0.0001,
        short_liquidation_share=0.20,
        cvd=5_000_000.0,
        etf_net_flow_usd=200_000_000.0,
        etf_net_flow_positive_days=2,
    )
    base = _input(
        zones=(LiquidationZone(price=110.0, notional_usd=1e8, side="short"),),
        bars=_rising_bars(2 * ADX_PERIOD),
        event=PRICED,
    )
    inp = replace(base, market=replace(base.market, funding=funding))

    plan = run_pipeline(inp, BTC_PARAMS, DEFAULT_THRESHOLDS)

    assert plan.no_trade_reason == "L3_NO_DIRECTIONAL_BIAS"
    assert plan.reasoning["layer_0_5_state"] == f"UP|ADX={RISING_ADX:.1f}|TREND"
    assert plan.reasoning["layer_2_event"] == "priced"
    assert plan.reasoning["layer_4_capital"] == "accumulation"


def test_confirmation_wait_keeps_rich_mid_labels() -> None:
    """L6 未确认（等确认）时，同一条 reasoning 里的 L0.5 / L2 / L4 标签也必须真实。"""
    funding = FundingFlowSnapshot(
        funding_rate=0.0001,
        short_liquidation_share=0.20,
        cvd=5_000_000.0,
        etf_net_flow_usd=200_000_000.0,
        etf_net_flow_positive_days=2,
    )
    flat_volume = tuple(
        PriceBar(
            close=100.0 + index, high=100.5 + index, low=99.5 + index, volume=100.0
        )
        for index in range(2 * ADX_PERIOD)
    )
    base = _input(bars=flat_volume, event=PRICED)
    inp = replace(base, market=replace(base.market, funding=funding))

    plan = run_pipeline(inp, BTC_PARAMS, DEFAULT_THRESHOLDS)

    assert plan.decision == "WAIT_CONFIRMATION"
    assert plan.no_trade_reason == "L6_NOT_CONFIRMED"
    assert plan.reasoning["layer_0_5_state"] == f"UP|ADX={RISING_ADX:.1f}|TREND"
    assert plan.reasoning["layer_2_event"] == "priced"
    assert plan.reasoning["layer_4_capital"] == "accumulation"


def test_long_side_path_mirrors_short() -> None:
    """上方燃料更厚时反向成立：多单、止损在下、目标上方清算区。"""
    plan = run_pipeline(_input(zones=LONG_BIAS_ZONES), BTC_PARAMS, DEFAULT_THRESHOLDS)

    assert plan.decision == "TRADE"
    assert plan.direction == "LONG"
    assert plan.stop_loss == pytest.approx(98.0)
    assert plan.take_profit == pytest.approx(110.0)


def test_l2_uses_passed_thresholds() -> None:
    """L2 必须吃传入阈值（默认 0.90 判 priced，0.99 判 partially）。"""
    thresholds = replace(DEFAULT_THRESHOLDS, priced_probability=0.99)

    plan = run_pipeline(_input(event=PRICED), BTC_PARAMS, thresholds)

    assert plan.decision == "TRADE"
    assert plan.reasoning["layer_2_event"] == "partially_priced"


def test_l4_uses_passed_thresholds() -> None:
    """L4 必须吃传入阈值：把爆仓阈值降到 0.1 后标签从建仓变矛盾。"""
    funding = FundingFlowSnapshot(
        funding_rate=0.0001,
        short_liquidation_share=0.20,
        cvd=5_000_000.0,
        etf_net_flow_usd=200_000_000.0,
        etf_net_flow_positive_days=2,
    )
    base = replace(_input(), market=replace(_input().market, funding=funding))
    squeezed = replace(DEFAULT_THRESHOLDS, squeeze_short_liquidation_share=0.1)

    assert (
        run_pipeline(base, BTC_PARAMS, DEFAULT_THRESHOLDS).reasoning["layer_4_capital"]
        == "accumulation"
    )
    assert (
        run_pipeline(base, BTC_PARAMS, DEFAULT_THRESHOLDS).reasoning["layer_5_alerts"]
        == "1"
    )
    assert (
        run_pipeline(base, BTC_PARAMS, squeezed).reasoning["layer_4_capital"]
        == "conflict"
    )


def test_l4_reads_capital_when_funding_is_absent() -> None:
    """卡 8-14：没有 funding 时 L4 用 capital（conflict + degraded）⇒ 不发 review 告警。"""
    plan = run_pipeline(
        replace(_input(), capital=CapitalFlow(put_call_ratio=0.63)),
        BTC_PARAMS,
        DEFAULT_THRESHOLDS,
    )

    assert plan.reasoning["layer_4_capital"] == "conflict"
    assert plan.reasoning["layer_5_alerts"] == "0"


def test_l4_prefers_funding_over_capital() -> None:
    """funding 非空时 capital 不介入：标签仍由 funding 决定（完整五项 → accumulation）。"""
    funding = FundingFlowSnapshot(
        funding_rate=0.0001,
        short_liquidation_share=0.20,
        cvd=5_000_000.0,
        etf_net_flow_usd=200_000_000.0,
        etf_net_flow_positive_days=2,
    )
    inp = replace(
        _input(),
        market=replace(_input().market, funding=funding),
        capital=CapitalFlow(put_call_ratio=0.63),
    )

    assert (
        run_pipeline(inp, BTC_PARAMS, DEFAULT_THRESHOLDS).reasoning["layer_4_capital"]
        == "accumulation"
    )


def test_true_conflict_still_raises_flow_alert() -> None:
    """真矛盾（五项齐全但不一致）仍发 flow_conflict 告警（告警数 1），降级才不发。"""
    funding = FundingFlowSnapshot(
        funding_rate=0.0001,
        short_liquidation_share=0.20,
        cvd=5_000_000.0,
        etf_net_flow_usd=200_000_000.0,
        etf_net_flow_positive_days=1,
    )
    inp = replace(_input(), market=replace(_input().market, funding=funding))
    plan = run_pipeline(inp, BTC_PARAMS, DEFAULT_THRESHOLDS)

    assert plan.reasoning["layer_4_capital"] == "conflict"
    assert plan.reasoning["layer_5_alerts"] == "1"


def test_l5_uses_passed_thresholds() -> None:
    """放宽到 10 倍容差后不对称判定失效，必须早退而不是硬给方向。"""
    thresholds = replace(DEFAULT_THRESHOLDS, asymmetry_tolerance=10.0)

    plan = run_pipeline(_input(), BTC_PARAMS, thresholds)

    assert plan.no_trade_reason == "L3_NO_DIRECTIONAL_BIAS"


def test_l6_uses_passed_thresholds() -> None:
    """把回踩容差收紧到 0 后，收盘必须站稳现价才算确认。"""
    thresholds = replace(DEFAULT_THRESHOLDS, retest_tolerance_pct=0.0)

    plan = run_pipeline(_input(), BTC_PARAMS, thresholds)

    assert plan.decision == "WAIT_CONFIRMATION"


def test_confidence_scales_with_odds() -> None:
    """置信度 = 赔率 ÷ 3 封顶 1，再乘证据折扣（卡 9-40）；赔率 1.6 → 0.533 × 0.45（LOW）= 0.24。"""
    zones = (
        LiquidationZone(price=110.0, notional_usd=250_000_000.0, side="short"),
        LiquidationZone(price=90.0, notional_usd=400_000_000.0, side="long"),
    )

    plan = run_pipeline(_input(zones=zones), BTC_PARAMS, DEFAULT_THRESHOLDS)

    assert plan.decision == "TRADE"
    assert plan.confidence == pytest.approx(0.24, abs=1e-4)


def test_odds_threshold_boundary_passes() -> None:
    """赔率恰好等于门槛时放行（门槛是「不低于」）。"""
    thresholds = replace(DEFAULT_THRESHOLDS, odds_threshold=4.0)

    plan = run_pipeline(_input(), BTC_PARAMS, thresholds)

    assert plan.decision == "TRADE"


def test_one_day_time_stop_still_has_deadline() -> None:
    """时间止损 1 天是合法值，不能被当成「不设止损」。"""
    plan = run_pipeline(
        _input(), replace(BTC_PARAMS, time_stop_days=1), DEFAULT_THRESHOLDS
    )

    assert plan.max_holding_deadline is not None
    assert plan.max_holding_deadline.startswith("2025-12-11")


NOW = datetime(2025, 12, 10, 20, 30, tzinfo=timezone.utc)
FOMC_WINDOW = EventWindow(
    name="FOMC",
    starts_at=(NOW - timedelta(minutes=5)).isoformat(),
    ends_at=(NOW + timedelta(minutes=5)).isoformat(),
)


def test_layers_9_and_10_are_skipped_without_context() -> None:
    """不给状态与时钟时保持纯 L2~L8 行为（可回测复用）。"""
    plan = run_pipeline(_input(), BTC_PARAMS, DEFAULT_THRESHOLDS)

    assert plan.reasoning["layer_9_discipline"] == "SKIPPED"
    assert plan.reasoning["layer_10_tail_risk"] == "SKIPPED"


def test_discipline_blocks_with_l9_reason() -> None:
    """L9 拦截时不出计划，原因码带 L9_ 前缀，且身份字段完整。"""
    plan = run_pipeline(
        _input(),
        BTC_PARAMS,
        DEFAULT_THRESHOLDS,
        trade_state=TradeState(trades_today=3),
        now=NOW,
    )

    assert plan.decision == "NO_TRADE"
    assert plan.no_trade_reason == "L9_TRADES_LIMIT"
    assert plan.symbol == BTC_PARAMS.symbol
    assert plan.timestamp == AS_OF
    # 卡 9-27：L9 早退时也带着 L0~L6 的逐层留痕（L7 及之后没评估，不补假值）
    assert plan.reasoning["layer_6_confirmation"] == "VOLUME_EXPANSION,RETEST_HELD"
    assert "layer_7_position" not in plan.reasoning


def test_cooldown_blocks_via_pipeline() -> None:
    """冷却未解除时同样在 L9 被拦住。"""
    state = TradeState(cooldown_until=(NOW + timedelta(minutes=30)).isoformat())

    plan = run_pipeline(
        _input(), BTC_PARAMS, DEFAULT_THRESHOLDS, trade_state=state, now=NOW
    )

    assert plan.no_trade_reason == "L9_COOLDOWN_ACTIVE"


def test_clock_without_state_is_tolerated() -> None:
    """只给时钟、不给状态时不能崩（纪律层按未启用处理）。"""
    plan = run_pipeline(_input(), BTC_PARAMS, DEFAULT_THRESHOLDS, now=NOW)

    assert plan.decision == "TRADE"
    assert plan.reasoning["layer_9_discipline"] == "SKIPPED"


def test_discipline_allows_and_records_ok() -> None:
    """L9 通过时要留下 OK 痕迹（审计需要）。"""
    plan = run_pipeline(
        _input(), BTC_PARAMS, DEFAULT_THRESHOLDS, trade_state=TradeState(), now=NOW
    )

    assert plan.decision == "TRADE"
    assert plan.reasoning["layer_9_discipline"] == "OK"


def test_blackout_halves_position_size() -> None:
    """L10 命中黑名单窗口：仓位按阈值乘数打折，并在理由里留痕。"""
    inp = replace(_input(), events=(FOMC_WINDOW,))

    plan = run_pipeline(
        inp, BTC_PARAMS, DEFAULT_THRESHOLDS, trade_state=TradeState(), now=NOW
    )

    assert plan.decision == "TRADE"
    assert plan.position_size_pct == pytest.approx(0.05)
    assert plan.reasoning["layer_10_tail_risk"] == "multiplier=0.50"


def test_blackout_multiplier_comes_from_thresholds() -> None:
    """乘数取引擎口径（阈值覆盖后必须生效，不能回落到默认 0.5）。"""
    inp = replace(_input(), events=(FOMC_WINDOW,))
    thresholds = replace(DEFAULT_THRESHOLDS, blackout_position_multiplier=0.25)

    plan = run_pipeline(inp, BTC_PARAMS, thresholds, trade_state=TradeState(), now=NOW)

    assert plan.position_size_pct == pytest.approx(0.025)
    assert plan.reasoning["layer_10_tail_risk"] == "multiplier=0.25"


def test_outside_blackout_keeps_full_size() -> None:
    """窗口之外仓位不变，乘数记为 1.00。"""
    inp = replace(_input(), events=(FOMC_WINDOW,))

    plan = run_pipeline(
        inp,
        BTC_PARAMS,
        DEFAULT_THRESHOLDS,
        trade_state=TradeState(),
        now=NOW + timedelta(hours=1),
    )

    assert plan.position_size_pct == pytest.approx(0.10)
    assert plan.reasoning["layer_10_tail_risk"] == "multiplier=1.00"


def test_near_zone_is_skipped_and_two_r_target_is_synthesized() -> None:
    """卡 7-7 起：最近区太近（0.5%）不再被 R:R 闸门拒，而是跳过它合成 2R 目标（R:R=2.0）。"""
    plan = run_pipeline(_input(zones=RR_SHORT_ZONES), BTC_PARAMS, DEFAULT_THRESHOLDS)

    assert plan.decision == "TRADE"
    assert plan.take_profit == pytest.approx(96.0)
    assert plan.reasoning["layer_8_exit"] == "stop=102.00|FIXED"


def test_reward_risk_boundary_passes() -> None:
    """R:R 恰好等于门槛（3/2 = 1.5）时放行 —— 门槛是「不低于」。"""
    plan = run_pipeline(_input(zones=RR_BOUNDARY_ZONES), BTC_PARAMS, DEFAULT_THRESHOLDS)

    assert plan.decision == "TRADE"
    assert plan.take_profit == pytest.approx(97.0)


def test_exit_gate_rejects_low_reward_risk() -> None:
    """闸门本身：R:R = 0.5/2 = 0.25 < 1.5 → `L8_REWARD_RISK_BELOW_MIN`（目标规则已保证 R:R，这是防御性不变量）。"""
    exits = ExitPlan(stop_loss=102.0, take_profit=100.5, deadline=None)

    assert _exit_gate(PRICE, exits, DEFAULT_THRESHOLDS) == "L8_REWARD_RISK_BELOW_MIN"


def test_exit_gate_uses_the_configured_threshold() -> None:
    """阈值真的生效：R:R=1.5 在默认（1.5）放行，抬到 1.6 必须被拒。"""
    exits = ExitPlan(stop_loss=102.0, take_profit=97.0, deadline=None)
    stricter = replace(DEFAULT_THRESHOLDS, min_reward_risk=1.6)

    assert _exit_gate(PRICE, exits, DEFAULT_THRESHOLDS) is None
    assert _exit_gate(PRICE, exits, stricter) == "L8_REWARD_RISK_BELOW_MIN"


@pytest.mark.parametrize(
    ("exits", "expected"),
    [
        (ExitPlan(stop_loss=102.0, take_profit=97.0, deadline=None), 1.5),
        # 止损距离 0.5% < 1%：任何「把 0 判成 1」的改动都会把它误当成「算不出来」
        (ExitPlan(stop_loss=99.5, take_profit=110.0, deadline=None), 20.0),
        (ExitPlan(stop_loss=102.0, take_profit=None, deadline=None), None),
        (ExitPlan(stop_loss=100.0, take_profit=97.0, deadline=None), None),
    ],
)
def test_reward_risk_helper_edges(exits: ExitPlan, expected: float | None) -> None:
    """算不出来（无止盈 / 止损距离为 0）返回 ``None``，闸门必须原样放行而不是拒绝。"""
    actual = _reward_risk(PRICE, exits)

    if expected is None:
        assert actual is None
        assert _exit_gate(PRICE, exits, DEFAULT_THRESHOLDS) is None
    else:
        assert actual == pytest.approx(expected)
        assert _exit_gate(PRICE, exits, DEFAULT_THRESHOLDS) is None


# —— 卡 7-6 附带补强：batch26 里选中的测试没覆盖到的断言（变异回填）——
EMPTY_FUEL = FuelStructure(
    nearest_above=None,
    nearest_below=None,
    zones=(),
    unconsumed_above_usd=0.0,
    unconsumed_below_usd=0.0,
    asymmetry_ratio=None,
    notes=(),
)
UP_HEAVY_ODDS = OddsView(
    asymmetry="up_side_heavy",
    up_side_distance_pct=1.0,
    down_side_distance_pct=1.0,
    alerts=(),
    notes=(),
)
CONCENTRATED_ZONES = (
    LiquidationZone(
        price=110.0, notional_usd=100_000_000.0, side="short", top_address_share=0.6
    ),
    LiquidationZone(
        price=90.0, notional_usd=400_000_000.0, side="long", top_address_share=0.6
    ),
)


@pytest.mark.parametrize("ratio", [None, 0.0, -1.0])
def test_odds_unavailable_blocks_with_l5_reason(ratio: float | None) -> None:
    """燃料比值缺失/非正 → `L5_ODDS_UNAVAILABLE`（不能拿它去算赔率，也不许除零）。"""
    fuel = replace(EMPTY_FUEL, asymmetry_ratio=ratio)

    assert _resolve_direction(fuel, UP_HEAVY_ODDS, DEFAULT_THRESHOLDS, ("LONG",)) == (
        "L5_ODDS_UNAVAILABLE"
    )


def test_l0_uses_passed_thresholds() -> None:
    """L0 必须吃传入的 thresholds：`us10y_above` 抬高后，同一份强美元+高利率不再禁多。"""
    macro = MacroState(dxy=99.0, dxy_change_pct=0.7, us10y_yield=4.6)

    blocked = run_pipeline(
        _input(zones=LONG_BIAS_ZONES, macro=macro), BTC_PARAMS, DEFAULT_THRESHOLDS
    )
    allowed = run_pipeline(
        _input(zones=LONG_BIAS_ZONES, macro=macro),
        BTC_PARAMS,
        replace(DEFAULT_THRESHOLDS, us10y_above=5.0),
    )

    assert blocked.no_trade_reason == "L0_DIRECTION_NOT_ALLOWED"
    assert allowed.decision == "TRADE"
    assert allowed.direction == "LONG"


def test_l3_reads_zones_with_top_address_share() -> None:
    """燃料区带 `top_address_share` 时 L3 必须正常出结论（集中度阈值没传会在这里炸）。"""
    plan = run_pipeline(
        _input(zones=CONCENTRATED_ZONES), BTC_PARAMS, DEFAULT_THRESHOLDS
    )

    assert plan.decision == "TRADE"
    assert plan.direction == "SHORT"


def test_l3_6_uses_passed_thresholds() -> None:
    """L3.6 必须吃传入的 thresholds：压缩门槛降到 5 后，同一份分位不再判 HIGH_FRAGILE。"""
    fragile = FragilityInput(compression_percentile=10.0, crowding_percentile=95.0)
    with_fragility = replace(_input(), fragility=fragile)

    strict = run_pipeline(with_fragility, BTC_PARAMS, DEFAULT_THRESHOLDS)
    loose = run_pipeline(
        with_fragility,
        BTC_PARAMS,
        replace(DEFAULT_THRESHOLDS, fragility_compression_below=5.0),
    )

    assert strict.reasoning["layer_3_6_fragility"] == "HIGH_FRAGILE x0.50|PARTIAL"
    assert (
        loose.reasoning["layer_3_6_fragility"]
        != strict.reasoning["layer_3_6_fragility"]
    )


# —— 卡 7-7：L8 口径（止损来源 + 目标顺延）在流水线上的可审计性 ——
# 15 根恒定振幅 2 的 K 线（末根放量满足 L6）→ ATR% = 2.0；ATR×2.0 ⇒ 止损距离 4%
ATR_BAR_COUNT = 15
ATR_LAST_INDEX = ATR_BAR_COUNT - 1
ATR_PIPELINE_BARS = tuple(
    PriceBar(
        close=PRICE,
        volume=300.0 if index == ATR_LAST_INDEX else 100.0,
        high=101.0,
        low=99.0,
    )
    for index in range(ATR_BAR_COUNT)
)
ATR_ENGINE_PARAMS = replace(BTC_PARAMS, stop_method="ATR", atr_multiplier=2.0)


def test_layer_8_exit_label_names_the_stop_source() -> None:
    """`layer_8_exit` 必须标出止损口径（默认品种参数 = FIXED）。"""
    plan = run_pipeline(_input(), BTC_PARAMS, DEFAULT_THRESHOLDS)

    assert plan.decision == "TRADE"
    assert plan.reasoning["layer_8_exit"] == "stop=102.00|FIXED"


def test_atr_stop_flows_through_the_rr_gate() -> None:
    """`stop_method="ATR"`：止损 4%（>2%）、目标仍是 90 → R:R 2.5 ≥ 1.5，闸门必须放行。"""
    plan = run_pipeline(
        _input(bars=ATR_PIPELINE_BARS), ATR_ENGINE_PARAMS, DEFAULT_THRESHOLDS
    )

    assert plan.decision == "TRADE"
    assert plan.stop_loss == pytest.approx(104.0)
    assert plan.take_profit == pytest.approx(90.0)
    assert plan.reasoning["layer_8_exit"] == "stop=104.00|ATR"


def test_atr_stop_falls_back_on_short_bars_and_says_so() -> None:
    """K 线不够算 ATR（这里只有 3 根）→ 回退固定 2%，且标签写明 ATR_FALLBACK。"""
    plan = run_pipeline(_input(), ATR_ENGINE_PARAMS, DEFAULT_THRESHOLDS)

    assert plan.decision == "TRADE"
    assert plan.stop_loss == pytest.approx(102.0)
    assert plan.reasoning["layer_8_exit"] == "stop=102.00|ATR_FALLBACK"


# —— 卡 8-7：L3.5 锚定 / Gamma regime / L3.6 螺旋的接线（默认中性） ————————————————


def test_anchor_is_unknown_by_default_in_reasoning() -> None:
    """不给基本面锚 → reasoning 的 L3.5 是 UNKNOWN（审计可见，不改任何数值）。"""
    plan = run_pipeline(_input(), BTC_PARAMS, DEFAULT_THRESHOLDS)

    assert plan.reasoning["layer_3_5_anchor"] == "UNKNOWN"
    assert plan.decision == "TRADE"


def test_anchor_aligned_and_conflict_reasoning() -> None:
    """做空方向：贵（偏空）→ ALIGNED；便宜（偏多）→ CONFLICT。"""
    short_bias = _input()
    aligned = replace(
        short_bias, fundamental_anchor=FundamentalAnchor(valuation_percentile=95.0)
    )
    conflict = replace(
        short_bias, fundamental_anchor=FundamentalAnchor(valuation_percentile=5.0)
    )

    aligned_plan = run_pipeline(aligned, BTC_PARAMS, DEFAULT_THRESHOLDS)
    conflict_plan = run_pipeline(conflict, BTC_PARAMS, DEFAULT_THRESHOLDS)

    assert aligned_plan.direction == "SHORT"
    assert aligned_plan.reasoning["layer_3_5_anchor"] == "ALIGNED"
    assert conflict_plan.reasoning["layer_3_5_anchor"] == "CONFLICT"
    assert conflict_plan.decision == "TRADE"
    assert conflict_plan.position_size_pct == pytest.approx(0.10)


def test_anchor_conflict_raises_odds_threshold_only_when_configured() -> None:
    """CONFLICT 且配置 >1.0 倍率时才抬门槛：1.6 的赔率在 1.5×1.5=2.25 下被拒。"""
    fuel = replace(EMPTY_FUEL, asymmetry_ratio=1.6)
    conflict = FundamentalAnchor(valuation_percentile=95.0)
    strict = replace(DEFAULT_THRESHOLDS, anchor_conflict_odds_multiplier=1.5)

    assert _resolve_direction(
        fuel, UP_HEAVY_ODDS, DEFAULT_THRESHOLDS, ("LONG",), anchor=conflict
    ) == ("LONG", 1.6)
    assert (
        _resolve_direction(fuel, UP_HEAVY_ODDS, strict, ("LONG",), anchor=conflict)
        == "L5_ODDS_BELOW_THRESHOLD"
    )


def test_anchor_aligned_keeps_threshold_even_when_configured() -> None:
    """ALIGNED 不受冲突倍率影响（倍率只作用于 CONFLICT）。"""
    fuel = replace(EMPTY_FUEL, asymmetry_ratio=1.6)
    aligned = FundamentalAnchor(valuation_percentile=5.0)
    strict = replace(DEFAULT_THRESHOLDS, anchor_conflict_odds_multiplier=1.5)

    assert _resolve_direction(
        fuel, UP_HEAVY_ODDS, strict, ("LONG",), anchor=aligned
    ) == ("LONG", 1.6)


def test_anchor_conflict_scales_position_only_when_configured() -> None:
    """CONFLICT 时按 `anchor_conflict_position_multiplier` 降仓（默认 1.0 不变）。"""
    conflict = replace(
        _input(), fundamental_anchor=FundamentalAnchor(valuation_percentile=5.0)
    )
    tightened = replace(DEFAULT_THRESHOLDS, anchor_conflict_position_multiplier=0.5)

    default_plan = run_pipeline(conflict, BTC_PARAMS, DEFAULT_THRESHOLDS)
    scaled_plan = run_pipeline(conflict, BTC_PARAMS, tightened)

    assert default_plan.position_size_pct == pytest.approx(0.10)
    assert scaled_plan.position_size_pct == pytest.approx(0.05)
    assert scaled_plan.decision == "TRADE"


def test_spiral_trigger_scales_position_from_thresholds() -> None:
    """螺旋 + `spiral_position_multiplier=0.5`：按比例缩仓，决策仍是 TRADE（只降仓）。"""
    spiral = FragilityInput(
        compression_percentile=50.0,
        crowding_percentile=50.0,
        deviation_percentile=50.0,
        spiral_trigger=True,
    )
    tightened = replace(DEFAULT_THRESHOLDS, spiral_position_multiplier=0.5)

    scaled = run_pipeline(replace(_input(), fragility=spiral), BTC_PARAMS, tightened)

    assert scaled.decision == "TRADE"
    assert scaled.reasoning["layer_3_6_fragility"] == "STABLE x0.50|SPIRAL"
    assert scaled.position_size_pct == pytest.approx(0.05)


def test_flip_level_reads_capital_or_none() -> None:
    """gamma flip 只来自 `CapitalFlow.gex_flip_level`；缺资金上下文 → None。"""
    assert _flip_level(_input()) is None
    assert _flip_level(
        replace(_input(), capital=CapitalFlow(gex_flip_level=90.0))
    ) == pytest.approx(90.0)


def test_positive_gamma_wall_factor_turns_direction_from_capital() -> None:
    """capital.gex_flip_level 推导 POSITIVE（price>flip）→ 上方 GAMMA_HEDGE 墙被压制 → 翻为 SHORT。"""
    zones = tuple(replace(zone, fuel_type="GAMMA_HEDGE") for zone in LONG_BIAS_ZONES)
    inp = replace(_input(zones=zones), capital=CapitalFlow(gex_flip_level=90.0))
    suppressed = replace(DEFAULT_THRESHOLDS, gamma_positive_wall_factor=0.1)

    baseline = run_pipeline(inp, BTC_PARAMS, DEFAULT_THRESHOLDS)
    flipped = run_pipeline(inp, BTC_PARAMS, suppressed)

    assert baseline.direction == "LONG"
    assert flipped.direction == "SHORT"
    assert flipped.decision == "TRADE"


def test_anchor_conflict_blocks_trade_through_pipeline() -> None:
    """流水线必须把 anchor 传进 `_resolve_direction`：冲突 + 3.0 倍率把 4.0 的赔率挡在 4.5 门外。"""
    inp = replace(
        _input(), fundamental_anchor=FundamentalAnchor(valuation_percentile=5.0)
    )
    strict = replace(DEFAULT_THRESHOLDS, anchor_conflict_odds_multiplier=3.0)

    assert run_pipeline(inp, BTC_PARAMS, DEFAULT_THRESHOLDS).decision == "TRADE"
    blocked = run_pipeline(inp, BTC_PARAMS, strict)

    assert blocked.decision == "NO_TRADE"
    assert blocked.no_trade_reason == "L5_ODDS_BELOW_THRESHOLD"
    # 卡 9-27：L5 早退仍留着 L0~L5（预警数）；L5 赔率 / L6 需要方向与确认 → 不补假值
    assert blocked.reasoning["layer_3_fuel"] == "down_side_heavy"
    assert "layer_5_odds" not in blocked.reasoning


def test_anchor_verdict_uses_passed_thresholds() -> None:
    """L3.5 的估值边界吃传入 thresholds：便宜线压到 1 后分位 5 不再算便宜 → UNKNOWN。"""
    inp = replace(
        _input(), fundamental_anchor=FundamentalAnchor(valuation_percentile=5.0)
    )
    tight = replace(DEFAULT_THRESHOLDS, anchor_valuation_cheap_below=1.0)

    default_plan = run_pipeline(inp, BTC_PARAMS, DEFAULT_THRESHOLDS)
    tight_plan = run_pipeline(inp, BTC_PARAMS, tight)

    assert default_plan.reasoning["layer_3_5_anchor"] == "CONFLICT"
    assert tight_plan.reasoning["layer_3_5_anchor"] == "UNKNOWN"


def test_anchor_odds_factor_uses_passed_thresholds() -> None:
    """`_anchor_odds_factor` 必须把 thresholds 透传给 evaluate_anchor：边界收紧后不再判冲突。"""
    odds = replace(UP_HEAVY_ODDS, asymmetry="down_side_heavy")
    fuel = replace(EMPTY_FUEL, asymmetry_ratio=0.625)
    anchor = FundamentalAnchor(valuation_percentile=5.0)
    thresholds = replace(
        DEFAULT_THRESHOLDS,
        anchor_valuation_cheap_below=1.0,
        anchor_conflict_odds_multiplier=3.0,
    )

    resolved = _resolve_direction(fuel, odds, thresholds, ("SHORT",), anchor=anchor)

    assert isinstance(resolved, tuple)
    assert resolved[0] == "SHORT"
    assert resolved[1] == pytest.approx(1.6)


def test_exit_target_uses_passed_thresholds() -> None:
    """L8 目标吃传入 thresholds：`min_reward_risk=6` 时下方 10% 燃料区不达标 → 按 6R 合成 88。"""
    strict = replace(DEFAULT_THRESHOLDS, min_reward_risk=6.0)

    plan = run_pipeline(_input(), BTC_PARAMS, strict)

    assert plan.decision == "TRADE"
    assert plan.take_profit == pytest.approx(88.0)
    assert plan.reasoning["layer_8_exit"].startswith("stop=102.00|FIXED")


def test_precheck_trend_uses_passed_thresholds() -> None:
    """`_precheck` 的宏观自检也吃 thresholds：双禁 → L0_TREND_BLOCKS；放宽利率线后只剩方向被禁。"""
    macro = MacroState(
        dxy=99.0,
        dxy_change_pct=0.7,
        us10y_yield=4.6,
        policy_stance="DOVISH",
        weekly_trend="UP",
    )
    relaxed = replace(DEFAULT_THRESHOLDS, us10y_above=5.0)

    blocked = run_pipeline(_input(macro=macro), BTC_PARAMS, DEFAULT_THRESHOLDS)
    passed = run_pipeline(_input(macro=macro), BTC_PARAMS, relaxed)

    assert blocked.no_trade_reason == "L0_TREND_BLOCKS"
    assert passed.no_trade_reason == "L0_DIRECTION_NOT_ALLOWED"


# ---------------------------------------------------- 卡 9-40：证据折扣 / 弃权

COMPLETE_FRAGILITY = FragilityInput(
    compression_percentile=50.0,
    crowding_percentile=50.0,
    deviation_percentile=50.0,
)
PROXY_PARAMS = replace(BTC_PARAMS, fuel_source="volume_profile")


def _complete_input() -> EngineInput:
    """证据齐全：L4（capital）+ L3.6（fragility）。"""
    return replace(
        _input(),
        capital=CapitalFlow(put_call_ratio=0.63),
        fragility=COMPLETE_FRAGILITY,
    )


def test_complete_evidence_keeps_confidence_undiscounted() -> None:
    """三类关键层齐全（非代理）→ HIGH：置信度与卡 9-39 之前逐字相同。"""
    plan = run_pipeline(_complete_input(), BTC_PARAMS, DEFAULT_THRESHOLDS)

    assert plan.decision == "TRADE"
    assert plan.confidence == pytest.approx(1.0)
    assert plan.reasoning["layer_evidence"] == "factor=1.00|HIGH"
    assert plan.no_trade_reason is None


def test_missing_evidence_discounts_confidence_without_abstaining() -> None:
    """缺 L4 + L3.6 但非代理 → LOW：只打折（×0.45），**不**弃权（卡 9-40 D4）。"""
    plan = run_pipeline(_input(), BTC_PARAMS, DEFAULT_THRESHOLDS)

    assert plan.decision == "TRADE"
    assert plan.confidence == pytest.approx(0.45)
    assert plan.reasoning["layer_evidence"] == "factor=0.45|LOW"
    assert plan.no_trade_reason is None


def test_proxy_with_complete_l4_is_low_not_abstain() -> None:
    """L4 有数据、但 L3 走代理 → LOW（×0.45），仍可 TRADE。"""
    plan = run_pipeline(_complete_input(), PROXY_PARAMS, DEFAULT_THRESHOLDS)

    assert plan.decision == "TRADE"
    assert plan.confidence == pytest.approx(0.45)
    assert plan.reasoning["layer_evidence"] == "factor=0.45|LOW"


def test_speculative_evidence_abstains_to_wait_confirmation() -> None:
    """L4 缺 + L3 代理 → SPECULATIVE：TRADE 弃权为 WAIT_CONFIRMATION（价位与折扣后置信度保留）。"""
    plan = run_pipeline(_input(), PROXY_PARAMS, DEFAULT_THRESHOLDS)

    assert plan.decision == "WAIT_CONFIRMATION"
    assert plan.no_trade_reason == "EVIDENCE_INCOMPLETE"
    assert plan.confidence == pytest.approx(0.30)
    assert plan.reasoning["layer_evidence"] == "factor=0.30|SPECULATIVE"
    assert plan.entry_price == pytest.approx(PRICE)


# ------------------------------------------ 卡 9-44：引擎读「品类内秩 #1 的主锚」（查表，零品种分支）


def test_anchor_primaries_come_from_table() -> None:
    """TRADE 的 reasoning 带本品类四层**秩 #1 主锚**（BTC_PARAMS = CRYPTO）。"""
    plan = run_pipeline(_input(), BTC_PARAMS, DEFAULT_THRESHOLDS)

    assert plan.reasoning["layer_0_anchor_primary"] == "cme_share"
    assert plan.reasoning["layer_3_5_anchor_primary"] == "etf_allocation"
    assert plan.reasoning["layer_4_anchor_primary"] == "etf_flow"
    assert plan.reasoning["layer_5_anchor_primary"] == "tactical_odds"


def test_anchor_primaries_unknown_class_is_unknown() -> None:
    """未登记品类 → 四层都写 `UNKNOWN`（不阻断流水线，也不编一个锚出来）。"""
    assert _anchor_primaries("BOND") == {
        "layer_0_anchor_primary": "UNKNOWN",
        "layer_3_5_anchor_primary": "UNKNOWN",
        "layer_4_anchor_primary": "UNKNOWN",
        "layer_5_anchor_primary": "UNKNOWN",
    }


def test_early_exit_reasoning_has_no_anchor_primaries() -> None:
    """早退 reasoning 不带锚主键（那是 TRADE 路径的追加键；早退仍是「只写已评估层」）。"""
    plan = run_pipeline(
        _input(bars=(PriceBar(close=100.0, volume=100.0),)),
        BTC_PARAMS,
        DEFAULT_THRESHOLDS,
    )

    assert plan.no_trade_reason == "L6_NOT_CONFIRMED"
    assert "layer_0_anchor_primary" not in plan.reasoning
