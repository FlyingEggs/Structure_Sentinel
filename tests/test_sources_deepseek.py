"""卡 9-31：`services/sources/deepseek.py` —— POST 聊天补全客户端（离线替身 + httpx 假响应）。"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import httpx
import pytest

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources import deepseek as ds

API_KEY = "sk-unit-test"
TWO = 2
THREE = 3
CUSTOM_TEMPERATURE = 0.5
CUSTOM_MAX_TOKENS = 10
DEFAULT_ATTEMPTS = 2
DEFAULT_TIMEOUT_S = 60.0
DEFAULT_TEMPERATURE = 0.2
DEFAULT_MAX_TOKENS = 16384


class FakePost:
    """``JsonPostTransport`` 替身（按顺序吐结果 / 抛错；只剩一项时重复）。"""

    def __init__(self, outcomes: list[object]) -> None:
        self._outcomes = list(outcomes)
        self.calls: list[tuple[str, dict[str, Any], dict[str, str]]] = []

    def post_json(
        self, url: str, *, payload: Mapping[str, Any], headers: Mapping[str, str]
    ) -> Mapping[str, Any]:
        self.calls.append((url, dict(payload), dict(headers)))
        value = self._outcomes.pop(0) if len(self._outcomes) > 1 else self._outcomes[0]
        if isinstance(value, Exception):
            raise value
        if not isinstance(value, Mapping):
            raise DataSourceError("替身只回对象")
        return value


def _reply(content: str) -> dict[str, object]:
    return {"choices": [{"message": {"content": content}}]}


def _reply_with_evidence(
    content: str,
    *,
    annotations: object = None,
    tool_search: object = None,
) -> dict[str, object]:
    """带联网证据的补全响应（``annotations`` 引用 + ``usage.server_tool_use.tool_search``）。"""
    message: dict[str, object] = {"content": content}
    if annotations is not None:
        message["annotations"] = annotations
    payload: dict[str, object] = {"choices": [{"message": message}]}
    if tool_search is not None:
        payload["usage"] = {"server_tool_use": {"tool_search": tool_search}}
    return payload


def test_chat_posts_expected_url_payload_and_headers() -> None:
    port = FakePost([_reply('{"ok":true}')])
    client = ds.DeepseekClient(API_KEY, port)

    out = client.chat([{"role": "user", "content": "hi"}])

    assert out == '{"ok":true}'
    url, payload, headers = port.calls[0]
    assert url == "https://api.deepseek.com/chat/completions"
    assert payload == {
        "model": "deepseek-flash",
        "messages": [{"role": "user", "content": "hi"}],
        "max_tokens": 16384,
        "thinking": {"type": "enabled"},
        "tools": [{"type": ds.WEB_SEARCH_TOOL}],
    }
    assert headers == {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }


def test_chat_uses_custom_config() -> None:
    port = FakePost([_reply("ok")])
    config = ds.DeepseekConfig(
        base_url="https://api.example.test",
        model="m-custom",
        attempts=1,
        timeout_s=5.0,
        temperature=CUSTOM_TEMPERATURE,
        max_tokens=CUSTOM_MAX_TOKENS,
        web_search=False,
        thinking=False,
    )
    client = ds.DeepseekClient(API_KEY, port, config=config)

    client.chat([{"role": "user", "content": "x"}])

    url, payload, _headers = port.calls[0]
    assert url == "https://api.example.test/chat/completions"
    assert payload["model"] == "m-custom"
    assert payload["temperature"] == CUSTOM_TEMPERATURE
    assert payload["max_tokens"] == CUSTOM_MAX_TOKENS
    assert payload["thinking"] == {"type": "disabled"}
    assert "tools" not in payload


def test_default_config_values() -> None:
    config = ds.DeepseekConfig()

    assert config.base_url == "https://api.deepseek.com"
    assert config.model == "deepseek-flash"
    assert config.attempts == DEFAULT_ATTEMPTS
    assert config.timeout_s == DEFAULT_TIMEOUT_S
    assert config.temperature == DEFAULT_TEMPERATURE
    assert config.max_tokens == DEFAULT_MAX_TOKENS
    assert config.thinking is True
    assert config.web_search is True
    assert config.read_url is False


@pytest.mark.parametrize("key", ["", "   "])
def test_client_rejects_blank_key(key: str) -> None:
    with pytest.raises(DataSourceError, match="DEEPSEEK_API_KEY"):
        ds.DeepseekClient(key, FakePost([_reply("ok")]))


def test_chat_rejects_empty_messages() -> None:
    port = FakePost([_reply("ok")])

    with pytest.raises(SnapshotValidationError) as excinfo:
        ds.DeepseekClient(API_KEY, port).chat([])

    assert excinfo.value.field == "deepseek.messages"
    assert excinfo.value.detail == "messages 不能为空"
    assert port.calls == []


def test_chat_retries_transport_error_then_succeeds() -> None:
    port = FakePost([DataSourceError("boom"), _reply("ok")])
    client = ds.DeepseekClient(API_KEY, port)

    assert client.chat([{"role": "user", "content": "x"}]) == "ok"
    assert len(port.calls) == TWO


def test_chat_raises_last_transport_error_after_attempts() -> None:
    port = FakePost([DataSourceError("first"), DataSourceError("second")])

    with pytest.raises(DataSourceError, match="second"):
        ds.DeepseekClient(API_KEY, port).chat([{"role": "user", "content": "x"}])
    assert len(port.calls) == TWO


def test_chat_single_attempt_when_configured() -> None:
    port = FakePost([DataSourceError("only")])
    config = ds.DeepseekConfig(attempts=1)

    with pytest.raises(DataSourceError, match="only"):
        ds.DeepseekClient(API_KEY, port, config=config).chat(
            [{"role": "user", "content": "x"}]
        )
    assert len(port.calls) == 1


def test_chat_does_not_retry_bad_reply_content() -> None:
    port = FakePost([_reply(""), _reply("ok")])

    with pytest.raises(DataSourceError, match="content 必须是非空字符串"):
        ds.DeepseekClient(API_KEY, port).chat([{"role": "user", "content": "x"}])
    assert len(port.calls) == 1


@pytest.mark.parametrize(
    ("payload", "detail"),
    [
        ({}, "deepseek.choices 必须是非空数组"),
        ({"choices": []}, "deepseek.choices 必须是非空数组"),
        ({"choices": "x"}, "deepseek.choices 必须是非空数组"),
        ({"choices": [1]}, "deepseek.choices[0] 必须是对象"),
        ({"choices": [{}]}, "deepseek.choices[0].message 必须是对象"),
        (
            {"choices": [{"message": {"content": 5}}]},
            "deepseek.choices[0].message.content 必须是非空字符串",
        ),
    ],
)
def test_content_shape_errors(payload: dict[str, object], detail: str) -> None:
    with pytest.raises(DataSourceError) as excinfo:
        ds.DeepseekClient(API_KEY, FakePost([payload])).chat(
            [{"role": "user", "content": "x"}]
        )

    assert str(excinfo.value) == detail


def _mock_client(handler: Any) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


# ---------------------------------------------------- 卡 9-67：截断（finish_reason=length）


def test_truncated_reply_reports_finish_reason_length() -> None:
    """卡 9-67：`finish_reason=length`（content 非空但被截断）→ 明确报「截断」，不是「不是合法 JSON」。"""
    payload: dict[str, object] = {
        "choices": [
            {
                "finish_reason": "length",
                "message": {"content": '{"items":[{"symbol":"BTC'},
            }
        ]
    }

    with pytest.raises(DataSourceError) as excinfo:
        ds.DeepseekClient(API_KEY, FakePost([payload])).chat(
            [{"role": "user", "content": "x"}]
        )

    assert "finish_reason=length" in str(excinfo.value)
    assert "max_tokens 截断" in str(excinfo.value)


def test_stop_reply_is_not_treated_as_truncation() -> None:
    """`finish_reason=stop` / 缺字段 → 正常返回（不误报截断）。"""
    payload: dict[str, object] = {
        "choices": [{"finish_reason": "stop", "message": {"content": "ok"}}]
    }

    out = ds.DeepseekClient(API_KEY, FakePost([payload])).chat(
        [{"role": "user", "content": "x"}]
    )

    assert out == "ok"
    assert (
        ds.DeepseekClient(API_KEY, FakePost([_reply("bare")])).chat(
            [{"role": "user", "content": "x"}]
        )
        == "bare"
    )


# ---------------------------------------------------- 卡 9-59：web tools / citations


def test_web_search_payload_declares_tool_and_omits_temperature() -> None:
    port = FakePost([_reply("ok")])

    reply = ds.DeepseekClient(API_KEY, port).chat_with_evidence(
        [{"role": "user", "content": "x"}]
    )

    assert reply.content == "ok"
    _url, payload, _headers = port.calls[0]
    assert payload["model"] == "deepseek-flash"
    assert payload["tools"] == [{"type": ds.WEB_SEARCH_TOOL}]
    assert payload["thinking"] == {"type": "enabled"}
    assert "temperature" not in payload


def test_web_search_disabled_keeps_temperature_and_no_tools() -> None:
    port = FakePost([_reply("ok")])
    config = ds.DeepseekConfig(web_search=False)

    ds.DeepseekClient(API_KEY, port, config=config).chat(
        [{"role": "user", "content": "x"}]
    )

    _url, payload, _headers = port.calls[0]
    assert "tools" not in payload
    assert payload["temperature"] == ds.DEFAULT_TEMPERATURE


def test_read_url_tool_declared_when_enabled() -> None:
    port = FakePost([_reply("ok")])
    config = ds.DeepseekConfig(web_search=False, read_url=True)

    ds.DeepseekClient(API_KEY, port, config=config).chat(
        [{"role": "user", "content": "x"}]
    )

    _url, payload, _headers = port.calls[0]
    assert payload["tools"] == [{"type": ds.READ_URL_TOOL}]
    assert "temperature" not in payload


def test_thinking_flag_controls_payload() -> None:
    port = FakePost([_reply("ok")])
    config = ds.DeepseekConfig(thinking=False)

    ds.DeepseekClient(API_KEY, port, config=config).chat(
        [{"role": "user", "content": "x"}]
    )

    _url, payload, _headers = port.calls[0]
    assert payload["thinking"] == {"type": "disabled"}


def test_annotations_become_citations() -> None:
    port = FakePost(
        [
            _reply_with_evidence(
                "ok",
                annotations=[
                    {"url": " https://a.test/x ", "title": " A ", "cited_text": " q "},
                    {"url": "https://a.test/x", "title": "dup"},
                    {"title": "no-url"},
                    "bad",
                    {"url": "https://b.test/y", "title": 5, "cited_text": None},
                ],
                tool_search=3,
            )
        ]
    )

    reply = ds.DeepseekClient(API_KEY, port).chat_with_evidence(
        [{"role": "user", "content": "x"}]
    )

    assert reply.searches == THREE
    assert reply.citations == (
        ds.Citation(url="https://a.test/x", title="A", quoted="q"),
        ds.Citation(url="https://b.test/y", title="", quoted=""),
    )


def test_nested_url_citation_annotations_are_parsed() -> None:
    """官方 2026-12 实测形状：``{type: url_citation, url_citation: {url, title, …}}`` 也能解析。"""
    port = FakePost(
        [
            _reply_with_evidence(
                "ok",
                annotations=[
                    {
                        "type": "url_citation",
                        "url_citation": {
                            "url": "https://c.test/liq",
                            "title": "清算地图",
                            "start_index": 0,
                            "end_index": 10,
                        },
                    }
                ],
                tool_search=2,
            )
        ]
    )

    reply = ds.DeepseekClient(API_KEY, port).chat_with_evidence(
        [{"role": "user", "content": "x"}]
    )

    assert reply.citations == (
        ds.Citation(url="https://c.test/liq", title="清算地图", quoted=""),
    )
    assert reply.searches == TWO


def test_chat_returns_text() -> None:
    port = FakePost(
        [
            _reply_with_evidence(
                "正文",
                annotations=[{"url": "https://a.test"}],
                tool_search=1,
            )
        ]
    )

    assert (
        ds.DeepseekClient(API_KEY, port).chat([{"role": "user", "content": "x"}])
        == "正文"
    )


@pytest.mark.parametrize("annotations", ["x", {"url": "https://a.test"}, 5, None])
def test_missing_annotations_yields_no_citations(annotations: object) -> None:
    payload: dict[str, object] = {
        "choices": [{"message": {"content": "ok", "annotations": annotations}}]
    }
    reply = ds.DeepseekClient(API_KEY, FakePost([payload])).chat_with_evidence(
        [{"role": "user", "content": "x"}]
    )

    assert reply.citations == ()


@pytest.mark.parametrize(
    "usage",
    [
        None,
        "x",
        {},
        {"server_tool_use": []},
        {"server_tool_use": {"tool_search": True}},
        {"server_tool_use": {"tool_search": -1}},
        {"server_tool_use": {"tool_search": "3"}},
    ],
)
def test_missing_usage_yields_zero_searches(usage: object) -> None:
    payload = _reply("ok")
    if usage is not None:
        payload["usage"] = usage
    reply = ds.DeepseekClient(API_KEY, FakePost([payload])).chat_with_evidence(
        [{"role": "user", "content": "x"}]
    )

    assert reply.searches == 0


def test_httpx_transport_posts_json_and_returns_object() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"ok": 1})

    transport = ds.HttpxPostTransport(timeout_s=3.0, client=_mock_client(handler))

    value = transport.post_json(
        "https://api.deepseek.com/chat/completions",
        payload={"model": "m"},
        headers={"Authorization": "Bearer k"},
    )

    assert value == {"ok": 1}
    assert seen[0].method == "POST"
    assert str(seen[0].url) == "https://api.deepseek.com/chat/completions"
    assert seen[0].headers["authorization"] == "Bearer k"
    assert b'"model"' in seen[0].read()


def test_httpx_transport_non_200_is_error_with_truncated_body() -> None:
    long_body = "E" * 500

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text=long_body)

    transport = ds.HttpxPostTransport(client=_mock_client(handler))

    with pytest.raises(DataSourceError) as excinfo:
        transport.post_json("https://x/chat", payload={}, headers={})

    message = str(excinfo.value)
    assert message.startswith("deepseek.status 返回 500：")
    assert "E" * 120 in message
    assert "E" * 121 not in message


def test_httpx_transport_bad_json_and_non_object() -> None:
    def bad_json(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="not json")

    with pytest.raises(DataSourceError, match="不是合法 JSON") as excinfo:
        ds.HttpxPostTransport(client=_mock_client(bad_json)).post_json(
            "https://x/chat", payload={}, headers={}
        )
    assert str(excinfo.value) == "deepseek.json 响应不是合法 JSON：JSONDecodeError"

    def array_json(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"[1, 2]")

    with pytest.raises(DataSourceError, match="必须是 JSON 对象"):
        ds.HttpxPostTransport(client=_mock_client(array_json)).post_json(
            "https://x/chat", payload={}, headers={}
        )


def test_httpx_transport_network_error_is_data_source_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(
        DataSourceError, match=r"deepseek\.transport 失败：ConnectError"
    ):
        ds.HttpxPostTransport(client=_mock_client(handler)).post_json(
            "https://x/chat", payload={}, headers={}
        )


def test_httpx_transport_without_client_uses_module_post(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}

    class Resp:
        status_code = 200
        text = "{}"

        def json(self) -> object:
            return {"ok": True}

    def fake_post(url: str, **kwargs: Any) -> Resp:
        captured["url"] = url
        captured.update(kwargs)
        return Resp()

    monkeypatch.setattr(httpx, "post", fake_post)

    value = ds.HttpxPostTransport(timeout_s=4.0).post_json(
        "https://x/chat", payload={"a": 1}, headers={"H": "v"}
    )

    assert value == {"ok": True}
    assert captured == {
        "url": "https://x/chat",
        "json": {"a": 1},
        "headers": {"H": "v"},
        "timeout": 4.0,
    }
