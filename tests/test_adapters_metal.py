"""金属适配器：CFTC 净多 → 燃料方向、ETF 流向、伦敦/纽约时段、约束透传。"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest

from structure_sentinel.models.contracts import (
    CapitalFlow,
    OrderInstruction,
    TradingConstraints,
)
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.adapters import adapter_for, available_instruments
from structure_sentinel.services.adapters.metal import METAL_INSTRUMENTS, MetalAdapter
from structure_sentinel.services.sources import DataSourceError

FIXED_NOW = datetime(2026, 1, 6, 12, 0, tzinfo=timezone.utc)
QUOTE_FRAGMENT = "/futures/quote"
CFTC_FRAGMENT = "/cftc/positions"
ETF_FRAGMENT = "/etf/flows"
CONTRACT_SIZE_OZ = 100.0
PRICE = 2680.0


class _Transport:
    """按 URL 片段返回 fixture 的传输替身。"""

    def __init__(self, payloads: Mapping[str, Mapping[str, Any]]) -> None:
        self._payloads = payloads
        self.requests: list[tuple[str, dict[str, str]]] = []

    def get_json(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Mapping[str, Any]:
        self.requests.append((url, dict(params)))
        for fragment, payload in self._payloads.items():
            if fragment in url:
                return payload
        raise DataSourceError(f"未预期的地址：{url}")


@pytest.fixture
def transport(coinglass_payloads: Callable[[str], Mapping[str, Any]]) -> _Transport:
    return _Transport(
        {
            QUOTE_FRAGMENT: coinglass_payloads("exchange_quote_gold.json"),
            CFTC_FRAGMENT: coinglass_payloads("cftc_gold.json"),
            ETF_FRAGMENT: coinglass_payloads("etf_flow_nvda.json"),
        }
    )


def _adapter(transport: _Transport) -> MetalAdapter:
    return MetalAdapter(
        METAL_INSTRUMENTS["gold"], transport=transport, clock=lambda: FIXED_NOW
    )


def test_registry_exposes_metals_and_commodities() -> None:
    """注册表要同时含 加密/美股/金属/商品（加品种只加这一行）。"""
    instruments = available_instruments()

    assert {"gold", "xag", "rebar", "soybean_meal"} <= set(instruments)
    assert isinstance(adapter_for("gold"), MetalAdapter)


def test_zone_follows_net_long_increase(transport: _Transport) -> None:
    """CFTC 净多增加 → 上方抛压（side=long，来源 cftc_net_long）。"""
    engine_input = _adapter(transport).fetch_engine_input()

    zone = engine_input.market.zones[0]
    assert engine_input.market.price == pytest.approx(PRICE)
    assert zone.price == pytest.approx(2715.0)
    assert zone.side == "long"
    assert zone.source == "cftc_net_long"
    assert zone.quality == "HIGH"


def test_zone_flips_when_net_long_falls(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """净多减少 → 下方回补推力（side=short）。"""
    cftc = coinglass_payloads("cftc_gold.json")
    bearish = {"data": {**cftc["data"], "net_long_change": -4000.0}}
    transport = _Transport(
        {
            QUOTE_FRAGMENT: coinglass_payloads("exchange_quote_gold.json"),
            CFTC_FRAGMENT: bearish,
            ETF_FRAGMENT: coinglass_payloads("etf_flow_nvda.json"),
        }
    )

    zone = _adapter(transport).fetch_engine_input().market.zones[0]

    assert zone.side == "short"
    assert zone.price == pytest.approx(2650.0)


def test_capital_carries_cftc_and_etf_flow(transport: _Transport) -> None:
    """资金面必须整对象相等（防止字段名写错却"看起来有值"）。"""
    capital = _adapter(transport).fetch_engine_input().capital

    assert capital == CapitalFlow(
        cftc_net_long=185000.0,
        etf_gold_flow=-40_800_000.0,
        net_buy_ratio=0.61,
        volume_change_pct=8.5,
    )


def test_constraints_are_metal_specific(transport: _Transport) -> None:
    """金属约束必须整对象相等（杠杆/T+0/合规/涨跌停/换月日逐项钉死）。"""
    constraints = _adapter(transport).fetch_engine_input().constraints

    assert constraints == TradingConstraints(
        trading_hours=(("07:00", "21:00"),),
        is_holiday_eve=False,
        t_plus=0,
        price_limit_pct=None,
        margin_ratio=0.1,
        leverage_cap=2.0,
        min_order_size=1.0,
        tick_size=0.1,
        compliance_status="FREE",
        next_rollover_date="2026-02-25",
    )


@pytest.mark.parametrize(
    ("moment", "expected"),
    [
        (FIXED_NOW, True),
        (FIXED_NOW.replace(hour=7), True),
        (FIXED_NOW.replace(hour=20, minute=59), True),
        (FIXED_NOW.replace(hour=21), False),
        (FIXED_NOW - timedelta(hours=6), False),
    ],
)
def test_session_is_london_new_york(
    transport: _Transport, moment: datetime, expected: bool
) -> None:
    """伦敦/纽约 07:00–21:00 UTC 可交易，其余闭市。"""
    state = _adapter(transport).session_state(moment)

    assert state.is_open is expected
    assert state.label == "LONDON_NY"


def test_translate_order_uses_metal_symbol(
    transport: _Transport, make_trade_plan: Any
) -> None:
    """下单指令必须整对象相等（symbol/数量/价格/类型都不能漂）。"""
    plan = make_trade_plan()

    instruction = _adapter(transport).translate_order(plan)

    assert instruction == OrderInstruction(
        symbol="XAUUSD",
        side=plan.direction,
        quantity=plan.position_size_pct,
        price=plan.entry_price,
        order_type=plan.order_type,
    )


def test_missing_cftc_change_is_rejected(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """缺净多变化必须报错（绝不填 0 假装"没有变化"）。"""
    broken = {"data": {"net_long": 185000.0, "open_interest": 520000.0}}
    transport = _Transport(
        {
            QUOTE_FRAGMENT: coinglass_payloads("exchange_quote_gold.json"),
            CFTC_FRAGMENT: broken,
            ETF_FRAGMENT: coinglass_payloads("etf_flow_nvda.json"),
        }
    )

    with pytest.raises(DataSourceError, match="net_long_change"):
        _adapter(transport).fetch_engine_input()


def test_translate_order_rejects_incomplete_plan(
    transport: _Transport, make_trade_plan: Any
) -> None:
    """缺入场价时不做翻译（与其它适配器同一条边界）。"""
    with pytest.raises(SnapshotValidationError) as error:
        _adapter(transport).translate_order(make_trade_plan(entry_price=None))

    assert error.value.field == "trade_plan"


def test_unknown_metal_has_no_cftc_symbol(transport: _Transport) -> None:
    """未配置 CFTC 代码的品种要报错，不能悄悄用一个默认代码。"""
    adapter = MetalAdapter(
        replace(METAL_INSTRUMENTS["gold"], instrument="platinum"),
        transport=transport,
        clock=lambda: FIXED_NOW,
    )

    with pytest.raises(SnapshotValidationError) as error:
        adapter.fetch_engine_input()

    assert error.value.field == "metal.cftc_symbol"
