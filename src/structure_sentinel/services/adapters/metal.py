"""金属适配器（黄金/白银）：报价 + CFTC 净多 + ETF 流向 → 标准 ``EngineInput``。

口径（写死在这里，避免与美股/加密的口径混用）：
- 价位来自**报价**（``high``/``low``），强度来自 **CFTC 净多变化**：
  净多增加 → 上方出现"多头获利/止损抛压"（``side="long"``，来源 ``cftc_net_long``）；
  净空增加 → 下方出现"空头回补推力"（``side="short"``，来源 ``cftc_net_long``）；
  名义额 = |变化手数| × 合约规模（黄金 100 盎司/手）× 最新价。
- 报价源（**卡 9-47**）：金先走 **Binance 现货**（``PAXGUSDT`` / ``XAUTUSDT``，1 代币 = 1 金衡盎司，
  与 ``XAUUSD`` 同量纲），全挂才降级到原 ``ExchangeClient`` 三级源（东财 → 新浪，卡 9-43/9-46）；
  银（``xag``）用户未拍板 ⇒ 表里不配，**只走原三级源**（现状不变，D4）。
  熔断/退避复用 ``exchange`` 的同一份 ``_SOURCE_HEALTH`` 与 ``BACKOFF_S``（卡 9-46，D3 不放宽）。
- 时段：伦敦/纽约 07:00–21:00 UTC；闭市 ``is_open=False``。
- 约束：``leverage_cap=2.0``、``t_plus=0``、``compliance=FREE``；规格以 ``METAL_CONTRACT_SPECS``
  为准（报价若自带 ``rules`` 段则以它为准），缺表即显式报错（不猜数字）。
"""

from __future__ import annotations

import logging
import os
import time
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timedelta, timezone
from typing import Any, cast

from structure_sentinel.models.contracts import (
    CapitalFlow,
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
    FragilityInput,
    LiquidationZone,
    MarketSnapshot,
)
from structure_sentinel.services.adapters.parsing import (
    as_mapping,
    optional_number,
    require_number,
    seat_zone,
)
from structure_sentinel.services.fragility_metrics import (
    compression_percentile,
    deviation_percentile,
)
from structure_sentinel.services.session_rules import in_trading_hours
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources import exchange as exchange_source
from structure_sentinel.services.sources.binance import ACCEPT_JSON as BINANCE_HEADERS
from structure_sentinel.services.sources.binance import (
    DEFAULT_BASE_URL as BINANCE_BASE_URL,
)
from structure_sentinel.services.sources.binance import (
    KLINES_PATH as BINANCE_KLINES_PATH,
)
from structure_sentinel.services.sources.calendar import (
    BACKFILL_DAYS,
    DEFAULT_LOOKAHEAD_DAYS,
    FredCalendar,
    opex_windows,
)
from structure_sentinel.services.sources.cftc import CftcClient
from structure_sentinel.services.sources.coinglass import utc_now
from structure_sentinel.services.sources.etf_flow import EtfFlowClient
from structure_sentinel.services.sources.exchange import (
    BREAKER_SKIPPED,
    ExchangeClient,
    breaker_available,
    pauses,
    record_source_failure,
    record_source_success,
)
from structure_sentinel.services.sources.fred import FredClient
from structure_sentinel.services.sources.http import (
    HttpTextTransport,
    HttpTransport,
    HttpValueTransport,
    HttpxTransport,
)
from structure_sentinel.services.sources.sina_futures import SinaFuturesClient
from structure_sentinel.services.sources.yahoo import YahooChartClient
from structure_sentinel.services.thresholds import DEFAULT_THRESHOLDS

SESSION_HOURS: tuple[tuple[str, str], ...] = (("07:00", "21:00"),)
SESSION_LABEL = "LONDON_NY"
CONTRACT_SIZE_OZ = 100.0
LEVERAGE_CAP = 2.0
CACHE_TTL_S = 30.0
ATTEMPTS = 3
DATA_SOURCES = ("exchange", "cftc", "etf_flow")
ETF_SOURCE = "etf_flow"
ZONE_SOURCE = "cftc_net_long"
WHERE = "metal"
_LOGGER = logging.getLogger(__name__)
# —— 卡 9-56：五层输入（macro / bars / events / fragility），口径与美股 8-13 逐字一致 ——
BARS_BUFFER = 2
DXY_SERIES = "DTWEXBGS"
US10Y_SERIES = "DGS10"
REAL_YIELD_SERIES = "DFII10"
PERCENT = 100.0
FRAGILITY_SOURCE_BARS = "bars:bbw"
FRAGILITY_SOURCE_DEVIATION = "bars:deviation"
# 卡 9-47：行情来源诚实标注（行 notes 的键名，与商品 9-46 同一先例）
BARS_SOURCE_NOTE = "bars_source"

