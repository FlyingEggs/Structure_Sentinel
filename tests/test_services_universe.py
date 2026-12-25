"""卡 9-50/9-48：`services.universe` —— 每日默认范围（53）与注册表 / 品种池的一致性。"""

from __future__ import annotations

import json
from pathlib import Path

from structure_sentinel.services.adapters import available_instruments, get_params
from structure_sentinel.services.universe import (
    COMMODITY_UNIVERSE,
    CRYPTO_UNIVERSE,
    DEFAULT_UNIVERSE,
    ENERGY_UNIVERSE,
    METAL_UNIVERSE,
    US_UNIVERSE,
)

POOL_PATH = Path("data/pools/watchlist.json")
# 用户 2026-12-25 拍板：币圈 10 / 金银 2 / 原油 1（卡 9-48 D7）/ 国内商品 20 / 美股 20
EXPECTED_PART_SIZES = (10, 2, 1, 20, 20)
EXPECTED_TOTAL = 53


def test_default_universe_sizes_are_pinned() -> None:
    """五段规模逐个钉死（改动 = 换在看范围，必须显式改卡）。"""
    assert (
        len(CRYPTO_UNIVERSE),
        len(METAL_UNIVERSE),
        len(ENERGY_UNIVERSE),
        len(COMMODITY_UNIVERSE),
        len(US_UNIVERSE),
    ) == EXPECTED_PART_SIZES
    assert len(DEFAULT_UNIVERSE) == EXPECTED_TOTAL
    assert ENERGY_UNIVERSE == ("crude_oil",)


def test_every_universe_name_is_registered() -> None:
    """默认范围里的每个名字都必须在注册表里（否则 `adapter_for` 直接炸）。"""
    known = set(available_instruments())
    assert [name for name in DEFAULT_UNIVERSE if name not in known] == []


def test_default_universe_has_no_duplicates() -> None:
    assert len(set(DEFAULT_UNIVERSE)) == len(DEFAULT_UNIVERSE)


def test_universe_parts_hold_exactly_one_asset_class_each() -> None:
    def classes(names: tuple[str, ...]) -> set[str]:
        return {get_params(name).asset_class for name in names}

    assert classes(CRYPTO_UNIVERSE) == {"CRYPTO"}
    assert classes(METAL_UNIVERSE) == {"METAL"}
    assert classes(ENERGY_UNIVERSE) == {"COMMODITY"}
    assert classes(COMMODITY_UNIVERSE) == {"COMMODITY"}
    assert classes(US_UNIVERSE) == {"US_STOCK"}


def test_pool_symbols_match_universe_per_class() -> None:
    """池（`data/pools/watchlist.json`）与默认范围的符号**逐类相等**（两处漂移会被抓到）。"""
    pool = json.loads(POOL_PATH.read_text(encoding="utf-8"))["assets"]
    for asset, names in (
        ("crypto", CRYPTO_UNIVERSE),
        ("us", US_UNIVERSE),
        ("commodity", COMMODITY_UNIVERSE),
    ):
        universe_symbols = sorted(get_params(name).symbol for name in names)
        pool_symbols = sorted(row["symbol"] for row in pool[asset])
        assert universe_symbols == pool_symbols, asset


def test_ambiguous_symbols_live_in_the_right_class() -> None:
    """同符号歧义（9-36 C 踩过）：`V` = PVC（商品）vs Visa（美股）—— 默认范围里两个都在，但各归各类。

    另一半：甲醇（`MA`）在范围内；万事达（同为 `MA`）本轮掉出前 20 → 不在范围内（仍可 `--instruments` 点名）。
    """
    assert {"pvc", "v"} <= set(DEFAULT_UNIVERSE)
    assert get_params("pvc").asset_class == "COMMODITY"
    assert get_params("v").asset_class == "US_STOCK"
    assert "methanol" in DEFAULT_UNIVERSE
    assert "ma" not in DEFAULT_UNIVERSE
