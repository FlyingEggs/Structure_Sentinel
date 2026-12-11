"""BTC 适配器：Coinglass 清算热图 + 资金费率/CVD/ETF → 标准 ``EngineInput``。

口径说明：
- 清算热图只给「价格 → 强度」，方向按现价上下推断（沿用 ``sources/coinglass.py`` 约定）；
- CoinGlass 不提供 ``consumed_ratio``，统一置 0（跨快照差分留待后续版本）；
- 质量分只统计"必填字段是否就位"，不评价数据好坏（坏数据由阈值判断）。
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from structure_sentinel.models.contracts import (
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
from structure_sentinel.models.market import MarketSnapshot
from structure_sentinel.services.adapters.wiring import (
    SourceFactory,
    build_source,
    compute_staleness,
)
from structure_sentinel.services.sources import MarketDataSource
from structure_sentinel.services.sources.coinglass import (
    CoinGlassConfig,
    CoinGlassSource,
    utc_now,
)
from structure_sentinel.services.sources.http import HttpTransport

BTC_PARAMS = InstrumentParams(
    instrument="btc",
    asset_class="CRYPTO",
    symbol="BTCUSDT",
    exchange="Binance",
    timeframe="SWING",
    max_leverage=3.0,
    max_risk_per_trade_pct=0.02,
    max_position_pct=0.10,
    stop_distance_pct=0.02,
    time_stop_days=5,
    anchor_symbols=("DXY", "NDX", "US10Y"),
    blackout_events=("FOMC", "CPI", "NFP"),
)

BTC_CONSTRAINTS = TradingConstraints(
    trading_hours=(("00:00", "24:00"),),
    is_holiday_eve=False,
    t_plus=0,
    price_limit_pct=None,
    margin_ratio=None,
    leverage_cap=3.0,
    min_order_size=0.001,
    tick_size=0.01,
    compliance_status="FREE",
    next_rollover_date=None,
)

SESSION_LABEL = "24x7"
_DATA_SOURCES = ("coinglass",)


class BtcAdapter:
    """BTC 适配器；数据源、传输与时钟都可注入，默认走 CoinGlass + 系统 UTC 时钟。"""

    def __init__(
        self,
        params: InstrumentParams = BTC_PARAMS,
        *,
        api_key: str | None = None,
        transport: HttpTransport | None = None,
        clock: Callable[[], datetime] | None = None,
        source_factory: SourceFactory = CoinGlassSource,
    ) -> None:
        self._params = params
        self._api_key = api_key
        self._transport = transport
        self._clock = clock or utc_now
        self._source_factory = source_factory

    @property
    def params(self) -> InstrumentParams:
        """本适配器负责的品种参数。"""
        return self._params

    def fetch_engine_input(self) -> EngineInput:
        """拉取一次行情并装配成引擎输入。"""
        snapshot = self._source().fetch()
        return EngineInput(
            market=snapshot,
            constraints=BTC_CONSTRAINTS,
            quality=self._quality(snapshot),
        )

    def session_state(self, now: datetime) -> SessionState:
        """BTC 7×24 连续交易，任何时刻都开市。"""
        return SessionState(is_open=True, label=SESSION_LABEL)

    def event_windows(self) -> tuple[EventWindow, ...]:
        """事件日历尚未接入：返回空元组，不伪造窗口。"""
        return ()

    def anchor_symbols(self) -> tuple[str, ...]:
        """相关性锚定资产来自品种参数。"""
        return self._params.anchor_symbols

    def translate_order(self, plan: TradePlan) -> OrderInstruction:
        """把计划翻译成指令占位：数量用「资金比例」表示，真实下单前由券商/合约接口换算。

        方向合法性由 ``execution.order_translator`` 负责（单一职责），
        这里只守住「字段必须齐全」这条自己的边界。
        """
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

    def _source(self) -> MarketDataSource:
        config = CoinGlassConfig(
            symbol=self._params.symbol, exchange=self._params.exchange
        )
        return build_source(
            self._api_key,
            self._transport,
            self._clock,
            factory=self._source_factory,
            config=config,
        )

    def _quality(self, snapshot: MarketSnapshot) -> DataQuality:
        filled = (snapshot.as_of, snapshot.price, snapshot.zones, snapshot.funding)
        return DataQuality(
            sources=_DATA_SOURCES,
            staleness_seconds=compute_staleness(snapshot.as_of, self._clock()),
            completeness=sum(1 for value in filled if value) / len(filled),
        )
