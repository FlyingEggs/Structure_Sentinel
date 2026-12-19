"""卡 8-15b：DoltHub 期权库客户端（单日窄查询 + 行解析）。"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from typing import Any

import pytest

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.dolthub import (
    DEFAULT_BASE_URL,
    REQUEST_HEADERS,
    DoltHubOptionsClient,
    OptionRow,
    atm30_query,
)

DAY = date(2026, 12, 17)
TWO_ATTEMPTS = 2
OK_ROW: dict[str, Any] = {
    "expiration": "2027-01-15",
    "strike": "140.00",
    "vol": "0.5607",
    "delta": "0.5047",
}


class _Transport:
    """记录请求、返回固定 payload 的假传输。"""

    def __init__(self, payload: Mapping[str, Any]) -> None:
        self._payload = payload
        self.calls: list[tuple[str, dict[str, str], dict[str, str]]] = []

    def get_json(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Mapping[str, Any]:
        self.calls.append((url, dict(params), dict(headers)))
        return self._payload


def _payload(rows: Any, *, status: str = "Success") -> dict[str, Any]:
    return {
        "query_execution_status": status,
        "query_execution_message": ""
        if status == "Success"
        else "query error: deadline",
        "rows": rows,
    }


def test_atm30_query_is_exact() -> None:
    """查询串逐字钉死（列、过滤、排序都不能变）。"""
    assert atm30_query("NVDA", DAY) == (
        "select expiration, strike, vol, delta from option_chain "
        "where act_symbol='NVDA' and date='2026-12-17' "
        "and call_put='Call' and delta between 0.45 and 0.55 "
        "order by expiration, strike"
    )


@pytest.mark.parametrize("symbol", ["nvda", "NV DA", "", "NVDA'--", 123, None])
def test_bad_symbol_is_rejected_before_sql(symbol: Any) -> None:
    """非法 symbol 直接 ValueError（绝不拼进 SQL）。"""
    with pytest.raises(ValueError):
        atm30_query(symbol, DAY)


@pytest.mark.parametrize("day", ["2026-12-17", None])
def test_bad_day_is_rejected(day: Any) -> None:
    """day 必须是 date 对象（字符串不猜）——错误消息也要带原始值。"""
    with pytest.raises(ValueError) as error:
        atm30_query("NVDA", day)

    assert str(error.value) == f"day 必须是 date：{day!r}"


def test_attempts_are_forwarded_to_base() -> None:
    """attempts 透传给 DataSourceBase：总是失败时传输被调用恰好 attempts 次。"""

    class _AlwaysFail:
        def __init__(self) -> None:
            self.calls = 0

        def get_json(
            self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
        ) -> Mapping[str, Any]:
            self.calls += 1
            raise DataSourceError("boom")

    transport = _AlwaysFail()

    with pytest.raises(DataSourceError):
        DoltHubOptionsClient(transport, attempts=TWO_ATTEMPTS).fetch_calls("NVDA", DAY)

    assert transport.calls == TWO_ATTEMPTS


def test_fetch_calls_sends_query_and_headers() -> None:
    """请求：URL / params ``q`` / 请求头；返回逐字段相等的 OptionRow。"""
    transport = _Transport(_payload([OK_ROW]))
    client = DoltHubOptionsClient(transport)

    rows = client.fetch_calls("NVDA", DAY)

    assert rows == (
        OptionRow(expiration=date(2027, 1, 15), strike=140.0, vol=0.5607, delta=0.5047),
    )
    assert transport.calls == [
        (DEFAULT_BASE_URL, {"q": atm30_query("NVDA", DAY)}, dict(REQUEST_HEADERS))
    ]


def test_base_url_can_be_overridden() -> None:
    """base_url 可覆盖（镜像 / 测试）。"""
    transport = _Transport(_payload([]))

    DoltHubOptionsClient(transport, base_url="https://dolt.local/api").fetch_calls(
        "NVDA", DAY
    )

    assert transport.calls[0][0] == "https://dolt.local/api"


def test_non_numeric_payload_values_are_parsed() -> None:
    """DoltHub 有时直接给数字（int/float）而不是字符串。"""
    row = {"expiration": "2027-01-15", "strike": 140.0, "vol": 0.5, "delta": 0.5}

    rows = DoltHubOptionsClient(_Transport(_payload([row]))).fetch_calls("NVDA", DAY)

    assert rows[0].strike == pytest.approx(140.0)
    assert rows[0].vol == pytest.approx(0.5)


def test_failed_query_status_is_reported() -> None:
    """``query_execution_status`` 非 Success → DataSourceError 带 message。"""
    transport = _Transport(_payload([], status="Error"))

    with pytest.raises(DataSourceError) as error:
        DoltHubOptionsClient(transport).fetch_calls("NVDA", DAY)

    assert str(error.value) == "dolthub 查询失败：query error: deadline"


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        (
            {"query_execution_status": "Success", "rows": None},
            "dolthub.rows 必须是数组",
        ),
        (
            {"query_execution_status": "Success", "rows": ["x"]},
            "dolthub.rows[0] 必须是 JSON 对象",
        ),
        (
            {
                "query_execution_status": "Success",
                "rows": [{**OK_ROW, "expiration": 1}],
            },
            "dolthub.rows[0].expiration 必须是字符串",
        ),
        (
            {
                "query_execution_status": "Success",
                "rows": [{**OK_ROW, "expiration": "x"}],
            },
            "dolthub.rows[0].expiration 不是合法日期：x",
        ),
        (
            {"query_execution_status": "Success", "rows": [{**OK_ROW, "vol": "abc"}]},
            "dolthub.rows[0].vol 必须是数字",
        ),
        (
            {"query_execution_status": "Success", "rows": [{**OK_ROW, "delta": True}]},
            "dolthub.rows[0].delta 必须是数字",
        ),
        (
            {"query_execution_status": "Success", "rows": [{**OK_ROW, "strike": None}]},
            "dolthub.rows[0].strike 必须是数字",
        ),
    ],
)
def test_bad_rows_are_rejected(payload: Mapping[str, Any], message: str) -> None:
    """行结构 / 数字非法 → 精确错误消息。"""
    with pytest.raises(DataSourceError) as error:
        DoltHubOptionsClient(_Transport(payload)).fetch_calls("NVDA", DAY)

    assert str(error.value) == message
