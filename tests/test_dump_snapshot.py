"""快照落盘与回放：dump -> load 必须完全一致。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.models.market import LiquidationZone, MarketSnapshot
from structure_sentinel.services.snapshot_io import (
    dump_snapshot,
    load_snapshot,
    snapshot_to_payload,
)

PAYLOAD_KEYS = [
    "as_of",
    "price",
    "change_24h_pct",
    "event",
    "funding",
    "zones",
    "scenarios",
    "threshold_overrides",
]


def test_round_trip_keeps_snapshot_identical(
    sample_snapshot_path: Path, tmp_path: Path
) -> None:
    """落盘再读回必须逐字段相等，否则复盘会失真。"""
    original = load_snapshot(sample_snapshot_path)
    target = tmp_path / "dump" / "snapshot.json"

    dump_snapshot(original, target)

    assert load_snapshot(target) == original


def test_dump_creates_parent_directories(
    sample_snapshot_path: Path, tmp_path: Path
) -> None:
    target = tmp_path / "a" / "b" / "c.json"

    dump_snapshot(load_snapshot(sample_snapshot_path), target)

    assert target.is_file()


def test_dump_payload_keeps_core_fields(
    sample_snapshot_path: Path, tmp_path: Path
) -> None:
    original = load_snapshot(sample_snapshot_path)
    target = tmp_path / "snapshot.json"

    dump_snapshot(original, target)
    payload = json.loads(target.read_text(encoding="utf-8"))

    assert payload["price"] == pytest.approx(original.price)
    assert payload["as_of"] == original.as_of
    assert len(payload["zones"]) == len(original.zones)


def test_dump_to_directory_path_raises(
    sample_snapshot_path: Path, tmp_path: Path
) -> None:
    """写入目标是目录时必须是结构化错误，而不是裸 OSError。"""
    directory = tmp_path / "as-dir"
    directory.mkdir()

    with pytest.raises(SnapshotValidationError) as error:
        dump_snapshot(load_snapshot(sample_snapshot_path), directory)

    assert error.value.field == "snapshot"
    assert error.value.detail is not None
    assert error.value.detail.startswith(f"无法写入 {directory}：")


def test_dump_writes_exact_bytes_and_keys(tmp_path: Path) -> None:
    """落盘字节逐字节相等（中文不转义、两格缩进、单个换行），键名与顺序固定。"""
    snapshot = MarketSnapshot(as_of="中文时点", price=1.5)
    target = tmp_path / "nested" / "snapshot.json"

    dump_snapshot(snapshot, target)

    text = target.read_text(encoding="utf-8")
    assert text == (
        json.dumps(snapshot_to_payload(snapshot), ensure_ascii=False, indent=2) + "\n"
    )
    assert "中文时点" in text
    assert list(json.loads(text)) == PAYLOAD_KEYS


def test_payload_keeps_empty_event_and_funding_as_null() -> None:
    """event / funding 缺省时序列化成 null，而不是崩在 asdict(None)。"""
    snapshot = MarketSnapshot(as_of="2025-12-10T20:30:00Z", price=100.0)

    payload = snapshot_to_payload(snapshot)

    assert payload["event"] is None
    assert payload["funding"] is None
    assert payload["zones"] == []
    assert payload["scenarios"] == []


def test_dump_includes_fuel_type_and_round_trips(tmp_path: Path) -> None:
    """卡 8-6：zone 的 fuel_type 会落到 JSON 并原样读回（往返一致，不丢形态）。"""
    snapshot = MarketSnapshot(
        as_of="2025-12-10T20:30:00Z",
        price=100.0,
        zones=(
            LiquidationZone(
                price=90.0,
                notional_usd=1_000_000.0,
                side="long",
                fuel_type="SEAT_SQUEEZE",
            ),
        ),
    )
    target = tmp_path / "snapshot.json"

    dump_snapshot(snapshot, target)

    payload = json.loads(target.read_text(encoding="utf-8"))
    assert payload["zones"][0]["fuel_type"] == "SEAT_SQUEEZE"
    assert load_snapshot(target) == snapshot
