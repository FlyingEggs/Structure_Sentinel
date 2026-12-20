"""卡 9-20：`services/seasonality.py` —— 月收益 / 月份效应 / 渲染（纯函数）。"""

from __future__ import annotations

import json

import pytest

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services import seasonality as sn
from structure_sentinel.services.commodity_universe import DailyPoint

STAMP = "2026-12-20T05:00:00Z"
MIN_SAMPLES = sn.MIN_SAMPLES


def _pt(day: str, close: float) -> DailyPoint:
    return DailyPoint(date=day, close=close, volume=10.0, open_interest=None)


# ------------------------------------------------------------- monthly_returns


def test_monthly_returns_uses_last_close_of_each_month() -> None:
    points = (
        _pt("2026-01-15", 100.0),
        _pt("2026-01-31", 110.0),
        _pt("2026-02-10", 121.0),
        _pt("2026-04-05", 108.9),
    )
    result = sn.monthly_returns(points)
    assert [month for month, _ in result] == [2, 4]
    assert result[0][1] == pytest.approx(10.0)
    assert result[1][1] == pytest.approx(-10.0)


def test_monthly_returns_empty_is_empty() -> None:
    assert sn.monthly_returns(()) == ()


def test_monthly_returns_single_month_has_no_return() -> None:
    assert sn.monthly_returns((_pt("2026-01-31", 100.0),)) == ()


@pytest.mark.parametrize(
    ("first", "second"),
    [(0.0, 1.0), (-1.0, 1.0), (1.0, 0.0), (1.0, -1.0)],
)
def test_monthly_returns_rejects_non_positive_close(
    first: float, second: float
) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        sn.monthly_returns((_pt("2026-01-31", first), _pt("2026-02-28", second)))
    assert excinfo.value.field == "seasonality.close"
    assert excinfo.value.detail == "收盘价必须为正"


def test_monthly_returns_accepts_sub_unit_closes() -> None:
    """小于 1 的正价必须合法（门槛是 `<= 0.0` 而不是 `<= 1.0`）。"""
    result = sn.monthly_returns(
        (
            _pt("2026-01-31", 0.5),
            _pt("2026-02-28", 1.0),
            _pt("2026-03-31", 0.5),
        )
    )
    assert [month for month, _ in result] == [2, 3]
    assert result[0][1] == pytest.approx(100.0)
    assert result[1][1] == pytest.approx(-50.0)


@pytest.mark.parametrize("day", ["2026", "2026/01/02", "2026-ab-01"])
def test_monthly_returns_rejects_malformed_date(day: str) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        sn.monthly_returns((_pt(day, 1.0),))
    assert excinfo.value.field == "seasonality.date"
    assert excinfo.value.detail == f"日期必须是 YYYY-MM：{day!r}"


def test_monthly_returns_rejects_out_of_range_month() -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        sn.monthly_returns((_pt("2026-13-01", 1.0),))
    assert excinfo.value.field == "seasonality.date"
    assert excinfo.value.detail == "月份越界：'2026-13-01'"


def test_monthly_returns_accepts_short_and_december_dates() -> None:
    """`YYYY-MM`（7 字符）合法；12 月是合法月份（`<= 12` 不是 `< 12`）。"""
    result = sn.monthly_returns((_pt("2026-11", 100.0), _pt("2026-12-31", 110.0)))
    assert result == ((12, pytest.approx(10.0)),)


# ------------------------------------------------------------- monthly_effects


def test_monthly_effects_always_twelve_months() -> None:
    stats = sn.monthly_effects(())
    assert len(stats) == sn.MONTHS_PER_YEAR
    assert [stat.month for stat in stats] == list(range(1, 13))
    assert all(stat.count == 0 for stat in stats)
    assert all(stat.mean_pct is None and stat.win_rate is None for stat in stats)


def test_monthly_effects_computes_mean_win_rate_median() -> None:
    returns = [(1, 1.0), (1, 2.0), (1, 3.0), (1, -1.0), (1, -2.0), (1, 0.0)]
    stats = sn.monthly_effects(returns)
    january = stats[0]
    assert january.count == len(returns)
    assert january.mean_pct == pytest.approx(0.5)
    assert january.win_rate == pytest.approx(0.5)  # 0 不算胜
    assert january.median_pct == pytest.approx(0.5)


def test_monthly_effects_insufficient_sample_has_no_stats() -> None:
    returns = [(2, 1.0), (2, 2.0), (2, 3.0), (2, 4.0)]  # 4 < MIN_SAMPLES
    february = sn.monthly_effects(returns)[1]
    assert february.count == MIN_SAMPLES - 1
    assert february.mean_pct is None
    assert february.win_rate is None
    assert february.median_pct is None


