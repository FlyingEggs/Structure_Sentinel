"""回测 runner：下一根开盘成交、止损优先、时间止损、成本可见、清单在结果里。"""

from __future__ import annotations

import pytest

from structure_sentinel.backtest.runner import (
    END_OF_DATA,
    STOP,
    TARGET,
    TIME_STOP,
    _advance,
    _enter,
    _gross_return,
    _hit_stop,
    _hit_target,
    _holding_days,
    _Open,
    _past_deadline,
    _Run,
    run_backtest,
)
from structure_sentinel.models.contracts import (
    BacktestResult,
    Bar,
    CostModel,
    EngineInput,
    PriceBar,
    TradeOutcome,
)
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.models.market import LiquidationZone, MarketSnapshot
from structure_sentinel.services.adapters.btc import BTC_PARAMS
from structure_sentinel.services.thresholds import DEFAULT_THRESHOLDS

UPPER_RATIO = 1.02
LOWER_RATIO = 0.96
UPPER_NOTIONAL = 100_000_000.0
LOWER_NOTIONAL = 400_000_000.0
SIGNAL_INDEX = 5
SIGNAL_DAY = 6
SIGNAL_CLOSE = 101.0
HEX_LENGTH = 64


def _bar(
    hour: int,
    spec: tuple[float, float, float, float],
    *,
    volume: float = 100.0,
) -> Bar:
    day = 1 + hour // 24
    return Bar(
        timestamp=f"2026-01-{day:02d}T{hour % 24:02d}:00:00+00:00",
        open=spec[0],
        high=spec[1],
        low=spec[2],
        close=spec[3],
        volume=volume,
    )


def _zones(price: float) -> tuple[LiquidationZone, ...]:
    return (
        LiquidationZone(
            price=price * UPPER_RATIO, notional_usd=UPPER_NOTIONAL, side="short"
        ),
        LiquidationZone(
            price=price * LOWER_RATIO, notional_usd=LOWER_NOTIONAL, side="long"
        ),
    )


def _inputs(bars: tuple[Bar, ...]) -> tuple[EngineInput, ...]:
    """每根 bar 一份输入：清算区随价格平移（静态区会随时间跑出 5% 窗口）。"""
    return tuple(
        EngineInput(
            market=MarketSnapshot(
                as_of=bar.timestamp, price=bar.close, zones=_zones(bar.close)
            ),
            bars=tuple(
                PriceBar(
                    close=item.close, volume=item.volume, high=item.high, low=item.low
                )
                for item in bars[: index + 1]
            ),
        )
        for index, bar in enumerate(bars)
    )


def _flat_signal_bars() -> tuple[Bar, ...]:
    """前 5 根横盘 + 第 6 根放量（满足 L6 确认），第 7 根起由场景决定。"""
    return (
        _bar(0, (100.8, 101.2, 100.4, 101.0)),
        _bar(1, (101.0, 101.4, 100.6, 101.2)),
        _bar(2, (101.2, 101.6, 100.8, 101.4)),
        _bar(3, (101.4, 101.8, 101.0, 101.6)),
        _bar(4, (101.6, 102.0, 101.2, 101.8)),
        _bar(5, (101.8, 102.0, 101.0, 101.0), volume=300.0),
    )


def _run(extra: tuple[Bar, ...], *, model: CostModel | None = None) -> BacktestResult:
    bars = _flat_signal_bars() + extra
    return run_backtest(bars, _inputs(bars), BTC_PARAMS, model=model)


def test_entry_happens_on_next_bar_open() -> None:
    """第 5 根出信号 → 第 6 根开盘成交（禁止 same-bar fill）。"""
    bars = (
        *_flat_signal_bars(),
        _bar(6, (101.0, 101.2, 100.8, 100.9)),
        _bar(7, (100.9, 101.0, 96.5, 97.0)),
    )
    result = run_backtest(bars, _inputs(bars), BTC_PARAMS)

    trade = result.outcomes[0]
    assert trade.direction == "SHORT"
    assert trade.entry_time == bars[6].timestamp
    assert trade.entry_time != bars[SIGNAL_INDEX].timestamp
    assert trade.entry_price == pytest.approx(bars[6].open)


