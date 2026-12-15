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
EXPECTED_ROWS = 2

HEADER = "timestamp,open,high,low,close,volume\n"
T0 = "2026-01-01T00:00:00+00:00"
T1 = "2026-01-01T01:00:00+00:00"
T2 = "2026-01-01T02:00:00+00:00"
T3 = "2026-01-01T03:00:00+00:00"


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
    ("body", "field", "detail"),
    [
        ("", "bars.timestamp", "没有数据行"),
        (
            f"{T0},100,101,99,100.5,10\n{T0},100,101,99,100.5,10\n",
            "bars.timestamp",
            f"第 2 行时间未严格递增：{T0}",
        ),
        (
            f"{T1},100,101,99,100.5,10\n{T0},100,101,99,100.5,10\n",
            "bars.timestamp",
            f"第 2 行时间未严格递增：{T0}",
        ),
        (
            f"{T0},100,101,99,100.5,10\n{T1},100,101,99,oops,10\n",
            "bars.close",
            "第 3 行不是数字：oops",
        ),
        (
            "not-a-time,100,101,99,100.5,10\n",
            "bars.timestamp",
            "第 2 行不是 ISO8601：not-a-time",
        ),
        (f"{T0},100,101,99,100.5,\n", "bars.volume", "第 2 行为空"),
        (f"{T0},100,101,99,100.5\n", "bars.volume", "第 2 行为空"),
        (f"{T0},,101,99,100.5,10\n", "bars.open", "第 2 行为空"),
        (f"{T0},100,x,99,100.5,10\n", "bars.high", "第 2 行不是数字：x"),
        (f"{T0},100,101,x,100.5,10\n", "bars.low", "第 2 行不是数字：x"),
        (",100,101,99,100.5,10\n", "bars.timestamp", "第 2 行为空"),
    ],
    ids=[
        "empty",
        "duplicate-time",
        "rollback-time",
        "close-not-number",
        "bad-time",
        "empty-volume",
        "missing-volume-cell",
        "empty-open",
        "high-not-number",
        "low-not-number",
        "empty-timestamp",
    ],
)
def test_rejects_bad_rows(tmp_path: Path, body: str, field: str, detail: str) -> None:
    """空文件、时间重复/回退、非数字、坏时间、空字段都要报出精确字段路径与文案。"""
    path = _write(tmp_path, body)

    with pytest.raises(SnapshotValidationError) as error:
        load_bars(path)

    assert error.value.field == field
    assert error.value.detail == detail


def test_rejects_missing_column(tmp_path: Path) -> None:
    """缺列要报缺哪一列（多列时按列定义顺序全列出来），而不是读出一堆 0。"""
    path = tmp_path / "bars.csv"
    path.write_text(
        f"timestamp,open,high,low,close\n{T0},100,101,99,100.5\n", encoding="utf-8"
    )

    with pytest.raises(SnapshotValidationError) as error:
        load_bars(path)

    assert error.value.field == "bars.columns"
    assert error.value.detail == "缺少列：volume"


def test_rejects_multiple_missing_columns(tmp_path: Path) -> None:
    """缺多列时要按 `REQUIRED_COLUMNS` 顺序逐列列出（分隔符是两个字符）。"""
    path = tmp_path / "bars.csv"
    path.write_text(
        f"timestamp,open,high,close\n{T0},100,101,100.5\n", encoding="utf-8"
    )

    with pytest.raises(SnapshotValidationError) as error:
        load_bars(path)

    assert error.value.detail == "缺少列：low, volume"


def test_missing_file_is_rejected(tmp_path: Path) -> None:
    """文件不存在要结构化报错（不是抛 FileNotFoundError），文案带路径。"""
    path = tmp_path / "nope.csv"

    with pytest.raises(SnapshotValidationError) as error:
        load_bars(path)

    assert error.value.field == "bars.path"
    assert error.value.detail == f"文件不存在：{path}"


def test_rejects_unknown_adjustment(tmp_path: Path) -> None:
    """未知复权口径必须报错，且列出可选口径。"""
    path = _write(tmp_path, _rows(f"{T0},100,101,99,100.5,10"))

    with pytest.raises(SnapshotValidationError) as error:
        load_bars(path, adjustment="forward")

    assert error.value.field == "bars.adjustment"
    assert error.value.detail == "未知复权口径：forward（可选 ('none', 'back')）"


def test_back_adjustment_requires_factor_column(tmp_path: Path) -> None:
    """要求后复权却没有 factor 列 → 报错，绝不假装复权过。"""
    path = _write(tmp_path, _rows(f"{T0},100,101,99,100.5,10"))

    with pytest.raises(SnapshotValidationError) as error:
        load_bars(path, adjustment=ADJUSTMENT_BACK)

    assert error.value.field == "bars.factor"
    assert error.value.detail == "后复权需要 factor 列"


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
    """只有一根 bar 无法切分；两根刚好够（`<` 写成 `<=` 会误拒两根）。"""
    bars = load_bars(sample_bars_path)
    with pytest.raises(SnapshotValidationError) as error:
        split_by_time(bars[:1], 0.5)

    assert error.value.field == "bars.timestamp"
    assert error.value.detail == "样本不足以切分样本外"
    assert split_by_time(bars[:2], 0.5) == (bars[:1], bars[1:2])


