"""Binance **现货**口径的标的（卡 8-1 金属代币 + 股票代币；卡 9-36 阶段 A 现货主流币）：只给 ``CryptoAdapter`` 提供参数。

卡 8-1 的口径（写在最高处，避免后来者误当永续）：

- 这些对子只有 Binance **现货**（``data-api.binance.vision``，本机可通；永续端点 ``fapi.binance.com`` 不可达）；
  用户按现货数据看结构、然后在永续上**手动下单**——本模块不碰任何永续/资金费率数据；
- 走 ``CryptoAdapter``（参数驱动、无品种分支），与 btc/eth 共用同一条供数/解析路径；
- ``fuel_source="volume_profile"``：Coinglass 没有这些标的的清算热图，L3 用成交密集区代理
  （``volume_profile`` 自报 ``source/quality=MEDIUM``，禁止让"成交换手量"看起来像"强平单"）；
- 参数起点照搬 ``btc`` 的加密默认（卡 8-1 D2：**本卡不调参**；ATR% 读数只做记录）。

卡 9-36 阶段 A：``MAJOR_INSTRUMENTS`` = 池内 8 个现货主流币（bnb/xrp/sol/trx/hype/zec/link/ada，符号 ``<BASE>USDT``），
参数复用同一个 ``spot_params``。**与 ``SPOT_INSTRUMENTS`` 分开**：9-14 日报的「加密 10」按后者定义（口径不动）。
"""

from __future__ import annotations

from structure_sentinel.models.contracts import InstrumentParams
from structure_sentinel.models.market import FUEL_SOURCE_VOLUME_PROFILE

LEVERAGE_CAP = 3.0
RISK_PER_TRADE_PCT = 0.02
MAX_POSITION_PCT = 0.10
STOP_DISTANCE_PCT = 0.02
TIME_STOP_DAYS = 5
ANCHOR_SYMBOLS: tuple[str, ...] = ("DXY", "NDX", "US10Y")
BLACKOUT_EVENTS: tuple[str, ...] = ("FOMC", "CPI", "NFP")
FUEL_BINS = 24
FUEL_LOOKBACK_BARS = 168


def spot_params(instrument: str, symbol: str) -> InstrumentParams:
    """Binance 现货品种的参数模板（可被 ``data/instruments/<instrument>.json`` 覆盖）。

    卡 8-2：扫描脚本（`scripts/scan_spot_market.py`）对「未登记的临时 symbol」复用同一份参数，
    保持与 8-1 的 8 个已登记品种完全一致的口径（`fuel_source=volume_profile` 等）。
    """
    return InstrumentParams(
        instrument=instrument,
        asset_class="CRYPTO",
        symbol=symbol,
        exchange="Binance",
        timeframe="SWING",
        max_leverage=LEVERAGE_CAP,
        max_risk_per_trade_pct=RISK_PER_TRADE_PCT,
        max_position_pct=MAX_POSITION_PCT,
        stop_distance_pct=STOP_DISTANCE_PCT,
        time_stop_days=TIME_STOP_DAYS,
        anchor_symbols=ANCHOR_SYMBOLS,
        blackout_events=BLACKOUT_EVENTS,
        fuel_source=FUEL_SOURCE_VOLUME_PROFILE,
        fuel_bins=FUEL_BINS,
        fuel_lookback_bars=FUEL_LOOKBACK_BARS,
    )


# 股票代币加 ``_b`` 后缀：避免与「美股 GEX 口径」的 nvda/msft 撞名（卡 8-1 D3）。
SPOT_INSTRUMENTS: dict[str, InstrumentParams] = {
    "paxg": spot_params("paxg", "PAXGUSDT"),
    "xaut": spot_params("xaut", "XAUTUSDT"),
    "nvda_b": spot_params("nvda_b", "NVDABUSDT"),
    "tsla_b": spot_params("tsla_b", "TSLABUSDT"),
    "aapl_b": spot_params("aapl_b", "AAPLBUSDT"),
    "msft_b": spot_params("msft_b", "MSFTBUSDT"),
    "mstr_b": spot_params("mstr_b", "MSTRBUSDT"),
    "coin_b": spot_params("coin_b", "COINBUSDT"),
}

# 卡 9-36 阶段 A：池内 8 个现货主流币（与 SPOT_INSTRUMENTS 分开，避免改动 9-14 的「加密 10」口径）。
MAJOR_INSTRUMENTS: dict[str, InstrumentParams] = {
    "bnb": spot_params("bnb", "BNBUSDT"),
    "xrp": spot_params("xrp", "XRPUSDT"),
    "sol": spot_params("sol", "SOLUSDT"),
    "trx": spot_params("trx", "TRXUSDT"),
    "hype": spot_params("hype", "HYPEUSDT"),
    "zec": spot_params("zec", "ZECUSDT"),
    "link": spot_params("link", "LINKUSDT"),
    "ada": spot_params("ada", "ADAUSDT"),
}