def test_monthly_effects_exact_min_samples_is_enough() -> None:
    march_month = 3
    returns = [(march_month, float(value)) for value in range(1, MIN_SAMPLES + 1)]
    march = sn.monthly_effects(returns)[march_month - 1]
    assert march.month == march_month
    assert march.count == MIN_SAMPLES
    assert march.mean_pct == pytest.approx(3.0)
    assert march.win_rate == pytest.approx(1.0)


# ---------------------------------------------------------------------- render


def _report() -> sn.SeasonalityReport:
    item = sn.SymbolSeasonality(
        symbol="RB0",
        bars=100,
        months=(
            sn.MonthStat(month=1, count=6, mean_pct=1.5, win_rate=0.5, median_pct=1.2),
            sn.MonthStat(month=2, count=3),
        ),
    )
    return sn.SeasonalityReport(generated_at=STAMP, symbols=(item,))


def test_render_markdown_exact() -> None:
    expected = "\n".join(
        [
            "# 商品季节性（月份效应） · 2026-12-20",
            "",
            "- 生成时间（UTC）：2026-12-20T05:00:00Z",
            "",
            "## RB0（100 根）",
            "",
            sn.MONTH_HEADER,
            sn.MONTH_RULE,
            "| 1 | 6 | 1.50 | 50.0 | 1.20 |",
            "| 2 | 3 | 样本不足 | 样本不足 | 样本不足 |",
            "",
            "## 口径与免责",
            "",
            *(f"- {note}" for note in sn.SEASONALITY_NOTES),
        ]
    )
    assert sn.render_markdown(_report()) == expected


def test_render_markdown_error_and_empty_symbols() -> None:
    failed = sn.SymbolSeasonality(symbol="M0", bars=0, error="DataSourceError: boom")
    no_months = sn.SymbolSeasonality(symbol="I0", bars=5, months=())
    report = sn.SeasonalityReport(generated_at=STAMP, symbols=(failed, no_months))
    expected = "\n".join(
        [
            "# 商品季节性（月份效应） · 2026-12-20",
            "",
            "- 生成时间（UTC）：2026-12-20T05:00:00Z",
            "",
            "## M0（取数失败）",
            "",
            "- 错误：DataSourceError: boom",
            "",
            "## I0（5 根）",
            "",
            sn.EMPTY,
            "",
            "## 口径与免责",
            "",
            *(f"- {note}" for note in sn.SEASONALITY_NOTES),
        ]
    )
    assert sn.render_markdown(report) == expected


def test_render_markdown_without_symbols() -> None:
    report = sn.SeasonalityReport(generated_at=STAMP, symbols=())
    expected = "\n".join(
        [
            "# 商品季节性（月份效应） · 2026-12-20",
            "",
            "- 生成时间（UTC）：2026-12-20T05:00:00Z",
            "",
            sn.EMPTY,
            "",
            "## 口径与免责",
            "",
            *(f"- {note}" for note in sn.SEASONALITY_NOTES),
        ]
    )
    assert sn.render_markdown(report) == expected


def test_render_markdown_escapes_cells() -> None:
    failed = sn.SymbolSeasonality(symbol="X0", bars=0, error="A|B\nC\rD")
    report = sn.SeasonalityReport(generated_at=STAMP, symbols=(failed,))
    assert "- 错误：A\\|B C D" in sn.render_markdown(report)


def test_render_markdown_short_stamp() -> None:
    report = sn.SeasonalityReport(generated_at="2026", symbols=())
    assert sn.render_markdown(report).startswith("# 商品季节性（月份效应） · 2026\n")


def test_cell_maps_none_to_dash() -> None:
    assert (
        sn._cell(None) == sn.DASH
    )  # reason: 私有纯函数单测（同 tests/test_scan_spot_market.py 先例）
    assert sn._cell("A|B\nC") == "A\\|B C"


def test_render_json_round_trip() -> None:
    report = _report()
    text = sn.render_json(report)
    payload = json.loads(text)
    assert payload["generated_at"] == STAMP
    assert payload["notes"] == list(sn.SEASONALITY_NOTES)
    assert payload["symbols"] == [
        {
            "symbol": "RB0",
            "bars": 100,
            "error": None,
            "months": [
                {
                    "month": 1,
                    "count": 6,
                    "mean_pct": 1.5,
                    "win_rate": 0.5,
                    "median_pct": 1.2,
                },
                {
                    "month": 2,
                    "count": 3,
                    "mean_pct": None,
                    "win_rate": None,
                    "median_pct": None,
                },
            ],
        }
    ]
    assert text == json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)
