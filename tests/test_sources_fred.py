"""FRED 客户端：请求接线、升序解析、缺失值必须报错（绝不填 0）。"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

import pytest

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.fred import FredClient

NO_CALL = 0


class _Transport:
    """记录请求并返回固定 payload。"""

    def __init__(self, payload: Mapping[str, Any]) -> None:
        self._payload = payload
        self.requests: list[tuple[str, dict[str, str], dict[str, str]]] = []

    def get_json(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Mapping[str, Any]:
        self.requests.append((url, dict(params), dict(headers)))
        return self._payload


@pytest.mark.parametrize(
    ("fixture", "expected"),
    [
        ("fred_dxy.json", (98.10, 98.55, 98.90)),
        ("fred_us10y.json", (4.42, 4.61, 4.92)),
        ("fred_real_yield.json", (1.71, 1.80, 1.85)),
    ],
)
def test_fetch_series_parses_ascending_values(
    fred_payloads: Callable[[str], Mapping[str, Any]],
    fixture: str,
    expected: tuple[float, ...],
) -> None:
    """录制样本必须解析成升序浮点元组（旧 → 新）。"""
    client = FredClient(_Transport(fred_payloads(fixture)))

    assert client.fetch_series("DXY") == expected


def test_request_carries_series_id_and_sort_order(
    fred_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """请求必须显式要求升序，否则 FRED 的顺序由服务端决定。"""
    transport = _Transport(fred_payloads("fred_dxy.json"))

    FredClient(transport).fetch_series("DTWEXBGS")

    url, params, _ = transport.requests[0]
    assert url.endswith("/fred/series/observations")
    assert params["series_id"] == "DTWEXBGS"
    assert params["sort_order"] == "asc"
    assert params["file_type"] == "json"
    assert "api_key" not in params


def test_api_key_is_forwarded_only_when_given(
    fred_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """有 key 才带 api_key 参数（空串不冒充 key）。"""
    transport = _Transport(fred_payloads("fred_dxy.json"))

    FredClient(transport, api_key="secret").fetch_series("DGS10")

    assert transport.requests[0][1]["api_key"] == "secret"


def test_custom_base_url_is_honoured(
    fred_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """base_url 可注入（录制替身走本地地址）。"""
    transport = _Transport(fred_payloads("fred_dxy.json"))

    FredClient(transport, base_url="https://local.test").fetch_series("DGS10")

    assert transport.requests[0][0].startswith("https://local.test")


@pytest.mark.parametrize(
    ("payload", "fragment"),
    [
        ({}, "observations 必须是数组"),
        ({"observations": "bad"}, "observations 必须是数组"),
        ({"observations": []}, "observations 为空"),
        ({"observations": [{"value": "."}]}, "缺失或非数值"),
        ({"observations": [{"value": None}]}, "缺失或非数值"),
        ({"observations": ["bad"]}, "必须是 JSON 对象"),
    ],
)
def test_bad_payloads_raise_data_source_error(
    payload: Mapping[str, Any], fragment: str
) -> None:
    """缺失观测（``"."``）与坏结构都必须报错，不能返回 0。"""
    with pytest.raises(DataSourceError, match=fragment):
        FredClient(_Transport(payload)).fetch_series("DGS10")


def test_retry_is_inherited_from_base() -> None:
    """重试来自 ``DataSourceBase``：连续失败要耗尽 attempts 后报错。"""

    class _Boom:
        def __init__(self) -> None:
            self.calls = 0

        def get_json(self, url: str, *, params: Any, headers: Any) -> Mapping[str, Any]:
            self.calls += 1
            raise DataSourceError("boom")

    transport = _Boom()
    attempts = 2

    with pytest.raises(DataSourceError):
        FredClient(transport, attempts=attempts).fetch_series("DGS10")

    assert transport.calls == attempts
