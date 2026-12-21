"""卡 9-28：`services/bars_pool.py` —— 品种池 / 缓存 / 合并 / 缺口检测（纯函数）。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import cast

import pytest

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services import bars_pool as bp

CRYPTO = bp.PoolEntry(asset="crypto", symbol="BTCUSDT")
US = bp.PoolEntry(asset="us", symbol="NVDA", market=105)
COMMODITY = bp.PoolEntry(asset="commodity", symbol="RB0")
BAR_A = bp.BarPoint("2026-12-18", 1.0, 2.0, 0.5, 1.5, 10.0)
BAR_B = bp.BarPoint("2026-12-19", 1.5, 2.5, 1.0, 2.0, 20.0)
# 避免裸数字触发 PLR2004
STALE_WITHIN_TOLERANCE = 3
STALE_PAST_TOLERANCE = 4
MISSING_DAYS = 29
MISSING_MORE = 27


def _pool(**assets: object) -> dict[str, object]:
    return {"assets": assets}


# ------------------------------------------------------------------- parse_pool


def test_parse_pool_orders_assets_and_normalises_symbols() -> None:
    payload = _pool(
        commodity=[{"symbol": " rb0 "}],
        us=[{"symbol": "nvda", "market": 106}],
        crypto=[{"symbol": "btcusdt"}],
    )

    assert bp.parse_pool(payload) == (
        bp.PoolEntry(asset="crypto", symbol="BTCUSDT"),
        bp.PoolEntry(asset="us", symbol="NVDA", market=106),
        bp.PoolEntry(asset="commodity", symbol="RB0"),
    )


def test_parse_pool_allows_empty_asset_lists() -> None:
    entries = bp.parse_pool(_pool(crypto=[], us=[{"symbol": "NVDA", "market": 105}]))

    assert entries == (US,)


@pytest.mark.parametrize("payload", [[], "x", None, 3])
def test_parse_pool_requires_object(payload: object) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        bp.parse_pool(payload)
    assert excinfo.value.field == "bars_pool.pool"
    assert excinfo.value.detail == "品种池必须是 JSON 对象"


@pytest.mark.parametrize("payload", [{}, {"assets": []}, {"assets": "x"}])
def test_parse_pool_requires_assets_object(payload: dict[str, object]) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        bp.parse_pool(payload)
    assert excinfo.value.field == "bars_pool.assets"
    assert excinfo.value.detail == "assets 必须是 JSON 对象"


def test_parse_pool_rejects_unknown_asset_class() -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        bp.parse_pool(_pool(forex=[{"symbol": "EURUSD"}]))

    assert excinfo.value.field == "bars_pool.assets"
    assert excinfo.value.detail == "未知资产类：forex"


def test_parse_pool_lists_all_unknown_asset_classes_sorted() -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        bp.parse_pool(_pool(forex=[], bonds=[]))

    assert excinfo.value.detail == "未知资产类：bonds, forex"


def test_parse_pool_requires_arrays() -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        bp.parse_pool(_pool(crypto={"symbol": "BTCUSDT"}))

    assert excinfo.value.field == "bars_pool.assets.crypto"
    assert excinfo.value.detail == "必须是数组"


@pytest.mark.parametrize("row", [[], "BTCUSDT", 3, None])
def test_parse_pool_row_must_be_object(row: object) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        bp.parse_pool(_pool(crypto=[row]))

    assert excinfo.value.field == "bars_pool.assets.crypto[0]"
    assert excinfo.value.detail == "每一条必须是 JSON 对象"


@pytest.mark.parametrize("bad", ["", "  ", 5, None])
def test_parse_pool_requires_symbol(bad: object) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        bp.parse_pool(_pool(commodity=[{"symbol": bad}]))

    assert excinfo.value.field == "bars_pool.assets.commodity[0].symbol"
    assert excinfo.value.detail == "symbol 必须是非空字符串"


@pytest.mark.parametrize("bad", [None, "105", True, 999, 104])
def test_parse_pool_requires_us_market(bad: object) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        bp.parse_pool(_pool(us=[{"symbol": "NVDA", "market": bad}]))

    assert excinfo.value.field == "bars_pool.assets.us[0].market"
    assert excinfo.value.detail == "us 的 market 必须是 (105, 106, 107) 之一"


@pytest.mark.parametrize(
    "rows",
    [
        [{"symbol": "RB0"}, {"symbol": "RB0"}],
        [{"symbol": "rb0"}, {"symbol": " RB0 "}],
    ],
)
def test_parse_pool_rejects_duplicates(rows: list[dict[str, str]]) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        bp.parse_pool(_pool(commodity=rows))

    assert excinfo.value.field == "bars_pool.assets.commodity[1].symbol"
    assert excinfo.value.detail == "重复品种：RB0"


def test_parse_pool_rejects_empty_pool() -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        bp.parse_pool(_pool(crypto=[]))

    assert excinfo.value.field == "bars_pool.pool"
    assert excinfo.value.detail == "品种池为空"


# ------------------------------------------------------------- cache / dump/parse


@pytest.mark.parametrize(
    ("entry", "expected"),
    [
        (CRYPTO, Path("crypto") / "BTCUSDT.json"),
        (US, Path("us") / "NVDA.json"),
        (COMMODITY, Path("commodity") / "RB0.json"),
    ],
)
def test_cache_relpath(entry: bp.PoolEntry, expected: Path) -> None:
    assert bp.cache_relpath(entry) == expected


def _payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "version": bp.CACHE_VERSION,
        "asset": "us",
        "symbol": "NVDA",
        "source": "eastmoney",
        "fetched_at": "2026-12-21T00:10:00Z",
        "bars": [
            {
                "date": "2026-12-18",
                "open": 1.0,
                "high": 2.0,
                "low": 0.5,
                "close": 1.5,
                "volume": 10.0,
            }
        ],
    }
    payload.update(overrides)
    return payload


def test_dump_bars_is_sorted_keyed_json_with_newline() -> None:
    text = bp.dump_bars(
        US, (BAR_A, BAR_B), source="eastmoney", fetched_at="2026-12-21T00:10:00Z"
    )

    payload = json.loads(text)
    assert payload == {
        "version": bp.CACHE_VERSION,
        "asset": "us",
        "symbol": "NVDA",
        "source": "eastmoney",
        "fetched_at": "2026-12-21T00:10:00Z",
        "count": 2,
        "first": "2026-12-18",
        "last": "2026-12-19",
        "bars": [
            {
                "date": "2026-12-18",
                "open": 1.0,
                "high": 2.0,
                "low": 0.5,
                "close": 1.5,
                "volume": 10.0,
            },
            {
                "date": "2026-12-19",
                "open": 1.5,
                "high": 2.5,
                "low": 1.0,
                "close": 2.0,
                "volume": 20.0,
            },
        ],
    }
    assert (
        text == json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    )


def test_dump_bars_empty_has_null_first_last() -> None:
    payload = json.loads(
        bp.dump_bars(US, (), source="eastmoney", fetched_at="2026-12-21T00:10:00Z")
    )

    assert payload["count"] == 0
    assert payload["first"] is None
    assert payload["last"] is None
    assert payload["bars"] == []


def test_dump_bars_single_bar_has_last_equal_to_first() -> None:
    payload = json.loads(
        bp.dump_bars(
            US, (BAR_A,), source="eastmoney", fetched_at="2026-12-21T00:10:00Z"
        )
    )

    assert payload["first"] == "2026-12-18"
    assert payload["last"] == "2026-12-18"


def test_dump_bars_keeps_non_ascii_source_verbatim() -> None:
    text = bp.dump_bars(US, (BAR_A,), source="新浪", fetched_at="2026-12-21T00:10:00Z")

    assert '"source": "新浪"' in text
    assert bp.parse_bars(text, asset="us", symbol="NVDA").source == "新浪"


def test_parse_bars_round_trips_dump() -> None:
    text = bp.dump_bars(
        US, (BAR_A, BAR_B), source="eastmoney", fetched_at="2026-12-21T00:10:00Z"
    )

    cached = bp.parse_bars(text, asset="us", symbol="NVDA")

    assert cached == bp.CachedBars(
        asset="us",
        symbol="NVDA",
        source="eastmoney",
        fetched_at="2026-12-21T00:10:00Z",
        bars=(BAR_A, BAR_B),
    )


def test_parse_bars_accepts_fetched_at_of_exact_date_length() -> None:
    text = json.dumps(_payload(fetched_at="2026-12-21"))

    cached = bp.parse_bars(text, asset="us", symbol="NVDA")

    assert cached.fetched_at == "2026-12-21"


@pytest.mark.parametrize("text", ["", "not json"])
def test_parse_bars_rejects_bad_json(text: str) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        bp.parse_bars(text, asset="us", symbol="NVDA")

    assert excinfo.value.field == "bars_pool.cache"
    assert excinfo.value.detail == "缓存不是合法 JSON"


def test_parse_bars_rejects_non_object() -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        bp.parse_bars("[]", asset="us", symbol="NVDA")

    assert excinfo.value.field == "bars_pool.cache"
    assert excinfo.value.detail == "缓存必须是 JSON 对象"


@pytest.mark.parametrize(
    ("overrides", "field", "detail"),
    [
        ({"version": 2}, "bars_pool.cache.version", "version 必须是 1"),
        ({"asset": "crypto"}, "bars_pool.cache.asset", "asset 不符：期望 us"),
        ({"symbol": "MSFT"}, "bars_pool.cache.symbol", "symbol 不符：期望 NVDA"),
        ({"source": ""}, "bars_pool.cache.source", "source 必须是非空字符串"),
        ({"source": 5}, "bars_pool.cache.source", "source 必须是非空字符串"),
        (
            {"fetched_at": "2026-12-2"},
            "bars_pool.cache.fetched_at",
            "fetched_at 必须是 ISO8601 字符串",
        ),
        (
            {"fetched_at": None},
            "bars_pool.cache.fetched_at",
            "fetched_at 必须是 ISO8601 字符串",
        ),
        ({"bars": {}}, "bars_pool.cache.bars", "bars 必须是数组"),
    ],
)
def test_parse_bars_rejects_bad_header(
    overrides: dict[str, object], field: str, detail: str
) -> None:
    text = json.dumps(_payload(**overrides))

    with pytest.raises(SnapshotValidationError) as excinfo:
        bp.parse_bars(text, asset="us", symbol="NVDA")

    assert excinfo.value.field == field
    assert excinfo.value.detail == detail


@pytest.mark.parametrize(
    ("bar", "field", "detail"),
    [
        ([], "bars_pool.cache.bars[0]", "每根 K 线必须是 JSON 对象"),
        (
            {
                "date": "2026/12/18",
                "open": 1,
                "high": 1,
                "low": 1,
                "close": 1,
                "volume": 1,
            },
            "bars_pool.cache.bars[0].date",
            "date 必须是 YYYY-MM-DD：'2026/12/18'",
        ),
        (
            {"date": 20261218, "open": 1, "high": 1, "low": 1, "close": 1, "volume": 1},
            "bars_pool.cache.bars[0].date",
            "date 必须是 YYYY-MM-DD：20261218",
        ),
        (
            {
                "date": "2026-12-18",
                "open": True,
                "high": 1,
                "low": 1,
                "close": 1,
                "volume": 1,
            },
            "bars_pool.cache.bars[0].open",
            "必须是数字",
        ),
        (
            {"date": "2026-12-18", "open": 1, "high": 1, "low": 1, "close": 1},
            "bars_pool.cache.bars[0].volume",
            "必须是数字",
        ),
    ],
)
def test_parse_bars_rejects_bad_bar(bar: object, field: str, detail: str) -> None:
    text = json.dumps(_payload(bars=[bar]))

    with pytest.raises(SnapshotValidationError) as excinfo:
        bp.parse_bars(text, asset="us", symbol="NVDA")

    assert excinfo.value.field == field
    assert excinfo.value.detail == detail


# --------------------------------------------------------------------- merge_bars


def _bar(day: str, close: float = 1.0) -> bp.BarPoint:
    return bp.BarPoint(day, 1.0, 2.0, 0.5, close, 10.0)


def test_merge_bars_new_wins_and_sorts() -> None:
    old = (_bar("2026-12-19", 1.0), _bar("2026-12-18", 1.0))
    new = (_bar("2026-12-19", 9.0), _bar("2026-12-20", 3.0))

    merged = bp.merge_bars(old, new)

    assert [bar.date for bar in merged] == ["2026-12-18", "2026-12-19", "2026-12-20"]
    assert [bar.close for bar in merged] == [1.0, 9.0, 3.0]


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ((), (), ()),
        ((_bar("2026-12-18"),), (), (_bar("2026-12-18"),)),
        ((), (_bar("2026-12-18"),), (_bar("2026-12-18"),)),
        (
            (_bar("2026-12-19"), _bar("2026-12-18")),
            (),
            (_bar("2026-12-18"), _bar("2026-12-19")),
        ),
    ],
)
def test_merge_bars_identity_cases(
    old: tuple[bp.BarPoint, ...],
    new: tuple[bp.BarPoint, ...],
    expected: tuple[bp.BarPoint, ...],
) -> None:
    assert bp.merge_bars(old, new) == expected


# -------------------------------------------------------------------- detect_gaps


def test_detect_gaps_empty_bars_is_empty_status() -> None:
    report = bp.detect_gaps((), asset="crypto", as_of="2026-12-21")

    assert report == bp.GapReport(
        missing_count=0,
        missing_dates=(),
        missing_more=0,
        stale_days=0,
        status=bp.STATUS_EMPTY,
    )


def test_detect_gaps_crypto_weekend_is_not_a_gap() -> None:
    bars = (_bar("2026-12-18"), _bar("2026-12-19"), _bar("2026-12-20"))

    report = bp.detect_gaps(bars, asset="crypto", as_of="2026-12-20")

    assert report.missing_count == 0
    assert report.missing_dates == ()
    assert report.missing_more == 0
    assert report.stale_days == 0
    assert report.status == bp.STATUS_OK


def test_detect_gaps_crypto_lists_missing_day() -> None:
    bars = (_bar("2026-12-18"), _bar("2026-12-20"))

    report = bp.detect_gaps(bars, asset="crypto", as_of="2026-12-20")

    assert report.missing_count == 1
    assert report.missing_dates == ("2026-12-19",)
    assert report.missing_more == 0
    assert report.status == bp.STATUS_GAPS


def test_detect_gaps_us_skips_weekend() -> None:
    bars = (_bar("2026-12-18"), _bar("2026-12-21"))

    report = bp.detect_gaps(bars, asset="us", as_of="2026-12-21")

    assert report.missing_count == 0
    assert report.status == bp.STATUS_OK


def test_detect_gaps_us_reports_missing_weekday() -> None:
    bars = (_bar("2026-12-18"), _bar("2026-12-22"))

    report = bp.detect_gaps(bars, asset="commodity", as_of="2026-12-22")

    assert report.missing_dates == ("2026-12-21",)
    assert report.missing_count == 1
    assert report.status == bp.STATUS_GAPS


def test_detect_gaps_stale_wins_over_gaps() -> None:
    bars = (_bar("2026-12-18"), _bar("2026-12-22"))

    report = bp.detect_gaps(bars, asset="commodity", as_of="2026-12-26")

    assert report.missing_count == 1
    assert report.stale_days == STALE_PAST_TOLERANCE
    assert report.status == bp.STATUS_STALE


def test_detect_gaps_stale_tolerance_boundary_is_inclusive() -> None:
    bars = (_bar("2026-12-21"),)

    report = bp.detect_gaps(bars, asset="us", as_of="2026-12-24")

    assert report.stale_days == STALE_WITHIN_TOLERANCE
    assert report.status == bp.STATUS_OK


def test_detect_gaps_as_of_before_last_bar_clamps_stale_to_zero() -> None:
    bars = (_bar("2026-12-21"),)

    report = bp.detect_gaps(bars, asset="us", as_of="2026-12-20")

    assert report.stale_days == 0
    assert report.status == bp.STATUS_OK


def test_detect_gaps_truncates_missing_list() -> None:
    bars = (_bar("2026-12-01"), _bar("2026-12-31"))

    report = bp.detect_gaps(bars, asset="crypto", as_of="2026-12-31", max_listed=2)

    assert report.missing_count == MISSING_DAYS
    assert report.missing_dates == ("2026-12-02", "2026-12-03")
    assert report.missing_more == MISSING_MORE


@pytest.mark.parametrize("bad", ["2026/12/21", "20261221", 20261221, None])
def test_detect_gaps_rejects_bad_as_of(bad: object) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        bp.detect_gaps((_bar("2026-12-18"),), asset="us", as_of=cast(str, bad))

    assert excinfo.value.field == "bars_pool.as_of"
    assert excinfo.value.detail == f"as_of 必须是 YYYY-MM-DD：{bad!r}"


def test_detect_gaps_rejects_unknown_asset() -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        bp.detect_gaps((_bar("2026-12-18"),), asset="forex", as_of="2026-12-21")

    assert excinfo.value.field == "bars_pool.asset"
    assert excinfo.value.detail == "未知资产类：forex"
