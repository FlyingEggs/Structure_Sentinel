"""周期膨胀检验：低频字段（日频 ETF 流向等）是否被按 bar 复用。

做法：逐字段找"最长常量段"，换算成小时数；
超过 ``EXPANSION_HOURS`` 说明这根 bar 上根本不会有新信息，
若不能被显式确认（``confirmed="shifted"`` / ``"completed"``）→ **P0**。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from structure_sentinel.backtest.audit.types import SectionResult, issue

EXPANSION_HOURS = 2.0
SECONDS_PER_HOUR = 3600.0
CONFIRMATIONS = ("shifted", "completed")


def longest_constant_run(values: Sequence[float]) -> int:
    """最长连续相同值长度（空序列为 0）。"""
    if not values:
        return 0
    longest = 1
    current = 1
    for index in range(1, len(values)):
        if values[index] == values[index - 1]:
            current += 1
            longest = max(longest, current)
        else:
            current = 1
    return longest


def check_period_expansion(
    series: Mapping[str, Sequence[float]],
    *,
    bar_seconds: float,
    confirmed: str | None = None,
) -> SectionResult:
    """逐字段判定是否存在长时间不变的"伪逐 bar 数据"。"""
    if not series:
        return SectionResult(
            name="period_expansion",
            verdict="INSUFFICIENT",
            warnings=("没有提供低频字段序列，无法判断信息膨胀",),
            assessed=False,
        )
    offenders: dict[str, float] = {}
    for name, values in series.items():
        hours = longest_constant_run(values) * bar_seconds / SECONDS_PER_HOUR
        if hours >= EXPANSION_HOURS:
            offenders[name] = hours
    metrics = {name: hours for name, hours in offenders.items()}
    if not offenders:
        return SectionResult(name="period_expansion", verdict="PASS", metrics=metrics)
    detail = "、".join(
        f"{name} {hours:.1f}h" for name, hours in sorted(offenders.items())
    )
    if confirmed in CONFIRMATIONS:
        return SectionResult(
            name="period_expansion",
            verdict="SUSPECT_RESOLVED",
            metrics=metrics,
            issues=(
                issue(
                    "PERIOD_EXPANSION_CONFIRMED",
                    "P3",
                    f"低频字段被按 bar 复用但已声明语义（{confirmed}）：{detail}",
                ),
            ),
        )
    return SectionResult(
        name="period_expansion",
        verdict="SUSPECT",
        metrics=metrics,
        issues=(
            issue(
                "PERIOD_EXPANSION",
                "P0",
                f"低频字段在逐 bar 上长时间不变，构成信息膨胀：{detail}",
            ),
        ),
    )
