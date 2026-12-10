"""快照采集编排：把“文件回放”与“实时拉取”统一成一份 ``MarketSnapshot``。

live 模式的口径：机器负责结构数据（价格/燃料/资金），人负责预期部分
（事件定价、情景概率），后者始终来自基准快照文件。
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from structure_sentinel.models.market import MarketSnapshot
from structure_sentinel.services.snapshot_io import load_snapshot
from structure_sentinel.services.sources import SourceMode, merge_live
from structure_sentinel.services.sources.coinglass import CoinGlassSource, utc_now
from structure_sentinel.services.sources.http import HttpTransport, HttpxTransport


def collect_snapshot(
    *,
    snapshot_path: Path,
    source: SourceMode = "file",
    api_key: str | None = None,
    transport: HttpTransport | None = None,
    clock: Callable[[], datetime] | None = None,
) -> MarketSnapshot:
    """按来源模式取回一份快照。"""
    base = load_snapshot(snapshot_path)
    if source == "file":
        return base
    return merge_live(base, _fetch_live(api_key, transport, clock))


def _fetch_live(
    api_key: str | None,
    transport: HttpTransport | None,
    clock: Callable[[], datetime] | None,
) -> MarketSnapshot:
    live = CoinGlassSource(
        api_key or "",
        transport or HttpxTransport(),
        clock=clock or utc_now,
    )
    return live.fetch()


__all__ = ["collect_snapshot"]
