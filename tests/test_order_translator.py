"""指令翻译：可执行性校验 + 委托给品种适配器。"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from structure_sentinel.execution.order_translator import to_instruction
from structure_sentinel.models.contracts import OrderInstruction
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.adapters import adapter_for


@pytest.fixture
def btc_adapter() -> Any:
    """真实的 BTC 适配器（数据源不会被触达，只用来翻译指令）。"""
    return adapter_for("btc", api_key="key")


def test_translates_plan_into_instruction(
    make_trade_plan: Any, btc_adapter: Any
) -> None:
    """指令必须带品种、方向、数量（资金比例）、价格与订单类型。"""
    plan = make_trade_plan(position_size_pct=0.04, entry_price=48_400.0, leverage=2.0)

    instruction = to_instruction(plan, btc_adapter)

    assert instruction.symbol == "BTCUSDT"
    assert instruction.side == "SHORT"
    assert instruction.quantity == pytest.approx(0.04)
    assert instruction.price == pytest.approx(48_400.0)
    assert instruction.order_type == "LIMIT"
    assert instruction.contract_month is None


@pytest.mark.parametrize(
    ("plan_overrides", "detail"),
    [
        ({"direction": "NONE"}, "计划没有方向，不能翻译成指令"),
        ({"entry_price": None}, "计划缺少入场价或仓位，不能翻译成指令"),
        ({"position_size_pct": None}, "计划缺少入场价或仓位，不能翻译成指令"),
    ],
)
def test_unusable_plan_is_rejected(
    make_trade_plan: Any,
    btc_adapter: Any,
    plan_overrides: dict[str, Any],
    detail: str,
) -> None:
    """没有方向/价格/仓位的计划不能翻译成指令，且诊断信息要精确。"""
    plan = replace(make_trade_plan(), **plan_overrides)

    with pytest.raises(SnapshotValidationError) as error:
        to_instruction(plan, btc_adapter)

    assert error.value.field == "trade_plan"
    assert error.value.detail == detail


def test_instruction_is_exact(make_trade_plan: Any, btc_adapter: Any) -> None:
    """指令字段必须与计划逐个对应（不允许任何字段被置空）。"""
    plan = make_trade_plan(
        direction="LONG",
        position_size_pct=0.04,
        entry_price=48_400.0,
        order_type="MARKET",
    )

    instruction = to_instruction(plan, btc_adapter)

    assert instruction == OrderInstruction(
        symbol="BTCUSDT",
        side="LONG",
        quantity=0.04,
        price=48_400.0,
        order_type="MARKET",
        contract_month=None,
    )


@pytest.mark.parametrize(
    "plan_overrides", [{"entry_price": None}, {"position_size_pct": None}]
)
def test_adapter_rejects_incomplete_plan(
    make_trade_plan: Any, btc_adapter: Any, plan_overrides: dict[str, Any]
) -> None:
    """适配器自己也要守住字段完整性（直接调用时不能被绕过）。"""
    plan = replace(make_trade_plan(), **plan_overrides)

    with pytest.raises(SnapshotValidationError) as error:
        btc_adapter.translate_order(plan)

    assert error.value.field == "trade_plan"
    assert error.value.detail == "适配器收到不完整计划：缺少入场价或仓位"
