"""美股适配器：GEX（Call/Put Wall）+ ETF 流向 → 标准 ``EngineInput``。

口径说明：
- GEX 只给「价位 → 名义额」，方向按墙的类型推断（Call Wall 在上、Put Wall 在下），
  与 ``LiquidationZone`` 的 ``side`` 语义一致：上方 = 空单区，下方 = 多单区；
- GEX 名义额是**结构强度**，不是实际清算金额，禁止跨档相加当成交额；
- GEX 没有「已消耗」概念，``consumed_ratio`` 统一置 0；
- 交易时段按美东（EST/EDT）判定：本仓不允许新增 ``tzdata`` 依赖，
  因此用美国夏令时规则（3 月第 2 个周日 ~ 11 月第 1 个周日）自行换算。
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import date, datetime, timedelta, timezone
from typing import Any

from structure_sentinel.models.contracts import (
    CapitalFlow,
    DataQuality,
    EngineInput,
    EventWindow,
    FuelQuality,
    InstrumentParams,
    OrderInstruction,
    SessionState,
    TradePlan,
    TradingConstraints,
)
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.models.market import (
    RATIO_MIN,
    LiquidationZone,
    MarketSnapshot,
    ZoneSide,
)
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.coinglass import utc_now
from structure_sentinel.services.sources.etf_flow import EtfFlowClient
from structure_sentinel.services.sources.gex import GexClient
from structure_sentinel.services.sources.http import HttpTransport, HttpxTransport

PRE_MARKET = "PRE_MARKET"
REGULAR = "REGULAR"
AFTER_HOURS = "AFTER_HOURS"
CLOSED = "CLOSED"

EST_OFFSET = timedelta(hours=-5)
EDT_OFFSET = timedelta(hours=-4)
PRE_MARKET_OPEN_MINUTES = 4 * 60
REGULAR_OPEN_MINUTES = 9 * 60 + 30
REGULAR_CLOSE_MINUTES = 16 * 60
AFTER_HOURS_CLOSE_MINUTES = 20 * 60
WEEKEND_START = 5

WALL_SIDE: dict[str, ZoneSide] = {"call_wall": "short", "put_wall": "long"}
WALL_SOURCE: dict[str, str] = {
    "call_wall": "gex_call_wall",
    "put_wall": "gex_put_wall",
}
HIGH_CONCENTRATION = 0.6
MEDIUM_CONCENTRATION = 0.4
DATA_SOURCES = ("gex", "etf_flow")
COMPLETE = 1.0

US_CONSTRAINTS = TradingConstraints(
    trading_hours=(("09:30", "16:00"),),
    is_holiday_eve=False,
    t_plus=0,
    price_limit_pct=None,
    margin_ratio=None,
    leverage_cap=2.0,
    min_order_size=1.0,
    tick_size=0.01,
    compliance_status="FREE",
    next_rollover_date=None,
)


def us_params(instrument: str, symbol: str) -> InstrumentParams:
    """美股参数模板（可被 ``data/instruments/<instrument>.json`` 覆盖）。

    卡 8-4：扫描脚本（`scripts/scan_us_market.py`）对「未登记的临时 symbol」复用同一份参数，
    保持与卡 4-5 的 4 个已登记品种完全一致的口径（与 8-2 公开 `spot_params` 同处理）。
    """
    return InstrumentParams(
        instrument=instrument,
        asset_class="US_STOCK",
        symbol=symbol,
        exchange="NASDAQ",
        timeframe="SWING",
        max_leverage=2.0,
        max_risk_per_trade_pct=0.02,
        max_position_pct=0.10,
        stop_distance_pct=0.015,
        time_stop_days=5,
        anchor_symbols=("NDX", "US10Y"),
        blackout_events=("FOMC", "EARNINGS"),
        fuel_min_strength=1e8,
    )


US_INSTRUMENTS: dict[str, InstrumentParams] = {
    "nvda": us_params("nvda", "NVDA"),
    "msft": us_params("msft", "MSFT"),
    "googl": us_params("googl", "GOOGL"),
    "tsla": us_params("tsla", "TSLA"),
}


class UsStockAdapter:
    """美股适配器；数据源、时钟与事件日历都可注入。"""

    def __init__(
        self,
        params: InstrumentParams,
        *,
        api_key: str | None = None,
        transport: HttpTransport | None = None,
        clock: Callable[[], datetime] = utc_now,
        events: tuple[EventWindow, ...] = (),
    ) -> None:
        # api_key 仅为与其他适配器保持同一工厂签名，GEX/ETF 目前不需要鉴权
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
        """拉取 GEX 与 ETF 流向并装配成引擎输入。"""
        transport = self._transport or HttpxTransport()
        gex = GexClient(transport, attempts=3, cache_ttl_s=30.0).fetch(
            self._params.symbol
        )
        etf = EtfFlowClient(transport, attempts=3, cache_ttl_s=30.0).fetch(
            self._params.symbol
        )
        price = _require_number(gex, "price", "gex")
        return EngineInput(
            market=MarketSnapshot(
                as_of=self._clock().isoformat(),
                price=price,
                zones=_zones_of(gex, price),
            ),
            capital=_capital_of(gex, etf),
            constraints=US_CONSTRAINTS,
            quality=DataQuality(
                sources=DATA_SOURCES, staleness_seconds=0.0, completeness=COMPLETE
            ),
            events=self._events,
        )

    def session_state(self, now: datetime) -> SessionState:
        """按美东时段判定盘前 / 盘中 / 盘后 / 闭市。"""
        local = _eastern_local(now)
        if local.weekday() >= WEEKEND_START:
            return SessionState(is_open=False, label=CLOSED)
        minutes = local.hour * 60 + local.minute
        if PRE_MARKET_OPEN_MINUTES <= minutes < REGULAR_OPEN_MINUTES:
            return SessionState(is_open=True, label=PRE_MARKET)
        if REGULAR_OPEN_MINUTES <= minutes < REGULAR_CLOSE_MINUTES:
            return SessionState(is_open=True, label=REGULAR)
        if REGULAR_CLOSE_MINUTES <= minutes < AFTER_HOURS_CLOSE_MINUTES:
            return SessionState(is_open=True, label=AFTER_HOURS)
        return SessionState(is_open=False, label=CLOSED)

    def event_windows(self) -> tuple[EventWindow, ...]:
        """财报/期权到期等事件日历由外部注入。"""
        return self._events

    def anchor_symbols(self) -> tuple[str, ...]:
        """相关性锚定资产来自品种参数。"""
        return self._params.anchor_symbols

    def translate_order(self, plan: TradePlan) -> OrderInstruction:
        """把计划翻译成美股指令占位：数量用资金比例表示。"""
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


def _zones_of(gex: Mapping[str, Any], price: float) -> tuple[LiquidationZone, ...]:
    """把 GEX 档位映射成清算区（方向按墙的类型推断）。"""
    levels = gex.get("levels")
    if not isinstance(levels, list):
        raise DataSourceError("gex.data.levels 必须是数组")
    return tuple(
        _zone_of(level, f"gex.data.levels[{index}]")
        for index, level in enumerate(levels)
    )


def _zone_of(level: Any, where: str) -> LiquidationZone:
    mapping = _as_mapping(level, where)
    kind = _require_str(mapping, "kind", where)
    side = WALL_SIDE.get(kind)
    if side is None:
        raise DataSourceError(f"{where}.kind 必须是 {sorted(WALL_SIDE)} 之一")
    return LiquidationZone(
        price=_require_number(mapping, "level", where),
        notional_usd=_require_number(mapping, "notional_usd", where),
        side=side,
        consumed_ratio=RATIO_MIN,
        quality=_quality_of(_require_ratio(mapping, "open_interest_share", where)),
        source=WALL_SOURCE[kind],
        # 卡 8-8：GEX 墙是「做市商 Gamma 对冲」形态（不是爆仓强平单）
        fuel_type="GAMMA_HEDGE",
    )


def _quality_of(share: float) -> FuelQuality:
    """集中度越高，燃料质量越高（单一做市商对冲更集中）。"""
    if share >= HIGH_CONCENTRATION:
        return "HIGH"
    if share >= MEDIUM_CONCENTRATION:
        return "MEDIUM"
    return "LOW"


def _capital_of(gex: Mapping[str, Any], etf: Mapping[str, Any]) -> CapitalFlow:
    """资金字段来自 GEX（期权情绪）与 ETF（真金白银）两个响应。"""
    return CapitalFlow(
        etf_flow=_require_number(etf, "net_flow_usd", "etf"),
        put_call_ratio=_optional_number(gex, "put_call_ratio", "gex"),
        gex_flip_level=_optional_number(gex, "gamma_flip", "gex"),
        iv_percentile=_optional_number(gex, "iv_percentile", "gex"),
        net_buy_ratio=_optional_number(gex, "net_buy_ratio", "gex"),
        volume_change_pct=_optional_number(gex, "volume_change_pct", "gex"),
    )


def _eastern_local(now: datetime) -> datetime:
    """把 UTC 时刻换算成美东本地时间（零依赖，按美国夏令时规则）。"""
    return now.astimezone(timezone.utc).replace(tzinfo=None) + _eastern_offset(now)


def _eastern_offset(now: datetime) -> timedelta:
    """夏令时区间：3 月第 2 个周日 ~ 11 月第 1 个周日（按日期粒度）。"""
    standard = now.astimezone(timezone.utc).replace(tzinfo=None) + EST_OFFSET
    start = _nth_sunday(standard.year, 3, 2)
    end = _nth_sunday(standard.year, 11, 1)
    return EDT_OFFSET if start <= standard.date() < end else EST_OFFSET


def _nth_sunday(year: int, month: int, n: int) -> date:
    """某月第 n 个周日。"""
    first = date(year, month, 1)
    shift = (6 - first.weekday()) % 7
    return date(year, month, 1 + shift + (n - 1) * 7)


def _as_mapping(item: Any, where: str) -> Mapping[str, Any]:
    if not isinstance(item, Mapping):
        raise DataSourceError(f"{where} 必须是 JSON 对象")
    return item


def _require_number(mapping: Mapping[str, Any], name: str, where: str) -> float:
    if name not in mapping:
        raise DataSourceError(f"{where}.{name} 缺失")
    return _as_number(mapping[name], f"{where}.{name}")


def _optional_number(mapping: Mapping[str, Any], name: str, where: str) -> float | None:
    value = mapping.get(name)
    if value is None:
        return None
    return _as_number(value, f"{where}.{name}")


def _as_number(value: Any, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise DataSourceError(f"{where} 必须是数字")
    return float(value)


def _require_ratio(mapping: Mapping[str, Any], name: str, where: str) -> float:
    value = _require_number(mapping, name, where)
    if not 0.0 <= value <= 1.0:
        raise DataSourceError(f"{where}.{name} 必须位于 [0, 1]")
    return value


def _require_str(mapping: Mapping[str, Any], name: str, where: str) -> str:
    value = mapping.get(name)
    if not isinstance(value, str) or not value:
        raise DataSourceError(f"{where}.{name} 必须是非空字符串")
    return value
