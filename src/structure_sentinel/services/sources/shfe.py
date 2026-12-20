"""上海期货交易所-会员成交及持仓排名（卡 9-23）。

口径（本机实测 2026-12-20）：

- ``GET https://www.shfe.com.cn/data/tradedata/future/dailydata/pm{YYYYMMDD}.dat``（头用老式 ``MSIE 5.5`` UA）；
- 响应 JSON：``{"o_msg": "查询成功", "o_cursor": [...]}``；
- 每行：``INSTRUMENTID``（**实测小写**，如 ``rb2701``；品种合计是 ``rball``）、``RANK``、
  ``PARTICIPANTABBR1/2/3``（成交量 / 持买单量 / 持卖单量的会员简称）、``CJ1/CJ2/CJ3``（量）、
  ``CJ1_CHG/CJ2_CHG/CJ3_CHG``（增减）；
- ``CJ2/CJ2_CHG`` = 持买单量 / 增减、``CJ3/CJ3_CHG`` = 持卖单量 / 增减；
- **只取 ``INSTRUMENTID`` 大小写不敏感等于 ``contract`` 的行**；
- **跳过两类汇总行**：``RANK <= 0``（会员类别合计行：``PARTICIPANTABBR`` 是「期货公司会员/…」类别名），
  以及**会员简称为空**的行（实测 ``rb2701`` 的合计行 ``RANK=999``、``PARTICIPANTABBR1..3`` 全空）；
- 输出与 ``sina_positions`` 同形：``{"symbol", "trade_date", "seats": [{"name", "net_long_change",
  "net_short_change", "top_share"}]}``（前 20 名合计变化，不是全市场；``top_share`` 恒 ``None``）。
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.http import HttpTransport

WHERE = "shfe"
RANK_URL = "https://www.shfe.com.cn/data/tradedata/future/dailydata/pm{date}.dat"
HEADERS: dict[str, str] = {
    "User-Agent": "Mozilla/4.0 (compatible; MSIE 5.5; Windows NT)",
}
CURSOR_KEY = "o_cursor"
INSTRUMENT_KEY = "INSTRUMENTID"
RANK_KEY = "RANK"
LONG_MEMBER_KEY = "PARTICIPANTABBR2"
SHORT_MEMBER_KEY = "PARTICIPANTABBR3"
LONG_CHANGE_KEY = "CJ2_CHG"
SHORT_CHANGE_KEY = "CJ3_CHG"
CONTRACT_PATTERN = re.compile(r"^[A-Za-z]{1,2}\d{4}$")
DATE_PATTERN = re.compile(r"^\d{8}$")


@dataclass(frozen=True, slots=True)
class RankRow:
    """一条排名行（同一 RANK 上，成交量 / 买单量 / 卖单量是三个不同会员）。"""

    rank: int
    instrument: str
    long_member: str
    long_change: float
    short_member: str
    short_change: float


def parse_rank(payload: Mapping[str, Any], *, contract: str) -> tuple[RankRow, ...]:
    """``o_cursor`` → 该合约的会员持仓变化行（跳过汇总行；0 行 → ``DataSourceError``）。"""
    cursor = payload.get(CURSOR_KEY)
    if not isinstance(cursor, list):
        raise DataSourceError(f"{WHERE}.rank o_cursor 必须是数组")
    code = contract.strip().upper()
    rows: list[RankRow] = []
    for index, item in enumerate(cursor):
        row = _row(item, index)
        if row is not None and row.instrument.upper() == code:
            rows.append(row)
    if not rows:
        raise DataSourceError(f"{WHERE}.rank 席位数据为空：{code}")
    return tuple(rows)


def seats_from_rows(
    rows: Sequence[RankRow], *, contract: str, trade_date: str
) -> dict[str, Any]:
    """行列表 → 统一 ``seats[]``（会员取并集，缺席一侧记 0.0，``top_share`` 恒 None）。"""
    longs: dict[str, float] = {}
    shorts: dict[str, float] = {}
    for row in rows:
        longs[row.long_member] = longs.get(row.long_member, 0.0) + row.long_change
        shorts[row.short_member] = shorts.get(row.short_member, 0.0) + row.short_change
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


def _row(item: object, index: int) -> RankRow | None:
    """单行解析；汇总行（``RANK <= 0`` 或会员简称为空）返回 ``None`` 表示跳过。"""
    where = f"{WHERE}.rank[{index}]"
    if not isinstance(item, Mapping):
        raise DataSourceError(f"{where} 必须是 JSON 对象")
    instrument = item.get(INSTRUMENT_KEY)
    if not isinstance(instrument, str) or not instrument.strip():
        raise DataSourceError(f"{where}.{INSTRUMENT_KEY} 必须是非空字符串")
    rank = _int(item.get(RANK_KEY), f"{where}.{RANK_KEY}")
    long_member = _text(item.get(LONG_MEMBER_KEY), f"{where}.{LONG_MEMBER_KEY}")
    short_member = _text(item.get(SHORT_MEMBER_KEY), f"{where}.{SHORT_MEMBER_KEY}")
    if rank <= 0 or not long_member or not short_member:
        return None
    return RankRow(
        rank=rank,
        instrument=instrument.strip(),
        long_member=long_member,
        long_change=_number(item.get(LONG_CHANGE_KEY), f"{where}.{LONG_CHANGE_KEY}"),
        short_member=short_member,
        short_change=_number(item.get(SHORT_CHANGE_KEY), f"{where}.{SHORT_CHANGE_KEY}"),
    )


def _text(value: object, where: str) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise DataSourceError(f"{where} 必须是字符串")
    return value.strip()


def _int(value: object, where: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise DataSourceError(f"{where} 必须是整数：{value!r}")
    return value


def _number(value: object, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise DataSourceError(f"{where} 必须是数字：{value!r}")
    return float(value)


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


class ShfeClient:
    """上期所持仓排名客户端（注入 ``HttpTransport``；一次调用只发一次请求，不缓存）。"""

    def __init__(self, transport: HttpTransport) -> None:
        self._transport = transport

    def fetch_rank(self, contract: str, trade_date: str) -> dict[str, Any]:
        """取某合约某交易日的持仓排名，返回统一 ``seats[]`` 形状。"""
        code = _check_contract(contract)
        day = _check_date(trade_date)
        payload = self._transport.get_json(
            RANK_URL.format(date=day), params={}, headers=dict(HEADERS)
        )
        return seats_from_rows(
            parse_rank(payload, contract=code), contract=code, trade_date=day
        )


__all__ = [
    "HEADERS",
    "RANK_URL",
    "RankRow",
    "ShfeClient",
    "parse_rank",
    "seats_from_rows",
]
