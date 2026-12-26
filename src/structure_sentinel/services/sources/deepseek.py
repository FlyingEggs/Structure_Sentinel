"""DeepSeek（OpenAI 兼容）聊天补全客户端（卡 9-31）：只做「POST + 取回复文本 + 错误收敛」。

口径：

- ``POST {base_url}/chat/completions``，头 ``Authorization: Bearer <key>`` + ``Content-Type: application/json``；
- 只取 ``choices[0].message.content``（缺 / 非串 / 空串 → ``DataSourceError``）；
- 非 200 / 坏 JSON / 网络错误 → ``DataSourceError``（**消息截断 120 字符，绝不含请求头与 key**）；
- ``attempts`` 重试只对传输层 ``DataSourceError``；传输端口 ``JsonPostTransport`` 可注入（离线测试）。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.sources import DataSourceError

WHERE = "deepseek"
API_KEY_ENV = "DEEPSEEK_API_KEY"
DEFAULT_BASE_URL = "https://api.deepseek.com"
CHAT_PATH = "/chat/completions"
DEFAULT_MODEL = "deepseek-chat"
DEFAULT_ATTEMPTS = 2
TIMEOUT_S = 60.0
HTTP_OK = 200
ERROR_SNIPPET = 120
DEFAULT_TEMPERATURE = 0.2
DEFAULT_MAX_TOKENS = 2048
CONTENT_TYPE_JSON = "application/json"
BEARER_PREFIX = "Bearer "


class JsonPostTransport(Protocol):
    """最小 POST 端口：发 JSON body、返回解析后的 JSON 对象。"""

    def post_json(
        self,
        url: str,
        *,
        payload: Mapping[str, Any],
        headers: Mapping[str, str],
    ) -> Mapping[str, Any]:
        """POST ``payload`` 并返回 JSON 对象。"""
        ...


class HttpxPostTransport:
    """默认传输：``httpx.post``；非 200 / 坏 JSON / 网络错误 → ``DataSourceError``（截断消息）。"""

    def __init__(
        self, timeout_s: float = TIMEOUT_S, *, client: httpx.Client | None = None
    ) -> None:
        self._timeout_s = timeout_s
        self._client = client

    def post_json(
        self,
        url: str,
        *,
        payload: Mapping[str, Any],
        headers: Mapping[str, str],
    ) -> Mapping[str, Any]:
        try:
            response = self._request(url, payload=payload, headers=headers)
        except httpx.HTTPError as exc:
            raise DataSourceError(
                f"{WHERE}.transport 失败：{type(exc).__name__}"
            ) from exc
        if response.status_code != HTTP_OK:
            raise DataSourceError(
                f"{WHERE}.status 返回 {response.status_code}："
                f"{response.text[:ERROR_SNIPPET]}"
            )
        try:
            value: Any = response.json()
        except ValueError as exc:
            raise DataSourceError(
                f"{WHERE}.json 响应不是合法 JSON：{type(exc).__name__}"
            ) from exc
        if not isinstance(value, Mapping):
            raise DataSourceError(f"{WHERE}.json 响应必须是 JSON 对象")
        return value

    def _request(
        self,
        url: str,
        *,
        payload: Mapping[str, Any],
        headers: Mapping[str, str],
    ) -> httpx.Response:
        options: dict[str, Any] = {
            "json": dict(payload),
            "headers": dict(headers),
            "timeout": self._timeout_s,
        }
        if self._client is None:
            return httpx.post(url, **options)
        return self._client.post(url, **options)


@dataclass(frozen=True, slots=True)
class DeepseekConfig:
    """请求静态配置（端点 / 模型 / 重试 / 采样参数）。"""

    base_url: str = DEFAULT_BASE_URL
    model: str = DEFAULT_MODEL
    attempts: int = DEFAULT_ATTEMPTS
    timeout_s: float = TIMEOUT_S
    temperature: float = DEFAULT_TEMPERATURE
    max_tokens: int = DEFAULT_MAX_TOKENS


class DeepseekClient:
    """DeepSeek chat 客户端（只做取数，不做判定；key 只留在内存与请求头）。"""

    def __init__(
        self,
        api_key: str,
        transport: JsonPostTransport,
        *,
        config: DeepseekConfig = DeepseekConfig(),
    ) -> None:
        if not api_key.strip():
            raise DataSourceError(f"缺少 {API_KEY_ENV}，无法调用 DeepSeek")
        self._api_key = api_key
        self._transport = transport
        self._config = config

    def chat(self, messages: Sequence[Mapping[str, str]]) -> str:
        """一次 chat 补全 → 回复文本（传输层失败按 ``attempts`` 重试，最终抛 ``DataSourceError``）。"""
        if not messages:
            raise SnapshotValidationError(f"{WHERE}.messages", "messages 不能为空")
        payload = {
            "model": self._config.model,
            "messages": [dict(message) for message in messages],
            "temperature": self._config.temperature,
            "max_tokens": self._config.max_tokens,
        }
        headers = {
            "Authorization": f"{BEARER_PREFIX}{self._api_key}",
            "Content-Type": CONTENT_TYPE_JSON,
            "Accept": CONTENT_TYPE_JSON,
        }
        url = f"{self._config.base_url}{CHAT_PATH}"
        # 卡 9-31 §8.4：原实现用 `last` 记住上一次异常 + 末尾 `raise last if last is not None else …`，
        # 但那句 `else` 永远不可达（循环至少跑 1 次，未 return 必然由 except 赋值）⇒ 3 个等价变异体。
        # 改成「计数 + 原地 `raise`」：不引入不可达分支，重试语义（抛最后一次的异常）不变。
        remaining = max(1, self._config.attempts)
        while True:
            try:
                response = self._transport.post_json(
                    url, payload=payload, headers=headers
                )
            except DataSourceError:
                remaining -= 1
                if remaining <= 0:
                    raise
                continue
            return _content(response)


def _content(payload: Mapping[str, Any]) -> str:
    """取 ``choices[0].message.content``（结构不符 / 空串 → ``DataSourceError``）。"""
    choices = payload.get("choices")
    if (
        not isinstance(choices, Sequence)
        or isinstance(choices, (str, bytes))
        or not choices
    ):
        raise DataSourceError(f"{WHERE}.choices 必须是非空数组")
    first = choices[0]
    if not isinstance(first, Mapping):
        raise DataSourceError(f"{WHERE}.choices[0] 必须是对象")
    message = first.get("message")
    if not isinstance(message, Mapping):
        raise DataSourceError(f"{WHERE}.choices[0].message 必须是对象")
    content = message.get("content")
    if not isinstance(content, str) or not content.strip():
        raise DataSourceError(f"{WHERE}.choices[0].message.content 必须是非空字符串")
    return content


__all__ = [
    "API_KEY_ENV",
    "CHAT_PATH",
    "DEFAULT_ATTEMPTS",
    "DEFAULT_BASE_URL",
    "DEFAULT_MAX_TOKENS",
    "DEFAULT_MODEL",
    "DEFAULT_TEMPERATURE",
    "TIMEOUT_S",
    "DeepseekClient",
    "DeepseekConfig",
    "HttpxPostTransport",
    "JsonPostTransport",
]
