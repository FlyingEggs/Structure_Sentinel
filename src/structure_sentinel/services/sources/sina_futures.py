"""新浪财经**国内商品期货日线**（卡 9-13，零 API key）。

为什么接新浪：卡 9-12 实测东财期货 ``push2his``/``push2`` 本机 ``RemoteDisconnected``、
上期所站点 SSL 失败、大商所 412；卡 9-13 探测发现新浪期货日线 **200**。

口径（本机实测 2026-12-20）：

- 请求：``GET https://stock2.finance.sina.com.cn/futures/api/jsonp.php/var%20_<CODE>=/InnerFuturesNewService.getDailyKLine?symbol=<CODE>``；
- ``<CODE>`` = 品种代码 + ``0``（连续主力合约）：螺纹 ``RB0``、豆粕 ``M0`` ⇒ ``sina_futures_symbol("RB") == "RB0"``；
- 响应是 **JSONP**（不是 JSON）：``/*<script>location.href='//sina.com';</script>*/\nvar _RB0=([{...},...]);``
  ⇒ 必须剥到 ``=(`` 之后、最后一个 ``)`` 之前再 ``json.loads``；用 ``HttpTextTransport`` 取文本；
- 元素字段：``d`` 日期（``YYYY-MM-DD``）、``o`` 开、``h`` 高、``l`` 低、``c`` 收、``v`` 成交量（手）、
  ``p`` 持仓量（手，可缺 → ``None``）、``s`` 结算价（本模块不用）；
- 返回**全历史**（``RB0`` 自 2009-03-27 起）⇒ 只取末尾 ``count`` 根；TTL 缓存默认关、按需开；
- 数值字段是**字符串**（``"3550.000"``），解析失败一律 ``DataSourceError``（带下标）。

⚠️ 实测提示：2026-12-20 取到的 ``RB0`` 报价日期是 ``2024-07-17``（符号可能已停更）——
``FuturesDailyRow.date`` 原样带出，是否陈旧由调用方判定（本模块不做新鲜度判断）。

本模块只取数/解析；不做任何业务判断。
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.base import DataSourceBase
from structure_sentinel.services.sources.http import HttpTextTransport

DEFAULT_HOST = "https://stock2.finance.sina.com.cn"
KLINE_PATH_TEMPLATE = (
    "/futures/api/jsonp.php/var%20_{code}=/InnerFuturesNewService.getDailyKLine"
)
SYMBOL_SUFFIX = "0"
DEFAULT_ATTEMPTS = 3
WHERE = "sina_futures"
HEADERS: dict[str, str] = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
    "Accept": "*/*",
    "Referer": "https://finance.sina.com.cn/",
}
JSONP_OPENER = "=("
JSONP_CLOSER = ")"


@dataclass(frozen=True, slots=True)
class FuturesDailyRow:
    """一根新浪期货日线（可空字段用 ``None`` 表达，不填 0）。"""

    date: str
    open: float
    high: float
    low: float
    close: float
    volume: float
    open_interest: float | None = None


def sina_futures_symbol(symbol: str) -> str:
    """品种代码 → 新浪连续合约代码：去空白转大写并补 ``0``（``RB`` → ``RB0``）。"""
    return f"{symbol.strip().upper()}{SYMBOL_SUFFIX}"


class _JsonpTransport:
    """把「返回 JSONP 文本」的端口包装成 ``HttpTransport``：剥壳后塞进 ``{"rows": …}``。

    这样可复用 ``DataSourceBase`` 的重试与 TTL 缓存（与卡 8-5 的 ``_ArrayTransport`` 同一手法）。
    """

    def __init__(self, inner: HttpTextTransport) -> None:
        self._inner = inner

    def get_json(
        self,
        url: str,
        *,
        params: Mapping[str, str],
        headers: Mapping[str, str],
    ) -> Mapping[str, Any]:
        text = self._inner.get_text(url, params=params, headers=headers)
        return {"rows": _jsonp_rows(text)}


class SinaFuturesClient(DataSourceBase):
    """新浪期货日线客户端（零 key；符号为连续合约代码，返回全历史取末 N 根）。"""

    def __init__(
        self,
        transport: HttpTextTransport,
        *,
        base_url: str = DEFAULT_HOST,
        attempts: int = DEFAULT_ATTEMPTS,
        cache_ttl_s: float = 0.0,
    ) -> None:
        super().__init__(
            _JsonpTransport(transport), attempts=attempts, cache_ttl_s=cache_ttl_s
        )
        self._base_url = base_url

    def fetch_daily_bars(self, symbol: str, count: int) -> tuple[FuturesDailyRow, ...]:
        """取 ``symbol`` 最近 ``count`` 根日线（新浪返回全历史，这里只留末尾）。"""
        if count < 1:
            raise SnapshotValidationError("sina_futures.count", "count 必须 ≥ 1")
        code = sina_futures_symbol(symbol)
        if code == SYMBOL_SUFFIX:
            raise SnapshotValidationError("sina_futures.symbol", "symbol 不能为空")
        url = f"{self._base_url}{KLINE_PATH_TEMPLATE.format(code=code)}"
        payload = self.get_json(url, params={"symbol": code}, headers=dict(HEADERS))
        return _rows(payload)[-count:]


def parse_daily_kline(text: str) -> tuple[FuturesDailyRow, ...]:
    """解析新浪期货日线 **JSONP 文本**（坏包装 / 坏 JSON / 坏行 → ``DataSourceError``）。"""
    return _rows({"rows": _jsonp_rows(text)})


def _jsonp_rows(text: str) -> list[Any]:
    """剥掉 JSONP 外壳并 ``json.loads``，返回顶层数组。"""
    start = text.find(JSONP_OPENER)
    if start < 0:
        raise DataSourceError(f"{WHERE}.kline 不是 JSONP 响应（缺少 {JSONP_OPENER!r}）")
    body = text[start + len(JSONP_OPENER) :]
    end = body.rfind(JSONP_CLOSER)
    if end < 0:
        raise DataSourceError(f"{WHERE}.kline JSONP 响应缺少右括号")
    try:
        payload = json.loads(body[:end])
    except json.JSONDecodeError as exc:
        raise DataSourceError(f"{WHERE}.kline JSON 解析失败：{exc}") from exc
    if not isinstance(payload, list):
        raise DataSourceError(f"{WHERE}.kline 顶层不是数组")
    return payload


def _rows(payload: Mapping[str, Any]) -> tuple[FuturesDailyRow, ...]:
    rows = payload.get("rows")
    if not isinstance(rows, list):
        raise DataSourceError(f"{WHERE}.rows 必须是数组")
    return tuple(_daily_row(item, index) for index, item in enumerate(rows))


def _daily_row(item: Any, index: int) -> FuturesDailyRow:
    """解析一根日线对象（``d/o/h/l/c/v/p``；``s`` 结算价忽略）。"""
    where = f"{WHERE}.rows[{index}]"
    if not isinstance(item, Mapping):
        raise DataSourceError(f"{where} 必须是 JSON 对象")
    raw_date = item.get("d")
    if not isinstance(raw_date, str) or not raw_date.strip():
        raise DataSourceError(f"{where} 日期为空")
    return FuturesDailyRow(
        date=raw_date.strip(),
        open=_number(item.get("o"), f"{where}.open"),
        high=_number(item.get("h"), f"{where}.high"),
        low=_number(item.get("l"), f"{where}.low"),
        close=_number(item.get("c"), f"{where}.close"),
        volume=_number(item.get("v"), f"{where}.volume"),
        open_interest=_optional_number(item.get("p"), f"{where}.open_interest"),
    )


def _number(value: Any, where: str) -> float:
    if isinstance(value, bool):
        raise DataSourceError(f"{where} 不是数字：{value!r}")
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise DataSourceError(f"{where} 不是数字：{value!r}") from exc


def _optional_number(value: Any, where: str) -> float | None:
    """可缺字段：``None`` 原样返回，其它按 ``_number`` 解析（缺字段不填 0）。"""
    if value is None:
        return None
    return _number(value, where)


__all__ = [
    "DEFAULT_HOST",
    "HEADERS",
    "KLINE_PATH_TEMPLATE",
    "FuturesDailyRow",
    "SinaFuturesClient",
    "parse_daily_kline",
    "sina_futures_symbol",
]
