"""卡 5：数据源映射的**报错文案逐字**契约（含字段路径与下标）。

为什么单独一个文件：``test_sources_contracts.py`` 里已经有"会报错"的断言，但多数只查
子串（``in str(error)``），甚至只写 ``pytest.raises(DataSourceError)``。于是：

- 把 ``f"{where}.{name}"`` 里的 ``name`` 漏掉、把 ``where`` 换成另一个段名；
- 把 ``"XX" + 文案 + "XX"`` 这类字符串变异（仍然包含原子串）

这些变异体都能活下来。这里一律改成 ``str(error) == 精确文案``。
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import timezone
from typing import Any

import httpx
import pytest

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.coinglass import (
    CoinGlassSource,
    _require_number,
    _require_ratio,
    map_funding,
    map_price,
    map_zones,
    utc_now,
)
from structure_sentinel.services.sources.http import HttpxTransport

PRICE = 48_400.0
FUNDING_OK: Mapping[str, Any] = {
    "data": {"funding_rate": 0.0, "short_liquidation_share": 0.5, "cvd": 0.0}
}
ETF_OK: Mapping[str, Any] = {"data": {"net_flow_usd": 0.0, "positive_days": 0}}


def _funding(**patch: Any) -> Mapping[str, Any]:
    """以 FUNDING_OK 为底，覆盖 funding 段里的字段（值为 _MISSING 表示删掉）。"""
    data = dict(FUNDING_OK["data"])
    for key, value in patch.items():
        if value is _MISSING:
            data.pop(key, None)
        else:
            data[key] = value
    return {"data": data}


def _etf(**patch: Any) -> Mapping[str, Any]:
    data = dict(ETF_OK["data"])
    for key, value in patch.items():
        if value is _MISSING:
            data.pop(key, None)
        else:
            data[key] = value
    return {"data": data}


class _Missing:
    """占位：表示"这个字段不存在"。"""


_MISSING = _Missing()


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        ({}, "price.data 必须是 JSON 对象"),
        ({"data": "x"}, "price.data 必须是 JSON 对象"),
        ({"data": {}}, "price.current_price 缺失"),
        ({"data": {"current_price": 1.0}}, "price.price_change_percent_24h 缺失"),
        (
            {"data": {"current_price": "x", "price_change_percent_24h": 1.0}},
            "price.current_price 必须是数字",
        ),
        (
            {"data": {"current_price": 1.0, "price_change_percent_24h": True}},
            "price.price_change_percent_24h 必须是数字",
        ),
    ],
)
def test_map_price_messages_are_exact(
    payload: Mapping[str, Any], expected: str
) -> None:
    """价格映射的每条错误都要带上 `price.` 前缀与准确字段名。"""
    with pytest.raises(DataSourceError) as error:
        map_price(payload)

    assert str(error.value) == expected


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        ({}, "heatmap.data 必须是 JSON 对象"),
        ({"data": {}}, "heatmap.data.liquidation_levels 必须是数组"),
        (
            {"data": {"liquidation_levels": ["x"]}},
            "heatmap.data.liquidation_levels[0] 必须是 JSON 对象",
        ),
        (
            {"data": {"liquidation_levels": [{"amount_usd": 1.0}]}},
            "heatmap.data.liquidation_levels[0].price 缺失",
        ),
        (
            {
                "data": {
                    "liquidation_levels": [
                        {"price": 1.0, "amount_usd": 1.0},
                        {"price": "x", "amount_usd": 1.0},
                    ]
                }
            },
            "heatmap.data.liquidation_levels[1].price 必须是数字",
        ),
        (
            {"data": {"liquidation_levels": [{"price": 1.0}]}},
            "heatmap.data.liquidation_levels[0].amount_usd 缺失",
        ),
        (
            {"data": {"liquidation_levels": [{"price": 1.0, "amount_usd": "x"}]}},
            "heatmap.data.liquidation_levels[0].amount_usd 必须是数字",
        ),
        (
            {
                "data": {
                    "liquidation_levels": [
                        {"price": 1.0, "amount_usd": 1.0, "top_address_share": "x"}
                    ]
                }
            },
            "heatmap.data.liquidation_levels[0].top_address_share 必须是数字",
        ),
    ],
)
def test_map_zones_messages_are_exact(
    payload: Mapping[str, Any], expected: str
) -> None:
    """档位错误要带 `[下标]`（定位到第几档，而不是只说"某一档"）。"""
    with pytest.raises(DataSourceError) as error:
        map_zones(payload, PRICE)

    assert str(error.value) == expected


@pytest.mark.parametrize(
    ("funding_payload", "etf_payload", "expected"),
    [
        ({"code": "0"}, ETF_OK, "funding.data 必须是 JSON 对象"),
        (FUNDING_OK, {"code": "0"}, "etf.data 必须是 JSON 对象"),
        (_funding(funding_rate=_MISSING), ETF_OK, "funding.funding_rate 缺失"),
        (_funding(funding_rate="x"), ETF_OK, "funding.funding_rate 必须是数字"),
        (
            _funding(short_liquidation_share=_MISSING),
            ETF_OK,
            "funding.short_liquidation_share 缺失",
        ),
        (
            _funding(short_liquidation_share="x"),
            ETF_OK,
            "funding.short_liquidation_share 必须是数字",
        ),
        (
            _funding(short_liquidation_share=1.5),
            ETF_OK,
            "funding.short_liquidation_share 必须位于 [0, 1]",
        ),
        (_funding(cvd=_MISSING), ETF_OK, "funding.cvd 缺失"),
        (_funding(cvd="x"), ETF_OK, "funding.cvd 必须是数字"),
        (FUNDING_OK, _etf(net_flow_usd=_MISSING), "etf.net_flow_usd 缺失"),
        (FUNDING_OK, _etf(net_flow_usd="x"), "etf.net_flow_usd 必须是数字"),
        (FUNDING_OK, _etf(positive_days=_MISSING), "etf.positive_days 缺失"),
        (FUNDING_OK, _etf(positive_days=-1), "etf.positive_days 必须是非负整数"),
        (FUNDING_OK, _etf(positive_days=1.5), "etf.positive_days 必须是非负整数"),
    ],
)
def test_map_funding_messages_are_exact(
    funding_payload: Mapping[str, Any],
    etf_payload: Mapping[str, Any],
    expected: str,
) -> None:
    """两段来源的字段都要报出**它自己那一段**的前缀（funding. / etf.）。"""
    with pytest.raises(DataSourceError) as error:
        map_funding(funding_payload, etf_payload)

    assert str(error.value) == expected


@pytest.mark.parametrize(
    ("mapping", "expected"),
    [
        ({}, "heatmap.amount_usd 缺失"),
        ({"amount_usd": "x"}, "heatmap.amount_usd 必须是数字"),
        ({"amount_usd": True}, "heatmap.amount_usd 必须是数字"),
    ],
)
def test_require_number_messages_are_exact(
    mapping: Mapping[str, Any], expected: str
) -> None:
    """`_require_number` 自己也要把 `where.name` 写全（下游全都靠它报路径）。"""
    with pytest.raises(DataSourceError) as error:
        _require_number(mapping, "amount_usd", "heatmap")

    assert str(error.value) == expected


@pytest.mark.parametrize(
    ("mapping", "expected"),
    [
        ({}, "x.share 缺失"),
        ({"share": "x"}, "x.share 必须是数字"),
        ({"share": -0.1}, "x.share 必须位于 [0, 1]"),
        ({"share": 1.1}, "x.share 必须位于 [0, 1]"),
    ],
)
def test_require_ratio_messages_are_exact(
    mapping: Mapping[str, Any], expected: str
) -> None:
    """比例校验的四种失败路径文案都要逐字对。"""
    with pytest.raises(DataSourceError) as error:
        _require_ratio(mapping, "share", "x")

    assert str(error.value) == expected


def test_missing_api_key_message_is_exact() -> None:
    """缺 key 的提示必须逐字一致（子串断言会被 `XX…XX` 类变异骗过）。"""

    class _Noop:
        def get_json(
            self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
        ) -> Mapping[str, Any]:
            raise AssertionError("不应发起任何请求")

    with pytest.raises(DataSourceError) as error:
        CoinGlassSource("", _Noop())

    assert str(error.value) == "缺少 COINGLASS_API_KEY，无法拉取实时数据"


def test_utc_now_is_timezone_aware() -> None:
    """默认时钟必须带 UTC 时区（否则 as_of 会少偏移量，回放对不上）。"""
    moment = utc_now()
    offset = moment.utcoffset()

    assert moment.tzinfo is timezone.utc
    assert offset is not None
    assert offset.total_seconds() == 0.0


def _transport(handler: Any) -> HttpxTransport:
    return HttpxTransport(client=httpx.Client(transport=httpx.MockTransport(handler)))


def test_transport_sends_params_and_headers() -> None:
    """`params` / `headers` 必须原样送到线上（少一个就是所有鉴权都失效）。"""
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["key"] = request.headers.get("k")
        return httpx.Response(200, json={"ok": True})

    payload = _transport(handler).get_json(
        "https://example.test/x", params={"a": "b"}, headers={"k": "v"}
    )

    assert payload == {"ok": True}
    assert seen["url"] == "https://example.test/x?a=b"
    assert seen["key"] == "v"


def test_transport_status_error_message_is_exact() -> None:
    """状态码错误要同时带状态码与请求地址（只写状态码查不了是哪一跳）。"""
    transport = _transport(lambda request: httpx.Response(503))

    with pytest.raises(DataSourceError) as error:
        transport.get_json("https://x.test/a", params={}, headers={})

    assert str(error.value) == "HTTP 503：https://x.test/a"


def test_transport_network_error_message_is_exact() -> None:
    """网络错误文案必须前缀固定 + 附上原始异常文本。"""

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("boom", request=request)

    with pytest.raises(DataSourceError) as error:
        _transport(handler).get_json("https://x.test/a", params={}, headers={})

    assert str(error.value) == "网络请求失败：boom"


def test_transport_non_mapping_message_is_exact() -> None:
    """响应不是对象时要把地址写出来（否则不知道是哪一路接口返回了数组）。"""
    transport = _transport(lambda request: httpx.Response(200, json=[1, 2]))

    with pytest.raises(DataSourceError) as error:
        transport.get_json("https://x.test/a", params={}, headers={})

    assert str(error.value) == "响应不是 JSON 对象：https://x.test/a"
