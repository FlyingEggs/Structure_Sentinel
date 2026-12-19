"""交易日志：JSONL 追加、回读、损坏行与原子写。"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from structure_sentinel.execution.trade_log import append, load_all
from structure_sentinel.models.contracts import TradeRecord
from structure_sentinel.models.errors import SnapshotValidationError

RECORD = TradeRecord(
    recorded_at="2025-12-10T20:30:00+00:00",
    symbol="BTCUSDT",
    decision="TRADE",
    direction="SHORT",
    position_size_pct=0.02,
    gate_reason="APPROVED",
    fill_price=100.0,
)
LOG_NAME = "trades.jsonl"
TWO_RECORDS = 2


def test_append_creates_directory_and_round_trips(tmp_path: Path) -> None:
    """目录不存在要自动创建，写入后能原样读回。"""
    data_dir = tmp_path / "state"

    append(data_dir, RECORD)
    records = load_all(data_dir)

    assert records == (RECORD,)


def test_records_keep_append_order(tmp_path: Path) -> None:
    """追加顺序即回读顺序（复盘要按时间线看）。"""
    second = replace(RECORD, recorded_at="2025-12-10T21:00:00+00:00", symbol="ETHUSDT")

    append(tmp_path, RECORD)
    append(tmp_path, second)

    assert [record.symbol for record in load_all(tmp_path)] == ["BTCUSDT", "ETHUSDT"]


def test_load_all_without_file_returns_empty(tmp_path: Path) -> None:
    """还没交易过时返回空元组，不能报错。"""
    assert load_all(tmp_path) == ()


def test_corrupted_line_is_reported(tmp_path: Path) -> None:
    """损坏行必须结构化报错，不能静默跳过（否则复盘会缺账）。"""
    (tmp_path / LOG_NAME).write_text("{not-json\n", encoding="utf-8")

    with pytest.raises(SnapshotValidationError) as error:
        load_all(tmp_path)

    assert error.value.field == "trade_log"
    assert "行" in error.value.detail


def test_append_leaves_no_temp_file(tmp_path: Path) -> None:
    """原子写不得留下临时文件。"""
    append(tmp_path, RECORD)

    assert [path.name for path in tmp_path.iterdir()] == [LOG_NAME]


def test_written_line_is_single_json_object(tmp_path: Path) -> None:
    """每行必须是独立 JSON 对象（下游可直接流式解析）。"""
    append(tmp_path, RECORD)

    lines = (tmp_path / LOG_NAME).read_text(encoding="utf-8").splitlines()
    payload = json.loads(lines[0])

    assert payload["symbol"] == "BTCUSDT"
    assert payload["gate_reason"] == "APPROVED"
    assert len(lines) == 1


def test_nested_directory_is_created(tmp_path: Path) -> None:
    """多级目录必须一次创建（parents=True）。"""
    data_dir = tmp_path / "a" / "b" / "c"

    append(data_dir, RECORD)

    assert (data_dir / LOG_NAME).is_file()


def test_append_works_when_directory_exists(tmp_path: Path) -> None:
    """目录已存在时不能报错（exist_ok=True）。"""
    tmp_path.mkdir(exist_ok=True)

    append(tmp_path, RECORD)
    append(tmp_path, RECORD)

    assert len(load_all(tmp_path)) == TWO_RECORDS


def test_chinese_fields_are_not_escaped(tmp_path: Path) -> None:
    """中文必须原样写入，不能被转成 \\uXXXX（日志要能直接读）。"""
    append(tmp_path, replace(RECORD, symbol="螺纹钢"))

    raw = (tmp_path / LOG_NAME).read_text(encoding="utf-8")

    assert "螺纹钢" in raw


def test_corrupted_line_reports_first_line(tmp_path: Path) -> None:
    """行号必须从 1 开始，便于直接定位。"""
    (tmp_path / LOG_NAME).write_text("{not-json\n", encoding="utf-8")

    with pytest.raises(SnapshotValidationError) as error:
        load_all(tmp_path)

    assert error.value.detail.startswith("第 1 行 JSON 解析失败")


def test_non_object_line_is_reported(tmp_path: Path) -> None:
    """一行必须是 JSON 对象，数组也算坏账。"""
    (tmp_path / LOG_NAME).write_text("[1, 2]\n", encoding="utf-8")

    with pytest.raises(SnapshotValidationError) as error:
        load_all(tmp_path)

    assert error.value.field == "trade_log"
    assert error.value.detail == "第 1 行必须是 JSON 对象"


def test_multiple_missing_fields_are_listed(tmp_path: Path) -> None:
    """缺多个字段时必须逐个列出（逗号分隔，不能拼坏）。"""
    payload = {"recorded_at": RECORD.recorded_at}
    (tmp_path / LOG_NAME).write_text(
        json.dumps(payload, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    with pytest.raises(SnapshotValidationError) as error:
        load_all(tmp_path)

    assert error.value.detail == (
        "第 1 行缺少字段：decision, direction, fill_price, gate_reason, "
        "position_size_pct, symbol"
    )


def test_unknown_field_is_reported(tmp_path: Path) -> None:
    """未知字段必须指出字段名（防止 schema 漂移静默通过）。"""
    payload = {
        "recorded_at": RECORD.recorded_at,
        "symbol": RECORD.symbol,
        "decision": RECORD.decision,
        "direction": RECORD.direction,
        "position_size_pct": RECORD.position_size_pct,
        "gate_reason": RECORD.gate_reason,
        "fill_price": RECORD.fill_price,
        "surprise": 1,
    }
    (tmp_path / LOG_NAME).write_text(
        json.dumps(payload, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    with pytest.raises(SnapshotValidationError) as error:
        load_all(tmp_path)

    assert error.value.field == "trade_log.surprise"
    assert error.value.detail == "第 1 行存在未知字段"


def test_missing_field_is_reported(tmp_path: Path) -> None:
    """缺字段必须列出缺了哪些，不能靠 KeyError 崩掉。"""
    payload = {
        "recorded_at": RECORD.recorded_at,
        "symbol": RECORD.symbol,
        "decision": RECORD.decision,
        "direction": RECORD.direction,
        "gate_reason": RECORD.gate_reason,
        "fill_price": RECORD.fill_price,
    }
    (tmp_path / LOG_NAME).write_text(
        json.dumps(payload, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    with pytest.raises(SnapshotValidationError) as error:
        load_all(tmp_path)

    assert error.value.field == "trade_log"
    assert error.value.detail == "第 1 行缺少字段：position_size_pct"


# —— 卡 9-7：TCA 两列（expected_price / slippage_bps）——


def test_tca_fields_round_trip(tmp_path: Path) -> None:
    """expected_price / slippage_bps 必须能落盘回读（TCA 的数据来源）。"""
    record = replace(RECORD, expected_price=100.0, slippage_bps=1.5)

    append(tmp_path, record)

    assert load_all(tmp_path) == (record,)


def test_legacy_line_without_tca_fields_is_readable(tmp_path: Path) -> None:
    """旧日志行（没有 expected_price / slippage_bps，也没有 decision_id）仍可读 → 三个字段为 None。"""
    legacy = {
        "recorded_at": RECORD.recorded_at,
        "symbol": RECORD.symbol,
        "decision": RECORD.decision,
        "direction": RECORD.direction,
        "position_size_pct": RECORD.position_size_pct,
        "gate_reason": RECORD.gate_reason,
        "fill_price": RECORD.fill_price,
    }
    (tmp_path / LOG_NAME).write_text(
        json.dumps(legacy, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    assert load_all(tmp_path) == (RECORD,)
