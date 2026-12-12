"""成交导出：JSONL 写读往返与字段严格校验。"""

from __future__ import annotations

import json
from dataclasses import asdict, replace
from pathlib import Path

import pytest

from structure_sentinel.backtest.export import read_trades_jsonl, write_trades_jsonl
from structure_sentinel.models.contracts import TradeOutcome
from structure_sentinel.models.errors import SnapshotValidationError


def _outcome(**overrides: object) -> TradeOutcome:
    base = TradeOutcome(
        symbol="BTCUSDT",
        direction="SHORT",
        entry_time="2026-01-01T00:00:00+00:00",
        entry_price=101.0,
        exit_time="2026-01-01T02:00:00+00:00",
        exit_price=96.96,
        stop_loss=103.02,
        take_profit=96.96,
        size_pct=0.1,
        gross_return=0.04,
        net_return=0.039,
        exit_reason="TARGET",
        holding_days=0.083,
    )
    return replace(base, **overrides)  # type: ignore[arg-type]  # reason: 测试辅助按名覆盖字段


def test_round_trip_is_lossless(tmp_path: Path) -> None:
    """写出去再读回来必须逐字段相等（审计要靠这个文件）。"""
    records = (_outcome(), _outcome(exit_reason="STOP", net_return=-0.02))

    path = write_trades_jsonl(records, tmp_path / "nested" / "trades.jsonl")
    restored = read_trades_jsonl(path)

    assert restored == records


def test_empty_file_reads_as_empty_tuple(tmp_path: Path) -> None:
    """没有成交时写空文件，读回空元组（不是报错）。"""
    path = write_trades_jsonl((), tmp_path / "trades.jsonl")

    assert read_trades_jsonl(path) == ()


def test_missing_file_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(SnapshotValidationError) as error:
        read_trades_jsonl(tmp_path / "nope.jsonl")

    assert error.value.field == "backtest.trades.path"


@pytest.mark.parametrize(
    ("line", "fragment"),
    [
        ("{}", "缺少字段"),
        ('{"symbol": "BTCUSDT"}', "缺少字段"),
        ("not-json", "解析失败"),
        ("[1, 2]", "必须是 JSON 对象"),
    ],
)
def test_bad_lines_are_rejected(tmp_path: Path, line: str, fragment: str) -> None:
    """坏行必须报错并指出行号，不许跳过（缺账比报错更危险）。"""
    path = tmp_path / "trades.jsonl"
    path.write_text(line + "\n", encoding="utf-8")

    with pytest.raises(SnapshotValidationError, match=fragment):
        read_trades_jsonl(path)


def test_unknown_field_is_rejected(tmp_path: Path) -> None:
    """多出字段要报出字段名，避免"多一列悄悄生效"。"""
    payload = {**asdict(_outcome()), "surprise": 1}
    path = tmp_path / "trades.jsonl"
    path.write_text(json.dumps(payload) + "\n", encoding="utf-8")

    with pytest.raises(SnapshotValidationError) as error:
        read_trades_jsonl(path)

    assert error.value.field == "backtest.trades.surprise"
