"""卡 9-29：`services/pool_registry.py` —— 三类选择 / 映射 / 组装 / 契约自检 / 摘要（纯函数）。"""

from __future__ import annotations

import pytest

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services import pool_registry as pr
from structure_sentinel.services.bars_pool import PoolEntry
from structure_sentinel.services.sources.eastmoney_us import UsRankRow

CRYPTO = PoolEntry(asset="crypto", symbol="BTCUSDT")
US = PoolEntry(asset="us", symbol="NVDA", market=105)
COMMODITY = PoolEntry(asset="commodity", symbol="RB")
STAMP = "2026-12-21T10:00:00Z"
# 避免裸数字触发 PLR2004
TWO = 2
THREE = 3
COMMODITY_CANDIDATES = 31


def _rank(symbol: str, market: int, cap: float = 1.0) -> UsRankRow:
    return UsRankRow(symbol=symbol, market=market, name=symbol, market_cap_usd=cap)


# ---------------------------------------------------------------- 卡 9-32 默认规模


def test_default_pool_sizes_are_pinned() -> None:
    """卡 9-32 缩到 (10, 50, 20)；卡 9-50 再把 us 缩到 20 —— 三者一起钉死。"""
    assert (
        pr.DEFAULT_CRYPTO_TOP,
        pr.DEFAULT_US_TOP,
        pr.DEFAULT_COMMODITY_TOP,
    ) == (10, 20, 20)


# ------------------------------------------------------------- crypto_candidates


def test_crypto_candidates_sorts_filters_and_takes_top() -> None:
    caps = [
        ("USDT", 900.0),  # 稳定币 → 剔除
        ("WBTC", 800.0),  # 包装品 → 剔除
        ("XMR", 700.0),  # 无 TRADING 的 XMRUSDT → 剔除
        ("ETH", 500.0),
        ("BTC", 1000.0),
        ("SOL", 300.0),
    ]
    trading = frozenset({"BTCUSDT", "ETHUSDT", "SOLUSDT"})

    result = pr.crypto_candidates(caps, trading, top=TWO)

    assert result == (("BTC", 1000.0), ("ETH", 500.0))


def test_crypto_candidates_keeps_all_when_top_exceeds_available() -> None:
    caps = [("ETH", 500.0), ("BTC", 1000.0)]

    result = pr.crypto_candidates(caps, frozenset({"BTCUSDT", "ETHUSDT"}), top=10)

    assert [base for base, _ in result] == ["BTC", "ETH"]


def test_crypto_candidates_empty_when_nothing_tradable() -> None:
    assert pr.crypto_candidates([("XMR", 700.0)], frozenset({"BTCUSDT"}), top=5) == ()


def test_crypto_candidates_accepts_top_of_one() -> None:
    caps = [("BTC", 1000.0), ("ETH", 500.0)]
    trading = frozenset({"BTCUSDT", "ETHUSDT"})

    assert pr.crypto_candidates(caps, trading, top=1) == (("BTC", 1000.0),)


@pytest.mark.parametrize("top", [0, -2])
def test_crypto_candidates_rejects_non_positive_top(top: int) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        pr.crypto_candidates([], frozenset(), top=top)

    assert excinfo.value.field == "pool_registry.top"
    assert excinfo.value.detail == "top 必须 ≥ 1"


def test_crypto_candidates_excludes_every_stable_and_wrapper() -> None:
    caps = [(name, 1.0) for name in sorted(pr.STABLE_BASES | pr.WRAPPER_SYMBOLS)]
    trading = frozenset(
        f"{name}{pr.QUOTE_ASSET}" for name in pr.STABLE_BASES | pr.WRAPPER_SYMBOLS
    )

    assert pr.crypto_candidates(caps, trading, top=10) == ()


# ---------------------------------------------------------------- crypto_entries


