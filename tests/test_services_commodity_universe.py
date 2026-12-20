"""卡 9-19：`services/commodity_universe.py` —— 滚动均值 / 门槛 / 排序 / 渲染（纯函数）。"""

from __future__ import annotations

import json

import pytest

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services import commodity_universe as cu

STAMP = "2026-12-20T05:00:00Z"
TWO_BARS = 2
LAST_AVG = 10.0
DEFAULT_VOLUME = 1000.0
MEAN_OI = 200.0
CANDIDATE_COUNT = 31
EMPTY_SECTIONS = 3


def pts(
    n: int = 3,
    *,
    close: float = 100.0,
    volume: float = 1000.0,
    oi: float | None = 200000.0,
    day_offset: int = 0,
) -> tuple[cu.DailyPoint, ...]:
    return tuple(
        cu.DailyPoint(
            date=f"2026-01-{day_offset + index + 1:02d}",
            close=close,
            volume=volume,
            open_interest=oi,
        )
        for index in range(n)
    )


def _row(
    code: str,
    oi: float | None = None,
    volume: float | None = 500000.0,
    *,
    oi_missing: bool = False,
) -> cu.UniverseRow:
    return cu.UniverseRow(
        code=code,
        bars=20,
        avg_oi=oi,
        avg_volume=volume,
        last_close=10.0,
        last_date="2026-12-18",
        oi_missing=oi_missing,
    )


# ------------------------------------------------------------------- summarize


def test_summarize_exact_averages_and_last_bar() -> None:
    row = cu.summarize("RB", pts(3), 3)
    assert row == cu.UniverseRow(
        code="RB",
        bars=3,
        avg_oi=200000.0,
        avg_volume=1000.0,
        last_close=100.0,
        last_date="2026-01-03",
    )


def test_summarize_uses_only_last_window() -> None:
    points = (
        *pts(2, volume=1.0, oi=1.0, day_offset=0),
        *pts(2, volume=10.0, oi=10.0, day_offset=0),
    )
    row = cu.summarize("RB", points, 2)
    assert row.bars == TWO_BARS
    assert row.avg_oi == LAST_AVG
    assert row.avg_volume == LAST_AVG
    assert row.last_date == "2026-01-02"


def test_summarize_missing_oi_is_not_zero() -> None:
    row = cu.summarize("RB", pts(3, oi=None), 3)
    assert row.avg_oi is None
    assert row.oi_missing is True
    assert row.avg_volume == DEFAULT_VOLUME


def test_summarize_partial_oi_averages_available_points() -> None:
    points = (
        cu.DailyPoint("2026-01-01", 1.0, 10.0, 100.0),
        cu.DailyPoint("2026-01-02", 1.0, 10.0, None),
        cu.DailyPoint("2026-01-03", 1.0, 10.0, 300.0),
    )
    row = cu.summarize("RB", points, 3)
    assert row.avg_oi == MEAN_OI
    assert row.oi_missing is False


def test_summarize_rejects_short_sample() -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        cu.summarize("RB", pts(2), 3)
    assert excinfo.value.field == "commodity_universe.bars"
    assert excinfo.value.detail == "RB 只有 2 根日线（需要 3）"


@pytest.mark.parametrize("window", [0, -1])
def test_summarize_rejects_bad_window(window: int) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        cu.summarize("RB", pts(3), window)
    assert excinfo.value.field == "commodity_universe.window"
    assert excinfo.value.detail == "window 必须 ≥ 1"


@pytest.mark.parametrize(
    ("close", "volume", "field", "detail"),
    [
        (0.0, 10.0, "commodity_universe.bars[0].close", "收盘价必须为正"),
        (-1.0, 10.0, "commodity_universe.bars[0].close", "收盘价必须为正"),
        (10.0, 0.0, "commodity_universe.bars[0].volume", "成交量必须为正"),
        (10.0, -5.0, "commodity_universe.bars[0].volume", "成交量必须为正"),
    ],
)
def test_summarize_rejects_non_positive(
    close: float, volume: float, field: str, detail: str
) -> None:
    points = (cu.DailyPoint("2026-01-01", close, volume, 1.0),)
    with pytest.raises(SnapshotValidationError) as excinfo:
        cu.summarize("RB", points, 1)
    assert excinfo.value.field == field
    assert excinfo.value.detail == detail


# ------------------------------------------------------------------------ rank


