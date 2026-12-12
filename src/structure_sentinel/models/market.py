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

ZONE_SIDES: tuple[ZoneSide, ...] = ("long", "short")
SCENARIO_LABELS: tuple[ScenarioLabel, ...] = ("hot", "inline", "cold")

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

    @property
    def remaining_usd(self) -> float:
        """剩余（尚未被消耗的）清算燃料。"""
        return self.notional_usd * (RATIO_MAX - self.consumed_ratio)


@dataclass(frozen=True, slots=True)
class FundingFlowSnapshot:
    """资金流向快照：费率、爆仓结构、CVD 与 ETF 流向。"""

    funding_rate: float
    short_liquidation_share: float
    cvd: float
    etf_net_flow_usd: float
    etf_net_flow_positive_days: int = 0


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
