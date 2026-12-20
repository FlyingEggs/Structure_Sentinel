"""新浪财经-期货-成交持仓（龙虎榜席位）：取数 + 归一化 ``seats[]``（卡 9-23）。

口径（本机实测 2026-12-20）：

- 请求：``GET https://vip.stock.finance.sina.com.cn/q/view/vFutures_Positions_cjcc.php``
  ``?t_breed={合约}&t_date=YYYY-MM-DD``（合约是**具体月份**，如 ``RB2701``）；
- 页面是 **GBK HTML**（走 ``HttpTextTransport.get_text``，由 httpx 按响应头 charset 解码），含三张表：
  成交量 / 多单持仓 / 空单持仓，各 20 行 + 「合计」行；表头实测为
  ``名次 | 会员简称 | 成交量|多单持仓|空单持仓 | 比上交易增减``；
- **按表头列名定位**（不按列下标）；``合计`` 行跳过（不是会员）；
- 只公布**前 20 名**：聚合口径 = 前 20 名会员的合计变化，**不是全市场**；``top_share`` 恒 ``None``
  （不猜份额）；只在一侧出现的会员另一侧记 ``0.0``。

输出形状与 ``services.sources.eastmoney``（占位席位源）同形，便于后续接线直接替换：
``{"symbol": 合约, "trade_date": "YYYYMMDD", "seats": [{"name", "net_long_change", "net_short_change", "top_share"}]}``。
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Any

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.http import HttpTextTransport

WHERE = "sina_positions"
DEFAULT_URL = "https://vip.stock.finance.sina.com.cn/q/view/vFutures_Positions_cjcc.php"
HEADERS: dict[str, str] = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
    "Referer": "https://finance.sina.com.cn/futuremarket/",
}
TABLE_VOLUME = "成交量"
TABLE_LONG = "多单持仓"
TABLE_SHORT = "空单持仓"
SIDES: tuple[str, ...] = (TABLE_VOLUME, TABLE_LONG, TABLE_SHORT)
RANK_COLUMN = "名次"
MEMBER_COLUMN = "会员简称"
CHANGE_COLUMN = "比上交易增减"
TOTAL_LABEL = "合计"
CONTRACT_PATTERN = re.compile(r"^[A-Za-z]{1,2}\d{4}$")
DATE_PATTERN = re.compile(r"^\d{8}$")
YEAR_END = 4
MONTH_END = 6


@dataclass(frozen=True, slots=True)
class PositionRow:
    """表里的一行：名次 / 会员简称 / 持仓量（手） / 比上交易增减（手）。"""

    rank: int
    name: str
    lots: float
    change: float


@dataclass(frozen=True, slots=True)
class RankTable:
    """一张表（成交量 / 多单持仓 / 空单持仓）。"""

    side: str
    rows: tuple[PositionRow, ...]


class _TableCollector(HTMLParser):
    """把 HTML 里的 ``<table>`` 收成「行 → 单元格文本」；单元格内空白压平。"""

    def __init__(self) -> None:
        super().__init__()
        self.tables: list[list[list[str]]] = []
        self._open: list[list[list[str]]] = []
        self._row: list[str] | None = None
        self._cell: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "table":
            self._open.append([])
        elif tag == "tr" and self._open:
            self._row = []
        elif tag in {"td", "th"} and self._row is not None:
            self._cell = []

    def handle_endtag(self, tag: str) -> None:
        if tag in {"td", "th"} and self._cell is not None and self._row is not None:
            self._row.append(" ".join("".join(self._cell).split()))
            self._cell = None
        elif tag == "tr" and self._row is not None and self._open:
            if self._row:
                self._open[-1].append(self._row)
            self._row = None
        elif tag == "table" and self._open:
            self.tables.append(self._open.pop())

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)


def parse_tables(html: str) -> tuple[RankTable, ...]:
    """解析页面里的三张表（成交量 / 多单持仓 / 空单持仓）；缺表 / 重复 / 空表 → ``DataSourceError``。"""
    collector = _TableCollector()
    collector.feed(html)
    collector.close()
    found: dict[str, RankTable] = {}
    for rows in collector.tables:
        table = _to_rank_table(rows)
        if table is None:
            continue
        if table.side in found:
            raise DataSourceError(f"{WHERE}.tables 重复的表：{table.side}")
        found[table.side] = table
    missing = [side for side in SIDES if side not in found]
    if missing:
        raise DataSourceError(f"{WHERE}.tables 缺少表：{'、'.join(missing)}")
    return tuple(found[side] for side in SIDES)


def seats_from_tables(
    tables: Sequence[RankTable], *, contract: str, trade_date: str
) -> dict[str, Any]:
    """多单 / 空单两张表 → 统一 ``seats[]``（会员取并集，缺席一侧记 0.0，``top_share`` 恒 None）。"""
    by_side = {table.side: table for table in tables}
    longs = _changes(by_side.get(TABLE_LONG))
    shorts = _changes(by_side.get(TABLE_SHORT))
    names = sorted(set(longs) | set(shorts))
    if not names:
        raise DataSourceError(f"{WHERE}.seats 席位数据为空：{contract} {trade_date}")
    return {
        "symbol": contract,
        "trade_date": trade_date,
        "seats": [
            {
                "name": name,
                "net_long_change": longs.get(name, 0.0),
                "net_short_change": shorts.get(name, 0.0),
                "top_share": None,
            }
            for name in names
        ],
    }


def _changes(table: RankTable | None) -> dict[str, float]:
    """一张表 → ``{会员简称: 比上交易增减}``（同一会员出现两次时累加）。"""
    if table is None:
        return {}
    totals: dict[str, float] = {}
    for row in table.rows:
        totals[row.name] = totals.get(row.name, 0.0) + row.change
    return totals


def _to_rank_table(rows: Sequence[Sequence[str]]) -> RankTable | None:
    for index, cells in enumerate(rows):
        side = _side_of(cells)
        if side is None:
            continue
        return _rows_from(header=list(cells), body=rows[index + 1 :], side=side)
    return None


def _side_of(cells: Sequence[str]) -> str | None:
    if RANK_COLUMN not in cells or MEMBER_COLUMN not in cells:
        return None
    for side in SIDES:
        if side in cells:
            return side
    return None


def _rows_from(
    *, header: list[str], body: Sequence[Sequence[str]], side: str
) -> RankTable:
    columns = {
        "rank": header.index(RANK_COLUMN),
        "name": header.index(MEMBER_COLUMN),
        "lots": header.index(side),
        "change": header.index(CHANGE_COLUMN),
    }
    parsed: list[PositionRow] = []
    for offset, cells in enumerate(body):
        if not cells or cells[0] == TOTAL_LABEL:
            continue
        parsed.append(_position_row(cells, offset, side=side, columns=columns))
    if not parsed:
        raise DataSourceError(f"{WHERE}.tables 表 {side} 没有数据行")
    return RankTable(side=side, rows=tuple(parsed))


def _position_row(
    cells: Sequence[str], offset: int, *, side: str, columns: Mapping[str, int]
) -> PositionRow:
    where = f"{WHERE}.tables[{side}][{offset}]"
    if len(cells) <= max(columns.values()):
        raise DataSourceError(f"{where} 列数不足：{list(cells)!r}")
    return PositionRow(
        rank=_int(cells[columns["rank"]], f"{where}.rank"),
        name=_member(cells[columns["name"]], f"{where}.name"),
        lots=_number(cells[columns["lots"]], f"{where}.lots"),
        change=_number(cells[columns["change"]], f"{where}.change"),
    )


def _int(text: str, where: str) -> int:
    try:
        return int(text)
    except ValueError:
        raise DataSourceError(f"{where} 不是整数：{text!r}") from None


def _number(text: str, where: str) -> float:
    try:
        return float(text.replace(",", "").strip())
    except ValueError:
        raise DataSourceError(f"{where} 不是数字：{text!r}") from None


def _member(text: str, where: str) -> str:
    if not text.strip():
        raise DataSourceError(f"{where} 会员简称为空")
    return text.strip()


def _check_contract(contract: str) -> str:
    code = contract.strip()
    if CONTRACT_PATTERN.match(code) is None:
        raise SnapshotValidationError(
            f"{WHERE}.contract",
            f"合约代码必须是品种+4 位月份（如 RB2701）：{contract!r}",
        )
    return code.upper()


def _check_date(trade_date: str) -> str:
    day = trade_date.strip()
    if DATE_PATTERN.match(day) is None:
        raise SnapshotValidationError(
            f"{WHERE}.date", f"交易日必须是 YYYYMMDD：{trade_date!r}"
        )
    return day


class SinaPositionsClient:
    """新浪龙虎榜席位客户端（注入 ``HttpTextTransport``；一次调用只发一次请求，不缓存）。"""

    def __init__(self, transport: HttpTextTransport) -> None:
        self._transport = transport

    def fetch(self, contract: str, trade_date: str) -> dict[str, Any]:
        """取某合约某交易日的席位龙虎榜，返回统一 ``seats[]`` 形状。"""
        code = _check_contract(contract)
        day = _check_date(trade_date)
        html = self._transport.get_text(
            DEFAULT_URL,
            params={"t_breed": code, "t_date": _dashed(day)},
            headers=dict(HEADERS),
        )
        return seats_from_tables(parse_tables(html), contract=code, trade_date=day)


def _dashed(day: str) -> str:
    """``YYYYMMDD`` → ``YYYY-MM-DD``（新浪要带横线）。"""
    return f"{day[:YEAR_END]}-{day[YEAR_END:MONTH_END]}-{day[MONTH_END:]}"


__all__ = [
    "DEFAULT_URL",
    "HEADERS",
    "SIDES",
    "PositionRow",
    "RankTable",
    "SinaPositionsClient",
    "parse_tables",
    "seats_from_tables",
]
