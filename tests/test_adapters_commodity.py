"""商品期货适配器：席位 → 燃料方向、展期/一致度、日盘夜盘、涨跌停/保证金/合规闸门。"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import datetime, timezone
from typing import Any

import pytest

from structure_sentinel.execution.risk_gate import evaluate_gate
from structure_sentinel.models.contracts import (
    GateContext,
    OrderInstruction,
    SessionState,
    TradingConstraints,
)
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.adapters import adapter_for
from structure_sentinel.services.adapters.commodity import (
    COMMODITY_INSTRUMENTS,
    CommodityAdapter,
    _consensus,
    _term_type,
)
from structure_sentinel.services.sources import DataSourceError

FIXED_NOW = datetime(2026, 1, 6, 2, 0, tzinfo=timezone.utc)
QUOTE_FRAGMENT = "/futures/quote"
SEATS_FRAGMENT = "/futures/seats"
CONTRACT_MULTIPLIER = 10.0
PRICE = 3450.0
NET_LONG = 16000.0
NET_SHORT = 8000.0


class _Transport:
    """按 URL 片段返回 fixture 的传输替身。"""

    def __init__(self, payloads: Mapping[str, Mapping[str, Any]]) -> None:
        self._payloads = payloads

    def get_json(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Mapping[str, Any]:
        for fragment, payload in self._payloads.items():
            if fragment in url:
                return payload
        raise DataSourceError(f"未预期的地址：{url}")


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
    """资金面：展期收益为正（BACK）、席位净多差、一致度 BULLISH。"""
    adapter = _adapter(_Transport(_payloads(coinglass_payloads)))

    capital = adapter.fetch_engine_input().capital

    assert capital is not None
    assert capital.roll_yield == pytest.approx(0.118)
    assert capital.term_structure == "BACKWARDATION"
    assert capital.seat_net_long_change == pytest.approx(NET_LONG - NET_SHORT)
    assert capital.seat_consensus == "BULLISH"
    assert capital.net_buy_ratio == pytest.approx(0.57)
    assert capital.volume_change_pct == pytest.approx(-12.5)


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


def test_missing_seats_are_rejected(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """席位为空必须报错（不填 0 假装"没有持仓变化"）。"""
    transport = _Transport(
        {**_payloads(coinglass_payloads), SEATS_FRAGMENT: {"data": {"seats": []}}}
    )

    with pytest.raises(SnapshotValidationError) as error:
        _adapter(transport).fetch_engine_input()

    assert error.value.field == "commodity.seats"


def test_unknown_instrument_has_no_multiplier(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """没有配置合约乘数的品种要报错。"""
    adapter = CommodityAdapter(
        replace(COMMODITY_INSTRUMENTS["rebar"], instrument="iron_ore"),
        transport=_Transport(_payloads(coinglass_payloads)),
        clock=lambda: FIXED_NOW,
    )

    with pytest.raises(SnapshotValidationError) as error:
        adapter.fetch_engine_input()

    assert error.value.field == "commodity.contract_multiplier"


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
