"""卡 9-17：`scripts/watchlist_report.py` —— 编排（逐品种十层 + 波段 + 输出 / 退出码）。"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

import pytest

from scripts import watchlist_report as w
from structure_sentinel.services import DataSourceError
from structure_sentinel.services.adapters import available_instruments

NOW = datetime(2026, 12, 20, 3, 26, 0, tzinfo=timezone.utc)
STAMP = "2026-12-20T03:26:00Z"
TITLE = "全品种十层日报 · 2026-12-20"
ENTRY = 100.0
STOP = 95.0
TARGET = 110.0
EXPECTED_RR = 2.0
EXPECTED_RISK_PCT = 5.0
EXPECTED_REWARD_PCT = 10.0
SUBSET_ROWS = 2
FakeDecider = Callable[..., w.DecisionOutcome]


def _outcome(instrument: str) -> w.DecisionOutcome:
    return w.DecisionOutcome(
        decision="TRADE",
        direction="LONG",
        entry=ENTRY,
        stop_loss=STOP,
        take_profit=TARGET,
        position_size_pct=0.08,
        leverage=2.0,
        confidence=0.72,
        gate_status="APPROVE",
        gate_reason="APPROVED",
        data_gaps=("macro",),
        notes=("l2",),
    )


def _decide_ok(instrument: str) -> w.DecisionOutcome:
    return _outcome(instrument)


def _swing_ok(asset_class: str, symbol: str, bars: int) -> tuple[str, ...]:
    return ("DONCHIAN_BREAKOUT/LONG",)


def _decide_fail(instrument: str) -> w.DecisionOutcome:
    return w.DecisionOutcome(error="DataSourceError: down")


def _swing_fail(asset_class: str, symbol: str, bars: int) -> tuple[str, ...]:
    raise DataSourceError("band down")


# ------------------------------------------------------------------ build_decider


def _record(calls: list[tuple[str, str]]) -> tuple[FakeDecider, FakeDecider]:
    def live(instrument: str, **kwargs: object) -> w.DecisionOutcome:
        calls.append(("live", instrument))
        return _outcome(instrument)

    def proxy(instrument: str, **kwargs: object) -> w.DecisionOutcome:
        calls.append(("proxy", instrument))
        return _outcome(instrument)

    return live, proxy


def test_decider_routes_crypto_without_key_to_proxy() -> None:
    calls: list[tuple[str, str]] = []
    live, proxy = _record(calls)
    decide = w.build_decider(
        api_key=None, transport=None, clock=lambda: NOW, live=live, proxy=proxy
    )
    decide("btc")
    decide("nvda")
    assert calls == [("proxy", "btc"), ("live", "nvda")]


def test_decider_routes_crypto_with_key_to_live() -> None:
    calls: list[tuple[str, str]] = []
    live, proxy = _record(calls)
    decide = w.build_decider(
        api_key="KEY", transport=None, clock=lambda: NOW, live=live, proxy=proxy
    )
    decide("btc")
    assert calls == [("live", "btc")]


# --------------------------------------------------------------------- build_row


def test_build_row_computes_risk_reward_and_keeps_gaps() -> None:
    row = w.build_row("nvda", decide=_decide_ok, swing=_swing_ok, bars=400)
    assert row.instrument == "nvda"
    assert row.asset_class == "US_STOCK"
    assert row.symbol == "NVDA"
    assert row.decision == "TRADE"
    assert row.direction == "LONG"
    assert row.entry == ENTRY
    assert row.reward_risk == pytest.approx(EXPECTED_RR)
    assert row.risk_pct == pytest.approx(EXPECTED_RISK_PCT)
    assert row.reward_pct == pytest.approx(EXPECTED_REWARD_PCT)
    assert row.data_gaps == ("macro",)
    assert row.swing_hits == ("DONCHIAN_BREAKOUT/LONG",)
    assert row.error is None


def test_build_row_keeps_error_row_and_still_records_swing() -> None:
    row = w.build_row("rebar", decide=_decide_fail, swing=_swing_ok, bars=400)
    assert row.error == "DataSourceError: down"
    assert row.decision == w.DASH
    assert row.reward_risk is None
    assert row.swing_hits == ("DONCHIAN_BREAKOUT/LONG",)


def test_build_row_swing_failure_only_empties_hits() -> None:
    row = w.build_row("msft", decide=_decide_ok, swing=_swing_fail, bars=400)
    assert row.swing_hits == ()
    assert row.error is None
    assert row.decision == "TRADE"


# -------------------------------------------------------------------------- main


def test_main_default_covers_registry_and_prints_markdown(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = w.main([], decide=_decide_ok, swing=_swing_ok, clock=lambda: NOW, env={})
    out = capsys.readouterr().out
    assert code == w.EXIT_OK
    assert out.startswith(f"# {TITLE}\n")
    assert f"- 生成时间（UTC）：{STAMP}" in out
    assert "## 一、重点候选（TRADE / NEED_CONFIRM / WAIT）" in out
    assert out.count("#### ") == len(available_instruments())
    assert "主力连续" in out


def test_main_writes_markdown_and_json_files(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    md = tmp_path / "out" / "daily.md"
    js = tmp_path / "out" / "daily.json"
    code = w.main(
        ["--out", str(md), "--out-json", str(js)],
        decide=_decide_ok,
        swing=_swing_ok,
        clock=lambda: NOW,
        env={},
    )
    assert code == w.EXIT_OK
    assert capsys.readouterr().out == ""
    assert md.read_text(encoding="utf-8").startswith(f"# {TITLE}\n")
    payload = json.loads(js.read_text(encoding="utf-8"))
    assert payload["meta"] == {"title": TITLE, "generated_at": STAMP}
    assert len(payload["instruments"]) == len(available_instruments())


def test_main_out_json_only_does_not_print(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    js = tmp_path / "daily.json"
    code = w.main(
        ["--out-json", str(js)],
        decide=_decide_ok,
        swing=_swing_ok,
        clock=lambda: NOW,
        env={},
    )
    assert code == w.EXIT_OK
    assert capsys.readouterr().out == ""
    assert js.is_file()


def test_main_instruments_subset(capsys: pytest.CaptureFixture[str]) -> None:
    code = w.main(
        ["--instruments", "nvda,rebar"],
        decide=_decide_ok,
        swing=_swing_ok,
        clock=lambda: NOW,
        env={},
    )
    out = capsys.readouterr().out
    assert code == w.EXIT_OK
    assert out.count("#### ") == SUBSET_ROWS
    assert "#### nvda（US_STOCK · NVDA）" in out
    assert "#### rebar（COMMODITY · RB）" in out


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["--instruments", "nope"], "未知品种：nope"),
        (["--instruments", ","], "--instruments 不能为空"),
        (["--swing-bars", "0"], "--swing-bars 必须 ≥ 1"),
    ],
)
def test_main_rejects_bad_input(
    argv: list[str], message: str, capsys: pytest.CaptureFixture[str]
) -> None:
    code = w.main(argv, decide=_decide_ok, swing=_swing_ok, clock=lambda: NOW, env={})
    captured = capsys.readouterr()
    assert code == w.EXIT_INPUT_ERROR
    assert message in captured.err
    assert captured.out == ""


def test_main_all_failed_returns_exit_1(capsys: pytest.CaptureFixture[str]) -> None:
    code = w.main(
        ["--instruments", "nvda,msft"],
        decide=_decide_fail,
        swing=_swing_ok,
        clock=lambda: NOW,
        env={},
    )
    assert code == w.EXIT_ALL_FAILED
    assert "DataSourceError: down" in capsys.readouterr().out


def test_main_uses_env_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, object] = {}

    def fake_build(
        *, api_key: str | None, transport: object, clock: object, **kwargs: object
    ) -> w.Decider:
        seen["api_key"] = api_key
        return _decide_ok

    monkeypatch.setattr(w, "build_decider", fake_build)
    code = w.main(
        ["--instruments", "btc"],
        clock=lambda: NOW,
        env={w.COINGLASS_KEY_ENV: "secret-key"},
        swing=_swing_ok,
    )
    assert code == w.EXIT_OK
    assert seen["api_key"] == "secret-key"


def test_main_uses_sys_argv_when_argv_missing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "argv", ["watchlist_report.py", "--instruments", "msft"])
    code = w.main(None, decide=_decide_ok, swing=_swing_ok, clock=lambda: NOW, env={})
    assert code == w.EXIT_OK
    assert "#### msft（US_STOCK · MSFT）" in capsys.readouterr().out


def test_resolve_instruments_default_is_registry() -> None:
    assert w._resolve_instruments(None) == available_instruments()


def test_parse_defaults() -> None:
    args = w._parse([])
    assert args.instruments is None
    assert args.swing_bars == w.DEFAULT_SWING_BARS
    assert args.workers == w.DEFAULT_WORKERS
    assert args.out is None
    assert args.out_json is None


def test_main_workers_keeps_registry_order(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """卡 9-36 阶段 D：并发（``--workers 3``）与串行输出逐字相同（顺序不漂）。"""
    code = w.main(
        ["--workers", "1"],
        decide=_decide_ok,
        swing=_swing_ok,
        clock=lambda: NOW,
        env={},
    )
    serial = capsys.readouterr().out
    code_many = w.main(
        ["--instruments", "nvda,rebar,btc", "--workers", "3"],
        decide=_decide_ok,
        swing=_swing_ok,
        clock=lambda: NOW,
        env={},
    )
    concurrent = capsys.readouterr().out
    code_single = w.main(
        ["--instruments", "nvda,rebar,btc", "--workers", "1"],
        decide=_decide_ok,
        swing=_swing_ok,
        clock=lambda: NOW,
        env={},
    )
    concurrent_single = capsys.readouterr().out
    assert (code, code_many, code_single) == (w.EXIT_OK, w.EXIT_OK, w.EXIT_OK)
    assert concurrent == concurrent_single
    assert serial.startswith(f"# {TITLE}\n")


def test_main_rejects_bad_workers(capsys: pytest.CaptureFixture[str]) -> None:
    code = w.main(
        ["--workers", "0"],
        decide=_decide_ok,
        swing=_swing_ok,
        clock=lambda: NOW,
        env={},
    )
    captured = capsys.readouterr()
    assert code == w.EXIT_INPUT_ERROR
    assert "--workers 必须 ≥ 1" in captured.err
