"""批量日线行情层的纯函数层（卡 9-28）：品种池 / 缓存序列化 / 合并 / 缺口检测。

口径（卡 9-28 D1..D5）：

- 池文件 `data/pools/watchlist.json`：`{"assets": {"crypto": [{"symbol"}], "us": [{"symbol", "market"}],
  "commodity": [{"symbol"}]}}`；`us` 的 `market ∈ {105,106,107}`（105 NASDAQ / 106 NYSE / 107 AMEX）；
  同资产类不允许重复 symbol（**不静默去重**）；
- 缓存 `<out-dir>/<asset>/<SYMBOL>.json`（本模块只负责序列化/解析，落盘与原子写由调用方做）；
- 合并：同 `date` 以新为准、按日期升序；
- 缺口：期望日历**是近似**（crypto 每天；us/commodity 周一至周五）——**不引入交易所节假日表**，
  节假日会显示为缺 K 线（已知误报，输出里写明）；**不填 0、不伪造日期**。

零 I/O、不取当前时间（`as_of` 由调用方传）。
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from structure_sentinel.models.errors import SnapshotValidationError

WHERE = "bars_pool"
ASSETS: tuple[str, ...] = ("crypto", "us", "commodity")
US_MARKETS: tuple[int, ...] = (105, 106, 107)
CACHE_VERSION = 1
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
DATE_LENGTH = 10
MAX_LISTED_DEFAULT = 20
STALE_TOLERANCE_DAYS = 3
WEEKDAYS: tuple[int, ...] = (0, 1, 2, 3, 4)
STATUS_OK = "OK"
STATUS_STALE = "STALE"
STATUS_GAPS = "GAPS"
STATUS_EMPTY = "EMPTY"
BAR_KEYS: tuple[str, ...] = ("open", "high", "low", "close", "volume")


@dataclass(frozen=True, slots=True)
class BarPoint:
    """一根日线（``date`` 为 ``YYYY-MM-DD``）。"""

    date: str
    open: float
    high: float
    low: float
    close: float
    volume: float


@dataclass(frozen=True, slots=True)
class PoolEntry:
    """品种池里的一个品种（``us`` 必带 ``market``；其余为 ``None``）。"""

    asset: str
    symbol: str
    market: int | None = None


@dataclass(frozen=True, slots=True)
class CachedBars:
    """缓存文件解析结果（``fetched_at`` 为 ISO8601 UTC 字符串）。"""

    asset: str
    symbol: str
    source: str
    fetched_at: str
    bars: tuple[BarPoint, ...]


@dataclass(frozen=True, slots=True)
class GapReport:
    """缺口与过期：``missing_dates`` 只列前 ``max_listed`` 个，余下数量在 ``missing_more``。"""

    missing_count: int
    missing_dates: tuple[str, ...]
    missing_more: int
    stale_days: int
    status: str


def parse_pool(payload: object) -> tuple[PoolEntry, ...]:
    """池文件 → 有序品种列表（crypto → us → commodity）；坏形状 / 重复 / 空池 → 报错。"""
    if not isinstance(payload, Mapping):
        raise SnapshotValidationError(f"{WHERE}.pool", "品种池必须是 JSON 对象")
    assets = payload.get("assets")
    if not isinstance(assets, Mapping):
        raise SnapshotValidationError(f"{WHERE}.assets", "assets 必须是 JSON 对象")
    unknown = sorted(str(key) for key in assets if key not in ASSETS)
    if unknown:
        raise SnapshotValidationError(
            f"{WHERE}.assets", f"未知资产类：{', '.join(unknown)}"
        )
    entries: list[PoolEntry] = []
    seen: set[tuple[str, str]] = set()
    for asset in ASSETS:
        rows = assets.get(asset)
        if rows is None:
            continue
        if not isinstance(rows, list):
            raise SnapshotValidationError(f"{WHERE}.assets.{asset}", "必须是数组")
        for index, row in enumerate(rows):
            entry = _pool_entry(asset, row, index)
            key = (entry.asset, entry.symbol)
            if key in seen:
                raise SnapshotValidationError(
                    f"{WHERE}.assets.{asset}[{index}].symbol",
                    f"重复品种：{entry.symbol}",
                )
            seen.add(key)
            entries.append(entry)
    if not entries:
        raise SnapshotValidationError(f"{WHERE}.pool", "品种池为空")
    return tuple(entries)


def _pool_entry(asset: str, row: object, index: int) -> PoolEntry:
    where = f"{WHERE}.assets.{asset}[{index}]"
    if not isinstance(row, Mapping):
        raise SnapshotValidationError(where, "每一条必须是 JSON 对象")
    symbol = row.get("symbol")
    if not isinstance(symbol, str) or not symbol.strip():
        raise SnapshotValidationError(f"{where}.symbol", "symbol 必须是非空字符串")
    code = symbol.strip().upper()
    if asset != "us":
        return PoolEntry(asset=asset, symbol=code)
    market = row.get("market")
    if (
        isinstance(market, bool)
        or not isinstance(market, int)
        or market not in US_MARKETS
    ):
        raise SnapshotValidationError(
            f"{where}.market", f"us 的 market 必须是 {US_MARKETS} 之一"
        )
    return PoolEntry(asset=asset, symbol=code, market=market)


def cache_relpath(entry: PoolEntry) -> Path:
    """缓存相对路径：``<asset>/<SYMBOL>.json``。"""
    return Path(entry.asset) / f"{entry.symbol}.json"


def dump_bars(
    entry: PoolEntry, bars: Sequence[BarPoint], *, source: str, fetched_at: str
) -> str:
    """缓存文件文本（键稳定、``sort_keys=True``、``ensure_ascii=False``、末尾换行）。"""
    payload: dict[str, Any] = {
        "version": CACHE_VERSION,
        "asset": entry.asset,
        "symbol": entry.symbol,
        "source": source,
        "fetched_at": fetched_at,
        "count": len(bars),
        "first": bars[0].date if bars else None,
        "last": bars[-1].date if bars else None,
        "bars": [_bar_payload(bar) for bar in bars],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def _bar_payload(bar: BarPoint) -> dict[str, Any]:
    return {
        "date": bar.date,
        "open": bar.open,
        "high": bar.high,
        "low": bar.low,
        "close": bar.close,
        "volume": bar.volume,
    }


def parse_bars(text: str, *, asset: str, symbol: str) -> CachedBars:
    """缓存文件 → ``CachedBars``；坏 JSON / 缺键 / 维度不符 → ``SnapshotValidationError``。"""
    try:
        payload = json.loads(text)
    except ValueError:
        raise SnapshotValidationError(f"{WHERE}.cache", "缓存不是合法 JSON") from None
    if not isinstance(payload, Mapping):
        raise SnapshotValidationError(f"{WHERE}.cache", "缓存必须是 JSON 对象")
    if payload.get("version") != CACHE_VERSION:
        raise SnapshotValidationError(
            f"{WHERE}.cache.version", f"version 必须是 {CACHE_VERSION}"
        )
    if payload.get("asset") != asset:
        raise SnapshotValidationError(
            f"{WHERE}.cache.asset", f"asset 不符：期望 {asset}"
        )
    if payload.get("symbol") != symbol:
        raise SnapshotValidationError(
            f"{WHERE}.cache.symbol", f"symbol 不符：期望 {symbol}"
        )
    source = payload.get("source")
    fetched_at = payload.get("fetched_at")
    if not isinstance(source, str) or not source.strip():
        raise SnapshotValidationError(
            f"{WHERE}.cache.source", "source 必须是非空字符串"
        )
    if not isinstance(fetched_at, str) or len(fetched_at) < DATE_LENGTH:
        raise SnapshotValidationError(
            f"{WHERE}.cache.fetched_at", "fetched_at 必须是 ISO8601 字符串"
        )
    rows = payload.get("bars")
    if not isinstance(rows, list):
        raise SnapshotValidationError(f"{WHERE}.cache.bars", "bars 必须是数组")
    bars = tuple(_bar(row, index) for index, row in enumerate(rows))
    return CachedBars(
        asset=asset, symbol=symbol, source=source, fetched_at=fetched_at, bars=bars
    )


def _bar(value: object, index: int) -> BarPoint:
    where = f"{WHERE}.cache.bars[{index}]"
    if not isinstance(value, Mapping):
        raise SnapshotValidationError(where, "每根 K 线必须是 JSON 对象")
    day = value.get("date")
    if not isinstance(day, str) or DATE_PATTERN.match(day) is None:
        raise SnapshotValidationError(
            f"{where}.date", f"date 必须是 YYYY-MM-DD：{day!r}"
        )
    numbers = {key: _number(value.get(key), f"{where}.{key}") for key in BAR_KEYS}
    return BarPoint(
        date=day,
        open=numbers["open"],
        high=numbers["high"],
        low=numbers["low"],
        close=numbers["close"],
        volume=numbers["volume"],
    )


def _number(value: object, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SnapshotValidationError(where, "必须是数字")
    return float(value)


def merge_bars(
    old: Sequence[BarPoint], new: Sequence[BarPoint]
) -> tuple[BarPoint, ...]:
    """按 ``date`` 合并：同一天以 ``new`` 为准，结果按日期升序。"""
    merged: dict[str, BarPoint] = {item.date: item for item in old}
    merged.update({item.date: item for item in new})
    return tuple(merged[key] for key in sorted(merged))


def detect_gaps(
    bars: Sequence[BarPoint],
    *,
    asset: str,
    as_of: str,
    max_listed: int = MAX_LISTED_DEFAULT,
    stale_tolerance_days: int = STALE_TOLERANCE_DAYS,
) -> GapReport:
    """缺口与过期检测（期望日历近似：crypto 每天，us/commodity 周一至周五）。"""
    if not isinstance(as_of, str) or DATE_PATTERN.match(as_of) is None:
        raise SnapshotValidationError(
            f"{WHERE}.as_of", f"as_of 必须是 YYYY-MM-DD：{as_of!r}"
        )
    if asset not in ASSETS:
        raise SnapshotValidationError(f"{WHERE}.asset", f"未知资产类：{asset}")
    if not bars:
        return GapReport(
            missing_count=0,
            missing_dates=(),
            missing_more=0,
            stale_days=0,
            status=STATUS_EMPTY,
        )
    first = date.fromisoformat(bars[0].date)
    last = date.fromisoformat(bars[-1].date)
    have = {bar.date for bar in bars}
    missing: list[str] = []
    cursor = first
    while cursor <= last:
        day = cursor.isoformat()
        if day not in have and _expected(asset, cursor):
            missing.append(day)
        cursor += timedelta(days=1)
    stale_days = max(0, (date.fromisoformat(as_of) - last).days)
    if stale_days > stale_tolerance_days:
        status = STATUS_STALE
    elif missing:
        status = STATUS_GAPS
    else:
        status = STATUS_OK
    listed = tuple(missing[:max_listed])
    return GapReport(
        missing_count=len(missing),
        missing_dates=listed,
        missing_more=len(missing) - len(listed),
        stale_days=stale_days,
        status=status,
    )


def _expected(asset: str, day: date) -> bool:
    """期望交易日（近似）：crypto 每天；us/commodity 周一至周五（不含节假日表）。"""
    if asset == "crypto":
        return True
    return day.weekday() in WEEKDAYS


__all__ = [
    "ASSETS",
    "BAR_KEYS",
    "CACHE_VERSION",
    "MAX_LISTED_DEFAULT",
    "STALE_TOLERANCE_DAYS",
    "US_MARKETS",
    "WEEKDAYS",
    "BarPoint",
    "CachedBars",
    "GapReport",
    "PoolEntry",
    "cache_relpath",
    "detect_gaps",
    "dump_bars",
    "merge_bars",
    "parse_bars",
    "parse_pool",
]
