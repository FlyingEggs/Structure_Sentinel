"""Binance 公共数据归档的 futures metrics（卡 9-9）。

为什么用它：``fapi.binance.com`` 的 ``/futures/data/*``（OI 历史、多空比、taker 比）在卡 9-8 实测
本机不可达；**官方公开归档** ``data.binance.vision`` 的每日 zip 里有同等字段且本机可达（免 key）：

    https://data.binance.vision/data/futures/um/daily/metrics/{SYMBOL}/{SYMBOL}-metrics-{YYYY-MM-DD}.zip

zip 内单个 CSV，列为：

    create_time, symbol, sum_open_interest, sum_open_interest_value,
    count_toptrader_long_short_ratio, sum_toptrader_long_short_ratio,
    count_long_short_ratio, sum_taker_long_short_vol_ratio

本模块只做两件事：拉一天 → 解析成 ``MetricsPoint``；把多日 top-trader 多空比序列 → ``decay_side``。
"""

from __future__ import annotations

import csv
import io
import itertools
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from structure_sentinel.models.market import DecaySide
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.http import HttpBytesTransport

BASE_URL = "https://data.binance.vision"
PATH_TEMPLATE = "/data/futures/um/daily/metrics/{symbol}/{symbol}-metrics-{day}.zip"
REQUEST_HEADERS: dict[str, str] = {"User-Agent": "StructureSentinel/0.1"}
DECAY_DAYS = 3
WHERE = "binance_metrics"
_REQUIRED = (
    "create_time",
    "sum_open_interest",
    "sum_open_interest_value",
    "sum_toptrader_long_short_ratio",
    "sum_taker_long_short_vol_ratio",
)


@dataclass(frozen=True, slots=True)
class MetricsPoint:
    """metrics 归档的一行（只要用得上的 5 列）。"""

    create_time: str
    open_interest: float
    open_interest_value: float
    top_trader_long_short_ratio: float
    taker_vol_ratio: float


def parse_metrics_zip(raw: bytes) -> tuple[MetricsPoint, ...]:
    """把一天 metrics 的 zip 字节解析成点序列；任何结构错误都抛 ``DataSourceError``（不猜）。"""
    try:
        archive = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile as exc:
        raise DataSourceError(f"{WHERE}: 归档不是合法 zip：{exc}") from exc
    names = [name for name in archive.namelist() if name.endswith(".csv")]
    if len(names) != 1:
        raise DataSourceError(f"{WHERE}: 归档里 CSV 数量不是 1：{names}")
    text = archive.read(names[0]).decode("utf-8")
    rows = list(csv.DictReader(io.StringIO(text)))
    if not rows:
        raise DataSourceError(f"{WHERE}: CSV 没有数据行")
    missing = [column for column in _REQUIRED if column not in rows[0]]
    if missing:
        raise DataSourceError(f"{WHERE}: CSV 缺列：{', '.join(missing)}")
    return tuple(_point(row, number) for number, row in enumerate(rows, start=2))


def _point(row: dict[str, str], number: int) -> MetricsPoint:
    try:
        return MetricsPoint(
            create_time=row["create_time"],
            open_interest=float(row["sum_open_interest"]),
            open_interest_value=float(row["sum_open_interest_value"]),
            top_trader_long_short_ratio=float(row["sum_toptrader_long_short_ratio"]),
            taker_vol_ratio=float(row["sum_taker_long_short_vol_ratio"]),
        )
    except (TypeError, ValueError) as exc:
        raise DataSourceError(f"{WHERE}: CSV 第 {number} 行数值非法：{exc}") from exc


def decay_side(ratios: Sequence[float], *, days: int = DECAY_DAYS) -> DecaySide:
    """最近 ``days`` 天的 top-trader 多空比方向 → decay（卡 9-9）。

    - 严格递减（逐日）→ ``"LONG"``（多头持仓在衰减）
    - 严格递增（逐日）→ ``"SHORT"``（空头持仓在衰减）
    - 其它（样本不足 / 持平 / 非单调）→ ``"NONE"``
    """
    if len(ratios) < days:
        return "NONE"
    recent = ratios[-days:]
    steps = [later - earlier for earlier, later in itertools.pairwise(recent)]
    if all(step < 0.0 for step in steps):
        return "LONG"
    if all(step > 0.0 for step in steps):
        return "SHORT"
    return "NONE"


class BinanceMetricsClient:
    """按日拉 ``data.binance.vision`` 的 futures metrics 归档。"""

    def __init__(
        self, transport: HttpBytesTransport, *, base_url: str = BASE_URL
    ) -> None:
        self._transport = transport
        self._base_url = base_url

    def fetch_day(self, symbol: str, day: date) -> tuple[MetricsPoint, ...]:
        """拉某一天的 metrics zip 并解析；HTTP 错误由传输层收敛成 ``DataSourceError``。"""
        url = self._base_url + PATH_TEMPLATE.format(symbol=symbol, day=day.isoformat())
        raw = self._transport.get_bytes(url, params={}, headers=REQUEST_HEADERS)
        return parse_metrics_zip(raw)
