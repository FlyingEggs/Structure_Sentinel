"""美股适配器：GEX/ETF（可选降级）/日线 bars 翻译、时段判定与参数。"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, cast

import pytest

import structure_sentinel.services.adapters.us_stock as us_stock_module
from structure_sentinel.models.contracts import CapitalFlow, EventWindow, SessionState
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.adapters import (
    adapter_for,
    available_instruments,
    get_params,
)
from structure_sentinel.services.adapters.us_stock import (
    US_LISTED,
    UsStockAdapter,
    _capital_of,
    _change_pct,
    _eastern_offset,
    _nth_sunday,
    _quality_of,
    _zones_of,
    gex_root,
    us_params,
)
from structure_sentinel.services.fuel_structure import analyze_fuel
from structure_sentinel.services.iv_history import MIN_SAMPLES
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.gex import GexClient

Payloads = Callable[[str], Mapping[str, Any]]
GEX_FRAGMENT = "/delayed_quotes/options/"
ETF_FRAGMENT = "etf_flows.csv"  # 卡 9-48 D6：真源 = 9-10 的 CSV（文本）
KLINE_FRAGMENT = "/kline/get"
TENCENT_FRAGMENT = "/fqkline/get"
SINA_FRAGMENT = "getDailyK"
MIRROR_FRAGMENT = "raw.githubusercontent.com"
FIXED_NOW = datetime(2025, 12, 10, 20, 30, tzinfo=timezone.utc)
DEFAULT_TIME_STOP_DAYS = 5
DEFAULT_BARS_REQUIRED = 100
DISC_MAX_TRADES = 3
DISC_COOLDOWN_MINUTES = 60
DISC_MAX_LOSSES = 3
EXPECTED_BEG = "20250524"
KLINE_BARS = 100
KLINE_LAST_CLOSE = 150.4
KLINE_LAST_HIGH = 151.4
KLINE_LAST_LOW = 148.9
KLINE_LAST_VOLUME = 1099.0
KLINE_FIRST_CLOSE = 140.5
TENCENT_ROWS = 3
SINA_ROWS = 4
WALL_ZONES = 2
US_LISTED_COUNT = 46
EASTMONEY_KLINE_URL = "https://push2his.eastmoney.com/api/qt/stock/kline/get"
TENCENT_KLINE_URL = "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"
SINA_KLINE_URL = (
    "https://stock.finance.sina.com.cn/usstock/api/json_v2.php/US_MinKService.getDailyK"
)
ETF_URL = (
    "https://raw.githubusercontent.com/isaergun/etf-flows-data/main/data/etf_flows.csv"
)
ETF_CSV = "date,ticker,flow_usd\n2026-01-05,NVDA,-40800000\n2026-01-05,GLD,-40800000\n"
US_FUEL_MIN_STRENGTH = 1e8


class _Transport:
    """按 URL 片段返回 fixture，并记录请求（同时实现 get_json_value 数组端口）。"""

    def __init__(self, payloads: Mapping[str, Any]) -> None:
        self._payloads = payloads
        self.calls: list[tuple[str, dict[str, str]]] = []

    def _lookup(self, url: str, params: Mapping[str, str]) -> Any:
        self.calls.append((url, dict(params)))
        for fragment, payload in self._payloads.items():
            if fragment in url:
                return payload
        raise DataSourceError(f"未预期的地址：{url}")

    def get_json(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Mapping[str, Any]:
        return cast(Mapping[str, Any], self._lookup(url, params))

    def get_json_value(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Any:
        return self._lookup(url, params)

    def get_text(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> str:
        """卡 9-48：ETF 流向表是 CSV 文本（真取一次，同参只回一份表）。"""
        return str(self._lookup(url, params))


@pytest.fixture
def payloads(coinglass_payloads: Payloads) -> Payloads:
    """复用 conftest 的 fixture 装载器（通用 JSON 读取器，历史名字带 coinglass）。"""
    return coinglass_payloads


def _transport(loader: Payloads) -> _Transport:
    return _Transport(
        {
            GEX_FRAGMENT: loader("gex_nvda.json"),
            ETF_FRAGMENT: ETF_CSV,
            KLINE_FRAGMENT: loader("us_kline_nvda.json"),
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
    assert params.fuel_min_strength == US_FUEL_MIN_STRENGTH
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
    assert zones[150.0].fuel_type == "GAMMA_HEDGE"
    assert zones[120.0].fuel_type == "GAMMA_HEDGE"
    assert result.market.as_of == FIXED_NOW.isoformat()


def test_capital_flow_is_filled(payloads: Payloads) -> None:
    """资金字段来自 CBOE 期权链（归一化后）+ ETF 两个响应。"""
    capital = _adapter(payloads).fetch_engine_input().capital

    assert capital is not None
    assert capital.put_call_ratio == pytest.approx(0.625)
    assert capital.gex_flip_level == pytest.approx(132.5)
    assert capital.etf_flow == pytest.approx(-40_800_000.0)
    # 卡 8-9：真源不提供这几项 → 必须如实为 None（不是 0 冒充）
    assert capital.iv_percentile is None
    assert capital.net_buy_ratio is None
    assert capital.volume_change_pct is None


def test_constraints_are_us_specific(payloads: Payloads) -> None:
    """美股约束：T+0、无涨跌停、合规 FREE、tick 0.01、杠杆 2 倍。"""
    constraints = _adapter(payloads).fetch_engine_input().constraints

    assert constraints.t_plus == 0
    assert constraints.price_limit_pct is None
    assert constraints.compliance_status == "FREE"
    assert constraints.tick_size == pytest.approx(0.01)
    assert constraints.leverage_cap == pytest.approx(2.0)


def test_requests_carry_symbol(payloads: Payloads) -> None:
    """GEX 的符号在 URL 路径上（CBOE 端点）；ETF 改为一张全 ticker 表（卡 9-48 D6）。"""
    transport = _transport(payloads)

    _adapter(payloads, transport=transport).fetch_engine_input()

    gex_urls = [url for url, _ in transport.calls if GEX_FRAGMENT in url]
    etf_urls = [url for url, _ in transport.calls if ETF_FRAGMENT in url]
    assert gex_urls == [
        "https://cdn.cboe.com/api/global/delayed_quotes/options/NVDA.json"
    ]
    assert etf_urls == [ETF_URL]


def test_us_listed_are_registered_with_pool_exchange() -> None:
    """卡 9-36 阶段 B：46 只美股进注册表、参数 = us_params + 池内交易所、走 UsStockAdapter。"""
    assert len(US_LISTED) == US_LISTED_COUNT
    for name, symbol, exchange in US_LISTED:
        params = get_params(name)
        assert params == us_params(name, symbol, exchange=exchange)
        assert params.exchange == exchange
        assert isinstance(adapter_for(name), UsStockAdapter)


def test_class_share_gex_root_uses_dot(payloads: Payloads) -> None:
    """卡 9-36 阶段 B：BRK_B 的 CBOE root 是 BRK.B（下划线换点号），其余原样。"""
    transport = _transport(payloads)

    GexClient(transport).fetch(gex_root("BRK_B"))

    assert [url for url, _ in transport.calls if GEX_FRAGMENT in url] == [
        "https://cdn.cboe.com/api/global/delayed_quotes/options/BRK.B.json"
    ]
    assert gex_root("NVDA") == "NVDA"


@pytest.mark.parametrize(
    ("moment", "expected", "expected_open"),
    [
        ("2025-12-10T13:00:00+00:00", "PRE_MARKET", True),
        ("2025-12-10T15:00:00+00:00", "REGULAR", True),
        ("2025-12-10T22:00:00+00:00", "AFTER_HOURS", True),
        ("2025-12-11T01:00:00+00:00", "CLOSED", False),
    ],
)
def test_session_state_covers_four_phases(
    payloads: Payloads, moment: str, expected: str, expected_open: bool
) -> None:
    """美东 08:00 / 10:00 / 17:00 / 20:00 分别对应四个时段（含 is_open 真假）。"""
    adapter = _adapter(payloads)

    state: SessionState = adapter.session_state(datetime.fromisoformat(moment))

    assert state.label == expected
    assert state.is_open is expected_open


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
    transport = _Transport({GEX_FRAGMENT: payload, ETF_FRAGMENT: ETF_CSV})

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
    assert instruction.order_type == plan.order_type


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
    params = us_params("probe", "PROBE")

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
    assert params.fuel_min_strength == US_FUEL_MIN_STRENGTH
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
        put_call_ratio=0.625,
        gex_flip_level=132.5,
        iv_percentile=None,
        net_buy_ratio=None,
        volume_change_pct=None,
    )


def test_capital_flow_missing_optional_fields_are_none(payloads: Payloads) -> None:
    """分母缺失/真源缺项必须是 None，不能用 0 冒充（仅 put 的链：PCR 无分母）。"""
    puts_only = {
        "timestamp": "2026-12-18 12:06:16",
        "data": {
            "symbol": "NVDA",
            "current_price": 141.0,
            "options": [
                {
                    "option": "NVDA270115P00120000",
                    "gamma": 0.01,
                    "open_interest": 20.0,
                }
            ],
        },
    }
    transport = _Transport({GEX_FRAGMENT: puts_only, ETF_FRAGMENT: ETF_CSV})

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
    ("patch", "expected_message"),
    [
        ({"kind": None}, "gex.data.levels[0].kind 必须是非空字符串"),
        ({"level": None}, "gex.data.levels[0].level 必须是数字"),
        ({"notional_usd": None}, "gex.data.levels[0].notional_usd 必须是数字"),
        (
            {"open_interest_share": None},
            "gex.data.levels[0].open_interest_share 必须是数字",
        ),
    ],
)
def test_zone_field_failures_are_structured(
    patch: Mapping[str, Any], expected_message: str
) -> None:
    """任一档位缺字段都要报出精确字段路径（卡 8-9 直测 `_zones_of`；卡 8-11 整句断言）。"""
    level = {
        "kind": "call_wall",
        "level": 150.0,
        "notional_usd": 9e8,
        "open_interest_share": 0.62,
    }
    level.update(patch)

    with pytest.raises(DataSourceError) as error:
        _zones_of({"levels": [level]})

    assert str(error.value) == expected_message


def test_unknown_wall_kind_is_rejected() -> None:
    """未知墙类型不能静默丢弃，必须报错（整句含字段路径）。"""
    level = {
        "kind": "call_wall_typo",
        "level": 150.0,
        "notional_usd": 9e8,
        "open_interest_share": 0.62,
    }

    with pytest.raises(DataSourceError) as error:
        _zones_of({"levels": [level]})

    assert str(error.value) == (
        "gex.data.levels[0].kind 必须是 ['call_wall', 'put_wall'] 之一"
    )


@pytest.mark.parametrize(
    ("kind", "share"),
    [("call_wall", 1.0), ("put_wall", 0.0)],
)
def test_ratio_bounds_are_inclusive(kind: str, share: float) -> None:
    """比例边界 0 与 1 必须被接受（含闭区间）。"""
    level = {
        "kind": kind,
        "level": 150.0,
        "notional_usd": 9e8,
        "open_interest_share": share,
    }

    zones = _zones_of({"levels": [level]})

    assert len(zones) == 1


@pytest.mark.parametrize("share", [1.5, -0.1])
def test_ratio_out_of_range_is_rejected(share: float) -> None:
    """越界比例必须报错，且错误信息指出合法区间（整句）。"""
    level = {
        "kind": "call_wall",
        "level": 150.0,
        "notional_usd": 9e8,
        "open_interest_share": share,
    }

    with pytest.raises(DataSourceError) as error:
        _zones_of({"levels": [level]})

    assert str(error.value) == (
        "gex.data.levels[0].open_interest_share 必须位于 [0, 1]"
    )


@pytest.mark.parametrize("kind", [123, "", None])
def test_wall_kind_must_be_non_empty_string(kind: object) -> None:
    """墙类型必须是非空字符串（非字符串/空串都要报错，整句）。"""
    level = {
        "kind": kind,
        "level": 150.0,
        "notional_usd": 9e8,
        "open_interest_share": 0.62,
    }

    with pytest.raises(DataSourceError) as error:
        _zones_of({"levels": [level]})

    assert str(error.value) == "gex.data.levels[0].kind 必须是非空字符串"


def test_zone_entry_must_be_object() -> None:
    """档位不是对象时必须报错（整句含下标路径）。"""
    with pytest.raises(DataSourceError) as error:
        _zones_of({"levels": ["bad"]})

    assert str(error.value) == "gex.data.levels[0] 必须是 JSON 对象"


def test_zones_of_requires_levels_list() -> None:
    """levels 不是数组时整句精确（防止整串包裹型变异只靠子串通过）。"""
    with pytest.raises(DataSourceError) as error:
        _zones_of({"levels": "not-a-list"})

    assert str(error.value) == "gex.data.levels 必须是数组"


def test_missing_field_key_message_is_exact() -> None:
    """字段缺键（不是 None）时报「缺失」整句 —— 钉死 `_require_number` 的缺失分支。"""
    with pytest.raises(DataSourceError) as error:
        _zones_of({"levels": [{"kind": "call_wall"}]})

    assert str(error.value) == "gex.data.levels[0].level 缺失"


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
        ("2025-03-09T03:00:00+00:00", -5),
        ("2025-11-02T04:00:00+00:00", -4),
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


# —— 卡 8-11：日线 bars（东财 → 腾讯 → 新浪） ————————————————


def _tencent_payload() -> dict[str, Any]:
    """腾讯 fqkline 日线响应（3 根，列序：日期,开,收,高,低,量）。"""
    return {
        "data": {
            "usNVDA.OQ": {
                "day": [
                    ["2025-12-08", "10", "11", "12", "9", "100"],
                    ["2025-12-09", "11", "12", "13", "10", "200"],
                    ["2025-12-10", "12", "13", "14", "11", "300"],
                ]
            }
        }
    }


def _sina_payload() -> list[dict[str, Any]]:
    """新浪 getDailyK 响应（4 根，顶层是数组，字段 d/o/h/l/c/v/a）。"""
    return [
        {"d": "2025-12-05", "o": 1.0, "h": 3.0, "l": 0.5, "c": 2.0, "v": 10.0, "a": 0},
        {"d": "2025-12-08", "o": 2.0, "h": 4.0, "l": 1.5, "c": 3.0, "v": 20.0, "a": 0},
        {"d": "2025-12-09", "o": 3.0, "h": 5.0, "l": 2.5, "c": 4.0, "v": 30.0, "a": 0},
        {"d": "2025-12-10", "o": 4.0, "h": 6.0, "l": 3.5, "c": 5.0, "v": 40.0, "a": 0},
    ]


def test_bars_come_from_eastmoney(payloads: Payloads) -> None:
    """默认 auto：东财日线 → EngineInput.bars（100 根，close/volume/high/low 映射）。"""
    transport = _transport(payloads)

    engine_input = _adapter(payloads, transport=transport).fetch_engine_input()

    assert len(engine_input.bars) == KLINE_BARS
    first = engine_input.bars[0]
    last = engine_input.bars[-1]
    assert first.close == pytest.approx(KLINE_FIRST_CLOSE)
    assert last.close == pytest.approx(KLINE_LAST_CLOSE)
    assert last.high == pytest.approx(KLINE_LAST_HIGH)
    assert last.low == pytest.approx(KLINE_LAST_LOW)
    assert last.volume == pytest.approx(KLINE_LAST_VOLUME)


def test_eastmoney_bars_request_params(payloads: Payloads) -> None:
    """东财请求：secid=105.NVDA、beg 由 FIXED_NOW 反推、klt=101、fqt=1。"""
    transport = _transport(payloads)

    _adapter(payloads, transport=transport).fetch_engine_input()

    kline_calls = [
        (url, params) for url, params in transport.calls if KLINE_FRAGMENT in url
    ]
    assert len(kline_calls) == 1
    url, params = kline_calls[0]
    assert "push2his.eastmoney.com" in url
    assert params["secid"] == "105.NVDA"
    assert params["beg"] == EXPECTED_BEG
    assert params["klt"] == "101"
    assert params["fqt"] == "1"


def test_bars_fall_back_to_tencent(payloads: Payloads) -> None:
    """东财失败 → 腾讯（param=usNVDA.OQ,day,,,100,qfq），bars 来自腾讯行。"""
    transport = _Transport(
        {
            GEX_FRAGMENT: payloads("gex_nvda.json"),
            ETF_FRAGMENT: ETF_CSV,
            TENCENT_FRAGMENT: _tencent_payload(),
        }
    )

    engine_input = _adapter(payloads, transport=transport).fetch_engine_input()

    assert len(engine_input.bars) == TENCENT_ROWS
    assert engine_input.bars[0].close == pytest.approx(11.0)
    assert engine_input.bars[0].high == pytest.approx(12.0)
    assert engine_input.bars[-1].close == pytest.approx(13.0)
    tencent_calls = [(u, p) for u, p in transport.calls if TENCENT_FRAGMENT in u]
    assert len(tencent_calls) == 1
    assert tencent_calls[0][1]["param"] == f"usNVDA.OQ,day,,,{KLINE_BARS},qfq"


def test_bars_fall_back_to_sina(payloads: Payloads) -> None:
    """东财 + 腾讯都失败 → 新浪（get_json_value 数组端口）→ bars。"""
    transport = _Transport(
        {
            GEX_FRAGMENT: payloads("gex_nvda.json"),
            ETF_FRAGMENT: ETF_CSV,
            SINA_FRAGMENT: _sina_payload(),
        }
    )

    engine_input = _adapter(payloads, transport=transport).fetch_engine_input()

    assert len(engine_input.bars) == SINA_ROWS
    assert engine_input.bars[-1].close == pytest.approx(5.0)
    assert engine_input.bars[-1].high == pytest.approx(6.0)
    sina_calls = [(u, p) for u, p in transport.calls if SINA_FRAGMENT in u]
    assert len(sina_calls) == 1
    assert sina_calls[0][1]["symbol"] == "NVDA"


def test_bars_all_sources_failing_degrades_to_empty(
    payloads: Payloads, caplog: pytest.LogCaptureFixture
) -> None:
    """三源全失败 → bars=()（不阻断），并留下 warning；其它输入仍完好。"""
    transport = _Transport(
        {
            GEX_FRAGMENT: payloads("gex_nvda.json"),
            ETF_FRAGMENT: ETF_CSV,
        }
    )

    with caplog.at_level("WARNING"):
        engine_input = _adapter(payloads, transport=transport).fetch_engine_input()

    assert engine_input.bars == ()
    assert engine_input.market.price == pytest.approx(141.0)
    assert len(engine_input.market.zones) == WALL_ZONES
    expected_warning = (
        "日线不可用，L0.5/L6 本轮不生效：日线多源失败："
        f"东财=未预期的地址：{EASTMONEY_KLINE_URL}; "
        f"腾讯=未预期的地址：{TENCENT_KLINE_URL}; "
        f"新浪=未预期的地址：{SINA_KLINE_URL}"
    )
    assert expected_warning in [record.getMessage() for record in caplog.records]


def test_bars_needed_is_max_of_required_and_confirmation(payloads: Payloads) -> None:
    """needed = max(bars_required, 2×bars_confirmation)：bars_required=1 时请求 4 根。"""
    transport = _Transport(
        {
            GEX_FRAGMENT: payloads("gex_nvda.json"),
            ETF_FRAGMENT: ETF_CSV,
            TENCENT_FRAGMENT: _tencent_payload(),
        }
    )
    adapter = UsStockAdapter(
        replace(get_params("nvda"), bars_required=1),
        transport=transport,
        clock=lambda: FIXED_NOW,
    )

    adapter.fetch_engine_input()

    tencent_calls = [(u, p) for u, p in transport.calls if TENCENT_FRAGMENT in u]
    assert tencent_calls[0][1]["param"] == "usNVDA.OQ,day,,,4,qfq"


def test_bars_empty_rows_fall_through_all_sources(
    payloads: Payloads, caplog: pytest.LogCaptureFixture
) -> None:
    """三源都返回空日线 → 每源算失败，bars=()，warning 写明各源「返回空日线」。"""
    transport = _Transport(
        {
            GEX_FRAGMENT: payloads("gex_nvda.json"),
            ETF_FRAGMENT: ETF_CSV,
            KLINE_FRAGMENT: {"data": {"klines": []}},
            TENCENT_FRAGMENT: {"data": {"usNVDA.OQ": {"day": []}}},
            SINA_FRAGMENT: [],
        }
    )

    with caplog.at_level("WARNING"):
        engine_input = _adapter(payloads, transport=transport).fetch_engine_input()

    assert engine_input.bars == ()
    expected_warning = (
        "日线不可用，L0.5/L6 本轮不生效：日线多源失败："
        "东财=返回空日线; 腾讯=返回空日线; 新浪=返回空日线"
    )
    assert expected_warning in [record.getMessage() for record in caplog.records]


def test_engine_input_carries_injected_events(payloads: Payloads) -> None:
    """事件日历必须原样进 EngineInput.events（不是只给 event_windows()）。"""
    window = EventWindow(
        name="EARNINGS",
        starts_at="2025-12-10T21:00:00+00:00",
        ends_at="2025-12-10T22:00:00+00:00",
    )

    engine_input = _adapter(payloads, events=(window,)).fetch_engine_input()

    assert engine_input.events == (window,)


def test_unknown_exchange_skips_eastmoney_and_tencent(payloads: Payloads) -> None:
    """未知 exchange：不请求东财/腾讯，直接新浪（调用记录里没有它们）。"""
    transport = _Transport(
        {
            GEX_FRAGMENT: payloads("gex_nvda.json"),
            ETF_FRAGMENT: ETF_CSV,
            SINA_FRAGMENT: _sina_payload(),
        }
    )
    adapter = UsStockAdapter(
        replace(get_params("nvda"), exchange="OTC"),
        transport=transport,
        clock=lambda: FIXED_NOW,
    )

    engine_input = adapter.fetch_engine_input()

    assert len(engine_input.bars) == SINA_ROWS
    urls = [url for url, _ in transport.calls]
    assert not any("eastmoney" in url for url in urls)
    assert not any("gtimg" in url for url in urls)


@pytest.mark.parametrize("exchange", ["AMEX", "OTC"])
def test_tencent_is_only_for_nasdaq_and_nyse(payloads: Payloads, exchange: str) -> None:
    """腾讯后缀只覆盖 NASDAQ/NYSE：AMEX 与未知 exchange 都不请求腾讯。"""
    transport = _Transport(
        {
            GEX_FRAGMENT: payloads("gex_nvda.json"),
            ETF_FRAGMENT: ETF_CSV,
            SINA_FRAGMENT: _sina_payload(),
        }
    )
    adapter = UsStockAdapter(
        replace(get_params("nvda"), exchange=exchange),
        transport=transport,
        clock=lambda: FIXED_NOW,
    )

    engine_input = adapter.fetch_engine_input()

    assert len(engine_input.bars) == SINA_ROWS
    assert not any("gtimg" in url for url, _ in transport.calls)


# —— 卡 8-11：ETF 可选降级（不阻断 live） ——————————————————


def test_etf_failure_degrades_to_none(
    payloads: Payloads, caplog: pytest.LogCaptureFixture
) -> None:
    """ETF 取不到 → etf_flow=None + warning；GEX 与 bars 仍完好。"""
    transport = _Transport(
        {
            GEX_FRAGMENT: payloads("gex_nvda.json"),
            KLINE_FRAGMENT: payloads("us_kline_nvda.json"),
        }
    )

    with caplog.at_level("WARNING"):
        result = _adapter(payloads, transport=transport).fetch_engine_input()

    assert result.capital is not None
    assert result.capital.etf_flow is None
    assert result.capital.put_call_ratio == pytest.approx(0.625)
    assert result.capital.gex_flip_level == pytest.approx(132.5)
    assert len(result.market.zones) == WALL_ZONES
    assert len(result.bars) == KLINE_BARS
    expected_warning = (
        f"ETF 流向不可用，capital.etf_flow 置 None：未预期的地址：{ETF_URL}"
    )
    assert expected_warning in [record.getMessage() for record in caplog.records]


@pytest.mark.parametrize(
    ("etf_payload", "reason"),
    [
        (
            "date,ticker,flow\n2026-01-05,NVDA,-1\n",
            "etf_flows_data: CSV 表头不符（期望 date,ticker,flow_usd，实际 date,ticker,flow）",
        ),
        (
            "date,ticker,flow_usd\n2026-01-05,NVDA,x\n",
            "etf_flows_data: 第 2 行数值非法：'x'",
        ),
    ],
)
def test_etf_malformed_payload_degrades_to_none(
    payloads: Payloads,
    etf_payload: str,
    reason: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """ETF 载荷（CSV）非法 → 同样降级 None（畸形响应不许阻断 live）。"""
    transport = _Transport(
        {
            GEX_FRAGMENT: payloads("gex_nvda.json"),
            ETF_FRAGMENT: etf_payload,
            KLINE_FRAGMENT: payloads("us_kline_nvda.json"),
        }
    )

    with caplog.at_level("WARNING"):
        result = _adapter(payloads, transport=transport).fetch_engine_input()

    assert result.capital is not None
    assert result.capital.etf_flow is None
    expected_warning = f"ETF 流向不可用，capital.etf_flow 置 None：{reason}"
    assert expected_warning in [record.getMessage() for record in caplog.records]


@pytest.mark.parametrize(
    ("key", "message"),
    [
        ("put_call_ratio", "gex.put_call_ratio 必须是数字"),
        ("gamma_flip", "gex.gamma_flip 必须是数字"),
    ],
)
def test_capital_of_rejects_malformed_numbers(key: str, message: str) -> None:
    """GEX 资金字段非数值必须报出精确字段路径（不静默当 None）。"""
    with pytest.raises(DataSourceError) as error:
        _capital_of({key: "bad"}, None)

    assert str(error.value) == message


def test_gex_without_price_reports_exact_path(
    payloads: Payloads, monkeypatch: pytest.MonkeyPatch
) -> None:
    """GexClient 返回缺 price 的数据段 → 适配器报精确路径（gex.price 缺失）。"""

    class _NoPrice:
        def __init__(self, transport: object) -> None:
            self.transport = transport

        def fetch(self, symbol: str) -> Mapping[str, Any]:
            return {"levels": [], "symbol": symbol}

    monkeypatch.setattr(us_stock_module, "GexClient", _NoPrice)
    transport = _Transport(
        {
            ETF_FRAGMENT: ETF_CSV,
            KLINE_FRAGMENT: payloads("us_kline_nvda.json"),
        }
    )

    with pytest.raises(DataSourceError) as error:
        _adapter(payloads, transport=transport).fetch_engine_input()

    assert str(error.value) == "gex.price 缺失"


# —— 卡 8-13：fragility（bars→BBW 分位）/ macro（FRED 三序列）/ events（FRED 日历 + OPEX）——


class _Fred:
    """FRED 替身：按 series_id 返回序列、按 release_id 返回排期日期。"""

    def __init__(
        self,
        *,
        series: Mapping[str, tuple[float, ...]],
        releases: Mapping[int, tuple[str, ...]] | None = None,
        boom_series: str | None = None,
        boom_release: int | None = None,
    ) -> None:
        self._series = series
        self._releases = releases or {}
        self._boom_series = boom_series
        self._boom_release = boom_release
        self.series_calls: list[tuple[str, int | None, str | None]] = []

    def fetch_series(
        self,
        series_id: str,
        *,
        limit: int | None = None,
        sort_order: str | None = None,
    ) -> tuple[float, ...]:
        self.series_calls.append((series_id, limit, sort_order))
        if series_id == self._boom_series:
            raise DataSourceError(f"boom.{series_id}")
        return self._series.get(series_id, ())

    def fetch_release_dates(self, release_id: int, **_: object) -> tuple[str, ...]:
        if release_id == self._boom_release:
            raise DataSourceError(f"boom.release.{release_id}")
        return self._releases.get(release_id, ())


def _with_fred(
    monkeypatch: pytest.MonkeyPatch, fred: _Fred, *, key: str | None = "test-key"
) -> None:
    monkeypatch.setattr(us_stock_module, "_fred_key", lambda: key)
    monkeypatch.setattr(us_stock_module, "_fred_client", lambda transport: fred)


def test_fragility_comes_from_bars_compression(payloads: Payloads) -> None:
    """卡 8-13 / 9-8：100 根等差收盘 → compression 分位 0；偏离度分位来自同一段 bars（bars:bbw+bars:deviation）。"""
    engine_input = _adapter(payloads).fetch_engine_input()

    assert engine_input.fragility is not None
    assert engine_input.fragility.data_source == "bars:bbw+bars:deviation"
    assert engine_input.fragility.compression_percentile == pytest.approx(0.0)
    assert engine_input.fragility.crowding_percentile is None
    assert engine_input.fragility.deviation_percentile == pytest.approx(60.0)
    assert engine_input.fragility.decay == "NONE"


def test_fragility_is_none_without_bars(payloads: Payloads) -> None:
    """bars 全失败 → fragility=None（不猜分位）；GEX/ETF 仍完好。"""
    transport = _Transport(
        {
            GEX_FRAGMENT: payloads("gex_nvda.json"),
            ETF_FRAGMENT: ETF_CSV,
        }
    )

    engine_input = _adapter(payloads, transport=transport).fetch_engine_input()

    assert engine_input.bars == ()
    assert engine_input.fragility is None


def test_macro_from_fred(payloads: Payloads, monkeypatch: pytest.MonkeyPatch) -> None:
    """三序列 → macro 三字段 + DXY 两点变化率；limits=2/1/1 且 sort_order=desc。"""
    fred = _Fred(series={"DTWEXBGS": (100.0, 110.0), "DGS10": (4.2,), "DFII10": (1.8,)})
    _with_fred(monkeypatch, fred)

    macro = _adapter(payloads).fetch_engine_input().macro

    assert macro is not None
    assert macro.dxy == pytest.approx(110.0)
    assert macro.us10y_yield == pytest.approx(4.2)
    assert macro.real_yield == pytest.approx(1.8)
    assert macro.dxy_change_pct == pytest.approx(10.0)
    assert fred.series_calls == [
        ("DTWEXBGS", us_stock_module.BARS_BUFFER, "desc"),
        ("DGS10", 1, "desc"),
        ("DFII10", 1, "desc"),
    ]


def test_macro_partial_series_keeps_others(
    payloads: Payloads, monkeypatch: pytest.MonkeyPatch
) -> None:
    """只拿到 DXY → 其余两项 None（不伪造利率）。"""
    _with_fred(monkeypatch, _Fred(series={"DTWEXBGS": (100.0, 110.0)}))

    macro = _adapter(payloads).fetch_engine_input().macro

    assert macro is not None
    assert macro.dxy == pytest.approx(110.0)
    assert macro.dxy_change_pct == pytest.approx(10.0)
    assert macro.us10y_yield is None
    assert macro.real_yield is None


def test_macro_series_failure_is_isolated(
    payloads: Payloads, monkeypatch: pytest.MonkeyPatch
) -> None:
    """单序列抛错 → 该字段 None（其它保留）；不阻断整体。"""
    fred = _Fred(series={"DTWEXBGS": (100.0, 110.0)}, boom_series="DGS10")
    _with_fred(monkeypatch, fred)

    macro = _adapter(payloads).fetch_engine_input().macro

    assert macro is not None
    assert macro.dxy == pytest.approx(110.0)
    assert macro.us10y_yield is None


def test_macro_empty_series_is_none(
    payloads: Payloads, monkeypatch: pytest.MonkeyPatch
) -> None:
    """三序列全空 → macro=None（不是三个 None 的 MacroState）。"""
    _with_fred(monkeypatch, _Fred(series={}))

    assert _adapter(payloads).fetch_engine_input().macro is None


def test_macro_without_key_is_none(
    payloads: Payloads,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """缺 FRED key → macro=None + 精确 warning；且不构造 FRED 客户端。"""

    def _boom(transport: object) -> _Fred:
        raise AssertionError("缺 key 不应构造 FRED 客户端")

    monkeypatch.setattr(us_stock_module, "_fred_key", lambda: None)
    monkeypatch.setattr(us_stock_module, "_fred_client", _boom)

    with caplog.at_level("WARNING"):
        macro = _adapter(payloads).fetch_engine_input().macro

    assert macro is None
    expected = "缺少 FRED_API_KEY，L0 宏观本轮不生效"
    assert expected in [record.getMessage() for record in caplog.records]


def test_macro_uses_injected_transport(
    payloads: Payloads, monkeypatch: pytest.MonkeyPatch
) -> None:
    """FRED 客户端必须复用适配器注入的 transport（宏观与日历两次都复用）。"""
    seen: list[object] = []

    def _factory(transport: object) -> _Fred:
        seen.append(transport)
        return _Fred(series={"DTWEXBGS": (100.0, 110.0)})

    monkeypatch.setattr(us_stock_module, "_fred_key", lambda: "test-key")
    monkeypatch.setattr(us_stock_module, "_fred_client", _factory)
    transport = _transport(payloads)

    _adapter(payloads, transport=transport).fetch_engine_input()

    assert seen == [transport, transport]


def test_events_fall_back_to_opex_only_without_fred_key(
    payloads: Payloads,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """无 FRED key：事件日历仍给出纯算法 OPEX（2025-12-19 20:00Z→21:00Z）。"""

    def _boom(transport: object) -> _Fred:
        raise AssertionError("缺 key 不应构造 FRED 客户端")

    monkeypatch.setattr(us_stock_module, "_fred_key", lambda: None)
    monkeypatch.setattr(us_stock_module, "_fred_client", _boom)

    with caplog.at_level("WARNING"):
        windows = _adapter(payloads).event_windows()

    assert windows == (
        EventWindow(
            name="OPEX",
            starts_at="2025-12-19T20:00:00+00:00",
            ends_at="2025-12-19T21:00:00+00:00",
        ),
    )
    expected = "缺少 FRED_API_KEY，L10 事件日历只保留 OPEX 算法窗口"
    assert expected in [record.getMessage() for record in caplog.records]


def test_events_combine_fred_releases_and_opex(
    payloads: Payloads, monkeypatch: pytest.MonkeyPatch
) -> None:
    """有 key：CPI(12-15 13:30Z) + FOMC(12-17 19:00Z) + OPEX(12-19 20:00Z) 升序。"""
    fred = _Fred(
        series={},
        releases={10: ("2025-12-15",), 101: ("2025-12-17",)},
    )
    _with_fred(monkeypatch, fred)

    windows = _adapter(payloads).event_windows()

    assert [window.name for window in windows] == ["CPI", "FOMC", "OPEX"]
    assert windows[0] == EventWindow(
        name="CPI",
        starts_at="2025-12-15T13:30:00+00:00",
        ends_at="2025-12-15T14:00:00+00:00",
    )
    assert windows[1] == EventWindow(
        name="FOMC",
        starts_at="2025-12-17T19:00:00+00:00",
        ends_at="2025-12-17T20:00:00+00:00",
    )
    assert windows[2] == EventWindow(
        name="OPEX",
        starts_at="2025-12-19T20:00:00+00:00",
        ends_at="2025-12-19T21:00:00+00:00",
    )


def test_events_calendar_failure_keeps_opex(
    payloads: Payloads,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """有 key 但日历取数失败 → 仍返回 OPEX 窗口 + 精确 warning。"""
    _with_fred(monkeypatch, _Fred(series={}, boom_release=10))

    with caplog.at_level("WARNING"):
        windows = _adapter(payloads).event_windows()

    assert [window.name for window in windows] == ["OPEX"]
    expected = "事件日历不可用，L10 回退为仅 OPEX 窗口：boom.release.10"
    assert expected in [record.getMessage() for record in caplog.records]


def test_injected_events_take_precedence_over_fred(
    payloads: Payloads, monkeypatch: pytest.MonkeyPatch
) -> None:
    """注入非空时完全不碰 FRED（连 key 都不该读）。"""

    def _boom() -> str | None:
        raise AssertionError("注入事件时不应读 FRED key")

    monkeypatch.setattr(us_stock_module, "_fred_key", _boom)
    window = EventWindow(
        name="EARNINGS",
        starts_at="2025-12-10T21:00:00+00:00",
        ends_at="2025-12-10T22:00:00+00:00",
    )

    assert _adapter(payloads, events=(window,)).event_windows() == (window,)


# —— 卡 8-13：batch37 变异回填（10 个存活体逐条钉死） ——————————————————————


def test_change_pct_requires_two_points() -> None:
    """不足两点（空 / 单点）→ None：不编造 0，也不越界取第 0 个点。"""
    assert _change_pct(()) is None
    assert _change_pct((5.0,)) is None


def test_change_pct_zero_base_is_none() -> None:
    """基期为 0 → None（不是除零，也不是拿次新点去比）。"""
    assert _change_pct((0.0, 5.0)) is None


def test_change_pct_accepts_base_of_one() -> None:
    """基期 = 1.0 是合法基数：必须算出 100%，不能被当成「缺失」挡掉。"""
    assert _change_pct((1.0, 2.0)) == pytest.approx(100.0)


def test_change_pct_uses_oldest_as_base_and_latest_as_now() -> None:
    """三点序列：分母取最老点（values[0]）、分子取最新点（values[-1]）。"""
    assert _change_pct((100.0, 110.0, 120.0)) == pytest.approx(20.0)


def test_macro_dxy_failure_keeps_yields(
    payloads: Payloads, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DXY 序列失败 → dxy/变化率 None，但两条利率仍保留（不整体丢弃）。"""
    fred = _Fred(series={"DGS10": (4.2,), "DFII10": (1.8,)}, boom_series="DTWEXBGS")
    _with_fred(monkeypatch, fred)

    macro = _adapter(payloads).fetch_engine_input().macro

    assert macro is not None
    assert macro.dxy is None
    assert macro.dxy_change_pct is None
    assert macro.us10y_yield == pytest.approx(4.2)
    assert macro.real_yield == pytest.approx(1.8)


