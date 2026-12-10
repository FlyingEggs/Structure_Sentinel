"""HTTP 传输端口：默认用 httpx，测试可注入 ``httpx.MockTransport``。

把底层异常统一收敛成 ``DataSourceError``，避免 httpx 的异常类型泄漏到业务层。
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Protocol

import httpx

from structure_sentinel.services.sources import DataSourceError

DEFAULT_TIMEOUT_S = 10.0


class HttpTransport(Protocol):
    """最小 HTTP 端口：只需要 GET 一个 JSON 对象。"""

    def get_json(
        self,
        url: str,
        *,
        params: Mapping[str, str],
        headers: Mapping[str, str],
    ) -> Mapping[str, Any]:
        """GET 指定地址并返回 JSON 对象。"""
        ...


class HttpxTransport:
    """基于 httpx 的实现；客户端可注入，便于用 MockTransport 做离线测试。"""

    def __init__(
        self,
        *,
        timeout_s: float = DEFAULT_TIMEOUT_S,
        client: httpx.Client | None = None,
    ) -> None:
        self._timeout_s = timeout_s
        self._client = client
        self._owns_client = client is None

    def get_json(
        self,
        url: str,
        *,
        params: Mapping[str, str],
        headers: Mapping[str, str],
    ) -> Mapping[str, Any]:
        try:
            response = self._active_client.get(
                url, params=dict(params), headers=dict(headers)
            )
            response.raise_for_status()
            payload = response.json()
        except httpx.HTTPStatusError as exc:
            raise DataSourceError(
                f"HTTP {exc.response.status_code}：{exc.request.url}"
            ) from exc
        except httpx.HTTPError as exc:
            raise DataSourceError(f"网络请求失败：{exc}") from exc
        if not isinstance(payload, Mapping):
            raise DataSourceError(f"响应不是 JSON 对象：{url}")
        return payload

    def close(self) -> None:
        """只有在自建客户端时才负责关闭，注入的客户端由调用方管理。"""
        if self._owns_client and self._client is not None:
            self._client.close()
            self._client = None

    @property
    def _active_client(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(timeout=self._timeout_s)
            self._owns_client = True
        return self._client
