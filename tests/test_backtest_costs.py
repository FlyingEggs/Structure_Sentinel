"""成本模型：价差/滑点按方向偏移、手续费双边、资金费按天。"""

from __future__ import annotations

import pytest

from structure_sentinel.backtest.costs import (
    commission_fraction,
    fill_price,
    financing_fraction,
    one_side_fraction,
    total_cost_fraction,
)
from structure_sentinel.models.contracts import CostModel

BPS = 10_000.0
PRICE = 100.0


def test_one_side_is_half_of_round_trip() -> None:
    """单边成本 = 全程（价差+滑点）的一半。"""
    model = CostModel(spread_bps=10.0, slippage_bps=6.0)

    assert model.round_trip_bps == pytest.approx(16.0)
    assert one_side_fraction(model) == pytest.approx(8.0 / BPS)


@pytest.mark.parametrize(
    ("direction", "opening", "factor"),
    [
        ("LONG", True, 1.0 + 10.0 / BPS),
        ("LONG", False, 1.0 - 10.0 / BPS),
        ("SHORT", True, 1.0 - 10.0 / BPS),
        ("SHORT", False, 1.0 + 10.0 / BPS),
    ],
)
def test_fill_price_always_pays_the_spread(
    direction: str, opening: bool, factor: float
) -> None:
    """买入永远上浮、卖出永远下浮（开平两侧都不许"赚价差"）。"""
    model = CostModel(spread_bps=20.0)

    price = fill_price(PRICE, direction, model, opening=opening)  # type: ignore[arg-type]  # reason: 参数化用例只喂 LONG/SHORT

    assert price == pytest.approx(PRICE * factor)


def test_zero_cost_keeps_price() -> None:
    """零成本时价格不变（这是"声明了零成本"，不等于"成本已核验"）。"""
    assert fill_price(PRICE, "LONG", CostModel(), opening=True) == pytest.approx(PRICE)


def test_unknown_direction_is_rejected() -> None:
    """方向必须是 LONG/SHORT。"""
    with pytest.raises(ValueError, match="未知方向"):
        # 故意传非法方向：fill_price 的 direction 是 str，由内部校验拒绝
        fill_price(PRICE, "NONE", CostModel(), opening=True)


def test_commission_is_charged_twice() -> None:
    """手续费开平各一次。"""
    assert commission_fraction(CostModel(commission_bps=4.0)) == pytest.approx(
        8.0 / BPS
    )


def test_financing_scales_with_days_and_never_negative() -> None:
    """资金费按天计；负天数按 0 计（不存在"持仓倒赚资金费"）。"""
    model = CostModel(financing_bps_per_day=3.0)

    assert financing_fraction(model, 10.0) == pytest.approx(30.0 / BPS)
    assert financing_fraction(model, -5.0) == 0.0


def test_total_cost_excludes_spread_already_in_price() -> None:
    """总成本只额外包含手续费+资金费（价差滑点已体现在成交价里，不能重复扣）。"""
    model = CostModel(
        spread_bps=100.0,
        slippage_bps=100.0,
        commission_bps=5.0,
        financing_bps_per_day=1.0,
    )

    assert total_cost_fraction(model, 2.0) == pytest.approx(12.0 / BPS)
