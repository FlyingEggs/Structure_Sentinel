"""第 0.5 层：市场状态（ADX / ATR% / HH-HL 结构）——全自动，纯函数、零 I/O。

为什么自己做而不用 TA-Lib：本项目只允许 ``httpx`` 一个运行时依赖；
ADX/ATR 都是「TR + Wilder 平滑」的 20 行级实现，自己写才能把口径写进测试。

口径（Wilder 原始定义，与 TradingView 默认一致）：
- ``TR = max(high-low, |high-prev_close|, |low-prev_close|)``
- ``+DM/-DM`` 取较大方向且必须为正，否则记 0
- 平滑初值 = 前 ``period`` 项之和，之后 ``smoothed = smoothed - smoothed/period + current``
- ``DX = 100 * |DI+ - DI-| / (DI+ + DI-)``；``ADX = 前 period 个 DX 的均值``

样本不足一律抛 ``SnapshotValidationError``（禁止返回 0 冒充"无趋势"）。
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from structure_sentinel.models.contracts import MarketState, PriceBar, TrendState
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.thresholds import DEFAULT_THRESHOLDS, Thresholds

Regime = Literal["TREND", "RANGE"]

ADX_PERIOD = 14
STRUCTURE_MIN_BARS = 4
PERCENT = 100.0
TREND: Regime = "TREND"
RANGE: Regime = "RANGE"


def compute_adx(bars: Sequence[PriceBar], period: int = ADX_PERIOD) -> float:
    """Wilder ADX：需要 ``2*period`` 根以上（前 period 个 DX 必须有值）。"""
    _require_high_low(bars)
    if len(bars) < 2 * period:
        raise SnapshotValidationError(
            "bars", f"样本不足以计算 ADX：需要 ≥{2 * period} 根，实际 {len(bars)} 根"
        )
    true_ranges, plus_dm, minus_dm = _components(bars)
    tr_sum = sum(true_ranges[:period])
    plus_sum = sum(plus_dm[:period])
    minus_sum = sum(minus_dm[:period])
    dx_values = [_dx(tr_sum, plus_sum, minus_sum)]
    for index in range(period, len(true_ranges)):
        tr_sum = _wilder(tr_sum, true_ranges[index], period)
        plus_sum = _wilder(plus_sum, plus_dm[index], period)
        minus_sum = _wilder(minus_sum, minus_dm[index], period)
        dx_values.append(_dx(tr_sum, plus_sum, minus_sum))
    return sum(dx_values[:period]) / period


def compute_atr_pct(bars: Sequence[PriceBar], period: int = ADX_PERIOD) -> float:
    """ATR 占最新收盘价的百分比：需要 ``period + 1`` 根以上。"""
    _require_high_low(bars)
    if len(bars) < period + 1:
        raise SnapshotValidationError(
            "bars", f"样本不足以计算 ATR：需要 ≥{period + 1} 根，实际 {len(bars)} 根"
        )
    true_ranges, _, _ = _components(bars)
    return _atr_pct(true_ranges, bars[-1].close, period)


def classify_structure(bars: Sequence[PriceBar]) -> TrendState:
    """HH/HL → UP；LH/LL → DOWN；其余 → RANGE（不做形态识别）。"""
    _require_high_low(bars)
    if len(bars) < STRUCTURE_MIN_BARS:
        raise SnapshotValidationError(
            "bars",
            f"样本不足以判断结构：需要 ≥{STRUCTURE_MIN_BARS} 根，实际 {len(bars)} 根",
        )
    middle = len(bars) // 2
    former, latter = bars[:middle], bars[middle:]
    higher_high = _max_high(latter) > _max_high(former)
    higher_low = _min_low(latter) > _min_low(former)
    if higher_high and higher_low:
        return "UP"
    lower_high = _max_high(latter) < _max_high(former)
    lower_low = _min_low(latter) < _min_low(former)
    if lower_high and lower_low:
        return "DOWN"
    return "RANGE"


def classify_regime(adx: float, thresholds: Thresholds = DEFAULT_THRESHOLDS) -> Regime:
    """ADX 达到阈值算趋势市，否则算震荡市（闭区间下界）。"""
    return TREND if adx >= thresholds.adx_trend_threshold else RANGE


def evaluate_market_state(
    bars: Sequence[PriceBar], thresholds: Thresholds = DEFAULT_THRESHOLDS
) -> MarketState:
    """把 OHLC 序列汇总成 ``MarketState``（ADX / ATR% / 结构 / 波动分位）。"""
    adx = compute_adx(bars)
    atr_pct = compute_atr_pct(bars)
    return MarketState(
        adx_14=adx,
        trend_direction=classify_structure(bars),
        volatility_percentile=_volatility_percentile(bars, atr_pct),
        atr_pct=atr_pct,
    )


def _require_high_low(bars: Sequence[PriceBar]) -> None:
    if not bars:
        raise SnapshotValidationError("bars", "K 线为空，无法计算市场状态")
    if any(bar.high is None or bar.low is None for bar in bars):
        raise SnapshotValidationError("bars", "缺 high/low，无法计算市场状态")


def _components(
    bars: Sequence[PriceBar],
) -> tuple[list[float], list[float], list[float]]:
    """逐根算 TR / +DM / -DM（长度 = 根数 - 1）。"""
    true_ranges: list[float] = []
    plus_dm: list[float] = []
    minus_dm: list[float] = []
    for index in range(1, len(bars)):
        current = bars[index]
        previous = bars[index - 1]
        high = _high(current)
        low = _low(current)
        previous_high = _high(previous)
        previous_low = _low(previous)
        previous_close = previous.close
        true_ranges.append(
            max(high - low, abs(high - previous_close), abs(low - previous_close))
        )
        up_move = high - previous_high
        down_move = previous_low - low
        plus_dm.append(up_move if up_move > down_move and up_move > 0.0 else 0.0)
        minus_dm.append(down_move if down_move > up_move and down_move > 0.0 else 0.0)
    return true_ranges, plus_dm, minus_dm


def _wilder(smoothed: float, current: float, period: int) -> float:
    return smoothed - smoothed / period + current


def _dx(tr_sum: float, plus_sum: float, minus_sum: float) -> float:
    if tr_sum <= 0.0:
        return 0.0
    di_plus = PERCENT * plus_sum / tr_sum
    di_minus = PERCENT * minus_sum / tr_sum
    total = di_plus + di_minus
    if total <= 0.0:
        return 0.0
    return PERCENT * abs(di_plus - di_minus) / total


def _atr_pct(true_ranges: Sequence[float], close: float, period: int) -> float:
    if close <= 0.0:
        raise SnapshotValidationError("bars", "收盘价必须为正，否则 ATR% 无意义")
    return PERCENT * (sum(true_ranges[-period:]) / period) / close


def _volatility_percentile(bars: Sequence[PriceBar], current: float) -> float:
    """当前 ATR% 在历史 ATR% 分布中的分位（0-100）。"""
    period = min(ADX_PERIOD, len(bars) - 1)
    true_ranges, _, _ = _components(bars)
    history = [
        _atr_pct(true_ranges[: index + 1], bars[index + 1].close, period)
        for index in range(period - 1, len(true_ranges))
    ]
    below = sum(1 for value in history if value <= current)
    return PERCENT * below / len(history)


def _max_high(bars: Sequence[PriceBar]) -> float:
    return max(_high(bar) for bar in bars)


def _min_low(bars: Sequence[PriceBar]) -> float:
    return min(_low(bar) for bar in bars)


def _high(bar: PriceBar) -> float:
    high = bar.high
    if high is None:  # pragma: no cover - _require_high_low 已拦截
        raise SnapshotValidationError("bars", "缺 high，无法计算市场状态")
    return high


def _low(bar: PriceBar) -> float:
    low = bar.low
    if low is None:  # pragma: no cover - _require_high_low 已拦截
        raise SnapshotValidationError("bars", "缺 low，无法计算市场状态")
    return low
