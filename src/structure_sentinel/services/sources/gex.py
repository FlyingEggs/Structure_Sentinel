"""GEX 客户端：只负责取数并把结构错误收敛成 ``DataSourceError``。

字段口径（GEX 响应结构变化时只改本文件）：
``data.price`` / ``data.levels[]``（``kind``/``level``/``notional_usd``/``open_interest_share``）/
``data.gamma_flip`` / ``data.put_call_ratio`` / ``data.iv_percentile`` /
``data.net_buy_ratio`` / ``data.volume_change_pct``
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.base import DataSourceBase
from structure_sentinel.services.sources.http import HttpTransport

DEFAULT_BASE_URL = "https://gex.example.test"
GEX_PATH = "/gex/walls"


class GexClient(DataSourceBase):
    """GEX / 期权链数据源。"""

    def __init__(
        self,
        transport: HttpTransport,
        *,
        base_url: str = DEFAULT_BASE_URL,
        attempts: int = 3,
        cache_ttl_s: float = 0.0,
    ) -> None:
        super().__init__(transport, attempts=attempts, cache_ttl_s=cache_ttl_s)
        self._base_url = base_url

    def fetch(self, symbol: str) -> Mapping[str, Any]:
        """取回某标的的 GEX 数据段（``data``）。"""
        payload = self.get_json(
            f"{self._base_url}{GEX_PATH}",
            params={"symbol": symbol},
            headers={"accept": "application/json"},
        )
        return _data_of(payload, "gex")


def _data_of(payload: Mapping[str, Any], section: str) -> Mapping[str, Any]:
    return _as_mapping(payload.get("data"), f"{section}.data")


def _as_mapping(item: Any, where: str) -> Mapping[str, Any]:
    if not isinstance(item, Mapping):
        raise DataSourceError(f"{where} 必须是 JSON 对象")
    return item
