"""样本外检验：出样本后是否崩掉、参数有没有被偷偷重拟合。

两条判定：
1. **参数冻结**：样本内/外的参数哈希不一致 → 隐藏重拟合 → **P0**（这比"样本外变差"严重得多）；
2. **收益衰减**：样本外/样本内的保留率，越低越可疑（P1 / P2）。
"""

from __future__ import annotations

from structure_sentinel.backtest.audit.types import SectionResult, issue

SENSITIVE_RETENTION = 0.5
COLLAPSE_RETENTION = 0.2


def check_oos(
    in_sample: float,
    out_sample: float | None,
    *,
    params_hash_in: str | None = None,
    params_hash_out: str | None = None,
) -> SectionResult:
    """比较样本内外收益，并核对参数哈希是否一致。"""
    if out_sample is None:
        return SectionResult(
            name="oos",
            verdict="INSUFFICIENT",
            metrics={"in_sample": in_sample},
            warnings=("没有样本外结果，OOS 未经核验",),
            assessed=False,
        )
    metrics = {"in_sample": in_sample, "out_sample": out_sample}
    sections_issues = []
    if (
        params_hash_in is not None
        and params_hash_out is not None
        and params_hash_in != params_hash_out
    ):
        sections_issues.append(
            issue(
                "PARAM_PROVENANCE",
                "P0",
                "样本外使用了不同参数（哈希不一致），属于隐藏重拟合",
            )
        )
    if in_sample <= 0.0:
        return SectionResult(
            name="oos",
            verdict="INSUFFICIENT",
            metrics=metrics,
            issues=tuple(sections_issues),
            warnings=("样本内收益非正，衰减率无意义",),
            assessed=False,
        )
    retention = out_sample / in_sample
    metrics["retention"] = retention
    if retention < COLLAPSE_RETENTION:
        sections_issues.append(
            issue(
                "OOS_COLLAPSE",
                "P1",
                f"样本外只保留 {retention:.2%} 的收益，泛化性不足",
            )
        )
        verdict = "OOS_COLLAPSE"
    elif retention < SENSITIVE_RETENTION:
        sections_issues.append(
            issue(
                "OOS_WEAK",
                "P2",
                f"样本外保留 {retention:.2%} 的收益，需关注过拟合",
            )
        )
        verdict = "OOS_WEAK"
    else:
        verdict = "STABLE"
    return SectionResult(
        name="oos", verdict=verdict, metrics=metrics, issues=tuple(sections_issues)
    )
