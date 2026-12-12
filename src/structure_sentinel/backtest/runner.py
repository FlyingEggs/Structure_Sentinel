"""回测 runner：逐 bar 调**同一个** ``run_pipeline``，再让成本模型与撮合规则生效。

三条不可协商的语义（卡 4-7 §4，卡 4-12 会复核）：
1. **下一根开盘成交**：第 ``i`` 根出信号，就用 ``bars[i+1].open`` 成交；最后一根出信号直接丢弃；
2. **一根 bar 只做一件事**：本 bar 平仓，就不在本 bar 再开新仓（避免同 bar 反复进出）；
3. **止损优先**：同一根 bar 同时触及止损与目标时按止损计入（悲观假设，绝不美化）。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from structure_sentinel.backtest.costs import fill_price, total_cost_fraction
from structure_sentinel.backtest.manifest import build_manifest, combined_data_hash
from structure_sentinel.backtest.metrics import summarize
from structure_sentinel.engine.pipeline import run_pipeline
from structure_sentinel.models.contracts import (
    BacktestResult,
    Bar,
    CostModel,
    Direction,
    EngineInput,
    InstrumentParams,
    TradeOutcome,
)
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.thresholds import DEFAULT_THRESHOLDS, Thresholds

WHERE = "backtest"
STOP = "STOP"
TARGET = "TARGET"
TIME_STOP = "TIME_STOP"
END_OF_DATA = "END_OF_DATA"
LONG: Direction = "LONG"


@dataclass(frozen=True, slots=True)
class _Open:
    """持仓中间态：成交记录 + 计划里的时间止损截止（不污染对外契约）。"""

    trade: TradeOutcome
    deadline: str | None


@dataclass(frozen=True, slots=True)
class _Run:
    """一次回放的固定上下文：把长参数表收进一个对象，避免函数参数爆炸。"""

    bars: Sequence[Bar]
    inputs: Sequence[EngineInput]
    params: InstrumentParams
    thresholds: Thresholds
    model: CostModel


def run_backtest(
    bars: Sequence[Bar],
    engine_inputs: Sequence[EngineInput],
    params: InstrumentParams,
    *,
    thresholds: Thresholds = DEFAULT_THRESHOLDS,
    model: CostModel | None = None,
) -> BacktestResult:
    """把「K 线 + 每根 bar 的引擎输入」回放成成交明细与指标。"""
    _require_alignment(bars, engine_inputs)
    run = _Run(
        bars=bars,
        inputs=engine_inputs,
        params=params,
        thresholds=thresholds,
        model=model if model is not None else CostModel(),
    )
    outcomes: list[TradeOutcome] = []
    opened: _Open | None = None
    for index in range(len(bars)):
        if opened is not None:
            opened, closed = _advance(opened, bars[index], run.model)
            if closed is not None:
                outcomes.append(closed)
            else:
                continue
        opened = _enter(run, index)
    if opened is not None:
        outcomes.append(_close(opened.trade, bars[-1], run.model, END_OF_DATA))
    records = tuple(outcomes)
    return BacktestResult(
        outcomes=records,
        metrics=summarize(records),
        manifest=build_manifest(
            data_hash=combined_data_hash(bars, engine_inputs),
            params=params,
            thresholds=thresholds,
        ),
        bars=len(bars),
    )


def _require_alignment(
    bars: Sequence[Bar], engine_inputs: Sequence[EngineInput]
) -> None:
    if not bars:
        raise SnapshotValidationError(f"{WHERE}.bars", "K 线为空")
    if len(bars) != len(engine_inputs):
        raise SnapshotValidationError(
            f"{WHERE}.engine_inputs",
            f"与 bars 长度不一致：bars={len(bars)} inputs={len(engine_inputs)}",
        )


def _enter(run: _Run, index: int) -> _Open | None:
    """第 index 根出信号，第 index+1 根开盘成交；缺字段或没有下一根都不做。"""
    if index + 1 >= len(run.bars):
        return None
    plan = run_pipeline(run.inputs[index], run.params, run.thresholds)
    if plan.decision != "TRADE" or plan.direction not in ("LONG", "SHORT"):
        return None
    if plan.stop_loss is None or plan.position_size_pct is None:
        return None
    next_bar = run.bars[index + 1]
    raw = _adverse_entry(next_bar, plan.direction, run.model)
    trade = TradeOutcome(
        symbol=plan.symbol,
        direction=plan.direction,
        entry_time=next_bar.timestamp,
        entry_price=fill_price(raw, plan.direction, run.model, opening=True),
        exit_time=None,
        exit_price=None,
        stop_loss=plan.stop_loss,
        take_profit=plan.take_profit,
        size_pct=plan.position_size_pct,
        gross_return=0.0,
        net_return=0.0,
        exit_reason="",
        holding_days=0.0,
    )
    return _Open(trade=trade, deadline=plan.max_holding_deadline)


def _adverse_entry(bar: Bar, direction: Direction, model: CostModel) -> float:
    """``adverse_fill=True`` 时按最坏成交价入场（多头取 high、空头取 low）。"""
    if not model.adverse_fill:
        return bar.open
    return bar.high if direction == LONG else bar.low


def _advance(
    opened: _Open, bar: Bar, model: CostModel
) -> tuple[_Open | None, TradeOutcome | None]:
    """推进一根 bar：返回 (仍在持仓, 已平仓成交)，两者至多一个非 None。"""
    trade = opened.trade
    if _hit_stop(trade, bar):
        return None, _close(trade, bar, model, STOP, price=trade.stop_loss)
    if _hit_target(trade, bar):
        return None, _close(trade, bar, model, TARGET, price=trade.take_profit)
    if _past_deadline(opened, bar):
        return None, _close(trade, bar, model, TIME_STOP)
    return opened, None


def _hit_stop(trade: TradeOutcome, bar: Bar) -> bool:
    if trade.stop_loss is None:
        return False
    if trade.direction == LONG:
        return bar.low <= trade.stop_loss
    return bar.high >= trade.stop_loss


def _hit_target(trade: TradeOutcome, bar: Bar) -> bool:
    if trade.take_profit is None:
        return False
    if trade.direction == LONG:
        return bar.high >= trade.take_profit
    return bar.low <= trade.take_profit


def _past_deadline(opened: _Open, bar: Bar) -> bool:
    """没有显式截止时间就只靠止损/目标（不臆造时间止损）。"""
    if opened.deadline is None:
        return False
    return bar.timestamp > opened.deadline


def _close(
    trade: TradeOutcome,
    bar: Bar,
    model: CostModel,
    reason: str,
    *,
    price: float | None = None,
) -> TradeOutcome:
    """按给定价格（缺省用开盘价）平仓，并扣掉手续费与资金费。"""
    raw = bar.open if price is None else price
    exit_price = fill_price(raw, trade.direction, model, opening=False)
    gross = _gross_return(trade.direction, trade.entry_price, exit_price)
    days = _holding_days(trade.entry_time, bar.timestamp)
    return TradeOutcome(
        symbol=trade.symbol,
        direction=trade.direction,
        entry_time=trade.entry_time,
        entry_price=trade.entry_price,
        exit_time=bar.timestamp,
        exit_price=exit_price,
        stop_loss=trade.stop_loss,
        take_profit=trade.take_profit,
        size_pct=trade.size_pct,
        gross_return=gross,
        net_return=gross - total_cost_fraction(model, days),
        exit_reason=reason,
        holding_days=days,
    )


def _gross_return(direction: Direction, entry: float, exit_price: float) -> float:
    if entry <= 0.0:
        raise SnapshotValidationError(f"{WHERE}.entry_price", "入场价必须为正")
    move = (exit_price - entry) / entry
    return move if direction == LONG else -move


def _holding_days(entry_time: str, exit_time: str) -> float:
    try:
        span = datetime.fromisoformat(exit_time) - datetime.fromisoformat(entry_time)
    except ValueError:
        return 0.0
    return max(span.total_seconds() / 86_400.0, 0.0)
