"""第 8 层：退出机制——止损（固定距离 / ATR）、止盈（满足 R:R 的下一燃料区）、时间止损按截止时刻。

三个数字全部来自可复算的输入：止损距离（品种参数，或 ATR × 倍数）、燃料区（结构坐标）、
时间止损（品种参数 + 快照时间）。没有合格燃料区时按 ``max(2R, min_reward_risk)`` 合成目标，
绝不"凭感觉"。

卡 7-7 的两处口径（都要过得了卡 7-6 的 R:R 闸门，否则它会把交易全拒）：
- **目标**：不再固定取"最近"一档，而是取同侧**第一个满足**
  ``距离 ≥ min_reward_risk × 止损距离`` 的燃料区（24 桶 volume_profile 的最近一档通常只离 0.2–0.4%，
  配 2% 止损时 R:R ≈ 0.1–0.25 —— 这正是卡 7-6 复测「9 点全 0 成交」的成因）；
- **止损**：真正读 ``params.stop_method``（``"ATR"`` → ``atr_pct ÷ 100 × atr_multiplier``）；
  样本不足或 ATR 非正时**回退** ``stop_distance_pct`` 并标 ``ATR_FALLBACK``（不抛错：短序列很常见）。

卡 7-8 追加**移动止损**（``next_trailing_stop``）：它不进 ``ExitPlan``（契约零改动），
是持有者逐 bar 施加的路径规则——本模块只提供纯函数，回测 runner 负责「只用已收盘 bar 的极值」的时序。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from structure_sentinel.engine.layers.market_state import ADX_PERIOD, compute_atr_pct
from structure_sentinel.models.analysis import FuelStructure
from structure_sentinel.models.contracts import (
    Direction,
    ExitPlan,
    InstrumentParams,
    PriceBar,
)
from structure_sentinel.services.thresholds import DEFAULT_THRESHOLDS, Thresholds

TWO_R_MULTIPLIER = 2.0
PERCENT = 100.0
# compute_atr_pct 要求 period + 1 根（至少要有一根 TR 可算）
MIN_ATR_BARS = ADX_PERIOD + 1
STOP_FIXED = "FIXED"
STOP_ATR = "ATR"
STOP_ATR_FALLBACK = "ATR_FALLBACK"


@dataclass(frozen=True, slots=True)
class StopChoice:
    """止损距离 + 来源（``FIXED`` / ``ATR`` / ``ATR_FALLBACK``）；不进契约，只供流水线留痕。"""

    distance_pct: float
    source: str


@dataclass(frozen=True, slots=True)
class ExitRequest:
    """一次 L8 调用的全部输入（收敛成一个对象：既避免 7 个关键字参数触发 PLR0913，也方便测试构造）。"""

    direction: Direction
    price: float
    fuel: FuelStructure
    params: InstrumentParams
    deadline: str | None
    thresholds: Thresholds = DEFAULT_THRESHOLDS
    stop: StopChoice | None = None


def build_exit_plan(request: ExitRequest) -> ExitPlan:
    """多头：止损在下方、目标上方合格燃料区；空头反之。"""
    choice = request.stop if request.stop is not None else choose_stop(request.params)
    sign = direction_sign(request.direction)
    distance = choice.distance_pct
    return ExitPlan(
        stop_loss=request.price * (1.0 - sign * distance),
        take_profit=_target_price(
            fuel=request.fuel,
            price=request.price,
            direction=request.direction,
            distance=distance,
            thresholds=request.thresholds,
        ),
        deadline=request.deadline,
    )


def choose_stop(
    params: InstrumentParams, bars: Sequence[PriceBar] | None = None
) -> StopChoice:
    """按 ``params.stop_method`` 给出止损距离；ATR 样本不足时回退固定距离并留痕。"""
    if params.stop_method != "ATR":
        return StopChoice(distance_pct=params.stop_distance_pct, source=STOP_FIXED)
    if bars is None or len(bars) < MIN_ATR_BARS:
        return StopChoice(
            distance_pct=params.stop_distance_pct, source=STOP_ATR_FALLBACK
        )
    distance = compute_atr_pct(bars) / PERCENT * params.atr_multiplier
    if distance <= 0.0:
        return StopChoice(
            distance_pct=params.stop_distance_pct, source=STOP_ATR_FALLBACK
        )
    return StopChoice(distance_pct=distance, source=STOP_ATR)


def direction_sign(direction: Direction) -> float:
    """多头 +1 / 空头 -1（只看方向）。"""
    return 1.0 if direction == "LONG" else -1.0


def _target_price(
    *,
    fuel: FuelStructure,
    price: float,
    direction: Direction,
    distance: float,
    thresholds: Thresholds,
) -> float:
    """目标：同侧第一个满足 R:R 门槛的燃料区；没有就按 ``max(2R, min_reward_risk)`` 合成。"""
    sign = direction_sign(direction)
    required = thresholds.min_reward_risk * distance
    candidates = [
        zone
        for zone in fuel.zones
        if _is_profit_side(zone.side, zone.price, price, direction)
        and (zone.price / price - 1.0) * sign >= required
    ]
    if candidates:
        nearest = min(candidates, key=lambda zone: abs(zone.price - price))
        return nearest.price
    multiple = max(TWO_R_MULTIPLIER, thresholds.min_reward_risk)
    return price * (1.0 + sign * multiple * distance)


# —— 卡 7-10：分批止盈（分段离场）—— 路径规则，同样不进 ExitPlan ——
def partial_take_profit_level(
    *,
    direction: Direction,
    entry: float,
    stop_loss: float | None,
    thresholds: Thresholds,
) -> float | None:
    """第一批落袋价：`entry + partial_take_profit_r × R`（空头取下方）；返回 ``None`` = **不分批**。

    返回 None 的情形：``partial_take_profit_r <= 0``（默认关闭）/ 没有初始止损 /
    ``partial_fraction`` 不在 ``(0, 1)`` 开区间 / ``R = |entry − stop_loss| <= 0``。
    注意：与 :func:`next_trailing_stop` 不同，分批是**事先挂好的限价单**，可以由**当前 bar** 的极值触发
    （trailing 必须等 bar 收盘，否则就是拿本根极值判本根）。
    """
    if thresholds.partial_take_profit_r <= 0.0 or stop_loss is None:
        return None
    if not 0.0 < thresholds.partial_fraction < 1.0:
        return None
    risk = abs(entry - stop_loss)
    if risk <= 0.0:
        return None
    distance = thresholds.partial_take_profit_r * risk
    if direction == "LONG":
        return entry + distance
    return entry - distance


# —— 卡 7-8：移动止损（trailing stop）—— 路径规则，不是计划字段 ——
def next_trailing_stop(
    *,
    direction: Direction,
    entry: float,
    stop_loss: float | None,
    best_price: float,
    thresholds: Thresholds,
) -> float | None:
    """给定「已收盘的极值」算下一根该用的止损；返回 ``None`` = **不移动**。

    返回 None 的情形：阈值关闭（``trail_trigger_r <= 0``，默认）、没有初始止损、
    ``R = |entry − stop_loss| <= 0``、浮动盈利还没到 ``trail_trigger_r × R``。
    触发后：多头 ``max(best_price − trail_distance_r × R, 原止损)``、空头
    ``min(best_price + trail_distance_r × R, 原止损)`` —— **只收紧、绝不放松**。
    """
    trigger = thresholds.trail_trigger_r
    if trigger <= 0.0 or stop_loss is None:
        return None
    risk = abs(entry - stop_loss)
    if risk <= 0.0:
        return None
    long_side = direction == "LONG"
    best_move = best_price - entry if long_side else entry - best_price
    if best_move < trigger * risk:
        return None
    distance = thresholds.trail_distance_r * risk
    if long_side:
        return max(best_price - distance, stop_loss)
    return min(best_price + distance, stop_loss)


def _is_profit_side(
    side: str, level: float, price: float, direction: Direction
) -> bool:
    """燃料区是否在「该方向赚钱的那一侧」：多头看上方空单区，空头看下方多单区。"""
    if direction == "LONG":
        return side == "short" and level > price
    return side == "long" and level < price
