"""金属适配器：CFTC 净多 → 燃料方向、ETF 流向、伦敦/纽约时段、约束透传、报价源（卡 9-47）。"""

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
from structure_sentinel.services.adapters.metal import (
    METAL_CONTRACT_SPECS,
    METAL_INSTRUMENTS,
    METAL_QUOTE_SYMBOLS,
    MetalAdapter,
)
from structure_sentinel.services.adapters.metal import (
    _quote_from_klines as metal_quote_from_klines,
)
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.exchange import (
    BACKOFF_S,
    BREAKER_SKIPPED,
    FAIL_THRESHOLD,
    OPEN_SECONDS,
    SourceHealth,
    source_health,
)

FIXED_NOW = datetime(2026, 1, 6, 12, 0, tzinfo=timezone.utc)
QUOTE_FRAGMENT = "/api/qt/stock/kline/get"
CFTC_FRAGMENT = "/cftc/positions"
ETF_FRAGMENT = "/etf/flows"
CONTRACT_SIZE_OZ = 100.0
PRICE = 2680.0
# —— 卡 9-47：Binance 现货日线（`data-api.binance.vision`，实测 2026-12-25） ——
BINANCE_FRAGMENT = "/api/v3/klines"
BINANCE_PAXG = "PAXGUSDT"
BINANCE_XAUT = "XAUTUSDT"
# 2026-01-05T00:00:00Z（UTC 日线开盘时间）
BINANCE_OPEN_MS = 1767571200000
BINANCE_TRADE_DATE = "2026-01-05"
# 五个价/量两两取值不同：字段名换位（高↔收、开↔低）必须被抓到
BINANCE_OPEN = 2681.0
BINANCE_HIGH = 2716.0
BINANCE_LOW = 2651.0
BINANCE_CLOSE = 2701.0
BINANCE_VOLUME = 1002.0
PAXG_ROW: list[object] = [
    BINANCE_OPEN_MS,
    f"{BINANCE_OPEN:.2f}",
    f"{BINANCE_HIGH:.2f}",
    f"{BINANCE_LOW:.2f}",
    f"{BINANCE_CLOSE:.2f}",
    f"{BINANCE_VOLUME:.2f}",
]
# `attempts=3` = 首试 + `BACKOFF_S` 两刻度
RETRY_ATTEMPTS = len(BACKOFF_S) + 1


