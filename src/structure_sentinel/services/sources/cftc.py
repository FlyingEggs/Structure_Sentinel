"""CFTC 持仓报告客户端（卡 9-48）：Socrata 公开 COT（**周度**）→ 统一字段段。

口径（D1/D3：周度必须显式，绝不拿当日环比糊过去）：

- 源：``https://publicreporting.cftc.gov/resource/6dca-aqww.json``（Commitments of Traders · Futures Only），
  按 ``cftc_contract_market_code`` 过滤、按 ``report_date_as_yyyy_mm_dd`` **降序取最近 2 期**
  （实测 2026-12-25：金 088691 / 银 084691 / WTI 067651 均 200；gold 偶发 SSL 抖动 → 靠 ``attempts`` 重试）；
- 合约码（CFTC 官方 legacy 码，逐条真网核对）：``GC`` → ``088691``、``SI`` → ``084691``、``CL`` → ``067651``；
- 输出（与 9-43 起的占位实现**同形**，适配器侧零改动）：
  - ``net_long`` = ``noncomm_positions_long_all`` − ``noncomm_positions_short_all``（非商业净多，手）；
  - ``net_long_change`` = **本期净多 − 上期净多**（周变化；只有 1 期 → 报错，不猜）；
  - ``open_interest`` = ``open_interest_all``（总持仓，手）；
  - ``report_date`` = 本期报告日（``YYYY-MM-DD``）；``source`` = ``cftc:socrata``；
- **不产出 ``top_share``**（D8）：CFTC 的「前 4 名集中度」（``conc_net_le_4_tdr_*``，实测 13–38%）与 4-6 的
  「席位集中度」（0–1，≥0.6 才算 HIGH）不是同一量纲 ⇒ 不映射，适配器走中性 ``MEDIUM``；
- 响应是**数组**（Socrata）⇒ 用 ``HttpValueTransport``，内部包一层 ``_ArrayAsObject`` 复用基类的
  重试 + TTL 缓存（与 8-5 的 ``_ArrayTransport`` / 9-13 的 ``_JsonpTransport`` 同一手法）；
  空数组 / 字段缺失 / 数值非法一律 ``DataSourceError``。
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.base import DataSourceBase
from structure_sentinel.services.sources.http import HttpValueTransport

DEFAULT_BASE_URL = "https://publicreporting.cftc.gov"
POSITIONS_PATH = "/resource/6dca-aqww.json"
DEFAULT_ATTEMPTS = 3
DEFAULT_CACHE_TTL_S = 0.0
ACCEPT_JSON = {"accept": "application/json"}
WHERE = "cftc"
CONTRACT_CODES: dict[str, str] = {"GC": "088691", "SI": "084691", "CL": "067651"}
ROWS_LIMIT = "2"
ORDER_DESC = "report_date_as_yyyy_mm_dd DESC"
REQUIRED_ROWS = 2
DATE_LENGTH = 10
FIELD_DATE = "report_date_as_yyyy_mm_dd"
FIELD_LONG = "noncomm_positions_long_all"
FIELD_SHORT = "noncomm_positions_short_all"
FIELD_OI = "open_interest_all"
SOURCE_LABEL = "cftc:socrata"
ROWS_KEY = "rows"


class _ArrayAsObject:
    """把「返回任意 JSON 值」的端口包成 ``HttpTransport``：值塞进 ``{"rows": …}``。

    这样 CftcClient 可以继续用基类的重试与 TTL 缓存（基类只认对象响应）。
    """

    def __init__(self, inner: HttpValueTransport) -> None:
        self._inner = inner

    def get_json(
        self,
        url: str,
        *,
        params: Mapping[str, str],
        headers: Mapping[str, str],
    ) -> Mapping[str, Any]:
        return {
            ROWS_KEY: self._inner.get_json_value(url, params=params, headers=headers)
        }


class CftcClient(DataSourceBase):
    """CFTC 持仓数据源（黄金 / 白银 / 原油）：周度 COT。"""

    def __init__(
        self,
        transport: HttpValueTransport,
        *,
        base_url: str = DEFAULT_BASE_URL,
        attempts: int = DEFAULT_ATTEMPTS,
        cache_ttl_s: float = DEFAULT_CACHE_TTL_S,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        if not hasattr(transport, "get_json_value"):
            raise DataSourceError(f"{WHERE}.transport 不支持 get_json_value")
        super().__init__(
            _ArrayAsObject(transport),
            attempts=attempts,
            cache_ttl_s=cache_ttl_s,
            monotonic=monotonic,
        )
        self._base_url = base_url

    def fetch(self, symbol: str) -> Mapping[str, Any]:
        """取回某品种的持仓数据段（最近两期 → 净多 + 周变化 + 总持仓）。"""
        rows = self._rows(_code_of(symbol))
        latest, previous = rows[0], rows[1]
        net_long = _net_long(latest, "cftc.latest")
        return {
            "symbol": symbol,
            "report_date": _date(latest),
            "net_long": net_long,
            "net_long_change": net_long - _net_long(previous, "cftc.previous"),
            "open_interest": _number(latest, FIELD_OI, "cftc.latest"),
            "source": SOURCE_LABEL,
        }

    def _rows(self, code: str) -> tuple[Mapping[str, Any], ...]:
        """取该合约最近两期（重试 / TTL 缓存都由基类给）。"""
        payload = self.get_json(
            f"{self._base_url}{POSITIONS_PATH}",
            params={
                "cftc_contract_market_code": code,
                "$limit": ROWS_LIMIT,
                "$order": ORDER_DESC,
            },
            headers=dict(ACCEPT_JSON),
        )
        return _rows_of(payload.get(ROWS_KEY), code)


def _code_of(symbol: str) -> str:
    """``GC``/``SI``/``CL`` → CFTC 合约码；未登记 → 报错（不猜代码）。"""
    code = CONTRACT_CODES.get(symbol.strip().upper())
    if code is None:
        raise DataSourceError(f"{WHERE}.symbol 未登记的合约代码：{symbol}")
    return code


def _rows_of(value: Any, code: str) -> tuple[Mapping[str, Any], ...]:
    """校验 Socrata 响应：数组 + 至少 2 期（否则 ``DataSourceError``）。"""
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        raise DataSourceError(f"{WHERE}.{code} 响应必须是数组")
    rows = tuple(row for row in value if isinstance(row, Mapping))
    if len(rows) < REQUIRED_ROWS:
        raise DataSourceError(
            f"{WHERE}.{code} 只有 {len(rows)} 期报告（需要 ≥{REQUIRED_ROWS} 期算周变化）"
        )
    return rows[:REQUIRED_ROWS]


def _net_long(row: Mapping[str, Any], where: str) -> float:
    """非商业净多 = 多头 − 空头（手）。"""
    return _number(row, FIELD_LONG, where) - _number(row, FIELD_SHORT, where)


def _number(row: Mapping[str, Any], field: str, where: str) -> float:
    """必填数值；缺失/布尔/非数值 → ``DataSourceError``（不填 0）。"""
    raw = row.get(field)
    if isinstance(raw, bool) or not isinstance(raw, (int, float, str)):
        raise DataSourceError(f"{where}.{field} 缺失或非数值：{raw!r}")
    try:
        return float(raw)
    except ValueError:
        raise DataSourceError(f"{where}.{field} 非数值：{raw!r}") from None


def _date(row: Mapping[str, Any]) -> str:
    """报告日 → ``YYYY-MM-DD``（Socrata 给 ``2026-12-21T00:00:00.000``）。"""
    raw = row.get(FIELD_DATE)
    if not isinstance(raw, str) or len(raw) < DATE_LENGTH:
        raise DataSourceError(f"{WHERE}.{FIELD_DATE} 非法：{raw!r}")
    return raw[:DATE_LENGTH]
