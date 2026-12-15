"""快照读写边界：结构化校验与阈值覆盖。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.models.market import MarketSnapshot
from structure_sentinel.services.panel import build_panel
from structure_sentinel.services.snapshot_io import (
    apply_threshold_overrides,
    load_snapshot,
)
from structure_sentinel.services.thresholds import (
    DEFAULT_THRESHOLDS,
    resolve_thresholds,
)

SNAPSHOT = "snapshot.json"
EXPECTED_ZONE_COUNT = 4
EXPECTED_SCENARIO_COUNT = 3


def _payload(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "as_of": "2025-12-10T20:30:00Z",
        "price": 100.0,
        "change_24h_pct": 0.0,
        "event": None,
        "funding": None,
        "zones": [],
        "scenarios": [],
        "threshold_overrides": None,
    }
    base.update(overrides)
    return base


def _write(tmp_path: Path, payload: dict[str, Any]) -> Path:
    path = tmp_path / SNAPSHOT
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def test_loads_golden_sample(sample_snapshot_path: Path) -> None:
    """黄金样本必须能被完整解析。"""
    snapshot = load_snapshot(sample_snapshot_path)

    assert snapshot.price == pytest.approx(48_400.0)
    assert len(snapshot.zones) == EXPECTED_ZONE_COUNT
    assert len(snapshot.scenarios) == EXPECTED_SCENARIO_COUNT
    assert snapshot.event is not None
    assert snapshot.event.market_implied_probability == pytest.approx(0.94)


def test_missing_file_raises(tmp_path: Path) -> None:
    """文件不存在属于输入错误，必须结构化报错（字段 + 文案前缀都要对）。"""
    path = tmp_path / "not-there.json"

    with pytest.raises(SnapshotValidationError) as error:
        load_snapshot(path)

    assert error.value.field == "snapshot"
    assert error.value.detail is not None
    assert error.value.detail.startswith(f"无法读取文件 {path}：")


def test_broken_json_raises(tmp_path: Path) -> None:
    """非法 JSON 不得静默吞掉（逐字给出 JSON 错误与行号）。"""
    path = tmp_path / "broken.json"
    path.write_text("{not-json", encoding="utf-8")

    with pytest.raises(SnapshotValidationError) as error:
        load_snapshot(path)

    assert error.value.field == "snapshot"
    assert error.value.detail == (
        "JSON 解析失败：Expecting property name enclosed in double quotes（第 1 行）"
    )


def test_missing_required_field_raises(tmp_path: Path) -> None:
    """缺少现价时必须指出是哪个字段（精确路径 + 逐字文案）。"""
    payload = _payload()
    payload.pop("price")

    with pytest.raises(SnapshotValidationError) as error:
        load_snapshot(_write(tmp_path, payload))

    assert error.value.field == "snapshot.price"
    assert error.value.detail == "缺少必填字段"


@pytest.mark.parametrize(
    "zone",
    [
        {"price": 90.0, "notional_usd": -1.0, "side": "long"},
        {"price": 90.0, "notional_usd": 1.0, "side": "sideways"},
        {"price": 90.0, "notional_usd": 1.0, "side": "long", "consumed_ratio": 1.5},
        {"price": 90.0, "notional_usd": 1.0, "side": "long", "top_address_share": 1.2},
    ],
)
def test_invalid_zone_is_rejected(tmp_path: Path, zone: dict[str, Any]) -> None:
    """清算区的金额、方向、消耗比例、集中度都必须合法。"""
    payload = _payload(zones=[zone])

    with pytest.raises(SnapshotValidationError):
        load_snapshot(_write(tmp_path, payload))


def test_invalid_event_probability_is_rejected(tmp_path: Path) -> None:
    """隐含概率必须落在 [0, 1]。"""
    payload = _payload(
        event={
            "event": "CPI",
            "consensus_expected": 0.2,
            "market_implied_probability": 1.4,
        }
    )

    with pytest.raises(SnapshotValidationError):
        load_snapshot(_write(tmp_path, payload))


def test_missing_optional_sections_are_allowed(tmp_path: Path) -> None:
    """事件与资金数据可缺省，缺失时保持 None。"""
    snapshot = load_snapshot(_write(tmp_path, _payload()))

    assert snapshot.event is None
    assert snapshot.funding is None
    assert snapshot.zones == ()


def test_threshold_overrides_are_applied(tmp_path: Path) -> None:
    """阈值覆盖必须真正影响判定，而不是只被读出。"""
    payload = _payload(
        zones=[
            {
                "price": 100.5,
                "notional_usd": 1_000_000.0,
                "side": "short",
                "consumed_ratio": 0.0,
            }
        ],
        threshold_overrides={"zone_window_pct": 0.05},
    )

    snapshot = load_snapshot(_write(tmp_path, payload))
    panel = build_panel(snapshot)

    assert panel.odds.alerts == ()


def _snapshot_stub() -> MarketSnapshot:
    """最小快照，用于单独验证阈值覆盖逻辑。"""
    return MarketSnapshot(as_of="2025-12-10T20:30:00Z", price=100.0)


def test_unknown_threshold_key_is_rejected() -> None:
    """未知阈值键必须报错，避免拼写错误静默失效。"""
    with pytest.raises(SnapshotValidationError, match="not_a_threshold"):
        apply_threshold_overrides(_snapshot_stub(), {"not_a_threshold": 1.0})


def test_apply_threshold_overrides_replaces_window() -> None:
    """覆盖后的阈值会替换默认值。"""
    updated = apply_threshold_overrides(_snapshot_stub(), {"zone_window_pct": 0.25})

    resolved = resolve_thresholds(updated.threshold_overrides)

    assert resolved.zone_window_pct == pytest.approx(0.25)
    assert resolved.priced_probability == DEFAULT_THRESHOLDS.priced_probability
