"""经典波段（swing）setup 判定（卡 9-15）：纯函数、只看日线 bars、不下单。

方法论来源（写进卡 9-15 §0，均是可复算的数值条件）：

1. **趋势回调**（`TREND_PULLBACK`）：SMA20 > SMA50 且价在 SMA50 上方、回踩 SMA20 附近、
   RSI14 落在 30–55 → 顺势做多；做空镜像（SMA20 < SMA50、反抽 SMA20、RSI14 45–70）。
2. **唐奇安通道突破**（`DONCHIAN_BREAKOUT`，海龟 20 日）：收盘突破**不含当根**的前 20 根最高/最低。
3. **RSI(2) 均值回归**（`RSI2_REVERSION`，Connors）：RSI2 < 10 且价 > SMA200 → 做多；
   RSI2 > 90 且价 < SMA200 → 做空；缺 SMA200（样本不足）不判。
4. **波动压缩突破**（`SQUEEZE_BREAKOUT`）：BBW 压缩分位 ≤ ``thresholds.fragility_compression_below``
   且同时满足突破（复用 2 的通道）。

纪律：
- 指标样本不足一律 ``None``（不拿 0/50 冒充分位，同 ``fragility_metrics``）；
- 收盘价非正 → ``SnapshotValidationError("swing_setups.bars", …)``（指标无意义，不许静默当 0）；
- 本模块只输出「命中/未命中 + 原因」，**不产生仓位、不产生订单、不做风控**（那是引擎/闸门的事）。
"""

from __future__ import annotations

import itertools
import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from structure_sentinel.models.contracts import Direction, PriceBar
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.fragility_metrics import compression_percentile
from structure_sentinel.services.thresholds import DEFAULT_THRESHOLDS, Thresholds

SetupName = Literal[
    "TREND_PULLBACK",
    "DONCHIAN_BREAKOUT",
    "RSI2_REVERSION",
    "SQUEEZE_BREAKOUT",
]
WHERE = "swing_setups"
SMA_SHORT = 20
SMA_MID = 50
SMA_LONG = 200
RSI_STANDARD = 14
RSI_FAST = 2
ATR_PERIOD = 14
VOLUME_WINDOW = 20
DONCHIAN_WINDOW = 20
PULLBACK_TOLERANCE = 1.02
RSI14_PULLBACK_LOW = 30.0
RSI14_PULLBACK_HIGH = 55.0
RSI14_SHORT_PULLBACK_LOW = 45.0
RSI14_SHORT_PULLBACK_HIGH = 70.0
RSI2_OVERSOLD = 10.0
RSI2_OVERBOUGHT = 90.0
RSI_EVEN = 50.0
PERCENT = 100.0


@dataclass(frozen=True, slots=True)
class SwingMetrics:
    """日报用的波段指标（全部可空：样本不足 → ``None``，不填 0）。"""

    close: float
    sma20: float | None = None
    sma50: float | None = None
    sma200: float | None = None
    atr_pct: float | None = None
    rsi14: float | None = None
    rsi2: float | None = None
    volume_ratio: float | None = None
    donchian_high: float | None = None
    donchian_low: float | None = None
    compression_percentile: float | None = None


@dataclass(frozen=True, slots=True)
class SetupHit:
    """一条命中的 setup：名字 + 方向 + 可审计的原因文案。"""

    name: SetupName
    direction: Direction
    reason: str


def sma(bars: Sequence[PriceBar], period: int) -> float | None:
    """最近 ``period`` 根收盘均值；样本不足 / 非法周期 → ``None``。"""
    if period < 1 or len(bars) < period:
        return None
    return statistics.fmean(bar.close for bar in bars[-period:])


