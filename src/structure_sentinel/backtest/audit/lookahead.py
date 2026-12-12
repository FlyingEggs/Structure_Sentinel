"""未来函数检验：把输入整体右移 1 根 bar 重跑，看边际是否还在。

这里刻意**只判 P1**：真正的短线策略在信号滞后一根 bar 后也会掉收益，
所以 lag 崩塌是"需要人工复核信号构造"的证据，而不是自动判定作弊。
"""

from __future__ import annotations

from structure_sentinel.backtest.audit.types import SectionResult, issue

SENSITIVE_RETENTION = 0.7
COLLAPSE_RETENTION = 0.5


def check_lookahead(baseline: float, lagged: float | None) -> SectionResult:
    """比较"原输入"与"输入右移 1 根"的总净收益。"""
    if lagged is None:
        return SectionResult(
            name="lookahead",
            verdict="INSUFFICIENT",
            metrics={"baseline": baseline},
            warnings=("没有输入右移 1 根的对照回测，未来函数未核验",),
            assessed=False,
        )
    metrics = {"baseline": baseline, "lagged": lagged}
    if baseline <= 0.0:
        return SectionResult(
            name="lookahead",
            verdict="INSUFFICIENT",
            metrics=metrics,
            warnings=("基准收益非正，无法判断是否依赖未来信息",),
            assessed=False,
        )
    retention = lagged / baseline
    metrics["retention"] = retention
    if retention >= SENSITIVE_RETENTION:
        return SectionResult(name="lookahead", verdict="STABLE", metrics=metrics)
    severe = retention < COLLAPSE_RETENTION
    return SectionResult(
        name="lookahead",
        verdict="LAG_DEPENDENT",
        metrics=metrics,
        issues=(
            issue(
                "LAG_DEPENDENCE",
                "P1",
                (
                    f"信号右移 1 根后仅保留 {retention:.2%} 的收益"
                    f"{'（崩塌）' if severe else ''}，需复核信号构造与时序"
                ),
            ),
        ),
    )
