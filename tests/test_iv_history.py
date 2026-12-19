"""卡 8-15：IV 滚动历史与分位（严格小于、同日覆盖、原子写、坏行报错）。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from structure_sentinel.services.iv_history import (
    MIN_SAMPLES,
    percentile_of,
    record_and_percentile,
)


def _numbers(count: int) -> tuple[float, ...]:
    """1..count 的浮点序列（便于算「严格小于」的分母）。"""
    return tuple(float(value) for value in range(1, count + 1))


def test_percentile_is_none_below_minimum() -> None:
    """样本不足 MIN_SAMPLES → None（不猜「低位/中性」）。"""
    assert percentile_of((), 50.0) is None
    assert percentile_of(_numbers(MIN_SAMPLES - 1), 50.0) is None


def test_percentile_is_zero_when_current_is_the_smallest() -> None:
    """当前值比历史全都小 → 0（严格小于口径下无人低于它）。"""
    assert percentile_of((10.0, 20.0, 30.0), 5.0, minimum=3) == pytest.approx(0.0)


def test_percentile_is_hundred_when_current_is_the_largest() -> None:
    """当前值比历史全都大 → 100。"""
    assert percentile_of((10.0, 20.0, 30.0), 40.0, minimum=3) == pytest.approx(100.0)


def test_percentile_uses_strict_less_than() -> None:
    """等于历史值不算「低于」：{10,20,30} 里 20 的分位 = 100×1/3（不是 2/3）。"""
    assert percentile_of((10.0, 20.0, 30.0), 20.0, minimum=3) == pytest.approx(100 / 3)


def test_percentile_all_equal_history_is_zero() -> None:
    """历史全平 → 无值严格小于当前 → 0。"""
    assert percentile_of((5.0, 5.0, 5.0), 5.0, minimum=3) == pytest.approx(0.0)


def test_record_first_day_returns_none_and_writes_line(tmp_path: Path) -> None:
    """首日：分位还不够算 → None，但当日值必须落盘（逐字）。"""
    path = tmp_path / "a" / "b" / "NVDA.jsonl"

    assert record_and_percentile(path, day="2026-12-18", iv30=50.5) is None
    assert path.read_text(encoding="utf-8") == '{"date": "2026-12-18", "iv30": 50.5}\n'


def test_record_excludes_current_day_from_percentile(tmp_path: Path) -> None:
    """分位只拿「当日之前」的历史算，且按追加顺序保留记录。"""
    path = tmp_path / "NVDA.jsonl"

    assert record_and_percentile(path, day="2026-12-17", iv30=10.0, minimum=1) is None
    second = record_and_percentile(path, day="2026-12-18", iv30=20.0, minimum=1)

    assert second == pytest.approx(100.0)
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines == [
        '{"date": "2026-12-17", "iv30": 10.0}',
        '{"date": "2026-12-18", "iv30": 20.0}',
    ]


def test_record_same_day_overwrites_in_place(tmp_path: Path) -> None:
    """同日重跑覆盖旧值（位置不变）；当日的旧值也不参与自己的分位。"""
    path = tmp_path / "NVDA.jsonl"
    record_and_percentile(path, day="2026-12-16", iv30=30.0, minimum=1)
    record_and_percentile(path, day="2026-12-17", iv30=20.0, minimum=1)

    rerun = record_and_percentile(path, day="2026-12-16", iv30=15.0, minimum=1)

    assert rerun == pytest.approx(0.0)
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines == [
        '{"date": "2026-12-16", "iv30": 15.0}',
        '{"date": "2026-12-17", "iv30": 20.0}',
    ]


def test_record_ignores_blank_lines(tmp_path: Path) -> None:
    """空行被忽略；写回时不再带空行。"""
    path = tmp_path / "NVDA.jsonl"
    path.write_text('{"date": "2026-12-17", "iv30": 10.0}\n\n', encoding="utf-8")

    record_and_percentile(path, day="2026-12-18", iv30=20.0, minimum=1)

    assert path.read_text(encoding="utf-8").splitlines() == [
        '{"date": "2026-12-17", "iv30": 10.0}',
        '{"date": "2026-12-18", "iv30": 20.0}',
    ]


@pytest.mark.parametrize(
    ("line", "message"),
    [
        ("not json", "NVDA.jsonl:1 不是合法 JSON"),
        ("[]", "NVDA.jsonl:1 必须是 JSON 对象"),
        ('{"iv30": 10.0}', "NVDA.jsonl:1 缺 date（非空字符串）"),
        ('{"date": "", "iv30": 10.0}', "NVDA.jsonl:1 缺 date（非空字符串）"),
        ('{"date": "2026-12-17", "iv30": "bad"}', "NVDA.jsonl:1 的 iv30 必须是数字"),
        ('{"date": "2026-12-17", "iv30": true}', "NVDA.jsonl:1 的 iv30 必须是数字"),
        ('{"date": "2026-12-17"}', "NVDA.jsonl:1 的 iv30 必须是数字"),
    ],
)
def test_record_rejects_corrupt_history(
    tmp_path: Path, line: str, message: str
) -> None:
    """坏行 → ValueError 且消息精确（带「文件名:行号」定位；绝不悄悄跳过）。"""
    path = tmp_path / "NVDA.jsonl"
    path.write_text(line + "\n", encoding="utf-8")

    with pytest.raises(ValueError) as error:
        record_and_percentile(path, day="2026-12-18", iv30=20.0)

    assert str(error.value) == message


def test_error_reports_one_based_line_number(tmp_path: Path) -> None:
    """行号从 1 起算：第 2 行坏 → 报 ``NVDA.jsonl:2``（不是 1 或 3）。"""
    path = tmp_path / "NVDA.jsonl"
    path.write_text(
        '{"date": "2026-12-17", "iv30": 10.0}\nnot json\n', encoding="utf-8"
    )

    with pytest.raises(ValueError) as error:
        record_and_percentile(path, day="2026-12-18", iv30=20.0)

    assert str(error.value) == "NVDA.jsonl:2 不是合法 JSON"


def test_history_file_is_valid_jsonl(tmp_path: Path) -> None:
    """落盘每行都是合法 JSON 对象（下游可直接按 JSONL 读）。"""
    path = tmp_path / "NVDA.jsonl"
    record_and_percentile(path, day="2026-12-17", iv30=10.0)
    record_and_percentile(path, day="2026-12-18", iv30=20.0)

    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]

    assert rows == [
        {"date": "2026-12-17", "iv30": 10.0},
        {"date": "2026-12-18", "iv30": 20.0},
    ]
