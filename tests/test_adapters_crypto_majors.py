"""卡 9-36 阶段 A：Binance 现货主流币（bnb/xrp/sol/trx/hype/zec/link/ada）登记与参数。"""

from __future__ import annotations

import pytest

from structure_sentinel.services.adapters import (
    adapter_for,
    available_instruments,
    get_params,
)
from structure_sentinel.services.adapters.binance_spot import (
    MAJOR_INSTRUMENTS,
    SPOT_INSTRUMENTS,
)
from structure_sentinel.services.adapters.btc import BTC_PARAMS, CryptoAdapter

EXPECTED_SYMBOLS: dict[str, str] = {
    "bnb": "BNBUSDT",
    "xrp": "XRPUSDT",
    "sol": "SOLUSDT",
    "trx": "TRXUSDT",
    "hype": "HYPEUSDT",
    "zec": "ZECUSDT",
    "link": "LINKUSDT",
    "ada": "ADAUSDT",
}
NAMES = sorted(EXPECTED_SYMBOLS)
FUEL_BINS = 24
FUEL_LOOKBACK_BARS = 168
TOKEN_NAMES = frozenset(
    {
        "paxg",
        "xaut",
        "nvda_b",
        "tsla_b",
        "aapl_b",
        "msft_b",
        "mstr_b",
        "coin_b",
    }
)


def test_symbols_are_exact() -> None:
    assert {
        name: params.symbol for name, params in MAJOR_INSTRUMENTS.items()
    } == EXPECTED_SYMBOLS


def test_all_eight_are_registered() -> None:
    assert set(EXPECTED_SYMBOLS) <= set(available_instruments())


def test_spot_instruments_are_not_diluted() -> None:
    """9-14 日报的「加密 10」按 SPOT_INSTRUMENTS 定义：新增主流币不得混进这张表。"""
    assert set(SPOT_INSTRUMENTS) == TOKEN_NAMES
    assert set(SPOT_INSTRUMENTS).isdisjoint(EXPECTED_SYMBOLS)


@pytest.mark.parametrize("name", NAMES)
def test_params_are_crypto_profile(name: str) -> None:
    params = MAJOR_INSTRUMENTS[name]

    assert params.instrument == name
    assert params.asset_class == "CRYPTO"
    assert params.exchange == "Binance"
    assert params.timeframe == "SWING"
    assert params.fuel_source == "volume_profile"
    assert params.fuel_bins == FUEL_BINS
    assert params.fuel_lookback_bars == FUEL_LOOKBACK_BARS


@pytest.mark.parametrize("name", NAMES)
def test_json_matches_code_defaults(name: str) -> None:
    assert get_params(name) == MAJOR_INSTRUMENTS[name]


@pytest.mark.parametrize("name", NAMES)
def test_only_difference_from_btc_is_instrument_symbol_and_fuel_source(
    name: str,
) -> None:
    params = MAJOR_INSTRUMENTS[name]
    differences = {
        field
        for field in params.__slots__
        if getattr(params, field) != getattr(BTC_PARAMS, field)
    }

    assert differences == {"instrument", "symbol", "fuel_source"}


@pytest.mark.parametrize("name", NAMES)
def test_adapter_for_returns_crypto_adapter(name: str) -> None:
    adapter = adapter_for(name)

    assert isinstance(adapter, CryptoAdapter)
    assert adapter.params.symbol == EXPECTED_SYMBOLS[name]
