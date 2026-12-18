"""数据层客户端：GEX（CBOE 延迟期权链）/ ETF 的取数路径与结构校验（零依赖、无网络）。"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import pytest

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.etf_flow import EtfFlowClient
from structure_sentinel.services.sources.gex import (
    DEFAULT_BASE_URL,
    REQUEST_HEADERS,
    GexClient,
)

DOUBLE_CALL = 2
SINGLE_CALL = 1
NO_CALL = 0
CBOE_HOST_URL = "https://cdn.cboe.com/api/global/delayed_quotes/options"
BROWSER_UA_PREFIX = "Mozilla/5.0"
CBOE_REFERER = "https://www.cboe.com/"

CHAIN: Mapping[str, Any] = {
    "timestamp": "2026-12-18 12:06:16",
    "data": {
        "symbol": "NVDA",
        "current_price": 141.0,
        "options": [
            {
                "option": "NVDA270115C00150000",
                "gamma": 0.01,
                "open_interest": 10.0,
            }
        ],
    },
}


class _Transport:
    """记录请求（URL / params / headers）并返回固定 payload 的传输替身。"""

    def __init__(self, payload: Mapping[str, Any]) -> None:
        self._payload = payload
        self.calls: list[tuple[str, dict[str, str], dict[str, str]]] = []

    def get_json(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Mapping[str, Any]:
        self.calls.append((url, dict(params), dict(headers)))
        return self._payload


def test_gex_default_base_url_is_cboe_official() -> None:
    """真源必须是 CBOE 官方延迟期权链目录（卡 8-9：不是占位域名）。"""
    assert DEFAULT_BASE_URL == CBOE_HOST_URL


def test_gex_requests_chain_with_upper_symbol_and_no_params() -> None:
    """符号进 URL 路径且强制大写；不带 query 参数（CBOE 端点不需要）。"""
    transport = _Transport(CHAIN)

    GexClient(transport).fetch("nvda")

    url, params, _ = transport.calls[0]
    assert url == f"{CBOE_HOST_URL}/NVDA.json"
    assert params == {}


def test_gex_sends_browser_headers_or_cboe_403() -> None:
    """卡 8-8b 教训：缺浏览器 UA 或缺 Referer 都会被 CBOE 判成脚本回 403。"""
    transport = _Transport(CHAIN)

    GexClient(transport).fetch("NVDA")

    headers = transport.calls[0][2]
    assert set(headers) == set(REQUEST_HEADERS)
    assert headers["Accept"] == "application/json"
    assert headers["Referer"] == CBOE_REFERER
    assert headers["User-Agent"].startswith(BROWSER_UA_PREFIX)
    assert "Referer" in REQUEST_HEADERS
    assert REQUEST_HEADERS["User-Agent"].startswith(BROWSER_UA_PREFIX)


def test_gex_custom_base_url_is_honoured() -> None:
    """base_url 可注入（录制的 fixture 走本地替身）。"""
    transport = _Transport(CHAIN)

    GexClient(transport, base_url="https://local.test").fetch("NVDA")

    assert transport.calls[0][0] == "https://local.test/NVDA.json"


def test_gex_window_days_is_passed_to_normalizer() -> None:
    """`window_days` 由客户端透传：10 天窗口会把 28 天后的合约过滤光。"""
    transport = _Transport(
        {
            "timestamp": "2026-12-18 12:06:16",
            "data": {
                "symbol": "NVDA",
                "current_price": 141.0,
                "options": [
                    {
                        "option": "NVDA270115C00150000",
                        "gamma": 0.01,
                        "open_interest": 10.0,
                    }
                ],
            },
        }
    )

    with pytest.raises(DataSourceError, match="10 天窗口"):
        GexClient(transport, window_days=10).fetch("NVDA")


@pytest.mark.parametrize("payload", [{"code": "0"}, {"data": "bad"}, {}])
def test_gex_rejects_bad_envelope(payload: Mapping[str, Any]) -> None:
    """`data` 缺失或不是对象时必须报错。"""
    with pytest.raises(DataSourceError, match=r"gex\.data"):
        GexClient(_Transport(payload)).fetch("NVDA")


def test_etf_flow_uses_default_base_url_and_symbol() -> None:
    """ETF 客户端同样带上 symbol。"""
    transport = _Transport({"data": {"net_flow_usd": 1.0, "positive_days": 0}})

    EtfFlowClient(transport).fetch("NVDA")

    url, params, _ = transport.calls[0]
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
    transport = _Transport(CHAIN)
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


def test_default_cache_ttl_does_not_cache() -> None:
    """默认 cache_ttl_s=0：同 symbol 连续两次必须各打一次网络。"""
    transport = _Transport(CHAIN)
    client = GexClient(transport)

    client.fetch("NVDA")
    client.fetch("NVDA")

    assert len(transport.calls) == DOUBLE_CALL


def test_cache_ttl_reuses_same_symbol() -> None:
    """cache_ttl_s>0 时同 symbol 第二次命中缓存（TTL 必须真的传给基类）。"""
    transport = _Transport(CHAIN)
    client = GexClient(transport, cache_ttl_s=30.0)

    client.fetch("NVDA")
    client.fetch("NVDA")

    assert len(transport.calls) == SINGLE_CALL
