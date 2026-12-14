"""品种参数外置：读 JSON → 校验 → 覆盖代码默认值。

为什么是 JSON：``requires-python >= 3.10`` 没有 ``tomllib``；``pyyaml`` 只是 dev 侧
传递依赖（mutmut 带入），运行时不可依赖。

约定：
- 只覆盖文件里出现的键，未出现的沿用 ``base``（代码默认值）；
- 未知键、类型不符、越界一律 ``SnapshotValidationError``，禁止静默失效；
- ``discipline`` 是唯一的嵌套结构（第 9 层），同样拒绝未知键。
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import fields, replace
from pathlib import Path
from typing import Any

from structure_sentinel.models.contracts import DisciplineParams, InstrumentParams
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.models.market import FUEL_SOURCES

WHERE = "instrument_params"

_FLOAT_FIELDS = frozenset(
    {
        "max_leverage",
        "max_risk_per_trade_pct",
        "max_position_pct",
        "stop_distance_pct",
        "atr_multiplier",
        "fuel_min_strength",
        "fuel_max_distance_pct",
    }
)
_INT_FIELDS = frozenset(
    {
        "time_stop_days",
        "bars_required",
        "blackout_minutes_before",
        "blackout_minutes_after",
        # 卡 7-2 Phase 2：成交量分布分桶（拍脑袋的值必须可调、可审计）
        "fuel_bins",
        "fuel_lookback_bars",
    }
)
_BOOL_FIELDS = frozenset(
    {"reduce_on_high_surprise", "dxy_rising_block_long", "programmatic_report_filed"}
)
_TUPLE_FIELDS = frozenset({"anchor_symbols", "blackout_events"})
_CHOICES: dict[str, frozenset[str]] = {
    "asset_class": frozenset(
        {"CRYPTO", "US_STOCK", "COMMODITY", "METAL", "FX", "INDEX"}
    ),
    "timeframe": frozenset({"INTRADAY", "SWING", "TREND"}),
    "stop_method": frozenset({"TECHNICAL", "ATR", "FIXED"}),
    "target_method": frozenset({"NEXT_FUEL"}),
    "weekly_trend_method": frozenset({"MA60", "MA200"}),
    # 卡 7-2 Phase 2：L3 燃料来源（snapshot=真热图；volume_profile=成交密集区代理）
    "fuel_source": frozenset(FUEL_SOURCES),
}
_RANGES: dict[str, tuple[float, float]] = {
    "max_leverage": (0.0, 10.0),
    "max_risk_per_trade_pct": (0.0, 0.05),
    "max_position_pct": (0.0, 1.0),
    "stop_distance_pct": (0.0, 1.0),
    "atr_multiplier": (0.0, 10.0),
    "fuel_max_distance_pct": (0.0, 100.0),
    # 分桶 0 会除零；回看窗口不能超过 Binance 单次上限 1000
    "fuel_bins": (1, 500),
    "fuel_lookback_bars": (1, 1000),
}


def load_instrument_params(path: Path, *, base: InstrumentParams) -> InstrumentParams:
    """读取品种参数文件，覆盖到 ``base`` 上（未给出的键继承 ``base``）。"""
    raw = _read_json(path)
    allowed = {item.name for item in fields(InstrumentParams)}
    changes: dict[str, Any] = {}
    for name, value in raw.items():
        where = f"{WHERE}.{name}"
        if name == "discipline":
            changes[name] = _parse_discipline(value, base.discipline)
            continue
        if name not in allowed:
            raise SnapshotValidationError(where, "未知参数键")
        coerced = _coerce(name, value, where)
        _check_range(name, coerced, where)
        changes[name] = coerced
    return replace(base, **changes)


def _read_json(path: Path) -> Mapping[str, Any]:
    try:
        raw_bytes = path.read_bytes()
    except OSError as exc:
        raise SnapshotValidationError(WHERE, f"无法读取文件 {path}：{exc}") from exc
    try:
        raw = json.loads(raw_bytes)
    except json.JSONDecodeError as exc:
        raise SnapshotValidationError(
            WHERE, f"JSON 解析失败：{exc.msg}（第 {exc.lineno} 行）"
        ) from exc
    return _as_mapping(raw, WHERE)


def _parse_discipline(value: Any, base: DisciplineParams) -> DisciplineParams:
    where = f"{WHERE}.discipline"
    mapping = _as_mapping(value, where)
    allowed = {item.name for item in fields(DisciplineParams)}
    changes: dict[str, Any] = {}
    for name, raw in mapping.items():
        item_where = f"{where}.{name}"
        if name not in allowed:
            raise SnapshotValidationError(item_where, "未知参数键")
        changes[name] = _as_int(raw, item_where)
    return replace(base, **changes)


def _coerce(name: str, value: Any, where: str) -> Any:
    if name in _FLOAT_FIELDS:
        return _as_float(value, where)
    if name in _INT_FIELDS:
        return _as_int(value, where)
    if name in _BOOL_FIELDS:
        return _as_bool(value, where)
    if name in _TUPLE_FIELDS:
        return _as_str_tuple(value, where)
    if name in _CHOICES:
        return _as_choice(value, _CHOICES[name], where)
    return _as_str(value, where)


def _as_bool(value: Any, where: str) -> bool:
    if not isinstance(value, bool):
        raise SnapshotValidationError(where, "必须是布尔值")
    return value


def _check_range(name: str, value: Any, where: str) -> None:
    bounds = _RANGES.get(name)
    if bounds is None:
        return
    low, high = bounds
    if not low < value <= high:
        raise SnapshotValidationError(where, f"必须位于 ({low}, {high}]")


def _as_mapping(value: Any, where: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise SnapshotValidationError(where, "必须是 JSON 对象")
    return value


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


def _as_str(value: Any, where: str) -> str:
    if not isinstance(value, str) or not value:
        raise SnapshotValidationError(where, "必须是非空字符串")
    return value


def _as_choice(value: Any, allowed: frozenset[str], where: str) -> str:
    text = _as_str(value, where)
    if text not in allowed:
        raise SnapshotValidationError(where, f"必须是 {sorted(allowed)} 之一")
    return text


def _as_str_tuple(value: Any, where: str) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise SnapshotValidationError(where, "必须是字符串数组")
    return tuple(_as_str(item, where) for item in value)
