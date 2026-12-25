"""加密品种适配器：Coinglass 清算热图 + 资金费率/CVD/ETF → 标准 ``EngineInput``。

口径说明：
- 清算热图只给「价格 → 强度」，方向按现价上下推断（沿用 ``sources/coinglass.py`` 约定）；
- CoinGlass 不提供 ``consumed_ratio``，统一置 0（跨快照差分留待后续版本）；
- 质量分只统计"必填字段是否就位"，不评价数据好坏（坏数据由阈值判断）；
- 本模块提供 ``CryptoAdapter`` 基类：BTC 与 ETH 共用同一条供数/解析路径，
  品种差异只来自 ``InstrumentParams``（symbol / exchange / 风控参数），禁止写品种分支。
"""

from __future__ import annotations

import logging
import os
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timedelta
from typing import TypeVar

from structure_sentinel.models.contracts import (
    DataQuality,
    EngineInput,
    EventWindow,
    InstrumentParams,
    MacroState,
    OrderInstruction,
    PriceBar,
    SessionState,
    TradePlan,
    TradingConstraints,
)
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.models.market import (
    FUEL_SOURCE_VOLUME_PROFILE,
    DecaySide,
    FragilityInput,
    FundingFlowSnapshot,
    LiquidationZone,
    MarketSnapshot,
)
from structure_sentinel.services.adapters.wiring import (
    SourceFactory,
    build_source,
    compute_staleness,
)
from structure_sentinel.services.fragility_metrics import (
    compression_percentile,
    deviation_percentile,
    percentile_rank,
)
from structure_sentinel.services.sources import DataSourceError, MarketDataSource
from structure_sentinel.services.sources.binance import BinanceClient
from structure_sentinel.services.sources.binance_futures import (
    BinanceFuturesClient,
)
from structure_sentinel.services.sources.binance_futures import (
    change_pct as _futures_change_pct,
)
from structure_sentinel.services.sources.binance_metrics import (
    DECAY_DAYS,
    BinanceMetricsClient,
    decay_side,
)
from structure_sentinel.services.sources.calendar import FredCalendar
from structure_sentinel.services.sources.coinglass import (
    CoinGlassConfig,
    CoinGlassSource,
    utc_now,
)
from structure_sentinel.services.sources.fred import FredClient
from structure_sentinel.services.sources.http import HttpTransport, HttpxTransport
from structure_sentinel.services.sources.volume_profile import build_zones
from structure_sentinel.services.thresholds import DEFAULT_THRESHOLDS

_LOGGER = logging.getLogger(__name__)
FRED_API_KEY_ENV = "FRED_API_KEY"
# L6 需要 ``thresholds.bars_confirmation`` 根去确认，再留同样数量做基线
BARS_BUFFER = 2
DXY_SERIES = "DTWEXBGS"
US10Y_SERIES = "DGS10"
REAL_YIELD_SERIES = "DFII10"
PERCENT = 100.0
# L3.6 输入来源标签（审计要能分清"真值"与"代理"，卡 7-4 / 9-8）
FRAGILITY_SOURCE_BARS = "bars:bbw"
FRAGILITY_SOURCE_DEVIATION = "bars:deviation"
FRAGILITY_SOURCE_FUTURES = "futures:long_short"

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

# 加密品种共用同一交易约束（同为 Binance USDT 永续：7×24、T+0、无涨跌停）。
CRYPTO_CONSTRAINTS = BTC_CONSTRAINTS

SESSION_LABEL = "24x7"
_DATA_SOURCES = ("coinglass",)


