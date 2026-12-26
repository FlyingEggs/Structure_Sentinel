"""美股适配器：GEX（Call/Put Wall）+ ETF 流向（可选降级）+ 日线 bars → 标准 ``EngineInput``。

口径说明：
- GEX 只给「价位 → 名义额」，方向按墙的类型推断（Call Wall 在上、Put Wall 在下），
  与 ``LiquidationZone`` 的 ``side`` 语义一致：上方 = 空单区，下方 = 多单区；
- GEX 名义额是**结构强度**，不是实际清算金额，禁止跨档相加当成交额；
- GEX 没有「已消耗」概念，``consumed_ratio`` 统一置 0；
- **卡 8-11**：ETF 流向是可选辅助 —— 取不到/非法降级为 ``etf_flow=None``（不阻断）；
  日线 ``bars`` 按 东财 → 腾讯 → 新浪 auto 链取，全失败降级为 ``()``（L0.5/L6 不生效但不阻断）；
- 交易时段按美东（EST/EDT）判定：本仓不允许新增 ``tzdata`` 依赖，
  因此用美国夏令时规则（3 月第 2 个周日 ~ 11 月第 1 个周日）自行换算。
"""

from __future__ import annotations

import logging
import os
from collections.abc import Callable, Mapping
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, cast

from structure_sentinel.models.contracts import (
    CapitalFlow,
    DataQuality,
    EngineInput,
    EventWindow,
    FuelQuality,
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
    RATIO_MIN,
    FragilityInput,
    LiquidationZone,
    MarketSnapshot,
    ZoneSide,
)
from structure_sentinel.services.fragility_metrics import (
    compression_percentile,
    deviation_percentile,
)
from structure_sentinel.services.iv_history import record_and_percentile
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.calendar import (
    BACKFILL_DAYS,
    DEFAULT_LOOKAHEAD_DAYS,
    FredCalendar,
    opex_windows,
)
from structure_sentinel.services.sources.coinglass import utc_now
from structure_sentinel.services.sources.eastmoney_us import (
    EastmoneyUsClient,
    UsDailyRow,
)
from structure_sentinel.services.sources.etf_flow import EtfFlowClient
from structure_sentinel.services.sources.finra import FinraMirrorClient
from structure_sentinel.services.sources.fred import FredClient
from structure_sentinel.services.sources.gex import GexClient
from structure_sentinel.services.sources.http import (
    HttpTextTransport,
    HttpTransport,
    HttpValueTransport,
    HttpxTransport,
)
from structure_sentinel.services.sources.sina_us import SinaUsClient
from structure_sentinel.services.sources.tencent_us import (
    SUFFIX_BY_MARKET,
    TencentUsClient,
)
from structure_sentinel.services.thresholds import DEFAULT_THRESHOLDS

_LOGGER = logging.getLogger(__name__)
BARS_BUFFER = 2
MARKET_BY_EXCHANGE: dict[str, int] = {"NASDAQ": 105, "NYSE": 106, "AMEX": 107}
BARS_EMPTY = "返回空日线"
BARS_FAILURE = "日线多源失败："
# 与 ``adapters/btc.py`` 同值（卡 8-13 D5：不抽公共模块，避免改动 btc 与其打桩测试）
FRED_API_KEY_ENV = "FRED_API_KEY"
DXY_SERIES = "DTWEXBGS"
US10Y_SERIES = "DGS10"
REAL_YIELD_SERIES = "DFII10"
PERCENT = 100.0
FRAGILITY_SOURCE_BARS = "bars:bbw"
FRAGILITY_SOURCE_DEVIATION = "bars:deviation"
# 卡 8-15：IV 滚动历史落在本地（gitignore）；env 只覆盖目录（测试另用打桩）
IV_HISTORY_DIR_ENV = "IV_HISTORY_DIR"
IV_HISTORY_DIR = "data/history/iv"
IV_HISTORY_SUFFIX = ".jsonl"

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


DEFAULT_EXCHANGE = "NASDAQ"


