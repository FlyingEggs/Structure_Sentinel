"""卡 8-7：`services/anchor.py` —— Gamma regime 推导 + L3.5 基本面锚定校验。"""

from __future__ import annotations

import pathlib

import pytest

from structure_sentinel.models.analysis import AnchorStatus, AnchorVerdict, GammaRegime
from structure_sentinel.models.contracts import Direction
from structure_sentinel.models.market import FuelType, FundamentalAnchor
from structure_sentinel.services.anchor import (
    REASON_CONFLICTING_SIGNALS,
    REASON_NO_ANCHOR,
    REASON_NO_DIRECTION,
    REASON_NO_SIGNAL,
    evaluate_anchor,
    gamma_regime,
    upside_wall_factor,
)
from structure_sentinel.services.thresholds import Thresholds

MODULE = pathlib.Path("src/structure_sentinel/services/anchor.py")
FORBIDDEN = ("NO_TRADE", "no_trade", "veto", "allowed_directions")

PRICE = 100.0
FLIP_BELOW = 95.0
FLIP_ABOVE = 105.0
CHEAP = 10.0
EXPENSIVE = 92.0
MIDDLE = 50.0
TWO_SIGNALS = 2


# —— gamma_regime 推导 ——


@pytest.mark.parametrize(
    ("price", "flip", "expected"),
    [
        (PRICE, FLIP_BELOW, "POSITIVE"),
        (PRICE, FLIP_ABOVE, "NEGATIVE"),
        (PRICE, PRICE, "UNKNOWN"),
        (PRICE, None, "UNKNOWN"),
    ],
)
def test_gamma_regime_matrix(
    price: float, flip: float | None, expected: GammaRegime
) -> None:
    """价格在 flip 上方=正 Gamma；下方=负 Gamma；缺 flip 或恰好等于 → UNKNOWN（不猜）。"""
    assert gamma_regime(price, flip) == expected


def test_gamma_regime_boundary_is_unknown() -> None:
    """边界（price == flip）必须 UNKNOWN：正负 Gamma 在这个点上没有定义。"""
    assert gamma_regime(PRICE, PRICE) == "UNKNOWN"


# —— upside_wall_factor：L3 比值与 L5 不对称度共用的上方墙乘数 ——


@pytest.mark.parametrize(
    ("fuel_type", "regime", "expected"),
    [
        ("FORCED_LIQUIDATION", "POSITIVE", 1.0),
        ("FORCED_LIQUIDATION", "NEGATIVE", 1.0),
        ("UNKNOWN", "NEGATIVE", 1.0),
        ("GAMMA_HEDGE", "POSITIVE", 0.5),
        ("GAMMA_HEDGE", "NEGATIVE", 2.0),
        ("GAMMA_HEDGE", "UNKNOWN", 1.0),
    ],
)
def test_upside_wall_factor_matrix(
    fuel_type: FuelType, regime: GammaRegime, expected: float
) -> None:
    """只有 GAMMA_HEDGE 才按 regime 读阈值；非 GEX 与 UNKNOWN 恒 1.0（默认中性）。"""
    thresholds = Thresholds(
        gamma_positive_wall_factor=0.5, gamma_negative_wall_factor=2.0
    )

    assert upside_wall_factor(fuel_type, regime, thresholds) == pytest.approx(expected)


def test_upside_wall_factor_defaults_to_neutral_thresholds() -> None:
    """不传阈值（默认 1.0）时任何形态/regime 都是 1.0 —— 默认关闭。"""
    assert upside_wall_factor("GAMMA_HEDGE", "POSITIVE") == pytest.approx(1.0)
    assert upside_wall_factor("GAMMA_HEDGE", "NEGATIVE") == pytest.approx(1.0)


# —— evaluate_anchor：缺项与不猜 ——


def test_none_direction_is_unknown() -> None:
    """方向不是 LONG/SHORT（如 NONE）→ UNKNOWN：不对没有方向的结论做锚定校验。"""
    verdict = evaluate_anchor("NONE", FundamentalAnchor(valuation_percentile=CHEAP))

    assert verdict == AnchorVerdict(status="UNKNOWN", reasons=(REASON_NO_DIRECTION,))


def test_missing_anchor_is_unknown() -> None:
    """没有基本面锚 → UNKNOWN（不改任何数值）。"""
    assert evaluate_anchor("LONG", None) == AnchorVerdict(
        status="UNKNOWN", reasons=(REASON_NO_ANCHOR,)
    )


def test_empty_anchor_is_unknown() -> None:
    """四个字段全缺 → 无信号 → UNKNOWN（缺数据不猜）。"""
    assert evaluate_anchor("SHORT", FundamentalAnchor()).status == "UNKNOWN"


def test_middle_valuation_and_stable_revision_are_no_signal() -> None:
    """估值居中 + 修正 STABLE → 没有方向信号 ⇒ UNKNOWN（不把“中性”当信号）。"""
    anchor = FundamentalAnchor(
        valuation_percentile=MIDDLE, earnings_revision_direction="STABLE"
    )

    assert evaluate_anchor("LONG", anchor) == AnchorVerdict(
        status="UNKNOWN", reasons=(REASON_NO_SIGNAL,)
    )


