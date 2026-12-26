"""分析结果模型：五步结论、告警与面板。

所有结论都带 ``reasons`` / ``notes``，用于盘后复盘“系统当时凭什么这么标”。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from structure_sentinel.models.contracts import (
    CapitalFlow,
    FuelQuality,
    SeatConsensus,
    TermStructure,
)
from structure_sentinel.models.market import (
    FUEL_TYPE_UNKNOWN,
    FragilityInput,
    FuelType,
    FundingFlowSnapshot,
    Scenario,
    ZoneSide,
)

PricingKind = Literal["priced", "partially_priced", "unpriced"]
FlowLabel = Literal["repayment", "accumulation", "conflict"]
AlertLevel = Literal["observe", "review"]
Asymmetry = Literal["symmetric", "up_side_heavy", "down_side_heavy", "unknown"]
# 卡 8-7：Gamma regime（由 price 与 CapitalFlow.gex_flip_level 推导，不是新输入）与 L3.5 锚定状态
GammaRegime = Literal["POSITIVE", "NEGATIVE", "UNKNOWN"]
AnchorStatus = Literal["ALIGNED", "CONFLICT", "UNKNOWN"]


@dataclass(frozen=True, slots=True)
class PricingVerdict:
    """第一步结论：事件被定价到什么程度。"""

    kind: PricingKind
    implied_probability: float
    surprise_ratio: float | None
    reasons: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ZoneView:
    """清算区的分析视图（距离已折算为绝对百分比）。"""

    price: float
    side: ZoneSide
    remaining_usd: float
    distance_pct: float
    consumed_ratio: float
    top_address_share: float | None
    # v2.2：燃料质量与数据来源（审计用），带默认值保持既有调用不变
    quality: FuelQuality = "MEDIUM"
    source: str = "unknown"


@dataclass(frozen=True, slots=True)
class FuelStructure:
    """第二步结论：燃料堆在哪边、离得多近。"""

    nearest_above: ZoneView | None
    nearest_below: ZoneView | None
    zones: tuple[ZoneView, ...]
    unconsumed_above_usd: float
    unconsumed_below_usd: float
    asymmetry_ratio: float | None
    notes: tuple[str, ...]
    # 卡 8-6：整体燃料形态 = 「所有未消耗区同形态」才给该形态，混合/空 → UNKNOWN（8-7 才按形态解读）
    fuel_type: FuelType = FUEL_TYPE_UNKNOWN
    # 卡 8-7：Gamma regime（由 price 与 gex_flip_level 推导）与「上方墙是否被反转解读」标记。
    # `resistance_inverted=True` 表示上方燃料不再是压制/阻力，而是加速触发位（负 Gamma 追买对冲）。
    gamma_regime: GammaRegime = "UNKNOWN"
    resistance_inverted: bool = False


@dataclass(frozen=True, slots=True)
class AnchorVerdict:
    """L3.5 基本面锚定校验结论（卡 8-7）：只出状态，不做方向否决。"""

    status: AnchorStatus
    reasons: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class FlowVerdict:
    """第三步结论：这波涨是还债还是建仓。

    卡 8-14：``degraded=True`` 表示「缺数据降级」而非「指标互相矛盾」——
    两者的 ``label`` 都是 ``conflict``，但只有真矛盾才该发 review 告警。
    """

    label: FlowLabel
    reasons: tuple[str, ...]
    degraded: bool = False


@dataclass(frozen=True, slots=True)
class ScenarioVerdict:
    """第四步结论：基准情景与价格区间。"""

    baseline: Scenario | None
    range_low: float | None
    range_high: float | None
    notes: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ObservationAlert:
    """观察窗口或人工复核提醒（不含任何交易指令）。"""

    level: AlertLevel
    trigger: str
    message: str
    price_level: float | None = None


@dataclass(frozen=True, slots=True)
class OddsView:
    """第五步结论：赔率是否对称、是否需要人工盯盘。"""

    asymmetry: Asymmetry
    up_side_distance_pct: float | None
    down_side_distance_pct: float | None
    alerts: tuple[ObservationAlert, ...]
    notes: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class OddsInputs:
    """第五步的输入打包，避免长参数列表。"""

    price: float
    change_24h_pct: float
    pricing: PricingVerdict | None
    fuel: FuelStructure
    flow: FlowVerdict | None
    scenarios: ScenarioVerdict


@dataclass(frozen=True, slots=True)
class Panel:
    """结构化检查清单：五步结论 + 方法论局限。"""

    as_of: str
    price: float
    pricing: PricingVerdict | None
    fuel: FuelStructure
    flow: FlowVerdict | None
    scenarios: ScenarioVerdict
    odds: OddsView
    disclaimer: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class DecisionView:
    """卡 6c：一条命令的决策结果（引擎结论 + 闸门结论 + 缺数据清单）。

    ``data_gaps`` 是本结构存在的主要理由：live 适配器目前只填
    ``market/constraints/quality``，若不显式上报缺失项，"十层全开"会成为错觉。
    """

    as_of: str
    symbol: str
    decision: str
    no_trade_reason: str | None
    entry_price: float | None
    stop_loss: float | None
    take_profit: float | None
    position_size_pct: float | None
    leverage: float | None
    confidence: float
    gate_status: str
    gate_reason: str
    data_gaps: tuple[str, ...]
    notes: tuple[str, ...]
    # 卡 9-17 D9：方向（``LONG``/``SHORT``/``NONE``）；带默认值保持旧构造点与旧输出逐字兼容
    direction: str = "-"
    # 卡 9-27：逐层留痕（``(layer_* 键, 标签)`` 有序对；早退计划是「已评估层」，不带假值）
    reasoning: tuple[tuple[str, str], ...] = ()
    # 卡 9-59：L3.6 分位证据（全资产类；缺 → None）；只做喂料/展示，不改判定
    fragility: "FragilityEvidence | None" = None
    # 卡 9-60：L4 证据（非加密 = capital 三项；缺 → None）；只做喂料/展示，不改判定
    flow: "FlowEvidence | None" = None


@dataclass(frozen=True, slots=True)
class FlowEvidence:
    """卡 9-59：L4 已有数值（币圈的免费合约四项）+ 缺项名（缺的不填 0、不改判定）。

    卡 9-60：非加密的 L4 是 **capital**（``etf_flow`` / ``put_call_ratio`` / ``gex_flip_level``）——
    同一类型承载，字段缺就是 ``None``（谁有谁填，不造 0）。
    """

    funding_rate: float | None = None
    open_interest_change_pct: float | None = None
    long_short_ratio: float | None = None
    taker_buy_sell_ratio: float | None = None
    # 卡 9-60：非加密 L4 三项（币圈行恒为 None）
    etf_flow: float | None = None
    put_call_ratio: float | None = None
    gex_flip_level: float | None = None
    # 卡 9-63：商品 L4 六项（国内商品 adapter 真填的字段；别人恒为 None）
    roll_yield: float | None = None
    term_structure: TermStructure | None = None
    seat_net_long_change: float | None = None
    seat_consensus: SeatConsensus | None = None
    net_buy_ratio: float | None = None
    volume_change_pct: float | None = None
    # 卡 9-63：金属 L4（CFTC 净多 / 黄金 ETF 流向）
    cftc_net_long: float | None = None
    etf_gold_flow: float | None = None
    missing: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class FragilityEvidence:
    """卡 9-59：L3.6 三个分位 + ``assessed``（三项都非空才是已核验）。"""

    compression_percentile: float | None = None
    crowding_percentile: float | None = None
    deviation_percentile: float | None = None
    assessed: bool = False


FLOW_EVIDENCE_FIELDS: tuple[str, ...] = (
    "funding_rate",
    "open_interest_change_pct",
    "long_short_ratio",
    "taker_buy_sell_ratio",
)
# 卡 9-60：非加密 L4（capital）三项（美股口径；也是未知资产类的缺省）
CAPITAL_EVIDENCE_FIELDS: tuple[str, ...] = (
    "etf_flow",
    "put_call_ratio",
    "gex_flip_level",
)
# 卡 9-63：商品 L4 六项（`adapters/commodity.py::_capital` 真填的字段）
COMMODITY_CAPITAL_FIELDS: tuple[str, ...] = (
    "roll_yield",
    "term_structure",
    "seat_net_long_change",
    "seat_consensus",
    "net_buy_ratio",
    "volume_change_pct",
)
# 卡 9-63：金属 L4 四项（`adapters/metal.py::_capital` 真填的字段）
METAL_CAPITAL_FIELDS: tuple[str, ...] = (
    "cftc_net_long",
    "etf_gold_flow",
    "net_buy_ratio",
    "volume_change_pct",
)
COMMODITY_ASSET_CLASS = "COMMODITY"
METAL_ASSET_CLASS = "METAL"


def flow_evidence(funding: FundingFlowSnapshot | None) -> FlowEvidence | None:
    """资金面快照 → ``FlowEvidence``（``None`` 进、``None`` 出；缺的字段列进 ``missing``）。"""
    if funding is None:
        return None
    missing = tuple(
        name for name in FLOW_EVIDENCE_FIELDS if getattr(funding, name) is None
    )
    return FlowEvidence(
        funding_rate=funding.funding_rate,
        open_interest_change_pct=funding.open_interest_change_pct,
        long_short_ratio=funding.long_short_ratio,
        taker_buy_sell_ratio=funding.taker_buy_sell_ratio,
        missing=missing,
    )


def _expected_capital_fields(asset_class: str | None) -> tuple[str, ...]:
    """卡 9-63 D1：按资产类决定「应有字段」——`missing` 只列该类真缺的字段。"""
    if asset_class == COMMODITY_ASSET_CLASS:
        return COMMODITY_CAPITAL_FIELDS
    if asset_class == METAL_ASSET_CLASS:
        return METAL_CAPITAL_FIELDS
    return CAPITAL_EVIDENCE_FIELDS


def capital_evidence(
    capital: "CapitalFlow | None", *, asset_class: str | None = None
) -> FlowEvidence | None:
    """卡 9-60/9-63：L4 ``capital`` → ``FlowEvidence``（按资产类定应有字段）。

    ``capital is None`` 或**全字段默认**（= 没提供）→ ``None``（缺数据不造结论，同 8-14 口径）；
    有货的字段一律填（不按资产类裁剪），``missing`` 只列**该资产类应有而缺**的字段（不填 0）。
    """
    if capital is None or capital == CapitalFlow():
        return None
    values: dict[str, object] = {
        "etf_flow": capital.etf_flow,
        "put_call_ratio": capital.put_call_ratio,
        "gex_flip_level": capital.gex_flip_level,
        "roll_yield": capital.roll_yield,
        "term_structure": capital.term_structure,
        "seat_net_long_change": capital.seat_net_long_change,
        "seat_consensus": capital.seat_consensus,
        "net_buy_ratio": capital.net_buy_ratio,
        "volume_change_pct": capital.volume_change_pct,
        "cftc_net_long": capital.cftc_net_long,
        "etf_gold_flow": capital.etf_gold_flow,
    }
    missing = tuple(
        name
        for name in _expected_capital_fields(asset_class)
        if values.get(name) is None
    )
    return FlowEvidence(
        etf_flow=capital.etf_flow,
        put_call_ratio=capital.put_call_ratio,
        gex_flip_level=capital.gex_flip_level,
        roll_yield=capital.roll_yield,
        term_structure=capital.term_structure,
        seat_net_long_change=capital.seat_net_long_change,
        seat_consensus=capital.seat_consensus,
        net_buy_ratio=capital.net_buy_ratio,
        volume_change_pct=capital.volume_change_pct,
        cftc_net_long=capital.cftc_net_long,
        etf_gold_flow=capital.etf_gold_flow,
        missing=missing,
    )


def fragility_evidence(source: FragilityInput | None) -> FragilityEvidence | None:
    """L3.6 输入 → ``FragilityEvidence``（``None`` 进、``None`` 出；三项齐才算 assessed）。"""
    if source is None:
        return None
    assessed = (
        source.compression_percentile is not None
        and source.crowding_percentile is not None
        and source.deviation_percentile is not None
    )
    return FragilityEvidence(
        compression_percentile=source.compression_percentile,
        crowding_percentile=source.crowding_percentile,
        deviation_percentile=source.deviation_percentile,
        assessed=assessed,
    )


LIQUIDATION_WINDOW_HOURS = 24.0


@dataclass(frozen=True, slots=True)
class LiquidationEvidence:
    """卡 9-61：本地清算流窗口聚合（**采样**，9-54 只能实时落盘；缺 → None，不造 0）。"""

    events: int
    long_usd: float
    short_usd: float
    short_share: float | None = None
    window_hours: float = LIQUIDATION_WINDOW_HOURS
    sampled: bool = True


def liquidation_evidence(
    *,
    events: int,
    long_usd: float,
    short_usd: float,
    window_hours: float = LIQUIDATION_WINDOW_HOURS,
) -> LiquidationEvidence | None:
    """原始聚合 → ``LiquidationEvidence``；``events <= 0`` / 金额为负 → ``None``（不造 0）。"""
    if events <= 0 or long_usd < 0.0 or short_usd < 0.0:
        return None
    total = long_usd + short_usd
    share = short_usd / total if total > 0.0 else None
    return LiquidationEvidence(
        events=events,
        long_usd=long_usd,
        short_usd=short_usd,
        short_share=share,
        window_hours=window_hours,
    )


@dataclass(frozen=True, slots=True)
class InventoryEvidence:
    """卡 9-66：交易所仓单 / 库存（日频，商品的「供给端」；缺 → None，不造 0）。"""

    date: str
    warrant: float | None = None
    change: float | None = None
    days: int = 1


def inventory_evidence(
    *, date: str, warrant: float | None, change: float | None, days: int
) -> InventoryEvidence | None:
    """原始仓单点 → ``InventoryEvidence``；日期空 / `days <= 0` / 两项全空 → ``None``（不造 0）。"""
    text = date.strip()
    if not text or days <= 0 or (warrant is None and change is None):
        return None
    return InventoryEvidence(date=text, warrant=warrant, change=change, days=days)