# —— 卡 9-47：报价源 ——
BINANCE_INTERVAL = "1d"
BINANCE_LAST_ROWS = "1"
BINANCE_SOURCE_PREFIX = "binance"
SOURCE_SEPARATOR = ":"
BINANCE_ROW_ARITY = 6
# Binance klines 行序由官方文档固定：`[开盘时间(ms), 开, 高, 低, 收, 量, …]`
BINANCE_TIME_INDEX = 0
BINANCE_OPEN_INDEX = 1
BINANCE_HIGH_INDEX = 2
BINANCE_LOW_INDEX = 3
BINANCE_CLOSE_INDEX = 4
BINANCE_VOLUME_INDEX = 5
MS_PER_SECOND = 1000.0
# —— 卡 9-48：银（B）/ 原油 需要的取数常量 ——
SINA_LAST_ROWS = 1
FRED_LAST = 1
FRED_API_KEY_ENV = "FRED_API_KEY"
# 金：Binance 现货代币（1 代币 = 1 金衡盎司，与 XAUUSD 同量纲，D1）。
METAL_QUOTE_SYMBOLS: dict[str, tuple[str, ...]] = {
    "gold": ("PAXGUSDT", "XAUTUSDT"),
}
# —— 卡 9-48：其余外盘报价源（都只给「最近一根日线」） ——
# 银 = B（用户 2026-12-25 拍板）：上期所沪银 `AG0`（元/千克）× FRED `DEXCHUS`（CNY/USD）→ 美元/金衡盎司
SINA_QUOTE_SYMBOLS: dict[str, str] = {"xag": "AG"}
FX_SERIES = "DEXCHUS"
KG_IN_TROY_OUNCES = 32.15074656862798
SINA_SILVER_SOURCE = "sina:AG0+fred:DEXCHUS"
# 原油 = D7（并入）：Yahoo `CL=F`（WTI 连续）日线；CFTC 用 `CL`、ETF 用 `USO`
YAHOO_QUOTE_SYMBOLS: dict[str, str] = {"crude_oil": "CL=F"}
# 卡 9-47 D1：金属/外盘期货合约规格静态表（与商品 CONTRACT_SPECS 同形）——
# `tick_size` = 最小变动价位（美元/金衡盎司 或 美元/桶）、`min_order_size` = 最小下单量（手）。
# 数值取自 CME 合约表；2026-12-25 复核时 cmegroup.com / barchart 在本机均超时/反爬
# （见卡 9-47 §7 遗留），故沿用规则手册原文，等可达环境复核。
METAL_CONTRACT_SPECS: dict[str, dict[str, float]] = {
    "gold": {
        "tick_size": 0.1,
        "min_order_size": 1.0,
    },  # COMEX GC：0.10 美元/盎司；1 手 = 100 盎司
    "xag": {
        "tick_size": 0.005,
        "min_order_size": 1.0,
    },  # COMEX SI：0.005 美元/盎司；1 手 = 5000 盎司
    "crude_oil": {
        "tick_size": 0.01,
        "min_order_size": 1.0,
    },  # NYMEX CL：0.01 美元/桶；1 手 = 1000 桶
}
# 卡 9-48：每手合约规模（**只用于 L3 燃料名义额**：|CFTC 净多变化(手)| × 每手规模 × 价格）。
# 修正：银此前误用黄金的 100 盎司 ⇒ 改回 COMEX SI 的 5000 盎司；原油按 NYMEX CL 的 1000 桶。
CONTRACT_SIZES: dict[str, float] = {
    "gold": CONTRACT_SIZE_OZ,
    "xag": 5000.0,
    "crude_oil": 1000.0,
}

