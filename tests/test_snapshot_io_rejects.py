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
from structure_sentinel.models.market import (
    FUEL_TYPE_UNKNOWN,
    FUEL_TYPES,
    RATIO_MAX,
    RATIO_MIN,
    SCENARIO_LABELS,
    ZONE_SIDES,
    EventPricing,
)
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
    assert error.value.detail == "顶层必须是 JSON 对象"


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
    assert error.value.detail == "必须是数组"


def test_zone_side_must_be_known() -> None:
    """side 越界必须报错（拼错的 side 会让方向判断整体失效）。"""
    zones = [{**BASE["zones"][0], "side": "sideways"}]

    with pytest.raises(SnapshotValidationError) as error:
        parse_snapshot(_payload(zones=zones))

    assert error.value.field == "snapshot.zones[0].side"
    assert error.value.detail == f"必须是 {ZONE_SIDES} 之一"


@pytest.mark.parametrize("value", ["GAMMA_SQUEEZE", 123, True])
def test_zone_fuel_type_must_be_known(value: object) -> None:
    """燃料形态越界/非字符串必须报错（卡 8-6：绝不猜成任一形态）。"""
    zones = [{**BASE["zones"][0], "fuel_type": value}]

    with pytest.raises(SnapshotValidationError) as error:
        parse_snapshot(_payload(zones=zones))

    assert error.value.field == "snapshot.zones[0].fuel_type"
    assert error.value.detail == f"必须是 {FUEL_TYPES} 之一"


def test_zone_fuel_type_is_parsed_verbatim() -> None:
    """合法的 fuel_type 原样落到 Zone（不许被归一化成别的形态）。"""
    zones = [{**BASE["zones"][0], "fuel_type": "GAMMA_HEDGE"}]

    snapshot = parse_snapshot(_payload(zones=zones))

    assert snapshot.zones[0].fuel_type == "GAMMA_HEDGE"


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
    assert error.value.detail == f"必须是 {SCENARIO_LABELS} 之一"


def test_zone_entry_must_be_object() -> None:
    """zones 里塞字符串必须报错（字段路径 + 文案都要精确）。"""
    with pytest.raises(SnapshotValidationError) as error:
        parse_snapshot(_payload(zones=["oops"]))

    assert error.value.field == "snapshot.zones[0]"
    assert error.value.detail == "必须是 JSON 对象"


@pytest.mark.parametrize("value", ["text", True])
def test_float_field_must_be_numeric(value: object) -> None:
    """数值字段收到字符串/布尔必须报错（bool 是 int 子类，必须显式排除）。"""
    with pytest.raises(SnapshotValidationError) as error:
        parse_snapshot(_payload(change_24h_pct=value))

    assert error.value.field == "snapshot.change_24h_pct"
    assert error.value.detail == "必须是数字"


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
    assert error.value.detail == "必须是整数"


def test_negative_int_is_rejected() -> None:
    """天数不能为负（负数会让 ETF 流向判定反向）。"""
    payload = _payload(funding=_funding(etf_net_flow_positive_days=-3))

    with pytest.raises(SnapshotValidationError) as error:
        parse_snapshot(payload)

    assert error.value.field == "snapshot.funding.etf_net_flow_positive_days"
    assert error.value.detail == "不能为负数"


def test_empty_string_field_is_rejected() -> None:
    """必填字符串不能是空串。"""
    with pytest.raises(SnapshotValidationError) as error:
        parse_snapshot(_payload(as_of=""))

    assert error.value.field == "snapshot.as_of"
    assert error.value.detail == "必须是非空字符串"


def test_optional_int_defaults_to_zero() -> None:
    """可选的整数缺省时按 0 处理（ETF 连正天数没给时）。"""
    snapshot = parse_snapshot(_payload(funding=_funding()))

    assert snapshot.funding is not None
    assert snapshot.funding.etf_net_flow_positive_days == 0


# —— 字段路径与文案契约（where 前缀 / detail 逐字） ——

MISSING = "缺少必填字段"
NOT_OBJECT = "必须是 JSON 对象"
NOT_NUMBER = "必须是数字"
NOT_STRING = "必须是非空字符串"
POSITIVE = "必须大于 0"
RATIO = "必须位于 [0, 1]"

ZONE0: dict[str, Any] = dict(BASE["zones"][0])
SCENARIO0: dict[str, Any] = {
    "label": "hot",
    "probability": 0.5,
    "price_low": 100.0,
    "price_high": 200.0,
}
EVENT0: dict[str, Any] = {
    "event": "CPI",
    "consensus_expected": 0.2,
    "market_implied_probability": 0.94,
}
FUNDING0: dict[str, Any] = {
    "funding_rate": 0.01,
    "short_liquidation_share": 0.4,
    "cvd": 1_000_000.0,
    "etf_net_flow_usd": -40_800_000.0,
}


