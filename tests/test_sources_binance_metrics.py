"""卡 9-9：data.binance.vision futures metrics 归档（zip/CSV 解析 + URL + decay_side）。"""

from __future__ import annotations

import io
import zipfile
from collections.abc import Mapping
from datetime import date

import pytest

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.binance_metrics import (
    BASE_URL,
    BinanceMetricsClient,
    MetricsPoint,
    decay_side,
    parse_metrics_zip,
)

HEADER = (
    "create_time,symbol,sum_open_interest,sum_open_interest_value,"
    "count_toptrader_long_short_ratio,sum_toptrader_long_short_ratio,"
    "count_long_short_ratio,sum_taker_long_short_vol_ratio"
)
ROW_1 = "2026-12-17 00:00:00,BTCUSDT,115037.1,5064356456.27,3.38,1.95,2.96,0.89"
ROW_2 = "2026-12-17 04:00:00,BTCUSDT,114126.0,5146053105.65,3.18,2.00,2.83,0.44"
CSV_TEXT = f"{HEADER}\n{ROW_1}\n{ROW_2}\n"
EXPECTED_ROWS = 2


def _zip_bytes(csv_text: str, *, name: str = "BTCUSDT-metrics-2026-12-17.csv") -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(name, csv_text)
    return buffer.getvalue()


class _BytesTransport:
    """二进制传输替身：记录调用并回放固定字节（或抛错）。"""

    def __init__(self, payload: bytes = b"", *, boom: str | None = None) -> None:
        self.payload = payload
        self.boom = boom
        self.calls: list[tuple[str, dict[str, str], dict[str, str]]] = []

    def get_bytes(
        self,
        url: str,
        *,
        params: Mapping[str, str],
        headers: Mapping[str, str],
    ) -> bytes:
        self.calls.append((url, dict(params), dict(headers)))
        if self.boom:
            raise DataSourceError(self.boom)
        return self.payload


def test_parse_metrics_zip_reads_rows() -> None:
    """zip 里的一行 = 一个 MetricsPoint；数值按列取对。"""
    points = parse_metrics_zip(_zip_bytes(CSV_TEXT))

    assert len(points) == EXPECTED_ROWS
    assert points[0] == MetricsPoint(
        create_time="2026-12-17 00:00:00",
        open_interest=115037.1,
        open_interest_value=5064356456.27,
        top_trader_long_short_ratio=1.95,
        taker_vol_ratio=0.89,
    )
    assert points[1].top_trader_long_short_ratio == pytest.approx(2.00)


def test_bad_zip_is_reported() -> None:
    """不是 zip → DataSourceError（不静默返回空）。"""
    with pytest.raises(DataSourceError) as error:
        parse_metrics_zip(b"not-a-zip")

    assert "zip" in str(error.value)


def test_zip_without_csv_is_reported() -> None:
    """归档里没有 CSV → 报错。"""
    with pytest.raises(DataSourceError) as error:
        parse_metrics_zip(_zip_bytes(CSV_TEXT, name="readme.txt"))

    assert "CSV" in str(error.value)


def test_zip_with_two_csv_is_reported() -> None:
    """归档里 CSV 不唯一 → 报错（不猜用哪个）。"""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("a.csv", CSV_TEXT)
        archive.writestr("b.csv", CSV_TEXT)

    with pytest.raises(DataSourceError):
        parse_metrics_zip(buffer.getvalue())


def test_missing_column_is_reported() -> None:
    """缺列 → 报错并按 `_REQUIRED` 顺序列出缺的列（逗号分隔，不能是别的分隔符）。"""
    header = HEADER.replace(",sum_toptrader_long_short_ratio", "").replace(
        ",sum_taker_long_short_vol_ratio", ""
    )

    with pytest.raises(DataSourceError) as error:
        parse_metrics_zip(_zip_bytes(f"{header}\n{ROW_1}\n"))

    assert (
        "缺列：sum_toptrader_long_short_ratio, sum_taker_long_short_vol_ratio"
        in str(error.value)
    )


def test_empty_csv_is_reported() -> None:
    """只有表头、没有数据行 → 报错。"""
    with pytest.raises(DataSourceError) as error:
        parse_metrics_zip(_zip_bytes(f"{HEADER}\n"))

    assert "没有数据行" in str(error.value)


def test_bad_number_row_reports_line_number() -> None:
    """坏数字 → 报错并带 1 起算的行号（第 2 行 = 第一条数据）。"""
    broken = "2026-12-17 00:00:00,BTCUSDT,abc,1.0,1.0,1.0,1.0,1.0"

    with pytest.raises(DataSourceError) as error:
        parse_metrics_zip(_zip_bytes(f"{HEADER}\n{broken}\n"))

    assert "第 2 行" in str(error.value)


def test_client_builds_the_archive_url() -> None:
    """URL = 归档模板（symbol + ISO 日期）；params 空、带 UA 头。"""
    transport = _BytesTransport(_zip_bytes(CSV_TEXT))
    client = BinanceMetricsClient(transport)

    points = client.fetch_day("BTCUSDT", date(2026, 12, 17))

    assert len(points) == EXPECTED_ROWS
    url, params, headers = transport.calls[0]
    assert url == (
        f"{BASE_URL}/data/futures/um/daily/metrics/BTCUSDT/"
        "BTCUSDT-metrics-2026-12-17.zip"
    )
    assert params == {}
    assert headers["User-Agent"].startswith("StructureSentinel")


def test_client_propagates_transport_errors() -> None:
    """传输层错误（DataSourceError）照原样抛出去。"""
    client = BinanceMetricsClient(_BytesTransport(boom="boom.network"))

    with pytest.raises(DataSourceError):
        client.fetch_day("BTCUSDT", date(2026, 12, 17))


@pytest.mark.parametrize(
    ("ratios", "expected"),
    [
        ([3.0, 2.0, 1.0], "LONG"),
        ([1.0, 2.0, 3.0], "SHORT"),
        ([1.0, 1.0, 1.0], "NONE"),
        ([1.0, 3.0, 2.0], "NONE"),
        ([1.0, 2.0], "NONE"),
        ([9.0, 8.0, 3.0, 2.0, 1.0], "LONG"),
    ],
)
def test_decay_side_matrix(ratios: list[float], expected: str) -> None:
    """多空比逐日递减 → LONG（多头持仓衰减）、递增 → SHORT（空头衰减）、其它/不足 → NONE。"""
    assert decay_side(ratios) == expected
