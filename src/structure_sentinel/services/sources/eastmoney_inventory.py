"""东方财富-数据中心-期货库存（仓单）数据（卡 9-25）。

口径（本机实测 2026-12-20，**零 key**）：

- ``GET https://datacenter-web.eastmoney.com/api/data/v1/get``（公共参数 ``source=WEB``、``client=WEB``）；
- 品种码表：``reportName=RPT_FUTU_POSITIONCODE``、``columns=TRADE_MARKET_CODE,TRADE_CODE,TRADE_TYPE``、
  ``filter=(IS_MAINCODE="1")``、``pageNumber=1``、``pageSize=500`` → ``TRADE_TYPE`` 中文名 → ``TRADE_CODE``；
- 库存/仓单：``reportName=RPT_FUTU_STOCKDATA``、``columns=SECURITY_CODE,TRADE_DATE,ON_WARRANT_NUM,ADDCHANGE``、
  ``filter=(SECURITY_CODE="{code}")(TRADE_DATE>='{since}')``、``sortTypes=-1``、``sortColumns=TRADE_DATE``、
  ``pageSize=500``、``pageNumber=1..pages``；
- ``success`` 必须 ``true``；``pages > MAX_PAGES`` 直接报错（**不静默截断**）；行解析不填 0；
  **输出按日期升序**（东财原序是降序）；
- 只读、不缓存、无密钥；本模块只取数，不做业务判断。
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.http import HttpTransport

WHERE = "eastmoney_inventory"
# 错误前缀里的报表别名（`eastmoney_inventory.<别名>.…`）：提成常量，避免同一串字面量在多处重复
STOCK_ALIAS = "stockdata"
CODES_ALIAS = "positioncode"
DATACENTER_URL = "https://datacenter-web.eastmoney.com/api/data/v1/get"
HEADERS: dict[str, str] = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
    "Referer": "https://data.eastmoney.com/",
}
PRODUCT_CODES_REPORT = "RPT_FUTU_POSITIONCODE"
STOCK_REPORT = "RPT_FUTU_STOCKDATA"
PAGE_SIZE = 500
MAX_PAGES = 10
WEB_SOURCE: dict[str, str] = {"source": "WEB", "client": "WEB"}
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
DATE_LENGTH = 10


@dataclass(frozen=True, slots=True)
class InventoryPoint:
    """某品种某交易日的仓单 / 库存（``warrant`` / ``change`` 可缺 → ``None``，不填 0）。"""

    date: str
    warrant: float | None
    change: float | None


def parse_product_codes(payload: Mapping[str, Any]) -> dict[str, str]:
    """``RPT_FUTU_POSITIONCODE`` → ``{中文名: 品种代码}``（空表 → ``DataSourceError``）。"""
    rows = _rows(_result(payload, report=CODES_ALIAS), report=CODES_ALIAS)
    codes: dict[str, str] = {}
    for index, row in enumerate(rows):
        name = _text(
            row.get("TRADE_TYPE"), f"{WHERE}.{CODES_ALIAS}[{index}].TRADE_TYPE"
        )
        code = _text(
            row.get("TRADE_CODE"), f"{WHERE}.{CODES_ALIAS}[{index}].TRADE_CODE"
        )
        codes[name] = code
    if not codes:
        raise DataSourceError(f"{WHERE}.{CODES_ALIAS} 品种码表为空")
    return codes


def parse_inventory(payload: Mapping[str, Any]) -> tuple[InventoryPoint, ...]:
    """``RPT_FUTU_STOCKDATA`` → 按日期升序的 ``InventoryPoint``（空数组 → ``()``）。"""
    return _points(_result(payload, report=STOCK_ALIAS))


def _points(result: Mapping[str, Any]) -> tuple[InventoryPoint, ...]:
    """已校验信封的 ``result`` → 按日期升序的 ``InventoryPoint``。"""
    rows = _rows(result, report=STOCK_ALIAS)
    points = [_point(row, index) for index, row in enumerate(rows)]
    return tuple(sorted(points, key=lambda item: item.date))


def resolve_product(codes: Mapping[str, str], name_or_code: str) -> str:
    """中文名（``螺纹钢``）或品种码（``RB`` / ``rb``）→ 东财 ``SECURITY_CODE``。"""
    key = name_or_code.strip()
    if not key:
        raise SnapshotValidationError(f"{WHERE}.product", "品种不能为空")
    if key in codes:
        return codes[key]
    upper = key.upper()
    for code in codes.values():
        if code.upper() == upper:
            return code
    raise DataSourceError(f"{WHERE}.positioncode 找不到品种：{name_or_code!r}")


def _result(payload: Mapping[str, Any], *, report: str) -> Mapping[str, Any]:
    """校验信封（``success`` / ``result``）并取出 ``result`` 对象。"""
    if payload.get("success") is not True:
        raise DataSourceError(f"{WHERE}.{report} success 不是 true")
    result = payload.get("result")
    if not isinstance(result, Mapping):
        raise DataSourceError(f"{WHERE}.{report} result 必须是 JSON 对象")
    return result


def _rows(result: Mapping[str, Any], *, report: str) -> tuple[Mapping[str, Any], ...]:
    """``result.data`` 必须是数组，且每行都是 JSON 对象（``result`` 已校验过信封）。"""
    data = result.get("data")
    if not isinstance(data, list):
        raise DataSourceError(f"{WHERE}.{report} result.data 必须是数组")
    rows: list[Mapping[str, Any]] = []
    for index, item in enumerate(data):
        if not isinstance(item, Mapping):
            raise DataSourceError(f"{WHERE}.{report}[{index}] 必须是 JSON 对象")
        rows.append(item)
    return tuple(rows)


def _point(row: Mapping[str, Any], index: int) -> InventoryPoint:
    where = f"{WHERE}.stockdata[{index}]"
    raw = row.get("TRADE_DATE")
    if not isinstance(raw, str) or len(raw.strip()) < DATE_LENGTH:
        raise DataSourceError(f"{where}.TRADE_DATE 必须是 YYYY-MM-DD 开头")
    day = raw.strip()[:DATE_LENGTH]
    if DATE_PATTERN.match(day) is None:
        raise DataSourceError(f"{where}.TRADE_DATE 必须是 YYYY-MM-DD：{raw!r}")
    return InventoryPoint(
        date=day,
        warrant=_optional_number(row.get("ON_WARRANT_NUM"), f"{where}.ON_WARRANT_NUM"),
        change=_optional_number(row.get("ADDCHANGE"), f"{where}.ADDCHANGE"),
    )


def _optional_number(value: object, where: str) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise DataSourceError(f"{where} 不是数字：{value!r}")
    try:
        return float(value)
    except ValueError:
        raise DataSourceError(f"{where} 不是数字：{value!r}") from None


def _text(value: object, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise DataSourceError(f"{where} 必须是非空字符串")
    return value.strip()


def _page_count(result: Mapping[str, Any]) -> int:
    """``result.pages`` 必须是非负整数（``result`` 已由 ``_result`` 校验过信封）。"""
    pages = result.get("pages")
    if isinstance(pages, bool) or not isinstance(pages, int) or pages < 0:
        raise DataSourceError(f"{WHERE}.stockdata result.pages 必须是非负整数")
    return pages


def _codes_params() -> dict[str, str]:
    return {
        "reportName": PRODUCT_CODES_REPORT,
        "columns": "TRADE_MARKET_CODE,TRADE_CODE,TRADE_TYPE",
        "filter": '(IS_MAINCODE="1")',
        "pageNumber": "1",
        "pageSize": str(PAGE_SIZE),
        **WEB_SOURCE,
    }


def _stock_params(code: str, since: str, page: int) -> dict[str, str]:
    return {
        "reportName": STOCK_REPORT,
        "columns": "SECURITY_CODE,TRADE_DATE,ON_WARRANT_NUM,ADDCHANGE",
        "filter": f"(SECURITY_CODE=\"{code}\")(TRADE_DATE>='{since}')",
        "pageNumber": str(page),
        "pageSize": str(PAGE_SIZE),
        "sortTypes": "-1",
        "sortColumns": "TRADE_DATE",
        **WEB_SOURCE,
    }


def _since_date(since: str) -> str:
    day = since.strip()
    if DATE_PATTERN.match(day) is None:
        raise SnapshotValidationError(
            f"{WHERE}.since", f"since 必须是 YYYY-MM-DD：{since!r}"
        )
    return day


def _product(product: str) -> str:
    code = product.strip()
    if not code:
        raise SnapshotValidationError(f"{WHERE}.product", "品种代码不能为空")
    return code


class EastmoneyInventoryClient:
    """东财库存客户端（注入 ``HttpTransport``；只读、不缓存）。"""

    def __init__(self, transport: HttpTransport) -> None:
        self._transport = transport

    def fetch_product_codes(self) -> dict[str, str]:
        """品种码表（中文名 → 代码）。"""
        payload = self._transport.get_json(
            DATACENTER_URL, params=_codes_params(), headers=dict(HEADERS)
        )
        return parse_product_codes(payload)

    def resolve_product(self, name_or_code: str) -> str:
        """中文名 / 品种码 → ``SECURITY_CODE``。"""
        return resolve_product(self.fetch_product_codes(), name_or_code)

    def fetch_inventory(
        self, product: str, *, since: str
    ) -> tuple[InventoryPoint, ...]:
        """某品种 ``since`` 起的库存 / 仓单历史（按日期升序；页数超上限报错）。"""
        code = _product(product)
        day = _since_date(since)
        first = _result(self._page(code=code, since=day, page=1), report=STOCK_ALIAS)
        points = list(_points(first))
        pages = _page_count(first)
        if pages > MAX_PAGES:
            raise DataSourceError(
                f"{WHERE}.{STOCK_ALIAS} 页数 {pages} 超过上限 {MAX_PAGES}（不静默截断）"
            )
        for page in range(2, pages + 1):
            result = _result(
                self._page(code=code, since=day, page=page), report=STOCK_ALIAS
            )
            points.extend(_points(result))
        return tuple(sorted(points, key=lambda item: item.date))

    def _page(self, *, code: str, since: str, page: int) -> Mapping[str, Any]:
        return self._transport.get_json(
            DATACENTER_URL,
            params=_stock_params(code, since, page),
            headers=dict(HEADERS),
        )


__all__ = [
    "DATACENTER_URL",
    "HEADERS",
    "MAX_PAGES",
    "PRODUCT_CODES_REPORT",
    "STOCK_REPORT",
    "EastmoneyInventoryClient",
    "InventoryPoint",
    "parse_inventory",
    "parse_product_codes",
    "resolve_product",
]
