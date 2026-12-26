"""卡 9-14：`scripts/daily_report.py` —— 编排（子进程扫描 + 波段取数 + 输出 / 退出码）。"""

from __future__ import annotations

import json
import subprocess
import sys
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path

import pytest

from scripts import daily_report as report
from structure_sentinel.models.contracts import PriceBar
from structure_sentinel.services import DataSourceError
from structure_sentinel.services.adapters import get_params
from structure_sentinel.services.adapters.binance_spot import SPOT_INSTRUMENTS
from structure_sentinel.services.adapters.us_stock import US_INSTRUMENTS

NOW = datetime(2026, 12, 20, 2, 56, 2, tzinfo=timezone.utc)
STAMP = "2026-12-20T02:56:02Z"
TITLE = "每日分析与策略日报 · 2026-12-20"
SCAN_CALLS = 2
CRYPTO_UNIVERSE = 10
US_UNIVERSE = 10
CRYPTO_ROWS = [
    {
        "rank": 1,
        "symbol": "BTCUSDT",
        "decision": "NO_TRADE",
        "direction": "NONE",
        "no_trade_reason": "L5_ODDS_BELOW_THRESHOLD",
        "market_cap_usd": 932.45e9,
    }
]
US_ROWS = [
    {
        "rank": 13,
        "symbol": "LLY",
        "decision": "TRADE",
        "direction": "SHORT",
        "odds": "5.236",
        "reward_risk": "1.77",
    },
    {
        "rank": 7,
        "symbol": "SPCX",
        "decision": "ERROR",
        "error": "bars: 只有 132 根日线",
    },
]


def bars(count: int = 12) -> tuple[PriceBar, ...]:
    return tuple(
        PriceBar(close=100.0 + i, volume=100.0, high=101.0 + i, low=99.0 + i)
        for i in range(count)
    )


def ok_fetch(symbol: str, count: int) -> tuple[PriceBar, ...]:
    return bars()


def _fetchers(
    crypto: report.SwingFetcher = ok_fetch,
    us: report.SwingFetcher = ok_fetch,
    futures: report.SwingFetcher = ok_fetch,
) -> dict[str, report.SwingFetcher]:
    return {
        report.GROUP_CRYPTO: crypto,
        report.GROUP_US: us,
        report.GROUP_FUTURES: futures,
    }


def _runner(
    calls: list[tuple[str, ...]],
    *,
    spot: list[dict[str, object]] | None = None,
    us: list[dict[str, object]] | None = None,
) -> report.ScanRunner:
    def run(command: Sequence[str]) -> report.ScanOutcome:
        argv = tuple(command)
        calls.append(argv)
        rows = spot if Path(argv[0]).name == "scan_spot_market.py" else us
        return report.ScanOutcome(exit_code=0, stdout=json.dumps(rows or []))

    return run


# ------------------------------------------------------------------------ main()


def test_main_markdown_and_scan_commands(capsys: pytest.CaptureFixture[str]) -> None:
    calls: list[tuple[str, ...]] = []
    code = report.main(
        [],
        runner=_runner(calls, spot=CRYPTO_ROWS, us=US_ROWS),
        fetchers=_fetchers(),
        clock=lambda: NOW,
    )
    out = capsys.readouterr().out
    assert code == report.EXIT_OK
    assert len(calls) == SCAN_CALLS
    spot, us = calls
    assert Path(spot[0]).name == "scan_spot_market.py"
    assert spot[1:] == ("--top", "10", "--sleep", "0.4", "--json")
    assert Path(us[0]).name == "scan_us_market.py"
    assert us[1:] == ("--top", "20", "--sleep", "0.4", "--verify", "off", "--json")
    assert out.startswith(f"# {TITLE}\n")
    assert "- 生成时间（UTC）：2026-12-20T02:56:02Z" in out
    assert "### 1) 加密 Top-10（CoinLore 市值 → Binance 现货）" in out
    assert "### 2) 美股 Top-20（东财市值榜 → 日线）" in out
    assert "- scanned=1 ok=1 error=0 trade=0" in out
    assert "- scanned=2 ok=1 error=1 trade=1" in out
    assert "| 13 | LLY | TRADE | SHORT | - | 5.236 | 1.77 | - | - |" in out
    assert "## 二、日线波段 setup（卡 9-15）" in out
    assert out.count("| CRYPTO |") == len(report.CRYPTO_PAIRS)
    assert out.count("| US_STOCK |") == len(report.US_SYMBOLS)
    assert out.count("| FUTURES |") == len(report.FUTURES_SYMBOLS)
    assert "## 三、缺口与免责" in out
    for note in report.DISCLAIMER_LINES:
        assert f"- {note}" in out
    assert out.endswith("\n")


