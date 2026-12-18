"""CoinGlass 映射与 HTTP 传输的精确契约。

这些是 `_map_*` / `_require_*` / `_get` 的"逐字段"契约：端到端用例只能证明"结果合理"，
证明不了"字段确实是这一个"（把 `cvd` 错读成 `funding_rate` 也可能碰巧走得通）。
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import datetime, timezone
from typing import Any

import httpx
import pytest

from structure_sentinel.models.market import (
    FundingFlowSnapshot,
    LiquidationZone,
    MarketSnapshot,
)
from structure_sentinel.services.sources import DataSourceError, merge_live
from structure_sentinel.services.sources.coinglass import (
    ETF_PATH,
    FUNDING_PATH,
    HEATMAP_PATH,
    PRICE_PATH,
    CoinGlassConfig,
    CoinGlassSource,
    _as_mapping,
    _as_number,
    _data_of,
    _optional_number,
    _require_int,
    _require_number,
    _require_ratio,
    map_funding,
    map_price,
    map_zones,
)
from structure_sentinel.services.sources.http import DEFAULT_TIMEOUT_S, HttpxTransport

PRICE = 48_400.0
CHANGE_24H = 2.8
CVD = -12_000_000.0
INT_THREE = 3.0
API_KEY = "key"


class _Recorder:
    """记录请求并按 URL 片段返回 fixture。"""

    def __init__(self, payloads: Mapping[str, Mapping[str, Any]]) -> None:
        self._payloads = payloads
        self.requests: list[tuple[str, dict[str, str], dict[str, str]]] = []

    def get_json(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Mapping[str, Any]:
        self.requests.append((url, dict(params), dict(headers)))
        for fragment, payload in self._payloads.items():
            if fragment in url:
                return payload
        raise DataSourceError(f"未预期的地址：{url}")


def _source(
    load: Callable[[str], Mapping[str, Any]], **kwargs: Any
) -> tuple[CoinGlassSource, _Recorder]:
    transport = _Recorder(
        {
            "/price/current": load("coinglass_price.json"),
            "/liquidation/heatmap/model3": load("coinglass_heatmap.json"),
            "/funding-rate/aggregated": load("coinglass_funding.json"),
            "/etf/bitcoin/flow-history": load("coinglass_etf.json"),
        }
    )
    return CoinGlassSource(API_KEY, transport, **kwargs), transport


@pytest.mark.parametrize("path", [PRICE_PATH, HEATMAP_PATH, FUNDING_PATH, ETF_PATH])
def test_get_uses_base_url_symbol_exchange_and_api_key(
    coinglass_payloads: Callable[[str], Mapping[str, Any]], path: str
) -> None:
    """四个端点共用同一套接线：base_url + path、symbol/exchange、API key 头。"""
    source, transport = _source(coinglass_payloads)
    config = CoinGlassConfig()

    source._get(path)

    url, params, headers = transport.requests[0]
    assert url == f"{config.base_url}{path}"
    assert params == {"symbol": config.symbol, "exchange": config.exchange}
    assert headers == {"CG-API-KEY": API_KEY, "accept": "application/json"}


def test_get_honours_custom_config(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """配置里的 symbol/exchange/base_url 必须原样进请求。"""
    config = CoinGlassConfig(
        base_url="https://local.test", symbol="ETHUSDT", exchange="OKX"
    )
    source, transport = _source(coinglass_payloads, config=config)

    source._get(PRICE_PATH)

    url, params, _ = transport.requests[0]
    assert url == f"https://local.test{PRICE_PATH}"
    assert params == {"symbol": "ETHUSDT", "exchange": "OKX"}


def test_map_price_is_exact(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """价格与涨跌幅必须逐值相等（顺序也不能反）。"""
    assert map_price(coinglass_payloads("coinglass_price.json")) == (48_400.0, 2.8)


def test_map_zones_is_exact(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """四个档位逐字段相等：方向按现价上下推断，consumed_ratio 恒为 0。"""
    zones = map_zones(coinglass_payloads("coinglass_heatmap.json"), PRICE)

    assert zones == (
        LiquidationZone(
            price=46399.0,
            notional_usd=1_140_000_000.0,
            side="long",
            consumed_ratio=0.0,
            top_address_share=0.12,
            fuel_type="FORCED_LIQUIDATION",
        ),
        LiquidationZone(
            price=48325.0,
            notional_usd=400_000_000.0,
            side="long",
            consumed_ratio=0.0,
            top_address_share=0.21,
            fuel_type="FORCED_LIQUIDATION",
        ),
        LiquidationZone(
            price=48500.0,
            notional_usd=320_000_000.0,
            side="short",
            consumed_ratio=0.0,
            top_address_share=0.18,
            fuel_type="FORCED_LIQUIDATION",
        ),
        LiquidationZone(
            price=51235.0,
            notional_usd=910_000_000.0,
            side="short",
            consumed_ratio=0.0,
            top_address_share=0.78,
            fuel_type="FORCED_LIQUIDATION",
        ),
    )


def test_zone_at_exact_price_is_long(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """价位恰好等于现价时按"下方/多单"处理（判定是严格大于）。"""
    zones = map_zones(coinglass_payloads("coinglass_heatmap.json"), 48325.0)

    assert zones[1].side == "long"


def test_zone_top_address_share_is_optional(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """缺集中度 → None（不是 0，避免"零集中度"的假象）。"""
    payload = {"data": {"liquidation_levels": [{"price": 50_000.0, "amount_usd": 1.0}]}}

    zones = map_zones(payload, PRICE)

    assert zones[0].top_address_share is None


def test_map_funding_is_exact(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """费率/CVD 来自 funding 段、净流入与天数来自 etf 段，逐字段相等。"""
    funding = map_funding(
        coinglass_payloads("coinglass_funding.json"),
        coinglass_payloads("coinglass_etf.json"),
    )

    assert funding == FundingFlowSnapshot(
        funding_rate=-0.0035,
        short_liquidation_share=0.67,
        cvd=-12_000_000.0,
        etf_net_flow_usd=-350_000_000.0,
        etf_net_flow_positive_days=0,
    )


def test_fetch_assembles_all_four_endpoints(
    coinglass_payloads: Callable[[str], Mapping[str, Any]], fixed_now: Any
) -> None:
    """fetch 必须打四个端点、按顺序、并把 clock 结果写进 as_of。"""
    source, transport = _source(coinglass_payloads, clock=lambda: fixed_now)

    snapshot = source.fetch()

    assert [url.split(".com")[-1] for url, _, _ in transport.requests] == [
        PRICE_PATH,
        HEATMAP_PATH,
        FUNDING_PATH,
        ETF_PATH,
    ]
    assert snapshot.as_of == fixed_now.isoformat()
    assert snapshot.price == PRICE
    assert snapshot.change_24h_pct == CHANGE_24H
    assert snapshot.funding is not None
    assert snapshot.funding.cvd == CVD


def test_source_requires_api_key() -> None:
    """没有 API key 直接报错（不发起任何请求）。"""
    transport = _Recorder({})

    with pytest.raises(DataSourceError) as error:
        CoinGlassSource("", transport)

    assert "COINGLASS_API_KEY" in str(error.value)
    assert transport.requests == []


# —— 校验族：错误路径的字段路径与文案必须精确 ——


def test_data_of_wraps_missing_data() -> None:
    with pytest.raises(DataSourceError) as error:
        _data_of({}, "price")

    assert str(error.value) == "price.data 必须是 JSON 对象"


def test_as_mapping_rejects_non_mapping() -> None:
    with pytest.raises(DataSourceError) as error:
        _as_mapping([1], "x")

    assert str(error.value) == "x 必须是 JSON 对象"


@pytest.mark.parametrize("value", ["1", True, None, []])
def test_as_number_rejects_non_numeric(value: object) -> None:
    with pytest.raises(DataSourceError) as error:
        _as_number(value, "x.y")

    assert str(error.value) == "x.y 必须是数字"


def test_as_number_converts_int_and_float() -> None:
    assert _as_number(3, "x") == INT_THREE
    assert isinstance(_as_number(3, "x"), float)


def test_require_number_reports_missing_field() -> None:
    with pytest.raises(DataSourceError) as error:
        _require_number({}, "amount_usd", "heatmap")

    assert str(error.value) == "heatmap.amount_usd 缺失"


def test_optional_number_returns_none_and_validates() -> None:
    assert _optional_number({}, "share", "x") is None
    with pytest.raises(DataSourceError) as error:
        _optional_number({"share": "0.5"}, "share", "x")

    assert str(error.value) == "x.share 必须是数字"


@pytest.mark.parametrize(
    ("value", "ok"), [(0.0, True), (1.0, True), (-0.1, False), (1.1, False)]
)
def test_require_ratio_bounds(value: float, ok: bool) -> None:
    if ok:
        assert _require_ratio({"share": value}, "share", "x") == value
        return
    with pytest.raises(DataSourceError) as error:
        _require_ratio({"share": value}, "share", "x")
    assert str(error.value) == "x.share 必须位于 [0, 1]"


@pytest.mark.parametrize("value", [-1, True, 1.5])
def test_require_int_rejects_invalid(value: object) -> None:
    with pytest.raises(DataSourceError) as error:
        _require_int({"days": value}, "days", "x")

    assert str(error.value) == "x.days 必须是非负整数"


def test_require_int_accepts_zero_and_reports_missing() -> None:
    assert _require_int({"days": 0}, "days", "x") == 0
    with pytest.raises(DataSourceError) as error:
        _require_int({}, "days", "x")
    assert str(error.value) == "x.days 缺失"


# —— 传输层：默认值、客户端归属、异常收敛 ——


def test_transport_defaults() -> None:
    """默认 10 秒超时、未建客户端、由自己负责关闭。"""
    transport = HttpxTransport()

    assert transport._timeout_s == pytest.approx(DEFAULT_TIMEOUT_S)
    assert transport._client is None
    assert transport._owns_client is True


def test_transport_does_not_close_injected_client() -> None:
    """注入的客户端归调用方管理（close 不得越权关闭）。"""
    client = httpx.Client()
    transport = HttpxTransport(client=client)

    transport.close()

    assert transport._owns_client is False
    assert transport._client is client
    client.close()


def test_transport_closes_owned_client_once() -> None:
    """自建客户端在 close 时关闭并清空引用（重复 close 不炸）。"""
    transport = HttpxTransport()
    _ = transport._active_client

    transport.close()
    transport.close()

    assert transport._client is None


def test_transport_rejects_non_mapping_json() -> None:
    """响应不是 JSON 对象 → DataSourceError，且带上地址。"""
    payload = [1, 2]

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload)

    transport = HttpxTransport(
        client=httpx.Client(transport=httpx.MockTransport(handler))
    )

    with pytest.raises(DataSourceError) as error:
        transport.get_json("https://x.test/a", params={}, headers={})

    assert "https://x.test/a" in str(error.value)


def test_transport_wraps_http_status_error() -> None:
    """4xx/5xx 统一收敛成 DataSourceError（不泄漏 httpx 类型）。"""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503)

    transport = HttpxTransport(
        client=httpx.Client(transport=httpx.MockTransport(handler))
    )

    with pytest.raises(DataSourceError) as error:
        transport.get_json("https://x.test/a", params={}, headers={})

    assert "HTTP 503" in str(error.value)


# —— merge_live：只覆盖"机器填"的字段 ——


def test_merge_live_overrides_market_fields_only(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """实时覆盖价格/燃料/资金；事件、情景与阈值沿用基准快照。"""
    base = MarketSnapshot(
        as_of="2026-01-01T00:00:00Z",
        price=1.0,
        event=None,
        zones=(),
        threshold_overrides={"odds_threshold": 2.0},
    )
    live = _source(coinglass_payloads, clock=_fixed_clock)[0].fetch()

    merged = merge_live(base, live)

    assert merged.as_of == live.as_of
    assert merged.price == live.price
    assert merged.zones == live.zones
    assert merged.funding == live.funding
    assert merged.event is base.event
    assert merged.threshold_overrides == {"odds_threshold": 2.0}


def _fixed_clock() -> Any:
    return datetime(2026, 1, 6, 0, 0, tzinfo=timezone.utc)