def test_target_exit_uses_plan_level() -> None:
    """跌破目标位即平仓，收益按目标价计。"""
    result = _run(
        (
            _bar(6, (101.0, 101.2, 100.8, 100.9)),
            _bar(7, (100.9, 101.0, 96.5, 97.0)),
        )
    )

    trade = result.outcomes[0]
    assert trade.exit_reason == TARGET
    assert trade.exit_price == pytest.approx(101.0 * LOWER_RATIO)
    assert trade.gross_return == pytest.approx((101.0 - 96.96) / 101.0)


def test_stop_exit_wins_ties() -> None:
    """价格上行触及止损即平仓（同 bar 双触时按止损计，见模块文档）。"""
    result = _run(
        (
            _bar(6, (101.0, 101.2, 100.8, 101.0)),
            _bar(7, (101.0, 103.5, 100.9, 103.2)),
        )
    )

    trade = result.outcomes[0]
    assert trade.exit_reason == STOP
    assert trade.exit_price == pytest.approx(101.0 * UPPER_RATIO)
    assert trade.gross_return < 0.0


def test_end_of_data_closes_open_trade() -> None:
    """一直没触及止损/目标 → 最后一根按开盘价平仓，并标注 END_OF_DATA。"""
    last = _bar(7, (101.2, 101.8, 100.8, 101.4))
    result = _run((_bar(6, (101.0, 101.5, 100.5, 101.2)), last))

    trade = result.outcomes[0]
    assert trade.exit_reason == END_OF_DATA
    assert trade.exit_time == last.timestamp
    assert trade.exit_price == pytest.approx(last.open)


def test_time_stop_triggers_after_deadline() -> None:
    """超过计划的时间止损截止（信号日 +5 天）→ 按开盘价平仓并标注 TIME_STOP。"""
    bars = tuple(
        Bar(
            timestamp=f"2026-01-{day:02d}T00:00:00+00:00",
            open=101.0,
            high=101.5,
            low=100.5,
            close=101.2,
            volume=300.0 if day >= SIGNAL_DAY else 100.0,
        )
        for day in range(1, 14)
    )
    result = run_backtest(bars, _inputs(bars), BTC_PARAMS)

    trade = result.outcomes[0]
    assert trade.exit_reason == TIME_STOP
    assert trade.exit_time == bars[11].timestamp


def test_costs_make_short_entry_worse() -> None:
    """有价差时做空入场价更低（吃亏），且净收益小于毛收益。"""
    model = CostModel(spread_bps=100.0, commission_bps=10.0, declared=True)
    result = _run(
        (
            _bar(6, (101.0, 101.2, 100.8, 100.9)),
            _bar(7, (100.9, 101.0, 96.5, 97.0)),
        ),
        model=model,
    )

    trade = result.outcomes[0]
    assert trade.entry_price < SIGNAL_CLOSE
    assert trade.net_return < trade.gross_return


def test_adverse_fill_uses_worst_price() -> None:
    """``adverse_fill=True`` 时做空按最低价入场（最坏假设）。"""
    model = CostModel(adverse_fill=True, declared=True)
    result = _run(
        (
            _bar(6, (101.0, 101.2, 100.8, 100.9)),
            _bar(7, (100.9, 101.0, 96.5, 97.0)),
        ),
        model=model,
    )

    assert result.outcomes[0].entry_price == pytest.approx(100.8)


def test_result_carries_metrics_and_manifest() -> None:
    """回测结果必须自带指标与 64 位清单 id（4-12 的输入）。"""
    result = _run(
        (
            _bar(6, (101.0, 101.2, 100.8, 100.9)),
            _bar(7, (100.9, 101.0, 96.5, 97.0)),
        )
    )

    assert result.bars == len(_flat_signal_bars()) + 2
    assert result.metrics.trades == 1
    assert len(result.manifest.backtest_id) == HEX_LENGTH


def test_misaligned_inputs_are_rejected() -> None:
    """K 线与引擎输入长度不一致必须报错（否则会错位回放）。"""
    bars = _flat_signal_bars()
    with pytest.raises(SnapshotValidationError) as error:
        run_backtest(bars, _inputs(bars)[:-1], BTC_PARAMS)

    assert error.value.field == "backtest.engine_inputs"


def test_empty_bars_are_rejected() -> None:
    with pytest.raises(SnapshotValidationError) as error:
        run_backtest((), (), BTC_PARAMS)

    assert error.value.field == "backtest.bars"


def test_no_signal_means_no_trades() -> None:
    """最后一根没有放量 → L6 不确认 → 不产生成交，指标全为 None（不是 0）。"""
    bars = (
        *_flat_signal_bars()[:-1],
        _bar(5, (101.8, 102.0, 101.0, 101.0), volume=100.0),
    )
    result = run_backtest(bars, _inputs(bars), BTC_PARAMS)

    assert result.outcomes == ()
    assert result.metrics.trades == 0
    assert result.metrics.win_rate is None


