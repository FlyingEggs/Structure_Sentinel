"""卡 8-17：ETF 份额快照 CLI（注入假 HTML：多票 / 失败继续 / 跨日净流入 / 退出码）。"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path

import pytest

from scripts import snapshot_etf_shares as cli
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.stockanalysis import parse_etf_page

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "stockanalysis_spy.html"
HTML = FIXTURE.read_text(encoding="utf-8")
FACTS = parse_etf_page(HTML)
DAY1 = "2026-12-17"
DAY2 = "2026-12-18"
TWO_DAYS = 2


class _Pages:
    """按 ``/etf/<ticker>/`` 片段返回固定 HTML；未知 ticker 抛 404 式错误。"""

    def __init__(self, pages: Mapping[str, str]) -> None:
        self._pages = pages
        self.calls: list[str] = []

    def get_text(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> str:
        self.calls.append(url)
        for ticker, html in self._pages.items():
            if f"/etf/{ticker}/" in url:
                return html
        raise DataSourceError(f"HTTP 404：{url}")


def _run(
    monkeypatch: pytest.MonkeyPatch,
    pages: Mapping[str, str],
    argv: list[str],
) -> _Pages:
    transport = _Pages(pages)
    monkeypatch.setattr(cli, "_text_transport", lambda: transport)
    cli.main(argv)
    return transport


def test_cli_writes_two_tickers_and_prints_summary(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """默认多票：各写一个 jsonl，摘要逐行（首日 flow=None）。"""
    _run(
        monkeypatch,
        {"spy": HTML, "qqq": HTML},
        ["--tickers", "SPY,QQQ", "--day", DAY1, "--out-dir", str(tmp_path)],
    )

    out = capsys.readouterr().out.splitlines()
    assert out == [
        f"ticker=SPY day={DAY1} shares_est={FACTS.shares_est:.2f} flow_usd_est=None",
        f"ticker=QQQ day={DAY1} shares_est={FACTS.shares_est:.2f} flow_usd_est=None",
    ]
    for ticker in ("SPY", "QQQ"):
        lines = (tmp_path / f"{ticker}.jsonl").read_text(encoding="utf-8").splitlines()
        assert len(lines) == 1
        record = json.loads(lines[0])
        assert record["date"] == DAY1
        assert record["shares_out_text"] == "1.03B"


def test_cli_single_failure_continues(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """一票 404 → 该行 ERROR，其余照写，exit 0。"""
    transport = _Pages({"spy": HTML})
    monkeypatch.setattr(cli, "_text_transport", lambda: transport)

    code = cli.main(["--tickers", "SPY,QQQ", "--day", DAY1, "--out-dir", str(tmp_path)])

    assert code == cli.EXIT_OK
    out = capsys.readouterr().out
    assert "ticker=SPY" in out
    assert "ticker=QQQ ERROR:" in out
    assert (tmp_path / "SPY.jsonl").exists()
    assert not (tmp_path / "QQQ.jsonl").exists()


def test_cli_all_failures_exit_two(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """全部失败 → exit 2，不写文件。"""
    transport = _Pages({})
    monkeypatch.setattr(cli, "_text_transport", lambda: transport)

    code = cli.main(["--tickers", "SPY", "--day", DAY1, "--out-dir", str(tmp_path)])

    assert code == cli.EXIT_INPUT_ERROR
    assert "ticker=SPY ERROR:" in capsys.readouterr().out
    assert not (tmp_path / "SPY.jsonl").exists()


def test_cli_second_day_reports_flow(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """第二日：份额变化 × 价格 → 摘要里出现 flow_usd_est 数值。"""
    html2 = HTML.replace("$716.07B", "$732.00B")
    facts2 = parse_etf_page(html2)
    expected_flow = (facts2.shares_est - FACTS.shares_est) * facts2.price
    _run(
        monkeypatch,
        {"spy": HTML},
        ["--tickers", "SPY", "--day", DAY1, "--out-dir", str(tmp_path)],
    )
    capsys.readouterr()
    _run(
        monkeypatch,
        {"spy": html2},
        ["--tickers", "SPY", "--day", DAY2, "--out-dir", str(tmp_path)],
    )

    out = capsys.readouterr().out
    assert f"flow_usd_est={expected_flow:.2f}" in out
    assert (
        len((tmp_path / "SPY.jsonl").read_text(encoding="utf-8").splitlines())
        == TWO_DAYS
    )


def test_cli_bad_day_exits_two(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """--day 非日期 → exit 2（不触网）。"""

    def _boom() -> object:
        raise AssertionError("参数错不应构造传输")

    monkeypatch.setattr(cli, "_text_transport", _boom)

    code = cli.main(["--day", "not-a-date", "--out-dir", str(tmp_path)])

    assert code == cli.EXIT_INPUT_ERROR
    assert "--day 不是合法日期" in capsys.readouterr().err


def test_cli_empty_tickers_exits_two(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """--tickers 为空 → exit 2。"""
    monkeypatch.setattr(cli, "_text_transport", _Pages)

    code = cli.main(["--tickers", " , ", "--day", DAY1, "--out-dir", str(tmp_path)])

    assert code == cli.EXIT_INPUT_ERROR
    assert "--tickers 为空" in capsys.readouterr().err


def test_cli_base_url_override_is_used(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """--base-url 覆盖页面 URL 模板（ticker 小写进 URL）。"""
    seen: list[str] = []

    class _Any:
        def get_text(
            self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
        ) -> str:
            seen.append(url)
            return HTML

    monkeypatch.setattr(cli, "_text_transport", _Any)

    code = cli.main(
        [
            "--tickers",
            "SPY",
            "--day",
            DAY1,
            "--out-dir",
            str(tmp_path),
            "--base-url",
            "https://sa.local/etf/{ticker}.html",
        ]
    )

    assert code == cli.EXIT_OK
    assert seen == ["https://sa.local/etf/spy.html"]