class CryptoAdapter:
    """加密品种通用适配器；数据源、传输与时钟都可注入，默认走 CoinGlass + 系统 UTC 时钟。"""

    constraints: TradingConstraints = CRYPTO_CONSTRAINTS
    data_sources: tuple[str, ...] = _DATA_SOURCES

    def __init__(
        self,
        params: InstrumentParams,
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
        """拉取一次行情并装配成引擎输入（含 K 线 / 宏观 / 事件 / 资金面）。"""
        snapshot = self._source().fetch()
        bars = self._bars()
        market = replace(
            snapshot,
            funding=self._funding(snapshot.funding),
            zones=self._zones(snapshot, bars),
        )
        return EngineInput(
            market=market,
            constraints=self.constraints,
            quality=self._quality(snapshot),
            bars=bars,
            macro=self._macro(),
            events=self.event_windows(),
            fragility=self._fragility(bars),
        )

    def free_funding(self) -> FundingFlowSnapshot | None:
        """免费合约资金面（卡 7-2）：funding / OI / taker / 多空比；全失败 → ``None``。

        卡 9-41：代理口径（无 COINGLASS key）也复用这里，脚本不必去碰私有 ``_funding``。
        """
        return self._funding(None)

    def fragility_from(self, bars: tuple[PriceBar, ...]) -> FragilityInput | None:
        """L3.6 输入（卡 7-4 / 9-8）：由给定 K 线派生 compression / deviation（+ 多空比分位 / decay）。"""
        return self._fragility(bars)

    def macro_state(self) -> MacroState | None:
        """L0 宏观（卡 9-49）：FRED 三序列（DXY / 10Y / 实际利率）；缺 key 或全失败 → ``None``。

        与 ``free_funding`` / ``fragility_from`` 同款：代理口径（无 COINGLASS key）复用这里，
        脚本不必去碰私有 ``_macro``。
        """
        return self._macro()

    def event_windows(self) -> tuple[EventWindow, ...]:
        """事件窗口来自 FRED 发布日程 + OPEX 算法；取不到时返回空元组并告警。"""
        try:
            calendar = FredCalendar(_fred_client(self._market_transport()))
            return calendar.event_windows(self._clock())
        except (DataSourceError, SnapshotValidationError) as exc:
            _LOGGER.warning("事件日历不可用，L10 本轮回退为空窗口：%s", exc)
            return ()

    def session_state(self, now: datetime) -> SessionState:
        """加密市场 7×24 连续交易，任何时刻都开市。"""
        return SessionState(is_open=True, label=SESSION_LABEL)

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
            sources=self.data_sources,
            staleness_seconds=compute_staleness(snapshot.as_of, self._clock()),
            completeness=sum(1 for value in filled if value) / len(filled),
        )

    def _market_transport(self) -> HttpTransport:
        """K 线/宏观复用手头的 HTTP 传输（真实运行即 httpx，测试可注入替身）。"""
        return self._transport if self._transport is not None else _default_transport()

    def _funding(
        self, fallback: FundingFlowSnapshot | None
    ) -> FundingFlowSnapshot | None:
        """用免费合约源覆盖快照里的资金面；拿不到的字段留 ``None``（不继承假值）。

        卡 7-2：免费源给不了「强平占比」与「ETF 净流入」，所以这两项恒为 ``None``，
        由 ``services.funding_flow`` 降级说明——绝不填 0 冒充"无流入"。
        全线失败时退回快照里的 funding（付费源可能已提供）。
        """
        client = _futures_client()
        symbol = self._params.symbol
        rate = _attempt(lambda: client.funding_rate(symbol), "资金费率")
        oi = _attempt(lambda: client.open_interest_usd(symbol), "持仓量")
        delta = _attempt(lambda: client.taker_delta(symbol), "主动买卖差")
        ratio = _attempt(lambda: client.taker_ratio(symbol), "taker 买卖比")
        long_short = _attempt(lambda: client.long_short_ratio(symbol), "多空比")
        if (
            rate is None
            and oi is None
            and delta is None
            and ratio is None
            and long_short is None
        ):
            return fallback
        return FundingFlowSnapshot(
            funding_rate=rate,
            cvd=delta,
            cvd_proxy=True,
            open_interest_usd=None if oi is None else oi[-1],
            open_interest_change_pct=None if oi is None else _futures_change_pct(oi),
            long_short_ratio=long_short,
            taker_buy_sell_ratio=ratio,
        )

    def _bars(self) -> tuple[PriceBar, ...]:
        """最近 K 线：条数取 ``max(bars_required, 2×确认根数)``；用成交密集区时再补足回看窗口。"""
        needed = max(
            self._params.bars_required,
            BARS_BUFFER * DEFAULT_THRESHOLDS.bars_confirmation,
        )
        if self._params.fuel_source == FUEL_SOURCE_VOLUME_PROFILE:
            needed = max(needed, self._params.fuel_lookback_bars)
        try:
            return _binance_client().fetch_klines(self._params.symbol, limit=needed)
        except DataSourceError as exc:
            _LOGGER.warning("K 线不可用，L6/L0.5 本轮不生效：%s", exc)
            return ()

    def _fragility(self, bars: tuple[PriceBar, ...]) -> FragilityInput | None:
        """L3.6 输入（卡 7-4 / 9-8）：bars → compression + deviation 分位；多空比历史 → crowding 分位。

        - 三个源都拿不到 → ``None``（引擎标 ``SKIPPED|NO_INPUT``），**绝不拿 0/50 冒充分位**；
        - ``deviation_percentile``（卡 9-8）：bars 自给代理 ``|close − SMA20| / σ20`` 的滚动分位；
        - ``decay`` 仍没有数据源（卡 7-3 §4.3 / 9-8 实测 fapi 端点不可达），保持 ``None``；
        - ``data_source`` 只写真正填上的源，审计能区分"真值"与"代理"。
        """
        compression = compression_percentile(bars)
        deviation = deviation_percentile(bars)
        crowding = self._crowding_percentile()
        if compression is None and deviation is None and crowding is None:
            return None
        sources: list[str] = []
        if compression is not None:
            sources.append(FRAGILITY_SOURCE_BARS)
        if deviation is not None:
            sources.append(FRAGILITY_SOURCE_DEVIATION)
        if crowding is not None:
            sources.append(FRAGILITY_SOURCE_FUTURES)
        return FragilityInput(
            compression_percentile=compression,
            crowding_percentile=crowding,
            deviation_percentile=deviation,
            decay=self._decay(),
            data_source="+".join(sources),
        )

    def _crowding_percentile(self) -> float | None:
        """多空比历史的分位（拥挤度代理）；取不到或样本不足 → ``None``。"""
        try:
            history = _futures_client().long_short_history(self._params.symbol)
        except DataSourceError as exc:
            _LOGGER.warning("多空比历史不可用，L3.6 crowding 留空：%s", exc)
            return None
        return percentile_rank(history)

    def _decay(self) -> DecaySide:
        """L3.6 decay（卡 9-9）：近 ``DECAY_DAYS`` 日 top-trader 多空比（官方 metrics 归档）的方向。

        取不到任一天 → ``NONE``（不拿两天硬拼）；数据源不可达只告警不阻断。
        """
        today = self._clock().date()
        ratios: list[float] = []
        try:
            client = _metrics_client()
            for offset in range(DECAY_DAYS, 0, -1):
                day = today - timedelta(days=offset)
                points = client.fetch_day(self._params.symbol, day)
                if not points:
                    raise DataSourceError(f"metrics {day.isoformat()} 没有数据点")
                ratios.append(points[-1].top_trader_long_short_ratio)
        except DataSourceError as exc:
            _LOGGER.warning("metrics 归档不可用，L3.6 decay 留 NONE：%s", exc)
            return "NONE"
        return decay_side(ratios)

    def _zones(
        self, snapshot: MarketSnapshot, bars: tuple[PriceBar, ...]
    ) -> tuple[LiquidationZone, ...]:
        """L3 燃料来源开关：默认用快照里的热图，``volume_profile`` 才换代理。

        代理结果由 ``volume_profile`` 自报 ``source``/``quality``，
        并在日志里留痕——绝不让"成交换手量"看起来像"待爆仓的强平单"。
        """
        match self._params.fuel_source:
            case "volume_profile":
                return self._profile_zones(snapshot, bars)
            case _:
                return snapshot.zones

    def _profile_zones(
        self, snapshot: MarketSnapshot, bars: tuple[PriceBar, ...]
    ) -> tuple[LiquidationZone, ...]:
        zones = build_zones(
            bars,
            snapshot.price,
            bins=self._params.fuel_bins,
            lookback_bars=self._params.fuel_lookback_bars,
        )
        if not zones:
            _LOGGER.warning(
                "成交密集区不可用（K 线不足 %d 根或价格区间退化），L3 本轮燃料为空；"
                "不伪造清算区",
                self._params.fuel_bins,
            )
            return ()
        _LOGGER.info(
            "L3 燃料改用成交密集区代理（source=volume_profile, quality=MEDIUM）："
            "%d 个价格桶，非清算热图",
            len(zones),
        )
        return zones

    def _macro(self) -> MacroState | None:
        """宏观三序列：任一缺失只让该字段为 ``None``，不整体失败。"""
        if not _fred_key():
            _LOGGER.warning("缺少 %s，L0 宏观本轮不生效", FRED_API_KEY_ENV)
            return None
        client = _fred_client(self._market_transport())
        dxy = _series(client, DXY_SERIES, limit=BARS_BUFFER)
        us10y = _series(client, US10Y_SERIES, limit=1)
        real = _series(client, REAL_YIELD_SERIES, limit=1)
        if not dxy and not us10y and not real:
            return None
        return MacroState(
            dxy=dxy[-1] if dxy else None,
            us10y_yield=us10y[-1] if us10y else None,
            real_yield=real[-1] if real else None,
            dxy_change_pct=_change_pct(dxy),
        )


