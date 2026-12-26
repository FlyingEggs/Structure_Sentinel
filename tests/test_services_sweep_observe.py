"""卡 9-55：`services/sweep_observe.py` —— 观察区组装层（预算 / 冷却 / 渲染 / 状态 / 取数）。"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from structure_sentinel.models.contracts import PriceBar
from structure_sentinel.models.market import FundingFlowSnapshot
from structure_sentinel.services import DataSourceError
from structure_sentinel.services import sweep_observe as so
from structure_sentinel.services.history import FetchRequest, HistoryRow
from structure_sentinel.services.sweep_events import SIDE_ABOVE, SIDE_BELOW, SweepEvent
from structure_sentinel.services.sweep_relay import RELAY_UNKNOWN, RelayVerdict
from structure_sentinel.services.watchlist_report import WATCHLIST_NOTES

NOW = datetime(2026, 12, 25, 12, 0, 0, tzinfo=timezone.utc)
BARS = 30
RECENT = 3
HORIZON = 2
COOLDOWN_MIN = 120
CARD_LINES = 3
NOW_MS = 1_000_000_000
SMALL_NOW_MS = 5_000
BARS_REQUESTED = 10
NOW_TOLERANCE_MS = 5_000


def _rising(count: int) -> tuple[PriceBar, ...]:
    """每根都在抬高的 K 线：第 20 根起每根都是上方 swing 扫荡（与 9-52 测试同款口径）。"""
    return tuple(
        PriceBar(close=100.0 + index, volume=10.0, high=101.0 + index, low=99.0 + index)
        for index in range(count)
    )


def _flat(count: int) -> tuple[PriceBar, ...]:
    """完全不动的 K 线：没有任何扫荡。"""
    return tuple(
        PriceBar(close=100.0, volume=10.0, high=100.0, low=100.0) for _ in range(count)
    )


def _verdict(kind: str = "swing_sweep", side: str = SIDE_ABOVE) -> RelayVerdict:
    return RelayVerdict(
        state=RELAY_UNKNOWN,
        event=SweepEvent(kind, side, 5, 101.0, 0.5, True),
        oi_supports=None,
        cvd_supports=None,
        volume_supports=True,
        volume_ratio=1.2,
    )


class _Source:
    """离线取数替身：记录每个品种的调用顺序（预算与「不取资金面」都看它）。"""

    def __init__(
        self,
        *,
        bars: tuple[PriceBar, ...] | None = None,
        funding: FundingFlowSnapshot | None = None,
    ) -> None:
        self.bars_calls: list[str] = []
        self.funding_calls: list[str] = []
        self._bars = _rising(BARS) if bars is None else bars
        self._funding = funding

    def _bars_of(self, instrument: str) -> tuple[PriceBar, ...]:
        self.bars_calls.append(instrument)
        return self._bars

    def _funding_of(self, instrument: str) -> FundingFlowSnapshot | None:
        self.funding_calls.append(instrument)
        return self._funding

    def as_source(self) -> so.ObserveSource:
        return so.ObserveSource(bars=self._bars_of, funding=self._funding_of)


def test_candidates_rank_by_tier_and_respect_budget() -> None:
    """D2：非币圈剔除 → 按 tier 优先级稳定排序 → 截断到预算上限。"""
    rows = [
        ("nvda", "TRADE"),
        ("btc", "WAIT"),
        ("eth", "TRADE"),
        ("sol", "NO_TRADE"),
        ("ada", "NEED_CONFIRM"),
        ("xrp", "WEIRD"),
    ]

    assert so.candidate_instruments(rows) == ("eth", "ada", "btc", "sol", "xrp")
    assert so.candidate_instruments(rows, limit=2) == ("eth", "ada")
    assert so.candidate_instruments(rows, limit=0) == ()


def test_skips_instruments_without_recent_sweep() -> None:
    """没有近期扫荡 → 不出卡，且**不去取资金面**（省一次请求）。"""
    source = _Source(bars=_flat(BARS))

    assert so.collect_cards([("btc", "TRADE")], source=source.as_source()) == ()
    assert source.bars_calls == ["btc"]
    assert source.funding_calls == []


def test_collect_cards_skips_non_crypto_rows_without_fetching() -> None:
    """非币圈品种（没有 Binance K 线腿）连 bars 都不取。"""
    source = _Source()

    assert (
        so.collect_cards(
            [("nvda", "TRADE"), ("gold", "WAIT")], source=source.as_source()
        )
        == ()
    )
    assert source.bars_calls == []
    assert source.funding_calls == []


def test_one_funding_snapshot_per_instrument() -> None:
    """一品种只取一次资金面快照；三态逐事件算（缺 taker → UNKNOWN 如实）。"""
    source = _Source(funding=FundingFlowSnapshot(open_interest_change_pct=1.0))

    cards = so.collect_cards(
        [("btc", "TRADE"), ("eth", "WAIT")],
        source=source.as_source(),
        recent=RECENT,
        horizon=HORIZON,
    )

    assert [card.instrument for card in cards] == ["btc", "eth"]
    assert [card.tier for card in cards] == ["TRADE", "WAIT"]
    assert len(cards[0].verdicts) == RECENT
    assert {verdict.state for verdict in cards[0].verdicts} == {RELAY_UNKNOWN}
    assert source.funding_calls == ["btc", "eth"]


def test_recent_sweeps_keeps_only_the_tail_window() -> None:
    """只留最近 ``recent`` 根内的事件（与 9-52 同口径）。"""
    assert [
        event.index for event in so.recent_sweeps(_rising(BARS), recent=RECENT)
    ] == [
        27,
        28,
        29,
    ]
    assert so.recent_sweeps(_rising(4), recent=RECENT) == ()


def test_collect_cards_survives_provider_failures(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """取数/资金面抛 DataSourceError → 该品种降级（不出卡 / UNKNOWN），不阻断整轮。"""

    def bad_funding(_instrument: str) -> FundingFlowSnapshot | None:
        raise DataSourceError("funding boom")

    def bad_bars(_instrument: str) -> tuple[PriceBar, ...]:
        raise DataSourceError("bars boom")

    with caplog.at_level(logging.WARNING):
        assert (
            so.collect_cards(
                [("btc", "TRADE")],
                source=so.ObserveSource(bars=bad_bars, funding=bad_funding),
            )
            == ()
        )
        cards = so.collect_cards(
            [("btc", "TRADE")],
            source=so.ObserveSource(
                bars=lambda _instrument: _rising(BARS), funding=bad_funding
            ),
            recent=RECENT,
            horizon=HORIZON,
        )
    assert cards[0].verdicts[0].state == RELAY_UNKNOWN
    assert "观察区取 bars 失败" in caplog.text
    assert "观察区资金面不可用" in caplog.text


def test_cooldown_suppresses_same_kind_side_within_window() -> None:
    """D3：同一 ``品种|kind|side`` 在冷却期内 → 不再提醒。"""
    card = so.ObserveCard("btc", "TRADE", (_verdict(),))
    key = so.card_key("btc", card.verdicts[0])
    assert key == "btc|swing_sweep|above"
    seen = {key: (NOW - timedelta(minutes=COOLDOWN_MIN - 1)).isoformat()}

    assert (
        so.due_cards([card], last_seen=seen, now=NOW, cooldown_minutes=COOLDOWN_MIN)
        == ()
    )


def test_cooldown_boundary_is_exclusive() -> None:
    """正好等于冷却时长 → 已出冷却（口径同 9-22 `alerting.in_cooldown`）。"""
    card = so.ObserveCard("btc", "TRADE", (_verdict(),))
    seen = {
        so.card_key("btc", card.verdicts[0]): (
            NOW - timedelta(minutes=COOLDOWN_MIN)
        ).isoformat()
    }

    assert so.due_cards(
        [card], last_seen=seen, now=NOW, cooldown_minutes=COOLDOWN_MIN
    ) == (card,)


def test_cooldown_keeps_other_kind_side_and_drops_empty_card() -> None:
    """卡内只剩冷却中的事件 → 整张卡不出；还有新事件 → 只留新的那条。"""
    above = _verdict()
    below = _verdict(side=SIDE_BELOW)
    both = so.ObserveCard("btc", "TRADE", (above, below))
    only_above = so.ObserveCard("eth", "WAIT", (above,))
    seen = {
        so.card_key("btc", above): NOW.isoformat(),
        so.card_key("eth", above): NOW.isoformat(),
    }

    due = so.due_cards(
        [both, only_above], last_seen=seen, now=NOW, cooldown_minutes=COOLDOWN_MIN
    )

    assert [card.instrument for card in due] == ["btc"]
    assert due[0].verdicts == (below,)


def test_cooldown_ignores_unparseable_stamp_and_zero_minutes() -> None:
    """坏时间戳 → 视为不在冷却（宁可多提醒）；冷却 0 分钟 = 逐卡冷却关闭。"""
    card = so.ObserveCard("btc", "TRADE", (_verdict(),))
    key = so.card_key("btc", card.verdicts[0])

    assert so.due_cards(
        [card], last_seen={key: "坏时间"}, now=NOW, cooldown_minutes=COOLDOWN_MIN
    ) == (card,)
    assert so.due_cards(
        [card], last_seen={key: NOW.isoformat()}, now=NOW, cooldown_minutes=0
    ) == (card,)


def test_stamp_cards_keeps_other_stamps() -> None:
    """送达后逐卡盖章（``品种|kind|side``），别人的历史时间戳原样保留。"""
    card = so.ObserveCard("btc", "TRADE", (_verdict(), _verdict(side=SIDE_BELOW)))

    stamped = so.stamp_cards(
        [card], last_seen={"eth|swing_sweep|above": "old"}, now=NOW
    )

    assert stamped == {
        "eth|swing_sweep|above": "old",
        "btc|swing_sweep|above": NOW.isoformat(),
        "btc|swing_sweep|below": NOW.isoformat(),
    }


def test_render_block_prints_three_lines_per_card() -> None:
    """每张卡 = 品种行 + 9-52 原样三行（候选 / 三态 / 9-51 脚注）；空卡 → 空段。"""
    card = so.ObserveCard("btc", "TRADE", (_verdict(), _verdict(side=SIDE_BELOW)))

    lines = so.render_block([card])

    assert lines[0] == "## btc（TRADE）"
    body = lines[1:]
    assert len(body) == 2 * CARD_LINES
    assert body[0].startswith("候选衰竭点（只观察，不是入场信号）")
    assert "三态=RELAY_UNKNOWN" in body[1]
    assert "9-51" in body[2]
    assert so.render_block([]) == ()


def test_email_carries_three_mandatory_elements() -> None:
    """观察邮件标题计数 + 三要素（候选 / 三态 / 9-51）+ 与 9-22 同一份免责。"""
    card = so.ObserveCard("btc", "TRADE", (_verdict(),))

    subject, body = so.compose_email([card], generated_at="2026-12-25T12:00:00Z")

    assert subject == "[Structure_Sentinel] 观察提醒 1 条（只观察，不是入场信号）"
    assert so.OBSERVE_EMAIL_TITLE in body
    assert "生成时间（UTC）：2026-12-25T12:00:00Z" in body
    assert "候选衰竭点" in body
    assert "三态=RELAY_UNKNOWN" in body
    assert "9-51" in body
    assert so.DISCLAIMER_HEADING in body
    assert f"- {WATCHLIST_NOTES[0]}" in body


def test_digest_lines_returns_none_without_cards_and_block_with_cards() -> None:
    """D4：无候选 → ``None``（digest 正文逐字不变）；有候选 → 卡段行。"""
    source = _Source(
        funding=FundingFlowSnapshot(open_interest_change_pct=1.0)
    ).as_source()

    assert so.digest_lines([("nvda", "TRADE")], source=source) is None
    lines = so.digest_lines(
        [("btc", "TRADE")], source=source, recent=RECENT, horizon=HORIZON
    )
    assert lines is not None
    assert lines[0] == "## btc（TRADE）"
    assert lines[1].startswith("候选衰竭点")
    assert "9-51" in lines[3]


def test_state_round_trips_and_ignores_corrupt_text() -> None:
    """D6：状态往返 + 坏 JSON / 坏形状 / 空时间戳 → 空态（不崩、不猜历史）。"""
    text = so.dump_observe_state(
        "2026-12-25T00:00:00+00:00",
        {"btc|swing_sweep|above": "2026-12-24T00:00:00+00:00"},
    )

    assert json.loads(text)["version"] == so.OBSERVE_STATE_VERSION
    assert so.parse_observe_state(text) == (
        "2026-12-25T00:00:00+00:00",
        {"btc|swing_sweep|above": "2026-12-24T00:00:00+00:00"},
    )
    assert so.parse_observe_state("not json") == (None, {})
    assert so.parse_observe_state('"字符串"') == (None, {})
    assert so.parse_observe_state(
        json.dumps({"last_sent_at": " ", "cards": {"a": 1, "b": "x"}})
    ) == (None, {"b": "x"})
    assert so.parse_observe_state(json.dumps({"last_sent_at": "t", "cards": []})) == (
        "t",
        {},
    )
    assert '"last_sent_at": ""' in so.dump_observe_state(None, {})


def test_load_bars_builds_binance_range_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """默认取数：Binance 公共 K 线 → ``PriceBar``（口径同 9-52 `sweep_reminder.load_bars`）。"""
    seen: list[FetchRequest] = []

    def fake_fetch(transport: object, request: FetchRequest) -> tuple[HistoryRow, ...]:
        seen.append(request)
        return (
            HistoryRow(
                open_time_ms=1, open=1.0, high=3.0, low=0.5, close=2.0, volume=7.0
            ),
        )

    monkeypatch.setattr(so, "fetch_range", fake_fetch)

    bars = so.load_bars("btc", bars=BARS_REQUESTED, now_ms=NOW_MS)

    assert bars == (PriceBar(close=2.0, volume=7.0, high=3.0, low=0.5),)
    (request,) = seen
    assert (request.symbol, request.interval) == ("BTCUSDT", "1h")
    assert request.start_ms == NOW_MS - BARS_REQUESTED * so.MS_PER_HOUR
    assert request.end_ms == NOW_MS


def test_load_bars_defaults_end_to_now(monkeypatch: pytest.MonkeyPatch) -> None:
    """不给 ``now_ms`` → 右端取当前时刻（4h 步长也按 interval 算）。"""
    seen: list[FetchRequest] = []

    def fake_fetch(transport: object, request: FetchRequest) -> tuple[HistoryRow, ...]:
        seen.append(request)
        return ()

    monkeypatch.setattr(so, "fetch_range", fake_fetch)
    monkeypatch.setattr(so, "_now_ms", lambda: SMALL_NOW_MS)

    assert so.load_bars("eth", interval="4h", bars=2) == ()
    (request,) = seen
    assert request.end_ms == SMALL_NOW_MS
    assert request.start_ms == SMALL_NOW_MS - 2 * 4 * so.MS_PER_HOUR
    assert request.symbol == "ETHUSDT"


def test_now_ms_is_epoch_milliseconds() -> None:
    """默认右端时间戳 = 当前时刻的毫秒（秒 ×1000，别把单位写成秒）。"""
    expected = int(datetime.now(timezone.utc).timestamp() * 1000)

    assert abs(so._now_ms() - expected) < NOW_TOLERANCE_MS


def test_funding_of_returns_snapshot_when_adapter_has_leg(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """有 ``free_funding`` 这条腿的适配器（加密）→ 直接把快照交出来。"""
    snapshot = FundingFlowSnapshot(open_interest_change_pct=0.5)
    adapter = SimpleNamespace(free_funding=lambda: snapshot)
    monkeypatch.setattr(so, "adapter_for", lambda _instrument: adapter)

    assert so.funding_of("btc") is snapshot


def test_funding_of_returns_none_without_leg(monkeypatch: pytest.MonkeyPatch) -> None:
    """没有这条腿（美股/商品/金属）→ ``None``（三态会如实给 UNKNOWN）。"""
    monkeypatch.setattr(so, "adapter_for", lambda _instrument: SimpleNamespace())

    assert so.funding_of("nvda") is None
