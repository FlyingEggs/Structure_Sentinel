"""快照落盘与回放：dump -> load 必须完全一致。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.snapshot_io import dump_snapshot, load_snapshot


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

    with pytest.raises(SnapshotValidationError):
        dump_snapshot(load_snapshot(sample_snapshot_path), directory)
