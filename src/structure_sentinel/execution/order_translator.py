"""指令翻译：把引擎的 ``TradePlan`` 交给品种适配器换成下单指令。

引擎与面板都不碰这一层；这里只做「可执行性校验 + 委托」，
真正的品种差异（手数、合约月份、券商字段）由适配器的 ``translate_order`` 负责。
"""

from __future__ import annotations

from structure_sentinel.models.contracts import OrderInstruction, TradePlan
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.adapters import InstrumentAdapter

WHERE = "trade_plan"


def to_instruction(plan: TradePlan, adapter: InstrumentAdapter) -> OrderInstruction:
    """校验计划可执行后，交给适配器翻译成品种指令。"""
    if plan.direction == "NONE":
        raise SnapshotValidationError(WHERE, "计划没有方向，不能翻译成指令")
    if plan.entry_price is None or plan.position_size_pct is None:
        raise SnapshotValidationError(WHERE, "计划缺少入场价或仓位，不能翻译成指令")
    return adapter.translate_order(plan)
