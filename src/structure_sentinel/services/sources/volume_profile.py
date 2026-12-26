"""L3 燃料代理：用成交密集区（volume profile）替代清算热图。

**口径差异必须记住**（本模块存在的唯一理由）：
- 清算热图 = **待爆仓的强制平仓量**（还没发生，是"将来的市价单"）；
- 成交密集区 = **已成交的换手量**（已经发生，是"过去的成交"）。

两者都表达"价格上的厚度"，但**不是同一个东西**。所以这里产出的每一个 zone 都自报
``source="volume_profile"``、``quality="MEDIUM"``，引擎按
``FUEL_QUALITY_WEIGHT["MEDIUM"]=0.7`` 折算，绝不当成真热图。

``side`` 的口径沿用既有的推力约定：**现价上方 → ``short``（上方密集带 = 上涨阻力），
下方 → ``long``（下方密集带 = 下跌阻力）**。这是方向标签，不代表那里真有清算单。

拿不到就说拿不到：可用 K 线少于 ``bins`` 根、价格区间退化（高低点相同）、
单根 K 线缺 ``high``/``low`` 时都不硬造，直接返回空元组。
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from structure_sentinel.models.contracts import PriceBar
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.models.market import (
    FUEL_SOURCE_VOLUME_PROFILE,
    FuelQuality,
    LiquidationZone,
    ZoneSide,
)

WHERE = "volume_profile"
DEFAULT_BINS = 24
DEFAULT_LOOKBACK_BARS = 168
# 典型价 = (high + low + close) / 3
TYPICAL_DIVISOR = 3.0
# 桶中心相对桶左边界偏移半个桶宽
HALF_BIN = 0.5
# 成交密集区是代理数据，不是真热图 —— 质量固定 MEDIUM
QUALITY_PROFILE: FuelQuality = "MEDIUM"
# 卡 9-51：时间衰减的半步（半衰期定义），仅当 decay_half_life_bars > 0 时生效
DECAY_HALF = 0.5
# 卡 9-52 D4（用户 2026-12-25 拍板）：**代理口径默认打开衰减** —— 半衰期 48 根
# （1h ≈ 2 天、1d ≈ 48 天；9-51 读数：打开后剩余燃料 −31%~−42%）。`decay_half_life_bars=0` 可关。
DEFAULT_DECAY_HALF_LIFE_BARS = 48


@dataclass(frozen=True, slots=True)
class _Bar:
    """可参与分桶的一根 K 线（已确认 high/low 就位）。"""

    high: float
    low: float
    close: float
    volume: float

    @property
    def typical(self) -> float:
        """典型价：成交量的价格代表值。"""
        return (self.high + self.low + self.close) / TYPICAL_DIVISOR


def build_zones(
    bars: Sequence[PriceBar],
    price: float,
    *,
    bins: int = DEFAULT_BINS,
    lookback_bars: int = DEFAULT_LOOKBACK_BARS,
    decay_half_life_bars: int = DEFAULT_DECAY_HALF_LIFE_BARS,
) -> tuple[LiquidationZone, ...]:
    """把 K 线折成 ``LiquidationZone`` 列表（按价格升序；数据不足返回空）。

    ``decay_half_life_bars``（卡 9-51 引入，**卡 9-52 D4 起默认 = 48 根，即代理口径默认打开衰减**）：
    每个桶按「最后一次被成交距今多少根」做**时间衰减**（半衰期），
    ``consumed_ratio = 1 − 0.5^(age / half_life)`` ⇒ ``remaining_usd`` 随时间打折
    （成交密集带是代理，不是真清算带，衰减口径同样是代理口径，见模块 docstring）；
    ``decay_half_life_bars=0`` 可关（回到 9-51 之前的口径）。
    """
    _require_positive(bins, "bins")
    _require_positive(lookback_bars, "lookback_bars")
    _require_non_negative(decay_half_life_bars, "decay_half_life_bars")
    _require_price(price)
    window = _usable(bars[-lookback_bars:])
    if len(window) < bins:
        return ()
    low = min(bar.low for bar in window)
    high = max(bar.high for bar in window)
    if high <= low:
        return ()
    width = (high - low) / bins
    totals, last_seen = _accumulate(window, low=low, width=width, bins=bins)
    consumed = [
        _decayed_ratio(len(window) - 1 - last_seen[index], decay_half_life_bars)
        for index in range(bins)
    ]
    return _to_zones(totals, consumed, low=low, width=width, price=price)


def _usable(bars: Sequence[PriceBar]) -> tuple[_Bar, ...]:
    """只留下 high/low 齐全的 K 线：缺字段不能参与分桶（不猜）。"""
    out: list[_Bar] = []
    for bar in bars:
        if bar.high is None or bar.low is None:
            continue
        out.append(_Bar(high=bar.high, low=bar.low, close=bar.close, volume=bar.volume))
    return tuple(out)


def _accumulate(
    window: Sequence[_Bar], *, low: float, width: float, bins: int
) -> tuple[list[float], list[int]]:
    """把每根 K 线的成交额（量 × 典型价）累加到它所属的价格桶；同时记「该桶最后一次被成交」的下标。"""
    totals = [0.0] * bins
    last_seen = [-1] * bins
    for position, bar in enumerate(window):
        if bar.volume <= 0.0:
            continue
        index = min(int((bar.typical - low) / width), bins - 1)
        totals[index] += bar.volume * bar.typical
        last_seen[index] = position
    return totals, last_seen


def _to_zones(
    totals: Sequence[float],
    consumed: Sequence[float],
    *,
    low: float,
    width: float,
    price: float,
) -> tuple[LiquidationZone, ...]:
    """把非空桶翻译成 zone；桶中心高于现价记为上方（``short``），否则下方。"""
    zones: list[LiquidationZone] = []
    for index, total in enumerate(totals):
        if total <= 0.0:
            continue
        center = low + (index + HALF_BIN) * width
        side: ZoneSide = "short" if center > price else "long"
        zones.append(
            LiquidationZone(
                price=center,
                notional_usd=total,
                side=side,
                consumed_ratio=consumed[index],
                quality=QUALITY_PROFILE,
                source=FUEL_SOURCE_VOLUME_PROFILE,
            )
        )
    return tuple(zones)


def _decayed_ratio(age_bars: int, half_life_bars: int) -> float:
    """时间衰减：``1 − 0.5^(age / half_life)``；``half_life_bars<=0`` → 0（不衰减，9-51 之前的行为）。"""
    if half_life_bars <= 0:
        return 0.0
    return 1.0 - math.pow(DECAY_HALF, max(age_bars, 0) / half_life_bars)


def _require_positive(value: int, field: str) -> None:
    if value <= 0:
        raise SnapshotValidationError(f"{WHERE}.{field}", "必须为正整数")


def _require_non_negative(value: int, field: str) -> None:
    if value < 0:
        raise SnapshotValidationError(f"{WHERE}.{field}", "不能为负")


def _require_price(price: float) -> None:
    if price <= 0.0:
        raise SnapshotValidationError(f"{WHERE}.price", "必须为正数")