def test_main_json_output_with_custom_top(capsys: pytest.CaptureFixture[str]) -> None:
    calls: list[tuple[str, ...]] = []
    code = report.main(
        ["--json", "--crypto-top", "5", "--us-top", "7", "--sleep", "1.5"],
        runner=_runner(calls, spot=CRYPTO_ROWS, us=US_ROWS),
        fetchers=_fetchers(),
        clock=lambda: NOW,
    )
    payload = json.loads(capsys.readouterr().out)
    assert code == report.EXIT_OK
    assert calls[0][1:] == ("--top", "5", "--sleep", "1.5", "--json")
    assert calls[1][1:] == ("--top", "7", "--sleep", "1.5", "--verify", "off", "--json")
    assert payload["meta"] == {"title": TITLE, "generated_at": STAMP}
    assert [section["title"] for section in payload["sections"]] == [
        "加密 Top-5（CoinLore 市值 → Binance 现货）",
        "美股 Top-7（东财市值榜 → 日线）",
    ]
    assert len(payload["swing"]) == (
        len(report.CRYPTO_PAIRS) + len(report.US_SYMBOLS) + len(report.FUTURES_SYMBOLS)
    )
    assert payload["notes"] == list(report.DISCLAIMER_LINES)


def test_main_writes_out_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "nested" / "report.md"
    code = report.main(
        ["--out", str(target)],
        runner=_runner([], spot=CRYPTO_ROWS, us=US_ROWS),
        fetchers=_fetchers(),
        clock=lambda: NOW,
    )
    assert code == report.EXIT_OK
    assert capsys.readouterr().out == ""
    text = target.read_text(encoding="utf-8")
    assert text.startswith(f"# {TITLE}\n")
    assert text.endswith("\n")
    assert "\r\n" not in text


def test_main_writes_json_out_file(tmp_path: Path) -> None:
    target = tmp_path / "report.json"
    code = report.main(
        ["--json", "--out", str(target)],
        runner=_runner([], spot=CRYPTO_ROWS, us=US_ROWS),
        fetchers=_fetchers(),
        clock=lambda: NOW,
    )
    assert code == report.EXIT_OK
    payload = json.loads(target.read_text(encoding="utf-8"))
    assert payload["meta"]["generated_at"] == STAMP


def test_main_uses_sys_argv_when_argv_missing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "argv", ["daily_report.py", "--json"])
    code = report.main(
        None,
        runner=_runner([], spot=CRYPTO_ROWS, us=US_ROWS),
        fetchers=_fetchers(),
        clock=lambda: NOW,
    )
    payload = json.loads(capsys.readouterr().out)
    assert code == report.EXIT_OK
    assert payload["meta"]["generated_at"] == STAMP


# ------------------------------------------------------------------ 失败不阻断 / 退出码


def test_scan_exit_code_becomes_section_error(
    capsys: pytest.CaptureFixture[str],
) -> None:
    def runner(command: Sequence[str]) -> report.ScanOutcome:
        if Path(command[0]).name == "scan_spot_market.py":
            return report.ScanOutcome(exit_code=1, stdout="")
        return report.ScanOutcome(exit_code=0, stdout=json.dumps(US_ROWS))

    code = report.main([], runner=runner, fetchers=_fetchers(), clock=lambda: NOW)
    out = capsys.readouterr().out
    assert code == report.EXIT_OK  # 美股段还活着
    assert "- 本段失败：exit=1" in out


@pytest.mark.parametrize(
    ("stdout", "needle"),
    [
        ("not json", "- 本段失败：JSONDecodeError"),
        (
            "{}",
            "- 本段失败：SnapshotValidationError: daily_report.payload: "
            "扫描输出必须是 JSON 数组",
        ),
    ],
)
def test_scan_unparsable_output_becomes_section_error(
    stdout: str, needle: str, capsys: pytest.CaptureFixture[str]
) -> None:
    def runner(command: Sequence[str]) -> report.ScanOutcome:
        return report.ScanOutcome(exit_code=0, stdout=stdout)

    code = report.main([], runner=runner, fetchers=_fetchers(), clock=lambda: NOW)
    out = capsys.readouterr().out
    assert code == report.EXIT_OK  # 波段段仍有可用行
    assert out.count(needle) == SCAN_CALLS  # 两段都失败


@pytest.mark.parametrize(
    "error",
    [OSError("no python"), subprocess.TimeoutExpired(cmd="scan", timeout=600)],
)
def test_runner_failure_becomes_section_error(
    error: Exception, capsys: pytest.CaptureFixture[str]
) -> None:
    def runner(command: Sequence[str]) -> report.ScanOutcome:
        raise error

    code = report.main([], runner=runner, fetchers=_fetchers(), clock=lambda: NOW)
    out = capsys.readouterr().out
    assert code == report.EXIT_OK
    assert out.count(f"- 本段失败：{type(error).__name__}") == SCAN_CALLS


def test_all_failed_returns_exit_1(capsys: pytest.CaptureFixture[str]) -> None:
    def failing_fetch(symbol: str, count: int) -> tuple[PriceBar, ...]:
        raise DataSourceError("down")

    def runner(command: Sequence[str]) -> report.ScanOutcome:
        return report.ScanOutcome(exit_code=2, stdout="")

    code = report.main(
        [],
        runner=runner,
        fetchers=_fetchers(
            crypto=failing_fetch, us=failing_fetch, futures=failing_fetch
        ),
        clock=lambda: NOW,
    )
    out = capsys.readouterr().out
    assert code == report.EXIT_ALL_FAILED
    assert out.startswith(f"# {TITLE}")  # 报告仍照写
    assert "DataSourceError: down" in out


