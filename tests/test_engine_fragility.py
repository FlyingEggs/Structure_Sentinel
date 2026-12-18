"""第 3.6 层：脆弱性状态——只出「标签 + 敞口乘数」，不做方向否决（卡 7-3）。"""

from __future__ import annotations

import pathlib
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from structure_sentinel.engine.layers.fragility import (
    COMPRESSION_AND_CROWDING,
    FRAGILE_DECAY,
    FRAGILE_TENSION,
    HIGH_FRAGILE,
    NO_INPUT,
    OK,
    POSITION_DECAY,
    STABLE,
    TENSION,
    UNKNOWN,
    evaluate_fragility,
)
from structure_sentinel.engine.pipeline import run_pipeline
from structure_sentinel.models.contracts import (
    DEFAULT_CONSTRAINTS,
    DEFAULT_QUALITY,
    EngineInput,
    EventWindow,
    FragilityResult,
    PriceBar,
    TradeState,
)
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.models.market import (
    DecaySide,
    FragilityInput,
    LiquidationZone,
    MarketSnapshot,
)
from structure_sentinel.services.adapters.btc import BTC_PARAMS
from structure_sentinel.services.thresholds import DEFAULT_THRESHOLDS

MODULE = pathlib.Path("src/structure_sentinel/engine/layers/fragility.py")
FORBIDDEN = ("NO_TRADE", "no_trade", "veto", "allowed_directions")

