"""卡 9-52：扫荡之后的「接力」三态确认（**只观察，不进 TradePlan**）。

背景（9-51 读数）：扫荡本身**没有统计优势**（1h 8 组 edge 全在 ±6.5pp 内、无一越 2 SE；1d 仅有的显著两组为负）。
所以本模块只回答一件事：**扫荡之后有没有「新资金接力」的迹象**（提醒 B），并且只给「候选」，不给入场。

三态（D1/D2）：

- ``RELAY_CONFIRMED``：三项**都**支持「新资金接力」——
  ① OI 上升（新仓进场，``open_interest_change_pct > 0``）；
  ② CVD 代理同向（扫上方 → ``taker_buy_sell_ratio > 1``；扫下方 → ``< 1``）；
  ③ 量能未衰竭（事件后 ``horizon`` 根均量 ÷ 事件前 ``horizon`` 根均量 ≥ ``VOLUME_RELIEF_RATIO``）；
- ``RELAY_MISSING``：三项齐但**至少一项不支持**（更可能是脉冲终点 → 候选衰竭点）；
- ``RELAY_UNKNOWN``：**任一维度缺数据** ⇒ 不猜、不给「确认」。

数据边界（如实写）：OI 变化与 taker 比来自**当期快照**（9-41 免费源，没有历史序列）⇒ 只对「刚发生的扫荡」有意义；
量能比由 K 线窗口算出（可回溯）。成交密集带是**代理**，不是清算带（9-51 D5）。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from structure_sentinel.models.contracts import PriceBar
from structure_sentinel.models.market import FundingFlowSnapshot
from structure_sentinel.services.sweep_events import SIDE_ABOVE, SweepEvent

RELAY_CONFIRMED = "RELAY_CONFIRMED"
RELAY_MISSING = "RELAY_MISSING"
RELAY_UNKNOWN = "RELAY_UNKNOWN"
RELAY_HORIZON = 3
# 量能「未衰竭」的门槛：事件后/事件前 ≥ 1.0 = 没有收缩
VOLUME_RELIEF_RATIO = 1.0
CVD_NEUTRAL_RATIO = 1.0
CANDIDATE_TITLE = "候选衰竭点（只观察，不是入场信号）"
REMINDER_FOOTNOTE = (
    "口径：成交密集带是代理不是清算带；卡 9-51 读数（1h 8 组 edge ±6.5pp 内、无一越 2 SE；"
    "1d 显著两组为负）⇒ 扫荡→反转无统计优势；三态只作观察记录，不进 TradePlan"
)
_SIDE_TEXT: dict[str, str] = {"above": "上方", "below": "下方"}
_FLAG_TEXT: dict[bool | None, str] = {True: "支持", False: "不支持", None: "缺"}


@dataclass(frozen=True, slots=True)
class RelayVerdict:
    """一次扫荡的三态结论 + 三个维度各自的判定（``None`` = 缺数据）。"""

    state: str
    event: SweepEvent
    oi_supports: bool | None
    cvd_supports: bool | None
    volume_supports: bool | None
    volume_ratio: float | None


def evaluate_relay(
    bars: Sequence[PriceBar],
    event: SweepEvent,
    *,
    funding: FundingFlowSnapshot | None,
    horizon: int = RELAY_HORIZON,
) -> RelayVerdict:
    """三态判定：三项全 True → 确认；有任一 None → UNKNOWN；否则 MISSING。"""
    ratio = volume_ratio(bars, event.index, horizon=horizon)
    oi = _oi_supports(funding)
    cvd = _cvd_supports(funding, event.side)
    volume = None if ratio is None else ratio >= VOLUME_RELIEF_RATIO
    return RelayVerdict(
        state=_state_of((oi, cvd, volume)),
        event=event,
        oi_supports=oi,
        cvd_supports=cvd,
        volume_supports=volume,
        volume_ratio=ratio,
    )


def volume_ratio(
    bars: Sequence[PriceBar], index: int, *, horizon: int = RELAY_HORIZON
) -> float | None:
    """事件后 ``horizon`` 根均量 ÷ 事件前 ``horizon`` 根均量；样本不够/前值非正 → ``None``。"""
    after = bars[index + 1 : index + 1 + horizon]
    before = bars[max(index - horizon, 0) : index]
    if len(after) < horizon or len(before) < horizon:
        return None
    base = sum(bar.volume for bar in before) / len(before)
    if base <= 0.0:
        return None
    return (sum(bar.volume for bar in after) / len(after)) / base


def render_reminder(verdict: RelayVerdict) -> tuple[str, ...]:
    """候选卡的固定三行（D3：必须带「候选 / 三态 / 9-51 无统计优势」三要素）。"""
    event = verdict.event
    side = _SIDE_TEXT.get(event.side, event.side)
    reclaimed = "是" if event.reclaimed else "否"
    ratio = "缺" if verdict.volume_ratio is None else f"×{verdict.volume_ratio:.2f}"
    return (
        f"{CANDIDATE_TITLE}：{side}扫荡 @ {event.level:.4g}"
        f"（穿透 {event.penetration_pct:.2f}%，收回={reclaimed}，第 {event.index} 根）",
        f"三态={verdict.state}（OI {_FLAG_TEXT[verdict.oi_supports]} · "
        f"CVD {_FLAG_TEXT[verdict.cvd_supports]} · 量能 {ratio} {_FLAG_TEXT[verdict.volume_supports]}）",
        REMINDER_FOOTNOTE,
    )


def _state_of(flags: Sequence[bool | None]) -> str:
    if any(flag is None for flag in flags):
        return RELAY_UNKNOWN
    return RELAY_CONFIRMED if all(flags) else RELAY_MISSING


def _oi_supports(funding: FundingFlowSnapshot | None) -> bool | None:
    """OI 变化 > 0 = 新仓进场（接力）；缺 → ``None``。"""
    if funding is None or funding.open_interest_change_pct is None:
        return None
    return funding.open_interest_change_pct > 0.0


def _cvd_supports(funding: FundingFlowSnapshot | None, side: str) -> bool | None:
    """CVD 代理与「扫荡后延续方向」同向才算接力（上方扫 → 买盘占优；下方扫 → 卖盘占优）。"""
    if funding is None or funding.taker_buy_sell_ratio is None:
        return None
    ratio = funding.taker_buy_sell_ratio
    return (
        ratio > CVD_NEUTRAL_RATIO if side == SIDE_ABOVE else ratio < CVD_NEUTRAL_RATIO
    )
