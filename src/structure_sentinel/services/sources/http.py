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


class HttpValueTransport(Protocol):
    """允许返回**任意** JSON 值的端口（卡 8-5）。

    为什么单独开一个端口而不改 ``HttpTransport``：新浪美股日线端点的顶层是**数组**，
    而既有 ``get_json`` 只收对象；拆成两个 Protocol 可以不动存量 20+ 个测试替身。
    """

    def get_json_value(
        self,
        url: str,
        *,
        params: Mapping[str, str],
        headers: Mapping[str, str],
    ) -> Any:
        """GET 指定地址并返回解析后的 JSON 值（对象 / 数组 / 标量）。"""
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
        payload = self.get_json_value(url, params=params, headers=headers)
        if not isinstance(payload, Mapping):
            raise DataSourceError(f"响应不是 JSON 对象：{url}")
        return payload

    def get_json_value(
        self,
        url: str,
        *,
        params: Mapping[str, str],
        headers: Mapping[str, str],
    ) -> Any:
        """返回解析后的 JSON 值；传输层错误统一收敛成 ``DataSourceError``。"""
        try:
            response = self._active_client.get(
                url, params=dict(params), headers=dict(headers)
            )
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as exc:
            raise DataSourceError(
                f"HTTP {exc.response.status_code}：{exc.request.url}"
            ) from exc
        except httpx.HTTPError as exc:
            raise DataSourceError(f"网络请求失败：{exc}") from exc

    def close(self) -> None:
        """只有在自建客户端时才负责关闭，注入的客户端由调用方管理。"""
        if self._owns_client and self._client is not None:
            self._client.close()
            self._client = None

    @property
    def _active_client(self) -> httpx.Client:
        if self._client is None:
            # 卡 8-10：CBOE 的 CDN 会把 cdn.cboe.com 307 到 cdn-api.cboe.com；
            # httpx 默认不跟随重定向 ⇒ 必须显式开启，否则真源 live 恒报 HTTP 307
            self._client = httpx.Client(timeout=self._timeout_s, follow_redirects=True)
            self._owns_client = True
        return self._client
