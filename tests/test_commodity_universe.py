"""卡 9-19：`scripts/commodity_universe.py` —— 编排（候选循环 / 失败不阻断 / 输出 / 退出码）。"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

from scripts import commodity_universe as script
from structure_sentinel.services import DataSourceError
from structure_sentinel.services.commodity_universe import DailyPoint

NOW = datetime(2026, 12, 20, 5, 0, 0, tzinfo=timezone.utc)
BIG = 500000.0
SMALL = 1000.0
WINDOW = 20
BIG_CODES = frozenset({"RB", "M", "I"})
CANDIDATES = len(script.CANDIDATE_CODES)


def _points(oi: float, volume: float = 500000.0) -> tuple[DailyPoint, ...]:
    return tuple(
        DailyPoint(
            date=f"2026-01-{index + 1:02d}", close=10.0, volume=volume, open_interest=oi
        )
        for index in range(WINDOW)
    )


def _fetch(code: str, window: int) -> tuple[DailyPoint, ...]:
    return _points(BIG if code in BIG_CODES else SMALL)


def test_main_markdown_selected_and_rejected(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = script.main(["--sleep", "0"], fetch=_fetch, clock=lambda: NOW)
    out = capsys.readouterr().out
    assert code == script.EXIT_OK
    assert out.startswith("# 商品期货品种池 · 2026-12-20\n")
    assert f"- 生成时间（UTC）：{NOW.strftime('%Y-%m-%dT%H:%M:%SZ')}" in out
    assert "## 一、入选（3）" in out
    assert "| 1 | I | 500000 | 500000 | 10 | 2026-01-20 | 20 | - |" in out
    assert "| 2 | M | 500000 | 500000 | 10 | 2026-01-20 | 20 | - |" in out
    assert "| 3 | RB | 500000 | 500000 | 10 | 2026-01-20 | 20 | - |" in out
    assert f"## 二、淘汰（{CANDIDATES - 3}）" in out
    assert "min_oi |" in out


def test_main_writes_only_json_to_out(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "nested" / "commodities_universe.json"
    code = script.main(
        ["--out", str(target), "--sleep", "0"], fetch=_fetch, clock=lambda: NOW
    )
    assert code == script.EXIT_OK
    assert capsys.readouterr().out == ""
    payload = json.loads(target.read_text(encoding="utf-8"))
    assert [row["code"] for row in payload["selected"]] == ["I", "M", "RB"]
    assert len(payload["candidates"]) == CANDIDATES
    assert payload["generated_at"] == NOW.strftime("%Y-%m-%dT%H:%M:%SZ")


def test_main_json_stdout(capsys: pytest.CaptureFixture[str]) -> None:
    code = script.main(["--json", "--sleep", "0"], fetch=_fetch, clock=lambda: NOW)
    payload = json.loads(capsys.readouterr().out)
    assert code == script.EXIT_OK
    assert payload["filters"]["sort_by"] == "oi"


def test_main_sleeps_between_candidates() -> None:
    calls: list[float] = []
    script.main(
        ["--sleep", "0.25"], fetch=_fetch, clock=lambda: NOW, sleep=calls.append
    )
    assert calls == [0.25] * (CANDIDATES - 1)
    calls.clear()
    script.main(["--sleep", "0"], fetch=_fetch, clock=lambda: NOW, sleep=calls.append)
    assert calls == []


def test_main_single_failure_does_not_block(
    capsys: pytest.CaptureFixture[str],
) -> None:
    def fetch(code: str, window: int) -> tuple[DailyPoint, ...]:
        if code == "RB":
            raise DataSourceError("网络挂了")
        return _fetch(code, window)

    code = script.main(["--sleep", "0"], fetch=fetch, clock=lambda: NOW)
    out = capsys.readouterr().out
    assert code == script.EXIT_OK
    assert "## 一、入选（2）" in out
    assert "## 三、取数失败（1）" in out
    assert "| RB | DataSourceError: 网络挂了 |" in out


def test_main_short_sample_becomes_error_row(
    capsys: pytest.CaptureFixture[str],
) -> None:
    def fetch(code: str, window: int) -> tuple[DailyPoint, ...]:
        if code == "M":
            return _points(BIG)[:1]
        return _fetch(code, window)

    code = script.main(["--sleep", "0"], fetch=fetch, clock=lambda: NOW)
    out = capsys.readouterr().out
    assert code == script.EXIT_OK
    assert (
        "SnapshotValidationError: commodity_universe.bars: M 只有 1 根日线（需要 20）"
        in out
    )


def test_main_all_failed_returns_exit_1(capsys: pytest.CaptureFixture[str]) -> None:
    def fetch(code: str, window: int) -> tuple[DailyPoint, ...]:
        raise DataSourceError("全挂")

    code = script.main(["--sleep", "0"], fetch=fetch, clock=lambda: NOW)
    out = capsys.readouterr().out
    assert code == script.EXIT_ALL_FAILED
    assert f"## 三、取数失败（{CANDIDATES}）" in out
    assert "## 一、入选（0）" in out


def test_main_sort_volume_picks_volume_leader(
    capsys: pytest.CaptureFixture[str],
) -> None:
    def fetch(code: str, window: int) -> tuple[DailyPoint, ...]:
        if code == "RB":
            return _points(SMALL, volume=BIG)
        return _points(SMALL, volume=SMALL)

    code = script.main(
        [
            "--sort",
            "volume",
            "--min-oi",
            "0",
            "--min-volume",
            str(200000.0),
            "--sleep",
            "0",
        ],
        fetch=fetch,
        clock=lambda: NOW,
    )
    out = capsys.readouterr().out
    assert code == script.EXIT_OK
    assert "## 一、入选（1）" in out
    assert "| 1 | RB | 1000 | 500000 | 10 | 2026-01-20 | 20 | - |" in out


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["--window", "0"], "--window 必须 ≥ 1"),
        (["--top", "0"], "--top 必须 ≥ 1"),
        (["--min-oi", "-1"], "--min-oi 不能为负"),
        (["--min-volume", "-1"], "--min-volume 不能为负"),
        (["--sleep", "-1"], "--sleep 不能为负"),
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
    monkeypatch.setattr(sys, "argv", ["commodity_universe.py", "--sleep", "0"])
    code = script.main(None, fetch=_fetch, clock=lambda: NOW)
    assert code == script.EXIT_OK
    assert capsys.readouterr().out.startswith("# 商品期货品种池 · 2026-12-20")
