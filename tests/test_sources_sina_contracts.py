"""卡 9-24：`services/sources/sina_contracts.py` —— 新浪 node 映射 + 全合约报价（离线替身）。"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import pytest

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources import sina_contracts as sc

MARKS_JS = (
    "ARRFUTURESNODES = {\n"
    "    czce : ['郑州商品交易所', ['PTA', 'pta_qh', '16'], ['玻璃', 'bl_qh', '17']],\n"
    "    shfe : ['上海期货交易所', ['螺纹钢', 'lwg_qh', '21'], "
    "['黄金', 'hj_qh', '19', 'futures.fu_dig2']],\n"
    "    // bohai : ['渤海商品交易所', ['现货', 'bohai_qh', '20', 'futuresgoods', 10]]\n"
    "}\n"
)
MARKS_GBK = MARKS_JS.encode("gbk")
MARKS_UTF8 = MARKS_JS.encode("utf-8")
QUOTE_ROW: dict[str, object] = {
    "symbol": "RB2705",
    "exchange": "shfe",
    "name": "螺纹钢2705",
    "trade": "2943.00",
    "settlement": "0.00",
    "presettlement": "2959.000",
    "open": "2947.00",
    "high": "2957.00",
    "low": "2937.00",
    "close": "0.00",
    "volume": "314468",
    "position": "1886832",
    "ticktime": "23:00:00",
    "tradedate": "2026-12-21",
}


MARK_COUNT = 4


def _row(**overrides: object) -> dict[str, object]:
    row = dict(QUOTE_ROW)
    row.update(overrides)
    return row


class _Transport:
    """同时实现「字节」与「JSON 值」两个端口的替身；记录调用。"""

    def __init__(self, *, marks: bytes, value: object) -> None:
        self._marks = marks
        self._value = value
        self.bytes_calls: list[tuple[str, dict[str, str], dict[str, str]]] = []
        self.value_calls: list[tuple[str, dict[str, str], dict[str, str]]] = []

    def get_bytes(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> bytes:
        self.bytes_calls.append((url, dict(params), dict(headers)))
        return self._marks

    def get_json_value(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Any:
        self.value_calls.append((url, dict(params), dict(headers)))
        return self._value


# -------------------------------------------------------------------- parse_marks


def test_parse_marks_extracts_name_mark_pairs() -> None:
    marks = sc.parse_marks(MARKS_JS)

    assert [(item.name, item.mark) for item in marks] == [
        ("PTA", "pta_qh"),
        ("玻璃", "bl_qh"),
        ("螺纹钢", "lwg_qh"),
        ("黄金", "hj_qh"),
    ]


def test_parse_marks_skips_commented_lines() -> None:
    names = [item.name for item in sc.parse_marks(MARKS_JS)]

    assert "现货" not in names


def test_parse_marks_keeps_parsing_after_commented_line() -> None:
    """注释行只跳过它自己：后面还有品种时不能被中断（`continue` 写成 `break` 会吃掉整段）。"""
    js = (
        "ARRFUTURESNODES = {\n"
        "    // czce : ['郑州商品交易所', ['PTA', 'pta_qh', '16']],\n"
        "    shfe : ['上海期货交易所', ['螺纹钢', 'lwg_qh', '21']],\n"
        "}\n"
    )

    assert [item.name for item in sc.parse_marks(js)] == ["螺纹钢"]


@pytest.mark.parametrize("js", ["", "ARRFUTURESNODES = {}", "no triples here"])
def test_parse_marks_without_triples_is_error(js: str) -> None:
    with pytest.raises(DataSourceError) as excinfo:
        sc.parse_marks(js)
    assert "sina_contracts.marks" in str(excinfo.value)


# ---------------------------------------------------------------- parse_contracts


def test_parse_contracts_maps_string_numbers_to_float() -> None:
    (quote,) = sc.parse_contracts([QUOTE_ROW])

    assert quote == sc.ContractQuote(
        symbol="RB2705",
        name="螺纹钢2705",
        exchange="shfe",
        trade=2943.0,
        high=2957.0,
        low=2937.0,
        position=1886832.0,
        volume=314468.0,
        trade_date="2026-12-21",
    )


def test_parse_contracts_accepts_zero_position() -> None:
    (quote,) = sc.parse_contracts([_row(position="0", volume=0)])

    assert quote.position == 0.0
    assert quote.volume == 0.0


@pytest.mark.parametrize("payload", [{}, "x", None, 3])
def test_parse_contracts_requires_array(payload: object) -> None:
    with pytest.raises(DataSourceError) as excinfo:
        sc.parse_contracts(payload)
    assert "顶层必须是数组" in str(excinfo.value)


def test_parse_contracts_empty_array_is_error() -> None:
    with pytest.raises(DataSourceError) as excinfo:
        sc.parse_contracts([])
    assert "全合约为空" in str(excinfo.value)


@pytest.mark.parametrize("item", [[], "row", 3, None])
def test_parse_contracts_row_must_be_mapping(item: object) -> None:
    with pytest.raises(DataSourceError) as excinfo:
        sc.parse_contracts([item])
    assert "sina_contracts.contracts[0] 必须是 JSON 对象" in str(excinfo.value)


@pytest.mark.parametrize("bad", ["RB27051", "123", "", "  ", "RB-01", 5, None])
def test_parse_contracts_rejects_bad_symbol(bad: object) -> None:
    with pytest.raises(DataSourceError) as excinfo:
        sc.parse_contracts([_row(symbol=bad)])
    assert "sina_contracts.contracts[0].symbol" in str(excinfo.value)


@pytest.mark.parametrize("key", ["name", "exchange", "tradedate"])
@pytest.mark.parametrize("bad", ["", "  ", 5, None])
def test_parse_contracts_requires_text_fields(key: str, bad: object) -> None:
    with pytest.raises(DataSourceError) as excinfo:
        sc.parse_contracts([_row(**{key: bad})])
    assert f"sina_contracts.contracts[0].{key}" in str(excinfo.value)


@pytest.mark.parametrize("key", ["trade", "high", "low", "position", "volume"])
@pytest.mark.parametrize("bad", ["abc", True, None, [1]])
def test_parse_contracts_requires_numeric_fields(key: str, bad: object) -> None:
    with pytest.raises(DataSourceError) as excinfo:
        sc.parse_contracts([_row(**{key: bad})])
    assert f"sina_contracts.contracts[0].{key}" in str(excinfo.value)


# ------------------------------------------------------------------------ client


def test_client_fetch_marks_pins_url_headers() -> None:
    transport = _Transport(marks=MARKS_GBK, value=[])

    marks = sc.SinaContractsClient(transport).fetch_marks()

    assert len(marks) == MARK_COUNT
    assert transport.bytes_calls == [(sc.MARKS_URL, {}, sc.HEADERS)]


def test_client_fetch_marks_decodes_utf8_as_well() -> None:
    transport = _Transport(marks=MARKS_UTF8, value=[])

    marks = sc.SinaContractsClient(transport).fetch_marks()

    assert [item.mark for item in marks] == ["pta_qh", "bl_qh", "lwg_qh", "hj_qh"]


def test_client_fetch_marks_replaces_undecodable_bytes() -> None:
    """GBK 解不了的字节用 U+FFFD 兜底（`errors="replace"`），不能让整次解析崩掉。"""
    transport = _Transport(marks=MARKS_GBK + b"\xff\xfe", value=[])

    marks = sc.SinaContractsClient(transport).fetch_marks()

    assert len(marks) == MARK_COUNT


def test_client_mark_for_returns_matching_mark() -> None:
    transport = _Transport(marks=MARKS_GBK, value=[])

    assert sc.SinaContractsClient(transport).mark_for(" 螺纹钢 ") == "lwg_qh"


def test_client_mark_for_unknown_raises() -> None:
    transport = _Transport(marks=MARKS_GBK, value=[])

    with pytest.raises(DataSourceError) as excinfo:
        sc.SinaContractsClient(transport).mark_for("不存在")
    assert "找不到品种" in str(excinfo.value)


def test_client_mark_for_blank_name_is_validation_error() -> None:
    transport = _Transport(marks=MARKS_GBK, value=[])

    with pytest.raises(SnapshotValidationError) as excinfo:
        sc.SinaContractsClient(transport).mark_for("  ")
    assert excinfo.value.field == "sina_contracts.name"
    assert excinfo.value.detail == "品种名不能为空"
    assert transport.bytes_calls == []


def test_client_fetch_contracts_pins_url_params_headers() -> None:
    transport = _Transport(marks=MARKS_GBK, value=[QUOTE_ROW])

    quotes = sc.SinaContractsClient(transport).fetch_contracts(" lwg_qh ")

    url, params, headers = transport.value_calls[0]
    assert url == sc.CONTRACTS_URL
    assert params == {
        "page": "1",
        "sort": "position",
        "asc": "0",
        "base": "futures",
        "node": "lwg_qh",
    }
    assert headers == sc.HEADERS
    assert quotes[0].symbol == "RB2705"


def test_client_fetch_contracts_blank_mark_is_validation_error() -> None:
    transport = _Transport(marks=MARKS_GBK, value=[QUOTE_ROW])

    with pytest.raises(SnapshotValidationError) as excinfo:
        sc.SinaContractsClient(transport).fetch_contracts("   ")
    assert excinfo.value.field == "sina_contracts.mark"
    assert excinfo.value.detail == "mark 不能为空"
    assert transport.value_calls == []
