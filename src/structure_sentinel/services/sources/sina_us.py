"""新浪财经**美股日线**（卡 8-5 第三源，零 API key）：东财限流 / 腾讯故障时的兜底。

为什么还要第三源：卡 8-4 实测东财 ``kline/get`` 会 IP 级限流（本轮复测 8/8 断连），
腾讯 ``fqkline`` 只认 NASDAQ(``OQ``)/NYSE(``N``) 后缀（AMEX 与 ``BRK_A``/``BRK_B`` 落空）；
卡 8-5 探测发现新浪 ``US_MinKService.getDailyK`` 全都可以通。

口径（本机实测 2026-12-18）：
- 请求：``GET https://stock.finance.sina.com.cn/usstock/api/json_v2.php/US_MinKService.getDailyK?symbol=<SYM>``；
  **符号是点号**：东财的 ``BRK_A`` 在新浪是 ``BRK.A``（``BRK_A``/``BRK-B`` 返回 ``[]``）。
- 响应：**顶层是 JSON 数组**（不是对象），元素 = ``{d, o, h, l, c, v, a}``，按日期**升序**、给的是**全历史**
  （AAPL 10,098 根 ≈ 945 KB；``num`` 参数会被忽略）⇒ 必须配 TTL 缓存（默认关，按需开）并取末 ``count`` 根。
- 该数组无法直接进 ``HttpTransport.get_json``（只收对象）⇒ 本模块用一个包装端口把数组塞进
  ``{"rows": …}``，从而复用 ``DataSourceBase`` 的重试与缓存（见 ``_ArrayTransport``）。
- 本模块只取数/解析；异常统一 ``DataSourceError``。
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.base import DataSourceBase
from structure_sentinel.services.sources.eastmoney_us import UsDailyRow
from structure_sentinel.services.sources.http import HttpValueTransport

DEFAULT_BASE_URL = (
    "https://stock.finance.sina.com.cn/usstock/api/json_v2.php/US_MinKService.getDailyK"
)
DEFAULT_ATTEMPTS = 3
WHERE = "sina_us"
HEADERS: dict[str, str] = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
    "Accept": "*/*",
    "Referer": "https://finance.sina.com.cn/",
}


def sina_symbol(symbol: str) -> str:
    """东财代码 → 新浪代码：下划线换点号（``BRK_A`` → ``BRK.A``），其余原样大写。"""
    return symbol.strip().upper().replace("_", ".")


class _ArrayTransport:
    """把「返回 JSON 数组」的端口包装成 ``HttpTransport``：数组塞进 ``{"rows": …}``。"""

    def __init__(self, inner: HttpValueTransport) -> None:
        self._inner = inner

    def get_json(
        self,
        url: str,
        *,
        params: Mapping[str, str],
        headers: Mapping[str, str],
    ) -> Mapping[str, Any]:
        value = self._inner.get_json_value(url, params=params, headers=headers)
        return {"rows": value}


class SinaUsClient(DataSourceBase):
    """新浪美股日线客户端（第三源；符号用点号，返回全历史取末 N 根）。"""

    def __init__(
        self,
        transport: HttpValueTransport,
        *,
        base_url: str = DEFAULT_BASE_URL,
        attempts: int = DEFAULT_ATTEMPTS,
        cache_ttl_s: float = 0.0,
    ) -> None:
        super().__init__(
            _ArrayTransport(transport), attempts=attempts, cache_ttl_s=cache_ttl_s
        )
        self._base_url = base_url

    def fetch_daily_bars(self, symbol: str, count: int) -> tuple[UsDailyRow, ...]:
        """取 ``symbol`` 最近 ``count`` 根日线（新浪返回全历史，这里只留末尾）。"""
        if count < 1:
            raise SnapshotValidationError("sina_us.count", "count 必须 ≥ 1")
        code = sina_symbol(symbol)
        if not code:
            raise SnapshotValidationError("sina_us.symbol", "symbol 不能为空")
        payload = self.get_json(
            self._base_url, params={"symbol": code}, headers=dict(HEADERS)
        )
        return _rows(payload)[-count:]


def _rows(payload: Mapping[str, Any]) -> tuple[UsDailyRow, ...]:
    rows = payload.get("rows")
    if not isinstance(rows, list):
        raise DataSourceError(f"{WHERE}.rows 必须是数组")
    return tuple(_daily_row(item, index) for index, item in enumerate(rows))


def _daily_row(item: Any, index: int) -> UsDailyRow:
    """解析一根新浪日线对象（字段 ``d/o/h/l/c/v``；``a`` 成交额忽略）。"""
    where = f"{WHERE}.rows[{index}]"
    if not isinstance(item, Mapping):
        raise DataSourceError(f"{where} 必须是 JSON 对象")
    raw_date = item.get("d")
    if not isinstance(raw_date, str) or not raw_date.strip():
        raise DataSourceError(f"{where} 日期为空")
    return UsDailyRow(
        date=raw_date.strip(),
        open=_number(item.get("o"), f"{where}.open"),
        high=_number(item.get("h"), f"{where}.high"),
        low=_number(item.get("l"), f"{where}.low"),
        close=_number(item.get("c"), f"{where}.close"),
        volume=_number(item.get("v"), f"{where}.volume"),
    )


def _number(value: Any, where: str) -> float:
    if isinstance(value, bool):
        raise DataSourceError(f"{where} 不是数字：{value!r}")
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise DataSourceError(f"{where} 不是数字：{value!r}") from exc
