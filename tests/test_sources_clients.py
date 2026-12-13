"""数据层客户端：GEX / ETF 的取数路径与结构校验（零依赖、无网络）。"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import pytest

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.etf_flow import EtfFlowClient
from structure_sentinel.services.sources.gex import GexClient

DOUBLE_CALL = 2
NO_CALL = 0


class _Transport:
    """记录请求并返回固定 payload 的传输替身。"""

    def __init__(self, payload: Mapping[str, Any]) -> None:
        self._payload = payload
        self.calls: list[tuple[str, dict[str, str]]] = []

    def get_json(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Mapping[str, Any]:
        self.calls.append((url, dict(params)))
        return self._payload


def test_gex_uses_default_base_url_and_symbol() -> None:
    """请求地址与 symbol 参数必须正确（服务端按 symbol 返回数据）。"""
    transport = _Transport({"data": {"price": 141.0, "levels": []}})

    GexClient(transport).fetch("NVDA")

    url, params = transport.calls[0]
    assert url.endswith("/gex/walls")
    assert params == {"symbol": "NVDA"}


def test_gex_custom_base_url_is_honoured() -> None:
    """base_url 可注入（录制的 fixture 走本地替身）。"""
    transport = _Transport({"data": {"price": 141.0, "levels": []}})

    GexClient(transport, base_url="https://local.test").fetch("NVDA")

    assert transport.calls[0][0].startswith("https://local.test")


@pytest.mark.parametrize("payload", [{"code": "0"}, {"data": "bad"}, {}])
def test_gex_rejects_bad_envelope(payload: Mapping[str, Any]) -> None:
    """`data` 缺失或不是对象时必须报错。"""
    with pytest.raises(DataSourceError, match=r"gex\.data"):
        GexClient(_Transport(payload)).fetch("NVDA")


def test_etf_flow_uses_default_base_url_and_symbol() -> None:
    """ETF 客户端同样带上 symbol。"""
    transport = _Transport({"data": {"net_flow_usd": 1.0, "positive_days": 0}})

    EtfFlowClient(transport).fetch("NVDA")

    url, params = transport.calls[0]
    assert url.endswith("/etf/flows")
    assert params == {"symbol": "NVDA"}


def test_etf_flow_custom_base_url_is_honoured() -> None:
    """base_url 可注入。"""
    transport = _Transport({"data": {"net_flow_usd": 1.0, "positive_days": 0}})

    EtfFlowClient(transport, base_url="https://local.test").fetch("NVDA")

    assert transport.calls[0][0].startswith("https://local.test")


@pytest.mark.parametrize("payload", [{"code": "0"}, {"data": [1, 2]}])
def test_etf_flow_rejects_bad_envelope(payload: Mapping[str, Any]) -> None:
    """`data` 缺失或不是对象时必须报错。"""
    with pytest.raises(DataSourceError, match=r"etf\.data"):
        EtfFlowClient(_Transport(payload)).fetch("NVDA")


def test_cache_key_separates_symbols() -> None:
    """不同 symbol 不能共用缓存条目。"""
    transport = _Transport({"data": {"price": 141.0, "levels": []}})
    client = GexClient(transport, cache_ttl_s=30.0)

    client.fetch("NVDA")
    client.fetch("MSFT")

    assert len(transport.calls) == DOUBLE_CALL


class _BoomTransport:
    """永远失败的传输：验证 attempts=0 时立刻报错。"""

    def __init__(self) -> None:
        self.calls = 0

    def get_json(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Mapping[str, Any]:
        self.calls += 1
        raise DataSourceError("boom")


def test_zero_attempts_raises_instead_of_hanging() -> None:
    """重试次数为 0 时必须立刻报错（不能死循环）。"""
    transport = _BoomTransport()

    with pytest.raises(DataSourceError):
        GexClient(transport, attempts=0).fetch("NVDA")

    assert transport.calls == NO_CALL
