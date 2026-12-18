"""回测 runner：下一根开盘成交、止损优先、时间止损、成本可见、清单在结果里。"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from structure_sentinel.backtest import runner as runner_module
from structure_sentinel.backtest.costs import (
    fill_price,
    one_side_fraction,
    total_cost_fraction,
)
from structure_sentinel.backtest.manifest import combined_data_hash
from structure_sentinel.backtest.runner import (
    END_OF_DATA,
    STOP,
    TARGET,
    TIME_STOP,
    _advance,
    _close,
    _enter,
    _gross_return,
    _hit_stop,
    _hit_target,
    _holding_days,
    _mark_best,
    _Open,
    _partial_touched,
    _past_deadline,
    _Run,
    _trail,
    run_backtest,
)
from structure_sentinel.execution import risk_gate as risk_gate_module
from structure_sentinel.models.contracts import (
    DEFAULT_CONSTRAINTS,
    BacktestResult,
    Bar,
    CostModel,
    Direction,
    EngineInput,
    GateContext,
    GateResult,
    PriceBar,
    SessionState,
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
    assert error.value.detail == "入场价必须为正"


def test_unparsable_timestamps_give_zero_holding_days() -> None:
    """时间戳坏了按 0 天计（资金费不为负），不抛未捕获异常。"""
    assert _holding_days("bad", "worse") == 0.0
    assert (
        _holding_days("2026-01-02T00:00:00+00:00", "2026-01-01T00:00:00+00:00") == 0.0
    )


def _open_without_levels() -> _Open:
    """没有止损/目标/截止的持仓（用于打防御分支）。"""
    return _Open(
        symbol="BTCUSDT",
        direction="SHORT",
        entry_time="2026-01-01T00:00:00+00:00",
        entry_price=100.0,
        stop_loss=None,
        take_profit=None,
        size_pct=0.1,
        deadline=None,
        best_price=100.0,
    )


def test_missing_levels_never_trigger_exits() -> None:
    """没有止损/目标/截止时三判定都返回 False（不做臆测性平仓）。"""
    opened = _open_without_levels()
    bar = _bar(1, (101.0, 101.5, 100.5, 101.2))

    assert _hit_stop(opened, bar) is False
    assert _hit_target(opened, bar) is False
    assert _past_deadline(opened, bar) is False
    assert _advance(opened, bar, CostModel()) == (opened, None)


# —— 组合根与成交细节：入场参数、边界相等、成本方向、清单哈希 ——


def _context(bars: tuple[Bar, ...], *, thresholds: Any = DEFAULT_THRESHOLDS) -> _Run:
    return _Run(
        bars=bars,
        inputs=_inputs(bars),
        params=BTC_PARAMS,
        thresholds=thresholds,
        model=CostModel(),
    )


def test_enter_needs_a_next_bar_and_keeps_full_plan(
    monkeypatch: pytest.MonkeyPatch, make_trade_plan: Any
) -> None:
    """第 0 根出信号、第 1 根存在时建仓；最后一根（无下一根）不建仓。

    仓位取 4%（≤ 各闸门上限），这样过闸不会改动计划，「原样保留」才测得准。
    """
    plan = make_trade_plan(
        symbol="ETHUSDT",
        direction="SHORT",
        decision="TRADE",
        entry_price=100.0,
        stop_loss=102.0,
        take_profit=90.0,
        position_size_pct=0.04,
        max_holding_deadline="2026-01-03T00:00:00+00:00",
    )
    monkeypatch.setattr(runner_module, "run_pipeline", lambda *a, **k: plan)
    bars = (_bar(0, (100.0, 101.0, 99.0, 100.0)), _bar(1, (100.5, 101.5, 99.5, 101.0)))
    run = _context(bars)

    opened = _enter(run, 0)

    assert opened == _Open(
        symbol="ETHUSDT",
        direction="SHORT",
        entry_time=bars[1].timestamp,
        entry_price=100.5,
        stop_loss=102.0,
        take_profit=90.0,
        size_pct=0.04,
        deadline="2026-01-03T00:00:00+00:00",
        best_price=100.5,
        initial_stop=102.0,
    )
    assert _enter(run, 1) is None


def test_enter_uses_gate_adjusted_plan(
    monkeypatch: pytest.MonkeyPatch, make_trade_plan: Any
) -> None:
    """卡 9-4：闸门夹过的仓位（adjusted_plan）才是回测真正用的仓位（0.2 → 上限 0.10）。"""
    plan = make_trade_plan(
        symbol="BTCUSDT",
        direction="SHORT",
        decision="TRADE",
        entry_price=100.0,
        stop_loss=102.0,
        take_profit=90.0,
        position_size_pct=0.2,
        leverage=1.0,
    )
    monkeypatch.setattr(runner_module, "run_pipeline", lambda *a, **k: plan)
    bars = (_bar(0, (100.0, 101.0, 99.0, 100.0)), _bar(1, (100.5, 101.5, 99.5, 101.0)))

    opened = _enter(_context(bars), 0)

    assert opened is not None
    assert opened.size_pct == pytest.approx(BTC_PARAMS.max_position_pct)


def test_enter_accepts_need_confirm_as_confirmed(
    monkeypatch: pytest.MonkeyPatch, make_trade_plan: Any
) -> None:
    """回测没有人工确认节点：``NEED_CONFIRM``（上游要求超上限）按「已确认」口径建仓。"""
    plan = make_trade_plan(
        symbol="BTCUSDT",
        direction="SHORT",
        decision="TRADE",
        entry_price=100.0,
        stop_loss=102.0,
        take_profit=90.0,
        position_size_pct=0.2,
        leverage=1.0,
    )
    statuses: list[str] = []

    def _spy(candidate: Any, context: Any) -> Any:
        result = risk_gate_module.evaluate_gate(candidate, context)
        statuses.append(result.status)
        return result

    monkeypatch.setattr(runner_module, "run_pipeline", lambda *a, **k: plan)
    monkeypatch.setattr(runner_module, "evaluate_gate", _spy)
    bars = (_bar(0, (100.0, 101.0, 99.0, 100.0)), _bar(1, (100.5, 101.5, 99.5, 101.0)))

    opened = _enter(_context(bars), 0)

    assert statuses == ["NEED_CONFIRM"]
    assert opened is not None
    assert opened.size_pct == pytest.approx(BTC_PARAMS.max_position_pct)


def test_enter_skips_gate_rejected_plan(
    monkeypatch: pytest.MonkeyPatch, make_trade_plan: Any
) -> None:
    """闸门 ``REJECT``（合规/时段/节前）→ 回测也不建仓。"""
    plan = make_trade_plan(
        decision="TRADE", direction="SHORT", entry_price=100.0, stop_loss=102.0
    )
    monkeypatch.setattr(runner_module, "run_pipeline", lambda *a, **k: plan)
    monkeypatch.setattr(
        runner_module,
        "evaluate_gate",
        lambda *a, **k: GateResult(
            status="REJECT", reason="HOLIDAY_EVE", adjusted_plan=None
        ),
    )
    bars = (_bar(0, (100.0, 101.0, 99.0, 100.0)), _bar(1, (100.5, 101.5, 99.5, 101.0)))

    assert _enter(_context(bars), 0) is None


def test_enter_builds_backtest_gate_context(
    monkeypatch: pytest.MonkeyPatch, make_trade_plan: Any
) -> None:
    """闸门上下文逐字段钉死：params=回测参数、constraints=该 bar 的输入、session 固定开放、live/blackout=False。"""
    plan = make_trade_plan(
        decision="TRADE", direction="SHORT", entry_price=100.0, stop_loss=102.0
    )
    captured: dict[str, Any] = {}

    def _spy_context(**kwargs: Any) -> Any:
        captured.update(kwargs)
        return GateContext(**kwargs)

    monkeypatch.setattr(runner_module, "run_pipeline", lambda *a, **k: plan)
    monkeypatch.setattr(
        runner_module,
        "evaluate_gate",
        lambda candidate, context: GateResult(
            status="APPROVE", reason="APPROVED", adjusted_plan=candidate
        ),
    )
    monkeypatch.setattr(runner_module, "GateContext", _spy_context)
    bars = (_bar(0, (100.0, 101.0, 99.0, 100.0)), _bar(1, (100.5, 101.5, 99.5, 101.0)))

    _enter(_context(bars), 0)

    assert captured == {
        "params": BTC_PARAMS,
        "constraints": DEFAULT_CONSTRAINTS,
        "session": SessionState(is_open=True, label="BACKTEST"),
        "live": False,
        "blackout": False,
    }


def test_enter_forwards_thresholds_to_pipeline(
    monkeypatch: pytest.MonkeyPatch, make_trade_plan: Any
) -> None:
    """``thresholds`` 必须原样传给 `run_pipeline`（漏传会退回引擎默认值）。"""
    seen: list[Any] = []
    stricter = replace(DEFAULT_THRESHOLDS, odds_threshold=9.9)

    def _pipeline(engine_input: Any, params: Any, thresholds: Any) -> Any:
        seen.append(thresholds)
        return make_trade_plan()

    monkeypatch.setattr(runner_module, "run_pipeline", _pipeline)
    bars = (_bar(0, (100.0, 101.0, 99.0, 100.0)), _bar(1, (100.0, 101.0, 99.0, 100.0)))

    _enter(_context(bars, thresholds=stricter), 0)

    assert seen == [stricter]


@pytest.mark.parametrize(
    "overrides",
    [
        {"decision": "NO_TRADE"},
        {"stop_loss": None},
        {"position_size_pct": None},
        {"direction": "FLAT"},
    ],
    ids=["no-trade", "no-stop", "no-size", "bad-direction"],
)
def test_enter_skips_unusable_plans(
    monkeypatch: pytest.MonkeyPatch, make_trade_plan: Any, overrides: dict[str, Any]
) -> None:
    """非 TRADE / 缺止损或缺仓位 / 非法方向 → 一律不建仓（条件用 `or`，不是 `and`）。"""
    plan = make_trade_plan(**overrides)
    monkeypatch.setattr(runner_module, "run_pipeline", lambda *a, **k: plan)
    bars = (_bar(0, (100.0, 101.0, 99.0, 100.0)), _bar(1, (100.0, 101.0, 99.0, 100.0)))

    assert _enter(_context(bars), 0) is None


def test_adverse_fill_long_enters_at_high(
    monkeypatch: pytest.MonkeyPatch, make_trade_plan: Any
) -> None:
    """``adverse_fill=True`` 且做多时按最高价成交（方向写错会拿最低价）。"""
    plan = make_trade_plan(direction="LONG", stop_loss=99.0, take_profit=110.0)
    monkeypatch.setattr(runner_module, "run_pipeline", lambda *a, **k: plan)
    bars = (_bar(0, (100.0, 101.0, 99.0, 100.0)), _bar(1, (101.0, 102.0, 100.5, 101.5)))
    run = _Run(
        bars=bars,
        inputs=_inputs(bars),
        params=BTC_PARAMS,
        thresholds=DEFAULT_THRESHOLDS,
        model=CostModel(adverse_fill=True),
    )

    opened = _enter(run, 0)

    assert opened is not None
    assert opened.entry_price == pytest.approx(102.0)


@pytest.mark.parametrize(
    ("direction", "stop", "target", "spec", "hits_stop", "hits_target"),
    [
        ("SHORT", 102.0, 96.0, (101.0, 102.0, 100.9, 101.5), True, False),
        ("LONG", 100.0, 110.0, (101.0, 101.5, 100.0, 101.2), True, False),
        ("LONG", 95.0, 105.0, (101.0, 105.0, 100.9, 101.2), False, True),
        ("SHORT", 103.0, 97.0, (101.0, 101.2, 97.0, 101.0), False, True),
    ],
    ids=[
        "short-stop-touch",
        "long-stop-touch",
        "long-target-touch",
        "short-target-touch",
    ],
)
def test_exit_levels_are_inclusive(  # noqa: PLR0913, PLR0917  # reason: 参数化用例逐维展示「方向/止损/目标/边界 bar/两个期望」
    direction: str,
    stop: float,
    target: float,
    spec: tuple[float, float, float, float],
    hits_stop: bool,
    hits_target: bool,
) -> None:
    """价格**恰等于**止损/目标也要算触及（`<=`/`>=` 写成严格不等会漏掉边界）。"""
    opened = _Open(
        symbol="BTCUSDT",
        direction=direction,  # type: ignore[arg-type]  # reason: 参数化用例只喂 LONG/SHORT
        entry_time="2026-01-01T00:00:00+00:00",
        entry_price=101.0,
        stop_loss=stop,
        take_profit=target,
        size_pct=0.1,
        deadline=None,
        best_price=101.0,
    )
    bar = _bar(1, spec)

    assert _hit_stop(opened, bar) is hits_stop
    assert _hit_target(opened, bar) is hits_target


def test_close_builds_exact_outcome_with_exit_costs() -> None:
    """平仓成交逐字段相等：方向/价位/仓位透传，出场按 `opening=False` 计成本。"""
    model = CostModel(
        spread_bps=100.0,
        commission_bps=10.0,
        financing_bps_per_day=2.0,
        declared=True,
    )
    opened = _Open(
        symbol="BTCUSDT",
        direction="SHORT",
        entry_time="2026-01-01T00:00:00+00:00",
        entry_price=101.0,
        stop_loss=103.0,
        take_profit=96.0,
        size_pct=0.2,
        deadline="2026-01-02T00:00:00+00:00",
        best_price=101.0,
    )
    bar = _bar(24, (101.0, 101.5, 100.5, 101.2))

    outcome = _close(opened, bar, model, TIME_STOP)

    exit_price = bar.open * (1.0 + one_side_fraction(model))
    gross = -(exit_price - opened.entry_price) / opened.entry_price

    assert outcome.symbol == "BTCUSDT"
    assert outcome.direction == "SHORT"
    assert outcome.entry_time == opened.entry_time
    assert outcome.entry_price == pytest.approx(101.0)
    assert outcome.exit_time == bar.timestamp
    assert outcome.exit_price == pytest.approx(exit_price)
    assert outcome.stop_loss == pytest.approx(103.0)
    assert outcome.take_profit == pytest.approx(96.0)
    assert outcome.size_pct == pytest.approx(0.2)
    assert outcome.gross_return == pytest.approx(gross)
    assert outcome.net_return == pytest.approx(gross - total_cost_fraction(model, 1.0))
    assert outcome.exit_reason == TIME_STOP
    assert outcome.holding_days == pytest.approx(1.0)
    assert outcome.exit_price == pytest.approx(
        fill_price(bar.open, "SHORT", model, opening=False)
    )


def test_gross_return_accepts_small_entry_prices() -> None:
    """入场价小于 1 也合法（阈值写成 `<= 1.0` 会把这些标的全拒）。"""
    assert _gross_return("LONG", 0.5, 0.55) == pytest.approx(0.1)
    assert _gross_return("SHORT", 0.5, 0.45) == pytest.approx(0.1)


def test_holding_days_is_in_days() -> None:
    """持仓天数 = 秒数 / 86400（写成乘法或 86401 都会算错资金费）。"""
    assert _holding_days(
        "2026-01-01T00:00:00+00:00", "2026-01-01T01:00:00+00:00"
    ) == pytest.approx(1.0 / 24.0)
    assert _holding_days(
        "2026-01-01T00:00:00+00:00", "2026-01-03T00:00:00+00:00"
    ) == pytest.approx(2.0)


def test_alignment_messages_are_exact() -> None:
    """两类对齐错误的字段与文案都逐字（含具体长度数字）。"""
    bars = _flat_signal_bars()

    with pytest.raises(SnapshotValidationError) as empty:
        run_backtest((), (), BTC_PARAMS)
    assert empty.value.detail == "K 线为空"

    with pytest.raises(SnapshotValidationError) as misaligned:
        run_backtest(bars, _inputs(bars)[:-1], BTC_PARAMS)
    assert misaligned.value.detail == (
        f"与 bars 长度不一致：bars={len(bars)} inputs={len(bars) - 1}"
    )


def test_result_manifest_uses_combined_data_hash() -> None:
    """结果里的 ``data_hash`` 必须等于 K 线+引擎输入的联合哈希（写成 None 会毁掉可复现）。"""
    bars = (
        *_flat_signal_bars(),
        _bar(6, (101.0, 101.2, 100.8, 100.9)),
        _bar(7, (100.9, 101.0, 96.5, 97.0)),
    )
    inputs = _inputs(bars)

    result = run_backtest(bars, inputs, BTC_PARAMS)

    assert result.manifest.data_hash == combined_data_hash(bars, inputs)


# —— 卡 7-8：移动止损在回测 runner 里的时序与集成 ——
# 触发线 1R、跟踪距离 0.5R；夹具默认多头 entry=100 / stop=98（R=2）→ 触发行情需 best ≥ 102
TRAIL_THRESHOLDS = replace(
    DEFAULT_THRESHOLDS, trail_trigger_r=1.0, trail_distance_r=0.5
)


def _trailing_open(
    *,
    direction: Direction = "LONG",
    entry: float = 100.0,
    stop: float = 98.0,
    target: float | None = None,
    best: float = 100.0,
) -> _Open:
    """持仓中间态夹具：默认多头、R = 2、``best_price`` 起步 = 入场价（不回溯信号 bar）。"""
    return _Open(
        symbol="BTCUSDT",
        direction=direction,
        entry_time="2026-01-01T00:00:00+00:00",
        entry_price=entry,
        stop_loss=stop,
        take_profit=target,
        size_pct=0.1,
        deadline=None,
        best_price=best,
    )


def test_trail_ignores_the_current_bar_extreme() -> None:
    """本根的 high/low **不得**用来抬止损再判本根：先判、后并入（否则是拿未来极值判当下）。"""
    opened = _trailing_open()
    bar = _bar(1, (100.0, 105.0, 99.0, 104.0))

    advanced, closed = _advance(opened, bar, CostModel(), TRAIL_THRESHOLDS)

    assert closed is None
    assert advanced is not None
    assert advanced.stop_loss == pytest.approx(98.0)
    assert advanced.best_price == pytest.approx(105.0)


def test_trail_tightens_on_next_bar_and_exits_at_moved_stop() -> None:
    """上一根收盘极值 105 → 止损收紧到 105 − 0.5×2 = 104；本根 low 99 只打到 104，不打到 98。"""
    opened = _trailing_open(best=105.0)
    bar = _bar(2, (104.0, 106.0, 99.0, 100.0))

    advanced, closed = _advance(opened, bar, CostModel(), TRAIL_THRESHOLDS)

    assert advanced is None
    assert closed is not None
    assert closed.exit_reason == STOP
    assert closed.exit_price == pytest.approx(104.0)
    assert closed.stop_loss == pytest.approx(104.0)
    assert closed.gross_return > 0.0


def test_trail_is_symmetric_for_short() -> None:
    """空头：极值取 low 最小（95）→ 止损收到 95 + 0.5×2 = 96，被 high 96.5 打到。"""
    opened = _trailing_open(direction="SHORT", stop=102.0, best=95.0)
    bar = _bar(2, (96.0, 96.5, 94.0, 96.2))

    advanced, closed = _advance(opened, bar, CostModel(), TRAIL_THRESHOLDS)

    assert advanced is None
    assert closed is not None
    assert closed.exit_reason == STOP
    assert closed.stop_loss == pytest.approx(96.0)
    assert closed.gross_return > 0.0


@pytest.mark.parametrize(
    ("direction", "best", "high", "low", "expected"),
    [
        ("LONG", 100.0, 105.0, 99.0, 105.0),
        ("LONG", 108.0, 105.0, 99.0, 108.0),
        ("SHORT", 100.0, 101.0, 95.0, 95.0),
        ("SHORT", 92.0, 101.0, 95.0, 92.0),
    ],
    ids=["long-up", "long-keeps-old", "short-down", "short-keeps-old"],
)
def test_mark_best_tracks_extreme_per_direction(
    direction: Direction, best: float, high: float, low: float, expected: float
) -> None:
    """`best_price` 只朝有利方向走：多头取 high 最大、空头取 low 最小（写成 min/max 互换即测出）。"""
    marked = _mark_best(
        _trailing_open(direction=direction, best=best),
        _bar(1, (100.0, high, low, 100.0)),
    )

    assert marked.best_price == pytest.approx(expected)


@pytest.mark.parametrize(
    ("thresholds", "best", "expected"),
    [
        (DEFAULT_THRESHOLDS, 110.0, 98.0),
        (TRAIL_THRESHOLDS, 101.0, 98.0),
        (TRAIL_THRESHOLDS, 110.0, 109.0),
    ],
    ids=["off", "not-triggered", "tightened"],
)
def test_trail_only_moves_stop_when_triggered(
    thresholds: Any, best: float, expected: float
) -> None:
    """`_trail` 只在触发时换止损：关闭/未触发保持原值（默认 0 ⇒ 恒等）。"""
    trailed = _trail(_trailing_open(best=best), thresholds)

    assert trailed.stop_loss == pytest.approx(expected)


def test_trailing_changes_exit_but_default_stays_golden() -> None:
    """端到端：`trail_trigger_r = 0` 与卡 7-7 一致（END_OF_DATA），打开后同行情改为在移动止损上离场。"""
    bars = (
        *_flat_signal_bars(),
        _bar(6, (101.0, 101.4, 100.9, 101.2)),
        _bar(7, (101.2, 103.6, 101.0, 103.4)),
        _bar(8, (103.4, 103.5, 100.0, 100.5)),
    )
    inputs = _long_inputs(bars)

    off = run_backtest(bars, inputs, BTC_PARAMS)
    on = run_backtest(bars, inputs, BTC_PARAMS, thresholds=TRAIL_THRESHOLDS)
    original = off.outcomes[0].stop_loss
    moved = on.outcomes[0].stop_loss

    assert off.outcomes[0].exit_reason == END_OF_DATA
    assert on.outcomes[0].exit_reason == STOP

    assert original == pytest.approx(101.0 * (1.0 - 0.02))
    assert moved is not None
    assert original is not None
    assert moved > original


# —— 卡 7-10：分批止盈（分段离场）在 runner 里的时序与加权 ——
# 触发线 1R、第一批 50%：夹具默认多头 entry=100 / stop=98（R=2）→ 分批价 102
PARTIAL_THRESHOLDS = replace(
    DEFAULT_THRESHOLDS, partial_take_profit_r=1.0, partial_fraction=0.5
)
# 零成本下的加权毛收益（0.5×0.02 + 0.5×0.10）：用来验证「分批腿也吃价差」时它必须更小
ZERO_COST_GROSS = 0.5 * 0.02 + 0.5 * 0.10


def test_partial_off_by_default_never_splits() -> None:
    """`partial_take_profit_r = 0`（默认）：即使本根大涨也不分批（关闭即恒等）。"""
    opened = _trailing_open()
    bar = _bar(1, (100.0, 110.0, 99.0, 108.0))

    advanced, closed = _advance(opened, bar, CostModel(), DEFAULT_THRESHOLDS)

    assert closed is None
    assert advanced is not None
    assert advanced.partial_price is None
    assert advanced.partial_size == 0.0


def test_partial_fills_at_level_and_only_once() -> None:
    """本根 high 触及 102（1R）→ `partial_price=102` / `partial_size=0.5`；再来一根更高也不重复分批。"""
    opened = _trailing_open()
    first = _bar(1, (100.0, 103.0, 99.0, 102.5))

    advanced, closed = _advance(opened, first, CostModel(), PARTIAL_THRESHOLDS)

    assert closed is None
    assert advanced is not None
    assert advanced.partial_price == pytest.approx(102.0)
    assert advanced.partial_size == pytest.approx(0.5)

    again = _bar(2, (102.5, 108.0, 102.0, 107.0))
    kept, closed_again = _advance(advanced, again, CostModel(), PARTIAL_THRESHOLDS)

    assert closed_again is None
    assert kept is not None
    assert kept.partial_price == pytest.approx(102.0)
    assert kept.best_price == pytest.approx(108.0)


def test_partial_is_skipped_when_same_bar_hits_stop() -> None:
    """同一根 bar 既打到止损（low 97 ≤ 98）又过 102 → **止损优先**：整笔在止损价离场、不分批。"""
    opened = _trailing_open()
    bar = _bar(1, (100.0, 103.0, 97.0, 98.5))

    advanced, closed = _advance(opened, bar, CostModel(), PARTIAL_THRESHOLDS)

    assert advanced is None
    assert closed is not None
    assert closed.exit_reason == STOP
    assert closed.partial_fraction == 0.0
    assert closed.partial_price is None


def test_partial_blends_gross_return_with_remaining_leg() -> None:
    """分批后剩余腿打到目标：`gross = 0.5×r_partial + 0.5×r_rest`，outcome 记两腿事实。"""
    opened = _trailing_open(target=110.0)
    advanced, closed_first = _advance(
        opened, _bar(1, (100.0, 103.0, 99.0, 102.5)), CostModel(), PARTIAL_THRESHOLDS
    )
    assert closed_first is None
    assert advanced is not None

    _, outcome = _advance(
        advanced, _bar(2, (102.5, 110.5, 102.0, 110.0)), CostModel(), PARTIAL_THRESHOLDS
    )

    assert outcome is not None
    assert outcome.exit_reason == TARGET
    assert outcome.exit_price == pytest.approx(110.0)
    assert outcome.partial_fraction == pytest.approx(0.5)
    assert outcome.partial_price == pytest.approx(102.0)
    assert outcome.gross_return == pytest.approx(ZERO_COST_GROSS)
    assert outcome.net_return == pytest.approx(outcome.gross_return)


def test_partial_is_symmetric_for_short() -> None:
    """空头：low 触及 entry − 1R = 98 → 分批；之后打到目标 92 → 加权毛收益 0.5×0.02 + 0.5×0.08。"""
    opened = _trailing_open(direction="SHORT", stop=102.0, target=92.0)
    advanced, closed_first = _advance(
        opened, _bar(1, (100.0, 101.0, 97.5, 98.5)), CostModel(), PARTIAL_THRESHOLDS
    )
    assert closed_first is None
    assert advanced is not None
    assert advanced.partial_price == pytest.approx(98.0)

    _, outcome = _advance(
        advanced, _bar(2, (98.5, 99.0, 91.5, 92.0)), CostModel(), PARTIAL_THRESHOLDS
    )

    assert outcome is not None
    assert outcome.exit_reason == TARGET
    assert outcome.gross_return == pytest.approx(0.5 * 0.02 + 0.5 * 0.08)


def test_partial_leg_pays_exit_spread() -> None:
    """价差对两条腿各收一次：分批腿的成交价也过 `fill_price(opening=False)`。"""
    model = CostModel(spread_bps=100.0, declared=True)
    opened = _trailing_open(target=110.0)
    advanced, closed_first = _advance(
        opened, _bar(1, (100.0, 103.0, 99.0, 102.5)), model, PARTIAL_THRESHOLDS
    )
    assert closed_first is None
    assert advanced is not None

    _, outcome = _advance(
        advanced, _bar(2, (102.5, 110.5, 102.0, 110.0)), model, PARTIAL_THRESHOLDS
    )

    assert outcome is not None
    first_price = fill_price(102.0, "LONG", model, opening=False)
    rest_price = fill_price(110.0, "LONG", model, opening=False)
    expected = 0.5 * (first_price - 100.0) / 100.0 + 0.5 * (rest_price - 100.0) / 100.0
    assert outcome.gross_return == pytest.approx(expected)
    assert outcome.gross_return < ZERO_COST_GROSS


def test_partial_survives_to_end_of_data() -> None:
    """分批后一直没打到目标/止损 → 最后一根按开盘价平仓（END_OF_DATA），仍记着两腿。"""
    opened = _trailing_open(target=110.0)
    advanced, closed_first = _advance(
        opened, _bar(1, (100.0, 103.0, 99.0, 102.5)), CostModel(), PARTIAL_THRESHOLDS
    )
    assert closed_first is None
    assert advanced is not None

    outcome = _close(
        advanced, _bar(2, (102.5, 104.0, 101.0, 103.0)), CostModel(), END_OF_DATA
    )

    assert outcome.partial_fraction == pytest.approx(0.5)
    assert outcome.partial_price == pytest.approx(102.0)
    assert outcome.exit_price == pytest.approx(102.5)
    assert outcome.gross_return == pytest.approx(0.5 * 0.02 + 0.5 * 0.025)


def test_partial_off_keeps_default_run_golden() -> None:
    """端到端：默认阈值下 `partial_fraction / partial_price` 取默认值（关闭即恒等）。"""
    bars = (
        *_flat_signal_bars(),
        _bar(6, (101.0, 101.4, 100.9, 101.2)),
        _bar(7, (101.2, 106.5, 101.0, 106.0)),
    )

    outcome = run_backtest(bars, _long_inputs(bars), BTC_PARAMS).outcomes[0]

    assert outcome.exit_reason == TARGET
    assert outcome.partial_fraction == 0.0
    assert outcome.partial_price is None


@pytest.mark.parametrize(
    ("direction", "high", "low", "level", "expected"),
    [
        # 多头看 high：低点还在 level 上方也算触及（杀掉「改看 low」/「方向写反」的变异）
        ("LONG", 103.0, 102.5, 102.0, True),
        # 边界：high 恰等于 level 也算触及（杀掉 `>=` → `>`）
        ("LONG", 102.0, 101.5, 102.0, True),
        # 高点上不去，即使 low 在 level 下方也不算触及
        ("LONG", 101.9, 99.0, 102.0, False),
        # 空头看 low：高点还在 level 下方也算触及（方向分支被互换就测得出）
        ("SHORT", 97.5, 97.0, 98.0, True),
        # 边界：low 恰等于 level 也算触及（杀掉 `<=` → `<`）
        ("SHORT", 98.5, 98.0, 98.0, True),
        # 低点没下去，即使 high 在 level 上方也不算触及
        ("SHORT", 105.0, 98.2, 98.0, False),
    ],
    ids=[
        "long-touched",
        "long-exact",
        "long-untouched",
        "short-touched",
        "short-exact",
        "short-untouched",
    ],
)
def test_partial_touched_matrix(
    direction: Direction, high: float, low: float, level: float, expected: bool
) -> None:
    """触达判定：多头只看 high、空头只看 low，且 `>=`/`<=` 是闭区间（边界那根必须算触及）。"""
    bar = _bar(1, (100.0, high, low, 100.0))

    assert _partial_touched(direction, bar, level) is expected


def test_blended_gross_ignores_inconsistent_partial_state() -> None:
    """`partial_price=None` 但 `partial_size>0`（不可达态）：按「没分批」处理，不去碰 `fill_price(None)`。"""
    opened = replace(_trailing_open(target=110.0), partial_size=0.5)

    outcome = _close(
        opened, _bar(1, (100.5, 101.0, 99.0, 100.5)), CostModel(), TIME_STOP
    )

    assert outcome.gross_return == pytest.approx(0.005)
    assert outcome.partial_price is None


# —— 卡 7-10：R 的基准必须是**初始**止损（发现 7-8 的 trailing 用当前止损算出棘轮，一起修）——
def test_trail_measures_r_from_initial_stop_not_current() -> None:
    """R 用初始止损：当前止损 99.5（|entry−stop|=0.5）时，1R 仍是 2.0（初始 98）。

    跟踪位 = 106 − 0.5×2 = **105**；若错用当前止损会得到 106 − 0.25 = 105.75。
    """
    opened = replace(_trailing_open(best=106.0), stop_loss=99.5, initial_stop=98.0)

    trailed = _trail(opened, TRAIL_THRESHOLDS)

    assert trailed.stop_loss == pytest.approx(105.0)


def test_trail_never_loosens_below_current_stop() -> None:
    """钳位用**当前**止损：候选 105 比当前 105.5 松 → 保持 105.5（只收紧，不放松）。"""
    opened = replace(_trailing_open(best=106.0), stop_loss=105.5, initial_stop=98.0)

    trailed = _trail(opened, TRAIL_THRESHOLDS)

    assert trailed.stop_loss == pytest.approx(105.5)


def test_trail_short_uses_initial_stop_and_stays_tight() -> None:
    """空头：初始 102（R=2）、当前 100.5 → 跟踪位 = 95.5 + 0.5×2 = 96.5（`min` 方向不写反）。"""
    opened = replace(
        _trailing_open(direction="SHORT", stop=102.0, best=95.5),
        stop_loss=100.5,
        initial_stop=102.0,
    )

    trailed = _trail(opened, TRAIL_THRESHOLDS)

    assert trailed.stop_loss == pytest.approx(96.5)


def test_partial_level_measured_from_initial_stop() -> None:
    """分批价同样用初始止损：R=2（初始 98）、当前 99.5 时 1.5R 仍是 **103**（不是 100.75）。"""
    opened = replace(_trailing_open(target=120.0), stop_loss=99.5, initial_stop=98.0)
    thresholds = replace(
        DEFAULT_THRESHOLDS, partial_take_profit_r=1.5, partial_fraction=0.5
    )

    advanced, closed = _advance(
        opened, _bar(1, (100.0, 103.5, 99.6, 103.0)), CostModel(), thresholds
    )

    assert closed is None
    assert advanced is not None
    assert advanced.partial_price == pytest.approx(103.0)


def test_take_partial_long_uses_high_not_low() -> None:
    """多头分批只看 high：low 还在分批价上方也得触发（`_partial_touched(None, …)` 型变异会被抓到）。"""
    opened = _trailing_open()  # LONG entry=100 / stop=98 → 1R = 102

    advanced, closed = _advance(
        opened, _bar(1, (100.0, 103.0, 102.5, 102.8)), CostModel(), PARTIAL_THRESHOLDS
    )

    assert closed is None
    assert advanced is not None
    assert advanced.partial_price == pytest.approx(102.0)
