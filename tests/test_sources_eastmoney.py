"""卡 9-43：`services.sources.eastmoney` —— 席位两跳（新浪全合约 → 主力合约 → 持仓页）。"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import pytest

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.eastmoney import (
    DATE_FALLBACK_DAYS,
    SYMBOL_MARKS,
    EastmoneyClient,
    _main_contract,
    compact_date,
    shift_date,
)
from structure_sentinel.services.sources.sina_contracts import ContractQuote

TRADE_DATE = "2026-12-23"
COMPACT_DATE = "20261223"
PREVIOUS_DAY = "20261222"
PREVIOUS_DAY_DASHED = "2026-12-22"
EXPECTED_MARKS = 19
FALLBACK_QUERIES = 2


def _quote(symbol: str, position: float) -> ContractQuote:
    return ContractQuote(
        symbol=symbol,
        name=symbol,
        exchange="shfe",
        trade=1.0,
        high=1.0,
        low=1.0,
        position=position,
        volume=1.0,
        trade_date=TRADE_DATE,
    )


def _table(side: str, change: int) -> str:
    return (
        "<table><tr><th>名次</th><th>会员简称</th>"
        f"<th class='number'>{side}</th><th class='number'>比上交易增减</th></tr>"
        f"<tr><td>1</td><td> 华泰期货 </td><td>10000</td><td>{change}</td></tr></table>"
    )


SEATS_HTML = (
    "<html><body>"
    + _table("成交量", -8118)
    + _table("多单持仓", 16000)
    + _table("空单持仓", 8000)
    + "</body></html>"
)


class _Transport:
    """合约数组（`get_json_value`）+ 持仓页（`get_text`，按日期分派）。"""

    def __init__(self, *, empty_dates: tuple[str, ...] = ()) -> None:
        # `sina_positions` 传 `t_date=YYYY-MM-DD`；比较前统一去横线
        self._empty_dates = {day.replace("-", "") for day in empty_dates}
        self.text_dates: list[str] = []

    def get_json(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Mapping[str, Any]:
        """只为满足 `HttpTransport` 协议（本模块不再用 `get_json`）。"""
        return {"data": {}}

    def get_json_value(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Any:
        return [
            {
                "symbol": "RB0",
                "name": "螺纹钢连续",
                "exchange": "shfe",
                "trade": "3450.000",
                "high": "3520.000",
                "low": "3380.000",
                "position": "9999999",
                "volume": "1",
                "tradedate": TRADE_DATE,
            },
            {
                "symbol": "RB2605",
                "name": "螺纹钢2605",
                "exchange": "shfe",
                "trade": "3450.000",
                "high": "3520.000",
                "low": "3380.000",
                "position": "1500000",
                "volume": "1",
                "tradedate": TRADE_DATE,
            },
        ]

    def get_text(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> str:
        day = params.get("t_date", "")
        self.text_dates.append(day)
        if day.replace("-", "") in self._empty_dates:
            raise DataSourceError("sina_positions.tables 表 成交量 没有数据行")
        return SEATS_HTML


def test_symbol_marks_covers_all_but_polypropylene() -> None:
    """19 个品种的 mark 逐个核过（`MA → 郑醇 zc_qh`）；**PP 没核到** ⇒ 不列（该品种降级无席位）。"""
    assert SYMBOL_MARKS["MA"] == "zc_qh"
    assert SYMBOL_MARKS["HC"] == "rzjb_qh"
    assert SYMBOL_MARKS["I"] == "tks_qh"
    assert len(SYMBOL_MARKS) == EXPECTED_MARKS
    assert "PP" not in SYMBOL_MARKS


def test_main_contract_skips_continuous_and_takes_max_position() -> None:
    """主力合约 = 持仓量最大的**月份**合约；`RB0`（持仓更大）必须被排除。"""
    contracts = (
        _quote("RB0", 9_999_999.0),
        _quote("RB2605", 1_500_000.0),
        _quote("RB2610", 500_000.0),
    )

    assert _main_contract(contracts, "RB") == "RB2605"


def test_main_contract_rejects_unknown_symbol() -> None:
    """没有该品种的月份合约 → 报错（不猜月份）。"""
    with pytest.raises(
        DataSourceError, match=r"eastmoney\.contracts 找不到 PP 的月份合约"
    ):
        _main_contract((_quote("RB2605", 1.0),), "PP")


def test_compact_date_and_shift_date() -> None:
    """`2026-12-23` → `20261223`；回退一天 → `20261222`；缺日期 → 报错（不猜）。"""
    assert compact_date(TRADE_DATE) == COMPACT_DATE
    assert shift_date(COMPACT_DATE, 1) == PREVIOUS_DAY
    with pytest.raises(DataSourceError, match=r"eastmoney\.trade_date 非法交易日"):
        compact_date(None)


def test_fetch_walks_back_when_same_day_positions_are_not_published() -> None:
    """卡 9-43：当天持仓页还没数据行 ⇒ 往回找（最多 `DATE_FALLBACK_DAYS` 天）。"""
    transport = _Transport(empty_dates=(TRADE_DATE,))

    seats = EastmoneyClient(transport, attempts=1).fetch("RB", trade_date=TRADE_DATE)

    assert len(transport.text_dates) == FALLBACK_QUERIES
    assert transport.text_dates[0] == TRADE_DATE
    assert transport.text_dates[1] == PREVIOUS_DAY_DASHED
    assert seats["trade_date"] == PREVIOUS_DAY
    assert [row["name"] for row in seats["seats"]] == ["华泰期货"]


def test_fetch_raises_when_all_days_are_empty() -> None:
    """连续 `DATE_FALLBACK_DAYS + 1` 天都没数据 → 抛（上层降级为无席位）。"""
    empty = tuple(
        shift_date(COMPACT_DATE, offset) for offset in range(DATE_FALLBACK_DAYS + 1)
    )
    transport = _Transport(empty_dates=empty)

    with pytest.raises(DataSourceError, match=r"eastmoney\.seats 取不到"):
        EastmoneyClient(transport, attempts=1).fetch("RB", trade_date=TRADE_DATE)
