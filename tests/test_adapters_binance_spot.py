"""卡 8-1：Binance 现货口径的代币化标的（金属代币 + 股票代币）登记与参数。"""

from __future__ import annotations

import pytest

from structure_sentinel.services.adapters import (
    adapter_for,
    available_instruments,
    get_params,
)
from structure_sentinel.services.adapters.binance_spot import SPOT_INSTRUMENTS
from structure_sentinel.services.adapters.btc import BTC_PARAMS, CryptoAdapter

EXPECTED_SYMBOLS: dict[str, str] = {
    "paxg": "PAXGUSDT",
    "xaut": "XAUTUSDT",
    "nvda_b": "NVDABUSDT",
    "tsla_b": "TSLABUSDT",
    "aapl_b": "AAPLBUSDT",
    "msft_b": "MSFTBUSDT",
    "mstr_b": "MSTRBUSDT",
    "coin_b": "COINBUSDT",
}
NAMES = sorted(EXPECTED_SYMBOLS)
FUEL_BINS = 24
FUEL_LOOKBACK_BARS = 168


def test_symbols_are_exact() -> None:
    """symbol 映射必须逐字（写错一个字母就会抓不到 K 线）。"""
    assert {
        name: params.symbol for name, params in SPOT_INSTRUMENTS.items()
    } == EXPECTED_SYMBOLS


def test_all_eight_are_registered() -> None:
    """8 个新标的必须进注册表（否则 `--instrument` 选不到、`adapter_for` 报未知品种）。"""
    assert set(EXPECTED_SYMBOLS) <= set(available_instruments())


@pytest.mark.parametrize("name", NAMES)
def test_params_are_crypto_profile(name: str) -> None:
    """口径：CRYPTO / Binance / volume_profile 代理（Coinglass 没有这些标的的热图）。"""
    params = SPOT_INSTRUMENTS[name]

    assert params.instrument == name
    assert params.asset_class == "CRYPTO"
    assert params.exchange == "Binance"
    assert params.timeframe == "SWING"
    assert params.fuel_source == "volume_profile"
    assert params.fuel_bins == FUEL_BINS
    assert params.fuel_lookback_bars == FUEL_LOOKBACK_BARS


@pytest.mark.parametrize("name", NAMES)
def test_json_matches_code_defaults(name: str) -> None:
    """`data/instruments/<name>.json` 必须与代码默认值一致，避免两套真相。"""
    assert get_params(name) == SPOT_INSTRUMENTS[name]


@pytest.mark.parametrize("name", NAMES)
def test_only_difference_from_btc_is_instrument_symbol_and_fuel_source(
    name: str,
) -> None:
    """与 btc 的差异必须收敛在「名字 / symbol / 燃料来源」三项，防止悄悄漂移。"""
    params = SPOT_INSTRUMENTS[name]
    differences = {
        field
        for field in params.__slots__
        if getattr(params, field) != getattr(BTC_PARAMS, field)
    }

    assert differences == {"instrument", "symbol", "fuel_source"}


@pytest.mark.parametrize("name", NAMES)
def test_adapter_for_returns_crypto_adapter(name: str) -> None:
    """复用 `CryptoAdapter`（不写新适配器）；构造期不发网络请求。"""
    adapter = adapter_for(name)

    assert isinstance(adapter, CryptoAdapter)
    assert adapter.params.symbol == EXPECTED_SYMBOLS[name]
