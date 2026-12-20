"""卡 9-24：`services/roll_yield.py` —— 期限结构（展期收益率）纯函数。"""

from __future__ import annotations

import math

import pytest

from structure_sentinel.services import roll_yield as ry
from structure_sentinel.services.sources.sina_contracts import ContractQuote

NEAR_PRICE = 3026.0
FAR_PRICE = 2943.0
TWO_MONTHS = 2
ONE_MONTH = 1


def _quote(
    symbol: str, *, trade: float = 100.0, position: float = 1000.0
) -> ContractQuote:
    return ContractQuote(
        symbol=symbol,
        name=symbol,
        exchange="shfe",
        trade=trade,
        high=trade,
        low=trade,
        position=position,
        volume=1.0,
        trade_date="2026-12-21",
    )


def _rb_quotes() -> tuple[ContractQuote, ...]:
    """2026-12-20 真实形状的简化版：RB0 连续 + 6 个月份合约（持仓量递减）。"""
    return (
        _quote("RB0", trade=2943.0, position=1886832.0),
        _quote("RB2705", trade=FAR_PRICE, position=1886832.0),
        _quote("RB2703", trade=NEAR_PRICE, position=485092.0),
        _quote("RB2701", trade=3026.0, position=247220.0),
        _quote("RB2707", trade=2943.0, position=96127.0),
    )


# ---------------------------------------------------------------- is_continuous


@pytest.mark.parametrize(
    ("symbol", "expected"),
    [("RB0", True), ("RB", True), (" rb0 ", True), ("RB2705", False), ("M2701", False)],
)
def test_is_continuous(symbol: str, expected: bool) -> None:
    assert ry.is_continuous(symbol) is expected


# ------------------------------------------------------------------- pick_pair


def test_pick_pair_uses_top_two_positions_and_orders_by_month() -> None:
    pair = ry.pick_pair(_rb_quotes())

    assert pair == ry.MonthPair(near="RB2703", far="RB2705", months=TWO_MONTHS)


def test_pick_pair_ignores_continuous_and_invalid_months() -> None:
    quotes = (
        _quote("RB0", position=9_999_999.0),
        _quote("RB2713", position=9_999_999.0),
        _quote("RB2705", position=500.0),
        _quote("RB2703", position=400.0),
    )

    pair = ry.pick_pair(quotes)

    assert pair == ry.MonthPair(near="RB2703", far="RB2705", months=TWO_MONTHS)


@pytest.mark.parametrize(
    "quotes",
    [(), (_quote("RB0"),), (_quote("RB2705"),), (_quote("RB0"), _quote("RB2705"))],
)
def test_pick_pair_needs_two_month_contracts(quotes: tuple[ContractQuote, ...]) -> None:
    assert ry.pick_pair(quotes) is None


def test_pick_pair_tie_breaks_on_symbol() -> None:
    quotes = (
        _quote("RB2705", position=100.0),
        _quote("RB2701", position=100.0),
        _quote("RB2703", position=100.0),
    )

    pair = ry.pick_pair(quotes)

    assert pair == ry.MonthPair(near="RB2701", far="RB2703", months=TWO_MONTHS)


def test_pick_pair_same_month_returns_none() -> None:
    quotes = (_quote("RB2705", position=2.0), _quote("M2705", position=1.0))

    assert ry.pick_pair(quotes) is None


def test_pick_pair_cross_year_counts_months_across_years() -> None:
    """跨年：`(年差)×12 + (月差)` —— 11 月到次年 1 月是 2 个月。"""
    quotes = (
        _quote("RB2711", trade=3000.0, position=2.0),
        _quote("RB2801", trade=2900.0, position=1.0),
    )

    pair = ry.pick_pair(quotes)

    assert pair == ry.MonthPair(near="RB2711", far="RB2801", months=TWO_MONTHS)


def test_pick_pair_adjacent_months_keeps_twelve_as_valid() -> None:
    """相邻月份 11→12 合法（12 月不是越界月份）。"""
    quotes = (
        _quote("RB2711", trade=3000.0, position=2.0),
        _quote("RB2712", trade=2900.0, position=1.0),
    )

    pair = ry.pick_pair(quotes)

    assert pair == ry.MonthPair(near="RB2711", far="RB2712", months=ONE_MONTH)


# ------------------------------------------------------- annualized_roll_yield


def test_annualized_roll_yield_positive_when_near_is_richer() -> None:
    value = ry.annualized_roll_yield(NEAR_PRICE, FAR_PRICE, TWO_MONTHS)

    assert value == pytest.approx(math.log(NEAR_PRICE / FAR_PRICE) / TWO_MONTHS * 12)


def test_annualized_roll_yield_negative_when_far_is_richer() -> None:
    value = ry.annualized_roll_yield(FAR_PRICE, NEAR_PRICE, TWO_MONTHS)

    assert value is not None
    assert value < 0.0


@pytest.mark.parametrize(("near_price", "far_price"), [(0.5, 0.25), (1.0, 0.5)])
def test_annualized_roll_yield_accepts_sub_unit_prices(
    near_price: float, far_price: float
) -> None:
    """(0, 1] 区间的价格合法（门槛是 `<= 0.0` 不是 `<= 1.0`）。"""
    value = ry.annualized_roll_yield(near_price, far_price, TWO_MONTHS)

    assert value == pytest.approx(math.log(near_price / far_price) / TWO_MONTHS * 12)


def test_annualized_roll_yield_accepts_single_month() -> None:
    """相邻月份（months=1）合法（`months <= 0` 不是 `<= 1`）。"""
    value = ry.annualized_roll_yield(100.0, 90.0, ONE_MONTH)

    assert value == pytest.approx(math.log(100.0 / 90.0) * 12)


@pytest.mark.parametrize(
    ("near_price", "far_price", "months"),
    [(0.0, 1.0, 2), (1.0, 0.0, 2), (-1.0, 1.0, 2), (1.0, 1.0, 0), (1.0, 1.0, -1)],
)
def test_annualized_roll_yield_rejects_non_positive_inputs(
    near_price: float, far_price: float, months: int
) -> None:
    assert ry.annualized_roll_yield(near_price, far_price, months) is None


# -------------------------------------------------------------------- term_type


@pytest.mark.parametrize(
    ("value", "expected"),
    [(0.118, "BACKWARDATION"), (-0.05, "CONTANGO"), (0.0, "FLAT")],
)
def test_term_type(value: float, expected: str) -> None:
    assert ry.term_type(value) == expected


# ------------------------------------------------------------------ term_signal


def test_term_signal_backwardation() -> None:
    signal = ry.term_signal(_rb_quotes())

    assert signal == ry.TermSignal(
        roll_yield=math.log(NEAR_PRICE / FAR_PRICE) / TWO_MONTHS * 12,
        term_structure="BACKWARDATION",
        near="RB2703",
        far="RB2705",
        months=TWO_MONTHS,
    )


def test_term_signal_flat_when_prices_equal() -> None:
    quotes = (
        _quote("RB2705", trade=100.0, position=2.0),
        _quote("RB2703", trade=100.0, position=1.0),
    )

    signal = ry.term_signal(quotes)

    assert signal is not None
    assert signal.roll_yield == 0.0
    assert signal.term_structure == "FLAT"


def test_term_signal_none_when_price_is_zero() -> None:
    quotes = (
        _quote("RB2705", trade=2943.0, position=2.0),
        _quote("RB2703", trade=0.0, position=1.0),
    )

    assert ry.term_signal(quotes) is None


def test_term_signal_none_without_pair() -> None:
    assert ry.term_signal((_quote("RB0"),)) is None
