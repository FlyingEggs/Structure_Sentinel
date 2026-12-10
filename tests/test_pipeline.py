"""采集编排：file 回放与 live 覆盖两种模式。"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from structure_sentinel.services.pipeline import collect_snapshot
from structure_sentinel.services.snapshot_io import load_snapshot
from structure_sentinel.services.sources import DataSourceError


def test_file_mode_matches_loader(sample_snapshot_path: Path) -> None:
    """file 模式必须与直接读文件完全等价。"""
    collected = collect_snapshot(snapshot_path=sample_snapshot_path, source="file")

    assert collected == load_snapshot(sample_snapshot_path)


def test_live_mode_overrides_market_data(
    sample_snapshot_path: Path, coinglass_transport: Any, fixed_now: datetime
) -> None:
    """live 模式用实时结构覆盖行情，同时保留人工维护的事件与情景。"""
    base = load_snapshot(sample_snapshot_path)

    live = collect_snapshot(
        snapshot_path=sample_snapshot_path,
        source="live",
        api_key="key",
        transport=coinglass_transport,
        clock=lambda: fixed_now,
    )

    assert live.price == pytest.approx(48_400.0)
    assert live.as_of == fixed_now.isoformat()
    assert live.event == base.event
    assert live.scenarios == base.scenarios


def test_live_mode_without_key_raises(sample_snapshot_path: Path) -> None:
    """缺少 API key 时必须报错，不允许悄悄退回离线数据。"""
    with pytest.raises(DataSourceError):
        collect_snapshot(
            snapshot_path=sample_snapshot_path, source="live", api_key=None
        )
