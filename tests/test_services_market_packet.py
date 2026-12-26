"""卡 9-30：`services/market_packet.py` —— bars 块 / 十层投影 / 组包 / manifest / 摘要（纯函数）。"""

from __future__ import annotations

import json
from collections.abc import Callable
from types import MappingProxyType
from typing import cast

import pytest

from structure_sentinel.models.analysis import (
    FragilityEvidence,
    flow_evidence,
    fragility_evidence,
)
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.models.market import FragilityInput, FundingFlowSnapshot
from structure_sentinel.services import market_packet as mp
from structure_sentinel.services.bars_pool import BarPoint, CachedBars, PoolEntry

STAMP = "2026-12-21T12:00:00Z"
AS_OF = "2026-12-21"
BAR_A = BarPoint("2026-12-18", 1.0, 2.0, 0.5, 1.5, 10.0)
BAR_B = BarPoint("2026-12-19", 1.5, 2.5, 1.0, 2.0, 20.0)
CACHED_US = CachedBars(
    asset="us",
    symbol="NVDA",
    source="eastmoney",
    fetched_at="2026-12-21T04:28:37Z",
    bars=(BAR_A, BAR_B),
)
US = PoolEntry(asset="us", symbol="NVDA", market=105)
CRYPTO = PoolEntry(asset="crypto", symbol="ETHUSDT")
TEN_ROW: dict[str, object] = {
    "tier": "WAIT",
    "instrument": "nvda",
    "asset_class": "US_STOCK",
    "symbol": "NVDA",
    "decision": "WAIT_CONFIRMATION",
    "direction": "LONG",
    "no_trade_reason": "L6_NOT_CONFIRMED",
    "entry": 140.0,
    "stop_loss": 132.0,
    "take_profit": 152.0,
    "reward_risk": 1.5,
    "risk_pct": 5.71,
    "reward_pct": 8.57,
    "position_size_pct": 0.1,
    "leverage": 2.0,
    "confidence": 0.62,
    "gate_status": "APPROVE",
    "gate_reason": "APPROVED",
    "data_gaps": ["macro"],
    "swing_hits": ["DONCHIAN_BREAKOUT/long"],
    "notes": ["l2"],
    "error": None,
    "reasoning": {"layer_0_trend": "UP", "layer_5_odds": "1.84 ≥ 1.5"},
    "model": {"reward_risk": 1.5, "breakeven_win_rate": 0.4},
    "extra_ignored": "x",
}
TWO = 2
THREE = 3
STALE_DAYS_OLD = 11
FUNDING_RATE = 0.0001
OI_CHANGE_PCT = 1.5
LIQ_EVENTS = 12
INVENTORY_WARRANT = 123456.0


def _num2(value: object) -> str:
    return mp._num(value, TWO)


# --------------------------------------------------------------------- tail_bars


def test_tail_bars_takes_last_n() -> None:
    bars = (BAR_A, BAR_B)

    assert mp.tail_bars(bars, tail=1) == (BAR_B,)
    assert mp.tail_bars(bars, tail=TWO) == bars


def test_tail_bars_returns_all_when_fewer_than_tail() -> None:
    assert mp.tail_bars((BAR_A,), tail=mp.DEFAULT_TAIL_BARS) == (BAR_A,)


def test_tail_bars_empty_input_is_empty() -> None:
    assert mp.tail_bars((), tail=THREE) == ()


@pytest.mark.parametrize("tail", [0, -1])
def test_tail_bars_rejects_non_positive_tail(tail: int) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        mp.tail_bars((BAR_A,), tail=tail)

    assert excinfo.value.field == "market_packet.tail"
    assert excinfo.value.detail == "tail 必须 ≥ 1"


# ---------------------------------------------------------------------- bar_stats


def test_bar_stats_empty_window_is_all_none() -> None:
    assert mp.bar_stats(()) == mp.EMPTY_STATS


