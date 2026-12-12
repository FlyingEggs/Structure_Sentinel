"""美股适配器：GEX/ETF 翻译、时段判定与参数。"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import datetime, timezone
from typing import Any

import pytest

from structure_sentinel.models.contracts import CapitalFlow, EventWindow, SessionState
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.adapters import available_instruments, get_params
from structure_sentinel.services.adapters.us_stock import (
    UsStockAdapter,
    _eastern_offset,
    _nth_sunday,
    _quality_of,
    _us_params,
)
from structure_sentinel.services.fuel_structure import analyze_fuel
from structure_sentinel.services.sources import DataSourceError

Payloads = Callable[[str], Mapping[str, Any]]
GEX_FRAGMENT = "/gex/"
ETF_FRAGMENT = "/etf/"
FIXED_NOW = datetime(2025, 12, 10, 20, 30, tzinfo=timezone.utc)
DEFAULT_TIME_STOP_DAYS = 5
DEFAULT_BARS_REQUIRED = 100
DISC_MAX_TRADES = 3
DISC_COOLDOWN_MINUTES = 60
DISC_MAX_LOSSES = 3


class _Transport:
    """按 URL 片段返回 fixture，并记录请求。"""

    def __init__(self, payloads: Mapping[str, Mapping[str, Any]]) -> None:
        self._payloads = payloads
        self.calls: list[tuple[str, dict[str, str]]] = []

    def get_json(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Mapping[str, Any]:
        self.calls.append((url, dict(params)))
        for fragment, payload in self._payloads.items():
            if fragment in url:
                return payload
        raise DataSourceError(f"未预期的地址：{url}")


@pytest.fixture
def payloads(coinglass_payloads: Payloads) -> Payloads:
    """复用 conftest 的 fixture 装载器（通用 JSON 读取器，历史名字带 coinglass）。"""
    return coinglass_payloads


def _transport(loader: Payloads) -> _Transport:
    return _Transport(
        {
            GEX_FRAGMENT: loader("gex_nvda.json"),
            ETF_FRAGMENT: loader("etf_flow_nvda.json"),
        }
    )


def _adapter(
    loader: Payloads,
    *,
    transport: _Transport | None = None,
    events: tuple[EventWindow, ...] = (),
) -> UsStockAdapter:
    return UsStockAdapter(
        get_params("nvda"),
        transport=transport or _transport(loader),
        clock=lambda: FIXED_NOW,
        events=events,
    )


def test_us_instruments_are_registered() -> None:
    """四个美股标的都要在注册表里（否则 --instrument 会拒绝）。"""
    assert {"nvda", "msft", "googl", "tsla"} <= set(available_instruments())


def test_nvda_params_are_externalised() -> None:
    """美股参数来自 data/instruments/nvda.json。"""
    params = get_params("nvda")

    assert params.asset_class == "US_STOCK"
    assert params.symbol == "NVDA"
    assert params.exchange == "NASDAQ"
    assert params.max_leverage == pytest.approx(2.0)
    assert params.stop_distance_pct == pytest.approx(0.015)
    assert params.fuel_min_strength == pytest.approx(1e8)
    assert params.anchor_symbols == ("NDX", "US10Y")


def test_gex_walls_become_fuel_zones(payloads: Payloads) -> None:
    """Call Wall → 上方空单区；Put Wall → 下方多单区，并带质量标记。"""
    result = _adapter(payloads).fetch_engine_input()

    zones = {zone.price: zone for zone in result.market.zones}
    assert result.market.price == pytest.approx(141.0)
    assert zones[150.0].side == "short"
    assert zones[120.0].side == "long"
    assert zones[150.0].quality == "HIGH"
    assert zones[120.0].quality == "MEDIUM"
    assert result.market.as_of == FIXED_NOW.isoformat()


def test_capital_flow_is_filled(payloads: Payloads) -> None:
    """资金字段来自 GEX + ETF 两个响应。"""
    capital = _adapter(payloads).fetch_engine_input().capital

    assert capital is not None
    assert capital.put_call_ratio == pytest.approx(0.29)
    assert capital.gex_flip_level == pytest.approx(132.5)
    assert capital.iv_percentile == pytest.approx(98.0)
    assert capital.etf_flow == pytest.approx(-40_800_000.0)
    assert capital.net_buy_ratio == pytest.approx(0.92)


def test_constraints_are_us_specific(payloads: Payloads) -> None:
    """美股约束：T+0、无涨跌停、合规 FREE、tick 0.01、杠杆 2 倍。"""
    constraints = _adapter(payloads).fetch_engine_input().constraints

    assert constraints.t_plus == 0
    assert constraints.price_limit_pct is None
    assert constraints.compliance_status == "FREE"
    assert constraints.tick_size == pytest.approx(0.01)
    assert constraints.leverage_cap == pytest.approx(2.0)


def test_requests_carry_symbol(payloads: Payloads) -> None:
    """请求必须带上标的符号（不能写死）。"""
    transport = _transport(payloads)

    _adapter(payloads, transport=transport).fetch_engine_input()

    assert {params["symbol"] for _, params in transport.calls} == {"NVDA"}


@pytest.mark.parametrize(
    ("moment", "expected"),
    [
        ("2025-12-10T13:00:00+00:00", "PRE_MARKET"),
        ("2025-12-10T15:00:00+00:00", "REGULAR"),
        ("2025-12-10T22:00:00+00:00", "AFTER_HOURS"),
        ("2025-12-11T01:00:00+00:00", "CLOSED"),
    ],
)
def test_session_state_covers_four_phases(
    payloads: Payloads, moment: str, expected: str
) -> None:
    """美东 08:00 / 10:00 / 17:00 / 20:00 分别对应四个时段。"""
    adapter = _adapter(payloads)

    state: SessionState = adapter.session_state(datetime.fromisoformat(moment))

    assert state.label == expected


def test_regular_session_is_open(payloads: Payloads) -> None:
    """盘中时段 is_open 为真。"""
    adapter = _adapter(payloads)

    moment = datetime(2025, 12, 10, 15, 0, tzinfo=timezone.utc)

    assert adapter.session_state(moment).is_open is True


def test_weekend_is_closed(payloads: Payloads) -> None:
    """周末全天闭市（美东周六 10:00 = 15:00 UTC）。"""
    adapter = _adapter(payloads)

    moment = datetime(2025, 12, 13, 15, 0, tzinfo=timezone.utc)

    assert adapter.session_state(moment).label == "CLOSED"
    assert adapter.session_state(moment).is_open is False


def test_summer_dst_shifts_open_time(payloads: Payloads) -> None:
    """夏令时下 09:30 ET = 13:30 UTC；误用 EST 会判成盘前。"""
    adapter = _adapter(payloads)

    moment = datetime(2025, 7, 1, 13, 30, tzinfo=timezone.utc)

    assert adapter.session_state(moment).label == "REGULAR"


def test_event_windows_come_from_injected_calendar(payloads: Payloads) -> None:
    """事件日历由外部注入（不猜、不硬编码日期）。"""
    window = EventWindow(
        name="EARNINGS",
        starts_at="2025-12-10T21:00:00+00:00",
        ends_at="2025-12-10T22:00:00+00:00",
    )

    assert _adapter(payloads, events=(window,)).event_windows() == (window,)


@pytest.mark.parametrize(
    "payload", [{"data": {"levels": "not-a-list"}}, {"data": {}}, {"code": "0"}]
)
def test_malformed_gex_is_rejected(
    payload: Mapping[str, Any], payloads: Payloads
) -> None:
    """结构不合法必须报 DataSourceError，不允许静默产出空燃料。"""
    transport = _Transport(
        {GEX_FRAGMENT: payload, ETF_FRAGMENT: payloads("etf_flow_nvda.json")}
    )

    with pytest.raises(DataSourceError):
        _adapter(payloads, transport=transport).fetch_engine_input()


def test_translate_order_maps_plan(payloads: Payloads, make_trade_plan: Any) -> None:
    """美股指令沿用通用翻译：符号来自参数、数量为资金比例。"""
    plan = make_trade_plan(
        symbol="NVDA", direction="LONG", entry_price=141.0, position_size_pct=0.05
    )

    instruction = _adapter(payloads).translate_order(plan)

    assert instruction.symbol == "NVDA"
    assert instruction.side == "LONG"
    assert instruction.quantity == pytest.approx(0.05)
    assert instruction.price == pytest.approx(141.0)


def test_anchor_symbols_come_from_params(payloads: Payloads) -> None:
    """相关性锚定来自品种参数。"""
    assert _adapter(payloads).anchor_symbols() == ("NDX", "US10Y")


def test_us_param_template_is_exact() -> None:
    """美股参数模板逐字段固定（msft 没有 JSON 覆盖，直接反映模板）。"""
    params = get_params("msft")

    assert params.instrument == "msft"
    assert params.symbol == "MSFT"
    assert params.exchange == "NASDAQ"
    assert params.timeframe == "SWING"
    assert params.max_position_pct == pytest.approx(0.10)
    assert params.max_risk_per_trade_pct == pytest.approx(0.02)
    assert params.time_stop_days == DEFAULT_TIME_STOP_DAYS
    assert params.blackout_events == ("FOMC", "EARNINGS")
    assert params.currency == "USD"
    assert params.bars_required == DEFAULT_BARS_REQUIRED
    assert params.reduce_on_high_surprise is True
    assert params.programmatic_report_filed is False


def test_param_template_builder_is_exact() -> None:
    """直接调用模板构造器（导入期执行，需要显式覆盖）。"""
    params = _us_params("probe", "PROBE")

    assert params.instrument == "probe"
    assert params.asset_class == "US_STOCK"
    assert params.symbol == "PROBE"
    assert params.exchange == "NASDAQ"
    assert params.timeframe == "SWING"
    assert params.max_leverage == pytest.approx(2.0)
    assert params.max_risk_per_trade_pct == pytest.approx(0.02)
    assert params.max_position_pct == pytest.approx(0.10)
    assert params.stop_distance_pct == pytest.approx(0.015)
    assert params.time_stop_days == DEFAULT_TIME_STOP_DAYS
    assert params.anchor_symbols == ("NDX", "US10Y")
    assert params.blackout_events == ("FOMC", "EARNINGS")
    assert params.fuel_min_strength == pytest.approx(1e8)
    assert params.currency == "USD"
    assert params.bars_required == DEFAULT_BARS_REQUIRED
    assert params.reduce_on_high_surprise is True
    assert params.programmatic_report_filed is False
    assert params.discipline.max_trades_per_day == DISC_MAX_TRADES
    assert params.discipline.cooldown_after_loss_minutes == DISC_COOLDOWN_MINUTES
    assert params.discipline.no_trade_after_consecutive_losses == DISC_MAX_LOSSES


def test_capital_flow_is_exact(payloads: Payloads) -> None:
    """资金字段必须逐项对应（防止映射写错字段）。"""
    capital = _adapter(payloads).fetch_engine_input().capital

    assert capital == CapitalFlow(
        etf_flow=-40_800_000.0,
        put_call_ratio=0.29,
        gex_flip_level=132.5,
        iv_percentile=98.0,
        net_buy_ratio=0.92,
        volume_change_pct=-23.3,
    )


def test_capital_flow_missing_optional_fields_are_none(payloads: Payloads) -> None:
    """GEX 没给的字段必须是 None，不能用 0 冒充。"""
    bare = {"data": {"price": 141.0, "levels": []}}
    transport = _Transport(
        {GEX_FRAGMENT: bare, ETF_FRAGMENT: payloads("etf_flow_nvda.json")}
    )

    capital = _adapter(payloads, transport=transport).fetch_engine_input().capital

    assert capital is not None
    assert capital.put_call_ratio is None
    assert capital.gex_flip_level is None
    assert capital.iv_percentile is None
    assert capital.net_buy_ratio is None
    assert capital.volume_change_pct is None


def test_quality_block_is_declared(payloads: Payloads) -> None:
    """数据质量字段固定：来源两路、无延迟、完整。"""
    quality = _adapter(payloads).fetch_engine_input().quality

    assert quality.sources == ("gex", "etf_flow")
    assert quality.staleness_seconds == pytest.approx(0.0)
    assert quality.completeness == pytest.approx(1.0)


@pytest.mark.parametrize(
    ("patch", "expected_field"),
    [
        ({"kind": None}, "kind"),
        ({"level": None}, "level"),
        ({"notional_usd": None}, "notional_usd"),
        ({"open_interest_share": None}, "open_interest_share"),
    ],
)
def test_zone_field_failures_are_structured(
    payloads: Payloads, patch: Mapping[str, Any], expected_field: str
) -> None:
    """任一档位缺字段都要报出精确字段路径。"""
    level = {
        "kind": "call_wall",
        "level": 150.0,
        "notional_usd": 9e8,
        "open_interest_share": 0.62,
    }
    level.update(patch)
    payload = {"data": {"price": 141.0, "levels": [level]}}
    transport = _Transport(
        {GEX_FRAGMENT: payload, ETF_FRAGMENT: payloads("etf_flow_nvda.json")}
    )

    with pytest.raises(DataSourceError) as error:
        _adapter(payloads, transport=transport).fetch_engine_input()

    assert expected_field in str(error.value)


def test_unknown_wall_kind_is_rejected(payloads: Payloads) -> None:
    """未知墙类型不能静默丢弃，必须报错。"""
    level = {
        "kind": "call_wall_typo",
        "level": 150.0,
        "notional_usd": 9e8,
        "open_interest_share": 0.62,
    }
    transport = _Transport(
        {
            GEX_FRAGMENT: {"data": {"price": 141.0, "levels": [level]}},
            ETF_FRAGMENT: payloads("etf_flow_nvda.json"),
        }
    )

    with pytest.raises(DataSourceError, match="kind"):
        _adapter(payloads, transport=transport).fetch_engine_input()


@pytest.mark.parametrize(
    ("kind", "share"),
    [("call_wall", 1.0), ("put_wall", 0.0)],
)
def test_ratio_bounds_are_inclusive(
    payloads: Payloads, kind: str, share: float
) -> None:
    """比例边界 0 与 1 必须被接受（含闭区间）。"""
    level = {
        "kind": kind,
        "level": 150.0,
        "notional_usd": 9e8,
        "open_interest_share": share,
    }
    transport = _Transport(
        {
            GEX_FRAGMENT: {"data": {"price": 141.0, "levels": [level]}},
            ETF_FRAGMENT: payloads("etf_flow_nvda.json"),
        }
    )

    engine_input = _adapter(payloads, transport=transport).fetch_engine_input()

    assert len(engine_input.market.zones) == 1


@pytest.mark.parametrize("share", [1.5, -0.1])
def test_ratio_out_of_range_is_rejected(payloads: Payloads, share: float) -> None:
    """越界比例必须报错，且错误信息指出合法区间。"""
    level = {
        "kind": "call_wall",
        "level": 150.0,
        "notional_usd": 9e8,
        "open_interest_share": share,
    }
    transport = _Transport(
        {
            GEX_FRAGMENT: {"data": {"price": 141.0, "levels": [level]}},
            ETF_FRAGMENT: payloads("etf_flow_nvda.json"),
        }
    )

    with pytest.raises(DataSourceError) as error:
        _adapter(payloads, transport=transport).fetch_engine_input()

    assert "必须位于 [0, 1]" in str(error.value)


@pytest.mark.parametrize("kind", [123, "", None])
def test_wall_kind_must_be_non_empty_string(payloads: Payloads, kind: object) -> None:
    """墙类型必须是非空字符串（非字符串/空串都要报错）。"""
    level = {
        "kind": kind,
        "level": 150.0,
        "notional_usd": 9e8,
        "open_interest_share": 0.62,
    }
    transport = _Transport(
        {
            GEX_FRAGMENT: {"data": {"price": 141.0, "levels": [level]}},
            ETF_FRAGMENT: payloads("etf_flow_nvda.json"),
        }
    )

    with pytest.raises(DataSourceError) as error:
        _adapter(payloads, transport=transport).fetch_engine_input()

    assert "必须是非空字符串" in str(error.value)


def test_zone_entry_must_be_object(payloads: Payloads) -> None:
    """档位不是对象时必须报错。"""
    transport = _Transport(
        {
            GEX_FRAGMENT: {"data": {"price": 141.0, "levels": ["bad"]}},
            ETF_FRAGMENT: payloads("etf_flow_nvda.json"),
        }
    )

    with pytest.raises(DataSourceError, match="JSON 对象"):
        _adapter(payloads, transport=transport).fetch_engine_input()


@pytest.mark.parametrize(
    ("share", "expected"),
    [(0.6, "HIGH"), (0.59, "MEDIUM"), (0.4, "MEDIUM"), (0.39, "LOW")],
)
def test_quality_thresholds(payloads: Payloads, share: float, expected: str) -> None:
    """集中度阈值：≥60% 高、≥40% 中、其余低。"""
    assert _quality_of(share) == expected


def test_fuel_views_keep_quality_and_source(payloads: Payloads) -> None:
    """质量与来源要一路透传到分析视图（否则渲染/审计拿不到）。"""
    engine_input = _adapter(payloads).fetch_engine_input()

    fuel = analyze_fuel(engine_input.market.zones, engine_input.market.price)

    nearest = fuel.nearest_above
    assert nearest is not None
    assert nearest.quality == "HIGH"
    assert nearest.source == "gex_call_wall"


@pytest.mark.parametrize(
    ("moment", "label"),
    [
        ("2025-12-10T08:59:00+00:00", "CLOSED"),
        ("2025-12-10T09:00:00+00:00", "PRE_MARKET"),
        ("2025-12-10T14:29:00+00:00", "PRE_MARKET"),
        ("2025-12-10T14:30:00+00:00", "REGULAR"),
        ("2025-12-10T20:59:00+00:00", "REGULAR"),
        ("2025-12-10T21:00:00+00:00", "AFTER_HOURS"),
        ("2025-12-11T00:59:00+00:00", "AFTER_HOURS"),
        ("2025-12-11T01:00:00+00:00", "CLOSED"),
    ],
)
def test_session_boundaries(payloads: Payloads, moment: str, label: str) -> None:
    """时段边界按半开区间：04:00 开、09:30 转盘中、16:00 转盘后、20:00 闭市。"""
    adapter = _adapter(payloads)

    assert adapter.session_state(datetime.fromisoformat(moment)).label == label


@pytest.mark.parametrize(
    ("utc_moment", "expected_hours"),
    [
        ("2025-03-08T12:00:00+00:00", -5),
        ("2025-03-09T12:00:00+00:00", -4),
        ("2025-11-01T12:00:00+00:00", -4),
        ("2025-11-02T12:00:00+00:00", -5),
    ],
)
def test_dst_switch_dates(utc_moment: str, expected_hours: int) -> None:
    """夏令时在 3 月第 2 个周日与 11 月第 1 个周日切换。"""
    offset = _eastern_offset(datetime.fromisoformat(utc_moment))

    assert offset.total_seconds() / 3600 == expected_hours


@pytest.mark.parametrize(
    ("year", "month", "n", "expected_day"),
    [
        (2025, 3, 2, 9),
        (2025, 11, 1, 2),
        (2024, 3, 2, 10),
        (2024, 11, 1, 3),
    ],
)
def test_nth_sunday(year: int, month: int, n: int, expected_day: int) -> None:
    """第 n 个周日的计算必须覆盖闰年与不同星期起点。"""
    assert _nth_sunday(year, month, n).day == expected_day


@pytest.mark.parametrize(
    "plan_overrides", [{"entry_price": None}, {"position_size_pct": None}]
)
def test_translate_order_rejects_incomplete_plan(
    payloads: Payloads, make_trade_plan: Any, plan_overrides: dict[str, Any]
) -> None:
    """美股适配器同样要守住字段完整性。"""
    plan = make_trade_plan(**plan_overrides)

    with pytest.raises(SnapshotValidationError) as error:
        _adapter(payloads).translate_order(plan)

    assert error.value.field == "trade_plan"
    assert error.value.detail == "适配器收到不完整计划：缺少入场价或仓位"
