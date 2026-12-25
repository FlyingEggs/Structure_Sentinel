"""每日默认范围（卡 9-50）：**池（`data/pools/watchlist.json`）+ 金属** → 日报缺省品种表（52 个）。

为什么不直接用 `available_instruments()`（注册表 90）：注册表是**能力全集**（卡 9-36 起：18 crypto +
50 us + 20 commodity + 2 metal），而「天天看的那批」只有 52 个（用户 2026-12-25 拍板）：
美股前 20、币圈前 10、国内商品 20、金银 2。其余 38 个**不删**（注册表保留备用：`--instruments` 显式点名
或 `--all` 仍可跑），只是不再进每天的默认扫描。

数据源口径（用户 2026-12-25 同轮拍板）：**国内商品期货走国内源**（新浪/东财，4-6/9-43 既有）；
**美股、币圈、金银（以及后续的原油）走外网源**（东财美股/GEX、Binance、Binance 现货代币、Yahoo 外盘）。

约定：这里只放**注册表品种名**（`available_instruments()` 里的键），不放 symbol ——
`MA`（甲醇/万事达）与 `V`（PVC/Visa）这类同符号歧义是 9-36 C 踩过的坑。
"""

from __future__ import annotations

# 币圈前 10（≡ `data/pools/watchlist.json` 的 crypto 十只，CoinLore 市值榜 + Binance 现货）
CRYPTO_UNIVERSE: tuple[str, ...] = (
    "btc",
    "eth",
    "bnb",
    "xrp",
    "sol",
    "trx",
    "hype",
    "zec",
    "link",
    "ada",
)
# 金银（METAL 适配器；金报价走 Binance 现货代币，卡 9-47）
METAL_UNIVERSE: tuple[str, ...] = ("gold", "xag")
# 原油（卡 9-48 D7 并入；外盘口径：Yahoo CL=F + CFTC CL + ETF USO）——
# 不进 sina/东财的品种池（池是「国内源」的日线缓存口径），所以单列一段
ENERGY_UNIVERSE: tuple[str, ...] = ("crude_oil",)
# 国内商品期货 20（≡ 池的 commodity 二十只；行情/席位走国内源）
COMMODITY_UNIVERSE: tuple[str, ...] = (
    "soybean_meal",
    "rebar",
    "hot_rolled_coil",
    "methanol",
    "pta",
    "soda_ash",
    "glass",
    "pvc",
    "cotton",
    "iron_ore",
    "sugar",
    "polypropylene",
    "ethylene_glycol",
    "coking_coal",
    "hog",
    "silver",
    "aluminum",
    "rapeseed_oil",
    "urea",
    "copper",
)
# 美股前 20（东财市值榜前 20，2026-12-25 重建；行情走外网源：东财美股日线 + CBOE GEX + FRED）
US_UNIVERSE: tuple[str, ...] = (
    "aapl",
    "googl",
    "goog",
    "msft",
    "nvda",
    "amzn",
    "spcx",
    "ant",
    "meta",
    "avgo",
    "tsm",
    "tsla",
    "lly",
    "brk_a",
    "brk_b",
    "wmt",
    "skhy",
    "mu",
    "jpm",
    "v",
)
# 顺序固定（币圈 → 金属 → 原油 → 国内商品 → 美股）：日报按此顺序出块，逐轮可比
DEFAULT_UNIVERSE: tuple[str, ...] = (
    *CRYPTO_UNIVERSE,
    *METAL_UNIVERSE,
    *ENERGY_UNIVERSE,
    *COMMODITY_UNIVERSE,
    *US_UNIVERSE,
)

__all__ = [
    "COMMODITY_UNIVERSE",
    "CRYPTO_UNIVERSE",
    "DEFAULT_UNIVERSE",
    "ENERGY_UNIVERSE",
    "METAL_UNIVERSE",
    "US_UNIVERSE",
]