def _drop(mapping: Mapping[str, Any], key: str) -> dict[str, Any]:
    return {name: value for name, value in mapping.items() if name != key}


def _drop_top(key: str) -> Mapping[str, Any]:
    return {name: value for name, value in BASE.items() if name != key}


VALIDATION_CASES: list[tuple[Mapping[str, Any], str, str]] = [
    # 顶层必填字段
    (_drop_top("price"), "snapshot.price", MISSING),
    (_payload(price="abc"), "snapshot.price", NOT_NUMBER),
    (_payload(price=0.0), "snapshot.price", POSITIVE),
    (_payload(price=-1.0), "snapshot.price", POSITIVE),
    (_drop_top("as_of"), "snapshot.as_of", MISSING),
    (_payload(change_24h_pct="abc"), "snapshot.change_24h_pct", NOT_NUMBER),
    # 清算区
    (_payload(zones=["oops"]), "snapshot.zones[0]", NOT_OBJECT),
    (_payload(zones=[_drop(ZONE0, "price")]), "snapshot.zones[0].price", MISSING),
    (
        _payload(zones=[{**ZONE0, "price": 0.0}]),
        "snapshot.zones[0].price",
        POSITIVE,
    ),
    (
        _payload(zones=[_drop(ZONE0, "notional_usd")]),
        "snapshot.zones[0].notional_usd",
        MISSING,
    ),
    (_payload(zones=[_drop(ZONE0, "side")]), "snapshot.zones[0].side", MISSING),
    (_payload(zones=[{**ZONE0, "side": ""}]), "snapshot.zones[0].side", NOT_STRING),
    (
        _payload(zones=[{**ZONE0, "consumed_ratio": 1.5}]),
        "snapshot.zones[0].consumed_ratio",
        RATIO,
    ),
    (
        _payload(zones=[{**ZONE0, "top_address_share": 1.2}]),
        "snapshot.zones[0].top_address_share",
        RATIO,
    ),
    # 可选数值字段给了就必须是数字（错误路径里的 where 前缀同样不能丢）
    (
        _payload(zones=[{**ZONE0, "consumed_ratio": "abc"}]),
        "snapshot.zones[0].consumed_ratio",
        NOT_NUMBER,
    ),
    (
        _payload(zones=[{**ZONE0, "top_address_share": "abc"}]),
        "snapshot.zones[0].top_address_share",
        NOT_NUMBER,
    ),
    # 事件定价
    (_payload(event="oops"), "snapshot.event", NOT_OBJECT),
    (_payload(event=_drop(EVENT0, "event")), "snapshot.event.event", MISSING),
    (
        _payload(event=_drop(EVENT0, "consensus_expected")),
        "snapshot.event.consensus_expected",
        MISSING,
    ),
    (
        _payload(event={**EVENT0, "market_implied_probability": 1.4}),
        "snapshot.event.market_implied_probability",
        RATIO,
    ),
    (
        _payload(event={**EVENT0, "consensus_dispersion": "abc"}),
        "snapshot.event.consensus_dispersion",
        NOT_NUMBER,
    ),
    (
        _payload(event={**EVENT0, "actual": "abc"}),
        "snapshot.event.actual",
        NOT_NUMBER,
    ),
    # 资金流
    (_payload(funding="oops"), "snapshot.funding", NOT_OBJECT),
    (
        _payload(funding=_drop(FUNDING0, "funding_rate")),
        "snapshot.funding.funding_rate",
        MISSING,
    ),
    (
        _payload(funding={**FUNDING0, "short_liquidation_share": 1.5}),
        "snapshot.funding.short_liquidation_share",
        RATIO,
    ),
    (_payload(funding=_drop(FUNDING0, "cvd")), "snapshot.funding.cvd", MISSING),
    (
        _payload(funding=_drop(FUNDING0, "etf_net_flow_usd")),
        "snapshot.funding.etf_net_flow_usd",
        MISSING,
    ),
    # 情景
    (_payload(scenarios=["oops"]), "snapshot.scenarios[0]", NOT_OBJECT),
    (
        _payload(scenarios=[_drop(SCENARIO0, "label")]),
        "snapshot.scenarios[0].label",
        MISSING,
    ),
    (
        _payload(scenarios=[_drop(SCENARIO0, "probability")]),
        "snapshot.scenarios[0].probability",
        MISSING,
    ),
    (
        _payload(scenarios=[{**SCENARIO0, "probability": 1.5}]),
        "snapshot.scenarios[0].probability",
        RATIO,
    ),
    (
        _payload(scenarios=[{**SCENARIO0, "price_low": 0.0}]),
        "snapshot.scenarios[0].price_low",
        POSITIVE,
    ),
    (
        _payload(scenarios=[_drop(SCENARIO0, "price_low")]),
        "snapshot.scenarios[0].price_low",
        MISSING,
    ),
    (
        _payload(scenarios=[_drop(SCENARIO0, "price_high")]),
        "snapshot.scenarios[0].price_high",
        MISSING,
    ),
    # 阈值覆盖
    (
        _payload(threshold_overrides="oops"),
        "snapshot.threshold_overrides",
        NOT_OBJECT,
    ),
    (
        _payload(threshold_overrides={"zone_window_pct": "abc"}),
        "snapshot.threshold_overrides.zone_window_pct",
        NOT_NUMBER,
    ),
]


