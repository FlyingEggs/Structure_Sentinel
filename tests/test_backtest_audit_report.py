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


# —— 逐字契约：报表文本与 JSON 必须逐字节稳定 ——


def _mixed_sections() -> tuple[SectionResult, ...]:
    """两节：一节已评估（P2），一节未评估（P0，排在后面）—— 检验排序。"""
    return (
        SectionResult(
            name="independence",
            verdict="AUTOCORRELATED",
            issues=(issue("Z_WEAK", "P2", "低风险发现"),),
            warnings=("自相关警告",),
        ),
        SectionResult(
            name="fill_timing",
            verdict="FAIL",
            issues=(issue("FILL_TIMING_DEPENDENT", "P0", "同 bar 成交放大收益"),),
            warnings=("没有同 bar 对照回测",),
            assessed=False,
        ),
    )


MIXED_TEXT = "\n".join(
    (
        "=== BACKTEST AUDIT ===",
        "backtest_id : ffffffff",
        "verdict     : FAIL",
        "severity    : P0",
        "--- sections ---",
        "independence       AUTOCORRELATED",
        "fill_timing        FAIL  (NOT VERIFIED)",
        "--- issues ---",
        "[P0] FILL_TIMING_DEPENDENT: 同 bar 成交放大收益",
        "[P2] Z_WEAK: 低风险发现",
        "--- warnings ---",
        "自相关警告",
        "没有同 bar 对照回测",
    )
)
EMPTY_TEXT = "\n".join(
    (
        "=== BACKTEST AUDIT ===",
        "backtest_id : ffffffff",
        "verdict     : PASS",
        "severity    : -",
        "--- sections ---",
        "costs              VERIFIED",
        "--- issues ---",
        "(none)",
        "--- warnings ---",
        "(none)",
    )
)


def _unassessed_sections() -> tuple[SectionResult, ...]:
    return (
        SectionResult(
            name="costs",
            verdict="NOT VERIFIED",
            metrics={"spread_bps": 2.0},
            issues=(issue("COSTS_NOT_VERIFIED", "P1", "未声明"),),
            warnings=("w1",),
            assessed=False,
        ),
    )


UNASSESSED_JSON = "\n".join(
    (
        "{",
        '  "backtest_id": "ffffffff",',
        '  "issues": [',
        "    {",
        '      "code": "COSTS_NOT_VERIFIED",',
        '      "finding": "未声明",',
        '      "severity": "P1"',
        "    }",
        "  ],",
        '  "sections": [',
        "    {",
        '      "assessed": false,',
        '      "issues": [',
        "        {",
        '          "code": "COSTS_NOT_VERIFIED",',
        '          "finding": "未声明",',
        '          "severity": "P1"',
        "        }",
        "      ],",
        '      "metrics": {',
        '        "spread_bps": 2.0',
        "      },",
        '      "name": "costs",',
        '      "verdict": "NOT VERIFIED",',
        '      "warnings": [',
        '        "w1"',
        "      ]",
        "    }",
        "  ],",
        '  "severity": "P1",',
        '  "verdict": "CONDITIONAL PASS",',
        '  "warnings": [',
        '    "w1"',
        "  ]",
        "}",
    )
)


def test_render_text_is_byte_exact_for_mixed_report() -> None:
    """章节对齐、NOT VERIFIED 标记、发现按严重度排序、警告顺序都要逐字固定。"""
    report = assemble(_mixed_sections(), backtest_id=BACKTEST_ID[:8], trades=TRADES)

    assert render_text(report) == MIXED_TEXT


def test_render_text_uses_placeholders_for_empty_report() -> None:
    """没有发现/警告时用 (none)，严重度为空时用 -。"""
    report = assemble(
        (SectionResult(name="costs", verdict="VERIFIED"),),
        backtest_id=BACKTEST_ID[:8],
        trades=TRADES,
    )

    assert render_text(report) == EMPTY_TEXT


def test_render_json_is_byte_exact() -> None:
    """JSON 的键名、缩进、排序与中文直出都要逐字节固定（ensure_ascii=False）。"""
    report = assemble(
        _unassessed_sections(), backtest_id=BACKTEST_ID[:8], trades=TRADES
    )

    assert render_json(report) == UNASSESSED_JSON


def test_issue_helper_keeps_finding_text() -> None:
    """issue() 必须原样保留 finding（不能被替成 None）。"""
    assert issue("X", "P1", "text").finding == "text"
