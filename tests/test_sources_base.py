"""数据层基类：重试 + TTL 缓存（零依赖，时钟可注入）。"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import pytest

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.base import DataSourceBase

RETRY_BUDGET = 3
SINGLE_CALL = 1
DOUBLE_CALL = 2
CACHE_TTL_S = 30.0
CACHE_AFTER_EXPIRY = 31.0


class _FlakyTransport:
    """前 N 次抛错的传输，用来验证重试。"""

    def __init__(self, failures: int) -> None:
        self.failures = failures
        self.calls = 0

    def get_json(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Mapping[str, Any]:
        self.calls += 1
        if self.calls <= self.failures:
            raise DataSourceError("boom")
        return {"ok": True}


def _base(transport: object, **kwargs: Any) -> DataSourceBase:
    return DataSourceBase(transport, **kwargs)  # type: ignore[arg-type]  # reason: 结构替身


def test_retries_then_succeeds() -> None:
    """前两次失败、第三次成功时，最终要返回结果。"""
    transport = _FlakyTransport(failures=2)

    payload = _base(transport, attempts=RETRY_BUDGET).get_json(
        "https://x.test/a", params={}, headers={}
    )

    assert payload == {"ok": True}
    assert transport.calls == RETRY_BUDGET


def test_gives_up_after_attempts() -> None:
    """重试用尽后抛出 DataSourceError（不能无限重试）。"""
    transport = _FlakyTransport(failures=99)

    with pytest.raises(DataSourceError):
        _base(transport, attempts=DOUBLE_CALL).get_json(
            "https://x.test/a", params={}, headers={}
        )

    assert transport.calls == DOUBLE_CALL


def test_cache_hit_avoids_second_call() -> None:
    """TTL 内重复请求走缓存，不再打网络。"""
    transport = _FlakyTransport(failures=0)
    base = _base(transport, cache_ttl_s=CACHE_TTL_S, monotonic=lambda: 100.0)

    base.get_json("https://x.test/a", params={"s": "NVDA"}, headers={})
    base.get_json("https://x.test/a", params={"s": "NVDA"}, headers={})

    assert transport.calls == SINGLE_CALL


def test_cache_expires_after_ttl() -> None:
    """TTL 过期后必须重新请求。"""
    transport = _FlakyTransport(failures=0)
    clock = {"now": 0.0}
    base = _base(transport, cache_ttl_s=CACHE_TTL_S, monotonic=lambda: clock["now"])

    base.get_json("https://x.test/a", params={}, headers={})
    clock["now"] = CACHE_AFTER_EXPIRY
    base.get_json("https://x.test/a", params={}, headers={})

    assert transport.calls == DOUBLE_CALL


def test_zero_ttl_disables_cache() -> None:
    """TTL 为 0 表示不缓存（默认行为）。"""
    transport = _FlakyTransport(failures=0)
    base = _base(transport)

    base.get_json("https://x.test/a", params={}, headers={})
    base.get_json("https://x.test/a", params={}, headers={})

    assert transport.calls == DOUBLE_CALL
