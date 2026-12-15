"""收益独立性：200 笔交易里真正独立的有几笔。

结论只作信息级警告——样本"看起来很多"但高度自相关时，
任何胜率/盈亏比都不可靠。``n < 20`` 直接 ``INSUFFICIENT``（不做小样本幻觉）。
"""

from __future__ import annotations

from collections.abc import Sequence

from structure_sentinel.backtest.audit.stats import (
    AC_MIN_N,
    is_significant,
    ljung_box,
    n_eff,
)
from structure_sentinel.backtest.audit.types import SectionResult


def check_independence(returns: Sequence[float]) -> SectionResult:
    """ACF + Ljung-Box → 独立 / 自相关 / 样本不足。"""
    count = len(returns)
    if count < AC_MIN_N:
        return SectionResult(
            name="independence",
            verdict="INSUFFICIENT",
            metrics={"n": float(count)},
            warnings=(f"交易样本 {count} 笔 < {AC_MIN_N}，独立性不可评估",),
            assessed=False,
        )
    statistic, pvalue = ljung_box(returns)
    effective = n_eff(returns)
    metrics = {
        "n": float(count),
        "q": statistic,
        "pvalue": pvalue,
        "n_eff": effective,
    }
    if is_significant(pvalue):
        return SectionResult(
            name="independence",
            verdict="AUTOCORRELATED",
            metrics=metrics,
            warnings=(
                f"收益自相关（p={pvalue:.3f}）：{count} 笔交易的有效样本仅约 {effective:.1f}",
            ),
        )
    return SectionResult(name="independence", verdict="INDEPENDENT", metrics=metrics)
