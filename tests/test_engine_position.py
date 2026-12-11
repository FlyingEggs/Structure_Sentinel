"""L7 仓位：风险预算推导仓位、杠杆取更严上限。"""

from __future__ import annotations

from dataclasses import replace

import pytest

from structure_sentinel.engine.layers.position import size_position
from structure_sentinel.services.adapters.btc import BTC_CONSTRAINTS, BTC_PARAMS

ENTRY = 100.0
STOP_2PCT = 98.0


def test_size_follows_risk_budget() -> None:
    """仓位 = 单笔风险预算 ÷ 止损距离（2% 风险 / 2% 距离 = 100%）。"""
    plan = size_position(
        risk_pct=0.02,
        entry=ENTRY,
        stop=STOP_2PCT,
        params=BTC_PARAMS,
        constraints=BTC_CONSTRAINTS,
    )

    assert plan.size_pct == pytest.approx(1.0)
    assert plan.risk_amount == pytest.approx(0.02)
    assert plan.reason is None


def test_risk_is_capped_by_params() -> None:
    """请求的风险超过品种上限时，按上限缩减。"""
    plan = size_position(
        risk_pct=0.10,
        entry=ENTRY,
        stop=STOP_2PCT,
        params=BTC_PARAMS,
        constraints=BTC_CONSTRAINTS,
    )

    assert plan.risk_amount == pytest.approx(BTC_PARAMS.max_risk_per_trade_pct)
    assert plan.size_pct == pytest.approx(1.0)


def test_leverage_takes_stricter_limit() -> None:
    """杠杆取 min(品种上限, 市场允许)，不得只认一边。"""
    constraints = replace(BTC_CONSTRAINTS, leverage_cap=2.0)

    plan = size_position(
        risk_pct=0.02,
        entry=ENTRY,
        stop=STOP_2PCT,
        params=BTC_PARAMS,
        constraints=constraints,
    )

    assert plan.leverage == pytest.approx(2.0)


def test_zero_stop_distance_is_rejected() -> None:
    """止损距离为 0 无法推导仓位，返回 0 并给出原因（禁止除零）。"""
    plan = size_position(
        risk_pct=0.02,
        entry=ENTRY,
        stop=ENTRY,
        params=BTC_PARAMS,
        constraints=BTC_CONSTRAINTS,
    )

    assert plan.size_pct == pytest.approx(0.0)
    assert plan.leverage == pytest.approx(0.0)
    assert plan.risk_amount == pytest.approx(0.0)
    assert plan.reason == "ZERO_STOP_DISTANCE"


@pytest.mark.parametrize("stop", [96.0, 99.0])
def test_distance_scales_size_inversely(stop: float) -> None:
    """同样的风险预算，止损越远仓位越小。"""
    plan = size_position(
        risk_pct=0.02,
        entry=ENTRY,
        stop=stop,
        params=BTC_PARAMS,
        constraints=BTC_CONSTRAINTS,
    )

    distance_pct = abs(ENTRY - stop) / ENTRY
    assert plan.size_pct == pytest.approx(0.02 / distance_pct)
