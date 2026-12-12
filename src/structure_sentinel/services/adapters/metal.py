"""金属适配器（黄金/白银）：交易所报价 + CFTC 净多 + ETF 流向 → 标准 ``EngineInput``。

口径（写死在这里，避免与美股/加密的口径混用）：
- 价位来自**交易所报价**（``high``/``low``），强度来自 **CFTC 净多变化**：
  净多增加 → 上方出现"多头获利/止损抛压"（``side="long"``，来源 ``cftc_net_long``）；
  净空增加 → 下方出现"空头回补推力"（``side="short"``，来源 ``cftc_net_long``）；
  名义额 = |变化手数| × 合约规模（黄金 100 盎司/手）× 最新价。
- 时段：伦敦/纽约 07:00–21:00 UTC；闭市 ``is_open=False``。
- 约束：``leverage_cap=2.0``、``t_plus=0``、``compliance=FREE``；涨跌停/保证金透传交易所规则。
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import datetime
from typing import Any

from structure_sentinel.models.contracts import (
    CapitalFlow,
    DataQuality,
    EngineInput,
    EventWindow,
    InstrumentParams,
    OrderInstruction,
    SessionState,
    TradePlan,
    TradingConstraints,
)
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.models.market import LiquidationZone, MarketSnapshot
from structure_sentinel.services.adapters.parsing import (
    as_mapping,
    optional_number,
    require_number,
    seat_zone,
)
from structure_sentinel.services.session_rules import in_trading_hours
from structure_sentinel.services.sources.cftc import CftcClient
from structure_sentinel.services.sources.coinglass import utc_now
from structure_sentinel.services.sources.etf_flow import EtfFlowClient
from structure_sentinel.services.sources.exchange import ExchangeClient
from structure_sentinel.services.sources.http import HttpTransport, HttpxTransport

SESSION_HOURS: tuple[tuple[str, str], ...] = (("07:00", "21:00"),)
SESSION_LABEL = "LONDON_NY"
CONTRACT_SIZE_OZ = 100.0
LEVERAGE_CAP = 2.0
CACHE_TTL_S = 30.0
ATTEMPTS = 3
DATA_SOURCES = ("exchange", "cftc", "etf_flow")
ZONE_SOURCE = "cftc_net_long"
WHERE = "metal"

CFTC_SYMBOLS: dict[str, str] = {"gold": "GC", "xag": "SI"}
ETF_SYMBOLS: dict[str, str] = {"gold": "GLD", "xag": "SLV"}


def _metal_params(instrument: str, symbol: str) -> InstrumentParams:
    """金属参数模板（可被 ``data/instruments/<instrument>.json`` 覆盖）。"""
    return InstrumentParams(
        instrument=instrument,
        asset_class="METAL",
        symbol=symbol,
        exchange="COMEX",
        timeframe="SWING",
        max_leverage=LEVERAGE_CAP,
        max_risk_per_trade_pct=0.02,
        max_position_pct=0.10,
        stop_distance_pct=0.008,
        time_stop_days=5,
        anchor_symbols=("REAL_YIELD",),
        blackout_events=("FOMC", "CPI"),
        fuel_min_strength=2.1e8,
    )


METAL_INSTRUMENTS: dict[str, InstrumentParams] = {
    "gold": _metal_params("gold", "XAUUSD"),
    "xag": _metal_params("xag", "XAGUSD"),
}


class MetalAdapter:
    """黄金/白银适配器：三个数据源都可注入，测试不发真实请求。"""

    def __init__(
        self,
        params: InstrumentParams,
        *,
        api_key: str | None = None,
        transport: HttpTransport | None = None,
        clock: Callable[[], datetime] = utc_now,
        events: tuple[EventWindow, ...] = (),
    ) -> None:
        self._params = params
        self._api_key = api_key
        self._transport = transport
        self._clock = clock
        self._events = events

    @property
    def params(self) -> InstrumentParams:
        """本适配器负责的品种参数。"""
        return self._params

    def fetch_engine_input(self) -> EngineInput:
        """取三个数据源并翻译成引擎输入。"""
        transport = self._transport or HttpxTransport()
        quote = ExchangeClient(
            transport, attempts=ATTEMPTS, cache_ttl_s=CACHE_TTL_S
        ).fetch(self._params.symbol)
        cftc = CftcClient(transport, attempts=ATTEMPTS, cache_ttl_s=CACHE_TTL_S).fetch(
            _symbol_of(CFTC_SYMBOLS, self._params.instrument, "cftc_symbol")
        )
        etf = EtfFlowClient(
            transport, attempts=ATTEMPTS, cache_ttl_s=CACHE_TTL_S
        ).fetch(_symbol_of(ETF_SYMBOLS, self._params.instrument, "etf_symbol"))
        price = require_number(quote, "last", "exchange")
        return EngineInput(
            market=MarketSnapshot(
                as_of=self._clock().isoformat(),
                price=price,
                zones=_zones(quote=quote, cftc=cftc, price=price),
            ),
            capital=_capital(quote=quote, cftc=cftc, etf=etf),
            constraints=_constraints(quote),
            quality=_quality(quote=quote, cftc=cftc, etf=etf),
        )

    def session_state(self, now: datetime) -> SessionState:
        """伦敦/纽约时段可交易；其余时间闭市。"""
        return SessionState(
            is_open=in_trading_hours(now, SESSION_HOURS), label=SESSION_LABEL
        )

    def event_windows(self) -> tuple[EventWindow, ...]:
        """事件黑名单窗口由调用方注入（日历接入前不伪造）。"""
        return self._events

    def anchor_symbols(self) -> tuple[str, ...]:
        """相关性锚定资产来自品种参数（金属：实际利率）。"""
        return self._params.anchor_symbols

    def translate_order(self, plan: TradePlan) -> OrderInstruction:
        """把计划翻译成指令占位（数量单位由调用方按合约规模换算）。"""
        if plan.entry_price is None or plan.position_size_pct is None:
            raise SnapshotValidationError(
                "trade_plan", "适配器收到不完整计划：缺少入场价或仓位"
            )
        return OrderInstruction(
            symbol=self._params.symbol,
            side=plan.direction,
            quantity=plan.position_size_pct,
            price=plan.entry_price,
            order_type=plan.order_type,
        )


def _symbol_of(mapping: dict[str, str], instrument: str, where: str) -> str:
    try:
        return mapping[instrument]
    except KeyError:
        raise SnapshotValidationError(
            f"{WHERE}.{where}", f"品种 {instrument} 没有配置 {where}"
        ) from None


def _zones(
    *, quote: Mapping[str, Any], cftc: Mapping[str, Any], price: float
) -> tuple[LiquidationZone, ...]:
    """净多变化决定方向：净多 → 上方抛压；净空 → 下方回补。"""
    change = require_number(cftc, "net_long_change", "cftc")
    notional = abs(change) * CONTRACT_SIZE_OZ * price
    if notional <= 0.0:
        return ()
    share = optional_number(cftc, "top_share", "cftc")
    level = (
        require_number(quote, "high", "exchange")
        if change > 0
        else require_number(quote, "low", "exchange")
    )
    return (
        seat_zone(
            price=level,
            notional_usd=notional,
            side="long" if change > 0 else "short",
            concentration=share,
            source=ZONE_SOURCE,
        ),
    )


def _capital(
    *, quote: Mapping[str, Any], cftc: Mapping[str, Any], etf: Mapping[str, Any]
) -> CapitalFlow:
    """资金面：CFTC 净多、黄金 ETF 流向、主动买盘与放量。"""
    return CapitalFlow(
        cftc_net_long=optional_number(cftc, "net_long", "cftc"),
        etf_gold_flow=optional_number(etf, "net_flow_usd", "etf_flow"),
        net_buy_ratio=optional_number(quote, "taker_buy_ratio", "exchange"),
        volume_change_pct=optional_number(quote, "volume_change_pct", "exchange"),
    )


def _constraints(quote: Mapping[str, Any]) -> TradingConstraints:
    """交易约束：杠杆与合规用本标准，涨跌停/保证金透传交易所规则。"""
    rules = as_mapping(quote.get("rules"), "exchange.rules")
    return TradingConstraints(
        trading_hours=SESSION_HOURS,
        is_holiday_eve=False,
        t_plus=0,
        price_limit_pct=optional_number(rules, "price_limit_pct", "exchange.rules"),
        margin_ratio=optional_number(rules, "margin_ratio", "exchange.rules"),
        leverage_cap=LEVERAGE_CAP,
        min_order_size=require_number(rules, "min_order_size", "exchange.rules"),
        tick_size=require_number(rules, "tick_size", "exchange.rules"),
        compliance_status="FREE",
        next_rollover_date=_text_or_none(rules, "next_rollover_date"),
    )


def _quality(
    *, quote: Mapping[str, Any], cftc: Mapping[str, Any], etf: Mapping[str, Any]
) -> DataQuality:
    """完整度 = 三路数据是否都到位（缺一路就降级，由 quality_gate 决定）。"""
    filled = sum(1 for item in (quote, cftc, etf) if item)
    return DataQuality(
        sources=DATA_SOURCES,
        staleness_seconds=0.0,
        completeness=filled / len(DATA_SOURCES),
    )


def _text_or_none(mapping: Mapping[str, Any], name: str) -> str | None:
    value = mapping.get(name)
    return value if isinstance(value, str) and value else None
