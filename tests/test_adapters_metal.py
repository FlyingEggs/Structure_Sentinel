"""金属适配器：CFTC 净多 → 燃料方向、ETF 流向、伦敦/纽约时段、约束透传。"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest

from structure_sentinel.models.contracts import (
    CapitalFlow,
    EventWindow,
    OrderInstruction,
    TradingConstraints,
)
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.adapters import adapter_for, available_instruments
from structure_sentinel.services.adapters import metal as metal_module
from structure_sentinel.services.adapters.metal import METAL_INSTRUMENTS, MetalAdapter
from structure_sentinel.services.sources import DataSourceError

FIXED_NOW = datetime(2026, 1, 6, 12, 0, tzinfo=timezone.utc)
QUOTE_FRAGMENT = "/api/qt/stock/kline/get"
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

    with pytest.raises(DataSourceError) as error:
        _adapter(transport).fetch_engine_input()

    assert str(error.value) == "cftc.net_long_change 缺失或非数值：None"


def test_translate_order_rejects_incomplete_plan(
    transport: _Transport, make_trade_plan: Any
) -> None:
    """缺入场价时不做翻译（与其它适配器同一条边界）。"""
    with pytest.raises(SnapshotValidationError) as error:
        _adapter(transport).translate_order(make_trade_plan(entry_price=None))

    assert error.value.field == "trade_plan"
    assert error.value.detail == "适配器收到不完整计划：缺少入场价或仓位"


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
    assert error.value.detail == "品种 platinum 没有配置 cftc_symbol"


# —— 错误路径：字段路径与文案逐字（where 前缀不能丢） ——

_MISSING = object()


def _mutated(  # noqa: PLR0913  # reason: 测试辅助逐维列出「可改哪些字段」，便于参数化复用
    load: Callable[[str], Mapping[str, Any]],
    *,
    quote: Mapping[str, Any] | None = None,
    quote_drop: tuple[str, ...] = (),
    rules: Any = _MISSING,
    rules_drop: tuple[str, ...] = (),
    cftc: Mapping[str, Any] | None = None,
    cftc_drop: tuple[str, ...] = (),
    etf: Mapping[str, Any] | None = None,
) -> _Transport:
    """只改动指定字段的传输（其余取黄金 fixture）。"""
    quote_data: dict[str, Any] = dict(load("exchange_quote_gold.json")["data"])
    rule_data: dict[str, Any] = dict(quote_data["rules"])
    if rules is not _MISSING:
        if rules is None:
            quote_data["rules"] = None
            rule_data = {}
        else:
            rule_data.update(rules)
    for name in rules_drop:
        rule_data.pop(name)
    if rules is not None:
        quote_data["rules"] = rule_data
    quote_data.update(quote or {})
    for name in quote_drop:
        quote_data.pop(name)
    cftc_data: dict[str, Any] = dict(load("cftc_gold.json")["data"])
    cftc_data.update(cftc or {})
    for name in cftc_drop:
        cftc_data.pop(name)
    etf_data: dict[str, Any] = dict(load("etf_flow_nvda.json")["data"])
    etf_data.update(etf or {})
    return _Transport(
        {
            QUOTE_FRAGMENT: {"data": quote_data},
            CFTC_FRAGMENT: {"data": cftc_data},
            ETF_FRAGMENT: {"data": etf_data},
        }
    )


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        ({"quote": {"last": None}}, "exchange.last 缺失或非数值：None"),
        ({"quote": {"last": "x"}}, "exchange.last 缺失或非数值：'x'"),
    ],
    ids=["last-missing", "last-not-number"],
)
def test_quote_price_errors_are_exact(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
    kwargs: Mapping[str, Any],
    expected: str,
) -> None:
    """交易所最新价缺失/非数值必须逐字报出（`exchange.last`）。"""
    transport = _mutated(coinglass_payloads, **kwargs)

    with pytest.raises(DataSourceError) as error:
        _adapter(transport).fetch_engine_input()

    assert str(error.value) == expected


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        (
            {"cftc_drop": ("net_long_change",)},
            "cftc.net_long_change 缺失或非数值：None",
        ),
        (
            {"cftc": {"net_long_change": "x"}},
            "cftc.net_long_change 缺失或非数值：'x'",
        ),
        ({"cftc": {"top_share": "x"}}, "cftc.top_share 缺失或非数值：'x'"),
        ({"quote": {"high": None}}, "exchange.high 缺失或非数值：None"),
        (
            {"cftc": {"net_long_change": -4000.0}, "quote": {"low": None}},
            "exchange.low 缺失或非数值：None",
        ),
    ],
    ids=[
        "change-missing",
        "change-not-number",
        "top-share-not-number",
        "high-missing",
        "low-missing",
    ],
)
def test_zone_source_errors_are_exact(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
    kwargs: Mapping[str, Any],
    expected: str,
) -> None:
    """清算区的每个来源字段都要报出精确路径（cftc.* / exchange.*）。"""
    transport = _mutated(coinglass_payloads, **kwargs)

    with pytest.raises(DataSourceError) as error:
        _adapter(transport).fetch_engine_input()

    assert str(error.value) == expected


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        ({"cftc": {"net_long": "x"}}, "cftc.net_long 缺失或非数值：'x'"),
        ({"etf": {"net_flow_usd": "x"}}, "etf_flow.net_flow_usd 缺失或非数值：'x'"),
        (
            {"quote": {"taker_buy_ratio": "x"}},
            "exchange.taker_buy_ratio 缺失或非数值：'x'",
        ),
        (
            {"quote": {"volume_change_pct": "x"}},
            "exchange.volume_change_pct 缺失或非数值：'x'",
        ),
    ],
    ids=["cftc-net-long", "etf-flow", "taker-buy", "volume-change"],
)
def test_capital_source_errors_are_exact(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
    kwargs: Mapping[str, Any],
    expected: str,
) -> None:
    """资金面四路字段出错时都要报出各自来源前缀。"""
    transport = _mutated(coinglass_payloads, **kwargs)

    with pytest.raises(DataSourceError) as error:
        _adapter(transport).fetch_engine_input()

    assert str(error.value) == expected


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        ({"rules": None}, "exchange.rules 必须是 JSON 对象"),
        (
            {"rules": {"price_limit_pct": "x"}},
            "exchange.rules.price_limit_pct 缺失或非数值：'x'",
        ),
        (
            {"rules": {"margin_ratio": "x"}},
            "exchange.rules.margin_ratio 缺失或非数值：'x'",
        ),
        (
            {"rules_drop": ("min_order_size",)},
            "exchange.rules.min_order_size 缺失或非数值：None",
        ),
        (
            {"rules_drop": ("tick_size",)},
            "exchange.rules.tick_size 缺失或非数值：None",
        ),
    ],
    ids=["rules-missing", "limit", "margin", "min-order", "tick"],
)
def test_constraint_errors_are_exact(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
    kwargs: Mapping[str, Any],
    expected: str,
) -> None:
    """规则段的错误要报出 `exchange.rules.*`（不能丢前缀）。"""
    transport = _mutated(coinglass_payloads, **kwargs)

    with pytest.raises(DataSourceError) as error:
        _adapter(transport).fetch_engine_input()

    assert str(error.value) == expected


def test_zero_change_produces_no_zone(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """净多变化为 0 → 名义额 0 → 不给 zone（`<=` 写成 `<` 会多出一个 0 名义额 zone）。"""
    transport = _mutated(coinglass_payloads, cftc={"net_long_change": 0.0})

    assert _adapter(transport).fetch_engine_input().market.zones == ()


def test_tiny_notional_still_produces_zone(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """名义额再小也是有效 zone（`<= 1.0` 会把 0.1 美元的名义额当成 0）。"""
    transport = _mutated(
        coinglass_payloads,
        quote={"last": 0.001},
        cftc={"net_long_change": 1.0},
    )

    zones = _adapter(transport).fetch_engine_input().market.zones

    assert len(zones) == 1
    assert zones[0].side == "long"
    assert zones[0].price == pytest.approx(2715.0)


def test_unknown_metal_has_no_etf_symbol(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ETF 代码缺失时报 `metal.etf_symbol`（不能拿默认值凑）。"""
    monkeypatch.setattr(metal_module, "ETF_SYMBOLS", {})

    with pytest.raises(SnapshotValidationError) as error:
        _adapter(_mutated(coinglass_payloads)).fetch_engine_input()

    assert error.value.field == "metal.etf_symbol"
    assert error.value.detail == "品种 gold 没有配置 etf_symbol"


