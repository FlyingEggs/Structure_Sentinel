"""Binance 合约公共端点：资金费率 / 持仓量 / taker 买卖 / 多空比（**无需 key**）。

为什么不用 CoinGlass：卡 7-2 实测免费档对 L4 相关端点一律返回 `Upgrade plan`。
Binance `fapi` 公共端点是免费的，但**给不了强平占比与 ETF 净流入**——
那两项在本仓一律留 ``None``，由 ``services.funding_flow`` 降级说明，**绝不填 0**。

口径：
- ``funding_rate`` 取 ``premiumIndex.lastFundingRate``（8 小时结算一次的小数，如 -0.0035）；
- ``cvd`` 用 ``takerlongshortRatio`` 的 ``Σ(buyVol − sellVol)`` 表达，**是代理**（附 ``cvd_proxy=True``）；
- ``open_interest_change_pct`` 需要**两个时间点**；只有一个点时返回 ``None``（不许当 0）。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.binance import (
    DEFAULT_ATTEMPTS,
    HttpxJsonTransport,
    JsonTransport,
    fetch_json,
)

DEFAULT_BASE_URL = "https://fapi.binance.com"
PREMIUM_PATH = "/fapi/v1/premiumIndex"
OI_HIST_PATH = "/futures/data/openInterestHist"
TAKER_PATH = "/futures/data/takerlongshortRatio"
LONG_SHORT_PATH = "/futures/data/globalLongShortAccountRatio"
INTERVAL = "1h"
OI_WINDOW = 2
TAKER_WINDOW = 5
LONG_SHORT_WINDOW = 24
PERCENT = 100.0
WHERE = "binance.futures"


class BinanceFuturesClient:
    """合约资金面取数：只翻译字段，不做任何判定。"""

    def __init__(
        self,
        transport: JsonTransport | None = None,
        *,
        base_url: str = DEFAULT_BASE_URL,
        attempts: int = DEFAULT_ATTEMPTS,
    ) -> None:
        self._transport = transport or HttpxJsonTransport()
        self._base_url = base_url
        self._attempts = attempts

    def funding_rate(self, symbol: str) -> float:
        """当前资金费率（小数，正=多头付费）。"""
        payload = self._get(PREMIUM_PATH, {"symbol": symbol})
        return funding_of(payload)

    def open_interest_usd(self, symbol: str) -> tuple[float, ...]:
        """最近 ``OI_WINDOW`` 个周期的持仓量（USD 名义额，按服务端顺序：旧 → 新）。"""
        payload = self._get(
            OI_HIST_PATH,
            {"symbol": symbol, "period": INTERVAL, "limit": str(OI_WINDOW)},
        )
        return oi_values(payload)

    def taker_delta(self, symbol: str) -> float:
        """``Σ(buyVol − sellVol)``：主动买卖差（CVD 代理）。"""
        payload = self._get(
            TAKER_PATH,
            {"symbol": symbol, "period": INTERVAL, "limit": str(TAKER_WINDOW)},
        )
        return taker_delta(payload)

    def taker_ratio(self, symbol: str) -> float:
        """最近一个周期的 taker 买卖比。"""
        payload = self._get(
            TAKER_PATH,
            {"symbol": symbol, "period": INTERVAL, "limit": "1"},
        )
        return taker_ratio(payload)

    def long_short_ratio(self, symbol: str) -> float:
        """全市场账户多空比（>1 多头账户更多）。"""
        payload = self._get(
            LONG_SHORT_PATH,
            {"symbol": symbol, "period": INTERVAL, "limit": "1"},
        )
        return long_short_of(payload)

    def long_short_history(
        self, symbol: str, *, limit: int = LONG_SHORT_WINDOW
    ) -> tuple[float, ...]:
        """最近 ``limit`` 期的全市场账户多空比（旧 → 新），供 L3.6 算分位（卡 7-4）。"""
        payload = self._get(
            LONG_SHORT_PATH,
            {"symbol": symbol, "period": INTERVAL, "limit": str(limit)},
        )
        return long_short_values(payload)

    def _get(self, path: str, params: Mapping[str, str]) -> object:
        return fetch_json(
            self._transport,
            f"{self._base_url}{path}",
            params=params,
            attempts=self._attempts,
        )


def funding_of(payload: object) -> float:
    """``premiumIndex`` → ``lastFundingRate``。"""
    mapping = _mapping(payload, f"{WHERE}.premium")
    return _number(mapping.get("lastFundingRate"), f"{WHERE}.lastFundingRate")


def oi_values(payload: object) -> tuple[float, ...]:
    """``openInterestHist`` → 每期 ``sumOpenInterestValue``（USD）。"""
    rows = _sequence(payload, f"{WHERE}.openInterestHist")
    values: list[float] = []
    for index, row in enumerate(rows):
        where = f"{WHERE}.oi[{index}].sumOpenInterestValue"
        mapping = _mapping(row, f"{WHERE}.oi[{index}]")
        values.append(_number(mapping.get("sumOpenInterestValue"), where))
    return tuple(values)


def taker_delta(payload: object) -> float:
    """``takerlongshortRatio`` → ``Σ(buyVol − sellVol)``（CVD 代理）。"""
    rows = _sequence(payload, f"{WHERE}.taker")
    deltas: list[float] = []
    for index, row in enumerate(rows):
        where = f"{WHERE}.taker[{index}]"
        mapping = _mapping(row, where)
        buy = _number(mapping.get("buyVol"), f"{where}.buyVol")
        sell = _number(mapping.get("sellVol"), f"{where}.sellVol")
        deltas.append(buy - sell)
    return sum(deltas)


def taker_ratio(payload: object) -> float:
    """``takerlongshortRatio`` → 最近一期的 ``buySellRatio``。"""
    rows = _sequence(payload, f"{WHERE}.taker")
    mapping = _mapping(rows[-1], f"{WHERE}.taker[0]")
    return _number(mapping.get("buySellRatio"), f"{WHERE}.taker[0].buySellRatio")


def long_short_of(payload: object) -> float:
    """``globalLongShortAccountRatio`` → 最近一期的 ``longShortRatio``。"""
    rows = _sequence(payload, f"{WHERE}.longShort")
    mapping = _mapping(rows[-1], f"{WHERE}.longShort[0]")
    ratio = mapping.get("longShortRatio")
    return _number(ratio, f"{WHERE}.longShort[0].longShortRatio")


def long_short_values(payload: object) -> tuple[float, ...]:
    """``globalLongShortAccountRatio`` → 每期 ``longShortRatio``（旧 → 新）。"""
    rows = _sequence(payload, f"{WHERE}.longShort")
    values: list[float] = []
    for index, row in enumerate(rows):
        where = f"{WHERE}.longShort[{index}]"
        mapping = _mapping(row, where)
        values.append(_number(mapping.get("longShortRatio"), f"{where}.longShortRatio"))
    return tuple(values)


def change_pct(values: Sequence[float]) -> float | None:
    """两点变化率（%）：不足两点或基期为 0 → ``None``（不许编造 0）。"""
    if len(values) < OI_WINDOW or values[0] == 0.0:
        return None
    return (values[-1] / values[0] - 1.0) * PERCENT


def _mapping(value: object, where: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise DataSourceError(f"{where} 必须是 JSON 对象")
    return value


def _sequence(value: object, where: str) -> Sequence[Any]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        raise DataSourceError(f"{where} 必须是数组")
    if not value:
        raise DataSourceError(f"{where} 为空数组：没有数据可用")
    return value


def _number(value: object, where: str) -> float:
    """Binance 把数值写成字符串；非数值一律报错，**禁止填 0**。"""
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise DataSourceError(f"{where} 必须是数值，收到：{value!r}")
    try:
        return float(value)
    except ValueError as exc:
        raise DataSourceError(f"{where} 无法解析为数值：{value!r}") from exc
