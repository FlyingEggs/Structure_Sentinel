"""适配层契约：注册表、参数、杠杆裁决、质量闸门、装配接线与 BTC 供数。"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest

from structure_sentinel.models.contracts import (
    DataQuality,
    Direction,
    OrderInstruction,
    OrderType,
)
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.models.market import FundingFlowSnapshot, MarketSnapshot
from structure_sentinel.services import adapters as adapters_module
from structure_sentinel.services.adapters import (
    adapter_for,
    available_instruments,
    effective_leverage_cap,
    get_params,
    quality_gate,
)
from structure_sentinel.services.adapters.binance_spot import MAJOR_INSTRUMENTS
from structure_sentinel.services.adapters.btc import (
    BTC_CONSTRAINTS,
    BTC_PARAMS,
    BtcAdapter,
    CryptoAdapter,
)
from structure_sentinel.services.adapters.wiring import build_source, compute_staleness
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.coinglass import CoinGlassConfig, utc_now
from structure_sentinel.services.sources.http import HttpxTransport

BTC_TIME_STOP_DAYS = 5
MAJOR_INSTRUMENT_COUNT = 8
# `make_trade_plan` 的默认值：断言整对象相等时用同一批常量，避免浮点字面量歧义
PLAN_SIZE_PCT = 0.01
PLAN_ENTRY_PRICE = 100.0


class _RecordingTransport:
    """记录每次请求的 url / params / headers，供接线断言。"""

    def __init__(self, payloads: Mapping[str, Mapping[str, Any]]) -> None:
        self._payloads = payloads
        self.requests: list[tuple[str, dict[str, str], dict[str, str]]] = []

    def get_json(
        self,
        url: str,
        *,
        params: Mapping[str, str],
        headers: Mapping[str, str],
    ) -> Mapping[str, Any]:
        self.requests.append((url, dict(params), dict(headers)))
        for fragment, payload in self._payloads.items():
            if fragment in url:
                return payload
        raise DataSourceError(f"未预期的地址：{url}")


class _RecordingSource:
    """记录装配参数的数据源替身。"""

    def __init__(self, api_key: str, transport: Any, *, clock: Any, config: Any = None):
        self.api_key = api_key
        self.transport = transport
        self.clock = clock
        self.config = config

    def fetch(self) -> MarketSnapshot:
        return MarketSnapshot(as_of="stub", price=1.0)


class _StubSource:
    """返回固定快照的数据源替身，用于数据质量断言。"""

    def __init__(self, snapshot: MarketSnapshot) -> None:
        self._snapshot = snapshot

    def fetch(self) -> MarketSnapshot:
        return self._snapshot


def _payloads(coinglass_payloads: Any) -> dict[str, Mapping[str, Any]]:
    return {
        "/price/current": coinglass_payloads("coinglass_price.json"),
        "/liquidation/heatmap/model3": coinglass_payloads("coinglass_heatmap.json"),
        "/funding-rate/aggregated": coinglass_payloads("coinglass_funding.json"),
        "/etf/bitcoin/flow-history": coinglass_payloads("coinglass_etf.json"),
    }


def test_registry_exposes_supported_instruments() -> None:
    """品种清单必须显式暴露（BTC + ETH + 美股 + 金属 + 商品 + 现货代币 + 卡 9-36 主流币 + 阶段 B 的 46 只美股 + 阶段 C 的 18 个商品 + 卡 9-48 的原油，共 91 个）。"""
    assert available_instruments() == (
        "aapl",
        "aapl_b",
        "abbv",
        "ada",
        "aluminum",
        "amd",
        "amzn",
        "anet",
        "ant",
        "asml",
        "avgo",
        "azn",
        "bac",
        "bnb",
        "brk_a",
        "brk_b",
        "btc",
        "cat",
        "coin_b",
        "coking_coal",
        "copper",
        "cost",
        "cotton",
        "crude_oil",
        "csco",
        "cvx",
        "eth",
        "ethylene_glycol",
        "ge",
        "glass",
        "gold",
        "goog",
        "googl",
        "hd",
        "hog",
        "hot_rolled_coil",
        "hype",
        "ibm",
        "intc",
        "iron_ore",
        "jnj",
        "jpm",
        "ko",
        "link",
        "lly",
        "ma",
        "meta",
        "methanol",
        "mrk",
        "msft",
        "msft_b",
        "mstr_b",
        "mu",
        "nvda",
        "nvda_b",
        "nvs",
        "orcl",
        "panw",
        "paxg",
        "pg",
        "pltr",
        "pm",
        "polypropylene",
        "pta",
        "pvc",
        "rapeseed_oil",
        "rebar",
        "rtx",
        "shel",
        "silver",
        "skhy",
        "soda_ash",
        "sol",
        "soybean_meal",
        "spcx",
        "sugar",
        "tmo",
        "trx",
        "tsla",
        "tsla_b",
        "tsm",
        "txn",
        "unh",
        "urea",
        "v",
        "wmt",
        "xag",
        "xaut",
        "xom",
        "xrp",
        "zec",
    )


def test_crypto_majors_are_wired_to_crypto_adapter() -> None:
    """卡 9-36 阶段 A：8 个现货主流币必须进注册表、参数与 MAJOR_INSTRUMENTS 一致、走 CryptoAdapter。"""
    assert len(MAJOR_INSTRUMENTS) == MAJOR_INSTRUMENT_COUNT
    for name, params in MAJOR_INSTRUMENTS.items():
        assert get_params(name) == params
        assert isinstance(adapter_for(name), CryptoAdapter)


def test_unknown_instrument_is_rejected() -> None:
    """未知品种必须报错，禁止静默回退到默认品种。"""
    with pytest.raises(SnapshotValidationError) as error:
        get_params("xau")

    assert error.value.field == "instrument"
    assert "xau" in error.value.detail


def test_adapter_for_unknown_instrument_is_rejected() -> None:
    """装配适配器时同样不允许未知品种。"""
    with pytest.raises(SnapshotValidationError) as error:
        adapter_for("wheat")

    assert error.value.field == "instrument"


def test_btc_params_are_exact() -> None:
    """BTC 参数是风控唯一来源，取值必须精确。"""
    assert BTC_PARAMS.instrument == "btc"
    assert BTC_PARAMS.asset_class == "CRYPTO"
    assert BTC_PARAMS.symbol == "BTCUSDT"
    assert BTC_PARAMS.exchange == "Binance"
    assert BTC_PARAMS.timeframe == "SWING"
    assert BTC_PARAMS.max_leverage == pytest.approx(3.0)
    assert BTC_PARAMS.max_risk_per_trade_pct == pytest.approx(0.02)
    assert BTC_PARAMS.max_position_pct == pytest.approx(0.10)
    assert BTC_PARAMS.stop_distance_pct == pytest.approx(0.02)
    assert BTC_PARAMS.time_stop_days == BTC_TIME_STOP_DAYS
    assert BTC_PARAMS.anchor_symbols == ("DXY", "NDX", "US10Y")
    assert BTC_PARAMS.blackout_events == ("FOMC", "CPI", "NFP")


def test_btc_constraints_are_exact() -> None:
    """BTC 的交易约束：7×24、T+0、无涨跌停、无保证金。"""
    assert BTC_CONSTRAINTS.trading_hours == (("00:00", "24:00"),)
    assert BTC_CONSTRAINTS.is_holiday_eve is False
    assert BTC_CONSTRAINTS.t_plus == 0
    assert BTC_CONSTRAINTS.price_limit_pct is None
    assert BTC_CONSTRAINTS.margin_ratio is None
    assert BTC_CONSTRAINTS.leverage_cap == pytest.approx(3.0)
    assert BTC_CONSTRAINTS.min_order_size == pytest.approx(0.001)
    assert BTC_CONSTRAINTS.tick_size == pytest.approx(0.01)
    assert BTC_CONSTRAINTS.compliance_status == "FREE"


@pytest.mark.parametrize(
    ("params_cap", "market_cap", "expected"),
    [(3.0, 2.0, 2.0), (2.0, 3.0, 2.0), (2.0, 2.0, 2.0)],
)
def test_leverage_cap_takes_the_stricter_one(
    params_cap: float, market_cap: float, expected: float
) -> None:
    """杠杆唯一裁决点：品种风控上限与市场允许上限取更严者。"""
    params = replace(BTC_PARAMS, max_leverage=params_cap)
    constraints = replace(BTC_CONSTRAINTS, leverage_cap=market_cap)

    assert effective_leverage_cap(params, constraints) == pytest.approx(expected)


@pytest.mark.parametrize(
    ("staleness", "completeness", "expected"),
    [(0.0, 1.0, True), (60.0, 0.80, True), (60.1, 1.0, False), (0.0, 0.799, False)],
)
def test_quality_gate_boundaries(
    staleness: float, completeness: float, expected: bool
) -> None:
    """质量闸门是闭区间：陈旧度 ≤ 上限且完整度 ≥ 下限才放行。"""
    quality = DataQuality(
        sources=("coinglass",), staleness_seconds=staleness, completeness=completeness
    )

    assert (
        quality_gate(quality, max_staleness_s=60.0, min_completeness=0.80) is expected
    )


def test_build_source_uses_defaults() -> None:
    """未提供任何依赖时，装配出空 key + HttpxTransport + 系统 UTC 时钟。"""
    source: Any = build_source(None, None, None, factory=_RecordingSource)

    assert source.api_key == ""
    assert isinstance(source.transport, HttpxTransport)
    assert source.clock is utc_now
    assert source.config is None


def test_build_source_passes_config() -> None:
    """品种配置必须透传给数据源工厂。"""
    config = CoinGlassConfig(symbol="BTCUSDT", exchange="Binance")

    source: Any = build_source("k", None, None, factory=_RecordingSource, config=config)

    assert source.config is config


def test_build_source_passes_explicit_values(fixed_now: datetime) -> None:
    """显式传入的 key / 传输 / 时钟必须原样透传。"""
    transport = HttpxTransport()
    clock = lambda: fixed_now  # noqa: E731

    source: Any = build_source("secret", transport, clock, factory=_RecordingSource)

    assert source.api_key == "secret"
    assert source.transport is transport
    assert source.clock is clock


@pytest.mark.parametrize(
    ("as_of", "offset_s", "expected"),
    [
        ("2025-12-10T20:30:00Z", 10, 10.0),
        ("2025-12-10T20:30:00Z", -5, 0.0),
        ("2025-12-10T20:30:00", 10, 10.0),
        ("not-a-timestamp", 0, math.inf),
    ],
)
def test_compute_staleness(as_of: str, offset_s: int, expected: float) -> None:
    """陈旧度：解析失败视为过期（inf），未来时间戳夹到 0，无时区按 UTC。"""
    now = datetime(2025, 12, 10, 20, 30, tzinfo=timezone.utc) + timedelta(
        seconds=offset_s
    )

    result = compute_staleness(as_of, now)

    if math.isinf(expected):
        assert math.isinf(result)
    else:
        assert result == pytest.approx(expected)


def test_btc_adapter_requests_symbol_and_exchange(
    coinglass_payloads: Any, fixed_now: datetime
) -> None:
    """适配器必须把品种参数（symbol/exchange）与 API key 带进请求。"""
    transport = _RecordingTransport(_payloads(coinglass_payloads))
    adapter = BtcAdapter(api_key="key", transport=transport, clock=lambda: fixed_now)

    adapter.fetch_engine_input()

    assert len(transport.requests) == len(_payloads(coinglass_payloads))
    assert {params["symbol"] for _, params, _ in transport.requests} == {"BTCUSDT"}
    assert {params["exchange"] for _, params, _ in transport.requests} == {"Binance"}
    assert {headers["CG-API-KEY"] for _, _, headers in transport.requests} == {"key"}


def test_btc_engine_input_assembles_contract(
    coinglass_payloads: Any, fixed_now: datetime
) -> None:
    """供数必须装配出完整 EngineInput：市场数据 + 约束 + 质量。"""
    transport = _RecordingTransport(_payloads(coinglass_payloads))
    adapter = BtcAdapter(api_key="key", transport=transport, clock=lambda: fixed_now)

    result = adapter.fetch_engine_input()

    assert result.market.price == pytest.approx(48_400.0)
    assert result.market.as_of == fixed_now.isoformat()
    assert result.constraints == BTC_CONSTRAINTS
    assert result.macro is None
    assert result.state is None
    assert result.quality.sources == ("coinglass",)
    assert result.quality.completeness == pytest.approx(1.0)
    assert result.quality.staleness_seconds == pytest.approx(0.0)


@pytest.mark.parametrize(
    ("snapshot", "expected_completeness"),
    [
        (MarketSnapshot(as_of="2025-12-10T20:30:00Z", price=100.0), 0.5),
        (
            MarketSnapshot(
                as_of="2025-12-10T20:30:00Z",
                price=100.0,
                funding=FundingFlowSnapshot(
                    funding_rate=0.0,
                    short_liquidation_share=0.0,
                    cvd=0.0,
                    etf_net_flow_usd=0.0,
                ),
            ),
            0.75,
        ),
    ],
)
def test_completeness_counts_filled_required_fields(
    snapshot: MarketSnapshot, expected_completeness: float, fixed_now: datetime
) -> None:
    """缺失任何必填字段都会拉低完整度（价格 + 时间 + 燃料 + 资金）。"""
    adapter = BtcAdapter(
        api_key="key",
        clock=lambda: fixed_now,
        source_factory=lambda *args, **kwargs: _StubSource(snapshot),
    )

    result = adapter.fetch_engine_input()

    assert result.quality.completeness == pytest.approx(expected_completeness)


def test_btc_session_is_always_open(fixed_now: datetime) -> None:
    """BTC 7×24：任何时刻都处于开市状态。"""
    adapter = BtcAdapter(api_key="key", clock=lambda: fixed_now)

    state = adapter.session_state(fixed_now)

    assert state.is_open is True
    assert state.label == "24x7"


def test_btc_has_no_event_windows_yet(fixed_now: datetime) -> None:
    """事件日历尚未接入，返回空元组而不是伪造窗口。"""
    adapter = BtcAdapter(api_key="key", clock=lambda: fixed_now)

    assert adapter.event_windows() == ()


def test_btc_anchor_symbols_come_from_params(fixed_now: datetime) -> None:
    """相关性锚定资产来自品种参数，不硬编码在适配器里。"""
    adapter = BtcAdapter(api_key="key", clock=lambda: fixed_now)

    assert adapter.anchor_symbols() == ("DXY", "NDX", "US10Y")
    assert adapter.params is BTC_PARAMS


def test_btc_adapter_honours_custom_params(
    coinglass_payloads: Any, fixed_now: datetime
) -> None:
    """换成非默认 symbol/exchange 后请求必须跟着变（否则 config 传不传都一样）。"""
    params = replace(BTC_PARAMS, symbol="ETHUSDT", exchange="OKX")
    transport = _RecordingTransport(_payloads(coinglass_payloads))
    adapter = BtcAdapter(
        params, api_key="key", transport=transport, clock=lambda: fixed_now
    )

    adapter.fetch_engine_input()

    assert {sent["symbol"] for _, sent, _ in transport.requests} == {"ETHUSDT"}
    assert {sent["exchange"] for _, sent, _ in transport.requests} == {"OKX"}


def test_quality_reports_real_staleness(fixed_now: datetime) -> None:
    """陈旧度必须按快照时间真实计算，不能用默认 0 冒充。"""
    snapshot = MarketSnapshot(
        as_of=(fixed_now - timedelta(seconds=30)).isoformat(), price=100.0
    )
    adapter = BtcAdapter(
        api_key="key",
        clock=lambda: fixed_now,
        source_factory=lambda *args, **kwargs: _StubSource(snapshot),
    )

    result = adapter.fetch_engine_input()

    assert result.quality.staleness_seconds == pytest.approx(30.0)


def test_build_source_keeps_empty_key_even_with_config() -> None:
    """提供了 config 也要保证缺省 key 是空串，不能用别的占位符。"""
    source: Any = build_source(
        None, None, None, factory=_RecordingSource, config=CoinGlassConfig()
    )

    assert source.api_key == ""


def test_adapter_for_passes_params_and_dependencies(
    monkeypatch: Any, fixed_now: datetime
) -> None:
    """装配必须把登记的参数与注入依赖原样交给工厂。"""
    custom = replace(BTC_PARAMS, instrument="probe", symbol="PROBEUSDT")
    received: list[tuple[Any, dict[str, Any]]] = []

    def factory(params: Any, **kwargs: Any) -> Any:
        received.append((params, kwargs))
        return object()

    monkeypatch.setitem(
        adapters_module._REGISTRY,
        "probe",
        adapters_module._Registration(params=custom, factory=factory),
    )
    transport = HttpxTransport()
    clock = lambda: fixed_now  # noqa: E731

    adapters_module.adapter_for(
        "probe", api_key="key", transport=transport, clock=clock
    )

    params, kwargs = received[0]
    assert params is custom
    assert kwargs["api_key"] == "key"
    assert kwargs["transport"] is transport
    assert kwargs["clock"] is clock


@pytest.mark.parametrize(
    ("direction", "order_type"),
    [("SHORT", "LIMIT"), ("LONG", "MARKET")],
)
def test_btc_translate_order_builds_exact_instruction(
    make_trade_plan: Any, direction: Direction, order_type: OrderType
) -> None:
    """下单指令逐字段等于计划：symbol 取品种参数，其余一一对应。"""
    plan = make_trade_plan(direction=direction, order_type=order_type)

    instruction = BtcAdapter(api_key="key").translate_order(plan)

    assert instruction == OrderInstruction(
        symbol="BTCUSDT",
        side=direction,
        quantity=PLAN_SIZE_PCT,
        price=PLAN_ENTRY_PRICE,
        order_type=order_type,
    )
