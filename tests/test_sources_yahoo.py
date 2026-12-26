"""Yahoo 图表日线客户端（卡 9-48 D7）：外盘期货 `CL=F` → 与 metal 同形 quote。"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import pytest

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.yahoo import (
    CHART_PATH,
    DEFAULT_BASE_URL,
    YahooChartClient,
)

STAMP = 1767571200.0  # 2026-01-05T00:00:00Z
TRADE_DATE = "2026-01-05"
CRUDE_CLOSE = 58.42


def _chart(
    *,
    stamps: Any = None,
    quote: Mapping[str, Any] | None = None,
    result: Any = None,
) -> Mapping[str, Any]:
    """构造 chart 响应（默认：一根完整日线）。"""
    if result is not None:
        return {"chart": {"result": result}}
    return {
        "chart": {
            "result": [
                {
                    "timestamp": [STAMP] if stamps is None else stamps,
                    "indicators": {
                        "quote": [
                            quote
                            if quote is not None
                            else {
                                "open": [58.0],
                                "high": [59.15],
                                "low": [57.6],
                                "close": [58.42],
                                "volume": [1200.0],
                            }
                        ]
                    },
                }
            ]
        }
    }


class _Transport:
    def __init__(self, payload: Mapping[str, Any]) -> None:
        self._payload = payload
        self.calls: list[tuple[str, dict[str, str], dict[str, str]]] = []

    def get_json(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Mapping[str, Any]:
        self.calls.append((url, dict(params), dict(headers)))
        return self._payload


def test_yahoo_wiring_and_quote_shape() -> None:
    """URL 路径带代码、range/interval 固定、带浏览器 UA；输出段整对象相等。"""
    transport = _Transport(_chart())

    data = YahooChartClient(transport).fetch("CL=F")

    url, params, headers = transport.calls[0]
    assert url == f"{DEFAULT_BASE_URL}{CHART_PATH}/CL=F"
    assert params == {"range": "5d", "interval": "1d"}
    assert headers["user-agent"].startswith("Mozilla/5.0")
    assert data == {
        "name": "CL=F",
        "trade_date": TRADE_DATE,
        "open": 58.0,
        "last": 58.42,
        "high": 59.15,
        "low": 57.6,
        "volume": 1200.0,
        "source": "yahoo:CL=F",
    }


def test_yahoo_skips_trailing_null_bars() -> None:
    """末格 close 为 None（当日未收盘）→ 回退到最后一根有收盘价的 bar。"""
    payload = _chart(
        stamps=[STAMP, STAMP + 86_400.0],
        quote={
            "open": [58.0, None],
            "high": [59.15, None],
            "low": [57.6, None],
            "close": [58.42, None],
            "volume": [1200.0, None],
        },
    )

    data = YahooChartClient(_Transport(payload)).fetch("CL=F")

    assert data["last"] == CRUDE_CLOSE
    assert data["trade_date"] == TRADE_DATE


def test_yahoo_no_usable_bar_is_an_error() -> None:
    payload = _chart(
        quote={
            "open": [None],
            "high": [None],
            "low": [None],
            "close": [None],
            "volume": [None],
        }
    )

    with pytest.raises(DataSourceError, match=r"yahoo\.CL=F 没有收盘价非空的 bar"):
        YahooChartClient(_Transport(payload)).fetch("CL=F")


@pytest.mark.parametrize(
    ("payload", "pattern"),
    [
        ({"chart": "x"}, r"yahoo\.chart 必须是 JSON 对象"),
        ({"chart": {"result": "x"}}, r"yahoo\.chart\.result 必须是数组"),
        ({"chart": {"result": []}}, r"yahoo\.chart\.result 为空：CL=F"),
        ({"chart": {"result": ["x"]}}, r"yahoo\.chart\.result 为空：CL=F"),
        (
            {"chart": {"result": [{"timestamp": [STAMP]}]}},
            r"yahoo\.indicators 必须是 JSON 对象",
        ),
        (
            {
                "chart": {
                    "result": [{"timestamp": [STAMP], "indicators": {"quote": "x"}}]
                }
            },
            r"yahoo\.indicators\.quote 必须是数组",
        ),
        (
            {
                "chart": {
                    "result": [{"timestamp": [STAMP], "indicators": {"quote": []}}]
                }
            },
            r"yahoo\.indicators\.quote 为空：CL=F",
        ),
    ],
)
def test_yahoo_rejects_bad_envelope(payload: Mapping[str, Any], pattern: str) -> None:
    """每一层包装坏掉都要报出精确路径。"""
    with pytest.raises(DataSourceError, match=pattern):
        YahooChartClient(_Transport(payload)).fetch("CL=F")


def test_yahoo_rejects_non_numeric_timestamp() -> None:
    with pytest.raises(DataSourceError, match=r"yahoo\.timestamp 非数值"):
        YahooChartClient(_Transport(_chart(stamps=["2026-01-05"]))).fetch("CL=F")


def test_yahoo_rejects_non_array_timestamps() -> None:
    with pytest.raises(DataSourceError, match=r"yahoo\.timestamp 必须是数组"):
        YahooChartClient(_Transport(_chart(stamps="x"))).fetch("CL=F")


def test_yahoo_rejects_non_numeric_price() -> None:
    payload = _chart(
        quote={
            "open": [58.0],
            "high": ["x"],
            "low": [57.6],
            "close": [58.42],
            "volume": [1200.0],
        }
    )

    with pytest.raises(DataSourceError, match=r"yahoo\.high\[0\] 必须是数值：'x'"):
        YahooChartClient(_Transport(payload)).fetch("CL=F")


def test_yahoo_requires_other_ohlcv_cells() -> None:
    """close 有值但 open 缺失 → 报缺失（不拿 None 当 0）。"""
    payload = _chart(
        quote={
            "open": [None],
            "high": [59.15],
            "low": [57.6],
            "close": [58.42],
            "volume": [1200.0],
        }
    )

    with pytest.raises(DataSourceError, match=r"yahoo\.CL=F \[0\]\.open 缺失"):
        YahooChartClient(_Transport(payload)).fetch("CL=F")


def test_yahoo_short_columns_treated_as_missing() -> None:
    """并行数组某列比 timestamp 短 → 该格视作空（不 IndexError）。"""
    payload = _chart(
        stamps=[STAMP, STAMP],
        quote={
            "open": [58.0],
            "high": [59.15],
            "low": [57.6],
            "close": [58.42],
            "volume": [1200.0],
        },
    )

    data = YahooChartClient(_Transport(payload)).fetch("CL=F")

    assert data["last"] == CRUDE_CLOSE


def test_yahoo_rejects_non_array_columns() -> None:
    with pytest.raises(
        DataSourceError, match=r"yahoo\.indicators\.quote\.close 必须是数组"
    ):
        YahooChartClient(_Transport(_chart(quote={"close": "58.42"}))).fetch("CL=F")


def test_yahoo_rejects_missing_close_column() -> None:
    """连 close 列都没有 → 结构化报错（不 KeyError）。"""
    with pytest.raises(
        DataSourceError, match=r"yahoo\.indicators\.quote\.close 必须是数组"
    ):
        YahooChartClient(_Transport(_chart(quote={"open": [58.0]}))).fetch("CL=F")


# —— 卡 9-56：多根日线（bars） ——

SECONDS_PER_DAY = 86_400.0
BAR_COUNT = 3
BAR2_OPEN = 59.0
BAR2_HIGH = 60.15
BAR2_LOW = 58.6
BAR2_VOLUME = 1300.0
BAR3_CLOSE = 60.42


def _bars_chart() -> Mapping[str, Any]:
    """三根完整日线（收盘 58.42 / 59.42 / 60.42）。"""
    return _chart(
        stamps=[STAMP + index * SECONDS_PER_DAY for index in range(BAR_COUNT)],
        quote={
            "open": [58.0, 59.0, 60.0],
            "high": [59.15, 60.15, 61.15],
            "low": [57.6, 58.6, 59.6],
            "close": [58.42, 59.42, 60.42],
            "volume": [1200.0, 1300.0, 1400.0],
        },
    )


def test_yahoo_daily_bars_requests_six_months() -> None:
    """卡 9-56：多根日线用 ``range=6mo``（≈126 个交易日，够 100 根 bars_required）。"""
    transport = _Transport(_bars_chart())

    YahooChartClient(transport).fetch_daily_bars("CL=F", 2)

    _url, params, _headers = transport.calls[0]
    assert params == {"range": "6mo", "interval": "1d"}


def test_yahoo_daily_bars_returns_last_n_ascending() -> None:
    """只留最后 N 根，顺序保持升序（最旧 → 最新）。"""
    bars = YahooChartClient(_Transport(_bars_chart())).fetch_daily_bars("CL=F", 2)

    assert [bar.day for bar in bars] == ["2026-01-06", "2026-01-07"]
    assert bars[-1].close == BAR3_CLOSE
    assert bars[0].open == BAR2_OPEN
    assert bars[0].high == BAR2_HIGH
    assert bars[0].low == BAR2_LOW
    assert bars[0].volume == BAR2_VOLUME


def test_yahoo_daily_bars_skips_incomplete_bar() -> None:
    """任一带 OHLCV 缺失的 bar 直接跳过（不填 0、不猜）。"""
    payload = _chart(
        stamps=[STAMP, STAMP + SECONDS_PER_DAY],
        quote={
            "open": [58.0, 59.0],
            "high": [59.15, 60.15],
            "low": [57.6, 58.6],
            "close": [58.42, 59.42],
            "volume": [1200.0, None],
        },
    )

    bars = YahooChartClient(_Transport(payload)).fetch_daily_bars("CL=F", 5)

    assert [bar.day for bar in bars] == ["2026-01-05"]


def test_yahoo_daily_bars_all_incomplete_is_an_error() -> None:
    payload = _chart(
        quote={
            "open": [None],
            "high": [59.15],
            "low": [57.6],
            "close": [58.42],
            "volume": [1200.0],
        }
    )

    with pytest.raises(DataSourceError, match=r"yahoo\.CL=F 没有可用的日线"):
        YahooChartClient(_Transport(payload)).fetch_daily_bars("CL=F", 5)


def test_yahoo_daily_bars_count_must_be_positive() -> None:
    with pytest.raises(DataSourceError, match=r"yahoo\.count 必须 ≥ 1：0"):
        YahooChartClient(_Transport(_bars_chart())).fetch_daily_bars("CL=F", 0)
