"""卡 8-17：ETF 份额快照（净流入公式 / 同日覆盖 / 坏行 / 原子写）。"""

from __future__ import annotations

from pathlib import Path

import pytest

from structure_sentinel.services.etf_shares import (
    EtfShareSnapshot,
    estimate_net_flow,
    record_snapshot,
)
from structure_sentinel.services.sources.stockanalysis import EtfFacts

DAY1 = "2026-12-17"
DAY2 = "2026-12-18"
DAY3 = "2026-12-19"
TWO_DAYS = 2
THREE_DAYS = 3


def _facts(*, assets: float = 1_000_000_000.0, price: float = 100.0) -> EtfFacts:
    """默认：10 亿资产 / 100 元 → 1000 万份。"""
    return EtfFacts(
        price=price,
        assets_usd=assets,
        shares_out_text="10.00B",
        shares_est=assets / price,
    )


def test_estimate_net_flow_formula() -> None:
    """净流入估算 = 份额变化 × 价格。"""
    assert estimate_net_flow(10.0, 12.5, 100.0) == pytest.approx(250.0)


def test_first_record_has_no_flow_and_writes_exact_line(tmp_path: Path) -> None:
    """首日没有上一条 → flow=None；写出的行逐字（键排序）。"""
    path = tmp_path / "SPY.jsonl"

    snapshot = record_snapshot(path, day=DAY1, facts=_facts())

    assert snapshot == EtfShareSnapshot(
        day=DAY1, shares_est=10_000_000.0, flow_usd_est=None
    )
    assert path.read_text(encoding="utf-8") == (
        '{"assets_usd": 1000000000.0, "date": "2026-12-17", '
        '"flow_usd_est": null, "price": 100.0, "shares_est": 10000000.0, '
        '"shares_out_text": "10.00B"}\n'
    )
    assert not path.with_name(path.name + ".tmp").exists()


def test_second_day_computes_flow(tmp_path: Path) -> None:
    """次日：flow = (11,000,000 − 10,000,000) × 100 = 100,000,000。"""
    path = tmp_path / "SPY.jsonl"
    record_snapshot(path, day=DAY1, facts=_facts())

    snapshot = record_snapshot(path, day=DAY2, facts=_facts(assets=1_100_000_000.0))

    assert snapshot.flow_usd_est == pytest.approx(100_000_000.0)
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == TWO_DAYS
    assert '"flow_usd_est": 100000000.0' in lines[1]


def test_same_day_overwrites_in_place(tmp_path: Path) -> None:
    """同日重跑覆盖旧值（位置不变、条数不变）；当日值不当作自己的 prev。"""
    path = tmp_path / "SPY.jsonl"
    record_snapshot(path, day=DAY1, facts=_facts())
    record_snapshot(path, day=DAY2, facts=_facts(assets=1_100_000_000.0))

    snapshot = record_snapshot(path, day=DAY1, facts=_facts(assets=1_050_000_000.0))

    assert snapshot.flow_usd_est is None
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == TWO_DAYS
    assert '"date": "2026-12-17"' in lines[0]
    assert '"shares_est": 10500000.0' in lines[0]
    assert '"flow_usd_est": null' in lines[0]
    assert '"date": "2026-12-18"' in lines[1]
    assert '"shares_est": 11000000.0' in lines[1]


def test_previous_shares_picks_latest_among_several_earlier_days(
    tmp_path: Path,
) -> None:
    """多条更早记录里取最晚一条当 prev（份额变化只与上一交易日比较）。"""
    path = tmp_path / "SPY.jsonl"
    record_snapshot(path, day=DAY1, facts=_facts())
    record_snapshot(path, day=DAY2, facts=_facts(assets=1_100_000_000.0))

    snapshot = record_snapshot(path, day=DAY3, facts=_facts(assets=1_200_000_000.0))

    assert snapshot.flow_usd_est == pytest.approx(100_000_000.0)
    assert len(path.read_text(encoding="utf-8").splitlines()) == THREE_DAYS


def test_nested_output_directory_is_created(tmp_path: Path) -> None:
    """父目录不存在时自动创建（首次落盘不必先 mkdir）。"""
    path = tmp_path / "history" / "etf_shares" / "SPY.jsonl"

    record_snapshot(path, day=DAY1, facts=_facts())

    assert path.exists()


