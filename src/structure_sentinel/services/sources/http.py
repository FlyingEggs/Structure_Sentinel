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


class HttpTextTransport(Protocol):
    """允许返回**纯文本**的端口（卡 8-16）。

    为什么再开一个端口：FINRA 每日卖空量是竖线分隔的 ``.txt``、stockanalysis 是 HTML——
    都不是 JSON；照 ``HttpValueTransport`` 的先例拆独立 Protocol，不动 ``HttpTransport`` 的存量替身。
    """

    def get_text(
        self,
        url: str,
        *,
        params: Mapping[str, str],
        headers: Mapping[str, str],
    ) -> str:
        """GET 指定地址并返回响应文本。"""
        ...


class HttpBytesTransport(Protocol):
    """允许返回**二进制**的端口（卡 9-9）。

    为什么再开一个端口：``data.binance.vision`` 的 futures metrics 归档是 ``.zip``（含 CSV），
    既不是 JSON 也不是文本；同样按先例拆独立 Protocol，不动存量替身。
    """

    def get_bytes(
        self,
        url: str,
        *,
        params: Mapping[str, str],
        headers: Mapping[str, str],
    ) -> bytes:
        """GET 指定地址并返回响应体字节。"""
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
        """返回解析后的 JSON 值；传输层错误 / 坏 JSON 统一收敛成 ``DataSourceError``。

        卡 9-49：200 + 非 JSON 响应（HTML/限流页）也要收敛 —— 否则 ``response.json()`` 抛出的
        ``JSONDecodeError``（``ValueError``）会穿透调用方的 ``except DataSourceError`` 兜底，
        把「降级」变成「整行 ERROR」（实测：东财席位页让商品每轮随机挂一只）。
        """
        response = self._get_response(url, params=params, headers=headers)
        try:
            return response.json()
        except ValueError as exc:
            raise DataSourceError(f"响应不是合法 JSON：{url}（{exc}）") from exc

    def get_text(
        self,
        url: str,
        *,
        params: Mapping[str, str],
        headers: Mapping[str, str],
    ) -> str:
        """返回响应文本（卡 8-16）；传输层错误同样收敛成 ``DataSourceError``。"""
        return self._get_response(url, params=params, headers=headers).text

    def get_bytes(
        self,
        url: str,
        *,
        params: Mapping[str, str],
        headers: Mapping[str, str],
    ) -> bytes:
        """返回响应体字节（卡 9-9，zip 等二进制）；错误同样收敛成 ``DataSourceError``。"""
        return self._get_response(url, params=params, headers=headers).content

    def _get_response(
        self,
        url: str,
        *,
        params: Mapping[str, str],
        headers: Mapping[str, str],
    ) -> httpx.Response:
        """发 GET 并做状态码检查（错误统一收敛成 ``DataSourceError``）。"""
        try:
            response = self._active_client.get(
                url, params=dict(params), headers=dict(headers)
            )
            response.raise_for_status()
            return response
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
