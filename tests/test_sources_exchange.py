"""卡 9-43：`services.sources.exchange` —— 东财 `push2his` 主连日线 → 报价（secid / 字段序 / 错误路径）。"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import pytest

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.exchange import (
    EXCHANGE_MARKETS,
    ExchangeClient,
    exchange_secid,
    quote_from_payload,
    quote_from_snapshot,
)

# 实测（2026-12-23，`113.hcm`）：日期, 开, 收, 高, 低, 量 —— 与新浪 `o,h,l,c` **不同序**
HC_ROW = "2026-12-23,3108,3120,3129,3106,414560"
HC_OPEN = 3108.0
HC_CLOSE = 3120.0
HC_HIGH = 3129.0
HC_LOW = 3106.0
HC_VOLUME = 414560.0
SHORT_ROW = "2026-12-23,3108,3120,3129,3106"


class _Recorder:
    """记录请求并返回固定载荷的传输替身。"""

    def __init__(self, payload: Mapping[str, Any]) -> None:
        self._payload = payload
        self.requests: list[tuple[str, dict[str, str], dict[str, str]]] = []

    def get_json(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Mapping[str, Any]:
        self.requests.append((url, dict(params), dict(headers)))
        return self._payload


@pytest.mark.parametrize(
    ("exchange", "symbol", "expected"),
    [
        ("SHFE", "HC", "113.hcm"),
        ("DCE", "I", "114.im"),
        ("CZCE", "MA", "115.mam"),
        ("shfe", " rb ", "113.rbm"),
    ],
    ids=["shfe", "dce", "czce", "lowercase-padded"],
)
def test_exchange_secid_hex(exchange: str, symbol: str, expected: str) -> None:
    """`secid` = `<市场>.<品种小写>m`；大小写与空白不影响。"""
    assert exchange_secid(exchange, symbol) == expected


def test_exchange_secid_rejects_unknown_exchange() -> None:
    """未登记的交易所必须报错（不猜市场号）。"""
    with pytest.raises(
        DataSourceError, match=r"exchange\.exchange 不支持的交易所：INE"
    ):
        exchange_secid("INE", "SC")


def test_kline_field_order_is_date_open_close_high_low_volume() -> None:
    """字段序是「日期, 开, **收**, 高, 低, 量」——把收当高、或把高当收都会错，必须逐字钉住。"""
    quote = quote_from_payload({"data": {"name": "热卷主连", "klines": [HC_ROW]}})

    assert quote["trade_date"] == "2026-12-23"
    assert quote["open"] == HC_OPEN
    assert quote["last"] == HC_CLOSE
    assert quote["high"] == HC_HIGH
    assert quote["low"] == HC_LOW
    assert quote["volume"] == HC_VOLUME
    assert quote["name"] == "热卷主连"
    assert (quote["open"], quote["last"], quote["high"], quote["low"]) == (
        HC_OPEN,
        HC_CLOSE,
        HC_HIGH,
        HC_LOW,
    )


def test_klines_failure_keeps_none() -> None:
    """空数组 / 字段不足 / 非数值：一律 `DataSourceError`（绝不填 0 冒充报价）。"""
    with pytest.raises(DataSourceError, match=r"exchange\.klines 为空：热卷主连"):
        quote_from_payload({"data": {"name": "热卷主连", "klines": []}})
    with pytest.raises(DataSourceError) as short:
        quote_from_payload({"data": {"name": "热卷主连", "klines": [SHORT_ROW]}})
    assert str(short.value) == f"exchange.klines 行字段不足：{SHORT_ROW}"
    bad = "2026-12-23,3108,x,3129,3106,414560"
    with pytest.raises(DataSourceError) as broken:
        quote_from_payload({"data": {"name": "热卷主连", "klines": [bad]}})
    assert str(broken.value) == f"exchange.klines 数值非法：{bad}"


def test_exchange_client_passes_through_extra_sections() -> None:
    """源若附带 `rules` 等段，客户端原样带回（适配器据此覆盖静态规格表）。"""
    payload = {
        "data": {
            "name": "热卷主连",
            "klines": [HC_ROW],
            "rules": {"tick_size": 5.0},
            "taker_buy_ratio": 0.57,
        }
    }

    quote = ExchangeClient(_Recorder(payload)).fetch("HC", exchange="SHFE")

    assert quote["rules"] == {"tick_size": 5.0}
    assert quote["taker_buy_ratio"] == pytest.approx(0.57)


def test_exchange_markets_table_is_frozen() -> None:
    """三个交易所的市场号写死在表里：日后加交易所必须显式改这里。"""
    assert EXCHANGE_MARKETS == {"SHFE": "113", "DCE": "114", "CZCE": "115"}


# ---------------------------------------------------------------- 降级源（push2 快照）

HC_SNAPSHOT = {
    "f43": 3120,
    "f44": 3129,
    "f45": 3106,
    "f46": 3108,
    "f58": "热卷主连",
    "f59": 0,
    "f161": 178929,
}
I_SNAPSHOT = {
    "f43": 6215,
    "f44": 6280,
    "f45": 6160,
    "f46": 6175,
    "f58": "铁矿石主连",
    "f59": 1,
    "f161": 131287,
}
HC_LAST = 3120.0
HC_SNAP_HIGH = 3129.0
HC_SNAP_LOW = 3106.0
HC_SNAP_VOLUME = 178929.0
I_LAST = 621.5
I_HIGH = 628.0
I_LOW = 616.0


def test_snapshot_scales_by_decimals() -> None:
    """快照的价格是整数 + `f59` 小数位：`f59=1` 的铁矿石 6215 → 621.5（不缩放会差 10 倍）。"""
    hot = quote_from_snapshot({"data": HC_SNAPSHOT})
    iron = quote_from_snapshot({"data": I_SNAPSHOT})

    assert (hot["last"], hot["high"], hot["low"]) == (
        HC_LAST,
        HC_SNAP_HIGH,
        HC_SNAP_LOW,
    )
    assert (iron["last"], iron["high"], iron["low"]) == (I_LAST, I_HIGH, I_LOW)
    assert iron["trade_date"] is None


def test_snapshot_rejects_bad_fields() -> None:
    """小数位非法 / 价格不是数 → 报错（不猜价格）。"""
    with pytest.raises(DataSourceError, match=r"exchange\.snapshot\.f59 非法小数位"):
        quote_from_snapshot({"data": {**HC_SNAPSHOT, "f59": "0"}})
    with pytest.raises(DataSourceError, match=r"exchange\.snapshot\.f43 缺失或非数值"):
        quote_from_snapshot({"data": {**HC_SNAPSHOT, "f43": None}})


class _KlineDownTransport:
    """`push2his` 一律断连、`push2` 快照正常 —— 复刻 2026-12-23 实测的限流现象。"""

    def __init__(self, snapshot: Mapping[str, Any]) -> None:
        self._snapshot = snapshot
        self.urls: list[str] = []

    def get_json(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Mapping[str, Any]:
        self.urls.append(url)
        if "push2his" in url:
            raise DataSourceError(
                "网络请求失败：Server disconnected without sending a response."
            )
        return {"data": self._snapshot}


def test_client_falls_back_to_snapshot_when_kline_is_throttled() -> None:
    """日线源被限流时降级到 `push2` 快照（另一 host），报价仍然可用。"""
    transport = _KlineDownTransport(HC_SNAPSHOT)

    quote = ExchangeClient(transport, attempts=1).fetch("HC", exchange="SHFE")

    assert quote["last"] == HC_LAST
    assert quote["high"] == HC_SNAP_HIGH
    assert quote["low"] == HC_SNAP_LOW
    assert any("push2his" in url for url in transport.urls)
    assert transport.urls[-1].startswith("https://push2.eastmoney.com/api/qt/stock/get")


SINA_JSONP = (
    "/*<script>location.href='//sina.com';</script>*/\n"
    'var _HC0=([{"d":"2026-12-23","o":"3108.000","h":"3129.000","l":"3106.000",'
    '"c":"3120.000","v":"414560","p":"178929"}]);'
)


class _SinaOnlyTransport:
    """东财两源都断连、只有新浪 JSONP 正常（2026-12-23 实测限流场景）。"""

    def __init__(self, text: str) -> None:
        self._text = text
        self.json_urls: list[str] = []
        self.text_urls: list[str] = []

    def get_json(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Mapping[str, Any]:
        self.json_urls.append(url)
        raise DataSourceError(
            "网络请求失败：Server disconnected without sending a response."
        )

    def get_text(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> str:
        self.text_urls.append(url)
        return self._text


def test_client_falls_back_to_sina_when_eastmoney_is_blocked() -> None:
    """东财两级都失败时用**新浪日线**（第三级）兜底：字段是 `d/o/h/l/c/v`（收在 c）。"""
    transport = _SinaOnlyTransport(SINA_JSONP)

    quote = ExchangeClient(transport, attempts=1).fetch("HC", exchange="SHFE")

    assert quote["last"] == HC_LAST
    assert quote["high"] == HC_SNAP_HIGH
    assert quote["low"] == HC_SNAP_LOW
    assert quote["trade_date"] == "2026-12-23"
    assert any("eastmoney" in url for url in transport.json_urls)
    assert transport.text_urls and "sina" in transport.text_urls[-1]


def test_client_reports_all_three_sources_when_everything_fails() -> None:
    """三级全失败 → 一条汇总错误（含每级源名，便于定位），不编造价格。"""
    with pytest.raises(DataSourceError) as error:
        ExchangeClient(_Recorder({"data": None}), attempts=1).fetch("HC")

    message = str(error.value)
    assert "exchange 全部行情源失败" in message
    assert "push2his:" in message
    assert "push2:" in message
    assert "sina:" in message
