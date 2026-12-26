"""卡 9-44 C 段：**只在品类内**按可观测信号调整「秩」（跨品类秩不可比较，D/R3）。

三条规则（用户 2026-12-23 的框架）：

- **R1 证伪（falsification）触发** → 该品类 **L0 的结构锚下调、战术锚上调**；
- **R2 动量/机械流读数进极端分位**（`momentum_extreme`）→ **L4 的动量锚上调、结构流下调**；
- **R3 跨品类秩不比较**：本模块 API **只接收一个 `asset_class`**，物理上无法跨品类比大小。

约定（表里保证、`tests/test_services_anchor_calibration.py` 钉住）：**每层列表最后一个 = 战术/动量锚**
（`L0` 末位是战术锚、`L4` 末位是动量锚），所以「上调」= 把末位提到最前（`promote_last`）。

阈值全部来自表里的 `observable`（D5，禁主观量）；观测量缺失 → ``SnapshotValidationError``（不猜）。
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.anchor_table import (
    LAYER_L0,
    LAYER_L3_5,
    LAYER_L4,
    LAYER_L5,
    calibration_of,
    rank_of,
)

WHERE = "anchor_calibration"
RULE_FALSIFICATION = "falsification"
RULE_MOMENTUM = "momentum_extreme"
PROMOTE_LAYER_BY_RULE: dict[str, str] = {
    RULE_FALSIFICATION: LAYER_L0,
    RULE_MOMENTUM: LAYER_L4,
}
LAYERS: tuple[str, ...] = (LAYER_L0, LAYER_L3_5, LAYER_L4, LAYER_L5)
OBSERVABLE_MISSING = "缺观测量"


@dataclass(frozen=True, slots=True)
class CalibrationResult:
    """一次品类内校准的结果：两条规则是否触发 + 校准后的四层秩。"""

    asset_class: str
    falsification_triggered: bool
    momentum_extreme: bool
    ranks: Mapping[str, tuple[str, ...]]

    @property
    def triggered(self) -> bool:
        return self.falsification_triggered or self.momentum_extreme


def promote_last(keys: tuple[str, ...]) -> tuple[str, ...]:
    """把**末位**（战术/动量锚）提到最前；长度 ≤1 原样返回。"""
    if len(keys) <= 1:
        return keys
    return (keys[-1], *keys[:-1])


def _compare(observable: str, value: object, op: str, threshold: object) -> bool:
    """按表里的 `op` 比较观测量与阈值；`eq` 走字符串，其余只接受数值。"""
    if op == "eq":
        return str(value) == str(threshold)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SnapshotValidationError(
            f"{WHERE}.observable", f"{observable} 不是数值：{value!r}"
        )
    if isinstance(threshold, bool) or not isinstance(threshold, (int, float)):
        raise SnapshotValidationError(
            f"{WHERE}.threshold", f"{observable} 的阈值不是数值：{threshold!r}"
        )
    numeric = float(value)
    limit = float(threshold)
    handlers: dict[str, bool] = {
        "lt": numeric < limit,
        "gt": numeric > limit,
        "le": numeric <= limit,
        "ge": numeric >= limit,
    }
    return handlers.get(op, False)


def _rule_fires(
    asset_class: str,
    rule_name: str,
    observables: Mapping[str, object],
    *,
    table: Mapping[str, Any] | None,
) -> bool:
    rule = calibration_of(asset_class, table=table)[rule_name]
    observable = str(rule["observable"])
    if observable not in observables:
        raise SnapshotValidationError(
            f"{WHERE}.observable",
            f"{asset_class}/{rule_name} 缺观测量 {observable}（{OBSERVABLE_MISSING}）",
        )
    return _compare(
        observable, observables[observable], str(rule["op"]), rule["threshold"]
    )


def evaluate(
    asset_class: str,
    observables: Mapping[str, object],
    *,
    table: Mapping[str, Any] | None = None,
) -> CalibrationResult:
    """跑该品类的两条校准规则，返回**校准后的秩**（只在品类内调整，R3）。"""
    fired = {
        rule_name: _rule_fires(asset_class, rule_name, observables, table=table)
        for rule_name in PROMOTE_LAYER_BY_RULE
    }
    ranks: dict[str, tuple[str, ...]] = {}
    for layer in LAYERS:
        keys = rank_of(asset_class, layer, table=table)
        promoted = any(
            fired[rule_name] and PROMOTE_LAYER_BY_RULE[rule_name] == layer
            for rule_name in PROMOTE_LAYER_BY_RULE
        )
        ranks[layer] = promote_last(keys) if promoted else keys
    return CalibrationResult(
        asset_class=asset_class,
        falsification_triggered=fired[RULE_FALSIFICATION],
        momentum_extreme=fired[RULE_MOMENTUM],
        ranks=ranks,
    )


__all__ = [
    "RULE_FALSIFICATION",
    "RULE_MOMENTUM",
    "CalibrationResult",
    "evaluate",
    "promote_last",
]
