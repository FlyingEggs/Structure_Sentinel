"""卡 9-52：`services.sweep_relay` —— 扫荡后三态确认（只观察）+ 候选卡渲染。"""

from __future__ import annotations

from dataclasses import replace

import pytest

from structure_sentinel.models.contracts import PriceBar
from structure_sentinel.models.market import FundingFlowSnapshot
from structure_sentinel.services import sweep_relay as sr
from structure_sentinel.services.sweep_events import SIDE_ABOVE, SIDE_BELOW, SweepEvent

EVENT_INDEX = 4
HORIZON = 2
CONTRACTING = (5.0, 5.0)
EXPANDING = (12.0, 12.0)
BASELINE = (10.0, 10.0)
REMINDER_LINES = 3


def _bars(volumes: tuple[float, ...]) -> tuple[PriceBar, ...]:
    return tuple(
        PriceBar(
            close=100.0 + index, volume=volume, high=101.0 + index, low=99.0 + index
        )
        for index, volume in enumerate(volumes)
    )


def _event(side: str = SIDE_ABOVE, *, reclaimed: bool = True) -> SweepEvent:
    return SweepEvent(
        kind="swing_sweep",
        side=side,
        index=EVENT_INDEX,
        level=101.0,
        penetration_pct=0.5,
        reclaimed=reclaimed,
    )


def _series(*, after: tuple[float, float] = EXPANDING) -> tuple[PriceBar, ...]:
    """8 根：idx 2–3 是事件**前**的基线、idx 4 是事件根、idx 5–6 是事件**后**（由 ``after`` 指定）。"""
    volumes = (10.0, 10.0, *BASELINE, 10.0, *after, 10.0)
    return _bars(volumes)


def test_confirmed_when_oi_cvd_and_volume_all_support() -> None:
    """三项齐且都支持 → ``RELAY_CONFIRMED``（量能未衰竭、OI 升、CVD 同向）。"""
    funding = FundingFlowSnapshot(
        open_interest_change_pct=1.5, taker_buy_sell_ratio=1.2
    )

    verdict = sr.evaluate_relay(
        _series(), _event(SIDE_ABOVE), funding=funding, horizon=HORIZON
    )

    assert verdict.state == sr.RELAY_CONFIRMED
    assert (verdict.oi_supports, verdict.cvd_supports, verdict.volume_supports) == (
        True,
        True,
        True,
    )
    assert verdict.volume_ratio == pytest.approx(1.2)


def test_missing_when_volume_contracts_after_the_sweep() -> None:
    """量能收缩（后/前 = 0.5 < 1）→ 不支持接力 ⇒ ``RELAY_MISSING``。"""
    funding = FundingFlowSnapshot(
        open_interest_change_pct=1.5, taker_buy_sell_ratio=1.2
    )

    verdict = sr.evaluate_relay(
        _series(after=CONTRACTING), _event(), funding=funding, horizon=HORIZON
    )

    assert verdict.state == sr.RELAY_MISSING
    assert verdict.volume_supports is False
    assert verdict.volume_ratio == pytest.approx(0.5)


@pytest.mark.parametrize(
    ("side", "ratio", "expected"),
    [
        (SIDE_ABOVE, 1.2, True),
        (SIDE_ABOVE, 0.8, False),
        (SIDE_ABOVE, 1.0, False),
        (SIDE_BELOW, 0.8, True),
        (SIDE_BELOW, 1.2, False),
        (SIDE_BELOW, 1.0, False),
    ],
    ids=[
        "above-buy",
        "above-sell",
        "above-flat",
        "below-sell",
        "below-buy",
        "below-flat",
    ],
)
def test_cvd_side_must_match_the_continuation_direction(
    side: str, ratio: float, expected: bool
) -> None:
    """CVD 代理要跟「扫荡后的延续方向」同向才算接力（上方扫看买盘、下方扫看卖盘，1.0 算中性）。"""
    funding = FundingFlowSnapshot(
        open_interest_change_pct=1.0, taker_buy_sell_ratio=ratio
    )

    verdict = sr.evaluate_relay(
        _series(), _event(side), funding=funding, horizon=HORIZON
    )

    assert verdict.cvd_supports is expected


@pytest.mark.parametrize(
    ("funding", "missing_dimension"),
    [
        (None, "oi+cvd"),
        (FundingFlowSnapshot(), "oi+cvd"),
        (FundingFlowSnapshot(open_interest_change_pct=1.0), "cvd"),
        (FundingFlowSnapshot(taker_buy_sell_ratio=1.2), "oi"),
    ],
    ids=["no-funding", "empty-funding", "no-taker", "no-oi-change"],
)
def test_any_missing_dimension_gives_unknown(
    funding: FundingFlowSnapshot | None, missing_dimension: str
) -> None:
    """D2：任一维度缺数据 → ``RELAY_UNKNOWN``（缺哪个维度如实暴露，不给「确认」）。"""
    verdict = sr.evaluate_relay(_series(), _event(), funding=funding, horizon=HORIZON)

    assert verdict.state == sr.RELAY_UNKNOWN
    gaps = [
        name
        for name, flag in (("oi", verdict.oi_supports), ("cvd", verdict.cvd_supports))
        if flag is None
    ]
    assert "+".join(gaps) == missing_dimension


def test_volume_ratio_is_none_when_window_is_short() -> None:
    """事件前/后不足 ``horizon`` 根（或前值为 0）→ ``volume_ratio`` 为 None（不拿残样本凑）。"""
    funding = FundingFlowSnapshot(
        open_interest_change_pct=1.0, taker_buy_sell_ratio=1.2
    )

    early = sr.evaluate_relay(
        _series(), replace(_event(), index=0), funding=funding, horizon=HORIZON
    )
    late = sr.evaluate_relay(
        _series(), replace(_event(), index=7), funding=funding, horizon=HORIZON
    )

    assert early.volume_ratio is None
    assert late.volume_ratio is None
    assert early.state == sr.RELAY_UNKNOWN
    assert sr.volume_ratio(_bars((0.0, 0.0, 10.0, 10.0)), 2, horizon=HORIZON) is None


def test_render_reminder_carries_the_three_mandatory_elements() -> None:
    """D3：候选卡必须同时出现「候选」「三态」「9-51 无统计优势」。"""
    funding = FundingFlowSnapshot(
        open_interest_change_pct=-1.0, taker_buy_sell_ratio=0.9
    )
    verdict = sr.evaluate_relay(_series(), _event(), funding=funding, horizon=HORIZON)

    lines = sr.render_reminder(verdict)
    text = "\n".join(lines)

    assert len(lines) == REMINDER_LINES
    assert "候选衰竭点（只观察，不是入场信号）" in lines[0]
    assert "上方扫荡 @ 101" in lines[0]
    assert "收回=是" in lines[0]
    assert "三态=RELAY_MISSING" in lines[1]
    assert "量能 ×1.20" in lines[1]
    assert "9-51" in text and "无统计优势" in text
