"""快照读写：整个系统唯一的 I/O 边界。

职责只有两件事——把 JSON 变成 ``MarketSnapshot``，以及把阈值覆盖写回快照。
所有校验失败都抛 ``SnapshotValidationError``，由接口层转成返回码。
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any, cast

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.models.market import (
    FUEL_TYPE_UNKNOWN,
    FUEL_TYPES,
    RATIO_MAX,
    RATIO_MIN,
    SCENARIO_LABELS,
    ZONE_SIDES,
    EventPricing,
    FuelType,
    FundingFlowSnapshot,
    LiquidationZone,
    MarketSnapshot,
    Scenario,
    ScenarioLabel,
    ZoneSide,
)
from structure_sentinel.services.thresholds import resolve_thresholds

SNAPSHOT = "snapshot"
ZERO = 0.0
# 读写编码固定为 UTF-8（全仓唯一 I/O 边界，统一在此声明）
ENCODING = "utf-8"


def load_snapshot(path: Path) -> MarketSnapshot:
    """读取并校验快照文件。"""
    try:
        text = path.read_text(encoding=ENCODING)
    except OSError as exc:
        raise SnapshotValidationError(SNAPSHOT, f"无法读取文件 {path}：{exc}") from exc
    try:
        raw = json.loads(text)
    except json.JSONDecodeError as exc:
        raise SnapshotValidationError(
            SNAPSHOT, f"JSON 解析失败：{exc.msg}（第 {exc.lineno} 行）"
        ) from exc
    if not isinstance(raw, Mapping):
        raise SnapshotValidationError(SNAPSHOT, "顶层必须是 JSON 对象")
    return parse_snapshot(raw)


def parse_snapshot(raw: Mapping[str, Any]) -> MarketSnapshot:
    """把已解析的 JSON 映射转换成快照模型。"""
    return MarketSnapshot(
        as_of=_require_str(raw, "as_of", SNAPSHOT),
        price=_require_positive(raw, "price", SNAPSHOT),
        change_24h_pct=_optional_float(raw, "change_24h_pct", SNAPSHOT) or ZERO,
        event=_parse_event(raw),
        funding=_parse_funding(raw),
        zones=_parse_zones(raw),
        scenarios=_parse_scenarios(raw),
        threshold_overrides=_parse_overrides(raw),
    )


def apply_threshold_overrides(
    snapshot: MarketSnapshot, values: Mapping[str, float]
) -> MarketSnapshot:
    """把命令行/调用方给的阈值覆盖合并进快照，并校验键名合法。"""
    if not values:
        return snapshot
    merged = {**(snapshot.threshold_overrides or {}), **values}
    resolve_thresholds(merged)
    return replace(snapshot, threshold_overrides=merged)


def _parse_zones(raw: Mapping[str, Any]) -> tuple[LiquidationZone, ...]:
    items = raw.get("zones", [])
    if not isinstance(items, list):
        raise SnapshotValidationError("snapshot.zones", "必须是数组")
    return tuple(
        _parse_zone(item, f"snapshot.zones[{index}]")
        for index, item in enumerate(items)
    )


def _parse_zone(item: Any, where: str) -> LiquidationZone:
    mapping = _as_mapping(item, where)
    return LiquidationZone(
        price=_require_positive(mapping, "price", where),
        notional_usd=_require_positive(mapping, "notional_usd", where),
        side=_parse_side(mapping, where),
        consumed_ratio=_ratio_or_default(mapping, "consumed_ratio", where, RATIO_MIN),
        top_address_share=_ratio_or_none(mapping, "top_address_share", where),
        fuel_type=_parse_fuel_type(mapping, where),
    )


def _parse_event(raw: Mapping[str, Any]) -> EventPricing | None:
    item = raw.get("event")
    if item is None:
        return None
    where = "snapshot.event"
    mapping = _as_mapping(item, where)
    return EventPricing(
        event=_require_str(mapping, "event", where),
        consensus_expected=_require_float(mapping, "consensus_expected", where),
        market_implied_probability=_require_ratio(
            mapping, "market_implied_probability", where
        ),
        consensus_dispersion=_optional_float(mapping, "consensus_dispersion", where)
        or ZERO,
        actual=_optional_float(mapping, "actual", where),
    )


def _parse_funding(raw: Mapping[str, Any]) -> FundingFlowSnapshot | None:
    item = raw.get("funding")
    if item is None:
        return None
    where = "snapshot.funding"
    mapping = _as_mapping(item, where)
    return FundingFlowSnapshot(
        funding_rate=_require_float(mapping, "funding_rate", where),
        short_liquidation_share=_require_ratio(
            mapping, "short_liquidation_share", where
        ),
        cvd=_require_float(mapping, "cvd", where),
        etf_net_flow_usd=_require_float(mapping, "etf_net_flow_usd", where),
        etf_net_flow_positive_days=_optional_int(
            mapping, "etf_net_flow_positive_days", where
        ),
    )


def _parse_scenarios(raw: Mapping[str, Any]) -> tuple[Scenario, ...]:
    items = raw.get("scenarios", [])
    if not isinstance(items, list):
        raise SnapshotValidationError("snapshot.scenarios", "必须是数组")
    return tuple(
        _parse_scenario(item, f"snapshot.scenarios[{index}]")
        for index, item in enumerate(items)
    )


def _parse_scenario(item: Any, where: str) -> Scenario:
    mapping = _as_mapping(item, where)
    return Scenario(
        label=_parse_label(mapping, where),
        probability=_require_ratio(mapping, "probability", where),
        price_low=_require_positive(mapping, "price_low", where),
        price_high=_require_positive(mapping, "price_high", where),
    )


def _parse_overrides(raw: Mapping[str, Any]) -> dict[str, float] | None:
    item = raw.get("threshold_overrides")
    if item is None:
        return None
    where = "snapshot.threshold_overrides"
    mapping = _as_mapping(item, where)
    overrides = {
        str(key): _as_float(value, f"{where}.{key}") for key, value in mapping.items()
    }
    resolve_thresholds(overrides)
    return overrides


def _parse_side(mapping: Mapping[str, Any], where: str) -> ZoneSide:
    value = _require_str(mapping, "side", where)
    if value not in ZONE_SIDES:
        raise SnapshotValidationError(f"{where}.side", f"必须是 {ZONE_SIDES} 之一")
    return value


def _parse_fuel_type(mapping: Mapping[str, Any], where: str) -> FuelType:
    """燃料形态（卡 8-6）可选：缺省 = UNKNOWN（未标注）；越界报错，绝不猜成任一形态。"""
    value = mapping.get("fuel_type", FUEL_TYPE_UNKNOWN)
    if not isinstance(value, str) or value not in FUEL_TYPES:
        raise SnapshotValidationError(f"{where}.fuel_type", f"必须是 {FUEL_TYPES} 之一")
    # `value not in FUEL_TYPES` 已排除非法值，但 mypy 无法把 str 收窄到 Literal
    return cast(FuelType, value)


def _parse_label(mapping: Mapping[str, Any], where: str) -> ScenarioLabel:
    value = _require_str(mapping, "label", where)
    if value not in SCENARIO_LABELS:
        raise SnapshotValidationError(
            f"{where}.label", f"必须是 {SCENARIO_LABELS} 之一"
        )
    return value


def _as_mapping(item: Any, where: str) -> Mapping[str, Any]:
    if not isinstance(item, Mapping):
        raise SnapshotValidationError(where, "必须是 JSON 对象")
    return item


def _as_float(value: Any, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SnapshotValidationError(where, "必须是数字")
    return float(value)


def _as_int(value: Any, where: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise SnapshotValidationError(where, "必须是整数")
    if value < 0:
        raise SnapshotValidationError(where, "不能为负数")
    return value


def _require_field(mapping: Mapping[str, Any], name: str, where: str) -> Any:
    if name not in mapping:
        raise SnapshotValidationError(f"{where}.{name}", "缺少必填字段")
    return mapping[name]


def _require_float(mapping: Mapping[str, Any], name: str, where: str) -> float:
    return _as_float(_require_field(mapping, name, where), f"{where}.{name}")


def _require_positive(mapping: Mapping[str, Any], name: str, where: str) -> float:
    value = _require_float(mapping, name, where)
    if value <= ZERO:
        raise SnapshotValidationError(f"{where}.{name}", "必须大于 0")
    return value


def _require_ratio(mapping: Mapping[str, Any], name: str, where: str) -> float:
    return _check_ratio(_require_float(mapping, name, where), f"{where}.{name}")


def _require_str(mapping: Mapping[str, Any], name: str, where: str) -> str:
    value = _require_field(mapping, name, where)
    if not isinstance(value, str) or not value:
        raise SnapshotValidationError(f"{where}.{name}", "必须是非空字符串")
    return value


def _optional_float(mapping: Mapping[str, Any], name: str, where: str) -> float | None:
    value = mapping.get(name)
    if value is None:
        return None
    return _as_float(value, f"{where}.{name}")


def _optional_int(mapping: Mapping[str, Any], name: str, where: str) -> int:
    value = mapping.get(name)
    if value is None:
        return 0
    return _as_int(value, f"{where}.{name}")


def _ratio_or_default(
    mapping: Mapping[str, Any], name: str, where: str, default: float
) -> float:
    value = _optional_float(mapping, name, where)
    if value is None:
        return default
    return _check_ratio(value, f"{where}.{name}")


def _ratio_or_none(mapping: Mapping[str, Any], name: str, where: str) -> float | None:
    value = _optional_float(mapping, name, where)
    if value is None:
        return None
    return _check_ratio(value, f"{where}.{name}")


def _check_ratio(value: float, where: str) -> float:
    if not RATIO_MIN <= value <= RATIO_MAX:
        raise SnapshotValidationError(where, "必须位于 [0, 1]")
    return value


def dump_snapshot(snapshot: MarketSnapshot, path: Path) -> None:
    """把快照写成可回放的 JSON，字段与 ``data/sample_snapshot.json`` 完全一致。"""
    payload = snapshot_to_payload(snapshot)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(payload, ensure_ascii=False, indent=2)
        path.write_text(text + "\n", encoding=ENCODING)
    except OSError as exc:
        raise SnapshotValidationError("snapshot", f"无法写入 {path}：{exc}") from exc


def snapshot_to_payload(snapshot: MarketSnapshot) -> dict[str, Any]:
    """序列化成 ``load_snapshot`` 能读回的字典（往返一致）。"""
    return {
        "as_of": snapshot.as_of,
        "price": snapshot.price,
        "change_24h_pct": snapshot.change_24h_pct,
        "event": None if snapshot.event is None else asdict(snapshot.event),
        "funding": None if snapshot.funding is None else asdict(snapshot.funding),
        "zones": [asdict(zone) for zone in snapshot.zones],
        "scenarios": [asdict(scenario) for scenario in snapshot.scenarios],
        "threshold_overrides": snapshot.threshold_overrides,
    }
