"""回测指标：胜率 / 盈亏比 / 期望 / 最大回撤。

三条口径（与 ``data/history/README.md`` 一致）：
- **无交易 → 全部指标为 ``None``**，绝不用 0 冒充"完美策略"；
- 盈亏比在"没有亏损单"时返回 ``None``（不是 inf），因为此时它没有可比的分母；
- 最大回撤基于**含成本的净值曲线**（每笔按 ``size_pct`` 参与），返回 0-1 的小数。
"""

from __future__ import annotations

from collections.abc import Sequence

from structure_sentinel.models.contracts import Metrics, TradeOutcome

INITIAL_EQUITY = 100.0


def summarize(
    outcomes: Sequence[TradeOutcome], *, initial_equity: float = INITIAL_EQUITY
) -> Metrics:
    """把成交明细汇总成指标；未平仓（``exit_price is None``）不计入。"""
    closed = tuple(item for item in outcomes if item.exit_price is not None)
    if not closed:
        return Metrics(
            trades=0,
            win_rate=None,
            profit_factor=None,
            expectancy=None,
            max_drawdown=None,
            final_equity=initial_equity,
        )
    pnls = _pnls(closed, initial_equity)
    equity, drawdown = _equity_curve(pnls, initial_equity)
    wins = [amount for amount in pnls if amount > 0.0]
    losses = [amount for amount in pnls if amount < 0.0]
    return Metrics(
        trades=len(closed),
        win_rate=len(wins) / len(closed),
        profit_factor=sum(wins) / abs(sum(losses)) if losses else None,
        expectancy=sum(pnls) / len(pnls),
        max_drawdown=drawdown,
        final_equity=equity,
    )


def _pnls(closed: Sequence[TradeOutcome], initial_equity: float) -> list[float]:
    """逐笔盈亏（账户货币）：名义额 = 当前净值 × size_pct，收益按净收益计。"""
    equity = initial_equity
    amounts: list[float] = []
    for trade in closed:
        amount = equity * trade.size_pct * trade.net_return
        amounts.append(amount)
        equity += amount
    return amounts


def _equity_curve(pnls: Sequence[float], initial_equity: float) -> tuple[float, float]:
    """返回 (期末净值, 最大回撤)；回撤 = max((峰值 − 当前) / 峰值)。"""
    equity = initial_equity
    peak = initial_equity
    worst = 0.0
    for amount in pnls:
        equity += amount
        peak = max(peak, equity)
        if peak > 0.0:
            worst = max(worst, (peak - equity) / peak)
    return equity, worst