def test_rank_selects_rejects_and_orders() -> None:
    rows = (
        _row("RB", 300.0, 300.0),
        _row("M", 500.0, 50.0),  # 量不够
        _row("I", 50.0, 500.0),  # OI 不够
        _row("J", None, 500.0, oi_missing=True),  # OI 缺失 → 未过 OI 门槛
        cu.UniverseRow(code="TA", status=cu.STATUS_ERROR, error="boom"),
    )
    ranked = cu.rank(rows, top=5, min_oi=100.0, min_volume=100.0)
    assert [(r.code, r.status) for r in ranked] == [
        ("RB", "selected"),
        ("M", "rejected"),
        ("I", "rejected"),
        ("J", "rejected"),
        ("TA", "ERROR"),
    ]
    assert ranked[0].rank == 1
    assert ranked[1].rejected_by == "min_volume"
    assert ranked[2].rejected_by == "min_oi"
    assert ranked[3].rejected_by == "min_oi"
    assert ranked[3].oi_missing is True
    assert ranked[4].error == "boom"


def test_rank_top_truncates_with_rejected_top() -> None:
    rows = [_row(f"C{index}", float(index), 500.0) for index in range(1, 4)]
    ranked = cu.rank(rows, top=1, min_oi=0.0, min_volume=0.0)
    assert [(r.code, r.status, r.rank) for r in ranked] == [
        ("C3", "selected", 1),
        ("C2", "rejected", None),
        ("C1", "rejected", None),
    ]
    assert ranked[1].rejected_by == "top"
    assert ranked[2].rejected_by == "top"


def test_rank_sort_by_oi_tie_breaks_on_volume_then_code() -> None:
    rows = [
        _row("A", 100.0, 900.0),
        _row("B", 500.0, 900.0),
        _row("C", 500.0, 900.0),
        _row("D", 500.0, 100.0),
    ]
    ranked = cu.rank(rows, top=4, min_oi=0.0, min_volume=0.0)
    assert [r.code for r in ranked] == ["B", "C", "D", "A"]


def test_rank_sort_by_volume_primary_when_volume_differs() -> None:
    rows = [
        _row("A", 900.0, 100.0),
        _row("B", 100.0, 800.0),
    ]
    ranked = cu.rank(rows, top=2, sort_by=cu.SORT_VOLUME, min_oi=0.0, min_volume=0.0)
    assert [r.code for r in ranked] == ["B", "A"]


def test_rank_rejects_bad_args() -> None:
    with pytest.raises(SnapshotValidationError) as bad_top:
        cu.rank((), top=0)
    assert bad_top.value.field == "commodity_universe.top"
    assert bad_top.value.detail == "top 必须 ≥ 1"
    with pytest.raises(SnapshotValidationError) as bad_sort:
        cu.rank((), top=1, sort_by="nope")
    assert bad_sort.value.field == "commodity_universe.sort_by"
    assert bad_sort.value.detail == f"sort_by 必须是 {cu.SORT_KEYS} 之一：nope"


def test_candidate_codes_are_unique() -> None:
    assert len(cu.CANDIDATE_CODES) == CANDIDATE_COUNT
    assert len(set(cu.CANDIDATE_CODES)) == CANDIDATE_COUNT


# ---------------------------------------------------------------------- render


def _report() -> cu.UniverseReport:
    rows = (
        cu.UniverseRow(
            code="RB",
            bars=20,
            avg_oi=500000.0,
            avg_volume=400000.0,
            last_close=3100.0,
            last_date="2026-12-18",
            status=cu.STATUS_SELECTED,
            rank=1,
        ),
        cu.UniverseRow(
            code="M",
            bars=20,
            avg_oi=250000.0,
            avg_volume=120000.0,
            last_close=2902.0,
            last_date="2026-12-18",
            status=cu.STATUS_REJECTED,
            rejected_by="min_volume",
        ),
        cu.UniverseRow(
            code="J",
            bars=20,
            avg_oi=None,
            avg_volume=600000.0,
            last_close=1500.0,
            last_date="2026-12-18",
            oi_missing=True,
            status=cu.STATUS_REJECTED,
            rejected_by="min_oi",
        ),
        cu.UniverseRow(
            code="TA", status=cu.STATUS_ERROR, error="DataSourceError: boom"
        ),
    )
    return cu.UniverseReport(
        generated_at=STAMP,
        window=20,
        min_oi=100000.0,
        min_volume=200000.0,
        sort_by="oi",
        rows=rows,
    )


