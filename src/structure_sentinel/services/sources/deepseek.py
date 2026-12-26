"""DeepSeek（OpenAI 兼容）聊天补全客户端（卡 9-31；卡 9-59 加联网工具）。

口径：

- ``POST {base_url}/chat/completions``，头 ``Authorization: Bearer <key>`` + ``Content-Type: application/json``；
- 卡 9-59：模型默认 ``deepseek-flash``（web tools 只支持它）；可声明服务端工具
  ``deepseek_web_search``（联网搜索，``thinking`` 开 = 深度搜索 / 关 = 普通搜索带引用）与 ``deepseek_read_url``；
- **声明 web tools 时服务端会忽略 ``temperature``**（官方文档）⇒ 只有不开 web tools 才传 ``temperature``；
- 只取 ``choices[0].message.content``（缺 / 非串 / 空串 → ``DataSourceError``）；
  另解析 ``message.annotations`` → ``citations``（url/title/cited_text）与 ``usage.server_tool_use.tool_search`` → ``searches``
  （缺 / 坏 → 空 / 0，不崩）；
- 非 200 / 坏 JSON / 网络错误 → ``DataSourceError``（**消息截断 120 字符，绝不含请求头与 key**）；
- ``attempts`` 重试只对传输层 ``DataSourceError``；传输端口 ``JsonPostTransport`` 可注入（离线测试）；
- ``chat() -> str`` 是 9-31 的旧契约（现委托 ``chat_with_evidence()``），旧调用方与旧测试零改动。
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
DEFAULT_MODEL = "deepseek-flash"
DEFAULT_ATTEMPTS = 2
TIMEOUT_S = 60.0
HTTP_OK = 200
ERROR_SNIPPET = 120
DEFAULT_TEMPERATURE = 0.2
# 卡 9-59：thinking 的推理 token 也算 max_tokens（实测 2048 → finish_reason=length 且 content 为空）⇒ 默认放大
# 卡 9-67：真跑 11 条 focus（联网搜索）把 8192 顶到上限（content 半截 JSON）⇒ 再放大到 16384
DEFAULT_MAX_TOKENS = 16384
CONTENT_TYPE_JSON = "application/json"
BEARER_PREFIX = "Bearer "
# 卡 9-59：服务端工具（官方文档；web tools 只支持 deepseek-flash）
WEB_SEARCH_TOOL = "deepseek_web_search"
READ_URL_TOOL = "deepseek_read_url"
THINKING_ENABLED = "enabled"
THINKING_DISABLED = "disabled"
CITATIONS_KEY = "annotations"
SERVER_TOOL_USE_KEY = "server_tool_use"
TOOL_SEARCH_KEY = "tool_search"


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
    """请求静态配置（端点 / 模型 / 重试 / 采样参数 / web tools 开关）。"""

    base_url: str = DEFAULT_BASE_URL
    model: str = DEFAULT_MODEL
    attempts: int = DEFAULT_ATTEMPTS
    timeout_s: float = TIMEOUT_S
    temperature: float = DEFAULT_TEMPERATURE
    max_tokens: int = DEFAULT_MAX_TOKENS
    # 卡 9-59：thinking 开 = 深度搜索（多步搜+读链接）/ 关 = 普通搜索带引用；read_url 默认关
    thinking: bool = True
    web_search: bool = True
    read_url: bool = False


@dataclass(frozen=True, slots=True)
class Citation:
    """卡 9-59：联网引用（``message.annotations`` 的一项；缺省字段给空串）。"""

    url: str
    title: str = ""
    quoted: str = ""


@dataclass(frozen=True, slots=True)
class ChatReply:
    """卡 9-59：一次补全的完整结果（正文 + 引用 + 搜索次数）。"""

    content: str
    citations: tuple[Citation, ...] = ()
    searches: int = 0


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
        """一次 chat 补全 → 回复文本（9-31 旧契约；现委托 ``chat_with_evidence``）。"""
        return self.chat_with_evidence(messages).content

    def chat_with_evidence(self, messages: Sequence[Mapping[str, str]]) -> ChatReply:
        """一次 chat 补全 → ``ChatReply``（正文 + 联网引用 + 搜索次数；传输失败按 ``attempts`` 重试）。"""
        if not messages:
            raise SnapshotValidationError(f"{WHERE}.messages", "messages 不能为空")
        payload = self._payload(messages)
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
            return _reply(response)

    def _payload(self, messages: Sequence[Mapping[str, str]]) -> dict[str, object]:
        payload: dict[str, object] = {
            "model": self._config.model,
            "messages": [dict(message) for message in messages],
            "max_tokens": self._config.max_tokens,
            "thinking": {
                "type": (
                    THINKING_ENABLED if self._config.thinking else THINKING_DISABLED
                )
            },
        }
        tools = _tools(self._config)
        if tools:
            payload["tools"] = tools
        else:
            # 官方文档：声明 web tools 时服务端接管采样参数（temperature 被忽略）⇒ 只在无 web tools 时传
            payload["temperature"] = self._config.temperature
        return payload


def _tools(config: DeepseekConfig) -> list[dict[str, str]]:
    """声明要用的服务端工具（web 搜索 / 读链接）；都不开 → 空（回到 9-31 口径）。"""
    tools: list[dict[str, str]] = []
    if config.web_search:
        tools.append({"type": WEB_SEARCH_TOOL})
    if config.read_url:
        tools.append({"type": READ_URL_TOOL})
    return tools


def _reply(payload: Mapping[str, Any]) -> ChatReply:
    """解析一次补全：正文 + 引用 + 搜索次数（引用 / 计数缺或坏 → 空 / 0，不崩）。"""
    _reject_truncated(payload)
    message = _message(payload)
    return ChatReply(
        content=_content_of(message),
        citations=_citations(message),
        searches=_searches(payload),
    )


def _reject_truncated(payload: Mapping[str, Any]) -> None:
    """卡 9-67：``finish_reason == "length"`` = 输出被 ``max_tokens`` 截断（content 可能是半截 JSON）。

    单独报错，避免下游把它误报成「回复不是合法 JSON」（真跑：focus 11 条时踩到）。
    """
    reason = _choice(payload).get("finish_reason")
    if reason == "length":
        raise DataSourceError(
            f"{WHERE}.choices[0].finish_reason=length"
            "（输出被 max_tokens 截断：提高 max_tokens 或减少单次条数）"
        )


def _choice(payload: Mapping[str, Any]) -> Mapping[str, Any]:
    """``choices[0]`` 对象（缺 / 非数组 / 非对象 → ``DataSourceError``）。"""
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
    return first


def _message(payload: Mapping[str, Any]) -> Mapping[str, Any]:
    first = _choice(payload)
    message = first.get("message")
    if not isinstance(message, Mapping):
        raise DataSourceError(f"{WHERE}.choices[0].message 必须是对象")
    return message


def _content_of(message: Mapping[str, Any]) -> str:
    content = message.get("content")
    if not isinstance(content, str) or not content.strip():
        raise DataSourceError(f"{WHERE}.choices[0].message.content 必须是非空字符串")
    return content


def _citation_source(item: Mapping[str, Any]) -> Mapping[str, Any]:
    """引用项两种形状：官方 ``{type, url_citation: {url,title,…}}``（2026-12 实测）或扁平 ``{url,title,…}``。"""
    nested = item.get("url_citation")
    return nested if isinstance(nested, Mapping) else item


def _citations(message: Mapping[str, Any]) -> tuple[Citation, ...]:
    """``message.annotations`` → 引用（缺 / 非数组 / 项无 url → 跳过；按出现顺序、同 url 只留一条）。"""
    raw = message.get(CITATIONS_KEY)
    if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)):
        return ()
    out: list[Citation] = []
    seen: set[str] = set()
    for item in raw:
        if not isinstance(item, Mapping):
            continue
        source = _citation_source(item)
        url = source.get("url")
        if not isinstance(url, str) or not url.strip():
            continue
        text = url.strip()
        if text in seen:
            continue
        seen.add(text)
        title = source.get("title")
        quoted = source.get("cited_text")
        out.append(
            Citation(
                url=text,
                title=title.strip() if isinstance(title, str) else "",
                quoted=quoted.strip() if isinstance(quoted, str) else "",
            )
        )
    return tuple(out)


def _searches(payload: Mapping[str, Any]) -> int:
    """``usage.server_tool_use.tool_search`` → 搜索次数（缺 / 非整数 / 负 → 0）。"""
    usage = payload.get("usage")
    if not isinstance(usage, Mapping):
        return 0
    tool_use = usage.get(SERVER_TOOL_USE_KEY)
    if not isinstance(tool_use, Mapping):
        return 0
    count = tool_use.get(TOOL_SEARCH_KEY)
    if isinstance(count, bool) or not isinstance(count, int) or count < 0:
        return 0
    return count


__all__ = [
    "API_KEY_ENV",
    "CHAT_PATH",
    "CITATIONS_KEY",
    "DEFAULT_ATTEMPTS",
    "DEFAULT_BASE_URL",
    "DEFAULT_MAX_TOKENS",
    "DEFAULT_MODEL",
    "DEFAULT_TEMPERATURE",
    "READ_URL_TOOL",
    "TIMEOUT_S",
    "WEB_SEARCH_TOOL",
    "ChatReply",
    "Citation",
    "DeepseekClient",
    "DeepseekConfig",
    "HttpxPostTransport",
    "JsonPostTransport",
]
