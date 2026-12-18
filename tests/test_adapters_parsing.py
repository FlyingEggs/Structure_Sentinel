"""共享取数校验：缺字段/类型错/越界一律结构化报错，绝不填 0。"""

from __future__ import annotations

import pytest

from structure_sentinel.services.adapters.parsing import (
    as_mapping,
    optional_number,
    quality_of,
    require_number,
    require_ratio,
    require_str,
    seat_zone,
)
from structure_sentinel.services.sources import DataSourceError

PAYLOAD: dict[str, object] = {
    "price": 100.0,
    "bad": "text",
    "ratio": 0.5,
    "empty": "  ",
}


def test_as_mapping_accepts_dict() -> None:
    assert as_mapping({"a": 1}, "x") == {"a": 1}


@pytest.mark.parametrize("value", [None, [1, 2], "text"])
def test_as_mapping_rejects_non_mapping(value: object) -> None:
    """不是 JSON 对象要报错并指出字段路径。"""
    with pytest.raises(DataSourceError, match="x 必须是 JSON 对象"):
        as_mapping(value, "x")


def test_require_number_reads_float() -> None:
    assert require_number(PAYLOAD, "price", "x") == pytest.approx(100.0)


@pytest.mark.parametrize("value", [None, "text", True])
def test_require_number_rejects_missing_or_non_numeric(value: object) -> None:
    """缺失/字符串/布尔都不算数值（bool 是 int 的子类，必须显式排除）。"""
    with pytest.raises(DataSourceError, match=r"x.bad|缺失或非数值"):
        require_number({"bad": value}, "bad", "x")


def test_optional_number_returns_none_when_absent() -> None:
    """可选字段缺失返回 None，**不是** 0。"""
    assert optional_number({}, "missing", "x") is None


def test_optional_number_rejects_wrong_type() -> None:
    with pytest.raises(DataSourceError, match="非数值"):
        optional_number({"bad": "text"}, "bad", "x")


@pytest.mark.parametrize("value", [0.0, 1.0, 0.5])
def test_require_ratio_accepts_bounds(value: float) -> None:
    assert require_ratio({"ratio": value}, "ratio", "x") == pytest.approx(value)


@pytest.mark.parametrize("value", [-0.1, 1.1])
def test_require_ratio_rejects_out_of_range(value: float) -> None:
    with pytest.raises(DataSourceError, match=r"必须位于 \[0, 1\]"):
        require_ratio({"ratio": value}, "ratio", "x")


def test_require_str_strips_and_rejects_blank() -> None:
    assert require_str({"name": " RB2605 "}, "name", "x") == "RB2605"
    with pytest.raises(DataSourceError, match="必须是非空字符串"):
        require_str({"name": "   "}, "name", "x")


def test_require_str_rejects_non_string() -> None:
    with pytest.raises(DataSourceError, match="必须是非空字符串"):
        require_str({"name": 1}, "name", "x")


@pytest.mark.parametrize(
    ("share", "expected"),
    [(0.6, "HIGH"), (0.59, "MEDIUM"), (0.4, "MEDIUM"), (0.39, "LOW")],
)
def test_quality_thresholds(share: float, expected: str) -> None:
    """集中度阈值：≥60% 高、≥40% 中、其余低。"""
    assert quality_of(share) == expected


def test_seat_zone_carries_quality_and_source() -> None:
    """引擎只认 zone 的五个字段，质量与来源必须带出去。"""
    zone = seat_zone(
        price=100.0,
        notional_usd=1e8,
        side="long",
        concentration=0.65,
        source="cftc_net_long",
    )

    assert zone.quality == "HIGH"
    assert zone.source == "cftc_net_long"
    assert zone.side == "long"
    assert zone.fuel_type == "SEAT_SQUEEZE"


def test_seat_zone_without_concentration_defaults_to_medium() -> None:
    """没有集中度数据时按 MEDIUM（不假装 HIGH）。"""
    zone = seat_zone(
        price=100.0, notional_usd=1e8, side="short", concentration=None, source="s"
    )

    assert zone.quality == "MEDIUM"
