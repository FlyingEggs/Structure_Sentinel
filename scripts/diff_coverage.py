"""改动行覆盖率（卡 6a）：只看本次改动新增/修改的行。

为什么需要它：全局 98% 会掩护新代码 0%。PR 里加一个没测的函数，全局只掉 0.1pp。

为什么不用 `diff-cover`：只差 60~80 行逻辑，而 AGENTS 明令"不新增依赖"。

算法（无第三方依赖）：
1. ``git diff -U0 <base>...HEAD -- '*.py'`` → 解析 ``@@ -a,b +c,d @@`` 得到新文件改动行；
2. 读 ``coverage.json`` 的 ``executed_lines`` / ``missing_lines``（并集 = 可执行语句行）；
3. 覆盖率 = |改动行 ∩ executed| ÷ |改动行 ∩ 可执行语句行|；
4. 可执行改动行 < ``--min-lines``（默认 5）或无改动 → 直接通过（护住重命名/纯文档）。

用法：
    uv run pytest --cov=src --cov-report=json
    uv run python scripts/diff_coverage.py --base origin/main
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_COVERAGE = ROOT / "coverage.json"
DEFAULT_BASE = "origin/main"
DEFAULT_MIN_RATIO = 95.0
DEFAULT_MIN_LINES = 5
PERCENT = 100.0
EXIT_OK = 0
EXIT_VIOLATION = 1
EXIT_USAGE = 2

HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(?P<start>\d+)(?:,(?P<count>\d+))? @@")
FILE_RE = re.compile(r"^\+\+\+ b/(?P<path>.+)$")
PY_SUFFIX = ".py"


@dataclass(frozen=True, slots=True)
class ChangedLines:
    """按文件记录的改动行（1-based 行号集合）。"""

    files: Mapping[str, frozenset[int]]


@dataclass(frozen=True, slots=True)
class DiffCoverageResult:
    """判定结果：可执行改动行数 + 其中被覆盖的行数。"""

    executable: int
    covered: int

    @property
    def ratio(self) -> float:
        """覆盖率百分比；没有可执行改动行时视为 100。"""
        return (
            PERCENT if self.executable == 0 else self.covered * 100.0 / self.executable
        )


def _normalize(name: str) -> str:
    """Windows 下 coverage.json 用反斜杠；统一成 ``/``。"""
    return name.replace("\\", "/")


def parse_diff(diff_text: str) -> ChangedLines:
    """从 ``git diff -U0`` 文本里抽出「新文件路径 → 改动行」。"""
    files: dict[str, set[int]] = {}
    current: str | None = None
    for line in diff_text.splitlines():
        file_match = FILE_RE.match(line)
        if file_match is not None:
            current = _normalize(file_match.group("path"))
            files.setdefault(current, set())
            continue
        hunk_match = HUNK_RE.match(line)
        if hunk_match is not None and current is not None:
            start = int(hunk_match.group("start"))
            count = int(hunk_match.group("count") or 1)
            files[current].update(range(start, start + count))
    return ChangedLines(files={name: frozenset(lines) for name, lines in files.items()})


def git_diff(base: str) -> str:
    """跑 ``git diff -U0 base...HEAD -- '*.py'``（三点 = 只算本分支引入的改动）。"""
    completed = subprocess.run(
        ["git", "diff", "-U0", f"{base}...HEAD", "--", f"*{PY_SUFFIX}"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if completed.returncode != 0:
        raise SystemExit(f"git diff 失败（base={base}）：{completed.stderr.strip()}")
    return completed.stdout


def load_statements(path: Path) -> Mapping[str, tuple[frozenset[int], frozenset[int]]]:
    """读 coverage.json → {文件: (已执行行, 未执行行)}；并集即可执行语句行。"""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise SystemExit(
            f"找不到覆盖率文件：{path}（先跑 pytest --cov-report=json）"
        ) from exc
    files = payload.get("files")
    if not isinstance(files, Mapping):
        raise SystemExit(f"覆盖率文件缺少 files 段：{path}")
    result: dict[str, tuple[frozenset[int], frozenset[int]]] = {}
    for name, entry in files.items():
        executed, missing = _line_sets(name, entry)
        result[_normalize(name)] = (executed, missing)
    return result


def _line_sets(name: str, entry: Any) -> tuple[frozenset[int], frozenset[int]]:
    if not isinstance(entry, Mapping):
        raise SystemExit(f"覆盖率条目不是对象：{name}")
    executed = entry.get("executed_lines", [])
    missing = entry.get("missing_lines", [])
    if not isinstance(executed, Sequence) or not isinstance(missing, Sequence):
        raise SystemExit(f"覆盖率条目缺少行号数组：{name}")
    return frozenset(int(line) for line in executed), frozenset(
        int(line) for line in missing
    )


def evaluate(
    changed: ChangedLines,
    statements: Mapping[str, tuple[frozenset[int], frozenset[int]]],
) -> DiffCoverageResult:
    """把「改动行」与「可执行语句行」求交，得到可执行改动行与其中被覆盖的行数。"""
    executable = 0
    covered = 0
    for path, lines in changed.files.items():
        executed, missing = statements.get(path, (frozenset(), frozenset()))
        touched = lines & (executed | missing)
        executable += len(touched)
        covered += len(touched & executed)
    return DiffCoverageResult(executable=executable, covered=covered)


def check(
    *, base: str, coverage_path: Path, minimum: float, min_lines: int
) -> tuple[DiffCoverageResult, tuple[str, ...]]:
    """跑完整判定，返回（结果，问题清单）。"""
    changed = parse_diff(git_diff(base))
    result = evaluate(changed, load_statements(coverage_path))
    if result.executable < min_lines:
        return result, ()
    if result.ratio < minimum:
        return result, (
            f"改动行覆盖率 {result.ratio:.2f}% < {minimum:.0f}%"
            f"（可执行改动行 {result.executable}，覆盖 {result.covered}）",
        )
    return result, ()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="改动行覆盖率守卫")
    parser.add_argument("--base", default=DEFAULT_BASE, help="对比基线，如 origin/main")
    parser.add_argument("--coverage-json", type=Path, default=DEFAULT_COVERAGE)
    parser.add_argument("--min", dest="minimum", type=float, default=DEFAULT_MIN_RATIO)
    parser.add_argument("--min-lines", type=int, default=DEFAULT_MIN_LINES)
    args = parser.parse_args(argv)

    if not 0.0 < args.minimum <= PERCENT:
        print(f"--min 必须在 (0, 100] 之间，收到 {args.minimum}", file=sys.stderr)
        return EXIT_USAGE
    if args.min_lines < 0:
        print(f"--min-lines 不能为负，收到 {args.min_lines}", file=sys.stderr)
        return EXIT_USAGE

    result, problems = check(
        base=args.base,
        coverage_path=args.coverage_json,
        minimum=args.minimum,
        min_lines=args.min_lines,
    )
    for problem in problems:
        print(f"FAIL  {problem}")
    if problems:
        return EXIT_VIOLATION
    print(
        f"改动行覆盖率：{result.ratio:.2f}%"
        f"（可执行改动行 {result.executable}，覆盖 {result.covered}）"
    )
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
