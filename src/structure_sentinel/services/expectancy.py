"""参考模型：盈亏比 / 胜率换算 / 期望 / Kelly（卡 9-27，纯函数、零 I/O）。

**这是价位几何换算的参考值，不是胜率预测。** 口径（卡 9-27 D4）：

- ``reward_risk``：``|目标 − 入场| / |入场 − 止损|``（与 9-17 ``watchlist_report.risk_reward`` 同式）；
- ``breakeven_win_rate``：``1 / (1 + R:R)`` —— 赢 RR、亏 1 时**不亏不赚**的胜率（恒等式）；
- ``win_rate``（几何参考胜率）：``(ln 入场 − ln 止损) / (ln 目标 − ln 止损)`` ——
  **对数空间、零漂移**随机游走「先到目标、后到止损」的概率（gambler's ruin / first-passage 的零漂移特例）；
  SHORT 镜像（止损在上、目标在下）；
- ``risk_probability``：``1 − win_rate``（先到止损的概率）；
- ``expectancy_r``：``p·R:R − (1−p)``（单位 R）；``expectancy_pct``：``p·目标幅度% − (1−p)·风险幅度%``；
- ``kelly_fraction``：满 Kelly ``f* = p − (1−p)/R:R``，**截断到 [0, 1]**（负 = 不建议下注）。

假设：零漂移、无成本、不跳空、不看波动率；真实胜率需用历史数据校准（另卡）。
"""

from __future__ import annotations

import math
from dataclasses import dataclass

DASH = "-"
PERCENT = 100.0

MODEL_DISCLAIMER = (
    "参考模型（价位几何换算，不是胜率预测）：保本胜率 = 1/(1+盈亏比)；"
    "几何参考胜率 = 对数空间零漂移先到目标的概率；期望 = 胜率×盈亏比 − 止损概率；"
    "Kelly = 满 Kelly 截断到 [0,1]（半 Kelly 才考虑）。假设：零漂移 / 无成本 / 不看波动率。"
)


@dataclass(frozen=True, slots=True)
class SetupModel:
    """一份参考模型结果；算不出的字段一律 ``None``（不猜、不填 0）。"""

    reward_risk: float | None = None
    breakeven_win_rate: float | None = None
    win_rate: float | None = None
    risk_probability: float | None = None
    expectancy_r: float | None = None
    expectancy_pct: float | None = None
    kelly_fraction: float | None = None


def reward_risk(
    entry: float | None, stop_loss: float | None, take_profit: float | None
) -> float | None:
    """``|目标 − 入场| / |入场 − 止损|``；缺价 / 入场非正 / 止损=入场 → ``None``。"""
    if entry is None or stop_loss is None or take_profit is None:
        return None
    if entry <= 0.0:
        return None
    risk = abs(entry - stop_loss)
    if not risk:
        return None
    return abs(take_profit - entry) / risk


def breakeven_win_rate(reward_risk: float | None) -> float | None:
    """``1 / (1 + R:R)``：赢 RR、亏 1 时不亏不赚的胜率；R:R 非正 → ``None``。"""
    if reward_risk is None or reward_risk <= 0.0:
        return None
    return 1.0 / (1.0 + reward_risk)


def geometric_win_rate(
    entry: float | None,
    stop_loss: float | None,
    take_profit: float | None,
    direction: str,
) -> float | None:
    """对数空间零漂移「先到目标再止损」的概率；价格非法 / 方向与价位矛盾 → ``None``。"""
    if entry is None or stop_loss is None or take_profit is None:
        return None
    if not all(price > 0.0 for price in (entry, stop_loss, take_profit)):
        return None
    if direction == "LONG":
        if not stop_loss < entry < take_profit:
            return None
        low, high = stop_loss, take_profit
    elif direction == "SHORT":
        if not take_profit < entry < stop_loss:
            return None
        low, high = take_profit, stop_loss
    else:
        return None
    return (math.log(entry) - math.log(low)) / (math.log(high) - math.log(low))


def expectancy_r(win_rate: float | None, reward_risk: float | None) -> float | None:
    """``p·R:R − (1−p)``：每 1 单位风险的期望收益（R）。"""
    if win_rate is None or reward_risk is None:
        return None
    return win_rate * reward_risk - (1.0 - win_rate)


def expectancy_pct(
    win_rate: float | None, risk_pct: float | None, reward_pct: float | None
) -> float | None:
    """``p·目标幅度% − (1−p)·风险幅度%``：每笔的期望价格收益（%）。"""
    if win_rate is None or risk_pct is None or reward_pct is None:
        return None
    return win_rate * reward_pct - (1.0 - win_rate) * risk_pct


def kelly_fraction(win_rate: float | None, reward_risk: float | None) -> float | None:
    """满 Kelly ``f* = p − (1−p)/R:R``，截断到 ``[0, 1]``（负 → 0 = 不建议下注）。"""
    if win_rate is None or reward_risk is None or reward_risk <= 0.0:
        return None
    raw = win_rate - (1.0 - win_rate) / reward_risk
    return max(0.0, min(1.0, raw))


def model_setup(  # noqa: PLR0913  # reason: 参考模型的公开入口（价位 3 + 方向 + 风险/目标幅度 2），逐项传参便于调用方对照
    entry: float | None,
    stop_loss: float | None,
    take_profit: float | None,
    direction: str,
    *,
    risk_pct: float | None = None,
    reward_pct: float | None = None,
) -> SetupModel:
    """一次算齐参考模型（盈亏比 / 保本胜率 / 几何胜率 / 止损概率 / 期望 / Kelly）。"""
    rr = reward_risk(entry, stop_loss, take_profit)
    win = geometric_win_rate(entry, stop_loss, take_profit, direction)
    return SetupModel(
        reward_risk=rr,
        breakeven_win_rate=breakeven_win_rate(rr),
        win_rate=win,
        risk_probability=None if win is None else 1.0 - win,
        expectancy_r=expectancy_r(win, rr),
        expectancy_pct=expectancy_pct(win, risk_pct, reward_pct),
        kelly_fraction=kelly_fraction(win, rr),
    )


__all__ = [
    "DASH",
    "MODEL_DISCLAIMER",
    "SetupModel",
    "breakeven_win_rate",
    "expectancy_pct",
    "expectancy_r",
    "geometric_win_rate",
    "kelly_fraction",
    "model_setup",
    "reward_risk",
]
