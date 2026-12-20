"""卡 9-20：`scripts/seasonality_report.py` —— 编排（逐品种 / 失败不阻断 / 输出 / 退出码）。"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

from scripts import seasonality_report as script
from structure_sentinel.services import DataSourceError
from structure_sentinel.services.commodity_universe import DailyPoint

NOW = datetime(2026, 12, 20, 5, 0, 0, tzinfo=timezone.utc)
STAMP = "2026-12-20T05:00:00Z"
MONTH_POINTS = 13
BARS_SENTINEL = 24
TWO_SYMBOLS = 2
MONTHS_IN_YEAR = 12


def _monthly_points() -> tuple[DailyPoint, ...]:
    """2025-01 .. 2026-01 每月末一个点（13 个点 → 12 个月收益）。"""
    return tuple(
        DailyPoint(
            date=f"{2025 + index // 12}-{index % 12 + 1:02d}-28",
            close=100.0 + index,
            volume=1.0,
            open_interest=None,
        )
        for index in range(MONTH_POINTS)
    )


def _fetch(code: str, bars: int) -> tuple[DailyPoint, ...]:
    return _monthly_points()


def test_main_renders_continuous_labels(capsys: pytest.CaptureFixture[str]) -> None:
    seen: list[tuple[str, int]] = []

    def fetch(code: str, bars: int) -> tuple[DailyPoint, ...]:
        seen.append((code, bars))
        return _monthly_points()

    code = script.main([], fetch=fetch, clock=lambda: NOW)
    out = capsys.readouterr().out
    assert code == script.EXIT_OK
    assert seen == [("RB", script.DEFAULT_BARS), ("M", script.DEFAULT_BARS)]
    assert out.startswith("# 商品季节性（月份效应） · 2026-12-20\n")
    assert f"- 生成时间（UTC）：{NOW.strftime('%Y-%m-%dT%H:%M:%SZ')}" in out
    assert f"## RB0（{MONTH_POINTS} 根）" in out
    assert f"## M0（{MONTH_POINTS} 根）" in out
    assert "| 月 | 样本 | 平均收益% | 胜率% | 中位数% |" in out
    assert "## 口径与免责" in out


def test_main_passes_bars_through() -> None:
    seen: list[int] = []

    def fetch(code: str, bars: int) -> tuple[DailyPoint, ...]:
        seen.append(bars)
        return _monthly_points()

    script.main(["--bars", str(BARS_SENTINEL)], fetch=fetch, clock=lambda: NOW)
    assert seen == [BARS_SENTINEL, BARS_SENTINEL]


def test_main_normalizes_symbols(capsys: pytest.CaptureFixture[str]) -> None:
    seen: list[str] = []

    def fetch(code: str, bars: int) -> tuple[DailyPoint, ...]:
        seen.append(code)
        return _monthly_points()

    code = script.main(["--symbols", " rb , m "], fetch=fetch, clock=lambda: NOW)
    out = capsys.readouterr().out
    assert code == script.EXIT_OK
    assert seen == ["RB", "M"]
    assert "## RB0" in out and "## M0" in out


def test_main_single_failure_does_not_block(
    capsys: pytest.CaptureFixture[str],
) -> None:
    def fetch(code: str, bars: int) -> tuple[DailyPoint, ...]:
        if code == "M":
            raise DataSourceError("boom")
        return _monthly_points()

    code = script.main([], fetch=fetch, clock=lambda: NOW)
    out = capsys.readouterr().out
    assert code == script.EXIT_OK
    assert "## M0（取数失败）" in out
    assert "- 错误：DataSourceError: boom" in out
    assert "## RB0" in out


def test_main_all_failed_returns_exit_1(capsys: pytest.CaptureFixture[str]) -> None:
    def fetch(code: str, bars: int) -> tuple[DailyPoint, ...]:
        raise DataSourceError("down")

    code = script.main([], fetch=fetch, clock=lambda: NOW)
    out = capsys.readouterr().out
    assert code == script.EXIT_ALL_FAILED
    assert out.count("（取数失败）") == TWO_SYMBOLS


def test_main_out_writes_json_only(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "nested" / "seasonality.json"
    code = script.main(["--out", str(target)], fetch=_fetch, clock=lambda: NOW)
    assert code == script.EXIT_OK
    assert capsys.readouterr().out == ""
    payload = json.loads(target.read_text(encoding="utf-8"))
    assert payload["generated_at"] == STAMP
    assert [item["symbol"] for item in payload["symbols"]] == ["RB0", "M0"]
    assert len(payload["symbols"][0]["months"]) == MONTHS_IN_YEAR


def test_main_json_stdout(capsys: pytest.CaptureFixture[str]) -> None:
    code = script.main(["--json"], fetch=_fetch, clock=lambda: NOW)
    payload = json.loads(capsys.readouterr().out)
    assert code == script.EXIT_OK
    assert payload["symbols"][0]["bars"] == MONTH_POINTS


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["--bars", "1"], "--bars 必须 ≥ 2"),
        (["--symbols", " , "], "--symbols 不能为空"),
    ],
)
def test_main_rejects_bad_args(
    argv: list[str], message: str, capsys: pytest.CaptureFixture[str]
) -> None:
    code = script.main(argv, fetch=_fetch, clock=lambda: NOW)
    captured = capsys.readouterr()
    assert code == script.EXIT_INPUT_ERROR
    assert captured.err.strip() == message
    assert captured.out == ""


def test_main_uses_sys_argv_when_argv_missing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "argv", ["seasonality_report.py", "--symbols", "RB"])
    code = script.main(None, fetch=_fetch, clock=lambda: NOW)
    assert code == script.EXIT_OK
    assert "## RB0" in capsys.readouterr().out


def test_parse_defaults() -> None:
    args = script._parse([])
    assert args.symbols == script.DEFAULT_SYMBOLS
    assert args.bars == script.DEFAULT_BARS
    assert args.out is None
    assert args.json is False
