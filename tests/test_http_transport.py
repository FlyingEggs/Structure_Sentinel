"""HTTP 传输层：用 httpx.MockTransport 覆盖真实代码路径（不联网）。"""

from __future__ import annotations

from collections.abc import Callable

import httpx
import pytest

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.http import DEFAULT_TIMEOUT_S, HttpxTransport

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


def test_get_json_value_returns_array_as_is() -> None:
    """卡 8-5：`get_json_value` 允许顶层是数组（新浪美股日线就是数组）。"""
    transport = _transport(
        lambda request: httpx.Response(
            200, json=[{"d": "2026-12-17"}, {"d": "2026-12-16"}]
        )
    )

    value = transport.get_json_value(
        "https://example.test/x", params={"symbol": "AAPL"}, headers={}
    )

    assert value == [{"d": "2026-12-17"}, {"d": "2026-12-16"}]


def test_get_json_value_maps_errors_to_data_source_error() -> None:
    """`get_json_value` 的错误收敛与 `get_json` 一致（状态码 / 网络）。"""
    status = _transport(lambda request: httpx.Response(404))
    with pytest.raises(DataSourceError, match="404"):
        status.get_json_value("https://example.test/x", params={}, headers={})

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("boom", request=request)

    with pytest.raises(DataSourceError, match="网络请求失败"):
        _transport(handler).get_json_value(
            "https://example.test/x", params={}, headers={}
        )


def test_non_json_body_becomes_data_source_error() -> None:
    """卡 9-49：200 + 非 JSON（HTML / 限流页）也必须收敛成 `DataSourceError`。

    否则 `response.json()` 抛的 `JSONDecodeError` 会穿透调用方的 `except DataSourceError` 兜底
    （实测：东财席位页让商品每轮随机挂一只 ERROR）。
    """
    html = _transport(
        lambda request: httpx.Response(200, text="<html>系统繁忙，请稍后再试</html>")
    )

    with pytest.raises(DataSourceError) as error:
        html.get_json("https://example.test/seat", params={}, headers={})

    assert str(error.value).startswith("响应不是合法 JSON：https://example.test/seat")
    assert "Expecting value" in str(
        error.value
    )  # 原始解析异常的原因保留在文案里便于排障
    with pytest.raises(DataSourceError) as value_error:
        html.get_json_value("https://example.test/seat", params={}, headers={})
    assert "响应不是合法 JSON" in str(value_error.value)


def test_redirects_are_followed() -> None:
    """卡 8-10：307→200 链能走完并返回最终 JSON（CBOE 会 307 到 cdn-api）。"""
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        if len(seen) == 1:
            return httpx.Response(
                307, headers={"location": "https://example.test/final"}
            )
        return httpx.Response(200, json={"ok": True})

    client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)
    transport = HttpxTransport(client=client)

    payload = transport.get_json("https://example.test/x", params={}, headers={})

    assert payload == {"ok": True}
    assert seen == ["https://example.test/x", "https://example.test/final"]


def test_default_client_follows_redirects() -> None:
    """生产自建客户端（未注入）必须带 follow_redirects=True —— 否则真源恒报 307。"""
    transport = HttpxTransport()

    try:
        assert transport._active_client.follow_redirects is True
    finally:
        transport.close()


def test_close_is_noop_for_injected_client() -> None:
    """注入的客户端由调用方管理，close 不得把它关掉。"""
    client = httpx.Client(
        transport=httpx.MockTransport(lambda request: httpx.Response(200))
    )
    transport = HttpxTransport(client=client)

    transport.close()

    assert client.get("https://example.test/x").status_code == httpx.codes.OK


# —— 卡 8-16：文本读取口（FINRA 日文件 / HTML 页面） ————————————————


def test_get_text_returns_body_as_is() -> None:
    """纯文本响应原样返回（非 JSON 也能读）。"""
    transport = _transport(
        lambda request: httpx.Response(200, text="Date|Symbol\n20261217|NVDA\n")
    )

    text = transport.get_text(
        "https://example.test/x.txt", params={"a": "b"}, headers={"k": "v"}
    )

    assert text == "Date|Symbol\n20261217|NVDA\n"


def test_get_text_maps_http_status_error() -> None:
    """HTTP 状态错误 → DataSourceError（与 get_json 同口径）。"""
    transport = _transport(lambda request: httpx.Response(404))

    with pytest.raises(DataSourceError, match="404"):
        transport.get_text("https://example.test/x.txt", params={}, headers={})


def test_get_text_maps_network_error() -> None:
    """网络错误 → DataSourceError（消息与 get_json 一致）。"""

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("boom", request=request)

    with pytest.raises(DataSourceError, match="网络请求失败"):
        _transport(handler).get_text(
            "https://example.test/x.txt", params={}, headers={}
        )


# —— 卡 8-16：传输层参数透传 / 生命周期（变异回填） ————————————————————


def test_params_are_forwarded_to_request() -> None:
    """query params 必须真的发出去（不能被丢弃成 None）。"""
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(200, json={"ok": True})

    _transport(handler).get_json(
        "https://example.test/x", params={"a": "b"}, headers={}
    )

    assert seen == ["https://example.test/x?a=b"]


def test_headers_are_forwarded_to_request() -> None:
    """请求头必须真的发出去（不能被丢弃成 None）。"""
    seen: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(dict(request.headers))
        return httpx.Response(200, json={"ok": True})

    _transport(handler).get_json(
        "https://example.test/x", params={}, headers={"k": "v"}
    )

    assert seen[0]["k"] == "v"


def test_default_timeout_is_configured() -> None:
    """自建客户端必须带上默认超时（不是 None）。"""
    transport = HttpxTransport()

    try:
        assert transport._timeout_s == DEFAULT_TIMEOUT_S
    finally:
        transport.close()


def test_close_closes_self_owned_client_and_clears_it() -> None:
    """自建客户端：close 要真的关掉并清空引用（否则下次复用已关闭连接）。"""
    transport = HttpxTransport()
    client = transport._active_client

    transport.close()

    assert client.is_closed
    assert transport._client is None
