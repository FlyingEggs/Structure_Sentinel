"""加密品种池的「非交易标的」名单（卡 9-29）：稳定币 + 包装/质押重复品。

为什么放在 ``services/sources/`` 而不是 ``services/pool_registry.py``：
``tests/test_architecture.py`` 禁止 services 顶层出现品种名（``BTC`` / ``ETH`` …），
而这两个名单里天然带 ``WBTC`` / ``WETH``（子串命中 ``BTC`` / ``ETH``）——
数据层（``services/sources/``）是架构测试明确豁免的「品种相关代码」。

口径沿用卡 8-2/8-3（``scripts/scan_spot_market.py`` 原样搬迁，语义不变）：
- ``STABLE_BASES``：稳定币，市值榜前 20 常年占 3–5 个位，必须显式剔除；
- ``WRAPPER_SYMBOLS``：包装/质押重复品（只是 BTC / ETH 的影子，不该占「币种」名额）。
"""

from __future__ import annotations

# 稳定币：市值榜前 20 常年占 3–5 个位（USDT/USDC/USDe/DAI…），必须显式剔除（卡 8-2）
STABLE_BASES: frozenset[str] = frozenset(
    {
        "USDT",
        "USDC",
        "USDE",
        "DAI",
        "USDS",
        "FDUSD",
        "TUSD",
        "USDP",
        "BUSD",
        "GUSD",
        "PYUSD",
        "RLUSD",
        "USDD",
        "U",
        "USD1",
    }
)
# 包装/质押重复品：只是 BTC/ETH 的影子，不该占「币种」名额（卡 8-2）
WRAPPER_SYMBOLS: frozenset[str] = frozenset(
    {
        "WBTC",
        "WETH",
        "STETH",
        "WSTETH",
        "WBETH",
        "CBETH",
        "RETH",
        "WBNB",
        "WSOL",
        "JITOSOL",
        "MSOL",
        "BNSOL",
    }
)

__all__ = ["STABLE_BASES", "WRAPPER_SYMBOLS"]
