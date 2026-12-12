"""FRED 客户端：只负责取序列并把结构错误收敛成 ``DataSourceError``。

口径：
- 返回**按日期升序**的观测值元组（旧 → 新），调用方无需关心 FRED 的默认排序；
- 缺失观测（FRED 用 ``"."`` 表示）**抛错**，绝不填 0 冒充"利率为零"；
- 空序列同样抛错，避免下游把"没数据"当成"零变化"。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.base import DataSourceBase
from structure_sentinel.services.sources.http import HttpTransport

DEFAULT_BASE_URL = "https://api.stlouisfed.org"
OBSERVATIONS_PATH = "/fred/series/observations"
SORT_ORDER = "asc"
FILE_TYPE = "json"


class FredClient(DataSourceBase):
    """FRED 序列数据源（DXY / 10Y / 实际利率）。"""

    def __init__(
        self,
        transport: HttpTransport,
        *,
        api_key: str | None = None,
        base_url: str = DEFAULT_BASE_URL,
        attempts: int = 3,
        cache_ttl_s: float = 0.0,
    ) -> None:
        super().__init__(transport, attempts=attempts, cache_ttl_s=cache_ttl_s)
        self._api_key = api_key
        self._base_url = base_url

    def fetch_series(self, series_id: str) -> tuple[float, ...]:
        """取一条序列的全部观测值（升序）。"""
        params = {
            "series_id": series_id,
            "file_type": FILE_TYPE,
            "sort_order": SORT_ORDER,
        }
        if self._api_key:
            params["api_key"] = self._api_key
        payload = self.get_json(
            f"{self._base_url}{OBSERVATIONS_PATH}",
            params=params,
            headers={"accept": "application/json"},
        )
        return _values_of(payload, series_id)


def _values_of(payload: Mapping[str, Any], series_id: str) -> tuple[float, ...]:
    observations = payload.get("observations")
    if not isinstance(observations, Sequence) or isinstance(observations, str):
        raise DataSourceError(f"fred.{series_id}.observations 必须是数组")
    if not observations:
        raise DataSourceError(f"fred.{series_id}.observations 为空")
    return tuple(
        _to_float(item, f"fred.{series_id}.observations[{index}].value")
        for index, item in enumerate(observations)
    )


def _to_float(item: Any, where: str) -> float:
    if not isinstance(item, Mapping):
        raise DataSourceError(f"{where} 所在项必须是 JSON 对象")
    raw = item.get("value")
    if not isinstance(raw, (int, float, str)) or isinstance(raw, bool):
        raise DataSourceError(f"{where} 缺失或非数值：{raw!r}")
    try:
        return float(raw)
    except ValueError:
        raise DataSourceError(f"{where} 缺失或非数值：{raw!r}") from None
