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
) -> tuple[LiquidationZone, ...]:
    """把 K 线折成 ``LiquidationZone`` 列表（按价格升序；数据不足返回空）。"""
    _require_positive(bins, "bins")
    _require_positive(lookback_bars, "lookback_bars")
    _require_price(price)
    window = _usable(bars[-lookback_bars:])
    if len(window) < bins:
        return ()
    low = min(bar.low for bar in window)
    high = max(bar.high for bar in window)
    if high <= low:
        return ()
    width = (high - low) / bins
    totals = _accumulate(window, low=low, width=width, bins=bins)
    return _to_zones(totals, low=low, width=width, price=price)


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
) -> list[float]:
    """把每根 K 线的成交额（量 × 典型价）累加到它所属的价格桶。"""
    totals = [0.0] * bins
    for bar in window:
        if bar.volume <= 0.0:
            continue
        index = min(int((bar.typical - low) / width), bins - 1)
        totals[index] += bar.volume * bar.typical
    return totals


def _to_zones(
    totals: Sequence[float], *, low: float, width: float, price: float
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
                quality=QUALITY_PROFILE,
                source=FUEL_SOURCE_VOLUME_PROFILE,
            )
        )
    return tuple(zones)


def _require_positive(value: int, field: str) -> None:
    if value <= 0:
        raise SnapshotValidationError(f"{WHERE}.{field}", "必须为正整数")


def _require_price(price: float) -> None:
    if price <= 0.0:
        raise SnapshotValidationError(f"{WHERE}.price", "必须为正数")
