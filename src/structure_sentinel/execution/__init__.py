"""执行层：唯一允许把 ``TradePlan`` 翻译成下单指令的地方。

本层边界（违反即越权）：
- 只做「校验 / 翻译 / 纸面成交 / 记账」，不做行情判断；
- 只允许**缩减**仓位，永不放大；
- 本版不实现 ``LiveTrader``（实盘单独立卡 4-10，需二次批准）。
"""

from __future__ import annotations

__all__: list[str] = []
