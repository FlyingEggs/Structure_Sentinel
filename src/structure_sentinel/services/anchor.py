"""L3.5：Gamma regime 推导 + 基本面锚定校验（卡 8-7；只出状态，不做方向否决）。

三个纯函数：

- ``gamma_regime(price, gex_flip_level)``：价格在 gamma flip 上方 = 正 Gamma（做市商逆势对冲、
  墙是压制）；下方 = 负 Gamma（顺势对冲、上方 Call Wall 变成加速触发位）；缺 flip 或恰好等于 → ``UNKNOWN``。
- ``upside_wall_factor(fuel_type, gamma_regime, thresholds)``：上方墙推力密度乘数（只有 GAMMA_HEDGE
  才按 regime 打折/放大，默认阈值 1.0 = 中性）——L3（asymmetry_ratio）与 L5（不对称度）共用同一口径。
- ``evaluate_anchor(direction, anchor, thresholds)``：把「燃料方向」与「基本面锚」对照，
  只回答「打架不打架」：同向 ``ALIGNED`` / 反向 ``CONFLICT`` / 说不清 ``UNKNOWN``。
  **本模块只出状态**：不产生早退、不改方向许可——门槛与仓位由流水线按 ``Thresholds`` 的默认中性倍率处理。

缺数据一律不猜：无锚 / 无信号 / 两个信号打架 / 方向不是 LONG/SHORT → ``UNKNOWN``。
"""

from __future__ import annotations

from typing import Literal

from structure_sentinel.models.analysis import AnchorStatus, AnchorVerdict, GammaRegime
from structure_sentinel.models.contracts import Direction
from structure_sentinel.models.market import (
    FuelType,
    FundamentalAnchor,
    RevisionDirection,
)
from structure_sentinel.services.thresholds import DEFAULT_THRESHOLDS, Thresholds

AnchorBias = Literal["BULLISH", "BEARISH"]
NEUTRAL_FACTOR = 1.0

REASON_NO_DIRECTION = "方向不是 LONG/SHORT，无法对照"
REASON_NO_ANCHOR = "缺基本面锚"
REASON_NO_SIGNAL = "锚未给出方向信号（估值居中 / 修正稳定 / 缺项）"
REASON_CONFLICTING_SIGNALS = "估值与盈利修正信号冲突，不猜"


def gamma_regime(price: float, gex_flip_level: float | None) -> GammaRegime:
    """价格在 gamma flip 上方 = 正 Gamma；下方 = 负 Gamma；缺值或恰好等于 → ``UNKNOWN``。"""
    if gex_flip_level is None:
        return "UNKNOWN"
    if price > gex_flip_level:
        return "POSITIVE"
    if price < gex_flip_level:
        return "NEGATIVE"
    return "UNKNOWN"


def upside_wall_factor(
    fuel_type: FuelType,
    regime: GammaRegime,
    thresholds: Thresholds = DEFAULT_THRESHOLDS,
) -> float:
    """上方墙推力密度乘数（卡 8-7）：只有 GAMMA_HEDGE 才按 regime 打折/放大。

    正 Gamma（<1）：Call Wall 是压制，压低“上方推力”读数；负 Gamma（>1）：上方墙是加速触发位。
    非 GAMMA_HEDGE、UNKNOWN、或默认阈值 1.0 时不改变既有读数。
    """
    if fuel_type != "GAMMA_HEDGE":
        return NEUTRAL_FACTOR
    if regime == "POSITIVE":
        return thresholds.gamma_positive_wall_factor
    if regime == "NEGATIVE":
        return thresholds.gamma_negative_wall_factor
    return NEUTRAL_FACTOR


def evaluate_anchor(
    direction: Direction,
    anchor: FundamentalAnchor | None,
    thresholds: Thresholds = DEFAULT_THRESHOLDS,
) -> AnchorVerdict:
    """把「燃料方向」与「基本面锚」对照：同向 ``ALIGNED`` / 反向 ``CONFLICT`` / 说不清 ``UNKNOWN``。"""
    if direction not in ("LONG", "SHORT"):
        return AnchorVerdict(status="UNKNOWN", reasons=(REASON_NO_DIRECTION,))
    if anchor is None:
        return AnchorVerdict(status="UNKNOWN", reasons=(REASON_NO_ANCHOR,))
    signals = _signals(anchor, thresholds)
    if not signals:
        return AnchorVerdict(status="UNKNOWN", reasons=(REASON_NO_SIGNAL,))
    biases = {bias for bias, _ in signals}
    if len(biases) > 1:
        return AnchorVerdict(status="UNKNOWN", reasons=(REASON_CONFLICTING_SIGNALS,))
    bias = biases.pop()
    aligned = (bias == "BULLISH" and direction == "LONG") or (
        bias == "BEARISH" and direction == "SHORT"
    )
    status: AnchorStatus = "ALIGNED" if aligned else "CONFLICT"
    return AnchorVerdict(status=status, reasons=tuple(text for _, text in signals))


def _signals(
    anchor: FundamentalAnchor, thresholds: Thresholds
) -> tuple[tuple[AnchorBias, str], ...]:
    """从估值分位与盈利修正方向提取信号；没有信号返回空元组（不猜）。"""
    found: list[tuple[AnchorBias, str]] = []
    found.extend(_valuation_signal(anchor.valuation_percentile, thresholds))
    found.extend(_revision_signal(anchor.earnings_revision_direction))
    return tuple(found)


def _valuation_signal(
    percentile: float | None, thresholds: Thresholds
) -> list[tuple[AnchorBias, str]]:
    """估值分位：≤便宜线偏多、≥昂贵线偏空、中间区间不给信号。"""
    if percentile is None:
        return []
    if percentile <= thresholds.anchor_valuation_cheap_below:
        return [
            (
                "BULLISH",
                f"估值分位 {percentile:g} ≤ {thresholds.anchor_valuation_cheap_below:g}（便宜）",
            )
        ]
    if percentile >= thresholds.anchor_valuation_expensive_above:
        return [
            (
                "BEARISH",
                f"估值分位 {percentile:g} ≥ {thresholds.anchor_valuation_expensive_above:g}（贵）",
            )
        ]
    return []


def _revision_signal(
    revision: RevisionDirection | None,
) -> list[tuple[AnchorBias, str]]:
    """盈利修正方向：UP 偏多 / DOWN 偏空 / STABLE 或缺项不给信号。"""
    if revision == "UP":
        return [("BULLISH", "盈利修正方向 UP")]
    if revision == "DOWN":
        return [("BEARISH", "盈利修正方向 DOWN")]
    return []