CFTC_SYMBOLS: dict[str, str] = {"gold": "GC", "xag": "SI", "crude_oil": "CL"}
# 卡 9-48 D7 修订：ETF 腿只配「真源数据集里真有」的 ticker。
# 真网实测（2026-12-25）：`etf_flows.csv` 共 51 只 ticker，有 GLD / SLV，**没有** USO / DBO / BNO
# （最接近的 XLE 是能源股 ETF，不是原油流向）⇒ 原油这条腿留空（不猜），完整度如实 2/3。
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


def _crude_params() -> InstrumentParams:
    """原油参数模板（卡 9-48 D7：外盘口径；可被 ``data/instruments/crude_oil.json`` 覆盖）。

    ``asset_class`` 沿用 ``COMMODITY``：锚点表/缺数据口径都按 COMMODITY 走；
    行情与资金面**仍走外盘源**（Yahoo ``CL=F`` + CFTC ``CL`` + ETF ``USO``），不碰国内商品链路。
    """
    return InstrumentParams(
        instrument="crude_oil",
        asset_class="COMMODITY",
        symbol="WTIUSD",
        exchange="NYMEX",
        timeframe="SWING",
        max_leverage=LEVERAGE_CAP,
        max_risk_per_trade_pct=0.02,
        max_position_pct=0.10,
        stop_distance_pct=0.02,
        time_stop_days=10,
        anchor_symbols=("DXY",),
        blackout_events=("OPEC", "EIA"),
        fuel_min_strength=2.1e8,
    )


# 卡 9-48 D7：原油并入（用户 2026-12-25「金银 + 原油 + 国内商品 + 币圈」）
CRUDE_INSTRUMENTS: dict[str, InstrumentParams] = {"crude_oil": _crude_params()}


