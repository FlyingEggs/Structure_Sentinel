"""随机化对照：这点平均收益，是不是"随便掰方向"也能掰出来。

零分布用**符号置换**（保留每笔收益幅度、随机翻转方向），
固定 ``seed`` 保证可复现。结论只作信息级警告，不单独判死。
"""

from __future__ import annotations

from collections.abc import Sequence

from structure_sentinel.backtest.audit.stats import (
    AC_MIN_N,
    is_significant,
    mean,
    permutation_pvalue,
    sign_shuffled_means,
)
from structure_sentinel.backtest.audit.types import SectionResult

RC_N_SHUFFLES = 200
WEAK_PVALUE = 0.2


def check_randomized_control(
    returns: Sequence[float], *, seed: int = 0, n_shuffles: int = RC_N_SHUFFLES
) -> SectionResult:
    """与"同幅度随机方向"的空模型比较平均收益。"""
    if len(returns) < AC_MIN_N:
        return SectionResult(
            name="randomized_control",
            verdict="INSUFFICIENT",
            warnings=("交易样本不足，随机化对照不可评估",),
            assessed=False,
        )
    observed = mean(returns)
    null = sign_shuffled_means(returns, n_shuffles=n_shuffles, seed=seed)
    pvalue = permutation_pvalue(observed, null)
    metrics = {
        "observed_mean": observed,
        "pvalue": pvalue,
        "shuffles": float(n_shuffles),
    }
    if is_significant(pvalue):
        return SectionResult(
            name="randomized_control", verdict="BEATS_SHUFFLED_NULL", metrics=metrics
        )
    verdict = (
        "WEAK_VS_SHUFFLED_NULL"
        if is_significant(pvalue, WEAK_PVALUE)
        else "NO_EDGE_VS_SHUFFLED_NULL"
    )
    return SectionResult(
        name="randomized_control",
        verdict=verdict,
        metrics=metrics,
        warnings=(f"随机化对照未通过（p={pvalue:.3f}）：平均收益可能只是方向噪声",),
    )
