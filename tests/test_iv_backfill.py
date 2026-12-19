"""卡 8-15b：IV 回填纯函数（挑选 ATM30 / 合并历史 / 原子落盘）。"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pytest

from structure_sentinel.services.iv_backfill import (
    SRC_TAG,
    existing_days,
    merge_history,
    pick_atm30_iv,
    record_samples,
    samples_from_rows,
)
from structure_sentinel.services.sources.dolthub import OptionRow

DAY = date(2026, 12, 17)


def _row(
    days: int, *, strike: float = 140.0, vol: float = 0.5, delta: float = 0.5
) -> OptionRow:
    return OptionRow(
        expiration=DAY + timedelta(days=days), strike=strike, vol=vol, delta=delta
    )


# —— pick_atm30_iv ——————————————————————————————————————————————


def test_pick_prefers_delta_nearest_half() -> None:
    """到期窗内取 |delta − 0.5| 最小的一行（不看 vol 大小）。"""
    rows = [
        _row(29, vol=0.60, delta=0.56),
        _row(29, vol=0.40, delta=0.495),
        _row(29, vol=0.70, delta=0.47),
    ]

    assert pick_atm30_iv(rows, DAY) == pytest.approx(40.0)


def test_pick_ignores_rows_outside_expiry_window() -> None:
    """19 天（太近）与 46 天（太远）都忽略；无候选 → None。"""
    assert pick_atm30_iv([_row(19), _row(46)], DAY) is None


@pytest.mark.parametrize("days", [20, 45])
def test_pick_accepts_window_boundaries(days: int) -> None:
    """窗口闭区间：20 与 45 天都在候选里。"""
    assert pick_atm30_iv([_row(days, vol=0.5)], DAY) == pytest.approx(50.0)


def test_pick_ignores_non_positive_vol() -> None:
    """vol <= 0 的行不是有效 IV（跳过，不拿 0 冒充）。"""
    rows = [_row(30, vol=0.0, delta=0.5), _row(31, vol=-0.1, delta=0.5)]

    assert pick_atm30_iv(rows, DAY) is None


def test_pick_tie_breaks_by_nearer_expiry() -> None:
    """delta 并列 → 取到期更近的那行。"""
    rows = [_row(40, vol=0.60, delta=0.5), _row(25, vol=0.40, delta=0.5)]

    assert pick_atm30_iv(rows, DAY) == pytest.approx(40.0)


def test_pick_tie_breaks_by_lower_strike() -> None:
    """delta 与到期都并列 → 取行权价更小的一行（确定性）。"""
    rows = [_row(30, strike=150.0, vol=0.60), _row(30, strike=140.0, vol=0.40)]

    assert pick_atm30_iv(rows, DAY) == pytest.approx(40.0)


def test_pick_scales_iv_to_percent() -> None:
    """vol 是小数 → ×100 成百分点。"""
    assert pick_atm30_iv([_row(30, vol=0.5607)], DAY) == pytest.approx(56.07)


def test_samples_from_rows_wraps_single_day() -> None:
    """有值 → {ISO 日: 百分点}；无值 → 空字典。"""
    found = samples_from_rows([_row(30, vol=0.5)], DAY)

    assert found == {"2026-12-17": pytest.approx(50.0)}
    assert samples_from_rows([_row(5)], DAY) == {}


# —— merge_history / existing_days ——————————————————————————————————


def test_merge_history_appends_missing_days_with_src() -> None:
    """已有日期原样保留；缺失日按升序追加，行格式逐字。"""
    text = '{"date": "2026-12-17", "iv30": 50.497}\n'

    merged = merge_history(
        text, {"2026-12-19": 51.0, "2026-12-18": 49.0, "2026-12-17": 99.0}
    )

    assert merged == (
        '{"date": "2026-12-17", "iv30": 50.497}\n'
        '{"date": "2026-12-18", "iv30": 49.0, "src": "dolthub_atm30_approx"}\n'
        '{"date": "2026-12-19", "iv30": 51.0, "src": "dolthub_atm30_approx"}\n'
    )


def test_merge_history_is_idempotent() -> None:
    """同样样本跑两次 → 输出相同（只补一次）。"""
    text = '{"date": "2026-12-17", "iv30": 50.497}\n'

    first = merge_history(text, {"2026-12-18": 49.0})
    second = merge_history(first, {"2026-12-18": 49.0})

    assert first == second


def test_merge_history_drops_blank_lines() -> None:
    """空行会在重写时去掉（不保留无意义空白）。"""
    text = '{"date": "2026-12-17", "iv30": 50.497}\n\n'

    assert merge_history(text, {}) == '{"date": "2026-12-17", "iv30": 50.497}\n'


@pytest.mark.parametrize(
    ("line", "message"),
    [
        ("not json", "第 1 行不是合法 JSON"),
        ("[]", "第 1 行必须是 JSON 对象"),
        ('{"iv30": 1.0}', "第 1 行缺 date（非空字符串）"),
        ('{"date": "", "iv30": 1.0}', "第 1 行缺 date（非空字符串）"),
    ],
)
def test_merge_history_rejects_corrupt_text(line: str, message: str) -> None:
    """已有文件坏行 → ValueError（带行号，不猜）。"""
    with pytest.raises(ValueError) as error:
        merge_history(line + "\n", {"2026-12-18": 49.0})

    assert str(error.value) == message


def test_existing_days_returns_date_set() -> None:
    """existing_days 记录已有日期（忽略空行；额外键不影响）。"""
    text = (
        '{"date": "2026-12-17", "iv30": 50.497}\n'
        '{"date": "2026-12-18", "iv30": 49.0, "src": "live"}\n'
    )

    assert existing_days(text) == frozenset({"2026-12-17", "2026-12-18"})


def test_existing_days_keeps_scanning_past_blank_lines() -> None:
    """中间有空行时不能提前停止扫描（后一行仍要算进已有日期）。"""
    text = (
        '{"date": "2026-12-17", "iv30": 50.497}\n'
        "\n"
        '{"date": "2026-12-18", "iv30": 49.0}\n'
    )

    assert existing_days(text) == frozenset({"2026-12-17", "2026-12-18"})


# —— record_samples ——————————————————————————————————————————————————


def test_record_samples_creates_dirs_and_file(tmp_path: Path) -> None:
    """首次写：目录自动创建；返回 (新增, 跳过)；无临时文件残留；行带 src 标注。"""
    path = tmp_path / "a" / "b" / "NVDA.jsonl"

    added, skipped = record_samples(path, {"2026-12-18": 49.0})

    assert (added, skipped) == (1, 0)
    assert path.read_text(encoding="utf-8") == (
        '{"date": "2026-12-18", "iv30": 49.0, "src": "dolthub_atm30_approx"}\n'
    )
    assert not path.with_name(path.name + ".tmp").exists()
    assert SRC_TAG == "dolthub_atm30_approx"


def test_record_samples_skips_existing_days(tmp_path: Path) -> None:
    """已有日期不覆盖（live 值优先）；其余补上。"""
    path = tmp_path / "NVDA.jsonl"
    path.write_text('{"date": "2026-12-17", "iv30": 50.497}\n', encoding="utf-8")

    added, skipped = record_samples(path, {"2026-12-17": 99.0, "2026-12-18": 49.0})

    assert (added, skipped) == (1, 1)
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines[0] == '{"date": "2026-12-17", "iv30": 50.497}'
    assert lines[1] == (
        '{"date": "2026-12-18", "iv30": 49.0, "src": "dolthub_atm30_approx"}'
    )


def test_record_samples_is_noop_when_nothing_new(tmp_path: Path) -> None:
    """全部已存在 → 不重写文件（字节不变）。"""
    path = tmp_path / "NVDA.jsonl"
    original = '{"date": "2026-12-17", "iv30": 50.497}\n'
    path.write_text(original, encoding="utf-8")

    added, skipped = record_samples(path, {"2026-12-17": 99.0})

    assert (added, skipped) == (0, 1)
    assert path.read_text(encoding="utf-8") == original


def test_record_samples_empty_samples_creates_no_file(tmp_path: Path) -> None:
    """没有样本 → 不创建空文件。"""
    path = tmp_path / "NVDA.jsonl"

    assert record_samples(path, {}) == (0, 0)
    assert not path.exists()