class MetalAdapter:
    """黄金/白银适配器：三个数据源都可注入，测试不发真实请求。"""

    def __init__(  # noqa: PLR0913  # reason: 公开构造器：既有 4 个注入点 + 卡 9-47 的熔断时钟/睡眠注入点（与 ExchangeClient 同形）
        self,
        params: InstrumentParams,
        *,
        api_key: str | None = None,
        transport: HttpTransport | None = None,
        clock: Callable[[], datetime] = utc_now,
        events: tuple[EventWindow, ...] = (),
        monotonic: Callable[[], float] = time.monotonic,
        sleeper: Callable[[float], None] | None = None,
    ) -> None:
        # api_key 仅为与其他适配器保持同一工厂签名（交易所/CFTC/ETF 端点不鉴权）
        self._params = params
        self._transport = transport
        self._clock = clock
        self._events = events
        self._monotonic = monotonic
        self._sleeper = sleeper
        self._source: str | None = None

    @property
    def params(self) -> InstrumentParams:
        """本适配器负责的品种参数。"""
        return self._params

    def fetch_engine_input(self) -> EngineInput:
        """取三个数据源 + 五层输入（bars/macro/events/fragility，卡 9-56）并翻译成引擎输入。"""
        transport = self._transport or HttpxTransport()
        quote = self._quote(transport)
        cftc = CftcClient(
            cast(HttpValueTransport, transport),
            attempts=ATTEMPTS,
            cache_ttl_s=CACHE_TTL_S,
        ).fetch(_symbol_of(CFTC_SYMBOLS, self._params.instrument, "cftc_symbol"))
        etf = self._etf(transport)
        bars = self._bars(transport)
        price = require_number(quote, "last", "exchange")
        return EngineInput(
            market=MarketSnapshot(
                as_of=self._clock().isoformat(),
                price=price,
                zones=_zones(
                    quote=quote,
                    cftc=cftc,
                    price=price,
                    instrument=self._params.instrument,
                ),
            ),
            capital=_capital(quote=quote, cftc=cftc, etf=etf),
            constraints=_constraints(self._params.instrument, quote),
            quality=_quality(
                quote=quote,
                cftc=cftc,
                etf=etf,
                instrument=self._params.instrument,
            ),
            bars=bars,
            macro=self._macro(transport),
            events=self.event_windows(),
            fragility=self._fragility(bars),
        )

    def bars_needed(self) -> int:
        """本轮需要的日线根数（与美股 8-13 同一公式：``max(bars_required, 2×确认根数)``）。"""
        return max(
            self._params.bars_required,
            BARS_BUFFER * DEFAULT_THRESHOLDS.bars_confirmation,
        )

    def _bars(self, transport: HttpTransport) -> tuple[PriceBar, ...]:
        """日线（L0.5/L6 输入）：取不到 → ``()`` + warning（不阻断，与美股 8-11 同口径）。"""
        try:
            return self._daily_bars(transport, self.bars_needed())
        except DataSourceError as exc:
            _LOGGER.warning("日线不可用，L0.5/L6 本轮不生效：%s", exc)
            return ()

    def _daily_bars(
        self, transport: HttpTransport, needed: int
    ) -> tuple[PriceBar, ...]:
        """按品种分流取日线（D2：不跨品种兜底，各源失败就是失败）。"""
        instrument = self._params.instrument
        tokens = METAL_QUOTE_SYMBOLS.get(instrument, ())
        if tokens:
            return self._binance_bars(transport, tokens, needed)
        silver = SINA_QUOTE_SYMBOLS.get(instrument)
        if silver is not None:
            rows = SinaFuturesClient(
                cast(HttpTextTransport, transport), attempts=ATTEMPTS
            ).fetch_daily_bars(silver, needed)
            if not rows:
                raise DataSourceError(f"{WHERE}.{silver} 沪银日线为空")
            return tuple(_price_bar(row) for row in rows)
        yahoo = YAHOO_QUOTE_SYMBOLS.get(instrument)
        if yahoo is not None:
            yahoo_rows = YahooChartClient(
                transport, attempts=ATTEMPTS
            ).fetch_daily_bars(yahoo, needed)
            return tuple(_price_bar(row) for row in yahoo_rows)
        raise DataSourceError(f"{WHERE}.bars 未配置日线源：{instrument}")

    def _binance_bars(
        self, transport: HttpTransport, tokens: tuple[str, ...], needed: int
    ) -> tuple[PriceBar, ...]:
        """Binance 现货日线（金）：与 9-47 报价同一顺序，``limit=needed`` 一次取够。"""
        errors: list[str] = []
        for token in tokens:
            payload, error = self._binance_payload(
                cast(HttpValueTransport, transport), token, limit=str(needed)
            )
            if error is not None:
                errors.append(f"{_binance_source(token)}: {error}")
                continue
            return _bars_from_klines(payload, token=token)
        raise DataSourceError(f"{WHERE}.bars 全部日线源失败（{' / '.join(errors)}）")

    def _macro(self, transport: HttpTransport) -> MacroState | None:
        """L0 宏观（D1：与美股 8-13 同口径）；缺 key 或三序列全失败 → ``None``。"""
        key = _fred_key()
        if key is None:
            _LOGGER.warning("缺少 %s，L0 宏观本轮不生效", FRED_API_KEY_ENV)
            return None
        client = FredClient(transport, api_key=key, attempts=ATTEMPTS)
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
        """L3.6 输入（D4）：bars → BBW 压缩 + 偏离度分位；两者都算不出 → ``None``。"""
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

    def _calendar_windows(self) -> tuple[EventWindow, ...]:
        """FRED 日历 + OPEX（D3）；缺 key / 取不到 → 只保留 OPEX 纯算法窗口。"""
        now = self._clock()
        start = now - timedelta(days=BACKFILL_DAYS)
        end = now + timedelta(days=DEFAULT_LOOKAHEAD_DAYS)
        key = _fred_key()
        if key is None:
            _LOGGER.warning(
                "缺少 %s，L10 事件日历只保留 OPEX 算法窗口", FRED_API_KEY_ENV
            )
            return opex_windows(start.date(), end.date())
        transport = self._transport or HttpxTransport()
        try:
            calendar = FredCalendar(
                FredClient(transport, api_key=key, attempts=ATTEMPTS)
            )
            return calendar.event_windows(now)
        except (DataSourceError, SnapshotValidationError) as exc:
            _LOGGER.warning("事件日历不可用，L10 回退为仅 OPEX 窗口：%s", exc)
            return opex_windows(start.date(), end.date())

    def _etf(self, transport: HttpTransport) -> Mapping[str, Any]:
        """ETF 流向（卡 9-48 D6）。未配置 ETF 代码的品种（原油，D7 修订）→ 空段，不猜。"""
        symbol = ETF_SYMBOLS.get(self._params.instrument)
        if symbol is None:
            return {}
        return EtfFlowClient(
            cast(HttpTextTransport, transport),
            attempts=ATTEMPTS,
            cache_ttl_s=CACHE_TTL_S,
        ).fetch(symbol)

    def notes(self) -> tuple[str, ...]:
        """数据源诚实标注（卡 9-47 D2）：本轮报价用了哪个源 → ``bars_source=<source>``。

        只有真取到过报价才报（取不到时返回空，不假装有来源），与商品 9-46 同形。
        """
        if self._source is None:
            return ()
        return (f"{BARS_SOURCE_NOTE}={self._source}",)

    def _quote(self, transport: HttpTransport) -> Mapping[str, Any]:
        """取报价：金走 Binance 现货（9-47）→ 银走沪银×汇率、原油走 Yahoo（9-48）→ 原 exchange 三级兜底。"""
        failures: list[str] = []
        for token in METAL_QUOTE_SYMBOLS.get(self._params.instrument, ()):
            quote, failure = self._binance_attempt(transport, token)
            if quote is not None:
                return self._remember({**quote, "source": _binance_source(token)})
            failures.append(f"{_binance_source(token)}: {failure}")
        local_quote, local_failure = self._local_quote(transport)
        if local_quote is not None:
            return self._remember(local_quote)
        if local_failure is not None:
            failures.append(local_failure)
        try:
            return self._remember(self._exchange_quote(transport))
        except DataSourceError as exc:
            if not failures:
                raise  # 没有任何候选源（未配置）→ 保持 9-46 原文案，一字不改
            raise DataSourceError(
                f"{WHERE} 全部行情源失败（{' / '.join([*failures, str(exc)])}）"
            ) from exc

    def _local_quote(
        self, transport: HttpTransport
    ) -> tuple[Mapping[str, Any] | None, str | None]:
        """卡 9-48：银（沪银 AG0 × 汇率）/ 原油（Yahoo）报价；没配置的品种 → ``(None, None)``。"""
        instrument = self._params.instrument
        silver = SINA_QUOTE_SYMBOLS.get(instrument)
        if silver is not None:
            return self._silver_quote(transport, silver)
        yahoo = YAHOO_QUOTE_SYMBOLS.get(instrument)
        if yahoo is not None:
            return self._yahoo_quote(transport, yahoo)
        return None, None

    def _silver_quote(
        self, transport: HttpTransport, code: str
    ) -> tuple[Mapping[str, Any] | None, str | None]:
        """沪银（元/千克）× FRED ``DEXCHUS``（CNY/USD）→ 美元/金衡盎司（与 XAGUSD 同量纲，D5）。"""
        try:
            rows = SinaFuturesClient(
                cast(HttpTextTransport, transport), attempts=ATTEMPTS
            ).fetch_daily_bars(code, SINA_LAST_ROWS)
            if not rows:
                raise DataSourceError(f"{WHERE}.{code} 沪银日线为空")
            rate = _usd_cny(transport)
            bar = rows[-1]
            return (
                {
                    "name": code,
                    "trade_date": bar.date,
                    "open": bar.open / KG_IN_TROY_OUNCES / rate,
                    "last": bar.close / KG_IN_TROY_OUNCES / rate,
                    "high": bar.high / KG_IN_TROY_OUNCES / rate,
                    "low": bar.low / KG_IN_TROY_OUNCES / rate,
                    "volume": bar.volume,
                    "source": SINA_SILVER_SOURCE,
                },
                None,
            )
        except DataSourceError as exc:
            return None, f"{SINA_SILVER_SOURCE}: {exc}"

    def _yahoo_quote(
        self, transport: HttpTransport, symbol: str
    ) -> tuple[Mapping[str, Any] | None, str | None]:
        """Yahoo 日线（WTI ``CL=F``，D7）：返回与 metal 同形报价（``source=yahoo:<symbol>``）。"""
        try:
            quote = YahooChartClient(transport, attempts=ATTEMPTS).fetch(symbol)
        except DataSourceError as exc:
            return None, f"yahoo:{symbol}: {exc}"
        return dict(quote), None

    def _exchange_quote(self, transport: HttpTransport) -> Mapping[str, Any]:
        """原口径（卡 9-43/9-46）：东财三级源；`source` 由 `ExchangeClient` 标注。"""
        return ExchangeClient(
            transport, attempts=ATTEMPTS, cache_ttl_s=CACHE_TTL_S
        ).fetch(self._params.symbol)

    def _remember(self, quote: Mapping[str, Any]) -> Mapping[str, Any]:
        """记下本轮真正用了哪个源（D2），供 ``notes()`` 如实报出。"""
        source = quote.get("source")
        self._source = source if isinstance(source, str) and source else None
        return quote

    def _binance_attempt(
        self, transport: HttpTransport, token: str
    ) -> tuple[Mapping[str, Any] | None, str | None]:
        """一级 Binance 现货源：熔断中跳过 → 传输错退避重试 → 记健康（D3 复用 9-46）。"""
        name = _binance_source(token)
        if not breaker_available(name, self._monotonic()):
            return None, BREAKER_SKIPPED
        quote, error = self._binance_quote(transport, token)
        if error is None:
            record_source_success(name)
            return quote, None
        record_source_failure(name, self._monotonic())
        return None, str(error)

    def _binance_quote(
        self, transport: HttpTransport, token: str
    ) -> tuple[Mapping[str, Any] | None, DataSourceError | None]:
        """Binance 现货日线：传输层（限流/断连）退避重试；结构错不重试（沿用 9-46 D2）。"""
        if not hasattr(transport, "get_json_value"):
            return None, DataSourceError(f"{WHERE}.binance 传输不支持 get_json_value")
        payload, error = self._binance_payload(
            cast(HttpValueTransport, transport), token
        )
        if error is not None:
            return None, error
        try:
            return _quote_from_klines(payload, token=token), None
        except DataSourceError as exc:
            return None, exc

    def _binance_payload(
        self,
        transport: HttpValueTransport,
        token: str,
        *,
        limit: str = BINANCE_LAST_ROWS,
    ) -> tuple[Any, DataSourceError | None]:
        """总尝试 ``ATTEMPTS`` 次；重试前按 9-46 的 ``BACKOFF_S`` 退避（刻度只有一处）。"""
        payload, error = self._binance_get(transport, token, limit=limit)
        for wait in pauses(ATTEMPTS):
            if error is None:
                break
            self._sleep(wait)
            payload, error = self._binance_get(transport, token, limit=limit)
        return payload, error

    def _binance_get(
        self, transport: HttpValueTransport, token: str, *, limit: str
    ) -> tuple[Any, DataSourceError | None]:
        """打传输层：失败（限流/断连/状态码）返回错误交给重试；解析错不经过这里。"""
        try:
            return (
                transport.get_json_value(
                    f"{BINANCE_BASE_URL}{BINANCE_KLINES_PATH}",
                    params={
                        "symbol": token,
                        "interval": BINANCE_INTERVAL,
                        "limit": limit,
                    },
                    headers=dict(BINANCE_HEADERS),
                ),
                None,
            )
        except DataSourceError as exc:
            return None, exc

    def _sleep(self, wait: float) -> None:
        """退避等待：默认取 ``exchange.DEFAULT_SLEEPER``（与 9-46 同一处可静音，单测不真睡）。"""
        sleeper = self._sleeper or exchange_source.DEFAULT_SLEEPER
        sleeper(wait)

    def session_state(self, now: datetime) -> SessionState:
        """伦敦/纽约时段可交易；其余时间闭市。"""
        return SessionState(
            is_open=in_trading_hours(now, SESSION_HOURS), label=SESSION_LABEL
        )

    def event_windows(self) -> tuple[EventWindow, ...]:
        """事件日历（D3）：注入非空时以注入为准；否则 FRED 日历 + OPEX（卡 9-56）。"""
        if self._events:
            return self._events
        return self._calendar_windows()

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


