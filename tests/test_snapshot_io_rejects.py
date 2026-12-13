"""卡 6a：快照 IO 的**拒绝路径**——坏数据必须结构化报错，不能静默兜底。

覆盖率缺口全在"校验失败"的分支（10 行）：顶层非对象、zones/scenarios 不是数组、
label/side 越界、字段类型不对、必填缺失、可选整数缺省为 0。
这些分支平时不跑，恰恰是脏数据进系统时唯一的安全网。
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.snapshot_io import load_snapshot, parse_snapshot

BASE: dict[str, Any] = {
    "as_of": "2025-12-10T20:30:00Z",
    "price": 48_400.0,
    "zones": [
        {
            "price": 48_500.0,
            "side": "short",
            "notional_usd": 900_000_000.0,
            "consumed_ratio": 0.2,
        }
    ],
}


def _payload(**overrides: Any) -> Mapping[str, Any]:
    return {**BASE, **overrides}


def test_top_level_must_be_object(tmp_path: Path) -> None:
    """顶层是数组时必须报错（不能当成空快照）。"""
    path = tmp_path / "snap.json"
    path.write_text("[1, 2]", encoding="utf-8")

    with pytest.raises(SnapshotValidationError) as error:
        load_snapshot(path)

    assert error.value.field == "snapshot"
    assert "顶层必须是 JSON 对象" in error.value.detail


@pytest.mark.parametrize(
    ("field", "value", "expected_field"),
    [
        ("zones", {"bad": 1}, "snapshot.zones"),
        ("scenarios", "not-a-list", "snapshot.scenarios"),
    ],
)
def test_list_fields_must_be_arrays(
    field: str, value: object, expected_field: str
) -> None:
    """zones / scenarios 不是数组时报出精确字段。"""
    with pytest.raises(SnapshotValidationError) as error:
        parse_snapshot(_payload(**{field: value}))

    assert error.value.field == expected_field
    assert "必须是数组" in error.value.detail


def test_zone_side_must_be_known() -> None:
    """side 越界必须报错（拼错的 side 会让方向判断整体失效）。"""
    zones = [{**BASE["zones"][0], "side": "sideways"}]

    with pytest.raises(SnapshotValidationError) as error:
        parse_snapshot(_payload(zones=zones))

    assert error.value.field == "snapshot.zones[0].side"


def test_scenario_label_must_be_known() -> None:
    """label 越界必须报错。"""
    scenarios = [
        {
            "label": "moon",
            "probability": 0.5,
            "price_low": 100.0,
            "price_high": 200.0,
        }
    ]

    with pytest.raises(SnapshotValidationError) as error:
        parse_snapshot(_payload(scenarios=scenarios))

    assert error.value.field == "snapshot.scenarios[0].label"


def test_zone_entry_must_be_object() -> None:
    """zones 里塞字符串必须报错（而不是在属性访问时崩）。"""
    with pytest.raises(SnapshotValidationError, match="必须是 JSON 对象"):
        parse_snapshot(_payload(zones=["oops"]))


@pytest.mark.parametrize("value", ["text", True])
def test_float_field_must_be_numeric(value: object) -> None:
    """数值字段收到字符串/布尔必须报错（bool 是 int 子类，必须显式排除）。"""
    with pytest.raises(SnapshotValidationError, match="必须是数字"):
        parse_snapshot(_payload(change_24h_pct=value))


FUNDING_REQUIRED: dict[str, Any] = {
    "funding_rate": 0.01,
    "short_liquidation_share": 0.4,
    "cvd": 1_000_000.0,
    "etf_net_flow_usd": -40_800_000.0,
}


def _funding(**overrides: Any) -> dict[str, Any]:
    """构造一份字段完整的资金快照（只有被测字段会被覆盖）。"""
    return {**FUNDING_REQUIRED, **overrides}


@pytest.mark.parametrize("value", [1.5, True])
def test_int_field_must_be_integer(value: object) -> None:
    """整数字段收到小数/布尔必须报错（bool 是 int 子类，必须显式排除）。"""
    payload = _payload(funding=_funding(etf_net_flow_positive_days=value))

    with pytest.raises(SnapshotValidationError) as error:
        parse_snapshot(payload)

    assert error.value.field == "snapshot.funding.etf_net_flow_positive_days"
    assert "必须是整数" in error.value.detail


def test_negative_int_is_rejected() -> None:
    """天数不能为负（负数会让 ETF 流向判定反向）。"""
    payload = _payload(funding=_funding(etf_net_flow_positive_days=-3))

    with pytest.raises(SnapshotValidationError) as error:
        parse_snapshot(payload)

    assert error.value.field == "snapshot.funding.etf_net_flow_positive_days"
    assert "不能为负数" in error.value.detail


def test_empty_string_field_is_rejected() -> None:
    """必填字符串不能是空串。"""
    with pytest.raises(SnapshotValidationError, match="必须是非空字符串"):
        parse_snapshot(_payload(as_of=""))


def test_optional_int_defaults_to_zero() -> None:
    """可选的整数缺省时按 0 处理（ETF 连正天数没给时）。"""
    snapshot = parse_snapshot(_payload(funding=_funding()))

    assert snapshot.funding is not None
    assert snapshot.funding.etf_net_flow_positive_days == 0
