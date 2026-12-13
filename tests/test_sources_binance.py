"""Binance 公共 K 线：映射规则 + 请求接线（零网络）。"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import httpx
import pytest

from structure_sentinel.models.contracts import PriceBar
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources import binance as binance_module
from structure_sentinel.services.sources.binance import (
    BinanceClient,
    HttpxJsonTransport,
    map_bars,
)

ROW = ["1797148800000", "48656.86", "48656.86", "48200.00", "48241.74", "592.20812"]
ATTEMPTS = 3
TIMEOUT = 5.0
ACCEPT = {"accept": "application/json"}
LONG_BODY = 500
TRUNCATED = 120


class FakeTransport:
    """记录请求并返回预置 payload 的传输替身。"""

    def __init__(self, payload: object) -> None:
        self._payload = payload
        self.calls: list[tuple[str, dict[str, str]]] = []
        self.headers: list[dict[str, str]] = []

    def get_raw(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Any:
        self.calls.append((url, dict(params)))
        self.headers.append(dict(headers))
        return self._payload


def test_map_bars_translates_ohlcv() -> None:
    """列顺序必须按官方文档：high=2 / low=3 / close=4 / volume=5。"""
    bars = map_bars([ROW])

    assert bars == (
        PriceBar(close=48241.74, volume=592.20812, high=48656.86, low=48200.0),
    )


@pytest.mark.parametrize("payload", [[], {"data": []}, "rows", 42])
def test_map_bars_rejects_bad_payload(payload: object) -> None:
    """空数组 / 非数组 / 空对象都必须报错（不能当成 0 根 K 线）。"""
    with pytest.raises(DataSourceError, match=r"必须是数组|为空数组"):
        map_bars(payload)


def test_map_bars_names_the_two_failure_modes() -> None:
    """两种失败要能区分：非数组 vs 空数组（否则排障只能猜）。"""
    with pytest.raises(DataSourceError) as not_array:
        map_bars(42)
    with pytest.raises(DataSourceError) as empty:
        map_bars([])

    assert "必须是数组" in str(not_array.value)
    assert "为空数组" in str(empty.value)


@pytest.mark.parametrize(
    ("row", "fragment"),
    [
        (["1797148800000", "1", "2"], "必须是长度"),
        ("abcdefgh", "必须是长度"),
        (["1797148800000", "1", "2", "3", "not-a-number", "5"], "[0].close"),
        (["1797148800000", "1", "2", "3", "4", None], "[0].volume"),
        (["1797148800000", "1", None, "3", "4", "5"], "[0].high"),
        (["1797148800000", "1", "2", None, "4", "5"], "[0].low"),
    ],
)
def test_map_bars_rejects_bad_rows(row: object, fragment: str) -> None:
    """行长度不足、整行是字符串、字段非数值，都要报出精确位置。"""
    with pytest.raises(DataSourceError) as error:
        map_bars([row])

    assert fragment in str(error.value)


def test_fetch_klines_wiring() -> None:
    """请求接线：路径、symbol、interval、limit 必须正确。"""
    transport = FakeTransport([ROW])

    BinanceClient(transport).fetch_klines("BTCUSDT", limit=100)

    url, params = transport.calls[0]
    assert url.endswith("/api/v3/klines")
    assert params["symbol"] == "BTCUSDT"
    assert params["interval"] == "1h"
    assert params["limit"] == "100"
    assert transport.headers[0] == ACCEPT


def test_fetch_klines_custom_base_url() -> None:
    """base_url 可注入（本地替身/镜像用）。"""
    transport = FakeTransport([ROW])

    BinanceClient(transport, base_url="https://mirror.test").fetch_klines("BTCUSDT")

    assert transport.calls[0][0].startswith("https://mirror.test")


def test_fetch_klines_retries_then_raises() -> None:
    """重试用尽后抛错，且**原始的**错误要保留（不许换成笼统的信息）。"""

    class Boom:
        def __init__(self) -> None:
            self.calls = 0

        def get_raw(self, url: str, *, params: Any, headers: Any) -> Any:
            self.calls += 1
            raise DataSourceError("boom")

    transport = Boom()

    with pytest.raises(DataSourceError) as error:
        BinanceClient(transport, attempts=ATTEMPTS).fetch_klines("BTCUSDT")

    assert transport.calls == ATTEMPTS
    assert str(error.value) == "boom"


def _client_with(response: httpx.Response) -> httpx.Client:
    """把固定响应包成注入用客户端（不触网）。"""
    return httpx.Client(transport=httpx.MockTransport(lambda request: response))


def test_transport_reads_json_array() -> None:
    """合法响应直接返回解析后的 JSON（数组）。"""
    transport = HttpxJsonTransport(client=_client_with(httpx.Response(200, json=[ROW])))

    assert transport.get_raw("https://x.test/k", params={}, headers={}) == [ROW]


def test_transport_rejects_non_200() -> None:
    """非 200 必须变成 DataSourceError（带状态码），不许当成功。"""
    transport = HttpxJsonTransport(
        client=_client_with(httpx.Response(429, text="rate limited"))
    )

    with pytest.raises(DataSourceError, match="429"):
        transport.get_raw("https://x.test/k", params={}, headers={})


def test_transport_rejects_broken_json() -> None:
    """响应不是 JSON 也要收敛成 DataSourceError。"""
    transport = HttpxJsonTransport(
        client=_client_with(httpx.Response(200, text="<html>"))
    )

    with pytest.raises(DataSourceError, match="不是合法 JSON"):
        transport.get_raw("https://x.test/k", params={}, headers={})


def test_transport_wraps_http_errors() -> None:
    """网络层异常（httpx.HTTPError）必须被包成 DataSourceError。"""

    def _boom(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route", request=request)

    client = httpx.Client(transport=httpx.MockTransport(_boom))
    transport = HttpxJsonTransport(client=client)

    with pytest.raises(DataSourceError, match="transport 失败"):
        transport.get_raw("https://x.test/k", params={}, headers={})


def test_default_transport_calls_module_get(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """未注入客户端时走 ``httpx.get``，且超时/参数/头都要传下去。"""
    seen: dict[str, Any] = {}

    def _fake_get(url: str, **kwargs: Any) -> httpx.Response:
        seen["url"] = url
        seen.update(kwargs)
        return httpx.Response(200, json=[ROW])

    monkeypatch.setattr(binance_module.httpx, "get", _fake_get)
    transport = HttpxJsonTransport(timeout=TIMEOUT)

    payload = transport.get_raw(
        "https://x.test/k", params={"limit": "1"}, headers=ACCEPT
    )

    assert payload == [ROW]
    assert seen["url"] == "https://x.test/k"
    assert seen["timeout"] == TIMEOUT
    assert seen["params"] == {"limit": "1"}
    assert seen["headers"] == ACCEPT


def test_status_message_truncates_body_to_120() -> None:
    """错误信息只截 120 个字符（否则会把整页 HTML 灌进日志）。"""
    body = "x" * LONG_BODY
    transport = HttpxJsonTransport(client=_client_with(httpx.Response(500, text=body)))

    with pytest.raises(DataSourceError) as error:
        transport.get_raw("https://x.test/k", params={}, headers={})

    message = str(error.value)
    assert message.endswith("x" * TRUNCATED)
    assert "x" * (TRUNCATED + 1) not in message


def test_zero_attempts_raises_without_calling_transport() -> None:
    """attempts=0 时立刻报错（不能返回空元组假装没数据）。"""
    transport = FakeTransport([ROW])

    with pytest.raises(DataSourceError, match="取数失败"):
        BinanceClient(transport, attempts=0).fetch_klines("BTCUSDT")

    assert transport.calls == []


@pytest.mark.parametrize("payload", [b"raw-bytes", "text"])
def test_map_bars_rejects_string_like(payload: object) -> None:
    """字符串/字节是 Sequence，必须显式排除（否则会被逐字符解析）。"""
    with pytest.raises(DataSourceError):
        map_bars(payload)


def test_injected_client_receives_params_and_headers() -> None:
    """注入客户端时也必须把 params/headers 传下去（否则服务端按默认返回）。"""
    seen: dict[str, Any] = {}

    def _handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        return httpx.Response(200, json=[ROW])

    client = httpx.Client(transport=httpx.MockTransport(_handler))
    transport = HttpxJsonTransport(client=client)

    transport.get_raw("https://x.test/k", params={"symbol": "BTCUSDT"}, headers=ACCEPT)

    assert "symbol=BTCUSDT" in str(seen["url"])
