"""跨层契约：引擎输入、品种参数与交易约束。

约定：
- 内部模型一律 ``@dataclass(frozen=True, slots=True)``，避免被下游意外改写；
- 本模块只描述"数据形状"，不含任何判定逻辑（判定归 ``engine/`` 与 ``services/``）；
- ``TradePlan`` / ``OrderInstruction`` 由卡 4-2 / 4-3 追加，这里只放输入侧契约。
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal

from structure_sentinel.models.market import (
    FragilityInput,
    FuelQuality,
    FuelSource,
    FundamentalAnchor,
    MarketSnapshot,
)

AssetClass = Literal["CRYPTO", "US_STOCK", "COMMODITY", "METAL", "FX", "INDEX"]
TrendState = Literal["UP", "DOWN", "RANGE"]
Direction = Literal["LONG", "SHORT", "NONE"]
PolicyStance = Literal["HAWKISH", "NEUTRAL", "DOVISH"]
ComplianceStatus = Literal["FREE", "REPORT_REQUIRED", "RESTRICTED"]
Timeframe = Literal["INTRADAY", "SWING", "TREND"]


@dataclass(frozen=True, slots=True)
class SessionState:
    """交易时段状态：是否可交易 + 便于审计的时段标签。"""

    is_open: bool
    label: str


@dataclass(frozen=True, slots=True)
class EventWindow:
    """事件黑名单窗口（UTC ISO8601）。"""

    name: str
    starts_at: str
    ends_at: str


@dataclass(frozen=True, slots=True)
class MacroState:
    """第 0 层输入：宏观锚；缺数据用 None 表达，禁止填 0 冒充。"""

    dxy: float | None = None
    us10y_yield: float | None = None
    real_yield: float | None = None
    nasdaq_futures_change_pct: float | None = None
    policy_stance: PolicyStance = "NEUTRAL"
    weekly_trend: TrendState = "RANGE"
    # v2.2（卡 4-8）：DXY 只有点位，判断“上行”需要变化率；缺数据用 None，不填 0
    dxy_change_pct: float | None = None


@dataclass(frozen=True, slots=True)
class MarketState:
    """第 0.5 层输入：趋势/波动状态（由 OHLC 序列算出）。"""

    adx_14: float
    trend_direction: TrendState
    volatility_percentile: float
    atr_pct: float


@dataclass(frozen=True, slots=True)
class TradingConstraints:
    """执行可行性约束：由适配器提供，配置不得放宽。"""

    trading_hours: tuple[tuple[str, str], ...] = (("00:00", "24:00"),)
    is_holiday_eve: bool = False
    t_plus: int = 0
    price_limit_pct: float | None = None
    margin_ratio: float | None = None
    leverage_cap: float = 1.0
    min_order_size: float = 0.0
    tick_size: float = 0.01
    compliance_status: ComplianceStatus = "FREE"
    next_rollover_date: str | None = None


@dataclass(frozen=True, slots=True)
class DataQuality:
    """数据质量：审计来源 + 新鲜度 + 必填字段完整度。"""

    sources: tuple[str, ...] = ()
    staleness_seconds: float = 0.0
    completeness: float = 1.0


@dataclass(frozen=True, slots=True)
class DisciplineParams:
    """第 9 层纪律参数（卡 4-4 使用；外置到品种 JSON 的 discipline 子结构）。"""

    max_trades_per_day: int = 3
    cooldown_after_loss_minutes: int = 60
    no_trade_after_consecutive_losses: int = 3


@dataclass(frozen=True, slots=True)
class InstrumentParams:
    """品种参数（风控层）：与引擎口径 ``Thresholds`` 严格分离。"""

    instrument: str
    asset_class: AssetClass
    symbol: str
    exchange: str
    timeframe: Timeframe
    max_leverage: float
    max_risk_per_trade_pct: float
    max_position_pct: float
    stop_distance_pct: float
    time_stop_days: int
    anchor_symbols: tuple[str, ...] = ()
    blackout_events: tuple[str, ...] = ()
    discipline: DisciplineParams = DisciplineParams()
    # —— v2.2 补充（全部带默认值，向后兼容）——
    currency: str = "USD"
    bars_required: int = 100
    reduce_on_high_surprise: bool = True
    blackout_minutes_before: int = 30
    blackout_minutes_after: int = 15
    stop_method: Literal["TECHNICAL", "ATR", "FIXED"] = "TECHNICAL"
    atr_multiplier: float = 2.0
    target_method: Literal["NEXT_FUEL"] = "NEXT_FUEL"
    fuel_min_strength: float = 0.0
    fuel_max_distance_pct: float = 5.0
    # 卡 7-2 Phase 2：L3 燃料来源与分桶；默认 snapshot = 行为不变
    fuel_source: FuelSource = "snapshot"
    fuel_bins: int = 24
    fuel_lookback_bars: int = 168
    weekly_trend_method: Literal["MA60", "MA200"] = "MA200"
    dxy_rising_block_long: bool = True
    programmatic_report_filed: bool = False


SurpriseRisk = Literal["LOW", "MEDIUM", "HIGH"]
TermStructure = Literal["BACKWARDATION", "CONTANGO", "FLAT"]
SeatConsensus = Literal["BULLISH", "BEARISH", "SPLIT"]
Decision = Literal["TRADE", "NO_TRADE", "WAIT_CONFIRMATION"]
OrderType = Literal["LIMIT", "MARKET"]

# 燃料质量权重（模块常量，避免 dataclass 可变默认值）
FUEL_QUALITY_WEIGHT: dict[FuelQuality, float] = {"HIGH": 1.0, "MEDIUM": 0.7, "LOW": 0.4}


@dataclass(frozen=True, slots=True)
class MarketEvent:
    """第 2 层输入：一个快照可含多个事件。"""

    name: str
    time: str
    priced_in_prob: float
    consensus: str
    surprise_potential: SurpriseRisk


@dataclass(frozen=True, slots=True)
class FuelSide:
    """第 3 层每侧燃料：quality/source 供加权与审计。"""

    level: float
    strength: float
    distance_pct: float
    quality: FuelQuality
    consumed_ratio: float
    source: str


@dataclass(frozen=True, slots=True)
class CapitalFlow:
    """第 4 层统一抽象：按资产类别填可选字段，缺数据用 None。"""

    net_buy_ratio: float | None = None
    volume_change_pct: float | None = None
    funding_rate: float | None = None
    basis: float | None = None
    cvd: float | None = None
    open_interest_change_pct: float | None = None
    liquidation_long_pct: float | None = None
    etf_flow: float | None = None
    put_call_ratio: float | None = None
    gex_flip_level: float | None = None
    iv_percentile: float | None = None
    # 卡 8-16：FINRA 每日卖空量占比（short/total）与其交易日（镜像来源；缺 → None）
    short_volume_ratio: float | None = None
    short_volume_date: str | None = None
    roll_yield: float | None = None
    term_structure: TermStructure | None = None
    seat_net_long_change: float | None = None
    seat_consensus: SeatConsensus | None = None
    cftc_net_long: float | None = None
    etf_gold_flow: float | None = None


@dataclass(frozen=True, slots=True)
class PriceBar:
    """最小价格行为输入：L6 只用 close/volume，L0.5 追加 high/low。"""

    close: float
    volume: float
    high: float | None = None
    low: float | None = None


@dataclass(frozen=True, slots=True)
class ConfirmationResult:
    """第 6 层结论：是否确认 + 命中的信号名。"""

    confirmed: bool
    signals: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class PositionPlan:
    """第 7 层结论：仓位比例、杠杆与风险额（全部为占总资金比例）。"""

    size_pct: float
    leverage: float
    risk_amount: float
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class ExitPlan:
    """第 8 层结论：止损、止盈与时间止损截止。"""

    stop_loss: float
    take_profit: float | None
    deadline: str | None


@dataclass(frozen=True, slots=True)
class TrendResult:
    """第 0 层结论：大趋势 + 允许的方向；``degraded`` 表示"这次没看宏观"。

    ``allowed_directions`` 为空元组 = 多空都不允许（规则互相打架），
    由流水线转成 ``NO_TRADE``；缺宏观时双向放行但 ``degraded=True``，必须可审计。

    ``degraded`` 无默认值：调用方必须显式声明"这次看没看宏观"，
    审计字段不允许被默认值悄悄填上。
    """

    trend: TrendState
    allowed_directions: tuple[Direction, ...]
    degraded: bool


@dataclass(frozen=True, slots=True)
class TradeState:
    """第 9 层输入：当日次数 / 连亏 / 冷却截止（卡 4-4 落盘）。"""

    trades_today: int = 0
    consecutive_losses: int = 0
    cooldown_until: str | None = None
    updated_at: str | None = None
    # 卡 6c：最近一次已记账决策的指纹（幂等用）；缺省 None 以兼容旧 state.json
    last_decision_id: str | None = None


@dataclass(frozen=True, slots=True)
class DisciplineResult:
    """第 9 层结论：是否允许开新仓 + 拒绝原因。"""

    allowed: bool
    reason: str | None


@dataclass(frozen=True, slots=True)
class TailRiskResult:
    """第 10 层结论：是否处于黑天鹅窗口 + 仓位乘数。"""

    blackout: bool
    position_multiplier: float


@dataclass(frozen=True, slots=True)
class FragilityResult:
    """第 3.6 层结论：状态标签 + 敞口乘数（**不做方向否决**，卡 7-3）。

    ``assessed=False`` 表示证据不全（整体缺输入或分位缺项）——此时字段仍然给出，
    但绝不能把"没数据"当成已核验的 ``STABLE``。
    """

    label: str
    position_multiplier: float
    assessed: bool
    reason: str
    # 卡 8-7：流动性/保证金螺旋触发器命中（缺省 False = 没测或未触发；只影响敞口乘数）
    spiral: bool = False


@dataclass(frozen=True, slots=True)
class TradePlan:
    """引擎唯一出口：纯数字 + 可审计理由，不含任何指令动词。"""

    symbol: str
    timestamp: str
    direction: Direction
    decision: Decision
    no_trade_reason: str | None
    confidence: float
    entry_price: float | None
    stop_loss: float | None
    take_profit: float | None
    max_holding_deadline: str | None
    position_size_pct: float | None
    leverage: float | None
    order_type: OrderType
    reasoning: Mapping[str, str]


GateStatus = Literal["APPROVE", "REJECT", "NEED_CONFIRM"]
FillStatus = Literal["FILLED", "SKIPPED"]


@dataclass(frozen=True, slots=True)
class OrderInstruction:
    """品种特有的下单指令——只允许出现在执行层。"""

    symbol: str
    side: Direction
    quantity: float
    price: float
    order_type: OrderType
    contract_month: str | None = None


@dataclass(frozen=True, slots=True)
class GateContext:
    """风控闸门的全部上下文：把「品种/市场/时段/模式」打包，避免长参数表。"""

    params: InstrumentParams
    constraints: TradingConstraints
    session: SessionState
    live: bool = False
    blackout: bool = False


@dataclass(frozen=True, slots=True)
class GateResult:
    """风控闸门三态结论：放行 / 拒绝 / 需人工确认。"""

    status: GateStatus
    reason: str
    adjusted_plan: TradePlan | None


@dataclass(frozen=True, slots=True)
class Fill:
    """虚拟成交记录（纸交易）。

    卡 9-7：``expected_price``（委托价）与 ``slippage_bps``（实际滑点，正=不利成本）带默认 ``None``——
    老构造点与未做滑点模拟的路径（默认 0）保持逐字兼容。
    """

    symbol: str
    side: Direction
    quantity: float
    price: float
    fee: float
    expected_price: float | None = None
    slippage_bps: float | None = None


@dataclass(frozen=True, slots=True)
class OrderResult:
    """指令执行结果：成交或跳过（跳过时必须带原因）。"""

    instruction: OrderInstruction
    status: FillStatus
    reason: str
    fill: Fill | None = None


@dataclass(frozen=True, slots=True)
class TradeRecord:
    """交易日志的一行：计划摘要 + 闸门结论 + 成交价，可回放。"""

    recorded_at: str
    symbol: str
    decision: str
    direction: str
    position_size_pct: float | None
    gate_reason: str
    fill_price: float | None
    # 卡 6d：决策指纹，用于"日志已写但状态未存"时判重（默认 None 以兼容旧日志）
    decision_id: str | None = None
    # 卡 9-7：TCA 两列（默认 None → 旧日志行仍可读，见 trade_log.OPTIONAL_RECORD_FIELDS）
    expected_price: float | None = None
    slippage_bps: float | None = None


DEFAULT_CONSTRAINTS = TradingConstraints()
DEFAULT_QUALITY = DataQuality()


@dataclass(frozen=True, slots=True)
class Bar:
    """回测用 OHLCV：与 ``PriceBar`` 的区别是**必须有开高低**（成交价与止损都靠它）。"""

    timestamp: str
    open: float
    high: float
    low: float
    close: float
    volume: float


@dataclass(frozen=True, slots=True)
class CostModel:
    """回测成本假设（单位 bps = 万分之一）。

    ``declared=False`` 表示"没有显式声明成本"，卡 4-12 会据此判 ``NOT VERIFIED``；
    绝不允许"零成本且当作已经核验过"。
    """

    spread_bps: float = 0.0
    slippage_bps: float = 0.0
    commission_bps: float = 0.0
    financing_bps_per_day: float = 0.0
    adverse_fill: bool = False
    declared: bool = False

    @property
    def round_trip_bps(self) -> float:
        """开平两侧的价差+滑点合计（单边各一半，见 ``backtest.costs``）。"""
        return self.spread_bps + self.slippage_bps


@dataclass(frozen=True, slots=True)
class TradeOutcome:
    """一笔回测成交的完整生命周期：入场、出场、成本后收益与原因。

    卡 7-10（分批止盈）：`partial_fraction` / `partial_price` 是**第一批**落袋的比例与成交价；
    `exit_price` / `exit_time` / `exit_reason` 永远描述**剩余腿**；`gross_return` 是两条腿的加权毛收益
    （`f × r_partial + (1 − f) × r_rest`）。没分批时两字段取默认值（`0.0` / `None`）——**带默认值**是为了
    不破坏既有构造点与「关闭即恒等」。
    """

    symbol: str
    direction: Direction
    entry_time: str
    entry_price: float
    exit_time: str | None
    exit_price: float | None
    stop_loss: float | None
    take_profit: float | None
    size_pct: float
    gross_return: float
    net_return: float
    exit_reason: str
    holding_days: float
    partial_fraction: float = 0.0
    partial_price: float | None = None


@dataclass(frozen=True, slots=True)
class Metrics:
    """回测指标；**无交易时全部为 None**，绝不用 0 冒充"完美策略"。"""

    trades: int
    win_rate: float | None
    profit_factor: float | None
    expectancy: float | None
    max_drawdown: float | None
    final_equity: float


@dataclass(frozen=True, slots=True)
class PortfolioParams:
    """组合级风控参数（卡 4-11）；全部为"占总资金比例"或倍数。"""

    max_total_risk_pct: float = 0.06
    max_single_instrument_pct: float = 0.10
    max_correlated_pct: float = 0.15
    correlation_zero_multiplier: float = 0.5
    max_open_positions: int = 4


@dataclass(frozen=True, slots=True)
class PortfolioState:
    """组合快照：已持仓敞口 + 相关组映射 + 相关性归零标记（由 L10 置位）。"""

    open_risks: tuple[tuple[str, float], ...] = ()
    correlation_group: Mapping[str, str] = field(default_factory=dict)
    correlation_zero: bool = False


@dataclass(frozen=True, slots=True)
class PortfolioContext:
    """组合层输入：参数 + 当前组合快照（由调用方注入，引擎不读文件）。"""

    params: PortfolioParams = PortfolioParams()
    state: PortfolioState = PortfolioState()


@dataclass(frozen=True, slots=True)
class PortfolioVerdict:
    """组合层对单个计划的裁决：是否放行 + 缩减系数 + 稳定原因常量。"""

    allowed: bool
    reason: str
    scale: float


@dataclass(frozen=True, slots=True)
class Manifest:
    """回测审计清单：由 ``backtest_id`` 可校验"这份报表是哪次回测"。"""

    backtest_id: str
    data_hash: str
    params_hash: str
    thresholds_hash: str
    engine_version: str


@dataclass(frozen=True, slots=True)
class BacktestResult:
    """回测产物：成交明细 + 指标 + 清单（卡 4-12 的输入）。"""

    outcomes: tuple[TradeOutcome, ...]
    metrics: Metrics
    manifest: Manifest
    bars: int


@dataclass(frozen=True, slots=True)
class EngineInput:
    """引擎唯一输入：现有 ``MarketSnapshot`` + 新增上下文（组合式扩展）。"""

    market: MarketSnapshot
    macro: MacroState | None = None
    state: MarketState | None = None
    constraints: TradingConstraints = DEFAULT_CONSTRAINTS
    quality: DataQuality = DEFAULT_QUALITY
    bars: tuple[PriceBar, ...] = ()
    events: tuple[EventWindow, ...] = ()
    capital: CapitalFlow | None = None
    portfolio: PortfolioContext | None = None
    fragility: FragilityInput | None = None
    # 卡 8-6：基本面锚（缺项 = None = 不判；8-7 的锚定校验才消费，本卡零行为变更）
    fundamental_anchor: FundamentalAnchor | None = None
