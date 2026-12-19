"""卡 8-15b：回填 CLI（注入假传输：窗口、跳过、幂等、dry-run、退出码）。"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest

from scripts import backfill_iv_history as cli
from structure_sentinel.services.sources import DataSourceError

QUERY_DATE = re.compile(r"date='(\d{4}-\d{2}-\d{2})'")
QUERY_SYMBOL = re.compile(r"act_symbol='([^']+)'")
TWO_SYMBOLS = 2


class _Dolt:
    """假 DoltHub：按 SQL 里的 symbol/date 回答；记录调用。"""

    def __init__(self, handler: Callable[[str, str], Any] | None = None) -> None:
        self._handler = handler
        self.calls: list[tuple[str, str]] = []

    def get_json(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Mapping[str, Any]:
        query = params["q"]
        symbol = QUERY_SYMBOL.search(query)
        day = QUERY_DATE.search(query)
        assert symbol is not None and day is not None
        self.calls.append((symbol.group(1), day.group(1)))
        rows = (
            []
            if self._handler is None
            else self._handler(symbol.group(1), day.group(1))
        )
        return {"query_execution_status": "Success", "rows": rows}


def _atm_row(day_text: str) -> dict[str, Any]:
    """给该日造一行「30 天后到期、delta=0.5、vol=0.5」的 call。"""
    day = date.fromisoformat(day_text)
    return {
        "expiration": (day + timedelta(days=30)).isoformat(),
        "strike": "140.00",
        "vol": "0.5000",
        "delta": "0.5000",
    }


def _run(monkeypatch: pytest.MonkeyPatch, transport: object, argv: list[str]) -> int:
    monkeypatch.setattr(cli, "_transport", lambda: transport)
    return cli.main(argv)


def test_cli_writes_history_and_prints_summary(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """2026-12-18（周五）往前 3 个工作日：17/18 有数据、16 无候选 → 只写两天 + 摘要逐字。"""
    transport = _Dolt(lambda _s, day: [_atm_row(day)] if day != "2026-12-16" else [])

    code = _run(
        monkeypatch,
        transport,
        [
            "--symbol",
            "nvda",
            "--days",
            "3",
            "--end",
            "2026-12-18",
            "--out-dir",
            str(tmp_path),
            "--sleep",
            "0",
        ],
    )

    assert code == cli.EXIT_OK
    assert capsys.readouterr().out == (
        "symbol=NVDA days=3 picked=2 skipped=1 added=2 dup=0 "
        "first=2026-12-17 last=2026-12-18\n"
    )
    assert (tmp_path / "NVDA.jsonl").read_text(encoding="utf-8").splitlines() == [
        '{"date": "2026-12-17", "iv30": 50.0, "src": "dolthub_atm30_approx"}',
        '{"date": "2026-12-18", "iv30": 50.0, "src": "dolthub_atm30_approx"}',
    ]


def test_cli_keeps_existing_live_values(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """已存在的日期不覆盖（live 值优先）→ dup 计数。"""
    path = tmp_path / "NVDA.jsonl"
    path.write_text('{"date": "2026-12-17", "iv30": 50.497}\n', encoding="utf-8")
    transport = _Dolt(lambda _s, day: [_atm_row(day)])

    code = _run(
        monkeypatch,
        transport,
        [
            "--symbol",
            "NVDA",
            "--days",
            "2",
            "--end",
            "2026-12-18",
            "--out-dir",
            str(tmp_path),
            "--sleep",
            "0",
        ],
    )

    assert code == cli.EXIT_OK
    assert "added=1 dup=1" in capsys.readouterr().out
    assert path.read_text(encoding="utf-8").splitlines()[0] == (
        '{"date": "2026-12-17", "iv30": 50.497}'
    )


def test_cli_dry_run_does_not_write(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """--dry-run：查但不落盘。"""
    transport = _Dolt(lambda _s, day: [_atm_row(day)])

    code = _run(
        monkeypatch,
        transport,
        [
            "--symbol",
            "NVDA",
            "--days",
            "2",
            "--end",
            "2026-12-18",
            "--out-dir",
            str(tmp_path),
            "--sleep",
            "0",
            "--dry-run",
        ],
    )

    assert code == cli.EXIT_OK
    assert "added=2 dup=0" in capsys.readouterr().out
    assert not (tmp_path / "NVDA.jsonl").exists()


def test_cli_skips_weekends(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """窗口内周末不算（2026-12-20 周日往前 3 天 → 只剩 18 号 1 个工作日）。"""
    transport = _Dolt(lambda _s, day: [_atm_row(day)])

    _run(
        monkeypatch,
        transport,
        [
            "--symbol",
            "NVDA",
            "--days",
            "3",
            "--end",
            "2026-12-20",
            "--out-dir",
            str(tmp_path),
            "--sleep",
            "0",
        ],
    )

    assert [call[1] for call in transport.calls] == ["2026-12-18"]
    assert "days=1 picked=1" in capsys.readouterr().out


def test_cli_all_failures_exit_two(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """全部日期取不到 → picked=0、退出码 2、不创建文件。"""

    def _boom(_symbol: str, _day: str) -> Any:
        raise DataSourceError("dolthub 查询失败：deadline")

    code = _run(
        monkeypatch,
        _Dolt(_boom),
        [
            "--symbol",
            "NVDA",
            "--days",
            "2",
            "--end",
            "2026-12-18",
            "--out-dir",
            str(tmp_path),
            "--sleep",
            "0",
        ],
    )

    assert code == cli.EXIT_INPUT_ERROR
    assert "picked=0 skipped=2" in capsys.readouterr().out
    assert not (tmp_path / "NVDA.jsonl").exists()


def test_cli_comma_separated_symbols_are_supported(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """``--symbol nvda,msft`` → 两个 symbol 各一行摘要 + 两个文件。"""
    transport = _Dolt(lambda _s, day: [_atm_row(day)])

    code = _run(
        monkeypatch,
        transport,
        [
            "--symbol",
            "nvda,msft",
            "--days",
            "1",
            "--end",
            "2026-12-18",
            "--out-dir",
            str(tmp_path),
            "--sleep",
            "0",
        ],
    )

    assert code == cli.EXIT_OK
    assert capsys.readouterr().out.count("symbol=") == TWO_SYMBOLS
    assert (tmp_path / "NVDA.jsonl").exists()
    assert (tmp_path / "MSFT.jsonl").exists()


def test_cli_bad_symbol_exits_two_without_network(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """非法 symbol 在发请求前就拒（exit 2，打印原因）。"""

    def _boom() -> object:
        raise AssertionError("非法 symbol 不应构造传输")

    monkeypatch.setattr(cli, "_transport", _boom)

    code = cli.main(["--symbol", "bad symbol", "--out-dir", str(tmp_path)])

    assert code == cli.EXIT_INPUT_ERROR
    assert "symbol 不合法" in capsys.readouterr().err


@pytest.mark.parametrize(
    "argv",
    [
        ["--symbol", "NVDA", "--end", "not-a-date"],
        ["--symbol", "NVDA", "--days", "0"],
    ],
)
def test_cli_bad_arguments_exit_two(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    argv: list[str],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """--end 非日期 / --days <= 0 → exit 2。"""
    monkeypatch.setattr(cli, "_transport", _Dolt)

    code = cli.main([*argv, "--out-dir", str(tmp_path)])

    assert code == cli.EXIT_INPUT_ERROR
    assert capsys.readouterr().err


def test_cli_base_url_override_is_used(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """``--base-url`` 透传给 DoltHub 客户端。"""
    seen: list[str] = []

    class _Recorder:
        def get_json(self, url: str, **_: Any) -> Mapping[str, Any]:
            seen.append(url)
            return {"query_execution_status": "Success", "rows": []}

    monkeypatch.setattr(cli, "_transport", _Recorder)

    cli.main(
        [
            "--symbol",
            "NVDA",
            "--days",
            "1",
            "--end",
            "2026-12-18",
            "--out-dir",
            str(tmp_path),
            "--sleep",
            "0",
            "--base-url",
            "https://dolt.local/api",
        ]
    )

    assert seen == ["https://dolt.local/api"]
