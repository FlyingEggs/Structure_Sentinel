"""审计契约：判定词汇与严重度。

词汇与 `PASS/CONDITIONAL PASS/FAIL/INSUFFICIENT` + `P0..P3` 与开源项目
``quant-backtest-validator``（MIT, AuroraCode）保持一致，便于人工交叉核对；
**算法与实现均为本项目自写**，未复制其代码，也未引入 numpy/pandas/scipy。

诚实规则：没做的检验一律 `assessed=False`（在报表里显示为 NOT VERIFIED），
绝不能因为"没发现问题"就当作通过。
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal

Verdict = Literal["PASS", "CONDITIONAL PASS", "FAIL", "INSUFFICIENT"]
Severity = Literal["P0", "P1", "P2", "P3"]

SEVERITY_ORDER: dict[Severity, int] = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}


@dataclass(frozen=True, slots=True)
class AuditIssue:
    """一条发现：代码、严重度、人读说明。"""

    code: str
    severity: Severity
    finding: str


@dataclass(frozen=True, slots=True)
class SectionResult:
    """单项检验结论。

    ``verdict`` 是**该检验自己的词汇**（如 ``STABLE`` / ``LAG_DEPENDENT``），
    全局三态由 ``assemble`` 汇总；``assessed=False`` 表示这一项没做成。
    """

    name: str
    verdict: str
    metrics: Mapping[str, float] = field(default_factory=dict)
    issues: tuple[AuditIssue, ...] = ()
    warnings: tuple[str, ...] = ()
    assessed: bool = True


@dataclass(frozen=True, slots=True)
class AuditReport:
    """一次审计的完整结论。"""

    backtest_id: str
    verdict: Verdict
    severity: Severity | None
    sections: tuple[SectionResult, ...]
    issues: tuple[AuditIssue, ...]
    warnings: tuple[str, ...]


def issue(code: str, severity: Severity, finding: str) -> AuditIssue:
    """构造发现的便捷函数（避免到处写三个关键字）。"""
    return AuditIssue(code=code, severity=severity, finding=finding)


def worst_severity(issues: tuple[AuditIssue, ...]) -> Severity | None:
    """最严重的等级；没有发现时为 ``None``。"""
    if not issues:
        return None
    present = {item.severity for item in issues}
    return next(level for level in SEVERITY_ORDER if level in present)
