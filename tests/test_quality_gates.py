"""卡 6a：两个覆盖率守卫的契约测试（纯函数，不跑 pytest 子进程）。

为什么单独测脚本：门禁脚本自己没测试，等于"用一把没校准的尺子量别人"。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts import coverage_guard, diff_coverage
from scripts.coverage_guard import FileCoverage
from scripts.diff_coverage import ChangedLines, DiffCoverageResult
from structure_sentinel.models.ports import InstrumentAdapter
from structure_sentinel.services.adapters import InstrumentAdapter as ReexportedPort

# 样例 diff 里 a.py 的可执行改动行数（避免裸数字触发 PLR2004）
A_EXECUTABLE = 3
A_COVERED = 2
SMALL_CHANGE = 1


# —— 逐文件覆盖率守卫 ——
def test_coverage_guard_flags_low_file() -> None:
    """低于阈值的文件必须被点名（含语句数，便于判断是大文件还是小文件）。"""
    files = (
        FileCoverage(path="src/a.py", statements=50, percent=40.0),
        FileCoverage(path="src/b.py", statements=50, percent=99.0),
    )

    problems = coverage_guard.violations(files, minimum=90.0, allowlist={})

    assert len(problems) == 1
    assert "src/a.py" in problems[0]
    assert "50 条可执行语句" in problems[0]


def test_coverage_guard_skips_files_without_statements() -> None:
    """没有可执行语句的文件不参与判定，否则纯 re-export 永远 0% 报警。"""
    files = (FileCoverage(path="src/empty.py", statements=0, percent=0.0),)

    assert coverage_guard.violations(files, minimum=90.0, allowlist={}) == ()


def test_coverage_guard_allowlist_needs_reason() -> None:
    """豁免必须写理由：空理由 = 配置错误（堵死"悄悄豁免"）。"""
    files = (FileCoverage(path="src/skip.py", statements=5, percent=0.0),)

    problems = coverage_guard.violations(
        files, minimum=90.0, allowlist={"src/skip.py": "   "}
    )

    assert problems == ("src/skip.py 在 allowlist 里但没有写理由（配置错误）",)


def test_coverage_guard_allowlist_with_reason_passes() -> None:
    """写清理由的豁免放行（本仓只有 api/__main__.py 一条）。"""
    files = (FileCoverage(path="src/skip.py", statements=5, percent=0.0),)

    assert (
        coverage_guard.violations(
            files, minimum=90.0, allowlist={"src/skip.py": "CLI 入口，由 cli 覆盖"}
        )
        == ()
    )


def test_repo_allowlist_entries_all_have_reason() -> None:
    """真实 allowlist 的每一项都必须有理由（防止后来者塞空理由）。"""
    for path, reason in coverage_guard.ALLOWLIST.items():
        assert reason.strip(), f"{path} 缺少豁免理由"


def test_coverage_guard_loads_windows_paths(tmp_path: Path) -> None:
    """Windows 下 coverage.json 用反斜杠，必须归一成 ``/`` 才能与 allowlist 对齐。"""
    payload = {
        "files": {
            "src\\a.py": {"summary": {"num_statements": 3, "percent_covered": 100.0}}
        }
    }
    path = tmp_path / "coverage.json"
    path.write_text(json.dumps(payload), encoding="utf-8")

    assert coverage_guard.load_coverage(path) == (
        FileCoverage(path="src/a.py", statements=3, percent=100.0),
    )


def test_coverage_guard_rejects_missing_summary(tmp_path: Path) -> None:
    """结构不对必须报错，不能当成 100% 放行。"""
    path = tmp_path / "coverage.json"
    path.write_text(json.dumps({"files": {"src/a.py": {}}}), encoding="utf-8")

    with pytest.raises(SystemExit, match="summary"):
        coverage_guard.load_coverage(path)


# —— 改动行覆盖率 ——
SAMPLE_DIFF = """diff --git a/src/a.py b/src/a.py
--- a/src/a.py
+++ b/src/a.py
@@ -1,0 +2,3 @@
+line2
+line3
+line4
diff --git a/src/b.py b/src/b.py
--- a/src/b.py
+++ b/src/b.py
@@ -10,0 +11 @@
+line11
"""


def test_parse_diff_extracts_changed_lines() -> None:
    """``-U0`` 的 hunk 头给出新文件改动行区间（start, count）。"""
    changed = diff_coverage.parse_diff(SAMPLE_DIFF)

    assert changed.files["src/a.py"] == frozenset({2, 3, 4})
    assert changed.files["src/b.py"] == frozenset({11})


def test_parse_diff_handles_single_line_hunk() -> None:
    """``+c`` 省略 count 时按 1 行算（git 的简写形式）。"""
    diff = "+++ b/x.py\n@@ -1 +7 @@\n+x\n"

    assert diff_coverage.parse_diff(diff).files["x.py"] == frozenset({7})


def test_evaluate_counts_only_executable_lines() -> None:
    """只统计「改动行 ∩ 可执行语句行」；注释/空行不进分母。"""
    changed = ChangedLines(files={"src/a.py": frozenset({2, 3, 4, 99})})
    statements = {"src/a.py": (frozenset({2, 3}), frozenset({4}))}

    result = diff_coverage.evaluate(changed, statements)

    assert result == DiffCoverageResult(executable=A_EXECUTABLE, covered=A_COVERED)
    assert result.ratio == pytest.approx(200.0 / 3.0)


def test_evaluate_ignores_unknown_files() -> None:
    """改动文件不在覆盖率数据里 → 不进分母，也不谎报覆盖。"""
    changed = ChangedLines(files={"src/new.py": frozenset({1, 2})})

    result = diff_coverage.evaluate(changed, {})

    assert result == DiffCoverageResult(executable=0, covered=0)
    assert result.ratio == pytest.approx(100.0)


def test_ratio_is_full_when_nothing_changed() -> None:
    """没有任何可执行改动行时视为 100%（护住重命名/纯文档改动）。"""
    assert DiffCoverageResult(executable=0, covered=0).ratio == pytest.approx(100.0)


def test_check_skips_small_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """改动行少于 ``min_lines`` 时不判（避免 2 行的调试分支卡住 PR）。"""
    payload = {"files": {"src/a.py": {"executed_lines": [], "missing_lines": [2]}}}
    path = tmp_path / "coverage.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    monkeypatch.setattr(diff_coverage, "git_diff", lambda base: SAMPLE_DIFF)

    result, problems = diff_coverage.check(
        base="origin/main", coverage_path=path, minimum=95.0, min_lines=10
    )

    assert problems == ()
    assert result.executable == SMALL_CHANGE


def test_check_fails_below_threshold(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """改动行覆盖不足必须失败，并给出可执行行与已覆盖行。"""
    payload = {"files": {"src/a.py": {"executed_lines": [2], "missing_lines": [3, 4]}}}
    path = tmp_path / "coverage.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    monkeypatch.setattr(diff_coverage, "git_diff", lambda base: SAMPLE_DIFF)

    result, problems = diff_coverage.check(
        base="origin/main", coverage_path=path, minimum=95.0, min_lines=1
    )

    assert result.executable == A_EXECUTABLE
    assert result.covered == SMALL_CHANGE
    assert len(problems) == SMALL_CHANGE
    assert "33.33%" in problems[0]


def test_check_passes_above_threshold(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """达标时 problems 为空。"""
    payload = {
        "files": {"src/a.py": {"executed_lines": [2, 3, 4], "missing_lines": []}}
    }
    path = tmp_path / "coverage.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    monkeypatch.setattr(diff_coverage, "git_diff", lambda base: SAMPLE_DIFF)

    _, problems = diff_coverage.check(
        base="origin/main", coverage_path=path, minimum=95.0, min_lines=1
    )

    assert problems == ()


# —— 端口位移（执行层不再依赖适配层）——
def test_order_translator_uses_models_port() -> None:
    """执行层必须从 ``models.ports`` 取端口，import-linter 契约才有意义。"""
    source = (
        diff_coverage.ROOT
        / "src"
        / "structure_sentinel"
        / "execution"
        / "order_translator.py"
    ).read_text(encoding="utf-8")

    assert "from structure_sentinel.models.ports import InstrumentAdapter" in source
    assert "services.adapters" not in source


def test_adapters_reexport_the_port() -> None:
    """``services.adapters`` 仍要 re-export 同一对象（保持既有 import 兼容）。"""
    assert ReexportedPort is InstrumentAdapter
