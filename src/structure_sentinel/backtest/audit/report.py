"""审计汇总与渲染：把各检验结论合成三态，并给出文本/JSON 报表。"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import asdict
from typing import Any

from structure_sentinel.backtest.audit.types import (
    SEVERITY_ORDER,
    AuditReport,
    SectionResult,
    Verdict,
    worst_severity,
)

NO_TRADES = "NO_TRADES_ASSESSABLE"
JSON_OPTIONS: dict[str, Any] = {
    "ensure_ascii": False,
    "indent": 2,
    "sort_keys": True,
}


def assemble(
    sections: Sequence[SectionResult], *, backtest_id: str, trades: int
) -> AuditReport:
    """按 P0→FAIL / P1→CONDITIONAL PASS / 其余→PASS 汇总；无交易一律 INSUFFICIENT。"""
    issues = tuple(item for section in sections for item in section.issues)
    warnings = tuple(text for section in sections for text in section.warnings)
    verdict: Verdict
    if trades == 0:
        verdict = "INSUFFICIENT"
    elif any(item.severity == "P0" for item in issues):
        verdict = "FAIL"
    elif any(item.severity == "P1" for item in issues):
        verdict = "CONDITIONAL PASS"
    else:
        verdict = "PASS"
    return AuditReport(
        backtest_id=backtest_id,
        verdict=verdict,
        severity=worst_severity(issues),
        sections=tuple(sections),
        issues=issues,
        warnings=warnings,
    )


def render_text(report: AuditReport) -> str:
    """人读报表：结论 + 每个检验的判定 + 发现列表。"""
    lines = [
        "=== BACKTEST AUDIT ===",
        f"backtest_id : {report.backtest_id}",
        f"verdict     : {report.verdict}",
        f"severity    : {report.severity or '-'}",
        "--- sections ---",
    ]
    lines.extend(
        f"{section.name:<18} {section.verdict}"
        + ("" if section.assessed else "  (NOT VERIFIED)")
        for section in report.sections
    )
    lines.append("--- issues ---")
    ordered = sorted(report.issues, key=lambda item: SEVERITY_ORDER[item.severity])
    lines.extend(
        [f"[{item.severity}] {item.code}: {item.finding}" for item in ordered]
        or ["(none)"]
    )
    lines.append("--- warnings ---")
    lines.extend(report.warnings or ["(none)"])
    return "\n".join(lines)


def render_json(report: AuditReport) -> str:
    """机读报表：结构与文本一致，缺字段为 null。"""
    payload: dict[str, Any] = {
        "backtest_id": report.backtest_id,
        "verdict": report.verdict,
        "severity": report.severity,
        "sections": [
            {
                "name": section.name,
                "verdict": section.verdict,
                "assessed": section.assessed,
                "metrics": dict(section.metrics),
                "issues": [asdict(item) for item in section.issues],
                "warnings": list(section.warnings),
            }
            for section in report.sections
        ],
        "issues": [asdict(item) for item in report.issues],
        "warnings": list(report.warnings),
    }
    return json.dumps(payload, **JSON_OPTIONS)
