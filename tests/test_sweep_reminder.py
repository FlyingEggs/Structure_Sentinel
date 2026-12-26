"""卡 9-52：`scripts/sweep_reminder.py` —— 近期扫荡筛选 / 三态块 / 无事件明说（假数据注入）。"""

from __future__ import annotations

from collections.abc import Sequence

import pytest

from scripts import sweep_reminder as s
from structure_sentinel.models.contracts import PriceBar
from structure_sentinel.models.market import FundingFlowSnapshot
from structure_sentinel.services.sweep_events import SIDE_ABOVE, SweepEvent
from structure_sentinel.services.sweep_relay import RELAY_UNKNOWN, RelayVerdict

RECENT = 3
# 一张候选卡固定三行（候选 / 三态 / 脚注）
CARD_LINES = 3


def _bars(volumes: Sequence[float]) -> tuple[PriceBar, ...]:
    return tuple(
        PriceBar(
            close=100.0 + index, volume=volume, high=101.0 + index, low=99.0 + index
        )
        for index, volume in enumerate(volumes)
    )


def _event(index: int) -> SweepEvent:
    return SweepEvent("swing_sweep", SIDE_ABOVE, index, 101.0, 0.5, True)


def test_recent_events_keeps_only_the_tail_window() -> None:
    """只留最近 ``recent`` 根内的事件（当期快照只对「刚发生的扫荡」有意义）。"""
    bars = _bars([10.0] * 30)

    kept = s.recent_events(bars, recent=RECENT)

    assert [event.index for event in kept] == [27, 28, 29]
    assert s.recent_events(_bars([10.0] * 4), recent=RECENT) == ()


def test_build_verdicts_uses_one_funding_snapshot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """每个品种只取一次资金面快照；三态逐事件算（缺 taker → UNKNOWN 如实）。"""
    calls: list[str] = []

    def fake_funding(instrument: str) -> FundingFlowSnapshot | None:
        calls.append(instrument)
        return FundingFlowSnapshot(open_interest_change_pct=1.0)

    monkeypatch.setattr(s, "funding_of", fake_funding)

    verdicts = s.build_verdicts("btc", _bars([10.0] * 30), recent=RECENT, horizon=2)

    assert calls == ["btc"]
    assert len(verdicts) == len(s.recent_events(_bars([10.0] * 30), recent=RECENT))
    assert {verdict.state for verdict in verdicts} == {RELAY_UNKNOWN}


def test_build_verdicts_returns_empty_when_no_recent_sweep(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """没有近期扫荡 → 空列表，且**不去取资金面**（省一次请求）。"""
    calls: list[str] = []

    def fake_funding(instrument: str) -> FundingFlowSnapshot | None:
        calls.append(instrument)
        return None

    monkeypatch.setattr(s, "funding_of", fake_funding)

    assert s.build_verdicts("btc", _bars([10.0] * 4), recent=RECENT, horizon=2) == []
    assert calls == []


def test_render_text_says_no_sweep_explicitly() -> None:
    """无事件必须明说「无近期扫荡」（不能静默空输出让人以为没跑）。"""
    text = s.render_text([("btc", [])], interval="1h", recent=RECENT, kind="binance")

    assert "## btc" in text
    assert "无近期扫荡（最近 3 根内没有 binance 事件）" in text


def test_render_text_prints_three_lines_per_candidate() -> None:
    """每个候选卡 = 固定三行（候选 / 三态 / 9-51 脚注）。"""
    verdict = RelayVerdict(
        state=RELAY_UNKNOWN,
        event=_event(5),
        oi_supports=None,
        cvd_supports=None,
        volume_supports=True,
        volume_ratio=1.2,
    )

    text = s.render_text(
        [("btc", [verdict])], interval="1h", recent=RECENT, kind="binance"
    )

    body = [
        line
        for line in text.splitlines()
        if line and not line.startswith(("#", "扫荡"))
    ]
    assert len(body) == CARD_LINES
    assert body[0].startswith("候选衰竭点（只观察，不是入场信号）")
    assert "三态=RELAY_UNKNOWN" in body[1]
    assert "9-51" in body[2]


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["--bars", "2"], "--bars 必须 ≥ 6"),
        (["--recent", "0"], "--recent 必须 ≥ 1"),
        (["--instruments", "not_an_instrument"], "未知品种：not_an_instrument"),
    ],
    ids=["bars", "recent", "instrument"],
)
def test_main_rejects_bad_arguments(
    argv: list[str], message: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """坏参数/未知品种 → 退出码 2 + stderr 说清哪条。"""
    assert s.main(argv) == s.EXIT_INPUT_ERROR
    assert message in capsys.readouterr().err