class _Transport:
    """按 URL 片段返回 fixture 的传输替身（卡 9-47 增 `get_json_value`：Binance 日线是数组）。"""

    def __init__(
        self,
        payloads: Mapping[str, Mapping[str, Any]],
        value_payloads: Mapping[str, Any] | None = None,
    ) -> None:
        self._payloads = payloads
        self._value_payloads = value_payloads or {}
        self.requests: list[tuple[str, dict[str, str]]] = []
        self.value_requests: list[tuple[str, dict[str, str]]] = []

    def get_json(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Mapping[str, Any]:
        self.requests.append((url, dict(params)))
        for fragment, payload in self._payloads.items():
            if fragment in url:
                return payload
        raise DataSourceError(f"未预期的地址：{url}")

    def get_json_value(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Any:
        self.value_requests.append((url, dict(params)))
        for fragment, payload in self._value_payloads.items():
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


# ---------------------------------------------------------------- 卡 9-47：报价源

TLS_EOF = "网络请求失败：SSL: UNEXPECTED_EOF_WHILE_READING"


class _Monotonic:
    """可拨动的单调时钟（熔断不真等 120 s）。"""

    def __init__(self, now: float = 1_000.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class _DownTransport:
    """Binance 与东财三级全断连（复刻 2026-12-25 的 gold ERROR 现场）。"""

    def __init__(self) -> None:
        self.value_requests: list[tuple[str, dict[str, str]]] = []
        self.json_requests: list[str] = []

    def get_json(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Mapping[str, Any]:
        self.json_requests.append(url)
        raise DataSourceError(TLS_EOF)

    def get_json_value(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Any:
        self.value_requests.append((url, dict(params)))
        raise DataSourceError(TLS_EOF)


def _binance_transport(
    load: Callable[[str], Mapping[str, Any]], *, value_payload: Any = None
) -> _Transport:
    """Binance 现货日线 + CFTC/ETF 的传输替身（**不接** exchange 报价）。"""
    return _Transport(
        {
            CFTC_FRAGMENT: load("cftc_gold.json"),
            ETF_FRAGMENT: load("etf_flow_nvda.json"),
        },
        {BINANCE_FRAGMENT: [PAXG_ROW] if value_payload is None else value_payload},
    )


def test_metal_quote_comes_from_binance_spot(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """金报价走 Binance 现货（卡 9-47 D1/D2）：价位取 kline、规格取静态表、source 是代币标签。"""
    transport = _binance_transport(coinglass_payloads)
    adapter = _adapter(transport)

    engine_input = adapter.fetch_engine_input()

    assert engine_input.market.price == pytest.approx(BINANCE_CLOSE)
    zone = engine_input.market.zones[0]
    assert zone.price == pytest.approx(BINANCE_HIGH)  # 净多 → 用 kline 的 high
    assert engine_input.constraints == TradingConstraints(
        trading_hours=(("07:00", "21:00"),),
        is_holiday_eve=False,
        t_plus=0,
        price_limit_pct=None,
        margin_ratio=None,
        leverage_cap=2.0,
        min_order_size=1.0,
        tick_size=0.1,
        compliance_status="FREE",
        next_rollover_date=None,
    )
    # Binance 日线没有 taker/量能变化两列 → 如实留空（不填 0）
    capital = engine_input.capital
    assert capital is not None
    assert capital.net_buy_ratio is None
    assert capital.volume_change_pct is None
    assert adapter.notes() == ("bars_source=binance:PAXGUSDT",)
    assert transport.value_requests == [
        (
            f"{metal_module.BINANCE_BASE_URL}{metal_module.BINANCE_KLINES_PATH}",
            {"symbol": BINANCE_PAXG, "interval": "1d", "limit": "1"},
        )
    ]
    assert [url for url, _ in transport.requests if QUOTE_FRAGMENT in url] == []


def test_metal_quote_falls_back_to_exchange(transport: _Transport) -> None:
    """Binance 两个代币都问不到 → 降级原 exchange 三级源（顺序：PAXG → XAUT → exchange）。"""
    adapter = _adapter(transport)

    engine_input = adapter.fetch_engine_input()

    assert engine_input.market.price == pytest.approx(PRICE)
    symbols = [params["symbol"] for _, params in transport.value_requests]
    assert list(dict.fromkeys(symbols)) == [BINANCE_PAXG, BINANCE_XAUT]
    assert len(symbols) == RETRY_ATTEMPTS * len(METAL_QUOTE_SYMBOLS["gold"])
    assert adapter.notes() == ("bars_source=push2his",)


def test_metal_source_is_declared(
    coinglass_payloads: Callable[[str], Mapping[str, Any]], transport: _Transport
) -> None:
    """没取到报价 → notes 空（不假装有来源）；取到 → bars_source=<真正用了的源>（D2）。"""
    live = _adapter(_binance_transport(coinglass_payloads))
    fallback = _adapter(transport)

    assert live.notes() == ()

    live.fetch_engine_input()
    fallback.fetch_engine_input()

    assert live.notes() == ("bars_source=binance:PAXGUSDT",)
    assert fallback.notes() == ("bars_source=push2his",)


def test_metal_specs_missing_is_an_error(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """规格表缺失 + 报价没有 `rules` 段 ⇒ 显式报错（绝不填默认值，D1）。"""
    monkeypatch.setattr(metal_module, "METAL_CONTRACT_SPECS", {})
    transport = _binance_transport(coinglass_payloads)

    with pytest.raises(DataSourceError) as error:
        _adapter(transport).fetch_engine_input()

    assert str(error.value) == "exchange.rules.min_order_size 缺失或非数值：None"


def test_metal_specs_and_quote_symbols_tables_are_frozen() -> None:
    """规格表与报价源表逐字钉死：加品种/改数值必须显式改这里（D1/D4）。"""
    assert METAL_CONTRACT_SPECS == {
        "gold": {"tick_size": 0.1, "min_order_size": 1.0},
        "xag": {"tick_size": 0.005, "min_order_size": 1.0},
    }
    assert METAL_QUOTE_SYMBOLS == {"gold": (BINANCE_PAXG, BINANCE_XAUT)}


def test_xag_keeps_exchange_path_only(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """D4：银未拍板 → 不碰 Binance（连请求都不打），失败文案保持 9-46 原文案。"""
    transport = _binance_transport(coinglass_payloads)
    adapter = MetalAdapter(
        METAL_INSTRUMENTS["xag"], transport=transport, clock=lambda: FIXED_NOW
    )

    with pytest.raises(DataSourceError) as error:
        adapter.fetch_engine_input()

    assert transport.value_requests == []
    assert str(error.value).startswith("exchange 全部行情源失败（")
    assert "binance" not in str(error.value)
    assert adapter.notes() == ()


def test_gold_failure_message_lists_binance_and_exchange() -> None:
    """Binance 两个代币 + exchange 三级全挂 → 一条汇总错误（每级源名都在，便于定位）。"""
    adapter = MetalAdapter(
        METAL_INSTRUMENTS["gold"],
        transport=_DownTransport(),
        clock=lambda: FIXED_NOW,
        sleeper=lambda _wait: None,
    )

    with pytest.raises(DataSourceError) as error:
        adapter.fetch_engine_input()

    message = str(error.value)
    assert message.startswith("metal 全部行情源失败（")
    assert f"binance:{BINANCE_PAXG}: {TLS_EOF}" in message
    assert f"binance:{BINANCE_XAUT}: {TLS_EOF}" in message
    assert "exchange 全部行情源失败" in message


def test_binance_quote_retries_transport_error_then_degrades() -> None:
    """Binance 传输错（限流/断连）按 9-46 的 BACKOFF_S 退避重试，仍失败才降级。"""
    waits: list[float] = []
    transport = _DownTransport()
    adapter = MetalAdapter(
        METAL_INSTRUMENTS["gold"],
        transport=transport,
        clock=lambda: FIXED_NOW,
        sleeper=waits.append,
    )

    with pytest.raises(DataSourceError):
        adapter.fetch_engine_input()

    symbols = [params["symbol"] for _, params in transport.value_requests]
    assert symbols == [
        BINANCE_PAXG,
        *[BINANCE_PAXG] * len(BACKOFF_S),
        BINANCE_XAUT,
        *[BINANCE_XAUT] * len(BACKOFF_S),
    ]
    assert waits == [*BACKOFF_S, *BACKOFF_S]


def test_binance_structure_error_does_not_retry() -> None:
    """结构错（空数组）立刻降级，不浪费时间重试（沿用 9-46 D2）。"""
    waits: list[float] = []
    transport = _Transport(
        {CFTC_FRAGMENT: {"data": {}}, ETF_FRAGMENT: {"data": {}}},
        {BINANCE_FRAGMENT: []},
    )
    adapter = MetalAdapter(
        METAL_INSTRUMENTS["gold"],
        transport=transport,
        clock=lambda: FIXED_NOW,
        sleeper=waits.append,
    )

    with pytest.raises(DataSourceError) as error:
        adapter.fetch_engine_input()

    assert waits == []
    assert len(transport.value_requests) == len(METAL_QUOTE_SYMBOLS["gold"])
    assert f"binance:{BINANCE_PAXG}: metal.binance 为空数组：{BINANCE_PAXG}" in str(
        error.value
    )


def test_binance_quote_reuses_exchange_health() -> None:
    """D3：Binance 走 9-46 那份 `_SOURCE_HEALTH`（键 = binance:PAXGUSDT），阈值/时长不放宽。"""
    clock = _Monotonic()
    transport = _DownTransport()
    adapter = MetalAdapter(
        METAL_INSTRUMENTS["gold"],
        transport=transport,
        clock=lambda: FIXED_NOW,
        monotonic=clock,
        sleeper=lambda _wait: None,
    )

    for _ in range(FAIL_THRESHOLD):
        with pytest.raises(DataSourceError):
            adapter.fetch_engine_input()

    assert source_health(f"binance:{BINANCE_PAXG}") == SourceHealth(
        failures=FAIL_THRESHOLD, open_until=clock.now + OPEN_SECONDS
    )

    transport.value_requests.clear()
    with pytest.raises(DataSourceError) as error:
        adapter.fetch_engine_input()

    assert transport.value_requests == []  # 两个代币都熔断：一个请求都不再发
    assert f"binance:{BINANCE_PAXG}: {BREAKER_SKIPPED}" in str(error.value)

    clock.advance(OPEN_SECONDS)
    transport.value_requests.clear()
    with pytest.raises(DataSourceError):
        adapter.fetch_engine_input()

    assert len(transport.value_requests) == RETRY_ATTEMPTS * len(
        METAL_QUOTE_SYMBOLS["gold"]
    )  # 到点自动半开：各试一轮


def test_binance_quote_recovers_and_clears_health(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """半开探测成功 → 连续失败计数清零（恢复后不该继续熔断）。"""
    clock = _Monotonic()
    adapter = MetalAdapter(
        METAL_INSTRUMENTS["gold"],
        transport=_DownTransport(),
        clock=lambda: FIXED_NOW,
        monotonic=clock,
        sleeper=lambda _wait: None,
    )
    for _ in range(FAIL_THRESHOLD):
        with pytest.raises(DataSourceError):
            adapter.fetch_engine_input()

    clock.advance(OPEN_SECONDS)
    MetalAdapter(
        METAL_INSTRUMENTS["gold"],
        transport=_binance_transport(coinglass_payloads),
        clock=lambda: FIXED_NOW,
        monotonic=clock,
        sleeper=lambda _wait: None,
    ).fetch_engine_input()

    assert source_health(f"binance:{BINANCE_PAXG}") == SourceHealth()


def test_binance_transport_without_value_capability_degrades() -> None:
    """传输只有 `get_json`（窄实现）→ 直接降级 exchange，不抛 AttributeError。"""

    class _JsonOnly:
        def get_json(
            self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
        ) -> Mapping[str, Any]:
            raise DataSourceError("未预期的地址：push2his")

    adapter = MetalAdapter(
        METAL_INSTRUMENTS["gold"],
        transport=_JsonOnly(),  # 故意不带 get_json_value：验证窄传输能降级
        clock=lambda: FIXED_NOW,
        sleeper=lambda _wait: None,
    )

    with pytest.raises(DataSourceError) as error:
        adapter.fetch_engine_input()

    assert "metal.binance 传输不支持 get_json_value" in str(error.value)


# —— Binance 日线解析（行序 / 日期 / 数值） ——


def test_binance_quote_fields_are_exact() -> None:
    """`[开盘时间(ms), 开, 高, 低, 收, 量]` 逐字段钉死（把高/收弄反会让 zone 价位错位）。"""
    quote = metal_quote_from_klines([PAXG_ROW], token=BINANCE_PAXG)

    assert quote == {
        "name": BINANCE_PAXG,
        "trade_date": BINANCE_TRADE_DATE,
        "open": BINANCE_OPEN,
        "last": BINANCE_CLOSE,
        "high": BINANCE_HIGH,
        "low": BINANCE_LOW,
        "volume": BINANCE_VOLUME,
    }


def test_binance_quote_uses_last_row() -> None:
    """`limit` 若被上游忽略（回多根）→ 取最后一行（最近的一根），不是第一行。"""
    older = [BINANCE_OPEN_MS - 86_400_000, "1", "2", "0.5", "1.5", "7"]

    quote = metal_quote_from_klines([older, PAXG_ROW], token=BINANCE_PAXG)

    assert quote["last"] == BINANCE_CLOSE
    assert quote["trade_date"] == BINANCE_TRADE_DATE


SHORT_ROW = ["1", "2", "3", "4", "5"]


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        ({"klines": []}, "metal.binance 必须是数组：PAXGUSDT"),
        ("2026-01-05", "metal.binance 必须是数组：PAXGUSDT"),
        ([], "metal.binance 为空数组：PAXGUSDT"),
        ([{"x": 1}], "metal.binance 行字段不足：{'x': 1}"),
        ([SHORT_ROW], f"metal.binance 行字段不足：{SHORT_ROW}"),
        (
            [[BINANCE_OPEN_MS, "x", "2716.0", "2651.0", "2701.0", "1002.0"]],
            "metal.binance 数值非法：'x'",
        ),
        (
            [[BINANCE_OPEN_MS, True, "2716.0", "2651.0", "2701.0", "1002.0"]],
            "metal.binance 数值非法：True",
        ),
    ],
    ids=[
        "not-array",
        "string",
        "empty",
        "row-not-array",
        "short-row",
        "bad-number",
        "bool-number",
    ],
)
def test_binance_quote_structure_errors_are_exact(
    payload: object, expected: str
) -> None:
    """结构/数值错一律 `metal.binance …`（不吞成 IndexError，也不填 0）。"""
    with pytest.raises(DataSourceError) as error:
        metal_quote_from_klines(payload, token=BINANCE_PAXG)

    assert str(error.value) == expected


@pytest.mark.parametrize(
    "opened_at",
    ["2026-01-05", None, True, -1],
    ids=["string", "none", "bool", "negative"],
)
def test_binance_quote_rejects_bad_open_time(opened_at: object) -> None:
    """开盘时间非数值/负数 → 报错（不拿坏日期糊过去）。"""
    row = [opened_at, "2681.0", "2716.0", "2651.0", "2701.0", "1002.0"]

    with pytest.raises(DataSourceError) as error:
        metal_quote_from_klines([row], token=BINANCE_PAXG)

    assert str(error.value) == f"metal.binance 开盘时间非法：{opened_at!r}（PAXGUSDT）"
