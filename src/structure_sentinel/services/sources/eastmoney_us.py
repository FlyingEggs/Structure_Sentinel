"""东方财富**美股**数据源：总市值排名（clist）+ 日线 OHLCV（kline）。卡 8-4。

口径（本机实测 2026-12-18；零 API key）：
- **排名**：`push2.eastmoney.com/api/qt/clist/get`，`fs=m:105,m:106,m:107`（105=NASDAQ、106=NYSE、107=AMEX），
  `fid=f20&po=1` 按总市值降序；`pz` 上限 100 ⇒ 要分页。
  `data.diff[]` 字段：`f12` 代码 / `f13` 市场 / `f14` 名称 / `f20` 总市值（USD）。
- **日线**：`push2his.eastmoney.com/api/qt/stock/kline/get`，`secid=<market>.<symbol>`、`klt=101`（日线）、
  `fqt=1`（前复权）；`data.klines[]` = `"日期,开盘,收盘,最高,最低,成交量,成交额"`
  —— **列序与 Binance 不同**（Binance 是 开/高/低/收），映射见 `_daily_row`。
- 东财的 `lmt` 不截断区间 ⇒ 窗口靠 `beg` 控制（`beg = as_of - (ceil(count*1.7)+30) 天`），取返回的最后 `count` 根。
- 东财对连续请求会断连（`RemoteProtocolError`）⇒ 走 `DataSourceBase` 重试；本模块只取数/解析，不做判定。
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.base import DataSourceBase
from structure_sentinel.services.sources.http import HttpTransport

DEFAULT_RANK_URL = "https://push2.eastmoney.com/api/qt/clist/get"
DEFAULT_KLINE_URL = "https://push2his.eastmoney.com/api/qt/stock/kline/get"
DEFAULT_ATTEMPTS = 3
WHERE = "eastmoney_us"

MARKET_NASDAQ = 105
MARKET_NYSE = 106
MARKET_AMEX = 107
MARKETS: tuple[int, ...] = (MARKET_NASDAQ, MARKET_NYSE, MARKET_AMEX)
MARKETS_QUERY = "m:105,m:106,m:107"
PAGE_SIZE = 100
MAX_PAGES = 20
RANK_FIELDS = "f12,f13,f14,f20"
KLINE_FIELDS1 = "f1,f2,f3,f4,f5,f6"
# f51 日期 / f52 开盘 / f53 收盘 / f54 最高 / f55 最低 / f56 成交量 / f57 成交额
KLINE_FIELDS2 = "f51,f52,f53,f54,f55,f56,f57"
DAILY_KLT = "101"
FQFQ = "1"
END_DATE = "20500101"
KLINE_LIMIT = "5000"
COL_DATE = 0
COL_OPEN = 1
COL_CLOSE = 2
COL_HIGH = 3
COL_LOW = 4
COL_VOLUME = 5
ROW_MIN_COLUMNS = 6
# 日线窗口反推：交易日 ≈ 日历日 × 0.6 左右，乘 1.7 再留 30 天缓冲
LOOKBACK_MULTIPLIER = 1.7
LOOKBACK_BUFFER_DAYS = 30
HEADERS: dict[str, str] = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
    ),
    "Accept": "*/*",
    "Referer": "https://quote.eastmoney.com/",
}


@dataclass(frozen=True, slots=True)
class UsRankRow:
    """东财美股排名的一行：代码 + 市场码（105/106/107）+ 名称 + 总市值（USD）。"""

    symbol: str
    market: int
    name: str
    market_cap_usd: float


@dataclass(frozen=True, slots=True)
class UsDailyRow:
    """一根美股日线（日期只有 date 粒度，不假装有盘中时刻）。"""

    date: str
    open: float
    high: float
    low: float
    close: float
    volume: float

    @property
    def timestamp(self) -> str:
        """UTC ISO8601（日线约定为当日 00:00:00 UTC）。"""
        return f"{self.date}T00:00:00+00:00"


class EastmoneyUsClient(DataSourceBase):
    """东财美股数据源客户端：排名分页 + 日线区间。"""

    def __init__(
        self,
        transport: HttpTransport,
        *,
        rank_url: str = DEFAULT_RANK_URL,
        kline_url: str = DEFAULT_KLINE_URL,
        attempts: int = DEFAULT_ATTEMPTS,
        cache_ttl_s: float = 0.0,
    ) -> None:
        super().__init__(transport, attempts=attempts, cache_ttl_s=cache_ttl_s)
        self._rank_url = rank_url
        self._kline_url = kline_url

    def fetch_rankings(self, top: int) -> tuple[UsRankRow, ...]:
        """按总市值降序取前 ``top`` 只美股（分页合并；坏行跳过；空结果报错）。"""
        if top < 1:
            raise SnapshotValidationError("eastmoney_us.top", "top 必须 ≥ 1")
        collected: list[UsRankRow] = []
        page = 0
        while len(collected) < top and page < MAX_PAGES:
            page += 1
            payload = self.get_json(
                self._rank_url,
                params={
                    "pn": str(page),
                    "pz": str(PAGE_SIZE),
                    "po": "1",
                    "np": "1",
                    "fltt": "2",
                    "invt": "2",
                    "fid": "f20",
                    "fs": MARKETS_QUERY,
                    "fields": RANK_FIELDS,
                },
                headers=dict(HEADERS),
            )
            rows = _diff_rows(payload)
            if not rows:
                break
            collected.extend(rows)
        if not collected:
            raise DataSourceError(f"{WHERE}.rank 为空：没有可用市值行")
        collected.sort(key=lambda row: row.market_cap_usd, reverse=True)
        return tuple(collected[:top])

    def fetch_daily_bars(
        self, symbol: str, market: int, count: int, *, as_of: date
    ) -> tuple[UsDailyRow, ...]:
        """取 ``<market>.<symbol>`` 最近 ``count`` 根日线（`beg` 由 `count` 反推）。"""
        if count < 1:
            raise SnapshotValidationError("eastmoney_us.count", "count 必须 ≥ 1")
        if market not in MARKETS:
            raise SnapshotValidationError(
                "eastmoney_us.market", f"market 必须是 {MARKETS} 之一：{market}"
            )
        lookback_days = math.ceil(count * LOOKBACK_MULTIPLIER) + LOOKBACK_BUFFER_DAYS
        beg = (as_of - timedelta(days=lookback_days)).strftime("%Y%m%d")
        payload = self.get_json(
            self._kline_url,
            params={
                "secid": f"{market}.{symbol}",
                "fields1": KLINE_FIELDS1,
                "fields2": KLINE_FIELDS2,
                "klt": DAILY_KLT,
                "fqt": FQFQ,
                "beg": beg,
                "end": END_DATE,
                "lmt": KLINE_LIMIT,
            },
            headers=dict(HEADERS),
        )
        return tuple(_kline_rows(payload)[-count:])


def _diff_rows(payload: Mapping[str, Any]) -> list[UsRankRow]:
    data = payload.get("data")
    if not isinstance(data, Mapping):
        raise DataSourceError(f"{WHERE}.rank.data 必须是 JSON 对象")
    diff = data.get("diff")
    if not isinstance(diff, list):
        raise DataSourceError(f"{WHERE}.rank.data.diff 必须是数组")
    rows: list[UsRankRow] = []
    for item in diff:
        row = _rank_row(item)
        if row is not None:
            rows.append(row)
    return rows


def _rank_row(item: Any) -> UsRankRow | None:
    """解析一行排名；非对象 / 缺代码 / 坏市场 / 非正市值 → ``None``（跳过）。"""
    if not isinstance(item, Mapping):
        return None
    symbol = str(item.get("f12", "")).strip().upper()
    market = item.get("f13")
    cap = item.get("f20")
    if not symbol:
        return None
    if isinstance(market, bool) or not isinstance(market, int) or market not in MARKETS:
        return None
    if isinstance(cap, bool) or not isinstance(cap, (int, float)) or cap <= 0.0:
        return None
    name = str(item.get("f14", "")).strip()
    return UsRankRow(
        symbol=symbol, market=market, name=name or symbol, market_cap_usd=float(cap)
    )


def _kline_rows(payload: Mapping[str, Any]) -> tuple[UsDailyRow, ...]:
    data = payload.get("data")
    if not isinstance(data, Mapping):
        raise DataSourceError(f"{WHERE}.kline.data 必须是 JSON 对象")
    klines = data.get("klines")
    if not isinstance(klines, list):
        raise DataSourceError(f"{WHERE}.kline.data.klines 必须是数组")
    return tuple(_daily_row(item, index) for index, item in enumerate(klines))


def _daily_row(item: Any, index: int) -> UsDailyRow:
    """解析一根日线（列序：``日期,开盘,收盘,最高,最低,成交量,成交额``）。"""
    where = f"{WHERE}.kline.klines[{index}]"
    if not isinstance(item, str):
        raise DataSourceError(f"{where} 必须是字符串")
    parts = item.split(",")
    if len(parts) < ROW_MIN_COLUMNS:
        raise DataSourceError(f"{where} 列数 < {ROW_MIN_COLUMNS}")
    date_text = parts[COL_DATE].strip()
    if not date_text:
        raise DataSourceError(f"{where} 日期为空")
    return UsDailyRow(
        date=date_text,
        open=_number(parts[COL_OPEN], f"{where}.open"),
        close=_number(parts[COL_CLOSE], f"{where}.close"),
        high=_number(parts[COL_HIGH], f"{where}.high"),
        low=_number(parts[COL_LOW], f"{where}.low"),
        volume=_number(parts[COL_VOLUME], f"{where}.volume"),
    )


def _number(text: str, where: str) -> float:
    try:
        return float(text)
    except ValueError as exc:
        raise DataSourceError(f"{where} 不是数字：{text!r}") from exc