def test_bar_stats_computes_window_values() -> None:
    stats = mp.bar_stats((BAR_A, BAR_B))

    assert stats.last_close == BAR_B.close
    assert stats.change_pct == pytest.approx(33.333333, rel=1e-6)
    assert stats.period_high == BAR_B.high
    assert stats.period_low == BAR_A.low
    assert stats.avg_volume == pytest.approx(15.0)


@pytest.mark.parametrize("first_close", [0.0, -1.0])
def test_bar_stats_change_pct_none_when_first_close_not_positive(
    first_close: float,
) -> None:
    bars = (
        BarPoint("2026-12-18", 1.0, 2.0, 0.5, first_close, 10.0),
        BAR_B,
    )

    stats = mp.bar_stats(bars)

    assert stats.change_pct is None
    assert stats.last_close == BAR_B.close


# --------------------------------------------------------------------- packet_bars


def test_packet_bars_without_cache_is_missing_block() -> None:
    assert mp.packet_bars("us", None, as_of=AS_OF) == {"status": mp.MISSING}


def test_packet_bars_full_block_and_tail_window() -> None:
    block = mp.packet_bars("us", CACHED_US, as_of=AS_OF, tail=1)

    assert block["status"] == "OK"
    assert block["source"] == "eastmoney"
    assert block["fetched_at"] == "2026-12-21T04:28:37Z"
    assert block["count"] == TWO
    assert block["first"] == "2026-12-18"
    assert block["last"] == "2026-12-19"
    assert block["missing_count"] == 0
    assert block["missing_dates"] == []
    assert block["missing_more"] == 0
    assert block["stale_days"] == TWO
    assert block["tail_bars"] == 1
    assert block["tail"] == [
        {
            "date": "2026-12-19",
            "open": 1.5,
            "high": 2.5,
            "low": 1.0,
            "close": 2.0,
            "volume": 20.0,
        }
    ]
    stats = block["stats"]
    assert isinstance(stats, dict)
    assert stats["last_close"] == BAR_B.close
    assert stats["change_pct"] == 0.0
    assert stats["period_high"] == BAR_B.high
    assert stats["period_low"] == BAR_B.low
    assert stats["avg_volume"] == BAR_B.volume


def test_packet_bars_empty_cache_reports_empty_status() -> None:
    empty = CachedBars(
        asset="us", symbol="NVDA", source="eastmoney", fetched_at=STAMP, bars=()
    )

    block = mp.packet_bars("us", empty, as_of=AS_OF)

    assert block["status"] == "EMPTY"
    assert block["count"] == 0
    assert block["first"] is None
    assert block["last"] is None
    assert block["tail_bars"] == 0
    assert block["tail"] == []
    assert block["stats"] == {
        "last_close": None,
        "change_pct": None,
        "period_high": None,
        "period_low": None,
        "avg_volume": None,
    }


def test_packet_bars_stale_when_too_old() -> None:
    block = mp.packet_bars("us", CACHED_US, as_of="2026-12-30")

    assert block["status"] == "STALE"
    assert block["stale_days"] == STALE_DAYS_OLD


# ------------------------------------------------------------------ ten_layer 投影


def test_packet_ten_layer_none_is_missing() -> None:
    assert mp.packet_ten_layer(None) == mp.MISSING


def test_packet_ten_layer_projects_whitelist_only_in_order() -> None:
    projected = mp.packet_ten_layer(TEN_ROW)

    assert isinstance(projected, dict)
    assert list(projected) == list(mp.TEN_LAYER_KEYS)
    assert "extra_ignored" not in projected
    assert projected["tier"] == "WAIT"
    assert projected["reasoning"] == TEN_ROW["reasoning"]
    assert projected["model"] == TEN_ROW["model"]
    assert projected["error"] is None


def test_packet_ten_layer_missing_keys_become_none() -> None:
    projected = mp.packet_ten_layer({"tier": "TRADE"})

    assert isinstance(projected, dict)
    assert projected["tier"] == "TRADE"
    assert projected["decision"] is None
    assert len(projected) == len(mp.TEN_LAYER_KEYS)


# --------------------------------------------------------------------- build_packet


