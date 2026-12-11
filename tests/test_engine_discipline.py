"""第 9 层：纪律强制——日内次数、冷却期、连亏降档。"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from structure_sentinel.engine.layers.discipline import (
    CONSECUTIVE_LOSSES,
    COOLDOWN_ACTIVE,
    TRADES_LIMIT,
    check_discipline,
)
from structure_sentinel.models.contracts import (
    DisciplineParams,
    InstrumentParams,
    TradeState,
)
from structure_sentinel.services.adapters.btc import BTC_PARAMS

NOW = datetime(2025, 12, 10, 20, 30, tzinfo=timezone.utc)
EMPTY = TradeState()


def _params(**overrides: int) -> InstrumentParams:
    """按需改纪律参数，其余沿用 BTC 默认。"""
    discipline = replace(DisciplineParams(), **overrides)
    return replace(BTC_PARAMS, discipline=discipline)


def test_empty_state_is_allowed() -> None:
    """新的一天、无冷却、无连亏时放行。"""
    result = check_discipline(EMPTY, BTC_PARAMS, now=NOW)

    assert result.allowed is True
    assert result.reason is None


def test_trades_limit_boundary_blocks() -> None:
    """当日次数达到上限即拦（>=）。"""
    state = replace(EMPTY, trades_today=3)

    result = check_discipline(state, BTC_PARAMS, now=NOW)

    assert result.allowed is False
    assert result.reason == TRADES_LIMIT


def test_below_limit_is_allowed() -> None:
    """未达上限放行。"""
    state = replace(EMPTY, trades_today=2)

    assert check_discipline(state, BTC_PARAMS, now=NOW).allowed is True


def test_cooldown_active_blocks() -> None:
    """冷却未结束不能开新仓。"""
    state = replace(EMPTY, cooldown_until=(NOW + timedelta(minutes=30)).isoformat())

    result = check_discipline(state, BTC_PARAMS, now=NOW)

    assert result.allowed is False
    assert result.reason == COOLDOWN_ACTIVE


def test_cooldown_boundary_is_released() -> None:
    """冷却截止时刻本身已解除（闭区间）。"""
    state = replace(EMPTY, cooldown_until=NOW.isoformat())

    assert check_discipline(state, BTC_PARAMS, now=NOW).allowed is True


def test_unparsable_cooldown_blocks_conservatively() -> None:
    """冷却时间无法解析时按「仍在冷却」处理，宁可少做一笔。"""
    state = replace(EMPTY, cooldown_until="not-a-timestamp")

    result = check_discipline(state, BTC_PARAMS, now=NOW)

    assert result.allowed is False
    assert result.reason == COOLDOWN_ACTIVE


def test_consecutive_losses_block() -> None:
    """连亏达到阈值降档停手。"""
    state = replace(EMPTY, consecutive_losses=3)

    result = check_discipline(state, BTC_PARAMS, now=NOW)

    assert result.allowed is False
    assert result.reason == CONSECUTIVE_LOSSES


def test_thresholds_come_from_instrument_params() -> None:
    """次数上限来自品种纪律参数，不是硬编码常量。"""
    params = _params(max_trades_per_day=1)
    state = replace(EMPTY, trades_today=1)

    result = check_discipline(state, params, now=NOW)

    assert result.reason == TRADES_LIMIT


@pytest.mark.parametrize(
    ("trades", "losses", "cooldown_minutes", "reason"),
    [
        (3, 3, 30, TRADES_LIMIT),
        (0, 3, 30, COOLDOWN_ACTIVE),
        (0, 3, None, CONSECUTIVE_LOSSES),
    ],
)
def test_check_order_is_stable(
    trades: int, losses: int, cooldown_minutes: int | None, reason: str
) -> None:
    """多个条件同时命中时按固定顺序报告（便于审计与测试）。"""
    cooldown = (
        None
        if cooldown_minutes is None
        else (NOW + timedelta(minutes=cooldown_minutes)).isoformat()
    )
    state = TradeState(
        trades_today=trades, consecutive_losses=losses, cooldown_until=cooldown
    )

    result = check_discipline(state, BTC_PARAMS, now=NOW)

    assert result.reason == reason