def test_clients_are_wired_with_exact_symbols_and_options(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """三个客户端都要拿到约定代码与 `attempts/cache_ttl_s`（漏传就退化成默认）。"""
    calls: dict[str, dict[str, Any]] = {}
    quote = coinglass_payloads("exchange_quote_gold.json")["data"]
    cftc = coinglass_payloads("cftc_gold.json")["data"]
    etf = coinglass_payloads("etf_flow_nvda.json")["data"]

    def _factory(name: str, data: Mapping[str, Any]) -> Callable[..., Any]:
        def _make(transport: object, *, attempts: int, cache_ttl_s: float) -> Any:
            calls[name] = {"attempts": attempts, "cache_ttl_s": cache_ttl_s}

            class _Client:
                def fetch(self, symbol: str, **kwargs: object) -> Mapping[str, Any]:
                    calls[name]["symbol"] = symbol
                    if kwargs:
                        calls[name]["kwargs"] = kwargs
                    return data

            return _Client()

        return _make

    monkeypatch.setattr(metal_module, "ExchangeClient", _factory("exchange", quote))
    monkeypatch.setattr(metal_module, "CftcClient", _factory("cftc", cftc))
    monkeypatch.setattr(metal_module, "EtfFlowClient", _factory("etf", etf))

    _adapter(_Transport({})).fetch_engine_input()

    assert calls == {
        "exchange": {"attempts": 3, "cache_ttl_s": 30.0, "symbol": "XAUUSD"},
        "cftc": {"attempts": 3, "cache_ttl_s": 30.0, "symbol": "GC"},
        "etf": {"attempts": 3, "cache_ttl_s": 30.0, "symbol": "GLD"},
    }


def test_engine_input_as_of_comes_from_clock(transport: _Transport) -> None:
    """as_of 必须等于注入时钟的 ISO 时间（写成 None 会让回放对不上时间）。"""
    engine_input = _adapter(transport).fetch_engine_input()

    assert engine_input.market.as_of == FIXED_NOW.isoformat()


def test_event_windows_returns_injected_events(transport: _Transport) -> None:
    """事件窗口由调用方注入，必须原样返回（不能丢成 None）。"""
    events = (EventWindow("FOMC", "2026-01-07T19:00:00Z", "2026-01-07T20:00:00Z"),)
    adapter = MetalAdapter(
        METAL_INSTRUMENTS["gold"],
        transport=transport,
        clock=lambda: FIXED_NOW,
        events=events,
    )

    assert adapter.event_windows() == events
