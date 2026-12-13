"""逐文件覆盖率守卫（卡 6a）：全局阈值救不了的模块，用这条兜住。

为什么需要它：`--cov-fail-under` 只看**总量**。一个 5 行的新模块 0% 覆盖，
全局只掉 0.1pp，仍然全绿——`api/__main__.py` 就这样长期 0% 覆盖。

判定规则：
- 只统计 `num_statements > 0` 的文件（纯 `__init__`/纯类型文件不参与）；
- 每个文件覆盖率必须 ≥ ``--min``；
- 例外必须进 ``ALLOWLIST`` 并写理由（缺理由直接判脚本自身错误）。

用法：
    uv run pytest --cov=src --cov-report=json     # 产出 coverage.json
    uv run python scripts/coverage_guard.py --min 90
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_COVERAGE = ROOT / "coverage.json"
DEFAULT_MIN = 90.0
PERCENT = 100.0
EXIT_OK = 0
EXIT_VIOLATION = 1
EXIT_USAGE = 2

# 文件 → 理由。理由为空视为配置错误（不允许"悄悄豁免"）。
ALLOWLIST: dict[str, str] = {
    "src/structure_sentinel/api/__main__.py": (
        "`python -m structure_sentinel` 入口，只有一行 main() 调用；"
        "真实行为由 cli.main 的覆盖承担（见 tests/test_cli.py）"
    ),
}


@dataclass(frozen=True, slots=True)
class FileCoverage:
    """单个文件的覆盖率摘要（只保留判定需要的两个数）。"""

    path: str
    statements: int
    percent: float


def load_coverage(path: Path) -> tuple[FileCoverage, ...]:
    """读 ``coverage.json``（pytest-cov 产物）→ 逐文件摘要。"""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise SystemExit(
            f"找不到覆盖率文件：{path}（先跑 pytest --cov-report=json）"
        ) from exc
    except json.JSONDecodeError as exc:
        raise SystemExit(f"覆盖率文件不是合法 JSON：{path}：{exc}") from exc
    files = payload.get("files")
    if not isinstance(files, Mapping):
        raise SystemExit(f"覆盖率文件缺少 files 段：{path}")
    return tuple(_file_coverage(name, entry) for name, entry in sorted(files.items()))


def _file_coverage(name: str, entry: Any) -> FileCoverage:
    summary = entry.get("summary") if isinstance(entry, Mapping) else None
    if not isinstance(summary, Mapping):
        raise SystemExit(f"覆盖率文件条目缺少 summary：{name}")
    statements = summary.get("num_statements")
    percent = summary.get("percent_covered")
    if not isinstance(statements, int) or not isinstance(percent, (int, float)):
        raise SystemExit(f"覆盖率文件条目字段类型不对：{name}")
    return FileCoverage(
        path=_normalize(name), statements=statements, percent=float(percent)
    )


def _normalize(name: str) -> str:
    """Windows 下 coverage.json 用反斜杠；统一成 ``/`` 便于比较。"""
    return name.replace("\\", "/")


def violations(
    files: tuple[FileCoverage, ...],
    *,
    minimum: float,
    allowlist: Mapping[str, str] = ALLOWLIST,
) -> tuple[str, ...]:
    """返回所有低于阈值的文件说明（空元组 = 通过）。"""
    problems: list[str] = []
    for item in files:
        if item.statements <= 0:
            continue
        if item.path in allowlist:
            if not allowlist[item.path].strip():
                problems.append(f"{item.path} 在 allowlist 里但没有写理由（配置错误）")
            continue
        if item.percent < minimum:
            problems.append(
                f"{item.path} 覆盖率 {item.percent:.2f}% < {minimum:.0f}%"
                f"（{item.statements} 条可执行语句）"
            )
    return tuple(problems)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="逐文件覆盖率守卫")
    parser.add_argument("--coverage-json", type=Path, default=DEFAULT_COVERAGE)
    parser.add_argument("--min", dest="minimum", type=float, default=DEFAULT_MIN)
    parser.add_argument("--list", action="store_true", help="打印所有文件覆盖率后退出")
    args = parser.parse_args(argv)

    if not 0.0 < args.minimum <= PERCENT:
        print(f"--min 必须在 (0, 100] 之间，收到 {args.minimum}", file=sys.stderr)
        return EXIT_USAGE

    files = load_coverage(args.coverage_json)
    if args.list:
        for item in files:
            print(f"{item.percent:6.2f}%  {item.statements:4d}  {item.path}")
        return EXIT_OK

    problems = violations(files, minimum=args.minimum)
    for problem in problems:
        print(f"FAIL  {problem}")
    if problems:
        print(f"逐文件覆盖率守卫：{len(problems)} 个文件低于 {args.minimum:.0f}%")
        return EXIT_VIOLATION
    checked = sum(
        1 for item in files if item.statements > 0 and item.path not in ALLOWLIST
    )
    print(f"逐文件覆盖率守卫：{checked} 个文件全部 ≥ {args.minimum:.0f}%")
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
