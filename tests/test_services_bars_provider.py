"""卡 9-28：`services/bars_provider.py` —— 按资产类路由日线源（假传输驱动真实 client 解析）。"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any

import pytest

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services import bars_provider as bpr
from structure_sentinel.services import history
from structure_sentinel.services.bars_pool import BarPoint, PoolEntry
from structure_sentinel.services.sources import DataSourceError

NOW = datetime(2026, 12, 21, 0, 30, tzinfo=timezone.utc)
NOW_MS = int(NOW.timestamp() * 1000)
DAY_MS = 86_400_000
CRYPTO = PoolEntry(asset="crypto", symbol="BTCUSDT")
US = PoolEntry(asset="us", symbol="NVDA", market=105)
US_AMEX = PoolEntry(asset="us", symbol="SPY", market=107)
COMMODITY = PoolEntry(asset="commodity", symbol="RB")
BAR_EM = BarPoint("2026-12-17", 1.0, 2.0, 0.5, 1.5, 10.0)
BAR_1220 = BarPoint("2026-12-20", 1.0, 2.0, 0.5, 1.5, 10.0)
BAR_1219 = BarPoint("2026-12-19", 1.0, 2.0, 0.5, 1.5, 10.0)
EM_KLINE = {"data": {"klines": ["2026-12-17,1.0,1.5,2.0,0.5,10.0,0"]}}
TC_KLINE = {
    "data": {"usNVDA.OQ": {"day": [["2026-12-17", "1.0", "1.5", "2.0", "0.5", "10.0"]]}}
}
TC_EMPTY: dict[str, object] = {"data": {"usNVDA.OQ": {"day": []}}}
SINA_US_ROWS = [
    {"d": "2026-12-17", "o": "1.0", "h": "2.0", "l": "0.5", "c": "1.5", "v": "10.0"}
]
FUTURES_JSONP = (
    'var _RB0=([{"d": "2026-12-17", "o": "1.0", "h": "2.0", "l": "0.5", '
    '"c": "1.5", "v": "10.0", "p": "100.0"}]);'
)
FUTURES_EMPTY = "var _RB0=([]);"


class FakePort:
    """按 URL 子串分派的 ``HttpPort`` 替身（记录请求；可注入异常实例）。"""

    def __init__(
        self,
        *,
        json_by: Mapping[str, object] | None = None,
        value_by: Mapping[str, object] | None = None,
        text_by: Mapping[str, object] | None = None,
    ) -> None:
        self._json = dict(json_by or {})
        self._value = dict(value_by or {})
        self._text = dict(text_by or {})
        self.requests: list[tuple[str, dict[str, str]]] = []

    def _pick(
        self, table: Mapping[str, object], url: str, params: Mapping[str, str]
    ) -> object:
        self.requests.append((url, dict(params)))
        for key, value in table.items():
            if key in url:
                if isinstance(value, Exception):
                    raise value
                return value
        raise DataSourceError(f"没有配置响应：{url}")

    def get_raw(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Any:
        return self._pick(self._json, url, params)

    def get_json(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Mapping[str, Any]:
        value = self._pick(self._json, url, params)
        if not isinstance(value, Mapping):
            raise DataSourceError(f"get_json 需要对象：{url}")
        return value

    def get_json_value(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Any:
        return self._pick(self._value, url, params)

    def get_text(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> str:
        value = self._pick(self._text, url, params)
        if not isinstance(value, str):
            raise DataSourceError(f"get_text 需要文本：{url}")
        return value


def _ms(day: int) -> int:
    return int(datetime(2026, 12, day, tzinfo=timezone.utc).timestamp() * 1000)


def _kline(day: int, close: str = "1.5") -> list[object]:
    return [
        _ms(day),
        "1.0",
        "2.0",
        "0.5",
        close,
        "10.0",
        _ms(day) + DAY_MS - 1,
        "10.0",
        1,
        "5.0",
        "5.0",
        "0",
    ]


# ----------------------------------------------------------------------- crypto


def test_fetch_daily_crypto_drops_unclosed_and_requests_expected_params() -> None:
    port = FakePort(
        json_by={
            "binance": [_kline(19), _kline(20), _kline(21)],
        }
    )

    result = bpr.fetch_daily(CRYPTO, count=1, now=NOW, json_transport=port)

    assert result.bars == (BAR_1220,)
    assert result.source == "binance"
    assert result.failures == ()
    url, params = port.requests[0]
    assert url == history.DEFAULT_BASE_URL + history.KLINES_PATH
    assert params == {
        "symbol": "BTCUSDT",
        "interval": "1d",
        "startTime": str(NOW_MS - 6 * DAY_MS),  # count=1 + 5 天缓冲
        "endTime": str(NOW_MS),
        "limit": str(history.PAGE_LIMIT),
    }


def test_fetch_daily_crypto_takes_last_count_bars() -> None:
    port = FakePort(json_by={"binance": [_kline(19), _kline(20), _kline(21)]})

    result = bpr.fetch_daily(CRYPTO, count=2, now=NOW, json_transport=port)

    assert result.bars == (BAR_1219, BAR_1220)


def test_fetch_daily_crypto_raises_when_nothing_closed() -> None:
    port = FakePort(json_by={"binance": [_kline(21)]})

    with pytest.raises(DataSourceError, match="binance 已收盘日线为空：BTCUSDT"):
        bpr.fetch_daily(CRYPTO, count=1, now=NOW, json_transport=port)


def test_fetch_daily_crypto_builds_default_json_transport(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    port = FakePort(json_by={"binance": [_kline(20), _kline(21)]})
    seen: list[float] = []

    def _make(timeout: float) -> FakePort:
        seen.append(timeout)
        return port

    monkeypatch.setattr(bpr, "HttpxJsonTransport", _make)

    result = bpr.fetch_daily(CRYPTO, count=1, now=NOW, json_transport=None)

    assert seen == [30.0]
    assert result.bars == (BAR_1220,)


# --------------------------------------------------------------------------- us


def test_fetch_daily_us_prefers_eastmoney() -> None:
    port = FakePort(json_by={"push2his": EM_KLINE})

    result = bpr.fetch_daily(US, count=1, now=NOW, transport=port)

    assert result == bpr.FetchResult(bars=(BAR_EM,), source="eastmoney", failures=())
    assert len(port.requests) == 1
    _, params = port.requests[0]
    assert params["secid"] == "105.NVDA"
    assert params["beg"] == "20261119"


def test_fetch_daily_us_falls_back_to_tencent() -> None:
    port = FakePort(
        json_by={"push2his": DataSourceError("em boom"), "gtimg": TC_KLINE},
    )

    result = bpr.fetch_daily(US, count=1, now=NOW, transport=port)

    assert result == bpr.FetchResult(bars=(BAR_EM,), source="tencent", failures=())
    assert any(
        params.get("param", "").startswith("usNVDA.OQ,") for _, params in port.requests
    )


def test_fetch_daily_us_falls_back_to_sina() -> None:
    port = FakePort(
        json_by={
            "push2his": DataSourceError("em boom"),
            "gtimg": OSError("tc down"),
        },
        value_by={"sina": SINA_US_ROWS},
    )

    result = bpr.fetch_daily(US, count=1, now=NOW, transport=port)

    assert result == bpr.FetchResult(bars=(BAR_EM,), source="sina", failures=())


def test_fetch_daily_us_swallows_snapshot_validation_error() -> None:
    port = FakePort(
        json_by={
            "push2his": SnapshotValidationError("eastmoney_us.kline", "坏结构"),
            "gtimg": TC_KLINE,
        },
    )

    result = bpr.fetch_daily(US, count=1, now=NOW, transport=port)

    assert result.source == "tencent"


def test_fetch_daily_us_all_failures_are_reported_in_order() -> None:
    port = FakePort(
        json_by={
            "push2his": DataSourceError("em boom"),
            "gtimg": OSError("tc down"),
        },
        value_by={"sina": ValueError("sina bad")},
    )

    result = bpr.fetch_daily(US, count=1, now=NOW, transport=port)

    assert result.bars == ()
    assert result.source is None
    assert result.failures == (
        "eastmoney: DataSourceError: em boom",
        "tencent: OSError: tc down",
        "sina: ValueError: sina bad",
    )


def test_fetch_daily_us_empty_rows_count_as_failures() -> None:
    port = FakePort(
        json_by={"push2his": {"data": {"klines": []}}, "gtimg": TC_EMPTY},
        value_by={"sina": []},
    )

    result = bpr.fetch_daily(US, count=1, now=NOW, transport=port)

    assert result.bars == ()
    assert result.source is None
    assert result.failures == (
        "eastmoney: 空日线",
        "tencent: 空日线",
        "sina: 空日线",
    )


def test_fetch_daily_us_amex_skips_tencent() -> None:
    port = FakePort(
        json_by={"push2his": DataSourceError("em boom"), "gtimg": TC_KLINE},
        value_by={"sina": DataSourceError("sina boom")},
    )

    result = bpr.fetch_daily(US_AMEX, count=1, now=NOW, transport=port)

    assert result.bars == ()
    assert result.source is None
    assert result.failures == (
        "eastmoney: DataSourceError: em boom",
        "sina: DataSourceError: sina boom",
    )
    assert all("gtimg" not in url for url, _ in port.requests)


def test_fetch_daily_us_requires_market() -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        bpr.fetch_daily(
            PoolEntry(asset="us", symbol="NVDA"),
            count=1,
            now=NOW,
            transport=FakePort(),
        )

    assert excinfo.value.field == "bars_provider.market"
    assert excinfo.value.detail == "us 品种必须带 market"


# -------------------------------------------------------------------- commodity


def test_fetch_daily_commodity_maps_sina_futures_rows() -> None:
    port = FakePort(text_by={"stock2": FUTURES_JSONP})

    result = bpr.fetch_daily(COMMODITY, count=1, now=NOW, transport=port)

    assert result == bpr.FetchResult(bars=(BAR_EM,), source="sina_futures", failures=())
    assert port.requests[-1][1] == {"symbol": "RB0"}


def test_fetch_daily_commodity_raises_on_empty_bars() -> None:
    port = FakePort(text_by={"stock2": FUTURES_EMPTY})

    with pytest.raises(DataSourceError, match="sina_futures 日线为空：RB"):
        bpr.fetch_daily(COMMODITY, count=1, now=NOW, transport=port)


def test_fetch_daily_commodity_builds_default_http_transport(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    port = FakePort(text_by={"stock2": FUTURES_JSONP})
    seen: list[float] = []

    def _make(*, timeout_s: float) -> FakePort:
        seen.append(timeout_s)
        return port

    monkeypatch.setattr(bpr, "HttpxTransport", _make)

    result = bpr.fetch_daily(COMMODITY, count=1, now=NOW, timeout_s=7.5)

    assert seen == [7.5]
    assert result.bars == (BAR_EM,)


# ---------------------------------------------------------------------- guards


@pytest.mark.parametrize("count", [0, -3])
def test_fetch_daily_rejects_non_positive_count(count: int) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        bpr.fetch_daily(CRYPTO, count=count, now=NOW, json_transport=FakePort())

    assert excinfo.value.field == "bars_provider.count"
    assert excinfo.value.detail == "count 必须 ≥ 1"


def test_fetch_daily_rejects_unknown_asset() -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        bpr.fetch_daily(
            PoolEntry(asset="forex", symbol="EURUSD"),
            count=1,
            now=NOW,
            transport=FakePort(),
        )

    assert excinfo.value.field == "bars_provider.asset"
    assert excinfo.value.detail == "未知资产类：forex"


# ------------------------------------------------------- UTC 日期 / 边界 / 分页


def test_fetch_daily_crypto_keeps_bar_closed_exactly_at_midnight() -> None:
    midnight = datetime(2026, 12, 21, 0, 0, tzinfo=timezone.utc)
    port = FakePort(json_by={"binance": [_kline(20), _kline(21)]})

    result = bpr.fetch_daily(CRYPTO, count=1, now=midnight, json_transport=port)

    assert result.bars == (BAR_1220,)


def test_fetch_daily_crypto_uses_utc_date_for_history_rows() -> None:
    # 20:00 UTC 的行在 UTC+8 本机是次日 04:00 —— 日期必须按 UTC 取（否则差一天）
    late_ms = int(datetime(2026, 12, 19, 20, 0, tzinfo=timezone.utc).timestamp() * 1000)
    row = [late_ms, "1.0", "2.0", "0.5", "1.5", "10.0"]
    port = FakePort(json_by={"binance": [row]})

    result = bpr.fetch_daily(CRYPTO, count=1, now=NOW, json_transport=port)

    assert result.bars[0].date == "2026-12-19"


def test_fetch_daily_us_uses_utc_date_for_as_of() -> None:
    # 17:00 UTC 在 UTC+8 本机是次日 —— as_of 必须是 UTC 日期（beg 由它反推）
    late_now = datetime(2026, 12, 21, 17, 0, tzinfo=timezone.utc)
    port = FakePort(json_by={"push2his": EM_KLINE})

    bpr.fetch_daily(US, count=1, now=late_now, transport=port)

    _, params = port.requests[0]
    assert params["beg"] == "20261119"


class PagingPort(FakePort):
    """binance klines 分页替身：每页恰好 ``limit`` 行（从 ``startTime`` 起每天一根）。"""

    def get_raw(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Any:
        self.requests.append((url, dict(params)))
        limit = int(params["limit"])
        start = int(params["startTime"])
        return [
            [start + index * DAY_MS, "1.0", "2.0", "0.5", "1.5", "10.0"]
            for index in range(limit)
        ]


def test_fetch_daily_crypto_stops_at_page_cap() -> None:
    port = PagingPort()

    with pytest.raises(SnapshotValidationError) as excinfo:
        bpr.fetch_daily(CRYPTO, count=2500, now=NOW, json_transport=port)

    assert excinfo.value.field == "history.pages"
    assert "超过分页上限 2" in excinfo.value.detail