def test_conflicting_signals_are_unknown() -> None:
    """估值便宜（偏多）与盈利修正 DOWN（偏空）打架 ⇒ UNKNOWN，不猜哪边赢。"""
    anchor = FundamentalAnchor(
        valuation_percentile=CHEAP, earnings_revision_direction="DOWN"
    )

    assert evaluate_anchor("LONG", anchor) == AnchorVerdict(
        status="UNKNOWN", reasons=(REASON_CONFLICTING_SIGNALS,)
    )


# —— evaluate_anchor：对齐 / 冲突矩阵 ——


@pytest.mark.parametrize(
    ("direction", "anchor", "expected"),
    [
        ("LONG", FundamentalAnchor(valuation_percentile=CHEAP), "ALIGNED"),
        ("SHORT", FundamentalAnchor(valuation_percentile=CHEAP), "CONFLICT"),
        ("SHORT", FundamentalAnchor(valuation_percentile=EXPENSIVE), "ALIGNED"),
        ("LONG", FundamentalAnchor(valuation_percentile=EXPENSIVE), "CONFLICT"),
        ("LONG", FundamentalAnchor(earnings_revision_direction="UP"), "ALIGNED"),
        ("LONG", FundamentalAnchor(earnings_revision_direction="DOWN"), "CONFLICT"),
        ("SHORT", FundamentalAnchor(earnings_revision_direction="DOWN"), "ALIGNED"),
        ("SHORT", FundamentalAnchor(earnings_revision_direction="UP"), "CONFLICT"),
        (
            "LONG",
            FundamentalAnchor(
                valuation_percentile=CHEAP, earnings_revision_direction="UP"
            ),
            "ALIGNED",
        ),
        (
            "SHORT",
            FundamentalAnchor(
                valuation_percentile=EXPENSIVE, earnings_revision_direction="DOWN"
            ),
            "ALIGNED",
        ),
    ],
)
def test_anchor_alignment_matrix(
    direction: Direction, anchor: FundamentalAnchor, expected: AnchorStatus
) -> None:
    """同向（便宜/上修 vs 多，贵/下修 vs 空）→ ALIGNED；反向 → CONFLICT。"""
    assert evaluate_anchor(direction, anchor).status == expected


def test_valuation_boundaries_are_inclusive_and_read_from_thresholds() -> None:
    """分位边界含等号且来自 Thresholds；越界一格就不再给信号（中间区间不给方向）。"""
    thresholds = Thresholds(
        anchor_valuation_cheap_below=CHEAP,
        anchor_valuation_expensive_above=EXPENSIVE,
    )

    cheap = evaluate_anchor(
        "LONG", FundamentalAnchor(valuation_percentile=CHEAP), thresholds
    )
    expensive = evaluate_anchor(
        "LONG", FundamentalAnchor(valuation_percentile=EXPENSIVE), thresholds
    )
    just_inside_cheap = evaluate_anchor(
        "LONG", FundamentalAnchor(valuation_percentile=CHEAP + 1.0), thresholds
    )
    just_inside_expensive = evaluate_anchor(
        "LONG", FundamentalAnchor(valuation_percentile=EXPENSIVE - 1.0), thresholds
    )

    assert cheap.status == "ALIGNED"
    assert expensive.status == "CONFLICT"
    assert just_inside_cheap.status == "UNKNOWN"
    assert just_inside_expensive.status == "UNKNOWN"


def test_reasons_carry_each_signal_text() -> None:
    """两个同向信号都要写进 reasons（逐字钉死文案与顺序，审计要看得出依据）。"""
    anchor = FundamentalAnchor(
        valuation_percentile=CHEAP, earnings_revision_direction="UP"
    )

    verdict = evaluate_anchor("LONG", anchor)

    assert len(verdict.reasons) == TWO_SIGNALS
    assert verdict.reasons == ("估值分位 10 ≤ 20（便宜）", "盈利修正方向 UP")


def test_down_revision_reason_text_is_exact() -> None:
    """DOWN 方向的文案同样逐字钉死（大小写/拼写漂移必须被发现）。"""
    verdict = evaluate_anchor(
        "SHORT", FundamentalAnchor(earnings_revision_direction="DOWN")
    )

    assert verdict.reasons == ("盈利修正方向 DOWN",)


def test_expensive_valuation_reason_text_is_exact() -> None:
    """昂贵侧（BEARISH）文案逐字钉死。"""
    verdict = evaluate_anchor("LONG", FundamentalAnchor(valuation_percentile=EXPENSIVE))

    assert verdict.reasons == ("估值分位 92 ≥ 80（贵）",)


# —— 边界：只出状态，不做方向否决 ——


def test_anchor_module_has_no_veto_tokens() -> None:
    """L3.5 只输出状态：源码里不得出现任何“不交易 / 否决”类关键词。"""
    text = MODULE.read_text(encoding="utf-8")

    assert [token for token in FORBIDDEN if token in text] == []
