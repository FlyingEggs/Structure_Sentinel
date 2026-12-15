"""统计原语：ACF / Ljung-Box / 有效样本数 / 置换检验（纯 stdlib）。

为什么不用 scipy：本项目运行时依赖只有 ``httpx``。卡方尾概率用
Wilson–Hilferty 正态近似（``df`` 越大越准，``df`` 很小时偏保守），
边界写进文档与测试，绝不假装是精确值。
"""

from __future__ import annotations

import math
import random
from collections.abc import Sequence

AC_MIN_N = 20
MIN_LEN = 2
MIN_CORRECTION = 1.0
MIN_N_EFF = 1.0
SIGN_FLIP = 0.5
DEFAULT_MAX_LAG = 10
SIGNIFICANCE = 0.05


def is_significant(pvalue: float, level: float = SIGNIFICANCE) -> bool:
    """``pvalue < level``（严格小于：正好等于临界值不算显著）。"""
    return pvalue < level


def mean(values: Sequence[float]) -> float:
    if not values:
        raise ValueError("序列为空")
    return sum(values) / len(values)


def variance(values: Sequence[float]) -> float:
    """总体方差（分母 n）；空序列或单点返回 0。"""
    if len(values) < MIN_LEN:
        return 0.0
    average = mean(values)
    return sum((value - average) ** 2 for value in values) / len(values)


def acf(values: Sequence[float], max_lag: int = DEFAULT_MAX_LAG) -> tuple[float, ...]:
    """滞后 1..max_lag 的自相关系数（分母 n，与常见实现一致）。"""
    if len(values) < MIN_LEN or max_lag < 1:
        return ()
    average = mean(values)
    denominator = sum((value - average) ** 2 for value in values)
    if denominator <= 0.0:
        return tuple(0.0 for _ in range(min(max_lag, len(values) - 1)))
    lags = min(max_lag, len(values) - 1)
    return tuple(
        sum(
            (values[index] - average) * (values[index + lag] - average)
            for index in range(len(values) - lag)
        )
        / denominator
        for lag in range(1, lags + 1)
    )


def ljung_box(
    values: Sequence[float], max_lag: int = DEFAULT_MAX_LAG
) -> tuple[float, float]:
    """Ljung-Box Q 统计量与其卡方尾概率（近似）。样本不足返回 (0.0, 1.0)。"""
    if len(values) < AC_MIN_N:
        return 0.0, 1.0
    correlations = acf(values, max_lag)
    if not correlations:
        return 0.0, 1.0
    count = len(values)
    q = (
        count
        * (count + 2)
        * sum((rho**2) / (count - lag) for lag, rho in enumerate(correlations, start=1))
    )
    return q, chi2_sf(q, len(correlations))


def chi2_sf(x: float, df: int) -> float:
    """卡方尾概率的 Wilson–Hilferty 近似：``P(X > x)``。"""
    if df <= 0:
        return 1.0
    if x <= 0.0:
        return 1.0
    z = ((x / df) ** (1.0 / 3.0) - (1.0 - 2.0 / (9.0 * df))) / math.sqrt(
        2.0 / (9.0 * df)
    )
    return 0.5 * math.erfc(z / math.sqrt(2.0))


def n_eff(values: Sequence[float], max_lag: int = DEFAULT_MAX_LAG) -> float:
    """有效样本数：``n / (1 + 2*Σ(1-k/n)ρ_k)``，夹到 [1, n]。

    自相关越强，独立样本越少——"200 笔交易"可能只等于 20 个独立观测。
    """
    count = len(values)
    if count < AC_MIN_N:
        return float(count)
    correlations = acf(values, max_lag)
    correction = max(
        MIN_CORRECTION,
        1.0
        + 2.0
        * sum(
            (1.0 - lag / count) * rho for lag, rho in enumerate(correlations, start=1)
        ),
    )
    return max(MIN_N_EFF, min(float(count), count / correction))


def permutation_pvalue(observed: float, null_samples: Sequence[float]) -> float:
    """单侧置换 p 值：``(1 + #{null >= observed}) / (1 + N)``。"""
    if not null_samples:
        raise ValueError("零分布为空")
    hits = sum(1 for value in null_samples if value >= observed)
    return (1.0 + hits) / (1.0 + len(null_samples))


def sign_shuffled_means(
    values: Sequence[float], *, n_shuffles: int, seed: int
) -> tuple[float, ...]:
    """符号置换零分布：随机翻转每笔收益的符号后取均值。

    这是"随机空模型"的一种：保留收益幅度、破坏方向，
    因此能回答"这点平均收益是不是随便掰方向也能掰出来"。
    """
    if n_shuffles <= 0:
        raise ValueError("置换次数必须为正")
    generator = random.Random(seed)
    averages = []
    for _ in range(n_shuffles):
        flipped = [
            value if generator.random() < SIGN_FLIP else -value for value in values
        ]
        averages.append(mean(flipped))
    return tuple(averages)
