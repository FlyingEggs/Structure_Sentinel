"""卡 9-23：`services/sources/shfe.py` —— 上期所持仓排名（离线 JSON 替身）。"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import pytest

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.sources import DataSourceError, shfe

CONTRACT = "RB2701"
TRADE_DATE = "20261218"
SEAT_COUNT = 4


def _row(**overrides: object) -> dict[str, object]:
    row: dict[str, object] = {
        "INSTRUMENTID": "rb2701",
        "RANK": 1,
        "PARTICIPANTABBR1": "东证期货",
        "PARTICIPANTABBR2": "华泰期货",
        "PARTICIPANTABBR3": "国泰君安",
        "CJ1": 100,
        "CJ1_CHG": 1,
        "CJ2": 200,
        "CJ2_CHG": -1746,
        "CJ3": 300,
        "CJ3_CHG": -2952,
    }
    row.update(overrides)
    return row


CLASS_MEMBER = "期货公司会员/境外特殊经纪参与者"
CURSOR: tuple[dict[str, object], ...] = (
    _row(RANK=-1, PARTICIPANTABBR1=CLASS_MEMBER, PARTICIPANTABBR2=CLASS_MEMBER),
    _row(RANK=0, PARTICIPANTABBR1=CLASS_MEMBER, PARTICIPANTABBR3=CLASS_MEMBER),
    _row(RANK=1),
    _row(
        RANK=2,
        PARTICIPANTABBR2="东证期货",
        CJ2_CHG=-2569,
        PARTICIPANTABBR3="中信期货",
        CJ3_CHG=-1415,
    ),
    _row(INSTRUMENTID="rball", RANK=1),
    _row(RANK=999, PARTICIPANTABBR1="", PARTICIPANTABBR2="", PARTICIPANTABBR3=""),
)
PAYLOAD: dict[str, Any] = {"o_msg": "查询成功", "o_cursor": list(CURSOR)}


class _Transport:
    """JSON 端口替身：返回固定 payload；记录调用。"""

    def __init__(self, payload: Mapping[str, Any]) -> None:
        self._payload = payload
        self.calls: list[tuple[str, dict[str, str], dict[str, str]]] = []

    def get_json(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Mapping[str, Any]:
        self.calls.append((url, dict(params), dict(headers)))
        return self._payload


# -------------------------------------------------------------------- parse_rank


def test_parse_rank_filters_contract_and_skips_summary_rows() -> None:
    rows = shfe.parse_rank(PAYLOAD, contract=CONTRACT)

    assert [row.rank for row in rows] == [1, 2]
    assert rows[0] == shfe.RankRow(
        rank=1,
        instrument="rb2701",
        long_member="华泰期货",
        long_change=-1746.0,
        short_member="国泰君安",
        short_change=-2952.0,
    )
    assert rows[1].long_member == "东证期货"
    assert rows[1].short_member == "中信期货"


@pytest.mark.parametrize("cursor", [{}, "x", None, 3])
def test_parse_rank_requires_cursor_list(cursor: object) -> None:
    with pytest.raises(DataSourceError) as excinfo:
        shfe.parse_rank({"o_cursor": cursor}, contract=CONTRACT)
    assert "o_cursor 必须是数组" in str(excinfo.value)


@pytest.mark.parametrize("item", [[], "row", 3, None])
def test_parse_rank_row_must_be_mapping(item: object) -> None:
    with pytest.raises(DataSourceError) as excinfo:
        shfe.parse_rank({"o_cursor": [item]}, contract=CONTRACT)
    assert "shfe.rank[0] 必须是 JSON 对象" in str(excinfo.value)


@pytest.mark.parametrize("bad", ["", "  ", 5, None])
def test_parse_rank_requires_instrument(bad: object) -> None:
    with pytest.raises(DataSourceError) as excinfo:
        shfe.parse_rank({"o_cursor": [_row(INSTRUMENTID=bad)]}, contract=CONTRACT)
    assert "shfe.rank[0].INSTRUMENTID" in str(excinfo.value)


@pytest.mark.parametrize("bad", [True, 1.5, "1", None])
def test_parse_rank_requires_int_rank(bad: object) -> None:
    with pytest.raises(DataSourceError) as excinfo:
        shfe.parse_rank({"o_cursor": [_row(RANK=bad)]}, contract=CONTRACT)
    assert "shfe.rank[0].RANK" in str(excinfo.value)


@pytest.mark.parametrize("key", ["PARTICIPANTABBR2", "PARTICIPANTABBR3"])
def test_parse_rank_requires_string_members(key: str) -> None:
    with pytest.raises(DataSourceError) as excinfo:
        shfe.parse_rank({"o_cursor": [_row(**{key: 5})]}, contract=CONTRACT)
    assert f"shfe.rank[0].{key}" in str(excinfo.value)


@pytest.mark.parametrize("key", ["CJ2_CHG", "CJ3_CHG"])
@pytest.mark.parametrize("bad", ["abc", True, None, [1]])
def test_parse_rank_requires_numeric_change(key: str, bad: object) -> None:
    with pytest.raises(DataSourceError) as excinfo:
        shfe.parse_rank({"o_cursor": [_row(**{key: bad})]}, contract=CONTRACT)
    assert f"shfe.rank[0].{key}" in str(excinfo.value)


@pytest.mark.parametrize(
    "overrides",
    [
        {"PARTICIPANTABBR2": ""},
        {"PARTICIPANTABBR3": ""},
        {"PARTICIPANTABBR2": None},
        {"PARTICIPANTABBR3": None},
    ],
)
def test_parse_rank_skips_rows_with_missing_member(
    overrides: dict[str, object],
) -> None:
    """任意一侧会员简称为空（含缺键 / 空白）都算汇总行 → 跳过；只剩它时判「数据为空」。"""
    payload = {"o_cursor": [_row(**overrides)]}

    with pytest.raises(DataSourceError) as excinfo:
        shfe.parse_rank(payload, contract=CONTRACT)
    assert "席位数据为空" in str(excinfo.value)


def test_parse_rank_without_matching_contract_is_error() -> None:
    with pytest.raises(DataSourceError) as excinfo:
        shfe.parse_rank(PAYLOAD, contract="RB2705")
    assert "席位数据为空：RB2705" in str(excinfo.value)


# ---------------------------------------------------------------- seats_from_rows


def test_seats_from_rows_union_and_zero_fill() -> None:
    rows = shfe.parse_rank(PAYLOAD, contract=CONTRACT)

    result = shfe.seats_from_rows(rows, contract=CONTRACT, trade_date=TRADE_DATE)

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
            "net_short_change": 0.0,
            "top_share": None,
        },
        {
            "name": "国泰君安",
            "net_long_change": 0.0,
            "net_short_change": -2952.0,
            "top_share": None,
        },
    ]


def test_seats_from_rows_without_rows() -> None:
    with pytest.raises(DataSourceError) as excinfo:
        shfe.seats_from_rows((), contract=CONTRACT, trade_date=TRADE_DATE)
    assert "席位数据为空" in str(excinfo.value)


def test_seats_from_rows_sums_duplicate_members() -> None:
    rows = (
        shfe.RankRow(1, "rb2701", "华泰期货", -10.0, "国泰君安", -5.0),
        shfe.RankRow(2, "rb2701", "华泰期货", -3.0, "国泰君安", -2.0),
    )

    result = shfe.seats_from_rows(rows, contract=CONTRACT, trade_date=TRADE_DATE)

    assert result["seats"] == [
        {
            "name": "华泰期货",
            "net_long_change": -13.0,
            "net_short_change": 0.0,
            "top_share": None,
        },
        {
            "name": "国泰君安",
            "net_long_change": 0.0,
            "net_short_change": -7.0,
            "top_share": None,
        },
    ]


# ------------------------------------------------------------------------ client


def test_client_fetch_pins_url_headers() -> None:
    transport = _Transport(PAYLOAD)

    result = shfe.ShfeClient(transport).fetch_rank("rb2701", TRADE_DATE)

    url, params, headers = transport.calls[0]
    assert url == (
        "https://www.shfe.com.cn/data/tradedata/future/dailydata/pm20261218.dat"
    )
    assert params == {}
    assert headers == shfe.HEADERS
    assert result["symbol"] == CONTRACT
    assert result["trade_date"] == TRADE_DATE
    assert len(result["seats"]) == SEAT_COUNT


@pytest.mark.parametrize("bad", ["RB", "RB2705X", "2701", "", "  "])
def test_client_rejects_bad_contract(bad: str) -> None:
    transport = _Transport(PAYLOAD)

    with pytest.raises(SnapshotValidationError) as excinfo:
        shfe.ShfeClient(transport).fetch_rank(bad, TRADE_DATE)
    assert excinfo.value.field == "shfe.contract"
    assert excinfo.value.detail == (
        f"合约代码必须是品种+4 位月份（如 RB2701）：{bad!r}"
    )
    assert transport.calls == []


@pytest.mark.parametrize("bad", ["2026-12-18", "2026121", "abcdefgh", ""])
def test_client_rejects_bad_date(bad: str) -> None:
    transport = _Transport(PAYLOAD)

    with pytest.raises(SnapshotValidationError) as excinfo:
        shfe.ShfeClient(transport).fetch_rank(CONTRACT, bad)
    assert excinfo.value.field == "shfe.date"
    assert excinfo.value.detail == f"交易日必须是 YYYYMMDD：{bad!r}"
    assert transport.calls == []
