"""腾讯行情**美股日线**（卡 8-4 备选源，零 API key）：东财 kline 限流时的降级通道。

为什么要备选：卡 8-4 实现期实测东财 `push2his.../kline/get` 在连续请求后会
`RemoteProtocolError: Server disconnected without sending a response`（IP 级限流，排名 `clist` 仍通）。
腾讯 `web.ifzq.gtimg.cn` 可用作日线降级源。

口径（本机实测 2026-12-18；与东财的差异写在这里）：
- 请求：`GET .../appstock/app/fqkline/get?param=us<SYMBOL>.<SUFFIX>,day,,,<count>,qfq`；
  **后缀只有 NASDAQ→`OQ`、NYSE→`N`** 实测可用；AMEX（107）腾讯未验证 ⇒ 直接拒绝（该 symbol 记 ERROR，不猜）。
- 响应：`data["us<SYMBOL>.<SUFFIX>"]` 里**字段名是 `day`**（请求了 `qfq` 也可能给 `qfqday: null` + `day`），
  行 = `[日期, 开盘, 收盘, 最高, 最低, 成交量]`（**只有 6 列、无成交额**；列序与东财一致、与 Binance 不同）。
- 不支持 `BRK_A`/`BRK_B` 这类带符号代码（实测返回空）⇒ 会落到 `ERROR` 行，报告如实写。
- 本模块只取数/解析；异常统一 `DataSourceError`；重试/缓存来自 `DataSourceBase`。
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.base import DataSourceBase
from structure_sentinel.services.sources.eastmoney_us import UsDailyRow
from structure_sentinel.services.sources.http import HttpTransport

DEFAULT_BASE_URL = "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"
DEFAULT_ATTEMPTS = 3
WHERE = "tencent_us"

MARKET_NASDAQ = 105
MARKET_NYSE = 106
# AMEX(107) 腾讯后缀未实测确认 ⇒ 不在表里即拒绝（不猜）
SUFFIX_BY_MARKET: dict[int, str] = {MARKET_NASDAQ: "OQ", MARKET_NYSE: "N"}
INTERVAL = "day"
ADJUST = "qfq"
COL_DATE = 0
COL_OPEN = 1
COL_CLOSE = 2
COL_HIGH = 3
COL_LOW = 4
COL_VOLUME = 5
ROW_MIN_COLUMNS = 6
HEADERS: dict[str, str] = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
    "Accept": "*/*",
    "Referer": "https://gu.qq.com/",
}


class TencentUsClient(DataSourceBase):
    """腾讯行情美股日线客户端（备选源；只支持 NASDAQ/NYSE 后缀）。"""

    def __init__(
        self,
        transport: HttpTransport,
        *,
        base_url: str = DEFAULT_BASE_URL,
        attempts: int = DEFAULT_ATTEMPTS,
        cache_ttl_s: float = 0.0,
    ) -> None:
        super().__init__(transport, attempts=attempts, cache_ttl_s=cache_ttl_s)
        self._base_url = base_url

    def fetch_daily_bars(
        self, symbol: str, market: int, count: int
    ) -> tuple[UsDailyRow, ...]:
        """取 ``us<SYMBOL>.<SUFFIX>`` 最近 ``count`` 根日线。"""
        if count < 1:
            raise SnapshotValidationError("tencent_us.count", "count 必须 ≥ 1")
        suffix = SUFFIX_BY_MARKET.get(market)
        if suffix is None:
            raise SnapshotValidationError(
                "tencent_us.market", f"腾讯源不支持该市场码：{market}"
            )
        code = f"us{symbol}.{suffix}"
        payload = self.get_json(
            self._base_url,
            params={"param": f"{code},{INTERVAL},,,{count},{ADJUST}"},
            headers=dict(HEADERS),
        )
        return tuple(_rows(payload, code)[-count:])


def _rows(payload: Mapping[str, Any], code: str) -> tuple[UsDailyRow, ...]:
    data = payload.get("data")
    if not isinstance(data, Mapping):
        raise DataSourceError(f"{WHERE}.data 必须是 JSON 对象")
    node = data.get(code)
    if not isinstance(node, Mapping):
        raise DataSourceError(f"{WHERE}.data.{code} 必须是 JSON 对象")
    rows = node.get("qfqday") or node.get("day")
    if not isinstance(rows, list):
        raise DataSourceError(f"{WHERE}.data.{code}.day 必须是数组")
    return tuple(_daily_row(item, index) for index, item in enumerate(rows))


def _daily_row(item: Any, index: int) -> UsDailyRow:
    """解析一根腾讯日线（列序：``日期,开盘,收盘,最高,最低,成交量``）。"""
    where = f"{WHERE}.day[{index}]"
    if not isinstance(item, list):
        raise DataSourceError(f"{where} 必须是数组")
    if len(item) < ROW_MIN_COLUMNS:
        raise DataSourceError(f"{where} 列数 < {ROW_MIN_COLUMNS}")
    raw_date = item[COL_DATE]
    if not isinstance(raw_date, str) or not raw_date.strip():
        raise DataSourceError(f"{where} 日期为空")
    return UsDailyRow(
        date=raw_date.strip(),
        open=_number(item[COL_OPEN], f"{where}.open"),
        close=_number(item[COL_CLOSE], f"{where}.close"),
        high=_number(item[COL_HIGH], f"{where}.high"),
        low=_number(item[COL_LOW], f"{where}.low"),
        volume=_number(item[COL_VOLUME], f"{where}.volume"),
    )


def _number(value: Any, where: str) -> float:
    if isinstance(value, bool):
        raise DataSourceError(f"{where} 不是数字：{value!r}")
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise DataSourceError(f"{where} 不是数字：{value!r}") from exc