def test_macro_dxy_single_point_has_no_change_pct(
    payloads: Payloads, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DXY 只取到 1 个点：dxy 就是这个点、变化率 None（不能去取第二个点）。"""
    _with_fred(monkeypatch, _Fred(series={"DTWEXBGS": (110.0,)}))

    macro = _adapter(payloads).fetch_engine_input().macro

    assert macro is not None
    assert macro.dxy == pytest.approx(110.0)
    assert macro.dxy_change_pct is None


def test_macro_series_warning_names_the_series(
    payloads: Payloads,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """单序列失败的 warning 必须写明序列号与原因（可审计，不能丢成 None）。"""
    fred = _Fred(series={"DGS10": (4.2,)}, boom_series="DTWEXBGS")
    _with_fred(monkeypatch, fred)

    with caplog.at_level("WARNING"):
        _adapter(payloads).fetch_engine_input()

    messages = [record.getMessage() for record in caplog.records]
    assert "宏观序列 DTWEXBGS 不可用：boom.DTWEXBGS" in messages


def test_opex_fallback_starts_from_yesterday(
    payloads: Payloads, monkeypatch: pytest.MonkeyPatch
) -> None:
    """OPEX 区间从「今天 - 1 天」起算：昨天的 OPEX 必须还在窗口里。"""
    monkeypatch.setattr(us_stock_module, "_fred_key", lambda: None)

    def _boom(transport: object) -> _Fred:
        raise AssertionError("缺 key 不应构造 FRED 客户端")

    monkeypatch.setattr(us_stock_module, "_fred_client", _boom)
    adapter = UsStockAdapter(
        get_params("nvda"),
        transport=_transport(payloads),
        clock=lambda: datetime(2025, 12, 20, 20, 0, tzinfo=timezone.utc),
    )

    windows = adapter.event_windows()

    assert [window.starts_at for window in windows] == [
        "2025-12-19T20:00:00+00:00",
        "2026-01-16T20:00:00+00:00",
    ]


# —— 卡 8-15：IV 分位（CBOE iv30 → 本地滚动历史） ————————————————————————


def _seed_iv_history(path: Path, count: int) -> None:
    """写入 count 天历史：iv30 = 0.1, 0.2, …（严格递增，便于手算分位）。"""
    start = date(2025, 1, 1)
    lines = [
        json.dumps(
            {
                "date": (start + timedelta(days=offset)).isoformat(),
                "iv30": round(0.1 * (offset + 1), 1),
            }
        )
        for offset in range(count)
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_iv_percentile_from_rolling_history(
    payloads: Payloads, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """20 天历史（0.1..2.0）+ fixture 的 iv30=0.58 ⇒ 严格小于 5/20 = 25.0；当日追加落盘。"""
    monkeypatch.setenv("IV_HISTORY_DIR", str(tmp_path))
    history = tmp_path / "NVDA.jsonl"
    _seed_iv_history(history, MIN_SAMPLES)

    capital = _adapter(payloads).fetch_engine_input().capital

    assert capital is not None
    assert capital.iv_percentile == pytest.approx(25.0)
    rows = [
        json.loads(line) for line in history.read_text(encoding="utf-8").splitlines()
    ]
    assert rows[-1] == {"date": "2025-12-10", "iv30": 0.58}


def test_iv_percentile_is_none_below_minimum_but_still_records(
    payloads: Payloads, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """只有 19 天历史 → 分位 None，但当日值仍要落盘（不阻止积累）。"""
    monkeypatch.setenv("IV_HISTORY_DIR", str(tmp_path))
    history = tmp_path / "NVDA.jsonl"
    _seed_iv_history(history, MIN_SAMPLES - 1)

    capital = _adapter(payloads).fetch_engine_input().capital

    assert capital is not None
    assert capital.iv_percentile is None
    rows = [
        json.loads(line) for line in history.read_text(encoding="utf-8").splitlines()
    ]
    assert len(rows) == MIN_SAMPLES
    assert rows[-1] == {"date": "2025-12-10", "iv30": 0.58}


def test_iv_percentile_degrades_when_history_is_unwritable(
    payloads: Payloads,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """历史路径不可读（同名目录）→ None + warning，不阻断主流程。"""
    monkeypatch.setenv("IV_HISTORY_DIR", str(tmp_path))
    (tmp_path / "NVDA.jsonl").mkdir()

    with caplog.at_level("WARNING"):
        capital = _adapter(payloads).fetch_engine_input().capital

    assert capital is not None
    assert capital.iv_percentile is None
    messages = [record.getMessage() for record in caplog.records]
    assert any(
        message.startswith("IV 滚动历史不可用，iv_percentile 置 None：")
        and "NVDA.jsonl" in message
        for message in messages
    )


def test_iv_percentile_degrades_on_corrupt_history(
    payloads: Payloads,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """历史文件坏行 → 同样降级成 None + warning（消息必须带定位信息，不猜、不中断）。"""
    monkeypatch.setenv("IV_HISTORY_DIR", str(tmp_path))
    (tmp_path / "NVDA.jsonl").write_text("not json\n", encoding="utf-8")

    with caplog.at_level("WARNING"):
        capital = _adapter(payloads).fetch_engine_input().capital

    assert capital is not None
    assert capital.iv_percentile is None
    messages = [record.getMessage() for record in caplog.records]
    assert (
        "IV 滚动历史不可用，iv_percentile 置 None：NVDA.jsonl:1 不是合法 JSON"
        in messages
    )


@pytest.mark.parametrize("value", [None, True, "50", {}])
def test_iv_percentile_skips_bad_iv30(
    payloads: Payloads, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, value: Any
) -> None:
    """gex 的 iv30 不是合法数字（缺 / bool / 字符串 / 对象）→ None，且不写历史文件。"""
    monkeypatch.setenv("IV_HISTORY_DIR", str(tmp_path))
    adapter = _adapter(payloads)

    assert adapter._iv_percentile({"iv30": value}) is None
    assert adapter._iv_percentile({}) is None
    assert not (tmp_path / "NVDA.jsonl").exists()


def test_iv_history_path_uses_env_and_upper_symbol(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """历史路径 = ``$IV_HISTORY_DIR/<SYMBOL 大写>.jsonl``。"""
    monkeypatch.setenv("IV_HISTORY_DIR", str(tmp_path))

    assert us_stock_module._iv_history_path("nvda") == tmp_path / "NVDA.jsonl"


def test_iv_history_path_defaults_to_data_history_iv(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """未设 ``IV_HISTORY_DIR`` 时缺省是仓库相对的 ``data/history/iv``。"""
    monkeypatch.delenv("IV_HISTORY_DIR", raising=False)

    expected = Path("data/history/iv") / "NVDA.jsonl"
    assert us_stock_module._iv_history_path("nvda") == expected


# —— 卡 8-16：FINRA 卖空占比（镜像 → CapitalFlow）————————————————————


def _mirror_transport(payloads: Payloads, mirror: Mapping[str, Any]) -> _Transport:
    """在默认三源之外，给镜像 URL 片段挂上固定 payload。"""
    return _Transport(
        {
            GEX_FRAGMENT: payloads("gex_nvda.json"),
            ETF_FRAGMENT: ETF_CSV,
            KLINE_FRAGMENT: payloads("us_kline_nvda.json"),
            MIRROR_FRAGMENT: mirror,
        }
    )


def test_short_volume_fact_is_filled_from_mirror(payloads: Payloads) -> None:
    """镜像命中：capital.short_volume_ratio / short_volume_date 从 latest.json 带入。"""
    transport = _mirror_transport(payloads, payloads("finra_mirror_nvda.json"))

    capital = _adapter(payloads, transport=transport).fetch_engine_input().capital

    assert capital is not None
    assert capital.short_volume_ratio == pytest.approx(0.4)
    assert capital.short_volume_date == "2026-12-17"


def test_short_volume_absent_in_mirror_is_none(payloads: Payloads) -> None:
    """镜像里没有本 symbol → 两个字段都 None（不拿别的票的数字顶替）。"""
    transport = _mirror_transport(payloads, {"date": "2026-12-17", "symbols": {}})

    capital = _adapter(payloads, transport=transport).fetch_engine_input().capital

    assert capital is not None
    assert capital.short_volume_ratio is None
    assert capital.short_volume_date is None


def test_short_volume_mirror_failure_degrades(
    payloads: Payloads, caplog: pytest.LogCaptureFixture
) -> None:
    """镜像请求失败（默认传输不含镜像片段 → 未预期地址）→ warning + None，不阻断。"""
    with caplog.at_level("WARNING"):
        capital = _adapter(payloads).fetch_engine_input().capital

    assert capital is not None
    assert capital.short_volume_ratio is None
    assert capital.short_volume_date is None
    messages = [record.getMessage() for record in caplog.records]
    assert any(
        message.startswith(
            "FINRA 卖空量镜像不可用，capital.short_volume_ratio 置 None："
        )
        and MIRROR_FRAGMENT in message
        for message in messages
    )
