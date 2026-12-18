"""阈值解析：覆盖合并、未知键与空覆盖的边界。"""

from __future__ import annotations

import pytest

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.thresholds import (
    DEFAULT_THRESHOLDS,
    resolve_thresholds,
)

# 卡 7-6：赚赔比下限的文档默认值（引擎口径，跨品种）
EXPECTED_MIN_REWARD_RISK = 1.5


def test_min_reward_risk_default_and_override() -> None:
    """R:R 下限默认 1.5，且能被阈值覆盖（口径与 `odds_threshold` 同类）。"""
    assert DEFAULT_THRESHOLDS.min_reward_risk == EXPECTED_MIN_REWARD_RISK

    resolved = resolve_thresholds({"min_reward_risk": 2.0})

    assert resolved.min_reward_risk == pytest.approx(2.0)
    assert resolved.odds_threshold == DEFAULT_THRESHOLDS.odds_threshold


def test_unknown_keys_report_exact_field_and_detail() -> None:
    """未知阈值键必须按字母序列出全部非法键名，字段路径固定。"""
    with pytest.raises(SnapshotValidationError) as error:
        resolve_thresholds({"zeta": 1.0, "alpha": 2.0})

    assert error.value.field == "threshold_overrides"
    assert error.value.detail == "未知阈值键：alpha, zeta"


def test_overrides_are_merged_over_defaults() -> None:
    """只覆盖传入的键，其余阈值保持默认。"""
    resolved = resolve_thresholds({"zone_window_pct": 0.25})

    assert resolved.zone_window_pct == pytest.approx(0.25)
    assert resolved.priced_probability == DEFAULT_THRESHOLDS.priced_probability


@pytest.mark.parametrize("overrides", [None, {}])
def test_empty_overrides_return_defaults(
    overrides: dict[str, float] | None,
) -> None:
    """空覆盖直接返回默认阈值对象，不再构造新实例。"""
    assert resolve_thresholds(overrides) is DEFAULT_THRESHOLDS


def test_gamma_and_anchor_thresholds_are_overridable() -> None:
    """卡 8-7 新增的 7 个阈值全部可被覆盖（默认中性、拼写靠 THRESHOLD_NAMES 兜底）。"""
    resolved = resolve_thresholds(
        {
            "gamma_positive_wall_factor": 0.5,
            "gamma_negative_wall_factor": 2.0,
            "anchor_valuation_cheap_below": 10.0,
            "anchor_valuation_expensive_above": 90.0,
            "anchor_conflict_odds_multiplier": 1.5,
            "anchor_conflict_position_multiplier": 0.5,
            "spiral_position_multiplier": 0.5,
        }
    )

    assert resolved.gamma_positive_wall_factor == pytest.approx(0.5)
    assert resolved.gamma_negative_wall_factor == pytest.approx(2.0)
    assert resolved.anchor_valuation_cheap_below == pytest.approx(10.0)
    assert resolved.anchor_valuation_expensive_above == pytest.approx(90.0)
    assert resolved.anchor_conflict_odds_multiplier == pytest.approx(1.5)
    assert resolved.anchor_conflict_position_multiplier == pytest.approx(0.5)
    assert resolved.spiral_position_multiplier == pytest.approx(0.5)
    assert resolved.odds_threshold == DEFAULT_THRESHOLDS.odds_threshold
