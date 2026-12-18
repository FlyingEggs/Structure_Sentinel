"""L8 退出：止损（固定/ATR）、止盈（满足 R:R 的下一燃料区）、无燃料时回退。"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from typing import Any, Literal

import pytest

from structure_sentinel.engine.layers.exit import (
    MIN_ATR_BARS,
    STOP_ATR,
    STOP_ATR_FALLBACK,
    STOP_FIXED,
    ExitRequest,
    StopChoice,
    _is_profit_side,
    build_exit_plan,
    choose_stop,
    next_trailing_stop,
    partial_take_profit_level,
)
from structure_sentinel.models.analysis import FuelStructure
from structure_sentinel.models.contracts import Direction, PriceBar
from structure_sentinel.models.market import LiquidationZone
from structure_sentinel.services.adapters.btc import BTC_PARAMS
from structure_sentinel.services.fuel_structure import analyze_fuel
from structure_sentinel.services.thresholds import DEFAULT_THRESHOLDS, Thresholds

PRICE = 100.0
DEADLINE = "2026-12-15T00:00:00+00:00"
TARGETS = (
    LiquidationZone(price=105.0, notional_usd=200_000_000.0, side="short"),
    LiquidationZone(price=95.0, notional_usd=200_000_000.0, side="long"),
)


def _fuel(zones: tuple[LiquidationZone, ...] = ()) -> FuelStructure:
    return analyze_fuel(zones, price=PRICE)


def _request(
    direction: Direction = "LONG",
    zones: tuple[LiquidationZone, ...] = (),
    **overrides: Any,
) -> ExitRequest:
    """把「一次 L8 调用」的样板收在一处；用例只覆盖它关心的那个字段。"""
    base = ExitRequest(
        direction=direction,
        price=PRICE,
        fuel=_fuel(zones),
        params=BTC_PARAMS,
        deadline=DEADLINE,
    )
    return replace(base, **overrides)


@pytest.mark.parametrize(
    ("direction", "expected_stop", "expected_target"),
    [("LONG", 98.0, 105.0), ("SHORT", 102.0, 95.0)],
)
def test_stop_and_target_follow_direction(
    direction: Direction, expected_stop: float, expected_target: float
) -> None:
    """多头止损在下方、目标取上方燃料区；空头反之。"""
    plan = build_exit_plan(_request(direction, TARGETS))

    assert plan.stop_loss == pytest.approx(expected_stop)
    assert plan.take_profit == pytest.approx(expected_target)
    assert plan.deadline == DEADLINE


@pytest.mark.parametrize(
    ("direction", "expected_target"),
    [("LONG", 104.0), ("SHORT", 96.0)],
)
def test_target_falls_back_to_two_r(
    direction: Direction, expected_target: float
) -> None:
    """没有燃料区时，止盈回退为两倍止损距离。"""
    plan = build_exit_plan(_request(direction))

    assert plan.take_profit == pytest.approx(expected_target)


@pytest.mark.parametrize(
    ("direction", "expected_stop"),
    [("LONG", 98.5), ("SHORT", 101.5)],
)
def test_stop_uses_instrument_distance(
    direction: Direction, expected_stop: float
) -> None:
    """止损距离来自品种参数（1.5%）。"""
    plan = build_exit_plan(
        _request(
            direction,
            params=replace(BTC_PARAMS, stop_distance_pct=0.015),
            deadline=None,
        )
    )

    assert plan.stop_loss == pytest.approx(expected_stop)
    assert plan.take_profit is not None
    assert plan.deadline is None


# —— 卡 7-7 杠杆 B：止损支持 stop_method / ATR ——
# 恒定振幅 2（high 101 / low 99 / close 100）→ TR 恒为 2 → ATR% = 2.0
ATR_BARS: tuple[PriceBar, ...] = tuple(
    PriceBar(close=PRICE, volume=1.0, high=101.0, low=99.0) for _ in range(MIN_ATR_BARS)
)
FLAT_BARS: tuple[PriceBar, ...] = tuple(
    PriceBar(close=PRICE, volume=1.0, high=PRICE, low=PRICE)
    for _ in range(MIN_ATR_BARS)
)
ATR_PARAMS = replace(BTC_PARAMS, stop_method="ATR", atr_multiplier=2.0)


def test_atr_stop_is_atr_pct_times_multiplier() -> None:
    """`stop_method="ATR"` → `atr_pct ÷ 100 × atr_multiplier`（ATR 2% × 2.0 = 4%）。"""
    choice = choose_stop(ATR_PARAMS, ATR_BARS)

    assert choice.source == STOP_ATR
    assert choice.distance_pct == pytest.approx(0.04)


@pytest.mark.parametrize("method", ["TECHNICAL", "FIXED"])
def test_non_atr_methods_keep_instrument_distance(
    method: Literal["TECHNICAL", "FIXED"],
) -> None:
    """`TECHNICAL` / `FIXED` 沿用固定 `stop_distance_pct`（行为与卡 7-6 一致）。"""
    choice = choose_stop(replace(BTC_PARAMS, stop_method=method), ATR_BARS)

    assert choice.source == STOP_FIXED
    assert choice.distance_pct == pytest.approx(BTC_PARAMS.stop_distance_pct)


@pytest.mark.parametrize(
    "bars",
    [None, ATR_BARS[: MIN_ATR_BARS - 1]],
)
def test_atr_stop_falls_back_when_bars_insufficient(
    bars: Sequence[PriceBar] | None,
) -> None:
    """K 线不足（或没给）→ 回退固定距离并留痕 `ATR_FALLBACK`（不抛错）。"""
    choice = choose_stop(ATR_PARAMS, bars)

    assert choice.source == STOP_ATR_FALLBACK
    assert choice.distance_pct == pytest.approx(BTC_PARAMS.stop_distance_pct)


def test_atr_stop_falls_back_when_atr_is_zero() -> None:
    """ATR 为 0（全平 K 线）→ 回退固定距离（不能用 0 止损去算仓位）。"""
    choice = choose_stop(ATR_PARAMS, FLAT_BARS)

    assert choice.source == STOP_ATR_FALLBACK
    assert choice.distance_pct == pytest.approx(BTC_PARAMS.stop_distance_pct)


def test_explicit_stop_choice_is_used() -> None:
    """显式传入 `StopChoice` 时不再自己算（流水线复用同一次 ATR 结果）。"""
    plan = build_exit_plan(
        _request(
            "LONG",
            deadline=None,
            stop=StopChoice(distance_pct=0.05, source=STOP_FIXED),
        )
    )

    assert plan.stop_loss == pytest.approx(95.0)


# —— 卡 7-7 杠杆 A：目标顺延到「满足 R:R 的燃料区」——
TWO_ZONES_UP = (
    LiquidationZone(price=102.0, notional_usd=200_000_000.0, side="short"),
    LiquidationZone(price=105.0, notional_usd=200_000_000.0, side="short"),
)
TWO_ZONES_DOWN = (
    LiquidationZone(price=98.0, notional_usd=200_000_000.0, side="long"),
    LiquidationZone(price=95.0, notional_usd=200_000_000.0, side="long"),
)


@pytest.mark.parametrize(
    ("direction", "zones", "expected_target"),
    [
        ("LONG", TWO_ZONES_UP, 105.0),
        ("SHORT", TWO_ZONES_DOWN, 95.0),
    ],
)
def test_target_skips_zone_below_reward_risk(
    direction: Direction,
    zones: tuple[LiquidationZone, ...],
    expected_target: float,
) -> None:
    """最近一档只有 2%（R:R=1.0 < 1.5）→ 跳过它，取下一档满足门槛的区（5%）。"""
    plan = build_exit_plan(_request(direction, zones, deadline=None))

    assert plan.take_profit == pytest.approx(expected_target)


@pytest.mark.parametrize(
    ("direction", "zones", "expected_target"),
    [
        (
            "LONG",
            (LiquidationZone(price=101.0, notional_usd=2e8, side="short"),),
            104.0,
        ),
        # 只有「不该用」的那一侧（下方多单区）→ 对多头没有合格目标
        ("LONG", (LiquidationZone(price=90.0, notional_usd=2e8, side="long"),), 104.0),
        ("SHORT", (LiquidationZone(price=99.0, notional_usd=2e8, side="long"),), 96.0),
    ],
)
def test_target_synthesizes_when_no_zone_qualifies(
    direction: Direction,
    zones: tuple[LiquidationZone, ...],
    expected_target: float,
) -> None:
    """没有合格燃料区 → 合成 `max(2R, min_reward_risk)` 目标（不是硬取最近的）。"""
    plan = build_exit_plan(_request(direction, zones, deadline=None))

    assert plan.take_profit == pytest.approx(expected_target)


def test_target_synthetic_uses_min_reward_risk_when_above_two_r() -> None:
    """`min_reward_risk` 大于 2 时，合成目标按它算（否则闸门会拒）。"""
    thresholds = replace(DEFAULT_THRESHOLDS, min_reward_risk=3.0)

    plan = build_exit_plan(_request("LONG", deadline=None, thresholds=thresholds))

    assert plan.take_profit == pytest.approx(
        PRICE * (1.0 + 3.0 * BTC_PARAMS.stop_distance_pct)
    )


# —— 卡 7-7 变异回填：`_is_profit_side` 的方向/边界矩阵 + 多档候选的「取最近」——
@pytest.mark.parametrize(
    ("side", "level", "direction", "expected"),
    [
        ("short", 105.0, "LONG", True),
        # 边界：恰等于现价不算「上方」（杀 `>` → `>=`）
        ("short", PRICE, "LONG", False),
        # 同侧但方向反：下方空单区不是多头的目标（杀 `and` → `or`）
        ("short", 95.0, "LONG", False),
        ("long", 95.0, "LONG", False),  # 错边
        ("long", 95.0, "SHORT", True),
        # 边界：恰等于现价不算「下方」（杀 `<` → `<=`）
        ("long", PRICE, "SHORT", False),
        ("long", 105.0, "SHORT", False),  # 同侧但方向反（杀 `and` → `or`）
        ("short", 105.0, "SHORT", False),  # 错边
    ],
)
def test_is_profit_side_matrix(
    side: str, level: float, direction: Direction, expected: bool
) -> None:
    """燃料区必须在「该方向赚钱的那一侧」：同侧 + 方向 + 严格越过现价，缺一不可。"""
    assert _is_profit_side(side, level, PRICE, direction) is expected


QUALIFYING_UP = (
    LiquidationZone(price=105.0, notional_usd=200_000_000.0, side="short"),
    LiquidationZone(price=110.0, notional_usd=200_000_000.0, side="short"),
)
QUALIFYING_DOWN = (
    LiquidationZone(price=95.0, notional_usd=200_000_000.0, side="long"),
    LiquidationZone(price=90.0, notional_usd=200_000_000.0, side="long"),
)


@pytest.mark.parametrize(
    ("direction", "zones", "expected_target"),
    [("LONG", QUALIFYING_UP, 105.0), ("SHORT", QUALIFYING_DOWN, 95.0)],
)
def test_target_picks_the_nearest_qualifying_zone(
    direction: Direction,
    zones: tuple[LiquidationZone, ...],
    expected_target: float,
) -> None:
    """多档都合格时取**最近**那档（`min(key=…)` 不能被去掉或写错方向）。"""
    plan = build_exit_plan(_request(direction, zones, deadline=None))

    assert plan.take_profit == pytest.approx(expected_target)


def test_target_accepts_zone_exactly_at_reward_risk_floor() -> None:
    """边界：距离**恰等于** `min_reward_risk × 止损距离` 的燃料区必须入选（门槛是「不低于」）。

    数值刻意取 2 的幂（64 → 48、止损 25%），避免 `98/100-1` 这类浮点误差把边界抹平。
    """
    zones = (LiquidationZone(price=48.0, notional_usd=200_000_000.0, side="long"),)

    plan = build_exit_plan(
        _request(
            "SHORT",
            zones,
            price=64.0,
            params=replace(BTC_PARAMS, stop_distance_pct=0.25),
            deadline=None,
            thresholds=replace(DEFAULT_THRESHOLDS, min_reward_risk=1.0),
        )
    )

    assert plan.take_profit == pytest.approx(48.0)


# —— 卡 7-8：移动止损（`next_trailing_stop` 纯函数）——
# 触发：浮动盈利 ≥ trail_trigger_r × R；触发后止损 = 最有利价 ∓ trail_distance_r × R（只收紧）
TRAIL_ON = replace(DEFAULT_THRESHOLDS, trail_trigger_r=1.0, trail_distance_r=0.5)
# 距离给到 10R：候选止损会掉到原止损的「松」一侧，用来验证 max/min 的「只收紧」钳位
TRAIL_WIDE = replace(DEFAULT_THRESHOLDS, trail_trigger_r=1.0, trail_distance_r=10.0)


@pytest.mark.parametrize(
    ("direction", "entry", "stop", "best", "thresholds", "expected"),
    [
        # 关闭（默认）：无论浮盈多少都不动
        ("LONG", 100.0, 98.0, 110.0, DEFAULT_THRESHOLDS, None),
        # 没有初始止损 → 算不出 R
        ("LONG", 100.0, None, 110.0, TRAIL_ON, None),
        # R = 0（止损恰在入场价）→ 算不出 R，不能除零也不能瞎移动
        ("LONG", 100.0, 100.0, 110.0, TRAIL_ON, None),
        # 边界：R 恰为 1.0 必须照常触发（`risk <= 0.0` 被写成 `<= 1.0` 会把「1% 止损」全判成算不出 R）
        ("LONG", 100.0, 99.0, 101.0, TRAIL_ON, 100.5),
        ("SHORT", 100.0, 101.0, 99.0, TRAIL_ON, 99.5),
        # 差一点没到触发线（浮盈 1.9R < 1.0 × 2.0）
        ("LONG", 100.0, 98.0, 101.9, TRAIL_ON, None),
        # 边界：浮盈**恰等于**触发线也必须触发（`<` 写成 `<=` 会漏掉 102）
        ("LONG", 100.0, 98.0, 102.0, TRAIL_ON, 101.0),
        # 多头触发：110 − 0.5 × 2 = 109
        ("LONG", 100.0, 98.0, 110.0, TRAIL_ON, 109.0),
        ("SHORT", 100.0, 102.0, 98.1, TRAIL_ON, None),
        ("SHORT", 100.0, 102.0, 98.0, TRAIL_ON, 99.0),
        # 空头触发：94 + 0.5 × 2 = 95
        ("SHORT", 100.0, 102.0, 94.0, TRAIL_ON, 95.0),
        # 只收紧不放松：候选 90 < 原止损 98 → 保留 98
        ("LONG", 100.0, 98.0, 110.0, TRAIL_WIDE, 98.0),
        # 空头同理：90 + 10 × 2 = 110 > 原止损 102 → 保留 102（候选必须不低于极值，仍算触发）
        ("SHORT", 100.0, 102.0, 90.0, TRAIL_WIDE, 102.0),
    ],
    ids=[
        "off-by-default",
        "no-stop",
        "zero-risk",
        "risk-one-long",
        "risk-one-short",
        "below-trigger-long",
        "exact-trigger-long",
        "triggered-long",
        "below-trigger-short",
        "exact-trigger-short",
        "triggered-short",
        "never-loosen-long",
        "never-loosen-short",
    ],
)
def test_next_trailing_stop_matrix(  # noqa: PLR0913, PLR0917  # reason: 参数化用例逐维展示「方向/入场/止损/极值/阈值/期望」
    direction: Direction,
    entry: float,
    stop: float | None,
    best: float,
    thresholds: Thresholds,
    expected: float | None,
) -> None:
    """移动止损矩阵：关闭/无止损/R≤0/未触发 → None；触发 → `最有利价 ∓ 距离`；永不放松。"""
    result = next_trailing_stop(
        direction=direction,
        entry=entry,
        stop_loss=stop,
        best_price=best,
        thresholds=thresholds,
    )

    if expected is None:
        assert result is None
    else:
        assert result == pytest.approx(expected)


# —— 卡 7-10：分批止盈价（`partial_take_profit_level`）——
PARTIAL_ON = replace(
    DEFAULT_THRESHOLDS, partial_take_profit_r=1.0, partial_fraction=0.5
)
PARTIAL_2R = replace(
    DEFAULT_THRESHOLDS, partial_take_profit_r=2.0, partial_fraction=0.5
)


@pytest.mark.parametrize(
    ("direction", "entry", "stop", "thresholds", "expected"),
    [
        # 关闭（默认）：partial_take_profit_r = 0 → 不分批
        ("LONG", 100.0, 98.0, DEFAULT_THRESHOLDS, None),
        # 没有初始止损 → 算不出 R
        ("LONG", 100.0, None, PARTIAL_ON, None),
        # R = 0（止损恰在入场价）→ 算不出 R
        ("LONG", 100.0, 100.0, PARTIAL_ON, None),
        # 边界：R 恰为 1.0 必须照常给分批价（`risk <= 0.0` 被改成 `<= 1.0` 会把 R=1 全判成算不出）
        ("LONG", 100.0, 99.0, PARTIAL_ON, 101.0),
        ("SHORT", 100.0, 101.0, PARTIAL_ON, 99.0),
        # 分批比例必须是 (0,1) 开区间：0 和 1 都等于「不分批」（边界不能漏）
        (
            "LONG",
            100.0,
            98.0,
            replace(PARTIAL_ON, partial_fraction=0.0),
            None,
        ),
        (
            "LONG",
            100.0,
            98.0,
            replace(PARTIAL_ON, partial_fraction=1.0),
            None,
        ),
        # 多头：entry + 1R（R = 2）→ 102；2R → 104（用 2.0 而不是 1.0，防止 `*`→`/` 型等价）
        ("LONG", 100.0, 98.0, PARTIAL_ON, 102.0),
        ("LONG", 100.0, 98.0, PARTIAL_2R, 104.0),
        # 空头：entry − X×R
        ("SHORT", 100.0, 102.0, PARTIAL_ON, 98.0),
        ("SHORT", 100.0, 102.0, PARTIAL_2R, 96.0),
        # 0.5R（R = 2 → +1）
        (
            "LONG",
            100.0,
            98.0,
            replace(PARTIAL_ON, partial_take_profit_r=0.5),
            101.0,
        ),
    ],
    ids=[
        "off-by-default",
        "no-stop",
        "zero-risk",
        "risk-one-long",
        "risk-one-short",
        "fraction-zero",
        "fraction-one",
        "long-1r",
        "long-2r",
        "short-1r",
        "short-2r",
        "long-half-r",
    ],
)
def test_partial_take_profit_level_matrix(
    direction: Direction,
    entry: float,
    stop: float | None,
    thresholds: Thresholds,
    expected: float | None,
) -> None:
    """分批价矩阵：关闭/无止损/R≤0/比例越界 → None；否则 `entry ± X×R`（多空反向）。"""
    level = partial_take_profit_level(
        direction=direction,
        entry=entry,
        stop_loss=stop,
        thresholds=thresholds,
    )

    if expected is None:
        assert level is None
    else:
        assert level == pytest.approx(expected)
