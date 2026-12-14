"""Binance 公共行情：只取 K 线并翻译成 ``PriceBar``（**无需 API key**）。

为什么不用 CoinGlass/CoinGecko：Binance 官方公共数据域（`data-api.binance.vision`）
免费、无限、无鉴权，且给的是**交易所原始 1h K 线**（500 根/次），精度高于聚合商的受限粒度。

为什么单独一个传输端口：K 线响应是**数组**，而项目既有的 ``HttpTransport.get_json``
约定返回对象（Mapping）。这里用 ``JsonTransport.get_raw`` 接受任意 JSON，
避免为了一条端点去改动全项目共用的传输契约。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Protocol

import httpx

from structure_sentinel.models.contracts import PriceBar
from structure_sentinel.services.sources import DataSourceError

DEFAULT_BASE_URL = "https://data-api.binance.vision"
KLINES_PATH = "/api/v3/klines"
INTERVAL = "1h"
DEFAULT_LIMIT = 100
DEFAULT_ATTEMPTS = 3
TIMEOUT_S = 20.0
HTTP_OK = 200
ACCEPT_JSON = {"accept": "application/json"}

WHERE = "binance.klines"
# klines 每行的列顺序由官方文档固定：用具名常量避免裸下标
COL_HIGH = 2
COL_LOW = 3
COL_CLOSE = 4
COL_VOLUME = 5
ROW_MIN_LENGTH = 6


class JsonTransport(Protocol):
    """最小传输端口：返回任意 JSON（数组或对象）。"""

    def get_raw(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Any:
        """GET 并返回解析后的 JSON。"""
        ...


class HttpxJsonTransport:
    """默认传输：带超时；非 200 一律收敛成 ``DataSourceError``。

    ``client`` 可注入（``httpx.MockTransport``），这样非 200 / 坏 JSON 分支也能离线测到。
    """

    def __init__(
        self, timeout: float = TIMEOUT_S, *, client: httpx.Client | None = None
    ) -> None:
        self._timeout = timeout
        self._client = client

    def get_raw(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Any:
        try:
            response = self._request(url, params=params, headers=headers)
        except httpx.HTTPError as exc:
            raise DataSourceError(f"{WHERE}.transport 失败：{exc}") from exc
        if response.status_code != HTTP_OK:
            raise DataSourceError(
                f"{WHERE}.status 返回 {response.status_code}：{response.text[:120]}"
            )
        try:
            return response.json()
        except ValueError as exc:
            raise DataSourceError(f"{WHERE}.json 响应不是合法 JSON：{exc}") from exc

    def _request(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> httpx.Response:
        """默认走模块级 ``httpx.get``（自带连接关闭）；注入客户端时走注入的那个。"""
        options: dict[str, Any] = {
            "params": dict(params),
            "headers": dict(headers),
            "timeout": self._timeout,
        }
        if self._client is None:
            return httpx.get(url, **options)
        return self._client.get(url, **options)


class BinanceClient:
    """K 线客户端：只做"取数 + 翻译"，不含任何判定。"""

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

    def fetch_klines(
        self, symbol: str, *, interval: str = INTERVAL, limit: int = DEFAULT_LIMIT
    ) -> tuple[PriceBar, ...]:
        """拉最近 ``limit`` 根 K 线（升序）；重试用尽后抛 ``DataSourceError``。"""
        params = {"symbol": symbol, "interval": interval, "limit": str(limit)}
        url = f"{self._base_url}{KLINES_PATH}"
        return map_bars(
            fetch_json(self._transport, url, params=params, attempts=self._attempts)
        )


def fetch_json(
    transport: JsonTransport,
    url: str,
    *,
    params: Mapping[str, str],
    attempts: int = DEFAULT_ATTEMPTS,
) -> Any:
    """GET 任意 JSON（数组或对象）并重试；失败抛**最后一次**的 ``DataSourceError``。

    卡 7-2：合约端点也返回数组，所以把「重试 + 头部」收敛到这一处，避免每个客户端抄一遍。
    """
    last: DataSourceError | None = None
    for _ in range(attempts):
        try:
            return transport.get_raw(url, params=params, headers=ACCEPT_JSON)
        except DataSourceError as exc:
            last = exc
    raise last if last is not None else DataSourceError(f"{WHERE} 取数失败")


def map_bars(payload: object) -> tuple[PriceBar, ...]:
    """把 Binance klines 数组翻译成 ``PriceBar``（升序，保持服务端顺序）。"""
    if not isinstance(payload, Sequence) or isinstance(payload, (str, bytes)):
        raise DataSourceError(f"{WHERE} 必须是数组")
    if not payload:
        raise DataSourceError(f"{WHERE} 为空数组：没有 K 线，不能当作 0 根")
    return tuple(_bar(row, index) for index, row in enumerate(payload))


def _bar(row: object, index: int) -> PriceBar:
    if (
        not isinstance(row, Sequence)
        or isinstance(row, (str, bytes))
        or len(row) < ROW_MIN_LENGTH
    ):
        raise DataSourceError(f"{WHERE}[{index}] 必须是长度 ≥{ROW_MIN_LENGTH} 的数组")
    return PriceBar(
        close=_number(row[COL_CLOSE], f"{WHERE}[{index}].close"),
        volume=_number(row[COL_VOLUME], f"{WHERE}[{index}].volume"),
        high=_number(row[COL_HIGH], f"{WHERE}[{index}].high"),
        low=_number(row[COL_LOW], f"{WHERE}[{index}].low"),
    )


def _number(value: object, where: str) -> float:
    """Binance 把数值写成字符串；非数值一律报错，**禁止填 0**。"""
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise DataSourceError(f"{where} 必须是数值，收到：{value!r}")
    try:
        return float(value)
    except ValueError as exc:
        raise DataSourceError(f"{where} 无法解析为数值：{value!r}") from exc
