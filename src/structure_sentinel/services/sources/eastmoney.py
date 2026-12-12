"""东方财富龙虎榜（席位）客户端：只取数，不做判定。

口径：``data.symbol``、``data.trade_date``、``data.seats[]``
（``name``/``net_long_change``（手）/``net_short_change``（手）/``top_share``（0-1，可选））。
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.base import DataSourceBase
from structure_sentinel.services.sources.http import HttpTransport

DEFAULT_BASE_URL = "https://eastmoney.example.test"
SEATS_PATH = "/futures/seats"
DEFAULT_ATTEMPTS = 3
DEFAULT_CACHE_TTL_S = 0.0
ACCEPT_JSON = {"accept": "application/json"}
WHERE = "eastmoney"


class EastmoneyClient(DataSourceBase):
    """商品期货席位（龙虎榜）数据源。"""

    def __init__(
        self,
        transport: HttpTransport,
        *,
        base_url: str = DEFAULT_BASE_URL,
        attempts: int = DEFAULT_ATTEMPTS,
        cache_ttl_s: float = DEFAULT_CACHE_TTL_S,
    ) -> None:
        super().__init__(transport, attempts=attempts, cache_ttl_s=cache_ttl_s)
        self._base_url = base_url

    def fetch(self, symbol: str) -> Mapping[str, Any]:
        """取回某品种的席位数据段（``data``）。"""
        payload = self.get_json(
            f"{self._base_url}{SEATS_PATH}",
            params={"symbol": symbol},
            headers=dict(ACCEPT_JSON),
        )
        return _data_of(payload, WHERE)


def _data_of(payload: Mapping[str, Any], section: str) -> Mapping[str, Any]:
    data = payload.get("data")
    if not isinstance(data, Mapping):
        raise DataSourceError(f"{section}.data 必须是 JSON 对象")
    return data
