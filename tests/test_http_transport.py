"""HTTP 传输层：用 httpx.MockTransport 覆盖真实代码路径（不联网）。"""

from __future__ import annotations

from collections.abc import Callable

import httpx
import pytest

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.http import HttpxTransport

Handler = Callable[[httpx.Request], httpx.Response]


def _transport(handler: Handler) -> HttpxTransport:
    return HttpxTransport(client=httpx.Client(transport=httpx.MockTransport(handler)))


def test_get_json_returns_mapping() -> None:
    """正常响应返回 JSON 对象。"""
    transport = _transport(lambda request: httpx.Response(200, json={"ok": True}))

    payload = transport.get_json(
        "https://example.test/x", params={"a": "b"}, headers={"k": "v"}
    )

    assert payload == {"ok": True}


@pytest.mark.parametrize("status", [401, 429, 500])
def test_http_status_error_becomes_data_source_error(status: int) -> None:
    """鉴权失败、限频、服务端错误统一收敛成 DataSourceError。"""
    transport = _transport(lambda request: httpx.Response(status))

    with pytest.raises(DataSourceError, match=str(status)):
        transport.get_json("https://example.test/x", params={}, headers={})


def test_network_error_becomes_data_source_error() -> None:
    """连接失败也必须收敛成 DataSourceError。"""

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("boom", request=request)

    transport = _transport(handler)

    with pytest.raises(DataSourceError, match="网络请求失败"):
        transport.get_json("https://example.test/x", params={}, headers={})


def test_non_object_payload_is_rejected() -> None:
    """响应不是 JSON 对象时拒绝解析。"""
    transport = _transport(lambda request: httpx.Response(200, json=[1, 2, 3]))

    with pytest.raises(DataSourceError, match="JSON 对象"):
        transport.get_json("https://example.test/x", params={}, headers={})


def test_close_is_noop_for_injected_client() -> None:
    """注入的客户端由调用方管理，close 不得把它关掉。"""
    client = httpx.Client(
        transport=httpx.MockTransport(lambda request: httpx.Response(200))
    )
    transport = HttpxTransport(client=client)

    transport.close()

    assert client.get("https://example.test/x").status_code == httpx.codes.OK