def test_split_by_time_clamps_cut_to_keep_both_sides(
    sample_bars_path: Path,
) -> None:
    """样本外占比再小也要给样本外留一行（否则 ``out`` 为空、回测无从比较）。"""
    trimmed = load_bars(sample_bars_path)[:4]

    in_sample, out_sample = split_by_time(trimmed, 0.01)

    assert (len(in_sample), len(out_sample)) == (3, 1)


def test_split_by_time_rejects_bad_fraction_detail(sample_bars_path: Path) -> None:
    """非法占比的文案要带具体数值。"""
    with pytest.raises(SnapshotValidationError) as error:
        split_by_time(load_bars(sample_bars_path), 1.0)

    assert error.value.detail == "样本外占比必须在 (0,1)：1.0"


def test_back_adjustment_scales_every_price_field(
    write_bars_factory: Callable[..., Path], tmp_path: Path
) -> None:
    """后复权必须把 open/high/low/close 全部按因子放大（不能漏字段或改成除法）。"""
    path = write_bars_factory(
        tmp_path,
        extra="factor",
        rows=[f"{T0},100,101,99,100.5,10,2.0"],
    )

    bars = load_bars(path, adjustment=ADJUSTMENT_BACK)

    assert bars[0].open == pytest.approx(200.0)
    assert bars[0].high == pytest.approx(202.0)
    assert bars[0].low == pytest.approx(198.0)
    assert bars[0].close == pytest.approx(201.0)
    assert bars[0].volume == pytest.approx(10.0)


def test_factor_one_is_accepted(
    write_bars_factory: Callable[..., Path], tmp_path: Path
) -> None:
    """因子 1.0 是合法的（等于不复权，不该被 `<= 1.0` 误拒）。"""
    path = write_bars_factory(
        tmp_path, extra="factor", rows=[f"{T0},100,101,99,100.5,10,1.0"]
    )

    bars = load_bars(path, adjustment=ADJUSTMENT_BACK)

    assert bars[0].close == pytest.approx(100.5)


@pytest.mark.parametrize(
    ("cell", "detail"),
    [
        ("0", "第 2 行因子必须为正：0.0"),
        ("-1", "第 2 行因子必须为正：-1.0"),
        ("x", "第 2 行不是数字：x"),
    ],
    ids=["zero", "negative", "not-number"],
)
def test_factor_errors_point_at_the_row(
    write_bars_factory: Callable[..., Path], tmp_path: Path, cell: str, detail: str
) -> None:
    """因子出错要指出是哪一行（行号与数字/正数两类文案都要精确）。"""
    path = write_bars_factory(
        tmp_path, extra="factor", rows=[f"{T0},100,101,99,100.5,10,{cell}"]
    )

    with pytest.raises(SnapshotValidationError) as error:
        load_bars(path, adjustment=ADJUSTMENT_BACK)

    assert error.value.field == "bars.factor"
    assert error.value.detail == detail


def test_continuous_requires_contract_column_detail(tmp_path: Path) -> None:
    """主力拼接缺 contract 列的文案逐字。"""
    path = _write(tmp_path, _rows(f"{T0},100,101,99,100.5,10"))

    with pytest.raises(SnapshotValidationError) as error:
        load_bars(path, continuous=True)

    assert error.value.field == "bars.contract"
    assert error.value.detail == "主力拼接需要 contract 列"


def test_continuous_splices_rollover_at_first_bar(
    write_bars_factory: Callable[..., Path], tmp_path: Path
) -> None:
    """换月发生在**第二根**（index=1）也要拼接（反向循环的终点不能写成 1）。"""
    path = write_bars_factory(
        tmp_path,
        extra="contract",
        rows=[
            f"{T0},100,101,99,100,10,RB2601",
            f"{T1},110,111,109,110,10,RB2605",
            f"{T2},111,112,110,113,10,RB2605",
        ],
    )

    bars = load_bars(path, continuous=True)

    assert bars[0].close == pytest.approx(110.0)
    assert bars[1].close == pytest.approx(110.0)
    assert bars[2].close == pytest.approx(113.0)


def test_continuous_compounds_multiple_rollovers(
    write_bars_factory: Callable[..., Path], tmp_path: Path
) -> None:
    """两次换月要**连乘**因子（`=` 会覆盖掉更早那次的因子）。"""
    path = write_bars_factory(
        tmp_path,
        extra="contract",
        rows=[
            f"{T0},100,101,99,100,10,RB2601",
            f"{T1},110,111,109,112,10,RB2605",
            f"{T2},111,112,110,111,10,RB2605",
            f"{T3},120,121,119,120,10,RB2610",
        ],
    )

    bars = load_bars(path, continuous=True)

    assert bars[0].close == pytest.approx(100 * (110 / 100) * (120 / 111))
    assert bars[1].close == pytest.approx(112 * (120 / 111))


def test_reads_utf8_and_skips_blank_lines(
    write_bars_factory: Callable[..., Path], tmp_path: Path
) -> None:
    """文件按 UTF-8 读（含非 ASCII 备注列），空白行跳过但数据行保留。"""
    path = write_bars_factory(
        tmp_path,
        extra="note",
        rows=[
            f"{T0},100,101,99,100.5,10,螺纹钢🎯",
            "   ",
            f"{T1},101,102,100,101.5,10,备注",
        ],
    )

    bars = load_bars(path)

    assert len(bars) == EXPECTED_ROWS
    assert bars[1].close == pytest.approx(101.5)
