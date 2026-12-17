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


def test_round_trip_keeps_partial_leg_fields(tmp_path: Path) -> None:
    """卡 7-10：分批字段（`partial_fraction` / `partial_price`）必须原样往返（审计要看两腿）。"""
    record = _outcome(partial_fraction=0.5, partial_price=102.0)

    path = write_trades_jsonl((record,), tmp_path / "trades.jsonl")

    assert read_trades_jsonl(path) == (record,)


def test_empty_file_reads_as_empty_tuple(tmp_path: Path) -> None:
    """没有成交时写空文件，读回空元组（不是报错）。"""
    path = write_trades_jsonl((), tmp_path / "trades.jsonl")

    assert read_trades_jsonl(path) == ()


def test_missing_file_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "nope.jsonl"

    with pytest.raises(SnapshotValidationError) as error:
        read_trades_jsonl(path)

    assert error.value.field == "backtest.trades.path"
    assert error.value.detail == f"文件不存在：{path}"


MISSING_ALL = (
    "direction, entry_price, entry_time, exit_price, exit_reason, exit_time, "
    "gross_return, holding_days, net_return, partial_fraction, partial_price, "
    "size_pct, stop_loss, symbol, take_profit"
)


@pytest.mark.parametrize(
    ("line", "field", "detail"),
    [
        ("{}", "backtest.trades", f"第 1 行缺少字段：{MISSING_ALL}"),
        (
            '{"symbol": "BTCUSDT"}',
            "backtest.trades",
            f"第 1 行缺少字段：{MISSING_ALL.replace('symbol, ', '')}",
        ),
        ("not-json", "backtest.trades", "第 1 行 JSON 解析失败：Expecting value"),
        ("[1, 2]", "backtest.trades", "第 1 行必须是 JSON 对象"),
    ],
    ids=["empty-object", "single-field", "bad-json", "not-object"],
)
def test_bad_lines_are_rejected(
    tmp_path: Path, line: str, field: str, detail: str
) -> None:
    """坏行必须报错并指出**行号**与完整字段清单，不许跳过（缺账比报错更危险）。"""
    path = tmp_path / "trades.jsonl"
    path.write_text(line + "\n", encoding="utf-8")

    with pytest.raises(SnapshotValidationError) as error:
        read_trades_jsonl(path)

    assert error.value.field == field
    assert error.value.detail == detail


def test_line_numbers_start_at_one(tmp_path: Path) -> None:
    """第二行出错时报「第 2 行」（enumerate 起点写成 0/2 都会错位）。"""
    path = tmp_path / "trades.jsonl"
    path.write_text(json.dumps(asdict(_outcome())) + "\nnot-json\n", encoding="utf-8")

    with pytest.raises(SnapshotValidationError) as error:
        read_trades_jsonl(path)

    assert error.value.detail == "第 2 行 JSON 解析失败：Expecting value"


def test_unknown_field_is_rejected(tmp_path: Path) -> None:
    """多出字段要报出字段名与行号，避免"多一列悄悄生效"。"""
    payload = {**asdict(_outcome()), "surprise": 1}
    path = tmp_path / "trades.jsonl"
    path.write_text(json.dumps(payload) + "\n", encoding="utf-8")

    with pytest.raises(SnapshotValidationError) as error:
        read_trades_jsonl(path)

    assert error.value.field == "backtest.trades.surprise"
    assert error.value.detail == "第 1 行存在未知字段"


def test_write_creates_two_levels_of_parents(tmp_path: Path) -> None:
    """父目录可以缺两层（`parents=False` 在第二层会直接抛 FileNotFoundError）。"""
    target = tmp_path / "a" / "b" / "trades.jsonl"

    path = write_trades_jsonl((_outcome(),), target)

    assert path == target
    assert path.is_file()


def test_write_bytes_are_exact_utf8(tmp_path: Path) -> None:
    """文本逐字节等于 `ensure_ascii=False` 的 JSON + 单个换行（中文不转义）。"""
    record = _outcome(exit_reason="目标")
    path = write_trades_jsonl((record,), tmp_path / "trades.jsonl")

    expected = json.dumps(asdict(record), ensure_ascii=False) + "\n"
    assert path.read_text(encoding="utf-8") == expected
    assert "目标" in path.read_bytes().decode("utf-8")


def test_empty_write_is_zero_bytes(tmp_path: Path) -> None:
    """没有成交时写的是**零字节**文件（不是一行空行）。"""
    path = write_trades_jsonl((), tmp_path / "trades.jsonl")

    assert path.read_bytes() == b""


def test_read_is_utf8_for_non_gbk_characters(tmp_path: Path) -> None:
    """读取必须按 UTF-8 解码（平台默认编码解码 emoji 会直接失败）。"""
    record = _outcome(exit_reason="目标🎯")
    path = write_trades_jsonl((record,), tmp_path / "trades.jsonl")

    assert read_trades_jsonl(path) == (record,)
