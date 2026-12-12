"""交易所行情客户端：报价 + 期限结构 + 合约规则（涨跌停/保证金/换月/时段）。

口径（``data`` 段）：
- ``last``/``high``/``low``：最新价与当日高低；
- ``term_structure``：``annualized_roll_yield``（小数，正=BACK）、``type``；
- ``rules``：``price_limit_pct``、``margin_ratio``、``min_order_size``、``tick_size``、
  ``next_rollover_date``、``main_contract``、``is_holiday_eve``。
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.base import DataSourceBase
from structure_sentinel.services.sources.http import HttpTransport

DEFAULT_BASE_URL = "https://exchange.example.test"
QUOTE_PATH = "/futures/quote"
DEFAULT_ATTEMPTS = 3
DEFAULT_CACHE_TTL_S = 0.0
ACCEPT_JSON = {"accept": "application/json"}
WHERE = "exchange"


class ExchangeClient(DataSourceBase):
    """商品期货交易所行情与合约规则数据源。"""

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
        """取回某合约的行情与规则数据段（``data``）。"""
        payload = self.get_json(
            f"{self._base_url}{QUOTE_PATH}",
            params={"symbol": symbol},
            headers=dict(ACCEPT_JSON),
        )
        return _data_of(payload, WHERE)


def _data_of(payload: Mapping[str, Any], section: str) -> Mapping[str, Any]:
    data = payload.get("data")
    if not isinstance(data, Mapping):
        raise DataSourceError(f"{section}.data 必须是 JSON 对象")
    return data
