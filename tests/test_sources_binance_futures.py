"""卡 7-2：Binance 合约公共端点（免 key）—— 字段映射 + 请求接线 + 拒绝路径。

只测「取数与翻译」：强平占比 / ETF 净流入这两项免费源根本没有，
所以本模块**不存在**它们的解析（由 ``funding_flow`` 降级说明）。
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

import pytest

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources import binance_futures as fut
from structure_sentinel.services.sources.binance_futures import (
    BinanceFuturesClient,
    change_pct,
    funding_of,
    long_short_of,
    long_short_values,
    oi_values,
    taker_delta,
    taker_ratio,
)

PREMIUM = {"symbol": "BTCUSDT", "lastFundingRate": "-0.0035", "markPrice": "48000"}
OI_ROWS = [
    {"symbol": "BTCUSDT", "sumOpenInterestValue": "5000000000.0", "timestamp": 1},
    {"symbol": "BTCUSDT", "sumOpenInterestValue": "5100000000.0", "timestamp": 2},
]
TAKER_ROWS = [
    {"buyVol": "100.0", "sellVol": "120.0", "buySellRatio": "0.8333", "timestamp": 1},
    {"buyVol": "150.0", "sellVol": "100.0", "buySellRatio": "1.5", "timestamp": 2},
]
LONG_SHORT = [
    {"symbol": "BTCUSDT", "longShortRatio": "2.1766", "longAccount": "0.6852"}
]
# 卡 7-4：多空比历史（旧 → 新），L3.6 用它算 crowding 分位
LONG_SHORT_HISTORY = [
    {"symbol": "BTCUSDT", "longShortRatio": "1.50", "longAccount": "0.60"},
    {"symbol": "BTCUSDT", "longShortRatio": "2.25", "longAccount": "0.69"},
]
ATTEMPTS = 2
SYMBOL = "BTCUSDT"
# 每个客户端方法对应的「合法响应」，用于参数接线测试
PAYLOADS: dict[str, object] = {
    "funding_rate": PREMIUM,
    "open_interest_usd": OI_ROWS,
    "taker_delta": TAKER_ROWS,
    "taker_ratio": TAKER_ROWS,
    "long_short_ratio": LONG_SHORT,
    "long_short_history": LONG_SHORT_HISTORY,
}


class _Transport:
    """记录请求并返回固定 payload 的传输替身。"""

    def __init__(self, payload: object) -> None:
        self._payload = payload
        self.calls: list[tuple[str, dict[str, str]]] = []

    def get_raw(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Any:
        self.calls.append((url, dict(params)))
        return self._payload


def test_funding_maps_last_funding_rate() -> None:
    """费率取 ``lastFundingRate``，负号不能丢（负=空头付费，是还债判定的前提）。"""
    assert funding_of(PREMIUM) == pytest.approx(-0.0035)


def test_oi_values_are_usd_notional() -> None:
    """持仓量取 ``sumOpenInterestValue``（USD），不是币数。"""
    assert oi_values(OI_ROWS) == pytest.approx((5_000_000_000.0, 5_100_000_000.0))


def test_taker_delta_is_buy_minus_sell_sum() -> None:
    """CVD 代理 = Σ(buyVol − sellVol)：第一期 -20、第二期 +50 → 合计 +30。"""
    assert taker_delta(TAKER_ROWS) == pytest.approx(30.0)


def test_taker_ratio_uses_latest_row() -> None:
    """买卖比取**最新**一期（服务端按时间升序返回）。"""
    assert taker_ratio(TAKER_ROWS) == pytest.approx(1.5)


def test_long_short_maps_ratio() -> None:
    """多空比取 ``longShortRatio``。"""
    assert long_short_of(LONG_SHORT) == pytest.approx(2.1766)


def test_long_short_values_keep_order() -> None:
    """多空比历史按服务端顺序（旧 → 新）逐期取出，不排序、不聚合（卡 7-4）。"""
    assert long_short_values(LONG_SHORT_HISTORY) == pytest.approx((1.5, 2.25))


def test_long_short_values_reject_missing_ratio() -> None:
    """缺 ``longShortRatio`` 要报出精确下标与字段（不许跳过该期）。"""
    with pytest.raises(DataSourceError, match=r"longShort\[1\]\.longShortRatio"):
        long_short_values([{"longShortRatio": "1.0"}, {"longAccount": "0.5"}])


def test_long_short_values_reject_non_array_with_exact_path() -> None:
    """外层不是数组时错误信息必须带 ``binance.futures.longShort`` 路径。"""
    with pytest.raises(DataSourceError) as error:
        long_short_values({"longShortRatio": "1.0"})

    assert str(error.value) == "binance.futures.longShort 必须是数组"


def test_long_short_values_reject_empty_array_with_exact_path() -> None:
    """空数组也算没数据，且错误要指明是哪个端点字段为空。"""
    with pytest.raises(DataSourceError) as error:
        long_short_values([])

    assert str(error.value) == "binance.futures.longShort 为空数组：没有数据可用"


def test_long_short_values_reject_non_object_row_with_exact_path() -> None:
    """某期不是对象时必须报出精确下标（不能只说"必须是 JSON 对象"）。"""
    with pytest.raises(DataSourceError) as error:
        long_short_values(["not-an-object"])

    assert str(error.value) == "binance.futures.longShort[0] 必须是 JSON 对象"


def test_long_short_history_uses_configurable_limit() -> None:
    """``long_short_history`` 的 limit 可覆盖（默认 LONG_SHORT_WINDOW）。"""
    transport = _Transport(LONG_SHORT_HISTORY)

    BinanceFuturesClient(transport).long_short_history(SYMBOL, limit=5)

    _, params = transport.calls[0]
    assert params == {"symbol": SYMBOL, "period": fut.INTERVAL, "limit": "5"}


@pytest.mark.parametrize(
    ("values", "expected"),
    [((100.0, 110.0), 10.0), ((100.0, 90.0), -10.0)],
)
def test_change_pct_uses_two_points(values: tuple[float, ...], expected: float) -> None:
    """OI 变化率 = (新/旧 − 1) × 100。"""
    assert change_pct(values) == pytest.approx(expected)


@pytest.mark.parametrize("values", [(), (100.0,), (0.0, 110.0)])
def test_change_pct_is_none_without_valid_base(values: tuple[float, ...]) -> None:
    """不足两点或基期 0 → None（不编造 0）。"""
    assert change_pct(values) is None


def test_client_wiring_uses_fapi_paths() -> None:
    """请求必须打到 ``fapi`` 的对应路径，并带 symbol/period/limit。"""
    transport = _Transport(PREMIUM)

    BinanceFuturesClient(transport).funding_rate("BTCUSDT")

    url, params = transport.calls[0]
    assert url.endswith("/fapi/v1/premiumIndex")
    assert params == {"symbol": "BTCUSDT"}


def test_client_wiring_for_oi_window() -> None:
    """持仓量请求带 period=1h 与 limit=2（两个点才能算变化）。"""
    transport = _Transport(OI_ROWS)

    BinanceFuturesClient(transport).open_interest_usd("BTCUSDT")

    url, params = transport.calls[0]
    assert url.endswith("/futures/data/openInterestHist")
    assert params["period"] == "1h"
    assert params["limit"] == str(fut.OI_WINDOW)


def test_client_wiring_for_taker_window() -> None:
    """主动买卖差按 ``TAKER_WINDOW`` 期聚合。"""
    transport = _Transport(TAKER_ROWS)

    BinanceFuturesClient(transport).taker_delta("BTCUSDT")

    _, params = transport.calls[0]
    assert params["limit"] == str(fut.TAKER_WINDOW)


def test_custom_base_url_is_honoured() -> None:
    """base_url 可注入（测试/镜像用）。"""
    transport = _Transport(PREMIUM)

    BinanceFuturesClient(transport, base_url="https://mirror.test").funding_rate(
        "BTCUSDT"
    )

    assert transport.calls[0][0].startswith("https://mirror.test")


@pytest.mark.parametrize(
    ("payload", "fragment"),
    [
        ({"lastFundingRate": None}, "lastFundingRate"),
        ({"lastFundingRate": "abc"}, "无法解析"),
        ({"lastFundingRate": True}, "必须是数值"),
        ("not-an-object", "必须是 JSON 对象"),
    ],
)
def test_funding_rejects_bad_payload(payload: object, fragment: str) -> None:
    """坏字段必须报错并指出路径（不填 0）。"""
    with pytest.raises(DataSourceError, match=fragment):
        funding_of(payload)


@pytest.mark.parametrize("payload", [[], {}, "rows", 42])
def test_oi_rejects_non_array(payload: object) -> None:
    """持仓量必须是数组（空数组也算没数据）。"""
    with pytest.raises(DataSourceError, match=r"必须是数组|为空数组"):
        oi_values(payload)


def test_oi_rejects_missing_usd_value() -> None:
    """缺 ``sumOpenInterestValue`` 时报出精确下标（不能拿币数顶替）。"""
    with pytest.raises(DataSourceError, match=r"oi\[0\]\.sumOpenInterestValue"):
        oi_values([{"sumOpenInterest": "105708.8"}])


def test_taker_rejects_missing_volume() -> None:
    """买卖量缺失同样要报错。"""
    with pytest.raises(DataSourceError, match=r"taker\[0\]\.buyVol"):
        taker_delta([{"sellVol": "1.0"}])


def test_taker_ratio_rejects_empty_rows() -> None:
    """空数组没有「最新一期」，必须报错而不是返回 0。"""
    with pytest.raises(DataSourceError, match="为空数组"):
        taker_ratio([])


def test_long_short_rejects_empty_rows() -> None:
    """多空比为空同样报错。"""
    with pytest.raises(DataSourceError, match="为空数组"):
        long_short_of([])


def test_retries_then_raises() -> None:
    """重试用尽后抛 ``DataSourceError``，且保留原始错误信息。"""

    class _Boom:
        def __init__(self) -> None:
            self.calls = 0

        def get_raw(self, url: str, *, params: Any, headers: Any) -> Any:
            self.calls += 1
            raise DataSourceError("boom")

    transport = _Boom()

    with pytest.raises(DataSourceError, match="boom"):
        BinanceFuturesClient(transport, attempts=ATTEMPTS).funding_rate("BTCUSDT")

    assert transport.calls == ATTEMPTS


# —— 卡 7-2 变异加固：把「参数」与「字段路径」逐条钉死（不靠 mutmut show 猜） ——
@pytest.mark.parametrize(
    ("method", "path_suffix", "expected_params"),
    [
        ("funding_rate", "/fapi/v1/premiumIndex", {"symbol": SYMBOL}),
        (
            "open_interest_usd",
            "/futures/data/openInterestHist",
            {"symbol": SYMBOL, "period": fut.INTERVAL, "limit": str(fut.OI_WINDOW)},
        ),
        (
            "taker_delta",
            "/futures/data/takerlongshortRatio",
            {"symbol": SYMBOL, "period": fut.INTERVAL, "limit": str(fut.TAKER_WINDOW)},
        ),
        (
            "taker_ratio",
            "/futures/data/takerlongshortRatio",
            {"symbol": SYMBOL, "period": fut.INTERVAL, "limit": "1"},
        ),
        (
            "long_short_ratio",
            "/futures/data/globalLongShortAccountRatio",
            {"symbol": SYMBOL, "period": fut.INTERVAL, "limit": "1"},
        ),
        (
            "long_short_history",
            "/futures/data/globalLongShortAccountRatio",
            {
                "symbol": SYMBOL,
                "period": fut.INTERVAL,
                "limit": str(fut.LONG_SHORT_WINDOW),
            },
        ),
    ],
)
def test_client_request_is_exact(
    method: str, path_suffix: str, expected_params: dict[str, str]
) -> None:
    """每个方法的请求地址与查询参数必须逐字正确（limit/window 写错就取错窗口）。"""
    transport = _Transport(PAYLOADS[method])

    getattr(BinanceFuturesClient(transport), method)(SYMBOL)

    url, params = transport.calls[0]
    assert url == f"{fut.DEFAULT_BASE_URL}{path_suffix}"
    assert params == expected_params


@pytest.mark.parametrize(
    ("payload", "fragment"),
    [
        ({"lastFundingRate": "abc"}, "binance.futures.lastFundingRate"),
        ({"lastFundingRate": None}, "binance.futures.lastFundingRate"),
        ({"lastFundingRate": True}, "binance.futures.lastFundingRate"),
    ],
)
def test_funding_error_carries_field_path(
    payload: Mapping[str, Any], fragment: str
) -> None:
    """错误信息必须带完整字段路径（否则排障只能猜是哪个字段）。"""
    with pytest.raises(DataSourceError, match=fragment):
        funding_of(payload)


@pytest.mark.parametrize(
    ("row", "fragment"),
    [
        (
            {"sumOpenInterest": "1.0"},
            r"binance\.futures\.oi\[0\]\.sumOpenInterestValue",
        ),
        (
            {"sumOpenInterestValue": "x"},
            r"binance\.futures\.oi\[0\]\.sumOpenInterestValue",
        ),
        ("not-an-object", r"binance\.futures\.oi\[0\] 必须是 JSON 对象"),
    ],
)
def test_oi_error_carries_field_path(row: object, fragment: str) -> None:
    """持仓量字段错误要带下标与字段名。"""
    with pytest.raises(DataSourceError, match=fragment):
        oi_values([row])


@pytest.mark.parametrize(
    ("row", "fragment"),
    [
        ({"buyVol": "1.0"}, r"binance\.futures\.taker\[0\]\.sellVol"),
        ({"sellVol": "1.0"}, r"binance\.futures\.taker\[0\]\.buyVol"),
        ({"buyVol": "1", "sellVol": "x"}, r"binance\.futures\.taker\[0\]\.sellVol"),
        ("not-an-object", r"binance\.futures\.taker\[0\] 必须是 JSON 对象"),
    ],
)
def test_taker_delta_error_carries_field_path(row: object, fragment: str) -> None:
    """买卖量缺一个也要报出精确字段（宁可不给代理值，也不猜）。"""
    with pytest.raises(DataSourceError, match=fragment):
        taker_delta([row])


@pytest.mark.parametrize(
    ("rows", "fragment"),
    [
        ([{"buyVol": "1", "sellVol": "1"}], r"buySellRatio"),
        ([{"buySellRatio": "x"}], r"buySellRatio"),
    ],
)
def test_taker_ratio_error_carries_field_path(
    rows: list[dict[str, str]], fragment: str
) -> None:
    """买卖比错误同样要带路径。"""
    with pytest.raises(DataSourceError, match=fragment):
        taker_ratio(rows)


@pytest.mark.parametrize(
    ("rows", "fragment"),
    [
        ([{"longAccount": "0.6"}], "longShortRatio"),
        ([{"longShortRatio": "x"}], "longShortRatio"),
    ],
)
def test_long_short_error_carries_field_path(
    rows: list[dict[str, str]], fragment: str
) -> None:
    """多空比错误要带路径。"""
    with pytest.raises(DataSourceError, match=fragment):
        long_short_of(rows)


def test_taker_ratio_reads_latest_row_of_three() -> None:
    """三行时仍取**最新**一行（防 ``rows[-1]`` 被改成别的位置）。"""
    rows = [
        {"buySellRatio": "0.5", "buyVol": "1", "sellVol": "2"},
        {"buySellRatio": "0.9", "buyVol": "1", "sellVol": "1"},
        {"buySellRatio": "1.7", "buyVol": "2", "sellVol": "1"},
    ]

    assert taker_ratio(rows) == pytest.approx(1.7)


def test_long_short_reads_latest_row_of_three() -> None:
    """多空比同样取最新一行。"""
    rows = [
        {"longShortRatio": "1.1"},
        {"longShortRatio": "1.6"},
        {"longShortRatio": "2.4"},
    ]

    assert long_short_of(rows) == pytest.approx(2.4)


def test_change_pct_uses_first_and_last_of_three() -> None:
    """三点序列必须用「首/末」，不是相邻两点。"""
    assert change_pct((100.0, 110.0, 121.0)) == pytest.approx(21.0)


# —— 变异加固：错误消息必须**整条相等**（只匹配关键词会漏掉 where 标签被改成 None）——
@pytest.mark.parametrize(
    ("call", "payload", "expected"),
    [
        (funding_of, "not-an-object", "binance.futures.premium 必须是 JSON 对象"),
        (oi_values, "rows", "binance.futures.openInterestHist 必须是数组"),
        (taker_delta, {}, "binance.futures.taker 必须是数组"),
        (taker_ratio, [], "binance.futures.taker 为空数组：没有数据可用"),
        (long_short_of, [], "binance.futures.longShort 为空数组：没有数据可用"),
        (taker_ratio, ["x"], "binance.futures.taker[0] 必须是 JSON 对象"),
        (long_short_of, ["x"], "binance.futures.longShort[0] 必须是 JSON 对象"),
    ],
)
def test_error_messages_are_exact(
    call: Callable[[object], object], payload: object, expected: str
) -> None:
    """错误消息逐字钉死：where 标签退化成 None 或下标错位都必须被抓到。"""
    with pytest.raises(DataSourceError) as error:
        call(payload)

    assert str(error.value) == expected
