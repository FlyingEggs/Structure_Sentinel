"""适配层装配：把「默认传输 / 时钟 / 数据源工厂」的接线收敛到一处。

为什么要收敛：管线（pipeline）与各品种适配器都要装配同一个数据源，
分散写就会有两份接线逻辑，改一处漏一处（项目已有多起"双份真相"教训）。
"""

from __future__ import annotations

import math
from collections.abc import Callable
from datetime import datetime, timezone

from structure_sentinel.services.sources import MarketDataSource
from structure_sentinel.services.sources.coinglass import (
    CoinGlassConfig,
    CoinGlassSource,
    utc_now,
)
from structure_sentinel.services.sources.http import HttpTransport, HttpxTransport

SourceFactory = Callable[..., MarketDataSource]


def build_source(
    api_key: str | None,
    transport: HttpTransport | None,
    clock: Callable[[], datetime] | None,
    *,
    factory: SourceFactory = CoinGlassSource,
    config: CoinGlassConfig | None = None,
) -> MarketDataSource:
    """按「显式值优先、缺省用默认」装配数据源。"""
    if config is None:
        return factory(
            api_key or "", transport or HttpxTransport(), clock=clock or utc_now
        )
    return factory(
        api_key or "",
        transport or HttpxTransport(),
        clock=clock or utc_now,
        config=config,
    )


def compute_staleness(as_of: str, now: datetime) -> float:
    """快照时间与当前时刻的间隔（秒）。

    无法解析的时间戳视为"无法判定新鲜度"，返回 ``inf``（由质量闸门拒绝），
    绝不用 0 冒充"刚刚好"。
    """
    try:
        recorded = datetime.fromisoformat(as_of)
    except ValueError:
        return math.inf
    if recorded.tzinfo is None:
        recorded = recorded.replace(tzinfo=timezone.utc)
    return max((now - recorded).total_seconds(), 0.0)
