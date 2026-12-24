"""金属/商品适配器与三个客户端的内部契约。

为什么要单独一份：**fixture 取值重复会给变异体当掩护**——
`min_order_size` 与 `tick_size` 相等时，"字段名互换"的变异体产出的对象与正确值**完全相等**，
整对象断言也抓不住。这里统一用「差异化 fixture + 逐字段可分辨」的输入。
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import datetime, timezone
from typing import Any

import pytest

from structure_sentinel.models.contracts import (
    CapitalFlow,
    InstrumentParams,
    TradingConstraints,
)
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.models.market import LiquidationZone
from structure_sentinel.services.adapters.commodity import (
    COMMODITY_INSTRUMENTS,
    COMMODITY_LISTED,
    CONTRACT_MULTIPLIERS,
    CommodityAdapter,
    _commodity_params,
    _flag,
    _multiplier,
)
from structure_sentinel.services.adapters.commodity import (
    _quality as commodity_quality,
)
from structure_sentinel.services.adapters.metal import (
    CONTRACT_SIZE_OZ,
    METAL_INSTRUMENTS,
    MetalAdapter,
    _metal_params,
    _symbol_of,
)
from structure_sentinel.services.adapters.metal import (
    _quality as metal_quality,
)
from structure_sentinel.services.adapters.metal import (
    _text_or_none as metal_text_or_none,
)
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.cftc import DEFAULT_BASE_URL as CFTC_URL
from structure_sentinel.services.sources.cftc import CftcClient
from structure_sentinel.services.sources.exchange import DEFAULT_BASE_URL as EX_URL
from structure_sentinel.services.sources.exchange import ExchangeClient

FIXED_NOW = datetime(2026, 1, 6, 2, 0, tzinfo=timezone.utc)
QUOTE_FRAGMENT = "/api/qt/stock/kline/get"
SEATS_FRAGMENT = "/futures/seats"
# 卡 9-43：席位真源 = 新浪全合约（主力合约派生）+ 持仓页 HTML
POSITIONS_FRAGMENT = "vFutures_Positions_cjcc.php"
SINA_CONTRACTS: list[dict[str, str]] = [
    {
        "symbol": "RB2605",
        "name": "螺纹钢2605",
        "exchange": "shfe",
        "trade": "3450.000",
        "high": "3520.000",
        "low": "3380.000",
        "position": "1500000",
        "volume": "300000",
        "tradedate": "2026-01-05",
    },
]


def _seats_html(payload: Mapping[str, Any] | None) -> str:
    """旧席位载荷 → 新浪持仓页 HTML（保持既有断言数值不变）。"""
    data = payload.get("data") if isinstance(payload, Mapping) else None
    rows = data.get("seats") if isinstance(data, Mapping) else None
    items = (
        [row for row in rows if isinstance(row, Mapping)]
        if isinstance(rows, list)
        else []
    )
    longs = "".join(
        f"<tr><td>{index}</td><td> {row.get('name', '会员')} </td><td>10000</td>"
        f"<td>{row.get('net_long_change', 0)}</td></tr>"
        for index, row in enumerate(items, start=1)
    )
    shorts = "".join(
        f"<tr><td>{index}</td><td> {row.get('name', '会员')} </td><td>10000</td>"
        f"<td>{row.get('net_short_change', 0)}</td></tr>"
        for index, row in enumerate(items, start=1)
    )
    head = (
        "<tr><th>名次</th><th>会员简称</th><th class='number'>{side}</th>"
        "<th class='number'>比上交易增减</th></tr>"
    )
    return (
        "<html><body>"
        f"<table>{head.format(side='成交量')}<tr><td>1</td><td> 东证期货 </td>"
        "<td>10000</td><td>-8118</td></tr></table>"
        f"<table>{head.format(side='多单持仓')}{longs}</table>"
        f"<table>{head.format(side='空单持仓')}{shorts}</table>"
        "</body></html>"
    )


CFTC_FRAGMENT = "/cftc/positions"
ETF_FRAGMENT = "/etf/flows"
PRICE_GOLD = 2680.0
# 卡 9-43：东财 kline 载荷（`lmt=1` 只回一行；行序 = 日期, 开, 收, 高, 低, 量）
KLINE_LAST = 3450.0
KLINE_HIGH = 3520.0
KLINE_LOW = 3380.0
KLINE_ROW = f"2026-01-05,{KLINE_LAST},{KLINE_LAST},{KLINE_HIGH},{KLINE_LOW},1000"
KLINE_PAYLOAD: dict[str, object] = {
    "data": {"name": "螺纹钢主连", "klines": [KLINE_ROW]}
}


class _Transport:
    def __init__(self, payloads: Mapping[str, Mapping[str, Any]]) -> None:
        self._payloads = payloads

    def get_json(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Mapping[str, Any]:
        for fragment, payload in self._payloads.items():
            if fragment in url:
                return payload
        raise DataSourceError(f"未预期的地址：{url}")

    def get_json_value(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Any:
        """卡 9-43：新浪「全合约」数组端口（主力合约派生用）。"""
        return SINA_CONTRACTS

    def get_text(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> str:
        """卡 9-13/9-43：商品适配器会取新浪日线；席位走持仓页 HTML（按 URL 分派）。"""
        if POSITIONS_FRAGMENT in url:
            return _seats_html(self._payloads.get(SEATS_FRAGMENT))
        return (
            'var _RB0=([{"d": "2026-01-05", "o": "1", "h": "2", '
            '"l": "0.5", "c": "1.5", "v": "10", "p": "20"}]);'
        )


def _metal_adapter(load: Callable[[str], Mapping[str, Any]]) -> MetalAdapter:
    transport = _Transport(
        {
            QUOTE_FRAGMENT: load("exchange_quote_gold_distinct.json"),
            CFTC_FRAGMENT: load("cftc_gold.json"),
            ETF_FRAGMENT: load("etf_flow_nvda.json"),
        }
    )
    return MetalAdapter(
        METAL_INSTRUMENTS["gold"], transport=transport, clock=lambda: FIXED_NOW
    )


def _commodity_adapter(load: Callable[[str], Mapping[str, Any]]) -> CommodityAdapter:
    transport = _Transport(
        {
            QUOTE_FRAGMENT: load("exchange_quote_rb_distinct.json"),
            SEATS_FRAGMENT: load("eastmoney_seats_rb.json"),
        }
    )
    return CommodityAdapter(
        COMMODITY_INSTRUMENTS["rebar"], transport=transport, clock=lambda: FIXED_NOW
    )


def test_metal_constraints_with_distinct_values(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """六个规则字段两两取值不同 → 字段名互换也会被抓到。"""
    constraints = _metal_adapter(coinglass_payloads).fetch_engine_input().constraints

    assert constraints == TradingConstraints(
        trading_hours=(("07:00", "21:00"),),
        is_holiday_eve=False,
        t_plus=0,
        price_limit_pct=5.5,
        margin_ratio=0.12,
        leverage_cap=2.0,
        min_order_size=2.0,
        tick_size=0.5,
        compliance_status="FREE",
        next_rollover_date="2026-02-25",
    )


def test_metal_capital_is_exact(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    capital = _metal_adapter(coinglass_payloads).fetch_engine_input().capital

    assert capital == CapitalFlow(
        cftc_net_long=185000.0,
        etf_gold_flow=-40_800_000.0,
        net_buy_ratio=0.61,
        volume_change_pct=8.5,
    )


def test_metal_quality_is_complete(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """三路数据齐 → sources 三元组 + completeness 恰为 1.0。"""
    quality = _metal_adapter(coinglass_payloads).fetch_engine_input().quality

    assert quality.sources == ("exchange", "cftc", "etf_flow")
    assert quality.completeness == pytest.approx(1.0)
    assert quality.staleness_seconds == pytest.approx(0.0)


def test_metal_quality_degrades_when_a_source_is_empty() -> None:
    """有一路返回空对象 → completeness 必须是 2/3（不是默认的 1.0）。"""
    quality = metal_quality(quote={"last": 1.0}, cftc={}, etf={"net_flow_usd": 1.0})

    assert quality.completeness == pytest.approx(2 / 3)
    assert quality.staleness_seconds == pytest.approx(0.0)


def test_metal_zone_is_exact(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """净多 zone 的字段逐一钉死（来源/质量/方向/名义额）。"""
    zones = _metal_adapter(coinglass_payloads).fetch_engine_input().market.zones

    assert zones == (
        LiquidationZone(
            price=2715.0,
            notional_usd=12000.0 * CONTRACT_SIZE_OZ * PRICE_GOLD,
            side="long",
            quality="HIGH",
            source="cftc_net_long",
            fuel_type="SEAT_SQUEEZE",
        ),
    )


def test_metal_symbol_map_rejects_unknown() -> None:
    with pytest.raises(SnapshotValidationError) as error:
        _symbol_of({"gold": "GC"}, "silverish", "cftc_symbol")

    assert error.value.field == "metal.cftc_symbol"
    assert error.value.detail == "品种 silverish 没有配置 cftc_symbol"


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        ({"next_rollover_date": "2026-02-25"}, "2026-02-25"),
        ({"x": 1}, None),
        ({"next_rollover_date": ""}, None),
    ],
)
def test_metal_text_or_none(payload: Mapping[str, Any], expected: str | None) -> None:
    assert metal_text_or_none(payload, "next_rollover_date") == expected


def test_commodity_constraints_with_distinct_values(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """商品约束整对象（margin 0.13 / min_order 3.0 / tick 1.0 两两不同）。"""
    constraints = (
        _commodity_adapter(coinglass_payloads).fetch_engine_input().constraints
    )

    assert constraints == TradingConstraints(
        trading_hours=(("01:00", "07:00"), ("13:00", "15:00")),
        is_holiday_eve=False,
        t_plus=0,
        price_limit_pct=7.0,
        margin_ratio=0.13,
        leverage_cap=2.0,
        min_order_size=3.0,
        tick_size=1.0,
        compliance_status="REPORT_REQUIRED",
        next_rollover_date="2026-01-15",
    )


def test_commodity_capital_is_exact(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    capital = _commodity_adapter(coinglass_payloads).fetch_engine_input().capital

    assert capital == CapitalFlow(
        roll_yield=0.118,
        term_structure="BACKWARDATION",
        seat_net_long_change=8000.0,
        seat_consensus="BULLISH",
        net_buy_ratio=0.57,
        volume_change_pct=-12.5,
    )


def test_commodity_quality_is_complete(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    quality = _commodity_adapter(coinglass_payloads).fetch_engine_input().quality

    assert quality.sources == ("exchange", "eastmoney")
    assert quality.completeness == pytest.approx(1.0)
    assert quality.staleness_seconds == pytest.approx(0.0)


def test_commodity_quality_degrades_when_a_source_is_empty() -> None:
    """有一路返回空对象 → completeness 必须是 1/2（不是默认的 1.0）。"""
    quality = commodity_quality(quote={"last": 1.0}, seats={})

    assert quality.completeness == pytest.approx(0.5)
    assert quality.staleness_seconds == pytest.approx(0.0)


def test_commodity_zone_is_exact(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """净多 → 上方 zone：价位 high、名义额 = 净变化 × 乘数 × 价格。"""
    zones = _commodity_adapter(coinglass_payloads).fetch_engine_input().market.zones

    assert zones == (
        LiquidationZone(
            price=3520.0,
            notional_usd=(16000.0 - 8000.0) * 10.0 * 3450.0,
            side="long",
            quality="MEDIUM",
            source="eastmoney_seat",
            fuel_type="SEAT_SQUEEZE",
        ),
    )


# —— 三个客户端的接线（URL / params / headers / 默认重试与缓存）——


class _Recorder:
    """记录请求，返回固定 ``data`` 段。"""

    def __init__(self, payload: Mapping[str, Any] | None = None) -> None:
        self._payload = payload if payload is not None else {"data": {"ok": 1}}
        self.requests: list[tuple[str, dict[str, str], dict[str, str]]] = []

    def get_json(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Mapping[str, Any]:
        self.requests.append((url, dict(params), dict(headers)))
        return self._payload


@pytest.mark.parametrize(
    ("factory", "default_url", "path", "section"),
    [
        (CftcClient, CFTC_URL, "/cftc/positions", "cftc"),
    ],
)
def test_client_wiring(
    factory: Callable[..., Any], default_url: str, path: str, section: str
) -> None:
    """客户端必须用默认 base_url + 正确路径 + symbol 参数 + accept 头。"""
    transport = _Recorder()

    client = factory(transport)
    data = client.fetch("RB")

    url, params, headers = transport.requests[0]
    assert url == f"{default_url}{path}"
    assert params == {"symbol": "RB"}
    assert headers == {"accept": "application/json"}
    assert data == {"ok": 1}


def test_exchange_client_wiring() -> None:
    """卡 9-43：`ExchangeClient` 走东财 `push2his` kline（`secid` 由交易所 + 品种派生）。"""
    transport = _Recorder(KLINE_PAYLOAD)

    data = ExchangeClient(transport).fetch("RB", exchange="SHFE")

    url, params, headers = transport.requests[0]
    assert url == f"{EX_URL}/api/qt/stock/kline/get"
    assert params["secid"] == "113.rbm"
    assert params["klt"] == "101"
    assert headers == {
        "accept": "application/json",
        "referer": "https://quote.eastmoney.com/",
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
    }
    assert data["last"] == KLINE_LAST
    assert data["high"] == KLINE_HIGH
    assert data["low"] == KLINE_LOW


def test_client_returns_data_section() -> None:
    """只返回 ``data`` 段；缺 ``data`` 或不是对象要报错，不能返回原始 payload。"""
    assert CftcClient(_Recorder({"data": {"net_long": 1.0}})).fetch("GC") == {
        "net_long": 1.0
    }
    with pytest.raises(DataSourceError, match=r"cftc\.data"):
        CftcClient(_Recorder({"no_data": 1})).fetch("GC")
    with pytest.raises(DataSourceError, match=r"exchange\.data"):
        ExchangeClient(_Recorder({"data": [1]})).fetch("RB")


@pytest.mark.parametrize(
    ("factory", "section"),
    [
        (CftcClient, "cftc"),
        (ExchangeClient, "exchange"),
    ],
)
def test_client_rejects_non_mapping_data(
    factory: Callable[..., Any], section: str
) -> None:
    with pytest.raises(DataSourceError, match=f"{section}.data 必须是 JSON 对象"):
        factory(_Recorder({"data": "text"})).fetch("X")


def test_client_custom_base_url_is_honoured() -> None:
    """base_url 可注入（录制替身走本地地址）。"""
    transport = _Recorder()

    CftcClient(transport, base_url="https://local.test").fetch("GC")

    assert transport.requests[0][0].startswith("https://local.test")


# —— 模块常量契约：把 `_metal_params` / `_commodity_params` 的构造纳入覆盖 ——


def test_metal_param_templates_are_exact() -> None:
    """两个金属品种的参数模板逐字段固定（改一个字段就得改测试）。"""
    expected_gold = InstrumentParams(
        instrument="gold",
        asset_class="METAL",
        symbol="XAUUSD",
        exchange="COMEX",
        timeframe="SWING",
        max_leverage=2.0,
        max_risk_per_trade_pct=0.02,
        max_position_pct=0.10,
        stop_distance_pct=0.008,
        time_stop_days=5,
        anchor_symbols=("REAL_YIELD",),
        blackout_events=("FOMC", "CPI"),
        fuel_min_strength=2.1e8,
    )
    expected_xag = replace(expected_gold, instrument="xag", symbol="XAGUSD")

    assert {"gold": expected_gold, "xag": expected_xag} == METAL_INSTRUMENTS
    # 直接调用构造器：导入期执行过，但**必须由测试再调一次**（否则 mutmut 记为 no tests）
    assert _metal_params("gold", "XAUUSD") == expected_gold
    assert _metal_params("xag", "XAGUSD") == expected_xag


def test_commodity_param_templates_are_exact() -> None:
    """商品参数模板：ATR 止损、10 天时间止损、更低的仓位上限。"""
    expected_rebar = InstrumentParams(
        instrument="rebar",
        asset_class="COMMODITY",
        symbol="RB",
        exchange="SHFE",
        timeframe="SWING",
        max_leverage=2.0,
        max_risk_per_trade_pct=0.02,
        max_position_pct=0.08,
        stop_distance_pct=0.02,
        time_stop_days=10,
        anchor_symbols=("DXY",),
        blackout_events=("USDA", "OPEC"),
        stop_method="ATR",
        atr_multiplier=2.5,
        fuel_min_strength=5000.0,
        blackout_minutes_before=30,
        blackout_minutes_after=30,
    )
    expected_meal = replace(expected_rebar, instrument="soybean_meal", symbol="M")

    assert {
        "rebar": expected_rebar,
        "soybean_meal": expected_meal,
        **{
            name: replace(
                expected_rebar, instrument=name, symbol=symbol, exchange=exchange
            )
            for name, symbol, exchange in COMMODITY_LISTED
        },
    } == COMMODITY_INSTRUMENTS
    # 直接调用构造器：导入期执行过，但**必须由测试再调一次**（否则 mutmut 记为 no tests）
    assert _commodity_params("rebar", "RB") == expected_rebar
    assert _commodity_params("soybean_meal", "M") == expected_meal
    for name, symbol, exchange in COMMODITY_LISTED:
        assert (
            _commodity_params(name, symbol, exchange=exchange)
            == (COMMODITY_INSTRUMENTS[name])
        )


def test_multiplier_and_flag_are_exact() -> None:
    """合约乘数与布尔标记必须精确（错一位就是名义额量级错误）。"""
    assert _multiplier("rebar") == pytest.approx(10.0)
    assert _multiplier("soybean_meal") == pytest.approx(10.0)
    assert _flag({"is_holiday_eve": True}, "is_holiday_eve") is True
    assert _flag({"is_holiday_eve": False}, "is_holiday_eve") is False


# 卡 9-36 阶段 C：18 个商品的乘数逐条钉住（来源见 commodity.CONTRACT_MULTIPLIERS 的注释）
TWO_EXISTING = 2
MULTIPLIER_CASES: tuple[tuple[str, float], ...] = (
    ("hot_rolled_coil", 10.0),
    ("silver", 15.0),
    ("aluminum", 5.0),
    ("copper", 5.0),
    ("methanol", 10.0),
    ("pta", 5.0),
    ("soda_ash", 20.0),
    ("glass", 20.0),
    ("cotton", 5.0),
    ("sugar", 10.0),
    ("rapeseed_oil", 10.0),
    ("urea", 20.0),
    ("pvc", 5.0),
    ("polypropylene", 5.0),
    ("ethylene_glycol", 10.0),
    ("iron_ore", 100.0),
    ("coking_coal", 60.0),
    ("hog", 16.0),
)


@pytest.mark.parametrize(("instrument", "expected"), MULTIPLIER_CASES)
def test_commodity_multipliers_are_exact(instrument: str, expected: float) -> None:
    """每个新商品的合约乘数都必须与交易所合约表一致（错一位 → 名义额量级错）。"""
    assert _multiplier(instrument) == pytest.approx(expected)
    assert len(CONTRACT_MULTIPLIERS) == len(MULTIPLIER_CASES) + TWO_EXISTING


@pytest.mark.parametrize("value", ["yes", 1, None])
def test_flag_rejects_non_boolean(value: Any) -> None:
    with pytest.raises(Exception) as error:
        _flag({"is_holiday_eve": value}, "is_holiday_eve")

    assert "is_holiday_eve" in str(error.value)
    assert str(error.value) == f"commodity.is_holiday_eve: 必须是布尔值：{value!r}"


class _FlakyTransport:
    """永远失败的传输：用来数「到底重试了几次」。"""

    def __init__(self) -> None:
        self.calls = 0

    def get_json(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Mapping[str, Any]:
        self.calls += 1
        raise DataSourceError("boom")


DEFAULT_RETRIES = 3
REPEAT_CALLS = 2
# 卡 9-43：主源（kline）失败 1 次 + 降级源（push2 快照）1 次
KLINE_PLUS_SNAPSHOT_CALLS = 2


@pytest.mark.parametrize("factory", [CftcClient])
def test_client_forwards_attempts_to_base(factory: Callable[..., Any]) -> None:
    """``attempts`` 必须转发给基类：不转发就退化成基类默认的 3 次重试。"""
    transport = _FlakyTransport()

    with pytest.raises(DataSourceError):
        factory(transport, attempts=1).fetch("X")

    assert transport.calls == 1


def test_exchange_client_forwards_attempts_to_base() -> None:
    """卡 9-43：`attempts=1` 时主源只试 1 次；失败后**降级**到快照再试 1 次（合计 2 次往返）。"""
    transport = _FlakyTransport()

    with pytest.raises(DataSourceError):
        ExchangeClient(transport, attempts=1).fetch("RB")

    assert transport.calls == KLINE_PLUS_SNAPSHOT_CALLS


@pytest.mark.parametrize("factory", [CftcClient])
def test_client_forwards_cache_ttl_to_base(factory: Callable[..., Any]) -> None:
    """``cache_ttl_s`` 必须转发给基类：不转发就没有缓存（同参请求打两次网络）。"""
    transport = _Recorder()
    client = factory(transport, cache_ttl_s=10.0)

    client.fetch("X")
    client.fetch("X")

    assert len(transport.requests) == 1


def test_exchange_client_forwards_cache_ttl_to_base() -> None:
    """卡 9-43：`ExchangeClient` 同样把 ``cache_ttl_s`` 转发给基类（同参第二次命中缓存）。"""
    transport = _Recorder(KLINE_PAYLOAD)
    client = ExchangeClient(transport, cache_ttl_s=10.0)

    client.fetch("RB")
    client.fetch("RB")

    assert len(transport.requests) == 1


def test_client_default_attempts_and_cache_ttl_are_declared() -> None:
    """默认值本身也是契约：3 次重试、0 秒缓存（默认不缓存，避免脏数据）。"""
    transport = _FlakyTransport()

    with pytest.raises(DataSourceError):
        CftcClient(transport).fetch("X")

    assert transport.calls == DEFAULT_RETRIES
    recorder = _Recorder()
    client = CftcClient(recorder)
    client.fetch("X")
    client.fetch("X")
    assert len(recorder.requests) == REPEAT_CALLS