def _full_packet() -> dict[str, object]:
    return mp.build_packet(
        entry=US,
        bars=mp.packet_bars("us", CACHED_US, as_of=AS_OF),
        ten_layer=mp.packet_ten_layer(TEN_ROW),
        generated_at=STAMP,
    )


def _missing_packet() -> dict[str, object]:
    return mp.build_packet(
        entry=CRYPTO,
        bars=mp.packet_bars("crypto", None, as_of=AS_OF),
        ten_layer=mp.packet_ten_layer(None),
        generated_at=STAMP,
    )


def test_build_packet_shape_and_no_gaps_when_complete() -> None:
    packet = _full_packet()

    assert packet["version"] == mp.PACKET_VERSION
    assert packet["generated_at"] == STAMP
    assert packet["asset"] == "us"
    assert packet["symbol"] == "NVDA"
    assert packet["pool"] == {"asset": "us", "symbol": "NVDA", "market": 105}
    assert packet["data_gaps"] == []
    assert isinstance(packet["ten_layer"], dict)


def test_build_packet_records_bars_and_ten_layer_gaps() -> None:
    packet = _missing_packet()

    assert packet["asset"] == "crypto"
    assert packet["pool"] == {"asset": "crypto", "symbol": "ETHUSDT", "market": None}
    assert packet["bars"] == {"status": mp.MISSING}
    assert packet["ten_layer"] == mp.MISSING
    assert packet["data_gaps"] == ["bars", "ten_layer"]


def test_build_packet_single_gap_when_only_ten_layer_missing() -> None:
    packet = mp.build_packet(
        entry=US,
        bars=mp.packet_bars("us", CACHED_US, as_of=AS_OF),
        ten_layer=mp.MISSING,
        generated_at=STAMP,
    )

    assert packet["data_gaps"] == ["ten_layer"]


# -------------------------------------------------------------------- manifest_row


def test_manifest_row_extracts_packet_summary() -> None:
    row = mp.manifest_row(_full_packet(), path="us/NVDA.json")

    assert row == mp.ManifestRow(
        asset="us",
        symbol="NVDA",
        path="us/NVDA.json",
        bars_status="OK",
        bars_count=TWO,
        missing_count=0,
        stale_days=TWO,
        ten_layer=True,
        data_gaps=(),
    )


def test_manifest_row_missing_packet_defaults() -> None:
    row = mp.manifest_row(_missing_packet(), path="crypto/ETHUSDT.json")

    assert row.bars_status == mp.MISSING
    assert row.bars_count == 0
    assert row.missing_count == 0
    assert row.stale_days == 0
    assert row.ten_layer is False
    assert row.data_gaps == ("bars", "ten_layer")


@pytest.mark.parametrize(
    ("packet", "expected"),
    [
        (
            {},
            ("-", "-", mp.MISSING, 0, 0, 0, False, ()),
        ),
        (
            {"bars": "x", "data_gaps": "bars"},
            ("-", "-", mp.MISSING, 0, 0, 0, False, ()),
        ),
        (
            {
                "bars": {
                    "status": "OK",
                    "count": True,
                    "missing_count": "3",
                    "stale_days": 1.5,
                }
            },
            ("-", "-", "OK", 0, 0, 0, False, ()),
        ),
        (
            {
                "bars": {"stale_days": 3},
                "ten_layer": {"tier": "WAIT"},
                "data_gaps": ["bars"],
            },
            ("-", "-", mp.MISSING, 0, 0, 3, True, ("bars",)),
        ),
    ],
)
def test_manifest_row_tolerates_bad_shapes(
    packet: dict[str, object], expected: tuple[object, ...]
) -> None:
    row = mp.manifest_row(packet, path="x/y.json")

    assert (
        row.asset,
        row.symbol,
        row.bars_status,
        row.bars_count,
        row.missing_count,
        row.stale_days,
        row.ten_layer,
        row.data_gaps,
    ) == expected


# ------------------------------------------------------------------- build_manifest


