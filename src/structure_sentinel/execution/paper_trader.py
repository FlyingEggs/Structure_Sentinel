"""纸交易撮合：把指令变成虚拟成交，不触网、不下单。"""

from __future__ import annotations

from structure_sentinel.models.contracts import Fill, OrderInstruction


def execute(instruction: OrderInstruction, *, fee_rate: float = 0.0) -> Fill:
    """按指令记录一笔虚拟成交；手续费 = 价格 × 数量 × 费率。"""
    return Fill(
        symbol=instruction.symbol,
        side=instruction.side,
        quantity=instruction.quantity,
        price=instruction.price,
        fee=instruction.price * instruction.quantity * fee_rate,
    )
