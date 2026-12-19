"""卡 9-6：5 个中性乘数在「没有触发输入」的回放下必须对 ``TradePlan`` 零影响。

为什么要有它（见 ``docs/reports/card-9-6-inert-knobs-calibration.md``）：

- 卡 8-7 引入 5 个默认 1.0 的旋钮（L3 形态 / L3.5 锚定 / L3.6 螺旋）；
- 历史回放（``services/backtest_inputs.py``）只产 ``market`` + ``bars``：没有 ``capital.gex_flip_level``、
  没有 ``GAMMA_HEDGE`` 分区、没有 ``FundamentalAnchor``、没有 ``spiral_trigger``
  → 5 个旋钮一律走「中性」分支，任何网格取值读数都**逐字段相同**（校准无从区分）；
- 本测试把「无输入 → 不敏感」钉住。**将来把 GEX / 锚定 / 螺旋数据接进回放后，本测试会失败**——
  那正是「可以开始校准这 5 个旋钮」的信号，届时按新卡重校准并更新本测试。
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from structure_sentinel.engine.pipeline import run_pipeline
from structure_sentinel.models.contracts import (
    DEFAULT_CONSTRAINTS,
    DEFAULT_QUALITY,
    CapitalFlow,
    EngineInput,
    PriceBar,
)
from structure_sentinel.models.market import LiquidationZone, MarketSnapshot
from structure_sentinel.services.adapters.btc import BTC_PARAMS
from structure_sentinel.services.thresholds import (
    DEFAULT_THRESHOLDS,
    resolve_thresholds,
)

AS_OF = "2025-12-10T20:30:00Z"
PRICE = 100.0
ZONES = (
    LiquidationZone(price=110.0, notional_usd=100_000_000.0, side="short"),
    LiquidationZone(price=90.0, notional_usd=400_000_000.0, side="long"),
)
BARS = (
    PriceBar(close=100.2, volume=100.0),
    PriceBar(close=100.1, volume=100.0),
    PriceBar(close=99.9, volume=300.0),
)
NEUTRAL_KNOBS = (
    "gamma_positive_wall_factor",
    "gamma_negative_wall_factor",
    "anchor_conflict_odds_multiplier",
    "anchor_conflict_position_multiplier",
    "spiral_position_multiplier",
)


def _input(
    *,
    zones: tuple[LiquidationZone, ...] = ZONES,
    capital: CapitalFlow | None = None,
) -> EngineInput:
    return EngineInput(
        market=MarketSnapshot(as_of=AS_OF, price=PRICE, zones=zones),
        constraints=DEFAULT_CONSTRAINTS,
        quality=DEFAULT_QUALITY,
        bars=BARS,
        capital=capital,
    )


def test_baseline_replay_input_is_a_trade() -> None:
    """基线本身必须是 TRADE（否则「不敏感」只是在比两个 NO_TRADE）。"""
    plan = run_pipeline(_input(), BTC_PARAMS, DEFAULT_THRESHOLDS)

    assert plan.decision == "TRADE"
    assert plan.direction == "SHORT"


@pytest.mark.parametrize("field", NEUTRAL_KNOBS)
@pytest.mark.parametrize("value", [0.0, 0.5, 2.0, 100.0])
def test_neutral_multipliers_are_inert_without_their_inputs(
    field: str, value: float
) -> None:
    """回放没有触发输入（fuel_type=UNKNOWN / anchor=None / 无 fragility）→ 5 个旋钮取任何值都不改计划。"""
    baseline = run_pipeline(_input(), BTC_PARAMS, DEFAULT_THRESHOLDS)
    tuned = resolve_thresholds({field: value})

    assert run_pipeline(_input(), BTC_PARAMS, tuned) == baseline


def test_gamma_wall_factor_bites_when_inputs_exist() -> None:
    """正向对照：给定 `GAMMA_HEDGE` 分区 + 负 Gamma（price < gex_flip_level），旋钮确实改变计划。

    证明「不敏感」只是缺输入，不是线没接。
    """
    gamma_zones = tuple(replace(zone, fuel_type="GAMMA_HEDGE") for zone in ZONES)
    gamma_input = _input(
        zones=gamma_zones,
        capital=CapitalFlow(gex_flip_level=105.0),
    )
    baseline = run_pipeline(gamma_input, BTC_PARAMS, DEFAULT_THRESHOLDS)
    tuned = replace(DEFAULT_THRESHOLDS, gamma_negative_wall_factor=2.0)

    assert run_pipeline(gamma_input, BTC_PARAMS, tuned) != baseline