def test_build_manifest_counts_and_rows() -> None:
    rows = (
        mp.manifest_row(_full_packet(), path="us/NVDA.json"),
        mp.manifest_row(_missing_packet(), path="crypto/ETHUSDT.json"),
    )

    manifest = mp.build_manifest(rows, generated_at=STAMP, as_of=AS_OF, pool_size=THREE)

    assert manifest == {
        "version": mp.MANIFEST_VERSION,
        "generated_at": STAMP,
        "as_of": AS_OF,
        "pool_size": THREE,
        "written": TWO,
        "with_bars": 1,
        "with_ten_layer": 1,
        "rows": [
            {
                "asset": "us",
                "symbol": "NVDA",
                "path": "us/NVDA.json",
                "bars_status": "OK",
                "bars_count": TWO,
                "missing_count": 0,
                "stale_days": TWO,
                "ten_layer": True,
                "data_gaps": [],
            },
            {
                "asset": "crypto",
                "symbol": "ETHUSDT",
                "path": "crypto/ETHUSDT.json",
                "bars_status": mp.MISSING,
                "bars_count": 0,
                "missing_count": 0,
                "stale_days": 0,
                "ten_layer": False,
                "data_gaps": ["bars", "ten_layer"],
            },
        ],
    }


# ------------------------------------------------------------------ render_markdown

NOTES_LINES = tuple(f"- {note}" for note in mp.PACKET_NOTES)

FULL_GOLDEN = (
    "# 输入包 · us · NVDA",
    "",
    "- 生成时间（UTC）：2026-12-21T12:00:00Z",
    "- 池：asset=us symbol=NVDA market=105",
    "- 包级缺失：（无）",
    "",
    "## 一、日线（bars）",
    "",
    "- 状态：OK",
    "- 来源：eastmoney（fetched_at 2026-12-21T04:28:37Z）",
    "- 根数：2 · 首 2026-12-18 · 末 2026-12-19",
    "- 缺线：0 条（列前 0）· 更多 0 · 过期 2 天",
    "- 窗口：末 2 根 · 收盘 2 · 涨跌 +33.33% · 高 2.5 · 低 0.5 · 均量 15",
    "",
    "### 末 5 根",
    "",
    "| 日期 | 开 | 高 | 低 | 收 | 量 |",
    "|---|---|---|---|---|---|",
    "| 2026-12-18 | 1 | 2 | 0.5 | 1.5 | 10 |",
    "| 2026-12-19 | 1.5 | 2.5 | 1 | 2 | 20 |",
    "",
    "## 二、十层（ten_layer）",
    "",
    "- 档位 WAIT · 决策 WAIT_CONFIRMATION · 方向 LONG · 闸门 APPROVE（APPROVED）",
    "- 理由：L6_NOT_CONFIRMED",
    "- 入场 140 / 止损 132 / 目标 152",
    "- R:R 1.50（风险 5.71% · 目标 8.57%）",
    "- 仓位 10.00% / 杠杆 2x / 置信度 0.62",
    "- 缺失层：macro · 波段：DONCHIAN_BREAKOUT/long",
    "- 备注：l2 · 错误：-",
    "",
    "### 逐层",
    "",
    "- layer_0_trend：UP",
    "- layer_5_odds：1.84 ≥ 1.5",
    "",
    "### 参考模型",
    "",
    "- reward_risk：1.5",
    "- breakeven_win_rate：0.4",
    "",
    "## 三、口径",
    "",
    *NOTES_LINES,
)


def test_render_markdown_full_golden_text() -> None:
    assert mp.render_markdown(_full_packet()) == "\n".join(FULL_GOLDEN)


def test_render_markdown_missing_packet_golden_text() -> None:
    expected = "\n".join(
        (
            "# 输入包 · crypto · ETHUSDT",
            "",
            "- 生成时间（UTC）：2026-12-21T12:00:00Z",
            "- 池：asset=crypto symbol=ETHUSDT market=-",
            "- 包级缺失：bars, ten_layer",
            "",
            "## 一、日线（bars）",
            "",
            "- 状态：MISSING",
            "",
            "## 二、十层（ten_layer）",
            "",
            "- 状态：MISSING",
            "",
            "## 三、口径",
            "",
            *NOTES_LINES,
        )
    )

    assert mp.render_markdown(_missing_packet()) == expected


