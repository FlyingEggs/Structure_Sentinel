"""成交时点检验：把"同 bar 成交"当成对照，看收益是不是靠这个假设撑起来的。

判定（卡 4-12 §2）：
- 基准收益 ≤ 0 → ``INSUFFICIENT``（没有正收益可比，谈不上夸大）；
- ``乐观版 / 基准 ≥ 1.5`` → ``FAIL`` + **P0**（成交时点假设贡献了至少一半收益）；
- ``≥ 1.2`` → ``SENSITIVE`` + P2（轻度依赖，需人工确认）；
- 否则 ``PASS``。
"""

from __future__ import annotations

from structure_sentinel.backtest.audit.types import SectionResult, issue

FAIL_RATIO = 1.5
SENSITIVE_RATIO = 1.2


def check_fill_timing(baseline: float, optimistic: float | None) -> SectionResult:
    """比较"下一根开盘成交"与"同 bar 成交"两种假设下的总净收益。"""
    if optimistic is None:
        return SectionResult(
            name="fill_timing",
            verdict="INSUFFICIENT",
            metrics={"baseline": baseline},
            warnings=("没有同 bar 成交的对照回测，成交时点未核验",),
            assessed=False,
        )
    metrics = {"baseline": baseline, "optimistic": optimistic}
    if baseline <= 0.0:
        return SectionResult(
            name="fill_timing",
            verdict="INSUFFICIENT",
            metrics=metrics,
            warnings=("基准收益非正，无法判断成交时点是否贡献收益",),
            assessed=False,
        )
    ratio = optimistic / baseline
    metrics["ratio"] = ratio
    if ratio >= FAIL_RATIO:
        return SectionResult(
            name="fill_timing",
            verdict="FAIL",
            metrics=metrics,
            issues=(
                issue(
                    "FILL_TIMING_DEPENDENT",
                    "P0",
                    f"同 bar 成交把收益放大到 {ratio:.2f} 倍，成交时点假设不可信",
                ),
            ),
        )
    if ratio >= SENSITIVE_RATIO:
        return SectionResult(
            name="fill_timing",
            verdict="SENSITIVE",
            metrics=metrics,
            issues=(
                issue(
                    "FILL_TIMING_SENSITIVE",
                    "P2",
                    f"同 bar 成交把收益放大到 {ratio:.2f} 倍，需人工确认成交假设",
                ),
            ),
        )
    return SectionResult(name="fill_timing", verdict="PASS", metrics=metrics)
