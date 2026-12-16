"""判定阈值：全部具名、集中管理，可由快照或命令行覆盖。"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, fields, replace
from typing import Any

from structure_sentinel.models.errors import SnapshotValidationError


@dataclass(frozen=True, slots=True)
class Thresholds:
    """五步判定的全部阈值；调参只改这里，业务代码不散落魔数。"""

    priced_probability: float = 0.90
    partial_probability: float = 0.60
    zone_window_pct: float = 1.0
    top_address_concentration: float = 0.50
    squeeze_short_liquidation_share: float = 0.60
    probability_sum_tolerance: float = 0.02
    baseline_probability: float = 0.50
    funding_neutral_band: float = 0.00005
    asymmetry_tolerance: float = 0.05
    # —— 引擎口径（卡 4-2）——
    odds_threshold: float = 1.5
    adx_trend_threshold: float = 25.0
    atr_pct_min: float = 1.0
    atr_pct_max: float = 5.0
    # —— 第 0 层：宏观锚（卡 4-8）——
    us10y_above: float = 4.5
    volume_multiplier: float = 1.5
    retest_tolerance_pct: float = 0.3
    bars_confirmation: int = 2
    # —— 数据质量闸门 ——
    max_staleness_s: float = 60.0
    min_completeness: float = 0.80
    # —— L4/L5 口径（v2.2 补充）——
    base_rate_up: float = 0.45
    base_rate_down: float = 0.45
    base_rate_range: float = 0.10
    min_sustainable_signals: int = 2
    cvd_bearish_below: float = -1e8
    funding_rate_bearish_below: float = -0.01
    funding_rate_bullish_above: float = 0.01
    etf_flow_consecutive_days: int = 3
    # —— 第 10 层：黑天鹅窗口仓位乘数 ——
    blackout_position_multiplier: float = 0.5
    # —— 第 3.6 层：脆弱性状态（卡 7-3，分位统一 0–100）——
    fragility_compression_below: float = 15.0
    fragility_crowding_above: float = 90.0
    fragility_deviation_above: float = 95.0
    fragility_decay_multiplier: float = 1.0
    min_position_multiplier: float = 0.25


DEFAULT_THRESHOLDS = Thresholds()

THRESHOLD_NAMES: frozenset[str] = frozenset(item.name for item in fields(Thresholds))


def resolve_thresholds(overrides: Mapping[str, float] | None) -> Thresholds:
    """把覆盖项合并到默认阈值；未知键直接报错，避免拼写错误静默失效。"""
    if not overrides:
        return DEFAULT_THRESHOLDS
    unknown = sorted(key for key in overrides if key not in THRESHOLD_NAMES)
    if unknown:
        raise SnapshotValidationError(
            "threshold_overrides", f"未知阈值键：{', '.join(unknown)}"
        )
    changes: dict[str, Any] = {key: float(value) for key, value in overrides.items()}
    return replace(DEFAULT_THRESHOLDS, **changes)
