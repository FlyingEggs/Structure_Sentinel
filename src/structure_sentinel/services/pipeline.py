"""快照采集编排：把“文件回放”与“实时拉取”统一成一份 ``MarketSnapshot``。

live 模式的口径：机器负责结构数据（价格/燃料/资金），人负责预期部分
（事件定价、情景概率），后者始终来自基准快照文件。
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from structure_sentinel.models.market import MarketSnapshot
from structure_sentinel.services.adapters import adapter_for
from structure_sentinel.services.adapters.wiring import SourceFactory, build_source
from structure_sentinel.services.snapshot_io import load_snapshot
from structure_sentinel.services.sources import SourceMode, merge_live
from structure_sentinel.services.sources.coinglass import CoinGlassSource
from structure_sentinel.services.sources.http import HttpTransport

# 与 ``services.decision.CRYPTO_ASSET_CLASS`` 同值：两模块不能互相 import（decision 依赖本模块），
# 故各自持有常量（卡 8-12 D4：两条 live 路径按同一 asset_class 口径分流）
CRYPTO_ASSET_CLASS = "CRYPTO"


def collect_snapshot(  # noqa: PLR0913  # reason: 公开入口，6 个关键字参数=路径/模式/3 个可注入依赖/品种
    *,
    snapshot_path: Path,
    source: SourceMode = "file",
    api_key: str | None = None,
    transport: HttpTransport | None = None,
    clock: Callable[[], datetime] | None = None,
    instrument: str = "btc",
) -> MarketSnapshot:
    """按来源模式取回一份快照；live 模式由品种适配器供数。

    品种校验发生在任何分支之前：未知品种必须显式报错，不允许静默回退到默认品种。
    """
    adapter = adapter_for(instrument, api_key=api_key, transport=transport, clock=clock)
    if source == "file":
        return load_snapshot(snapshot_path)
    live = adapter.fetch_engine_input().market
    if adapter.params.asset_class != CRYPTO_ASSET_CLASS:
        # 卡 8-12：非加密 live 不合并基准快照（默认基准快照属于加密品种，会串 event/scenarios）
        return live
    return merge_live(load_snapshot(snapshot_path), live)


def _fetch_live(
    api_key: str | None,
    transport: HttpTransport | None,
    clock: Callable[[], datetime] | None,
    *,
    factory: SourceFactory = CoinGlassSource,
) -> MarketSnapshot:
    """组装实时数据源并拉取；接线细节统一由 adapters.wiring 实现（factory 可注入）。"""
    return build_source(api_key, transport, clock, factory=factory).fetch()


__all__ = ["collect_snapshot"]