def test_single_symbol_failure_does_not_block(
    capsys: pytest.CaptureFixture[str],
) -> None:
    def flaky(symbol: str, count: int) -> tuple[PriceBar, ...]:
        if symbol == report.CRYPTO_PAIRS[0]:
            raise DataSourceError("boom")
        return bars()

    code = report.main(
        [],
        runner=_runner([], spot=CRYPTO_ROWS, us=US_ROWS),
        fetchers=_fetchers(crypto=flaky),
        clock=lambda: NOW,
    )
    out = capsys.readouterr().out
    assert code == report.EXIT_OK
    assert f"| CRYPTO | {report.CRYPTO_PAIRS[0]} | 0 |" in out
    assert "DataSourceError: boom" in out
    assert out.count("| CRYPTO |") == len(report.CRYPTO_PAIRS)


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["--crypto-top", "0"], "--crypto-top 必须 ≥ 1"),
        (["--us-top", "0"], "--us-top 必须 ≥ 1"),
        (["--swing-bars", "0"], "--swing-bars 必须 ≥ 1"),
        (["--sleep", "-1"], "--sleep 不能为负"),
    ],
)
def test_validate_rejects_bad_numbers(
    argv: list[str], message: str, capsys: pytest.CaptureFixture[str]
) -> None:
    code = report.main(
        argv, runner=_runner([]), fetchers=_fetchers(), clock=lambda: NOW
    )
    captured = capsys.readouterr()
    assert code == report.EXIT_INPUT_ERROR
    assert captured.err.strip() == message
    assert captured.out == ""


# --------------------------------------------------------------------- 口径 / 工具


def test_scan_args_appends_json_last() -> None:
    assert report._scan_args(Path("x.py"), 5, 0.5) == (
        "x.py",
        "--top",
        "5",
        "--sleep",
        "0.5",
        "--json",
    )
    assert report._scan_args(Path("x.py"), 20, 0.4, ("--verify", "off")) == (
        "x.py",
        "--top",
        "20",
        "--sleep",
        "0.4",
        "--verify",
        "off",
        "--json",
    )


def test_run_scan_invokes_subprocess_with_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: dict[str, object] = {}

    def fake_run(
        command: list[str], **kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        seen["command"] = command
        seen["cwd"] = kwargs["cwd"]
        seen["timeout"] = kwargs["timeout"]
        env = kwargs["env"]
        assert isinstance(env, dict)
        seen["encoding"] = env["PYTHONIOENCODING"]
        return subprocess.CompletedProcess(command, 0, stdout="[]", stderr="")

    monkeypatch.setattr(report.subprocess, "run", fake_run)
    outcome = report.run_scan(("scan.py", "--json"))
    assert outcome == report.ScanOutcome(exit_code=0, stdout="[]")
    assert seen["command"] == [sys.executable, "scan.py", "--json"]
    assert seen["cwd"] == report.ROOT
    assert seen["timeout"] == report.SCAN_TIMEOUT_S
    assert seen["encoding"] == "utf-8"  # 管道下必须强制 UTF-8（否则中文报错文案乱码）


def test_crypto_universe_matches_registry() -> None:
    """加密 10 个 = btc/eth + 8 个现货代币（与注册表逐字一致，防漂移）。"""
    expected = {get_params("btc").symbol, get_params("eth").symbol} | {
        params.symbol for params in SPOT_INSTRUMENTS.values()
    }
    assert set(report.CRYPTO_PAIRS) == expected
    assert len(report.CRYPTO_PAIRS) == CRYPTO_UNIVERSE


def test_us_universe_covers_baseline_us_instruments() -> None:
    """9-14 日报的美股 universe 是固定小样本（10 只）：仍须覆盖基线 4 只，但**不再**全量覆盖注册表。

    卡 9-36 把注册表扩到 90（美股 50）后，`US_INSTRUMENTS <= US_SYMBOLS` 这条不变式按设计失效
    （日报 universe 不在 9-36 范围内，见卡 9-36 §8「待补/已知限制」）。
    """
    baseline = {"NVDA", "MSFT", "GOOGL", "TSLA"}
    assert baseline <= set(report.US_SYMBOLS)
    assert baseline <= {params.symbol for params in US_INSTRUMENTS.values()}
    assert len(report.US_SYMBOLS) == US_UNIVERSE


def test_futures_universe_matches_registry() -> None:
    expected = {get_params("rebar").symbol, get_params("soybean_meal").symbol}
    assert set(report.FUTURES_SYMBOLS) == expected


def test_default_fetchers_wire_three_groups() -> None:
    assert {
        report.GROUP_CRYPTO: report.crypto_daily,
        report.GROUP_US: report.us_daily,
        report.GROUP_FUTURES: report.futures_daily,
    } == report.DEFAULT_FETCHERS
