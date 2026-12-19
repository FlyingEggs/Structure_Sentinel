"""判定阈值：全部具名、集中管理，可由快照或命令行覆盖。"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, fields, replace
from typing import Any

from structure_sentinel.models.errors import SnapshotValidationError


@dataclass(frozen=True, slots=True)
class Thresholds:
    """五步判定的全部阈值；调参只改这里，业务代码不散落魔数。"""

    priced_probability: float = 0.90
    partial_probability: float = 0.60
    zone_window_pct: float = 1.0
    top_address_concentration: float = 0.50
    squeeze_short_liquidation_share: float = 0.60
    probability_sum_tolerance: float = 0.02
    baseline_probability: float = 0.50
    funding_neutral_band: float = 0.00005
    asymmetry_tolerance: float = 0.05
    # —— 引擎口径（卡 4-2）——
    odds_threshold: float = 1.5
    # 卡 7-6：赚赔比下限（|止盈距离| ÷ |止损距离|）。卡 7-5 实测 PF 0.20 的根因：
    # 止盈取「最近燃料区」、止损固定 2%，两者之间原本没有任何 R:R 检查。
    min_reward_risk: float = 1.5
    # 卡 7-8：移动止损（trailing stop）。`trail_trigger_r = 0` 即**关闭**（默认 ⇒ 回测结果与卡 7-7 逐字段一致）；
    # 打开后：浮动盈利达 `trail_trigger_r × R` 时，止损收紧到「最有利价 ∓ trail_distance_r × R」（只收紧不放松）。
    trail_trigger_r: float = 0.0
    trail_distance_r: float = 1.0
    # 卡 7-10：分批止盈（分段离场）。`partial_take_profit_r = 0` 即**关闭**（默认 ⇒ 与卡 7-9 逐字段一致）；
    # 打开后：浮盈达 `partial_take_profit_r × R` 时先平掉 `partial_fraction` 比例，剩余腿继续走原规则。
    partial_take_profit_r: float = 0.0
    partial_fraction: float = 0.5
    adx_trend_threshold: float = 25.0
    atr_pct_min: float = 1.0
    atr_pct_max: float = 5.0
    # —— 第 0 层：宏观锚（卡 4-8）——
    us10y_above: float = 4.5
    volume_multiplier: float = 1.5
    retest_tolerance_pct: float = 0.3
    bars_confirmation: int = 2
    # —— 数据质量闸门 ——
    max_staleness_s: float = 60.0
    min_completeness: float = 0.80
    # —— L4/L5 口径（v2.2 补充）——
    base_rate_up: float = 0.45
    base_rate_down: float = 0.45
    base_rate_range: float = 0.10
    min_sustainable_signals: int = 2
    cvd_bearish_below: float = -1e8
    funding_rate_bearish_below: float = -0.01
    funding_rate_bullish_above: float = 0.01
    etf_flow_consecutive_days: int = 3
    # —— 第 10 层：黑天鹅窗口仓位乘数 ——
    blackout_position_multiplier: float = 0.5
    # —— 第 3.6 层：脆弱性状态（卡 7-3，分位统一 0–100）——
    fragility_compression_below: float = 15.0
    fragility_crowding_above: float = 90.0
    fragility_deviation_above: float = 95.0
    fragility_decay_multiplier: float = 1.0
    min_position_multiplier: float = 0.25
    # —— 卡 8-7：L3 形态解读 / L3.5 锚定 / L3.6 螺旋（全部默认中性 = 关闭）——
    # 上方墙（GAMMA_HEDGE）推力密度乘数：正 Gamma <1 是压制；负 Gamma >1 是加速触发位
    gamma_positive_wall_factor: float = 1.0
    gamma_negative_wall_factor: float = 1.0
    # L3.5 估值分位信号区间（0–100）：≤便宜线偏多、≥昂贵线偏空，中间不给信号
    anchor_valuation_cheap_below: float = 20.0
    anchor_valuation_expensive_above: float = 80.0
    # 锚定冲突（CONFLICT）时的赔率门槛倍率与仓位乘数（1.0 = 不生效）
    anchor_conflict_odds_multiplier: float = 1.0
    anchor_conflict_position_multiplier: float = 1.0
    # L3.6 螺旋触发时的仓位乘数（1.0 = 不惩罚；只降仓，不做方向否决）
    spiral_position_multiplier: float = 1.0


DEFAULT_THRESHOLDS = Thresholds()

THRESHOLD_NAMES: frozenset[str] = frozenset(item.name for item in fields(Thresholds))

# 卡 7-5：首轮校准网格（键必须是上表的字段名；值是待扫的候选）。
# 为什么放在这里而不是 `backtest/calibration.py`：架构测试禁止「回测子包里出现判定阈值名」
# （tests/test_architecture.py），网格属于阈值域数据，归阈值模块管。
#
# 卡 7-6：网格换成 `odds_threshold × min_reward_risk` = 9 点（≤ MAX_GRID_POINTS=24）。
# 去掉 `volume_multiplier` 轴：卡 7-5 实测它只是「成交数旋钮」（1.5→2.0 把 trades 从
# 1553 压到 810/714，期望仍为负），本轮把网格名额让给新的 R:R 轴。
# 卡 7-10：网格换成 **分段离场**（6 点，≤ MAX_GRID_POINTS=24）：
# `partial_take_profit_r(0.0,1.0,1.5) × partial_fraction(0.5,0.75)`，`min_reward_risk=2.0` /
# `trail_trigger_r=1.0` 仍为单值轴（钉住卡 7-8 的最佳出场口径）。
# 说明：`partial_take_profit_r=0.0` 的两行是**关闭对照**（数值必然相同 —— 关闭时分批比例不生效）。
CALIBRATION_GRID: dict[str, tuple[float, ...]] = {
    "min_reward_risk": (2.0,),
    "trail_trigger_r": (1.0,),
    "partial_take_profit_r": (0.0, 1.0, 1.5),
    "partial_fraction": (0.5, 0.75),
}


def resolve_thresholds(overrides: Mapping[str, float] | None) -> Thresholds:
    """把覆盖项合并到默认阈值；未知键直接报错，避免拼写错误静默失效。"""
    if not overrides:
        return DEFAULT_THRESHOLDS
    unknown = sorted(key for key in overrides if key not in THRESHOLD_NAMES)
    if unknown:
        raise SnapshotValidationError(
            "threshold_overrides", f"未知阈值键：{', '.join(unknown)}"
        )
    changes: dict[str, Any] = {key: float(value) for key, value in overrides.items()}
    return replace(DEFAULT_THRESHOLDS, **changes)
