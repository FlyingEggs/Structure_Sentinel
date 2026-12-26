"""卡 6a：品种参数金标——**每个** data/instruments/*.json 的覆盖值都必须被钉住。

为什么需要它：`test_repo_json_matches_code_defaults` 只验证"JSON 的键在代码里有默认值"，
不钉住**数值**。于是 gold/rebar/soybean_meal 的覆盖值改了不影响任何测试——
"改参数不改代码"变成"改参数没人知道"。

三条防线：
1. 每个 JSON 的每个键都必须在 GOLDEN 里出现（新增键 → 红）；
2. GOLDEN 的值必须等于 `get_params()` 实际值（改数值 → 红）；
3. 目录里出现新 JSON 但没写金标 → 红（新增品种必须被看见）。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from structure_sentinel.models.contracts import DisciplineParams, InstrumentParams
from structure_sentinel.services.adapters import get_params
from structure_sentinel.services.adapters.params_io import load_instrument_params

PARAMS_DIR = Path(__file__).resolve().parents[1] / "data" / "instruments"
# 卡 8-1：6 → 14（btc/eth/gold/nvda/rebar/soybean_meal + 8 个 Binance 现货代币标的）；
# 卡 9-36 阶段 A：14 → 22（+8 个现货主流币 bnb/xrp/sol/trx/hype/zec/link/ada）；
# 卡 9-36 阶段 B：22 → 68（+46 只美股）；阶段 C：68 → 86（+18 个商品）
EXPECTED_INSTRUMENTS = 86


# 金标：键 = JSON 里出现过的键，值 = 期望生效值。
# 「discipline」写成 (每日次数, 冷静期分钟, 连亏阈值)，便于一眼看出三个数。

# 卡 8-1：8 个 Binance 现货代币标的共用一份金标，只有 instrument/symbol 不同
# （`fuel_source="volume_profile"`：Coinglass 没有它们的清算热图，L3 用成交密集区代理）。
SPOT_SYMBOLS: tuple[tuple[str, str], ...] = (
    ("paxg", "PAXGUSDT"),
    ("xaut", "XAUTUSDT"),
    ("nvda_b", "NVDABUSDT"),
    ("tsla_b", "TSLABUSDT"),
    ("aapl_b", "AAPLBUSDT"),
    ("msft_b", "MSFTBUSDT"),
    ("mstr_b", "MSTRBUSDT"),
    ("coin_b", "COINBUSDT"),
)

# 卡 9-36 阶段 A：池内 8 个现货主流币（同 `spot_params` 口径，只有 instrument/symbol 不同）。
MAJOR_SYMBOLS: tuple[tuple[str, str], ...] = (
    ("bnb", "BNBUSDT"),
    ("xrp", "XRPUSDT"),
    ("sol", "SOLUSDT"),
    ("trx", "TRXUSDT"),
    ("hype", "HYPEUSDT"),
    ("zec", "ZECUSDT"),
    ("link", "LINKUSDT"),
    ("ada", "ADAUSDT"),
)


# 卡 9-36 阶段 B：池内 46 只美股（(instrument, symbol, 交易所)）。
US_SYMBOLS: tuple[tuple[str, str, str], ...] = (
    ("aapl", "AAPL", "NASDAQ"),
    ("goog", "GOOG", "NASDAQ"),
    ("amzn", "AMZN", "NASDAQ"),
    ("spcx", "SPCX", "NASDAQ"),
    ("ant", "ANT", "NASDAQ"),
    ("avgo", "AVGO", "NASDAQ"),
    ("meta", "META", "NASDAQ"),
    ("tsm", "TSM", "NYSE"),
    ("lly", "LLY", "NYSE"),
    ("brk_a", "BRK_A", "NYSE"),
    ("brk_b", "BRK_B", "NYSE"),
    ("wmt", "WMT", "NASDAQ"),
    ("skhy", "SKHY", "NASDAQ"),
    ("mu", "MU", "NASDAQ"),
    ("amd", "AMD", "NASDAQ"),
    ("jpm", "JPM", "NYSE"),
    ("v", "V", "NYSE"),
    ("xom", "XOM", "NYSE"),
    ("jnj", "JNJ", "NYSE"),
    ("ma", "MA", "NYSE"),
    ("asml", "ASML", "NASDAQ"),
    ("csco", "CSCO", "NASDAQ"),
    ("abbv", "ABBV", "NYSE"),
    ("pltr", "PLTR", "NASDAQ"),
    ("cost", "COST", "NASDAQ"),
    ("panw", "PANW", "NASDAQ"),
    ("cvx", "CVX", "NYSE"),
    ("pg", "PG", "NYSE"),
    ("ko", "KO", "NYSE"),
    ("orcl", "ORCL", "NYSE"),
    ("ge", "GE", "NYSE"),
    ("mrk", "MRK", "NYSE"),
    ("hd", "HD", "NYSE"),
    ("bac", "BAC", "NYSE"),
    ("intc", "INTC", "NASDAQ"),
    ("unh", "UNH", "NYSE"),
    ("anet", "ANET", "NYSE"),
    ("pm", "PM", "NYSE"),
    ("nvs", "NVS", "NYSE"),
    ("rtx", "RTX", "NYSE"),
    ("txn", "TXN", "NASDAQ"),
    ("shel", "SHEL", "NYSE"),
    ("azn", "AZN", "NYSE"),
    ("tmo", "TMO", "NYSE"),
    ("cat", "CAT", "NYSE"),
    ("ibm", "IBM", "NYSE"),
)


def _us_golden(instrument: str, symbol: str, exchange: str) -> dict[str, Any]:
    """美股金标（与 nvda 同一份参数模板，只有 instrument/symbol/exchange 不同）。"""
    return {
        "instrument": instrument,
        "asset_class": "US_STOCK",
        "symbol": symbol,
        "exchange": exchange,
        "timeframe": "SWING",
        "max_leverage": 2.0,
        "max_risk_per_trade_pct": 0.02,
        "max_position_pct": 0.1,
        "stop_distance_pct": 0.015,
        "time_stop_days": 5,
        "anchor_symbols": ("NDX", "US10Y"),
        "blackout_events": ("FOMC", "EARNINGS"),
        "fuel_min_strength": 100_000_000.0,
        "discipline": (3, 60, 3),
    }


# 卡 9-36 阶段 C：池内 18 个商品（(instrument, symbol, 交易所)）。
COMMODITY_SYMBOLS: tuple[tuple[str, str, str], ...] = (
    ("hot_rolled_coil", "HC", "SHFE"),
    ("silver", "AG", "SHFE"),
    ("aluminum", "AL", "SHFE"),
    ("copper", "CU", "SHFE"),
    ("methanol", "MA", "CZCE"),
    ("pta", "TA", "CZCE"),
    ("soda_ash", "SA", "CZCE"),
    ("glass", "FG", "CZCE"),
    ("cotton", "CF", "CZCE"),
    ("sugar", "SR", "CZCE"),
    ("rapeseed_oil", "OI", "CZCE"),
    ("urea", "UR", "CZCE"),
    ("pvc", "V", "DCE"),
    ("polypropylene", "PP", "DCE"),
    ("ethylene_glycol", "EG", "DCE"),
    ("iron_ore", "I", "DCE"),
    ("coking_coal", "JM", "DCE"),
    ("hog", "LH", "DCE"),
)


def _commodity_golden(instrument: str, symbol: str, exchange: str) -> dict[str, Any]:
    """商品金标（与 rebar 同一份参数模板，只有 instrument/symbol/exchange 不同）。"""
    return {
        "instrument": instrument,
        "asset_class": "COMMODITY",
        "symbol": symbol,
        "exchange": exchange,
        "timeframe": "SWING",
        "max_leverage": 2.0,
        "max_risk_per_trade_pct": 0.02,
        "max_position_pct": 0.08,
        "stop_distance_pct": 0.02,
        "time_stop_days": 10,
        "anchor_symbols": ("DXY",),
        "blackout_events": ("USDA", "OPEC"),
        "stop_method": "ATR",
        "atr_multiplier": 2.5,
        "fuel_min_strength": 5000.0,
        "blackout_minutes_before": 30,
        "blackout_minutes_after": 30,
        "programmatic_report_filed": False,
        "discipline": (2, 120, 2),
    }


def _spot_golden(instrument: str, symbol: str) -> dict[str, Any]:
    """Binance 现货代币标的的金标（参数起点 = btc 加密默认，见卡 8-1 D2）。"""
    return {
        "instrument": instrument,
        "asset_class": "CRYPTO",
        "symbol": symbol,
        "exchange": "Binance",
        "timeframe": "SWING",
        "max_leverage": 3.0,
        "max_risk_per_trade_pct": 0.02,
        "max_position_pct": 0.1,
        "stop_distance_pct": 0.02,
        "time_stop_days": 5,
        "anchor_symbols": ("DXY", "NDX", "US10Y"),
        "blackout_events": ("FOMC", "CPI", "NFP"),
        "fuel_source": "volume_profile",
        "fuel_bins": 24,
        "fuel_lookback_bars": 168,
        "discipline": (3, 60, 3),
    }


GOLDEN: dict[str, dict[str, Any]] = {
    "btc": {
        "instrument": "btc",
        "asset_class": "CRYPTO",
        "symbol": "BTCUSDT",
        "exchange": "Binance",
        "timeframe": "SWING",
        "max_leverage": 3.0,
        "max_risk_per_trade_pct": 0.02,
        "max_position_pct": 0.1,
        "stop_distance_pct": 0.02,
        "time_stop_days": 5,
        "anchor_symbols": ("DXY", "NDX", "US10Y"),
        "blackout_events": ("FOMC", "CPI", "NFP"),
        "fuel_source": "snapshot",
        "fuel_bins": 24,
        "fuel_lookback_bars": 168,
        "discipline": (3, 60, 3),
    },
    "eth": {
        "instrument": "eth",
        "asset_class": "CRYPTO",
        "symbol": "ETHUSDT",
        "exchange": "Binance",
        "timeframe": "SWING",
        "max_leverage": 3.0,
        "max_risk_per_trade_pct": 0.02,
        "max_position_pct": 0.1,
        "stop_distance_pct": 0.025,
        "time_stop_days": 5,
        "anchor_symbols": ("DXY", "NDX", "US10Y"),
        "blackout_events": ("FOMC", "CPI", "NFP"),
        "discipline": (3, 60, 3),
    },
    "gold": {
        "instrument": "gold",
        "asset_class": "METAL",
        "symbol": "XAUUSD",
        "exchange": "COMEX",
        "timeframe": "SWING",
        "max_leverage": 2.0,
        "max_risk_per_trade_pct": 0.02,
        "max_position_pct": 0.1,
        "stop_distance_pct": 0.008,
        "time_stop_days": 5,
        "anchor_symbols": ("REAL_YIELD",),
        "blackout_events": ("FOMC", "CPI"),
        "fuel_min_strength": 210_000_000.0,
    },
    "nvda": {
        "instrument": "nvda",
        "asset_class": "US_STOCK",
        "symbol": "NVDA",
        "exchange": "NASDAQ",
        "timeframe": "SWING",
        "max_leverage": 2.0,
        "max_risk_per_trade_pct": 0.02,
        "max_position_pct": 0.1,
        "stop_distance_pct": 0.015,
        "time_stop_days": 5,
        "anchor_symbols": ("NDX", "US10Y"),
        "blackout_events": ("FOMC", "EARNINGS"),
        "fuel_min_strength": 100_000_000.0,
        "discipline": (3, 60, 3),
    },
    "rebar": {
        "instrument": "rebar",
        "asset_class": "COMMODITY",
        "symbol": "RB",
        "exchange": "SHFE",
        "timeframe": "SWING",
        "max_leverage": 2.0,
        "max_risk_per_trade_pct": 0.02,
        "max_position_pct": 0.08,
        "stop_distance_pct": 0.02,
        "time_stop_days": 10,
        "anchor_symbols": ("DXY",),
        "blackout_events": ("USDA", "OPEC"),
        "stop_method": "ATR",
        "atr_multiplier": 2.5,
        "fuel_min_strength": 5000.0,
        "blackout_minutes_before": 30,
        "blackout_minutes_after": 30,
        "programmatic_report_filed": False,
        "discipline": (2, 120, 2),
    },
    "soybean_meal": {
        "instrument": "soybean_meal",
        "asset_class": "COMMODITY",
        "symbol": "M",
        "exchange": "DCE",
        "timeframe": "SWING",
        "max_leverage": 2.0,
        "max_risk_per_trade_pct": 0.02,
        "max_position_pct": 0.08,
        "stop_distance_pct": 0.02,
        "time_stop_days": 10,
        "anchor_symbols": ("DXY",),
        "blackout_events": ("USDA", "OPEC"),
        "stop_method": "ATR",
        "atr_multiplier": 2.5,
        "fuel_min_strength": 5000.0,
        "blackout_minutes_before": 30,
        "blackout_minutes_after": 30,
        "programmatic_report_filed": False,
        "discipline": (2, 120, 2),
    },
    # 卡 8-1：Binance 现货代币标的（金属代币 + 股票代币）
    **{name: _spot_golden(name, symbol) for name, symbol in SPOT_SYMBOLS},
    # 卡 9-36 阶段 A：Binance 现货主流币（同一份金标形状）
    **{name: _spot_golden(name, symbol) for name, symbol in MAJOR_SYMBOLS},
    # 卡 9-36 阶段 B：池内 46 只美股（同一份美股金标，交易所随池内 market 码）
    **{
        name: _us_golden(name, symbol, exchange)
        for name, symbol, exchange in US_SYMBOLS
    },
    # 卡 9-36 阶段 C：池内 18 个商品（同一份商品金标，交易所按品种）
    **{
        name: _commodity_golden(name, symbol, exchange)
        for name, symbol, exchange in COMMODITY_SYMBOLS
    },
}


def _json_files() -> list[Path]:
    return sorted(PARAMS_DIR.glob("*.json"))


def _actual(name: str, key: str) -> Any:
    """取 ``get_params(name)`` 的某个字段；``discipline`` 折叠成三元组便于比较。"""
    params: InstrumentParams = get_params(name)
    if key == "discipline":
        discipline: DisciplineParams = params.discipline
        return (
            discipline.max_trades_per_day,
            discipline.cooldown_after_loss_minutes,
            discipline.no_trade_after_consecutive_losses,
        )
    return getattr(params, key)


def test_every_json_file_has_golden() -> None:
    """防线 3：目录里出现新 JSON 而没写金标 → 红（新增品种必须被看见）。"""
    missing = [path.stem for path in _json_files() if path.stem not in GOLDEN]

    assert missing == []


def test_golden_has_no_phantom_instrument() -> None:
    """金标里不许有目录里不存在的品种（删了 JSON 却留着金标同样是漂移）。"""
    present = {path.stem for path in _json_files()}

    assert sorted(set(GOLDEN) - present) == []


def test_every_json_key_is_pinned() -> None:
    """防线 1：JSON 里的每个键都必须在金标里（新增键 → 红）。"""
    unpinned: list[str] = []
    for path in _json_files():
        raw = json.loads(path.read_text(encoding="utf-8"))
        expected = GOLDEN[path.stem]
        unpinned.extend(f"{path.stem}.{key}" for key in raw if key not in expected)

    assert unpinned == []


@pytest.mark.parametrize("instrument", sorted(GOLDEN))
def test_golden_values_match_params(instrument: str) -> None:
    """防线 2：金标值必须等于实际生效值（改数值 → 红）。"""
    expected = GOLDEN[instrument]

    actual = {key: _actual(instrument, key) for key in expected}

    assert actual == expected


def test_params_dir_is_the_real_one() -> None:
    """自检：必须扫到 6 个品种文件，否则上面几条会空转。"""
    assert len(_json_files()) == len(GOLDEN) == EXPECTED_INSTRUMENTS


def test_overlay_keeps_unlisted_fields_at_defaults() -> None:
    """JSON 只写覆盖键：没写的字段必须保持代码默认值（防止整对象被替换）。"""
    base = get_params("btc", params_dir=Path("__absent__"))
    overlay = load_instrument_params(PARAMS_DIR / "gold.json", base=base)

    assert overlay.currency == base.currency
    assert overlay.bars_required == base.bars_required
    assert overlay.target_method == base.target_method


def test_get_params_reads_injected_directory(tmp_path: Path) -> None:
    """注入的目录必须真的被读（否则测试无法隔离真实品种文件）。"""
    (tmp_path / "btc.json").write_text(
        json.dumps({"max_leverage": 1.5}), encoding="utf-8"
    )

    assert get_params("btc", params_dir=tmp_path).max_leverage == pytest.approx(1.5)


def test_get_params_falls_back_when_file_missing(tmp_path: Path) -> None:
    """目录里没有该品种的 JSON 时，回落到代码默认值（不是报错、也不是空对象）。"""
    injected = get_params("btc", params_dir=tmp_path)
    baseline = get_params("btc", params_dir=Path("__absent__"))

    assert injected == baseline
    assert injected.instrument == "btc"
