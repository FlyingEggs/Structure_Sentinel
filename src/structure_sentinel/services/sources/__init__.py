"""数据源端口层：把外部行情翻译成 ``MarketSnapshot`` 的唯一入口。

约定：
- 这里只做 I/O 与字段映射，**不做任何业务判断**（五步算法永远待在 services 里）；
- 端口用 ``Protocol`` 定义，测试注入假传输即可，不需要打真实 API；
- ``merge_live`` 负责“机器填结构、人来填预期”：实时行情覆盖价格/燃料/资金，
  事件定价与情景概率仍沿用人工维护的基准快照。
"""

from __future__ import annotations

from dataclasses import replace
from typing import Literal, Protocol

from structure_sentinel.models.market import MarketSnapshot

SourceMode = Literal["file", "live"]


class DataSourceError(RuntimeError):
    """外部数据源不可用：网络、鉴权、限频或响应结构不符。"""


class MarketDataSource(Protocol):
    """实时数据源端口。"""

    def fetch(self) -> MarketSnapshot:
        """拉取一次行情并映射成快照。"""
        ...


def merge_live(base: MarketSnapshot, live: MarketSnapshot) -> MarketSnapshot:
    """用实时行情覆盖结构数据，人为输入（事件、情景、阈值）沿用基准快照。"""
    return replace(
        base,
        as_of=live.as_of,
        price=live.price,
        change_24h_pct=live.change_24h_pct,
        zones=live.zones,
        funding=live.funding,
    )


__all__ = [
    "DataSourceError",
    "MarketDataSource",
    "SourceMode",
    "merge_live",
]
