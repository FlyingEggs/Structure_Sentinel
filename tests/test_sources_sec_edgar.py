"""卡 8-5：`services/sources/sec_edgar.py` —— SEC 官方代码表 / XBRL 股本（离线替身）。"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import pytest

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources import sec_edgar as sec

FIELDS = ["cik", "name", "ticker", "exchange"]
PERIOD = "CY2026Q3I"
TICKERS: dict[str, Any] = {
    "fields": FIELDS,
    "data": [
        [320193, "Apple Inc.", "AAPL", "Nasdaq"],
        [1067983, "BERKSHIRE HATHAWAY INC", "BRK-A", "NYSE"],
    ],
}
SHARES: dict[str, Any] = {
    "taxonomy": "dei",
    "tag": "EntityCommonStockSharesOutstanding",
    "ccp": PERIOD,
    "data": [
        {
            "cik": 320193,
            "entityName": "Apple Inc.",
            "end": "2026-09-30",
            "val": 14532182000,
        },
        {
            "cik": 19617,
            "entityName": "JPMORGAN CHASE & CO",
            "end": "2026-09-30",
            "val": 2655609509,
        },
    ],
}


class _Transport:
    """按 URL 返回给定 payload；记录调用；前 N 次抛错（测重试）。"""

    def __init__(
        self,
        payload: Mapping[str, Any],
        *,
        fail_calls: int = 0,
        after: Mapping[str, Any] | None = None,
    ) -> None:
        self._responses: list[Mapping[str, Any]] = (
            [payload, after] if after is not None else [payload]
        )
        self._fail_calls = fail_calls
        self._count = 0
        self.calls: list[tuple[str, dict[str, str], dict[str, str]]] = []

    def get_json(
        self,
        url: str,
        *,
        params: Mapping[str, str],
        headers: Mapping[str, str],
    ) -> Mapping[str, Any]:
        self._count += 1
        self.calls.append((url, dict(params), dict(headers)))
        if self._count <= self._fail_calls:
            raise DataSourceError("fake: SEC 断连")
        return self._responses[min(self._count - 1, len(self._responses) - 1)]


def test_tickers_parse_rows() -> None:
    """代码表逐字段解析：cik/name/ticker/exchange 原样落 dataclass。"""
    rows = sec.SecEdgarClient(_Transport(TICKERS)).fetch_ticker_exchanges()

    assert rows == (
        sec.SecTickerRow(
            cik=320193, name="Apple Inc.", ticker="AAPL", exchange="Nasdaq"
        ),
        sec.SecTickerRow(
            cik=1067983, name="BERKSHIRE HATHAWAY INC", ticker="BRK-A", exchange="NYSE"
        ),
    )


def test_tickers_request_contract() -> None:
    """URL/参数/请求头逐字钉死：无 query、UA 含项目名 + 邮箱（SEC 硬性要求）。"""
    transport = _Transport(TICKERS)

    sec.SecEdgarClient(transport).fetch_ticker_exchanges()

    url, params, headers = transport.calls[0]
    assert url == "https://www.sec.gov/files/company_tickers_exchange.json"
    assert params == {}
    assert headers == sec.HEADERS
    assert "Structure Sentinel" in headers["User-Agent"]
    assert "@" in headers["User-Agent"]
    assert headers["Accept"] == "application/json"


def test_tickers_skip_bad_rows_and_normalize() -> None:
    """坏行跳过（非数组/长度不符/cik 非正整数/空 ticker/空 exchange）；
    ticker 大写、name 为空或非字符串时退化成 ticker。"""
    payload = {
        "fields": FIELDS,
        "data": [
            "oops",
            ["not-list"],
            [1, "x", "Y"],
            [0, "零", "Z", "NYSE"],
            [-5, "负", "Z2", "NYSE"],
            [True, "布尔", "Z3", "NYSE"],
            [12.5, "浮点", "Z4", "NYSE"],
            ["12", "字符串", "Z5", "NYSE"],
            [100, "空代码", "", "NYSE"],
            [101, "非串代码", None, "NYSE"],
            [102, "空交易所", "OK1", ""],
            [103, "非串交易所", "OK2", None],
            [104, "", "  lowercase  ", "  Nasdaq  "],
            [105, 123, "NUMNAME", "Cboe"],
            [106, None, "NONAME", "Cboe"],
            [1, "最小 CIK", "CIKONE", "NYSE"],
        ],
    }

    rows = sec.SecEdgarClient(_Transport(payload)).fetch_ticker_exchanges()

    assert [(row.cik, row.ticker, row.exchange) for row in rows] == [
        (104, "LOWERCASE", "Nasdaq"),
        (105, "NUMNAME", "Cboe"),
        (106, "NONAME", "Cboe"),
        (1, "CIKONE", "NYSE"),
    ]
    assert rows[0].name == "LOWERCASE"  # 名称为空 → 退化成代码
    assert rows[1].name == "NUMNAME"  # 名称非字符串 → 也退化成代码
    assert rows[2].name == "NONAME"
    assert rows[3].name == "最小 CIK"  # cik=1 是合法正整数（边界：不能把 <=0 写成 <=1）


@pytest.mark.parametrize(
    ("payload", "match"),
    [
        ({}, r"sec_edgar\.tickers\.fields 必须等于"),
        ({"fields": ["cik", "name", "ticker"], "data": []}, "fields 必须等于"),
        ({"fields": "cik,name,ticker,exchange", "data": []}, "fields 必须等于"),
        ({"fields": FIELDS}, r"tickers\.data 必须是数组"),
        ({"fields": FIELDS, "data": "not-a-list"}, r"tickers\.data 必须是数组"),
        ({"fields": FIELDS, "data": []}, "tickers 为空：没有可用行"),
        ({"fields": FIELDS, "data": ["oops"]}, "tickers 为空：没有可用行"),
    ],
)
def test_tickers_reject_bad_payloads(payload: dict[str, Any], match: str) -> None:
    """字段表不符 / data 非数组 / 空表 / 全是坏行 → DataSourceError。"""
    with pytest.raises(DataSourceError, match=match):
        sec.SecEdgarClient(_Transport(payload)).fetch_ticker_exchanges()


def test_shares_parse_rows() -> None:
    """股本帧逐行解析：cik/entityName/end/val（int 也转 float）。"""
    rows = sec.SecEdgarClient(_Transport(SHARES)).fetch_shares_outstanding(PERIOD)

    assert rows == (
        sec.SecSharesRow(
            cik=320193, entity_name="Apple Inc.", end="2026-09-30", val=14532182000.0
        ),
        sec.SecSharesRow(
            cik=19617,
            entity_name="JPMORGAN CHASE & CO",
            end="2026-09-30",
            val=2655609509.0,
        ),
    )


def test_shares_url_uses_period() -> None:
    """URL = frames_base/<period>.json；参数为空、头同代码表。"""
    transport = _Transport(SHARES)

    sec.SecEdgarClient(transport).fetch_shares_outstanding(PERIOD)

    url, params, headers = transport.calls[0]
    assert url == f"{sec.DEFAULT_FRAMES_BASE}/{PERIOD}.json"
    assert url.endswith(
        "/api/xbrl/frames/dei/EntityCommonStockSharesOutstanding/shares/CY2026Q3I.json"
    )
    assert params == {}
    assert headers == sec.HEADERS


def test_shares_skip_bad_rows_and_normalize() -> None:
    """坏行跳过（非对象/cik 非正整数/val 非正或布尔/字符串/end 空）；缺 entityName → 空串。"""
    payload = {
        "data": [
            "oops",
            {"cik": 1, "entityName": "A", "end": "2026-09-30", "val": "10"},
            {"cik": 0, "entityName": "零", "end": "2026-09-30", "val": 10},
            {"cik": True, "entityName": "布尔", "end": "2026-09-30", "val": 10},
            {"cik": "7", "entityName": "字符串", "end": "2026-09-30", "val": 10},
            {"cik": 8, "entityName": "零股本", "end": "2026-09-30", "val": 0},
            {"cik": 9, "entityName": "负股本", "end": "2026-09-30", "val": -1},
            {"cik": 10, "entityName": "布尔股本", "end": "2026-09-30", "val": True},
            {"cik": 11, "entityName": "缺股本", "end": "2026-09-30"},
            {"cik": 12, "entityName": "空日期", "end": "   ", "val": 10},
            {"cik": 13, "entityName": "非串日期", "end": None, "val": 10},
            {"cik": 14, "end": " 2026-09-30 ", "val": 7},
            {"cik": 15, "entityName": 123, "end": "2026-09-30", "val": 1.5},
            {"cik": 1, "entityName": "最小 CIK", "end": "2026-09-30", "val": 0.5},
        ]
    }

    rows = sec.SecEdgarClient(_Transport(payload)).fetch_shares_outstanding(PERIOD)

    assert [(row.cik, row.entity_name, row.end, row.val) for row in rows] == [
        (14, "", "2026-09-30", 7.0),
        (15, "", "2026-09-30", 1.5),
        (1, "最小 CIK", "2026-09-30", 0.5),
    ]


@pytest.mark.parametrize(
    ("payload", "match"),
    [
        ({}, r"shares\.data 必须是数组"),
        ({"data": None}, r"shares\.data 必须是数组"),
        ({"data": []}, "shares 为空：没有可用股本行"),
        ({"data": [{"cik": 0, "val": 1, "end": "x"}]}, "shares 为空：没有可用股本行"),
    ],
)
def test_shares_reject_bad_payloads(payload: dict[str, Any], match: str) -> None:
    """data 非数组 / 空表 → DataSourceError。"""
    with pytest.raises(DataSourceError, match=match):
        sec.SecEdgarClient(_Transport(payload)).fetch_shares_outstanding(PERIOD)


@pytest.mark.parametrize(
    "period",
    [
        "",
        "CY26Q3I",
        "CY2026Q5I",
        "CY2026Q0I",
        "2026Q3I",
        "CY2026Q3",
        "cy2026q3i",
        "XCY2026Q3I",
        "CY2026Q3IX",
    ],
)
def test_shares_period_must_match_pattern(period: str) -> None:
    """period 必须形如 CY2026Q3I（不请求网络；field/detail 逐字钉死）。"""
    transport = _Transport(SHARES)

    with pytest.raises(SnapshotValidationError) as excinfo:
        sec.SecEdgarClient(transport).fetch_shares_outstanding(period)
    assert excinfo.value.field == "sec_edgar.period"
    assert excinfo.value.detail == f"period 必须形如 CY2026Q3I：{period}"
    assert transport.calls == []


def test_custom_urls_are_used() -> None:
    """注入的 `tickers_url`/`frames_base` 必须真的被请求（防参数接错/丢失）。"""
    transport = _Transport(TICKERS, after=SHARES)
    client = sec.SecEdgarClient(
        transport,
        tickers_url="https://t.test/tickers",
        frames_base="https://f.test/shares",
    )

    client.fetch_ticker_exchanges()
    client.fetch_shares_outstanding(PERIOD)

    assert [call[0] for call in transport.calls] == [
        "https://t.test/tickers",
        f"https://f.test/shares/{PERIOD}.json",
    ]


def test_client_retries_then_succeeds() -> None:
    """前 2 次断连、第 3 次成功（DataSourceBase 重试）。"""
    transport = _Transport(TICKERS, fail_calls=2)

    rows = sec.SecEdgarClient(
        transport, attempts=sec.DEFAULT_ATTEMPTS
    ).fetch_ticker_exchanges()

    assert [row.ticker for row in rows] == ["AAPL", "BRK-A"]
    assert len(transport.calls) == sec.DEFAULT_ATTEMPTS


def test_attempts_override_is_passed_to_base() -> None:
    """显式 `attempts=1` 必须真的传给基类（只打 1 次就放弃）。"""
    transport = _Transport(TICKERS, fail_calls=1)

    with pytest.raises(DataSourceError, match="fake: SEC 断连"):
        sec.SecEdgarClient(transport, attempts=1).fetch_ticker_exchanges()
    assert len(transport.calls) == 1


def test_client_caches_within_ttl() -> None:
    """TTL 内重复调用不打网络（DataSourceBase 缓存）。"""
    transport = _Transport(TICKERS)
    client = sec.SecEdgarClient(transport, cache_ttl_s=86400.0)

    client.fetch_ticker_exchanges()
    client.fetch_ticker_exchanges()

    assert len(transport.calls) == 1


def test_default_cache_is_off() -> None:
    """默认 `cache_ttl_s=0`：两次相同调用必须各打一次网络。"""
    transport = _Transport(TICKERS)

    client = sec.SecEdgarClient(transport)
    client.fetch_ticker_exchanges()
    client.fetch_ticker_exchanges()

    assert [call[0] for call in transport.calls] == [
        sec.DEFAULT_TICKERS_URL,
        sec.DEFAULT_TICKERS_URL,
    ]
