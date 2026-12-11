"""状态落盘：`data/state/<instrument>.json` 的唯一读写边界。"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from structure_sentinel.models.contracts import TradeState
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.state_store import (
    EMPTY_STATE,
    load_state,
    save_state,
    state_path,
)

LOG_NAME = "btc.json"
UPDATED_TRADES = 3

STATE = TradeState(
    trades_today=2,
    consecutive_losses=1,
    cooldown_until="2025-12-10T21:00:00+00:00",
    updated_at="2025-12-10T20:30:00+00:00",
)


def test_state_path_is_instrument_scoped(tmp_path: Path) -> None:
    """每个品种一个状态文件，互不串账。"""
    assert state_path(tmp_path, "btc") == tmp_path / "btc.json"


def test_round_trip(tmp_path: Path) -> None:
    """写入再读回必须逐字段相等。"""
    target = state_path(tmp_path, "btc")

    save_state(target, STATE)

    assert load_state(target) == STATE


def test_missing_file_returns_empty_state(tmp_path: Path) -> None:
    """首次运行时没有状态文件，返回空态而不是报错。"""
    assert load_state(tmp_path / "absent.json") == EMPTY_STATE


def test_save_creates_parent_directory(tmp_path: Path) -> None:
    """多级目录要自动创建。"""
    target = tmp_path / "a" / "b" / "btc.json"

    save_state(target, STATE)

    assert target.is_file()


def test_corrupted_json_is_reported(tmp_path: Path) -> None:
    """损坏文件必须报错，不能静默当成空态（否则纪律会失效）。"""
    target = tmp_path / "btc.json"
    target.write_text("{not-json", encoding="utf-8")

    with pytest.raises(SnapshotValidationError) as error:
        load_state(target)

    assert error.value.field == "state"
    assert "JSON 解析失败" in error.value.detail


def test_unknown_field_is_reported(tmp_path: Path) -> None:
    """未知字段说明 schema 漂移，必须指出来。"""
    target = tmp_path / "btc.json"
    target.write_text('{"trades_today": 1, "surprise": 2}', encoding="utf-8")

    with pytest.raises(SnapshotValidationError) as error:
        load_state(target)

    assert error.value.field == "state.surprise"


def test_missing_field_is_reported(tmp_path: Path) -> None:
    """缺字段必须列出缺了哪些。"""
    target = tmp_path / "btc.json"
    target.write_text('{"trades_today": 1}', encoding="utf-8")

    with pytest.raises(SnapshotValidationError) as error:
        load_state(target)

    assert error.value.field == "state"
    assert "缺少字段" in error.value.detail


def test_save_leaves_no_temp_file(tmp_path: Path) -> None:
    """原子写不得留下临时文件。"""
    save_state(state_path(tmp_path, "btc"), STATE)

    assert [path.name for path in tmp_path.iterdir()] == ["btc.json"]


def test_negative_counts_are_rejected(tmp_path: Path) -> None:
    """次数不能为负，否则纪律判定会被绕过。"""
    target = tmp_path / "btc.json"
    target.write_text(
        '{"trades_today": -1, "consecutive_losses": 0, '
        '"cooldown_until": null, "updated_at": null}',
        encoding="utf-8",
    )

    with pytest.raises(SnapshotValidationError) as error:
        load_state(target)

    assert error.value.field == "state.trades_today"
    assert error.value.detail == "不能为负数"


def test_replace_keeps_other_fields(tmp_path: Path) -> None:
    """只改一个字段时其余保持（便于 4-4 之后的累积写入）。"""
    target = state_path(tmp_path, "btc")
    save_state(target, STATE)

    save_state(target, replace(STATE, trades_today=UPDATED_TRADES))

    assert load_state(target).trades_today == UPDATED_TRADES
    assert load_state(target).consecutive_losses == STATE.consecutive_losses


def test_top_level_must_be_object(tmp_path: Path) -> None:
    """顶层必须是 JSON 对象，诊断要指明字段与原因。"""
    target = tmp_path / "btc.json"
    target.write_text("[1]", encoding="utf-8")

    with pytest.raises(SnapshotValidationError) as error:
        load_state(target)

    assert error.value.field == "state"
    assert error.value.detail == "顶层必须是 JSON 对象"


def test_unknown_field_detail_is_exact(tmp_path: Path) -> None:
    """未知字段的诊断文案固定（便于运维按文案排查）。"""
    target = tmp_path / "btc.json"
    target.write_text('{"surprise": 1}', encoding="utf-8")

    with pytest.raises(SnapshotValidationError) as error:
        load_state(target)

    assert error.value.detail == "未知字段"


def test_multiple_missing_fields_are_listed(tmp_path: Path) -> None:
    """缺多个字段时逐个列出（逗号分隔）。"""
    target = tmp_path / "btc.json"
    target.write_text("{}", encoding="utf-8")

    with pytest.raises(SnapshotValidationError) as error:
        load_state(target)

    assert error.value.detail == (
        "缺少字段：consecutive_losses, cooldown_until, trades_today, updated_at"
    )


@pytest.mark.parametrize("value", [True, 1.0, "3"])
def test_non_integer_counts_are_rejected(tmp_path: Path, value: object) -> None:
    """计数必须是整数：布尔、浮点、字符串都不行。"""
    target = tmp_path / "btc.json"
    payload = (
        '{"trades_today": ' + json.dumps(value) + ', "consecutive_losses": 0, '
        '"cooldown_until": null, "updated_at": null}'
    )
    target.write_text(payload, encoding="utf-8")

    with pytest.raises(SnapshotValidationError) as error:
        load_state(target)

    assert error.value.field == "state.trades_today"
    assert error.value.detail == "必须是整数"


def test_zero_counts_are_allowed(tmp_path: Path) -> None:
    """0 是合法值（今天还没交易 / 没连亏）。"""
    target = tmp_path / "btc.json"
    target.write_text(
        '{"trades_today": 0, "consecutive_losses": 0, '
        '"cooldown_until": null, "updated_at": null}',
        encoding="utf-8",
    )

    state = load_state(target)

    assert state.trades_today == 0
    assert state.cooldown_until is None


@pytest.mark.parametrize("field_name", ["cooldown_until", "updated_at"])
@pytest.mark.parametrize("value", [123, ""])
def test_timestamp_fields_are_validated(
    tmp_path: Path, field_name: str, value: object
) -> None:
    """时间字段只能是「非空字符串或 null」，并指出具体字段。"""
    target = tmp_path / "btc.json"
    payload: dict[str, object] = {
        "trades_today": 0,
        "consecutive_losses": 0,
        "cooldown_until": None,
        "updated_at": None,
    }
    payload[field_name] = value
    target.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(SnapshotValidationError) as error:
        load_state(target)

    assert error.value.field == f"state.{field_name}"
    assert error.value.detail == "必须是非空字符串或 null"
