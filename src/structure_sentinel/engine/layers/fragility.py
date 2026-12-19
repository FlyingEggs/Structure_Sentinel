"""第 3.6 层：脆弱性状态——只出「状态标签 + 敞口乘数」，**不做方向否决**。

判定（卡 7-3 §4.1，条件而非方向）：

- 压缩 **且** 拥挤 → ``HIGH_FRAGILE``（乘数 0.5）
- （压缩 **或** 拥挤）**且** 偏离极高 → ``FRAGILE_TENSION``（乘数 0.7）
- 只有持仓衰减 → ``FRAGILE_DECAY``（乘数取 ``fragility_decay_multiplier``，默认 1.0 只留标签）
- 都不成立 → ``STABLE``（1.0）
- 整体缺输入 → ``UNKNOWN`` + ``assessed=False``（``NO_INPUT``）

为什么只给乘数不给方向：波动压缩 / 拥挤度是**条件**不是信号
（Moreira & Muir 2016 的"高波动时少拿风险"靠缩放敞口；Daniel & Moskowitz 2014
的恐慌态同样只用于动态仓位）。方向与否决归 L0/L2/L5/L9——
本模块不得出现任何"不交易 / 否决"类关键词（有测试守这条边界）。
"""

from __future__ import annotations

from dataclasses import replace

from structure_sentinel.models.contracts import FragilityResult
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.models.market import (
    FRAGILITY_PERCENTILE_MAX,
    FRAGILITY_PERCENTILE_MIN,
    FragilityInput,
)
from structure_sentinel.services.thresholds import DEFAULT_THRESHOLDS, Thresholds

UNKNOWN = "UNKNOWN"
STABLE = "STABLE"
HIGH_FRAGILE = "HIGH_FRAGILE"
FRAGILE_TENSION = "FRAGILE_TENSION"
FRAGILE_DECAY = "FRAGILE_DECAY"

NO_INPUT = "NO_INPUT"
OK = "OK"
COMPRESSION_AND_CROWDING = "COMPRESSION_AND_CROWDING"
TENSION = "TENSION"
POSITION_DECAY = "POSITION_DECAY"

WHERE = "fragility"
CLEAR_MULTIPLIER = 1.0
# 标签 → 敞口乘数（常量表：调参改这里，模块级常量不会被变异）
MULTIPLIERS: dict[str, float] = {
    HIGH_FRAGILE: 0.5,
    FRAGILE_TENSION: 0.7,
    FRAGILE_DECAY: 0.8,
    STABLE: CLEAR_MULTIPLIER,
    UNKNOWN: CLEAR_MULTIPLIER,
}


def evaluate_fragility(
    snapshot: FragilityInput | None,
    thresholds: Thresholds = DEFAULT_THRESHOLDS,
) -> FragilityResult:
    """输入缺失 → ``UNKNOWN`` + ``assessed=False``；有输入按条件给标签与乘数。"""
    if snapshot is None:
        return FragilityResult(
            label=UNKNOWN,
            position_multiplier=CLEAR_MULTIPLIER,
            assessed=False,
            reason=NO_INPUT,
        )
    compression = _validated(snapshot.compression_percentile, "compression_percentile")
    crowding = _validated(snapshot.crowding_percentile, "crowding_percentile")
    deviation = _validated(snapshot.deviation_percentile, "deviation_percentile")
    compressed = _at_or_below(compression, thresholds.fragility_compression_below)
    crowded = _at_or_above(crowding, thresholds.fragility_crowding_above)
    deviated = _at_or_above(deviation, thresholds.fragility_deviation_above)
    assessed = (
        compression is not None and crowding is not None and deviation is not None
    )
    if compressed and crowded:
        base = _graded(HIGH_FRAGILE, COMPRESSION_AND_CROWDING, assessed)
    elif (compressed or crowded) and deviated:
        base = _graded(FRAGILE_TENSION, TENSION, assessed)
    elif snapshot.decay != "NONE":
        base = FragilityResult(
            label=FRAGILE_DECAY,
            position_multiplier=thresholds.fragility_decay_multiplier,
            assessed=assessed,
            reason=POSITION_DECAY,
        )
    else:
        base = _graded(STABLE, OK, assessed)
    return _apply_spiral(base, snapshot.spiral_trigger is True, thresholds)


def _apply_spiral(
    result: FragilityResult, spiral: bool, thresholds: Thresholds
) -> FragilityResult:
    """螺旋触发（卡 8-7）只缩敞口：标签不变、只乘 ``spiral_position_multiplier``（默认 1.0）。

    未触发时原样返回 —— 保证默认阈值下结果与卡 8-6 逐字段一致。
    """
    if not spiral:
        return result
    return replace(
        result,
        position_multiplier=(
            result.position_multiplier * thresholds.spiral_position_multiplier
        ),
        spiral=True,
    )


def _graded(label: str, reason: str, assessed: bool) -> FragilityResult:
    return FragilityResult(
        label=label,
        position_multiplier=MULTIPLIERS[label],
        assessed=assessed,
        reason=reason,
    )


def _validated(value: float | None, field: str) -> float | None:
    """分位必须在 0–100；越界直接报错（禁止把脏数据当成"不脆弱"）。"""
    if value is None:
        return None
    if value < FRAGILITY_PERCENTILE_MIN or value > FRAGILITY_PERCENTILE_MAX:
        raise SnapshotValidationError(
            f"{WHERE}.{field}",
            f"分位必须在 {FRAGILITY_PERCENTILE_MIN:.0f}–{FRAGILITY_PERCENTILE_MAX:.0f} 之间，实际 {value}",
        )
    return value


def _at_or_below(value: float | None, bound: float) -> bool:
    return value is not None and value <= bound


def _at_or_above(value: float | None, bound: float) -> bool:
    return value is not None and value >= bound
