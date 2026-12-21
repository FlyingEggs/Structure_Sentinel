"""按资产类路由日线源（卡 9-28）：只做取数 + 归一成 ``BarPoint``，不缓存、不落盘、不判定。

口径（卡 9-28 D6，逐字沿用既有卡）：

- ``crypto`` → Binance ``history.fetch_range``（``interval="1d"``，**丢弃未收盘末根**，同 9-17 ``_crypto_daily``）；
- ``us`` → 东财 → 腾讯（仅 market 105/106）→ 新浪（同 8-5 ``--bars-source auto`` 链），逐源失败原因带出；
- ``commodity`` → 新浪期货连续合约（``sina_futures``，如 ``RB0``）；
- 单源 / 双源失败不抛错：返回 ``FetchResult(bars=(), source=None, failures=(…))``，由调用方标 ``error``。
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any, Protocol

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services import history
from structure_sentinel.services.bars_pool import BarPoint, PoolEntry
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.binance import (
    HttpxJsonTransport,
    JsonTransport,
)
from structure_sentinel.services.sources.eastmoney_us import (
    EastmoneyUsClient,
    UsDailyRow,
)
from structure_sentinel.services.sources.http import HttpxTransport
from structure_sentinel.services.sources.sina_futures import SinaFuturesClient
from structure_sentinel.services.sources.sina_us import SinaUsClient
from structure_sentinel.services.sources.tencent_us import (
    SUFFIX_BY_MARKET,
    TencentUsClient,
)

WHERE = "bars_provider"
INTERVAL_DAY = "1d"
DAY_MS = 86_400_000
MS_PER_SECOND = 1000.0
CRYPTO_BUFFER_DAYS = 5
CRYPTO_MAX_PAGES = 2
TIMEOUT_S = 30.0
SOURCE_BINANCE = "binance"
SOURCE_EASTMONEY = "eastmoney"
SOURCE_TENCENT = "tencent"
SOURCE_SINA = "sina"
SOURCE_SINA_FUTURES = "sina_futures"


class HttpPort(Protocol):
    """拉日线要的三个端口（``HttpxTransport`` 天然满足；测试可注入替身）。"""

    def get_json(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Mapping[str, Any]: ...

    def get_json_value(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Any: ...

    def get_text(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> str: ...


class DailyRowLike(Protocol):
    """三家日线客户端的公共行形状（只读属性协议——行是冻结 dataclass）。"""

    @property
    def date(self) -> str: ...

    @property
    def open(self) -> float: ...

    @property
    def high(self) -> float: ...

    @property
    def low(self) -> float: ...

    @property
    def close(self) -> float: ...

    @property
    def volume(self) -> float: ...


@dataclass(frozen=True, slots=True)
class FetchResult:
    """一次取数结果：``bars`` 为空时 ``source=None`` 且 ``failures`` 非空（逐源原因）。"""

    bars: tuple[BarPoint, ...]
    source: str | None
    failures: tuple[str, ...]


def fetch_daily(  # noqa: PLR0913  # reason: 公开入口：池条目 + 取数参数 + 2 个可注入传输 + 超时，便于单测逐项替身
    entry: PoolEntry,
    *,
    count: int,
    now: datetime,
    transport: HttpPort | None = None,
    json_transport: JsonTransport | None = None,
    timeout_s: float = TIMEOUT_S,
) -> FetchResult:
    """按 ``entry.asset`` 路由取最近 ``count`` 根日线（``now`` 决定 as_of 与未收盘判定）。"""
    if count < 1:
        raise SnapshotValidationError(f"{WHERE}.count", "count 必须 ≥ 1")
    http: HttpPort = (
        transport if transport is not None else HttpxTransport(timeout_s=timeout_s)
    )
    match entry.asset:
        case "crypto":
            bars = _crypto(
                entry,
                count=count,
                now=now,
                transport=json_transport
                if json_transport is not None
                else HttpxJsonTransport(timeout_s),
            )
            return FetchResult(bars=bars, source=SOURCE_BINANCE, failures=())
        case "commodity":
            bars = _commodity(entry, count=count, transport=http)
            return FetchResult(bars=bars, source=SOURCE_SINA_FUTURES, failures=())
        case "us":
            return _us(entry, count=count, now=now, transport=http)
        case _:
            raise SnapshotValidationError(
                f"{WHERE}.asset", f"未知资产类：{entry.asset}"
            )


def _crypto(
    entry: PoolEntry, *, count: int, now: datetime, transport: JsonTransport
) -> tuple[BarPoint, ...]:
    now_ms = int(now.timestamp() * MS_PER_SECOND)
    request = history.FetchRequest(
        symbol=entry.symbol,
        interval=INTERVAL_DAY,
        start_ms=now_ms - (count + CRYPTO_BUFFER_DAYS) * DAY_MS,
        end_ms=now_ms,
        limit=history.PAGE_LIMIT,
        max_pages=CRYPTO_MAX_PAGES,
    )
    rows = history.fetch_range(transport, request)
    closed = [row for row in rows if row.open_time_ms + DAY_MS <= now_ms]
    bars = tuple(_from_history(row) for row in closed[-count:])
    if not bars:
        raise DataSourceError(f"{WHERE}.binance 已收盘日线为空：{entry.symbol}")
    return bars


def _from_history(row: history.HistoryRow) -> BarPoint:
    day = (
        datetime.fromtimestamp(row.open_time_ms / MS_PER_SECOND, tz=timezone.utc)
        .date()
        .isoformat()
    )
    return BarPoint(
        date=day,
        open=row.open,
        high=row.high,
        low=row.low,
        close=row.close,
        volume=row.volume,
    )


def _us(
    entry: PoolEntry, *, count: int, now: datetime, transport: HttpPort
) -> FetchResult:
    if entry.market is None:
        raise SnapshotValidationError(f"{WHERE}.market", "us 品种必须带 market")
    market = entry.market
    as_of = now.astimezone(timezone.utc).date()
    failures: list[str] = []
    for source in _us_chain(market):
        try:
            rows = _us_rows(
                source,
                entry,
                market=market,
                count=count,
                as_of=as_of,
                transport=transport,
            )
        except (DataSourceError, SnapshotValidationError, OSError, ValueError) as exc:
            failures.append(f"{source}: {type(exc).__name__}: {exc}")
            continue
        bars = tuple(_bar_of(row) for row in rows)
        if bars:
            return FetchResult(bars=bars, source=source, failures=())
        failures.append(f"{source}: 空日线")
    return FetchResult(bars=(), source=None, failures=tuple(failures))


def _us_chain(market: int) -> tuple[str, ...]:
    """auto 链：东财 → 腾讯（仅 105/106）→ 新浪（同 8-5 D12）。"""
    if market in SUFFIX_BY_MARKET:
        return (SOURCE_EASTMONEY, SOURCE_TENCENT, SOURCE_SINA)
    return (SOURCE_EASTMONEY, SOURCE_SINA)


def _us_rows(  # noqa: PLR0913  # reason: 内部派发：源名 + 池条目 + 请求参数(market/count/as_of) + 传输，逐项传参便于审计
    source: str,
    entry: PoolEntry,
    *,
    market: int,
    count: int,
    as_of: date,
    transport: HttpPort,
) -> tuple[UsDailyRow, ...]:
    match source:
        case "eastmoney":
            return EastmoneyUsClient(transport).fetch_daily_bars(
                entry.symbol, market, count, as_of=as_of
            )
        case "tencent":
            return TencentUsClient(transport).fetch_daily_bars(
                entry.symbol, market, count
            )
        case _:
            return SinaUsClient(transport).fetch_daily_bars(entry.symbol, count)


def _commodity(
    entry: PoolEntry, *, count: int, transport: HttpPort
) -> tuple[BarPoint, ...]:
    rows = SinaFuturesClient(transport).fetch_daily_bars(entry.symbol, count)
    bars = tuple(_bar_of(row) for row in rows)
    if not bars:
        raise DataSourceError(f"{WHERE}.sina_futures 日线为空：{entry.symbol}")
    return bars


def _bar_of(row: DailyRowLike) -> BarPoint:
    return BarPoint(
        date=row.date,
        open=row.open,
        high=row.high,
        low=row.low,
        close=row.close,
        volume=row.volume,
    )


__all__ = [
    "SOURCE_BINANCE",
    "SOURCE_EASTMONEY",
    "SOURCE_SINA",
    "SOURCE_SINA_FUTURES",
    "SOURCE_TENCENT",
    "TIMEOUT_S",
    "DailyRowLike",
    "FetchResult",
    "HttpPort",
    "fetch_daily",
]
