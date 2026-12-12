"""编排接线：`build_panel` 必须把每个参数原样喂给五个步骤。

黄金样本对阈值不敏感（事件已被 94% 定价），所以「丢掉 thresholds」「跳过 None 判断」
这类变异体在上面那套端到端用例里**活得好好的**。这里用一份**对阈值敏感**的合成快照
把接线钉死：面板的每一节必须等于"用同一份阈值直接调用那一步"的结果。
"""

from __future__ import annotations

from structure_sentinel.models.analysis import OddsInputs
from structure_sentinel.models.market import (
    EventPricing,
    FundingFlowSnapshot,
    LiquidationZone,
    MarketSnapshot,
)
from structure_sentinel.services.event_pricing import classify_event_pricing
from structure_sentinel.services.fuel_structure import analyze_fuel
from structure_sentinel.services.funding_flow import classify_flow
from structure_sentinel.services.odds import assess_odds
from structure_sentinel.services.panel import build_panel
from structure_sentinel.services.scenarios import evaluate_scenarios
from structure_sentinel.services.thresholds import resolve_thresholds

PRICE = 100.0
ZONES = (
    LiquidationZone(price=110.0, notional_usd=100_000_000.0, side="short"),
    LiquidationZone(price=90.0, notional_usd=400_000_000.0, side="long"),
)
EVENT = EventPricing(
    event="CPI",
    consensus_expected=0.3,
    market_implied_probability=0.95,
    consensus_dispersion=0.02,
)
FUNDING = FundingFlowSnapshot(
    funding_rate=-0.02,
    short_liquidation_share=0.7,
    cvd=-2.0e8,
    etf_net_flow_usd=-1.0e7,
)
# 阈值整体上调：0.95 落在 0.99 之下 → 定价结论随之改变
OVERRIDES = {"priced_probability": 0.99, "partial_probability": 0.98}


def _snapshot(
    *,
    event: EventPricing | None = EVENT,
    funding: FundingFlowSnapshot | None = FUNDING,
    threshold_overrides: dict[str, float] | None = OVERRIDES,
) -> MarketSnapshot:
    """构造对阈值敏感的快照；只允许覆盖与本文件相关的三个字段。"""
    return MarketSnapshot(
        as_of="2026-01-06T00:00:00Z",
        price=PRICE,
        change_24h_pct=-1.5,
        event=event,
        funding=funding,
        zones=ZONES,
        threshold_overrides=threshold_overrides,
    )


def test_panel_sections_equal_individual_steps() -> None:
    """每一节都必须等于"用同一份阈值直接调用那一步"的结果。"""
    snapshot = _snapshot()
    thresholds = resolve_thresholds(snapshot.threshold_overrides)

    panel = build_panel(snapshot)

    assert panel.pricing == classify_event_pricing(EVENT, thresholds)
    assert panel.flow == classify_flow(FUNDING, thresholds)
    assert panel.fuel == analyze_fuel(ZONES, PRICE, thresholds)
    assert panel.scenarios == evaluate_scenarios(snapshot.scenarios, PRICE, thresholds)


def test_panel_odds_use_same_thresholds_and_inputs() -> None:
    """赔率必须用同一份阈值与同一批上游结论（少传一个就会算出不同结果）。"""
    snapshot = _snapshot()
    thresholds = resolve_thresholds(snapshot.threshold_overrides)
    panel = build_panel(snapshot)

    expected = assess_odds(
        OddsInputs(
            price=PRICE,
            change_24h_pct=-1.5,
            pricing=classify_event_pricing(EVENT, thresholds),
            fuel=analyze_fuel(ZONES, PRICE, thresholds),
            flow=classify_flow(FUNDING, thresholds),
            scenarios=evaluate_scenarios(snapshot.scenarios, PRICE, thresholds),
        ),
        thresholds,
    )

    assert panel.odds == expected


def test_overrides_change_the_result() -> None:
    """同一份输入、只改阈值 → 定价结论必须变（证明阈值确实传进去了）。"""
    default_panel = build_panel(_snapshot(threshold_overrides=None))
    strict_panel = build_panel(_snapshot())

    assert default_panel.pricing is not None
    assert strict_panel.pricing is not None
    assert default_panel.pricing.kind == "priced"
    assert strict_panel.pricing.kind != "priced"


def test_missing_event_and_funding_are_skipped() -> None:
    """没有事件/资金数据时两步跳过，而不是拿 None 去调用判定函数。"""
    panel = build_panel(_snapshot(event=None, funding=None))

    assert panel.pricing is None
    assert panel.flow is None
    assert panel.fuel == analyze_fuel(ZONES, PRICE, resolve_thresholds(OVERRIDES))


def test_panel_carries_snapshot_identity_and_disclaimer() -> None:
    """编排层必须原样带出快照标识与免责声明。"""
    snapshot = _snapshot()

    panel = build_panel(snapshot)

    assert panel.as_of == snapshot.as_of
    assert panel.price == PRICE
    assert panel.disclaimer
