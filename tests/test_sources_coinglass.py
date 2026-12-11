"""CoinGlass 适配器：纯映射函数与假传输的端到端拉取（不打真实 API）。"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from structure_sentinel.services.snapshot_io import load_snapshot
from structure_sentinel.services.sources import DataSourceError, merge_live
from structure_sentinel.services.sources.coinglass import (
    CoinGlassSource,
    map_funding,
    map_price,
    map_zones,
)

PRICE = 48_400.0
EXPECTED_ZONE_COUNT = 4
EXPECTED_ENDPOINT_COUNT = 4

Payloads = Callable[[str], Mapping[str, Any]]


def test_map_price_reads_price_and_change(coinglass_payloads: Payloads) -> None:
    price, change = map_price(coinglass_payloads("coinglass_price.json"))

    assert price == pytest.approx(PRICE)
    assert change == pytest.approx(2.8)


def test_map_zones_infers_side_from_price(coinglass_payloads: Payloads) -> None:
    zones = map_zones(coinglass_payloads("coinglass_heatmap.json"), PRICE)
    by_price = {zone.price: zone for zone in zones}

    assert len(zones) == EXPECTED_ZONE_COUNT
    assert by_price[51_235.0].side == "short"
    assert by_price[46_399.0].side == "long"
    assert by_price[51_235.0].remaining_usd == pytest.approx(910_000_000.0)
    assert by_price[51_235.0].consumed_ratio == pytest.approx(0.0)
    assert by_price[51_235.0].top_address_share == pytest.approx(0.78)


@pytest.mark.parametrize(
    "payload",
    [
        {"data": {"liquidation_levels": "not-a-list"}},
        {"data": {}},
        {"data": {"liquidation_levels": [{"price": 1.0}]}},
        {"code": "0"},
    ],
)
def test_map_zones_rejects_malformed_payload(payload: Mapping[str, Any]) -> None:
    """结构不合法必须报 DataSourceError，不允许静默产出空燃料。"""
    with pytest.raises(DataSourceError):
        map_zones(payload, PRICE)


@pytest.mark.parametrize(
    "payload",
    [
        {"data": {"price_change_percent_24h": 1.0}},
        {"data": {"current_price": "not-a-number", "price_change_percent_24h": 1.0}},
        {"code": "0"},
    ],
)
def test_map_price_rejects_malformed_payload(payload: Mapping[str, Any]) -> None:
    """价格响应缺字段或类型不对时必须报错。"""
    with pytest.raises(DataSourceError):
        map_price(payload)


def test_map_zones_rejects_boolean_amount() -> None:
    """布尔值不是金额，必须拒绝（Python 里 True 是 int 的坑）。"""
    payload = {"data": {"liquidation_levels": [{"price": 1.0, "amount_usd": True}]}}

    with pytest.raises(DataSourceError):
        map_zones(payload, PRICE)


def test_map_funding_rejects_negative_positive_days(
    coinglass_payloads: Payloads,
) -> None:
    """ETF 连续净流入天数不能为负。"""
    etf = {"data": {"net_flow_usd": 1.0, "positive_days": -1}}

    with pytest.raises(DataSourceError):
        map_funding(coinglass_payloads("coinglass_funding.json"), etf)


def test_map_funding_merges_funding_and_etf(coinglass_payloads: Payloads) -> None:
    funding = map_funding(
        coinglass_payloads("coinglass_funding.json"),
        coinglass_payloads("coinglass_etf.json"),
    )

    assert funding.funding_rate == pytest.approx(-0.0035)
    assert funding.short_liquidation_share == pytest.approx(0.67)
    assert funding.cvd == pytest.approx(-12_000_000.0)
    assert funding.etf_net_flow_usd == pytest.approx(-350_000_000.0)
    assert funding.etf_net_flow_positive_days == 0


def test_map_funding_rejects_share_above_one(coinglass_payloads: Payloads) -> None:
    payload = {
        "data": {"funding_rate": 0.0, "short_liquidation_share": 1.5, "cvd": 0.0}
    }

    with pytest.raises(DataSourceError):
        map_funding(payload, coinglass_payloads("coinglass_etf.json"))


def test_source_requires_api_key(coinglass_transport: Any) -> None:
    with pytest.raises(DataSourceError):
        CoinGlassSource("", coinglass_transport)


def test_source_fetch_assembles_snapshot(
    coinglass_transport: Any, fixed_now: datetime
) -> None:
    snapshot = CoinGlassSource(
        "key", coinglass_transport, clock=lambda: fixed_now
    ).fetch()

    assert snapshot.as_of == fixed_now.isoformat()
    assert snapshot.price == pytest.approx(PRICE)
    assert snapshot.change_24h_pct == pytest.approx(2.8)
    assert len(snapshot.zones) == EXPECTED_ZONE_COUNT
    assert snapshot.funding is not None
    assert len(coinglass_transport.calls) == EXPECTED_ENDPOINT_COUNT


def test_merge_live_keeps_human_inputs(
    sample_snapshot_path: Path, coinglass_transport: Any, fixed_now: datetime
) -> None:
    """实时行情只覆盖结构数据，事件与情景等人工输入必须原样保留。"""
    base = load_snapshot(sample_snapshot_path)
    live = CoinGlassSource("key", coinglass_transport, clock=lambda: fixed_now).fetch()

    merged = merge_live(base, live)

    assert merged.event == base.event
    assert merged.scenarios == base.scenarios
    assert merged.threshold_overrides == base.threshold_overrides
    assert merged.as_of == fixed_now.isoformat()
    assert merged.price == pytest.approx(live.price)
    assert merged.zones == live.zones
    assert merged.change_24h_pct == pytest.approx(live.change_24h_pct)
    assert merged.funding == live.funding