def us_params(
    instrument: str, symbol: str, *, exchange: str = DEFAULT_EXCHANGE
) -> InstrumentParams:
    """美股参数模板（可被 ``data/instruments/<instrument>.json`` 覆盖）。

    卡 8-4：扫描脚本（`scripts/scan_us_market.py`）对「未登记的临时 symbol」复用同一份参数，
    保持与卡 4-5 的 4 个已登记品种完全一致的口径（与 8-2 公开 `spot_params` 同处理）。
    卡 9-36 阶段 B：``exchange`` 可按池内 ``market`` 码（105→NASDAQ / 106→NYSE / 107→AMEX）指定。
    """
    return InstrumentParams(
        instrument=instrument,
        asset_class="US_STOCK",
        symbol=symbol,
        exchange=exchange,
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


def gex_root(symbol: str) -> str:
    """CBOE 期权链的标的 root（卡 9-36 阶段 B）：``BRK_B`` → ``BRK.B``，其余原样。"""
    return symbol.replace("_", ".")


# 卡 9-36 阶段 B：池内 46 只美股（instrument, symbol, 交易所 = 池 JSON 的 market 码映射）
US_LISTED: tuple[tuple[str, str, str], ...] = (
    ("aapl", "AAPL", "NASDAQ"),
    ("goog", "GOOG", "NASDAQ"),
    ("amzn", "AMZN", "NASDAQ"),
    ("spcx", "SPCX", "NASDAQ"),
    ("ant", "ANT", "NASDAQ"),
    ("avgo", "AVGO", "NASDAQ"),
    ("meta", "META", "NASDAQ"),
    ("tsm", "TSM", "NYSE"),
    ("lly", "LLY", "NYSE"),
    ("brk_a", "BRK_A", "NYSE"),
    ("brk_b", "BRK_B", "NYSE"),
    ("wmt", "WMT", "NASDAQ"),
    ("skhy", "SKHY", "NASDAQ"),
    ("mu", "MU", "NASDAQ"),
    ("amd", "AMD", "NASDAQ"),
    ("jpm", "JPM", "NYSE"),
    ("v", "V", "NYSE"),
    ("xom", "XOM", "NYSE"),
    ("jnj", "JNJ", "NYSE"),
    ("ma", "MA", "NYSE"),
    ("asml", "ASML", "NASDAQ"),
    ("csco", "CSCO", "NASDAQ"),
    ("abbv", "ABBV", "NYSE"),
    ("pltr", "PLTR", "NASDAQ"),
    ("cost", "COST", "NASDAQ"),
    ("panw", "PANW", "NASDAQ"),
    ("cvx", "CVX", "NYSE"),
    ("pg", "PG", "NYSE"),
    ("ko", "KO", "NYSE"),
    ("orcl", "ORCL", "NYSE"),
    ("ge", "GE", "NYSE"),
    ("mrk", "MRK", "NYSE"),
    ("hd", "HD", "NYSE"),
    ("bac", "BAC", "NYSE"),
    ("intc", "INTC", "NASDAQ"),
    ("unh", "UNH", "NYSE"),
    ("anet", "ANET", "NYSE"),
    ("pm", "PM", "NYSE"),
    ("nvs", "NVS", "NYSE"),
    ("rtx", "RTX", "NYSE"),
    ("txn", "TXN", "NASDAQ"),
    ("shel", "SHEL", "NYSE"),
    ("azn", "AZN", "NYSE"),
    ("tmo", "TMO", "NYSE"),
    ("cat", "CAT", "NYSE"),
    ("ibm", "IBM", "NYSE"),
)


US_INSTRUMENTS: dict[str, InstrumentParams] = {
    "nvda": us_params("nvda", "NVDA"),
    "msft": us_params("msft", "MSFT"),
    "googl": us_params("googl", "GOOGL"),
    "tsla": us_params("tsla", "TSLA"),
    **{
        name: us_params(name, symbol, exchange=exchange)
        for name, symbol, exchange in US_LISTED
    },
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
        # api_key 仅为与其他适配器保持同一工厂签名，GEX/ETF/日线目前不需要鉴权
        self._params = params
        self._transport = transport
        self._clock = clock
        self._events = events

    @property
    def params(self) -> InstrumentParams:
        """本适配器负责的品种参数。"""
        return self._params

    def fetch_engine_input(self) -> EngineInput:
        """拉取 GEX/ETF/日线并装配引擎输入（含 bars 派生 fragility 与 FRED 宏观/事件）。"""
        transport = self._transport or HttpxTransport()
        gex = GexClient(transport).fetch(gex_root(self._params.symbol))
        etf_flow = self._etf_flow(transport)
        bars = self._bars(transport)
        price = _require_number(gex, "price", "gex")
        return EngineInput(
            market=MarketSnapshot(
                as_of=self._clock().isoformat(),
                price=price,
                zones=_zones_of(gex),
            ),
            capital=_capital_of(
                gex,
                etf_flow,
                self._iv_percentile(gex),
                *self._short_volume(transport),
            ),
            constraints=US_CONSTRAINTS,
            quality=DataQuality(
                sources=DATA_SOURCES, staleness_seconds=0.0, completeness=COMPLETE
            ),
            bars=bars,
            macro=self._macro(transport),
            events=self.event_windows(),
            fragility=self._fragility(bars),
        )

    def _etf_flow(self, transport: HttpTransport) -> float | None:
        """ETF 净流入（卡 8-11 可选降级）：任何 DataSourceError → ``None`` + warning。"""
        try:
            payload = EtfFlowClient(cast(HttpTextTransport, transport)).fetch(
                self._params.symbol
            )
            return _require_number(payload, "net_flow_usd", "etf")
        except DataSourceError as exc:
            _LOGGER.warning("ETF 流向不可用，capital.etf_flow 置 None：%s", exc)
            return None

    def _bars(self, transport: HttpTransport) -> tuple[PriceBar, ...]:
        """最近日线：条数 = max(bars_required, 2×确认根数)；三源全失败 → ``()``（不阻断）。"""
        needed = max(
            self._params.bars_required,
            BARS_BUFFER * DEFAULT_THRESHOLDS.bars_confirmation,
        )
        try:
            rows = self._fetch_daily_bars(transport, needed)
        except DataSourceError as exc:
            _LOGGER.warning("日线不可用，L0.5/L6 本轮不生效：%s", exc)
            return ()
        return tuple(
            PriceBar(close=row.close, volume=row.volume, high=row.high, low=row.low)
            for row in rows
        )

    def _fetch_daily_bars(
        self, transport: HttpTransport, needed: int
    ) -> tuple[UsDailyRow, ...]:
        """auto 链：东财 → 腾讯（仅 NASDAQ/NYSE）→ 新浪；未知 exchange 只走新浪。"""
        symbol = self._params.symbol
        market = MARKET_BY_EXCHANGE.get(self._params.exchange)
        candidates: list[tuple[str, Callable[[], tuple[UsDailyRow, ...]]]] = []
        if market is not None:
            candidates.append(
                (
                    "东财",
                    lambda: EastmoneyUsClient(transport).fetch_daily_bars(
                        symbol, market, needed, as_of=self._clock().date()
                    ),
                )
            )
            if market in SUFFIX_BY_MARKET:
                candidates.append(
                    (
                        "腾讯",
                        lambda: TencentUsClient(transport).fetch_daily_bars(
                            symbol, market, needed
                        ),
                    )
                )
        candidates.append(
            (
                "新浪",
                # 新浪原始响应是 JSON 数组 ⇒ 注入的 transport 需同时实现 get_json_value
                lambda: SinaUsClient(
                    cast(HttpValueTransport, transport)
                ).fetch_daily_bars(symbol, needed),
            )
        )
        errors: list[str] = []
        for label, fetch in candidates:
            try:
                rows = fetch()
            except DataSourceError as exc:
                errors.append(f"{label}={exc}")
                continue
            if rows:
                return rows
            errors.append(f"{label}={BARS_EMPTY}")
        raise DataSourceError(BARS_FAILURE + "; ".join(errors))

    def _macro(self, transport: HttpTransport) -> MacroState | None:
        """宏观三序列（卡 8-13）：缺 key 或全失败 → ``None``；单序列失败只让该字段 None。"""
        if _fred_key() is None:
            _LOGGER.warning("缺少 %s，L0 宏观本轮不生效", FRED_API_KEY_ENV)
            return None
        client = _fred_client(transport)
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

    def _fragility(self, bars: tuple[PriceBar, ...]) -> FragilityInput | None:
        """L3.6 输入（卡 8-13 / 9-8）：bars → BBW 压缩 + 偏离度分位；两者都算不出 → ``None``（不猜）。"""
        compression = compression_percentile(bars)
        deviation = deviation_percentile(bars)
        if compression is None and deviation is None:
            return None
        sources: list[str] = []
        if compression is not None:
            sources.append(FRAGILITY_SOURCE_BARS)
        if deviation is not None:
            sources.append(FRAGILITY_SOURCE_DEVIATION)
        return FragilityInput(
            compression_percentile=compression,
            deviation_percentile=deviation,
            data_source="+".join(sources),
        )

    def _iv_percentile(self, gex: Mapping[str, Any]) -> float | None:
        """IV 分位（卡 8-15）：CBOE ``iv30`` 记入滚动历史后取分位；缺数 / IO 失败 → ``None``。"""
        iv30 = gex.get("iv30")
        if isinstance(iv30, bool) or not isinstance(iv30, (int, float)):
            return None
        try:
            return record_and_percentile(
                _iv_history_path(self._params.symbol),
                day=self._clock().date().isoformat(),
                iv30=float(iv30),
            )
        except (OSError, ValueError) as exc:
            _LOGGER.warning("IV 滚动历史不可用，iv_percentile 置 None：%s", exc)
            return None

    def _short_volume(
        self, transport: HttpTransport
    ) -> tuple[float | None, str | None]:
        """FINRA 卖空量镜像（卡 8-16）：本 symbol 的卖空占比与交易日；缺 / 失败 → (None, None)。"""
        try:
            mirror = FinraMirrorClient(transport).fetch_latest()
        except DataSourceError as exc:
            _LOGGER.warning(
                "FINRA 卖空量镜像不可用，capital.short_volume_ratio 置 None：%s", exc
            )
            return None, None
        fact = mirror.symbols.get(self._params.symbol.upper())
        if fact is None:
            return None, None
        return fact.short_ratio, mirror.day

    def _calendar_windows(self) -> tuple[EventWindow, ...]:
        """FRED 日历 + OPEX（卡 8-13）：缺 key 或日历失败 → 只保留 OPEX 纯算法窗口。"""
        now = self._clock()
        start = now - timedelta(days=BACKFILL_DAYS)
        end = now + timedelta(days=DEFAULT_LOOKAHEAD_DAYS)
        if _fred_key() is None:
            _LOGGER.warning(
                "缺少 %s，L10 事件日历只保留 OPEX 算法窗口", FRED_API_KEY_ENV
            )
            return opex_windows(start.date(), end.date())
        transport = self._transport or HttpxTransport()
        try:
            calendar = FredCalendar(_fred_client(transport))
            return calendar.event_windows(now)
        except (DataSourceError, SnapshotValidationError) as exc:
            _LOGGER.warning("事件日历不可用，L10 回退为仅 OPEX 窗口：%s", exc)
            return opex_windows(start.date(), end.date())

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
        """事件日历：注入非空时完全以注入为准；否则 FRED 日历 + OPEX（卡 8-13）。"""
        if self._events:
            return self._events
        return self._calendar_windows()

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


def _zones_of(gex: Mapping[str, Any]) -> tuple[LiquidationZone, ...]:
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


def _capital_of(
    gex: Mapping[str, Any],
    etf_flow: float | None,
    iv_percentile: float | None = None,
    short_volume_ratio: float | None = None,
    short_volume_date: str | None = None,
) -> CapitalFlow:
    """资金字段来自 GEX（Put/Call + Gamma flip）、ETF 净流入、IV 分位与 FINRA 卖空占比（卡 8-15/8-16）。

    ``iv_percentile`` 由本地滚动历史自算（卡 8-15）；``short_volume_ratio/date`` 来自 FINRA 镜像（卡 8-16）；
    ``net_buy_ratio`` / ``volume_change_pct`` 真源不提供 ⇒ 保持 dataclass 默认 ``None``。
    """
    return CapitalFlow(
        etf_flow=etf_flow,
        put_call_ratio=_optional_number(gex, "put_call_ratio", "gex"),
        gex_flip_level=_optional_number(gex, "gamma_flip", "gex"),
        iv_percentile=iv_percentile,
        short_volume_ratio=short_volume_ratio,
        short_volume_date=short_volume_date,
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


def _fred_key() -> str | None:
    """FRED key 只从环境变量读；缺失时 L0/L10 降级，不报错（测试在此打桩）。"""
    value = os.environ.get(FRED_API_KEY_ENV)
    return value or None


def _iv_history_path(symbol: str) -> Path:
    """IV 滚动历史路径（卡 8-15）：``IV_HISTORY_DIR`` 可覆盖目录；测试在此打桩。"""
    return Path(os.environ.get(IV_HISTORY_DIR_ENV, IV_HISTORY_DIR)) / (
        f"{symbol.upper()}{IV_HISTORY_SUFFIX}"
    )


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