@pytest.mark.parametrize(
    ("payload", "expected_field", "expected_detail"), VALIDATION_CASES
)
def test_validation_matrix_names_exact_field_and_detail(
    payload: Mapping[str, Any], expected_field: str, expected_detail: str
) -> None:
    """每条校验失败都必须报出**精确字段路径**与**逐字文案**（where 前缀不许丢）。"""
    with pytest.raises(SnapshotValidationError) as error:
        parse_snapshot(payload)

    assert error.value.field == expected_field
    assert error.value.detail == expected_detail


def test_ratio_boundaries_are_inclusive() -> None:
    """比例字段上下界都是闭区间（写成 < 会误拒 1.0）。"""
    payload = _payload(
        event={**EVENT0, "market_implied_probability": RATIO_MAX},
        funding={**FUNDING0, "short_liquidation_share": RATIO_MIN},
        zones=[{**ZONE0, "consumed_ratio": RATIO_MAX, "top_address_share": RATIO_MIN}],
        scenarios=[{**SCENARIO0, "probability": RATIO_MAX}],
    )

    snapshot = parse_snapshot(payload)

    assert snapshot.event is not None
    assert snapshot.event.market_implied_probability == RATIO_MAX
    assert snapshot.funding is not None
    assert snapshot.funding.short_liquidation_share == RATIO_MIN
    assert snapshot.zones[0].consumed_ratio == RATIO_MAX
    assert snapshot.zones[0].top_address_share == RATIO_MIN
    assert snapshot.scenarios[0].probability == RATIO_MAX


def test_optional_zone_fields_use_their_own_defaults() -> None:
    """consumed_ratio 缺省按 RATIO_MIN；top_address_share 缺省是 None；fuel_type 缺省 UNKNOWN。"""
    snapshot = parse_snapshot(_payload(zones=[_drop(ZONE0, "consumed_ratio")]))

    assert snapshot.zones[0].consumed_ratio == RATIO_MIN
    assert snapshot.zones[0].top_address_share is None
    assert snapshot.zones[0].fuel_type == FUEL_TYPE_UNKNOWN


def test_event_fields_are_preserved_exactly() -> None:
    """事件定价五个字段必须原样保留（可选字段不能被 `and`/0 顶替）。"""
    snapshot = parse_snapshot(
        _payload(event={**EVENT0, "consensus_dispersion": 0.05, "actual": 0.3})
    )

    assert snapshot.event == EventPricing(
        event="CPI",
        consensus_expected=0.2,
        market_implied_probability=0.94,
        consensus_dispersion=0.05,
        actual=0.3,
    )


def test_absent_zones_and_scenarios_default_to_empty() -> None:
    """`zones` / `scenarios` 整段缺省时按空元组处理，而不是当成报错。"""
    payload: Mapping[str, Any] = {
        "as_of": "2025-12-10T20:30:00Z",
        "price": 100.0,
    }

    snapshot = parse_snapshot(payload)

    assert snapshot.zones == ()
    assert snapshot.scenarios == ()


def test_unknown_override_key_inside_snapshot_is_rejected() -> None:
    """快照里内嵌的 threshold_overrides 也要校验键名（拼错不能静默失效）。"""
    with pytest.raises(SnapshotValidationError) as error:
        parse_snapshot(_payload(threshold_overrides={"bogus": 1.0}))

    assert error.value.field == "threshold_overrides"
    assert error.value.detail == "未知阈值键：bogus"
