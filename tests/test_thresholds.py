"""阈值解析：覆盖合并、未知键与空覆盖的边界。"""

from __future__ import annotations

import pytest

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.thresholds import (
    DEFAULT_THRESHOLDS,
    resolve_thresholds,
)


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
