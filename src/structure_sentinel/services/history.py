"""历史 K 线：Binance 公共 klines 分页抓取 + 严格递增 CSV 落盘（卡 7-5）。

为什么需要它：``BinanceClient.fetch_klines`` 只拉「最近 N 根」，而回测要的是**多年序列**，
必须用 ``startTime`` / ``endTime`` 分页；同时回测 loader 要求 UTC ISO8601 且时间严格递增，
所以翻译、校验、CSV 写出都收在这一处——**写出去的 CSV 必须能被 ``load_bars`` 原样读回**。

口径（与 ``data/history/README.md`` 一致）：
1. 每页 ``limit`` 根（Binance 上限 1000），下一页 ``startTime`` = 上一页最后一根开盘时间 + 1ms；
2. 页内与跨页都要求 ``openTime`` **严格递增**：重复/回退是数据问题，直接报错，不静默去重；
3. 空页 = 已到数据末尾（Binance 对越界区间返回 ``[]``），属正常收尾；
4. 分页有 ``max_pages`` 上限，防止服务端异常造成死循环。
"""

from __future__ import annotations

import csv
import hashlib
import io
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.binance import (
    COL_CLOSE,
    COL_HIGH,
    COL_LOW,
    COL_VOLUME,
    DEFAULT_BASE_URL,
    KLINES_PATH,
    JsonTransport,
    fetch_json,
)

WHERE = "history"
ENCODING = "utf-8"
# Binance klines 每行前 6 列：开盘时间 + OHLCV（列顺序由官方文档固定）
COL_OPEN_TIME = 0
COL_OPEN = 1
ROW_MIN_LENGTH = 6
# 官方单页上限 1000 根
PAGE_LIMIT = 1000
MAX_LIMIT = 1000
MAX_PAGES = 200
# 下一页游标：上一页最后一根开盘时间 + 1ms（避免与上一页重复）
CURSOR_STEP_MS = 1
MS_PER_SECOND = 1000.0
MS_PER_DAY = 86_400_000.0
CSV_COLUMNS = ("timestamp", "open", "high", "low", "close", "volume")


@dataclass(frozen=True, slots=True)
class HistoryRow:
    """一根历史 K 线（含开盘时间，毫秒 UTC）。"""

    open_time_ms: int
    open: float
    high: float
    low: float
    close: float
    volume: float

    @property
    def timestamp(self) -> str:
        """UTC ISO8601（与 ``backtest.loader`` 的 ``timestamp`` 列同格式）。"""
        moment = datetime.fromtimestamp(
            self.open_time_ms / MS_PER_SECOND, tz=timezone.utc
        )
        return moment.isoformat()


@dataclass(frozen=True, slots=True)
class HistorySummary:
    """一次落盘/抓取的可复算指纹（报表与卡 §7 用它，而不是把 CSV 塞进 git）。"""

    rows: int
    first: str
    last: str
    span_days: float
    sha256: str


@dataclass(frozen=True, slots=True)
class FetchRequest:
    """一次分页抓取的参数（收敛成一个对象，避免函数签名过长）。"""

    symbol: str
    interval: str
    start_ms: int
    end_ms: int
    limit: int = PAGE_LIMIT
    max_pages: int = MAX_PAGES
    base_url: str = DEFAULT_BASE_URL


def parse_klines(payload: object) -> tuple[HistoryRow, ...]:
    """把 Binance klines 数组翻译成 ``HistoryRow``（**空数组合法**：表示区间已到头）。

    缺列/非数值一律报错（**禁止填 0**）；列顺序见模块常量。
    """
    if not isinstance(payload, Sequence) or isinstance(payload, (str, bytes)):
        raise DataSourceError(f"{WHERE}.klines 必须是数组")
    return tuple(_row(item, index) for index, item in enumerate(payload))


def fetch_range(
    transport: JsonTransport, request: FetchRequest
) -> tuple[HistoryRow, ...]:
    """按 ``startTime`` 递进分页抓取区间 K 线（升序、严格递增）。"""
    _require_request(request)
    url = f"{request.base_url}{KLINES_PATH}"
    rows: list[HistoryRow] = []
    cursor = request.start_ms
    pages = 0
    while True:
        params = {
            "symbol": request.symbol,
            "interval": request.interval,
            "startTime": str(cursor),
            "endTime": str(request.end_ms),
            "limit": str(request.limit),
        }
        page = parse_klines(fetch_json(transport, url, params=params))
        if not page:
            break
        _require_increasing(page, rows[-1].open_time_ms if rows else None)
        rows.extend(page)
        pages += 1
        if len(page) < request.limit:
            break
        cursor = page[-1].open_time_ms + CURSOR_STEP_MS
        if cursor >= request.end_ms:
            break
        if pages >= request.max_pages:
            raise SnapshotValidationError(
                f"{WHERE}.pages",
                f"超过分页上限 {request.max_pages} 页：symbol={request.symbol} interval={request.interval}",
            )
    return tuple(rows)