def _fred_key() -> str | None:
    """FRED key 只从环境变量读；缺失时银的汇率取不到 → 该源失败（三态/报价如实降级）。"""
    value = os.environ.get(FRED_API_KEY_ENV)
    return value or None


def _series(client: FredClient, series_id: str, *, limit: int) -> tuple[float, ...]:
    """单序列取数：失败只影响该字段，不阻断整体（与美股 8-13 同款）。"""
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


def _price_bar(
    row: Any,
) -> PriceBar:  # reason: 同时吃 SinaFutures 行与 YahooBar（同四字段）
    """日线行 → ``PriceBar``（两个源的行都只带 close/volume/high/low）。"""
    return PriceBar(close=row.close, volume=row.volume, high=row.high, low=row.low)


def _bars_from_klines(payload: object, *, token: str) -> tuple[PriceBar, ...]:
    """Binance 日线数组 → ``PriceBar`` 元组（升序）；行序 ``[时间, 开, 高, 低, 收, 量]``（9-47 D1）。"""
    if not isinstance(payload, Sequence) or isinstance(payload, (str, bytes)):
        raise DataSourceError(f"{WHERE}.binance 必须是数组：{token}")
    if not payload:
        raise DataSourceError(f"{WHERE}.binance 为空数组：{token}")
    bars: list[PriceBar] = []
    for row in payload:
        if (
            not isinstance(row, Sequence)
            or isinstance(row, (str, bytes))
            or len(row) < BINANCE_ROW_ARITY
        ):
            raise DataSourceError(f"{WHERE}.binance 行字段不足：{row!r}")
        bars.append(
            PriceBar(
                close=_quote_number(row[BINANCE_CLOSE_INDEX]),
                volume=_quote_number(row[BINANCE_VOLUME_INDEX]),
                high=_quote_number(row[BINANCE_HIGH_INDEX]),
                low=_quote_number(row[BINANCE_LOW_INDEX]),
            )
        )
    return tuple(bars)


