"""审计汇总与渲染：三态判定、严重度、文本/JSON 一致性。"""

from __future__ import annotations

import json

from structure_sentinel.backtest.audit.report import assemble, render_json, render_text
from structure_sentinel.backtest.audit.types import (
    SectionResult,
    Severity,
    issue,
    worst_severity,
)

BACKTEST_ID = "f" * 64
TRADES = 5
TWO_ISSUES = 2


def _section(
    name: str, verdict: str, *issues: tuple[str, Severity, str]
) -> SectionResult:
    return SectionResult(
        name=name,
        verdict=verdict,
        issues=tuple(issue(code, severity, text) for code, severity, text in issues),
    )


def test_issue_helper_builds_typed_issue() -> None:
    """``issue()`` 只接受合法严重度（类型层面挡住拼写错误）。"""
    built = issue("X", "P1", "text")

    assert built.code == "X"
    assert built.severity == "P1"
    assert worst_severity((built,)) == "P1"


def test_assemble_pass_without_issues() -> None:
    report = assemble(
        (_section("costs", "VERIFIED"),), backtest_id=BACKTEST_ID, trades=TRADES
    )

    assert report.verdict == "PASS"
    assert report.severity is None
    assert report.issues == ()


def test_assemble_p0_is_fail() -> None:
    sections = (_section("fill_timing", "FAIL", ("FILL_TIMING_DEPENDENT", "P0", "x")),)

    report = assemble(sections, backtest_id=BACKTEST_ID, trades=TRADES)

    assert report.verdict == "FAIL"
    assert report.severity == "P0"


def test_assemble_p1_is_conditional_pass() -> None:
    sections = (_section("costs", "NOT VERIFIED", ("COSTS_NOT_VERIFIED", "P1", "x")),)

    report = assemble(sections, backtest_id=BACKTEST_ID, trades=TRADES)

    assert report.verdict == "CONDITIONAL PASS"
    assert report.severity == "P1"


def test_assemble_p2_only_is_still_pass() -> None:
    """P2/P3 只是提醒，不改变 PASS（避免把提醒当罪状）。"""
    sections = (_section("oos", "OOS_WEAK", ("OOS_WEAK", "P2", "x")),)

    report = assemble(sections, backtest_id=BACKTEST_ID, trades=TRADES)

    assert report.verdict == "PASS"
    assert report.severity == "P2"


def test_assemble_no_trades_is_insufficient() -> None:
    """没有成交一律 INSUFFICIENT——不能因为"没发现问题"就 PASS。"""
    report = assemble(
        (_section("costs", "VERIFIED"),), backtest_id=BACKTEST_ID, trades=0
    )

    assert report.verdict == "INSUFFICIENT"


def test_worst_severity_picks_highest() -> None:
    issues = (
        issue("A", "P3", "x"),
        issue("B", "P0", "y"),
        issue("C", "P2", "z"),
    )

    assert worst_severity(issues) == "P0"
    assert worst_severity(()) is None


def test_text_report_marks_unassessed_sections() -> None:
    sections = (SectionResult(name="oos", verdict="INSUFFICIENT", assessed=False),)

    text = render_text(assemble(sections, backtest_id=BACKTEST_ID, trades=0))

    assert "NOT VERIFIED" in text
    assert BACKTEST_ID in text


def test_json_report_matches_text_verdict() -> None:
    sections = (
        _section("fill_timing", "FAIL", ("FILL_TIMING_DEPENDENT", "P0", "放大")),
        _section("costs", "NOT VERIFIED", ("COSTS_NOT_VERIFIED", "P1", "未声明")),
    )
    report = assemble(sections, backtest_id=BACKTEST_ID, trades=TRADES)

    payload = json.loads(render_json(report))

    assert payload["verdict"] == report.verdict == "FAIL"
    assert payload["severity"] == "P0"
    assert len(payload["issues"]) == TWO_ISSUES
    assert payload["sections"][1]["assessed"] is True