def to_csv_text(rows: Sequence[HistoryRow]) -> str:
    """渲染成 ``data/history/README.md`` 约定的 CSV 文本（换行固定 ``\\n``）。"""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(CSV_COLUMNS)
    for row in rows:
        writer.writerow(
            (
                row.timestamp,
                _text(row.open),
                _text(row.high),
                _text(row.low),
                _text(row.close),
                _text(row.volume),
            )
        )
    return buffer.getvalue()


def write_csv(path: Path, rows: Sequence[HistoryRow]) -> HistorySummary:
    """写出 CSV 并返回指纹；**空序列不写文件**（否则会写出只有表头的假文件）。

    用 ``write_bytes`` 而不是 ``write_text``：换行固定 LF、编码固定 UTF-8，
    不受宿主平台换行翻译影响（Windows 上 ``write_text`` 会把 ``\\n`` 翻成 ``\\r\\n``，
    ``load_bars`` 读回来虽然还能解析，但 sha256 指纹就跟别人对不上）。
    """
    if not rows:
        raise SnapshotValidationError(
            f"{WHERE}.rows", "没有可写出的 K 线（空序列不写文件）"
        )
    text = to_csv_text(rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode(ENCODING))
    return summarize(rows, text)


def summarize(rows: Sequence[HistoryRow], text: str) -> HistorySummary:
    """数据指纹：根数 + 首尾时间 + 跨度天数 + CSV 文本 sha256。"""
    first = rows[0]
    last = rows[-1]
    return HistorySummary(
        rows=len(rows),
        first=first.timestamp,
        last=last.timestamp,
        span_days=(last.open_time_ms - first.open_time_ms) / MS_PER_DAY,
        sha256=hashlib.sha256(text.encode(ENCODING)).hexdigest(),
    )


def parse_timestamp(text: str) -> int:
    """把 ISO8601 日期/时间解析成毫秒 UTC；无时区按 UTC 处理。"""
    raw = text.strip()
    if not raw:
        raise SnapshotValidationError(f"{WHERE}.start", "时间不能为空")
    try:
        moment = datetime.fromisoformat(raw)
    except ValueError:
        raise SnapshotValidationError(
            f"{WHERE}.start", f"不是 ISO8601：{text}"
        ) from None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return int(moment.timestamp() * MS_PER_SECOND)


def _text(value: float) -> str:
    """CSV 里的数值：用 ``repr`` 保证 ``float(text) == value``（往返无损）。"""
    return repr(value)


def _row(item: object, index: int) -> HistoryRow:
    where = f"{WHERE}.klines[{index}]"
    if (
        not isinstance(item, Sequence)
        or isinstance(item, (str, bytes))
        or len(item) < ROW_MIN_LENGTH
    ):
        raise DataSourceError(f"{where} 必须是长度 ≥{ROW_MIN_LENGTH} 的数组")
    return HistoryRow(
        open_time_ms=_open_time(item[COL_OPEN_TIME], f"{where}.openTime"),
        open=_number(item[COL_OPEN], f"{where}.open"),
        high=_number(item[COL_HIGH], f"{where}.high"),
        low=_number(item[COL_LOW], f"{where}.low"),
        close=_number(item[COL_CLOSE], f"{where}.close"),
        volume=_number(item[COL_VOLUME], f"{where}.volume"),
    )


def _open_time(value: object, where: str) -> int:
    number = _number(value, where)
    if number <= 0.0 or float(int(number)) != number:
        raise DataSourceError(f"{where} 必须是正整数毫秒，收到：{value!r}")
    return int(number)


def _number(value: object, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise DataSourceError(f"{where} 必须是数值，收到：{value!r}")
    try:
        return float(value)
    except ValueError as exc:
        raise DataSourceError(f"{where} 无法解析为数值：{value!r}") from exc


def _require_increasing(page: tuple[HistoryRow, ...], previous_ms: int | None) -> None:
    """页内与跨页都必须严格递增：重复/回退是数据问题，直接报错。"""
    last = previous_ms
    for row in page:
        if last is not None and row.open_time_ms <= last:
            raise DataSourceError(
                f"{WHERE}.klines OpenTime 未严格递增：{row.open_time_ms} <= {last}"
            )
        last = row.open_time_ms


def _require_request(request: FetchRequest) -> None:
    if not request.symbol.strip():
        raise SnapshotValidationError(f"{WHERE}.symbol", "symbol 不能为空")
    if not request.interval.strip():
        raise SnapshotValidationError(f"{WHERE}.interval", "interval 不能为空")
    if request.start_ms >= request.end_ms:
        raise SnapshotValidationError(
            f"{WHERE}.start_ms",
            f"起始必须早于结束：{request.start_ms} >= {request.end_ms}",
        )
    if not 1 <= request.limit <= MAX_LIMIT:
        raise SnapshotValidationError(
            f"{WHERE}.limit", f"limit 必须在 [1, {MAX_LIMIT}]：{request.limit}"
        )
    if request.max_pages < 1:
        raise SnapshotValidationError(
            f"{WHERE}.max_pages", f"max_pages 必须 ≥ 1：{request.max_pages}"
        )
