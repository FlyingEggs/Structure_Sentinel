"""L3.6 输入的分位计算（纯 stdlib）：BBW 与分位排名（卡 7-4）。

口径（卡 7-4 §4）：

- **BBW** = ``(upper − lower) / mid = 2·k·σ / mean``（``period=20``、``k=2``，σ 用总体标准差）；
- **分位** = ``100 × #{v < latest} / (n − 1)``：**严格小于**——全平序列 → 0（最压缩），
  严格递增 → 100（用 ``<=`` 会把全平序列算成 100，方向正好相反）；
- 样本不足 ``MIN_SAMPLES`` 一律返回 ``None``：禁止用 0 / 50 冒充"正常"；
- 收盘价非正直接报错（BBW 无意义，不许静默当 0）。
"""

from __future__ import annotations

import statistics
from collections.abc import Sequence

from structure_sentinel.models.contracts import PriceBar
from structure_sentinel.models.errors import SnapshotValidationError

BBW_PERIOD = 20
BBW_MULTIPLIER = 2.0
MIN_SAMPLES = 10
PERCENT = 100.0
WHERE = "fragility"


def bollinger_bandwidth(
    bars: Sequence[PriceBar],
    *,
    period: int = BBW_PERIOD,
    multiplier: float = BBW_MULTIPLIER,
) -> tuple[float, ...]:
    """收盘价的 Bollinger BandWidth 序列；窗口不足返回空元组。"""
    closes = [bar.close for bar in bars]
    if any(close <= 0.0 for close in closes):
        raise SnapshotValidationError(
            f"{WHERE}.bars", "收盘价必须为正，否则 BBW 无意义"
        )
    if period < 1 or len(closes) < period:
        return ()
    widths: list[float] = []
    for index in range(period - 1, len(closes)):
        window = closes[index - period + 1 : index + 1]
        average = statistics.fmean(window)
        sigma = statistics.pstdev(window)
        widths.append(multiplier * 2.0 * sigma / average)
    return tuple(widths)


def percentile_rank(history: Sequence[float]) -> float | None:
    """最新值在历史中的分位（0–100，严格小于口径）；样本不足回 ``None``。"""
    if len(history) < MIN_SAMPLES:
        return None
    latest = history[-1]
    earlier = history[:-1]
    below = sum(1 for value in earlier if value < latest)
    return PERCENT * below / len(earlier)


def compression_percentile(
    bars: Sequence[PriceBar],
    *,
    period: int = BBW_PERIOD,
) -> float | None:
    """最近一根的 BBW 分位（0–100）：分位越低 = 越压缩。

    为什么不暴露 ``multiplier``：它只是宽度尺度因子（整体乘常数），
    **不影响分位顺序**，暴露出来就多一个不可观测的等价变异。
    """
    widths = bollinger_bandwidth(bars, period=period)
    return percentile_rank(widths)


def deviation_percentile(
    bars: Sequence[PriceBar],
    *,
    period: int = BBW_PERIOD,
) -> float | None:
    """最近一根的「偏离度」分位（0–100，卡 9-8）：``|close − 均值| / σ`` 的滚动分位。

    与 BBW 同窗口、同 σ（总体标准差）：**分位越高 = 越偏离均线**；
    σ == 0（全平窗口）记 ``0.0``（不是 NaN）；样本不足 → ``None``；收盘价非正 → 报错。
    """
    closes = [bar.close for bar in bars]
    if any(close <= 0.0 for close in closes):
        raise SnapshotValidationError(
            f"{WHERE}.bars", "收盘价必须为正，否则偏离度无意义"
        )
    if period < 1 or len(closes) < period:
        return None
    scores: list[float] = []
    for index in range(period - 1, len(closes)):
        window = closes[index - period + 1 : index + 1]
        average = statistics.fmean(window)
        sigma = statistics.pstdev(window)
        scores.append(0.0 if sigma == 0.0 else abs(closes[index] - average) / sigma)
    return percentile_rank(scores)
