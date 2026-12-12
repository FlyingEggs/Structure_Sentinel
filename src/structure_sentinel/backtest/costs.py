"""成本模型：把「价差 / 滑点 / 手续费 / 资金费」显式加到成交价格与收益上。

口径（写进 ``data/history/README.md``，卡 4-12 会核对声明与实际）：
- 价差与滑点按 **bps** 计，开平各一半：``单边 = (spread_bps + slippage_bps) / 2 / 10000``；
- 买入永远吃亏（价格上浮），卖出永远吃亏（价格下浮）——方向由 ``direction`` 决定；
- 手续费按 **名义额** 计，开平各收一次；
- 资金费按 **持仓天数** 计（``financing_bps_per_day``）。
"""

from __future__ import annotations

from structure_sentinel.models.contracts import CostModel, Direction

BPS = 10_000.0
LONG: Direction = "LONG"
SHORT: Direction = "SHORT"


def one_side_fraction(model: CostModel) -> float:
    """单边价差+滑点（小数口径）。"""
    return model.round_trip_bps / 2.0 / BPS


def fill_price(
    price: float, direction: Direction, model: CostModel, *, opening: bool
) -> float:
    """按方向给出**含价差与滑点**的成交价（永远朝不利方向偏）。"""
    if direction not in (LONG, SHORT):
        raise ValueError(f"未知方向：{direction}")
    adverse = one_side_fraction(model)
    favorable_for_buy = direction == LONG
    pays_up = favorable_for_buy if opening else not favorable_for_buy
    return price * (1.0 + adverse) if pays_up else price * (1.0 - adverse)


def commission_fraction(model: CostModel) -> float:
    """开平两次手续费占名义额的比例。"""
    return 2.0 * model.commission_bps / BPS


def financing_fraction(model: CostModel, holding_days: float) -> float:
    """资金费占名义额的比例（持仓天数为负时按 0 计，不允许"倒赚资金费"）。"""
    return model.financing_bps_per_day * max(holding_days, 0.0) / BPS


def total_cost_fraction(model: CostModel, holding_days: float) -> float:
    """除价格内已计入的价差/滑点之外，额外从收益里扣掉的比例。"""
    return commission_fraction(model) + financing_fraction(model, holding_days)
