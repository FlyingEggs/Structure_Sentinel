"""引擎流水线：早退顺序、活跃路径与可审计理由。"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from structure_sentinel.engine.layers.market_state import ADX_PERIOD
from structure_sentinel.engine.pipeline import (
    _exit_gate,
    _resolve_direction,
    _reward_risk,
    run_pipeline,
)
from structure_sentinel.models.analysis import FuelStructure, OddsView
from structure_sentinel.models.contracts import (
    DEFAULT_CONSTRAINTS,
    DEFAULT_QUALITY,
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
    assert plan.confidence == pytest.approx(1.0)
    assert plan.entry_price == pytest.approx(PRICE)
    assert plan.stop_loss == pytest.approx(102.0)
    assert plan.take_profit == pytest.approx(90.0)
    assert plan.position_size_pct == pytest.approx(0.10)
    assert plan.leverage == pytest.approx(1.0)
    assert plan.max_holding_deadline is not None
    assert plan.max_holding_deadline.startswith("2025-12-15")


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
    assert plan.reasoning == {}
    assert plan.entry_price is None and plan.stop_loss is None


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
    """置信度 = 赔率 ÷ 3 并封顶 1；赔率 1.6 时必须落在 0.533。"""
    zones = (
        LiquidationZone(price=110.0, notional_usd=250_000_000.0, side="short"),
        LiquidationZone(price=90.0, notional_usd=400_000_000.0, side="long"),
    )

    plan = run_pipeline(_input(zones=zones), BTC_PARAMS, DEFAULT_THRESHOLDS)

    assert plan.decision == "TRADE"
    assert plan.confidence == pytest.approx(0.5333, abs=1e-4)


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
