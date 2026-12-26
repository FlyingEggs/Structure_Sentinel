"""商品期货适配器：席位 → 燃料方向、展期/一致度、日盘夜盘、涨跌停/保证金/合规闸门。"""

from __future__ import annotations

import json
import logging
import math
from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from typing import Any

import pytest

from structure_sentinel.execution.risk_gate import evaluate_gate
from structure_sentinel.models.contracts import (
    EventWindow,
    GateContext,
    OrderInstruction,
    SessionState,
    TradingConstraints,
)
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.adapters import adapter_for
from structure_sentinel.services.adapters import commodity as commodity_module
from structure_sentinel.services.adapters.commodity import (
    COMMODITY_INSTRUMENTS,
    COMMODITY_LISTED,
    CommodityAdapter,
    _consensus,
    _term_type,
)
from structure_sentinel.services.adapters.commodity import (
    _text_or_none as commodity_text_or_none,
)
from structure_sentinel.services.sources import DataSourceError

FIXED_NOW = datetime(2026, 1, 6, 2, 0, tzinfo=timezone.utc)
QUOTE_FRAGMENT = "/api/qt/stock/kline/get"
SEATS_FRAGMENT = "/futures/seats"
CONTRACT_MULTIPLIER = 10.0
COMMODITY_LISTED_COUNT = 18
PRICE = 3450.0
NET_LONG = 16000.0
NET_SHORT = 8000.0
KLINE_COUNT = 100
KLINE_START = date(2025, 1, 2)
KLINE_BASE = 3400.0
KLINE_WAVE = 20.0
KLINE_SLOPE = 0.5
KLINE_WAVE_PERIOD = 3.0
KLINE_BAND = 10.0
KLINE_JSONP_PREFIX = "/*<script>location.href='//sina.com';</script>*/\nvar _RB0=("
FRAGILITY_MAX = 100.0
SHORT_BARS = 28
# 卡 9-43：席位走「新浪全合约 → 主力合约 → 持仓页」；这两份替身数据替代旧的 `eastmoney_seats_rb.json`
POSITIONS_FRAGMENT = "vFutures_Positions_cjcc.php"
SINA_CONTRACTS: list[dict[str, str]] = [
    {
        "symbol": "RB0",
        "name": "螺纹钢连续",
        "exchange": "shfe",
        "trade": "3450.000",
        "high": "3520.000",
        "low": "3380.000",
        "position": "9999999",
        "volume": "1000000",
        "tradedate": "2026-01-05",
    },
    {
        "symbol": "RB2610",
        "name": "螺纹钢2610",
        "exchange": "shfe",
        "trade": "3400.000",
        "high": "3470.000",
        "low": "3330.000",
        "position": "500000",
        "volume": "100000",
        "tradedate": "2026-01-05",
    },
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


def _seat_table(side: str, member: str, change: int) -> str:
    """拼一张持仓排名表（表头必须含 `名次 / 会员简称 / 侧名 / 比上交易增减`）。"""
    return (
        "<table class='listT'><tr>"
        f"<th>名次</th><th>会员简称</th><th class='number'>{side}</th>"
        "<th class='number'>比上交易增减</th></tr>"
        f"<tr><td>1</td><td> {member} </td><td>10000</td><td>{change}</td></tr>"
        f"<tr><td>合计</td><td>10000</td></tr></table>"
    )


SEATS_HTML = "".join(
    [
        "<html><body>",
        _seat_table("成交量", "东证期货", -8118),
        _seat_table("多单持仓", "华泰期货", 16000),
        _seat_table("空单持仓", "东证期货", 8000),
        "</body></html>",
    ]
)


def _rows_table(side: str, rows: list[tuple[str, object]]) -> str:
    """把（会员, 变化量）列表拼成一张表；非数值渲染成 `x` 让解析层报错（用于注入坏数据）。"""
    body = "".join(
        f"<tr><td>{index}</td><td> {name} </td><td>10000</td><td>{_cell(change)}</td></tr>"
        for index, (name, change) in enumerate(rows, start=1)
    )
    return (
        "<table class='listT'><tr>"
        f"<th>名次</th><th>会员简称</th><th class='number'>{side}</th>"
        "<th class='number'>比上交易增减</th></tr>"
        f"{body}<tr><td>合计</td><td>10000</td></tr></table>"
    )


def _cell(change: object) -> str:
    if isinstance(change, bool) or not isinstance(change, (int, float)):
        return "x"
    return str(int(change))


def _seats_html_from(payload: Mapping[str, Any]) -> str:
    """把旧「占位席位载荷」翻译成新浪持仓页 HTML（`_mutated(seats=…)` 的注入继续有效）。"""
    data = payload.get("data")
    rows = data.get("seats") if isinstance(data, Mapping) else None
    items = (
        [row for row in rows if isinstance(row, Mapping)]
        if isinstance(rows, list)
        else []
    )
    longs = [
        (str(row.get("name", f"会员{index}")), row.get("net_long_change"))
        for index, row in enumerate(items)
    ]
    shorts = [
        (str(row.get("name", f"会员{index}")), row.get("net_short_change"))
        for index, row in enumerate(items)
    ]
    return "".join(
        [
            "<html><body>",
            _seat_table("成交量", "东证期货", -8118),
            _rows_table("多单持仓", longs),
            _rows_table("空单持仓", shorts),
            "</body></html>",
        ]
    )


def _kline(count: int = KLINE_COUNT, *, symbol: str = "RB0") -> str:
    """生成 ``count`` 根新浪期货日线 JSONP（升序；收盘正弦 + 缓升，分位才有区分度）。"""
    rows: list[dict[str, str]] = []
    for index in range(count):
        day = KLINE_START + timedelta(days=index)
        close = round(
            KLINE_BASE
            + KLINE_WAVE * math.sin(index / KLINE_WAVE_PERIOD)
            + index * KLINE_SLOPE,
            3,
        )
        rows.append(
            {
                "d": day.isoformat(),
                "o": f"{close:.3f}",
                "h": f"{close + KLINE_BAND:.3f}",
                "l": f"{close - KLINE_BAND:.3f}",
                "c": f"{close:.3f}",
                "v": str(1000 + index),
                "p": str(200_000 + index),
            }
        )
    prefix = KLINE_JSONP_PREFIX.replace("_RB0", f"_{symbol}")
    return f"{prefix}{json.dumps(rows)});"


class _Transport:
    """按 URL 片段返回 fixture 的传输替身。

    卡 9-43：`get_text` **按 URL 分派** —— 持仓页（`vFutures_Positions_cjcc.php`）返回席位 HTML，
    其余（新浪期货日线 JSONP）返回 bars；新增 `get_json_value` 供新浪「全合约」数组端口使用。
    """

    def __init__(
        self,
        payloads: Mapping[str, Mapping[str, Any]],
        *,
        text: str = "",
        text_error: DataSourceError | None = None,
        contracts: object = None,
        seats_html: str | None = None,
    ) -> None:
        self._payloads = payloads
        self._text = text or _kline()
        self._text_error = text_error
        self._contracts = contracts if contracts is not None else SINA_CONTRACTS
        if seats_html is not None:
            self._seats_html = seats_html
        elif SEATS_FRAGMENT in payloads:
            self._seats_html = _seats_html_from(payloads[SEATS_FRAGMENT])
        else:
            self._seats_html = SEATS_HTML
        self.text_calls: list[tuple[str, dict[str, str]]] = []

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
        return self._contracts

    def get_text(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> str:
        self.text_calls.append((url, dict(params)))
        if self._text_error is not None:
            raise self._text_error
        if POSITIONS_FRAGMENT in url:
            return self._seats_html
        return self._text


def _payloads(
    load: Callable[[str], Mapping[str, Any]], *, holiday_eve: bool = False
) -> dict[str, Mapping[str, Any]]:
    quote = load("exchange_quote_rb.json")
    rules = {**quote["data"]["rules"], "is_holiday_eve": holiday_eve}
    return {
        QUOTE_FRAGMENT: {"data": {**quote["data"], "rules": rules}},
        SEATS_FRAGMENT: load("eastmoney_seats_rb.json"),
    }


def _adapter(transport: _Transport, instrument: str = "rebar") -> CommodityAdapter:
    return CommodityAdapter(
        COMMODITY_INSTRUMENTS[instrument],
        transport=transport,
        clock=lambda: FIXED_NOW,
    )


def test_registry_builds_commodity_adapter() -> None:
    """注册表必须能装配出商品适配器（加品种只加注册行）。"""
    assert isinstance(adapter_for("rebar"), CommodityAdapter)
    assert isinstance(adapter_for("soybean_meal"), CommodityAdapter)


def test_zone_uses_seat_net_long(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """席位净多 → 上方抛压；名义额按合约乘数换算。"""
    engine_input = _adapter(
        _Transport(_payloads(coinglass_payloads))
    ).fetch_engine_input()

    zone = engine_input.market.zones[0]
    assert engine_input.market.price == pytest.approx(PRICE)
    assert zone.price == pytest.approx(3520.0)
    assert zone.side == "long"
    assert zone.source == "eastmoney_seat"
    assert zone.quality == "MEDIUM"
    assert zone.notional_usd == pytest.approx(
        (NET_LONG - NET_SHORT) * CONTRACT_MULTIPLIER * PRICE
    )


def test_zone_flips_when_seats_net_short(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """净空占优 → 下方回补推力（side=short）。"""
    bearish = {
        "data": {
            "symbol": "RB",
            "seats": [{"net_long_change": 1000, "net_short_change": 9000}],
        }
    }
    transport = _Transport({**_payloads(coinglass_payloads), SEATS_FRAGMENT: bearish})

    zone = _adapter(transport).fetch_engine_input().market.zones[0]

    assert zone.side == "short"
    assert zone.price == pytest.approx(3380.0)


def test_capital_carries_roll_yield_and_consensus(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """资金面：quote 已带期限段时用它（旧契约不变）；席位净多差、一致度 BULLISH。"""
    adapter = _adapter(_Transport(_payloads(coinglass_payloads)))

    capital = adapter.fetch_engine_input().capital

    assert capital is not None
    assert capital.roll_yield == pytest.approx(0.118)
    assert capital.term_structure == "BACKWARDATION"
    assert capital.seat_net_long_change == pytest.approx(NET_LONG - NET_SHORT)
    assert capital.seat_consensus == "BULLISH"
    assert capital.net_buy_ratio == pytest.approx(0.57)
    assert capital.volume_change_pct == pytest.approx(-12.5)


def _payloads_without_term(
    load: Callable[[str], Mapping[str, Any]],
) -> dict[str, Mapping[str, Any]]:
    """把 quote 里的 `term_structure` 段去掉（模拟 9-43 真实源：不给期限结构）。"""
    payloads = _payloads(load)
    data = payloads[QUOTE_FRAGMENT]["data"]
    trimmed = {key: value for key, value in data.items() if key != "term_structure"}
    return {**payloads, QUOTE_FRAGMENT: {"data": trimmed}}


def test_term_signal_fills_when_quote_has_no_term_segment(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """卡 9-65：quote 没给期限段时，用新浪全合约算出的 `roll_yield` / `term_structure`。"""
    adapter = _adapter(_Transport(_payloads_without_term(coinglass_payloads)))

    capital = adapter.fetch_engine_input().capital

    assert capital is not None
    assert capital.roll_yield == pytest.approx(math.log(3450.0 / 3400.0) / 5 * 12)
    assert capital.term_structure == "BACKWARDATION"


def test_term_signal_failure_warns_and_leaves_term_none(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """全合约坏数据 → warning + 两个期限字段仍 None（不阻断整行）。"""
    caplog.set_level(
        logging.WARNING, logger="structure_sentinel.services.adapters.commodity"
    )
    adapter = _adapter(
        _Transport(_payloads_without_term(coinglass_payloads), contracts="bad")
    )

    capital = adapter.fetch_engine_input().capital

    assert capital is not None
    assert capital.roll_yield is None
    assert capital.term_structure is None
    assert "全合约不可用" in caplog.text


def test_term_signal_skips_unmapped_symbol(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """品种不在 `COMMODITY_TERM_MARKS` → 不发请求，路径 = 无期限结构。"""
    params = replace(COMMODITY_INSTRUMENTS["rebar"], symbol="ZZ")
    adapter = CommodityAdapter(
        params,
        transport=_Transport(_payloads_without_term(coinglass_payloads)),
        clock=lambda: FIXED_NOW,
    )

    capital = adapter.fetch_engine_input().capital

    assert capital is not None
    assert capital.roll_yield is None
    assert capital.term_structure is None


def test_constraints_carry_exchange_rules(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """涨跌停/保证金/换月日/合规状态必须整对象相等（拦截仍留给 RiskGate）。"""
    adapter = _adapter(_Transport(_payloads(coinglass_payloads)))

    constraints = adapter.fetch_engine_input().constraints

    assert constraints == TradingConstraints(
        trading_hours=(("01:00", "07:00"), ("13:00", "15:00")),
        is_holiday_eve=False,
        t_plus=0,
        price_limit_pct=7.0,
        margin_ratio=0.12,
        leverage_cap=2.0,
        min_order_size=1.0,
        tick_size=1.0,
        compliance_status="REPORT_REQUIRED",
        next_rollover_date="2026-01-15",
    )


@pytest.mark.parametrize(
    ("moment", "expected"),
    [
        (FIXED_NOW, True),  # 10:00 CST 日盘
        (FIXED_NOW.replace(hour=13, minute=30), True),  # 21:30 CST 夜盘
        (FIXED_NOW.replace(hour=8), False),  # 16:00 CST 收盘后
        (FIXED_NOW.replace(hour=16), False),  # 次日 00:00 CST
    ],
)
def test_session_covers_day_and_night(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
    moment: datetime,
    expected: bool,
) -> None:
    """日盘 01:00–07:00 UTC 与夜盘 13:00–15:00 UTC 都可交易。"""
    state = _adapter(_Transport(_payloads(coinglass_payloads))).session_state(moment)

    assert state.is_open is expected
    assert state.label == "CN_DAY_NIGHT"


def test_holiday_eve_closes_night_session(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """节前夜盘关闭，但日盘照常。"""
    adapter = _adapter(_Transport(_payloads(coinglass_payloads, holiday_eve=True)))

    assert adapter.session_state(FIXED_NOW.replace(hour=14)).is_open is False
    assert adapter.session_state(FIXED_NOW).is_open is True
    assert adapter.fetch_engine_input().constraints.is_holiday_eve is True


def test_translate_order_carries_contract_month(
    coinglass_payloads: Callable[[str], Mapping[str, Any]], make_trade_plan: Any
) -> None:
    """商品指令必须整对象相等，且默认取主力合约。"""
    adapter = _adapter(_Transport(_payloads(coinglass_payloads)))
    plan = make_trade_plan()

    default_instruction = adapter.translate_order(plan)
    explicit_instruction = adapter.translate_order(plan, main_contract="RB2610")

    assert default_instruction == OrderInstruction(
        symbol="RB",
        side=plan.direction,
        quantity=plan.position_size_pct,
        price=plan.entry_price,
        order_type=plan.order_type,
        contract_month="RB2605",
    )
    assert explicit_instruction.contract_month == "RB2610"


def test_consensus_and_term_helpers_are_total() -> None:
    """一致度与期限结构：合法值透传，非法值给 None（不猜）。"""
    assert _consensus(0.0, 0.0) is None
    assert _consensus(100.0, 95.0) == "SPLIT"
    assert _consensus(100.0, 10.0) == "BULLISH"
    assert _consensus(10.0, 100.0) == "BEARISH"
    assert _term_type({"type": "CONTANGO"}) == "CONTANGO"
    assert _term_type({"type": "weird"}) is None
    assert _term_type({"type": 1}) is None


def test_consensus_boundaries_are_exact() -> None:
    """一致度的三个边界：单边为 0、刚好 10% 内、负值两侧相等。"""
    # net_long 为 0 但 net_short 非 0 → 不是「两边都没数据」
    assert _consensus(0.0, 5.0) == "BEARISH"
    # |11-9| = 2 == (11+9)*0.1 → 恰好落在 SPLIT 边界（`<=` 写成 `<` 会判成 BULLISH）
    assert _consensus(11.0, 9.0) == "SPLIT"
    # 两侧等额（负数）：差为 0 但和也为负 → 不算 SPLIT，按方向比较判 BEARISH
    assert _consensus(-5.0, -5.0) == "BEARISH"


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        ({"next_rollover_date": "2026-01-15"}, "2026-01-15"),
        ({"next_rollover_date": 123}, None),
        ({"next_rollover_date": ""}, None),
        ({"x": 1}, None),
    ],
)
def test_commodity_text_or_none(
    payload: Mapping[str, Any], expected: str | None
) -> None:
    """换月日只接受非空字符串；其它一律 None（不能把 123 之类原样带出去）。"""
    assert commodity_text_or_none(payload, "next_rollover_date") == expected


def test_holiday_flag_must_be_boolean(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """``is_holiday_eve`` 不是布尔值时不许猜（真值/假值都可能掩盖风险）。"""
    quote = coinglass_payloads("exchange_quote_rb.json")
    rules = {**quote["data"]["rules"], "is_holiday_eve": "yes"}
    transport = _Transport(
        {
            QUOTE_FRAGMENT: {"data": {**quote["data"], "rules": rules}},
            SEATS_FRAGMENT: coinglass_payloads("eastmoney_seats_rb.json"),
        }
    )

    with pytest.raises(SnapshotValidationError) as error:
        _adapter(transport).constraints()

    assert error.value.field == "commodity.is_holiday_eve"


def test_translate_order_rejects_incomplete_plan(
    coinglass_payloads: Callable[[str], Mapping[str, Any]], make_trade_plan: Any
) -> None:
    """缺入场价/仓位时不翻译（宁可报错，不许猜数量）。"""
    adapter = _adapter(_Transport(_payloads(coinglass_payloads)))

    with pytest.raises(SnapshotValidationError) as error:
        adapter.translate_order(make_trade_plan(entry_price=None))

    assert error.value.field == "trade_plan"
    assert error.value.detail == "适配器收到不完整计划：缺少入场价或仓位"


def test_missing_seats_are_rejected(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """卡 9-43 D5：席位解析失败/为空 → **降级「无席位」**（不填 0、不阻断），席位项为 None。"""
    bad_payloads: tuple[Mapping[str, Any], ...] = (
        {"data": {"seats": []}},
        {"data": {"seats": [{"net_long_change": 1.0}]}},
    )
    for bad in bad_payloads:
        transport = _Transport({**_payloads(coinglass_payloads), SEATS_FRAGMENT: bad})

        engine_input = _adapter(transport).fetch_engine_input()
        capital = engine_input.capital

        assert engine_input.market.zones == ()
        assert capital is not None
        assert capital.seat_net_long_change is None
        assert capital.seat_consensus is None


def test_seat_errors_are_exact(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """（卡 9-43）席位坏数据不再冒泡到适配器：`sina_positions` 解析失败 → 降级「无席位」。"""
    bad_seats: tuple[list[Mapping[str, Any]], ...] = (
        [{"net_long_change": 1.0}],
        [{"net_short_change": 1.0}],
        [{"net_long_change": "x", "net_short_change": "x"}],
    )
    for seats in bad_seats:
        transport = _mutated(coinglass_payloads, seats={"seats": seats})

        engine_input = _adapter(transport).fetch_engine_input()
        capital = engine_input.capital

        assert engine_input.market.zones == ()
        assert capital is not None
        assert capital.seat_net_long_change is None


def test_unknown_instrument_has_no_multiplier(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """没有配置合约乘数的品种要报错。"""
    adapter = CommodityAdapter(
        replace(COMMODITY_INSTRUMENTS["rebar"], instrument="nickel"),
        transport=_Transport(_payloads(coinglass_payloads)),
        clock=lambda: FIXED_NOW,
    )

    with pytest.raises(SnapshotValidationError) as error:
        adapter.fetch_engine_input()

    assert error.value.field == "commodity.contract_multiplier"
    assert error.value.detail == "品种 nickel 没有配置合约乘数"


def _gate_context(
    constraints: TradingConstraints, *, live: bool, is_open: bool
) -> GateContext:
    params = COMMODITY_INSTRUMENTS["rebar"]
    return GateContext(
        params=params,
        constraints=constraints,
        session=SessionState(is_open=is_open, label="CN_DAY_NIGHT"),
        live=live,
    )


def test_risk_gate_blocks_live_until_compliance_filed(
    coinglass_payloads: Callable[[str], Mapping[str, Any]], make_trade_plan: Any
) -> None:
    """未报备的商品期货：实盘一律拒绝，纸交易放行但写明绕过原因。"""
    constraints = _adapter(_Transport(_payloads(coinglass_payloads))).constraints()
    plan = make_trade_plan()

    live = evaluate_gate(plan, _gate_context(constraints, live=True, is_open=True))
    paper = evaluate_gate(plan, _gate_context(constraints, live=False, is_open=True))

    assert live.status == "REJECT"
    assert live.reason == "COMPLIANCE_NOT_FILED"
    assert paper.status in {"APPROVE", "NEED_CONFIRM"}
    assert paper.reason == "PAPER_BYPASS_COMPLIANCE"


def test_risk_gate_blocks_holiday_eve_and_closed_session(
    coinglass_payloads: Callable[[str], Mapping[str, Any]], make_trade_plan: Any
) -> None:
    """节前与闭市两条硬约束也要在闸门处生效。"""
    constraints = _adapter(
        _Transport(_payloads(coinglass_payloads, holiday_eve=True))
    ).constraints()
    plan = make_trade_plan()

    holiday = evaluate_gate(plan, _gate_context(constraints, live=False, is_open=True))
    closed = evaluate_gate(
        plan,
        _gate_context(
            _adapter(_Transport(_payloads(coinglass_payloads))).constraints(),
            live=False,
            is_open=False,
        ),
    )

    assert holiday.reason == "HOLIDAY_EVE"
    assert closed.reason == "OUTSIDE_TRADING_HOURS"


# —— 错误路径 / 接线 / 边界（字段路径与文案逐字） ——

_MISSING = object()


def _mutated(  # noqa: PLR0913  # reason: 测试辅助逐维列出「可改哪些字段」，便于参数化复用
    load: Callable[[str], Mapping[str, Any]],
    *,
    quote: Mapping[str, Any] | None = None,
    quote_drop: tuple[str, ...] = (),
    term: Any = _MISSING,
    rules: Any = _MISSING,
    rules_drop: tuple[str, ...] = (),
    seats: Mapping[str, Any] | None = None,
    seats_drop: tuple[str, ...] = (),
) -> _Transport:
    """只改动指定字段的传输（其余取 rb fixture），并把 is_holiday_eve 补成 False。"""
    quote_data: dict[str, Any] = dict(load("exchange_quote_rb.json")["data"])
    rule_data: dict[str, Any] = dict(quote_data["rules"])
    rule_data.setdefault("is_holiday_eve", False)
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
    if term is not _MISSING:
        quote_data["term_structure"] = term
    quote_data.update(quote or {})
    for name in quote_drop:
        quote_data.pop(name)
    seats_data: dict[str, Any] = dict(load("eastmoney_seats_rb.json")["data"])
    seats_data.update(seats or {})
    for name in seats_drop:
        seats_data.pop(name)
    return _Transport(
        {
            QUOTE_FRAGMENT: {"data": quote_data},
            SEATS_FRAGMENT: {"data": seats_data},
        }
    )


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        ({"term": None}, "exchange.term_structure 必须是 JSON 对象"),
        (
            {"term": {"annualized_roll_yield": "x"}},
            "exchange.annualized_roll_yield 缺失或非数值：'x'",
        ),
        (
            {"quote": {"taker_buy_ratio": "x"}},
            "exchange.taker_buy_ratio 缺失或非数值：'x'",
        ),
        (
            {"quote": {"volume_change_pct": "x"}},
            "exchange.volume_change_pct 缺失或非数值：'x'",
        ),
    ],
    ids=["term-missing", "roll-yield", "taker-buy", "volume-change"],
)
def test_capital_errors_are_exact(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
    kwargs: Mapping[str, Any],
    expected: str,
) -> None:
    """资金面字段出错时的路径必须是 `exchange.*`（不能丢前缀）。"""
    transport = _mutated(coinglass_payloads, **kwargs)

    with pytest.raises(DataSourceError) as error:
        _adapter(transport).fetch_engine_input()

    assert str(error.value) == expected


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
        ({"quote": {"high": None}}, "exchange.high 缺失或非数值：None"),
        (
            {
                "seats": {
                    "seats": [{"net_long_change": 0.0, "net_short_change": 9000.0}]
                },
                "quote": {"low": None},
            },
            "exchange.low 缺失或非数值：None",
        ),
    ],
    ids=["high-missing", "low-missing"],
)
def test_zone_level_errors_are_exact(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
    kwargs: Mapping[str, Any],
    expected: str,
) -> None:
    """清算区取 high/low 失败时要报出 `exchange.high` / `exchange.low`。"""
    transport = _mutated(coinglass_payloads, **kwargs)

    with pytest.raises(DataSourceError) as error:
        _adapter(transport).fetch_engine_input()

    assert str(error.value) == expected


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        (
            {"rules": {"price_limit_pct": "x"}},
            "exchange.rules.price_limit_pct 缺失或非数值：'x'",
        ),
        (
            {"rules": {"margin_ratio": "x"}},
            "exchange.rules.margin_ratio 缺失或非数值：'x'",
        ),
    ],
    ids=["limit", "margin"],
)
def test_constraint_errors_are_exact(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
    kwargs: Mapping[str, Any],
    expected: str,
) -> None:
    """规则段的错误必须报出 `exchange.rules.*`（不能丢前缀）。"""
    transport = _mutated(coinglass_payloads, **kwargs)

    with pytest.raises(DataSourceError) as error:
        _adapter(transport).constraints()

    assert str(error.value) == expected


def test_rules_fall_back_to_contract_specs(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """卡 9-43：行情源不给 `rules` 时用 `CONTRACT_SPECS` 兜底（tick/min 来自规格表，其余为 None）。"""
    transport = _mutated(coinglass_payloads, rules=None)

    constraints = _adapter(transport).constraints()

    assert constraints.min_order_size == pytest.approx(1.0)
    assert constraints.tick_size == pytest.approx(1.0)
    assert constraints.price_limit_pct is None
    assert constraints.margin_ratio is None
    assert constraints.is_holiday_eve is False


def test_main_contract_comes_from_sina_contracts(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """卡 9-43：`main_contract` = 新浪全合约里**持仓量最大的月份合约**（跳过 `RB0` 连续）。"""
    transport = _Transport(_payloads(coinglass_payloads))

    assert _adapter(transport).main_contract() == "RB2605"


def test_main_contract_must_be_non_empty_string(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """合约链拿不到月份合约 → `main_contract()` 仍逐字报错（不猜月份）。"""
    payloads = _payloads(coinglass_payloads)
    payloads[QUOTE_FRAGMENT]["data"]["rules"].pop("main_contract")
    transport = _Transport(payloads, contracts=[SINA_CONTRACTS[0]])

    with pytest.raises(DataSourceError) as error:
        _adapter(transport).main_contract()

    assert str(error.value) == "exchange.rules.main_contract 必须是非空字符串"


def test_zero_change_produces_no_zone(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """净多 = 净空 → 名义额 0 → 不给 zone（`<=` 写成 `<` 会多出一个 0 名义额 zone）。"""
    seats = {"seats": [{"net_long_change": 5000.0, "net_short_change": 5000.0}]}

    zones = (
        _adapter(_mutated(coinglass_payloads, seats=seats))
        .fetch_engine_input()
        .market.zones
    )

    assert zones == ()


def test_tiny_notional_still_produces_zone(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """名义额再小也是有效 zone；单位变化（1 手）也按多头处理。"""
    seats = {"seats": [{"net_long_change": 1.0, "net_short_change": 0.0}]}

    zones = (
        _adapter(_mutated(coinglass_payloads, quote={"last": 0.001}, seats=seats))
        .fetch_engine_input()
        .market.zones
    )

    assert len(zones) == 1
    assert zones[0].side == "long"
    assert zones[0].price == pytest.approx(3520.0)


def test_zone_quality_uses_max_top_share(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """卡 9-43：新浪持仓页**不公布份额** ⇒ `concentration` 恒 None（旧占位源的 `top_share` 已无来源）。"""
    zone = (
        _adapter(_Transport(_payloads(coinglass_payloads)))
        .fetch_engine_input()
        .market.zones[0]
    )

    assert zone.quality == "MEDIUM"


def test_engine_input_as_of_comes_from_clock(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """as_of 必须等于注入时钟的 ISO 时间（写成 None 会让回放对不上时间）。"""
    engine_input = _adapter(
        _Transport(_payloads(coinglass_payloads))
    ).fetch_engine_input()

    assert engine_input.market.as_of == FIXED_NOW.isoformat()


def test_event_windows_returns_injected_events(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """事件窗口由调用方注入，必须原样返回（不能丢成 None）。"""
    events = (EventWindow("USDA", "2026-01-07T19:00:00Z", "2026-01-07T20:00:00Z"),)
    adapter = CommodityAdapter(
        COMMODITY_INSTRUMENTS["rebar"],
        transport=_Transport(_payloads(coinglass_payloads)),
        clock=lambda: FIXED_NOW,
        events=events,
    )

    assert adapter.event_windows() == events


def test_clients_are_wired_with_exact_symbols_and_options(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """交易所客户端与席位客户端都要拿到 `RB` 与 `attempts/cache_ttl_s`。"""
    calls: list[tuple[str, object]] = []
    quote = coinglass_payloads("exchange_quote_rb.json")["data"]
    seats = coinglass_payloads("eastmoney_seats_rb.json")["data"]

    def _factory(name: str, data: Mapping[str, Any]) -> Callable[..., Any]:
        def _make(transport: object, *, attempts: int, cache_ttl_s: float) -> Any:
            calls.append((f"{name}-options", (attempts, cache_ttl_s)))

            class _Client:
                def fetch(self, symbol: str, **kwargs: object) -> Mapping[str, Any]:
                    calls.append((f"{name}-symbol", symbol))
                    if kwargs:
                        calls.append((f"{name}-kwargs", kwargs))
                    return data

                def main_contract(self, symbol: str) -> str:
                    calls.append((f"{name}-main", symbol))
                    return "RB2605"

            return _Client()

        return _make

    monkeypatch.setattr(commodity_module, "ExchangeClient", _factory("exchange", quote))
    monkeypatch.setattr(
        commodity_module, "EastmoneyClient", _factory("eastmoney", seats)
    )

    _adapter(_Transport({})).fetch_engine_input()

    assert calls == [
        ("exchange-options", (3, 30.0)),
        ("exchange-symbol", "RB"),
        ("exchange-kwargs", {"exchange": "SHFE"}),
        ("eastmoney-options", (3, 30.0)),
        ("eastmoney-symbol", "RB"),
        ("eastmoney-kwargs", {"trade_date": "2026-01-06"}),
        ("exchange-options", (3, 30.0)),
        ("exchange-symbol", "RB"),
        ("exchange-kwargs", {"exchange": "SHFE"}),
        ("eastmoney-options", (3, 30.0)),
        ("eastmoney-main", "RB"),
    ]


# —— 卡 9-13：日线 bars（新浪期货）与 L3.6 fragility ——


def test_bars_come_from_sina_futures(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """日线走新浪期货（符号 `RB0`）：100 根，末根 close/high/low/volume 与生成器一致。"""
    transport = _Transport(_payloads(coinglass_payloads))

    bars = _adapter(transport).fetch_engine_input().bars

    assert len(bars) == KLINE_COUNT
    last_index = KLINE_COUNT - 1
    expected_close = round(
        KLINE_BASE
        + KLINE_WAVE * math.sin(last_index / KLINE_WAVE_PERIOD)
        + last_index * KLINE_SLOPE,
        3,
    )
    last = bars[-1]
    assert last.close == expected_close
    assert last.high == expected_close + KLINE_BAND
    assert last.low == expected_close - KLINE_BAND
    assert last.volume == 1000 + last_index
    assert {"symbol": "RB0"} in [call[1] for call in transport.text_calls]
    assert any(
        "var%20_RB0=/InnerFuturesNewService.getDailyKLine" in call[0]
        for call in transport.text_calls
    )


def test_fragility_uses_bars_percentiles(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """L3.6：100 根日线 → BBW 压缩 + 偏离度分位；来源标 ``bars:bbw+bars:deviation``。"""
    fragility = (
        _adapter(_Transport(_payloads(coinglass_payloads)))
        .fetch_engine_input()
        .fragility
    )

    assert fragility is not None
    assert fragility.data_source == "bars:bbw+bars:deviation"
    assert fragility.compression_percentile is not None
    assert fragility.deviation_percentile is not None
    assert 0.0 <= fragility.compression_percentile <= FRAGILITY_MAX
    assert 0.0 <= fragility.deviation_percentile <= FRAGILITY_MAX
    assert fragility.crowding_percentile is None
    assert fragility.decay == "NONE"


def test_short_bars_have_bars_but_no_fragility(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """28 根日线（分位样本 9 < 10）→ bars 保留、fragility 为 ``None``（不猜）。"""
    transport = _Transport(_payloads(coinglass_payloads), text=_kline(SHORT_BARS))

    engine_input = _adapter(transport).fetch_engine_input()

    assert len(engine_input.bars) == SHORT_BARS
    assert engine_input.fragility is None


def test_bars_failure_degrades_to_empty(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """新浪日线失败 → bars 退化为 ``()`` 且 fragility 为 ``None``（不阻断，warning 由适配器打）。"""
    transport = _Transport(
        _payloads(coinglass_payloads),
        text_error=DataSourceError("fake: 新浪断连"),
    )

    engine_input = _adapter(transport).fetch_engine_input()

    assert engine_input.bars == ()
    assert engine_input.fragility is None
    assert engine_input.market.price == pytest.approx(PRICE)


def test_source_is_declared_in_row_notes(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """卡 9-46 D4：行备注写清本轮行情真用了哪一级源（`bars_source=push2his`），没取到数就不写。"""
    adapter = _adapter(_Transport(_payloads(coinglass_payloads)))

    assert adapter.notes() == ()  # 还没取过报价：不假装有来源

    adapter.fetch_engine_input()

    assert adapter.notes() == ("bars_source=push2his",)


def test_commodity_listed_are_registered_with_exchange() -> None:
    """卡 9-36 阶段 C：18 个商品进注册表、交易所按品种填、走 CommodityAdapter。"""
    assert len(COMMODITY_LISTED) == COMMODITY_LISTED_COUNT
    for name, symbol, exchange in COMMODITY_LISTED:
        params = COMMODITY_INSTRUMENTS[name]
        assert (params.symbol, params.exchange) == (symbol, exchange)
        assert isinstance(adapter_for(name), CommodityAdapter)
