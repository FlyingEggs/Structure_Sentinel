"""纸交易撮合：把指令变成虚拟成交，不触网、不下单。

卡 9-7：可选的 ``slippage_bps`` 按方向做**不利**偏移（正数=成本；买上浮、卖下浮），
默认 0.0 —— 此时 ``fill.price == instruction.price``（与卡 4-3 的行为逐字一致）。
同时把 ``expected_price``（委托价）与 ``slippage_bps`` 写进 ``Fill``，供 TCA 汇总（``execution/tca.py``）。
"""

from __future__ import annotations

from structure_sentinel.models.contracts import Fill, OrderInstruction

BPS = 10_000.0
BUY_SIDE = "LONG"


def execute(
    instruction: OrderInstruction, *, fee_rate: float = 0.0, slippage_bps: float = 0.0
) -> Fill:
    """按指令记录一笔虚拟成交；手续费 = 成交价 × 数量 × 费率（滑点按方向不利偏移）。"""
    if slippage_bps < 0.0:
        raise ValueError(f"slippage_bps 不能为负（正数=不利成本）：{slippage_bps}")
    price = _adverse_price(instruction.price, instruction.side, slippage_bps)
    return Fill(
        symbol=instruction.symbol,
        side=instruction.side,
        quantity=instruction.quantity,
        price=price,
        fee=price * instruction.quantity * fee_rate,
        expected_price=instruction.price,
        slippage_bps=slippage_bps,
    )


def _adverse_price(price: float, side: str, slippage_bps: float) -> float:
    """把委托价按方向偏成**不利**成交价：买价上浮、卖价下浮（0 滑点原样返回）。"""
    fraction = slippage_bps / BPS
    if side == BUY_SIDE:
        return price * (1.0 + fraction)
    return price * (1.0 - fraction)
