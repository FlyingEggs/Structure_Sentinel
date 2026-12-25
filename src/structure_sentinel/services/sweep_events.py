"""卡 9-51：扫荡事件（sweep）检测 + 前向结果统计（纯函数，零 I/O）。

两种口径（用户 2026-12-25 拍板「两者都做」）：

- ``swing_sweep``：刺破前 ``SWING_LOOKBACK`` 根的极值、**收盘收回**到极值内侧 → 上方/下方扫荡；
- ``band_sweep``：``volume_profile.build_zones`` 的**成交密集带**（窗口截至第 i−1 根），
  第 i 根刺破最近一档带价、收盘收回带内侧 → 上方/下方带扫荡。

这两条都**不是入场信号**（提醒 A）：它们只输出**事件**。而且 ``band_sweep`` 用的是成交密集带、
**不是真实清算带**（本机无真清算数据，见卡 9-51 §0）；``swing_sweep`` 是通用的流动性扫荡定义。

可回测口径（D1/D2）：

- 事件只用第 i 根收盘时已知的信息（当根 high/low/close + 截至 i−1 的窗口），不偷看未来；
- ``forward_pct`` = ``close[i + horizon] / close[i] − 1``（horizon 根之后）；
- 「反转」= 上方扫荡后 ``forward_pct < 0``、下方扫荡后 ``forward_pct > 0``；
- 基线 = 同一 horizon 上**全体非事件 K 线**的同向比例；``edge_pp`` = 事件反转率 − 基线（百分点）。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from structure_sentinel.models.contracts import PriceBar
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.sources.volume_profile import build_zones

WHERE = "sweep_events"
SWING_LOOKBACK = 20
BAND_LOOKBACK_BARS = 168
BAND_BINS = 24
DEFAULT_HORIZON = 5
PERCENT = 100.0
KIND_SWING = "swing_sweep"
KIND_BAND = "band_sweep"
SIDE_ABOVE = "above"
SIDE_BELOW = "below"
KINDS: tuple[str, ...] = (KIND_SWING, KIND_BAND)
SIDES: tuple[str, ...] = (SIDE_ABOVE, SIDE_BELOW)
# band 口径只关心「最近一档」：带由 volume_profile 给出，上方取最低价、下方取最高价
ABOVE_ZONE_SIDE = "short"
BELOW_ZONE_SIDE = "long"


@dataclass(frozen=True, slots=True)
class SweepEvent:
    """一次扫荡（价格刺破某个价位；``reclaimed`` = 收盘是否收回内侧）。"""

    kind: str
    side: str
    index: int
    level: float
    penetration_pct: float
    reclaimed: bool


@dataclass(frozen=True, slots=True)
class SweepStats:
    """``kind × side`` 一组事件的对照统计（含基线）。"""

    kind: str
    side: str
    events: int
    reversals: int
    reversal_rate: float | None
    baseline_rate: float | None
    edge_pp: float | None


def swing_sweeps(
    bars: Sequence[PriceBar], *, lookback: int = SWING_LOOKBACK
) -> tuple[SweepEvent, ...]:
    """前高/前低扫荡：第 i 根的高点 > 前 ``lookback`` 根最高价（或低点 < 最低价）。"""
    _require_positive(lookback, "lookback")
    events: list[SweepEvent] = []
    for index in range(lookback, len(bars)):
        rng = _range_of(bars[index])
        prior = _prior_range(bars[index - lookback : index])
        if rng is None or prior is None:
            continue
        low, high = rng
        prior_low, prior_high = prior
        if high > prior_high:
            events.append(
                _above_event(KIND_SWING, index, prior_high, high, bars[index].close)
            )
        elif low < prior_low:
            events.append(
                _below_event(KIND_SWING, index, prior_low, low, bars[index].close)
            )
    return tuple(events)


def band_sweeps(
    bars: Sequence[PriceBar],
    *,
    lookback_bars: int = BAND_LOOKBACK_BARS,
    bins: int = BAND_BINS,
) -> tuple[SweepEvent, ...]:
    """成交密集带扫荡：只用截至 i−1 根的窗口算带（不偷看当根），再看第 i 根是否刺破最近一档。"""
    events: list[SweepEvent] = []
    for index in range(lookback_bars, len(bars)):
        rng = _range_of(bars[index])
        if rng is None:
            continue
        zones = build_zones(
            bars[index - lookback_bars : index],
            bars[index - 1].close,
            bins=bins,
            lookback_bars=lookback_bars,
        )
        level_above = _nearest_level(zones, ABOVE_ZONE_SIDE, pick_min=True)
        level_below = _nearest_level(zones, BELOW_ZONE_SIDE, pick_min=False)
        low, high = rng
        close = bars[index].close
        if level_above is not None and high > level_above:
            events.append(_above_event(KIND_BAND, index, level_above, high, close))
        if level_below is not None and low < level_below:
            events.append(_below_event(KIND_BAND, index, level_below, low, close))
    return tuple(events)


def all_sweeps(
    bars: Sequence[PriceBar],
    *,
    lookback: int = SWING_LOOKBACK,
    lookback_bars: int = BAND_LOOKBACK_BARS,
    bins: int = BAND_BINS,
) -> tuple[SweepEvent, ...]:
    """两种口径合并（先 swing 后 band，各自按 index 升序）。"""
    return (
        *swing_sweeps(bars, lookback=lookback),
        *band_sweeps(bars, lookback_bars=lookback_bars, bins=bins),
    )


def forward_return(
    bars: Sequence[PriceBar], index: int, *, horizon: int = DEFAULT_HORIZON
) -> float | None:
    """第 ``index`` 根收盘到 ``index + horizon`` 根收盘的收益率；越界/非法基价 → ``None``。"""
    _require_positive(horizon, "horizon")
    target = index + horizon
    if index < 0 or target >= len(bars):
        return None
    base = bars[index].close
    if base <= 0.0:
        return None
    return bars[target].close / base - 1.0


def summarize(
    bars: Sequence[PriceBar],
    events: Sequence[SweepEvent],
    *,
    horizon: int = DEFAULT_HORIZON,
    reclaimed_only: bool = True,
) -> tuple[SweepStats, ...]:
    """``kind × side`` 分组统计：事件数 / 反转数 / 反转率 / 基线 / 差值（百分点）。"""
    baseline = _baseline_rates(bars, horizon)
    query = _Query(
        bars=bars, events=events, horizon=horizon, reclaimed_only=reclaimed_only
    )
    return tuple(
        _stats_of(query, kind, side, baseline[side]) for kind in KINDS for side in SIDES
    )


@dataclass(frozen=True, slots=True)
class _Query:
    """一轮统计的公共上下文（样本 + horizon + 是否只算收回）——避免长参数表。"""

    bars: Sequence[PriceBar]
    events: Sequence[SweepEvent]
    horizon: int
    reclaimed_only: bool

    def forwards(self, kind: str, side: str) -> list[float]:
        """该组事件的 horizon 前向收益（越界的丢掉）。"""
        picked = [
            event
            for event in self.events
            if event.kind == kind
            and event.side == side
            and (event.reclaimed or not self.reclaimed_only)
        ]
        return [
            value
            for value in (
                forward_return(self.bars, event.index, horizon=self.horizon)
                for event in picked
            )
            if value is not None
        ]


def _stats_of(
    query: _Query, kind: str, side: str, baseline: float | None
) -> SweepStats:
    forwards = query.forwards(kind, side)
    reversals = sum(1 for value in forwards if _is_reversal(side, value))
    rate = None if not forwards else reversals / len(forwards)
    edge = None if rate is None or baseline is None else (rate - baseline) * PERCENT
    return SweepStats(
        kind=kind,
        side=side,
        events=len(forwards),
        reversals=reversals,
        reversal_rate=rate,
        baseline_rate=baseline,
        edge_pp=edge,
    )


def _baseline_rates(bars: Sequence[PriceBar], horizon: int) -> dict[str, float | None]:
    """全体 K 线在同一 horizon 上的方向比例（上方扫荡对应「跌」、下方扫荡对应「涨」）。"""
    forwards = [
        value
        for value in (
            forward_return(bars, index, horizon=horizon) for index in range(len(bars))
        )
        if value is not None
    ]
    if not forwards:
        return {SIDE_ABOVE: None, SIDE_BELOW: None}
    down = sum(1 for value in forwards if value < 0.0) / len(forwards)
    up = sum(1 for value in forwards if value > 0.0) / len(forwards)
    return {SIDE_ABOVE: down, SIDE_BELOW: up}


def _is_reversal(side: str, forward: float) -> bool:
    """上方扫荡后下跌、下方扫荡后上涨 = 反转。"""
    return forward < 0.0 if side == SIDE_ABOVE else forward > 0.0


def _above_event(
    kind: str, index: int, level: float, high: float, close: float
) -> SweepEvent:
    """上方刺破：穿透 = (high − level) / level；``reclaimed`` = 收盘回到 level 下方。"""
    return SweepEvent(
        kind=kind,
        side=SIDE_ABOVE,
        index=index,
        level=level,
        penetration_pct=(high - level) / level * PERCENT,
        reclaimed=close < level,
    )


def _below_event(
    kind: str, index: int, level: float, low: float, close: float
) -> SweepEvent:
    """下方刺破：穿透 = (level − low) / level；``reclaimed`` = 收盘回到 level 上方。"""
    return SweepEvent(
        kind=kind,
        side=SIDE_BELOW,
        index=index,
        level=level,
        penetration_pct=(level - low) / level * PERCENT,
        reclaimed=close > level,
    )


def _nearest_level(
    zones: Sequence[object], zone_side: str, *, pick_min: bool
) -> float | None:
    """最近一档的价位（上方取最低价、下方取最高价）；该侧没有带 → ``None``。"""
    prices = [
        float(getattr(zone, "price"))
        for zone in zones
        if getattr(zone, "side") == zone_side
    ]
    if not prices:
        return None
    return min(prices) if pick_min else max(prices)


def _range_of(bar: PriceBar) -> tuple[float, float] | None:
    """(low, high)；缺 high/low 的 K 线不参与（不猜）。"""
    if bar.high is None or bar.low is None:
        return None
    return bar.low, bar.high


def _prior_range(bars: Sequence[PriceBar]) -> tuple[float, float] | None:
    """窗口内的 (最低 low, 最高 high)；一根合格的都没有 → ``None``。"""
    ranges = [rng for rng in (_range_of(bar) for bar in bars) if rng is not None]
    if not ranges:
        return None
    return min(low for low, _ in ranges), max(high for _, high in ranges)


def _require_positive(value: int, field: str) -> None:
    if value <= 0:
        raise SnapshotValidationError(f"{WHERE}.{field}", "必须为正整数")
