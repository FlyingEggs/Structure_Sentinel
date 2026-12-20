"""卡 9-25：`services/sources/eastmoney_inventory.py` —— 东财库存/仓单（离线 JSON 替身）。"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import pytest

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources import eastmoney_inventory as ei

CODES_PAYLOAD: dict[str, Any] = {
    "success": True,
    "result": {
        "pages": 1,
        "data": [
            {"TRADE_MARKET_CODE": "SHFE", "TRADE_CODE": "RB", "TRADE_TYPE": "螺纹钢"},
            {"TRADE_MARKET_CODE": "DCE", "TRADE_CODE": "M", "TRADE_TYPE": "豆粕"},
        ],
    },
}
RB_ROW: dict[str, Any] = {
    "SECURITY_CODE": "RB",
    "TRADE_DATE": "2026-12-18 00:00:00",
    "ON_WARRANT_NUM": 123456,
    "ADDCHANGE": -1700,
}
M_ROW: dict[str, Any] = {
    "SECURITY_CODE": "M",
    "TRADE_DATE": "2026-12-17 00:00:00",
    "ON_WARRANT_NUM": "125156",
    "ADDCHANGE": None,
}
STOCK_PAYLOAD: dict[str, Any] = {
    "success": True,
    "result": {"pages": 1, "data": [RB_ROW, M_ROW]},
}
SINCE = "2026-12-01"


def _stock_payload(*, pages: int = 1, data: list[Any] | None = None) -> dict[str, Any]:
    return {
        "success": True,
        "result": {"pages": pages, "data": [RB_ROW] if data is None else data},
    }


class _Transport:
    """JSON 端口替身：按队列依次返回 payload；记录每次调用。"""

    def __init__(self, payloads: Sequence[Mapping[str, Any]]) -> None:
        self._payloads = list(payloads)
        self.calls: list[tuple[str, dict[str, str], dict[str, str]]] = []

    def get_json(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Mapping[str, Any]:
        self.calls.append((url, dict(params), dict(headers)))
        return self._payloads.pop(0)


# ------------------------------------------------------------ parse_product_codes


def test_parse_product_codes_maps_name_to_code() -> None:
    assert ei.parse_product_codes(CODES_PAYLOAD) == {"螺纹钢": "RB", "豆粕": "M"}


@pytest.mark.parametrize(
    ("payload", "fragment"),
    [
        (
            {"success": False, "result": {"data": []}},
            "eastmoney_inventory.positioncode success 不是 true",
        ),
        (
            {"success": True, "result": []},
            "eastmoney_inventory.positioncode result 必须是 JSON 对象",
        ),
        (
            {"success": True, "result": {"data": {}}},
            "eastmoney_inventory.positioncode result.data 必须是数组",
        ),
        (
            {"success": True, "result": {"data": [[]]}},
            "eastmoney_inventory.positioncode[0] 必须是 JSON 对象",
        ),
        (
            {"success": True, "result": {"data": [{"TRADE_CODE": "RB"}]}},
            "eastmoney_inventory.positioncode[0].TRADE_TYPE",
        ),
        (
            {"success": True, "result": {"data": [{"TRADE_TYPE": "螺纹钢"}]}},
            "eastmoney_inventory.positioncode[0].TRADE_CODE",
        ),
        (
            {"success": True, "result": {"data": []}},
            "eastmoney_inventory.positioncode 品种码表为空",
        ),
    ],
)
def test_parse_product_codes_rejects_bad_payload(
    payload: dict[str, Any], fragment: str
) -> None:
    with pytest.raises(DataSourceError) as excinfo:
        ei.parse_product_codes(payload)
    assert fragment in str(excinfo.value)


# ---------------------------------------------------------------- parse_inventory


def test_parse_inventory_sorts_ascending_and_truncates_date() -> None:
    points = ei.parse_inventory(STOCK_PAYLOAD)

    assert points == (
        ei.InventoryPoint("2026-12-17", 125156.0, None),
        ei.InventoryPoint("2026-12-18", 123456.0, -1700.0),
    )


def test_parse_inventory_empty_data_is_empty_tuple() -> None:
    assert ei.parse_inventory(_stock_payload(data=[])) == ()


def test_parse_inventory_accepts_plain_date_without_time() -> None:
    """`TRADE_DATE` 只有 `YYYY-MM-DD`（正好 10 位）也要收 —— 日期切片的下边界。"""
    row = dict(RB_ROW, TRADE_DATE="2026-12-18")

    assert ei.parse_inventory(_stock_payload(data=[row])) == (
        ei.InventoryPoint("2026-12-18", 123456.0, -1700.0),
    )


@pytest.mark.parametrize("bad", ["2026/12/18", "2026-12", None, 20261218, "x"])
def test_parse_inventory_rejects_bad_trade_date(bad: object) -> None:
    row = dict(RB_ROW, TRADE_DATE=bad)
    with pytest.raises(DataSourceError) as excinfo:
        ei.parse_inventory(_stock_payload(data=[row]))
    assert "stockdata[0].TRADE_DATE" in str(excinfo.value)


@pytest.mark.parametrize("bad", ["abc", True, [1]])
def test_parse_inventory_rejects_bad_numbers(bad: object) -> None:
    with pytest.raises(DataSourceError) as excinfo:
        ei.parse_inventory(_stock_payload(data=[dict(RB_ROW, ON_WARRANT_NUM=bad)]))
    assert "stockdata[0].ON_WARRANT_NUM" in str(excinfo.value)

    with pytest.raises(DataSourceError) as excinfo:
        ei.parse_inventory(_stock_payload(data=[dict(RB_ROW, ADDCHANGE=bad)]))
    assert "stockdata[0].ADDCHANGE" in str(excinfo.value)


# --------------------------------------------------------------- resolve_product


@pytest.mark.parametrize(
    ("given", "expected"),
    [("螺纹钢", "RB"), ("RB", "RB"), ("rb", "RB"), (" m ", "M")],
)
def test_resolve_product_by_name_or_code(given: str, expected: str) -> None:
    assert ei.resolve_product({"螺纹钢": "RB", "豆粕": "M"}, given) == expected


def test_resolve_product_unknown_raises() -> None:
    with pytest.raises(DataSourceError) as excinfo:
        ei.resolve_product({"螺纹钢": "RB"}, "不存在")
    assert "找不到品种" in str(excinfo.value)


def test_resolve_product_blank_is_validation_error() -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        ei.resolve_product({"螺纹钢": "RB"}, "  ")
    assert excinfo.value.field == "eastmoney_inventory.product"
    assert excinfo.value.detail == "品种不能为空"


# ------------------------------------------------------------------------ client


def test_client_fetch_product_codes_pins_url_params_headers() -> None:
    transport = _Transport([CODES_PAYLOAD])

    codes = ei.EastmoneyInventoryClient(transport).fetch_product_codes()

    url, params, headers = transport.calls[0]
    assert url == ei.DATACENTER_URL
    assert params == {
        "reportName": ei.PRODUCT_CODES_REPORT,
        "columns": "TRADE_MARKET_CODE,TRADE_CODE,TRADE_TYPE",
        "filter": '(IS_MAINCODE="1")',
        "pageNumber": "1",
        "pageSize": str(ei.PAGE_SIZE),
        "source": "WEB",
        "client": "WEB",
    }
    assert headers == ei.HEADERS
    assert codes == {"螺纹钢": "RB", "豆粕": "M"}


def test_client_resolve_product_uses_codes() -> None:
    transport = _Transport([CODES_PAYLOAD])

    assert ei.EastmoneyInventoryClient(transport).resolve_product("rb") == "RB"


def test_client_fetch_inventory_follows_pages() -> None:
    first = _stock_payload(pages=2, data=[RB_ROW])
    second = _stock_payload(pages=2, data=[M_ROW])
    transport = _Transport([first, second])

    points = ei.EastmoneyInventoryClient(transport).fetch_inventory("RB", since=SINCE)

    assert [point.date for point in points] == ["2026-12-17", "2026-12-18"]
    assert [call[1]["pageNumber"] for call in transport.calls] == ["1", "2"]
    assert {call[1]["filter"] for call in transport.calls} == {
        f"(SECURITY_CODE=\"RB\")(TRADE_DATE>='{SINCE}')"
    }
    url, params, headers = transport.calls[0]
    assert url == ei.DATACENTER_URL
    assert params["reportName"] == ei.STOCK_REPORT
    assert params["columns"] == "SECURITY_CODE,TRADE_DATE,ON_WARRANT_NUM,ADDCHANGE"
    assert params["filter"] == f"(SECURITY_CODE=\"RB\")(TRADE_DATE>='{SINCE}')"
    assert params["sortTypes"] == "-1"
    assert params["sortColumns"] == "TRADE_DATE"
    assert params["pageSize"] == str(ei.PAGE_SIZE)
    assert params["source"] == "WEB"
    assert headers == ei.HEADERS


def test_client_fetch_inventory_accepts_exactly_max_pages() -> None:
    """`pages == MAX_PAGES` 是允许的最右边界（只有 `> MAX_PAGES` 才报错）。"""
    payloads = [_stock_payload(pages=ei.MAX_PAGES) for _ in range(ei.MAX_PAGES)]
    transport = _Transport(payloads)

    points = ei.EastmoneyInventoryClient(transport).fetch_inventory("RB", since=SINCE)

    assert len(points) == ei.MAX_PAGES
    assert [call[1]["pageNumber"] for call in transport.calls] == [
        str(page) for page in range(1, ei.MAX_PAGES + 1)
    ]


def test_client_fetch_inventory_rejects_too_many_pages() -> None:
    transport = _Transport([_stock_payload(pages=ei.MAX_PAGES + 1)])

    with pytest.raises(DataSourceError) as excinfo:
        ei.EastmoneyInventoryClient(transport).fetch_inventory("RB", since=SINCE)
    assert "超过上限" in str(excinfo.value)
    assert len(transport.calls) == 1


def test_client_fetch_inventory_zero_pages_is_empty() -> None:
    transport = _Transport([_stock_payload(pages=0, data=[])])

    assert (
        ei.EastmoneyInventoryClient(transport).fetch_inventory("RB", since=SINCE) == ()
    )


@pytest.mark.parametrize("bad", ["x", True, -1, None])
def test_client_fetch_inventory_rejects_bad_pages(bad: object) -> None:
    payload = {"success": True, "result": {"pages": bad, "data": [RB_ROW]}}
    transport = _Transport([payload])

    with pytest.raises(DataSourceError) as excinfo:
        ei.EastmoneyInventoryClient(transport).fetch_inventory("RB", since=SINCE)
    assert "result.pages 必须是非负整数" in str(excinfo.value)


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        (
            {"success": False, "result": {"data": [RB_ROW]}},
            "eastmoney_inventory.stockdata success 不是 true",
        ),
        (
            {"success": True, "result": {"data": "x"}},
            "eastmoney_inventory.stockdata result.data 必须是数组",
        ),
    ],
)
def test_client_fetch_inventory_rejects_bad_envelope(
    payload: dict[str, Any], message: str
) -> None:
    """客户端取数入口自己的信封校验（报错前缀必须钉死 `stockdata`）。"""
    transport = _Transport([payload])

    with pytest.raises(DataSourceError) as excinfo:
        ei.EastmoneyInventoryClient(transport).fetch_inventory("RB", since=SINCE)
    assert str(excinfo.value) == message


def test_client_fetch_inventory_rejects_bad_envelope_on_later_page() -> None:
    """第 2 页的信封坏了同样要报错（前缀必须还是 `stockdata`）。"""
    broken: dict[str, Any] = {"success": False, "result": {"data": []}}
    transport = _Transport([_stock_payload(pages=2, data=[RB_ROW]), broken])

    with pytest.raises(DataSourceError) as excinfo:
        ei.EastmoneyInventoryClient(transport).fetch_inventory("RB", since=SINCE)
    assert str(excinfo.value) == "eastmoney_inventory.stockdata success 不是 true"


def test_client_fetch_inventory_rejects_bad_since_and_product() -> None:
    transport = _Transport([])
    client = ei.EastmoneyInventoryClient(transport)

    with pytest.raises(SnapshotValidationError) as excinfo:
        client.fetch_inventory("RB", since="2026/12/01")
    assert excinfo.value.field == "eastmoney_inventory.since"
    assert excinfo.value.detail == "since 必须是 YYYY-MM-DD：'2026/12/01'"

    with pytest.raises(SnapshotValidationError) as excinfo:
        client.fetch_inventory("  ", since=SINCE)
    assert excinfo.value.field == "eastmoney_inventory.product"
    assert excinfo.value.detail == "品种代码不能为空"
    assert transport.calls == []


@pytest.mark.parametrize(
    "payload",
    [
        {"success": False, "result": {"data": []}},
        {"success": True, "result": {"data": "x"}},
    ],
)
def test_parse_inventory_rejects_bad_envelope(payload: dict[str, Any]) -> None:
    with pytest.raises(DataSourceError) as excinfo:
        ei.parse_inventory(payload)
    assert "eastmoney_inventory.stockdata" in str(excinfo.value)
