"""商品期货适配器（螺纹钢/豆粕）：席位 + 期限结构 + 交易所规则 → 标准 ``EngineInput``。

口径：
- 价位来自交易所报价（``high``/``low``），强度来自 **龙虎榜席位净持仓变化（手）**：
  净多增加 → 上方"多头获利/止损抛压"（``side="long"``，来源 ``eastmoney_seat``）；
  净空增加 → 下方"空头回补推力"（``side="short"``，来源 ``eastmoney_seat``）；
  名义额 = |净变化手数| × 合约乘数 × 最新价（乘数表见 ``CONTRACT_MULTIPLIERS``）。
- 时段：日盘 09:00–15:00 CST（01:00–07:00 UTC）+ 夜盘 21:00–23:00 CST（13:00–15:00 UTC）；
  **节前夜盘关闭**（``is_holiday_eve`` 命中时不认夜盘）。
- 约束：涨跌停/保证金/换月日透传交易所规则，``compliance_status="REPORT_REQUIRED"``；
  是否放行由 ``RiskGate`` 依 ``params.programmatic_report_filed`` 判定。
- 日线（**卡 9-13**）：来自新浪期货日K（``services/sources/sina_futures.py``，零 key，符号 ``RB0``/``M0``），
  失败降级为 ``()`` + warning；``bars`` 同时派生 L3.6 的 BBW 压缩 / 偏离度分位（``fragility``）。
- 本适配器只做翻译，不做拦截，也不下单。
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from datetime import datetime
from typing import Any, cast

from structure_sentinel.models.contracts import (
    CapitalFlow,
    ComplianceStatus,
    DataQuality,
    EngineInput,
    EventWindow,
    InstrumentParams,
    OrderInstruction,
    PriceBar,
    SeatConsensus,
    SessionState,
    TermStructure,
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
    require_str,
    seat_zone,
)
from structure_sentinel.services.fragility_metrics import (
    compression_percentile,
    deviation_percentile,
)
from structure_sentinel.services.roll_yield import TermSignal, term_signal
from structure_sentinel.services.session_rules import in_trading_hours
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.coinglass import utc_now
from structure_sentinel.services.sources.eastmoney import EastmoneyClient
from structure_sentinel.services.sources.exchange import ExchangeClient
from structure_sentinel.services.sources.http import (
    HttpTextTransport,
    HttpTransport,
    HttpxTransport,
)
from structure_sentinel.services.sources.sina_contracts import (
    SinaContractsClient,
    SinaContractsTransport,
)
from structure_sentinel.services.sources.sina_futures import SinaFuturesClient
from structure_sentinel.services.thresholds import DEFAULT_THRESHOLDS

SESSION_HOURS: tuple[tuple[str, str], ...] = (("01:00", "07:00"), ("13:00", "15:00"))
SESSION_LABEL = "CN_DAY_NIGHT"
LEVERAGE_CAP = 2.0
CACHE_TTL_S = 30.0
ATTEMPTS = 3
DATA_SOURCES = ("exchange", "eastmoney")
ZONE_SOURCE = "eastmoney_seat"
COMPLIANCE: ComplianceStatus = "REPORT_REQUIRED"
TERM_TYPES: tuple[TermStructure, ...] = ("BACKWARDATION", "CONTANGO", "FLAT")
CAUTION_RATIO = 0.1
WHERE = "commodity"
_LOGGER = logging.getLogger(__name__)
# 卡 9-13：日线来自新浪期货（零 key）；条数 = max(bars_required, 2×确认根数)，与 btc/us_stock 同口径
BARS_BUFFER = 2
FRAGILITY_SOURCE_BARS = "bars:bbw"
FRAGILITY_SOURCE_DEVIATION = "bars:deviation"

DEFAULT_EXCHANGE = "SHFE"
# 卡 9-46：行情来源诚实标注（行 notes 里的键名，与 `--bars-source` 同一命名先例）
BARS_SOURCE_NOTE = "bars_source"

# 合约乘数（每手对应的标的数量/吨数）：改这里即可，不许在适配器里散落。
# 卡 9-36 阶段 C：18 个新商品按交易所公开合约表填（逐条注明来源；核对手续见卡 §5C D-C1）。
CONTRACT_MULTIPLIERS: dict[str, float] = {
    "rebar": 10.0,  # SHFE 螺纹钢合约表：10 吨/手
    "soybean_meal": 10.0,  # DCE 豆粕合约表：10 吨/手
    "hot_rolled_coil": 10.0,  # SHFE 热轧卷板（HC）合约表：10 吨/手
    "silver": 15.0,  # SHFE 白银（AG）合约表：15 千克/手（报价单位 元/千克）
    "aluminum": 5.0,  # SHFE 铝（AL）合约表：5 吨/手
    "copper": 5.0,  # SHFE 铜（CU）合约表：5 吨/手
    "methanol": 10.0,  # CZCE 甲醇（MA）合约表：10 吨/手
    "pta": 5.0,  # CZCE PTA（TA）合约表：5 吨/手
    "soda_ash": 20.0,  # CZCE 纯碱（SA）合约表：20 吨/手
    "glass": 20.0,  # CZCE 玻璃（FG）合约表：20 吨/手
    "cotton": 5.0,  # CZCE 棉花（CF）合约表：5 吨/手
    "sugar": 10.0,  # CZCE 白糖（SR）合约表：10 吨/手
    "rapeseed_oil": 10.0,  # CZCE 菜油（OI）合约表：10 吨/手
    "urea": 20.0,  # CZCE 尿素（UR）合约表：20 吨/手
    "pvc": 5.0,  # DCE PVC（V）合约表：5 吨/手
    "polypropylene": 5.0,  # DCE 聚丙烯（PP）合约表：5 吨/手
    "ethylene_glycol": 10.0,  # DCE 乙二醇（EG）合约表：10 吨/手
    "iron_ore": 100.0,  # DCE 铁矿石（I）合约表：100 吨/手
    "coking_coal": 60.0,  # DCE 焦煤（JM）合约表：60 吨/手
    "hog": 16.0,  # DCE 生猪（LH）合约表：16 吨/手
}

# 卡 9-43 D1（用户 2026-12-23 选 A）：合约规格静态表——`tick_size`（最小变动价位，元/吨或元/千克）
# 与 `min_order_size`（最小下单量，恒 1 手）。**数值取自交易所合约表**；`price_limit_pct` / `margin_ratio`
# / `next_rollover_date` / `main_contract` 不在表内（交易所无稳定公开端点，缺则 None / 由 `main_contract()`
# 显式报错，绝不猜）。
CONTRACT_SPECS: dict[str, dict[str, float]] = {
    "rebar": {"tick_size": 1.0, "min_order_size": 1.0},  # SHFE 螺纹钢 RB：1 元/吨
    "soybean_meal": {"tick_size": 1.0, "min_order_size": 1.0},  # DCE 豆粕 M：1 元/吨
    "hot_rolled_coil": {
        "tick_size": 1.0,
        "min_order_size": 1.0,
    },  # SHFE 热卷 HC：1 元/吨
    "silver": {"tick_size": 1.0, "min_order_size": 1.0},  # SHFE 白银 AG：1 元/千克
    "aluminum": {"tick_size": 5.0, "min_order_size": 1.0},  # SHFE 铝 AL：5 元/吨
    "copper": {"tick_size": 10.0, "min_order_size": 1.0},  # SHFE 铜 CU：10 元/吨
    "methanol": {"tick_size": 1.0, "min_order_size": 1.0},  # CZCE 甲醇 MA：1 元/吨
    "pta": {"tick_size": 2.0, "min_order_size": 1.0},  # CZCE PTA TA：2 元/吨
    "soda_ash": {"tick_size": 1.0, "min_order_size": 1.0},  # CZCE 纯碱 SA：1 元/吨
    "glass": {"tick_size": 1.0, "min_order_size": 1.0},  # CZCE 玻璃 FG：1 元/吨
    "cotton": {"tick_size": 5.0, "min_order_size": 1.0},  # CZCE 棉花 CF：5 元/吨
    "sugar": {"tick_size": 1.0, "min_order_size": 1.0},  # CZCE 白糖 SR：1 元/吨
    "rapeseed_oil": {"tick_size": 1.0, "min_order_size": 1.0},  # CZCE 菜油 OI：1 元/吨
    "urea": {"tick_size": 1.0, "min_order_size": 1.0},  # CZCE 尿素 UR：1 元/吨
    "pvc": {"tick_size": 1.0, "min_order_size": 1.0},  # DCE PVC V：1 元/吨
    "polypropylene": {
        "tick_size": 1.0,
        "min_order_size": 1.0,
    },  # DCE 聚丙烯 PP：1 元/吨
    "ethylene_glycol": {
        "tick_size": 1.0,
        "min_order_size": 1.0,
    },  # DCE 乙二醇 EG：1 元/吨
    "iron_ore": {"tick_size": 0.5, "min_order_size": 1.0},  # DCE 铁矿石 I：0.5 元/吨
    "coking_coal": {"tick_size": 0.5, "min_order_size": 1.0},  # DCE 焦煤 JM：0.5 元/吨
    "hog": {"tick_size": 5.0, "min_order_size": 1.0},  # DCE 生猪 LH：5 元/吨
}

# 卡 9-65：品种 → 新浪全合约 node（mark，`qihuohangqing.js` 的拼音码；2026-12-26 真网逐个核对
# 「mark → 合约前缀」一致）。期限结构（roll_yield / term_structure）靠它取全合约报价。
COMMODITY_TERM_MARKS: dict[str, str] = {
    "RB": "lwg_qh",  # 螺纹钢
    "M": "dp_qh",  # 豆粕
    "I": "tks_qh",  # 铁矿石
    "JM": "jm_qh",  # 焦煤
    "HC": "rzjb_qh",  # 热轧卷板
    "CU": "tong_qh",  # 沪铜
    "AL": "lv_qh",  # 沪铝
    "TA": "pta_qh",  # PTA
    "V": "pvc_qh",  # PVC
    "EG": "yec_qh",  # 乙二醇
    "SR": "bst_qh",  # 白糖
    "OI": "czy_qh",  # 菜油
    "FG": "bl_qh",  # 玻璃
    "SA": "cj_qh",  # 纯碱
    "UR": "ns_qh",  # 尿素
    "CF": "mh_qh",  # 棉花
    "LH": "lh_qh",  # 生猪
    "AG": "by_qh",  # 沪银
    "MA": "zc_qh",  # 甲醇
    "PP": "jbx_qh",  # 聚丙烯
}


def _commodity_params(
    instrument: str, symbol: str, *, exchange: str = DEFAULT_EXCHANGE
) -> InstrumentParams:
    """商品期货参数模板（可被 ``data/instruments/<instrument>.json`` 覆盖）。"""
    return InstrumentParams(
        instrument=instrument,
        asset_class="COMMODITY",
        symbol=symbol,
        exchange=exchange,
        timeframe="SWING",
        max_leverage=LEVERAGE_CAP,
        max_risk_per_trade_pct=0.02,
        max_position_pct=0.08,
        stop_distance_pct=0.02,
        time_stop_days=10,
        anchor_symbols=("DXY",),
        blackout_events=("USDA", "OPEC"),
        stop_method="ATR",
        atr_multiplier=2.5,
        fuel_min_strength=5000.0,
        blackout_minutes_after=30,
    )


# 卡 9-36 阶段 C：池内另外 18 个商品（instrument, symbol, 交易所）。
# instrument 用英文品种名（与 rebar / soybean_meal 一致）：短代码 `V`/`MA` 会与美股 V/MA 撞名（实现期发现）。
COMMODITY_LISTED: tuple[tuple[str, str, str], ...] = (
    ("hot_rolled_coil", "HC", "SHFE"),
    ("silver", "AG", "SHFE"),
    ("aluminum", "AL", "SHFE"),
    ("copper", "CU", "SHFE"),
    ("methanol", "MA", "CZCE"),
    ("pta", "TA", "CZCE"),
    ("soda_ash", "SA", "CZCE"),
    ("glass", "FG", "CZCE"),
    ("cotton", "CF", "CZCE"),
    ("sugar", "SR", "CZCE"),
    ("rapeseed_oil", "OI", "CZCE"),
    ("urea", "UR", "CZCE"),
    ("pvc", "V", "DCE"),
    ("polypropylene", "PP", "DCE"),
    ("ethylene_glycol", "EG", "DCE"),
    ("iron_ore", "I", "DCE"),
    ("coking_coal", "JM", "DCE"),
    ("hog", "LH", "DCE"),
)


COMMODITY_INSTRUMENTS: dict[str, InstrumentParams] = {
    "rebar": _commodity_params("rebar", "RB"),
    "soybean_meal": _commodity_params("soybean_meal", "M"),
    **{
        name: _commodity_params(name, symbol, exchange=exchange)
        for name, symbol, exchange in COMMODITY_LISTED
    },
}


class CommodityAdapter:
    """商品期货适配器：行情/席位/规则都可注入，测试不发真实请求。"""

    def __init__(
        self,
        params: InstrumentParams,
        *,
        api_key: str | None = None,
        transport: HttpTransport | None = None,
        clock: Callable[[], datetime] = utc_now,
        events: tuple[EventWindow, ...] = (),
    ) -> None:
        # api_key 仅为与其他适配器保持同一工厂签名（交易所/龙虎榜端点不鉴权）
        self._params = params
        self._transport = transport
        self._clock = clock
        self._events = events
        self._rules: Mapping[str, Any] | None = None
        self._source: str | None = None

    @property
    def params(self) -> InstrumentParams:
        """本适配器负责的品种参数。"""
        return self._params

    def fetch_engine_input(self) -> EngineInput:
        """取行情/席位/规则/日线并翻译成引擎输入（卡 9-13 增补日线 bars 与 L3.6 fragility）。"""
        transport = self._transport or HttpxTransport()
        quote = self._quote()
        seats = self._seats(transport, quote)
        bars = self._bars(transport)
        price = require_number(quote, "last", "exchange")
        return EngineInput(
            market=MarketSnapshot(
                as_of=self._clock().isoformat(),
                price=price,
                zones=_zones(
                    quote=quote, seats=seats, price=price, params=self._params
                ),
            ),
            capital=_capital(
                quote=quote, seats=seats, term=self._term_signal(transport)
            ),
            constraints=self.constraints(),
            quality=_quality(quote=quote, seats=seats),
            bars=bars,
            fragility=_fragility(bars),
        )

    def _bars(self, transport: HttpTransport) -> tuple[PriceBar, ...]:
        """最近日线（卡 9-13）：新浪期货日K；取不到 → ``()`` + warning（L0.5/L6 不生效但不阻断）。"""
        needed = max(
            self._params.bars_required,
            BARS_BUFFER * DEFAULT_THRESHOLDS.bars_confirmation,
        )
        try:
            rows = SinaFuturesClient(
                cast(HttpTextTransport, transport)
            ).fetch_daily_bars(self._params.symbol, needed)
        except DataSourceError as exc:
            _LOGGER.warning("期货日线不可用，L0.5/L6 本轮不生效：%s", exc)
            return ()
        return tuple(
            PriceBar(close=row.close, volume=row.volume, high=row.high, low=row.low)
            for row in rows
        )

    def _term_signal(self, transport: HttpTransport) -> TermSignal | None:
        """卡 9-65：新浪全合约 → 期限结构（9-24 纯函数）；缺节点 / 取数失败 → None + warning。"""
        mark = COMMODITY_TERM_MARKS.get(self._params.symbol)
        if mark is None:
            return None
        try:
            quotes = SinaContractsClient(
                cast(SinaContractsTransport, transport)
            ).fetch_contracts(mark)
        except (DataSourceError, SnapshotValidationError, OSError, ValueError) as exc:
            _LOGGER.warning(
                "全合约不可用，期限结构本轮为空（%s）：%s", self._params.symbol, exc
            )
            return None
        return term_signal(quotes)

    def session_state(self, now: datetime) -> SessionState:
        """日盘/夜盘可交易；节前夜盘关闭。"""
        is_open = in_trading_hours(
            now, SESSION_HOURS, is_holiday_eve=self.holiday_eve()
        )
        return SessionState(is_open=is_open, label=SESSION_LABEL)

    def event_windows(self) -> tuple[EventWindow, ...]:
        """事件黑名单窗口由调用方注入（日历接入前不伪造）。"""
        return self._events

    def anchor_symbols(self) -> tuple[str, ...]:
        """相关性锚定资产来自品种参数。"""
        return self._params.anchor_symbols

    def constraints(self) -> TradingConstraints:
        """交易约束：涨跌停/保证金/换月日/合规状态，全部透传交易所规则。"""
        rules = self.rules()
        return TradingConstraints(
            trading_hours=SESSION_HOURS,
            is_holiday_eve=_flag(rules, "is_holiday_eve"),
            price_limit_pct=optional_number(rules, "price_limit_pct", "exchange.rules"),
            margin_ratio=optional_number(rules, "margin_ratio", "exchange.rules"),
            leverage_cap=LEVERAGE_CAP,
            min_order_size=require_number(rules, "min_order_size", "exchange.rules"),
            tick_size=require_number(rules, "tick_size", "exchange.rules"),
            compliance_status=COMPLIANCE,
            next_rollover_date=_text_or_none(rules, "next_rollover_date"),
        )

    def rules(self) -> Mapping[str, Any]:
        """交易所规则段（卡 9-43 D1/A）：**本地规格表**为准；行情源若附带 ``rules`` 则覆盖（兼容探测源）。

        `main_contract`（主力合约）由新浪全合约按持仓量最大派生（卡 9-43）；取不到就留空
        （`main_contract()` 会显式报错，不猜月份）。
        """
        if self._rules is None:
            provided = self._quote().get("rules")
            merged: dict[str, Any] = dict(
                CONTRACT_SPECS.get(self._params.instrument, {})
            )
            if isinstance(provided, Mapping):
                merged.update(provided)
            merged.setdefault("is_holiday_eve", False)
            merged.update(self._main_contract_rule())
            self._rules = merged
        return self._rules

    def _main_contract_rule(self) -> Mapping[str, Any]:
        """主力合约一段（``{"main_contract": "RB2705"}``）；取不到 → ``{}``（不阻断其余规则）。"""
        try:
            contract = EastmoneyClient(
                self._transport or HttpxTransport(),
                attempts=ATTEMPTS,
                cache_ttl_s=CACHE_TTL_S,
            ).main_contract(self._params.symbol)
        except DataSourceError as exc:
            _LOGGER.warning("主力合约不可用（%s）：%s", self._params.symbol, exc)
            return {}
        return {"main_contract": contract}

    def holiday_eve(self) -> bool:
        """是否节前夜盘关闭日。"""
        return _flag(self.rules(), "is_holiday_eve")

    def main_contract(self) -> str:
        """当前主力合约（换月提示；下单需要合约月份）。"""
        return require_str(self.rules(), "main_contract", "exchange.rules")

    def translate_order(
        self, plan: TradePlan, *, main_contract: str | None = None
    ) -> OrderInstruction:
        """翻译成带合约月份的商品期货指令（数量单位＝手，由执行层换算）。"""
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
            contract_month=main_contract or self.main_contract(),
        )

    def notes(self) -> tuple[str, ...]:
        """数据源诚实标注（卡 9-46 D4）：本轮行情用了哪一级源 → ``bars_source=<source>``。

        只有真取到过报价才报（取不到时返回空，不假装有来源）。
        """
        if self._source is None:
            return ()
        return (f"{BARS_SOURCE_NOTE}={self._source}",)

    def _quote(self) -> Mapping[str, Any]:
        quote = ExchangeClient(
            self._transport or HttpxTransport(),
            attempts=ATTEMPTS,
            cache_ttl_s=CACHE_TTL_S,
        ).fetch(self._params.symbol, exchange=self._params.exchange)
        source = quote.get("source")
        self._source = source if isinstance(source, str) and source else None
        return quote

    def _seats(
        self, transport: HttpTransport, quote: Mapping[str, Any]
    ) -> Mapping[str, Any]:
        """席位（龙虎榜）：取不到就**降级为无席位**（卡 9-43 D5）——记 ``{}``，不填 0 冒充。

        真实源（新浪）要「主力合约 + 交易日」：交易日取行情的 `trade_date`（快照源无日期 → 自动降级）。
        """
        try:
            return EastmoneyClient(
                transport,
                attempts=ATTEMPTS,
                cache_ttl_s=CACHE_TTL_S,
            ).fetch(
                self._params.symbol,
                trade_date=quote.get("trade_date") or self._clock().date().isoformat(),
            )
        except DataSourceError as exc:
            _LOGGER.warning("期货席位不可用，L4 席位项本轮降级为缺：%s", exc)
            return {}


def _zones(
    *,
    quote: Mapping[str, Any],
    seats: Mapping[str, Any],
    price: float,
    params: InstrumentParams,
) -> tuple[LiquidationZone, ...]:
    """席位净持仓变化决定方向：净多 → 上方抛压；净空 → 下方回补。"""
    net_long, net_short, share = _seat_totals(seats)
    multiplier = _multiplier(params.instrument)
    change = net_long - net_short
    notional = abs(change) * multiplier * price
    if notional <= 0.0:
        return ()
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


def _seat_totals(seats: Mapping[str, Any]) -> tuple[float, float, float | None]:
    """汇总席位净多/净空与最大集中度；**无席位（降级）→ (0, 0, None)**，缺字段仍报错（不填 0 冒充）。"""
    rows = seats.get("seats")
    if rows is None:
        return 0.0, 0.0, None
    if not isinstance(rows, list) or not rows:
        raise SnapshotValidationError(f"{WHERE}.seats", "席位数据为空")
    net_long = 0.0
    net_short = 0.0
    shares: list[float] = []
    for index, item in enumerate(rows):
        row = as_mapping(item, f"{WHERE}.seats[{index}]")
        net_long += require_number(row, "net_long_change", f"{WHERE}.seats[{index}]")
        net_short += require_number(row, "net_short_change", f"{WHERE}.seats[{index}]")
        share = optional_number(row, "top_share", f"{WHERE}.seats[{index}]")
        if share is not None:
            shares.append(share)
    return net_long, net_short, (max(shares) if shares else None)


def _multiplier(instrument: str) -> float:
    try:
        return CONTRACT_MULTIPLIERS[instrument]
    except KeyError:
        raise SnapshotValidationError(
            f"{WHERE}.contract_multiplier", f"品种 {instrument} 没有配置合约乘数"
        ) from None


def _capital(
    *,
    quote: Mapping[str, Any],
    seats: Mapping[str, Any],
    term: TermSignal | None = None,
) -> CapitalFlow:
    """资金面：展期收益/期限结构/席位净多/一致度/主动买盘/放量。

    卡 9-43 方案 A：真实行情源**不给** `term_structure` ⇒ 缺省按 `{}`（`roll_yield=None`、`term_structure=None`）；
    卡 9-65：quote 的 `term_structure` 段**没给值时**才用 `term`（新浪全合约算出的期限结构）；
    显式传 `None` 的 quote 段仍按旧口径报错（`_mutated(term=None)` 的用例保持有效）。
    """
    raw_term = quote.get("term_structure", {})
    term_map = as_mapping(raw_term, "exchange.term_structure")
    net_long, net_short, _ = _seat_totals(seats)
    has_seats = bool(seats.get("seats"))
    quote_roll = optional_number(term_map, "annualized_roll_yield", "exchange")
    quote_structure = _term_type(term_map)
    roll_yield: float | None
    structure: TermStructure | None
    if term is not None and quote_roll is None and quote_structure is None:
        roll_yield, structure = term.roll_yield, term.term_structure
    else:
        roll_yield, structure = quote_roll, quote_structure
    return CapitalFlow(
        roll_yield=roll_yield,
        term_structure=structure,
        seat_net_long_change=(net_long - net_short) if has_seats else None,
        seat_consensus=_consensus(net_long, net_short),
        net_buy_ratio=optional_number(quote, "taker_buy_ratio", "exchange"),
        volume_change_pct=optional_number(quote, "volume_change_pct", "exchange"),
    )


def _term_type(term: Mapping[str, Any]) -> TermStructure | None:
    """期限结构类型：只接受三个合法值，其它一律 None（不猜）。"""
    value = term.get("type")
    if not isinstance(value, str):
        return None
    for candidate in TERM_TYPES:
        if value == candidate:
            return candidate
    return None


def _consensus(net_long: float, net_short: float) -> SeatConsensus | None:
    """席位一致度：净多为 BULLISH、净空为 BEARISH，两侧接近为 SPLIT。"""
    if net_long == 0.0 and net_short == 0.0:
        return None
    if abs(net_long - net_short) <= (net_long + net_short) * CAUTION_RATIO:
        return "SPLIT"
    consensus: SeatConsensus = "BULLISH" if net_long > net_short else "BEARISH"
    return consensus


def _quality(*, quote: Mapping[str, Any], seats: Mapping[str, Any]) -> DataQuality:
    """完整度 = 两路数据是否都到位（缺一路降级，由 quality_gate 决定）。"""
    filled = sum(1 for item in (quote, seats) if item)
    return DataQuality(
        sources=DATA_SOURCES,
        completeness=filled / len(DATA_SOURCES),
    )


def _fragility(bars: tuple[PriceBar, ...]) -> FragilityInput | None:
    """L3.6 输入（卡 9-13）：bars → BBW 压缩 + 偏离度分位；两者都算不出 → ``None``（不猜）。"""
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


def _flag(mapping: Mapping[str, Any], name: str) -> bool:
    value = mapping.get(name)
    if not isinstance(value, bool):
        raise SnapshotValidationError(f"{WHERE}.{name}", f"必须是布尔值：{value!r}")
    return value


def _text_or_none(mapping: Mapping[str, Any], name: str) -> str | None:
    value = mapping.get(name)
    return value if isinstance(value, str) and value else None
