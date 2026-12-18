"""市场快照输入模型：五步分析依赖的原始事实。

约定：
- ``side="long"``：多单清算区，被触发时产生**卖出**推力，位于现价下方。
- ``side="short"``：空单清算区，被触发时产生**买入**推力，位于现价上方。
- ``consumed_ratio``：表达“燃料是消耗品”，已被扫过的比例不再计入推力。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

ZoneSide = Literal["long", "short"]
ScenarioLabel = Literal["hot", "inline", "cold"]
FuelQuality = Literal["HIGH", "MEDIUM", "LOW"]
# 燃料来源（卡 7-2 Phase 2）：审计必须能分开"真清算热图"与"成交密集区代理"
FuelSource = Literal["snapshot", "volume_profile", "coinglass"]
# 燃料形态（卡 8-6）：燃料是**怎么形成**的，决定 L3 的解读规则（8-7 才消费）。
# `source` 记「哪来的」，`fuel_type` 记「怎么解读」，两者互不替代。
# `UNKNOWN` = 未标注（本卡默认值）——绝不拿它冒充任一形态。
FuelType = Literal[
    "UNKNOWN",
    "FORCED_LIQUIDATION",
    "GAMMA_HEDGE",
    "SEAT_SQUEEZE",
    "PASSIVE_FLOW",
]

ZONE_SIDES: tuple[ZoneSide, ...] = ("long", "short")
SCENARIO_LABELS: tuple[ScenarioLabel, ...] = ("hot", "inline", "cold")
FUEL_SOURCES: tuple[FuelSource, ...] = ("snapshot", "volume_profile", "coinglass")
FUEL_SOURCE_VOLUME_PROFILE: FuelSource = "volume_profile"
FUEL_TYPES: tuple[FuelType, ...] = (
    "UNKNOWN",
    "FORCED_LIQUIDATION",
    "GAMMA_HEDGE",
    "SEAT_SQUEEZE",
    "PASSIVE_FLOW",
)
FUEL_TYPE_UNKNOWN: FuelType = "UNKNOWN"

RATIO_MIN = 0.0
RATIO_MAX = 1.0


@dataclass(frozen=True, slots=True)
class LiquidationZone:
    """清算热图上的一个清算集群。"""

    price: float
    notional_usd: float
    side: ZoneSide
    consumed_ratio: float = RATIO_MIN
    top_address_share: float | None = None
    # 燃料质量与来源（v2.2）：GEX/席位等异构数据源填写，供加权与审计
    quality: FuelQuality = "MEDIUM"
    source: str = "unknown"
    # 燃料形态（卡 8-6）：由 adapter 标注、L3（8-7）按形态解读；缺省 = 未标注
    fuel_type: FuelType = FUEL_TYPE_UNKNOWN

    @property
    def remaining_usd(self) -> float:
        """剩余（尚未被消耗的）清算燃料。"""
        return self.notional_usd * (RATIO_MAX - self.consumed_ratio)


@dataclass(frozen=True, slots=True)
class FundingFlowSnapshot:
    """资金流向快照：费率、爆仓结构、CVD 与 ETF 流向。

    卡 7-2：免费源（Binance 合约公共端点）**没有**「强平占比」与「ETF 净流入」，
    所以这两组字段改为 Optional —— 缺失时 ``classify_flow`` 必须降级成
    ``conflict``（"缺 X，无法定性"），**禁止**拿 0 冒充"无流入"。

    新增的 OI / 多空比 / taker 买卖比是免费源额外给的事实，
    当前只进 ``reasons``（人工复核用），**不参与判定**——阈值怎么定要先有回测数据。
    """

    funding_rate: float | None = None
    short_liquidation_share: float | None = None
    cvd: float | None = None
    etf_net_flow_usd: float | None = None
    etf_net_flow_positive_days: int | None = None
    # —— 卡 7-2：免费合约源额外可得的事实（进 reasons，不进判定）——
    open_interest_usd: float | None = None
    open_interest_change_pct: float | None = None
    long_short_ratio: float | None = None
    taker_buy_sell_ratio: float | None = None
    # ``cvd`` 是否来自 taker 买卖差代理（免费源拿不到逐笔 CVD），审计要看这个
    cvd_proxy: bool = False


@dataclass(frozen=True, slots=True)
class EventPricing:
    """事件定价快照：市场已经消化了多少。"""

    event: str
    consensus_expected: float
    market_implied_probability: float
    consensus_dispersion: float = 0.0
    actual: float | None = None


@dataclass(frozen=True, slots=True)
class Scenario:
    """一个离散情景及其价格区间。"""

    label: ScenarioLabel
    probability: float
    price_low: float
    price_high: float


@dataclass(frozen=True, slots=True)
class MarketSnapshot:
    """一次事件窗口的完整输入。"""

    as_of: str
    price: float
    change_24h_pct: float = 0.0
    event: EventPricing | None = None
    funding: FundingFlowSnapshot | None = None
    zones: tuple[LiquidationZone, ...] = ()
    scenarios: tuple[Scenario, ...] = ()
    threshold_overrides: dict[str, float] | None = None


# 第 3.6 层（卡 7-3）：持仓"衰减"只允许三态，禁止「有方向但 flag=False」这种自相矛盾的组合
DecaySide = Literal["LONG", "SHORT", "NONE"]
FRAGILITY_PERCENTILE_MIN = 0.0
FRAGILITY_PERCENTILE_MAX = 100.0
RevisionDirection = Literal["UP", "DOWN", "STABLE"]
CashFlowVisibility = Literal["HIGH", "MEDIUM", "LOW"]


@dataclass(frozen=True, slots=True)
class FragilityInput:
    """第 3.6 层输入：脆弱性三项历史分位（统一 0–100，与 ``volatility_percentile`` 同单位）。

    三项都可以为 ``None``：拿不到就不猜（引擎层降级成 ``assessed=False``），
    绝不用 0 或 50 冒充"正常"。
    """

    compression_percentile: float | None = None
    crowding_percentile: float | None = None
    deviation_percentile: float | None = None
    decay: DecaySide = "NONE"
    data_source: str = "unknown"
    # 卡 8-6：流动性/保证金螺旋触发器（缺项 = 没测，不猜；8-7 才消费）。
    # 注意 None 与 False 语义不同：None=没测，False=测了没有。
    spiral_trigger: bool | None = None


@dataclass(frozen=True, slots=True)
class FundamentalAnchor:
    """基本面锚（卡 8-6）：股票等有基本面锚的品种的长期定价参考。

    四个字段全部 ``| None = None`` —— 缺项 = 不判（8-7 的锚定校验遇到 ``None`` 必须走
    ``UNKNOWN`` 分支，**不改**任何赔率门槛或仓位乘数）。禁止用 0 / 50 冒充"中性"。
    ``valuation_percentile`` 与 ``FragilityInput`` 的分位同单位（0–100）。
    """

    valuation_percentile: float | None = None
    earnings_revision_direction: RevisionDirection | None = None
    analyst_target_dispersion: float | None = None
    cash_flow_visibility: CashFlowVisibility | None = None