def test_render_markdown_exact() -> None:
    expected = "\n".join(
        [
            "# 商品期货品种池 · 2026-12-20",
            "",
            "- 生成时间（UTC）：2026-12-20T05:00:00Z",
            "- 窗口：20 个交易日 · 门槛：均OI ≥ 100000 手、均量 ≥ 200000 手 · 排序：oi",
            "",
            "## 一、入选（1）",
            "",
            cu.SELECTED_HEADER,
            cu.SELECTED_RULE,
            "| 1 | RB | 500000 | 400000 | 3100 | 2026-12-18 | 20 | - |",
            "",
            "## 二、淘汰（2）",
            "",
            cu.REJECTED_HEADER,
            cu.REJECTED_RULE,
            "| M | 250000 | 120000 | 2902 | 2026-12-18 | min_volume |",
            "| J | - | 600000 | 1500 | 2026-12-18 | min_oi（OI 缺失） |",
            "",
            "## 三、取数失败（1）",
            "",
            cu.ERROR_HEADER,
            cu.ERROR_RULE,
            "| TA | DataSourceError: boom |",
            "",
            "## 四、口径与免责",
            "",
            *(f"- {note}" for note in cu.UNIVERSE_NOTES),
        ]
    )
    assert cu.render_markdown(_report()) == expected


def test_render_markdown_empty_sections() -> None:
    report = cu.UniverseReport(
        generated_at=STAMP,
        window=20,
        min_oi=0.0,
        min_volume=0.0,
        sort_by="oi",
        rows=(),
    )
    text = cu.render_markdown(report)
    assert "## 一、入选（0）" in text
    assert "## 二、淘汰（0）" in text
    assert "## 三、取数失败（0）" in text
    assert text.count(cu.EMPTY) == EMPTY_SECTIONS


def test_render_markdown_escapes_cells() -> None:
    row = cu.UniverseRow(
        code="X|1",
        status=cu.STATUS_ERROR,
        error="A|B\rC\nD",
    )
    report = cu.UniverseReport(
        generated_at=STAMP,
        window=1,
        min_oi=0.0,
        min_volume=0.0,
        sort_by="oi",
        rows=(row,),
    )
    text = cu.render_markdown(report)
    assert "| X\\|1 | A\\|B C D |" in text


def test_render_markdown_short_stamp_falls_back() -> None:
    report = cu.UniverseReport(
        generated_at="2026", window=1, min_oi=0.0, min_volume=0.0, sort_by="oi", rows=()
    )
    assert cu.render_markdown(report).startswith("# 商品期货品种池 · 2026\n")


def test_render_json_round_trip() -> None:
    report = _report()
    text = cu.render_json(report)
    payload = json.loads(text)
    assert payload["generated_at"] == STAMP
    assert payload["window"] == cu.DEFAULT_WINDOW
    assert payload["filters"] == {
        "min_oi": 100000.0,
        "min_volume": 200000.0,
        "sort_by": "oi",
    }
    assert payload["notes"] == list(cu.UNIVERSE_NOTES)
    assert [row["code"] for row in payload["candidates"]] == ["RB", "M", "J", "TA"]
    assert [row["code"] for row in payload["selected"]] == ["RB"]
    assert payload["selected"][0] == {
        "code": "RB",
        "bars": 20,
        "avg_oi": 500000.0,
        "avg_volume": 400000.0,
        "last_close": 3100.0,
        "last_date": "2026-12-18",
        "oi_missing": False,
        "status": "selected",
        "rejected_by": None,
        "rank": 1,
        "error": None,
    }
    assert text == json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)


# ------------------------------------------------- 边界 / 排序键 / 渲染补测（杀变异）


def test_summarize_accepts_small_positive_volume() -> None:
    """成交量只要 > 0 就合法（0.5 手不能被当成 0 拒绝）。"""
    small_volume = 0.5
    row = cu.summarize("RB", pts(1, volume=small_volume), 1)
    assert row.avg_volume == small_volume


def test_summarize_last_close_uses_final_bar() -> None:
    last_close = 30.0
    points = (
        cu.DailyPoint("2026-01-01", 10.0, 10.0, 1.0),
        cu.DailyPoint("2026-01-02", 20.0, 10.0, 1.0),
        cu.DailyPoint("2026-01-03", last_close, 10.0, 1.0),
    )
    row = cu.summarize("RB", points, 3)
    assert row.last_close == last_close
    assert row.last_date == "2026-01-03"


