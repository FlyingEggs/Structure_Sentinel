"""CFTC 持仓报告客户端：只取数，不做判定。

口径：``data.net_long``（非商业净多头，手）、``data.net_long_change``（周变化，手）、
``data.open_interest``（总持仓，手）。缺失字段由适配器报错，这里只保证结构正确。
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.base import DataSourceBase
from structure_sentinel.services.sources.http import HttpTransport

DEFAULT_BASE_URL = "https://cftc.example.test"
POSITIONS_PATH = "/cftc/positions"
DEFAULT_ATTEMPTS = 3
DEFAULT_CACHE_TTL_S = 0.0
ACCEPT_JSON = {"accept": "application/json"}
WHERE = "cftc"


class CftcClient(DataSourceBase):
    """CFTC 持仓数据源（黄金等）。"""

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
        """取回某品种的持仓数据段（``data``）。"""
        payload = self.get_json(
            f"{self._base_url}{POSITIONS_PATH}",
            params={"symbol": symbol},
            headers=dict(ACCEPT_JSON),
        )
        return _data_of(payload, WHERE)


def _data_of(payload: Mapping[str, Any], section: str) -> Mapping[str, Any]:
    data = payload.get("data")
    if not isinstance(data, Mapping):
        raise DataSourceError(f"{section}.data 必须是 JSON 对象")
    return data