def _usd_cny(transport: HttpTransport) -> float:
    """FRED ``DEXCHUS``（CNY per USD，日频）最新值；空/非正 → ``DataSourceError``（不猜汇率）。"""
    values = FredClient(transport, api_key=_fred_key(), attempts=ATTEMPTS).fetch_series(
        FX_SERIES, limit=FRED_LAST, sort_order="desc"
    )
    if not values:
        raise DataSourceError(f"{WHERE}.fx {FX_SERIES} 为空")
    rate = values[-1]
    if rate <= 0.0:
        raise DataSourceError(f"{WHERE}.fx {FX_SERIES} 非正：{rate}")
    return rate


def _binance_source(token: str) -> str:
    """Binance 现货源的诚实标签：``binance:PAXGUSDT``（D2：一眼分清代币 vs 期货）。"""
    return f"{BINANCE_SOURCE_PREFIX}{SOURCE_SEPARATOR}{token}"


def _quote_from_klines(payload: object, *, token: str) -> Mapping[str, Any]:
    """Binance 现货日线数组（``limit=1``）→ 与 exchange 同形报价（卡 9-47）。

    行序由官方文档固定：``[开盘时间(ms), 开, 高, 低, 收, 量, …]``——**不是**东财的
    「日期, 开, 收, 高, 低, 量」（9-43 D1）；把高/收弄反会让清算区价位错位。
    """
    if not isinstance(payload, Sequence) or isinstance(payload, (str, bytes)):
        raise DataSourceError(f"{WHERE}.binance 必须是数组：{token}")
    if not payload:
        raise DataSourceError(f"{WHERE}.binance 为空数组：{token}")
    row = payload[-1]
    if (
        not isinstance(row, Sequence)
        or isinstance(row, (str, bytes))
        or len(row) < BINANCE_ROW_ARITY
    ):
        raise DataSourceError(f"{WHERE}.binance 行字段不足：{row!r}")
    return {
        "name": token,
        "trade_date": _trade_date(row[BINANCE_TIME_INDEX], token),
        "open": _quote_number(row[BINANCE_OPEN_INDEX]),
        "last": _quote_number(row[BINANCE_CLOSE_INDEX]),
        "high": _quote_number(row[BINANCE_HIGH_INDEX]),
        "low": _quote_number(row[BINANCE_LOW_INDEX]),
        "volume": _quote_number(row[BINANCE_VOLUME_INDEX]),
    }


