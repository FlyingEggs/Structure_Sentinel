"""卡 9-55：扫荡候选卡的「观察区」组装层（**只观察，不是入场信号**）。

把 9-52 `scripts/sweep_reminder.py` 那套「近期扫荡 → 三态 → 候选卡」收敛成可注入、可单测的一层，
供 9-22 `scripts/monitor.py` 的观察提醒邮件与 9-26 digest 的观察段共用：

- 预算（D2）：候选池 = 默认范围的币圈 10（`universe.CRYPTO_UNIVERSE`——只有它们同时有 Binance K 线
  与免费资金面，9-52 口径），按 tier 优先级**稳定**排序后截断到 `OBSERVE_TOP_N`；
  **取到 bars 才取资金面**（没有近期扫荡的品种不花资金面请求）；
- 冷却（D3）：逐卡 `品种|kind|side`，判定复用 `alerting.in_cooldown`（与 9-22 同口径，零改动）；
- 文案（9-52 D3）：候选卡三行**原样**来自 `sweep_relay.render_reminder`，本模块不新写任何信号文案；
- 状态（D6）：`observe_state.json`（`last_sent_at` + 逐卡时间戳），坏 JSON / 坏形状 → 空态（不崩、不猜历史）。
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from structure_sentinel.models.contracts import PriceBar
from structure_sentinel.models.market import FundingFlowSnapshot
from structure_sentinel.services import DataSourceError
from structure_sentinel.services.adapters import adapter_for, get_params
from structure_sentinel.services.alerting import in_cooldown
from structure_sentinel.services.history import PAGE_LIMIT, FetchRequest, fetch_range
from structure_sentinel.services.sources.binance import HttpxJsonTransport
from structure_sentinel.services.sweep_events import SweepEvent, all_sweeps
from structure_sentinel.services.sweep_relay import (
    RELAY_HORIZON,
    RelayVerdict,
    evaluate_relay,
    render_reminder,
)
from structure_sentinel.services.universe import CRYPTO_UNIVERSE
from structure_sentinel.services.watchlist_report import WATCHLIST_NOTES

LOGGER = logging.getLogger(__name__)
MS_PER_HOUR = 3_600_000
MS_PER_DAY = 86_400_000
MS_PER_SECOND = 1000.0
INTERVALS: dict[str, int] = {"1h": MS_PER_HOUR, "4h": 4 * MS_PER_HOUR, "1d": MS_PER_DAY}
MAX_PAGES = 5
OBSERVE_TOP_N = 10
OBSERVE_RECENT_BARS = 10
OBSERVE_INTERVAL = "1h"
OBSERVE_BARS = 300
OBSERVE_HORIZON = RELAY_HORIZON
OBSERVE_STATE_VERSION = 1
OBSERVE_TIER_ORDER: tuple[str, ...] = (
    "TRADE",
    "NEED_CONFIRM",
    "WAIT",
    "NO_TRADE",
    "ERROR",
)
OBSERVE_EMAIL_TITLE = "Structure_Sentinel 观察提醒（只观察，不是入场信号）"
OBSERVE_SUBJECT = "[Structure_Sentinel] 观察提醒 {count} 条（只观察，不是入场信号）"
CARD_HEADING = "## {instrument}（{tier}）"
DISCLAIMER_HEADING = "免责与口径："
CRYPTO_SET: frozenset[str] = frozenset(CRYPTO_UNIVERSE)

BarsProvider = Callable[[str], tuple[PriceBar, ...]]
FundingProvider = Callable[[str], FundingFlowSnapshot | None]
TierPair = tuple[str, str]


@dataclass(frozen=True, slots=True)
class ObserveSource:
    """取数两点（bars + 免费资金面）：生产 = Binance K 线 + 9-41 免费源；单测注入替身。"""

    bars: BarsProvider
    funding: FundingProvider


@dataclass(frozen=True, slots=True)
class ObserveCard:
    """一个品种的观察卡（只观察）：候选卡三行由 9-52 ``render_reminder`` 现算。"""

    instrument: str
    tier: str
    verdicts: tuple[RelayVerdict, ...]


def load_bars(
    instrument: str,
    *,
    interval: str = OBSERVE_INTERVAL,
    bars: int = OBSERVE_BARS,
    now_ms: int | None = None,
) -> tuple[PriceBar, ...]:
    """Binance 公共 K 线 → ``PriceBar``（升序；口径同 9-52 `scripts/sweep_reminder.load_bars`）。"""
    step = INTERVALS[interval]
    end_ms = _now_ms() if now_ms is None else now_ms
    rows = fetch_range(
        HttpxJsonTransport(),
        FetchRequest(
            symbol=get_params(instrument).symbol,
            interval=interval,
            start_ms=end_ms - bars * step,
            end_ms=end_ms,
            limit=PAGE_LIMIT,
            max_pages=MAX_PAGES,
        ),
    )
    return tuple(
        PriceBar(close=row.close, volume=row.volume, high=row.high, low=row.low)
        for row in rows
    )


def _now_ms() -> int:
    return int(datetime.now(timezone.utc).timestamp() * MS_PER_SECOND)


def funding_of(instrument: str) -> FundingFlowSnapshot | None:
    """免费合约资金面（9-41）；非加密/没有这条腿 → ``None``（三态会如实给 UNKNOWN）。"""
    leg: object = getattr(adapter_for(instrument), "free_funding", None)
    if not callable(leg):
        return None
    snapshot: FundingFlowSnapshot | None = leg()
    return snapshot


DEFAULT_SOURCE = ObserveSource(bars=load_bars, funding=funding_of)


def candidate_instruments(
    rows: Sequence[TierPair], *, limit: int = OBSERVE_TOP_N
) -> tuple[str, ...]:
    """候选池（D2）：只取币圈 + 按 tier 优先级稳定排序 + 截断到 ``limit``。"""
    return tuple(instrument for instrument, _tier in _candidates(rows, limit=limit))


def _candidates(rows: Sequence[TierPair], *, limit: int) -> tuple[TierPair, ...]:
    crypto = [pair for pair in rows if pair[0] in CRYPTO_SET]
    ranked = sorted(crypto, key=lambda pair: _tier_rank(pair[1]))
    return tuple(ranked[:limit])


def _tier_rank(tier: str) -> int:
    """tier 优先级位次（未登记的档位排最后，不抛错）。"""
    return (
        OBSERVE_TIER_ORDER.index(tier)
        if tier in OBSERVE_TIER_ORDER
        else len(OBSERVE_TIER_ORDER)
    )


def recent_sweeps(
    bars: Sequence[PriceBar], *, recent: int = OBSERVE_RECENT_BARS
) -> tuple[SweepEvent, ...]:
    """只保留最近 ``recent`` 根内发生的扫荡（当期资金面快照只对「刚发生的」有意义，9-52 口径）。"""
    floor = len(bars) - recent
    return tuple(event for event in all_sweeps(bars) if event.index >= floor)


def collect_cards(
    rows: Sequence[TierPair],
    *,
    source: ObserveSource = DEFAULT_SOURCE,
    recent: int = OBSERVE_RECENT_BARS,
    horizon: int = OBSERVE_HORIZON,
    limit: int = OBSERVE_TOP_N,
) -> tuple[ObserveCard, ...]:
    """候选池 → 取 bars → 只看近期扫荡 → 取一次资金面 → 9-52 三态（无扫荡 → 不出卡、不取资金面）。"""
    cards: list[ObserveCard] = []
    for instrument, tier in _candidates(rows, limit=limit):
        bars = _bars_of(source, instrument)
        events = recent_sweeps(bars, recent=recent)
        if not events:
            continue
        funding = _funding_of(source, instrument)
        verdicts = tuple(
            evaluate_relay(bars, event, funding=funding, horizon=horizon)
            for event in events
        )
        cards.append(ObserveCard(instrument=instrument, tier=tier, verdicts=verdicts))
    return tuple(cards)


def _bars_of(source: ObserveSource, instrument: str) -> tuple[PriceBar, ...]:
    """取 bars（失败 → 空：该品种本轮不出卡，不阻断其它品种）。"""
    try:
        return tuple(source.bars(instrument))
    except DataSourceError as exc:
        LOGGER.warning("观察区取 bars 失败（%s）：%s", instrument, type(exc).__name__)
        return ()


def _funding_of(source: ObserveSource, instrument: str) -> FundingFlowSnapshot | None:
    """取资金面一次（失败 → ``None``：三态如实给 UNKNOWN，D2 不猜）。"""
    try:
        return source.funding(instrument)
    except DataSourceError as exc:
        LOGGER.warning("观察区资金面不可用（%s）：%s", instrument, type(exc).__name__)
        return None


def card_key(instrument: str, verdict: RelayVerdict) -> str:
    """逐卡冷却键（D3）：``品种|kind|side``。"""
    event = verdict.event
    return f"{instrument}|{event.kind}|{event.side}"


def due_cards(
    cards: Sequence[ObserveCard],
    *,
    last_seen: Mapping[str, str],
    now: datetime,
    cooldown_minutes: int,
) -> tuple[ObserveCard, ...]:
    """滤掉冷却期内的卡（逐卡键）；一张卡内剩下 0 条 → 整张卡不出。"""
    if cooldown_minutes <= 0:
        return tuple(cards)
    cooldown = timedelta(minutes=cooldown_minutes)
    kept: list[ObserveCard] = []
    for card in cards:
        fresh = tuple(
            verdict
            for verdict in card.verdicts
            if not in_cooldown(
                last_seen.get(card_key(card.instrument, verdict)), now, cooldown
            )
        )
        if fresh:
            kept.append(
                ObserveCard(instrument=card.instrument, tier=card.tier, verdicts=fresh)
            )
    return tuple(kept)


def stamp_cards(
    cards: Sequence[ObserveCard], *, last_seen: Mapping[str, str], now: datetime
) -> dict[str, str]:
    """送达后盖时间戳（逐卡 ``品种|kind|side``；其余历史时间戳原样保留）。"""
    stamp = now.isoformat()
    updated = dict(last_seen)
    for card in cards:
        for verdict in card.verdicts:
            updated[card_key(card.instrument, verdict)] = stamp
    return updated


def render_block(cards: Sequence[ObserveCard]) -> tuple[str, ...]:
    """观察卡段（逐卡：品种行 + 9-52 原样三行）；没有卡 → 空（不产生任何行）。"""
    lines: list[str] = []
    for card in cards:
        lines.append(CARD_HEADING.format(instrument=card.instrument, tier=card.tier))
        for verdict in card.verdicts:
            lines.extend(render_reminder(verdict))
        lines.append("")
    if lines and not lines[-1]:
        lines.pop()
    return tuple(lines)


def digest_lines(
    rows: Sequence[TierPair],
    *,
    source: ObserveSource = DEFAULT_SOURCE,
    recent: int = OBSERVE_RECENT_BARS,
    horizon: int = OBSERVE_HORIZON,
    limit: int = OBSERVE_TOP_N,
) -> tuple[str, ...] | None:
    """digest 观察段的行（D4）：**没有候选 → ``None``**（旧邮件逐字不变）。"""
    cards = collect_cards(
        rows, source=source, recent=recent, horizon=horizon, limit=limit
    )
    if not cards:
        return None
    return render_block(cards)


def compose_email(
    cards: Sequence[ObserveCard], *, generated_at: str
) -> tuple[str, str]:
    """观察提醒邮件 ``(subject, body)``（只观察：三行原样 + 与 9-22 同一份免责）。"""
    count = sum(len(card.verdicts) for card in cards)
    subject = OBSERVE_SUBJECT.format(count=count)
    lines = [OBSERVE_EMAIL_TITLE, f"生成时间（UTC）：{generated_at}", ""]
    lines.extend(render_block(cards))
    lines.extend(["", DISCLAIMER_HEADING])
    lines.extend(f"- {note}" for note in WATCHLIST_NOTES)
    return subject, "\n".join(lines)


def parse_observe_state(text: str) -> tuple[str | None, dict[str, str]]:
    """解析 ``observe_state.json``：坏 JSON / 坏形状 → 空态（不崩、不猜历史）。"""
    try:
        payload = json.loads(text)
    except ValueError:
        return None, {}
    if not isinstance(payload, Mapping):
        return None, {}
    last_sent = payload.get("last_sent_at")
    return (
        last_sent if isinstance(last_sent, str) and last_sent.strip() else None,
        _stamp_map(payload.get("cards")),
    )


def _stamp_map(value: object) -> dict[str, str]:
    if not isinstance(value, Mapping):
        return {}
    return {str(key): item for key, item in value.items() if isinstance(item, str)}


def dump_observe_state(last_sent_at: str | None, cards: Mapping[str, str]) -> str:
    """序列化观察状态（键稳定 ``sort_keys=True``；取数门时间戳单独一位，D6）。"""
    payload = {
        "version": OBSERVE_STATE_VERSION,
        "last_sent_at": "" if last_sent_at is None else last_sent_at,
        "cards": dict(cards),
    }
    return json.dumps(payload, indent=2, sort_keys=True)


__all__ = [
    "CARD_HEADING",
    "DEFAULT_SOURCE",
    "DISCLAIMER_HEADING",
    "OBSERVE_BARS",
    "OBSERVE_EMAIL_TITLE",
    "OBSERVE_HORIZON",
    "OBSERVE_INTERVAL",
    "OBSERVE_RECENT_BARS",
    "OBSERVE_STATE_VERSION",
    "OBSERVE_SUBJECT",
    "OBSERVE_TIER_ORDER",
    "OBSERVE_TOP_N",
    "ObserveCard",
    "ObserveSource",
    "candidate_instruments",
    "card_key",
    "collect_cards",
    "compose_email",
    "digest_lines",
    "due_cards",
    "dump_observe_state",
    "funding_of",
    "load_bars",
    "parse_observe_state",
    "recent_sweeps",
    "render_block",
    "stamp_cards",
]
