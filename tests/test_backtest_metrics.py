"""回测指标：无交易返回 None、盈亏比边界、回撤按含成本净值。"""

from __future__ import annotations

import pytest

from structure_sentinel.backtest.metrics import summarize
from structure_sentinel.models.contracts import TradeOutcome

INITIAL = 100.0
SIZE = 1.0
MIXED_TRADES = 3


def _outcome(net: float, *, closed: bool = True, size: float = SIZE) -> TradeOutcome:
    return TradeOutcome(
        symbol="BTCUSDT",
        direction="LONG",
        entry_time="2026-01-01T00:00:00+00:00",
        entry_price=100.0,
        exit_time="2026-01-02T00:00:00+00:00" if closed else None,
        exit_price=100.0 * (1.0 + net) if closed else None,
        stop_loss=95.0,
        take_profit=110.0,
        size_pct=size,
        gross_return=net,
        net_return=net,
        exit_reason="TARGET" if closed else "",
        holding_days=1.0,
    )


def test_no_trades_returns_none_not_zero() -> None:
    """没交易时所有指标为 None（0 会看起来像"完美策略"）。"""
    metrics = summarize(())

    assert metrics.trades == 0
    assert metrics.win_rate is None
    assert metrics.profit_factor is None
    assert metrics.expectancy is None
    assert metrics.max_drawdown is None
    assert metrics.final_equity == pytest.approx(INITIAL)


def test_open_trade_is_excluded() -> None:
    """未平仓的成交不计入指标。"""
    metrics = summarize((_outcome(0.1, closed=False),))

    assert metrics.trades == 0
    assert metrics.win_rate is None


WINNER_RETURNS = (0.1, 0.2)


def test_all_winners() -> None:
    """全胜：胜率 1，亏损为 0 → 盈亏比 None（没有分母，不许返回 inf）。"""
    metrics = summarize(tuple(_outcome(value) for value in WINNER_RETURNS))

    assert metrics.trades == len(WINNER_RETURNS)
    assert metrics.win_rate == pytest.approx(1.0)
    assert metrics.profit_factor is None
    assert metrics.expectancy == pytest.approx((10.0 + 22.0) / len(WINNER_RETURNS))
    assert metrics.max_drawdown == pytest.approx(0.0)


def test_all_losers() -> None:
    """全亏：胜率 0，盈亏比 0（有亏损分母、没有盈利）。"""
    metrics = summarize((_outcome(-0.1), _outcome(-0.1)))

    assert metrics.win_rate == pytest.approx(0.0)
    assert metrics.profit_factor == pytest.approx(0.0)
    assert metrics.expectancy is not None
    assert metrics.expectancy < 0.0


def test_mixed_metrics_are_exact() -> None:
    """混合样本：胜率、盈亏比、期望、期末净值都能手算核对。"""
    metrics = summarize((_outcome(0.10), _outcome(-0.05), _outcome(0.20)))

    # 净值：100 → 110 → 104.5 → 125.4；盈利 10 与 20.9，亏损 -5.5
    assert metrics.win_rate == pytest.approx(2 / MIXED_TRADES)
    assert metrics.expectancy == pytest.approx((10.0 - 5.5 + 20.9) / 3)
    assert metrics.profit_factor == pytest.approx((10.0 + 20.9) / 5.5)
    assert metrics.final_equity == pytest.approx(125.4)
    assert metrics.max_drawdown == pytest.approx((110.0 - 104.5) / 110.0)


def test_size_pct_scales_pnl() -> None:
    """仓位比例参与盈亏：半仓的盈亏是一半。"""
    full = summarize((_outcome(0.10),))
    half = summarize((_outcome(0.10, size=0.5),))

    assert full.expectancy == pytest.approx(10.0)
    assert half.expectancy == pytest.approx(5.0)
    assert half.final_equity == pytest.approx(105.0)


def test_zero_return_is_not_a_win() -> None:
    """收益恰为 0 既不算赢也不算亏（`>` 写成 `>=` 会把它算进胜场）。"""
    metrics = summarize((_outcome(0.0),))

    assert metrics.win_rate == pytest.approx(0.0)
    assert metrics.profit_factor is None


def test_small_profit_counts_as_win() -> None:
    """绝对盈亏只要为正就算赢（阈值写成 1.0 会漏掉小额盈利）。"""
    metrics = summarize((_outcome(0.2, size=0.5),), initial_equity=1.0)

    assert metrics.win_rate == pytest.approx(1.0)


def test_zero_initial_equity_does_not_divide_by_zero() -> None:
    """初始净值为 0 时不给回撤（`>= 0` 会在峰值 0 上除零）。"""
    metrics = summarize((_outcome(0.1),), initial_equity=0.0)

    assert metrics.max_drawdown == pytest.approx(0.0)


def test_small_equity_still_measures_drawdown() -> None:
    """净值曲线很小时也要算回撤（`> 1.0` 会把 <1 的峰值当 0）。"""
    metrics = summarize((_outcome(-0.5, size=1.0),), initial_equity=0.5)

    assert metrics.max_drawdown == pytest.approx(0.5)
