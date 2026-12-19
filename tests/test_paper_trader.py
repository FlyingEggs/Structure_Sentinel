"""纸交易撮合：虚拟成交记录、手续费可配。"""

from __future__ import annotations

from dataclasses import replace

import pytest

from structure_sentinel.execution.paper_trader import execute
from structure_sentinel.models.contracts import OrderInstruction

INSTRUCTION = OrderInstruction(
    symbol="BTCUSDT",
    side="SHORT",
    quantity=0.5,
    price=100.0,
    order_type="LIMIT",
    contract_month=None,
)


def test_fill_copies_instruction_fields() -> None:
    """成交记录必须沿用指令的品种/方向/数量/价格。"""
    fill = execute(INSTRUCTION)

    assert fill.symbol == INSTRUCTION.symbol
    assert fill.side == "SHORT"
    assert fill.quantity == pytest.approx(0.5)
    assert fill.price == pytest.approx(100.0)


def test_fee_defaults_to_zero() -> None:
    """默认不模拟手续费。"""
    assert execute(INSTRUCTION).fee == pytest.approx(0.0)


def test_fee_scales_with_rate() -> None:
    """手续费 = 价格 × 数量 × 费率。"""
    fill = execute(replace(INSTRUCTION), fee_rate=0.001)

    assert fill.fee == pytest.approx(0.05)


def test_zero_quantity_fill_is_zero_fee() -> None:
    """数量为 0（例如被缩减到 0 的计划）不产生费用。"""
    fill = execute(replace(INSTRUCTION, quantity=0.0), fee_rate=0.001)

    assert fill.fee == pytest.approx(0.0)


def test_fill_is_immutable() -> None:
    """成交记录不可被下游改写（冻结 dataclass）。"""
    fill = execute(INSTRUCTION)

    with pytest.raises(AttributeError):
        fill.price = 1.0  # type: ignore[misc]  # reason: 故意写入以验证冻结语义


# —— 卡 9-7：滑点（正数=不利成本；默认 0 与改动前逐字一致） ——


def test_default_slippage_is_zero_and_keeps_price() -> None:
    """默认 slippage_bps=0 → 成交价 == 委托价，并记下 expected_price / slippage_bps。"""
    fill = execute(INSTRUCTION)

    assert fill.price == pytest.approx(INSTRUCTION.price)
    assert fill.expected_price == pytest.approx(INSTRUCTION.price)
    assert fill.slippage_bps == pytest.approx(0.0)


def test_buy_slippage_raises_the_price() -> None:
    """做多（买）：不利滑点让成交价**上浮**。"""
    fill = execute(replace(INSTRUCTION, side="LONG"), slippage_bps=10.0)

    assert fill.price == pytest.approx(100.0 * (1.0 + 10.0 / 10_000.0))


def test_sell_slippage_lowers_the_price() -> None:
    """做空（卖）：不利滑点让成交价**下浮**。"""
    fill = execute(INSTRUCTION, slippage_bps=10.0)

    assert fill.price == pytest.approx(100.0 * (1.0 - 10.0 / 10_000.0))


def test_fee_uses_the_slipped_price() -> None:
    """手续费按**成交价**（含滑点）计，不是按委托价。"""
    fill = execute(
        replace(INSTRUCTION, side="LONG"), fee_rate=0.001, slippage_bps=100.0
    )

    assert fill.price == pytest.approx(101.0)
    assert fill.fee == pytest.approx(101.0 * 0.5 * 0.001)


def test_negative_slippage_is_rejected() -> None:
    """负滑点 = 有利成交，不允许（不静默取绝对值）。"""
    with pytest.raises(ValueError) as error:
        execute(INSTRUCTION, slippage_bps=-1.0)

    assert "slippage_bps" in str(error.value)
