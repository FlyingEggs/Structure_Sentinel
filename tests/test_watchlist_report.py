"""卡 9-17：`scripts/watchlist_report.py` —— 编排（逐品种十层 + 波段 + 输出 / 退出码）。"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from scripts import watchlist_report as w
from structure_sentinel.models.contracts import Bar, EventWindow, MacroState
from structure_sentinel.models.market import FragilityInput, FundingFlowSnapshot
from structure_sentinel.services import DataSourceError
from structure_sentinel.services.adapters import available_instruments
from structure_sentinel.services.universe import DEFAULT_UNIVERSE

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


def test_main_default_covers_universe_and_prints_markdown(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """卡 9-50：缺省范围 = 池 + 金属 52 个（不是注册表 90）；卡 9-48 又并入原油 → 53 个。"""
    code = w.main([], decide=_decide_ok, swing=_swing_ok, clock=lambda: NOW, env={})
    out = capsys.readouterr().out
    assert code == w.EXIT_OK
    assert out.startswith(f"# {TITLE}\n")
    assert f"- 生成时间（UTC）：{STAMP}" in out
    assert "## 一、重点候选（TRADE / NEED_CONFIRM / WAIT）" in out
    assert out.count("#### ") == len(DEFAULT_UNIVERSE)
    assert "主力连续" in out


def test_main_all_covers_full_registry(capsys: pytest.CaptureFixture[str]) -> None:
    """`--all` 仍能跑注册表全集（9-36 那 90 个没被删，只是不再是默认）。"""
    code = w.main(
        ["--all"], decide=_decide_ok, swing=_swing_ok, clock=lambda: NOW, env={}
    )
    out = capsys.readouterr().out
    assert code == w.EXIT_OK
    assert out.count("#### ") == len(available_instruments())
    assert len(available_instruments()) > len(DEFAULT_UNIVERSE)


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
    assert len(payload["instruments"]) == len(DEFAULT_UNIVERSE)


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


def test_resolve_instruments_default_is_universe() -> None:
    """卡 9-50：缺省是「池 + 金属」52 个（卡 9-48 起 53）；`all_instruments=True` 才回注册表全集。"""
    assert w._resolve_instruments(None) == DEFAULT_UNIVERSE
    assert w._resolve_instruments(None, all_instruments=True) == available_instruments()
    assert set(DEFAULT_UNIVERSE) <= set(available_instruments())


def test_parse_defaults() -> None:
    args = w._parse([])
    assert args.instruments is None
    assert args.all_instruments is False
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


# ---------------------------------------------- 卡 9-41：代理口径接免费 L4 / L3.6

PROXY_BARS = tuple(
    Bar(
        timestamp=(
            datetime(2026, 12, 1, tzinfo=timezone.utc) + timedelta(hours=index)
        ).isoformat(),
        open=100.0 + index * 0.1,
        high=100.5 + index * 0.1,
        low=99.5 + index * 0.1,
        close=100.2 + index * 0.1,
        volume=10.0 + index,
    )
    for index in range(200)
)
PROXY_FUNDING = FundingFlowSnapshot(funding_rate=0.02, long_short_ratio=2.5)
PROXY_FRAGILITY = FragilityInput(
    compression_percentile=40.0,
    crowding_percentile=60.0,
    deviation_percentile=30.0,
)
NOTE_L3 = "l3=volume_profile(proxy)"
NOTE_L0 = "l0=fred"
NOTE_L0_MISSING = "macro(L0 未生效)"
NOTE_L10 = "l10=fred+opex"
NOTE_L10_MISSING = "events(L10 未生效)"
NOTE_KEY = "无 COINGLASS_API_KEY → Binance 代理口径"
PROXY_MACRO = MacroState(
    dxy=125.78, us10y_yield=4.42, real_yield=1.71, dxy_change_pct=0.12
)
PROXY_EVENTS = (EventWindow("FOMC", "2026-12-16T19:00:00Z", "2026-12-16T20:00:00Z"),)


@dataclass(frozen=True, slots=True)
class _ProxyCase:
    """一组 `_proxy_gaps` 输入 + 期望（参数化用，避免 6 个位置参数）。"""

    funding: FundingFlowSnapshot | None
    fragility: FragilityInput | None
    macro: MacroState | None
    events: tuple[EventWindow, ...]
    gaps: tuple[str, ...]
    notes: tuple[str, ...]


@pytest.mark.parametrize(
    "case",
    [
        _ProxyCase(
            PROXY_FUNDING,
            PROXY_FRAGILITY,
            PROXY_MACRO,
            PROXY_EVENTS,
            (),
            (NOTE_L3, NOTE_L0, NOTE_L10, "capital=binance_futures", NOTE_KEY),
        ),
        _ProxyCase(
            PROXY_FUNDING,
            PROXY_FRAGILITY,
            None,
            (),
            ("macro", "events"),
            (
                NOTE_L3,
                NOTE_L0_MISSING,
                NOTE_L10_MISSING,
                "capital=binance_futures",
                NOTE_KEY,
            ),
        ),
        _ProxyCase(
            None,
            PROXY_FRAGILITY,
            PROXY_MACRO,
            PROXY_EVENTS,
            ("capital",),
            (NOTE_L3, NOTE_L0, NOTE_L10, "capital(L4 未生效)", NOTE_KEY),
        ),
        _ProxyCase(
            PROXY_FUNDING,
            None,
            None,
            PROXY_EVENTS,
            ("macro", "fragility"),
            (
                NOTE_L3,
                NOTE_L0_MISSING,
                NOTE_L10,
                "capital=binance_futures",
                NOTE_KEY,
            ),
        ),
        _ProxyCase(
            None,
            None,
            None,
            (),
            ("macro", "events", "capital", "fragility"),
            (
                NOTE_L3,
                NOTE_L0_MISSING,
                NOTE_L10_MISSING,
                "capital(L4 未生效)",
                NOTE_KEY,
            ),
        ),
    ],
    ids=[
        "all-fine",
        "l0-l10-missing",
        "capital-missing",
        "fragility-missing",
        "all-missing",
    ],
)
def test_proxy_gaps_are_dynamic(case: _ProxyCase) -> None:
    """卡 9-41 D1/D4 + 9-49：四路都「取到就不记缺」；取不到才写 `…(Lx 未生效)`。"""
    assert w._proxy_gaps(case.funding, case.fragility, case.macro, case.events) == (
        case.gaps,
        case.notes,
    )


def test_proxy_decider_feeds_free_capital_and_fragility(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """卡 9-41：代理口径把免费资金面 / bars 派生 fragility 喂进引擎（L4 不再 NO_FLOW）。"""
    monkeypatch.setattr(w, "_crypto_hourly", lambda symbol, now: PROXY_BARS)

    outcome = w.decide_crypto_proxy(
        "bnb",
        clock=lambda: NOW,
        funding_fn=lambda instrument: PROXY_FUNDING,
        fragility_fn=lambda instrument, bars: PROXY_FRAGILITY,
    )

    assert outcome.error is None
    assert "capital" not in outcome.data_gaps
    assert "fragility" not in outcome.data_gaps
    assert "capital=binance_futures" in outcome.notes
    reasoning = dict(outcome.reasoning)
    assert reasoning["layer_4_capital"] != "NO_FLOW"
    assert not reasoning["layer_3_6_fragility"].startswith("SKIPPED")


def test_proxy_decider_feeds_macro_and_events(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """卡 9-49：代理口径也把 L0 宏观 / L10 事件日历喂进引擎 → 这两条缺口消失。"""
    monkeypatch.setattr(w, "_crypto_hourly", lambda symbol, now: PROXY_BARS)

    outcome = w.decide_crypto_proxy(
        "bnb",
        clock=lambda: NOW,
        funding_fn=lambda instrument: PROXY_FUNDING,
        fragility_fn=lambda instrument, bars: PROXY_FRAGILITY,
        macro_fn=lambda instrument: PROXY_MACRO,
        events_fn=lambda instrument: PROXY_EVENTS,
    )

    assert outcome.error is None
    assert outcome.data_gaps == ()
    assert NOTE_L0 in outcome.notes
    assert NOTE_L10 in outcome.notes
    reasoning = dict(outcome.reasoning)
    assert not reasoning["layer_0_trend"].startswith("SKIPPED")
    assert reasoning["layer_2_event"] != "SKIPPED"  # 事件日历有窗口了（L10 生效）


def test_proxy_decider_keeps_gaps_when_free_sources_fail(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """卡 9-41 D1 + 9-49：免费源全失败 → 四条缺口全记（不假装有）。"""
    monkeypatch.setattr(w, "_crypto_hourly", lambda symbol, now: PROXY_BARS)

    outcome = w.decide_crypto_proxy(
        "bnb",
        clock=lambda: NOW,
        funding_fn=lambda instrument: None,
        fragility_fn=lambda instrument, bars: None,
        macro_fn=lambda instrument: None,
        events_fn=lambda instrument: (),
    )

    assert outcome.error is None
    assert outcome.data_gaps == ("macro", "events", "capital", "fragility")
    assert "capital(L4 未生效)" in outcome.notes
    assert NOTE_L0_MISSING in outcome.notes
    assert NOTE_L10_MISSING in outcome.notes


# --------------------------------------------------------- 卡 9-61：本地清算流聚合接线

LIQ_EVENTS = 2
HOUR_MS = 3_600_000
LIQ_SHORT_USD = 200.0
LIQ_EVIDENCE = w.LiquidationEvidence(
    events=LIQ_EVENTS, long_usd=100.0, short_usd=300.0, short_share=0.75
)


def test_build_row_carries_liquidations() -> None:
    row = w.build_row(
        "btc", decide=_decide_ok, swing=_swing_ok, bars=400, liquidations=LIQ_EVIDENCE
    )

    assert row.liquidations == LIQ_EVIDENCE


def test_collect_passes_liquidations_sink() -> None:
    """`_collect` 把 sink 结果逐品种交给 `build_row`（单线程 + 并发两路径同结果）。"""
    for workers in (1, LIQ_EVENTS):
        rows = w._collect(
            ("btc", "eth"),
            decide=_decide_ok,
            swing=_swing_ok,
            bars=400,
            workers=workers,
            liquidations=lambda symbol: LIQ_EVIDENCE if symbol == "btc" else None,
        )

        assert rows[0].liquidations == LIQ_EVIDENCE
        assert rows[1].liquidations is None


def test_local_liquidations_reads_window(tmp_path: Path) -> None:
    now_ms = int(NOW.timestamp() * 1000)
    line = json.dumps(
        {
            "ts": now_ms - HOUR_MS,
            "symbol": "BTCUSDT",
            "side": "BUY",
            "price": 100.0,
            "qty": 2.0,
        }
    )
    (tmp_path / "2026-12-20.jsonl").write_text(line + "\n", encoding="utf-8")

    evidence = w.local_liquidations("BTCUSDT", now=NOW, directory=tmp_path)

    assert evidence is not None
    assert evidence.events == 1
    assert evidence.short_usd == LIQ_SHORT_USD


def test_local_liquidations_missing_dir_returns_none(tmp_path: Path) -> None:
    assert (
        w.local_liquidations("BTCUSDT", now=NOW, directory=tmp_path / "absent") is None
    )


def test_local_liquidations_swallows_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*args: object, **kwargs: object) -> None:
        raise OSError("disk")

    monkeypatch.setattr(w, "load_window", boom)

    assert w.local_liquidations("BTCUSDT", now=NOW) is None


def test_main_accepts_liquidations_injection(tmp_path: Path) -> None:
    js = tmp_path / "out.json"
    code = w.main(
        ["--instruments", "btc", "--out-json", str(js)],
        decide=_decide_ok,
        swing=_swing_ok,
        clock=lambda: NOW,
        env={},
        liquidations=lambda symbol: LIQ_EVIDENCE,
    )

    payload = json.loads(js.read_text(encoding="utf-8"))
    assert code == w.EXIT_OK
    assert payload["instruments"][0]["liquidations"]["events"] == LIQ_EVENTS