def test_crypto_entries_builds_pairs_and_dedupes() -> None:
    entries = pr.crypto_entries([("btc", 1.0), (" BTC ", 2.0), ("eth", 3.0)])

    assert entries == (
        PoolEntry(asset="crypto", symbol="BTCUSDT"),
        PoolEntry(asset="crypto", symbol="ETHUSDT"),
    )
    assert entries[0].market is None


@pytest.mark.parametrize("base", ["", "   "])
def test_crypto_entries_rejects_blank_base(base: str) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        pr.crypto_entries([(base, 1.0)])

    assert excinfo.value.field == "pool_registry.crypto"
    assert excinfo.value.detail == "base 不能为空"


def test_crypto_entries_empty_input_is_empty() -> None:
    assert pr.crypto_entries([]) == ()


# ------------------------------------------------------------------ us_selection


def test_us_selection_takes_top_and_keeps_market() -> None:
    rankings = [_rank("NVDA", 105), _rank("MSFT", 105), _rank("IBM", 106)]

    selection = pr.us_selection(rankings, top=TWO)

    assert selection.entries == (
        PoolEntry(asset="us", symbol="NVDA", market=105),
        PoolEntry(asset="us", symbol="MSFT", market=105),
    )
    assert selection.skipped == 0


def test_us_selection_skips_bad_market_blank_and_dupes() -> None:
    rankings = [
        _rank("BAD", 999),
        _rank("  ", 105),
        _rank("nvda", 105),
        _rank(" NVDA ", 106),
        _rank("AMD", 107),
    ]

    selection = pr.us_selection(rankings, top=10)

    assert selection.entries == (
        PoolEntry(asset="us", symbol="NVDA", market=105),
        PoolEntry(asset="us", symbol="AMD", market=107),
    )
    assert selection.skipped == THREE


def test_us_selection_stops_counting_skips_after_top_reached() -> None:
    rankings = [_rank("NVDA", 105), _rank("BAD", 999), _rank("MSFT", 105)]

    selection = pr.us_selection(rankings, top=1)

    assert selection.entries == (PoolEntry(asset="us", symbol="NVDA", market=105),)
    assert selection.skipped == 0


@pytest.mark.parametrize("top", [0, -1])
def test_us_selection_rejects_non_positive_top(top: int) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        pr.us_selection([], top=top)

    assert excinfo.value.field == "pool_registry.top"
    assert excinfo.value.detail == "top 必须 ≥ 1"


# ------------------------------------------------------------- commodity_entries


def test_commodity_entries_upper_strips_and_dedupes() -> None:
    entries = pr.commodity_entries([" rb ", "RB", "m"])

    assert entries == (
        PoolEntry(asset="commodity", symbol="RB"),
        PoolEntry(asset="commodity", symbol="M"),
    )


@pytest.mark.parametrize("code", ["", "  "])
def test_commodity_entries_rejects_blank_code(code: str) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        pr.commodity_entries([code])

    assert excinfo.value.field == "pool_registry.commodity"
    assert excinfo.value.detail == "code 不能为空"


def test_commodity_entries_empty_input_is_empty() -> None:
    assert pr.commodity_entries([]) == ()


# ------------------------------------------------------------------ build_pool


def test_build_pool_shapes_and_omits_empty_classes() -> None:
    payload = pr.build_pool(
        crypto=(CRYPTO,), us=(US,), commodity=(), generated_at=STAMP
    )

    assert payload == {
        "version": pr.POOL_VERSION,
        "generated_at": STAMP,
        "assets": {
            "crypto": [{"symbol": "BTCUSDT"}],
            "us": [{"symbol": "NVDA", "market": 105}],
        },
    }


def test_build_pool_rejects_all_empty() -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        pr.build_pool(crypto=(), us=(), commodity=(), generated_at=STAMP)

    assert excinfo.value.field == "pool_registry.pool"
    assert excinfo.value.detail == "三类都为空：不生成空池"


