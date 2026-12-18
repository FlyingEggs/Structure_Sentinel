"""回测 runner：逐 bar 调**同一个** ``run_pipeline``，再让成本模型与撮合规则生效。

三条不可协商的语义（卡 4-7 §4，卡 4-12 会复核）：
1. **下一根开盘成交**：第 ``i`` 根出信号，就用 ``bars[i+1].open`` 成交；最后一根出信号直接丢弃；
2. **一根 bar 只做一件事**：本 bar 平仓，就不在本 bar 再开新仓（避免同 bar 反复进出）；
3. **止损优先**：同一根 bar 同时触及止损与目标时按止损计入（悲观假设，绝不美化）。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime

from structure_sentinel.backtest.costs import fill_price, total_cost_fraction
from structure_sentinel.backtest.manifest import build_manifest, combined_data_hash
from structure_sentinel.backtest.metrics import summarize
from structure_sentinel.engine.layers.exit import (
    next_trailing_stop,
    partial_take_profit_level,
)
from structure_sentinel.engine.pipeline import run_pipeline
from structure_sentinel.execution.risk_gate import evaluate_gate
from structure_sentinel.models.contracts import (
    BacktestResult,
    Bar,
    CostModel,
    Direction,
    EngineInput,
    GateContext,
    InstrumentParams,
    SessionState,
    TradeOutcome,
    TradePlan,
)
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.thresholds import DEFAULT_THRESHOLDS, Thresholds

WHERE = "backtest"
STOP = "STOP"
TARGET = "TARGET"
TIME_STOP = "TIME_STOP"
END_OF_DATA = "END_OF_DATA"
LONG: Direction = "LONG"
# 回测里的闸门上下文：K 线回放默认视为可交易（时段/合规的实证留实盘闸门）
BACKTEST_SESSION = SessionState(is_open=True, label="BACKTEST")


@dataclass(frozen=True, slots=True)
class _Open:
    """持仓中间态：入场要素 + 计划里的时间止损截止（不污染对外契约）。

    卡 7-8：``best_price`` 是「已收盘 bar」里最有利的极值（多头取 high 最大、空头取 low 最小），
    起点为入场价（**不回溯信号 bar**）；每根 bar 结束后并入自己的极值，供**下一根**的移动止损用。

    卡 7-10：``partial_price`` / ``partial_size`` 记录**已经落袋的第一批**（价 + 比例）；
    ``partial_price is None`` 即「还没分批」（也等价于分批被关闭）。
    """

    symbol: str
    direction: Direction
    entry_time: str
    entry_price: float
    stop_loss: float | None
    take_profit: float | None
    size_pct: float
    deadline: str | None
    best_price: float
    partial_price: float | None = None
    partial_size: float = 0.0
    initial_stop: float | None = None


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
            opened, closed = _advance(opened, bars[index], run.model, run.thresholds)
            if closed is not None:
                outcomes.append(closed)
            else:
                continue
        opened = _enter(run, index)
    if opened is not None:
        outcomes.append(_close(opened, bars[-1], run.model, END_OF_DATA))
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
    """第 index 根出信号，第 index+1 根开盘成交；缺字段或没有下一根都不做。

    卡 9-4：候选计划必须过 ``evaluate_gate``（与实盘/纸交易同一条闸门）：
    ``REJECT`` 不建仓；``APPROVE`` 与 ``NEED_CONFIRM`` 都按可执行计划（调整副本优先）建仓
    ——回测没有人工确认节点，``NEED_CONFIRM`` 按「已确认」口径，只把 ``REJECT`` 视为不建仓。
    """
    if index + 1 >= len(run.bars):
        return None
    engine_input = run.inputs[index]
    plan = run_pipeline(engine_input, run.params, run.thresholds)
    if plan.decision != "TRADE" or plan.direction not in ("LONG", "SHORT"):
        return None
    executable = _gate_plan(plan, run, engine_input)
    if executable is None:
        return None
    if executable.stop_loss is None or executable.position_size_pct is None:
        return None
    next_bar = run.bars[index + 1]
    raw = _adverse_entry(next_bar, executable.direction, run.model)
    entry_price = fill_price(raw, executable.direction, run.model, opening=True)
    return _Open(
        symbol=executable.symbol,
        direction=executable.direction,
        entry_time=next_bar.timestamp,
        entry_price=entry_price,
        stop_loss=executable.stop_loss,
        take_profit=executable.take_profit,
        size_pct=executable.position_size_pct,
        deadline=executable.max_holding_deadline,
        best_price=entry_price,
        initial_stop=executable.stop_loss,
    )


def _gate_plan(
    plan: TradePlan, run: _Run, engine_input: EngineInput
) -> TradePlan | None:
    """过闸门：``REJECT`` → ``None``（不建仓）；否则返回可执行计划（调整副本优先，卡 9-4）。"""
    gate = evaluate_gate(
        plan,
        GateContext(
            params=run.params,
            constraints=engine_input.constraints,
            session=BACKTEST_SESSION,
            live=False,
            blackout=False,
        ),
    )
    if gate.status == "REJECT":
        return None
    return gate.adjusted_plan or plan


def _adverse_entry(bar: Bar, direction: Direction, model: CostModel) -> float:
    """``adverse_fill=True`` 时按最坏成交价入场（多头取 high、空头取 low）。"""
    if not model.adverse_fill:
        return bar.open
    return bar.high if direction == LONG else bar.low


def _advance(
    opened: _Open,
    bar: Bar,
    model: CostModel,
    thresholds: Thresholds = DEFAULT_THRESHOLDS,
) -> tuple[_Open | None, TradeOutcome | None]:
    """推进一根 bar：返回 (仍在持仓, 已平仓成交)，两者至多一个非 None。

    卡 7-8 的时序（**最容易写错的一条**）：先用**上一根已收盘 bar** 的极值更新移动止损，
    再用更新后的止损判本根是否被打到；本根的极值只在「本根没打掉仓位」之后才并入 ``best_price``
    —— 同根 bar 的 high/low 不得同时用来抬止损和判止损（那是拿未来极值判当下，回测里最贵的假象）。

    卡 7-10：分批止盈排在**止损之后**、目标之前——同一根 bar 既打到止损又触及分批价时按止损整笔离场
    （悲观 tie-break，与模块头部的「止损优先」一致）；分批是事先挂好的限价单，**允许**由本根极值触发。
    """
    opened = _trail(opened, thresholds)
    if _hit_stop(opened, bar):
        return None, _close(opened, bar, model, STOP, price=opened.stop_loss)
    opened = _take_partial(opened, bar, thresholds)
    if _hit_target(opened, bar):
        return None, _close(opened, bar, model, TARGET, price=opened.take_profit)
    if _past_deadline(opened, bar):
        return None, _close(opened, bar, model, TIME_STOP)
    return _mark_best(opened, bar), None


def _take_partial(opened: _Open, bar: Bar, thresholds: Thresholds) -> _Open:
    """本根极值触及分批价就落袋第一批（只做一次；``partial_take_profit_r=0`` 时原样返回）。"""
    if opened.partial_price is not None:
        return opened
    level = partial_take_profit_level(
        direction=opened.direction,
        entry=opened.entry_price,
        stop_loss=_risk_stop(opened),
        thresholds=thresholds,
    )
    if level is None or not _partial_touched(opened.direction, bar, level):
        return opened
    return replace(
        opened, partial_price=level, partial_size=thresholds.partial_fraction
    )


def _partial_touched(direction: Direction, bar: Bar, level: float) -> bool:
    """分批价是否被本根 bar 的有利极值触及（多头看 high、空头看 low）。"""
    if direction == LONG:
        return bar.high >= level
    return bar.low <= level


def _risk_stop(opened: _Open) -> float | None:
    """R 的基准 = **初始**止损（卡 7-8 / 7-10 的 D2）。

    当前 ``stop_loss`` 会被 trailing 收紧，拿它去算 R 会让跟踪距离/分批距离越算越小（棘轮）——
    所以必须用开仓时的止损；``initial_stop`` 缺省时退回 ``stop_loss``（老夹具/单测用）。
    """
    return opened.stop_loss if opened.initial_stop is None else opened.initial_stop


def _trail(opened: _Open, thresholds: Thresholds) -> _Open:
    """按「已收盘极值」收紧止损；`trail_trigger_r = 0`（默认）时原样返回（关闭即恒等）。

    R 用初始止损（`_risk_stop`）；结果再与**当前**止损取较紧者（只收紧、绝不放松）。
    """
    stop = next_trailing_stop(
        direction=opened.direction,
        entry=opened.entry_price,
        stop_loss=_risk_stop(opened),
        best_price=opened.best_price,
        thresholds=thresholds,
    )
    if stop is None:
        return opened
    current = opened.stop_loss
    if current is not None:
        stop = max(stop, current) if opened.direction == LONG else min(stop, current)
    return replace(opened, stop_loss=stop)


def _mark_best(opened: _Open, bar: Bar) -> _Open:
    """本根已收盘：把它的极值并入 ``best_price``（供**下一根**的移动止损用）。"""
    if opened.direction == LONG:
        return replace(opened, best_price=max(opened.best_price, bar.high))
    return replace(opened, best_price=min(opened.best_price, bar.low))


def _hit_stop(opened: _Open, bar: Bar) -> bool:
    if opened.stop_loss is None:
        return False
    if opened.direction == LONG:
        return bar.low <= opened.stop_loss
    return bar.high >= opened.stop_loss


def _hit_target(opened: _Open, bar: Bar) -> bool:
    if opened.take_profit is None:
        return False
    if opened.direction == LONG:
        return bar.high >= opened.take_profit
    return bar.low <= opened.take_profit


def _past_deadline(opened: _Open, bar: Bar) -> bool:
    """没有显式截止时间就只靠止损/目标（不臆造时间止损）。"""
    if opened.deadline is None:
        return False
    return bar.timestamp > opened.deadline


def _close(
    opened: _Open,
    bar: Bar,
    model: CostModel,
    reason: str,
    *,
    price: float | None = None,
) -> TradeOutcome:
    """按给定价格（缺省用开盘价）平仓，并扣掉手续费与资金费。

    卡 7-10：若已分批，``gross_return`` 取两腿加权（见 :func:`_blended_gross`）；成本仍按**全额 × 最终持仓天数**扣一次
    （价差/手续费按名义额线性 ⇒ 两腿合计等价于一次往返；资金费按全额而非两腿折算，**偏悲观**）。
    """
    raw = bar.open if price is None else price
    exit_price = fill_price(raw, opened.direction, model, opening=False)
    gross = _blended_gross(opened, exit_price, model)
    days = _holding_days(opened.entry_time, bar.timestamp)
    return TradeOutcome(
        symbol=opened.symbol,
        direction=opened.direction,
        entry_time=opened.entry_time,
        entry_price=opened.entry_price,
        exit_time=bar.timestamp,
        exit_price=exit_price,
        stop_loss=opened.stop_loss,
        take_profit=opened.take_profit,
        size_pct=opened.size_pct,
        gross_return=gross,
        net_return=gross - total_cost_fraction(model, days),
        exit_reason=reason,
        holding_days=days,
        partial_fraction=opened.partial_size,
        partial_price=opened.partial_price,
    )


def _blended_gross(opened: _Open, exit_price: float, model: CostModel) -> float:
    """两腿加权毛收益：`f × r_partial + (1 − f) × r_rest`；没分批就是整笔毛收益。

    分批腿的成交价同样过 :func:`fill_price`（``opening=False``）—— 价差/滑点对两腿按比例各收一次。
    """
    rest = _gross_return(opened.direction, opened.entry_price, exit_price)
    if opened.partial_price is None or opened.partial_size <= 0.0:
        return rest
    first_price = fill_price(
        opened.partial_price, opened.direction, model, opening=False
    )
    first = _gross_return(opened.direction, opened.entry_price, first_price)
    fraction = opened.partial_size
    return fraction * first + (1.0 - fraction) * rest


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