BENIGN = FragilityInput(
    compression_percentile=50.0,
    crowding_percentile=50.0,
    deviation_percentile=50.0,
)
HIGH = FragilityInput(
    compression_percentile=12.0,
    crowding_percentile=91.0,
    deviation_percentile=50.0,
)
TENSION_CASE = FragilityInput(
    compression_percentile=10.0,
    crowding_percentile=50.0,
    deviation_percentile=96.0,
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
NOW = datetime(2025, 12, 10, 20, 30, tzinfo=timezone.utc)
FOMC_WINDOW = EventWindow(
    name="FOMC",
    starts_at=(NOW - timedelta(minutes=5)).isoformat(),
    ends_at=(NOW + timedelta(minutes=5)).isoformat(),
)


def _input(
    *, fragility: FragilityInput | None = None, events: tuple[EventWindow, ...] = ()
) -> EngineInput:
    return EngineInput(
        market=MarketSnapshot(as_of=AS_OF, price=PRICE, zones=ZONES),
        macro=None,
        constraints=DEFAULT_CONSTRAINTS,
        quality=DEFAULT_QUALITY,
        bars=BARS,
        events=events,
        fragility=fragility,
    )


# —— 纯函数：标签 / 乘数 / 证据完整性 ——


def test_missing_input_is_unknown_and_unassessed() -> None:
    """整体缺输入：绝不能冒充 STABLE，标记 UNKNOWN + assessed=False。"""
    assert evaluate_fragility(None) == FragilityResult(
        label=UNKNOWN, position_multiplier=1.0, assessed=False, reason=NO_INPUT
    )


def test_benign_evidence_is_stable() -> None:
    """三项都给了且没触发任何条件 → STABLE（已核验），乘数 1.0。"""
    assert evaluate_fragility(BENIGN) == FragilityResult(
        label=STABLE, position_multiplier=1.0, assessed=True, reason=OK
    )


def test_compression_and_crowding_is_high_fragile() -> None:
    """压缩 且 拥挤 → HIGH_FRAGILE，敞口乘数 0.5，与偏离度无关。"""
    assert evaluate_fragility(HIGH) == FragilityResult(
        label=HIGH_FRAGILE,
        position_multiplier=0.5,
        assessed=True,
        reason=COMPRESSION_AND_CROWDING,
    )


@pytest.mark.parametrize(
    ("compression", "crowding"), [(15.0, 90.0), (0.0, 90.0), (15.0, 100.0)]
)
def test_high_fragile_thresholds_are_inclusive(
    compression: float, crowding: float
) -> None:
    """压缩阈值含等号（≤15）、拥挤阈值含等号（≥90）。"""
    snapshot = FragilityInput(
        compression_percentile=compression,
        crowding_percentile=crowding,
        deviation_percentile=50.0,
    )

    assert evaluate_fragility(snapshot).label == HIGH_FRAGILE


@pytest.mark.parametrize(("compression", "crowding"), [(15.1, 90.0), (15.0, 89.9)])
def test_just_outside_compression_or_crowding_is_not_high(
    compression: float, crowding: float
) -> None:
    """任一条件差一点都不能判 HIGH（否则阈值就形同虚设）。"""
    snapshot = FragilityInput(
        compression_percentile=compression,
        crowding_percentile=crowding,
        deviation_percentile=50.0,
    )

    assert evaluate_fragility(snapshot).label == STABLE


def test_compression_plus_extreme_deviation_is_tension() -> None:
    """单侧条件 + 偏离极高 → FRAGILE_TENSION（0.7），且标签里不出现方向词。"""
    result = evaluate_fragility(TENSION_CASE)

    assert result == FragilityResult(
        label=FRAGILE_TENSION, position_multiplier=0.7, assessed=True, reason=TENSION
    )
    assert "BULL" not in result.label
    assert "BEAR" not in result.label


def test_crowding_plus_extreme_deviation_is_tension() -> None:
    """拥挤 + 偏离极高（不压缩）同样只算 TENSION。"""
    snapshot = FragilityInput(
        compression_percentile=50.0,
        crowding_percentile=92.0,
        deviation_percentile=95.0,
    )

    assert evaluate_fragility(snapshot).label == FRAGILE_TENSION


@pytest.mark.parametrize("deviation", [95.0, 100.0])
def test_deviation_threshold_is_inclusive(deviation: float) -> None:
    snapshot = FragilityInput(
        compression_percentile=10.0,
        crowding_percentile=50.0,
        deviation_percentile=deviation,
    )

    assert evaluate_fragility(snapshot).label == FRAGILE_TENSION


def test_deviation_just_below_threshold_is_not_tension() -> None:
    snapshot = FragilityInput(
        compression_percentile=10.0,
        crowding_percentile=50.0,
        deviation_percentile=94.9,
    )

    assert evaluate_fragility(snapshot).label == STABLE


@pytest.mark.parametrize("decay", ["LONG", "SHORT"])
def test_decay_alone_is_labelled_but_keeps_size_by_default(decay: DecaySide) -> None:
    """只有衰减：标签留痕但默认不惩罚（fragility_decay_multiplier = 1.0）。"""
    snapshot = replace(BENIGN, decay=decay)

    result = evaluate_fragility(snapshot)

    assert result == FragilityResult(
        label=FRAGILE_DECAY,
        position_multiplier=1.0,
        assessed=True,
        reason=POSITION_DECAY,
    )


def test_decay_multiplier_comes_from_thresholds() -> None:
    """调了 fragility_decay_multiplier 就必须生效（不能回落默认 1.0）。"""
    thresholds = replace(DEFAULT_THRESHOLDS, fragility_decay_multiplier=0.8)

    result = evaluate_fragility(replace(BENIGN, decay="LONG"), thresholds)

    assert result.position_multiplier == pytest.approx(0.8)


def test_decay_does_not_mask_higher_states() -> None:
    """衰减不能盖掉 HIGH_FRAGILE（优先级：压缩+拥挤 > 张力 > 衰减）。"""
    snapshot = replace(HIGH, decay="LONG")

    assert evaluate_fragility(snapshot).label == HIGH_FRAGILE


def test_partial_evidence_is_unassessed_but_still_graded() -> None:
    """只给部分分位：仍按已知条件给标签，但 assessed=False（证据不全）。"""
    result = evaluate_fragility(
        FragilityInput(compression_percentile=10.0, crowding_percentile=95.0)
    )

    assert result.label == HIGH_FRAGILE
    assert result.position_multiplier == pytest.approx(0.5)
    assert result.assessed is False


def test_compression_only_is_stable_but_unassessed() -> None:
    """只有压缩（无拥挤/偏离/衰减）：不触发任何状态，但不是"已核验稳定"。"""
    result = evaluate_fragility(FragilityInput(compression_percentile=5.0))

    assert result.label == STABLE
    assert result.assessed is False


@pytest.mark.parametrize(
    ("value", "expected"), [(0.0, STABLE), (100.0, FRAGILE_TENSION)]
)
def test_percentile_bounds_are_accepted(value: float, expected: str) -> None:
    """0 与 100 都是合法分位（区间闭）；极端值按条件给出相应标签。"""
    snapshot = FragilityInput(
        compression_percentile=value,
        crowding_percentile=value,
        deviation_percentile=value,
    )

    result = evaluate_fragility(snapshot)

    assert result.label == expected
    assert result.assessed is True


@pytest.mark.parametrize(
    ("compression", "crowding", "deviation", "expected_field", "expected_value"),
    [
        (-0.1, 50.0, 50.0, "compression_percentile", -0.1),
        (50.0, 100.1, 50.0, "crowding_percentile", 100.1),
        (50.0, 50.0, -1.0, "deviation_percentile", -1.0),
    ],
)
def test_out_of_range_percentile_is_rejected(
    compression: float,
    crowding: float,
    deviation: float,
    expected_field: str,
    expected_value: float,
) -> None:
    """越界分位必须结构化报错（禁止静默当成"不脆弱"）。"""
    snapshot = FragilityInput(
        compression_percentile=compression,
        crowding_percentile=crowding,
        deviation_percentile=deviation,
    )

    with pytest.raises(SnapshotValidationError) as error:
        evaluate_fragility(snapshot)

    assert error.value.field == f"fragility.{expected_field}"
    assert error.value.detail == f"分位必须在 0–100 之间，实际 {expected_value}"


def test_thresholds_are_configurable() -> None:
    """阈值来自 ``Thresholds``：收紧后同一份输入结论会变。"""
    stricter = replace(DEFAULT_THRESHOLDS, fragility_compression_below=5.0)

    assert evaluate_fragility(HIGH).label == HIGH_FRAGILE
    assert evaluate_fragility(HIGH, stricter).label == STABLE


def test_spiral_trigger_only_sets_flag_at_default_multiplier() -> None:
    """卡 8-7：默认 `spiral_position_multiplier=1.0` → 只打 spiral 标记，标签与乘数不变。"""
    baseline = evaluate_fragility(BENIGN)
    result = evaluate_fragility(replace(BENIGN, spiral_trigger=True))

    assert result == FragilityResult(
        label=STABLE,
        position_multiplier=1.0,
        assessed=True,
        reason=OK,
        spiral=True,
    )
    assert baseline.spiral is False
    assert evaluate_fragility(replace(BENIGN, spiral_trigger=False)) == baseline


def test_spiral_trigger_scales_multiplier_from_thresholds() -> None:
    """覆盖 `spiral_position_multiplier` 后螺旋按比例缩敞口，标签不变（只降仓，不改方向）。"""
    thresholds = replace(DEFAULT_THRESHOLDS, spiral_position_multiplier=0.5)

    result = evaluate_fragility(replace(HIGH, spiral_trigger=True), thresholds)

    assert result.label == HIGH_FRAGILE
    assert result.spiral is True
    assert result.position_multiplier == pytest.approx(0.25)
    assert result.assessed is True
    assert result.reason == COMPRESSION_AND_CROWDING


def test_spiral_trigger_on_missing_input_is_false() -> None:
    """整体缺输入（None）时没有 spiral 可言：spiral=False（不猜）。"""
    assert evaluate_fragility(None).spiral is False


# —— 边界：不做方向否决（架构测试） ——


def test_layer_has_no_veto_tokens() -> None:
    """L3.6 只输出乘数：源码里不得出现任何"不交易 / 否决"类关键词。"""
    text = MODULE.read_text(encoding="utf-8")

    leaked = [token for token in FORBIDDEN if token in text]
    assert not leaked, f"fragility.py 出现被禁止的关键词：{leaked}"


# —— 流水线接入：乘数、留痕与叠加 ——


def test_pipeline_skips_fragility_without_input() -> None:
    """没填 fragility：reasoning 写 SKIPPED|NO_INPUT，仓位不变（行为同卡 4-2）。"""
    plan = run_pipeline(_input(), BTC_PARAMS, DEFAULT_THRESHOLDS)

    assert plan.decision == "TRADE"
    assert plan.reasoning["layer_3_6_fragility"] == "SKIPPED|NO_INPUT"
    assert plan.position_size_pct == pytest.approx(0.10)


def test_pipeline_applies_fragility_multiplier() -> None:
    """HIGH_FRAGILE 把仓位乘 0.5，并在 reasoning 留痕；不改方向。"""
    plan = run_pipeline(_input(fragility=HIGH), BTC_PARAMS, DEFAULT_THRESHOLDS)

    assert plan.decision == "TRADE"
    assert plan.direction == "SHORT"
    assert plan.position_size_pct == pytest.approx(0.05)
    assert plan.reasoning["layer_3_6_fragility"] == "HIGH_FRAGILE x0.50"


def test_pipeline_marks_partial_fragility() -> None:
    """证据不全（只有部分分位）：标签照出，但 reasoning 必须带 PARTIAL。"""
    partial = FragilityInput(compression_percentile=10.0, crowding_percentile=95.0)

    plan = run_pipeline(_input(fragility=partial), BTC_PARAMS, DEFAULT_THRESHOLDS)

    assert plan.reasoning["layer_3_6_fragility"] == "HIGH_FRAGILE x0.50|PARTIAL"


def test_pipeline_combines_tail_and_fragility_multipliers() -> None:
    """L10 × L3.6 同时命中：0.5 × 0.5 = 0.25（两处理由各自留痕）。"""
    plan = run_pipeline(
        _input(fragility=HIGH, events=(FOMC_WINDOW,)),
        BTC_PARAMS,
        DEFAULT_THRESHOLDS,
        trade_state=TradeState(),
        now=NOW,
    )

    assert plan.position_size_pct == pytest.approx(0.025)
    assert plan.reasoning["layer_10_tail_risk"] == "multiplier=0.50"
    assert plan.reasoning["layer_3_6_fragility"] == "HIGH_FRAGILE x0.50"


def test_combined_multiplier_respects_floor() -> None:
    """合成乘数不得跌破 ``min_position_multiplier``（防止叠乘成不疼不痒的仓位）。"""
    thresholds = replace(DEFAULT_THRESHOLDS, min_position_multiplier=0.4)

    plan = run_pipeline(
        _input(fragility=HIGH, events=(FOMC_WINDOW,)),
        BTC_PARAMS,
        thresholds,
        trade_state=TradeState(),
        now=NOW,
    )

    assert plan.position_size_pct == pytest.approx(0.04)


def test_fragility_never_blocks_a_trade() -> None:
    """脆弱性再高也只能缩仓：decision 仍是 TRADE，且没有任何不交易理由。"""
    plan = run_pipeline(_input(fragility=HIGH), BTC_PARAMS, DEFAULT_THRESHOLDS)

    assert plan.decision == "TRADE"
    assert plan.no_trade_reason is None
    assert plan.stop_loss is not None
    assert plan.take_profit is not None
