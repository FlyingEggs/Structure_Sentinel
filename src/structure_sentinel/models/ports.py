"""跨层端口（Protocol）：只声明能力，不含实现。

为什么放 ``models`` 而不是 ``services.adapters``：**端口属于领域，不属于某个实现包**。
位移前 ``execution.order_translator`` 为了一个类型注解不得不 import 适配层，
导致「执行层不依赖适配层」这条架构契约无法成立（卡 6a）。

位移后分工清晰：

- ``models.ports.InstrumentAdapter`` —— 端口（本文件，任何层都可依赖）；
- ``services.adapters`` —— 实现它，并 re-export 保持既有 import 兼容；
- ``execution`` —— 只依赖 ``models.ports``，不再碰适配层。
"""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from structure_sentinel.models.contracts import (
    EngineInput,
    EventWindow,
    InstrumentParams,
    OrderInstruction,
    SessionState,
    TradePlan,
)


class InstrumentAdapter(Protocol):
    """品种适配器端口：引擎与执行层只依赖这六个能力。"""

    @property
    def params(self) -> InstrumentParams:
        """本适配器负责的品种参数。"""
        ...

    def fetch_engine_input(self) -> EngineInput:
        """拉取一次数据并翻译成引擎输入。"""
        ...

    def session_state(self, now: datetime) -> SessionState:
        """判断给定时刻是否可交易。"""
        ...

    def event_windows(self) -> tuple[EventWindow, ...]:
        """事件黑名单窗口。"""
        ...

    def anchor_symbols(self) -> tuple[str, ...]:
        """相关性锚定资产。"""
        ...

    def translate_order(self, plan: TradePlan) -> OrderInstruction:
        """把计划翻译成品种特有的下单指令（只有执行层会调用）。"""
        ...
