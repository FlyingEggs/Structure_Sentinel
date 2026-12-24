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