def test_build_pool_rejects_mismatched_asset_entry() -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        pr.build_pool(crypto=(US,), us=(), commodity=(), generated_at=STAMP)

    assert excinfo.value.field == "pool_registry.assets.crypto"
    assert excinfo.value.detail == "资产类不符：us"


def test_build_pool_requires_us_market_via_parse_pool() -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        pr.build_pool(
            crypto=(),
            us=(PoolEntry(asset="us", symbol="NVDA"),),
            commodity=(),
            generated_at=STAMP,
        )

    assert excinfo.value.field == "bars_pool.assets.us[0].market"
    assert excinfo.value.detail == "us 的 market 必须是 (105, 106, 107) 之一"


def test_build_pool_rejects_duplicate_symbols_via_parse_pool() -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        pr.build_pool(crypto=(CRYPTO, CRYPTO), us=(), commodity=(), generated_at=STAMP)

    assert excinfo.value.field == "bars_pool.assets.crypto[1].symbol"
    assert excinfo.value.detail == "重复品种：BTCUSDT"


# ------------------------------------------------------------------ pool_counts


def test_pool_counts_counts_present_and_missing_classes() -> None:
    counts = pr.pool_counts({"assets": {"us": [{"symbol": "NVDA", "market": 105}]}})

    assert counts == {"crypto": 0, "us": 1, "commodity": 0}


@pytest.mark.parametrize("assets", [[], "x", None, 3])
def test_pool_counts_requires_assets_object(assets: object) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        pr.pool_counts({"assets": assets})

    assert excinfo.value.field == "pool_registry.assets"
    assert excinfo.value.detail == "assets 必须是 JSON 对象"


def test_pool_counts_requires_list_rows() -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        pr.pool_counts({"assets": {"crypto": {"symbol": "BTCUSDT"}}})

    assert excinfo.value.field == "pool_registry.assets.crypto"
    assert excinfo.value.detail == "必须是数组"


def test_pool_counts_missing_assets_key_raises() -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        pr.pool_counts({})

    assert excinfo.value.field == "pool_registry.assets"


# ---------------------------------------------------------------- render_markdown


def _pool() -> dict[str, object]:
    return pr.build_pool(
        crypto=(CRYPTO,), us=(US,), commodity=(COMMODITY,), generated_at=STAMP
    )


def test_render_markdown_full_report() -> None:
    lines = pr.render_markdown(
        pool=_pool(),
        generated_at=STAMP,
        requested={"crypto": 10, "us": 200, "commodity": COMMODITY_CANDIDATES},
        skipped_us=TWO,
        failures=("RB: DataSourceError: boom",),
    ).splitlines()

    assert lines[0] == "# 品种池注册表 · 2026-12-21"
    assert "- 生成时间（UTC）：2026-12-21T10:00:00Z" in lines
    assert "- 规模：crypto=1 · us=1 · commodity=1（合计 3）" in lines
    assert "| crypto | 10 | 1 | - |" in lines
    assert "| us | 200 | 1 | 2 |" in lines
    assert "| commodity | 31 | 1 | 1 |" in lines
    assert "## 二、crypto（1）" in lines
    assert "- BTCUSDT" in lines
    assert "## 三、us 前 5（共 1）" in lines
    assert "1. NVDA · market=105" in lines
    assert "## 四、commodity（1）" in lines
    assert "- RB" in lines
    assert "## 五、失败（1）" in lines
    assert "- RB: DataSourceError: boom" in lines
    assert "## 六、口径与免责" in lines
    assert f"- {pr.POOL_NOTES[0]}" in lines


def test_render_markdown_empty_sections_show_placeholder() -> None:
    pool = pr.build_pool(crypto=(CRYPTO,), us=(), commodity=(), generated_at=STAMP)

    text = pr.render_markdown(pool=pool, generated_at=STAMP, requested={"crypto": 1})

    assert "## 三、us 前 5（共 0）" in text
    assert "## 五、失败（0）" in text
    assert text.count(pr.EMPTY) == THREE
    assert "| us | 0 | 0 | 0 |" in text