def _quote_number(value: object) -> float:
    """Binance 把数值写成字符串；非数值一律报错（**禁止填 0** 冒充报价）。"""
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise DataSourceError(f"{WHERE}.binance 数值非法：{value!r}")
    try:
        return float(value)
    except ValueError as exc:
        raise DataSourceError(f"{WHERE}.binance 数值非法：{value!r}") from exc


def _trade_date(value: object, token: str) -> str:
    """开盘时间（毫秒）→ ``YYYY-MM-DD``（UTC 日线口径）；非数值/负数一律报错。"""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        raise DataSourceError(f"{WHERE}.binance 开盘时间非法：{value!r}（{token}）")
    return (
        datetime.fromtimestamp(value / MS_PER_SECOND, tz=timezone.utc)
        .date()
        .isoformat()
    )


def _contract_size(instrument: str) -> float:
    """每手合约规模（卡 9-48 表）：未登记 → 结构化报错（不猜规模）。"""
    size = CONTRACT_SIZES.get(instrument)
    if size is None:
        raise SnapshotValidationError(
            f"{WHERE}.contract_size", f"品种 {instrument} 没有配置每手规模"
        )
    return size


def _zones(
    *, quote: Mapping[str, Any], cftc: Mapping[str, Any], price: float, instrument: str
) -> tuple[LiquidationZone, ...]:
    """净多变化决定方向：净多 → 上方抛压；净空 → 下方回补（名义额按每手规模表算）。"""
    change = require_number(cftc, "net_long_change", "cftc")
    notional = abs(change) * _contract_size(instrument) * price
    if notional <= 0.0:
        return ()
    share = optional_number(cftc, "top_share", "cftc")
    is_long = change > 0
    level = (
        require_number(quote, "high", "exchange")
        if is_long
        else require_number(quote, "low", "exchange")
    )
    return (
        seat_zone(
            price=level,
            notional_usd=notional,
            side="long" if is_long else "short",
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


def _constraints(instrument: str, quote: Mapping[str, Any]) -> TradingConstraints:
    """交易约束：规格取 ``METAL_CONTRACT_SPECS``（卡 9-47 D1）或报价自带的 ``rules`` 段。

    真实报价（Binance 现货 / 东财日线）**没有** `rules` 段 ⇒ 走静态表；探测源 fixture 带 `rules`
    ⇒ 以它为准（旧口径不变）。两处都没有就显式报错 —— 绝不填默认值。
    """
    rules = _rules(instrument, quote)
    return TradingConstraints(
        trading_hours=SESSION_HOURS,
        price_limit_pct=optional_number(rules, "price_limit_pct", "exchange.rules"),
        margin_ratio=optional_number(rules, "margin_ratio", "exchange.rules"),
        leverage_cap=LEVERAGE_CAP,
        min_order_size=require_number(rules, "min_order_size", "exchange.rules"),
        tick_size=require_number(rules, "tick_size", "exchange.rules"),
        next_rollover_date=_text_or_none(rules, "next_rollover_date"),
    )


def _rules(instrument: str, quote: Mapping[str, Any]) -> Mapping[str, Any]:
    """规则段：报价带 `rules` 键 ⇒ 它说了算（且必须是 JSON 对象，9-43 旧口径）；否则查静态表。"""
    if "rules" in quote:
        return as_mapping(quote["rules"], "exchange.rules")
    return METAL_CONTRACT_SPECS.get(instrument, {})


def _sources_for(instrument: str) -> tuple[str, ...]:
    """该品种配置了哪几条腿（卡 9-48 D7 修订：没配 ETF 代码的品种，ETF 腿**不算缺**）。"""
    if instrument in ETF_SYMBOLS:
        return DATA_SOURCES
    return tuple(name for name in DATA_SOURCES if name != ETF_SOURCE)


def _quality(
    *,
    quote: Mapping[str, Any],
    cftc: Mapping[str, Any],
    etf: Mapping[str, Any],
    instrument: str,
) -> DataQuality:
    """完整度 = 已配置的腿里到位多少（缺一路就降级，由 quality_gate 决定）。"""
    sources = _sources_for(instrument)
    filled = sum(1 for item in (quote, cftc, etf) if item)
    return DataQuality(
        sources=sources,
        completeness=min(filled, len(sources)) / len(sources),
    )


def _text_or_none(mapping: Mapping[str, Any], name: str) -> str | None:
    value = mapping.get(name)
    return value if isinstance(value, str) and value else None