def test_render_markdown_tail_previews_only_last_five_bars() -> None:
    rows = [
        {
            "date": f"2026-12-{day:02d}",
            "open": 1.0,
            "high": 1.0,
            "low": 1.0,
            "close": 1.0,
            "volume": 1.0,
        }
        for day in range(10, 16)
    ]
    packet = {
        "asset": "us",
        "symbol": "NVDA",
        "generated_at": STAMP,
        "pool": {"asset": "us", "symbol": "NVDA", "market": 105},
        "bars": {"status": "OK", "tail": rows},
        "ten_layer": mp.MISSING,
        "data_gaps": ["ten_layer"],
    }

    lines = mp.render_markdown(packet).splitlines()

    assert "| 2026-12-11 | 1 | 1 | 1 | 1 | 1 |" in lines
    assert "| 2026-12-15 | 1 | 1 | 1 | 1 | 1 |" in lines
    assert "| 2026-12-10 | 1 | 1 | 1 | 1 | 1 |" not in lines


def test_render_markdown_tolerates_bad_block_shapes() -> None:
    packet = {
        "asset": "us",
        "symbol": "NVDA",
        "generated_at": STAMP,
        "pool": "oops",
        "bars": {
            "status": "OK",
            "missing_dates": "oops",
            "stats": "oops",
            "tail": 123,
        },
        "ten_layer": 123,
        "data_gaps": "oops",
    }

    lines = mp.render_markdown(packet).splitlines()

    assert "- 池：-" in lines
    assert "- 包级缺失：（无）" in lines
    assert "- 缺线：- 条（列前 0）· 更多 - · 过期 - 天" in lines
    assert "- 窗口：末 - 根 · -" in lines
    assert "（无）" in lines
    assert "- 状态：MISSING" in lines


def test_render_markdown_escapes_reasoning_cells() -> None:
    packet = mp.build_packet(
        entry=US,
        bars={"status": mp.MISSING},
        ten_layer=mp.packet_ten_layer(
            {
                "reasoning": {"a|b": "x\ny"},
                "model": {"m": "v\rw"},
                "data_gaps": "macro",
                "notes": [],
            }
        ),
        generated_at=STAMP,
    )

    text = mp.render_markdown(packet)

    assert "- a\\|b：x y" in text
    assert "- m：v\rw" in text
    assert "- 缺失层：- · 波段：-" in text
    assert "- 备注：- · 错误：-" in text


@pytest.mark.parametrize(
    ("func", "value", "expected"),
    [
        (_num2, True, "-"),
        (_num2, "1.5", "-"),
        (_num2, 1.5, "1.50"),
        (mp._price, None, "-"),
        (mp._price, 186.58, "186.58"),
        (mp._volume, 12345.678, "12346"),
        (mp._volume, "x", "-"),
        (mp._pct, 5.71, "5.71%"),
        (mp._pct, True, "-"),
        (mp._change_pct, True, "-"),
        (mp._change_pct, -1.234, "-1.23%"),
        (mp._fraction_pct, 0.1, "10.00%"),
        (mp._leverage, 2.0, "2x"),
        (mp._leverage, None, "-"),
    ],
)
def test_format_helpers(
    func: Callable[[object], str], value: object, expected: str
) -> None:
    assert func(value) == expected


# ------------------------------------------------------------ 变异补齐（batch61）


def test_bar_stats_change_pct_uses_small_positive_first_close() -> None:
    bars = (
        BarPoint("2026-12-18", 0.5, 0.6, 0.4, 0.5, 10.0),
        BarPoint("2026-12-19", 1.5, 2.5, 1.0, 2.0, 20.0),
    )

    stats = mp.bar_stats(bars)

    assert stats.change_pct == pytest.approx(300.0)


