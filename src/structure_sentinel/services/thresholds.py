"""判定阈值：全部具名、集中管理，可由快照或命令行覆盖。"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, fields, replace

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
    changes = {key: float(value) for key, value in overrides.items()}
    return replace(DEFAULT_THRESHOLDS, **changes)