class BtcAdapter(CryptoAdapter):
    """BTC 适配器（参数默认值即 ``BTC_PARAMS``，其余行为全部继承）。"""

    constraints = BTC_CONSTRAINTS

    def __init__(
        self,
        params: InstrumentParams = BTC_PARAMS,
        *,
        api_key: str | None = None,
        transport: HttpTransport | None = None,
        clock: Callable[[], datetime] | None = None,
        source_factory: SourceFactory = CoinGlassSource,
    ) -> None:
        super().__init__(
            params,
            api_key=api_key,
            transport=transport,
            clock=clock,
            source_factory=source_factory,
        )


def _fred_key() -> str | None:
    """FRED key 只从环境变量读；缺失时 L0 降级为"未提供"，不报错。"""
    value = os.environ.get(FRED_API_KEY_ENV)
    return value or None


def _default_transport() -> HttpTransport:
    """未注入传输时用真实 httpx 传输（与其它数据源一致）。"""
    return HttpxTransport()


def _binance_client() -> BinanceClient:
    """K 线客户端工厂（测试在此打桩，避免真网络）。"""
    return BinanceClient()


def _futures_client() -> BinanceFuturesClient:
    """合约资金面客户端工厂（测试在此打桩，避免真网络）。"""
    return BinanceFuturesClient()