# —— 以下直接打私有分支：多头方向、缺字段跳过、非法价格、坏时间戳 ——


def _long_zones(price: float) -> tuple[LiquidationZone, ...]:
    """多头偏好：上方燃料更厚、下方更薄。"""
    return (
        LiquidationZone(price=price * 1.04, notional_usd=LOWER_NOTIONAL, side="short"),
        LiquidationZone(price=price * 0.98, notional_usd=UPPER_NOTIONAL, side="long"),
    )


def _long_inputs(bars: tuple[Bar, ...]) -> tuple[EngineInput, ...]:
    return tuple(
        EngineInput(
            market=MarketSnapshot(
                as_of=bar.timestamp, price=bar.close, zones=_long_zones(bar.close)
            ),
            bars=tuple(
                PriceBar(
                    close=item.close, volume=item.volume, high=item.high, low=item.low
                )
                for item in bars[: index + 1]
            ),
        )
        for index, bar in enumerate(bars)
    )


def test_long_direction_hits_target() -> None:
    """多头路径触及目标（覆盖 LONG 分支的止盈判定）。"""
    bars = (
        *_flat_signal_bars(),
        _bar(6, (101.0, 101.4, 100.9, 101.2)),
        _bar(7, (101.2, 105.5, 101.0, 105.0)),
    )

    trade = run_backtest(bars, _long_inputs(bars), BTC_PARAMS).outcomes[0]

    assert trade.direction == "LONG"
    assert trade.exit_reason == TARGET
    assert trade.gross_return > 0.0


def test_long_direction_hits_stop() -> None:
    """多头路径触及止损（覆盖 LONG 分支的止损判定）。"""
    bars = (
        *_flat_signal_bars(),
        _bar(6, (101.0, 101.2, 100.9, 101.0)),
        _bar(7, (101.0, 101.1, 98.0, 98.4)),
    )

    trade = run_backtest(bars, _long_inputs(bars), BTC_PARAMS).outcomes[0]

    assert trade.direction == "LONG"
    assert trade.exit_reason == STOP
    assert trade.gross_return < 0.0


def test_last_bar_never_opens_a_trade() -> None:
    """最后一根出信号没有下一根可成交 → 不建仓。"""
    bars = _flat_signal_bars()
    run = _Run(
        bars=bars,
        inputs=_inputs(bars),
        params=BTC_PARAMS,
        thresholds=DEFAULT_THRESHOLDS,
        model=CostModel(),
    )

    assert _enter(run, len(bars) - 1) is None


def test_non_positive_entry_price_is_rejected() -> None:
    """入场价为 0 时无法计算收益率，必须报错而不是除零。"""
    with pytest.raises(SnapshotValidationError) as error:
        _gross_return("LONG", 0.0, 100.0)

    assert error.value.field == "backtest.entry_price"


def test_unparsable_timestamps_give_zero_holding_days() -> None:
    """时间戳坏了按 0 天计（资金费不为负），不抛未捕获异常。"""
    assert _holding_days("bad", "worse") == 0.0
    assert (
        _holding_days("2026-01-02T00:00:00+00:00", "2026-01-01T00:00:00+00:00") == 0.0
    )


def _open_without_levels() -> _Open:
    """没有止损/目标/截止的持仓（用于打防御分支）。"""
    return _Open(
        trade=TradeOutcome(
            symbol="BTCUSDT",
            direction="SHORT",
            entry_time="2026-01-01T00:00:00+00:00",
            entry_price=100.0,
            exit_time=None,
            exit_price=None,
            stop_loss=None,
            take_profit=None,
            size_pct=0.1,
            gross_return=0.0,
            net_return=0.0,
            exit_reason="",
            holding_days=0.0,
        ),
        deadline=None,
    )


def test_missing_levels_never_trigger_exits() -> None:
    """没有止损/目标/截止时三判定都返回 False（不做臆测性平仓）。"""
    opened = _open_without_levels()
    bar = _bar(1, (101.0, 101.5, 100.5, 101.2))

    assert _hit_stop(opened.trade, bar) is False
    assert _hit_target(opened.trade, bar) is False
    assert _past_deadline(opened, bar) is False
    assert _advance(opened, bar, CostModel()) == (opened, None)
