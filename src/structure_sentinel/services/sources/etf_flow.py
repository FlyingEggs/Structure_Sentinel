"""ETF 流向客户端：日频净流入 + 连续净流入天数。"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.base import DataSourceBase
from structure_sentinel.services.sources.http import HttpTransport

DEFAULT_BASE_URL = "https://etf.example.test"
ETF_PATH = "/etf/flows"


class EtfFlowClient(DataSourceBase):
    """ETF 流向数据源。"""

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
        """取回某标的的 ETF 流向数据段（``data``）。"""
        payload = self.get_json(
            f"{self._base_url}{ETF_PATH}",
            params={"symbol": symbol},
            headers={"accept": "application/json"},
        )
        return _as_mapping(payload.get("data"), "etf.data")


def _as_mapping(item: Any, where: str) -> Mapping[str, Any]:
    if not isinstance(item, Mapping):
        raise DataSourceError(f"{where} 必须是 JSON 对象")
    return item