def _metrics_client() -> BinanceMetricsClient:
    """futures metrics 归档客户端工厂（卡 9-9；测试在此打桩，避免真网络）。"""
    return BinanceMetricsClient(HttpxTransport())


T = TypeVar("T")


def _attempt(call: Callable[[], T], label: str) -> T | None:
    """单个数据项取数：失败只让该项为 None 并告警，不整体失败。"""
    try:
        return call()
    except DataSourceError as exc:
        _LOGGER.warning("合约%s不可用，L4 该项留空：%s", label, exc)
        return None


def _fred_client(transport: HttpTransport) -> FredClient:
    """FRED 客户端工厂（测试在此打桩，避免真网络）。"""
    return FredClient(transport, api_key=_fred_key())


def _series(client: FredClient, series_id: str, *, limit: int) -> tuple[float, ...]:
    """单序列取数：失败只影响该字段，不阻断整体。"""
    try:
        return client.fetch_series(series_id, limit=limit, sort_order="desc")
    except DataSourceError as exc:
        _LOGGER.warning("宏观序列 %s 不可用：%s", series_id, exc)
        return ()


def _change_pct(values: tuple[float, ...]) -> float | None:
    """两点变化率（%）：不足两点或基期为 0 时返回 None，不编造 0。"""
    if len(values) < BARS_BUFFER or values[0] == 0.0:
        return None
    return (values[-1] / values[0] - 1.0) * PERCENT
