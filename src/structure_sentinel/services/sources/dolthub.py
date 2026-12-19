"""DoltHub 公共期权库客户端（卡 8-15b）：``post-no-preference/options`` 的历史期权链查询。

真源：``https://www.dolthub.com/api/v1alpha1/post-no-preference/options/master?q=<SQL>``
（免费、无 key；本机实测 2026-12-18：**单日窄查询 200**，**两个月区间查询 `context deadline exceeded`**
⇒ 只能按「symbol + 单日」逐日查询，不要拼大范围）。

口径：
- ``atm30_query(symbol, day)`` 只取该日该 symbol 的 **call**、``delta ∈ [0.45, 0.55]`` 的行
  （近 30 天到期的挑选用 ``services.iv_backfill.pick_atm30_iv`` 做——这里只负责取数）；
- ``symbol`` / ``day`` 在拼进 SQL 前必须校验（非法直接 ``ValueError``，绝不拼字符串）；
- DoltHub 的数字列以**字符串**返回（``"0.5607"``）⇒ 解析时统一转 ``float``。
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.base import DataSourceBase
from structure_sentinel.services.sources.http import HttpTransport

DEFAULT_BASE_URL = (
    "https://www.dolthub.com/api/v1alpha1/post-no-preference/options/master"
)
DEFAULT_ATTEMPTS = 3
REQUEST_HEADERS: dict[str, str] = {"Accept": "application/json"}
SYMBOL_PATTERN = re.compile(r"^[A-Z][A-Z0-9.]*$")
DELTA_LOW = 0.45
DELTA_HIGH = 0.55


@dataclass(frozen=True, slots=True)
class OptionRow:
    """``option_chain`` 的一行（只留回填要用的四列）。"""

    expiration: date
    strike: float
    vol: float
    delta: float


def atm30_query(symbol: str, day: date) -> str:
    """构造单日窄查询（只取 call、delta 0.45–0.55）。"""
    if not isinstance(symbol, str) or SYMBOL_PATTERN.match(symbol) is None:
        raise ValueError(f"symbol 不合法：{symbol!r}")
    if not isinstance(day, date):
        raise ValueError(f"day 必须是 date：{day!r}")
    return (
        "select expiration, strike, vol, delta from option_chain "
        f"where act_symbol='{symbol}' and date='{day.isoformat()}' "
        f"and call_put='Call' and delta between {DELTA_LOW} and {DELTA_HIGH} "
        "order by expiration, strike"
    )


class DoltHubOptionsClient(DataSourceBase):
    """DoltHub 公共期权库客户端（单日窄查询）。"""

    def __init__(
        self,
        transport: HttpTransport,
        *,
        base_url: str = DEFAULT_BASE_URL,
        attempts: int = DEFAULT_ATTEMPTS,
    ) -> None:
        super().__init__(transport, attempts=attempts)
        self._base_url = base_url

    def fetch_calls(self, symbol: str, day: date) -> tuple[OptionRow, ...]:
        """取该 symbol 该日的 call 行（delta 0.45–0.55）。"""
        payload = self.get_json(
            self._base_url,
            params={"q": atm30_query(symbol, day)},
            headers=REQUEST_HEADERS,
        )
        return _rows_of(payload)


def _rows_of(payload: Mapping[str, Any]) -> tuple[OptionRow, ...]:
    status = payload.get("query_execution_status")
    if status != "Success":
        message = payload.get("query_execution_message")
        raise DataSourceError(f"dolthub 查询失败：{message}")
    rows = payload.get("rows")
    if not isinstance(rows, list):
        raise DataSourceError("dolthub.rows 必须是数组")
    return tuple(
        _row_of(row, f"dolthub.rows[{index}]") for index, row in enumerate(rows)
    )


def _row_of(row: Any, where: str) -> OptionRow:
    if not isinstance(row, Mapping):
        raise DataSourceError(f"{where} 必须是 JSON 对象")
    expiration_text = row.get("expiration")
    if not isinstance(expiration_text, str):
        raise DataSourceError(f"{where}.expiration 必须是字符串")
    try:
        expiration = date.fromisoformat(expiration_text)
    except ValueError as error:
        raise DataSourceError(
            f"{where}.expiration 不是合法日期：{expiration_text}"
        ) from error
    return OptionRow(
        expiration=expiration,
        strike=_number(row, "strike", where),
        vol=_number(row, "vol", where),
        delta=_number(row, "delta", where),
    )


def _number(row: Mapping[str, Any], key: str, where: str) -> float:
    """DoltHub 数字列为字符串（``"0.56"``）或数字——统一转 float；其余报错。"""
    value = row.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise DataSourceError(f"{where}.{key} 必须是数字")
    try:
        return float(value)
    except ValueError as error:
        raise DataSourceError(f"{where}.{key} 必须是数字") from error
