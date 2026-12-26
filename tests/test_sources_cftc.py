"""CFTC Socrata COT 客户端（卡 9-48 D1/D3）：两期周度 → 净多 + 周变化 + 总持仓。"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, cast

import pytest

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.cftc import (
    DEFAULT_BASE_URL,
    POSITIONS_PATH,
    SOURCE_LABEL,
    CftcClient,
)
from structure_sentinel.services.sources.http import HttpValueTransport

LATEST_ROW: dict[str, Any] = {
    "cftc_contract_market_code": "088691",
    "report_date_as_yyyy_mm_dd": "2026-01-05T00:00:00.000",
    "open_interest_all": "520000",
    "noncomm_positions_long_all": "200000",
    "noncomm_positions_short_all": "15000",
}
PREVIOUS_ROW: dict[str, Any] = {
    "cftc_contract_market_code": "088691",
    "report_date_as_yyyy_mm_dd": "2025-12-29T00:00:00.000",
    "open_interest_all": "510000",
    "noncomm_positions_long_all": "189000",
    "noncomm_positions_short_all": "16000",
}
ROWS: list[dict[str, Any]] = [LATEST_ROW, PREVIOUS_ROW]
NON_ARRAY = {"data": {"net_long": 1.0}}
DEFAULT_RETRIES = 3
EXPECTED_NET_LONG = 185000.0
EXPECTED_CHANGE = 12000.0
TWO_CALLS = 2


class _ValueTransport:
    """记录请求并返回固定 JSON 值（Socrata 是数组 → ``get_json_value``）。"""

    def __init__(self, value: Any = None, *, fail_times: int = 0) -> None:
        self._value = ROWS if value is None else value
        self._fail_times = fail_times
        self.calls: list[tuple[str, dict[str, str], dict[str, str]]] = []

    def get_json_value(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Any:
        self.calls.append((url, dict(params), dict(headers)))
        if len(self.calls) <= self._fail_times:
            raise DataSourceError("boom")
        return self._value


class _Monotonic:
    """手拧时钟。"""

    def __init__(self) -> None:
        self.value = 1000.0

    def __call__(self) -> float:
        return self.value


class _NarrowTransport:
    """只有 `get_json` 的窄替身。"""

    def get_json(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Mapping[str, Any]:
        return {}


def test_cftc_wiring_and_parsed_section() -> None:
    """URL / 过滤参数 / accept 头 / 输出段整对象相等（净多 = 多 − 空，周变化 = 两期之差）。"""
    transport = _ValueTransport()

    data = CftcClient(transport).fetch("GC")

    url, params, headers = transport.calls[0]
    assert url == f"{DEFAULT_BASE_URL}{POSITIONS_PATH}"
    assert params == {
        "cftc_contract_market_code": "088691",
        "$limit": "2",
        "$order": "report_date_as_yyyy_mm_dd DESC",
    }
    assert headers == {"accept": "application/json"}
    assert data == {
        "symbol": "GC",
        "report_date": "2026-01-05",
        "net_long": 185000.0,
        "net_long_change": 12000.0,
        "open_interest": 520000.0,
        "source": SOURCE_LABEL,
    }


@pytest.mark.parametrize(
    ("symbol", "code"), [("GC", "088691"), ("SI", "084691"), ("CL", "067651")]
)
def test_cftc_contract_codes(symbol: str, code: str) -> None:
    """三个合约码逐字钉死（真网核对过：金/银/WTI legacy 码）。"""
    transport = _ValueTransport()

    CftcClient(transport).fetch(symbol)

    assert transport.calls[0][1]["cftc_contract_market_code"] == code


def test_cftc_unknown_symbol_is_an_error() -> None:
    """未登记的代码 → 明确报错（不猜代码、不返回空）。"""
    with pytest.raises(DataSourceError, match=r"cftc\.symbol 未登记的合约代码：PT"):
        CftcClient(_ValueTransport()).fetch("PT")


def test_cftc_single_row_cannot_compute_change() -> None:
    """只有 1 期 ⇒ 算不出周变化 ⇒ 报错（绝不拿 0 当变化）。"""
    with pytest.raises(DataSourceError, match=r"cftc\.088691 只有 1 期报告"):
        CftcClient(_ValueTransport([LATEST_ROW])).fetch("GC")


def test_cftc_rejects_non_array() -> None:
    """Socrata 之外的对象响应 → 结构化报错（不是 AttributeError）。"""
    with pytest.raises(DataSourceError, match=r"cftc\.088691 响应必须是数组"):
        CftcClient(_ValueTransport(NON_ARRAY)).fetch("GC")


@pytest.mark.parametrize(
    ("field", "expected"),
    [
        (
            "noncomm_positions_long_all",
            "cftc.latest.noncomm_positions_long_all 缺失或非数值：None",
        ),
        (
            "noncomm_positions_short_all",
            "cftc.latest.noncomm_positions_short_all 缺失或非数值：None",
        ),
        ("open_interest_all", "cftc.latest.open_interest_all 缺失或非数值：None"),
    ],
)
def test_cftc_missing_fields_are_exact(field: str, expected: str) -> None:
    """三列任一缺失都要报出精确路径（不填 0）。"""
    row = {k: v for k, v in LATEST_ROW.items() if k != field}

    with pytest.raises(DataSourceError) as error:
        CftcClient(_ValueTransport([row, PREVIOUS_ROW])).fetch("GC")

    assert str(error.value) == expected


def test_cftc_non_numeric_field_is_exact() -> None:
    """字符串里不是数字 → 报「非数值」（区别于「缺失」）。"""
    row = {**LATEST_ROW, "noncomm_positions_long_all": "x"}

    with pytest.raises(DataSourceError) as error:
        CftcClient(_ValueTransport([row, PREVIOUS_ROW])).fetch("GC")

    assert str(error.value) == "cftc.latest.noncomm_positions_long_all 非数值：'x'"


def test_cftc_bad_report_date_is_an_error() -> None:
    """报告日不是 YYYY-MM-DD 前缀 → 报错（不切出半个日期）。"""
    row = {**LATEST_ROW, "report_date_as_yyyy_mm_dd": "2026"}

    with pytest.raises(DataSourceError, match=r"cftc\.report_date_as_yyyy_mm_dd 非法"):
        CftcClient(_ValueTransport([row, PREVIOUS_ROW])).fetch("GC")


def test_cftc_ignores_rows_after_the_second() -> None:
    """多给的期数被忽略：只用最近两期（顺序由 `$order DESC` 保证）。"""
    third = {**PREVIOUS_ROW, "noncomm_positions_long_all": "1"}

    data = CftcClient(_ValueTransport([LATEST_ROW, PREVIOUS_ROW, third])).fetch("GC")

    assert data["net_long_change"] == EXPECTED_CHANGE


def test_cftc_requires_get_json_value() -> None:
    """只有 get_json 的窄替身 → 明确报错。"""
    with pytest.raises(DataSourceError, match=r"cftc\.transport 不支持 get_json_value"):
        CftcClient(cast(HttpValueTransport, _NarrowTransport())).fetch("GC")


def test_cftc_retries_then_succeeds() -> None:
    """传输错按 ``attempts`` 重试（gold 真网遇到过 SSL 抖动）。"""
    transport = _ValueTransport(fail_times=1)

    assert (
        CftcClient(transport, attempts=2).fetch("GC")["net_long"] == EXPECTED_NET_LONG
    )
    assert len(transport.calls) == TWO_CALLS


def test_cftc_default_attempts_exhaust_and_raise() -> None:
    """``attempts`` 用尽后抛最后一次错误（默认 3 次）。"""
    transport = _ValueTransport(fail_times=99)

    with pytest.raises(DataSourceError, match="boom"):
        CftcClient(transport).fetch("GC")

    assert len(transport.calls) == DEFAULT_RETRIES


def test_cftc_custom_base_url_is_honoured() -> None:
    transport = _ValueTransport()

    CftcClient(transport, base_url="https://local.test").fetch("GC")

    assert transport.calls[0][0] == f"https://local.test{POSITIONS_PATH}"


def test_cftc_cache_ttl_reuses_rows() -> None:
    """``cache_ttl_s>0`` 时同代码第二次命中本地缓存（不打网络）。"""
    transport = _ValueTransport()
    client = CftcClient(transport, cache_ttl_s=30.0, monotonic=_Monotonic())

    client.fetch("GC")
    client.fetch("GC")

    assert len(transport.calls) == 1


def test_cftc_cache_expires_after_ttl() -> None:
    """过了 TTL 必须重新取（缓存不会永久变脏）。"""
    transport = _ValueTransport()
    clock = _Monotonic()
    client = CftcClient(transport, cache_ttl_s=30.0, monotonic=clock)

    client.fetch("GC")
    clock.value += 31.0
    client.fetch("GC")

    assert len(transport.calls) == TWO_CALLS


def test_cftc_cache_off_by_default() -> None:
    """默认不缓存（``cache_ttl_s=0``）：两次都打网络。"""
    transport = _ValueTransport()
    client = CftcClient(transport)

    client.fetch("GC")
    client.fetch("GC")

    assert len(transport.calls) == TWO_CALLS
