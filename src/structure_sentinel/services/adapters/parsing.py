"""适配层共享的取数校验：字段缺失/类型不对一律结构化报错，绝不填 0。

为什么抽公共模块：金属与商品两个适配器的字段口径不同，但"什么算缺失"必须一致；
三份各自实现就是三份真相（本项目已因此踩过坑）。
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from structure_sentinel.models.market import FuelQuality, LiquidationZone, ZoneSide
from structure_sentinel.services.sources import DataSourceError

RATIO_MIN = 0.0
RATIO_MAX = 1.0
HIGH_CONCENTRATION = 0.6
MEDIUM_CONCENTRATION = 0.4
SOURCE_UNKNOWN = "unknown"


def as_mapping(item: Any, where: str) -> Mapping[str, Any]:
    """要求 JSON 对象。"""
    if not isinstance(item, Mapping):
        raise DataSourceError(f"{where} 必须是 JSON 对象")
    return item


def require_number(mapping: Mapping[str, Any], name: str, where: str) -> float:
    """必填数值（int/float 且非 bool）。"""
    value = mapping.get(name)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise DataSourceError(f"{where}.{name} 缺失或非数值：{value!r}")
    return float(value)


def optional_number(mapping: Mapping[str, Any], name: str, where: str) -> float | None:
    """可选数值：缺字段返回 None（**不**用 0 冒充）。"""
    value = mapping.get(name)
    if value is None:
        return None
    return require_number(mapping, name, where)


def require_ratio(mapping: Mapping[str, Any], name: str, where: str) -> float:
    """比例必须落在 [0, 1]。"""
    value = require_number(mapping, name, where)
    if not RATIO_MIN <= value <= RATIO_MAX:
        raise DataSourceError(f"{where}.{name} 必须位于 [0, 1]：{value}")
    return value


def require_str(mapping: Mapping[str, Any], name: str, where: str) -> str:
    """必填非空字符串。"""
    value = mapping.get(name)
    if not isinstance(value, str) or not value.strip():
        raise DataSourceError(f"{where}.{name} 必须是非空字符串")
    return value.strip()


def quality_of(share: float) -> FuelQuality:
    """集中度 → 质量：≥60% 高、≥40% 中、其余低（与美股适配器同口径）。"""
    if share >= HIGH_CONCENTRATION:
        return "HIGH"
    if share >= MEDIUM_CONCENTRATION:
        return "MEDIUM"
    return "LOW"


def seat_zone(
    *,
    price: float,
    notional_usd: float,
    side: ZoneSide,
    concentration: float | None,
    source: str,
) -> LiquidationZone:
    """把"持仓/席位"翻译成引擎认的清算区（质量与来源必须带出去）。

    卡 8-8：`fuel_type` 固定为 ``SEAT_SQUEEZE``（龙虎榜席位与 CFTC 净持仓同属「持仓/席位驱动」一族）。
    """
    return LiquidationZone(
        price=price,
        notional_usd=notional_usd,
        side=side,
        quality=quality_of(concentration) if concentration is not None else "MEDIUM",
        source=source,
        fuel_type="SEAT_SQUEEZE",
    )
