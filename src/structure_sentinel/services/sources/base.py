"""数据层基类：重试 + TTL 缓存（零依赖，时钟可注入）。

为什么自己写而不引第三方：本项目声明依赖只有 ``httpx``，
重试与缓存各 ~20 行即可满足；时钟可注入才能测"过期"与"命中"。
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from typing import Any

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.http import HttpTransport

DEFAULT_ATTEMPTS = 3


class DataSourceBase:
    """所有数据源客户端的基类：统一重试与 TTL 缓存。"""

    def __init__(
        self,
        transport: HttpTransport,
        *,
        attempts: int = DEFAULT_ATTEMPTS,
        cache_ttl_s: float = 0.0,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._transport = transport
        self._attempts = attempts
        self._cache_ttl_s = cache_ttl_s
        self._monotonic = monotonic
        self._cache: dict[str, tuple[float, Mapping[str, Any]]] = {}

    def get_json(
        self,
        url: str,
        *,
        params: Mapping[str, str],
        headers: Mapping[str, str],
    ) -> Mapping[str, Any]:
        """取 JSON；命中 TTL 缓存则不打网络。"""
        key = _cache_key(url, params)
        cached = self._cache.get(key)
        if cached is not None and self._monotonic() - cached[0] < self._cache_ttl_s:
            return cached[1]
        payload = self._fetch(url, params=params, headers=headers)
        if self._cache_ttl_s > 0.0:
            self._cache[key] = (self._monotonic(), payload)
        return payload

    def _fetch(
        self,
        url: str,
        *,
        params: Mapping[str, str],
        headers: Mapping[str, str],
    ) -> Mapping[str, Any]:
        last: DataSourceError | None = None
        for _ in range(self._attempts):
            try:
                return self._transport.get_json(url, params=params, headers=headers)
            except DataSourceError as exc:
                last = exc
        raise last if last is not None else DataSourceError(f"无法获取：{url}")


def _cache_key(url: str, params: Mapping[str, str]) -> str:
    parts = "&".join(f"{name}={value}" for name, value in sorted(params.items()))
    return f"{url}?{parts}"
