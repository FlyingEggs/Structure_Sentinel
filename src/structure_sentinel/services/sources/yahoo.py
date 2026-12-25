"""Yahoo 图表日线报价（卡 9-48 D7）：外盘期货（WTI ``CL=F``）→ 与 metal 同形 quote。

口径（实测 2026-12-25 本机 200）：

- 源：``https://query1.finance.yahoo.com/v8/finance/chart/<symbol>?range=5d&interval=1d``（免费，要浏览器 UA）；
- 响应：``chart.result[0]`` → ``timestamp[]``（**秒**）+ ``indicators.quote[0].{open,high,low,close,volume}[]``，
  三列**并行数组**，末几格可能是 ``null``（当日未成交/未收盘）；
- 取**最后一根 close 非空**的 bar 作报价：``trade_date`` = 该 bar 的 UTC 日期，``last`` = close；
- 缺 ``chart.result`` / 空数组 / 该 bar 的价格不是数值 ⇒ ``DataSourceError``（不猜、不填 0）。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.base import DataSourceBase
from structure_sentinel.services.sources.http import HttpTransport

DEFAULT_BASE_URL = "https://query1.finance.yahoo.com"
CHART_PATH = "/v8/finance/chart"
DEFAULT_RANGE = "5d"
DEFAULT_INTERVAL = "1d"
# 卡 9-56：多根日线（`6mo` ≈ 126 个交易日，够 100 根 bars_required）
BARS_RANGE = "6mo"
BARS_INTERVAL = "1d"
DEFAULT_ATTEMPTS = 3
DEFAULT_CACHE_TTL_S = 0.0
HEADERS = {"accept": "application/json", "user-agent": "Mozilla/5.0"}
WHERE = "yahoo"
SOURCE_PREFIX = "yahoo:"
MS_PER_SECOND = 1000.0
QUOTE_FIELDS: tuple[str, ...] = ("open", "high", "low", "close", "volume")


@dataclass(frozen=True, slots=True)
class YahooBar:
    """一根 Yahoo 日线（字段全部必填：任一缺失的 bar 会被跳过，不猜）。"""

    day: str
    open: float
    high: float
    low: float
    close: float
    volume: float


class YahooChartClient(DataSourceBase):
    """Yahoo 图表的日线报价（外盘期货，卡 9-48 D7）。"""

    def __init__(
        self,
        transport: HttpTransport,
        *,
        base_url: str = DEFAULT_BASE_URL,
        attempts: int = DEFAULT_ATTEMPTS,
        cache_ttl_s: float = DEFAULT_CACHE_TTL_S,
    ) -> None:
        super().__init__(transport, attempts=attempts, cache_ttl_s=cache_ttl_s)
        self._base_url = base_url

    def fetch(self, symbol: str) -> Mapping[str, Any]:
        """取回某代码（``CL=F``）最近一根日线 → 与 metal 同形的报价字典。"""
        payload = self.get_json(
            f"{self._base_url}{CHART_PATH}/{symbol}",
            params={"range": DEFAULT_RANGE, "interval": DEFAULT_INTERVAL},
            headers=dict(HEADERS),
        )
        return quote_from_chart(payload, symbol=symbol)

    def fetch_daily_bars(self, symbol: str, count: int) -> tuple[YahooBar, ...]:
        """卡 9-56：最近 ``count`` 根日线（升序）；坏包装 / 一根都算不出 → ``DataSourceError``。"""
        if count < 1:
            raise DataSourceError(f"{WHERE}.count 必须 ≥ 1：{count}")
        payload = self.get_json(
            f"{self._base_url}{CHART_PATH}/{symbol}",
            params={"range": BARS_RANGE, "interval": BARS_INTERVAL},
            headers=dict(HEADERS),
        )
        return bars_from_chart(payload, symbol=symbol, count=count)


def quote_from_chart(payload: Mapping[str, Any], *, symbol: str) -> Mapping[str, Any]:
    """``chart.result[0]`` 的并行数组 → 报价；取最后一根 close 非空的 bar。"""
    result = _result_of(payload, symbol)
    stamps = _sequence(result.get("timestamp"), f"{WHERE}.timestamp")
    quote_arrays = _quote_arrays(result, symbol)
    for index in range(len(stamps) - 1, -1, -1):
        close = _cell(quote_arrays, "close", index)
        if close is None:
            continue
        return {
            "name": symbol,
            "trade_date": _day_of(stamps[index], symbol),
            "open": _required(quote_arrays, "open", index, symbol),
            "last": close,
            "high": _required(quote_arrays, "high", index, symbol),
            "low": _required(quote_arrays, "low", index, symbol),
            "volume": _required(quote_arrays, "volume", index, symbol),
            "source": f"{SOURCE_PREFIX}{symbol}",
        }
    raise DataSourceError(f"{WHERE}.{symbol} 没有收盘价非空的 bar")


def bars_from_chart(
    payload: Mapping[str, Any], *, symbol: str, count: int
) -> tuple[YahooBar, ...]:
    """``chart.result[0]`` 的并行数组 → 最近 ``count`` 根日线（升序）。"""
    result = _result_of(payload, symbol)
    stamps = _sequence(result.get("timestamp"), f"{WHERE}.timestamp")
    quote_arrays = _quote_arrays(result, symbol)
    bars: list[YahooBar] = []
    for index in range(len(stamps)):
        bar = _bar_at(quote_arrays, index, stamps[index], symbol)
        if bar is not None:
            bars.append(bar)
    if not bars:
        raise DataSourceError(f"{WHERE}.{symbol} 没有可用的日线（OHLCV 全缺）")
    return tuple(bars[-count:])


def _bar_at(
    arrays: Mapping[str, Any], index: int, stamp: object, symbol: str
) -> YahooBar | None:
    """第 ``index`` 根 bar；任一 OHLCV 格子为空 → ``None``（跳过，不填 0）。"""
    open_ = _cell(arrays, "open", index)
    high = _cell(arrays, "high", index)
    low = _cell(arrays, "low", index)
    close = _cell(arrays, "close", index)
    volume = _cell(arrays, "volume", index)
    if open_ is None or high is None or low is None or close is None or volume is None:
        return None
    return YahooBar(
        day=_day_of(stamp, symbol),
        open=open_,
        high=high,
        low=low,
        close=close,
        volume=volume,
    )


def _result_of(payload: Mapping[str, Any], symbol: str) -> Mapping[str, Any]:
    chart = payload.get("chart")
    if not isinstance(chart, Mapping):
        raise DataSourceError(f"{WHERE}.chart 必须是 JSON 对象")
    results = chart.get("result")
    if not isinstance(results, Sequence) or isinstance(results, (str, bytes)):
        raise DataSourceError(f"{WHERE}.chart.result 必须是数组：{symbol}")
    if not results or not isinstance(results[0], Mapping):
        raise DataSourceError(f"{WHERE}.chart.result 为空：{symbol}")
    return results[0]


def _quote_arrays(result: Mapping[str, Any], symbol: str) -> Mapping[str, Any]:
    indicators = result.get("indicators")
    if not isinstance(indicators, Mapping):
        raise DataSourceError(f"{WHERE}.indicators 必须是 JSON 对象：{symbol}")
    quotes = indicators.get("quote")
    if not isinstance(quotes, Sequence) or isinstance(quotes, (str, bytes)):
        raise DataSourceError(f"{WHERE}.indicators.quote 必须是数组：{symbol}")
    if not quotes or not isinstance(quotes[0], Mapping):
        raise DataSourceError(f"{WHERE}.indicators.quote 为空：{symbol}")
    return quotes[0]


def _sequence(value: object, where: str) -> Sequence[Any]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        raise DataSourceError(f"{where} 必须是数组")
    return value


def _cell(arrays: Mapping[str, Any], name: str, index: int) -> float | None:
    """并行数组第 ``index`` 格（``None`` = 该格空）。"""
    column = arrays.get(name)
    if not isinstance(column, Sequence) or isinstance(column, (str, bytes)):
        raise DataSourceError(f"{WHERE}.indicators.quote.{name} 必须是数组")
    if index >= len(column):
        return None
    raw = column[index]
    if raw is None:
        return None
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise DataSourceError(f"{WHERE}.{name}[{index}] 必须是数值：{raw!r}")
    return float(raw)


def _required(arrays: Mapping[str, Any], name: str, index: int, symbol: str) -> float:
    value = _cell(arrays, name, index)
    if value is None:
        raise DataSourceError(f"{WHERE}.{symbol} [{index}].{name} 缺失")
    return value


def _day_of(stamp: object, symbol: str) -> str:
    """时间戳（秒，可为浮点）→ UTC 日期 ``YYYY-MM-DD``。"""
    if isinstance(stamp, bool) or not isinstance(stamp, (int, float)):
        raise DataSourceError(f"{WHERE}.timestamp 非数值：{stamp!r}（{symbol}）")
    moment = datetime.fromtimestamp(stamp, tz=timezone.utc)
    return moment.date().isoformat()
