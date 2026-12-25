"""FRED 客户端：请求接线、升序解析、缺失值必须报错（绝不填 0）。"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

import pytest

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.fred import (
    DEFAULT_CACHE_TTL_S,
    FredClient,
    reset_cache,
)

NO_CALL = 0
SINGLE_CALL = 1
DEFAULT_ATTEMPTS = 3
DOUBLE_CALL = 2
FOUR_CALLS = 4


class _Clock:
    """可拨动的单调时钟（卡 9-49：测 TTL 过期不真等 300 s）。"""

    def __init__(self, now: float = 1_000.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class _Transport:
    """记录请求并返回固定 payload。"""

    def __init__(self, payload: Mapping[str, Any]) -> None:
        self._payload = payload
        self.requests: list[tuple[str, dict[str, str], dict[str, str]]] = []

    def get_json(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Mapping[str, Any]:
        self.requests.append((url, dict(params), dict(headers)))
        return self._payload


@pytest.mark.parametrize(
    ("fixture", "expected"),
    [
        ("fred_dxy.json", (98.10, 98.55, 98.90)),
        ("fred_us10y.json", (4.42, 4.61, 4.92)),
        ("fred_real_yield.json", (1.71, 1.80, 1.85)),
    ],
)
def test_fetch_series_parses_ascending_values(
    fred_payloads: Callable[[str], Mapping[str, Any]],
    fixture: str,
    expected: tuple[float, ...],
) -> None:
    """录制样本必须解析成升序浮点元组（旧 → 新）。"""
    client = FredClient(_Transport(fred_payloads(fixture)))

    assert client.fetch_series("DXY") == expected


def test_request_carries_series_id_and_sort_order(
    fred_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """请求必须显式要求升序，否则 FRED 的顺序由服务端决定。"""
    transport = _Transport(fred_payloads("fred_dxy.json"))

    FredClient(transport).fetch_series("DTWEXBGS")

    url, params, _ = transport.requests[0]
    assert url.endswith("/fred/series/observations")
    assert params["series_id"] == "DTWEXBGS"
    assert params["sort_order"] == "asc"
    assert params["file_type"] == "json"
    assert "api_key" not in params


def test_api_key_is_forwarded_only_when_given(
    fred_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """有 key 才带 api_key 参数（空串不冒充 key）。"""
    transport = _Transport(fred_payloads("fred_dxy.json"))

    FredClient(transport, api_key="secret").fetch_series("DGS10")

    assert transport.requests[0][1]["api_key"] == "secret"


def test_custom_base_url_is_honoured(
    fred_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """base_url 可注入（录制替身走本地地址）。"""
    transport = _Transport(fred_payloads("fred_dxy.json"))

    FredClient(transport, base_url="https://local.test").fetch_series("DGS10")

    assert transport.requests[0][0].startswith("https://local.test")


@pytest.mark.parametrize(
    ("payload", "fragment"),
    [
        ({}, "observations 必须是数组"),
        ({"observations": "bad"}, "observations 必须是数组"),
        ({"observations": []}, "observations 为空"),
        ({"observations": [{"value": "."}]}, "缺失或非数值"),
        ({"observations": [{"value": None}]}, "缺失或非数值"),
        ({"observations": ["bad"]}, "必须是 JSON 对象"),
    ],
)
def test_bad_payloads_raise_data_source_error(
    payload: Mapping[str, Any], fragment: str
) -> None:
    """缺失观测（``"."``）与坏结构都必须报错，不能返回 0。"""
    with pytest.raises(DataSourceError, match=fragment):
        FredClient(_Transport(payload)).fetch_series("DGS10")


def test_retry_is_inherited_from_base() -> None:
    """重试来自 ``DataSourceBase``：连续失败要耗尽 attempts 后报错。"""

    class _Boom:
        def __init__(self) -> None:
            self.calls = 0

        def get_json(self, url: str, *, params: Any, headers: Any) -> Mapping[str, Any]:
            self.calls += 1
            raise DataSourceError("boom")

    transport = _Boom()
    attempts = 2

    with pytest.raises(DataSourceError):
        FredClient(transport, attempts=attempts).fetch_series("DGS10")

    assert transport.calls == attempts


# —— 卡 7-1：事件日历用的 release dates 端点 ——
CPI_RELEASE_ID = 10
RELEASE_LIMIT = 60


def test_release_dates_are_parsed_in_order() -> None:
    """release_dates 必须按服务端顺序返回 ISO 日期（含未来排期）。"""
    payload = {
        "release_dates": [
            {"release_id": CPI_RELEASE_ID, "date": "2026-12-10"},
            {"release_id": CPI_RELEASE_ID, "date": "2027-01-13"},
        ]
    }

    dates = FredClient(_Transport(payload)).fetch_release_dates(CPI_RELEASE_ID)

    assert dates == ("2026-12-10", "2027-01-13")


def test_release_dates_request_flags() -> None:
    """必须带 ``include_release_dates_with_no_data``，否则拿不到「已排期未发布」。"""
    transport = _Transport({"release_dates": []})

    FredClient(transport, api_key="secret").fetch_release_dates(CPI_RELEASE_ID)

    url, params, headers = transport.requests[0]
    assert url.endswith("/fred/release/dates")
    assert params["release_id"] == str(CPI_RELEASE_ID)
    assert params["file_type"] == "json"
    assert params["include_release_dates_with_no_data"] == "true"
    assert params["sort_order"] == "asc"
    assert params["limit"] == str(RELEASE_LIMIT)
    assert params["api_key"] == "secret"
    assert headers == {"accept": "application/json"}


@pytest.mark.parametrize(
    ("payload", "fragment"),
    [
        ({}, "release_dates 必须是数组"),
        ({"release_dates": "bad"}, "release_dates 必须是数组"),
        ({"release_dates": ["2026-12-10"]}, "必须是 JSON 对象"),
        ({"release_dates": [{"data": "x"}]}, "缺失或非字符串"),
        ({"release_dates": [{"date": ""}]}, "缺失或非字符串"),
    ],
)
def test_bad_release_payloads_raise(payload: Mapping[str, Any], fragment: str) -> None:
    """坏结构必须报错并指出 release 与下标，不许静默丢弃。"""
    with pytest.raises(DataSourceError, match=fragment):
        FredClient(_Transport(payload)).fetch_release_dates(CPI_RELEASE_ID)


def test_default_base_url_is_stlouisfed(
    fred_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """默认域名必须是 FRED 官方（写错就再也拿不到数据）。"""
    transport = _Transport(fred_payloads("fred_dxy.json"))

    FredClient(transport).fetch_series("DGS10")

    assert transport.requests[0][0].startswith("https://api.stlouisfed.org")


def test_desc_order_is_reversed_back_to_ascending(
    fred_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """``sort_order=desc`` 只省流量：对方仍按 asc 给，也要对外统一成升序。"""
    transport = _Transport(fred_payloads("fred_dxy.json"))

    values = FredClient(transport).fetch_series("DTWEXBGS", sort_order="desc")

    assert transport.requests[0][1]["sort_order"] == "desc"
    # 替身固定返回 asc(98.10, 98.55, 98.90)，desc 分支必须把它翻过来
    assert values == (98.90, 98.55, 98.10)


def test_limit_is_omitted_when_not_given(
    fred_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """没传 limit 就不带该参数（不要凭空造一个 0）。"""
    transport = _Transport(fred_payloads("fred_dxy.json"))

    FredClient(transport).fetch_series("DTWEXBGS")

    assert "limit" not in transport.requests[0][1]


def test_limit_is_sent_as_string(
    fred_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """limit 必须按字符串下发（FRED 只接受字符串参数）。"""
    transport = _Transport(fred_payloads("fred_dxy.json"))

    FredClient(transport).fetch_series("DTWEXBGS", limit=2)

    assert transport.requests[0][1]["limit"] == "2"


def test_accept_header_is_exact(
    fred_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """请求头必须原样是 ``accept: application/json``（大小写都算错）。"""
    transport = _Transport(fred_payloads("fred_dxy.json"))

    FredClient(transport).fetch_series("DTWEXBGS")

    assert transport.requests[0][2] == {"accept": "application/json"}


def test_default_attempts_is_three() -> None:
    """默认重试 3 次：改小会让偶发抖动变成失败，改大只会拖慢。"""

    class _Boom:
        def __init__(self) -> None:
            self.calls = 0

        def get_json(self, url: str, *, params: Any, headers: Any) -> Mapping[str, Any]:
            self.calls += 1
            raise DataSourceError("boom")

    transport = _Boom()

    with pytest.raises(DataSourceError):
        FredClient(transport).fetch_series("DGS10")

    assert transport.calls == DEFAULT_ATTEMPTS


def test_cache_is_shared_across_clients(
    fred_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """卡 9-49：缓存是**进程级**的 —— 两个客户端（= 两只品种各建一个）同参数只打 FRED 一次。

    实测背景：50 只美股 ×（3 序列 + 3 日历）≈ 300 次/轮，撞 FRED 120 次/分钟上限
    → 每轮随机几只丢 `macro`。
    """
    transport = _Transport(fred_payloads("fred_dxy.json"))

    first = FredClient(transport).fetch_series("DTWEXBGS", sort_order="desc", limit=2)
    second = FredClient(transport).fetch_series("DTWEXBGS", sort_order="desc", limit=2)

    assert first == second
    assert len(transport.requests) == SINGLE_CALL
    assert transport.requests[0][1]["series_id"] == "DTWEXBGS"


def test_cache_ttl_expires_and_refetches(
    fred_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """TTL 到点必须重打（否则宏观永远停在旧值）；未到点不重打。"""
    clock = _Clock()
    transport = _Transport(fred_payloads("fred_dxy.json"))
    client = FredClient(transport, monotonic=clock)

    client.fetch_series("DGS10")
    clock.advance(DEFAULT_CACHE_TTL_S - 1.0)
    client.fetch_series("DGS10")
    assert len(transport.requests) == SINGLE_CALL

    clock.advance(1.0)
    client.fetch_series("DGS10")
    assert len(transport.requests) == DOUBLE_CALL


def test_cache_can_be_disabled(
    fred_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """`cache_ttl_s=0` 退回 7-1 旧口径（每次都问）——开关不能失效。"""
    transport = _Transport(fred_payloads("fred_dxy.json"))
    client = FredClient(transport, cache_ttl_s=0.0)

    client.fetch_series("DTWEXBGS")
    client.fetch_series("DTWEXBGS")

    assert len(transport.requests) == DOUBLE_CALL


def test_reset_cache_clears_shared_entries(
    fred_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """`reset_cache()` 必须真清空（单测隔离依赖它；不清会让用例互相命中缓存）。"""
    transport = _Transport(fred_payloads("fred_dxy.json"))
    FredClient(transport).fetch_series("DTWEXBGS")

    reset_cache()

    FredClient(transport).fetch_series("DTWEXBGS")
    assert len(transport.requests) == DOUBLE_CALL


def test_failures_are_not_cached() -> None:
    """D4：失败不写缓存（一次抖动不该毒化整轮）——重试耗尽的失败仍会再问。"""

    class _Boom:
        def __init__(self) -> None:
            self.calls = 0

        def get_json(self, url: str, *, params: Any, headers: Any) -> Mapping[str, Any]:
            self.calls += 1
            raise DataSourceError("boom")

    transport = _Boom()

    for _ in range(DOUBLE_CALL):
        with pytest.raises(DataSourceError):
            FredClient(transport, attempts=1).fetch_series("DGS10")

    assert transport.calls == DOUBLE_CALL


def test_cache_key_separates_params(
    fred_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """键含全部参数：`limit` / `sort_order` / `api_key` 不同就不能互相命中（会串数据）。"""
    transport = _Transport(fred_payloads("fred_dxy.json"))
    client = FredClient(transport, api_key="k1")

    client.fetch_series("DTWEXBGS", limit=2)
    client.fetch_series("DTWEXBGS", limit=3)
    client.fetch_series("DTWEXBGS", limit=2, sort_order="desc")
    FredClient(transport, api_key="k2").fetch_series("DTWEXBGS", limit=2)

    assert len(transport.requests) == FOUR_CALLS


def test_bad_series_reports_field_path(
    fred_payloads: Callable[[str], Mapping[str, Any]],
) -> None:
    """坏值必须带完整字段路径（含 series 与下标），否则排障只能猜。"""
    payload = {"observations": [{"value": "1.0"}, {"value": "."}]}

    with pytest.raises(DataSourceError) as error:
        FredClient(_Transport(payload)).fetch_series("DGS10")

    assert "fred.DGS10.observations[1].value" in str(error.value)


def test_bad_release_item_reports_field_path() -> None:
    """坏 release 项必须带 release id 与下标。"""
    payload = {"release_dates": [{"date": "2026-12-10"}, {"date": 1}]}

    with pytest.raises(DataSourceError) as error:
        FredClient(_Transport(payload)).fetch_release_dates(CPI_RELEASE_ID)

    assert "fred.release.10.release_dates[1].date" in str(error.value)
