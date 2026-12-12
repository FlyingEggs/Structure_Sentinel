"""ETH 适配器：复用 ``CryptoAdapter`` 的供数路径，差异只在参数。

设计约束（卡 4-9）：
- 本文件不得出现任何判定逻辑，也不得出现 ``if instrument == ...``；
- ETH 与 BTC 共用同一 ``CoinGlassSource``、同一 ``HttpTransport`` 与同一约束；
- 与 BTC 的真实差异只有 ``symbol``（ETHUSDT）与 ``stop_distance_pct``（2.5%），
  二者都写在 ``ETH_PARAMS`` / ``data/instruments/eth.json`` 里，改参数不改代码。
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from structure_sentinel.models.contracts import InstrumentParams
from structure_sentinel.services.adapters.btc import CryptoAdapter
from structure_sentinel.services.adapters.wiring import SourceFactory
from structure_sentinel.services.sources.coinglass import CoinGlassSource
from structure_sentinel.services.sources.http import HttpTransport

ETH_PARAMS = InstrumentParams(
    instrument="eth",
    asset_class="CRYPTO",
    symbol="ETHUSDT",
    exchange="Binance",
    timeframe="SWING",
    max_leverage=3.0,
    max_risk_per_trade_pct=0.02,
    max_position_pct=0.10,
    stop_distance_pct=0.025,
    time_stop_days=5,
    anchor_symbols=("DXY", "NDX", "US10Y"),
    blackout_events=("FOMC", "CPI", "NFP"),
)


class EthAdapter(CryptoAdapter):
    """ETH 适配器（参数默认值即 ``ETH_PARAMS``，行为全部继承自 ``CryptoAdapter``）。"""

    def __init__(
        self,
        params: InstrumentParams = ETH_PARAMS,
        *,
        api_key: str | None = None,
        transport: HttpTransport | None = None,
        clock: Callable[[], datetime] | None = None,
        source_factory: SourceFactory = CoinGlassSource,
    ) -> None:
        super().__init__(
            params,
            api_key=api_key,
            transport=transport,
            clock=clock,
            source_factory=source_factory,
        )