def rsi(bars: Sequence[PriceBar], period: int = RSI_STANDARD) -> float | None:
    """简单平均口径 RSI（Cutler）：涨跌幅各取均值；无跌 = 100、无涨无跌 = 50。"""
    closes = [bar.close for bar in bars]
    if period < 1 or len(closes) < period + 1:
        return None
    changes = [
        cur - prev for prev, cur in zip(closes[-period - 1 : -1], closes[-period:])
    ]
    gains = [change for change in changes if change > 0.0]
    losses = [-change for change in changes if change < 0.0]
    average_gain = sum(gains) / period
    average_loss = sum(losses) / period
    if average_loss == 0.0:
        return RSI_EVEN if average_gain == 0.0 else PERCENT
    return PERCENT - PERCENT / (1.0 + average_gain / average_loss)


def atr_pct(bars: Sequence[PriceBar], period: int = ATR_PERIOD) -> float | None:
    """ATR 占收盘价百分比；缺 high/low 任一根 / 样本不足 → ``None``（不猜）。"""
    if period < 1 or len(bars) < period + 1:
        return None
    window = bars[-(period + 1) :]
    ranges: list[float] = []
    for prev, cur in itertools.pairwise(window):
        if cur.high is None or cur.low is None:
            return None
        ranges.append(
            max(
                cur.high - cur.low,
                abs(cur.high - prev.close),
                abs(cur.low - prev.close),
            )
        )
    close = bars[-1].close
    if close <= 0.0:
        raise SnapshotValidationError(f"{WHERE}.bars", "收盘价必须为正")
    return statistics.fmean(ranges) / close * PERCENT


def volume_ratio(bars: Sequence[PriceBar], window: int = VOLUME_WINDOW) -> float | None:
    """量比 = 当根量 ÷ 近 ``window`` 根均量；均量为 0 / 样本不足 → ``None``。"""
    if window < 1 or len(bars) < window:
        return None
    average = statistics.fmean(bar.volume for bar in bars[-window:])
    if average <= 0.0:
        return None
    return bars[-1].volume / average


def donchian(
    bars: Sequence[PriceBar], window: int = DONCHIAN_WINDOW
) -> tuple[float | None, float | None]:
    """前 ``window`` 根（**不含当根**）的最高 / 最低；样本不足 → ``(None, None)``。"""
    if window < 1 or len(bars) < window + 1:
        return None, None
    prior = bars[-window - 1 : -1]
    highs = [bar.high if bar.high is not None else bar.close for bar in prior]
    lows = [bar.low if bar.low is not None else bar.close for bar in prior]
    return max(highs), min(lows)


def swing_metrics(bars: Sequence[PriceBar]) -> SwingMetrics:
    """把 bars 折成一份日报指标（缺样本的字段为 ``None``）。"""
    _require_positive(bars)
    if not bars:
        raise SnapshotValidationError(f"{WHERE}.bars", "bars 不能为空")
    high, low = donchian(bars)
    return SwingMetrics(
        close=bars[-1].close,
        sma20=sma(bars, SMA_SHORT),
        sma50=sma(bars, SMA_MID),
        sma200=sma(bars, SMA_LONG),
        atr_pct=atr_pct(bars),
        rsi14=rsi(bars, RSI_STANDARD),
        rsi2=rsi(bars, RSI_FAST),
        volume_ratio=volume_ratio(bars),
        donchian_high=high,
        donchian_low=low,
        compression_percentile=compression_percentile(bars),
    )


def evaluate_swing_setups(
    bars: Sequence[PriceBar], *, thresholds: Thresholds = DEFAULT_THRESHOLDS
) -> tuple[SetupHit, ...]:
    """评估四个经典波段 setup，返回全部命中项（未命中 = 空元组；不下单）。"""
    _require_positive(bars)
    metrics = swing_metrics(bars)
    hits: list[SetupHit] = []
    for check in (_trend_pullback, _donchian_breakout, _rsi2_reversion):
        hit = check(metrics)
        if hit is not None:
            hits.append(hit)
    squeeze = _squeeze_breakout(metrics, thresholds)
    if squeeze is not None:
        hits.append(squeeze)
    return tuple(hits)


