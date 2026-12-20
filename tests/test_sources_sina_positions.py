"""卡 9-23：`services/sources/sina_positions.py` —— 新浪龙虎榜席位（离线 HTML 替身）。"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import pytest

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources import sina_positions as sp

CONTRACT = "RB2701"
TRADE_DATE = "20261218"
Row = tuple[int, str, object, object]
VOLUME_ROWS: tuple[Row, ...] = (
    (1, "东证期货", 9989, -8118),
    (2, "国泰君安", 9334, -3583),
)
LONG_ROWS: tuple[Row, ...] = (
    (1, "华泰期货", 36849, -1746),
    (2, "东证期货", 15254, -2569),
)
SHORT_ROWS: tuple[Row, ...] = (
    (1, "华泰期货", 31536, -2952),
    (3, "中信期货", 14086, -1415),
)


def _table(side: str, rows: Sequence[Row]) -> str:
    """按新浪真实表头拼一张表（带尾部「合计」行，只有两列）。"""
    body = "".join(
        f"<tr><td>{rank}</td><td> {name} </td><td>{lots}</td><td>{change}</td></tr>"
        for rank, name, lots, change in rows
    )
    total = sum(int(str(lots).replace(",", "")) for _, _, lots, _ in rows)
    return (
        "<table class='listT'><tr>"
        f"<th>名次</th><th>会员简称</th><th class='number'>{side}</th>"
        f"<th class='number'>比上交易增减</th></tr>{body}"
        f"<tr><td>合计</td><td>{total}</td></tr></table>"
    )


def _html(
    *, volume: str | None = None, long: str | None = None, short: str | None = None
) -> str:
    """整页 HTML：一张导航布局表 + 三张数据表（可分别注入替身）。"""
    return "".join(
        [
            "<html><body><table><tr><td>期货首页</td></tr></table>",
            _table(sp.TABLE_VOLUME, VOLUME_ROWS) if volume is None else volume,
            _table(sp.TABLE_LONG, LONG_ROWS) if long is None else long,
            _table(sp.TABLE_SHORT, SHORT_ROWS) if short is None else short,
            "</body></html>",
        ]
    )


class _Transport:
    """文本端口替身：返回固定 HTML；记录调用。"""

    def __init__(self, text: str) -> None:
        self._text = text
        self.calls: list[tuple[str, dict[str, str], dict[str, str]]] = []

    def get_text(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> str:
        self.calls.append((url, dict(params), dict(headers)))
        return self._text


# ------------------------------------------------------------------ parse_tables


def test_parse_tables_returns_three_sides_in_order() -> None:
    tables = sp.parse_tables(_html())

    assert [table.side for table in tables] == list(sp.SIDES)
    assert tables[0].rows[0] == sp.PositionRow(1, "东证期货", 9989.0, -8118.0)
    assert tables[1].rows[1] == sp.PositionRow(2, "东证期货", 15254.0, -2569.0)
    assert tables[2].rows == (
        sp.PositionRow(1, "华泰期货", 31536.0, -2952.0),
        sp.PositionRow(3, "中信期货", 14086.0, -1415.0),
    )


def test_parse_tables_skips_total_row_and_layout_tables() -> None:
    tables = sp.parse_tables(_html())

    assert [len(table.rows) for table in tables] == [2, 2, 2]
    assert all(row.name != sp.TOTAL_LABEL for table in tables for row in table.rows)


LOTS_WITH_COMMAS = 1234.0
CHANGE_WITH_COMMAS = 5678.0
SEAT_COUNT = 3


def test_parse_tables_numbers_with_commas() -> None:
    rows: tuple[Row, ...] = ((1, "东证期货", "1,234", "5,678"),)

    tables = sp.parse_tables(_html(volume=_table(sp.TABLE_VOLUME, rows)))

    assert tables[0].rows[0].lots == LOTS_WITH_COMMAS
    assert tables[0].rows[0].change == CHANGE_WITH_COMMAS


def test_parse_tables_missing_side() -> None:
    html = _table(sp.TABLE_VOLUME, VOLUME_ROWS) + _table(sp.TABLE_LONG, LONG_ROWS)

    with pytest.raises(DataSourceError) as excinfo:
        sp.parse_tables(html)
    assert str(excinfo.value) == "sina_positions.tables 缺少表：空单持仓"


def test_parse_tables_missing_two_sides_lists_both() -> None:
    html = _table(sp.TABLE_VOLUME, VOLUME_ROWS)

    with pytest.raises(DataSourceError) as excinfo:
        sp.parse_tables(html)
    assert str(excinfo.value) == "sina_positions.tables 缺少表：多单持仓、空单持仓"


def test_parse_tables_inline_tags_inside_cell_are_joined() -> None:
    """单元格内联标签（``<b>``）不能把内容截断（`handle_starttag` 的 `or` 变异会清空 cell）。"""
    rows: tuple[Row, ...] = ((1, "华<b>泰</b>期货", 100, -10),)

    tables = sp.parse_tables(_html(volume=_table(sp.TABLE_VOLUME, rows)))

    assert tables[0].rows[0].name == "华泰期货"


def test_parse_tables_collapses_inner_whitespace() -> None:
    rows: tuple[Row, ...] = ((1, "甲  乙", 100, -10),)

    tables = sp.parse_tables(_html(volume=_table(sp.TABLE_VOLUME, rows)))

    assert tables[0].rows[0].name == "甲 乙"


def test_parse_tables_skips_non_header_rows_before_header() -> None:
    """表首行不是表头（如说明行）时，要继续往下找表头（`continue` 不是 `break`）。"""
    table = (
        "<table><tr><td>说明</td></tr>"
        "<tr><th>名次</th><th>会员简称</th><th class='number'>多单持仓</th>"
        "<th class='number'>比上交易增减</th></tr>"
        "<tr><td>1</td><td>华泰期货</td><td>10</td><td>-1</td></tr></table>"
    )

    tables = sp.parse_tables(_html(long=table))

    assert tables[1].rows == (sp.PositionRow(1, "华泰期货", 10.0, -1.0),)


def test_parse_tables_keeps_member_rows_after_total_row() -> None:
    """`合计` 行必须跳过而不是终止解析（`continue` 不是 `break`）。"""
    table = (
        "<table><tr><th>名次</th><th>会员简称</th><th class='number'>多单持仓</th>"
        "<th class='number'>比上交易增减</th></tr>"
        "<tr><td>1</td><td>华泰期货</td><td>10</td><td>-1</td></tr>"
        "<tr><td>合计</td><td>10</td></tr>"
        "<tr><td>2</td><td>东证期货</td><td>5</td><td>-2</td></tr></table>"
    )

    tables = sp.parse_tables(_html(long=table))

    assert [row.name for row in tables[1].rows] == ["华泰期货", "东证期货"]


def test_parse_tables_tolerates_stray_markup() -> None:
    """页面里的孤立文本 / 孤立 `<td>` / 多余 `</table>` / 缺 `会员简称` 的表都要被忽略。"""
    noise = (
        "乱文本<td>孤立</td></table>"
        "<table><tr><td>名次</td><td class='number'>成交量</td></tr></table>"
    )

    tables = sp.parse_tables(noise + _html())

    assert [table.side for table in tables] == list(sp.SIDES)


def test_parse_tables_tolerates_double_close_and_cell_after_row() -> None:
    """多余的 `</td>`、行尾之外的 `<td>`、单元格之间的空白都不能破坏解析。"""
    table = (
        "<table>\n<tr>\n<th>名次</th>\n<th>会员简称</th>\n"
        "<th class='number'>多单持仓</th>\n<th class='number'>比上交易增减</th>\n</tr>\n"
        "<tr>\n<td>1</td>\n<td>华泰期货</td>\n<td>10</td>\n<td>-1</td>\n</td>\n</tr>\n"
        "<td>行外</td>\n</table>"
    )

    tables = sp.parse_tables(_html(long=table))

    assert tables[1].rows == (sp.PositionRow(1, "华泰期货", 10.0, -1.0),)


def test_parse_tables_duplicate_side() -> None:
    html = _table(sp.TABLE_VOLUME, VOLUME_ROWS) + _table(sp.TABLE_LONG, LONG_ROWS)
    html += _table(sp.TABLE_SHORT, SHORT_ROWS) + _table(sp.TABLE_SHORT, SHORT_ROWS)

    with pytest.raises(DataSourceError) as excinfo:
        sp.parse_tables(html)
    assert "重复的表：空单持仓" in str(excinfo.value)


def test_parse_tables_empty_body() -> None:
    empty = (
        "<table><tr><th>名次</th><th>会员简称</th><th class='number'>多单持仓</th>"
        "<th class='number'>比上交易增减</th></tr><tr><td>合计</td><td>0</td></tr></table>"
    )

    with pytest.raises(DataSourceError) as excinfo:
        sp.parse_tables(_html(long=empty))
    assert "没有数据行" in str(excinfo.value)


@pytest.mark.parametrize(
    ("row", "fragment"),
    [
        ("<tr><td>1</td><td>甲</td><td>10</td></tr>", "列数不足"),
        ("<tr><td>x</td><td>甲</td><td>10</td><td>1</td></tr>", "不是整数"),
        ("<tr><td>1</td><td> </td><td>10</td><td>1</td></tr>", "会员简称为空"),
        ("<tr><td>1</td><td>甲</td><td>abc</td><td>1</td></tr>", "不是数字"),
        ("<tr><td>1</td><td>甲</td><td>10</td><td>abc</td></tr>", "不是数字"),
    ],
)
def test_parse_tables_bad_rows_report_where(row: str, fragment: str) -> None:
    broken = (
        "<table><tr><th>名次</th><th>会员简称</th><th class='number'>多单持仓</th>"
        f"<th class='number'>比上交易增减</th></tr>{row}</table>"
    )

    with pytest.raises(DataSourceError) as excinfo:
        sp.parse_tables(_html(long=broken))
    message = str(excinfo.value)
    assert fragment in message
    assert "sina_positions.tables[多单持仓][0]" in message


# -------------------------------------------------------------- seats_from_tables


def test_seats_from_tables_union_and_zero_fill() -> None:
    result = sp.seats_from_tables(
        sp.parse_tables(_html()), contract=CONTRACT, trade_date=TRADE_DATE
    )

    assert result["symbol"] == CONTRACT
    assert result["trade_date"] == TRADE_DATE
    assert result["seats"] == [
        {
            "name": "东证期货",
            "net_long_change": -2569.0,
            "net_short_change": 0.0,
            "top_share": None,
        },
        {
            "name": "中信期货",
            "net_long_change": 0.0,
            "net_short_change": -1415.0,
            "top_share": None,
        },
        {
            "name": "华泰期货",
            "net_long_change": -1746.0,
            "net_short_change": -2952.0,
            "top_share": None,
        },
    ]


def test_seats_from_tables_sums_duplicate_member_rows() -> None:
    rows = (
        sp.PositionRow(1, "华泰期货", 100.0, -10.0),
        sp.PositionRow(2, "华泰期货", 90.0, -5.0),
    )
    long_table = sp.RankTable(side=sp.TABLE_LONG, rows=rows)

    result = sp.seats_from_tables(
        (long_table,), contract=CONTRACT, trade_date=TRADE_DATE
    )

    assert result["seats"] == [
        {
            "name": "华泰期货",
            "net_long_change": -15.0,
            "net_short_change": 0.0,
            "top_share": None,
        }
    ]


def test_seats_from_tables_without_any_seats() -> None:
    with pytest.raises(DataSourceError) as excinfo:
        sp.seats_from_tables((), contract=CONTRACT, trade_date=TRADE_DATE)
    assert "席位数据为空" in str(excinfo.value)


# ------------------------------------------------------------------------ client


def test_client_fetch_pins_url_params_headers() -> None:
    transport = _Transport(_html())

    result = sp.SinaPositionsClient(transport).fetch("rb2701", TRADE_DATE)

    url, params, headers = transport.calls[0]
    assert url == sp.DEFAULT_URL
    assert params == {"t_breed": CONTRACT, "t_date": "2026-12-18"}
    assert headers == sp.HEADERS
    assert result["symbol"] == CONTRACT
    assert result["trade_date"] == TRADE_DATE
    assert len(result["seats"]) == SEAT_COUNT


@pytest.mark.parametrize("bad", ["RB", "RB2705X", "2701", "", "  "])
def test_client_rejects_bad_contract(bad: str) -> None:
    transport = _Transport(_html())

    with pytest.raises(SnapshotValidationError) as excinfo:
        sp.SinaPositionsClient(transport).fetch(bad, TRADE_DATE)
    assert excinfo.value.field == "sina_positions.contract"
    assert excinfo.value.detail == (
        f"合约代码必须是品种+4 位月份（如 RB2701）：{bad!r}"
    )
    assert transport.calls == []


@pytest.mark.parametrize("bad", ["2026-12-18", "2026121", "202612181", "", "abcdefgh"])
def test_client_rejects_bad_date(bad: str) -> None:
    transport = _Transport(_html())

    with pytest.raises(SnapshotValidationError) as excinfo:
        sp.SinaPositionsClient(transport).fetch(CONTRACT, bad)
    assert excinfo.value.field == "sina_positions.date"
    assert excinfo.value.detail == f"交易日必须是 YYYYMMDD：{bad!r}"
    assert transport.calls == []
