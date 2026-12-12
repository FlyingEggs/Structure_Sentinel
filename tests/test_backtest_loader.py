"""回测数据加载：CSV 严格校验、复权与主力拼接口径。"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from structure_sentinel.backtest.loader import (
    ADJUSTMENT_BACK,
    load_bars,
    split_by_time,
)
from structure_sentinel.models.errors import SnapshotValidationError

SAMPLE_BAR_COUNT = 34

HEADER = "timestamp,open,high,low,close,volume\n"
T0 = "2026-01-01T00:00:00+00:00"
T1 = "2026-01-01T01:00:00+00:00"
T2 = "2026-01-01T02:00:00+00:00"


def _write(tmp_path: Path, body: str, *, extra: str = "") -> Path:
    path = tmp_path / "bars.csv"
    path.write_text(
        HEADER.rstrip("\n") + ("," + extra if extra else "") + "\n" + body,
        encoding="utf-8",
    )
    return path


def _rows(*lines: str) -> str:
    return "\n".join(lines) + "\n"


def test_loads_sample_fixture(sample_bars_path: Path) -> None:
    """录制的样本必须按行读成 Bar，且时间严格递增。"""
    bars = load_bars(sample_bars_path)

    assert len(bars) == SAMPLE_BAR_COUNT
    assert bars[0].timestamp == T0
    assert bars[0].close == pytest.approx(100.20)
    assert bars[-1].close == pytest.approx(85.20)
    assert bars[1].timestamp > bars[0].timestamp


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ("", "bars.timestamp"),
        (f"{T0},100,101,99,100.5,10\n{T0},100,101,99,100.5,10\n", "bars.timestamp"),
        (f"{T1},100,101,99,100.5,10\n{T0},100,101,99,100.5,10\n", "bars.timestamp"),
        (f"{T0},100,101,99,100.5,10\n{T1},100,101,99,oops,10\n", "bars.close"),
        ("not-a-time,100,101,99,100.5,10\n", "bars.timestamp"),
        (f"{T0},100,101,99,100.5,\n", "bars.volume"),
    ],
)
def test_rejects_bad_rows(tmp_path: Path, body: str, field: str) -> None:
    """空文件、时间重复/回退、非数字、坏时间、空字段都要报出精确字段路径。"""
    path = _write(tmp_path, body)

    with pytest.raises(SnapshotValidationError) as error:
        load_bars(path)

    assert error.value.field == field


def test_rejects_missing_column(tmp_path: Path) -> None:
    """缺列要报缺哪一列，而不是读出一堆 0。"""
    path = tmp_path / "bars.csv"
    path.write_text(
        f"timestamp,open,high,low,close\n{T0},100,101,99,100.5\n", encoding="utf-8"
    )

    with pytest.raises(SnapshotValidationError) as error:
        load_bars(path)

    assert error.value.field == "bars.columns"
    assert "volume" in error.value.detail


def test_missing_file_is_rejected(tmp_path: Path) -> None:
    """文件不存在要结构化报错（不是抛 FileNotFoundError）。"""
    with pytest.raises(SnapshotValidationError) as error:
        load_bars(tmp_path / "nope.csv")

    assert error.value.field == "bars.path"


def test_rejects_unknown_adjustment(tmp_path: Path) -> None:
    """未知复权口径必须报错。"""
    path = _write(tmp_path, _rows(f"{T0},100,101,99,100.5,10"))

    with pytest.raises(SnapshotValidationError) as error:
        load_bars(path, adjustment="forward")

    assert error.value.field == "bars.adjustment"


def test_back_adjustment_requires_factor_column(tmp_path: Path) -> None:
    """要求后复权却没有 factor 列 → 报错，绝不假装复权过。"""
    path = _write(tmp_path, _rows(f"{T0},100,101,99,100.5,10"))

    with pytest.raises(SnapshotValidationError) as error:
        load_bars(path, adjustment=ADJUSTMENT_BACK)

    assert error.value.field == "bars.factor"


def test_back_adjustment_scales_prices(
    write_bars_factory: Callable[..., Path], tmp_path: Path
) -> None:
    """后复权：价格 × 因子，成交量不变。"""
    path = write_bars_factory(
        tmp_path,
        extra="factor",
        rows=[f"{T0},100,101,99,100.5,10,2.0", f"{T1},101,102,100,101.5,10,2.0"],
    )

    bars = load_bars(path, adjustment=ADJUSTMENT_BACK)

    assert bars[0].open == pytest.approx(200.0)
    assert bars[0].close == pytest.approx(201.0)
    assert bars[0].volume == pytest.approx(10.0)


def test_back_adjustment_rejects_non_positive_factor(
    write_bars_factory: Callable[..., Path], tmp_path: Path
) -> None:
    """因子必须为正。"""
    path = write_bars_factory(
        tmp_path, extra="factor", rows=[f"{T0},100,101,99,100.5,10,0"]
    )

    with pytest.raises(SnapshotValidationError) as error:
        load_bars(path, adjustment=ADJUSTMENT_BACK)

    assert error.value.field == "bars.factor"


def test_continuous_requires_contract_column(tmp_path: Path) -> None:
    """主力拼接需要 contract 列。"""
    path = _write(tmp_path, _rows(f"{T0},100,101,99,100.5,10"))

    with pytest.raises(SnapshotValidationError) as error:
        load_bars(path, continuous=True)

    assert error.value.field == "bars.contract"


def test_continuous_splices_rollover_gap(
    write_bars_factory: Callable[..., Path], tmp_path: Path
) -> None:
    """换月跳空（100 → 110）必须被拼接消除：拼接后首根收盘 ≈ 新合约开盘。"""
    path = write_bars_factory(
        tmp_path,
        extra="contract",
        rows=[
            f"{T0},100,101,99,100,10,RB2601",
            f"{T1},100,101,99,100,10,RB2601",
            f"{T2},110,111,109,110,10,RB2605",
        ],
    )

    bars = load_bars(path, continuous=True)

    assert bars[1].close == pytest.approx(bars[2].open)
    assert bars[0].close == pytest.approx(110.0)


@pytest.mark.parametrize(
    ("out_fraction", "expected_in", "expected_out"),
    [(0.25, 3, 1), (0.5, 2, 2), (0.75, 1, 3)],
)
def test_split_by_time(
    sample_bars_path: Path, out_fraction: float, expected_in: int, expected_out: int
) -> None:
    """样本内/外按比例切分，且不丢行。"""
    bars = load_bars(sample_bars_path)
    trimmed = bars[:4]

    in_sample, out_sample = split_by_time(trimmed, out_fraction)

    assert (len(in_sample), len(out_sample)) == (expected_in, expected_out)
    assert in_sample + out_sample == trimmed


@pytest.mark.parametrize("bad_fraction", [0.0, 1.0, -0.1, 1.5])
def test_split_by_time_rejects_bad_fraction(
    sample_bars_path: Path, bad_fraction: float
) -> None:
    """样本外占比必须落在 (0,1)。"""
    with pytest.raises(SnapshotValidationError) as error:
        split_by_time(load_bars(sample_bars_path), bad_fraction)

    assert error.value.field == "bars.out_fraction"


def test_split_by_time_needs_two_bars(sample_bars_path: Path) -> None:
    """只有一根 bar 无法切分。"""
    with pytest.raises(SnapshotValidationError):
        split_by_time(load_bars(sample_bars_path)[:1], 0.5)