def _require_positive(bars: Sequence[PriceBar]) -> None:
    if any(bar.close <= 0.0 for bar in bars):
        raise SnapshotValidationError(f"{WHERE}.bars", "收盘价必须为正")


def _trend_pullback(metrics: SwingMetrics) -> SetupHit | None:
    if metrics.sma20 is None or metrics.sma50 is None or metrics.rsi14 is None:
        return None
    sma20, sma50, rsi14 = metrics.sma20, metrics.sma50, metrics.rsi14
    if (
        sma20 > sma50
        and metrics.close > sma50
        and metrics.close <= sma20 * PULLBACK_TOLERANCE
        and RSI14_PULLBACK_LOW <= rsi14 <= RSI14_PULLBACK_HIGH
    ):
        return SetupHit(
            "TREND_PULLBACK", "LONG", f"上升趋势回踩 SMA20（RSI14={rsi14:.1f}）"
        )
    if (
        sma20 < sma50
        and metrics.close < sma50
        and metrics.close >= sma20 / PULLBACK_TOLERANCE
        and RSI14_SHORT_PULLBACK_LOW <= rsi14 <= RSI14_SHORT_PULLBACK_HIGH
    ):
        return SetupHit(
            "TREND_PULLBACK", "SHORT", f"下降趋势反抽 SMA20（RSI14={rsi14:.1f}）"
        )
    return None


def _donchian_breakout(metrics: SwingMetrics) -> SetupHit | None:
    if metrics.donchian_high is not None and metrics.close > metrics.donchian_high:
        return SetupHit(
            "DONCHIAN_BREAKOUT",
            "LONG",
            f"收盘突破前 20 日高点 {metrics.donchian_high:.2f}",
        )
    if metrics.donchian_low is not None and metrics.close < metrics.donchian_low:
        return SetupHit(
            "DONCHIAN_BREAKOUT",
            "SHORT",
            f"收盘跌破前 20 日低点 {metrics.donchian_low:.2f}",
        )
    return None


def _rsi2_reversion(metrics: SwingMetrics) -> SetupHit | None:
    if metrics.rsi2 is None or metrics.sma200 is None:
        return None
    if metrics.rsi2 < RSI2_OVERSOLD and metrics.close > metrics.sma200:
        return SetupHit(
            "RSI2_REVERSION", "LONG", f"RSI2={metrics.rsi2:.1f} 超卖且价在 SMA200 上方"
        )
    if metrics.rsi2 > RSI2_OVERBOUGHT and metrics.close < metrics.sma200:
        return SetupHit(
            "RSI2_REVERSION", "SHORT", f"RSI2={metrics.rsi2:.1f} 超买且价在 SMA200 下方"
        )
    return None


def _squeeze_breakout(metrics: SwingMetrics, thresholds: Thresholds) -> SetupHit | None:
    if (
        metrics.compression_percentile is None
        or metrics.donchian_high is None
        or metrics.donchian_low is None
    ):
        return None
    if metrics.compression_percentile > thresholds.fragility_compression_below:
        return None
    if metrics.close > metrics.donchian_high:
        return SetupHit(
            "SQUEEZE_BREAKOUT",
            "LONG",
            f"BBW 分位 {metrics.compression_percentile:.1f} 且上破 {metrics.donchian_high:.2f}",
        )
    if metrics.close < metrics.donchian_low:
        return SetupHit(
            "SQUEEZE_BREAKOUT",
            "SHORT",
            f"BBW 分位 {metrics.compression_percentile:.1f} 且跌破 {metrics.donchian_low:.2f}",
        )
    return None


__all__ = [
    "SetupHit",
    "SetupName",
    "SwingMetrics",
    "atr_pct",
    "donchian",
    "evaluate_swing_setups",
    "rsi",
    "sma",
    "swing_metrics",
    "volume_ratio",
]