def test_packet_bars_last_is_final_bar_with_three_bars() -> None:
    third = BarPoint("2026-12-21", 2.0, 3.0, 1.5, 2.5, 30.0)
    cached = CachedBars(
        asset="us",
        symbol="NVDA",
        source="eastmoney",
        fetched_at=STAMP,
        bars=(BAR_A, BAR_B, third),
    )

    block = mp.packet_bars("us", cached, as_of="2026-12-21")

    assert block["first"] == BAR_A.date
    assert block["last"] == third.date


def test_build_packet_converts_mapping_ten_layer_to_dict() -> None:
    packet = mp.build_packet(
        entry=US,
        bars={"status": mp.MISSING},
        ten_layer=MappingProxyType({"tier": "WAIT"}),
        generated_at=STAMP,
    )

    assert isinstance(packet["ten_layer"], dict)
    assert packet["ten_layer"] == {"tier": "WAIT"}
    json.dumps(packet)


def test_manifest_row_keeps_missing_count() -> None:
    row = mp.manifest_row(
        {
            "asset": "crypto",
            "symbol": "ETHUSDT",
            "bars": {"status": "GAPS", "missing_count": TWO},
        },
        path="crypto/ETHUSDT.json",
    )

    assert row.missing_count == TWO


def test_build_manifest_with_bars_counts_non_missing_rows() -> None:
    full = mp.manifest_row(_full_packet(), path="us/NVDA.json")
    missing = mp.manifest_row(_missing_packet(), path="crypto/ETHUSDT.json")

    manifest = mp.build_manifest(
        (full, full, missing), generated_at=STAMP, as_of=AS_OF, pool_size=THREE
    )

    assert manifest["written"] == THREE
    assert manifest["with_bars"] == TWO
    assert manifest["with_ten_layer"] == TWO


def test_render_markdown_non_mapping_bars_block_defaults_to_dash() -> None:
    packet = {
        "asset": "us",
        "symbol": "NVDA",
        "generated_at": STAMP,
        "bars": "oops",
        "ten_layer": mp.MISSING,
    }

    lines = mp.render_markdown(packet).splitlines()

    assert "- 状态：-" in lines


def test_render_markdown_lists_missing_dates_count() -> None:
    gap_bars = (
        BarPoint("2026-12-18", 1.0, 2.0, 0.5, 1.5, 10.0),
        BarPoint("2026-12-20", 1.5, 2.5, 1.0, 2.0, 20.0),
    )
    cached = CachedBars(
        asset="crypto",
        symbol="ETHUSDT",
        source="binance",
        fetched_at=STAMP,
        bars=gap_bars,
    )
    packet = mp.build_packet(
        entry=CRYPTO,
        bars=mp.packet_bars("crypto", cached, as_of="2026-12-20"),
        ten_layer=mp.MISSING,
        generated_at=STAMP,
    )

    text = mp.render_markdown(packet)

    assert "- 状态：GAPS" in text
    assert "- 缺线：1 条（列前 1）· 更多 0 · 过期 0 天" in text


def test_render_markdown_shows_error_and_multi_item_lists() -> None:
    packet = mp.build_packet(
        entry=US,
        bars={"status": mp.MISSING},
        ten_layer=mp.packet_ten_layer(
            {"error": "boom", "data_gaps": ["macro", "events"], "notes": ["l1", "l2"]}
        ),
        generated_at=STAMP,
    )

    text = mp.render_markdown(packet)

    assert "- 备注：l1, l2 · 错误：boom" in text
    assert "- 缺失层：macro, events · 波段：-" in text


def test_render_markdown_truthy_non_mapping_reasoning_and_model_are_empty() -> None:
    packet = mp.build_packet(
        entry=US,
        bars={"status": mp.MISSING},
        ten_layer=mp.packet_ten_layer({"reasoning": ["x"], "model": "y"}),
        generated_at=STAMP,
    )

    text = mp.render_markdown(packet)

    assert text.count(mp.EMPTY) == TWO


def test_misc_helpers_text_cell_join_list() -> None:
    assert mp._text("  ") == "-"
    assert mp._text(None) == "-"
    assert mp._cell("a\rb\nc|d") == "a b c\\|d"
    assert mp._join_list(["a", "b"]) == "a, b"
    assert mp._join_list([]) == "-"