def test_render_markdown_previews_only_five_us_rows() -> None:
    entries = tuple(
        PoolEntry(asset="us", symbol=f"S{index}", market=105) for index in range(6)
    )
    pool = pr.build_pool(crypto=(), us=entries, commodity=(), generated_at=STAMP)

    lines = pr.render_markdown(
        pool=pool, generated_at=STAMP, requested={"us": 6}
    ).splitlines()

    assert "5. S4 · market=105" in lines
    assert "6. S5 · market=105" not in lines


def test_render_markdown_escapes_pipes_and_newlines() -> None:
    pool = _pool()

    text = pr.render_markdown(
        pool=pool,
        generated_at=STAMP,
        requested={},
        failures=("a|b", "line1\nline2"),
    )

    assert "- a\\|b" in text
    assert "- line1 line2" in text
    assert "| crypto | 0 | 1 | - |" in text
    assert "| commodity | 0 | 1 | 2 |" in text


def test_render_markdown_uses_custom_notes() -> None:
    text = pr.render_markdown(
        pool=_pool(), generated_at=STAMP, requested={}, notes=("只此一条",)
    )

    assert "- 只此一条" in text
    assert pr.POOL_NOTES[0] not in text


GOLDEN_LINES = (
    "# 品种池注册表 · 2026-12-21",
    "",
    "- 生成时间（UTC）：2026-12-21T10:00:00Z",
    "- 规模：crypto=1 · us=1 · commodity=1（合计 3）",
    "- 数据源：crypto = CoinLore 市值榜 + Binance exchangeInfo(TRADING/USDT)；"
    "us = 东财市值排名（market 取 f13）；commodity = 新浪期货连续合约（9-19 窗口均 OI/量 Top-N）",
    "",
    "## 一、计数",
    "",
    "| 资产类 | 请求 | 入选 | 跳过/失败 |",
    "|---|---|---|---|",
    "| crypto | 10 | 1 | - |",
    "| us | 200 | 1 | 2 |",
    "| commodity | 31 | 1 | 1 |",
    "",
    "## 二、crypto（1）",
    "",
    "- BTCUSDT",
    "## 三、us 前 5（共 1）",
    "",
    "1. NVDA · market=105",
    "## 四、commodity（1）",
    "",
    "- RB",
    "",
    "## 五、失败（1）",
    "",
    "- RB: DataSourceError: boom",
    "",
    "## 六、口径与免责",
    "",
    "- 口径：crypto = CoinLore 市值降序 + 剔除稳定币/包装品 + Binance exchangeInfo(TRADING/USDT) 取前 10；"
    "us = 东财市值排名前 20（market 取 f13，105/106/107；卡 9-50 由 50 缩到 20）；"
    "commodity = 新浪期货根代码（9-19 的 20 日均 OI/量 ≥ 10 万 Top-20）。",
    "- 池只决定「看哪些品种」，不代表任何方向或买卖建议；单品种失败/被跳过不阻断整池。",
    "- 待观察池，不是已验证策略（7-x 默认阈值在加密 1h 回测 FAIL，PF 1.17）。",
)


def test_render_markdown_full_golden_text() -> None:
    text = pr.render_markdown(
        pool=_pool(),
        generated_at=STAMP,
        requested={"crypto": 10, "us": 200, "commodity": COMMODITY_CANDIDATES},
        skipped_us=TWO,
        failures=("RB: DataSourceError: boom",),
    )

    assert text == "\n".join(GOLDEN_LINES)


def test_render_markdown_missing_symbol_falls_back_to_dash() -> None:
    lines = pr.render_markdown(
        pool={"assets": {"crypto": [{}]}}, generated_at=STAMP, requested={}
    ).splitlines()

    assert "- -" in lines


def test_cell_handles_none_and_escapes_markdown() -> None:
    assert pr._cell(None) == "-"
    assert pr._cell("a\rb\nc|d") == "a b c\\|d"