def test_non_ascii_text_stays_utf8_and_round_trips(tmp_path: Path) -> None:
    """文件固定 UTF-8 且不转义非 ASCII；次日读回时旧行文本保持不变（不按系统编码解码）。"""
    path = tmp_path / "SPY.jsonl"
    shares_text = "1.03 亿份"
    facts = EtfFacts(
        price=100.0,
        assets_usd=1_000_000_000.0,
        shares_out_text=shares_text,
        shares_est=10_000_000.0,
    )

    record_snapshot(path, day=DAY1, facts=facts)
    record_snapshot(path, day=DAY2, facts=_facts(assets=1_100_000_000.0))

    lines = path.read_text(encoding="utf-8").splitlines()
    assert f'"shares_out_text": "{shares_text}"' in lines[0]
    assert len(lines) == TWO_DAYS


def test_previous_shares_uses_latest_earlier_date(tmp_path: Path) -> None:
    """乱序回填：prev 取「更早日期中最晚的一条」（跳过更晚的记录）。"""
    path = tmp_path / "SPY.jsonl"
    record_snapshot(path, day=DAY1, facts=_facts())
    record_snapshot(path, day=DAY3, facts=_facts(assets=2_000_000_000.0))

    snapshot = record_snapshot(path, day=DAY2, facts=_facts(assets=1_200_000_000.0))

    assert snapshot.shares_est == pytest.approx(12_000_000.0)
    assert snapshot.flow_usd_est == pytest.approx(200_000_000.0)
    assert len(path.read_text(encoding="utf-8").splitlines()) == THREE_DAYS


def test_blank_lines_are_ignored(tmp_path: Path) -> None:
    """空行忽略（不报错）。"""
    path = tmp_path / "SPY.jsonl"
    record_snapshot(path, day=DAY1, facts=_facts())
    path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")

    snapshot = record_snapshot(path, day=DAY2, facts=_facts())

    assert snapshot.day == DAY2


@pytest.mark.parametrize(
    ("line", "message"),
    [
        ("not json", "第 1 行不是合法 JSON"),
        ("[]", "第 1 行必须是 JSON 对象"),
        (
            '{"shares_est": 1, "price": 1, "assets_usd": 1, "shares_out_text": "x"}',
            "第 1 行 date 必须是 YYYY-MM-DD 字符串",
        ),
        (
            '{"date": "2026-13-01", "shares_est": 1, "price": 1, "assets_usd": 1, '
            '"shares_out_text": "x"}',
            "第 1 行 date 必须是 YYYY-MM-DD 字符串",
        ),
        (
            '{"date": "2026-12-17", "shares_est": "x", "price": 1, "assets_usd": 1, '
            '"shares_out_text": "x"}',
            "第 1 行 shares_est 必须是数字",
        ),
        (
            '{"date": "2026-12-17", "shares_est": 1, "price": true, "assets_usd": 1, '
            '"shares_out_text": "x"}',
            "第 1 行 price 必须是数字",
        ),
        (
            '{"date": "2026-12-17", "shares_est": 1, "price": 1, "assets_usd": null, '
            '"shares_out_text": "x"}',
            "第 1 行 assets_usd 必须是数字",
        ),
        (
            '{"date": "2026-12-17", "shares_est": 1, "price": 1, "assets_usd": 1, '
            '"shares_out_text": 1}',
            "第 1 行 shares_out_text 必须是字符串",
        ),
        (
            '{"date": "2026-12-17", "shares_est": 1, "price": 1, "assets_usd": 1, '
            '"shares_out_text": "x", "flow_usd_est": "x"}',
            "第 1 行 flow_usd_est 必须是数字",
        ),
    ],
)
def test_bad_history_lines_are_rejected(
    tmp_path: Path, line: str, message: str
) -> None:
    """坏行 → ValueError 精确消息（带 1 起算行号）。"""
    path = tmp_path / "SPY.jsonl"
    path.write_text(line + "\n", encoding="utf-8")

    with pytest.raises(ValueError) as error:
        record_snapshot(path, day=DAY1, facts=_facts())

    assert str(error.value) == message