def test_rank_threshold_boundary_is_inclusive() -> None:
    """均OI / 均量正好等于门槛 → 通过（`<` 不是 `<=`）。"""
    ranked = cu.rank([_row("RB", 100.0, 100.0)], top=5, min_oi=100.0, min_volume=100.0)
    assert ranked[0].status == cu.STATUS_SELECTED


def test_rank_oi_sort_small_value_before_missing() -> None:
    rows = [
        _row("W", 99.0, 999.0),
        _row("K", 0.5, 10.0),
        _row("P", None, 10.0, oi_missing=True),
    ]
    ranked = cu.rank(rows, top=1, min_oi=0.0, min_volume=0.0)
    assert [(r.code, r.status) for r in ranked] == [
        ("W", "selected"),
        ("K", "rejected"),
        ("P", "rejected"),
    ]


def test_rank_oi_sort_missing_oi_tie_breaks_on_volume() -> None:
    rows = [
        _row("W", 99.0, 999.0),
        _row("Z", None, 100.0, oi_missing=True),
        _row("A", None, 50.0, oi_missing=True),
    ]
    ranked = cu.rank(rows, top=1, min_oi=0.0, min_volume=0.0)
    assert [r.code for r in ranked] == ["W", "Z", "A"]


def test_rank_oi_sort_missing_volume_sorts_last() -> None:
    rows = [
        _row("W", 99.0, 999.0),
        _row("V", None, None, oi_missing=True),
        _row("K", None, 0.5, oi_missing=True),
    ]
    ranked = cu.rank(rows, top=1, min_oi=0.0, min_volume=0.0)
    assert [r.code for r in ranked] == ["W", "K", "V"]


def test_rank_volume_sort_missing_volume_sorts_last() -> None:
    rows = [
        _row("W", 999.0, 9999.0),
        _row("V", 5.0, None),
        _row("K", 5.0, 0.5),
    ]
    ranked = cu.rank(rows, top=1, sort_by=cu.SORT_VOLUME, min_oi=0.0, min_volume=0.0)
    assert [r.code for r in ranked] == ["W", "K", "V"]


def test_rank_volume_sort_tie_breaks_on_oi_desc_and_missing_last() -> None:
    rows = [
        _row("W", 999.0, 9999.0),
        _row("X", 5.0, 100.0),
        _row("Y", 9.0, 100.0),
        _row("N", None, 100.0, oi_missing=True),
        _row("S", 0.5, 100.0),
    ]
    ranked = cu.rank(rows, top=1, sort_by=cu.SORT_VOLUME, min_oi=0.0, min_volume=0.0)
    assert [r.code for r in ranked] == ["W", "Y", "X", "S", "N"]


def test_rank_rest_order_follows_sort_by() -> None:
    """「淘汰」区的排序也必须按 --sort（不是固定按 OI）。"""
    rows = [
        _row("X", 100.0, 900.0),
        _row("Z", 500.0, 500.0),
        _row("Y", 900.0, 100.0),
    ]
    ranked = cu.rank(rows, top=1, sort_by=cu.SORT_VOLUME, min_oi=0.0, min_volume=0.0)
    assert [(r.code, r.status) for r in ranked] == [
        ("X", "selected"),
        ("Z", "rejected"),
        ("Y", "rejected"),
    ]


def test_rank_failed_rows_sorted_by_code() -> None:
    rows = (
        cu.UniverseRow(code="TA", status=cu.STATUS_ERROR, error="e1"),
        cu.UniverseRow(code="I", status=cu.STATUS_ERROR, error="e2"),
        _row("RB", 500.0, 500.0),
    )
    ranked = cu.rank(rows, top=1, min_oi=0.0, min_volume=0.0)
    assert [r.code for r in ranked] == ["RB", "I", "TA"]


def test_render_markdown_selected_oi_missing_and_none_cells() -> None:
    row = cu.UniverseRow(
        code="RB",
        bars=20,
        avg_oi=500000.0,
        avg_volume=400000.0,
        last_close=None,
        last_date=None,
        oi_missing=True,
        status=cu.STATUS_SELECTED,
        rank=1,
    )
    report = cu.UniverseReport(
        generated_at=STAMP,
        window=20,
        min_oi=0.0,
        min_volume=0.0,
        sort_by="oi",
        rows=(row,),
    )
    assert "| 1 | RB | 500000 | 400000 | - | - | 20 | OI 缺失 |" in cu.render_markdown(
        report
    )