# ----------------------------------------------- 卡 9-59：flow / fragility 喂料


def test_ten_layer_projects_flow_and_fragility() -> None:
    """`flow` / `fragility` 进 ten_layer 白名单投影；旧行没有这两个字段 → None（不猜）。"""
    row = {
        **TEN_ROW,
        "flow": {"funding_rate": 0.0001, "missing": ["long_short_ratio"]},
        "fragility": {
            "compression_percentile": 10.0,
            "crowding_percentile": 92.0,
            "deviation_percentile": 97.0,
            "assessed": True,
        },
    }

    projected = cast(dict[str, object], mp.packet_ten_layer(row))
    legacy = cast(dict[str, object], mp.packet_ten_layer(TEN_ROW))

    assert projected["flow"] == {
        "funding_rate": 0.0001,
        "missing": ["long_short_ratio"],
    }
    assert cast(dict[str, object], projected["fragility"])["assessed"] is True
    assert legacy["flow"] is None
    assert legacy["fragility"] is None


def test_ten_layer_projects_liquidations() -> None:
    """卡 9-61：`liquidations` 进 ten_layer 白名单投影；旧行没有该字段 → None（不猜）。"""
    row = {
        **TEN_ROW,
        "liquidations": {
            "events": LIQ_EVENTS,
            "long_usd": 300.0,
            "short_usd": 900.0,
            "short_share": 0.75,
            "sampled": True,
        },
    }

    projected = cast(dict[str, object], mp.packet_ten_layer(row))
    legacy = cast(dict[str, object], mp.packet_ten_layer(TEN_ROW))

    assert cast(dict[str, object], projected["liquidations"])["events"] == LIQ_EVENTS
    assert legacy["liquidations"] is None
    assert "liquidations" in mp.TEN_LAYER_KEYS


def test_ten_layer_projects_inventory() -> None:
    """卡 9-66：`inventory` 进 ten_layer 白名单投影；旧行没有该字段 → None（不猜）。"""
    row = {
        **TEN_ROW,
        "inventory": {
            "date": "2026-12-26",
            "warrant": INVENTORY_WARRANT,
            "change": -789.0,
            "days": 9,
        },
    }

    projected = cast(dict[str, object], mp.packet_ten_layer(row))
    legacy = cast(dict[str, object], mp.packet_ten_layer(TEN_ROW))

    assert (
        cast(dict[str, object], projected["inventory"])["warrant"] == INVENTORY_WARRANT
    )
    assert legacy["inventory"] is None
    assert "inventory" in mp.TEN_LAYER_KEYS


def test_fragility_evidence_marks_assessed_only_when_all_three_present() -> None:
    """三项分位齐才 `assessed=True`；缺一项 → `False`；`None` 进 `None` 出。"""
    assert fragility_evidence(None) is None

    partial = fragility_evidence(FragilityInput(compression_percentile=10.0))
    full = fragility_evidence(
        FragilityInput(
            compression_percentile=10.0,
            crowding_percentile=92.0,
            deviation_percentile=97.0,
        )
    )

    assert partial is not None and partial.assessed is False
    assert full == FragilityEvidence(
        compression_percentile=10.0,
        crowding_percentile=92.0,
        deviation_percentile=97.0,
        assessed=True,
    )


def test_flow_evidence_lists_missing_field_names() -> None:
    """缺的字段列进 `missing`（不填 0）；`None` 进 `None` 出。"""
    assert flow_evidence(None) is None

    evidence = flow_evidence(
        FundingFlowSnapshot(
            funding_rate=FUNDING_RATE, open_interest_change_pct=OI_CHANGE_PCT
        )
    )

    assert evidence is not None
    assert evidence.funding_rate == FUNDING_RATE
    assert evidence.open_interest_change_pct == OI_CHANGE_PCT
    assert evidence.missing == ("long_short_ratio", "taker_buy_sell_ratio")
